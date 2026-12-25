#!/usr/bin/env python3
"""Fait le bilan des rapports JUnit de toutes les tâches : tests, réussis, échecs, erreurs, ignorés, durée.

Usage : python bilan_junit.py DOSSIER [--sortie bilan.json] [--echecs echecs.txt]
Écrit aussi, si la variable GITHUB_STEP_SUMMARY existe, un tableau dans le résumé du workflow.
"""
import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument('dossier', type=Path)
    a.add_argument('--sortie', type=Path)
    a.add_argument('--echecs', type=Path)
    a = a.parse_args(argv)
    lignes, total, echecs = [], {'tests': 0, 'echecs': 0, 'erreurs': 0, 'ignores': 0, 'secondes': 0.0}, []
    for f in sorted(a.dossier.rglob('*.xml')):
        racine = ET.parse(f).getroot()
        suites = [racine] if racine.tag == 'testsuite' else list(racine.iter('testsuite'))
        t = {'tests': 0, 'echecs': 0, 'erreurs': 0, 'ignores': 0, 'secondes': 0.0}
        for s in suites:
            t['tests'] += int(s.get('tests', 0))
            t['echecs'] += int(s.get('failures', 0))
            t['erreurs'] += int(s.get('errors', 0))
            t['ignores'] += int(s.get('skipped', 0))
            t['secondes'] += float(s.get('time', 0))
            for cas in s.iter('testcase'):
                if cas.find('failure') is not None or cas.find('error') is not None:
                    echecs.append('%s::%s' % (cas.get('classname'), cas.get('name')))
        lignes.append((f.stem, t))
        for k in total:
            total[k] += t[k]
    total['reussis'] = total['tests'] - total['echecs'] - total['erreurs'] - total['ignores']
    texte = ['| Tâche | Tests | Échecs | Erreurs | Ignorés | Durée pytest (s) |', '|---|---|---|---|---|---|']
    for nom, t in lignes:
        texte.append('| %s | %d | %d | %d | %d | %.0f |' % (nom, t['tests'], t['echecs'], t['erreurs'], t['ignores'],
                                                          t['secondes']))
    texte.append('| **Total** | %d | %d | %d | %d | %.0f |' % (total['tests'], total['echecs'], total['erreurs'],
                                                               total['ignores'], total['secondes']))
    print('\n'.join(texte))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f:
            f.write('\n'.join(texte) + '\n')
    if a.sortie:
        a.sortie.write_text(json.dumps({'total': total, 'taches': dict(lignes)}, indent=1), encoding='utf-8')
    if a.echecs:
        a.echecs.write_text('\n'.join(sorted(echecs)) + '\n', encoding='utf-8')
    return 1 if total['echecs'] or total['erreurs'] or not total['tests'] else 0


if __name__ == '__main__':
    sys.exit(main())
