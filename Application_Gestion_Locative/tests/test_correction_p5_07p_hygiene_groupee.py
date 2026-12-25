"""Documentation retirée de la version publique."""

from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

from services.garde_fou_db import checksum_logique

def _make_sandbox_db() -> Path:
    """Documentation retirée de la version publique."""
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    p = Path(tmp.name)
    con = sqlite3.connect(str(p))
    con.execute("CREATE TABLE biens (id_bien TEXT PRIMARY KEY, nom TEXT)")
    con.execute("CREATE TABLE depenses (id_depense INTEGER PRIMARY KEY, montant REAL)")
    con.execute("INSERT INTO biens VALUES ('B1','Bien 1')")
    con.execute("INSERT INTO biens VALUES ('B2','Bien 2')")
    con.commit()
    con.close()
    return p

def test_k1_obs01_export_csv_content_type_unique(app_test, db_test):
    """Documentation retirée de la version publique."""
    con = sqlite3.connect(db_test)
    con.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('SOC_K1', 'SCI Fictive K1', 0)")
    con.commit()
    con.close()
    reponse = app_test.get("/comptabilite-controle/export.csv?id_societe=SOC_K1&annee=2026")
    assert reponse.status_code == 200
    assert reponse.data.startswith(b"\xef\xbb\xbf"), "premisse : la reponse est le fichier CSV"
    assert reponse.headers.getlist("Content-Type") == ["text/csv; charset=utf-8"]

def test_k2_radar_real_present_et_executable():
    """Documentation retirée de la version publique."""
    from tests.test_garde_fou_real_residuelles import (  # noqa: E402
        COLONNES_MONETAIRES_SOUS_RADAR,
    )

    assert len(COLONNES_MONETAIRES_SOUS_RADAR) >= 47, (
        f"Liste sous radar trop courte : {len(COLONNES_MONETAIRES_SOUS_RADAR)} "
        "(attendu >= 47, l'audit recense 47 colonnes monetaires)."
    )

    s = set(COLONNES_MONETAIRES_SOUS_RADAR)
    assert len(s) == len(COLONNES_MONETAIRES_SOUS_RADAR), (
        "Doublon detecte dans la liste des colonnes sous radar."
    )

def test_k5_checksum_logique_stable_apres_pragma():
    """Documentation retirée de la version publique."""
    p = _make_sandbox_db()
    try:
        v1 = checksum_logique(p)

        con = sqlite3.connect(str(p))
        con.execute("PRAGMA optimize")
        con.close()
        v2 = checksum_logique(p)

        con = sqlite3.connect(str(p))
        con.execute("ANALYZE")
        con.close()
        v3 = checksum_logique(p)

        assert v1 == v2 == v3, (
            f"Checksum logique instable face aux PRAGMA d'optim :\n"
            f"  v1 (initial)       : {v1}\n"
            f"  v2 (post-optimize) : {v2}\n"
            f"  v3 (post-ANALYZE)  : {v3}\n"
        )
    finally:
        p.unlink(missing_ok=True)

def test_k6_checksum_logique_change_apres_insert():
    """Documentation retirée de la version publique."""
    p = _make_sandbox_db()
    try:
        v_avant = checksum_logique(p)

        con = sqlite3.connect(str(p))
        con.execute("INSERT INTO biens VALUES ('B3','Bien 3')")
        con.commit()
        con.close()

        v_apres = checksum_logique(p)
        assert v_apres != v_avant, (
            f"Checksum logique inchange apres INSERT (sensibilite cassee) :\n"
            f"  Avant : {v_avant}\n"
            f"  Apres : {v_apres}\n"
        )
    finally:
        p.unlink(missing_ok=True)

