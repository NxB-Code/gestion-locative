"""Documentation retirée de la version publique."""
from __future__ import annotations

import csv
import io

import pytest

def test_export_csv_service_colonnes_bom_montants():
    from services.export_csv_service import _CSV_HEADER, generer_csv_comptabilite_controle

    synthese = {
        "A_regularisations": [
            {
                "id_reg": "REG-1",
                "total_decompte_syndic": 12345,
                "bien": {"id_bien": "B1", "libelle": "Bien A"},
                "locataire": {"id_locataire": "L1"},
                "syndic": {"id_syndic": "SYN1"},
                "statut_rapprochement": "rapproche_total",
                "lien_rapprochement": "/docs/r1.pdf",
            }
        ],
        "B_revenus_locatifs": {
            "detail_par_bien": [
                {"id_bien": "B1", "libelle": "Bien A", "loyers_encaisses": 200000, "provisions_encaissees": 30000}
            ]
        },
        "C_depenses_par_categorie": [
            {"code_categorie": "TRAVAUX", "libelle": "Travaux", "nb_lignes": 2, "total_centimes": 45000}
        ],
        "D_paiements_tiers": {
            "gestionnaires": [{"id_gestionnaire": "G1", "nom": "Gest A", "honoraires_centimes": 15000}],
            "syndics": [{"id_syndic": "S1", "nom": "Synd A", "appels_de_fonds_centimes": 17000}],
        },
    }

    contenu, nom = generer_csv_comptabilite_controle(synthese, "SOC1", 2026, "B1")
    assert contenu.startswith("\ufeff")
    assert nom == "comptabilite_controle_SOC1_2026_B1.csv"

    rows = list(csv.reader(io.StringIO(contenu.lstrip("\ufeff")), delimiter=";"))
    assert rows[0] == _CSV_HEADER
    assert all(len(r) == len(_CSV_HEADER) for r in rows[1:])

    depense_row = next(r for r in rows if r[1] == "depense")
    assert depense_row[6] == "45000"
    assert depense_row[2] == "TRAVAUX"

def test_export_fiscal_service_import_error(monkeypatch):
    import services.export_fiscal_service as service

    monkeypatch.setattr(service, "OPENPYXL_AVAILABLE", False)
    with pytest.raises(ImportError):
        service.generer_fichier_excel_fiscal(
            {"societe": "SCI Test", "regime": "IR", "formulaire": "2044", "cases": {}},
            2026,
            "SOC1",
        )

def test_export_fiscal_service_generation_xlsx():
    openpyxl = pytest.importorskip("openpyxl")
    from services.export_fiscal_service import generer_fichier_excel_fiscal

    export_data = {
        "societe": "SCI Test",
        "regime": "IR",
        "formulaire": "2044",
        "alertes": ["Donnee manquante"],
        "cases": {
            "A1": {"label": "Loyers", "valeur": 123456, "commentaire": "OK"},
            "A2": {"label": "Charges", "valeur": 30000, "commentaire": ""},
        },
    }

    payload, nom = generer_fichier_excel_fiscal(export_data, 2026, "SOC1")
    assert nom == "fiscal_2026_SOC1.xlsx"
    wb = openpyxl.load_workbook(io.BytesIO(payload))
    ws = wb.active
    assert ws.title == "Fiscal 2026"
    assert ws["A2"].value == "N° Case"
    assert ws["C2"].value == "Montant (EUR)"
    assert ws["C4"].value == 1234.56
    assert ws["C5"].value == 300.0

def test_route_fiscal_export_convertit_centimes_en_euros(monkeypatch, db_test):
    openpyxl = pytest.importorskip("openpyxl")
    flask = pytest.importorskip("flask")
    import routes.fiscal as fiscal_route
    from database import execute
    execute("INSERT INTO societes(id_societe,nom_societe,regime_fiscal) VALUES ('SOC1','SCI Test','IR')")

    app = flask.Flask(__name__)
    app.secret_key = "test"
    app.register_blueprint(fiscal_route.bp)

    monkeypatch.setattr(
        fiscal_route,
        "generer_export_fiscal",
        lambda *_: {
            "societe": "SCI Test",
            "regime": "IR",
            "formulaire": "2044",
            "alertes": [],
            "cases": {
                "110": {"label": "Loyers", "valeur": 98765, "commentaire": ""},
            },
        },
    )

    response = app.test_client().get("/fiscal/export/SOC1?annee=2026")

    assert response.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(response.data))
    ws = wb.active

    lignes_110 = [row for row in ws.iter_rows(values_only=True) if str(row[0]) == '110']
    assert len(lignes_110) == 1
    assert lignes_110[0][2] == 987.65

def test_route_fiscal_export_porte_reserve_qualite(monkeypatch, db_test):
    openpyxl = pytest.importorskip("openpyxl")
    flask = pytest.importorskip("flask")
    import routes.fiscal as fiscal_route
    from database import execute
    execute("INSERT INTO societes(id_societe,nom_societe,regime_fiscal) VALUES ('SOC1','SCI Test','IR')")
    import services.preparation_fiscale_assistee as preparation_service

    app = flask.Flask(__name__)
    app.secret_key = "test"
    app.register_blueprint(fiscal_route.bp)

    monkeypatch.setattr(
        fiscal_route,
        "generer_export_fiscal",
        lambda *_: {
            "societe": "SCI Test",
            "regime": "IR",
            "formulaire": "2044",
            "alertes": [],
            "cases": {
                "110": {"label": "Loyers", "valeur": 98765, "commentaire": ""},
            },
        },
    )
    monkeypatch.setattr(
        preparation_service,
        "get_preparation_fiscale_assistee",
        lambda *_: {
            "preuves_p6": {
                "controle_qualite_fiscale": {
                    "statut": "a_verifier",
                    "causes_principales": [
                        {
                            "titre": "Depenses sans bien",
                            "detail": "1 depense reste sans rattachement fiable.",
                            "action_label": "Rattacher les depenses",
                            "action_url": "/depenses?sans_bien=1&id_societe=SOC1&annee=2026",
                        }
                    ],
                }
            }
        },
    )

    response = app.test_client().get("/fiscal/export/SOC1?annee=2026")

    assert response.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(response.data))
    ws = wb.active
    valeurs = [ws.cell(row=i, column=1).value or "" for i in range(1, 6)]
    contenu = "\n".join(str(v) for v in valeurs)
    assert "Réserve sur le dossier (à vérifier) : voir les points ci-dessous avant toute déclaration." in contenu
    assert "Depenses sans bien" in contenu
    assert "/depenses?sans_bien=1" in contenu

def test_export_fiscal_db_commentaires_detail_convertis_en_euros(monkeypatch):
    """Documentation retirée de la version publique."""
    import db.fiscal as fiscal_db

    monkeypatch.setattr(
        fiscal_db,
        "_societe_pour_export",
        lambda *_: {"nom_societe": "SCI Test", "regime_fiscal": ""},
    )
    monkeypatch.setattr(
        fiscal_db,
        "get_synthese_fiscale_v2",
        lambda *_: {
            "societes": [
                {
                    "nom_societe": "SCI Test",
                    "regime_fiscal": "IR",
                    "formulaire": "2044",
                    "lignes_formulaire": {"110": 123456},
                    "lignes": [
                        {
                            "adresse": "1 rue A",
                            "loyers_bruts": 123456,
                            "travaux": 0,
                            "assurance": 0,
                            "taxe_fonciere": 0,
                            "interet_emprunt": 0,
                        }
                    ],
                    "totaux": {"revenu_net": 123456},
                    "alertes": [],
                }
            ]
        },
    )

    export = fiscal_db.generer_export_fiscal(2026, "SOC1")

    assert export["cases"]["110"]["valeur"] == 123456
    assert "1235" in export["cases"]["110"]["commentaire"]
    assert "123456" not in export["cases"]["110"]["commentaire"]

    assert any("Régime fiscal non renseigné" in a for a in export["alertes"])

def test_export_excel_service_generation_colonnes_et_montants(monkeypatch, db_test):
    openpyxl = pytest.importorskip("openpyxl")
    import services.export_excel_service as service

    monkeypatch.setattr(
        service,
        "get_export_locataires_filtre",
        lambda *_: [
            {
                "id_locataire": "L1",
                "identite_complete": "Dupont Jean",
                "co_titulaire_nom": "",
                "adresse_complete": "1 rue A",
                "email_contact": "a@test.local",
                "telephone": "0102030405",
                "date_entree_bail": "2026-01-01",
                "date_expiration_bail": "2028-12-31",
                "loyer_hc_indexe": 70000,
                "loyer_hc_bail": 70000,
                "charges_bail": 5000,
                "depot_garantie": 70000,
                "statut_locataire": "Actif",
                "notes": "",
            }
        ],
    )
    monkeypatch.setattr(
        service,
        "get_export_flux_filtre",
        lambda *_: [
            {
                "id_transaction": "T1",
                "mois_facturation": "2026-01",
                "identite_complete": "Dupont Jean",
                "adresse_complete": "1 rue A",
                "loyer_hc_appele": 70000,
                "charges_appelees": 5000,
                "tva_appelee": 0,
                "total_appele": 75000,
                "total_encaisse_reel": 75000,
                "solde_comptable": 0,
                "statut_paiement": "Solde",
                "date_encaissement": "2026-01-05",
                "rapproche": True,
            }
        ],
    )
    monkeypatch.setattr(
        service,
        "get_export_biens_filtre",
        lambda *_: [
            {
                "id_bien": "B1",
                "nom_societe": "SCI Test",
                "adresse_complete": "1 rue A",
                "type_lot": "Appartement",
                "regime_location": "nu",
                "surface_m2": 50,
                "loyer_hc_base": 70000,
                "charges_base": 5000,
                "dpe_classe": "D",
                "statut_bien": "Loue",
                "valeur_achat": 20000000,
                "taxe_fonciere": 120000,
            }
        ],
    )
    monkeypatch.setattr(
        service,
        "get_export_travaux_filtre",
        lambda *_: [
            {
                "id_travaux": "TR1",
                "adresse_complete": "1 rue A",
                "type_travaux": "Peinture",
                "description": "",
                "prestataire": "Artisan A",
                "date_debut": "2026-02-01",
                "date_fin": "2026-02-03",
                "montant_ht": 100000,
                "montant_ttc": 120000,
                "statut": "termine",
                "deductible": True,
            }
        ],
    )
    monkeypatch.setattr(
        service,
        "get_export_sinistres_filtre",
        lambda *_: [
            {
                "id_sinistre": "S1",
                "adresse_complete": "1 rue A",
                "date_sinistre": "2026-03-01",
                "nature": "Degat des eaux",
                "assureur": "Assur A",
                "num_declaration": "DEC-1",
                "montant_estime": 150000,
                "montant_indemnise": 100000,
                "statut": "ouvert",
                "date_declaration": "2026-03-02",
                "date_cloture": "",
                "notes": "",
            }
        ],
    )
    monkeypatch.setattr(
        service,
        "get_export_baux_filtre",
        lambda *_: [
            {
                "id_bail": "BA1",
                "identite_complete": "Dupont Jean",
                "adresse_complete": "1 rue A",
                "version": 1,
                "type_bail": "habitation",
                "statut": "signe",
                "date_signature": "2026-01-01",
                "date_generation": "2025-12-20",
            }
        ],
    )
    monkeypatch.setattr(
        service,
        "get_export_documents_filtre",
        lambda *_: [
            {
                "id_document": "DOC1",
                "type_entite": "bien",
                "id_entite": "B1",
                "nom_entite": "1 rue A",
                "type_document": "DPE",
                "date_emission": "2026-01-01",
                "date_expiration": "2036-01-01",
                "statut": "valide",
                "jours_restants": 3600,
                "chemin_fichier": "docs/dpe.pdf",
            }
        ],
    )
    monkeypatch.setattr(
        service,
        "get_export_regularisations_filtre",
        lambda *_: [
            {
                "id_reg": "REG1",
                "annee": 2026,
                "identite_complete": "Dupont Jean",
                "adresse_complete": "1 rue A",
                "charges_appelees": 10000,
                "charges_reelles": 12000,
                "ecart": 2000,
                "statut": "a_regler",
                "notes": "",
            }
        ],
    )
    monkeypatch.setattr(
        service,
        "get_export_releve_bancaire_filtre",
        lambda *_: [
            {
                "id_ligne": "RB1",
                "date_operation": "2026-01-10",
                "libelle": "Virement",
                "montant": 75000,
                "nom_societe": "SCI Test",
                "statut": "rapproche",
                "id_transaction_matched": "T1",
                "reference_banque": "REF1",
            }
        ],
    )
    monkeypatch.setattr(
        service,
        "calculer_score_sante",
        lambda *_: {
            "score": 98,
            "grade": "A",
            "nb_total_anomalies": 1,
            "anomalies": [{"type": "mineure", "count": 1, "penalite_totale": 2, "detail": "ok"}],
        },
    )
    monkeypatch.setattr(
        service,
        "get_export_historique_revisions",
        lambda *_: [
            {
                "date_revision": "2026-01-01",
                "identite_complete": "Dupont Jean",
                "adresse_complete": "1 rue A",
                "ancien_loyer": 70000,
                "nouveau_loyer": 71000,
                "variation_pct": 1.43,
                "indice": "IRL",
                "trimestre_ref": "2025T4",
                "trimestre_nouveau": "2026T1",
                "plafonne": False,
            }
        ],
    )
    monkeypatch.setattr(
        service,
        "get_export_etats_lieux",
        lambda *_: [
            {
                "date_edl": "2026-01-01",
                "type_edl": "entree",
                "identite_complete": "Dupont Jean",
                "adresse_complete": "1 rue A",
                "realise_par": "Agent",
                "statut": "signe",
                "nb_pieces": 2,
                "nb_degradations": 0,
                "releve_compteur_eau": "10",
                "releve_compteur_elec": "20",
                "releve_compteur_gaz": "30",
                "nb_jeux_cles": 2,
                "observations_generales": "",
            }
        ],
    )

    buf, nom = service.generer_export_excel_global({"id_societe": "SOC1"})
    assert nom.endswith("_filtre.xlsx")

    wb = openpyxl.load_workbook(io.BytesIO(buf.getvalue()))
    ws_loc = wb["Locataires"]
    ws_flux = wb["Flux financiers"]
    ws_travaux = wb["Travaux"]
    ws_sinistres = wb["Sinistres"]
    ws_regs = wb["Regularisations charges"]
    ws_releve = wb["Releve bancaire"]
    ws_revisions = wb["Revisions"]

    assert ws_loc["A1"].value == "ID"
    assert ws_loc["I2"].value == 700.0
    assert ws_loc["K2"].value == 750.0
    assert ws_flux["A1"].value == "ID Transaction"
    assert ws_flux["E2"].value == 700.0
    assert ws_travaux["H2"].value == 1000.0
    assert ws_travaux["I2"].value == 1200.0
    assert ws_sinistres["G2"].value == 1500.0
    assert ws_sinistres["H2"].value == 1000.0
    assert ws_regs["E2"].value == 100.0
    assert ws_regs["F2"].value == 120.0
    assert ws_regs["G2"].value == 20.0
    assert ws_releve["D2"].value == 750.0
    assert ws_revisions["D1"].value == "Ancien loyer (EUR)"
    assert ws_revisions["D2"].value == 700.0
    assert ws_revisions["E2"].value == 710.0
