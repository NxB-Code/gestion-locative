"""Documentation retirée de la version publique."""
import pytest

from db import journal_clotures as jc
from tests.ec1a_outils import SOC, flux, semis_simple, sql
from tests.test_ec1c_gestes_paiement import (
    CLE_2025, JOURS, URL_DEPOTS, _etat, _flashes, _page, _reponses_journal, _reposter)

LIGNE = 'BK-EC'
URL_GESTE = '/flux/F25/derapprocher'
TITRE_GESTE = 'annuler ce rapprochement'
JOUR_AVANT_LIMITE_2072 = '2026-03-15'

TEXTE_AVALE_CERTAIN = "Le rapprochement n'a pas été annulé : l'enregistrement a échoué et rien n'a été modifié. Vous pouvez réessayer."
TEXTE_AVALE_INATTENDU = "Erreur inattendue. Veuillez réessayer."

@pytest.fixture(params=JOURS)
def jour(request):
    return request.param

def _semis_rapproche(app_test, db_test, monkeypatch, jour):
    monkeypatch.setattr(jc, 'aujourdhui_defaut', lambda: jour)
    monkeypatch.setattr('routes.comptabilite._aujourdhui_declarations', lambda: jour)
    semis_simple(db_test)
    flux(db_test, 'F25', 'LOC-EC', '2025-12', encaisse=65000, date_encaissement='')
    sql(db_test, "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, mode_paiement, "
                 "reference_paiement) VALUES ('F25', '2025-12-28', 65000, 'Virement bancaire', ?)",
        (f'Rapprochement manuel #{LIGNE}',))
    sql(db_test, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, statut, "
                 "id_transaction, id_transaction_matched) VALUES (?, ?, '2025-12-28', 'VIR P.H.', 65000, 'credit', "
                 "'Rapproché', 'F25', 'F25')", (LIGNE, SOC))
    sql(db_test, "UPDATE flux_financiers SET rapproche = 1 WHERE id_transaction = 'F25'")
    return db_test

@pytest.fixture
def declare(app_test, db_test, monkeypatch, jour):
    """Documentation retirée de la version publique."""
    _semis_rapproche(app_test, db_test, monkeypatch, jour)
    r = app_test.post(f"{URL_DEPOTS}/{SOC}/ajouter", data={'periode': '2072|2025-01-01|2025-12-31', 'date_depot': '2026-05-20'})
    assert r.status_code == 302
    return db_test

@pytest.fixture
def ouvert(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    return _semis_rapproche(app_test, db_test, monkeypatch, JOUR_AVANT_LIMITE_2072)

def _etat_du_rapprochement(db):
    loyer = sql(db, "SELECT rapproche FROM flux_financiers WHERE id_transaction = 'F25'")
    ligne = sql(db, "SELECT statut, id_transaction, id_transaction_matched FROM releve_bancaire WHERE id_ligne = ?", (LIGNE,))
    paiements = sql(db, "SELECT reference_paiement, montant_paye FROM flux_paiements_details WHERE id_transaction = 'F25'")
    return loyer, ligne, paiements

ETAT_RAPPROCHE = ([(1,)], [('Rapproché', 'F25', 'F25')], [(f'Rapprochement manuel #{LIGNE}', 65000)])

def _verifier_semis(db):
    assert _etat_du_rapprochement(db) == ETAT_RAPPROCHE

def _verifier_defait(db):
    loyer, ligne, paiements = _etat_du_rapprochement(db)
    assert loyer == [(0,)]
    assert ligne == [('Non rapproché', None, None)]
    assert paiements == []

def test_annuler_rapprochement_sans_reponse_pose_la_question_et_n_ecrit_rien(app_test, declare):
    _verifier_semis(declare)
    app_test.get('/flux')
    avant = _etat(declare)
    r = app_test.post(URL_GESTE)
    assert r.status_code == 200
    page = _page(r)
    assert 'Exercice déjà déclaré' in page
    assert f"Vous allez {TITRE_GESTE} : une question se pose d'abord sur la déclaration déjà faite." in page
    assert '2072 des revenus de 2025' in page and 'déposée le 20/05/2026' in page
    _verifier_semis(declare)
    assert _etat(declare) == avant

def test_annuler_rapprochement_reponse_donnee_ecrit_et_trace(app_test, declare):
    question = app_test.post(URL_GESTE)
    assert question.status_code == 200
    r = _reposter(app_test, question, {CLE_2025: 'plus_exacte'})
    assert r.status_code == 302
    _verifier_defait(declare)
    ligne, = _reponses_journal(declare)
    assert (ligne['nature'], ligne['periode_debut'], ligne['periode_fin']) == ('2072', '2025-01-01', '2025-12-31')
    assert (ligne['delta_centimes'], ligne['reponse']) == (-60000, 'plus_exacte')
    assert sql(declare, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'derapprochement'") == [(1,)]

def test_annuler_rapprochement_exercice_ouvert_aucune_question(app_test, ouvert):
    """Documentation retirée de la version publique."""
    r = app_test.post(URL_GESTE)
    assert r.status_code == 302
    assert 'Exercice déjà déclaré' not in r.get_data(as_text=True)
    _verifier_defait(ouvert)
    assert sql(ouvert, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'declaration_reponse'") == [(0,)]
    assert sql(ouvert, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'derapprochement'") == [(1,)]

def test_annuler_rapprochement_question_jamais_avalee(app_test, declare):
    r = app_test.post(URL_GESTE)
    assert r.status_code == 200
    page = _page(r)
    assert TITRE_GESTE in page
    assert TEXTE_AVALE_CERTAIN not in page and TEXTE_AVALE_INATTENDU not in page
    assert not any(TEXTE_AVALE_CERTAIN in m or TEXTE_AVALE_INATTENDU in m for _, m in _flashes(app_test))

URL_GESTE_APPROX = f'/rapprochement/{LIGNE}/annuler'
STATUT_APPROX = 'Rapproché (approx)'
REFERENCE_APPROX = f'Rapprochement auto #{LIGNE}'
ETAT_APPROCHE = ([(1,)], [(STATUT_APPROX, 'F25', 'F25')], [(REFERENCE_APPROX, 65000)])

TEXTE_AVALE_APPROX_CERTAIN = "Le rapprochement n'a pas été annulé : l'enregistrement a échoué et rien n'a été modifié. Vous pouvez réessayer."
TEXTE_AVALE_APPROX_INCERTAIN = ("Résultat à vérifier : l'opération peut être enregistrée en tout ou partie. "
                                "Consultez les données enregistrées avant une nouvelle saisie ; ne répétez pas cet envoi.")

@pytest.fixture
def declare_approche(app_test, db_test, monkeypatch, jour):
    """Documentation retirée de la version publique."""
    _semis_rapproche(app_test, db_test, monkeypatch, jour)
    sql(db_test, "UPDATE releve_bancaire SET statut = ?, score_confiance = 70 WHERE id_ligne = ?", (STATUT_APPROX, LIGNE))
    sql(db_test, "UPDATE flux_paiements_details SET reference_paiement = ? WHERE id_transaction = 'F25'", (REFERENCE_APPROX,))
    r = app_test.post(f"{URL_DEPOTS}/{SOC}/ajouter", data={'periode': '2072|2025-01-01|2025-12-31', 'date_depot': '2026-05-20'})
    assert r.status_code == 302
    return db_test

def _verifier_semis_approche(db):
    assert _etat_du_rapprochement(db) == ETAT_APPROCHE

def test_annuler_rapprochement_approche_sans_reponse_page_et_rien_d_ecrit(app_test, declare_approche):
    """Documentation retirée de la version publique."""
    _verifier_semis_approche(declare_approche)
    app_test.get('/flux')
    avant = _etat(declare_approche)
    r = app_test.post(URL_GESTE_APPROX)
    assert r.status_code == 200
    page = _page(r)
    assert 'Exercice déjà déclaré' in page
    assert f"Vous allez {TITRE_GESTE} : une question se pose d'abord sur la déclaration déjà faite." in page
    assert '2072 des revenus de 2025' in page and 'déposée le 20/05/2026' in page
    _verifier_semis_approche(declare_approche)
    assert _etat(declare_approche) == avant

def test_annuler_rapprochement_approche_navigation_unifiee(app_test, declare_approche):
    """Documentation retirée de la version publique."""
    app_test.get('/flux')
    avant = _etat(declare_approche)
    r = app_test.post(URL_GESTE_APPROX, data={'nav_formulaire': 'F-SL7A'}, headers={'X-Navigation-Unifiee': '1'})
    corps = r.get_json()
    assert corps['etat'] == 'confirmation' and corps['formulaire'] == 'F-SL7A'
    assert corps['formulaire_html']
    _verifier_semis_approche(declare_approche)
    assert _etat(declare_approche) == avant

def test_annuler_rapprochement_approche_reponse_donnee_ecrit_et_trace(app_test, declare_approche):
    """Documentation retirée de la version publique."""
    question = app_test.post(URL_GESTE_APPROX)
    assert question.status_code == 200
    r = _reposter(app_test, question, {CLE_2025: 'plus_exacte'})
    assert r.status_code == 302
    _verifier_defait(declare_approche)
    ligne, = _reponses_journal(declare_approche)
    assert (ligne['nature'], ligne['periode_debut'], ligne['periode_fin']) == ('2072', '2025-01-01', '2025-12-31')
    assert (ligne['delta_centimes'], ligne['reponse']) == (-60000, 'plus_exacte')
    assert sql(declare_approche, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'derapprochement'") == [(1,)]

def test_annuler_rapprochement_approche_question_jamais_avalee(app_test, declare_approche):
    """Documentation retirée de la version publique."""
    r = app_test.post(URL_GESTE_APPROX)
    assert r.status_code == 200
    page = _page(r)
    assert TITRE_GESTE in page
    assert TEXTE_AVALE_APPROX_CERTAIN not in page and TEXTE_AVALE_APPROX_INCERTAIN not in page
    assert not any(TEXTE_AVALE_APPROX_CERTAIN in m or TEXTE_AVALE_APPROX_INCERTAIN in m for _, m in _flashes(app_test))
