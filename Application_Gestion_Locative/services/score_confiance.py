"""Documentation retirée de la version publique."""
from __future__ import annotations

import re
import unicodedata
from typing import Any

NIVEAU_SUR = 'sur'
NIVEAU_A_VERIFIER = 'a_verifier'
NIVEAU_DOUTEUX = 'douteux'
NIVEAU_MANQUANT = 'manquant'

LIBELLES_NIVEAUX: dict[str, str] = {
    NIVEAU_SUR: 'Sûr',
    NIVEAU_A_VERIFIER: 'À vérifier',
    NIVEAU_DOUTEUX: 'Douteux',
    NIVEAU_MANQUANT: 'Manquant',
}

ORDRE_RELECTURE: tuple[str, ...] = (
    NIVEAU_MANQUANT, NIVEAU_DOUTEUX, NIVEAU_A_VERIFIER, NIVEAU_SUR,
)

SEUIL_SUR = 98
SEUIL_A_VERIFIER = 50

PLAFOND_A_VERIFIER = 75

PLAFOND_DOUTEUX = 25

POINTS_CONCORDANT = 15
POINTS_NON_RETROUVE = -25
POINTS_MAL_TYPE = -10
POINTS_GARDE_FOU = -15
POINTS_MINEUR = -5
POINTS_MINEUR_AVEC_SUGGESTION = -10
POINTS_MAJEUR = -20

_SEVERITES_SANS_PENALITE = frozenset({'', 'mineur', 'info'})
_SEVERITES_CONNUES = frozenset({'', 'mineur', 'info', 'majeur', 'bloquant'})

_CATEGORIES_COPIES_ECARTS = frozenset({'ecart_base', 'validation_metier'})

PRIOR_INCONNU = 50

PRIORS_V0: dict[tuple[str, str, str], int] = {

    ('*', '*', 'natif'): 94,
    ('*', '*', 'scan'): 85,

    ('*', 'montant_eur', 'natif'): 78,
    ('*', 'montant_eur', 'scan'): 78,
    ('*', 'adresse_bien', 'natif'): 93,
    ('*', 'adresse_bien', 'scan'): 93,
    ('*', 'periode', 'natif'): 67,
    ('*', 'periode', 'scan'): 67,
    ('*', 'description_travaux', 'natif'): 58,
    ('*', 'description_travaux', 'scan'): 58,

    ('*', 'description', 'natif'): 50,
    ('*', 'description', 'scan'): 50,

    ('Décompte de charges définitif', '*', 'natif'): 67,
    ('Décompte de charges définitif', '*', 'scan'): 33,
    ('Quittances de loyer', '*', 'natif'): 67,
    ('Quittances de loyer', '*', 'scan'): 67,

    ('Appel de fonds copropriété', 'bien_adresse', 'natif'): 100,
    ('Appel de fonds copropriété', 'bien_adresse', 'scan'): 100,
    ('Appel de fonds copropriété', 'date_emission', 'natif'): 100,
    ('Appel de fonds copropriété', 'date_emission', 'scan'): 100,
    ('Appel de fonds copropriété', 'emetteur_nom', 'natif'): 100,
    ('Appel de fonds copropriété', 'emetteur_nom', 'scan'): 100,
    ('Appel de fonds copropriété', 'montant_total_eur', 'natif'): 100,
    ('Appel de fonds copropriété', 'montant_total_eur', 'scan'): 100,
    ('Appel de fonds copropriété', 'numero_lot', 'natif'): 100,
    ('Appel de fonds copropriété', 'numero_lot', 'scan'): 100,
    ('Appel de fonds copropriété', 'periode_debut', 'natif'): 100,
    ('Appel de fonds copropriété', 'periode_debut', 'scan'): 100,
    ('Appel de fonds copropriété', 'periode_fin', 'natif'): 100,
    ('Appel de fonds copropriété', 'periode_fin', 'scan'): 100,
    ('Appel de fonds copropriété', 'proprietaire_nom', 'natif'): 100,
    ('Appel de fonds copropriété', 'proprietaire_nom', 'scan'): 100,
    ('Appel de fonds copropriété', 'type_appel', 'natif'): 100,
    ('Appel de fonds copropriété', 'type_appel', 'scan'): 100,

    ('Assurance PNO (Propriétaire Non Occupant)', 'adresse_bien', 'natif'): 100,
    ('Assurance PNO (Propriétaire Non Occupant)', 'adresse_bien', 'scan'): 100,
    ('Assurance PNO (Propriétaire Non Occupant)', 'assureur_nom', 'natif'): 100,
    ('Assurance PNO (Propriétaire Non Occupant)', 'assureur_nom', 'scan'): 67,
    ('Assurance PNO (Propriétaire Non Occupant)', 'bailleur_nom', 'natif'): 33,
    ('Assurance PNO (Propriétaire Non Occupant)', 'bailleur_nom', 'scan'): 100,
    ('Assurance PNO (Propriétaire Non Occupant)', 'date_emission', 'natif'): 100,
    ('Assurance PNO (Propriétaire Non Occupant)', 'date_emission', 'scan'): 67,
    ('Assurance PNO (Propriétaire Non Occupant)', 'date_expiration', 'natif'): 100,
    ('Assurance PNO (Propriétaire Non Occupant)', 'date_expiration', 'scan'): 67,
    ('Assurance PNO (Propriétaire Non Occupant)', 'numero_contrat', 'natif'): 100,
    ('Assurance PNO (Propriétaire Non Occupant)', 'numero_contrat', 'scan'): 100,

    ('Attestation assurance MRH', 'assureur_nom', 'natif'): 100,
    ('Attestation assurance MRH', 'assureur_nom', 'scan'): 67,
    ('Attestation assurance MRH', 'date_emission', 'natif'): 100,
    ('Attestation assurance MRH', 'date_emission', 'scan'): 100,
    ('Attestation assurance MRH', 'date_expiration', 'natif'): 100,
    ('Attestation assurance MRH', 'date_expiration', 'scan'): 100,
    ('Attestation assurance MRH', 'locataire_nom', 'natif'): 100,
    ('Attestation assurance MRH', 'locataire_nom', 'scan'): 100,
    ('Attestation assurance MRH', 'numero_contrat', 'natif'): 100,
    ('Attestation assurance MRH', 'numero_contrat', 'scan'): 100,

    ('Autre', 'date_document', 'natif'): 100,
    ('Autre', 'date_document', 'scan'): 100,
    ('Autre', 'description', 'natif'): 0,
    ('Autre', 'description', 'scan'): 0,
    ('Autre', 'montant_euros', 'natif'): 100,
    ('Autre', 'montant_euros', 'scan'): 100,
    ('Autre', 'numero_piece', 'natif'): 100,
    ('Autre', 'numero_piece', 'scan'): 67,

    ('Avenant au bail', 'bailleur_nom', 'natif'): 100,
    ('Avenant au bail', 'bailleur_nom', 'scan'): 67,
    ('Avenant au bail', 'date_avenant', 'natif'): 100,
    ('Avenant au bail', 'date_avenant', 'scan'): 100,
    ('Avenant au bail', 'locataire_nom', 'natif'): 100,
    ('Avenant au bail', 'locataire_nom', 'scan'): 100,
    ('Avenant au bail', 'nature_modification', 'natif'): 67,
    ('Avenant au bail', 'nature_modification', 'scan'): 67,

    ('Bail garage / parking', 'adresse_garage', 'natif'): 100,
    ('Bail garage / parking', 'adresse_garage', 'scan'): 67,
    ('Bail garage / parking', 'bailleur_nom', 'natif'): 100,
    ('Bail garage / parking', 'bailleur_nom', 'scan'): 100,
    ('Bail garage / parking', 'date_debut', 'natif'): 100,
    ('Bail garage / parking', 'date_debut', 'scan'): 100,
    ('Bail garage / parking', 'date_fin', 'natif'): 100,
    ('Bail garage / parking', 'date_fin', 'scan'): 100,
    ('Bail garage / parking', 'locataire_nom', 'natif'): 100,
    ('Bail garage / parking', 'locataire_nom', 'scan'): 100,
    ('Bail garage / parking', 'loyer_eur', 'natif'): 100,
    ('Bail garage / parking', 'loyer_eur', 'scan'): 100,

    ('Contrat de bail', 'adresse_bien', 'natif'): 100,
    ('Contrat de bail', 'adresse_bien', 'scan'): 100,
    ('Contrat de bail', 'bailleur_nom', 'natif'): 100,
    ('Contrat de bail', 'bailleur_nom', 'scan'): 100,
    ('Contrat de bail', 'charges_eur', 'natif'): 100,
    ('Contrat de bail', 'charges_eur', 'scan'): 100,
    ('Contrat de bail', 'date_debut', 'natif'): 67,
    ('Contrat de bail', 'date_debut', 'scan'): 100,
    ('Contrat de bail', 'date_fin', 'natif'): 100,
    ('Contrat de bail', 'date_fin', 'scan'): 67,
    ('Contrat de bail', 'locataire_nom', 'natif'): 100,
    ('Contrat de bail', 'locataire_nom', 'scan'): 100,
    ('Contrat de bail', 'loyer_hc_eur', 'natif'): 100,
    ('Contrat de bail', 'loyer_hc_eur', 'scan'): 100,

    ('DPE (Diagnostic de Performance Énergétique)', 'adresse_bien', 'natif'): 67,
    ('DPE (Diagnostic de Performance Énergétique)', 'adresse_bien', 'scan'): 100,
    ('DPE (Diagnostic de Performance Énergétique)', 'classe_energie', 'natif'): 100,
    ('DPE (Diagnostic de Performance Énergétique)', 'classe_energie', 'scan'): 100,
    ('DPE (Diagnostic de Performance Énergétique)', 'classe_ges', 'natif'): 100,
    ('DPE (Diagnostic de Performance Énergétique)', 'classe_ges', 'scan'): 100,
    ('DPE (Diagnostic de Performance Énergétique)', 'date_diagnostic', 'natif'): 100,
    ('DPE (Diagnostic de Performance Énergétique)', 'date_diagnostic', 'scan'): 67,

    ('Devis', 'artisan_nom', 'natif'): 100,
    ('Devis', 'artisan_nom', 'scan'): 100,
    ('Devis', 'date_devis', 'natif'): 100,
    ('Devis', 'date_devis', 'scan'): 100,
    ('Devis', 'description_travaux', 'natif'): 67,
    ('Devis', 'description_travaux', 'scan'): 33,
    ('Devis', 'montant_total_eur', 'natif'): 100,
    ('Devis', 'montant_total_eur', 'scan'): 100,
    ('Devis', 'numero_devis', 'natif'): 100,
    ('Devis', 'numero_devis', 'scan'): 100,

    ('Décompte de charges définitif', 'adresse_bien', 'natif'): 100,
    ('Décompte de charges définitif', 'adresse_bien', 'scan'): 67,
    ('Décompte de charges définitif', 'annee_document', 'natif'): 100,
    ('Décompte de charges définitif', 'annee_document', 'scan'): 100,
    ('Décompte de charges définitif', 'montant_eur', 'natif'): 67,
    ('Décompte de charges définitif', 'montant_eur', 'scan'): 33,
    ('Décompte de charges définitif', 'syndic_nom', 'natif'): 67,
    ('Décompte de charges définitif', 'syndic_nom', 'scan'): 67,

    ('Facture travaux', 'artisan_nom', 'natif'): 100,
    ('Facture travaux', 'artisan_nom', 'scan'): 100,
    ('Facture travaux', 'date_facture', 'natif'): 100,
    ('Facture travaux', 'date_facture', 'scan'): 100,
    ('Facture travaux', 'description_travaux', 'natif'): 67,
    ('Facture travaux', 'description_travaux', 'scan'): 67,
    ('Facture travaux', 'montant_total_eur', 'natif'): 100,
    ('Facture travaux', 'montant_total_eur', 'scan'): 100,
    ('Facture travaux', 'numero_facture', 'natif'): 100,
    ('Facture travaux', 'numero_facture', 'scan'): 100,

    ('K-bis (extrait RCS)', 'date_emission', 'natif'): 100,
    ('K-bis (extrait RCS)', 'date_emission', 'scan'): 67,
    ('K-bis (extrait RCS)', 'nom_societe', 'natif'): 100,
    ('K-bis (extrait RCS)', 'nom_societe', 'scan'): 100,
    ('K-bis (extrait RCS)', 'rcs_ville', 'natif'): 100,
    ('K-bis (extrait RCS)', 'rcs_ville', 'scan'): 100,
    ('K-bis (extrait RCS)', 'siren', 'natif'): 100,
    ('K-bis (extrait RCS)', 'siren', 'scan'): 100,

    ('Quittances de loyer', 'adresse_bien', 'natif'): 100,
    ('Quittances de loyer', 'adresse_bien', 'scan'): 100,
    ('Quittances de loyer', 'bailleur_nom', 'natif'): 100,
    ('Quittances de loyer', 'bailleur_nom', 'scan'): 100,
    ('Quittances de loyer', 'locataire_nom', 'natif'): 100,
    ('Quittances de loyer', 'locataire_nom', 'scan'): 100,
    ('Quittances de loyer', 'montant_eur', 'natif'): 100,
    ('Quittances de loyer', 'montant_eur', 'scan'): 100,
    ('Quittances de loyer', 'periode', 'natif'): 67,
    ('Quittances de loyer', 'periode', 'scan'): 67,

    ('RIB professionnel', 'banque_nom', 'natif'): 100,
    ('RIB professionnel', 'banque_nom', 'scan'): 100,
    ('RIB professionnel', 'bic', 'natif'): 100,
    ('RIB professionnel', 'bic', 'scan'): 100,
    ('RIB professionnel', 'iban', 'natif'): 100,
    ('RIB professionnel', 'iban', 'scan'): 100,
    ('RIB professionnel', 'nom_societe', 'natif'): 100,
    ('RIB professionnel', 'nom_societe', 'scan'): 100,

    ('Taxe foncière', 'adresse_bien', 'natif'): 100,
    ('Taxe foncière', 'adresse_bien', 'scan'): 67,
    ('Taxe foncière', 'annee_document', 'natif'): 100,
    ('Taxe foncière', 'annee_document', 'scan'): 100,
    ('Taxe foncière', 'bailleur_nom', 'natif'): 100,
    ('Taxe foncière', 'bailleur_nom', 'scan'): 100,
    ('Taxe foncière', 'montant_eur', 'natif'): 100,
    ('Taxe foncière', 'montant_eur', 'scan'): 67,

    ('État des lieux entrée', 'adresse_bien', 'natif'): 100,
    ('État des lieux entrée', 'adresse_bien', 'scan'): 100,
    ('État des lieux entrée', 'bailleur_nom', 'natif'): 100,
    ('État des lieux entrée', 'bailleur_nom', 'scan'): 100,
    ('État des lieux entrée', 'date_edl', 'natif'): 100,
    ('État des lieux entrée', 'date_edl', 'scan'): 100,
    ('État des lieux entrée', 'locataire_nom', 'natif'): 100,
    ('État des lieux entrée', 'locataire_nom', 'scan'): 100,
}

def _prior_pour(type_document: str, champ: str, variante: str) -> tuple[int, str]:
    """Documentation retirée de la version publique."""
    for cle, source in (
        ((type_document, champ, variante), 'type et champ'),
        (('*', champ, variante), 'champ'),
        ((type_document, '*', variante), 'type'),
        (('*', '*', variante), 'global'),
    ):
        if cle in PRIORS_V0:
            return PRIORS_V0[cle], source
    return PRIOR_INCONNU, 'inconnu'

CONCORDANT = 'concordant'
NON_RETROUVE = 'non_retrouve'
NON_VERIFIABLE = 'non_verifiable'

_RE_DATE_ISO = re.compile(r'^(\d{4})-(\d{2})-(\d{2})$')

_MOIS_FR = (
    'janvier', 'fevrier', 'mars', 'avril', 'mai', 'juin', 'juillet',
    'aout', 'septembre', 'octobre', 'novembre', 'decembre',
)

def _normaliser_chaine(texte: Any) -> str:
    """Documentation retirée de la version publique."""
    if texte is None:
        return ''
    s = str(texte).strip().lower()
    if not s:
        return ''
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[.,;:'\"`/\\\-_()\[\]{}]", ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s

def _normaliser_texte_numerique(texte: str) -> str:
    """Documentation retirée de la version publique."""
    if not texte:
        return ''
    s = ''.join(' ' if c.isspace() else c for c in str(texte).lower())
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r' +', ' ', s)

def _rendus_montant(valeur: float) -> list[str]:
    """Documentation retirée de la version publique."""
    v = abs(float(valeur))
    rendus: list[str] = []
    entier = int(v)
    est_entier = abs(v - entier) < 1e-9
    ent_str = str(entier)

    groupes = ''
    e = ent_str
    while len(e) > 3:
        groupes = ' ' + e[-3:] + groupes
        e = e[:-3]
    ent_groupe = e + groupes
    decimales = f"{v:.2f}".split('.')[1]
    for ent in dict.fromkeys([ent_str, ent_groupe]):
        rendus.append(f'{ent},{decimales}')
        rendus.append(f'{ent}.{decimales}')
        if est_entier:
            rendus.append(ent)
    return rendus

def _rendus_date(iso: str) -> list[str]:
    """Documentation retirée de la version publique."""
    m = _RE_DATE_ISO.match(iso.strip())
    if not m:
        return [iso.strip().lower()]
    a, mo, j = m.group(1), int(m.group(2)), int(m.group(3))
    rendus = [f'{a}-{mo:02d}-{j:02d}']
    for sep in ('/', '.', '-'):
        rendus.append(f'{j:02d}{sep}{mo:02d}{sep}{a}')
        if j < 10 or mo < 10:
            rendus.append(f'{j}{sep}{mo}{sep}{a}')
    if 1 <= mo <= 12:
        nom_mois = _MOIS_FR[mo - 1]
        rendus.append(f'{j} {nom_mois} {a}')
        if j == 1:
            rendus.append(f'1er {nom_mois} {a}')
    return rendus

def _chercher_numerique(rendus: list[str], texte_num: str) -> bool:
    """Documentation retirée de la version publique."""
    for r in rendus:
        motif = re.escape(r)
        if re.search(rf'(?<![\d.,]){motif}(?![\d]|[.,]\d)', texte_num):
            return True
    return False

def verifier_concordance(valeur: Any, texte_natif: str) -> str:
    """Documentation retirée de la version publique."""
    if not texte_natif or not str(texte_natif).strip():
        return NON_VERIFIABLE
    if valeur is None or (isinstance(valeur, str) and not valeur.strip()):
        return NON_VERIFIABLE
    try:
        if isinstance(valeur, bool):
            return NON_VERIFIABLE
        if isinstance(valeur, (int, float)):
            texte_num = _normaliser_texte_numerique(texte_natif)
            trouve = _chercher_numerique(_rendus_montant(float(valeur)), texte_num)
            return CONCORDANT if trouve else NON_RETROUVE
        val_str = str(valeur).strip()
        if _RE_DATE_ISO.match(val_str):
            texte_num = _normaliser_texte_numerique(texte_natif)
            for rendu in _rendus_date(val_str):
                motif = re.escape(rendu)
                if re.search(rf'(?<!\d){motif}(?!\d)', texte_num):
                    return CONCORDANT
            return NON_RETROUVE

        val_norm = _normaliser_chaine(val_str)
        if not val_norm:
            return NON_VERIFIABLE
        texte_norm = _normaliser_chaine(texte_natif)
        motif = re.escape(val_norm)
        if re.search(rf'(?<!\S){motif}(?!\S)', texte_norm):
            return CONCORDANT
        return NON_RETROUVE
    except Exception:  # noqa: BLE001 — défensif : jamais de crash d'affichage
        return NON_VERIFIABLE

def _est_champ_description(champ: str) -> bool:
    """Documentation retirée de la version publique."""
    return str(champ or '').strip().lower().startswith('description')

def _donnees_brutes(resultat_analyse: dict) -> dict:
    """Documentation retirée de la version publique."""
    donnees = resultat_analyse.get('donnees') or {}
    if not isinstance(donnees, dict):
        return {}
    brut = donnees.get('extraction_pure_raw')
    if isinstance(brut, dict) and brut:
        return brut

    return {
        k: v for k, v in donnees.items()
        if k not in ('extraction_pure_raw', '_correspondance_champs_bruts')
    }

def _alertes_par_champ(
    resultat_analyse: dict,
    correspondance_champs_bruts: dict[str, str] | None = None,
) -> dict[str, list[dict]]:
    """Documentation retirée de la version publique."""
    correspondance = (
        correspondance_champs_bruts
        if isinstance(correspondance_champs_bruts, dict) else {}
    )
    par_champ: dict[str, list[dict]] = {}
    for a in resultat_analyse.get('ecarts_base') or []:
        if not isinstance(a, dict):
            continue
        champ = a.get('champ_ia')
        if not champ:
            continue
        champ = str(champ)
        par_champ.setdefault(champ, []).append(a)
        champ_brut = correspondance.get(champ)
        if champ_brut and str(champ_brut) != champ:
            par_champ.setdefault(str(champ_brut), []).append(a)
    return par_champ

def _gardes_fous_par_champ(
    resultat_analyse: dict,
    correspondance_champs_bruts: dict[str, str] | None = None,
) -> dict[str, list[dict]]:
    """Documentation retirée de la version publique."""
    correspondance = (
        correspondance_champs_bruts
        if isinstance(correspondance_champs_bruts, dict) else {}
    )
    par_champ: dict[str, list[dict]] = {}
    warnings = (
        resultat_analyse.get('warnings_ia')
        or resultat_analyse.get('warnings')
        or []
    )
    for w in warnings:
        if not isinstance(w, dict):
            continue
        if (w.get('categorie') or '') in _CATEGORIES_COPIES_ECARTS:
            continue
        champ = w.get('champ')
        if champ:
            champ = str(champ)
            par_champ.setdefault(champ, []).append(w)
            champ_brut = correspondance.get(champ)
            if champ_brut and str(champ_brut) != champ:
                par_champ.setdefault(str(champ_brut), []).append(w)
    return par_champ

def _niveau_depuis_score(score: int) -> str:
    if score >= SEUIL_SUR:
        return NIVEAU_SUR
    if score >= SEUIL_A_VERIFIER:
        return NIVEAU_A_VERIFIER
    return NIVEAU_DOUTEUX

def calculer_scores(
    resultat_analyse: dict | None,
    correspondance_champs_bruts: dict[str, str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Documentation retirée de la version publique."""
    resultat_analyse = resultat_analyse or {}
    donnees = _donnees_brutes(resultat_analyse)
    details = resultat_analyse.get('details_validation') or {}
    if not isinstance(details, dict):
        details = {}
    champs_manquants = [
        str(c) for c in (details.get('champs_manquants') or []) if c
    ]
    champs_mal_types = {
        str(c) for c in (details.get('champs_mal_types') or []) if c
    }

    texte_natif = str(resultat_analyse.get('texte_natif') or '')
    source_cache = (resultat_analyse.get('source') or '') == 'cache'
    if source_cache:

        texte_natif = ''
    done_reason = str(resultat_analyse.get('done_reason') or '').strip().lower()
    verdict = str(resultat_analyse.get('verdict_local') or '').strip().lower()
    type_document = str(
        resultat_analyse.get('type_resolu_schema')
        or resultat_analyse.get('type_document_selectionne')
        or ''
    ).strip()

    variante = 'natif' if texte_natif else 'scan'

    cap_global_a_verifier = (
        done_reason == 'length'
        or verdict in ('rate_contenu', 'rate_timeout')
    )
    alertes_par_champ = _alertes_par_champ(
        resultat_analyse, correspondance_champs_bruts,
    )
    gardes_fous_par_champ = _gardes_fous_par_champ(
        resultat_analyse, correspondance_champs_bruts,
    )

    scores: dict[str, dict[str, Any]] = {}

    for champ in champs_manquants:
        scores[champ] = {
            'score': None,
            'niveau': NIVEAU_MANQUANT,
            'libelle': LIBELLES_NIVEAUX[NIVEAU_MANQUANT],
            'raisons': ["Champ obligatoire absent de l'extraction"],
        }

    for champ, valeur in donnees.items():
        if champ in scores:
            continue
        if valeur is None or (isinstance(valeur, str) and not valeur.strip()):

            continue

        raisons: list[str] = []
        prior, source_prior = _prior_pour(type_document, champ, variante)
        score = prior
        raisons.append(
            f'Fiabilité historique {prior}/100 '
            f'({variante}, référence : {source_prior})'
        )

        cap_douteux = False
        cap_a_verifier = cap_global_a_verifier

        if not _est_champ_description(champ):
            if source_cache:
                raisons.append('Résultat de cache — texte non vérifié')
            else:
                issue = verifier_concordance(valeur, texte_natif)
                if issue == CONCORDANT:
                    score += POINTS_CONCORDANT
                    raisons.append('Valeur retrouvée dans le document')
                elif issue == NON_RETROUVE:
                    score += POINTS_NON_RETROUVE
                    raisons.append('Valeur non retrouvée dans le texte du document')
                else:
                    raisons.append('Texte non vérifiable (scan ou image)')
        else:
            cap_a_verifier = True
            raisons.append('Champ libre : relecture systématique')

        if champ in champs_mal_types:
            score += POINTS_MAL_TYPE
            raisons.append('Type de valeur non conforme au schéma')

        for w in gardes_fous_par_champ.get(champ, ()):
            score += POINTS_GARDE_FOU
            raisons.append(
                f"Garde-fou : {w.get('code') or w.get('message') or 'signalé'}"
            )

        for a in alertes_par_champ.get(champ, ()):
            severite = (a.get('severite') or '').strip().lower()
            if severite == 'bloquant':
                cap_douteux = True
                raisons.append('Alerte bloquante (acquittement requis)')
            elif severite == 'majeur':
                score += POINTS_MAJEUR
                raisons.append('Alerte majeure')
            elif severite == 'mineur':
                if (a.get('valeur_suggeree') or '') not in ('', None):
                    score += POINTS_MINEUR_AVEC_SUGGESTION
                    raisons.append('Alerte mineure avec suggestion')
                else:
                    score += POINTS_MINEUR
                    raisons.append('Alerte mineure')
            elif severite in _SEVERITES_SANS_PENALITE:
                pass
            else:

                cap_douteux = True
                raisons.append(f'Alerte de sévérité inconnue ({severite})')

        if done_reason == 'length':
            raisons.append('Réponse IA tronquée (limite de génération)')
        elif cap_global_a_verifier:
            raisons.append('Extraction incomplète (verdict local raté)')

        score = max(0, min(100, score))
        if cap_douteux:
            score = min(score, PLAFOND_DOUTEUX)
        elif cap_a_verifier:
            score = min(score, PLAFOND_A_VERIFIER)
        niveau = NIVEAU_DOUTEUX if cap_douteux else _niveau_depuis_score(score)

        scores[champ] = {
            'score': score,
            'niveau': niveau,
            'libelle': LIBELLES_NIVEAUX[niveau],
            'raisons': raisons[:4],
        }

    return scores

def trier_a_relire_dabord(scores: dict[str, dict[str, Any]]) -> list[str]:
    """Documentation retirée de la version publique."""
    rangs = {niveau: i for i, niveau in enumerate(ORDRE_RELECTURE)}
    return sorted(
        scores.keys(),
        key=lambda c: rangs.get((scores.get(c) or {}).get('niveau'), len(rangs)),
    )

def preparer_payload_preview(
    resultat_analyse: dict | None,
    correspondance_champs_bruts: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    """Documentation retirée de la version publique."""
    resultat_analyse = resultat_analyse or {}
    scores = calculer_scores(resultat_analyse, correspondance_champs_bruts)
    if not scores:
        return None
    compteurs = {niveau: 0 for niveau in ORDRE_RELECTURE}
    for info in scores.values():
        niveau = info.get('niveau')
        if niveau in compteurs:
            compteurs[niveau] += 1
    source_cache = (resultat_analyse.get('source') or '') == 'cache'
    return {
        'par_champ': scores,
        'ordre_relecture': trier_a_relire_dabord(scores),
        'compteurs': compteurs,
        'source_cache': source_cache,
        'texte_verifie': bool(
            str(resultat_analyse.get('texte_natif') or '').strip()
        ) and not source_cache,
    }
