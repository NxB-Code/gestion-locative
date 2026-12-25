"""Documentation retirée de la version publique."""
import re

import pytest
from bs4 import BeautifulSoup

from db.core import get_db_context
from db.operations import paiement_du_rapprochement
from tests.test_bic_a_recettes_dues import _bien, _flux, _locataire, _societe, _sql

SOC, BIEN, LOC, LIGNE = 'SOC-C2B', 'BIEN-C2B', 'LOC-C2B', 'BK-C2B'
FLUX = 'FLX-LOC-C2B-2026-03'
MONTANT = 64123
PARTIE = 54123

def _semis(db, montant=MONTANT):
    _societe(db, SOC, 'LMNP', 0)
    _bien(db, BIEN, SOC)
    _locataire(db, LOC, BIEN)
    _sql(db, "UPDATE locataires SET identite_complete = 'Camille Exemple' WHERE id_locataire = ?", (LOC,))
    _flux(db, LOC, '2026-03', loyer=60000, charges=4123)
    _sql(db, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, statut, "
             "id_transaction, id_transaction_matched) VALUES (?, ?, '2026-03-05', 'VIR LOYER MARS', ?, 'credit', "
             "'Non rapproché', '', '')", (LIGNE, SOC, montant))

def _a_la_main(app, montant=10000, mode='Espèces'):
    """Documentation retirée de la version publique."""
    page = app.get(f'/flux/{FLUX}/paiement').get_data(as_text=True)
    jeton = re.search(r'name="soumission_paiement" value="([0-9a-f]{32})"', page).group(1)
    r = app.post(f'/flux/{FLUX}/paiement', data={
        'montant': f'{montant / 100:.2f}', 'date_paiement': '2026-03-02', 'mode_paiement': mode,
        'reference_paiement': 'Remis en main propre', 'notes': '', 'soumission_paiement': jeton})
    assert r.status_code == 302
    app.get(r.headers['Location'])

def _marquer_paye(app, jour='2026-03-03'):
    """Documentation retirée de la version publique."""
    r = app.post(f'/flux/{FLUX}/marquer_paye', data={'date_encaissement': jour})
    assert r.status_code == 302
    app.get(r.headers['Location'])

def _rapprocher(app):
    r = app.post(f'/rapprochement/{LIGNE}/matcher', data={'id_transaction': FLUX})
    assert r.status_code == 302
    app.get(r.headers['Location'])

def _etat_loyer(db):
    return _sql(db, "SELECT rapproche, total_encaisse_reel, statut_paiement, total_appele FROM flux_financiers "
                    "WHERE id_transaction = ?", (FLUX,))[0]

def _paiements(db):
    return _sql(db, "SELECT reference_paiement, montant_paye FROM flux_paiements_details WHERE id_transaction = ? ORDER BY id",
                (FLUX,))

def _ligne(db):
    return _sql(db, "SELECT statut, id_transaction, id_transaction_matched FROM releve_bancaire WHERE id_ligne = ?", (LIGNE,))

def _formulaire(app, url, id_formulaire):
    soup = BeautifulSoup(app.get(url).get_data(as_text=True), 'html.parser')
    form = soup.select_one(id_formulaire)
    assert form is not None, f"{id_formulaire} absent de {url}"
    return form

def _poster(app, form):
    return app.post(form['action'], data={i['name']: i.get('value', '') for i in form.select('input[name]')})

def _regime_ir_par_la_fiche_de_la_societe(app, db):
    """Documentation retirée de la version publique."""
    soup = BeautifulSoup(app.get(f'/societes/{SOC}/modifier').get_data(as_text=True), 'html.parser')
    select = soup.select_one('select[name=regime_fiscal]')
    assert select is not None, 'champ « Régime fiscal » absent de la fiche de la société'
    form = select.find_parent('form')
    donnees = {}
    for champ in form.select('input[name], textarea, select'):
        nom = champ.get('name')
        if not nom:
            continue
        if champ.name == 'textarea':
            donnees[nom] = champ.get_text()
        elif champ.name == 'select':
            choisie = champ.select_one('option[selected]') or champ.select_one('option')
            donnees[nom] = '' if choisie is None else choisie.get('value', choisie.get_text())
        elif champ.get('type') in ('checkbox', 'radio'):
            if champ.has_attr('checked'):
                donnees[nom] = champ.get('value', 'on')
        elif champ.get('type') not in ('file', 'submit', 'button'):
            donnees[nom] = champ.get('value', '')
    donnees['regime_fiscal'] = 'IR'
    reponse = app.post(f'/societes/{SOC}/modifier', data=donnees)
    assert reponse.status_code == 302
    app.get(reponse.headers['Location'])
    assert _sql(db, "SELECT regime_fiscal FROM societes WHERE id_societe = ?", (SOC,)) == [('IR',)]

def _annuler_par_la_fiche(app):
    """Documentation retirée de la version publique."""
    reponse = _poster(app, _formulaire(app, f'/flux/{FLUX}/modifier', 'form#flux-annuler-rapprochement'))
    reponse.alertes = _alertes(app, reponse)
    return reponse

def _alertes(app, reponse):
    soup = BeautifulSoup(app.get(reponse.headers['Location']).get_data(as_text=True), 'html.parser')
    return [(' '.join(a.get_text(' ').split()), [l['href'] for l in a.select('a.alert-link')])
            for a in soup.select('div.alert[role=alert]') if a.get('data-testid') != 'banque-a-verifier']

def _messages(app):
    """Documentation retirée de la version publique."""
    with app.session_transaction() as session:
        return [str(message) for _categorie, message in session.pop('_flashes', [])]

def _supprimer_ligne(app):
    return app.post(f'/rapprochement/{LIGNE}/supprimer', data={})

def test_b1_annuler_retire_le_paiement_du_rapprochement_et_retablit_l_etat_d_avant(app_test, db_test):
    _semis(db_test)
    avant = _etat_loyer(db_test)
    assert avant[:2] == (0, 0) and _paiements(db_test) == []
    _rapprocher(app_test)
    pendant = _etat_loyer(db_test)
    assert pendant[0] == 1 and pendant[1] == MONTANT and pendant[2] == 'Soldé'
    assert _paiements(db_test) == [(f'Rapprochement manuel #{LIGNE}', MONTANT)]
    assert _ligne(db_test) == [('Rapproché', FLUX, FLUX)]
    reponse = _annuler_par_la_fiche(app_test)
    assert reponse.status_code == 302
    assert any('Le paiement enregistré par ce rapprochement a été retiré.' in t for t, _ in reponse.alertes), reponse.alertes
    apres = _etat_loyer(db_test)
    assert apres == avant
    assert (apres[0], apres[1], apres[3]) == (0, 0, MONTANT)
    assert apres[2] != 'Soldé'
    assert _paiements(db_test) == []
    assert _ligne(db_test) == [('Non rapproché', None, None)]
    assert _sql(db_test, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'paiement_detail_supprime' "
                         "AND entite_id = ?", (FLUX,)) == [(1,)]

def test_b1_apres_l_annulation_la_ligne_se_supprime(app_test, db_test):
    _semis(db_test)
    _rapprocher(app_test)
    _annuler_par_la_fiche(app_test)
    assert _supprimer_ligne(app_test).status_code == 302
    assert _sql(db_test, "SELECT COUNT(*) FROM releve_bancaire WHERE id_ligne = ?", (LIGNE,)) == [(0,)]

def test_b1_la_confirmation_dit_que_le_paiement_sera_retire(app_test, db_test):
    _semis(db_test)
    _rapprocher(app_test)
    form = _formulaire(app_test, f'/flux/{FLUX}/modifier', 'form#flux-annuler-rapprochement')

    assert ("Annuler le rapprochement bancaire de ce loyer ? Le paiement enregistré par ce rapprochement sera aussi retiré, "
            "sauf s\\'il remplace votre « Marquer payé » : il est alors gardé.") in form['onsubmit']

def test_b1_un_paiement_saisi_a_la_main_reste_intact(app_test, db_test):
    _semis(db_test, montant=PARTIE)
    _a_la_main(app_test)
    avant = _etat_loyer(db_test)
    assert avant[:2] == (0, 10000) and _paiements(db_test) == [('Remis en main propre', 10000)]
    _rapprocher(app_test)
    assert _paiements(db_test) == [('Remis en main propre', 10000), (f'Rapprochement manuel #{LIGNE}', PARTIE)]
    assert _etat_loyer(db_test)[:3] == (1, MONTANT, 'Soldé')
    assert _annuler_par_la_fiche(app_test).status_code == 302
    assert _paiements(db_test) == [('Remis en main propre', 10000)]
    apres = _etat_loyer(db_test)
    assert apres == avant
    assert (apres[0], apres[1], apres[3]) == (0, 10000, MONTANT)
    assert apres[2] != 'Soldé'

def test_b1_marquer_paye_remplace_par_la_banque_le_paiement_est_garde_puis_l_issue_mene_a_la_suppression_de_la_ligne(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import LIBELLE_MARQUER_PAYE
    _semis(db_test)
    _marquer_paye(app_test)
    assert _paiements(db_test) == [(LIBELLE_MARQUER_PAYE, MONTANT)]
    assert _etat_loyer(db_test)[:3] == (0, MONTANT, 'Soldé')
    _rapprocher(app_test)
    assert _paiements(db_test) == [(f'Rapprochement manuel #{LIGNE}', MONTANT)]
    assert _sql(db_test, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'paiement_marquer_paye_remplace' "
                         "AND entite_id = ?", (FLUX,)) == [(1,)]
    assert _annuler_par_la_fiche(app_test).status_code == 302
    assert _paiements(db_test) == [(f'Rapprochement manuel #{LIGNE}', MONTANT)]
    assert _etat_loyer(db_test)[0] == 0 and _ligne(db_test) == [('Non rapproché', None, None)]
    r = _supprimer_ligne(app_test)
    assert r.status_code == 302
    assert _sql(db_test, "SELECT COUNT(*) FROM releve_bancaire WHERE id_ligne = ?", (LIGNE,)) == [(1,)]
    (texte, liens), = _alertes(app_test, r)
    assert 'paiement de 641,23 € enregistré sur le loyer de mars 2026 de Camille Exemple' in texte
    assert "Retirez d'abord ce paiement" in texte and "Rien n'a été supprimé." in texte
    assert liens == [f'/flux/{FLUX}/paiement']

    soup = BeautifulSoup(app_test.get(liens[0]).get_data(as_text=True), 'html.parser')
    formulaires = [f for f in soup.select('form') if f.get('action', '').endswith('/supprimer')
                   and f['action'].startswith(f'/flux/{FLUX}/paiement/')]
    assert len(formulaires) == 1
    assert _poster(app_test, formulaires[0]).status_code == 302
    assert _paiements(db_test) == [] and _etat_loyer(db_test)[1] == 0
    assert _supprimer_ligne(app_test).status_code == 302
    assert _sql(db_test, "SELECT COUNT(*) FROM releve_bancaire WHERE id_ligne = ?", (LIGNE,)) == [(0,)]

def test_b1_un_loyer_rapproche_ne_s_archive_pas_donc_le_retrait_n_est_jamais_refuse_pour_archivage(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _rapprocher(app_test)
    avant = _etat_loyer(db_test)
    r = app_test.post(f'/flux/{FLUX}/supprimer', data={})
    assert r.status_code == 302
    assert any("Impossible d'archiver un flux déjà rapproché bancairement." in m for m in _messages(app_test))
    assert _sql(db_test, "SELECT archive FROM flux_financiers WHERE id_transaction = ?", (FLUX,)) == [(0,)]
    assert _etat_loyer(db_test) == avant and _ligne(db_test) == [('Rapproché', FLUX, FLUX)]

def test_b1_garde_tant_que_la_ligne_est_liee_ni_corriger_ni_supprimer_le_paiement_de_la_banque(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _rapprocher(app_test)
    (id_detail,), = _sql(db_test, "SELECT id FROM flux_paiements_details WHERE id_transaction = ?", (FLUX,))
    avant = (_etat_loyer(db_test), _paiements(db_test), _ligne(db_test))
    for geste, donnees in (('corriger', {'montant': '600.00', 'date_paiement': '2026-03-09'}), ('supprimer', {})):
        r = app_test.post(f'/flux/{FLUX}/paiement/{id_detail}/{geste}', data=donnees)
        assert r.status_code == 302, geste
        assert any("annulez d'abord le rapprochement" in m for m in _messages(app_test)), geste
        assert (_etat_loyer(db_test), _paiements(db_test), _ligne(db_test)) == avant, geste

def test_b1_refus_du_retrait_l_annulation_est_refusee_en_entier_avec_son_issue(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _rapprocher(app_test)

    _regime_ir_par_la_fiche_de_la_societe(app_test, db_test)

    _sql(db_test, "UPDATE locataires SET mois_reprise = '2026-04' WHERE id_locataire = ?", (LOC,))
    empreinte = (_etat_loyer(db_test), _paiements(db_test), _ligne(db_test))
    assert empreinte[0][0] == 1 and empreinte[1] != []
    r = _annuler_par_la_fiche(app_test)
    assert r.status_code == 302
    assert (_etat_loyer(db_test), _paiements(db_test), _ligne(db_test)) == empreinte
    assert _sql(db_test, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'derapprochement'") == [(0,)]
    (texte, liens), = r.alertes
    assert "Le rapprochement n'est pas annulé" in texte and "Rien n'a été modifié." in texte
    assert liens == [f'/flux/{FLUX}/paiement']

    r2 = _supprimer_ligne(app_test)
    (texte2, liens2), = _alertes(app_test, r2)
    assert liens2 == [f'/flux/{FLUX}/modifier'] and _ligne(db_test) == [('Rapproché', FLUX, FLUX)]

def _detail(db, reference, montant=MONTANT, date='2026-03-05', mode='Virement bancaire'):
    _sql(db, "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, mode_paiement, "
             "reference_paiement) VALUES (?, ?, ?, ?, ?)", (FLUX, date, montant, mode, reference))

def _identifie(db, id_ligne=LIGNE):
    with get_db_context() as conn:
        paiement = paiement_du_rapprochement(conn, id_ligne, FLUX)
    return None if paiement is None else paiement['reference_paiement']

@pytest.mark.parametrize('reference', [f'Rapprochement manuel #{LIGNE}', f'Rapprochement auto #{LIGNE}'])
def test_b1_fonction_commune_reconnait_les_deux_references_quand_tout_concorde(db_test, reference):
    _semis(db_test)
    _sql(db_test, "UPDATE releve_bancaire SET id_transaction = ?, id_transaction_matched = ?", (FLUX, FLUX))
    _detail(db_test, reference)
    assert _identifie(db_test) == reference

@pytest.mark.parametrize('variante', ['montant', 'date', 'mode', 'autre_ligne', 'deux_paiements', 'ligne_non_liee'])
def test_b1_defense_inatteignable_par_les_ecrans_la_fonction_commune_au_moindre_ecart_ne_reconnait_rien(db_test, variante):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    liee = variante != 'ligne_non_liee'
    if liee:
        _sql(db_test, "UPDATE releve_bancaire SET id_transaction = ?, id_transaction_matched = ?", (FLUX, FLUX))
    reference = f'Rapprochement manuel #{LIGNE}'
    if variante == 'autre_ligne':
        reference = 'Rapprochement manuel #BK-AUTRE'
    _detail(db_test, reference,
            montant=MONTANT + 1 if variante == 'montant' else MONTANT,
            date='2026-03-06' if variante == 'date' else '2026-03-05',
            mode='Espèces' if variante == 'mode' else 'Virement bancaire')
    if variante == 'deux_paiements':
        _detail(db_test, f'Rapprochement auto #{LIGNE}')
    assert _identifie(db_test) is None

    _sql(db_test, "DELETE FROM flux_paiements_details")
    _sql(db_test, "UPDATE releve_bancaire SET id_transaction = ?, id_transaction_matched = ?", (FLUX, FLUX))
    _detail(db_test, f'Rapprochement manuel #{LIGNE}')
    assert _identifie(db_test) == f'Rapprochement manuel #{LIGNE}'
