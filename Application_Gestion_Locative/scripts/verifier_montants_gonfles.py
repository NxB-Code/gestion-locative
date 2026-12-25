"""Documentation retirée de la version publique."""
import os
import sys

_RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _RACINE not in sys.path:
    sys.path.insert(0, _RACINE)

from db.core import get_db_context

CHECKS = [
    ("societes", "capital_social", 10_000_000),
    ("biens", "loyer_hc_base", 50_000),
    ("biens", "charges_base", 10_000),
    ("biens", "valeur_achat", 50_000_000),
    ("biens", "taxe_fonciere", 100_000),
    ("biens", "assurance_annuelle", 50_000),
    ("biens", "interet_emprunt", 1_000_000),
    ("biens", "loyer_reference", 50_000),
    ("biens", "complement_loyer", 50_000),
    ("biens", "gli_prime_annuelle", 50_000),
    ("travaux", "montant_ht", 5_000_000),
    ("travaux", "montant_ttc", 5_000_000),
    ("sinistres", "montant_estime", 5_000_000),
    ("sinistres", "montant_indemnise", 5_000_000),
    ("depenses", "montant", 1_000_000),
    ("flux_financiers", "loyer_hc_appele", 50_000),
    ("flux_financiers", "charges_appelees", 10_000),
    ("flux_financiers", "total_encaisse_reel", 100_000),
    ("regularisations_charges", "charges_reelles", 100_000),
]

print("=" * 80)
print("Diagnostic QA_07 — montants potentiellement x100")
print("=" * 80)

total_alertes = 0
with get_db_context() as conn:
    for table, col, seuil_euros in CHECKS:
        seuil_cents = seuil_euros * 100
        try:
            rows = conn.execute(
                f"SELECT rowid, * FROM {table} WHERE {col} > ? ORDER BY {col} DESC LIMIT 20",
                (seuil_cents,)
            ).fetchall()
        except Exception as e:
            print(f"  [SKIP] {table}.{col}: {e}")
            continue

        if rows:
            print(f"\n⚠️  {table}.{col} ({len(rows)} ligne(s) au-dessus de {seuil_euros:,} €)")
            for r in rows[:5]:
                val_cents = r[col] or 0
                val_euros = val_cents / 100
                rowid = r['rowid']
                print(f"     rowid={rowid}  {val_cents:>15} cents = {val_euros:>12,.2f} €")
            total_alertes += len(rows)

print(f"\n{'=' * 80}")
print(f"Total alertes : {total_alertes}")
print("=" * 80)
if total_alertes > 0:
    print("\n👉 Action : ouvrir chaque fiche concernée dans l'application après")
    print("   application du correctif QA_07 et ressaisir le bon montant en euros.")
