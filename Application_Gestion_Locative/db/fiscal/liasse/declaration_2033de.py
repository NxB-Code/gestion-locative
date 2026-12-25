"""Documentation retirée de la version publique."""
from dataclasses import dataclass
from types import MappingProxyType

from .declaration_2033 import CADRE_III, ErreurEntrees, _a_servir, _avertir, _incertain, _rc, _somme_termes, eur, eur_centimes
from .moteur import A_SERVIR, INCERTAIN, MODE_ARRONDI_EURO, SERVI, VIDE, ZERO, ResultatCase, calculer

MOIS_PAR_AN = 12
LIGNE_SEUIL_2033E = 'R2033E-SEUIL'
LIGNE_SEUIL_AFFILIATION = 'RAFFIL-SEUIL'
CASES_CADRE_III_2033C = CADRE_III
COMPTES_PARTAGES = ('6817', '7817', '6866', '7866')
CASE_780 = '780'
CASES_NON_AFFILIE = ('690', '691', '692', '693')
TOTAUX_D = ('680', '682', '684', '686', '770', '775')
CONTROLES_TOTAUX = (('770', '602'), ('775', '604'))

LIGNES_CADRE_I_A = (('600', '602', '604', '606'), ('610', '612', '614', '616'), ('620', '622', '624', '626'),
                    ('630', '632', '634', '636'), ('640', '642', '644', '646'), ('650', '652', '654', '656'),
                    ('660', '662', '664', '666'))

DONT_NUL = {'601': '600', '603': '602', '605': '604', '607': '606'}
for _c in ('681', '700', '710', '720', '730', '740', '750', '760'):
    DONT_NUL[_c] = '602'
for _c in ('683', '705', '715', '725', '735', '745', '755', '765'):
    DONT_NUL[_c] = '604'
for _c in range(1, 8):
    DONT_NUL[f'IC-L{_c}'] = CASE_780
AVERT_CADRE_II = ("cadre II non servi à l'IR : la notice (p. 14) cite six années pour les BIC non professionnels (art. 156 I 1° bis) ; le LMNP "
                  "relève du 1° ter : dix ans, suivi à la 2042 C PRO (R-026), jamais dans la 2033-D")
AVERT_AFFILIATION = ("seuil apprécié par le CSS sur les recettes du foyer fiscal ; le logiciel ne connaît que celles de l'entité")

@dataclass(frozen=True)
class Resultat2033DE:
    """Documentation retirée de la version publique."""
    annee: int
    millesime: int
    d: object
    e: object
    neant_d: object
    neant_e: object
    controles: object
    avertissements: tuple

def _entiers(iso):
    return int(iso[:4]), int(iso[5:7]), int(iso[8:])

JOURS_PAR_MOIS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)

def _dernier_jour(annee, mois):
    if mois == 2 and annee % 4 == 0 and (annee % 100 != 0 or annee % 400 == 0):
        return 29
    return JOURS_PAR_MOIS[mois - 1]

def _lendemain(annee, mois, jour):
    if jour < _dernier_jour(annee, mois):
        return annee, mois, jour + 1
    return (annee + 1, 1, 1) if mois == MOIS_PAR_AN else (annee, mois + 1, 1)

CONVENTIONS_QUANTIEME_ABSENT = ('dernier jour du mois', '1er du mois suivant')

def _plus_mois(annee, mois, jour, n, convention):
    """Documentation retirée de la version publique."""
    annee_a, indice = divmod(annee * MOIS_PAR_AN + (mois - 1) + n, MOIS_PAR_AN)
    mois_a = indice + 1
    if jour <= _dernier_jour(annee_a, mois_a):
        return annee_a, mois_a, jour
    if convention == CONVENTIONS_QUANTIEME_ABSENT[0]:
        return annee_a, mois_a, _dernier_jour(annee_a, mois_a)
    return (annee_a + 1, 1, 1) if mois_a == MOIS_PAR_AN else (annee_a, mois_a + 1, 1)

def durees_civiles(debut, fin):
    """Documentation retirée de la version publique."""
    debut_n, fin_n = _entiers(debut), _entiers(fin)
    if fin_n < debut_n:
        return None
    lendemain = _lendemain(*fin_n)
    sortie = []
    for convention in CONVENTIONS_QUANTIEME_ABSENT:
        n = (lendemain[0] - debut_n[0]) * MOIS_PAR_AN + lendemain[1] - debut_n[1]
        while n > 0 and _plus_mois(*debut_n, n, convention) > lendemain:
            n -= 1
        sortie.append((n, _plus_mois(*debut_n, n, convention) == lendemain))
    return tuple(sortie)

def mois_exercice(debut, fin):
    """Documentation retirée de la version publique."""
    durees = durees_civiles(debut, fin)
    if durees is None or not all(exacte for _, exacte in durees) or durees[0][0] != durees[1][0]:
        return None
    return durees[0][0]

TRENTE_ET_UNIEMES = 31

def _jours(debut, fin):
    """Documentation retirée de la version publique."""
    courant, lendemain, jours = _entiers(debut), _lendemain(*_entiers(fin)), 0
    while courant != lendemain:
        courant, jours = _lendemain(*courant), jours + 1
    return jours

def bornes_mois(debut, fin):
    """Documentation retirée de la version publique."""
    durees = durees_civiles(debut, fin)
    if durees is None:
        return None
    bas = min(n for n, _ in durees)
    haut = max(1, max(n if exacte else n + 1 for n, exacte in durees))
    return ((_jours(debut, fin) if bas == 0 else bas * TRENTE_ET_UNIEMES), haut * TRENTE_ET_UNIEMES)

def recettes_2033b(resultat2033):
    """Documentation retirée de la version publique."""
    valeurs = [resultat2033.b.get(c) for c in ('210', '214', '218')]
    if any(v is None or v.valeur_euros is None for v in valeurs):
        return None
    return sum(v.valeur_euros for v in valeurs)

def etat_non_affiliation(recettes, tables):
    """Documentation retirée de la version publique."""
    table = (tables or {}).get('2042')
    seuil = None
    if table is not None and (LIGNE_SEUIL_AFFILIATION, 'N') in table:
        seuil = table.ligne(LIGNE_SEUIL_AFFILIATION, 'N').valeur_forcee
    if recettes is None or seuil is None:
        return A_SERVIR, ("recettes ou seuil de non-affiliation inconnus : affiliation possible, renvoi R-B8")
    if recettes <= seuil:
        return VIDE, f"loueur meublé non affilié aux organismes de sécurité sociale : recettes de {eur(recettes)} ≤ {eur(seuil)}"
    return A_SERVIR, f"affiliation possible au-delà de {eur(seuil)} de recettes : renvoi R-B8"

def _cases_de(table):
    """Documentation retirée de la version publique."""
    return tuple(dict.fromkeys(l.case for l in table.lignes if l.mode != 'forcee'))

def _case_sans_valeur(code, etat, motif):
    return ResultatCase(case=code, colonne='N', valeur_euros=None, valeur_centimes=None, etat=etat, comptes_sources=(), regle='',
                        degre='probable', variante=None, avertissements=(motif,),
                        arrondi={'mode': MODE_ARRONDI_EURO, 'ecart_centimes': None}, libelle='', mode='module')

def _tout_a_servir(entrees, millesime, tables):
    motif = f"table 2033-D et 2033-E du millésime {millesime} non établie : case à servir"
    source = max(tables) if tables else None
    avertissements = [motif]
    cases = {'D': {}, 'E': {}}
    if source is None:
        avertissements.append("aucune table 2033-D ni 2033-E disponible : formulaires vides")
    else:
        avertissements.append(f"numéros de cases lus de la table du millésime {source}, à titre de liste seulement : aucune valeur")
        for cle in ('D', 'E'):
            if cle in tables[source]:
                cases[cle] = {c: _case_sans_valeur(c, A_SERVIR, motif) for c in _cases_de(tables[source][cle])}
    return Resultat2033DE(annee=entrees.annee, millesime=millesime, d=MappingProxyType(cases['D']), e=MappingProxyType(cases['E']),
                          neant_d=None, neant_e=None, controles=MappingProxyType({}), avertissements=tuple(avertissements))

def _comptes_partages(ligne, rc):
    """Documentation retirée de la version publique."""
    if not any(p in COMPTES_PARTAGES for p in ligne.comptes_inclus):
        return False
    return any(montant for compte, _, montant in rc.comptes_sources if compte.startswith(COMPTES_PARTAGES))

def _mouvements_partages(table, cases):
    sortie = dict(cases)
    for code, rc in cases.items():
        ligne = table.ligne(code, rc.colonne)
        if ligne.mode == 'comptes' and _comptes_partages(ligne, rc):
            sortie[code] = _a_servir(ligne, "compte partagé entre plusieurs lignes : ventilation à servir")
    return sortie

def _dont_nul(table, cases):
    sortie = dict(cases)
    for code, mere in DONT_NUL.items():
        ligne = table.ligne(code, 'N')
        if sortie[mere].etat == ZERO:
            sortie[code] = _rc(ligne, ZERO, 0, avertissements=(f"dont : mère {mere} à zéro",))
        else:
            sortie[code] = _a_servir(ligne, f"dont : le logiciel ne sait pas ventiler la mère ({mere}) non nulle ou à servir : case à servir")
    return sortie

def _case_780(table, resultat2033):
    ligne = table.ligne(CASE_780, 'N')
    source = resultat2033.b.get('322')
    if source is None or source.etat == A_SERVIR or source.valeur_centimes is None:
        return _a_servir(ligne, "à reporter ligne 322 de la 2033-B, elle-même à servir (complément du cadre B)")
    return _avertir(_rc(ligne, source.etat, source.valeur_centimes, source.valeur_euros), "reporté de la case 322 de la 2033-B")

def _controle_lignes(table, cases):
    """Documentation retirée de la version publique."""
    sortie, controles = dict(cases), {}
    for debut, dot, rep, fin in LIGNES_CADRE_I_A:
        quatre = [cases[c] for c in (debut, dot, rep, fin)]
        if any(r.valeur_centimes is None for r in quatre):
            continue
        ecart = (quatre[3].valeur_centimes - quatre[0].valeur_centimes) - (quatre[1].valeur_centimes - quatre[2].valeur_centimes)
        controles[f'ligne:{debut}'] = {'ecart_centimes': ecart, 'cases': (debut, dot, rep, fin)}
        if ecart:
            motif = (f"fin - début ≠ dotations - reprises (écart {eur_centimes(ecart)}) : mouvement ou compte manquant, "
                     "à vérifier sur la balance")
            for c in (debut, dot, rep, fin):
                sortie[c] = _incertain(sortie[c], motif)
    return sortie, controles

def _controle_totaux(cases):
    controles = {}
    for total, mouvement in CONTROLES_TOTAUX:
        a, b = cases[total], cases[mouvement]
        if a.valeur_centimes is not None and b.valeur_centimes is not None:
            controles[f'{total}={mouvement}'] = {'gauche': a.valeur_euros, 'droite': b.valeur_euros,
                                                 'ecart': a.valeur_euros - b.valeur_euros}
    return controles

def _non_affilie(table, cases, recettes, tables_m):
    etat, motif = etat_non_affiliation(recettes, tables_m)
    sortie = dict(cases)
    for code in CASES_NON_AFFILIE:
        ligne = table.ligne(code, 'N')
        sortie[code] = _rc(ligne, etat, avertissements=(motif, AVERT_AFFILIATION))
    return sortie

def _neant(cases):
    etats = [r.etat for r in cases.values()]
    if SERVI in etats:
        return False
    if A_SERVIR in etats or INCERTAIN in etats:
        return None
    return True

def _formulaire_d(entrees, resultat2033, tables_m):
    table = tables_m['D']
    brut = calculer(table, entrees.balance, balance_n_1=entrees.balance_ouverture)
    cases = {code: rc for (code, _), rc in brut.items()}
    cases = _mouvements_partages(table, cases)
    cases[CASE_780] = _case_780(table, resultat2033)
    cases = _dont_nul(table, cases)
    cases, controles = _controle_lignes(table, cases)
    for total in TOTAUX_D:
        cases[total] = _somme_termes(table.ligne(total, cases[total].colonne), cases)
    cases = _non_affilie(table, cases, recettes_2033b(resultat2033), tables_m)
    controles.update(_controle_totaux(cases))
    for total, mouvement in CONTROLES_TOTAUX:
        controle = controles.get(f'{total}={mouvement}')
        if controle and controle['ecart']:
            motif = f"total {total} ≠ case {mouvement} (écart {eur(controle['ecart'])})"
            cases[total], cases[mouvement] = _incertain(cases[total], motif), _incertain(cases[mouvement], motif)
    return cases, controles

def _formulaire_e(entrees, resultat2033, tables_m):
    """Documentation retirée de la version publique."""
    table = tables_m['E']
    seuil = table.ligne(LIGNE_SEUIL_2033E, 'N').valeur_forcee if (LIGNE_SEUIL_2033E, 'N') in table else None
    recettes = recettes_2033b(resultat2033)
    mois = mois_exercice(entrees.exercice_debut, entrees.exercice_fin)
    bornes = bornes_mois(entrees.exercice_debut, entrees.exercice_fin)

    candidats = (mois * TRENTE_ET_UNIEMES,) if mois is not None else (() if bornes is None else tuple(sorted(set(bornes))))
    duree = (f"{mois} mois" if mois is not None else "" if bornes is None else "moins d'un mois" if candidats[0] < TRENTE_ET_UNIEMES else
             f"{candidats[0] // TRENTE_ET_UNIEMES} à {candidats[-1] // TRENTE_ET_UNIEMES} mois (mois incomplet)")
    exigees = (set() if recettes is None or seuil is None or not candidats else
               {recettes * MOIS_PAR_AN * TRENTE_ET_UNIEMES > seuil * m for m in candidats})
    if bornes is None:
        etat, neant, motif = A_SERVIR, None, ("Durée de l'exercice à vérifier : la fin de l'exercice précède son début ; corrigez les dates de l'exercice.")
    elif not exigees:
        etat, neant, motif = A_SERVIR, None, "chiffre d'affaires ou seuil de la 2033-E inconnu : case à servir"
    elif len(exigees) > 1:
        etat, neant, motif = A_SERVIR, None, "Durée de l'exercice avec un mois incomplet : seuil de la 2033-E à vérifier."
    elif True in exigees:
        etat, neant, motif = A_SERVIR, False, ("2033-E exigée : non calculée par ce lot, renvoi R-B4 (chiffre d'affaires de "
                                               f"{eur(recettes)} sur {duree}, seuil de {eur(seuil)} ramené à 12 mois)")
    else:
        etat, neant, motif = VIDE, True, (f"Néant : chiffre d'affaires ramené à 12 mois de {eur(recettes * MOIS_PAR_AN * TRENTE_ET_UNIEMES // candidats[0])} ≤ "
                                          f"{eur(seuil)} HT (notice 2033-NOT-SD p. 17)")
    cases = {code: _rc(table.ligne(code, 'N'), etat, avertissements=(motif,)) for code in _cases_de(table)}
    return cases, neant

def calculer_2033de(entrees2033, resultat2033, tables, variantes_actives=()):
    """Documentation retirée de la version publique."""
    if variantes_actives:
        raise ErreurEntrees(f"variante inconnue : {tuple(variantes_actives)!r} (aucune variante pour les 2033-D et 2033-E)")
    millesime = entrees2033.annee + 1
    tables_m = tables.get(millesime) if tables else None
    if tables_m is None or 'D' not in tables_m or 'E' not in tables_m:
        return _tout_a_servir(entrees2033, millesime, tables)
    d, controles = _formulaire_d(entrees2033, resultat2033, tables_m)
    e, neant_e = _formulaire_e(entrees2033, resultat2033, tables_m)
    avertissements = [AVERT_CADRE_II]
    for nom, controle in controles.items():
        if 'ecart_centimes' in controle:
            ecart, texte = controle['ecart_centimes'], (eur_centimes(controle['ecart_centimes']) if controle['ecart_centimes'] else '')
        else:
            ecart, texte = controle['ecart'], (eur(controle['ecart']) if controle['ecart'] else '')
        if ecart:
            avertissements.append(f"contrôle {nom} : écart non nul ({texte})")
    return Resultat2033DE(annee=entrees2033.annee, millesime=millesime, d=MappingProxyType(d), e=MappingProxyType(e),
                          neant_d=_neant(d), neant_e=neant_e, controles=MappingProxyType(controles),
                          avertissements=tuple(avertissements))
