"""Documentation retirée de la version publique."""
import sqlite3

import pytest

def _seed_societe(db_path, id_societe="SOC-R17", regime_fiscal="IR"):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, regime_fiscal) VALUES (?, ?, ?)",
        (id_societe, "SCI R17 Test", regime_fiscal),
    )
    conn.commit()
    conn.close()

def _get_bien_row(db_path, id_bien):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM biens WHERE id_bien = ?", (id_bien,)).fetchone()
    conn.close()
    return dict(row) if row else None

def test_cp_4_chiffres_produit_avertissement_visible_sans_bloquer_creation(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    response = app_test.post(
        "/biens/ajouter",
        data={
            "id_bien": "BIEN-CP-INVALIDE",
            "id_societe": "SOC-R17",
            "adresse_numero_rue": "1 rue Test",
            "adresse_code_postal": "7501",
            "adresse_ville": "Paris",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "statut_bien": "Loué",
        },
        follow_redirects=True,
    )
    html = response.data.decode("utf-8")
    assert response.status_code == 200

    bien = _get_bien_row(db_test, "BIEN-CP-INVALIDE")
    assert bien is not None
    assert bien["zone_tendue"] == 0

    assert "7501" in html
    assert "n&#39;est pas valide" in html or "n'est pas valide" in html
    assert "dépôt de garantie" in html or "depot de garantie" in html

def test_cp_valide_zone_tendue_connue_comportement_inchange(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    response = app_test.post(
        "/biens/ajouter",
        data={
            "id_bien": "BIEN-CP-ZT",
            "id_societe": "SOC-R17",
            "adresse_numero_rue": "1 rue Test",
            "adresse_code_postal": "75020",
            "adresse_ville": "Paris",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "statut_bien": "Loué",
        },
        follow_redirects=True,
    )
    html = response.data.decode("utf-8")
    assert response.status_code == 200
    bien = _get_bien_row(db_test, "BIEN-CP-ZT")
    assert bien["zone_tendue"] == 1
    assert "Zone tendue détectée automatiquement" in html

def test_cp_valide_hors_zone_tendue_aucun_avertissement_superflu(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    response = app_test.post(
        "/biens/ajouter",
        data={
            "id_bien": "BIEN-CP-RURAL",
            "id_societe": "SOC-R17",
            "adresse_numero_rue": "1 rue Test",
            "adresse_code_postal": "12345",
            "adresse_ville": "Villagelointain",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "statut_bien": "Loué",
        },
        follow_redirects=True,
    )
    html = response.data.decode("utf-8")
    assert response.status_code == 200
    bien = _get_bien_row(db_test, "BIEN-CP-RURAL")
    assert bien["zone_tendue"] == 0
    assert "n'est pas valide" not in html
    assert "Zone tendue détectée automatiquement" not in html

def test_cp_mal_forme_sur_modification_meme_avertissement(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO biens (id_bien, id_societe, adresse_complete, adresse_numero_rue,
             adresse_code_postal, adresse_ville, type_lot, regime_location,
             surface_m2, loyer_hc_base, charges_base, archive, zone_tendue)
           VALUES (?, ?, ?, ?, ?, ?, 'Appartement', 'Vide', 20.0, 0, 0, 0, 0)""",
        ("BIEN-MOD-CP", "SOC-R17", "1 rue Test, 75020 Paris", "1 rue Test", "75020", "Paris"),
    )
    conn.commit()
    conn.close()

    response = app_test.post(
        "/biens/BIEN-MOD-CP/modifier",
        data={
            "id_societe": "SOC-R17",
            "adresse_numero_rue": "1 rue Test",
            "adresse_code_postal": "AB123",
            "adresse_ville": "Paris",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "statut_bien": "Loué",
            "indice_revision": "IRL",
        },
        follow_redirects=True,
    )
    html = response.data.decode("utf-8")
    assert response.status_code == 200
    assert "n'est pas valide" in html or "n&#39;est pas valide" in html
    bien = _get_bien_row(db_test, "BIEN-MOD-CP")
    assert bien["zone_tendue"] == 0

def test_loyer_reference_majore_calcule_et_persiste_si_vide(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    response = app_test.post(
        "/biens/ajouter",
        data={
            "id_bien": "BIEN-LRM-AUTO",
            "id_societe": "SOC-R17",
            "adresse_numero_rue": "1 rue Test",
            "adresse_code_postal": "75020",
            "adresse_ville": "Paris",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "statut_bien": "Loué",
            "loyer_reference": "700.00",
            "loyer_reference_majore": "",
        },
        follow_redirects=True,
    )
    html = response.data.decode("utf-8")
    assert response.status_code == 200
    bien = _get_bien_row(db_test, "BIEN-LRM-AUTO")
    assert bien["loyer_reference_majore"] == 84000
    assert "calculé automatiquement à 840,00" in html
    assert "700,00" in html

def test_loyer_reference_majore_saisie_manuelle_jamais_ecrasee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    response = app_test.post(
        "/biens/ajouter",
        data={
            "id_bien": "BIEN-LRM-MANUEL",
            "id_societe": "SOC-R17",
            "adresse_numero_rue": "1 rue Test",
            "adresse_code_postal": "75020",
            "adresse_ville": "Paris",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "statut_bien": "Loué",
            "loyer_reference": "700.00",
            "loyer_reference_majore": "900.00",
        },
        follow_redirects=True,
    )
    html = response.data.decode("utf-8")
    assert response.status_code == 200
    bien = _get_bien_row(db_test, "BIEN-LRM-MANUEL")
    assert bien["loyer_reference_majore"] == 90000
    assert "calculé automatiquement" not in html

def test_loyer_reference_vide_ne_calcule_rien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    response = app_test.post(
        "/biens/ajouter",
        data={
            "id_bien": "BIEN-LRM-VIDE",
            "id_societe": "SOC-R17",
            "adresse_numero_rue": "1 rue Test",
            "adresse_code_postal": "75020",
            "adresse_ville": "Paris",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "statut_bien": "Loué",
        },
        follow_redirects=True,
    )
    html = response.data.decode("utf-8")
    assert response.status_code == 200
    bien = _get_bien_row(db_test, "BIEN-LRM-VIDE")
    assert bien["loyer_reference_majore"] == 0
    assert "calculé automatiquement" not in html

def test_ecran_ajout_naffiche_pas_les_volets_avances(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    response = app_test.get("/biens/ajouter")
    html = response.data.decode("utf-8")
    assert response.status_code == 200
    for id_volet in (
        "accordion-caracteristiques", "section-encadrement", "accordion-financier",
        "bloc-gli", "bloc-gestion-deleguee", "accordion-tva",
    ):
        assert f'id="{id_volet}"' not in html, f"Volet {id_volet} ne devrait pas apparaître sur l'écran de création rapide"

    for champ in ("id_bien", "select_societe", "type_lot", "adresse_numero_rue",
                  "adresse_code_postal", "adresse_ville", "loyer_hc_base", "charges_base",
                  "statut_bien"):
        assert champ in html

def test_creation_redirige_vers_completer_la_fiche(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    response = app_test.post(
        "/biens/ajouter",
        data={
            "id_bien": "BIEN-REDIRECT",
            "id_societe": "SOC-R17",
            "adresse_numero_rue": "1 rue Test",
            "adresse_code_postal": "75020",
            "adresse_ville": "Paris",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "statut_bien": "Loué",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert "/biens/BIEN-REDIRECT/modifier" in response.headers["Location"]

    response_suivi = app_test.post(
        "/biens/ajouter",
        data={
            "id_bien": "BIEN-REDIRECT2",
            "id_societe": "SOC-R17",
            "adresse_numero_rue": "1 rue Test",
            "adresse_code_postal": "75020",
            "adresse_ville": "Paris",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "statut_bien": "Loué",
        },
        follow_redirects=True,
    )
    html = response_suivi.data.decode("utf-8")
    assert "ajouté" in html

    assert 'id="accordion-caracteristiques"' in html
    assert 'id="accordion-financier"' in html

def test_modification_bien_existant_ne_perd_aucune_donnee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test, id_societe="SOC-LMNP", regime_fiscal="LMNP")
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO biens (
            id_bien, id_societe, adresse_complete, adresse_numero_rue,
            adresse_code_postal, adresse_ville, type_lot, regime_location,
            surface_m2, loyer_hc_base, charges_base, archive, zone_tendue,
            gli_active, gli_assureur, gli_numero_contrat,
            type_activite_lmnp, taux_tva
        ) VALUES (?, ?, ?, ?, ?, ?, 'Appartement', 'Meublé', 20.0, 70000, 5000, 0, 0,
                  1, 'Assureur Test', 'CONTRAT-123', 'parahotellerie', 10.0)""",
        ("BIEN-COMPLET", "SOC-LMNP", "1 rue Test, 75020 Paris", "1 rue Test", "75020", "Paris"),
    )
    conn.commit()
    conn.close()

    response = app_test.post(
        "/biens/BIEN-COMPLET/modifier",
        data={
            "id_societe": "SOC-LMNP",
            "adresse_numero_rue": "1 rue Test",
            "adresse_code_postal": "75020",
            "adresse_ville": "Paris",
            "type_lot": "Appartement",
            "regime_location": "Meublé",
            "statut_bien": "Loué",
            "indice_revision": "IRL",
            "surface_m2": "20.0",
            "loyer_hc_base": "700.00",
            "charges_base": "50.00",
            "gli_active": "1",
            "gli_assureur": "Assureur Test",
            "gli_numero_contrat": "CONTRAT-123",
            "type_activite_lmnp": "parahotellerie",
            "taux_tva": "10",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    bien = _get_bien_row(db_test, "BIEN-COMPLET")
    assert bien["gli_active"] == 1
    assert bien["gli_assureur"] == "Assureur Test"
    assert bien["gli_numero_contrat"] == "CONTRAT-123"
    assert bien["type_activite_lmnp"] == "parahotellerie"
    assert bien["loyer_hc_base"] == 70000
    assert bien["charges_base"] == 5000

def test_aucune_mention_dec055_a_lecran(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    response_form = app_test.get("/biens/ajouter")
    assert "DEC-055" not in response_form.data.decode("utf-8")

    response_liste = app_test.get("/biens")
    assert "DEC-055" not in response_liste.data.decode("utf-8")

def test_cloture_exercice_format_invalide_refuse(app_test, db_test):
    """Documentation retirée de la version publique."""
    response = app_test.post(
        "/societes/ajouter",
        data={
            "id_societe": "SOC-CLOTURE-KO",
            "nom_societe": "SCI Cloture KO",
            "date_cloture_exercice": "abcd",
            "regime_fiscal": "IR",
        },
        follow_redirects=True,
    )
    html = response.data.decode("utf-8")
    assert response.status_code == 200
    assert "n'est pas valide" in html or "n&#39;est pas valide" in html

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT * FROM societes WHERE id_societe = ?", ("SOC-CLOTURE-KO",)
    ).fetchone()
    conn.close()
    assert row is None

def test_cloture_exercice_format_double_syntaxe_refuse(app_test, db_test):
    """Documentation retirée de la version publique."""
    response = app_test.post(
        "/societes/ajouter",
        data={
            "id_societe": "SOC-CLOTURE-AMBIGU",
            "nom_societe": "SCI Cloture Ambigue",
            "date_cloture_exercice": "31-12-2026",
            "regime_fiscal": "IR",
        },
        follow_redirects=True,
    )
    html = response.data.decode("utf-8")
    assert "n'est pas valide" in html or "n&#39;est pas valide" in html
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT * FROM societes WHERE id_societe = ?", ("SOC-CLOTURE-AMBIGU",)
    ).fetchone()
    conn.close()
    assert row is None

def test_cloture_exercice_format_valide_accepte(app_test, db_test):
    """Documentation retirée de la version publique."""
    response = app_test.post(
        "/societes/ajouter",
        data={
            "id_societe": "SOC-CLOTURE-OK",
            "nom_societe": "SCI Cloture OK",
            "date_cloture_exercice": "31/12",
            "regime_fiscal": "IR",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT date_cloture_exercice FROM societes WHERE id_societe = ?",
        ("SOC-CLOTURE-OK",),
    ).fetchone()
    conn.close()
    assert row is not None
    assert row[0] == "31/12"

def test_cloture_exercice_vide_reste_autorisee(app_test, db_test):
    """Documentation retirée de la version publique."""
    response = app_test.post(
        "/societes/ajouter",
        data={
            "id_societe": "SOC-CLOTURE-VIDE",
            "nom_societe": "SCI Cloture Vide",
            "date_cloture_exercice": "",
            "regime_fiscal": "IR",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT date_cloture_exercice FROM societes WHERE id_societe = ?",
        ("SOC-CLOTURE-VIDE",),
    ).fetchone()
    conn.close()
    assert row is not None

def test_cloture_exercice_modification_format_invalide_refuse(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, date_cloture_exercice) VALUES (?, ?, ?)",
        ("SOC-MOD-CLOTURE", "SCI Modif Cloture", "31/12"),
    )
    conn.commit()
    conn.close()

    response = app_test.post(
        "/societes/SOC-MOD-CLOTURE/modifier",
        data={
            "nom_societe": "SCI Modif Cloture",
            "date_cloture_exercice": "31/13",
        },
        follow_redirects=True,
    )
    html = response.data.decode("utf-8")
    assert "n'est pas une date valide" in html or "n&#39;est pas une date valide" in html
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT date_cloture_exercice FROM societes WHERE id_societe = ?",
        ("SOC-MOD-CLOTURE",),
    ).fetchone()
    conn.close()
    assert row[0] == "31/12"
