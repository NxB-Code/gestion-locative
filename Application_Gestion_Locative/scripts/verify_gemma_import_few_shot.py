"""Documentation retirée de la version publique."""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

_RACINE = Path(__file__).resolve().parent.parent
if str(_RACINE) not in sys.path:
    sys.path.insert(0, str(_RACINE))

def _db_path() -> str:
    """Documentation retirée de la version publique."""
    from db.core import DB_PATH
    return DB_PATH

def _ok(msg: str) -> None:
    print(f"[OK]     {msg}")

def _ko(msg: str) -> None:
    print(f"[ECHEC]  {msg}", file=sys.stderr)

def _warn(msg: str) -> None:
    print(f"[WARN]   {msg}")

def verifier_schema(conn: sqlite3.Connection) -> int:
    """Documentation retirée de la version publique."""
    cols = {r[1] for r in conn.execute(
        "PRAGMA table_info(gemma_corrections_historique)"
    ).fetchall()}
    attendues = {
        'contexte', 'champ_corrige', 'valeur_brute_ia',
        'valeur_corrigee_utilisateur', 'signature_document', 'id_document',
    }
    manquantes = attendues - cols
    if manquantes:
        _ko(f"Colonnes manquantes : {sorted(manquantes)}")
        return 1
    _ok(f"6 colonnes additives presentes : {sorted(attendues)}")
    return 0

def verifier_index(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT name FROM sqlite_master "
        "WHERE type='index' AND name='idx_gemma_corr_ctx_champ'"
    ).fetchone()
    if not row:
        _ko("Index idx_gemma_corr_ctx_champ absent")
        return 1
    _ok("Index idx_gemma_corr_ctx_champ present")
    return 0

def verifier_retro_remplissage(conn: sqlite3.Connection) -> int:
    """Documentation retirée de la version publique."""
    row = conn.execute(
        "SELECT COUNT(*) FROM gemma_corrections_historique "
        "WHERE contexte IS NULL OR TRIM(contexte) = ''"
    ).fetchone()
    n = row[0] if row else 0
    if n > 0:
        _ko(
            f"{n} ligne(s) sans contexte detecte(s) — le retro-remplissage "
            "n'a pas ete applique correctement."
        )
        return 1
    _ok("Aucune ligne sans contexte (retro-remplissage OK)")
    return 0

def verifier_parametres(conn: sqlite3.Connection) -> int:
    echecs = 0
    for cle, defaut_attendu in (
        ('gemma_import_few_shot_actif', '1'),
        ('gemma_import_few_shot_n_max', '3'),
    ):
        row = conn.execute(
            "SELECT valeur FROM parametres WHERE cle = ?", (cle,)
        ).fetchone()
        if not row:
            _ko(f"Parametre absent : {cle}")
            echecs += 1
            continue
        valeur = row[0]
        _ok(f"Parametre {cle} = {valeur!r} (defaut attendu : {defaut_attendu!r})")
    return 0 if echecs == 0 else 1

def verifier_glossaire() -> int:
    try:
        from db.glossaire_import import (
            GLOSSAIRE_IMPORT_FR,
            chercher_type_canonique,
            construire_bloc_glossaire_prompt,
        )
    except Exception as exc:  # noqa: BLE001
        _ko(f"Import de db.glossaire_import echoue : {exc}")
        return 1
    if len(GLOSSAIRE_IMPORT_FR) < 40:
        _ko(
            f"Glossaire insuffisant : {len(GLOSSAIRE_IMPORT_FR)} entrees "
            f"(attendu >= 40)."
        )
        return 1
    _ok(f"Glossaire import : {len(GLOSSAIRE_IMPORT_FR)} entrees")

    canonique = chercher_type_canonique("Attestation Proprietaire Immobilier")
    if canonique != 'Assurance PNO (Proprietaire Non Occupant)':
        _ko(f"Cas PNO mal mappe : {canonique!r}")
        return 1
    _ok("Cas PNO mappe correctement (attestation proprietaire immobilier)")
    bloc = construire_bloc_glossaire_prompt()
    if not bloc or 'Assurance PNO' not in bloc:
        _ko("Bloc glossaire prompt vide ou incomplet")
        return 1
    _ok("Bloc glossaire prompt construit")
    return 0

def verifier_prompt_enrichi() -> int:
    try:
        from services.ia.gemma_import_client import (
            construire_prompt_import_enrichi,
        )
    except Exception as exc:  # noqa: BLE001
        _ko(f"Import construire_prompt_import_enrichi echoue : {exc}")
        return 1
    prompt = construire_prompt_import_enrichi(
        societes=[{'id_societe': 'SOC-X', 'nom_societe': 'Test SCI'}],
        biens=[{'id_bien': 'BIEN-X', 'adresse_complete': '1 rue Test'}],
        exemples_few_shot=[],
    )
    if not prompt or len(prompt) < 500:
        _ko(f"Prompt enrichi trop court : {len(prompt)} caracteres")
        return 1

    for attendu in (
        'Instructions A-E',
        'Categories canoniques',
        'Contexte bailleur',
        'Test SCI',
        '1 rue Test',
    ):
        if attendu not in prompt:
            _ko(f"Prompt enrichi ne contient pas : {attendu!r}")
            return 1
    _ok(
        f"Prompt enrichi construit : {len(prompt)} caracteres, "
        "contient instructions A-E + contexte bailleur injecte"
    )
    return 0

def main() -> int:
    chemin = _db_path()
    if not os.path.exists(chemin):
        _ko(f"Base introuvable : {chemin}")
        return 1
    _ok(f"Base : {chemin}")

    conn = sqlite3.connect(chemin)
    conn.row_factory = sqlite3.Row
    total_echecs = 0
    try:
        total_echecs += verifier_schema(conn)
        total_echecs += verifier_index(conn)
        total_echecs += verifier_retro_remplissage(conn)
        total_echecs += verifier_parametres(conn)
    finally:
        conn.close()

    total_echecs += verifier_glossaire()
    total_echecs += verifier_prompt_enrichi()

    print("")
    if total_echecs == 0:
        _ok("TOUTES LES VERIFICATIONS OK")
        return 0
    _ko(f"{total_echecs} verification(s) en echec")
    return 1

if __name__ == '__main__':
    sys.exit(main())
