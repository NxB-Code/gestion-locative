"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.fiscal import _commun, get_synthese_fiscale_v2, refs_2072
from db.fiscal._commun import REGIME_BIC_IS, _depenses_reelles_par_case
from tests.ir1_outils import annee_n, depense, semer_societe

def _societe(db, id_soc, regime, ANNEE):
    bien = 'B-' + id_soc
    semer_societe(db, id_soc=id_soc, biens=(bien,), regime=regime, forme='SCI')
    depense(db, 'D-' + id_soc, f'{ANNEE}-03-10', bien, 50001, 7003, id_soc=id_soc)
    depense(db, 'D2-' + id_soc, f'{ANNEE}-04-10', bien, 30001, None, id_soc=id_soc)

@pytest.fixture
def espion_229(monkeypatch):
    appels = []

    def interdit(*args, **kwargs):
        appels.append(args)
        raise AssertionError('lire_229 appelé hors du régime foncier')
    monkeypatch.setattr(_commun, 'lire_229', interdit)

    monkeypatch.setattr(refs_2072, 'lire_229', interdit)
    return appels

@pytest.mark.parametrize('regime, id_soc', [('IS', 'SOC-IR1-IS'), ('LMNP', 'SOC-IR1-LM')], ids=['societe-is', 'lmnp'])
def test_ir1_bic_is_n_appelle_jamais_lire_229(db_test, espion_229, regime, id_soc):
    ANNEE = annee_n()
    _societe(db_test, id_soc, regime, ANNEE)
    synthese = get_synthese_fiscale_v2(ANNEE, id_societe=id_soc)
    assert synthese['societes'] and synthese['societes'][0]['id_societe'] == id_soc
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        resultat = _depenses_reelles_par_case(conn, id_soc, ANNEE, regime=REGIME_BIC_IS)
    finally:
        conn.close()
    assert resultat[1]['229'] == 80002
    assert espion_229 == []

@pytest.mark.parametrize('regime, id_soc', [('IS', 'SOC-IR1-IS2'), ('LMNP', 'SOC-IR1-LM2')], ids=['societe-is', 'lmnp'])
def test_ir1_bic_is_les_exports_du_comptable_gardent_la_229_brute(db_test, regime, id_soc):
    """Documentation retirée de la version publique."""
    from services.export_depenses_comptable import lire_lignes_export, lire_lignes_fiscales
    ANNEE = annee_n()
    _societe(db_test, id_soc, regime, ANNEE)
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        fiscales = lire_lignes_fiscales(conn, id_soc, ANNEE)['depenses']
        export = lire_lignes_export(conn, id_soc)['depenses']
    finally:
        conn.close()
    for lignes in (fiscales, export):
        copro = [d for d in lignes if d.get('case') == '229']
        assert copro, 'le semis doit porter des dépenses rangées en 229'
        assert sorted(d['deductible'] for d in copro) == [30001, 50001]
        assert all('part_fonds_retenue' not in d for d in copro)
