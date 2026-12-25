"""Documentation retirée de la version publique."""
from __future__ import annotations

CODE_LOYER_ENCAISSE       = 'LOY_ENC'
CODE_PROVISION_CHARGES    = 'PROV_CHARGES'
CODE_REGUL_CHARGES        = 'REGUL_CHARGES'
CODE_AF_SYNDIC            = 'AF_SYNDIC'
CODE_TRAVAUX              = 'TRAVAUX'
CODE_ASSURANCE            = 'ASSURANCE'
CODE_TF                   = 'TF'
CODE_FRAIS_GESTION        = 'FRAIS_GESTION'
CODE_FRAIS_BANC           = 'FRAIS_BANC'
CODE_AUTRE_RECUP          = 'AUTRE_RECUP'
CODE_AUTRE_NON_RECUP      = 'AUTRE_NON_RECUP'

def _lower_safe(val) -> str:
    """Documentation retirée de la version publique."""
    if not val:
        return ''
    try:
        return str(val).lower()
    except Exception:
        return ''

def deduire_categorie_flux(flux) -> str:
    """Documentation retirée de la version publique."""
    if flux is None:
        return ''

    def _get(k, default=''):
        try:
            v = flux[k] if k in flux.keys() else default if hasattr(flux, 'keys') else flux.get(k, default)
        except (KeyError, TypeError):
            try:
                v = flux.get(k, default)
            except AttributeError:
                v = default
        return v if v is not None else default

    code_manuel = (_get('code_categorie', '') or '').strip()
    if code_manuel:
        return code_manuel

    type_doc = _lower_safe(_get('type_document', ''))
    libelle  = _lower_safe(_get('libelle_envoye', '')) or _lower_safe(_get('notes_paiement', ''))
    if type_doc == 'quittance' or 'loyer' in libelle:
        return CODE_LOYER_ENCAISSE

    charges = int(_get('charges_appelees', 0) or 0)
    encaisse = int(_get('total_encaisse_reel', 0) or 0)
    statut = _lower_safe(_get('statut_paiement', ''))
    if charges > 0 and (encaisse > 0 or statut in ('solde', 'partiel')):
        return CODE_PROVISION_CHARGES

    return ''

_MAPPING_DEPENSES = {
    'charges de copropriete':  CODE_AF_SYNDIC,
    'charges de copropriété':  CODE_AF_SYNDIC,
    'travaux / entretien':     CODE_TRAVAUX,
    'travaux':                 CODE_TRAVAUX,
    'entretien':               CODE_TRAVAUX,
    'assurance':               CODE_ASSURANCE,
    'taxe fonciere':           CODE_TF,
    'taxe foncière':           CODE_TF,
    'frais de gestion':        CODE_FRAIS_GESTION,
    'honoraires gestion':      CODE_FRAIS_GESTION,
    'frais bancaires':         CODE_FRAIS_BANC,
}

def deduire_categorie_depense(depense) -> str:
    """Documentation retirée de la version publique."""
    if depense is None:
        return CODE_AUTRE_NON_RECUP

    def _get(k, default=''):
        try:
            v = depense[k] if (hasattr(depense, 'keys') and k in depense.keys()) else default
        except (KeyError, TypeError):
            try:
                v = depense.get(k, default)
            except AttributeError:
                v = default
        return v if v is not None else default

    cat_legacy = _lower_safe(_get('categorie', '')).strip()
    if not cat_legacy:
        return CODE_AUTRE_NON_RECUP

    code = _MAPPING_DEPENSES.get(cat_legacy)
    if code:
        return code

    for cle, code_match in _MAPPING_DEPENSES.items():
        if cle in cat_legacy:
            return code_match

    recup = int(_get('recuperable', 0) or 0)
    return CODE_AUTRE_RECUP if recup == 1 else CODE_AUTRE_NON_RECUP
