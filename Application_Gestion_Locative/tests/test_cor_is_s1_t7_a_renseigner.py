"""Documentation retirée de la version publique."""
import ast
import re
from pathlib import Path

from services import liasse_is_ecran as E

RACINE = Path(__file__).resolve().parent.parent
FICHIERS_PY = ('db/fiscal/liasse/annexes_is.py', 'db/fiscal/liasse/liasse_is.py', 'services/liasse_is_ecran.py')

TOLERES = ('centimes entiers attendus (ou None = à servir)',)

def _textes_lus(chemin):
    """Documentation retirée de la version publique."""
    arbre = ast.parse((RACINE / chemin).read_text(encoding='utf-8'))
    docstrings = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            corps = noeud.body
            if corps and isinstance(corps[0], ast.Expr) and isinstance(corps[0].value, ast.Constant) and isinstance(corps[0].value.value, str):
                docstrings.add(id(corps[0].value))
    return [n.value for n in ast.walk(arbre) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings]

def test_aucun_a_servir_dans_les_textes_des_trois_fichiers_python():
    restes = [(chemin, t) for chemin in FICHIERS_PY for t in _textes_lus(chemin)
              if re.search(r'[àÀ] servir', t) and not any(ok in t for ok in TOLERES)]
    assert restes == []

def test_aucun_a_servir_dans_le_texte_visible_du_gabarit():
    html = (RACINE / 'templates/fiscal_2065.html').read_text(encoding='utf-8')
    sans_balises = re.sub(r'\{[{%#].*?[}%#]\}', '', html, flags=re.S)
    sans_balises = re.sub(r'<[^>]+>', '', sans_balises)
    assert not re.search(r'[àÀ] servir', sans_balises)

def test_phrases_de_l_ecran_mot_pour_mot():
    assert E.TEXTE_NON_MESURABLE == 'Effet non mesurable : des cases sont encore à renseigner.'
    assert E._phrase_non_comparees(1) == "1 case encore à renseigner n'est pas comparée."
    assert E._phrase_non_comparees(3) == '3 cases encore à renseigner ne sont pas comparées.'
    assert E.TEXTE_A_SERVIR == 'à renseigner'
    assert E.ETATS_CASE[E.A_SERVIR] == ('À renseigner', 'text-bg-warning')
    assert E.SOURCES_K4['absent'] == ('K4 à renseigner', 'text-bg-warning')

def test_cases_calculees_hors_saisie_meme_valeur_qu_avant_le_deplacement():
    """Documentation retirée de la version publique."""
    from db.fiscal.liasse import annexes_is
    for injectees, en_saisie in (((), set()), (('ZB', 'ZD', 'ØC'), {('ZB', 'N'), ('ZD', 'N')}), (['US'], {('US', 'N'), ('UW', 'N')}),
                                 (('A', 'B'), {('C', 'N')}), (('A', 'B'), {('A', 'N'), ('A', 'N-1'), ('B', 'N')})):
        ancien = set(injectees) - {case for case, _ in en_saisie}
        assert annexes_is.cases_calculees_hors_saisie(injectees, en_saisie) == ancien
    assert annexes_is.cases_calculees_hors_saisie(('ZB', 'ZD', 'ØC'), {('ZB', 'N'), ('ZD', 'N')}) == {'ØC'}

def test_noms_d_etat_internes_inchanges():
    assert E.A_SERVIR == 'a_servir' and E.SERVI == 'servi'
