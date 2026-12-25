"""Documentation retirée de la version publique."""
import sqlite3
from typing import NamedTuple, Optional

from db.tva_exigibilite import societe_concernee_tva
from db.tva_nature_loyer import NATURE_HT, NATURE_TTC
from .tva_etat_bien import ETAT_A_RENSEIGNER, ETAT_HORS_CHAMP, ETAT_TAXE, MOTIF_NATURE, etats_tva_biens, taux_lisible
from .tva_lmnp import regime_carte_tva, tva_du_loyer

SANS_CARTE, NON_TAXE, A_RENSEIGNER, TAXE = 'sans_carte', 'non_taxe', 'a_renseigner', 'taxe'

NON_CALCULEE = 'non_calculee'

BLOQUE_FORFAIT_TTC = 'bloque_forfait_ttc'

NATURE_INDETERMINEE = 'indeterminee'

A_RENSEIGNER_BAIL = 'a_renseigner_bail'
IMPOTS_INCOHERENTS = 'impots_incoherents'
BLOQUE_TTC_CHARGES = 'bloque_ttc_charges'
MOTIF_BAIL_REGULARISATION = 'regularisation'
MOTIF_BAIL_IMPOTS = 'impots'
STATUTS_BAIL = (A_RENSEIGNER_BAIL, IMPOTS_INCOHERENTS, BLOQUE_TTC_CHARGES)

DOCUMENTS = ('avis', 'quittance', 'recu', 'relance', 'solde', 'ecran')

class ContexteTVA(NamedTuple):
    """Documentation retirée de la version publique."""
    etat: str
    motif: Optional[str]
    nature: Optional[str]
    taux_pdm: int
    carte: Optional[str]
    statut: str
    adresse: str = ''

    societe_assujettie: bool = False

    taux_illisible: bool = False

class EcheanceTVA(NamedTuple):
    """Documentation retirée de la version publique."""
    statut: str
    motif: Optional[str]
    nature: Optional[str]
    taux_pdm: Optional[int]
    base_ht: Optional[int]
    tva: Optional[int]
    loyer_ttc: Optional[int]
    charges_dans_base: int
    charges_hors_base: int
    remise: int
    tva_en_sus: int
    total: int

class TvaIllisible(Exception):
    """Documentation retirée de la version publique."""

class Confrontation(NamedTuple):
    """Documentation retirée de la version publique."""
    cas: str
    bloquant: bool
    corps_rendu: bool
    message: Optional[str]
    phrase: Optional[str] = None
    ligne_retiree: Optional[str] = None

MOTIFS_A_RENSEIGNER = {
    'taux': "le taux de TVA manque",
    'nature': "il manque la nature du loyer saisi : hors taxe ou TVA comprise",
    'contradiction': "un taux de TVA est saisi alors que le loyer est déclaré non soumis",
    'taux_illisible': "le taux de TVA de ce bien est illisible",
}

TEXTE_A_RENSEIGNER = ("TVA à renseigner : la fiche du bien {adresse} ne permet pas de calculer la TVA de ce loyer ({motif}). "
                      "Ce document ne peut être ni imprimé ni envoyé. Complétez la fiche du bien, puis utilisez "
                      "« Calculer la TVA de cette échéance », sur l'avis du mois.")

TEXTE_A_RENSEIGNER_FIGEE = " Cette échéance porte une TVA figée."
LIGNE_RETIREE_A_RENSEIGNER = "{identite} : non envoyé, TVA à renseigner sur la fiche du bien."

TEXTE_M_NS = ("Document bloqué : cette échéance a été créée avec de la TVA, mais {cause}. Aucun document ne peut montrer "
              "cette TVA. Montant appelé aujourd'hui : {appele}. Si la TVA n'était pas due : « Recalculer la TVA de cette "
              "échéance », sur l'avis du mois, la retire. Si elle était due : corrigez la fiche.")
CAUSE_M_NS_BIEN = "le bien {adresse} n'est plus soumis à la TVA"
CAUSE_M_NS_SOCIETE = "la société n'a plus de carte de TVA"
LIGNE_RETIREE_FIGEE = "{identite} : non envoyé, TVA figée sur un bien qui n'est plus soumis."

TEXTE_M_DIFF = ("TVA figée à la création de l'échéance : {taux_fige}, {tva_figee}. Avec la fiche du bien d'aujourd'hui, elle "
                "serait de {tva_jour} au taux de {taux_jour}. Le document suit la valeur figée. Pour suivre la fiche : "
                "« Recalculer la TVA de cette échéance », sur l'avis du mois.")

TEXTE_NON_CALCULEE_ECRAN = ("TVA non calculée sur cette échéance : elle a été créée sans calcul de TVA. Montant appelé : "
                            "{appele}, sans TVA. Pour l'ajouter : « Calculer la TVA de cette échéance », sur l'avis du mois.")
TEXTE_AVIS_BLOQUE = ("Avis bloqué : cette échéance a été créée sans calcul de TVA, alors que le bien {adresse} est soumis à "
                     "la TVA. Cet avis réclamerait {appele}, sans la TVA. Utilisez « Calculer la TVA de cette échéance », "
                     "puis imprimez ou envoyez l'avis.")
LIGNE_RETIREE_NON_CALCULEE = "{identite} : non envoyé, TVA non calculée sur cette échéance."
PHRASE_QUITTANCE_NON_CALCULEE = "TVA non calculée sur ce document : les sommes ci-dessus ne comprennent pas la TVA de ce loyer."

PHRASE_AVIS_NON_CALCULEE = "TVA non calculée sur cet avis : le montant demandé ne comprend pas la TVA de ce loyer."

TEXTE_TVA_ILLISIBLE = ("TVA illisible sur l'échéance de {mois} de {identite} : les montants de TVA enregistrés sur cette "
                       "échéance sont incohérents. Aucun document ne peut être produit pour ce mois. Corrigez l'échéance "
                       "depuis sa fiche, puis rééditez le document.")
LIGNE_RETIREE_ILLISIBLE = "{identite} : non envoyé, TVA illisible sur l'échéance de {mois}."

SIGNAL_FORFAIT = "Charges au forfait sur un bien soumis à la TVA : le forfait entre dans la base de la TVA."

TEXTE_BLOQUE_FORFAIT_TTC = ("TVA non calculée : loyer saisi TVA comprise avec des charges au forfait, cas non pris en charge. "
                            "Sur la fiche du bien, choisissez « hors taxe » et saisissez le loyer sans la TVA.")

TEXTE_BAIL_A_RENSEIGNER_REGULARISATION = (
    "Document non établi : le bail est soumis à la TVA, mais il ne dit pas si les provisions pour charges sont régularisées "
    "chaque année. Renseignez ce réglage dans le bail.")
TEXTE_BAIL_A_RENSEIGNER_IMPOTS = (
    "Document non établi : le bail est soumis à la TVA, mais la part d'impôts refacturés (taxe foncière, TEOM) n'est pas "
    "renseignée. Indiquez-la dans le bail, même si elle vaut 0.")
TEXTE_IMPOTS_INCOHERENTS = (
    "Document non établi : la part d'impôts refacturés saisie dans le bail dépasse les provisions pour charges, ou elle est "
    "négative. Corrigez-la dans le bail.")
TEXTE_BLOQUE_TTC_CHARGES = (
    "Document non établi : un loyer saisi TVA comprise ne permet pas de calculer la TVA des impôts ou des charges. "
    "À vérifier avec votre cabinet.")
LIGNE_RETIREE_BAIL = "{identite} : document non établi, bail à renseigner."
SIGNAL_BAIL_FIGE = (
    "Bail à compléter : cette échéance garde la TVA calculée à sa création ; les prochaines échéances ne pourront pas "
    "être établies tant que le bail n'est pas complété.")

SIGNAL_IR_ASSUJETTIE = ("Ce bien porte un taux de TVA, mais la société n'a pas de carte de TVA : aucune TVA n'est montrée.")

FONDEMENT_PIED_TVA = ("Fondement : renvoi R-TVALOY-FONDEMENT-PIED. L'effet en droit de la formule « Ce document ne vaut pas "
                      "facture » est NON TROUVÉ. Le seul texte LU sur la qualification donnée par les parties dit qu'elle ne "
                      "compte pas (BOI-TVA-DECLA-30-20-10, introduction).")

PIED_TVA_PAS_FACTURE = "Ce document ne vaut pas facture."
"""Ligne 1 du pied, toujours (variantes `ligne_1` et `lignes_1_et_2`). Pied unique (TVA-LOY § 3.3). Fondement : voir `FONDEMENT_PIED_TVA` (renvoi R-TVALOY-FONDEMENT-PIED)."""

PIED_TVA_A_EMETTRE = "Facture : à émettre par {nom_societe}."
"""Ligne 2 du pied (variante `lignes_1_et_2` seulement, JAMAIS le défaut ; choix du bailleur, B4), tant qu'aucun numéro n'est saisi. Fondement : voir `FONDEMENT_PIED_TVA` (renvoi R-TVALOY-FONDEMENT-PIED)."""

PIED_TVA_REFERENCE = "Facture n° {numero} du {date}, émise par {nom_societe}."
"""Ligne 2 du pied quand un numéro est saisi (S2, pas dans S1). Fondement : voir `FONDEMENT_PIED_TVA` (renvoi R-TVALOY-FONDEMENT-PIED)."""

PIED_TVA_VARIANTE = 'ligne_1'
VARIANTES_PIED_TVA = ('ligne_1', 'lignes_1_et_2', 'aucune')

def lignes_pied_tva(variante=None, nom_societe=''):
    """Documentation retirée de la version publique."""
    variante = PIED_TVA_VARIANTE if variante is None else variante
    if variante == 'ligne_1':
        return [PIED_TVA_PAS_FACTURE]
    if variante == 'lignes_1_et_2':
        return [PIED_TVA_PAS_FACTURE, PIED_TVA_A_EMETTRE.format(nom_societe=nom_societe)]
    if variante == 'aucune':
        return []
    raise ValueError(f"Variante de pied de TVA inconnue : {variante!r}")

def format_euros(centimes):
    """Documentation retirée de la version publique."""
    centimes = int(centimes)
    signe = '-' if centimes < 0 else ''
    entier, reste = divmod(abs(centimes), 100)
    return f"{signe}{entier:,}".replace(',', ' ') + f",{reste:02d} €"

def libelle_taux(taux_pdm):
    """Documentation retirée de la version publique."""
    entier, reste = divmod(int(taux_pdm), 100)
    if reste == 0:
        return f"{entier} %"
    if reste % 10 == 0:
        return f"{entier},{reste // 10} %"
    return f"{entier},{reste:02d} %"

def _entier(valeur):
    """Documentation retirée de la version publique."""
    return int(valeur or 0)

def _impots_du_bail(valeur):
    """Documentation retirée de la version publique."""
    if valeur is None or isinstance(valeur, bool):
        return None
    if isinstance(valeur, int):
        return valeur
    if isinstance(valeur, float):
        return int(valeur) if valeur.is_integer() else None
    if isinstance(valeur, str):
        try:
            return int(valeur.strip())
        except ValueError:
            return None
    return None

def sql_terme_tva_en_sus(alias='f'):
    """Documentation retirée de la version publique."""
    prefixe = f"{alias}." if alias else ''
    return f"COALESCE({prefixe}tva_appelee, 0)"

def sql_tva_en_sus(alias='f'):
    """Documentation retirée de la version publique."""
    return f"{sql_terme_tva_en_sus(alias)} AS tva_appelee"

def sql_tva_figee(alias='f'):
    """Documentation retirée de la version publique."""
    prefixe = f"{alias}." if alias else ''
    return f"{prefixe}taux_tva_pdm AS taux_tva_pdm, {sql_tva_en_sus(alias)}, {prefixe}tva_base_ht AS tva_base_ht"

def tva_en_sus_stricte(flux) -> int:
    """Documentation retirée de la version publique."""
    if isinstance(flux, sqlite3.Row):
        return _entier(flux['tva_appelee'])
    if 'loyer_hc_appele' not in flux:
        return 0
    return _entier(flux['tva_appelee'])

def avec_tva_en_sus(ligne, tva) -> dict:
    """Documentation retirée de la version publique."""
    return {**dict(ligne), 'tva_appelee': int(tva)}

def taux_fige_positif(flux) -> bool:
    """Documentation retirée de la version publique."""
    if not flux:
        return False
    try:
        return int(flux['taux_tva_pdm'] or 0) > 0
    except (KeyError, IndexError, TypeError, ValueError):
        return False

def parametres_bail_tva(conn, id_locataire, charges):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT type_charges, mode_charges_commercial, provisions_regularisees, impots_refactures "
                         "FROM locataires WHERE id_locataire = ?", (id_locataire,)).fetchone()
    if ligne is None:
        return {'forfait': 0, 'regularisees': None, 'impots': None}
    if ligne[0] == 'Forfait' or ligne[1] == 'forfait_contractuel':
        return {'forfait': max(0, _entier(charges)), 'regularisees': None, 'impots': None}
    regularisees = None if ligne[2] is None else str(ligne[2]).strip().lower()
    return {'forfait': 0, 'regularisees': regularisees if regularisees in ('oui', 'non') else None,
            'impots': _impots_du_bail(ligne[3])}

class _TousLesBiens:
    """Documentation retirée de la version publique."""

    def __contains__(self, _id_bien):
        return True

def _statut_et_motif(carte, etat, motif, nature):
    if carte is None:
        return SANS_CARTE, None
    if etat == ETAT_HORS_CHAMP:
        return NON_TAXE, None
    if etat == ETAT_A_RENSEIGNER:
        return A_RENSEIGNER, motif
    if etat == ETAT_TAXE and nature in (NATURE_HT, NATURE_TTC):
        return TAXE, None
    return A_RENSEIGNER, MOTIF_NATURE

def _contexte_depuis_etat(carte, e):
    statut, motif = _statut_et_motif(carte, e['etat'], e['motif'], e['nature'])
    return ContexteTVA(etat=e['etat'], motif=motif, nature=e['nature'], taux_pdm=int(round(e['taux_tva'] * 100)),
                       carte=carte, statut=statut, adresse=e['adresse'])

def _contexte_sans_carte(adresse, taux_tva, societe=None):
    """Documentation retirée de la version publique."""
    assujettie = bool(societe) and societe_concernee_tva({'id_societe': dict(societe).get('id_societe'),
                                                          'assujetti_tva': dict(societe).get('assujetti_tva')})
    lu = taux_lisible(taux_tva)
    return ContexteTVA(etat=ETAT_HORS_CHAMP, motif=None, nature=None, taux_pdm=0 if lu is None else int(round(lu * 100)),
                       carte=None, statut=SANS_CARTE, adresse=adresse or '', societe_assujettie=assujettie,
                       taux_illisible=lu is None)

CONTEXTE_SANS_BIEN = ContexteTVA(etat=ETAT_HORS_CHAMP, motif=None, nature=None, taux_pdm=0, carte=None, statut=SANS_CARTE)

def contexte_tva_du_bien(conn, id_bien):
    """Documentation retirée de la version publique."""
    b = conn.execute("SELECT id_bien, id_societe, adresse_complete, taux_tva FROM biens WHERE id_bien = ?",
                     (id_bien,)).fetchone()
    if b is None:
        return CONTEXTE_SANS_BIEN
    societe = conn.execute("SELECT * FROM societes WHERE id_societe = ?", (b['id_societe'],)).fetchone()
    carte = regime_carte_tva(societe)
    if carte is None:
        return _contexte_sans_carte(b['adresse_complete'] or b['id_bien'], b['taux_tva'], societe)
    etat = next((e for e in etats_tva_biens(conn, b['id_societe'], frozenset({id_bien})) if e['id_bien'] == id_bien), None)
    if etat is None:
        return CONTEXTE_SANS_BIEN
    return _contexte_depuis_etat(carte, etat)

def contextes_tva_societe(conn, id_societe):
    """Documentation retirée de la version publique."""
    societe = conn.execute("SELECT * FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
    carte = regime_carte_tva(societe)
    if carte is None:
        return {b['id_bien']: _contexte_sans_carte(b['adresse_complete'] or b['id_bien'], b['taux_tva'], societe)
                for b in conn.execute("SELECT id_bien, adresse_complete, taux_tva FROM biens WHERE id_societe = ? "
                                      "ORDER BY id_bien", (id_societe,)).fetchall()}
    return {e['id_bien']: _contexte_depuis_etat(carte, e) for e in etats_tva_biens(conn, id_societe, _TousLesBiens())}

def _echeance_sans_tva(statut, motif, loyer, charges, remise):
    return EcheanceTVA(statut=statut, motif=motif, nature=None, taux_pdm=None, base_ht=None, tva=None, loyer_ttc=None,
                       charges_dans_base=0, charges_hors_base=charges, remise=remise, tva_en_sus=0,
                       total=loyer + charges - remise)

def _echeance_taxee(nature, taux_pdm, tva, loyer, charges, remise, statut=TAXE, dans_base=0):
    """Documentation retirée de la version publique."""
    if nature == NATURE_HT:
        base_ht = loyer + dans_base
        loyer_ttc, tva_en_sus = base_ht + tva, tva
    elif nature == NATURE_TTC:
        base_ht, loyer_ttc, tva_en_sus = loyer - tva, loyer, 0
    else:
        base_ht, loyer_ttc, tva_en_sus = loyer, loyer, 0
    dans_base = dans_base if nature == NATURE_HT else 0
    return EcheanceTVA(statut=statut, motif=None, nature=nature, taux_pdm=taux_pdm, base_ht=base_ht, tva=tva,
                       loyer_ttc=loyer_ttc, charges_dans_base=dans_base, charges_hors_base=charges - dans_base,
                       remise=remise, tva_en_sus=tva_en_sus, total=loyer + tva_en_sus + charges - remise)

def tva_echeance(loyer, charges, remise, contexte, forfait=0, *, regularisees=None, impots=None):
    """Documentation retirée de la version publique."""
    loyer, charges, remise, forfait = _entier(loyer), _entier(charges), _entier(remise), _entier(forfait)
    if forfait and not 0 <= forfait <= charges:
        raise ValueError(f"Forfait hors de 0..charges : {forfait} pour {charges} centimes de charges")
    if regularisees in (None, ''):
        regularisees = None
    elif regularisees not in ('oui', 'non'):
        raise ValueError(f"Réglage de régularisation des provisions inconnu : {regularisees!r}")
    impots = None if impots is None or impots == '' else int(impots)
    provisions = charges - forfait
    if contexte.statut != TAXE:
        return _echeance_sans_tva(contexte.statut, contexte.motif, loyer, charges, remise)
    if provisions <= 0:
        regularisees, impots = 'oui', 0
    if provisions > 0 and regularisees is None:
        return _echeance_sans_tva(A_RENSEIGNER_BAIL, MOTIF_BAIL_REGULARISATION, loyer, charges, remise)
    if impots is None:
        if regularisees != 'non':
            return _echeance_sans_tva(A_RENSEIGNER_BAIL, MOTIF_BAIL_IMPOTS, loyer, charges, remise)
        impots = 0
    if impots < 0 or impots > max(0, provisions):
        return _echeance_sans_tva(IMPOTS_INCOHERENTS, None, loyer, charges, remise)
    if contexte.nature == NATURE_TTC:
        if forfait:
            return _echeance_sans_tva(BLOQUE_FORFAIT_TTC, None, loyer, charges, remise)
        if impots > 0 or (regularisees == 'non' and provisions > 0):
            return _echeance_sans_tva(BLOQUE_TTC_CHARGES, None, loyer, charges, remise)
    dans_base = 0
    if contexte.nature == NATURE_HT:
        dans_base = forfait + impots if regularisees == 'oui' else charges
    tva = tva_du_loyer(loyer + dans_base, contexte.taux_pdm, contexte.nature) if contexte.nature == NATURE_HT else \
        tva_du_loyer(loyer, contexte.taux_pdm, contexte.nature)
    return _echeance_taxee(contexte.nature, contexte.taux_pdm, tva, loyer, charges, remise, dans_base=dans_base)

def figement_tva(loyer, charges, contexte, *, forfait=0, regularisees=None, impots=None):
    """Documentation retirée de la version publique."""
    e = tva_echeance(loyer, charges, 0, contexte, forfait, regularisees=regularisees, impots=impots)
    if e.statut == TAXE:
        if e.nature == NATURE_HT:
            return (e.taux_pdm, e.tva_en_sus, e.base_ht if e.tva_en_sus else None)
        return (e.taux_pdm, 0, None)
    if e.statut == NON_TAXE:
        return (0, 0, None)
    return (None, 0, None)

def tva_du_dernier_mois(autres, base, taux):
    """Documentation retirée de la version publique."""
    if not autres:
        return None
    reste = tva_du_loyer(sum(b for b, _ in autres) + base, taux, NATURE_HT) - sum(t for _, t in autres)
    return reste if reste > 0 else None

def tva_du_trimestre_juste(somme_bases, somme_tva, taux, natures):
    """Documentation retirée de la version publique."""
    natures = set(natures)
    if len(natures) != 1 or taux is None:
        return False
    nature = natures.pop()
    if nature not in (NATURE_HT, NATURE_TTC):
        return False
    return tva_du_loyer(somme_bases, taux, nature) == somme_tva

def tva_du_flux(flux):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import remise_flux
    base = _base_figee(flux)
    loyer_brut, charges_brut = flux['loyer_hc_appele'], flux['charges_appelees']
    taux, tva_en_sus = flux['taux_tva_pdm'], flux['tva_appelee']
    remise = remise_flux(flux)
    loyer, charges = _entier(loyer_brut), _entier(charges_brut)
    if not taux and _entier(tva_en_sus) != 0:
        raise TvaIllisible("TVA en sus sans taux figé")
    if taux is not None and int(taux) < 0:
        raise TvaIllisible("Taux de TVA figé négatif")
    if taux and tva_en_sus is None:
        raise TvaIllisible("Taux de TVA figé sans TVA en sus figée (NULL)")
    sans_composantes = loyer_brut is None and charges_brut is None
    if sans_composantes and _entier(tva_en_sus) != 0:

        raise TvaIllisible("TVA figée sur un flux sans composantes (loyer et charges NULL) : aucune base pour la montrer")
    if taux is None or sans_composantes:
        return _sans_base_figee(base, _echeance_sans_tva(NON_CALCULEE, None, loyer, charges, remise))
    taux = int(taux)
    if taux == 0:
        return _sans_base_figee(base, _echeance_sans_tva(NON_TAXE, None, loyer, charges, remise))
    tva_en_sus = _entier(tva_en_sus)
    franchise_avec_forfait = loyer_brut is not None and loyer == 0 and base is not None and base > 0
    if tva_en_sus and not loyer and not franchise_avec_forfait:
        raise TvaIllisible("TVA en sus figée non nulle sur un loyer à 0 ou NULL : aucune base pour la montrer (couple figé incohérent)")
    if tva_en_sus and (tva_en_sus < 0) != (loyer < 0):
        raise TvaIllisible("TVA figée et loyer de signes opposés (couple figé incohérent)")
    if tva_en_sus != 0:
        if base is None:
            return _echeance_taxee(NATURE_HT, taux, tva_en_sus, loyer, charges, remise)
        if base < loyer or base > loyer + charges:
            raise TvaIllisible("Base de TVA figée hors des bornes du loyer et des charges")
        return _echeance_taxee(NATURE_HT, taux, tva_en_sus, loyer, charges, remise, dans_base=base - loyer)
    if tva_du_loyer(loyer, taux, NATURE_HT) != 0:
        return _sans_base_figee(base, _echeance_taxee(NATURE_TTC, taux, tva_du_loyer(loyer, taux, NATURE_TTC), loyer, charges,
                                                      remise))
    return _sans_base_figee(base, _echeance_taxee(NATURE_INDETERMINEE, taux, 0, loyer, charges, remise))

def _base_figee(flux):
    """Documentation retirée de la version publique."""
    if isinstance(flux, sqlite3.Row):
        valeur = flux['tva_base_ht']
    else:
        try:
            valeur = flux['tva_base_ht']
        except KeyError:
            return None
    return None if valeur is None else int(valeur)

def _sans_base_figee(base, echeance):
    """Documentation retirée de la version publique."""
    if base is not None:
        raise TvaIllisible("Base de TVA figée sur un flux qui n'est pas « hors taxe »")
    return echeance

def _part_charges_figee(flux):
    """Documentation retirée de la version publique."""
    base = _base_figee(flux)
    return 0 if base is None else base - _entier(flux['loyer_hc_appele'])

class RefusPartCharges(Exception):
    """Documentation retirée de la version publique."""

def _part_charges_au_bail(loyer, charges, taux, bail):
    """Documentation retirée de la version publique."""
    contexte = ContexteTVA(etat=ETAT_TAXE, motif=None, nature=NATURE_HT, taux_pdm=taux, carte=None, statut=TAXE)
    try:
        calcul = tva_echeance(loyer, charges, 0, contexte, **bail)
    except ValueError:
        return None
    return calcul.charges_dans_base if calcul.statut == TAXE else None

def _part_apres_charges_modifiees(ligne_avant, taux, charges, bail, bail_avant):
    """Documentation retirée de la version publique."""
    ancien_loyer = ligne_avant['loyer_hc_appele']
    jadis = _part_charges_au_bail(ancien_loyer, ligne_avant['charges_appelees'], taux, bail_avant)
    if jadis is None or jadis != _part_charges_figee(ligne_avant):
        raise RefusPartCharges("Le réglage du bail sur la TVA des charges a changé depuis la création de l'échéance")
    nouvelle = _part_charges_au_bail(ancien_loyer, charges, taux, bail)
    if nouvelle is None:
        raise RefusPartCharges("Le bail du jour ne permet pas de calculer la part des charges dans la base")
    return nouvelle

def tva_a_figer(ligne_avant, loyer_nouveau, contexte, forcer=False, *, charges=None, bail=None, bail_avant=None):
    """Documentation retirée de la version publique."""
    if forcer:
        return figement_tva(loyer_nouveau, charges, contexte, **(bail or {}))
    taux = ligne_avant['taux_tva_pdm']
    if not taux:
        return (taux, _entier(ligne_avant['tva_appelee']), _base_figee(ligne_avant))
    taux = int(taux)
    nature = tva_du_flux(ligne_avant).nature
    if nature == NATURE_INDETERMINEE or nature is None:
        nature = contexte.nature if contexte.statut == TAXE else None
    if nature == NATURE_HT:
        part = _part_charges_figee(ligne_avant)
        if bail_avant is not None and charges is not None and _entier(charges) != _entier(ligne_avant['charges_appelees']):
            part = _part_apres_charges_modifiees(ligne_avant, taux, charges, bail, bail_avant)
        base = _entier(loyer_nouveau) + part
        tva = tva_du_loyer(base, taux, NATURE_HT)
        return (taux, tva, base if tva else None)
    return (taux, 0, None)

def part_charges_figee_au_prorata(flux, jours, jours_du_mois):
    """Documentation retirée de la version publique."""
    return int(round(_part_charges_figee(flux) * jours / jours_du_mois))

def tva_figee_pour_loyer(flux, loyer, part=None):
    """Documentation retirée de la version publique."""
    taux = flux['taux_tva_pdm']
    if not taux:
        return 0
    if tva_du_flux(flux).nature != NATURE_HT:
        return 0
    part_retenue = _part_charges_figee(flux) if part is None else _entier(part)
    return tva_du_loyer(_entier(loyer) + part_retenue, int(taux), NATURE_HT)

def _montants_differents(figee, vivante):
    """Documentation retirée de la version publique."""
    return (figee.tva_en_sus, figee.tva, figee.base_ht) != (vivante.tva_en_sus, vivante.tva, vivante.base_ht)

def _texte_bail(vivante):
    """Documentation retirée de la version publique."""
    if vivante.statut == A_RENSEIGNER_BAIL and vivante.motif == MOTIF_BAIL_REGULARISATION:
        return TEXTE_BAIL_A_RENSEIGNER_REGULARISATION
    if vivante.statut == A_RENSEIGNER_BAIL and vivante.motif == MOTIF_BAIL_IMPOTS:
        return TEXTE_BAIL_A_RENSEIGNER_IMPOTS
    if vivante.statut == IMPOTS_INCOHERENTS:
        return TEXTE_IMPOTS_INCOHERENTS
    if vivante.statut == BLOQUE_TTC_CHARGES:
        return TEXTE_BLOQUE_TTC_CHARGES
    raise ValueError(f"Aucun texte de bail pour le statut {vivante.statut!r} (motif {vivante.motif!r})")

def confrontation_tva(figee, contexte, loyer, charges, remise, document, *, forfait=0, regularisees=None, impots=None, tva_reste=None):
    """Documentation retirée de la version publique."""
    if document not in DOCUMENTS:
        raise ValueError(f"Document inconnu pour la confrontation de TVA : {document!r}")
    f = {NON_CALCULEE: 'F1', NON_TAXE: 'F2', TAXE: 'F3'}[figee.statut]
    v = contexte.statut
    appele = format_euros(figee.total)

    if f != 'F3':
        if v in (SANS_CARTE, NON_TAXE):
            return Confrontation(f"{f}x{'V1' if v == SANS_CARTE else 'V2'}", False, True, None)
        if v == A_RENSEIGNER:
            texte = TEXTE_A_RENSEIGNER.format(adresse=contexte.adresse, motif=MOTIFS_A_RENSEIGNER.get(contexte.motif, ''))
            return Confrontation(f"{f}xV3", True, True, texte, None, LIGNE_RETIREE_A_RENSEIGNER)

        vivante = tva_echeance(loyer, charges, remise, contexte, forfait, regularisees=regularisees, impots=impots)
        if vivante.statut in STATUTS_BAIL:
            texte = _texte_bail(vivante)
            if document == 'ecran':
                return Confrontation(f"{f}xV4_bail", False, True, texte, None, None)
            return Confrontation(f"{f}xV4_bail", True, False, texte, None, LIGNE_RETIREE_BAIL)
        cas = f"{f}xV4"
        if document == 'avis':
            return Confrontation(cas, True, True, TEXTE_AVIS_BLOQUE.format(adresse=contexte.adresse, appele=appele),
                                 None, LIGNE_RETIREE_NON_CALCULEE)
        signal = TEXTE_NON_CALCULEE_ECRAN.format(appele=appele)
        return Confrontation(cas, False, True, signal, None if document == 'ecran' else PHRASE_QUITTANCE_NON_CALCULEE)

    if v in (SANS_CARTE, NON_TAXE):
        cause = CAUSE_M_NS_BIEN.format(adresse=contexte.adresse) if v == NON_TAXE else CAUSE_M_NS_SOCIETE
        return Confrontation(f"F3x{'V1' if v == SANS_CARTE else 'V2'}", True, False,
                             TEXTE_M_NS.format(cause=cause, appele=appele), None, LIGNE_RETIREE_FIGEE)
    if v == A_RENSEIGNER:
        texte = (TEXTE_A_RENSEIGNER.format(adresse=contexte.adresse, motif=MOTIFS_A_RENSEIGNER.get(contexte.motif, ''))
                 + TEXTE_A_RENSEIGNER_FIGEE)
        return Confrontation('F3xV3', True, False, texte, None, LIGNE_RETIREE_A_RENSEIGNER)
    vivante = tva_echeance(loyer, charges, remise, contexte, forfait, regularisees=regularisees, impots=impots)
    if vivante.statut in STATUTS_BAIL:
        return Confrontation('F3xV4_bail', False, True, SIGNAL_BAIL_FIGE)
    if vivante.statut == BLOQUE_FORFAIT_TTC:
        return Confrontation('F3xV4', False, True, None)
    if tva_reste is not None and (figee.taux_pdm, figee.base_ht) == (vivante.taux_pdm, vivante.base_ht):

        if figee.tva_en_sus == tva_reste:
            return Confrontation('F3xV4', False, True, None)
        texte = TEXTE_M_DIFF.format(taux_fige=libelle_taux(figee.taux_pdm), tva_figee=format_euros(figee.tva),
                                    tva_jour=format_euros(tva_reste), taux_jour=libelle_taux(vivante.taux_pdm))
        return Confrontation('F3xV4_diff', False, True, texte)
    if not _montants_differents(figee, vivante):
        return Confrontation('F3xV4', False, True, None)
    texte = TEXTE_M_DIFF.format(taux_fige=libelle_taux(figee.taux_pdm), tva_figee=format_euros(figee.tva),
                                tva_jour=format_euros(vivante.tva), taux_jour=libelle_taux(vivante.taux_pdm))
    return Confrontation('F3xV4_diff', False, True, texte)

_NOMS_MOIS_TVA = ('Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin', 'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre',
                  'Décembre')

def libelle_mois_tva(mois):
    """Documentation retirée de la version publique."""
    try:
        annee, numero = str(mois).split('-')
        return f"{_NOMS_MOIS_TVA[int(numero) - 1]} {int(annee)}" if 1 <= int(numero) <= 12 else str(mois)
    except (ValueError, IndexError):
        return str(mois)

CAS_ILLISIBLE = 'illisible'

def confrontation_illisible(mois, identite):
    """Documentation retirée de la version publique."""
    libelle = libelle_mois_tva(mois)
    return Confrontation(CAS_ILLISIBLE, True, False, TEXTE_TVA_ILLISIBLE.format(mois=libelle, identite=identite), None,
                         LIGNE_RETIREE_ILLISIBLE.format(mois=libelle, identite=identite))

def ligne_retiree(confrontation, identite):
    """Documentation retirée de la version publique."""
    if not confrontation.bloquant or confrontation.ligne_retiree is None:
        return None
    if confrontation.cas == CAS_ILLISIBLE:
        return confrontation.ligne_retiree
    return confrontation.ligne_retiree.format(identite=identite)

def refus_tva_document(conn, flux, document, contextes=None):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import remise_flux
    ligne = conn.execute("SELECT id_bien_affecte FROM locataires WHERE id_locataire = ?", (flux['id_locataire'],)).fetchone()
    id_bien = ligne[0] if ligne else None
    if id_bien is None:
        contexte = CONTEXTE_SANS_BIEN
    elif contextes is not None and id_bien in contextes:
        contexte = contextes[id_bien]
    else:
        contexte = contexte_tva_du_bien(conn, id_bien)
    from db.tva_saisie import tva_reste_du_flux
    figee = tva_du_flux(flux)
    c = confrontation_tva(figee, contexte, flux['loyer_hc_appele'], flux['charges_appelees'], remise_flux(flux), document,
                          tva_reste=tva_reste_du_flux(conn, flux['id_transaction']),
                          **parametres_bail_tva(conn, flux['id_locataire'], flux['charges_appelees']))
    return c.message if c.bloquant else None

def contexte_document_tva(echeance, confrontation, nom_societe='', num_tva=None, variante=None):
    """Documentation retirée de la version publique."""
    affichee = echeance is not None and echeance.statut == TAXE and confrontation.corps_rendu
    return {
        'affichee': affichee, 'ech': echeance,
        'taux_libelle': libelle_taux(echeance.taux_pdm) if affichee else '',
        'num_tva': (num_tva or '').strip() if affichee else '',
        'pied': lignes_pied_tva(variante, nom_societe) if affichee else [],
        'phrase': confrontation.phrase if confrontation.corps_rendu else None,
        'bloquant': confrontation.bloquant, 'corps_rendu': confrontation.corps_rendu, 'message': confrontation.message,
    }

def lignes_tva_courriel(echeance, nom_societe='', avec_pied=True, variante=None):
    """Documentation retirée de la version publique."""
    if echeance.statut != TAXE:
        return [f"Loyer HC : {format_euros(echeance.total - echeance.charges_hors_base + echeance.remise)}",
                f"Charges : {format_euros(echeance.charges_hors_base)}", f"Total : {format_euros(echeance.total)}"]
    if echeance.taux_pdm is None:
        raise ValueError("somme à plusieurs taux : non prévue pour un courriel")
    lignes = [f"Loyer HT : {format_euros(echeance.base_ht)}",
              f"TVA {libelle_taux(echeance.taux_pdm)} : {format_euros(echeance.tva)}",
              f"Loyer TTC : {format_euros(echeance.loyer_ttc)}",
              f"Provision pour charges : {format_euros(echeance.charges_hors_base)}",
              f"Total TTC : {format_euros(echeance.total)}"]
    return lignes + (lignes_pied_tva(variante, nom_societe) if avec_pied else [])

TEXTE_PERIODE_MOIS_EN_CAUSE = " Mois en cause : {mois}."

TEXTE_PERIODE_MOIS_NON_CALCULES = " Mois concernés : {mois}."

TEXTE_PERIODE_MOIS_NON_CALCULES_ET_LIGNES = (" Mois concernés : {mois} ; leurs montants ne figurent pas dans les lignes de TVA "
                                             "ci-dessus.")
_CAS_NON_CALCULES = ('F1xV4', 'F2xV4')
_CAS_SIGNAL_PERIODE = ('F3xV4_diff', 'F3xV4_bail')

def _sans_doublon(textes):
    vus = []
    for t in textes:
        if t and t not in vus:
            vus.append(t)
    return vus

def _sans_doublon_prefixe(textes):
    """Documentation retirée de la version publique."""
    uniques = _sans_doublon(textes)
    return [t for t in uniques if not any(autre != t and autre.startswith(t) for autre in uniques)]

def _identite_du_locataire(conn, id_locataire):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT identite_complete FROM locataires WHERE id_locataire = ?", (id_locataire,)).fetchone()
    return (ligne[0] if ligne and ligne[0] else None) or str(id_locataire)

def _phrase_non_calculee(mois_non_calcules, avec_lignes):
    """Documentation retirée de la version publique."""
    modele = TEXTE_PERIODE_MOIS_NON_CALCULES_ET_LIGNES if avec_lignes else TEXTE_PERIODE_MOIS_NON_CALCULES
    return PHRASE_QUITTANCE_NON_CALCULEE + modele.format(mois=", ".join(mois_non_calcules))

def signaux_ecran_tva(contexte, type_charges, mode_charges_commercial):
    """Documentation retirée de la version publique."""
    signaux = []
    if contexte.statut == TAXE and (type_charges == 'Forfait' or mode_charges_commercial == 'forfait_contractuel'):
        signaux.append(TEXTE_BLOQUE_FORFAIT_TTC if contexte.nature == NATURE_TTC else SIGNAL_FORFAIT)
    if contexte.statut == SANS_CARTE and ((contexte.taux_pdm or 0) > 0 or contexte.taux_illisible) and contexte.societe_assujettie:
        signaux.append(SIGNAL_IR_ASSUJETTIE)
    return signaux

def lecture_periode(lectures, nom_societe='', num_tva=None, variante=None):
    """Documentation retirée de la version publique."""
    bloquants = [(m, c) for m, _, c in lectures if c.bloquant]
    non_calcules = _sans_doublon(m for m, _, c in lectures if c.cas in _CAS_NON_CALCULES and not c.bloquant)
    mois_bloquants = _sans_doublon(m for m, _ in bloquants)
    calcules = [e for _, e, c in lectures if e is not None and e.statut == TAXE and not c.bloquant]
    somme = None
    taux = []
    if calcules:
        taux = _sans_doublon(libelle_taux(e.taux_pdm) for e in calcules)
        somme = EcheanceTVA(
            statut=TAXE, motif=None, nature=calcules[0].nature if len({e.nature for e in calcules}) == 1 else None,
            taux_pdm=calcules[0].taux_pdm if len({e.taux_pdm for e in calcules}) == 1 else None,
            base_ht=sum(e.base_ht for e in calcules), tva=sum(e.tva for e in calcules),
            loyer_ttc=sum(e.loyer_ttc for e in calcules),
            charges_dans_base=sum(e.charges_dans_base for e in calcules),
            charges_hors_base=sum(e.charges_hors_base for e in calcules),
            remise=sum(e.remise for e in calcules), tva_en_sus=sum(e.tva_en_sus for e in calcules),
            total=sum(e.total for e in calcules))

    par_taux = [(t, libelle_taux(t), sum(e.base_ht for e in calcules if e.taux_pdm == t),
                 sum(e.tva for e in calcules if e.taux_pdm == t)) for t in sorted({e.taux_pdm for e in calcules})]
    bloquant = bool(bloquants)
    corps_rendu = all(c.corps_rendu for _, c in bloquants)
    if bloquant:
        message = " ".join(_sans_doublon_prefixe(c.message for _, c in bloquants)) + \
            TEXTE_PERIODE_MOIS_EN_CAUSE.format(mois=", ".join(mois_bloquants))
        phrase = None
    else:
        mois_diff = _sans_doublon(m for m, _, c in lectures if c.cas in _CAS_SIGNAL_PERIODE)
        message = (" ".join(_sans_doublon(c.message for _, _, c in lectures if c.cas in _CAS_SIGNAL_PERIODE))
                   + TEXTE_PERIODE_MOIS_NON_CALCULES.format(mois=", ".join(mois_diff))) if mois_diff else None
        phrase = _phrase_non_calculee(non_calcules, somme is not None) if non_calcules else None
    affichee = somme is not None and corps_rendu and not bloquant
    return {
        'affichee': affichee, 'ech': somme,
        'taux_libelle': " et ".join(taux) if affichee else '',
        'num_tva': (num_tva or '').strip() if affichee else '',
        'pied': lignes_pied_tva(variante, nom_societe) if affichee else [],
        'phrase': phrase if corps_rendu else None,
        'bloquant': bloquant, 'corps_rendu': corps_rendu, 'message': message,
        'mois_non_calcules': non_calcules, 'mois_bloquants': mois_bloquants,
        'par_taux': par_taux if affichee else [],
    }

def garde_flux_cites(conn, citees_par_locataire, flux_par_id, document, contextes=None):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import remise_flux
    from db.tva_saisie import tva_reste_du_flux
    contextes = dict(contextes or {})
    resultat = {}
    for id_locataire, citees in citees_par_locataire.items():
        lectures = []
        for mois, id_transaction in citees:
            f = flux_par_id[id_transaction]
            if f['id_bien'] is None:
                contexte = CONTEXTE_SANS_BIEN
            else:
                if f['id_societe'] not in contextes:
                    contextes[f['id_societe']] = contextes_tva_societe(conn, f['id_societe'])
                contexte = contextes[f['id_societe']].get(f['id_bien']) or contexte_tva_du_bien(conn, f['id_bien'])
            try:
                figee = tva_du_flux(f)
            except TvaIllisible:
                lectures.append((mois, confrontation_illisible(mois, _identite_du_locataire(conn, id_locataire))))
                continue
            c = confrontation_tva(figee, contexte, f['loyer_hc_appele'], f['charges_appelees'], remise_flux(f), document,
                                  tva_reste=tva_reste_du_flux(conn, id_transaction),
                                  **parametres_bail_tva(conn, id_locataire, f['charges_appelees']))
            lectures.append((mois, c))
        bloquants = [(m, c) for m, c in lectures if c.bloquant]
        non_calcules = _sans_doublon(m for m, c in lectures if c.cas in _CAS_NON_CALCULES and not c.bloquant)
        message = signal = phrase = None
        if bloquants:
            message = " ".join(_sans_doublon_prefixe(c.message for _, c in bloquants)) + \
                TEXTE_PERIODE_MOIS_EN_CAUSE.format(mois=", ".join(_sans_doublon(m for m, _ in bloquants)))
        else:
            signaux = _sans_doublon(c.message for _, c in lectures if c.cas in _CAS_NON_CALCULES + _CAS_SIGNAL_PERIODE)
            if signaux:
                signal = " ".join(signaux) + (TEXTE_PERIODE_MOIS_NON_CALCULES.format(mois=", ".join(non_calcules))
                                              if non_calcules else "")
            if non_calcules:

                phrase = _phrase_non_calculee(non_calcules, False)
        resultat[id_locataire] = {'bloquant': bool(bloquants), 'message': message,
                                  'mois_bloquants': _sans_doublon(m for m, _ in bloquants), 'mois_non_calcules': non_calcules,
                                  'signal': signal, 'phrase': phrase}
    return resultat
