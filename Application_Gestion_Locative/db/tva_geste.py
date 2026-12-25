# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from typing import NamedTuple

from db.fiscal import tva_echeance as te
from services.refus_metier import RefusMetier

LIBELLE_CALCULER = "Calculer la TVA de cette échéance"
LIBELLE_RECALCULER = "Recalculer la TVA de cette échéance"
TEXTE_FACTURE = ("{mois} : TVA non modifiée. Ce mois figure dans la facture {numero} du {date}. Faites établir la correction hors du "
                 "logiciel.")
TEXTE_EXERCICE = ("{mois} : TVA non modifiée. L'exercice qui contient ce mois est clos ou archivé. Établissez cet avis hors du "
                  "logiciel.")
TEXTE_EXERCICE_PAIEMENT = ("{mois} : TVA non modifiée. Ce loyer a été payé en {paiement}, dans un exercice clos ou archivé. Établissez "
                           "cet avis hors du logiciel.")
TEXTE_DATE_PAIEMENT = ("{mois} : TVA non modifiée. Un paiement de ce loyer n'a pas de date lisible. Corrigez cette date, puis "
                       "recommencez.")
TEXTE_DECLARATION = ("{mois} : TVA non modifiée. Une déclaration de TVA déposée, du {debut} au {fin}, couvre ce mois ou le mois où ce "
                     "loyer a été payé. Établissez cet avis hors du logiciel.")
TEXTE_COMPTABILITE = ("{mois} : TVA non modifiée. De la TVA collectée figure déjà en comptabilité pour ce mois, ou pour le mois où ce "
                      "loyer a été payé. Établissez cet avis hors du logiciel.")
TEXTE_DECLARE = ("{mois} : TVA non modifiée. Ce loyer figure dans une déclaration de revenus déjà faite. Établissez cet avis hors du "
                 "logiciel.")
TEXTE_REMISE = ("{mois} : TVA non modifiée. Une remise est accordée sur ce loyer. Annulez-la dans la liste des loyers, puis "
                "recommencez.")
TEXTE_INCALCULABLE = "{mois} : TVA non modifiée. La fiche du bien et le bail ne permettent pas de la calculer."
TEXTE_FAIT = "{mois} : TVA enregistrée. Montant appelé : {avant} → {apres}. Le solde du locataire a suivi."
TITRE_FAIT = "TVA enregistrée"
TEXTE_APERCU_PERIME = ("Le loyer, un paiement, le bail ou la fiche du bien a changé depuis cet aperçu. Rien n'a été écrit : vérifiez les "
                       "nouveaux montants.")
TEXTE_DOCUMENTS_REMIS = ("Si un avis ou une quittance de ce mois a déjà été remis au locataire, remettez-lui un nouveau document.")
TEXTE_OUVRIR_AVIS_DU_MOIS = "Ouvrir l'avis du mois"
JOURNAL_CALCUL = "TVA de l'échéance calculée à la demande"
JOURNAL_RECALCUL = "TVA de l'échéance recalculée à la demande"

_CAS_A_CALCULER = ('F1xV4', 'F2xV4', te.CAS_ILLISIBLE)
_CAS_A_RECALCULER = ('F3xV1', 'F3xV2', 'F3xV4_diff')

_TEXTES_DE_PROTECTION = {'facture': TEXTE_FACTURE, 'exercice': TEXTE_EXERCICE, 'date_paiement': TEXTE_DATE_PAIEMENT,
                         'exercice_paiement': TEXTE_EXERCICE_PAIEMENT, 'declaration': TEXTE_DECLARATION,
                         'comptabilite': TEXTE_COMPTABILITE}
_MONTANT_APPELE = 'Montant appelé (loyer, charges et TVA)'
_INTITULES = ('Loyer', 'Charges', 'Taux de TVA', 'TVA', _MONTANT_APPELE, 'Déjà encaissé', 'Reste à payer')

class RefusGesteTva(RefusMetier):
    """Documentation retirée de la version publique."""

class ApercuPerime(Exception):
    """Documentation retirée de la version publique."""

class Proposition(NamedTuple):
    """Documentation retirée de la version publique."""
    id_locataire: str
    mois: str
    libelle: str
    avant: tuple
    apres: tuple
    ligne: dict
    encaisse: int
    jeton: str

def lien_du_geste(confrontation, id_transaction):
    """Documentation retirée de la version publique."""
    if confrontation is None:
        return None
    if confrontation.cas in _CAS_A_CALCULER:
        libelle = LIBELLE_CALCULER
    elif confrontation.cas in _CAS_A_RECALCULER:
        libelle = LIBELLE_RECALCULER
    else:
        return None
    from flask import has_request_context, url_for
    adresse = url_for('locatif.tva_echeance_geste', id_transaction=id_transaction) if has_request_context() else None
    return adresse, libelle

def preparer(conn, id_transaction):
    """Documentation retirée de la version publique."""
    from db.avis_tva import tva_avis
    from db.fiscal.tva_echeance import parametres_bail_tva
    from db.tva_recalcul import _societe_du_locataire, protection_du_loyer
    from db.tva_saisie import _brut, _contexte, _id_bien, _ligne_avant, _lignes, avec_triplet, tva_avec_reste
    from db.ventilation_loyers import remise_flux
    ligne = _ligne_avant(conn, id_transaction)
    if ligne is None:
        return None
    lu = _lignes(conn, "SELECT mois_facturation, total_encaisse_reel FROM flux_financiers WHERE id_transaction = ?", (id_transaction,))[0]
    id_locataire, mois = ligne['id_locataire'], lu['mois_facturation']
    confrontation = tva_avis(conn, id_locataire, id_transaction).get('confrontation')
    lien = lien_du_geste(confrontation, id_transaction)
    if lien is None:
        return None
    loyer, charges = ligne['loyer_hc_appele'], ligne['charges_appelees']
    contexte = _contexte(conn, _id_bien(conn, id_locataire))
    bail = te.parametres_bail_tva(conn, id_locataire, charges)
    lettres = te.libelle_mois_tva(mois)
    if confrontation.cas == te.CAS_ILLISIBLE:

        sans_tva = te.confrontation_tva(te.tva_du_flux(avec_triplet(ligne, (None, 0, None))), contexte, loyer, charges,
                                        remise_flux(ligne), 'avis', **parametres_bail_tva(conn, id_locataire, charges))
        if sans_tva.cas in ('F1xV3', 'F1xV4_bail'):
            raise RefusGesteTva(sans_tva.message)
    if remise_flux(ligne):
        raise RefusGesteTva(TEXTE_REMISE.format(mois=lettres))
    id_societe = _societe_du_locataire(conn, id_locataire)
    if id_societe is None:
        raise RefusGesteTva(TEXTE_INCALCULABLE.format(mois=lettres))
    protection = protection_du_loyer(conn, id_societe, id_transaction, mois)
    if protection is not None:
        motif, valeurs = protection
        raise RefusGesteTva(_TEXTES_DE_PROTECTION[motif].format(mois=lettres, **valeurs))
    try:
        apres = te.figement_tva(loyer, charges, contexte, **bail)
    except ValueError:
        apres = None
    if apres is None or (apres[0] is None and contexte.statut != te.SANS_CARTE):
        try:
            statut = te.tva_echeance(loyer, charges, 0, contexte, **bail).statut
        except ValueError:
            statut = None
        if statut == te.BLOQUE_FORFAIT_TTC:
            raise RefusGesteTva(te.TEXTE_BLOQUE_FORFAIT_TTC)
        raise RefusGesteTva(TEXTE_INCALCULABLE.format(mois=lettres))
    apres = tva_avec_reste(conn, id_locataire, mois, apres)
    avant = _brut(ligne)
    if avant == tuple(apres):
        return None
    encaisse = lu['total_encaisse_reel'] or 0
    jeton = '|'.join(str(v) for v in (*avant, *apres, loyer, charges, encaisse))
    return Proposition(id_locataire, mois, lien[1], avant, tuple(apres), ligne, encaisse, jeton)

def _colonne(ligne, triplet, encaisse):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import euros_fr
    from db.tva_saisie import avec_triplet
    from db.ventilation_loyers import appel_propre_flux
    copie = avec_triplet(ligne, triplet)
    loyer, charges = euros_fr(ligne['loyer_hc_appele'] or 0), euros_fr(ligne['charges_appelees'] or 0)
    try:
        echeance = te.tva_du_flux(copie)
    except te.TvaIllisible:
        return [loyer, charges, 'illisible', 'illisible', 'illisible', euros_fr(encaisse), 'illisible']
    if echeance.tva is not None:
        loyer += {te.NATURE_HT: ' (hors taxe)', te.NATURE_TTC: ' (TVA comprise)'}.get(echeance.nature, '')
    taux = 'non calculé' if triplet[0] is None else 'non soumis' if triplet[0] == 0 else te.libelle_taux(triplet[0])
    if echeance.tva is None:
        montant = 'aucune'
    elif echeance.nature == te.NATURE_TTC:
        montant = f"{euros_fr(echeance.tva)} (comprise dans le loyer)"
    else:
        montant = euros_fr(echeance.tva)
    appele = appel_propre_flux(copie)
    reste = appele - encaisse
    solde = f"Trop-perçu {euros_fr(-reste)}" if reste < 0 else euros_fr(reste)
    return [loyer, charges, taux, montant, euros_fr(appele), euros_fr(encaisse), solde]

def lignes_de_l_apercu(proposition):
    """Documentation retirée de la version publique."""
    colonnes = [_colonne(proposition.ligne, triplet, proposition.encaisse) for triplet in (proposition.avant, proposition.apres)]
    return list(zip(_INTITULES, *colonnes))

def texte_fait(proposition):
    """Documentation retirée de la version publique."""
    avant, apres = next(ligne[1:] for ligne in lignes_de_l_apercu(proposition) if ligne[0] == _MONTANT_APPELE)
    return TEXTE_FAIT.format(mois=te.libelle_mois_tva(proposition.mois), avant=avant, apres=apres)

def appliquer(id_transaction, jeton):
    """Documentation retirée de la version publique."""
    from db import garde_gestes, loyers
    from db.core import get_db_context
    from db.tva_saisie import _Triplet, ecrire_tva_figee
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        proposition = preparer(conn, id_transaction)
        if proposition is None:
            return None
        if proposition.jeton != jeton:
            raise ApercuPerime()
        motif = JOURNAL_CALCUL if proposition.libelle == LIBELLE_CALCULER else JOURNAL_RECALCUL

        try:
            with garde_gestes.garde_du_loyer(conn, id_transaction, {}):
                ecrire_tva_figee(conn, id_transaction, _Triplet(proposition.apres, avant=proposition.avant, motif=motif))
                loyers.recaler_chaine_locataire(proposition.id_locataire, conn, cause="calcul de la TVA de l'échéance")
        except garde_gestes.QuestionExerciceDeclare:
            raise RefusGesteTva(TEXTE_DECLARE.format(mois=te.libelle_mois_tva(proposition.mois))) from None
    return proposition
