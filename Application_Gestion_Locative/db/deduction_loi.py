"""Documentation retirée de la version publique."""
import unicodedata

from db.depot_garantie import REGIMES_HORS_LOI_89           # noqa: F401  (la définition « hors loi 89 »)
from db.revision_irl import est_regime_commercial

HABITATION, MOBILITE, COMMERCIAL, INCONNU = 'habitation', 'mobilite', 'commercial', 'inconnu'

MESSAGE_IRL_COMMERCIAL = ("L'IRL n'est pas un indice des baux commerciaux (art. L. 112-2 CMF, L. 145-34 C. com.) : "
                          "clause exposée à la nullité ; vérifiez le bail.")
MESSAGE_ILAT_COMMERCIAL = ("ILAT : vérifiez que l'activité du preneur n'est ni commerciale ni artisanale, "
                           "sinon ILC.")
MESSAGE_MOBILITE_PROVISION = ("Bail mobilité : les charges sont au forfait, sans régularisation (art. 25-18 de la loi "
                              "89-462). Choisissez « Forfait » (ou laissez le choix vide).")
MESSAGE_PERIODICITE_LOI_89 = ("En location vide ou meublée, le loyer ne se révise qu'une fois par an (art. 17-1 de la loi "
                              "89-462) : la périodicité est annuelle.")
MESSAGE_REVISION_MOBILITE = ("Un bail mobilité ne se révise pas : le loyer reste le même jusqu'à la fin du bail "
                             "(article 25-16 de la loi du 6 juillet 1989).")

def _plat(texte):
    """Documentation retirée de la version publique."""
    decompose = unicodedata.normalize('NFKD', str(texte or '')).encode('ascii', 'ignore').decode('ascii')
    return decompose.strip().lower()

def est_mobilite(regime):
    return _plat(regime) == 'mobilite'

def famille_regime(regime):
    """Documentation retirée de la version publique."""
    if est_regime_commercial(regime):
        return COMMERCIAL
    if est_mobilite(regime):
        return MOBILITE
    if _plat(regime) in ('vide', 'meuble', 'mixte'):
        return HABITATION
    return INCONNU

LOTS_LOGEMENT = ('Appartement', 'Maison', 'Studio')

LOTS_STATIONNEMENT = ('Parking', 'Cave')
MESSAGE_LOGEMENT_VIDE = ("Logement : la hausse ne peut pas dépasser l'IRL (loi du 6 juillet 1989, article 17-1). "
                         "Le logiciel ne calcule que l'IRL.")
MESSAGE_LOGEMENT_MEUBLE = ("Logement : la hausse ne peut pas dépasser l'IRL (loi du 6 juillet 1989, articles 25-9 et "
                           "17-1). Le logiciel ne calcule que l'IRL.")
MESSAGE_IRL_REFUSE_COMMERCIAL = ("L'IRL est prévu pour les logements. Prenez l'indice écrit au contrat (ILC, ILAT "
                                 "ou ICC), sinon « Aucun ».")
MESSAGE_LOGEMENT_PRECAIRE = "Logement : prenez l'indice écrit au contrat (IRL ou ICC), sinon « Aucun »."
MESSAGE_TERRAIN_ICC = "L'ICC est prévu pour un immeuble bâti : faites vérifier la clause."
MESSAGE_STATIONNEMENT_INDICE = ("L'ILC et l'ILAT sont prévus pour des activités professionnelles. Loué seul, dans un "
                                "bâtiment : l'ICC s'il est écrit au contrat, sinon « Aucun ».")
MESSAGE_ICC_COMMERCIAL = ("ICC : permis si le bail le nomme. Au renouvellement, le plafond légal du loyer, s'il "
                          "s'applique, se calcule avec l'ILC ou l'ILAT.")

def est_logement(type_lot):
    """Documentation retirée de la version publique."""
    return (type_lot or '').strip() in LOTS_LOGEMENT

def est_precaire(regime):
    """Documentation retirée de la version publique."""
    return _plat(regime) == 'precaire'

SQL_REGIME_PRECAIRE = "LOWER(TRIM(b.regime_location)) IN ('précaire', 'precaire')"

def regime_loi_1989(regime, type_lot):
    """Documentation retirée de la version publique."""
    stationnement = (type_lot or '').strip() in LOTS_STATIONNEMENT
    return None if stationnement and famille_regime(regime) == HABITATION else regime

def clause_facultative(regime, indice_bien=None):
    """Documentation retirée de la version publique."""
    return est_precaire(regime) or (est_regime_commercial(regime) and (indice_bien or '').strip() == 'Aucun')

def clause_precaire_incomplete(regime, periodicite, indice, indice_bien=None):
    """Documentation retirée de la version publique."""
    if not clause_facultative(regime, indice_bien):
        return []
    periodicite, indice = (periodicite or '').strip(), (indice or '').strip()
    if periodicite and not indice:
        return ["« Type d'indice » : à renseigner (une périodicité de révision est choisie : une clause d'indexation a les deux ; "
                "sans clause, laissez les deux vides)."]
    if indice and not periodicite:
        return ["« Périodicité de révision » : à renseigner (un type d'indice est choisi : une clause d'indexation a les deux ; "
                "sans clause, laissez les deux vides)."]
    return []

def indice_revision_deduit(regime, type_lot=None):
    """Documentation retirée de la version publique."""
    famille = famille_regime(regime)
    if famille == MOBILITE:
        return 'Aucun'
    return 'IRL' if famille == HABITATION and est_logement(type_lot) else ''

def usage_bien_deduit(regime, type_lot):
    """Documentation retirée de la version publique."""
    famille = famille_regime(regime)
    if famille == COMMERCIAL:
        return 'commercial' if (regime or '').strip().lower().startswith('commercial') else ''
    if est_logement(type_lot):
        if _plat(regime) == 'vide':
            return 'habitation_nu'
        if _plat(regime) in ('meuble', 'mixte') or famille == MOBILITE:
            return 'habitation_meuble'
    return ''

def table_usages_deduits(regimes, types_lot):
    """Documentation retirée de la version publique."""
    table = {}
    for regime in regimes:
        for type_lot in types_lot:
            usage = usage_bien_deduit(regime, type_lot)
            if usage:
                table[f'{regime}|{type_lot}'] = usage
    return table

def regles_creation_locataire(regime, garant_nom='', type_lot=None, indice_bien=None):
    """Documentation retirée de la version publique."""
    famille = famille_regime(regime)
    deduits = {'indice_type_commercial': '', 'garant_type': ''}
    obligatoires = ['statut_locataire']
    imposes, refus = {}, {}
    if (garant_nom or '').strip():
        obligatoires.append('garant_type')
    if famille == COMMERCIAL and clause_facultative(regime, indice_bien):

        obligatoires.append('type_charges')
        deduits['periodicite_revision'] = ''
    elif famille == COMMERCIAL:
        obligatoires += ['type_charges', 'periodicite_revision', 'indice_type_commercial']
    elif famille == MOBILITE:
        imposes['type_charges'] = 'Forfait'
        refus['type_charges'] = MESSAGE_MOBILITE_PROVISION
        imposes['periodicite_revision'] = ''
        imposes['indice_type_commercial'] = ''
    elif famille == HABITATION:
        obligatoires.append('type_charges')
        imposes['indice_type_commercial'] = ''
        if est_logement(type_lot):
            imposes['periodicite_revision'] = 'Annuelle'
            refus['periodicite_revision'] = MESSAGE_PERIODICITE_LOI_89
        else:
            obligatoires.append('periodicite_revision')
    else:
        obligatoires += ['type_charges', 'periodicite_revision']
    return deduits, tuple(obligatoires), imposes, refus

def indices_permis(regime, type_lot=''):
    """Documentation retirée de la version publique."""
    famille = famille_regime(regime)
    if famille == MOBILITE:
        return ('Aucun',)
    permis = ('IRL', 'ILAT', 'ILC', 'ICC', 'Aucun')
    if famille == COMMERCIAL:
        permis = ('IRL', 'ICC', 'Aucun') if est_precaire(regime) and est_logement(type_lot) else (
            'ILAT', 'ILC', 'ICC', 'Aucun')
    elif famille == HABITATION:
        if est_logement(type_lot):
            permis = ('IRL', 'Aucun')
        elif (type_lot or '').strip() in LOTS_STATIONNEMENT:
            permis = ('IRL', 'ICC', 'Aucun')
    if (type_lot or '').strip() == 'Terrain':
        permis = tuple(i for i in permis if i != 'ICC')
    return permis

def refus_indice(regime, type_lot, indice):
    """Documentation retirée de la version publique."""
    indice = (indice or '').strip()
    if not indice or indice in indices_permis(regime, type_lot):
        return ''
    famille = famille_regime(regime)
    if famille == MOBILITE:
        return MESSAGE_REVISION_MOBILITE
    if indice == 'ICC' and (type_lot or '').strip() == 'Terrain':
        return MESSAGE_TERRAIN_ICC
    if famille == COMMERCIAL:
        return MESSAGE_IRL_REFUSE_COMMERCIAL if indice == 'IRL' else MESSAGE_LOGEMENT_PRECAIRE
    if not est_logement(type_lot):
        return MESSAGE_STATIONNEMENT_INDICE
    return MESSAGE_LOGEMENT_MEUBLE if _plat(regime) == 'meuble' else MESSAGE_LOGEMENT_VIDE

def avertissements_indices(regime, indice_bien=None, indice_commercial=None, type_lot=None):
    """Documentation retirée de la version publique."""
    avertissements = []
    if est_regime_commercial(regime):
        if (indice_bien or '').strip() == 'IRL' and not (est_precaire(regime) and est_logement(type_lot)):
            avertissements.append(MESSAGE_IRL_COMMERCIAL)
        if 'ILAT' in ((indice_bien or '').strip(), (indice_commercial or '').strip()):
            avertissements.append(MESSAGE_ILAT_COMMERCIAL)
        if 'ICC' in ((indice_bien or '').strip(), (indice_commercial or '').strip()):
            avertissements.append(MESSAGE_ICC_COMMERCIAL)
    return avertissements
