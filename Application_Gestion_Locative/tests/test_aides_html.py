"""Documentation retirée de la version publique."""
import re
from pathlib import Path

import pytest

from tests import aides_html
from tests.test_mission_p5_a3_3b_import_ia import _blanchir

TEMPLATES = Path(__file__).resolve().parent.parent / 'templates'

PAGE_ORDINAIRE = (
    '<html><head><title>Page fictive</title>\n'
    '<script src="/static/app.js"></script>\n'
    '<script id="donnees" type="application/json">{"cle": "valeur"}</script>\n'
    '</head><body><p>Texte visible</p></body></html>'
)

PAGE_AVEC_STYLE_ET_COMMENTAIRE = (
    '<!DOCTYPE html>\n'
    '<html><head><style>p { color: red; }</style>\n'
    '<!-- note : <script>1</script> -->\n'
    '<script src="/static/a.js"></script></head>\n'
    '<body><p>Texte visible</p><script id="d" type="application/json">{"k": "v"}</script></body></html>'
)

def test_scripts_page_ordinaire_couples_attributs_et_texte():
    """Documentation retirée de la version publique."""
    assert aides_html.scripts(PAGE_ORDINAIRE) == [
        ({'src': '/static/app.js'}, ''),
        ({'id': 'donnees', 'type': 'application/json'}, '{"cle": "valeur"}'),
    ]

def test_scripts_attributs_sans_valeur_casse_et_balise_sans_attribut():
    """Documentation retirée de la version publique."""
    page = '<script defer src="/x.js"></script><SCRIPT SRC="/y.js">a=1</SCRIPT><script>b=2</script>'
    assert aides_html.scripts(page) == [
        ({'defer': None, 'src': '/x.js'}, ''),
        ({'src': '/y.js'}, 'a=1'),
        ({}, 'b=2'),
    ]

def test_scripts_filtres_des_sites_sans_attribut_et_sans_src_non_vides():
    """Documentation retirée de la version publique."""
    page = ('<script>un</script><script id="a">deux</script><script src="/s.js"></script>'
            '<script>   </script><script type="module">trois</script>')
    trouves = aides_html.scripts(page)
    assert [texte for attributs, texte in trouves if not attributs] == ['un', '   ']
    assert [texte for attributs, texte in trouves if 'src' not in attributs and texte.strip()] == [
        'un', 'deux', 'trois']

def test_scripts_balises_fermantes_que_l_ancienne_forme_manquait():
    """Documentation retirée de la version publique."""
    page = 'A<script>x=1</SCRIPT >B<script>y=2</script foo="bar">C'
    assert aides_html.scripts(page) == [({}, 'x=1'), ({}, 'y=2')]

def test_scripts_texte_contenant_des_balises_reste_entier():
    """Documentation retirée de la version publique."""
    page = '<p>avant</p><script>var a = "</div>"; var b = \'<b>\';</script><p>apres</p>'
    assert aides_html.scripts(page) == [({}, 'var a = "</div>"; var b = \'<b>\';')]

def test_scripts_page_sans_script_et_script_non_ferme():
    """Documentation retirée de la version publique."""
    assert aides_html.scripts('<html><body><p>Rien</p></body></html>') == []
    with pytest.raises(ValueError) as erreur:
        aides_html.scripts('<p>a</p><script>var x = 1;')
    assert str(erreur.value) == '<script> non fermé'

def test_sans_scripts_page_ordinaire_une_espace_par_script():
    """Documentation retirée de la version publique."""
    assert aides_html.sans_scripts(PAGE_ORDINAIRE) == (
        '<html><head><title>Page fictive</title>\n \n \n</head><body><p>Texte visible</p></body></html>')

def test_sans_scripts_balises_fermantes_que_l_ancienne_forme_manquait():
    """Documentation retirée de la version publique."""
    assert aides_html.sans_scripts('A<script>x=1</SCRIPT >B<script>y=2</script foo="bar">C') == 'A B C'

def test_sans_scripts_texte_contenant_des_balises_retire_entier_sans_couper_la_page():
    """Documentation retirée de la version publique."""
    page = '<p>avant</p><script>var a = "</div>"; var b = \'<b>\';</script><p>apres</p>'
    assert aides_html.sans_scripts(page) == '<p>avant</p> <p>apres</p>'

def test_sans_scripts_page_sans_script_revient_identique_et_script_non_ferme_leve():
    """Documentation retirée de la version publique."""
    page = '<html>\n<body class="x">\r\n<p>Un &amp; deux &#233; &lt;b&gt;</p>\n<!-- note -->\n</body></html>'
    assert aides_html.sans_scripts(page) == page
    with pytest.raises(ValueError) as erreur:
        aides_html.sans_scripts('<p>a</p><SCRIPT>var x = 1;')
    assert str(erreur.value) == '<script> non fermé'

def test_sans_elements_script_style_et_commentaires_comme_l_ancienne_forme():
    """Documentation retirée de la version publique."""
    attendu = '<!DOCTYPE html>\n<html><head> \n \n </head>\n<body><p>Texte visible</p> </body></html>'
    assert aides_html.sans_elements(PAGE_AVEC_STYLE_ET_COMMENTAIRE, ('script', 'style'), commentaires=True) == attendu

def test_sans_elements_style_en_majuscules_et_commentaire_contenant_un_script():
    """Documentation retirée de la version publique."""
    page = 'a<STYLE>b { }</STYLE>c<!-- <script>x</script> -->d'
    assert aides_html.sans_elements(page, ('script', 'style'), commentaires=True) == 'a c d'
    assert aides_html.sans_elements(page, ('style',)) == 'a c<!-- <script>x</script> -->d'

def test_sans_elements_remplacement_de_meme_longueur_garde_les_positions():
    """Documentation retirée de la version publique."""
    page = PAGE_AVEC_STYLE_ET_COMMENTAIRE
    blanchie = aides_html.sans_elements(page, ('script', 'style'), commentaires=True,
                                        remplacement=lambda bloc: ' ' * len(bloc))
    assert len(blanchie) == len(page)
    assert blanchie.index('Texte visible') == page.index('Texte visible')
    assert '<script' not in blanchie and '<style' not in blanchie and '<!--' not in blanchie

def test_sans_elements_remplacement_vide_retire_sans_rien_mettre():
    """Documentation retirée de la version publique."""
    assert aides_html.sans_elements(PAGE_ORDINAIRE, remplacement=lambda bloc: '') == (
        '<html><head><title>Page fictive</title>\n\n\n</head><body><p>Texte visible</p></body></html>')

def test_sans_elements_balise_non_admise_et_style_non_ferme_levent():
    """Documentation retirée de la version publique."""
    with pytest.raises(ValueError):
        aides_html.sans_elements('<div>a</div>', ('div',))
    with pytest.raises(ValueError) as erreur:
        aides_html.sans_elements('<p>a</p><style>p { color: red; }', ('style',))
    assert str(erreur.value) == '<style> non fermé'

def _est_caractere_de_mot(texte, position):
    return position < len(texte) and (texte[position].isalnum() or texte[position] == '_')

def _blanchir_entre(contenu, ouvrant, fermant, limite_de_mot=False):
    """Documentation retirée de la version publique."""
    morceaux = []
    curseur = 0
    while True:
        debut = contenu.find(ouvrant, curseur)
        while debut >= 0 and limite_de_mot and _est_caractere_de_mot(contenu, debut + len(ouvrant)):
            debut = contenu.find(ouvrant, debut + 1)
        if debut < 0:
            break
        fin = contenu.find(fermant, debut + len(ouvrant))
        if fin < 0:
            break
        fin += len(fermant)
        morceaux.append(contenu[curseur:debut])
        morceaux.append(' ' * (fin - debut))
        curseur = fin
    morceaux.append(contenu[curseur:])
    return ''.join(morceaux)

def _blanchir_ancienne_forme(contenu):
    """Documentation retirée de la version publique."""
    contenu = re.sub(r'\{#.*?#\}', lambda m: ' ' * len(m.group(0)), contenu, flags=re.S)
    contenu = _blanchir_entre(contenu, '<!--', '-->')
    return _blanchir_entre(contenu, '<script', '</script>', limite_de_mot=True)

def test_blanchir_parite_sur_un_exemple_ecrit_a_la_main():
    """Documentation retirée de la version publique."""
    contenu = '{# j #}<p>a</p><!-- c --><script>x</script><p>b</p>'
    attendu = ' ' * 7 + '<p>a</p>' + ' ' * 10 + ' ' * 18 + '<p>b</p>'
    assert _blanchir(contenu) == attendu
    assert _blanchir_ancienne_forme(contenu) == attendu

@pytest.mark.parametrize('gabarit', ['biens_form.html', 'locataires_form.html'])
def test_blanchir_parite_sur_chaque_gabarit_lu_par_le_test(gabarit):
    """Documentation retirée de la version publique."""
    contenu = (TEMPLATES / gabarit).read_text(encoding='utf-8')
    nouvelle = _blanchir(contenu)
    assert len(nouvelle) == len(contenu)
    assert nouvelle == _blanchir_ancienne_forme(contenu)
