"""Documentation retirée de la version publique."""
import importlib.util
import sys
from pathlib import Path

import pytest

_RACINE = Path(__file__).resolve().parents[2]
_GENERATEUR = _RACINE / 'Demo' / 'generer_jeu_demo.py'

REFUS_BASE_DU_LOGICIEL = 'base reelle du logiciel'
REFUS_BASE_DU_DOSSIER_VALIDE = "celui d'une base du dossier"

REEL = (r'C:\Profils\exemple\Desktop\Projets\Gestion locative (principal)'
        r'\Application_Gestion_Locative\{dossier}\gestion.db')

@pytest.fixture(scope='module')
def gen():
    spec = importlib.util.spec_from_file_location('generer_jeu_demo', _GENERATEUR)
    module = importlib.util.module_from_spec(spec)
    sys.modules['generer_jeu_demo'] = module
    spec.loader.exec_module(module)
    return module

@pytest.mark.skipif(sys.platform != 'win32', reason='chemin Windows litteral (lettre de lecteur, antislashs)')
@pytest.mark.parametrize('dossier', ['données', 'donnees'])
def test_refuse_la_base_reelle_chemin_windows_litteral(gen, dossier):
    """Documentation retirée de la version publique."""
    chemin = REEL.format(dossier=dossier)
    motif = f'{REFUS_BASE_DU_LOGICIEL}|{REFUS_BASE_DU_DOSSIER_VALIDE}'

    with pytest.raises(gen.RefusCheminReel, match=motif):
        gen.verifier_chemin_cible(chemin)
    with pytest.raises(gen.RefusCheminReel, match=motif):
        gen.verifier_chemin_cible(chemin, remplacer=True)
