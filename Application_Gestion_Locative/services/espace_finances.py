"""Documentation retirée de la version publique."""
import re

from database import (
    get_societes, get_biens, get_depenses, get_flux, get_releve_bancaire,
    get_paiements_detail, calculer_total_encaisse_effectif_flux, get_documents_flux,
)
from services.navigation_unifiee import nav_url
from services.refus_metier import RefusMetier

SOURCES = (
    {'id': 'depenses', 'libelle': 'Dépenses'},
    {'id': 'encaissements', 'libelle': 'Encaissements par mois de loyer'},
    {'id': 'banque', 'libelle': 'Lignes bancaires'},
)

def _lien(libelle, endpoint, **params):
    return {'libelle': libelle, 'url': nav_url(endpoint, **params)}

def construire_operations(id_societe='', source='depenses', selection='', periode=''):
    """Documentation retirée de la version publique."""
    if source not in {s['id'] for s in SOURCES}:
        raise RefusMetier('Source financière inconnue')
    if periode and not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', periode):
        raise RefusMetier('Période invalide')
    societes = {s['id_societe']: s for s in get_societes()}
    if id_societe and id_societe not in societes:
        raise RefusMetier('Société indisponible')
    biens = {b['id_bien']: b for b in get_biens(id_societe or None)}

    def rattachement(id_bien, societe):
        bien = biens.get(id_bien)
        if bien and bien.get('id_societe') == societe and societe in societes:
            return bien.get('adresse_complete') or id_bien, [
                _lien('Dossier du bien', 'parametres.portefeuille_bien', id_bien=id_bien, id_societe=societe)]
        return ('Bien à vérifier' if id_bien else 'Sans bien renseigné'), []

    def ligne(cle, libelle, date, nature, montant, societe, id_bien, relation, liens):
        bien, dossiers = rattachement(id_bien, societe)
        return {'cle': cle, 'libelle': libelle, 'date': date or 'Date non renseignée',
                'nature': nature, 'montant': montant,
                'societe': (societes.get(societe) or {}).get('nom_societe') or societe or 'Société non renseignée',
                'bien': bien, 'rattachement': relation,
                'liens': liens + dossiers}

    operations = []
    if source == 'depenses':
        for dep in get_depenses(id_societe=id_societe or None):
            date = dep.get('date_depense') or ''
            if periode and not date.startswith(periode):
                continue
            operations.append(ligne(
                'depense:' + dep['id_depense'], dep.get('libelle') or 'Dépense sans libellé', date,
                dep.get('categorie') or 'Dépense', dep.get('montant') or 0,
                dep.get('id_societe') or '', dep.get('id_bien') or '',
                'Dépense liée à une ligne bancaire' if dep.get('rb_id_ligne') else 'Dépense enregistrée',
                [_lien('Consulter la dépense', 'depenses.depense_modifier', id_depense=dep['id_depense'])]))
    elif source == 'encaissements':
        for flux in get_flux(id_societe=id_societe or None):
            mois = flux.get('mois_facturation') or ''
            if periode and mois != periode:
                continue
            details = get_paiements_detail(flux['id_transaction'])

            montant = calculer_total_encaisse_effectif_flux(flux, sum(p['montant_paye'] for p in details))
            if montant <= 0:
                continue
            operations.append(ligne(
                'encaissement:' + flux['id_transaction'],
                flux.get('identite_complete') or flux.get('id_locataire') or 'Locataire indisponible',
                mois, 'Cumul encaissé du mois de loyer', montant,
                flux.get('id_societe') or '', flux.get('id_bien_affecte') or '',
                'Flux ' + flux['id_transaction'] + ' · affectation actuelle du locataire',
                [_lien('Historique des paiements', 'flux.flux_enregistrer_paiement',
                       id_transaction=flux['id_transaction'], _anchor='historique-paiements')]))
    else:

        depenses = {d['id_depense']: d for d in get_depenses(id_societe=id_societe or None)}
        flux_index = {f['id_transaction']: f for f in get_flux(id_societe=id_societe or None)}
        for mouvement in get_releve_bancaire(id_societe=id_societe or None):
            date = mouvement.get('date_operation') or ''
            if periode and not date.startswith(periode):
                continue
            societe = mouvement.get('id_societe') or ''
            cible = mouvement.get('id_transaction') or ''
            dep, flux = depenses.get(cible), flux_index.get(cible)
            id_bien, relation = '', 'Sans opération liée'
            liens = [_lien('Consulter la ligne bancaire', 'rapprochement.rapprochement',
                           id_societe=societe, id_ligne=mouvement['id_ligne'])]
            if dep and dep.get('id_societe') == societe:
                id_bien, relation = dep.get('id_bien') or '', 'Dépense ' + cible
                liens.append(_lien('Dépense liée', 'depenses.depense_modifier', id_depense=cible))
            elif flux and flux.get('id_societe') == societe:
                id_bien, relation = flux.get('id_bien_affecte') or '', 'Flux ' + cible + ' · affectation actuelle du locataire'
                liens.append(_lien('Paiements liés', 'flux.flux_enregistrer_paiement', id_transaction=cible))
            elif cible:
                relation = 'Rattachement indisponible ou incohérent'
            operations.append(ligne('banque:' + mouvement['id_ligne'],
                mouvement.get('libelle') or 'Ligne bancaire sans libellé', date,
                'Ligne bancaire · ' + (mouvement.get('statut') or 'Statut non renseigné'),
                mouvement.get('montant') or 0, societe, id_bien, relation, liens))

    operations.sort(key=lambda item: (item['date'] if item['date'] != 'Date non renseignée' else '', item['cle']), reverse=True)
    choisie = next((o for o in operations if o['cle'] == selection), None) if selection else next(iter(operations), None)
    if selection and choisie is None:
        raise RefusMetier('Opération indisponible dans ce périmètre')
    if choisie and source == 'encaissements':
        id_flux = choisie['cle'].partition(':')[2]
        for document in get_documents_flux(id_flux):
            choisie['liens'].append(_lien(document.get('nom_fichier') or 'Justificatif du flux',
                'flux.telecharger_document_flux', id_document=document['id_document']))
    return {'operations': operations, 'selection': choisie,
            'sources': [dict(s) for s in SOURCES], 'source': source,
            'periode_libelle': 'Mois de loyer' if source == 'encaissements' else 'Mois de l’opération',
            'precision': ('Cumul effectif par loyer, historique détaillé et encaissement global non additionnés. Le mois correspond au loyer, pas à la date de chaque paiement.'
                          if source == 'encaissements' else 'Sources distinctes : les lignes bancaires et les opérations liées ne sont pas additionnées.')}
