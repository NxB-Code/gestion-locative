"""Documentation retirée de la version publique."""
import hashlib
import inspect
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
os.chdir(APP)

CLES_CALCUL = ('annee', 'id_societe', 'lignes', 'par_bien', 'tresorerie_par_bien', 'reste_arrondi', 'temoins')
FONCTIONS_V10 = ('_collecter', '_intervalles_bien', 'jours_vacants')
SORTIE = os.path.join(APP, 'tests', 'data', 'ir4b_reference_base.json')

def _jsonable(valeur, chemin='$'):
    """Documentation retirée de la version publique."""
    if valeur is None or isinstance(valeur, (bool, int, str)):
        return valeur
    if isinstance(valeur, float):
        return repr(valeur)
    if isinstance(valeur, dict):
        for cle in valeur:
            if not isinstance(cle, str):
                raise TypeError(f'clé non texte en {chemin} : {cle!r}')
        return {cle: _jsonable(v, f'{chemin}.{cle}') for cle, v in valeur.items()}
    if isinstance(valeur, (list, tuple)):
        return [_jsonable(v, f'{chemin}[{i}]') for i, v in enumerate(valeur)]
    if isinstance(valeur, (set, frozenset)):
        return sorted(_jsonable(v, chemin) for v in valeur)
    raise TypeError(f'type {type(valeur).__name__} inattendu en {chemin}')

def _base_neuve(dossier, numero):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core
    chemin = os.path.join(dossier, f'base{numero}', 'données', 'gestion.db')
    os.makedirs(os.path.dirname(chemin))
    db_core.DB_PATH = chemin
    database.DB_PATH = chemin
    database.init_db()
    return chemin

def _parite():
    from db.fiscal._commun import lire_227
    from db.fiscal.moteur_ir import calculer_ir
    from tests.ir4b_outils import SEMIS
    from tests.ir4_outils import N, SOC
    sortie = {}
    with tempfile.TemporaryDirectory(prefix='ir4b_ref_') as dossier:
        for numero, (nom, semer) in enumerate(sorted(SEMIS.items())):
            chemin = _base_neuve(dossier, numero)
            semer(chemin)
            calcul = calculer_ir(SOC, N)
            manquantes = [c for c in CLES_CALCUL if c not in calcul]
            if manquantes:
                raise KeyError(f'{nom} : clés absentes de calculer_ir : {manquantes}')
            conn = sqlite3.connect(chemin)
            conn.row_factory = sqlite3.Row
            try:
                l227 = lire_227(conn, SOC, N)
            finally:
                conn.close()
            sortie[nom] = {'calculer_ir': {c: _jsonable(calcul[c], c) for c in CLES_CALCUL},
                           'lire_227': _jsonable(l227, 'lire_227')}
    return sortie

def _empreintes_et_compte():
    import db.constats_charges as cc
    empreintes = {}
    for nom in FONCTIONS_V10:
        source = inspect.getsource(getattr(cc, nom))
        empreintes[nom] = hashlib.sha256(source.encode('utf-8')).hexdigest()
    with open(cc.__file__, 'rb') as f:
        texte = f.read().decode('utf-8')
    return empreintes, {'depenses': texte.count('depenses'), 'flux_financiers': texte.count('flux_financiers')}

def main():
    base = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=APP, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          check=True).stdout.strip()
    empreintes, compte = _empreintes_et_compte()
    reference = {'base': base, 'parite': _parite(), 'empreintes_v10': empreintes, 'compte_v10': compte}
    texte = json.dumps(reference, ensure_ascii=False, sort_keys=True, indent=1) + '\n'
    os.makedirs(os.path.dirname(SORTIE), exist_ok=True)
    with open(SORTIE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(texte)
    print(f'écrit : {SORTIE} ({len(texte)} caractères, base {base})')

if __name__ == '__main__':
    main()
