"""Documentation retirée de la version publique."""
from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from datetime import datetime
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
_APP_ROOT = _SCRIPT_DIR.parent
_PROJECT_ROOT = _APP_ROOT.parent
BACKUP_DIR = _APP_ROOT / 'données' / 'backups'
JOURNAL_DIR = _PROJECT_ROOT / 'Indexation' / 'Journaux'

_PATTERN_AUTO = re.compile(r'^gestion_backup_(\d{8})_(\d{6})\.db$')

def classer_fichier(nom: str) -> tuple[str, datetime | None]:
    """Documentation retirée de la version publique."""
    m = _PATTERN_AUTO.match(nom)
    if not m:
        return ('manuel', None)
    try:
        dt = datetime.strptime(m.group(1) + m.group(2), '%Y%m%d%H%M%S')
        return ('auto', dt)
    except ValueError:
        return ('inconnu', None)

def calculer_plan_purge(
    fichiers_auto: list[tuple[str, datetime, int]],
    nb_recents_a_conserver: int = 5,
    nb_jours_quotidien: int = 30,
    maintenant: datetime | None = None,
) -> tuple[set[str], set[str]]:
    """Documentation retirée de la version publique."""
    if maintenant is None:
        maintenant = datetime.now()

    a_conserver: set[str] = set()

    tries = sorted(fichiers_auto, key=lambda t: t[1], reverse=True)

    for nom, _dt, _sz in tries[:nb_recents_a_conserver]:
        a_conserver.add(nom)

    seuil_quotidien = maintenant.timestamp() - nb_jours_quotidien * 86400
    par_jour: dict[str, tuple[str, datetime]] = {}
    for nom, dt, _sz in fichiers_auto:
        if dt.timestamp() < seuil_quotidien:
            continue
        cle_jour = dt.strftime('%Y-%m-%d')
        ancien = par_jour.get(cle_jour)
        if ancien is None or dt < ancien[1]:
            par_jour[cle_jour] = (nom, dt)
    for nom, _dt in par_jour.values():
        a_conserver.add(nom)

    a_supprimer = {nom for nom, _dt, _sz in fichiers_auto if nom not in a_conserver}
    return a_conserver, a_supprimer

def executer_purge(
    repertoire: Path = BACKUP_DIR,
    journal_path: Path | None = None,
    apply: bool = False,
    nb_recents_a_conserver: int = 5,
    nb_jours_quotidien: int = 30,
    maintenant: datetime | None = None,
) -> dict:
    """Documentation retirée de la version publique."""
    if journal_path is None:
        date_str = (maintenant or datetime.now()).strftime('%Y-%m-%d')
        JOURNAL_DIR.mkdir(parents=True, exist_ok=True)
        journal_path = JOURNAL_DIR / f'Purge_Backups_Legacy_{date_str}.csv'

    if not repertoire.exists():
        return {
            'total_vus': 0, 'total_manuels': 0, 'total_auto': 0,
            'total_conserves': 0, 'total_supprimes_planifies': 0,
            'total_supprimes_effectifs': 0, 'taille_supprimee_octets': 0,
            'journal_chemin': str(journal_path), 'mode': 'apply' if apply else 'dry-run',
            'erreur': f"Repertoire absent : {repertoire}",
        }

    fichiers_auto: list[tuple[str, datetime, int]] = []
    fichiers_manuels: list[tuple[str, int]] = []
    fichiers_inconnus: list[tuple[str, int]] = []

    for entry in os.scandir(repertoire):
        if not entry.is_file() or not entry.name.endswith('.db'):
            continue
        try:
            taille = entry.stat().st_size
        except OSError:
            taille = 0
        cat, dt = classer_fichier(entry.name)
        if cat == 'auto' and dt is not None:
            fichiers_auto.append((entry.name, dt, taille))
        elif cat == 'manuel':
            fichiers_manuels.append((entry.name, taille))
        else:
            fichiers_inconnus.append((entry.name, taille))

    auto_a_conserver, auto_a_supprimer = calculer_plan_purge(
        fichiers_auto,
        nb_recents_a_conserver=nb_recents_a_conserver,
        nb_jours_quotidien=nb_jours_quotidien,
        maintenant=maintenant,
    )

    taille_supprimee = 0
    nb_supprimes_effectifs = 0
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    with journal_path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f, delimiter=';')
        writer.writerow([
            'date_action', 'fichier', 'categorie', 'date_fichier',
            'taille_octets', 'motif', 'mode', 'effectue',
        ])
        date_action = datetime.now().isoformat(timespec='seconds')
        mode_str = 'apply' if apply else 'dry-run'

        for nom, dt, taille in fichiers_auto:
            if nom in auto_a_supprimer:
                effectue = '0'
                if apply:
                    try:
                        (repertoire / nom).unlink()
                        nb_supprimes_effectifs += 1
                        taille_supprimee += taille
                        effectue = '1'
                    except OSError as e:
                        effectue = f'erreur:{e}'
                writer.writerow([
                    date_action, nom, 'auto', dt.isoformat(timespec='seconds'),
                    taille, 'supprime', mode_str, effectue,
                ])
            else:

                writer.writerow([
                    date_action, nom, 'auto', dt.isoformat(timespec='seconds'),
                    taille, 'conserve_regle_retention', mode_str, '1',
                ])
        for nom, taille in fichiers_manuels:
            writer.writerow([
                date_action, nom, 'manuel', '',
                taille, 'conserve_backup_manuel', mode_str, '1',
            ])
        for nom, taille in fichiers_inconnus:
            writer.writerow([
                date_action, nom, 'inconnu', '',
                taille, 'conserve_par_prudence', mode_str, '1',
            ])

    return {
        'total_vus': len(fichiers_auto) + len(fichiers_manuels) + len(fichiers_inconnus),
        'total_manuels': len(fichiers_manuels),
        'total_auto': len(fichiers_auto),
        'total_inconnus': len(fichiers_inconnus),
        'total_conserves': len(auto_a_conserver) + len(fichiers_manuels) + len(fichiers_inconnus),
        'total_supprimes_planifies': len(auto_a_supprimer),
        'total_supprimes_effectifs': nb_supprimes_effectifs,
        'taille_supprimee_octets': taille_supprimee,
        'journal_chemin': str(journal_path),
        'mode': 'apply' if apply else 'dry-run',
    }

def _format_octets(n: int) -> str:
    """Documentation retirée de la version publique."""
    for unit in ('o', 'Ko', 'Mo', 'Go'):
        if n < 1024:
            return f'{n:.1f} {unit}'
        n /= 1024
    return f'{n:.1f} To'

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Purge controlee des backups SQLite (Correction P5 Hygiene)."
    )
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument('--dry-run', action='store_true', default=True,
                     help='Liste sans supprimer (defaut).')
    grp.add_argument('--apply', action='store_true', default=False,
                     help='Execute les suppressions (irreversible).')
    parser.add_argument('--repertoire', type=Path, default=BACKUP_DIR,
                        help=f'Repertoire des backups (defaut : {BACKUP_DIR}).')
    parser.add_argument('--recents', type=int, default=5,
                        help='Nombre de backups recents a conserver (defaut 5).')
    parser.add_argument('--jours-quotidien', type=int, default=30,
                        help='Nombre de jours pour la regle 1/jour (defaut 30).')
    args = parser.parse_args(argv)

    apply = bool(args.apply)
    stats = executer_purge(
        repertoire=args.repertoire,
        apply=apply,
        nb_recents_a_conserver=args.recents,
        nb_jours_quotidien=args.jours_quotidien,
    )

    print('=== Purge backups legacy (Correction P5 Hygiene) ===')
    print(f"Mode             : {stats['mode']}")
    print(f"Repertoire       : {args.repertoire}")
    print(f"Total fichiers   : {stats['total_vus']}")
    print(f"  - auto         : {stats['total_auto']}")
    print(f"  - manuels      : {stats['total_manuels']}")
    print(f"  - inconnus     : {stats.get('total_inconnus', 0)}")
    print(f"A conserver      : {stats['total_conserves']}")
    print(f"A supprimer      : {stats['total_supprimes_planifies']}")
    print(f"Effectivement supprimes : {stats['total_supprimes_effectifs']}")
    print(f"Espace libere    : {_format_octets(stats['taille_supprimee_octets'])}")
    print(f"Journal CSV      : {stats['journal_chemin']}")
    if not apply:
        print("\n[DRY-RUN] Aucun fichier supprime. Relancez avec --apply pour executer.")
    return 0

if __name__ == '__main__':
    sys.exit(main())
