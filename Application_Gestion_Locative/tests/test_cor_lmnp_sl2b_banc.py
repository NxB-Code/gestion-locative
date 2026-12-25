"""Documentation retirée de la version publique."""
import json
import logging

import database as db
from db.core import get_db_context
from db.fiscal import amortissements as amortissements_mod
from db.fiscal import par_regime as par_regime_mod
from db.fiscal.amortissements import (
    initialiser_amortissements_bien, preparer_initialisation_amortissements, resultats_par_exercice,
    travaux_en_charge_a_corriger,
)
from tests.test_cor_lmnp_sl2a import BIEN, SOC, _codes, _entite, _synthese, _travail_c3
from tests.test_cor_lmnp_sl2b import (
    BIEN_B2, TEXTE_DOTATION, _bati, _faire_lever, _ligne_amort_2025, _semer_b2, _travaux_b2,
)
from tests.test_k2_dossier_comptable import _bien, _sql

def _phrase_dotation(nom_du_bien):
    """Documentation retirée de la version publique."""
    return f"Dotation aux amortissements non calculée pour le bien {nom_du_bien} : vérifiez sa fiche d'amortissement."

def test_p_c8_sans_prix_d_achat_l_origine_du_bati_est_aucune_meme_avec_un_terrain(db_test):
    """Documentation retirée de la version publique."""
    apercu = _bati(0)
    assert apercu['bati_origine'] == 'aucun' and apercu['bati_estime'] is False
    apercu = _bati_avec_terrain_sans_prix()
    assert apercu['bati_origine'] == 'aucun'

def _bati_avec_terrain_sans_prix():
    db.execute("UPDATE biens SET valeur_terrain = 2500000 WHERE id_bien = ?", (BIEN_B2,))
    return preparer_initialisation_amortissements(BIEN_B2)

def test_p_c8_le_journal_d_audit_garde_l_origine_du_bati(db_test):
    """Documentation retirée de la version publique."""
    _bati(10_000_000, terrain=2_500_000)
    assert initialiser_amortissements_bien(BIEN_B2)['crees'] == 1
    ligne = db.fetchone("SELECT detail_apres FROM journal_audit WHERE type_action = 'initialisation_amortissements' "
                        "AND entite_id = ?", (BIEN_B2,))
    detail = json.loads(ligne['detail_apres'])
    assert detail['bati_origine'] == 'achat_moins_terrain' and detail['valeur_achat'] == 10_000_000
    assert detail['bati_estime_85_pourcent'] is False

def test_p_c8_un_travail_dont_archive_est_null_n_est_pas_archive(db_test):
    """Documentation retirée de la version publique."""
    _semer_b2([])
    _travaux_b2('TRV-1', 'Rénovation', 1_200_000, '2025-03-15', 10)
    db.execute("UPDATE travaux SET archive = NULL WHERE id_travaux = 'TRV-1'")
    apercu = preparer_initialisation_amortissements(BIEN_B2)
    assert {l.get('id_source') for l in apercu['lignes'] if l.get('id_source')} == {'TRV-1'}

def test_p_c12_la_boucle_commune_journalise_avec_la_trace(db_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    _entite(db_test, 'LMNP')
    _ligne_amort_2025()
    _faire_lever(monkeypatch, amortissements_mod)
    with caplog.at_level(logging.WARNING):
        with get_db_context() as conn:
            resultats_par_exercice(conn, SOC, 2025, 2025)
    traces = [r for r in caplog.records if r.name == amortissements_mod.__name__ and 'C3-B' in r.getMessage()]
    assert len(traces) == 1 and traces[0].levelno == logging.WARNING
    assert traces[0].exc_info and isinstance(traces[0].exc_info[1], RuntimeError)

def test_p_c12_un_bien_sans_adresse_est_nomme_par_son_identifiant(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _entite(db_test, 'LMNP')
    _sql(db_test, "UPDATE biens SET adresse_complete = NULL WHERE id_bien = ?", (BIEN,))
    texte = _phrase_dotation('C3-B')
    _faire_lever(monkeypatch, amortissements_mod)
    with get_db_context() as conn:
        lignes = resultats_par_exercice(conn, SOC, 2025, 2025)
    assert lignes[0]['alertes_dotation'] == [texte]

def test_p_c12_la_synthese_nomme_aussi_par_l_identifiant_un_bien_sans_adresse(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _entite(db_test, 'LMNP')
    _sql(db_test, "UPDATE biens SET adresse_complete = NULL WHERE id_bien = ?", (BIEN,))
    _faire_lever(monkeypatch, par_regime_mod)
    assert _phrase_dotation('C3-B') in _synthese(2026)['alertes']

def _deux_biens_dont_le_premier_echoue(db_test, monkeypatch, echouent=('C3-B',)):
    _entite(db_test, 'LMNP')
    _bien(db_test, 'C3-B2', SOC)

    def _selon_le_bien(id_bien, *args, **kwargs):
        if id_bien in echouent:
            raise RuntimeError("dotation illisible")
        return {'total_dotation': 12345}
    monkeypatch.setattr(par_regime_mod, 'calculer_amortissements', _selon_le_bien)

def test_p_c12_seul_le_bien_en_echec_est_marque_a_servir(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _deux_biens_dont_le_premier_echoue(db_test, monkeypatch)
    soc = _synthese(2026)
    par_bien = {l['id_bien']: l for l in soc['lignes']}
    assert par_bien['C3-B']['amortissements_a_servir'] is True and par_bien['C3-B']['amortissements'] == 0
    assert 'amortissements_a_servir' not in par_bien['C3-B2'] and par_bien['C3-B2']['amortissements'] == 12345
    assert soc['totaux']['amortissements_a_servir'] is True

def test_p_c12_deux_biens_en_echec_deux_phrases_un_seul_point(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _deux_biens_dont_le_premier_echoue(db_test, monkeypatch, echouent=('C3-B', 'C3-B2'))
    soc = _synthese(2026)
    points = [p for p in soc['alertes_provisoires'] if p['code'] == 'dotation_non_calculee']
    assert len(points) == 1 and points[0]['nombre'] == 2
    p1 = _phrase_dotation('Adresse C3-B')
    p2 = _phrase_dotation('Adresse C3-B2')
    assert points[0]['message'] == p1 + ' ' + p2
    assert (p1 + ' ' + p2) in soc['alertes']

def test_p_c12_la_meme_alerte_du_39c_et_de_la_synthese_n_est_comptee_qu_une_fois(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _entite(db_test, 'LMNP')
    _ligne_amort_2025()
    _faire_lever(monkeypatch, amortissements_mod, par_regime_mod)
    soc = _synthese(2027)
    points = [p for p in soc['alertes_provisoires'] if p['code'] == 'dotation_non_calculee']
    assert len(points) == 1 and points[0]['nombre'] == 1 and points[0]['message'] == TEXTE_DOTATION

def test_p_k_chantier_commence_le_dernier_jour_de_l_exercice_le_point_reste(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2026-12-31', date_fin='')
    assert 'travaux_date_fin_manquante' in _codes(_synthese(2026))
    assert 'travaux_date_fin_manquante' not in _codes(_synthese(2025))

def test_p_k_la_borne_se_lit_au_jour_pres(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2026-06-20', date_fin='')
    with get_db_context() as conn:
        assert travaux_en_charge_a_corriger(conn, SOC, '2025-06-16', '2026-06-15') == []
        assert [a['id_travaux'] for a in travaux_en_charge_a_corriger(conn, SOC, '2025-06-21', '2026-06-20')] == ['C3-T1']
        assert [a['id_travaux'] for a in travaux_en_charge_a_corriger(conn, SOC, '2025-06-26', '2026-06-25')] == ['C3-T1']

def test_p_k_une_date_de_debut_entouree_d_espaces_est_lue_sans_les_espaces(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='  2026-05-01 ', date_fin='')
    assert 'travaux_date_fin_manquante' not in _codes(_synthese(2025))
    assert 'travaux_date_fin_manquante' in _codes(_synthese(2026))

def test_p_k_sans_borne_de_fin_le_point_n_est_jamais_exclu(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2026-03-01', date_fin='')
    with get_db_context() as conn:
        for fin in (None, ''):
            assert [a['id_travaux'] for a in travaux_en_charge_a_corriger(conn, SOC, None, fin)] == ['C3-T1']
