"""Documentation retirée de la version publique."""
import logging
import os
import tempfile

from PIL import Image, ImageOps

from db.recovery_bundle import DOSSIER_COPIES
from helpers import chemin_document_confine

COTE_MAX = 960
PIXELS_MAX = 80_000_000
FORMATS_LUS = ('JPEG', 'PNG', 'GIF', 'WEBP', 'BMP')

def version_photo(original):
    """Documentation retirée de la version publique."""
    etat = os.stat(original)
    return f'{etat.st_mtime_ns:x}-{etat.st_size:x}'

def _chemin_copie(original, racine):
    relatif = os.path.relpath(original, os.path.realpath(racine))
    return chemin_document_confine(
        os.path.join(os.path.dirname(relatif), DOSSIER_COPIES, os.path.basename(relatif) + '.jpg'), racine=racine)

def _a_jour(copie, original):
    return os.path.isfile(copie) and os.stat(copie).st_mtime_ns == os.stat(original).st_mtime_ns

def miniature(original, racine):
    """Documentation retirée de la version publique."""
    provisoire = copie = None
    try:
        copie = _chemin_copie(original, racine)
        if _a_jour(copie, original):
            return copie
        date = os.stat(original).st_mtime_ns
        with Image.open(original, formats=FORMATS_LUS) as ouverte:
            if ouverte.width * ouverte.height > PIXELS_MAX:
                return None

            ouverte.draft(None, tuple(max(1, c * COTE_MAX // max(ouverte.size)) for c in ouverte.size))
            droite = ImageOps.exif_transpose(ouverte).convert('RGBA')
        droite.thumbnail((COTE_MAX, COTE_MAX))
        propre = Image.new('RGB', droite.size, 'white')
        propre.paste(droite, mask=droite.getchannel('A'))
        os.makedirs(os.path.dirname(copie), exist_ok=True)
        descripteur, provisoire = tempfile.mkstemp(dir=os.path.dirname(copie), suffix='.tmp')
        with os.fdopen(descripteur, 'wb') as sortie:
            propre.save(sortie, 'JPEG', quality=80, optimize=True)
        os.utime(provisoire, ns=(date, date))
        os.replace(provisoire, copie)
        return copie
    except Exception as erreur:
        logging.warning('Petite copie de photo impossible (%s) : %s', original, erreur)

        try:
            return copie if copie and _a_jour(copie, original) else None
        except OSError:
            return None
    finally:
        if provisoire and os.path.exists(provisoire):
            try:
                os.remove(provisoire)
            except OSError:
                logging.warning('Fichier provisoire de photo non retiré : %s', provisoire)

def effacer_miniature(original, racine):
    """Documentation retirée de la version publique."""
    try:
        os.remove(_chemin_copie(original, racine))
    except (OSError, ValueError):
        pass
