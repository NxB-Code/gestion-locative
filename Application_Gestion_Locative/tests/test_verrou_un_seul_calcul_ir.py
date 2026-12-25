"""Documentation retirée de la version publique."""
import ast
import re
import sqlite3
import traceback
from pathlib import Path

import pytest

from db import core as db_core
from db.fiscal import (
    calculer_repartition_resultat, generer_export_fiscal, get_synthese_2044, get_synthese_2072,
    get_synthese_fiscale, get_synthese_fiscale_v2,
)
from tests.test_moteur_ir_unique import (  # noqa: F401 -- `semis` est une fixture réutilisée
    ANNEE, B1, B2, SOC, _bien, _depense, _flux, _locataire, _regime, _societe, _sql, semis,
)

APP = Path(__file__).resolve().parent.parent
MOTEUR = 'db/fiscal/moteur_ir.py'
IMM = 'db/fiscal/immeubles_2072.py'
BI = 'db/biens_immeubles.py'

DEF, MOD = '<définition>', '<module>'
LECTEURS_IR = {
    'calculer_ir': {(MOTEUR, DEF), (MOTEUR, 'resultat_ir'), ('db/fiscal/synthese_2044.py', MOD)},
    'lire_227': {(MOTEUR, MOD), (MOTEUR, 'calculer_ir'), ('db/fiscal/_commun.py', DEF),
                 ('db/fiscal/_commun.py', '_depenses_reelles_par_case')},

    'lire_229': {(MOTEUR, 'calculer_ir'), ('db/fiscal/_commun.py', DEF), ('db/fiscal/_commun.py', '_depenses_reelles_par_case'),
                 ('db/fiscal/refs_2072.py', MOD), ('db/fiscal/refs_2072.py', 'base_p229_n1')},
    'lire_225': {(MOTEUR, 'calculer_ir'), ('db/constats_charges.py', DEF)},
    'lire_recuperables_payees': {(MOTEUR, 'calculer_ir'), ('db/constats_charges.py', DEF),
                                 ('db/constats_charges.py', '_collecter')},
    'points_constats': {(MOTEUR, 'calculer_ir'), ('db/constats_charges.py', DEF)},

    'interets_emprunt': {(MOTEUR, MOD), (MOTEUR, 'calculer_ir'), ('db/fiscal/emprunts_fiscal.py', DEF),
                         ('db/fiscal/_commun.py', '_depenses_reelles_par_case'),
                         ('db/fiscal/par_regime.py', MOD), ('db/fiscal/par_regime.py', '_points_emprunt'),

                         ('db/fiscal/deficits_is.py', MOD), ('db/fiscal/deficits_is.py', 'calculer_stock_deficits_is')},
    'deduction_tableau': {('db/fiscal/emprunts_fiscal.py', DEF), ('db/fiscal/_commun.py', '_depenses_reelles_par_case')},
    'integrer_gestion_deleguee': {(MOTEUR, MOD), (MOTEUR, 'calculer_ir'),
                                  ('db/fiscal/gestion_deleguee_fiscal.py', DEF)},
    'repartir_pour_annee': {(MOTEUR, MOD), (MOTEUR, '_decomposer_par_bien'), (MOTEUR, '_ventiler_loyers_et_provisions'),
                            ('db/fiscal/encaissements.py', DEF), ('db/fiscal/gestion_deleguee_fiscal.py', MOD),
                            ('db/fiscal/gestion_deleguee_fiscal.py', 'integrer_gestion_deleguee')},
    'ventiler_flux': {('db/fiscal/encaissements.py', DEF), ('db/fiscal/encaissements.py', 'repartir_pour_annee'),
                      ('db/fiscal/encaissements.py', 'ventiler_flux_par_date'),
                      ('db/constats_charges.py', '_provisions_encaissees_jusqua')},

    'tva_par_annee_du_flux': {('db/fiscal/encaissements.py', DEF), ('db/fiscal/encaissements.py', 'repartir_pour_annee'),
                              ('db/constats_charges.py', '_provisions_encaissees_jusqua')},

    'encaisse_par_periode': {('db/fiscal/encaissements.py', DEF), ('db/fiscal/encaissements.py', 'encaisse_societe')},
    'encaisse_societe': {('db/fiscal/encaissements.py', DEF), ('db/fiscal_preparation.py', MOD),
                         ('db/fiscal_preparation.py', '_collecter_loyers_encaisses'),

                         ('db/fiscal/tva_lmnp.py', MOD), ('db/fiscal/tva_lmnp.py', 'biens_avec_loyers'),
                         ('db/fiscal/tva_lmnp.py', '_calcul_bien_mois')},
    'ventiler_flux_par_date': {('db/fiscal/encaissements.py', DEF), ('db/fiscal/encaissements.py', 'encaisse_par_periode'),
                               ('db/faits_declares.py', '_faits_ir_bruts'),

                               ('services/comptabilite_controle.py', 'parts_encaissees_des_flux'),

                               (MOTEUR, MOD), (MOTEUR, '_points_loyer_pendant_pret_partiel')},

    '_couverts_par_versement': {('db/fiscal/gestion_deleguee_fiscal.py', DEF), ('db/fiscal/gestion_deleguee_fiscal.py', MOD),
                                ('db/fiscal/gestion_deleguee_fiscal.py', 'integrer_gestion_deleguee')},
    'couverts_par_versement': {('db/fiscal/gestion_deleguee_fiscal.py', MOD), ('db/faits_declares.py', 'faits_du_flux'),
                               ('db/faits_declares.py', 'faits_du_versement')},
    'recette_versement': {('db/fiscal/gestion_deleguee_fiscal.py', DEF), ('db/fiscal/gestion_deleguee_fiscal.py', '_somme_recettes'),
                          ('db/fiscal/gestion_deleguee_fiscal.py', '_par_bien'),
                          ('db/fiscal/gestion_deleguee_fiscal.py', 'integrer_gestion_deleguee'),
                          ('db/faits_declares.py', 'faits_du_versement')},

    'paiements_datees_du_flux': {('db/fiscal/encaissements.py', DEF), ('db/fiscal/encaissements.py', 'repartir_pour_annee'),
                                 ('db/fiscal/encaissements.py', 'encaisse_par_periode'),

                                 ('db/constats_charges.py', '_provisions_encaissees_jusqua'),

                                 ('db/garde_exercice_clos.py', MOD),
                                 ('db/garde_exercice_clos.py', 'annees_exercices_clos_touchees'),

                                 ('db/faits_declares.py', '_faits_ir_bruts'),

                                 ('services/comptabilite_controle.py', 'parts_encaissees_des_flux')},
    'travaux_payes_par_bien': {(MOTEUR, DEF), (MOTEUR, 'calculer_ir'), ('db/fiscal/synthese_2044.py', MOD),
                               ('db/fiscal/par_regime.py', MOD), ('db/fiscal/par_regime.py', 'get_synthese_fiscale_v2')},

    'lire_charges_datees': {(MOTEUR, DEF), (MOTEUR, 'calculer_ir')},
    'lire_travaux_payes': {(MOTEUR, DEF), (MOTEUR, 'travaux_payes_par_bien'), (MOTEUR, 'lire_charges_datees'),
                           ('services/export_depenses_comptable.py', MOD),
                           ('services/export_depenses_comptable.py', '_ids_travaux_deduits'),
                           ('services/export_depenses_comptable.py', 'lire_lignes_fiscales')},
    'lire_travaux_engages': {('db/fiscal/amortissements.py', DEF), ('db/fiscal/amortissements.py', 'travaux_engages_par_bien'),
                             ('services/export_depenses_comptable.py', MOD),
                             ('services/export_depenses_comptable.py', '_ids_travaux_deduits'),
                             ('services/export_depenses_comptable.py', 'lire_lignes_fiscales')},
    'travaux_sans_date_paiement': {(MOTEUR, DEF), (MOTEUR, 'calculer_ir'), ('db/fiscal/synthese_2044.py', MOD),
                                   ('routes/travaux.py', MOD), ('routes/travaux.py', 'travaux_liste')},

    'depenses_travaux_a_confirmer': {(MOTEUR, DEF), (MOTEUR, 'calculer_ir'),
                                     ('routes/depenses.py', MOD), ('routes/depenses.py', 'depenses_liste')},
    'get_reintegration_copro': {(MOTEUR, MOD), (MOTEUR, 'calculer_ir'), ('db/fiscal/copro_n1.py', DEF),
                                ('db/fiscal/__init__.py', MOD), ('db/fiscal/refs_2072.py', MOD),
                                ('routes/fiscal.py', MOD), ('routes/fiscal.py', '_rendre_page_2072')},
    'point_copro_n1_inconnue': {(MOTEUR, MOD), (MOTEUR, 'calculer_ir'), ('db/fiscal/copro_n1.py', DEF),
                                ('db/fiscal/refs_2072.py', MOD)},
    '_depenses_reelles_par_case': {('db/fiscal/_commun.py', DEF), ('db/fiscal/__init__.py', MOD),
                                   ('db/fiscal/amortissements.py', MOD), ('db/fiscal/amortissements.py', '_resultat_avant_amort_bic'),
                                   ('db/fiscal/par_regime.py', MOD), ('db/fiscal/par_regime.py', 'get_synthese_fiscale_v2'),

                                   ('services/export_depenses_comptable.py', MOD),
                                   ('services/export_depenses_comptable.py', 'lire_lignes_fiscales')},
    '_calcul_charges_bien': {('db/fiscal/_commun.py', DEF), ('db/fiscal/__init__.py', MOD), ('database.py', MOD),
                             ('db/fiscal/amortissements.py', MOD), ('db/fiscal/amortissements.py', '_resultat_avant_amort_bic'),
                             ('db/fiscal/par_regime.py', MOD), ('db/fiscal/par_regime.py', 'get_synthese_fiscale_v2')},

    'lire_prets_gratuits': {('db/biens_prets_gratuits.py', DEF), (MOTEUR, MOD), (MOTEUR, 'calculer_ir'),
                            ('db/constats_charges.py', MOD), ('db/constats_charges.py', '_collecter'),
                            ('db/fiscal/refs_2072.py', MOD), ('db/fiscal/refs_2072.py', '_immeubles_et_tiers'),
                            ('db/fiscal/par_regime.py', MOD), ('db/fiscal/par_regime.py', 'get_synthese_fiscale_v2'),

                            ('routes/depenses.py', MOD), ('routes/depenses.py', '_ids_depenses_bien_prete'),
                            ('routes/parametres.py', MOD), ('routes/parametres.py', '_rendre_portefeuille_fiche'),

                            ('db/factures_reparties.py', '_mention_pret_gratuit')},

    '_retirer_biens_prets': {(MOTEUR, DEF), (MOTEUR, 'calculer_ir')},

    '_totaux_240_261': {(MOTEUR, DEF), (MOTEUR, 'calculer_ir'), (IMM, MOD), (IMM, 'annexes_par_immeuble'),
                        (IMM, 'repartir_charges_communes')},

    'annexes_par_immeuble': {(IMM, DEF), ('db/fiscal/refs_2072.py', MOD), ('db/fiscal/refs_2072.py', '_immeubles_et_tiers')},
    'immeuble_du_bien': {(BI, DEF), (BI, 'biens_de_l_immeuble'), (IMM, MOD), (IMM, 'annexes_par_immeuble'),
                         (IMM, 'immeubles_du_cadre'),
                         (IMM, 'repartir_charges_communes'),
                         ('db/fiscal/refs_2072.py', MOD), ('db/fiscal/refs_2072.py', '_immeubles_et_tiers')},

    'repartir_charges_communes': {(IMM, DEF), ('db/fiscal/refs_2072.py', MOD), ('db/fiscal/refs_2072.py', '_immeubles_et_tiers')},

    'biens_sans_occupation': {('db/constats_charges.py', DEF), ('db/fiscal/refs_2072.py', MOD),
                              ('db/fiscal/refs_2072.py', '_immeubles_et_tiers')},

    'decision_statut_immeuble': {(IMM, DEF), (IMM, 'decisions_du_cadre')},
    'decisions_du_cadre': {(IMM, DEF), ('db/fiscal/refs_2072.py', MOD), ('db/fiscal/refs_2072.py', '_immeubles_et_tiers')},
    'rattachements_de': {(BI, DEF), (BI, 'refus_changement_societe'), (BI, 'etat_rattachement'),
                         (BI, 'valider_rattachement'),
                         ('db/fiscal/refs_2072.py', MOD), ('db/fiscal/refs_2072.py', '_immeubles_et_tiers')},

    '_detail_part_societe': {(MOTEUR, DEF), (MOTEUR, 'calculer_ir')},
}

_EXCLUS = ('tests/', 'Verifications/', 'scripts/', 'tools/', 'migrations/', '.venv')

def _fichiers_production():
    for chemin in sorted(APP.rglob('*.py')):
        rel = chemin.relative_to(APP).as_posix()
        if not rel.startswith(_EXCLUS):
            yield chemin, rel

def _references(noms):
    """Documentation retirée de la version publique."""
    trouves = {nom: set() for nom in noms}

    def visiter(noeud, fonction, rel):
        cibles = ()
        if isinstance(noeud, ast.Name):
            cibles = (noeud.id,)
        elif isinstance(noeud, ast.Attribute):
            cibles = (noeud.attr,)
        elif isinstance(noeud, ast.alias):
            cibles = (noeud.name,)
        for nom in cibles:
            if nom in trouves:
                trouves[nom].add((rel, fonction or MOD))
        suite = fonction
        if isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if noeud.name in trouves:
                trouves[noeud.name].add((rel, DEF))
            suite = fonction or noeud.name
        for enfant in ast.iter_child_nodes(noeud):
            visiter(enfant, suite, rel)

    for chemin, rel in _fichiers_production():
        try:
            arbre = ast.parse(chemin.read_text(encoding='utf-8-sig'))
        except SyntaxError:                                                    # pragma: no cover
            continue
        visiter(arbre, None, rel)
    return trouves

def test_les_lecteurs_d_une_regle_ir_ne_sont_references_que_par_la_liste_fermee():
    trouves = _references(LECTEURS_IR)
    intrus = {nom: sorted(refs - LECTEURS_IR[nom]) for nom, refs in trouves.items() if refs - LECTEURS_IR[nom]}
    assert intrus == {}, (
        "une fonction référence un lecteur de règle IR : elle recalcule au lieu de lire `calculer_ir` -> " + repr(intrus))

    assert (MOTEUR, 'calculer_ir') in trouves['lire_227'] and (MOTEUR, 'calculer_ir') in trouves['integrer_gestion_deleguee']
    assert all(trouves[nom] for nom in LECTEURS_IR), [nom for nom in LECTEURS_IR if not trouves[nom]]

def _acces_au_resultat_d_interets_emprunt(rel, fonction):
    """Documentation retirée de la version publique."""
    return _acces_dans_source((APP / rel).read_text(encoding='utf-8-sig'), fonction)

def _acces_dans_source(source, fonction):
    arbre = ast.parse(source)
    noeud_fonction = next(n for n in arbre.body if isinstance(n, ast.FunctionDef) and n.name == fonction)
    parent = {id(enfant): pere for pere in ast.walk(noeud_fonction) for enfant in ast.iter_child_nodes(pere)}
    acces = []
    for appel in ast.walk(noeud_fonction):
        if isinstance(appel, ast.Call) and getattr(appel.func, 'id', None) == 'interets_emprunt':
            pere = parent.get(id(appel))
            cle = (pere.slice.value if isinstance(pere, ast.Subscript) and pere.value is appel
                   and isinstance(pere.slice, ast.Constant) else None)
            acces.append(cle)
    return acces

@pytest.mark.parametrize('rel, fonction', [('db/fiscal/par_regime.py', '_points_emprunt'),
                                           ('db/fiscal/deficits_is.py', 'calculer_stock_deficits_is')])
def test_la_synthese_ne_lit_que_les_alertes_du_resultat_d_interets_emprunt(rel, fonction):
    """Documentation retirée de la version publique."""
    acces = _acces_au_resultat_d_interets_emprunt(rel, fonction)
    assert acces, (rel, fonction)
    assert acces == ['alertes'] * len(acces), (rel, fonction, acces)

def test_le_detecteur_d_acces_voit_une_lecture_du_tableau():
    """Documentation retirée de la version publique."""

    cles = _acces_dans_source("def f(c):\n    a = interets_emprunt(c)['alertes']\n    b = interets_emprunt(c)['tableau']\n"
                              "    d = interets_emprunt(c)\n", 'f')
    assert sorted(cles, key=str) == sorted(['alertes', 'tableau', None], key=str)

def _usages_du_resultat_de_paiements_datees(source, fonction):
    """Documentation retirée de la version publique."""
    arbre = ast.parse(source)
    noeud = next(n for n in arbre.body if isinstance(n, ast.FunctionDef) and n.name == fonction)
    parent = {id(enfant): pere for pere in ast.walk(noeud) for enfant in ast.iter_child_nodes(pere)}
    resultats = []
    for affectation in ast.walk(noeud):
        if not (isinstance(affectation, ast.Assign) and isinstance(affectation.value, ast.Call)
                and getattr(affectation.value.func, 'id', None) == 'paiements_datees_du_flux'):
            continue
        cibles = affectation.targets[0]
        if not (isinstance(cibles, ast.Tuple) and len(cibles.elts) == 3 and all(isinstance(e, ast.Name) for e in cibles.elts)):
            resultats.append({'forme': 'autre', 'ignores': [], 'usages': []})
            continue
        source_nom, par_date_nom, motif_nom = (e.id for e in cibles.elts)
        lus = [n.id for n in ast.walk(noeud) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)]
        usages = []
        for n in ast.walk(noeud):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id == par_date_nom:
                pere = parent.get(id(n))
                usages.append('iteration' if isinstance(pere, ast.For) and pere.iter is n else 'autre')
        ignores = [nom for nom in (source_nom, motif_nom) if nom.startswith('_') and nom not in lus]
        resultats.append({'forme': 'triplet', 'ignores': ignores, 'usages': usages,
                          'source_lue': source_nom in lus, 'motif_lu': motif_nom in lus})
    return resultats

def test_la_garde_d_exercice_clos_ne_lit_que_les_dates_du_resultat_de_paiements_datees_du_flux():
    """Documentation retirée de la version publique."""
    source = (APP / 'db/garde_exercice_clos.py').read_text(encoding='utf-8-sig')
    usages = _usages_du_resultat_de_paiements_datees(source, 'annees_exercices_clos_touchees')
    assert len(usages) == 1, usages
    u = usages[0]
    assert u['forme'] == 'triplet' and len(u['ignores']) == 2 and not u['source_lue'] and not u['motif_lu'], u
    assert u['usages'] and set(u['usages']) == {'iteration'}, u

def test_le_detecteur_d_usage_voit_un_montant_lu():
    """Documentation retirée de la version publique."""
    bon = "def f(c):\n    _s, par_date, _m = paiements_datees_du_flux(c)\n    for d in par_date:\n        pass\n"
    assert _usages_du_resultat_de_paiements_datees(bon, 'f') == [
        {'forme': 'triplet', 'ignores': ['_s', '_m'], 'usages': ['iteration'], 'source_lue': False, 'motif_lu': False}]
    mauvais = ("def f(c):\n    s, par_date, m = paiements_datees_du_flux(c)\n    total = sum(par_date.values())\n"
               "    for d in par_date:\n        pass\n    return s, m, par_date['2026-01-01']\n")
    u = _usages_du_resultat_de_paiements_datees(mauvais, 'f')[0]
    assert u['usages'].count('autre') == 2 and u['usages'].count('iteration') == 1 and u['ignores'] == []
    assert u['source_lue'] and u['motif_lu']
    assert _usages_du_resultat_de_paiements_datees("def f(c):\n    r = paiements_datees_du_flux(c)\n", 'f')[0]['forme'] == 'autre'

FAITS_DECLARES = 'db/faits_declares.py'
IMPORTS_ADMIS_DE_FAITS_DECLARES = {
    'db.declarations_deposees': {'date_iso', 'ligne_sql', 'lignes_sql'},
    'db.fiscal.exercice': {'bornes_exercice'},
    'db.fiscal.encaissements': {'charger_paiements', 'paiements_datees_du_flux', 'ventiler_flux_par_date'},
    'db.fiscal.creances': {'_montants_propres'},
    'db.fiscal.tva_echeance': {'TvaIllisible'},
    'db.fiscal.gestion_deleguee_fiscal': {'couverts_par_versement', 'recette_versement'},
    'db.gestion_deleguee': {'annee_du_versement'},

    'db.formes_juridiques': {'A_CONFIRMER', 'INDIVISION', 'PERSONNE_PHYSIQUE', 'entite_depose_2072',
                             'nature_fiscale_entite', 'est_location_meublee'},
}
_COLONNES_DE_MONTANT = ('loyer_hc_appele', 'charges_appelees', 'total_appele', 'total_encaisse_reel',
                        'report_mois_precedent', 'loyer_brut_encaisse', 'honoraires_gestionnaire', 'autres_retenues',
                        'montant_net_recu')

def _imports_du_projet(source):
    """Documentation retirée de la version publique."""
    trouves = {}
    for noeud in ast.walk(ast.parse(source)):
        if isinstance(noeud, ast.ImportFrom) and noeud.module and noeud.module.startswith('db'):
            trouves.setdefault(noeud.module, set()).update(a.name for a in noeud.names)
    return trouves

def _arithmetique_sur_colonne_de_montant(source):
    """Documentation retirée de la version publique."""
    lignes = []
    for noeud in ast.walk(ast.parse(source)):
        if isinstance(noeud, (ast.BinOp, ast.AugAssign)):
            if any(isinstance(n, ast.Constant) and n.value in _COLONNES_DE_MONTANT for n in ast.walk(noeud)):
                lignes.append(noeud.lineno)
    return lignes

def test_faits_declares_n_importe_des_moteurs_que_les_fonctions_enumerees():
    source = (APP / FAITS_DECLARES).read_text(encoding='utf-8-sig')
    assert _imports_du_projet(source) == IMPORTS_ADMIS_DE_FAITS_DECLARES

    assert _imports_du_projet("def f():\n    from db.fiscal.moteur_ir import calculer_ir\n") \
        == {'db.fiscal.moteur_ir': {'calculer_ir'}}

def test_faits_declares_ne_calcule_aucun_montant_a_partir_d_une_colonne():
    """Documentation retirée de la version publique."""
    assert _arithmetique_sur_colonne_de_montant((APP / FAITS_DECLARES).read_text(encoding='utf-8-sig')) == []
    mauvais = "def f(l):\n    return l['loyer_hc_appele'] + l.get('charges_appelees')\n"
    assert _arithmetique_sur_colonne_de_montant(mauvais) == [2]
    assert _arithmetique_sur_colonne_de_montant("def f(l):\n    t = 0\n    t += l['total_encaisse_reel']\n") == [3]

def test_les_fonctions_de_decision_de_la_garde_ne_referencent_aucun_lecteur_de_montant():
    """Documentation retirée de la version publique."""
    trouves = _references(['charger_paiements', 'ventiler_flux_par_date', '_montants_propres', 'recette_versement',
                           'couverts_par_versement', 'repartir_pour_annee', 'calculer_ir'])
    de_la_garde = {nom: sorted(f for rel, f in refs if rel == 'db/garde_exercice_clos.py') for nom, refs in trouves.items()}
    assert de_la_garde == {'charger_paiements': [MOD, 'annees_exercices_clos_touchees'], 'ventiler_flux_par_date': [],
                           '_montants_propres': [], 'recette_versement': [], 'couverts_par_versement': [],
                           'repartir_pour_annee': [], 'calculer_ir': []}

def test_le_detecteur_voit_un_intrus(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import tests.test_verrou_un_seul_calcul_ir as ce_module
    faux = tmp_path / 'vue_pirate.py'
    faux.write_text("from db.fiscal._commun import lire_227\n\n\ndef vue(c):\n    return lire_227(c, 'S', 2026)\n",
                    encoding='utf-8')
    monkeypatch.setattr(ce_module, '_fichiers_production', lambda: [(faux, 'db/fiscal/vue_pirate.py')])
    assert ce_module._references(['lire_227']) == {'lire_227': {('db/fiscal/vue_pirate.py', MOD),
                                                                ('db/fiscal/vue_pirate.py', 'vue')}}

TABLES_SOURCES = ('flux_financiers', 'depenses', 'travaux', 'emprunts', 'emprunt_echeances',
                  'constats_charges_non_recuperees', 'versements_gestionnaire',
                  'biens_prets_gratuits',

                  'factures_reparties',

                  'flux_paiements_details')

_MOTIF_TABLE = re.compile(r'\b(?:FROM|JOIN)\s+(?:main\s*\.\s*)?["\[`]?(' + '|'.join(TABLES_SOURCES) + r')(?![A-Za-z0-9_])', re.I)

SQL_AUTORISE = {

    MOTEUR: {'flux_financiers', 'depenses', 'travaux'},

    'db/biens_prets_gratuits.py': {'biens_prets_gratuits'},
    'db/fiscal/_commun.py': {'depenses'},

    'db/fiscal/encaissements.py': {'flux_financiers',
                                   'flux_paiements_details'},
    'db/fiscal/emprunts_fiscal.py': {'depenses', 'emprunts', 'emprunt_echeances'},
    'db/fiscal/gestion_deleguee_fiscal.py': {'depenses', 'flux_financiers'},
    'db/fiscal/copro_n1.py': {'depenses'},
    'db/constats_charges.py': {'constats_charges_non_recuperees', 'depenses', 'flux_financiers'},

    'db/fiscal/amortissements.py': {'flux_financiers', 'travaux'},

    'db/fiscal/creances.py': {'flux_financiers'},
    'db/fiscal/crl.py': {'flux_financiers'},
    'db/fiscal/rentabilite.py': {'flux_financiers', 'travaux'},
    'db/fiscal/par_regime.py': {'flux_financiers', 'travaux'},

    'db/fiscal/synthese_2044.py': {'flux_financiers'},
    'db/fiscal/refs_2072.py': {'depenses'},
    'db/fiscal_preparation.py': {'depenses'},
    'routes/fiscal.py': {'flux_financiers'},
    'services/couverture_reelle.py': {'flux_financiers', 'versements_gestionnaire', 'depenses'},
    'services/preparation_fiscale_assistee.py': {'flux_financiers', 'depenses'},

    'services/export_depenses_comptable.py': {'depenses', 'travaux'},

    'db/faits_declares.py': {'flux_financiers', 'versements_gestionnaire'},

    'db/garde_exercice_clos.py': {'flux_financiers'},

    'db/declarations_deposees.py': {'flux_financiers', 'versements_gestionnaire'},
}

VUES_IR = ('db/fiscal/associes.py', 'db/fiscal/export_fiscal.py', 'db/fiscal/refs_2072.py',
           'db/fiscal/synthese_2044.py', 'db/fiscal_preparation.py', 'routes/fiscal.py',
           'services/preparation_fiscale_assistee.py', 'services/preparation_fiscale_gestes.py',
           'db/fiscal/d2072_balance.py')

def _tables_citees(source):
    """Documentation retirée de la version publique."""
    arbre = ast.parse(source)
    docstrings = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            corps = noeud.body
            if (corps and isinstance(corps[0], ast.Expr) and isinstance(corps[0].value, ast.Constant)
                    and isinstance(corps[0].value.value, str)):
                docstrings.add(id(corps[0].value))
    tables = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Constant) and isinstance(noeud.value, str) and id(noeud) not in docstrings:
            tables.update(m.group(1).lower() for m in _MOTIF_TABLE.finditer(noeud.value))
    return tables

PERIMETRE_FISCAL = ('db/fiscal/', 'db/fiscal_preparation.py', 'routes/fiscal.py', 'db/constats_charges.py',
                    'services/preparation_fiscale', 'services/couverture_reelle.py',
                    'db/biens_prets_gratuits.py',
                    'services/export_depenses_comptable.py',

                    'db/faits_declares.py', 'db/garde_exercice_clos.py', 'db/declarations_deposees.py')

def test_le_sql_sur_les_tables_sources_est_une_liste_fermee_de_modules():
    en_trop = {}
    for chemin, rel in _fichiers_production():
        if not rel.startswith(PERIMETRE_FISCAL):
            continue
        tables = _tables_citees(chemin.read_text(encoding='utf-8-sig'))
        exces = tables - SQL_AUTORISE.get(rel, set())
        if exces:
            en_trop[rel] = sorted(exces)
    assert en_trop == {}, (
        "un module lit une table source d'un montant IR sans y être autorisé : si ce n'est pas un recalcul, "
        "ajoutez-le à SQL_AUTORISE avec sa raison ; sinon lisez `calculer_ir` -> " + repr(en_trop))
    for module in VUES_IR:
        assert SQL_AUTORISE.get(module, set()) <= {'flux_financiers', 'depenses'}, module

def test_la_table_des_prets_gratuits_n_est_lue_que_par_son_lecteur_unique():
    """Documentation retirée de la version publique."""
    ailleurs = sorted(rel for chemin, rel in _fichiers_production()
                      if rel != 'db/biens_prets_gratuits.py'
                      and 'biens_prets_gratuits' in _tables_citees(chemin.read_text(encoding='utf-8-sig')))
    assert ailleurs == [], "une requête sur la table des prêts hors du lecteur unique : " + repr(ailleurs)

    assert _tables_citees("x = 'SELECT 1 FROM biens_prets_gratuits p JOIN biens b ON 1'") == {'biens_prets_gratuits'}
    lecteur = (APP / 'db/biens_prets_gratuits.py').read_text(encoding='utf-8-sig')
    assert 'biens_prets_gratuits' in _tables_citees(lecteur)

def test_le_detecteur_sql_voit_les_formes_de_citation_et_la_table_des_factures_reparties():
    """Documentation retirée de la version publique."""
    assert _tables_citees("x = 'SELECT 1 FROM factures_reparties f'") == {'factures_reparties'}
    assert _tables_citees('x = \'SELECT 1 FROM "depenses" d\'') == {'depenses'}
    assert _tables_citees("x = 'SELECT 1 FROM main.depenses d'") == {'depenses'}
    assert _tables_citees("x = 'SELECT 1 FROM [depenses] d JOIN main . travaux t ON 1'") == {'depenses', 'travaux'}
    assert _tables_citees("x = 'SELECT 1 FROM `depenses` d'") == {'depenses'}
    assert _tables_citees("x = 'SELECT 1 FROM depenses_xxx d'") == set()
    assert _tables_citees("x = 'SELECT 1 FROM flux_paiements_details'") == {'flux_paiements_details'}

def test_aucun_module_du_perimetre_fiscal_ne_lit_la_table_des_factures_reparties():
    """Documentation retirée de la version publique."""
    citeurs = sorted(rel for chemin, rel in _fichiers_production() if rel.startswith(PERIMETRE_FISCAL)
                     and 'factures_reparties' in _tables_citees(chemin.read_text(encoding='utf-8-sig')))
    assert citeurs == [], citeurs
    assert all('factures_reparties' not in tables for tables in SQL_AUTORISE.values())
    assert 'factures_reparties' in TABLES_SOURCES

def test_le_detecteur_sql_voit_une_requete_de_trop():
    assert _tables_citees("x = 'SELECT 1 FROM depenses d JOIN travaux t ON 1'") == {'depenses', 'travaux'}
    assert _tables_citees("x = 'SELECT 1 FROM biens'") == set()
    assert _tables_citees("x = 'UPDATE depenses SET a = 1'") == set()

    assert _tables_citees("x = 'SELECT SUM(t.montant)' + ' FROM travaux t JOIN biens b ON 1'") == {'travaux'}
    assert _tables_citees("x = ('SELECT 1 ' f'FROM {y} d ' ' JOIN depenses e ON 1')") == {'depenses'}
    assert _tables_citees('def f():\n    """Lit FROM depenses (texte)."""\n    return 1\n') == set()

LECTURES_HORS_CALCUL = {

    ('db/fiscal/_commun.py', 'lire_229'): {'depenses'},

    ('db/fiscal/refs_2072.py', 'calculer_proposition_reintegration_copro'): {'depenses'},

    ('db/fiscal/synthese_2044.py', 'get_synthese_fiscale'): {'flux_financiers'},

    ('db/fiscal_preparation.py', '_collecter_depenses_par_categorie'): {'depenses'},

    ('db/fiscal/encaissements.py', 'encaisse_societe'): {'flux_financiers'},
    ('services/preparation_fiscale_assistee.py', '_compteurs_flux_visibles'): {'flux_financiers'},
    ('services/preparation_fiscale_assistee.py', '_depenses_sans_bien'): {'depenses'},

    ('db/fiscal/emprunts_fiscal.py', 'biens_couverts'): {'emprunts', 'emprunt_echeances'},

    ('routes/fiscal.py', 'fiscal_synthese'): {'flux_financiers'},

    ('db/biens_prets_gratuits.py', 'lire_prets_gratuits'): {'biens_prets_gratuits'},

    ('db/biens_prets_gratuits.py', 'lister_prets_du_bien'): {'biens_prets_gratuits'},

    ('db/fiscal/encaissements.py', 'charger_paiements'): {'flux_paiements_details', 'depenses'},
}

class _Trace:
    """Documentation retirée de la version publique."""

    def __init__(self):
        self.hors_calcul = set()
        self.dans_calcul = 0

    def installer(self, monkeypatch):
        reel = db_core.get_db
        trace = self

        def get_db_trace():
            conn = reel()
            conn.set_trace_callback(trace.sur_requete)
            return conn
        monkeypatch.setattr(db_core, 'get_db', get_db_trace)

    def sur_requete(self, requete):
        tables = {m.group(1).lower() for m in _MOTIF_TABLE.finditer(requete)}
        if not tables:
            return
        pile = traceback.extract_stack()
        fichiers = [Path(f.filename).resolve() for f in pile]

        if any(APP / MOTEUR == f and fr.name == 'calculer_ir' for fr, f in zip(pile, fichiers)):
            self.dans_calcul += 1
            return
        responsable = ('?', '?')
        for f, chemin in zip(reversed(pile), reversed(fichiers)):
            try:
                rel = chemin.relative_to(APP).as_posix()
            except ValueError:
                continue
            if rel.startswith('tests/') or rel == 'db/core.py':
                continue
            responsable = (rel, f.name)
            break
        if not responsable[0].startswith(PERIMETRE_FISCAL):
            return
        for table in tables:
            self.hors_calcul.add((responsable[0], responsable[1], table))

def _vues_d_une_societe_ir(id_societe):
    """Documentation retirée de la version publique."""
    get_synthese_2044(id_societe, ANNEE)
    get_synthese_2072(id_societe, ANNEE)
    calculer_repartition_resultat(id_societe, ANNEE)
    generer_export_fiscal(ANNEE, id_societe)
    get_synthese_fiscale_v2(ANNEE, id_societe)
    get_synthese_fiscale_v2(ANNEE)
    get_synthese_fiscale(ANNEE)
    from db.fiscal_preparation import get_preparation_fiscale
    get_preparation_fiscale(id_societe, ANNEE)

    from db.fiscal import d2072_balance
    d2072_balance.calculer_depuis_la_balance(id_societe, ANNEE)
    d2072_balance.valeurs_flux(id_societe, ANNEE)

def test_a_l_execution_les_vues_ir_ne_lisent_les_tables_sources_que_dans_le_calcul_unique(semis, app_test, monkeypatch):
    _societe(semis, 'SOC-VIDE', '')
    _bien(semis, 'BIEN-VIDE', 'SOC-VIDE')
    _locataire(semis, 'LOC-VIDE', 'BIEN-VIDE')
    _flux(semis, 'LOC-VIDE', '2026-03', '2026-03-05')
    _depense(semis, 'D-VIDE', 'Assurance PNO', 12000, '2026-04-01', 'BIEN-VIDE')

    from db import balance_importee
    from tests.ec1a_outils import exercice as semer_exercice
    from tests.ec1a_outils import lecture
    semer_exercice(semis, f'{ANNEE}-01-01', f'{ANNEE}-12-31', statut='ouvert', id_societe=SOC)
    conn = lecture(semis)
    try:
        balance_importee.importer_saisie(conn, SOC, f'EX-{SOC}-{ANNEE}-01-01', 'cloture',
                                         [('706100', 'x', '0,00', '10200,00'), ('512000', 'x', '10200,00', '0,00')])
        conn.commit()
    finally:
        conn.close()
    trace = _Trace()
    trace.installer(monkeypatch)
    from db.fiscal import d2072_balance
    calcul_2072 = d2072_balance.calculer_depuis_la_balance(SOC, ANNEE)
    assert isinstance(calcul_2072, d2072_balance.Calcul2072)
    assert calcul_2072.calcul_flux is not None and [i.code for i in calcul_2072.entrees.immeubles]
    _vues_d_une_societe_ir(SOC)
    _vues_d_une_societe_ir('SOC-VIDE')

    for url in (f'/fiscal?societe={SOC}&annee={ANNEE}', f'/fiscal?societe=SOC-VIDE&annee={ANNEE}',
                f'/fiscal/consolidee?annee={ANNEE}', f'/fiscal/preparation?annee={ANNEE}'):
        assert app_test.get(url).status_code == 200, url
    assert trace.dans_calcul > 0
    inconnues = sorted(x for x in trace.hors_calcul if x[:2] not in LECTURES_HORS_CALCUL
                       or x[2] not in LECTURES_HORS_CALCUL[x[:2]])
    assert inconnues == [], "lecture d'une table source hors du calcul unique : " + repr(inconnues)

TABLES_VOISINES_HORS_SOURCES = {
    'documents_flux': "liens de documents vers un flux : aucun montant (clé étrangère vers flux_financiers)",
    '_orphelins_depenses_fk_p3': "journal de la migration d'intégrité FK P3 (db/schema.py) : lignes orphelines mises de côté, "
                                 "jamais lue par un calcul",
    'factures_loyer': "factures de loyer émises (TVA-LOY, db/factures_loyer.py) : copie figée HT, TVA et TTC de l'échéance, "
                      "lue seulement par son module et pour imprimer avis et quittances ; jamais lue par un calcul fiscal",
    'factures_loyer_flux': "liens d'une facture de loyer vers les id_transaction de ses flux : aucun montant",
    'biens_prets_occupants': "personnes d'un prêt gratuit (db/prets_occupants.py) : noms, lien et associé, aucun montant ni date de "
                             "prêt ; lue pour les cadres de la 2072 et la fiche du bien, jamais par `calculer_ir`",
}

def _voisines_non_classees(conn):
    """Documentation retirée de la version publique."""
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
    voisines = set()
    for table in tables:
        cibles = {r[2] for r in conn.execute(f'PRAGMA foreign_key_list("{table}")')}
        if (cibles & set(TABLES_SOURCES) or any(table.startswith(s + '_') for s in TABLES_SOURCES)
                or 'depense' in table or 'facture' in table):
            voisines.add(table)
    return sorted(t for t in voisines if t not in TABLES_SOURCES and t not in TABLES_VOISINES_HORS_SOURCES), voisines

def test_toute_table_voisine_d_une_table_source_est_classee(db_test):
    conn = sqlite3.connect(db_test)
    try:
        non_classees, voisines = _voisines_non_classees(conn)
    finally:
        conn.close()
    assert non_classees == [], ("table voisine d'une table source, non classée : ajoutez-la à TABLES_SOURCES "
                                "(avec le SQL_AUTORISE de ses lecteurs) ou à TABLES_VOISINES_HORS_SOURCES (avec sa raison) "
                                "-> " + repr(non_classees))

    assert {'factures_reparties', 'flux_paiements_details', 'documents_flux'} <= voisines

def test_le_meta_test_voit_une_table_de_parts_non_classee(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        conn.execute("CREATE TABLE depenses_parts (id TEXT PRIMARY KEY, id_depense TEXT REFERENCES depenses(id_depense))")
        non_classees, _ = _voisines_non_classees(conn)
    finally:
        conn.close()
    assert non_classees == ['depenses_parts']

from tests.test_detail_par_bien_m3 import _groupe, _semer_lmnp  # noqa: E402

def _vue(regime, id_soc):
    return get_synthese_fiscale_v2(ANNEE, id_soc)['societes'][0]

@pytest.mark.parametrize('regime', ['LMNP', 'LMP', 'IS'])
def test_depenses_hors_bien_egale_total_moins_somme_des_lignes(db_test, regime):
    """Documentation retirée de la version publique."""
    id_soc = 'SOC-M4-' + regime
    _semer_lmnp(db_test, id_soc, regime)
    _societe(db_test, 'SOC-M4-ETR')
    _bien(db_test, 'BIEN-M4-ETR', 'SOC-M4-ETR')
    _sql(db_test, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
                  "recuperable, archive) VALUES ('D-M4-ETR', '2026-05-01', 'Frais bancaires', 'Libelle', 7000, ?, "
                  "'BIEN-M4-ETR', 0, 0)", (id_soc,))
    vue = _vue(regime, id_soc)
    ancienne_difference = vue['totaux']['charges_deductibles'] - sum(l['total_charges'] for l in vue['lignes'])
    assert vue['depenses_hors_bien'] == ancienne_difference == 12000

@pytest.mark.parametrize('regime', ['LMNP', 'LMP', 'IS', 'Micro-foncier', 'IR'])
def test_toute_vue_de_societe_porte_la_cle_depenses_hors_bien(semis, regime):
    _societe(semis, 'SOC-M4-R', regime)
    _bien(semis, 'BIEN-M4-R', 'SOC-M4-R')
    _sql(semis, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
                "recuperable, archive) VALUES ('D-M4-R', '2026-04-01', 'Frais bancaires', 'Libelle', 4200, "
                "'SOC-M4-R', NULL, 0, 0)")
    vue = _vue(regime, 'SOC-M4-R')

    assert vue['depenses_hors_bien'] == (0 if regime in ('IR', 'Micro-foncier') else 4200)
    sans = _vue(regime, SOC)
    assert isinstance(sans['depenses_hors_bien'], int)

def test_le_detail_par_bien_lit_la_cle_et_non_une_difference(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.fiscal.par_regime as par_regime
    _semer_lmnp(db_test, 'SOC-M4-LMNP', 'LMNP')
    reel = par_regime.get_synthese_fiscale_v2

    def falsifie(*args, **options):
        resultat = reel(*args, **options)
        for societe in resultat['societes']:
            societe['depenses_hors_bien'] = 777
        return resultat
    monkeypatch.setattr(par_regime, 'get_synthese_fiscale_v2', falsifie)
    groupe = _groupe(get_synthese_fiscale(ANNEE), 'SOC-M4-LMNP')
    (part,) = [l for l in groupe['lignes'] if l['est_part_societe']]
    assert part['cases']['autres'] == 777 and part['total_charges'] == 777 and part['revenu_net'] == -777

def test_les_cles_de_par_bien_sont_la_cle_vide_et_les_biens_de_la_societe(semis):
    """Documentation retirée de la version publique."""
    from db.fiscal.moteur_ir import calculer_ir
    _societe(semis, 'SOC-M4-AUTRE')
    _bien(semis, 'BIEN-M4-ETRANGER', 'SOC-M4-AUTRE')
    _locataire(semis, 'LOC-M4-ETR', 'BIEN-M4-ETRANGER')
    _flux(semis, 'LOC-M4-ETR', '2026-02', '2026-02-05')
    _depense(semis, 'D-M4-ETR1', 'Assurance PNO', 7700, '2026-07-01', 'BIEN-M4-ETRANGER')
    _depense(semis, 'D-M4-ETR2', 'Taxe foncière', 4400, '2026-10-05', 'BIEN-M4-ETRANGER', part_teom=0)
    _depense(semis, 'D-M4-ETR3', 'Frais de gestion', 1000, '2026-10-06', 'BIEN-M4-ETRANGER')
    _sql(semis, "INSERT INTO travaux (id_travaux, id_bien, date_debut, date_fin, description, montant_ttc, statut, "
                "deductible, archive, date_paiement, amortissable) VALUES ('T-M4-ETR', 'BIEN-M4-ETRANGER', "
                "'2026-02-01', '2026-03-10', 'Chantier', 50000, 'Terminé', 1, 0, '2026-03-15', 0)")
    _sql(semis, "INSERT INTO constats_charges_non_recuperees (id_societe, id_bien, id_locataire, annee, motif, "
                "date_evenement, montant, date_saisie) VALUES (?, 'BIEN-M4-ETRANGER', NULL, ?, 'vacance', "
                "'2026-12-31', 2200, '2026-12-31')", (SOC, ANNEE))
    biens = {r[0] for r in _sql(semis, "SELECT id_bien FROM biens WHERE id_societe = ?", (SOC,))}
    cles = set(calculer_ir(SOC, ANNEE)['par_bien'])
    assert biens == {B1, B2, 'BIEN-M1-3'} and cles == biens | {''}

    groupe = _groupe(get_synthese_fiscale(ANNEE), SOC)
    assert {l['id_bien'] for l in groupe['lignes']} == biens | {''}
    (part,) = [l for l in groupe['lignes'] if l['est_part_societe']]
    assert part['cases']['223'] == 7700 and part['cases']['227'] == 4400 and part['cases']['225'] == 2200

def test_une_seule_fonction_de_formatage_des_montants_pour_les_messages():
    import db.fiscal as fiscal
    import db.fiscal.refs_2072 as refs_2072
    from db.fiscal._commun import euros_fr
    assert refs_2072._format_euros_fr is euros_fr and fiscal._format_euros_fr is euros_fr
    assert euros_fr(123456) == '1 234,56 €' and euros_fr(-5) == '-0,05 €'
    assert euros_fr(0) == '0,00 €' and euros_fr(100000000) == '1 000 000,00 €'
