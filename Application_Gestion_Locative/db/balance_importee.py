"""Documentation retirée de la version publique."""
import hashlib
import itertools
import json
import logging
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from services import import_balance as ib
from services.import_balance import ImportBalanceInvalide

ID_MIGRATION = '20261108_cpt5_balance_importee'

_FORMAT_DATE = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]"
_SAVEPOINTS = itertools.count(1)

def _controle_date(colonne):
    """Documentation retirée de la version publique."""
    return (f"CHECK (typeof({colonne}) = 'text' AND length({colonne}) = 10 AND {colonne} GLOB '{_FORMAT_DATE}' "
            f"AND date({colonne}) IS {colonne})")

def _centimes_entier(colonne, positif=True):
    """Documentation retirée de la version publique."""
    return f"CHECK (typeof({colonne}) = 'integer'{f' AND {colonne} >= 0' if positif else ''})"

DDL_BALANCE_IMPORTEE = f"""CREATE TABLE IF NOT EXISTS balance_importee (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe            TEXT NOT NULL REFERENCES societes(id_societe),
    id_exercice           TEXT NOT NULL REFERENCES exercices_comptables(id_exercice),
    nature                TEXT NOT NULL CHECK (nature IN ('cloture', 'ouverture')),
    source                TEXT NOT NULL CHECK (source IN ('fec', 'balance_csv', 'saisie')),
    nom_fichier           TEXT NOT NULL DEFAULT '',
    empreinte_sha256      TEXT NOT NULL CHECK (typeof(empreinte_sha256) = 'text' AND length(empreinte_sha256) = 64),
    encodage              TEXT NOT NULL DEFAULT '',
    importee_le           TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    total_debit_centimes  INTEGER NOT NULL {_centimes_entier('total_debit_centimes')},
    total_credit_centimes INTEGER NOT NULL {_centimes_entier('total_credit_centimes')},
    CHECK (total_debit_centimes = total_credit_centimes)
)"""

DDL_LIGNES = f"""CREATE TABLE IF NOT EXISTS balance_importee_lignes (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    id_balance       INTEGER NOT NULL REFERENCES balance_importee(id) ON DELETE RESTRICT,
    compte           TEXT NOT NULL CHECK (typeof(compte) = 'text' AND length(compte) BETWEEN 3 AND 10
                                          AND compte NOT GLOB '*[^0-9]*'),
    compte_aux       TEXT NOT NULL DEFAULT '',
    libelle          TEXT NOT NULL DEFAULT '',
    debit_centimes   INTEGER NOT NULL {_centimes_entier('debit_centimes')},
    credit_centimes  INTEGER NOT NULL {_centimes_entier('credit_centimes')}
)"""

DDL_RELEVES = f"""CREATE TABLE IF NOT EXISTS releves_soldes (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe        TEXT NOT NULL REFERENCES societes(id_societe),
    compte            TEXT NOT NULL CHECK (typeof(compte) = 'text' AND compte GLOB '512*' AND length(compte) <= 10
                                           AND compte NOT GLOB '*[^0-9]*'),
    date_solde        TEXT NOT NULL {_controle_date('date_solde')},
    solde_centimes    INTEGER NOT NULL {_centimes_entier('solde_centimes', positif=False)},
    reference_releve  TEXT NOT NULL DEFAULT '',
    saisi_le          TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
)"""

DDL_INDEX = (
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_balance_importee_unique "
    "ON balance_importee (id_societe, id_exercice, nature, empreinte_sha256)",
    "CREATE INDEX IF NOT EXISTS idx_balance_importee_lignes_balance ON balance_importee_lignes (id_balance)",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_releves_soldes_unique ON releves_soldes (id_societe, compte, date_solde)",
)

DECLENCHEURS = (
    ('trg_balance_importee_pas_de_modification', 'balance_importee', 'UPDATE',
     'Une balance importée ne se modifie pas : importez une nouvelle balance, la dernière fait foi.'),
    ('trg_balance_importee_pas_de_suppression', 'balance_importee', 'DELETE',
     'Une balance importée ne se supprime pas : importez une nouvelle balance, la dernière fait foi.'),
    ('trg_balance_importee_lignes_pas_de_modification', 'balance_importee_lignes', 'UPDATE',
     'Les lignes d une balance importée ne se modifient pas : importez une nouvelle balance.'),
    ('trg_balance_importee_lignes_pas_de_suppression', 'balance_importee_lignes', 'DELETE',
     'Les lignes d une balance importée ne se suppriment pas : importez une nouvelle balance.'),
    ('trg_releves_soldes_pas_de_suppression', 'releves_soldes', 'DELETE',
     'Un solde de relevé ne se supprime pas : saisissez-le de nouveau en cochant Remplacer.'),
)

def migrer_balance_importee(conn):
    """Documentation retirée de la version publique."""
    for ddl in (DDL_BALANCE_IMPORTEE, DDL_LIGNES, DDL_RELEVES) + DDL_INDEX:
        conn.execute(ddl)
    for nom, table, evenement, message in DECLENCHEURS:
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS {nom} BEFORE {evenement} ON {table} "
                     f"BEGIN SELECT RAISE(ABORT, '{message}'); END")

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
    nom = f"cpt5_sp_{next(_SAVEPOINTS)}"
    conn.execute(f"SAVEPOINT {nom}")
    try:
        yield
    except BaseException:
        conn.execute(f"ROLLBACK TO {nom}")
        conn.execute(f"RELEASE {nom}")
        raise
    conn.execute(f"RELEASE {nom}")

def journaliser(conn, type_action, id_societe, entite_id, description, apres=None, maintenant=None):
    """Documentation retirée de la version publique."""
    conn.execute(
        "INSERT INTO journal_audit (date_action, type_action, entite_type, entite_id, description, detail_avant, "
        "detail_apres, est_automatique, id_societe) VALUES (?, ?, 'balance_importee', ?, ?, '', ?, 0, ?)",
        (_maintenant(maintenant), type_action, str(entite_id), description,
         json.dumps(apres, ensure_ascii=False) if apres is not None else '', id_societe))

def exercice_de(conn, id_societe, id_exercice):
    """Documentation retirée de la version publique."""
    if not ligne_sql(conn, "SELECT 1 AS ok FROM societes WHERE id_societe = ?", (id_societe,)):
        raise ImportBalanceInvalide("Société introuvable : choisissez une société de la liste.")
    exercice = ligne_sql(conn, "SELECT * FROM exercices_comptables WHERE id_exercice = ?", (id_exercice,))
    if not exercice:
        raise ImportBalanceInvalide("Exercice introuvable : choisissez un exercice de la liste "
                                    "(créez-le d'abord dans « Comptes et exercices » s'il manque).")
    if exercice['id_societe'] != id_societe:
        raise ImportBalanceInvalide("Cet exercice n'appartient pas à la société choisie : choisissez un exercice de la liste.")
    if exercice['archive']:
        raise ImportBalanceInvalide("Cet exercice est archivé : choisissez un exercice de la liste.")
    return exercice

def verifier_plancher(conn, exercice, nature):
    """Documentation retirée de la version publique."""
    from db.plancher import date_plancher, libelle_plancher
    plancher = date_plancher(conn)
    libelle = libelle_plancher(conn)
    if nature == 'cloture':
        if exercice['date_fin'] < plancher:
            raise ImportBalanceInvalide(
                "Le logiciel ne contient pas de données avant le %s : la clôture de cet exercice (fin le %s) n'est pas "
                "importable. Importez le bilan d'ouverture de l'exercice suivant." % (libelle, ib.date_fr(exercice['date_fin'])))
        return
    if exercice['date_debut'] >= plancher:
        return
    if exercice['date_fin'] >= plancher and not ligne_sql(
            conn, "SELECT 1 AS ok FROM exercices_comptables WHERE id_societe = ? AND archive = 0 AND id_exercice <> ? "
                  "AND date_debut < ? AND date_fin >= ?",
            (exercice['id_societe'], exercice['id_exercice'], exercice['date_debut'], plancher)):
        return
    raise ImportBalanceInvalide(
        "Le logiciel ne contient pas de données avant le %s : l'ouverture de cet exercice (début le %s) n'est pas "
        "importable. Importez le bilan d'ouverture de l'exercice suivant." % (libelle, ib.date_fr(exercice['date_debut'])))

@dataclass
class Apercu:
    """Documentation retirée de la version publique."""
    exercice: dict
    nature: str
    source: str
    nom_fichier: str
    empreinte: str
    encodage: str
    separateur: str
    lignes: list
    controle: ib.ControleEquilibre
    nb_ecritures: int = 0
    nb_ecritures_hors_periode: int = 0
    nb_ecritures_hors_a_nouveaux: int = 0
    avertissements: list = field(default_factory=list)
    doublon: dict = None

def _doublon(conn, id_societe, id_exercice, nature, empreinte):
    return ligne_sql(conn, "SELECT id, importee_le FROM balance_importee WHERE id_societe = ? AND id_exercice = ? "
                           "AND nature = ? AND empreinte_sha256 = ?", (id_societe, id_exercice, nature, empreinte))

def _message_doublon(doublon, source='fec'):
    quand = str(doublon['importee_le'])
    le = ib.date_fr(quand[:10]) + (' à ' + quand[11:16] if len(quand) >= 16 else '')
    if source == 'saisie':
        return ("Cette balance est déjà saisie (le %s) : rien n'a été enregistré. Pour la corriger, saisissez la balance "
                "corrigée." % le)
    return ("Cette balance est déjà importée (le %s) : rien n'a été enregistré. Pour la corriger, importez une version "
            "corrigée du fichier." % le)

def balance_deja_enregistree(conn, id_societe, id_exercice, nature, empreinte):
    """Documentation retirée de la version publique."""
    return _doublon(conn, id_societe, id_exercice, nature, empreinte)

def _quand_fr(importee_le):
    quand = str(importee_le)
    return ib.date_fr(quand[:10]) + (' à ' + quand[11:16] if len(quand) >= 16 else '')

def message_deja_enregistree(conn, id_societe, id_exercice, nature, doublon):
    """Documentation retirée de la version publique."""
    courante = balance_courante(conn, id_societe, id_exercice, nature)
    le = _quand_fr(doublon['importee_le'])
    if courante is not None and courante['id'] != doublon['id']:
        return ("Cette balance est déjà enregistrée (le %s), mais une version plus récente (le %s) fait foi pour cet "
                "exercice : rien n'a été enregistré." % (le, _quand_fr(courante['importee_le'])))
    return "Cette balance est déjà enregistrée (le %s) : rien de plus à faire, elle fait foi pour cet exercice." % le

def analyser_fichier(conn, id_societe, id_exercice, nature, nom_fichier, octets):
    """Documentation retirée de la version publique."""
    if nature not in ib.NATURES:
        raise ImportBalanceInvalide("Nature inconnue : choisissez « clôture » ou « bilan d'ouverture ».")
    if len(octets) > ib.TAILLE_MAX_FICHIER:
        raise ImportBalanceInvalide(
            "Fichier trop volumineux (%d Mo au plus) : exportez une période plus courte ou une balance plutôt que le FEC."
            % (ib.TAILLE_MAX_FICHIER // (1024 * 1024)))
    exercice = exercice_de(conn, id_societe, id_exercice)
    verifier_plancher(conn, exercice, nature)
    lecture = ib.lire_fichier(octets)
    ecritures_periode = []
    hors_periode = hors_a_nouveaux = 0
    if lecture.source == 'fec':
        ecritures_periode = ib.ecritures_retenues(lecture.ecritures, nature, exercice['date_debut'], exercice['date_fin'])

        hors_periode = sum(1 for e in lecture.ecritures if e.date > exercice['date_fin'])
        hors_a_nouveaux = len(lecture.ecritures) - hors_periode - len(ecritures_periode)
        lignes = ib.balance_depuis_fec(ecritures_periode, exercice['date_fin'])
        if nature == 'ouverture':
            ib.controler_ouverture_sans_charges_ni_produits(lignes)
        controle = ib.controler_equilibre(lignes, ecritures_periode)
    else:
        lignes = lecture.lignes
        if nature == 'ouverture':
            ib.controler_ouverture_sans_charges_ni_produits(lignes)
        controle = ib.controler_equilibre(lignes)
    empreinte = hashlib.sha256(octets).hexdigest()

    nb_ecritures = len({(e.journal, e.ecriture_num, e.date) for e in ecritures_periode})
    return Apercu(exercice=exercice, nature=nature, source=lecture.source, nom_fichier=nom_fichier or '',
                  empreinte=empreinte, encodage=lecture.encodage, separateur=lecture.separateur, lignes=lignes,
                  controle=controle, nb_ecritures=nb_ecritures, nb_ecritures_hors_periode=hors_periode,
                  nb_ecritures_hors_a_nouveaux=hors_a_nouveaux, avertissements=list(lecture.avertissements),
                  doublon=_doublon(conn, id_societe, id_exercice, nature, empreinte))

def analyser_saisie(conn, id_societe, id_exercice, nature, lignes_brutes):
    """Documentation retirée de la version publique."""
    if nature not in ib.NATURES:
        raise ImportBalanceInvalide("Nature inconnue : choisissez « clôture » ou « bilan d'ouverture ».")
    exercice = exercice_de(conn, id_societe, id_exercice)
    verifier_plancher(conn, exercice, nature)
    avertissements = []
    lignes = ib.lignes_depuis_saisie(lignes_brutes, avertissements)
    if nature == 'ouverture':
        ib.controler_ouverture_sans_charges_ni_produits(lignes)
    empreinte = ib.empreinte_lignes(lignes)
    return Apercu(exercice=exercice, nature=nature, source='saisie', nom_fichier='', empreinte=empreinte, encodage='',
                  separateur='', lignes=lignes, controle=ib.controler_equilibre(lignes), avertissements=avertissements,
                  doublon=_doublon(conn, id_societe, id_exercice, nature, empreinte))

def enregistrer_apercu(conn, apercu, maintenant=None):
    """Documentation retirée de la version publique."""
    if not apercu.controle.equilibre:
        raise ImportBalanceInvalide(apercu.controle.message)
    if apercu.doublon:
        raise ImportBalanceInvalide(_message_doublon(apercu.doublon, apercu.source))
    if apercu.nature == 'ouverture':
        ib.controler_ouverture_sans_charges_ni_produits(apercu.lignes)
    id_societe, id_exercice = apercu.exercice['id_societe'], apercu.exercice['id_exercice']

    verifier_plancher(conn, exercice_de(conn, id_societe, id_exercice), apercu.nature)
    quand = _maintenant(maintenant)
    try:
        with _atomique(conn):
            curseur = conn.execute(
                "INSERT INTO balance_importee (id_societe, id_exercice, nature, source, nom_fichier, empreinte_sha256, "
                "encodage, importee_le, total_debit_centimes, total_credit_centimes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (id_societe, id_exercice, apercu.nature, apercu.source, apercu.nom_fichier, apercu.empreinte,
                 apercu.encodage, quand, apercu.controle.total_debit, apercu.controle.total_credit))
            id_balance = curseur.lastrowid
            conn.executemany(
                "INSERT INTO balance_importee_lignes (id_balance, compte, compte_aux, libelle, debit_centimes, "
                "credit_centimes) VALUES (?, ?, ?, ?, ?, ?)",
                [(id_balance, l.compte, l.compte_aux, l.libelle, l.debit, l.credit) for l in apercu.lignes])
    except sqlite3.IntegrityError as exc:
        logging.warning("Enregistrement de la balance refusé par la base : %s", exc, exc_info=exc)
        raise ImportBalanceInvalide("Enregistrement refusé par la base : vérifiez les lignes de la balance ; le détail est dans le journal.") from exc
    return id_balance

def importer_fichier(conn, id_societe, id_exercice, nature, nom_fichier, octets, maintenant=None):
    """Documentation retirée de la version publique."""
    return enregistrer_apercu(conn, analyser_fichier(conn, id_societe, id_exercice, nature, nom_fichier, octets), maintenant)

def importer_saisie(conn, id_societe, id_exercice, nature, lignes_brutes, maintenant=None):
    """Documentation retirée de la version publique."""
    return enregistrer_apercu(conn, analyser_saisie(conn, id_societe, id_exercice, nature, lignes_brutes), maintenant)

def balance(conn, id_balance):
    return ligne_sql(conn, "SELECT * FROM balance_importee WHERE id = ?", (id_balance,))

def lignes_de(conn, id_balance):
    """Documentation retirée de la version publique."""
    return [ib.LigneBalance(compte=r['compte'], compte_aux=r['compte_aux'], libelle=r['libelle'],
                            debit=r['debit_centimes'], credit=r['credit_centimes'], numero=r['id'])
            for r in lignes_sql(conn, "SELECT * FROM balance_importee_lignes WHERE id_balance = ? ORDER BY compte, compte_aux, id",
                                (id_balance,))]

def balance_courante(conn, id_societe, id_exercice, nature):
    """Documentation retirée de la version publique."""
    return ligne_sql(conn, "SELECT * FROM balance_importee WHERE id_societe = ? AND id_exercice = ? AND nature = ? "
                           "ORDER BY id DESC LIMIT 1", (id_societe, id_exercice, nature))

def historique(conn, id_societe, id_exercice, nature):
    return lignes_sql(conn, "SELECT * FROM balance_importee WHERE id_societe = ? AND id_exercice = ? AND nature = ? "
                            "ORDER BY id DESC", (id_societe, id_exercice, nature))

def exercice_par_id(conn, id_exercice):
    return ligne_sql(conn, "SELECT * FROM exercices_comptables WHERE id_exercice = ?", (id_exercice,))

def nom_societe(conn, id_societe):
    ligne = ligne_sql(conn, "SELECT nom_societe FROM societes WHERE id_societe = ?", (id_societe,))
    return ligne['nom_societe'] if ligne else id_societe

def exercice_precedent(conn, exercice):
    """Documentation retirée de la version publique."""
    veille = (date.fromisoformat(exercice['date_debut']) - timedelta(days=1)).isoformat()
    return ligne_sql(conn, "SELECT * FROM exercices_comptables WHERE id_societe = ? AND date_fin = ? AND archive = 0 "
                           "ORDER BY id_exercice LIMIT 1", (exercice['id_societe'], veille))

def exercice_suivant(conn, exercice):
    lendemain = (date.fromisoformat(exercice['date_fin']) + timedelta(days=1)).isoformat()
    return ligne_sql(conn, "SELECT * FROM exercices_comptables WHERE id_societe = ? AND date_debut = ? AND COALESCE(archive, 0) = 0 "
                           "ORDER BY id_exercice LIMIT 1", (exercice['id_societe'], lendemain))

def saisir_releve_solde(conn, id_societe, compte, date_solde, solde_texte, reference='', remplacer=False, maintenant=None):
    """Documentation retirée de la version publique."""
    from db.plancher import date_plancher, libelle_plancher
    if not ligne_sql(conn, "SELECT 1 AS ok FROM societes WHERE id_societe = ?", (id_societe,)):
        raise ImportBalanceInvalide("Société introuvable : choisissez une société de la liste.")
    compte = (compte or '').strip()
    if not (compte.startswith('512') and compte.isascii() and compte.isdigit() and len(compte) <= 10):
        raise ImportBalanceInvalide("Compte bancaire illisible « %s » : indiquez un compte 512… (par exemple 512000)." % compte)
    try:
        jour = date.fromisoformat((date_solde or '').strip())
    except ValueError:
        raise ImportBalanceInvalide("Date du relevé illisible « %s » : choisissez-la dans le calendrier." % (date_solde or '')) from None
    if jour.isoformat() < date_plancher(conn):
        raise ImportBalanceInvalide("Le logiciel ne contient pas de données avant le %s : choisissez une date de relevé "
                                    "à partir de cette date." % libelle_plancher(conn))
    if not (solde_texte or '').strip():
        raise ImportBalanceInvalide("Saisissez le solde lu sur le relevé (négatif si le compte est à découvert).")
    from helpers import avec_raison, centimes_saisis_ou_none
    centimes = centimes_saisis_ou_none(solde_texte)
    if centimes is None:
        raise ImportBalanceInvalide(avec_raison("Solde illisible « %s ». Il n'est pas lu comme 0 : écrivez par exemple 1234,56 ou "
                                    "1 234,56 (négatif si le compte est à découvert)." % (solde_texte or ''), solde_texte))
    reference = (reference or '').strip()
    existant = ligne_sql(conn, "SELECT * FROM releves_soldes WHERE id_societe = ? AND compte = ? AND date_solde = ?",
                         (id_societe, compte, jour.isoformat()))
    quand = _maintenant(maintenant)
    with _atomique(conn):
        if existant and not remplacer:
            raise ImportBalanceInvalide(
                "Un solde est déjà saisi pour le compte %s au %s (%s). Cochez « Remplacer » pour le corriger."
                % (compte, ib.date_fr(jour.isoformat()), ib.euros(existant['solde_centimes'])))
        if existant:
            conn.execute("UPDATE releves_soldes SET solde_centimes = ?, reference_releve = ?, saisi_le = ? WHERE id = ?",
                         (centimes, reference, quand, existant['id']))
            identifiant = existant['id']
        else:
            identifiant = conn.execute(
                "INSERT INTO releves_soldes (id_societe, compte, date_solde, solde_centimes, reference_releve, saisi_le) "
                "VALUES (?, ?, ?, ?, ?, ?)", (id_societe, compte, jour.isoformat(), centimes, reference, quand)).lastrowid
        if existant:
            journaliser(conn, 'releve_solde_remplace', id_societe, identifiant,
                        "Solde de relevé remplacé : compte %s au %s, %s au lieu de %s" % (
                            compte, ib.date_fr(jour.isoformat()), ib.euros(centimes), ib.euros(existant['solde_centimes'])),
                        {'compte': compte, 'date_solde': jour.isoformat(), 'solde_centimes': centimes,
                         'avant_centimes': existant['solde_centimes'], 'reference_avant': existant['reference_releve']},
                        maintenant=quand)
    return identifiant

def releves_a_la_date(conn, id_societe, jour):
    """Documentation retirée de la version publique."""
    return {r['compte']: r['solde_centimes'] for r in lignes_sql(
        conn, "SELECT compte, solde_centimes FROM releves_soldes WHERE id_societe = ? AND date_solde = ?", (id_societe, jour))}

def liste_releves(conn, id_societe=None):
    if id_societe:
        return lignes_sql(conn, "SELECT * FROM releves_soldes WHERE id_societe = ? ORDER BY date_solde DESC, compte", (id_societe,))
    return lignes_sql(conn, "SELECT * FROM releves_soldes ORDER BY date_solde DESC, compte")

def sans_partie_double(conn, id_societe):
    """Documentation retirée de la version publique."""
    from db import fiscal_preparation
    societe = ligne_sql(conn, "SELECT regime_fiscal, regime_fiscal_2026 FROM societes WHERE id_societe = ?", (id_societe,))
    if not societe:
        return False
    regime = fiscal_preparation.regime_effectif(societe).strip().upper()
    return regime == 'IR' or regime.endswith('-IR') or regime.startswith('MICRO')

def est_personne_physique(conn, id_societe):
    """Documentation retirée de la version publique."""
    from db.formes_juridiques import PERSONNE_PHYSIQUE, nature_fiscale_entite
    societe = ligne_sql(conn, "SELECT forme_juridique FROM societes WHERE id_societe = ?", (id_societe,))
    return bool(societe) and nature_fiscale_entite(societe['forme_juridique']) == PERSONNE_PHYSIQUE

def controle_chaine(conn, exercice, affectation=None):
    """Documentation retirée de la version publique."""
    if sans_partie_double(conn, exercice['id_societe']):
        return 'sans_objet', None, {}
    precedent = exercice_precedent(conn, exercice)
    if precedent is None:
        return 'premier', None, {}
    from db.plancher import date_plancher
    if precedent['date_fin'] < date_plancher(conn):
        return 'premier', None, {'precedent': precedent, 'avant_plancher': True}
    ouverture = balance_courante(conn, exercice['id_societe'], exercice['id_exercice'], 'ouverture')
    cloture = balance_courante(conn, exercice['id_societe'], precedent['id_exercice'], 'cloture')
    details = {'ouverture': ouverture, 'cloture_precedente': cloture, 'precedent': precedent}
    if ouverture is None or cloture is None:
        return 'a_importer', None, details
    lignes_ouverture, lignes_cloture = lignes_de(conn, ouverture['id']), lignes_de(conn, cloture['id'])
    details['personne_physique'] = personne_physique = est_personne_physique(conn, exercice['id_societe'])
    if affectation is None:
        resultat = ib.verdict_automatique(lignes_ouverture, lignes_cloture, personne_physique)
    else:
        resultat = ib.comparer_ouverture_cloture(lignes_ouverture, lignes_cloture, affectation, personne_physique)
    if resultat.verdict == 'non_demontrable':
        statut = 'egal' if not resultat.ecarts_bruts else 'non_demontrable'
    else:
        statut = resultat.verdict
    return statut, resultat, details

def controle_banque(conn, exercice):
    """Documentation retirée de la version publique."""
    cloture = balance_courante(conn, exercice['id_societe'], exercice['id_exercice'], 'cloture')
    if cloture is None:
        return None
    return ib.comparer_banque_releve(lignes_de(conn, cloture['id']),
                                     releves_a_la_date(conn, exercice['id_societe'], exercice['date_fin']))

def synthese_exercices(conn, id_societe=None):
    """Documentation retirée de la version publique."""
    filtre, params = ('WHERE e.id_societe = ?', (id_societe,)) if id_societe else ('', ())
    exercices = lignes_sql(
        conn, "SELECT DISTINCT e.*, s.nom_societe FROM exercices_comptables e JOIN balance_importee b "
              "ON b.id_exercice = e.id_exercice JOIN societes s ON s.id_societe = e.id_societe " + filtre +
              " ORDER BY s.nom_societe, e.date_debut DESC", params)
    resultat = []
    for e in exercices:
        cloture = balance_courante(conn, e['id_societe'], e['id_exercice'], 'cloture')
        ouverture = balance_courante(conn, e['id_societe'], e['id_exercice'], 'ouverture')
        statut_chaine, comparaison, details = controle_chaine(conn, e)
        banque = controle_banque(conn, e)
        resultat.append({'exercice': e, 'cloture': cloture, 'ouverture': ouverture, 'statut_chaine': statut_chaine,
                         'sans_partie_double': statut_chaine == 'sans_objet',
                         'comparaison': comparaison, 'details_chaine': details, 'banque': banque,
                         'nb_versions': len(lignes_sql(conn, "SELECT id FROM balance_importee WHERE id_exercice = ?",
                                                       (e['id_exercice'],)))})
    return resultat
