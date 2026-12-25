"""Documentation retirée de la version publique."""
import re
import math
import unicodedata
from datetime import date
from dateutil.relativedelta import relativedelta
from helpers import cents_to_euros
from db.plancher import mois_plancher, libelle_plancher
from services.refus_metier import message_pour_utilisateur

SEUIL_ALERTE_LOYER        = 5000
SEUIL_ALERTE_CHARGES      = 1000
SEUIL_ALERTE_DG           = 10000
SEUIL_ALERTE_SURFACE      = 500
SEUIL_ALERTE_ENCAISSEMENT = 10000

_RE_IDENTIFIANT = re.compile(r'[A-Za-z0-9_-]+')

def identifiant_valide(valeur):
    """Documentation retirée de la version publique."""
    return bool(_RE_IDENTIFIANT.fullmatch(valeur or ''))

_REGLE_IDENTIFIANT = ("ne doit contenir que lettres sans accent, chiffres, tirets et traits bas, sans espace ni « / ». "
                      "Exemple : ")
MSG_REFERENCE_LOYER_INVALIDE = f"La référence du paiement {_REGLE_IDENTIFIANT}LOYER-MARTIN-01."
MSG_IDENTIFIANT_SOCIETE_INVALIDE = f"L'identifiant de la société {_REGLE_IDENTIFIANT}SCI-TILLEULS."

_IDENTIFIANTS_SOCIETE = {'siren': ('SIREN', 9), 'siret': ('SIRET', 14)}

def lire_identifiant_societe(champ, saisie):
    """Documentation retirée de la version publique."""
    valeur = ''.join(str(saisie or '').split())
    if not valeur:
        return '', None
    if champ == 'num_tva':
        if valeur.upper().startswith('FR') and len(valeur) != 13:
            return valeur, f"Numéro de TVA : 13 signes attendus, {len(valeur)} saisis."
        return valeur, None
    nom, attendu = _IDENTIFIANTS_SOCIETE[champ]
    if not (valeur.isascii() and valeur.isdigit()):
        return valeur, f"{nom} : {attendu} chiffres attendus, sans lettre ni autre signe."
    if len(valeur) != attendu:
        return valeur, f"{nom} : {attendu} chiffres attendus, {len(valeur)} saisis."
    return valeur, None

REGIMES_AUTORISES_PAR_TYPE_LOT = {
    'Parking':          ('Vide', 'Précaire'),
    'Cave':             ('Vide', 'Précaire'),
    'Terrain':          ('Vide', 'Précaire'),
    'Local commercial': ('Commercial 3-6-9', 'Précaire'),
    'Bureaux':          ('Commercial 3-6-9', 'Précaire'),
    'Appartement':      ('Vide', 'Meublé', 'Mobilité', 'Précaire'),
    'Maison':           ('Vide', 'Meublé', 'Mobilité', 'Précaire'),
    'Studio':           ('Vide', 'Meublé', 'Mobilité', 'Précaire'),
}

def _nettoyer_texte(valeur, max_longueur=200):
    """Documentation retirée de la version publique."""
    if not valeur:
        return ('', [])

    avertissements = []
    texte = str(valeur)

    texte = texte.replace('\x00', '')

    texte = texte.lstrip('\ufeff')

    texte_avant = texte
    texte = ''.join(c for c in texte if unicodedata.category(c) != 'Cf')
    if len(texte) != len(texte_avant):
        avertissements.append("Des caractères de contrôle Unicode invisibles ont été supprimés.")

    if re.search(r'[\r\n\t]', texte):
        texte = re.sub(r'[\r\n\t]', ' ', texte)
        avertissements.append(
            "Des caractères de contrôle (retour à la ligne, tabulation) ont été supprimés."
        )

    if re.search(r'<[^>]+>', texte):
        texte = re.sub(r'<[^>]+>', '', texte)
        avertissements.append("Des balises HTML ont été supprimées de la saisie.")

    texte = re.sub(r' {2,}', ' ', texte).strip()

    if len(texte) > max_longueur:
        texte = texte[:max_longueur]
        avertissements.append(f"Le texte a été tronqué à {max_longueur} caractères.")

    return (texte, avertissements)

class ValidationError(Exception):
    """Documentation retirée de la version publique."""
    def __init__(self, erreurs: list):
        self.erreurs = erreurs
        super().__init__('; '.join(erreurs))

def valider_locataire(form, mode='creation', regime_location=None):
    """Documentation retirée de la version publique."""
    erreurs = []
    avertissements = []

    identite, _avert_id = _nettoyer_texte(form.get('identite_complete'), max_longueur=200)
    avertissements.extend(_avert_id)
    if not identite:
        erreurs.append("L'identité du locataire est obligatoire.")

    if mode == 'creation':
        id_loc = (form.get('id_locataire') or '').strip()
        if not id_loc:
            erreurs.append("L'identifiant du locataire est obligatoire.")
        elif not identifiant_valide(id_loc):
            erreurs.append(f"L'identifiant {_REGLE_IDENTIFIANT}LOC-MARTIN.")

    if not form.get('id_bien_affecte'):
        erreurs.append("Le bien affecté est obligatoire.")

    email = (form.get('email_contact') or '').strip()
    if email and not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        erreurs.append(f"Format d'email invalide : {email}")

    date_entree     = form.get('date_entree_bail', '')
    date_expiration = form.get('date_expiration_bail', '')
    d1 = d2 = None
    if date_entree:
        try:
            d1 = date.fromisoformat(date_entree)
        except ValueError:
            erreurs.append(
                "Date d'entrée dans les lieux invalide (attendu : AAAA-MM-JJ)."
            )
    if date_expiration:
        try:
            d2 = date.fromisoformat(date_expiration)
        except ValueError:
            erreurs.append(
                "Date d'expiration du bail invalide (attendu : AAAA-MM-JJ)."
            )
    if d1 and d2 and d2 <= d1:
        erreurs.append(
            "La date d'expiration du bail doit être postérieure à la date d'entrée."
        )

    statut_loc = (form.get('statut_locataire') or '').strip()
    if statut_loc == 'Actif':
        if not date_entree or not date_expiration:
            avertissements.append(
                "Locataire actif sans dates de bail complètes. "
                "Les alertes de révision, de quittancement et d'IRL "
                "ne fonctionneront pas correctement sans ces dates."
            )

    try:
        loyer = float(form.get('loyer_hc_bail') or 0)
        if math.isinf(loyer) or math.isnan(loyer):
            erreurs.append("Le loyer HC doit être un nombre fini valide.")
            loyer = 0
        elif loyer < 0:
            erreurs.append("Le loyer HC ne peut pas être négatif.")
        elif loyer > SEUIL_ALERTE_LOYER:

            avertissements.append(
                f"Le loyer saisi est de {loyer:,.2f} €. "
                f"Vérifiez qu'il ne s'agit pas d'une erreur de saisie "
                f"(zéro de trop, valeur en centimes)."
            )
    except ValueError:
        erreurs.append("Le loyer HC doit être un nombre.")
        loyer = 0

    try:
        charges = float(form.get('charges_bail') or 0)
        if math.isinf(charges) or math.isnan(charges):
            erreurs.append("Les charges doivent être un nombre fini valide.")
            charges = 0
        elif charges < 0:
            erreurs.append("Les charges ne peuvent pas être négatives.")
        elif charges > SEUIL_ALERTE_CHARGES:

            avertissements.append(
                f"Les charges saisies sont de {charges:,.2f} €. "
                f"Vérifiez qu'il ne s'agit pas d'une erreur."
            )
    except ValueError:
        erreurs.append("Les charges doivent être un nombre.")
        charges = 0

    if loyer > 0 and charges > loyer * 0.5:
        avertissements.append(
            f"Les charges ({charges:,.2f} €) représentent plus de 50 % du loyer "
            f"({loyer:,.2f} €). Vérifiez la saisie."
        )

    nb_mois_dg = None

    if mode != 'modification' or form.get('modifier_depot_garantie') == '1':
        from services.depot_garantie import calculer_depot
        try:
            nb_mois_dg, _ = calculer_depot(form.get('nb_mois_dg'), 0, regime_location)
        except ValueError as exc:

            erreurs.append(message_pour_utilisateur(exc))

    type_charges = (form.get('type_charges') or '').strip()
    if regime_location and regime_location.lower() == 'vide' and type_charges.lower() == 'forfait':
        erreurs.append(
            "Les charges forfaitaires sont interdites en location vide "
            "(Art. 23 loi ALUR). Seules les charges sur provision avec "
            "régularisation annuelle sont autorisées."
        )

    if erreurs:
        raise ValidationError(erreurs)

    return {
        'identite_complete': identite,
        'email_contact':     email,
        'loyer_hc_bail':     loyer,
        'charges_bail':      charges,
        'nb_mois_dg':        nb_mois_dg,
        'avertissements':    avertissements,
    }

def valider_duree_bail(date_entree, date_expiration, regime_location):
    """Documentation retirée de la version publique."""
    erreurs = []
    if not date_entree or not date_expiration:
        return erreurs

    try:
        d1 = date.fromisoformat(date_entree)
        d2 = date.fromisoformat(date_expiration)

        _delta = relativedelta(d2, d1)
        duree_mois = _delta.years * 12 + _delta.months
        if _delta.days > 0:
            duree_mois += 1

        regime = (regime_location or '').lower()

        if regime == 'mobilité':
            if duree_mois > 10:
                erreurs.append(
                    f"Un bail mobilité ne peut pas excéder 10 mois (loi ELAN). "
                    f"Durée calculée : {duree_mois:.0f} mois."
                )
            if duree_mois < 1:
                erreurs.append(
                    "Un bail mobilité doit durer au minimum 1 mois (loi ELAN)."
                )
        elif regime == 'vide':
            if duree_mois < 36:
                erreurs.append(
                    f"En location vide, la durée minimale du bail est de 3 ans "
                    f"(loi 89-462). Durée calculée : {duree_mois:.0f} mois. "
                    f"Si c'est un cas dérogatoire, utilisez le régime Précaire."
                )
        elif regime == 'meublé':
            if duree_mois < 12:
                erreurs.append(
                    f"En location meublée, la durée minimale du bail est de 1 an "
                    f"(loi 89-462). Durée calculée : {duree_mois:.0f} mois. "
                    f"Si c'est un bail étudiant, la durée minimale est de 9 mois."
                )
    except ValueError:

        erreurs.append("Format de date invalide dans le bail (attendu : AAAA-MM-JJ).")

    return erreurs

def valider_bien(form, mode='creation'):
    """Documentation retirée de la version publique."""
    from database import detecter_zone_tendue
    from db.revision_irl import est_regime_commercial
    erreurs        = []
    avertissements = []

    if mode == 'creation':
        id_bien = (form.get('id_bien') or '').strip()
        if not id_bien:
            erreurs.append("L'identifiant du bien est obligatoire.")
        elif not identifiant_valide(id_bien):
            erreurs.append(
                f"L'identifiant du bien {_REGLE_IDENTIFIANT}A-AQUILA."
            )

    if not form.get('id_societe'):
        erreurs.append("La société est obligatoire.")

    adresse, _avert_adr = _nettoyer_texte(form.get('adresse_complete'), max_longueur=500)
    avertissements.extend(_avert_adr)
    if not adresse:
        erreurs.append("L'adresse est obligatoire.")

    try:
        surface = float(form.get('surface_m2') or 0)
        if math.isinf(surface) or math.isnan(surface):
            erreurs.append("La surface doit être un nombre fini valide.")
        elif surface < 0:
            erreurs.append("La surface ne peut pas être négative.")
        elif surface > SEUIL_ALERTE_SURFACE:

            avertissements.append(
                f"La surface saisie est de {surface:,.0f} m². "
                f"Vérifiez qu'il ne s'agit pas d'une erreur de saisie."
            )
    except ValueError:
        erreurs.append("La surface doit être un nombre.")

    try:
        loyer = float(form.get('loyer_hc_base') or 0)
        if math.isinf(loyer) or math.isnan(loyer):
            erreurs.append("Le loyer de base doit être un nombre fini valide.")
        elif loyer < 0:
            erreurs.append("Le loyer de base ne peut pas être négatif.")
        elif loyer > SEUIL_ALERTE_LOYER:

            avertissements.append(
                f"Le loyer de base saisi est de {loyer:,.2f} €. "
                f"Vérifiez qu'il ne s'agit pas d'une erreur de saisie "
                f"(zéro de trop, valeur en centimes)."
            )
    except ValueError:
        erreurs.append("Le loyer de base doit être un nombre.")

    zone_tendue = bool(form.get('zone_tendue'))
    if zone_tendue:
        try:
            ref     = float(form.get('loyer_reference') or 0)
            ref_maj = float(form.get('loyer_reference_majore') or 0)
            if ref > 0 and ref_maj > 0 and ref_maj < ref:
                erreurs.append(
                    "Le loyer de référence majoré ne peut pas être inférieur "
                    "au loyer de référence."
                )
        except ValueError:
            pass

    type_lot = (form.get('type_lot') or '').strip()
    regime   = (form.get('regime_location') or '').strip()
    regimes_autorises = REGIMES_AUTORISES_PAR_TYPE_LOT.get(type_lot)
    if regimes_autorises and regime and regime not in regimes_autorises:
        avertissements.append(
            f"Le régime de location « {regime} » n'est pas prévu pour un lot "
            f"de type « {type_lot} » (attendu : {', '.join(regimes_autorises)}). "
            f"Le bien est enregistré tel quel — corrigez le régime sur la "
            f"fiche complète si c'est une erreur de saisie."
        )

    if not zone_tendue and adresse and not est_regime_commercial(regime):
        ville_detectee = detecter_zone_tendue(
            adresse=adresse,
            code_postal=(form.get('adresse_code_postal') or '').strip(),
            ville=(form.get('adresse_ville') or '').strip(),
        )
        if ville_detectee:
            avertissements.append(
                f"Ce bien est en zone tendue ({ville_detectee}) : le préavis du locataire est d'un mois et "
                f"l'évolution du loyer à la relocation et au renouvellement est encadrée."
            )

    gestion_deleguee = bool(form.get('gestion_deleguee'))
    if gestion_deleguee:
        gestionnaire_nom = (form.get('gestionnaire_nom') or '').strip()
        if not gestionnaire_nom:
            erreurs.append(
                "Le nom du gestionnaire/exploitant est obligatoire "
                "quand la gestion déléguée est activée."
            )

        try:
            commission = float(form.get('gestionnaire_commission_pct') or 0)
            if math.isinf(commission) or math.isnan(commission):
                erreurs.append("La commission de gestion doit être un nombre fini.")
            elif commission < 0 or commission > 100:
                erreurs.append("La commission de gestion doit être entre 0 et 100 %.")
            elif commission > 15:
                avertissements.append(
                    f"Commission de gestion élevée ({commission:.1f} %). "
                    f"Vérifiez que c'est correct."
                )
        except ValueError:
            erreurs.append("La commission de gestion doit être un nombre.")

        siret = (form.get('gestionnaire_siret') or '').strip()
        if siret and not re.match(r'^\d{14}$', siret):
            avertissements.append(
                f"Le SIRET « {siret} » ne contient pas exactement 14 chiffres. "
                f"Vérifiez la saisie."
            )

        try:
            loyer_garanti = float(form.get('gestionnaire_loyer_garanti') or 0)
            if loyer_garanti < 0:
                erreurs.append("Le loyer garanti ne peut pas être négatif.")
        except ValueError:
            erreurs.append("Le loyer garanti doit être un nombre.")

        date_debut = (form.get('gestionnaire_date_debut') or '').strip()
        date_fin = (form.get('gestionnaire_date_fin') or '').strip()
        if date_debut and date_fin and date_fin < date_debut:
            erreurs.append(
                "La date de fin du mandat ne peut pas être antérieure "
                "à la date de début."
            )

    if erreurs:
        raise ValidationError(erreurs)

    return {'adresse_complete': adresse, 'avertissements': avertissements}

def valider_flux(form, mois_enregistre=None):
    """Documentation retirée de la version publique."""
    erreurs = []

    if not form.get('id_locataire'):
        erreurs.append("Le locataire est obligatoire.")

    mois = form.get('mois_facturation', '')
    if not mois:
        erreurs.append("Le mois de facturation est obligatoire.")
    elif not re.match(r'^\d{4}-\d{2}$', mois):
        erreurs.append("Le mois de facturation doit être au format AAAA-MM.")
    else:

        mois_num = int(mois[5:7])
        if mois_num < 1 or mois_num > 12:
            erreurs.append(
                f"Le mois de facturation '{mois}' est invalide. "
                f"Le mois doit être compris entre 01 et 12."
            )
        elif mois < mois_plancher():

            erreurs.append(
                f"La base démarre au {libelle_plancher()}. Les flux antérieurs ne sont pas acceptés."
            )
        elif mois > date.today().strftime("%Y-%m") and mois != mois_enregistre:

            mois_courant = date.today().strftime("%Y-%m")
            erreurs.append(
                f"Impossible de créer une quittance pour un mois futur ({mois}). "
                f"Le mois le plus récent autorisé est {mois_courant}."
            )

    avertissements = []
    try:
        montant = float(form.get('total_encaisse_reel') or 0)
        if math.isinf(montant) or math.isnan(montant):
            erreurs.append("Le montant encaissé doit être un nombre fini valide.")
        elif montant < 0:
            erreurs.append("Le montant encaissé ne peut pas être négatif.")
        elif montant > SEUIL_ALERTE_ENCAISSEMENT:

            avertissements.append(
                f"L'encaissement saisi est de {montant:,.2f} €. Vérifiez la saisie."
            )
    except ValueError:
        erreurs.append("Le montant encaissé doit être un nombre.")

    if erreurs:
        raise ValidationError(erreurs)

    return {'avertissements': avertissements}

def valider_montant(valeur, nom_champ, obligatoire=True, positif_strict=False):
    """Documentation retirée de la version publique."""
    from helpers import safe_float

    try:
        _v_raw = float(valeur)
        if math.isinf(_v_raw) or math.isnan(_v_raw):
            return (None, f"{nom_champ} : la valeur doit être un nombre fini valide.")
    except (TypeError, ValueError):
        pass

    montant = safe_float(valeur, None)

    if montant is None:
        return (None, f"{nom_champ} : valeur numérique invalide.")

    if montant < 0:
        return (None, f"{nom_champ} : le montant ne peut pas être négatif.")

    if positif_strict and montant == 0:
        return (None, f"{nom_champ} : le montant est requis (doit être > 0).")

    if obligatoire and montant == 0:
        return (None, f"{nom_champ} : le montant est requis.")

    return (montant, None)

def valider_depot_garantie(depot, loyer_hc, type_bail):
    """Documentation retirée de la version publique."""
    if not depot or not loyer_hc or depot <= 0 or loyer_hc <= 0:
        return None

    try:
        depot_f = float(depot)
        loyer_f = float(loyer_hc)
    except (TypeError, ValueError, OverflowError):
        return None
    if math.isinf(depot_f) or math.isnan(depot_f) or math.isinf(loyer_f) or math.isnan(loyer_f):
        return "Le dépôt de garantie ou le loyer contient une valeur non finie (inf/nan)."

    depot_euros = cents_to_euros(depot)
    loyer_euros = cents_to_euros(loyer_hc)

    type_bail_lower = (type_bail or '').lower()

    if type_bail_lower in ('vide', 'nu', 'non meublé'):
        plafond = loyer_euros
        label = "1 mois de loyer HC"
    elif type_bail_lower in ('meublé', 'meuble'):
        plafond = loyer_euros * 2
        label = "2 mois de loyer HC"
    else:
        return None

    if depot_euros > plafond:
        return (f"Le dépôt de garantie ({depot_euros:.2f} €) dépasse le plafond légal de {label} "
                f"({plafond:.2f} €) — Art. 22 loi 89-462.")
    return None

_RE_CLOTURE_EXERCICE = re.compile(r'^(\d{2})/(\d{2})$')
_JOURS_PAR_MOIS = {
    1: 31, 2: 29, 3: 31, 4: 30, 5: 31, 6: 30,
    7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31,
}

def valider_date_cloture_exercice(valeur):
    """Documentation retirée de la version publique."""
    valeur_nettoyee = (valeur or '').strip()
    if not valeur_nettoyee:
        return True, None
    match = _RE_CLOTURE_EXERCICE.match(valeur_nettoyee)
    if not match:
        return False, (
            f"La clôture d'exercice « {valeur_nettoyee} » n'est pas valide. "
            "Format attendu : JJ/MM (ex : 31/12 pour une clôture au 31 décembre). "
            "Laissez le champ vide si la date n'est pas encore connue."
        )
    jour, mois = int(match.group(1)), int(match.group(2))
    if mois < 1 or mois > 12 or jour < 1 or jour > _JOURS_PAR_MOIS.get(mois, 0):
        return False, (
            f"La clôture d'exercice « {valeur_nettoyee} » n'est pas une date valide "
            "(jour ou mois hors limites). Format attendu : JJ/MM (ex : 31/12)."
        )
    return True, None
