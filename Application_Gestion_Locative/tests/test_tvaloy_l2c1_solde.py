# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pytest

from db.fiscal.tva_echeance import TEXTE_BLOQUE_FORFAIT_TTC
from tests.test_tvaloy_l2a1_periode import LOC
from tests.test_tvaloy_l2c1_relances import (DEBUT_ILLISIBLE, MONTANTS_DE_TVA, _annuler_les_mois_sans_loyer,  # noqa: F401
                                             _corps, _semer_impayes, sans_propagation)

BILAN = f"/locataires/{LOC}/sortie/bilan"
PDF = f"{BILAN}/pdf"
SORTIE = f"/locataires/{LOC}/sortie"

def test_solde_flux_illisible_ecran_bandeau_sans_montant_jamais_500(app_test, db_test, sans_propagation):
    _semer_impayes(db_test, illisible_premier_mois=True)
    r = app_test.get(BILAN)
    assert r.status_code == 200
    corps = _corps(r)
    assert 'data-testid="solde-tva-bloque"' in corps
    assert DEBUT_ILLISIBLE in corps
    assert not any(m in corps for m in MONTANTS_DE_TVA)

def test_solde_flux_illisible_pdf_409_avant_tout_moteur(app_test, db_test, sans_propagation):
    _semer_impayes(db_test, illisible_premier_mois=True)
    _annuler_les_mois_sans_loyer(db_test)
    r = app_test.get(PDF)
    assert r.status_code == 409
    corps = _corps(r)
    assert DEBUT_ILLISIBLE in corps
    assert not any(m in corps for m in MONTANTS_DE_TVA)

def test_solde_flux_illisible_ecran_de_sortie_porte_le_bandeau(app_test, db_test, sans_propagation):
    _semer_impayes(db_test, illisible_premier_mois=True)
    r = app_test.get(SORTIE)
    assert r.status_code == 200
    assert 'data-testid="sortie-tva-bloquee"' in _corps(r)

def test_solde_texte_b_bloque_ecran_et_pdf(app_test, db_test):
    _semer_impayes(db_test, {"2026-01": (1000, 0), "2026-02": (1000, 0)}, nature='ttc', forfait=True, loyer_appele=67361)
    _annuler_les_mois_sans_loyer(db_test)
    corps = _corps(app_test.get(BILAN))
    assert 'data-testid="solde-tva-bloque"' in corps and TEXTE_BLOQUE_FORFAIT_TTC in corps
    assert app_test.get(PDF).status_code == 409

def test_solde_flux_lisibles_solde_emis(app_test, db_test, sans_propagation):
    _semer_impayes(db_test)
    _annuler_les_mois_sans_loyer(db_test)
    r = app_test.get(BILAN)
    assert r.status_code == 200
    corps = _corps(r)
    assert 'data-testid="solde-tva-bloque"' not in corps and DEBUT_ILLISIBLE not in corps
    assert app_test.get(PDF).status_code != 409
    assert 'data-testid="sortie-tva-bloquee"' not in _corps(app_test.get(SORTIE))

def test_solde_habitation_jamais_bloque_temoin(app_test, db_test, sans_propagation):
    _semer_impayes(db_test, {"2026-01": None, "2026-02": None}, nature=None, regime='Vide', habitation=True)
    r = app_test.get(BILAN)
    assert r.status_code == 200
    assert 'data-testid="solde-tva-bloque"' not in _corps(r)
    assert app_test.get(PDF).status_code != 409
