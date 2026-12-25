# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from html import escape

from db.deduction_loi import HABITATION, MOBILITE, famille_regime
from db.nature_travaux import TYPES_LOT_LOCAL_NON_HABITATION
from db.fiscal.tva_echeance import (
    CONTEXTE_SANS_BIEN, PIED_TVA_PAS_FACTURE, PIED_TVA_REFERENCE, SIGNAL_FORFAIT, TAXE, TEXTE_BLOQUE_FORFAIT_TTC, TvaIllisible,
    confrontation_illisible, confrontation_tva, contexte_document_tva, contexte_tva_du_bien, lecture_periode, ligne_retiree,
    parametres_bail_tva, signaux_ecran_tva, tva_du_flux)
from db.tva_nature_loyer import NATURE_HT
from db.tva_saisie import tva_reste_du_flux

PIED_TVA_REFERENCES = "Factures {liste}, émises par {nom_societe}."
_UNE_FACTURE_DE_LA_LISTE = "n° {numero} du {date}"

def factures_du_document(conn, ids_flux):
    """Documentation retirée de la version publique."""
    from db.factures_loyer import factures_des_flux
    return factures_des_flux(conn, list(ids_flux))

def texte_facture(factures, nom_societe):
    """Documentation retirée de la version publique."""
    if not factures:
        return ''
    if len(factures) == 1:
        return PIED_TVA_REFERENCE.format(numero=factures[0]['numero'], date=factures[0]['date'], nom_societe=nom_societe)
    morceaux = [_UNE_FACTURE_DE_LA_LISTE.format(numero=f['numero'], date=f['date']) for f in factures]
    return PIED_TVA_REFERENCES.format(liste=", ".join(morceaux[:-1]) + " et " + morceaux[-1], nom_societe=nom_societe)

def _signal_forfait(conn, id_locataire, signal):
    """Documentation retirée de la version publique."""
    bail = conn.execute("SELECT id_bien_affecte, type_charges, mode_charges_commercial FROM locataires WHERE id_locataire = ?",
                        (id_locataire,)).fetchone()
    if bail is None:
        return None
    contexte = CONTEXTE_SANS_BIEN if bail['id_bien_affecte'] is None else contexte_tva_du_bien(conn, bail['id_bien_affecte'])
    return signal if signal in signaux_ecran_tva(contexte, bail['type_charges'], bail['mode_charges_commercial']) else None

def blocage_forfait_ttc(conn, id_locataire):
    """Documentation retirée de la version publique."""
    return _signal_forfait(conn, id_locataire, TEXTE_BLOQUE_FORFAIT_TTC)

def signal_forfait(conn, id_locataire):
    """Documentation retirée de la version publique."""
    return _signal_forfait(conn, id_locataire, SIGNAL_FORFAIT)

class RefusAvecLien(str):
    """Documentation retirée de la version publique."""

    def __new__(cls, texte, lien):
        self = super().__new__(cls, texte)
        self.lien = lien
        return self

def page_document_bloque(message, lien=None, geste=None, titre='Document bloqué'):
    """Documentation retirée de la version publique."""
    if lien is None:
        lien = getattr(message, 'lien', None)
    corps = f"<p>{escape(message)}</p>"
    if lien and lien[0]:
        corps += f'<p><a href="{escape(lien[0])}">{escape(lien[1])}</a></p>'
    if geste and geste[0]:
        from flask_wtf.csrf import generate_csrf
        adresse, texte, champs = geste
        caches = [('csrf_token', generate_csrf()), *champs.items()]
        entrees = ''.join(f'<input type="hidden" name="{escape(str(nom))}" value="{escape(str(valeur))}">' for nom, valeur in caches)
        corps += f'<form method="post" action="{escape(adresse)}">{entrees}<button type="submit">{escape(texte)}</button></form>'
    return (f"<!DOCTYPE html><html lang=\"fr\"><meta charset=\"utf-8\"><title>{escape(titre)}</title>"
            f"<body>{corps}</body></html>")

def refus_document_periode(data, statut):
    """Documentation retirée de la version publique."""
    doc_tva = (data or {}).get('doc_tva') or {}
    message = doc_tva.get('refus')
    return (page_document_bloque(message, doc_tva.get('refus_lien')), statut) if message else None

TEXTE_COURRIEL_TVA_A_VENIR = "Courriel avec TVA : prévu dans la version suivante."

def document_porte_une_tva(document):
    """Documentation retirée de la version publique."""
    return bool((document or {}).get('doc_tva'))

def refus_envoi_document(document, identite):
    """Documentation retirée de la version publique."""
    message = ((document or {}).get('doc_tva') or {}).get('refus')
    if not message:
        return None
    confrontation = document.get('confrontation_tva')
    return {'message': message, 'ligne_retiree': (ligne_retiree(confrontation, identite) if confrontation is not None else None) or message}

def _porte_une_tva_figee(f):
    """Documentation retirée de la version publique."""
    try:
        return tva_du_flux(f).statut == TAXE
    except TvaIllisible:
        return True

def _figee_hors_taxe(f):
    """Documentation retirée de la version publique."""
    try:
        figee = tva_du_flux(f)
    except TvaIllisible:
        return False
    return figee.statut == TAXE and figee.nature == NATURE_HT

def _bail_habitation_sans_tva(conn, id_bien, flux):
    """Documentation retirée de la version publique."""
    if id_bien is None:
        return False
    if any(_porte_une_tva_figee(f) for f in flux):
        return False
    bien = conn.execute("SELECT regime_location, type_activite_lmnp, type_lot FROM biens WHERE id_bien = ?", (id_bien,)).fetchone()
    if bien is None:
        return False
    return (famille_regime(bien['regime_location']) in (HABITATION, MOBILITE)
            and not (bien['type_activite_lmnp'] or '').strip()
            and (bien['type_lot'] or '').strip() not in TYPES_LOT_LOCAL_NON_HABITATION)

TEXTE_SOCIETE_INTROUVABLE = ("Ce document ne peut pas être émis : la société du bien est introuvable ou n'a pas de nom, alors que la TVA y figure. "
                             "Renseignez le nom de la société sur sa fiche, puis rouvrez le document.")

def _champ(ligne, cle):
    """Documentation retirée de la version publique."""
    return (ligne[cle] if cle in ligne.keys() else None) or ''

def tva_document_flux(conn, flux, document, contextes=None):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import remise_flux
    from db.avis_periodicite import (TEXTE_QUITTANCE_DU_TRIMESTRE, avis_du_trimestre, libelle_trimestre,
                                     lien_quittance_du_trimestre)
    code = document.get('code')
    if code in (None, 'aucun') or document.get('avant_reprise'):
        return {}
    f = conn.execute("SELECT id_transaction, mois_facturation, loyer_hc_appele, charges_appelees, taux_tva_pdm, tva_appelee, tva_base_ht, "
                     "remise_base, remise_taxe FROM flux_financiers WHERE id_transaction = ?", (flux['id_transaction'],)).fetchone()
    bail = conn.execute("SELECT id_locataire, id_bien_affecte, identite_complete FROM locataires WHERE id_locataire = ?",
                        (flux['id_locataire'],)).fetchone()
    if f is None or bail is None or _bail_habitation_sans_tva(conn, bail['id_bien_affecte'], [f]):
        return {}
    id_bien = bail['id_bien_affecte']
    if id_bien is None:
        contexte = CONTEXTE_SANS_BIEN
    elif contextes is not None and id_bien in contextes:
        contexte = contextes[id_bien]
    else:
        contexte = contexte_tva_du_bien(conn, id_bien)
    try:
        figee = tva_du_flux(f)
        confrontation = confrontation_tva(figee, contexte, f['loyer_hc_appele'], f['charges_appelees'], remise_flux(f),
                                          'quittance' if code == 'quittance' else 'recu',
                                          tva_reste=tva_reste_du_flux(conn, f['id_transaction']),
                                          **parametres_bail_tva(conn, bail['id_locataire'], f['charges_appelees']))
    except TvaIllisible:
        figee, confrontation = None, confrontation_illisible(f['mois_facturation'], bail['identite_complete'] or str(bail['id_locataire']))
    nom_societe = _champ(flux, 'nom_societe').strip()
    if not nom_societe and id_bien is not None:
        ligne_soc = conn.execute("SELECT s.nom_societe FROM biens b JOIN societes s ON s.id_societe = b.id_societe WHERE b.id_bien = ?",
                                 (id_bien,)).fetchone()
        nom_societe = ((ligne_soc['nom_societe'] if ligne_soc else '') or '').strip()
    doc_tva = contexte_document_tva(figee, confrontation, nom_societe, _champ(flux, 'num_tva'))

    doc_tva['blocage_forfait'] = None if _figee_hors_taxe(f) else blocage_forfait_ttc(conn, bail['id_locataire'])
    doc_tva['signal_forfait'] = signal_forfait(conn, bail['id_locataire'])
    doc_tva['texte_facture'] = (texte_facture(factures_du_document(conn, [f['id_transaction']]), nom_societe)
                                if doc_tva['affichee'] and _champ(flux, 'type_lot') == 'Local commercial' else '')
    doc_tva['refus'] = confrontation.message if confrontation.bloquant else doc_tva['blocage_forfait']
    if doc_tva['affichee'] and not nom_societe and not doc_tva['refus']:
        doc_tva['refus'] = TEXTE_SOCIETE_INTROUVABLE

    if not doc_tva['refus'] and libelle_trimestre(f['mois_facturation']) is not None and avis_du_trimestre(conn, bail['id_locataire']):
        doc_tva['refus'] = TEXTE_QUITTANCE_DU_TRIMESTRE.format(trimestre=libelle_trimestre(f['mois_facturation']))
        doc_tva['refus_lien'] = lien_quittance_du_trimestre(bail['id_locataire'], f['mois_facturation'])
    return {'echeance_tva': figee, 'confrontation_tva': confrontation, 'doc_tva': doc_tva, 'texte_facture': doc_tva['texte_facture'],
            'pied_pas_facture': PIED_TVA_PAS_FACTURE, 'blocage_forfait': doc_tva['blocage_forfait']}

def lecture_tva_periode(conn, doc, loc, libelle):
    """Documentation retirée de la version publique."""
    if doc.get('code') == 'aucun' or doc.get('avant_reprise') or not doc['lignes']:
        return None
    from db.ventilation_loyers import remise_flux
    ids = [ligne.id_transaction for ligne in doc['lignes']]
    flux = {r['id_transaction']: r for r in conn.execute(
        "SELECT id_transaction, loyer_hc_appele, charges_appelees, taux_tva_pdm, tva_appelee, tva_base_ht, remise_base, remise_taxe "
        f"FROM flux_financiers WHERE id_transaction IN ({','.join('?' * len(ids))})", ids).fetchall()}
    if _bail_habitation_sans_tva(conn, loc['id_bien_affecte'], flux.values()):
        return None
    contexte = CONTEXTE_SANS_BIEN if loc['id_bien_affecte'] is None else contexte_tva_du_bien(conn, loc['id_bien_affecte'])
    identite = loc['identite_complete'] or str(loc['id_locataire'])
    lectures, ht_par_flux, hors_base_par_flux = [], {}, {}
    for ligne in doc['lignes']:
        f = flux[ligne.id_transaction]
        try:
            figee = tva_du_flux(f)
        except TvaIllisible:
            lectures.append((libelle(ligne.mois), None, confrontation_illisible(libelle(ligne.mois), identite)))
            continue
        confrontation = confrontation_tva(figee, contexte, f['loyer_hc_appele'], f['charges_appelees'], remise_flux(f), 'quittance',
                                          tva_reste=tva_reste_du_flux(conn, ligne.id_transaction),
                                          **parametres_bail_tva(conn, loc['id_locataire'], f['charges_appelees']))
        lectures.append((libelle(ligne.mois), figee, confrontation))

        if figee.statut == TAXE and not confrontation.bloquant:
            ht_par_flux[ligne.id_transaction] = figee.base_ht
            hors_base_par_flux[ligne.id_transaction] = figee.charges_hors_base
    nom_societe = loc['nom_societe'] or ''
    lu = lecture_periode(lectures, nom_societe, loc['num_tva'])
    lu['ht_par_flux'] = ht_par_flux
    lu['hors_base_par_flux'] = hors_base_par_flux
    lu['texte_facture'] = (texte_facture(factures_du_document(conn, ids), nom_societe)
                           if lu['affichee'] and loc['type_lot'] == 'Local commercial' else '')

    lu['blocage_forfait'] = (None if all(_figee_hors_taxe(flux[ligne.id_transaction]) for ligne in doc['lignes'])
                             else blocage_forfait_ttc(conn, loc['id_locataire']))
    lu['signal_forfait'] = signal_forfait(conn, loc['id_locataire'])
    lu['refus'] = lu['message'] if lu['bloquant'] else lu['blocage_forfait']
    return lu
