"""Documentation retirée de la version publique."""
from db.core import get_db_context
from db.operations import set_parametre
from db.quittances_presentation import CLE_QR

def ecrire_identifiant_fiscal_local(id_bien, valeur):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute("UPDATE biens SET identifiant_fiscal_local=? WHERE id_bien=?", ((valeur or '').strip(), id_bien))

def lire_libelle_provisions(id_locataire):
    """Documentation retirée de la version publique."""
    if not id_locataire:
        return ''
    with get_db_context() as conn:
        ligne = conn.execute("SELECT libelle_provisions FROM locataires WHERE id_locataire=?", (id_locataire,)).fetchone()
        return (ligne[0] or '') if ligne else ''

LIBELLE_PROVISIONS_DEFAUT = 'Provision pour charges'
LIBELLE_FORFAIT = 'Forfait de charges'

LIBELLES_PROVISIONS_PAR_MODE = {
    'forfait_contractuel': 'Charges forfaitaires contractuelles',
    'triple_net': 'Charges locatives (bail triple net)',
    'refacturation_integrale': 'Charges refacturées au réel',
    'provision_charges_reelles': 'Provision pour charges réelles',
}

def lire_champs_fiches_quittance(id_locataire):
    """Documentation retirée de la version publique."""
    champs = {'identifiant_fiscal_local': '', 'libelle_provisions': LIBELLE_PROVISIONS_DEFAUT}
    if not id_locataire:
        return champs
    libelle = lire_libelle_provisions(id_locataire).strip()
    with get_db_context() as conn:
        ligne = conn.execute(
            "SELECT b.identifiant_fiscal_local, l.mode_charges_commercial, l.type_charges FROM locataires l "
            "LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte WHERE l.id_locataire=?", (id_locataire,)).fetchone()
    if ligne:
        champs['identifiant_fiscal_local'] = (ligne[0] or '').strip()
        defaut = LIBELLE_FORFAIT if ligne[2] == 'Forfait' else LIBELLE_PROVISIONS_DEFAUT
        champs['libelle_provisions'] = LIBELLES_PROVISIONS_PAR_MODE.get(ligne[1] or '', defaut)
    if libelle:
        champs['libelle_provisions'] = libelle
    return champs

def avec_champs_fiches_quittance(document, id_locataire):
    """Documentation retirée de la version publique."""
    return {**document, **lire_champs_fiches_quittance(id_locataire)}

def enregistrer_reglages_quittance(formulaire, id_societe):
    """Documentation retirée de la version publique."""
    set_parametre(CLE_QR, '1' if formulaire.get(CLE_QR) in ('1', 'on') else '0', id_societe)
