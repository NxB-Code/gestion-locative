import sqlite3

import pytest

from db.loyers import (
    ajouter_paiement_detail,
    generer_flux_mensuels,
    get_flux_impayes_locataire,
    get_impayes,
)
from database import get_parametres_smtp, set_parametre

def _seed_locataire(db_path, suffixe="lotc"):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, archive)
        VALUES (?, ?, 0)
        """,
        (f"soc_{suffixe}", f"SCI {suffixe}"),
    )
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, type_lot, regime_location,
            surface_m2, loyer_hc_base, charges_base, statut_bien, archive,
            gestion_deleguee
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            f"bien_{suffixe}",
            f"soc_{suffixe}",
            f"{suffixe} rue Test",
            "Appartement",
            "Vide",
            45.0,
            70000,
            6000,
            "Occupe",
            0,
            0,
        ),
    )
    conn.execute(
        """
        INSERT INTO locataires (
            id_locataire, id_bien_affecte, identite_complete, email_contact,
            date_entree_bail, date_expiration_bail, statut_locataire,
            loyer_hc_bail, charges_bail, loyer_hc_indexe, charges_actuelles,
            solde_report, consentement_email, archive
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            f"loc_{suffixe}",
            f"bien_{suffixe}",
            f"Locataire {suffixe}",
            f"{suffixe}@example.test",
            "2026-01-01",
            "2028-12-31",
            "Actif",
            70000,
            6000,
            60000,
            4631,
            -9642,
            1,
            0,
        ),
    )
    conn.commit()
    conn.close()
    return f"loc_{suffixe}"

def _insert_flux(db_path, *, id_transaction, id_locataire, statut="En attente", rapproche=0):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        INSERT INTO flux_financiers (
            id_transaction, mois_facturation, id_locataire,
            loyer_hc_appele, charges_appelees, total_appele,
            total_encaisse_reel, date_encaissement, solde_comptable,
            statut_paiement, type_document, numero_quittance, notes_paiement,
            rapproche, archive, report_mois_precedent
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            id_transaction,
            "2026-03",
            id_locataire,
            70000,
            6000,
            76000,
            0,
            "",
            76000,
            statut,
            "Quittance",
            f"Q-{id_transaction}",
            "",
            rapproche,
            0,
            0,
        ),
    )
    conn.commit()
    conn.close()

def test_c1_service_refuse_generation_avant_2026(db_test):
    _seed_locataire(db_test, "c1svc")
    with pytest.raises(ValueError, match="2026-01"):
        generer_flux_mensuels("2025-12")

def test_c1_route_refuse_generation_avant_2026(app_test, db_test):
    _seed_locataire(db_test, "c1route")
    response = app_test.post("/flux/generer", data={"mois": "2025-12"}, follow_redirects=True)
    body = response.get_data(as_text=True)
    assert response.status_code == 200

    assert "disponible avant janvier 2026" in body
    conn = sqlite3.connect(db_test)
    count_flux = conn.execute("SELECT COUNT(*) FROM flux_financiers").fetchone()[0]
    conn.close()
    assert count_flux == 0

def test_c2_page_envoi_avis_convertit_et_aligne_les_montants(app_test, monkeypatch):
    import routes.locatif.avis as avis_module

    monkeypatch.setattr(
        avis_module,
        "get_avis_envoi_mois",
        lambda _mois: [
            {
                "id_locataire": "LOC_C2",
                "identite_complete": "Mme C.D.",
                "email_contact": "c.d@example.test",
                "consentement_email": 1,
                "loyer_hc_bail": 70000,
                "loyer_hc_indexe": 60000,
                "charges_bail": 6000,
                "charges_actuelles": 4631,
                "solde_report": -9642,
                "adresse_complete": "1 rue Test",
                "nom_societe": "SCI TEST",
            }
        ],
    )

    response = app_test.get("/avis/envoyer-mois?mois=2026-03")
    body = response.get_data(as_text=True)

    assert response.status_code == 200

    assert "600,00" in body
    assert "46,31" in body
    assert "549,89" in body
    assert "60000" not in body

def test_c6_service_refuse_paiement_detail_sur_flux_rapproche(db_test):
    loc_id = _seed_locataire(db_test, "c6svc")
    _insert_flux(
        db_test,
        id_transaction="FLUX-C6-SVC",
        id_locataire=loc_id,
        statut="Partiel",
        rapproche=1,
    )

    with pytest.raises(ValueError, match="déjà rapprochée"):
        ajouter_paiement_detail("FLUX-C6-SVC", "2026-03-15", 1000, "Virement", "REF", "")

    conn = sqlite3.connect(db_test)
    count_details = conn.execute(
        "SELECT COUNT(*) FROM flux_paiements_details WHERE id_transaction = 'FLUX-C6-SVC'"
    ).fetchone()[0]
    conn.close()
    assert count_details == 0

def test_c6_route_refuse_paiement_detail_sur_flux_rapproche(app_test, db_test):
    loc_id = _seed_locataire(db_test, "c6route")
    _insert_flux(
        db_test,
        id_transaction="FLUX-C6-ROUTE",
        id_locataire=loc_id,
        statut="Partiel",
        rapproche=1,
    )
    response = app_test.post(
        "/flux/FLUX-C6-ROUTE/paiement",
        data={
            "montant": "10.00",
            "date_paiement": "2026-03-15",
            "mode_paiement": "Virement",
            "reference_paiement": "REF",
            "notes": "",
        },
        follow_redirects=True,
    )
    body = response.get_data(as_text=True)
    assert response.status_code == 200

    assert "Ce loyer est rapproché d&#39;une ligne bancaire. Pour enregistrer un autre paiement, annulez d&#39;abord le rapprochement." in body
    assert "Impossible de modifier un flux deja rapproche" not in body

def test_c3_parametres_smtp_fallback_password(db_test):
    set_parametre("envoi_courriels_actif", "1")
    set_parametre("smtp_mdp", "")
    set_parametre("smtp_password", "legacy-secret")
    smtp = get_parametres_smtp()
    assert smtp["smtp_mdp"] == "legacy-secret"
    assert smtp["smtp_password"] == "legacy-secret"

    set_parametre("smtp_mdp", "new-secret")
    set_parametre("smtp_password", "")
    smtp = get_parametres_smtp()
    assert smtp["smtp_mdp"] == "new-secret"
    assert smtp["smtp_password"] == "new-secret"

def test_c5_statut_impaye_pris_en_compte_dans_relances(db_test):
    loc_id = _seed_locataire(db_test, "c5")
    _insert_flux(
        db_test,
        id_transaction="FLUX-C5-IMP",
        id_locataire=loc_id,
        statut="Impayé",
        rapproche=0,
    )

    impayes = get_impayes()
    ids = {row["id_locataire"] for row in impayes}
    assert loc_id in ids

    details = get_flux_impayes_locataire(loc_id)
    assert len(details) == 1
    assert details[0]["mois_facturation"] == "2026-03"
