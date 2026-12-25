"""Documentation retirée de la version publique."""
from html import escape
from html.parser import HTMLParser
import re
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from flask import g, jsonify, redirect, render_template_string, request, session, url_for
from werkzeug.exceptions import RequestEntityTooLarge

def _champs_envoyes():
    """Documentation retirée de la version publique."""
    try:
        return request.form
    except RequestEntityTooLarge:
        return {}

def est_carte_interne():
    return request.args.get('carte_interne') == '1' or _champs_envoyes().get('carte_interne') == '1'

def _actualisation_demandee():
    return (request.method == 'POST' or request.args.get('carte_actualiser') == '1'
            or _champs_envoyes().get('carte_actualiser') == '1')

def refus_carte_interne(formulaire, action, message):
    """Documentation retirée de la version publique."""
    return jsonify(carte_refus={'version': 1, 'formulaire': formulaire,
                               'action': action, 'message': message}), 422

def verification_carte_interne(formulaire, action, message, verification_url,
                              verification_libelle='Consulter le résultat'):
    """Documentation retirée de la version publique."""
    return jsonify(carte_verification={
        'version': 1, 'etat': 'a_verifier', 'formulaire': formulaire,
        'action': action, 'message': message,
        'verification': {'url': verification_url, 'libelle': verification_libelle},
    }), 500

def contexte_interne():
    contexte = {'carte_interne': '1'}
    if _actualisation_demandee():
        contexte['carte_actualiser'] = '1'
    retour = getattr(g, 'retour_carte', None)
    if retour:
        contexte.update(retour.get('params', {}))
    else:
        valeurs = _champs_envoyes() if request.method == 'POST' else request.args
        if valeurs.get('origine') == 'carte':
            contexte.update({cle: valeurs[cle] for cle in ('origine', 'carte_etat', 'carte_noeud')
                            if valeurs.get(cle)})
    return contexte

def contexte_cadre_referent():
    """Documentation retirée de la version publique."""
    if request.method != 'GET' or request.headers.get('Sec-Fetch-Dest') != 'iframe':
        return None
    if request.args.get('carte_interne') is not None:
        return None
    try:
        referent = urlsplit(request.referrer or '')
        origine = urlsplit(request.host_url)
    except ValueError:
        return None
    if (referent.scheme, referent.netloc.lower()) != (origine.scheme, origine.netloc.lower()):
        return None
    params = dict(parse_qsl(referent.query, keep_blank_values=True))
    if params.get('carte_interne') != '1':
        return None
    return {cle: params[cle] for cle in ('carte_interne', 'origine', 'carte_etat', 'carte_noeud')
            if cle in params}

def est_fichier(chemin):
    return bool(re.search(r'/(?:export[^/]*|telecharger[^/]*|download[^/]*|apercu|pdf)(?:/|$)', chemin, re.I)
                or re.search(r'\.(?:pdf|csv|xlsx?|docx?|zip|png|jpe?g|svg|xml|ods|qif)$', chemin, re.I))

def url_interne(brut, contexte):
    if not brut or brut.startswith('#') or '\\' in brut or any(ord(c) < 32 for c in brut):
        return None
    try:
        cible = urlsplit(urljoin(request.url, brut))
        origine = urlsplit(request.host_url)
    except ValueError:
        return None
    if (cible.scheme, cible.netloc.lower()) != (origine.scheme, origine.netloc.lower()):
        return None
    if cible.path.startswith('/static/') or est_fichier(cible.path):
        return None
    params = parse_qsl(cible.query, keep_blank_values=True)
    existants = {cle for cle, _ in params}
    params = [(cle, val) for cle, val in params if cle != 'carte_interne']
    params.append(('carte_interne', '1'))
    params.extend((cle, val) for cle, val in contexte.items()
                  if cle != 'carte_interne' and cle not in existants)
    resultat = urlunsplit(('', '', cible.path, urlencode(params), cible.fragment))

    if (not resultat.startswith('/') or resultat.startswith('//') or '\\' in resultat
            or any(ord(c) < 32 or ord(c) == 127 for c in resultat)):
        return None
    return resultat

def transporter_fragment_retour(cible):
    """Documentation retirée de la version publique."""
    url = urlsplit(cible)
    if url.scheme or url.netloc:
        return cible
    params = [(cle, valeur) for cle, valeur in parse_qsl(url.query, keep_blank_values=True)
              if cle != 'carte_retour_fragment']
    fragment_valide = bool(url.fragment) and len(url.fragment) <= 9000 and not any(ord(c) < 32 or ord(c) == 127 for c in url.fragment)
    if url.path == '/cartographie-patrimoine':
        fragment_valide = fragment_valide and url.fragment.startswith(('carte=', 'noeud=', 'societe=', 'alt='))
    if fragment_valide:
        params.append(('carte_retour_fragment', url.fragment))
    return urlunsplit(('', '', url.path, urlencode(params), url.fragment))

def _attribut(tag, nom, valeur):
    attribut = nom + '="' + escape(valeur, quote=True) + '"'
    motif = r'(?<![\w:-])' + re.escape(nom) + r'\s*=\s*(?:"[^"]*"|\x27[^\x27]*\x27|[^\s>]+)'
    if re.search(motif, tag, re.I):
        return re.sub(motif, lambda _: attribut, tag, count=1, flags=re.I)
    return tag[:-1] + ' ' + attribut + '>'

class _NavigationHTML(HTMLParser):
    """Documentation retirée de la version publique."""
    def __init__(self, html, contexte):
        super().__init__(convert_charrefs=False)
        self.html, self.contexte = html, contexte
        self.lignes = [0]
        self.lignes.extend(m.end() for m in re.finditer('\n', html))
        self.edits, self.formulaires = [], []

    def position(self):
        ligne, colonne = self.getpos()
        return self.lignes[ligne - 1] + colonne

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        brut = self.get_starttag_text()
        remplace = brut
        cible = attrs.get('target', '').lower()
        if tag == 'a' and 'href' in attrs and 'download' not in attrs and cible in ('', '_self'):

            href = request.url if attrs['href'] == 'javascript:location.reload()' else attrs['href']
            url = url_interne(href, self.contexte)
            if url:
                remplace = _attribut(brut, 'href', url)
            else:
                try:
                    fichier = est_fichier(urlsplit(attrs['href']).path)
                except ValueError:
                    fichier = False
                if fichier:
                    remplace = _attribut(brut, 'target', '_blank')
        if tag == 'form':
            action = attrs.get('action') or request.url
            url = url_interne(action, self.contexte) if cible in ('', '_self') else None
            actif = bool(url) and attrs.get('method', 'get').lower() != 'dialog'
            self.formulaires.append({'actif': actif, 'champs': set()})
            if actif:
                remplace = _attribut(brut, 'action', url)
        if tag in ('input', 'select', 'textarea') and self.formulaires and attrs.get('name'):
            self.formulaires[-1]['champs'].add(attrs['name'])
        if remplace != brut:
            pos = self.position()
            self.edits.append((pos, pos + len(brut), remplace))

    def handle_endtag(self, tag):
        if tag != 'form' or not self.formulaires:
            return
        formulaire = self.formulaires.pop()
        if formulaire['actif']:
            champs = ''.join('<input type="hidden" name="' + escape(cle, quote=True)
                             + '" value="' + escape(val, quote=True) + '">'
                             for cle, val in self.contexte.items() if cle not in formulaire['champs'])
            self.edits.append((self.position(), self.position(), champs))

    def resultat(self):
        self.feed(self.html)
        self.close()
        html = self.html
        for debut, fin, valeur in sorted(self.edits, reverse=True):
            html = html[:debut] + valeur + html[fin:]
        return html

def installer_carte_interne(app):
    @app.context_processor
    def contexte_presentation_carte():
        return {'carte_interne': est_carte_interne(),
                'carte_actualiser': _actualisation_demandee()}

    @app.before_request
    def retour_depuis_cadre():
        contexte = contexte_cadre_referent()
        if contexte:
            cible = url_interne(request.url, contexte)
            if cible:
                return redirect(cible)
        if not est_carte_interne() or request.method != 'GET' or request.path != '/cartographie-patrimoine':
            return None

        return render_template_string('''<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<title>Retour à la carte</title></head><body data-carte-interne-retour="1">
<script type="application/json" id="carte-interne-messages">{{ messages|tojson }}</script>
<p>Retour à la carte…</p><a href="{{ retour }}" target="_top">Revenir à la carte</a>
<script src="{{ url_for('static', filename='js/carte_interne.js') }}"></script></body></html>''',
                                      messages=session.get('_flashes', []),
                                      retour=url_for('parametres.cartographie_patrimoine'))

    @app.after_request
    def propager_presentation_carte(response):
        if not est_carte_interne():
            return response
        response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
        contexte = contexte_interne()
        if response.status_code in (301, 302, 303, 307, 308) and response.headers.get('Location'):
            cible = url_interne(response.headers['Location'], contexte)
            if cible:
                response.headers['Location'] = transporter_fragment_retour(cible)
        elif response.mimetype == 'text/html' and not response.direct_passthrough and not response.headers.get('Content-Disposition'):
            html = _NavigationHTML(response.get_data(as_text=True), contexte).resultat()
            if not re.search(r'<script[^>]+src=["\x27][^"\x27]*?/js/carte_interne\.js', html, re.I):
                script = '<script src="' + escape(url_for('static', filename='js/carte_interne.js'), quote=True) + '"></script>'
                html = re.sub(r'</body\s*>', lambda _: script + '</body>', html, count=1, flags=re.I) if re.search(r'</body\s*>', html, re.I) else html + script
            response.set_data(html)
        return response
