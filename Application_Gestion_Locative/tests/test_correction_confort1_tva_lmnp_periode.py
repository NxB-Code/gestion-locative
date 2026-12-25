# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pytest

import database
from db import core as db_core
from db.tva_nature_loyer import ecrire_nature_loyer_tva

@pytest.fixture
def societe_tva(db_test):
    """Documentation retirée de la version publique."""

    db_core.execute(
        "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, assujetti_tva) "
        "VALUES ('SOC-TVA', 'SCI TVA', 'LMNP', 1)")
    db_core.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, "
        "loyer_hc_base, type_activite_lmnp, taux_tva) "
        "VALUES ('BIEN-TVA', 'SOC-TVA', '3 rue Hotel, 99100 Villefictive', 30, "
        "100000, 'para_hotellerie', 10)")
    db_core.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
        "statut_locataire) VALUES ('LOC-TVA', 'Client Tourisme', 'BIEN-TVA', 'Actif')")

    for i, mois in enumerate(('2026-01', '2026-02', '2026-04'), start=1):
        db_core.execute(
            "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, "
            "loyer_hc_appele, total_appele, total_encaisse_reel, statut_paiement, archive) "
            "VALUES (?, ?, 'LOC-TVA', 100000, 100000, 100000, 'Soldé', 0)",
            (f"FLX-TVA-{i:02d}", mois))
    ecrire_nature_loyer_tva('BIEN-TVA', 'SOC-TVA', 'ht')
    return 'SOC-TVA'

def test_annee_compat_inchangee(societe_tva):
    res = database.get_tva_collectee_lmnp(2026, 'SOC-TVA')
    assert res['has_assujetti'] is True
    assert res['nb_biens_assujettis'] == 1

    assert res['tva_collectee'] == 27273
    assert res['granularite'] == 'annee'
    assert res['periodes'] == []

def test_ventilation_mensuelle_omet_periodes_vides(societe_tva):
    """Documentation retirée de la version publique."""
    res = database.get_tva_collectee_lmnp(2026, 'SOC-TVA', granularite='mois')
    periodes = {p['periode']: p for p in res['periodes']}
    assert set(periodes) == {f'2026-{m:02d}' for m in range(1, 13)}
    assert periodes['2026-01']['loyers_ht'] == 90909
    assert periodes['2026-01']['tva'] == 9091
    assert (periodes['2026-03']['loyers_ht'], periodes['2026-03']['tva']) == (0, 0)

    assert sum(p['loyers_ht'] for p in res['periodes']) == 272727
    assert sum(p['tva'] for p in res['periodes']) == res['tva_collectee']

def test_ventilation_trimestrielle(societe_tva):
    res = database.get_tva_collectee_lmnp(2026, 'SOC-TVA', granularite='trimestre')
    periodes = {p['periode']: p for p in res['periodes']}

    assert set(periodes) == {'2026-T1', '2026-T2', '2026-T3', '2026-T4'}
    assert periodes['2026-T1']['loyers_ht'] == 181818
    assert periodes['2026-T1']['tva'] == 18182
    assert periodes['2026-T2']['loyers_ht'] == 90909
    assert periodes['2026-T2']['tva'] == 9091
    for t in ('2026-T3', '2026-T4'):
        assert (periodes[t]['loyers_ht'], periodes[t]['tva']) == (0, 0)

def test_societe_sans_assujetti(db_test):
    db_core.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES ('SOC-VIDE', 'SCI Vide')")
    res = database.get_tva_collectee_lmnp(2026, 'SOC-VIDE', granularite='mois')
    assert res['has_assujetti'] is False
    assert res['periodes'] == []

def test_route_accepte_granularite_sans_casser(app_test, societe_tva):
    """Documentation retirée de la version publique."""
    for periode in ('annee', 'trimestre', 'mois', 'valeur_invalide'):
        resp = app_test.get(f'/fiscal?societe=SOC-TVA&annee=2026&tva_periode={periode}')
        assert resp.status_code == 200

def test_route_granularite_invalide_retombe_sur_annee(app_test, societe_tva):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/fiscal?societe=SOC-TVA&annee=2026&tva_periode=zzz')
    assert resp.status_code == 200
