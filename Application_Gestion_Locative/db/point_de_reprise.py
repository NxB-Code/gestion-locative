"""Documentation retirée de la version publique."""
import logging
import re
from datetime import date, timedelta
from typing import Optional

from services.refus_metier import RefusMetier

ID_MIGRATION = '20261030_ca13c_point_de_reprise'

NOMS_DECLENCHEURS = ('trg_reprise_detail_insert', 'trg_reprise_detail_update',
                     'trg_reprise_flux_insert', 'trg_reprise_flux_update')

CHECK_MOIS_REPRISE = (
    "CHECK (mois_reprise IS NULL OR (typeof(mois_reprise) = 'text' AND length(mois_reprise) = 7 "
    "AND mois_reprise GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]' "
    "AND CAST(substr(mois_reprise, 6, 2) AS INTEGER) BETWEEN 1 AND 12))")
DEFINITION_COLONNE = f"TEXT DEFAULT NULL {CHECK_MOIS_REPRISE}"

_MSG_SQL = "Mois antérieur au point de reprise du locataire : aucun paiement ne peut y être rattaché."

_FLUX_AVANT_REPRISE = (
    "EXISTS (SELECT 1 FROM flux_financiers fx JOIN locataires lx ON lx.id_locataire = fx.id_locataire "
    "WHERE fx.id_transaction = NEW.id_transaction AND lx.mois_reprise IS NOT NULL "
    "AND COALESCE(fx.mois_facturation, '') < lx.mois_reprise)")
_LOCATAIRE_AVANT_REPRISE = (
    "EXISTS (SELECT 1 FROM locataires lx WHERE lx.id_locataire = NEW.id_locataire "
    "AND lx.mois_reprise IS NOT NULL AND COALESCE(NEW.mois_facturation, '') < lx.mois_reprise)")

LIBELLE_DATE_SEULE = 'Repris à sa date'
_DATE_SEULE = (
    f"(NEW.reference_paiement IS '{LIBELLE_DATE_SEULE}' AND NEW.montant_paye + COALESCE((SELECT SUM(dd.montant_paye) "
    "FROM flux_paiements_details dd WHERE dd.id_transaction = NEW.id_transaction), 0) <= COALESCE((SELECT ff.total_encaisse_reel "
    "FROM flux_financiers ff WHERE ff.id_transaction = NEW.id_transaction), 0))")

_DDL_DECLENCHEURS = {
    'trg_reprise_detail_insert': (
        "CREATE TRIGGER trg_reprise_detail_insert BEFORE INSERT ON flux_paiements_details "
        f"WHEN NEW.montant_paye <> 0 AND {_FLUX_AVANT_REPRISE} AND NOT {_DATE_SEULE} "
        f"BEGIN SELECT RAISE(ABORT, '{_MSG_SQL}'); END"),
    'trg_reprise_detail_update': (
        "CREATE TRIGGER trg_reprise_detail_update BEFORE UPDATE ON flux_paiements_details "
        "WHEN (NEW.montant_paye IS NOT OLD.montant_paye OR NEW.id_transaction IS NOT OLD.id_transaction) "
        f"AND NEW.montant_paye <> 0 AND {_FLUX_AVANT_REPRISE} "
        f"BEGIN SELECT RAISE(ABORT, '{_MSG_SQL}'); END"),
    'trg_reprise_flux_insert': (
        "CREATE TRIGGER trg_reprise_flux_insert BEFORE INSERT ON flux_financiers "
        f"WHEN COALESCE(NEW.total_encaisse_reel, 0) <> 0 AND {_LOCATAIRE_AVANT_REPRISE} "
        f"BEGIN SELECT RAISE(ABORT, '{_MSG_SQL}'); END"),
    'trg_reprise_flux_update': (
        "CREATE TRIGGER trg_reprise_flux_update BEFORE UPDATE ON flux_financiers "
        "WHEN (NEW.total_encaisse_reel IS NOT OLD.total_encaisse_reel "
        "OR NEW.mois_facturation IS NOT OLD.mois_facturation OR NEW.id_locataire IS NOT OLD.id_locataire) "
        f"AND COALESCE(NEW.total_encaisse_reel, 0) <> 0 AND {_LOCATAIRE_AVANT_REPRISE} "
        f"BEGIN SELECT RAISE(ABORT, '{_MSG_SQL}'); END"),
}

def poser_declencheurs(conn):
    """Documentation retirée de la version publique."""
    conn.execute("SAVEPOINT point_de_reprise_declencheurs")
    try:
        for nom in NOMS_DECLENCHEURS:
            conn.execute(f"DROP TRIGGER IF EXISTS {nom}")
            conn.execute(_DDL_DECLENCHEURS[nom])
    except BaseException:
        conn.execute("ROLLBACK TO point_de_reprise_declencheurs")
        conn.execute("RELEASE point_de_reprise_declencheurs")
        raise
    conn.execute("RELEASE point_de_reprise_declencheurs")

def migrer_point_de_reprise(conn):
    """Documentation retirée de la version publique."""
    colonnes = {r[1] for r in conn.execute('PRAGMA table_info(locataires)')}
    if 'mois_reprise' not in colonnes:
        conn.execute(f"ALTER TABLE locataires ADD COLUMN mois_reprise {DEFINITION_COLONNE}")
    poser_declencheurs(conn)

def date_reprise_fr(mois_reprise) -> str:
    """Documentation retirée de la version publique."""
    m = re.match(r'^(\d{4})-(\d{2})$', str(mois_reprise or ''))
    return f"01/{m.group(2)}/{m.group(1)}" if m else str(mois_reprise or '')

def veille_reprise_fr(mois_reprise) -> str:
    """Documentation retirée de la version publique."""
    m = re.match(r'^(\d{4})-(\d{2})$', str(mois_reprise or ''))
    if not m:
        return str(mois_reprise or '')
    return (date(int(m.group(1)), int(m.group(2)), 1) - timedelta(days=1)).strftime('%d/%m/%Y')

def message_paiement(mois_reprise) -> str:
    """Documentation retirée de la version publique."""
    return (f"Mois antérieur au point de reprise ({date_reprise_fr(mois_reprise)}) : rattachez ce paiement au mois de la "
            "reprise ou au mois courant ; il s'imputera sur l'arriéré antérieur (art. 1342-10 du Code civil). "
            "Pour corriger le passé lui-même, reculez le point de reprise dans la fiche du locataire.")

def message_document(mois_reprise) -> str:
    """Documentation retirée de la version publique."""
    return (f"Mois antérieur au point de reprise ({date_reprise_fr(mois_reprise)}). "
            "Le document de référence est celui établi par la direction.")

def message_versement_futur(date_iso) -> str:
    """Documentation retirée de la version publique."""
    from datetime import date
    jour = date.fromisoformat(date_iso).strftime('%d/%m/%Y')
    return (f"Un paiement est daté du {jour}, après aujourd'hui : aucune quittance ne peut l'attester. Corrigez la date "
            "de ce paiement dans « Loyers & paiements », ou attendez ce jour.")

def message_modification_avant_reprise(mois_reprise) -> str:
    """Documentation retirée de la version publique."""
    return (f"Ce mois est antérieur au point de reprise ({date_reprise_fr(mois_reprise)}) : la modification ne change pas "
            "le compte du locataire (passé figé par la direction), elle change la déclaration.")

MSG_SOLDE_NON_CALCULABLE = "solde non calculable : mois antérieur au point de reprise"

class RefusPaiementAvantReprise(RefusMetier):
    """Documentation retirée de la version publique."""

def _lire(conn, sql, params):
    if conn is not None:
        return conn.execute(sql, params).fetchone()
    from db.core import get_db_context
    with get_db_context() as c:
        return c.execute(sql, params).fetchone()

def reprise_du_locataire(id_locataire, conn=None) -> Optional[str]:
    """Documentation retirée de la version publique."""
    if not id_locataire:
        return None
    ligne = _lire(conn, "SELECT mois_reprise FROM locataires WHERE id_locataire = ?", (id_locataire,))
    return (ligne['mois_reprise'] or None) if ligne else None

def mois_avant_reprise(mois, mois_reprise) -> bool:
    """Documentation retirée de la version publique."""
    return bool(mois_reprise) and (mois or '') < mois_reprise

def reprise_bloquante(id_locataire, avant_mois, conn=None) -> Optional[str]:
    """Documentation retirée de la version publique."""
    reprise = reprise_du_locataire(id_locataire, conn)
    return reprise if reprise and avant_mois and avant_mois < reprise else None

def refus_paiement_mois(id_locataire, mois, conn=None) -> Optional[str]:
    """Documentation retirée de la version publique."""
    reprise = reprise_du_locataire(id_locataire, conn)
    return message_paiement(reprise) if mois_avant_reprise(mois, reprise) else None

def refus_paiement_flux(id_transaction, conn=None) -> Optional[str]:
    """Documentation retirée de la version publique."""
    ligne = _lire(conn, "SELECT f.mois_facturation, l.mois_reprise FROM flux_financiers f "
                        "JOIN locataires l ON l.id_locataire = f.id_locataire WHERE f.id_transaction = ?",
                  (id_transaction,))
    if ligne is None or not mois_avant_reprise(ligne['mois_facturation'], ligne['mois_reprise']):
        return None
    return message_paiement(ligne['mois_reprise'])

def verifier_paiement_flux(id_transaction, conn=None):
    """Documentation retirée de la version publique."""
    message = refus_paiement_flux(id_transaction, conn)
    if message:
        raise RefusPaiementAvantReprise(message)

def verifier_paiement_mois(id_locataire, mois, conn=None):
    """Documentation retirée de la version publique."""
    message = refus_paiement_mois(id_locataire, mois, conn)
    if message:
        raise RefusPaiementAvantReprise(message)

class RefusReprise(RefusMetier):
    """Documentation retirée de la version publique."""

def message_reprise_regime(regime):
    """Documentation retirée de la version publique."""
    return (f"Point de reprise refusé : la société de ce locataire est au régime « {regime} », et le logiciel ne sait pas "
            "encore calculer les loyers non encaissés de sa déclaration à partir d'un solde de reprise. Ce n'est pas encore "
            "possible pour ce régime : laissez le point de reprise vide. "
            "Les sociétés à l'impôt sur le revenu ne sont pas concernées.")

def refus_reprise_regime(id_locataire, conn=None) -> Optional[str]:
    """Documentation retirée de la version publique."""
    from db.fiscal.par_regime import provision_creances_lue, regime_lu_par_la_synthese
    ligne = _lire(conn, "SELECT s.* FROM locataires l JOIN biens b ON b.id_bien = l.id_bien_affecte "
                        "JOIN societes s ON s.id_societe = b.id_societe WHERE l.id_locataire = ?", (id_locataire,))
    if ligne is None:
        return None
    soc = dict(ligne)
    return message_reprise_regime(regime_lu_par_la_synthese(soc)) if provision_creances_lue(soc) else None

def pieces_de_reference(id_locataire, limite=3):
    """Documentation retirée de la version publique."""
    from db.documents import get_documents_par_locataire, _normaliser_type_document
    cible = _normaliser_type_document('Quittances de loyer')
    pieces = []
    for doc in get_documents_par_locataire(id_locataire):
        if _normaliser_type_document(doc['type_document']) != cible or str(doc['id_document']).startswith('DL-'):
            continue
        pieces.append({'id_document': doc['id_document'],
                       'nom': doc['nom_affiche'] or doc['nom_fichier'] or doc['id_document']})
        if len(pieces) >= limite:
            break
    return pieces

def refus_document(id_locataire, mois_liste, conn=None) -> Optional[dict]:
    """Documentation retirée de la version publique."""
    reprise = reprise_du_locataire(id_locataire, conn)
    if not reprise or not any(mois_avant_reprise(m, reprise) for m in mois_liste):
        return None
    return _refus(id_locataire, reprise)

def _refus(id_locataire, mois_reprise):
    return {'mois_reprise': mois_reprise, 'message': message_document(mois_reprise),
            'pieces': pieces_de_reference(id_locataire)}

def refus_depuis_document(id_locataire, document) -> Optional[dict]:
    """Documentation retirée de la version publique."""
    reprise = (document or {}).get('avant_reprise')
    if reprise:
        return _refus(id_locataire, reprise)
    futur = (document or {}).get('versement_futur')
    if futur:
        return {'mois_reprise': None, 'versement_futur': futur, 'message': message_versement_futur(futur), 'pieces': []}
    return None

MSG_REPRISE_FUTURE = "Le point de reprise doit être un mois écoulé : choisissez un mois écoulé (ou le mois en cours)."
MSG_REPRISE_ILLISIBLE = "Le point de reprise doit être un mois valide (AAAA-MM) : choisissez un mois dans la liste."

def valider_mois_reprise(brut, aujourd_hui=None):
    """Documentation retirée de la version publique."""
    texte = str(brut or '').strip()
    if not texte:
        return None, None
    if not re.match(r'^\d{4}-(0[1-9]|1[0-2])$', texte):
        return None, MSG_REPRISE_ILLISIBLE
    jour = aujourd_hui or date.today()
    if texte > f"{jour.year:04d}-{jour.month:02d}":
        return None, MSG_REPRISE_FUTURE
    return texte, None

def _montant_fr(centimes):
    from helpers import montant_fr
    return montant_fr(centimes)

def etat_reprise_saisie(conn, id_locataire, nouvelle_reprise, nouvelle_ouverture) -> dict:
    """Documentation retirée de la version publique."""
    from db.loyers import calculer_solde_chaine_independant
    from db.ventilation_loyers import mois_dans_le_compte
    loc = conn.execute("SELECT solde_ouverture, mois_reprise FROM locataires WHERE id_locataire = ?",
                       (id_locataire,)).fetchone()
    ancienne_reprise = (loc['mois_reprise'] or None) if loc else None
    ancienne_ouverture = int((loc['solde_ouverture'] if loc else 0) or 0)
    calcule = None
    if nouvelle_reprise:

        calcule = calculer_solde_chaine_independant(id_locataire, avant_mois=nouvelle_reprise, conn=conn)
    flux = conn.execute("SELECT mois_facturation FROM flux_financiers WHERE id_locataire = ? AND archive = 0",
                        (id_locataire,)).fetchall()
    avant = {r['mois_facturation'] or '' for r in flux if mois_dans_le_compte(r['mois_facturation'], ancienne_reprise)}
    apres = {r['mois_facturation'] or '' for r in flux if mois_dans_le_compte(r['mois_facturation'], nouvelle_reprise)}
    return {
        'ancienne_reprise': ancienne_reprise, 'ancienne_ouverture': ancienne_ouverture,
        'nouvelle_reprise': nouvelle_reprise, 'nouvelle_ouverture': int(nouvelle_ouverture or 0),
        'jour': veille_reprise_fr(nouvelle_reprise) if nouvelle_reprise else '',
        'date_reprise': date_reprise_fr(nouvelle_reprise) if nouvelle_reprise else '',
        'calcule': calcule,
        'ecart': (int(nouvelle_ouverture or 0) - calcule) if calcule is not None else None,
        'nb_sortent': len(avant - apres), 'nb_entrent': len(apres - avant),
    }

def phrase_ecart(etat) -> str:
    """Documentation retirée de la version publique."""
    if not etat['nouvelle_reprise']:
        return (f"Le point de reprise est retiré : le compte repart du solde d'ouverture de "
                f"{_montant_fr(etat['nouvelle_ouverture'])} au démarrage et recompte tous les mois.")
    if etat['calcule'] is None:
        debut = (f"Le logiciel ne calcule aucun état du compte au {etat['jour']} (date antérieure à la reprise "
                 f"actuelle du {date_reprise_fr(etat['ancienne_reprise'])})")
    else:
        debut = f"Le logiciel calculait {_montant_fr(etat['calcule'])} au {etat['jour']}"
    phrase = f"{debut} ; vous saisissez {_montant_fr(etat['nouvelle_ouverture'])}"
    if etat['ecart'] is not None:
        phrase += f" ; écart {_montant_fr(etat['ecart'])}"
    phrase += "."
    if etat['nb_sortent'] or etat['nb_entrent']:
        phrase += (f" {etat['nb_sortent']} mois sortent du compte, {etat['nb_entrent']} y entrent "
                   "(leurs loyers restent à déclarer).")
    return phrase

TYPE_ACTION_REPRISE = 'reprise_locataire'

def reprise_a_confirmer(conn, id_locataire, nouvelle_reprise, nouvelle_ouverture) -> bool:
    """Documentation retirée de la version publique."""
    loc = conn.execute("SELECT solde_ouverture, mois_reprise FROM locataires WHERE id_locataire = ?",
                       (id_locataire,)).fetchone()
    if loc is None:
        return False
    ancienne = loc['mois_reprise'] or None
    if not ancienne and not nouvelle_reprise:
        return False
    return ancienne != (nouvelle_reprise or None) or int(loc['solde_ouverture'] or 0) != int(nouvelle_ouverture or 0)

def ecrire_reprise(conn, id_locataire, nouvelle_reprise, nouvelle_ouverture):
    """Documentation retirée de la version publique."""
    from db.loyers import recaler_chaine_locataire
    if not reprise_a_confirmer(conn, id_locataire, nouvelle_reprise, nouvelle_ouverture):
        return ''
    if nouvelle_reprise:
        refus = refus_reprise_regime(id_locataire, conn)
        if refus:
            raise RefusReprise(refus)
    etat = etat_reprise_saisie(conn, id_locataire, nouvelle_reprise, nouvelle_ouverture)
    conn.execute("UPDATE locataires SET mois_reprise = ?, solde_ouverture = ? WHERE id_locataire = ?",
                 (nouvelle_reprise or None, int(nouvelle_ouverture or 0), id_locataire))
    phrase = phrase_ecart(etat)
    conn.execute(
        "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (TYPE_ACTION_REPRISE, 'locataires', str(id_locataire),
         f"Point de reprise du locataire {id_locataire} modifié. {phrase}",
         f"mois_reprise={etat['ancienne_reprise'] or 'NULL'}, solde_ouverture={etat['ancienne_ouverture']}",
         f"mois_reprise={etat['nouvelle_reprise'] or 'NULL'}, solde_ouverture={etat['nouvelle_ouverture']}"))
    recaler_chaine_locataire(id_locataire, conn, cause='reprise')
    logging.info("Point de reprise du locataire %s : %s", id_locataire, phrase)
    return phrase
