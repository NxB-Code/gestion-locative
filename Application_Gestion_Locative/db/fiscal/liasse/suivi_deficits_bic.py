"""Documentation retirée de la version publique."""
from dataclasses import dataclass
from types import MappingProxyType

from .declaration_2033 import OPTIONS, ErreurEntrees, eur
from .moteur import A_SERVIR, INCERTAIN, SERVI, ZERO, arrondir_euro

NATURES = ('lmnp', 'autre_bic_np', '')
NATURE_LMNP = 'lmnp'
NATURE_AUTRE_BIC_NP = 'autre_bic_np'
ORDRES = ('ancien', 'recent')
ID_DUREE_AUTRE = 'duree-6-ans'
ID_ORDRE_RECENT = 'ordre-recent-dabord'
VARIANTES_SUIVI = (ID_DUREE_AUTRE, ID_ORDRE_RECENT)
QUESTION_NATURE = 23
STATUT_REPORTABLE, STATUT_PERIME, STATUT_A_SERVIR = 'reportable', 'perime', 'a_servir'
CLASSE_EGAL, CLASSE_A_EXPLIQUER, CLASSE_NON_COMPARABLE = 'egal', 'a_expliquer', 'non_comparable'
CASE_DECLAREE_AUTRE = '5NF'
PHRASE_NATURE = "Indiquez la nature de ce déficit (location meublée ou autre)."
PRIERE_NATURE = "Indiquez la nature de ce déficit (location meublée ou autre) ; "
MOTIF_NATURE_INCONNUE = PRIERE_NATURE + "s'il n'est pas de location meublée, il a pu être imputé sur d'autres bénéfices."

def _centimes(valeur, nom, minimum=0):
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        raise ErreurEntrees(f"{nom} : centimes entiers attendus, reçu {valeur!r}")
    if valeur < minimum:
        raise ErreurEntrees(f"{nom} : valeur inférieure à {minimum} ({valeur})")
    return valeur

def _centimes_ou_none(valeur, nom):
    return None if valeur is None else _centimes(valeur, nom)

@dataclass(frozen=True)
class OrigineDeficit:
    """Documentation retirée de la version publique."""
    annee: int
    declare: object = None
    au: object = None
    nature: str = ''
    recalcule: object = None
    source: str = ''
    lisible: bool = True
    motif: str = ''

    def __post_init__(self):
        _centimes(self.annee, 'annee')
        _centimes_ou_none(self.declare, 'declare')
        if self.au is not None and _centimes(self.au, 'au', self.annee) < self.annee:
            raise ErreurEntrees(f"au : inférieur à l'année d'origine ({self.au})")
        if self.nature not in NATURES:
            raise ErreurEntrees(f"nature : {NATURES!r} attendu, reçu {self.nature!r}")
        if self.recalcule is not None:
            if not hasattr(self.recalcule, 'keys') or set(self.recalcule.keys()) != set(OPTIONS):
                raise ErreurEntrees(f"recalcule : clés {OPTIONS!r} attendues, reçu {self.recalcule!r}")
            object.__setattr__(self, 'recalcule', MappingProxyType(
                {o: _centimes_ou_none(self.recalcule[o], f"recalcule[{o}]") for o in OPTIONS}))
        for nom, valeur in (('source', self.source), ('motif', self.motif)):
            if not isinstance(valeur, str):
                raise ErreurEntrees(f"{nom} : texte attendu, reçu {valeur!r}")
        if not isinstance(self.lisible, bool):
            raise ErreurEntrees(f"lisible : booléen attendu, reçu {self.lisible!r}")

@dataclass(frozen=True)
class ParametresSuivi:
    """Documentation retirée de la version publique."""
    duree_lmnp: int
    duree_autre: int

    def __post_init__(self):
        for nom, valeur in (('duree_lmnp', self.duree_lmnp), ('duree_autre', self.duree_autre)):
            if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur <= 0:
                raise ErreurEntrees(f"{nom} : entier strictement positif attendu, reçu {valeur!r}")

@dataclass(frozen=True)
class LigneOrigine:
    annee: int
    nature: str
    debut: object
    statut: str
    echeance: int
    echeance_6ans: int
    etat: str
    motifs: tuple
    imputations: object
    solde_fin: object
    perdu_fin: object

    recalcule: object = None
    ecart: object = None
    classe: object = None

@dataclass(frozen=True)
class EcartSuivi:
    """Documentation retirée de la version publique."""
    code: str
    defaut: object
    variante: object
    ecart: object

@dataclass(frozen=True)
class SuiviDeficits:
    annee: int
    lignes: tuple
    annee_courante: object
    total_reportable: object
    total_reportable_6ans: object
    stock_fin: object
    etats: object
    variantes: object
    avertissements: tuple
    avertissement_borne: object
    variantes_actives: tuple = ()

def _declare_annee(origine, annee):
    """Documentation retirée de la version publique."""
    if origine is None or not origine.lisible or origine.au != annee:
        return None
    return origine.declare

def solde_debut(origine, annee, par_annee, echeance=None):
    """Documentation retirée de la version publique."""
    if not origine.lisible:
        return None, origine.motif or "origine illisible : à servir"
    if origine.declare is None or origine.au is None:
        return None, "solde déclaré inconnu : à servir"
    if origine.au == annee - 1:
        return origine.declare, ''
    if origine.au == annee and echeance == annee:

        if origine.nature == '':

            return None, (f"{PHRASE_NATURE} S'il n'est pas de location meublée, il ne peut plus être reporté après {annee} : "
                          f"saisissez alors son solde au 31/12/{annee - 1}.")
        return None, (f"Saisissez le solde du déficit de {origine.annee} au 31/12/{annee - 1}. Ce déficit ne peut plus être "
                      f"reporté après {annee} : son solde au 31/12/{annee} ne dit pas ce qu'il en restait avant.")
    if (origine.au == annee and echeance is not None and echeance > annee and (_declare_annee(par_annee.get(annee), annee) or 0) > 0):
        if origine.nature == NATURE_AUTRE_BIC_NP:

            return None, (f"Saisissez le solde du déficit de {origine.annee} au 31/12/{annee - 1}. Ce déficit a pu être imputé sur "
                          f"d'autres bénéfices du foyer pendant l'année.")
        if origine.nature == '':

            return origine.declare, MOTIF_NATURE_INCONNUE
        return origine.declare, ''
    motif = f"solde déclaré au 31/12/{origine.au} : mettre à jour le solde au 31/12/{annee - 1}"
    if origine.nature == '' and echeance is not None and echeance <= annee:

        motif += f". {PHRASE_NATURE}"
    return None, motif

def _comparer(declare, recalcule):
    """Documentation retirée de la version publique."""
    if declare is None or recalcule is None:
        return None, CLASSE_NON_COMPARABLE
    ecart = recalcule - declare
    return ecart, (CLASSE_EGAL if ecart == 0 else CLASSE_A_EXPLIQUER)

def _comparaison_origine(origine, annee):
    """Documentation retirée de la version publique."""
    declare = _declare_annee(origine, annee)
    sortie = {'recalcule': {}, 'ecart': {}, 'classe': {}}
    for b in OPTIONS:
        recalcule = None if origine is None or origine.recalcule is None else origine.recalcule[b]
        sortie['recalcule'][b] = recalcule
        sortie['ecart'][b], sortie['classe'][b] = _comparer(declare, recalcule)
    return sortie

def _duree(nature, parametres, variantes):
    if ID_DUREE_AUTRE in variantes and nature in ('', 'autre_bic_np'):
        return parametres.duree_autre
    return parametres.duree_lmnp

def _etat_origine(solde, nature, incertain=False):
    if solde is None:
        return A_SERVIR
    if incertain:
        return INCERTAIN
    if solde == 0:
        return ZERO
    return SERVI if nature == NATURE_LMNP else INCERTAIN

def _motif_nature(origine, parametres):
    a, b = parametres.duree_lmnp, parametres.duree_autre
    y = origine.annee
    if origine.nature == '':
        return (f"durée selon q. {QUESTION_NATURE} : {a} ans (CGI 156 I 1° ter, échéance {y + a}) ; si le déficit a été déclaré en "
                f"autres BIC non professionnels ({CASE_DECLAREE_AUTRE}), l'administration le suit sur {b} ans (5RN-5RW, échéance {y + b})")
    return (f"déclaré en autres BIC non professionnels : la loi donne {a} ans (156 I 1° ter) ; l'administration le suit sur {b} ans ; "
            f"rectification à voir (q. {QUESTION_NATURE})")

def _lignes(annee, par_annee, parametres, variantes):
    """Documentation retirée de la version publique."""
    sortie = []
    for y in range(annee - parametres.duree_lmnp, annee):
        o = par_annee.get(y)
        nature = '' if o is None else o.nature
        echeance = y + _duree(nature, parametres, variantes)
        incertain = False
        if o is None:
            solde, motif, motifs = None, '', ("origine absente : à servir (une année sans déficit se saisit à 0)",)
        else:

            echeance_solde = y + parametres.duree_lmnp
            if nature != NATURE_LMNP:
                echeance_solde = min(echeance_solde, y + parametres.duree_autre)
            solde, motif = solde_debut(o, annee, par_annee, echeance_solde)
            motifs = (motif,) if motif else ()
            incertain = motif == MOTIF_NATURE_INCONNUE
            if solde == 0 and nature == '' and not motif and o.au >= y + parametres.duree_autre:

                motifs = (f"{PHRASE_NATURE} S'il est de location meublée, il reste reportable {parametres.duree_lmnp} ans : vérifiez que ce "
                          f"solde de 0 n'est pas celui d'un suivi arrêté après {y + parametres.duree_autre}.",)
                incertain = True
            if solde is not None and nature != NATURE_LMNP and solde > 0:

                motifs = (_motif_nature(o, parametres),) + motifs if motif == MOTIF_NATURE_INCONNUE else motifs + (_motif_nature(o, parametres),)
        if echeance < annee:
            statut = STATUT_PERIME
        elif solde is None:
            statut = STATUT_A_SERVIR
        else:
            statut = STATUT_REPORTABLE
        sortie.append({'annee': y, 'nature': nature, 'debut': solde, 'statut': statut, 'echeance': echeance,
                       'echeance_6ans': y + parametres.duree_autre, 'etat': _etat_origine(solde, nature, incertain), 'motifs': motifs,
                       'comparaison': _comparaison_origine(o, y)})
    return sortie

def _total(lignes):
    if any(l['statut'] == STATUT_A_SERVIR for l in lignes):
        return None
    return sum(l['debut'] for l in lignes if l['statut'] == STATUT_REPORTABLE)

def _imputer(reportables, benefice, ordre):
    """Documentation retirée de la version publique."""
    sortie, reste = {}, benefice
    for y, solde in sorted(reportables, reverse=(ordre == 'recent')):
        imputee = min(solde, reste)
        sortie[y] = imputee
        reste -= imputee
    return sortie

def _etat_montant(valeur, incertain):
    if valeur is None:
        return A_SERVIR
    if incertain:
        return INCERTAIN
    return ZERO if valeur == 0 else SERVI

def _avertissement_imposable(imputees_non_lmnp):
    """Documentation retirée de la version publique."""
    if not imputees_non_lmnp:
        return None
    annees = sorted(imputees_non_lmnp)
    total = sum(imputees_non_lmnp.values())
    accord = 'déclaré' if len(annees) == 1 else 'déclarés'
    return f"{eur(arrondir_euro(total))} imposables si {'/'.join(str(a) for a in annees)} {accord} en {CASE_DECLAREE_AUTRE}"

def _calcul(annee, par_annee, parametres, resultat_annee, ordre, variantes, bornes_incertaines=()):
    lignes = _lignes(annee, par_annee, parametres, variantes)
    total = _total(lignes)
    inconnu = total is None
    origine_n = par_annee.get(annee)
    declare_n = _declare_annee(origine_n, annee)
    nature_n = '' if origine_n is None else origine_n.nature
    reportables = [(l['annee'], l['debut']) for l in lignes if l['statut'] == STATUT_REPORTABLE]
    nature = {l['annee']: l['nature'] for l in lignes}
    resultat_annee = resultat_annee or {}
    par_borne, etats, stock_fin, avertissement_borne = {}, {}, {}, {}
    courante = {'recalcule': {}, 'ecart': {}, 'classe': {}}
    for b in OPTIONS:
        x = resultat_annee.get(b)
        recalcule = None if x is None else max(0, -x) * 100
        courante['recalcule'][b] = recalcule
        courante['ecart'][b], courante['classe'][b] = _comparer(declare_n, recalcule)
        if inconnu or x is None:
            par_borne[b] = None
            etats[b] = {'imputation': A_SERVIR, 'benefice_net': A_SERVIR, 'stock_fin': A_SERVIR}
            stock_fin[b] = None
            avertissement_borne[b] = None
            continue
        benefice = max(0, x) * 100
        imputes = _imputer(reportables, benefice, ordre)
        fin = {y: s - imputes[y] for y, s in reportables}
        perdu = {l['annee']: (fin[l['annee']] if l['statut'] == STATUT_REPORTABLE and l['echeance'] == annee else 0) for l in lignes}
        stock_fin[b] = sum(fin[y] - perdu[y] for y in fin) + recalcule
        imputes_non_lmnp = {y: v for y, v in imputes.items() if v > 0 and nature[y] != NATURE_LMNP}
        reste_non_lmnp = any(fin[y] - perdu[y] > 0 and nature[y] != NATURE_LMNP for y in fin) or (
            recalcule > 0 and nature_n != NATURE_LMNP)
        impute_total = sum(imputes.values())
        net = benefice - impute_total
        borne_incertaine = b in bornes_incertaines
        etats[b] = {'imputation': _etat_montant(impute_total, bool(imputes_non_lmnp) or borne_incertaine),
                    'benefice_net': _etat_montant(net, bool(imputes_non_lmnp) or borne_incertaine),
                    'stock_fin': _etat_montant(stock_fin[b], bool(imputes_non_lmnp) or reste_non_lmnp or borne_incertaine)}
        avertissement_borne[b] = _avertissement_imposable({y: imputes[y] for y in imputes_non_lmnp})
        par_borne[b] = {'imputes': imputes, 'fin': fin, 'perdu': perdu, 'net': net}

    if inconnu or not declare_n:
        stock_fin['declare'] = None
        etats['declare'] = A_SERVIR
    else:
        restes = {l['annee']: l['debut'] - (l['debut'] if l['echeance'] == annee else 0) for l in lignes
                  if l['statut'] == STATUT_REPORTABLE}
        stock_fin['declare'] = sum(restes.values()) + declare_n
        non_lmnp = any(v > 0 and nature[y] != NATURE_LMNP for y, v in restes.items()) or nature_n != NATURE_LMNP
        etats['declare'] = _etat_montant(stock_fin['declare'], non_lmnp)
    courante.update({'annee': annee, 'declare': declare_n, 'nature': nature_n})
    return {'lignes': lignes, 'total': total, 'par_borne': par_borne, 'etats': etats, 'stock_fin': stock_fin,
            'avertissement_borne': avertissement_borne, 'courante': courante}

def _ecarts(base, alt):
    """Documentation retirée de la version publique."""
    sortie = []

    def noter(code, a, v):
        if a != v:
            sortie.append(EcartSuivi(code, a, v, None if a is None or v is None or not isinstance(a, int) else v - a))

    noter('total_reportable', base['total'], alt['total'])
    for cle in (*OPTIONS, 'declare'):
        noter(f"stock_fin:{cle}", base['stock_fin'][cle], alt['stock_fin'][cle])
    for lb, la in zip(base['lignes'], alt['lignes']):
        noter(f"statut:{lb['annee']}", lb['statut'], la['statut'])
        for b in OPTIONS:
            pb, pa = base['par_borne'][b], alt['par_borne'][b]
            for nom in ('imputes', 'fin', 'perdu'):
                noter(f"{nom}:{lb['annee']}:{b}", None if pb is None else pb[nom].get(lb['annee']),
                      None if pa is None else pa[nom].get(la['annee']))
    return tuple(sortie)

def _construire(annee, calcul, total_6ans, variantes, avertissements, actives):
    lignes = []
    for l in calcul['lignes']:
        y = l['annee']
        lignes.append(LigneOrigine(
            annee=y, nature=l['nature'], debut=l['debut'], statut=l['statut'], echeance=l['echeance'],
            echeance_6ans=l['echeance_6ans'], etat=l['etat'], motifs=tuple(l['motifs']),
            imputations=MappingProxyType({b: calcul['par_borne'][b]['imputes'].get(y, 0) for b in OPTIONS
                                          if calcul['par_borne'][b] is not None}),
            solde_fin=MappingProxyType({b: (None if calcul['par_borne'][b] is None else calcul['par_borne'][b]['fin'].get(y))
                                        for b in OPTIONS}),
            perdu_fin=MappingProxyType({b: calcul['par_borne'][b]['perdu'].get(y, 0) for b in OPTIONS
                                        if calcul['par_borne'][b] is not None}),
            recalcule=MappingProxyType(l['comparaison']['recalcule']), ecart=MappingProxyType(l['comparaison']['ecart']),
            classe=MappingProxyType(l['comparaison']['classe'])))
    courante = {k: (MappingProxyType(v) if isinstance(v, dict) else v) for k, v in calcul['courante'].items()}
    return SuiviDeficits(
        annee=annee, lignes=tuple(lignes), annee_courante=MappingProxyType(courante), total_reportable=calcul['total'],
        total_reportable_6ans=total_6ans, stock_fin=MappingProxyType(calcul['stock_fin']),
        etats=MappingProxyType({k: (MappingProxyType(v) if isinstance(v, dict) else v) for k, v in calcul['etats'].items()}),
        variantes=MappingProxyType(variantes), avertissements=tuple(avertissements),
        avertissement_borne=MappingProxyType(calcul['avertissement_borne']), variantes_actives=tuple(actives))

def _suivi_a_servir(annee, motif):
    vide = {'lignes': [], 'total': None, 'par_borne': {b: None for b in OPTIONS}, 'stock_fin': {**{b: None for b in OPTIONS}, 'declare': None},
            'etats': {**{b: {'imputation': A_SERVIR, 'benefice_net': A_SERVIR, 'stock_fin': A_SERVIR} for b in OPTIONS},
                      'declare': A_SERVIR},
            'avertissement_borne': {b: None for b in OPTIONS},
            'courante': {'annee': annee, 'declare': None, 'nature': '', 'recalcule': {b: None for b in OPTIONS},
                         'ecart': {b: None for b in OPTIONS}, 'classe': {b: CLASSE_NON_COMPARABLE for b in OPTIONS}}}
    return _construire(annee, vide, None, {}, (motif,), ())

def calculer_suivi(annee, origines, parametres, resultat_annee=None, ordre='ancien', variantes_actives=(), bornes_incertaines=()):
    """Documentation retirée de la version publique."""
    _centimes(annee, 'annee')
    mauvaises = [b for b in bornes_incertaines if b not in OPTIONS]
    if mauvaises:
        raise ErreurEntrees(f"bornes_incertaines : {OPTIONS!r} attendu, reçu {mauvaises!r}")
    bornes_incertaines = tuple(bornes_incertaines)
    if ordre not in ORDRES:
        raise ErreurEntrees(f"ordre : {ORDRES!r} attendu, reçu {ordre!r}")
    inconnues = [v for v in variantes_actives if v not in VARIANTES_SUIVI]
    if inconnues:
        raise ErreurEntrees(f"variante inconnue : {inconnues!r}")
    par_annee = {}
    for o in origines:
        if not isinstance(o, OrigineDeficit):
            raise ErreurEntrees(f"origines : OrigineDeficit attendu, reçu {o!r}")
        if o.annee in par_annee:
            raise ErreurEntrees(f"origines : année {o.annee} en double")
        par_annee[o.annee] = o
    if parametres is None:
        return _suivi_a_servir(annee, "durées de report non établies (table 2042 C PRO du millésime absente) : suivi à servir")
    if not isinstance(parametres, ParametresSuivi):
        raise ErreurEntrees(f"parametres : ParametresSuivi ou None attendu, reçu {parametres!r}")
    actives = tuple(variantes_actives)
    ordre_effectif = 'recent' if ordre == 'recent' or ID_ORDRE_RECENT in actives else 'ancien'
    calcul = _calcul(annee, par_annee, parametres, resultat_annee, ordre_effectif, actives, bornes_incertaines)
    total_6ans = _total(_lignes(annee, par_annee, parametres, (ID_DUREE_AUTRE,)))
    defaut = _calcul(annee, par_annee, parametres, resultat_annee, 'ancien', (), bornes_incertaines)
    variantes = {
        ID_DUREE_AUTRE: _ecarts(defaut, _calcul(annee, par_annee, parametres, resultat_annee, 'ancien', (ID_DUREE_AUTRE,),
                                                bornes_incertaines)),
        ID_ORDRE_RECENT: _ecarts(defaut, _calcul(annee, par_annee, parametres, resultat_annee, 'recent', (), bornes_incertaines)),
    }
    avertissements = [f"borne ({b}) : {t}" for b, t in calcul['avertissement_borne'].items() if t]
    for l in calcul['lignes']:
        comp = l['comparaison']
        for b in OPTIONS:
            if comp['classe'][b] == CLASSE_A_EXPLIQUER:
                declare = _declare_annee(par_annee.get(l['annee']), l['annee'])
                avertissements.append(
                    f"origine {l['annee']} : déficit déclaré {eur(arrondir_euro(declare))}, recalculé {eur(arrondir_euro(comp['recalcule'][b]))} "
                    f"(option {b}) : à expliquer ; le logiciel ne corrige jamais le déclaré")
    inconnues_fenetre = [str(l['annee']) for l in calcul['lignes'] if l['statut'] == STATUT_A_SERVIR]
    if inconnues_fenetre:
        avertissements.append("origines à servir (absentes, illisibles ou de solde inconnu) : " + ', '.join(inconnues_fenetre)
                              + " : le total reportable reste à servir, jamais 0")
    return _construire(annee, calcul, total_6ans, variantes, avertissements, actives)
