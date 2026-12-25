"""Documentation retirée de la version publique."""
import re
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
BASE = (RACINE / 'templates' / 'base.html').read_text(encoding='utf-8')
SEUIL = 4.5

PAIRES = [
    ('surface', 'sur-surface'),
    ('surface-variante', 'sur-surface-variante'),
    ('primaire', 'sur-primaire'),
    ('erreur', 'sur-erreur'),
    ('attention', 'sur-attention'),
    ('succes', 'sur-succes'),
    ('info', 'sur-info'),
    ('neutre', 'sur-neutre'),
    ('surface', 'discret'),
    ('surface-variante', 'discret'),

    ('bg', 'sur-surface'),
    ('bg', 'discret'),
    ('bg', 'link'),
    ('surface', 'link'),
    ('surface', 'primaire'),
    ('surface', 'positif'),
    ('surface', 'negatif'),
    ('surface', 'alerte'),
    ('surface', 'info'),
    ('surface-variante', 'primaire'),
    ('surface-variante', 'positif'),
    ('surface-variante', 'negatif'),
    ('surface-variante', 'alerte'),
    ('primary-soft', 'primaire'),
    ('hover', 'sur-surface'),
]

TRIPLETS = ('bg', 'text', 'link', 'primaire', 'erreur', 'attention', 'succes', 'info', 'neutre')

def _bloc(selecteur):
    """Documentation retirée de la version publique."""
    m = re.search(re.escape(selecteur) + r'\s*\{(.*?)\r?\n    \}', BASE, re.S)
    assert m, f'bloc introuvable : {selecteur}'
    return m.group(1)

def _roles(theme):
    bloc = _bloc(':root' if theme == 'clair' else '[data-theme="dark"]')
    return {k: _long(v) for k, v in re.findall(r'--gl-([a-z0-9-]+):\s*(#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3}))\s*;', bloc)}

def _long(hexa):
    return '#' + ''.join(c * 2 for c in hexa[1:]) if len(hexa) == 4 else hexa

def _lum(hexa):
    r, g, b = (int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5))
    lin = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)

def contraste(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)

def accepte(a, b):
    return contraste(a, b) >= SEUIL

def test_etalonnage_du_calcul():

    assert round(contraste('#777777', '#ffffff'), 2) == 4.48
    assert not accepte('#777777', '#ffffff')
    assert round(contraste('#767676', '#ffffff'), 2) == 4.54
    assert accepte('#767676', '#ffffff')
    assert round(contraste('#000000', '#ffffff'), 1) == 21.0

@pytest.mark.parametrize('theme', ['clair', 'sombre'])
@pytest.mark.parametrize('fond,texte', PAIRES)
def test_paire_de_roles_lisible(theme, fond, texte):
    roles = _roles(theme)
    assert fond in roles and texte in roles, f'rôle manquant dans le thème {theme} : {fond} / {texte}'
    c = contraste(roles[fond], roles[texte])
    assert c >= SEUIL, f'{theme} : {texte} {roles[texte]} sur {fond} {roles[fond]} = {c:.2f}:1 (< {SEUIL})'

@pytest.mark.parametrize('theme', ['clair', 'sombre'])
def test_attention_texte_fonce_dans_les_deux_themes(theme):
    r = _roles(theme)
    assert _lum(r['sur-attention']) < 0.1, 'le jaune doit porter un texte foncé'
    assert _lum(r['attention']) > 0.4

@pytest.mark.parametrize('theme', ['clair', 'sombre'])
@pytest.mark.parametrize('role', TRIPLETS)
def test_triplet_rgb_egal_a_son_role(theme, role):

    bloc = _bloc(':root' if theme == 'clair' else '[data-theme="dark"]')
    m = re.search(r'--gl-' + re.escape(role) + r'-rgb:\s*(\d+),\s*(\d+),\s*(\d+)\s*;', bloc)
    assert m, f'triplet manquant : --gl-{role}-rgb ({theme})'
    assert '#%02x%02x%02x' % tuple(int(x) for x in m.groups()) == _roles(theme)[role].lower()

def test_feuille_theme_d_sans_couleur_en_dur():

    css = (RACINE / 'static' / 'css' / 'theme_d.css').read_text(encoding='utf-8')
    sans_commentaires = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    assert not re.search(r'#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(', sans_commentaires)
    assert 'theme_d.css' in BASE and BASE.index('navigation_unifiee.css') < BASE.index('theme_d.css')

    assert 'url("../vendor/inter/4.1/InterVariable.woff2")' in css and 'http' not in sans_commentaires
    assert '"tnum" 1' in css

def test_theme_sombre_ecran_seulement_et_pastilles_imprimees_en_contour():

    assert re.search(r'@media screen \{\s*\[data-theme="dark"\] \{\s*color-scheme:dark;', BASE)
    css = (RACINE / 'static' / 'css' / 'theme_d.css').read_text(encoding='utf-8')
    impression = css[css.index('@media print'):]
    assert re.search(r'\.badge:not\(#gl-impression\)\s*\{[^}]*background: var\(--gl-surface\) !important', impression)

def test_anciens_roles_conserves():
    for theme in ('clair', 'sombre'):
        r = _roles(theme)
        for ancien in ('bg', 'surface', 'surface-2', 'text', 'border'):
            assert ancien in r

def test_pastilles_et_pied_de_tableau_utilisent_les_roles():

    prep = (RACINE / 'templates' / 'fiscal_preparation.html').read_text(encoding='utf-8')
    assert 'ui-status-yellow' in prep and 'fiscal-preparation-pastille-a-verifier' in prep
    css_yellow = re.search(r'\n    \.ui-status-yellow\s*\{([^}]*)\}', BASE).group(1)
    assert 'var(--gl-attention)' in css_yellow and 'var(--gl-sur-attention)' in css_yellow

    m = re.search(r'\[data-theme\][^{}]*\.ui-status-yellow[^{}]*\{([^}]*)\}', BASE)
    assert m and 'var(--gl-sur-attention)' in m.group(1)

    synth = (RACINE / 'templates' / 'fiscal_synthese.html').read_text(encoding='utf-8')
    assert re.search(r'<tfoot class="table-light', synth)
    sombre = re.search(r'\[data-theme="dark"\] tfoot\.table-light[^{}]*\{([^}]*)\}', BASE)
    assert sombre, 'règle centrale du thème sombre pour tfoot.table-light absente'
    assert 'var(--gl-surface-variante)' in sombre.group(1) and 'var(--gl-sur-surface-variante)' in sombre.group(1)
    assert '--bs-table-bg:var(--gl-surface-variante)' in sombre.group(1)

    assert re.search(r'\.table-light \.text-muted[^{}]*\{[^}]*var\(--gl-discret\)', BASE)
