"""Documentation retirée de la version publique."""
import re

from db.core import fetchall
from db.gestion_deleguee import (
    BASE_ANNEE_DATE_VERSEMENT, get_versements_deleguee_societe,
)
from ._commun import normaliser_categorie
from .encaissements import _entier, repartir_pour_annee

LIBELLE_RETENUES = 'Retenues du gestionnaire (à détailler)'

_MOIS_ISO = re.compile(r'\d{4}-\d{2}')

def recette_versement(versement):
    """Documentation retirée de la version publique."""
    brut = _entier(versement.get('loyer_brut_encaisse'))
    reconstitue = (_entier(versement.get('montant_net_recu'))
                   + _entier(versement.get('honoraires_gestionnaire'))
                   + _entier(versement.get('autres_retenues')))
    return max(brut, reconstitue)

def _ref(versement):
    """Documentation retirée de la version publique."""
    return {'id_versement': versement['id_versement'],
            'date': versement.get('date_versement') or ''}

def _somme_recettes(versements):
    return sum(recette_versement(v) for v in versements)

def _somme(versements, colonne):
    return sum(_entier(v.get(colonne)) for v in versements)

def _par_bien(versements):
    """Documentation retirée de la version publique."""
    resultat = {}
    for v in versements:
        ligne = resultat.setdefault(v['id_bien'], {'recettes': 0, 'honoraires': 0})
        ligne['recettes'] += recette_versement(v)
        ligne['honoraires'] += _entier(v.get('honoraires_gestionnaire'))
    return resultat

def _mois(valeur):
    """Documentation retirée de la version publique."""
    texte = str(valeur or '')[:7]
    return texte if _MOIS_ISO.fullmatch(texte) else ''

def _couverts_par_versement(versements, flux_rows):
    """Documentation retirée de la version publique."""
    periodes = {}
    for v in versements:
        f = v['fiscal']
        if f['mois_debut']:
            periodes.setdefault(v['id_bien'], []).append(
                (f['mois_debut'], f['mois_fin'], v.get('id_locataire') or ''))
    couverts = set()
    for fx in flux_rows:
        mois = _mois(fx.get('mois_facturation'))
        if not mois:
            continue
        for debut, fin, id_locataire in periodes.get(fx.get('id_bien_flux'), ()):
            if debut <= mois <= fin and id_locataire in ('', fx.get('id_locataire')):
                couverts.add(fx['id_transaction'])
                break
    return couverts

couverts_par_versement = _couverts_par_versement

def _frais_gestion_saisis(id_societe, annee, ids_biens, adresses):
    """Documentation retirée de la version publique."""
    if not ids_biens:
        return []
    lignes = fetchall(
        "SELECT id_depense, id_bien, categorie, montant FROM depenses"
        " WHERE id_societe = ? AND strftime('%Y', date_depense) = ?"
        "   AND recuperable = 0 AND archive = 0"
        " ORDER BY date_depense, id_depense",
        (id_societe, str(annee)))
    resultat = []
    for d in lignes:
        id_bien = d['id_bien'] or ''
        if id_bien and id_bien not in ids_biens:
            continue
        if 'gestion' not in normaliser_categorie(d['categorie']):
            continue
        resultat.append({
            'id_depense': d['id_depense'], 'id_bien': id_bien,
            'adresse': adresses.get(id_bien, '') if id_bien else 'sans bien',
            'montant': _entier(d['montant'])})
    return resultat

def _biens_avec_charges(ids_biens):
    """Documentation retirée de la version publique."""
    if not ids_biens:
        return set()
    marques = ','.join('?' * len(ids_biens))
    lignes = fetchall(
        "SELECT DISTINCT l.id_bien_affecte AS id_bien FROM locataires l"
        f" WHERE l.id_bien_affecte IN ({marques})"
        "   AND (COALESCE(l.charges_bail, 0) > 0"
        "        OR EXISTS (SELECT 1 FROM flux_financiers f"
        "                    WHERE f.id_locataire = l.id_locataire AND f.archive = 0"
        "                      AND COALESCE(f.charges_appelees, 0) > 0))",
        tuple(sorted(ids_biens)))
    return {r['id_bien'] for r in lignes}

def _loyers_du_bail(ids_biens):
    """Documentation retirée de la version publique."""
    if not ids_biens:
        return {}
    marques = ','.join('?' * len(ids_biens))
    lignes = fetchall(
        "SELECT id_locataire, id_bien_affecte AS id_bien, loyer_hc_bail,"
        "       loyer_hc_indexe"
        f" FROM locataires WHERE id_bien_affecte IN ({marques})",
        tuple(sorted(ids_biens)))
    resultat = {}
    for r in lignes:
        valeurs = [v for v in (_entier(r['loyer_hc_bail']),
                               _entier(r['loyer_hc_indexe'])) if v > 0]
        resultat.setdefault(r['id_bien'], {})[r['id_locataire']] = max(
            valeurs, default=0)
    return resultat

def _nb_mois(mois_debut, mois_fin):
    """Documentation retirée de la version publique."""
    return ((int(mois_fin[:4]) - int(mois_debut[:4])) * 12
            + int(mois_fin[5:7]) - int(mois_debut[5:7]) + 1)

def _loyer_de_la_periode(versement, loyers_du_bien):
    """Documentation retirée de la version publique."""
    f = versement['fiscal']
    if f['mois_debut'] is None:
        return None
    designe = versement.get('id_locataire') or ''
    if designe:
        loyer = loyers_du_bien.get(designe, 0)
    else:
        loyer = sum(loyers_du_bien.values())
    if loyer <= 0:
        return None
    return loyer * _nb_mois(f['mois_debut'], f['mois_fin'])

def integrer_gestion_deleguee(id_societe, annee, flux_rows):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    versements = get_versements_deleguee_societe(id_societe)
    comptes = [v for v in versements if v['fiscal']['annee'] == annee]
    adresses = {v['id_bien']: v.get('adresse_complete') or '' for v in versements}

    ids_couverts = _couverts_par_versement(versements, flux_rows)

    couverts = [fx for fx in flux_rows if fx['id_transaction'] in ids_couverts]
    repartition = repartir_pour_annee(couverts, annee)
    encaisses = {fx['id_transaction'] for fx in couverts
                 if _entier(fx.get('total_encaisse_reel')) != 0}
    flux_couverts = {
        'nb': len([i for i in repartition['concernes'] if i in encaisses]),
        'montant': repartition['loyers_bruts'] + repartition['provisions'],
    }

    sans_periode = [v for v in comptes
                    if v['fiscal']['base'] == BASE_ANNEE_DATE_VERSEMENT]
    a_cheval = [v for v in comptes if v['fiscal']['a_cheval']]
    sans_date = [v for v in versements if v['fiscal']['annee'] is None]

    doublon = {}
    for v in comptes:
        if v['fiscal']['mois_debut'] is None:
            doublon.setdefault(v['id_bien'], []).append(v)
    biens_doublon = []
    for id_bien, vs in doublon.items():
        locataires = {v.get('id_locataire') for v in vs}
        du_bien = [fx for fx in flux_rows if fx.get('id_bien_flux') == id_bien
                   and fx['id_transaction'] not in ids_couverts
                   and (None in locataires or '' in locataires
                        or fx.get('id_locataire') in locataires)]
        d = repartir_pour_annee(du_bien, annee)
        paye = d['loyers_bruts'] + d['provisions']
        if paye != 0:
            biens_doublon.append({
                'id_bien': id_bien, 'adresse': adresses.get(id_bien, ''),
                'montant': paye, 'versements': [_ref(v) for v in vs]})

    biens_honoraires = {v['id_bien'] for v in comptes
                        if _entier(v.get('honoraires_gestionnaire'))}
    frais_double = _frais_gestion_saisis(id_societe, annee, biens_honoraires,
                                         adresses)

    avec_retenues = [v for v in comptes if _entier(v.get('autres_retenues'))]

    au_dessus = [v for v in comptes
                 if recette_versement(v) > _entier(v.get('loyer_brut_encaisse'))]

    loyers_bail = _loyers_du_bail({v['id_bien'] for v in comptes})
    orange = []
    for v in comptes:
        plafond = _loyer_de_la_periode(v, loyers_bail.get(v['id_bien'], {}))
        if plafond is not None and _entier(v.get('loyer_brut_encaisse')) > plafond:
            orange.append(dict(_ref(v), brut=_entier(v.get('loyer_brut_encaisse')),
                               loyer_periode=plafond))
    ids_orange = {x['id_versement'] for x in orange}
    biens_charges = _biens_avec_charges({v['id_bien'] for v in comptes})
    provisions = [
        {'id_bien': b, 'adresse': adresses.get(b, ''),
         'versements': [_ref(v) for v in comptes if v['id_bien'] == b
                        and v['id_versement'] not in ids_orange]}
        for b in sorted(biens_charges)]
    provisions = [p for p in provisions if p['versements']]

    return {
        'nb_versements': len(comptes),
        'loyers_bruts': _somme_recettes(comptes),
        'honoraires': _somme(comptes, 'honoraires_gestionnaire'),
        'autres_retenues': _somme(comptes, 'autres_retenues'),
        'ids_flux_couverts': ids_couverts,

        'par_bien': _par_bien(comptes),

        'biens_avec_versement': {
            v['id_bien'] for v in comptes if recette_versement(v) != 0},
        'retenues': {
            'nombre': len(avec_retenues),
            'montant': _somme(avec_retenues, 'autres_retenues'),
            'versements': [_ref(v) for v in avec_retenues],
        },
        'temoins': {
            'versements_sans_periode': {
                'nb': len(sans_periode),
                'montant': _somme_recettes(sans_periode),
                'versements': [_ref(v) for v in sans_periode]},
            'versements_a_cheval': {
                'nb': len(a_cheval),
                'montant': _somme_recettes(a_cheval),
                'versements': [_ref(v) for v in a_cheval]},
            'versements_sans_date': {
                'nb': len(sans_date),
                'montant': _somme_recettes(sans_date),
                'versements': [_ref(v) for v in sans_date]},
            'flux_couverts_par_gestionnaire': flux_couverts,
            'doublon_possible': {'nb': len(biens_doublon), 'biens': biens_doublon},
            'frais_gestion_double': {
                'nb': len(frais_double),
                'montant': sum(x['montant'] for x in frais_double),
                'depenses': frais_double},
            'recette_superieure_au_brut': {
                'nb': len(au_dessus),
                'montant': sum(recette_versement(v)
                               - _entier(v.get('loyer_brut_encaisse'))
                               for v in au_dessus),
                'versements': [_ref(v) for v in au_dessus]},
            'provisions_probables': {'nb': len(orange), 'versements': orange},
            'provisions_possibles': {'nb': len(provisions), 'biens': provisions},
        },
    }
