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
from services.taxe_fonciere import TRAITEMENT_PROPOSE, TRAITEMENTS_IS

ID_MIGRATION = '20261109_cpt3_avis_taxe_fonciere'
LONGUEUR_MAX_TEXTE = 200
ANNEE_MIN, ANNEE_MAX = 1990, 2099
IDENTIFIANT_MAX = 2 ** 63 - 1

_CLE_TRAITEMENT_IS = 'traitement_is_taxe_fonciere'
_FORMAT_DATE = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]"
_SAVEPOINTS = itertools.count(1)

class AvisInvalide(RefusMetier):
    """Documentation retirée de la version publique."""

    def __init__(self, message, issue=None, statut=422):
        super().__init__(message)
        self.issue = issue
        self.statut = statut

def _controle_date(colonne, nullable=False):
    """Documentation retirée de la version publique."""
    strict = (f"typeof({colonne}) = 'text' AND length({colonne}) = 10 AND {colonne} GLOB '{_FORMAT_DATE}' "
              f"AND date({colonne}) IS {colonne}")
    return f"CHECK ({colonne} IS NULL OR ({strict}))" if nullable else f"CHECK ({strict})"

def _centimes_entier(colonne, minimum=1):
    """Documentation retirée de la version publique."""
    return f"CHECK (typeof({colonne}) = 'integer' AND {colonne} >= {minimum})"

CODES_BLANCS = (9, 10, 11, 12, 13, 28, 29, 30, 31, 32, 133, 160, 5760, 8192, 8193, 8194, 8195, 8196, 8197, 8198, 8199, 8200, 8201,
                8202, 8232, 8233, 8239, 8287, 12288)

CODES_INVISIBLES = (0x180E, 0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF)
_CARACTERES_SANS_VALEUR = frozenset(chr(code) for code in CODES_BLANCS + CODES_INVISIBLES)

_BLANCS_SQL = " || ".join("char(%d)" % code for code in sorted(CODES_BLANCS + CODES_INVISIBLES))

SQL_SOCIETE_ACTIVE = "COALESCE(archive, 0) = 0"

DDL_AVIS = f"""CREATE TABLE IF NOT EXISTS avis_taxe_fonciere (
    id                        INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe                TEXT NOT NULL REFERENCES societes(id_societe) ON DELETE RESTRICT,
    id_bien                   TEXT NOT NULL DEFAULT '' CHECK (typeof(id_bien) = 'text'),
    annee                     INTEGER NOT NULL CHECK (typeof(annee) = 'integer' AND annee BETWEEN {ANNEE_MIN} AND {ANNEE_MAX}),
    montant_total_centimes    INTEGER NOT NULL {_centimes_entier('montant_total_centimes')},
    date_avis                 TEXT NOT NULL {_controle_date('date_avis')},
    date_reception            TEXT {_controle_date('date_reception', nullable=True)},
    date_mise_en_recouvrement TEXT {_controle_date('date_mise_en_recouvrement', nullable=True)},
    source                    TEXT NOT NULL DEFAULT '' CHECK (typeof(source) = 'text'),
    remplace_id               INTEGER REFERENCES avis_taxe_fonciere(id) ON DELETE RESTRICT,
    annule_id                 INTEGER REFERENCES avis_taxe_fonciere(id) ON DELETE RESTRICT,
    motif_annulation          TEXT NOT NULL DEFAULT '' CHECK (typeof(motif_annulation) = 'text'),
    saisi_le                  TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (id > 0),
    CHECK (remplace_id IS NULL OR remplace_id <> id),
    CHECK (annule_id IS NULL OR annule_id <> id),
    CHECK (annule_id IS NULL OR annule_id IS remplace_id),
    CHECK (annule_id IS NULL OR length(trim(motif_annulation, {_BLANCS_SQL})) > 0),
    CHECK (CAST(substr(date_avis, 1, 4) AS INTEGER) = annee),
    CHECK (date_reception IS NULL OR date_reception >= date_avis),
    CHECK (date_mise_en_recouvrement IS NULL OR CAST(substr(date_mise_en_recouvrement, 1, 4) AS INTEGER) = annee)
)"""

_MEME_CLE = "id_societe = NEW.id_societe AND id_bien = NEW.id_bien AND annee = NEW.annee"

_VIVANTE = "{a}.annule_id IS NULL AND NOT EXISTS (SELECT 1 FROM avis_taxe_fonciere n WHERE n.remplace_id = {a}.id)"

DDL_INDEX = (
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_avis_taxe_fonciere_cle ON avis_taxe_fonciere "
    "(id_societe, id_bien, annee) WHERE remplace_id IS NULL",
    "CREATE INDEX IF NOT EXISTS idx_avis_taxe_fonciere_societe ON avis_taxe_fonciere (id_societe, annee)",
)

DECLENCHEURS = (
    ('trg_avis_taxe_fonciere_pas_de_modification', 'UPDATE', None,
     'Un avis saisi ne se modifie pas : corrigez-le, le dernier fait foi.'),
    ('trg_avis_taxe_fonciere_pas_de_suppression', 'DELETE', None,
     'Un avis saisi ne se supprime pas : corrigez-le, le dernier fait foi.'),
    ('trg_avis_taxe_fonciere_id_deja_pris', 'INSERT',
     'NEW.id IS NOT NULL AND NEW.id > 0 AND NEW.id <= (SELECT COALESCE(MAX(id), 0) FROM avis_taxe_fonciere)',
     'Un avis saisi ne se remplace pas par ecrasement : saisissez la correction.'),
    ('trg_avis_taxe_fonciere_doublon', 'INSERT',
     'NEW.remplace_id IS NULL AND EXISTS (SELECT 1 FROM avis_taxe_fonciere WHERE ' + _MEME_CLE + ' AND remplace_id IS NULL)',
     'Un avis est deja saisi pour cette annee : corrigez-le.'),
    ('trg_avis_taxe_fonciere_correction_valide', 'INSERT',
     'NEW.remplace_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM avis_taxe_fonciere WHERE id = NEW.remplace_id AND '
     + _MEME_CLE + ' AND id = (SELECT MAX(id) FROM avis_taxe_fonciere WHERE ' + _MEME_CLE + '))',
     'Une correction vise le dernier avis de la meme cle (societe, bien, annee).'),
    ('trg_avis_taxe_fonciere_annulation_valide', 'INSERT',
     'NEW.annule_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM avis_taxe_fonciere WHERE id = NEW.annule_id AND annule_id IS NULL '
     'AND ' + _MEME_CLE + ' AND id = (SELECT MAX(id) FROM avis_taxe_fonciere WHERE ' + _MEME_CLE + '))',
     'Une annulation vise le dernier avis de la meme cle, qui n est pas deja une annulation.'),
    ('trg_avis_taxe_fonciere_melange_entite_bien', 'INSERT',
     "NEW.annule_id IS NULL AND ((NEW.id_bien = '' AND EXISTS (SELECT 1 FROM avis_taxe_fonciere x WHERE x.id_societe = "
     "NEW.id_societe AND x.annee = NEW.annee AND x.id_bien <> '' AND " + _VIVANTE.format(a='x') + ")) OR (NEW.id_bien <> '' "
     "AND EXISTS (SELECT 1 FROM avis_taxe_fonciere x WHERE x.id_societe = NEW.id_societe AND x.annee = NEW.annee "
     "AND x.id_bien = '' AND " + _VIVANTE.format(a='x') + ")))",
     'Cette annee a deja des avis de l autre sorte : pas de melange entre un avis de toute l entite et des avis par bien.'),
)

MESSAGES_DECLENCHEURS = frozenset(d[3] for d in DECLENCHEURS)

def migrer_cpt3_avis_taxe_fonciere(conn):
    """Documentation retirée de la version publique."""
    conn.execute(DDL_AVIS)
    for ddl in DDL_INDEX:
        conn.execute(ddl)
    for nom, evenement, condition, message in DECLENCHEURS:
        quand = f" WHEN {condition}" if condition else ''
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS {nom} BEFORE {evenement} ON avis_taxe_fonciere{quand} "
                     f"BEGIN SELECT RAISE(ABORT, '{message.replace(chr(39), chr(39) * 2)}'); END")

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
    nom = f"cpt3_sp_{next(_SAVEPOINTS)}"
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

def journaliser(conn, type_action, id_societe, entite_id, description, apres=None, maintenant=None):
    """Documentation retirée de la version publique."""
    conn.execute(
        "INSERT INTO journal_audit (date_action, type_action, entite_type, entite_id, description, detail_avant, "
        "detail_apres, est_automatique, id_societe) VALUES (?, ?, 'avis_taxe_fonciere', ?, ?, '', ?, 0, ?)",
        (_maintenant(maintenant), type_action, str(entite_id), description,
         json.dumps(apres, ensure_ascii=False) if apres is not None else '', id_societe))

def lire_avis(conn, id_societe):
    """Documentation retirée de la version publique."""
    return lignes_sql(
        conn, "SELECT * FROM avis_taxe_fonciere a WHERE a.id_societe = ? AND " + _VIVANTE.format(a='a')
              + " ORDER BY a.annee, a.id_bien, a.id", (id_societe,))

def historique_avis(conn, id_societe):
    """Documentation retirée de la version publique."""
    return lignes_sql(conn, "SELECT * FROM avis_taxe_fonciere WHERE id_societe = ? ORDER BY annee, id_bien, id DESC",
                      (id_societe,))

_RE_DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
_RE_ANNEE = re.compile(r'[0-9]{4}')

def lire_date(texte, nom, facultative=False):
    """Documentation retirée de la version publique."""
    brut = (texte or '').strip()
    if not brut and facultative:
        return None
    if not _RE_DATE.fullmatch(brut):
        raise AvisInvalide("%s : date illisible, choisissez une date du calendrier." % nom)
    try:
        date.fromisoformat(brut)
    except ValueError:
        raise AvisInvalide("%s : cette date n'existe pas, choisissez une date du calendrier." % nom) from None
    return brut

def lire_montant(texte, nom):
    """Documentation retirée de la version publique."""
    from helpers import avec_raison, centimes_saisis_ou_none
    centimes = centimes_saisis_ou_none(texte)
    if centimes is None:
        raise AvisInvalide(avec_raison("%s : montant illisible, saisissez-le comme 1 234,56." % nom, texte))
    if centimes <= 0:
        raise AvisInvalide("%s : le montant de l'avis doit être supérieur à zéro." % nom)
    return centimes

def lire_annee(texte, nom='Année de l\'avis'):
    brut = (texte or '').strip()
    if not _RE_ANNEE.fullmatch(brut) or not ANNEE_MIN <= int(brut) <= ANNEE_MAX:
        raise AvisInvalide("%s : année illisible, saisissez-la sur quatre chiffres (entre %d et %d)." % (nom, ANNEE_MIN, ANNEE_MAX))
    return int(brut)

def lire_texte(texte, nom):
    brut = (texte or '').strip()
    if len(brut) > LONGUEUR_MAX_TEXTE:
        raise AvisInvalide("%s : %d caractères au plus (il en compte %d)." % (nom, LONGUEUR_MAX_TEXTE, len(brut)))

    if '\x00' in brut:
        raise AvisInvalide("%s : le texte contient un caractère de code zéro (invisible), retirez-le et recommencez." % nom)
    return brut

def _entier_id(valeur, geste='corriger'):
    if valeur in (None, ''):
        return None
    try:
        entier = int(str(valeur).strip())
    except (TypeError, ValueError):
        raise AvisInvalide("L'avis à %s est illisible : rouvrez la liste et choisissez-le de nouveau." % geste) from None
    if abs(entier) > IDENTIFIANT_MAX:
        raise AvisInvalide("Cet identifiant n'existe pas (nombre démesuré) : rouvrez la liste et choisissez l'avis de "
                           "nouveau.", statut=400)
    return entier

def societe_connue(conn, id_societe):
    """Documentation retirée de la version publique."""
    societe = ligne_sql(conn, "SELECT %s AS active FROM societes WHERE id_societe = ?" % SQL_SOCIETE_ACTIVE, (id_societe,))
    if not societe:
        raise AvisInvalide("Société introuvable : choisissez une société de la liste.")
    if not societe['active']:
        raise AvisInvalide("Cette société est archivée : choisissez une société de la liste, ou désarchivez-la d'abord.",
                           {'type': 'societe_archivee', 'id': id_societe})

def _verifier_bien(conn, id_societe, id_bien, vise_id=None, annee=None):
    """Documentation retirée de la version publique."""
    if id_bien and not ligne_sql(conn, "SELECT 1 AS ok FROM biens WHERE id_bien = ? AND id_societe = ?", (id_bien, id_societe)):
        if vise_id is not None:
            cible = ligne_sql(conn, "SELECT * FROM avis_taxe_fonciere WHERE id = ? AND id_societe = ?", (vise_id, id_societe))
            if not cible:
                raise AvisInvalide("L'avis à corriger est introuvable : rouvrez la liste et choisissez-le de nouveau.")
            if (cible['id_bien'], cible['annee']) != (id_bien, annee):
                return
            derniere = _derniere(conn, id_societe, cible['id_bien'], cible['annee'])
            if derniere['annule_id'] is not None:
                raise AvisInvalide("Cet avis a déjà été annulé (motif : %s) et ce bien n'appartient plus à cette société : rien à "
                                   "corriger, rouvrez la liste." % derniere['motif_annulation'])
            raise AvisInvalide("Ce bien n'appartient plus à cette société : l'avis ne peut plus être corrigé, annulez-le (avec "
                               "un motif) puis saisissez-le au bon endroit.", {'type': 'annuler', 'id': derniere['id']})
        raise AvisInvalide("Ce bien n'appartient pas à cette société : choisissez un bien de la liste, ou laissez « toute "
                           "l'entité ».")

def _derniere(conn, id_societe, id_bien, annee):
    """Documentation retirée de la version publique."""
    return ligne_sql(conn, "SELECT * FROM avis_taxe_fonciere WHERE id_societe = ? AND id_bien = ? AND annee = ? "
                           "ORDER BY id DESC LIMIT 1", (id_societe, id_bien, annee))

def _verifier_chaine(conn, id_societe, id_bien, annee, vise_id):
    """Documentation retirée de la version publique."""
    derniere = _derniere(conn, id_societe, id_bien, annee)
    if vise_id is None:
        if derniere and derniere['annule_id'] is None:
            raise AvisInvalide("Un avis existe déjà pour cette année (saisie n° %d) : corrigez-le au lieu d'en saisir un second."
                               % derniere['id'], {'type': 'corriger', 'id': derniere['id']})
        return derniere['id'] if derniere else None
    cible = ligne_sql(conn, "SELECT * FROM avis_taxe_fonciere WHERE id = ?", (vise_id,))
    if not cible or cible['id_societe'] != id_societe:
        raise AvisInvalide("L'avis à corriger est introuvable : rouvrez la liste et choisissez-le de nouveau.")
    derniere_cible = _derniere(conn, id_societe, cible['id_bien'], cible['annee'])
    if (cible['id_bien'], cible['annee']) != (id_bien, annee):
        raise AvisInvalide("Une correction garde la même année et le même bien que l'avis corrigé (année %d). Pour une autre "
                           "année, saisissez un nouvel avis." % cible['annee'], {'type': 'corriger', 'id': derniere_cible['id']})
    if derniere['annule_id'] is not None:

        raise AvisInvalide("Cet avis a été annulé (motif : %s) : saisissez-le de nouveau au lieu de le corriger."
                           % derniere['motif_annulation'], {'type': 'ressaisir', 'annee': annee, 'id_bien': id_bien})
    if derniere['id'] != vise_id:
        raise AvisInvalide("Cet avis a déjà été corrigé depuis (le dernier est la saisie n° %s) : corrigez le dernier." % derniere['id'],
                           {'type': 'corriger', 'id': derniere['id']})
    return vise_id

def _vivants_de_l_annee(conn, id_societe, annee, par_bien):
    """Documentation retirée de la version publique."""
    return [a for a in lire_avis(conn, id_societe) if a['annee'] == annee and bool(a['id_bien']) == par_bien]

def _verifier_melange(conn, id_societe, id_bien, annee):
    """Documentation retirée de la version publique."""
    if id_bien == '':
        gene = _vivants_de_l_annee(conn, id_societe, annee, True)
        if gene:
            raise AvisInvalide("L'année %d a déjà des avis par bien : saisissez celui-ci pour un bien, ou annulez les avis par bien "
                               "(avec un motif) avant de saisir un avis pour toute l'entité." % annee,
                               {'type': 'annuler', 'id': gene[0]['id']})
    else:
        gene = _vivants_de_l_annee(conn, id_societe, annee, False)
        if gene:
            raise AvisInvalide("L'année %d a déjà un avis pour toute l'entité : annulez-le (avec un motif), puis saisissez les "
                               "avis par bien." % annee, {'type': 'annuler', 'id': gene[0]['id']})

def saisir_avis(conn, id_societe, champs, remplace_id=None, maintenant=None):
    """Documentation retirée de la version publique."""
    societe_connue(conn, id_societe)
    annee = lire_annee(champs.get('annee'))
    id_bien = (champs.get('id_bien') or '').strip()
    montant = lire_montant(champs.get('montant'), "Montant de l'avis")
    date_avis = lire_date(champs.get('date_avis'), "Date d'établissement de l'avis")
    reception = lire_date(champs.get('date_reception'), 'Date de réception', facultative=True)
    recouvrement = lire_date(champs.get('date_mise_en_recouvrement'), 'Date de mise en recouvrement', facultative=True)
    source = lire_texte(champs.get('source'), 'Pièce (source)')
    if int(date_avis[:4]) != annee:
        raise AvisInvalide("Date d'établissement de l'avis : l'avis %d est établi en %d (taxe due au 1er janvier), pas le %s. "
                           "Vérifiez l'année de l'avis ou la date." % (annee, annee, ib.date_fr(date_avis)))
    if recouvrement and int(recouvrement[:4]) != annee:
        raise AvisInvalide("Date de mise en recouvrement : la taxe %d est mise en recouvrement en %d (rôle de l'année), pas le %s. "
                           "Vérifiez l'année de l'avis ou la date." % (annee, annee, ib.date_fr(recouvrement)))
    if reception and reception < date_avis:
        raise AvisInvalide("La date de réception (%s) ne peut pas précéder la date d'établissement (%s)."
                           % (ib.date_fr(reception), ib.date_fr(date_avis)))
    vise = _entier_id(remplace_id)
    _verifier_bien(conn, id_societe, id_bien, vise, annee)
    lien = _verifier_chaine(conn, id_societe, id_bien, annee, vise)
    _verifier_melange(conn, id_societe, id_bien, annee)
    with _atomique(conn):
        curseur = conn.execute(
            "INSERT INTO avis_taxe_fonciere (id_societe, id_bien, annee, montant_total_centimes, date_avis, date_reception, "
            "date_mise_en_recouvrement, source, remplace_id, saisi_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (id_societe, id_bien, annee, montant, date_avis, reception, recouvrement, source, lien, _maintenant(maintenant)))
        identifiant = curseur.lastrowid
        corrige = bool(vise)
        journaliser(conn, 'avis_taxe_fonciere_corrige' if corrige else 'avis_taxe_fonciere_saisi', id_societe, identifiant,
                    ("Avis de taxe foncière %d corrigé" if corrige else "Avis de taxe foncière %d saisi") % annee,
                    {'annee': annee, 'id_bien': id_bien, 'montant_total_centimes': montant, 'date_avis': date_avis,
                     'date_reception': reception, 'date_mise_en_recouvrement': recouvrement, 'source': source,
                     'remplace_id': lien}, maintenant)
    return identifiant

def _cible_a_annuler(conn, id_societe, id_ligne, motif):
    """Documentation retirée de la version publique."""
    texte = lire_texte(motif, "Motif de l'annulation")
    if not any(c not in _CARACTERES_SANS_VALEUR for c in texte):
        raise AvisInvalide("Motif de l'annulation : indiquez pourquoi cet avis est annulé (par exemple : saisi sous la mauvaise "
                           "année).")
    identifiant = _entier_id(id_ligne, 'annuler')
    cible = ligne_sql(conn, "SELECT * FROM avis_taxe_fonciere WHERE id = ?", (identifiant,)) if identifiant else None
    if not cible or cible['id_societe'] != id_societe:
        raise AvisInvalide("L'avis à annuler est introuvable : rouvrez la liste et choisissez-le de nouveau.")
    if cible['annule_id'] is not None:
        raise AvisInvalide("Une annulation ne s'annule pas : si l'avis doit revenir, saisissez-le de nouveau.",
                           {'type': 'ressaisir', 'annee': cible['annee'], 'id_bien': cible['id_bien']})
    derniere = _derniere(conn, id_societe, cible['id_bien'], cible['annee'])
    if derniere['annule_id'] is not None:
        raise AvisInvalide("Cet avis est déjà annulé (motif : %s) : rouvrez la liste." % derniere['motif_annulation'],
                           {'type': 'ressaisir', 'annee': cible['annee'], 'id_bien': cible['id_bien']})
    if derniere['id'] != identifiant:
        raise AvisInvalide("Cet avis a déjà été corrigé depuis (le dernier est la saisie n° %d) : annulez le dernier." % derniere['id'],
                           {'type': 'annuler', 'id': derniere['id']})
    return cible, texte

def annuler_avis(conn, id_societe, id_ligne, motif, maintenant=None):
    """Documentation retirée de la version publique."""
    societe_connue(conn, id_societe)
    cible, texte = _cible_a_annuler(conn, id_societe, id_ligne, motif)
    with _atomique(conn):
        curseur = conn.execute(
            "INSERT INTO avis_taxe_fonciere (id_societe, id_bien, annee, montant_total_centimes, date_avis, date_reception, "
            "date_mise_en_recouvrement, source, remplace_id, annule_id, motif_annulation, saisi_le) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (id_societe, cible['id_bien'], cible['annee'], cible['montant_total_centimes'], cible['date_avis'],
             cible['date_reception'], cible['date_mise_en_recouvrement'], cible['source'], cible['id'], cible['id'], texte,
             _maintenant(maintenant)))
        nouveau = curseur.lastrowid
        journaliser(conn, 'avis_taxe_fonciere_annule', id_societe, nouveau,
                    "Avis de taxe foncière %d n° %d annulé : %s" % (cible['annee'], cible['id'], texte),
                    {'annule_id': cible['id'], 'annee': cible['annee'], 'id_bien': cible['id_bien'], 'motif': texte}, maintenant)
    return nouveau

TRAITEMENT_A_RENSEIGNER = ''

def traitement_is_choisi(id_societe, conn):
    """Documentation retirée de la version publique."""
    if not id_societe:
        return None
    ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?",
                         (_CLE_TRAITEMENT_IS, str(id_societe))).fetchone()
    if not ligne:
        return None
    valeur = str(ligne[0] or '').strip().lower()
    return valeur if valeur in TRAITEMENTS_IS else None

def traitement_is_affiche(id_societe, conn):
    """Documentation retirée de la version publique."""
    choisi = traitement_is_choisi(id_societe, conn)
    return (choisi, False) if choisi else (TRAITEMENT_PROPOSE, True)

def valider_traitement_is(valeur):
    normalisee = str(valeur if valeur is not None else '').strip().lower()
    if normalisee != TRAITEMENT_A_RENSEIGNER and normalisee not in TRAITEMENTS_IS:
        raise AvisInvalide("Traitement de l'IS inconnu : choisissez la mise en recouvrement ou le suivi de la comptabilité.")
    return normalisee

def ecrire_traitement_is(conn, id_societe, valeur):
    """Documentation retirée de la version publique."""
    if not id_societe or not str(id_societe).strip():
        raise AvisInvalide("Société à indiquer pour enregistrer le traitement de l'IS.")
    societe_connue(conn, str(id_societe))
    normalisee = valider_traitement_is(valeur)
    conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)",
                 (_CLE_TRAITEMENT_IS, normalisee, str(id_societe)))
    return normalisee

PCG_CHARGES_A_PAYER = '4486'

def compte_charge_a_payer(id_societe, forme_juridique=''):
    """Documentation retirée de la version publique."""
    from db.registre_cpt import plan_pour_entite
    plan = plan_pour_entite(id_societe, 'IS', forme_juridique)
    if not plan:
        return None
    return next((compte.numero for compte in plan if compte.pcg == PCG_CHARGES_A_PAYER), None)
