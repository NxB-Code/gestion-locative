"""Documentation retirée de la version publique."""
from dataclasses import dataclass, replace
from types import MappingProxyType

from .liasse_is import (
    COMPTES_DE_GESTION, COMPTES_HORS_PLAN, COMPTES_RESULTAT_AFFECTE, MODE_ARRONDI_BRUT, MODE_ARRONDI_SOMME,
    VARIANTE_ARRONDI_SOMME, CaseLiasse, EntreesLiasseIS, ErreurEntreesLiasse, ErreurEntreesLiasseBailleur, VarianteChiffree,
    SUITE_COMPLEMENT_BLOQUANT, _complements_du_formulaire,
    _controler_tables, _dans_la_ligne, _double_compte, _ecarts, _etat_pour, _eur, _feuilles, _marquer_incertain, _motif_hors_plan, _nom,
    _resoudre_triplets, _signaler, _soldes, appliquer_ecritures, avertissement_658, avertissement_699, calculer_resultat,
    comptes_sans_ventilation, degre_montre, totaux_du_brut,
)
from .annexes_is import _controles_arrondis_de, _nul_au_centime, _poser_zero
from .moteur import A_SERVIR, INCERTAIN, SERVI, ZERO, arrondir_euro, calculer

TABLEAU_A = '2058-A'
TABLEAU_B = '2058-B'
TABLEAU_C = '2058-C'
FISCAL = (TABLEAU_A, TABLEAU_B)
AMONT = ('2050', '2051', '2052', '2053')

VARIANTE_STOCK_RECALCULE = 'stock-recalcule'
VARIANTE_TF_AVEC_REPRISE = 'tf-avec-reprise'
VARIANTE_TF_SUIT_LA_COMPTABILITE = 'tf-suit-la-comptabilite'
VARIANTES_FISCAL = (VARIANTE_STOCK_RECALCULE, VARIANTE_TF_AVEC_REPRISE, VARIANTE_TF_SUIT_LA_COMPTABILITE)

INJECTEES = {TABLEAU_A: ('WA', 'WS', 'WI', 'WU', 'XI', 'XJ', 'XL', 'XN', 'XO'),
             TABLEAU_B: ('9K', '9L', 'K5', 'K6', 'YJ', 'YK', 'ZT'),
             TABLEAU_C: ('ØF', 'ZB', 'ZD', 'ZH', 'ZJ', 'YX')}

CASES_SAISIES_SANS_CLOTURE_N_1 = {'2058-C': (('ØC', 'N-1'), ('ØD', 'N-1'), ('ZB', 'N'), ('ZD', 'N'))}
RESERVE_SAISIE_SANS_CLOTURE = "Montant saisi par vous : la clôture de l'exercice précédent n'est pas importée."
TEXTE_ZL_OPTION_NON_EXERCEE = "Aucun report en arrière du déficit : option non exercée. Si vous exercez cette option, saisissez le montant."
TEXTE_ZL_PLAFOND_COMPTABLE = "Plafond contrôlé sur le résultat comptable de l'exercice précédent : vérifiez avec le bénéfice déclaré."

def codes_saisis_sans_cloture(form):
    """Documentation retirée de la version publique."""
    return tuple(case for case, _ in CASES_SAISIES_SANS_CLOTURE_N_1.get(form, ()))

RESERVES_ZB = ('1061',)
RESERVES_ZD = ('1062', '1063', '1064', '1068')
PREFIXE_RESERVES = '106'

INTER_2052 = {'ZJ': ('FW', ('YT', 'XQ', 'YU', 'SS', 'YV', 'ST')), 'YX': ('FX', ('YW', '9Z'))}

COMPLEMENTS_NOMBRE = ('K4-TER', 'ZR', 'ZK')
NOMBRES = {TABLEAU_B: ('K4-TER',), TABLEAU_C: ('ZR', 'ZK')}

PARTS_DONT_C = {'J8': 'XQ', 'ES': 'ST', 'ZS': '9Z'}

TRAITEMENT_MISE_EN_RECOUVREMENT = 'mise_en_recouvrement'
TRAITEMENT_SUIT_LA_COMPTABILITE = 'suit_la_comptabilite'
STATUT_VALEUR = 'valeur'
STATUT_A_SERVIR = 'a_servir'
SENS_REINTEGRATION = 'reintegration'
SENS_DEDUCTION = 'deduction'
SENS_NUL = 'nul'
ETAT_TF_VALEUR = 'valeur'

METHODE_ANNEE_ENTIERE = 'annee_entiere'
METHODE_SIX_SIX = 'six_six'
METHODE_A_INDIQUER = 'a_indiquer'
METHODES_CONNUES = ('', METHODE_ANNEE_ENTIERE, METHODE_SIX_SIX, METHODE_A_INDIQUER)
LIBELLES_METHODE = {METHODE_ANNEE_ENTIERE: 'année entière', METHODE_SIX_SIX: '6 mois + 6 mois'}

RESERVE_K4 = "sous réserve du K4 saisi"
RESERVE_STOCK_RECALCULE = "stock re-déroulé par le logiciel (variante), non déposé"
RESERVE_HYPOTHESE_TF_SUIT = "sous l'hypothèse : la taxe foncière suit la comptabilité"
RESERVE_REPRISE_N_1 = "reprise de la charge réintégrée dans la liasse déposée N-1 (complément saisi)"
PREFIXE_AMENDES = '67'

class ErreurEntreesFiscal(ErreurEntreesLiasse):
    """Documentation retirée de la version publique."""

class ErreurEntreesFiscalBailleur(ErreurEntreesFiscal, ErreurEntreesLiasseBailleur):
    """Documentation retirée de la version publique."""

def _centimes_entiers(nom, valeur):
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        raise TypeError(f"{nom} : des centimes entiers sont attendus, reçu {valeur!r}")
    return valeur

def limite_209(resultat_centimes, plafond_centimes):
    """Documentation retirée de la version publique."""
    _centimes_entiers('resultat_centimes', resultat_centimes)
    _centimes_entiers('plafond_centimes', plafond_centimes)
    if resultat_centimes <= 0:
        return 0
    return plafond_centimes + max(0, resultat_centimes - plafond_centimes) // 2

def imputer_209(stock_centimes, resultat_centimes, plafond_centimes):
    """Documentation retirée de la version publique."""
    _centimes_entiers('stock_centimes', stock_centimes)
    _centimes_entiers('resultat_centimes', resultat_centimes)
    if resultat_centimes <= 0:
        return 0, stock_centimes - resultat_centimes
    impute = min(stock_centimes, resultat_centimes, limite_209(resultat_centimes, plafond_centimes))
    return impute, stock_centimes - impute

def _entier_ou_none(nom, valeur):
    if valeur is not None and (isinstance(valeur, bool) or not isinstance(valeur, int)):
        raise ErreurEntreesFiscal(f"{nom} : centimes entiers ou None attendus, reçu {valeur!r}")
    return valeur

@dataclass(frozen=True)
class RetraitementTF:
    """Documentation retirée de la version publique."""
    statut: str
    traitement: str
    sens: object
    montant_centimes: object
    cap_cloture_centimes: object
    cap_ouverture_centimes: object
    charge_centimes: object
    raison: str = ''
    cap_ouverture_contredite: bool = False
    contradiction: str = ''
    methode: str = ''
    report_a_nouveau_centimes: int = 0
    methode_precedente: str = ''
    dette_calculee_centimes: object = None
    correction_centimes: object = None
    compte_dette: str = ''
    dette_autre_methode: bool = False

    def __post_init__(self):
        if not isinstance(self.cap_ouverture_contredite, bool):
            raise ErreurEntreesFiscal("retraitement de taxe foncière : cap_ouverture_contredite doit être un booléen")
        if not isinstance(self.contradiction, str):
            raise ErreurEntreesFiscal("retraitement de taxe foncière : contradiction doit être un texte")
        if self.methode not in METHODES_CONNUES or self.methode_precedente not in METHODES_CONNUES:
            raise ErreurEntreesFiscal(f"retraitement de taxe foncière : méthode inconnue {self.methode!r} / {self.methode_precedente!r}")
        if isinstance(self.report_a_nouveau_centimes, bool) or not isinstance(self.report_a_nouveau_centimes, int):
            raise ErreurEntreesFiscal("retraitement de taxe foncière : report à nouveau en centimes entiers attendu")
        if self.statut not in (STATUT_VALEUR, STATUT_A_SERVIR):
            raise ErreurEntreesFiscal(f"retraitement de taxe foncière : statut inconnu {self.statut!r}")
        if self.traitement not in (TRAITEMENT_MISE_EN_RECOUVREMENT, TRAITEMENT_SUIT_LA_COMPTABILITE):
            raise ErreurEntreesFiscal(f"retraitement de taxe foncière : traitement inconnu {self.traitement!r}")
        if self.sens not in (None, SENS_REINTEGRATION, SENS_DEDUCTION, SENS_NUL):
            raise ErreurEntreesFiscal(f"retraitement de taxe foncière : sens inconnu {self.sens!r}")
        for nom, valeur in (('montant_centimes', self.montant_centimes), ('cap_cloture_centimes', self.cap_cloture_centimes),
                            ('cap_ouverture_centimes', self.cap_ouverture_centimes), ('charge_centimes', self.charge_centimes),
                            ('dette_calculee_centimes', self.dette_calculee_centimes), ('correction_centimes', self.correction_centimes)):
            _entier_ou_none(nom, valeur)
        if self.statut == STATUT_VALEUR and self.sens is None:
            raise ErreurEntreesFiscal("retraitement de taxe foncière : un statut « valeur » porte un sens")

def retraitement_depuis_cpt3(resultat_charge, cap_ouverture_centimes, contradiction='', compte_dette='', dette_autre_methode=False):
    """Documentation retirée de la version publique."""
    retraitement = resultat_charge.retraitement
    return RetraitementTF(statut=retraitement.statut, traitement=retraitement.traitement, sens=retraitement.sens,
                          montant_centimes=retraitement.montant_centimes, cap_cloture_centimes=resultat_charge.cap.centimes,
                          cap_ouverture_centimes=cap_ouverture_centimes, charge_centimes=resultat_charge.charge_centimes,
                          raison=retraitement.raison, cap_ouverture_contredite=bool(contradiction), contradiction=contradiction,
                          methode=resultat_charge.methode, report_a_nouveau_centimes=resultat_charge.report_a_nouveau_centimes,
                          methode_precedente=resultat_charge.methode_precedente or '',
                          dette_calculee_centimes=resultat_charge.cap_calculee_centimes,
                          correction_centimes=resultat_charge.correction_centimes, compte_dette=compte_dette,
                          dette_autre_methode=dette_autre_methode)

def net_cpt3(objet):
    """Documentation retirée de la version publique."""
    if objet.statut != STATUT_VALEUR or objet.montant_centimes is None:
        return None
    return {SENS_DEDUCTION: objet.montant_centimes, SENS_REINTEGRATION: -objet.montant_centimes, SENS_NUL: 0}[objet.sens]

def retraitement_tf(objet, reintegre_n_1):
    """Documentation retirée de la version publique."""
    dotation, reprise, etat, avis = _retraitement_tf_brut(objet, reintegre_n_1)
    avis = list(avis)
    if etat != A_SERVIR and any(c is not None and c < 0 for c in (objet.cap_ouverture_centimes, objet.cap_cloture_centimes)):
        avis.append("charge à payer de taxe foncière : montant négatif : à reclasser (RETRAITEMENT-TF)")
        etat = INCERTAIN
    if etat != A_SERVIR and objet.cap_ouverture_contredite:
        avis.append(objet.contradiction or "charge à payer de taxe foncière : le bilan d'ouverture et la clôture de l'exercice "
                                           "précédent se contredisent")
        etat = INCERTAIN
    return dotation, reprise, etat, avis

def _raison_a_servir(objet):
    """Documentation retirée de la version publique."""
    if objet.methode == METHODE_A_INDIQUER:
        return "retraitement de taxe foncière à renseigner : méthode de cet exercice à indiquer sur l'écran Taxe foncière"
    if objet.methode_precedente == METHODE_A_INDIQUER:
        return "retraitement de taxe foncière à renseigner : méthode de l'exercice précédent à indiquer d'abord sur l'écran Taxe foncière"
    return f"retraitement de taxe foncière à renseigner : {objet.raison or 'non calculé par le logiciel'}"

def _entre_parentheses(methode):
    """Documentation retirée de la version publique."""
    return f" ({LIBELLES_METHODE[methode]})" if methode in LIBELLES_METHODE else ''

def _retraitement_tf_brut(objet, reintegre_n_1):
    """Documentation retirée de la version publique."""
    if objet.statut != STATUT_VALEUR:
        return None, None, A_SERVIR, [_raison_a_servir(objet)]
    suit = objet.traitement == TRAITEMENT_SUIT_LA_COMPTABILITE
    if suit:
        dotation = 0
    elif objet.cap_cloture_centimes is None:
        return None, None, A_SERVIR, ["retraitement de taxe foncière à renseigner : charge à payer de clôture non fournie "
                                      "(RETRAITEMENT-TF)"]
    else:
        dotation = objet.cap_cloture_centimes
    if reintegre_n_1 is None:
        cote = " ; variante tf-avec-reprise chiffrée à côté" if objet.cap_ouverture_centimes is not None else ""
        return dotation, 0, INCERTAIN, ["reprise non bornée : la charge à payer de taxe foncière réintégrée dans la 2058-B déposée de "
                                        f"l'exercice précédent (R-TF-REINTEGRE-N-1) n'est pas saisie, reprise prudente 0{cote} "
                                        "(RETRAITEMENT-TF)"]
    if reintegre_n_1 < 0:
        return dotation, 0, INCERTAIN, ["R-TF-REINTEGRE-N-1 : montant négatif : à reclasser (RETRAITEMENT-TF)"]
    if reintegre_n_1 == 0:
        reprise = 0
    elif objet.cap_ouverture_centimes is None:
        return None, None, A_SERVIR, ["reprise à renseigner : charge à payer d'ouverture non fournie (RETRAITEMENT-TF)"]
    else:
        reprise = min(objet.cap_ouverture_centimes, reintegre_n_1)
    if suit and not reprise:
        return 0, 0, ZERO, ["taxe foncière : la charge suit la comptabilité, ni dotation ni reprise (RETRAITEMENT-TF)"]
    return dotation, reprise, ETAT_TF_VALEUR, []

def _sans_dette_d_ouverture(objet):
    """Documentation retirée de la version publique."""
    return objet.cap_ouverture_centimes == 0 and (objet.correction_centimes or 0) > 0

def _charge_attendue(objet):
    """Documentation retirée de la version publique."""
    charge = objet.charge_centimes
    if objet.dette_calculee_centimes is not None:
        charge += objet.dette_calculee_centimes - objet.cap_cloture_centimes
    return charge - (objet.correction_centimes if _sans_dette_d_ouverture(objet) else 0)

def _controler_dette(objet, reintegre_n_1, ecart):
    """Documentation retirée de la version publique."""
    compte = f" au compte {objet.compte_dette}" if objet.compte_dette else ''
    methode = _entre_parentheses(objet.methode)
    dette, calculee = objet.cap_cloture_centimes, objet.dette_calculee_centimes
    douteux, phrases = False, []
    if objet.traitement == TRAITEMENT_MISE_EN_RECOUVREMENT and calculee is not None and dette != calculee:
        if dette == 0:
            douteux = True
            phrases.append(f"taxe foncière : la balance n'a aucune dette{compte} à la clôture, le calcul{methode} en attend "
                           f"{_eur(calculee)}. Si elle est tenue à un autre compte, la case 9K à 0 est fausse : à corriger avec le cabinet")
        elif objet.dette_autre_methode:
            phrases.append(f"taxe foncière : la dette de la balance{compte} ({_eur(dette)}) suit l'autre méthode que celle de l'écran Taxe "
                           f"foncière{methode}, qui donne {_eur(calculee)}. La case 9K suit la balance")
        elif ecart:
            phrases.append(f"taxe foncière : la dette de la balance{compte} est de {_eur(dette)}, la dette calculée{methode} de {_eur(calculee)}")
    reintegre = reintegre_n_1 or 0
    if objet.cap_ouverture_centimes == 0 and (reintegre > 0 or (_sans_dette_d_ouverture(objet) and (ecart or douteux))):
        douteux = True
        depose = f", alors que {_eur(reintegre)} ont été réintégrés dans la déclaration de l'exercice précédent" if reintegre > 0 else ''
        phrases.append(f"taxe foncière : aucune dette{compte} au début de l'exercice{depose}. Si elle est tenue à un autre compte, la case 9L "
                       "à 0 est fausse : à corriger avec le cabinet")
    return douteux, phrases

def _controler_retraitement(objet, reintegre_n_1, dotation, reprise, etat, avertissements, charge_comptable):
    """Documentation retirée de la version publique."""
    avis = list(avertissements)
    net = {'verifiable': False}
    charge = {'verifiable': False}

    douteux_joue = (etat == INCERTAIN and objet.cap_ouverture_contredite
                    and _retraitement_tf_brut(objet, reintegre_n_1)[2] == ETAT_TF_VALEUR)
    if etat == ETAT_TF_VALEUR or douteux_joue:
        attendu = net_cpt3(objet)
        if objet.traitement == TRAITEMENT_SUIT_LA_COMPTABILITE:

            if attendu is not None:
                net = {'verifiable': True, 'net_cpt3_centimes': attendu, 'net_cadre_iii_centimes': -dotation,
                       'ecart_centimes': -dotation - attendu, 'reprise_bornee': False}
                if dotation != 0 or attendu != 0:
                    etat = INCERTAIN
                    avis.append("formule nette de CPT-3 et cadre III divergent (renvoi R-4-CPT3) (C-TF-NET)")
        elif reprise is not None and attendu is not None and reintegre_n_1 is not None and objet.cap_ouverture_centimes is not None:
            cadre = reprise - dotation
            borne = reintegre_n_1 < objet.cap_ouverture_centimes
            reste = objet.cap_ouverture_centimes - reprise if borne else 0
            ran = objet.report_a_nouveau_centimes
            net = {'verifiable': True, 'net_cpt3_centimes': attendu, 'net_cadre_iii_centimes': cadre,
                   'ecart_centimes': cadre - (attendu - ran), 'reprise_bornee': borne, 'report_a_nouveau_centimes': ran}
            if borne:
                avis.append(f"reprise bornée par la liasse déposée de l'exercice précédent : le cadre III s'écarte de la formule nette de "
                            f"CPT-3 de {_eur(cadre - (attendu - ran))} (C-TF-NET)")
            if cadre + reste != attendu - ran:
                etat = INCERTAIN
                avis.append("formule nette de CPT-3 et cadre III divergent (renvoi R-4-CPT3) (C-TF-NET)")
            elif not borne and reintegre_n_1 > objet.cap_ouverture_centimes:
                avis.append("R-TF-REINTEGRE-N-1 supérieur à la charge à payer d'ouverture : reprise bornée à celle-ci (C-TF-NET)")
    ecart = 0
    if etat != A_SERVIR and objet.traitement == TRAITEMENT_MISE_EN_RECOUVREMENT and objet.charge_centimes is not None:
        if charge_comptable is None:
            etat = INCERTAIN
            avis.append("charge de taxe foncière de la balance non fournie : contrôle C-TF-CHARGE non joué")
        else:
            ecart = charge_comptable - objet.charge_centimes
            charge = {'verifiable': True, 'charge_cpt3_centimes': objet.charge_centimes,
                      'charge_balance_centimes': charge_comptable, 'ecart_centimes': ecart}
    if etat != A_SERVIR:
        douteux, phrases = _controler_dette(objet, reintegre_n_1, ecart)
        if ecart or douteux:
            etat = INCERTAIN
            attendue = _charge_attendue(objet) if charge['verifiable'] else charge_comptable
            if charge_comptable != attendue:

                avis.append(f"la balance ne suit pas la charge de taxe foncière calculée{_entre_parentheses(objet.methode)} : charge de la "
                            f"balance {_eur(charge_comptable)}, charge calculée {_eur(attendue)}, écart {_eur(abs(charge_comptable - attendue))}")
        avis.extend(phrases)
    if etat != A_SERVIR and objet.report_a_nouveau_centimes:
        etat = INCERTAIN

        avis.append(f"rattrapage du changement de méthode porté en report à nouveau ({_eur(objet.report_a_nouveau_centimes)}) : sa "
                    "déduction pour l'IS est à porter hors du cadre III, ligne à vérifier avec le cabinet")
    return etat, avis, {'C-TF-NET': MappingProxyType(net), 'C-TF-CHARGE': MappingProxyType(charge)}

@dataclass(frozen=True)
class EntreesFiscalIS:
    """Documentation retirée de la version publique."""
    entrees: EntreesLiasseIS
    retraitement_tf: object = None
    charge_tf_comptable_centimes: object = None
    stock_recalcule_centimes: object = None

    def __post_init__(self):
        if not isinstance(self.entrees, EntreesLiasseIS):
            raise ErreurEntreesFiscal(f"entrees : un EntreesLiasseIS est attendu, reçu {type(self.entrees).__name__}")
        if self.retraitement_tf is not None and not isinstance(self.retraitement_tf, RetraitementTF):
            raise ErreurEntreesFiscal(f"retraitement_tf : un RetraitementTF est attendu, reçu {type(self.retraitement_tf).__name__}")
        _entier_ou_none('charge_tf_comptable_centimes', self.charge_tf_comptable_centimes)
        _entier_ou_none('stock_recalcule_centimes', self.stock_recalcule_centimes)
        for form, cases in INJECTEES.items():
            pris = sorted(c for c in cases if c in self.entrees.complements.get(form, {}) and c not in codes_saisis_sans_cloture(form))
            if pris:
                raise ErreurEntreesFiscalBailleur(
                    f"Complément enregistré pour {form} {', '.join(pris)} : le logiciel calcule cette case, elle ne se saisit pas, et "
                    + SUITE_COMPLEMENT_BLOQUANT)

@dataclass(frozen=True)
class ResultatFiscal:
    """Documentation retirée de la version publique."""
    cases: object
    controles: object
    variantes: object
    avertissements: tuple
    mode_arrondi: str
    resultat: object

def _injecter(base, centimes, sources, degre_propre='certain', reserves_propres=(), avertissements=(), herite_servi=False):
    """Documentation retirée de la version publique."""
    degre, reserves = degre_montre([(degre_propre, tuple(reserves_propres))] + [(t[1], t[2]) for t in sources])
    manque = [t[0].case for t in sources if t[0].etat == A_SERVIR]
    avis = tuple(avertissements)
    if centimes is None or manque:
        if manque:
            avis += (f"case à renseigner : dépend de {', '.join(manque)}",)
        etat = A_SERVIR if manque or not any(t[0].etat == INCERTAIN for t in sources) else INCERTAIN
        return replace(base, etat=etat, valeur_euros=None, valeur_centimes=None, avertissements=avis,
                       arrondi={'mode': base.arrondi['mode'], 'ecart_centimes': None}), degre, reserves
    euros = arrondir_euro(centimes)
    etat = INCERTAIN if any(t[0].etat == INCERTAIN for t in sources) else _etat_pour(euros, degre)
    if etat == ZERO and (centimes != 0 or (herite_servi and any(t[0].etat == SERVI for t in sources))):
        etat = SERVI
    return replace(base, etat=etat, valeur_euros=euros, valeur_centimes=centimes, avertissements=avis,
                   arrondi={'mode': MODE_ARRONDI_BRUT, 'ecart_centimes': euros * 100 - centimes}), degre, reserves

def _incertain(triplet, *motifs):
    res, _, reserves = triplet
    return _marquer_incertain(res, *motifs), 'incertain', reserves

def _centimes_de(triplet):
    return triplet[0].valeur_centimes

def _euros_de(triplet):
    return triplet[0].valeur_euros

def _resultat_n_1(soldes_n_1):
    """Documentation retirée de la version publique."""
    if soldes_n_1 is None:
        return None
    s12 = sum(v for (c, _), v in soldes_n_1.items() if c.startswith(COMPTES_RESULTAT_AFFECTE))
    s67 = sum(v for (c, _), v in soldes_n_1.items() if c.startswith(COMPTES_DE_GESTION))
    a_un_solde = any(v != 0 for (c, _), v in soldes_n_1.items() if c.startswith(COMPTES_RESULTAT_AFFECTE + COMPTES_DE_GESTION))
    if not a_un_solde or (s12 != 0 and s67 != 0):
        return None
    return -(s12 + s67)

class _Evaluation:
    """Documentation retirée de la version publique."""

    def __init__(self, tables, ef, resultat, somme_des_cases, variantes):
        self.avertissements = []
        self.somme = somme_des_cases
        self.variantes = frozenset(variantes)
        self.tables, self.ef, self.resultat = tables, ef, resultat
        e = ef.entrees
        balance = appliquer_ecritures(e.balance_n, e.ecritures_variante)
        self.hors_plan = dict(COMPTES_HORS_PLAN)
        for prefixe in e.comptes_supprimes:
            self.hors_plan.setdefault(prefixe, None)
        self.soldes = _soldes(balance)
        self.soldes_n_1 = None if e.balance_n_1 is None else _soldes(e.balance_n_1)
        ambigus = comptes_sans_ventilation(e.balance_n, e.ecritures_variante)
        self.balance, self.ambigus = balance, ambigus
        self.feuilles = {}
        for form in FISCAL:
            table = tables[form]
            par_moteur, _ = _complements_du_formulaire(form, table, e.complements.get(form, {}), {})
            brut = calculer(table, balance, e.balance_n_1, (), par_moteur)
            self.feuilles[form] = _feuilles(form, table, brut, {}, self.hors_plan, self.soldes, e, self.avertissements, ambigus)
            self._signes_anormaux(form)
        self._comptes_du_resultat_fiscal()
        self._nombre_d_operations()
        self.controles = {}
        self._cadre_iii()
        self._injections_a()
        t_a = self._resoudre(TABLEAU_A)
        self._chaine(t_a)
        self.triplets = {TABLEAU_A: self._resoudre(TABLEAU_A), TABLEAU_B: self._resoudre(TABLEAU_B)}
        if TABLEAU_C in tables:
            self._tableau_c()
            self.triplets[TABLEAU_C] = self._resoudre(TABLEAU_C)
        self.cases = {(form, *cle): CaseLiasse(form, *t) for form, par_cle in self.triplets.items() for cle, t in par_cle.items()}

    def _resoudre(self, form):
        table = self.tables[form]
        exacts = totaux_du_brut(table, {k: v[0] for k, v in self.feuilles[form].items()})
        return _resoudre_triplets(table, self.feuilles[form], exacts, self.somme)

    def _feuille(self, form, case):
        return self.feuilles[form][(case, 'N')]

    def _poser(self, form, case, triplet):
        self.feuilles[form][(case, 'N')] = triplet

    def _signes_anormaux(self, form):
        """Documentation retirée de la version publique."""
        table = self.tables[form]
        for cle, triplet in list(self.feuilles[form].items()):
            res = triplet[0]
            if table.ligne(*cle).mode == 'complement' and cle[0] not in INJECTEES[form] and cle[0] not in COMPLEMENTS_NOMBRE \
                    and res.valeur_centimes is not None and res.valeur_centimes < 0:
                motif = f"case {form} {cle[0]} : montant négatif : à reclasser"
                self.feuilles[form][cle] = _incertain(triplet, motif)
                _signaler(self.avertissements, [motif])

    def _nombre_d_operations(self):
        """Documentation retirée de la version publique."""
        for cle in NOMBRES[TABLEAU_B]:
            self._poser_nombre(TABLEAU_B, cle)

    def _poser_nombre(self, form, cle):
        """Documentation retirée de la version publique."""
        res, degre, reserves = self._feuille(form, cle)
        if res.valeur_centimes is None:
            return
        nombre = res.valeur_centimes
        etat = res.etat if res.etat == INCERTAIN else (SERVI if nombre != 0 else ZERO)
        self._poser(form, cle, (replace(res, etat=etat, valeur_euros=nombre, valeur_centimes=nombre * 100,
                                        arrondi={'mode': res.arrondi['mode'], 'ecart_centimes': 0}), degre, reserves))

    def _nombres_c(self):
        """Documentation retirée de la version publique."""
        for cle in NOMBRES[TABLEAU_C]:
            self._poser_nombre(TABLEAU_C, cle)
        zr, zk = self._feuille_c('ZR'), self._feuille_c('ZK')
        motifs = []
        if zr[0].valeur_centimes is not None and zr[0].valeur_euros not in (0, 1):
            motifs.append(f"case {TABLEAU_C} ZR : ZR attend 0 ou 1, reçu {zr[0].valeur_euros}")
            self._poser_c('ZR', _incertain(zr, motifs[-1]))
        if zk[0].valeur_centimes is not None and zk[0].valeur_euros < 0:
            motifs.append(f"case {TABLEAU_C} ZK : montant négatif : à reclasser")
            self._poser_c('ZK', _incertain(zk, motifs[-1]))
        _signaler(self.avertissements, motifs)

    def _comptes_du_resultat_fiscal(self):
        """Documentation retirée de la version publique."""
        e = self.ef.entrees
        table = self.tables[TABLEAU_A]
        for case, avis in (('WJ', avertissement_658(self.soldes)), ('I7', avertissement_699(self.soldes))):
            if avis:
                res, degre, reserves = self._feuille(TABLEAU_A, case)
                self._poser(TABLEAU_A, case, (replace(res, avertissements=res.avertissements + (avis,)), degre, reserves))
                _signaler(self.avertissements, [avis])
        ligne = table.ligne('WJ', 'N')
        motifs = []
        for (compte, aux), solde in sorted(self.soldes.items(), key=lambda kv: (kv[0][0], kv[0][1] or '')):
            if solde == 0 or not compte.startswith(PREFIXE_AMENDES) or _dans_la_ligne(ligne, compte):
                continue
            supprimes = [p for p in e.comptes_supprimes if compte.startswith(p)]
            if supprimes:
                motifs.append(_motif_hors_plan(compte, aux, None) + " (portée des amendes et pénalités WJ)")
        for case in ('WJ', 'I7'):
            res, degre, reserves = self._feuille(TABLEAU_A, case)
            if res.valeur_centimes is not None and res.valeur_centimes < 0:
                motif = f"case {TABLEAU_A} {case} : montant négatif : à reclasser"
                self._poser(TABLEAU_A, case, _incertain(self._feuille(TABLEAU_A, case), motif))
                _signaler(self.avertissements, [motif])
        if motifs:
            self._poser(TABLEAU_A, 'WJ', _incertain(self._feuille(TABLEAU_A, 'WJ'), *motifs))
            _signaler(self.avertissements, motifs)

    def _k4(self):
        triplet = self._feuille(TABLEAU_B, 'K4')
        if VARIANTE_STOCK_RECALCULE in self.variantes:
            stock = self.ef.stock_recalcule_centimes
            if stock is None:
                return _injecter(triplet[0], None, [], 'probable', avertissements=(
                    "stock re-déroulé par le logiciel non fourni : variante stock-recalcule non calculable",))

            return _injecter(triplet[0], stock, [], 'incertain', (RESERVE_STOCK_RECALCULE,), (
                "K4 = stock re-déroulé par le logiciel (variante stock-recalcule), non le YK de la 2058-B déposée : "
                "à remplacer par le YK déposé, sauf rectificative",))
        res, degre, reserves = triplet
        if res.etat == A_SERVIR:
            return triplet
        return res, degre, reserves + ((RESERVE_K4,) if RESERVE_K4 not in reserves else ())

    def _cadre_iii(self):
        form = TABLEAU_B
        self._poser(form, 'K4', self._k4())
        objet = self.ef.retraitement_tf
        base_k, base_l = self._feuille(form, '9K')[0], self._feuille(form, '9L')[0]
        complement = self._feuille(form, 'R-TF-REINTEGRE-N-1')
        reintegre = None if complement[0].etat == A_SERVIR else complement[0].valeur_centimes
        sources_l = [] if complement[0].etat == A_SERVIR else [complement]
        if objet is None:
            motif = ("retraitement de taxe foncière non fourni (CPT-3) : 9K et 9L à renseigner, jamais 0 (RETRAITEMENT-TF)",)
            self._poser(form, '9K', _injecter(base_k, None, [], 'probable', avertissements=motif))
            self._poser(form, '9L', _injecter(base_l, None, [], 'probable', avertissements=motif))
            self.controles.update({'C-TF-NET': MappingProxyType({'verifiable': False}),
                                   'C-TF-CHARGE': MappingProxyType({'verifiable': False})})
            self._zt()
            return
        hypothese = VARIANTE_TF_SUIT_LA_COMPTABILITE in self.variantes

        if hypothese:
            objet = replace(objet, traitement=TRAITEMENT_SUIT_LA_COMPTABILITE, statut=STATUT_VALEUR, sens=SENS_NUL, montant_centimes=0)
        if VARIANTE_TF_AVEC_REPRISE in self.variantes:
            sources_l = []
            reintegre = objet.cap_ouverture_centimes
        dotation, reprise, etat, avis = retraitement_tf(objet, reintegre)
        etat, avis, controles = _controler_retraitement(objet, reintegre, dotation, reprise, etat, avis,
                                                        self.ef.charge_tf_comptable_centimes)
        self.controles.update(controles)
        _signaler(self.avertissements, avis)
        if etat == A_SERVIR:
            self._poser(form, '9K', _injecter(base_k, None, [], 'probable', avertissements=tuple(avis)))
            self._poser(form, '9L', _injecter(base_l, None, [], 'probable', avertissements=tuple(avis)))
        else:
            if etat == INCERTAIN:
                degre = 'incertain'
            elif etat == ZERO and not hypothese:
                degre = 'certain'
            else:
                degre = 'probable'
            reserves_k = (RESERVE_HYPOTHESE_TF_SUIT,) if hypothese else ()

            suit = objet.traitement == TRAITEMENT_SUIT_LA_COMPTABILITE
            reserves_l = reserves_k + ((RESERVE_REPRISE_N_1,) if etat == ETAT_TF_VALEUR and suit else ())
            self._poser(form, '9K', _injecter(base_k, dotation, [], degre, reserves_k, tuple(avis)))
            self._poser(form, '9L', _injecter(base_l, reprise, sources_l, degre, reserves_l, tuple(avis)))
        self._zt()

    def _zt(self):
        """Documentation retirée de la version publique."""
        base = self._feuille(TABLEAU_B, 'ZT')[0]
        fy, fz = self.resultat.cases[('2052', 'FY', 'N')], self.resultat.cases[('2052', 'FZ', 'N')]
        if _nul_au_centime(fy.resultat) and _nul_au_centime(fz.resultat):
            degre, reserves = degre_montre([(fy.degre, fy.reserves), (fz.degre, fz.reserves)])
            res, _, _ = _poser_zero(base, degre, "aucun salaire ni cotisation (FY et FZ nuls) : aucun droit à congés payés à déduire "
                                    "(SANS-SALARIÉ)")
            self._poser(TABLEAU_B, 'ZT', (res, degre, reserves))
        else:
            self._poser(TABLEAU_B, 'ZT', (replace(base, avertissements=base.avertissements + (
                "des salaires ou cotisations existent (FY, FZ) : droits à congés payés à saisir, jamais 0 (SANS-SALARIÉ)",)),
                self._feuille(TABLEAU_B, 'ZT')[1], ()))

    def _feuille_c(self, case, colonne='N'):
        return self.feuilles[TABLEAU_C][(case, colonne)]

    def _poser_c(self, case, triplet, colonne='N'):
        self.feuilles[TABLEAU_C][(case, colonne)] = triplet

    def _tableau_c(self):
        form = TABLEAU_C
        table, e = self.tables[form], self.ef.entrees
        propres = dict(e.complements.get(form, {}))
        self.saisis_c = {c: propres.pop(c) for c in codes_saisis_sans_cloture(form) if c in propres}
        par_moteur, _ = _complements_du_formulaire(form, table, propres, {})
        brut = calculer(table, self.balance, e.balance_n_1, (), par_moteur)
        self.feuilles[form] = _feuilles(form, table, brut, {}, self.hors_plan, self.soldes, e, self.avertissements, self.ambigus)
        self._signes_anormaux(form)
        self._nombres_c()
        self._charges_c()
        self._honoraires_hors_retrocessions()
        self._parts_dont_c()
        self._di_double_c()
        self._affectation()
        self._inter_tableaux_c()

    def _charges_c(self):
        """Documentation retirée de la version publique."""
        for ligne in self.tables[TABLEAU_C].lignes:
            if ligne.mode != 'comptes' or ligne.sens != 'debit-credit':
                continue
            cle = (ligne.case, ligne.colonne)
            triplet = self.feuilles[TABLEAU_C][cle]
            if triplet[0].valeur_centimes is not None and triplet[0].valeur_centimes < 0:
                motif = f"case {TABLEAU_C} {ligne.case} : montant négatif : à reclasser"
                self.feuilles[TABLEAU_C][cle] = _incertain(triplet, motif)
                _signaler(self.avertissements, [motif])

    def _honoraires_hors_retrocessions(self):
        """Documentation retirée de la version publique."""
        yv, ss = self._feuille_c('YV'), self._feuille_c('SS')
        yv_c, ss_c = yv[0].valeur_centimes, ss[0].valeur_centimes
        if yv[0].etat == A_SERVIR or not yv_c or ss_c is None:
            return
        avis = ss[0].avertissements + ("SS = compte 622 moins YV saisi (rétrocessions hors honoraires) (INTER-TABLEAUX)",)
        nouveau = _injecter(ss[0], ss_c - yv_c, [ss, yv], 'probable', avertissements=avis)
        motif = None
        if ss_c - yv_c < 0:
            motif = f"case {TABLEAU_C} SS : montant négatif : à reclasser (YV dépasse le compte 622)"
        elif yv_c < 0:
            motif = f"case {TABLEAU_C} SS : YV négatif, SS = 622 moins YV à reclasser"
        if motif:
            nouveau = _incertain(nouveau, motif)
            _signaler(self.avertissements, [motif])
        self._poser_c('SS', nouveau)

    def _parts_dont_c(self):
        """Documentation retirée de la version publique."""
        for part, mere in PARTS_DONT_C.items():
            p, m = self._feuille_c(part), self._feuille_c(mere)
            res, res_m = p[0], m[0]
            if res.etat == A_SERVIR:
                if _nul_au_centime(res_m):
                    degre, reserves = degre_montre([(m[1], m[2])])
                    zero, _, _ = _poser_zero(res, degre, f"part nulle : la case mère ({mere}) est à zéro (DONT-NUL)")
                    self._poser_c(part, (zero, degre, reserves))
                continue
            if res.valeur_centimes is not None and res_m.valeur_centimes is not None and res_m.etat != INCERTAIN \
                    and res.valeur_centimes > res_m.valeur_centimes:
                motif = (f"case {TABLEAU_C} {part} : part supérieure au total ({mere} : {_eur(res_m.valeur_centimes)}) : à reclasser "
                         "(DONT-NUL)")
                self._poser_c(part, _incertain(p, motif))
                _signaler(self.avertissements, [motif])

    def _di_double_c(self):
        """Documentation retirée de la version publique."""
        if self.soldes_n_1 is None:
            return
        double = _double_compte(self.soldes_n_1)
        if double:
            motif = f"case {TABLEAU_C} ØD (balance N-1) : {double}"
            self._poser_c('ØD', _incertain(self._feuille_c('ØD', 'N-1'), motif), 'N-1')
            _signaler(self.avertissements, [motif])
        elif _resultat_n_1(self.soldes_n_1) is None:
            base = self._feuille_c('ØD', 'N-1')[0]
            if any(v != 0 for v in self.soldes_n_1.values()):
                motif = (f"case {TABLEAU_C} ØD (balance N-1) : ni compte 12 ni compte de classe 6 ou 7 en N-1 : résultat de l'exercice "
                         "précédent inconnu (déjà affecté ?) : à renseigner (D6)")
                self._poser_c('ØD', _injecter(base, None, [], 'probable', avertissements=base.avertissements + (motif,)), 'N-1')
            else:
                motif = f"case {TABLEAU_C} ØD (balance N-1) : balance N-1 sans solde : résultat N-1 à confirmer"
                self._poser_c('ØD', _injecter(base, 0, [], 'probable', avertissements=base.avertissements + (motif,)), 'N-1')
            _signaler(self.avertissements, [motif])

    def _variations_reserves(self):
        """Documentation retirée de la version publique."""
        sortie = {}
        for cle in set(self.soldes) | set(self.soldes_n_1 or {}):
            if cle[0].startswith(PREFIXE_RESERVES):
                n, n_1 = self.soldes.get(cle, 0), (self.soldes_n_1 or {}).get(cle, 0)
                if n != 0 or n_1 != 0:
                    sortie[cle] = (n, n_1)
        return sortie

    def _variation_reserves(self, case, prefixes):
        """Documentation retirée de la version publique."""
        base = self._feuille_c(case)[0]
        if self.soldes_n_1 is None:
            return _injecter(base, None, [], 'probable', avertissements=(
                "balance N-1 absente : variation des réserves non calculable, case à renseigner, jamais 0 (AFFECTATION)",))
        comptes = self._variations_reserves()
        pris = {c: v for c, v in comptes.items() if c[0].startswith(prefixes)}
        centimes = sum(n_1 - n for n, n_1 in pris.values() if n < n_1)
        baisses = {c: n - n_1 for c, (n, n_1) in pris.items() if n > n_1}
        bouge = any(n != n_1 for n, n_1 in pris.values())
        avis = (f"variation des comptes {', '.join(prefixes)} entre N-1 et N prise pour l'affectation du résultat : à confirmer par le "
                "procès-verbal de l'assemblée (AFFECTATION)",) if bouge else ()
        if baisses:
            noms = ', '.join(_nom(compte, aux) for (compte, aux) in sorted(baisses, key=lambda c: (c[0], c[1] or '')))
            prelevement = (f"prélèvement sur réserves de {_eur(sum(baisses.values()))} (compte {noms}) : à porter en ØE, jamais en "
                           "affectation négative (AFFECTATION)")
            avis += (prelevement,)
            _signaler(self.avertissements, [prelevement])
        triplet = _injecter(base, centimes, [], 'probable' if bouge else 'certain', avertissements=avis)
        motifs = []
        for (compte, aux), _ in sorted(pris.items(), key=lambda kv: (kv[0][0], kv[0][1] or '')):
            anciens = [p for p in self.hors_plan if compte.startswith(p)]
            if anciens:
                motifs.append(_motif_hors_plan(compte, aux, self.hors_plan[max(anciens, key=len)]))
        prises = RESERVES_ZB + RESERVES_ZD
        for (compte, aux), (n, n_1) in sorted(comptes.items(), key=lambda kv: (kv[0][0], kv[0][1] or '')):
            if not compte.startswith(prises) and n != n_1:
                motifs.append(f"compte {_nom(compte, aux)} : réserve que ni ZB ni ZD ne prend et qui varie de {_eur(abs(n - n_1))} : "
                              "à reclasser (AFFECTATION)")
        if motifs:
            triplet = _incertain(triplet, *motifs)
            _signaler(self.avertissements, motifs)
        return triplet

    def _somme_c(self, case, sources):
        base = self._feuille_c(case)[0]
        valeurs = [_centimes_de(t) for t in sources]
        return _injecter(base, None if None in valeurs else sum(valeurs), sources)

    def _affectation(self):
        """Documentation retirée de la version publique."""
        self._poser_c('ZB', self._variation_reserves('ZB', RESERVES_ZB))
        self._poser_c('ZD', self._variation_reserves('ZD', RESERVES_ZD))
        self._saisies_sans_cloture()
        of =self._somme_c('ØF', [self._feuille_c('ØC', 'N-1'), self._feuille_c('ØD', 'N-1'), self._feuille_c('ØE')])
        zh = self._somme_c('ZH', [self._feuille_c(c) for c in ('ZB', 'ZD', 'ZE', 'ZF', 'ZG')])
        of_c, zh_c = _centimes_de(of), _centimes_de(zh)
        if of_c is None or zh_c is None:
            controle = {'verifiable': False, 'ecart_centimes': None,
                        'manque': tuple(c for c, t in (('ØF', of), ('ZH', zh)) if _centimes_de(t) is None)}
        else:
            ecart = of_c - zh_c
            controle = {'verifiable': True, 'ecart_centimes': ecart, 'manque': ()}
            if ecart != 0:
                motif = (f"ØF ({_eur(of_c)}) et ZH ({_eur(zh_c)}) divergent de {_eur(abs(ecart))} : l'affectation ne reprend pas les "
                         "origines (report à nouveau, résultat de l'exercice précédent, prélèvements sur réserves) : à vérifier (AFFECTATION)")
                of, zh = _incertain(of, motif), _incertain(zh, motif)
                _signaler(self.avertissements, [motif])
        self.controles['ØF-ZH'] = MappingProxyType(controle)
        self._poser_c('ØF', of)
        self._poser_c('ZH', zh)

    def _saisies_sans_cloture(self):
        """Documentation retirée de la version publique."""
        for case, colonne in CASES_SAISIES_SANS_CLOTURE_N_1[TABLEAU_C]:
            saisi = self.saisis_c.get(case)
            if saisi is None:
                continue
            lu = self._feuille_c(case, colonne)
            if self.soldes_n_1 is None:
                self._poser_c(case, _injecter(lu[0], saisi, [], lu[1], (RESERVE_SAISIE_SANS_CLOTURE,)), colonne)
                continue
            lu_c = _centimes_de(lu)
            if lu_c is not None and lu_c == saisi:
                diff = "égal à la valeur lue"
            else:
                diff = f"la valeur lue est {'à renseigner' if lu_c is None else _eur(lu_c)}"
            _signaler(self.avertissements, [f"case {TABLEAU_C} {case} : montant saisi ({_eur(saisi)}) sans effet, la clôture de l'exercice "
                                            f"précédent est importée et fait foi ; {diff}. Ce montant sera retiré à votre prochain "
                                            "enregistrement des compléments."])

    def _inter_tableaux_c(self):
        """Documentation retirée de la version publique."""
        for case, (source, detail) in INTER_2052.items():
            src = self.resultat.cases[('2052', source, 'N')]
            total = _injecter(self._feuille_c(case)[0], src.valeur_centimes, [(src.resultat, src.degre, src.reserves)],
                              herite_servi=True)
            self._poser_c(case, self._controler_detail(case, source, detail, total))

    def _controler_detail(self, case, source, detail, total):
        table = self.tables[TABLEAU_C]
        ligne_source = self.tables['2052'].ligne(source, 'N')
        lignes = [table.ligne(c, 'N') for c in detail if table.ligne(c, 'N').mode == 'comptes']
        motifs = []
        total_c = _centimes_de(total)
        if total_c is not None and total_c < 0:
            motifs.append(f"case {TABLEAU_C} {case} : montant négatif : à reclasser")
        for (compte, aux), solde in sorted(self.soldes.items(), key=lambda kv: (kv[0][0], kv[0][1] or '')):
            if solde == 0 or not _dans_la_ligne(ligne_source, compte):
                continue
            prises = [l.case for l in lignes if _dans_la_ligne(l, compte)]
            if len(prises) != 1:
                qui = "aucune ligne" if not prises else f"plusieurs lignes ({', '.join(prises)})"
                motifs.append(f"compte {_nom(compte, aux)} : pris par {source} (2052), mais par {qui} du détail de la 2058-C "
                              f"({', '.join(detail)}) : à reclasser (INTER-TABLEAUX)")
        valeurs = {c: self._feuille_c(c)[0].valeur_centimes for c in detail}
        manque = tuple(c for c, v in valeurs.items() if v is None)
        connu = sum(v for v in valeurs.values() if v is not None)
        controle = {'verifiable': total_c is not None and not manque, 'ecart_centimes': None, 'manque': manque,
                    'detail_centimes': connu, 'total_centimes': total_c}
        if controle['verifiable']:
            controle['ecart_centimes'] = total_c - connu
            if total_c != connu:
                motifs.append(f"{case} ({_eur(total_c)}) et le détail {', '.join(detail)} ({_eur(connu)}) divergent de "
                              f"{_eur(abs(total_c - connu))} : à vérifier (INTER-TABLEAUX)")
        else:
            controle['ecart_partiel_centimes'] = None if total_c is None else total_c - connu
            if manque and total_c is not None:
                avis = f"contrôle {case} = détail non vérifiable : {', '.join(manque)} à renseigner (INTER-TABLEAUX)"
                total = (replace(total[0], avertissements=total[0].avertissements + (avis,)), total[1], total[2])
                _signaler(self.avertissements, [avis])
        self.controles[f'{case}-detail'] = MappingProxyType(controle)
        if motifs:
            total = _incertain(total, *motifs)
            _signaler(self.avertissements, motifs)
        return total

    def _injections_a(self):
        form = TABLEAU_A
        hn = self.resultat.cases[('2053', 'HN', 'N')]
        source = (hn.resultat, hn.degre, hn.reserves)
        hn_c = hn.valeur_centimes
        self._poser(form, 'WA', _injecter(self._feuille(form, 'WA')[0], None if hn_c is None else max(0, hn_c), [source]))
        self._poser(form, 'WS', _injecter(self._feuille(form, 'WS')[0], None if hn_c is None else max(0, -hn_c), [source]))
        t_b = self._resoudre(TABLEAU_B)
        for case, total in (('WI', 'YN'), ('WU', 'YO')):
            t = t_b[(total, 'N')]
            self._poser(form, case, _injecter(self._feuille(form, case)[0], t[0].valeur_centimes, [t], herite_servi=True))

    def _zl(self, xj):
        """Documentation retirée de la version publique."""
        form = TABLEAU_A
        triplet = self._feuille(form, 'ZL')
        res_zl = triplet[0]
        xj_c = _centimes_de(xj)
        antecedent = _resultat_n_1(self.soldes_n_1)
        if res_zl.etat == A_SERVIR:
            if xj_c == 0:
                degre, texte = 'certain', "option du report en arrière non enregistrée : 0 ; aucun déficit à reporter en arrière (ZL)"
            elif antecedent is not None and antecedent <= 0:
                degre, texte = 'certain', "option du report en arrière non enregistrée : 0 ; l'exercice précédent n'est pas bénéficiaire (ZL)"
            else:
                degre, texte = 'probable', ("option du report en arrière non enregistrée : 0, à confirmer car l'exercice précédent "
                                            "est bénéficiaire ou de résultat inconnu (ZL)")

                if xj_c is not None and xj_c > 0:
                    texte = f"{texte}. {TEXTE_ZL_OPTION_NON_EXERCEE}"
            res, _, _ = _poser_zero(res_zl, degre, texte)
            self._poser(form, 'ZL', (res, degre, ()))
            return
        zl_c = res_zl.valeur_centimes
        if self.soldes_n_1 is None and zl_c is not None:
            avis = ("pas de report en arrière : 0 saisi par vous (option du contribuable, CGI art. 220 quinquies) (ZL)",) if zl_c == 0 else ()
            triplet = (replace(res_zl, avertissements=res_zl.avertissements + avis), triplet[1], triplet[2] + (RESERVE_SAISIE_SANS_CLOTURE,))
            self._poser(form, 'ZL', triplet)
        if zl_c is None or zl_c <= 0:
            return
        motifs = []
        if xj_c is not None and zl_c > xj_c:
            motifs.append(f"case {form} ZL : report en arrière de {_eur(zl_c)} supérieur au déficit de l'exercice XJ ({_eur(xj_c)}) : "
                          "option à vérifier (ZL)")
        if antecedent is None:
            motifs.append(f"case {form} ZL : résultat de l'exercice précédent inconnu (balance N-1 absente ou sans résultat lisible) : "
                          "report en arrière à vérifier (ZL, CGI 220 quinquies)")
        elif antecedent <= 0:
            motifs.append(f"case {form} ZL : l'exercice précédent est déficitaire, report en arrière impossible : option à vérifier "
                          "(ZL, CGI 220 quinquies)")
        elif zl_c > antecedent:
            motifs.append(f"case {form} ZL : report en arrière de {_eur(zl_c)} supérieur au bénéfice de l'exercice précédent "
                          f"({_eur(antecedent)}) : option à vérifier (ZL, CGI 220 quinquies)")
        ligne_plafond = self.feuilles[form].get(('R-PLAFOND-220Q', 'N'))
        plafond_e = None if ligne_plafond is None else _euros_de(ligne_plafond)
        if plafond_e is None:
            motifs.append(f"case {form} ZL : limite légale du report en arrière illisible (ligne R-PLAFOND-220Q absente ou sans valeur) : "
                          "report en arrière à vérifier (ZL, CGI 220 quinquies I)")
        elif zl_c > plafond_e * 100:
            motifs.append(f"case {form} ZL : report en arrière de {_eur(zl_c)} supérieur à la limite de {_eur(plafond_e * 100)} "
                          "(CGI art. 220 quinquies, I) : montant non écrêté, option à vérifier (ZL)")
        if motifs:
            triplet = _incertain(triplet, *motifs)
            _signaler(self.avertissements, motifs)

        res_p, degre_p, reserves_p = triplet
        self._poser(form, 'ZL', (replace(res_p, avertissements=res_p.avertissements + (TEXTE_ZL_PLAFOND_COMPTABLE,)),
                                 'probable' if degre_p == 'certain' else degre_p, reserves_p))

    def _chaine(self, t_a):
        form = TABLEAU_A
        wr, xh = t_a[('WR', 'N')], t_a[('XH', 'N')]
        wr_c, xh_c = _centimes_de(wr), _centimes_de(xh)
        xi_c = xj_c = None
        if wr_c is not None and xh_c is not None:
            xi_c, xj_c = max(0, wr_c - xh_c), max(0, xh_c - wr_c)
        xi = _injecter(self._feuille(form, 'XI')[0], xi_c, [wr, xh])
        xj = _injecter(self._feuille(form, 'XJ')[0], xj_c, [wr, xh])
        self._poser(form, 'XI', xi)
        self._poser(form, 'XJ', xj)
        self._zl(xj)
        k4 = self._feuille(TABLEAU_B, 'K4')
        k4_bis = self._feuille(TABLEAU_B, 'K4-BIS')
        xb = self._feuille(form, 'XB')
        plafond_t = self._feuille(TABLEAU_B, 'R-PLAFOND-209')
        plafond = _euros_de(plafond_t)
        base_xl = self._feuille(form, 'XL')[0]
        xi_e = _euros_de(xi)
        if xi_e is None:
            xl = _injecter(base_xl, None, [xi, k4, k4_bis, xb])
        elif xi_e == 0:
            xl = _injecter(base_xl, 0, [xi])
        else:
            avis = []

            k4_e, bis_e, xb_e = _euros_de(k4), _euros_de(k4_bis), _euros_de(xb)
            stock = None if None in (k4_e, bis_e, xb_e) else k4_e + bis_e - xb_e
            if k4_e is not None and k4_e < 0:
                avis.append("K4 négatif : montant négatif : à reclasser")
            if stock is not None and stock < 0:
                avis.append("stock imputable (K4 + K4 bis - XB) négatif : pris à 0 pour l'imputation")
            impute = None
            if stock is not None and plafond is not None:
                impute = (imputer_209(max(stock, 0) * 100, xi_e * 100, plafond * 100)[0] // 100) * 100
            xl = _injecter(base_xl, impute, [xi, k4, k4_bis, xb, plafond_t], avertissements=avis)
        self._poser(form, 'XL', xl)
        xl_e = _euros_de(xl)
        xn = _injecter(self._feuille(form, 'XN')[0], None if None in (xi_e, xl_e) else (xi_e - xl_e) * 100, [xi, xl])
        self._poser(form, 'XN', xn)
        zl = self._feuille(form, 'ZL')
        xj_e, zl_e = _euros_de(xj), _euros_de(zl)
        xo = _injecter(self._feuille(form, 'XO')[0], None if None in (xj_e, zl_e) else (xj_e - zl_e) * 100, [xj, zl])
        if xo[0].valeur_euros is not None and xo[0].valeur_euros < 0:
            xo = _incertain(xo, "ZL supérieur au déficit de l'exercice : report en arrière à vérifier (XO)")
        self._poser(form, 'XO', xo)
        self._chaine_b(xl, xo, k4)

    def _chaine_b(self, xl, xo, k4):
        form = TABLEAU_B
        xb = self.feuilles[TABLEAU_A][('XB', 'N')]
        xl_e, xb_e = _euros_de(xl), _euros_de(xb)
        k5 = _injecter(self._feuille(form, 'K5')[0], None if None in (xb_e, xl_e) else (xb_e + xl_e) * 100, [xb, xl])
        self._poser(form, 'K5', k5)
        k4_bis = self._feuille(form, 'K4-BIS')
        k4_e, bis_e, k5_e = _euros_de(k4), _euros_de(k4_bis), _euros_de(k5)
        k6 = _injecter(self._feuille(form, 'K6')[0], None if None in (k4_e, bis_e, k5_e) else (k4_e + bis_e - k5_e) * 100,
                       [k4, k4_bis, k5])
        if k6[0].valeur_euros is not None and k6[0].valeur_euros < 0:
            k6 = _incertain(k6, "déficits imputés supérieurs au stock : K4 à vérifier (K6)")
        self._poser(form, 'K6', k6)
        yj = _injecter(self._feuille(form, 'YJ')[0], _centimes_de(xo), [xo])
        self._poser(form, 'YJ', yj)
        k6_e, yj_e = _euros_de(k6), _euros_de(yj)
        yk = _injecter(self._feuille(form, 'YK')[0], None if None in (k6_e, yj_e) else (k6_e + yj_e) * 100, [k6, yj])
        self._poser(form, 'YK', yk)

def _disponible(identifiant, ef):
    """Documentation retirée de la version publique."""
    objet = ef.retraitement_tf
    if identifiant == VARIANTE_STOCK_RECALCULE:
        return ef.stock_recalcule_centimes is not None
    if identifiant == VARIANTE_TF_AVEC_REPRISE:
        return objet is not None and objet.statut == STATUT_VALEUR and objet.cap_ouverture_centimes is not None
    return objet is not None

def _ecart_stock(cases, ef):
    """Documentation retirée de la version publique."""
    k4 = cases[(TABLEAU_B, 'K4', 'N')]
    if ef.stock_recalcule_centimes is None or k4.valeur_euros is None:
        return MappingProxyType({'verifiable': False})
    recalcule = arrondir_euro(ef.stock_recalcule_centimes)
    ecart = recalcule - k4.valeur_euros
    sens = 'egal' if ecart == 0 else ('recalcule_superieur' if ecart > 0 else 'recalcule_inferieur')
    return MappingProxyType({'verifiable': True, 'depose_euros': k4.valeur_euros, 'recalcule_euros': recalcule,
                             'ecart_euros': ecart, 'sens': sens})

def calculer_fiscal(tables, entrees):
    """Documentation retirée de la version publique."""
    _controler_tables(tables, FISCAL + AMONT)
    if TABLEAU_C in tables:
        _controler_tables(tables, (TABLEAU_C,))
    if not isinstance(entrees, EntreesFiscalIS):
        raise ErreurEntreesFiscal(f"entrees : un EntreesFiscalIS est attendu, reçu {type(entrees).__name__}")
    e = entrees.entrees
    actives = set(e.variantes_actives)
    somme = VARIANTE_ARRONDI_SOMME in actives
    alternatives = frozenset(actives & set(VARIANTES_FISCAL))
    resultats = {}

    def resultat(avec_somme):
        if avec_somme not in resultats:
            sans = tuple(v for v in e.variantes_actives if v != VARIANTE_ARRONDI_SOMME)
            voulu = replace(e, variantes_actives=sans + ((VARIANTE_ARRONDI_SOMME,) if avec_somme else ()))
            resultats[avec_somme] = calculer_resultat(tables, voulu)
        return resultats[avec_somme]

    def evaluer(avec_somme, variantes):
        return _Evaluation(tables, entrees, resultat(avec_somme), avec_somme, variantes)

    principale = evaluer(somme, alternatives)
    defaut = principale if not somme and not alternatives else evaluer(False, frozenset())
    variantes, avertissements = {}, list(principale.avertissements)
    for identifiant in (VARIANTE_ARRONDI_SOMME,) + VARIANTES_FISCAL:
        active = identifiant in actives
        if identifiant == VARIANTE_ARRONDI_SOMME:
            seule = principale if somme and not alternatives else evaluer(True, frozenset())
        elif _disponible(identifiant, entrees):
            seule = principale if not somme and alternatives == {identifiant} else evaluer(False, frozenset({identifiant}))
        else:
            variantes[identifiant] = VarianteChiffree(identifiant, active, MappingProxyType({}), MappingProxyType({}))
            avertissements.append(f"variante {identifiant} non chiffrée : donnée non fournie")
            continue
        variantes[identifiant] = VarianteChiffree(identifiant, active, MappingProxyType(dict(seule.cases)),
                                                  MappingProxyType(_ecarts(defaut.cases, seule.cases)))
    controles = dict(principale.controles)
    controles['ecart-stock'] = _ecart_stock(defaut.cases, entrees)
    controles['arrondis'] = MappingProxyType({
        cle: c for form in FISCAL for cle, c in _controles_arrondis_de(
            form, tables, {k: v for k, v in principale.cases.items() if k[0] == form}).items()})
    return ResultatFiscal(cases=MappingProxyType(dict(principale.cases)), controles=MappingProxyType(controles),
                          variantes=MappingProxyType(variantes), avertissements=tuple(avertissements),
                          mode_arrondi=MODE_ARRONDI_SOMME if somme else MODE_ARRONDI_BRUT, resultat=resultat(somme))
