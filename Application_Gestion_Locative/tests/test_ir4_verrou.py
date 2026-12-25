"""Documentation retirée de la version publique."""
import ast
import re
import sqlite3
from pathlib import Path

import pytest

from db import core as db_core
from db.choix_formulaire import TYPES_LOT_CHOIX, valeurs
from db.deduction_loi import LOTS_LOGEMENT
from db.fiscal.moteur_ir import LIGNES_PAR_BIEN
from tests.ir4_outils import N, SOC, semer_x

APP = Path(__file__).resolve().parent.parent
BI = 'db/biens_immeubles.py'
IMM = 'db/fiscal/immeubles_2072.py'
REFS = 'db/fiscal/refs_2072.py'
BALANCE = 'db/fiscal/d2072_balance.py'
FISCAL = 'routes/fiscal.py'
COLONNE = 'id_bien_principal'

def _texte(rel):
    return (APP / rel).read_text(encoding='utf-8-sig')

def _fichiers(extension, exclus=('tests/', 'Verifications/', '.venv')):
    for chemin in sorted(APP.rglob('*' + extension)):
        rel = chemin.relative_to(APP).as_posix()
        if not rel.startswith(exclus) and '/.venv' not in rel:
            yield chemin, rel

def test_v1_la_colonne_n_est_citee_que_par_le_module_du_lot_et_la_fiche():
    citeurs = {rel for chemin, rel in _fichiers('.py') if COLONNE in chemin.read_text(encoding='utf-8-sig')}
    assert BI in citeurs
    assert citeurs <= {BI, 'routes/biens.py'}, sorted(citeurs)
    gabarits = {rel for chemin, rel in _fichiers('.html') if COLONNE in chemin.read_text(encoding='utf-8-sig')}
    assert gabarits <= {'templates/biens_form.html'}, sorted(gabarits)

MONTANTS = set(LIGNES_PAR_BIEN) | {'215', '240', '261'}

def _contient_lecture_du_calcul(expr):
    """Documentation retirée de la version publique."""
    for n in ast.walk(expr):
        if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) and n.slice.value == 'par_bien':
            return True
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'get' and n.args
                and isinstance(n.args[0], ast.Constant) and n.args[0].value == 'par_bien'):
            return True
    return False

def _noms_cibles(cible):
    return {n.id for n in ast.walk(cible) if isinstance(n, ast.Name)}

def _noms_lies_au_calcul(fonction):
    """Documentation retirée de la version publique."""
    lies = set()
    changement = True
    while changement:
        changement = False
        for n in ast.walk(fonction):
            if isinstance(n, ast.Assign):
                paires = [(t, n.value) for t in n.targets]
            elif isinstance(n, (ast.For, ast.comprehension)):
                paires = [(n.target, n.iter)]
            else:
                continue
            for cible, valeur in paires:
                lue = _contient_lecture_du_calcul(valeur) or any(
                    isinstance(x, ast.Name) and x.id in lies for x in ast.walk(valeur))
                if lue and not _noms_cibles(cible) <= lies:
                    lies |= _noms_cibles(cible)
                    changement = True
    return lies

def _base_liee(expr, lies):
    """Documentation retirée de la version publique."""
    if isinstance(expr, ast.Name):
        return expr.id in lies
    if isinstance(expr, ast.Subscript):
        return _base_liee(expr.value, lies)
    if isinstance(expr, ast.BoolOp):
        return any(_base_liee(v, lies) for v in expr.values)
    if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Attribute) and expr.func.attr == 'get':
        return _base_liee(expr.func.value, lies)
    return False

def _lit_un_montant_du_calcul(operande, lies):
    """Documentation retirée de la version publique."""
    for n in ast.walk(operande):
        cle = None
        if isinstance(n, ast.Subscript) and _base_liee(n.value, lies):
            cle = n.slice
        elif (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'get' and n.args
              and _base_liee(n.func.value, lies)):
            cle = n.args[0]
        if cle is None:
            continue
        if isinstance(cle, ast.Constant):
            if cle.value in MONTANTS:
                return True
        else:
            return True
    return False

def _arithmetique_sur_les_montants_du_calcul(source):
    """Documentation retirée de la version publique."""
    lignes = []
    for fonction in ast.walk(ast.parse(source)):
        if not isinstance(fonction, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        lies = _noms_lies_au_calcul(fonction)
        if not lies:
            continue
        for n in ast.walk(fonction):
            if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub)):
                operandes = [n.left, n.right]
            elif isinstance(n, ast.AugAssign) and isinstance(n.op, (ast.Add, ast.Sub)):
                operandes = [n.target, n.value]
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'sum':
                operandes = list(n.args)
            else:
                continue
            if any(_lit_un_montant_du_calcul(o, lies) for o in operandes):
                lignes.append(n.lineno)
    return sorted(set(lignes))

ANCIENNE_FORMULE = '''
def _immeubles_et_tiers(id_societe, annee, calcul):
    par_bien = calcul['par_bien']
    biens = []
    immeubles, numeros = [], {}
    for b in biens:
        entree = par_bien.get(b['id_bien']) or {}
        charges = sum(entree.get(code, 0) for code in ('221', '222', '223', '224', '225', '227', '229', '250')) \\
            - entree.get('230', 0)
        immeubles.append({'revenu': entree.get('211', 0) - charges})
'''

POINTS_DE_PRET = '''
def _points_de_pret(alertes):
    par_bien, societe = {}, []
    for point in alertes or []:
        if point.get('code') not in POINTS_PRET:
            continue
        motif = f"point « {point['code']} » du moteur des flux : {point.get('message', '')}"
        biens = _biens_du_point(point)
        if biens is None:
            societe.append(motif)
        else:
            for bien in biens:
                par_bien[bien] = (par_bien[bien] + ' ; ' + motif) if bien in par_bien else motif
    return par_bien, (' ; '.join(societe) if societe else None)
'''

def test_v2_le_detecteur_voit_l_ancienne_formule_du_revenu_et_pas_le_dictionnaire_de_motifs():
    assert _arithmetique_sur_les_montants_du_calcul(ANCIENNE_FORMULE), 'témoin positif : l\'ancienne formule doit être vue'
    assert _arithmetique_sur_les_montants_du_calcul(POINTS_DE_PRET) == []

    assert _arithmetique_sur_les_montants_du_calcul("def f(calcul):\n    p = calcul['par_bien']\n    return p['LOG']['211'] - p['LOG']['240']\n")
    assert _arithmetique_sur_les_montants_du_calcul(
        "def f(calcul):\n    t = 0\n    for cle, ligne in calcul['par_bien'].items():\n        t += ligne['211']\n    return t\n")
    assert _arithmetique_sur_les_montants_du_calcul(
        "def f(calcul):\n    return sum(l.get('227', 0) for l in calcul.get('par_bien').values())\n")

    assert _arithmetique_sur_les_montants_du_calcul(
        "def f(calcul):\n    p = calcul['par_bien']\n    l = [m for m in 'ab' if (p.get(m) or {}).get('local')]\n    return 1 + len(l)\n") == []
    assert _arithmetique_sur_les_montants_du_calcul(
        "def f(calcul):\n    p = calcul['par_bien']\n    return 1 + sum(1 for m in 'ab' if (p.get(m) or {}).get('local'))\n") == [3]

@pytest.mark.parametrize('rel', [REFS, BALANCE, FISCAL])
def test_v2_aucune_arithmetique_sur_les_montants_du_calcul_dans_les_trois_fichiers_du_lot(rel):
    assert _arithmetique_sur_les_montants_du_calcul(_texte(rel)) == [], rel

def test_v3_immeubles_et_tiers_ne_contient_plus_la_suite_de_codes_de_l_ancienne_formule():
    suite = ('221', '222', '223', '224', '225', '227', '229', '250')
    arbre = ast.parse(_texte(REFS))
    fonction = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == '_immeubles_et_tiers')
    tuples = [tuple(e.value for e in n.elts) for n in ast.walk(fonction)
              if isinstance(n, ast.Tuple) and all(isinstance(e, ast.Constant) for e in n.elts)]
    assert suite not in tuples
    ancienne = ast.parse(ANCIENNE_FORMULE)
    assert suite in [tuple(e.value for e in n.elts) for n in ast.walk(ancienne)
                     if isinstance(n, ast.Tuple) and all(isinstance(e, ast.Constant) for e in n.elts)]

def test_v5_sans_rattachement_aucune_requete_de_plus_et_un_seul_lecteur_par_synthese(db_test, monkeypatch):
    from db.fiscal import d2072_balance as ad
    from db.fiscal import get_synthese_2072
    semer_x(db_test)
    requetes = []
    reel = db_core.get_db

    def get_db_trace():
        conn = reel()
        conn.set_trace_callback(requetes.append)
        return conn
    monkeypatch.setattr(db_core, 'get_db', get_db_trace)
    get_synthese_2072(SOC, N)
    ad.valeurs_flux(SOC, N)
    tables = {}
    for r in requetes:
        for m in re.finditer(r'\b(?:FROM|JOIN)\s+([A-Za-z_]+)', r, re.I):
            tables[m.group(1).lower()] = tables.get(m.group(1).lower(), 0) + 1

    assert set(tables) == {'associes', 'baux', 'bien_gestionnaires', 'biens', 'biens_prets_gratuits', 'biens_prets_occupants', 'charges_communes_cles',
                           'cles_repartition', 'cles_repartition_parts', 'constats_charges_non_recuperees',
                           'declarations_deposees', 'depenses', 'emprunt_echeances', 'emprunts', 'factures_reparties',
                           'flux_financiers', 'flux_paiements_details', 'fonds_travaux_', 'frais_avances', 'gestionnaires',
                           'historique_occupation', 'locataires', 'parametres',
                           'regularisation_lignes', 'regularisation_paiements', 'regularisations_charges',
                           'reintegrations_provisions_copro',
                           'releve_bancaire', 'restitutions_dg', 'societes', 'travaux', 'versements_gestionnaire'}, sorted(tables)

    lectures_frais = len([r for r in requetes if 'frais_avances' in r])
    assert tables['declarations_deposees'] == 4 and tables['flux_financiers'] == 16
    assert tables['depenses'] == 62 + lectures_frais
    assert (tables['charges_communes_cles'], tables['cles_repartition'], tables['cles_repartition_parts']) == (4, 4, 2)

    lectures_rattachements = [r for r in requetes if COLONNE in r and 'type_lot' not in r]
    assert len(lectures_rattachements) == 2, lectures_rattachements
    assert len([r for r in requetes if COLONNE in r and 'type_lot' in r]) == 2

def test_v6_la_fonction_des_annexes_ne_lit_pas_le_drapeau_local_et_le_module_de_rattachement_est_sobre():
    assert "'local'" not in _texte(IMM) and '"local"' not in _texte(IMM)
    source = _texte(BI)
    assert 'casefold(' not in source and 're.sub(' not in source
    assert 'CREATE TRIGGER' not in source.upper()
    assert not re.findall(r'^(?:from|import)\s', source, re.M)

def test_v7_aucun_type_de_lot_en_dur_et_les_logements_viennent_de_est_logement():
    for rel in (BI, IMM):
        source = _texte(rel).lower()
        for mot in ('appartement', 'maison', 'studio'):
            assert mot not in source, (rel, mot)
    assert 'est_logement' in _texte(REFS)
    fonction = next(n for n in ast.walk(ast.parse(_texte(REFS)))
                    if isinstance(n, ast.FunctionDef) and n.name == '_immeubles_et_tiers')
    assert 'est_logement' in ast.unparse(fonction)
    assert set(LOTS_LOGEMENT) <= set(valeurs(TYPES_LOT_CHOIX))

def test_v6b_memes_adresses_reutilise_la_normalisation_de_la_cartographie_et_cite_est_logement():
    source = _texte(BI)
    assert '_normaliser_adresse' in source and 'services.cartographie_patrimoine' in source
    fonction = next(n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.FunctionDef) and n.name == 'memes_adresses')
    corps = ast.unparse(fonction)
    assert 'est_logement' in corps and '_normaliser_adresse' in corps
    assert not re.findall(r'^(?:from|import)\s', source, re.M)

def test_v7b_les_dependances_sont_des_types_du_formulaire_distincts_des_logements():
    from db.biens_immeubles import LOTS_DEPENDANCE
    assert LOTS_DEPENDANCE == ('Parking', 'Cave')
    assert set(LOTS_DEPENDANCE) <= set(valeurs(TYPES_LOT_CHOIX))
    assert not set(LOTS_DEPENDANCE) & set(LOTS_LOGEMENT)

def test_v8_le_gabarit_de_la_2072_entre_le_cadre_iv_et_la_page_2_est_sobre_et_lit_les_libelles_du_calcul():
    source = _texte('templates/fiscal_2072.html')
    assert source.count('data-testid="fiscal-2072-cadre-iv"') == 1
    fragment = source.split('data-testid="fiscal-2072-cadre-iv"')[1].split('Page 2')[0]
    assert 'data-testid="fiscal-2072-annexes"' in fragment
    assert 'class="alert' not in fragment and not re.search(r'#[0-9a-fA-F]{3,6}\b|rgb\(|style="[^"]*color', fragment)
    assert not re.search(r'ligne\s*1[45]', fragment) and 'balance' not in fragment.lower()
    from db.fiscal.immeubles_2072 import LIBELLES_ANNEXE
    for libelle in LIBELLES_ANNEXE.values():
        assert libelle not in fragment, libelle
    assert 'c.libelle' in fragment
    assert 'synthese.annexes' not in fragment
