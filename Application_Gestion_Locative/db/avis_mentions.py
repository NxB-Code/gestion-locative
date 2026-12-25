# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from db.avis_facture import avis_tient_lieu_de_facture
from db.factures_loyer import (RAISON_BAIL_INCOMPLET, RAISON_SOCIETE_INCOMPLETE, TEXTE_LIEN_FICHE_BAIL, TEXTE_LIEN_FICHE_SOCIETE,
                               TEXTE_REFUS_EMISSION, TEXTE_SIGNAL_EXIGIBILITE)
from db.fiscal.tva_echeance import PIED_TVA_PAS_FACTURE
from db.tva_exigibilite import exigibilite_tva

FORME_INDIVISION = 'Indivision'
ETATS_DE_FACTURE = ('emis', 'emissible')
ETATS_SANS_FACTURE = ('couvert', 'autre')

def _absent(valeur):
    """Documentation retirée de la version publique."""
    return valeur is None or str(valeur).strip() == ''

def _propre(valeur):
    return '' if valeur is None else str(valeur).strip()

def champs_manquants(loc):
    """Documentation retirée de la version publique."""
    from db.quittances_presentation import forme_est_nom_propre
    societe, bail = [], []
    if _absent(loc.get('siren')):
        societe.append('son SIREN')
    if _absent(loc.get('num_tva')):
        societe.append('son numéro de TVA')
    forme = loc.get('forme_juridique')
    if not (forme_est_nom_propre(forme) or _propre(forme) == FORME_INDIVISION):
        if _absent(forme):
            societe.append('sa forme juridique')
        capital = loc.get('capital_social')
        if capital is None or str(capital).strip() in ('', '0'):
            societe.append('son capital social')
        if _absent(loc.get('rcs')):
            societe.append('son numéro RCS')
        if _absent(loc.get('greffe')):
            societe.append('la ville de son greffe')
    if _absent(loc.get('adresse_siege')):
        societe.append("l'adresse de son siège")
    if _absent(loc.get('jour_limite_paiement')):
        bail.append('le jour de paiement du loyer')
    if _absent(loc.get('adresse_preneur')):
        bail.append("l'adresse du locataire")
    return societe, bail

def _joindre(libelles):
    """Documentation retirée de la version publique."""
    if len(libelles) == 1:
        return libelles[0]
    return ', '.join(libelles[:-1]) + ' ni ' + libelles[-1]

def lien_fiche_societe(id_societe):
    """Documentation retirée de la version publique."""
    from flask import has_request_context, url_for
    adresse = url_for('societes.societes_modifier', id_societe=id_societe) if has_request_context() else None
    return adresse, TEXTE_LIEN_FICHE_SOCIETE

def refus_mentions(loc):
    """Documentation retirée de la version publique."""
    from flask import has_request_context, url_for
    societe, bail = champs_manquants(loc)
    if societe:
        raison = RAISON_SOCIETE_INCOMPLETE.format(champs=_joindre(societe))
        return TEXTE_REFUS_EMISSION.format(raison=raison), lien_fiche_societe(loc.get('id_societe'))
    if bail:
        raison = RAISON_BAIL_INCOMPLET.format(champs=_joindre(bail))
        adresse = url_for('locataires.locataires_modifier', id_locataire=loc.get('id_locataire')) if has_request_context() else None
        return TEXTE_REFUS_EMISSION.format(raison=raison), (adresse, TEXTE_LIEN_FICHE_BAIL)
    return None

def mois_partiel(loc, periode):
    """Documentation retirée de la version publique."""
    from db import loyers
    from db.quittances_presentation import mois_du_trimestre
    if '-T' in periode:
        annee, rang = periode.split('-T')
        les_mois = mois_du_trimestre(annee, rang)
    else:
        les_mois = (periode,)
    for mois in les_mois:
        if loyers.calculer_prorata_loyer(dict(loc), mois).get('appliquer'):
            return mois
    return None

def prix_unitaire_commun(lignes):
    """Documentation retirée de la version publique."""
    montants = [ligne.get('montant') if isinstance(ligne, dict) else getattr(ligne, 'montant', None) for ligne in (lignes or [])]
    if not montants or montants[0] is None or any(m != montants[0] for m in montants):
        return None
    return montants[0]

def marque_non_facture(loc, doc_tva, etat):
    """Documentation retirée de la version publique."""
    if not (doc_tva and doc_tva.get('affichee')) or etat not in ETATS_SANS_FACTURE:
        return ''
    return PIED_TVA_PAS_FACTURE if avis_tient_lieu_de_facture((loc or {}).get('id_societe')) else ''

def mentions_facture(loc, doc_tva, etat, *, mois, trimestre=None, loyer_ht=None):
    """Documentation retirée de la version publique."""
    from db.quittances_presentation import periode_mois_texte, periode_trimestre_texte
    loc = loc or {}
    if not (doc_tva and doc_tva.get('affichee')) or etat not in ETATS_DE_FACTURE:
        return None
    id_societe = loc.get('id_societe')
    exigibilite = exigibilite_tva(id_societe)
    if trimestre:
        periode = periode_trimestre_texte(trimestre['annee'], trimestre['rang'])
        prix = prix_unitaire_commun(trimestre.get('lignes'))
    else:
        periode = periode_mois_texte(mois)
        prix = loyer_ht
    return {
        'siren': _propre(loc.get('siren')),
        'num_tva': _propre(loc.get('num_tva')),
        'adresse_preneur': _propre(loc.get('adresse_preneur')),
        'periode': periode[:1].lower() + periode[1:],
        'prix_unitaire_ht': prix,
        'debits': exigibilite == 'debits',
        'signal_exigibilite': exigibilite is None,
        'refus': refus_mentions(loc) if etat == 'emissible' else None,
        'texte_signal_exigibilite': TEXTE_SIGNAL_EXIGIBILITE,
        'lien_societe': lien_fiche_societe(id_societe),
    }
