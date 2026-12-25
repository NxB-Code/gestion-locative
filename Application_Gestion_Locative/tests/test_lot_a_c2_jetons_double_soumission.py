"""Documentation retirée de la version publique."""
import re
import sqlite3

import pytest

MAUVAIS_JETONS = {
    "vide": "",
    "court_31": "a" * 31,
    "long_33": "a" * 33,
    "majuscules": "A" * 32,
    "non_hexa": "g" * 32,
    "tiret": "-" * 32,
}
IDS_JETONS = list(MAUVAIS_JETONS)

def _sql(db_path, requete, params=()):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(requete, params).fetchall()
    finally:
        conn.close()

def _jeton_du_formulaire(html, nom):
    m = re.search(r'<input[^>]*name="%s"[^>]*value="([^"]*)"' % nom, html) \
        or re.search(r'<input[^>]*value="([^"]*)"[^>]*name="%s"' % nom, html)
    assert m, f"le formulaire ne porte pas le champ caché {nom}"
    return m.group(1)

def _semer_flux(db_path):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_v2', 'SCI V2', 0)")
        conn.execute(
            "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, regime_location, archive)"
            " VALUES ('bien_v2', 'soc_v2', '10 rue V2, 75000 Paris', 40.0, 'Vide', 0)")
        conn.execute(
            "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail,"
            " statut_locataire, loyer_hc_bail, charges_bail)"
            " VALUES ('loc_v2', 'Locataire V2', 'bien_v2', '2024-01-01', 'Actif', 70000, 0)")
        conn.execute(
            "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,"
            " charges_appelees, total_appele, total_encaisse_reel, statut_paiement, rapproche)"
            " VALUES ('FLX-V2', '2026-06', 'loc_v2', 70000, 0, 70000, 0, 'Impayé', 0)")
        conn.commit()
    finally:
        conn.close()

DONNEES_PAIEMENT = {"montant": "700.00", "date_paiement": "2026-06-10", "mode_paiement": "Virement",
                    "reference_paiement": "REF-V2", "notes": ""}

def _etat_paiement(db_path):
    return (
        _sql(db_path, "SELECT COUNT(*) FROM flux_paiements_details WHERE id_transaction='FLX-V2'")[0][0],
        _sql(db_path, "SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction='FLX-V2'")[0][0],
    )

def test_temoin_paiement_avec_jeton_du_formulaire_est_ecrit_une_seule_fois(db_test, app_test):
    _semer_flux(db_test)
    page = app_test.get("/flux/FLX-V2/paiement").get_data(as_text=True)
    jeton = _jeton_du_formulaire(page, "soumission_paiement")
    assert re.fullmatch(r"[0-9a-f]{32}", jeton)
    donnees = {**DONNEES_PAIEMENT, "soumission_paiement": jeton}

    r1 = app_test.post("/flux/FLX-V2/paiement", data=donnees)
    assert r1.status_code == 302
    assert _etat_paiement(db_test) == (1, 70000)

    app_test.post("/flux/FLX-V2/paiement", data=donnees)
    assert _etat_paiement(db_test) == (1, 70000)

def test_paiement_sans_jeton_refuse_et_rien_ecrit(db_test, app_test):
    _semer_flux(db_test)
    avant = _etat_paiement(db_test)
    assert avant == (0, 0)

    r = app_test.post("/flux/FLX-V2/paiement", data=dict(DONNEES_PAIEMENT))
    assert r.status_code == 200
    assert "formulaire de paiement a expiré" in r.get_data(as_text=True)
    assert _etat_paiement(db_test) == avant
    assert _sql(db_test, "SELECT COUNT(*) FROM soumissions_paiement")[0][0] == 0

@pytest.mark.parametrize("jeton", list(MAUVAIS_JETONS.values()), ids=IDS_JETONS)
def test_paiement_jeton_mal_forme_refuse_et_rien_ecrit(db_test, app_test, jeton):
    _semer_flux(db_test)
    avant = _etat_paiement(db_test)

    r = app_test.post("/flux/FLX-V2/paiement", data={**DONNEES_PAIEMENT, "soumission_paiement": jeton})
    assert r.status_code == 200
    assert "formulaire de paiement a expiré" in r.get_data(as_text=True)
    assert _etat_paiement(db_test) == avant

def _semer_revision(db_path):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('soc_v2r', 'SCI V2R')")
        conn.execute(
            "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location,"
            " loyer_hc_base, charges_base, surface_m2, archive, zone_tendue)"
            " VALUES ('bien_v2r', 'soc_v2r', '1 rue V2R, 75020 Paris', 'Appartement', 'Vide',"
            " 75000, 5000, 40.0, 0, 0)")
        conn.execute(
            "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail,"
            " statut_locataire, loyer_hc_bail, loyer_hc_indexe)"
            " VALUES ('loc_v2r', 'Durand V2R', 'bien_v2r', '2024-02-01', 'Actif', 75000, 75000)")
        conn.commit()
    finally:
        conn.close()

DONNEES_REVISION = {"id_locataire": "loc_v2r", "nouveau_loyer": "790.00", "date_revision": "2026-06-11"}

def _etat_revision(db_path):
    return (
        _sql(db_path, "SELECT COUNT(*) FROM historique_revisions")[0][0],
        _sql(db_path, "SELECT loyer_hc_indexe FROM locataires WHERE id_locataire='loc_v2r'")[0][0],
    )

def test_temoin_revision_avec_jeton_du_formulaire_est_ecrite(db_test, app_test):
    _semer_revision(db_test)
    assert _etat_revision(db_test) == (0, 75000)
    page = app_test.get("/revision/manuelle").get_data(as_text=True)
    jeton = _jeton_du_formulaire(page, "soumission_revision")
    assert re.fullmatch(r"[0-9a-f]{32}", jeton)

    r = app_test.post("/revision/manuelle", data={**DONNEES_REVISION, "soumission_revision": jeton})
    assert r.status_code == 302
    assert _etat_revision(db_test) == (1, 79000)

def test_revision_sans_jeton_refusee_et_rien_ecrit(db_test, app_test):
    _semer_revision(db_test)
    avant = _etat_revision(db_test)

    r = app_test.post("/revision/manuelle", data=dict(DONNEES_REVISION))
    assert r.status_code == 200
    assert "formulaire de révision a expiré" in r.get_data(as_text=True)
    assert _etat_revision(db_test) == avant

@pytest.mark.parametrize("jeton", list(MAUVAIS_JETONS.values()), ids=IDS_JETONS)
def test_revision_jeton_mal_forme_refusee_et_rien_ecrit(db_test, app_test, jeton):
    _semer_revision(db_test)
    avant = _etat_revision(db_test)

    r = app_test.post("/revision/manuelle", data={**DONNEES_REVISION, "soumission_revision": jeton})
    assert r.status_code == 200
    assert "formulaire de révision a expiré" in r.get_data(as_text=True)
    assert _etat_revision(db_test) == avant
