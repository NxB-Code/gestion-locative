"""Documentation retirée de la version publique."""
import os
import ntpath
import uuid
import re
import math
import unicodedata
import logging
from datetime import datetime
from werkzeug.utils import secure_filename
from services.refus_metier import RefusMetier
from database import UPLOAD_DIR



def get_base_url():
    """Documentation retirée de la version publique."""
    base = os.environ.get('APP_BASE_URL', '').rstrip('/')
    if base:
        return base
    try:
        from flask import request as _req
        return _req.host_url.rstrip('/')
    except RuntimeError:
        return 'http://localhost:5000'


def adresse_des_documents():
    """Documentation retirée de la version publique."""
    port = os.environ.get('GESTION_LOCATIVE_PORT', '').strip() or '5000'
    return os.environ.get('APP_BASE_URL', '').rstrip('/') or f'http://localhost:{port}'


ALLOWED_EXTENSIONS = {'pdf', 'jpg', 'jpeg', 'png', 'docx', 'doc', 'xlsx', 'xls', 'txt'}
MAX_UPLOAD_MB      = 20

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def est_nom_reserve_windows(segment):
    """Documentation retirée de la version publique."""
    reserve = str(segment).split('.')[0].rstrip(' ').upper()
    return (reserve in {'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$'}
            or re.fullmatch(r'(COM|LPT)[0-9¹²³]', reserve) is not None)


def _valider_segment_document(segment):
    """Documentation retirée de la version publique."""
    if segment is None:
        raise ValueError('Dossier documentaire non autorisé.')
    segment = str(segment)
    if (not segment or segment in {'.', '..'} or segment.endswith((' ', '.'))
            or any(ord(c) < 32 or c in '/\\:<>"|?*' for c in segment)
            or est_nom_reserve_windows(segment)):
        raise ValueError('Dossier documentaire non autorisé.')
    return segment


def chemin_document_confine(chemin, racine=None, autoriser_absolu=False):
    """Documentation retirée de la version publique."""
    racine = os.path.realpath(racine if racine is not None else UPLOAD_DIR)
    if not isinstance(chemin, str) or not chemin:
        raise ValueError('Chemin documentaire non autorisé.')
    absolu = os.path.isabs(chemin)
    if ntpath.splitdrive(chemin)[0] or ntpath.isabs(chemin):
        if not autoriser_absolu or not absolu:
            raise ValueError('Chemin documentaire non autorisé.')
    if absolu and not autoriser_absolu:
        raise ValueError('Chemin documentaire non autorisé.')
    if absolu:


        chemin_normalise = os.path.normpath(chemin)
        for composant in re.split(r'[/\\]', ntpath.splitdrive(chemin_normalise)[1].lstrip('/\\')):
            _valider_segment_document(composant)
    if not absolu:

        composants = re.split(r'[/\\]', chemin)
        chemin = os.path.join(*(_valider_segment_document(c) for c in composants))
    cible = os.path.realpath(chemin if absolu else os.path.join(racine, chemin))




    if not cible.startswith(racine + os.sep):
        raise ValueError('Chemin documentaire hors du dossier autorisé.')
    try:
        confine = os.path.commonpath([racine, cible]) == racine and cible != racine
    except ValueError:
        confine = False
    if not confine:
        raise ValueError('Chemin documentaire hors du dossier autorisé.')
    return cible


def chemin_fichier_servable(chemin_stocke, racine=None):
    """Documentation retirée de la version publique."""
    brut = (chemin_stocke or '').strip()
    if not brut or '\x00' in brut:
        return None
    racine_reelle = os.path.realpath(racine if racine is not None else UPLOAD_DIR)
    try:
        if os.path.isabs(brut):
            from routes.documents import _reloger_chemin_piece
            chemin = _reloger_chemin_piece(brut)
        else:
            chemin = os.path.join(racine if racine is not None else UPLOAD_DIR, brut)
        resolu = os.path.realpath(os.path.abspath(chemin))
        if not resolu.startswith(racine_reelle.rstrip(os.sep) + os.sep):
            return None
        return resolu if os.path.isfile(resolu) else None
    except (OSError, ValueError):
        return None


def dossier_upload_confine(type_entite, id_entite):
    relatif = os.path.join(_valider_segment_document(type_entite),
                           _valider_segment_document(id_entite))
    return chemin_document_confine(relatif)


def reponse_piece_jointe(chemin, nom_fichier=None, telechargement=False):
    """Documentation retirée de la version publique."""
    from flask import send_file
    types_passifs = {'.pdf': 'application/pdf', '.jpg': 'image/jpeg',
                     '.jpeg': 'image/jpeg', '.png': 'image/png', '.gif': 'image/gif',
                     '.webp': 'image/webp'}

    mimetype = types_passifs.get(os.path.splitext(chemin)[1].lower())
    reponse = send_file(chemin, mimetype=mimetype or 'application/octet-stream',
                        as_attachment=telechargement or mimetype is None,
                        download_name=nom_fichier or os.path.basename(chemin))
    reponse.headers['X-Content-Type-Options'] = 'nosniff'
    return reponse


def save_uploaded_file(file, type_entite, id_entite, *, sous_dossier=None):
    """Documentation retirée de la version publique."""
    if not file or file.filename == '':
        return None, None
    if not allowed_file(file.filename):
        return None, None
    original_name = file.filename
    safe_name     = secure_filename(original_name)
    if not safe_name:

        raise RefusMetier('Le nom du fichier est vide après sécurisation : renommez le fichier avec des lettres ou des '
                          'chiffres, puis recommencez.')
    folder = dossier_upload_confine(type_entite, id_entite)
    chemin_dossier = os.path.join(type_entite, str(id_entite))
    if sous_dossier is not None:
        chemin_dossier = os.path.join(chemin_dossier, _valider_segment_document(sous_dossier))
        folder = chemin_document_confine(chemin_dossier)
    dest = chemin_document_confine(os.path.join(chemin_dossier, safe_name))
    os.makedirs(folder, exist_ok=True)
    while True:
        try:
            destination = open(dest, 'xb')
            break
        except FileExistsError:
            safe_name = uuid.uuid4().hex + '_' + secure_filename(original_name)
            dest = chemin_document_confine(os.path.join(chemin_dossier, safe_name))
    with destination:
        file.save(destination)
    chemin_relatif = os.path.join(chemin_dossier, safe_name)
    return original_name, chemin_relatif


def paginer_info(total, page, par_page=25):
    """Documentation retirée de la version publique."""
    nb_pages = max(1, (total + par_page - 1) // par_page)
    page     = max(1, min(page, nb_pages))
    debut    = (page - 1) * par_page
    fin      = debut + par_page
    debut_fen = max(1, page - 2)
    fin_fen   = min(nb_pages, page + 2)
    return {
        'page':      page,
        'par_page':  par_page,
        'total':     total,
        'nb_pages':  nb_pages,
        'a_prec':    page > 1,
        'a_suiv':    page < nb_pages,
        'debut':     debut + 1 if total else 0,
        'fin':       min(fin, total),
        'pages':     list(range(debut_fen, fin_fen + 1)),
    }


def paginer(items, page, par_page=25):
    """Documentation retirée de la version publique."""
    info  = paginer_info(len(items), page, par_page)
    debut = (info['page'] - 1) * par_page
    return items[debut:debut + par_page], info










FLASH_SEUIL_COMPACTAGE = 50
FLASH_NB_CONSERVES     = 20


def compacter_flashes(flashes, seuil=FLASH_SEUIL_COMPACTAGE, garder=FLASH_NB_CONSERVES):
    """Documentation retirée de la version publique."""
    if not flashes or len(flashes) <= seuil:
        return flashes
    nb_regroupes = len(flashes) - garder
    message_resume = (
        'info',
        f"{nb_regroupes} message(s) précédent(s) non affichés ont été regroupés.",
    )
    return [message_resume] + flashes[-garder:]


def safe_int(val, default=0):
    """Documentation retirée de la version publique."""
    try:
        return int(val)
    except (TypeError, ValueError):
        return default

def safe_float(val, default=0.0):
    """Documentation retirée de la version publique."""
    try:
        v = float(val)
        if math.isinf(v) or math.isnan(v):
            return default
        return v
    except (TypeError, ValueError):
        return default



def euros_to_cents(valeur):
    """Documentation retirée de la version publique."""
    try:
        valeur = _normaliser_montant_saisi(valeur)
        v = float(valeur)
        if math.isinf(v) or math.isnan(v):
            return 0
        return int(round(v * 100))
    except (TypeError, ValueError, OverflowError):
        return 0


def _normaliser_montant_saisi(valeur):
    """Documentation retirée de la version publique."""
    if not isinstance(valeur, str):
        return valeur
    texte = valeur.strip()

    for espace in (' ', ' ', ' '):
        texte = texte.replace(espace, '')
    if ',' in texte and '.' in texte:
        if texte.rfind(',') > texte.rfind('.'):

            texte = texte.replace('.', '').replace(',', '.')
        else:

            texte = texte.replace(',', '')
    elif ',' in texte:
        texte = texte.replace(',', '.')
    return texte




PLAFOND_MONTANT_CENTIMES = 10 ** 12


_ESPACES_MONTANT = ('\u00a0', '\u202f', '\u2009', '\u2007')





_MOTIF_MONTANT_SAISI = re.compile(
    r'(?P<signe>-)? *'
    r'(?P<entier>[0-9]{1,3}(?P<sep>[ .,])[0-9]{3}(?:(?P=sep)[0-9]{3})*|[0-9]*)'
    r'(?:(?P<virgule>[.,])(?P<decimales>[0-9]{0,2}))?')


def texte_montant_saisi_ou_none(texte):
    """Documentation retirée de la version publique."""
    from decimal import Decimal
    lu = forme_montant_saisi(texte)
    if lu is None or Decimal(lu).copy_abs() > Decimal(PLAFOND_MONTANT_CENTIMES) / 100:
        return None
    return lu


def forme_montant_saisi(texte):
    """Documentation retirée de la version publique."""
    if not isinstance(texte, str):
        return None
    texte = texte.strip()
    for espace in _ESPACES_MONTANT:
        texte = texte.replace(espace, ' ')
    forme = _MOTIF_MONTANT_SAISI.fullmatch(texte)
    if forme is None or not (forme['entier'] or forme['decimales']):
        return None
    separateur = forme['sep']
    if separateur in ('.', ',') and forme['virgule'] in (None, separateur):
        return None
    entier = forme['entier'].replace(separateur, '') if separateur else forme['entier']
    decimales = forme['decimales'] or ''
    chiffres = entier.lstrip('0') or '0'
    return (forme['signe'] or '') + chiffres + ('.' + decimales if decimales else '')


def _sans_bords(texte):
    """Documentation retirée de la version publique."""
    debut, fin = 0, len(texte)
    while debut < fin and (texte[debut].isspace() or texte[debut] == '€'):
        debut += 1
    while fin > debut and (texte[fin - 1].isspace() or texte[fin - 1] == '€'):
        fin -= 1
    return texte[debut:fin]


def centimes_saisis_ou_none(saisie):
    """Documentation retirée de la version publique."""
    from decimal import Decimal
    if saisie is None:
        return None
    lu = texte_montant_saisi_ou_none(_sans_bords(str(saisie)))
    return None if lu is None else int(Decimal(lu) * 100)


def montant_sans_decimales_en_trop(saisie):
    """Documentation retirée de la version publique."""
    texte = _sans_bords(str('' if saisie is None else saisie))
    dernier = max(texte.rfind('.'), texte.rfind(','))
    queue = texte[dernier + 1:]
    if dernier < 0 or len(queue) <= 2 or not (queue.isascii() and queue.isdigit()):
        return None
    return texte[:dernier + 3]


def raison_montant_illisible(saisie):
    """Documentation retirée de la version publique."""
    coupee = montant_sans_decimales_en_trop(saisie)
    if coupee is None or texte_montant_saisi_ou_none(coupee) is None:
        return ''
    return 'Deux chiffres au plus après la virgule.'


def avec_raison(message, saisie):
    """Documentation retirée de la version publique."""
    raison = raison_montant_illisible(saisie)
    return f'{message} {raison}' if raison else message


def euros_to_cents_ou_none(valeur):
    """Documentation retirée de la version publique."""
    try:
        texte = valeur
        if isinstance(valeur, str):
            texte = texte_montant_saisi_ou_none(valeur)
            if texte is None:
                return None
        v = float(texte)
        if math.isinf(v) or math.isnan(v):
            return None
        centimes = int(round(v * 100))
        if abs(centimes) > PLAFOND_MONTANT_CENTIMES:
            return None
        return centimes
    except (TypeError, ValueError, OverflowError):
        return None


def euros_saisis_en_centimes(saisie):
    """Documentation retirée de la version publique."""
    centimes = centimes_saisis_ou_none(saisie)
    if centimes is None or centimes < 0:
        raise ValueError("montant en euros illisible")
    return centimes

def cents_to_euros(centimes):
    """Documentation retirée de la version publique."""
    try:
        return round(int(centimes) / 100, 2)
    except (TypeError, ValueError):
        return 0.00



def log_exception_visible(contexte: str, exc: Exception, *, bloquant: bool = False) -> dict:
    """Documentation retirée de la version publique."""
    identifiant = datetime.now().strftime('%Y%m%d-%H%M%S')
    logging.error(
        "Exception avalee silencieusement (%s) — dette 12d [ref:%s]",
        contexte, identifiant, exc_info=True,
    )
    action = (
        "L'action a été bloquée par sécurité : vérifiez les données concernées "
        "puis réessayez."
        if bloquant else
        "Réessayez. Si le problème persiste, consultez le journal (Paramètres > "
        "Traçabilité) avec la référence ci-dessous."
    )
    message = (
        f"Donnée indisponible — erreur technique ({exc.__class__.__name__}). "
        f"{action} Référence : {identifiant}."
    )
    return {
        'erreur_technique': True,
        'erreur': True,
        'message': message,
        'identifiant': identifiant,
        'contexte': contexte,
    }


class MontantInvalideError(RefusMetier):
    """Documentation retirée de la version publique."""


def valider_montant_saisi(chaine_brute, nom_champ: str):
    """Valide une saisie monétaire AVANT conversion en centimes (Mission R02).

    `euros_to_cents()` n'est volontairement PAS modifiée (elle reste un
    convertisseur "best effort" utilisé aussi pour des calculs internes où 0
    est un repli légitime). Ce contrôle s'exécute AVANT elle, uniquement dans
    les routes qui traitent une saisie utilisateur directe : il compare la
    chaîne brute soumise à une valeur vide/nulle attendue, et si la chaîne
    était non vide/non nulle mais que la conversion échouerait, il rejette
    explicitement au lieu de laisser `euros_to_cents` produire un 0 muet.

    Args:
        chaine_brute: valeur brute du champ formulaire (str, ou None si champ
            absent).
        nom_champ: libellé lisible du champ pour le message d'erreur (ex.
            "Montant HT").

    Returns:
        None si la chaîne est vide/nulle (cas légitime, laisser
        `euros_to_cents` gérer le repli à 0 comme avant) — sinon ne retourne
        rien de particulier, l'appelant doit toujours appeler
        `euros_to_cents()` ensuite pour obtenir les centimes.

    Raises:
        MontantInvalideError: si la chaîne est non vide/non nulle mais non
            convertible en nombre (ex. "abc", "12,,5").

    Exemple :
        montant_brut = request.form.get('montant_ht')
        try:
            valider_montant_saisi(montant_brut, "Montant HT")
        except MontantInvalideError as exc:
            flash(str(exc), 'danger')
            # CA-3a : le gabarit relit lui-même request.form après un POST (saisie brute,
            # en euros, telle que tapée) : ne lui passer que l'objet de la base (ou None).
            return render_template('travaux_form.html', travail=travail_ou_none, ...)
        ht = euros_to_cents(montant_brut)
    """
    if chaine_brute is None:
        return None
    valeur = chaine_brute.strip() if isinstance(chaine_brute, str) else chaine_brute
    if valeur in (None, ''):
        return None
    try:
        v = float(valeur)
        if math.isinf(v) or math.isnan(v):
            raise ValueError
    except (TypeError, ValueError):
        raise MontantInvalideError(
            f"Le montant « {chaine_brute} » saisi pour « {nom_champ} » n'est pas "
            f"un nombre valide. Corrigez-le (exemple : 1234.56)."
        )
    return None


def cents_or_dash(centimes):
    """Documentation retirée de la version publique."""
    if centimes is None:
        return '\u2014'
    try:
        euros = round(int(centimes) / 100, 2)

        entier = int(euros)
        decimales = round((euros - entier) * 100)
        entier_formate = '{:,}'.format(entier).replace(',', '\u00a0')
        return '{},{:02d}\u00a0€'.format(entier_formate, decimales)
    except (TypeError, ValueError):
        return '\u2014'


def montant_fr(centimes):
    """Documentation retirée de la version publique."""
    try:
        cents = int(centimes) if centimes is not None else 0
    except (TypeError, ValueError):
        cents = 0
    signe = '-' if cents < 0 else ''
    cents = abs(cents)
    entier, decimales = divmod(cents, 100)
    entier_formate = '{:,}'.format(entier).replace(',', ' ')
    return '{}{},{:02d} €'.format(signe, entier_formate, decimales)


def nombre_fr(valeur, decimales=2, utiles=False, signe=False):
    """Documentation retirée de la version publique."""
    texte = format(float(valeur), f"{'+' if signe else ''}.{decimales}f")
    if utiles and '.' in texte:
        texte = texte.rstrip('0').rstrip('.')
    return texte.replace('.', ',')


def int_or_dash(valeur):
    """Documentation retirée de la version publique."""
    if valeur is None:
        return '\u2014'
    try:
        return str(int(valeur))
    except (TypeError, ValueError):
        return '\u2014'






LIBELLES_STATUT_RAPPROCHEMENT = {
    'non_rapproche':         'Non rapproch\u00e9',
    'rapprochement_propose': 'Rapprochement propos\u00e9',
    'rapproche_partiel':     'Rapproch\u00e9 partiellement',
    'rapproche_total':       'Rapproch\u00e9',
    'ecart_a_verifier':      '\u00c9cart \u00e0 v\u00e9rifier',
    'ignore':                'Ignor\u00e9',
}

LIBELLES_TYPE_ORIGINE_RAPPROCHEMENT = {
    'regularisation':          'R\u00e9gularisation des charges',
    'flux_loyer_attendu':      'Loyer attendu',
    'appel_fonds_syndic':      'Appel de fonds syndic',
    'honoraires_gestionnaire': 'Honoraires du gestionnaire',
    'document':                'Document',
}


def libelle_statut_rapprochement(statut):
    """Documentation retirée de la version publique."""
    if not statut:
        return ''
    return LIBELLES_STATUT_RAPPROCHEMENT.get(statut, statut)








LIBELLES_TYPE_FLUX_REGUL = {
    'flux_financier':         'Encaissement',
    'depense':                'Dépense',
    'releve_bancaire':        'Relevé bancaire',
    'versement_gestionnaire': 'Versement du gestionnaire',
    'quittance_importee':     'Quittance importée',
}

LIBELLES_METHODE_RAPPROCHEMENT_REGUL = {
    'automatique':      'Rapproché automatiquement',
    'semi_automatique': 'Rapproché avec assistance',
    'manuel':           'Rapproché manuellement',
}


def libelle_type_flux_regularisation(type_flux):
    """Documentation retirée de la version publique."""
    if not type_flux:
        return ''
    return LIBELLES_TYPE_FLUX_REGUL.get(type_flux, type_flux)


def libelle_methode_rapprochement_regularisation(methode):
    """Documentation retirée de la version publique."""
    if not methode:
        return ''
    return LIBELLES_METHODE_RAPPROCHEMENT_REGUL.get(methode, methode)


def libelle_type_origine_rapprochement(type_origine):
    """Documentation retirée de la version publique."""
    if not type_origine:
        return ''
    return LIBELLES_TYPE_ORIGINE_RAPPROCHEMENT.get(type_origine, type_origine)


def libelle_type_document(type_document):
    """Documentation retirée de la version publique."""
    if not type_document:
        return ''
    try:
        from db.alertes import _label_humain_type_niveau3
        return _label_humain_type_niveau3(type_document)
    except (ImportError, AttributeError):
        return type_document








LIBELLES_SOURCE_RETENUE_DG = {
    'stc':      'Calcul détaillé (loyers + état des lieux)',
    'fallback': 'Estimation forfaitaire — à vérifier',
}


def libelle_source_retenue(source):
    """Documentation retirée de la version publique."""
    if not source:
        return ''
    return LIBELLES_SOURCE_RETENUE_DG.get(source, source)








EXPLICATION_METHODE_RAPPROCHEMENT = {
    'Rapproché':          "Montant exact au centime, même mois (ou mois voisin), sans autre candidat.",
    'Rapproché (nom)':    "Nom du locataire retrouvé dans le libellé de l'opération bancaire, montant exact.",
    'Rapproché (approx)': "Montant approché à 2 € près (rapprochement fait par une version antérieure).",
}


def explication_methode_rapprochement(statut):
    """Documentation retirée de la version publique."""
    if not statut:
        return 'détail indisponible'
    return EXPLICATION_METHODE_RAPPROCHEMENT.get(statut, 'détail indisponible')








LIBELLE_PASSE_RAPPROCHEMENT = {
    'exact':            ("Rapproché — montant et mois exacts",        100),
    'par_nom':          ("Rapproché — nom du locataire reconnu",      None),
    'tolerant_date':    ("Rapproché — montant exact, mois voisin",    85),
    'tolerant_montant': ("Rapproché — montant approché (± 2 €)",      70),
    'depenses':         ("Dépense rapprochée — montant exact",        60),
}


def libelle_passe_rapprochement(passe):
    """Documentation retirée de la version publique."""
    if not passe:
        return ''
    libelle, _score = LIBELLE_PASSE_RAPPROCHEMENT.get(passe, (passe, None))
    return libelle



_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OCR_UPLOAD_DIR = os.path.join(_BASE_DIR, 'données', 'ocr_temp')
os.makedirs(OCR_UPLOAD_DIR, exist_ok=True)

EXTENSIONS_OCR = {'pdf', 'png', 'jpg', 'jpeg', 'tiff', 'tif', 'bmp', 'webp'}

TYPES_DOCUMENT_OCR = {
    'assurance_mrh':  "Attestation d'assurance MRH",
    'taxe_fonciere':  'Avis de taxe foncière',
    'dpe':            'DPE (Diagnostic de Performance Énergétique)',
    'autre':          'Autre document',
}



def generer_pdf_depuis_template(template_name, contexte, nom_fichier, as_attachment=True, a_ranger=None):
    """Documentation retirée de la version publique."""
    import io
    from flask import render_template, send_file
    from pdf_service import html_vers_pdf

    html = render_template(template_name, **contexte)
    pdf_bytes = html_vers_pdf(html)
    return send_file(
        io.BytesIO(ranger_document_remis(pdf_bytes, *a_ranger, nom_fichier) if a_ranger else pdf_bytes),
        mimetype='application/pdf',
        as_attachment=as_attachment,
        download_name=nom_fichier,
    )


def _nom_document_remis(nature, periode):
    """Documentation retirée de la version publique."""
    from db.documents import _lire_periode_document
    nom = {'quittance': 'Quittance', 'recu': 'Reçu', 'avis': "Avis d'échéance"}.get(nature, 'Document')
    lecture = _lire_periode_document(periode)
    if lecture is None:
        return nom
    lettres = lecture[1]
    if 'trimestre' in lettres:
        return f'{nom} du {lettres}'
    if lettres.startswith('année'):
        return f"{nom} de l'{lettres}"
    return f"{nom} d'{lettres}" if lettres[0] in 'ao' else f'{nom} de {lettres}'


def ranger_document_remis(pdf_bytes, nature, id_locataire, periode, nom_fichier):
    """Documentation retirée de la version publique."""
    try:
        from db.documents import enregistrer_document_genere
        erreur = enregistrer_document_genere(pdf_bytes, nature, id_locataire, periode, nom_fichier)['erreur']
    except Exception as exc:
        logging.error("Document remis : rangement impossible", exc_info=exc)
        erreur = "rangement interrompu"
    if erreur:
        try:
            from flask import flash
            from db.operations import enregistrer_action
            flash(f"{_nom_document_remis(nature, periode)} : le document vous a été remis, mais sa copie "
                  "n'a pas été rangée dans le logiciel. "
                  "Téléchargez-le de nouveau ; si ce message revient, gardez vous-même le fichier reçu.", 'warning')
            enregistrer_action('document_non_range', 'locataire', id_locataire,
                               f"nature={nature}; periode={periode}; erreur={erreur}")
        except Exception as exc:
            logging.error("Document remis : échec du rangement non signalé", exc_info=exc)
    return pdf_bytes





MSG_ACCORD_HABITATION = (
    "Rien n'a été envoyé : l'accord de ce locataire pour recevoir ses quittances par courriel n'est pas "
    "enregistré (loi du 6 juillet 1989, art. 21). Cochez « Consentement email » sur sa fiche, puis recommencez."
)
MSG_ACCORD_AUTRE_BAIL = (
    "Rien n'a été envoyé : l'accord de ce locataire pour recevoir ses quittances par courriel n'est pas "
    "enregistré. Cochez « Consentement email » sur sa fiche, puis recommencez."
)
MSG_ACCORD_LOCATAIRE_SORTI = (
    "L'accord de ce locataire pour recevoir ses quittances par courriel n'est pas enregistré, et sa fiche ne "
    "se modifie plus depuis son départ. Vous pouvez lui remettre la quittance en main propre ou l'envoyer "
    "par courrier."
)
MSG_ADRESSE_MANQUANTE = 'Email manquant pour ce locataire'
MSG_QUITTANCE_NON_DEMANDEE = "Non envoyée : ce locataire n'a pas demandé de quittance."


CONTEXTE_ENVOI_UNITAIRE = 'unitaire'
CONTEXTE_ENVOI_GROUPE = 'groupe'
CONTEXTE_ENVOI_AUTOMATIQUE = 'automatique'


PERIODICITE_QUITTANCE_DESACTIVEE = 'Désactivée'


def quittance_demandee_pour_envoi(periodicite, contexte, document=None):
    """Documentation retirée de la version publique."""
    if contexte == CONTEXTE_ENVOI_UNITAIRE:
        return True
    if document is not None and not document.get('est_quittance'):
        return True
    return (periodicite or '').strip() != PERIODICITE_QUITTANCE_DESACTIVEE


def controler_accord_envoi_quittance(t, contexte=CONTEXTE_ENVOI_UNITAIRE, document=None):
    """Documentation retirée de la version publique."""
    from db.core import fetchone

    from routes.locatif.relances import categorie_regime_relance

    if not t:
        return {'ok': False, 'raison': 'Transaction introuvable', 'code': 'introuvable', 'id_locataire': None}
    id_locataire = t.get('id_locataire')
    fiche = fetchone("SELECT statut_locataire, periodicite_quittance FROM locataires WHERE id_locataire = ?",
                     (id_locataire,)) if id_locataire else None
    fiche = dict(fiche) if fiche else {}

    if not quittance_demandee_pour_envoi(fiche.get('periodicite_quittance'), contexte, document):
        return {'ok': False, 'raison': MSG_QUITTANCE_NON_DEMANDEE, 'code': 'quittance_non_demandee',
                'id_locataire': None}

    if not (t.get('email_contact') or '').strip():
        return {'ok': False, 'raison': MSG_ADRESSE_MANQUANTE, 'code': 'adresse_manquante',
                'id_locataire': id_locataire}
    if t.get('consentement_email'):
        return {'ok': True}
    if (fiche.get('statut_locataire') or '') == 'Sorti':
        return {'ok': False, 'raison': MSG_ACCORD_LOCATAIRE_SORTI, 'code': 'accord_absent_sorti',
                'id_locataire': None}



    categorie = categorie_regime_relance(t.get('regime_location'), t.get('type_lot'))
    texte = MSG_ACCORD_HABITATION if categorie in ('habitation', 'mobilite') else MSG_ACCORD_AUTRE_BAIL
    return {'ok': False, 'raison': texte, 'code': 'accord_absent', 'id_locataire': id_locataire}


def controler_garde_fous_quittance_auto(t, document=None):
    """Documentation retirée de la version publique."""
    from database import get_parametres_smtp
    from db.loyers import get_document_paiement_flux

    if not t:
        return {'ok': False, 'raison': 'Transaction introuvable'}



    if document is None:
        document = get_document_paiement_flux(t)
    if not document['est_quittance']:
        return {'ok': False, 'raison': (
            f"Statut de paiement non soldé ({document['libelle']}) — "
            "une quittance automatique ne peut pas être émise sur un paiement partiel"
        )}


    accord = controler_accord_envoi_quittance(t, contexte=CONTEXTE_ENVOI_AUTOMATIQUE, document=document)
    if not accord['ok']:
        return {'ok': False, 'raison': accord['raison']}


    smtp = get_parametres_smtp()
    if not smtp.get('smtp_host') or not smtp.get('smtp_user'):
        return {'ok': False, 'raison': smtp.get('envoi_desactive_motif') or 'Configuration SMTP incomplète (voir Paramètres)'}

    return {'ok': True}


def envoyer_quittance_email(id_transaction, force=False, document=None, contexte=CONTEXTE_ENVOI_UNITAIRE):
    """Documentation retirée de la version publique."""
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart
    from database import (
        get_parametres_smtp, get_transaction,
        ajouter_communication, enregistrer_action,
    )
    from db.loyers import get_document_paiement_flux, lignes_compte_document
    from datetime import date as _date

    t = get_transaction(id_transaction)
    if not t:
        return {'ok': False, 'erreur': 'Transaction introuvable'}
    if t.get('archive'):

        return {'ok': False, 'erreur': 'Ce loyer est annulé : aucune quittance ne peut être émise.'}



    if document is None:
        document = get_document_paiement_flux(t)


    if document.get('avant_reprise'):
        from db.point_de_reprise import message_document
        return {'ok': False, 'erreur': message_document(document['avant_reprise'])}

    futur = (document if 'versement_futur' in document else get_document_paiement_flux(t))['versement_futur']
    if futur:
        from db.point_de_reprise import message_versement_futur
        return {'ok': False, 'erreur': message_versement_futur(futur)}



    if document['code'] == 'aucun':
        return {'ok': False, 'erreur': 'Aucun paiement enregistré : aucun document à émettre.'}





    if not force:
        garde_fou = controler_garde_fous_quittance_auto(t, document)
        if not garde_fou['ok']:
            return {'ok': False, 'erreur': garde_fou['raison']}
    else:

        accord = controler_accord_envoi_quittance(t, contexte=contexte, document=document)
        if not accord['ok']:
            return {'ok': False, 'erreur': accord['raison'], 'refus_code': accord['code'],
                    'id_locataire': accord['id_locataire']}

    smtp = get_parametres_smtp()
    if not smtp.get('smtp_host') or not smtp.get('smtp_user'):
        return {'ok': False, 'erreur': smtp.get('envoi_desactive_motif') or 'Configuration SMTP manquante (voir Paramètres)'}




    from db.quittances_tva import TEXTE_COURRIEL_TVA_A_VENIR, document_porte_une_tva, refus_envoi_document
    doc_tva_envoi = get_document_paiement_flux(t)
    refus_tva = refus_envoi_document(doc_tva_envoi, t.get('identite_complete', ''))
    if refus_tva:
        return {'ok': False, 'erreur': refus_tva['message'], 'refus_tva': True, 'ligne_retiree': refus_tva['ligne_retiree']}

    if document_porte_une_tva(doc_tva_envoi):
        return {'ok': False, 'erreur': TEXTE_COURRIEL_TVA_A_VENIR, 'refus_tva': True}

    dest = (t.get('email_contact') or '').strip()
    if not dest:
        return {'ok': False, 'erreur': "Pas d'adresse email pour ce locataire"}


    base_url = get_base_url()
    url_quittance = f"{base_url}/quittances/{id_transaction}"


    nom = t.get('identite_complete', '')
    if t.get('co_titulaire_nom'):
        nom += f" et {t['co_titulaire_nom']}"



    mois    = t.get('mois_facturation', '')
    loyer   = montant_fr(t.get('loyer_hc_appele', 0))
    charges = montant_fr(t.get('charges_appelees', 0))




    total   = montant_fr(document['appele'])
    lignes_compte = "\n".join(lignes_compte_document(document))

    sujet = f"Votre {document['libelle'].lower()} — {mois}"
    corps = f"""Madame, Monsieur {nom},

Veuillez trouver ci-dessous le lien vers votre {document['libelle'].lower()} pour la periode de {mois}.

Montant du loyer HC : {loyer}
Charges : {charges}
Total TTC : {total}
{lignes_compte}

Consulter ce document : {url_quittance}

Cordialement,
{smtp.get('smtp_expediteur_nom', 'Le bailleur')}"""

    try:
        msg = MIMEMultipart()
        msg['From']    = smtp['smtp_user']
        msg['To']      = dest
        msg['Subject'] = sujet
        msg.attach(MIMEText(corps, 'plain', 'utf-8'))


        destinataires = [dest]
        co_email = (t.get('co_titulaire_email') or '').strip()
        if co_email and co_email != dest:
            destinataires.append(co_email)

        with smtplib.SMTP(smtp['smtp_host'], int(smtp.get('smtp_port', 587)), timeout=15) as server:
            if smtp.get('smtp_tls', '1') == '1':
                server.starttls()
            server.login(smtp['smtp_user'], smtp['smtp_password'])
            server.sendmail(smtp['smtp_user'], destinataires, msg.as_string())



        mention = 'automatique' if not force else 'manuelle'
        ajouter_communication(
            id_locataire=t.get('id_locataire', ''),
            type_communication=f"Quittance email ({mention})",
            objet=sujet,
            contenu=corps,
            destinataire=', '.join(destinataires),
            envoye_par=smtp['smtp_user'],
            date_communication=_date.today().isoformat(),
            id_flux=id_transaction,
            statut='Envoyé',
            code_document=document['code'],
            periode=t.get('mois_facturation', ''),
        )
        enregistrer_action(
            'envoi_email_automatique' if not force else 'envoi_email',
            'flux',
            id_transaction,
            f"{document['libelle']} envoyée par email {mention} à {', '.join(destinataires)} "
            f"(mois {mois})",
        )

        return {'ok': True, 'dest': ', '.join(destinataires)}

    except smtplib.SMTPAuthenticationError:
        return {'ok': False, 'erreur': "Échec d'authentification SMTP — vérifiez identifiants"}
    except smtplib.SMTPRecipientsRefused:
        return {'ok': False, 'erreur': f'Adresse refusée par le serveur : {dest}'}
    except smtplib.SMTPException:

        logging.exception("Envoi de la quittance par courriel : erreur SMTP (transaction %s)", id_transaction)
        return {'ok': False, 'erreur': "Erreur SMTP : l'envoi n'est pas confirmé ; consultez le journal avant de renvoyer le courriel."}
    except Exception:
        logging.exception("Envoi de la quittance par courriel : erreur inattendue (transaction %s)", id_transaction)
        return {'ok': False, 'erreur': "Erreur inattendue : l'envoi n'est pas confirmé ; consultez le journal avant de renvoyer le courriel."}




def log_action(action, entite, id_entite, details=""):
    """Documentation retirée de la version publique."""
    try:
        from database import enregistrer_action
        enregistrer_action(action, entite, id_entite, details)
    except Exception:
        logging.error(f"Impossible de logger l'action: {action} sur {entite}/{id_entite}")
