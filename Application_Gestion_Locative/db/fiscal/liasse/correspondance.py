"""Documentation retirée de la version publique."""
import csv
import io
import re
from dataclasses import dataclass
from pathlib import Path

PRESENTATIONS = ('cerfa', 'cabinet', 'edi')
COLONNES = ('N', 'N-1')
GENRES = ('montant', 'nombre')
COLONNES_CSV = ('formulaire', 'code_recu', 'colonne', 'formulaire_calcule', 'case_calculee', 'libelle_recu', 'reserve',
                'source')
REPERTOIRE_CORRESPONDANCES = Path(__file__).resolve().parent / 'correspondances'

_NATURE = re.compile(r'[0-9A-Za-z][0-9A-Za-z\-]*')

_ALPHABET_NATURE = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-'

class ErreurCorrespondance(ValueError):
    """Documentation retirée de la version publique."""

@dataclass(frozen=True)
class CaseInventaire:
    """Documentation retirée de la version publique."""
    case: str
    colonne: str
    genre: str = 'montant'
    libelle: str = ''

@dataclass(frozen=True)
class Rapprochement:
    """Documentation retirée de la version publique."""
    formulaire: str
    case: str
    colonne: str
    libelle_recu: str = ''
    reserve: str = ''

@dataclass(frozen=True)
class SansEquivalent:
    """Documentation retirée de la version publique."""
    formulaire: str
    code_recu: str
    colonne: str
    libelle_recu: str = ''
    reserve: str = ''

SANS_EQUIVALENT = SansEquivalent

@dataclass(frozen=True)
class _Ligne:
    numero: int
    formulaire: str
    code_recu: str
    colonne: str
    formulaire_calcule: str
    case_calculee: str
    libelle_recu: str
    reserve: str
    source: str

    @property
    def cible(self):
        """Documentation retirée de la version publique."""
        if not self.case_calculee:
            return None
        return (self.formulaire_calcule, self.case_calculee, self.colonne)

class Correspondance:
    """Documentation retirée de la version publique."""

    def __init__(self, nature, presentation, millesime, vers, ordre, genres, inverse, hors):
        self.nature = nature
        self.presentation = presentation
        self.millesime = millesime
        self._vers = vers
        self._ordre = ordre
        self._genres = genres
        self._inverse = inverse
        self._hors = hors

    def rapprocher(self, formulaire, code_recu, colonne):
        """Documentation retirée de la version publique."""
        return self._vers.get((formulaire, code_recu, colonne))

    def codes_de_saisie(self, formulaire):
        """Documentation retirée de la version publique."""
        sortie = []
        for code, colonne in self._ordre.get(formulaire, ()):
            cible = self._vers[(formulaire, code, colonne)]
            if isinstance(cible, SansEquivalent):
                sortie.append((code, colonne, 'montant', cible.libelle_recu, None))
            else:
                genre = self._genres[(cible.formulaire, cible.case, cible.colonne)]
                sortie.append((code, colonne, genre, cible.libelle_recu, cible.case))
        return tuple(sortie)

    def code_de_la_piece(self, formulaire, case, colonne):
        """Documentation retirée de la version publique."""
        return self._inverse.get((formulaire, case, colonne))

    def hors_formulaire(self, formulaire):
        """Documentation retirée de la version publique."""
        return self._hors.get(formulaire, frozenset())

def nom_du_fichier(nature, presentation, millesime):
    """Documentation retirée de la version publique."""
    _controler_identite(nature, presentation, millesime)
    presentation_sure = next(p for p in PRESENTATIONS if p == presentation)
    nature_sure = _recomposer(nature, _ALPHABET_NATURE)
    millesime_sur = '%04d' % int(millesime)
    return f"{nature_sure}_{presentation_sure}_{millesime_sur}.csv"

def _recomposer(texte, alphabet):
    """Documentation retirée de la version publique."""
    sortie = []
    for x in texte:
        c = next((c for c in alphabet if c == x), None)
        if c is None:
            raise ErreurCorrespondance("nature de correspondance invalide")
        sortie.append(c)
    return ''.join(sortie)

def _sous_le_dossier(dossier, nom):
    """Documentation retirée de la version publique."""
    racine = Path(dossier).resolve()
    cible = (racine / nom).resolve()
    if cible == racine or not cible.is_relative_to(racine):
        return None
    return cible

def presentations_disponibles(nature, millesime, repertoire=None):
    """Documentation retirée de la version publique."""
    dossier = _dossier(repertoire)
    sortie = []
    for presentation in PRESENTATIONS:
        if presentation == 'cerfa':
            sortie.append(presentation)
            continue
        cible = _sous_le_dossier(dossier, nom_du_fichier(nature, presentation, millesime))
        if cible is None:

            continue
        if cible.is_file():
            sortie.append(presentation)
    return tuple(sortie)

def charger_correspondance(nature, presentation, millesime, inventaire, repertoire=None):
    """Documentation retirée de la version publique."""
    nom = nom_du_fichier(nature, presentation, millesime)

    cible = _sous_le_dossier(_dossier(repertoire), nom)
    if cible is None:
        raise ErreurCorrespondance("fichier de correspondance hors du dossier autorisé")
    if cible.is_file():
        lignes = _lire_lignes(cible.read_text(encoding='utf-8-sig'))
    elif presentation == 'cerfa':
        lignes = []
    else:
        raise ErreurCorrespondance(f"fichier de correspondance absent : {nom}")
    inv = _controler_inventaire(inventaire)
    return _construire(nature, presentation, millesime, inv, lignes)

def _dossier(repertoire):
    return REPERTOIRE_CORRESPONDANCES if repertoire is None else Path(repertoire)

def _controler_identite(nature, presentation, millesime):
    if not isinstance(nature, str) or not _NATURE.fullmatch(nature):
        raise ErreurCorrespondance(f"nature de correspondance invalide : {nature!r}")
    if presentation not in PRESENTATIONS:
        raise ErreurCorrespondance(f"présentation inconnue : {presentation!r} (attendu : {', '.join(PRESENTATIONS)})")
    if not isinstance(millesime, int) or isinstance(millesime, bool) or not 1000 <= millesime <= 9999:
        raise ErreurCorrespondance(f"millésime invalide : {millesime!r} (un entier à quatre chiffres est attendu)")

def _enregistrements(texte):
    """Documentation retirée de la version publique."""
    lecteur = csv.reader(io.StringIO(texte, newline=''), delimiter=';')
    sortie = []
    precedente = 0
    for champs in lecteur:
        debut = precedente + 1
        precedente = lecteur.line_num
        if not champs or all(not c.strip() for c in champs):
            continue
        sortie.append((debut, champs))
    return sortie

def _lire_lignes(texte):
    enregistrements = _enregistrements(texte)
    if not enregistrements:
        raise ErreurCorrespondance("ligne 1 : le fichier est vide (en-tête attendu)")
    numero_entete, entete = enregistrements[0]
    entete = [c.strip() for c in entete]
    inconnues = [c for c in entete if c not in COLONNES_CSV]
    if inconnues:
        raise ErreurCorrespondance(f"ligne {numero_entete} : colonne inconnue dans l'en-tête : {', '.join(inconnues)}")
    doubles = sorted({c for c in entete if entete.count(c) > 1})
    if doubles:
        raise ErreurCorrespondance(f"ligne {numero_entete} : colonne en double dans l'en-tête : {', '.join(doubles)}")
    manquantes = [c for c in COLONNES_CSV if c not in entete]
    if manquantes:
        raise ErreurCorrespondance(f"ligne {numero_entete} : colonne manquante dans l'en-tête : {', '.join(manquantes)}")
    sortie = []
    for numero, champs in enregistrements[1:]:
        if len(champs) != len(entete):
            raise ErreurCorrespondance(f"ligne {numero} : {len(entete)} champs attendus, {len(champs)} trouvés")
        c = dict(zip(entete, (v.strip() for v in champs)))
        sortie.append(_controler_ligne(numero, c))
    return sortie

def _controler_ligne(numero, c):
    """Documentation retirée de la version publique."""
    if not c['formulaire']:
        raise ErreurCorrespondance(f"ligne {numero} : le formulaire est obligatoire")
    if c['colonne'] not in COLONNES:
        raise ErreurCorrespondance(f"ligne {numero} : colonne inconnue : « {c['colonne']} » (N ou N-1 attendu)")
    if not c['source']:
        raise ErreurCorrespondance(f"ligne {numero} : la source est obligatoire (pièce et date de vérification)")
    if not c['code_recu'] and not c['case_calculee']:
        raise ErreurCorrespondance(f"ligne {numero} : ni code lu sur la pièce ni case calculée")
    if c['formulaire_calcule'] and not c['case_calculee']:
        raise ErreurCorrespondance(f"ligne {numero} : un formulaire calculé sans case calculée")
    if c['formulaire_calcule'] and c['formulaire_calcule'] != c['formulaire']:
        raise ErreurCorrespondance(
            f"ligne {numero} : le formulaire calculé {c['formulaire_calcule']} diffère du formulaire de la pièce "
            f"{c['formulaire']} ; un code se lit sur le formulaire qu'il vise")
    calcule = c['formulaire_calcule'] or (c['formulaire'] if c['case_calculee'] else '')
    return _Ligne(numero, c['formulaire'], c['code_recu'], c['colonne'], calcule, c['case_calculee'], c['libelle_recu'],
                  c['reserve'], c['source'])

def _controler_inventaire(inventaire):
    """Documentation retirée de la version publique."""
    sortie = {}
    for formulaire, cases in dict(inventaire).items():
        index = {}
        for ci in cases:
            if not isinstance(ci, CaseInventaire):
                raise ErreurCorrespondance(f"inventaire {formulaire} : une CaseInventaire est attendue, reçu {ci!r}")
            if ci.colonne not in COLONNES:
                raise ErreurCorrespondance(f"inventaire {formulaire} : colonne inconnue pour la case {ci.case} : {ci.colonne!r}")
            if ci.genre not in GENRES:
                raise ErreurCorrespondance(f"inventaire {formulaire} : genre inconnu pour la case {ci.case} : {ci.genre!r}")
            if (ci.case, ci.colonne) in index:
                raise ErreurCorrespondance(f"inventaire {formulaire} : la case {ci.case} (colonne {ci.colonne}) est en double")
            index[(ci.case, ci.colonne)] = ci
        sortie[formulaire] = index
    return sortie

def _construire(nature, presentation, millesime, inv, lignes):
    _refuser_doublons_et_inconnues(inv, lignes)
    hors = {}
    nommes = set()
    for ligne in lignes:
        if not ligne.code_recu:
            hors[ligne.cible] = ligne
        else:
            nommes.add((ligne.formulaire, ligne.code_recu, ligne.colonne))
    avec_code = [ligne for ligne in lignes if ligne.code_recu]

    identites = []
    if presentation == 'cerfa':
        for formulaire, cases in inv.items():
            for (case, colonne) in cases:
                cle = (formulaire, case, colonne)
                if cle not in hors and cle not in nommes:
                    identites.append(cle)
    cibles_identite = set(identites)

    _refuser_deux_codes(avec_code, cibles_identite)
    _refuser_grille_et_hors(avec_code, hors)
    if presentation == 'cerfa':
        _refuser_code_different_de_la_case(avec_code)

    vers, ordre, inverse, atteintes = {}, {}, {}, set()
    for ligne in avec_code:
        cle = (ligne.formulaire, ligne.code_recu, ligne.colonne)
        cible = ligne.cible
        if cible is None:
            vers[cle] = SansEquivalent(ligne.formulaire, ligne.code_recu, ligne.colonne, ligne.libelle_recu, ligne.reserve)
        else:
            libelle = ligne.libelle_recu or inv[cible[0]][(cible[1], cible[2])].libelle
            vers[cle] = Rapprochement(cible[0], cible[1], cible[2], libelle, ligne.reserve)
            inverse[cible] = ligne.code_recu
            atteintes.add(cible)
        ordre.setdefault(ligne.formulaire, []).append((ligne.code_recu, ligne.colonne))
    for (formulaire, case, colonne) in identites:
        vers[(formulaire, case, colonne)] = Rapprochement(formulaire, case, colonne, inv[formulaire][(case, colonne)].libelle, '')
        inverse[(formulaire, case, colonne)] = case
        atteintes.add((formulaire, case, colonne))
        ordre.setdefault(formulaire, []).append((case, colonne))

    for formulaire, cases in inv.items():
        for (case, colonne) in cases:
            if (formulaire, case, colonne) not in atteintes and (formulaire, case, colonne) not in hors:
                raise ErreurCorrespondance(
                    f"la case {case} du formulaire {formulaire} (colonne {colonne}) n'est ni offerte à la saisie ni hors formulaire")

    genres = {(f, case, colonne): ci.genre for f, cases in inv.items() for (case, colonne), ci in cases.items()}
    par_formulaire = {}
    for (f, case, colonne) in hors:
        par_formulaire.setdefault(f, set()).add((case, colonne))
    return Correspondance(nature, presentation, millesime, vers, {f: tuple(v) for f, v in ordre.items()}, genres, inverse,
                          {f: frozenset(v) for f, v in par_formulaire.items()})

def _refuser_doublons_et_inconnues(inv, lignes):
    """Documentation retirée de la version publique."""
    codes, hors = {}, {}
    for ligne in lignes:
        if ligne.case_calculee:
            cases = inv.get(ligne.formulaire_calcule, {})
            if (ligne.case_calculee, ligne.colonne) not in cases:
                raise ErreurCorrespondance(
                    f"ligne {ligne.numero} : la case {ligne.case_calculee} (colonne {ligne.colonne}) du formulaire "
                    f"{ligne.formulaire_calcule} est absente de l'inventaire")
        if ligne.code_recu:
            cle = (ligne.formulaire, ligne.code_recu, ligne.colonne)
            if cle in codes:
                raise ErreurCorrespondance(
                    f"ligne {ligne.numero} : le code {ligne.code_recu} (colonne {ligne.colonne}) du formulaire "
                    f"{ligne.formulaire} est déjà défini à la ligne {codes[cle]}")
            codes[cle] = ligne.numero
        else:
            if ligne.cible in hors:
                raise ErreurCorrespondance(
                    f"ligne {ligne.numero} : la case {ligne.case_calculee} du formulaire {ligne.formulaire_calcule} est déjà "
                    f"déclarée hors formulaire à la ligne {hors[ligne.cible]}")
            hors[ligne.cible] = ligne.numero

def _refuser_deux_codes(avec_code, cibles_identite):
    """Documentation retirée de la version publique."""
    vues = {}
    for ligne in avec_code:
        cible = ligne.cible
        if cible is None:
            continue
        if cible in vues:
            premiere = vues[cible]
            raise ErreurCorrespondance(
                f"ligne {ligne.numero} : la case {cible[1]} du formulaire {cible[0]} est déjà visée par le code "
                f"{premiere.code_recu} (ligne {premiere.numero}).")
        if cible in cibles_identite:
            raise ErreurCorrespondance(
                f"ligne {ligne.numero} : la case {cible[1]} du formulaire {cible[0]} est déjà atteinte par son propre "
                f"code ; le code {ligne.code_recu} ne peut pas la viser aussi.")
        vues[cible] = ligne

def _refuser_code_different_de_la_case(avec_code):
    """Documentation retirée de la version publique."""
    for ligne in avec_code:
        if ligne.cible is not None and ligne.code_recu != ligne.case_calculee:
            raise ErreurCorrespondance(
                f"ligne {ligne.numero} : sur le formulaire officiel, le code {ligne.code_recu} vise la case "
                f"{ligne.case_calculee} : le code lu sur la pièce doit être la case calculée.")

def _refuser_grille_et_hors(avec_code, hors):
    """Documentation retirée de la version publique."""
    for ligne in avec_code:
        cible = ligne.cible
        if cible is not None and cible in hors:
            raise ErreurCorrespondance(
                f"ligne {ligne.numero} : la case {cible[1]} est déclarée hors formulaire à la ligne {hors[cible].numero} ; "
                "elle ne peut pas être offerte à la saisie.")
