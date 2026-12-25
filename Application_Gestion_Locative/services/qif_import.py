"""Documentation retirée de la version publique."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
import unicodedata

from db import core as db_core
from db.plancher import date_plancher

_SPACES_PATTERN = re.compile(r"\s+")
_INITIAL_BALANCE_LABELS = {"moneyspire initial account balance", "mmoneyspire initial account balance"}

def _normalize_text(value: str | None) -> str:
    text = unicodedata.normalize("NFKC", value or "")
    text = _SPACES_PATTERN.sub(" ", text.strip())
    return text.casefold()

def _date_au_format(value: str, formats: tuple[str, ...]) -> str:
    for fmt in formats:
        try:
            return datetime.strptime(value, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return ""

def _parse_qif_date(raw_value: str) -> str:
    """Documentation retirée de la version publique."""
    value = (raw_value or "").strip()
    return _date_au_format(value, ("%d/%m/%Y", "%d/%m/%y")) if value else ""

def _date_mois_jour(raw_value: str) -> bool:
    """Documentation retirée de la version publique."""
    value = (raw_value or "").strip()
    return bool(value) and not _parse_qif_date(value) and bool(_date_au_format(value, ("%m/%d/%Y", "%m/%d/%y")))

def _parse_amount_centimes(raw_value: str) -> int | None:
    """Documentation retirée de la version publique."""
    from helpers import centimes_saisis_ou_none  # noqa: PLC0415 (helpers importe l'application web)

    value = (raw_value or "").strip()
    if value.startswith("+"):
        value = value[1:].strip()
        if value.startswith("-"):
            return None
    return centimes_saisis_ou_none(value)

def _coerce_centimes(value: object) -> int:
    if value is None:
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        value = str(value)
    try:
        return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError, TypeError):
        return 0

def _dedupe_key(tx: dict) -> tuple[str, str, int, str, str, str]:
    return (
        tx.get("qif_account", ""),
        tx.get("date_operation", ""),
        int(tx.get("montant_centimes", 0)),
        tx.get("libelle_normalise", ""),
        tx.get("tiers_normalise", ""),
        tx.get("categorie_normalisee", ""),
    )

def _est_solde_initial(tx_data: dict[str, str]) -> bool:
    return _normalize_text(tx_data.get("M")) in _INITIAL_BALANCE_LABELS

def _build_transaction_record(
    qif_account: str, tx_data: dict[str, str], mapping: dict[str, str]
) -> dict | None:
    date_operation = _parse_qif_date(tx_data.get("D", ""))
    montant_centimes = _parse_amount_centimes(tx_data.get("T", ""))
    if not qif_account or not date_operation or montant_centimes is None or _est_solde_initial(tx_data):
        return None
    libelle = tx_data.get("M", "").strip()
    tiers = tx_data.get("P", "").strip()
    categorie = tx_data.get("L", "").strip()
    id_societe = mapping.get(qif_account, "")
    return {
        "qif_account": qif_account,
        "id_societe": id_societe,
        "date_operation": date_operation,
        "montant_centimes": montant_centimes,
        "sens": "credit" if montant_centimes >= 0 else "debit",
        "libelle": libelle,
        "tiers": tiers,
        "categorie": categorie,
        "libelle_normalise": _normalize_text(libelle),
        "tiers_normalise": _normalize_text(tiers),
        "categorie_normalisee": _normalize_text(categorie),
    }

def _motif_rejet(tx_data: dict[str, str]) -> dict | None:
    """Documentation retirée de la version publique."""
    date_brut = (tx_data.get("D") or "").strip()
    montant_brut = (tx_data.get("T") or "").strip()
    libelle = (tx_data.get("M") or tx_data.get("P") or "").strip()
    if _est_solde_initial(tx_data):
        if not montant_brut or _parse_amount_centimes(montant_brut) == 0:
            return None
        return {"champ": "solde", "valeur": montant_brut, "libelle": libelle, "mois_jour": False}
    if not _parse_qif_date(date_brut):
        return {"champ": "date", "valeur": date_brut, "libelle": libelle, "mois_jour": _date_mois_jour(date_brut)}
    if _parse_amount_centimes(montant_brut) is None:
        return {"champ": "montant", "valeur": montant_brut, "libelle": libelle, "mois_jour": False}
    return None

def _phrase_rejet(rejet: dict) -> str:
    """Documentation retirée de la version publique."""
    from helpers import avec_raison  # noqa: PLC0415

    valeur = rejet["valeur"]
    if rejet["champ"] == "fin":
        sujet = ("La dernière opération du fichier" if rejet["derniere"] else f"L'opération n° {rejet['numero']}")
        return f"{sujet} n'est pas terminée : le fichier est peut-être coupé. Exportez-le de nouveau."
    if rejet["champ"] == "solde":
        return (f"Opération n° {rejet['numero']} écartée : c'est le solde de départ du compte (« {valeur} »), pas un "
                "mouvement.")
    de_quoi = "la date" if rejet["champ"] == "date" else "le montant"
    if not valeur:
        constat = "est absente" if rejet["champ"] == "date" else "est absent"
    elif rejet["champ"] == "date" and re.fullmatch(r"\d{1,2}/\d{1,2}/\d{2}(\d{2})?", valeur):
        constat = f"« {valeur} » n'existe pas"
    else:
        constat = f"« {valeur} » est illisible"
    libelle = f" (libellé « {rejet['libelle']} »)" if rejet["libelle"] else ""
    phrase = f"Opération n° {rejet['numero']} écartée : {de_quoi} {constat}{libelle}."
    return avec_raison(phrase, valeur) if rejet["champ"] == "montant" else phrase

def nom_compte_depuis_fichier(nom_fichier: str | Path | None) -> str:
    """Documentation retirée de la version publique."""
    brut = str(nom_fichier or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if brut.lower().endswith(".qif"):
        brut = brut[:-4]
    return brut.strip()

def parse_qif_file(
    qif_path: str | Path,
    mapping: dict[str, str] | None = None,
    nom_compte_defaut: str | None = None,
) -> dict:
    """Documentation retirée de la version publique."""
    mapping = mapping or {}
    path = Path(qif_path)

    octets = path.read_bytes()
    try:
        texte = octets.decode("utf-8-sig")
    except UnicodeDecodeError:
        texte = octets.decode("cp1252", errors="replace")
    lines = texte.splitlines()
    if nom_compte_defaut is None:
        nom_compte_defaut = nom_compte_depuis_fichier(path.name)
    nom_compte_defaut = (nom_compte_defaut or "").strip()

    qif_account = ""
    compte_implicite = False
    compte_nom_fichier = ""
    mode = ""
    current_tx: dict[str, str] = {}
    transactions: list[dict] = []
    accounts_seen: list[str] = []
    types_vus: list[str] = []
    lignes_rejetees: list[dict] = []
    numero_operation = 0

    def _cloturer(terminee: bool, derniere: bool = False) -> None:
        """Documentation retirée de la version publique."""
        nonlocal current_tx, numero_operation
        if mode == "bank_tx" and current_tx:
            numero_operation += 1
            tx_record = _build_transaction_record(qif_account, current_tx, mapping) if terminee else None
            if not terminee:
                lignes_rejetees.append({"numero": numero_operation, "champ": "fin", "valeur": "", "libelle": "",
                                        "mois_jour": False, "derniere": derniere})
            elif tx_record:
                transactions.append(tx_record)
            else:
                rejet = _motif_rejet(current_tx)
                if rejet:
                    lignes_rejetees.append({"numero": numero_operation, **rejet})
        current_tx = {}

    for raw_line in lines:
        line = raw_line.rstrip("\r\n")
        if line == "!Account":
            _cloturer(terminee=False)
            mode = "account"
            current_tx = {}
            compte_implicite = False
            continue
        if line.startswith("!Type:"):
            _cloturer(terminee=False)
            type_qif = line.strip().lower()
            types_vus.append(type_qif)

            if (not qif_account and not accounts_seen and nom_compte_defaut
                    and type_qif in ("!type:bank", "!type:ccard")):
                qif_account = nom_compte_defaut
                accounts_seen.append(qif_account)
                compte_implicite = True
                compte_nom_fichier = qif_account
            lisible = type_qif == "!type:bank" or (
                compte_implicite and type_qif == "!type:ccard"
            )
            mode = "bank_tx" if lisible and qif_account else "other_tx"
            current_tx = {}
            continue
        if mode == "account":
            if line == "^":
                mode = ""
                continue
            if line.startswith("N"):
                qif_account = line[1:].strip()
                if qif_account and qif_account not in accounts_seen:
                    accounts_seen.append(qif_account)
            continue
        if mode != "bank_tx":
            continue
        if line == "^":
            _cloturer(terminee=True)
            continue
        if not line.strip(" \t\x1a") or line.startswith("!"):
            continue
        current_tx[line[0]] = line[1:]
    _cloturer(terminee=False, derniere=True)

    return {
        "qif_path": str(path),
        "accounts": accounts_seen,
        "transactions": transactions,
        "total_transactions": len(transactions),
        "lignes_rejetees": lignes_rejetees,

        "compte_depuis_nom_fichier": compte_nom_fichier,

        "types_qif": types_vus,
    }

def dedupe_qif_transactions(transactions: list[dict]) -> dict:
    """Documentation retirée de la version publique."""
    distinctes = {_dedupe_key(tx) for tx in transactions}
    return {
        "transactions_uniques": list(transactions),
        "total_uniques": len(transactions),
        "doublons_exacts": len(transactions) - len(distinctes),
    }

def _is_active_transaction(tx: dict, active_from_date: str) -> bool:
    if tx.get("date_operation", "") < active_from_date:
        return False
    return bool(tx.get("id_societe"))

def _comptes_non_mappes_stats(transactions_uniques: list[dict], active_from_date: str) -> dict[str, int]:
    """Documentation retirée de la version publique."""
    stats: dict[str, int] = {}
    for tx in transactions_uniques:
        if tx.get("date_operation", "") < active_from_date:
            continue
        if tx.get("id_societe"):
            continue
        compte = tx.get("qif_account", "")
        stats[compte] = stats.get(compte, 0) + 1
    return stats

def _sqlite_readonly_uri(db_path: str | Path) -> str:
    return f"file:{Path(db_path).resolve().as_posix()}?mode=ro"

def _connect_readonly(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(_sqlite_readonly_uri(db_path), uri=True)
    conn.row_factory = sqlite3.Row
    return conn

def _active_from_date_effective(active_from_date: str | None, db_path: str | Path) -> str:
    """Documentation retirée de la version publique."""
    if active_from_date is not None:
        return active_from_date
    conn = _connect_readonly(db_path)
    try:
        return date_plancher(conn)
    finally:
        conn.close()

def _load_qif_account_mapping(db_path: str | Path) -> dict[str, str]:
    """Documentation retirée de la version publique."""
    conn = _connect_readonly(db_path)
    try:
        rows = conn.execute(
            "SELECT compte_qif, id_societe FROM qif_mapping_comptes"
        ).fetchall()
    finally:
        conn.close()
    return {row["compte_qif"]: row["id_societe"] for row in rows}

def _load_socle_rows(conn: sqlite3.Connection) -> tuple[dict[str, list[str]], dict[str, list[dict]]]:
    comptes_par_societe: dict[str, list[str]] = {}
    exercices_par_societe: dict[str, list[dict]] = {}
    comptes_rows = conn.execute(
        """
        SELECT id_societe, id_compte
        FROM comptes_bancaires
        WHERE COALESCE(archive, 0) = 0 AND COALESCE(actif, 1) = 1
        """
    ).fetchall()
    for row in comptes_rows:
        comptes_par_societe.setdefault(row["id_societe"], []).append(row["id_compte"])

    exercices_rows = conn.execute(
        """
        SELECT id_societe, id_exercice, date_debut, date_fin
        FROM exercices_comptables
        WHERE COALESCE(archive, 0) = 0
        """
    ).fetchall()
    for row in exercices_rows:
        exercices_par_societe.setdefault(row["id_societe"], []).append(
            {
                "id_exercice": row["id_exercice"],
                "date_debut": row["date_debut"] or "",
                "date_fin": row["date_fin"] or "",
            }
        )
    return comptes_par_societe, exercices_par_societe

def _candidate_hash(tx: dict, rang: int = 1) -> str:
    """Documentation retirée de la version publique."""
    base = "|".join(
        [
            tx.get("id_societe", ""),
            tx.get("qif_account", ""),
            tx.get("date_operation", ""),
            str(int(tx.get("montant_centimes", 0))),
            tx.get("libelle_normalise", ""),
            tx.get("tiers_normalise", ""),
            tx.get("categorie_normalisee", ""),
        ]
    )
    if rang > 1:
        base = f"RANG|{rang}|{base}"
    return sha256(base.encode("utf-8")).hexdigest()

def prepare_qif_candidates(
    transactions_uniques: list[dict],
    db_path: str | Path | None = None,
    active_from_date: str | None = None,
) -> dict:
    """Documentation retirée de la version publique."""
    db_path = str(db_path or db_core.DB_PATH)
    active_from_date = _active_from_date_effective(active_from_date, db_path)
    conn = _connect_readonly(db_path)
    try:
        comptes_par_societe, exercices_par_societe = _load_socle_rows(conn)
    finally:
        conn.close()

    candidates: list[dict] = []
    rangs: Counter = Counter()
    for tx in transactions_uniques:
        if not _is_active_transaction(tx, active_from_date):
            continue
        id_societe = tx["id_societe"]
        comptes = sorted(set(comptes_par_societe.get(id_societe, [])))
        exercices_couvrants = [
            ex
            for ex in exercices_par_societe.get(id_societe, [])
            if ex["date_debut"] <= tx["date_operation"] <= ex["date_fin"]
        ]
        id_compte = comptes[0] if len(comptes) == 1 else ""
        id_exercice = exercices_couvrants[0]["id_exercice"] if len(exercices_couvrants) == 1 else ""
        motifs = []
        if not id_compte:
            motifs.append("compte_2026_non_unique_ou_absent")
        if not id_exercice:
            motifs.append("exercice_couvrant_date_non_unique_ou_absent")
        candidat = {
            "id_societe": id_societe,
            "qif_account": tx["qif_account"],
            "date_operation": tx["date_operation"],
            "montant_centimes": int(tx["montant_centimes"]),
            "sens": tx["sens"],
            "libelle": tx["libelle"],
            "tiers": tx["tiers"],
            "categorie": tx["categorie"],
            "id_compte": id_compte,
            "id_exercice": id_exercice,
            "a_verifier": bool(motifs),
            "motifs": motifs,
        }
        premiere = _candidate_hash({**tx, **candidat})
        rangs[premiere] += 1
        candidat["hash_idempotent"] = _candidate_hash({**tx, **candidat}, rangs[premiere])
        candidates.append(candidat)

    return {
        "db_path": db_path,
        "active_from_date": active_from_date,
        "candidats": candidates,
        "total_candidats": len(candidates),
        "a_verifier": sum(1 for c in candidates if c["a_verifier"]),
    }

def build_qif_vs_releve_diagnostic(
    transactions_uniques: list[dict],
    db_path: str | Path | None = None,
    active_from_date: str | None = None,
    mapping: dict[str, str] | None = None,
) -> dict:
    """Documentation retirée de la version publique."""
    db_path = str(db_path or db_core.DB_PATH)
    active_from_date = _active_from_date_effective(active_from_date, db_path)
    if mapping is None:
        mapping = _load_qif_account_mapping(db_path)
    mapped_ids = set(mapping.values())
    active = [tx for tx in transactions_uniques if _is_active_transaction(tx, active_from_date)]

    qif_stats: dict[str, dict[str, int]] = {}
    qif_counter = Counter()
    for tx in active:
        soc = tx["id_societe"]
        stats = qif_stats.setdefault(soc, {"count": 0, "sum_centimes": 0})
        stats["count"] += 1
        stats["sum_centimes"] += int(tx["montant_centimes"])
        qif_counter[(soc, tx["date_operation"], int(tx["montant_centimes"]))] += 1

    conn = _connect_readonly(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id_societe, date_operation, montant
            FROM releve_bancaire
            WHERE COALESCE(date_operation, '') >= ?
              AND COALESCE(id_societe, '') != ''
            """,
            (active_from_date,),
        ).fetchall()
    finally:
        conn.close()

    releve_stats: dict[str, dict[str, int]] = {}
    releve_counter = Counter()
    for row in rows:
        soc = row["id_societe"]
        if soc not in mapped_ids:
            continue
        montant_centimes = _coerce_centimes(row["montant"])
        stats = releve_stats.setdefault(soc, {"count": 0, "sum_centimes": 0})
        stats["count"] += 1
        stats["sum_centimes"] += montant_centimes
        releve_counter[(soc, row["date_operation"] or "", montant_centimes)] += 1

    comparaison = {}
    for soc in sorted(mapped_ids):
        qif_info = qif_stats.get(soc, {"count": 0, "sum_centimes": 0})
        rb_info = releve_stats.get(soc, {"count": 0, "sum_centimes": 0})
        matches = 0
        for key, count_qif in qif_counter.items():
            if key[0] != soc:
                continue
            matches += min(count_qif, releve_counter.get(key, 0))
        comparaison[soc] = {
            "qif_uniques_2026_plus": qif_info["count"],
            "qif_total_centimes": qif_info["sum_centimes"],
            "releve_2026_plus": rb_info["count"],
            "releve_total_centimes": rb_info["sum_centimes"],
            "correspondances_date_montant": matches,
        }

    return {
        "active_from_date": active_from_date,
        "qif": {
            "rattachables_2026_plus": len(active),
            "total_centimes": sum(int(tx["montant_centimes"]) for tx in active),
        },
        "releve_bancaire": {
            "lignes_2026_plus": sum(v["count"] for v in releve_stats.values()),
            "total_centimes": sum(v["sum_centimes"] for v in releve_stats.values()),
        },
        "comparaison_par_societe": comparaison,
    }

def _key_soc_date_montant(row: dict) -> tuple[str, str, int]:
    return (
        row.get("id_societe", ""),
        row.get("date_operation", ""),
        int(row.get("montant_centimes", 0)),
    )

def _existing_releve_counter(conn: sqlite3.Connection, active_from_date: str) -> Counter:
    rows = conn.execute(
        """
        SELECT id_societe, date_operation, montant
        FROM releve_bancaire
        WHERE COALESCE(date_operation, '') >= ?
          AND COALESCE(id_societe, '') != ''
        """,
        (active_from_date,),
    ).fetchall()
    return Counter(
        (
            row["id_societe"] or "",
            row["date_operation"] or "",
            _coerce_centimes(row["montant"]),
        )
        for row in rows
    )

def _existing_releve_hashes(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT hash_ligne FROM releve_bancaire WHERE COALESCE(hash_ligne, '') != ''").fetchall()
    return {row["hash_ligne"] for row in rows}

def _build_qif_import_plan(
    candidats: list[dict],
    existing_counter: Counter,
    existing_hashes: set[str],
) -> dict:
    consumed = Counter()

    deja_en_base: set[int] = set()
    for position, candidat in enumerate(candidats):
        if not candidat.get("a_verifier") and candidat["hash_idempotent"] in existing_hashes:
            deja_en_base.add(position)
            consumed[_key_soc_date_montant(candidat)] += 1

    to_import: list[dict] = []
    duplicates: list[dict] = []
    to_verify: list[dict] = []
    per_societe: Counter = Counter()
    duplicate_per_societe: Counter = Counter()
    verify_per_societe: Counter = Counter()

    for position, candidat in enumerate(candidats):
        societe = candidat.get("id_societe", "")
        if candidat.get("a_verifier"):
            to_verify.append(candidat)
            verify_per_societe[societe] += 1
            continue

        key = _key_soc_date_montant(candidat)

        reste = position not in deja_en_base and consumed[key] < existing_counter.get(key, 0)
        if reste:
            consumed[key] += 1
        if reste or position in deja_en_base:
            duplicates.append(candidat)
            duplicate_per_societe[societe] += 1
            continue

        to_import.append(candidat)
        per_societe[societe] += 1

    return {
        "to_import": to_import,
        "duplicates": duplicates,
        "to_verify": to_verify,
        "total_to_import": len(to_import),
        "total_duplicates": len(duplicates),
        "total_to_verify": len(to_verify),
        "per_societe": dict(per_societe),
        "duplicates_per_societe": dict(duplicate_per_societe),
        "to_verify_per_societe": dict(verify_per_societe),
    }

def _build_qif_id_ligne(conn: sqlite3.Connection, hash_ligne: str) -> str:
    base = f"QIF-{hash_ligne[:24].upper()}"
    candidate = base
    suffix = 1
    while conn.execute("SELECT 1 FROM releve_bancaire WHERE id_ligne = ?", (candidate,)).fetchone():
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate

def _create_import_backup(db_path: str | Path, backup_dir: str | Path | None = None) -> str:
    source = Path(db_path)
    target_dir = Path(backup_dir) if backup_dir else Path(db_core.BACKUP_DIR)
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = target_dir / f"gestion_avant_import_qif_{stamp}.db"
    src = sqlite3.connect(str(source))
    dst = sqlite3.connect(str(backup_path))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return str(backup_path)

def import_qif_file(
    qif_path: str | Path,
    db_path: str | Path | None = None,
    active_from_date: str | None = None,
    execute: bool = True,
    create_backup: bool = True,
    backup_dir: str | Path | None = None,
    nom_compte_defaut: str | None = None,
) -> dict:
    """Documentation retirée de la version publique."""
    db_path = str(db_path or db_core.DB_PATH)
    active_from_date = _active_from_date_effective(active_from_date, db_path)
    analyse = analyser_qif_multi_comptes(
        qif_path,
        db_path=db_path,
        active_from_date=active_from_date,
        nom_compte_defaut=nom_compte_defaut,
    )
    candidats = analyse["candidats"]["candidats"]
    unmapped_or_before = (
        len(analyse["transactions_uniques"])
        - len(candidats)
    )

    comptes_non_mappes = analyse.get("comptes_non_mappes", {})
    alertes_comptes_non_mappes = [
        f'Compte "{compte}" non associe a une societe — associez-le dans '
        f"l'ecran Correspondances QIF. {nb} ligne(s) ignoree(s)."
        for compte, nb in sorted(comptes_non_mappes.items())
    ]

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    backup_path = ""
    inserted: list[dict] = []
    try:
        plan = _build_qif_import_plan(
            candidats,
            _existing_releve_counter(conn, active_from_date),
            _existing_releve_hashes(conn),
        )
        if execute and plan["to_import"]:
            if create_backup:
                backup_path = _create_import_backup(db_path, backup_dir=backup_dir)
            conn.execute("BEGIN IMMEDIATE")
            for candidat in plan["to_import"]:
                hash_ligne = candidat["hash_idempotent"]
                id_ligne = _build_qif_id_ligne(conn, hash_ligne)
                reference_banque = f"QIF-{hash_ligne[:12].upper()}"
                libelle = (candidat.get("libelle") or "").strip()
                if not libelle:
                    libelle = (candidat.get("tiers") or "").strip() or "Ligne QIF sans libelle"
                conn.execute(
                    """
                    INSERT INTO releve_bancaire (
                        id_ligne, date_operation, libelle, montant, sens,
                        id_transaction_matched, statut, notes, reference_banque,
                        id_transaction, id_societe, score_confiance, hash_ligne,
                        id_compte, id_exercice
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        id_ligne,
                        candidat.get("date_operation", ""),
                        libelle,
                        int(candidat.get("montant_centimes", 0)),
                        candidat.get("sens", "credit"),
                        "",
                        "Non rapproch\u00e9",
                        "Import QIF generique",
                        reference_banque,
                        "",
                        candidat.get("id_societe", ""),
                        None,
                        hash_ligne,
                        candidat.get("id_compte", "") or "",
                        candidat.get("id_exercice", "") or "",
                    ),
                )
                inserted.append(
                    {
                        "id_ligne": id_ligne,
                        "id_societe": candidat.get("id_societe", ""),
                        "date_operation": candidat.get("date_operation", ""),
                        "montant_centimes": int(candidat.get("montant_centimes", 0)),
                    }
                )
            conn.commit()
        return {
            "execute": execute,
            "backup_path": backup_path,
            "inserted": inserted,
            "inserted_count": len(inserted),
            "affected_societes": sorted({row["id_societe"] for row in inserted if row["id_societe"]}),
            "plan": plan,
            "unmapped_or_before_active_date": unmapped_or_before,
            "comptes_non_mappes": comptes_non_mappes,
            "lignes_ignorees_comptes_non_mappes": sum(comptes_non_mappes.values()),
            "alertes_comptes_non_mappes": alertes_comptes_non_mappes,
            "alertes_fichier": analyse.get("alertes_fichier", []),
            "accounts": analyse["accounts"],
            "total_transactions": analyse["total_transactions"],
            "doublons_exacts": analyse["doublons_exacts"],
        }
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()

def _alertes_fichier(parsed: dict, mapping: dict[str, str]) -> list[str]:
    """Documentation retirée de la version publique."""
    alertes: list[str] = []
    compte_fichier = parsed.get("compte_depuis_nom_fichier", "")
    if compte_fichier:
        if compte_fichier in mapping and mapping[compte_fichier]:
            pass
        else:
            alertes.append(
                f'Fichier QIF sans en-tete de compte : le nom du fichier '
                f'"{compte_fichier}" sert de nom de compte, mais il ne correspond '
                "a aucune societe dans Correspondances QIF. Associez-le, ou "
                "renommez le fichier comme le compte, puis relancez l'apercu."
            )
    types_qif = parsed.get("types_qif", [])
    if (parsed.get("total_transactions", 0) == 0 and "!type:cat" in types_qif
            and not any(t in ("!type:bank", "!type:ccard") for t in types_qif)):
        alertes.append(
            "Ce fichier QIF est une liste de categories (!Type:Cat), pas un releve de compte : "
            "il n'y a aucun mouvement a importer. Exportez le releve du compte (section "
            "!Type:Bank ou !Type:CCard)."
        )
    elif parsed.get("total_transactions", 0) == 0 and not parsed.get("lignes_rejetees"):
        alertes.append(
            "Aucun mouvement lu dans ce fichier QIF : il n'a pas de bloc "
            "!Account reconnu ni de section !Type:Bank / !Type:CCard lisible. "
            "Rien ne sera importe."
        )
    rejets = parsed.get("lignes_rejetees", [])
    if any(r["mois_jour"] for r in rejets):
        alertes.append("Des dates de ce fichier semblent écrites mois/jour/année : vérifiez-le avant de confirmer, les "
                       "autres dates pourraient être mal lues.")
    coupees = [r for r in rejets if r["champ"] == "fin"]
    rejets = [r for r in rejets if r["champ"] != "fin"]
    alertes.extend(_phrase_rejet(r) for r in coupees + rejets[:10])
    if len(rejets) == 11:
        alertes.append(f"Et 1 autre : opération n° {rejets[10]['numero']}.")
    elif len(rejets) > 11:
        numeros = [str(r["numero"]) for r in rejets[10:]]
        alertes.append(f"Et {len(numeros)} autres : opérations n° {', '.join(numeros[:-1])} et {numeros[-1]}.")
    return alertes

def analyser_qif_multi_comptes(
    qif_path: str | Path,
    db_path: str | Path | None = None,
    active_from_date: str | None = None,
    nom_compte_defaut: str | None = None,
) -> dict:
    """Documentation retirée de la version publique."""
    db_path = str(db_path or db_core.DB_PATH)
    active_from_date = _active_from_date_effective(active_from_date, db_path)
    mapping = _load_qif_account_mapping(db_path)
    parsed = parse_qif_file(qif_path, mapping=mapping, nom_compte_defaut=nom_compte_defaut)
    deduped = dedupe_qif_transactions(parsed["transactions"])
    diagnostic = build_qif_vs_releve_diagnostic(
        deduped["transactions_uniques"],
        db_path=db_path,
        active_from_date=active_from_date,
        mapping=mapping,
    )
    candidats = prepare_qif_candidates(
        deduped["transactions_uniques"],
        db_path=db_path,
        active_from_date=active_from_date,
    )
    comptes_non_mappes = _comptes_non_mappes_stats(
        deduped["transactions_uniques"], active_from_date
    )
    return {
        "qif_path": str(qif_path),
        "active_from_date": active_from_date,
        "accounts": parsed["accounts"],
        "total_transactions": parsed["total_transactions"],
        "doublons_exacts": deduped["doublons_exacts"],
        "transactions_uniques": deduped["transactions_uniques"],
        "diagnostic": diagnostic,
        "candidats": candidats,
        "comptes_non_mappes": comptes_non_mappes,
        "alertes_fichier": _alertes_fichier(parsed, mapping),
    }
