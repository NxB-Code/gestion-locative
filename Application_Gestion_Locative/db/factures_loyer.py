# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re
import sqlite3
from datetime import date

from db.core import get_db_context
from services.refus_metier import RefusMetier

ID_MIGRATION = '20261212_tvaloy_l7f2_factures_loyer'

TEXTE_MONTANTS_CHANGES = ("Les montants ont changé depuis l'émission de la facture {numero} du {date} : l'avis émis ne peut "
                          "plus être imprimé. Rétablissez l'échéance telle qu'elle a été facturée ; la correction par avoir "
                          "viendra dans une prochaine version.")
TEXTE_DEJA_FACTURE_MOIS = "Ce mois figure déjà dans la facture {numero} du {date} : imprimez l'avis émis."
TEXTE_DEJA_FACTURE_TRIMESTRE = "Un mois de ce trimestre figure déjà dans la facture {numero} du {date} : imprimez l'avis émis."
TEXTE_REFUS_EMISSION = "Cet avis ne peut pas être émis : {raison}."
RAISON_DATE_ANTERIEURE = "date antérieure à la dernière facture émise"

RAISON_REGLAGE_NON = "la société n'a pas choisi que l'avis tienne lieu de facture"
RAISON_LOYER_NON_GENERE = "le loyer de la période n'est pas généré : générez-le d'abord"
RAISON_SANS_TVA = "l'avis ne montre pas de TVA"
RAISON_PAS_LOCAL_COMMERCIAL = "le bien n'est pas un local commercial"
RAISON_REMBOURSEMENT_CHARGES = "l'avis porte un remboursement de charges, que la facture ne reprend pas encore"

RAISON_SOCIETE_INCOMPLETE = "la fiche de la société n'indique pas {champs}"
RAISON_BAIL_INCOMPLET = "la fiche du bail n'indique pas {champs}"
TEXTE_LIEN_FICHE_SOCIETE = "Compléter la fiche de la société"
TEXTE_LIEN_FICHE_BAIL = "Compléter la fiche du bail"
TEXTE_SIGNAL_EXIGIBILITE = ("Le paiement de la TVA (sur les encaissements ou sur les débits) n'est pas indiqué sur la fiche de la société : "
                            "la facture ne porte pas la mention des débits.")

RAISON_MOIS_PARTIEL = ("en {mois}, le locataire n'occupe qu'une partie du mois (entrée ou sortie en cours de mois), ce que la facture ne sait "
                       "pas encore écrire. Établissez cette facture hors du logiciel pour l'instant")

RAISON_TVA_DIFFERENTE = ("la TVA enregistrée ({mois}) ne correspond plus à la fiche du bien ou au bail. Recalculez-la d'abord. Si la fiche "
                         "ou le bail n'a changé que pour la suite, remettez l'ancien réglage, émettez l'avis, puis refaites le changement")

TEXTE_REIMPRESSION = ("Une réimpression reprend les fiches d'aujourd'hui (société, bail, bien) : le document remis le jour de "
                      "l'émission fait foi.")
TEXTE_REFUS_BASE = "L'avis n'a pas pu être émis : rien n'a été enregistré. Rechargez la page, puis recommencez."

TEXTE_NUMERO_CHANGE = "Le numéro montré n'est plus le prochain : rechargez la page."
TEXTE_DATE_REMISE_MANQUANTE = "Saisissez la date écrite sur l'avis remis."
TEXTE_DATE_REMISE_AVANT_DONNEES = ("La date écrite sur l'avis remis ne peut pas être antérieure au {date}, date des données "
                                   "restaurées.")
TEXTE_DATE_REMISE_AVANT_FACTURE = ("La date écrite sur l'avis remis ne peut pas être antérieure au {date}, date de la dernière "
                                   "facture de la société.")
TEXTE_DATE_REMISE_FUTURE = "La date écrite sur l'avis remis ne peut pas être postérieure à aujourd'hui."
TEXTE_DATE_REMISE_HORS_RESTAURATION = "La date d'un avis remis ne se saisit qu'après une restauration : rechargez la page."

_DATE_ISO = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]"
_ENTIER_POSITIF = "typeof({c}) = 'integer' AND {c} > 0"
_MONTANT = "typeof({c}) = 'integer' AND {c} >= 0"

DDL_FACTURES = f"""CREATE TABLE IF NOT EXISTS factures_loyer (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe       TEXT NOT NULL CHECK (length(trim(id_societe)) > 0),
    id_locataire     TEXT NOT NULL CHECK (length(trim(id_locataire)) > 0),
    numero           NOT NULL CHECK ({_ENTIER_POSITIF.format(c='numero')}),
    date_emission    NOT NULL CHECK (typeof(date_emission) = 'text' AND length(date_emission) = 10
                              AND date_emission GLOB '{_DATE_ISO}' AND date(date_emission) IS date_emission),
    periode          NOT NULL CHECK (typeof(periode) = 'text' AND (periode GLOB '[0-9][0-9][0-9][0-9]-0[1-9]'
                              OR periode GLOB '[0-9][0-9][0-9][0-9]-1[0-2]' OR periode GLOB '[0-9][0-9][0-9][0-9]-T[1-4]')),
    base_ht_centimes NOT NULL CHECK ({_MONTANT.format(c='base_ht_centimes')}),
    tva_centimes     NOT NULL CHECK ({_MONTANT.format(c='tva_centimes')}),
    ttc_centimes     NOT NULL CHECK (typeof(ttc_centimes) = 'integer' AND ttc_centimes = base_ht_centimes + tva_centimes),
    hors_base_centimes NOT NULL CHECK ({_MONTANT.format(c='hors_base_centimes')}),
    UNIQUE (id_societe, numero),
    UNIQUE (id_societe, id_locataire, periode)
)"""

DDL_FLUX = """CREATE TABLE IF NOT EXISTS factures_loyer_flux (
    id_facture       INTEGER NOT NULL REFERENCES factures_loyer(id),
    id_transaction   TEXT NOT NULL UNIQUE CHECK (length(trim(id_transaction)) > 0)
)"""

DDL_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_factures_loyer_societe_date ON factures_loyer (id_societe, date_emission)",
    "CREATE INDEX IF NOT EXISTS idx_factures_loyer_flux_facture ON factures_loyer_flux (id_facture)",
)

_MAX_NUMERO = "(SELECT COALESCE(MAX(numero), 0) + 1 FROM factures_loyer WHERE id_societe = NEW.id_societe)"
_DERNIERE_DATE = "(SELECT MAX(date_emission) FROM factures_loyer WHERE id_societe = NEW.id_societe)"

DECLENCHEURS = (
    ('trg_factures_loyer_pas_de_modification', 'UPDATE', 'factures_loyer', None,
     'Une facture emise ne se modifie pas : une correction passera par un avoir.'),
    ('trg_factures_loyer_pas_de_suppression', 'DELETE', 'factures_loyer', None,
     'Une facture emise ne se supprime pas : une correction passera par un avoir.'),
    ('trg_factures_loyer_flux_pas_de_modification', 'UPDATE', 'factures_loyer_flux', None,
     'Le lien entre une facture et un flux ne se modifie pas.'),
    ('trg_factures_loyer_flux_pas_de_suppression', 'DELETE', 'factures_loyer_flux', None,
     'Le lien entre une facture et un flux ne se supprime pas.'),
    ('trg_factures_loyer_numero_suivant', 'INSERT', 'factures_loyer', f"NEW.numero IS NOT {_MAX_NUMERO}",
     'Le numero de facture doit suivre le dernier numero de la societe : rechargez la page.'),
    ('trg_factures_loyer_periode_deja_facturee', 'INSERT', 'factures_loyer',
     "EXISTS (SELECT 1 FROM factures_loyer f WHERE f.id_societe = NEW.id_societe AND f.id_locataire = NEW.id_locataire "
     "AND f.periode = NEW.periode)",
     'Cette periode est deja facturee pour ce locataire : rechargez la page.'),
    ('trg_factures_loyer_chronologie', 'INSERT', 'factures_loyer', f"NEW.date_emission < {_DERNIERE_DATE}",
     'La date de la facture ne peut pas preceder celle de la derniere facture de la societe.'),
    ('trg_factures_loyer_flux_deja_lie', 'INSERT', 'factures_loyer_flux',
     "EXISTS (SELECT 1 FROM factures_loyer_flux l WHERE l.id_transaction = NEW.id_transaction)",
     'Ce flux figure deja dans une facture : rechargez la page.'),
    ('trg_factures_loyer_flux_facture_absente', 'INSERT', 'factures_loyer_flux',
     "NOT EXISTS (SELECT 1 FROM factures_loyer f WHERE f.id = NEW.id_facture)",
     'Le lien vise une facture inexistante.'),
)

MESSAGES_DECLENCHEURS = frozenset(d[4] for d in DECLENCHEURS)

def migrer_factures_loyer(conn):
    """Documentation retirée de la version publique."""
    conn.execute(DDL_FACTURES)
    conn.execute(DDL_FLUX)
    for ddl in DDL_INDEX:
        conn.execute(ddl)
    for nom, evenement, table, condition, message in DECLENCHEURS:
        quand = f" WHEN {condition}" if condition else ''
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS {nom} BEFORE {evenement} ON {table}{quand} "
                     f"BEGIN SELECT RAISE(ABORT, '{message}'); END")

class RefusFacture(RefusMetier):
    """Documentation retirée de la version publique."""

    def __init__(self, texte, facture=None):
        super().__init__(texte)
        self.facture = facture

def numero_affiche_facture(numero):
    """Documentation retirée de la version publique."""
    if type(numero) is not int or numero <= 0:
        raise ValueError("Le numero de facture doit etre un entier superieur a zero.")
    return f"F-{numero:06d}"

def _date_affichee(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}"

_COLONNES = ("id, id_societe, id_locataire, numero, date_emission, periode, base_ht_centimes, tva_centimes, ttc_centimes, "
             "hors_base_centimes")

def _facture_depuis_ligne(conn, ligne):
    flux = [r[0] for r in conn.execute("SELECT id_transaction FROM factures_loyer_flux WHERE id_facture = ? "
                                       "ORDER BY id_transaction", (ligne[0],))]
    return {'id': ligne[0], 'id_societe': ligne[1], 'id_locataire': ligne[2], 'numero': ligne[3],
            'numero_affiche': numero_affiche_facture(ligne[3]), 'date_emission': ligne[4],
            'date_affichee': _date_affichee(ligne[4]), 'periode': ligne[5], 'base_ht_centimes': ligne[6],
            'tva_centimes': ligne[7], 'ttc_centimes': ligne[8], 'hors_base_centimes': ligne[9], 'ids_flux': flux}

def facture_de_la_periode(conn, id_societe, id_locataire, periode):
    """Documentation retirée de la version publique."""
    ligne = conn.execute(f"SELECT {_COLONNES} FROM factures_loyer WHERE id_societe = ? AND id_locataire = ? AND periode = ?",
                         (id_societe, id_locataire, periode)).fetchone()
    return None if ligne is None else _facture_depuis_ligne(conn, ligne)

def premiere_facture_du_locataire(conn, id_locataire, periode):
    """Documentation retirée de la version publique."""
    ligne = conn.execute(f"SELECT {_COLONNES} FROM factures_loyer WHERE id_locataire = ? AND periode = ? ORDER BY id LIMIT 1",
                         (id_locataire, periode)).fetchone()
    return None if ligne is None else _facture_depuis_ligne(conn, ligne)

def _facture_par_id(conn, id_facture):
    return _facture_depuis_ligne(conn, conn.execute(f"SELECT {_COLONNES} FROM factures_loyer WHERE id = ?", (id_facture,)).fetchone())

def factures_des_flux(conn, ids_flux):
    """Documentation retirée de la version publique."""
    ids_flux = list(ids_flux)
    if not ids_flux:
        return []
    marques = ', '.join('?' for _ in ids_flux)
    lues = {r[0]: (r[1], r[2], r[3]) for r in conn.execute(
        "SELECT l.id_transaction, f.id, f.numero, f.date_emission FROM factures_loyer_flux l "
        f"JOIN factures_loyer f ON f.id = l.id_facture WHERE l.id_transaction IN ({marques})", ids_flux)}
    vues, resultat = set(), []
    for id_flux in ids_flux:
        if id_flux in lues and lues[id_flux][0] not in vues:
            id_facture, numero, jour = lues[id_flux]
            vues.add(id_facture)
            resultat.append({'numero': numero_affiche_facture(numero), 'date': _date_affichee(jour)})
    return resultat

def refus_reedition(facture, base_ht_centimes, tva_centimes, ttc_centimes, hors_base_centimes):
    """Documentation retirée de la version publique."""
    if ((facture['base_ht_centimes'], facture['tva_centimes'], facture['ttc_centimes'], facture['hors_base_centimes'])
            == (base_ht_centimes, tva_centimes, ttc_centimes, hors_base_centimes)):
        return None
    return TEXTE_MONTANTS_CHANGES.format(numero=facture['numero_affiche'], date=facture['date_affichee'])

def _entier(valeur):
    return type(valeur) is int

def _texte_plein(valeur):
    return isinstance(valeur, str) and valeur.strip() != ''

def _valider(id_societe, id_locataire, periode, ids_flux, base_ht_centimes, tva_centimes, ttc_centimes, hors_base_centimes,
             aujourdhui):
    """Documentation retirée de la version publique."""
    if not _texte_plein(id_societe) or not _texte_plein(id_locataire):
        raise ValueError("Societe et locataire sont obligatoires.")
    if not isinstance(periode, str) or not re.fullmatch(r'[0-9]{4}-(?:0[1-9]|1[0-2]|T[1-4])', periode):
        raise ValueError("Periode inconnue : un mois (AAAA-MM) ou un trimestre (AAAA-T1 a AAAA-T4).")
    if not isinstance(ids_flux, (list, tuple)) or not ids_flux or not all(_texte_plein(i) for i in ids_flux) \
            or len(set(ids_flux)) != len(ids_flux):
        raise ValueError("Les flux factures doivent etre une liste non vide, sans doublon.")
    montants = (base_ht_centimes, tva_centimes, ttc_centimes, hors_base_centimes)
    if not all(_entier(m) and m >= 0 for m in montants) or ttc_centimes != base_ht_centimes + tva_centimes:
        raise ValueError("Les montants doivent etre des entiers de centimes positifs, avec TTC = HT + TVA.")
    if aujourdhui is None:
        return date.today()
    if type(aujourdhui) is not date:
        raise ValueError("La date d'emission doit etre une date.")
    return aujourdhui

def _ecrire_liens(conn, id_facture, ids_flux):
    conn.executemany("INSERT INTO factures_loyer_flux (id_facture, id_transaction) VALUES (?, ?)",
                     [(id_facture, id_flux) for id_flux in ids_flux])

def _premiere_facture_liee(conn, ids_flux):
    """Documentation retirée de la version publique."""
    for id_flux in ids_flux:
        ligne = conn.execute("SELECT id_facture FROM factures_loyer_flux WHERE id_transaction = ?", (id_flux,)).fetchone()
        if ligne is not None:
            return _facture_par_id(conn, ligne[0])
    return None

def refus_deja_facture(conn, periode, ids_flux):
    """Documentation retirée de la version publique."""
    deja = _premiere_facture_liee(conn, ids_flux)
    if deja is None:
        return None
    modele = TEXTE_DEJA_FACTURE_TRIMESTRE if 'T' in periode else TEXTE_DEJA_FACTURE_MOIS
    return modele.format(numero=deja['numero_affiche'], date=deja['date_affichee']), deja

def reprendre_facture(conn, facture):
    """Documentation retirée de la version publique."""
    curseur = conn.execute(
        "INSERT INTO factures_loyer (id_societe, id_locataire, numero, date_emission, periode, base_ht_centimes, "
        "tva_centimes, ttc_centimes, hors_base_centimes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        tuple(facture[c] for c in ('id_societe', 'id_locataire', 'numero', 'date_emission', 'periode', 'base_ht_centimes',
                                   'tva_centimes', 'ttc_centimes', 'hors_base_centimes')))
    _ecrire_liens(conn, curseur.lastrowid, facture['ids_flux'])
    return curseur.lastrowid

def numero_suivant(conn, id_societe):
    """Documentation retirée de la version publique."""
    return conn.execute("SELECT COALESCE(MAX(numero), 0) + 1 FROM factures_loyer WHERE id_societe = ?",
                        (id_societe,)).fetchone()[0]

def _refus_date_avis_remis(donnees_du, date_avis_remis, numero_montre, numero, derniere, aujourdhui):
    """Documentation retirée de la version publique."""
    if numero_montre != numero:
        return TEXTE_NUMERO_CHANGE
    if date_avis_remis is None:
        return TEXTE_DATE_REMISE_MANQUANTE
    if donnees_du and date_avis_remis.isoformat() < donnees_du:
        return TEXTE_DATE_REMISE_AVANT_DONNEES.format(date=_date_affichee(donnees_du))
    if derniere is not None and date_avis_remis.isoformat() < derniere:
        return TEXTE_DATE_REMISE_AVANT_FACTURE.format(date=_date_affichee(derniere))
    if date_avis_remis > aujourdhui:
        return TEXTE_DATE_REMISE_FUTURE
    return None

def emettre_facture(id_societe, id_locataire, periode, ids_flux, base_ht_centimes, tva_centimes, ttc_centimes, hors_base_centimes,
                    aujourdhui=None, date_avis_remis=None, numero_montre=None):
    """Documentation retirée de la version publique."""
    jour = _valider(id_societe, id_locataire, periode, ids_flux, base_ht_centimes, tva_centimes, ttc_centimes, hors_base_centimes,
                    aujourdhui)
    ids_flux = list(ids_flux)
    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            existante = facture_de_la_periode(conn, id_societe, id_locataire, periode)
            if existante is not None:
                if refus_reedition(existante, base_ht_centimes, tva_centimes, ttc_centimes, hors_base_centimes) is None \
                        and existante['ids_flux'] == sorted(ids_flux):
                    return existante, False
                raise RefusFacture(TEXTE_MONTANTS_CHANGES.format(numero=existante['numero_affiche'],
                                                                 date=existante['date_affichee']), existante)
            couvert = refus_deja_facture(conn, periode, ids_flux)
            if couvert is not None:
                raise RefusFacture(*couvert)

            from db.factures_reprise import ETAT_OUI, attente_de_la_societe, texte_attente
            attente = attente_de_la_societe(conn, id_societe)
            if attente is not None and attente['etat'] != ETAT_OUI:
                raise RefusFacture(texte_attente(attente))
            dernier = conn.execute("SELECT MAX(date_emission) FROM factures_loyer WHERE id_societe = ?", (id_societe,)).fetchone()[0]
            numero = numero_suivant(conn, id_societe)
            if attente is not None:
                refus = _refus_date_avis_remis(attente['date'], date_avis_remis, numero_montre, numero, dernier, jour)
                if refus is not None:
                    raise RefusFacture(refus)
                jour = date_avis_remis
            elif date_avis_remis is not None:
                raise RefusFacture(TEXTE_DATE_REMISE_HORS_RESTAURATION)
            if dernier is not None and jour.isoformat() < dernier:
                raise RefusFacture(TEXTE_REFUS_EMISSION.format(raison=RAISON_DATE_ANTERIEURE))
            curseur = conn.execute(
                "INSERT INTO factures_loyer (id_societe, id_locataire, numero, date_emission, periode, base_ht_centimes, "
                "tva_centimes, ttc_centimes, hors_base_centimes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (id_societe, id_locataire, numero, jour.isoformat(), periode, base_ht_centimes, tva_centimes, ttc_centimes,
                 hors_base_centimes))
            _ecrire_liens(conn, curseur.lastrowid, ids_flux)
            return _facture_par_id(conn, curseur.lastrowid), True
    except sqlite3.IntegrityError as exc:
        raise RefusFacture(TEXTE_REFUS_BASE) from exc
