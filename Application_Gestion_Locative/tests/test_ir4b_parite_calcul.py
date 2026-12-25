"""Documentation retirée de la version publique."""
import copy
import json
import os
import sqlite3
import subprocess

import pytest

from db.fiscal._commun import lire_227
from db.fiscal.moteur_ir import calculer_ir
from tests.ir4_outils import N, SOC
from tests.ir4b_outils import SEMIS

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERENCE = os.path.join(APP, 'tests', 'data', 'ir4b_reference_base.json')
CLES_EXISTANTES = ('annee', 'id_societe', 'lignes', 'par_bien', 'tresorerie_par_bien', 'reste_arrondi', 'temoins')
CODE_POINT = 'charges_societe_a_affecter'
TEXTE_T_K = ("Charges sans bien ({montant}) dans une société qui prête un bien gratuitement : elles restent déduites en "
             "entier, sans retirer la part du bien prêté, qui n'est pas déductible. Affectez à son bien chaque "
             "dépense qui ne concerne qu'un bien, et au bien prêté celles qui ne concernent que lui : elles ne "
             "seront plus déduites pour la période du prêt. Pour une charge commune à plusieurs biens, répartissez-la "
             "entre les biens (Dépenses, bouton « Répartir une facture ») : la part du bien prêté ne sera plus "
             "déduite pour la période du prêt. Pour la période du prêt, la taxe foncière, l'assurance, la "
             "copropriété et les intérêts sont retirés au prorata des jours prêtés, quelle que soit leur date de "
             "paiement ; les travaux et les frais de gestion (hors honoraires du gestionnaire) payés pendant le prêt "
             "sont retirés en entier, ceux payés en dehors restent déduits.")

def _json_pur(valeur):
    """Documentation retirée de la version publique."""
    if valeur is None or isinstance(valeur, (bool, int, str)):
        return valeur
    if isinstance(valeur, float):
        return repr(valeur)
    if isinstance(valeur, dict):
        assert all(isinstance(cle, str) for cle in valeur)
        return {cle: _json_pur(v) for cle, v in valeur.items()}
    if isinstance(valeur, (list, tuple)):
        return [_json_pur(v) for v in valeur]
    if isinstance(valeur, (set, frozenset)):
        return sorted(_json_pur(v) for v in valeur)
    raise TypeError(type(valeur).__name__)

def _euros(centimes):
    signe = '-' if centimes < 0 else ''
    c = abs(centimes)
    return f"{signe}{c // 100:,}".replace(',', '\xa0') + f",{c % 100:02d}\xa0€"

def _reference():
    with open(REFERENCE, encoding='utf-8') as f:
        return json.load(f)

def _poser_texte_t_k(valeur):
    """Documentation retirée de la version publique."""
    nombre = 0
    if isinstance(valeur, dict):
        if valeur.get('code') == CODE_POINT:
            assert 'rien n\'est retiré au hasard' in valeur['message']
            valeur['message'] = TEXTE_T_K.format(montant=_euros(valeur['montant']))
            nombre += 1
        for v in valeur.values():
            nombre += _poser_texte_t_k(v)
    elif isinstance(valeur, list):
        for v in valeur:
            nombre += _poser_texte_t_k(v)
    return nombre

def test_la_reference_est_ecrite_sur_un_ancetre_de_la_tete():
    base = _reference()['base']
    hors_depot = subprocess.run(['git', 'rev-parse', '--git-dir'], cwd=APP, stdin=subprocess.DEVNULL,
                                capture_output=True, creationflags=0x00000040, timeout=60)
    if hors_depot.returncode != 0:
        pytest.skip("pas de dépôt git ici (copie `git archive`) : la filiation de la référence n'est pas vérifiable")
    connu = subprocess.run(['git', 'cat-file', '-e', base + '^{commit}'], cwd=APP, stdin=subprocess.DEVNULL,
                           capture_output=True, creationflags=0x00000040, timeout=60)
    if connu.returncode != 0:
        pytest.skip(f"le commit de base {base} de la référence est absent de ce dépôt (dépôt publié à un seul commit, "
                    "sans l'historique du projet) : la filiation n'est vérifiable que dans le dépôt du projet")
    resultat = subprocess.run(['git', 'merge-base', '--is-ancestor', base, 'HEAD'], cwd=APP, stdin=subprocess.DEVNULL,
                              capture_output=True, creationflags=0x00000040, timeout=60)
    assert resultat.returncode == 0, (
        f"la base {base} de la référence n'est pas un ancêtre de la tête : régénérez `tests/data/ir4b_reference_base.json` "
        "par `python -I -X utf8 tests/ir4b_ecrire_reference.py` sur la base NUE (amendement A1, point 9)")

def test_la_reference_porte_les_trois_semis_et_les_clefs_attendues():
    parite = _reference()['parite']
    assert sorted(parite) == ['P-1', 'P-2', 'P-3'] == sorted(SEMIS)
    for nom in parite:
        assert tuple(sorted(parite[nom]['calculer_ir'])) == tuple(sorted(CLES_EXISTANTES))

@pytest.mark.parametrize('nom', ['P-1', 'P-2', 'P-3'])
def test_v8_parite_de_calculer_ir_et_de_lire_227(db_test, nom):
    attendu = copy.deepcopy(_reference()['parite'][nom])
    SEMIS[nom](db_test)
    calcul = calculer_ir(SOC, N)

    assert set(calcul) == set(CLES_EXISTANTES) | {'charges_societe'}
    remplaces = _poser_texte_t_k(attendu['calculer_ir'])
    for cle in CLES_EXISTANTES:
        assert _json_pur(calcul[cle]) == attendu['calculer_ir'][cle], cle
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        l227 = lire_227(conn, SOC, N)
    finally:
        conn.close()
    assert set(l227) == set(attendu['lire_227']) | {'lignes'}
    for cle, valeur in attendu['lire_227'].items():
        assert _json_pur(l227[cle]) == valeur, f'lire_227[{cle}]'

    assert remplaces == 1

def test_la_comparaison_echoue_si_un_chiffre_bouge(db_test):
    """Documentation retirée de la version publique."""
    attendu = copy.deepcopy(_reference()['parite']['P-1'])
    SEMIS['P-1'](db_test)
    calcul = calculer_ir(SOC, N)
    attendu['calculer_ir']['par_bien']['']['221'] += 1
    assert _json_pur(calcul['par_bien']) != attendu['calculer_ir']['par_bien']
