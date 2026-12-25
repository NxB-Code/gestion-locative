"""Documentation retirée de la version publique."""
import sqlite3

import pytest


def _seed_bien(db_path, id_bien="BIEN-MT-A", id_societe="soc_mt"):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI Montants Test', 0)", (id_societe,),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, '7 rue des Montants', 70000, 5000, 38.0, 'Loué', 0)""",
        (id_bien, id_societe),
    )
    conn.commit()
    conn.close()
    return id_bien




def test_travaux_ajouter_rejette_montant_ht_invalide(app_test, db_test):
    id_bien = _seed_bien(db_test)
    resp = app_test.post("/travaux/ajouter", data={
        'id_bien': id_bien,
        'date_debut': '2026-01-01',
        'description': 'Ravalement facade',
        'montant_ttc': '15000',
        'montant_ht': 'abc',
    }, follow_redirects=True)

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "nombre valide" in html

    assert "Ravalement facade" in html

    conn = sqlite3.connect(db_test)
    nb = conn.execute("SELECT COUNT(*) FROM travaux").fetchone()[0]
    conn.close()
    assert nb == 0


def test_travaux_ajouter_champ_vide_reste_repli_zero(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_bien = _seed_bien(db_test, id_bien="BIEN-MT-B")
    resp = app_test.post("/travaux/ajouter", data={
        'id_bien': id_bien,
        'date_debut': '2026-01-01',
        'description': 'Chaudiere',
        'montant_ttc': '1200',
        'montant_ht': '',
    }, follow_redirects=True)

    assert resp.status_code == 200
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT montant_ht, montant_ttc FROM travaux WHERE description='Chaudiere'"
    ).fetchone()
    conn.close()
    assert row is not None
    assert row[1] == 120000
    assert row[0] == round(120000 / 1.2, 2)


def test_travaux_ajouter_montant_valide_enregistre_normalement(app_test, db_test):
    id_bien = _seed_bien(db_test, id_bien="BIEN-MT-C")
    resp = app_test.post("/travaux/ajouter", data={
        'id_bien': id_bien,
        'date_debut': '2026-01-01',
        'description': 'Toiture',
        'montant_ttc': '18000',
        'montant_ht': '15000',
    }, follow_redirects=True)

    assert resp.status_code == 200
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT montant_ht, montant_ttc FROM travaux WHERE description='Toiture'"
    ).fetchone()
    conn.close()
    assert row == (1500000, 1800000)


def test_travaux_modifier_rejette_montant_invalide(app_test, db_test):
    id_bien = _seed_bien(db_test, id_bien="BIEN-MT-D")
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO travaux (id_travaux, id_bien, description, montant_ht, montant_ttc)
           VALUES ('TRV-TEST-1', ?, 'Facade', 100000, 120000)""",
        (id_bien,),
    )
    conn.commit()
    conn.close()

    resp = app_test.post("/travaux/TRV-TEST-1/modifier", data={
        'id_bien': id_bien,
        'date_debut': '2026-01-01',
        'description': 'Facade modifiee',
        'montant_ttc': '12,,5',
        'montant_ht': '10000',
    }, follow_redirects=True)

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "nombre valide" in html

    conn = sqlite3.connect(db_test)
    row = conn.execute("SELECT montant_ttc FROM travaux WHERE id_travaux='TRV-TEST-1'").fetchone()
    conn.close()
    assert row[0] == 120000




def test_sinistres_ajouter_rejette_montant_estime_invalide(app_test, db_test):
    id_bien = _seed_bien(db_test, id_bien="BIEN-MT-E")
    resp = app_test.post("/sinistres/ajouter", data={
        'id_bien': id_bien,
        'date_sinistre': '2026-02-01',
        'nature': 'Degat des eaux',
        'description': 'Fuite salle de bain',
        'montant_estime': 'douze mille',
        'montant_indemnise': '0',
    }, follow_redirects=True)

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "nombre valide" in html
    assert "Fuite salle de bain" in html

    conn = sqlite3.connect(db_test)
    nb = conn.execute("SELECT COUNT(*) FROM sinistres").fetchone()[0]
    conn.close()
    assert nb == 0


def test_sinistres_ajouter_montant_valide_enregistre_normalement(app_test, db_test):
    id_bien = _seed_bien(db_test, id_bien="BIEN-MT-F")
    resp = app_test.post("/sinistres/ajouter", data={
        'id_bien': id_bien,
        'date_sinistre': '2026-02-01',
        'nature': 'Incendie',
        'description': 'Court-circuit cuisine',
        'montant_estime': '8000',
        'montant_indemnise': '7500',
    }, follow_redirects=True)

    assert resp.status_code == 200
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT montant_estime, montant_indemnise FROM sinistres WHERE description='Court-circuit cuisine'"
    ).fetchone()
    conn.close()
    assert row == (800000, 750000)


def test_sinistres_ajouter_champs_vides_restent_repli_zero(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_bien = _seed_bien(db_test, id_bien="BIEN-MT-G")
    resp = app_test.post("/sinistres/ajouter", data={
        'id_bien': id_bien,
        'date_sinistre': '2026-02-01',
        'nature': 'Vol / Cambriolage',
        'description': 'Cambriolage garage',
        'montant_estime': '',
        'montant_indemnise': '',
    }, follow_redirects=True)

    assert resp.status_code == 200
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT montant_estime, montant_indemnise FROM sinistres WHERE description='Cambriolage garage'"
    ).fetchone()
    conn.close()
    assert row == (0, 0)
