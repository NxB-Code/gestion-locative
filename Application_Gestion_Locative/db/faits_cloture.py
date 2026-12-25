"""Documentation retirée de la version publique."""
import itertools
import json
import logging
import sqlite3
from contextlib import contextmanager

from db import avis_taxe_fonciere as atf

ID_MIGRATION = '20261110_cpt4a_faits_cloture'
NATURES = ('avis_cfe', 'ouverture_litige', 'jugement', 'avis_avocat', 'fin_litige')
NATURES_AVEC_MONTANT = ('avis_cfe', 'jugement', 'avis_avocat')
LIBELLES_NATURE = {'avis_cfe': 'Avis de CFE', 'ouverture_litige': 'Ouverture d\'un litige', 'jugement': 'Jugement',
                   'avis_avocat': 'Avis écrit de l\'avocat', 'fin_litige': 'Fin du litige'}
LONGUEUR_MAX_DOSSIER = 20
CHAMPS_FAIT = ('nature', 'dossier', 'date_fait', 'annee', 'montant', 'date_mise_en_recouvrement', 'source')

FaitInvalide = atf.AvisInvalide
_SAVEPOINTS = itertools.count(1)

_NATURES_SQL = ', '.join("'%s'" % n for n in NATURES)
_AVEC_MONTANT_SQL = ', '.join("'%s'" % n for n in NATURES_AVEC_MONTANT)

DDL_FAITS = f"""CREATE TABLE IF NOT EXISTS faits_cloture (
    id                        INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe                TEXT NOT NULL REFERENCES societes(id_societe) ON DELETE RESTRICT,
    nature                    TEXT NOT NULL CHECK (typeof(nature) = 'text' AND nature IN ({_NATURES_SQL})),
    dossier                   TEXT NOT NULL DEFAULT '' CHECK (typeof(dossier) = 'text'),
    date_fait                 TEXT NOT NULL {atf._controle_date('date_fait')},
    annee                     INTEGER CHECK (annee IS NULL OR (typeof(annee) = 'integer' AND annee BETWEEN {atf.ANNEE_MIN} AND {atf.ANNEE_MAX})),
    montant_centimes          INTEGER CHECK (montant_centimes IS NULL OR (typeof(montant_centimes) = 'integer' AND montant_centimes >= 1)),
    date_mise_en_recouvrement TEXT {atf._controle_date('date_mise_en_recouvrement', nullable=True)},
    source                    TEXT NOT NULL DEFAULT '' CHECK (typeof(source) = 'text'),
    remplace_id               INTEGER REFERENCES faits_cloture(id) ON DELETE RESTRICT,
    annule_id                 INTEGER REFERENCES faits_cloture(id) ON DELETE RESTRICT,
    motif_annulation          TEXT NOT NULL DEFAULT '' CHECK (typeof(motif_annulation) = 'text'),
    saisi_le                  TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (id > 0),
    CHECK (remplace_id IS NULL OR remplace_id <> id),
    CHECK (annule_id IS NULL OR annule_id <> id),
    CHECK (annule_id IS NULL OR annule_id IS remplace_id),
    CHECK (annule_id IS NULL OR length(trim(motif_annulation, {atf._BLANCS_SQL})) > 0),
    CHECK (nature = 'avis_cfe' OR length(trim(dossier, {atf._BLANCS_SQL})) > 0),
    CHECK ((nature = 'avis_cfe') = (annee IS NOT NULL)),
    CHECK (nature = 'avis_cfe' OR date_mise_en_recouvrement IS NULL),
    CHECK (nature IN ({_AVEC_MONTANT_SQL}) OR montant_centimes IS NULL)
)"""

_VIVANTE = "{a}.annule_id IS NULL AND NOT EXISTS (SELECT 1 FROM faits_cloture n WHERE n.remplace_id = {a}.id)"

DDL_INDEX = (
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_faits_cloture_remplace ON faits_cloture (remplace_id) WHERE remplace_id IS NOT NULL",
    "CREATE INDEX IF NOT EXISTS idx_faits_cloture_societe ON faits_cloture (id_societe, nature, date_fait)",
)

DECLENCHEURS = (
    ('trg_faits_cloture_pas_de_modification', 'UPDATE', None,
     'Un fait de cloture saisi ne se modifie pas : corrigez-le, le dernier fait foi.'),
    ('trg_faits_cloture_pas_de_suppression', 'DELETE', None,
     'Un fait de cloture saisi ne se supprime pas : corrigez-le ou annulez-le.'),
    ('trg_faits_cloture_id_deja_pris', 'INSERT',
     'NEW.id IS NOT NULL AND NEW.id > 0 AND NEW.id <= (SELECT COALESCE(MAX(id), 0) FROM faits_cloture)',
     'Un fait de cloture saisi ne se remplace pas par ecrasement : saisissez la correction.'),
    ('trg_faits_cloture_correction_valide', 'INSERT',
     'NEW.remplace_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM faits_cloture t WHERE t.id = NEW.remplace_id AND '
     't.id_societe = NEW.id_societe AND t.nature = NEW.nature AND ' + _VIVANTE.format(a='t') + ')',
     'Une correction ou une annulation vise le dernier fait vivant de la meme societe et de la meme nature.'),
)

MESSAGES_DECLENCHEURS = frozenset(d[3] for d in DECLENCHEURS)

def migrer_cpt4a_faits_cloture(conn):
    """Documentation retirée de la version publique."""
    conn.execute(DDL_FAITS)
    for ddl in DDL_INDEX:
        conn.execute(ddl)
    for nom, evenement, condition, message in DECLENCHEURS:
        quand = f" WHEN {condition}" if condition else ''
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS {nom} BEFORE {evenement} ON faits_cloture{quand} "
                     f"BEGIN SELECT RAISE(ABORT, '{message.replace(chr(39), chr(39) * 2)}'); END")

@contextmanager
def _atomique(conn):
    """Documentation retirée de la version publique."""
    nom = f"cpt4a_sp_{next(_SAVEPOINTS)}"
    conn.execute(f"SAVEPOINT {nom}")
    try:
        yield
    except sqlite3.IntegrityError as exc:
        conn.execute(f"ROLLBACK TO {nom}")
        conn.execute(f"RELEASE {nom}")
        if str(exc) in MESSAGES_DECLENCHEURS:

            logging.info("Page périmée (déclencheur de la base) : %s", exc)
            declencheur = next(m for m in MESSAGES_DECLENCHEURS if m == str(exc))
            raise FaitInvalide("La page était périmée (%s) : rechargez-la puis recommencez." % declencheur, {'type': 'recharger'}) from exc
        raise
    except BaseException:
        conn.execute(f"ROLLBACK TO {nom}")
        conn.execute(f"RELEASE {nom}")
        raise
    conn.execute(f"RELEASE {nom}")

def _journaliser(conn, type_action, id_societe, entite_id, description, apres, maintenant):
    """Documentation retirée de la version publique."""
    conn.execute(
        "INSERT INTO journal_audit (date_action, type_action, entite_type, entite_id, description, detail_avant, "
        "detail_apres, est_automatique, id_societe) VALUES (?, ?, 'faits_cloture', ?, ?, '', ?, 0, ?)",
        (atf._maintenant(maintenant), type_action, str(entite_id), description,
         json.dumps(apres, ensure_ascii=False) if apres is not None else '', id_societe))

def lire_faits(conn, id_societe):
    """Documentation retirée de la version publique."""
    return atf.lignes_sql(conn, "SELECT * FROM faits_cloture f WHERE f.id_societe = ? AND " + _VIVANTE.format(a='f')
                                + " ORDER BY f.date_fait, f.id", (id_societe,))

def historique_faits(conn, id_societe):
    """Documentation retirée de la version publique."""
    return atf.lignes_sql(conn, "SELECT * FROM faits_cloture WHERE id_societe = ? ORDER BY id DESC", (id_societe,))

def _dernier_de_la_chaine(conn, identifiant):
    """Documentation retirée de la version publique."""
    courant = atf.ligne_sql(conn, "SELECT * FROM faits_cloture WHERE id = ?", (identifiant,))
    while courant:
        suivant = atf.ligne_sql(conn, "SELECT * FROM faits_cloture WHERE remplace_id = ?", (courant['id'],))
        if not suivant:
            return courant
        courant = suivant
    return None

def _lire_nature(texte):
    nature = (texte or '').strip()
    if nature not in NATURES:
        raise FaitInvalide("Nature du fait : choisissez dans la liste (avis de CFE, ouverture d'un litige, jugement, avis de "
                           "l'avocat, fin du litige).")
    return nature

def _lire_dossier(texte, nature):
    """Documentation retirée de la version publique."""
    if nature == 'avis_cfe':
        return ''
    brut = atf.lire_texte(texte, 'Dossier')
    if not any(c not in atf._CARACTERES_SANS_VALEUR for c in brut):
        raise FaitInvalide("Dossier : indiquez les initiales du dossier (par exemple P.F.) ; le dossier est obligatoire pour un "
                           "litige.")
    if len(brut) > LONGUEUR_MAX_DOSSIER:
        raise FaitInvalide("Dossier : %d caractères au plus, des initiales suffisent (il en compte %d)." % (LONGUEUR_MAX_DOSSIER, len(brut)))
    return brut

def _lire_montant_facultatif(texte, nature):
    brut = (texte or '').strip()
    if not brut:
        return None
    if nature not in NATURES_AVEC_MONTANT:
        raise FaitInvalide("Montant : ce fait n'a pas de montant, laissez la case vide.")
    return atf.lire_montant(brut, 'Montant')

def _verifier_chaine(conn, id_societe, nature, vise_id):
    """Documentation retirée de la version publique."""
    if vise_id is None:
        return None
    cible = atf.ligne_sql(conn, "SELECT * FROM faits_cloture WHERE id = ?", (vise_id,))
    if not cible or cible['id_societe'] != id_societe:
        raise FaitInvalide("Le fait à corriger est introuvable : rouvrez la liste et choisissez-le de nouveau.")
    derniere = _dernier_de_la_chaine(conn, vise_id)
    if cible['annule_id'] is not None or derniere['annule_id'] is not None:

        raise FaitInvalide("Ce fait a été annulé (motif : %s) : il ne peut plus être corrigé. Le formulaire ci-dessous reprend vos "
                           "valeurs en saisie neuve : enregistrez-le pour saisir le fait de nouveau." % derniere['motif_annulation'],
                           {'type': 'ressaisir'})
    if cible['nature'] != nature:
        raise FaitInvalide("Une correction garde la même nature que le fait corrigé (%s). Pour une autre nature, saisissez un "
                           "nouveau fait." % LIBELLES_NATURE[cible['nature']], {'type': 'corriger', 'id': derniere['id']})
    if derniere['id'] != vise_id:
        raise FaitInvalide("Ce fait a déjà été corrigé depuis (le dernier est la saisie n° %d) : corrigez le dernier." % derniere['id'],
                           {'type': 'corriger', 'id': derniere['id']})
    return vise_id

def saisir_fait(conn, id_societe, champs, remplace_id=None, maintenant=None):
    """Documentation retirée de la version publique."""
    atf.societe_connue(conn, id_societe)
    nature = _lire_nature(champs.get('nature'))

    if nature == 'avis_cfe' and (champs.get('dossier') or '').strip():
        raise FaitInvalide("Dossier : un avis de CFE n'a pas de dossier, videz ce champ.")
    if nature != 'avis_cfe' and ((champs.get('annee') or '').strip() or (champs.get('date_mise_en_recouvrement') or '').strip()):
        raise FaitInvalide("Année et mise en recouvrement : ces champs sont réservés à l'avis de CFE, videz-les.")
    dossier = _lire_dossier(champs.get('dossier'), nature)
    date_fait = atf.lire_date(champs.get('date_fait'), 'Date du fait' if nature != 'avis_cfe' else "Date d'établissement de l'avis")
    montant = _lire_montant_facultatif(champs.get('montant'), nature)
    source = atf.lire_texte(champs.get('source'), 'Pièce (source)')
    annee = recouvrement = None
    if nature == 'avis_cfe':
        annee = atf.lire_annee(champs.get('annee'), "Année de l'avis de CFE")
        recouvrement = atf.lire_date(champs.get('date_mise_en_recouvrement'), 'Date de mise en recouvrement', facultative=True)
    vise = atf._entier_id(remplace_id, 'corriger')
    lien = _verifier_chaine(conn, id_societe, nature, vise)
    with _atomique(conn):
        curseur = conn.execute(
            "INSERT INTO faits_cloture (id_societe, nature, dossier, date_fait, annee, montant_centimes, date_mise_en_recouvrement, "
            "source, remplace_id, saisi_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (id_societe, nature, dossier, date_fait, annee, montant, recouvrement, source, lien, atf._maintenant(maintenant)))
        identifiant = curseur.lastrowid
        corrige = lien is not None
        _journaliser(conn, 'fait_cloture_corrige' if corrige else 'fait_cloture_saisi', id_societe, identifiant,
                     "%s %s" % (LIBELLES_NATURE[nature], 'corrigé' if corrige else 'saisi'),
                     {'nature': nature, 'dossier': dossier, 'date_fait': date_fait, 'annee': annee, 'montant_centimes': montant,
                      'date_mise_en_recouvrement': recouvrement, 'source': source, 'remplace_id': lien}, maintenant)
    return identifiant

def _cible_a_annuler(conn, id_societe, id_ligne, motif):
    """Documentation retirée de la version publique."""
    texte = atf.lire_texte(motif, "Motif de l'annulation")
    if not any(c not in atf._CARACTERES_SANS_VALEUR for c in texte):
        raise FaitInvalide("Motif de l'annulation : indiquez pourquoi ce fait est annulé (par exemple : saisi pour le mauvais dossier).")
    identifiant = atf._entier_id(id_ligne, 'annuler')
    cible = atf.ligne_sql(conn, "SELECT * FROM faits_cloture WHERE id = ?", (identifiant,)) if identifiant else None
    if not cible or cible['id_societe'] != id_societe:
        raise FaitInvalide("Le fait à annuler est introuvable : rouvrez la liste et choisissez-le de nouveau.")
    if cible['annule_id'] is not None:
        raise FaitInvalide("Une annulation ne s'annule pas : si le fait doit revenir, saisissez-le de nouveau.")
    derniere = _dernier_de_la_chaine(conn, identifiant)
    if derniere['annule_id'] is not None:
        raise FaitInvalide("Ce fait est déjà annulé (motif : %s) : rouvrez la liste." % derniere['motif_annulation'])
    if derniere['id'] != identifiant:
        raise FaitInvalide("Ce fait a déjà été corrigé depuis (le dernier est la saisie n° %d) : annulez le dernier." % derniere['id'],
                           {'type': 'annuler', 'id': derniere['id']})
    return cible, texte

def annuler_fait(conn, id_societe, id_ligne, motif, maintenant=None):
    """Documentation retirée de la version publique."""
    atf.societe_connue(conn, id_societe)
    cible, texte = _cible_a_annuler(conn, id_societe, id_ligne, motif)
    with _atomique(conn):
        curseur = conn.execute(
            "INSERT INTO faits_cloture (id_societe, nature, dossier, date_fait, annee, montant_centimes, date_mise_en_recouvrement, "
            "source, remplace_id, annule_id, motif_annulation, saisi_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (id_societe, cible['nature'], cible['dossier'], cible['date_fait'], cible['annee'], cible['montant_centimes'],
             cible['date_mise_en_recouvrement'], cible['source'], cible['id'], cible['id'], texte, atf._maintenant(maintenant)))
        nouveau = curseur.lastrowid
        _journaliser(conn, 'fait_cloture_annule', id_societe, nouveau,
                     "%s n° %d annulé : %s" % (LIBELLES_NATURE[cible['nature']], cible['id'], texte),
                     {'annule_id': cible['id'], 'nature': cible['nature'], 'dossier': cible['dossier'], 'motif': texte}, maintenant)
    return nouveau
