"""Documentation retirée de la version publique."""
import itertools
import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime

from db.avis_taxe_fonciere import AvisInvalide, ligne_sql, lignes_sql, societe_connue
from services.taxe_fonciere import (IMPUTATION_PROPOSEE, IMPUTATION_REPORT_A_NOUVEAU, IMPUTATION_RESULTAT, IMPUTATIONS,
                                    METHODE_A_INDIQUER, METHODE_ANNEE_ENTIERE, METHODE_PROPOSEE, METHODE_SIX_SIX, METHODES,
                                    chaine_des_exercices)

ID_MIGRATION = '20261208_tfmethode_methode_exercice'
TYPE_ACTION = 'methode_taxe_fonciere'

_SAVEPOINTS = itertools.count(1)
_MEME_CLE = "id_societe = NEW.id_societe AND id_exercice = NEW.id_exercice"

def _liste_sql(valeurs):
    return ", ".join("'%s'" % v for v in valeurs)

DDL_METHODE = f"""
CREATE TABLE IF NOT EXISTS methode_taxe_fonciere (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe            TEXT NOT NULL REFERENCES societes(id_societe) ON DELETE RESTRICT,
    id_exercice           TEXT NOT NULL CHECK (typeof(id_exercice) = 'text' AND length(id_exercice) > 0),
    methode               TEXT NOT NULL CHECK (methode IN ({_liste_sql(METHODES)})),
    imputation_rattrapage TEXT CHECK (imputation_rattrapage IS NULL OR imputation_rattrapage IN ({_liste_sql(IMPUTATIONS)})),
    remplace_id           INTEGER REFERENCES methode_taxe_fonciere(id) ON DELETE RESTRICT,
    saisi_le              TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (imputation_rattrapage IS NULL OR imputation_rattrapage = '{IMPUTATION_RESULTAT}' OR methode = '{METHODE_ANNEE_ENTIERE}'),
    CHECK (id > 0),
    CHECK (remplace_id IS NULL OR remplace_id <> id)
)"""

DDL_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_methode_taxe_fonciere_exercice ON methode_taxe_fonciere (id_societe, id_exercice)",
)

DECLENCHEURS = (
    ('trg_methode_taxe_fonciere_pas_de_modification', 'UPDATE', None,
     'Une methode enregistree ne se modifie pas : enregistrez-en une nouvelle, la derniere fait foi.'),
    ('trg_methode_taxe_fonciere_pas_de_suppression', 'DELETE', None,
     'Une methode enregistree ne se supprime pas : enregistrez-en une nouvelle, la derniere fait foi.'),
    ('trg_methode_taxe_fonciere_id_deja_pris', 'INSERT',
     'NEW.id IS NOT NULL AND NEW.id > 0 AND NEW.id <= (SELECT COALESCE(MAX(id), 0) FROM methode_taxe_fonciere)',
     'Une methode enregistree ne se remplace pas par ecrasement : enregistrez la nouvelle.'),
    ('trg_methode_taxe_fonciere_doublon', 'INSERT',
     'NEW.remplace_id IS NULL AND EXISTS (SELECT 1 FROM methode_taxe_fonciere WHERE ' + _MEME_CLE + ')',
     'Une methode est deja enregistree pour cet exercice : enregistrez la nouvelle par-dessus.'),
    ('trg_methode_taxe_fonciere_remplacement_valide', 'INSERT',
     'NEW.remplace_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM methode_taxe_fonciere WHERE id = NEW.remplace_id AND '
     + _MEME_CLE + ' AND id = (SELECT MAX(id) FROM methode_taxe_fonciere WHERE ' + _MEME_CLE + '))',
     'Une nouvelle methode vise la derniere de cet exercice.'),
)
MESSAGES_DECLENCHEURS = frozenset(d[3] for d in DECLENCHEURS)

def migrer_tfmethode_methode_exercice(conn):
    """Documentation retirée de la version publique."""
    conn.execute(DDL_METHODE)
    for ddl in DDL_INDEX:
        conn.execute(ddl)
    for nom, evenement, condition, message in DECLENCHEURS:
        quand = f" WHEN {condition}" if condition else ''
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS {nom} BEFORE {evenement} ON methode_taxe_fonciere{quand} "
                     f"BEGIN SELECT RAISE(ABORT, '{message.replace(chr(39), chr(39) * 2)}'); END")

def _maintenant(maintenant):
    if maintenant is None:
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(maintenant, datetime):
        return maintenant.strftime('%Y-%m-%d %H:%M:%S')
    return str(maintenant)

@contextmanager
def _atomique(conn):
    """Documentation retirée de la version publique."""
    nom = f"tfm_sp_{next(_SAVEPOINTS)}"
    conn.execute(f"SAVEPOINT {nom}")
    try:
        yield
    except sqlite3.IntegrityError as exc:
        conn.execute(f"ROLLBACK TO {nom}")
        conn.execute(f"RELEASE {nom}")
        if str(exc) in MESSAGES_DECLENCHEURS:
            logging.info("Page périmée (déclencheur de la base) : %s", exc)
            declencheur = next(m for m in MESSAGES_DECLENCHEURS if m == str(exc))
            raise AvisInvalide("La page était périmée (%s) : rechargez-la puis recommencez." % declencheur,
                               {'type': 'recharger'}) from exc
        raise
    except BaseException:
        conn.execute(f"ROLLBACK TO {nom}")
        conn.execute(f"RELEASE {nom}")
        raise
    conn.execute(f"RELEASE {nom}")

def _journaliser(conn, id_societe, entite_id, description, apres=None, maintenant=None):
    """Documentation retirée de la version publique."""
    conn.execute(
        "INSERT INTO journal_audit (date_action, type_action, entite_type, entite_id, description, detail_avant, "
        "detail_apres, est_automatique, id_societe) VALUES (?, ?, 'methode_taxe_fonciere', ?, ?, '', ?, 0, ?)",
        (_maintenant(maintenant), TYPE_ACTION, str(entite_id), description,
         json.dumps(apres, ensure_ascii=False) if apres is not None else '', id_societe))

_VIVANTE = "NOT EXISTS (SELECT 1 FROM methode_taxe_fonciere n WHERE n.remplace_id = m.id)"
_COLONNES = "m.id, m.id_societe, m.id_exercice, m.methode, m.imputation_rattrapage, m.remplace_id, m.saisi_le"

def lire_methodes(conn, id_societe):
    """Documentation retirée de la version publique."""
    lignes = lignes_sql(conn, f"SELECT {_COLONNES} FROM methode_taxe_fonciere m WHERE m.id_societe = ? AND {_VIVANTE} "
                              "ORDER BY m.id", (id_societe,))
    return {l['id_exercice']: {'id': l['id'], 'methode': l['methode'], 'imputation_rattrapage': l['imputation_rattrapage'],
                               'saisi_le': l['saisi_le']} for l in lignes}

def historique_methodes(conn, id_societe):
    """Documentation retirée de la version publique."""
    return lignes_sql(conn, f"SELECT {_COLONNES} FROM methode_taxe_fonciere m WHERE m.id_societe = ? ORDER BY m.id DESC",
                      (id_societe,))

def _exercices(conn, id_societe):
    return lignes_sql(conn, "SELECT id_exercice, date_debut, date_fin, statut FROM exercices_comptables WHERE id_societe = ? "
                            "AND COALESCE(archive, 0) = 0 ORDER BY date_debut", (id_societe,))

def _report_a_confirmer(vivantes, id_exercice, exercices):
    """Documentation retirée de la version publique."""
    vivante = vivantes.get(id_exercice)
    exercice = next((e for e in exercices if e['id_exercice'] == id_exercice), None)
    if not vivante or not exercice or vivante['imputation_rattrapage'] != IMPUTATION_REPORT_A_NOUVEAU:
        return False
    precedent = chaine_des_exercices(exercices, exercice).precedent
    avant = vivantes.get(precedent['id_exercice']) if precedent else None
    return bool(avant and avant['id'] > vivante['id'])

def ecrire_methode(conn, id_societe, id_exercice, methode, imputation_rattrapage=None, maintenant=None):
    """Documentation retirée de la version publique."""
    with _atomique(conn):
        societe_connue(conn, id_societe)
        exercice = ligne_sql(conn, "SELECT id_exercice FROM exercices_comptables WHERE id_exercice = ? AND id_societe = ? "
                                   "AND COALESCE(archive, 0) = 0", (id_exercice, id_societe))
        if not exercice:
            raise AvisInvalide("Exercice introuvable : choisissez un exercice de la liste.")
        if methode not in METHODES:
            raise AvisInvalide("Méthode inconnue : choisissez l'année entière ou 6 mois + 6 mois.")
        imputation = imputation_rattrapage or None
        if imputation is not None and imputation not in IMPUTATIONS:
            raise AvisInvalide("Choix du rattrapage inconnu : choisissez le résultat de l'exercice ou le report à nouveau.")
        if imputation == IMPUTATION_REPORT_A_NOUVEAU and methode == METHODE_SIX_SIX:
            raise AvisInvalide("Le report à nouveau ne vaut que pour un passage à l'année entière : rien n'a été enregistré.")
        vivantes = lire_methodes(conn, id_societe)
        vivante = vivantes.get(id_exercice)

        if vivante and vivante['methode'] == methode and vivante['imputation_rattrapage'] == imputation \
                and not _report_a_confirmer(vivantes, id_exercice, _exercices(conn, id_societe)):
            return ligne_sql(conn, f"SELECT {_COLONNES} FROM methode_taxe_fonciere m WHERE m.id = ?", (vivante['id'],))
        curseur = conn.execute(
            "INSERT INTO methode_taxe_fonciere (id_societe, id_exercice, methode, imputation_rattrapage, remplace_id) "
            "VALUES (?, ?, ?, ?, ?)", (id_societe, id_exercice, methode, imputation, vivante['id'] if vivante else None))
        ligne = ligne_sql(conn, f"SELECT {_COLONNES} FROM methode_taxe_fonciere m WHERE m.id = ?", (curseur.lastrowid,))
        _journaliser(conn, id_societe, ligne['id'],
                     f"Méthode de taxe foncière de l'exercice {id_exercice} : {methode}", apres=ligne, maintenant=maintenant)
    return ligne

def _jour(valeur):
    if isinstance(valeur, datetime):
        return valeur.date()
    if isinstance(valeur, date):
        return valeur
    if isinstance(valeur, str):
        try:
            return date.fromisoformat(valeur.strip()[:10])
        except ValueError:
            pass
    raise ValueError("Date illisible ou absente : %r" % (valeur,))

def methode_de_l_exercice(exercice, vivante, aujourdhui):
    """Documentation retirée de la version publique."""
    jour = _jour(aujourdhui)
    if vivante:
        return vivante['methode'], False
    if exercice.get('statut') == 'clos' or _jour(exercice['date_fin']) < jour:
        return METHODE_A_INDIQUER, False
    return METHODE_PROPOSEE, True

def imputation_de_l_exercice(vivante):
    """Documentation retirée de la version publique."""
    if vivante and vivante.get('imputation_rattrapage'):
        return vivante['imputation_rattrapage'], False
    return IMPUTATION_PROPOSEE, True

def methodes_des_exercices(conn, id_societe, exercices, aujourdhui):
    """Documentation retirée de la version publique."""
    vivantes = lire_methodes(conn, id_societe)
    sortie = {}
    for e in exercices:
        vivante = vivantes.get(e['id_exercice'])
        methode, methode_proposee = methode_de_l_exercice(e, vivante, aujourdhui)
        a_confirmer = _report_a_confirmer(vivantes, e['id_exercice'], exercices)
        imputation, imputation_proposee = imputation_de_l_exercice(None if a_confirmer else vivante)
        sortie[e['id_exercice']] = {'methode': methode, 'methode_proposee': methode_proposee, 'imputation': imputation,
                                    'imputation_proposee': imputation_proposee, 'report_a_confirmer': a_confirmer}
    return sortie

def arguments_du_moteur(methodes, exercice, precedent):
    """Documentation retirée de la version publique."""
    ligne = methodes[exercice['id_exercice']]
    return {'methode': ligne['methode'],
            'methode_precedente': methodes[precedent['id_exercice']]['methode'] if precedent else None,
            'imputation_rattrapage': None if ligne['imputation_proposee'] else ligne['imputation']}
