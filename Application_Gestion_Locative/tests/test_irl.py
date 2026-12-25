"""Documentation retirée de la version publique."""
import pytest
from database import calculer_nouveau_loyer_irl

class TestCalculIRLNominal:
    """Documentation retirée de la version publique."""

    def test_cas_reference_mission(self):
        """Documentation retirée de la version publique."""
        assert calculer_nouveau_loyer_irl(70000, 130.52, 143.46) == (76940, 9.91, False)

    def test_indices_identiques(self):
        """Documentation retirée de la version publique."""
        nouveau, variation, plafonne = calculer_nouveau_loyer_irl(70000, 130.52, 130.52)
        assert nouveau is None
        assert variation is None
        assert plafonne is False

    def test_indice_en_baisse(self):
        """Documentation retirée de la version publique."""
        nouveau, variation, plafonne = calculer_nouveau_loyer_irl(70000, 143.46, 130.52)
        assert nouveau < 70000
        assert variation < 0.0
        assert plafonne is False

    def test_arrondi_centime(self):
        """Documentation retirée de la version publique."""
        nouveau, variation, plafonne = calculer_nouveau_loyer_irl(52520, 130.52, 143.46)
        assert isinstance(nouveau, int)

    def test_loyer_zero(self):
        """Documentation retirée de la version publique."""
        nouveau, variation, plafonne = calculer_nouveau_loyer_irl(0, 130.52, 143.46)
        assert nouveau is None
        assert variation is None
        assert plafonne is False

    def test_petit_loyer(self):
        """Documentation retirée de la version publique."""
        nouveau, variation, plafonne = calculer_nouveau_loyer_irl(1, 130.52, 143.46)
        assert nouveau >= 0

    def test_loyer_eleve(self):
        """Documentation retirée de la version publique."""
        nouveau, variation, plafonne = calculer_nouveau_loyer_irl(300000, 130.52, 143.46)
        assert isinstance(nouveau, int)
        assert nouveau > 300000

    def test_commercial_legacy_reste_distinct(self, db_test):
        """Documentation retirée de la version publique."""
        import sqlite3
        from db.loyers import _calculer_nouveau_loyer_commercial_legacy, get_revision_locataires
        assert _calculer_nouveau_loyer_commercial_legacy(50000, 123.45, 130) == (51750, 3.5, True)
        with sqlite3.connect(db_test) as c:
            c.execute("INSERT INTO societes(id_societe,nom_societe) VALUES ('S','S')")
            c.execute("INSERT INTO biens(id_bien,id_societe,surface_m2,regime_location,indice_revision) "
                      "VALUES ('B','S',50,'Commercial 3-6-9','ILC')")
            c.execute("INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,statut_locataire,date_entree_bail,"
                      "loyer_hc_bail,loyer_hc_indexe,trimestre_irl_ref,indice_type_commercial) "
                      "VALUES ('L','L','B','Actif','2025-01-01',50000,50000,'T1-2025','ILC')")
            for trimestre, valeur in (('T1', 123.45), ('T2', 130.0)):
                c.execute("INSERT INTO indices_ilc_ilat (type_indice,trimestre,annee,valeur,variation,cle) "
                          "VALUES ('ILC',?,2025,?,0,?)", (trimestre, valeur, f'ILC-{trimestre}-2025'))
        ligne = next(r for r in get_revision_locataires() if r['id_locataire'] == 'L')
        assert ligne['nouveau_loyer'] is None and ligne['plafonne_irl'] is False

class TestRatioIRLSansDoubleCap:
    """Documentation retirée de la version publique."""

    def test_absence_double_cap_irl(self):
        """Documentation retirée de la version publique."""
        assert calculer_nouveau_loyer_irl(100000, 131.12, 135.84) == (103600, 3.60, False)

    def test_cap_non_applique_variation_faible(self):
        """Documentation retirée de la version publique."""
        nouveau, variation, plafonne = calculer_nouveau_loyer_irl(100000, 131.84, 136.27)
        assert nouveau == 103360
        assert variation == 3.36
        assert plafonne is False

    def test_variation_negative_non_plafonnee(self):
        """Documentation retirée de la version publique."""
        nouveau, variation, plafonne = calculer_nouveau_loyer_irl(100000, 140.0, 138.0)
        assert nouveau == 98571
        assert variation == -1.43
        assert plafonne is False

    def test_variation_exactement_35_pct(self):
        """Documentation retirée de la version publique."""

        nouveau, variation, plafonne = calculer_nouveau_loyer_irl(100000, 100.0, 103.5)
        assert nouveau == 103500
        assert variation == 3.5
        assert plafonne is False

class TestCalculIRLCasLimites:
    """Documentation retirée de la version publique."""

    def test_indice_ref_none(self):
        """Documentation retirée de la version publique."""
        nouveau, variation, plafonne = calculer_nouveau_loyer_irl(70000, None, 143.46)
        assert nouveau is None
        assert variation is None
        assert plafonne is False

    def test_indice_dernier_none(self):
        """Documentation retirée de la version publique."""
        nouveau, variation, plafonne = calculer_nouveau_loyer_irl(70000, 130.52, None)
        assert nouveau is None
        assert variation is None
        assert plafonne is False

    def test_indice_ref_zero(self):
        """Documentation retirée de la version publique."""
        nouveau, variation, plafonne = calculer_nouveau_loyer_irl(70000, 0, 143.46)
        assert nouveau is None
        assert variation is None
        assert plafonne is False

    def test_indice_ref_negatif(self):
        """Documentation retirée de la version publique."""
        nouveau, variation, plafonne = calculer_nouveau_loyer_irl(70000, -1.0, 143.46)
        assert nouveau is None
        assert variation is None
        assert plafonne is False

    def test_tous_indices_none(self):
        """Documentation retirée de la version publique."""
        nouveau, variation, plafonne = calculer_nouveau_loyer_irl(70000, None, None)
        assert nouveau is None
        assert variation is None
        assert plafonne is False

class TestCoherenceFormule:
    """Documentation retirée de la version publique."""

    def test_variation_pct_coherente(self):
        """Documentation retirée de la version publique."""
        nouveau, variation, plafonne = calculer_nouveau_loyer_irl(70000, 131.84, 136.27)
        variation_attendue = round((136.27 / 131.84 - 1) * 100, 2)
        assert variation == variation_attendue
        assert plafonne is False

    def test_formula_exacte(self):
        """Documentation retirée de la version publique."""
        loyer_base = 70000
        val_ref  = 131.84
        val_last = 136.27
        expected = int(round(loyer_base * val_last / val_ref))
        nouveau, _, plafonne = calculer_nouveau_loyer_irl(loyer_base, val_ref, val_last)
        assert nouveau == expected
        assert plafonne is False
