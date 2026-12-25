"""Documentation retirée de la version publique."""
import pytest
from bs4 import BeautifulSoup

from tests.test_bic_a_recettes_dues import _sql
from tests.test_fonc1a_c2_derapprocher import (
    FLUX, LIGNE, LOC, MONTANT, PARTIE, _a_la_main, _alertes, _annuler_par_la_fiche, _formulaire, _marquer_paye, _paiements,
    _poster, _rapprocher, _semis, _supprimer_ligne)

REUSSITE = "Rapprochement annulé. Le flux est à nouveau modifiable."

def _textes(reponse):
    return [texte for texte, _liens in reponse.alertes]

def test_m1_au_doute_la_reussite_dit_que_le_paiement_est_garde_avec_son_montant(app_test, db_test):
    _semis(db_test)
    _marquer_paye(app_test)
    _rapprocher(app_test)
    assert _paiements(db_test) == [(f'Rapprochement manuel #{LIGNE}', MONTANT)]
    reponse = _annuler_par_la_fiche(app_test)
    assert reponse.status_code == 302
    assert _textes(reponse) == [
        REUSSITE + " Le paiement de 641,23 € a été gardé (il remplace votre « Marquer payé »)."]
    assert _paiements(db_test) == [(f'Rapprochement manuel #{LIGNE}', MONTANT)]

def test_m1_la_confirmation_est_la_meme_dans_les_deux_cas_et_dit_les_deux_issues(app_test, db_test):
    _semis(db_test)
    _marquer_paye(app_test)
    _rapprocher(app_test)
    form = _formulaire(app_test, f'/flux/{FLUX}/modifier', 'form#flux-annuler-rapprochement')
    assert form['onsubmit'] == (
        "return confirm('Annuler le rapprochement bancaire de ce loyer ? Le paiement enregistré par ce rapprochement sera aussi "
        "retiré, sauf s\\'il remplace votre « Marquer payé » : il est alors gardé.')")

def test_m1_temoin_sans_marquer_paye_la_reussite_dit_retire_et_jamais_garde(app_test, db_test):
    _semis(db_test)
    _rapprocher(app_test)
    reponse = _annuler_par_la_fiche(app_test)
    assert _textes(reponse) == [REUSSITE + " Le paiement enregistré par ce rapprochement a été retiré."]
    assert _paiements(db_test) == []

def test_m1_temoin_un_paiement_saisi_a_la_main_n_est_jamais_dit_garde_par_le_rapprochement(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, montant=PARTIE)
    _a_la_main(app_test)
    _rapprocher(app_test)
    reponse = _annuler_par_la_fiche(app_test)
    assert _textes(reponse) == [REUSSITE + " Le paiement enregistré par ce rapprochement a été retiré."]
    assert _paiements(db_test) == [('Remis en main propre', 10000)]

def test_m2_paiement_reste_sur_un_loyer_annule_restaurer_puis_retirer_et_le_geste_aboutit(app_test, db_test):
    _semis(db_test)
    _marquer_paye(app_test)
    _rapprocher(app_test)
    _annuler_par_la_fiche(app_test)
    r = app_test.post(f'/flux/{FLUX}/supprimer', data={})
    assert r.status_code == 302
    app_test.get(r.headers['Location'])
    assert _sql(db_test, "SELECT archive FROM flux_financiers WHERE id_transaction = ?", (FLUX,)) == [(1,)]
    assert _paiements(db_test) == [(f'Rapprochement manuel #{LIGNE}', MONTANT)]
    r = _supprimer_ligne(app_test)
    assert r.status_code == 302
    (texte, liens), = _alertes(app_test, r)
    assert texte.replace(' ,', ',') == (
        "Cette ligne de relevé est rapprochée du paiement de 641,23 € enregistré sur le loyer de mars 2026 de Camille Exemple (loyer annulé). "
        "Retirez d'abord ce paiement : restaurez ce loyer dans les Archives, puis ouvrez ses paiements et cliquez sur « Supprimer » "
        "en face de ce paiement. Puis supprimez la ligne. Rien n'a été supprimé.")
    assert 'annulez le rapprochement sur sa fiche' not in texte
    assert liens == ['/archives#tab-loyers']

    assert app_test.post(f'/flux/{FLUX}/restaurer', data={}).status_code == 302
    assert _sql(db_test, "SELECT archive, rapproche FROM flux_financiers WHERE id_transaction = ?", (FLUX,)) == [(0, 0)]
    soup = BeautifulSoup(app_test.get(f'/flux/{FLUX}/paiement').get_data(as_text=True), 'html.parser')
    formulaires = [f for f in soup.select('form') if f.get('action', '').startswith(f'/flux/{FLUX}/paiement/')
                   and f['action'].endswith('/supprimer')]
    assert len(formulaires) == 1
    assert _poster(app_test, formulaires[0]).status_code == 302
    assert _paiements(db_test) == []
    assert _supprimer_ligne(app_test).status_code == 302
    assert _sql(db_test, "SELECT COUNT(*) FROM releve_bancaire WHERE id_ligne = ?", (LIGNE,)) == [(0,)]

def _refus(app):
    r = _supprimer_ligne(app)
    assert r.status_code == 302
    (texte, liens), = _alertes(app, r)
    return texte, liens

@pytest.mark.parametrize('cas, attendu, absent', [
    ('regularisation_existante', "de la régularisation de charges de 2025 de Camille Exemple", 'REG-C2B'),
    ('regularisation_disparue',
     "de la régularisation de charges, repérée seulement par sa référence « REG-C2B »", None),
    ('loyer_attendu_existant', "d'un rapprochement enregistré sur le loyer de mars 2026 de Camille Exemple", FLUX),
    ('depense_existante', "d'un rapprochement enregistré sur la dépense « Honoraires L'Exemple » de 13,47 €", 'DEP-C2B'),
    ('piece_inconnue', "d'un rapprochement enregistré sur une autre pièce, repérée seulement par sa référence « FAC-7 »", None),
    ('loyer_attendu_disparu',
     "d'un rapprochement enregistré sur une autre pièce, repérée seulement par sa référence « FLX-DISPARU »", None),
])
def test_m7_phrases_des_rapprochements_sans_identifiant_sauf_seul_indice(app_test, db_test, cas, attendu, absent):
    _semis(db_test)
    type_origine, id_origine = {
        'regularisation_existante': ('regularisation', 'REG-C2B'), 'regularisation_disparue': ('regularisation', 'REG-C2B'),
        'loyer_attendu_existant': ('flux_loyer_attendu', FLUX), 'depense_existante': ('appel_fonds_syndic', 'DEP-C2B'),
        'piece_inconnue': ('facture', 'FAC-7'), 'loyer_attendu_disparu': ('flux_loyer_attendu', 'FLX-DISPARU')}[cas]
    if cas == 'regularisation_existante':
        _sql(db_test, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire) VALUES ('REG-C2B', 2025, ?)", (LOC,))
    if cas == 'depense_existante':
        _sql(db_test, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
                      "recuperable, archive, rapproche, id_ligne_bancaire) VALUES ('DEP-C2B', '2026-03-05', "
                      "'Honoraires (comptable / avocat)', 'Honoraires L''Exemple', 1347, 'SOC-C2B', 'BIEN-C2B', 0, 0, 0, '')")
    _sql(db_test, "INSERT INTO rapprochements (id_origine, type_flux, id_flux, montant_centimes, methode, type_origine) "
                  "VALUES (?, 'releve_bancaire', ?, 100, 'manuel', ?)", (id_origine, LIGNE, type_origine))
    texte, _ = _refus(app_test)
    assert attendu in texte, texte
    if absent:
        assert absent not in texte, texte

def test_m7_identifiant_inconnu_et_paiement_d_un_loyer_disparu(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _sql(db_test, "UPDATE releve_bancaire SET statut = 'Rapproché', id_transaction = 'FANTOME-1' WHERE id_ligne = ?", (LIGNE,))
    texte, _ = _refus(app_test)
    assert "d'un élément qui n'existe plus (un loyer ou une dépense, repéré seulement par sa référence « FANTOME-1 »)" in texte
    _sql(db_test, "UPDATE releve_bancaire SET statut = 'Non rapproché', id_transaction = '' WHERE id_ligne = ?", (LIGNE,))
    _sql(db_test, "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, mode_paiement, "
                  f"reference_paiement) VALUES ('FLX-DISPARU', '2026-03-05', 6413, 'virement', 'Rapprochement manuel #{LIGNE}')")
    texte, _ = _refus(app_test)
    assert "d'un paiement de 64,13 € du 05/03/2026 d'un loyer qui n'existe plus" in texte
    assert 'FLX-DISPARU' not in texte

