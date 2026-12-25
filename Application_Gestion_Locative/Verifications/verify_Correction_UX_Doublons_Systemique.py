"""Documentation retirée de la version publique."""
import os, sys, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PASS = "✅"
FAIL = "❌"
results = []

def check(label, condition, detail=""):
    status = PASS if condition else FAIL
    msg = f"  {status} {label}"
    if detail and not condition:
        msg += f"\n       → {detail}"
    print(msg)
    results.append((label, condition))
    return condition

def read_file(rel_path):
    full = os.path.join(ROOT, rel_path)
    if not os.path.exists(full):
        return None
    with open(full, encoding="utf-8") as f:
        return f.read()

print("=" * 72)
print("  verify_Correction_UX_Doublons_Systemique")
print("=" * 72)

print("\n── A. helpers_flash.py ─────────────────────────────────────────────────")

hf = read_file("helpers_flash.py")
check("helpers_flash.py existe", hf is not None,
      f"Fichier introuvable : {os.path.join(ROOT, 'helpers_flash.py')}")

if hf:
    check("Contient def flash_db_error(", "def flash_db_error(" in hf)
    check("Contient def traduire_erreur_db(", "def traduire_erreur_db(" in hf)
    check("Contient UNIQUE dans traduire_erreur_db", "UNIQUE" in hf)
    check("Contient FOREIGN KEY dans traduire_erreur_db", "FOREIGN KEY" in hf)
    check("Contient NOT NULL dans traduire_erreur_db", "NOT NULL" in hf)
    check("Contient CHECK dans traduire_erreur_db", "CHECK" in hf)
    check("Import flask.flash présent", "from flask import flash" in hf)
    check("Import logging présent", "import logging" in hf)
    check("_LIBELLES_CHAMPS dict présent", "_LIBELLES_CHAMPS" in hf)

print("\n── B. Import flash_db_error dans les 12 fichiers ───────────────────────")

ROUTE_FILES = [
    "routes/biens.py",
    "routes/societes.py",
    "routes/locataires.py",
    "routes/flux.py",
    "routes/depenses.py",
    "routes/travaux.py",
    "routes/sinistres.py",
    "routes/documents.py",
    "routes/artisans.py",
    "routes/juridique.py",
    "routes/locatif/dg.py",
    "routes/locatif/regularisations.py",
]

file_contents = {}
for rel in ROUTE_FILES:
    content = read_file(rel)
    check(f"{rel} — fichier lisible", content is not None,
          f"Introuvable : {rel}")
    if content:
        file_contents[rel] = content
        check(f"{rel} — import flash_db_error présent",
              "from helpers_flash import flash_db_error" in content,
              "Import manquant")

print("\n── C. Messages opaques supprimés ───────────────────────────────────────")

MESSAGES_INTERDITS = [
    "Données en conflit. Vérifiez qu'il n'y a pas de doublon.",
    "Erreur technique. Veuillez réessayer.",
]

for rel, content in file_contents.items():
    for msg in MESSAGES_INTERDITS:
        present = msg in content
        check(f"{rel} — absent: '{msg[:45]}…'", not present,
              f"Message opaque encore présent dans {rel}")

print("\n── D. Appels flash_db_error présents ───────────────────────────────────")

for rel, content in file_contents.items():
    count = content.count("flash_db_error(")
    check(f"{rel} — flash_db_error appelé ≥1 fois (trouvé {count}×)",
          count >= 1,
          f"Aucun appel flash_db_error trouvé dans {rel}")

print("\n── E. Cas spéciaux ─────────────────────────────────────────────────────")

loc = file_contents.get("routes/locataires.py", "")
check("locataires.py — branche CHEVAUCHEMENT préservée",
      "CHEVAUCHEMENT" in loc and "Ce bien est déjà occupé" in loc,
      "La branche CHEVAUCHEMENT a été supprimée ou altérée")

check("locataires.py — flash_db_error dans handler modifier",
      loc.count("flash_db_error(") >= 4,
      f"Attendu ≥4 appels flash_db_error, trouvé : {loc.count('flash_db_error(')}")

check("locataires.py — flash_db_error dans handler sortie",
      "la sortie de ce locataire" in loc,
      "Entité 'la sortie de ce locataire' absente du handler sortie")

biens = file_contents.get("routes/biens.py", "")
check("biens.py — return render_template dans handler ajouter",
      "return render_template('biens_form.html', bien=dict(request.form)" in biens,
      "return render_template explicite absent du handler ajouter")
check("biens.py — return render_template dans handler modifier",
      biens.count("return render_template('biens_form.html', bien=dict(request.form)") >= 2,
      f"Attendu 2 return explicites, trouvé : "
      f"{biens.count('return render_template')}")

flux = file_contents.get("routes/flux.py", "")
check("flux.py — get_documents_flux inline dans handler modifier",
      "docs_flux=get_documents_flux(id_transaction)" in flux,
      "Appel inline get_documents_flux absent du handler modifier")

soc = file_contents.get("routes/societes.py", "")
check("societes.py — anciens messages OperationalError R12 remplacés",
      "Copiez ce message et signalez-le au support." not in soc,
      "Ancien message OperationalError R12 encore présent")

print("\n── F. Syntaxe Python des fichiers modifiés ─────────────────────────────")

for rel, content in file_contents.items():
    try:
        compile(content, rel, "exec")
        check(f"{rel} — syntaxe Python valide", True)
    except SyntaxError as e:
        check(f"{rel} — syntaxe Python valide", False,
              f"SyntaxError : {e}")

if hf:
    try:
        compile(hf, "helpers_flash.py", "exec")
        check("helpers_flash.py — syntaxe Python valide", True)
    except SyntaxError as e:
        check("helpers_flash.py — syntaxe Python valide", False, str(e))

total  = len(results)
passed = sum(1 for _, ok in results if ok)
failed = total - passed

print(f"\n{'=' * 72}")
print(f"  Résultat : {passed}/{total} vérifications passées")
if failed == 0:
    print(f"  {PASS} UX_Doublons_Systemique — correction vérifiée avec succès.")
else:
    print(f"  {FAIL} {failed} vérification(s) échouée(s) — voir détails ci-dessus.")
print("=" * 72)

sys.exit(0 if failed == 0 else 1)
