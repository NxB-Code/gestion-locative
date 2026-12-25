"""Documentation retirée de la version publique."""
import sqlite3

from tests.test_doc1_s2b_bilan_sortie import LOC, _texte, sortie  # noqa: F401
from tests.test_doc1_s2c_detail_dg import _poster

ALERTE = ("100,00 € gardés de plus que ce qui est dû : corrigez la retenue. Provision en attendant les comptes de la "
          "copropriété ? Écrivez-le dans le motif, sur la page du dépôt : « Provision sur charges, en attendant "
          "les comptes de la copropriété ». Loyer noté payé avec la somme gardée, sans rien reçu du locataire ? "
          "Mettez-la dans « Autres retenues ».")
DEBUT_ALERTE = "gardés de plus que ce qui est dû"
REPERE_FICHE = "Calcul de la restitution"
REPERE_BILAN = "Synthèse — Solde de tout compte"

def _semer_dette(client):

    r = client.post("/flux/ajouter", data={
        "id_transaction": "flux_d1s2c_rl", "id_locataire": LOC, "mois_facturation": "2026-02",
        "loyer_hc_appele": "100", "charges_appelees": "0", "total_encaisse_reel": "0"})
    assert r.status_code in (302, 303), r.status_code

def _enregistrer(client, **detail):
    champs = dict(montant_dg="800.00", retenue_loyers="", retenue_degradations="", retenue_nettoyage="",
                  retenue_autres="", date_remise_cles="2026-03-31", statut="En cours")
    champs.update(detail)
    r = _poster(client, **champs)
    assert r.status_code in (302, 303), r.status_code

def _pages(client):
    fiche = client.get(f"/dg/{LOC}")
    bilan = client.get(f"/locataires/{LOC}/sortie/bilan")
    assert fiche.status_code == 200 and bilan.status_code == 200
    return _texte(fiche.get_data(as_text=True)), _texte(bilan.get_data(as_text=True))

def _lignes(db):
    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT retenue_loyers, deductions FROM restitutions_dg WHERE id_locataire = ?",
                            (LOC,)).fetchall()
    finally:
        conn.close()

def test_retenue_sans_loyer_du_alerte_sur_la_fiche_et_le_bilan_et_la_ligne_est_ecrite(sortie, app_test):
    _enregistrer(app_test, retenue_loyers="100")
    assert _lignes(sortie) == [(10000, 10000)]
    fiche, bilan = _pages(app_test)
    assert REPERE_FICHE in fiche and REPERE_BILAN in bilan
    assert fiche.count(ALERTE) == 1
    assert bilan.count(ALERTE) == 1

def test_retenue_couverte_par_un_loyer_du_aucune_alerte(sortie, app_test):
    _semer_dette(app_test)
    _enregistrer(app_test, retenue_loyers="100")
    assert _lignes(sortie) == [(10000, 10000)]
    fiche, bilan = _pages(app_test)
    assert REPERE_FICHE in fiche and REPERE_BILAN in bilan
    assert DEBUT_ALERTE not in fiche and DEBUT_ALERTE not in bilan

def test_retenue_sur_loyers_nulle_aucune_alerte(sortie, app_test):
    _enregistrer(app_test, retenue_degradations="75")
    assert _lignes(sortie) == [(0, 7500)]
    fiche, bilan = _pages(app_test)
    assert REPERE_FICHE in fiche and REPERE_BILAN in bilan
    assert DEBUT_ALERTE not in fiche and DEBUT_ALERTE not in bilan
