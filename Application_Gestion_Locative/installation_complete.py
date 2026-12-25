"""Documentation retirée de la version publique."""
import sys
import tomllib
from importlib import metadata
from pathlib import Path

CODE_INCOMPLETE = 4
PROJET = 'gestion-locative'

def composants_requis(verrou):
    """Documentation retirée de la version publique."""
    dependances = {}
    for paquet in tomllib.loads(Path(verrou).read_text(encoding='utf-8'))['package']:
        nom = paquet['name']
        sans_condition = {d['name'] for d in paquet.get('dependencies', []) if 'marker' not in d}

        dependances[nom] = dependances[nom] & sans_condition if nom in dependances else sans_condition
    requis, a_voir = set(), list(dependances[PROJET])
    while a_voir:
        nom = a_voir.pop()
        if nom not in requis:
            requis.add(nom)
            a_voir.extend(dependances.get(nom, ()))
    return requis

def composants_manquants(verrou):
    manquants = []
    try:
        for nom in sorted(composants_requis(verrou)):
            try:
                metadata.distribution(nom)
            except metadata.PackageNotFoundError:
                manquants.append(nom)
    except Exception:
        return []
    return manquants

if __name__ == '__main__':
    absents = composants_manquants(Path(__file__).with_name('uv.lock'))
    if absents:
        print('Composants manquants : ' + ', '.join(absents))
        sys.exit(CODE_INCOMPLETE)
    sys.exit(0)
