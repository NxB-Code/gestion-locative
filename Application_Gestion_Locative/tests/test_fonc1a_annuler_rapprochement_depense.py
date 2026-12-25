"""Documentation retirée de la version publique."""
import html
import json
import re

import pytest
from bs4 import BeautifulSoup

from tests.test_bic_a_recettes_dues import _bien, _societe, _sql

SOC = 'SOC-AR'
BIEN = 'BIEN-AR'
DEP = 'DEP-AR-1'
AUTRE = 'DEP-AR-2'
LIGNE = 'BK-AR-1'
LIGNE_AUTRE = 'BK-AR-2'
LIGNE_LIBRE = 'BK-AR-3'
URL = f'/depenses/{DEP}/annuler-rapprochement'
DEBUT_REFUS_LIEN = "Annulation refusée : le lien entre cette dépense et la banque est incohérent."

def _semis(db):
    """Documentation retirée de la version publique."""
    _societe(db, SOC, 'LMNP', 0)
    _bien(db, BIEN, SOC)
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, sous_categorie, libelle, montant, id_societe, id_bien, "
             "fournisseur, reference, notes, recuperable, archive, rapproche, id_ligne_bancaire) VALUES "
             "(?, '2026-03-05', 'Honoraires (comptable / avocat)', 'Sous D''A.', 'Honoraires D''A.', 1229, ?, ?, 'SARL D''A.', "
             "'F-0,29', 'note 7,31', 0, 0, 1, ?)", (DEP, SOC, BIEN, LIGNE))
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, "
             "archive, rapproche, id_ligne_bancaire) VALUES (?, '2026-03-06', 'Honoraires (comptable / avocat)', "
             "'Autre dépense', 5731, ?, ?, 0, 0, 1, ?)", (AUTRE, SOC, BIEN, LIGNE_AUTRE))
    for ligne, dep, montant in ((LIGNE, DEP, -1229), (LIGNE_AUTRE, AUTRE, -5731)):
        _sql(db, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, statut, "
                 "id_transaction, id_transaction_matched, score_confiance) VALUES (?, ?, '2026-03-05', 'PRLV D''A.', ?, 'debit', "
                 "'Rapproché', ?, ?, 60)", (ligne, SOC, montant, dep, dep))
    _sql(db, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, statut) VALUES "
             "(?, ?, '2026-03-07', 'LIBRE', -999, 'debit', 'Non rapproché')", (LIGNE_LIBRE, SOC))

def _dep(db, id_dep=DEP):
    from db.core import get_db_context
    with get_db_context() as conn:
        ligne = conn.execute("SELECT * FROM depenses WHERE id_depense = ?", (id_dep,)).fetchone()
        return dict(ligne) if ligne else None

def _tout(db):
    return {'depenses': _sql(db, "SELECT * FROM depenses ORDER BY id_depense"),
            'releve': _sql(db, "SELECT * FROM releve_bancaire ORDER BY id_ligne"),
            'journal': _sql(db, "SELECT COUNT(*) FROM journal_audit"),
            'flux': _sql(db, "SELECT COUNT(*) FROM flux_financiers")}

def _alertes(reponse):
    soup = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')
    return [' '.join(a.get_text(' ').split()) for a in soup.select('div.alert[role=alert]')]

def _poster(app, url=URL, **options):
    return app.post(url, data=options.pop('data', {}), **options)

def test_ar_la_ligne_de_releve_redevient_libre(app_test, db_test):
    _semis(db_test)
    r = _poster(app_test)
    assert r.status_code == 302
    assert _sql(db_test, "SELECT statut, id_transaction, id_transaction_matched FROM releve_bancaire WHERE id_ligne = ?",
                (LIGNE,)) == [('Non rapproché', '', '')]

def test_ar_la_depense_n_est_changee_qu_en_rapproche_et_ligne(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    avant = _dep(db_test)
    assert avant['rapproche'] == 1 and avant['id_ligne_bancaire'] == LIGNE and avant['archive'] == 0
    _poster(app_test)
    apres = _dep(db_test)
    differences = {c for c in avant if avant[c] != apres[c]}
    assert differences == {'rapproche', 'id_ligne_bancaire'}, differences
    assert apres['rapproche'] == 0 and apres['id_ligne_bancaire'] == '' and apres['archive'] == 0

def test_ar_rien_d_autre_ne_change(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    avant = _tout(db_test)
    _poster(app_test)
    apres = _tout(db_test)
    assert [l for l in apres['depenses'] if l[0] == AUTRE] == [l for l in avant['depenses'] if l[0] == AUTRE]
    assert [l for l in apres['releve'] if l[0] != LIGNE] == [l for l in avant['releve'] if l[0] != LIGNE]
    assert apres['flux'] == avant['flux']
    assert apres['journal'] == [(avant['journal'][0][0] + 1,)]

def test_ar_trace_au_journal_avant_apres(app_test, db_test):
    _semis(db_test)
    _poster(app_test)
    lignes = _sql(db_test, "SELECT type_action, entite_type, entite_id, detail_avant, detail_apres, est_automatique, id_societe "
                           "FROM journal_audit WHERE entite_id = ?", (DEP,))
    assert len(lignes) == 1
    type_action, entite, ident, avant, apres, auto, societe = lignes[0]
    assert (type_action, entite, ident, auto, societe) == ('ANNULER_RAPPROCHEMENT', 'depense', DEP, 0, SOC)
    assert json.loads(avant) == {'rapproche': 1, 'id_ligne_bancaire': LIGNE, 'statut_ligne': 'Rapproché'}
    assert json.loads(apres) == {'rapproche': 0, 'id_ligne_bancaire': '', 'statut_ligne': 'Non rapproché'}

def test_ar_la_depense_reste_visible_et_n_est_pas_archivee(app_test, db_test):
    _semis(db_test)
    assert _poster(app_test).status_code == 302
    assert _sql(db_test, "SELECT statut FROM releve_bancaire WHERE id_ligne = ?", (LIGNE,)) == [('Non rapproché',)]
    assert _dep(db_test)['rapproche'] == 0
    assert _sql(db_test, "SELECT archive, date_archive FROM depenses WHERE id_depense = ?", (DEP,))[0][0] == 0
    page = app_test.get(f'/depenses?id_societe={SOC}').get_data(as_text=True)
    assert "Honoraires D&#39;A." in page or "Honoraires D'A." in page

def test_ar_message_de_succes_et_redirection_vers_la_liste(app_test, db_test):
    _semis(db_test)
    r = _poster(app_test)
    assert r.status_code == 302 and '/depenses' in r.headers['Location']
    assert any('Rapprochement annulé' in a and 'est de nouveau à traiter' in a for a in _alertes(app_test.get(r.headers['Location'])))

def test_ar_page_perimee_le_second_envoi_ne_change_rien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _poster(app_test)
    avant = _tout(db_test)
    r = _poster(app_test)
    assert r.status_code == 302
    assert _tout(db_test) == avant
    assert any("n'est pas rapprochée" in a and "Rien n'a été modifié" in a for a in _alertes(app_test.get(r.headers['Location'])))

def _incoherence_ligne_dit_autre_depense(db):
    _sql(db, "UPDATE releve_bancaire SET id_transaction = ?, id_transaction_matched = ? WHERE id_ligne = ?", (AUTRE, AUTRE, LIGNE))

def _incoherence_deux_identifiants_differents(db):
    _sql(db, "UPDATE releve_bancaire SET id_transaction_matched = ? WHERE id_ligne = ?", (AUTRE, LIGNE))

def _incoherence_ligne_d_une_autre_societe(db):
    _sql(db, "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal) VALUES ('SOC-AR-2', 'Autre', 'LMNP')")
    _sql(db, "UPDATE releve_bancaire SET id_societe = 'SOC-AR-2' WHERE id_ligne = ?", (LIGNE,))

def _incoherence_statut_non_rapproche(db):
    _sql(db, "UPDATE releve_bancaire SET statut = 'Non rapproché' WHERE id_ligne = ?", (LIGNE,))

def _incoherence_depense_pas_rapprochee_mais_ligne_posee(db):
    _sql(db, "UPDATE depenses SET rapproche = 0 WHERE id_depense = ?", (DEP,))

def _incoherence_une_autre_depense_vivante_porte_la_ligne(db):
    _sql(db, "UPDATE depenses SET id_ligne_bancaire = ? WHERE id_depense = ?", (LIGNE, AUTRE))

def _incoherence_ligne_disparue(db):
    _sql(db, "DELETE FROM releve_bancaire WHERE id_ligne = ?", (LIGNE,))

INCOHERENCES = [
    _incoherence_ligne_dit_autre_depense, _incoherence_deux_identifiants_differents,
    _incoherence_ligne_d_une_autre_societe, _incoherence_statut_non_rapproche,
    _incoherence_depense_pas_rapprochee_mais_ligne_posee, _incoherence_une_autre_depense_vivante_porte_la_ligne,
    _incoherence_ligne_disparue,
]

@pytest.mark.parametrize('incoherence', INCOHERENCES, ids=lambda f: f.__name__.replace('_incoherence_', ''))
def test_ar_lien_incoherent_refuse_sans_rien_ecrire(app_test, db_test, incoherence):
    _semis(db_test)
    incoherence(db_test)
    avant = _tout(db_test)
    r = _poster(app_test)
    assert r.status_code == 302
    assert _tout(db_test) == avant
    assert any(a.startswith(DEBUT_REFUS_LIEN) and a.endswith("Rien n'a été modifié.")
               for a in _alertes(app_test.get(r.headers['Location'])))

@pytest.mark.parametrize('incoherence', INCOHERENCES, ids=lambda f: f.__name__.replace('_incoherence_', ''))
def test_ar_parite_avec_l_archivage_les_deux_gestes_lisent_le_meme_lien(app_test, db_test, incoherence):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    incoherence(db_test)
    avant = _tout(db_test)
    r = app_test.post(f'/depenses/{DEP}/supprimer', data={})
    assert r.status_code == 302 and _tout(db_test) == avant
    assert any(a.startswith('Archivage refusé : le lien entre cette dépense et la banque est incohérent')
               for a in _alertes(app_test.get(r.headers['Location'])))

def test_ar_temoin_semis_coherent_est_accepte(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    assert _poster(app_test).status_code == 302
    assert _dep(db_test)['rapproche'] == 0

def test_ar_depense_non_rapprochee_rien_a_annuler(app_test, db_test):
    _semis(db_test)
    _sql(db_test, "UPDATE depenses SET rapproche = 0, id_ligne_bancaire = '' WHERE id_depense = ?", (DEP,))
    _sql(db_test, "UPDATE releve_bancaire SET statut = 'Non rapproché', id_transaction = '', id_transaction_matched = '' "
                  "WHERE id_ligne = ?", (LIGNE,))
    avant = _tout(db_test)
    r = _poster(app_test)
    assert _tout(db_test) == avant
    assert any("n'est pas rapprochée" in a and "Rien n'a été modifié" in a for a in _alertes(app_test.get(r.headers['Location'])))

def test_ar_depense_archivee_refusee(app_test, db_test):
    _semis(db_test)
    _sql(db_test, "UPDATE depenses SET archive = 1 WHERE id_depense = ?", (DEP,))
    avant = _tout(db_test)
    r = _poster(app_test)
    assert _tout(db_test) == avant
    assert any('archivée' in a and "Rien n'a été modifié" in a for a in _alertes(app_test.get(r.headers['Location'])))

def test_ar_depense_inconnue_donne_404(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    assert _poster(app_test).status_code == 302
    assert _dep(db_test)['rapproche'] == 0
    assert _poster(app_test, url='/depenses/INCONNUE/annuler-rapprochement').status_code == 404

def test_ar_part_de_facture_repartie_refusee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _sql(db_test, "INSERT INTO factures_reparties (id_facture, date_paiement, categorie, montant_total, id_societe_payeuse, cle) "
                  "VALUES ('FACT-AR', '2026-03-05', 'Honoraires (comptable / avocat)', 1229, ?, 'montants')", (SOC,))
    _sql(db_test, "DELETE FROM depenses WHERE id_depense = ?", (DEP,))
    _sql(db_test, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, "
                  "archive, rapproche, id_ligne_bancaire, id_facture_repartie, rang_repartition) VALUES "
                  "(?, '2026-03-05', 'Honoraires (comptable / avocat)', 'Part D''A.', 1229, ?, ?, 0, 0, 1, ?, 'FACT-AR', 1)",
         (DEP, SOC, BIEN, LIGNE))
    avant = _tout(db_test)
    r = _poster(app_test)
    assert _tout(db_test) == avant
    assert any('annulez la répartition' in a and "Rien n'a été modifié" in a for a in _alertes(app_test.get(r.headers['Location'])))

def test_ar_get_refuse(app_test, db_test):
    _semis(db_test)
    avant = _tout(db_test)
    assert app_test.get(URL).status_code == 405
    assert _tout(db_test) == avant

def test_ar_csrf_actif_un_envoi_sans_jeton_est_refuse(app_test, db_test):
    _semis(db_test)
    app_test.application.config['WTF_CSRF_ENABLED'] = True
    avant = _tout(db_test)
    r = _poster(app_test)
    assert r.status_code == 400
    assert _tout(db_test) == avant

def _formulaires(page, action):
    soup = BeautifulSoup(page, 'html.parser')
    return [f for f in soup.select('form') if f.get('action', '').endswith(action)]

def _confirmation(formulaire):
    """Documentation retirée de la version publique."""
    attribut = formulaire['onsubmit']
    m = re.fullmatch(r'return confirm\((".*")\)', attribut, flags=re.S)
    assert m, attribut
    return json.loads(m.group(1))

def test_ar_liste_porte_le_bouton_seulement_pour_une_depense_rapprochee(app_test, db_test):
    _semis(db_test)
    page = app_test.get(f'/depenses?id_societe={SOC}').get_data(as_text=True)
    assert len(_formulaires(page, f'/depenses/{DEP}/annuler-rapprochement')) == 1
    assert len(_formulaires(page, f'/depenses/{AUTRE}/annuler-rapprochement')) == 1
    _sql(db_test, "UPDATE depenses SET rapproche = 0, id_ligne_bancaire = '' WHERE id_depense = ?", (AUTRE,))
    page = app_test.get(f'/depenses?id_societe={SOC}').get_data(as_text=True)
    assert len(_formulaires(page, f'/depenses/{DEP}/annuler-rapprochement')) == 1
    assert _formulaires(page, f'/depenses/{AUTRE}/annuler-rapprochement') == []

def test_ar_confirmation_nomme_la_depense_et_le_montant_et_se_lit_en_javascript(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    page = app_test.get(f'/depenses?id_societe={SOC}').get_data(as_text=True)
    (formulaire,) = _formulaires(page, f'/depenses/{DEP}/annuler-rapprochement')
    texte = _confirmation(formulaire)
    assert "Honoraires D'A." in texte and '12,29' in texte
    assert 'ligne du relevé' in texte and 'reste enregistrée' in texte
    assert formulaire['method'].lower() == 'post'
    assert formulaire.select_one('input[name=csrf_token]') is not None

def test_ar_fiche_de_la_depense_porte_le_meme_bouton(app_test, db_test):
    _semis(db_test)
    page = app_test.get(f'/depenses/{DEP}/modifier').get_data(as_text=True)
    (formulaire,) = _formulaires(page, f'/depenses/{DEP}/annuler-rapprochement')
    assert "Honoraires D'A." in _confirmation(formulaire)
    _sql(db_test, "UPDATE depenses SET rapproche = 0, id_ligne_bancaire = '' WHERE id_depense = ?", (DEP,))
    page = app_test.get(f'/depenses/{DEP}/modifier').get_data(as_text=True)
    assert _formulaires(page, f'/depenses/{DEP}/annuler-rapprochement') == []

def test_ar_le_formulaire_rendu_poste_et_annule(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    page = app_test.get(f'/depenses?id_societe={SOC}').get_data(as_text=True)
    (formulaire,) = _formulaires(page, f'/depenses/{DEP}/annuler-rapprochement')
    champs = {c['name']: c.get('value', '') for c in formulaire.select('input[name]')}
    r = app_test.post(formulaire['action'], data=champs)
    assert r.status_code == 302
    assert _dep(db_test)['rapproche'] == 0
    assert _sql(db_test, "SELECT statut FROM releve_bancaire WHERE id_ligne = ?", (LIGNE,)) == [('Non rapproché',)]
