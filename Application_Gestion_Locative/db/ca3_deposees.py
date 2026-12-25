"""Documentation retirée de la version publique."""
import itertools
import json
import logging
import re
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime

from services import import_balance as ib
from services.refus_metier import RefusMetier

ID_MIGRATION = '20261109_tva1a_ca3'
ID_MIGRATION_LIGNES = '20261110_suites_s6_ca3_lignes'
CLE_MOTIF = 'tva_motif_prelevement'
LIMITE_CANDIDATS = 100
LONGUEUR_MAX_TEXTE = 200

_FORMAT_DATE = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]"
_SAVEPOINTS = itertools.count(1)

class TvaSaisieInvalide(RefusMetier):
    """Documentation retirée de la version publique."""

    def __init__(self, message, issue=None, statut=422):
        super().__init__(message)
        self.issue = issue
        self.statut = statut

def _controle_date(colonne):
    """Documentation retirée de la version publique."""
    return (f"CHECK (typeof({colonne}) = 'text' AND length({colonne}) = 10 AND {colonne} GLOB '{_FORMAT_DATE}' "
            f"AND date({colonne}) IS {colonne})")

def _entier(colonne, minimum=0):
    """Documentation retirée de la version publique."""
    return f"CHECK (typeof({colonne}) = 'integer' AND {colonne} >= {minimum})"

_BLANCS_SQL = ("' ' || char(9) || char(10) || char(11) || char(12) || char(13) || char(160) || char(8199) || char(8239)")

DDL_CA3 = f"""CREATE TABLE IF NOT EXISTS ca3_deposees (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe              TEXT NOT NULL REFERENCES societes(id_societe) ON DELETE RESTRICT,
    periode_debut           TEXT NOT NULL {_controle_date('periode_debut')},
    periode_fin             TEXT NOT NULL {_controle_date('periode_fin')},
    tva_collectee_euros     INTEGER NOT NULL {_entier('tva_collectee_euros')},
    tva_deductible_euros    INTEGER NOT NULL {_entier('tva_deductible_euros')},
    credit_impute_euros     INTEGER NOT NULL {_entier('credit_impute_euros')},
    net_a_payer_euros       INTEGER NOT NULL {_entier('net_a_payer_euros')},
    credit_a_reporter_euros INTEGER NOT NULL {_entier('credit_a_reporter_euros')},
    date_depot              TEXT NOT NULL {_controle_date('date_depot')},
    reference               TEXT NOT NULL DEFAULT '' CHECK (typeof(reference) = 'text'),
    source                  TEXT NOT NULL DEFAULT 'saisie' CHECK (source IN ('saisie')),
    rectifie_id             INTEGER REFERENCES ca3_deposees(id) ON DELETE RESTRICT,
    annule_id               INTEGER REFERENCES ca3_deposees(id) ON DELETE RESTRICT,
    motif_annulation        TEXT NOT NULL DEFAULT '' CHECK (typeof(motif_annulation) = 'text'),
    saisi_le                TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (periode_debut <= periode_fin),
    CHECK (date_depot >= periode_fin),
    CHECK (id > 0),
    CHECK (rectifie_id IS NULL OR rectifie_id <> id),
    CHECK (annule_id IS NULL OR annule_id <> id),
    CHECK (annule_id IS NULL OR annule_id IS rectifie_id),
    CHECK (annule_id IS NULL OR length(trim(motif_annulation, {_BLANCS_SQL})) > 0)
)"""

DDL_COMPTABILISEE = f"""CREATE TABLE IF NOT EXISTS tva_comptabilisee (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe          TEXT NOT NULL REFERENCES societes(id_societe) ON DELETE RESTRICT,
    periode_debut       TEXT NOT NULL {_controle_date('periode_debut')},
    periode_fin         TEXT NOT NULL {_controle_date('periode_fin')},
    collectee_centimes  INTEGER NOT NULL {_entier('collectee_centimes')},
    deductible_centimes INTEGER NOT NULL {_entier('deductible_centimes')},
    origine             TEXT NOT NULL DEFAULT '' CHECK (typeof(origine) = 'text'),
    remplace_id         INTEGER REFERENCES tva_comptabilisee(id) ON DELETE RESTRICT,
    annule_id           INTEGER REFERENCES tva_comptabilisee(id) ON DELETE RESTRICT,
    motif_annulation    TEXT NOT NULL DEFAULT '' CHECK (typeof(motif_annulation) = 'text'),
    saisi_le            TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (periode_debut <= periode_fin),
    CHECK (id > 0),
    CHECK (remplace_id IS NULL OR remplace_id <> id),
    CHECK (annule_id IS NULL OR annule_id <> id),
    CHECK (annule_id IS NULL OR annule_id IS remplace_id),
    CHECK (annule_id IS NULL OR length(trim(motif_annulation, {_BLANCS_SQL})) > 0)
)"""

DDL_PRELEVEMENTS = f"""CREATE TABLE IF NOT EXISTS tva_prelevements (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe       TEXT NOT NULL REFERENCES societes(id_societe) ON DELETE RESTRICT,
    date_prelevement TEXT NOT NULL {_controle_date('date_prelevement')},
    montant_centimes INTEGER NOT NULL {_entier('montant_centimes', 1)},
    periode_debut    TEXT NOT NULL {_controle_date('periode_debut')},
    periode_fin      TEXT NOT NULL {_controle_date('periode_fin')},
    id_ligne_releve  TEXT CHECK (id_ligne_releve IS NULL OR typeof(id_ligne_releve) = 'text'),
    annule_id        INTEGER REFERENCES tva_prelevements(id) ON DELETE RESTRICT,
    saisi_le         TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (periode_debut <= periode_fin),
    CHECK (id > 0),
    CHECK (annule_id IS NULL OR annule_id <> id)
)"""

_MEME_PERIODE = ("id_societe = NEW.id_societe AND periode_debut = NEW.periode_debut AND periode_fin = NEW.periode_fin")

DDL_INDEX = (
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_ca3_deposees_periode ON ca3_deposees "
    "(id_societe, periode_debut, periode_fin) WHERE rectifie_id IS NULL",
    "CREATE INDEX IF NOT EXISTS idx_ca3_deposees_societe ON ca3_deposees (id_societe, periode_fin)",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_tva_comptabilisee_periode ON tva_comptabilisee "
    "(id_societe, periode_debut, periode_fin) WHERE remplace_id IS NULL",
    "CREATE INDEX IF NOT EXISTS idx_tva_comptabilisee_societe ON tva_comptabilisee (id_societe, periode_fin)",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_tva_prelevements_annule ON tva_prelevements (annule_id) "
    "WHERE annule_id IS NOT NULL",
    "CREATE INDEX IF NOT EXISTS idx_tva_prelevements_societe ON tva_prelevements (id_societe, periode_fin)",
    "CREATE INDEX IF NOT EXISTS idx_tva_prelevements_ligne ON tva_prelevements (id_ligne_releve)",
)

_ID_PAS_DERNIER = "NEW.id IS NOT NULL AND NEW.id > 0 AND NEW.id <= (SELECT COALESCE(MAX(id), 0) FROM {table})"

_DERNIERE_DE_SA_PERIODE = ("m.id = (SELECT MAX(x.id) FROM {table} x WHERE x.id_societe = m.id_societe "
                           "AND x.periode_debut = m.periode_debut AND x.periode_fin = m.periode_fin)")

_ANNULATION_VALIDE = ("NEW.annule_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM {table} p WHERE p.id = NEW.annule_id "
                      "AND p.annule_id IS NULL AND p.id_societe = NEW.id_societe AND p.periode_debut = NEW.periode_debut "
                      "AND p.periode_fin = NEW.periode_fin)")

_CA3_QUI_CHEVAUCHE = ("NEW.annule_id IS NULL AND EXISTS (SELECT 1 FROM ca3_deposees m WHERE m.id_societe = NEW.id_societe "
                      "AND (m.periode_debut <> NEW.periode_debut OR m.periode_fin <> NEW.periode_fin) "
                      "AND m.periode_debut <= NEW.periode_fin AND m.periode_fin >= NEW.periode_debut AND m.annule_id IS NULL "
                      "AND " + _DERNIERE_DE_SA_PERIODE.format(table='ca3_deposees') + ")")

DECLENCHEURS = (
    ('trg_ca3_deposees_pas_de_modification', 'ca3_deposees', 'UPDATE', None,
     'Une CA3 saisie ne se modifie pas : rectifiez-la, la dernière fait foi.'),
    ('trg_ca3_deposees_pas_de_suppression', 'ca3_deposees', 'DELETE', None,
     'Une CA3 saisie ne se supprime pas : rectifiez-la, la dernière fait foi.'),
    ('trg_ca3_deposees_id_deja_pris', 'ca3_deposees', 'INSERT',
     _ID_PAS_DERNIER.format(table='ca3_deposees'),
     'Une CA3 saisie ne se remplace pas : rectifiez-la.'),
    ('trg_ca3_deposees_doublon', 'ca3_deposees', 'INSERT',
     'NEW.rectifie_id IS NULL AND EXISTS (SELECT 1 FROM ca3_deposees WHERE ' + _MEME_PERIODE + ' AND rectifie_id IS NULL)',
     'Une CA3 est déjà saisie pour cette période : rectifiez-la.'),
    ('trg_ca3_deposees_rectification_valide', 'ca3_deposees', 'INSERT',
     'NEW.rectifie_id IS NOT NULL AND NEW.rectifie_id IS NOT '
     '(SELECT MAX(id) FROM ca3_deposees WHERE ' + _MEME_PERIODE + ')',
     'Une rectification vise la dernière CA3 de la même période.'),
    ('trg_ca3_deposees_annulation_valide', 'ca3_deposees', 'INSERT', _ANNULATION_VALIDE.format(table='ca3_deposees'),
     'Une annulation vise une CA3 non annulée de la même période.'),
    ('trg_ca3_deposees_chevauchement', 'ca3_deposees', 'INSERT', _CA3_QUI_CHEVAUCHE,
     'Cette CA3 chevauche une CA3 en vigueur d\'une autre période : annulez d\'abord cette CA3.'),
    ('trg_tva_comptabilisee_pas_de_modification', 'tva_comptabilisee', 'UPDATE', None,
     'Une TVA comptabilisée saisie ne se modifie pas : remplacez-la, la dernière fait foi.'),
    ('trg_tva_comptabilisee_pas_de_suppression', 'tva_comptabilisee', 'DELETE', None,
     'Une TVA comptabilisée saisie ne se supprime pas : remplacez-la, la dernière fait foi.'),
    ('trg_tva_comptabilisee_id_deja_pris', 'tva_comptabilisee', 'INSERT',
     _ID_PAS_DERNIER.format(table='tva_comptabilisee'),
     'Une TVA comptabilisée saisie ne se remplace pas par écrasement : saisissez la valeur remplaçante.'),
    ('trg_tva_comptabilisee_doublon', 'tva_comptabilisee', 'INSERT',
     'NEW.remplace_id IS NULL AND EXISTS (SELECT 1 FROM tva_comptabilisee WHERE ' + _MEME_PERIODE + ' AND remplace_id IS NULL)',
     'Une TVA comptabilisée est déjà saisie pour cette période : remplacez-la.'),
    ('trg_tva_comptabilisee_remplacement_valide', 'tva_comptabilisee', 'INSERT',
     'NEW.remplace_id IS NOT NULL AND NEW.remplace_id IS NOT '
     '(SELECT MAX(id) FROM tva_comptabilisee WHERE ' + _MEME_PERIODE + ')',
     'Un remplacement vise la dernière ligne de la même période.'),
    ('trg_tva_comptabilisee_annulation_valide', 'tva_comptabilisee', 'INSERT',
     _ANNULATION_VALIDE.format(table='tva_comptabilisee'),
     'Une annulation vise une ligne non annulée de la même période.'),
    ('trg_tva_prelevements_pas_de_modification', 'tva_prelevements', 'UPDATE', None,
     'Un prélèvement saisi ne se modifie pas : annulez son rattachement par une ligne neuve.'),
    ('trg_tva_prelevements_pas_de_suppression', 'tva_prelevements', 'DELETE', None,
     'Un prélèvement saisi ne se supprime pas : annulez son rattachement par une ligne neuve.'),
    ('trg_tva_prelevements_id_deja_pris', 'tva_prelevements', 'INSERT',
     _ID_PAS_DERNIER.format(table='tva_prelevements'),
     'Un prélèvement saisi ne se remplace pas : annulez son rattachement par une ligne neuve.'),
    ('trg_tva_prelevements_releve_deja_rattache', 'tva_prelevements', 'INSERT',
     'NEW.id_ligne_releve IS NOT NULL AND NEW.annule_id IS NULL AND EXISTS (SELECT 1 FROM tva_prelevements p '
     'WHERE p.id_ligne_releve = NEW.id_ligne_releve AND p.annule_id IS NULL '
     'AND NOT EXISTS (SELECT 1 FROM tva_prelevements c WHERE c.annule_id = p.id))',
     'Cette ligne du relevé est déjà rattachée à un prélèvement : annulez ce rattachement avant d\'en refaire un.'),
    ('trg_tva_prelevements_annulation_valide', 'tva_prelevements', 'INSERT',
     'NEW.annule_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM tva_prelevements p WHERE p.id = NEW.annule_id '
     'AND p.annule_id IS NULL AND p.id_societe = NEW.id_societe AND p.montant_centimes = NEW.montant_centimes '
     'AND p.periode_debut = NEW.periode_debut AND p.periode_fin = NEW.periode_fin '
     'AND NOT EXISTS (SELECT 1 FROM tva_prelevements c WHERE c.annule_id = p.id))',
     'Une annulation vise un prélèvement de la même société, non encore annulé, avec le même montant et la même période.'),
)

MESSAGES_DECLENCHEURS = frozenset(d[4] for d in DECLENCHEURS)

def migrer_tva1a_ca3(conn):
    """Documentation retirée de la version publique."""
    for ddl in (DDL_CA3, DDL_COMPTABILISEE, DDL_PRELEVEMENTS) + DDL_INDEX:
        conn.execute(ddl)
    for nom, table, evenement, condition, message in DECLENCHEURS:
        quand = f" WHEN {condition}" if condition else ''
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS {nom} BEFORE {evenement} ON {table}{quand} "
                     f"BEGIN SELECT RAISE(ABORT, '{message.replace(chr(39), chr(39) * 2)}'); END")

LIGNES_CA3 = (('l25', 'Crédit de TVA (ligne 25)'), ('l26', 'Remboursement de crédit demandé (ligne 26)'),
              ('laa', 'Crédit transféré à la société tête de groupe (ligne AA)'),
              ('l15', 'TVA antérieurement déduite à reverser (ligne 15)'), ('l5b', 'Sommes à ajouter (ligne 5B)'),
              ('l21', 'Autre TVA à déduire (ligne 21)'), ('l2c', 'Sommes à imputer (ligne 2C)'))
COLONNES_LIGNES = tuple(cle + '_euros' for cle, _ in LIGNES_CA3)

def migrer_suites_s6_ca3_lignes(conn):
    """Documentation retirée de la version publique."""
    presentes = {r[1] for r in conn.execute("PRAGMA table_info(ca3_deposees)").fetchall()}
    for colonne in COLONNES_LIGNES:
        if colonne not in presentes:
            conn.execute(f"ALTER TABLE ca3_deposees ADD COLUMN {colonne} INTEGER "
                         f"CHECK ({colonne} IS NULL OR (typeof({colonne}) = 'integer' AND {colonne} >= 0))")

def lignes_sql(conn, requete, params=()):
    return [dict(r) for r in conn.execute(requete, params).fetchall()]

def ligne_sql(conn, requete, params=()):
    trouvees = lignes_sql(conn, requete, params)
    return trouvees[0] if trouvees else None

def _maintenant(maintenant):
    if maintenant is None:
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(maintenant, datetime):
        return maintenant.strftime('%Y-%m-%d %H:%M:%S')
    return str(maintenant)

@contextmanager
def _atomique(conn):
    """Documentation retirée de la version publique."""
    nom = f"tva1a_sp_{next(_SAVEPOINTS)}"
    conn.execute(f"SAVEPOINT {nom}")
    try:
        yield
    except sqlite3.IntegrityError as exc:
        conn.execute(f"ROLLBACK TO {nom}")
        conn.execute(f"RELEASE {nom}")
        if str(exc) in MESSAGES_DECLENCHEURS:

            logging.info("Page périmée (déclencheur de la base) : %s", exc)
            declencheur = next(m for m in MESSAGES_DECLENCHEURS if m == str(exc))
            raise TvaSaisieInvalide("La page était périmée (%s) : rechargez-la puis recommencez." % declencheur,
                                    {'type': 'recharger'}) from exc
        raise
    except BaseException:
        conn.execute(f"ROLLBACK TO {nom}")
        conn.execute(f"RELEASE {nom}")
        raise
    conn.execute(f"RELEASE {nom}")

def journaliser(conn, type_action, entite_type, id_societe, entite_id, description, apres=None, maintenant=None):
    """Documentation retirée de la version publique."""
    conn.execute(
        "INSERT INTO journal_audit (date_action, type_action, entite_type, entite_id, description, detail_avant, "
        "detail_apres, est_automatique, id_societe) VALUES (?, ?, ?, ?, ?, '', ?, 0, ?)",
        (_maintenant(maintenant), type_action, entite_type, str(entite_id), description,
         json.dumps(apres, ensure_ascii=False) if apres is not None else '', id_societe))

def ca3_de(conn, id_societe):
    """Documentation retirée de la version publique."""
    return lignes_sql(conn, "SELECT * FROM ca3_deposees WHERE id_societe = ? ORDER BY periode_debut, periode_fin, id",
                      (id_societe,))

def comptabilisees_de(conn, id_societe):
    return lignes_sql(conn, "SELECT * FROM tva_comptabilisee WHERE id_societe = ? ORDER BY periode_debut, periode_fin, id",
                      (id_societe,))

def prelevements_de(conn, id_societe):
    return lignes_sql(conn, "SELECT * FROM tva_prelevements WHERE id_societe = ? ORDER BY periode_debut, periode_fin, id",
                      (id_societe,))

def exercices_de(conn, id_societe):
    """Documentation retirée de la version publique."""
    return lignes_sql(conn, "SELECT id_exercice, date_debut, date_fin, statut FROM exercices_comptables "
                            "WHERE id_societe = ? AND COALESCE(archive, 0) = 0 ORDER BY date_debut DESC", (id_societe,))

def societes(conn):
    return lignes_sql(conn, "SELECT id_societe, nom_societe, assujetti_tva FROM societes "
                            "WHERE COALESCE(archive, 0) = 0 ORDER BY nom_societe")

def motif_prelevement(id_societe):
    """Documentation retirée de la version publique."""
    from db.operations import get_parametre
    return (get_parametre(CLE_MOTIF, '', id_societe) or '').strip()

def _echapper_like(motif):
    return motif.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')

def candidats_prelevement(conn, id_societe, motif, limite=LIMITE_CANDIDATS):
    """Documentation retirée de la version publique."""
    if not motif:
        return [], 0
    base = ("FROM releve_bancaire r WHERE r.id_societe = ? AND r.montant < 0 AND r.libelle LIKE ? ESCAPE '\\' "
            "AND NOT EXISTS (SELECT 1 FROM tva_prelevements p WHERE p.id_ligne_releve = r.id_ligne AND p.annule_id IS NULL "
            "AND NOT EXISTS (SELECT 1 FROM tva_prelevements c WHERE c.annule_id = p.id))")
    params = (id_societe, '%' + _echapper_like(motif) + '%')
    total = conn.execute("SELECT COUNT(*) " + base, params).fetchone()[0]
    lignes = lignes_sql(conn, "SELECT r.id_ligne, r.date_operation, r.libelle, ABS(r.montant) AS montant_centimes " + base +
                        " ORDER BY r.date_operation DESC, r.id_ligne LIMIT ?", params + (limite,))
    return lignes, total

_RE_DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
_RE_EUROS_ENTIERS = re.compile(r'[0-9]{1,9}')
_ESPACES = '   '

def lire_date(texte, nom):
    """Documentation retirée de la version publique."""
    brut = (texte or '').strip()
    if not _RE_DATE.fullmatch(brut):
        raise TvaSaisieInvalide("%s : date illisible, choisissez une date du calendrier." % nom)
    try:
        date.fromisoformat(brut)
    except ValueError:
        raise TvaSaisieInvalide("%s : cette date n'existe pas, choisissez une date du calendrier." % nom) from None
    return brut

def lire_euros_entiers(texte, nom):
    """Documentation retirée de la version publique."""
    brut = (texte or '').strip().replace('€', '')
    for espace in _ESPACES:
        brut = brut.replace(espace, '')
    if not _RE_EUROS_ENTIERS.fullmatch(brut):
        raise TvaSaisieInvalide("%s : montant en euros entiers attendu (par exemple 248), sans centimes ni signe moins. "
                                "Saisissez 0 s'il n'y a rien." % nom)
    return int(brut)

def lire_centimes(texte, nom):
    """Documentation retirée de la version publique."""
    from helpers import avec_raison, centimes_saisis_ou_none
    centimes = centimes_saisis_ou_none(texte)
    if centimes is None:
        raise TvaSaisieInvalide(avec_raison("%s : montant illisible, saisissez-le comme 1 234,56 (saisissez 0 s'il n'y a rien)." % nom, texte))
    if centimes < 0:
        raise TvaSaisieInvalide("%s : un montant négatif n'est pas admis, saisissez la valeur absolue." % nom)
    return centimes

def lire_periode(debut, fin):
    d = lire_date(debut, 'Début de période')
    f = lire_date(fin, 'Fin de période')
    if d > f:
        raise TvaSaisieInvalide("La période finit avant de commencer : le début (%s) doit précéder la fin (%s)."
                                % (ib.date_fr(d), ib.date_fr(f)))
    return d, f

def lire_texte(texte, nom):
    brut = (texte or '').strip()
    if len(brut) > LONGUEUR_MAX_TEXTE:
        raise TvaSaisieInvalide("%s : %d caractères au plus (il en compte %d)." % (nom, LONGUEUR_MAX_TEXTE, len(brut)))

    if '\x00' in brut:
        raise TvaSaisieInvalide("%s : le texte contient un caractère de code zéro (invisible), retirez-le et recommencez." % nom)
    return brut

def _societe_connue(conn, id_societe):
    """Documentation retirée de la version publique."""
    societe = ligne_sql(conn, "SELECT COALESCE(archive, 0) AS archive FROM societes WHERE id_societe = ?", (id_societe,))
    if not societe:
        raise TvaSaisieInvalide("Société introuvable : choisissez une société de la liste.")
    if societe['archive']:
        raise TvaSaisieInvalide("Cette société est archivée : choisissez une société de la liste, ou désarchivez-la d'abord "
                                "pour saisir sa TVA.", {'type': 'societe_archivee', 'id': id_societe})

def _exercice_archive_contient(conn, id_societe, jour):
    """Documentation retirée de la version publique."""
    return bool(ligne_sql(conn, "SELECT 1 AS present FROM exercices_comptables WHERE id_societe = ? AND COALESCE(archive, 0) = 1 "
                                "AND date_debut <= ? AND date_fin >= ?", (id_societe, jour, jour)))

def _exercices_ouverts_contenant(conn, id_societe, jour):
    """Documentation retirée de la version publique."""
    return lignes_sql(conn, "SELECT date_debut, date_fin FROM exercices_comptables WHERE id_societe = ? "
                            "AND COALESCE(archive, 0) = 0 AND date_debut <= ? AND date_fin >= ?", (id_societe, jour, jour))

SUITE_REFUS_ANNULATION = ". Rien n'a été annulé : cette ligne reste en vigueur."

def _refus_exercice_archive(jour, annulation=False):
    """Documentation retirée de la version publique."""
    return TvaSaisieInvalide(
        "L'exercice qui contient le %s est archivé : la saisie y est fermée (aucun écran ne le désarchive encore)%s"
        % (ib.date_fr(jour), SUITE_REFUS_ANNULATION if annulation else ''), {'type': 'exercice_archive'})

def verifier_annulation_permise(conn, id_societe, periode_fin):
    """Documentation retirée de la version publique."""
    if not _exercices_ouverts_contenant(conn, id_societe, periode_fin) and _exercice_archive_contient(conn, id_societe, periode_fin):
        raise _refus_exercice_archive(periode_fin, annulation=True)

def verifier_plancher(conn, id_societe, periode_fin):
    """Documentation retirée de la version publique."""
    from db.plancher import date_plancher, libelle_plancher
    plancher = date_plancher(conn)
    contenants = _exercices_ouverts_contenant(conn, id_societe, periode_fin)
    if contenants and any(e['date_fin'] >= plancher for e in contenants):
        return
    if contenants or periode_fin < plancher:
        raise TvaSaisieInvalide(
            "Cette période est antérieure au plancher de saisie (%s). Le plancher ne se règle pas encore depuis un écran."
            % libelle_plancher(conn), {'type': 'plancher'})

    if _exercice_archive_contient(conn, id_societe, periode_fin):
        raise _refus_exercice_archive(periode_fin)
    raise TvaSaisieInvalide(
        "Aucun exercice de cette société ne contient le %s : créez l'exercice dans « Comptes et exercices » avant de "
        "saisir cette période." % ib.date_fr(periode_fin), {'type': 'exercice'})

def _derniere(conn, table, id_societe, debut, fin):
    return ligne_sql(conn, f"SELECT * FROM {table} WHERE id_societe = ? AND periode_debut = ? AND periode_fin = ? "
                           "ORDER BY id DESC LIMIT 1", (id_societe, debut, fin))

_ISSUE_RESSAISIE = {'rectifier_ca3': 'ressaisir_ca3', 'remplacer_comptabilisee': 'ressaisir_comptabilisee'}

def _verifier_chaine(conn, table, id_societe, debut, fin, vise_id, genre, issue_type):
    """Documentation retirée de la version publique."""
    derniere = _derniere(conn, table, id_societe, debut, fin)
    if vise_id is None:
        if derniere and derniere['annule_id'] is None:
            raise TvaSaisieInvalide(
                "%s existe déjà pour cette période (saisie n° %d) : corrigez-la au lieu d'en saisir une seconde." % (genre, derniere['id']),
                {'type': issue_type, 'id': derniere['id']})
        return derniere['id'] if derniere else None
    cible = ligne_sql(conn, f"SELECT * FROM {table} WHERE id = ?", (vise_id,))
    if not cible or cible['id_societe'] != id_societe:
        raise TvaSaisieInvalide("La ligne à corriger est introuvable : rouvrez la liste et choisissez-la de nouveau.")
    if (cible['periode_debut'], cible['periode_fin']) != (debut, fin):
        raise TvaSaisieInvalide("Une correction porte sur la même période que la ligne corrigée (du %s au %s)."
                                % (ib.date_fr(cible['periode_debut']), ib.date_fr(cible['periode_fin'])))
    if derniere['annule_id'] is not None:

        raise TvaSaisieInvalide(
            "%s de cette période a été annulée (motif : %s) : saisissez de nouveau la période au lieu de la corriger."
            % (genre, derniere['motif_annulation']),
            {'type': _ISSUE_RESSAISIE[issue_type], 'debut': debut, 'fin': fin})
    if derniere['id'] != vise_id:
        raise TvaSaisieInvalide(
            "Cette ligne a déjà été corrigée depuis (la dernière est la saisie n° %d) : corrigez la dernière." % derniere['id'],
            {'type': issue_type, 'id': derniere['id']})
    return vise_id

IDENTIFIANT_MAX = 2 ** 63 - 1

def _entier_id(valeur):
    if valeur in (None, ''):
        return None
    try:
        entier = int(valeur)
    except (TypeError, ValueError):
        raise TvaSaisieInvalide("La ligne à corriger est illisible : rouvrez la liste et choisissez-la de nouveau.") from None
    if abs(entier) > IDENTIFIANT_MAX:
        raise TvaSaisieInvalide("Cet identifiant n'existe pas (nombre démesuré) : rouvrez la liste et choisissez la ligne de "
                                "nouveau.", statut=400)
    return entier

CHAMPS_CA3 = (('tva_collectee', 'TVA collectée (ligne 16)'), ('tva_deductible', 'TVA déductible totale (ligne 23)'),
              ('credit_impute', 'Crédit imputé (ligne 22)'), ('net_a_payer', 'TVA nette due (ligne 28)'),
              ('credit_a_reporter', 'Crédit à reporter (ligne 27)'))

MESSAGE_INCOHERENCE_CA3 = ("La CA3 saisie n'est pas cohérente : vérifiez les lignes 16, 23, 27 et 28 (la TVA collectée moins la "
                           "déductible totale doit égaler le net à payer moins le crédit à reporter).")

SUITE_INCOHERENCE_SANS_L25 = (" Si un remboursement (ligne 26) ou un transfert (AA) a été demandé, rectifiez la CA3 pour saisir "
                              "les lignes 25, 26 et AA.")
MESSAGE_INCOHERENCE_L25 = ("La CA3 saisie n'est pas cohérente : vérifiez les lignes 16, 23, 25 et 28 (la TVA collectée moins la "
                           "déductible totale doit égaler la TVA nette due moins le crédit de la ligne 25, et une CA3 n'a pas à "
                           "la fois un crédit en ligne 25 et une TVA nette due en ligne 28).")
MESSAGE_INCOHERENCE_L27 = ("La ligne 27 ne correspond pas aux lignes 25, 26 et AA saisies : vérifiez la pièce.")

def incoherences_ca3(ligne):
    """Documentation retirée de la version publique."""
    l16, l23, l28, l27 = (ligne['tva_collectee_euros'], ligne['tva_deductible_euros'], ligne['net_a_payer_euros'],
                          ligne['credit_a_reporter_euros'])
    l25 = ligne.get('l25_euros')
    if l25 is None:
        if l16 - l23 != l28 - l27:
            return [MESSAGE_INCOHERENCE_CA3 + SUITE_INCOHERENCE_SANS_L25]
        return []
    messages = []
    if l16 - l23 != l28 - l25 or (l25 != 0 and l28 != 0):
        messages.append(MESSAGE_INCOHERENCE_L25)
    l26, laa = ligne.get('l26_euros'), ligne.get('laa_euros')
    if l26 is not None and laa is not None and l27 != l25 - l26 - laa:
        messages.append(MESSAGE_INCOHERENCE_L27)
    return messages

def ca3_incoherente(ligne):
    """Documentation retirée de la version publique."""
    return bool(incoherences_ca3(ligne))

def avertissements_ca3(conn, identifiant):
    """Documentation retirée de la version publique."""
    ligne = ligne_sql(conn, "SELECT * FROM ca3_deposees WHERE id = ?", (identifiant,))
    return incoherences_ca3(ligne) if ligne else []

def avertissement_ca3(conn, identifiant):
    """Documentation retirée de la version publique."""
    return ' '.join(avertissements_ca3(conn, identifiant))

def _verifier_chevauchement_ca3(conn, id_societe, debut, fin):
    """Documentation retirée de la version publique."""
    gene = ligne_sql(
        conn, "SELECT m.* FROM ca3_deposees m WHERE m.id_societe = ? AND (m.periode_debut <> ? OR m.periode_fin <> ?) "
              "AND m.periode_debut <= ? AND m.periode_fin >= ? AND m.annule_id IS NULL AND m.id = (SELECT MAX(x.id) "
              "FROM ca3_deposees x WHERE x.id_societe = m.id_societe AND x.periode_debut = m.periode_debut "
              "AND x.periode_fin = m.periode_fin) ORDER BY m.periode_debut, m.periode_fin LIMIT 1",
        (id_societe, debut, fin, fin, debut))
    if gene:
        du_au = "du %s au %s" % (ib.date_fr(gene['periode_debut']), ib.date_fr(gene['periode_fin']))
        raise TvaSaisieInvalide(
            "Cette période chevauche la CA3 %s (saisie n° %d) : annulez d'abord la CA3 %s, puis saisissez celle-ci."
            % (du_au, gene['id'], du_au), {'type': 'annuler_ca3', 'id': gene['id']})

def saisir_ca3(conn, id_societe, champs, rectifie_id=None, maintenant=None):
    """Documentation retirée de la version publique."""
    _societe_connue(conn, id_societe)
    debut, fin = lire_periode(champs.get('periode_debut'), champs.get('periode_fin'))
    montants = {cle: lire_euros_entiers(champs.get(cle), nom) for cle, nom in CHAMPS_CA3}

    lignes = {cle: (None if champs.get(cle) is None else lire_euros_entiers(champs.get(cle), nom)) for cle, nom in LIGNES_CA3}
    depot = lire_date(champs.get('date_depot'), 'Date de dépôt')
    if depot < fin:
        raise TvaSaisieInvalide("La date de dépôt (%s) ne peut pas précéder la fin de la période (%s)."
                                % (ib.date_fr(depot), ib.date_fr(fin)))
    reference = lire_texte(champs.get('reference'), 'Référence')
    verifier_plancher(conn, id_societe, fin)
    rectifie_id = _entier_id(rectifie_id)
    lien = _verifier_chaine(conn, 'ca3_deposees', id_societe, debut, fin, rectifie_id, 'Une CA3', 'rectifier_ca3')
    _verifier_chevauchement_ca3(conn, id_societe, debut, fin)
    with _atomique(conn):
        curseur = conn.execute(
            "INSERT INTO ca3_deposees (id_societe, periode_debut, periode_fin, tva_collectee_euros, tva_deductible_euros, "
            "credit_impute_euros, net_a_payer_euros, credit_a_reporter_euros, date_depot, reference, source, rectifie_id, "
            "saisi_le, " + ', '.join(COLONNES_LIGNES) + ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'saisie', ?, ?, "
            + ', '.join('?' for _ in COLONNES_LIGNES) + ")",
            (id_societe, debut, fin, montants['tva_collectee'], montants['tva_deductible'], montants['credit_impute'],
             montants['net_a_payer'], montants['credit_a_reporter'], depot, reference, lien, _maintenant(maintenant),
             *(lignes[cle] for cle, _ in LIGNES_CA3)))
        identifiant = curseur.lastrowid
        journaliser(conn, 'ca3_rectifiee' if rectifie_id else 'ca3_saisie', 'ca3_deposees', id_societe, identifiant,
                    ("CA3 rectifiée" if rectifie_id else "CA3 saisie") + " du %s au %s" % (ib.date_fr(debut), ib.date_fr(fin)),
                    {**montants, **{cle + '_euros': lignes[cle] for cle, _ in LIGNES_CA3}, 'periode_debut': debut, 'periode_fin': fin, 'date_depot': depot, 'reference': reference,
                     'rectifie_id': lien}, maintenant)
    return identifiant

def saisir_comptabilisee(conn, id_societe, champs, remplace_id=None, maintenant=None):
    """Documentation retirée de la version publique."""
    _societe_connue(conn, id_societe)
    debut, fin = lire_periode(champs.get('periode_debut'), champs.get('periode_fin'))
    collectee = lire_centimes(champs.get('collectee'), 'TVA collectée')
    deductible = lire_centimes(champs.get('deductible'), 'TVA déductible')
    origine = lire_texte(champs.get('origine'), 'Origine')
    verifier_plancher(conn, id_societe, fin)
    remplace_id = _entier_id(remplace_id)
    lien = _verifier_chaine(conn, 'tva_comptabilisee', id_societe, debut, fin, remplace_id, 'Une TVA comptabilisée',
                            'remplacer_comptabilisee')
    with _atomique(conn):
        curseur = conn.execute(
            "INSERT INTO tva_comptabilisee (id_societe, periode_debut, periode_fin, collectee_centimes, deductible_centimes, "
            "origine, remplace_id, saisi_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (id_societe, debut, fin, collectee, deductible, origine, lien, _maintenant(maintenant)))
        identifiant = curseur.lastrowid
        journaliser(conn, 'tva_comptabilisee_remplacee' if remplace_id else 'tva_comptabilisee_saisie', 'tva_comptabilisee',
                    id_societe, identifiant,
                    ("TVA comptabilisée remplacée" if remplace_id else "TVA comptabilisée saisie")
                    + " du %s au %s" % (ib.date_fr(debut), ib.date_fr(fin)),
                    {'collectee_centimes': collectee, 'deductible_centimes': deductible, 'origine': origine,
                     'periode_debut': debut, 'periode_fin': fin, 'remplace_id': lien}, maintenant)
    return identifiant

def _cible_a_annuler(conn, table, id_societe, id_ligne, motif, issue_type, genre):
    """Documentation retirée de la version publique."""
    _societe_connue(conn, id_societe)
    texte = lire_texte(motif, "Motif de l'annulation")
    if not texte:
        raise TvaSaisieInvalide("Motif de l'annulation : indiquez pourquoi cette saisie est annulée (par exemple : "
                                "mauvaise période).")
    identifiant = _entier_id(id_ligne)
    cible = ligne_sql(conn, f"SELECT * FROM {table} WHERE id = ?", (identifiant,)) if identifiant else None
    if not cible or cible['id_societe'] != id_societe:
        raise TvaSaisieInvalide("%s à annuler est introuvable : rouvrez la liste et choisissez-la de nouveau." % genre)
    if cible['annule_id'] is not None or ligne_sql(conn, f"SELECT 1 AS ok FROM {table} WHERE annule_id = ?", (identifiant,)):
        raise TvaSaisieInvalide("Cette saisie est déjà annulée : rouvrez la liste.")
    derniere = _derniere(conn, table, id_societe, cible['periode_debut'], cible['periode_fin'])
    if derniere['annule_id'] is not None:
        raise TvaSaisieInvalide("Cette période est déjà annulée : rouvrez la liste.")

    verifier_annulation_permise(conn, id_societe, cible['periode_fin'])
    if derniere['id'] != identifiant:
        raise TvaSaisieInvalide(
            "Cette ligne a déjà été corrigée depuis (la dernière est la saisie n° %d) : annulez la dernière." % derniere['id'],
            {'type': issue_type, 'id': derniere['id']})
    return cible, texte

def annuler_ca3(conn, id_societe, id_ligne, motif, maintenant=None):
    """Documentation retirée de la version publique."""
    cible, texte = _cible_a_annuler(conn, 'ca3_deposees', id_societe, id_ligne, motif, 'annuler_ca3', 'La CA3')
    with _atomique(conn):
        curseur = conn.execute(
            "INSERT INTO ca3_deposees (id_societe, periode_debut, periode_fin, tva_collectee_euros, tva_deductible_euros, "
            "credit_impute_euros, net_a_payer_euros, credit_a_reporter_euros, date_depot, reference, source, rectifie_id, "
            "annule_id, motif_annulation, saisi_le, " + ', '.join(COLONNES_LIGNES)
            + ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'saisie', ?, ?, ?, ?, " + ', '.join('?' for _ in COLONNES_LIGNES) + ")",
            (id_societe, cible['periode_debut'], cible['periode_fin'], cible['tva_collectee_euros'],
             cible['tva_deductible_euros'], cible['credit_impute_euros'], cible['net_a_payer_euros'],
             cible['credit_a_reporter_euros'], cible['date_depot'], cible['reference'], cible['id'], cible['id'], texte,
             _maintenant(maintenant), *(cible[colonne] for colonne in COLONNES_LIGNES)))
        nouveau = curseur.lastrowid
        journaliser(conn, 'ca3_annulee', 'ca3_deposees', id_societe, nouveau,
                    "CA3 n° %d annulée (période du %s au %s) : %s" % (cible['id'], ib.date_fr(cible['periode_debut']),
                                                                      ib.date_fr(cible['periode_fin']), texte),
                    {'annule_id': cible['id'], 'motif': texte, **{c: cible[c] for c in COLONNES_LIGNES}}, maintenant)
    return nouveau

def annuler_comptabilisee(conn, id_societe, id_ligne, motif, maintenant=None):
    """Documentation retirée de la version publique."""
    cible, texte = _cible_a_annuler(conn, 'tva_comptabilisee', id_societe, id_ligne, motif, 'remplacer_comptabilisee',
                                    'La TVA comptabilisée')
    with _atomique(conn):
        curseur = conn.execute(
            "INSERT INTO tva_comptabilisee (id_societe, periode_debut, periode_fin, collectee_centimes, deductible_centimes, "
            "origine, remplace_id, annule_id, motif_annulation, saisi_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (id_societe, cible['periode_debut'], cible['periode_fin'], cible['collectee_centimes'],
             cible['deductible_centimes'], cible['origine'], cible['id'], cible['id'], texte, _maintenant(maintenant)))
        nouveau = curseur.lastrowid
        journaliser(conn, 'tva_comptabilisee_annulee', 'tva_comptabilisee', id_societe, nouveau,
                    "TVA comptabilisée n° %d annulée (période du %s au %s) : %s" % (
                        cible['id'], ib.date_fr(cible['periode_debut']), ib.date_fr(cible['periode_fin']), texte),
                    {'annule_id': cible['id'], 'motif': texte}, maintenant)
    return nouveau

def _inserer_prelevement(conn, id_societe, date_prelevement, montant, debut, fin, id_ligne, maintenant):
    with _atomique(conn):
        curseur = conn.execute(
            "INSERT INTO tva_prelevements (id_societe, date_prelevement, montant_centimes, periode_debut, periode_fin, "
            "id_ligne_releve, annule_id, saisi_le) VALUES (?, ?, ?, ?, ?, ?, NULL, ?)",
            (id_societe, date_prelevement, montant, debut, fin, id_ligne, _maintenant(maintenant)))
        identifiant = curseur.lastrowid
        journaliser(conn, 'prelevement_tva_rattache' if id_ligne else 'prelevement_tva_saisi', 'tva_prelevements',
                    id_societe, identifiant,
                    "Prélèvement de TVA de %s rattaché à la période du %s au %s" % (ib.euros(montant), ib.date_fr(debut),
                                                                                    ib.date_fr(fin)),
                    {'montant_centimes': montant, 'date_prelevement': date_prelevement, 'periode_debut': debut,
                     'periode_fin': fin, 'id_ligne_releve': id_ligne}, maintenant)
    return identifiant

_PRELEVEMENT_EN_VIGUEUR = ("p.annule_id IS NULL AND NOT EXISTS (SELECT 1 FROM tva_prelevements c WHERE c.annule_id = p.id)")

def _jumeau_en_vigueur(conn, id_societe, jour, montant, du_releve):
    """Documentation retirée de la version publique."""
    origine = "p.id_ligne_releve IS NOT NULL" if du_releve else "p.id_ligne_releve IS NULL"
    return ligne_sql(conn, "SELECT p.id FROM tva_prelevements p WHERE p.id_societe = ? AND p.date_prelevement = ? "
                           "AND p.montant_centimes = ? AND " + origine + " AND " + _PRELEVEMENT_EN_VIGUEUR +
                           " ORDER BY p.id LIMIT 1", (id_societe, jour, montant))

def rattacher_prelevement(conn, id_societe, id_ligne_releve, periode_debut, periode_fin, maintenant=None):
    """Documentation retirée de la version publique."""
    _societe_connue(conn, id_societe)
    debut, fin = lire_periode(periode_debut, periode_fin)
    ligne = ligne_sql(conn, "SELECT id_ligne, date_operation, montant, sens, id_societe FROM releve_bancaire "
                            "WHERE id_ligne = ?", ((id_ligne_releve or '').strip(),))
    if not ligne or ligne['id_societe'] != id_societe:
        raise TvaSaisieInvalide("Ligne du relevé introuvable pour cette société : rouvrez la liste des prélèvements.")
    signe = int(ligne['montant'] or 0)
    if signe > 0:
        raise TvaSaisieInvalide("Cette ligne du relevé n'est pas un débit : seul un prélèvement se rattache.")
    montant = abs(signe)
    if montant == 0:
        raise TvaSaisieInvalide("Cette ligne du relevé a un montant nul : il n'y a rien à rattacher.")
    date_prelevement = lire_date(ligne['date_operation'], "Date de l'opération")
    verifier_plancher(conn, id_societe, fin)
    deja = ligne_sql(conn, "SELECT p.id, p.periode_debut, p.periode_fin FROM tva_prelevements p WHERE p.id_ligne_releve = ? "
                           "AND " + _PRELEVEMENT_EN_VIGUEUR, (ligne['id_ligne'],))
    if deja:
        raise TvaSaisieInvalide(
            "Cette ligne du relevé est déjà rattachée à la période du %s au %s (prélèvement n° %d) : annulez ce rattachement "
            "avant d'en refaire un." % (ib.date_fr(deja['periode_debut']), ib.date_fr(deja['periode_fin']), deja['id']),
            {'type': 'annuler_prelevement', 'id': deja['id']})
    manuel = _jumeau_en_vigueur(conn, id_societe, date_prelevement, montant, du_releve=False)
    if manuel:
        raise TvaSaisieInvalide(
            "Un prélèvement saisi à la main, du même jour et du même montant, est déjà en vigueur (prélèvement n° %d) : "
            "annulez la saisie manuelle avant de rattacher cette ligne du relevé." % manuel['id'],
            {'type': 'annuler_prelevement', 'id': manuel['id']})
    return _inserer_prelevement(conn, id_societe, date_prelevement, montant, debut, fin, ligne['id_ligne'], maintenant)

def saisir_prelevement_manuel(conn, id_societe, champs, maintenant=None):
    """Documentation retirée de la version publique."""
    _societe_connue(conn, id_societe)
    debut, fin = lire_periode(champs.get('periode_debut'), champs.get('periode_fin'))
    jour = lire_date(champs.get('date_prelevement'), 'Date du prélèvement')
    montant = lire_centimes(champs.get('montant'), 'Montant du prélèvement')
    if montant == 0:
        raise TvaSaisieInvalide("Montant du prélèvement : un prélèvement a un montant supérieur à 0.")
    verifier_plancher(conn, id_societe, fin)
    rattache = _jumeau_en_vigueur(conn, id_societe, jour, montant, du_releve=True)
    if rattache:
        raise TvaSaisieInvalide(
            "Un prélèvement rattaché à une ligne du relevé, du même jour et du même montant, est déjà en vigueur "
            "(prélèvement n° %d) : annulez ce rattachement avant de saisir ce prélèvement à la main." % rattache['id'],
            {'type': 'annuler_prelevement', 'id': rattache['id']})
    return _inserer_prelevement(conn, id_societe, jour, montant, debut, fin, None, maintenant)

def annuler_prelevement(conn, id_societe, id_prelevement, maintenant=None):
    """Documentation retirée de la version publique."""
    _societe_connue(conn, id_societe)
    try:
        identifiant = _entier_id(id_prelevement)
    except TvaSaisieInvalide as refus:
        if refus.statut == 400:
            raise
        identifiant = None
    cible = ligne_sql(conn, "SELECT * FROM tva_prelevements WHERE id = ?", (identifiant,)) if identifiant else None
    if not cible or cible['id_societe'] != id_societe or cible['annule_id'] is not None:
        raise TvaSaisieInvalide("Prélèvement introuvable : rouvrez la liste des prélèvements.")
    if ligne_sql(conn, "SELECT 1 AS ok FROM tva_prelevements WHERE annule_id = ?", (identifiant,)):
        raise TvaSaisieInvalide("Ce rattachement est déjà annulé : rouvrez la liste des prélèvements.")
    verifier_annulation_permise(conn, id_societe, cible['periode_fin'])
    with _atomique(conn):
        curseur = conn.execute(
            "INSERT INTO tva_prelevements (id_societe, date_prelevement, montant_centimes, periode_debut, periode_fin, "
            "id_ligne_releve, annule_id, saisi_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (id_societe, cible['date_prelevement'], cible['montant_centimes'], cible['periode_debut'], cible['periode_fin'],
             cible['id_ligne_releve'], identifiant, _maintenant(maintenant)))
        nouveau = curseur.lastrowid
        journaliser(conn, 'prelevement_tva_annule', 'tva_prelevements', id_societe, nouveau,
                    "Rattachement du prélèvement n° %d annulé (%s, période du %s au %s)" % (
                        identifiant, ib.euros(cible['montant_centimes']), ib.date_fr(cible['periode_debut']),
                        ib.date_fr(cible['periode_fin'])), {'annule_id': identifiant}, maintenant)
    return nouveau

def enregistrer_motif(conn, id_societe, motif, maintenant=None):
    """Documentation retirée de la version publique."""
    _societe_connue(conn, id_societe)
    texte = lire_texte(motif, 'Motif')
    with _atomique(conn):
        conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)",
                     (CLE_MOTIF, texte, id_societe))
        journaliser(conn, 'tva_motif_prelevement', 'parametres', id_societe, CLE_MOTIF,
                    "Motif de recherche des prélèvements de TVA : « %s »" % texte, {'motif': texte}, maintenant)
    return texte
