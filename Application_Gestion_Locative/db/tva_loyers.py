"""Documentation retirée de la version publique."""
import math
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Optional

from db.fiscal._commun import _arrondi_demi_haut
from db.migration_tva_loyers import REGIMES

REGIMES_TAXABLES = ('taxable_plein_droit', 'taxable_option')
TAUX_MAX_PDM = 10000

MENTIONS = {
    'exonere': '',
    'franchise': 'TVA non applicable, art. 293 B du CGI',
    'taxable_plein_droit': '',
    'taxable_option': 'Option pour la TVA, art. 260 2° du CGI',
}

class TVARefus(ValueError):
    """Documentation retirée de la version publique."""

class TVANonDecidee(TVARefus):
    """Documentation retirée de la version publique."""

class TVASocieteNonAssujettie(TVARefus):
    """Documentation retirée de la version publique."""

class TVANumeroManquant(TVARefus):
    """Documentation retirée de la version publique."""

class TVATauxNul(TVARefus):
    """Documentation retirée de la version publique."""

class TVARegimeIllisible(TVARefus):
    """Documentation retirée de la version publique."""

class TVAFranchiseSocieteAssujettie(TVARefus):
    """Documentation retirée de la version publique."""

class TVAAssujettissementIllisible(TVARefus):
    """Documentation retirée de la version publique."""

@dataclass(frozen=True)
class DecisionTVA:
    regime: str
    taux_pdm: int
    mention: str
    motif: str

@dataclass(frozen=True)
class LigneTVA:
    code: str
    libelle: str
    ht: int
    taxable: bool
    taux_pdm: Optional[int]

@dataclass(frozen=True)
class MontantsTVA:
    lignes: tuple
    ht_par_taux: dict
    tva_par_taux: dict
    base_taxable: int
    total_ht: int
    total_tva: int
    total_ttc: int
    mention: str

def _entier(valeur, nom):
    """Documentation retirée de la version publique."""
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        raise TypeError(f"{nom} doit être un entier (centimes), reçu {valeur!r}")
    return valeur

def _taux(taux_pdm):
    """Documentation retirée de la version publique."""
    if taux_pdm is None:
        raise ValueError("taux de TVA non décidé (None) : il n'est pas lu comme 0")
    _entier(taux_pdm, 'taux_pdm')
    if not 0 <= taux_pdm <= TAUX_MAX_PDM:
        raise ValueError(f"taux de TVA hors de 0 à {TAUX_MAX_PDM} pour-dix-mille : {taux_pdm}")
    return taux_pdm

def _demi_haut_signe(numerateur, denominateur):
    """Documentation retirée de la version publique."""
    if denominateur == 0:
        raise ZeroDivisionError("dénominateur nul")
    if denominateur < 0:
        numerateur, denominateur = -numerateur, -denominateur
    signe = -1 if numerateur < 0 else 1
    return signe * _arrondi_demi_haut(abs(numerateur), denominateur)

def pdm_depuis_pourcentage(valeur) -> Optional[int]:
    """Documentation retirée de la version publique."""
    if valeur is None or isinstance(valeur, bool):
        return None
    if isinstance(valeur, str):
        valeur = valeur.strip().replace(',', '.')
        if not valeur:
            return None
    elif isinstance(valeur, float) and not math.isfinite(valeur):
        return None
    try:
        pourcent = Decimal(str(valeur))
    except (InvalidOperation, ValueError):
        return None
    if not pourcent.is_finite() or pourcent < 0 or pourcent > 100:
        return None
    pdm = pourcent * 100
    if pdm != pdm.to_integral_value():
        return None
    return int(pdm)

def libelle_taux(taux_pdm) -> str:
    """Documentation retirée de la version publique."""
    pourcent = Decimal(_taux(taux_pdm)) / 100
    texte = format(pourcent.normalize(), 'f')
    return texte.replace('.', ',') + ' %'

def mention_pour(regime) -> str:
    """Documentation retirée de la version publique."""
    if regime not in MENTIONS:
        raise TVARegimeIllisible(f"Régime de TVA inconnu : {regime!r}.")
    return MENTIONS[regime]

def _champ(objet, nom):
    """Documentation retirée de la version publique."""
    if objet is None:
        return None
    try:
        return objet[nom]
    except (KeyError, IndexError):
        return None

def _nom_contrat(contrat) -> str:
    return str(_champ(contrat, 'identite_complete') or _champ(contrat, 'id_locataire') or 'ce contrat')

def _nom_societe(societe) -> str:
    return str(_champ(societe, 'nom_societe') or 'la société')

def _societe_assujettie(societe) -> bool:
    """Documentation retirée de la version publique."""
    valeur = _champ(societe, 'assujetti_tva')
    if isinstance(valeur, str):
        valeur = valeur.strip()
    if valeur is None or valeur == '' or valeur == 0 or valeur == '0':
        return False
    if valeur == 1 or valeur == '1':
        return True
    raise TVAAssujettissementIllisible(
        f"La case « assujettie à la TVA » de {_nom_societe(societe)} a une valeur illisible ({valeur!r}) : ouvrez la fiche de la "
        "société, cochez ou décochez la case, puis enregistrez.")

def _numero_renseigne(societe) -> bool:
    return bool(str(_champ(societe, 'num_tva') or '').strip())

def decision_tva_contrat(contrat, societe) -> DecisionTVA:
    """Documentation retirée de la version publique."""
    regime = _champ(contrat, 'regime_tva')
    assujettie = _societe_assujettie(societe)
    nom_c, nom_s = _nom_contrat(contrat), _nom_societe(societe)

    if regime is None:
        if not assujettie:
            return DecisionTVA('exonere', 0, mention_pour('exonere'),
                               f"{nom_s} n'est pas assujettie à la TVA : contrat exonéré.")
        raise TVANonDecidee(
            f"Renseignez le régime de TVA du contrat de {nom_c} (fiche du locataire) avant de générer ou de rattacher "
            f"un loyer : {nom_s} est assujettie à la TVA. Exonéré, franchise en base ou taxable : le logiciel ne devine pas.")
    if regime not in REGIMES:
        raise TVARegimeIllisible(
            f"Le régime de TVA du contrat de {nom_c} ({regime!r}) n'est pas reconnu : choisissez exonéré, franchise "
            "en base, taxable de plein droit ou taxable sur option dans la fiche du locataire.")

    if regime == 'exonere':
        return DecisionTVA(regime, 0, mention_pour(regime), f"Contrat de {nom_c} exonéré de TVA.")
    if regime == 'franchise':
        if assujettie:
            raise TVAFranchiseSocieteAssujettie(
                f"Le contrat de {nom_c} est en franchise en base, mais {nom_s} est déclarée assujettie (redevable) à la TVA : "
                "la franchise en base couvre toute la société. Décochez « assujettie » dans la fiche de la société, ou "
                "choisissez un régime taxable (ou exonéré) pour ce contrat.")
        return DecisionTVA(regime, 0, mention_pour(regime), f"Contrat de {nom_c} en franchise en base de TVA (art. 293 B).")

    if not assujettie:
        raise TVASocieteNonAssujettie(
            f"Le contrat de {nom_c} est taxable, mais {nom_s} n'est pas déclarée assujettie à la TVA : cochez "
            "« assujettie à la TVA » dans la fiche de la société et renseignez son numéro de TVA, ou passez le contrat en exonéré.")
    if not _numero_renseigne(societe):
        raise TVANumeroManquant(
            f"Le contrat de {nom_c} est taxable, mais {nom_s} n'a pas de numéro de TVA : renseignez-le dans la "
            "fiche de la société (il figure sur chaque facture).")
    taux = _champ(contrat, 'taux_tva_pdm')
    if taux is None:
        raise TVANonDecidee(
            f"Renseignez le taux de TVA du contrat de {nom_c} (fiche du locataire) : le régime est taxable mais le taux est vide.")
    if isinstance(taux, bool) or not isinstance(taux, int) or not 0 <= taux <= TAUX_MAX_PDM:
        raise TVANonDecidee(
            f"Le taux de TVA du contrat de {nom_c} ({taux!r}) est illisible : saisissez un taux entre 0 et 100 % dans la fiche du locataire.")
    if taux == 0:
        raise TVATauxNul(
            f"Le contrat de {nom_c} est taxable avec un taux de 0 % : saisissez le taux (par exemple 10 %) ou passez le "
            "contrat en exonéré dans la fiche du locataire.")
    return DecisionTVA(regime, taux, mention_pour(regime),
                       f"Contrat de {nom_c} taxable à {libelle_taux(taux)} ({regime}).")

def tva_appelee_flux(loyer_ht, charges_ht, taux_pdm) -> int:
    """Documentation retirée de la version publique."""
    base = _entier(loyer_ht, 'loyer_ht') + _entier(charges_ht, 'charges_ht')
    return _demi_haut_signe(base * _taux(taux_pdm), TAUX_MAX_PDM)

def tva_loyer_imprimee(loyer_ht, taux_pourcent) -> int:
    """Documentation retirée de la version publique."""
    pdm = pdm_depuis_pourcentage(taux_pourcent)
    if pdm is None:
        raise ValueError(f"taux de TVA du bien illisible : {taux_pourcent!r} (attendu : de 0 à 100 %, au plus deux décimales)")
    return tva_appelee_flux(int(loyer_ht or 0), 0, pdm)

def taux_tva_bien_valide(taux_pourcent) -> bool:
    """Documentation retirée de la version publique."""
    return pdm_depuis_pourcentage(taux_pourcent) is not None

from db.quittances_presentation import MESSAGE_DOCUMENT_TAUX_INVALIDE, MESSAGE_TAUX_SAISI_INVALIDE  # noqa: E402,F401

def taux_tva_saisi(brut):
    """Documentation retirée de la version publique."""
    if brut is None or (isinstance(brut, str) and not brut.strip()):
        return 0.0
    if pdm_depuis_pourcentage(brut) is None:
        return None
    return float(str(brut).strip().replace(',', '.'))

def ventiler_tva(decision, lignes_ht) -> MontantsTVA:
    """Documentation retirée de la version publique."""
    taux = _taux(decision.taux_pdm)
    imposable = taux > 0 and decision.regime in REGIMES_TAXABLES
    lignes, base, nb_taxables = [], 0, 0
    for code, libelle, ht, taxable in lignes_ht:
        _entier(ht, 'ht')
        if taxable and imposable:
            base += ht
            nb_taxables += 1
            lignes.append(LigneTVA(code, libelle, ht, True, taux))
        else:
            lignes.append(LigneTVA(code, libelle, ht, False, None))
    tva = tva_appelee_flux(base, 0, taux) if nb_taxables else 0
    ht_par_taux = {taux: base} if nb_taxables else {}
    tva_par_taux = {taux: tva} if nb_taxables else {}
    total_ht = sum(ligne.ht for ligne in lignes)
    return MontantsTVA(tuple(lignes), ht_par_taux, tva_par_taux, base, total_ht, tva, total_ht + tva, decision.mention)

def tva_collectee_cumul(cumul_encaisse, tva_appelee, ttc_appele) -> int:
    """Documentation retirée de la version publique."""
    _entier(cumul_encaisse, 'cumul_encaisse')
    _entier(tva_appelee, 'tva_appelee')
    _entier(ttc_appele, 'ttc_appele')
    if ttc_appele == 0:
        if tva_appelee != 0:
            raise ValueError("TTC appelé nul avec une TVA appelée non nulle : flux incohérent")
        return 0
    return _demi_haut_signe(cumul_encaisse * tva_appelee, ttc_appele)

def prorata_mois(loyer, charges, taux_pdm, jours, jours_du_mois):
    """Documentation retirée de la version publique."""
    _entier(loyer, 'loyer')
    _entier(charges, 'charges')
    _entier(jours, 'jours')
    _entier(jours_du_mois, 'jours_du_mois')
    if jours_du_mois < 1 or not 0 <= jours <= jours_du_mois:
        raise ValueError(f"prorata impossible : {jours} jour(s) sur {jours_du_mois}")
    loyer_p = _demi_haut_signe(loyer * jours, jours_du_mois)
    charges_p = _demi_haut_signe(charges * jours, jours_du_mois)
    return loyer_p, charges_p, tva_appelee_flux(loyer_p, charges_p, taux_pdm)

def abandon_ttc(montant, taux_pdm):
    """Documentation retirée de la version publique."""
    _entier(montant, 'montant')
    t = _taux(taux_pdm)
    if montant < 0:
        raise ValueError("un abandon est un montant positif")
    part_ht = _demi_haut_signe(montant * TAUX_MAX_PDM, TAUX_MAX_PDM + t)
    return part_ht, montant - part_ht

def ht_depuis_ttc(ttc, taux_pdm):
    """Documentation retirée de la version publique."""
    _entier(ttc, 'ttc')
    t = _taux(taux_pdm)
    ht = _demi_haut_signe(ttc * TAUX_MAX_PDM, TAUX_MAX_PDM + t)
    tva = ttc - ht
    ecart = ht + tva_appelee_flux(ht, 0, t) - ttc
    return ht, tva, ecart
