"""Documentation retirée de la version publique."""
from services.refus_metier import RefusMetier
from db.biens_prets_gratuits import USAGES_NON_DEPENDANCE

NATURE_A_RENSEIGNER = ''
NATURE_EXCLUE = 'construction_agrandissement'
NATURE_AMELIORATION = 'amelioration'
NATURE_AMIANTE_ACCESSIBILITE = 'amelioration_amiante_accessibilite'

NATURES_TRAVAUX = (
    ('', 'à renseigner'),
    ('entretien_reparation', 'Entretien, réparation'),
    (NATURE_AMELIORATION, 'Amélioration'),
    (NATURE_AMIANTE_ACCESSIBILITE, "Amélioration : protection contre l'amiante ou accueil des personnes handicapées"),
    ('construction_agrandissement', 'Construction, reconstruction, agrandissement'),
)

USAGES_NON_HABITATION = USAGES_NON_DEPENDANCE

USAGES_RENSEIGNES = ('habitation_nu', 'habitation_meuble', 'parking') + USAGES_NON_HABITATION

TYPES_LOT_SANS_USAGE_PAR_CONCEPTION = ('Parking', 'Cave', 'Terrain')

TYPES_LOT_LOCAL_NON_HABITATION = ('Local commercial', 'Bureaux')
USAGES_HABITATION = ('habitation_nu', 'habitation_meuble')
LIBELLE_NON_DEDUCTIBLE_HORS_HABITATION = "Amélioration d'un local autre que d'habitation (art. 31 CGI)"

LIBELLE_NON_DEDUCTIBLE_CONSTRUCTION = 'Construction, reconstruction, agrandissement (art. 31 CGI)'
AIDE_NATURE = ("Entretien, réparation : déduits (ligne 224). Amélioration : déduite pour un logement et ses dépendances "
               "immédiates ; pour un autre local, seuls la protection contre l'amiante et l'accueil des personnes handicapées le "
               "sont. Construction, reconstruction, agrandissement : non déductibles (art. 31 CGI).")
AIDE_NATURE_CAS_LIMITES = ("Rendre habitable un garage, des combles, un grenier ou une remise est une construction ou un "
                           "agrandissement, non déductible, même sans volume neuf. Une amélioration qu'on ne peut séparer d'un "
                           "agrandissement n'est pas déductible ; si elle s'en sépare, saisissez-la dans une dépense à part. Un "
                           "garage ou une cave loué seul, hors d'un immeuble d'habitation, est un local autre que d'habitation.")

SQL_EST_CONSTRUCTION = "COALESCE(nature_travaux, '') = '" + NATURE_EXCLUE + "'"

ID_MIGRATION_IR3 = '20261116_ir3_nature_travaux'

_MESSAGE_NATURE_INCONNUE = 'Nature des travaux inconnue : choisissez dans la liste.'

def est_construction(valeur):
    """Documentation retirée de la version publique."""
    return (valeur or '') == NATURE_EXCLUE

SQL_EST_AMELIORATION_HORS_HABITATION = (
    "COALESCE(nature_travaux, '') = '" + NATURE_AMELIORATION + "' AND id_bien IN (SELECT bh.id_bien FROM biens bh "
    "WHERE TRIM(COALESCE(bh.usage_bien, '')) IN (" + ", ".join("'" + u + "'" for u in USAGES_NON_HABITATION) + "))")

def _net(valeur):
    """Documentation retirée de la version publique."""
    return str(valeur or '').strip(' ')

def est_amelioration_hors_habitation(nature, usage):
    """Documentation retirée de la version publique."""
    return (nature or '') == NATURE_AMELIORATION and _net(usage) in USAGES_NON_HABITATION

def usage_a_preciser(usage, type_lot=None):
    """Documentation retirée de la version publique."""
    if _net(type_lot) in TYPES_LOT_SANS_USAGE_PAR_CONCEPTION:
        return False
    if _net(type_lot) in TYPES_LOT_LOCAL_NON_HABITATION and _net(usage) in USAGES_HABITATION:
        return True
    return _net(usage) not in USAGES_RENSEIGNES

def libelle_nature(code):
    """Documentation retirée de la version publique."""
    brut = code or ''
    for valeur, libelle in NATURES_TRAVAUX:
        if valeur == brut:
            return libelle
    return brut

class NatureInvalide(RefusMetier):
    """Documentation retirée de la version publique."""

def lire_nature_du_formulaire(form, ancienne=''):
    """Documentation retirée de la version publique."""
    if 'nature_travaux' not in form:
        return ancienne or ''
    brut = (form.get('nature_travaux') or '').strip()
    if brut and brut == (ancienne or '').strip():
        return ancienne
    if brut in {code for code, _ in NATURES_TRAVAUX}:
        return brut
    raise NatureInvalide(_MESSAGE_NATURE_INCONNUE)

def migrer_ir3_nature_travaux(conn):
    """Documentation retirée de la version publique."""
    colonnes_depenses = {ligne[1] for ligne in conn.execute("PRAGMA table_info(depenses)").fetchall()}
    if 'nature_travaux' not in colonnes_depenses:
        conn.execute("ALTER TABLE depenses ADD COLUMN nature_travaux TEXT DEFAULT ''")
    colonnes_biens = {ligne[1] for ligne in conn.execute("PRAGMA table_info(biens)").fetchall()}
    if 'destine_location_depuis' not in colonnes_biens:
        conn.execute("ALTER TABLE biens ADD COLUMN destine_location_depuis TEXT DEFAULT ''")
