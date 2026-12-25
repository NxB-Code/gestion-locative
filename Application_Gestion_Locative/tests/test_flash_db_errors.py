"""Documentation retirée de la version publique."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sqlite3

from helpers_flash import traduire_erreur_db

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

if __name__ == "__main__":
    print("=" * 70)
    print("  Tests helpers_flash — traduire_erreur_db")
    print("=" * 70)

    msg = traduire_erreur_db(
        sqlite3.IntegrityError("UNIQUE constraint failed: biens.id_bien"),
        "ce bien"
    )
    check(
        "UNIQUE id_bien → contient 'identifiant du bien est déjà utilisé'",
        "identifiant du bien est déjà utilisé" in msg,
        f"Reçu : {msg}"
    )
    check(
        "UNIQUE id_bien → contient 'Impossible d'enregistrer ce bien'",
        "ce bien" in msg,
        f"Reçu : {msg}"
    )

    msg_siren = traduire_erreur_db(
        sqlite3.IntegrityError("UNIQUE constraint failed: societes.siren"),
        "cette société"
    )
    check(
        "UNIQUE siren → contient 'le SIREN est déjà utilisé'",
        "SIREN est déjà utilisé" in msg_siren,
        f"Reçu : {msg_siren}"
    )

    msg_fk = traduire_erreur_db(
        sqlite3.IntegrityError("FOREIGN KEY constraint failed"),
        "ce bien"
    )
    check(
        "FK → contient 'référence vers une autre entité'",
        "référence vers une autre entité" in msg_fk,
        f"Reçu : {msg_fk}"
    )

    msg_nn = traduire_erreur_db(
        sqlite3.IntegrityError("NOT NULL constraint failed: biens.id_bien"),
        "ce bien"
    )
    check(
        "NOT NULL → contient 'obligatoire'",
        "obligatoire" in msg_nn,
        f"Reçu : {msg_nn}"
    )
    check(
        "NOT NULL → contient 'identifiant du bien'",
        "identifiant du bien" in msg_nn,
        f"Reçu : {msg_nn}"
    )

    msg_chk = traduire_erreur_db(
        sqlite3.IntegrityError("CHECK constraint failed: biens_statut_valide"),
        "ce bien"
    )
    check(
        "CHECK → contient 'règle de validation'",
        "règle de validation" in msg_chk,
        f"Reçu : {msg_chk}"
    )
    check(
        "CHECK → contient le nom de la contrainte",
        "biens_statut_valide" in msg_chk,
        f"Reçu : {msg_chk}"
    )

    exc_inconnu = sqlite3.OperationalError("no such table: xxx")
    msg_fallback = traduire_erreur_db(exc_inconnu, "ce bien")

    check(
        "Fallback → ne montre plus str(exc) à l'écran (le détail va au journal)",
        str(exc_inconnu) not in msg_fallback,
        f"Reçu : {msg_fallback}"
    )
    check(
        "Fallback → contient une consigne d'action lisible (R01)",
        "Réessayez" in msg_fallback,
        f"Reçu : {msg_fallback}"
    )

    msg_champ_inconnu = traduire_erreur_db(
        sqlite3.IntegrityError("UNIQUE constraint failed: ma_table.mon_champ_inconnu"),
        "ce test"
    )
    check(
        "Champ inconnu → libellé générique «  mon_champ_inconnu »",
        "mon_champ_inconnu" in msg_champ_inconnu,
        f"Reçu : {msg_champ_inconnu}"
    )

    msg_loc = traduire_erreur_db(
        sqlite3.IntegrityError("UNIQUE constraint failed: locataires.id_locataire"),
        "ce locataire"
    )
    check(
        "UNIQUE locataire → contient 'identifiant du locataire'",
        "identifiant du locataire" in msg_loc,
        f"Reçu : {msg_loc}"
    )

    total = len(results)
    passed = sum(results)
    failed = total - passed

    print(f"\n{'=' * 70}")
    print(f"  Résultat : {passed}/{total} tests passés")
    if failed == 0:
        print(f"  {PASS} helpers_flash — tous les tests passent.")
    else:
        print(f"  {FAIL} {failed} test(s) échoué(s) — voir détails ci-dessus.")
    print("=" * 70)

    sys.exit(0 if failed == 0 else 1)

def test_unique_constraint_id_bien():
    msg = traduire_erreur_db(
        sqlite3.IntegrityError("UNIQUE constraint failed: biens.id_bien"), "ce bien")
    assert "identifiant du bien est déjà utilisé" in msg

def test_unique_constraint_siren():
    msg = traduire_erreur_db(
        sqlite3.IntegrityError("UNIQUE constraint failed: societes.siren"), "cette société")
    assert "SIREN est déjà utilisé" in msg

def test_foreign_key_constraint():
    msg = traduire_erreur_db(
        sqlite3.IntegrityError("FOREIGN KEY constraint failed"), "ce bien")
    assert "référence vers une autre entité" in msg

def test_not_null_constraint():
    msg = traduire_erreur_db(
        sqlite3.IntegrityError("NOT NULL constraint failed: biens.id_bien"), "ce bien")
    assert "obligatoire" in msg

def test_check_constraint():
    msg = traduire_erreur_db(
        sqlite3.IntegrityError("CHECK constraint failed: biens_statut_valide"), "ce bien")
    assert "règle de validation" in msg

def test_fallback_contient_str_exc():

    exc = sqlite3.OperationalError("no such table: xxx")
    msg = traduire_erreur_db(exc, "ce bien")
    assert str(exc) not in msg

def test_fallback_contient_consigne_action():
    """Documentation retirée de la version publique."""
    exc = sqlite3.OperationalError("disk I/O error")
    msg = traduire_erreur_db(exc, "ce bien")
    assert "Réessayez" in msg

    assert str(exc) not in msg and "heure" in msg and "journal" not in msg

def test_champ_inconnu_libelle_generique():
    msg = traduire_erreur_db(
        sqlite3.IntegrityError("UNIQUE constraint failed: ma_table.champ_xyz"), "ce test")
    assert "champ_xyz" in msg
