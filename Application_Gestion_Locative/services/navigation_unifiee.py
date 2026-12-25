"""Documentation retirée de la version publique."""
from urllib.parse import urlsplit, urlparse, parse_qsl, urlencode, quote, unquote
import json
import logging
import re

from flask import current_app, request, url_for, jsonify, get_flashed_messages, session, redirect
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from werkzeug.exceptions import HTTPException

def _url_locale(valeur):
    if not isinstance(valeur, str) or len(valeur) > 6000 or '\\' in valeur or any(ord(c)<32 for c in valeur):
        return None
    try:
        cible = urlsplit(valeur)
    except ValueError:
        return None
    if cible.scheme or cible.netloc or not cible.path.startswith('/') or cible.path.startswith('//'):
        return None
    if any((k == 'action' and v in ('tester','verifier','appliquer','confirmer','executer')) or (k in ('format','export') and v.lower() in ('pdf','csv','xlsx','json')) for k,v in parse_qsl(cible.query)):
        return None
    try:
        endpoint, _ = current_app.url_map.bind_to_environ(request.environ).match(cible.path, method='GET')
    except HTTPException:
        return None
    if endpoint in ('static', 'parametres.portefeuille_document') or endpoint.startswith('api_') or cible.path.startswith(('/api/', '/verifier/')):
        return None

    if endpoint in {'baux.bail_echeance', 'baux.bail_renouveler', 'baux.acte_reconduction_tacite_apercu'}:
        return None
    if re.search(r'_pdf(?:$|_)|telecharg|_fichier(?:$|_)|photo_afficher|export_excel|export_csv|_suggestions|_charges_auto|_auto_fill_tiers', endpoint):
        return None
    if re.search(r'\.(?:pdf|xlsx?|csv|docx?|zip|png|jpe?g|gif|webp|bmp|avif)$', cible.path, re.I):
        return None
    return cible.path + ('?' + cible.query if cible.query else '') + ('#' + cible.fragment if cible.fragment else '')

def rediriger_localement(cible, defaut):
    """Documentation retirée de la version publique."""
    cible = (cible or '').replace('\\', '')
    if (cible.startswith('/') and not cible.startswith('//')
            and not any(ord(c) < 32 or ord(c) == 127 for c in cible)
            and not urlparse(cible).netloc and not urlparse(cible).scheme):
        return redirect(cible)
    return redirect(defaut)

def _signeur():
    return URLSafeTimedSerializer(current_app.secret_key, salt='navigation-unifiee-v1')

def signer_retour(destination):
    locale = _url_locale(destination)
    return _signeur().dumps({'v': 1, 'retour': locale}) if locale else ''

def lire_retour(jeton):
    if not isinstance(jeton, str) or not jeton or len(jeton) > 10000:
        return None
    try:
        donnees = _signeur().loads(jeton, max_age=86400)
    except (BadSignature, SignatureExpired):
        return None
    if not isinstance(donnees, dict) or donnees.get('v') != 1:
        return None
    retour = _url_locale(donnees.get('retour'))

    if retour and _module_coupe(unquote(urlsplit(retour).path)):
        return None
    return retour

def jeton_navigation():
    valeur = request.form.get('nav_retour', '') if request.method == 'POST' else request.args.get('nav_retour', '')
    return valeur if lire_retour(valeur) else ''

def destination_navigation(defaut):
    """Documentation retirée de la version publique."""
    return lire_retour(jeton_navigation()) or _url_locale(defaut) or url_for('parametres.portefeuille_visuel')

def _jeton_de_la_page():
    """Documentation retirée de la version publique."""
    jeton = request.environ.get('gestion_locative.jeton_retour')
    if jeton is None:
        args = [(k,v) for k,v in request.args.items(multi=True) if k not in ('nav_retour','csrf_token')]
        courant = request.path + ('?' + urlencode(args) if args else '')
        jeton = request.environ['gestion_locative.jeton_retour'] = signer_retour(courant)
    return jeton

def nav_url(endpoint, **parametres):
    conserver = parametres.pop('nav_conserver_retour', False)
    if conserver:
        jeton = jeton_navigation()
    elif request.method == 'GET':
        jeton = _jeton_de_la_page()
    else:
        jeton = jeton_navigation()
    if jeton:
        parametres.setdefault('nav_retour', jeton)

    resolveur = current_app.jinja_env.globals.get('url_for', url_for)
    return resolveur(endpoint, **parametres)

def est_navigation_unifiee():
    return request.method == 'POST' and request.headers.get('X-Navigation-Unifiee') == '1'

def reponse_navigation(etat, destination=None, messages=None, formulaire_html=None):
    """Documentation retirée de la version publique."""
    if not est_navigation_unifiee():
        return None
    codes = {'refus': 422, 'succes': 200, 'a_verifier': 500, 'confirmation': 200}
    if etat not in codes:
        raise ValueError('État de navigation inconnu')
    cible = _url_locale(destination) if destination else None
    if etat == 'succes' and not cible:

        logging.warning('Navigation unifiée : destination de succès non locale ignorée (%r)', destination)
        cible = url_for('parametres.portefeuille_visuel')
    if etat == 'succes':

        annonces = [texte for _, texte in session.get('_flashes', [])]
        explicites = [messages] if isinstance(messages, str) else list(messages or [])
        messages = list(dict.fromkeys(str(m) for m in explicites + annonces))
    elif messages is None:
        messages = get_flashed_messages()
    if isinstance(messages, str):
        messages = [messages]
    return jsonify(navigation_unifiee=1, etat=etat,
        formulaire=request.form.get('nav_formulaire') or request.headers.get('X-Nav-Formulaire', ''),
        requete=request.headers.get('X-Nav-Requete', ''),
        action=request.path, methode=request.method,
        destination=cible, messages=[str(m) for m in (messages or [])],
        formulaire_html=formulaire_html if etat in ('refus', 'confirmation') else None), codes[etat]

CLE_PILE = 'nav_pile'
PILE_MAX = 6
ENTREE_MAX = 300
BUDGET_PILE = 800

SESSION_MAX_SANS_PILE = 2000
_PARAMETRES_EXCLUS = ('nav_retour', 'csrf_token')

def _normaliser(chemin_decode, requete):
    """Documentation retirée de la version publique."""
    args = [(k, v) for k, v in parse_qsl(requete, keep_blank_values=True) if k not in _PARAMETRES_EXCLUS]
    return quote(chemin_decode) + ('?' + urlencode(args) if args else '')

def _module_coupe(chemin):
    """Documentation retirée de la version publique."""
    import modules
    try:
        endpoint, _ = current_app.url_map.bind_to_environ(request.environ).match(chemin, method='GET')
    except HTTPException:
        return False
    id_module = modules.module_de_la_requete(endpoint.rpartition('.')[0] or None, endpoint)
    return id_module is not None and not modules.module_actif(id_module)

def _valide(entree):
    chemin, _, requete = entree.partition('?')
    return (_url_locale(unquote(chemin) + ('?' + requete if requete else '')) is not None
            and not _module_coupe(unquote(chemin)))

def _courant():
    """Documentation retirée de la version publique."""
    entree = _normaliser(request.path, request.query_string.decode('utf-8', 'replace'))
    return entree if len(entree) <= ENTREE_MAX and _valide(entree) else None

def _session_trop_grosse():
    """Documentation retirée de la version publique."""
    from flask.json.tag import TaggedJSONSerializer
    try:
        reste = {k: v for k, v in session.items() if k != CLE_PILE}
        return len(TaggedJSONSerializer().dumps(reste)) > SESSION_MAX_SANS_PILE
    except Exception:
        return True

def _ecrire_pile(pile):
    """Documentation retirée de la version publique."""
    if _session_trop_grosse():
        session.pop(CLE_PILE, None)
    elif pile != session.get(CLE_PILE):
        session[CLE_PILE] = pile

def _lire_pile():
    brut = session.get(CLE_PILE)
    if not isinstance(brut, list):
        return []
    return [e for e in brut if isinstance(e, str) and e.startswith('/') and not e.startswith('//')][-PILE_MAX:]

def _dernier_index(pile, entree):
    return max(i for i, e in enumerate(pile) if e == entree)

def _pile_apres(pile, courant):
    """Documentation retirée de la version publique."""
    if courant in pile:
        return pile[:_dernier_index(pile, courant) + 1]
    nouvelle = (pile + [courant])[-PILE_MAX:]
    while len(nouvelle) > 2 and len(json.dumps(nouvelle)) > BUDGET_PILE:
        nouvelle.pop(0)
    return nouvelle

def _requete_document():
    """Documentation retirée de la version publique."""
    destination = request.headers.get('Sec-Fetch-Dest')
    mode = request.headers.get('Sec-Fetch-Mode')
    if (destination is not None and destination != 'document') or (mode is not None and mode != 'navigate'):
        return False
    return not (request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.headers.get('X-Navigation-Unifiee'))

def _page_html_complete(response):
    return (response.status_code == 200 and response.mimetype == 'text/html'
            and not response.direct_passthrough and not response.is_streamed
            and not response.headers.get('Content-Disposition')
            and b'<html' in response.get_data()[:2048].lower())

def _referent():
    """Documentation retirée de la version publique."""
    if not request.referrer:
        return ''
    try:
        origine = urlsplit(request.referrer)
    except ValueError:
        return None
    if not origine.path or origine.netloc.lower() != request.host.lower():
        return None
    return _normaliser(unquote(origine.path), origine.query)

def _post_reussi(response):
    """Documentation retirée de la version publique."""
    if response.status_code in (301, 302, 303, 307, 308) and response.headers.get('Location'):
        return True
    if est_navigation_unifiee() and response.mimetype == 'application/json':
        donnees = response.get_json(silent=True)
        return isinstance(donnees, dict) and donnees.get('etat') == 'succes'
    return False

def _retirer_formulaire():
    """Documentation retirée de la version publique."""
    pile = _lire_pile()
    referent = _referent()
    if not pile or referent is None or (referent and referent not in pile):
        return
    i = _dernier_index(pile, referent) if referent else len(pile) - 1
    _ecrire_pile(pile[:i] + pile[i + 1:])

def _mettre_a_jour_pile(response):
    from services.carte_interne import est_carte_interne
    if est_carte_interne():
        return
    if request.method == 'GET':
        if not (_requete_document() and _page_html_complete(response)):
            return
        courant = _courant()
        if courant:
            _ecrire_pile(_pile_apres(_lire_pile(), courant))
    elif request.method == 'POST' and _post_reussi(response):
        _retirer_formulaire()

def retour_pile():
    """Documentation retirée de la version publique."""
    from services.carte_interne import est_carte_interne
    if est_carte_interne() or _session_trop_grosse():
        return None

    pile = [e for e in _lire_pile() if not _module_coupe(unquote(e.partition('?')[0]))]
    cible = None
    if request.method == 'GET':
        courant = _courant()
        if courant:
            nouvelle = _pile_apres(pile, courant)
            cible = nouvelle[-2] if len(nouvelle) >= 2 else None
    else:

        referent = _referent()
        if referent and referent in pile:
            i = _dernier_index(pile, referent)
            cible = pile[i - 1] if i >= 1 else None
    return cible if cible and _valide(cible) else None

def installer_pile_retour(app):
    @app.after_request
    def mettre_a_jour_pile_retour(response):
        try:
            _mettre_a_jour_pile(response)
        except Exception:
            app.logger.warning('Pile de retour ignorée', exc_info=True)
        return response

def contexte_navigation():
    from navigation import espace_endpoint
    token = jeton_navigation()
    societe = request.args.get('id_societe') or request.args.get('societe') or (request.view_args or {}).get('id_societe') or ''
    if request.endpoint == 'documents.documents_liste' and not request.args.get('type'):
        societe = request.args.get('entite') or societe
    return {'nav_url': nav_url, 'nav_retour_token': token,
            'nav_retour_url': lire_retour(token), 'nav_retour_pile_url': retour_pile(),
            'nav_scope': None,
            'nav_societe_intention': societe,
            'nav_espace_actif': request.view_args.get('espace') if request.endpoint == 'parametres.espace_navigation' else espace_endpoint(request.endpoint)}
