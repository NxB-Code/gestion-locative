"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.gestion_deleguee import (
    insert_versement_gestionnaire,
    update_versement_gestionnaire,
    delete_versement_gestionnaire,
    get_versement_by_id,
    get_versements_gestionnaire,
)

_MSG_DATE_2026 = "Le logiciel démarre au 01/01/2026. Les données antérieures sont gérées hors logiciel."

@pytest.fixture
def bien_delegue(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute("""
        INSERT OR IGNORE INTO societes
            (id_societe, nom_societe, forme_juridique, archive)
        VALUES ('soc_p5', 'SCI P5', 'SCI IR', 0)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, type_lot, regime_location,
             surface_m2, loyer_hc_base, charges_base, archive,
             gestion_deleguee, gestionnaire_nom)
        VALUES ('bien_p5', 'soc_p5', '10 rue de la Paix, Paris',
                'Appartement', 'Vide', 60.0, 80000, 5000, 0, 1, 'Agence Paix')
    """)
    conn.commit()
    conn.close()
    return 'bien_p5'

class TestInsertVersementGestionnaire:
    """Documentation retirée de la version publique."""

    def test_insertion_reussie_date_valide(self, bien_delegue, db_test):
        """Documentation retirée de la version publique."""
        data = {
            'id_bien':                  'bien_p5',
            'date_versement':           '2026-01-15',
            'loyer_brut_encaisse':      85000,
            'honoraires_gestionnaire':  5000,
            'autres_retenues':          0,
            'montant_net_recu':         80000,
            'gestionnaire_nom':         'Agence Paix',
            'notes':                    'Premier versement test',
        }
        id_v = insert_versement_gestionnaire(data)
        assert id_v.startswith('VERS-'), "L'id doit commencer par VERS-"
        row = get_versement_by_id(id_v)
        assert row is not None
        assert row['date_versement'] == '2026-01-15'
        assert row['montant_net_recu'] == 80000
        assert row['gestionnaire_nom'] == 'Agence Paix'

    def test_rejet_date_anterieure_2026(self, bien_delegue, db_test):
        """Documentation retirée de la version publique."""
        data = {
            'id_bien':        'bien_p5',
            'date_versement': '2025-12-31',
            'montant_net_recu': 80000,
        }
        with pytest.raises(ValueError) as exc_info:
            insert_versement_gestionnaire(data)
        assert _MSG_DATE_2026 in str(exc_info.value), (
            f"Message d'erreur attendu : '{_MSG_DATE_2026}', "
            f"obtenu : '{exc_info.value}'"
        )

    def test_rejet_date_2025_janvier(self, bien_delegue, db_test):
        """Documentation retirée de la version publique."""
        data = {
            'id_bien':        'bien_p5',
            'date_versement': '2025-01-01',
            'montant_net_recu': 0,
        }
        with pytest.raises(ValueError):
            insert_versement_gestionnaire(data)

class TestLectureVersements:
    """Documentation retirée de la version publique."""

    def test_tri_decroissant(self, bien_delegue, db_test):
        """Documentation retirée de la version publique."""
        insert_versement_gestionnaire({
            'id_bien': 'bien_p5', 'date_versement': '2026-01-15',
            'montant_net_recu': 80000,
        })
        insert_versement_gestionnaire({
            'id_bien': 'bien_p5', 'date_versement': '2026-03-01',
            'montant_net_recu': 80000,
        })
        insert_versement_gestionnaire({
            'id_bien': 'bien_p5', 'date_versement': '2026-02-01',
            'montant_net_recu': 80000,
        })
        liste = get_versements_gestionnaire(id_bien='bien_p5')
        dates = [r['date_versement'] for r in liste]
        assert dates == sorted(dates, reverse=True), "Tri décroissant attendu"

class TestUpdateVersement:
    """Documentation retirée de la version publique."""

    def test_mise_a_jour_montant_et_notes(self, bien_delegue, db_test):
        """Documentation retirée de la version publique."""
        id_v = insert_versement_gestionnaire({
            'id_bien': 'bien_p5', 'date_versement': '2026-02-15',
            'montant_net_recu': 80000, 'notes': 'avant modif',
        })
        update_versement_gestionnaire(id_v, {
            'id_bien': 'bien_p5', 'date_versement': '2026-02-15',
            'loyer_brut_encaisse': 90000, 'honoraires_gestionnaire': 5000,
            'autres_retenues': 0, 'montant_net_recu': 85000,
            'gestionnaire_nom': 'Agence Actualisée',
            'notes': 'après modif',
            'pdf_cr_chemin': '', 'pdf_cr_nom_affiche': '',
        })
        row = get_versement_by_id(id_v)
        assert row['montant_net_recu'] == 85000
        assert row['notes'] == 'après modif'
        assert row['gestionnaire_nom'] == 'Agence Actualisée'

    def test_update_rejet_date_2025(self, bien_delegue, db_test):
        """Documentation retirée de la version publique."""
        id_v = insert_versement_gestionnaire({
            'id_bien': 'bien_p5',
            'date_versement': '2026-02-15',
            'montant_net_recu': 80000,
        })
        with pytest.raises(ValueError) as exc_info:
            update_versement_gestionnaire(id_v, {
                'id_bien': 'bien_p5',
                'date_versement': '2025-06-01',
                'loyer_brut_encaisse': 0,
                'honoraires_gestionnaire': 0,
                'autres_retenues': 0,
                'montant_net_recu': 80000,
                'gestionnaire_nom': '',
                'notes': '',
                'pdf_cr_chemin': '',
                'pdf_cr_nom_affiche': '',
            })
        assert _MSG_DATE_2026 in str(exc_info.value)

class TestDeleteVersement:
    """Documentation retirée de la version publique."""

    def test_suppression_supprime_enregistrement(self, bien_delegue, db_test):
        """Documentation retirée de la version publique."""
        id_v = insert_versement_gestionnaire({
            'id_bien': 'bien_p5', 'date_versement': '2026-04-01',
            'montant_net_recu': 80000,
        })
        delete_versement_gestionnaire(id_v)
        assert get_versement_by_id(id_v) is None

    def test_suppression_efface_pdf_sur_disque(self, bien_delegue, db_test, tmp_path, monkeypatch):
        """Documentation retirée de la version publique."""
        import db.gestion_deleguee as gd_module
        import db.core as core_module

        faux_pdf = tmp_path / "cr_test.pdf"
        faux_pdf.write_bytes(b"%PDF-1.4 fake")

        monkeypatch.setattr(core_module, 'UPLOAD_DIR', str(tmp_path))
        monkeypatch.setattr(gd_module, 'UPLOAD_DIR', str(tmp_path))

        chemin_relatif = "cr_test.pdf"

        id_v = insert_versement_gestionnaire({
            'id_bien': 'bien_p5', 'date_versement': '2026-05-01',
            'montant_net_recu': 80000,
            'pdf_cr_chemin': chemin_relatif,
            'pdf_cr_nom_affiche': 'CR Mai 2026.pdf',
        })

        assert faux_pdf.exists(), "Le fichier PDF doit exister avant suppression"
        delete_versement_gestionnaire(id_v)
        assert not faux_pdf.exists(), "Le fichier PDF doit être supprimé du disque"
