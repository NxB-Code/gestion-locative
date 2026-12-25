"""Documentation retirée de la version publique."""

from urllib.parse import quote
import json
import re
import uuid

from flask import current_app, flash, g, request, session, url_for
from itsdangerous import BadSignature, URLSafeSerializer
from database import fetchone

def _normaliser_etat_carte(brut):
    """Documentation retirée de la version publique."""
    if not isinstance(brut, str) or len(brut) > 3000:
        return None
    try:
        etat = json.loads(brut)
    except (ValueError, TypeError):
        return None
    if not isinstance(etat, dict) or set(etat) != {'v', 'vue', 'alt', 'societe', 'noeud'}:
        return None
    if type(etat['v']) is not int or etat['v'] != 1 or etat['vue'] not in ('societe', 'intermediaire', 'detenteur'):
        return None
    if type(etat['alt']) is not int or etat['alt'] not in (1, 2, 3):
        return None
    societe = etat['societe']
    if not isinstance(societe, str) or len(societe) > 255:
        return None
    if societe and not _parent_actif('societe', societe, respecter_societe_active=False):
        return None
    noeud = etat['noeud']
    if noeud is not None:
        if not isinstance(noeud, dict) or set(noeud) != {'type', 'id'}:
            return None
        if noeud['type'] not in ('societe', 'bien', 'locataire', 'gestionnaire', 'syndic', 'fournisseur', 'detenteur'):
            return None
        if not isinstance(noeud['id'], str) or not 0 < len(noeud['id']) <= 255:
            return None
        if noeud['type'] in ('societe', 'bien', 'locataire') and not _parent_actif(noeud['type'], noeud['id'], respecter_societe_active=False):
            return None
    if etat['alt'] == 1 and noeud is not None:
        return None
    if etat['alt'] == 3 and (noeud is None or noeud['type'] != 'bien'):
        return None
    return etat

def _serialiser_etat_carte(etat):
    return json.dumps(etat, ensure_ascii=False, separators=(',', ':'))

def _url_etat_carte(etat):
    params = {'id_societe': etat['societe']} if etat['societe'] else {}
    return url_for('parametres.cartographie_patrimoine', **params) + '#carte=' + quote(_serialiser_etat_carte(etat), safe='')

def _parent_actif(type_noeud, identifiant, respecter_societe_active=True):
    if not identifiant or len(identifiant) > 255:
        return None
    if type_noeud == 'societe':
        ligne = fetchone("SELECT id_societe FROM societes WHERE id_societe=? AND COALESCE(archive,0)=0", (identifiant,))
    elif type_noeud == 'bien':
        ligne = fetchone("""SELECT b.id_societe FROM biens b JOIN societes s ON s.id_societe=b.id_societe
            WHERE b.id_bien=? AND COALESCE(b.archive,0)=0 AND COALESCE(s.archive,0)=0""", (identifiant,))
    elif type_noeud == 'locataire':
        ligne = fetchone("""SELECT b.id_societe FROM locataires l JOIN biens b ON b.id_bien=l.id_bien_affecte
            JOIN societes s ON s.id_societe=b.id_societe WHERE l.id_locataire=?
            AND COALESCE(l.archive,0)=0 AND l.statut_locataire='Actif'
            AND COALESCE(b.archive,0)=0 AND COALESCE(s.archive,0)=0""", (identifiant,))
    else:
        return None
    if respecter_societe_active and ligne and session.get('id_societe') and ligne['id_societe'] != session['id_societe']:
        return None
    return ligne

def preparer_retour_carte(type_parent=None, champ_parent=None):
    """Documentation retirée de la version publique."""
    valeurs = request.form if request.method == 'POST' else request.args
    if valeurs.get('origine') != 'carte':
        return None
    etat_brut = valeurs.get('carte_etat')
    etat = _normaliser_etat_carte(etat_brut) if etat_brut else None
    noeud = (valeurs.get('carte_noeud') or '').strip()
    if etat_brut:
        noeud = ''
        if etat is None:
            flash("L'ancien emplacement de la carte n'est plus disponible. Le retour ouvrira le patrimoine ; votre saisie reste conservée.", 'warning')
        elif etat['noeud']:
            noeud = etat['noeud']['type'] + ':' + etat['noeud']['id']
    type_noeud, _, identifiant = noeud.partition(':')
    if noeud and not etat and not _parent_actif(type_noeud, identifiant):
        flash("Le nœud d'origine n'est plus disponible dans la société active. Vous pouvez choisir un autre rattachement.", 'warning')
        noeud = ''
    contexte = {'noeud': noeud, 'url': url_for('parametres.cartographie_patrimoine'), 'parent': '', 'valide': True,
                'etat': etat, 'etat_json': _serialiser_etat_carte(etat) if etat else ''}
    if etat:
        contexte['url'] = _url_etat_carte(etat)
    elif noeud:
        contexte['url'] += '#noeud=' + type_noeud + ':' + quote(identifiant, safe='')
    contexte['params'] = {'origine': 'carte', 'carte_noeud': contexte['noeud']}
    if contexte['etat_json']:
        contexte['params']['carte_etat'] = contexte['etat_json']
    g.retour_carte = contexte
    if type_parent:
        valeur = (valeurs.get(champ_parent) or '').strip()
        parent = _parent_actif(type_parent, valeur)
        contexte['valide'] = bool(parent)
        if parent:
            contexte['parent'] = valeur
            contexte['id_societe'] = parent['id_societe']
        elif valeur or request.method == 'POST':
            flash("Rattachement indisponible : vérifiez l'identifiant, l'archivage et la société active, puis choisissez un parent valide.", 'warning')
    return contexte

def bien_depense_carte(id_bien, id_societe):
    if not getattr(g, 'retour_carte', None) or not id_bien:
        return True
    parent = _parent_actif('bien', id_bien)
    valide = bool(parent and parent['id_societe'] == id_societe)
    if not valide:
        flash("Le bien n'est pas disponible dans la société choisie. Sélectionnez un rattachement valide.", 'warning')
    return valide

def url_retour_carte(type_noeud=None, identifiant=None):
    contexte = getattr(g, 'retour_carte', None)
    if not contexte:
        return None

    parent = _parent_actif(type_noeud, identifiant, respecter_societe_active=type_noeud != 'societe') if type_noeud else None
    if parent:
        if contexte.get('etat'):
            return _url_etat_carte({'v': 1, 'vue': 'societe', 'alt': 3 if type_noeud == 'bien' else 2,
                                    'societe': parent['id_societe'], 'noeud': {'type': type_noeud, 'id': identifiant}})
        return url_for('parametres.cartographie_patrimoine') + '#noeud=' + type_noeud + ':' + quote(identifiant, safe='')
    return contexte['url']

def preparer_creation_depense_carte():
    """Documentation retirée de la version publique."""
    contexte = getattr(g, 'retour_carte', None)
    if not contexte:
        return None
    signeur = URLSafeSerializer(current_app.secret_key, salt='creation-depense-carte')
    jeton = request.form.get('carte_creation', '') if request.method == 'POST' else ''
    identifiant = None
    if request.method == 'POST':
        try:
            contenu = signeur.loads(jeton)
            if contenu.get('action') == 'depense' and re.fullmatch(r'[a-f0-9]{32}', contenu.get('id', '')):
                identifiant = contenu['id']
        except (BadSignature, TypeError, AttributeError):
            pass
        if not identifiant:
            contexte['valide'] = False
            flash("La référence de saisie n'est plus valide. Vérifiez les valeurs conservées puis enregistrez à nouveau.", 'warning')
    if not identifiant:
        identifiant = uuid.uuid4().hex
        jeton = signeur.dumps({'action': 'depense', 'id': identifiant})
    contexte['jeton_depense'] = jeton
    return 'DEP-' + identifiant.upper()
