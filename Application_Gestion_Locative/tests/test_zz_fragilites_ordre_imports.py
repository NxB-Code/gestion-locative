"""Documentation retirée de la version publique."""

from __future__ import annotations

import ast
import importlib
import os
import re

_RACINE_APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_DOSSIERS_APPLICATIFS = ("routes", "services", "db")
_CIBLES_URL_FOR = _DOSSIERS_APPLICATIFS

_CIBLES_ENDPOINTS_DONNEE = _CIBLES_URL_FOR

_FICHIERS_ENDPOINT_VIDE_LEGITIME = frozenset({"taches_a_faire.py"})

_ENDPOINTS_APP_SANS_BLUEPRINT = frozenset({"verifier_document", "static"})

_ENCODAGE_SOURCE = "utf-8-sig"

_FORME_ENDPOINT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)?")

def _ressemble_a_une_url(valeur):
    """Documentation retirée de la version publique."""
    return "://" in valeur or valeur.startswith("/")

def _arbre(chemin):
    with open(chemin, encoding=_ENCODAGE_SOURCE) as f:
        return ast.parse(f.read(), filename=chemin)

def _classer_endpoint(bare, qualifies, chemin, valeur, lineno, forme):
    """Documentation retirée de la version publique."""
    site = f"{os.path.relpath(chemin, _RACINE_APP)}:{lineno}"
    if not valeur:

        if os.path.basename(chemin) not in _FICHIERS_ENDPOINT_VIDE_LEGITIME:
            bare.append((site, "<chaîne vide>", forme))
        return
    if _ressemble_a_une_url(valeur):
        return
    if "." in valeur or valeur in _ENDPOINTS_APP_SANS_BLUEPRINT:
        qualifies.append((site, valeur, forme))
    else:
        bare.append((site, valeur, forme))

def _endpoints_passes_en_argument():
    """Documentation retirée de la version publique."""
    positions, arbres = {}, {}
    for chemin in _fichiers_python_applicatifs(_CIBLES_ENDPOINTS_DONNEE):
        arbre = _arbre(chemin)
        arbres[chemin] = arbre
        for noeud in ast.walk(arbre):
            if isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)):
                noms = [a.arg for a in noeud.args.args]
                if "endpoint" in noms:
                    positions[noeud.name] = noms.index("endpoint")

    bare, qualifies = [], []
    for chemin, arbre in arbres.items():
        for noeud in ast.walk(arbre):
            if not isinstance(noeud, ast.Call):
                continue
            fn = noeud.func
            nom = (
                fn.id if isinstance(fn, ast.Name)
                else fn.attr if isinstance(fn, ast.Attribute)
                else None
            )
            if nom not in positions:
                continue
            valeur = None
            for kw in noeud.keywords:
                if kw.arg == "endpoint":
                    valeur = kw.value
            if valeur is None and len(noeud.args) > positions[nom]:
                valeur = noeud.args[positions[nom]]

            if isinstance(valeur, ast.Constant) and isinstance(valeur.value, str):
                _classer_endpoint(
                    bare, qualifies, chemin, valeur.value, valeur.lineno, "argument"
                )
    return bare, qualifies

def test_aucun_endpoint_bare_passe_en_argument():
    """Documentation retirée de la version publique."""
    bare, qualifies = _endpoints_passes_en_argument()

    assert not bare, (
        f"endpoint(s) bare passé(s) en argument : {bare}. Ils sont stockés puis "
        "résolus ailleurs (routes/dashboard.py pour la recherche globale), donc "
        "invisibles aux scans des arguments littéraux et des dicts. Qualifier "
        "(`blueprint.endpoint`). Attention, la résolution passe aujourd'hui par "
        "`_url_for_recherche`, qui réimplémente un repli par blueprint et "
        "masquerait le problème : un bare y « marche » encore, mais par accident."
    )

    par_fichier = {}
    for site, _endpoint, _forme in qualifies:
        fichier = site.split(":")[0]
        par_fichier[fichier] = par_fichier.get(fichier, 0) + 1
    recherche = sum(n for f, n in par_fichier.items() if f.endswith("recherche.py"))

    assert len(qualifies) >= 25, (
        f"seules {len(qualifies)} valeurs `endpoint` passées en argument ont été "
        f"trouvées (réparties : {par_fichier}) : le scan ne reconnaît probablement "
        "plus la signature des fonctions qui reçoivent un endpoint, et ne "
        "surveille donc plus rien."
    )
    assert recherche >= 9, (
        f"seules {recherche} valeurs `endpoint` trouvées dans db/recherche.py "
        "(9 mesurées le 26/07) : c'est le producteur des items de la recherche "
        "globale, et la raison d'être de ce verrou. Si ses appels ont changé de "
        "forme, la surveillance est perdue sans que le plancher global bouge."
    )

def _reassignations_de_url_for(arbre):
    """Documentation retirée de la version publique."""
    trouves = []
    for noeud in ast.walk(arbre):
        cibles = []
        if isinstance(noeud, ast.Assign):
            cibles = noeud.targets
        elif isinstance(noeud, (ast.AnnAssign, ast.AugAssign)):
            cibles = [noeud.target]
        for cible in cibles:
            if isinstance(cible, ast.Attribute) and cible.attr == "url_for":
                trouves.append((noeud.lineno, "affectation d'attribut"))
            elif (
                isinstance(cible, ast.Subscript)
                and isinstance(cible.slice, ast.Constant)
                and cible.slice.value == "url_for"
                and isinstance(cible.value, ast.Attribute)
                and cible.value.attr == "__dict__"
            ):
                trouves.append((noeud.lineno, "écriture dans __dict__"))
        if (
            isinstance(noeud, ast.Call)
            and isinstance(noeud.func, ast.Name)
            and noeud.func.id == "setattr"
            and len(noeud.args) >= 2
            and isinstance(noeud.args[1], ast.Constant)
            and noeud.args[1].value == "url_for"
        ):
            trouves.append((noeud.lineno, "setattr"))
    return trouves

def test_conftest_porte_la_garde_ordre_centralisee():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(_RACINE_APP, "tests", "conftest.py")
    fonction = next(
        (
            n for n in _arbre(chemin).body
            if isinstance(n, ast.FunctionDef) and n.name == "pytest_configure"
        ),
        None,
    )
    assert fonction is not None, "conftest.py ne définit plus pytest_configure"

    importe = any(
        isinstance(n, ast.Import)
        and any(alias.name == "services.taches_a_faire" for alias in n.names)
        for n in ast.walk(fonction)
    )
    assert importe, (
        "la garde d'ordre centralisée a disparu de conftest.pytest_configure : "
        "`import services.taches_a_faire` doit y rester, sinon la première "
        "importation du module peut de nouveau survenir pendant un monkeypatch "
        "et capturer une factice définitivement (cf. docstring de ce fichier)"
    )

def _dependances_liees_par_valeur():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(_RACINE_APP, "services", "taches_a_faire.py")
    liees = []

    for noeud in _arbre(chemin).body:
        if not isinstance(noeud, ast.ImportFrom):
            continue
        module = noeud.module or ""
        if noeud.level:

            base = "services" if noeud.level == 1 else ""
            module = f"{base}.{module}" if (base and module) else (base or module)
        if not module or module.split(".")[0] not in ("services", "db"):
            continue
        for alias in noeud.names:
            liees.append((module, alias.name, alias.asname or alias.name))
    return liees

def test_aucune_dependance_par_valeur_de_taches_a_faire_n_est_une_factice():
    """Documentation retirée de la version publique."""
    import services.taches_a_faire as taches

    liees = _dependances_liees_par_valeur()

    assert len(liees) >= 9, (
        f"seulement {len(liees)} dépendance(s) liée(s) par valeur détectée(s) "
        f"dans services/taches_a_faire.py ({liees}). Deux lectures possibles : "
        "(a) le scan ne trouve plus les imports — vérifier le chemin ; (b) le "
        "module a été converti aux imports par MODULE (`import services.a_traiter` "
        "puis appel qualifié), ce qui SUPPRIME la fragilité d'ordre à la racine. "
        "Dans le cas (b) ce canari ET la garde de conftest.pytest_configure "
        "deviennent inutiles et doivent être retirés ensemble, délibérément."
    )

    for module_source, nom_source, nom_local in liees:
        reel = getattr(importlib.import_module(module_source), nom_source)
        lie = getattr(taches, nom_local)
        assert lie is reel, (
            f"`services.taches_a_faire.{nom_local}` n'est plus l'objet réel de "
            f"`{module_source}.{nom_source}` : une factice a été capturée par "
            "valeur pendant un monkeypatch d'un test antérieur de ce process "
            "(fragilité d'ordre 1). Vérifier que la garde de "
            "conftest.pytest_configure est bien en place."
        )

def _fichiers_python_applicatifs(cibles=_CIBLES_URL_FOR):
    """Documentation retirée de la version publique."""
    for nom in sorted(os.listdir(_RACINE_APP)):
        if nom.endswith(".py") and os.path.isfile(os.path.join(_RACINE_APP, nom)):
            yield os.path.join(_RACINE_APP, nom)
    for cible in cibles:
        chemin = os.path.join(_RACINE_APP, cible)
        if os.path.isfile(chemin):
            yield chemin
            continue
        for base, _dirs, noms in os.walk(chemin):
            if "__pycache__" in base:
                continue
            for nom in sorted(noms):
                if nom.endswith(".py"):
                    yield os.path.join(base, nom)

def _appels_url_for():
    """Documentation retirée de la version publique."""
    bare, qualifies, dynamiques = [], [], []
    for chemin in _fichiers_python_applicatifs():
        for noeud in ast.walk(_arbre(chemin)):
            if not isinstance(noeud, ast.Call):
                continue
            fn = noeud.func
            appele = (
                fn.id if isinstance(fn, ast.Name)
                else fn.attr if isinstance(fn, ast.Attribute)
                else None
            )
            if appele != "url_for":
                continue
            site = f"{os.path.relpath(chemin, _RACINE_APP)}:{noeud.lineno}"
            premier = noeud.args[0] if noeud.args else None
            if not isinstance(premier, ast.Constant) or not isinstance(premier.value, str):
                dynamiques.append((site, "<endpoint dynamique>"))
            elif "." in premier.value or premier.value in _ENDPOINTS_APP_SANS_BLUEPRINT:

                qualifies.append((site, premier.value))
            else:
                bare.append((site, premier.value))
    return bare, qualifies, dynamiques

def test_aucun_endpoint_url_for_bare_en_argument_litteral():
    """Documentation retirée de la version publique."""
    bare, qualifies, dynamiques = _appels_url_for()

    assert not bare, (
        "endpoint(s) `url_for` bare (sans préfixe de blueprint) réintroduit(s) "
        f"en argument littéral dans du Python applicatif : {bare}. Qualifier "
        "l'endpoint (`blueprint.endpoint`) ou le rendre relatif (`.endpoint`). "
        "Les templates, eux, restent libres : le shim y est posé via "
        "app.jinja_env.globals."
    )

    assert len(qualifies) >= 300, (
        f"seuls {len(qualifies)} appels url_for à endpoint littéral ont été "
        "trouvés : le scan ne couvre probablement plus le code applicatif "
        f"(cibles {_CIBLES_URL_FOR}, racine {_RACINE_APP})"
    )

    assert len(dynamiques) >= 10, (
        f"seuls {len(dynamiques)} appels `url_for` à endpoint dynamique "
        f"détectés ({dynamiques}) : le scan ne reconnaît probablement plus ces "
        "sites. Ce sont les appels qu'AUCUN contrôle statique ne peut classer ; "
        "chacun doit rester couvert soit par un try/except, soit par une "
        "provenance qualifiée vérifiée à la main."
    )

def _endpoints_transportes_en_donnee():
    """Documentation retirée de la version publique."""
    bare, qualifies = [], []

    def classer(chemin, valeur, lineno, forme):
        _classer_endpoint(bare, qualifies, chemin, valeur, lineno, forme)

    for chemin in _fichiers_python_applicatifs(_CIBLES_ENDPOINTS_DONNEE):
        for noeud in ast.walk(_arbre(chemin)):
            if isinstance(noeud, ast.Dict):
                for cle, valeur in zip(noeud.keys, noeud.values):

                    if not isinstance(cle, ast.Constant) or cle.value != "endpoint":
                        continue
                    if not isinstance(valeur, ast.Constant):
                        continue
                    if valeur.value is None:
                        continue
                    if not isinstance(valeur.value, str):
                        continue
                    classer(chemin, valeur.value, valeur.lineno, "dict")
            elif isinstance(noeud, ast.Tuple):

                elts = noeud.elts
                if (
                    len(elts) == 3
                    and isinstance(elts[2], ast.Dict)
                    and all(
                        isinstance(e, ast.Constant) and isinstance(e.value, str)
                        for e in elts[:2]
                    )

                    and (not elts[1].value or _FORME_ENDPOINT.fullmatch(elts[1].value))
                ):
                    classer(chemin, elts[1].value, elts[1].lineno, "tuple")
    return bare, qualifies

def test_aucun_endpoint_bare_transporte_en_donnee():
    """Documentation retirée de la version publique."""
    bare, qualifies = _endpoints_transportes_en_donnee()

    assert not bare, (
        f"endpoint(s) bare réintroduit(s) en donnée : {bare}. Ces valeurs sont "
        "résolues loin de leur point de production (templates, "
        "services/cartographie_patrimoine.py, routes/dashboard.py), hors de "
        "portée du scan des arguments littéraux. Sans préfixe de blueprint "
        "elles ne résolvent que par le shim ; selon la surface, l'échec est "
        "soit SILENCIEUX (lien vide, bouton disparu) soit un 500. Qualifier "
        "(`blueprint.endpoint`) — les noms exacts se lisent dans `app.url_map`, "
        "et attention, `quittances_liste` appartient au blueprint `flux`. "
        "SI le site signalé est `<chaîne vide>` : la bonne issue peut être "
        "l'inverse — si `\"endpoint\": \"\"` est l'idiome documenté de ce "
        "fichier pour « étape non cliquable » (c'est le cas de db/gestion.py, "
        "cf. sa docstring), inscrire le fichier dans "
        "`_FICHIERS_ENDPOINT_VIDE_LEGITIME` plutôt que d'inventer un endpoint. "
        "Décision consciente, dans un sens ou dans l'autre."
    )

    par_fichier = {}
    for site, _endpoint, _forme in qualifies:
        par_fichier[site.split(":")[0]] = par_fichier.get(site.split(":")[0], 0) + 1

    def compte(suffixe):
        return sum(n for f, n in par_fichier.items() if f.endswith(suffixe))

    en_tuple = sum(1 for _s, _e, forme in qualifies if forme == "tuple")

    assert len(qualifies) >= 30, (
        f"seules {len(qualifies)} valeurs `endpoint` qualifiées trouvées "
        f"(réparties : {par_fichier}) : le scan ne couvre probablement plus les "
        "dicts d'actions"
    )
    assert compte("controle_bascule.py") >= 10, (
        f"seules {compte('controle_bascule.py')} valeurs `endpoint` trouvées "
        "dans services/controle_bascule.py (14 mesurées le 26/07) : c'est le "
        "producteur principal des actions de la saisie guidée ; si ses dicts "
        "ont changé de forme, ce verrou ne le surveille plus."
    )

    assert en_tuple >= 1, (
        "aucun endpoint détecté en forme TUPLE `(libellé, endpoint, params)` : "
        "la branche tuple du scan ne fonctionne plus. Or c'est la seule qui "
        "couvre `routes/societes.py`, dont les 2 endpoints étaient, avant le "
        "retrait de la jambe Python du shim, les seuls des 16 sensibles à "
        "l'ordre d'import (ce fichier lie `url_for` au niveau module). Plus "
        "rien ne l'est aujourd'hui, mais leur revert repasserait inaperçu."
    )

def test_le_shim_url_for_reste_installe_dans_jinja():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(_RACINE_APP, "app.py")

    installe = any(
        isinstance(noeud, ast.Assign)
        and isinstance(noeud.value, ast.Name)
        and noeud.value.id == "_smart_url_for"
        and any(
            isinstance(cible, ast.Subscript)
            and isinstance(cible.slice, ast.Constant)
            and cible.slice.value == "url_for"
            and isinstance(cible.value, ast.Attribute)
            and cible.value.attr == "globals"

            and isinstance(cible.value.value, ast.Attribute)
            and cible.value.value.attr == "jinja_env"
            for cible in noeud.targets
        )
        for noeud in _arbre(chemin).body
    )

    assert installe, (
        "l'installation du shim dans Jinja (`app.jinja_env.globals['url_for'] = "
        "_smart_url_for`) a disparu d'app.py. Les 407 `url_for` à endpoint "
        "bare des templates cesseront de résoudre. Cette ligne ne pourra être "
        "retirée qu'après qualification des endpoints des templates — chantier "
        "distinct de celui du Python, qui lui est soldé."
    )

def test_le_shim_n_est_plus_installe_sur_le_module_flask():
    """Documentation retirée de la version publique."""
    reinstalle = []
    for chemin in _fichiers_python_applicatifs(_CIBLES_ENDPOINTS_DONNEE):
        rel = os.path.relpath(chemin, _RACINE_APP)
        for lineno, forme in _reassignations_de_url_for(_arbre(chemin)):
            reinstalle.append(f"{rel}:{lineno} ({forme})")

    assert not reinstalle, (
        f"une écriture de `url_for` a été (ré)introduite : {reinstalle}. Si "
        "c'est le monkey-patch du module flask, il rendrait de nouveau TOUTE "
        "résolution d'URL Python dépendante de l'ordre d'import et ferait "
        "redégrader les liens EN SILENCE. La dette #12c a été soldée le 26/07 "
        "en qualifiant les endpoints à la source (16 en donnée + 9 en "
        "argument) : c'est cette voie-là qu'il faut suivre pour tout nouvel "
        "endpoint. Si la réintroduction est délibérée, supprimer ce test. Si "
        "l'écriture détectée n'a rien à voir avec Flask (un objet maison "
        "portant un attribut `url_for`), affiner le prédicat plutôt que de "
        "supprimer le test."
    )

    fichiers = list(_fichiers_python_applicatifs(_CIBLES_ENDPOINTS_DONNEE))
    assert len(fichiers) >= 100, (
        f"seuls {len(fichiers)} fichiers Python applicatifs scannés (124 mesurés "
        "le 26/07) : le périmètre est cassé, et ce verrou d'absence serait vert "
        "faute de matière à examiner, pas faute de réinstallation."
    )

    temoin = ast.parse(
        "import flask\n"
        "flask.url_for = 1\n"
        "setattr(flask, 'url_for', 1)\n"
        "flask.__dict__['url_for'] = 1\n"
    )
    assert len(_reassignations_de_url_for(temoin)) == 3, (
        "le détecteur de réassignation ne reconnaît plus ses propres formes de "
        "référence : il ne détecte plus rien et ce test serait vert quoi qu'il "
        "arrive"
    )
