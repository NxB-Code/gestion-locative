# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from db.avis_facture import avis_tient_lieu_de_facture
from db.fiscal.tva_echeance import (
    A_RENSEIGNER, CONTEXTE_SANS_BIEN, TAXE, TEXTE_BLOQUE_FORFAIT_TTC, TvaIllisible, confrontation_illisible, confrontation_tva,
    contexte_document_tva, contexte_tva_du_bien, libelle_mois_tva, parametres_bail_tva, signaux_ecran_tva, tva_du_flux)
from db.quittances_presentation import (
    MOIS_AVEC_ELISION, bien_taxe_a_taux_tva_invalide, mois_en_lettres, nom_du_mois)
from db.quittances_tva import (
    TEXTE_SOCIETE_INTROUVABLE, RefusAvecLien, _bail_habitation_sans_tva, _figee_hors_taxe, blocage_forfait_ttc, factures_du_document,
    texte_facture)
from db.tva_geste import lien_du_geste
from db.tva_saisie import tva_reste_du_flux

def refus_avis_sans_flux(conn, id_locataire, mois):
    """Documentation retirée de la version publique."""
    bail = conn.execute("SELECT id_bien_affecte FROM locataires WHERE id_locataire = ?", (id_locataire,)).fetchone()
    if bail is None or bail['id_bien_affecte'] is None:
        return None
    if _bail_habitation_sans_tva(conn, bail['id_bien_affecte'], []):
        return None
    if contexte_tva_du_bien(conn, bail['id_bien_affecte']).statut not in (TAXE, A_RENSEIGNER):
        return None
    liaison = "d'" if nom_du_mois(mois) in MOIS_AVEC_ELISION else 'de '
    return (f'Loyer {liaison}{mois_en_lettres(mois)} non généré : générez le loyer du mois (Opérations, « Générer les loyers ») '
            "avant l'avis.")

def signal_du_trimestre(mois3, docs):
    """Documentation retirée de la version publique."""
    lus = [(libelle_mois_tva(mois), doc) for mois, doc in zip(mois3, docs) if doc]
    textes = {}
    for libelle, doc in lus:
        if doc.get('message'):
            textes.setdefault(doc['message'], []).append(libelle)
    return {'message': ' '.join(f"{', '.join(mois)} : {texte}" for texte, mois in textes.items()) or None,
            'lien_geste': next((doc['lien_geste'] for _libelle, doc in lus if doc.get('lien_geste')), None),
            'mois_differents': [mois for _libelle, doc in lus for mois in doc.get('mois_differents') or []]}

def tva_avis(conn, id_locataire, id_transaction=None):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import remise_flux
    bail = conn.execute("SELECT id_locataire, id_bien_affecte, identite_complete, type_charges, mode_charges_commercial "
                        "FROM locataires WHERE id_locataire = ?", (id_locataire,)).fetchone()
    if bail is None:
        return {}
    f = None
    if id_transaction:
        f = conn.execute("SELECT id_transaction, mois_facturation, loyer_hc_appele, charges_appelees, taux_tva_pdm, tva_appelee, "
                         "tva_base_ht, remise_base, remise_taxe FROM flux_financiers WHERE id_transaction = ?", (id_transaction,)).fetchone()
    id_bien = bail['id_bien_affecte']
    if f is not None and _bail_habitation_sans_tva(conn, id_bien, [f]):
        return {}
    bien = None if id_bien is None else conn.execute(
        "SELECT b.taux_tva, b.type_lot, s.id_societe, s.nom_societe, s.num_tva FROM biens b LEFT JOIN societes s ON s.id_societe = b.id_societe "
        "WHERE b.id_bien = ?", (id_bien,)).fetchone()
    if bien_taxe_a_taux_tva_invalide(conn, id_bien, [f] if f is not None else []):
        return {'taux_invalide': True, 'doc_tva': None, 'refus': None}
    if f is None:
        return {}
    contexte = CONTEXTE_SANS_BIEN if id_bien is None else contexte_tva_du_bien(conn, id_bien)
    identite = bail['identite_complete'] or str(bail['id_locataire'])
    try:
        figee = tva_du_flux(f)
        confrontation = confrontation_tva(figee, contexte, f['loyer_hc_appele'], f['charges_appelees'], remise_flux(f), 'avis',
                                         tva_reste=tva_reste_du_flux(conn, f['id_transaction']),
                                         **parametres_bail_tva(conn, id_locataire, f['charges_appelees']))
    except TvaIllisible:
        figee, confrontation = None, confrontation_illisible(f['mois_facturation'], identite)
    nom_societe = ((bien['nom_societe'] if bien is not None else '') or '').strip()
    num_tva = (bien['num_tva'] if bien is not None else '') or ''
    id_societe_bien = bien['id_societe'] if bien is not None else None
    variante_pied = 'aucune' if avis_tient_lieu_de_facture(id_societe_bien, conn) else None
    doc_tva = contexte_document_tva(figee, confrontation, nom_societe, num_tva, variante_pied)

    doc_tva['blocage_forfait'] = None if _figee_hors_taxe(f) else blocage_forfait_ttc(conn, bail['id_locataire'])
    doc_tva['signaux'] = [s for s in signaux_ecran_tva(contexte, bail['type_charges'], bail['mode_charges_commercial'])
                          if s != TEXTE_BLOQUE_FORFAIT_TTC]
    local_commercial = bien is not None and (bien['type_lot'] or '') == 'Local commercial'
    doc_tva['local_commercial'] = local_commercial
    doc_tva['texte_facture'] = (texte_facture(factures_du_document(conn, [f['id_transaction']]), nom_societe)
                                if doc_tva['affichee'] and local_commercial else '')
    doc_tva['lien_geste'] = lien_du_geste(confrontation, f['id_transaction'])
    doc_tva['mois_differents'] = [f['mois_facturation']] if confrontation.cas == 'F3xV4_diff' else []
    doc_tva['refus'] = confrontation.message if confrontation.bloquant else doc_tva['blocage_forfait']
    if confrontation.bloquant and doc_tva['lien_geste']:
        doc_tva['refus'] = RefusAvecLien(confrontation.message, doc_tva['lien_geste'])
    if doc_tva['affichee'] and not nom_societe and not doc_tva['refus']:
        doc_tva['refus'] = TEXTE_SOCIETE_INTROUVABLE
    return {'taux_invalide': False, 'echeance': figee, 'confrontation': confrontation, 'doc_tva': doc_tva, 'refus': doc_tva['refus']}
