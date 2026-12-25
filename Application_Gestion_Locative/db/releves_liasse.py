"""Documentation retirée de la version publique."""
import itertools
import json
import logging
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime

from db.balance_importee import verifier_plancher
from db.plancher import libelle_plancher
from services.import_balance import ImportBalanceInvalide

ID_MIGRATION = '20261121_dec5_releves_liasse'

NATURES_STOCKEES = ('2072', '2031', '2042-C-PRO', '2065')
PRESENTATIONS = ('cerfa', 'cabinet', 'edi')
PRESENTATIONS_SAISIE = ('cerfa', 'cabinet')
VARIANTES = ('initiale', 'rectificative')
SOURCES = ('saisie', 'import')
COLONNES_CASE = ('N', 'N-1')
GENRES = ('montant', 'nombre')

TYPES_REFUS = ('plancher', 'doublon', 'societe', 'nature', 'presentation', 'dates', 'annule', 'montant',
               'code', 'code_de_la_grille', 'ligne_libre_incomplete', 'portee', 'perime', 'course',
               'variante', 'note', 'libelle', 'case_double')

LONGUEUR_NOTE = 200
LONGUEUR_MOTIF = 200
LONGUEUR_FORMULAIRE = 20
LONGUEUR_PORTEE = 60
LONGUEUR_CODE = 30
LONGUEUR_LIBELLE = 80
CHIFFRES_MAX = 12
IDENTIFIANT_MAX = 2 ** 63 - 1

_FORMAT_DATE = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]"
_SAVEPOINTS = itertools.count(1)

class RefusReleve(ValueError):
    """Documentation retirée de la version publique."""

    def __init__(self, type_refus, message, params=None, statut=422):
        if type_refus not in TYPES_REFUS:
            raise ValueError("Type de refus inconnu : %r" % (type_refus,))
        super().__init__(message)
        self.type = type_refus
        self.message = message
        self.params = dict(params or {})
        self.statut = statut

def _controle_date(colonne):
    """Documentation retirée de la version publique."""
    return (f"CHECK (typeof({colonne}) = 'text' AND length({colonne}) = 10 AND {colonne} GLOB '{_FORMAT_DATE}' "
            f"AND date({colonne}) IS {colonne})")

_BLANCS_SQL = "' ' || char(9) || char(10) || char(11) || char(12) || char(13) || char(160) || char(8199) || char(8239)"

DDL_ENTETE = f"""CREATE TABLE IF NOT EXISTS releves_liasse (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe        TEXT NOT NULL REFERENCES societes(id_societe) ON DELETE RESTRICT,
    nature            TEXT NOT NULL CHECK (nature IN ('2072', '2031', '2042-C-PRO', '2065')),
    periode_debut     TEXT NOT NULL {_controle_date('periode_debut')},
    periode_fin       TEXT NOT NULL {_controle_date('periode_fin')},
    presentation      TEXT NOT NULL CHECK (presentation IN ('cerfa', 'cabinet', 'edi')),
    variante          TEXT NOT NULL DEFAULT 'initiale' CHECK (variante IN ('initiale', 'rectificative')),
    source            TEXT NOT NULL DEFAULT 'saisie' CHECK (source IN ('saisie', 'import')),
    empreinte_fichier TEXT NOT NULL DEFAULT '',
    note              TEXT NOT NULL DEFAULT '' CHECK (typeof(note) = 'text' AND length(note) <= {LONGUEUR_NOTE}),
    annule_id         INTEGER REFERENCES releves_liasse(id) ON DELETE RESTRICT,
    motif_annulation  TEXT NOT NULL DEFAULT '' CHECK (typeof(motif_annulation) = 'text'),
    saisi_le          TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (id > 0),
    CHECK (periode_debut <= periode_fin),
    CHECK ((source = 'saisie' AND empreinte_fichier = '') OR (source = 'import' AND length(empreinte_fichier) = 64)),
    CHECK (annule_id IS NULL OR annule_id <> id),
    CHECK (annule_id IS NULL OR length(trim(motif_annulation, {_BLANCS_SQL})) > 0)
)"""

DDL_CASES = f"""CREATE TABLE IF NOT EXISTS releves_liasse_cases (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    id_releve   INTEGER NOT NULL REFERENCES releves_liasse(id) ON DELETE RESTRICT,
    formulaire  TEXT NOT NULL CHECK (typeof(formulaire) = 'text' AND length(formulaire) BETWEEN 1 AND {LONGUEUR_FORMULAIRE}
                                     AND formulaire = trim(formulaire)),
    portee      TEXT NOT NULL DEFAULT '' CHECK (typeof(portee) = 'text' AND length(portee) <= {LONGUEUR_PORTEE}),
    code_recu   TEXT NOT NULL CHECK (typeof(code_recu) = 'text' AND length(code_recu) BETWEEN 1 AND {LONGUEUR_CODE}
                                     AND code_recu = trim(code_recu)),
    libelle_lu  TEXT NOT NULL DEFAULT '' CHECK (typeof(libelle_lu) = 'text' AND length(libelle_lu) <= {LONGUEUR_LIBELLE}),
    colonne     TEXT NOT NULL DEFAULT 'N' CHECK (colonne IN ('N', 'N-1')),
    genre       TEXT NOT NULL DEFAULT 'montant' CHECK (genre IN ('montant', 'nombre')),
    valeur      INTEGER,
    retire      INTEGER NOT NULL DEFAULT 0 CHECK (typeof(retire) = 'integer' AND retire IN (0, 1)),
    remplace_id INTEGER REFERENCES releves_liasse_cases(id) ON DELETE RESTRICT,
    saisi_le    TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (id > 0),
    CHECK (remplace_id IS NULL OR remplace_id <> id),
    CHECK ((retire = 0 AND typeof(valeur) = 'integer') OR (retire = 1 AND valeur IS NULL AND remplace_id IS NOT NULL))
)"""

DDL_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_releves_liasse_cle ON releves_liasse (id_societe, nature, periode_fin, variante)",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_releves_liasse_annule ON releves_liasse (annule_id) WHERE annule_id IS NOT NULL",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_releves_liasse_cases_cle ON releves_liasse_cases "
    "(id_releve, formulaire, portee, code_recu, colonne) WHERE remplace_id IS NULL",
    "CREATE INDEX IF NOT EXISTS idx_releves_liasse_cases_releve ON releves_liasse_cases (id_releve, formulaire)",
)

_ID_PAS_DERNIER = "NEW.id IS NOT NULL AND NEW.id > 0 AND NEW.id <= (SELECT COALESCE(MAX(id), 0) FROM {table})"

_EN_VIGUEUR = "r.annule_id IS NULL AND NOT EXISTS (SELECT 1 FROM releves_liasse a WHERE a.annule_id = r.id)"

_MEME_CLE = ("{t}.id_societe = NEW.id_societe AND {t}.nature = NEW.nature AND {t}.periode_debut = NEW.periode_debut "
             "AND {t}.periode_fin = NEW.periode_fin AND {t}.variante = NEW.variante")

_MEME_CASE = ("{t}.id_releve = NEW.id_releve AND {t}.formulaire = NEW.formulaire AND {t}.portee = NEW.portee "
              "AND {t}.code_recu = NEW.code_recu AND {t}.colonne = NEW.colonne")

MSG_ENTETE_FIXE = 'Un relevé de liasse ne se modifie pas : annulez-le, puis saisissez-en un autre.'
MSG_ENTETE_DOUBLON = ('Une liasse reçue est déjà saisie pour cette déclaration et cette période : complétez-la, '
                      'ou annulez-la.')
MSG_CASE_FIXE = 'Une case saisie ne se modifie pas : corrigez-la ou retirez-la par une ligne neuve.'

DECLENCHEURS = (
    ('trg_releves_liasse_pas_de_modification', 'releves_liasse', 'UPDATE', None, MSG_ENTETE_FIXE),
    ('trg_releves_liasse_pas_de_suppression', 'releves_liasse', 'DELETE', None, MSG_ENTETE_FIXE),
    ('trg_releves_liasse_id_deja_pris', 'releves_liasse', 'INSERT', _ID_PAS_DERNIER.format(table='releves_liasse'),
     'Un relevé de liasse ne se remplace pas : annulez-le, puis saisissez-en un autre.'),
    ('trg_releves_liasse_doublon', 'releves_liasse', 'INSERT',
     'NEW.annule_id IS NULL AND EXISTS (SELECT 1 FROM releves_liasse r WHERE ' + _MEME_CLE.format(t='r') + ' AND ' + _EN_VIGUEUR + ')',
     MSG_ENTETE_DOUBLON),
    ('trg_releves_liasse_annulation_valide', 'releves_liasse', 'INSERT',
     'NEW.annule_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM releves_liasse r WHERE r.id = NEW.annule_id AND '
     + _MEME_CLE.format(t='r') + ' AND ' + _EN_VIGUEUR + ')',
     "Une annulation vise un relevé de la même déclaration, de la même période et de la même variante, qui n'est pas déjà "
     "annulé."),
    ('trg_releves_liasse_cases_pas_de_modification', 'releves_liasse_cases', 'UPDATE', None, MSG_CASE_FIXE),
    ('trg_releves_liasse_cases_pas_de_suppression', 'releves_liasse_cases', 'DELETE', None, MSG_CASE_FIXE),
    ('trg_releves_liasse_cases_id_deja_pris', 'releves_liasse_cases', 'INSERT',
     _ID_PAS_DERNIER.format(table='releves_liasse_cases'),
     'Une case saisie ne se remplace pas : corrigez-la par une ligne neuve.'),
    ('trg_releves_liasse_cases_doublon', 'releves_liasse_cases', 'INSERT',
     'NEW.remplace_id IS NULL AND EXISTS (SELECT 1 FROM releves_liasse_cases c WHERE ' + _MEME_CASE.format(t='c') + ')',
     'Cette case est déjà saisie dans cette liasse reçue : corrigez-la.'),
    ('trg_releves_liasse_cases_remplacement_valide', 'releves_liasse_cases', 'INSERT',
     'NEW.remplace_id IS NOT NULL AND NEW.remplace_id IS NOT '
     '(SELECT MAX(c.id) FROM releves_liasse_cases c WHERE ' + _MEME_CASE.format(t='c') + ')',
     'Une correction vise la dernière ligne de la même case.'),
    ('trg_releves_liasse_cases_releve_annule', 'releves_liasse_cases', 'INSERT',
     'EXISTS (SELECT 1 FROM releves_liasse r WHERE r.id = NEW.id_releve AND r.annule_id IS NOT NULL) '
     'OR EXISTS (SELECT 1 FROM releves_liasse a WHERE a.annule_id = NEW.id_releve)',
     'Cette liasse reçue est annulée : elle ne reçoit plus de case.'),
    ('trg_releves_liasse_cases_retrait_valide', 'releves_liasse_cases', 'INSERT',
     'NEW.retire = 1 AND (SELECT c.retire FROM releves_liasse_cases c WHERE c.id = NEW.remplace_id) IS 1',
     'Cette case est déjà retirée de la liasse reçue.'),
)

MESSAGES_DECLENCHEURS = frozenset(d[4] for d in DECLENCHEURS)

def migrer_dec5_releves_liasse(conn):
    """Documentation retirée de la version publique."""
    for ddl in (DDL_ENTETE, DDL_CASES) + DDL_INDEX:
        conn.execute(ddl)
    for nom, table, evenement, condition, message in DECLENCHEURS:
        quand = f" WHEN {condition}" if condition else ''
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS {nom} BEFORE {evenement} ON {table}{quand} "
                     f"BEGIN SELECT RAISE(ABORT, '{message.replace(chr(39), chr(39) * 2)}'); END")

def _lignes(conn, requete, params=()):
    """Documentation retirée de la version publique."""
    curseur = conn.execute(requete, params)
    colonnes = [c[0] for c in curseur.description]
    return [dict(zip(colonnes, ligne)) for ligne in curseur.fetchall()]

def _ligne(conn, requete, params=()):
    trouvees = _lignes(conn, requete, params)
    return trouvees[0] if trouvees else None

@contextmanager
def _atomique(conn):
    """Documentation retirée de la version publique."""
    nom = f"dec5_sp_{next(_SAVEPOINTS)}"
    conn.execute(f"SAVEPOINT {nom}")
    try:
        yield
    except sqlite3.IntegrityError as exc:
        conn.execute(f"ROLLBACK TO {nom}")
        conn.execute(f"RELEASE {nom}")
        if str(exc) in MESSAGES_DECLENCHEURS:

            logging.info("Page périmée (déclencheur de la base) : %s", exc)
            declencheur = next(m for m in MESSAGES_DECLENCHEURS if m == str(exc))
            raise RefusReleve('course', "La page était périmée (%s) : rechargez-la puis recommencez." % declencheur) from exc
        raise
    except BaseException:
        conn.execute(f"ROLLBACK TO {nom}")
        conn.execute(f"RELEASE {nom}")
        raise
    conn.execute(f"RELEASE {nom}")

def _journaliser(conn, type_action, id_societe, entite_id, description, apres=None):
    """Documentation retirée de la version publique."""
    conn.execute(
        "INSERT INTO journal_audit (date_action, type_action, entite_type, entite_id, description, detail_avant, "
        "detail_apres, est_automatique, id_societe) VALUES (?, ?, 'releves_liasse', ?, ?, '', ?, 0, ?)",
        (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), type_action, str(entite_id), description,
         json.dumps(apres, ensure_ascii=False) if apres is not None else '', id_societe))

def _texte_libre(texte, nom, maximum, type_refus):
    """Documentation retirée de la version publique."""
    brut = ' '.join(str(texte if texte is not None else '').split())
    if not brut.isprintable():
        raise RefusReleve(type_refus, "%s : le texte contient un caractère invisible, retirez-le et recommencez." % nom)
    if len(brut) > maximum:
        raise RefusReleve(type_refus, "%s : %d caractères au plus (il en compte %d)." % (nom, maximum, len(brut)))
    return brut

def _identifiant(valeur, nom):
    """Documentation retirée de la version publique."""
    if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < 1 or valeur > IDENTIFIANT_MAX:
        raise RefusReleve('perime', "%s : identifiant illisible, rouvrez la liste et recommencez." % nom, statut=400)
    return valeur

_RE_DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
_RE_MONTANT = re.compile(r'-?[0-9]{1,%d}' % CHIFFRES_MAX)
_RE_CODE = re.compile(r'[A-Za-z0-9Ø ./-]+')
_BLANCS_MONTANT = '    '
_MOINS_TYPOGRAPHIQUES = '−–‒'
MESSAGE_MONTANT = "Montant illisible : la liasse est en euros entiers, sans centimes."
MESSAGE_CODE = "Code de case illisible : recopiez-le tel qu'il est imprimé (lettres, chiffres, tiret)."

def lire_euros_signes(texte):
    """Documentation retirée de la version publique."""
    if texte is None:
        return None
    brut = str(texte)
    for blanc in _BLANCS_MONTANT:
        brut = brut.replace(blanc, '')
    brut = brut.strip()
    if brut == '':
        return None
    for moins in _MOINS_TYPOGRAPHIQUES:
        brut = brut.replace(moins, '-')
    if not _RE_MONTANT.fullmatch(brut):
        raise RefusReleve('montant', MESSAGE_MONTANT)
    return int(brut)

def normaliser_code(texte):
    """Documentation retirée de la version publique."""
    brut = ' '.join(str(texte if texte is not None else '').split())
    if not brut or len(brut) > LONGUEUR_CODE or not _RE_CODE.fullmatch(brut):
        raise RefusReleve('code', MESSAGE_CODE)
    return brut

def _cle_de_comparaison(code):
    """Documentation retirée de la version publique."""
    return ''.join(code.split()).lower()

def _lire_date(texte, nom):
    brut = (texte or '').strip() if isinstance(texte, str) or texte is None else ''
    if not _RE_DATE.fullmatch(brut):
        raise RefusReleve('dates', "%s : date illisible, choisissez une date du calendrier." % nom)
    try:
        date.fromisoformat(brut)
    except ValueError:
        raise RefusReleve('dates', "%s : cette date n'existe pas, choisissez une date du calendrier." % nom) from None
    return brut

def refus_plancher(conn, periode_fin):
    """Documentation retirée de la version publique."""
    try:
        verifier_plancher(conn, {'date_fin': periode_fin}, 'cloture')
    except ImportBalanceInvalide:
        plancher = libelle_plancher(conn)
        return RefusReleve(
            'plancher',
            "Cette base ne contient pas de données avant le %s : une liasse reçue dont la période finit plus tôt "
            "ne peut pas y être contrôlée." % plancher,
            {'plancher': plancher, 'fin': periode_fin})
    return None

def _societe_connue(conn, id_societe):
    """Documentation retirée de la version publique."""
    societe = _ligne(conn, "SELECT COALESCE(archive, 0) AS archive FROM societes WHERE id_societe = ?", (id_societe,))
    if not societe:
        raise RefusReleve('societe', "Société introuvable : choisissez une société de la liste.", statut=400)
    if societe['archive']:
        raise RefusReleve('societe', "Cette société est archivée : choisissez une société de la liste, ou désarchivez-la d'abord.",
                          {'id_societe': id_societe})

def releve_par_id(conn, id_releve):
    """Documentation retirée de la version publique."""
    if isinstance(id_releve, bool) or not isinstance(id_releve, int) or id_releve < 1 or id_releve > IDENTIFIANT_MAX:
        return None
    return _ligne(conn, "SELECT * FROM releves_liasse WHERE id = ?", (id_releve,))

def releve_en_vigueur(conn, id_societe, nature, periode_debut, periode_fin, variante='initiale'):
    """Documentation retirée de la version publique."""
    return _ligne(
        conn,
        "SELECT * FROM releves_liasse r WHERE r.id_societe = ? AND r.nature = ? AND r.periode_debut = ? AND r.periode_fin = ? "
        "AND r.variante = ? AND " + _EN_VIGUEUR + " ORDER BY r.id DESC LIMIT 1",
        (id_societe, nature, periode_debut, periode_fin, variante))

_DERNIERE_DE_LA_CASE = ("c.id = (SELECT MAX(x.id) FROM releves_liasse_cases x WHERE x.id_releve = c.id_releve "
                        "AND x.formulaire = c.formulaire AND x.portee = c.portee AND x.code_recu = c.code_recu "
                        "AND x.colonne = c.colonne)")

def cases_en_vigueur(conn, id_releve):
    """Documentation retirée de la version publique."""
    return _lignes(
        conn,
        "SELECT * FROM releves_liasse_cases c WHERE c.id_releve = ? AND c.retire = 0 AND " + _DERNIERE_DE_LA_CASE
        + " ORDER BY c.formulaire, c.portee, c.code_recu, c.colonne",
        (id_releve,))

def historique_case(conn, id_releve, formulaire, portee, code_recu, colonne):
    """Documentation retirée de la version publique."""
    return _lignes(
        conn,
        "SELECT * FROM releves_liasse_cases WHERE id_releve = ? AND formulaire = ? AND portee = ? AND code_recu = ? "
        "AND colonne = ? ORDER BY id",
        (id_releve, formulaire, portee, code_recu, colonne))

def jeton_etat(conn, id_releve):
    """Documentation retirée de la version publique."""
    return conn.execute("SELECT COALESCE(MAX(id), 0) FROM releves_liasse_cases WHERE id_releve = ?", (id_releve,)).fetchone()[0]

def creer_releve(conn, id_societe, nature, periode_debut, periode_fin, presentation, note='', variante='initiale'):
    """Documentation retirée de la version publique."""
    _societe_connue(conn, id_societe)
    if nature not in NATURES_STOCKEES:
        raise RefusReleve('nature', "Cette déclaration n'est pas prévue : choisissez-la dans la liste.", statut=400)
    if presentation not in PRESENTATIONS_SAISIE:
        raise RefusReleve('presentation', "Cette présentation de la pièce n'est pas prévue : choisissez-la dans la liste.",
                          statut=400)
    if variante not in VARIANTES:
        raise RefusReleve('variante', "Cette variante n'est pas prévue : choisissez initiale ou rectificative.", statut=400)
    debut = _lire_date(periode_debut, 'Début de période')
    fin = _lire_date(periode_fin, 'Fin de période')
    if debut > fin:
        raise RefusReleve('dates', "La période finit avant de commencer : le début doit précéder la fin.")
    note = _texte_libre(note, 'Note', LONGUEUR_NOTE, 'note')
    refus = refus_plancher(conn, fin)
    if refus is not None:
        raise refus
    en_place = releve_en_vigueur(conn, id_societe, nature, debut, fin, variante)
    if en_place is not None:
        raise RefusReleve(
            'doublon',
            "Une liasse reçue est déjà saisie pour cette déclaration et cette période (n° %d) : complétez-la, ou annulez-la."
            % en_place['id'], {'id_releve': en_place['id'], 'variante': variante})
    with _atomique(conn):
        curseur = conn.execute(
            "INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation, variante, note) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)", (id_societe, nature, debut, fin, presentation, variante, note))
        identifiant = curseur.lastrowid
        _journaliser(conn, 'releve_liasse_cree', id_societe, identifiant,
                     "Liasse reçue créée (%s, du %s au %s, %s, %s)" % (nature, debut, fin, presentation, variante),
                     {'nature': nature, 'periode_debut': debut, 'periode_fin': fin, 'presentation': presentation,
                      'variante': variante})
    return identifiant

def annuler_releve(conn, id_releve, motif):
    """Documentation retirée de la version publique."""
    identifiant = _identifiant(id_releve, 'Liasse reçue')
    cible = releve_par_id(conn, identifiant)
    if cible is None:
        raise RefusReleve('perime', "Cette liasse reçue n'existe pas : rouvrez la liste et recommencez.", statut=400)
    motif = _texte_libre(motif, 'Motif', LONGUEUR_MOTIF, 'annule')
    if motif == '':
        raise RefusReleve('annule', "Dites pourquoi vous annulez cette liasse reçue : le motif est obligatoire.")
    if cible['annule_id'] is not None:
        raise RefusReleve('annule', "Cette ligne est elle-même une annulation : on n'annule pas une annulation.",
                          {'id_releve': identifiant})
    if _ligne(conn, "SELECT 1 AS ok FROM releves_liasse WHERE annule_id = ?", (identifiant,)):
        raise RefusReleve('annule', "Cette liasse reçue est déjà annulée.", {'id_releve': identifiant})
    with _atomique(conn):
        curseur = conn.execute(
            "INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation, variante, source, "
            "empreinte_fichier, annule_id, motif_annulation) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (cible['id_societe'], cible['nature'], cible['periode_debut'], cible['periode_fin'], cible['presentation'],
             cible['variante'], cible['source'], cible['empreinte_fichier'], identifiant, motif))
        nouveau = curseur.lastrowid
        _journaliser(conn, 'releve_liasse_annule', cible['id_societe'], nouveau,
                     "Liasse reçue n° %d annulée : %s" % (identifiant, motif), {'annule_id': identifiant, 'motif': motif})
    return nouveau

@dataclass(frozen=True)
class BilanSaisie:
    """Documentation retirée de la version publique."""
    crees: int
    corrigees: int
    retirees: int
    inchangees: int
    jeton: int

@dataclass(frozen=True)
class _Entree:
    code: str
    colonne: str
    genre: str
    valeur: object
    libelle: object

def _colonne_et_genre(colonne, genre=None):
    if colonne not in COLONNES_CASE:
        raise RefusReleve('code', "Colonne de case inconnue : choisissez N ou N-1.", statut=400)
    if genre is not None and genre not in GENRES:
        raise RefusReleve('code', "Genre de case inconnu : montant ou nombre.", statut=400)

def _entrees_de_la_saisie(saisies, codes_grille, lignes_libres):
    """Documentation retirée de la version publique."""
    grille = {}
    for (code, colonne), genre in dict(codes_grille).items():
        _colonne_et_genre(colonne, genre)
        grille[(normaliser_code(code), colonne)] = genre
    comparaison = {(_cle_de_comparaison(code), colonne) for code, colonne in grille}
    entrees, vues = [], set()

    def poser(code, colonne, genre, valeur, libelle):
        cle = (code, colonne)
        if cle in vues:
            raise RefusReleve('case_double', "Le code %s est saisi deux fois dans ce formulaire : une seule ligne par case." % code)
        vues.add(cle)
        entrees.append(_Entree(code, colonne, genre, valeur, libelle))

    for (code_tape, colonne), texte in dict(saisies).items():
        _colonne_et_genre(colonne)
        code = normaliser_code(code_tape)
        if (code, colonne) in grille:
            poser(code, colonne, grille[(code, colonne)], lire_euros_signes(texte), '')
        elif (_cle_de_comparaison(code), colonne) in comparaison:
            raise RefusReleve('code_de_la_grille', "Cette case est dans la grille, à la ligne %s : saisissez-la à sa ligne."
                              % code, {'code': code})
        else:
            poser(code, colonne, 'montant', lire_euros_signes(texte), None)
    for ligne in lignes_libres:
        code_tape, libelle_tape, colonne, texte = ligne
        _colonne_et_genre(colonne)
        code_vide = ' '.join(str(code_tape or '').split()) == ''
        libelle = _texte_libre(libelle_tape, 'Libellé lu', LONGUEUR_LIBELLE, 'libelle')
        valeur = lire_euros_signes(texte)
        montant_vide = valeur is None
        if code_vide and libelle == '' and montant_vide:
            continue
        if code_vide or montant_vide:
            raise RefusReleve('ligne_libre_incomplete', "Autre case lue sur la pièce : tapez le code ET le montant, ou laissez "
                              "toute la ligne vide.")
        code = normaliser_code(code_tape)
        if (_cle_de_comparaison(code), colonne) in comparaison:
            raise RefusReleve('code_de_la_grille', "Cette case est dans la grille, à la ligne %s : saisissez-la à sa ligne."
                              % code, {'code': code})
        poser(code, colonne, 'montant', valeur, libelle)
    return entrees

def enregistrer_cases(conn, id_releve, formulaire, portee, saisies, codes_grille, jeton, lignes_libres=(), portees_admises=None):
    """Documentation retirée de la version publique."""
    identifiant = _identifiant(id_releve, 'Liasse reçue')
    releve = releve_par_id(conn, identifiant)
    if releve is None:
        raise RefusReleve('perime', "Cette liasse reçue n'existe pas : rouvrez la liste et recommencez.", statut=400)
    if releve['annule_id'] is not None or _ligne(conn, "SELECT 1 AS ok FROM releves_liasse WHERE annule_id = ?", (identifiant,)):
        raise RefusReleve('annule', "Cette liasse reçue est annulée : elle ne reçoit plus de case.", {'id_releve': identifiant})
    if not isinstance(formulaire, str) or formulaire != formulaire.strip() or not 1 <= len(formulaire) <= LONGUEUR_FORMULAIRE:
        raise RefusReleve('code', "Formulaire illisible : rouvrez la page et recommencez.", statut=400)
    if not isinstance(portee, str) or len(portee) > LONGUEUR_PORTEE or not portee.isprintable() or portee != portee.strip():
        raise RefusReleve('portee', "Portée illisible : rouvrez la page et recommencez.", statut=400)
    if portees_admises is None:
        if portee != '':
            raise RefusReleve('portee', "Ce formulaire n'a pas de portée : rouvrez la page et recommencez.", {'portee': portee},
                              statut=400)
    elif portee not in portees_admises:
        raise RefusReleve('portee', "Cette portée n'existe pas pour ce formulaire : rouvrez la page et recommencez.",
                          {'portee': portee}, statut=400)
    if jeton != jeton_etat(conn, identifiant):
        raise RefusReleve('perime', "La saisie a changé depuis l'affichage de cette page : rechargez-la.", {'id_releve': identifiant})
    entrees = _entrees_de_la_saisie(saisies, codes_grille, lignes_libres)
    ecrits = {'crees': 0, 'corrigees': 0, 'retirees': 0, 'inchangees': 0}
    with _atomique(conn):
        for entree in entrees:
            valeur = entree.valeur
            derniere = _ligne(
                conn,
                "SELECT * FROM releves_liasse_cases WHERE id_releve = ? AND formulaire = ? AND portee = ? AND code_recu = ? "
                "AND colonne = ? ORDER BY id DESC LIMIT 1", (identifiant, formulaire, portee, entree.code, entree.colonne))
            en_vigueur = derniere if derniere is not None and not derniere['retire'] else None
            if entree.libelle is not None:
                libelle = entree.libelle
            else:
                libelle = en_vigueur['libelle_lu'] if en_vigueur else ''
            if valeur is None:
                if en_vigueur is None:
                    ecrits['inchangees'] += 1
                    continue
                conn.execute(
                    "INSERT INTO releves_liasse_cases (id_releve, formulaire, portee, code_recu, libelle_lu, colonne, genre, "
                    "valeur, retire, remplace_id) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 1, ?)",
                    (identifiant, formulaire, portee, entree.code, en_vigueur['libelle_lu'], entree.colonne,
                     en_vigueur['genre'], derniere['id']))
                ecrits['retirees'] += 1
                continue
            if en_vigueur is not None and en_vigueur['valeur'] == valeur and en_vigueur['libelle_lu'] == libelle:
                ecrits['inchangees'] += 1
                continue
            conn.execute(
                "INSERT INTO releves_liasse_cases (id_releve, formulaire, portee, code_recu, libelle_lu, colonne, genre, valeur, "
                "retire, remplace_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)",
                (identifiant, formulaire, portee, entree.code, libelle, entree.colonne, entree.genre, valeur,
                 derniere['id'] if derniere is not None else None))
            ecrits['corrigees' if derniere is not None and en_vigueur is not None else 'crees'] += 1
        if ecrits['crees'] or ecrits['corrigees'] or ecrits['retirees']:
            _journaliser(conn, 'releve_liasse_cases_saisies', releve['id_societe'], identifiant,
                         "Liasse reçue n° %d, formulaire %s : %d case(s) saisie(s), %d corrigée(s), %d retirée(s)"
                         % (identifiant, formulaire, ecrits['crees'], ecrits['corrigees'], ecrits['retirees']),
                         dict(ecrits, formulaire=formulaire, portee=portee))
    return BilanSaisie(jeton=jeton_etat(conn, identifiant), **ecrits)
