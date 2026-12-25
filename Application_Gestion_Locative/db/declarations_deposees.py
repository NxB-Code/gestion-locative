"""Documentation retirée de la version publique."""
import json
import logging
import re
import sqlite3
from datetime import date, datetime

ID_MIGRATION = '20261102_ec1a_declarations_deposees'

NATURES = ('2072', '2044', '2042', '2065', '2031', '2042-C-PRO', 'CA3', 'CA12')

_FORMAT_DATE = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]"

def _controle_date(colonne):
    """Documentation retirée de la version publique."""
    return (f"CHECK (typeof({colonne}) = 'text' AND length({colonne}) = 10 AND {colonne} GLOB '{_FORMAT_DATE}' "
            f"AND date({colonne}) IS {colonne})")

def _controle_booleen(colonne):
    """Documentation retirée de la version publique."""
    return f"CHECK (typeof({colonne}) = 'integer' AND {colonne} IN (0, 1))"

_LISTE_NATURES = ', '.join(f"'{n}'" for n in NATURES)

DDL_TABLE = f"""CREATE TABLE IF NOT EXISTS declarations_deposees (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe     TEXT NOT NULL REFERENCES societes(id_societe),
    nature         TEXT NOT NULL CHECK (nature IN ({_LISTE_NATURES})),
    periode_debut  TEXT NOT NULL {_controle_date('periode_debut')},
    periode_fin    TEXT NOT NULL {_controle_date('periode_fin')},
    date_depot     TEXT NOT NULL {_controle_date('date_depot')},
    date_estimee   INTEGER NOT NULL DEFAULT 0 {_controle_booleen('date_estimee')},
    rectificative  INTEGER NOT NULL DEFAULT 0 {_controle_booleen('rectificative')},
    note           TEXT DEFAULT '',
    archive        INTEGER NOT NULL DEFAULT 0 {_controle_booleen('archive')},
    cree_le        TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (periode_debut <= periode_fin),
    CHECK (date_depot >= periode_fin)
)"""

NOM_INDEX_UNICITE = 'idx_declarations_deposees_unique'

DDL_INDEX_UNICITE = (f"CREATE UNIQUE INDEX {NOM_INDEX_UNICITE} ON declarations_deposees "
                     "(id_societe, nature, periode_debut, periode_fin) WHERE archive = 0 AND rectificative = 0")

def migrer_declarations_deposees(conn):
    """Documentation retirée de la version publique."""
    conn.execute(DDL_TABLE)
    conn.execute("SAVEPOINT declarations_deposees_index")
    try:
        conn.execute(f"DROP INDEX IF EXISTS {NOM_INDEX_UNICITE}")
        conn.execute(DDL_INDEX_UNICITE)
    except BaseException:
        conn.execute("ROLLBACK TO declarations_deposees_index")
        conn.execute("RELEASE declarations_deposees_index")
        raise
    conn.execute("RELEASE declarations_deposees_index")

class RefusDeclaration(ValueError):
    """Documentation retirée de la version publique."""

def lignes_sql(conn, requete, params=()):
    """Documentation retirée de la version publique."""
    return [dict(r) for r in conn.execute(requete, params).fetchall()]

def ligne_sql(conn, requete, params=()):
    trouvees = lignes_sql(conn, requete, params)
    return trouvees[0] if trouvees else None

def date_iso(valeur):
    """Documentation retirée de la version publique."""
    if isinstance(valeur, datetime):
        return valeur.date().isoformat()
    if isinstance(valeur, date):
        return valeur.isoformat()
    texte = str(valeur or '').strip()
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', texte):
        raise ValueError(f"date illisible : {valeur!r}")
    return date.fromisoformat(texte).isoformat()

def date_fr(iso):
    """Documentation retirée de la version publique."""
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"

def _maintenant(maintenant):
    """Documentation retirée de la version publique."""
    if maintenant is None:
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(maintenant, datetime):
        return maintenant.strftime('%Y-%m-%d %H:%M:%S')
    return str(maintenant)

def journaliser(conn, type_action, id_societe, entite_id, description, avant=None, apres=None, maintenant=None):
    """Documentation retirée de la version publique."""
    conn.execute(
        "INSERT INTO journal_audit (date_action, type_action, entite_type, entite_id, description, detail_avant, "
        "detail_apres, est_automatique, id_societe) VALUES (?, ?, 'declaration_deposee', ?, ?, ?, ?, 0, ?)",
        (_maintenant(maintenant), type_action, str(entite_id), description,
         json.dumps(avant, ensure_ascii=False) if avant is not None else '',
         json.dumps(apres, ensure_ascii=False) if apres is not None else '', id_societe))

def lister(conn, id_societe, avec_archives=False):
    """Documentation retirée de la version publique."""
    filtre = '' if avec_archives else ' AND archive = 0'
    return lignes_sql(
        conn, "SELECT * FROM declarations_deposees WHERE id_societe = ?" + filtre +
        " ORDER BY periode_debut DESC, nature, rectificative, id", (id_societe,))

def depot(conn, id_depot):
    return ligne_sql(conn, "SELECT * FROM declarations_deposees WHERE id = ?", (id_depot,))

def deposees_pour(conn, id_societe, nature, periode_debut, periode_fin):
    """Documentation retirée de la version publique."""
    return lignes_sql(
        conn, "SELECT * FROM declarations_deposees WHERE id_societe = ? AND nature = ? AND periode_debut = ? "
              "AND periode_fin = ? AND archive = 0 ORDER BY date_depot DESC, id DESC",
        (id_societe, nature, periode_debut, periode_fin))

def _aujourdhui(aujourdhui):
    """Documentation retirée de la version publique."""
    return date_iso(aujourdhui) if aujourdhui is not None else date.today().isoformat()

def _valider(conn, id_societe, nature, periode_debut, periode_fin, date_depot, aujourdhui=None):
    if not ligne_sql(conn, "SELECT 1 AS ok FROM societes WHERE id_societe = ?", (id_societe,)):
        raise RefusDeclaration("Société introuvable : choisissez une société de la liste.")
    if nature not in NATURES:
        raise RefusDeclaration(f"Déclaration « {nature} » inconnue : choisissez une déclaration de la liste.")
    try:
        debut, fin, depose = date_iso(periode_debut), date_iso(periode_fin), date_iso(date_depot)
    except ValueError:
        raise RefusDeclaration("Une date est illisible : saisissez-la au format JJ/MM/AAAA.") from None
    if debut > fin:
        raise RefusDeclaration("La période finit avant de commencer : choisissez une période de la liste.")
    if depose < fin:
        raise RefusDeclaration(
            f"La date de dépôt ({date_fr(depose)}) précède la fin de la période ({date_fr(fin)}) : "
            "saisissez la date où la déclaration a été déposée.")
    if depose > _aujourdhui(aujourdhui):
        raise RefusDeclaration(
            f"La date de dépôt ({date_fr(depose)}) est dans le futur : saisissez la date où la déclaration a été "
            "déposée (ou, si elle ne l'est pas encore, ne l'enregistrez pas).")
    return debut, fin, depose

def ajouter(conn, id_societe, nature, periode_debut, periode_fin, date_depot, date_estimee=0, rectificative=0,
            note='', maintenant=None, aujourdhui=None):
    """Documentation retirée de la version publique."""
    debut, fin, depose = _valider(conn, id_societe, nature, periode_debut, periode_fin, date_depot, aujourdhui)
    estimee, rectif = 1 if date_estimee else 0, 1 if rectificative else 0
    if not rectif:
        existant = ligne_sql(
            conn, "SELECT id, date_depot FROM declarations_deposees WHERE id_societe = ? AND nature = ? "
                  "AND periode_debut = ? AND periode_fin = ? AND archive = 0 AND rectificative = 0",
            (id_societe, nature, debut, fin))
        if existant:
            raise RefusDeclaration(
                f"La {nature} de cette période est déjà enregistrée (déposée le {date_fr(existant['date_depot'])}) : "
                "corrigez-la, ou cochez « rectificative » s'il s'agit d'une déclaration rectificative.")
    try:
        curseur = conn.execute(
            "INSERT INTO declarations_deposees (id_societe, nature, periode_debut, periode_fin, date_depot, "
            "date_estimee, rectificative, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (id_societe, nature, debut, fin, depose, estimee, rectif, note or ''))
    except sqlite3.IntegrityError as exc:
        logging.warning("Dépôt refusé par la base : %s", exc, exc_info=exc)
        raise RefusDeclaration("Dépôt refusé par la base : vérifiez les informations saisies ; le détail est dans le journal.") from exc
    id_depot = curseur.lastrowid
    journaliser(conn, 'declaration_depot_ajout', id_societe, id_depot,
                f"Dépôt enregistré : {nature} du {date_fr(debut)} au {date_fr(fin)}, déposée le {date_fr(depose)}"
                + (' (date estimée)' if estimee else '') + (' (rectificative)' if rectif else ''),
                None, depot(conn, id_depot), maintenant)
    return id_depot

def corriger(conn, id_depot, date_depot, date_estimee=0, rectificative=None, note='', maintenant=None,
             aujourdhui=None):
    """Documentation retirée de la version publique."""
    avant = depot(conn, id_depot)
    if not avant:
        raise RefusDeclaration("Dépôt introuvable : rouvrez la liste des déclarations déposées.")
    if avant['archive']:
        raise RefusDeclaration("Ce dépôt est archivé : il ne se corrige plus. Ajoutez un nouveau dépôt si besoin.")
    _, _, depose = _valider(conn, avant['id_societe'], avant['nature'], avant['periode_debut'],
                            avant['periode_fin'], date_depot, aujourdhui)
    rectif = avant['rectificative'] if rectificative is None else (1 if rectificative else 0)
    if not rectif:
        autre = ligne_sql(
            conn, "SELECT id FROM declarations_deposees WHERE id_societe = ? AND nature = ? AND periode_debut = ? "
                  "AND periode_fin = ? AND archive = 0 AND rectificative = 0 AND id <> ?",
            (avant['id_societe'], avant['nature'], avant['periode_debut'], avant['periode_fin'], id_depot))
        if autre:
            raise RefusDeclaration(
                "Une autre déclaration non rectificative existe déjà pour cette période : archivez-la d'abord, "
                "ou gardez celle-ci « rectificative ».")
    try:
        conn.execute("UPDATE declarations_deposees SET date_depot = ?, date_estimee = ?, rectificative = ?, note = ? "
                     "WHERE id = ?", (depose, 1 if date_estimee else 0, rectif, note or '', id_depot))
    except sqlite3.IntegrityError as exc:
        logging.warning("Correction refusée par la base : %s", exc, exc_info=exc)
        raise RefusDeclaration("Correction refusée par la base : vérifiez les informations saisies ; le détail est dans le journal.") from exc
    apres = depot(conn, id_depot)
    journaliser(conn, 'declaration_depot_correction', avant['id_societe'], id_depot,
                f"Dépôt corrigé : {avant['nature']} du {date_fr(avant['periode_debut'])} au "
                f"{date_fr(avant['periode_fin'])}, déposée le {date_fr(depose)}", avant, apres, maintenant)

def archiver(conn, id_depot, maintenant=None):
    """Documentation retirée de la version publique."""
    avant = depot(conn, id_depot)
    if not avant:
        raise RefusDeclaration("Dépôt introuvable : rouvrez la liste des déclarations déposées.")
    if avant['archive']:
        raise RefusDeclaration("Ce dépôt est déjà archivé.")
    conn.execute("UPDATE declarations_deposees SET archive = 1 WHERE id = ?", (id_depot,))
    journaliser(conn, 'declaration_depot_archivage', avant['id_societe'], id_depot,
                f"Dépôt archivé : {avant['nature']} du {date_fr(avant['periode_debut'])} au "
                f"{date_fr(avant['periode_fin'])}, déposée le {date_fr(avant['date_depot'])}",
                avant, depot(conn, id_depot), maintenant)

def _premier_mois_de_faits(conn, id_societe):
    """Documentation retirée de la version publique."""
    ligne = ligne_sql(
        conn, "SELECT MIN(substr(f.mois_facturation, 1, 7)) AS premier FROM flux_financiers f "
              "JOIN locataires l ON l.id_locataire = f.id_locataire JOIN biens b ON b.id_bien = l.id_bien_affecte "
              "WHERE b.id_societe = ? AND f.archive = 0 "
              "AND f.mois_facturation GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]*' "
              "AND (l.mois_reprise IS NULL OR substr(f.mois_facturation, 1, 7) >= l.mois_reprise)", (id_societe,))
    versement = ligne_sql(
        conn, "SELECT MIN(substr(COALESCE(NULLIF(v.periode_fin, ''), NULLIF(v.periode_debut, ''), v.date_versement), "
              "1, 7)) AS premier FROM versements_gestionnaire v JOIN biens b ON b.id_bien = v.id_bien "
              "WHERE b.id_societe = ?", (id_societe,))
    candidats = [x['premier'] for x in (ligne, versement) if x and x['premier']]
    return min(candidats) if candidats else None

def periodes_proposees(conn, id_societe, aujourdhui, depuis_premier_loyer=False):
    """Documentation retirée de la version publique."""
    from db.faits_declares import natures_de, periode_annuelle
    from db.garde_exercice_clos import fin_reprise
    aujourdhui = date_iso(aujourdhui)
    premier = _premier_mois_de_faits(conn, id_societe) if depuis_premier_loyer else None
    if depuis_premier_loyer and not premier:
        return []
    propositions = set()

    for annee in range(int(aujourdhui[:4]) - 4, int(aujourdhui[:4]) + 1):
        for n in natures_de(conn, id_societe, f"{annee:04d}-12-31", None):
            debut, fin = periode_annuelle(conn, id_societe, n['nature'], annee)
            if fin >= aujourdhui or aujourdhui > fin_reprise(n['nature'], debut, fin):
                continue
            if premier and fin[:7] < premier:
                continue
            propositions.add((n['nature'], debut, fin))
    return [{'nature': nature, 'debut': debut, 'fin': fin, 'libelle': libelle_periode(debut, fin),
             'deposee': bool(deposees_pour(conn, id_societe, nature, debut, fin))}
            for (nature, debut, fin) in sorted(propositions, key=lambda c: (c[2], c[0]), reverse=True)]

def libelle_periode(debut, fin):
    """Documentation retirée de la version publique."""
    if debut[:4] == fin[:4] and debut[5:] == '01-01' and fin[5:] == '12-31':
        return debut[:4]
    return f"du {date_fr(debut)} au {date_fr(fin)}"

def deposer_jusqu_au(conn, id_societe, jusqu_au, aujourdhui, maintenant=None):
    """Documentation retirée de la version publique."""
    from db.garde_exercice_clos import date_limite_depot
    jusqu_au, aujourdhui = date_iso(jusqu_au), date_iso(aujourdhui)
    if jusqu_au > aujourdhui:
        raise RefusDeclaration(
            f"La date « jusqu'au » ({date_fr(jusqu_au)}) est postérieure à aujourd'hui ({date_fr(aujourdhui)}) : on ne peut "
            "pas avoir déposé à l'avance. Choisissez une date qui n'est pas dans le futur.")
    crees = []
    for p in periodes_proposees(conn, id_societe, aujourdhui, depuis_premier_loyer=True):
        limite = date_limite_depot(p['nature'], p['debut'], p['fin'])
        if limite > jusqu_au or p['deposee']:
            continue
        id_depot = ajouter(conn, id_societe, p['nature'], p['debut'], p['fin'], min(limite, jusqu_au), date_estimee=1,
                           note=f"Déposées jusqu'au {date_fr(jusqu_au)} (date estimée : date limite légale)",
                           maintenant=maintenant, aujourdhui=aujourdhui)
        crees.append(depot(conn, id_depot))
    return crees

TYPE_REPONSE = 'declaration_reponse'

def journaliser_reponse(conn, touche, reponse, suite, maintenant=None):
    """Documentation retirée de la version publique."""
    detail = {'nature': touche['nature'], 'periode_debut': touche['periode'][0], 'periode_fin': touche['periode'][1],
              'delta_centimes': touche['delta_centimes'], 'sens': touche['sens'], 'etat': touche['etat'],
              'reponse': reponse, 'suite': suite}
    journaliser(conn, TYPE_REPONSE, touche['id_societe'],
                f"{touche['id_societe']}|{touche['nature']}|{touche['periode'][0]}|{touche['periode'][1]}",
                f"Réponse « {reponse} » : {touche['nature']} du {date_fr(touche['periode'][0])} au "
                f"{date_fr(touche['periode'][1])}", None, detail, maintenant)

def changements_avant_depot(conn, id_societe):
    """Documentation retirée de la version publique."""
    resultat = []
    for ligne in lignes_sql(
            conn, "SELECT id_action, date_action, detail_apres FROM journal_audit WHERE type_action = ? "
                  "AND id_societe = ? ORDER BY id_action", (TYPE_REPONSE, id_societe)):
        try:
            detail = json.loads(ligne['detail_apres'] or '{}')
        except ValueError:
            continue
        if detail.get('reponse') != 'pas_deposee':
            continue
        jour = str(ligne['date_action'])[:10]
        for d in deposees_pour(conn, id_societe, detail.get('nature'), detail.get('periode_debut'),
                               detail.get('periode_fin')):
            if d['date_depot'] <= jour:
                resultat.append({
                    'reponse_le': ligne['date_action'], 'nature': detail['nature'],
                    'periode_debut': detail['periode_debut'], 'periode_fin': detail['periode_fin'],
                    'delta_centimes': detail.get('delta_centimes'), 'sens': detail.get('sens'),
                    'id_depot': d['id'], 'date_depot': d['date_depot']})
    return resultat
