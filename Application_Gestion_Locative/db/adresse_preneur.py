"""Documentation retirée de la version publique."""
from db.avis_periodicite import bail_soumis_tva

def adresse_preneur_a_ecrire(conn, id_bien, postee, actuelle):
    """Documentation retirée de la version publique."""
    if postee is not None and bail_soumis_tva(conn, id_bien):
        return postee.strip()
    if isinstance(actuelle, str):
        return actuelle
    return ''
