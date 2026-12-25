"""Documentation retirée de la version publique."""
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType
import re

from services.refus_metier import RefusMetier

from .moteur import (
    A_SERVIR, INCERTAIN, MODE_ARRONDI_IMPOSE, SERVI, VIDE, ZERO, ResultatCase, arrondir_euro, calculer, combiner,
    controles_arrondis,
)
from .table import DEGRES, Table

FORMULAIRES = ('2050', '2051', '2052', '2053', '2054', '2055', '2056', '2057', '2058-A', '2058-B', '2058-C', '2065')
BILAN = ('2050', '2051')

VARIANTE_455_EN_EA = '455-en-EA'
VARIANTE_ARRONDI_SOMME = 'arrondi-somme-des-cases'
VARIANTES_BILAN = (VARIANTE_455_EN_EA, VARIANTE_ARRONDI_SOMME)
VARIANTES_CONNUES = VARIANTES_BILAN + ('stock-recalcule', 'tf-avec-reprise', 'tf-suit-la-comptabilite', 'taux-is-15',
                                       'taux-is-25', 'crl-provisions-sans-tva', 'regime-simplifie')

MODE_ARRONDI_BRUT = 'arrondi_du_brut'
MODE_ARRONDI_SOMME = 'somme_des_cases_arrondies'
RESERVE_COMPLEMENTS = 'compléments saisis'

DEGRES_DU_PLUS_FAIBLE = ('incertain', 'a_verifier', 'probable', 'certain')

COMPTES_HORS_PLAN = {
    '1423': '148', '1424': '148', '1432': '148', '144': '148', '146': '148', '147': '148',
    '1513': '1518', '1517': '1518', '1519': '1518', '153': '1521', '154': '1522', '155': '1523', '156': '1524',
    '157': '1527', '1572': '1525', '158': '1527', '1582': '1527', '1675': '1682', '2188': '218', '28188': '2818',
    '443': '441', '479': '475', '514': '512', '5186': '5181', '54': '53', '6812': '6862', '791': '781',
    '796': '786', '797': '787', '4786': '4741', '4787': '4751', '675': '657', '775': '757', '777': '747',
}

DONT_NUL = {
    ('2050', 'CP'): ('CS', 'CU', 'BB', 'BD', 'BF', 'BH'),
    ('2051', 'B1'): ('DF',), ('2051', 'EJ'): ('DG',), ('2051', '1C'): ('DC',), ('2051', '1D'): ('DC',),
    ('2051', '1E'): ('DC',), ('2051', 'EF'): ('DF',),
}

COMPLEMENTS_SAISIE_PROBABLE = (('2050', 'RP-IMMO'), ('2050', 'RP-STOCKS'), ('2050', 'RP-CREANCES'), ('2051', '1B'))

PAIRES_NET = (
    ('AA', None), ('AB', 'AC'), ('CX', 'CQ'), ('AF', 'AG'), ('AH', 'AI'), ('AJ', 'AK'), ('AL', 'AM'), ('AN', 'AO'),
    ('AP', 'AQ'), ('AR', 'AS'), ('AT', 'AU'), ('AV', 'AW'), ('CS', 'CT'), ('CU', 'CV'), ('BB', 'BC'), ('BD', 'BE'),
    ('BF', 'BG'), ('BH', 'BI'), ('BJ', 'BK'), ('BL', 'BM'), ('BN', 'BO'), ('BP', 'BQ'), ('BR', 'BS'), ('BT', 'BU'),
    ('BV', 'BW'), ('BX', 'BY'), ('BZ', 'CA'), ('CB', 'CC'), ('CD', 'CE'), ('CF', 'CG'), ('CH', 'CI'), ('CJ', 'CK'),
    ('CW', None), ('CM', None), ('CN', None), ('CO', '1A'),
)

TOTAUX_EQUATION = (('2050', 'CO'), ('2050', '1A'), ('2051', 'EE'))
CASE_RESULTAT = ('2051', 'DI')
COMPTES_RESULTAT_AFFECTE = ('12',)
COMPTES_DE_GESTION = ('6', '7')
CASE_COMPTES_COURANTS = ('2051', 'R-455C')
CASE_CREANCES_ASSOCIES = ('2050', 'BZ')
COMPTES_COURANTS = '455'
CLASSES_COUVERTES = '1234567'
COMPTE_ACOMPTES_DIVIDENDES = '1209'

CASES_DETTES_2051 = ('DU', 'EH', 'R-455C', 'R-ASSOC-C', 'R-DVAUT', 'EI', 'D1', 'DW', 'DX', 'DY', 'DZ', 'EA')

_NUMERO = re.compile(r'[0-9]+')

class ErreurEntreesLiasse(ValueError):
    """Documentation retirée de la version publique."""

CAUSE_COMPLEMENT = 'complement'

SUITE_COMPLEMENT_BLOQUANT = ("le calcul de la liasse s'arrête là. Cette saisie ne s'efface pas depuis l'écran de la liasse ; la synthèse "
                             "fiscale de l'entité montre où en sont ses déclarations.")

class ErreurEntreesLiasseBailleur(ErreurEntreesLiasse, RefusMetier):
    """Documentation retirée de la version publique."""

    def __init__(self, message, cause=CAUSE_COMPLEMENT):
        super().__init__(message)
        self.cause = cause

def _controler_ecriture(rang, ecriture):
    """Documentation retirée de la version publique."""
    if not isinstance(ecriture, Mapping) or not ecriture:
        raise ErreurEntreesLiasse(f"écriture {rang + 1} : un dictionnaire {{compte: centimes}} non vide est attendu")
    copie = {}
    for cle, montant in ecriture.items():
        compte, aux = _compte_et_aux(cle)
        if not isinstance(compte, str) or not _NUMERO.fullmatch(compte):
            raise ErreurEntreesLiasse(f"écriture {rang + 1} : numéro de compte de chiffres seulement attendu, reçu {compte!r}")
        if aux is not None and (not isinstance(aux, str) or not aux):
            raise ErreurEntreesLiasse(f"écriture {rang + 1}, compte {compte} : auxiliaire texte non vide ou None attendu, reçu {aux!r}")
        if isinstance(montant, bool) or not isinstance(montant, int):
            raise ErreurEntreesLiasse(f"écriture {rang + 1}, compte {compte} : centimes entiers attendus, reçu {montant!r}")
        copie[cle] = montant
    ecart = sum(copie.values())
    if ecart != 0:
        raise ErreurEntreesLiasse(f"écriture {rang + 1} déséquilibrée : débits moins crédits = {ecart} centimes (zéro attendu)")
    return copie

def _compte_et_aux(cle):
    """Documentation retirée de la version publique."""
    if isinstance(cle, tuple):
        if len(cle) != 2:
            raise ErreurEntreesLiasse(f"écriture : (compte, auxiliaire) attendu, reçu {cle!r}")
        return cle[0], cle[1]
    return cle, None

def appliquer_ecritures(balance, ecritures):
    """Documentation retirée de la version publique."""
    sortie = [tuple(ligne) for ligne in balance]
    for rang, ecriture in enumerate(ecritures):
        for cle, montant in _controler_ecriture(rang, ecriture).items():
            compte, aux = _compte_et_aux(cle)
            if montant > 0:
                sortie.append((compte, aux, montant, 0))
            elif montant < 0:
                sortie.append((compte, aux, 0, -montant))
    return sortie

def comptes_sans_ventilation(balance, ecritures):
    """Documentation retirée de la version publique."""
    ecritures = [_controler_ecriture(rang, e) for rang, e in enumerate(ecritures)]
    tenus = {ligne[0] for ligne in balance if ligne[1]}
    sans = set()
    for ecriture in ecritures:
        for cle, montant in ecriture.items():
            compte, aux = _compte_et_aux(cle)
            if montant != 0 and aux:
                tenus.add(compte)
    for ecriture in ecritures:
        for cle, montant in ecriture.items():
            compte, aux = _compte_et_aux(cle)
            if montant != 0 and not aux and compte in tenus:
                sans.add(compte)
    return sorted(sans)

def _balance_gelee(nom, balance):
    if isinstance(balance, (str, bytes)) or not hasattr(balance, '__iter__'):
        raise ErreurEntreesLiasse(f"{nom} : une suite de (compte, compte_aux, débit, crédit) est attendue, reçu {balance!r}")
    try:
        lignes = tuple(tuple(ligne) for ligne in balance)
    except TypeError:
        raise ErreurEntreesLiasse(f"{nom} : chaque ligne est un (compte, compte_aux, débit, crédit)") from None
    for rang, ligne in enumerate(lignes, start=1):
        _controler_ligne_de_balance(nom, rang, ligne)
    return lignes

def _controler_ligne_de_balance(nom, rang, ligne):
    """Documentation retirée de la version publique."""
    if len(ligne) != 4:
        raise ErreurEntreesLiasse(f"{nom}, ligne {rang} : (compte, compte_aux, débit, crédit) attendu, reçu {ligne!r}")
    compte, aux, debit, credit = ligne
    if not isinstance(compte, str) or not _NUMERO.fullmatch(compte):
        raise ErreurEntreesLiasse(f"{nom}, ligne {rang} : numéro de compte fait de chiffres seulement attendu, reçu {compte!r}")
    if aux is not None and not isinstance(aux, str):
        raise ErreurEntreesLiasse(f"{nom}, ligne {rang} : compte auxiliaire texte ou None attendu, reçu {aux!r}")
    for etiquette, montant in (('débit', debit), ('crédit', credit)):
        if isinstance(montant, bool) or not isinstance(montant, int) or montant < 0:
            raise ErreurEntreesLiasse(f"{nom}, ligne {rang} : {etiquette} en centimes entiers positifs ou nuls attendu, "
                                      f"reçu {montant!r}")

def _controler_complements_saisis(complements):
    """Documentation retirée de la version publique."""
    sortie = {}
    for form, par_case in dict(complements or {}).items():
        if form not in FORMULAIRES:
            raise ErreurEntreesLiasseBailleur(
                f"Compléments enregistrés pour un formulaire que la liasse de l'IS ne connaît pas ({form}) : " + SUITE_COMPLEMENT_BLOQUANT)
        cases = {}
        for case, valeur in dict(par_case).items():
            if valeur is not None and (isinstance(valeur, bool) or not isinstance(valeur, int)):
                raise ErreurEntreesLiasse(f"complément {form} {case} : centimes entiers attendus (ou None = à servir), "
                                          f"reçu {valeur!r}")
            cases[case] = valeur
        sortie[form] = MappingProxyType(cases)
    return MappingProxyType(sortie)

@dataclass(frozen=True)
class EntreesLiasseIS:
    """Documentation retirée de la version publique."""
    balance_n: tuple
    balance_n_1: object = None
    ecritures_variante: tuple = ()
    complements: object = None
    variantes_actives: tuple = ()
    comptes_supprimes: tuple = ()
    associes_multiples: object = None
    balance_ouverture: object = None

    def __post_init__(self):
        object.__setattr__(self, 'balance_n', _balance_gelee('balance_n', self.balance_n))
        if self.balance_n_1 is not None:
            object.__setattr__(self, 'balance_n_1', _balance_gelee('balance_n_1', self.balance_n_1))
        if self.balance_ouverture is not None:
            object.__setattr__(self, 'balance_ouverture', _balance_gelee('balance_ouverture', self.balance_ouverture))
        if isinstance(self.ecritures_variante, (str, bytes, Mapping)):
            raise ErreurEntreesLiasse("ecritures_variante : une suite d'écritures est attendue")
        ecritures = tuple(MappingProxyType(_controler_ecriture(i, e)) for i, e in enumerate(self.ecritures_variante))
        object.__setattr__(self, 'ecritures_variante', ecritures)
        object.__setattr__(self, 'complements', _controler_complements_saisis(self.complements))
        if isinstance(self.variantes_actives, str):
            raise ErreurEntreesLiasse("variantes_actives : une suite d'identifiants est attendue")
        inconnues = sorted(set(self.variantes_actives) - set(VARIANTES_CONNUES))
        if inconnues:
            raise ErreurEntreesLiasse(f"variante inconnue : {', '.join(map(str, inconnues))}")
        object.__setattr__(self, 'variantes_actives', tuple(sorted(set(self.variantes_actives))))
        if isinstance(self.comptes_supprimes, str) or not all(isinstance(p, str) and _NUMERO.fullmatch(p)
                                                              for p in self.comptes_supprimes):
            raise ErreurEntreesLiasse(f"comptes_supprimes : préfixes de comptes (chiffres) attendus, reçu "
                                      f"{self.comptes_supprimes!r}")
        object.__setattr__(self, 'comptes_supprimes', tuple(self.comptes_supprimes))
        if self.associes_multiples is not None and not isinstance(self.associes_multiples, bool):
            raise ErreurEntreesLiasse(f"associes_multiples : booléen ou None attendu, reçu {self.associes_multiples!r}")

def balance_de_debut(entrees):
    """Documentation retirée de la version publique."""
    if entrees.balance_n_1 is not None:
        return entrees.balance_n_1
    if entrees.balance_ouverture:
        return entrees.balance_ouverture
    return None

def debut_depuis_ouverture(entrees):
    """Documentation retirée de la version publique."""
    return entrees.balance_n_1 is None and bool(entrees.balance_ouverture)

@dataclass(frozen=True)
class CaseLiasse:
    """Documentation retirée de la version publique."""
    form: str
    resultat: ResultatCase
    degre: str
    reserves: tuple = ()

    @property
    def case(self):
        return self.resultat.case

    @property
    def colonne(self):
        return self.resultat.colonne

    @property
    def etat(self):
        return self.resultat.etat

    @property
    def valeur_euros(self):
        return self.resultat.valeur_euros

    @property
    def valeur_centimes(self):
        return self.resultat.valeur_centimes

    @property
    def avertissements(self):
        return self.resultat.avertissements

    def en_dict(self):
        sortie = self.resultat.en_dict()
        sortie.update({'form': self.form, 'degre_montre': self.degre, 'reserves': list(self.reserves)})
        return sortie

@dataclass(frozen=True)
class VarianteChiffree:
    """Documentation retirée de la version publique."""
    identifiant: str
    active: bool
    cases: object
    ecarts: object

@dataclass(frozen=True)
class ResultatBilan:
    """Documentation retirée de la version publique."""
    cases: object
    nets: object
    controles: object
    variantes: object
    avertissements: tuple
    mode_arrondi: str
    nets_etats: object = field(default_factory=lambda: MappingProxyType({}))

class ValeurNette(int):
    """Documentation retirée de la version publique."""

    def __new__(cls, euros, etat, degre):
        objet = super().__new__(cls, euros)
        objet.etat, objet.degre = etat, degre
        return objet

    def __getnewargs__(self):
        return int(self), self.etat, self.degre

def degre_montre(composantes):
    """Documentation retirée de la version publique."""
    composantes = list(composantes)
    if not composantes:
        raise ValueError("degre_montre : au moins une composante est attendue")
    for degre, _ in composantes:
        if degre not in DEGRES:
            raise ValueError(f"degré inconnu « {degre} »")
    degre = min((d for d, _ in composantes), key=DEGRES_DU_PLUS_FAIBLE.index)
    reserves = []
    for _, r in composantes:
        for reserve in r:
            if reserve not in reserves:
                reserves.append(reserve)
    return degre, tuple(reserves)

CLASSEMENTS_PROBABLES = (
    (('2051', 'R-455C'), ('2051', 'EA')),
    (('2051', 'R-ASSOC-C'), ('2051', 'EA')),
    (('2051', 'EA'), ('2051', 'DW')),
    (('2051', 'DU'), ('2051', 'R-DVAUT')),
    (('2051', 'DG'), ('2051', 'DF')),
    (('2052', 'FO'), ('2053', 'HD')),
)

def _coefficients_de_base(tables, feuilles, form, case, colonne, signe, coefs, formules):
    """Documentation retirée de la version publique."""
    if (case, colonne) in feuilles[form]:
        coefs[(form, case)] = coefs.get((form, case), 0) + signe
        return
    ligne = tables[form].ligne(case, colonne)
    if ligne.mode != 'formule':
        coefs[(form, case)] = coefs.get((form, case), 0) + signe
        return
    formules.append(ligne.degre)
    for s, code in ligne.termes:
        _coefficients_de_base(tables, feuilles, form, code, colonne, signe * s, coefs, formules)

def _cases_exemptees(coefs):
    """Documentation retirée de la version publique."""
    exemptees = set()
    for retenue, alternative in CLASSEMENTS_PROBABLES:
        cr, ca = coefs.get(retenue, 0), coefs.get(alternative, 0)
        if cr == 0 or cr != ca:
            continue
        if cr < 0:
            continue
        exemptees.add(retenue)
    return exemptees

def _degre_par_cases_de_base(tables, feuilles, coefs, formules, degre_propre='certain'):
    """Documentation retirée de la version publique."""
    exemptees = _cases_exemptees(coefs)
    composantes = [(degre_propre, ())] + [(d, ()) for d in formules]
    for (form, case), _ in coefs.items():
        ligne = tables[form].ligne(case, 'N')
        degre, reserves = feuilles[form][(case, 'N')][1:] if (case, 'N') in feuilles[form] else (ligne.degre, ())
        if degre == 'probable' and (form, case) in exemptees:
            degre = 'certain'
        composantes.append((degre, reserves))
    return degre_montre(composantes)[0]

def _degre_total_exempte(tables, feuilles, form, case):
    """Documentation retirée de la version publique."""
    coefs, formules = {}, []
    _coefficients_de_base(tables, feuilles, form, case, 'N', 1, coefs, formules)
    return _degre_par_cases_de_base(tables, feuilles, coefs, formules)

def totaux_du_brut(table, resultats):
    """Documentation retirée de la version publique."""
    memo = {}

    def exact(cle):
        ligne = table.ligne(*cle)
        if ligne.mode != 'formule':
            r = resultats[cle]
            return 0 if r.etat == VIDE else r.valeur_centimes
        if cle not in memo:
            total = 0
            for signe, code in ligne.termes:
                v = exact((code, ligne.colonne))
                if v is None:
                    total = None
                    break
                total += signe * v
            memo[cle] = total
        return memo[cle]

    return {(l.case, l.colonne): exact((l.case, l.colonne)) for l in table.lignes if l.mode == 'formule'}

def _etat_pour(euros, degre):
    """Documentation retirée de la version publique."""
    if degre in ('incertain', 'a_verifier'):
        return INCERTAIN
    return ZERO if euros == 0 else SERVI

def _formule_exacte(ligne, termes, exact, somme_des_cases):
    """Documentation retirée de la version publique."""
    base = combiner([r for _, r in termes], [s for s, _ in termes], case=ligne.case, colonne=ligne.colonne,
                    libelle=ligne.libelle, regle=ligne.regle, degre=ligne.degre, variante=ligne.variante or None)
    if somme_des_cases or base.valeur_euros is None or exact is None:
        return base
    euros = arrondir_euro(exact)

    if base.etat == INCERTAIN:
        etat = INCERTAIN
    else:
        etat = SERVI if exact != 0 or any(r.etat == SERVI for _, r in termes) else ZERO
    return replace(base, valeur_euros=euros, valeur_centimes=exact, etat=etat,
                   arrondi={'mode': MODE_ARRONDI_BRUT, 'ecart_centimes': euros * 100 - exact})

def _soldes(balance):
    """Documentation retirée de la version publique."""
    soldes = {}
    for compte, aux, debit, credit in balance:
        cle = (compte, aux or None)
        soldes[cle] = soldes.get(cle, 0) + debit - credit
    return soldes

def _nom(compte, aux):
    return compte + (f'/{aux}' if aux else '')

def _racine(compte):
    """Documentation retirée de la version publique."""
    racine = compte.rstrip('0')
    return racine if len(racine) >= 3 else compte[:3]

def _dans_la_ligne(ligne, compte):
    """Documentation retirée de la version publique."""
    return compte.startswith(ligne.comptes_inclus) and not (ligne.comptes_exclus and compte.startswith(ligne.comptes_exclus))

def _prend(ligne, compte, solde):
    """Documentation retirée de la version publique."""
    if not _dans_la_ligne(ligne, compte):
        return False
    if ligne.sens == 'solde-debiteur':
        return solde > 0
    if ligne.sens == 'solde-crediteur':
        return solde < 0
    return True

def _hors_plan_de_la_ligne(res, hors_plan):
    """Documentation retirée de la version publique."""
    par_compte = {}
    for compte, aux, montant in res.comptes_sources:
        par_compte[(compte, aux)] = par_compte.get((compte, aux), 0) + montant
    sortie = []
    for (compte, aux), montant in par_compte.items():
        anciens = [p for p in hors_plan if compte.startswith(p)]
        if montant != 0 and anciens:
            prefixe = max(anciens, key=len)
            sortie.append((compte, aux, prefixe, hors_plan[prefixe]))
    return sortie

def _motif_hors_plan(compte, aux, remplacant):
    if remplacant:
        quand = f"numérotation antérieure au plan comptable en vigueur (remplacé par {remplacant})"
    else:
        quand = "numéro supprimé par le règlement de l'ANC (aucun remplaçant)"
    return f"compte {_nom(compte, aux)} : {quand} : classement à vérifier"

def _motifs_de_doute(ligne, res, hors_plan, ambigus, racines):
    """Documentation retirée de la version publique."""
    motifs = [_motif_hors_plan(c, a, r) for c, a, _, r in _hors_plan_de_la_ligne(res, hors_plan)]
    for compte in ambigus:
        if _dans_la_ligne(ligne, compte):
            motifs.append(f"compte {compte} : écriture de variante sans compte auxiliaire alors que la balance le tient par "
                          "auxiliaire : ventilation non inventée, case à préciser")
    for nom, racine in racines:
        if any(p.startswith(racine) for p in ligne.comptes_inclus):
            motifs.append(f"compte {nom} : compte tenu à la racine, case à préciser")
    return list(dict.fromkeys(motifs))

def _signaler(avertissements, motifs):
    """Documentation retirée de la version publique."""
    for motif in motifs:
        if motif not in avertissements:
            avertissements.append(motif)

def _etat_au_centime(res):
    """Documentation retirée de la version publique."""
    return SERVI if res.etat == ZERO and res.valeur_centimes not in (0, None) else res.etat

def _dont_nul(form, ligne, res, brut, complements_form, meres=None, etats_meres=None):
    """Documentation retirée de la version publique."""
    meres = DONT_NUL[(form, ligne.case)] if meres is None else meres
    centimes = complements_form.get(ligne.case)
    zero = all(_etat_au_centime(brut[(m, ligne.colonne)]) == ZERO for m in meres) if etats_meres is None else \
        all(e == ZERO for e in etats_meres)
    if zero:
        avis = [f"dont nul : toutes les cases mères ({', '.join(meres)}) sont à zéro (DONT-NUL)"]
        if centimes is not None:
            avis.append("complément saisi ignoré : la case mère est à zéro, la part « dont » ne peut pas la dépasser")
        return replace(res, etat=ZERO, valeur_euros=0, valeur_centimes=0, avertissements=tuple(avis),
                       arrondi={'mode': MODE_ARRONDI_IMPOSE, 'ecart_centimes': 0}), False
    if centimes is None:
        return replace(res, avertissements=(f"case à renseigner : une case mère ({', '.join(meres)}) est non nulle, la part « dont » "
                                             "est à saisir (DONT-NUL), jamais 0",)), False
    euros = arrondir_euro(centimes)
    return replace(res, etat=_etat_pour(euros, ligne.degre), valeur_euros=euros, valeur_centimes=centimes,
                   avertissements=(f"part « dont » saisie, case mère non nulle ({', '.join(meres)}) (DONT-NUL)",),
                   arrondi={'mode': MODE_ARRONDI_IMPOSE, 'ecart_centimes': euros * 100 - centimes}), True

def _marquer_incertain(res, *motifs):
    return replace(res, etat=INCERTAIN, avertissements=res.avertissements + tuple(motifs))

def _part_anormale(form, ligne, res, meres):
    """Documentation retirée de la version publique."""
    centimes = res.valeur_centimes
    if centimes is None:
        return None
    if centimes < 0:
        return f"case {form} {ligne.case} : montant négatif : à reclasser"
    valeurs = [r.valeur_centimes for _, r in meres]
    if valeurs and None not in valeurs and not any(r.etat == INCERTAIN for _, r in meres) and centimes > sum(valeurs):
        return (f"case {form} {ligne.case} : part supérieure au total ({', '.join(n for n, _ in meres)} : {_eur(sum(valeurs))}) "
                ": à reclasser")
    return None

def _degre_feuille(form, ligne, res, saisi, impose):
    if impose:
        return 'incertain', ()
    reserves = (RESERVE_COMPLEMENTS,) if saisi else ()
    if saisi and (form, ligne.case) in COMPLEMENTS_SAISIE_PROBABLE:
        return 'probable', reserves
    if not saisi and res.valeur_centimes == 0:
        return 'certain', reserves
    return ligne.degre, reserves

def _feuilles(form, table, brut, complements_form, hors_plan, soldes, entrees, avertissements, ambigus=(), racines=(),
              dont_nul=None, mere=None, parts=None):
    """Documentation retirée de la version publique."""
    sortie = {}

    def lire(f, m):
        if f == form:
            return sortie[(m, 'N')] if (m, 'N') in sortie else (brut[(m, 'N')], 'certain', ())
        return mere(f, m)

    for ligne in table.lignes:
        if ligne.mode == 'formule':
            continue
        cle = (ligne.case, ligne.colonne)
        res, saisi, impose, de_la_mere = brut[cle], False, False, None
        if dont_nul is not None and (form, ligne.case) in dont_nul:
            meres = dont_nul[(form, ligne.case)]
            lues = [lire(f, m) for f, m in meres]
            res, saisi = _dont_nul(form, ligne, res, brut, complements_form, [m for _, m in meres], [t[0].etat for t in lues])
            if saisi:
                motif = _part_anormale(form, ligne, res, [(m, t[0]) for (_, m), t in zip(meres, lues)])
                if motif:
                    res, impose = _marquer_incertain(res, motif), True
                    _signaler(avertissements, [motif])
        elif dont_nul is None and (form, ligne.case) in DONT_NUL:
            res, saisi = _dont_nul(form, ligne, res, brut, complements_form)
            if saisi:
                meres = DONT_NUL[(form, ligne.case)]
                motif = _part_anormale(form, ligne, res, [(m, lire(form, m)[0]) for m in meres])
                if motif:
                    res, impose = _marquer_incertain(res, motif), True
                    _signaler(avertissements, [motif])
        elif ligne.mode == 'complement':
            saisi = res.etat != A_SERVIR
            if parts is not None and (form, ligne.case) in parts:
                meres = parts[(form, ligne.case)]
                lues = [lire(f, m) for f, m in meres]
                if saisi:
                    motif = _part_anormale(form, ligne, res, [(m, t[0]) for (_, m), t in zip(meres, lues)])
                    if motif:
                        res, impose = _marquer_incertain(res, motif), True
                        _signaler(avertissements, [motif])
                elif all(t[0].etat == ZERO for t in lues):
                    res = replace(res, etat=ZERO, valeur_euros=0, valeur_centimes=0,
                                  avertissements=(f"part nulle : la case mère ({', '.join(m for _, m in meres)}) est à zéro",),
                                  arrondi={'mode': MODE_ARRONDI_IMPOSE, 'ecart_centimes': 0})
                    de_la_mere = degre_montre([(t[1], t[2]) for t in lues])
        elif ligne.mode == 'comptes':
            motifs = _motifs_de_doute(ligne, res, hors_plan, ambigus, racines)
            if res.valeur_centimes is not None and res.valeur_centimes < 0 and (
                    form == '2050' or (form == '2051' and ligne.case in CASES_DETTES_2051)):
                motifs.append(f"case {form} {ligne.case} : montant négatif : à reclasser")
            if motifs:
                res, impose = _marquer_incertain(res, *motifs), True
                _signaler(avertissements, motifs)
        if (form, ligne.case) == CASE_RESULTAT:
            double = _double_compte(soldes)
            if double:
                res, impose = _marquer_incertain(res, double), True
                _signaler(avertissements, [double])
            acomptes = sorted(_nom(c, a) for (c, a), v in soldes.items() if c.startswith(COMPTE_ACOMPTES_DIVIDENDES) and v != 0)
            if acomptes:
                avis = [f"compte {nom} : acomptes sur dividendes : à vérifier" for nom in acomptes]
                res = replace(res, avertissements=res.avertissements + tuple(avis))
                _signaler(avertissements, avis)
        if (form, ligne.case) == CASE_COMPTES_COURANTS:
            associes, debiteurs = _avertissements_comptes_courants(soldes, entrees.associes_multiples)
            if associes or debiteurs:
                res = replace(res, avertissements=res.avertissements + tuple(associes + debiteurs))
                _signaler(avertissements, associes + debiteurs)
        if (form, ligne.case) == CASE_CREANCES_ASSOCIES:
            debiteurs = _avertissements_comptes_courants(soldes, entrees.associes_multiples)[1]
            if debiteurs:
                res = replace(res, avertissements=res.avertissements + tuple(debiteurs))
                _signaler(avertissements, debiteurs)
        degre, reserves = _degre_feuille(form, ligne, res, saisi, impose)
        if de_la_mere is not None:
            degre, reserves = de_la_mere
        sortie[cle] = (res, degre, reserves)
    return sortie

def _double_compte(soldes):
    """Documentation retirée de la version publique."""
    s12 = sum(v for (c, _), v in soldes.items() if c.startswith(COMPTES_RESULTAT_AFFECTE))
    s67 = sum(v for (c, _), v in soldes.items() if c.startswith(COMPTES_DE_GESTION))
    if s12 != 0 and s67 != 0:
        return "résultat de l'exercice affecté et comptes de gestion non soldés : double compte possible (DI-DOUBLE)"
    return None

def _avertissements_comptes_courants(soldes, associes_multiples):
    """Documentation retirée de la version publique."""
    couples = {k: v for k, v in soldes.items() if k[0].startswith(COMPTES_COURANTS) and v != 0}
    associes, debiteurs_avis = [], []
    if associes_multiples is True and len(couples) == 1 and next(iter(couples))[1] is None:
        associes.append("un seul compte courant 455 sans compte auxiliaire alors que la société a plusieurs associés : comptes "
                        "courants peut-être déjà compensés dans la balance (455-AVERT)")
    debiteurs = sorted(c for (c, _), v in couples.items() if v > 0)
    if debiteurs:
        debiteurs_avis.append(f"avance à un associé (compte {', '.join(debiteurs)} débiteur) : 2065-bis ligne d (CGI 111 a), non "
                              "produite (R-4-2059)")
    return associes, debiteurs_avis

def _feuilles_du_total(tables, form, case, vues, lignes):
    ligne = tables[form].ligne(case, 'N')
    if ligne.mode == 'formule':
        for _, code in ligne.termes:
            _feuilles_du_total(tables, form, code, vues, lignes)
    elif (form, case) not in vues:
        vues.add((form, case))
        lignes.append(ligne)

def _couverture(tables, soldes):
    """Documentation retirée de la version publique."""
    vues, lignes = set(), []
    for form, case in TOTAUX_EQUATION:
        _feuilles_du_total(tables, form, case, vues, lignes)
    fautes = []
    for (compte, aux), solde in soldes.items():
        if solde == 0 or compte[0] not in CLASSES_COUVERTES:
            continue
        nombre = sum(1 for l in lignes if _prend(l, compte, solde))
        if nombre != 1:
            fautes.append((compte, aux, nombre))
    return fautes

def _complements_du_formulaire(form, table, complements, dont_nul=DONT_NUL):
    """Documentation retirée de la version publique."""
    pour_moteur, pour_dont_nul = {}, {}
    for case, valeur in complements.items():
        if (case, 'N') in table and table.ligne(case, 'N').mode == 'complement':
            pour_moteur[case] = valeur
        elif (form, case) in dont_nul:
            pour_dont_nul[case] = valeur
        else:
            raise ErreurEntreesLiasseBailleur(
                f"Complément enregistré pour la case {case} du formulaire {form} : pour ce millésime de la liasse, cette case n'est plus un "
                "complément, et " + SUITE_COMPLEMENT_BLOQUANT)
    return pour_moteur, pour_dont_nul

def _resoudre_triplets(table, feuilles, exacts, somme_des_cases, form=None):
    """Documentation retirée de la version publique."""
    memo = dict(feuilles)

    def triplet(cle):
        if cle not in memo:
            ligne = table.ligne(*cle)
            termes = [(s, triplet((code, ligne.colonne))) for s, code in ligne.termes]
            res = _formule_exacte(ligne, [(s, t[0]) for s, t in termes], exacts[cle], somme_des_cases)
            degre, reserves = degre_montre([(ligne.degre, ())] + [(t[1], t[2]) for _, t in termes])
            memo[cle] = (res, degre, reserves)
        return memo[cle]

    sortie = {}
    for l in table.lignes:
        res, degre, reserves = triplet((l.case, l.colonne))
        if form is not None and l.colonne == 'N' and l.mode == 'formule' and (l.case, 'N') not in feuilles:

            degre = _degre_total_exempte({form: table}, {form: feuilles}, form, l.case)
        sortie[(l.case, l.colonne)] = (res, degre, reserves)
    return sortie

class _Evaluation:
    """Documentation retirée de la version publique."""

    def __init__(self, tables, entrees, somme_des_cases):
        self.avertissements = []
        self.somme_des_cases = somme_des_cases
        balance = appliquer_ecritures(entrees.balance_n, entrees.ecritures_variante)
        hors_plan = dict(COMPTES_HORS_PLAN)
        for prefixe in entrees.comptes_supprimes:
            hors_plan.setdefault(prefixe, None)
        self.soldes = _soldes(balance)
        self.hors_couverture = _couverture(tables, self.soldes)
        ambigus = comptes_sans_ventilation(entrees.balance_n, entrees.ecritures_variante)
        racines = sorted({(_nom(compte, aux), _racine(compte)) for compte, aux, nombre in self.hors_couverture
                         if nombre == 0})
        feuilles = {}
        for form in BILAN:
            table = tables[form]
            moteur_c, dont_nul_c = _complements_du_formulaire(form, table, entrees.complements.get(form, {}))
            brut = calculer(table, balance, entrees.balance_n_1, (), moteur_c)
            feuilles[form] = _feuilles(form, table, brut, dont_nul_c, hors_plan, self.soldes, entrees, self.avertissements,
                                       ambigus, racines)
        self.tables = tables
        self.feuilles_brutes = {f: {k: v[0] for k, v in feuilles[f].items()} for f in BILAN}
        self.exacts = {f: totaux_du_brut(tables[f], self.feuilles_brutes[f]) for f in BILAN}
        self.cases = {}
        for form in BILAN:
            self._resoudre_formulaire(form, feuilles[form])
        self._controler_equation_et_couverture()

    def _resoudre_formulaire(self, form, feuilles):
        for cle, triplet in _resoudre_triplets(self.tables[form], feuilles, self.exacts[form], self.somme_des_cases, form).items():
            self.cases[(form, *cle)] = triplet

    def _controler_equation_et_couverture(self):
        co, un_a, ee = (self.exacts[f][(c, 'N')] for f, c in TOTAUX_EQUATION)
        self.ecart_equation = None if None in (co, un_a, ee) else co - un_a - ee
        motifs = []
        if self.ecart_equation:
            motifs.append(f"actif net moins passif : écart de {self.ecart_equation} centimes (C-EQ)")
        for compte, aux, nombre in self.hors_couverture:
            nom = compte + (f'/{aux}' if aux else '')
            motifs.append(f"compte {nom} : {'aucune case ne le prend' if nombre == 0 else f'pris {nombre} fois'} par les tableaux "
                          "2050 et 2051 (C-COUV)")
        if not motifs:
            return
        self.avertissements.extend(motifs)
        for form, case in TOTAUX_EQUATION:
            res, _, reserves = self.cases[(form, case, 'N')]
            if res.etat != A_SERVIR:
                self.cases[(form, case, 'N')] = (_marquer_incertain(res, *motifs), 'incertain', reserves)

def _paquet(evaluation):
    cases = {k: CaseLiasse(k[0], res, degre, reserves) for k, (res, degre, reserves) in evaluation.cases.items()}
    return cases

def _nets(cases):
    """Documentation retirée de la version publique."""
    nets, etats, motifs = {}, {}, []
    for brut, amort in PAIRES_NET:
        b = cases[('2050', brut, 'N')]
        a = cases[('2050', amort, 'N')] if amort else None
        composantes = [b] if a is None else [b, a]
        degre = degre_montre([(c.degre, c.reserves) for c in composantes])[0]
        sans_valeur = b.valeur_centimes is None or (a is not None and a.valeur_centimes is None and a.etat != VIDE)
        incertain = any(c.etat == INCERTAIN for c in composantes)
        if sans_valeur:
            nets[brut] = None
            etats[brut] = (INCERTAIN if incertain else A_SERVIR, degre)
            continue
        retrait = 0 if a is None or a.valeur_centimes is None else a.valeur_centimes
        exact = b.valeur_centimes - retrait
        if incertain:
            etat = INCERTAIN
        elif exact < 0:
            etat, degre = INCERTAIN, 'incertain'
            motifs.append(f"case 2050 {brut} (colonne nette) : montant négatif : à reclasser")
        else:
            etat = SERVI if exact != 0 or any(c.etat == SERVI for c in composantes) else ZERO
        nets[brut] = ValeurNette(arrondir_euro(exact), etat, degre)
        etats[brut] = (etat, degre)
    return nets, etats, motifs

def _controles_arrondis(tables, cases, formulaires=BILAN):
    sortie = {}
    for form in formulaires:
        resultats = {(k[1], k[2]): c.resultat for k, c in cases.items() if k[0] == form}
        groupes = {l.case: [code for _, code in l.termes] for l in tables[form].lignes
                   if l.mode == 'formule' and len(l.termes) > 1 and all(s == 1 for s, _ in l.termes)}
        for case, controle in controles_arrondis(resultats, groupes).items():
            sortie[(form, case)] = controle
    return MappingProxyType(sortie)

def _recomposer(modele, termes, somme_des_cases, degre_propre='certain'):
    """Documentation retirée de la version publique."""
    ligne_fictive = _LigneModele(modele.resultat)
    res = [(s, c.resultat) for s, c in termes]
    exact = None if any(c.valeur_centimes is None and c.etat != VIDE for _, c in termes) else \
        sum(s * (c.valeur_centimes or 0) for s, c in termes)
    nouveau = _formule_exacte(ligne_fictive, res, exact, somme_des_cases)
    degre, reserves = degre_montre([(degre_propre, ())] + [(c.degre, c.reserves) for _, c in termes])
    return CaseLiasse(modele.form, nouveau, degre, reserves)

class _LigneModele:
    """Documentation retirée de la version publique."""

    def __init__(self, resultat):
        self.case, self.colonne, self.libelle = resultat.case, resultat.colonne, resultat.libelle
        self.regle, self.degre, self.variante = resultat.regle, 'certain', resultat.variante

def variante_455_en_ea(resultat):
    """Documentation retirée de la version publique."""
    c = resultat.cases
    somme = resultat.mode_arrondi == MODE_ARRONDI_SOMME
    dv = _recomposer(c[('2051', 'DV', 'N')], [(1, c[('2051', 'R-DVAUT', 'N')])], somme)
    ea = _recomposer(c[('2051', 'EA', 'N')], [(1, c[('2051', 'EA', 'N')]), (1, c[('2051', 'R-455C', 'N')]),
                                              (1, c[('2051', 'R-ASSOC-C', 'N')])], somme)
    return {('2051', 'DV', 'N'): dv, ('2051', 'EA', 'N'): ea}

def _ecarts(defaut, variante):
    """Documentation retirée de la version publique."""
    return {k: (defaut[k].valeur_euros, v.valeur_euros) for k, v in variante.items()
            if k in defaut and (defaut[k].valeur_euros, defaut[k].etat) != (v.valeur_euros, v.etat)}

def _controler_tables(tables, formulaires=BILAN):
    for form in formulaires:
        if not isinstance(tables, Mapping) or not isinstance(tables.get(form), Table):
            raise ErreurEntreesLiasse(f"tables : la table contrôlée du formulaire {form} est attendue")

def _resultat(tables, evaluation, variante_455):
    cases = _paquet(evaluation)
    mode = MODE_ARRONDI_SOMME if evaluation.somme_des_cases else MODE_ARRONDI_BRUT
    base = ResultatBilan(cases=MappingProxyType(cases), nets={}, controles={}, variantes={}, avertissements=(),
                         mode_arrondi=mode)
    if variante_455:
        cases = dict(cases)
        cases.update(variante_455_en_ea(base))
    nets, nets_etats, motifs_nets = _nets(cases)
    controles = MappingProxyType({
        'C-EQ': MappingProxyType({'ecart_centimes': evaluation.ecart_equation,
                                  'verifiable': evaluation.ecart_equation is not None}),
        'C-COUV': tuple(evaluation.hors_couverture),
        'arrondis': _controles_arrondis(tables, cases)})
    return cases, (nets, nets_etats), controles, mode, motifs_nets

def calculer_bilan(tables, entrees):
    """Documentation retirée de la version publique."""
    _controler_tables(tables)
    actives = set(entrees.variantes_actives)
    principale = _Evaluation(tables, entrees, VARIANTE_ARRONDI_SOMME in actives)
    defaut = principale if VARIANTE_ARRONDI_SOMME not in actives else _Evaluation(tables, entrees, False)
    cases, (nets, nets_etats), controles, mode, motifs_nets = _resultat(tables, principale, VARIANTE_455_EN_EA in actives)

    cases_defaut = _paquet(defaut)
    base_defaut = ResultatBilan(cases=MappingProxyType(cases_defaut), nets={}, controles={}, variantes={}, avertissements=(),
                                mode_arrondi=MODE_ARRONDI_BRUT)
    seule_455 = variante_455_en_ea(base_defaut)
    seule_somme = _paquet(_Evaluation(tables, entrees, True))
    variantes = MappingProxyType({
        VARIANTE_455_EN_EA: VarianteChiffree(VARIANTE_455_EN_EA, VARIANTE_455_EN_EA in actives, MappingProxyType(seule_455),
                                             MappingProxyType(_ecarts(cases_defaut, seule_455))),
        VARIANTE_ARRONDI_SOMME: VarianteChiffree(VARIANTE_ARRONDI_SOMME, VARIANTE_ARRONDI_SOMME in actives,
                                                 MappingProxyType(seule_somme),
                                                 MappingProxyType(_ecarts(cases_defaut, seule_somme)))})
    return ResultatBilan(cases=MappingProxyType(cases), nets=MappingProxyType(nets), controles=controles,
                         variantes=variantes, mode_arrondi=mode,
                         avertissements=tuple(principale.avertissements) + tuple(
                             m for m in motifs_nets if m not in principale.avertissements),
                         nets_etats=MappingProxyType(nets_etats))

RESULTAT = ('2052', '2053')

TOTAUX_INTER_TABLEAUX = (
    ('HL', (('2052', 'FR'), ('2052', 'GH'), ('2052', 'GP'), ('2053', 'HD'))),
    ('HM', (('2052', 'GF'), ('2052', 'GI'), ('2052', 'GU'), ('2053', 'HH'), ('2053', 'HJ'), ('2053', 'HK'))),
)
CASE_RESULTAT_2053 = ('2053', 'HN')

DONT_NUL_RESULTAT = {
    ('2053', 'HO'): (('2052', 'FQ'),), ('2053', '1G'): (('2052', 'FR'),), ('2053', '1H'): (('2052', 'GF'),),
    ('2053', '1J'): (('2052', 'GJ'), ('2052', 'GK'), ('2052', 'GL')), ('2053', '1K'): (('2052', 'GR'),),
    ('2053', 'RC'): (('2053', 'HH'),), ('2053', 'RD'): (('2053', 'HH'),), ('2053', 'A3'): (('2052', 'FQ'),),
    ('2053', 'A4'): (('2052', 'GE'),), ('2053', 'HS'): (('2050', 'AH'),),
}

PARTS_RESULTAT = {
    ('2052', 'FB'): (('2052', 'FC'),), ('2052', 'FE'): (('2052', 'FF'),), ('2052', 'FH'): (('2052', 'FI'),),
    ('2053', 'HY'): (('2052', 'FR'),),
}
CLASSES_DE_GESTION = '67'

CASES_RENVOI_DE_COMPTES = (('2053', 'HP'), ('2053', 'HQ'), ('2053', 'HX'))
COMPTE_CHARGES_DIVERSES = '658'
COMPTES_PENALITES = ('6581', '6582')
COMPTE_REPORT_EN_ARRIERE = '699'
CASE_AUTRES_CHARGES = ('2052', 'GE')
CASE_IMPOT_SUR_LES_BENEFICES = ('2053', 'HK')

def _eur(centimes):
    signe = '-' if centimes < 0 else ''
    euros, reste = divmod(abs(centimes), 100)
    return f"{signe}{euros:,}".replace(',', ' ') + f",{reste:02d} €"

def _comptes_non_nuls(soldes, prefixe, exclus=()):
    """Documentation retirée de la version publique."""
    par_compte = {}
    for (compte, _), v in soldes.items():
        if compte.startswith(prefixe) and not (exclus and compte.startswith(exclus)):
            par_compte[compte] = par_compte.get(compte, 0) + v
    return {c: v for c, v in sorted(par_compte.items()) if v != 0}

def avertissement_658(soldes):
    """Documentation retirée de la version publique."""
    comptes = _comptes_non_nuls(soldes, COMPTE_CHARGES_DIVERSES, COMPTES_PENALITES)
    if not comptes:
        return None
    detail = ', '.join(f"{c} ({_eur(v)})" for c, v in comptes.items())
    return ("658 non ventilé : vérifier l'absence de pénalités (WJ = 6582 seul, R-131) : compte " + detail + " (AVERT-658)")

def avertissement_699(soldes):
    """Documentation retirée de la version publique."""
    comptes = _comptes_non_nuls(soldes, COMPTE_REPORT_EN_ARRIERE)
    if not comptes:
        return None
    return ("produit de report en arrière : renseigner ZI de la 2058-A : compte " + ', '.join(f"{c} ({_eur(v)})"
            for c, v in comptes.items()) + " (AVERT-699)")

def _couverture_gestion(tables, soldes):
    """Documentation retirée de la version publique."""
    lignes = [l for form in RESULTAT for l in tables[form].lignes
              if l.mode == 'comptes' and (form, l.case) not in CASES_RENVOI_DE_COMPTES]
    fautes = []
    for (compte, aux), solde in soldes.items():
        if solde == 0 or compte[0] not in CLASSES_DE_GESTION:
            continue
        nombre = sum(1 for l in lignes if _prend(l, compte, solde))
        if nombre != 1:
            fautes.append((compte, aux, nombre))
    return fautes

def _dependants(table, code):
    """Documentation retirée de la version publique."""
    ensemble, sortie, change = {code}, [], True
    while change:
        change = False
        for ligne in table.lignes:
            if ligne.mode == 'formule' and ligne.case not in ensemble and any(c in ensemble for _, c in ligne.termes):
                ensemble.add(ligne.case)
                sortie.append(ligne.case)
                change = True
    return sortie

def _controles_arrondis_inter(cases):
    """Documentation retirée de la version publique."""
    resultats, groupes = {}, {}
    for code, meres in TOTAUX_INTER_TABLEAUX:
        for f, m in meres:
            resultats[(f"{f}/{m}", 'N')] = cases[(f, m, 'N')].resultat
        groupes[code] = [f"{f}/{m}" for f, m in meres]
    hm = cases[('2053', 'HM', 'N')].resultat
    resultats[('HL', 'N')] = cases[('2053', 'HL', 'N')].resultat
    resultats[('-HM', 'N')] = replace(hm, valeur_euros=None if hm.valeur_euros is None else -hm.valeur_euros,
                                      valeur_centimes=None if hm.valeur_centimes is None else -hm.valeur_centimes)
    groupes['HN'] = ['HL', '-HM']
    return {('2053', code): c for code, c in controles_arrondis(resultats, groupes).items()}

def _controler_tables_resultat(tables, bilan):
    _controler_tables(tables, RESULTAT)
    if bilan is not None and not isinstance(bilan, ResultatBilan):
        raise ErreurEntreesLiasse(f"bilan : un ResultatBilan est attendu, reçu {type(bilan).__name__}")

@dataclass(frozen=True)
class ResultatCompteResultat:
    """Documentation retirée de la version publique."""
    cases: object
    controles: object
    variantes: object
    avertissements: tuple
    mode_arrondi: str
    bilan: object

class _EvaluationResultat:
    """Documentation retirée de la version publique."""

    def __init__(self, tables, entrees, bilan, somme_des_cases):
        self.avertissements = []
        self.somme_des_cases = somme_des_cases
        balance = appliquer_ecritures(entrees.balance_n, entrees.ecritures_variante)
        hors_plan = dict(COMPTES_HORS_PLAN)
        for prefixe in entrees.comptes_supprimes:
            hors_plan.setdefault(prefixe, None)
        self.soldes = _soldes(balance)
        self.hors_couverture = _couverture_gestion(tables, self.soldes)
        ambigus = comptes_sans_ventilation(entrees.balance_n, entrees.ecritures_variante)
        racines = sorted({(_nom(compte, aux), _racine(compte)) for compte, aux, nombre in self.hors_couverture
                          if nombre == 0})
        self.tables = tables
        self.feuilles, self.exacts, self.triplets = {}, {}, {}
        for form in RESULTAT:
            table = tables[form]
            moteur_c, dont_nul_c = _complements_du_formulaire(form, table, entrees.complements.get(form, {}),
                                                              DONT_NUL_RESULTAT)
            brut = calculer(table, balance, entrees.balance_n_1, (), moteur_c)

            def mere(f, m, bilan=bilan):
                if f in self.triplets:
                    return self.triplets[f][(m, 'N')]
                c = bilan.cases[(f, m, 'N')]
                return (c.resultat, c.degre, c.reserves)

            feuilles = _feuilles(form, table, brut, dont_nul_c, hors_plan, self.soldes, entrees, self.avertissements, ambigus,
                                 racines, DONT_NUL_RESULTAT, mere, PARTS_RESULTAT)
            self._poser_avertissements(form, feuilles)
            self.feuilles[form] = feuilles
            self.exacts[form] = totaux_du_brut(table, {k: v[0] for k, v in feuilles.items()})
            self.triplets[form] = _resoudre_triplets(table, feuilles, self.exacts[form], somme_des_cases, form)

    def _poser_avertissements(self, form, feuilles):
        """Documentation retirée de la version publique."""
        for (f, case), avis in ((CASE_AUTRES_CHARGES, avertissement_658(self.soldes)),
                                (CASE_IMPOT_SUR_LES_BENEFICES, avertissement_699(self.soldes))):
            if f == form and avis:
                res, degre, reserves = feuilles[(case, 'N')]
                feuilles[(case, 'N')] = (replace(res, avertissements=res.avertissements + (avis,)), degre, reserves)
                _signaler(self.avertissements, [avis])

    def _exact(self, form, code):
        if (code, 'N') in self.exacts[form]:
            return self.exacts[form][(code, 'N')]
        res = self.feuilles[form][(code, 'N')][0]
        return 0 if res.etat == VIDE else res.valeur_centimes

    def _exact_inter(self, meres):
        valeurs = [self._exact(f, m) for f, m in meres]
        return None if any(v is None for v in valeurs) else sum(valeurs)

    def _degres_par_cases_de_base(self, cases):
        """Documentation retirée de la version publique."""
        par_total = {}
        for code, meres in TOTAUX_INTER_TABLEAUX:
            coefs, formules = {}, []
            for f, m in meres:
                _coefficients_de_base(self.tables, self.feuilles, f, m, 'N', 1, coefs, formules)
            par_total[code] = (coefs, formules)
        coefs_hn, formules_hn = dict(par_total['HL'][0]), list(par_total['HL'][1])
        for cle, coefficient in par_total['HM'][0].items():
            coefs_hn[cle] = coefs_hn.get(cle, 0) - coefficient
        formules_hn += par_total['HM'][1]
        par_total['HN'] = (coefs_hn, formules_hn)
        for code, (coefs, formules) in par_total.items():
            ancienne = cases[('2053', code, 'N')]
            degre = _degre_par_cases_de_base(self.tables, self.feuilles, coefs, formules)
            if degre != ancienne.degre:
                cases[('2053', code, 'N')] = replace(ancienne, degre=degre)

    def finaliser(self, bilan):
        """Documentation retirée de la version publique."""
        cases = {(form, *cle): CaseLiasse(form, *t) for form in RESULTAT for cle, t in self.triplets[form].items()}
        somme = self.somme_des_cases

        def case(form, code):
            return cases[(form, code, 'N')]

        for code, meres in TOTAUX_INTER_TABLEAUX:
            cases[('2053', code, 'N')] = _recomposer(case('2053', code), [(1, case(f, m)) for f, m in meres], somme)
        cases[('2053', 'HN', 'N')] = _recomposer(case('2053', 'HN'), [(1, case('2053', 'HL')), (-1, case('2053', 'HM'))], somme)
        self._degres_par_cases_de_base(cases)

        exacts = {code: self._exact_inter(meres) for code, meres in TOTAUX_INTER_TABLEAUX}
        hn = None if None in exacts.values() else exacts['HL'] - exacts['HM']
        di_case = bilan.cases[('2051', 'DI', 'N')]
        di = di_case.valeur_centimes
        ecart = None if hn is None or di is None else hn - di
        controle = MappingProxyType({'hn_centimes': hn, 'di_centimes': di, 'ecart_centimes': ecart,
                                     'verifiable': ecart is not None})
        if ecart:
            motif = (f"HN ({_eur(hn)}) et DI ({_eur(di)}) divergent de {_eur(abs(ecart))} : le résultat du compte de résultat "
                     "(2052-2053) n'est pas celui du bilan (2051) (INTER-TABLEAUX)")
            self.avertissements.append(motif)
            hn_case = case('2053', 'HN')
            if hn_case.etat != A_SERVIR:
                cases[('2053', 'HN', 'N')] = CaseLiasse('2053', _marquer_incertain(hn_case.resultat, motif), 'incertain',
                                                        hn_case.reserves)
            if di_case.etat != A_SERVIR:
                nouveaux = {('2051', 'DI', 'N'): CaseLiasse('2051', _marquer_incertain(di_case.resultat, motif), 'incertain',
                                                            di_case.reserves)}
                for code in _dependants(self.tables['2051'], 'DI'):
                    suivante = bilan.cases[('2051', code, 'N')]
                    if suivante.etat != A_SERVIR:
                        nouveaux[('2051', code, 'N')] = CaseLiasse('2051', _marquer_incertain(suivante.resultat, motif),
                                                                   'incertain', suivante.reserves)
                bilan = replace(bilan, cases=MappingProxyType({**bilan.cases, **nouveaux}),
                                avertissements=bilan.avertissements + (motif,))
        elif ecart == 0 and somme:
            hn_case = case('2053', 'HN')
            if None not in (hn_case.valeur_euros, di_case.valeur_euros) and hn_case.valeur_euros != di_case.valeur_euros:
                motif = (f"écart d'arrondi de {abs(hn_case.valeur_euros - di_case.valeur_euros)} € entre le résultat du compte "
                         "de résultat (HN) et celui du bilan (DI), dû à la variante d'arrondi")
                self.avertissements.append(motif)
                cases[('2053', 'HN', 'N')] = CaseLiasse('2053', replace(hn_case.resultat,
                                                        avertissements=hn_case.resultat.avertissements + (motif,)),
                                                        hn_case.degre, hn_case.reserves)
                nouveau = CaseLiasse('2051', replace(di_case.resultat, avertissements=di_case.resultat.avertissements + (motif,)),
                                     di_case.degre, di_case.reserves)
                bilan = replace(bilan, cases=MappingProxyType({**bilan.cases, ('2051', 'DI', 'N'): nouveau}),
                                avertissements=bilan.avertissements + (motif,))
        motifs = [f"compte {_nom(compte, aux)} : {'aucune case ne le prend' if nombre == 0 else f'pris {nombre} fois'} par les "
                  "tableaux 2052 et 2053 (C-COUV)" for compte, aux, nombre in self.hors_couverture]
        if motifs:
            self.avertissements.extend(motifs)
            for code in ('HL', 'HM', 'HN'):
                c = case('2053', code)
                if c.etat != A_SERVIR:
                    cases[('2053', code, 'N')] = CaseLiasse('2053', _marquer_incertain(c.resultat, *motifs), 'incertain',
                                                            c.reserves)
        return cases, bilan, controle

def calculer_resultat(tables, entrees, bilan=None):
    """Documentation retirée de la version publique."""
    _controler_tables_resultat(tables, bilan)
    if bilan is None:
        bilan = calculer_bilan(tables, entrees)
    somme = VARIANTE_ARRONDI_SOMME in set(entrees.variantes_actives)
    principale = _EvaluationResultat(tables, entrees, bilan, somme)
    cases, bilan_rendu, controle = principale.finaliser(bilan)
    defaut = _EvaluationResultat(tables, entrees, bilan, False).finaliser(bilan)[0] if somme else cases
    seule = _EvaluationResultat(tables, entrees, bilan, True).finaliser(bilan)[0] if not somme else cases
    variantes = MappingProxyType({VARIANTE_ARRONDI_SOMME: VarianteChiffree(
        VARIANTE_ARRONDI_SOMME, somme, MappingProxyType(seule), MappingProxyType(_ecarts(defaut, seule)))})
    controles = MappingProxyType({'HN-DI': controle, 'C-COUV-6-7': tuple(principale.hors_couverture),
                                  'arrondis': MappingProxyType({**_controles_arrondis(tables, cases, RESULTAT),
                                                                **_controles_arrondis_inter(cases)})})
    return ResultatCompteResultat(cases=MappingProxyType(cases), controles=controles, variantes=variantes,
                                  avertissements=tuple(principale.avertissements),
                                  mode_arrondi=MODE_ARRONDI_SOMME if somme else MODE_ARRONDI_BRUT, bilan=bilan_rendu)
