"""Documentation retirée de la version publique."""
from db.core import get_db_context
from services.refus_metier import RefusMetier

PERIODICITE_MENSUELLE = 'mensuelle'
PERIODICITE_TRIMESTRIELLE = 'trimestrielle'
PERIODICITE_ANNUELLE = 'annuelle'
PERIODICITES_TVA = (PERIODICITE_MENSUELLE, PERIODICITE_TRIMESTRIELLE, PERIODICITE_ANNUELLE)

_CLE_PARAMETRE = 'tva_periodicite'

def periodicite_tva(id_societe, conn=None):
    """Documentation retirée de la version publique."""
    if not id_societe:
        return None
    sql = "SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?"
    params = (_CLE_PARAMETRE, str(id_societe))
    if conn is not None:
        ligne = conn.execute(sql, params).fetchone()
    else:
        with get_db_context() as ouverte:
            ligne = ouverte.execute(sql, params).fetchone()
    if not ligne:
        return None
    valeur = str(ligne[0] or '').strip().lower()
    return valeur if valeur in PERIODICITES_TVA else None

PERIODICITE_A_RENSEIGNER = ''

PERIODICITES_PROPOSEES = {
    'SAULE': PERIODICITE_MENSUELLE,
    'LMNP': PERIODICITE_TRIMESTRIELLE,
}

ENTITES_REDEVABLES_REFERENTIEL = ('SAULE', 'LMNP')

def redevable_au_referentiel(id_societe, conn=None):
    """Documentation retirée de la version publique."""
    from db.rattachement_referentiel import cle_de_la_societe
    return cle_de_la_societe(str(id_societe or ''), conn) in ENTITES_REDEVABLES_REFERENTIEL

def periodicite_proposee(id_societe, conn=None):
    """Documentation retirée de la version publique."""
    from db.rattachement_referentiel import cle_de_la_societe
    return PERIODICITES_PROPOSEES.get(cle_de_la_societe(str(id_societe or ''), conn))

def valider_periodicite_tva(valeur):
    """Documentation retirée de la version publique."""
    normalisee = str(valeur if valeur is not None else '').strip().lower()
    if normalisee != PERIODICITE_A_RENSEIGNER and normalisee not in PERIODICITES_TVA:
        raise RefusMetier(
            "Périodicité de la TVA inconnue : choisissez mensuelle, trimestrielle, annuelle ou « à renseigner ».")
    return normalisee

def ecrire_periodicite_tva(id_societe, valeur, conn=None):
    """Documentation retirée de la version publique."""
    if not id_societe or not str(id_societe).strip():
        raise ValueError("Société à indiquer pour enregistrer la périodicité de la TVA.")
    normalisee = valider_periodicite_tva(valeur)
    sql = "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)"
    params = (_CLE_PARAMETRE, normalisee, str(id_societe))
    if conn is not None:
        conn.execute(sql, params)
    else:
        with get_db_context(commit=True) as ouverte:
            ouverte.execute(sql, params)
    return normalisee
