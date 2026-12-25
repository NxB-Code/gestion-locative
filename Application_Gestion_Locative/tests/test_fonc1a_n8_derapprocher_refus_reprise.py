"""Documentation retirée de la version publique."""
import sqlite3

import pytest
from markupsafe import escape

from db.point_de_reprise import message_paiement
from tests.test_fonc1a_c2_derapprocher import (
    FLUX, LIGNE, LOC, PARTIE, _a_la_main, _formulaire, _poster, _rapprocher, _semis)
from tests.test_bic_a_recettes_dues import _sql

REPRISE = '2026-04'
CARTE = {'origine': 'carte', 'carte_noeud': f'locataire:{LOC}'}

def _tout(db):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    try:
        etat = {}
        for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"):
            try:
                etat[table] = conn.execute(f'SELECT * FROM "{table}" ORDER BY rowid').fetchall()
            except sqlite3.OperationalError:
                etat[table] = sorted(conn.execute(f'SELECT * FROM "{table}"').fetchall(), key=repr)
        return etat
    finally:
        conn.close()

def _texte_attendu(raison):
    return ("Le rapprochement n'est pas annulé : le paiement enregistré par ce rapprochement ne peut pas être retiré. "
            f"{raison} Rien n'a été modifié. "
            f'<a href="/flux/{FLUX}/paiement" class="alert-link">Voir les paiements de ce loyer</a>.')

def _annuler(app, carte=False):
    """Documentation retirée de la version publique."""
    with app.session_transaction() as session:
        session.pop('_flashes', None)
    if carte:
        reponse = app.post(f'/flux/{FLUX}/derapprocher', data=CARTE)
    else:
        reponse = _poster(app, _formulaire(app, f'/flux/{FLUX}/modifier', 'form#flux-annuler-rapprochement'))
    with app.session_transaction() as session:
        flashes = [(categorie, str(message)) for categorie, message in session.get('_flashes', [])]
    return reponse, flashes

def _verifier_le_refus(app, db, raison, carte=False):
    avant = _tout(db)
    reponse, flashes = _annuler(app, carte)
    assert reponse.status_code == 302
    attendu = f'/flux/{FLUX}/modifier?origine=carte&carte_noeud=locataire:{LOC}' if carte else '/flux'
    assert reponse.headers['Location'] == attendu
    assert flashes == [('danger', _texte_attendu(escape(raison)))], flashes
    assert _tout(db) == avant

def _total(app, db):
    _semis(db)
    _rapprocher(app)

@pytest.mark.parametrize('carte', [False, True], ids=['fiche', 'carte'])
def test_n8_refus_de_reprise_paiement_total_rien_n_est_ecrit(app_test, db_test, carte):
    _total(app_test, db_test)
    _sql(db_test, "UPDATE locataires SET mois_reprise = ? WHERE id_locataire = ?", (REPRISE, LOC))
    assert _sql(db_test, "SELECT rapproche FROM flux_financiers WHERE id_transaction = ?", (FLUX,)) == [(1,)]
    assert _sql(db_test, "SELECT COUNT(*) FROM flux_paiements_details WHERE id_transaction = ?", (FLUX,)) == [(1,)]
    _verifier_le_refus(app_test, db_test, message_paiement(REPRISE), carte)

def test_n8_refus_de_reprise_paiement_partiel_apres_un_paiement_saisi(app_test, db_test):
    _semis(db_test, montant=PARTIE)
    _a_la_main(app_test)
    _rapprocher(app_test)
    _sql(db_test, "UPDATE locataires SET mois_reprise = ? WHERE id_locataire = ?", (REPRISE, LOC))
    assert _sql(db_test, "SELECT COUNT(*) FROM flux_paiements_details WHERE id_transaction = ?", (FLUX,)) == [(2,)]
    _verifier_le_refus(app_test, db_test, message_paiement(REPRISE))

def test_n8_refus_de_reprise_ligne_liee_par_id_transaction_matched_seul(app_test, db_test):
    _total(app_test, db_test)
    _sql(db_test, "UPDATE releve_bancaire SET id_transaction = '' WHERE id_ligne = ?", (LIGNE,))
    _sql(db_test, "UPDATE locataires SET mois_reprise = ? WHERE id_locataire = ?", (REPRISE, LOC))
    _verifier_le_refus(app_test, db_test, message_paiement(REPRISE))

def test_n8_temoin_reprise_au_mois_du_loyer_l_annulation_reussit(app_test, db_test):
    _total(app_test, db_test)
    _sql(db_test, "UPDATE locataires SET mois_reprise = '2026-03' WHERE id_locataire = ?", (LOC,))
    reponse, flashes = _annuler(app_test)
    assert reponse.status_code == 302 and reponse.headers['Location'] == '/flux'
    assert [c for c, _ in flashes] == ['success'] and "Rapprochement annulé." in flashes[0][1]
    assert _sql(db_test, "SELECT rapproche FROM flux_financiers WHERE id_transaction = ?", (FLUX,)) == [(0,)]

def test_n8_loyer_archive_et_rapproche_avant_la_reprise_le_refus_dit_la_reprise_pas_l_archivage(app_test, db_test):
    """Documentation retirée de la version publique."""
    _total(app_test, db_test)
    _sql(db_test, "UPDATE flux_financiers SET archive = 1 WHERE id_transaction = ?", (FLUX,))
    _sql(db_test, "UPDATE locataires SET mois_reprise = ? WHERE id_locataire = ?", (REPRISE, LOC))
    _verifier_le_refus(app_test, db_test, message_paiement(REPRISE))
