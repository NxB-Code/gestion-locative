"""Documentation retirée de la version publique."""
import csv
import io
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

COLONNES_CSV = ('case', 'libelle', 'colonne', 'mode', 'comptes_inclus', 'comptes_exclus', 'sens', 'formule',
                'valeur_forcee', 'regle', 'degre', 'source', 'variante')
MODES = ('comptes', 'formule', 'forcee', 'vide', 'a_servir', 'complement')
COLONNES = ('N', 'N-1')
SENS = ('debit-credit', 'credit-debit', 'solde-debiteur', 'solde-crediteur')
SENS_PAR_SOLDE = ('solde-debiteur', 'solde-crediteur')
DEGRES = ('certain', 'probable', 'incertain', 'a_verifier')

_CODE_CASE = re.compile(r'[A-Za-z0-9Ø](?:[A-Za-z0-9Ø_.\-]*[A-Za-z0-9Ø_.])?')
_PREFIXE = re.compile(r'[0-9]+')
_ENTIER = re.compile(r'-?[0-9]+')
_IDENT_VARIANTE = re.compile(r'[A-Za-z0-9_\-]+')

class ErreurTable(ValueError):
    """Documentation retirée de la version publique."""

@dataclass(frozen=True)
class LigneTable:
    """Documentation retirée de la version publique."""
    case: str
    libelle: str
    colonne: str
    mode: str
    comptes_inclus: tuple
    comptes_exclus: tuple
    sens: str
    formule: str
    valeur_forcee: object
    regle: str
    degre: str
    source: str
    variante: str
    ligne: int
    termes: tuple = ()

@dataclass(frozen=True)
class Table:
    """Documentation retirée de la version publique."""
    lignes: tuple
    _index: dict = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        object.__setattr__(self, '_index', {(l.case, l.colonne): l for l in self.lignes})

    def ligne(self, case, colonne='N'):
        return self._index[(case, colonne)]

    def __contains__(self, cle):
        return cle in self._index

def charger_table(chemin):
    """Documentation retirée de la version publique."""
    texte = Path(chemin).read_text(encoding='utf-8-sig')
    return table_depuis_texte(texte)

def table_depuis_texte(texte):
    """Documentation retirée de la version publique."""
    enregistrements = _lire_enregistrements(texte)
    if not enregistrements:
        raise ErreurTable("ligne 1 : le fichier est vide (en-tête attendu)")
    numero_entete, entete = enregistrements[0]
    entete = [c.strip() for c in entete]
    inconnues = [c for c in entete if c not in COLONNES_CSV]
    if inconnues:
        raise ErreurTable(f"ligne {numero_entete} : colonne inconnue dans l'en-tête : {', '.join(inconnues)}")
    manquantes = [c for c in COLONNES_CSV if c not in entete]
    if manquantes:
        raise ErreurTable(f"ligne {numero_entete} : colonne manquante dans l'en-tête : {', '.join(manquantes)}")

    lignes = []
    for numero, champs in enregistrements[1:]:
        if len(champs) != len(entete):
            raise ErreurTable(f"ligne {numero} : {len(entete)} champs attendus, {len(champs)} trouvés")
        lignes.append(_controler_ligne(numero, dict(zip(entete, (c.strip() for c in champs)))))

    _refuser_doublons(lignes)
    lignes = _lire_formules(lignes)
    _refuser_boucles(lignes)
    return Table(tuple(lignes))

def table_derivee(table, ajouts):
    """Documentation retirée de la version publique."""
    for cle in ajouts:
        if cle not in table:
            raise ErreurTable(f"table dérivée : la case {cle[0]} (colonne {cle[1]}) n'existe pas dans la table")
    lignes = []
    for l in table.lignes:
        plus = ajouts.get((l.case, l.colonne), {})
        inclus = l.comptes_inclus + tuple(plus.get('comptes_inclus', ()))
        exclus = l.comptes_exclus + tuple(plus.get('comptes_exclus', ()))
        champs = {
            'case': l.case, 'libelle': l.libelle, 'colonne': l.colonne, 'mode': l.mode,
            'comptes_inclus': ','.join(inclus), 'comptes_exclus': ','.join(exclus), 'sens': l.sens,
            'formule': l.formule, 'valeur_forcee': '' if l.valeur_forcee is None else str(l.valeur_forcee),
            'regle': l.regle, 'degre': l.degre, 'source': l.source, 'variante': l.variante}
        lignes.append(_controler_ligne(l.ligne, champs))
    _refuser_doublons(lignes)
    lignes = _lire_formules(lignes)
    _refuser_boucles(lignes)
    return Table(tuple(lignes))

def _lire_enregistrements(texte):
    """Documentation retirée de la version publique."""
    flux = io.StringIO(texte, newline='')
    lecteur = csv.reader(flux, delimiter=';')
    sortie = []
    precedente = 0
    for champs in lecteur:
        debut = precedente + 1
        precedente = lecteur.line_num
        if not champs or all(not c.strip() for c in champs):
            continue
        sortie.append((debut, champs))
    return sortie

def _prefixes(numero, nom, brut):
    if not brut:
        return ()
    prefixes = tuple(p.strip() for p in brut.split(','))
    for p in prefixes:
        if not _PREFIXE.fullmatch(p):
            raise ErreurTable(f"ligne {numero} : préfixe de compte invalide dans {nom} : « {p} » (chiffres seulement, "
                              "séparés par des virgules)")
    return prefixes

def _controler_ligne(numero, d):
    def refus(message):
        return ErreurTable(f"ligne {numero} : {message}")

    case = d['case']
    if not case:
        raise refus("case vide")
    if not _CODE_CASE.fullmatch(case):
        raise refus(f"code de case invalide « {case} » (lettres, chiffres, trait d'union, point ou soulignement)")
    if d['colonne'] not in COLONNES:
        raise refus(f"colonne inconnue « {d['colonne']} » (N ou N-1)")
    mode = d['mode']
    if mode not in MODES:
        raise refus(f"mode inconnu « {mode} » (attendu : {', '.join(MODES)})")
    if d['degre'] not in DEGRES:
        raise refus(f"degre inconnu « {d['degre']} » (attendu : {', '.join(DEGRES)})")
    if not d['source']:
        raise refus(f"source manquante pour la case {case} (notice du millésime et page)")
    variante = d['variante']
    if variante and not _IDENT_VARIANTE.fullmatch(variante):
        raise refus(f"variante invalide « {variante} »")

    inclus = _prefixes(numero, 'comptes_inclus', d['comptes_inclus'])
    exclus = _prefixes(numero, 'comptes_exclus', d['comptes_exclus'])
    if exclus and not inclus:
        raise refus("comptes_exclus renseigné sans comptes_inclus")
    sens = d['sens']
    if sens and sens not in SENS:
        raise refus(f"sens inconnu « {sens} » (attendu : {', '.join(SENS)})")
    if inclus and not sens:
        raise refus(f"sens manquant pour la case {case} ({', '.join(SENS)})")
    for e in exclus:
        if not any(e.startswith(i) and e != i for i in inclus):
            raise refus(f"compte exclu « {e} » de la case {case} : un compte exclu doit prolonger strictement un compte "
                        f"inclus ({', '.join(inclus)}), sinon il retire tout ou ne retire rien")

    formule, brute = d['formule'], d['valeur_forcee']
    if mode == 'formule':
        if inclus or exclus:
            raise refus("comptes_inclus et comptes_exclus n'ont pas de sens en mode formule")
        if not formule:
            raise refus("formule manquante en mode formule")
        if brute:
            raise refus("valeur_forcee n'a de sens qu'en mode forcee")
    elif mode == 'forcee':
        if formule:
            raise refus("formule n'a de sens qu'en mode formule")
        if not _ENTIER.fullmatch(brute):
            raise refus(f"valeur_forcee illisible « {brute} » (entier en euros attendu en mode forcee)")
        if d['degre'] != 'certain':
            raise refus(f"la case {case} est forcée avec le degré « {d['degre']} » : une valeur forcée vient d'une règle "
                        "de loi certaine (degre certain exigé) ; sinon utilisez le mode comptes ou a_servir")
        if variante:
            raise refus(f"la case {case} est forcée et porte la variante {variante} : une valeur forcée vient d'une "
                        "règle de loi certaine, elle ne dépend jamais d'une variante (point ouvert) ; retirez la "
                        "variante ou ne forcez pas la case")
    elif mode == 'comptes':
        if formule:
            raise refus("formule n'a de sens qu'en mode formule")
        if brute:
            raise refus("valeur_forcee n'a de sens qu'en mode forcee")
    else:
        if inclus or exclus:
            raise refus(f"comptes_inclus et comptes_exclus n'ont pas de sens en mode {mode}")
        if formule:
            raise refus("formule n'a de sens qu'en mode formule")
        if brute:
            raise refus("valeur_forcee n'a de sens qu'en mode forcee")
        if mode == 'complement':

            if sens:
                raise refus(f"sens n'a pas de sens en mode complement (case {case}) : la valeur vient d'une pièce")
            if d['colonne'] != 'N':
                raise refus(f"la case {case} est un complément : colonne N seulement (reçu {d['colonne']})")
            if variante:
                raise refus(f"la case {case} est un complément et porte la variante {variante} : une variante porte "
                            "un point ouvert, le complément vient d'une pièce")

    return LigneTable(case=case, libelle=d['libelle'], colonne=d['colonne'], mode=mode, comptes_inclus=inclus,
                      comptes_exclus=exclus, sens=sens, formule=formule,
                      valeur_forcee=int(brute) if mode == 'forcee' else None,
                      regle=d['regle'], degre=d['degre'], source=d['source'], variante=variante, ligne=numero)

def _refuser_doublons(lignes):
    vues = {}
    for l in lignes:
        cle = (l.case, l.colonne)
        if cle in vues:
            raise ErreurTable(f"ligne {l.ligne} : doublon (case {l.case}, colonne {l.colonne}), déjà défini à la "
                              f"ligne {vues[cle]}")
        vues[cle] = l.ligne

def _lectures(formule, codes, limite=2):
    """Documentation retirée de la version publique."""
    texte = formule.replace(' ', '')
    codes = sorted(codes, key=len, reverse=True)
    plus_loin = [0]
    lectures = []

    def suite(position, signe):
        plus_loin[0] = max(plus_loin[0], position)
        for code in codes:
            if len(lectures) >= limite:
                return
            if not texte.startswith(code, position):
                continue
            fin = position + len(code)
            terme = (-1 if signe == '-' else 1, code)
            if fin == len(texte):
                lectures.append([terme])
            elif texte[fin] in '+-':
                avant = len(lectures)
                suite(fin + 1, texte[fin])
                for k in range(avant, len(lectures)):
                    lectures[k] = [terme] + lectures[k]

    if texte and texte[0] in '+-':
        suite(1, texte[0])
    else:
        suite(0, '+')
    return lectures, texte[plus_loin[0]:]

def _lire_formules(lignes):
    codes_par_colonne = {c: {l.case for l in lignes if l.colonne == c} for c in COLONNES}
    sortie = []
    for l in lignes:
        if l.mode != 'formule':
            sortie.append(l)
            continue
        lectures, reste = _lectures(l.formule, codes_par_colonne[l.colonne])
        if not lectures:
            raise ErreurTable(f"ligne {l.ligne} : la formule « {l.formule} » cite une case absente de la table "
                              f"(colonne {l.colonne}) ou est illisible, à partir de « {reste} »")
        if len(lectures) > 1:
            raise ErreurTable(f"ligne {l.ligne} : la formule « {l.formule} » est ambiguë (plusieurs lectures "
                              "possibles : un code à trait d'union peut se lire comme une différence) ; renommez "
                              "une des cases")
        sortie.append(replace(l, termes=tuple(lectures[0])))
    return sortie

def _refuser_boucles(lignes):
    par_cle = {(l.case, l.colonne): l for l in lignes}
    etat = {}
    pile = []

    def visite(l):
        etat[(l.case, l.colonne)] = 1
        pile.append(l)
        for _, code in l.termes:
            cible = par_cle[(code, l.colonne)]
            marque = etat.get((cible.case, cible.colonne))
            if marque == 1:
                debut = pile.index(cible)
                chemin = pile[debut:] + [cible]
                trace = ' -> '.join(f"ligne {x.ligne} ({x.case})" for x in chemin)
                raise ErreurTable(f"ligne {cible.ligne} : boucle entre formules : {trace}")
            if marque is None:
                visite(cible)
        pile.pop()
        etat[(l.case, l.colonne)] = 2

    for l in lignes:
        if l.mode == 'formule' and (l.case, l.colonne) not in etat:
            visite(l)
