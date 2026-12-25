"""Documentation retirée de la version publique."""
import logging
import os
import sqlite3
import struct
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional, Tuple

from db import core as _core
from db.core import get_db_context

def sql_appel_propre(alias='f'):
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_echeance import sql_terme_tva_en_sus
    return (f"(COALESCE({alias}.loyer_hc_appele, 0) + COALESCE({alias}.charges_appelees, 0) + "
            f"{sql_terme_tva_en_sus(alias)} - "
            f"COALESCE({alias}.remise_base, 0) - COALESCE({alias}.remise_taxe, 0))")

def sql_flux_vivant(alias='f'):
    """Documentation retirée de la version publique."""
    return f"({alias}.archive = 0)"

def sql_flux_du_compte(alias_f='f', alias_l='l'):
    """Documentation retirée de la version publique."""
    return (f"({alias_f}.archive = 0 AND COALESCE({alias_f}.mois_facturation, '') >= "
            f"COALESCE({alias_l}.mois_reprise, ''))")

def __getattr__(nom):
    """Documentation retirée de la version publique."""
    if nom == 'SQL_APPEL_PROPRE':
        return sql_appel_propre('f')
    raise AttributeError(f"module {__name__!r} has no attribute {nom!r}")

SQL_FLUX_VIVANT = sql_flux_vivant('f')
SQL_FLUX_DU_COMPTE = sql_flux_du_compte('f', 'l')

def mois_dans_le_compte(mois, mois_reprise) -> bool:
    """Documentation retirée de la version publique."""
    return (mois or '') >= (mois_reprise or '')

def flux_du_compte(flux, mois_reprise) -> bool:
    """Documentation retirée de la version publique."""
    try:
        archive = int(flux['archive'] or 0)
    except (KeyError, IndexError):
        archive = 0
    return archive == 0 and mois_dans_le_compte(flux['mois_facturation'], mois_reprise)

def remise_flux(flux) -> int:
    """Documentation retirée de la version publique."""
    if isinstance(flux, sqlite3.Row):
        return int(flux['remise_base'] or 0) + int(flux['remise_taxe'] or 0)
    try:
        base = flux['remise_base']
    except KeyError:
        base = 0
    try:
        taxe = flux['remise_taxe']
    except KeyError:
        taxe = 0
    return int(base or 0) + int(taxe or 0)

def appel_propre_flux(flux) -> int:
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_echeance import tva_en_sus_stricte
    if isinstance(flux, sqlite3.Row):
        return int(flux['loyer_hc_appele'] or 0) + int(flux['charges_appelees'] or 0) + tva_en_sus_stricte(flux) - remise_flux(flux)

    return (int(flux.get('loyer_hc_appele') or 0) + int(flux.get('charges_appelees') or 0) + tva_en_sus_stricte(flux)
            - remise_flux(flux))

def appel_affiche_flux(flux) -> int:
    """Documentation retirée de la version publique."""
    if flux['loyer_hc_appele'] is None and flux['charges_appelees'] is None:
        return int(flux['total_appele'] or 0)
    return appel_propre_flux(flux)

def sql_tva_figee(alias='f'):
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_echeance import sql_tva_figee as _definition_unique
    return _definition_unique(alias)

def parts_tva_encaissees(flux, par_date) -> dict:
    """Documentation retirée de la version publique."""
    nul = {date: 0 for date in par_date}
    if not isinstance(flux, sqlite3.Row) and 'loyer_hc_appele' not in flux:
        return nul
    from db.fiscal._commun import _arrondi_demi_haut
    from db.fiscal.tva_echeance import TvaIllisible, tva_du_flux
    try:
        figee = tva_du_flux(flux)
    except TvaIllisible as erreur:

        id_transaction = flux['id_transaction'] if 'id_transaction' in flux.keys() else None
        erreur.id_transaction = id_transaction
        raise
    taux, tva = figee.taux_pdm, figee.tva_en_sus
    loyer, charges = int(flux['loyer_hc_appele'] or 0), int(flux['charges_appelees'] or 0)
    if tva == 0 or not taux or loyer + charges <= 0:
        return nul
    du = figee.total
    if du <= 0:
        return nul
    par_mois = {}
    for date in sorted(par_date):
        par_mois.setdefault(str(date)[:7], []).append(date)
    parts = {}
    for dates in par_mois.values():
        total = sum(int(par_date[d]) for d in dates)
        tva_mois = _arrondi_demi_haut(total * tva, du)
        reste = tva_mois
        for date in dates[:-1]:
            parts[date] = (int(par_date[date]) * tva_mois) // total if total else 0
            reste -= parts[date]
        parts[dates[-1]] = reste if total else 0
    return parts

def saisi_tva_comprise(flux) -> bool:
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_echeance import tva_du_flux
    from db.tva_nature_loyer import NATURE_TTC
    return tva_du_flux(flux).nature == NATURE_TTC

@dataclass(frozen=True)
class MoisVentile:
    """Documentation retirée de la version publique."""
    id_transaction: str
    mois: str
    appele_propre: int
    encaisse_rattache: int
    impute: int
    reste: int
    solde_apres: int
    reste_loyer: int
    remboursement_ne: int
    reste_remboursement: int
    impute_ouverture: int

    versement_ouverture: int

    loyer_hc: int = 0
    charges: int = 0
    date_encaissement: str = ''
    remise: int = 0
    date_remise: str = ''
    tva: int = 0

@dataclass(frozen=True)
class Ventilation:
    solde_ouverture: int
    mois: Tuple[MoisVentile, ...]
    reste_ouverture: int
    solde_net: int
    credit: int

    nb_mois_a_reste: int
    plus_ancien_mois_a_reste: Optional[str]
    mois_reprise: Optional[str] = None

def _champ_texte(ligne, cle):
    """Documentation retirée de la version publique."""
    try:
        return str(ligne[cle] or '')
    except (KeyError, IndexError):
        return ''

def ventiler_paiements(flux_vivants, solde_ouverture, *, mois_reprise=None, jusqu_au_mois=None) -> Ventilation:
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_echeance import tva_en_sus_stricte
    reprise = mois_reprise or None
    if reprise and jusqu_au_mois is not None and jusqu_au_mois < reprise:
        ouverture, retenus = 0, []
    else:
        ouverture = int(solde_ouverture or 0)
        retenus = [r for r in flux_vivants
                   if mois_dans_le_compte(r['mois_facturation'], reprise)
                   and (jusqu_au_mois is None or (r['mois_facturation'] or '') <= jusqu_au_mois)]
    retenus.sort(key=lambda r: (r['mois_facturation'] or '', r['id_transaction'] or ''))

    propres = [appel_propre_flux(r) for r in retenus]
    encaisses = [int(r['total_encaisse_reel'] or 0) for r in retenus]

    dettes = []
    fonds = 0
    if ouverture > 0:
        dettes.append(['O', -1, ouverture])
    else:
        fonds = -ouverture
    imputes = [0] * len(retenus)
    imputes_ouverture = [0] * len(retenus)
    rembourses = [0] * len(retenus)
    for rang, (propre, encaisse) in enumerate(zip(propres, encaisses)):
        if propre > 0:
            dettes.append(['L', rang, propre])
        else:
            fonds += -propre
        fonds += encaisse
        if fonds < 0:
            rembourses[rang] = -fonds
            dettes.append(['R', rang, -fonds])
            fonds = 0
        for dette in dettes:
            if fonds <= 0:
                break
            part = min(fonds, dette[2])
            dette[2] -= part
            fonds -= part
            if dette[0] == 'L':
                imputes[dette[1]] += part
            elif dette[0] == 'O':
                imputes_ouverture[rang] += part
        dettes = [d for d in dettes if d[2] > 0]

    reste_ouverture = 0
    restes_remboursement = [0] * len(retenus)
    for genre, rang, restant in dettes:
        if genre == 'O':
            reste_ouverture = restant
        elif genre == 'R':
            restes_remboursement[rang] = restant

    lignes = []
    solde = ouverture
    for rang, r in enumerate(retenus):
        propre, encaisse = propres[rang], encaisses[rang]
        reste_loyer = max(0, propre) - imputes[rang]
        solde += propre - encaisse
        lignes.append(MoisVentile(
            id_transaction=r['id_transaction'],
            mois=r['mois_facturation'] or '',
            appele_propre=propre,
            encaisse_rattache=encaisse,
            impute=imputes[rang],
            reste=reste_loyer + restes_remboursement[rang],
            solde_apres=solde,
            reste_loyer=reste_loyer,
            remboursement_ne=rembourses[rang],
            reste_remboursement=restes_remboursement[rang],
            impute_ouverture=imputes_ouverture[rang],
            versement_ouverture=min(imputes_ouverture[rang], max(0, encaisse)),
            loyer_hc=int(r['loyer_hc_appele'] or 0),
            charges=int(r['charges_appelees'] or 0),
            date_encaissement=_champ_texte(r, 'date_encaissement'),
            remise=remise_flux(r),
            date_remise=_champ_texte(r, 'date_remise'),
            tva=tva_en_sus_stricte(r)))

    mois_a_reste = sorted({m.mois for m in lignes if m.reste > 0})
    solde_net = ouverture + sum(propres) - sum(encaisses)
    return Ventilation(
        solde_ouverture=ouverture,
        mois=tuple(lignes),
        reste_ouverture=reste_ouverture,
        solde_net=solde_net,
        credit=max(0, -solde_net),
        nb_mois_a_reste=len(mois_a_reste),
        plus_ancien_mois_a_reste=mois_a_reste[0] if mois_a_reste else None,
        mois_reprise=reprise)

def ventilations_du_perimetre(conn) -> dict:
    """Documentation retirée de la version publique."""
    locataires = conn.execute("SELECT id_locataire, solde_ouverture, mois_reprise FROM locataires").fetchall()
    flux_par_locataire = {}

    curseur = conn.execute(
        "SELECT f.id_locataire, f.id_transaction, f.mois_facturation, f.loyer_hc_appele, f.charges_appelees, "
        "f.total_encaisse_reel, f.remise_base, f.remise_taxe, f.date_remise, "
        f"{sql_tva_figee('f')}, f.date_encaissement "
        f"FROM flux_financiers f WHERE {SQL_FLUX_VIVANT}")
    noms = [colonne[0] for colonne in curseur.description]
    for ligne in curseur.fetchall():
        flux = dict(zip(noms, ligne))
        flux_par_locataire.setdefault(flux['id_locataire'], []).append(flux)
    return {loc[0]: ventiler_paiements(flux_par_locataire.get(loc[0], []), loc[1], mois_reprise=loc[2])
            for loc in locataires}

_MEMO_ACTIF = True
_CLE_G_MEMO = '_ventilations_du_perimetre'
_CLE_G_CHEMINS = '_ventilations_chemins'
_CLE_G_ECHEC = '_ventilations_echec'
_logger = logging.getLogger(__name__)

def _signature_de_la_base():
    """Documentation retirée de la version publique."""
    chemin = _core.DB_PATH
    try:
        with open(chemin, 'rb') as fichier:
            entete = fichier.read(100)
    except (OSError, TypeError, ValueError):
        return None
    if len(entete) < 100 or entete[:16] != b'SQLite format 3\x00' or 2 in (entete[18], entete[19]):
        return None
    return (chemin, struct.unpack('>I', entete[24:28])[0])

def _chemin_canonique(chemin, cache):
    canonique = cache.get(chemin)
    if canonique is None:
        canonique = cache[chemin] = os.path.normcase(os.path.realpath(chemin))
    return canonique

def _conn_sur_la_base_courante(conn, cache) -> bool:
    """Documentation retirée de la version publique."""
    try:
        lignes = conn.execute("PRAGMA database_list").fetchall()
    except sqlite3.Error:
        return False
    for ligne in lignes:
        if ligne[1] == 'main':
            fichier = ligne[2]
            return bool(fichier) and _chemin_canonique(fichier, cache) == _chemin_canonique(_core.DB_PATH, cache)
    return False

def _contexte_du_memo(id_locataire, conn, jusqu_au_mois):
    """Documentation retirée de la version publique."""
    if not _MEMO_ACTIF or jusqu_au_mois is not None or not isinstance(id_locataire, str):
        return None
    from flask import g, has_request_context, request
    if not has_request_context() or request.method not in ('GET', 'HEAD'):
        return None
    if getattr(g, _CLE_G_ECHEC, False):
        return None
    if conn is not None:
        if getattr(conn, 'in_transaction', True):
            return None
        chemins = getattr(g, _CLE_G_CHEMINS, None)
        if chemins is None:
            chemins = {}
            setattr(g, _CLE_G_CHEMINS, chemins)
        if not _conn_sur_la_base_courante(conn, chemins):
            return None
    signature = _signature_de_la_base()
    if signature is None:
        return None
    return g, signature

def _nombre_de_locataires(conn):
    """Documentation retirée de la version publique."""
    try:
        if conn is None:
            with get_db_context() as connexion:
                return connexion.execute("SELECT COUNT(*) FROM locataires").fetchone()[0]
        return conn.execute("SELECT COUNT(*) FROM locataires").fetchone()[0]
    except sqlite3.Error:
        return '?'

def _ventilation_du_memo(id_locataire, conn, g, signature):
    """Documentation retirée de la version publique."""
    memo = getattr(g, _CLE_G_MEMO, None)
    if memo is None or memo['signature'] != signature:
        try:
            if conn is None:
                with get_db_context() as connexion:
                    dictionnaire = ventilations_du_perimetre(connexion)
            else:
                dictionnaire = ventilations_du_perimetre(conn)
        except Exception:

            _logger.error("Ventilation du périmètre impossible (donnée illisible chez un locataire ?) sur %s locataires : "
                          "repli sur le calcul locataire par locataire pour le reste de la requête.",
                          _nombre_de_locataires(conn), exc_info=True)
            setattr(g, _CLE_G_ECHEC, True)
            return _ventiler_chaine_directe(id_locataire, conn=conn)
        memo = {'signature': signature, 'dictionnaire': dictionnaire}
        setattr(g, _CLE_G_MEMO, memo)
    return memo['dictionnaire'].get(id_locataire)

def ventiler_chaine_locataire(id_locataire, *, conn=None, jusqu_au_mois=None) -> Optional[Ventilation]:
    """Documentation retirée de la version publique."""
    if not id_locataire:
        return None
    contexte = _contexte_du_memo(id_locataire, conn, jusqu_au_mois)
    if contexte is not None:
        return _ventilation_du_memo(id_locataire, conn, *contexte)
    return _ventiler_chaine_directe(id_locataire, conn=conn, jusqu_au_mois=jusqu_au_mois)

def _ventiler_chaine_directe(id_locataire, *, conn=None, jusqu_au_mois=None) -> Optional[Ventilation]:
    """Documentation retirée de la version publique."""
    if conn is None:
        with get_db_context() as connexion:
            return _ventiler_chaine_directe(id_locataire, conn=connexion, jusqu_au_mois=jusqu_au_mois)
    locataire = conn.execute(
        "SELECT solde_ouverture, mois_reprise FROM locataires WHERE id_locataire = ?", (id_locataire,)).fetchone()
    if locataire is None:
        return None

    flux = conn.execute(
        "SELECT f.id_transaction, f.mois_facturation, f.loyer_hc_appele, f.charges_appelees, "
        "f.total_encaisse_reel, f.remise_base, f.remise_taxe, f.date_remise, "
        f"{sql_tva_figee('f')}, f.date_encaissement "
        f"FROM flux_financiers f WHERE f.id_locataire = ? AND {SQL_FLUX_VIVANT}", (id_locataire,)).fetchall()

    return ventiler_paiements(flux, locataire['solde_ouverture'], mois_reprise=locataire['mois_reprise'],
                              jusqu_au_mois=jusqu_au_mois)

def dernier_mois_echu_defaut(aujourd_hui=None) -> str:
    """Documentation retirée de la version publique."""
    jour = aujourd_hui or datetime.now().date()
    annee, mois = (jour.year - 1, 12) if jour.month == 1 else (jour.year, jour.month - 1)
    return f"{annee:04d}-{mois:02d}"

def dernier_mois_exigible(bail, aujourd_hui=None, dernier_du='') -> str:
    """Documentation retirée de la version publique."""
    jour, limite = aujourd_hui or datetime.now().date(), _champ_flux(bail, 'jour_limite_paiement')
    if dernier_du and jour.isoformat() > dernier_du:
        return max(dernier_du[:7], dernier_mois_echu_defaut(aujourd_hui))
    if (isinstance(limite, int) and 1 <= limite <= 28 and jour.day > limite
            and jour.isoformat() > str(_champ_flux(bail, 'date_entree_bail') or '')[:10]):
        return jour.strftime('%Y-%m')
    return dernier_mois_echu_defaut(aujourd_hui)

def lecteur_du_mois_exigible(conn=None, aujourd_hui=None):
    """Documentation retirée de la version publique."""
    if conn is None:
        with get_db_context() as connexion:
            return lecteur_du_mois_exigible(connexion, aujourd_hui)
    baux = {ligne['id_locataire']: dict(ligne) for ligne in conn.execute(
        "SELECT id_locataire, jour_limite_paiement, date_entree_bail FROM locataires WHERE jour_limite_paiement IS NOT NULL").fetchall()}
    return lambda id_locataire: dernier_mois_exigible(baux.get(id_locataire), aujourd_hui)

def sommes_dues(ventilation, dernier_mois_echu) -> dict:
    """Documentation retirée de la version publique."""
    mois_loyer = tuple(m for m in ventilation.mois
                       if m.reste_loyer > 0 and (m.mois or '') <= dernier_mois_echu)
    restitutions = tuple(m for m in ventilation.mois if m.reste_remboursement > 0)
    loyers_charges = ventilation.reste_ouverture + sum(m.reste_loyer for m in mois_loyer)
    total_restitution = sum(m.reste_remboursement for m in restitutions)
    mois_distincts = sorted({m.mois for m in mois_loyer})
    if mois_distincts:
        plus_ancien = mois_distincts[0]
    elif ventilation.reste_ouverture > 0:
        plus_ancien = 'ouverture'
    else:
        plus_ancien = None
    return {
        'mois_loyer': mois_loyer,
        'nb_mois': len(mois_distincts),
        'plus_ancien': plus_ancien,
        'arriere_ouverture': ventilation.reste_ouverture,
        'loyers_charges': loyers_charges,
        'restitutions': restitutions,
        'restitutions_detail': _remboursements_non_couverts(restitutions),
        'total_restitution': total_restitution,
        'total_du': loyers_charges + total_restitution,
        'solde_compte': ventilation.solde_net,
        'credit': ventilation.credit,
        'nb_flux': len(ventilation.mois),
    }

def sommes_dues_locataire(id_locataire, *, conn=None, dernier_mois_echu=None) -> Optional[dict]:
    """Documentation retirée de la version publique."""
    ventilation = ventiler_chaine_locataire(id_locataire, conn=conn)
    if ventilation is None:
        return None
    return sommes_dues(ventilation, dernier_mois_echu or dernier_mois_echu_defaut())

STATUT_EN_ATTENTE = 'En attente'
STATUT_PARTIEL = 'Partiel'
STATUT_IMPAYE = 'Impayé'
STATUT_SOLDE = 'Soldé'
STATUT_TROP_PERCU = 'Trop-perçu'
STATUT_RESTITUTION = 'À restituer'
STATUT_AVANT_REPRISE = 'Avant reprise'
STATUT_ANNULE = 'Annulé'
STATUT_A_RATTACHER = 'À rattacher'

STATUTS_FILTRE_FLUX = (STATUT_EN_ATTENTE, STATUT_PARTIEL, STATUT_IMPAYE, STATUT_SOLDE, STATUT_TROP_PERCU,
                       STATUT_RESTITUTION, STATUT_AVANT_REPRISE, STATUT_A_RATTACHER)

def statut_reste_nul(credit) -> str:
    """Documentation retirée de la version publique."""
    return STATUT_TROP_PERCU if credit > 0 else STATUT_SOLDE

def statut_derive(mois_ventile, *, dernier_mois_echu, credit) -> str:
    """Documentation retirée de la version publique."""
    if mois_ventile.reste_loyer > 0:
        if mois_ventile.impute > 0:
            return STATUT_PARTIEL
        return STATUT_EN_ATTENTE if (mois_ventile.mois or '') > dernier_mois_echu else STATUT_IMPAYE
    if mois_ventile.reste_remboursement > 0:
        return STATUT_RESTITUTION
    return statut_reste_nul(credit)

def est_a_traiter(mois_ventile, *, dernier_mois_echu) -> bool:
    """Documentation retirée de la version publique."""
    return ((mois_ventile.reste_loyer > 0 and (mois_ventile.mois or '') <= dernier_mois_echu)
            or mois_ventile.reste_remboursement > 0)

def reste_du_a_ce_jour(ventilation, id_transaction) -> Optional[int]:
    """Documentation retirée de la version publique."""
    total = ventilation.reste_ouverture
    for ligne in ventilation.mois:
        total += ligne.reste
        if ligne.id_transaction == id_transaction:
            return total
    return None

def _champ_flux(flux, cle):
    try:
        return flux[cle]
    except (KeyError, IndexError, TypeError):
        return None

def statut_du_flux(flux, *, ventilation=None, dernier_mois_echu=None, conn=None) -> str:
    """Documentation retirée de la version publique."""
    if isinstance(flux, str):
        flux = {'id_transaction': flux}
    id_transaction = _champ_flux(flux, 'id_transaction')
    champs = {cle: _champ_flux(flux, cle) for cle in ('id_locataire', 'mois_facturation', 'archive')}
    if any(cle not in _cles_presentes(flux) for cle in champs):
        if conn is None:
            with get_db_context() as connexion:
                ligne = connexion.execute(
                    "SELECT id_locataire, mois_facturation, archive FROM flux_financiers WHERE id_transaction = ?",
                    (id_transaction,)).fetchone()
        else:
            ligne = conn.execute(
                "SELECT id_locataire, mois_facturation, archive FROM flux_financiers WHERE id_transaction = ?",
                (id_transaction,)).fetchone()
        if ligne is None:
            return ''
        champs = {'id_locataire': ligne[0], 'mois_facturation': ligne[1], 'archive': ligne[2]}
    if int(champs['archive'] or 0):
        return STATUT_ANNULE
    id_locataire = champs['id_locataire']
    if not id_locataire:
        return STATUT_A_RATTACHER
    if ventilation is None:
        ventilation = ventiler_chaine_locataire(id_locataire, conn=conn)
    if ventilation is None:
        return STATUT_A_RATTACHER
    if ventilation.mois_reprise and not mois_dans_le_compte(champs['mois_facturation'], ventilation.mois_reprise):
        return STATUT_AVANT_REPRISE
    ligne_ventilee = next((m for m in ventilation.mois if m.id_transaction == id_transaction), None)
    if ligne_ventilee is None:
        return STATUT_A_RATTACHER
    if not dernier_mois_echu:
        dernier_mois_echu = dernier_mois_echu_defaut()
        if ligne_ventilee.reste_loyer > 0 and ligne_ventilee.impute <= 0 and (ligne_ventilee.mois or '') > dernier_mois_echu:
            dernier_mois_echu = lecteur_du_mois_exigible(conn)(id_locataire)
    return statut_derive(ligne_ventilee, dernier_mois_echu=dernier_mois_echu, credit=ventilation.credit)

def _cles_presentes(flux):
    """Documentation retirée de la version publique."""
    try:
        return set(flux.keys())
    except AttributeError:
        return set()

_DOCUMENTS = {
    'aucun': ('Aucun document', 'AUCUN DOCUMENT A EMETTRE'),
    'quittance': ('Quittance', 'QUITTANCE DE LOYER'),
    'recu_partiel': ('Reçu de paiement partiel', 'REÇU DE PAIEMENT PARTIEL'),
    'recu_versement': ('Reçu de versement', 'REÇU DE VERSEMENT'),
}
_DOCUMENTS_GROUPES = dict(_DOCUMENTS, recu_partiel=('Reçu de paiements partiels', 'REÇU DE PAIEMENTS PARTIELS'))

def _code_document(paye, reste_loyer, versement_ouverture=0):
    """Documentation retirée de la version publique."""
    if paye <= 0:
        return 'recu_versement' if versement_ouverture > 0 else 'aucun'
    return 'quittance' if reste_loyer <= 0 else 'recu_partiel'

def _statut_document(code, credit):
    """Documentation retirée de la version publique."""
    if code == 'aucun':
        return 'En attente'
    if code == 'quittance':
        return statut_reste_nul(credit)
    return 'Partiel'

def _date_fr_ou_mois(date_iso, mois):
    """Documentation retirée de la version publique."""
    try:
        return datetime.strptime(str(date_iso or '')[:10], '%Y-%m-%d').strftime('%d/%m/%Y')
    except ValueError:
        annee, _, numero = str(mois or '').partition('-')
        return f"{numero}/{annee}" if numero else str(mois or '')

def _remboursements_non_couverts(lignes):
    """Documentation retirée de la version publique."""
    return [{'montant': m.reste_remboursement, 'mois': m.mois,
             'date': _date_fr_ou_mois(m.date_encaissement, m.mois)}
            for m in lignes if m.reste_remboursement > 0]

def _remises_des_lignes(lignes):
    """Documentation retirée de la version publique."""
    return [{'mois': m.mois, 'date': m.date_remise, 'montant': m.remise} for m in lignes if m.remise > 0]

def _mention_imputation(encaisse_rattache, paye, portee):
    """Documentation retirée de la version publique."""
    from helpers import montant_fr
    if encaisse_rattache == paye:
        return ''
    if encaisse_rattache < 0:
        return f"Remboursement enregistré sur {portee} : {montant_fr(-encaisse_rattache)} (hors loyer et charges)."
    if encaisse_rattache == 0:
        return "Payé par des versements d'autres mois (art. 1342-10 du Code civil)."
    base = f"Versements enregistrés sur {portee} : {montant_fr(encaisse_rattache)}"
    if encaisse_rattache > paye:
        return (f"{base}, dont {montant_fr(encaisse_rattache - paye)} affectés à des dettes plus anciennes ou au crédit "
                "de votre compte (art. 1342-10 du Code civil).")
    return (f"{base}, complétés par {montant_fr(paye - encaisse_rattache)} de versements d'autres mois "
            "(art. 1342-10 du Code civil).")

def _document(code, groupe, *, appele, paye, reste_loyer, reste_remboursement, encaisse_rattache,
              solde_compte, credit, remboursements, impute_ouverture=0, versement_ouverture=0,
              remise=0, date_remise='', remises=()):
    libelle, titre = (_DOCUMENTS_GROUPES if groupe else _DOCUMENTS)[code]
    return {

        'remise': remise, 'date_remise': date_remise, 'remises': list(remises),
        'code': code, 'libelle': libelle, 'titre': titre,
        'est_quittance': code == 'quittance', 'est_recu_partiel': code == 'recu_partiel',
        'est_recu_versement': code == 'recu_versement', 'impute_ouverture': impute_ouverture,
        'versement_ouverture': versement_ouverture,
        'recu': paye + versement_ouverture,
        'mention_imputation': _mention_imputation(encaisse_rattache, paye, 'la période' if groupe else 'ce mois'),
        'appele': appele, 'paye': paye, 'reste_loyer': reste_loyer, 'reste_remboursement': reste_remboursement,
        'encaisse_rattache': encaisse_rattache, 'solde_compte': solde_compte, 'credit': credit,
        'statut': _statut_document(code, credit), 'remboursements': remboursements,
        'avant_reprise': None,
    }

def document_vide(ventilation=None, avant_reprise=None):
    """Documentation retirée de la version publique."""
    solde = ventilation.solde_net if ventilation is not None else 0
    credit = ventilation.credit if ventilation is not None else 0
    doc = _document('aucun', False, appele=0, paye=0, reste_loyer=0, reste_remboursement=0,
                    encaisse_rattache=0, solde_compte=solde, credit=credit, remboursements=[])
    doc['avant_reprise'] = avant_reprise or None
    return doc

def _mois_du_jour():
    """Documentation retirée de la version publique."""
    return date.today().strftime('%Y-%m')

def document_du_mois(ventilation, id_transaction, mois_jour=None) -> Optional[dict]:
    """Documentation retirée de la version publique."""
    ligne = next((m for m in ventilation.mois if m.id_transaction == id_transaction), None)
    if ligne is None:
        return None

    borne = max(mois_jour or _mois_du_jour(), ligne.mois or '')
    a_venir = sum(m.appele_propre for m in ventilation.mois if (m.mois or '') > borne)
    doc = _document(_code_document(ligne.impute, ligne.reste_loyer, ligne.versement_ouverture), False,
                    impute_ouverture=ligne.impute_ouverture, versement_ouverture=ligne.versement_ouverture,
                    appele=ligne.appele_propre, paye=ligne.impute, reste_loyer=ligne.reste_loyer,
                    reste_remboursement=ligne.reste_remboursement, encaisse_rattache=ligne.encaisse_rattache,
                    solde_compte=ventilation.solde_net - a_venir, credit=ventilation.credit,
                    remboursements=_remboursements_non_couverts([ligne]),
                    remise=ligne.remise, date_remise=ligne.date_remise, remises=_remises_des_lignes([ligne]))
    doc['ligne'] = ligne
    return doc

def document_de_periode(ventilation, mois_list, *, mois_entree=None, mois_sortie=None) -> dict:
    """Documentation retirée de la version publique."""
    mois_periode = set(mois_list)
    reprise = ventilation.mois_reprise
    if reprise and any((m or '') < reprise for m in mois_list):

        doc = document_vide(ventilation, avant_reprise=reprise)
        doc.update({'lignes': [], 'loyer_hc': 0, 'charges': 0, 'nb_mois': 0, 'mois_cites': [],
                    'mois_sans_paiement': [], 'mois_avec_flux': [], 'mois_sans_loyer': []})
        return doc
    lignes = [m for m in ventilation.mois if m.mois in mois_periode]
    paye = sum(m.impute for m in lignes)
    reste_loyer = sum(m.reste_loyer for m in lignes)
    impute_ouverture = sum(m.impute_ouverture for m in lignes)
    versement_ouverture = sum(m.versement_ouverture for m in lignes)
    code = _code_document(paye, reste_loyer, versement_ouverture)
    doc = _document(code, True, impute_ouverture=impute_ouverture, versement_ouverture=versement_ouverture,
                    appele=sum(m.appele_propre for m in lignes), paye=paye, reste_loyer=reste_loyer,
                    reste_remboursement=sum(m.reste_remboursement for m in lignes),
                    encaisse_rattache=sum(m.encaisse_rattache for m in lignes),
                    solde_compte=ventilation.solde_net, credit=ventilation.credit,
                    remboursements=_remboursements_non_couverts(lignes),
                    remise=sum(m.remise for m in lignes),
                    date_remise=max((m.date_remise for m in lignes if m.remise > 0), default=''),
                    remises=_remises_des_lignes(lignes))
    du, impute = {}, {}
    for m in lignes:
        du[m.mois] = du.get(m.mois, 0) + m.appele_propre
        impute[m.mois] = impute.get(m.mois, 0) + m.impute
    presents = [m for m in mois_list if m in du]
    doc.update({
        'lignes': lignes,
        'loyer_hc': sum(m.loyer_hc for m in lignes),
        'charges': sum(m.charges for m in lignes),
        'nb_mois': len(lignes),
        'mois_cites': [m for m in presents if du[m] <= 0 or impute[m] > 0],
        'mois_sans_paiement': [m for m in presents if du[m] > 0 and impute[m] <= 0],
        'mois_avec_flux': presents,
        'mois_sans_loyer': [m for m in mois_list
                            if m not in du and not (mois_entree and m < mois_entree)
                            and not (mois_sortie and m > mois_sortie)],
    })
    return doc
