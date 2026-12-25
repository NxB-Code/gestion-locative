"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.syndics import (
    get_syndics,
    get_syndic,
    insert_syndic,
    update_syndic,
    delete_syndic,
    get_biens_par_syndic,
    get_syndics_par_bien,
    get_syndic_actuel_du_bien,
    lier_bien_syndic,
    delier_bien_syndic,
)
from db.gestion_deleguee import (
    insert_quittance_importee,
    get_quittance_importee_by_id,
)

@pytest.fixture
def base_syndics(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute("""
        INSERT OR IGNORE INTO societes
            (id_societe, nom_societe, forme_juridique, archive)
        VALUES ('soc_syn', 'SCI Syndic Test', 'SCI IR', 0)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, type_lot, regime_location,
             surface_m2, loyer_hc_base, charges_base, archive)
        VALUES ('bien_syn_a', 'soc_syn', '10 rue de la Paix, 75001 Paris',
                'Appartement', 'Vide', 45.0, 80000, 5000, 0)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, type_lot, regime_location,
             surface_m2, loyer_hc_base, charges_base, archive)
        VALUES ('bien_syn_b', 'soc_syn', '10 rue de la Paix, 75001 Paris - Lot B',
                'Appartement', 'Vide', 30.0, 65000, 4000, 0)
    """)
    conn.commit()
    conn.close()
    return db_test

@pytest.fixture
def syndic_test(base_syndics):
    """Documentation retirée de la version publique."""
    id_syn = insert_syndic({
        "nom": "Cabinet Chevalier Syndic",
        "forme_juridique": "Syndic professionnel",
        "siret": "12345678901234",
        "telephone": "01 23 45 67 89",
        "email": "exemple05@example.invalid",
        "statut": "Actif",
    })
    return id_syn

@pytest.fixture
def syndic_avec_bien(base_syndics, syndic_test):
    """Documentation retirée de la version publique."""
    lier_bien_syndic("bien_syn_a", syndic_test, "2026-01-01", notes="Mandat initial")
    return syndic_test, "bien_syn_a"

class TestSchemaTables:
    """Documentation retirée de la version publique."""

    def test_table_syndics_existe(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        colonnes = [r[1] for r in conn.execute("PRAGMA table_info(syndics)").fetchall()]
        conn.close()
        attendues = [
            "id_syndic", "nom", "statut", "siret",
            "honoraires_syndic_annuel_centimes",
            "numero_carte_pro_g", "numero_registre_copros",
            "portail_url", "portail_identifiant",
        ]
        for col in attendues:
            assert col in colonnes, f"Colonne manquante dans syndics : {col}"

    def test_table_bien_syndics_existe(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        colonnes = [r[1] for r in conn.execute("PRAGMA table_info(bien_syndics)").fetchall()]
        conn.close()
        attendues = ["id_bien", "id_syndic", "date_debut", "date_fin", "notes"]
        for col in attendues:
            assert col in colonnes, f"Colonne manquante dans bien_syndics : {col}"

    def test_colonnes_fk_quittances_importees(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        colonnes = [r[1] for r in conn.execute("PRAGMA table_info(quittances_importees)").fetchall()]
        conn.close()
        assert "id_emetteur_gestionnaire" in colonnes, \
            "Colonne id_emetteur_gestionnaire manquante dans quittances_importees"
        assert "id_emetteur_syndic" in colonnes, \
            "Colonne id_emetteur_syndic manquante dans quittances_importees"

class TestCRUDSyndic:
    """Documentation retirée de la version publique."""

    def test_insert_syndic_genere_id_prefixe(self, base_syndics):
        """Documentation retirée de la version publique."""
        id_syn = insert_syndic({"nom": "Syndic Alpha", "statut": "Actif"})
        assert id_syn.startswith("SYN-"), f"Prefixe SYN- attendu, obtenu : {id_syn}"
        assert len(id_syn) == 12

    def test_insert_syndic_persiste_champs(self, base_syndics):
        """Documentation retirée de la version publique."""
        id_syn = insert_syndic({
            "nom": "Syndicex Test",
            "forme_juridique": "Syndic professionnel",
            "siret": "98765432109876",
            "email": "syndicex@example.com",
            "statut": "Actif",
            "honoraires_syndic_annuel_centimes": 120000,
            "numero_registre_copros": "AB12345",
        })
        row = get_syndic(id_syn)
        assert row is not None
        assert row["nom"] == "Syndicex Test"
        assert row["forme_juridique"] == "Syndic professionnel"
        assert row["email"] == "syndicex@example.com"
        assert row["honoraires_syndic_annuel_centimes"] == 120000
        assert row["numero_registre_copros"] == "AB12345"

    def test_insert_syndic_nom_vide_leve_valueerror(self, base_syndics):
        """Documentation retirée de la version publique."""
        with pytest.raises(ValueError):
            insert_syndic({"nom": "", "statut": "Actif"})

    def test_update_syndic_modifie_champs(self, syndic_test):
        """Documentation retirée de la version publique."""
        ok = update_syndic(syndic_test, {
            "nom": "Cabinet Chevalier Syndic SARL",
            "statut": "Inactif",
            "honoraires_syndic_annuel_centimes": 150000,
        })
        assert ok is True
        row = get_syndic(syndic_test)
        assert row["nom"] == "Cabinet Chevalier Syndic SARL"
        assert row["statut"] == "Inactif"
        assert row["honoraires_syndic_annuel_centimes"] == 150000

    def test_update_syndic_nom_vide_leve_valueerror(self, syndic_test):
        """Documentation retirée de la version publique."""
        with pytest.raises(ValueError):
            update_syndic(syndic_test, {"nom": ""})

    def test_get_syndics_filtre_actifs(self, base_syndics):
        """Documentation retirée de la version publique."""
        insert_syndic({"nom": "Syndic Actif A", "statut": "Actif"})
        insert_syndic({"nom": "Syndic Inactif B", "statut": "Inactif"})
        actifs = get_syndics(actifs_seulement=True)
        noms = [s["nom"] for s in actifs]
        assert "Syndic Actif A" in noms
        assert "Syndic Inactif B" not in noms

    def test_get_syndics_recherche_par_nom(self, base_syndics):
        """Documentation retirée de la version publique."""
        insert_syndic({"nom": "Gerimmo Immobilier", "statut": "Actif"})
        insert_syndic({"nom": "Syndifictif Gestion", "statut": "Actif"})
        resultats = get_syndics(recherche="gerimmo")
        noms = [s["nom"] for s in resultats]
        assert "Gerimmo Immobilier" in noms
        assert "Syndifictif Gestion" not in noms

    def test_delete_syndic_sans_liens(self, base_syndics):
        """Documentation retirée de la version publique."""
        id_syn = insert_syndic({"nom": "Syndic Orphelin", "statut": "Actif"})
        ok, raison = delete_syndic(id_syn)
        assert ok is True
        assert raison == ""
        assert get_syndic(id_syn) is None

class TestGardesFKDeleteSyndic:
    """Documentation retirée de la version publique."""

    def test_c4_refus_suppression_si_quittance_liee(self, base_syndics, syndic_test):
        """Documentation retirée de la version publique."""
        insert_quittance_importee({
            "id_bien": "bien_syn_a",
            "mois_couvert": "2026-03",
            "montant_total": 50000,
            "id_emetteur_syndic": syndic_test,
        })
        ok, raison = delete_syndic(syndic_test)
        assert ok is False
        assert "quittance" in raison.lower() or "impossible" in raison.lower()

    def test_c5_refus_suppression_si_document_lie(self, db_test, syndic_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        conn.execute("""
            INSERT INTO documents
                (id_document, type_entite, id_entite, type_document, nom_fichier, date_emission)
            VALUES ('doc_syn_01', 'syndic', ?, 'Contrat de syndic', 'contrat_2026.pdf', '2026-01-01')
        """, (syndic_test,))
        conn.commit()
        conn.close()
        ok, raison = delete_syndic(syndic_test)
        assert ok is False
        assert "document" in raison.lower() or "impossible" in raison.lower()

    def test_c6_refus_suppression_si_mandat_bien_lie(self, syndic_avec_bien):
        """Documentation retirée de la version publique."""
        id_syndic, _ = syndic_avec_bien
        ok, raison = delete_syndic(id_syndic)
        assert ok is False
        assert "mandat" in raison.lower() or "impossible" in raison.lower()

class TestLierDelierBienSyndic:
    """Documentation retirée de la version publique."""

    def test_c7_lier_bien_syndic_reussi(self, base_syndics, syndic_test):
        """Documentation retirée de la version publique."""
        ok = lier_bien_syndic("bien_syn_a", syndic_test, "2026-02-01", notes="Test mandat")
        assert ok is True
        actuel = get_syndic_actuel_du_bien("bien_syn_a")
        assert actuel is not None
        assert actuel["id_syndic"] == syndic_test
        assert actuel["notes_mandat"] == "Test mandat"

    def test_c7_delier_bien_syndic_met_a_jour_date_fin(self, syndic_avec_bien):
        """Documentation retirée de la version publique."""
        id_syndic, id_bien = syndic_avec_bien
        ok = delier_bien_syndic(id_bien, id_syndic, "2026-01-01", date_fin="2026-12-31")
        assert ok is True

        actuel = get_syndic_actuel_du_bien(id_bien)
        assert actuel is None

    def test_c15_garde_dec018_date_avant_2026(self, base_syndics, syndic_test):
        """Documentation retirée de la version publique."""
        with pytest.raises(ValueError) as exc_info:
            lier_bien_syndic("bien_syn_a", syndic_test, "2025-12-31")
        assert "2026" in str(exc_info.value)

    def test_garde_dec018_date_vide_refuse(self, base_syndics, syndic_test):
        """Documentation retirée de la version publique."""
        with pytest.raises(ValueError):
            lier_bien_syndic("bien_syn_a", syndic_test, "")

    def test_garde_bien_introuvable(self, base_syndics, syndic_test):
        """Documentation retirée de la version publique."""
        with pytest.raises(ValueError, match="Ce bien n'existe plus"):
            lier_bien_syndic("bien_inexistant", syndic_test, "2026-03-01")

    def test_garde_syndic_introuvable(self, base_syndics):
        """Documentation retirée de la version publique."""
        with pytest.raises(ValueError, match="Ce syndic n'existe plus"):
            lier_bien_syndic("bien_syn_a", "SYN-XXXXXXXX", "2026-03-01")

class TestRequetesConsultation:
    """Documentation retirée de la version publique."""

    def test_c8_get_biens_par_syndic_retourne_biens_actifs(self, syndic_avec_bien):
        """Documentation retirée de la version publique."""
        id_syndic, _ = syndic_avec_bien
        biens = get_biens_par_syndic(id_syndic, actifs_seulement=True)
        assert len(biens) >= 1
        ids = [b["id_bien"] for b in biens]
        assert "bien_syn_a" in ids

    def test_c8_get_syndics_par_bien_retourne_syndic(self, syndic_avec_bien):
        """Documentation retirée de la version publique."""
        id_syndic, id_bien = syndic_avec_bien
        syndics = get_syndics_par_bien(id_bien, actifs_seulement=True)
        assert len(syndics) >= 1
        assert syndics[0]["id_syndic"] == id_syndic

    def test_c8_get_syndic_actuel_du_bien_retourne_actuel(self, syndic_avec_bien):
        """Documentation retirée de la version publique."""
        id_syndic, id_bien = syndic_avec_bien
        actuel = get_syndic_actuel_du_bien(id_bien)
        assert actuel is not None
        assert actuel["id_syndic"] == id_syndic

    def test_c8_get_syndic_actuel_none_si_aucun_mandat(self, base_syndics):
        """Documentation retirée de la version publique."""
        actuel = get_syndic_actuel_du_bien("bien_syn_b")
        assert actuel is None

class TestPolymorphismeDocumentaire:
    """Documentation retirée de la version publique."""

    def test_c9_types_docs_syndic_dans_tous_types_docs(self):
        """Documentation retirée de la version publique."""
        from db.documents import TOUS_TYPES_DOCS, TYPES_DOCS_SYNDIC
        assert "syndic" in TOUS_TYPES_DOCS, "'syndic' manquant dans TOUS_TYPES_DOCS"
        label, types = TOUS_TYPES_DOCS["syndic"]
        assert len(types) >= 5, "Au moins 5 types de documents syndic attendus"

        assert any("Contrat" in t for t in types), "Type 'Contrat de syndic' manquant"
        assert any("AG" in t for t in types), "Type 'PV d'AG' manquant"

    def test_c9_get_documents_type_syndic_fonctionne(self, db_test, syndic_test):
        """Documentation retirée de la version publique."""
        from db.documents import get_documents
        conn = sqlite3.connect(db_test)
        conn.execute("""
            INSERT INTO documents
                (id_document, type_entite, id_entite, type_document, nom_fichier, date_emission)
            VALUES ('doc_syn_test', 'syndic', ?, 'Contrat de syndic', 'contrat_2026.pdf', '2026-01-01')
        """, (syndic_test,))
        conn.commit()
        conn.close()

        docs = get_documents(type_entite="syndic", id_entite=syndic_test)
        assert len(docs) >= 1
        assert docs[0]["id_document"] == "doc_syn_test"

class TestRoutesHTTP:
    """Documentation retirée de la version publique."""

    def test_c10_get_syndics_liste_200(self, app_test):
        """Documentation retirée de la version publique."""
        resp = app_test.get("/syndics")
        assert resp.status_code == 200

    def test_c11_get_syndics_ajouter_200(self, app_test):
        """Documentation retirée de la version publique."""
        resp = app_test.get("/syndics/ajouter")
        assert resp.status_code == 200

    def test_c12_post_syndics_ajouter_cree_et_redirige(self, app_test):
        """Documentation retirée de la version publique."""
        resp = app_test.post("/syndics/ajouter", data={
            "nom": "Syndic HTTP Test",
            "statut": "Actif",
            "forme_juridique": "Syndic professionnel",
        }, follow_redirects=False)

        assert resp.status_code in (301, 302, 303), \
            f"Redirect attendu apres creation, obtenu {resp.status_code}"

    def test_c13_get_syndic_modifier_200(self, app_test, syndic_test):
        """Documentation retirée de la version publique."""
        resp = app_test.get(f"/syndics/{syndic_test}/modifier")
        assert resp.status_code == 200

    def test_c13_get_syndic_detail_200(self, app_test, syndic_test):
        """Documentation retirée de la version publique."""
        resp = app_test.get(f"/syndics/{syndic_test}")
        assert resp.status_code == 200

    def test_c14_post_supprimer_refuse_si_bien_lie(self, app_test, syndic_avec_bien):
        """Documentation retirée de la version publique."""
        id_syndic, _ = syndic_avec_bien
        resp = app_test.post(
            f"/syndics/{id_syndic}/supprimer",
            follow_redirects=True,
        )

        assert get_syndic(id_syndic) is not None

class TestMultiBiensMemmeSyndic:
    """Documentation retirée de la version publique."""

    def test_c16_lier_plusieurs_biens_meme_syndic(self, base_syndics, syndic_test):
        """Documentation retirée de la version publique."""
        lier_bien_syndic("bien_syn_a", syndic_test, "2026-01-01", notes="Lot A")
        lier_bien_syndic("bien_syn_b", syndic_test, "2026-01-01", notes="Lot B")

        biens = get_biens_par_syndic(syndic_test, actifs_seulement=True)
        ids_biens = [b["id_bien"] for b in biens]
        assert "bien_syn_a" in ids_biens, "Lot A doit etre lie au syndic"
        assert "bien_syn_b" in ids_biens, "Lot B doit etre lie au syndic"
        assert len(ids_biens) >= 2, "Au moins 2 biens attendus pour ce syndic"

    def test_c16_chaque_bien_retourne_son_syndic(self, base_syndics, syndic_test):
        """Documentation retirée de la version publique."""
        lier_bien_syndic("bien_syn_a", syndic_test, "2026-01-15")
        lier_bien_syndic("bien_syn_b", syndic_test, "2026-01-15")

        actuel_a = get_syndic_actuel_du_bien("bien_syn_a")
        actuel_b = get_syndic_actuel_du_bien("bien_syn_b")

        assert actuel_a is not None and actuel_a["id_syndic"] == syndic_test
        assert actuel_b is not None and actuel_b["id_syndic"] == syndic_test

class TestPersistanceFKQuittancesImportees:
    """Documentation retirée de la version publique."""

    def test_c17_id_emetteur_syndic_persiste_via_insert(self, base_syndics, syndic_test):
        """Documentation retirée de la version publique."""
        id_qi = insert_quittance_importee({
            "id_bien": "bien_syn_a",
            "mois_couvert": "2026-04",
            "montant_total": 72000,
            "id_emetteur_syndic": syndic_test,
            "id_emetteur_gestionnaire": None,
            "emetteur": "Cabinet Chevalier Syndic",
        })
        row = get_quittance_importee_by_id(id_qi)
        assert row is not None, "La quittance doit etre retrouvable"
        assert row["id_emetteur_syndic"] == syndic_test, (
            f"id_emetteur_syndic attendu {syndic_test!r}, "
            f"obtenu {row['id_emetteur_syndic']!r} — "
            "la colonne est peut-etre absente de l'INSERT (ANO-01)"
        )
        assert row["id_emetteur_gestionnaire"] is None, \
            "id_emetteur_gestionnaire doit etre NULL quand syndic est choisi"

    def test_c18_id_emetteur_gestionnaire_persiste_via_insert(self, db_test):
        """Documentation retirée de la version publique."""

        from db.gestionnaires import insert_gestionnaire
        id_gest = insert_gestionnaire({
            "nom": "Agence Immobiliere Test",
            "statut": "Actif",
        })

        conn = sqlite3.connect(db_test)
        conn.execute("""
            INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive)
            VALUES ('soc_gest_c18', 'SCI C18', 0)
        """)
        conn.execute("""
            INSERT OR IGNORE INTO biens
                (id_bien, id_societe, adresse_complete, type_lot, regime_location,
                 surface_m2, loyer_hc_base, charges_base, archive)
            VALUES ('bien_c18', 'soc_gest_c18', '5 rue C18, 75010 Paris',
                    'Appartement', 'Vide', 40.0, 70000, 4500, 0)
        """)
        conn.commit()
        conn.close()

        id_qi = insert_quittance_importee({
            "id_bien": "bien_c18",
            "mois_couvert": "2026-05",
            "montant_total": 68000,
            "id_emetteur_gestionnaire": id_gest,
            "id_emetteur_syndic": None,
            "emetteur": "Agence Immobiliere Test",
        })
        row = get_quittance_importee_by_id(id_qi)
        assert row is not None, "La quittance doit etre retrouvable"
        assert row["id_emetteur_gestionnaire"] == id_gest, (
            f"id_emetteur_gestionnaire attendu {id_gest!r}, "
            f"obtenu {row['id_emetteur_gestionnaire']!r} — "
            "la colonne est peut-etre absente de l'INSERT (ANO-01)"
        )
        assert row["id_emetteur_syndic"] is None, \
            "id_emetteur_syndic doit etre NULL quand gestionnaire est choisi"
