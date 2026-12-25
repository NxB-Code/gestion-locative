"""Documentation retirée de la version publique."""
import os, sys, tempfile, sqlite3, shutil

_RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _RACINE)

PASS = "✅"
FAIL = "❌"
results = []

def check(label, condition, detail=""):
    status = PASS if condition else FAIL
    msg = f"  {status} {label}"
    if detail and not condition:
        msg += f"\n       → {detail}"
    print(msg)
    results.append(condition)

print("=" * 70)
print("  Vérification R12 — INSERT société (copie temporaire de la base)")
print("=" * 70)

prod_db = os.path.join(_RACINE, "données", "gestion.db")
check("Base de production accessible", os.path.exists(prod_db),
      f"Fichier introuvable : {prod_db}")

with tempfile.TemporaryDirectory() as tmp:
    tmp_db = os.path.join(tmp, "gestion.db")
    shutil.copy(prod_db, tmp_db)

    from db import core as db_core
    db_core.DB_PATH = tmp_db
    from db.core import execute, fetchone

    conn = sqlite3.connect(tmp_db)
    conn.row_factory = sqlite3.Row
    cols = conn.execute("PRAGMA table_info(societes)").fetchall()
    conn.close()
    nb_cols = len(cols)
    check(f"Table societes : {nb_cols} colonnes détectées (attendu ≥ 13)",
          nb_cols >= 13,
          f"Seulement {nb_cols} colonnes — schéma inattendu")

    ok_insert = False
    err_insert = ""
    try:
        execute("""INSERT INTO societes
            (id_societe, nom_societe, forme_juridique, siren, siret,
             adresse_siege, rcs, capital_social, num_tva, email_gestion,
             representant_legal, regime_fiscal)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            ('TEST-R12', 'Test R12 — à supprimer', 'SCI', '', '',
             '', '', 0, '', '', '', 'IR'))
        ok_insert = True
    except Exception as e:
        err_insert = str(e)
    check("INSERT avec liste de colonnes explicite réussit", ok_insert, err_insert)

    row = fetchone("SELECT * FROM societes WHERE id_societe='TEST-R12'")
    check("Ligne TEST-R12 trouvée en base après INSERT", row is not None)

    if row:
        check("nom_societe correct", row['nom_societe'] == 'Test R12 — à supprimer',
              f"Trouvé : {row['nom_societe']}")
        check("regime_fiscal = 'IR'", row['regime_fiscal'] == 'IR',
              f"Trouvé : {row['regime_fiscal']}")

        archive_val = row['archive']
        check("archive = 0 ou NULL (DEFAULT correct)",
              archive_val in (0, None),
              f"archive = {archive_val!r} — DEFAULT inattendu")

    ok_old_fails = False
    try:
        execute("""INSERT INTO societes VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                ('TEST-R12-OLD', 'Old style', 'SCI', '', '', '', '', 0, '', '', '', 'IR'))
    except Exception:
        ok_old_fails = True
    check("Ancien INSERT sans liste de colonnes échoue bien (cohérence schéma)",
          ok_old_fails,
          "L'ancien INSERT a réussi — la table a peut-être toujours 12 colonnes")

    src_path = os.path.join(_RACINE, "routes", "societes.py")
    with open(src_path, encoding="utf-8") as f_src:
        src = f_src.read()

    check("INSERT avec liste de colonnes présent dans routes/societes.py",
          "INSERT INTO societes\n" in src or "INSERT INTO societes\r\n" in src
          or "(id_societe, nom_societe, forme_juridique" in src,
          "L'INSERT sans liste de colonnes est peut-être encore présent")

    check("Ancien INSERT sans liste de colonnes absent de routes/societes.py",
          "INSERT INTO societes VALUES" not in src,
          "L'ancienne ligne 'INSERT INTO societes VALUES' est encore présente")

    check("Message OperationalError explicite dans societes_ajouter",
          "Copiez ce message et signalez-le au support." in src,
          "Le message d'erreur amélioré est absent")

    conn2 = sqlite3.connect(tmp_db)
    conn2.row_factory = sqlite3.Row
    societes_prod = conn2.execute(
        "SELECT id_societe FROM societes WHERE archive=0 OR archive IS NULL"
    ).fetchall()
    conn2.close()
    ids = [s['id_societe'] for s in societes_prod]
    check(f"Sociétés existantes toujours présentes ({len(ids)} non-archivées)",
          len(ids) >= 1,
          "Aucune société trouvée — vérifier la base")

total = len(results)
passed = sum(results)
failed = total - passed

print(f"\n{'=' * 70}")
print(f"  Résultat : {passed}/{total} vérifications réussies")
if failed == 0:
    print(f"  {PASS} R12 — Correction validée. L'INSERT société fonctionne.")
else:
    print(f"  {FAIL} {failed} vérification(s) échouée(s) — voir détails ci-dessus.")
print("=" * 70)

import sys as _sys
_sys.exit(0 if failed == 0 else 1)
