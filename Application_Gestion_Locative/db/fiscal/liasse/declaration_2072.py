"""Documentation retirée de la version publique."""
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from .moteur import (
    A_SERVIR, INCERTAIN, MODE_ARRONDI_EURO, SERVI, VIDE, ZERO, AVERT_SANS_COMPTE, ResultatCase, arrondir_euro,
    calculer, combiner,
)
from .table import table_derivee

COMMUN = 'COMMUN'
CLE_LOYERS_2072 = 'loyers'
SEUIL_ARRONDI_EUROS = 1
NBSP = ' '

MOTIF_RECETTE_BIEN_PRETE = "recette sur un bien prêté : incohérence à expliquer"

CODES_A1 = tuple(str(n) for n in range(1, 24))
CODES_SD = ('R1', 'R2', 'R3', 'R4', 'R5', 'R6', 'R7', 'R8')

SD_DEPUIS_A1 = (('R1', '5'), ('R2', '9'), ('R3', '16'), ('R4', '17'), ('R5', '23'))
PREFIXES_ENGAGEMENT = ('411', '401', '408', '486', '487', '4686')
CASES_ENGAGEMENT = ('1', '6', '7', '8', '9', '10', '11', '12', '13')

CASES_A1_VIDES = ('19', '20', '22')
LIGNES_A2_SANS_VENTILATION = ('23', '24')
COMPTE_ASSURANCE_PREFIXE = '616'
COMPTE_INTERETS_ASSOCIES = '6615'
COMPTES_EMPRUNT = ('164', '661')

CLASSE_EGAL, CLASSE_ARRONDI, CLASSE_A_EXPLIQUER, CLASSE_NON_COMPARABLE = (
    'egal', 'arrondi', 'a_expliquer', 'non_comparable')
CLASSES_ECART = (CLASSE_EGAL, CLASSE_ARRONDI, CLASSE_A_EXPLIQUER, CLASSE_NON_COMPARABLE)

ETAT_IMMEUBLE_LOUE, ETAT_IMMEUBLE_PRETE, ETAT_IMMEUBLE_A_SERVIR = 'loue', 'prete', 'a_servir'

class ErreurEntrees(ValueError):
    """Documentation retirée de la version publique."""

def _groupes(n):
    return f"{n:,}".replace(',', NBSP)

def eur_centimes(centimes):
    """Documentation retirée de la version publique."""
    signe = '-' if centimes < 0 else ''
    entier, reste = divmod(abs(centimes), 100)
    return f"{signe}{_groupes(entier)},{reste:02d}{NBSP}€"

def _entier(valeur, nom):
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        raise ErreurEntrees(f"{nom} : entier attendu, reçu {valeur!r}")
    return valeur

def _texte(valeur, nom):
    if not isinstance(valeur, str) or not valeur.strip():
        raise ErreurEntrees(f"{nom} : texte non vide attendu, reçu {valeur!r}")
    return valeur

def _numero_de_compte(compte, nom):
    if not isinstance(compte, str) or not compte or not all(c in '0123456789' for c in compte):
        raise ErreurEntrees(f"{nom} : numéro de compte fait de chiffres seulement attendu, reçu {compte!r}")
    return compte

@dataclass(frozen=True)
class Immeuble:
    """Documentation retirée de la version publique."""
    code: str
    libelle: str
    axes: tuple
    prete_toute_annee: bool = False
    prete_partiel: bool = False
    habitation: bool = True
    nb_locaux: object = None
    a_servir: object = None

    def __post_init__(self):
        _texte(self.code, 'immeuble.code')
        object.__setattr__(self, 'axes', tuple(self.axes))
        for axe in self.axes:
            _texte(axe, f"immeuble {self.code} : axe")
            if axe == COMMUN:
                raise ErreurEntrees(f"immeuble {self.code} : « {COMMUN} » est réservé aux frais communs, pas un bien")
        for nom, valeur in (('prete_toute_annee', self.prete_toute_annee), ('prete_partiel', self.prete_partiel),
                            ('habitation', self.habitation)):
            if not isinstance(valeur, bool):
                raise ErreurEntrees(f"immeuble {self.code} : {nom} booléen attendu")
        if self.prete_toute_annee and self.prete_partiel:
            raise ErreurEntrees(f"immeuble {self.code} : prêté toute l'année ET une partie de l'année")
        if self.nb_locaux is not None and (_entier(self.nb_locaux, f"immeuble {self.code} : nb_locaux") < 0):
            raise ErreurEntrees(f"immeuble {self.code} : nb_locaux négatif")
        if self.a_servir is not None:
            _texte(self.a_servir, f"immeuble {self.code} : a_servir")

@dataclass(frozen=True)
class Associe:
    """Documentation retirée de la version publique."""
    id: object
    initiales: str
    parts: int
    annee_entiere: bool = True
    immeubles_occupes: tuple = ()

    def __post_init__(self):
        _texte(self.initiales, 'associé.initiales')
        if _entier(self.parts, f"associé {self.initiales} : parts") < 0:
            raise ErreurEntrees(f"associé {self.initiales} : parts négatives")
        if not isinstance(self.annee_entiere, bool):
            raise ErreurEntrees(f"associé {self.initiales} : annee_entiere booléen attendu")
        object.__setattr__(self, 'immeubles_occupes', tuple(self.immeubles_occupes))

@dataclass(frozen=True)
class Retraitement:
    """Documentation retirée de la version publique."""
    id: str
    lignes: tuple
    motif: str
    regle_ou_source: str
    degre: str

    def __post_init__(self):
        _texte(self.id, 'retraitement.id')
        _texte(self.motif, f"retraitement {self.id} : motif")
        _texte(self.regle_ou_source, f"retraitement {self.id} : regle_ou_source")
        _texte(self.degre, f"retraitement {self.id} : degre")
        lignes = []
        for l in self.lignes:
            try:
                compte, axe, delta = l
            except (TypeError, ValueError):
                raise ErreurEntrees(f"retraitement {self.id} : (compte, axe, delta) attendu, reçu {l!r}") from None
            _numero_de_compte(compte, f"retraitement {self.id}")
            if axe is not None and not isinstance(axe, str):
                raise ErreurEntrees(f"retraitement {self.id} : axe texte ou None attendu, reçu {axe!r}")
            lignes.append((compte, axe, _entier(delta, f"retraitement {self.id} : delta")))
        object.__setattr__(self, 'lignes', tuple(lignes))
        somme = sum(l[2] for l in lignes)
        if somme != 0:
            raise ErreurEntrees(f"retraitement {self.id} : somme des deltas non nulle ({eur_centimes(somme)}) ; un "
                                "retraitement déplace des montants, il n'en crée pas")

@dataclass(frozen=True)
class Variante:
    """Documentation retirée de la version publique."""
    id: str
    regle: str
    question: str
    libelle: str
    complements: object = None
    retraitements: tuple = ()
    sans_retraitements: tuple = ()
    bornes: object = None

    def __post_init__(self):
        _texte(self.id, 'variante.id')
        if self.bornes is not None and (self.complements or self.retraitements or self.sans_retraitements):
            raise ErreurEntrees(f"variante {self.id} : des bornes OU une modification, pas les deux")
        object.__setattr__(self, 'retraitements', tuple(self.retraitements))
        object.__setattr__(self, 'sans_retraitements', tuple(self.sans_retraitements))

@dataclass(frozen=True)
class Entrees2072:
    """Documentation retirée de la version publique."""
    annee: int
    exercice_debut: str
    exercice_fin: str
    balance: tuple
    immeubles: tuple
    associes: tuple
    comptes_assurance_emprunteur: tuple = ()
    retraitements: tuple = ()
    complements: object = field(default_factory=dict)
    variantes: tuple = ()
    nb_parts_total: int = 0

    def __post_init__(self):
        _entier(self.annee, 'annee')
        if _entier(self.nb_parts_total, 'nb_parts_total') < 0:
            raise ErreurEntrees("nb_parts_total négatif")
        if (self.exercice_debut, self.exercice_fin) != (f"{self.annee}-01-01", f"{self.annee}-12-31"):
            raise ErreurEntrees(f"l'exercice ({self.exercice_debut} au {self.exercice_fin}) n'est pas l'année civile "
                                f"{self.annee} : la 2072 couvre l'année civile")
        object.__setattr__(self, 'immeubles', tuple(self.immeubles))
        object.__setattr__(self, 'associes', tuple(self.associes))
        object.__setattr__(self, 'retraitements', tuple(self.retraitements))
        object.__setattr__(self, 'variantes', tuple(self.variantes))
        if not self.immeubles:
            raise ErreurEntrees("aucun immeuble : une 2072 a au moins une annexe A1")
        codes = [i.code for i in self.immeubles]
        if len(set(codes)) != len(codes):
            raise ErreurEntrees(f"codes d'immeuble en double : {codes}")
        connus = {}
        for i in self.immeubles:
            for axe in i.axes:
                if axe in connus:
                    raise ErreurEntrees(f"l'axe {axe!r} appartient à deux immeubles ({connus[axe]} et {i.code})")
                connus[axe] = i.code
        axes_connus = set(connus) | {COMMUN, None}

        lignes = []
        for l in self.balance:
            try:
                compte, axe, debit, credit = l
            except (TypeError, ValueError):
                raise ErreurEntrees(f"balance : (compte, axe, débit, crédit) attendu, reçu {l!r}") from None
            _numero_de_compte(compte, 'balance')
            if axe not in axes_connus:
                raise ErreurEntrees(f"balance : axe inconnu {axe!r} sur le compte {compte} (axes connus : "
                                    f"{sorted(a for a in axes_connus if a)})")
            for nom, v in (('débit', debit), ('crédit', credit)):
                if _entier(v, f"balance, compte {compte} : {nom}") < 0:
                    raise ErreurEntrees(f"balance, compte {compte} : {nom} négatif ({v})")
            lignes.append((compte, axe, debit, credit))
        object.__setattr__(self, 'balance', tuple(lignes))
        total_debit, total_credit = sum(l[2] for l in lignes), sum(l[3] for l in lignes)
        if total_debit != total_credit:
            raise ErreurEntrees(f"balance déséquilibrée : total des débits {eur_centimes(total_debit)}, total des "
                                f"crédits {eur_centimes(total_credit)}")

        for rt in self.retraitements:
            if not isinstance(rt, Retraitement):
                raise ErreurEntrees(f"retraitement : objet Retraitement attendu, reçu {rt!r}")
            for compte, axe, _ in rt.lignes:
                if axe not in axes_connus:
                    raise ErreurEntrees(f"retraitement {rt.id} : axe inconnu {axe!r} sur le compte {compte}")
        ids = [rt.id for rt in self.retraitements]
        if len(set(ids)) != len(ids):
            raise ErreurEntrees(f"identifiants de retraitement en double : {ids}")

        prefixes = []
        for p in self.comptes_assurance_emprunteur:
            _numero_de_compte(p, 'comptes_assurance_emprunteur')
            if not (p.startswith(COMPTE_ASSURANCE_PREFIXE) and len(p) > len(COMPTE_ASSURANCE_PREFIXE)):
                raise ErreurEntrees(f"comptes_assurance_emprunteur : le préfixe « {p} » doit prolonger strictement "
                                    f"{COMPTE_ASSURANCE_PREFIXE} (assurance emprunteur dans le compte des primes)")
            if p not in prefixes:
                prefixes.append(p)
        object.__setattr__(self, 'comptes_assurance_emprunteur', tuple(prefixes))

        complements = {}
        for code, cases in dict(self.complements or {}).items():
            if code not in set(codes):
                raise ErreurEntrees(f"compléments : immeuble inconnu {code!r}")
            complements[code] = _controler_complements(code, cases)
        object.__setattr__(self, 'complements', complements)
        for v in self.variantes:
            if not isinstance(v, Variante):
                raise ErreurEntrees(f"variante : objet Variante attendu, reçu {v!r}")
        ids = [v.id for v in self.variantes]
        if len(set(ids)) != len(ids):
            raise ErreurEntrees(f"identifiants de variante en double : {ids}")

def _controler_complements(code, cases):
    sortie = {}
    for case, valeur in dict(cases or {}).items():
        if valeur is not None:
            _entier(valeur, f"complément {case} de l'immeuble {code}")
        if case == '14' and valeur is not None and valeur < 0:
            raise ErreurEntrees(f"immeuble {code} : complément de la ligne 14 négatif ({eur_centimes(valeur)}) : la "
                                "ligne 14 se saisit en positif (montant retiré du total des charges) : saisir la régularisation dans le bon sens")
        sortie[case] = valeur
    return sortie

@dataclass(frozen=True)
class NonRattachee:
    compte: str
    axe: object
    centimes: int
    motif: str

@dataclass(frozen=True)
class Bouclage:
    """Documentation retirée de la version publique."""
    total: int
    lu: int
    force_ecarte: int
    non_rattache: int

    @property
    def boucle(self):
        return self.total == self.lu + self.force_ecarte + self.non_rattache

@dataclass(frozen=True)
class ColonneA2:
    id: object
    initiales: str
    parts: int
    cases: object
    immeubles_occupes: tuple

@dataclass(frozen=True)
class EcartCase:
    """Documentation retirée de la version publique."""
    portee: str
    cle: str
    case: str
    defaut: object
    variante: object
    ecart: object

@dataclass(frozen=True)
class ResultatVariante:
    id: str
    regle: str
    question: str
    libelle: str
    ecarts: tuple = ()
    bornes: object = None
    r5: object = None

@dataclass(frozen=True)
class Resultat2072:
    annee: int
    millesime: int
    a1: object
    sd: object
    a2: tuple
    non_rattachees: tuple
    bouclage: object
    retraitements: tuple
    avertissements: tuple
    avertissements_immeuble: object
    etats_immeubles: object
    variantes: object
    variantes_actives: tuple = ()

def arrondi_quotient(numerateur, denominateur):
    """Documentation retirée de la version publique."""
    if denominateur <= 0:
        raise ValueError("arrondi_quotient : dénominateur strictement positif attendu")
    q = (2 * abs(numerateur) + denominateur) // (2 * denominateur)
    return q if numerateur >= 0 else -q

def repartir_au_prorata(montant, poids):
    """Documentation retirée de la version publique."""
    total = sum(poids)
    if total <= 0 or not poids:
        raise ValueError("repartir_au_prorata : somme des poids strictement positive attendue")
    parts, cumul = [], 0
    for i, p in enumerate(poids):
        q = montant - cumul if i == len(poids) - 1 else arrondi_quotient(montant * p, total)
        parts.append(q)
        cumul += q
    return parts

def _case_a_servir(case, colonne, motif, libelle='', regle='', degre='certain'):
    return ResultatCase(case=case, colonne=colonne, valeur_euros=None, valeur_centimes=None, etat=A_SERVIR,
                        comptes_sources=(), regle=regle, degre=degre, variante=None, avertissements=(motif,),
                        arrondi={'mode': MODE_ARRONDI_EURO, 'ecart_centimes': None}, libelle=libelle, mode='a_servir')

def _case_valeur(case, colonne, euros, libelle='', regle='', degre='probable', avertissements=()):
    return ResultatCase(case=case, colonne=colonne, valeur_euros=euros, valeur_centimes=euros * 100,
                        etat=ZERO if euros == 0 else SERVI, comptes_sources=(), regle=regle, degre=degre,
                        variante=None, avertissements=avertissements,
                        arrondi={'mode': 'valeur_imposee', 'ecart_centimes': 0}, libelle=libelle, mode='quote')

def _avertir(resultat, message):
    return replace(resultat, avertissements=resultat.avertissements + (message,))

def _a1_a_servir(motif):
    return {c: _case_a_servir(c, 'N', motif) for c in CODES_A1}

def _tables_de_l_entite(tables_millesime, comptes_assurance):
    """Documentation retirée de la version publique."""
    a1, prete, sd = tables_millesime['A1'], tables_millesime['A1-PRETE'], tables_millesime['SD']
    if comptes_assurance:
        plus = tuple(comptes_assurance)
        a1 = table_derivee(a1, {('8', 'N'): {'comptes_exclus': plus}, ('17', 'N'): {'comptes_inclus': plus}})
        prete = table_derivee(prete, {('8', 'N'): {'comptes_exclus': plus}, ('17', 'N'): {'comptes_inclus': plus}})
    return a1, prete, sd

def _vise(ligne, compte):
    return compte.startswith(ligne.comptes_inclus) and not (ligne.comptes_exclus and compte.startswith(ligne.comptes_exclus))

def _montant_ligne(ligne, soldes):
    """Documentation retirée de la version publique."""
    total = sum(net for compte, net in soldes.items() if _vise(ligne, compte))
    return -total if ligne.sens == 'credit-debit' else total

def _balance_moteur(soldes):
    sortie = []
    for compte, net in soldes.items():
        if net:
            sortie.append((compte, None, net, 0) if net > 0 else (compte, None, 0, -net))
    return sortie

def _comptes_lus(table):
    """Documentation retirée de la version publique."""
    return [l for l in table.lignes if l.comptes_inclus and l.mode in ('comptes', 'forcee')]

def calculer_2072(entrees, tables, variantes_actives=()):
    """Documentation retirée de la version publique."""
    if not isinstance(entrees, Entrees2072):
        raise TypeError("calculer_2072 attend des Entrees2072")
    par_id = {v.id: v for v in entrees.variantes}
    for vid in variantes_actives:
        if vid not in par_id:
            raise ErreurEntrees(f"variante inconnue : {vid!r}")
        if par_id[vid].bornes is not None:
            raise ErreurEntrees(f"la variante {vid} a des bornes : elle ne s'active pas, ses deux bornes sont rendues")
    base = _calculer(entrees, tables)
    effectives = entrees
    for vid in variantes_actives:
        effectives = _appliquer(effectives, par_id[vid])
    principal = base if effectives is entrees else _calculer(effectives, tables)

    rapports = {}
    for v in entrees.variantes:
        if v.bornes is None:
            seul = _calculer(_appliquer(entrees, v), tables)
            rapports[v.id] = ResultatVariante(v.id, v.regle, v.question, v.libelle, ecarts=_ecarts(base, seul),
                                              r5=(_r5(base), _r5(seul)))
        else:
            calculs = {nom: _calculer(_appliquer(entrees, Variante(f"{v.id}/{nom}", v.regle, v.question, v.libelle,
                                                                   **borne)), tables)
                       for nom, borne in v.bornes.items()}
            rapports[v.id] = ResultatVariante(
                v.id, v.regle, v.question, v.libelle,
                bornes={nom: _ecarts(base, c) for nom, c in calculs.items()}, r5={nom: _r5(c) for nom, c in calculs.items()})
    return replace(principal, variantes=MappingProxyType(rapports), variantes_actives=tuple(variantes_actives))

def _appliquer(entrees, variante):
    """Documentation retirée de la version publique."""
    complements = {code: dict(cases) for code, cases in entrees.complements.items()}
    for code, cases in dict(variante.complements or {}).items():
        complements.setdefault(code, {}).update(_controler_complements(code, cases))
    retires = set(variante.sans_retraitements)
    inconnus = retires - {rt.id for rt in entrees.retraitements}
    if inconnus:
        raise ErreurEntrees(f"variante {variante.id} : retraitement à retirer inconnu : {sorted(inconnus)}")
    retraitements = tuple(rt for rt in entrees.retraitements if rt.id not in retires) + tuple(variante.retraitements)
    return replace(entrees, complements=complements, retraitements=retraitements, variantes=())

def _r5(resultat):
    return resultat.sd['R5'].valeur_euros

def _ecarts(defaut, variante):
    sortie = []

    def comparer_cases(portee, cle, a, b):
        for case, ra in a.items():
            rb = b.get(case)
            if rb is None or (ra.valeur_euros, ra.etat) == (rb.valeur_euros, rb.etat):
                continue
            ecart = None if ra.valeur_euros is None or rb.valeur_euros is None else rb.valeur_euros - ra.valeur_euros
            sortie.append(EcartCase(portee, cle, case, ra.valeur_euros, rb.valeur_euros, ecart))

    comparer_cases('SD', '', defaut.sd, variante.sd)
    for code in defaut.a1:
        comparer_cases('A1', code, defaut.a1[code], variante.a1.get(code, {}))
    for ca, cb in zip(defaut.a2, variante.a2):
        comparer_cases('A2', str(ca.id), ca.cases, cb.cases)
    return tuple(sortie)

def _soldes_nets(entrees):
    net = {}
    for compte, axe, debit, credit in entrees.balance:
        net[(compte, axe)] = net.get((compte, axe), 0) + debit - credit
    for rt in entrees.retraitements:
        for compte, axe, delta in rt.lignes:
            net[(compte, axe)] = net.get((compte, axe), 0) + delta
    return net

def _calculer(entrees, tables):
    millesime = entrees.annee + 1
    net = _soldes_nets(entrees)
    tables_millesime = tables.get(millesime) if tables else None
    if tables_millesime is None:
        return _tout_a_servir(entrees, net, millesime, f"table 2072 du millésime {millesime} non établie")
    t_a1, t_prete, t_sd = _tables_de_l_entite(tables_millesime, entrees.comptes_assurance_emprunteur)
    ligne_loyers = t_a1.ligne('1')
    ligne_loyers_prete = t_prete.ligne('1')

    immeubles = list(entrees.immeubles)
    par_axe = {axe: i.code for i in immeubles for axe in i.axes}
    non_pretes = [i for i in immeubles if not i.prete_toute_annee]
    pretes = [i for i in immeubles if i.prete_toute_annee]
    sans_axe = all(axe is None for (_, axe) in net)
    avertissements = []
    motif_global = None
    tout_attribue = None
    toutes_non_rattachees = False
    if sans_axe:
        if len(non_pretes) == 1 and not pretes:
            tout_attribue = non_pretes[0].code
        elif not non_pretes and len(pretes) == 1:
            tout_attribue = pretes[0].code
        elif not non_pretes:
            toutes_non_rattachees = True
            avertissements.append("balance sans axe par bien et plusieurs immeubles prêtés : les charges ne se "
                                  "ventilent pas entre eux, aucune n'est rattachée (art. 15 II CGI et BOI-RFPI-CHAMP-20-20 : rien n'est déductible)")
        else:
            motif_global = "axe par bien absent de la balance : l'A1 ne peut pas être servie"

    def immeuble_de(axe):
        if axe is None:
            return tout_attribue if sans_axe else None
        return par_axe.get(axe)

    soldes = {i.code: {} for i in immeubles}
    for (compte, axe), valeur in net.items():
        code = immeuble_de(axe)
        if code is not None and valeur:
            soldes[code][compte] = soldes[code].get(compte, 0) + valeur

    lignes_communes = [t_a1.ligne(c) for c in ('6', '8', '12TF')]
    commun_a_repartir = {compte: valeur for (compte, axe), valeur in net.items()
                         if axe == COMMUN and valeur and any(_vise(l, compte) for l in lignes_communes)}
    parts_communes = {i.code: {} for i in immeubles}
    cle_indefinie = False
    if commun_a_repartir and motif_global is None and not toutes_non_rattachees:
        if non_pretes:
            loyers = [_montant_ligne(ligne_loyers, soldes[i.code]) for i in non_pretes]
            if sum(loyers) > 0:
                for compte, valeur in commun_a_repartir.items():
                    for i, q in zip(non_pretes, repartir_au_prorata(valeur, loyers)):
                        parts_communes[i.code][compte] = parts_communes[i.code].get(compte, 0) + q
            else:
                cle_indefinie = True
        else:
            cle_indefinie = True
    repartition_faite = any(parts_communes[c] for c in parts_communes)

    recette_sans_bien = toutes_non_rattachees and any(
        v for (c, _), v in net.items() if c.startswith(('706', '74')))

    total_compte = {}
    for (compte, _), valeur in net.items():
        total_compte[compte] = total_compte.get(compte, 0) + valeur
    soldes_engagement = [(c, v) for c, v in total_compte.items() if v and c.startswith(PREFIXES_ENGAGEMENT)]
    assurance = entrees.comptes_assurance_emprunteur
    assurance_soldee = [(c, v) for c, v in total_compte.items() if v and assurance and c.startswith(assurance)]
    emprunt_present = any(v and c.startswith(COMPTES_EMPRUNT) for c, v in total_compte.items())
    primes_616 = [(c, v) for c, v in total_compte.items() if v and c.startswith(COMPTE_ASSURANCE_PREFIXE)]
    interets_associes = [(c, v) for c, v in total_compte.items() if v and c.startswith(COMPTE_INTERETS_ASSOCIES)]

    a1, etats, avert_immeuble, statut_lignes = {}, {}, {}, {}
    for i in immeubles:
        avert_immeuble[i.code] = ()
        motif = i.a_servir or motif_global
        table, etat = None, None
        if motif is None and i.prete_partiel:
            motif = ("prêt gratuit sur une partie de l'année : charges de la période réservée non déductibles, loyers "
                     "de la période louée imposables (art. 15 II CGI et BOI-RFPI-CHAMP-20-20) ; méthode de partage non établie")
        if motif is None and i.prete_toute_annee:
            recettes = [c for c, v in soldes[i.code].items() if v and _vise(ligne_loyers_prete, c)]
            if not i.habitation:
                motif = "local non habitation prêté : valeur locative en ligne 4, notice"
            elif recettes:
                motif = MOTIF_RECETTE_BIEN_PRETE
            elif recette_sans_bien:

                motif = MOTIF_RECETTE_BIEN_PRETE
        if motif is None and not i.prete_toute_annee and cle_indefinie:
            motif = "clé des loyers indéfinie"
        if motif is not None:
            etats[i.code] = ETAT_IMMEUBLE_A_SERVIR
            a1[i.code] = _a1_a_servir(motif)
            continue
        if i.prete_toute_annee:
            etats[i.code] = ETAT_IMMEUBLE_PRETE
            table = t_prete
            balance = _balance_moteur(soldes[i.code])

            complements = {'14': entrees.complements.get(i.code, {}).get('14')}
        else:
            etats[i.code] = ETAT_IMMEUBLE_LOUE
            table = t_a1
            propre = dict(soldes[i.code])
            for compte, q in parts_communes[i.code].items():
                propre[compte] = propre.get(compte, 0) + q
            balance = _balance_moteur(propre)
            complements = _complements_a1(i, entrees.complements.get(i.code, {}), table)
        calcul = calculer(table, balance, complements=complements)
        cases = {c: r for (c, _), r in calcul.items()}
        if etats[i.code] == ETAT_IMMEUBLE_LOUE:
            for code in CASES_ENGAGEMENT:
                if soldes_engagement and code in cases:
                    detail = ', '.join(f"{c} : solde {eur_centimes(v)}" for c, v in soldes_engagement)
                    cases[code] = _avertir(cases[code], f"balance d'engagement : la 2072 suit les encaissements (R-015), "
                                                        f"écart possible ({detail})")
        if assurance and assurance_soldee and not emprunt_present:
            cases['17'] = _avertir(cases['17'], "assurance emprunteur sans emprunt : plan de comptes à vérifier")
        if not assurance and primes_616 and emprunt_present:

            cases['8'] = _avertir(cases['8'], "emprunt présent : l'assurance de l'emprunt (compte 616) se déclare en ligne 17")
        if interets_associes:
            cases['17'] = _avertir(cases['17'], "intérêts de comptes d'associés : déductibles sous condition d'emploi")
        a1[i.code] = cases
        if etats[i.code] == ETAT_IMMEUBLE_PRETE and repartition_faite:
            communs = sum(valeur for compte, valeur in commun_a_repartir.items())
            avert_immeuble[i.code] = (
                f"immeuble prêté : la clé des loyers ne lui attribue aucune part des frais communs "
                f"({eur_centimes(communs)}) ; une part éventuelle passe par un retraitement explicite",)

    if cle_indefinie:
        avertissements.append("clé des loyers indéfinie : les frais communs ne se répartissent pas, A1 des immeubles "
                              "loués à renseigner")

    sd = {}
    codes = [i.code for i in immeubles]
    for ligne_sd, case_a1 in SD_DEPUIS_A1:
        sd[ligne_sd] = combiner([a1[c][case_a1] for c in codes], [1] * len(codes), case=ligne_sd,
                                libelle=f"somme de la ligne {case_a1} des annexes A1", regle='R-022', degre='probable')

        a_servir = [a1[c][case_a1] for c in codes if a1[c][case_a1].etat == A_SERVIR]
        if sd[ligne_sd].etat == A_SERVIR and a_servir and all(r.avertissements == (MOTIF_RECETTE_BIEN_PRETE,) for r in a_servir):
            sd[ligne_sd] = replace(sd[ligne_sd], avertissements=(MOTIF_RECETTE_BIEN_PRETE,))
    calcul_sd = calculer(t_sd, _balance_moteur(_soldes_par_compte(net)))
    for (case, _), r in calcul_sd.items():
        sd[case] = r
    if not any(c.startswith(('706', '74')) and v for c, v in total_compte.items()) and sd['R1'].etat != A_SERVIR:
        sd['R1'] = _avertir(sd['R1'], f"R-041 : une 2072 est déposée même sans revenu ; {AVERT_SANS_COMPTE} "
                                      "(recettes à zéro)")
    loyers_sans_bien = -sum(v for (c, axe), v in net.items() if v and c.startswith(('706', '74')) and immeuble_de(axe) is None)
    if loyers_sans_bien and sd['R1'].etat != A_SERVIR:

        sd['R1'] = _avertir(sd['R1'], f"loyers sans bien ({eur_centimes(loyers_sans_bien)}) : ils ne figurent dans l'annexe d'aucun "
                                      "immeuble ; rattachez-les à un immeuble pour compléter la ligne des recettes")
    sd = {c: sd[c] for c in CODES_SD}
    _verifier_identites(a1, sd)

    a2 = _annexe_a2(entrees.associes, sd, interets_associes, entrees.nb_parts_total)
    _verifier_a2(a2, sd, a1)

    non_rattachees, bouclage = _non_rattachees(net, immeubles, etats, t_a1, t_prete, t_sd, immeuble_de,
                                               parts_communes, commun_a_repartir, motif_global, toutes_non_rattachees,
                                               cle_indefinie)
    return Resultat2072(
        annee=entrees.annee, millesime=millesime, a1=MappingProxyType({c: MappingProxyType(a1[c]) for c in a1}),
        sd=MappingProxyType(sd), a2=a2, non_rattachees=non_rattachees, bouclage=bouclage,
        retraitements=entrees.retraitements, avertissements=tuple(avertissements),
        avertissements_immeuble=MappingProxyType(avert_immeuble), etats_immeubles=MappingProxyType(etats),
        variantes=MappingProxyType({}))

def _soldes_par_compte(net):
    soldes = {}
    for (compte, _), valeur in net.items():
        soldes[compte] = soldes.get(compte, 0) + valeur
    return soldes

def _complements_a1(immeuble, complements, table):
    """Documentation retirée de la version publique."""
    cases_complement = {l.case for l in table.lignes if l.mode == 'complement'}
    sortie = {c: None for c in cases_complement}
    for case, valeur in complements.items():
        if case == '7':
            raise ErreurEntrees(f"immeuble {immeuble.code} : la case 7 (forfait de 20 € par local) se déduit de "
                                "nb_locaux, elle ne se saisit pas")
        if case not in cases_complement:
            raise ErreurEntrees(f"immeuble {immeuble.code} : complément pour la case {case!r}, qui n'est pas une donnée "
                                f"de pièce de la table ({', '.join(sorted(cases_complement))})")
        sortie[case] = valeur
    sortie['7'] = None if immeuble.nb_locaux is None else 2000 * immeuble.nb_locaux
    return sortie

def _tout_a_servir(entrees, net, millesime, motif):
    a1 = {i.code: _a1_a_servir(motif) for i in entrees.immeubles}
    sd = {c: _case_a_servir(c, 'N', motif) for c in CODES_SD}
    a2 = tuple(ColonneA2(a.id, a.initiales, a.parts,
                         MappingProxyType({c: _case_a_servir(c, str(a.id), motif) for c in ('A', 'B', 'D', 'E', '22',
                                                                                         '23', '24')}),
                         a.immeubles_occupes) for a in entrees.associes)
    non = tuple(NonRattachee(compte, axe, valeur, motif) for (compte, axe), valeur in net.items()
                if compte[0] in '67' and valeur)
    total = sum(v for (c, _), v in net.items() if c[0] in '67')
    return Resultat2072(
        annee=entrees.annee, millesime=millesime, a1=MappingProxyType({c: MappingProxyType(a1[c]) for c in a1}),
        sd=MappingProxyType(sd), a2=a2, non_rattachees=non,
        bouclage=Bouclage(total, 0, 0, sum(n.centimes for n in non)), retraitements=entrees.retraitements,
        avertissements=(motif,), avertissements_immeuble=MappingProxyType({i.code: () for i in entrees.immeubles}),
        etats_immeubles=MappingProxyType({i.code: ETAT_IMMEUBLE_A_SERVIR for i in entrees.immeubles}),
        variantes=MappingProxyType({}))

def _vides_19_20_22(a1):
    """Documentation retirée de la version publique."""
    return all(a1[c][k].etat == VIDE or (a1[c][k].mode == 'forcee' and a1[c][k].valeur_euros == 0)
               for c in a1 for k in CASES_A1_VIDES if k in a1[c] and a1[c][k].etat != A_SERVIR)

def _verifier_identites(a1, sd):
    """Documentation retirée de la version publique."""
    r1, r3, r4, r5 = (sd[c].valeur_euros for c in ('R1', 'R3', 'R4', 'R5'))
    if None in (r1, r3, r4, r5):
        return
    if _vides_19_20_22(a1):
        if r5 != r1 - r3 - r4:
            raise AssertionError(f"R5 ({r5}) devrait valoir R1 - R3 - R4 ({r1 - r3 - r4}) : lignes 19, 20, 22 vides")
    else:
        total = sum(a1[c]['23'].valeur_euros for c in a1)
        if r5 != total:
            raise AssertionError(f"R5 ({r5}) devrait valoir la somme des lignes 23 ({total})")

def quotes_parts(montant, parts, denominateur=None):
    """Documentation retirée de la version publique."""
    if denominateur:
        return [arrondi_quotient(montant * p, denominateur) if p else 0 for p in parts]
    total = sum(parts)
    derniere = max(i for i, p in enumerate(parts) if p > 0)
    sortie, cumul = [], 0
    for i, p in enumerate(parts):
        if i == derniere:
            q = montant - cumul
        elif p == 0:
            q = 0
        else:
            q = arrondi_quotient(montant * p, total)
        sortie.append(q)
        cumul += q
    return sortie

def _annexe_a2(associes, sd, interets_associes, nb_parts_total=0):
    parts = [a.parts for a in associes]

    denominateur = nb_parts_total if nb_parts_total > 0 and any(not a.annee_entiere for a in associes) else None
    if sum(parts) <= 0:
        colonnes = []
        for a in associes:
            motif = "parts des associés non renseignées"
            colonnes.append(ColonneA2(a.id, a.initiales, a.parts, MappingProxyType(
                {c: _case_a_servir(c, str(a.id), motif) for c in ('A', 'B', 'D', 'E', '22', '23', '24')}),
                                      a.immeubles_occupes))
        return tuple(colonnes)
    quotes = {}
    for case, ligne_sd in (('A', 'R1'), ('B', 'R3'), ('D', 'R4'), ('22', 'R6')):
        source = sd[ligne_sd]
        quotes[case] = None if source.valeur_euros is None else quotes_parts(source.valeur_euros, parts, denominateur)
    colonnes = []
    for i, a in enumerate(associes):
        col = str(a.id)
        cases = {}
        for case, ligne_sd in (('A', 'R1'), ('B', 'R3'), ('D', 'R4')):
            if not a.annee_entiere:
                cases[case] = _case_a_servir(case, col, "détention partielle : prorata de C1-g1 à reprendre")
            elif quotes[case] is None:
                cases[case] = _case_a_servir(case, col, f"{ligne_sd} à renseigner : la quote-part ne se calcule pas")
            else:
                cases[case] = _case_valeur(case, col, quotes[case][i], regle='R-022')
        cases['E'] = combiner([cases['A'], cases['B'], cases['D']], [1, -1, -1], case='E', colonne=col,
                              libelle="Quote-part du revenu net ou du déficit", regle='R-022', degre='probable')
        if not a.annee_entiere:
            cases['22'] = _case_a_servir('22', col, "détention partielle : prorata de C1-g1 à reprendre")
        elif quotes['22'] is None:
            cases['22'] = _case_a_servir('22', col, "R6 à renseigner : la quote-part ne se calcule pas")
        else:
            cases['22'] = _case_valeur('22', col, quotes['22'][i], regle='R-057')
        for ligne in LIGNES_A2_SANS_VENTILATION:
            if interets_associes:
                cases[ligne] = _case_a_servir(ligne, col, "ventilation par associé absente de la balance")
            else:
                cases[ligne] = _case_valeur(ligne, col, 0, regle='R-057')
        colonnes.append(ColonneA2(a.id, a.initiales, a.parts, MappingProxyType(cases), a.immeubles_occupes))
    return tuple(colonnes)

def _verifier_a2(a2, sd, a1):
    """Documentation retirée de la version publique."""
    for case, ligne_sd in (('A', 'R1'), ('B', 'R3'), ('D', 'R4')):
        valeurs = [c.cases[case].valeur_euros for c in a2]
        if sd[ligne_sd].valeur_euros is not None and None not in valeurs and valeurs:
            if sum(valeurs) != sd[ligne_sd].valeur_euros:
                raise AssertionError(f"A2 : Σ {case} = {sum(valeurs)} ≠ {ligne_sd} = {sd[ligne_sd].valeur_euros}")
    valeurs_e = [c.cases['E'].valeur_euros for c in a2]
    if _vides_19_20_22(a1) and valeurs_e and None not in valeurs_e and sd['R5'].valeur_euros is not None:
        if sum(valeurs_e) != sd['R5'].valeur_euros:
            raise AssertionError(f"A2 : Σ E = {sum(valeurs_e)} ≠ R5 = {sd['R5'].valeur_euros} (A - B - D)")

def _non_rattachees(net, immeubles, etats, t_a1, t_prete, t_sd, immeuble_de, parts_communes, commun_a_repartir,
                    motif_global, toutes_non_rattachees, cle_indefinie):
    """Documentation retirée de la version publique."""
    lignes_67 = [(c, a, v) for (c, a), v in net.items() if c[0] in '67' and v]
    total = sum(v for (c, _), v in net.items() if c[0] in '67')
    lu = ecarte = 0
    non = []
    lecture_loue = _comptes_lus(t_a1)
    lecture_prete = _comptes_lus(t_prete)
    lecture_sd = _comptes_lus(t_sd)

    def lue_par(lecteurs, compte):
        return any(_vise(l, compte) for l in lecteurs)

    for compte, axe, valeur in lignes_67:
        if lue_par(lecture_sd, compte):
            lu += valeur
            continue
        if axe == COMMUN:
            if compte in commun_a_repartir:
                for i in immeubles:
                    part = parts_communes[i.code].get(compte, 0)
                    if not part:
                        continue
                    if etats[i.code] == ETAT_IMMEUBLE_LOUE:
                        lu += part
                    else:
                        non.append(NonRattachee(compte, axe, part, f"A1 de l'immeuble {i.code} à renseigner"))
                reste = valeur - sum(parts_communes[i.code].get(compte, 0) for i in immeubles)
                if reste:
                    non.append(NonRattachee(compte, axe, reste, _motif_commun_sans_part(
                        motif_global, toutes_non_rattachees, cle_indefinie)))
            else:
                non.append(NonRattachee(compte, axe, valeur, "frais communs hors de la liste de la règle R-022 "
                                                             "(lignes 6, 8 et taxe foncière)"))
            continue
        code = immeuble_de(axe)
        if code is None:
            non.append(NonRattachee(compte, axe, valeur, _motif_sans_bien(compte, toutes_non_rattachees)))
            continue
        etat = etats[code]
        if etat == ETAT_IMMEUBLE_A_SERVIR:
            non.append(NonRattachee(compte, axe, valeur, f"A1 de l'immeuble {code} à renseigner"))
        elif etat == ETAT_IMMEUBLE_LOUE and lue_par(lecture_loue, compte):
            lu += valeur
        elif etat == ETAT_IMMEUBLE_PRETE and lue_par(lecture_prete, compte):
            ecarte += valeur
        else:
            non.append(NonRattachee(compte, axe, valeur, _motif_sans_bien(compte, False, hors_table=True)))
    return tuple(non), Bouclage(total, lu, ecarte, sum(n.centimes for n in non))

def _motif_commun_sans_part(motif_global, toutes_non_rattachees, cle_indefinie):
    if cle_indefinie:
        return "clé des loyers indéfinie"
    if motif_global or toutes_non_rattachees:
        return "frais communs sans immeuble qui les reçoive"
    return "frais communs sans immeuble loué pour les recevoir"

def _motif_sans_bien(compte, toutes_non_rattachees, hors_table=False):
    if compte.startswith('627'):
        return ("frais bancaires : couverts par le forfait (ligne 7) ; frais d'emprunt éventuels à isoler (ligne 17)")
    if hors_table:
        return "hors table : aucune case de l'annexe A1 ne lit ce compte"
    if toutes_non_rattachees:
        return "sans bien : balance sans axe et plusieurs immeubles prêtés"
    return "sans bien : la ligne n'est rattachée à aucun immeuble"

@dataclass(frozen=True)
class LigneComparaison:
    """Documentation retirée de la version publique."""
    portee: str
    cle: str
    case: str
    balance: object
    flux: object
    ecart: object
    classe: str
    raison: str = ''

@dataclass(frozen=True)
class ComparaisonDoubleCalcul:
    lignes: tuple
    decompte: object
    ecart_r5: object

def classer_ecart(valeur_balance, valeur_flux, seuil=SEUIL_ARRONDI_EUROS):
    """Documentation retirée de la version publique."""
    ecart = valeur_balance - valeur_flux
    if ecart == 0:
        return CLASSE_EGAL, 0
    if abs(ecart) <= seuil:
        return CLASSE_ARRONDI, ecart
    return CLASSE_A_EXPLIQUER, ecart

def comparer(resultat, flux):
    """Documentation retirée de la version publique."""
    lignes = []

    def ajouter(portee, cle, case, balance, valeur_flux):
        if balance is None:
            lignes.append(LigneComparaison(portee, cle, case, None, valeur_flux, None, CLASSE_NON_COMPARABLE,
                                           "sans équivalent côté balance (colonne « non ventilé (flux) » ou case absente)"))
        elif balance.etat in (A_SERVIR, VIDE, INCERTAIN):
            lignes.append(LigneComparaison(portee, cle, case, None, valeur_flux, None, CLASSE_NON_COMPARABLE,
                                           f"côté balance : case {balance.etat}"))
        elif valeur_flux is None:
            lignes.append(LigneComparaison(portee, cle, case, balance.valeur_euros, None, None, CLASSE_NON_COMPARABLE,
                                           "côté flux : sans équivalent"))
        else:
            classe, ecart = classer_ecart(balance.valeur_euros, valeur_flux)
            lignes.append(LigneComparaison(portee, cle, case, balance.valeur_euros, valeur_flux, ecart, classe))

    for case, valeur in flux.get('SD', {}).items():
        ajouter('SD', '', case, resultat.sd.get(case), valeur)
    for cle, cases in flux.get('A1', {}).items():
        for case, valeur in cases.items():
            ajouter('A1', cle, case, resultat.a1.get(cle, {}).get(case), valeur)
    colonnes = {str(c.id): c for c in resultat.a2}
    for cle, cases in flux.get('A2', {}).items():
        for case, valeur in cases.items():
            colonne = colonnes.get(str(cle))
            ajouter('A2', str(cle), case, None if colonne is None else colonne.cases.get(case), valeur)
    decompte = {classe: sum(1 for l in lignes if l.classe == classe) for classe in CLASSES_ECART}
    r5 = next((l.ecart for l in lignes if l.portee == 'SD' and l.case == 'R5'), None)
    return ComparaisonDoubleCalcul(tuple(lignes), MappingProxyType(decompte), r5)
