"""Documentation retirée de la version publique."""
import pytest

from db.loyers import (
    revision_bloquee_dpe,
    _normaliser_classe_dpe,
    get_cap_irl_info,
    CAP_IRL_PCT,
    parser_csv_indices_irl,
    calculer_variation_indice_irl,
    CLASSES_DPE_GELEES,
)

class TestControleDPE:
    """Documentation retirée de la version publique."""

    def test_hausse_dpe_f_bloquee(self):
        assert revision_bloquee_dpe('F', 2.5, is_commercial=False) is True

    def test_hausse_dpe_g_bloquee(self):
        assert revision_bloquee_dpe('G', 0.01, is_commercial=False) is True

    def test_baisse_dpe_f_jamais_bloquee(self):
        assert revision_bloquee_dpe('F', -1.0, is_commercial=False) is False

    def test_variation_nulle_non_bloquee(self):

        assert revision_bloquee_dpe('F', 0, is_commercial=False) is False

    def test_variation_none_non_bloquee(self):

        assert revision_bloquee_dpe('F', None, is_commercial=False) is False

    def test_commercial_jamais_bloque(self):

        assert revision_bloquee_dpe('F', 5.0, is_commercial=True) is False
        assert revision_bloquee_dpe('G', 5.0, is_commercial=True) is False

    def test_dpe_d_non_bloque(self):
        assert revision_bloquee_dpe('D', 5.0, is_commercial=False) is False

    def test_dpe_vide_non_bloquant(self):
        assert revision_bloquee_dpe('', 5.0, is_commercial=False) is False

    def test_normalisation_classe(self):
        assert _normaliser_classe_dpe(' f ') == 'F'
        assert _normaliser_classe_dpe('G (passoire)') == 'G'
        assert _normaliser_classe_dpe(None) == ''

    def test_classes_gelees_sont_f_et_g(self):
        assert set(CLASSES_DPE_GELEES) == {'F', 'G'}

class TestGouvernanceCapIRL:
    """Documentation retirée de la version publique."""

    def test_taux_inchange(self):

        assert CAP_IRL_PCT == 3.5

    def test_info_structure(self):
        info = get_cap_irl_info()
        assert info['taux'] == 3.5
        assert 'valide_jusquau' in info
        assert 'perime' in info
        assert isinstance(info['perime'], bool)
        assert 'temporaire' in info['texte'].lower() or 'pouvoir' in info['texte'].lower()

class TestParsingIndicesINSEE:
    """Documentation retirée de la version publique."""

    def test_format_annee_trimestre_point(self):
        contenu = "Période;Indice\n2024-T1;143.46\n2024-T2;145.17\n"
        res = parser_csv_indices_irl(contenu)
        cles = {l['cle']: l['valeur'] for l in res['lignes']}
        assert cles.get('IRL-T1-2024') == 143.46
        assert cles.get('IRL-T2-2024') == 145.17

    def test_format_virgule_decimale(self):
        contenu = "T3 2024;146,80\n"
        res = parser_csv_indices_irl(contenu)
        assert res['lignes'][0]['cle'] == 'IRL-T3-2024'
        assert res['lignes'][0]['valeur'] == 146.80

    def test_ligne_sans_periode_ignoree(self):

        contenu = "Titre du fichier\n2024-T1;143.46\nligne inutile\n"
        res = parser_csv_indices_irl(contenu)
        cles = [l['cle'] for l in res['lignes']]
        assert cles == ['IRL-T1-2024']

    def test_ligne_avec_periode_mais_valeur_absurde_comptee_ignoree(self):

        contenu = "2024-T1;143.46\n2025-T2;9999999\n"
        res = parser_csv_indices_irl(contenu)
        cles = [l['cle'] for l in res['lignes']]
        assert cles == ['IRL-T1-2024']
        assert res['ignorees'] >= 1

    def test_doublon_dernier_conserve(self):
        contenu = "2024-T1;143.46\n2024-T1;143.99\n"
        res = parser_csv_indices_irl(contenu)
        assert len(res['lignes']) == 1
        assert res['lignes'][0]['valeur'] == 143.99

    def test_valeur_absente_ignoree(self):
        contenu = "2024-T1;\n"
        res = parser_csv_indices_irl(contenu)
        assert res['lignes'] == []

    def test_contenu_vide(self):
        res = parser_csv_indices_irl('')
        assert res['lignes'] == []
        assert res['ignorees'] == 0

class TestVariationRecompute:
    """Documentation retirée de la version publique."""

    def test_variation_calculee(self):
        indices = [
            {'cle': 'IRL-T2-2023', 'valeur': 140.59},
            {'cle': 'IRL-T2-2024', 'valeur': 145.17},
        ]
        var = calculer_variation_indice_irl('T2', 2024, 145.17, indices_existants=indices)
        assert var == round((145.17 / 140.59 - 1) * 100, 2)

    def test_variation_none_si_n_moins_1_absent(self):
        var = calculer_variation_indice_irl('T2', 2024, 145.17, indices_existants=[])
        assert var is None

    def test_variation_trimestre_sans_prefixe(self):
        indices = [{'cle': 'IRL-T2-2023', 'valeur': 100.0}]
        var = calculer_variation_indice_irl('2', 2024, 103.0, indices_existants=indices)
        assert var == 3.0
