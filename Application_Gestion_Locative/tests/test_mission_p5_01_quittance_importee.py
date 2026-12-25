"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.gestion_deleguee import (
    insert_quittance_importee,
    update_quittance_importee,
    delete_quittance_importee,
    get_quittance_importee_by_id,
)
from db.loyers import get_quittances_unifiees

_MSG_DATE_2026 = "Le logiciel démarre au 01/01/2026. Les données antérieures sont gérées hors logiciel."

@pytest.fixture
def bien_delegue_qi(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute("""
        INSERT OR IGNORE INTO societes
            (id_societe, nom_societe, forme_juridique, archive)
        VALUES ('soc_qi', 'SCI QI', 'SCI IS', 0)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, type_lot, regime_location,
             surface_m2, loyer_hc_base, charges_base, archive,
             gestion_deleguee, gestionnaire_nom)
        VALUES ('bien_qi', 'soc_qi', '5 avenue Test, Fictiville',
                'Appartement', 'Vide', 35.0, 60000, 3000, 0, 1, 'Agence Test Fictiville')
    """)
    conn.commit()
    conn.close()
    return 'bien_qi'

@pytest.fixture
def flux_solde(db_test, bien_delegue_qi):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)

    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, type_lot, regime_location,
             surface_m2, loyer_hc_base, charges_base, archive, gestion_deleguee)
        VALUES ('bien_direct', 'soc_qi', '1 rue Directe, Paris',
                'Appartement', 'Vide', 50.0, 75000, 5000, 0, 0)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, id_bien_affecte, identite_complete,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, archive)
        VALUES ('loc_direct', 'bien_direct', 'Martine Durand',
                '2026-01-01', '2027-12-31', 'Actif',
                75000, 5000, 75000, 75000, 0, 0)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO flux_financiers
            (id_transaction, id_locataire, mois_facturation,
             loyer_hc_appele, charges_appelees, total_appele,
             total_encaisse_reel, statut_paiement, archive,
             numero_quittance)
        VALUES ('flux_test_01', 'loc_direct', '2026-03',
                75000, 5000, 80000,
                80000, 'Soldé', 0, 'Q-2026-03-001')
    """)
    conn.commit()
    conn.close()
    return 'flux_test_01'

class TestInsertQuittanceImportee:
    """Documentation retirée de la version publique."""

    def test_import_reussi_mois_valide(self, bien_delegue_qi, db_test):
        """Documentation retirée de la version publique."""
        data = {
            'id_bien':        'bien_qi',
            'mois_couvert':   '2026-03',
            'emetteur':       'Agence Test Fictiville',
            'numero_externe': 'Q-AGENCE-2026-03',
            'montant_total':  63000,
            'notes':          'Quittance mars 2026',
        }
        id_qi = insert_quittance_importee(data)
        assert id_qi.startswith('QIMP-'), "L'id doit commencer par QIMP-"
        row = get_quittance_importee_by_id(id_qi)
        assert row is not None
        assert row['mois_couvert'] == '2026-03'
        assert row['montant_total'] == 63000
        assert row['emetteur'] == 'Agence Test Fictiville'

    def test_rejet_mois_anterieur_2026(self, bien_delegue_qi, db_test):
        """Documentation retirée de la version publique."""
        data = {
            'id_bien':      'bien_qi',
            'mois_couvert': '2025-11',
            'montant_total': 60000,
        }
        with pytest.raises(ValueError) as exc_info:
            insert_quittance_importee(data)
        assert _MSG_DATE_2026 in str(exc_info.value)

    def test_import_sans_mois_couvert_autorise(self, bien_delegue_qi, db_test):
        """Documentation retirée de la version publique."""
        data = {
            'id_bien':      'bien_qi',
            'mois_couvert': '',
            'montant_total': 60000,
        }
        id_qi = insert_quittance_importee(data)
        assert id_qi.startswith('QIMP-')

class TestUpdateQuittanceImportee:
    """Documentation retirée de la version publique."""

    def test_update_rejet_mois_2025(self, bien_delegue_qi, db_test):
        """Documentation retirée de la version publique."""
        id_qi = insert_quittance_importee({
            'id_bien': 'bien_qi',
            'mois_couvert': '2026-06',
            'montant_total': 63000,
        })
        with pytest.raises(ValueError) as exc_info:
            update_quittance_importee(id_qi, {
                'id_bien': 'bien_qi',
                'id_locataire': None,
                'mois_couvert': '2025-12',
                'emetteur': '',
                'numero_externe': '',
                'montant_total': 63000,
                'fichier_pdf_chemin': '',
                'fichier_pdf_nom_affiche': '',
                'notes': '',
            })
        assert _MSG_DATE_2026 in str(exc_info.value)

class TestQuittancesUnifiees:
    """Documentation retirée de la version publique."""

    def test_fusion_deux_sources(self, flux_solde, bien_delegue_qi, db_test):
        """Documentation retirée de la version publique."""

        insert_quittance_importee({
            'id_bien':      'bien_qi',
            'mois_couvert': '2026-03',
            'montant_total': 63000,
            'emetteur':     'Agence Test Fictiville',
        })

        unifiees = get_quittances_unifiees()
        sources = [q['source'] for q in unifiees]

        assert 'generee' in sources, "Au moins une quittance générée attendue"
        assert 'importee' in sources, "Au moins une quittance importée attendue"

    def test_source_generee_a_champs_normalises(self, flux_solde, db_test):
        """Documentation retirée de la version publique."""
        unifiees = get_quittances_unifiees()
        generees = [q for q in unifiees if q['source'] == 'generee']
        assert generees, "Au moins une quittance générée attendue"
        for q in generees:
            assert 'id_ref' in q
            assert 'cle_tri' in q
            assert 'statut_affiche' in q
            assert 'mois_affiche' in q

    def test_source_importee_a_champs_normalises(self, bien_delegue_qi, db_test):
        """Documentation retirée de la version publique."""
        insert_quittance_importee({
            'id_bien': 'bien_qi', 'mois_couvert': '2026-04',
            'montant_total': 63000,
        })
        unifiees = get_quittances_unifiees()
        importees = [q for q in unifiees if q['source'] == 'importee']
        assert importees, "Au moins une quittance importée attendue"
        for q in importees:
            assert q['statut_affiche'] == 'Archivée'
            assert 'id_ref' in q
            assert q['id_ref'].startswith('QIMP-')

    def test_tri_decroissant(self, flux_solde, bien_delegue_qi, db_test):
        """Documentation retirée de la version publique."""
        insert_quittance_importee({
            'id_bien': 'bien_qi', 'mois_couvert': '2026-01',
            'montant_total': 60000,
        })
        unifiees = get_quittances_unifiees()
        cles = [q['cle_tri'] for q in unifiees if q['cle_tri']]
        assert cles == sorted(cles, reverse=True), "Tri décroissant attendu"

    def test_emetteur_affiche_dans_importee(self, bien_delegue_qi, db_test):
        """Documentation retirée de la version publique."""
        insert_quittance_importee({
            'id_bien': 'bien_qi',
            'mois_couvert': '2026-04',
            'montant_total': 63000,
            'emetteur': 'Agence Rennes',
        })
        unifiees = get_quittances_unifiees()
        importees = [q for q in unifiees if q['source'] == 'importee']
        assert importees, "Au moins une quittance importée attendue"
        assert any(q.get('emetteur_affiche') == 'Agence Rennes' for q in importees)

class TestDeleteQuittanceImportee:
    """Documentation retirée de la version publique."""

    def test_suppression_efface_pdf_sur_disque(self, bien_delegue_qi, db_test, tmp_path, monkeypatch):
        """Documentation retirée de la version publique."""
        import db.gestion_deleguee as gd_module
        import db.core as core_module

        faux_pdf = tmp_path / "quittance_test.pdf"
        faux_pdf.write_bytes(b"%PDF-1.4 fake quittance")

        monkeypatch.setattr(core_module, 'UPLOAD_DIR', str(tmp_path))
        monkeypatch.setattr(gd_module, 'UPLOAD_DIR', str(tmp_path))

        chemin_relatif = "quittance_test.pdf"
        id_qi = insert_quittance_importee({
            'id_bien':               'bien_qi',
            'mois_couvert':          '2026-06',
            'montant_total':         63000,
            'fichier_pdf_chemin':    chemin_relatif,
            'fichier_pdf_nom_affiche': 'Quittance Juin 2026.pdf',
        })

        assert faux_pdf.exists(), "Le PDF doit exister avant suppression"
        delete_quittance_importee(id_qi)
        assert not faux_pdf.exists(), "Le PDF doit être supprimé du disque"
        assert get_quittance_importee_by_id(id_qi) is None
