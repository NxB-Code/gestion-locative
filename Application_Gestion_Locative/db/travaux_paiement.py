"""Documentation retirée de la version publique."""
from datetime import date

from services.refus_metier import RefusMetier

MIGRATION_ID = '20261021_travaux_date_paiement'

class DatePaiementInvalide(RefusMetier):
    """Documentation retirée de la version publique."""

def migrer_travaux_date_paiement(conn):
    """Documentation retirée de la version publique."""
    colonnes = {r[1] for r in conn.execute('PRAGMA table_info(travaux)')}
    if 'date_paiement' not in colonnes:
        conn.execute("ALTER TABLE travaux ADD COLUMN date_paiement TEXT DEFAULT ''")

def valider_date_paiement(texte):
    """Documentation retirée de la version publique."""
    brut = str(texte if texte is not None else '').strip()
    if not brut:
        return ''
    try:
        return date.fromisoformat(brut).isoformat()
    except ValueError:
        raise DatePaiementInvalide(
            f"La date de paiement « {brut} » n'est pas une date valide : saisissez-la au format "
            "jour/mois/année, ou laissez le champ vide.") from None
