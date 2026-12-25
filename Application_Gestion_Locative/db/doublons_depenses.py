"""Documentation retirée de la version publique."""
import re
import unicodedata
from datetime import date

CATEGORIES_NUMERO_REQUIS = frozenset({
    'Travaux / Entretien',
    'Honoraires (comptable / avocat)',
    'Frais de gestion',
})

ECART_JOURS_PROBABLE = 5

_MOTS_GENERIQUES_DE_TETE = frozenset({'n', 'no', 'num', 'numero', 'nb', 'ref', 'reference', 'facture', 'fact'})
_TRANSLIT = str.maketrans({'œ': 'oe', 'æ': 'ae', 'ß': 'ss', 'ø': 'o'})

def _plier(texte):
    """Documentation retirée de la version publique."""
    decompose = unicodedata.normalize('NFKD', str(texte or ''))
    return ''.join(c for c in decompose if not unicodedata.combining(c)).lower().translate(_TRANSLIT)

def normaliser_numero(texte):
    """Documentation retirée de la version publique."""
    mots = []
    for mot in re.findall(r'[a-z]+|[0-9]+', _plier(texte)):
        mots.append((mot.lstrip('0') or '0') if mot.isdigit() else mot)
    while len(mots) > 1 and mots[0] in _MOTS_GENERIQUES_DE_TETE:
        mots.pop(0)
    if not any(m.isdigit() for m in mots):
        return ''
    return '-'.join(mots)

def normaliser_fournisseur(texte):
    """Documentation retirée de la version publique."""
    return ''.join(re.findall(r'[a-z0-9]+', _plier(texte)))

def numero_requis(categorie):
    return (categorie or '').strip() in CATEGORIES_NUMERO_REQUIS

def _date(texte):
    try:
        return date.fromisoformat((texte or '').strip()[:10])
    except ValueError:
        return None

_COLONNES = ("id_depense, id_societe, id_bien, fournisseur, reference, montant, date_depense, libelle, categorie, "
             "id_facture_repartie, "
             "(SELECT fr.montant_total FROM factures_reparties fr WHERE fr.id_facture = depenses.id_facture_repartie) "
             "AS montant_facture")

def _lues(conn):
    """Documentation retirée de la version publique."""
    curseur = conn.execute(
        f"SELECT {_COLONNES} FROM depenses WHERE COALESCE(archive, 0) = 0 ORDER BY date_depense, id_depense")
    noms = [c[0] for c in curseur.description]
    lignes = []
    for r in curseur.fetchall():
        d = dict(zip(noms, tuple(r)))
        d['_fournisseur'] = normaliser_fournisseur(d['fournisseur'])
        d['_numero'] = normaliser_numero(d['reference'])
        lignes.append(d)
    return lignes

def _actives(conn):
    """Documentation retirée de la version publique."""
    return [d for d in _lues(conn) if d['_fournisseur']]

def _memes_pieces(numero_n, fournisseur_n, d):
    """Documentation retirée de la version publique."""
    if numero_n and d['_numero']:
        return numero_n == d['_numero']
    return not fournisseur_n or not d['_fournisseur']

def depenses_identiques(conn, id_societe, date_depense, montant, fournisseur, reference, exclure_ids=(),
                        exclure_factures=()):
    """Documentation retirée de la version publique."""
    jour = _date(date_depense)
    if not id_societe or jour is None or not montant or montant <= 0:
        return []
    numero_n, fournisseur_n = normaliser_numero(reference), normaliser_fournisseur(fournisseur)
    return [_public(d) for d in _lues(conn)
            if d['id_societe'] == id_societe and d['montant'] == montant and _date(d['date_depense']) == jour
            and _memes_pieces(numero_n, fournisseur_n, d)
            and d['id_depense'] not in set(exclure_ids)
            and (d.get('id_facture_repartie') or None) not in set(exclure_factures)]

def _meme_facture(a, b):
    return bool(a.get('id_facture_repartie')) and a.get('id_facture_repartie') == b.get('id_facture_repartie')

def _public(d):
    return {k: v for k, v in d.items() if not k.startswith('_')}

def doublons_de_numero(conn, fournisseur, reference, exclure_ids=(), exclure_factures=()):
    """Documentation retirée de la version publique."""
    fournisseur_n, numero_n = normaliser_fournisseur(fournisseur), normaliser_numero(reference)
    if not fournisseur_n or not numero_n:
        return []
    return [_public(d) for d in _actives(conn)
            if d['_fournisseur'] == fournisseur_n and d['_numero'] == numero_n
            and d['id_depense'] not in set(exclure_ids)
            and (d.get('id_facture_repartie') or None) not in set(exclure_factures)]

def doublons_probables(conn, fournisseur, montant, date_depense, exclure_ids=(), exclure_factures=(), reference=''):
    """Documentation retirée de la version publique."""
    fournisseur_n = normaliser_fournisseur(fournisseur)
    avec_numero = bool(normaliser_numero(reference))
    jour = _date(date_depense)
    if not fournisseur_n or not montant or montant <= 0 or jour is None:
        return []
    trouves = []
    for d in _actives(conn):
        autre = _date(d['date_depense'])
        if (d['_fournisseur'] == fournisseur_n and d['montant'] == montant and autre is not None
                and abs((jour - autre).days) <= ECART_JOURS_PROBABLE
                and not (avec_numero and d['_numero'])
                and d['id_depense'] not in set(exclure_ids)
                and (d.get('id_facture_repartie') or None) not in set(exclure_factures)):
            trouves.append(_public(d))
    return trouves

def _montants_de(d):
    """Documentation retirée de la version publique."""
    return {int(d.get('montant') or 0), int(d.get('montant_facture') or 0)} - {0}

def controler_depense(conn, *, fournisseur, reference, montant, date_depense, categorie, sans_numero=False,
                      autre_facture_ok=False, exempter_numero=False, exclure_ids=(), exclure_factures=(), avant=None,
                      id_societe=None):
    """Documentation retirée de la version publique."""
    fournisseur_n, numero_n = normaliser_fournisseur(fournisseur), normaliser_numero(reference)
    montant = int(montant or 0)
    if avant is not None:
        fournisseur_0, numero_0 = normaliser_fournisseur(avant.get('fournisseur')), normaliser_numero(avant.get('reference'))
        montant_0 = int(avant.get('montant') or 0)
        jour_0 = (avant.get('date_depense') or '').strip()[:10]
    jour = (date_depense or '').strip()[:10]
    doublon, meme_numero = [], []
    if numero_n and (avant is None
                     or (fournisseur_n, numero_n, montant, jour) != (fournisseur_0, numero_0, montant_0, jour_0)):
        memes = doublons_de_numero(conn, fournisseur, reference, exclure_ids, exclure_factures)
        vrai_double = numero_requis(categorie)
        doublon = [d for d in memes if vrai_double and montant in _montants_de(d)
                   and (d.get('date_depense') or '').strip()[:10] == jour]
        meme_numero = [d for d in memes if d not in doublon]
    manquant = bool(not numero_n and numero_requis(categorie) and not sans_numero and not exempter_numero
                    and (avant is None or numero_0))
    probables = []
    change = (avant is None or numero_n != numero_0
              or (fournisseur_n, montant, (date_depense or '').strip()[:10])
              != (fournisseur_0, montant_0, (avant.get('date_depense') or '').strip()[:10]))
    if change:
        probables = doublons_probables(conn, fournisseur, montant, date_depense, exclure_ids, exclure_factures, reference)
    identiques = []
    if id_societe and (avant is None or (id_societe, jour, montant, numero_n, fournisseur_n)
                       != (avant.get('id_societe'), jour_0, montant_0, numero_0, fournisseur_0)):
        dites = {d['id_depense'] for d in doublon + meme_numero + probables}
        identiques = [d for d in depenses_identiques(conn, id_societe, date_depense, montant, fournisseur, reference,
                                                     exclure_ids, exclure_factures) if d['id_depense'] not in dites]
    alertes = probables or meme_numero or identiques
    return {'doublon': doublon, 'meme_numero': meme_numero, 'numero_manquant': manquant, 'probables': probables,
            'identiques': identiques, 'bloque': bool(doublon or manquant or (alertes and not autre_facture_ok))}

def paires_doublons_possibles(conn):
    """Documentation retirée de la version publique."""
    par_fournisseur = {}
    for d in _actives(conn):
        par_fournisseur.setdefault(d['_fournisseur'], []).append(d)
    paires = []
    for groupe in par_fournisseur.values():
        for i, a in enumerate(groupe):
            for b in groupe[i + 1:]:
                if _meme_facture(a, b):
                    continue
                if a['_numero'] and a['_numero'] == b['_numero']:
                    paires.append({'genre': 'numero', 'a': _public(a), 'b': _public(b)})
                elif (not a['_numero'] or not b['_numero']) and a['montant'] and a['montant'] == b['montant'] \
                        and _date(a['date_depense']) and _date(b['date_depense']) \
                        and abs((_date(a['date_depense']) - _date(b['date_depense'])).days) <= ECART_JOURS_PROBABLE:
                    paires.append({'genre': 'montant_date', 'a': _public(a), 'b': _public(b)})
    dites = {frozenset((p['a']['id_depense'], p['b']['id_depense'])) for p in paires}
    par_cle = {}
    for d in _lues(conn):
        if d['id_societe'] and d['montant'] and d['montant'] > 0 and _date(d['date_depense']):
            par_cle.setdefault((d['id_societe'], _date(d['date_depense']), d['montant']), []).append(d)
    for groupe in par_cle.values():
        for i, a in enumerate(groupe):
            for b in groupe[i + 1:]:
                if (not _meme_facture(a, b) and _memes_pieces(a['_numero'], a['_fournisseur'], b)
                        and frozenset((a['id_depense'], b['id_depense'])) not in dites):
                    paires.append({'genre': 'identique', 'a': _public(a), 'b': _public(b)})
    return sorted(paires, key=lambda p: (p['a']['date_depense'] or '', p['a']['id_depense'], p['b']['id_depense']))

def doublons_de_document(conn, numero_piece, type_document, exclure_id=None, montant_cents=None, hash_md5=''):
    """Documentation retirée de la version publique."""
    numero_n = normaliser_numero(numero_piece)
    if not numero_n:
        return []
    type_n = normaliser_fournisseur(type_document)
    empreinte = (hash_md5 or '').strip().lower()
    curseur = conn.execute(
        "SELECT id_document, type_document, numero_piece, nom_affiche, nom_fichier, type_entite, id_entite, "
        "montant_cents, hash_md5 "
        "FROM documents WHERE COALESCE(archive, 0) = 0 AND COALESCE(statut, '') <> 'Archive' "
        "AND TRIM(COALESCE(numero_piece, '')) <> ''")
    noms = [c[0] for c in curseur.description]
    trouves = []
    for r in curseur.fetchall():
        d = dict(zip(noms, tuple(r)))
        if (d['id_document'] != exclure_id and normaliser_numero(d['numero_piece']) == numero_n
                and normaliser_fournisseur(d['type_document']) == type_n):
            meme_montant = montant_cents is not None and d.get('montant_cents') is not None \
                and int(d['montant_cents']) == int(montant_cents)
            meme_empreinte = bool(empreinte) and (d.get('hash_md5') or '').strip().lower() == empreinte
            d['meme_montant'] = bool(meme_montant)
            d['identique'] = bool(meme_empreinte)
            trouves.append(d)
    return trouves
