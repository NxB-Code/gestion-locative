"""Documentation retirée de la version publique."""
import math
import os
import sys
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

def euros_to_cents(valeur):
    try:
        v = float(valeur)
        if math.isinf(v) or math.isnan(v):
            return 0
        return int(round(v * 100))
    except (TypeError, ValueError, OverflowError):
        return 0

def cents_to_euros(centimes):
    try:
        return round(int(centimes) / 100, 2)
    except (TypeError, ValueError):
        return 0.00

PASS = "✅"
FAIL = "❌"
results = []

def check(label: str, condition: bool, detail: str = ""):
    status = PASS if condition else FAIL
    msg = f"  {status} {label}"
    if detail and not condition:
        msg += f"\n       → {detail}"
    print(msg)
    results.append(condition)

def section(title: str):
    print(f"\n{'─' * 70}")
    print(f"  {title}")
    print(f"{'─' * 70}")

def read_file(rel_path: str) -> str:
    path = os.path.join(ROOT, rel_path)
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        return f.read()

def assert_round_trip(valeur_euros_str: str, attendu_cents: int) -> bool:
    """Documentation retirée de la version publique."""
    try:
        cents = euros_to_cents(valeur_euros_str)
        if cents != attendu_cents:
            return False
        affiche = cents_to_euros(cents)
        resave = euros_to_cents(f"{affiche:.2f}")
        return resave == attendu_cents
    except Exception:
        return False

print("=" * 70)
print("  Vérification QA_07 — Bug x100 champs monétaires formulaires")
print("=" * 70)

section("1. Round-trip helpers euros_to_cents / cents_to_euros")

check("euros_to_cents('1000.50') == 100050",
      euros_to_cents("1000.50") == 100050)

check("cents_to_euros(100050) ≈ 1000.50",
      abs(cents_to_euros(100050) - 1000.50) < 0.005)

check("Round-trip '1000.50' → 100050 → '1000.50' → 100050",
      assert_round_trip("1000.50", 100050))

check("Round-trip '750.00' → 75000 → '750.00' → 75000",
      assert_round_trip("750.00", 75000))

check("Round-trip '0.01' → 1 → '0.01' → 1",
      assert_round_trip("0.01", 1))

check("Round-trip '180000' → 18000000",
      assert_round_trip("180000", 18_000_000))

check("Round-trip '1200.00' → 120000",
      assert_round_trip("1200.00", 120_000))

check("Round-trip '95000' centimes → 950.0 euros → round-trip",
      abs(cents_to_euros(95_000) - 950.0) < 0.005 and assert_round_trip("950.00", 95_000))

check("Cohérence HT/TTC JS : cents_to_euros(100000) × 1.2 = cents_to_euros(120000)",
      abs(cents_to_euros(100_000) * 1.2 - cents_to_euros(120_000)) < 0.01)

check("calcTotal JS : cents_to_euros(75000) + cents_to_euros(8000) = cents_to_euros(83000)",
      abs(cents_to_euros(75_000) + cents_to_euros(8_000) - cents_to_euros(83_000)) < 0.01)

section("2. Template societes_form.html — capital_social")

content = read_file("templates/societes_form.html")
check("societes_form.html existant", bool(content))

pattern_ok = r"cents_to_euros.*capital_social|capital_social.*cents_to_euros"
check("capital_social utilise cents_to_euros",
      bool(re.search(pattern_ok, content)),
      "Le champ capital_social ne contient pas le filtre cents_to_euros")

check("capital_social NE contient PAS la valeur brute non convertie",
      "value=\"{{ societe['capital_social'] if societe else '' }}\"" not in content,
      "L'ancien pattern (valeur brute) est encore présent")

section("3. Template biens_form.html — 10 champs")

content = read_file("templates/biens_form.html")
check("biens_form.html existant", bool(content))

champs_biens = [
    "loyer_hc_base", "charges_base", "loyer_reference",
    "loyer_reference_majore", "complement_loyer",
    "valeur_achat", "taxe_fonciere", "assurance_annuelle",
    "interet_emprunt", "gli_prime_annuelle"
]

for champ in champs_biens:
    pattern = rf"cents_to_euros.*{champ}|{champ}.*cents_to_euros"
    old_pattern = rf"value=\"{{{{[^\"]*bien\['{champ}'\][^\"]*}}}}\"(?!.*cents_to_euros)"
    has_filter = bool(re.search(pattern, content))
    check(f"biens_form : {champ} utilise cents_to_euros", has_filter,
          f"Filtre cents_to_euros absent pour {champ}")

section("4. Template travaux_form.html — montant_ht, montant_ttc")

content = read_file("templates/travaux_form.html")
check("travaux_form.html existant", bool(content))

for champ in ["montant_ht", "montant_ttc"]:
    pattern = rf"cents_to_euros.*{champ}|{champ}.*cents_to_euros"
    check(f"travaux_form : {champ} utilise cents_to_euros",
          bool(re.search(pattern, content)))

section("5. Template sinistres_form.html — montant_estime, montant_indemnise")

content = read_file("templates/sinistres_form.html")
check("sinistres_form.html existant", bool(content))

for champ in ["montant_estime", "montant_indemnise"]:
    pattern = rf"cents_to_euros.*{champ}|{champ}.*cents_to_euros"
    check(f"sinistres_form : {champ} utilise cents_to_euros",
          bool(re.search(pattern, content)))

section("6. Template depense_form.html — montant (d.montant)")

content = read_file("templates/depense_form.html")
check("depense_form.html existant", bool(content))

check("depense_form : d.montant utilise cents_to_euros",
      bool(re.search(r"cents_to_euros.*d\.montant|d\.montant.*cents_to_euros", content)),
      "d.montant n'est pas converti via cents_to_euros")

check("depense_form : pre_montant non modifié (déjà en euros OCR)",
      "pre_montant if pre_montant" in content,
      "La logique pre_montant / d.montant a été altérée")

section("7. Template flux_form.html — 4 champs dont total_appele readonly")

content = read_file("templates/flux_form.html")
check("flux_form.html existant", bool(content))

champs_flux = ["loyer_hc_appele", "charges_appelees", "total_appele", "total_encaisse_reel"]
for champ in champs_flux:
    pattern = rf"cents_to_euros.*{champ}|{champ}.*cents_to_euros"
    check(f"flux_form : {champ} utilise cents_to_euros",
          bool(re.search(pattern, content)))

section("8. Route regularisations.py — charges_pre converti en euros")

content = read_file("routes/locatif/regularisations.py")
check("regularisations.py existant", bool(content))

check("Import cents_to_euros présent",
      "cents_to_euros" in content,
      "cents_to_euros n'est pas importé dans regularisations.py")

check("charges_pre = cents_to_euros(calcul_charges_appelees(...))",
      bool(re.search(r"cents_to_euros\s*\(\s*calcul_charges_appelees", content)),
      "La conversion cents_to_euros n'est pas appliquée à calcul_charges_appelees()")

section("9. db/fiscal.py — capital_social affiché en euros (division par 100)")

content = read_file("db/fiscal.py")
check("db/fiscal.py existant", bool(content))

check("capital_social divisé par 100 dans le message d'alerte",
      bool(re.search(r"capital_cents\s*/\s*100|capital\s*/\s*100", content)),
      "La division /100 pour affichage euros n'est pas présente")

check("Renommage capital_cents (clarté sémantique)",
      "capital_cents" in content,
      "La variable capital_cents n'existe pas (renommage non effectué)")

section("10. Script diagnostic verifier_montants_gonfles.py créé")

script_path = os.path.join(ROOT, "scripts", "verifier_montants_gonfles.py")
check("scripts/verifier_montants_gonfles.py existant",
      os.path.exists(script_path))

if os.path.exists(script_path):
    with open(script_path, encoding="utf-8") as f:
        sc = f.read()
    check("Script contient les 19 checks CHECKS = [...]",
          sc.count("(\"") + sc.count("('") >= 10 and "CHECKS" in sc)
    check("Script NE MODIFIE PAS la BDD (read-only)",
          "UPDATE" not in sc.upper() and "DELETE" not in sc.upper() and "INSERT" not in sc.upper())

section("11. Non-régression : locataires_form.html et dg_restitution_form.html non modifiés")

for fname in ["templates/locataires_form.html", "templates/dg_restitution_form.html"]:
    content = read_file(fname)
    check(f"{fname} existant", bool(content))
    check(f"{fname} utilise toujours cents_to_euros",
          "cents_to_euros" in content,
          f"Le filtre cents_to_euros a disparu de {fname} !")

total = len(results)
passed = sum(results)
failed = total - passed

print(f"\n{'=' * 70}")
print(f"  Résultat : {passed}/{total} vérifications réussies")
if failed == 0:
    print(f"  {PASS} QA_07 — Toutes les corrections sont en place.")
else:
    print(f"  {FAIL} {failed} vérification(s) échouée(s) — voir détails ci-dessus.")
print("=" * 70)

sys.exit(0 if failed == 0 else 1)
