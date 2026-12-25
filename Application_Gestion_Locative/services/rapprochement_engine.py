"""Documentation retirée de la version publique."""
from __future__ import annotations

import contextlib
import contextvars
import functools
import logging
import re
import unicodedata
from datetime import date, datetime

from db.core import fetchall, fetchone
from db.quittances_presentation import numeros_imprimes_mensuels, remplacer_numeros_imprimes
from db.ventilation_loyers import appel_affiche_flux

_LOGGER = logging.getLogger(__name__)

TOLERANCE_PCT = 0.02
SCORE_SEUIL   = 70

TYPES_FLUX_VALIDES = {
    'flux_financier',
    'depense',
    'releve_bancaire',
    'versement_gestionnaire',
    'quittance_importee',
}

TYPES_ORIGINE_VALIDES = {
    'regularisation',
    'flux_loyer_attendu',
    'appel_fonds_syndic',
    'honoraires_gestionnaire',
    'document',
}

def _normaliser_texte(texte) -> str:
    """Documentation retirée de la version publique."""
    texte = unicodedata.normalize('NFD', str(texte or ''))
    texte = ''.join(c for c in texte if unicodedata.category(c) != 'Mn')
    texte = re.sub(r'[^a-zA-Z0-9\s]', ' ', texte)
    return ' '.join(texte.lower().split())

def _parse_iso(date_str):
    """Documentation retirée de la version publique."""
    if not date_str:
        return None
    try:
        if 'T' in str(date_str):
            return datetime.fromisoformat(str(date_str)).date()
        return date.fromisoformat(str(date_str)[:10])
    except (ValueError, TypeError):
        return None

def _safe_int(val) -> int:
    """Documentation retirée de la version publique."""
    if val is None:
        return 0
    try:
        return int(val)
    except (TypeError, ValueError):
        try:
            return int(float(val))
        except (TypeError, ValueError):
            return 0

def _extraire_montant_centimes(flux: dict, type_flux: str) -> int:
    """Documentation retirée de la version publique."""
    if type_flux == 'flux_financier':
        return abs(appel_affiche_flux(flux))
    if type_flux == 'depense':
        return abs(_safe_int(flux.get('montant')))
    if type_flux == 'releve_bancaire':
        return abs(_safe_int(flux.get('montant')))
    if type_flux == 'versement_gestionnaire':
        return abs(_safe_int(flux.get('montant_net_recu')))
    if type_flux == 'quittance_importee':
        return abs(_safe_int(flux.get('montant_total')))
    return 0

def _extraire_date(flux: dict, type_flux: str) -> str:
    """Documentation retirée de la version publique."""
    if type_flux == 'flux_financier':
        mois = flux.get('mois_facturation') or ''
        return mois + '-01' if len(mois) == 7 else ''
    if type_flux == 'depense':
        return flux.get('date_depense') or ''
    if type_flux == 'releve_bancaire':
        return flux.get('date_operation') or ''
    if type_flux == 'versement_gestionnaire':
        return flux.get('date_versement') or ''
    if type_flux == 'quittance_importee':
        mois = flux.get('mois_couvert') or ''
        return mois + '-01' if len(mois) == 7 else ''
    return ''

def _extraire_libelle(flux: dict, type_flux: str) -> str:
    """Documentation retirée de la version publique."""
    if type_flux == 'flux_financier':
        return flux.get('notes_paiement') or ''
    if type_flux == 'depense':
        return (flux.get('libelle') or '') + ' ' + (flux.get('fournisseur') or '')
    if type_flux == 'releve_bancaire':
        return flux.get('libelle') or ''
    if type_flux == 'versement_gestionnaire':
        return flux.get('gestionnaire_nom') or ''
    if type_flux == 'quittance_importee':
        return (flux.get('emetteur') or '') + ' ' + (flux.get('notes') or '')
    return ''

def _extraire_reference(flux: dict, type_flux: str) -> str:
    """Documentation retirée de la version publique."""
    if type_flux == 'flux_financier':
        return flux.get('numero_quittance') or ''
    if type_flux == 'depense':
        return flux.get('reference') or ''
    if type_flux == 'releve_bancaire':
        return flux.get('reference_banque') or ''
    if type_flux == 'versement_gestionnaire':
        return flux.get('id_versement') or ''
    if type_flux == 'quittance_importee':
        return flux.get('numero_externe') or ''
    return ''

def _extraire_id_bien(flux: dict, type_flux: str) -> str:
    """Documentation retirée de la version publique."""
    if type_flux == 'flux_financier':

        return ''
    if type_flux in ('depense', 'versement_gestionnaire', 'quittance_importee'):
        return flux.get('id_bien') or ''
    return ''

def _extraire_id_flux(flux: dict, type_flux: str) -> str:
    """Documentation retirée de la version publique."""
    if type_flux == 'flux_financier':
        return flux.get('id_transaction') or ''
    if type_flux == 'depense':
        return flux.get('id_depense') or ''
    if type_flux == 'releve_bancaire':
        return flux.get('id_ligne') or ''
    if type_flux == 'versement_gestionnaire':
        return flux.get('id_versement') or ''
    if type_flux == 'quittance_importee':
        return flux.get('id_quittance_importee') or ''
    return ''

def _extraire_montant_origine(origine: dict, type_origine: str) -> int:
    """Documentation retirée de la version publique."""
    if type_origine == 'regularisation':
        return _safe_int(origine.get('total_decompte_syndic'))
    if type_origine == 'flux_loyer_attendu':

        return appel_affiche_flux(origine)
    if type_origine == 'appel_fonds_syndic':

        return _safe_int(origine.get('montant'))
    if type_origine == 'honoraires_gestionnaire':

        return _safe_int(origine.get('honoraires_gestionnaire'))
    if type_origine == 'document':

        return _safe_int(origine.get('montant_centimes'))
    return 0

def _extraire_date_origine(origine: dict, type_origine: str) -> str:
    """Documentation retirée de la version publique."""
    if type_origine == 'regularisation':
        return origine.get('date_envoi_decompte') or ''
    if type_origine == 'flux_loyer_attendu':
        mois = origine.get('mois_facturation') or ''
        return mois + '-01' if len(mois) == 7 else ''
    if type_origine == 'appel_fonds_syndic':
        return origine.get('date_depense') or ''
    if type_origine == 'honoraires_gestionnaire':
        return origine.get('date_versement') or ''
    if type_origine == 'document':
        return (origine.get('date_document')
                or origine.get('date_creation')
                or '')
    return ''

def _extraire_id_bien_origine(origine: dict, type_origine: str) -> str:
    """Documentation retirée de la version publique."""
    if type_origine == 'regularisation':

        return ''
    if type_origine == 'flux_loyer_attendu':

        id_loc = origine.get('id_locataire') or ''
        if not id_loc:
            return ''
        try:
            row = fetchone(
                "SELECT id_bien_affecte FROM locataires WHERE id_locataire = ?",
                (id_loc,),
            )
            if row:
                return row.get('id_bien_affecte') or ''
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (services/rapprochement_engine.py:_extraire_id_bien_origine) — dette 12d", exc_info=True)
            return ''
        return ''
    if type_origine in ('appel_fonds_syndic', 'honoraires_gestionnaire'):
        return origine.get('id_bien') or ''
    if type_origine == 'document':
        return origine.get('id_bien') or ''
    return ''

def _extraire_libelle_origine(origine: dict, type_origine: str) -> str:
    """Documentation retirée de la version publique."""
    if type_origine == 'regularisation':
        return origine.get('notes') or ''
    if type_origine == 'flux_loyer_attendu':
        return origine.get('numero_quittance') or origine.get('notes_paiement') or ''
    if type_origine == 'appel_fonds_syndic':
        return origine.get('reference') or origine.get('notes') or ''
    if type_origine == 'honoraires_gestionnaire':
        return origine.get('id_versement') or ''
    if type_origine == 'document':
        return origine.get('reference') or origine.get('notes') or ''
    return ''

_TYPES_FLUX_REFERENCE_STOCKEE = ('flux_financier', 'versement_gestionnaire')

_NUMEROS_DE_LA_PASSE = contextvars.ContextVar('numeros_quittance_de_la_passe', default=None)

def _minuscules_comme_sqlite(texte: str) -> str:
    """Documentation retirée de la version publique."""
    return ''.join(c.lower() if c.isascii() else c for c in texte)

@contextlib.contextmanager
def passe_rapprochement():
    """Documentation retirée de la version publique."""
    if _NUMEROS_DE_LA_PASSE.get() is not None:
        yield
        return
    lignes = fetchall("SELECT DISTINCT lower(numero_quittance) AS n FROM flux_financiers WHERE numero_quittance IS NOT NULL")
    jeton = _NUMEROS_DE_LA_PASSE.set({ligne['n'] for ligne in lignes})
    try:
        yield
    finally:
        _NUMEROS_DE_LA_PASSE.reset(jeton)

def en_passe_rapprochement(fonction):
    """Documentation retirée de la version publique."""
    @functools.wraps(fonction)
    def enveloppe(*args, **kwargs):
        with passe_rapprochement():
            return fonction(*args, **kwargs)
    return enveloppe

def _numero_quittance_existe(numero: str) -> bool:
    """Documentation retirée de la version publique."""
    numeros = _NUMEROS_DE_LA_PASSE.get()
    if numeros is not None:
        return _minuscules_comme_sqlite(numero) in numeros
    return fetchone("SELECT 1 AS n FROM flux_financiers WHERE lower(numero_quittance) = lower(?) LIMIT 1", (numero,)) is not None

def _convertir_texte_saisi(texte: str) -> str:
    """Documentation retirée de la version publique."""
    texte = texte or ''
    for jeton, forme_stockee in numeros_imprimes_mensuels(texte):
        if _numero_quittance_existe(jeton) and _numero_quittance_existe(forme_stockee):
            return ''
    return remplacer_numeros_imprimes(texte)

def _reference_flux_comparable(flux: dict, type_flux: str) -> str:
    """Documentation retirée de la version publique."""
    reference = _extraire_reference(flux, type_flux)
    if type_flux in _TYPES_FLUX_REFERENCE_STOCKEE:
        return reference
    return _convertir_texte_saisi(reference)

def _libelle_origine_comparable(origine: dict, type_origine: str) -> str:
    """Documentation retirée de la version publique."""
    libelle = _extraire_libelle_origine(origine, type_origine)
    if type_origine == 'honoraires_gestionnaire' or (type_origine == 'flux_loyer_attendu' and origine.get('numero_quittance')):
        return libelle
    return _convertir_texte_saisi(libelle)

def _id_syndic_pour_origine(origine: dict, type_origine: str) -> str:
    """Documentation retirée de la version publique."""
    if type_origine == 'regularisation':
        return origine.get('id_syndic') or ''
    if type_origine == 'appel_fonds_syndic':

        sid = origine.get('id_syndic') or ''
        if sid:
            return sid
        idb = origine.get('id_bien') or ''
        if not idb:
            return ''
        try:
            row = fetchone(
                "SELECT id_syndic FROM bien_syndics WHERE id_bien = ? "
                "  AND (date_fin IS NULL OR date_fin = '') "
                "ORDER BY date_debut DESC LIMIT 1",
                (idb,),
            )
            if row:
                return row.get('id_syndic') or ''
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (services/rapprochement_engine.py:_id_syndic_pour_origine) — dette 12d", exc_info=True)
            return ''
        return ''
    return ''

def _id_gestionnaire_pour_origine(origine: dict, type_origine: str) -> str:
    """Documentation retirée de la version publique."""
    if type_origine == 'regularisation':
        return origine.get('id_gestionnaire') or ''
    if type_origine == 'honoraires_gestionnaire':
        gid = origine.get('id_gestionnaire') or ''
        if gid:
            return gid
        idb = origine.get('id_bien') or ''
        if not idb:
            return ''
        try:
            row = fetchone(
                "SELECT id_gestionnaire FROM bien_gestionnaires WHERE id_bien = ? "
                "  AND (date_fin_mandat IS NULL OR date_fin_mandat = '') "
                "ORDER BY date_debut_mandat DESC LIMIT 1",
                (idb,),
            )
            if row:
                return row.get('id_gestionnaire') or ''
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (services/rapprochement_engine.py:_id_gestionnaire_pour_origine) — dette 12d", exc_info=True)
            return ''
        return ''
    return ''

def _calculer_score_regularisation(regul: dict, flux: dict, type_flux: str) -> int:
    """Documentation retirée de la version publique."""
    score = 0

    montant_attendu = _safe_int(regul.get('total_decompte_syndic'))
    montant_flux    = _extraire_montant_centimes(flux, type_flux)
    if montant_attendu > 0 and montant_flux > 0:
        ecart_relatif = abs(montant_attendu - montant_flux) / max(montant_attendu, 1)
        if ecart_relatif <= TOLERANCE_PCT:
            score += 40
        elif ecart_relatif <= 0.10:
            score += 20

    date_envoi = _parse_iso(regul.get('date_envoi_decompte'))
    date_flux  = _parse_iso(_extraire_date(flux, type_flux))
    if date_envoi and date_flux:
        diff_jours = abs((date_envoi - date_flux).days)
        if diff_jours <= 30:
            score += 25
        elif diff_jours <= 90:
            score += 10

    id_bien_flux = _extraire_id_bien(flux, type_flux)
    if id_bien_flux:
        bien_regul = fetchone(
            "SELECT id_bien_affecte FROM locataires WHERE id_locataire = ?",
            (regul.get('id_locataire') or '',)
        )
        if bien_regul and bien_regul.get('id_bien_affecte') == id_bien_flux:
            score += 15

    libelle_norm = _normaliser_texte(_extraire_libelle(flux, type_flux))
    if libelle_norm:
        pts_libelle = 0
        if regul.get('id_syndic'):
            syn = fetchone(
                "SELECT nom FROM syndics WHERE id_syndic = ?",
                (regul['id_syndic'],)
            )
            if syn:
                nom_syn_norm = _normaliser_texte(syn.get('nom') or '')
                mots = [m for m in nom_syn_norm.split() if len(m) >= 3]
                if mots and all(m in libelle_norm for m in mots):
                    pts_libelle = 10
        if regul.get('id_gestionnaire') and pts_libelle < 10:
            gest = fetchone(
                "SELECT nom FROM gestionnaires WHERE id_gestionnaire = ?",
                (regul['id_gestionnaire'],)
            )
            if gest:
                nom_gest_norm = _normaliser_texte(gest.get('nom') or '')
                mots = [m for m in nom_gest_norm.split() if len(m) >= 3]
                if mots and all(m in libelle_norm for m in mots):
                    pts_libelle = 10
        score += pts_libelle

    ref_flux  = _normaliser_texte(_reference_flux_comparable(flux, type_flux))
    ref_regul = _normaliser_texte(_convertir_texte_saisi(regul.get('notes') or ''))
    if ref_flux and ref_regul and ref_flux == ref_regul:
        score += 10

    return min(score, 100)

def _calculer_score_generique(origine: dict, type_origine: str,
                              flux: dict, type_flux: str) -> int:
    """Documentation retirée de la version publique."""
    score = 0

    montant_attendu = _extraire_montant_origine(origine, type_origine)
    montant_flux    = _extraire_montant_centimes(flux, type_flux)
    if montant_attendu > 0 and montant_flux > 0:
        ecart_relatif = abs(montant_attendu - montant_flux) / max(montant_attendu, 1)
        if ecart_relatif <= TOLERANCE_PCT:
            score += 40
        elif ecart_relatif <= 0.10:
            score += 20

    date_origine = _parse_iso(_extraire_date_origine(origine, type_origine))
    date_flux    = _parse_iso(_extraire_date(flux, type_flux))
    if date_origine and date_flux:
        diff_jours = abs((date_origine - date_flux).days)
        if diff_jours <= 30:
            score += 25
        elif diff_jours <= 90:
            score += 10

    id_bien_flux    = _extraire_id_bien(flux, type_flux)
    id_bien_origine = _extraire_id_bien_origine(origine, type_origine)
    if id_bien_flux and id_bien_origine and id_bien_flux == id_bien_origine:
        score += 15

    libelle_norm = _normaliser_texte(_extraire_libelle(flux, type_flux))
    if libelle_norm:
        pts_libelle = 0
        sid = _id_syndic_pour_origine(origine, type_origine)
        if sid:
            syn = fetchone(
                "SELECT nom FROM syndics WHERE id_syndic = ?",
                (sid,),
            )
            if syn:
                nom_syn_norm = _normaliser_texte(syn.get('nom') or '')
                mots = [m for m in nom_syn_norm.split() if len(m) >= 3]
                if mots and all(m in libelle_norm for m in mots):
                    pts_libelle = 10
        gid = _id_gestionnaire_pour_origine(origine, type_origine)
        if gid and pts_libelle < 10:
            gest = fetchone(
                "SELECT nom FROM gestionnaires WHERE id_gestionnaire = ?",
                (gid,),
            )
            if gest:
                nom_gest_norm = _normaliser_texte(gest.get('nom') or '')
                mots = [m for m in nom_gest_norm.split() if len(m) >= 3]
                if mots and all(m in libelle_norm for m in mots):
                    pts_libelle = 10
        score += pts_libelle

    ref_flux    = _normaliser_texte(_reference_flux_comparable(flux, type_flux))
    ref_origine = _normaliser_texte(_libelle_origine_comparable(origine, type_origine))
    if ref_flux and ref_origine and ref_flux == ref_origine:
        score += 10

    return min(score, 100)

def calculer_score(origine: dict, type_origine: str,
                   flux: dict, type_flux: str) -> int:
    """Documentation retirée de la version publique."""
    if type_origine == 'regularisation':
        return _calculer_score_regularisation(origine, flux, type_flux)
    if type_origine in TYPES_ORIGINE_VALIDES:
        return _calculer_score_generique(origine, type_origine, flux, type_flux)

    return 0

def calculer_score_regul(regul: dict, flux: dict, type_flux: str) -> int:
    """Documentation retirée de la version publique."""
    return _calculer_score_regularisation(regul, flux, type_flux)
