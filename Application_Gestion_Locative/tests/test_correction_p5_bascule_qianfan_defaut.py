"""Documentation retirée de la version publique."""
from __future__ import annotations

import os
import sqlite3
import sys

import pytest

_RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _RACINE not in sys.path:
    sys.path.insert(0, _RACINE)

def test_t1_base_neuve_seed_qwen_instruct(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        row = conn.execute(
            "SELECT valeur FROM parametres WHERE cle = ?",
            ('gemma_modele_selectionne',),
        ).fetchone()
    finally:
        conn.close()
    assert row is not None, (
        "Parametre 'gemma_modele_selectionne' absent. "
        "Verifier _seed_parametres_gemma() dans db/schema.py."
    )
    assert row[0] == 'qwen3-vl:4b-instruct', (
        f"Attendu 'qwen3-vl:4b-instruct' (seed par defaut post-correction),"
        f" recu {row[0]!r}."
    )

def test_t2_base_existante_auto_bascule_qwen_instruct(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core

    donnees_dir = tmp_path / "données"
    donnees_dir.mkdir()
    db_path = str(donnees_dir / "gestion.db")
    monkeypatch.setattr(db_core, 'DB_PATH', db_path)
    monkeypatch.setattr(database, 'DB_PATH', db_path)

    database.init_db()
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "UPDATE parametres SET valeur = 'auto' "
            "WHERE cle = 'gemma_modele_selectionne'"
        )
        conn.execute(
            "DELETE FROM schema_migrations "
            "WHERE id = 'f1_bascule_defaut_qwen_instruct'"
        )
        conn.commit()
    finally:
        conn.close()

    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT valeur FROM parametres WHERE cle = 'gemma_modele_selectionne'"
        ).fetchone()
    finally:
        conn.close()
    assert row[0] == 'auto', (
        "Setup du test : la valeur devait etre forcee a 'auto' avant le "
        f"second init_db(), recu {row[0]!r}."
    )

    database.init_db()

    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT valeur FROM parametres WHERE cle = 'gemma_modele_selectionne'"
        ).fetchone()
    finally:
        conn.close()
    assert row[0] == 'qwen3-vl:4b-instruct', (
        f"Apres init_db() post-correction sur base pre-migration avec "
        f"'auto', valeur attendue 'qwen3-vl:4b-instruct', recu {row[0]!r}. "
        "La migration versionnee f1_bascule_defaut_qwen_instruct ne "
        "fonctionne pas."
    )

def test_t3_choix_manuel_bailleur_preserve(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core

    donnees_dir = tmp_path / "données"
    donnees_dir.mkdir()
    db_path = str(donnees_dir / "gestion.db")
    monkeypatch.setattr(db_core, 'DB_PATH', db_path)
    monkeypatch.setattr(database, 'DB_PATH', db_path)

    database.init_db()
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "UPDATE parametres SET valeur = 'gemma4:e4b' "
            "WHERE cle = 'gemma_modele_selectionne'"
        )
        conn.commit()
    finally:
        conn.close()

    database.init_db()

    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT valeur FROM parametres WHERE cle = 'gemma_modele_selectionne'"
        ).fetchone()
    finally:
        conn.close()
    assert row[0] == 'gemma4:e4b', (
        f"Choix manuel bailleur 'gemma4:e4b' DEVAIT etre preserve apres "
        f"init_db(), recu {row[0]!r}. L'UPDATE conditionnel doit cibler "
        "uniquement les bases avec valeur = 'auto' ou l'ancien defaut "
        "'maternion/qianfan-ocr:4b'."
    )

def test_t4_base_existante_qianfan_bascule_qwen_instruct(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core

    donnees_dir = tmp_path / "données"
    donnees_dir.mkdir()
    db_path = str(donnees_dir / "gestion.db")
    monkeypatch.setattr(db_core, 'DB_PATH', db_path)
    monkeypatch.setattr(database, 'DB_PATH', db_path)

    database.init_db()
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "UPDATE parametres SET valeur = 'maternion/qianfan-ocr:4b' "
            "WHERE cle = 'gemma_modele_selectionne'"
        )
        conn.execute(
            "DELETE FROM schema_migrations "
            "WHERE id = 'f1_bascule_defaut_qwen_instruct'"
        )
        conn.commit()
    finally:
        conn.close()

    database.init_db()

    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT valeur FROM parametres WHERE cle = 'gemma_modele_selectionne'"
        ).fetchone()
    finally:
        conn.close()
    assert row[0] == 'qwen3-vl:4b-instruct', (
        f"Apres init_db() post-correction sur base pre-migration avec "
        f"l'ancien defaut 'maternion/qianfan-ocr:4b', valeur attendue "
        f"'qwen3-vl:4b-instruct', recu {row[0]!r}. La migration versionnee "
        "doit couvrir l'ancien defaut."
    )

def test_t6_reselection_manuelle_qianfan_preservee_apres_init_db(
    tmp_path, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core

    donnees_dir = tmp_path / "données"
    donnees_dir.mkdir()
    db_path = str(donnees_dir / "gestion.db")
    monkeypatch.setattr(db_core, 'DB_PATH', db_path)
    monkeypatch.setattr(database, 'DB_PATH', db_path)

    database.init_db()

    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "UPDATE parametres SET valeur = 'maternion/qianfan-ocr:4b' "
            "WHERE cle = 'gemma_modele_selectionne'"
        )
        conn.commit()
    finally:
        conn.close()

    database.init_db()
    database.init_db()

    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT valeur FROM parametres WHERE cle = 'gemma_modele_selectionne'"
        ).fetchone()
    finally:
        conn.close()
    assert row[0] == 'maternion/qianfan-ocr:4b', (
        f"Re-selection manuelle de Qianfan-OCR apres migration DEVAIT etre "
        f"preservee par init_db(), recu {row[0]!r} — la bascule ne doit "
        "plus etre rejouee (migration one-shot tracee)."
    )

def test_t7_reselection_manuelle_auto_preservee_apres_init_db(
    tmp_path, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core

    donnees_dir = tmp_path / "données"
    donnees_dir.mkdir()
    db_path = str(donnees_dir / "gestion.db")
    monkeypatch.setattr(db_core, 'DB_PATH', db_path)
    monkeypatch.setattr(database, 'DB_PATH', db_path)

    database.init_db()

    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "UPDATE parametres SET valeur = 'auto' "
            "WHERE cle = 'gemma_modele_selectionne'"
        )
        conn.commit()
    finally:
        conn.close()

    database.init_db()
    database.init_db()

    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT valeur FROM parametres WHERE cle = 'gemma_modele_selectionne'"
        ).fetchone()
    finally:
        conn.close()
    assert row[0] == 'auto', (
        f"Re-selection manuelle de 'auto' apres migration DEVAIT etre "
        f"preservee par init_db(), recu {row[0]!r}."
    )

def test_t5_migration_idempotente(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core

    donnees_dir = tmp_path / "données"
    donnees_dir.mkdir()
    db_path = str(donnees_dir / "gestion.db")
    monkeypatch.setattr(db_core, 'DB_PATH', db_path)
    monkeypatch.setattr(database, 'DB_PATH', db_path)

    database.init_db()
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT valeur FROM parametres WHERE cle = 'gemma_modele_selectionne'"
        ).fetchone()
    finally:
        conn.close()
    assert row[0] == 'qwen3-vl:4b-instruct'

    database.init_db()
    database.init_db()

    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT valeur FROM parametres WHERE cle = 'gemma_modele_selectionne'"
        ).fetchone()
    finally:
        conn.close()
    assert row[0] == 'qwen3-vl:4b-instruct', (
        f"La valeur ne doit plus bouger apres plusieurs init_db() "
        f"successifs, recu {row[0]!r}."
    )
