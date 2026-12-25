"""Documentation retirée de la version publique."""
from __future__ import annotations

import logging

from db.core import fetchall, fetchone
from db.plancher import annee_plancher
from db.ventilation_loyers import appel_affiche_flux, ventiler_chaine_locataire
from services.rapprochement_engine import (
    SCORE_SEUIL,
    TYPES_FLUX_VALIDES,
    TYPES_ORIGINE_VALIDES,
    calculer_score,
    en_passe_rapprochement,
    _normaliser_texte,
    _extraire_date,
    _extraire_id_flux,
    _extraire_libelle,
    _extraire_montant_centimes,
    _safe_int,
)

_LOGGER = logging.getLogger(__name__)

def _societe_pour_bien(id_bien: str) -> str:
    if not id_bien:
        return ''
    row = fetchone(
        "SELECT id_societe FROM biens WHERE id_bien = ?",
        (id_bien,),
    )
    return (dict(row).get('id_societe') if row else '') or ''

def _societe_pour_locataire(id_locataire: str) -> str:
    if not id_locataire:
        return ''
    row = fetchone(
        "SELECT b.id_societe "
        "FROM locataires l "
        "LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte "
        "WHERE l.id_locataire = ?",
        (id_locataire,),
    )
    return (dict(row).get('id_societe') if row else '') or ''

def _societe_unique_active() -> str:
    rows = fetchall(
        "SELECT id_societe FROM societes WHERE COALESCE(archive, 0) = 0 ORDER BY id_societe"
    ) or []
    ids = [(dict(r).get('id_societe') if r else '') or '' for r in rows]
    ids = [x for x in ids if x]
    if len(ids) == 1:
        return ids[0]
    return ''

def _lire_origine(type_origine: str, id_origine: str):
    """Documentation retirée de la version publique."""
    try:
        if type_origine == 'regularisation':
            row = fetchone(
                "SELECT * FROM regularisations_charges WHERE id_reg = ?",
                (id_origine,),
            )
            return dict(row) if row else None
        if type_origine == 'flux_loyer_attendu':
            row = fetchone(
                "SELECT * FROM flux_financiers WHERE id_transaction = ?",
                (id_origine,),
            )
            return dict(row) if row else None
        if type_origine == 'appel_fonds_syndic':
            row = fetchone(
                "SELECT * FROM depenses WHERE id_depense = ?",
                (id_origine,),
            )
            return dict(row) if row else None
        if type_origine == 'honoraires_gestionnaire':
            row = fetchone(
                "SELECT * FROM versements_gestionnaire WHERE id_versement = ?",
                (id_origine,),
            )
            return dict(row) if row else None
        if type_origine == 'document':
            row = fetchone(
                "SELECT * FROM documents WHERE id_document = ?",
                (id_origine,),
            )
            return dict(row) if row else None
    except Exception as exc:
        _LOGGER.warning(
            "_lire_origine(%s, %s) : %s", type_origine, id_origine, exc
        )
    return None

def resoudre_societes_document(id_document: str, origine_document: dict | None = None) -> dict:
    """Documentation retirée de la version publique."""
    if not id_document:
        return {
            'ok': False,
            'statut': 'a_verifier',
            'id_societe': '',
            'societes': [],
            'message': "document sans identifiant",
        }

    doc = origine_document
    if doc is None:
        row = fetchone(
            "SELECT * FROM documents WHERE id_document = ?",
            (id_document,),
        )
        doc = dict(row) if row else None
    if not doc:
        return {
            'ok': False,
            'statut': 'a_verifier',
            'id_societe': '',
            'societes': [],
            'message': "document introuvable",
        }

    societes = set()
    type_entite = (doc.get('type_entite') or '').strip().lower()
    id_entite = (doc.get('id_entite') or '').strip()

    if type_entite == 'societe' and id_entite:
        societes.add(id_entite)
    elif type_entite == 'bien' and id_entite:
        sid = _societe_pour_bien(id_entite)
        if sid:
            societes.add(sid)
    elif type_entite == 'locataire' and id_entite:
        sid = _societe_pour_locataire(id_entite)
        if sid:
            societes.add(sid)

    sid_bien_direct = _societe_pour_bien((doc.get('id_bien') or '').strip())
    if sid_bien_direct:
        societes.add(sid_bien_direct)

    rows_biens = fetchall(
        "SELECT DISTINCT b.id_societe "
        "FROM document_biens db "
        "JOIN biens b ON b.id_bien = db.id_bien "
        "WHERE db.id_document = ?",
        (id_document,),
    ) or []
    for row in rows_biens:
        sid = (dict(row).get('id_societe') if row else '') or ''
        if sid:
            societes.add(sid)

    rows_loc = fetchall(
        "SELECT DISTINCT b.id_societe "
        "FROM document_locataires dl "
        "JOIN locataires l ON l.id_locataire = dl.id_locataire "
        "JOIN biens b ON b.id_bien = l.id_bien_affecte "
        "WHERE dl.id_document = ?",
        (id_document,),
    ) or []
    for row in rows_loc:
        sid = (dict(row).get('id_societe') if row else '') or ''
        if sid:
            societes.add(sid)

    societes_sorted = sorted(societes)
    if len(societes_sorted) == 1:
        return {
            'ok': True,
            'statut': 'pret',
            'id_societe': societes_sorted[0],
            'societes': societes_sorted,
            'message': '',
        }
    if len(societes_sorted) > 1:
        return {
            'ok': False,
            'statut': 'a_arbitrer',
            'id_societe': '',
            'societes': societes_sorted,
            'message': "document multi-entite, arbitrage requis",
        }
    return {
        'ok': False,
        'statut': 'a_verifier',
        'id_societe': '',
        'societes': [],
        'message': "document sans entite resolue",
    }

def _resoudre_entite_origine(type_origine: str, origine: dict, id_origine: str) -> dict:
    if not origine:
        return {
            'ok': False,
            'statut': 'a_verifier',
            'id_societe': '',
            'message': "origine introuvable",
        }
    if type_origine == 'regularisation':
        sid = _societe_pour_locataire((origine.get('id_locataire') or '').strip())
    elif type_origine == 'flux_loyer_attendu':
        sid = _societe_pour_locataire((origine.get('id_locataire') or '').strip())
    elif type_origine == 'appel_fonds_syndic':
        sid = (origine.get('id_societe') or '').strip()
        if not sid:
            sid = _societe_pour_bien((origine.get('id_bien') or '').strip())
    elif type_origine == 'honoraires_gestionnaire':
        sid = _societe_pour_bien((origine.get('id_bien') or '').strip())
    elif type_origine == 'document':
        return resoudre_societes_document(id_origine, origine)
    else:
        sid = ''

    if sid:
        return {
            'ok': True,
            'statut': 'pret',
            'id_societe': sid,
            'message': '',
        }
    return {
        'ok': False,
        'statut': 'a_verifier',
        'id_societe': '',
        'message': "entite origine non resolue",
    }

def _resoudre_entite_flux(type_flux: str, flux: dict) -> dict:
    if not flux:
        return {
            'ok': False,
            'statut': 'a_verifier',
            'id_societe': '',
            'message': "flux introuvable",
        }

    if type_flux == 'flux_financier':
        sid = _societe_pour_locataire((flux.get('id_locataire') or '').strip())
    elif type_flux == 'depense':
        sid = (flux.get('id_societe') or '').strip()
        if not sid:
            sid = _societe_pour_bien((flux.get('id_bien') or '').strip())
    elif type_flux == 'releve_bancaire':
        sid = (flux.get('id_societe') or '').strip()
        if not sid:
            row = fetchone(
                "SELECT cb.id_societe FROM comptes_bancaires cb WHERE cb.id_compte = ?",
                ((flux.get('id_compte') or '').strip(),),
            )
            sid = (dict(row).get('id_societe') if row else '') or ''
        if not sid:
            id_transaction = (flux.get('id_transaction') or '').strip()
            if id_transaction.startswith('DEP-'):
                row = fetchone(
                    "SELECT id_societe FROM depenses WHERE id_depense = ?",
                    (id_transaction,),
                )
                sid = (dict(row).get('id_societe') if row else '') or ''
            elif id_transaction:
                row = fetchone(
                    "SELECT b.id_societe "
                    "FROM flux_financiers f "
                    "LEFT JOIN locataires l ON l.id_locataire = f.id_locataire "
                    "LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte "
                    "WHERE f.id_transaction = ?",
                    (id_transaction,),
                )
                sid = (dict(row).get('id_societe') if row else '') or ''
        if not sid:
            sid = _societe_unique_active()
    elif type_flux == 'versement_gestionnaire':
        sid = _societe_pour_bien((flux.get('id_bien') or '').strip())
    elif type_flux == 'quittance_importee':
        sid = _societe_pour_bien((flux.get('id_bien') or '').strip())
    else:
        sid = ''

    if sid:
        return {
            'ok': True,
            'statut': 'pret',
            'id_societe': sid,
            'message': '',
        }
    return {
        'ok': False,
        'statut': 'a_verifier',
        'id_societe': '',
        'message': "entite flux non resolue",
    }

def diagnostiquer_origine_rapprochement(type_origine: str, id_origine: str, origine: dict | None = None) -> dict:
    """Documentation retirée de la version publique."""
    if type_origine not in TYPES_ORIGINE_VALIDES:
        return {
            'ok': False,
            'statut': 'a_verifier',
            'id_societe': '',
            'message': f"type_origine invalide: {type_origine!r}",
        }
    if not id_origine:
        return {
            'ok': False,
            'statut': 'a_verifier',
            'id_societe': '',
            'message': "id_origine obligatoire",
        }
    origine_obj = origine if origine is not None else _lire_origine(type_origine, id_origine)
    return _resoudre_entite_origine(type_origine, origine_obj, id_origine)

def _lire_flux(type_flux: str, id_flux: str):
    if type_flux == 'flux_financier':
        row = fetchone(
            "SELECT * FROM flux_financiers WHERE id_transaction = ?",
            (id_flux,),
        )
        return dict(row) if row else None
    if type_flux == 'depense':
        row = fetchone(
            "SELECT * FROM depenses WHERE id_depense = ?",
            (id_flux,),
        )
        return dict(row) if row else None
    if type_flux == 'releve_bancaire':
        row = fetchone(
            "SELECT * FROM releve_bancaire WHERE id_ligne = ?",
            (id_flux,),
        )
        return dict(row) if row else None
    if type_flux == 'versement_gestionnaire':
        row = fetchone(
            "SELECT * FROM versements_gestionnaire WHERE id_versement = ?",
            (id_flux,),
        )
        return dict(row) if row else None
    if type_flux == 'quittance_importee':
        row = fetchone(
            "SELECT * FROM quittances_importees WHERE id_quittance_importee = ?",
            (id_flux,),
        )
        return dict(row) if row else None
    return None

def controler_coherence_origine_flux(
    type_origine: str,
    id_origine: str,
    type_flux: str,
    id_flux: str,
    origine: dict | None = None,
    flux: dict | None = None,
) -> dict:
    """Documentation retirée de la version publique."""
    diag_origine = diagnostiquer_origine_rapprochement(type_origine, id_origine, origine=origine)
    if not diag_origine.get('ok'):
        return {
            'ok': False,
            'statut': diag_origine.get('statut') or 'a_verifier',
            'message': diag_origine.get('message') or "origine invalide",
            'id_societe_origine': diag_origine.get('id_societe') or '',
            'id_societe_flux': '',
        }

    if type_flux not in TYPES_FLUX_VALIDES:
        return {
            'ok': False,
            'statut': 'a_verifier',
            'message': f"type_flux invalide: {type_flux!r}",
            'id_societe_origine': diag_origine.get('id_societe') or '',
            'id_societe_flux': '',
        }
    if not id_flux:
        return {
            'ok': False,
            'statut': 'a_verifier',
            'message': "id_flux obligatoire",
            'id_societe_origine': diag_origine.get('id_societe') or '',
            'id_societe_flux': '',
        }

    flux_obj = flux if flux is not None else _lire_flux(type_flux, id_flux)
    diag_flux = _resoudre_entite_flux(type_flux, flux_obj)
    if not diag_flux.get('ok'):
        return {
            'ok': False,
            'statut': diag_flux.get('statut') or 'a_verifier',
            'message': diag_flux.get('message') or "flux invalide",
            'id_societe_origine': diag_origine.get('id_societe') or '',
            'id_societe_flux': diag_flux.get('id_societe') or '',
        }

    id_societe_origine = (diag_origine.get('id_societe') or '').strip()
    id_societe_flux = (diag_flux.get('id_societe') or '').strip()
    if id_societe_origine != id_societe_flux:
        return {
            'ok': False,
            'statut': 'a_arbitrer',
            'message': "origine et flux de societes differentes",
            'id_societe_origine': id_societe_origine,
            'id_societe_flux': id_societe_flux,
        }

    return {
        'ok': True,
        'statut': 'pret',
        'message': '',
        'id_societe_origine': id_societe_origine,
        'id_societe_flux': id_societe_flux,
    }

def _scan_flux_financier(id_societe: str | None = None):
    """Documentation retirée de la version publique."""
    try:
        sql = (
            "SELECT f.* FROM flux_financiers f "
            "LEFT JOIN locataires l ON l.id_locataire = f.id_locataire "
            "LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte "
            "WHERE (f.archive IS NULL OR f.archive = 0) "
            "  AND substr(f.mois_facturation, 1, 4) >= ? "
        )
        params = [str(annee_plancher())]
        if id_societe:
            sql += " AND b.id_societe = ? "
            params.append(id_societe)
        sql += "ORDER BY f.mois_facturation DESC"
        return [dict(r) for r in fetchall(sql, tuple(params)) or []]
    except Exception:
        try:
            sql = (
                "SELECT f.* FROM flux_financiers f "
                "LEFT JOIN locataires l ON l.id_locataire = f.id_locataire "
                "LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte "
                "WHERE substr(f.mois_facturation, 1, 4) >= ? "
            )
            params = [str(annee_plancher())]
            if id_societe:
                sql += " AND b.id_societe = ? "
                params.append(id_societe)
            sql += "ORDER BY f.mois_facturation DESC"
            return [dict(r) for r in fetchall(sql, tuple(params)) or []]
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (services/rapprochement_propositions.py:_scan_flux_financier) — dette 12d", exc_info=True)
            return []

def _scan_depense(filtre_categorie: str | None = None, id_societe: str | None = None):
    """Documentation retirée de la version publique."""
    try:
        sql = (
            "SELECT * FROM depenses "
            "WHERE (archive IS NULL OR archive = 0) "
            "  AND substr(date_depense, 1, 4) >= ? "
        )
        params = [str(annee_plancher())]
        if id_societe:
            sql += " AND id_societe = ? "
            params.append(id_societe)
        if filtre_categorie == 'AF_SYNDIC':
            sql += " AND (categorie = 'Charges de copropriete' OR categorie = 'Charges de copropriété') "
        sql += "ORDER BY date_depense DESC"
        return [dict(r) for r in fetchall(sql, tuple(params)) or []]
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (services/rapprochement_propositions.py:_scan_depense) — dette 12d", exc_info=True)
        return []

def _scan_releve_bancaire(sens: str | None = None, id_societe: str | None = None):
    """Documentation retirée de la version publique."""
    try:
        sql = (
            "SELECT * FROM releve_bancaire "
            "WHERE substr(date_operation, 1, 4) >= ? "
        )
        params = [str(annee_plancher())]
        if id_societe:
            sql += " AND (COALESCE(id_societe, '') = ? OR COALESCE(id_societe, '') = '') "
            params.append(id_societe)
        if sens == 'credit':
            sql += " AND montant > 0 "
        elif sens == 'debit':
            sql += " AND montant < 0 "
        sql += "ORDER BY date_operation DESC"
        return [dict(r) for r in fetchall(sql, tuple(params)) or []]
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (services/rapprochement_propositions.py:_scan_releve_bancaire) — dette 12d", exc_info=True)
        return []

def _scan_versement_gestionnaire(id_societe: str | None = None):
    """Documentation retirée de la version publique."""
    try:
        sql = (
            "SELECT vg.* FROM versements_gestionnaire vg "
            "LEFT JOIN biens b ON b.id_bien = vg.id_bien "
            "WHERE substr(vg.date_versement, 1, 4) >= ? "
        )
        params = [str(annee_plancher())]
        if id_societe:
            sql += " AND b.id_societe = ? "
            params.append(id_societe)
        sql += "ORDER BY vg.date_versement DESC"
        return [dict(r) for r in fetchall(sql, tuple(params)) or []]
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (services/rapprochement_propositions.py:_scan_versement_gestionnaire) — dette 12d", exc_info=True)
        return []

def _scan_quittance_importee(id_societe: str | None = None):
    """Documentation retirée de la version publique."""
    try:
        sql = (
            "SELECT qi.* FROM quittances_importees qi "
            "LEFT JOIN biens b ON b.id_bien = qi.id_bien "
            "WHERE substr(qi.mois_couvert, 1, 4) >= ? "
        )
        params = [str(annee_plancher())]
        if id_societe:
            sql += " AND b.id_societe = ? "
            params.append(id_societe)
        sql += "ORDER BY qi.mois_couvert DESC"
        return [dict(r) for r in fetchall(sql, tuple(params)) or []]
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (services/rapprochement_propositions.py:_scan_quittance_importee) — dette 12d", exc_info=True)
        return []

def _sources_pour_type_origine(type_origine: str, id_societe: str):
    """Documentation retirée de la version publique."""
    if type_origine == 'regularisation':
        return [
            ('flux_financier', lambda: _scan_flux_financier(id_societe=id_societe)),
            ('depense', lambda: _scan_depense(id_societe=id_societe)),
            ('releve_bancaire', lambda: _scan_releve_bancaire(id_societe=id_societe)),
            ('versement_gestionnaire', lambda: _scan_versement_gestionnaire(id_societe=id_societe)),
            ('quittance_importee', lambda: _scan_quittance_importee(id_societe=id_societe)),
        ]
    if type_origine == 'flux_loyer_attendu':
        return [
            ('releve_bancaire', lambda: _scan_releve_bancaire(sens='credit', id_societe=id_societe)),
            ('quittance_importee', lambda: _scan_quittance_importee(id_societe=id_societe)),
        ]
    if type_origine == 'appel_fonds_syndic':
        return [
            ('releve_bancaire', lambda: _scan_releve_bancaire(sens='debit', id_societe=id_societe)),
        ]
    if type_origine == 'honoraires_gestionnaire':
        return [
            ('releve_bancaire', lambda: _scan_releve_bancaire(sens='debit', id_societe=id_societe)),
        ]
    if type_origine == 'document':
        return [
            ('flux_financier', lambda: _scan_flux_financier(id_societe=id_societe)),
            ('depense', lambda: _scan_depense(id_societe=id_societe)),
            ('releve_bancaire', lambda: _scan_releve_bancaire(id_societe=id_societe)),
        ]
    return []

def _deja_lies(type_origine: str, id_origine: str):
    """Documentation retirée de la version publique."""
    try:
        rows = fetchall(
            "SELECT type_flux, id_flux FROM rapprochements "
            "WHERE type_origine = ? AND id_origine = ?",
            (type_origine, id_origine),
        ) or []
    except Exception:
        try:
            rows = fetchall(
                "SELECT type_flux, id_flux FROM rapprochements "
                "WHERE id_origine = ?",
                (id_origine,),
            ) or []
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (services/rapprochement_propositions.py:_deja_lies) — dette 12d", exc_info=True)
            return set()
    return {(r['type_flux'], r['id_flux']) for r in rows}

@en_passe_rapprochement
def proposer_pour_origine(type_origine: str, id_origine: str) -> list:
    """Documentation retirée de la version publique."""
    if type_origine not in TYPES_ORIGINE_VALIDES:
        _LOGGER.warning("proposer_pour_origine : type_origine inconnu %r", type_origine)
        return []
    if not id_origine:
        return []

    origine = _lire_origine(type_origine, id_origine)
    if not origine:
        _LOGGER.info(
            "proposer_pour_origine : origine introuvable %s/%s",
            type_origine, id_origine,
        )
        return []

    diag_origine = diagnostiquer_origine_rapprochement(type_origine, id_origine, origine=origine)
    if not diag_origine.get('ok'):
        _LOGGER.info(
            "proposer_pour_origine : origine %s/%s refusee (%s)",
            type_origine, id_origine, diag_origine.get('message') or '',
        )
        return []

    id_societe_ref = (diag_origine.get('id_societe') or '').strip()
    deja = _deja_lies(type_origine, id_origine)

    candidats = []
    for type_flux, scanner in _sources_pour_type_origine(type_origine, id_societe_ref):
        if type_flux not in TYPES_FLUX_VALIDES:
            continue
        try:
            lignes = scanner() or []
        except Exception as exc:
            _LOGGER.warning(
                "proposer_pour_origine : erreur scan %s : %s", type_flux, exc
            )
            continue
        for flux in lignes:
            id_flux = _extraire_id_flux(flux, type_flux)
            if not id_flux:
                continue
            if (type_flux, id_flux) in deja:
                continue
            diag = controler_coherence_origine_flux(
                type_origine,
                id_origine,
                type_flux,
                id_flux,
                origine=origine,
                flux=flux,
            )
            if not diag.get('ok'):
                continue
            score = calculer_score(origine, type_origine, flux, type_flux)
            if score < SCORE_SEUIL:
                continue
            candidats.append({
                'type_flux': type_flux,
                'id_flux': id_flux,
                'montant_centimes': _extraire_montant_centimes(flux, type_flux),
                'score': score,
                'libelle': _extraire_libelle(flux, type_flux),
                'date_flux': _extraire_date(flux, type_flux),
            })

    candidats.sort(key=lambda c: c['score'], reverse=True)
    return candidats

def libelle_origine(type_origine: str, origine: dict) -> str:
    """Documentation retirée de la version publique."""
    if not origine:
        return f"{type_origine}"
    if type_origine == 'regularisation':
        annee = origine.get('annee') or ''
        idr = origine.get('id_reg') or ''
        return f"Regularisation {annee} (ref {idr})".strip()
    if type_origine == 'flux_loyer_attendu':
        mois = origine.get('mois_facturation') or ''
        idl = origine.get('id_locataire') or ''
        return f"Loyer attendu {mois} - locataire {idl}".strip()
    if type_origine == 'appel_fonds_syndic':
        date_dep = origine.get('date_depense') or ''
        montant = _safe_int(origine.get('montant'))
        return f"Appel de fonds syndic du {date_dep} ({montant / 100:.2f} EUR)".strip()
    if type_origine == 'honoraires_gestionnaire':
        date_v = origine.get('date_versement') or ''
        nom = origine.get('gestionnaire_nom') or ''
        return f"Versement gestionnaire {nom} du {date_v}".strip()
    if type_origine == 'document':
        nom = origine.get('nom_fichier') or origine.get('id_document') or ''
        return f"Document {nom}".strip()
    return type_origine

FENETRE_CANDIDATES_JOURS = 60
NB_CANDIDATES_MAX = 10

_MOIS_FR = ('janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet',
            'août', 'septembre', 'octobre', 'novembre', 'décembre')

_SQL_LIGNE_LIBRE = (
    "NOT EXISTS (SELECT 1 FROM rapprochements r "
    "            WHERE r.type_flux = 'releve_bancaire' AND r.id_flux = rb.id_ligne) "
    "AND COALESCE(rb.statut, '') NOT LIKE 'Rapproch%' "
    "AND COALESCE(rb.id_transaction, '') = '' "
    "AND COALESCE(rb.id_transaction_matched, '') = '' "
)

_SQL_SOCIETE_LIGNE = "COALESCE(NULLIF(rb.id_societe, ''), cb.id_societe, '')"

def mois_en_clair(mois: str) -> str:
    """Documentation retirée de la version publique."""
    mois = (mois or '').strip()
    if len(mois) >= 7 and mois[4] == '-' and mois[:4].isdigit() and mois[5:7].isdigit():
        n = int(mois[5:7])
        if 1 <= n <= 12:
            return f"{_MOIS_FR[n - 1]} {mois[:4]}"
    return mois

def date_en_clair(iso: str) -> str:
    """Documentation retirée de la version publique."""
    iso = (iso or '').strip()[:10]
    if len(iso) == 10 and iso[4] == '-' and iso[7] == '-':
        return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"
    return iso

def ligne_releve_libre(id_ligne: str) -> bool:
    """Documentation retirée de la version publique."""
    if not (id_ligne or '').strip():
        return False
    row = fetchone(
        "SELECT rb.id_ligne FROM releve_bancaire rb "
        "WHERE rb.id_ligne = ? AND " + _SQL_LIGNE_LIBRE,
        (id_ligne,),
    )
    return bool(row)

def decrire_origine(type_origine: str, origine: dict) -> dict:
    """Documentation retirée de la version publique."""
    carte = _decrire_origine(type_origine, origine)
    carte['date_fr'] = date_en_clair(carte.get('date'))
    return carte

def _decrire_origine(type_origine: str, origine: dict) -> dict:
    """Documentation retirée de la version publique."""
    origine = origine or {}
    carte = {'titre': '', 'details': [], 'attendu': None, 'encaisse': None,
             'reste': None, 'date': '', 'sens': None}
    if type_origine == 'flux_loyer_attendu':
        loc = fetchone(
            "SELECT l.identite_complete, b.adresse_complete "
            "FROM locataires l LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte "
            "WHERE l.id_locataire = ?",
            (origine.get('id_locataire') or '',),
        )
        loc = dict(loc) if loc else {}
        nom = loc.get('identite_complete') or origine.get('id_locataire') or 'locataire inconnu'
        morceaux = [f"Loyer de {mois_en_clair(origine.get('mois_facturation') or '')}".strip(), nom]
        if loc.get('adresse_complete'):
            morceaux.append(loc['adresse_complete'])
        carte['titre'] = ' — '.join(morceaux)

        attendu = appel_affiche_flux(origine)
        ventilation = ventiler_chaine_locataire(origine.get('id_locataire'))
        ligne = next((m for m in (ventilation.mois if ventilation else ())
                      if m.id_transaction == origine.get('id_transaction')), None)
        encaisse = ligne.impute if ligne else _safe_int(origine.get('total_encaisse_reel'))
        mois = origine.get('mois_facturation') or ''
        carte.update(attendu=attendu, encaisse=encaisse, reste=ligne.reste_loyer if ligne else None,
                     date=origine.get('date_encaissement') or (mois + '-01' if len(mois) == 7 else ''),
                     sens='credit')
        return carte
    if type_origine == 'appel_fonds_syndic':
        carte['titre'] = ("Appel de fonds du syndic — "
                          + (origine.get('fournisseur') or origine.get('libelle') or 'fournisseur non renseigné'))
        carte['details'] = [('Fournisseur', origine.get('fournisseur') or '—'),
                            ('Catégorie', origine.get('categorie') or '—')]
        carte.update(attendu=abs(_safe_int(origine.get('montant'))),
                     date=origine.get('date_depense') or '', sens='debit')
        return carte
    if type_origine == 'honoraires_gestionnaire':
        carte['titre'] = ("Honoraires du gestionnaire — "
                          + (origine.get('gestionnaire_nom') or 'gestionnaire non renseigné'))
        carte.update(attendu=abs(_safe_int(origine.get('honoraires_gestionnaire'))),
                     date=origine.get('date_versement') or '', sens='debit')
        return carte
    if type_origine == 'document':
        carte['titre'] = "Document — " + (origine.get('nom_fichier') or origine.get('id_document') or '')
        carte.update(date=(origine.get('date_document') or origine.get('date_creation') or '')[:10])
        return carte
    carte['titre'] = type_origine
    return carte

def lister_lignes_candidates(sens, id_societe: str, date_pivot: str, attendu,
                             fenetre_jours: int = FENETRE_CANDIDATES_JOURS,
                             limite: int = NB_CANDIDATES_MAX) -> list:
    """Documentation retirée de la version publique."""
    from datetime import timedelta
    from services.rapprochement_engine import _parse_iso
    pivot = _parse_iso(date_pivot)
    if not pivot or not (id_societe or '').strip():
        return []
    debut = (pivot - timedelta(days=fenetre_jours)).isoformat()
    fin = (pivot + timedelta(days=fenetre_jours)).isoformat()
    sql = (
        "SELECT rb.id_ligne, rb.date_operation, rb.libelle, rb.montant "
        "FROM releve_bancaire rb "
        "LEFT JOIN comptes_bancaires cb ON cb.id_compte = rb.id_compte "
        "WHERE " + _SQL_SOCIETE_LIGNE + " = ? "
        "  AND " + _SQL_LIGNE_LIBRE +
        "  AND substr(rb.date_operation, 1, 4) >= ? "
        "  AND substr(rb.date_operation, 1, 10) BETWEEN ? AND ? "
    )
    if sens == 'credit':
        sql += " AND rb.montant > 0 "
    elif sens == 'debit':
        sql += " AND rb.montant < 0 "
    else:
        sql += " AND rb.montant != 0 "
    rows = fetchall(sql, (id_societe, str(annee_plancher()), debut, fin)) or []
    attendu = abs(_safe_int(attendu))
    candidates = []
    for r in rows:
        r = dict(r)
        date_ligne = _parse_iso(r.get('date_operation'))
        if not date_ligne:
            continue
        montant = abs(_safe_int(r.get('montant')))
        candidates.append({
            'id_ligne': r['id_ligne'],
            'date_operation': (r.get('date_operation') or '')[:10],
            'date_fr': date_en_clair(r.get('date_operation')),
            'libelle': r.get('libelle') or '',
            'montant_centimes': montant,
            'ecart_centimes': montant - attendu,
            '_cle': (abs(montant - attendu), abs((date_ligne - pivot).days), r['id_ligne']),
        })
    candidates.sort(key=lambda c: c['_cle'])
    for c in candidates:
        del c['_cle']
    return candidates[:limite]

SEUIL_RATTACHEMENT_BIEN_PRET = 70
_MOTS_ADRESSE_IGNORES = {
    'rue', 'avenue', 'av', 'boulevard', 'bd', 'chemin', 'impasse', 'allee',
    'place', 'route', 'residence', 'appartement', 'apt', 'lot', 'les', 'des',
    'le', 'la', 'de', 'du',
}

def _as_dict(row) -> dict:
    return dict(row) if row else {}

def _texte_depense(depense: dict) -> str:
    return " ".join([
        str(depense.get('libelle') or ''),
        str(depense.get('fournisseur') or ''),
        str(depense.get('reference') or ''),
        str(depense.get('notes') or ''),
    ])

def _mots_significatifs(texte: str, taille_min: int = 4) -> list[str]:
    mots = []
    for mot in _normaliser_texte(texte).split():
        if len(mot) >= taille_min and mot not in _MOTS_ADRESSE_IGNORES:
            mots.append(mot)
    return mots

def _nom_present_dans_depense(nom: str, texte_normalise: str) -> bool:
    mots = _mots_significatifs(nom, taille_min=3)
    return bool(mots) and all(mot in texte_normalise for mot in mots)

def _adresse_presente_dans_depense(adresse: str, texte_normalise: str) -> bool:
    mots = _mots_significatifs(adresse, taille_min=4)
    if len(mots) < 2:
        return False
    return sum(1 for mot in mots if mot in texte_normalise) >= 2

def _lister_biens_societe(id_societe: str) -> list[dict]:
    if not id_societe:
        return []
    try:
        rows = fetchall(
            """
            SELECT b.id_bien, b.id_societe, b.adresse_complete, b.type_lot,
                   COALESCE(s.nom_societe, '') AS nom_societe
            FROM biens b
            LEFT JOIN societes s ON s.id_societe = b.id_societe
            WHERE b.id_societe = ?
              AND COALESCE(b.archive, 0) = 0
            ORDER BY b.id_bien
            """,
            (id_societe,),
        ) or []
    except Exception:
        rows = fetchall(
            """
            SELECT b.id_bien, b.id_societe, b.adresse_complete, b.type_lot,
                   COALESCE(s.nom_societe, '') AS nom_societe
            FROM biens b
            LEFT JOIN societes s ON s.id_societe = b.id_societe
            WHERE b.id_societe = ?
            ORDER BY b.id_bien
            """,
            (id_societe,),
        ) or []
    return [_as_dict(r) for r in rows]

def _compter_historique_depenses(depense: dict, mode: str) -> dict[str, int]:
    id_societe = (depense.get('id_societe') or '').strip()
    if not id_societe:
        return {}

    conditions = [
        "id_societe = ?",
        "COALESCE(id_bien, '') != ''",
        "COALESCE(archive, 0) = 0",
    ]
    params = [id_societe]
    if mode == 'reference_fournisseur':
        reference = (depense.get('reference') or '').strip()
        fournisseur = (depense.get('fournisseur') or '').strip()
        if not reference or not fournisseur:
            return {}
        conditions.extend([
            "COALESCE(reference, '') = ?",
            "COALESCE(fournisseur, '') = ?",
        ])
        params.extend([reference, fournisseur])
    elif mode == 'fournisseur_categorie':
        fournisseur = (depense.get('fournisseur') or '').strip()
        categorie = (depense.get('categorie') or '').strip()
        if not fournisseur or not categorie:
            return {}
        conditions.extend([
            "COALESCE(fournisseur, '') = ?",
            "COALESCE(categorie, '') = ?",
        ])
        params.extend([fournisseur, categorie])
    else:
        return {}

    try:
        rows = fetchall(
            f"""
            SELECT id_bien, COUNT(*) AS nb
            FROM depenses
            WHERE {' AND '.join(conditions)}
            GROUP BY id_bien
            """,
            tuple(params),
        ) or []
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (services/rapprochement_propositions.py:_compter_historique_depenses) — dette 12d", exc_info=True)
        return {}
    return {
        (r.get('id_bien') or ''): int(r.get('nb') or 0)
        for r in rows
        if r.get('id_bien')
    }

def _tiers_actifs_par_bien(id_societe: str) -> dict[str, list[dict]]:
    tiers: dict[str, list[dict]] = {}
    if not id_societe:
        return tiers
    requetes = [
        (
            'syndic',
            """
            SELECT bs.id_bien, sy.nom
            FROM bien_syndics bs
            JOIN biens b ON b.id_bien = bs.id_bien
            JOIN syndics sy ON sy.id_syndic = bs.id_syndic
            WHERE b.id_societe = ?
              AND (bs.date_fin IS NULL OR bs.date_fin = '')
            """,
        ),
        (
            'gestionnaire',
            """
            SELECT bg.id_bien, g.nom
            FROM bien_gestionnaires bg
            JOIN biens b ON b.id_bien = bg.id_bien
            JOIN gestionnaires g ON g.id_gestionnaire = bg.id_gestionnaire
            WHERE b.id_societe = ?
              AND (bg.date_fin_mandat IS NULL OR bg.date_fin_mandat = '')
            """,
        ),
    ]
    for type_tiers, sql in requetes:
        try:
            rows = fetchall(sql, (id_societe,)) or []
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (services/rapprochement_propositions.py:_tiers_actifs_par_bien) — dette 12d", exc_info=True)
            continue
        for row in rows:
            id_bien = (row.get('id_bien') or '').strip()
            nom = (row.get('nom') or '').strip()
            if id_bien and nom:
                tiers.setdefault(id_bien, []).append({
                    'type': type_tiers,
                    'nom': nom,
                })
    return tiers

def _evaluer_bien_pour_depense(
    depense: dict,
    bien: dict,
    nb_biens_societe: int,
    historique_reference: dict[str, int],
    historique_fournisseur: dict[str, int],
    tiers_par_bien: dict[str, list[dict]],
    texte_normalise: str,
) -> dict:
    id_bien = (bien.get('id_bien') or '').strip()
    score = 20
    raisons = ["meme societe que la depense"]

    if nb_biens_societe == 1:
        score += 55
        raisons.append("seul bien actif de cette societe")

    nb_ref = historique_reference.get(id_bien, 0)
    if nb_ref:
        score += 45
        raisons.append("meme reference et meme fournisseur deja rattaches a ce bien")

    nb_fourn = historique_fournisseur.get(id_bien, 0)
    if nb_fourn:
        score += min(35, 20 + nb_fourn * 5)
        raisons.append("historique fournisseur/categorie sur ce bien")

    id_bien_norm = _normaliser_texte(id_bien)
    if id_bien_norm and id_bien_norm in texte_normalise:
        score += 40
        raisons.append("identifiant du bien mentionne dans la depense")

    if _adresse_presente_dans_depense(bien.get('adresse_complete') or '', texte_normalise):
        score += 35
        raisons.append("adresse du bien retrouvee dans les informations de depense")

    for tiers in tiers_par_bien.get(id_bien, []):
        if _nom_present_dans_depense(tiers.get('nom') or '', texte_normalise):
            score += 35
            raisons.append(f"{tiers['type']} actif du bien mentionne")
            break

    return {
        'id_bien': id_bien,
        'adresse_complete': bien.get('adresse_complete') or '',
        'nom_societe': bien.get('nom_societe') or '',
        'score': min(score, 100),
        'raisons': raisons,
        'preuves': raisons,
        'raison': "; ".join(raisons),
    }

def _proposition_rattachement_bien(
    id_depense: str,
    statut: str,
    raison: str,
    candidat: dict | None = None,
    candidats: list[dict] | None = None,
    ambiguite: str = "",
    preuves: list[str] | None = None,
    action_humaine: str = "",
) -> dict:
    candidats = candidats or []
    meilleur_candidat = candidat or (candidats[0] if candidats else None)
    score = meilleur_candidat.get('score') if meilleur_candidat else None
    preuves_affichees = preuves
    if preuves_affichees is None and meilleur_candidat:
        preuves_affichees = meilleur_candidat.get('preuves') or meilleur_candidat.get('raisons') or []
    if preuves_affichees is None:
        preuves_affichees = []

    if not ambiguite:
        if statut == 'pret':
            ambiguite = "proposition univoque: candidat nettement prioritaire"
        elif statut == 'a_verifier':
            ambiguite = "preuve insuffisante ou conflit de candidats"
        elif statut == 'deja_rattache':
            ambiguite = "aucune action de rattachement attendue"

    if not action_humaine:
        if statut == 'pret':
            action_humaine = "validation humaine obligatoire avant ecriture"
        elif statut == 'a_verifier':
            action_humaine = "verification manuelle requise hors validation assistee"
        else:
            action_humaine = "aucune validation automatique"

    return {
        'id_depense': id_depense,
        'statut': statut,
        'raison': raison,
        'ambiguite': ambiguite,
        'preuves': preuves_affichees,
        'action_humaine': action_humaine,
        'score': score,
        'candidat': candidat,
        'meilleur_candidat': meilleur_candidat,
        'candidats': candidats,
    }

def proposer_rattachement_bien_depense(depense: dict | str) -> dict:
    """Documentation retirée de la version publique."""
    if isinstance(depense, str):
        row = fetchone("SELECT * FROM depenses WHERE id_depense = ?", (depense,))
        depense_dict = _as_dict(row)
    else:
        depense_dict = _as_dict(depense)

    id_depense = (depense_dict.get('id_depense') or '').strip()
    id_bien_actuel = (depense_dict.get('id_bien') or '').strip()
    id_societe = (depense_dict.get('id_societe') or '').strip()
    if not depense_dict:
        return _proposition_rattachement_bien(
            id_depense,
            'a_verifier',
            "depense introuvable",
            ambiguite="aucune depense a analyser",
        )
    if id_bien_actuel:
        return _proposition_rattachement_bien(
            id_depense,
            'deja_rattache',
            "depense deja rattachee a un bien",
        )
    if not id_societe:
        return _proposition_rattachement_bien(
            id_depense,
            'a_verifier',
            "societe absente: aucune proposition de bien",
            ambiguite="societe non resolue",
        )

    biens = _lister_biens_societe(id_societe)
    if not biens:
        return _proposition_rattachement_bien(
            id_depense,
            'a_verifier',
            "aucun bien actif trouve pour cette societe",
            ambiguite="aucun candidat disponible",
        )

    texte_normalise = _normaliser_texte(_texte_depense(depense_dict))
    historique_reference = _compter_historique_depenses(depense_dict, 'reference_fournisseur')
    historique_fournisseur = _compter_historique_depenses(depense_dict, 'fournisseur_categorie')
    tiers_par_bien = _tiers_actifs_par_bien(id_societe)
    candidats = [
        _evaluer_bien_pour_depense(
            depense_dict,
            bien,
            len(biens),
            historique_reference,
            historique_fournisseur,
            tiers_par_bien,
            texte_normalise,
        )
        for bien in biens
    ]
    candidats.sort(key=lambda c: (c['score'], c['id_bien']), reverse=True)
    top = candidats[0]
    second_score = candidats[1]['score'] if len(candidats) > 1 else -1

    if top['score'] < SEUIL_RATTACHEMENT_BIEN_PRET:
        return _proposition_rattachement_bien(
            id_depense,
            'a_verifier',
            "preuves insuffisantes pour proposer un bien unique",
            candidats=candidats[:3],
            ambiguite=f"meilleur score {top['score']}/100 sous le seuil {SEUIL_RATTACHEMENT_BIEN_PRET}",
        )
    if second_score >= top['score'] - 10:
        return _proposition_rattachement_bien(
            id_depense,
            'a_verifier',
            "plusieurs biens plausibles: validation manuelle hors file requise",
            candidats=candidats[:3],
            ambiguite=f"ecart de {top['score'] - second_score} point(s) avec le candidat suivant",
        )

    ambiguite = "aucun candidat concurrent" if second_score < 0 else (
        f"ecart de {top['score'] - second_score} point(s) avec le candidat suivant"
    )
    return _proposition_rattachement_bien(
        id_depense,
        'pret',
        top['raison'],
        candidat=top,
        candidats=candidats[:3],
        ambiguite=ambiguite,
    )

def compter_depenses_sans_bien(id_societe: str | None = None) -> int:
    conditions = [
        "COALESCE(archive, 0) = 0",
        "COALESCE(id_bien, '') = ''",

        "NOT (COALESCE(montant, 0) = 0 AND id_facture_repartie IS NOT NULL)",
    ]
    params = []
    if id_societe:
        conditions.append("id_societe = ?")
        params.append(id_societe)
    try:
        row = fetchone(
            f"SELECT COUNT(*) AS nb FROM depenses WHERE {' AND '.join(conditions)}",
            tuple(params),
        )
        return int((row or {}).get('nb') or 0)
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (services/rapprochement_propositions.py:compter_depenses_sans_bien) — dette 12d", exc_info=True)
        return 0
