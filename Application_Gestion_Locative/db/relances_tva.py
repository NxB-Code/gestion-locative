# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from db.fiscal.tva_echeance import TEXTE_BLOQUE_FORFAIT_TTC, garde_flux_cites
from db.quittances_tva import _bail_habitation_sans_tva, _figee_hors_taxe, blocage_forfait_ttc

def colonnes_flux_cites(conn, ids_transaction):
    """Documentation retirée de la version publique."""
    ids = list(ids_transaction)
    if not ids:
        return {}
    return {r['id_transaction']: r for r in conn.execute(
        "SELECT f.id_transaction, f.loyer_hc_appele, f.charges_appelees, f.taux_tva_pdm, f.tva_appelee, f.tva_base_ht, f.remise_base, "
        "f.remise_taxe, l.id_bien_affecte AS id_bien, b.id_societe AS id_societe "
        "FROM flux_financiers f LEFT JOIN locataires l ON l.id_locataire = f.id_locataire "
        "LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte "
        f"WHERE f.id_transaction IN ({','.join('?' * len(ids))})", ids).fetchall()}

def _garde_neutre():
    return {'bloquant': False, 'message': None, 'mois_bloquants': [], 'mois_non_calcules': [], 'signal': None, 'phrase': None}

def garde_documents_cites(conn, citees_par_locataire, document):
    """Documentation retirée de la version publique."""
    flux = colonnes_flux_cites(conn, [i for citees in citees_par_locataire.values() for _, i in citees])
    gardes = garde_flux_cites(conn, citees_par_locataire, flux, document) if flux else {}
    resultat = {}
    for id_locataire, citees in citees_par_locataire.items():
        garde = gardes.get(id_locataire) or _garde_neutre()
        lignes = [flux[i] for _, i in citees if i in flux]
        id_bien = lignes[0]['id_bien'] if lignes else None
        if _bail_habitation_sans_tva(conn, id_bien, lignes):
            garde = _garde_neutre()
        else:

            non_figes = [m for m, i in citees if i in flux and not _figee_hors_taxe(flux[i])]
            if not garde['bloquant'] and non_figes and blocage_forfait_ttc(conn, id_locataire):
                garde = {**garde, 'bloquant': True, 'message': TEXTE_BLOQUE_FORFAIT_TTC, 'mois_bloquants': non_figes}
        resultat[id_locataire] = garde
    return resultat

def garde_relances(conn, citees_par_locataire):
    """Documentation retirée de la version publique."""
    return garde_documents_cites(conn, citees_par_locataire, 'relance')

def garde_solde(conn, citees_par_locataire):
    """Documentation retirée de la version publique."""
    return garde_documents_cites(conn, citees_par_locataire, 'solde')
