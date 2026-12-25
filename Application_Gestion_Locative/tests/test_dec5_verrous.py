"""Documentation retirée de la version publique."""
import ast
import dataclasses
from pathlib import Path

import pytest

from db.fiscal.liasse.declaration_2065 import EntreesAssemblage

RACINE = Path(__file__).resolve().parent.parent
NOM_CHAMP = 'valeurs_deposees'
OCTETS = NOM_CHAMP.encode('ascii')
COEUR = 'db/fiscal/liasse/declaration_2065.py'
CLASSE = 'EntreesAssemblage'
RANG_MAX = [champ.name for champ in dataclasses.fields(EntreesAssemblage)].index(NOM_CHAMP)

def fichiers_de_production(racine=RACINE):
    """Documentation retirée de la version publique."""
    sortie = []
    for chemin in sorted(Path(racine).rglob('*.py')):
        relatif = chemin.relative_to(racine)
        if relatif.parts[0] == 'tests' or any(p.startswith('.') or p in ('__pycache__', 'venv', 'site-packages')
                                              for p in relatif.parts):
            continue
        sortie.append(chemin)
    return sortie

def fichiers_qui_citent_le_nom(racine=RACINE):
    """Documentation retirée de la version publique."""
    return sorted(chemin.relative_to(racine).as_posix() for chemin in fichiers_de_production(racine)
                  if OCTETS in chemin.read_bytes())

def appels_inadmissibles(source, rang_max=RANG_MAX):
    """Documentation retirée de la version publique."""
    fautes = []
    for noeud in ast.walk(ast.parse(source)):
        if not isinstance(noeud, ast.Call):
            continue
        fonction = noeud.func
        nom = fonction.id if isinstance(fonction, ast.Name) else fonction.attr if isinstance(fonction, ast.Attribute) else None
        if nom != CLASSE:
            continue
        if any(isinstance(a, ast.Starred) for a in noeud.args):
            fautes.append((noeud.lineno, 'argument étoilé'))
        if any(k.arg is None for k in noeud.keywords):
            fautes.append((noeud.lineno, 'dépliage **'))
        if len(noeud.args) > rang_max:
            fautes.append((noeud.lineno, f'{len(noeud.args)} arguments par position pour {rang_max} champs avant le champ gardé'))
    return fautes

def nombre_d_appels(source):
    return sum(1 for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Call)
               and (getattr(n.func, 'id', None) == CLASSE or getattr(n.func, 'attr', None) == CLASSE))

def test_le_nom_du_champ_n_est_cite_que_par_le_coeur_de_la_2065():
    assert fichiers_qui_citent_le_nom() == [COEUR]

def test_le_balayage_voit_la_production_et_le_coeur_cite_bien_le_nom():
    fichiers = fichiers_de_production()
    relatifs = {f.relative_to(RACINE).as_posix() for f in fichiers}
    assert len(fichiers) > 100 and COEUR in relatifs and 'db/fiscal/d2065_balance.py' in relatifs
    assert not any(r.startswith('tests/') for r in relatifs)
    assert OCTETS in (RACINE / COEUR).read_bytes()

@pytest.mark.parametrize('texte', [
    'x = EntreesAssemblage(a, valeurs_deposees={})',
    'x = f(**{"valeurs_deposees": {}})',
    'setattr(x, "valeurs_deposees", {})',
    'x = replace(y, valeurs_deposees=None)',
    '# valeurs_deposees dans un commentaire',
    '"""valeurs_deposees dans une docstring"""',
])
def test_la_recherche_d_octets_voit_toutes_les_formes_de_citation(tmp_path, texte):
    (tmp_path / 'db').mkdir()
    (tmp_path / 'db' / 'propre.py').write_text('x = 1\n', encoding='utf-8')
    (tmp_path / 'db' / 'fautif.py').write_text(texte + '\n', encoding='utf-8')
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_x.py').write_text(texte + '\n', encoding='utf-8')
    (tmp_path / '.cache').mkdir()
    (tmp_path / '.cache' / 'cache.py').write_text(texte + '\n', encoding='utf-8')
    assert fichiers_qui_citent_le_nom(tmp_path) == ['db/fautif.py']

def test_un_nom_coupe_en_deux_chaines_echappe_a_la_partie_1_mais_pas_au_depliage():
    source = 'x = EntreesAssemblage(a, **{"valeurs_" "deposees": {}})\n'
    assert OCTETS not in source.encode('ascii')
    assert appels_inadmissibles(source) == [(1, 'dépliage **')]

def positionnels(nombre):
    return ', '.join(f'p{i}' for i in range(nombre))

def test_le_rang_du_champ_est_lu_dans_la_classe_sans_aucun_rang_en_dur():
    noms = [c.name for c in dataclasses.fields(EntreesAssemblage)]
    assert noms[RANG_MAX] == NOM_CHAMP and NOM_CHAMP not in noms[:RANG_MAX]
    assert RANG_MAX >= 1 and len(noms) > RANG_MAX

@pytest.mark.parametrize('source,attendu', [
    ('EntreesAssemblage(a, b, c, capital_libere=e)', []),
    ('EntreesAssemblage(*[a, b])', [(1, 'argument étoilé')]),
    ('EntreesAssemblage(a, *autres)', [(1, 'argument étoilé')]),
    ('EntreesAssemblage(a, **options)', [(1, 'dépliage **')]),
    ('M.EntreesAssemblage(a, **options)', [(1, 'dépliage **')]),
    ('EntreesAssemblage(a, b, c)', []),
    ('EntreesAssemblage(a, b, c, d)', [(1, '4 arguments par position pour 3 champs avant le champ gardé')]),
    ('x = autre(a, b, c, d, e, f, g, h, i, j, k)', []),
    ('EntreesAssemblage(a, b, c, d, valeurs_deposees=1)', [(1, '4 arguments par position pour 3 champs avant le champ gardé')]),
])
def test_detecteur_d_appels_inadmissibles(source, attendu):
    assert appels_inadmissibles(source, rang_max=3) == attendu

def test_le_detecteur_suit_le_rang_lu_dans_la_classe():
    """Documentation retirée de la version publique."""
    assert appels_inadmissibles(f'EntreesAssemblage({positionnels(RANG_MAX)})') == []
    assert appels_inadmissibles(f'EntreesAssemblage({positionnels(RANG_MAX + 1)})') == [
        (1, f'{RANG_MAX + 1} arguments par position pour {RANG_MAX} champs avant le champ gardé')]
    assert appels_inadmissibles(f'EntreesAssemblage({positionnels(RANG_MAX)}, {NOM_CHAMP}=1)') == []

@pytest.mark.filterwarnings('ignore::SyntaxWarning')
def test_aucun_appel_de_production_n_alimente_le_second_decideur():
    appels, fautes = 0, {}
    for chemin in fichiers_de_production():
        try:
            source = chemin.read_text(encoding='utf-8-sig')
            ast.parse(source)
        except (SyntaxError, UnicodeDecodeError) as erreur:
            fautes[chemin.relative_to(RACINE).as_posix()] = f'illisible : {erreur}'
            continue
        appels += nombre_d_appels(source)
        trouvees = appels_inadmissibles(source)
        if trouvees:
            fautes[chemin.relative_to(RACINE).as_posix()] = trouvees
    assert fautes == {}
    assert appels >= 1

def test_le_seul_appel_de_production_passe_au_plus_le_rang_du_champ_par_position():
    source = (RACINE / 'db' / 'fiscal' / 'd2065_balance.py').read_text(encoding='utf-8')
    appels = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Call) and getattr(n.func, 'attr', None) == CLASSE]
    assert len(appels) == 1 and 1 <= len(appels[0].args) <= RANG_MAX
    assert all(k.arg is not None and k.arg != NOM_CHAMP for a in appels for k in a.keywords)

def test_le_champ_existe_avec_le_defaut_none_et_la_classe_est_figee():
    champ = next(c for c in dataclasses.fields(EntreesAssemblage) if c.name == NOM_CHAMP)
    assert champ.default is None
    assert EntreesAssemblage.__dataclass_params__.frozen
