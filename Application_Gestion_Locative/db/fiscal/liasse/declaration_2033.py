"""Documentation retirée de la version publique."""
import re
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from services.refus_metier import RefusMetier

from .moteur import (
    A_SERVIR, INCERTAIN, MODE_ARRONDI_EURO, SERVI, VIDE, ZERO, ResultatCase, arrondir_euro, calculer, combiner,
    controles_arrondis,
)

NBSP = ' '
SEUIL_ARRONDI_CENTIMES = 100

COMPLEMENTS_ADMIS = ('316', '322', '324', '330', '342')
CASES_RETRAITEMENT = ('316', '318', '322', '324', '330', '342', '350')
NATURES_RETRAITEMENT = ('dotation', 'charge_afferente', 'charge_non_afferente', 'autre')
PORTEES = ('declaration', 'comptable')
OPTIONS = ('a', 'c')
COMPTES_CESSION = ('675', '775')
COMPTE_CREDIT_BAIL = '6125'
COMPTE_PENALITES = '658'
COMPTE_CORRECTION = '678'
COMPTE_DOTATION = '6811'
CASES_MARQUABLES = ('316', '318', '322', '324', '330', '342', '350')
CASES_BORNES = ('350', '352', '354', '370', '372')
COMPTES_ATTENTE = ('47', '58')

CASES_DEPENDANT_DU_RESULTAT = ('312', '314') + CASES_BORNES
TOTAUX_SANS_CASE = {('A', 'debit'): ('110',), ('A', 'credit'): ('180',),
                    ('B', '6'): ('264', '270', '310') + CASES_DEPENDANT_DU_RESULTAT,
                    ('B', '7'): ('232', '270', '310') + CASES_DEPENDANT_DU_RESULTAT}
ID_VARIANTE_NON_CLASSEES = 'NC-non-classees-non-afferentes'
ID_VARIANTE_CFE = 'CFE-hors-plafond'
QUESTION_OPTION = 81
QUESTION_DEFICITS = 23

DONT_NUL = {
    ('A', '131'): (('A', '132'),),
    ('A', '193'): (('A', '040'),),
    ('A', '195'): (('A', '156'), ('A', '173'), ('A', '175')),
    ('A', '197'): (('A', '068'), ('A', '072')),
    ('B', '209'): (('B', '210'),),
    ('B', '215'): (('B', '214'),),
    ('B', '217'): (('B', '218'),),
    ('B', '380'): (('B', '252'),),
    ('B', '255'): (('A', '010'),),
    ('B', '259'): (('B', '262'),),
    ('B', '260'): (('B', '262'),),
    ('B', '348'): (('B', '300'),),
}
for _case in ('986', '987', '989', '127', '138', '991', '181', '345', '344', '992', '993'):
    DONT_NUL[('B', _case)] = (('B', '342'),)

CASES_USUFRUIT = {
    'A': ('028', '030'),
    'B': ('254',),
    'C': ('430', '432', '434', '436', '520', '522', '524', '526'),
}
DEBITS_CADRE_I = tuple(str(n) for n in range(400, 490, 10))
LIGNES_AMORT = ((495, 497, 498, 499), (500, 502, 504, 506), (510, 512, 514, 516), (520, 522, 524, 526),
                (530, 532, 534, 536), (540, 542, 544, 546), (550, 552, 554, 556), (560, 562, 564, 566))
CADRE_III = ('578', '580', '582', '584', '586', '581', '587', '589', '579', '590', '583', '594', '595', '596', '585',
             '597', '599')
CLASSE_DE_CODE = {'AFF': 'afferente', 'NAFF': 'non_afferente', 'INC': 'incertaine', 'HORS': 'hors'}

CLASSE_EGAL, CLASSE_ARRONDI, CLASSE_A_EXPLIQUER, CLASSE_NON_COMPARABLE = (
    'egal', 'arrondi', 'a_expliquer', 'non_comparable')
CLASSES_ECART = (CLASSE_EGAL, CLASSE_ARRONDI, CLASSE_A_EXPLIQUER, CLASSE_NON_COMPARABLE)

_ISO = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')

class ErreurEntrees(ValueError):
    """Documentation retirée de la version publique."""

class ErreurEntreesBailleur(ErreurEntrees, RefusMetier):
    """Documentation retirée de la version publique."""

def _groupes(n):
    return f"{n:,}".replace(',', NBSP)

def eur(euros):
    """Documentation retirée de la version publique."""
    return f"{'-' if euros < 0 else ''}{_groupes(abs(euros))}{NBSP}€"

def eur_centimes(centimes):
    """Documentation retirée de la version publique."""
    signe = '-' if centimes < 0 else ''
    entier, reste = divmod(abs(centimes), 100)
    return f"{signe}{_groupes(entier)},{reste:02d}{NBSP}€"

def _entier(valeur, nom):
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        raise ErreurEntrees(f"{nom} : entier attendu, reçu {valeur!r}")
    return valeur

def _entier_ou_none(valeur, nom):
    return None if valeur is None else _entier(valeur, nom)

def _texte(valeur, nom):
    if not isinstance(valeur, str) or not valeur.strip():
        raise ErreurEntrees(f"{nom} : texte non vide attendu, reçu {valeur!r}")
    return valeur

def _numero_de_compte(compte, nom):
    if not isinstance(compte, str) or not compte or not all(c in '0123456789' for c in compte):
        raise ErreurEntrees(f"{nom} : numéro de compte fait de chiffres seulement attendu, reçu {compte!r}")
    return compte

LIBELLES_BALANCE = {'balance': 'balance', 'balance_ouverture': "balance d'ouverture"}

def _balance_valide(balance, nom):
    libelle = LIBELLES_BALANCE.get(nom, nom)
    lignes = []
    for l in balance:
        try:
            compte, aux, debit, credit = l
        except (TypeError, ValueError):
            raise ErreurEntrees(f"{nom} : (compte, compte_aux, débit, crédit) attendu, reçu {l!r}") from None
        _numero_de_compte(compte, nom)
        if aux is not None and not isinstance(aux, str):
            raise ErreurEntrees(f"{nom}, compte {compte} : compte auxiliaire texte ou None attendu, reçu {aux!r}")
        for etiquette, v in (('débit', debit), ('crédit', credit)):
            if _entier(v, f"{nom}, compte {compte} : {etiquette}") < 0:
                raise ErreurEntreesBailleur(
                    f"{libelle}, compte {compte} : {etiquette} négatif ({eur_centimes(v)}). Une balance ne porte jamais de montant négatif : "
                    "corrigez la ligne de ce compte dans le fichier de la balance, puis importez-la de nouveau.")
        lignes.append((compte, aux or None, debit, credit))
    total_debit, total_credit = sum(l[2] for l in lignes), sum(l[3] for l in lignes)
    if total_debit != total_credit:
        raise ErreurEntreesBailleur(
            f"{libelle} déséquilibrée : total des débits {eur_centimes(total_debit)}, total des crédits {eur_centimes(total_credit)}. "
            "Une balance importée doit être équilibrée : corrigez-la dans le fichier d'origine, puis importez-la de nouveau.")
    return tuple(lignes)

def _soldes(balance):
    """Documentation retirée de la version publique."""
    net = {}
    for compte, _, debit, credit in balance:
        net[compte] = net.get(compte, 0) + debit - credit
    return net

def _net(soldes, prefixes):
    prefixes = tuple(prefixes)
    return sum(v for k, v in soldes.items() if k.startswith(prefixes))

@dataclass(frozen=True)
class RetraitementFiscal:
    """Documentation retirée de la version publique."""
    id: str
    case: str
    montant: int
    nature: str
    regle: str
    degre: str
    motif: str

    def __post_init__(self):
        _texte(self.id, 'retraitement.id')
        if self.case not in CASES_RETRAITEMENT:
            raise ErreurEntrees(f"retraitement {self.id} : case {self.case!r} inconnue (attendu : "
                                f"{', '.join(CASES_RETRAITEMENT)})")
        _entier(self.montant, f"retraitement {self.id} : montant")
        if self.nature not in NATURES_RETRAITEMENT:
            raise ErreurEntrees(f"retraitement {self.id} : nature {self.nature!r} inconnue (attendu : "
                                f"{', '.join(NATURES_RETRAITEMENT)})")
        for nom, valeur in (('regle', self.regle), ('degre', self.degre), ('motif', self.motif)):
            _texte(valeur, f"retraitement {self.id} : {nom}")

def _complements_valides(complements, nom):
    sortie = {}
    for case, valeur in dict(complements or {}).items():
        if case not in COMPLEMENTS_ADMIS:
            raise ErreurEntrees(f"{nom} : case {case!r} inconnue (compléments admis : {', '.join(COMPLEMENTS_ADMIS)})")
        sortie[case] = _entier_ou_none(valeur, f"{nom}, case {case}")
    return sortie

def _ecritures_valides(ecritures, nom):
    lignes = []
    for e in ecritures:
        try:
            compte, delta = e
        except (TypeError, ValueError):
            raise ErreurEntrees(f"{nom} : (compte, delta net en centimes) attendu, reçu {e!r}") from None
        lignes.append((_numero_de_compte(compte, nom), _entier(delta, f"{nom}, compte {compte} : delta")))
    if sum(l[1] for l in lignes) != 0:
        raise ErreurEntrees(f"{nom} : somme des deltas non nulle ({eur_centimes(sum(l[1] for l in lignes))}) ; une "
                            "écriture déplace des montants, elle n'en crée pas")
    return tuple(lignes)

CLES_CLASSEMENT = ('comptes', 'non_classees', 'part_terrain')
CLASSES_SURCHARGE = ('afferente', 'non_afferente', 'incertaine', 'hors')

def _classement_valide(classement, nom):
    if classement is None:
        return None
    classement = dict(classement)
    inconnues = [k for k in classement if k not in CLES_CLASSEMENT]
    if inconnues:
        raise ErreurEntrees(f"{nom} : clé de classement inconnue {inconnues} (admises : {', '.join(CLES_CLASSEMENT)})")
    comptes = {}
    for prefixe, classe in dict(classement.get('comptes') or {}).items():
        _numero_de_compte(prefixe, f"{nom}, comptes")
        if classe not in CLASSES_SURCHARGE:
            raise ErreurEntrees(f"{nom} : classe {classe!r} inconnue pour {prefixe} (admises : {', '.join(CLASSES_SURCHARGE)})")
        comptes[prefixe] = classe
    sortie = {'comptes': MappingProxyType(comptes)}
    if 'non_classees' in classement:
        if classement['non_classees'] not in ('afferente', 'non_afferente'):
            raise ErreurEntrees(f"{nom} : non_classees = 'afferente' ou 'non_afferente', reçu {classement['non_classees']!r}")
        sortie['non_classees'] = classement['non_classees']
    if classement.get('part_terrain') is not None:
        try:
            brut, terrains = classement['part_terrain']
        except (TypeError, ValueError):
            raise ErreurEntrees(f"{nom} : part_terrain = (brut, terrains) en centimes") from None
        _entier(brut, f"{nom}, part_terrain brut")
        _entier(terrains, f"{nom}, part_terrain terrains")
        if brut <= 0 or not 0 <= terrains <= brut:
            raise ErreurEntrees(f"{nom} : part_terrain incohérente (brut {brut}, terrains {terrains})")
        sortie['part_terrain'] = (brut, terrains)
    return MappingProxyType(sortie)

@dataclass(frozen=True)
class Variante:
    """Documentation retirée de la version publique."""
    id: str
    regle: str
    question: object
    libelle: str
    portee: str = 'declaration'
    complements: object = None
    retraitements_fiscaux: tuple = ()
    ecritures: tuple = ()
    classement: object = None
    bornes: object = None

    def __post_init__(self):
        _texte(self.id, 'variante.id')
        if self.portee not in PORTEES:
            raise ErreurEntrees(f"variante {self.id} : portée {self.portee!r} inconnue (attendu : {', '.join(PORTEES)})")
        modifie = bool(self.complements or self.retraitements_fiscaux or self.ecritures or self.classement)
        if self.bornes is not None and modifie:
            raise ErreurEntrees(f"variante {self.id} : des bornes OU une modification, pas les deux")
        object.__setattr__(self, 'complements', MappingProxyType(_complements_valides(self.complements,
                                                                                      f"variante {self.id} : complements")))
        retr = tuple(self.retraitements_fiscaux)
        for rt in retr:
            if not isinstance(rt, RetraitementFiscal):
                raise ErreurEntrees(f"variante {self.id} : RetraitementFiscal attendu, reçu {rt!r}")
        object.__setattr__(self, 'retraitements_fiscaux', retr)
        object.__setattr__(self, 'ecritures', _ecritures_valides(self.ecritures, f"variante {self.id} : ecritures"))
        object.__setattr__(self, 'classement', _classement_valide(self.classement, f"variante {self.id} : classement"))
        if self.bornes is not None:
            bornes = {}
            for nom, borne in dict(self.bornes).items():
                bornes[nom] = Variante(f"{self.id}/{nom}", self.regle, self.question, self.libelle, self.portee, **dict(borne))
            object.__setattr__(self, 'bornes', MappingProxyType(bornes))

@dataclass(frozen=True)
class Entrees2033:
    """Documentation retirée de la version publique."""
    annee: int
    exercice_debut: str
    exercice_fin: str
    balance: tuple
    balance_ouverture: object = None
    complements: object = field(default_factory=dict)
    retraitements_fiscaux: tuple = ()
    stock_39c_ouverture: object = None
    deficits_anterieurs: object = None
    option_39c: object = None
    immeubles_en_usufruit: tuple = ()
    variantes: tuple = ()
    comptes_supprimes: tuple = ()

    def __post_init__(self):
        _entier(self.annee, 'annee')
        if isinstance(self.comptes_supprimes, str) or not all(isinstance(p, str) and p.isdigit() for p in self.comptes_supprimes):
            raise ErreurEntrees(f"comptes_supprimes : préfixes de comptes (chiffres) attendus, reçu {self.comptes_supprimes!r}")
        object.__setattr__(self, 'comptes_supprimes', tuple(self.comptes_supprimes))
        for nom, valeur in (('exercice_debut', self.exercice_debut), ('exercice_fin', self.exercice_fin)):
            if not isinstance(valeur, str) or not _ISO.fullmatch(valeur):
                raise ErreurEntrees(f"{nom} : date ISO AAAA-MM-JJ attendue, reçu {valeur!r}")
        if self.exercice_debut > self.exercice_fin or self.exercice_fin[:4] != str(self.annee):
            raise ErreurEntrees(f"l'exercice ({self.exercice_debut} au {self.exercice_fin}) ne clôt pas dans {self.annee}")
        object.__setattr__(self, 'balance', _balance_valide(self.balance, 'balance'))
        if self.balance_ouverture is not None:
            object.__setattr__(self, 'balance_ouverture', _balance_valide(self.balance_ouverture, 'balance_ouverture'))
        object.__setattr__(self, 'complements', MappingProxyType(_complements_valides(self.complements, 'complements')))
        retr = tuple(self.retraitements_fiscaux)
        for rt in retr:
            if not isinstance(rt, RetraitementFiscal):
                raise ErreurEntrees(f"retraitements_fiscaux : RetraitementFiscal attendu, reçu {rt!r}")
        ids = [rt.id for rt in retr]
        if len(set(ids)) != len(ids):
            raise ErreurEntrees(f"retraitements fiscaux en double : {ids}")
        object.__setattr__(self, 'retraitements_fiscaux', retr)
        for nom, valeur in (('stock_39c_ouverture', self.stock_39c_ouverture),
                            ('deficits_anterieurs', self.deficits_anterieurs)):
            if _entier_ou_none(valeur, nom) is not None and valeur < 0:
                raise ErreurEntrees(f"{nom} : négatif ({valeur})")
        if self.option_39c not in (None, 'a', 'c'):
            raise ErreurEntrees(f"option_39c : 'a', 'c' ou None attendu, reçu {self.option_39c!r}")
        usufruit = []
        for u in self.immeubles_en_usufruit:
            try:
                code, dotation = u
            except (TypeError, ValueError):
                raise ErreurEntrees(f"immeubles_en_usufruit : (code, dotation en centimes) attendu, reçu {u!r}") from None
            _texte(code, 'immeubles_en_usufruit : code')
            if _entier(dotation, f"immeuble en usufruit {code} : dotation") < 0:
                raise ErreurEntrees(f"immeuble en usufruit {code} : dotation négative")
            usufruit.append((code, dotation))
        if len({u[0] for u in usufruit}) != len(usufruit):
            raise ErreurEntrees("immeubles_en_usufruit : codes de bien en double")
        object.__setattr__(self, 'immeubles_en_usufruit', tuple(usufruit))
        solde_dotation = _net(_soldes(self.balance), (COMPTE_DOTATION,))

        retiree = sum(rt.montant for rt in retr if rt.nature == 'dotation')
        if usufruit and sum(u[1] for u in usufruit) + retiree > solde_dotation:
            raise ErreurEntrees(f"immeubles_en_usufruit : somme des dotations d'usufruit "
                                f"({eur_centimes(sum(u[1] for u in usufruit))}) supérieure à la dotation effective du compte "
                                f"{COMPTE_DOTATION} ({eur_centimes(solde_dotation)} moins {eur_centimes(retiree)} déjà retirés "
                                "par des retraitements de nature dotation)")
        variantes = tuple(self.variantes)
        for v in variantes:
            if not isinstance(v, Variante):
                raise ErreurEntrees(f"variantes : Variante attendue, reçu {v!r}")
        if len({v.id for v in variantes}) != len(variantes):
            raise ErreurEntrees("variantes : identifiants en double")
        object.__setattr__(self, 'variantes', variantes)

@dataclass(frozen=True)
class EcartCase:
    """Documentation retirée de la version publique."""
    formulaire: str
    case: str
    defaut: object
    variante: object
    ecart: object

@dataclass(frozen=True)
class ResultatVariante:
    """Documentation retirée de la version publique."""
    id: str
    regle: str
    question: object
    libelle: str
    portee: str
    ecarts: object = None
    bornes: object = None

@dataclass(frozen=True)
class Resultat2033:
    """Documentation retirée de la version publique."""
    annee: int
    millesime: int
    a: object
    b: object
    c: object
    net_actif: object
    plafond: object
    option_39c: object
    controles: object
    variantes: object
    variantes_actives: tuple
    avertissements: tuple
    non_classes: tuple
    sans_case: tuple = ()

def _etat_valeur(euros):
    return ZERO if euros == 0 else SERVI

def _rc(ligne, etat, centimes=None, euros=None, avertissements=(), degre=None):
    """Documentation retirée de la version publique."""
    if etat in (A_SERVIR, VIDE):
        euros = centimes = None
    else:
        if euros is None and centimes is not None:
            euros = arrondir_euro(centimes)
        if centimes is None and euros is not None:
            centimes = euros * 100
    ecart = None if euros is None or centimes is None else euros * 100 - centimes
    return ResultatCase(case=ligne.case, colonne=ligne.colonne, valeur_euros=euros, valeur_centimes=centimes, etat=etat,
                        comptes_sources=(), regle=ligne.regle, degre=degre or ligne.degre, variante=None,
                        avertissements=tuple(avertissements), arrondi={'mode': MODE_ARRONDI_EURO, 'ecart_centimes': ecart},
                        libelle=ligne.libelle, mode='module')

def _valeur(centimes, ligne, avertissements=(), degre=None):
    euros = arrondir_euro(centimes)
    return _rc(ligne, _etat_valeur(euros), centimes, euros, avertissements, degre)

def _a_servir(ligne, motif):
    return _rc(ligne, A_SERVIR, avertissements=(motif,))

def _incertain(rc, motif):
    """Documentation retirée de la version publique."""
    if rc.etat in (A_SERVIR, VIDE):
        return rc
    return replace(rc, etat=INCERTAIN, avertissements=rc.avertissements + (motif,))

def _avertir(rc, motif):
    return replace(rc, avertissements=rc.avertissements + (motif,))

def _mention_variante(v):
    morceaux = [m for m in (str(v.regle).strip(), f"question {v.question}" if str(v.question).strip() else '') if m]
    return f"variante {v.id} ({', '.join(morceaux)})" if morceaux else f"variante {v.id}"

def _classer(compte, lignes, surcharges):
    """Documentation retirée de la version publique."""
    candidats = [p for p in surcharges if compte.startswith(p)]
    if candidats:
        return surcharges[max(candidats, key=len)]
    trouvee = None
    for l in lignes:
        if compte.startswith(l.comptes_inclus) and not (l.comptes_exclus and compte.startswith(l.comptes_exclus)):
            longueur = max(len(p) for p in l.comptes_inclus if compte.startswith(p))
            if trouvee is None or longueur > trouvee[0]:
                trouvee = (longueur, l)
    if trouvee is None:
        return 'non_classee'
    prefixe = trouvee[1].case.split('-')[0]
    if prefixe not in CLASSE_DE_CODE:
        raise ValueError(f"39C-PLAFOND : code de classe inconnu « {trouvee[1].case} » (attendu : AFF-, NAFF-, INC-, HORS-)")
    return CLASSE_DE_CODE[prefixe]

def _part_au_prorata(montant, numerateur, denominateur):
    """Documentation retirée de la version publique."""
    return (2 * montant * numerateur + denominateur) // (2 * denominateur)

def _plafond(soldes, table_39c, retraitements, usufruit, classement):
    """Documentation retirée de la version publique."""
    surcharges = (classement or {}).get('comptes', {})
    nc_classe = (classement or {}).get('non_classees', 'afferente')
    comptes_loyers = tuple(p for l in table_39c.lignes if l.case.split('-')[0] == 'LOY' for p in l.comptes_inclus)
    if not comptes_loyers:
        raise ValueError("39C-PLAFOND : aucune ligne LOY- (les comptes de loyers du plafond vivent dans la table du millésime)")
    loyers = -_net(soldes, comptes_loyers)
    sommes = {'afferente': 0, 'non_afferente': 0, 'incertaine': 0, 'non_classee': 0}
    non_classes = []
    for compte, net in sorted(soldes.items()):
        if not compte.startswith('6') or net == 0:
            continue
        classe = _classer(compte, table_39c.lignes, surcharges)
        if classe == 'hors':
            continue
        if classe == 'non_classee':
            non_classes.append((compte, net))
        sommes[classe] += net
    afferentes = sommes['afferente'] + sommes['incertaine']
    non_afferentes = sommes['non_afferente']
    if nc_classe == 'afferente':
        afferentes += sommes['non_classee']
    else:
        non_afferentes += sommes['non_classee']
    retire = {n: sum(rt.montant for rt in retraitements if rt.nature == n) for n in NATURES_RETRAITEMENT}
    afferentes -= retire['charge_afferente']
    non_afferentes -= retire['charge_non_afferente']
    dotation_6811 = _net(soldes, (COMPTE_DOTATION,))
    dotation = max(0, dotation_6811 - retire['dotation'] - usufruit)
    part_terrain = (classement or {}).get('part_terrain')
    loyers_plafond = loyers if part_terrain is None else _part_au_prorata(loyers, part_terrain[0] - part_terrain[1], part_terrain[0])
    plafond = max(0, loyers_plafond - afferentes)
    annuite = min(dotation, plafond)
    return {
        'loyers': loyers, 'loyers_plafond': loyers_plafond, 'charges_afferentes': afferentes,
        'charges_non_afferentes': non_afferentes, 'cfe_incertaine': sommes['incertaine'],
        'charges_non_classees': sommes['non_classee'], 'non_classes': tuple(non_classes), 'plafond': plafond,
        'dotation_6811': dotation_6811, 'dotation': dotation, 'usufruit': usufruit, 'annuite': annuite,
        'differe': dotation - annuite, 'marge': plafond - annuite,
        'resultat_comptable': -_net(soldes, ('6', '7')),
    }

def _bruts_cadre_b(res_b, pl, retraitements, usufruit):
    """Documentation retirée de la version publique."""
    retr = {c: sum(rt.montant for rt in retraitements if rt.case == c) for c in CASES_RETRAITEMENT}

    def complement(case):
        r = res_b[(case, 'N')]
        return None if r.etat == A_SERVIR else r.valeur_centimes

    bruts = {}
    for case in ('316', '322', '324', '342'):
        v = complement(case)
        bruts[case] = None if v is None else v + retr[case]
    v330 = complement('330')
    autres = res_b[('R330-658', 'N')].valeur_centimes + res_b[('R330-678', 'N')].valeur_centimes
    bruts['330'] = None if v330 is None else v330 + autres + retr['330']
    bruts['318'] = pl['differe'] + usufruit + retr['318']
    bruts['251'] = 0
    return bruts, retr['350']

def _raw_option(option, bruts, retr350, r310, pl, stock, deficits):
    """Documentation retirée de la version publique."""
    euros = {c: (None if v is None else arrondir_euro(v)) for c, v in bruts.items()}
    euros['312'], euros['314'] = max(0, r310), max(0, -r310)
    parts = [euros['312'], -euros['314'], euros['316'], euros['318'], euros['322'], euros['324'], euros['330'], euros['251'],
             None if euros['342'] is None else -euros['342']]
    r0 = None if any(p is None for p in parts) else sum(parts)
    imputes = None
    if stock is not None:
        if option == 'a':
            imputes = min(stock, pl['marge'])
        elif deficits is not None and r0 is not None:

            cible = max(0, r0 - arrondir_euro(retr350) - arrondir_euro(deficits))
            imputes = min(stock, pl['marge'], cible * 100)
    brut350 = None if imputes is None else imputes + retr350
    euros['350'] = None if brut350 is None else arrondir_euro(brut350)
    x = None if r0 is None or euros['350'] is None else r0 - euros['350']

    v = {c: bruts[c] or 0 for c in ('316', '318', '322', '324', '330', '342')}
    x_brut = None
    if brut350 is not None:
        x_brut = (pl['resultat_comptable'] + v['316'] + v['318'] + v['322'] + v['324'] + v['330'] + bruts['251'] - v['342']
                  - brut350)
    return {
        'euros': euros, 'r0': r0, 'imputes': imputes, 'brut350': brut350, 'x': x, 'x_brut': x_brut,
        'x_complet': all(bruts[c] is not None for c in COMPLEMENTS_ADMIS),
        'stock_fin': None if stock is None or imputes is None else stock + pl['differe'] - imputes,
    }

def _comptes_sans_case(res_a, res_b, balance):
    """Documentation retirée de la version publique."""
    soldes = {}
    for compte, aux, debit, credit in balance:
        soldes[(compte, aux)] = soldes.get((compte, aux), 0) + debit - credit
    couverts = {'A': {(c, a) for rc in res_a.values() for c, a, _ in rc.comptes_sources},
                'B': {(c, a) for rc in res_b.values() for c, a, _ in rc.comptes_sources}}
    sortie = []
    for (compte, aux), net in sorted(soldes.items(), key=lambda kv: (kv[0][0], kv[0][1] or '')):
        forme = 'B' if compte[0] in '67' else 'A'
        if net != 0 and (compte, aux) not in couverts[forme]:
            sortie.append((compte, aux, net, forme))
    return tuple(sortie)

def _motifs_sans_case(sans_case):
    """Documentation retirée de la version publique."""
    groupes = {}
    for compte, aux, net, forme in sans_case:
        groupes.setdefault((forme, compte[0] if forme == 'B' else 'debit' if net > 0 else 'credit'), []).append((compte, aux, net))
    motifs = {}
    for cle, comptes in groupes.items():
        liste = ', '.join(f"{c}{'/' + a if a else ''} ({eur_centimes(abs(n))} {'débiteur' if n > 0 else 'créditeur'})"
                          for c, a, n in comptes)
        if any(c.startswith(COMPTES_ATTENTE) for c, _, _ in comptes):
            motifs[cle] = f"compte d'attente à solder avant la liasse : {liste}"
        else:
            motifs[cle] = ("compte sans case dans la table 2033 du millésime (rattachement non certain, jamais une case inventée) : "
                           f"{liste}")
    return motifs

def _marquer_sans_case(cases_par_form, sans_case):
    """Documentation retirée de la version publique."""
    sortie = {f: dict(c) for f, c in cases_par_form.items()}
    for (forme, sens), motif in _motifs_sans_case(sans_case).items():
        for case in TOTAUX_SANS_CASE[(forme, sens)]:
            sortie[forme][case] = _incertain(sortie[forme][case], motif)
    return sortie

def _moteur(entrees, tables_m, memo):
    cle = (id(tables_m), entrees.balance, entrees.balance_ouverture, tuple(sorted(entrees.complements.items())))
    if cle not in memo:
        complements = {c: entrees.complements.get(c) for c in COMPLEMENTS_ADMIS}
        memo[cle] = (calculer(tables_m['A'], entrees.balance), calculer(tables_m['B'], entrees.balance, complements=complements),
                     calculer(tables_m['C'], entrees.balance, balance_n_1=entrees.balance_ouverture))
    return memo[cle]

def _dont_nul(cases_par_form, libelles):
    """Documentation retirée de la version publique."""
    sortie = {f: dict(c) for f, c in cases_par_form.items()}
    for (form, case), meres in DONT_NUL.items():
        ligne = libelles[form].ligne(case, 'N')
        noms = ', '.join(m if f == form else f"2033-{f} {m}" for f, m in meres)
        if all(cases_par_form[f][m].etat == ZERO for f, m in meres):
            sortie[form][case] = _rc(ligne, ZERO, 0, avertissements=(f"dont : mère(s) {noms} à zéro",))
        else:
            sortie[form][case] = _a_servir(ligne, f"dont : le logiciel ne sait pas ventiler la mère ({noms}) non nulle ou "
                                                  "à servir : case à servir")
    return sortie

def _somme_termes(ligne, cases):
    """Documentation retirée de la version publique."""
    return combiner([cases[code] for _, code in ligne.termes], [signe for signe, _ in ligne.termes], case=ligne.case,
                    colonne=ligne.colonne, libelle=ligne.libelle, regle=ligne.regle, degre=ligne.degre)

def _cadre_c(table_c, res_c, balance, ouverture_fournie, pl_dotation_centimes):
    """Documentation retirée de la version publique."""
    cases = {c: r for (c, col), r in res_c.items()}

    cession = [c for c, _, debit, credit in balance if c.startswith(COMPTES_CESSION) and (debit or credit)]
    lignes_immo = [(int(n), cases[n], cases[str(int(n) + 6)]) for n in DEBITS_CADRE_I]
    lignes_amort = [(d, cases[str(d)], cases[str(f)]) for d, _, _, f in LIGNES_AMORT]

    def diff(deb, fin):
        return fin.valeur_centimes - deb.valeur_centimes

    registre = bool(cession)
    if ouverture_fournie and not registre:
        registre = any(diff(d, f) < 0 for _, d, f in lignes_immo + lignes_amort)
    motif_r030 = ("cession ou mise au rebut (comptes 675 ou 775) ou actif en baisse : registre des immobilisations requis, "
                  "plus-values des particuliers (R-030 ; art. 150 U et 150 VB, amortissements déduits "
                  "imputés depuis le 15/02/2025)")
    motif_c9 = ("diminutions à 0 faute de compte 675 ou 775 : une mise au rebut d'un bien totalement amorti est possible sans "
                "ces comptes, vérifier le registre des immobilisations")
    motif_ouv = "balance d'ouverture non fournie : colonne début à servir, donc les mouvements aussi"
    nouveaux = {}

    def mouvement(num_aug, num_dim, deb, fin):
        la, ld = table_c.ligne(num_aug, 'N'), table_c.ligne(num_dim, 'N')
        if registre:
            nouveaux[num_aug], nouveaux[num_dim] = _a_servir(la, motif_r030), _a_servir(ld, motif_r030)
        elif not ouverture_fournie:
            nouveaux[num_aug], nouveaux[num_dim] = _a_servir(la, motif_ouv), _a_servir(ld, motif_ouv)
        else:
            nouveaux[num_aug] = _valeur(diff(deb, fin), la)
            nouveaux[num_dim] = _rc(ld, ZERO, 0, avertissements=(motif_c9,))

    for n, deb, fin in lignes_immo:
        mouvement(str(n + 2), str(n + 4), deb, fin)
    for (_, dot, dim, _), (_, deb, fin) in zip(LIGNES_AMORT, lignes_amort):
        mouvement(str(dot), str(dim), deb, fin)
    for case in CADRE_III:
        ligne = table_c.ligne(case, 'N')
        nouveaux[case] = _a_servir(ligne, motif_r030) if registre else _rc(
            ligne, ZERO, 0, avertissements=("aucun mouvement sur les comptes 675 ni 775 : pas de cession (R-030)",))
    cases.update(nouveaux)
    for total in ('492', '494', '572', '574'):
        cases[total] = _somme_termes(table_c.ligne(total, 'N'), cases)
    controle = None
    dotations = [cases[str(dot)] for _, dot, _, _ in LIGNES_AMORT]
    if all(r.valeur_centimes is not None for r in dotations):
        somme = sum(r.valeur_centimes for r in dotations)
        controle = {'gauche': cases['572'].valeur_euros, 'droite': arrondir_euro(pl_dotation_centimes),
                    'ecart_centimes': somme - pl_dotation_centimes}
        if controle['ecart_centimes'] != 0:
            motif = (f"les dotations des lignes ({eur_centimes(somme)}) diffèrent de la dotation du compte {COMPTE_DOTATION} "
                     f"({eur_centimes(pl_dotation_centimes)}) : écart {eur_centimes(somme - pl_dotation_centimes)}")
            for _, dot, _, _ in LIGNES_AMORT:
                cases[str(dot)] = _incertain(cases[str(dot)], motif)
            cases['572'] = _incertain(cases['572'], motif)
    return cases, registre, controle

def _cases_b_sans_option(table_b, res_b, bruts, pl, retraitements, balance, usufruit, comptes_supprimes=()):
    """Documentation retirée de la version publique."""
    cases = {c: r for (c, col), r in res_b.items() if not c.startswith('R')}
    r310 = res_b[('310', 'N')]
    l312, l314 = table_b.ligne('312', 'N'), table_b.ligne('314', 'N')
    if r310.valeur_euros is None:
        cases['312'], cases['314'] = _a_servir(l312, "310 sans valeur"), _a_servir(l314, "310 sans valeur")
    else:
        cases['312'] = _rc(l312, _etat_valeur(max(0, r310.valeur_euros)), euros=max(0, r310.valeur_euros))
        cases['314'] = _rc(l314, _etat_valeur(max(0, -r310.valeur_euros)), euros=max(0, -r310.valeur_euros))

    def retraitements_de(case):
        return tuple(f"retraitement fiscal {rt.id} ({rt.regle}, degré {rt.degre}) : {rt.motif} : {eur_centimes(rt.montant)}"
                     for rt in retraitements if rt.case == case)

    for case in ('316', '322', '324', '342'):
        if bruts[case] is not None:
            cases[case] = _valeur(bruts[case], table_b.ligne(case, 'N'), retraitements_de(case))
    avert318 = list(retraitements_de('318'))
    if pl['differe']:
        avert318.append(f"fraction de l'amortissement au-delà du plafond de l'art. 39 C : {eur_centimes(pl['differe'])} "
                        "réintégrés ici et ajoutés au stock d'amortissements différés (R-024)")
    if usufruit:
        avert318.append(f"dotation d'immeubles détenus en usufruit : {eur_centimes(usufruit)} réintégrés (R-108, filet)")
    cases['318'] = _valeur(bruts['318'], table_b.ligne('318', 'N'), avert318)
    ligne330 = table_b.ligne('330', 'N')
    if bruts['330'] is None:
        cases['330'] = replace(res_b[('330', 'N')], avertissements=res_b[('330', 'N')].avertissements + retraitements_de('330'))
    else:
        avert330 = list(retraitements_de('330'))
        cases['330'] = _valeur(bruts['330'], ligne330, avert330)
        if _net(_soldes(balance), (COMPTE_PENALITES,)) != 0:
            cases['330'] = _incertain(cases['330'], (
                f"{COMPTE_PENALITES} Pénalités et autres charges : seules les amendes et pénalités non déductibles "
                "(CGI art. 39-2) sont à réintégrer ; montant à vérifier"))
        supprimes = sorted(c for c, s in _soldes(balance).items() if s != 0 and c.startswith(tuple(comptes_supprimes)))
        if supprimes:
            cases['330'] = _incertain(cases['330'], (
                f"compte supprimé par le règlement ANC 2022-06 présent dans la balance ({', '.join(supprimes)}) : amendes et "
                "pénalités non déductibles éventuelles à réintégrer (CGI art. 39-2) ; reclasser au 658 ou au 678"))
        if _net(_soldes(balance), (COMPTE_CORRECTION,)) != 0:
            cases['330'] = _incertain(cases['330'], (
                f"compte {COMPTE_CORRECTION} de solde non nul (correction d'erreur d'un exercice antérieur) : réintégration ; "
                "déduction par réclamation sur l'exercice d'origine"))
    ligne251 = table_b.ligne('251', 'N')
    if any(c.startswith(COMPTE_CREDIT_BAIL) and (debit or credit) for c, _, debit, credit in balance):
        cases['251'] = _a_servir(ligne251, f"compte {COMPTE_CREDIT_BAIL} présent (crédit-bail immobilier) : fraction des "
                                           "loyers à réintégrer à la levée d'option")
    return cases

def _calculer_noyau(entrees, tables_m, classement, memo):
    """Documentation retirée de la version publique."""
    res_a, res_b, res_c = _moteur(entrees, tables_m, memo)
    soldes = _soldes(entrees.balance)
    usufruit = sum(u[1] for u in entrees.immeubles_en_usufruit)
    pl = _plafond(soldes, tables_m['39C'], entrees.retraitements_fiscaux, usufruit, classement)
    bruts, retr350 = _bruts_cadre_b(res_b, pl, entrees.retraitements_fiscaux, usufruit)
    r310 = res_b[('310', 'N')].valeur_euros
    raw = {o: _raw_option(o, bruts, retr350, r310, pl, entrees.stock_39c_ouverture, entrees.deficits_anterieurs)
           for o in OPTIONS}
    c_cases, registre, controle_c = _cadre_c(tables_m['C'], res_c, entrees.balance, entrees.balance_ouverture is not None,
                                             pl['dotation_6811'])
    a_cases = {c: r for (c, col), r in res_a.items()}
    a_cases['182'] = _copie_module(tables_m['A'].ligne('182', 'N'), c_cases['492'])
    a_cases['184'] = _copie_module(tables_m['A'].ligne('184', 'N'), c_cases['584'])
    b_cases = _cases_b_sans_option(tables_m['B'], res_b, bruts, pl, entrees.retraitements_fiscaux, entrees.balance,
                                   usufruit, entrees.comptes_supprimes)
    libelles = {'A': tables_m['A'], 'B': tables_m['B'], 'C': tables_m['C']}
    remplaces = _dont_nul({'A': a_cases, 'B': b_cases, 'C': c_cases}, libelles)
    sans_case = _comptes_sans_case(res_a, res_b, entrees.balance)
    remplaces = _marquer_sans_case(remplaces, sans_case)
    return {
        'sans_case': sans_case,
        'motifs_b': tuple(m for (forme, _), m in _motifs_sans_case(sans_case).items() if forme == 'B'),
        'res_c': res_c, 'soldes': soldes, 'plafond': pl, 'bruts': bruts, 'raw': raw, 'registre': registre,
        'controle_c': controle_c, 'a': remplaces['A'], 'b': remplaces['B'], 'c': remplaces['C'], 'usufruit': usufruit,
        'r310': r310, 'stock_ouverture': entrees.stock_39c_ouverture, 'deficits': entrees.deficits_anterieurs,
    }

def _copie_module(ligne, source):
    """Documentation retirée de la version publique."""
    if source.etat in (A_SERVIR, VIDE):
        return _a_servir(ligne, f"reprend la case {source.case} de la 2033-C, elle-même à servir")
    return _rc(ligne, source.etat, source.valeur_centimes, source.valeur_euros, source.avertissements)

def _marques(entrees_eff, tables_m, classement, declarees, base, memo):
    """Documentation retirée de la version publique."""
    marques = {o: {} for o in OPTIONS}
    for v in declarees:
        entrees_v, classement_v = _appliquer(entrees_eff, classement, v)
        alt = _calculer_noyau(entrees_v, tables_m, classement_v, memo)
        for o in OPTIONS:
            for case in CASES_MARQUABLES:
                a, b = base['raw'][o]['euros'][case], alt['raw'][o]['euros'][case]
                if a is not None and b is not None and a != b:
                    marques[o].setdefault(case, []).append((v, b))
    return marques

def _cadre_b_option(table_b, noyau, option, marques):
    """Documentation retirée de la version publique."""
    cases = dict(noyau['b'])
    raw = noyau['raw'][option] if option else None
    pour_option = marques.get(option or 'a', {})
    for case in CASES_MARQUABLES:
        if case in pour_option and case != '350':
            motif = ' ; '.join(f"{_mention_variante(v)} : {eur(val)} avec la variante" for v, val in pour_option[case])
            cases[case] = _incertain(cases[case], motif)
    ligne350 = table_b.ligne('350', 'N')
    if option is None:
        cases['350'] = _a_servir(ligne350, (f"option de l'art. 39 C non choisie (R-025, question {QUESTION_OPTION}) : option du "
                                            "contribuable, les deux bornes (a) et (c) sont rendues"))
    elif raw['imputes'] is None:
        if noyau['stock_ouverture'] is None:
            motif = "stock d'amortissements différés d'ouverture à servir"
        elif option == 'c' and noyau['deficits'] is None:
            motif = (f"déficits antérieurs reportables à servir (question {QUESTION_DEFICITS}, suivi des déficits : lot DEC-3b)")
        else:
            motif = "cadre B incomplet (compléments à servir) : l'imputation de l'option (c) ne se calcule pas"
        cases['350'] = _a_servir(ligne350, motif)
    else:
        degre = 'certain' if option == 'a' else 'probable'
        cases['350'] = _valeur(raw['brut350'], ligne350, (f"option ({option}) de l'art. 39 C, R-025",), degre)
        if '350' in pour_option:
            motif = ' ; '.join(f"{_mention_variante(v)} : {eur(val)} avec la variante" for v, val in pour_option['350'])
            cases['350'] = _incertain(cases['350'], motif)
    termes = (('312', 1), ('314', -1), ('316', 1), ('318', 1), ('322', 1), ('324', 1), ('330', 1), ('251', 1), ('342', -1),
              ('350', -1))
    x = combiner([cases[c] for c, _ in termes], [s for _, s in termes], case='X', libelle=(
        "Résultat fiscal avant imputation des déficits (312 - 314 + 316 + 318 + 322 + 324 + 330 + 251 - 342 - 350)"),
        regle='R-024', degre='certain')
    for case, positif in (('352', True), ('354', False)):
        ligne = table_b.ligne(case, 'N')
        if x.etat == A_SERVIR:
            cases[case] = _a_servir(ligne, x.avertissements[0] if x.avertissements else "résultat fiscal à servir")
        elif x.valeur_euros is None:
            cases[case] = _rc(ligne, INCERTAIN, avertissements=x.avertissements)
        else:
            v = max(0, x.valeur_euros if positif else -x.valeur_euros)
            cases[case] = _rc(ligne, INCERTAIN if x.etat == INCERTAIN else _etat_valeur(v), euros=v,
                              avertissements=x.avertissements)
        if not positif and cases[case].valeur_euros:
            cases[case] = _avertir(cases[case], (
                "la notice (lignes 330 et 350) prévoit de neutraliser sur la 2033-B le résultat des BIC non professionnels "
                "relevant de l'art. 156 I 1° bis ; le LMNP relève du 1° ter, non cité : déficit porté ici par défaut "
                f"(question {QUESTION_DEFICITS})"))
    for case in ('370', '372'):
        cases[case] = _somme_termes(table_b.ligne(case, 'N'), cases)
    for motif in noyau['motifs_b']:
        for case in CASES_BORNES:
            cases[case] = _incertain(cases[case], motif)
    return cases

def _applique_usufruit(a, b, c, usufruit_present):
    if not usufruit_present:
        return a, b, c
    motif = "immeuble détenu en usufruit (R-108) : à sortir de l'actif"
    for form, cases in (('A', a), ('B', b), ('C', c)):
        for case in CASES_USUFRUIT[form]:
            cases[case] = _incertain(cases[case], motif)
    return a, b, c

def _formulaires(noyau, tables_m, option, marques, usufruit_present):
    """Documentation retirée de la version publique."""
    a, c = dict(noyau['a']), dict(noyau['c'])
    b = _cadre_b_option(tables_m['B'], noyau, option, marques)
    return _applique_usufruit(a, b, c, usufruit_present)

def _appliquer(entrees, classement, variante):
    """Documentation retirée de la version publique."""
    complements = dict(entrees.complements)
    complements.update(variante.complements)
    balance = entrees.balance + tuple((compte, None, delta, 0) if delta > 0 else (compte, None, 0, -delta)
                                      for compte, delta in variante.ecritures if delta)
    nouveau = dict(classement or {})
    if variante.classement:
        surcharges = dict(nouveau.get('comptes') or {})
        surcharges.update(variante.classement['comptes'])
        nouveau.update({k: v for k, v in variante.classement.items() if k != 'comptes'})
        nouveau['comptes'] = surcharges
    return (replace(entrees, balance=balance, complements=complements, variantes=(),
                    retraitements_fiscaux=entrees.retraitements_fiscaux + variante.retraitements_fiscaux),
            nouveau or None)

def _ecarts(defaut, alternative):
    """Documentation retirée de la version publique."""
    sortie = []
    for nom, cases_defaut, cases_alt in zip('ABC', defaut, alternative):
        for case, rd in cases_defaut.items():
            ra = cases_alt.get(case)
            if ra is None or rd.valeur_euros == ra.valeur_euros:
                continue
            ecart = None if rd.valeur_euros is None or ra.valeur_euros is None else ra.valeur_euros - rd.valeur_euros
            sortie.append(EcartCase(nom, case, rd.valeur_euros, ra.valeur_euros, ecart))
    return tuple(sortie)

VARIANTE_NON_CLASSEES = Variante(
    ID_VARIANTE_NON_CLASSEES, '', '', "comptes de classe 6 absents du classement comptés NON afférents (par défaut : afférents)",
    classement={'non_classees': 'non_afferente'})

def _variante_cfe(table_39c):
    """Documentation retirée de la version publique."""
    comptes = {p: 'hors' for l in table_39c.lignes if l.case.split('-')[0] == 'INC' for p in l.comptes_inclus}
    if not comptes:
        return None
    return Variante(ID_VARIANTE_CFE, 'A3', 'direction (CFE)', "CFE hors du plafond (inclure = moins de différés imputés)",
                    classement={'comptes': comptes})

def _implicites(entrees, tables_m):
    """Documentation retirée de la version publique."""
    implicites = [VARIANTE_NON_CLASSEES]
    cfe = _variante_cfe(tables_m['39C'])
    if cfe is not None and all(v.id != cfe.id for v in entrees.variantes):
        implicites.append(cfe)
    return implicites

def _cases_de(table):
    """Documentation retirée de la version publique."""
    return tuple(dict.fromkeys(l.case for l in table.lignes if not l.case.startswith('R')))

def _tout_a_servir(entrees, millesime, tables):
    """Documentation retirée de la version publique."""
    motif = f"table 2033 du millésime {millesime} non établie : case à servir"
    source = max(tables) if tables else None
    avertissements = [motif]
    if source is not None:
        avertissements.append(f"numéros de cases lus de la table du millésime {source}, à titre de liste seulement : "
                              f"aucune valeur, le formulaire du millésime {millesime} peut les numéroter autrement")
    else:
        avertissements.append("aucune table 2033 disponible : formulaires vides")
    cases = {form: {} for form in 'ABC'}
    for form in 'ABC':
        codes = () if source is None else _cases_de(tables[source][form])
        for code in codes:
            cases[form][code] = ResultatCase(
                case=code, colonne='N', valeur_euros=None, valeur_centimes=None, etat=A_SERVIR, comptes_sources=(), regle='',
                degre='probable', variante=None, avertissements=(motif,), arrondi={'mode': MODE_ARRONDI_EURO,
                                                                                    'ecart_centimes': None},
                libelle='', mode='module')
    return Resultat2033(
        annee=entrees.annee, millesime=millesime, a=MappingProxyType(cases['A']), b=MappingProxyType(cases['B']),
        c=MappingProxyType(cases['C']), net_actif=None, plafond=MappingProxyType({}),
        option_39c=MappingProxyType({'choisie': entrees.option_39c, 'regle': 'R-025', 'question': QUESTION_OPTION,
                                     'bornes': MappingProxyType({})}),
        controles=MappingProxyType({}), variantes=MappingProxyType({}), variantes_actives=(),
        avertissements=tuple(avertissements), non_classes=())

def calculer_2033(entrees, tables, variantes_actives=()):
    """Documentation retirée de la version publique."""
    if not isinstance(entrees, Entrees2033):
        raise TypeError("calculer_2033 attend des Entrees2033")
    par_id = {v.id: v for v in entrees.variantes}
    for vid in variantes_actives:
        if vid not in par_id:
            raise ErreurEntrees(f"variante inconnue : {vid!r}")
        if par_id[vid].bornes is not None:
            raise ErreurEntrees(f"la variante {vid} a des bornes : elle ne s'active pas, ses deux bornes sont rendues")
    millesime = entrees.annee + 1
    tables_m = tables.get(millesime) if tables else None
    if tables_m is None:
        return _tout_a_servir(entrees, millesime, tables)
    memo = {}
    classement = None
    effectives = replace(entrees, variantes=())
    for vid in variantes_actives:
        effectives, classement = _appliquer(effectives, classement, par_id[vid])
    noyau = _calculer_noyau(effectives, tables_m, classement, memo)
    declarees = [v for v in entrees.variantes if v.portee == 'declaration' and v.bornes is None
                 and v.id not in variantes_actives] + _implicites(entrees, tables_m)
    marques = _marques(effectives, tables_m, classement, declarees, noyau, memo)
    usufruit_present = bool(entrees.immeubles_en_usufruit)
    a, b, c = _formulaires(noyau, tables_m, entrees.option_39c, marques, usufruit_present)
    bornes = {}
    for o in OPTIONS:
        _, bo, _ = _formulaires(noyau, tables_m, o, marques, usufruit_present)
        bornes[o] = MappingProxyType({**{case: bo[case] for case in CASES_BORNES},
                                      'stock_fin': noyau['raw'][o]['stock_fin'],
                                      'differes_imputes': noyau['raw'][o]['imputes'],
                                      'resultat_fiscal_brut': noyau['raw'][o]['x_brut']})
    for v in entrees.variantes:
        if v.portee == 'comptable':
            motif = f"{_mention_variante(v)} : point ouvert chiffré à part, balance et états inchangés ({v.libelle})"
            for case in ('218', '310'):
                b[case] = _avertir(b[case], motif)
    pl = noyau['plafond']
    raw = noyau['raw'][entrees.option_39c] if entrees.option_39c else None
    plafond = {k: v for k, v in pl.items() if k != 'non_classes'}
    plafond.update({
        'stock_ouverture': effectives.stock_39c_ouverture, 'deficits_anterieurs': effectives.deficits_anterieurs,
        'differes_imputes': None if raw is None else raw['imputes'],
        'stock_fin': None if raw is None else raw['stock_fin'],
        'resultat_fiscal_brut': None if raw is None else raw['x_brut'],
        'resultat_fiscal_complements_servis': None if raw is None else raw['x_complet'],
        'r0': None if raw is None else raw['r0'],
    })
    avertissements = []
    if pl['non_classes']:
        avertissements.append("comptes de classe 6 non classés pour le plafond de l'art. 39 C, comptés afférents (prudent) : "
                              + ', '.join(f"{compte} ({eur_centimes(n)})" for compte, n in pl['non_classes']))
    attente = [s for s in noyau['sans_case'] if s[0].startswith(COMPTES_ATTENTE)]
    autres = [s for s in noyau['sans_case'] if not s[0].startswith(COMPTES_ATTENTE)]
    for titre, groupe in (("compte d'attente à solder avant la liasse", attente),
                          ("comptes sans case dans la table 2033 (rattachement non certain, totaux concernés incertains)", autres)):
        if groupe:
            avertissements.append(f"{titre} : " + ', '.join(f"{c} ({eur_centimes(n)})" for c, _, n, _ in groupe))
    if entrees.balance_ouverture is None:
        avertissements.append("balance d'ouverture non fournie : colonnes début de la 2033-C à servir")
    controles = _controles(a, b, c, noyau)
    for nom, ctl in controles['croises'].items():
        if ctl['ecart'] not in (None, 0):
            avertissements.append(f"contrôle {nom} : écart de {eur(ctl['ecart'])} entre {eur(ctl['gauche'])} et "
                                  f"{eur(ctl['droite'])}")
    return Resultat2033(
        annee=entrees.annee, millesime=millesime, a=MappingProxyType(a), b=MappingProxyType(b), c=MappingProxyType(c),
        net_actif=_net_actif(a), plafond=MappingProxyType(plafond),
        option_39c=MappingProxyType({'choisie': entrees.option_39c, 'regle': 'R-025', 'question': QUESTION_OPTION,
                                     'bornes': MappingProxyType(bornes)}),
        controles=MappingProxyType(controles), variantes=MappingProxyType(_rapports_variantes(entrees, tables_m, memo)),
        variantes_actives=tuple(variantes_actives), avertissements=tuple(avertissements),
        non_classes=tuple(compte for compte, _ in pl['non_classes']),
        sans_case=tuple(dict.fromkeys(compte for compte, _, _, _ in noyau['sans_case'])))

def _net_actif(a):
    """Documentation retirée de la version publique."""
    return combiner([a['110'], a['112']], [1, -1], case='net_actif', libelle="Total général de l'actif, net (sans numéro)",
                    regle='R-057', degre='certain')

def _jeux(entrees, tables_m, classement, memo):
    """Documentation retirée de la version publique."""
    noyau = _calculer_noyau(entrees, tables_m, classement, memo)
    usufruit_present = bool(entrees.immeubles_en_usufruit)
    return {o: _formulaires(noyau, tables_m, o, {}, usufruit_present) for o in OPTIONS}

def _rapports_variantes(entrees, tables_m, memo):
    """Documentation retirée de la version publique."""
    sans = replace(entrees, variantes=())
    jeu_base = _jeux(sans, tables_m, None, memo)
    rapports = {}
    for v in list(entrees.variantes) + _implicites(entrees, tables_m):
        if v.bornes is None:
            e, cl = _appliquer(sans, None, v)
            jeu = _jeux(e, tables_m, cl, memo)
            rapports[v.id] = ResultatVariante(v.id, v.regle, v.question, v.libelle, v.portee,
                                              ecarts=MappingProxyType({o: _ecarts(jeu_base[o], jeu[o]) for o in OPTIONS}))
        else:
            bornes = {}
            for nom, borne in v.bornes.items():
                e, cl = _appliquer(sans, None, borne)
                jeu = _jeux(e, tables_m, cl, memo)
                bornes[nom] = MappingProxyType({o: _ecarts(jeu_base[o], jeu[o]) for o in OPTIONS})
            rapports[v.id] = ResultatVariante(v.id, v.regle, v.question, v.libelle, v.portee,
                                              bornes=MappingProxyType(bornes))
    return rapports

GROUPES_ARRONDIS = {
    'A': {'110': ('010', '014', '028', '040', '050', '060', '064', '068', '072', '080', '084', '092'),
          '112': ('012', '016', '030', '042', '052', '062', '070', '074', '082'),
          '180': ('120', '124', '126', '130', '132', '134', '136', '137', '140', '154', '156', '164', '166', '172', '173',
                  '175', '174')},
    'B': {'232': ('210', '214', '218', '222', '224', '226', '230'),
          '264': ('234', '236', '238', '240', '242', '244', '250', '252', '254', '256', '262')},
}

def _controles(a, b, c, noyau):
    """Documentation retirée de la version publique."""
    arrondis = {}
    for form, cases in (('A', a), ('B', b)):
        resultats = {(code, 'N'): rc for code, rc in cases.items()}
        for nom, ctl in controles_arrondis(resultats, {f"{form}-{n}": g for n, g in GROUPES_ARRONDIS[form].items()}).items():
            arrondis[nom] = ctl
    resultats_c = {(code, 'N'): rc for code, rc in c.items()}
    fins = [str(n + 6) for n in range(400, 490, 10)]
    arrondis.update(controles_arrondis(resultats_c, {'C-496': fins, 'C-576': [str(f) for _, _, _, f in LIGNES_AMORT]}))
    brut_310 = noyau['plafond']['resultat_comptable']
    arrondis['B-310'] = {'somme_cases': b['310'].valeur_euros, 'arrondi_brut': arrondir_euro(brut_310),
                         'ecart_euros': b['310'].valeur_euros - arrondir_euro(brut_310)}

    def croise(gauche, droite):
        return {'gauche': gauche, 'droite': droite,
                'ecart': None if gauche is None or droite is None else gauche - droite}

    ctl_c = noyau['controle_c']
    if ctl_c is None:
        c572 = croise(None, None)
    else:
        c572 = croise(ctl_c['gauche'], ctl_c['droite'])
        c572['ecart_centimes'] = ctl_c['ecart_centimes']
        if ctl_c['ecart_centimes'] == 0:
            c572['ecart'] = 0
    croises = {
        'net_actif_180': croise(_net_actif(a).valeur_euros, a['180'].valeur_euros),
        '136_310': croise(a['136'].valeur_euros, b['310'].valeur_euros),
        '044_496': croise(a['044'].valeur_euros, c['496'].valeur_euros),
        '048_576': croise(a['048'].valeur_euros, c['576'].valeur_euros),
        '572_254': c572,
    }
    return {'arrondis': MappingProxyType(arrondis), 'croises': MappingProxyType(croises)}

@dataclass(frozen=True)
class LigneComparaison:
    """Documentation retirée de la version publique."""
    code: str
    cle_flux: str
    dec3a: object
    flux: object
    ecart: object
    classe: str
    raison: str = ''
    explication: str = ''

@dataclass(frozen=True)
class ComparaisonDoubleCalcul:
    lignes: tuple
    decompte: object

LIGNES_COMPAREES = (
    ('254', 'amortissements_bic', False),
    ('amortissements_deductibles', 'amort_deductible', True),
    ('resultat_fiscal', 'resultat_bic', True),
    ('stock_fin', 'stock_39c_final', True),
    ('stock_ouverture', 'stock_39c_anterieur', False),
)

def _valeur_dec3a(resultat, code):
    pl = resultat.plafond
    if code == '254':
        r = resultat.b.get('254')
        return None if r is None else r.valeur_centimes
    if code == 'amortissements_deductibles':
        if pl.get('annuite') is None or pl.get('differes_imputes') is None:
            return None
        return pl['annuite'] + pl['differes_imputes']
    if code == 'resultat_fiscal':
        return pl.get('resultat_fiscal_brut')
    if code == 'stock_fin':
        return pl.get('stock_fin')
    return pl.get('stock_ouverture')

def _classe_ecart(ecart, non_afferentes):
    if ecart == 0:
        return CLASSE_EGAL
    if non_afferentes and abs(ecart) == non_afferentes:
        return CLASSE_A_EXPLIQUER
    return CLASSE_ARRONDI if abs(ecart) < SEUIL_ARRONDI_CENTIMES else CLASSE_A_EXPLIQUER

def comparer(resultat, flux, raison_sans_flux=None):
    """Documentation retirée de la version publique."""
    pl = resultat.plafond
    non_aff = pl.get('charges_non_afferentes') or 0
    recettes = None if flux is None else flux.get('recettes_bic')
    synthese_vide = (isinstance(recettes, int) and not isinstance(recettes, bool) and recettes == 0
                     and bool(pl.get('loyers')))
    lignes = []
    for code, cle, depend_option in LIGNES_COMPAREES:
        valeur = _valeur_dec3a(resultat, code)
        if flux is None:
            lignes.append(LigneComparaison(code, cle, valeur, None, None, CLASSE_NON_COMPARABLE,
                                           raison_sans_flux or "synthèse par régime sans LMNP pour cette entité"))
            continue
        if cle not in flux:
            lignes.append(LigneComparaison(code, cle, valeur, None, None, CLASSE_NON_COMPARABLE,
                                           f"clé « {cle} » absente de la synthèse par régime (clé disparue)"))
            continue
        v_flux = flux[cle]
        if isinstance(v_flux, bool) or not isinstance(v_flux, int):
            lignes.append(LigneComparaison(code, cle, valeur, None, None, CLASSE_NON_COMPARABLE,
                                           f"clé « {cle} » sans montant entier côté synthèse par régime"))
            continue
        if valeur is None:
            if depend_option and resultat.option_39c['choisie'] is None:
                raison = f"option de l'art. 39 C non choisie (question {QUESTION_OPTION})"
            else:
                raison = "grandeur à servir côté balance (stock d'ouverture ou compléments à servir)"
            lignes.append(LigneComparaison(code, cle, None, v_flux, None, CLASSE_NON_COMPARABLE, raison))
            continue
        ecart = valeur - v_flux
        classe = _classe_ecart(ecart, non_aff)
        explication = ''
        if ecart and classe == CLASSE_A_EXPLIQUER and synthese_vide:
            explication = ("synthèse vide (recettes nulles) : la synthèse par régime n'a aucune recette pour cet exercice "
                           "alors que la balance a des loyers ; saisie des loyers de l'application à vérifier, l'écart n'est "
                           "pas une règle")
        elif ecart and non_aff and abs(ecart) == non_aff:
            if pl['dotation'] <= pl['plafond']:
                cas = ("amortissement ≤ plafond : le chiffre de la synthèse n'est pas illégal mais NON CHOISI (les "
                       "amortissements différés sont une faculté)")
            else:
                cas = ("amortissement > plafond : le chiffre de la synthèse est contraire à R-024 (annuité refusée, BOFiP "
                       "BOI-BIC-AMT-20-40-10-20 § 90)")
            explication = ("R-024 : la synthèse par régime retire du plafond 39 C les charges non afférentes au bien "
                           f"(`get_synthese_fiscale_v2`, branche LMNP) — renvoi R-1 ; {cas}")
        elif ecart and classe == CLASSE_A_EXPLIQUER:
            if code == 'resultat_fiscal':
                explication = "rattachement des dépenses (CPT-6) ou saisie à vérifier : écart non rattaché à R-024"
            else:
                explication = ("saisie des biens, des amortissements ou du stock de l'art. 39 C à vérifier : écart non rattaché "
                               "à R-024")
        if code == 'resultat_fiscal' and pl.get('resultat_fiscal_complements_servis') is False:
            explication = (explication + ' ; ' if explication else '') + (
                "compléments du cadre B à servir, comptés 0 pour cette comparaison seulement (la synthèse les ignore), y compris "
                "les comptes 658 et 678 de la balance quand la 330 est à servir")
        lignes.append(LigneComparaison(code, cle, valeur, v_flux, ecart, classe, explication=explication))
    decompte = {classe: sum(1 for l in lignes if l.classe == classe) for classe in CLASSES_ECART}
    return ComparaisonDoubleCalcul(tuple(lignes), MappingProxyType(decompte))
