#!/usr/bin/env python3
"""Répartit les fichiers de tests entre les tâches parallèles du workflow GitHub.

- `--windows` : les fichiers propres à Windows (jonction mklink, creationflags, garde os.name == 'nt'...) ;
- `--part K --parts N` : la K-ième part (1..N) des AUTRES fichiers, équilibrée par taille (approximation de la durée),
  ou par durée réelle si `--durees fichier.json` ({"tests/test_x.py": secondes}) est donné.
Chaque fichier va dans exactement une part : la réunion des parts + Windows = tous les fichiers de tests.
Sortie : un chemin par ligne, relatif au dossier Application_Gestion_Locative.
"""
import argparse
import json
import re
import sys
from pathlib import Path

MARQUES_WINDOWS = re.compile(
    r'''mklink|creationflags|os\.name\s*[!=]=\s*['"]nt['"]|sys\.platform\s*[!=]=\s*['"]win32['"]|'''
    r'''platform\.system\(\)\s*[!=]=\s*['"]Windows['"]|winreg|msvcrt|pywintypes|['"]cmd['"],\s*['"]/c['"]''')


def fichiers_tests(app: Path) -> list[Path]:
    return sorted(p for p in (app / 'tests').rglob('test_*.py') if '__pycache__' not in p.parts)


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument('--app', type=Path, default=Path('Application_Gestion_Locative'))
    a.add_argument('--windows', action='store_true')
    a.add_argument('--part', type=int)
    a.add_argument('--parts', type=int)
    a.add_argument('--durees', type=Path)
    a = a.parse_args(argv)
    tous = fichiers_tests(a.app)
    win = [p for p in tous if MARQUES_WINDOWS.search(p.read_text(encoding='utf-8', errors='replace'))]
    if a.windows:
        choisis = win
    else:
        if not (a.part and a.parts and 1 <= a.part <= a.parts):
            print('ERREUR : --part K --parts N (1 <= K <= N)', file=sys.stderr)
            return 2
        durees = json.loads(a.durees.read_text(encoding='utf-8')) if a.durees else {}
        reste = [p for p in tous if p not in win]
        poids = {p: durees.get(p.relative_to(a.app).as_posix(), p.stat().st_size / 2000.0) for p in reste}
        parts = [[0.0, []] for _ in range(a.parts)]
        for p in sorted(reste, key=lambda q: (-poids[q], q.as_posix())):
            cible = min(parts, key=lambda x: x[0])
            cible[0] += poids[p]
            cible[1].append(p)
        choisis = sorted(parts[a.part - 1][1])
    for p in choisis:
        print(p.relative_to(a.app).as_posix())
    return 0


if __name__ == '__main__':
    sys.exit(main())
