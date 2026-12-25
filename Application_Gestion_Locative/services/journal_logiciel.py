"""Documentation retirée de la version publique."""
import contextlib
import importlib.util
import logging
import os
import re
import sys
from logging.handlers import RotatingFileHandler

VARIABLE_CHEMIN = 'GESTION_LOCATIVE_JOURNAL_ERREURS'
MARQUE_FICHIER = '_journal_app_errors'
MARQUE_CONSOLE = '_journal_console'
FORMAT = '%(asctime)s %(levelname)s %(name)s %(message)s'

_DOSSIER_APPLICATION = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_APPARTENANCE = {}
_SEQUENCE_ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')

def _flux_console():
    """Documentation retirée de la version publique."""
    return sys.stderr

class _GestionnaireConsole(logging.StreamHandler):
    """Documentation retirée de la version publique."""

    def __init__(self):
        logging.Handler.__init__(self)

    @property
    def stream(self):
        return _flux_console()

class _FormatConsole(logging.Formatter):
    """Documentation retirée de la version publique."""

    def format(self, record):
        return _SEQUENCE_ANSI.sub('', super().format(record))

def _dans_l_application(chemin):
    """Documentation retirée de la version publique."""
    racine = os.path.normcase(os.path.abspath(_DOSSIER_APPLICATION))
    cible = os.path.normcase(os.path.abspath(chemin))
    if 'site-packages' in cible.split(os.sep):
        return False
    return os.path.commonpath([racine, cible]) == racine

def _module_de_l_application(premier):
    """Documentation retirée de la version publique."""
    if premier not in _APPARTENANCE:
        try:
            spec = importlib.util.find_spec(premier)
            if spec is None:
                chemins = []
            elif spec.origin and os.path.isabs(spec.origin):
                chemins = [spec.origin]
            else:
                chemins = list(spec.submodule_search_locations or [])
            _APPARTENANCE[premier] = any(_dans_l_application(c) for c in chemins)
        except Exception:  # noqa: BLE001 — un filtre de journal ne lève jamais
            _APPARTENANCE[premier] = False
    return _APPARTENANCE[premier]

class _FiltreFichier(logging.Filter):
    """Documentation retirée de la version publique."""

    def __init__(self, nom_app):
        super().__init__()
        self._noms_toujours = {'root', '__main__', nom_app}

    def filter(self, record):
        if record.levelno >= logging.ERROR or record.name in self._noms_toujours:
            return True
        return _module_de_l_application(record.name.split('.')[0])

def gestionnaires_marques():
    """Documentation retirée de la version publique."""
    return [h for h in logging.getLogger().handlers
            if getattr(h, MARQUE_FICHIER, False) or getattr(h, MARQUE_CONSOLE, False)]

def retirer_gestionnaires():
    """Documentation retirée de la version publique."""
    racine = logging.getLogger()
    for gestionnaire in gestionnaires_marques():
        racine.removeHandler(gestionnaire)
        gestionnaire.close()

@contextlib.contextmanager
def racine_preservee():
    """Documentation retirée de la version publique."""
    racine = logging.getLogger()
    avant = list(racine.handlers)
    try:
        yield
    finally:
        for gestionnaire in list(racine.handlers):
            if gestionnaire not in avant:
                racine.removeHandler(gestionnaire)
                gestionnaire.close()
        racine.handlers[:] = avant

def installer_journal(app, chemin_par_defaut):
    """Documentation retirée de la version publique."""
    retirer_gestionnaires()
    racine = logging.getLogger()

    console = _GestionnaireConsole()
    setattr(console, MARQUE_CONSOLE, True)
    console.setFormatter(_FormatConsole(FORMAT))
    racine.addHandler(console)

    fichier = RotatingFileHandler(
        os.environ.get(VARIABLE_CHEMIN) or chemin_par_defaut,
        maxBytes=1_048_576,
        backupCount=5,
        encoding='utf-8',
    )
    setattr(fichier, MARQUE_FICHIER, True)
    fichier.setFormatter(logging.Formatter(FORMAT))
    racine.addHandler(fichier)

    debug = (os.getenv('FLASK_DEBUG_LEVEL', '') or '').strip().upper() == 'DEBUG'
    niveau = logging.DEBUG if debug else logging.INFO
    fichier.setLevel(niveau)
    app.logger.setLevel(niveau)
    fichier.addFilter(_FiltreFichier(app.logger.name))
    return fichier
