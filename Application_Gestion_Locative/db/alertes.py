from services.delais_regularisation import delai_decompte_respecte
"""
db/alertes.py — Alertes, conformité, score de santé, complétude, encadrement loyers.
"""
import json
import logging
import os
import time
from datetime import date, datetime, timedelta
from dateutil.relativedelta import relativedelta
from db.core import get_db_context, fetchall, fetchone, execute, mode_suivi_effectif
from db.documents import _DOCS_COLS, _DOCS_JOINS, get_documents_locataire
from db.loyers import (
    get_alertes_irl,
    get_montants_appel_locataire,
)
from db.entites import get_bien
from services.controle_bascule import SIGNAL_ASSUJETTISSEMENT_TVA

_logger = logging.getLogger(__name__)

_ALERTES_CACHE_TTL_SECONDS = 45
_ALERTES_CACHE_MAX_ITEMS = 32
_alertes_cache = {}

def _signature_base_courante():
    """Documentation retirée de la version publique."""
    try:
        from db import core as _db_core
        db_path = _db_core.DB_PATH
        stat = os.stat(db_path)
        return (db_path, stat.st_mtime_ns, stat.st_size)
    except OSError:
        return ('', 0, 0)

def _copier_liste_dicts(rows):
    """Documentation retirée de la version publique."""
    return [dict(r) for r in rows]

def vider_cache_alertes():
    """Documentation retirée de la version publique."""
    _alertes_cache.clear()

def _cache_get(key):
    entry = _alertes_cache.get(key)
    if not entry:
        return None
    expires_at, value = entry
    if time.monotonic() >= expires_at:
        _alertes_cache.pop(key, None)
        return None
    return _copier_liste_dicts(value)

def _cache_set(key, value):
    if len(_alertes_cache) >= _ALERTES_CACHE_MAX_ITEMS:
        oldest_key = min(_alertes_cache, key=lambda k: _alertes_cache[k][0])
        _alertes_cache.pop(oldest_key, None)
    _alertes_cache[key] = (
        time.monotonic() + _ALERTES_CACHE_TTL_SECONDS,
        _copier_liste_dicts(value),
    )

def _lire_zones_tendues():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(os.path.dirname(__file__), '..', 'data', 'zones_tendues.json')
    chemin = os.path.normpath(chemin)
    try:
        with open(chemin, encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}

def _charger_zones_tendues():
    """Documentation retirée de la version publique."""
    return _lire_zones_tendues().get('codes_postaux', {})

def _charger_zones_tendues_partielles():
    """Documentation retirée de la version publique."""
    return _lire_zones_tendues().get('codes_postaux_partiels', {})

_ZONES_TENDUES_CP = _charger_zones_tendues()
_ZONES_TENDUES_CP_PARTIELS = _charger_zones_tendues_partielles()

def normaliser_nom_commune(nom):
    """Documentation retirée de la version publique."""
    import unicodedata
    texte = str(nom or '').replace('œ', 'oe').replace('Œ', 'oe')
    texte = ''.join(c for c in unicodedata.normalize('NFKD', texte) if not unicodedata.combining(c))
    texte = texte.lower()
    for sep in ("-", "'", "’", ".", ",", "_"):
        texte = texte.replace(sep, ' ')
    mots = [{'st': 'saint', 'ste': 'sainte'}.get(m, m) for m in texte.split()]
    return ' '.join(mots)

ZONE_OUI = 'zone'
ZONE_NON = 'hors_zone'
ZONE_A_CONFIRMER = 'a_confirmer'
ZONE_INCONNUE = 'inconnue'

def _commune_reconnue(communes, texte):
    """Documentation retirée de la version publique."""
    voulu = normaliser_nom_commune(texte)
    if not voulu:
        return None
    for nom in communes:
        if normaliser_nom_commune(nom) == voulu:
            return nom
    return None

def _normaliser_id(raw_id):
    """Documentation retirée de la version publique."""
    if raw_id is None:
        return ''
    return str(raw_id).strip()

def _lien_fiche_locataire(id_locataire, fallback='/locataires'):
    """Documentation retirée de la version publique."""
    identifiant = _normaliser_id(id_locataire)
    if not identifiant:
        return fallback
    return f"/locataires/{identifiant}/modifier"

def _lien_fiche_bien(id_bien, fallback='/biens'):
    """Documentation retirée de la version publique."""
    identifiant = _normaliser_id(id_bien)
    if not identifiant:
        return fallback
    return f"/biens/{identifiant}/modifier"

def _lien_fiche_societe(id_societe_cible, fallback='/societes'):
    """Documentation retirée de la version publique."""
    identifiant = _normaliser_id(id_societe_cible)
    if not identifiant:
        return fallback
    return f"/societes/{identifiant}/modifier"

def _infos_mode_gestion_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    identifiant = _normaliser_id(id_locataire)
    if not identifiant:
        return {'id_bien': '', 'mode_gestion': ''}
    row = fetchone("""
        SELECT b.id_bien, COALESCE(b.gestion_deleguee, 0) AS gestion_deleguee
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        WHERE l.id_locataire = ?
        LIMIT 1
    """, (identifiant,))
    if not row:
        return {'id_bien': '', 'mode_gestion': ''}
    data = dict(row)
    id_bien = _normaliser_id(data.get('id_bien'))
    if not id_bien:
        return {'id_bien': '', 'mode_gestion': ''}
    mode = 'delegue' if int(data.get('gestion_deleguee') or 0) else 'direct'
    return {'id_bien': id_bien, 'mode_gestion': mode}

def _infos_contexte_mode_suivi(id_bien='', id_locataire='', id_societe=''):
    """Documentation retirée de la version publique."""
    id_bien = _normaliser_id(id_bien)
    id_locataire = _normaliser_id(id_locataire)
    id_societe = _normaliser_id(id_societe)

    if id_locataire:
        row = fetchone("""
            SELECT l.id_locataire, b.id_bien, b.id_societe, b.mode_suivi_override,
                   s.mode_suivi_defaut
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            LEFT JOIN societes s ON b.id_societe = s.id_societe
            WHERE l.id_locataire = ?
            LIMIT 1
        """, (id_locataire,))
        if row:
            data = dict(row)
            id_bien = id_bien or _normaliser_id(data.get('id_bien'))
            id_societe = id_societe or _normaliser_id(data.get('id_societe'))
            return {
                'id_bien': id_bien,
                'id_societe': id_societe,
                'mode_suivi': mode_suivi_effectif(
                    bien={
                        'id_bien': id_bien,
                        'id_societe': id_societe,
                        'mode_suivi_override': data.get('mode_suivi_override') or '',
                    },
                    societe={
                        'id_societe': id_societe,
                        'mode_suivi_defaut': data.get('mode_suivi_defaut'),
                    },
                ),
            }

    if id_bien:
        row = fetchone("""
            SELECT b.id_bien, b.id_societe, b.mode_suivi_override,
                   s.mode_suivi_defaut
            FROM biens b
            LEFT JOIN societes s ON b.id_societe = s.id_societe
            WHERE b.id_bien = ?
            LIMIT 1
        """, (id_bien,))
        if row:
            data = dict(row)
            id_societe = id_societe or _normaliser_id(data.get('id_societe'))
            return {
                'id_bien': id_bien,
                'id_societe': id_societe,
                'mode_suivi': mode_suivi_effectif(
                    bien={
                        'id_bien': id_bien,
                        'id_societe': id_societe,
                        'mode_suivi_override': data.get('mode_suivi_override') or '',
                    },
                    societe={
                        'id_societe': id_societe,
                        'mode_suivi_defaut': data.get('mode_suivi_defaut'),
                    },
                ),
            }

    if id_societe:
        row = fetchone(
            "SELECT id_societe, mode_suivi_defaut FROM societes WHERE id_societe = ?",
            (id_societe,),
        )
        if row:
            data = dict(row)
            return {
                'id_bien': '',
                'id_societe': id_societe,
                'mode_suivi': mode_suivi_effectif(societe=data),
            }

    return {'id_bien': id_bien, 'id_societe': id_societe, 'mode_suivi': 'suivi_complet'}

def get_alertes_dg_delai(jours_horizon=7, id_societe=None):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        if id_societe:
            rows = conn.execute("""
                SELECT r.*, l.identite_complete, l.depot_garantie, b.adresse_complete
                FROM restitutions_dg r
                JOIN locataires l ON r.id_locataire = l.id_locataire
                LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
                WHERE r.statut != 'Restitué'
                  AND r.date_remise_cles != ''
                  AND r.rowid = (SELECT MAX(d.rowid) FROM restitutions_dg d WHERE d.id_locataire = r.id_locataire)
                  AND MAX(COALESCE(l.depot_garantie, 0), COALESCE(r.montant_dg, 0), COALESCE(r.depot_initial, 0)) > 0
                  AND b.id_societe = ?
            """, (id_societe,)).fetchall()
        else:
            rows = conn.execute("""
                SELECT r.*, l.identite_complete, l.depot_garantie, b.adresse_complete
                FROM restitutions_dg r
                JOIN locataires l ON r.id_locataire = l.id_locataire
                LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
                WHERE r.statut != 'Restitué'
                  AND r.date_remise_cles != ''
                  AND r.rowid = (SELECT MAX(d.rowid) FROM restitutions_dg d WHERE d.id_locataire = r.id_locataire)
                  AND MAX(COALESCE(l.depot_garantie, 0), COALESCE(r.montant_dg, 0), COALESCE(r.depot_initial, 0)) > 0
            """).fetchall()
    alertes = []
    today = date.today()

    for r in rows:
        try:
            date_cles = date.fromisoformat(r['date_remise_cles'][:10])
            from db.depot_garantie import etat_des_lieux_non_conforme
            delai_mois = 2 if etat_des_lieux_non_conforme(dict(r)) else 1

            mois_limite = date_cles.month + delai_mois
            annee_limite = date_cles.year + (mois_limite - 1) // 12
            mois_limite   = ((mois_limite - 1) % 12) + 1
            try:
                date_limite = date_cles.replace(year=annee_limite, month=mois_limite)
            except ValueError:
                import calendar
                date_limite = date_cles.replace(
                    year=annee_limite, month=mois_limite,
                    day=calendar.monthrange(annee_limite, mois_limite)[1])
            jours = (date_limite - today).days

            from db.depot_garantie import calculer_majoration_dg, MajorationDGIncalculable
            from services.refus_metier import message_pour_utilisateur
            penalite_erreur = None
            qualification = None
            mention = ''
            try:
                res_maj = calculer_majoration_dg(
                    r['id_locataire'], dict(r), r['depot_garantie'], aujourdhui=today)
                penalite = res_maj['majoration']
                nb_mois_retard = res_maj['nb_mois']
                montant_total_du = res_maj['total_a_restituer']
                qualification = res_maj['qualification']
                mention = res_maj.get('mention_hors_loi_89', '')
            except MajorationDGIncalculable as exc:
                penalite = None
                nb_mois_retard = None
                montant_total_du = None
                penalite_erreur = message_pour_utilisateur(exc)

            if mention:
                if date_cles > today:
                    continue
                date_limite = delai_mois = jours = None
            if jours is None or jours <= jours_horizon:
                alertes.append({
                    'id_locataire':    r['id_locataire'],
                    'identite':        r['identite_complete'],
                    'adresse':         r['adresse_complete'] or '',
                    'depot_garantie':  r['depot_garantie'] or 0,
                    'date_remise_cles':r['date_remise_cles'],
                    'date_limite':     date_limite.isoformat() if date_limite else '',
                    'jours_restants':  jours,
                    'depasse':         jours is not None and jours < 0,
                    'delai_mois':      delai_mois,

                    'nb_mois_retard':  nb_mois_retard,
                    'penalite':        penalite,
                    'penalite_erreur': penalite_erreur,
                    'qualification':   qualification,
                    'mention_hors_loi_89': mention,
                    'montant_total_du': montant_total_du,
                })
        except (ValueError, TypeError):
            pass
    return alertes

def get_alertes_dg_manquantes(id_societe=None) -> list:
    """Documentation retirée de la version publique."""
    if id_societe:
        locataires_sortis = fetchall("""
            SELECT l.id_locataire, l.identite_complete, l.depot_garantie,
                   l.date_expiration_bail,
                   b.adresse_complete
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            WHERE l.statut_locataire = 'Sorti'
              AND l.depot_garantie > 0
              AND COALESCE(b.gestion_deleguee, 0) = 0
              AND b.id_societe = ?
        """, (id_societe,))
    else:
        locataires_sortis = fetchall("""
            SELECT l.id_locataire, l.identite_complete, l.depot_garantie,
                   l.date_expiration_bail,
                   b.adresse_complete
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            WHERE l.statut_locataire = 'Sorti'
              AND l.depot_garantie > 0
        """)

    alertes = []

    for loc in locataires_sortis:
        id_loc = loc['id_locataire']

        fiche = fetchone("""
            SELECT id_restitution, statut, date_remise_cles
            FROM restitutions_dg
            WHERE id_locataire = ?
            ORDER BY rowid DESC
            LIMIT 1
        """, (id_loc,))

        if fiche is None:

            alertes.append({
                'id_locataire':   id_loc,
                'identite':       loc['identite_complete'],
                'adresse':        loc['adresse_complete'] or '',
                'depot_garantie': loc['depot_garantie'] or 0,
                'date_sortie':    loc['date_expiration_bail'] or '',
                'niveau_alerte':  'critique',
                'message':        (
                    'Aucune fiche de restitution créée — '
                    'le délai légal court depuis la remise des clés'
                ),
            })
        elif (fiche['statut'] or '').strip() == 'En attente' and not (fiche['date_remise_cles'] or '').strip():

            alertes.append({
                'id_locataire':   id_loc,
                'identite':       loc['identite_complete'],
                'adresse':        loc['adresse_complete'] or '',
                'depot_garantie': loc['depot_garantie'] or 0,
                'date_sortie':    loc['date_expiration_bail'] or '',
                'niveau_alerte':  'moyen',
                'message':        (
                    'Fiche de restitution incomplète — '
                    'la date de remise des clés n\'est pas renseignée'
                ),
            })

    return alertes

def get_alertes_dpe(id_societe=None):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        if id_societe:
            biens = conn.execute("""
                SELECT b.id_bien, b.adresse_complete, b.dpe_classe, b.statut_bien,
                       b.annee_construction, b.zone_tendue,
                       l.identite_complete, l.id_locataire
                FROM biens b
                LEFT JOIN locataires l ON l.id_bien_affecte = b.id_bien
                  AND l.statut_locataire = 'Actif'
                WHERE b.dpe_classe IN ('E','F','G') AND b.id_societe = ?
                  AND COALESCE(b.archive, 0) = 0
                ORDER BY b.dpe_classe DESC
            """, (id_societe,)).fetchall()
        else:
            biens = conn.execute("""
                SELECT b.id_bien, b.adresse_complete, b.dpe_classe, b.statut_bien,
                       b.annee_construction, b.zone_tendue,
                       l.identite_complete, l.id_locataire
                FROM biens b
                LEFT JOIN locataires l ON l.id_bien_affecte = b.id_bien
                  AND l.statut_locataire = 'Actif'
                WHERE b.dpe_classe IN ('E','F','G')
                  AND COALESCE(b.archive, 0) = 0
                ORDER BY b.dpe_classe DESC
            """).fetchall()

    annee_courante = date.today().year
    alertes = []
    for b in biens:
        classe = (b['dpe_classe'] or '').upper()
        if   classe == 'G': niveau = 'danger';  annee_interdiction = 2025; msg = 'Interdit à la location depuis le 01/01/2025'
        elif classe == 'F': niveau = 'danger';  annee_interdiction = 2028; msg = 'Interdit à la location dès le 01/01/2028'
        elif classe == 'E': niveau = 'warning'; annee_interdiction = 2034; msg = 'Interdit à la location dès le 01/01/2034'
        else:

            continue
        alertes.append({
            'id_bien':           b['id_bien'],
            'adresse':           b['adresse_complete'],
            'dpe_classe':        classe,
            'statut_bien':       b['statut_bien'],
            'annee_interdiction':annee_interdiction,
            'annees_restantes':  annee_interdiction - annee_courante,
            'message':           msg,
            'niveau':            niveau,
            'locataire':         b['identite_complete'],
            'id_locataire':      b['id_locataire'],
        })
    return alertes

def get_baux_expirants(jours=90, id_societe=None, pour_envoi=False):

    pour_envoi = 1 if pour_envoi else 0

    if id_societe:
        return fetchall("""
            SELECT l.*, b.adresse_complete, s.nom_societe,
                   CAST(julianday(l.date_expiration_bail) - julianday('now') AS INTEGER) AS jours_restants
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            LEFT JOIN societes s ON b.id_societe = s.id_societe
            WHERE l.statut_locataire = 'Actif'
              AND l.date_expiration_bail != ''
              AND (? = 0 OR l.desactiver_alerte_email = 0)
              AND l.date_expiration_bail >= date('now')
              AND l.date_expiration_bail <= date('now', '+' || ? || ' days')
              AND b.id_societe = ?
            ORDER BY l.date_expiration_bail
        """, (pour_envoi, jours, id_societe))
    return fetchall("""
        SELECT l.*, b.adresse_complete, s.nom_societe,
               CAST(julianday(l.date_expiration_bail) - julianday('now') AS INTEGER) AS jours_restants
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        LEFT JOIN societes s ON b.id_societe = s.id_societe
        WHERE l.statut_locataire = 'Actif'
          AND l.date_expiration_bail != ''
          AND (? = 0 OR l.desactiver_alerte_email = 0)
          AND l.date_expiration_bail >= date('now')
          AND l.date_expiration_bail <= date('now', '+' || ? || ' days')
        ORDER BY l.date_expiration_bail
    """, (pour_envoi, jours))

DUREE_VALIDITE_DOCS_SOCIETE = {
    'K-bis (extrait RCS)':                          3 / 12,
    'Avis de situation SIRENE':                     None,
    'Assurance responsabilité civile professionnelle': 1,
    'Attestation de régularité fiscale':            1,
}

def evaluer_zone_tendue(adresse=None, code_postal=None, ville=None):
    """Documentation retirée de la version publique."""
    cp = str(code_postal or '').strip()
    texte_ville = ville
    if not cp and adresse:
        import re
        m = re.search(r'(?<!\d)(\d{5})(?!\d)', str(adresse))
        if m:
            cp = m.group(1)
            communes_adresse = (_ZONES_TENDUES_CP_PARTIELS.get(cp) or [])
            adresse_norm = ' ' + normaliser_nom_commune(adresse) + ' '
            texte_ville = next((n for n in communes_adresse
                                if ' ' + normaliser_nom_commune(n) + ' ' in adresse_norm), None)
    if not cp:
        return ZONE_INCONNUE, None
    communes = _ZONES_TENDUES_CP.get(cp)
    if communes:
        return ZONE_OUI, (_commune_reconnue(communes, texte_ville) or communes[0])
    partielles = _ZONES_TENDUES_CP_PARTIELS.get(cp)
    if partielles:
        reconnue = _commune_reconnue(partielles, texte_ville)
        if reconnue:
            return ZONE_OUI, reconnue
        return ZONE_A_CONFIRMER, None
    return ZONE_NON, None

def detecter_zone_tendue(adresse=None, code_postal=None, ville=None):
    """Documentation retirée de la version publique."""
    etat, nom = evaluer_zone_tendue(adresse=adresse, code_postal=code_postal, ville=ville)
    return nom if etat == ZONE_OUI else None

_DUREE_VALIDITE_NIVEAU3_FALLBACK = {
    'diagnostic_dpe':            120,
    'dpe':                       120,
    'diagnostic_electricite':    72,
    'diagnostic_gaz':            72,
    'diagnostic_erp':            6,
    'assurance_pno':             12,
    'attestation_assurance':     12,
    'attestation_assurance_locataire': 12,
    'declaration_tva':           12,
    'diagnostic_amiante':        None,
    'diagnostic_plomb':          None,
    'diagnostic_surface':        None,
    'inventaire_meuble':         None,
    'rapport_technique_amiante': None,
}

def _charger_durees_validite_niveau3():
    """Documentation retirée de la version publique."""
    try:
        rows = fetchall(
            "SELECT type_document, duree_validite_mois FROM documents_obligatoires_par_usage"
        )
    except Exception:
        rows = []
    if not rows:
        return dict(_DUREE_VALIDITE_NIVEAU3_FALLBACK)
    table = {}
    for r in rows:
        typ = r['type_document']
        duree = r['duree_validite_mois']
        if typ in table:
            existant = table[typ]

            if duree is None:
                continue
            if existant is None or duree < existant:
                table[typ] = duree
        else:
            table[typ] = duree

    for k, v in _DUREE_VALIDITE_NIVEAU3_FALLBACK.items():
        table.setdefault(k, v)
    return table

def _calculer_date_expiration_niveau3(type_document, annee_document, date_emission='', durees_validite=None):
    """Documentation retirée de la version publique."""
    if not type_document:
        return ''
    from services.validite_dpe import est_dpe_individuel, evaluer_validite_dpe
    if est_dpe_individuel({'type_document': type_document}):
        validite = evaluer_validite_dpe(
            {'date_emission': date_emission, 'date_expiration': ''}, __import__('datetime').date.today())
        return validite['echeance'].isoformat() if validite['echeance'] else ''
    table = durees_validite if durees_validite is not None else _charger_durees_validite_niveau3()
    duree_mois = table.get(type_document)
    if duree_mois is None:
        return ''
    base = (date_emission or '').strip()
    if not base and annee_document:
        base = f"{int(annee_document):04d}-01-01"
    if not base:
        return ''
    try:
        from datetime import date as _date
        from dateutil.relativedelta import relativedelta  # type: ignore
        base_date = _date.fromisoformat(base[:10])
        exp = base_date + relativedelta(months=int(duree_mois))
        return exp.isoformat()
    except (ValueError, TypeError):
        return ''

def _ligne_dpe_a_verifier(document, validite):
    """Documentation retirée de la version publique."""
    ligne = dict(document)
    ligne['date_expiration_saisie'] = ligne.get('date_expiration') or ''
    ligne['date_expiration'] = ''
    ligne['jours_restants'] = None
    ligne['statut'] = 'À vérifier'
    ligne['a_verifier_date_emission'] = True
    ligne['motif_validite_dpe'] = validite['motif']
    return ligne

def get_documents_expirants(jours=60, id_societe=None):
    """Documentation retirée de la version publique."""
    from datetime import date as _date
    today = _date.today()
    horizon = today + __import__('datetime').timedelta(days=int(jours))
    from services.validite_dpe import est_dpe_individuel, evaluer_validite_dpe

    if id_societe:
        legacy = fetchall(
            _DOCS_COLS + """,
                   CAST(julianday(d.date_expiration) - julianday('now') AS INTEGER) AS jours_restants
            """ + _DOCS_JOINS + """
            LEFT JOIN biens bloc ON d.type_entite='locataire' AND l.id_bien_affecte=bloc.id_bien
            WHERE ((d.date_expiration != ''
              AND d.date_expiration <= date('now', '+' || ? || ' days'))
              OR LOWER(d.type_document) LIKE 'dpe%'
              OR d.type_document = 'diagnostic_dpe')
              AND (
                (d.type_entite='bien'          AND b.id_societe=?)
                OR (d.type_entite='locataire'  AND bloc.id_societe=?)
                OR (d.type_entite='regularisation' AND b3.id_societe=?)
              )
              AND COALESCE(d.archive, 0) = 0 AND COALESCE(d.statut, '') NOT IN ('Archivé', 'Archive')
            ORDER BY d.date_expiration
        """, (jours, id_societe, id_societe, id_societe))
    else:
        legacy = fetchall(
            _DOCS_COLS + """,
                   CAST(julianday(d.date_expiration) - julianday('now') AS INTEGER) AS jours_restants
            """ + _DOCS_JOINS + """
            WHERE ((d.date_expiration != ''
              AND d.date_expiration <= date('now', '+' || ? || ' days'))
              OR LOWER(d.type_document) LIKE 'dpe%'
              OR d.type_document = 'diagnostic_dpe')
              AND COALESCE(d.archive, 0) = 0 AND COALESCE(d.statut, '') NOT IN ('Archivé', 'Archive')
            ORDER BY d.date_expiration
        """, (jours,))

    resultats = []
    for row in legacy:
        d = dict(row)
        if est_dpe_individuel(d):
            validite = evaluer_validite_dpe(d, today)
            echeance = validite['echeance']
            if validite['statut'] == 'inconnu':
                resultats.append(_ligne_dpe_a_verifier(d, validite))
                continue
            if not echeance or echeance > horizon:
                continue
            d['date_expiration_saisie'] = d.get('date_expiration') or ''
            d['date_expiration'] = echeance.isoformat()
            d['jours_restants'] = (echeance - today).days
            d['statut'] = 'Expiré' if validite['statut'] == 'expire' else 'À renouveler'
            d['motif_validite_dpe'] = validite['motif']
        elif not d.get('date_expiration') or d['date_expiration'] > horizon.isoformat():
            continue
        resultats.append(d)
    ids_deja_vus = {r['id_document'] for r in resultats}
    durees_validite_niveau3 = _charger_durees_validite_niveau3()

    try:
        if id_societe:
            niveau3 = fetchall("""
                SELECT d.id_document, d.type_document, d.annee_document,
                       d.date_emission, d.date_expiration, d.nom_fichier,
                       d.statut, d.niveau_exploitation, d.chemin_fichier_absolu,
                       'bien' AS type_entite, db.id_bien AS id_entite,
                       b.adresse_complete AS libelle_entite,
                       b.id_societe AS id_societe_bien
                FROM documents d
                JOIN document_biens db ON db.id_document = d.id_document
                JOIN biens b ON b.id_bien = db.id_bien
                WHERE COALESCE(d.archive, 0) = 0 AND COALESCE(d.statut, '') NOT IN ('Archivé', 'Archive')
                  AND b.id_societe = ?
                UNION ALL
                SELECT d.id_document, d.type_document, d.annee_document,
                       d.date_emission, d.date_expiration, d.nom_fichier,
                       d.statut, d.niveau_exploitation, d.chemin_fichier_absolu,
                       'locataire' AS type_entite, dl.id_locataire AS id_entite,
                       l.identite_complete AS libelle_entite,
                       b2.id_societe AS id_societe_bien
                FROM documents d
                JOIN document_locataires dl ON dl.id_document = d.id_document
                JOIN locataires l ON l.id_locataire = dl.id_locataire
                LEFT JOIN biens b2 ON l.id_bien_affecte = b2.id_bien
                WHERE COALESCE(d.archive, 0) = 0 AND COALESCE(d.statut, '') NOT IN ('Archivé', 'Archive')
                  AND b2.id_societe = ?
            """, (id_societe, id_societe))
        else:
            niveau3 = fetchall("""
                SELECT d.id_document, d.type_document, d.annee_document,
                       d.date_emission, d.date_expiration, d.nom_fichier,
                       d.statut, d.niveau_exploitation, d.chemin_fichier_absolu,
                       'bien' AS type_entite, db.id_bien AS id_entite,
                       b.adresse_complete AS libelle_entite,
                       NULL AS id_societe_bien
                FROM documents d
                JOIN document_biens db ON db.id_document = d.id_document
                LEFT JOIN biens b ON b.id_bien = db.id_bien
                WHERE COALESCE(d.archive, 0) = 0 AND COALESCE(d.statut, '') NOT IN ('Archivé', 'Archive')
                UNION ALL
                SELECT d.id_document, d.type_document, d.annee_document,
                       d.date_emission, d.date_expiration, d.nom_fichier,
                       d.statut, d.niveau_exploitation, d.chemin_fichier_absolu,
                       'locataire' AS type_entite, dl.id_locataire AS id_entite,
                       l.identite_complete AS libelle_entite,
                       NULL AS id_societe_bien
                FROM documents d
                JOIN document_locataires dl ON dl.id_document = d.id_document
                LEFT JOIN locataires l ON l.id_locataire = dl.id_locataire
                WHERE COALESCE(d.archive, 0) = 0 AND COALESCE(d.statut, '') NOT IN ('Archivé', 'Archive')
            """)

        for r in niveau3:
            id_doc = r['id_document']
            if id_doc in ids_deja_vus:
                continue
            if est_dpe_individuel(r):
                validite = evaluer_validite_dpe(r, today)
                if validite['statut'] == 'inconnu':
                    resultats.append(_ligne_dpe_a_verifier({
                        'id_document': id_doc, 'type_entite': r['type_entite'],
                        'id_entite': r['id_entite'], 'type_document': r['type_document'],
                        'nom_fichier': r['nom_fichier'] or '', 'nom_affiche': r['nom_fichier'] or '',
                        'date_emission': r['date_emission'] or '', 'date_expiration': r['date_expiration'] or '',
                        'libelle_entite': r['libelle_entite'] or '', 'nom_entite': r['libelle_entite'] or '',
                        'source_dl': 2,
                    }, validite))
                    ids_deja_vus.add(id_doc)
                    continue
                date_exp_calculee = (validite['echeance'].isoformat()
                                     if validite['echeance'] else '')
            else:
                validite = None
                date_exp_calculee = _calculer_date_expiration_niveau3(
                    r['type_document'], r['annee_document'], r['date_emission'] or '',
                    durees_validite=durees_validite_niveau3,
                )
            if not date_exp_calculee:
                continue
            try:
                exp_dt = _date.fromisoformat(date_exp_calculee)
            except (ValueError, TypeError):
                continue

            if exp_dt > horizon:
                continue
            jours_restants = (exp_dt - today).days
            resultats.append({
                'id_document':       id_doc,
                'type_entite':       r['type_entite'],
                'id_entite':         r['id_entite'],
                'type_document':     r['type_document'],
                'nom_fichier':       r['nom_fichier'] or '',
                'date_emission':     r['date_emission'] or '',
                'date_expiration':   date_exp_calculee,
                'statut':            ('Expiré' if validite['statut'] == 'expire' else 'À renouveler')
                                     if validite else (r['statut'] or 'Valide'),
                'notes':             '',
                'chemin_fichier':    r['chemin_fichier_absolu'] or '',
                'nom_affiche':       r['nom_fichier'] or '',
                'archive':           0,
                'date_archive':      '',
                'libelle_entite':    r['libelle_entite'] or '',
                'source_dl':         2,
                'jours_restants':    jours_restants,
                'motif_validite_dpe': validite['motif'] if validite else '',
                'nom_entite':        r['libelle_entite'] or '',
            })
            ids_deja_vus.add(id_doc)
    except Exception as exc:  # noqa: BLE001
        _logger.warning("get_documents_expirants/niveau3: %s", exc)

    resultats.sort(key=lambda d: d.get('date_expiration') or '9999-12-31')
    return resultats

def get_alertes_sinistres(id_societe=None):
    """Documentation retirée de la version publique."""
    if id_societe:
        return fetchall("""
            SELECT s.*, b.adresse_complete
            FROM sinistres s LEFT JOIN biens b ON s.id_bien=b.id_bien
            WHERE s.statut IN ('Déclaré','En cours') AND b.id_societe=?
            ORDER BY s.date_sinistre DESC
        """, (id_societe,))
    return fetchall("""
        SELECT s.*, b.adresse_complete
        FROM sinistres s LEFT JOIN biens b ON s.id_bien=b.id_bien
        WHERE s.statut IN ('Déclaré','En cours')
        ORDER BY s.date_sinistre DESC
    """)

_MAPPING_TYPES_DOC_BIENS = {
    'DPE (Diagnostic de Performance Énergétique)':          ['diagnostic_dpe', 'dpe'],
    'Diagnostic amiante (DTA — avant 1997)':                ['diagnostic_amiante', 'rapport_technique_amiante'],
    'Diagnostic plomb (CREP — avant 1949)':                 ['diagnostic_plomb', 'rapport_plomb'],
    'Diagnostic électricité (installation > 15 ans)':       ['diagnostic_electricite'],
    'Diagnostic gaz (installation > 15 ans)':               ['diagnostic_gaz'],
    'État des risques et pollutions (ERP)':                 ['diagnostic_erp'],
    'Mesurage loi Boutin (surface habitable)':              ['diagnostic_surface'],
    'Assurance PNO (Propriétaire Non Occupant)':            ['assurance_pno'],
    'Inventaire du mobilier (LMNP/LMP)':                    ['inventaire_meuble'],
    'Rapport technique amiante (commercial)':               ['rapport_technique_amiante'],
}

def _types_presents_bien(id_bien):
    """Documentation retirée de la version publique."""
    legacy = fetchall("""
        SELECT DISTINCT type_document
        FROM documents
        WHERE type_entite = 'bien'
          AND id_entite = ?
          AND COALESCE(archive, 0) = 0
          AND (statut IS NULL OR statut != 'Archivé')
    """, (id_bien,))
    types_legacy = {r['type_document'] for r in legacy if r['type_document']}

    niveau3 = fetchall("""
        SELECT DISTINCT d.type_document
        FROM documents d
        JOIN document_biens db ON db.id_document = d.id_document
        WHERE db.id_bien = ?
          AND COALESCE(d.archive, 0) = 0
          AND (d.statut IS NULL OR d.statut != 'Archivé')
    """, (id_bien,))
    types_niveau3 = {r['type_document'] for r in niveau3 if r['type_document']}

    return types_legacy | types_niveau3

def _obligations_pour_usage(usage_bien):
    """Documentation retirée de la version publique."""
    try:
        rows = fetchall("""
            SELECT type_document, obligatoire, commentaire
            FROM documents_obligatoires_par_usage
            WHERE usage_bien = ? AND obligatoire = 1
        """, (usage_bien,))
        return [dict(r) for r in rows]
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (db/alertes.py:_obligations_pour_usage) — dette 12d", exc_info=True)
        return []

def _label_humain_type_niveau3(type_doc):
    """Documentation retirée de la version publique."""
    mapping = {
        'diagnostic_dpe':            'DPE (Diagnostic de Performance Énergétique)',
        'diagnostic_plomb':          'Diagnostic plomb (CREP)',
        'diagnostic_amiante':        'Diagnostic amiante (DTA)',
        'diagnostic_electricite':    'Diagnostic électricité',
        'diagnostic_gaz':            'Diagnostic gaz',
        'diagnostic_surface':        'Mesurage loi Boutin (surface habitable)',
        'diagnostic_erp':            'État des risques et pollutions (ERP)',
        'assurance_pno':             'Assurance PNO (Propriétaire Non Occupant)',
        'inventaire_meuble':         'Inventaire du mobilier (LMNP/LMP)',
        'rapport_technique_amiante': 'Rapport technique amiante',

        'declaration_tva':           "Déclaration de TVA (CA3 ou CA12)",
    }
    return mapping.get(type_doc, type_doc)

def types_couvrant(type_technique) -> set:
    """Documentation retirée de la version publique."""
    couvrants = {type_technique, _label_humain_type_niveau3(type_technique)}
    for libelle, alias in _MAPPING_TYPES_DOC_BIENS.items():
        if type_technique in alias:
            couvrants.update([libelle], alias)
    if type_technique == 'diagnostic_dpe':
        couvrants.add('DPE')
    return couvrants

def get_documents_manquants_biens(id_societe=None) -> list:
    """Documentation retirée de la version publique."""
    from datetime import date as _date
    annee_courante = _date.today().year
    annee_limite_installs = annee_courante - 15

    if id_societe:
        biens = fetchall("""
            SELECT id_bien, adresse_complete, annee_construction, regime_location, usage_bien
            FROM biens
            WHERE statut_bien = 'Loué' AND id_societe = ?
        """, (id_societe,))
    else:
        biens = fetchall("""
            SELECT id_bien, adresse_complete, annee_construction, regime_location, usage_bien
            FROM biens
            WHERE statut_bien = 'Loué'
        """)

    manquants = []

    for bien in biens:
        id_bien = bien['id_bien']
        annee = bien['annee_construction'] or 0
        regime = (bien['regime_location'] or '').strip()
        usage = (bien['usage_bien'] or 'habitation_nu').strip()

        if usage == 'parking':
            continue

        types_presents = _types_presents_bien(id_bien)

        def couvert_par_alias(label_legacy):
            """Documentation retirée de la version publique."""
            aliases = _MAPPING_TYPES_DOC_BIENS.get(label_legacy, [])
            if label_legacy in types_presents:
                return True
            return any(a in types_presents for a in aliases)

        def manque(nom_doc, raison):
            if not couvert_par_alias(nom_doc):
                manquants.append({
                    'id_bien':           id_bien,
                    'adresse_complete':  bien['adresse_complete'],
                    'document_manquant': nom_doc,
                    'raison':            raison,
                })

        obligations_table = _obligations_pour_usage(usage)

        if obligations_table:

            for oblig in obligations_table:
                typ = oblig['type_document']

                if typ == 'diagnostic_amiante':
                    if not annee or annee >= 1997:
                        continue
                elif typ == 'diagnostic_plomb':
                    if not annee or annee >= 1949:
                        continue
                elif typ in ('diagnostic_electricite', 'diagnostic_gaz'):
                    if not annee or annee >= annee_limite_installs:
                        continue
                elif typ == 'diagnostic_surface':

                    if usage not in ('habitation_nu', 'habitation_meuble'):
                        continue
                    if regime not in ('Vide', 'Meublé'):
                        continue

                label = _label_humain_type_niveau3(typ)
                if types_couvrant(typ) & types_presents:
                    continue
                commentaire = oblig.get('commentaire') or 'Obligatoire'
                manquants.append({
                    'id_bien':           id_bien,
                    'adresse_complete':  bien['adresse_complete'],
                    'document_manquant': label,
                    'raison':            commentaire,
                })
        else:

            if usage not in ('habitation_nu', 'habitation_meuble', ''):
                continue

            manque(
                'DPE (Diagnostic de Performance Énergétique)',
                'Toujours obligatoire',
            )

            if annee and annee < 1997:
                manque(
                    'Diagnostic amiante (DTA — avant 1997)',
                    f'Construction avant 1997 (annee_construction={annee})',
                )

            if annee and annee < 1949:
                manque(
                    'Diagnostic plomb (CREP — avant 1949)',
                    f'Construction avant 1949 (annee_construction={annee})',
                )

            if annee and annee < annee_limite_installs:
                manque(
                    'Diagnostic électricité (installation > 15 ans)',
                    f'Installation potentiellement > 15 ans (annee_construction={annee})',
                )
                manque(
                    'Diagnostic gaz (installation > 15 ans)',
                    f'Installation potentiellement > 15 ans (annee_construction={annee})',
                )

            manque(
                'État des risques et pollutions (ERP)',
                'Toujours obligatoire',
            )

            if regime in ('Vide', 'Meublé'):
                manque(
                    'Mesurage loi Boutin (surface habitable)',
                    f'Obligatoire pour les locations {regime}',
                )

            manque(
                'Assurance PNO (Propriétaire Non Occupant)',
                'Toujours obligatoire',
            )

    return manquants

_MAPPING_TYPES_DOC_LOCATAIRES = {
    'Contrat de bail':                               ['bail', 'bail_nu', 'bail_meuble', 'bail_box_parking'],
    'État des lieux entrée':                         ['etat_des_lieux_entree', 'etat_des_lieux'],
    'Attestation assurance MRH':                     ['attestation_assurance', 'attestation_assurance_locataire'],
    'Acte de cautionnement (garant)':                ['acte_cautionnement', 'caution'],
    'Notice information locataire (décret 2015-587)': ['notice_information_locataire', 'notice_locataire'],
}

def _types_presents_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    legacy = fetchall("""
        SELECT DISTINCT type_document
        FROM documents
        WHERE type_entite = 'locataire'
          AND id_entite = ?
          AND COALESCE(archive, 0) = 0
          AND (statut IS NULL OR statut != 'Archivé')
    """, (id_locataire,))
    types_legacy = {r['type_document'] for r in legacy if r['type_document']}

    niveau3 = fetchall("""
        SELECT DISTINCT d.type_document
        FROM documents d
        JOIN document_locataires dl ON dl.id_document = d.id_document
        WHERE dl.id_locataire = ?
          AND COALESCE(d.archive, 0) = 0
          AND (d.statut IS NULL OR d.statut != 'Archivé')
    """, (id_locataire,))
    types_niveau3 = {r['type_document'] for r in niveau3 if r['type_document']}

    return types_legacy | types_niveau3

def get_documents_manquants_locataires(id_societe=None) -> list:
    """Documentation retirée de la version publique."""
    if id_societe:
        locataires = fetchall("""
            SELECT l.id_locataire, l.identite_complete, l.garant_nom,
                   b.id_bien, b.adresse_complete
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            WHERE l.statut_locataire = 'Actif' AND b.id_societe = ?
        """, (id_societe,))
    else:
        locataires = fetchall("""
            SELECT l.id_locataire, l.identite_complete, l.garant_nom,
                   b.id_bien, b.adresse_complete
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            WHERE l.statut_locataire = 'Actif'
        """)

    manquants = []

    for loc in locataires:
        id_loc = loc['id_locataire']

        types_presents = _types_presents_locataire(id_loc)

        def couvert_par_alias(label_legacy):
            aliases = _MAPPING_TYPES_DOC_LOCATAIRES.get(label_legacy, [])
            if label_legacy in types_presents:
                return True
            return any(a in types_presents for a in aliases)

        def manque(nom_doc, raison):
            if not couvert_par_alias(nom_doc):
                manquants.append({
                    'id_locataire':     id_loc,
                    'identite':         loc['identite_complete'],
                    'identite_complete': loc['identite_complete'],
                    'id_bien':          loc['id_bien'],
                    'adresse_complete': loc['adresse_complete'],
                    'document_manquant': nom_doc,
                    'raison':           raison,
                })

        manque(
            'Contrat de bail',
            'Obligatoire pour tout locataire actif',
        )

        manque(
            'État des lieux entrée',
            'Obligatoire pour tout locataire actif',
        )

        manque(
            'Attestation assurance MRH',
            'Obligatoire pour tout locataire actif',
        )

        if (loc['garant_nom'] or '').strip():
            manque(
                'Acte de cautionnement (garant)',
                f'Locataire a un garant ({loc["garant_nom"]})',
            )

        manque(
            'Notice information locataire (décret 2015-587)',
            "Obligatoire pour un bail d'habitation signé depuis le 1er août 2015 (arrêté du 29 mai 2015)",
        )

    return manquants

DUREE_VALIDITE_DOCS = {
    'DPE (Diagnostic de Performance Énergétique)':            10,
    'Diagnostic amiante (DTA — avant 1997)':                  None,
    'Diagnostic plomb (CREP — avant 1949)':                   None,
    'Diagnostic électricité (installation > 15 ans)':         6,
    'Diagnostic gaz (installation > 15 ans)':                 6,
    'État des risques et pollutions (ERP)':                   0.5,
    'Mesurage loi Boutin (surface habitable)':                None,
    'Diagnostic termites':                                    0.5,
    'Assainissement non collectif (SPANC)':                   3,
    'Attestation assurance MRH':                              1,
    'Assurance PNO (Propriétaire Non Occupant)':              1,
}

def calculer_date_expiration(type_document: str, date_emission: str) -> str:
    """Documentation retirée de la version publique."""
    if not type_document or not (date_emission or '').strip():
        return ''

    duree = DUREE_VALIDITE_DOCS.get(type_document)
    if duree is None:
        return ''

    try:
        from datetime import date as _date
        from dateutil.relativedelta import relativedelta  # type: ignore

        emission = _date.fromisoformat(date_emission.strip())

        mois_total = round(duree * 12)
        expiration = emission + relativedelta(months=mois_total)
        return expiration.isoformat()

    except (ValueError, ImportError):

        try:
            from datetime import date as _date, timedelta
            emission = _date.fromisoformat(date_emission.strip())
            jours = round(duree * 365.25)
            return (emission + timedelta(days=jours)).isoformat()
        except (ValueError, TypeError):
            return ''

def calculer_score_sante(id_societe=None, id_bien=None) -> dict:
    """Documentation retirée de la version publique."""
    score = 100
    anomalies = []

    locataires_bien = set()
    regularisations_bien = set()
    if id_bien:
        locataires_bien = {r['id_locataire'] for r in fetchall(
            'SELECT id_locataire FROM locataires WHERE id_bien_affecte=?', (id_bien,))}
        regularisations_bien = {r['id_reg'] for r in fetchall(
            '''SELECT rc.id_reg FROM regularisations_charges rc
               JOIN locataires l ON l.id_locataire=rc.id_locataire
               WHERE l.id_bien_affecte=?''', (id_bien,))}

    def _dans_bien(lignes):
        if not id_bien:
            return lignes
        return [r for r in lignes if (
            r.get('id_bien') == id_bien
            or r.get('id_locataire') in locataires_bien
            or (r.get('type_entite') == 'bien' and r.get('id_entite') == id_bien)
            or (r.get('type_entite') == 'locataire' and r.get('id_entite') in locataires_bien)
            or (r.get('type_entite') == 'regularisation' and r.get('id_entite') in regularisations_bien))]

    def _ajouter(type_anom, count, penalite_unit, detail=''):
        nonlocal score
        if count <= 0:
            return
        total_pen = count * penalite_unit
        score -= total_pen
        anomalies.append({
            'type':            type_anom,
            'count':           count,
            'penalite_totale': total_pen,
            'detail':          detail,
        })

    docs_biens = _dans_bien(get_documents_manquants_biens(id_societe=id_societe))
    _ajouter('Documents manquants (biens)', len(docs_biens), 3,
             f"{len(docs_biens)} diagnostic(s)/document(s) absent(s)")

    docs_locs = _dans_bien(get_documents_manquants_locataires(id_societe=id_societe))
    _ajouter('Documents manquants (locataires)', len(docs_locs), 3,
             f"{len(docs_locs)} document(s) locataire absent(s)")

    docs_exp = get_documents_expirants(jours=0)
    if id_societe or id_bien:
        ids_documents_perimetre = {r['id_document'] for r in fetchall('''
            SELECT DISTINCT id_document FROM (
                SELECT d.id_document, b.id_bien, b.id_societe
                FROM documents d JOIN biens b ON b.id_bien=d.id_entite
                WHERE d.type_entite IN ('bien','regularisation')
                UNION
                SELECT d.id_document, b.id_bien, b.id_societe
                FROM documents d JOIN locataires l ON l.id_locataire=d.id_entite
                JOIN biens b ON b.id_bien=l.id_bien_affecte
                WHERE d.type_entite='locataire'
                UNION
                SELECT db.id_document, b.id_bien, b.id_societe
                FROM document_biens db JOIN biens b ON b.id_bien=db.id_bien
                UNION
                SELECT dl.id_document, b.id_bien, b.id_societe
                FROM document_locataires dl
                JOIN locataires l ON l.id_locataire=dl.id_locataire
                JOIN biens b ON b.id_bien=l.id_bien_affecte
            ) WHERE (? IS NULL OR id_societe=?) AND (? IS NULL OR id_bien=?)
        ''', (id_societe or None, id_societe or None, id_bien or None, id_bien or None))}
        docs_exp = [r for r in docs_exp if r['id_document'] in ids_documents_perimetre]
    expires  = [d for d in docs_exp if (d.get('jours_restants') or 0) < 0]
    _ajouter('Documents expirés', len(expires), 2,
             f"{len(expires)} document(s) expiré(s)")

    alertes_irl = _dans_bien(get_alertes_irl(jours_horizon=0, id_societe=id_societe))
    nb_forclus  = sum(1 for a in alertes_irl if a.get('revision_forclose'))
    nb_retard   = sum(1 for a in alertes_irl if a.get('revision_en_retard') and not a.get('revision_forclose'))
    _ajouter('Année sans révision IRL', nb_forclus, 5,
             f"{nb_forclus} locataire(s) avec au moins une année sans révision enregistrée")
    _ajouter('Révision IRL en retard', nb_retard, 2,
             f"{nb_retard} révision(s) à effectuer d'urgence")

    dg_delai    = _dans_bien(get_alertes_dg_delai(jours_horizon=0, id_societe=id_societe))
    dg_depasses = [a for a in dg_delai if a.get('depasse')]
    _ajouter('DG hors délai légal', len(dg_depasses), 5,
             f"{len(dg_depasses)} restitution(s) DG en retard")

    dg_manq = _dans_bien(get_alertes_dg_manquantes(id_societe=id_societe))
    _ajouter('Locataires sortis sans fiche DG', len(dg_manq), 4,
             f"{len(dg_manq)} locataire(s) sorti(s) sans fiche de restitution")

    dpe_alertes = _dans_bien(get_alertes_dpe(id_societe=id_societe))
    biens_fg_loues = {
        a['id_bien'] for a in dpe_alertes
        if a.get('dpe_classe') in ('F', 'G') and a.get('id_locataire')
    }
    _ajouter('DPE classe F ou G sur bien loué', len(biens_fg_loues), 5,
             f"{len(biens_fg_loues)} bien(s) loué(s) en passoire thermique")

    from db.ventilation_loyers import sommes_dues_locataire
    nb_impayes = 0
    with get_db_context() as conn:
        locataires_filtres = conn.execute("""
            SELECT l.id_locataire
            FROM locataires l
            JOIN biens b ON l.id_bien_affecte = b.id_bien
            WHERE COALESCE(b.gestion_deleguee, 0) = 0
              AND (? IS NULL OR b.id_societe = ?)
              AND (? IS NULL OR b.id_bien = ?)
        """, (id_societe or None, id_societe or None, id_bien or None, id_bien or None)).fetchall()
        for loc in locataires_filtres:
            sommes = sommes_dues_locataire(loc['id_locataire'], conn=conn)
            if sommes is not None and (sommes['nb_mois'] > 0 or sommes['arriere_ouverture'] > 0):
                nb_impayes += 1
    _ajouter('Impayés > 1 mois', nb_impayes, 3,
             f"{nb_impayes} locataire(s) avec impayés anciens")

    score = max(0, score)
    if score >= 90:
        grade = 'A'
    elif score >= 75:
        grade = 'B'
    elif score >= 60:
        grade = 'C'
    elif score >= 40:
        grade = 'D'
    else:
        grade = 'E'

    return {
        'score':             score,
        'grade':             grade,
        'anomalies':         anomalies,
        'nb_total_anomalies': sum(a['count'] for a in anomalies),
    }

def get_documents_manquants_societes():
    """Documentation retirée de la version publique."""
    societes = fetchall("SELECT * FROM societes ORDER BY nom_societe")
    aujourd_hui = date.today()
    manquants   = []

    for soc in societes:
        soc = dict(soc)
        id_soc = soc['id_societe']

        docs_rows = fetchall(
            """SELECT type_document, date_emission, date_expiration, statut
               FROM documents
               WHERE type_entite='societe' AND id_entite=? AND COALESCE(archive, 0) = 0 AND statut != 'Archivé'""",
            (id_soc,)
        )

        docs_par_type = {}
        for d in docs_rows:
            d = dict(d)
            docs_par_type.setdefault(d['type_document'], []).append(d)

        def manque(nom_doc, raison, urgence='important'):
            if nom_doc not in docs_par_type:
                manquants.append({
                    'id_societe':       id_soc,
                    'nom_societe':      soc['nom_societe'],
                    'forme_juridique':  soc.get('forme_juridique', ''),
                    'document_manquant': nom_doc,
                    'raison':           raison,
                    'urgence':          urgence,
                })

        def kbis_expire():
            """Documentation retirée de la version publique."""
            docs = docs_par_type.get('K-bis (extrait RCS)', [])
            if not docs:
                return True
            for d in docs:
                em = (d.get('date_emission') or '').strip()
                if em:
                    try:
                        em_date = date.fromisoformat(em)
                        mois = (aujourd_hui.year - em_date.year) * 12 + (aujourd_hui.month - em_date.month)
                        if mois <= 3:
                            return False
                    except ValueError:
                        pass
            return True

        def ago_recente():
            """Documentation retirée de la version publique."""
            docs = docs_par_type.get('PV Assemblée Générale Ordinaire (AGO)', [])
            for d in docs:
                em = (d.get('date_emission') or '').strip()
                if em:
                    try:
                        em_date = date.fromisoformat(em)
                        mois = (aujourd_hui.year - em_date.year) * 12 + (aujourd_hui.month - em_date.month)
                        if mois <= 13:
                            return True
                    except ValueError:
                        pass
            return False

        def comptes_recents():
            """Documentation retirée de la version publique."""
            docs = docs_par_type.get('Comptes annuels approuvés', [])
            for d in docs:
                em = (d.get('date_emission') or '').strip()
                if em:
                    try:
                        em_date = date.fromisoformat(em)
                        mois = (aujourd_hui.year - em_date.year) * 12 + (aujourd_hui.month - em_date.month)
                        if mois <= 18:
                            return True
                    except ValueError:
                        pass
            return False

        from db.fiscal.associes import entite_sans_statuts_ni_kbis
        entite_sans_societe = entite_sans_statuts_ni_kbis(soc.get('forme_juridique'))

        if not entite_sans_societe:
            manque('Statuts signés (version en vigueur)',
                   'Toujours obligatoire.', 'critique')

        if not entite_sans_societe and kbis_expire():
            manquants.append({
                'id_societe':       id_soc,
                'nom_societe':      soc['nom_societe'],
                'forme_juridique':  soc.get('forme_juridique', ''),
                'document_manquant': 'K-bis (extrait RCS)',
                'raison':           'Absent ou périmé (validité 3 mois).',
                'urgence':          'critique',
            })

        from db.fiscal.associes import (societe_tient_assemblees, renvoi_statuts_approbation,
                                        forme_a_renseigner, MESSAGE_FORME_A_RENSEIGNER)
        tient_assemblees = societe_tient_assemblees(soc.get('forme_juridique'))
        renvoi_statuts, delai_connu = renvoi_statuts_approbation(id_soc)
        urgence_approbation = 'important' if delai_connu else 'information'

        if forme_a_renseigner(soc.get('forme_juridique')):

            manquants.append({
                'id_societe':       id_soc,
                'nom_societe':      soc['nom_societe'],
                'forme_juridique':  soc.get('forme_juridique', ''),
                'document_manquant': 'Forme juridique à renseigner',
                'raison':           MESSAGE_FORME_A_RENSEIGNER + '.',
                'urgence':          'information',
            })

        if tient_assemblees and not ago_recente():
            manquants.append({
                'id_societe':       id_soc,
                'nom_societe':      soc['nom_societe'],
                'forme_juridique':  soc.get('forme_juridique', ''),
                'document_manquant': 'PV Assemblée Générale Ordinaire (AGO)',
                'raison':           f'Aucun PV AGO de moins de 13 mois trouvé — {renvoi_statuts}.',
                'urgence':          'important',
            })

        if tient_assemblees and not comptes_recents():
            manquants.append({
                'id_societe':       id_soc,
                'nom_societe':      soc['nom_societe'],
                'forme_juridique':  soc.get('forme_juridique', ''),
                'document_manquant': 'Comptes annuels approuvés',
                'raison':           f'Approbation des comptes — {renvoi_statuts}.',
                'urgence':          urgence_approbation,
            })

        manque('Convention de compte bancaire',
               'Le compte bancaire doit être séparé.', 'important')

        manque('Déclaration fiscale annuelle (2044/2031/2065)',
               'Au moins une déclaration par an est obligatoire.', 'important')

        if tient_assemblees:
            from db.formes_juridiques import SOCIETE_CIVILE, nature_fiscale_entite
            if nature_fiscale_entite(soc.get('forme_juridique')) == SOCIETE_CIVILE:
                raison_rapport = 'Obligatoire : rapport écrit annuel du gérant aux associés (C. civ. art. 1856).'
            else:
                raison_rapport = 'Rapport de gestion : obligation selon la forme et la taille de la société, à vérifier.'
            manque('Rapport de gestion annuel', raison_rapport, 'important')

        gerant_non_associe = fetchone(
            "SELECT id_associe FROM associes WHERE id_societe=? AND statut='Actif' "
            "AND qualite='Gérant non associé'",
            (id_soc,)
        )
        if gerant_non_associe:
            manque('Mandat de gérance',
                   'Obligatoire si le gérant n\'est pas l\'associé unique.', 'important')

    return manquants

def _calculer_conformite_encadrement(loyer_actuel, loyer_reference, loyer_reference_majore, complement_loyer=0):
    """Documentation retirée de la version publique."""
    ref_maj = loyer_reference_majore or 0
    if ref_maj <= 0:
        ref_maj = int(round(loyer_reference * 1.20))
    plafond     = ref_maj + (complement_loyer or 0)
    depassement = int(round(max(0, loyer_actuel - plafond)))
    conforme    = (depassement == 0)
    if conforme:
        message = (f"Loyer conforme : {loyer_actuel/100:.2f} EUR <= {plafond/100:.2f} EUR"
                   f" (ref. majore {ref_maj/100:.2f} EUR + compl. {(complement_loyer or 0)/100:.2f} EUR)")
    else:
        message = (f"DEPASSEMENT de {depassement/100:.2f} EUR - Loyer {loyer_actuel/100:.2f} EUR"
                   f" > plafond {plafond/100:.2f} EUR (ref. majore {ref_maj/100:.2f} EUR"
                   f" + compl. {(complement_loyer or 0)/100:.2f} EUR)."
                   f" Risque : action en diminution du loyer par le locataire, dans un délai d'un an à compter du jour où il a connu ou aurait dû connaître le dépassement (art. 140 loi ELAN).")
    return {
        'conforme':              conforme,
        'plafond':               plafond,
        'loyer_reference_majore': ref_maj,
        'depassement':           depassement,
        'message':               message,
    }

def verifier_encadrement_loyer(id_bien, locataire=None):
    """Documentation retirée de la version publique."""
    bien = get_bien(id_bien)
    if not bien:
        return None

    zt          = bool(bien.get('zone_tendue'))
    loyer_base_bien = float(bien.get('loyer_hc_base') or 0)
    loyer_base  = loyer_base_bien
    loyer_source = 'bien'
    if loyer_base <= 0 and locataire:
        loyer_locataire, _charges_locataire = get_montants_appel_locataire(locataire)
        if loyer_locataire > 0:
            loyer_base = float(loyer_locataire)
            loyer_source = 'locataire'
    loyer_ref   = float(bien.get('loyer_reference') or 0)
    loyer_ref_m = float(bien.get('loyer_reference_majore') or 0)
    complement  = float(bien.get('complement_loyer') or 0)

    from db.revision_irl import est_regime_commercial
    if not zt and est_regime_commercial(bien.get('regime_location')):
        return None
    if not zt or loyer_ref <= 0:
        return {
            'conforme': None, 'statut': 'reference_manquante' if zt else 'perimetre_non_etabli', 'loyer_hc_base': loyer_base,
            'loyer_hc_base_bien': loyer_base_bien, 'loyer_source': loyer_source,
            'loyer_reference': loyer_ref, 'loyer_reference_majore': loyer_ref_m,
            'complement_loyer': complement, 'loyer_max_legal': 0,
            'depassement': 0, 'zone_tendue': zt,
            'message': ("Non contrôlé : référence manquante." if zt else "Périmètre de l’encadrement local non établi par les données saisies."),
        }

    calc = _calculer_conformite_encadrement(loyer_base, loyer_ref, loyer_ref_m, complement)

    return {
        'conforme':              calc['conforme'],
        'statut':                'comparaison_favorable' if calc['conforme'] else 'depassement',
        'loyer_hc_base':         loyer_base,
        'loyer_hc_base_bien':    loyer_base_bien,
        'loyer_source':          loyer_source,
        'loyer_reference':       loyer_ref,
        'loyer_reference_majore': calc['loyer_reference_majore'],
        'complement_loyer':       complement,
        'loyer_max_legal':        calc['plafond'],
        'depassement':            calc['depassement'],
        'zone_tendue':            zt,
        'message':                calc['message'],
    }

def get_alertes_encadrement(id_societe=None):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        if id_societe:
            biens_zt = conn.execute("""
                SELECT id_bien, adresse_complete, loyer_hc_base, loyer_reference,
                       loyer_reference_majore, complement_loyer, zone_tendue
                FROM biens
                WHERE zone_tendue = 1 AND loyer_reference > 0 AND id_societe = ?
            """, (id_societe,)).fetchall()
        else:
            biens_zt = conn.execute("""
                SELECT id_bien, adresse_complete, loyer_hc_base, loyer_reference,
                       loyer_reference_majore, complement_loyer, zone_tendue
                FROM biens
                WHERE zone_tendue = 1 AND loyer_reference > 0
            """).fetchall()

    alertes = []
    for b in biens_zt:
        b      = dict(b)
        loyer  = float(b['loyer_hc_base'] or 0)

        calc = _calculer_conformite_encadrement(
            loyer, b['loyer_reference'], b['loyer_reference_majore'], b['complement_loyer']
        )
        if not calc['conforme']:
            alertes.append({
                'id_bien':               b['id_bien'],
                'adresse':               b['adresse_complete'],
                'loyer_hc_base':         loyer,
                'plafond':               calc['plafond'],
                'depassement':           calc['depassement'],
                'loyer_reference_majore': calc['loyer_reference_majore'],
                'complement_loyer':       float(b['complement_loyer'] or 0),
            })
    return alertes

def get_alertes_assurance_locataires(jours_horizon=60, id_societe=None):
    """Documentation retirée de la version publique."""
    import datetime as _dt
    with get_db_context() as conn:
        if id_societe:
            rows = conn.execute("""
                SELECT l.id_locataire, l.identite_complete, l.email_contact,
                       l.assurance_nom, l.assurance_numero_contrat,
                       l.assurance_date_debut, l.assurance_date_fin,
                       l.assurance_attestation_ok,
                       b.id_bien, b.adresse_complete
                FROM locataires l
                LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
                WHERE l.statut_locataire = 'Actif' AND b.id_societe = ?
                ORDER BY l.assurance_date_fin
            """, (id_societe,)).fetchall()
        else:
            rows = conn.execute("""
                SELECT l.id_locataire, l.identite_complete, l.email_contact,
                       l.assurance_nom, l.assurance_numero_contrat,
                       l.assurance_date_debut, l.assurance_date_fin,
                       l.assurance_attestation_ok,
                       b.id_bien, b.adresse_complete
                FROM locataires l
                LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
                WHERE l.statut_locataire = 'Actif'
                ORDER BY l.assurance_date_fin
            """).fetchall()

    alertes = []
    today = date.today()
    seuil = (today + _dt.timedelta(days=jours_horizon)).isoformat()

    for r in rows:
        r = dict(r)
        date_fin = r.get('assurance_date_fin', '')
        attestation_ok = bool(r.get('assurance_attestation_ok'))

        if not date_fin and not attestation_ok:
            r['alerte_type'] = 'manquante'
            r['message'] = "Aucune attestation d'assurance fournie"
            r['severite'] = 'danger'
            alertes.append(r)
        elif date_fin:
            try:
                d_fin = date.fromisoformat(date_fin)
                jours = (d_fin - today).days
                if jours < 0:
                    r['alerte_type'] = 'expiree'
                    r['message'] = f"Assurance expirée depuis {abs(jours)} jour(s)"
                    r['severite'] = 'danger'
                    r['jours_restants'] = jours
                    alertes.append(r)
                elif jours <= jours_horizon:
                    r['alerte_type'] = 'bientot_expiree'
                    r['message'] = f"Assurance expire dans {jours} jour(s)"
                    r['severite'] = 'warning'
                    r['jours_restants'] = jours
                    alertes.append(r)
            except (ValueError, TypeError):
                pass

    return alertes

def get_alertes_attestation_assurance(id_societe=None):
    """Documentation retirée de la version publique."""
    today = date.today()
    if id_societe:
        rows = fetchall("""
            SELECT l.id_locataire, l.identite_complete,
                   l.date_attestation_assurance
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            WHERE l.statut_locataire = 'Actif'
              AND b.id_societe = ?
        """, (id_societe,))
    else:
        rows = fetchall("""
            SELECT l.id_locataire, l.identite_complete,
                   l.date_attestation_assurance
            FROM locataires l
            WHERE l.statut_locataire = 'Actif'
        """)

    alertes = []
    for r in rows:
        id_loc = r['id_locataire']
        identite = r['identite_complete'] or id_loc
        date_attest = (r['date_attestation_assurance'] or '').strip()
        lien = f"/locataires/{id_loc}/modifier"

        if not date_attest:

            alertes.append({
                'id_locataire':      id_loc,
                'identite_complete': identite,
                'severite':          'critique',
                'message': f"Assurance habitation : attestation manquante pour {identite}",
                'date_attestation':  '',
                'lien':              lien,
            })
        else:
            try:
                d_attest = date.fromisoformat(date_attest[:10])
                delta_months = (today.year - d_attest.year) * 12 + (today.month - d_attest.month)
                if delta_months > 12:

                    date_fr = d_attest.strftime('%d/%m/%Y')
                    alertes.append({
                        'id_locataire':      id_loc,
                        'identite_complete': identite,
                        'severite':          'avertissement',
                        'message': (
                            f"Assurance habitation : attestation expirée pour {identite}"
                            f" (dernière attestation : {date_fr})"
                        ),
                        'date_attestation':  date_attest,
                        'lien':              lien,
                    })
            except (ValueError, TypeError):

                alertes.append({
                    'id_locataire':      id_loc,
                    'identite_complete': identite,
                    'severite':          'critique',
                    'message': f"Assurance habitation : attestation manquante pour {identite}",
                    'date_attestation':  '',
                    'lien':              lien,
                })

    return alertes

def get_alertes_garant_sans_acte(id_societe=None):
    """Documentation retirée de la version publique."""
    if id_societe:
        rows = fetchall("""
            SELECT l.id_locataire, l.identite_complete, l.garant_nom
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            WHERE l.statut_locataire = 'Actif'
              AND COALESCE(l.archive, 0) = 0
              AND l.garant_nom != ''
              AND (l.garant_acte_type = '' OR l.garant_acte_date = '')
              AND b.id_societe = ?
        """, (id_societe,))
    else:
        rows = fetchall("""
            SELECT l.id_locataire, l.identite_complete, l.garant_nom
            FROM locataires l
            WHERE l.statut_locataire = 'Actif'
              AND COALESCE(l.archive, 0) = 0
              AND l.garant_nom != ''
              AND (l.garant_acte_type = '' OR l.garant_acte_date = '')
        """)

    alertes = []
    for r in rows:
        identite = r['identite_complete'] or r['id_locataire']
        alertes.append({
            'id_locataire':      r['id_locataire'],
            'identite_complete': identite,
            'garant_nom':        r['garant_nom'],
            'severite':          'info',
            'message': (f"Garant {r['garant_nom']} sans acte de caution tracé "
                        f"pour {identite} (type/date manquants)"),
            'lien':              f"/locataires/{r['id_locataire']}/modifier",
        })
    return alertes

def get_alertes_gli(jours_horizon=60, id_societe=None):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        if id_societe:
            rows = conn.execute("""
                SELECT id_bien, adresse_complete, gli_assureur, gli_numero_contrat,
                       gli_date_echeance, gli_prime_annuelle
                FROM biens
                WHERE gli_active = 1 AND gli_date_echeance != '' AND id_societe = ?
            """, (id_societe,)).fetchall()
        else:
            rows = conn.execute("""
                SELECT id_bien, adresse_complete, gli_assureur, gli_numero_contrat,
                       gli_date_echeance, gli_prime_annuelle
                FROM biens
                WHERE gli_active = 1 AND gli_date_echeance != ''
            """).fetchall()

    alertes = []
    today = date.today()
    for r in rows:
        r = dict(r)
        try:
            d_ech = date.fromisoformat(r['gli_date_echeance'])
            jours = (d_ech - today).days
            if jours < 0:
                r['alerte_type'] = 'expiree'
                r['message'] = f"GLI expirée depuis {abs(jours)} jour(s)"
                r['severite'] = 'danger'
                r['jours_restants'] = jours
                alertes.append(r)
            elif jours <= jours_horizon:
                r['alerte_type'] = 'bientot_expiree'
                r['message'] = f"GLI expire dans {jours} jour(s)"
                r['severite'] = 'warning'
                r['jours_restants'] = jours
                alertes.append(r)
        except (ValueError, TypeError):
            pass
    return alertes

def get_alertes_baux_dashboard(jours=90, id_societe=None, pour_envoi=False):
    """Documentation retirée de la version publique."""
    pour_envoi = 1 if pour_envoi else 0
    if id_societe:
        return fetchall("""
            SELECT l.id_locataire, l.identite_complete, l.date_expiration_bail,
                   b.adresse_complete,
                   CAST((julianday(l.date_expiration_bail) - julianday('now')) AS INTEGER) AS jours
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
            WHERE l.statut_locataire='Actif'
              AND l.date_expiration_bail != ''
              AND (? = 0 OR l.desactiver_alerte_email = 0)
              AND l.date_expiration_bail >= date('now')
              AND l.date_expiration_bail <= date('now', '+' || ? || ' days')
              AND l.archive = 0
              AND b.id_societe = ?
            ORDER BY l.date_expiration_bail
        """, (pour_envoi, jours, id_societe))
    return fetchall("""
        SELECT l.id_locataire, l.identite_complete, l.date_expiration_bail,
               b.adresse_complete,
               CAST((julianday(l.date_expiration_bail) - julianday('now')) AS INTEGER) AS jours
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
        WHERE l.statut_locataire='Actif'
          AND l.date_expiration_bail != ''
          AND (? = 0 OR l.desactiver_alerte_email = 0)
          AND l.date_expiration_bail >= date('now')
          AND l.date_expiration_bail <= date('now', '+' || ? || ' days')
          AND l.archive = 0
        ORDER BY l.date_expiration_bail
    """, (pour_envoi, jours))

def get_alertes_preavis_bailleur(jours_horizon: int = 30, id_societe=None) -> list:
    """Documentation retirée de la version publique."""
    if id_societe:
        rows = fetchall("""
            SELECT l.id_locataire, l.identite_complete, l.id_bien_affecte,
                   l.date_expiration_bail,
                   b.adresse_complete, b.regime_location
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            WHERE l.statut_locataire = 'Actif'
              AND l.date_expiration_bail IS NOT NULL
              AND l.date_expiration_bail != ''
              AND l.archive = 0
              AND b.id_societe = ?
        """, (id_societe,))
    else:
        rows = fetchall("""
            SELECT l.id_locataire, l.identite_complete, l.id_bien_affecte,
                   l.date_expiration_bail,
                   b.adresse_complete, b.regime_location
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            WHERE l.statut_locataire = 'Actif'
              AND l.date_expiration_bail IS NOT NULL
              AND l.date_expiration_bail != ''
              AND l.archive = 0
        """)

    today = date.today()
    resultats = []
    for r in rows:
        try:
            d_exp = date.fromisoformat(r['date_expiration_bail'])
        except (ValueError, TypeError):

            continue

        if today >= d_exp:
            continue

        regime = (r['regime_location'] or '').strip()

        if regime in ('Meublé', 'Meuble'):
            delai_preavis = 90
        else:
            delai_preavis = 180

        d_limite = d_exp - timedelta(days=delai_preavis)
        jours_restants = (d_limite - today).days

        if 0 <= jours_restants <= jours_horizon:
            severite = 'attention'
        elif jours_restants < 0:

            severite = 'info'
        else:

            continue

        resultats.append({
            'id_locataire': r['id_locataire'] or '',
            'identite_complete': r['identite_complete'] or '',
            'id_bien_affecte': r['id_bien_affecte'] or '',
            'adresse_complete': r['adresse_complete'] or '',
            'regime_location': regime,
            'date_expiration_bail': r['date_expiration_bail'],
            'delai_preavis_jours': delai_preavis,
            'date_limite_preavis': d_limite.isoformat(),
            'jours_restants': jours_restants,
            'severite': severite,
        })

    resultats.sort(key=lambda a: a['jours_restants'])
    return resultats

def get_alertes_dg_non_restituees(id_societe=None):
    """Documentation retirée de la version publique."""
    if id_societe:
        return fetchall("""
            SELECT l.id_locataire, l.identite_complete, l.depot_garantie,
                   b.adresse_complete, l.date_expiration_bail
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
            LEFT JOIN restitutions_dg r ON r.id_locataire=l.id_locataire
                AND r.rowid = (SELECT MAX(d.rowid) FROM restitutions_dg d WHERE d.id_locataire = l.id_locataire)
            WHERE l.statut_locataire='Sorti'
              AND l.depot_garantie > 0
              AND (r.id_restitution IS NULL OR r.statut != 'Restitué')
              AND (l.date_expiration_bail = '' OR l.date_expiration_bail <= date('now'))
              AND l.archive = 0
              AND b.id_societe = ?
            ORDER BY l.date_expiration_bail
        """, (id_societe,))
    return fetchall("""
        SELECT l.id_locataire, l.identite_complete, l.depot_garantie,
               b.adresse_complete, l.date_expiration_bail
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
        LEFT JOIN restitutions_dg r ON r.id_locataire=l.id_locataire
            AND r.rowid = (SELECT MAX(d.rowid) FROM restitutions_dg d WHERE d.id_locataire = l.id_locataire)
        WHERE l.statut_locataire='Sorti'
          AND l.depot_garantie > 0
          AND (r.id_restitution IS NULL OR r.statut != 'Restitué')
          AND (l.date_expiration_bail = '' OR l.date_expiration_bail <= date('now'))
          AND l.archive = 0
        ORDER BY l.date_expiration_bail
    """)

def get_alertes_travaux_en_cours(id_societe=None):
    """Documentation retirée de la version publique."""
    if id_societe:
        return fetchall("""
            SELECT t.id_travaux, t.description, t.date_fin, b.adresse_complete,
                   t.montant_ttc, t.statut
            FROM travaux t
            LEFT JOIN biens b ON t.id_bien=b.id_bien
            WHERE t.statut = 'En cours'
              AND t.archive = 0
              AND b.id_societe = ?
            ORDER BY t.date_fin
        """, (id_societe,))
    return fetchall("""
        SELECT t.id_travaux, t.description, t.date_fin, b.adresse_complete,
               t.montant_ttc, t.statut
        FROM travaux t
        LEFT JOIN biens b ON t.id_bien=b.id_bien
        WHERE t.statut = 'En cours'
          AND t.archive = 0
        ORDER BY t.date_fin
    """)

def get_alertes_decompte_charges():
    """Documentation retirée de la version publique."""
    alertes = []

    rows = fetchall("""
        SELECT rc.*, l.identite_complete, b.id_bien, b.adresse_complete
        FROM regularisations_charges rc
        LEFT JOIN locataires l ON rc.id_locataire = l.id_locataire
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        WHERE rc.date_reg != ''
        AND (rc.date_envoi_decompte IS NULL OR rc.date_envoi_decompte = '')
        AND (rc.archive = 0 OR rc.archive IS NULL)
        AND rc.statut != 'Régularisé'
    """)
    for r in rows:
        alertes.append({
            'type': 'decompte_manquant',
            'id_reg': r['id_reg'],
            'id_locataire': r['id_locataire'],
            'id_bien': r.get('id_bien', ''),
            'locataire': r['identite_complete'],
            'bien': r.get('adresse_complete', ''),
            'annee': r['annee'],
            'message': f"Décompte de charges non envoyé pour {r['identite_complete']} "
                       f"(année {r['annee']}) — obligation Art. 23 loi 89-462"
        })

    rows2 = fetchall("""
        SELECT rc.*, l.identite_complete, b.id_bien, b.adresse_complete
        FROM regularisations_charges rc
        LEFT JOIN locataires l ON rc.id_locataire = l.id_locataire
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        WHERE rc.date_reg != '' AND rc.date_envoi_decompte != ''
        AND (rc.archive = 0 OR rc.archive IS NULL)
    """)
    from datetime import datetime as _dt
    for r in rows2:
        try:
            d_envoi = _dt.strptime(r['date_envoi_decompte'], '%Y-%m-%d').date()
            d_reg   = _dt.strptime(r['date_reg'], '%Y-%m-%d').date()
            delta   = (d_reg - d_envoi).days
            if delai_decompte_respecte(r['date_envoi_decompte'], r['date_reg']) == 0:
                alertes.append({
                    'type': 'delai_insuffisant',
                    'id_reg': r['id_reg'],
                    'id_locataire': r['id_locataire'],
                    'id_bien': r.get('id_bien', ''),
                    'locataire': r['identite_complete'],
                    'bien': r.get('adresse_complete', ''),
                    'annee': r['annee'],
                    'delta_jours': delta,
                    'message': f"Délai insuffisant ({delta}j) entre envoi du décompte et "
                               f"régularisation pour {r['identite_complete']} (année {r['annee']}) — "
                               f"minimum requis : un mois calendaire (Art. 23)"
                })
        except (ValueError, TypeError):
            pass

    return alertes

def calculer_completude_locataire(loc_dict):
    """Documentation retirée de la version publique."""
    champs = []

    champs.append(('Identité complète',
                   bool((loc_dict.get('identite_complete') or '').strip())))
    champs.append(('Email de contact',
                   bool((loc_dict.get('email_contact') or '').strip())))
    champs.append(('Téléphone',
                   bool((loc_dict.get('telephone') or '').strip())))

    champs.append(('Bien affecté',
                   bool((loc_dict.get('id_bien_affecte') or '').strip())))

    champs.append(('Date entrée bail',
                   bool((loc_dict.get('date_entree_bail') or '').strip())))
    champs.append(('Date expiration bail',
                   bool((loc_dict.get('date_expiration_bail') or '').strip())))
    champs.append(('Trimestre IRL de référence',
                   bool((loc_dict.get('trimestre_irl_ref') or '').strip())))
    champs.append(('Loyer HC bail',
                   (loc_dict.get('loyer_hc_bail') or 0) > 0))
    champs.append(('Charges bail',
                   (loc_dict.get('charges_bail') or 0) > 0))
    champs.append(('Dépôt de garantie',
                   (loc_dict.get('depot_garantie') or 0) > 0))

    champs.append(('Garant — Nom',
                   bool((loc_dict.get('garant_nom') or '').strip())))

    nb_total   = len(champs)
    nb_remplis = sum(1 for _, ok in champs if ok)
    manquants  = [label for label, ok in champs if not ok]
    score      = round(nb_remplis / nb_total * 100) if nb_total else 0

    if score >= 80:
        niveau = 'vert'
    elif score >= 50:
        niveau = 'jaune'
    else:
        niveau = 'rouge'

    return {
        'score':            score,
        'niveau':           niveau,
        'champs_manquants': manquants,
        'nb_remplis':       nb_remplis,
        'nb_total':         nb_total,
    }

def calculer_completude_avec_documents(id_locataire, loc_dict):
    """Documentation retirée de la version publique."""
    base = calculer_completude_locataire(loc_dict)

    docs = get_documents_locataire(id_locataire)
    categories_presentes = {d['categorie'] for d in docs}

    docs_attendus = [
        ("Document d'identification", 'identification'),
        ('Bail signé (document)',      'bail'),
        ("Attestation d'assurance",   'assurance'),
    ]

    for label, cat in docs_attendus:
        base['nb_total'] += 1
        if cat in categories_presentes:
            base['nb_remplis'] += 1
        else:
            base['champs_manquants'].append(label)

    base['score'] = round(base['nb_remplis'] / base['nb_total'] * 100) if base['nb_total'] else 0

    if base['score'] >= 80:
        base['niveau'] = 'vert'
    elif base['score'] >= 50:
        base['niveau'] = 'jaune'
    else:
        base['niveau'] = 'rouge'

    return base

def get_alertes_indice_revision_commercial(id_societe=None) -> list:
    """Documentation retirée de la version publique."""
    if id_societe:
        rows = fetchall("""
            SELECT ba.id_bail, ba.indice_revision_applicable,
                   l.id_locataire, l.identite_complete,
                   b.id_bien, b.adresse_complete
            FROM baux ba
            JOIN locataires l ON ba.id_locataire = l.id_locataire
            JOIN biens b ON l.id_bien_affecte = b.id_bien
            WHERE b.usage_bien = 'commercial'
              AND (ba.indice_revision_applicable IS NULL
                   OR ba.indice_revision_applicable = ''
                   OR ba.indice_revision_applicable = 'IRL')
              AND b.id_societe = ?
              AND l.statut_locataire = 'Actif' AND NOT (LOWER(TRIM(b.regime_location)) IN ('précaire', 'precaire') AND COALESCE(l.periodicite_revision, '') = '')
        """, (id_societe,))
    else:
        rows = fetchall("""
            SELECT ba.id_bail, ba.indice_revision_applicable,
                   l.id_locataire, l.identite_complete,
                   b.id_bien, b.adresse_complete
            FROM baux ba
            JOIN locataires l ON ba.id_locataire = l.id_locataire
            JOIN biens b ON l.id_bien_affecte = b.id_bien
            WHERE b.usage_bien = 'commercial'
              AND (ba.indice_revision_applicable IS NULL
                   OR ba.indice_revision_applicable = ''
                   OR ba.indice_revision_applicable = 'IRL')
              AND l.statut_locataire = 'Actif' AND NOT (LOWER(TRIM(b.regime_location)) IN ('précaire', 'precaire') AND COALESCE(l.periodicite_revision, '') = '')
        """)

    alertes = []
    for r in rows:
        indice_actuel = r['indice_revision_applicable'] or '(non défini)'
        alertes.append({
            'id_bail':           r['id_bail'],
            'id_locataire':      r['id_locataire'],
            'identite_complete': r['identite_complete'] or '',
            'id_bien':           r['id_bien'],
            'adresse_complete':  r['adresse_complete'] or '',
            'indice_applicable': indice_actuel,
            'message':           (
                "Bail commercial avec l'IRL, qui ne convient pas : choisissez l'indice écrit au bail (ILC, ILAT ou ICC)."
                if indice_actuel == 'IRL' else
                "Bail commercial sans indice : s'il a une clause d'indexation, choisissez l'indice qu'elle nomme "
                "(ILC, ILAT ou ICC) ; sinon, rien à faire."),
        })
    return alertes

DERNIER_EXERCICE_CA12 = 2026

ECHEANCES_CA12_REFERENTIEL = {2026: '2027-05-04'}

_ANNEE_CLASSEMENT_SANS_LIMITE = 9999

def _fenetre_annees_ca12(annee_exercice) -> tuple:
    """Documentation retirée de la version publique."""
    if annee_exercice >= DERNIER_EXERCICE_CA12:
        return annee_exercice, _ANNEE_CLASSEMENT_SANS_LIMITE
    return annee_exercice, annee_exercice + 1

def get_alertes_echeance_tva(id_societe=None, aujourd_hui=None) -> list:
    """Documentation retirée de la version publique."""
    from datetime import date as _date
    from db.tva_periodicite import periodicite_tva
    today = aujourd_hui or _date.today()

    annee_exercice = min(today.year - 1, DERNIER_EXERCICE_CA12)

    date_echeance = ECHEANCES_CA12_REFERENTIEL.get(annee_exercice, '')

    if id_societe:
        societes = fetchall("""
            SELECT id_societe, nom_societe, assujetti_tva
            FROM societes
            WHERE assujetti_tva = 1 AND id_societe = ?
        """, (id_societe,))
    else:
        societes = fetchall("""
            SELECT id_societe, nom_societe, assujetti_tva
            FROM societes
            WHERE assujetti_tva = 1
        """)

    alertes = []
    for soc in societes:
        id_soc = soc['id_societe']
        periodicite = periodicite_tva(id_soc)
        if periodicite is None:
            alertes.append({
                'id_societe':    id_soc,
                'nom_societe':   soc['nom_societe'] or '',
                'message':       f"Périodicité de la TVA à renseigner "
                                 f"({soc['nom_societe'] or id_soc})",
                'date_echeance': '',
                'jours_restants': None,
                'type':          'periodicite_a_renseigner',
                'severite':      'info',
            })
            continue
        if periodicite != 'annuelle':
            continue

        annee_min, annee_max = _fenetre_annees_ca12(annee_exercice)
        rows_legacy = fetchall("""
            SELECT COUNT(*) AS nb
            FROM documents
            WHERE type_entite = 'societe'
              AND id_entite = ?
              AND type_document IN ('declaration_tva', 'identifiant_declaration_tva')
              AND annee_document BETWEEN ? AND ?
              AND COALESCE(archive, 0) = 0
              AND (statut IS NULL OR statut != 'Archivé')
        """, (id_soc, annee_min, annee_max))
        nb_legacy = rows_legacy[0]['nb'] if rows_legacy else 0

        rows_n3 = fetchall("""
            SELECT COUNT(DISTINCT d.id_document) AS nb
            FROM documents d
            JOIN document_biens db ON db.id_document = d.id_document
            JOIN biens b ON b.id_bien = db.id_bien
            WHERE b.id_societe = ?
              AND d.type_document = 'declaration_tva'
              AND d.annee_document BETWEEN ? AND ?
              AND COALESCE(d.archive, 0) = 0
              AND (d.statut IS NULL OR d.statut != 'Archivé')
        """, (id_soc, annee_min, annee_max))
        nb_n3 = rows_n3[0]['nb'] if rows_n3 else 0

        if nb_legacy + nb_n3 > 0:
            continue

        jours_jusqu_echeance = (
            _date.fromisoformat(date_echeance) - today
        ).days if date_echeance else None
        alertes.append({
            'id_societe':    id_soc,
            'nom_societe':   soc['nom_societe'] or '',
            'message':       f"Entité assujettie à la TVA sans déclaration CA12 "
                             f"pour l'exercice {annee_exercice} — "
                             f"échéance {_date.fromisoformat(date_echeance).strftime('%d/%m/%Y') if date_echeance else 'date à confirmer'}",
            'date_echeance': date_echeance,
            'jours_restants': jours_jusqu_echeance,
            'type':          'ca12',

            'severite':      None if date_echeance else 'avertissement',
        })
    return alertes

TYPE_ALERTE_ASSUJETTISSEMENT_TVA = 'assujettissement_a_verifier'

def get_alertes_assujettissement_tva(id_societe=None) -> list:
    """Documentation retirée de la version publique."""
    from db.tva_periodicite import redevable_au_referentiel
    if id_societe:
        candidates = fetchall("SELECT id_societe, nom_societe FROM societes WHERE COALESCE(assujetti_tva, 0) = 0 "
                              "AND id_societe = ? ORDER BY id_societe", (id_societe,))
    else:
        candidates = fetchall("SELECT id_societe, nom_societe FROM societes WHERE COALESCE(assujetti_tva, 0) = 0 "
                              "ORDER BY id_societe")
    societes = [s for s in candidates if redevable_au_referentiel(s['id_societe'])]
    return [{
        'id_societe':     s['id_societe'],
        'nom_societe':    s['nom_societe'] or '',
        'message':        "Assujettissement à la TVA à vérifier : le référentiel dit cette société redevable de la TVA, "
                          "la case de la fiche n'est pas cochée.",
        'date_echeance':  '',
        'jours_restants': None,
        'type':           TYPE_ALERTE_ASSUJETTISSEMENT_TVA,
        'severite':       'avertissement',
    } for s in societes]

def calculer_completude_bien(id_bien: str) -> dict:
    """Documentation retirée de la version publique."""
    from datetime import date as _date

    bien = fetchone("""
        SELECT id_bien, adresse_complete, annee_construction, regime_location,
               usage_bien, statut_bien
        FROM biens
        WHERE id_bien = ?
    """, (id_bien,))
    if not bien:
        return {
            'pourcentage':         100,
            'niveau':              'vert',
            'documents_presents':  0,
            'documents_attendus':  0,
            'liste_presents':      [],
            'liste_manquants':     [],
            'manquants_detail':    [],
        }

    annee = bien['annee_construction'] or 0
    regime = (bien['regime_location'] or '').strip()
    usage = (bien['usage_bien'] or 'habitation_nu').strip()
    annee_courante = _date.today().year
    annee_limite_installs = annee_courante - 15

    types_presents = _types_presents_bien(id_bien)

    obligations = []
    oblig_table = _obligations_pour_usage(usage)

    if usage == 'parking':
        obligations = []
    elif oblig_table:
        for oblig in oblig_table:
            typ = oblig['type_document']

            if typ == 'diagnostic_amiante':
                if not annee or annee >= 1997:
                    continue
            elif typ == 'diagnostic_plomb':
                if not annee or annee >= 1949:
                    continue
            elif typ in ('diagnostic_electricite', 'diagnostic_gaz'):
                if not annee or annee >= annee_limite_installs:
                    continue
            elif typ == 'diagnostic_surface':
                if usage not in ('habitation_nu', 'habitation_meuble'):
                    continue
                if regime not in ('Vide', 'Meublé'):
                    continue
            obligations.append((typ, _label_humain_type_niveau3(typ)))
    else:

        if usage in ('habitation_nu', 'habitation_meuble', ''):
            obligations.append(('diagnostic_dpe', 'DPE (Diagnostic de Performance Énergétique)'))
            if annee and annee < 1997:
                obligations.append(('diagnostic_amiante', 'Diagnostic amiante (DTA)'))
            if annee and annee < 1949:
                obligations.append(('diagnostic_plomb', 'Diagnostic plomb (CREP)'))
            if annee and annee < annee_limite_installs:
                obligations.append(('diagnostic_electricite', 'Diagnostic électricité'))
                obligations.append(('diagnostic_gaz', 'Diagnostic gaz'))
            obligations.append(('diagnostic_erp', 'État des risques et pollutions (ERP)'))
            if regime in ('Vide', 'Meublé'):
                obligations.append(('diagnostic_surface', 'Mesurage loi Boutin (surface habitable)'))
            obligations.append(('assurance_pno', 'Assurance PNO (Propriétaire Non Occupant)'))

    if not obligations:
        return {
            'pourcentage':         100,
            'niveau':              'vert',
            'documents_presents':  0,
            'documents_attendus':  0,
            'liste_presents':      [],
            'liste_manquants':     [],
            'manquants_detail':    [],
        }

    liste_presents = []
    liste_manquants = []

    manquants_detail = []

    for typ_tech, label in obligations:
        if types_couvrant(typ_tech) & types_presents:
            liste_presents.append(label)
        else:
            liste_manquants.append(label)
            manquants_detail.append({
                'type_document': typ_tech,
                'label':         label,
            })

    nb_attendus = len(obligations)
    nb_presents = len(liste_presents)
    pourcentage = round(nb_presents / nb_attendus * 100) if nb_attendus else 100

    if pourcentage >= 90:
        niveau = 'vert'
    elif pourcentage >= 70:
        niveau = 'jaune'
    else:
        niveau = 'rouge'

    return {
        'pourcentage':        pourcentage,
        'niveau':             niveau,
        'documents_presents': nb_presents,
        'documents_attendus': nb_attendus,
        'liste_presents':     liste_presents,
        'liste_manquants':    liste_manquants,
        'manquants_detail':   manquants_detail,
    }

_ECHEANCIER_HORIZONS = (

    (-10_000, 30,   'j_30',       "< 30 jours",          'bg-danger text-white'),
    (30,      60,   'j_30_60',    "30 à 60 jours",       'bg-warning text-dark'),
    (60,      90,   'j_60_90',    "60 à 90 jours",       'bg-warning bg-opacity-75 text-dark'),
    (90,      180,  'j_90_180',   "90 à 180 jours",      'bg-info text-dark'),
    (180,     365,  'j_180_365',  "180 à 365 jours",     'bg-success text-white'),
)

def get_echeancier_documentaire(horizon_jours=365, id_societe=None,
                                 type_document=None, usage_bien=None) -> dict:
    """Documentation retirée de la version publique."""

    try:
        horizon = max(30, int(horizon_jours))
    except (TypeError, ValueError):
        horizon = 365
    try:
        documents = get_documents_expirants(jours=horizon, id_societe=id_societe) or []
    except Exception as exc:  # noqa: BLE001
        _logger.warning("get_echeancier_documentaire/get_documents_expirants: %s", exc)
        documents = []

    from db.core import fetchall as _fetchall
    _biens_index = {}
    try:
        rows = _fetchall("""
            SELECT id_bien, adresse_complete, usage_bien, id_societe
              FROM biens
        """)
        _biens_index = {r['id_bien']: dict(r) for r in rows}
    except Exception as exc:  # noqa: BLE001
        _logger.warning("get_echeancier_documentaire/index_biens: %s", exc)

    _locs_index = {}
    try:
        rows_loc = _fetchall("""
            SELECT id_locataire, identite_complete, id_bien_affecte
              FROM locataires
        """)
        _locs_index = {r['id_locataire']: dict(r) for r in rows_loc}
    except Exception as exc:  # noqa: BLE001
        _logger.warning("get_echeancier_documentaire/index_locataires: %s", exc)

    type_document_filtre = (type_document or '').strip() or None
    usage_bien_filtre = (usage_bien or '').strip() or None
    documents_enrichis = []
    for d in documents:
        typ = (d.get('type_document') or '').strip()
        if type_document_filtre and typ != type_document_filtre:
            continue
        if d.get('a_verifier_date_emission'):
            continue

        id_bien_associe = ''
        if d.get('type_entite') == 'bien':
            id_bien_associe = d.get('id_entite') or ''
        elif d.get('type_entite') == 'locataire':
            id_loc = d.get('id_entite') or ''
            id_bien_associe = (_locs_index.get(id_loc, {}) or {}).get('id_bien_affecte') or ''
        b_meta = _biens_index.get(id_bien_associe, {}) if id_bien_associe else {}
        usage_doc = (b_meta.get('usage_bien') or '').strip()
        if usage_bien_filtre and usage_doc != usage_bien_filtre:
            continue
        adresse_bien = (b_meta.get('adresse_complete') or '').strip()
        documents_enrichis.append({
            **d,
            'id_bien_resolu':    id_bien_associe,
            'adresse_bien':      adresse_bien,
            'usage_bien':        usage_doc,
        })

    groupes = []
    for borne_min, borne_max, cle, libelle, classe_css in _ECHEANCIER_HORIZONS:
        docs_groupe = [
            d for d in documents_enrichis
            if borne_min <= int(d.get('jours_restants') or 0) < borne_max
        ]

        docs_groupe.sort(key=lambda x: x.get('date_expiration') or '9999-12-31')
        groupes.append({
            'cle':          cle,
            'libelle':      libelle,
            'classe_css':   classe_css,
            'borne_min':    borne_min,
            'borne_max':    borne_max,
            'nb_documents': len(docs_groupe),
            'documents':    docs_groupe,
        })

    total = sum(g['nb_documents'] for g in groupes)

    return {
        'horizon_jours':    horizon,
        'total':            total,
        'groupes':          groupes,
        'filtres_actifs':   {
            'id_societe':    id_societe or '',
            'type_document': type_document_filtre or '',
            'usage_bien':    usage_bien_filtre or '',
        },
    }

def get_alertes_pour_bien(id_bien: str) -> list:
    """Documentation retirée de la version publique."""
    if not id_bien:
        return []

    try:
        toutes = get_toutes_alertes() or []
    except Exception as exc:  # noqa: BLE001
        _logger.warning("get_alertes_pour_bien/get_toutes_alertes: %s", exc)
        return []

    from db.core import fetchall as _fetchall
    _loc_vers_bien = {}
    try:
        rows = _fetchall(
            "SELECT id_locataire, id_bien_affecte FROM locataires WHERE id_bien_affecte IS NOT NULL"
        )
        _loc_vers_bien = {r['id_locataire']: r['id_bien_affecte'] for r in rows}
    except Exception as exc:  # noqa: BLE001
        _logger.warning("get_alertes_pour_bien/index_locataires: %s", exc)

    import re as _re
    _re_bien = _re.compile(r'^/biens/([^/?#]+)')
    _re_loc = _re.compile(r'^/locataires/([^/?#]+)')

    def _id_bien_de_alerte(alerte: dict) -> str:
        lien = (alerte.get('lien') or '').strip()
        if not lien:
            return ''
        m_b = _re_bien.match(lien)
        if m_b:
            return m_b.group(1)
        m_l = _re_loc.match(lien)
        if m_l:
            id_loc = m_l.group(1)
            return _loc_vers_bien.get(id_loc, '') or ''
        return ''

    resultat = []
    for a in toutes:
        if _id_bien_de_alerte(a) == id_bien:
            resultat.append(a)
    return resultat

CATEGORIES_ALERTES = {
    'loyers':      {'label': 'Loyers & Paiements',  'icone': 'bi-cash-coin'},
    'baux':        {'label': 'Baux',                 'icone': 'bi-file-earmark-text'},
    'dg':          {'label': 'Dépôts de garantie',   'icone': 'bi-shield-check'},
    'documents':   {'label': 'Documents',            'icone': 'bi-folder-check'},
    'conformite':  {'label': 'Conformité',           'icone': 'bi-patch-check'},
    'fiscal':      {'label': 'Fiscal',               'icone': 'bi-receipt'},
    'travaux':     {'label': 'Travaux & Entretien',  'icone': 'bi-tools'},
    'juridique':   {'label': 'Juridique',            'icone': 'bi-journal-bookmark'},
    'operations':  {'label': 'Opérations',           'icone': 'bi-bank'},

    'contrats_fournisseurs': {'label': 'Contrats fournisseurs', 'icone': 'bi-tools'},
}

def compter_alertes_rapide(id_societe=None) -> dict:
    """Documentation retirée de la version publique."""
    critique = 0
    avertissement = 0
    try:
        toutes = get_toutes_alertes(id_societe=id_societe)
        for alerte in toutes:
            sev = alerte.get('severite', '')
            if sev == 'critique':
                critique += 1
            elif sev == 'avertissement':
                avertissement += 1

    except Exception as e:
        _logger.warning("compter_alertes_rapide: %s", e)

    total = critique + avertissement
    return {
        'critique': critique,
        'avertissement': avertissement,
        'info': 0,
        'total': total,
    }

def get_toutes_alertes(id_societe=None, categorie=None, severite=None, aujourd_hui=None, pour_envoi=False) -> list:
    """Documentation retirée de la version publique."""
    from db.loyers import get_impayes, get_alertes_irl

    import modules
    coupes = modules.coupes_avec_alertes()
    cache_uses_loyers = categorie is None or categorie == 'loyers'
    cache_key = (
        'get_toutes_alertes',
        _signature_base_courante(),
        modules.signature_etat(coupes),
        id(get_impayes) if cache_uses_loyers else 0,
        id(get_alertes_irl) if cache_uses_loyers else 0,
        id_societe or '',
        categorie or '',
        severite or '',
        aujourd_hui.isoformat() if aujourd_hui else '',
        'envoi' if pour_envoi else '',
    )
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    from db.gestion import get_entretiens_en_retard, get_baux_a_renouveler
    from db.operations import get_stats_rapprochement
    from db.juridique import get_alertes_juridiques, get_rss_alertes

    alertes = []
    today = aujourd_hui or date.today()

    _contexte_mode_memo = {}

    def _contexte_mode_memoise(id_bien, id_locataire, id_societe_ctx):
        cle = (
            _normaliser_id(id_bien),
            _normaliser_id(id_locataire),
            _normaliser_id(id_societe_ctx),
        )
        contexte = _contexte_mode_memo.get(cle)
        if contexte is None:
            contexte = _infos_contexte_mode_suivi(
                id_bien=cle[0], id_locataire=cle[1], id_societe=cle[2],
            )
            _contexte_mode_memo[cle] = contexte
        return contexte

    def _add(sev, cat, msg, entite='', lien='', date_ech='', **extra):
        contexte_mode = _contexte_mode_memoise(
            extra.get('id_bien') or '',
            extra.get('id_locataire') or '',
            extra.get('id_societe') or id_societe or '',
        )
        mode_suivi = extra.get('mode_suivi') or contexte_mode.get('mode_suivi')
        try:
            from services.controle_bascule import alerte_pertinente_pour_mode_suivi

            if not alerte_pertinente_pour_mode_suivi(
                mode_suivi,
                cat,
                extra.get('type_signal') or '',
            ):
                return
        except Exception as exc:
            _logger.warning("get_toutes_alertes/mode_suivi: %s", exc)
        payload = {
            'severite': sev,
            'categorie': cat,
            'message': msg,
            'entite': entite,
            'lien': lien,
            'date_echeance': date_ech,
            'mode_suivi': mode_suivi,
        }
        if contexte_mode.get('id_bien') and not extra.get('id_bien'):
            extra['id_bien'] = contexte_mode.get('id_bien')
        if contexte_mode.get('id_societe') and not extra.get('id_societe'):
            extra['id_societe'] = contexte_mode.get('id_societe')
        payload.update({k: v for k, v in extra.items() if v not in (None, '')})
        alertes.append(payload)

    if categorie is None or categorie == 'loyers':

        try:
            impayes = get_impayes(id_societe=id_societe)
            for imp in impayes:
                infos_mode = _infos_mode_gestion_locataire(imp.get('id_locataire'))
                if infos_mode.get('mode_gestion') == 'delegue':
                    continue
                jours = 0

                mois_concernes = imp.get('mois_concernes', '')
                mois_le_plus_ancien = imp.get('mois_liste')[0] if imp.get('mois_liste') else ''
                if mois_le_plus_ancien:
                    try:
                        d = date.fromisoformat(mois_le_plus_ancien + '-01')
                        jours = (today - d).days
                    except (ValueError, TypeError):
                        pass
                sev = 'critique' if jours > 60 else 'avertissement'
                montant = imp.get('montant_du', 0)

                montant_eur = round(montant / 100, 2)
                libelle_mois = mois_concernes if mois_concernes else '?'

                restitution_seule = (not imp.get('nb_mois') and not imp.get('arriere_ouverture')
                                     and (imp.get('total_restitution') or 0) > 0)
                intitule = 'Somme à restituer par le locataire' if restitution_seule else f"Impayé {libelle_mois}"
                _add(sev, 'loyers',
                     f"{intitule} — {imp.get('identite_complete', '?')} ({montant_eur:.2f} €)",
                     entite=imp.get('identite_complete', ''),
                     lien='/relances',
                     date_ech=mois_le_plus_ancien,
                     id_locataire=imp.get('id_locataire'),
                     id_bien=infos_mode.get('id_bien'),
                     mode_gestion=infos_mode.get('mode_gestion'),
                     type_signal='relance')
        except Exception as e:
            _logger.warning("get_toutes_alertes/impayes: %s", e)

        try:
            irl = get_alertes_irl(jours_horizon=60, id_societe=id_societe)
            for a in irl:
                sev = 'critique' if a.get('revision_forclose') else 'avertissement'

                if a.get('garage') or a.get('garage_a_completer'):
                    _add(sev, 'loyers', a['action_recommandee'],
                         entite=a.get('identite', ''),
                         lien='/revision',
                         id_locataire=a.get('id_locataire'),
                         id_bien=a.get('id_bien_affecte') or a.get('id_bien'),
                         type_signal='loyer')
                elif a.get('is_commercial'):
                    _add(sev, 'loyers',
                         f"Indexation du bail commercial à faire ou à vérifier — {a.get('identite', '?')}",
                         entite=a.get('identite', ''),
                         lien='/revision',
                         id_locataire=a.get('id_locataire'),
                         id_bien=a.get('id_bien_affecte') or a.get('id_bien'),
                         type_signal='loyer')
                elif a.get('revision_disponible') and a.get('id_locataire'):
                    date_dispo = (a.get('derniere_echeance_due') or a.get('prochaine_revision') or '')[:10]
                    msg = (
                        f"Vous pouvez réviser le loyer de {a.get('identite', a.get('identite_complete', '?'))}"
                        + (f" depuis le {date_dispo}" if date_dispo else "")
                        + " — nouveau loyer et lettre pré-calculés."
                    )

                    _add(sev, 'loyers',
                         msg,
                         entite=a.get('identite') or a.get('identite_complete', ''),
                         lien='/revision',
                         id_locataire=a.get('id_locataire'),
                         id_bien=a.get('id_bien_affecte') or a.get('id_bien'),
                         type_signal='loyer')
                else:
                    _add(sev, 'loyers',
                         f"Révision IRL à faire — {a.get('identite', a.get('identite_complete', '?'))}",
                         entite=a.get('identite') or a.get('identite_complete', ''),
                         lien='/revision',
                         id_locataire=a.get('id_locataire'),
                         id_bien=a.get('id_bien_affecte') or a.get('id_bien'),
                         type_signal='loyer')
        except Exception as e:
            _logger.warning("get_toutes_alertes/revisions_irl: %s", e)

        try:
            from helpers import montant_fr
            encadr = get_alertes_encadrement(id_societe=id_societe)
            for a in encadr:
                _add('avertissement', 'loyers',
                     f"Loyer au-dessus du plafond — {a.get('adresse', '?')} (dépassement {montant_fr(a.get('depassement', 0))})",
                     entite=a.get('adresse', ''),
                     lien=_lien_fiche_bien(a.get('id_bien')),
                     id_bien=a.get('id_bien'),
                     type_signal='loyer')
        except Exception as e:
            _logger.warning("get_toutes_alertes/encadrement_loyers: %s", e)

    if categorie is None or categorie == 'baux':

        try:
            baux_exp = (get_alertes_baux_dashboard(90, id_societe=id_societe, pour_envoi=True) if pour_envoi
                        else get_alertes_baux_dashboard(90, id_societe=id_societe))
            for b in baux_exp:
                jours = b.get('jours', 90)
                sev = 'critique' if jours <= 30 else 'avertissement'
                _add(sev, 'baux',
                     f"Bail expire dans {jours}j — {b.get('identite_complete', '?')}",
                     entite=f"{b.get('identite_complete', '')} — {b.get('adresse_complete', '')}",
                     lien=_lien_fiche_locataire(b.get('id_locataire')),
                     date_ech=b.get('date_expiration_bail', ''),
                     id_locataire=b.get('id_locataire'),
                     id_bien=b.get('id_bien'),
                     type_signal='bail')
        except Exception as e:
            _logger.warning("get_toutes_alertes/baux_expirants: %s", e)

        try:
            renou = get_baux_a_renouveler(jours_horizon=90, id_societe=id_societe)
            for r in renou:
                _add('avertissement', 'baux',
                     f"Bail à renouveler — {r.get('identite_complete', '?')}",
                     entite=r.get('identite_complete', ''),
                     lien=_lien_fiche_locataire(r.get('id_locataire'), fallback='/renouvellement'),
                     id_locataire=r.get('id_locataire'),
                     id_bien=r.get('id_bien'),
                     type_signal='bail')
        except Exception as e:
            _logger.warning("get_toutes_alertes/baux_a_renouveler: %s", e)

        try:
            preavis = get_alertes_preavis_bailleur(jours_horizon=30, id_societe=id_societe)
            for a in preavis:
                nom = a.get('identite_complete', '?')
                jours = a.get('jours_restants', 0)
                if a.get('severite') == 'attention':
                    sev = 'avertissement'
                    msg = (f"Préavis bailleur expire dans {jours} jours pour "
                           f"{nom} (envoyer le congé avant le "
                           f"{a.get('date_limite_preavis', '')})")
                else:

                    sev = 'info'
                    msg = (f"Préavis bailleur dépassé depuis {abs(jours)} jours "
                           f"pour {nom} — bail reconduit tacitement le "
                           f"{a.get('date_expiration_bail', '')}")
                _add(sev, 'baux', msg,
                     entite=f"{nom} — {a.get('adresse_complete', '')}",
                     lien=_lien_fiche_locataire(a.get('id_locataire')),
                     date_ech=a.get('date_limite_preavis', ''),
                     id_locataire=a.get('id_locataire'),
                     id_bien=a.get('id_bien'),
                     type_signal='bail')
        except Exception as e:
            _logger.warning("get_toutes_alertes/preavis_bailleur: %s", e)

    if categorie is None or categorie == 'dg':

        try:
            dg_delai = get_alertes_dg_delai(jours_horizon=30, id_societe=id_societe)
            for a in dg_delai:
                jours = a.get('jours_restants', 0)
                nom = a.get('identite', '?')
                date_lim = a.get('date_limite', '')
                if a.get('mention_hors_loi_89'):
                    sev = 'avertissement'
                    cles = date.fromisoformat(a['date_remise_cles'][:10])
                    quoi = 'dépôt à rendre' if a.get('montant_total_du') else 'dossier à terminer'
                    msg = f"DG de {nom} : {quoi}, clés remises le {cles:%d/%m/%Y}. {a['mention_hors_loi_89']}"
                elif a.get('depasse'):

                    nb_j_dep = abs(jours)
                    pen = a.get('penalite', 0)
                    nb_per = a.get('nb_mois_retard') or 0
                    msg = f"DG de {nom} : deadline dépassée de {nb_j_dep} jours !"
                    if a.get('penalite_erreur'):

                        msg += f" Majoration à calculer : {a['penalite_erreur']}"
                    elif pen and pen > 0:
                        from helpers import montant_fr
                        s = 's' if nb_per > 1 else ''
                        msg += (f" Pénalité : {montant_fr(pen)} ({nb_per} période{s} "
                                f"mensuelle{s} commencée{s})")
                    elif a.get('qualification') == 'a_verifier' and nb_per > 0:
                        from db.depot_garantie import mention_majoration_a_verifier
                        msg += " " + mention_majoration_a_verifier(nb_per)
                    sev = 'critique'
                elif jours <= 15:

                    sev = 'avertissement'
                    msg = f"DG de {nom} à restituer avant le {date_lim}"
                else:

                    sev = 'info'
                    msg = f"DG de {nom} : restitution à prévoir d'ici le {date_lim}"
                _add(sev, 'dg', msg,
                     entite=f"{nom} — {a.get('adresse', '')}",
                     lien='/dg',
                     date_ech=date_lim,
                     id_locataire=a.get('id_locataire'),
                     type_signal='dg')
        except Exception as e:
            _logger.warning("get_toutes_alertes/dg_delai: %s", e)

        try:
            dg_nr = get_alertes_dg_non_restituees(id_societe=id_societe)
            for a in dg_nr:
                _add('avertissement', 'dg',
                     f"DG non restituée — {a.get('identite_complete', '?')}",
                     entite=a.get('identite_complete', ''),
                     lien='/dg',
                     id_locataire=a.get('id_locataire'),
                     type_signal='dg')
        except Exception as e:
            _logger.warning("get_toutes_alertes/dg_non_restituees: %s", e)

        try:
            dg_manq = get_alertes_dg_manquantes(id_societe=id_societe)
            for a in dg_manq:
                sev = 'critique' if a.get('niveau_alerte') == 'critique' else 'avertissement'
                _add(sev, 'dg',
                     f"DG sans fiche restitution — {a.get('identite', '?')}",
                     entite=a.get('identite', ''),
                     lien='/dg',
                     id_locataire=a.get('id_locataire'),
                     type_signal='dg')
        except Exception as e:
            _logger.warning("get_toutes_alertes/dg_manquantes: %s", e)

    if categorie is None or categorie == 'documents':

        try:
            docs_exp = get_documents_expirants(60, id_societe=id_societe)
            for d in docs_exp:
                if d.get('a_verifier_date_emission'):
                    _add('avertissement', 'documents',
                         f"À vérifier : date d'émission du DPE manquante ou illisible — "
                         f"{d.get('nom_fichier') or d.get('id_document')}",
                         entite=d.get('nom_entite', d.get('type_entite', '')),
                         lien=f"/documents/{d.get('id_document')}/modifier",
                         date_ech='',
                         id_bien=d.get('id_entite') if d.get('type_entite') == 'bien' else '',
                         id_locataire=d.get('id_entite') if d.get('type_entite') == 'locataire' else '',
                         type_signal='document_locataire' if d.get('type_entite') == 'locataire' else 'document_bien')
                    continue
                jours = d.get('jours_restants', 0)
                sev = 'critique' if jours < 0 else 'avertissement'
                _add(sev, 'documents',
                     f"Document {'expiré' if jours < 0 else 'expire bientôt'} — "
                     f"{_label_humain_type_niveau3(d.get('type_document', '?'))}",
                     entite=d.get('nom_entite', d.get('type_entite', '')),
                     lien='/documents',
                     date_ech=d.get('date_expiration', ''),
                     id_bien=d.get('id_entite') if d.get('type_entite') == 'bien' else '',
                     id_locataire=d.get('id_entite') if d.get('type_entite') == 'locataire' else '',
                     type_signal='document_locataire' if d.get('type_entite') == 'locataire' else 'document_bien')
        except Exception as e:
            _logger.warning("get_toutes_alertes/documents_expirants: %s", e)

        try:
            dm_biens = get_documents_manquants_biens(id_societe=id_societe)
            for d in dm_biens:
                _add('avertissement', 'documents',
                     f"Document manquant — {d.get('document_manquant', '?')} ({d.get('adresse_complete', '')})",
                     entite=d.get('adresse_complete', ''),
                     lien=_lien_fiche_bien(d.get('id_bien')),
                     id_bien=d.get('id_bien'),
                     type_signal='document_bien')
        except Exception as e:
            _logger.warning("get_toutes_alertes/documents_manquants_biens: %s", e)

        try:
            dm_locs = get_documents_manquants_locataires(id_societe=id_societe)
            for d in dm_locs:
                _add('avertissement', 'documents',
                     f"Document manquant — {d.get('document_manquant', '?')} ({d.get('identite_complete', '')})",
                     entite=d.get('identite_complete', ''),
                     lien=_lien_fiche_locataire(d.get('id_locataire')),
                     id_locataire=d.get('id_locataire'),
                     id_bien=d.get('id_bien'),
                     type_signal='document_locataire')
        except Exception as e:
            _logger.warning("get_toutes_alertes/documents_manquants_locataires: %s", e)

        try:
            dm_soc = get_documents_manquants_societes()
            for d in dm_soc:

                if d.get('document_manquant') == 'Forme juridique à renseigner':
                    texte_manque = f"{d['raison'].rstrip('.')} — {d.get('nom_societe', '')}"
                else:
                    texte_manque = (f"Document société manquant — {d.get('document_manquant', '?')} "
                                    f"({d.get('nom_societe', '')})")
                _add('info' if d.get('urgence') == 'information' else 'avertissement', 'documents',
                     texte_manque,
                     entite=d.get('nom_societe', ''),
                     lien=_lien_fiche_societe(d.get('id_societe')),
                     id_societe=d.get('id_societe'),
                     type_signal='document_societe')
        except Exception as e:
            _logger.warning("get_toutes_alertes/documents_manquants_societes: %s", e)

        try:
            attest = get_alertes_attestation_assurance(id_societe=id_societe)
            for a in attest:
                _add(a['severite'], 'documents',
                     a['message'],
                     entite=a.get('identite_complete', ''),
                     lien=a.get('lien', _lien_fiche_locataire(a.get('id_locataire'))),
                     id_locataire=a.get('id_locataire'),
                     type_signal='assurance_locataire')
        except Exception as e:
            _logger.warning("get_toutes_alertes/attestation_assurance: %s", e)

        try:
            gli = get_alertes_gli(jours_horizon=60, id_societe=id_societe)
            for a in gli:
                sev = 'critique' if a.get('severite') == 'danger' else 'avertissement'
                _add(sev, 'documents',
                     f"GLI — {a.get('message', '?')} ({a.get('adresse_complete', '')})",
                     entite=a.get('adresse_complete', ''),
                     lien=_lien_fiche_bien(a.get('id_bien')),
                     id_bien=a.get('id_bien'),
                     type_signal='gli')
        except Exception as e:
            _logger.warning("get_toutes_alertes/gli: %s", e)

        try:
            garants = get_alertes_garant_sans_acte(id_societe=id_societe)
            for a in garants:
                _add('info', 'documents',
                     a['message'],
                     entite=a.get('identite_complete', ''),
                     lien=a.get('lien', _lien_fiche_locataire(a.get('id_locataire'))),
                     id_locataire=a.get('id_locataire'),
                     type_signal='garant_sans_acte')
        except Exception as e:
            _logger.warning("get_toutes_alertes/garant_sans_acte: %s", e)

    if categorie is None or categorie == 'conformite':

        try:
            dpe = get_alertes_dpe(id_societe=id_societe)
            for a in dpe:
                sev = 'critique' if a.get('dpe_classe') == 'G' else 'avertissement'
                _add(sev, 'conformite',
                     f"DPE classe {a.get('dpe_classe', '?')} — {a.get('message', '')} ({a.get('adresse', '')})",
                     entite=a.get('adresse', ''),
                     lien=_lien_fiche_bien(a.get('id_bien')),
                     id_bien=a.get('id_bien'),
                     type_signal='dpe')
        except Exception as e:
            _logger.warning("get_toutes_alertes/dpe: %s", e)

        try:
            dec = get_alertes_decompte_charges()
            for a in dec:
                _add('avertissement', 'conformite',
                     a.get('message', 'Décompte charges non conforme'),
                     entite=a.get('locataire', ''),
                     lien='/regularisation',
                     id_locataire=a.get('id_locataire'),
                     id_bien=a.get('id_bien'),
                     type_signal='regularisation_charges')
        except Exception as e:
            _logger.warning("get_toutes_alertes/decompte_charges: %s", e)

        try:
            indice_comm = get_alertes_indice_revision_commercial(id_societe=id_societe)
            for a in indice_comm:
                _add('avertissement', 'conformite',
                     a.get('message', 'Indice de révision commercial incohérent'),
                     entite=f"{a.get('identite_complete', '')} — {a.get('adresse_complete', '')}",
                     lien=_lien_fiche_locataire(a.get('id_locataire')),
                     id_locataire=a.get('id_locataire'),
                     id_bien=a.get('id_bien'),
                     type_signal='indice_revision_bail')
        except Exception as e:
            _logger.warning("get_toutes_alertes/indice_revision_commercial: %s", e)

    if categorie is None or categorie == 'fiscal':

        try:
            tva = get_alertes_echeance_tva(id_societe=id_societe, aujourd_hui=aujourd_hui)
            for a in tva:
                jours = a.get('jours_restants', 0) or 0
                sev = a.get('severite') or (
                    'critique' if jours < 0 else ('avertissement' if jours <= 60 else 'info'))
                lien_tva = _lien_fiche_societe(a.get('id_societe'))
                if a.get('type') == 'periodicite_a_renseigner':
                    lien_tva += '#periodicite_tva'
                _add(sev, 'fiscal',
                     a.get('message', 'Échéance TVA à vérifier'),
                     entite=a.get('nom_societe', ''),
                     lien=lien_tva,
                     date_ech=a.get('date_echeance', ''),
                     id_societe=a.get('id_societe'),
                     type_signal='fiscalite_profonde')
        except Exception as e:
            _logger.warning("get_toutes_alertes/echeance_tva: %s", e)

        try:
            from db.echeances import alertes_2072_a_confirmer
            with get_db_context() as conn_2072:
                for a in alertes_2072_a_confirmer(conn_2072, today, id_societe=id_societe):
                    _add(a['severite'], 'fiscal', a['message'], entite=a['nom_societe'], lien=a['lien'],
                         date_ech=a['date_echeance'], id_societe=a['id_societe'], type_signal='fiscalite_profonde')
        except Exception as e:
            _logger.warning("get_toutes_alertes/2072_a_confirmer: %s", e, exc_info=True)

        try:
            from db.tva_factures_tiers import alertes_factures_tiers
            with get_db_context() as conn_tiers:
                for a in alertes_factures_tiers(conn_tiers, id_societe=id_societe):
                    _add(a['severite'], 'fiscal', a['message'], entite=a['nom_societe'], lien=a['lien'],
                         id_societe=a['id_societe'], type_signal='fiscalite_profonde')
        except Exception as e:
            _logger.warning("get_toutes_alertes/factures_tiers: %s", e, exc_info=True)

        try:
            from db.das2 import alertes_das2
            with get_db_context() as conn_das2:
                for a in alertes_das2(conn_das2, today, id_societe=id_societe):
                    _add(a['severite'], 'fiscal', a['message'], entite=a['nom_societe'], lien=a['lien'],
                         date_ech=a['date_echeance'], id_societe=a['id_societe'], type_signal='fiscalite_profonde')
        except Exception as e:
            _logger.warning("get_toutes_alertes/das2: %s", e, exc_info=True)

    if categorie is None or categorie == 'conformite':
        try:
            for a in get_alertes_assujettissement_tva(id_societe=id_societe):
                _add(a['severite'], 'conformite', a['message'],
                     entite=a.get('nom_societe', ''),
                     lien=_lien_fiche_societe(a.get('id_societe')) + '#assujetti_tva',
                     id_societe=a.get('id_societe'),
                     type_signal=SIGNAL_ASSUJETTISSEMENT_TVA)
        except Exception as e:
            _logger.warning("get_toutes_alertes/assujettissement_tva: %s", e)

    if categorie is None or categorie == 'conformite':
        try:
            from db.echeances import alertes_calendrier_societe
            with get_db_context() as conn_calendrier:
                for a in alertes_calendrier_societe(conn_calendrier, id_societe=id_societe):
                    _add(a['severite'], 'conformite', a['message'],
                         entite=a['nom_societe'],
                         lien=_lien_fiche_societe(a['id_societe']),
                         id_societe=a['id_societe'],
                         type_signal='calendrier_societe')
        except Exception as e:
            _logger.warning("get_toutes_alertes/calendrier_societe: %s", e, exc_info=True)

    if categorie is None or categorie == 'travaux':

        try:
            trav = get_alertes_travaux_en_cours(id_societe=id_societe)
            for t in trav:
                _add('info', 'travaux',
                     f"Travaux en cours — {t.get('description', '?')} ({t.get('adresse_complete', '')})",
                     entite=t.get('adresse_complete', ''),
                     lien=_lien_fiche_bien(t.get('id_bien'), fallback='/documents'),
                     date_ech=t.get('date_fin', ''),
                     id_bien=t.get('id_bien'),
                     type_signal='travaux')
        except Exception as e:
            _logger.warning("get_toutes_alertes/travaux_en_cours: %s", e)

        try:
            ent = get_entretiens_en_retard(id_societe=id_societe)
            for e in ent:
                _add('avertissement', 'travaux',
                     f"Entretien en retard — {e.get('type_entretien', '?')} ({e.get('adresse_complete', '')})",
                     entite=e.get('adresse_complete', ''),
                     lien=f"/biens/{_normaliser_id(e.get('id_bien'))}/entretien" if _normaliser_id(e.get('id_bien')) else '/documents',
                     id_bien=e.get('id_bien'),
                     type_signal='travaux')
        except Exception as e:
            _logger.warning("get_toutes_alertes/entretiens_en_retard: %s", e)

        try:
            sin = get_alertes_sinistres(id_societe=id_societe)
            for s in sin:
                _add('avertissement', 'travaux',
                     f"Sinistre ouvert — {s.get('type_sinistre', '?')} ({s.get('adresse_complete', '')})",
                     entite=s.get('adresse_complete', ''),
                     lien=_lien_fiche_bien(s.get('id_bien'), fallback='/documents'),
                     date_ech=s.get('date_sinistre', ''),
                     id_bien=s.get('id_bien'),
                     type_signal='travaux')
        except Exception as e:
            _logger.warning("get_toutes_alertes/sinistres: %s", e)

    if categorie is None or categorie == 'juridique':
        try:
            jur = get_alertes_juridiques()
            for a in jur:
                _add('info', 'juridique',
                     f"Alerte juridique — {a.get('titre', a.get('message', '?'))}",
                     entite='Veille juridique',
                     lien='/textes_juridiques',
                     type_signal='juridique')
        except Exception as e:
            _logger.warning("get_toutes_alertes/alertes_juridiques: %s", e)

        try:
            rss = get_rss_alertes()
            for a in rss:
                _add('info', 'juridique',
                     f"Flux RSS — {a.get('titre', '?')}",
                     entite='Veille juridique',
                     lien='/textes_juridiques',
                     type_signal='juridique')
        except Exception as e:
            _logger.warning("get_toutes_alertes/rss_alertes: %s", e)

    if categorie is None or categorie == 'operations':
        try:
            stats_r = get_stats_rapprochement(id_societe=id_societe)
            nb_non_rappr = stats_r.get('non_rapproches', 0)
            if nb_non_rappr > 0:
                _add('avertissement', 'operations',
                     f"{nb_non_rappr} opération(s) bancaire(s) non rapprochée(s)",
                     entite='Rapprochement bancaire',
                     lien='/rapprochement',
                     id_societe=id_societe or '',
                     type_signal='rapprochement_bancaire')
        except Exception as e:
            _logger.warning("get_toutes_alertes/rapprochement: %s", e)

    if categorie is None or categorie == 'operations':
        try:
            from db.core import fetchall as _fetchall
            filtre_soc = "AND b.id_societe = ?" if id_societe else ""
            params = (id_societe,) if id_societe else ()
            biens_gd = _fetchall(f"""
                SELECT b.id_bien, b.adresse_complete, b.gestionnaire_nom,
                       b.gestionnaire_date_fin, b.gestionnaire_commission_pct
                FROM biens b
                WHERE b.gestion_deleguee = 1
                  AND (b.archive = 0 OR b.archive IS NULL)
                  {filtre_soc}
            """, params)
            for bg in biens_gd:

                date_fin_str = bg.get('gestionnaire_date_fin', '')
                if date_fin_str:
                    try:
                        date_fin = date.fromisoformat(date_fin_str[:10])
                        jours_restants = (date_fin - today).days
                        if jours_restants <= 90:
                            sev = 'critique' if jours_restants <= 30 else 'avertissement'
                            _add(sev, 'operations',
                                 f"Le mandat avec {bg['gestionnaire_nom']} pour "
                                 f"{bg['adresse_complete'] or bg['id_bien']} expire le {date_fin_str}. "
                                 f"Penser au renouvellement.",
                                 entite=bg['gestionnaire_nom'] or '',
                                 lien=f"/biens/{bg['id_bien']}/modifier",
                                 date_ech=date_fin_str,
                                 id_bien=bg['id_bien'],
                                 mode_gestion='delegue',
                                 type_signal='gestion_deleguee')
                    except (ValueError, TypeError):
                        pass

                commission = bg.get('gestionnaire_commission_pct') or 0
                if commission > 15:
                    _add('info', 'operations',
                         f"Commission de gestion élevée ({commission:.1f} %) "
                         f"pour {bg['adresse_complete'] or bg['id_bien']}",
                         entite=bg['gestionnaire_nom'] or '',
                         lien=f"/biens/{bg['id_bien']}/modifier",
                         id_bien=bg['id_bien'],
                         mode_gestion='delegue',
                         type_signal='gestion_deleguee')
        except Exception as e:
            _logger.warning("get_toutes_alertes/gestion_deleguee: %s", e)

    if categorie is None or categorie == 'operations':
        try:
            from services.gestion_deleguee_synthese import (
                calculer_alertes_gestion_deleguee,
            )
            sous_alertes = calculer_alertes_gestion_deleguee(id_societe=id_societe)
            for sa in sous_alertes:
                sev = sa.get('severite', 'avertissement')

                if sev == 'critique':
                    niveau = 'critique'
                elif sev == 'avertissement':
                    niveau = 'avertissement'
                else:
                    niveau = 'info'
                type_signal_gd = (
                    'quittance_importee'
                    if 'quittance' in (str(sa.get('type_action') or sa.get('message') or '').lower())
                    else 'gestion_deleguee'
                )
                _add(niveau, 'operations',
                     sa.get('message', '?'),
                     entite='Gestion deleguee',
                     lien=sa.get('lien', '/gestion-deleguee'),
                     id_bien=sa.get('id_bien'),
                     id_versement=sa.get('id_versement'),
                     id_quittance=sa.get('id_quittance'),
                     type_action=sa.get('type_action'),
                     action_libelle=sa.get('action_libelle'),
                     mode_gestion='delegue',
                     type_signal=type_signal_gd)
        except Exception as e:
            _logger.warning("get_toutes_alertes/gestion_deleguee_synthese: %s", e)

    if categorie is None or categorie == 'contrats_fournisseurs':
        try:
            from db.fournisseurs import get_contrats, evaluer_alerte_contrat

            for c in get_contrats(id_societe=id_societe, statut='Actif', archives=False):
                info = evaluer_alerte_contrat(c.get('date_echeance'), c.get('preavis_jours'))
                if not info:
                    continue
                id_bien_c = c.get('id_bien') or ''
                id_societe_c = c.get('id_societe') or (c.get('bien_id_societe') or '')
                nom_rattachement = c.get('bien_nom') if id_bien_c else c.get('societe_nom')
                objet = c.get('objet') or 'contrat'
                if info['severite'] == 'critique':
                    msg = (
                        f"Préavis dépassé — {objet} ({c.get('fournisseur_nom', '?')}) : "
                        f"reconduction tacite en cours, date limite était le {info['date_limite']}"
                    )
                else:
                    msg = (
                        f"Préavis à donner avant le {info['date_limite']} — {objet} "
                        f"({c.get('fournisseur_nom', '?')})"
                    )
                _add(info['severite'], 'contrats_fournisseurs',
                     msg,
                     entite=nom_rattachement or c.get('fournisseur_nom', ''),
                     lien='/fournisseurs',
                     date_ech=info['date_limite'],
                     id_bien=id_bien_c,
                     id_societe=id_societe_c,
                     type_signal='contrat_fournisseur')
        except Exception as e:
            _logger.warning("get_toutes_alertes/contrats_fournisseurs: %s", e)

    masquees = modules.categories_alertes_masquees(coupes)
    if masquees:
        alertes = [a for a in alertes if a['categorie'] not in masquees]

    if severite:
        alertes = [a for a in alertes if a['severite'] == severite]

    ordre_sev = {'critique': 0, 'avertissement': 1, 'info': 2}
    alertes.sort(key=lambda a: (ordre_sev.get(a['severite'], 9), a['categorie']))

    _cache_set(cache_key, alertes)
    return _copier_liste_dicts(alertes)

def compter_alertes_par_categorie(id_societe=None) -> list:
    """Documentation retirée de la version publique."""
    toutes = get_toutes_alertes(id_societe=id_societe)

    par_cat = {}
    for a in toutes:
        cat = a['categorie']
        if cat not in par_cat:
            par_cat[cat] = {'nb': 0, 'severites': set()}
        par_cat[cat]['nb'] += 1
        par_cat[cat]['severites'].add(a['severite'])

    ordre_sev = {'critique': 0, 'avertissement': 1, 'info': 2}
    result = []
    for cle, meta in CATEGORIES_ALERTES.items():
        info = par_cat.get(cle, {'nb': 0, 'severites': set()})
        if info['nb'] == 0:
            continue
        sev_max = min(info['severites'], key=lambda s: ordre_sev.get(s, 9)) if info['severites'] else 'info'
        result.append({
            'cle': cle,
            'label': meta['label'],
            'icone': meta['icone'],
            'nb_alertes': info['nb'],
            'severite_max': sev_max,
        })

    result.sort(key=lambda r: ordre_sev.get(r['severite_max'], 9))
    return result
