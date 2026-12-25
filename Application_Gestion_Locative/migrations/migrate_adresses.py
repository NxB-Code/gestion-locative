"""Documentation retirée de la version publique."""

import re
import sqlite3
import os
import sys
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH  = os.path.join(BASE_DIR, 'gestion_locative.db')
LOG_PATH = os.path.join(BASE_DIR, 'migration_adresses_non_parsees.txt')

_RE_CP = re.compile(r'\b(\d{5})\b')

def parser_adresse(adresse_complete):
    """Documentation retirée de la version publique."""
    result = {
        'adresse_numero_rue':  '',
        'adresse_complement':  '',
        'adresse_code_postal': '',
        'adresse_ville':       '',
        'parse_ok':            False,
    }

    if not adresse_complete or not adresse_complete.strip():
        return result

    adresse = adresse_complete.strip()
    match   = _RE_CP.search(adresse)

    if not match:

        result['adresse_numero_rue'] = adresse
        return result

    cp    = match.group(1)
    debut = adresse[:match.start()].strip().rstrip(',').strip()
    ville = adresse[match.end():].strip().lstrip(',').strip()

    if ',' in debut:
        parties = [p.strip() for p in debut.split(',', 1)]
        numero_rue = parties[0]
        complement = parties[1] if len(parties) > 1 else ''
    else:
        numero_rue = debut
        complement = ''

    result['adresse_numero_rue']  = numero_rue
    result['adresse_complement']  = complement
    result['adresse_code_postal'] = cp
    result['adresse_ville']       = ville
    result['parse_ok']            = True
    return result

def migrer():
    """Documentation retirée de la version publique."""
    if not os.path.exists(DB_PATH):
        print(f"❌ Base de données introuvable : {DB_PATH}")
        sys.exit(1)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cols = [r[1] for r in cur.execute("PRAGMA table_info(biens)").fetchall()]
    if 'adresse_numero_rue' not in cols:
        print("❌ Colonnes P1_19 absentes. Lancez d'abord l'application pour appliquer la migration BDD.")
        conn.close()
        sys.exit(1)

    biens = cur.execute(
        "SELECT id_bien, adresse_complete FROM biens "
        "WHERE (adresse_numero_rue IS NULL OR adresse_numero_rue = '')"
        "  AND (adresse_complete IS NOT NULL AND adresse_complete != '')"
    ).fetchall()

    total      = len(biens)
    ok         = 0
    non_parses = []

    print(f"\n{'='*60}")
    print(f"Migration adresses — {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    print(f"Base : {DB_PATH}")
    print(f"Biens à migrer : {total}")
    print('='*60)

    for bien in biens:
        id_bien          = bien['id_bien']
        adresse_complete = bien['adresse_complete'] or ''
        parsed           = parser_adresse(adresse_complete)

        cur.execute(
            """UPDATE biens SET
                adresse_numero_rue  = ?,
                adresse_complement  = ?,
                adresse_code_postal = ?,
                adresse_ville       = ?
               WHERE id_bien = ?""",
            (parsed['adresse_numero_rue'],
             parsed['adresse_complement'],
             parsed['adresse_code_postal'],
             parsed['adresse_ville'],
             id_bien)
        )

        if parsed['parse_ok']:
            ok += 1
            print(f"  ✅ {id_bien:<20} → CP={parsed['adresse_code_postal']} | "
                  f"Ville={parsed['adresse_ville']}")
        else:
            non_parses.append({'id_bien': id_bien, 'adresse': adresse_complete})
            print(f"  ⚠️  {id_bien:<20} → Pas de CP trouvé — tout dans numero_rue")

    conn.commit()
    conn.close()

    print(f"\n{'='*60}")
    print(f"Résultat : {ok}/{total} adresses parsées avec succès.")
    if non_parses:
        print(f"⚠️  {len(non_parses)} adresse(s) non parsée(s) → à corriger manuellement.")
        with open(LOG_PATH, 'w', encoding='utf-8') as log:
            log.write(f"Migration adresses — {datetime.now().isoformat()}\n")
            log.write(f"Adresses non parsées (pas de code postal 5 chiffres trouvé) :\n\n")
            for item in non_parses:
                log.write(f"  id_bien : {item['id_bien']}\n")
                log.write(f"  adresse : {item['adresse']}\n\n")
        print(f"  Log écrit dans : {LOG_PATH}")
    else:
        print("✅ Toutes les adresses ont été parsées avec succès.")
    print('='*60)

if __name__ == '__main__':
    migrer()
