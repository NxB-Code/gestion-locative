# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import calendar
import re
from collections import Counter
from datetime import date, datetime, timedelta
from fractions import Fraction

MIGRATION_ID = '20261028_copro_controle_appels'

NATURES_LIGNE = ('budget', 'fonds_travaux', 'travaux', 'avance', 'frais', 'regularisation', 'consommation', 'autre')

NATURES_RECALCULEES = ('budget', 'fonds_travaux', 'travaux')

NATURES_REPRISES = ('avance', 'frais', 'consommation', 'autre')

OBJETS_PIECE = ('copro', 'exercice', 'travaux', 'appel', 'paiement', 'releve')

METHODE_CUMULATIVE = 'cumulative'
METHODE_RESTE_AU_DERNIER = 'reste_dernier'
METHODES = (METHODE_CUMULATIVE, METHODE_RESTE_AU_DERNIER)

CONFORME = 'CONFORME'
ARRONDI = 'ARRONDI'
ECART = 'ECART'
BASE_MANQUANTE = 'BASE_MANQUANTE'
A_VERIFIER = 'A_VERIFIER'

NATURE_PROVISIONNEL = 'provisionnel'
NATURE_DEFINITIF = 'definitif'

LIBELLE_SANS_BASE_VOTEE = 'sans base votée retrouvée'
MENTION_FT_SPECIALE = 'parties communes spéciales : à faire confirmer par un professionnel'
MENTION_PROVISIONNEL = 'rattrapé à la régularisation'

MENTION_DOUBLON = "doublon d'un appel déjà saisi : attendu nul"
MENTION_FT_AVANT_VOTE = "cotisation appelée avant le vote : à rapprocher de la résolution"
MENTION_FT_REPRISE = "cotisation reprise de l'exercice précédent"
LIBELLE_FT_SANS_BASE = "cotisation sans base votée retrouvée"
RAISON_DATE_INVALIDE = "date invalide"

ANNEE_MIN, ANNEE_MAX = 1990, 2100

BORNE_MONTANT = 10 ** 12
BORNE_ENTIER = 10 ** 9

_DATE_GLOB = "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'"
_FORME_ISO = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
_FORME_ENTIER = re.compile(r'[+-]?[0-9]+')

class CoproInvalide(ValueError):
    """Documentation retirée de la version publique."""

def _chk_date(colonne, obligatoire=True):
    forme = f"{colonne} GLOB {_DATE_GLOB}"
    return f"CHECK ({forme})" if obligatoire else f"CHECK ({colonne} IS NULL OR {forme})"

_DDL = (
    f"""CREATE TABLE IF NOT EXISTS copro_coproprietes (
        id_copro            INTEGER PRIMARY KEY AUTOINCREMENT,
        nom                 TEXT NOT NULL,
        adresse             TEXT NOT NULL DEFAULT '',
        id_syndic           TEXT,
        id_societe          TEXT,
        mois_debut_exercice INTEGER NOT NULL DEFAULT 1 CHECK (mois_debut_exercice BETWEEN 1 AND 12),
        notes               TEXT NOT NULL DEFAULT '',
        cree_le             TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    )""",
    f"""CREATE TABLE IF NOT EXISTS copro_lots (
        id_lot                INTEGER PRIMARY KEY AUTOINCREMENT,
        id_copro              INTEGER NOT NULL REFERENCES copro_coproprietes(id_copro) ON DELETE CASCADE,
        id_bien               TEXT,
        numero_lot            TEXT NOT NULL,
        designation           TEXT NOT NULL DEFAULT '',
        date_debut_propriete  TEXT {_chk_date('date_debut_propriete', False)},
        date_fin_propriete    TEXT {_chk_date('date_fin_propriete', False)},
        UNIQUE (id_copro, numero_lot)
    )""",
    """CREATE TABLE IF NOT EXISTS copro_cles (
        id_cle           INTEGER PRIMARY KEY AUTOINCREMENT,
        id_copro         INTEGER NOT NULL REFERENCES copro_coproprietes(id_copro) ON DELETE CASCADE,
        libelle          TEXT NOT NULL,
        type             TEXT NOT NULL DEFAULT 'generale' CHECK (type IN ('generale', 'speciale')),
        total_tantiemes  INTEGER NOT NULL CHECK (total_tantiemes > 0),
        UNIQUE (id_copro, libelle)
    )""",
    """CREATE TABLE IF NOT EXISTS copro_tantiemes (
        id_lot     INTEGER NOT NULL REFERENCES copro_lots(id_lot) ON DELETE CASCADE,
        id_cle     INTEGER NOT NULL REFERENCES copro_cles(id_cle) ON DELETE CASCADE,
        tantiemes  INTEGER NOT NULL CHECK (tantiemes >= 0),
        PRIMARY KEY (id_lot, id_cle)
    )""",
    f"""CREATE TABLE IF NOT EXISTS copro_exercices (
        id_exercice                    INTEGER PRIMARY KEY AUTOINCREMENT,
        id_copro                       INTEGER NOT NULL REFERENCES copro_coproprietes(id_copro) ON DELETE CASCADE,
        date_debut                     TEXT NOT NULL {_chk_date('date_debut')},
        date_fin                       TEXT NOT NULL {_chk_date('date_fin')},
        statut_budget                  TEXT NOT NULL DEFAULT 'vote' CHECK (statut_budget IN ('vote', 'non_vote')),
        date_ag_budget                 TEXT {_chk_date('date_ag_budget', False)},
        autorisation_art43             INTEGER NOT NULL DEFAULT 0 CHECK (autorisation_art43 IN (0, 1)),
        nb_appels                      INTEGER NOT NULL DEFAULT 4 CHECK (nb_appels BETWEEN 1 AND 12),
        fonds_travaux_annuel_centimes  INTEGER CHECK (fonds_travaux_annuel_centimes IS NULL
                                                      OR fonds_travaux_annuel_centimes >= 0),
        id_cle_fonds_travaux           INTEGER REFERENCES copro_cles(id_cle),
        comptes_approuves              INTEGER CHECK (comptes_approuves IS NULL OR comptes_approuves IN (0, 1)),
        date_ag_comptes                TEXT {_chk_date('date_ag_comptes', False)},
        CHECK (date_fin >= date_debut),
        UNIQUE (id_copro, date_debut)
    )""",
    """CREATE TABLE IF NOT EXISTS copro_budget_lignes (
        id_exercice              INTEGER NOT NULL REFERENCES copro_exercices(id_exercice) ON DELETE CASCADE,
        id_cle                   INTEGER NOT NULL REFERENCES copro_cles(id_cle),
        montant_vote_centimes    INTEGER NOT NULL CHECK (montant_vote_centimes >= 0),
        charges_reelles_centimes INTEGER,
        produits_centimes        INTEGER NOT NULL DEFAULT 0 CHECK (produits_centimes >= 0),
        PRIMARY KEY (id_exercice, id_cle)
    )""",
    f"""CREATE TABLE IF NOT EXISTS copro_travaux (
        id_travaux             INTEGER PRIMARY KEY AUTOINCREMENT,
        id_copro               INTEGER NOT NULL REFERENCES copro_coproprietes(id_copro) ON DELETE CASCADE,
        date_ag                TEXT NOT NULL {_chk_date('date_ag')},
        numero_resolution      TEXT NOT NULL DEFAULT '',
        objet                  TEXT NOT NULL,
        montant_vote_centimes  INTEGER NOT NULL CHECK (montant_vote_centimes > 0),
        id_cle                 INTEGER NOT NULL REFERENCES copro_cles(id_cle)
    )""",
    f"""CREATE TABLE IF NOT EXISTS copro_travaux_echeances (
        id_travaux        INTEGER NOT NULL REFERENCES copro_travaux(id_travaux) ON DELETE CASCADE,
        rang              INTEGER NOT NULL CHECK (rang >= 1),
        date_exigibilite  TEXT NOT NULL {_chk_date('date_exigibilite')},
        fraction_num      INTEGER NOT NULL CHECK (fraction_num > 0),
        fraction_den      INTEGER NOT NULL CHECK (fraction_den > 0),
        PRIMARY KEY (id_travaux, rang)
    )""",
    f"""CREATE TABLE IF NOT EXISTS copro_appels (
        id_appel                INTEGER PRIMARY KEY AUTOINCREMENT,
        id_lot                  INTEGER NOT NULL REFERENCES copro_lots(id_lot) ON DELETE CASCADE,
        id_exercice             INTEGER REFERENCES copro_exercices(id_exercice),
        rang                    INTEGER CHECK (rang IS NULL OR rang >= 1),
        date_emission           TEXT {_chk_date('date_emission', False)},
        date_exigibilite        TEXT NOT NULL {_chk_date('date_exigibilite')},
        total_annonce_centimes  INTEGER NOT NULL,
        id_document             TEXT,
        notes                   TEXT NOT NULL DEFAULT ''
    )""",
    f"""CREATE TABLE IF NOT EXISTS copro_appel_lignes (
        id_ligne         INTEGER PRIMARY KEY AUTOINCREMENT,
        id_appel         INTEGER NOT NULL REFERENCES copro_appels(id_appel) ON DELETE CASCADE,
        nature           TEXT NOT NULL CHECK (nature IN ({', '.join("'" + n + "'" for n in NATURES_LIGNE)})),
        id_cle           INTEGER REFERENCES copro_cles(id_cle),
        id_travaux       INTEGER REFERENCES copro_travaux(id_travaux),
        rang_echeance    INTEGER CHECK (rang_echeance IS NULL OR rang_echeance >= 1),
        libelle          TEXT NOT NULL DEFAULT '',
        montant_centimes INTEGER NOT NULL,
        id_exercice_regularise INTEGER
    )""",
    f"""CREATE TABLE IF NOT EXISTS copro_paiements (
        id_paiement         INTEGER PRIMARY KEY AUTOINCREMENT,
        id_lot              INTEGER NOT NULL REFERENCES copro_lots(id_lot) ON DELETE CASCADE,
        date_paiement       TEXT NOT NULL {_chk_date('date_paiement')},
        montant_centimes    INTEGER NOT NULL CHECK (montant_centimes > 0),
        id_releve_bancaire  TEXT CHECK (id_releve_bancaire IS NULL OR id_releve_bancaire <> ''),
        id_document         TEXT,
        notes               TEXT NOT NULL DEFAULT ''
    )""",
    f"""CREATE TABLE IF NOT EXISTS copro_releves (
        id_releve              INTEGER PRIMARY KEY AUTOINCREMENT,
        id_lot                 INTEGER NOT NULL REFERENCES copro_lots(id_lot) ON DELETE CASCADE,
        date_arrete            TEXT NOT NULL {_chk_date('date_arrete')},
        solde_annonce_centimes INTEGER NOT NULL,
        id_document            TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS copro_pieces (
        objet        TEXT NOT NULL CHECK (objet IN ('copro', 'exercice', 'travaux', 'appel', 'paiement', 'releve')),
        id_objet     INTEGER NOT NULL,
        role         TEXT NOT NULL,
        id_document  TEXT NOT NULL,
        PRIMARY KEY (objet, id_objet, role, id_document)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_copro_lots_copro      ON copro_lots(id_copro)",
    "CREATE INDEX IF NOT EXISTS idx_copro_cles_copro      ON copro_cles(id_copro)",
    "CREATE INDEX IF NOT EXISTS idx_copro_tant_cle        ON copro_tantiemes(id_cle)",
    "CREATE INDEX IF NOT EXISTS idx_copro_exo_copro       ON copro_exercices(id_copro)",
    "CREATE INDEX IF NOT EXISTS idx_copro_budget_cle      ON copro_budget_lignes(id_cle)",
    "CREATE INDEX IF NOT EXISTS idx_copro_travaux_copro   ON copro_travaux(id_copro)",
    "CREATE INDEX IF NOT EXISTS idx_copro_appels_lot      ON copro_appels(id_lot, id_exercice)",
    "CREATE INDEX IF NOT EXISTS idx_copro_appelsl_appel   ON copro_appel_lignes(id_appel)",
    "CREATE INDEX IF NOT EXISTS idx_copro_paiements_lot   ON copro_paiements(id_lot, date_paiement)",
    "CREATE INDEX IF NOT EXISTS idx_copro_releves_lot     ON copro_releves(id_lot, date_arrete)",
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_copro_paiements_releve_bancaire "
    "ON copro_paiements(id_releve_bancaire) WHERE id_releve_bancaire IS NOT NULL",
)

def migrer_copro_controle(conn):
    """Documentation retirée de la version publique."""
    for instruction in _DDL:
        conn.execute(instruction)

def _vide(valeur):
    return valeur is None or (isinstance(valeur, str) and not valeur.strip())

def _texte(valeur, libelle, obligatoire=False):
    if _vide(valeur):
        if obligatoire:
            raise CoproInvalide(f"{libelle} : à renseigner.")
        return ''
    return str(valeur).strip()

def _entier(valeur, libelle, minimum=None, maximum=None, obligatoire=True, defaut=None, borne=BORNE_ENTIER):
    """Documentation retirée de la version publique."""
    if _vide(valeur):
        if defaut is not None:
            return defaut
        if obligatoire:
            raise CoproInvalide(f"{libelle} : à renseigner.")
        return None
    if isinstance(valeur, bool):
        raise CoproInvalide(f"{libelle} : un nombre entier est attendu.")
    if isinstance(valeur, float):
        raise CoproInvalide(f"{libelle} : un nombre entier est attendu (en centimes), pas un nombre décimal.")
    if isinstance(valeur, int):
        nombre = valeur
    else:
        texte = re.sub(r'[   ]', '', str(valeur))
        if not _FORME_ENTIER.fullmatch(texte):
            raise CoproInvalide(f"{libelle} : « {valeur} » n'est pas un nombre entier.")
        nombre = int(texte)
    if abs(nombre) > borne:
        raise CoproInvalide(f"{libelle} : valeur hors limites (au plus {borne:,} en valeur absolue).".replace(',', ' '))
    if minimum is not None and nombre < minimum:
        raise CoproInvalide(f"{libelle} : {nombre} est inférieur au minimum autorisé ({minimum}).")
    if maximum is not None and nombre > maximum:
        raise CoproInvalide(f"{libelle} : {nombre} est supérieur au maximum autorisé ({maximum}).")
    return nombre

def _booleen_01(valeur, libelle, defaut=0):
    if _vide(valeur):
        return defaut
    if valeur in (True, 1, '1'):
        return 1
    if valeur in (False, 0, '0'):
        return 0
    raise CoproInvalide(f"{libelle} : 0 ou 1 attendu.")

def _date(valeur, libelle, obligatoire=True):
    """Documentation retirée de la version publique."""
    if _vide(valeur):
        if obligatoire:
            raise CoproInvalide(f"{libelle} : date à renseigner (AAAA-MM-JJ).")
        return None
    texte = str(valeur).strip()
    if not _FORME_ISO.fullmatch(texte):
        raise CoproInvalide(f"{libelle} : date « {texte} » invalide (forme attendue AAAA-MM-JJ).")
    try:
        datetime.strptime(texte, '%Y-%m-%d')
    except ValueError:
        raise CoproInvalide(f"{libelle} : date « {texte} » inexistante dans le calendrier.")
    if not ANNEE_MIN <= int(texte[:4]) <= ANNEE_MAX:
        raise CoproInvalide(f"{libelle} : l'année {texte[:4]} est hors des bornes admises ({ANNEE_MIN} à {ANNEE_MAX}).")
    return texte

def _requete(conn, sql, params=()):
    """Documentation retirée de la version publique."""
    curseur = conn.execute(sql, params)
    noms = [d[0] for d in curseur.description]
    return [dict(zip(noms, ligne)) for ligne in curseur.fetchall()]

def _requete_un(conn, sql, params=()):
    lignes = _requete(conn, sql, params)
    return lignes[0] if lignes else None

def _ligne(conn, table, colonne, valeur):
    return _requete_un(conn, f"SELECT * FROM {table} WHERE {colonne} = ?", (valeur,))

def _existe_lecture(conn, table, colonne, valeur, libelle):
    """Documentation retirée de la version publique."""
    if conn.execute(f"SELECT 1 FROM {table} WHERE {colonne} = ?", (valeur,)).fetchone() is None:
        raise CoproInvalide(f"{libelle} : « {valeur} » est introuvable.")

def _dict(ligne):
    return None if ligne is None else {k: ligne[k] for k in ligne.keys()}

def _cle_de_la_copro(conn, id_cle, id_copro, libelle):
    cle = _ligne(conn, 'copro_cles', 'id_cle', id_cle)
    if cle is None:
        raise CoproInvalide(f"{libelle} : la clé de répartition n°{id_cle} n'existe pas.")
    if cle['id_copro'] != id_copro:
        raise CoproInvalide(f"{libelle} : la clé « {cle['libelle']} » appartient à une autre copropriété.")
    return cle

def _copro_du_lot(conn, id_lot):
    lot = _ligne(conn, 'copro_lots', 'id_lot', id_lot)
    if lot is None:
        raise CoproInvalide(f"Le lot n°{id_lot} n'existe pas.")
    return lot

def _societe_du_lot(conn, lot):
    """Documentation retirée de la version publique."""
    copro = _ligne(conn, 'copro_coproprietes', 'id_copro', lot['id_copro'])
    if copro is not None and copro['id_societe']:
        return copro['id_societe']
    if lot['id_bien']:
        bien = conn.execute("SELECT id_societe FROM biens WHERE id_bien = ?", (lot['id_bien'],)).fetchone()
        if bien is not None and bien[0]:
            return bien[0]
    return ''

def _v_copropriete(conn, v, ident):
    sortie = {
        'nom': _texte(v.get('nom'), 'Nom de la copropriété', True),
        'adresse': _texte(v.get('adresse'), 'Adresse'),
        'id_syndic': None if _vide(v.get('id_syndic')) else str(v['id_syndic']).strip(),
        'id_societe': None if _vide(v.get('id_societe')) else str(v['id_societe']).strip(),
        'mois_debut_exercice': _entier(v.get('mois_debut_exercice'), "Mois de début d'exercice", 1, 12, defaut=1),
        'notes': _texte(v.get('notes'), 'Notes'),
    }
    if sortie['id_syndic']:
        _existe_lecture(conn, 'syndics', 'id_syndic', sortie['id_syndic'], 'Syndic')
    if sortie['id_societe']:
        _existe_lecture(conn, 'societes', 'id_societe', sortie['id_societe'], 'Société')
    return sortie

def _v_lot(conn, v, ident):
    id_copro = _entier(v.get('id_copro'), 'Copropriété', 1)
    if _ligne(conn, 'copro_coproprietes', 'id_copro', id_copro) is None:
        raise CoproInvalide(f"La copropriété n°{id_copro} n'existe pas.")
    sortie = {
        'id_copro': id_copro,
        'id_bien': None if _vide(v.get('id_bien')) else str(v['id_bien']).strip(),
        'numero_lot': _texte(v.get('numero_lot'), 'Numéro de lot', True),
        'designation': _texte(v.get('designation'), 'Désignation'),
        'date_debut_propriete': _date(v.get('date_debut_propriete'), 'Début de propriété', False),
        'date_fin_propriete': _date(v.get('date_fin_propriete'), 'Fin de propriété', False),
    }
    if sortie['id_bien']:
        _existe_lecture(conn, 'biens', 'id_bien', sortie['id_bien'], 'Bien')
    d, f = sortie['date_debut_propriete'], sortie['date_fin_propriete']
    if d and f and f < d:
        raise CoproInvalide("Période de propriété : la fin précède le début.")
    doublon = conn.execute("SELECT id_lot FROM copro_lots WHERE id_copro = ? AND numero_lot = ? AND id_lot IS NOT ?",
                           (id_copro, sortie['numero_lot'], ident)).fetchone()
    if doublon is not None:
        raise CoproInvalide(f"Le lot « {sortie['numero_lot']} » existe déjà dans cette copropriété.")
    return sortie

def _somme_tantiemes_cle(conn, id_cle, sauf_lot=None):
    return conn.execute("SELECT COALESCE(SUM(tantiemes), 0) FROM copro_tantiemes "
                        "WHERE id_cle = ? AND id_lot IS NOT ?", (id_cle, sauf_lot)).fetchone()[0]

def _v_cle(conn, v, ident):
    id_copro = _entier(v.get('id_copro'), 'Copropriété', 1)
    if _ligne(conn, 'copro_coproprietes', 'id_copro', id_copro) is None:
        raise CoproInvalide(f"La copropriété n°{id_copro} n'existe pas.")
    type_cle = _texte(v.get('type') or 'generale', 'Type de clé')
    if type_cle not in ('generale', 'speciale'):
        raise CoproInvalide("Type de clé : « generale » ou « speciale » attendu.")
    total = _entier(v.get('total_tantiemes'), 'Total des tantièmes de la clé')
    if total <= 0:
        raise CoproInvalide("Le total des tantièmes d'une clé doit être strictement positif.")
    sortie = {'id_copro': id_copro, 'libelle': _texte(v.get('libelle'), 'Libellé de la clé', True),
              'type': type_cle, 'total_tantiemes': total}
    if ident is not None:
        deja = _somme_tantiemes_cle(conn, ident)
        if deja > total:
            raise CoproInvalide(f"Le total ({total}) est inférieur aux tantièmes déjà attribués aux lots ({deja}).")
    doublon = conn.execute("SELECT id_cle FROM copro_cles WHERE id_copro = ? AND libelle = ? AND id_cle IS NOT ?",
                           (id_copro, sortie['libelle'], ident)).fetchone()
    if doublon is not None:
        raise CoproInvalide(f"La clé « {sortie['libelle']} » existe déjà dans cette copropriété.")
    return sortie

def _v_exercice(conn, v, ident):
    id_copro = _entier(v.get('id_copro'), 'Copropriété', 1)
    if _ligne(conn, 'copro_coproprietes', 'id_copro', id_copro) is None:
        raise CoproInvalide(f"La copropriété n°{id_copro} n'existe pas.")
    statut = _texte(v.get('statut_budget') or 'vote', 'Statut du budget')
    if statut not in ('vote', 'non_vote'):
        raise CoproInvalide("Statut du budget : « vote » ou « non_vote » attendu.")
    ft = _entier(v.get('fonds_travaux_annuel_centimes'), 'Fonds de travaux annuel', 0, obligatoire=False, borne=BORNE_MONTANT)
    comptes = None if _vide(v.get('comptes_approuves')) else _booleen_01(v['comptes_approuves'], 'Comptes approuvés')
    sortie = {
        'id_copro': id_copro,
        'date_debut': _date(v.get('date_debut'), "Début d'exercice"),
        'date_fin': _date(v.get('date_fin'), "Fin d'exercice"),
        'statut_budget': statut,
        'date_ag_budget': _date(v.get('date_ag_budget'), "Date de l'AG du budget", False),
        'autorisation_art43': _booleen_01(v.get('autorisation_art43'), 'Autorisation art. 43'),
        'nb_appels': _entier(v.get('nb_appels'), "Nombre d'appels", 1, 12, defaut=4),
        'fonds_travaux_annuel_centimes': ft,
        'id_cle_fonds_travaux': _entier(v.get('id_cle_fonds_travaux'), 'Clé du fonds de travaux', 1, obligatoire=False),
        'comptes_approuves': comptes,
        'date_ag_comptes': _date(v.get('date_ag_comptes'), "Date de l'AG des comptes", False),
    }
    if sortie['date_fin'] < sortie['date_debut']:
        raise CoproInvalide("Exercice : la fin précède le début.")
    if sortie['id_cle_fonds_travaux'] is not None:
        _cle_de_la_copro(conn, sortie['id_cle_fonds_travaux'], id_copro, 'Clé du fonds de travaux')
    chevauche = _requete_un(conn,
        "SELECT date_debut, date_fin FROM copro_exercices WHERE id_copro = ? AND id_exercice IS NOT ? "
        "AND date_debut <= ? AND date_fin >= ?",
        (id_copro, ident, sortie["date_fin"], sortie["date_debut"]))
    if chevauche is not None:
        raise CoproInvalide(f"Cet exercice chevauche l'exercice du {chevauche['date_debut']} au {chevauche['date_fin']}.")
    if ident is not None:
        rang_max = conn.execute("SELECT MAX(rang) FROM copro_appels WHERE id_exercice = ?", (ident,)).fetchone()[0]
        if rang_max is not None and sortie['nb_appels'] < rang_max:
            raise CoproInvalide(f"Le nombre d'appels ({sortie['nb_appels']}) est inférieur au rang {rang_max} déjà saisi.")
    return sortie

def _v_travaux(conn, v, ident):
    id_copro = _entier(v.get('id_copro'), 'Copropriété', 1)
    if _ligne(conn, 'copro_coproprietes', 'id_copro', id_copro) is None:
        raise CoproInvalide(f"La copropriété n°{id_copro} n'existe pas.")
    montant = _entier(v.get('montant_vote_centimes'), 'Montant des travaux votés', borne=BORNE_MONTANT)
    if montant <= 0:
        raise CoproInvalide("Le montant des travaux votés doit être strictement positif.")
    id_cle = _entier(v.get('id_cle'), 'Clé de répartition des travaux', 1)
    _cle_de_la_copro(conn, id_cle, id_copro, 'Travaux')
    return {'id_copro': id_copro, 'date_ag': _date(v.get('date_ag'), "Date de l'AG"),
            'numero_resolution': _texte(v.get('numero_resolution'), 'Numéro de résolution'),
            'objet': _texte(v.get('objet'), 'Objet des travaux', True),
            'montant_vote_centimes': montant, 'id_cle': id_cle}

def _v_appel(conn, v, ident):
    id_lot = _entier(v.get('id_lot'), 'Lot', 1)
    lot = _copro_du_lot(conn, id_lot)
    id_exercice = _entier(v.get('id_exercice'), 'Exercice', 1, obligatoire=False)
    rang = _entier(v.get('rang'), "Rang de l'appel", 1, obligatoire=False)
    if id_exercice is not None:
        exo = _ligne(conn, 'copro_exercices', 'id_exercice', id_exercice)
        if exo is None or exo['id_copro'] != lot['id_copro']:
            raise CoproInvalide("L'exercice choisi n'appartient pas à la copropriété du lot.")
        if rang is not None and rang > exo['nb_appels']:
            raise CoproInvalide(f"Rang {rang} : cet exercice ne prévoit que {exo['nb_appels']} appels.")
    elif rang is not None:
        raise CoproInvalide("Un rang d'appel suppose un exercice.")
    id_document = None if _vide(v.get('id_document')) else str(v['id_document']).strip()
    if id_document:
        _existe_lecture(conn, 'documents', 'id_document', id_document, 'Document')
    date_emission = _date(v.get('date_emission'), "Date d'émission", False)
    date_exigibilite = _date(v.get('date_exigibilite'), "Date d'exigibilité")
    if date_emission and date_emission > date_exigibilite:
        raise CoproInvalide("Date d'émission postérieure à la date d'exigibilité : un appel est émis avant d'être exigible.")
    return {'id_lot': id_lot, 'id_exercice': id_exercice, 'rang': rang,
            'date_emission': date_emission,
            'date_exigibilite': date_exigibilite,
            'total_annonce_centimes': _entier(v.get('total_annonce_centimes'), "Total annoncé de l'appel", borne=BORNE_MONTANT),
            'id_document': id_document, 'notes': _texte(v.get('notes'), 'Notes')}

def _v_appel_ligne(conn, v, ident):
    id_appel = _entier(v.get('id_appel'), 'Appel', 1)
    appel = _ligne(conn, 'copro_appels', 'id_appel', id_appel)
    if appel is None:
        raise CoproInvalide(f"L'appel n°{id_appel} n'existe pas.")
    lot = _copro_du_lot(conn, appel['id_lot'])
    nature = _texte(v.get('nature'), 'Nature de la ligne', True)
    if nature not in NATURES_LIGNE:
        raise CoproInvalide(f"Nature « {nature} » inconnue.")
    id_cle = _entier(v.get('id_cle'), 'Clé', 1, obligatoire=False)
    id_travaux = _entier(v.get('id_travaux'), 'Travaux', 1, obligatoire=False)
    if id_cle is not None:
        _cle_de_la_copro(conn, id_cle, lot['id_copro'], 'Ligne')
    if nature == 'budget' and id_cle is None:
        raise CoproInvalide("Une ligne de budget doit porter sa clé de répartition.")
    if id_travaux is not None:
        tr = _ligne(conn, 'copro_travaux', 'id_travaux', id_travaux)
        if tr is None or tr['id_copro'] != lot['id_copro']:
            raise CoproInvalide("Les travaux choisis n'appartiennent pas à la copropriété du lot.")

    id_exo_reg = _entier(v.get('id_exercice_regularise'), 'Exercice régularisé', 1, obligatoire=False)
    if nature != 'regularisation':
        id_exo_reg = None
    if id_exo_reg is not None:
        exo_reg = _ligne(conn, 'copro_exercices', 'id_exercice', id_exo_reg)
        if exo_reg is None or exo_reg['id_copro'] != lot['id_copro']:
            raise CoproInvalide("L'exercice régularisé n'appartient pas à la copropriété du lot.")
    return {'id_appel': id_appel, 'nature': nature, 'id_cle': id_cle, 'id_travaux': id_travaux,
            'rang_echeance': _entier(v.get('rang_echeance'), "Rang d'échéance", 1, obligatoire=False),
            'libelle': _texte(v.get('libelle'), 'Libellé'),
            'montant_centimes': _entier(v.get('montant_centimes'), 'Montant de la ligne', borne=BORNE_MONTANT),
            'id_exercice_regularise': id_exo_reg}

def _v_paiement(conn, v, ident):
    id_lot = _entier(v.get('id_lot'), 'Lot', 1)
    lot = _copro_du_lot(conn, id_lot)
    montant = _entier(v.get('montant_centimes'), 'Montant payé', borne=BORNE_MONTANT)
    if montant <= 0:
        raise CoproInvalide("Le montant d'un paiement doit être strictement positif.")
    id_rb = None if _vide(v.get('id_releve_bancaire')) else str(v['id_releve_bancaire']).strip()
    if id_rb:
        mvt = _requete_un(conn, "SELECT montant, id_societe FROM releve_bancaire WHERE id_ligne = ?", (id_rb,))
        if mvt is None:
            raise CoproInvalide(f"Le mouvement bancaire « {id_rb} » est introuvable.")
        if mvt['montant'] is None or int(mvt['montant']) >= 0:
            raise CoproInvalide("Seul un débit bancaire peut être rattaché à un paiement (le signe se lit sur le montant).")
        societe = _societe_du_lot(conn, lot)
        if not societe:
            raise CoproInvalide("Société du lot inconnue : aucun débit bancaire ne peut être rattaché (renseignez la société "
                                "de la copropriété ou le bien du lot).")
        if (mvt['id_societe'] or '') != societe:
            raise CoproInvalide("Ce mouvement bancaire n'appartient pas à la société du lot.")
        if montant != -int(mvt['montant']):
            raise CoproInvalide(f"Le montant payé ({_eur(montant)}) doit être celui du débit bancaire "
                                f"({_eur(-int(mvt['montant']))}).")
        deja = conn.execute("SELECT id_paiement FROM copro_paiements WHERE id_releve_bancaire = ? AND id_paiement IS NOT ?",
                            (id_rb, ident)).fetchone()
        if deja is not None:
            raise CoproInvalide("Ce mouvement bancaire est déjà utilisé par un autre paiement.")
    id_document = None if _vide(v.get('id_document')) else str(v['id_document']).strip()
    if id_document:
        _existe_lecture(conn, 'documents', 'id_document', id_document, 'Document')
    return {'id_lot': id_lot, 'date_paiement': _date(v.get('date_paiement'), 'Date du paiement'),
            'montant_centimes': montant, 'id_releve_bancaire': id_rb, 'id_document': id_document,
            'notes': _texte(v.get('notes'), 'Notes')}

def _v_releve(conn, v, ident):
    id_lot = _entier(v.get('id_lot'), 'Lot', 1)
    _copro_du_lot(conn, id_lot)
    id_document = None if _vide(v.get('id_document')) else str(v['id_document']).strip()
    if id_document:
        _existe_lecture(conn, 'documents', 'id_document', id_document, 'Document')
    sortie = {'id_lot': id_lot, 'date_arrete': _date(v.get('date_arrete'), "Date d'arrêté du relevé"),
              'solde_annonce_centimes': _entier(v.get('solde_annonce_centimes'), 'Solde annoncé', borne=BORNE_MONTANT),
              'id_document': id_document}

    precedent = _entier(v.get('solde_precedent_centimes'), 'Solde précédent', borne=BORNE_MONTANT, obligatoire=False)
    if precedent is not None or ident is not None:
        sortie['solde_precedent_centimes'] = precedent
    return sortie

_ENTITES = {
    'copropriete': ('copro_coproprietes', 'id_copro',
                    ('nom', 'adresse', 'id_syndic', 'id_societe', 'mois_debut_exercice', 'notes'), _v_copropriete),
    'lot': ('copro_lots', 'id_lot',
            ('id_copro', 'id_bien', 'numero_lot', 'designation', 'date_debut_propriete', 'date_fin_propriete'), _v_lot),
    'cle': ('copro_cles', 'id_cle', ('id_copro', 'libelle', 'type', 'total_tantiemes'), _v_cle),
    'exercice': ('copro_exercices', 'id_exercice',
                 ('id_copro', 'date_debut', 'date_fin', 'statut_budget', 'date_ag_budget', 'autorisation_art43',
                  'nb_appels', 'fonds_travaux_annuel_centimes', 'id_cle_fonds_travaux', 'comptes_approuves',
                  'date_ag_comptes'), _v_exercice),
    'travaux': ('copro_travaux', 'id_travaux',
                ('id_copro', 'date_ag', 'numero_resolution', 'objet', 'montant_vote_centimes', 'id_cle'), _v_travaux),
    'appel': ('copro_appels', 'id_appel',
              ('id_lot', 'id_exercice', 'rang', 'date_emission', 'date_exigibilite', 'total_annonce_centimes',
               'id_document', 'notes'), _v_appel),
    'appel_ligne': ('copro_appel_lignes', 'id_ligne',
                    ('id_appel', 'nature', 'id_cle', 'id_travaux', 'rang_echeance', 'libelle', 'montant_centimes',
                     'id_exercice_regularise'),
                    _v_appel_ligne),
    'paiement': ('copro_paiements', 'id_paiement',
                 ('id_lot', 'date_paiement', 'montant_centimes', 'id_releve_bancaire', 'id_document', 'notes'),
                 _v_paiement),
    'releve': ('copro_releves', 'id_releve',
               ('id_lot', 'date_arrete', 'solde_annonce_centimes', 'id_document', 'solde_precedent_centimes'), _v_releve),
}

def _entite(entite):
    if entite not in _ENTITES:
        raise CoproInvalide(f"Objet « {entite} » inconnu.")
    return _ENTITES[entite]

def creer(conn, entite, **valeurs):
    """Documentation retirée de la version publique."""
    table, pk, champs, valider = _entite(entite)
    inconnus = set(valeurs) - set(champs)
    if inconnus:
        raise CoproInvalide(f"Champ(s) inconnu(s) : {', '.join(sorted(inconnus))}.")
    norm = valider(conn, {c: valeurs.get(c) for c in champs}, None)
    colonnes = list(norm)
    curseur = conn.execute(f"INSERT INTO {table} ({', '.join(colonnes)}) VALUES ({', '.join('?' * len(colonnes))})",
                           [norm[c] for c in colonnes])
    return curseur.lastrowid

_HORS_IDENTITE = ('notes', 'id_document', 'id_releve_bancaire')
_CHAMPS_LIGNE_APPEL = ('nature', 'id_cle', 'id_travaux', 'rang_echeance', 'libelle', 'montant_centimes',
                       'id_exercice_regularise')
_PHRASES_IDENTIQUE = {
    'paiement': ('Un paiement identique est déjà enregistré', 'date_paiement', 'montant_centimes'),
    'appel': ('Un appel de fonds identique est déjà enregistré', 'date_exigibilite', 'total_annonce_centimes'),
    'releve': ('Un relevé identique est déjà enregistré', 'date_arrete', 'solde_annonce_centimes'),
    'travaux': ('Des travaux identiques sont déjà enregistrés', 'date_ag', 'montant_vote_centimes'),
    'copropriete': ('Une copropriété identique est déjà enregistrée', 'nom', None),
}

class SaisieIdentique(CoproInvalide):
    """Documentation retirée de la version publique."""

def _lignes_d_appel(conn, id_appel):
    rangs = conn.execute(f"SELECT {', '.join(_CHAMPS_LIGNE_APPEL)} FROM copro_appel_lignes WHERE id_appel = ?",
                         (id_appel,)).fetchall()
    return sorted((tuple(r) for r in rangs), key=repr)

def refuser_saisie_identique(conn, entite, ident):
    """Documentation retirée de la version publique."""
    if entite not in _PHRASES_IDENTIQUE:
        return
    table, pk, champs, _ = _ENTITES[entite]
    neuve = _dict(_ligne(conn, table, pk, ident))
    if entite == 'paiement' and neuve['id_releve_bancaire']:
        return

    compares = [c for c in champs if c not in _HORS_IDENTITE + ('rang', 'date_emission') and c in neuve]
    conditions = ' AND '.join(f"{c} IS ?" for c in compares)
    anciennes = conn.execute(f"SELECT {pk} FROM {table} WHERE {pk} <> ? AND {conditions} ORDER BY {pk}",
                             [ident] + [neuve[c] for c in compares]).fetchall()
    if entite == 'appel':
        lignes = _lignes_d_appel(conn, ident)
        anciennes = [a for a in anciennes if not lignes or _lignes_d_appel(conn, a[0]) == lignes]
    if anciennes:
        phrase, repere, montant = _PHRASES_IDENTIQUE[entite]
        detail = neuve[repere] if montant is None else f"{neuve[repere]}, {_eur(neuve[montant])}"
        raise SaisieIdentique(f"{phrase} ({detail}).")

def modifier(conn, entite, ident, **valeurs):
    """Documentation retirée de la version publique."""
    table, pk, champs, valider = _entite(entite)
    inconnus = set(valeurs) - set(champs)
    if inconnus:
        raise CoproInvalide(f"Champ(s) inconnu(s) : {', '.join(sorted(inconnus))}.")
    existant = _dict(_ligne(conn, table, pk, ident))
    if existant is None:
        raise CoproInvalide(f"Introuvable : {entite} n°{ident}.")
    fusion = {c: valeurs[c] if c in valeurs else existant.get(c) for c in champs}
    norm = valider(conn, fusion, ident)
    affectation = ', '.join(f"{c} = ?" for c in norm)
    conn.execute(f"UPDATE {table} SET {affectation} WHERE {pk} = ?", [norm[c] for c in norm] + [ident])
    return ident

class TotalImprimeDifferent(CoproInvalide):
    """Documentation retirée de la version publique."""

    def __init__(self, somme_centimes, total_centimes):
        self.somme_centimes = somme_centimes
        self.total_centimes = total_centimes
        super().__init__(f"La somme des lignes ({_eur(somme_centimes)}) diffère du total imprimé ({_eur(total_centimes)}). "
                         "Vérifiez la saisie, ou cochez la case.")

def _creer_lignes_appel(conn, id_appel, lignes):
    """Documentation retirée de la version publique."""
    somme = 0
    for ligne in lignes:
        champs = {k: v for k, v in ligne.items() if k != '_nom'}
        try:
            creer(conn, 'appel_ligne', id_appel=id_appel, **champs)
        except CoproInvalide as refus:
            message = str(refus)
            if message.startswith('Ligne : '):
                message = message[len('Ligne : '):]
            raise CoproInvalide(f"Ligne {ligne.get('_nom') or champs.get('nature') or ''} : {message}") from None
        somme += champs['montant_centimes']
    return somme

def creer_appel_complet(conn, valeurs_appel, lignes, total_confirme=None):
    """Documentation retirée de la version publique."""
    try:
        id_appel = creer(conn, 'appel', **valeurs_appel)
        somme = _creer_lignes_appel(conn, id_appel, lignes)
        total = _ligne(conn, 'copro_appels', 'id_appel', id_appel)['total_annonce_centimes']
        if somme != total and total_confirme != (somme, total):
            raise TotalImprimeDifferent(somme, total)
    except Exception:
        conn.rollback()
        raise
    return id_appel

def remplacer_lignes_appel(conn, id_appel, valeurs_appel, lignes, total_confirme=None):
    """Documentation retirée de la version publique."""
    try:
        modifier(conn, 'appel', id_appel, **valeurs_appel)
        conn.execute("DELETE FROM copro_appel_lignes WHERE id_appel = ?", (id_appel,))
        somme = _creer_lignes_appel(conn, id_appel, lignes)
        total = _ligne(conn, 'copro_appels', 'id_appel', id_appel)['total_annonce_centimes']
        if somme != total and total_confirme != (somme, total):
            raise TotalImprimeDifferent(somme, total)
    except Exception:
        conn.rollback()
        raise
    return id_appel

def _supprimer_pieces(conn, objet, ident):
    conn.execute("DELETE FROM copro_pieces WHERE objet = ? AND id_objet = ?", (objet, ident))

def _supprimer_appel(conn, id_appel):
    conn.execute("DELETE FROM copro_appel_lignes WHERE id_appel = ?", (id_appel,))
    _supprimer_pieces(conn, 'appel', id_appel)
    conn.execute("DELETE FROM copro_appels WHERE id_appel = ?", (id_appel,))

def _supprimer_lot(conn, id_lot):
    for (id_appel,) in conn.execute("SELECT id_appel FROM copro_appels WHERE id_lot = ?", (id_lot,)).fetchall():
        _supprimer_appel(conn, id_appel)
    for (ident,) in conn.execute("SELECT id_paiement FROM copro_paiements WHERE id_lot = ?", (id_lot,)).fetchall():
        _supprimer_pieces(conn, 'paiement', ident)
    for (ident,) in conn.execute("SELECT id_releve FROM copro_releves WHERE id_lot = ?", (id_lot,)).fetchall():
        _supprimer_pieces(conn, 'releve', ident)
    conn.execute("DELETE FROM copro_paiements WHERE id_lot = ?", (id_lot,))
    conn.execute("DELETE FROM copro_releves WHERE id_lot = ?", (id_lot,))
    conn.execute("DELETE FROM copro_tantiemes WHERE id_lot = ?", (id_lot,))
    conn.execute("DELETE FROM copro_lots WHERE id_lot = ?", (id_lot,))

def _compte(conn, requete, params):
    return conn.execute(requete, params).fetchone()[0]

def supprimer(conn, entite, ident):
    """Documentation retirée de la version publique."""
    table, pk, champs, valider = _entite(entite)
    if _ligne(conn, table, pk, ident) is None:
        raise CoproInvalide(f"Introuvable : {entite} n°{ident}.")
    if entite == 'copropriete':
        for (id_lot,) in conn.execute("SELECT id_lot FROM copro_lots WHERE id_copro = ?", (ident,)).fetchall():
            _supprimer_lot(conn, id_lot)
        for (id_exo,) in conn.execute("SELECT id_exercice FROM copro_exercices WHERE id_copro = ?", (ident,)).fetchall():
            conn.execute("DELETE FROM copro_budget_lignes WHERE id_exercice = ?", (id_exo,))
            _supprimer_pieces(conn, 'exercice', id_exo)
        conn.execute("DELETE FROM copro_exercices WHERE id_copro = ?", (ident,))
        for (id_tr,) in conn.execute("SELECT id_travaux FROM copro_travaux WHERE id_copro = ?", (ident,)).fetchall():
            conn.execute("DELETE FROM copro_travaux_echeances WHERE id_travaux = ?", (id_tr,))
            _supprimer_pieces(conn, 'travaux', id_tr)
        conn.execute("DELETE FROM copro_travaux WHERE id_copro = ?", (ident,))
        conn.execute("DELETE FROM copro_cles WHERE id_copro = ?", (ident,))
        _supprimer_pieces(conn, 'copro', ident)
    elif entite == 'lot':
        _supprimer_lot(conn, ident)
        return
    elif entite == 'cle':
        if (_compte(conn, "SELECT COUNT(*) FROM copro_budget_lignes WHERE id_cle = ?", (ident,))
                or _compte(conn, "SELECT COUNT(*) FROM copro_appel_lignes WHERE id_cle = ?", (ident,))
                or _compte(conn, "SELECT COUNT(*) FROM copro_travaux WHERE id_cle = ?", (ident,))
                or _compte(conn, "SELECT COUNT(*) FROM copro_exercices WHERE id_cle_fonds_travaux = ?", (ident,))):
            raise CoproInvalide("Cette clé est encore utilisée (budget, travaux, fonds de travaux ou ligne d'appel) : "
                                "retirez d'abord ces usages.")
        conn.execute("DELETE FROM copro_tantiemes WHERE id_cle = ?", (ident,))
    elif entite == 'exercice':
        if _compte(conn, "SELECT COUNT(*) FROM copro_appels WHERE id_exercice = ?", (ident,)):
            raise CoproInvalide("Cet exercice porte des appels : supprimez-les d'abord.")
        conn.execute("UPDATE copro_appel_lignes SET id_exercice_regularise = NULL WHERE id_exercice_regularise = ?", (ident,))
        conn.execute("DELETE FROM copro_budget_lignes WHERE id_exercice = ?", (ident,))
        _supprimer_pieces(conn, 'exercice', ident)
    elif entite == 'travaux':
        if _compte(conn, "SELECT COUNT(*) FROM copro_appel_lignes WHERE id_travaux = ?", (ident,)):
            raise CoproInvalide("Ces travaux sont repris par des lignes d'appel : retirez d'abord ces lignes.")
        conn.execute("DELETE FROM copro_travaux_echeances WHERE id_travaux = ?", (ident,))
        _supprimer_pieces(conn, 'travaux', ident)
    elif entite == 'appel':
        _supprimer_appel(conn, ident)
        return
    elif entite == 'paiement':
        _supprimer_pieces(conn, 'paiement', ident)
    elif entite == 'releve':
        _supprimer_pieces(conn, 'releve', ident)
    conn.execute(f"DELETE FROM {table} WHERE {pk} = ?", (ident,))

def _alias(entite):
    def _creer(conn, **valeurs):
        return creer(conn, entite, **valeurs)

    def _modifier(conn, ident, **valeurs):
        return modifier(conn, entite, ident, **valeurs)

    def _supprimer(conn, ident):
        return supprimer(conn, entite, ident)

    return _creer, _modifier, _supprimer

creer_copropriete, modifier_copropriete, supprimer_copropriete = _alias('copropriete')
creer_lot, modifier_lot, supprimer_lot = _alias('lot')
creer_cle, modifier_cle, supprimer_cle = _alias('cle')
creer_exercice, modifier_exercice, supprimer_exercice = _alias('exercice')
creer_travaux, modifier_travaux, supprimer_travaux = _alias('travaux')
creer_appel, modifier_appel, supprimer_appel = _alias('appel')
creer_appel_ligne, modifier_appel_ligne, supprimer_appel_ligne = _alias('appel_ligne')
creer_paiement, modifier_paiement, supprimer_paiement = _alias('paiement')
creer_releve, modifier_releve, supprimer_releve = _alias('releve')

def definir_tantiemes(conn, id_lot, id_cle, tantiemes):
    """Documentation retirée de la version publique."""
    id_lot = _entier(id_lot, 'Lot', 1)
    id_cle = _entier(id_cle, 'Clé', 1)
    tant = _entier(tantiemes, 'Tantièmes', 0)
    lot = _copro_du_lot(conn, id_lot)
    cle = _cle_de_la_copro(conn, id_cle, lot['id_copro'], 'Tantièmes')
    if tant > cle['total_tantiemes']:
        raise CoproInvalide(f"Tantièmes ({tant}) supérieurs au total de la clé « {cle['libelle']} » ({cle['total_tantiemes']}).")
    autres = _somme_tantiemes_cle(conn, id_cle, sauf_lot=id_lot)
    if autres + tant > cle['total_tantiemes']:
        raise CoproInvalide(f"Avec les autres lots ({autres}), les tantièmes dépasseraient le total de la clé "
                            f"« {cle['libelle']} » ({cle['total_tantiemes']}).")
    conn.execute("INSERT INTO copro_tantiemes (id_lot, id_cle, tantiemes) VALUES (?, ?, ?) "
                 "ON CONFLICT (id_lot, id_cle) DO UPDATE SET tantiemes = excluded.tantiemes", (id_lot, id_cle, tant))

def retirer_tantiemes(conn, id_lot, id_cle):
    conn.execute("DELETE FROM copro_tantiemes WHERE id_lot = ? AND id_cle = ?", (id_lot, id_cle))

def definir_budget_ligne(conn, id_exercice, id_cle, montant_vote_centimes, charges_reelles_centimes=None,
                         produits_centimes=0):
    """Documentation retirée de la version publique."""
    id_exercice = _entier(id_exercice, 'Exercice', 1)
    id_cle = _entier(id_cle, 'Clé', 1)
    exo = _ligne(conn, 'copro_exercices', 'id_exercice', id_exercice)
    if exo is None:
        raise CoproInvalide(f"L'exercice n°{id_exercice} n'existe pas.")
    _cle_de_la_copro(conn, id_cle, exo['id_copro'], 'Budget')
    vote = _entier(montant_vote_centimes, 'Budget voté', 0, borne=BORNE_MONTANT)
    reel = _entier(charges_reelles_centimes, 'Charges réelles', 0, obligatoire=False, borne=BORNE_MONTANT)
    produits = _entier(produits_centimes, 'Produits', 0, defaut=0, borne=BORNE_MONTANT)
    conn.execute(
        "INSERT INTO copro_budget_lignes (id_exercice, id_cle, montant_vote_centimes, charges_reelles_centimes, "
        "produits_centimes) VALUES (?, ?, ?, ?, ?) ON CONFLICT (id_exercice, id_cle) DO UPDATE SET "
        "montant_vote_centimes = excluded.montant_vote_centimes, "
        "charges_reelles_centimes = excluded.charges_reelles_centimes, produits_centimes = excluded.produits_centimes",
        (id_exercice, id_cle, vote, reel, produits))

def retirer_budget_ligne(conn, id_exercice, id_cle):
    conn.execute("DELETE FROM copro_budget_lignes WHERE id_exercice = ? AND id_cle = ?", (id_exercice, id_cle))

def definir_echeance(conn, id_travaux, rang, date_exigibilite, fraction_num, fraction_den):
    """Documentation retirée de la version publique."""
    id_travaux = _entier(id_travaux, 'Travaux', 1)
    if _ligne(conn, 'copro_travaux', 'id_travaux', id_travaux) is None:
        raise CoproInvalide(f"Les travaux n°{id_travaux} n'existent pas.")
    rang = _entier(rang, "Rang d'échéance", 1)
    num = _entier(fraction_num, 'Numérateur de la fraction')
    den = _entier(fraction_den, 'Dénominateur de la fraction')
    if num <= 0 or den <= 0:
        raise CoproInvalide("Une fraction d'échéance doit avoir un numérateur et un dénominateur strictement positifs.")
    jour = _date(date_exigibilite, "Date d'exigibilité de l'échéance")
    autres = conn.execute("SELECT fraction_num, fraction_den FROM copro_travaux_echeances "
                          "WHERE id_travaux = ? AND rang <> ?", (id_travaux, rang)).fetchall()
    somme = sum((Fraction(a, b) for a, b in autres), Fraction(0)) + Fraction(num, den)
    if somme > 1:
        raise CoproInvalide(f"La somme des fractions de l'échéancier dépasserait 1 ({somme.numerator}/{somme.denominator}).")
    conn.execute("INSERT INTO copro_travaux_echeances (id_travaux, rang, date_exigibilite, fraction_num, fraction_den) "
                 "VALUES (?, ?, ?, ?, ?) ON CONFLICT (id_travaux, rang) DO UPDATE SET "
                 "date_exigibilite = excluded.date_exigibilite, fraction_num = excluded.fraction_num, "
                 "fraction_den = excluded.fraction_den", (id_travaux, rang, jour, num, den))

def retirer_echeance(conn, id_travaux, rang):
    if _compte(conn, "SELECT COUNT(*) FROM copro_appel_lignes WHERE id_travaux = ? AND rang_echeance = ?",
               (id_travaux, rang)):
        raise CoproInvalide("Cette échéance est reprise par une ligne d'appel : retirez d'abord cette ligne.")
    conn.execute("DELETE FROM copro_travaux_echeances WHERE id_travaux = ? AND rang = ?", (id_travaux, rang))

def _objet_existe(conn, objet, id_objet):
    table, pk = {'copro': ('copro_coproprietes', 'id_copro'), 'exercice': ('copro_exercices', 'id_exercice'),
                 'travaux': ('copro_travaux', 'id_travaux'), 'appel': ('copro_appels', 'id_appel'),
                 'paiement': ('copro_paiements', 'id_paiement'), 'releve': ('copro_releves', 'id_releve')}[objet]
    return _ligne(conn, table, pk, id_objet) is not None

def lier_piece(conn, objet, id_objet, role, id_document):
    """Documentation retirée de la version publique."""
    if objet not in OBJETS_PIECE:
        raise CoproInvalide(f"Objet de pièce « {objet} » inconnu.")
    id_objet = _entier(id_objet, 'Objet', 1)
    role = _texte(role, 'Rôle de la pièce', True)
    doc = _texte(id_document, 'Document', True)
    if not _objet_existe(conn, objet, id_objet):
        raise CoproInvalide(f"L'objet « {objet} » n°{id_objet} n'existe pas.")
    _existe_lecture(conn, 'documents', 'id_document', doc, 'Document')
    conn.execute("INSERT OR IGNORE INTO copro_pieces (objet, id_objet, role, id_document) VALUES (?, ?, ?, ?)",
                 (objet, id_objet, role, doc))

def delier_piece(conn, objet, id_objet, role, id_document):
    conn.execute("DELETE FROM copro_pieces WHERE objet = ? AND id_objet = ? AND role = ? AND id_document = ?",
                 (objet, id_objet, role, str(id_document)))

def arrondi(valeur):
    """Documentation retirée de la version publique."""
    x = Fraction(valeur)
    a = abs(x)
    n = (2 * a.numerator + a.denominator) // (2 * a.denominator)
    return -n if x < 0 else n

def quote_part_annuelle(budget, tantiemes, total):
    """Documentation retirée de la version publique."""
    return arrondi(Fraction(budget * tantiemes, total))

def provision_attendue(budget, tantiemes, total, nb_appels, rang, methode):
    """Documentation retirée de la version publique."""
    if methode == METHODE_CUMULATIVE:
        return (arrondi(Fraction(budget * tantiemes * rang, total * nb_appels))
                - arrondi(Fraction(budget * tantiemes * (rang - 1), total * nb_appels)))
    if methode == METHODE_RESTE_AU_DERNIER:
        premiere = arrondi(Fraction(budget * tantiemes, total * nb_appels))
        if rang < nb_appels:
            return premiere
        return quote_part_annuelle(budget, tantiemes, total) - (nb_appels - 1) * premiere
    raise ValueError(f"Méthode inconnue : {methode}")

def provisions_attendues(budget, tantiemes, total, nb_appels):
    """Documentation retirée de la version publique."""
    return {m: [provision_attendue(budget, tantiemes, total, nb_appels, i, m) for i in range(1, nb_appels + 1)]
            for m in METHODES}

def echeances_travaux(montant, tantiemes, total, echeances):
    """Documentation retirée de la version publique."""
    cumul = Fraction(0)
    precedent = 0
    resultat = {}
    for ech in sorted(echeances, key=lambda e: e['rang']):
        cumul += Fraction(ech['fraction_num'], ech['fraction_den'])
        courant = arrondi(montant * tantiemes * cumul / total)
        resultat[ech['rang']] = courant - precedent
        precedent = courant
    return resultat, cumul

def _vers_date(iso):
    """Documentation retirée de la version publique."""
    try:
        return datetime.strptime(str(iso), '%Y-%m-%d').date()
    except (ValueError, TypeError, OverflowError):
        return None

def date_valide(iso):
    """Documentation retirée de la version publique."""
    if not isinstance(iso, str) or not _FORME_ISO.fullmatch(iso):
        return False
    d = _vers_date(iso)
    return d is not None and ANNEE_MIN <= d.year <= ANNEE_MAX

def _ajouter_mois(iso, mois):
    d = _vers_date(iso)
    if d is None:
        return None
    try:
        total = d.year * 12 + (d.month - 1) + mois
        annee, m = divmod(total, 12)
        m += 1
        jour = min(d.day, calendar.monthrange(annee, m)[1])
        return date(annee, m, jour).isoformat()
    except (ValueError, OverflowError):
        return None

def _jour_precedent(iso):
    d = _vers_date(iso)
    try:
        return None if d is None else (d - timedelta(days=1)).isoformat()
    except OverflowError:
        return None

def _jour_suivant(iso):
    d = _vers_date(iso)
    try:
        return None if d is None else (d + timedelta(days=1)).isoformat()
    except OverflowError:
        return None

def _fr(iso):
    """Documentation retirée de la version publique."""
    if isinstance(iso, str) and _FORME_ISO.fullmatch(iso):
        return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"
    return str(iso)

def _dates_invalides(appel, exercice):
    """Documentation retirée de la version publique."""
    fautives = []
    for libelle, valeur in (("date d'exigibilité de l'appel", appel.get('date_exigibilite')),
                            ("date d'émission de l'appel", appel.get('date_emission'))):
        if valeur and not date_valide(valeur):
            fautives.append(f"{libelle} {valeur}")
    if exercice is not None:
        for libelle, cle in (("début de l'exercice", 'date_debut'), ("fin de l'exercice", 'date_fin'),
                             ("AG du budget", 'date_ag_budget')):
            valeur = exercice.get(cle)
            if valeur and not date_valide(valeur):
                fautives.append(f"{libelle} {valeur}")
    return fautives

def _motif_voisin_absent(exercice, exercices, sens):
    """Documentation retirée de la version publique."""
    if sens < 0:
        avant = [e for e in exercices if e['date_fin'] < exercice['date_debut'] and e['id_copro'] == exercice['id_copro']]
        if not avant:
            return "exercice précédent non saisi"
        attendu = _jour_precedent(exercice['date_debut'])
        if max(avant, key=lambda e: e['date_fin'])['date_fin'] == attendu:
            return None
        return f"exercice précédent saisi, mais non contigu : sa fin doit être le {_fr(attendu)}"
    apres = [e for e in exercices if e['date_debut'] > exercice['date_fin'] and e['id_copro'] == exercice['id_copro']]
    if not apres:
        return "exercice suivant non saisi"
    attendu = _jour_suivant(exercice['date_fin'])
    if min(apres, key=lambda e: e['date_debut'])['date_debut'] == attendu:
        return None
    return f"exercice suivant saisi, mais non contigu : son début doit être le {_fr(attendu)}"

def _exercice_precedent(exercice, exercices):
    """Documentation retirée de la version publique."""
    avant = [e for e in exercices if e['date_fin'] < exercice['date_debut'] and e['id_copro'] == exercice['id_copro']]
    if not avant:
        return None
    precedent = max(avant, key=lambda e: e['date_fin'])
    return precedent if precedent['date_fin'] == _jour_precedent(exercice['date_debut']) else None

def _exercice_suivant(exercice, exercices):
    """Documentation retirée de la version publique."""
    apres = [e for e in exercices if e['date_debut'] > exercice['date_fin'] and e['id_copro'] == exercice['id_copro']]
    if not apres:
        return None
    suivant = min(apres, key=lambda e: e['date_debut'])
    return suivant if suivant['date_debut'] == _jour_suivant(exercice['date_fin']) else None

def exercice_imputation_regularisation(ligne, date_exigibilite, exercices, id_copro=None, id_exercice_appel=None):
    """Documentation retirée de la version publique."""
    voulu = ligne.get('id_exercice_regularise')
    if voulu is not None:
        return voulu
    memes = [e for e in exercices if id_copro is None or e['id_copro'] == id_copro]
    reference = next((e for e in memes if e['id_exercice'] == id_exercice_appel), None) if id_exercice_appel is not None else None
    if reference is None and date_valide(date_exigibilite):
        reference = next((e for e in memes if e['date_debut'] <= date_exigibilite <= e['date_fin']), None)
    if reference is None:
        return None
    veille = _jour_precedent(reference['date_debut'])
    return next((e['id_exercice'] for e in memes if veille is not None and e['date_fin'] == veille), None)

def periode_propriete(lot, exercice):
    """Documentation retirée de la version publique."""
    if exercice is None:
        return 'pleine'
    debut, fin = lot.get('date_debut_propriete'), lot.get('date_fin_propriete')
    if (fin and fin < exercice['date_debut']) or (debut and debut > exercice['date_fin']):
        return 'hors'
    if (debut and exercice['date_debut'] < debut <= exercice['date_fin']) \
            or (fin and exercice['date_debut'] <= fin < exercice['date_fin']):
        return 'mutation'
    return 'pleine'

def _alerte(code, message, objet=None, id_objet=None, **extra):
    a = {'code': code, 'message': message, 'objet': objet, 'id_objet': id_objet}
    a.update(extra)
    return a

def _somme(valeurs):
    return sum(valeurs, 0)

def _eur(centimes):
    """Documentation retirée de la version publique."""
    signe = '−' if centimes < 0 else ''
    c = abs(centimes)
    entier = f"{c // 100:,}".replace(',', ' ')
    return f"{signe}{entier},{c % 100:02d} €"

def _nb_appels_art43(exercice, appels_lot):
    """Documentation retirée de la version publique."""
    ag = exercice.get('date_ag_budget')
    if not ag:
        return 0
    rangs = [a['rang'] for a in appels_lot if a.get('id_exercice') == exercice['id_exercice']
             and a.get('rang') is not None and a['rang'] <= 2 and a['date_exigibilite'] < ag]
    return max(rangs) if rangs else 0

def _rangs_texte(rangs):
    """Documentation retirée de la version publique."""
    return ("rang " if len(rangs) == 1 else "rangs ") + ', '.join(str(r) for r in rangs)

def _rangs_manquants_avant_vote(exercice, appels_lot):
    """Documentation retirée de la version publique."""
    ag = exercice.get('date_ag_budget')
    if not ag or ag <= exercice['date_debut']:
        return []
    de_l_exercice = [a for a in appels_lot if a.get('id_exercice') == exercice['id_exercice'] and a.get('rang') is not None]
    apres = [a['rang'] for a in de_l_exercice if a['date_exigibilite'] >= ag]
    if not apres:
        return []
    saisis = {a['rang'] for a in de_l_exercice}
    return [i for i in range(1, min(apres)) if i not in saisis]

def provision_apres_art43(budget_vote, budget_precedent, tantiemes, total, nb_appels, nb_art43, rang, methode):
    """Documentation retirée de la version publique."""
    qa = quote_part_annuelle(budget_vote, tantiemes, total)
    deja = sum(provision_attendue(budget_precedent, tantiemes, total, 4, i, methode) for i in range(1, nb_art43 + 1))
    reste, restants, j = qa - deja, nb_appels - nb_art43, rang - nb_art43
    if methode == METHODE_CUMULATIVE:
        return arrondi(Fraction(reste * j, restants)) - arrondi(Fraction(reste * (j - 1), restants))
    premiere = arrondi(Fraction(reste, restants))
    return premiere if j < restants else reste - (restants - 1) * premiere

def _base_budget(exercice, exercices, rang, date_exigibilite=None, appels_lot=()):
    """Documentation retirée de la version publique."""
    if exercice is None:
        return {'mode': 'manquante', 'budget': None, 'n': None, 'raison': "appel non rattaché à un exercice", 'alerte': None}
    if rang is None:
        return {'mode': 'manquante', 'budget': None, 'n': None, 'raison': "rang de l'appel non renseigné", 'alerte': None}
    ag = exercice.get('date_ag_budget')
    avant_le_vote = (exercice['statut_budget'] == 'vote' and bool(ag) and date_exigibilite is not None
                     and date_exigibilite < ag)
    if exercice['statut_budget'] == 'vote' and not avant_le_vote:
        if not exercice.get('budget'):
            return {'mode': 'manquante', 'budget': None, 'n': None, 'raison': "budget voté non saisi", 'alerte': None}
        if rang > exercice['nb_appels']:
            return {'mode': 'manquante', 'budget': None, 'n': None, 'alerte': None,
                    'raison': f"rang {rang} supérieur au nombre d'appels de l'exercice ({exercice['nb_appels']})"}
        autorise = bool(exercice.get('autorisation_art43'))
        if ag and not autorise and ag > exercice['date_debut']:

            rangs_apres = sorted({a['rang'] for a in appels_lot if a.get('id_exercice') == exercice['id_exercice']
                                  and a.get('rang') is not None and a['date_exigibilite'] >= ag})
            if rang in rangs_apres:

                premier = rangs_apres[0]
                return {'mode': 'emis', 'budget': exercice['budget'], 'n': exercice['nb_appels'],
                        'k': exercice['nb_appels'] - premier + 1, 'j': rang - premier + 1, 'raison': None, 'alerte': None}
        manquants = _rangs_manquants_avant_vote(exercice, appels_lot) if (ag and autorise) else []
        if manquants:
            return {'mode': 'manquante', 'budget': None, 'n': None, 'alerte': None,
                    'raison': f"{_rangs_texte(manquants)} manquant : provisions peut-être appelées avant le vote, le reste du "
                              f"budget voté est inconnu ; saisissez-le ou, s'il n'a pas été émis, renumérotez les appels et "
                              f"réduisez le nombre d'appels de l'exercice"}
        m = _nb_appels_art43(exercice, appels_lot) if ag else 0
        if m == 0:
            return {'mode': 'vote', 'budget': exercice['budget'], 'n': exercice['nb_appels'], 'raison': None, 'alerte': None}
        if rang <= m:
            return {'mode': 'manquante', 'budget': None, 'n': None, 'alerte': None,
                    'raison': f"l'appel de rang {rang} est exigible après le vote alors que {m} provision(s) l'ont précédé"}
        precedent = _exercice_precedent(exercice, exercices) if exercices else None
        if not exercice.get('autorisation_art43') or precedent is None or not precedent.get('budget'):
            motif = (_motif_voisin_absent(exercice, exercices, -1) if precedent is None else None) or "autorisation art. 43 non saisie"
            return {'mode': 'manquante', 'budget': None, 'n': None, 'alerte': 'appel_sans_budget_vote',
                    'raison': f"provisions appelées avant le vote du budget sans base retrouvée ({motif}) : le reste à répartir "
                              f"est inconnu"}
        return {'mode': 'reste', 'budget': exercice['budget'], 'budget_precedent': precedent['budget'],
                'n': exercice['nb_appels'], 'm': m, 'raison': None, 'alerte': None}

    if rang >= 3:
        return {'mode': 'sans_base', 'budget': {}, 'n': None, 'raison': None, 'alerte': 'appel_sans_budget_vote'}
    if not exercice.get('autorisation_art43'):
        return {'mode': 'manquante', 'budget': None, 'n': None, 'alerte': 'appel_sans_budget_vote',
                'raison': "autorisation art. 43 non saisie" if avant_le_vote
                else "budget non voté et autorisation art. 43 non saisie"}
    precedent = _exercice_precedent(exercice, exercices) if exercices else None
    if precedent is None or not precedent.get('budget'):
        motif = (_motif_voisin_absent(exercice, exercices, -1) if precedent is None else None) \
            or "budget de l'exercice précédent non saisi"
        return {'mode': 'manquante', 'budget': None, 'n': None, 'alerte': 'appel_sans_budget_vote', 'raison': motif}
    return {'mode': 'art43', 'budget': precedent['budget'], 'n': 4, 'raison': None, 'alerte': None}

def _cle_fonds_travaux(exercice, cles):
    """Documentation retirée de la version publique."""
    if exercice.get('id_cle_fonds_travaux') is not None:
        return cles.get(exercice['id_cle_fonds_travaux'])
    generales = [c for c in cles.values() if c['type'] == 'generale']
    return generales[0] if len(generales) == 1 else None

def _controle(kind, **champs):
    base = {'kind': kind, 'id_cle': None, 'id_travaux': None, 'libelle': '', 'recu': 0, 'attendu': None,
            'statut_ligne': None, 'raison': None, 'mention': None, 'nature_ecart': None, 'degrade': False,
            'annuel': None, 'doublon': False, 'libelle_ecart': None}
    base.update(champs)
    return base

def _rangs_saisis(appels_lot, id_exercice):
    return {a['rang'] for a in appels_lot if a.get('id_exercice') == id_exercice and a.get('rang') is not None}

def _rangs_complets(appels_lot, id_exercice, nb_appels):
    rangs = _rangs_saisis(appels_lot, id_exercice)
    return all(i in rangs for i in range(1, nb_appels + 1))

def rangs_manquants(appels_lot, id_exercice, nb_appels):
    """Documentation retirée de la version publique."""
    rangs = _rangs_saisis(appels_lot, id_exercice)
    return [i for i in range(1, nb_appels + 1) if i not in rangs]

def _appels_meme_rang_avant(appel, appels_lot):
    """Documentation retirée de la version publique."""
    if appel.get('id_exercice') is None or appel.get('rang') is None:
        return []
    cle = (appel['date_exigibilite'], appel['id_appel'])
    return [a for a in appels_lot if a['id_appel'] != appel['id_appel'] and a.get('id_exercice') == appel['id_exercice']
            and a.get('rang') == appel['rang'] and (a['date_exigibilite'], a['id_appel']) < cle]

def _rang_echeance(ligne, date_exigibilite, travaux_votes):
    """Documentation retirée de la version publique."""
    rang_e = ligne.get('rang_echeance')
    if rang_e is None and travaux_votes is not None:
        memes = [e for e in travaux_votes.get('echeances') or [] if e['date_exigibilite'] == date_exigibilite]
        rang_e = memes[0]['rang'] if len(memes) == 1 else None
    return rang_e

def _resultat_date_invalide(appel, rang, fautives, lignes):
    """Documentation retirée de la version publique."""
    raison = f"{RAISON_DATE_INVALIDE} : {' ; '.join(fautives)}"
    total = _somme(l['montant_centimes'] for l in lignes)
    return {
        'id_appel': appel['id_appel'], 'id_exercice': appel.get('id_exercice'), 'rang': rang,
        'date_exigibilite': appel['date_exigibilite'], 'date_emission': appel.get('date_emission'),
        'statut': BASE_MANQUANTE, 'decision': None, 'methode': None, 'methodes_conformes': [],
        'nature_ecart': None, 'libelle': None, 'periode_propriete': 'pleine', 'raisons_base_manquante': [raison],
        'doublon': False, 'recu_centimes': None, 'attendu_centimes': None, 'ecart_centimes': None,
        'ecart_provisionnel_centimes': None, 'ecart_definitif_centimes': None, 'ecart_definitif_defaveur_centimes': 0,
        'ecart_definitif_faveur_centimes': 0, 'attendu_total_centimes': None,
        'total_annonce_centimes': appel['total_annonce_centimes'], 'total_lignes_centimes': total,
        'nb_lignes_recalculees': 0, 'lignes': [],
        'alertes': [_alerte('date_invalide', f"Appel {_rang_texte(rang)} : {raison}.", 'appel', appel['id_appel'])],
    }

def controler_appel(appel, lot, exercice, exercices, cles, tantiemes, travaux, appels_lot=()):
    """Documentation retirée de la version publique."""
    lignes = list(appel.get('lignes') or [])
    id_appel = appel['id_appel']
    rang = appel.get('rang')
    fautives = _dates_invalides(appel, exercice)
    if fautives:
        return _resultat_date_invalide(appel, rang, fautives, lignes)
    controles, alertes = [], []
    periode = periode_propriete(lot, exercice)
    base = _base_budget(exercice, exercices, rang, appel['date_exigibilite'], appels_lot) if (exercice is not None or any(
        l['nature'] == 'budget' for l in lignes)) else None
    hors = periode == 'hors'

    nature_budget = NATURE_DEFINITIF if hors else NATURE_PROVISIONNEL

    avant = _appels_meme_rang_avant(appel, appels_lot)
    lignes_avant = [l for a in avant for l in a.get('lignes', ())]
    if exercice is not None and not (exercice['date_debut'] <= appel['date_exigibilite'] <= exercice['date_fin']):
        alertes.append(_alerte('exigibilite_hors_exercice',
                               f"Appel {_rang_texte(rang)} : exigible le {appel['date_exigibilite']}, hors des dates de l'exercice "
                               f"du {exercice['date_debut']} au {exercice['date_fin']} auquel il est rattaché.",
                               'appel', id_appel))

    recues_budget = {}
    for l in lignes:
        if l['nature'] == 'budget':
            recues_budget.setdefault(l.get('id_cle'), []).append(l)
    if base is not None and (recues_budget or base['mode'] in ('vote', 'art43', 'reste', 'emis')):
        if base['mode'] in ('vote', 'art43', 'reste', 'emis'):
            cles_a_voir = set(base['budget']) | set(recues_budget)
        else:
            cles_a_voir = set(recues_budget)
        for k in sorted(cles_a_voir, key=lambda x: (x is None, x)):
            recu = _somme(l['montant_centimes'] for l in recues_budget.get(k, []))
            a_une_ligne = k in recues_budget
            cle = cles.get(k)
            libelle = cle['libelle'] if cle else (f"clé {k}" if k is not None else "clé non renseignée")
            ctl = _controle('budget', id_cle=k, libelle=libelle, recu=recu, nature_ecart=nature_budget)
            deja_appelee = bool(avant) and any(l['nature'] == 'budget' and l.get('id_cle') == k for l in lignes_avant)
            if base['mode'] == 'manquante':
                ctl.update(statut_ligne=BASE_MANQUANTE, raison=base['raison'])
            elif base['mode'] == 'sans_base':
                ctl.update(attendu={m: 0 for m in METHODES}, raison=LIBELLE_SANS_BASE_VOTEE)
            elif k is None:
                ctl.update(statut_ligne=BASE_MANQUANTE, raison="ligne de budget sans clé de répartition")
            elif k not in base['budget']:
                if not a_une_ligne:
                    continue
                ctl.update(statut_ligne=BASE_MANQUANTE, raison=f"budget non saisi pour la clé « {libelle} »")
            elif tantiemes.get(k) is None:
                ctl.update(statut_ligne=BASE_MANQUANTE, raison=f"tantièmes du lot absents sur la clé « {libelle} »")
            elif cle is None:
                ctl.update(statut_ligne=BASE_MANQUANTE, raison=f"total de la clé {k} inconnu")
            else:
                montant = base['budget'][k]['montant_vote_centimes']
                t, total = (0, 1) if hors else (tantiemes[k], cle['total_tantiemes'])
                if base['mode'] == 'emis':
                    ctl['attendu'] = {m: provision_apres_art43(montant, 0, t, total, base['k'], 0, base['j'], m) for m in METHODES}
                    ctl['mention'] = (f"budget voté tardivement, sans autorisation art. 43 : réparti sur les {base['k']} appel(s) "
                                      f"restant à émettre après le vote")
                elif base['mode'] == 'reste':
                    prec = base['budget_precedent'].get(k)
                    montant_prec = prec['montant_vote_centimes'] if prec else 0
                    ctl['attendu'] = {m: provision_apres_art43(montant, montant_prec, t, total, base['n'], base['m'], rang, m)
                                      for m in METHODES}
                    ctl['mention'] = "reste du budget voté tardivement, après les provisions de l'article 43"
                else:
                    attendus = provisions_attendues(montant, t, total, base['n'])
                    ctl['attendu'] = {m: attendus[m][rang - 1] for m in METHODES}
                if avant and (not a_une_ligne or deja_appelee):
                    ctl['attendu'] = {m: 0 for m in METHODES}
                if not a_une_ligne and not any(ctl['attendu'].values()):
                    continue
                if base['mode'] in ('vote', 'reste'):
                    ctl['annuel'] = {'qa': quote_part_annuelle(montant, t, total),
                                     'recu': _somme(
                                         l['montant_centimes'] for a in appels_lot
                                         if a.get('id_exercice') == exercice['id_exercice']
                                         for l in a.get('lignes', ())
                                         if l['nature'] == 'budget' and l.get('id_cle') == k)}
            if ctl['statut_ligne'] is None and ctl['attendu'] is not None and base['mode'] == 'art43':
                ctl['mention'] = "provision sur le budget de l'exercice précédent (décret 67-223 art. 43)"
            if a_une_ligne and deja_appelee:
                ctl.update(doublon=True, mention=MENTION_DOUBLON)
            controles.append(ctl)
        if base['mode'] == 'sans_base' or (base['alerte'] and recues_budget):
            alertes.append(_alerte('appel_sans_budget_vote',
                                   f"Appel {_rang_texte(rang)} : budget non voté — {base['raison'] or LIBELLE_SANS_BASE_VOTEE}.",
                                   'appel', id_appel))

    lignes_ft = [l for l in lignes if l['nature'] == 'fonds_travaux']
    ft_annuel = exercice.get('fonds_travaux_annuel_centimes') if exercice is not None else None
    if lignes_ft or (ft_annuel is not None and ft_annuel > 0 and exercice is not None and rang is not None):
        recu_ft = _somme(l['montant_centimes'] for l in lignes_ft)
        ctl = _controle('fonds_travaux', libelle='Fonds de travaux', recu=recu_ft, nature_ecart=NATURE_DEFINITIF)
        cle_ft = _cle_fonds_travaux(exercice, cles) if exercice is not None else None
        ag_ft = exercice.get('date_ag_budget') if exercice is not None else None
        vote_ft = exercice is not None and exercice['statut_budget'] == 'vote' and bool(ag_ft)
        avant_le_vote_ft = vote_ft and appel['date_exigibilite'] < ag_ft
        if exercice is None or rang is None:
            ctl.update(statut_ligne=BASE_MANQUANTE, raison="appel sans exercice ni rang : fonds de travaux non calculable")
        elif ft_annuel is None:
            ctl.update(statut_ligne=BASE_MANQUANTE, raison="fonds de travaux annuel non saisi")
        elif cle_ft is None:
            ctl.update(statut_ligne=BASE_MANQUANTE, raison="clé du fonds de travaux indéterminée")
        elif tantiemes.get(cle_ft['id_cle']) is None:
            ctl.update(statut_ligne=BASE_MANQUANTE,
                       raison=f"tantièmes du lot absents sur la clé « {cle_ft['libelle']} »")
        elif rang > exercice['nb_appels']:
            ctl.update(statut_ligne=BASE_MANQUANTE, raison=f"rang {rang} supérieur au nombre d'appels de l'exercice")
        elif avant_le_vote_ft:

            precedent_ft = _exercice_precedent(exercice, exercices) if exercices else None
            ft_prec = precedent_ft.get('fonds_travaux_annuel_centimes') if precedent_ft else None
            if precedent_ft is None:
                ctl.update(statut_ligne=BASE_MANQUANTE, raison=f"fonds de travaux avant le vote : "
                                                               f"{_motif_voisin_absent(exercice, exercices, -1) or 'exercice précédent non saisi'}")
            elif ft_prec is None:
                ctl.update(statut_ligne=BASE_MANQUANTE,
                           raison="fonds de travaux avant le vote : fonds de travaux de l'exercice précédent non saisi")
            elif rang > precedent_ft['nb_appels']:
                ctl.update(statut_ligne=BASE_MANQUANTE,
                           raison=f"fonds de travaux avant le vote : rang {rang} supérieur au nombre d'appels de l'exercice "
                                  f"précédent ({precedent_ft['nb_appels']})")
            elif cle_ft['type'] == 'speciale':
                ctl.update(attendu={m: recu_ft for m in METHODES}, statut_ligne=A_VERIFIER, degrade=True,
                           mention=MENTION_FT_SPECIALE)
            else:
                ctl['id_cle'] = cle_ft['id_cle']
                t, total = (0, 1) if hors else (tantiemes[cle_ft['id_cle']], cle_ft['total_tantiemes'])
                attendu_prec = provision_attendue(ft_prec, t, total, precedent_ft['nb_appels'], rang, METHODE_CUMULATIVE)
                ctl['attendu'] = {m: attendu_prec for m in METHODES}
                if recu_ft == attendu_prec:
                    ctl.update(statut_ligne=A_VERIFIER, degrade=True, mention=MENTION_FT_REPRISE)
                    if lignes_ft:
                        alertes.append(_alerte('fonds_travaux_avant_vote',
                                               f"Appel {_rang_texte(rang)} : {MENTION_FT_AVANT_VOTE}.", 'appel', id_appel))
                else:
                    ctl.update(libelle_ecart=LIBELLE_FT_SANS_BASE, mention=LIBELLE_FT_SANS_BASE)
        else:
            ctl['id_cle'] = cle_ft['id_cle']
            t, total = (0, 1) if hors else (tantiemes[cle_ft['id_cle']], cle_ft['total_tantiemes'])
            att = provisions_attendues(ft_annuel, t, total, exercice['nb_appels'])
            ctl['attendu'] = {m: att[m][rang - 1] for m in METHODES}
            ctl['annuel'] = {'qa': quote_part_annuelle(ft_annuel, t, total),
                             'recu': _somme(l['montant_centimes'] for a in appels_lot
                                            if a.get('id_exercice') == exercice['id_exercice']
                                            for l in a.get('lignes', ()) if l['nature'] == 'fonds_travaux')}
            if vote_ft:

                manquants_ft = _rangs_manquants_avant_vote(exercice, appels_lot) if exercice.get('autorisation_art43') else []
                rangs_ft_avant = sorted({a['rang'] for a in appels_lot if a.get('id_exercice') == exercice['id_exercice']
                                         and a.get('rang') is not None and a['date_exigibilite'] < ag_ft
                                         and any(l['nature'] == 'fonds_travaux' for l in a.get('lignes', ()))})
                m_ft = 0 if manquants_ft else len(rangs_ft_avant)
                precedent_ft = _exercice_precedent(exercice, exercices) if exercices else None
                ft_prec = precedent_ft.get('fonds_travaux_annuel_centimes') if precedent_ft else None
                if manquants_ft:
                    ctl.update(statut_ligne=BASE_MANQUANTE, attendu=None, annuel=None,
                               raison=f"{_rangs_texte(manquants_ft)} manquant : le reste du fonds de travaux voté est inconnu")
                elif m_ft and rang <= rangs_ft_avant[-1]:
                    ctl.update(statut_ligne=BASE_MANQUANTE, attendu=None, annuel=None,
                               raison=f"l'appel de rang {rang} est exigible après le vote alors que {m_ft} cotisation(s) l'ont précédé")
                elif m_ft and ft_prec is None:
                    ctl.update(statut_ligne=BASE_MANQUANTE, attendu=None, annuel=None,
                               raison="fonds de travaux de l'exercice précédent non saisi : le reste à répartir est inconnu")
                elif m_ft:
                    ctl['attendu'] = {m: provision_apres_art43(ft_annuel, ft_prec, t, total, exercice['nb_appels'], m_ft, rang, m)
                                      for m in METHODES}
                    ctl['mention'] = "reste du fonds de travaux voté tardivement, après les cotisations appelées avant le vote"
            if ctl['attendu'] is not None and cle_ft['type'] == 'speciale':
                ctl.update(statut_ligne=A_VERIFIER, degrade=True, mention=MENTION_FT_SPECIALE)
            ft_deja = any(l['nature'] == 'fonds_travaux' for l in lignes_avant)
            if avant and ctl['attendu'] is not None and ctl['statut_ligne'] is None and (not lignes_ft or ft_deja):
                ctl['attendu'] = {m: 0 for m in METHODES}
            if lignes_ft and ft_deja:
                ctl.update(doublon=True, mention=MENTION_DOUBLON)
        if avant_le_vote_ft and not lignes_ft:
            pass
        elif not (ctl['statut_ligne'] is None and not lignes_ft and not any(ctl['attendu'].values())):
            controles.append(ctl)

    echeances_deja = set()
    for a in appels_lot:
        if a['id_appel'] == id_appel or (a['date_exigibilite'], a['id_appel']) >= (appel['date_exigibilite'], id_appel):
            continue
        for l2 in a.get('lignes', ()):
            if l2['nature'] == 'travaux' and l2.get('id_travaux') is not None:
                r2 = _rang_echeance(l2, a['date_exigibilite'], travaux.get(l2['id_travaux']))
                if r2 is not None:
                    echeances_deja.add((l2['id_travaux'], r2))
    for l in lignes:
        if l['nature'] != 'travaux':
            continue
        ctl = _controle('travaux', id_travaux=l.get('id_travaux'), libelle=l.get('libelle') or '',
                        recu=l['montant_centimes'], nature_ecart=NATURE_DEFINITIF)
        if not (l.get('libelle') or '').strip():
            alertes.append(_alerte('avis_sans_objet', "Ligne de travaux sans libellé : l'avis d'appel doit en indiquer "
                                   "l'objet (décret 67-223 art. 35-2).", 'appel', id_appel))
        tr = travaux.get(l.get('id_travaux')) if l.get('id_travaux') is not None else None
        if tr is None:
            ctl.update(statut_ligne=A_VERIFIER, degrade=True, raison="travaux sans vote d'assemblée retrouvé")
            alertes.append(_alerte('appel_travaux_sans_vote', "Appel de travaux sans vote d'assemblée générale saisi.",
                                   'appel', id_appel))
        else:
            ctl['libelle'] = ctl['libelle'] or tr.get('objet', '')
            echeances = tr.get('echeances') or []
            rang_e = l.get('rang_echeance')
            if rang_e is None:
                memes = [e for e in echeances if e['date_exigibilite'] == appel['date_exigibilite']]
                rang_e = memes[0]['rang'] if len(memes) == 1 else None
            cle_tr = cles.get(tr['id_cle'])
            if rang_e is not None and (l['id_travaux'], rang_e) in echeances_deja:
                ctl.update(doublon=True, mention=MENTION_DOUBLON)
            if rang_e is None or rang_e not in {e['rang'] for e in echeances}:
                ctl.update(statut_ligne=BASE_MANQUANTE, raison="échéance de travaux introuvable dans l'échéancier voté")
            elif cle_tr is None or tantiemes.get(tr['id_cle']) is None:
                ctl.update(statut_ligne=BASE_MANQUANTE, raison="tantièmes du lot absents sur la clé des travaux")
            else:
                t, total = (0, 1) if hors else (tantiemes[tr['id_cle']], cle_tr['total_tantiemes'])
                parts, _cumul = echeances_travaux(tr['montant_vote_centimes'], t, total, echeances)
                valeur = 0 if ctl['doublon'] else parts[rang_e]
                ctl['attendu'] = {m: valeur for m in METHODES}
        controles.append(ctl)

    for l in lignes:
        if l['nature'] in NATURES_REPRISES:
            ctl = _controle('reprise', libelle=l.get('libelle') or l['nature'], recu=l['montant_centimes'],
                            attendu={m: l['montant_centimes'] for m in METHODES}, statut_ligne=A_VERIFIER,
                            degrade=True, raison='ligne non recalculable : reprise telle quelle')
            ctl['nature'] = l['nature']
            controles.append(ctl)
            alertes.append(_alerte('ligne_non_recalculable',
                                   f"Ligne « {ctl['libelle']} » ({l['nature']}) reprise telle quelle, à vérifier sur pièce.",
                                   'appel', id_appel, nature_ligne=l['nature']))
            if l['nature'] == 'consommation':
                ctl['mention'] = "consommation individualisée : relevé de compteur attendu"
        elif l['nature'] == 'regularisation':
            ctl = _controle('regularisation_reprise', libelle=l.get('libelle') or 'Régularisation',
                            recu=l['montant_centimes'], attendu={m: l['montant_centimes'] for m in METHODES},
                            statut_ligne=A_VERIFIER, degrade=False,
                            raison="vérifiée par le contrôle de la régularisation de l'exercice")
            if exercice_imputation_regularisation(l, appel['date_exigibilite'], exercices, None, appel.get('id_exercice')) is None:

                ctl.update(statut_ligne=BASE_MANQUANTE, raison="exercice régularisé non saisi")
                alertes.append(_alerte('exercice_regularise_non_saisi',
                                       f"Appel {_rang_texte(rang)} : la ligne de régularisation « {ctl['libelle']} » n'a pas "
                                       f"d'exercice régularisé saisi (l'exercice qui finit la veille du début de l'exercice de "
                                       f"l'appel est absent) : saisissez-le ou désignez l'exercice sur la ligne.",
                                       'appel', id_appel))
            controles.append(ctl)

    total_lignes = _somme(l['montant_centimes'] for l in lignes)
    if total_lignes != appel['total_annonce_centimes']:
        alertes.append(_alerte('total_imprime_incoherent',
                               f"Total annoncé {_eur(appel['total_annonce_centimes'])} ≠ somme des lignes "
                               f"{_eur(total_lignes)}.", 'appel', id_appel))
    doublons = [c for c in controles if c['doublon']]
    if doublons:
        noms = ', '.join(sorted({c['libelle'] or c['kind'] for c in doublons}))
        alertes.append(_alerte('appel_en_double',
                               f"Appel {_rang_texte(rang)} : {noms} déjà appelé(e) par un appel saisi plus tôt : "
                               f"le second est un doublon, son attendu est nul.", 'appel', id_appel))

    calculables = [c for c in controles if c['kind'] in NATURES_RECALCULEES and c['statut_ligne'] is None]

    manquants = [c for c in controles if c['statut_ligne'] == BASE_MANQUANTE and c['kind'] != 'regularisation_reprise']
    a_verifier = [c for c in controles if c['statut_ligne'] == A_VERIFIER and c['degrade']]
    methode, methodes_conformes = None, []
    raisons_bm = [c['raison'] for c in manquants]
    if not lignes:
        raisons_bm.append("aucune ligne saisie pour cet appel")
    ecart = ecart_prov = ecart_def = attendu_calcule = None
    ecart_def_defaveur = ecart_def_faveur = 0
    libelle_statut = None
    decision = None

    rangs_ok = exercice is not None and _rangs_complets(appels_lot, exercice['id_exercice'], exercice['nb_appels'])
    for c in calculables:
        c['ecart_par_methode'] = {m: c['recu'] - c['attendu'][m] for m in METHODES}
        if c.get('annuel') is not None and rangs_ok:
            c['annuel_ecart'] = c['annuel']['recu'] - c['annuel']['qa']

    if raisons_bm:
        statut = BASE_MANQUANTE
    else:
        conformes = [m for m in METHODES if all(c['ecart_par_methode'][m] == 0 for c in calculables)]
        if conformes:
            methode, methodes_conformes = conformes[0], conformes
            statut = CONFORME
        else:
            methode = min(METHODES, key=lambda m: (_somme(abs(c['ecart_par_methode'][m]) for c in calculables),
                                                   METHODES.index(m)))
            ecarts_abs = _somme(abs(c['ecart_par_methode'][methode]) for c in calculables)
            nb_recalc = len(calculables)
            annuel_ok = all(abs(c['annuel_ecart']) <= exercice['nb_appels'] for c in calculables if 'annuel_ecart' in c)
            statut = ARRONDI if (ecarts_abs <= nb_recalc and annuel_ok) else ECART
            if statut == ARRONDI and any(c['doublon'] and c['recu'] != 0 for c in calculables):
                statut = ECART
        if base is not None and base['mode'] == 'sans_base' and any(
                c['kind'] == 'budget' and c['recu'] != 0 for c in calculables):
            statut = ECART
            libelle_statut = LIBELLE_SANS_BASE_VOTEE
        if statut == ECART and libelle_statut is None and any(
                c['libelle_ecart'] and c['ecart_par_methode'][methode or METHODES[0]] != 0 for c in calculables):
            libelle_statut = LIBELLE_FT_SANS_BASE
        if hors and statut == ECART and libelle_statut is None:
            libelle_statut = "hors période de propriété : aucune régularisation ne reviendra à la SCI"

        decision = statut if calculables else None
        if not calculables or (statut in (CONFORME, ARRONDI) and a_verifier):
            statut = A_VERIFIER
        if periode == 'mutation':
            alertes.append(_alerte('imputation_mutation',
                                   "Le lot change de propriétaire pendant l'exercice : imputation des appels à faire "
                                   "confirmer (décret 67-223 art. 6-2).", 'appel', id_appel))
            if statut in (CONFORME, ARRONDI, ECART):
                statut = A_VERIFIER
        m = methode or METHODES[0]
        ecart = _somme(c['ecart_par_methode'][m] for c in calculables)
        ecart_prov = _somme(c['ecart_par_methode'][m] for c in calculables if c['nature_ecart'] == NATURE_PROVISIONNEL)
        ecart_def = _somme(c['ecart_par_methode'][m] for c in calculables if c['nature_ecart'] == NATURE_DEFINITIF)

        ecarts_def_lignes = [c['ecart_par_methode'][m] for c in calculables if c['nature_ecart'] == NATURE_DEFINITIF]
        ecart_def_defaveur = _somme(e for e in ecarts_def_lignes if e > 0)
        ecart_def_faveur = -_somme(e for e in ecarts_def_lignes if e < 0)
        attendu_calcule = _somme(c['attendu'][m] for c in calculables) + _somme(
            c['recu'] for c in controles if c['kind'] in ('reprise', 'regularisation_reprise')
            or (c['statut_ligne'] == A_VERIFIER and c['kind'] in NATURES_RECALCULEES))
    if statut == BASE_MANQUANTE and periode == 'mutation':
        alertes.append(_alerte('imputation_mutation',
                               "Le lot change de propriétaire pendant l'exercice : imputation des appels à faire "
                               "confirmer (décret 67-223 art. 6-2).", 'appel', id_appel))
    nature_ecart = None
    if ecart_def or ecart_def_defaveur or ecart_def_faveur:
        nature_ecart = NATURE_DEFINITIF
    elif ecart_prov:
        nature_ecart = NATURE_PROVISIONNEL
    if statut == ECART and nature_ecart == NATURE_DEFINITIF and not ecart:

        alertes.append(_alerte('ecart_appel',
                               f"Appel {_rang_texte(rang)} : écarts de sens contraire, {_eur(ecart_def_defaveur)} en défaveur "
                               f"et {_eur(ecart_def_faveur)} en faveur de la SCI, à faire justifier.",
                               'appel', id_appel, nature=nature_ecart))
    elif statut == ECART:
        sens = 'en défaveur' if ecart > 0 else 'en faveur'
        if nature_ecart == NATURE_PROVISIONNEL:

            alertes.append(_alerte('ecart_appel',
                                   f"Appel {_rang_texte(rang)} : écart de provision de {_eur(ecart)} ({sens} de la SCI)"
                                   + (f", {libelle_statut}" if libelle_statut else "") + f", {MENTION_PROVISIONNEL}.",
                                   'appel', id_appel, nature=nature_ecart))
        else:
            alertes.append(_alerte('ecart_appel',
                                   f"Appel {_rang_texte(rang)} : écart de {_eur(ecart)} ({sens} de la SCI), à faire justifier"
                                   + (f" — {libelle_statut}" if libelle_statut else "") + ".",
                                   'appel', id_appel, nature=nature_ecart))

    statut_lignes = decision if (statut == A_VERIFIER and periode != 'mutation' and decision) else statut
    detail = []
    for c in controles:
        m = methode or METHODES[0]
        att = None if c['attendu'] is None else c['attendu'][m]
        ec = None if att is None or c['statut_ligne'] in (BASE_MANQUANTE,) else c['recu'] - att
        an = c.get('annuel')
        detail.append({'kind': c['kind'], 'id_cle': c['id_cle'], 'id_travaux': c['id_travaux'],
                       'libelle': c['libelle'], 'recu_centimes': c['recu'], 'attendu_centimes': att,
                       'ecart_centimes': ec,
                       'statut': c['statut_ligne'] or statut_ligne_calcule(c, m, statut_lignes, periode),
                       'nature_ecart': c['nature_ecart'], 'raison': c['raison'], 'mention': c['mention'],
                       'attendu_par_methode': c['attendu'], 'doublon': c['doublon'],
                       'annuel_ecart_centimes': c.get('annuel_ecart'),
                       'annuel_qa_centimes': None if an is None else an['qa'],
                       'annuel_recu_centimes': None if an is None else an['recu']})
    return {
        'id_appel': id_appel, 'id_exercice': appel.get('id_exercice'), 'rang': rang,
        'date_exigibilite': appel['date_exigibilite'], 'date_emission': appel.get('date_emission'),
        'statut': statut, 'decision': decision, 'methode': methode,
        'methodes_conformes': methodes_conformes, 'nature_ecart': nature_ecart, 'libelle': libelle_statut,
        'periode_propriete': periode, 'raisons_base_manquante': raisons_bm, 'doublon': bool(doublons),
        'recu_centimes': None if raisons_bm else _somme(c['recu'] for c in calculables),
        'attendu_centimes': None if raisons_bm else _somme(c['attendu'][methode or METHODES[0]] for c in calculables),
        'ecart_centimes': ecart, 'ecart_provisionnel_centimes': ecart_prov, 'ecart_definitif_centimes': ecart_def,
        'ecart_definitif_defaveur_centimes': ecart_def_defaveur, 'ecart_definitif_faveur_centimes': ecart_def_faveur,
        'attendu_total_centimes': attendu_calcule, 'total_annonce_centimes': appel['total_annonce_centimes'],
        'total_lignes_centimes': total_lignes, 'nb_lignes_recalculees': len(calculables),
        'lignes': detail, 'alertes': alertes,
    }

def statut_ligne_calcule(controle, methode, statut_appel, periode='pleine'):
    """Documentation retirée de la version publique."""
    ecarts = controle.get('ecart_par_methode')
    if ecarts is None or ecarts[methode] == 0:
        return CONFORME
    if statut_appel == ARRONDI:
        return ARRONDI
    if statut_appel == A_VERIFIER and periode == 'mutation':
        return A_VERIFIER
    return ECART

def _rang_texte(rang):
    return f"n°{rang}" if rang is not None else "hors budget"

def controler_regularisation(exercice, exercices, cles, tantiemes, lot, appels_lot):
    """Documentation retirée de la version publique."""
    res = {'id_exercice': exercice['id_exercice'], 'statut': BASE_MANQUANTE, 'raison': None, 'par_cle': [],
           'attendu_centimes': None, 'recu_centimes': None, 'ecart_centimes': None, 'nature_ecart': NATURE_DEFINITIF,
           'rangs_manquants': [], 'alertes': []}
    budget = exercice.get('budget') or {}
    fautives = _dates_invalides({}, exercice)
    if fautives:
        res['raison'] = f"{RAISON_DATE_INVALIDE} : {' ; '.join(fautives)}"
        return res
    periode = periode_propriete(lot, exercice)
    if exercice.get('comptes_approuves') != 1:
        res['raison'] = "comptes de l'exercice non approuvés"
        return res
    if not budget:
        res['raison'] = "budget et charges réelles non saisis"
        return res
    if any(b.get('charges_reelles_centimes') is None for b in budget.values()):
        res['raison'] = "charges réelles non saisies pour toutes les clés"
        return res
    manquants = rangs_manquants(appels_lot, exercice['id_exercice'], exercice['nb_appels'])
    if manquants:
        res['rangs_manquants'] = manquants
        emis = exercice['nb_appels'] - len(manquants)
        res['raison'] = (f"appels manquants : {_rangs_texte(manquants)} (provisions reçues inconnues)"
                         + (f" ; si le syndic n'a émis que {emis} appel(s), indiquez {emis} appel(s) sur l'exercice"
                            if emis >= 1 else ""))
        return res
    appels_exo = [a for a in appels_lot if a.get('id_exercice') == exercice['id_exercice']]
    total = 0
    for k in sorted(budget):
        cle, t = cles.get(k), tantiemes.get(k)
        if cle is None or t is None:
            res['raison'] = f"tantièmes du lot absents sur la clé {cle['libelle'] if cle else k}"
            res['par_cle'] = []
            return res
        b = budget[k]
        recues = _somme(l['montant_centimes'] for a in appels_exo for l in a.get('lignes', ())
                        if l['nature'] == 'budget' and l.get('id_cle') == k)
        charges, produits = b['charges_reelles_centimes'], b.get('produits_centimes') or 0
        tt, TT = (0, 1) if periode == 'hors' else (t, cle['total_tantiemes'])
        part = arrondi(Fraction((charges - produits) * tt, TT))
        r_k = part - recues
        total += r_k
        res['par_cle'].append({'id_cle': k, 'libelle': cle['libelle'], 'charges_centimes': charges,
                               'produits_centimes': produits, 'part_nette_centimes': part,
                               'provisions_recues_centimes': recues, 'regularisation_centimes': r_k})

    lignes_reg = [l for a in appels_lot for l in a.get('lignes', ())
                  if l['nature'] == 'regularisation'
                  and exercice_imputation_regularisation(l, a['date_exigibilite'], exercices, exercice['id_copro'],
                                                         a.get('id_exercice')) == exercice['id_exercice']]
    res['attendu_centimes'] = total
    if not lignes_reg:
        suivant = _exercice_suivant(exercice, exercices)
        if suivant is None:
            motif = _motif_voisin_absent(exercice, exercices, +1) or "exercice suivant non saisi"
            res['raison'] = f"{motif} : régularisation reçue introuvable"
            return res
        if not _rangs_complets(appels_lot, suivant['id_exercice'], suivant['nb_appels']):
            res['raison'] = "appels de l'exercice suivant incomplets : aucune ligne de régularisation reçue"
            return res
    recu = _somme(l['montant_centimes'] for l in lignes_reg)
    res['recu_centimes'] = recu
    ecart = recu - total
    res['ecart_centimes'] = ecart
    if ecart == 0:
        res['statut'] = CONFORME
    elif abs(ecart) <= len(res['par_cle']):
        res['statut'] = ARRONDI
    else:
        res['statut'] = ECART
    if periode == 'mutation':
        res['alertes'].append(_alerte('imputation_mutation',
                                      "Le lot change de propriétaire pendant l'exercice : imputation de la régularisation "
                                      "à faire confirmer (décret 67-223 art. 6-2).", 'exercice', exercice['id_exercice']))
        if res['statut'] in (CONFORME, ARRONDI, ECART):
            res['statut'] = A_VERIFIER
    if res['statut'] == ECART:
        res['alertes'].append(_alerte(
            'ecart_regularisation',
            f"Régularisation de l'exercice clos le {exercice['date_fin']} : écart de {_eur(ecart)} "
            f"({'en défaveur' if ecart > 0 else 'en faveur'} de la SCI), à faire justifier.",
            'exercice', exercice['id_exercice'], nature=NATURE_DEFINITIF))
    return res

def _date_entree_compte(a, lecture):
    """Documentation retirée de la version publique."""
    return (a.get('date_emission') or a['date_exigibilite']) if lecture == 'emission' else a['date_exigibilite']

def soldes_compte(appels, paiements, report, d, lecture='exigibilite'):
    """Documentation retirée de la version publique."""
    debut = report['date_arrete'] if report else None
    base = report['solde_annonce_centimes'] if report and d >= report['date_arrete'] else 0
    a_prendre = [a for a in appels if _date_entree_compte(a, lecture) <= d
                 and (debut is None or _date_entree_compte(a, lecture) > debut)]
    p_prendre = [p for p in paiements if p['date_paiement'] <= d and (debut is None or p['date_paiement'] > debut)]
    paye = _somme(p['montant_centimes'] for p in p_prendre)
    recu = base + _somme(a['total_annonce_centimes'] for a in a_prendre) - paye
    incomplet = any(a['attendu_total_centimes'] is None for a in a_prendre)
    recalcule = None if incomplet else base + _somme(a['attendu_total_centimes'] for a in a_prendre) - paye
    return recu, recalcule

def _appels_du_solde(appels, compris, non_compris):
    """Documentation retirée de la version publique."""
    return [dict(a, date_emission=None) if a['id_appel'] in non_compris else a
            for a in appels if a['id_appel'] not in compris]

def _appels_selon(appels, etats):
    """Documentation retirée de la version publique."""
    par_etat = {e: {i for i, x in etats.items() if x == e} for e in ('compris', 'non_compris', 'doute')}
    return (_appels_du_solde(appels, par_etat['compris'] | par_etat['doute'], par_etat['non_compris']),
            _appels_du_solde(appels, par_etat['compris'], par_etat['non_compris'] | par_etat['doute']))

def _lecture_releve(appels, paiements, report, r):
    """Documentation retirée de la version publique."""
    recu, recalcule = soldes_compte(appels, paiements, report, r['date_arrete'])
    ecart = r['solde_annonce_centimes'] - recu
    lecture = 'exigibilite'

    if ecart != 0 and r is not report and any(a.get('date_emission') for a in appels):
        recu_em, recalcule_em = soldes_compte(appels, paiements, report, r['date_arrete'], 'emission')
        ecart_em = r['solde_annonce_centimes'] - recu_em
        if abs(ecart_em) < abs(ecart):
            recu, recalcule, ecart, lecture = recu_em, recalcule_em, ecart_em, 'emission'
    return recu, recalcule, ecart, lecture

def _preuves_des_ecritures(douteux, appels, paiements, report, ecritures):
    """Documentation retirée de la version publique."""
    ecritures = ecritures or []
    if not ecritures and report.get('solde_precedent_centimes') is None:
        return {}
    debut = min([e['date_ecriture'] for e in ecritures] + [a['date_emission'] for a in douteux])
    p = pointer_releve(ecritures, appels, paiements, [], debut, report['date_arrete'])
    debits, credits = _totaux_ecritures(ecritures)
    precedent = report.get('solde_precedent_centimes')
    completes = precedent is not None and precedent + debits - credits == report['solde_annonce_centimes']
    sortie = {}
    for a in douteux:
        montant = a['total_annonce_centimes']
        if montant <= 0:
            continue
        if a['id_appel'] in p['appels_pointes']:
            sortie[a['id_appel']] = 'compris'
            continue
        ambigu = False
        for ligne in p['ecritures']:
            if ligne['etat'] == ETAT_POINTEE or ligne['debit_centimes'] <= 0:
                continue
            ecart_jours = _distance(ligne['date_ecriture'], _dates_appel(a))
            ambigu = ambigu or ligne['date_ecriture'] >= a['date_emission'] or (
                ligne['debit_centimes'] == montant and ecart_jours is not None and ecart_jours <= FENETRE_POINTAGE_JOURS)
        if completes and not ambigu:
            sortie[a['id_appel']] = 'non_compris'
    return sortie

def _releve_posterieur_dit(libres, appels, paiements, report, r, etats):
    """Documentation retirée de la version publique."""
    if not libres:
        return None
    compris = {i for i, e in etats.items() if e == 'compris'}
    non_compris = {i for i, e in etats.items() if e == 'non_compris'}
    nul_si_compris = _lecture_releve(_appels_du_solde(appels, compris | libres, non_compris), paiements, report, r)[2] == 0
    nul_sinon = _lecture_releve(_appels_du_solde(appels, compris, non_compris | libres), paiements, report, r)[2] == 0
    if nul_si_compris == nul_sinon:
        return None
    return 'compris' if nul_si_compris else 'non_compris'

def _trancher_le_premier_releve(appels, paiements, report, releves, ecritures):
    """Documentation retirée de la version publique."""
    if report is None:
        return {}
    douteux = [a for a in appels
               if a.get('date_emission') and a['date_emission'] <= report['date_arrete'] < a['date_exigibilite']]
    if not douteux:
        return {}
    ids = {a['id_appel'] for a in douteux}
    prouves = _preuves_des_ecritures(douteux, appels, paiements, report, ecritures)
    etats = dict(prouves)
    for r in releves:
        portee = {a['id_appel'] for a in douteux if a['date_exigibilite'] <= r['date_arrete']}
        if r is report or not portee:
            continue
        dit = _releve_posterieur_dit(portee, appels, paiements, report, r, {})
        if dit and any(prouves.get(i, dit) != dit for i in portee):
            return dict.fromkeys(ids, 'doute')
        dit = _releve_posterieur_dit(portee - set(prouves), appels, paiements, report, r, prouves)
        if dit and any(etats.get(i, dit) != dit for i in portee - set(prouves)):
            return {**dict.fromkeys(ids, 'doute'), **prouves}
        dit = _releve_posterieur_dit(portee - set(etats), appels, paiements, report, r, etats)
        if dit:
            etats.update(dict.fromkeys(portee - set(etats), dit))
    return {**dict.fromkeys(ids, 'doute'), **etats}

def _montant_du(centimes):
    if centimes is None:
        return 'montant non calculable (appel sans base de calcul)'
    if centimes < 0:
        return f"avance de {_eur(-centimes)}"
    return f"{_eur(centimes)} {'dus' if centimes >= 200 else 'dû'}"

def _question_premier_releve(date_arrete, douteux, si_compris, sinon, dates_en_ecart):
    """Documentation retirée de la version publique."""
    noms = [f"de {_eur(a['total_annonce_centimes'])} exigible le {_fr(a['date_exigibilite'])}" for a in douteux]
    if len(noms) == 1:
        sujet, oui, non = f"l'appel {noms[0]}", "S'il le comprend", 'Sinon'
    else:
        sujet, oui, non = 'les appels ' + ' et '.join(noms), "S'il les comprend tous", "S'il n'en comprend aucun"
    phrase = (f"Le relevé du {_fr(date_arrete)} comprend-il déjà {sujet} ? {oui} : {_montant_du(si_compris)}. "
              f"{non} : {_montant_du(sinon)}. Saisissez les écritures de ce relevé pour trancher.")
    return phrase + ''.join(f" Dans les deux cas, le relevé du {_fr(d)} diffère du calcul." for d in dates_en_ecart)

def compte_coproprietaire(resultats_appels, paiements, releves, date_ref=None, ecritures=None):
    """Documentation retirée de la version publique."""
    appels = sorted(resultats_appels, key=lambda a: (a['date_exigibilite'], a['id_appel']))
    releves = sorted(releves, key=lambda r: (r['date_arrete'], r['id_releve']))
    paiements = sorted(paiements, key=lambda p: (p['date_paiement'], p['id_paiement']))
    report = None
    if releves and (not appels or releves[0]['date_arrete'] < appels[0]['date_exigibilite']):
        report = releves[0]

    etats = _trancher_le_premier_releve(appels, paiements, report, releves,
                                        (ecritures or {}).get(report['id_releve']) if report else None)
    en_doute = [a for a in appels if etats.get(a['id_appel']) == 'doute']
    comptes, sinon = _appels_selon(appels, etats)

    sorties, alertes, dates_en_ecart = [], [], []
    for r in releves:
        recu, recalcule, ecart, lecture = _lecture_releve(comptes, paiements, report, r)
        est_report = report is not None and r is report
        autre = _lecture_releve(sinon, paiements, report, r) if en_doute else None
        incertain = autre is not None and autre[:3] != (recu, recalcule, ecart)
        if incertain:
            if not est_report and ecart != 0 and autre[2] != 0:
                dates_en_ecart.append(r['date_arrete'])
            recu = recu if autre[0] == recu else None
            recalcule = recalcule if autre[1] == recalcule else None
            ecart, lecture = 0, 'exigibilite'
        ligne = {'id_releve': r['id_releve'], 'date_arrete': r['date_arrete'],
                 'solde_annonce_centimes': r['solde_annonce_centimes'], 'solde_recu_centimes': recu,
                 'solde_recalcule_centimes': recalcule, 'ecart_releve_centimes': 0 if est_report else ecart,
                 'est_report_initial': est_report, 'verifie': not est_report, 'lecture': lecture}
        if incertain:
            ligne['en_doute'] = True
        sorties.append(ligne)
        if not est_report and ecart != 0:
            alertes.append(_alerte('solde_divergent',
                                   f"Relevé arrêté au {r['date_arrete']} : solde annoncé "
                                   f"{_eur(r['solde_annonce_centimes'])} contre {_eur(recu)} d'après les appels et paiements "
                                   f"saisis (paiement non imputé ou appel non vu ?), écart {_eur(ecart)}.",
                                   'releve', r['id_releve'], ecart_centimes=ecart))
    dates = [a['date_exigibilite'] for a in appels] + [p['date_paiement'] for p in paiements] \
        + [r['date_arrete'] for r in releves]
    d_fin = date_ref or (max(dates) if dates else None)
    recu_fin, recalcule_fin = soldes_compte(comptes, paiements, report, d_fin) if d_fin else (0, 0)
    incomplet, doute = recalcule_fin is None, None
    if en_doute:
        autre = soldes_compte(sinon, paiements, report, d_fin)
        incomplet = recalcule_fin is None and autre[1] is None
        recu_fin = recu_fin if autre[0] == recu_fin else None
        recalcule_fin = recalcule_fin if autre[1] == recalcule_fin else None

        d_question = max([d_fin] + [a['date_exigibilite'] for a in en_doute])
        si_compris = soldes_compte(comptes, paiements, report, d_question)[1]
        non_compris = soldes_compte(sinon, paiements, report, d_question)[1]
        doute = {'id_releve': report['id_releve'], 'date_arrete': report['date_arrete'],
                 'ids_appels': [a['id_appel'] for a in en_doute], 'si_compris_centimes': si_compris,
                 'sinon_centimes': non_compris,
                 'question': _question_premier_releve(report['date_arrete'], en_doute, si_compris, non_compris, dates_en_ecart)}
    evenements = [{'type': 'appel', 'date': a['date_exigibilite'], 'id': a['id_appel'],
                   'montant_centimes': a['total_annonce_centimes'], 'statut': a['statut'],
                   'nature_ecart': a.get('nature_ecart')} for a in appels]
    evenements += [{'type': 'paiement', 'date': p['date_paiement'], 'id': p['id_paiement'],
                    'montant_centimes': -p['montant_centimes']} for p in paiements]
    evenements += [{'type': 'releve', 'date': r['date_arrete'], 'id': r['id_releve'],
                    'montant_centimes': r['solde_annonce_centimes']} for r in releves]
    ordre = {'appel': 0, 'paiement': 1, 'releve': 2}
    evenements.sort(key=lambda e: (e['date'], ordre[e['type']], e['id']))
    derniers = [s for s in sorties if not s['est_report_initial']]
    cles_du_doute = dict({'premier_releve': etats} if etats else {}, **({'doute': doute} if doute else {}))
    return {
        **cles_du_doute,
        'evenements': evenements, 'releves': sorties, 'date_solde': d_fin,
        'solde_recu_centimes': recu_fin, 'solde_recalcule_centimes': recalcule_fin,
        'incomplet': incomplet,
        'effet_erreurs_centimes': None if recalcule_fin is None or recu_fin is None else recu_fin - recalcule_fin,
        'ecart_dernier_releve_centimes': derniers[-1]['ecart_releve_centimes'] if derniers else 0,
        'report_initial': None if report is None else {'id_releve': report['id_releve'],
                                                       'solde_centimes': report['solde_annonce_centimes'],
                                                       'verifie': False},
        'alertes': alertes,
    }

FONDEMENTS_PIECES = {
    'reglement': ("Règlement de copropriété et état descriptif de division",
                  "loi 65-557 art. 10 al. 3 ; clés de répartition et tantièmes"),
    'pv_budget': ("PV d'assemblée générale votant le budget", "loi 65-557 art. 14-1 ; décret 67-223 art. 43"),
    'comptes': ("Comptes approuvés de l'exercice", "loi 65-557 art. 14-3 et 18 II ; décret 2005-240 art. 8"),
    'etat_individuel': ("État individuel de répartition des charges", "décret 67-223 art. 11 et 45-1"),
    'pv_travaux': ("PV d'assemblée générale votant les travaux", "loi 65-557 art. 14-1 II ; décret 67-223 art. 44"),
    'avis': ("Avis d'appel de fonds", "décret 67-223 art. 35-2 ; décret 2019-502"),
    'releve': ("Relevé de compte copropriétaire", "loi 65-557 art. 18 I et II ; décret 2019-502 art. 2"),
    'releve_compteur': ("Relevé de compteur (consommation individualisée)", "loi 65-557 art. 10 al. 1"),
}

def _piece_presente(dossier, objet, id_objet, role, id_document=None):
    candidats = set(dossier.get('pieces', {}).get((objet, id_objet, role), ()))
    if id_document:
        candidats.add(str(id_document))
    existants = dossier.get('documents_existants')
    if existants is not None:
        candidats &= set(existants)
    return bool(candidats)

def pieces_manquantes(dossier, resultats_appels=None):
    """Documentation retirée de la version publique."""
    lot, copro = dossier['lot'], dossier['copro']
    manquantes = []

    def manque(objet, id_objet, role, contexte):
        libelle, fondement = FONDEMENTS_PIECES[role]
        manquantes.append({'objet': objet, 'id_objet': id_objet, 'role': role, 'libelle': libelle,
                           'fondement': fondement, 'contexte': contexte})

    if not _piece_presente(dossier, 'copro', copro['id_copro'], 'reglement'):
        manque('copro', copro['id_copro'], 'reglement', copro.get('nom', ''))
    for exo in dossier.get('exercices', []):
        if periode_propriete(lot, exo) == 'hors':
            continue
        ctx = f"exercice du {exo['date_debut']} au {exo['date_fin']}"
        porte_des_appels = any(a.get('id_exercice') == exo['id_exercice'] for a in dossier.get('appels', []))
        for role in roles_pieces_exercice(exo):
            if not porte_des_appels and role != 'pv_budget':
                continue
            if not _piece_presente(dossier, 'exercice', exo['id_exercice'], role):
                manque('exercice', exo['id_exercice'], role, ctx)
    travaux_utilises = {l['id_travaux'] for a in dossier.get('appels', []) for l in a.get('lignes', ())
                        if l['nature'] == 'travaux' and l.get('id_travaux') is not None}
    for id_tr in sorted(travaux_utilises):
        tr = dossier.get('travaux', {}).get(id_tr)
        if tr is not None and not _piece_presente(dossier, 'travaux', id_tr, 'pv_travaux'):
            manque('travaux', id_tr, 'pv_travaux', tr.get('objet', ''))
    for a in sorted(dossier.get('appels', []), key=lambda x: (x['date_exigibilite'], x['id_appel'])):
        ctx = f"appel du {a['date_exigibilite']}"
        if not _piece_presente(dossier, 'appel', a['id_appel'], 'avis', a.get('id_document')):
            manque('appel', a['id_appel'], 'avis', ctx)
        if any(l['nature'] == 'consommation' for l in a.get('lignes', ())) \
                and not _piece_presente(dossier, 'appel', a['id_appel'], 'releve_compteur'):
            manque('appel', a['id_appel'], 'releve_compteur', ctx)
    for r in sorted(dossier.get('releves', []), key=lambda x: (x['date_arrete'], x['id_releve'])):
        if not _piece_presente(dossier, 'releve', r['id_releve'], 'releve', r.get('id_document')):
            manque('releve', r['id_releve'], 'releve', f"relevé arrêté au {r['date_arrete']}")
    return manquantes

def alertes_exercice(exercice, exercices, date_ref=None, avec_comptes=True):
    """Documentation retirée de la version publique."""
    alertes = []
    fautives = _dates_invalides({}, exercice)
    if fautives:
        return [_alerte('date_invalide', f"Exercice du {exercice['date_debut']} au {exercice['date_fin']} : "
                                         f"{RAISON_DATE_INVALIDE} ({' ; '.join(fautives)}).", 'exercice', exercice['id_exercice'])]
    ag = exercice.get('date_ag_budget')
    if ag:
        precedent = _exercice_precedent(exercice, exercices)
        fin_precedent = precedent['date_fin'] if precedent else _jour_precedent(exercice['date_debut'])
        limite = _ajouter_mois(fin_precedent, 6) if fin_precedent else None
        if limite and ag > limite:
            alertes.append(_alerte(
                'ag_budget_tardive',
                f"Constat de date : l'assemblée qui a voté le budget de l'exercice du {exercice['date_debut']} s'est tenue le "
                f"{ag}, après le {limite} (fin de l'exercice précédent + 6 mois, loi 65-557 art. 14-1). À titre d'information.",
                'exercice', exercice['id_exercice'], apres_debut_exercice=ag > exercice['date_debut'],
                date_limite=limite))
    fin_plus_six = _ajouter_mois(exercice['date_fin'], 6)
    if avec_comptes and date_ref and fin_plus_six and fin_plus_six < date_ref and exercice.get('comptes_approuves') != 1:
        alertes.append(_alerte(
            'comptes_non_approuves',
            f"Constat de date : comptes de l'exercice clos le {exercice['date_fin']} non approuvés à ce jour.",
            'exercice', exercice['id_exercice']))
    return alertes

def alertes_travaux(travaux):
    """Documentation retirée de la version publique."""
    alertes = []
    for id_tr, tr in sorted(travaux.items()):
        somme = sum((Fraction(e['fraction_num'], e['fraction_den']) for e in tr.get('echeances') or []), Fraction(0))
        if somme != 1:
            alertes.append(_alerte(
                'echeancier_incomplet',
                f"Travaux « {tr.get('objet', '')} » : les échéances saisies couvrent {somme.numerator}/{somme.denominator} "
                f"du montant voté, pas la totalité.", 'travaux', id_tr))
    return alertes

def alertes_controle_annuel(res_appels, par_id):
    """Documentation retirée de la version publique."""
    vus, alertes = set(), []
    for r in res_appels:
        exo = par_id.get(r['id_exercice'])
        if exo is None:
            continue
        for l in r['lignes']:
            ec = l.get('annuel_ecart_centimes')
            if ec is None or abs(ec) <= exo['nb_appels']:
                continue
            cle = (r['id_exercice'], l['kind'], l['id_cle'])
            if cle in vus:
                continue
            vus.add(cle)
            alertes.append(_alerte(
                'ecart_annuel',
                f"Exercice du {exo['date_debut']} au {exo['date_fin']} : les appels de « {l['libelle']} » totalisent "
                f"{_eur(l['annuel_recu_centimes'])} contre {_eur(l['annuel_qa_centimes'])} de quote-part annuelle "
                f"(écart de {_eur(ec)}, au-delà de la tolérance d'arrondi).", 'exercice', r['id_exercice']))
    return alertes

def ecarts_annuels_ft(res_appels, par_id):
    """Documentation retirée de la version publique."""
    resultat = {}
    for r in res_appels:
        exo = par_id.get(r['id_exercice'])
        if exo is None or r['id_exercice'] in resultat or r.get('periode_propriete', 'pleine') != 'pleine':
            continue
        ligne_ft = [l for l in r['lignes'] if l['kind'] == 'fonds_travaux' and l.get('annuel_ecart_centimes') is not None]
        if not ligne_ft:
            continue
        annuel = ligne_ft[0]['annuel_ecart_centimes']
        explique = _somme(l['ecart_centimes'] or 0 for a in res_appels if a['id_exercice'] == r['id_exercice']
                          and a['statut'] == ECART for l in a['lignes'] if l['kind'] == 'fonds_travaux')

        if annuel > 0:
            reste = max(annuel - max(explique, 0), 0)
        elif annuel < 0:
            reste = min(annuel - min(explique, 0), 0)
        else:
            reste = 0
        if abs(reste) > exo['nb_appels']:
            resultat[r['id_exercice']] = reste
    return resultat

def controler_lot(dossier, date_ref=None):
    """Documentation retirée de la version publique."""
    lot = dossier['lot']
    exercices = dossier.get('exercices', [])
    par_id = {e['id_exercice']: e for e in exercices}
    cles, tantiemes, travaux = dossier['cles'], dossier['tantiemes'], dossier.get('travaux', {})
    appels = sorted(dossier.get('appels', []), key=lambda a: (a['date_exigibilite'], a['id_appel']))
    res_appels = [controler_appel(a, lot, par_id.get(a.get('id_exercice')), exercices, cles, tantiemes, travaux, appels)
                  for a in appels]
    regs = [controler_regularisation(e, exercices, cles, tantiemes, lot, appels)
            for e in sorted(exercices, key=lambda e: e['date_debut'])
            if e.get('budget') and periode_propriete(lot, e) != 'hors']
    compte = compte_coproprietaire(res_appels, dossier.get('paiements', []), dossier.get('releves', []), date_ref,
                                   dossier.get('ecritures'))
    pieces = pieces_manquantes(dossier, res_appels)
    alertes = []
    for r in res_appels:
        alertes.extend(r['alertes'])
    for r in regs:
        alertes.extend(r['alertes'])
    alertes.extend(compte['alertes'])
    alertes.extend(alertes_ecritures_releves(dossier))
    alertes.extend(alertes_controle_annuel(res_appels, par_id))
    for e in exercices:
        if periode_propriete(lot, e) != 'hors':
            alertes.extend(alertes_exercice(e, exercices, date_ref,
                                            avec_comptes=any(a.get('id_exercice') == e['id_exercice'] for a in appels)))
    alertes.extend(alertes_travaux(travaux))
    for p in pieces:
        alertes.append(_alerte('piece_manquante', f"Pièce manquante : {p['libelle']} ({p['contexte']}) — {p['fondement']}.",
                               p['objet'], p['id_objet'], role=p['role']))
    annuels_ft = ecarts_annuels_ft(res_appels, par_id)
    return {'appels': res_appels, 'regularisations': regs, 'compte': compte, 'pieces_manquantes': pieces,
            'alertes': alertes, 'ecarts_annuels_ft': annuels_ft,
            'synthese': synthese_lot(res_appels, regs, compte, pieces, annuels_ft.values())}

def montants_a_justifier(res_appels, regs, ecart_dernier_releve, ecarts_annuels_ft=()):
    """Documentation retirée de la version publique."""
    defaveur = faveur = 0
    for r in res_appels:
        if r['statut'] == ECART:
            defaveur += r['ecart_definitif_defaveur_centimes']
            faveur += r['ecart_definitif_faveur_centimes']
    for r in regs:
        if r['statut'] == ECART:
            defaveur += max(r['ecart_centimes'], 0)
            faveur += max(-r['ecart_centimes'], 0)
    defaveur += max(ecart_dernier_releve, 0)
    faveur += max(-ecart_dernier_releve, 0)
    for e in ecarts_annuels_ft:
        defaveur += max(e, 0)
        faveur += max(-e, 0)
    return defaveur, faveur

def synthese_lot(res_appels, regs, compte, pieces, ecarts_annuels_ft=()):
    """Documentation retirée de la version publique."""
    ecarts = [r for r in res_appels if r['statut'] == ECART]
    def_appels = _somme(r['ecart_definitif_centimes'] or 0 for r in ecarts)
    prov_appels = _somme(r['ecart_provisionnel_centimes'] or 0 for r in ecarts)
    def_regul = _somme(r['ecart_centimes'] for r in regs if r['statut'] == ECART)
    defaveur, faveur = montants_a_justifier(res_appels, regs, compte['ecart_dernier_releve_centimes'], ecarts_annuels_ft)
    par_statut = {}
    for r in res_appels:
        par_statut[r['statut']] = par_statut.get(r['statut'], 0) + 1
    return {
        **({'solde_a_verifier': True} if compte.get('doute') else {}),
        'nb_appels': len(res_appels),
        'nb_appels_controles': sum(1 for r in res_appels if r['statut'] != BASE_MANQUANTE),
        'par_statut': par_statut, 'nb_ecarts': len(ecarts),
        'ecart_net_centimes': _somme(r['ecart_centimes'] or 0 for r in ecarts),
        'ecart_provisionnel_centimes': prov_appels,
        'ecart_definitif_centimes': def_appels + def_regul,
        'a_justifier_defaveur_centimes': defaveur, 'a_justifier_faveur_centimes': faveur,
        'a_justifier_centimes': defaveur + faveur,
        'solde_annonce_centimes': compte['releves'][-1]['solde_annonce_centimes'] if compte['releves'] else None,
        'solde_recu_centimes': compte['solde_recu_centimes'],
        'solde_recalcule_centimes': compte['solde_recalcule_centimes'],
        'nb_pieces_manquantes': len(pieces),
    }

def proposer_paiements_depuis(mouvements, ids_utilises=(), nom_syndic=None):
    """Documentation retirée de la version publique."""
    utilises = {str(i) for i in ids_utilises}
    propositions = []
    for m in mouvements:
        montant = int(m['montant'] or 0)
        if montant >= 0:
            continue
        if str(m['id_ligne']) in utilises:
            continue
        propositions.append({'id_ligne': m['id_ligne'], 'date_operation': m.get('date_operation') or '',
                             'libelle': m.get('libelle') or '', 'montant_centimes': -montant,
                             'correspond_syndic': bool(nom_syndic) and nom_syndic.strip().lower() in (m.get('libelle') or '').lower()})
    propositions.sort(key=lambda p: (not p['correspond_syndic'], p['date_operation'], str(p['id_ligne'])))
    return propositions

def _in(valeurs):
    return ', '.join('?' * len(valeurs))

def _documents_existants(conn, ids):
    """Documentation retirée de la version publique."""
    ids = sorted({str(i) for i in ids if i not in (None, '')})
    trouves = set()
    for debut in range(0, len(ids), 400):
        lot = ids[debut:debut + 400]
        trouves.update(str(r[0]) for r in conn.execute(
            f"SELECT id_document FROM documents WHERE id_document IN ({_in(lot)})", lot).fetchall())
    return trouves

def lire_dossier_lot(conn, id_lot):
    """Documentation retirée de la version publique."""
    lot = _ligne(conn, 'copro_lots', 'id_lot', id_lot)
    if lot is None:
        return None
    copro = _ligne(conn, 'copro_coproprietes', 'id_copro', lot['id_copro'])
    syndic = None
    if copro['id_syndic']:
        syndic = _requete_un(conn, "SELECT id_syndic, nom FROM syndics WHERE id_syndic = ?", (copro['id_syndic'],))
    cles = {c['id_cle']: c for c in _requete(conn, "SELECT * FROM copro_cles WHERE id_copro = ?", (lot['id_copro'],))}
    tantiemes = {r['id_cle']: r['tantiemes'] for r in _requete(
        conn, "SELECT id_cle, tantiemes FROM copro_tantiemes WHERE id_lot = ?", (id_lot,))}
    exercices = _requete(conn, "SELECT * FROM copro_exercices WHERE id_copro = ? ORDER BY date_debut", (lot['id_copro'],))
    for e in exercices:
        e['budget'] = {r['id_cle']: r for r in _requete(
            conn, "SELECT * FROM copro_budget_lignes WHERE id_exercice = ?", (e['id_exercice'],))}
    travaux = {t['id_travaux']: t for t in _requete(conn, "SELECT * FROM copro_travaux WHERE id_copro = ?",
                                                    (lot['id_copro'],))}
    for t in travaux.values():
        t['echeances'] = _requete(conn, "SELECT * FROM copro_travaux_echeances WHERE id_travaux = ? ORDER BY rang",
                                  (t['id_travaux'],))
    appels = _requete(conn, "SELECT * FROM copro_appels WHERE id_lot = ? ORDER BY date_exigibilite, id_appel", (id_lot,))
    for a in appels:
        a['lignes'] = _requete(conn, "SELECT * FROM copro_appel_lignes WHERE id_appel = ? ORDER BY id_ligne",
                               (a['id_appel'],))
    paiements = _requete(conn, "SELECT * FROM copro_paiements WHERE id_lot = ? ORDER BY date_paiement, id_paiement",
                         (id_lot,))
    releves = _requete(conn, "SELECT * FROM copro_releves WHERE id_lot = ? ORDER BY date_arrete, id_releve", (id_lot,))
    objets = {'copro': [lot['id_copro']], 'exercice': [e['id_exercice'] for e in exercices],
              'travaux': list(travaux), 'appel': [a['id_appel'] for a in appels],
              'paiement': [p['id_paiement'] for p in paiements], 'releve': [r['id_releve'] for r in releves]}
    pieces = {}
    for objet, ids in objets.items():
        for debut in range(0, len(ids), 400):
            bloc = ids[debut:debut + 400]
            for r in _requete(conn, f"SELECT * FROM copro_pieces WHERE objet = ? AND id_objet IN ({_in(bloc)})",
                              [objet] + bloc):
                pieces.setdefault((objet, r['id_objet'], r['role']), set()).add(str(r['id_document']))
    references = {d for ensemble in pieces.values() for d in ensemble}
    references.update(x['id_document'] for x in appels + paiements + releves if x.get('id_document'))
    return {'lot': lot, 'copro': copro, 'syndic': syndic, 'cles': cles, 'tantiemes': tantiemes,
            'exercices': exercices, 'travaux': travaux, 'appels': appels, 'paiements': paiements, 'releves': releves,
            'pieces': pieces, 'documents_existants': _documents_existants(conn, references),
            'ecritures': lire_ecritures_releves(conn, [r['id_releve'] for r in releves])}

def aujourdhui():
    return date.today().isoformat()

def controler_lot_sql(conn, id_lot, date_ref=None):
    """Documentation retirée de la version publique."""
    date_ref = date_ref or aujourdhui()
    dossier = lire_dossier_lot(conn, id_lot)
    if dossier is None:
        return None
    resultat = controler_lot(dossier, date_ref)
    resultat['dossier'] = dossier
    return resultat

def appels_meme_rang(conn, id_appel):
    """Documentation retirée de la version publique."""
    appel = _ligne(conn, 'copro_appels', 'id_appel', id_appel)
    if appel is None or appel['id_exercice'] is None or appel['rang'] is None:
        return []
    return _requete(conn, "SELECT id_appel, date_exigibilite FROM copro_appels WHERE id_lot = ? AND id_exercice = ? "
                          "AND rang = ? AND id_appel <> ? ORDER BY date_exigibilite, id_appel",
                    (appel['id_lot'], appel['id_exercice'], appel['rang'], id_appel))

def vue_exercice(res, id_exercice):
    """Documentation retirée de la version publique."""
    compte = res['compte']
    if id_exercice is None:
        appels, regs, releves = res['appels'], res['regularisations'], compte['releves']
    else:
        exo = next((e for e in res['dossier']['exercices'] if e['id_exercice'] == id_exercice), None)
        appels = [r for r in res['appels'] if r['id_exercice'] == id_exercice]
        regs = [r for r in res['regularisations'] if r['id_exercice'] == id_exercice]
        releves = [r for r in compte['releves'] if exo and exo['date_debut'] <= r['date_arrete'] <= exo['date_fin']]
        verifies = [r for r in releves if not r['est_report_initial']]
        compte = dict(compte, releves=releves,
                      ecart_dernier_releve_centimes=verifies[-1]['ecart_releve_centimes'] if verifies else 0)
    ids_appels = {r['id_appel'] for r in appels}
    ids_exercices = {r['id_exercice'] for r in regs}
    ids_releves = {r['id_releve'] for r in releves}
    justifier, provision = [], []
    for a in res['alertes']:
        if a['code'] == 'ecart_appel' and a['id_objet'] in ids_appels:
            (provision if a.get('nature') == NATURE_PROVISIONNEL else justifier).append(a)
        elif a['code'] == 'ecart_regularisation' and a['id_objet'] in ids_exercices:
            justifier.append(a)
        elif a['code'] == 'solde_divergent' and a['id_objet'] in ids_releves:
            justifier.append(a)
    annuels = res.get('ecarts_annuels_ft', {})
    annuels_vus = [v for k, v in annuels.items() if id_exercice is None or k == id_exercice]
    return {'appels': appels, 'regularisations': regs, 'compte': compte,
            'synthese': synthese_lot(appels, regs, compte, res['pieces_manquantes'], annuels_vus),
            'alertes_justifier': justifier, 'alertes_provision': provision}

def lister_lots(conn):
    """Documentation retirée de la version publique."""
    return _requete(conn, """
        SELECT l.id_lot, l.numero_lot, l.designation, l.id_bien, c.id_copro, c.nom AS nom_copro,
               c.id_syndic, s.nom AS nom_syndic
        FROM copro_lots l
        JOIN copro_coproprietes c ON c.id_copro = l.id_copro
        LEFT JOIN syndics s ON s.id_syndic = c.id_syndic
        ORDER BY c.nom, l.numero_lot""")

def _montant_illisible(valeur, accepte_vide=False):
    """Documentation retirée de la version publique."""
    if valeur is None:
        return not accepte_vide
    return isinstance(valeur, bool) or not isinstance(valeur, int)

def _date_illisible(valeur, accepte_vide=False):
    """Documentation retirée de la version publique."""
    if valeur is None:
        return not accepte_vide
    if not isinstance(valeur, str):
        return True
    try:
        return date.fromisoformat(valeur).isoformat() != valeur
    except ValueError:
        return True

def lignes_illisibles(conn, id_lot):
    """Documentation retirée de la version publique."""
    sortie = []

    def noter(objet, ident, jour, champ, id_releve=None, rang=None):
        sortie.append({'objet': objet, 'id': ident, 'id_releve': id_releve, 'date': jour, 'rang': rang, 'champ': champ})

    for p in _requete(conn, "SELECT id_paiement, date_paiement, montant_centimes FROM copro_paiements WHERE id_lot = ? "
                            "ORDER BY id_paiement", (id_lot,)):
        if _date_illisible(p['date_paiement']):
            noter('paiement', p['id_paiement'], p['date_paiement'], 'date')
        if _montant_illisible(p['montant_centimes']):
            noter('paiement', p['id_paiement'], p['date_paiement'], 'montant')
    for r in _requete(conn, "SELECT id_releve, date_arrete, solde_annonce_centimes, solde_precedent_centimes FROM copro_releves "
                            "WHERE id_lot = ? ORDER BY id_releve", (id_lot,)):
        if _date_illisible(r['date_arrete']):
            noter('releve', r['id_releve'], r['date_arrete'], 'date')
        if _montant_illisible(r['solde_annonce_centimes']) or _montant_illisible(r['solde_precedent_centimes'], True):
            noter('releve', r['id_releve'], r['date_arrete'], 'montant')
        for e in _requete(conn, "SELECT id_ecriture, date_ecriture, debit_centimes, credit_centimes FROM copro_releve_lignes "
                                "WHERE id_releve = ? ORDER BY id_ecriture", (r['id_releve'],)):
            if _date_illisible(e['date_ecriture']):
                noter('ecriture', e['id_ecriture'], r['date_arrete'], 'date', id_releve=r['id_releve'])
            if _montant_illisible(e['debit_centimes']) or _montant_illisible(e['credit_centimes']):
                noter('ecriture', e['id_ecriture'], r['date_arrete'], 'montant', id_releve=r['id_releve'])
    for a in _requete(conn, "SELECT id_appel, rang, date_emission, date_exigibilite, total_annonce_centimes FROM copro_appels "
                            "WHERE id_lot = ? ORDER BY id_appel", (id_lot,)):
        if _date_illisible(a['date_exigibilite']) or _date_illisible(a['date_emission'], True):
            noter('appel', a['id_appel'], a['date_exigibilite'], 'date', rang=a['rang'])
        if _montant_illisible(a['total_annonce_centimes']):
            noter('appel', a['id_appel'], a['date_exigibilite'], 'montant', rang=a['rang'])

        for li in _requete(conn, "SELECT id_ligne, montant_centimes FROM copro_appel_lignes WHERE id_appel = ? ORDER BY id_ligne",
                           (a['id_appel'],)):
            if _montant_illisible(li['montant_centimes']):
                noter('appel_ligne', li['id_ligne'], a['date_exigibilite'], 'montant', rang=a['rang'])
    return sortie

def synthese_tous_les_lots(conn, date_ref=None):
    """Documentation retirée de la version publique."""
    sorties = []
    for lot in lister_lots(conn):
        illisibles = lignes_illisibles(conn, lot['id_lot'])
        if illisibles:
            sorties.append(dict(lot, illisible=illisibles[0]['champ']))
            continue
        try:
            res = controler_lot_sql(conn, lot['id_lot'], date_ref)
        except (TypeError, ValueError) as exc:
            sorties.append(dict(lot, illisible=type(exc).__name__))
            continue
        sorties.append(dict(lot, **res['synthese']))
    return sorties

def proposer_paiements(conn, id_lot, limite=200):
    """Documentation retirée de la version publique."""
    lot = _ligne(conn, 'copro_lots', 'id_lot', id_lot)
    if lot is None:
        return []
    societe = _societe_du_lot(conn, lot)
    if not societe:
        return []
    mouvements = _requete(conn, "SELECT id_ligne, date_operation, libelle, montant FROM releve_bancaire "
                                "WHERE id_societe = ? ORDER BY date_operation DESC, id_ligne", (societe,))
    utilises = [r['id_releve_bancaire'] for r in _requete(
        conn, "SELECT id_releve_bancaire FROM copro_paiements WHERE id_releve_bancaire IS NOT NULL")]
    copro = _ligne(conn, 'copro_coproprietes', 'id_copro', lot['id_copro'])
    nom_syndic = None
    if copro and copro['id_syndic']:
        s = _requete_un(conn, "SELECT nom FROM syndics WHERE id_syndic = ?", (copro['id_syndic'],))
        nom_syndic = s['nom'] if s else None
    return proposer_paiements_depuis(mouvements, utilises, nom_syndic)[:limite]

def debits_rattaches(conn, paiements):
    """Documentation retirée de la version publique."""
    sortie = {}
    for p in paiements:
        if not p.get('id_releve_bancaire'):
            continue
        ligne = _requete_un(conn, "SELECT date_operation, libelle FROM releve_bancaire WHERE id_ligne = ?",
                            (p['id_releve_bancaire'],))
        if ligne is not None:
            sortie[p['id_paiement']] = {'date_operation': ligne['date_operation'] or '', 'libelle': ligne['libelle'] or ''}
    return sortie

def lignes_compte(res, rattaches=None, exercice=None):
    """Documentation retirée de la version publique."""
    compte, dossier = res['compte'], res['dossier']
    rattaches = rattaches or {}
    appels = sorted(res['appels'], key=lambda a: (a['date_exigibilite'], a['id_appel']))
    paiements = sorted(dossier['paiements'], key=lambda p: (p['date_paiement'], p['id_paiement']))
    report = next((r for r in compte['releves'] if r['est_report_initial']), None)
    par_appel = {a['id_appel']: a for a in appels}
    par_paiement = {p['id_paiement']: p for p in paiements}
    par_releve = {r['id_releve']: r for r in compte['releves']}
    exercices = {e['id_exercice']: e for e in dossier['exercices']}
    debut, fin = (exercice['date_debut'], exercice['date_fin']) if exercice else (None, None)

    etats = compte.get('premier_releve', {})
    comptes, sinon = _appels_selon(appels, etats)

    def soldes_au(d):
        recu, recalcule = soldes_compte(comptes, paiements, report, d)
        autre = soldes_compte(sinon, paiements, report, d) if compte.get('doute') else (recu, recalcule)
        if autre == (recu, recalcule):
            return {'solde_recu_centimes': recu, 'solde_recalcule_centimes': recalcule}
        return {'solde_recu_centimes': recu if autre[0] == recu else None,
                'solde_recalcule_centimes': recalcule if autre[1] == recalcule else None, 'solde_a_verifier': True}

    lignes = []
    for ev in compte['evenements']:
        if exercice and not (debut <= ev['date'] <= fin):
            continue
        ligne = {'type': ev['type'], 'date': ev['date'], 'id': ev['id'], 'libelle': '', 'appele_centimes': None,
                 'recalcule_centimes': None, 'ecart_centimes': None, 'base_manquante': False, 'paiement_centimes': None,
                 'debit': None, 'solde_syndic_centimes': None, 'appel': None, 'statut': None, 'nature_ecart': None,
                 'report_initial': False}
        if ev['type'] == 'appel':
            a = par_appel[ev['id']]
            exo = exercices.get(a.get('id_exercice'))
            if a.get('rang') and exo:
                ligne['libelle'] = f"Appel n° {a['rang']} de l'exercice du {_fr(exo['date_debut'])} au {_fr(exo['date_fin'])}"
            elif a.get('rang'):
                ligne['libelle'] = f"Appel n° {a['rang']}"
            else:
                ligne['libelle'] = 'Appel hors budget'
            ligne['appele_centimes'] = a['total_annonce_centimes']
            ligne['recalcule_centimes'] = a['attendu_total_centimes']
            ligne['base_manquante'] = a['attendu_total_centimes'] is None
            if a['attendu_total_centimes'] is not None:
                ligne['ecart_centimes'] = a['total_annonce_centimes'] - a['attendu_total_centimes']
            ligne['libelle'] += {'compris': ' (déjà compris dans le premier relevé)',
                                 'doute': ' (peut-être déjà compris dans le premier relevé)'}.get(etats.get(ev['id']), '')
            ligne.update(appel=a, statut=a['statut'], nature_ecart=a.get('nature_ecart'))
        elif ev['type'] == 'paiement':
            ligne['libelle'] = 'Paiement'
            ligne['paiement_centimes'] = par_paiement[ev['id']]['montant_centimes']
            ligne['debit'] = rattaches.get(ev['id'])
        else:
            r = par_releve[ev['id']]
            ligne['report_initial'] = r['est_report_initial']
            ligne['libelle'] = 'Relevé du syndic (report initial, non vérifié)' if r['est_report_initial'] else 'Relevé du syndic'
            ligne['solde_syndic_centimes'] = r['solde_annonce_centimes']
        if ev['type'] == 'releve':
            ligne.update({cle: par_releve[ev['id']][cle] for cle in ('solde_recu_centimes', 'solde_recalcule_centimes')})
            if par_releve[ev['id']].get('en_doute'):
                ligne['solde_a_verifier'] = True
        else:
            ligne.update(soldes_au(ev['date']))
        lignes.append(ligne)
    ligne_debut = None
    veille = _jour_precedent(debut) if exercice else None
    if veille:
        ligne_debut = dict({'type': 'debut', 'date': veille, 'libelle': 'Solde au début de la période'}, **soldes_au(veille))
    return {'debut': ligne_debut, 'lignes': lignes, 'periode': (debut, fin) if exercice else None}

def conclusion_compte(compte, appels, debits=(), periode=None, pointages=None, reserve=False, debits_autres_lots=None):
    """Documentation retirée de la version publique."""
    from itertools import combinations
    debut_p, fin_p = periode if periode else (None, None)

    def dans(d):
        return (debut_p is None or d >= debut_p) and (fin_p is None or d <= fin_p)

    sortie = {'date_arrete': None, 'conforme': False, 'incomplet': False, 'ecart_centimes': None,
              'parts': {'appels': 0, 'banque': 0, 'inexplique': 0}, 'debits_banque': [], 'lignes_parts': [],
              'phrase_releve': '', 'phrase_paiements': '', 'a_jour': False,
              'phrase_ecritures': '', 'phrase_verification': '', 'details_inexplique': [], 'titre_details_inexplique': ''}
    if compte.get('doute'):
        sortie.update(doute=compte['doute'], phrase_releve=compte['doute']['question'],
                      phrase_paiements="Tant que cette question reste ouverte, votre solde n'est pas affirmé.")
        return sortie
    etats = compte.get('premier_releve', {})
    if etats:
        appels = _appels_selon(appels, etats)[0]
    verifies = [r for r in compte['releves'] if not r['est_report_initial'] and dans(r['date_arrete'])]
    if not verifies:
        sortie['phrase_releve'] = ('Aucun relevé du syndic pour cette période : rien à comparer.' if periode
                                   else 'Aucun relevé du syndic saisi : rien à comparer.')
    else:
        r = verifies[-1]
        d = r['date_arrete']
        sortie['date_arrete'] = d
        pointage = (pointages or {}).get(r['id_releve'])
        report = next((x for x in compte['releves'] if x['est_report_initial']), None)
        debut_compte = report['date_arrete'] if report else None
        lecture = r.get('lecture', 'exigibilite')
        sans_base = [a for a in appels if a['attendu_total_centimes'] is None and _date_entree_compte(a, lecture) <= d
                     and (debut_compte is None or _date_entree_compte(a, lecture) > debut_compte)]
        if r['solde_recalcule_centimes'] is None:
            sortie['incomplet'] = True
            noms = ', '.join((f"appel n° {a['rang']}" if a.get('rang') else 'appel hors budget') + f" du {_fr(a['date_exigibilite'])}"
                             for a in sans_base)
            sortie['phrase_releve'] = (f"Contrôle incomplet : {len(sans_base)} appel(s) sans base de calcul ({noms}). "
                                       f"Le relevé du syndic du {_fr(d)} ne peut pas être comparé au calcul.")
        else:
            ecart = r['solde_annonce_centimes'] - r['solde_recalcule_centimes']
            a_part = r['solde_recu_centimes'] - r['solde_recalcule_centimes']
            reste = r['ecart_releve_centimes']
            b_part, choisis, par_date_illisible = 0, [], False
            if reste < 0:
                candidats = [x for x in debits_pointables(compte, debits) if x['montant_centimes'] > 0 and x.get('date_operation')
                             and x['date_operation'] <= d]
                trouves = [c for taille in (1, 2, 3) for c in combinations(candidats, taille)
                           if sum(x['montant_centimes'] for x in c) == -reste]
                if len(trouves) == 1:
                    b_part, choisis = reste, list(trouves[0])

                illisibles = [x for x in debits_a_date_illisible(debits) if (x.get('montant_centimes') or 0) > 0]
                pool = [(x, False) for x in candidats] + [(x, True) for x in illisibles]
                if any(any(illisible for _x, illisible in c) and sum(x['montant_centimes'] for x, _i in c) == -reste
                       for taille in (1, 2, 3) for c in combinations(pool, taille)):
                    b_part, choisis, par_date_illisible = reste, [], True
            c_part = reste - b_part

            revendiques = [debits_autres_lots[x['id_ligne']] for x in choisis
                           if x.get('id_ligne') in (debits_autres_lots or {})] if b_part else []
            a_verifier = bool(b_part) and (bool(reserve) or bool(revendiques) or par_date_illisible)
            parts = {'appels': a_part, 'banque': b_part, 'inexplique': c_part}
            if a_verifier:
                parts.update(banque=0, banque_a_verifier=b_part)
            sortie.update(ecart_centimes=ecart, debits_banque=choisis, parts=parts)

            def signe(v):
                return ('+' if v > 0 else '') + _eur(v)
            if ecart == 0:
                sortie['conforme'] = True
                compris = {a['id_appel'] for a in appels
                           if lecture == 'emission' and _date_entree_compte(a, lecture) <= d}
                compris |= {i for i, e in etats.items() if e == 'compris'}
                posterieurs = any(ev['type'] in ('appel', 'paiement') and ev['date'] > d and (fin_p is None or ev['date'] <= fin_p)
                                  and not (ev['type'] == 'appel' and ev['id'] in compris) for ev in compte['evenements'])

                precision = ' (solde seul : aucune écriture saisie)' if pointage is None else ''
                sortie['phrase_releve'] = (
                    f"Relevé du {_fr(d)[:5]} conforme à sa date{precision} ; mouvements postérieurs non encore relevés."
                    if posterieurs else f"Le relevé du syndic du {_fr(d)} est conforme{precision}.")
            else:
                sortie['phrase_releve'] = f"Écart de {_eur(ecart)} au relevé du {_fr(d)}, dont :"
                if a_part:
                    sortie['lignes_parts'].append(('appels', f"appels différents du calcul : {signe(a_part)}"))
                if b_part:
                    detail = ' ; '.join(f"débit du {_fr(x['date_operation'])}, {x['libelle']}" for x in choisis)
                    if par_date_illisible:
                        sortie['lignes_parts'].append((
                            'banque_a_verifier', f"paiement peut-être payé en banque, à vérifier : {signe(b_part)} "
                                                 f"(un débit bancaire à date illisible peut l'expliquer) : voir la note sous la conclusion"))
                    elif a_verifier:
                        motif = (' ; '.join(f"ce débit est aussi rapproché d'une écriture du lot n° {numero}" for numero in revendiques)
                                 if revendiques else 'voir la note sous la conclusion')
                        sortie['lignes_parts'].append((
                            'banque_a_verifier', f"paiement peut-être payé en banque, à vérifier : {signe(b_part)} ({detail}) : {motif}"))
                    else:
                        sortie['lignes_parts'].append(('banque', f"paiement payé en banque mais non saisi : {signe(b_part)} ({detail})"))
                if c_part:
                    sortie['lignes_parts'].append((
                        'inexplique', f"reste à faire justifier par le syndic (paiement non imputé ou appel non vu ?) : {signe(c_part)}"))
        if pointage is not None:
            sortie['phrase_ecritures'] = phrase_pointage(pointage)
            if not pointage['somme_verifiee']:
                sortie['phrase_verification'] = 'Écritures non vérifiées : solde précédent non saisi.'
            elif not pointage['somme_coherente']:
                sortie['phrase_verification'] = 'La somme des écritures diffère du solde imprimé : à vérifier.'
            if sortie['parts']['inexplique']:
                sortie['details_inexplique'] = details_a_justifier(pointage)
                sortie['titre_details_inexplique'] = TITRE_DETAILS_A_JUSTIFIER if sortie['details_inexplique'] else ''
            if sortie['conforme'] and not pointage['somme_coherente']:
                sortie['conforme'] = False
                motif = ("écritures non vérifiées : solde précédent non saisi" if not pointage['somme_verifiee']
                         else "la somme des écritures diffère du solde imprimé")
                sortie['phrase_releve'] = f"Relevé du syndic du {_fr(d)} : solde identique au calcul ; {motif}."
    solde = compte['solde_recalcule_centimes']
    jour = _fr(compte['date_solde']) if compte.get('date_solde') else 'ce jour'
    if compte['incomplet'] or solde is None:
        sortie['phrase_paiements'] = ("Contrôle incomplet : le solde de vos paiements n'est pas calculable tant qu'un appel "
                                      "est sans base de calcul.")
    elif solde <= 0:
        sortie['a_jour'] = True
        sortie['phrase_paiements'] = (f"Vous êtes à jour de vos paiements au {jour}"
                                      + (f" (avance de {_eur(-solde)})." if solde < 0 else "."))
    else:
        sortie['phrase_paiements'] = f"Reste dû : {_eur(solde)} au {jour}."
    return sortie

MIGRATION_ID_RELEVE_LIGNES = '20261210_copro_releve_lignes'
FENETRE_POINTAGE_JOURS = 31
MAX_ECRITURES = 200
ETAT_POINTEE, ETAT_ECART, ETAT_A_JUSTIFIER = 'pointee', 'ecart', 'a_justifier'
ETAT_A_VERIFIER = 'a_verifier'
LIBELLES_ETAT = {ETAT_POINTEE: 'Pointée', ETAT_ECART: 'Écart', ETAT_A_JUSTIFIER: 'À justifier', ETAT_A_VERIFIER: 'À vérifier'}
CAUSE_PAYE_EN_BANQUE = 'payé en banque, non saisi comme paiement dans le logiciel'
CAUSE_PAYE_EN_BANQUE_A_VERIFIER = 'payé en banque, à vérifier : voir la note sous la conclusion'
CAUSE_AUCUN_PAIEMENT = 'aucun paiement saisi ne correspond'

_DDL_RELEVE_LIGNES = (
    f"""CREATE TABLE IF NOT EXISTS copro_releve_lignes (
        id_ecriture      INTEGER PRIMARY KEY AUTOINCREMENT,
        id_releve        INTEGER NOT NULL REFERENCES copro_releves(id_releve) ON DELETE CASCADE,
        date_ecriture    TEXT NOT NULL {_chk_date('date_ecriture')},
        libelle          TEXT NOT NULL DEFAULT '',
        debit_centimes   INTEGER NOT NULL DEFAULT 0 CHECK (debit_centimes >= 0),
        credit_centimes  INTEGER NOT NULL DEFAULT 0 CHECK (credit_centimes >= 0),
        CHECK ((debit_centimes > 0) + (credit_centimes > 0) = 1)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_copro_releve_lignes_releve ON copro_releve_lignes(id_releve)",
)

def migrer_copro_releve_lignes(conn):
    """Documentation retirée de la version publique."""
    for instruction in _DDL_RELEVE_LIGNES:
        conn.execute(instruction)
    colonnes = {r[1] for r in conn.execute("PRAGMA table_info(copro_releves)").fetchall()}
    if 'solde_precedent_centimes' not in colonnes:
        conn.execute("ALTER TABLE copro_releves ADD COLUMN solde_precedent_centimes INTEGER")

class SommeEcrituresDifferente(CoproInvalide):
    """Documentation retirée de la version publique."""

    def __init__(self, precedent, debits, credits, calcule, imprime):
        self.calcule_centimes, self.imprime_centimes = calcule, imprime
        super().__init__(f"Le solde précédent ({_eur(precedent)}) plus les écritures ({_eur(debits)} au débit, {_eur(credits)} "
                         f"au crédit) donne {_eur(calcule)}, et non le solde imprimé {_eur(imprime)}. "
                         "Vérifiez la saisie, ou cochez la case.")

def _valider_ecriture(e):
    """Documentation retirée de la version publique."""
    nom = e.get('_nom') or 'Écriture'
    try:
        debit = _entier(e.get('debit_centimes'), 'Débit', borne=BORNE_MONTANT, obligatoire=False) or 0
        credit = _entier(e.get('credit_centimes'), 'Crédit', borne=BORNE_MONTANT, obligatoire=False) or 0
        libelle = _texte(e.get('libelle'), 'Libellé')
        if debit < 0 or credit < 0:
            raise CoproInvalide("un montant négatif n'est pas admis (une écriture est un débit OU un crédit).")
        if _vide(e.get('date_ecriture')):
            raise CoproInvalide("un montant ou un libellé sans date." if (debit or credit or libelle) else "ligne sans date.")
        date_e = _date(e.get('date_ecriture'), 'Date')
        if debit and credit:
            raise CoproInvalide("elle porte à la fois un débit et un crédit : une écriture n'a qu'un sens.")
        if not debit and not credit:
            raise CoproInvalide("une date sans montant.")
    except CoproInvalide as refus:
        raise CoproInvalide(f"{nom} : {refus}") from None
    return date_e, libelle, debit, credit

def remplacer_ecritures_releve(conn, id_releve, valeurs_releve, ecritures, somme_confirmee=False):
    """Documentation retirée de la version publique."""
    try:
        if _ligne(conn, 'copro_releves', 'id_releve', id_releve) is None:
            raise CoproInvalide(f"Introuvable : relevé n°{id_releve}.")
        if len(ecritures) > MAX_ECRITURES:
            raise CoproInvalide(f"Au plus {MAX_ECRITURES} écritures par relevé ({len(ecritures)} saisies).")
        modifier(conn, 'releve', id_releve, **valeurs_releve)
        conn.execute("DELETE FROM copro_releve_lignes WHERE id_releve = ?", (id_releve,))
        for e in ecritures:
            date_e, libelle, debit, credit = _valider_ecriture(e)
            conn.execute("INSERT INTO copro_releve_lignes (id_releve, date_ecriture, libelle, debit_centimes, credit_centimes) "
                         "VALUES (?, ?, ?, ?, ?)", (id_releve, date_e, libelle, debit, credit))
        _verifier_somme_releve(conn, id_releve, somme_confirmee)
    except Exception:
        conn.rollback()
        raise
    return id_releve

def _verifier_somme_releve(conn, id_releve, somme_confirmee=False):
    """Documentation retirée de la version publique."""
    releve = _dict(_ligne(conn, 'copro_releves', 'id_releve', id_releve))
    precedent = releve.get('solde_precedent_centimes')
    if precedent is None:
        return
    total_debit, total_credit = conn.execute("SELECT COALESCE(SUM(debit_centimes), 0), COALESCE(SUM(credit_centimes), 0) "
                                             "FROM copro_releve_lignes WHERE id_releve = ?", (id_releve,)).fetchone()
    calcule, imprime = precedent + total_debit - total_credit, releve['solde_annonce_centimes']
    if calcule != imprime and somme_confirmee != (calcule, imprime):
        raise SommeEcrituresDifferente(precedent, total_debit, total_credit, calcule, imprime)

def modifier_releve(conn, id_releve, valeurs, somme_confirmee=False):
    """Documentation retirée de la version publique."""
    try:
        avant = _dict(_ligne(conn, 'copro_releves', 'id_releve', id_releve))
        modifier(conn, 'releve', id_releve, **valeurs)
        if avant is None or avant['solde_annonce_centimes'] != _ligne(conn, 'copro_releves', 'id_releve', id_releve)['solde_annonce_centimes']:
            _verifier_somme_releve(conn, id_releve, somme_confirmee)
    except Exception:
        conn.rollback()
        raise
    return id_releve

def lire_ecritures_releves(conn, ids_releves):
    """Documentation retirée de la version publique."""
    ids = list(ids_releves)
    if not ids or _requete_un(conn, "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'copro_releve_lignes'") is None:
        return {}
    sortie = {}
    for r in _requete(conn, f"SELECT * FROM copro_releve_lignes WHERE id_releve IN ({_in(ids)}) ORDER BY id_ecriture", ids):
        sortie.setdefault(r['id_releve'], []).append(r)
    return sortie

def _totaux_ecritures(liste):
    return sum(e['debit_centimes'] for e in liste), sum(e['credit_centimes'] for e in liste)

def alertes_ecritures_releves(dossier):
    """Documentation retirée de la version publique."""
    alertes, ecritures = [], dossier.get('ecritures') or {}
    for r in dossier.get('releves', []):
        liste, precedent = ecritures.get(r['id_releve']) or [], r.get('solde_precedent_centimes')
        if precedent is None:
            continue
        debits, credits = _totaux_ecritures(liste)
        calcule = precedent + debits - credits
        if calcule != r['solde_annonce_centimes']:
            alertes.append(_alerte(
                'releve_ecritures_incoherentes',
                f"Relevé arrêté au {_fr(r['date_arrete'])} : le solde précédent ({_eur(precedent)}) plus les écritures "
                f"({_eur(debits)} au débit, {_eur(credits)} au crédit) donne {_eur(calcule)}, et non le solde imprimé "
                f"{_eur(r['solde_annonce_centimes'])} : à vérifier.", 'releve', r['id_releve']))
    return alertes

def _distance(date_e, dates):
    """Documentation retirée de la version publique."""
    jours = [j for j in ((lambda a, b: None if a is None or b is None else abs((a - b).days))(_vers_date(date_e), _vers_date(d))
                         for d in dates) if j is not None]
    return min(jours) if jours else None

def _dates_appel(a):
    return [d for d in (a.get('date_emission'), a['date_exigibilite']) if d]

def _nom_appel(a):
    return f"Appel n° {a['rang']}" if a.get('rang') else f"Appel hors budget du {_fr(a['date_exigibilite'])}"

def _choisir(candidats):
    """Documentation retirée de la version publique."""
    if not candidats:
        return None, []
    minimum = min(d for d, _o in candidats)
    proches = [o for d, o in candidats if d == minimum]
    return (proches[0], []) if len(proches) == 1 else (None, proches)

def pointer_releve(ecritures, appels, paiements, debits_banque, debut, fin, fenetre=FENETRE_POINTAGE_JOURS, deja_pris=(),
                   deja_pris_appels=(), deja_pris_debits=()):
    """Documentation retirée de la version publique."""
    ecr = sorted(ecritures, key=lambda e: (e['date_ecriture'], e['id_ecriture']))
    if debut is None and ecr:
        debut = ecr[0]['date_ecriture']

    def dans(d):
        return bool(d) and (debut is None or d >= debut) and d <= fin

    appels = sorted(appels, key=lambda a: (a['date_exigibilite'], a['id_appel']))
    paiements = sorted(paiements, key=lambda p: (p['date_paiement'], p['id_paiement']))
    appels_p = [a for a in appels if any(dans(d) for d in _dates_appel(a))]
    paiements_p = [p for p in paiements if dans(p['date_paiement'])]

    borne = _vers_date(debut) - timedelta(days=fenetre) if debut is not None else None
    avant = [p for p in paiements if borne is not None and borne.isoformat() <= p['date_paiement'] < debut]

    pris_a, pris_p, pris_b, etat = set(deja_pris_appels), set(deja_pris), set(deja_pris_debits), {}
    pointes = set()

    def fixer(e, code, cause):
        etat[e['id_ecriture']] = (code, cause)

    def candidats(e, objets, pris, cle, montant, dates, tout_montant=False):
        sortie = []
        for o in objets:
            if o[cle] in pris or (not tout_montant and montant(o) != (e['debit_centimes'] or e['credit_centimes'])):
                continue
            d = _distance(e['date_ecriture'], dates(o))
            if d is not None and d <= fenetre:
                sortie.append((d, o))
        return sortie

    def p_dates(p):
        return [p['date_paiement']]

    def b_dates(b):
        return [b['date_operation']]

    par_jour = {}
    for e in ecr:
        if e['debit_centimes'] > 0:
            par_jour.setdefault(e['date_ecriture'], []).append(e)
    for jour, du_releve in sorted(par_jour.items()):
        du_jour = [a for a in appels_p if a['id_appel'] not in pris_a and (a.get('date_emission') or a['date_exigibilite']) == jour]
        if (du_jour and (len(du_releve) > 1 or len(du_jour) > 1)
                and sum(e['debit_centimes'] for e in du_releve) == sum(a['total_annonce_centimes'] for a in du_jour)):
            for e in du_releve:
                fixer(e, ETAT_POINTEE, f"pointés par le total du {_fr(jour)[:5]}")
            pris_a.update(a['id_appel'] for a in du_jour)
            pointes.update(a['id_appel'] for a in du_jour)

    for e in ecr:
        if e['id_ecriture'] in etat:
            continue
        if e['debit_centimes'] > 0:
            choisi, egaux = _choisir(candidats(e, appels_p, pris_a, 'id_appel', lambda a: a['total_annonce_centimes'], _dates_appel))
            if choisi is not None:
                pris_a.add(choisi['id_appel'])
                pointes.add(choisi['id_appel'])
                fixer(e, ETAT_POINTEE, _nom_appel(choisi))
            elif egaux:
                fixer(e, ETAT_A_JUSTIFIER, "plusieurs appels possibles : " + ', '.join(_nom_appel(a) for a in egaux))
        else:
            choisi, egaux = _choisir(candidats(e, paiements_p + avant, pris_p, 'id_paiement', lambda p: p['montant_centimes'],
                                               p_dates))
            if choisi is not None:
                pris_p.add(choisi['id_paiement'])
                fixer(e, ETAT_POINTEE, f"Paiement du {_fr(choisi['date_paiement'])}")
            elif egaux:
                fixer(e, ETAT_A_JUSTIFIER, "plusieurs paiements possibles : "
                      + ', '.join(f"Paiement du {_fr(p['date_paiement'])}" for p in egaux))

    for e in ecr:
        if e['id_ecriture'] in etat:
            continue
        if e['debit_centimes'] > 0:
            dans_fenetre = [o for _d, o in candidats(e, appels_p, pris_a, 'id_appel', None, _dates_appel, tout_montant=True)]
            if len(dans_fenetre) == 1:
                a = dans_fenetre[0]
                pris_a.add(a['id_appel'])
                fixer(e, ETAT_ECART, f"{_nom_appel(a)} : {_eur(e['debit_centimes'])} au relevé contre "
                                     f"{_eur(a['total_annonce_centimes'])} sur l'avis")
            elif dans_fenetre:
                fixer(e, ETAT_A_JUSTIFIER, "plusieurs appels possibles : " + ', '.join(_nom_appel(a) for a in dans_fenetre))
            else:
                fixer(e, ETAT_A_JUSTIFIER, 'aucun appel saisi ne correspond')
        else:
            choisi, egaux = _choisir(candidats(e, debits_banque, pris_b, 'id_ligne', lambda b: b['montant_centimes'], b_dates))
            if choisi is not None:
                pris_b.add(choisi['id_ligne'])
                fixer(e, ETAT_ECART, CAUSE_PAYE_EN_BANQUE)
            elif egaux:
                fixer(e, ETAT_A_JUSTIFIER, "plusieurs débits bancaires possibles : "
                      + ', '.join(f"débit du {_fr(b['date_operation'])}" for b in egaux))
            else:
                fixer(e, ETAT_A_JUSTIFIER, CAUSE_AUCUN_PAIEMENT)
    lignes = [{'id_ecriture': e['id_ecriture'], 'date_ecriture': e['date_ecriture'], 'libelle': e.get('libelle') or '',
               'debit_centimes': e['debit_centimes'], 'credit_centimes': e['credit_centimes'],
               'etat': etat[e['id_ecriture']][0], 'cause': etat[e['id_ecriture']][1]} for e in ecr]
    return {'debut': debut, 'fin': fin, 'ecritures': lignes,
            'paiements_absents': [p for p in paiements_p if p['id_paiement'] not in pris_p],
            'appels_absents': [a for a in appels if dans(a['date_exigibilite']) and a['id_appel'] not in pris_a],
            'paiements_hors_periode': [p for p in avant if p['id_paiement'] not in pris_p],
            'paiements_pris': sorted(pris_p), 'appels_pris': sorted(pris_a), 'debits_pris': sorted(pris_b),
            'appels_pointes': sorted(pointes),
            'nb_pointees': sum(1 for l in lignes if l['etat'] == ETAT_POINTEE),
            'nb_ecarts': sum(1 for l in lignes if l['etat'] == ETAT_ECART),
            'nb_a_justifier': sum(1 for l in lignes if l['etat'] == ETAT_A_JUSTIFIER)}

def pointages_lots(lots):
    """Documentation retirée de la version publique."""
    etats = []
    for dossier, debits in lots:
        releves = sorted(dossier['releves'], key=lambda r: (r['date_arrete'], r['id_releve']))
        etats.append({'dossier': dossier, 'debits': debits, 'releves': releves, 'paiements': set(), 'appels': set(), 'sortie': {}})
    pris_debits = set()
    ordre = sorted((r['date_arrete'], r['id_releve'], k, i) for k, e in enumerate(etats) for i, r in enumerate(e['releves']))
    for _date, _ident, k, i in ordre:
        e = etats[k]
        dossier, releves = e['dossier'], e['releves']
        r = releves[i]
        liste = (dossier.get('ecritures') or {}).get(r['id_releve']) or []
        precedent = r.get('solde_precedent_centimes')
        if not liste and precedent is None:
            continue
        debut = _jour_suivant(releves[i - 1]['date_arrete']) if i else None
        if liste:
            p = pointer_releve(liste, dossier['appels'], dossier['paiements'], e['debits'], debut, r['date_arrete'],
                               deja_pris=e['paiements'], deja_pris_appels=e['appels'], deja_pris_debits=pris_debits)
            e['paiements'].update(p['paiements_pris'])
            e['appels'].update(p['appels_pris'])
            pris_debits.update(p['debits_pris'])
        else:
            p = {'debut': debut, 'fin': r['date_arrete'], 'ecritures': [], 'paiements_absents': [], 'appels_absents': [],
                 'paiements_hors_periode': [], 'paiements_pris': [], 'appels_pris': [], 'debits_pris': [], 'nb_pointees': 0,
                 'nb_ecarts': 0, 'nb_a_justifier': 0, 'sans_ecriture': True}
        debits, credits = _totaux_ecritures(liste)
        p.update(id_releve=r['id_releve'], solde_precedent_centimes=precedent, total_debits_centimes=debits,
                 total_credits_centimes=credits, somme_verifiee=precedent is not None,
                 somme_coherente=precedent is not None and precedent + debits - credits == r['solde_annonce_centimes'])
        e['sortie'][r['id_releve']] = p
    return [e['sortie'] for e in etats]

def debits_pointables(compte, debits):
    """Documentation retirée de la version publique."""
    report = next((r['date_arrete'] for r in compte['releves'] if r['est_report_initial']), None)
    return [x for x in debits if date_valide(x.get('date_operation')) and (report is None or x['date_operation'] > report)]

def debits_a_date_illisible(debits):
    """Documentation retirée de la version publique."""
    return sorted((x for x in debits if not date_valide(x.get('date_operation'))), key=lambda x: str(x.get('id_ligne', '')))

def lots_de_la_societe(conn, id_lot):
    """Documentation retirée de la version publique."""
    lot = _ligne(conn, 'copro_lots', 'id_lot', id_lot)
    societe = _societe_du_lot(conn, lot) if lot is not None else ''
    if not societe:
        return [id_lot]
    return [r['id_lot'] for r in _requete(conn, """
        SELECT l.id_lot FROM copro_lots l JOIN copro_coproprietes c ON c.id_copro = l.id_copro
        LEFT JOIN biens b ON b.id_bien = l.id_bien
        WHERE COALESCE(NULLIF(c.id_societe, ''), NULLIF(b.id_societe, ''), '') = ? ORDER BY l.id_lot""", (societe,))]

def marquer_a_verifier(pointages):
    """Documentation retirée de la version publique."""
    sortie = {}
    for id_releve, p in pointages.items():
        avant = p.get('ecritures') or []
        apres = [dict(e, etat=ETAT_A_VERIFIER, cause=CAUSE_PAYE_EN_BANQUE_A_VERIFIER)
                 if e['etat'] == ETAT_ECART and e['cause'] == CAUSE_PAYE_EN_BANQUE else dict(e) for e in avant]
        marquees = sum(1 for a, b in zip(avant, apres) if a['etat'] != b['etat'])
        copie = dict(p, nb_ecarts=p.get('nb_ecarts', 0) - marquees, nb_a_verifier=p.get('nb_a_verifier', 0) + marquees)
        if 'ecritures' in p:
            copie['ecritures'] = apres
        sortie[id_releve] = copie
    return sortie

def marquer_debits_illisibles(pointages, debits_illisibles):
    """Documentation retirée de la version publique."""
    montants = Counter(x['montant_centimes'] for x in debits_illisibles)
    sortie = {}
    for id_releve, p in pointages.items():
        avant = p.get('ecritures') or []
        apres = [dict(e, etat=ETAT_A_VERIFIER, cause=CAUSE_PAYE_EN_BANQUE_A_VERIFIER)
                 if e['etat'] == ETAT_A_JUSTIFIER and e['cause'] == CAUSE_AUCUN_PAIEMENT
                 and e['credit_centimes'] > 0 and e['credit_centimes'] in montants else dict(e) for e in avant]
        marquees = sum(1 for a, b in zip(avant, apres) if a['etat'] != b['etat'])
        copie = dict(p, nb_a_justifier=p.get('nb_a_justifier', 0) - marquees, nb_a_verifier=p.get('nb_a_verifier', 0) + marquees)
        par_montant = Counter(b['credit_centimes'] for a, b in zip(avant, apres) if a['etat'] != b['etat'])
        au_moins = sum(max(0, k - montants[m]) for m, k in par_montant.items())
        if au_moins:
            copie['nb_a_justifier_au_moins'] = au_moins
        if 'ecritures' in p:
            copie['ecritures'] = apres
        sortie[id_releve] = copie
    return sortie

def phrase_pointage(p):
    """Documentation retirée de la version publique."""
    if p.get('sans_ecriture'):
        return 'Aucune écriture saisie : seule la somme est vérifiée.'
    n, m, e, k = p['nb_a_justifier'], len(p['paiements_absents']), p['nb_ecarts'], len(p['appels_absents'])
    v = p.get('nb_a_verifier', 0)
    if not (n or m or e or k or v):
        return 'Toutes les écritures du relevé sont pointées.'
    au = p.get('nb_a_justifier_au_moins', 0)
    tete = f"au moins {n + au} écriture(s) à justifier ({au} parmi les {v} à vérifier)" if au else f"{n} écriture(s) à justifier"
    phrase = f"{tete}, {m} paiement(s) absent(s) du relevé"
    if e:
        phrase += f", {e} écriture(s) en écart"
    if v:
        phrase += f", {v} écriture(s) à vérifier"
    if k:
        phrase += f", {k} appel(s) absent(s) du relevé"
    return phrase + '.'

TITRE_DETAILS_A_JUSTIFIER = 'Éléments à faire justifier (sans effet sur le montant) :'

def details_a_justifier(p):
    """Documentation retirée de la version publique."""
    sortie = []
    for l in p['ecritures']:
        if l['etat'] == ETAT_A_JUSTIFIER:
            nom = f"{l['libelle']}, " if l['libelle'] else ''
            sortie.append(f"écriture du {_fr(l['date_ecriture'])} à justifier ({nom}{_eur(l['debit_centimes'] or l['credit_centimes'])})")
    for x in p['paiements_absents']:
        sortie.append(f"paiement du {_fr(x['date_paiement'])} absent du relevé ({_eur(x['montant_centimes'])})")
    return sortie

def documents_proposables(conn, id_copro, limite=300):
    """Documentation retirée de la version publique."""
    copro = _ligne(conn, 'copro_coproprietes', 'id_copro', id_copro)
    if copro is None:
        return []
    biens = [r['id_bien'] for r in _requete(conn, "SELECT DISTINCT id_bien FROM copro_lots WHERE id_copro = ? "
                                                  "AND id_bien IS NOT NULL", (id_copro,))]
    clauses, params = [], []
    if copro['id_syndic']:
        clauses.append("(d.type_entite = 'syndic' AND d.id_entite = ?)")
        params.append(copro['id_syndic'])
    if biens:
        marques = _in(biens)
        clauses.append(f"(d.type_entite = 'bien' AND d.id_entite IN ({marques}))")
        params += biens
        clauses.append(f"d.id_document IN (SELECT id_document FROM document_biens WHERE id_bien IN ({marques}))")
        params += biens
    if not clauses:
        return []
    return _requete(conn, f"""SELECT d.id_document, d.type_document, d.nom_fichier, d.date_emission
                              FROM documents d WHERE ({' OR '.join(clauses)}) AND COALESCE(d.archive, 0) = 0
                              ORDER BY d.date_emission DESC, d.id_document LIMIT {int(limite)}""", params)

def lister_coproprietes(conn):
    """Documentation retirée de la version publique."""
    return _requete(conn, """
        SELECT c.id_copro, c.nom, c.adresse, c.id_syndic, s.nom AS nom_syndic,
               (SELECT COUNT(*) FROM copro_lots l WHERE l.id_copro = c.id_copro) AS nb_lots
        FROM copro_coproprietes c LEFT JOIN syndics s ON s.id_syndic = c.id_syndic
        ORDER BY c.nom, c.id_copro""")

def roles_pieces_exercice(exercice):
    """Documentation retirée de la version publique."""
    roles = []
    if exercice['statut_budget'] == 'vote' or exercice.get('autorisation_art43'):
        roles.append('pv_budget')
    if exercice.get('comptes_approuves') == 1:
        roles += ['comptes', 'etat_individuel']
    return roles

def pieces_par_objet(conn, objet, ids):
    """Documentation retirée de la version publique."""
    ids = list(ids)
    if not ids:
        return {}
    lignes = _requete(conn, f"SELECT p.id_objet, p.role, p.id_document, d.nom_fichier, d.id_document AS existe "
                            f"FROM copro_pieces p LEFT JOIN documents d ON d.id_document = p.id_document "
                            f"WHERE p.objet = ? AND p.id_objet IN ({_in(ids)}) ORDER BY p.role, p.id_document",
                      [objet] + ids)
    sortie = {i: [] for i in ids}
    for r in lignes:
        sortie[r['id_objet']].append({'role': r['role'], 'id_document': r['id_document'],
                                      'existe': r['existe'] is not None, 'nom_fichier': r['nom_fichier'] or ''})
    return sortie
