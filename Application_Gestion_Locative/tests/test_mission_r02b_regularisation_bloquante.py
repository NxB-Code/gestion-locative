"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest

def _seed_regularisation(db_path, id_societe="soc_reg", suffixe="A"):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI Regul Test', 0)", (id_societe,),
    )
    id_bien = f"BIEN-REG-{suffixe}"
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, '5 rue de la Regul', 70000, 6000, 42.0, 'Loué', 0)""",
        (id_bien, id_societe),
    )
    ids = []

    for suff, nom in [("PAUL", "Paul Martin"), ("SOFIE", "Sophie Durand")]:
        id_loc = f"LOC{suff}-{suffixe}"
        conn.execute(
            """INSERT OR IGNORE INTO locataires
                   (id_locataire, identite_complete, id_bien_affecte,
                    date_entree_bail, date_expiration_bail, statut_locataire,
                    loyer_hc_bail, charges_bail, depot_garantie,
                    loyer_hc_indexe, charges_actuelles)
               VALUES (?, ?, ?, '2024-01-01', '', 'Actif',
                       70000, 6000, 70000, 70000, 6000)""",
            (id_loc, nom, id_bien),
        )

        for mois in range(1, 4):
            id_tx = f"TX-{id_loc}-{mois:02d}"
            conn.execute(
                """INSERT OR IGNORE INTO flux_financiers
                       (id_transaction, mois_facturation, id_locataire,
                        loyer_hc_appele, charges_appelees, total_appele,
                        total_encaisse_reel, statut_paiement)
                   VALUES (?, ?, ?, 70000, 6000, 76000, 76000, 'Soldé')""",
                (id_tx, f"2026-{mois:02d}", id_loc),
            )
        ids.append(id_loc)
    conn.commit()
    conn.close()
    return ids

def _post_guide(client, annee, lignes, date_reg=None):
    """Documentation retirée de la version publique."""
    data = {'annee': str(annee), 'id_locataire': [l['id_locataire'] for l in lignes]}
    for l in lignes:
        id_loc = l['id_locataire']
        data[f"ca_{id_loc}"] = str(l.get('ca', 0))
        data[f"cr_{id_loc}"] = str(l.get('cr', 0))
        data[f"statut_{id_loc}"] = l.get('statut', 'A régulariser')
        data[f"notes_{id_loc}"] = l.get('notes', '')
        if l.get('confirmer'):
            data[f"confirmer_zero_{id_loc}"] = '1'
    if date_reg is not None:
        data['date_reg'] = date_reg
    return client.post("/regularisation/guide", data=data, follow_redirects=True)

def test_ligne_zero_ignoree_mais_lignes_valides_enregistrees(app_test, db_test):
    """Documentation retirée de la version publique."""
    ids = _seed_regularisation(db_test, suffixe="B1")
    resp = _post_guide(app_test, 2026, [
        {'id_locataire': ids[0], 'ca': 18000, 'cr': 0},
        {'id_locataire': ids[1], 'ca': 18000, 'cr': 20000},
    ])
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Paul Martin" in html

    conn = sqlite3.connect(db_test)
    rows = conn.execute(
        "SELECT id_locataire FROM regularisations_charges WHERE annee=2026"
    ).fetchall()
    conn.close()
    ids_enregistres = {r[0] for r in rows}
    assert ids[0] not in ids_enregistres
    assert ids[1] in ids_enregistres
    assert len(rows) == 1

def test_toutes_lignes_a_zero_non_confirmees_bloque_tout_le_lot(app_test, db_test):
    """Documentation retirée de la version publique."""
    ids = _seed_regularisation(db_test, suffixe="B1B")
    resp = _post_guide(app_test, 2026, [
        {'id_locataire': ids[0], 'ca': 18000, 'cr': 0},
        {'id_locataire': ids[1], 'ca': 18000, 'cr': 0},
    ])
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Enregistrement bloqué" in html

    conn = sqlite3.connect(db_test)
    nb = conn.execute("SELECT COUNT(*) FROM regularisations_charges WHERE annee=2026").fetchone()[0]
    conn.close()
    assert nb == 0

def test_ligne_zero_saisie_conservee_apres_blocage(app_test, db_test):
    """Documentation retirée de la version publique."""
    ids = _seed_regularisation(db_test, suffixe="B2")
    resp = _post_guide(app_test, 2026, [
        {'id_locataire': ids[0], 'ca': 18000, 'cr': 0},
        {'id_locataire': ids[1], 'ca': 18000, 'cr': 0, 'statut': 'Régularisé'},
    ])
    html = resp.get_data(as_text=True)
    assert "Enregistrement bloqué" in html

    assert f'statut_{ids[1]}' in html
    conn = sqlite3.connect(db_test)
    nb = conn.execute("SELECT COUNT(*) FROM regularisations_charges WHERE annee=2026").fetchone()[0]
    conn.close()
    assert nb == 0

def test_confirmation_explicite_debloque_enregistrement(app_test, db_test):
    """Documentation retirée de la version publique."""
    ids = _seed_regularisation(db_test, suffixe="B3")
    resp = _post_guide(app_test, 2026, [
        {'id_locataire': ids[0], 'ca': 18000, 'cr': 0, 'confirmer': True},
        {'id_locataire': ids[1], 'ca': 18000, 'cr': 20000},
    ])
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Enregistrement bloqué" not in html
    assert "régularisation(s) créée" in html

    conn = sqlite3.connect(db_test)
    nb = conn.execute("SELECT COUNT(*) FROM regularisations_charges WHERE annee=2026").fetchone()[0]
    conn.close()
    assert nb == 2

def test_charges_appelees_zero_nest_jamais_bloque(app_test, db_test):
    """Documentation retirée de la version publique."""
    ids = _seed_regularisation(db_test, suffixe="B4")
    resp = _post_guide(app_test, 2026, [
        {'id_locataire': ids[0], 'ca': 0, 'cr': 0},
        {'id_locataire': ids[1], 'ca': 18000, 'cr': 20000},
    ])
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Enregistrement bloqué" not in html

    conn = sqlite3.connect(db_test)
    nb = conn.execute("SELECT COUNT(*) FROM regularisations_charges WHERE annee=2026").fetchone()[0]
    conn.close()
    assert nb == 2

def test_enregistrement_complet_normal_fonctionne(app_test, db_test):
    ids = _seed_regularisation(db_test, suffixe="B5")

    resp = _post_guide(app_test, 2026, [
        {'id_locataire': ids[0], 'ca': 18000, 'cr': '170.00', 'statut': 'Régularisé'},
        {'id_locataire': ids[1], 'ca': 18000, 'cr': '200.00', 'statut': 'A régulariser'},
    ], date_reg='2027-03-15')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "2 régularisation(s) créée(s)" in html

    conn = sqlite3.connect(db_test)
    rows = conn.execute(
        "SELECT id_locataire, charges_reelles, ecart, statut FROM regularisations_charges WHERE annee=2026"
    ).fetchall()
    conn.close()
    assert len(rows) == 2
    par_loc = {r[0]: r for r in rows}
    assert par_loc[ids[0]][1] == 17000
    assert par_loc[ids[0]][2] == 17000 - 18000
    assert par_loc[ids[0]][3] == 'Régularisé'
