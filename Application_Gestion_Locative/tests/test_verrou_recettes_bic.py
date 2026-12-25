"""Documentation retirée de la version publique."""
import ast
import re
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
PAR_REGIME = 'db/fiscal/par_regime.py'
AMORTISSEMENTS = 'db/fiscal/amortissements.py'
DEFICITS_IS = 'db/fiscal/deficits_is.py'
CREANCES = 'db/fiscal/creances.py'

_MOTIF = re.compile(r'\b(?:FROM|JOIN)\s+flux_financiers\b', re.I)

AUTORISEES = (
    (PAR_REGIME, 'get_synthese_fiscale_v2', 'AS loyers_encaisses',
     "INFORMATION de l'encaissé affiché (`loyers_encaisses`) et colonnes du Micro-foncier ; la recette BIC / IS est "
     "celle de `recettes_dues` (les valeurs de charges et de loyers appelés y sont REMPLACÉES avant le calcul)"),
    (PAR_REGIME, 'get_synthese_fiscale_v2', 'AS gestion_deleguee',
     "INFORMATION de l'encaissé : `part_loyer_encaissee` et `provisions_encaissees` par bien"),
    (AMORTISSEMENTS, '_premiere_annee_avec_donnees_societe', 'MIN(substr(f.mois_facturation,1,4))',
     "borne du re-déroulé 39 C (première année de données) : une année, aucun montant"),
)

def _requetes_flux(source):
    """Documentation retirée de la version publique."""
    arbre = ast.parse(source)
    docstrings = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            corps = noeud.body
            if (corps and isinstance(corps[0], ast.Expr) and isinstance(corps[0].value, ast.Constant)
                    and isinstance(corps[0].value.value, str)):
                docstrings.add(id(corps[0].value))
    trouvees = []

    def visiter(noeud, fonction):
        if isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)) and fonction is None:
            fonction = noeud.name
        if (isinstance(noeud, ast.Constant) and isinstance(noeud.value, str) and id(noeud) not in docstrings
                and _MOTIF.search(noeud.value)):
            trouvees.append((fonction or '<module>', noeud.value))
        for enfant in ast.iter_child_nodes(noeud):
            visiter(enfant, fonction)

    visiter(arbre, None)
    return trouvees

def _lire(rel):
    return (APP / rel).read_text(encoding='utf-8-sig')

def _intrus(rel, source):
    """Documentation retirée de la version publique."""
    permises = [(f, frag) for m, f, frag, _ in AUTORISEES if m == rel]
    return [(f, t) for f, t in _requetes_flux(source)
            if not any(f == pf and frag in t for pf, frag in permises)]

def test_aucune_requete_de_flux_pour_un_montant_bic_dans_la_synthese_ni_le_miroir():
    for rel in (PAR_REGIME, AMORTISSEMENTS):
        intrus = _intrus(rel, _lire(rel))
        assert intrus == [], (
            f"{rel} lit `flux_financiers` pour un montant BIC / IS : les recettes viennent de "
            "`db.fiscal.creances.recettes_dues` (R1) ; une requête d'information se déclare dans AUTORISEES, "
            "avec sa raison -> " + repr([(f, t[:80]) for f, t in intrus]))

def test_les_requetes_autorisees_existent_encore_chacune_une_fois():
    """Documentation retirée de la version publique."""
    for rel, fonction, fragment, _raison in AUTORISEES:
        trouvees = [t for f, t in _requetes_flux(_lire(rel)) if f == fonction and fragment in t]
        assert len(trouvees) == 1, (rel, fonction, fragment, len(trouvees))
    assert len([a for a in AUTORISEES if a[0] == PAR_REGIME]) == 2 and len(_requetes_flux(_lire(PAR_REGIME))) == 2
    assert len(_requetes_flux(_lire(AMORTISSEMENTS))) == 1

def _appelle(rel, fonction, nom):
    """Documentation retirée de la version publique."""
    for noeud in ast.parse(_lire(rel)).body:
        if isinstance(noeud, ast.FunctionDef) and noeud.name == fonction:
            for sous in ast.walk(noeud):
                if isinstance(sous, ast.Call):
                    f = sous.func
                    if (isinstance(f, ast.Name) and f.id == nom) or (isinstance(f, ast.Attribute) and f.attr == nom):
                        return True
    return False

def test_la_synthese_et_le_miroir_lisent_le_lecteur_unique():
    assert _appelle(PAR_REGIME, 'get_synthese_fiscale_v2', 'recettes_dues')
    assert _appelle(AMORTISSEMENTS, '_resultat_avant_amort_bic', 'recettes_dues')

def test_le_lecteur_n_est_defini_que_dans_creances():
    definitions = []
    for chemin in sorted(APP.rglob('*.py')):
        rel = chemin.relative_to(APP).as_posix()
        if rel.startswith(('tests/', 'Verifications/', 'scripts/', 'tools/', 'migrations/', '.venv')):
            continue
        for noeud in ast.walk(ast.parse(chemin.read_text(encoding='utf-8-sig'))):
            if isinstance(noeud, ast.FunctionDef) and noeud.name == 'recettes_dues':
                definitions.append(rel)
    assert definitions == [CREANCES]

    assert len(_requetes_flux(_lire(CREANCES))) >= 1

def test_le_detecteur_voit_un_intrus_et_laisse_passer_l_autorise():
    """Documentation retirée de la version publique."""
    pirate = (
        "def get_synthese_fiscale_v2(annee):\n"
        "    return conn.execute('SELECT SUM(f.total_encaisse_reel) AS loyers_encaisses FROM flux_financiers f')\n"
        "def autre(conn):\n"
        "    return conn.execute('SELECT SUM(f.loyer_hc_appele) ' + ' FROM flux_financiers f')\n"
        "def doc():\n"
        "    '''FROM flux_financiers dans une docstring : du texte, pas du SQL.'''\n"
    )
    assert [f for f, _ in _requetes_flux(pirate)] == ['get_synthese_fiscale_v2', 'autre']
    assert [f for f, _ in _intrus(PAR_REGIME, pirate)] == ['autre']
    assert _intrus(PAR_REGIME, "def get_synthese_fiscale_v2():\n    q = 'SELECT 1 FROM flux_financiers f'\n")

EXERCICE = 'db/fiscal/exercice.py'
COMMUN = 'db/fiscal/_commun.py'
EMPRUNTS = 'db/fiscal/emprunts_fiscal.py'

_ANNEE_CIVILE_EN_DUR = re.compile(r"strftime\s*\(\s*'%Y'|\bLIKE\b|-%", re.I)

ANNEE_CIVILE_AUTORISEE = ((EMPRUNTS, 'biens_couverts'),)

def _constantes_sql(source):
    """Documentation retirée de la version publique."""
    arbre = ast.parse(source)
    docstrings = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            corps = noeud.body
            if (corps and isinstance(corps[0], ast.Expr) and isinstance(corps[0].value, ast.Constant)
                    and isinstance(corps[0].value.value, str)):
                docstrings.add(id(corps[0].value))
    trouvees = []

    def visiter(noeud, fonction):
        if isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)) and fonction is None:
            fonction = noeud.name
        if isinstance(noeud, ast.Constant) and isinstance(noeud.value, str) and id(noeud) not in docstrings:
            trouvees.append((fonction or '<module>', noeud.value))
        for enfant in ast.iter_child_nodes(noeud):
            visiter(enfant, fonction)

    visiter(arbre, None)
    return trouvees

def _annees_civiles_en_dur(rel, source):
    permises = {f for m, f in ANNEE_CIVILE_AUTORISEE if m == rel}
    return [(f, t) for f, t in _constantes_sql(source) if f not in permises and _ANNEE_CIVILE_EN_DUR.search(t)]

def test_les_branches_bic_is_ne_lisent_aucune_annee_civile_en_dur():
    for rel in (PAR_REGIME, AMORTISSEMENTS):
        assert _annees_civiles_en_dur(rel, _lire(rel)) == [], (
            f"{rel} lit une année civile en dur (strftime('%Y'), LIKE, 'AAAA-%') pour un montant BIC / IS : passer par "
            "`exercice.bornes_exercice` et ses filtres (`sql_date_dans_exercice`, `sql_prefixe_dans_exercice`, "
            "`creances.SQL_MOIS_FACTURE`).")

    assert [f for f, _ in _annees_civiles_en_dur(COMMUN, _lire(COMMUN))] == ['lire_227', 'lire_229']
    assert [f for f, _ in _annees_civiles_en_dur(EMPRUNTS, _lire(EMPRUNTS))] == []
    assert [f for f, t in _constantes_sql(_lire(EMPRUNTS)) if f == 'biens_couverts' and "strftime('%Y'" in t] != []

    assert [t for f, t in _constantes_sql(_lire(EXERCICE)) if "strftime('%Y'" in t] != []

def test_le_detecteur_d_annee_civile_voit_un_intrus():
    pirate = (
        "def get_synthese_fiscale_v2(annee):\n"
        "    a = conn.execute(\"SELECT 1 FROM depenses WHERE strftime('%Y', date_depense) = ?\")\n"
        "    b = conn.execute('SELECT 1 FROM travaux WHERE date_debut LIKE ?', (f'{annee}-%',))\n"
        "def propre():\n"
        "    '''LIKE et strftime('%Y') dans une docstring : du texte.'''\n"
        "    return conn.execute('SELECT 1 FROM travaux WHERE date(x) BETWEEN ? AND ?')\n"
    )
    assert [f for f, _ in _annees_civiles_en_dur(PAR_REGIME, pirate)] == ['get_synthese_fiscale_v2'] * 3

def _appels(rel, fonction, nom):
    """Documentation retirée de la version publique."""
    trouves = []
    for noeud in ast.parse(_lire(rel)).body:
        if isinstance(noeud, ast.FunctionDef) and noeud.name == fonction:
            for sous in ast.walk(noeud):
                if isinstance(sous, ast.Call):
                    f = sous.func
                    if (isinstance(f, ast.Name) and f.id == nom) or (isinstance(f, ast.Attribute) and f.attr == nom):
                        trouves.append(sous)
    return trouves

def test_les_branches_bic_is_lisent_l_exercice_de_la_societe():

    assert _appels(PAR_REGIME, 'get_synthese_fiscale_v2', 'bornes_exercice')
    assert _appels(AMORTISSEMENTS, '_resultat_avant_amort_bic', 'bornes_exercice')

    assert _appels(AMORTISSEMENTS, 'resultats_par_exercice', 'bornes_exercice')
    assert _appels(AMORTISSEMENTS, 'calculer_stock_39c', 'resultats_par_exercice')
    assert _appels(DEFICITS_IS, 'calculer_stock_deficits_is', 'resultats_par_exercice')

    for rel, fonction, nom in ((PAR_REGIME, 'get_synthese_fiscale_v2', '_depenses_reelles_par_case'),
                               (PAR_REGIME, 'get_synthese_fiscale_v2', 'calculer_amortissements'),
                               (AMORTISSEMENTS, '_resultat_avant_amort_bic', '_depenses_reelles_par_case'),
                               (AMORTISSEMENTS, 'resultats_par_exercice', 'calculer_amortissements')):
        appels = _appels(rel, fonction, nom)
        assert appels, (rel, fonction, nom)
        for appel in appels:
            assert any(k.arg == 'bornes' for k in appel.keywords), (rel, fonction, nom, appel.lineno)

    for rel, fonction in ((PAR_REGIME, 'get_synthese_fiscale_v2'), (AMORTISSEMENTS, '_resultat_avant_amort_bic')):
        for nom in ('recettes_dues', 'loyers_non_encaisses', 'point_flux_a_cheval', 'point_mois_mal_formes'):
            for appel in _appels(rel, fonction, nom):
                for argument in appel.args:
                    sous_appels = [s.func.id for s in ast.walk(argument)
                                   if isinstance(s, ast.Call) and isinstance(s.func, ast.Name)]
                    assert 'bornes_annee_civile' not in sous_appels, (rel, nom, appel.lineno)

    assert _appels(AMORTISSEMENTS, '_resultat_avant_amort_bic', 'travaux_engages_par_bien')
    assert _appels(PAR_REGIME, 'get_synthese_fiscale_v2', 'travaux_engages_par_bien')

FAITS_DECLARES = 'db/faits_declares.py'
AUTORISEES_FAITS_DECLARES = (
    (FAITS_DECLARES, '_ligne_flux', 'SELECT * FROM flux_financiers WHERE id_transaction',
     "la LIGNE du loyer (état de la base) à laquelle s'applique la surcharge ; aucune colonne n'est sommée ici"),
    (FAITS_DECLARES, '_faits_bruts_du_flux', 'SELECT 1 AS ok FROM flux_financiers WHERE id_transaction',
     "le loyer existe-t-il en base (pour lire ses paiements) : un témoin, aucun montant"),
    (FAITS_DECLARES, 'faits_du_versement', 'FROM flux_financiers f JOIN locataires l',
     "les IDENTIFIANTS des loyers du bien (la couverture est décidée par `couverts_par_versement`) ; aucun montant"),
)

def _lecteurs_de_montants_propres():
    """Documentation retirée de la version publique."""
    trouves = set()
    for chemin in sorted(APP.rglob('*.py')):
        rel = chemin.relative_to(APP).as_posix()
        if rel.startswith(('tests/', 'Verifications/', 'scripts/', 'tools/', 'migrations/', '.venv')):
            continue
        arbre = ast.parse(chemin.read_text(encoding='utf-8-sig'))
        for racine in arbre.body:
            nom = racine.name if isinstance(racine, (ast.FunctionDef, ast.AsyncFunctionDef)) else '<module>'
            for n in ast.walk(racine):
                if (isinstance(n, ast.Name) and n.id == '_montants_propres') or \
                        (isinstance(n, ast.alias) and n.name == '_montants_propres') or \
                        (isinstance(n, ast.Attribute) and n.attr == '_montants_propres'):
                    trouves.add((rel, nom))
    return trouves

def test_montants_propres_n_est_lu_que_par_creances_et_par_les_faits_declares():

    attendus = {(CREANCES, 'flux_dus'), (CREANCES, 'loyers_non_encaisses'),
                (CREANCES, 'point_flux_a_cheval'), (CREANCES, 'point_mois_mal_formes'),
                (FAITS_DECLARES, '_faits_creance')}
    assert _lecteurs_de_montants_propres() == attendus

def _appels_a(source, fonction, nom):
    """Documentation retirée de la version publique."""
    for noeud in ast.parse(source).body:
        if isinstance(noeud, ast.FunctionDef) and noeud.name == fonction:
            return [s for s in ast.walk(noeud) if isinstance(s, ast.Call)
                    and ((isinstance(s.func, ast.Name) and s.func.id == nom)
                         or (isinstance(s.func, ast.Attribute) and s.func.attr == nom))]
    return None

def test_faits_creance_APPELLE_montants_propres_un_nom_importe_ne_suffit_pas():
    """Documentation retirée de la version publique."""
    appels = _appels_a(_lire(FAITS_DECLARES), '_faits_creance', '_montants_propres')
    assert appels is not None and len(appels) == 1
    colonnes = [n.value for a in appels[0].args for n in ast.walk(a) if isinstance(n, ast.Constant)]
    assert colonnes == ['loyer_hc_appele', 'charges_appelees', 'total_appele']

    recopie = ("def _faits_creance(c, ligne):\n    from db.fiscal.creances import _montants_propres\n"
               "    return int(ligne.get('loyer_hc_appele') or 0), int(ligne.get('charges_appelees') or 0)\n")
    assert _appels_a(recopie, '_faits_creance', '_montants_propres') == []
    assert len(_appels_a("def f(l):\n    return _montants_propres(l['a'], l['b'], l['c'])\n", 'f', '_montants_propres')) == 1

def test_les_faits_declares_ne_lisent_flux_financiers_que_par_les_trois_requetes_nommees():
    requetes = _requetes_flux(_lire(FAITS_DECLARES))
    permises = [(f, frag) for m, f, frag, _ in AUTORISEES_FAITS_DECLARES]
    assert [(f, t) for f, t in requetes if not any(f == pf and frag in t for pf, frag in permises)] == []
    for _m, fonction, fragment, _raison in AUTORISEES_FAITS_DECLARES:
        assert len([t for f, t in requetes if f == fonction and fragment in t]) == 1, (fonction, fragment)
    assert len(requetes) == len(AUTORISEES_FAITS_DECLARES)

    assert _requetes_flux("def faits_du_flux(c):\n    c.execute('SELECT SUM(loyer_hc_appele) FROM flux_financiers')\n")

def test_bornes_exercice_n_est_definie_que_dans_exercice():
    definitions = []
    for chemin in sorted(APP.rglob('*.py')):
        rel = chemin.relative_to(APP).as_posix()
        if rel.startswith(('tests/', 'Verifications/', 'scripts/', 'tools/', 'migrations/', '.venv')):
            continue
        for noeud in ast.walk(ast.parse(chemin.read_text(encoding='utf-8-sig'))):
            if isinstance(noeud, ast.FunctionDef) and noeud.name == 'bornes_exercice':
                definitions.append(rel)
    assert definitions == [EXERCICE]
