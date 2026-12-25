"""Documentation retirée de la version publique."""
from datetime import date

from db.entites import get_flux, enrichir_lignes_flux
from db.ventilation_loyers import statut_du_flux, STATUT_SOLDE
from services.portefeuille_visuel import construire_portefeuille_visuel, construire_fiche_portefeuille
from services.taches_a_faire import get_taches_a_faire
from services.refus_metier import RefusMetier

def choisir(elements, cle, valeur):
    if valeur:
        choix = next((e for e in elements if str(e.get(cle, '')) == str(valeur)), None)
        if choix is None:
            raise RefusMetier('Sélection indisponible dans ce périmètre')
        return choix
    return elements[0] if elements else None

MOIS_FR = ('janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août',
           'septembre', 'octobre', 'novembre', 'décembre')

def libelle_mois(periode):
    """Documentation retirée de la version publique."""
    try:
        annee, mois = periode.split('-')
        return MOIS_FR[int(mois) - 1] + ' ' + annee
    except (ValueError, IndexError, AttributeError):
        return periode

def regrouper_suivi_du_mois(flux, periode=''):
    """Documentation retirée de la version publique."""
    a_suivre, soldes = [], []
    for ligne in flux:
        (soldes if (ligne.get('vignette_flux') or statut_du_flux(ligne)) == STATUT_SOLDE else a_suivre).append(ligne)
    return {'a_suivre': a_suivre, 'soldes': soldes,
            'nb_a_suivre': len(a_suivre), 'nb_soldes': len(soldes),
            'mois_libelle': libelle_mois(periode)}

def construire_bureau(id_societe='', id_bien='', id_locataire='', periode=''):
    periode = periode or date.today().strftime('%Y-%m')
    portefeuille = construire_portefeuille_visuel(id_societe)
    dossiers = []
    for bien in portefeuille['biens']:
        for personne in bien['locataires_actifs'] or [None]:
            dossiers.append({'bien': bien, 'personne': personne,
                'cle': personne['id_locataire'] if personne else 'bien:' + bien['id_bien']})
    if id_bien and not any(d['bien']['id_bien'] == id_bien for d in dossiers):
        raise RefusMetier('Bien indisponible dans cette société')
    candidats = [d for d in dossiers if not id_bien or d['bien']['id_bien'] == id_bien]
    selection = choisir(candidats, 'cle', id_locataire)
    fiche = None
    if selection:
        fiche = construire_fiche_portefeuille(id_bien=selection['bien']['id_bien'],
            id_locataire=selection['personne']['id_locataire'] if selection['personne'] else None,
            id_societe=id_societe)

    flux = enrichir_lignes_flux(get_flux(id_societe=id_societe or None, mois_debut=periode, mois_fin=periode,
                                         tri='identite_complete', ordre='ASC'))

    flux_selection = [f for f in flux if selection and selection['personne']
                      and f['id_locataire'] == selection['personne']['id_locataire']]
    return dict(dossiers=dossiers, selection=selection, fiche=fiche, flux=flux,
                flux_selection=flux_selection, suivi=regrouper_suivi_du_mois(flux, periode), portefeuille=portefeuille, periode=periode)

def construire_pilotage(id_societe='', selection=''):
    taches = get_taches_a_faire(id_societe=id_societe or None)
    return {'taches': taches, 'selection': choisir(taches, 'id', selection)}
