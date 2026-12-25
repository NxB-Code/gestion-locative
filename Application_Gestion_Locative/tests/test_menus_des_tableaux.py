# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re
from pathlib import Path

import pytest

GABARITS = Path(__file__).resolve().parents[1] / 'templates'
REGLAGE = re.compile(r"""data-bs-popper-config\s*=\s*'\{\s*"strategy"\s*:\s*"fixed"\s*\}'""")
COMMENTAIRES = re.compile(r'\{#.*?#\}|<!--.*?-->', re.S)
INCLUSION = re.compile(r"""\{%-?\s*include\s+['"]([^'"]+)['"].*?%\}""", re.S)
JINJA = re.compile(r'\{%.*?%\}|\{\{.*?\}\}', re.S)
JETON = re.compile(r"""<table\b|</table>|<inclus "[^"]+">|data-bs-toggle\s*=\s*["']dropdown["']""")

def menus_des_tableaux(texte, inclus=lambda nom: None, dans_tableau=False, deja=()):
    """Documentation retirée de la version publique."""
    texte = INCLUSION.sub(r'<inclus "\1">', COMMENTAIRES.sub(' ', texte))
    texte = JINJA.sub(' ', texte)
    profondeur, trouves = int(dans_tableau), []
    for jeton in JETON.finditer(texte):
        mot = jeton.group()
        if mot == '<table':
            profondeur += 1
        elif mot == '</table>':
            profondeur -= 1
        elif mot.startswith('<inclus'):
            nom = mot.split('"')[1]
            morceau = inclus(nom) if nom not in deja else None
            if morceau is not None:
                trouves += menus_des_tableaux(morceau, inclus, profondeur > 0, (*deja, nom))
        elif profondeur > 0:
            trouves.append(texte[texte.rindex('<', 0, jeton.start()):texte.index('>', jeton.end()) + 1])
    return trouves

def _lire(nom):
    chemin = GABARITS / nom
    return chemin.read_text(encoding='utf-8') if chemin.exists() else None

def _par_gabarit():
    noms = sorted(p.relative_to(GABARITS).as_posix() for p in GABARITS.rglob('*.html'))
    trouves = {nom: menus_des_tableaux(_lire(nom), _lire, deja=(nom,)) for nom in noms}
    return {nom: boutons for nom, boutons in trouves.items() if boutons}

def test_tout_menu_place_dans_un_tableau_s_affiche_par_dessus():
    oublies = {nom: [b for b in boutons if not REGLAGE.search(b)] for nom, boutons in _par_gabarit().items()}
    assert {nom: b for nom, b in oublies.items() if b} == {}

@pytest.mark.parametrize('nom, nombre', [
    ('locataires_liste.html', 1), ('biens_liste.html', 1), ('flux_liste.html', 2), ('depenses_liste.html', 1),
    ('_comptabilite_entite_contenu.html', 1)])
def test_les_listes_corrigees_sont_bien_lues(nom, nombre):
    """Documentation retirée de la version publique."""
    assert len([b for b in _par_gabarit().get(nom, []) if 'Pièces jointes' not in b]) >= nombre

BON = """<button data-bs-toggle="dropdown" data-bs-popper-config='{"strategy":"fixed"}'>"""
OUBLI = '<button data-bs-toggle="dropdown" title="{{ a > b }}">'

@pytest.mark.parametrize('texte, attendu', [
    (f'<table><tr><td>{OUBLI}</td></tr></table>', [False]),
    (f'<table><tr><td>{BON}{OUBLI}</td></tr></table>', [True, False]),
    (f'{OUBLI}<table></table>{OUBLI}', []),
    (f'<table>{{# {OUBLI} #}}<!-- {OUBLI} --></table>', []),
    ("<table>{% include 'morceau.html' %}</table>", [False]),
    ("{% include 'morceau.html' %}<table></table>", []),
])
def test_un_oubli_se_voit(texte, attendu):
    boutons = menus_des_tableaux(texte, {'morceau.html': OUBLI}.get)
    assert [bool(REGLAGE.search(b)) for b in boutons] == attendu
