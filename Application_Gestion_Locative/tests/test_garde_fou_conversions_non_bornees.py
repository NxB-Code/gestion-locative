"""Documentation retirée de la version publique."""
import ast
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent

DOSSIERS_EXCLUS = {"tests", "__pycache__", "venv", ".venv", "node_modules", ".git"}

SOURCES_REQUETE = {"args", "form", "values", "view_args", "json"}

PLANCHERS_FICHIERS = {
    "RACINE": 7,
    "routes": 20,
    "routes/locatif": 7,
    "db": 20,
    "db/fiscal": 10,
    "services": 35,
}
PLANCHER_GLOBAL = 140

TOLERES = {}

def _alias_de_request(arbre):
    """Documentation retirée de la version publique."""
    noms = {"request"}
    for n in ast.walk(arbre):
        if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "flask":
            for a in n.names:
                if a.name == "request":
                    noms.add(a.asname or a.name)
    return noms

def _vient_de_la_requete(noeud, noms_request):
    """Documentation retirée de la version publique."""
    for sous in ast.walk(noeud):
        if isinstance(sous, ast.Attribute) and sous.attr in SOURCES_REQUETE:
            cible = sous.value
            if isinstance(cible, ast.Name) and cible.id in noms_request:
                return True
            if isinstance(cible, ast.Attribute) and cible.attr == "request":
                return True
    return False

def _noms_de_cible(cible):
    """Documentation retirée de la version publique."""
    if isinstance(cible, ast.Name):
        return [cible.id]
    if isinstance(cible, ast.Starred):
        return _noms_de_cible(cible.value)
    if isinstance(cible, (ast.Tuple, ast.List)):
        noms = []
        for element in cible.elts:
            noms.extend(_noms_de_cible(element))
        return noms
    return []

def _liaisons(fonction):
    """Documentation retirée de la version publique."""
    for n in ast.walk(fonction):
        if isinstance(n, ast.Assign):
            yield n.targets, n.value
        elif isinstance(n, ast.AugAssign):
            yield [n.target], n.value
        elif isinstance(n, ast.AnnAssign) and n.value is not None:
            yield [n.target], n.value
        elif isinstance(n, ast.For):
            yield [n.target], n.iter
        elif isinstance(n, ast.comprehension):
            yield [n.target], n.iter
        elif isinstance(n, ast.withitem) and n.optional_vars is not None:
            yield [n.optional_vars], n.context_expr

def _porte_souillure(expr, souillees):
    """Documentation retirée de la version publique."""
    pile = [expr]
    while pile:
        n = pile.pop()
        if isinstance(n, ast.Name) and n.id in souillees:
            return True
        if isinstance(n, ast.Call):
            pile.append(n.func)
            continue
        pile.extend(ast.iter_child_nodes(n))
    return False

def _analyser_fonction(fonction, noms_request):
    """Documentation retirée de la version publique."""

    proteges = set()
    for n in ast.walk(fonction):
        if isinstance(n, ast.Try):
            for bloc in n.body:
                for s in ast.walk(bloc):
                    proteges.add(id(s))

    souillees = set()
    change = True
    while change:
        change = False
        for cibles, valeur in _liaisons(fonction):
            if valeur is None:
                continue
            if not (_vient_de_la_requete(valeur, noms_request)
                    or _porte_souillure(valeur, souillees)):
                continue
            for cible in cibles:
                for nom in _noms_de_cible(cible):
                    if nom not in souillees:
                        souillees.add(nom)
                        change = True

    trouves = []
    for n in ast.walk(fonction):
        if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                and n.func.id in ("int", "float") and n.args):
            continue
        arg = n.args[0]
        direct = _vient_de_la_requete(arg, noms_request)
        via = any(isinstance(s, ast.Name) and s.id in souillees
                  for s in ast.walk(arg))
        if (direct or via) and id(n) not in proteges:
            trouves.append({
                "ligne": n.lineno,
                "colonne": n.col_offset,
                "fonction": fonction.name,
                "forme": "direct" if direct else "via variable",
            })
    return trouves

def _famille(chemin_relatif):
    """Documentation retirée de la version publique."""
    parties = chemin_relatif.split("/")
    if len(parties) == 1:
        return "RACINE"
    if len(parties) >= 3:
        return "/".join(parties[:2])
    return parties[0]

def scanner(racine):
    """Documentation retirée de la version publique."""
    racine = Path(racine)
    trouves, illisibles, par_famille = [], [], {}
    nb_fichiers = 0

    for chemin in sorted(racine.rglob("*.py")):
        rel = chemin.relative_to(racine).as_posix()
        if any(part in DOSSIERS_EXCLUS for part in chemin.relative_to(racine).parts):
            continue

        try:
            texte = chemin.read_text(encoding="utf-8-sig")
            arbre = ast.parse(texte, filename=str(chemin))
        except (SyntaxError, UnicodeDecodeError, OSError) as exc:
            illisibles.append(f"{rel}: {type(exc).__name__}: {exc}")
            continue

        nb_fichiers += 1
        famille = _famille(rel)
        par_famille[famille] = par_famille.get(famille, 0) + 1

        noms_request = _alias_de_request(arbre)

        vus = set()
        for fonction in ast.walk(arbre):
            if not isinstance(fonction, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for t in _analyser_fonction(fonction, noms_request):
                cle = (t["ligne"], t["colonne"])
                if cle in vus:
                    continue
                vus.add(cle)
                t["fichier"] = rel
                trouves.append(t)

    return {
        "trouves": trouves,
        "illisibles": illisibles,
        "nb_fichiers": nb_fichiers,
        "par_famille": par_famille,
    }

def test_aucune_conversion_non_bornee_sur_entree_utilisateur():
    """Documentation retirée de la version publique."""
    resultat = scanner(RACINE)
    violations = [
        t for t in resultat["trouves"]
        if f"{t['fichier']}::{t['fonction']}" not in TOLERES
    ]
    if violations:
        lignes = "\n".join(
            f"  {t['fichier']}:{t['ligne']}  {t['fonction']}()  [{t['forme']}]"
            for t in sorted(violations, key=lambda t: (t["fichier"], t["ligne"]))
        )
        assert False, (
            "Conversion(s) numerique(s) non bornee(s) sur une entree "
            f"utilisateur -- {len(violations)} site(s) :\n{lignes}\n\n"
            "Chacune est une erreur 500 des qu'un utilisateur saisit autre "
            "chose qu'un nombre.\n"
            "Corriger avec helpers.safe_int / helpers.safe_float, en "
            "choisissant le repli SUR MESURE (lire le docstring de safe_int : "
            "son defaut est rendu tel quel, sans conversion).\n"
            "Si une conversion est legitimement non bornee, l'inscrire dans "
            "TOLERES (clef 'fichier.py::fonction') avec sa justification."
        )

ECHANTILLON_FAUTIF = '''
from flask import request

def vue_directe():
    return int(request.args.get("page", 1))

def vue_via_variable():
    brut = request.form.get("annee")
    return int(brut)
'''

ECHANTILLON_SAIN = '''
from flask import request
from helpers import safe_int

def vue_bornee():
    return safe_int(request.args.get("page"), 1)

def vue_protegee():
    try:
        return int(request.args.get("page", 1))
    except (TypeError, ValueError):
        return 1

def conversion_sans_rapport():
    return int("42")
'''

def _ecrire_echantillon(dossier, nom, contenu):
    (dossier / "routes").mkdir(exist_ok=True)
    (dossier / "routes" / nom).write_text(contenu, encoding="utf-8")

def test_anti_vacuite_1_le_detecteur_detecte_vraiment(tmp_path):
    """Documentation retirée de la version publique."""
    _ecrire_echantillon(tmp_path, "fautif.py", ECHANTILLON_FAUTIF)
    resultat = scanner(tmp_path)
    formes = {(t["fonction"], t["forme"]) for t in resultat["trouves"]}
    assert ("vue_directe", "direct") in formes, (
        f"forme directe non detectee ; trouve : {resultat['trouves']}")
    assert ("vue_via_variable", "via variable") in formes, (
        "forme 'via variable' non detectee -- c'est precisement celle qui "
        f"cachait 8 sites sur 14 au premier scan ; trouve : {resultat['trouves']}")

def test_anti_vacuite_1bis_le_detecteur_ne_crie_pas_a_tort(tmp_path):
    """Documentation retirée de la version publique."""
    _ecrire_echantillon(tmp_path, "sain.py", ECHANTILLON_SAIN)
    resultat = scanner(tmp_path)
    assert resultat["trouves"] == [], (
        "faux positifs sur du code correctement borne : "
        f"{resultat['trouves']}")

FORMES_DETOURNEES = {
    "alias local en deux temps": """
from flask import request
def v():
    brut = request.args.get("p")
    autre = brut
    return int(autre)
""",
    "import sous alias": """
from flask import request as req
def v():
    return int(req.args.get("p", 1))
""",
    "comprehension de liste": """
from flask import request
def v():
    return [int(x) for x in request.args.getlist("p")]
""",
    "deballage de tuple": """
from flask import request
def v():
    a, b = request.args.get("p"), request.args.get("q")
    return int(a) + int(b)
""",
    "affectation augmentee": """
from flask import request
def v():
    brut = ""
    brut += request.args.get("p", "")
    return int(brut)
""",
    "boucle for sur une valeur de requete": """
from flask import request
def v():
    total = 0
    for x in request.args.getlist("p"):
        total += int(x)
    return total
""",
}

def test_anti_vacuite_1quater_les_formes_detournees_sont_attrapees(tmp_path):
    """Documentation retirée de la version publique."""
    echappees = []
    for intitule, source in sorted(FORMES_DETOURNEES.items()):
        dossier = tmp_path / intitule.replace(" ", "_")
        dossier.mkdir()
        _ecrire_echantillon(dossier, "m.py", source)
        if not scanner(dossier)["trouves"]:
            echappees.append(intitule)
    assert not echappees, (
        "Formes de conversion non bornee qui echappent au detecteur :\n  "
        + "\n  ".join(echappees)
        + "\n\nSoit corriger le scanner, soit inscrire la forme dans la "
          "rubrique « CE QUE CE GARDE-FOU NE COUVRE PAS » du docstring."
    )

def test_anti_vacuite_1ter_un_bom_utf8_ne_fait_pas_sauter_un_fichier(tmp_path):
    """Documentation retirée de la version publique."""

    _ecrire_echantillon(tmp_path, "avec_bom.py", "\ufeff" + ECHANTILLON_FAUTIF)
    resultat = scanner(tmp_path)
    assert resultat["illisibles"] == [], (
        f"fichier a BOM declare illisible : {resultat['illisibles']}")
    assert resultat["trouves"], (
        "le fichier a BOM a ete saute au lieu d'etre analyse")

def test_anti_vacuite_2_le_perimetre_a_rendu_de_la_matiere():
    """Documentation retirée de la version publique."""
    resultat = scanner(RACINE)

    assert resultat["illisibles"] == [], (
        "des fichiers n'ont pas pu etre analysees -- le verrou ne couvre donc "
        f"pas tout le depot :\n  " + "\n  ".join(resultat["illisibles"]))

    assert resultat["nb_fichiers"] >= PLANCHER_GLOBAL, (
        f"{resultat['nb_fichiers']} fichiers scannes, plancher global "
        f"{PLANCHER_GLOBAL} : le perimetre s'est effondre.")

    manquantes = {
        famille: (resultat["par_famille"].get(famille, 0), plancher)
        for famille, plancher in PLANCHERS_FICHIERS.items()
        if resultat["par_famille"].get(famille, 0) < plancher
    }
    assert not manquantes, (
        "Plancher par famille non tenu (un plancher GLOBAL seul serait tenu "
        "par le plus gros contributeur et masquerait ceci) :\n  "
        + "\n  ".join(f"{f}: {vu} fichiers, plancher {p}"
                      for f, (vu, p) in sorted(manquantes.items()))
    )
