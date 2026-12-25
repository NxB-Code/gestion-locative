"""Documentation retirée de la version publique."""
import os
import sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from validators import valider_flux, valider_locataire, valider_depot_garantie, ValidationError

class TestGarde2026FluxStandards:
    """Documentation retirée de la version publique."""

    @pytest.fixture(autouse=True)
    def _base_de_test(self, db_test):

        pass

    def _form_valide(self, mois):
        """Documentation retirée de la version publique."""
        return {
            'id_locataire': 'loc_test',
            'mois_facturation': mois,
            'total_encaisse_reel': '500',
        }

    def test_rejet_mois_2025_12(self):
        """Documentation retirée de la version publique."""
        with pytest.raises(ValidationError) as exc_info:
            valider_flux(self._form_valide('2025-12'))
        messages = ' '.join(exc_info.value.erreurs)
        assert '2026' in messages, (
            "Le message d'erreur doit mentionner 2026. Obtenu : " + messages
        )

    def test_rejet_mois_2025_01(self):
        """Documentation retirée de la version publique."""
        with pytest.raises(ValidationError):
            valider_flux(self._form_valide('2025-01'))

    def test_rejet_mois_2024_06(self):
        """Documentation retirée de la version publique."""
        with pytest.raises(ValidationError):
            valider_flux(self._form_valide('2024-06'))

    def test_accepte_mois_2026_01(self):
        """Documentation retirée de la version publique."""

        result = valider_flux(self._form_valide('2026-01'))
        assert isinstance(result, dict)

    def test_accepte_mois_2026_04(self):
        """Documentation retirée de la version publique."""
        result = valider_flux(self._form_valide('2026-04'))
        assert isinstance(result, dict)

    def test_message_erreur_contient_texte_attendu(self):
        """Documentation retirée de la version publique."""
        with pytest.raises(ValidationError) as exc_info:
            valider_flux(self._form_valide('2025-12'))
        erreur = exc_info.value.erreurs[0]
        assert 'La base démarre au 01/01/2026' in erreur, (
            f"Message inattendu : {erreur}"
        )

class TestWarningDatesBailLocataireActif:
    """Documentation retirée de la version publique."""

    def _form_minimal(self, statut, date_entree='', date_expiration=''):
        """Documentation retirée de la version publique."""
        return {
            'id_locataire':      'loc_avert',
            'identite_complete': 'Dupont Jean',
            'id_bien_affecte':   'bien_x',
            'statut_locataire':  statut,
            'date_entree_bail':  date_entree,
            'date_expiration_bail': date_expiration,
            'loyer_hc_bail':     '800',
            'charges_bail':      '50',
            'nb_mois_dg':        '1',
        }

    def test_warning_actif_sans_date_entree(self):
        """Documentation retirée de la version publique."""
        result = valider_locataire(self._form_minimal('Actif', date_entree='', date_expiration='2027-12-31'))
        avertissements = result.get('avertissements', [])
        assert any('dates de bail' in a or 'bail' in a.lower() for a in avertissements), (
            f"Warning attendu sur dates de bail. Avertissements obtenus : {avertissements}"
        )

    def test_warning_actif_sans_date_expiration(self):
        """Documentation retirée de la version publique."""
        result = valider_locataire(self._form_minimal('Actif', date_entree='2026-01-01', date_expiration=''))
        avertissements = result.get('avertissements', [])
        assert any('bail' in a.lower() for a in avertissements), (
            f"Warning attendu sur dates de bail. Obtenus : {avertissements}"
        )

    def test_warning_actif_sans_dates_du_tout(self):
        """Documentation retirée de la version publique."""
        result = valider_locataire(self._form_minimal('Actif', date_entree='', date_expiration=''))
        avertissements = result.get('avertissements', [])
        assert any('bail' in a.lower() for a in avertissements), (
            f"Warning attendu. Obtenus : {avertissements}"
        )

    def test_pas_de_warning_actif_avec_dates_completes(self):
        """Documentation retirée de la version publique."""
        result = valider_locataire(self._form_minimal('Actif', date_entree='2026-01-01', date_expiration='2029-01-01'))
        avertissements = result.get('avertissements', [])

        warns_bail = [a for a in avertissements if 'dates de bail' in a]
        assert not warns_bail, (
            f"Pas de warning dates bail attendu. Obtenus : {warns_bail}"
        )

    def test_pas_de_warning_sorti_sans_dates(self):
        """Documentation retirée de la version publique."""
        result = valider_locataire(self._form_minimal('Sorti', date_entree='', date_expiration=''))
        avertissements = result.get('avertissements', [])
        warns_bail = [a for a in avertissements if 'dates de bail' in a]
        assert not warns_bail, (
            f"Pas de warning dates bail attendu pour locataire Sorti. Obtenus : {warns_bail}"
        )

    def test_formulaire_senregistre_malgre_warning(self):
        """Documentation retirée de la version publique."""

        try:
            result = valider_locataire(self._form_minimal('Actif', date_entree='', date_expiration=''))
            assert isinstance(result, dict), "Doit retourner un dict"
        except ValidationError as ve:
            pytest.fail(
                f"valider_locataire a levé une ValidationError alors que le warning "
                f"doit être non bloquant. Erreurs : {ve.erreurs}"
            )

class TestValiderDepotGarantieCorrectionM4:
    """Documentation retirée de la version publique."""

    def test_vide_un_mois_ok(self):
        """Documentation retirée de la version publique."""
        loyer = 80000
        dg    = 80000
        assert valider_depot_garantie(dg, loyer, 'Vide') is None

    def test_vide_deux_mois_erreur(self):
        """Documentation retirée de la version publique."""
        loyer  = 80000
        dg     = 160000
        erreur = valider_depot_garantie(dg, loyer, 'Vide')
        assert erreur is not None, "Erreur attendue pour DG > 1 mois en Vide"
        assert 'plafond légal' in erreur.lower() or 'plafond' in erreur.lower()

    def test_meuble_deux_mois_ok(self):
        """Documentation retirée de la version publique."""
        loyer = 80000
        dg    = 160000
        assert valider_depot_garantie(dg, loyer, 'Meublé') is None

    def test_meuble_trois_mois_erreur(self):
        """Documentation retirée de la version publique."""
        loyer  = 80000
        dg     = 240000
        erreur = valider_depot_garantie(dg, loyer, 'Meublé')
        assert erreur is not None, "Erreur attendue pour DG > 2 mois en Meublé"

    def test_type_bail_vide_pas_erreur(self):
        """Documentation retirée de la version publique."""

        loyer  = 80000
        dg     = 500000
        erreur = valider_depot_garantie(dg, loyer, '')
        assert erreur is None, (
            "Sans type_bail, pas de contrôle légal attendu. "
            f"Erreur inattendue : {erreur}"
        )

    def test_type_bail_none_pas_erreur(self):
        """Documentation retirée de la version publique."""
        loyer  = 80000
        dg     = 500000
        erreur = valider_depot_garantie(dg, loyer, None)
        assert erreur is None

class TestBiensDelegueesFiltrageSociete:
    """Documentation retirée de la version publique."""

    def test_filtrage_logique_par_societe(self):
        """Documentation retirée de la version publique."""

        biens_all = [
            {'id_bien': 'b1', 'id_societe': 'soc_A', 'gestion_deleguee': 1},
            {'id_bien': 'b2', 'id_societe': 'soc_B', 'gestion_deleguee': 1},
            {'id_bien': 'b3', 'id_societe': 'soc_A', 'gestion_deleguee': 0},
        ]
        id_societe_active = 'soc_A'

        biens = [b for b in biens_all if b.get('gestion_deleguee') == 1]
        if id_societe_active:
            biens = [b for b in biens if b.get('id_societe') == id_societe_active]

        assert len(biens) == 1, f"Un seul bien attendu pour soc_A. Obtenus : {biens}"
        assert biens[0]['id_bien'] == 'b1'

    def test_sans_filtre_tous_les_biens_deleguees(self):
        """Documentation retirée de la version publique."""
        biens_all = [
            {'id_bien': 'b1', 'id_societe': 'soc_A', 'gestion_deleguee': 1},
            {'id_bien': 'b2', 'id_societe': 'soc_B', 'gestion_deleguee': 1},
            {'id_bien': 'b3', 'id_societe': 'soc_A', 'gestion_deleguee': 0},
        ]
        id_societe_active = None

        biens = [b for b in biens_all if b.get('gestion_deleguee') == 1]
        if id_societe_active:
            biens = [b for b in biens if b.get('id_societe') == id_societe_active]

        assert len(biens) == 2, f"Deux biens délégués attendus sans filtre. Obtenus : {biens}"
