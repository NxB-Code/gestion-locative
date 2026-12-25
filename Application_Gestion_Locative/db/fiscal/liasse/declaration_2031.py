"""Documentation retirée de la version publique."""
import re
from dataclasses import dataclass
from types import MappingProxyType

from .declaration_2033 import OPTIONS, QUESTION_OPTION, ErreurEntrees, _a_servir, _avertir, _incertain, _rc, eur
from .declaration_2033de import (
    CASES_CADRE_III_2033C, MOIS_PAR_AN, _case_sans_valeur, _cases_de, durees_civiles, etat_non_affiliation, mois_exercice,
    recettes_2033b,
)
from .moteur import A_SERVIR, INCERTAIN, SERVI, VIDE, ZERO, arrondir_euro, calculer, combiner
from .suivi_deficits_bic import ParametresSuivi

ID_NOTICE_330_350 = 'notice-330-350'
ID_DUREE_AUTRE = 'duree-6-ans'
VARIANTES_2031 = (ID_NOTICE_330_350,)
LIGNE_DUREE_LMNP, LIGNE_DUREE_AUTRE = 'RDUREE-LMNP', 'RDUREE-AUTRE'
ETATS_TEXTE = ('servi', 'zero', 'vide', 'a_servir', 'incertain')
ACTIVITE_LMNP = "Location meublée non professionnelle"
MOTIF_OPTION = f"option de l'art. 39 C non choisie (R-025, question {QUESTION_OPTION}) : les deux bornes (a) et (c) sont rendues"
MOTIF_REGIME = "régime simplifié d'imposition supposé (liasse 2033) ; sous-régime à vérifier"
DECLARANTS = ('1', '2', 'pac')

CASES_DEPENDANT_DE_L_OPTION = ('C1-BENEFICE', 'C1-DEFICIT', 'C3-COL1', 'C3-COL2', 'C4-BENEFICE', 'C4-DEFICIT', 'C7A', 'C7B',
                               'BIS-I-LMNP-B', 'BIS-I-LMNP-D', 'BIS-I-TOTAL-B', 'BIS-I-TOTAL-D')
CASES_CONTROLE_C7 = ('C7A', 'C7B', 'C4-BENEFICE', 'C4-DEFICIT')
CASES_NUL_SI_ABSENT = ('C2A', 'C2B', 'C2D')
CASES_NUL_SI_CESSION = ('C4TER-E', 'C4TER-F', 'C5-PARTICULIERS', 'C5-EXONEREES', 'C5-BIS', 'C5-TER', 'C5-LT128', 'C5-DIFFEREE',
                        'C7-PVCT', 'C7-MVCT', 'C7-PVLT128')
CASES_DONT_NUL_342 = ('C6-44SEXIES', 'C6-ZRR', 'C6-ZFANG', 'C6-AUTRES', 'C6-ZFU', 'C6-ZRD', 'C6-JEI', 'C6-BUD', 'C6-ZDP', 'C6-FRR',
                      'C6-EXO-PV128', 'C7-EXO-BNP')
CASES_NON_AFFILIE_2031 = ('BIS-I-COTIS-B', 'BIS-I-COTIS-D')

COLONNES_2042 = {'benefice': ('5NA', '5OA', '5PA'), 'deficit': ('5NY', '5OY', '5PY'), 'duree': ('5CD', '5DD', '5FD')}
CASES_NON_AFFILIE_2042 = ('5NM', '5OM', '5PM', '5WE', '5XE', '5YE')
CASES_ANTERIEURS_2042 = ('5GA', '5GB', '5GC', '5GD', '5GE', '5GF', '5GG', '5GH', '5GI', '5GJ')
_ANNEE_LIBELLE = re.compile(r': (\d{4})$')
_SIREN = re.compile(r'[0-9]{9}')
_ISO = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')

@dataclass(frozen=True)
class Identification2031:
    """Documentation retirée de la version publique."""
    denomination: object = None
    adresse: object = None
    siren: object = None

    def __post_init__(self):
        for nom, valeur in (('denomination', self.denomination), ('adresse', self.adresse), ('siren', self.siren)):
            if valeur is not None and not isinstance(valeur, str):
                raise ErreurEntrees(f"identification.{nom} : texte ou None attendu, reçu {valeur!r}")

@dataclass(frozen=True)
class CaseTexte:
    """Documentation retirée de la version publique."""
    case: str
    libelle: str
    valeur: object
    etat: str
    regle: str
    degre: str
    avertissements: tuple = ()

    def __post_init__(self):
        if self.etat not in ETATS_TEXTE:
            raise ErreurEntrees(f"état inconnu « {self.etat} »")
        if self.etat in (VIDE, A_SERVIR) and self.valeur is not None:
            raise ErreurEntrees("une case à servir ou vide n'a pas de valeur")
        object.__setattr__(self, 'avertissements', tuple(self.avertissements))

@dataclass(frozen=True)
class EcartCase2031:
    code: str
    defaut: object
    variante: object
    ecart: object

@dataclass(frozen=True)
class Resultat2031:
    """Documentation retirée de la version publique."""
    annee: int
    millesime: int
    option: object
    cases: object
    bornes: object
    recettes: object
    controles: object
    variantes: object
    avertissements: tuple

@dataclass(frozen=True)
class Resultat2042:
    """Documentation retirée de la version publique."""
    annee: int
    millesime: int
    cases: object
    lignes: object
    bornes: object
    comparaison_declare: object
    avertissements: tuple

def _texte(ligne, valeur, etat, motif=None, degre=None):
    avert = () if motif is None else (motif,)
    return CaseTexte(ligne.case, ligne.libelle, valeur, etat, ligne.regle, degre or ligne.degre, avert)

def _copie(table, code, source, motif="valeur de la 2033-B à servir"):
    """Documentation retirée de la version publique."""
    ligne = table.ligne(code, 'N')
    if source is None or source.etat == A_SERVIR:
        return _a_servir(ligne, source.avertissements[0] if source is not None and source.avertissements else motif)
    return _rc(ligne, source.etat, source.valeur_centimes, source.valeur_euros, avertissements=source.avertissements)

def _somme(table, code, termes):
    """Documentation retirée de la version publique."""
    ligne = table.ligne(code, 'N')
    return combiner([c for _, c in termes], [s for s, _ in termes], case=code, colonne='N', libelle=ligne.libelle, regle=ligne.regle,
                    degre=ligne.degre)

def _ligne4(table, code, col1, col2, positif):
    """Documentation retirée de la version publique."""
    ligne = table.ligne(code, 'N')
    if A_SERVIR in (col1.etat, col2.etat):
        return _a_servir(ligne, "colonne 1 ou colonne 2 de la ligne 3 à servir")
    if col1.valeur_euros is None or col2.valeur_euros is None:
        return _rc(ligne, INCERTAIN)
    ecart = col1.valeur_euros - col2.valeur_euros
    valeur = max(0, ecart if positif else -ecart)
    etat = INCERTAIN if INCERTAIN in (col1.etat, col2.etat) else (ZERO if valeur == 0 else SERVI)

    motifs = tuple(dict.fromkeys((*col1.avertissements, *col2.avertissements))) if etat == INCERTAIN else ()
    return _rc(ligne, etat, euros=valeur, avertissements=motifs)

def _controle_c7(cases):
    """Documentation retirée de la version publique."""
    a, b, c4b, c4d = (cases[c] for c in CASES_CONTROLE_C7)
    if any(x.valeur_euros is None for x in (a, b, c4b, c4d)):
        return cases, {'tient': None, 'ecart_a': None, 'ecart_b': None}
    ecart_a, ecart_b = a.valeur_euros - c4b.valeur_euros, b.valeur_euros - c4d.valeur_euros
    controle = {'tient': ecart_a <= 0 and ecart_b <= 0, 'ecart_a': ecart_a, 'ecart_b': ecart_b}
    if controle['tient']:
        return cases, controle
    sortie = dict(cases)
    motif = (f"ligne 7 (dont BIC non professionnels) supérieure à la ligne 4 : écart de {eur(max(ecart_a, ecart_b))} à expliquer")
    for code in CASES_CONTROLE_C7:
        sortie[code] = _incertain(sortie[code], motif)
    return sortie, controle

def cases_dependantes(table, borne, c2_total, cotis_b=None, cotis_d=None):
    """Documentation retirée de la version publique."""
    b = borne or {}
    c = {'C1-BENEFICE': _copie(table, 'C1-BENEFICE', b.get('370')), 'C1-DEFICIT': _copie(table, 'C1-DEFICIT', b.get('372'))}
    c['C3-COL1'] = _copie(table, 'C3-COL1', c['C1-BENEFICE'])
    c['C3-COL2'] = _somme(table, 'C3-COL2', [(1, c['C1-DEFICIT']), (1, c2_total)])
    c['C4-BENEFICE'] = _ligne4(table, 'C4-BENEFICE', c['C3-COL1'], c['C3-COL2'], True)
    c['C4-DEFICIT'] = _ligne4(table, 'C4-DEFICIT', c['C3-COL1'], c['C3-COL2'], False)

    c['BIS-I-LMNP-B'] = _copie(table, 'BIS-I-LMNP-B', c['C4-BENEFICE'])
    c['BIS-I-LMNP-D'] = _copie(table, 'BIS-I-LMNP-D', c['C4-DEFICIT'])
    for suffixe, cotis in (('B', cotis_b), ('D', cotis_d)):
        lignes_ = [c[f'BIS-I-LMNP-{suffixe}']] + ([cotis] if cotis is not None and cotis.etat != VIDE else [])
        c[f'BIS-I-TOTAL-{suffixe}'] = _somme(table, f'BIS-I-TOTAL-{suffixe}', [(1, x) for x in lignes_])
    c['C7A'] = _copie(table, 'C7A', c['BIS-I-TOTAL-B'])
    c['C7B'] = _copie(table, 'C7B', c['BIS-I-TOTAL-D'])
    return _controle_c7(c)

def _neutralisee(borne, c2_total, table, cotis_b, cotis_d):
    """Documentation retirée de la version publique."""
    cases_defaut, _ = cases_dependantes(table, borne, c2_total, cotis_b, cotis_d)
    nul = _rc(table.ligne('C1-BENEFICE', 'N'), ZERO, 0)
    x = cases_defaut['BIS-I-LMNP-B'], cases_defaut['BIS-I-LMNP-D']
    c = dict(cases_defaut)
    c['C1-BENEFICE'] = _copie(table, 'C1-BENEFICE', nul if x[0].etat != A_SERVIR else None)
    c['C1-DEFICIT'] = _copie(table, 'C1-DEFICIT', _rc(table.ligne('C1-DEFICIT', 'N'), ZERO, 0) if x[1].etat != A_SERVIR else None)
    c['C3-COL1'] = _copie(table, 'C3-COL1', c['C1-BENEFICE'])
    c['C3-COL2'] = _somme(table, 'C3-COL2', [(1, c['C1-DEFICIT']), (1, c2_total)])
    c['C4-BENEFICE'] = _ligne4(table, 'C4-BENEFICE', c['C3-COL1'], c['C3-COL2'], True)
    c['C4-DEFICIT'] = _ligne4(table, 'C4-DEFICIT', c['C3-COL1'], c['C3-COL2'], False)
    cases, controle = _controle_c7(c)
    brutes = {}
    for case, positif in (('330', False), ('350', True)):
        source = (borne or {}).get('354' if not positif else '352')
        brutes[case] = None if source is None or source.valeur_euros is None else source.valeur_euros
    return cases, controle, brutes

def _ecarts(defaut, alternative, codes):
    sortie = []
    for code in codes:
        d, a = defaut[code], alternative[code]
        if d.valeur_euros == a.valeur_euros:
            continue
        ecart = None if d.valeur_euros is None or a.valeur_euros is None else a.valeur_euros - d.valeur_euros
        sortie.append(EcartCase2031(code, d.valeur_euros, a.valeur_euros, ecart))
    return tuple(sortie)

def parametres_suivi(tables_m):
    """Documentation retirée de la version publique."""
    table = (tables_m or {}).get('2042')
    if table is None or (LIGNE_DUREE_LMNP, 'N') not in table or (LIGNE_DUREE_AUTRE, 'N') not in table:
        return None
    return ParametresSuivi(table.ligne(LIGNE_DUREE_LMNP, 'N').valeur_forcee, table.ligne(LIGNE_DUREE_AUTRE, 'N').valeur_forcee)

def _tout_a_servir(entrees, millesime, tables):
    motif = f"table 2031 du millésime {millesime} non établie : rubrique à servir"
    source = max(tables) if tables else None
    avertissements = [motif]
    cases = {}
    if source is None or '2031' not in tables[source]:
        avertissements.append("aucune table 2031 disponible : formulaire vide")
    else:
        avertissements.append(f"codes lus de la table du millésime {source}, à titre de liste seulement : aucune valeur")
        cases = {c: _a_servir(tables[source]['2031'].ligne(c, 'N'), motif) for c in _cases_de(tables[source]['2031'])}
    return Resultat2031(annee=entrees.annee, millesime=millesime, option=entrees.option_39c, cases=MappingProxyType(cases),
                        bornes=MappingProxyType({}), recettes=None, controles=MappingProxyType({}),
                        variantes=MappingProxyType({}), avertissements=tuple(avertissements))

def _identification(table, ident):
    ident = ident or Identification2031()
    sortie = {}
    for code, valeur in (('A-DENOMINATION', ident.denomination), ('A-ADRESSE', ident.adresse)):
        ligne = table.ligne(code, 'N')
        texte = (valeur or '').strip()
        sortie[code] = _texte(ligne, texte, SERVI) if texte else _texte(ligne, None, A_SERVIR, "texte absent : à servir")
    ligne = table.ligne('A-SIREN', 'N')
    siren = (ident.siren or '').replace(' ', '')
    if _SIREN.fullmatch(siren):
        sortie['A-SIREN'] = _texte(ligne, siren, SERVI)
    else:
        sortie['A-SIREN'] = _texte(ligne, None, A_SERVIR, "SIREN illisible : 9 chiffres attendus" if siren else "SIREN absent : à servir")
    return sortie

def _nul_si_absent(table, brut):
    """Documentation retirée de la version publique."""
    sortie = {}
    for code in CASES_NUL_SI_ABSENT:
        rc = brut[code]
        if rc.etat == ZERO and not any(m for _, _, m in rc.comptes_sources):
            sortie[code] = rc
        else:
            sortie[code] = _a_servir(table.ligne(code, 'N'), "revenus mobiliers (compte 76) présents : ventilation exonérés / soumis inconnue")
    return sortie

def _nul_si_cession(table, resultat2033):
    cadre = [resultat2033.c.get(c) for c in CASES_CADRE_III_2033C]
    sans_cession = bool(resultat2033.c) and all(x is not None and x.etat == ZERO for x in cadre)
    sortie = {}
    for code in CASES_NUL_SI_CESSION:
        ligne = table.ligne(code, 'N')
        sortie[code] = (_rc(ligne, ZERO, 0, avertissements=("aucune cession constatée dans le cadre III de la 2033-C (R-030)",))
                        if sans_cession else _a_servir(ligne, "cession ou cadre III de la 2033-C à servir (R-030)"))
    return sortie

def _dont_nul_342(table, resultat2033):
    mere = resultat2033.b.get('342')
    sortie = {}
    for code in CASES_DONT_NUL_342:
        ligne = table.ligne(code, 'N')
        if mere is not None and mere.etat == ZERO:
            sortie[code] = _rc(ligne, ZERO, 0, avertissements=("dont : mère 342 de la 2033-B à zéro",))
        else:
            sortie[code] = _a_servir(ligne, "dont : le logiciel ne sait pas ventiler la mère 342 (non nulle ou à servir)")
    return sortie

def calculer_2031(entrees2033, resultat2033, identification, tables, variantes_actives=(), bornes_variantes=None):
    """Documentation retirée de la version publique."""
    inconnues = [v for v in variantes_actives if v not in VARIANTES_2031]
    if inconnues:
        raise ErreurEntrees(f"variante inconnue : {inconnues!r}")
    millesime = entrees2033.annee + 1
    tables_m = tables.get(millesime) if tables else None
    if tables_m is None or '2031' not in tables_m:
        return _tout_a_servir(entrees2033, millesime, tables)
    table = tables_m['2031']
    brut = {code: rc for (code, _), rc in calculer(table, entrees2033.balance).items()}
    cases = dict(brut)
    cases.update(_nul_si_absent(table, brut))
    cases['C2C'] = combiner([cases['C2A'], cases['C2B']], [1, -1], case='C2C', libelle=table.ligne('C2C', 'N').libelle,
                            regle=table.ligne('C2C', 'N').regle, degre=table.ligne('C2C', 'N').degre)
    cases['C2-TOTAL'] = _somme(table, 'C2-TOTAL', [(1, cases['C2C']), (1, cases['C2D'])])
    cases.update(_nul_si_cession(table, resultat2033))
    cases.update(_dont_nul_342(table, resultat2033))
    recettes = recettes_2033b(resultat2033)
    etat_aff, motif_aff = etat_non_affiliation(recettes, tables_m)
    cotis = {code: _rc(table.ligne(code, 'N'), etat_aff, avertissements=(motif_aff,)) for code in CASES_NON_AFFILIE_2031}
    cases.update(cotis)
    cases.update(_identification(table, identification))
    cases['EXO-DEBUT'] = _texte(table.ligne('EXO-DEBUT', 'N'), entrees2033.exercice_debut, SERVI)
    cases['EXO-FIN'] = _texte(table.ligne('EXO-FIN', 'N'), entrees2033.exercice_fin, SERVI)
    cases['REGIME'] = _texte(table.ligne('REGIME', 'N'), 'coche', INCERTAIN, MOTIF_REGIME)
    cases['B-ACTIVITES'] = _texte(table.ligne('B-ACTIVITES', 'N'), ACTIVITE_LMNP, SERVI)

    bornes_2033 = dict(resultat2033.option_39c['bornes'])
    c2, cb, cd = cases['C2-TOTAL'], cotis['BIS-I-COTIS-B'], cotis['BIS-I-COTIS-D']
    bornes, controles, neutralisees = {}, {}, {}
    variantes = {ID_NOTICE_330_350: {}, ID_DUREE_AUTRE: {}}
    for o in OPTIONS:
        borne = bornes_2033.get(o)
        bornes[o], controles[o] = cases_dependantes(table, borne, c2, cb, cd)
        neutralisees[o] = _neutralisee(borne, c2, table, cb, cd)
        n_cases, n_controle, brutes = neutralisees[o]
        ecarts = list(_ecarts(bornes[o], n_cases, CASES_DEPENDANT_DE_L_OPTION))
        for case, source in (('330', resultat2033.b.get('330')), ('350', (borne or {}).get('350'))):
            if source is not None and source.valeur_euros is not None and brutes[case]:
                ecarts.append(EcartCase2031(case, source.valeur_euros, source.valeur_euros + brutes[case], brutes[case]))
        variantes[ID_NOTICE_330_350][o] = {'ecarts': tuple(ecarts), 'controle_c7': n_controle}
        alt = (bornes_variantes or {}).get(ID_DUREE_AUTRE)
        if alt is not None and o in alt:
            d6, _ = cases_dependantes(table, alt[o], c2, cb, cd)
            variantes[ID_DUREE_AUTRE][o] = {'ecarts': _ecarts(bornes[o], d6, CASES_DEPENDANT_DE_L_OPTION)}
    option = entrees2033.option_39c
    avertissements = []
    if option is None:
        for code in CASES_DEPENDANT_DE_L_OPTION:
            cases[code] = _a_servir(table.ligne(code, 'N'), MOTIF_OPTION)
        avertissements.append(MOTIF_OPTION)
    elif ID_NOTICE_330_350 in variantes_actives:
        cases.update(neutralisees[option][0])
        controles[option] = neutralisees[option][1]
        avertissements.append(f"variante {ID_NOTICE_330_350} active : 2033-B présentée neutralisée (330 / 350), 7a et 7b inchangés")
    else:
        cases.update(bornes[option])
    return Resultat2031(
        annee=entrees2033.annee, millesime=millesime, option=option, cases=MappingProxyType(cases),
        bornes=MappingProxyType({o: MappingProxyType(c) for o, c in bornes.items()}), recettes=recettes,
        controles=MappingProxyType({'c7_dans_c4': MappingProxyType(controles)}),
        variantes=MappingProxyType({k: MappingProxyType(v) for k, v in variantes.items()}), avertissements=tuple(avertissements))

def _colonnes(table, groupe, ligne, declarant, nom_ligne):
    """Documentation retirée de la version publique."""
    codes = COLONNES_2042[groupe]
    sortie = {}
    if declarant is None:
        if ligne.valeur_euros is None:
            montant = "à servir"
        else:
            montant = f"{ligne.valeur_euros} mois" if groupe == 'duree' else eur(ligne.valeur_euros)
        motif = (f"colonne du déclarant à servir (déclarant 1 : {codes[0]} ; déclarant 2 : {codes[1]} ; personne à charge : {codes[2]}) ; "
                 f"montant de la ligne {nom_ligne} : {montant}")
        for code in codes:
            sortie[code] = _a_servir(table.ligne(code, 'N'), motif)
        return sortie
    choisi = codes[DECLARANTS.index(declarant)]
    for code in codes:
        ligne_t = table.ligne(code, 'N')
        if code == choisi:
            sortie[code] = (_a_servir(ligne_t, "ligne à servir") if ligne.etat == A_SERVIR else
                            _rc(ligne_t, ligne.etat, ligne.valeur_centimes, ligne.valeur_euros, avertissements=ligne.avertissements))
        else:
            sortie[code] = _rc(ligne_t, VIDE, avertissements=(f"colonne d'un autre déclarant : le déclarant est {declarant}",))
    return sortie

def _annees_5g(table, annee, duree):
    """Documentation retirée de la version publique."""
    lues = {}
    for code in CASES_ANTERIEURS_2042:
        trouve = _ANNEE_LIBELLE.search(table.ligne(code, 'N').libelle)
        if trouve is None:
            return None
        lues[code] = int(trouve.group(1))
    if sorted(lues.values()) != list(range(annee - duree, annee)):
        return None
    return lues

def _classe_comparaison(suivi, borne):
    c = suivi.annee_courante
    declare, recalcule = c['declare'], c['recalcule'][borne]
    texte = None
    if c['classe'][borne] == 'a_expliquer':
        texte = (f"écart entre le déficit déclaré ({eur(arrondir_euro(declare))}) et le déficit recalculé "
                 f"({eur(arrondir_euro(recalcule))}, option {borne}) : à expliquer ; une rectification passe par une réclamation "
                 "(renvoi R-14) ; le logiciel ne corrige jamais le déclaré")
    return {'declare': declare, 'recalcule': recalcule, 'ecart': c['ecart'][borne], 'classe': c['classe'][borne], 'explication': texte}

def calculer_2042cpro(resultat2031, suivi, tables, declarant=None):
    """Documentation retirée de la version publique."""
    if declarant is not None and declarant not in DECLARANTS:
        raise ErreurEntrees(f"declarant : None ou {DECLARANTS!r} attendu, reçu {declarant!r}")
    tables_m = tables.get(resultat2031.millesime) if tables else None
    exo = resultat2031.cases.get('EXO-DEBUT')
    sans_2031 = 'C7A' not in resultat2031.cases or exo is None or exo.etat == A_SERVIR
    if tables_m is None or '2042' not in tables_m or sans_2031:
        if tables_m is not None and '2042' in tables_m:
            motif = f"table 2031 du millésime {resultat2031.millesime} non établie : la 2042 C PRO en dépend, case à servir"
            source = resultat2031.millesime
        else:
            motif = f"table 2042 C PRO du millésime {resultat2031.millesime} non établie : case à servir"
            source = max(tables) if tables else None
        cases = ({} if source is None or '2042' not in tables[source] else
                 {c: _case_sans_valeur(c, A_SERVIR, motif) for c in _cases_de(tables[source]['2042'])})
        return Resultat2042(resultat2031.annee, resultat2031.millesime, MappingProxyType(cases), MappingProxyType({}),
                            MappingProxyType({}), MappingProxyType({}), (motif,))
    table = tables_m['2042']
    brut = {code: rc for (code, _), rc in calculer(table, ()).items() if table.ligne(code, 'N').mode != 'forcee'}
    lignes = {'benefice': resultat2031.cases['C7A'], 'deficit': resultat2031.cases['C7B']}
    cases = dict(brut)
    cases.update(_colonnes(table, 'benefice', lignes['benefice'], declarant, 'bénéfice'))
    cases.update(_colonnes(table, 'deficit', lignes['deficit'], declarant, 'déficit'))
    bornes = {}
    for o in OPTIONS:
        b_ = resultat2031.bornes[o]['C7A'] if o in resultat2031.bornes else lignes['benefice']
        d_ = resultat2031.bornes[o]['C7B'] if o in resultat2031.bornes else lignes['deficit']
        bornes[o] = {'benefice': b_, 'deficit': d_, 'cases': {**_colonnes(table, 'benefice', b_, declarant, 'bénéfice'),
                                                               **_colonnes(table, 'deficit', d_, declarant, 'déficit')}}
    debut_exercice, fin_exercice = resultat2031.cases['EXO-DEBUT'].valeur, resultat2031.cases['EXO-FIN'].valeur
    mois = mois_exercice(debut_exercice, fin_exercice)
    ligne_duree = table.ligne(COLONNES_2042['duree'][0], 'N')

    durees = durees_civiles(debut_exercice, fin_exercice)
    jour_mois_an = lambda iso: f"{iso[8:]}/{iso[5:7]}/{iso[:4]}"
    if durees is None:
        court = True
    else:
        court = min(n for n, _ in durees) < MOIS_PAR_AN
    if not court:
        if mois == MOIS_PAR_AN:
            motif_vide = "exercice de 12 mois : la ligne ne se sert pas"
        elif all(n > MOIS_PAR_AN or (n == MOIS_PAR_AN and not exacte) for n, exacte in durees):
            motif_vide = "Exercice de plus de 12 mois : la case reste vide (le formulaire ne la demande que pour moins de 12 mois)."
        else:
            motif_vide = "Exercice d'au moins 12 mois : la case reste vide (le formulaire ne la demande que pour moins de 12 mois)."
        duree = _rc(ligne_duree, VIDE, avertissements=(motif_vide,))
        for code in COLONNES_2042['duree']:
            cases[code] = _rc(table.ligne(code, 'N'), VIDE, avertissements=(motif_vide,))
    elif mois is None:
        if durees is None:
            motif_partiel = (f"Durée de l'exercice à vérifier : la fin de l'exercice ({jour_mois_an(fin_exercice)}) précède son début "
                             f"({jour_mois_an(debut_exercice)}) ; corrigez les dates de l'exercice.")
        else:
            motif_partiel = (f"Durée de l'exercice : indiquez le nombre de mois, l'exercice va du {jour_mois_an(debut_exercice)} "
                             f"au {jour_mois_an(fin_exercice)}.")
        duree = _a_servir(ligne_duree, motif_partiel)
        for code in COLONNES_2042['duree']:
            cases[code] = _a_servir(table.ligne(code, 'N'), motif_partiel)
    else:
        duree = _rc(ligne_duree, SERVI, euros=mois, centimes=mois * 100, avertissements=(f"exercice de {mois} mois",))
        cases.update(_colonnes(table, 'duree', duree, declarant, 'durée en mois'))
    etat_aff, motif_aff = etat_non_affiliation(resultat2031.recettes, tables_m)
    for code in CASES_NON_AFFILIE_2042:
        cases[code] = _rc(table.ligne(code, 'N'), etat_aff, avertissements=(motif_aff,))
    avertissements = []
    parametres = parametres_suivi(tables_m)
    anterieurs = None if parametres is None else _annees_5g(table, resultat2031.annee, parametres.duree_lmnp)
    par_annee = {l.annee: l for l in suivi.lignes}
    if anterieurs is None:
        motif = "table 2042 C PRO incohérente ou durée absente : déficits antérieurs à servir"
        for code in CASES_ANTERIEURS_2042:
            cases[code] = _a_servir(table.ligne(code, 'N'), motif)
        avertissements.append(motif)
    else:
        for code, annee in anterieurs.items():
            ligne_t, origine = table.ligne(code, 'N'), par_annee.get(annee)
            if origine is None or origine.debut is None:

                cases[code] = _a_servir(ligne_t, "solde déclaré au 01/01 inconnu : origine à servir")
                for point in (() if origine is None else origine.motifs):
                    cases[code] = _avertir(cases[code], point)
            else:
                cases[code] = _rc(ligne_t, origine.etat, origine.debut, avertissements=origine.motifs)
    avertissements.extend(suivi.avertissements)
    if resultat2031.option is None:
        for o in OPTIONS:
            texte = suivi.avertissement_borne.get(o)
            if texte:
                for groupe in ('benefice', 'deficit'):
                    for code in COLONNES_2042[groupe]:
                        cases[code] = _avertir(cases[code], f"borne ({o}) : {texte}")
    comparaison = {o: _classe_comparaison(suivi, o) for o in OPTIONS}
    return Resultat2042(
        annee=resultat2031.annee, millesime=resultat2031.millesime, cases=MappingProxyType(cases),
        lignes=MappingProxyType({**lignes, 'duree': duree}),
        bornes=MappingProxyType({o: MappingProxyType(v) for o, v in bornes.items()}),
        comparaison_declare=MappingProxyType(comparaison), avertissements=tuple(avertissements))
