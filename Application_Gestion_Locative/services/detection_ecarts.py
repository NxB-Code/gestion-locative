"""Documentation retirée de la version publique."""
from __future__ import annotations

import difflib
import logging
import re
import unicodedata
from datetime import date, datetime
from typing import Any

SEUIL_RATIO_NOM = 0.7
"""Ratio Levenshtein min pour considerer deux noms comme similaires."""

SEUIL_TOKENS_ADRESSE = 2
"""Nombre min de tokens significatifs partages pour une adresse coherente."""

ECART_DATES_OK_JOURS = 7
"""Au-dessous : OK silencieux."""

ECART_DATES_MINEUR_JOURS = 365
"""Entre 7 jours et 1 an : ecart `mineur` ; au-dela : `majeur`."""

ECART_LOYER_OK_PCT = 0.01
"""Au-dessous (1 %) : OK silencieux (arrondi / centimes)."""

ECART_LOYER_MINEUR_PCT = 0.10
"""Entre 1 % et 10 % : `mineur` ; au-dela : `majeur`."""

def _normaliser_texte(texte: Any) -> str:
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

def _fuzzy_ratio(a: Any, b: Any) -> float:
    """Documentation retirée de la version publique."""
    a_norm = _normaliser_texte(a)
    b_norm = _normaliser_texte(b)
    if not a_norm or not b_norm:
        return 0.0
    return difflib.SequenceMatcher(None, a_norm, b_norm).ratio()

def _tokens_significatifs(texte: Any) -> set[str]:
    """Documentation retirée de la version publique."""
    s = _normaliser_texte(texte)
    if not s:
        return set()
    return {tok for tok in s.split() if len(tok) >= 3}

def _nb_tokens_partages(a: Any, b: Any) -> int:
    """Documentation retirée de la version publique."""
    return len(_tokens_significatifs(a) & _tokens_significatifs(b))

def _parse_date_iso(val: Any) -> date | None:
    """Documentation retirée de la version publique."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = str(val).strip()
    if not s:
        return None

    s_iso = s.split('T')[0].split(' ')[0]
    try:
        return datetime.strptime(s_iso, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        return None

def _ecart_jours(d_ia: Any, d_base: Any) -> int | None:
    """Documentation retirée de la version publique."""
    da = _parse_date_iso(d_ia)
    db = _parse_date_iso(d_base)
    if da is None or db is None:
        return None
    return abs((da - db).days)

def _to_float(val: Any) -> float | None:
    """Documentation retirée de la version publique."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace(',', '.')
    if not s:
        return None
    try:
        return float(s)
    except (ValueError, TypeError):
        return None

def _ecart_pct_loyer(loyer_ia_eur: Any, loyer_base_centimes: Any) -> float | None:
    """Documentation retirée de la version publique."""
    f_ia = _to_float(loyer_ia_eur)
    f_base = _to_float(loyer_base_centimes)
    if f_ia is None or f_base is None:
        return None
    base_eur = f_base / 100.0
    if base_eur == 0:
        return None
    return abs(f_ia - base_eur) / base_eur

def _charger_entite_origine(
    origine: str | None, id_entite_source: str | None,
) -> dict | None:
    """Documentation retirée de la version publique."""
    origine_norm = (origine or '').strip().lower()
    id_norm = (id_entite_source or '').strip()
    if not origine_norm or not id_norm:
        return None
    if origine_norm not in {'locataire', 'bien', 'societe', 'artisan'}:
        return None

    try:
        if origine_norm == 'locataire':
            from db.entites import get_locataire  # noqa: PLC0415
            row = get_locataire(id_norm)
        elif origine_norm == 'bien':
            from db.entites import get_bien  # noqa: PLC0415
            row = get_bien(id_norm)
        elif origine_norm == 'societe':
            from db.entites import get_societe  # noqa: PLC0415
            row = get_societe(id_norm)
        else:
            from db.gestion import get_artisan  # noqa: PLC0415
            row = get_artisan(id_norm)
    except Exception as exc:  # noqa: BLE001
        logging.info(
            "Detection ecarts : chargement entite %s/%s impossible (%s)",
            origine_norm, id_norm, exc,
        )
        return None

    if row is None:
        return None

    if isinstance(row, dict):
        return dict(row)
    try:
        return {k: row[k] for k in row.keys()}
    except (AttributeError, TypeError):
        try:
            return dict(row)
        except (TypeError, ValueError):
            return None

def _ecart(
    champ_ia: str,
    valeur_ia: Any,
    champ_base: str,
    valeur_base: Any,
    severite: str,
    message: str,
) -> dict:
    """Documentation retirée de la version publique."""
    return {
        'champ_ia': champ_ia,
        'valeur_ia': '' if valeur_ia is None else str(valeur_ia),
        'champ_base': champ_base,
        'valeur_base': '' if valeur_base is None else str(valeur_base),
        'severite': severite,
        'message': message,

        'categorie': 'ecart_base',
    }

def _est_present(valeur: Any) -> bool:
    """Documentation retirée de la version publique."""
    if valeur is None:
        return False
    if isinstance(valeur, str):
        return bool(valeur.strip())
    if isinstance(valeur, (int, float)):
        return valeur != 0
    return True

def _regles_locataire(donnees_ia: dict, entite: dict) -> list[dict]:
    """Documentation retirée de la version publique."""
    ecarts: list[dict] = []

    nom_ia = donnees_ia.get('locataire_nom')
    nom_base = entite.get('identite_complete')
    if _est_present(nom_ia) and _est_present(nom_base):
        ratio = _fuzzy_ratio(nom_ia, nom_base)
        if ratio < SEUIL_RATIO_NOM:
            ecarts.append(_ecart(
                'locataire_nom', nom_ia,
                'identite_complete', nom_base,
                'bloquant',
                "Le nom du locataire extrait par l'IA ne correspond pas au "
                "locataire associe a cet import (similarite faible)."
            ))

    bailleur_ia = donnees_ia.get('bailleur_nom')
    nom_societe_base = entite.get('nom_societe')
    if _est_present(bailleur_ia) and _est_present(nom_societe_base):
        ratio = _fuzzy_ratio(bailleur_ia, nom_societe_base)
        if ratio < SEUIL_RATIO_NOM:
            ecarts.append(_ecart(
                'bailleur_nom', bailleur_ia,
                'nom_societe', nom_societe_base,
                'majeur',
                "Le nom du bailleur extrait ne correspond pas a la societe "
                "rattachee au bien du locataire."
            ))

    adresse_ia = donnees_ia.get('adresse_bien')
    adresse_base = entite.get('adresse_complete')
    if _est_present(adresse_ia) and _est_present(adresse_base):
        nb = _nb_tokens_partages(adresse_ia, adresse_base)
        if nb < SEUIL_TOKENS_ADRESSE:
            ecarts.append(_ecart(
                'adresse_bien', adresse_ia,
                'adresse_complete', adresse_base,
                'bloquant',
                "L'adresse extraite ne partage pas assez de tokens avec "
                "l'adresse du bien associe au locataire."
            ))

    date_ia = donnees_ia.get('date_debut')
    date_base = entite.get('date_entree_bail')
    if _est_present(date_ia) and _est_present(date_base):
        nb_jours = _ecart_jours(date_ia, date_base)
        if nb_jours is not None and nb_jours > ECART_DATES_OK_JOURS:
            if nb_jours <= ECART_DATES_MINEUR_JOURS:
                sev = 'mineur'
                msg = (
                    f"La date de debut extraite ecarte de {nb_jours} jours "
                    "de la date d'entree de bail enregistree."
                )
            else:
                sev = 'majeur'
                msg = (
                    f"La date de debut extraite ecarte de {nb_jours} jours "
                    "(plus d'un an) de la date d'entree de bail enregistree."
                )
            ecarts.append(_ecart(
                'date_debut', date_ia,
                'date_entree_bail', date_base,
                sev, msg,
            ))

    loyer_ia = donnees_ia.get('loyer_hc_eur')
    loyer_base_cents = entite.get('loyer_hc_bail')
    if loyer_ia is not None and loyer_base_cents is not None:
        pct = _ecart_pct_loyer(loyer_ia, loyer_base_cents)
        if pct is not None and pct > ECART_LOYER_OK_PCT:
            base_eur = (_to_float(loyer_base_cents) or 0) / 100.0
            if pct <= ECART_LOYER_MINEUR_PCT:
                sev = 'mineur'
                msg = (
                    f"Le loyer extrait ({_to_float(loyer_ia):.2f} EUR) ecarte "
                    f"de {pct * 100:.1f}% du loyer enregistre "
                    f"({base_eur:.2f} EUR)."
                )
            else:
                sev = 'majeur'
                msg = (
                    f"Le loyer extrait ({_to_float(loyer_ia):.2f} EUR) ecarte "
                    f"de {pct * 100:.1f}% (plus de 10%) du loyer enregistre "
                    f"({base_eur:.2f} EUR)."
                )
            ecarts.append(_ecart(
                'loyer_hc_eur', loyer_ia,
                'loyer_hc_bail', f"{base_eur:.2f}",
                sev, msg,
            ))

    return ecarts

def _regles_bien(donnees_ia: dict, entite: dict) -> list[dict]:
    """Documentation retirée de la version publique."""
    ecarts: list[dict] = []

    adresse_ia = donnees_ia.get('adresse_bien')
    adresse_base = entite.get('adresse_complete')
    if _est_present(adresse_ia) and _est_present(adresse_base):
        nb = _nb_tokens_partages(adresse_ia, adresse_base)
        if nb < SEUIL_TOKENS_ADRESSE:
            ecarts.append(_ecart(
                'adresse_bien', adresse_ia,
                'adresse_complete', adresse_base,
                'bloquant',
                "L'adresse extraite ne partage pas assez de tokens avec "
                "l'adresse enregistree pour ce bien."
            ))

    bailleur_ia = donnees_ia.get('bailleur_nom')
    nom_societe_base = entite.get('nom_societe')
    if _est_present(bailleur_ia) and _est_present(nom_societe_base):
        ratio = _fuzzy_ratio(bailleur_ia, nom_societe_base)
        if ratio < SEUIL_RATIO_NOM:
            ecarts.append(_ecart(
                'bailleur_nom', bailleur_ia,
                'nom_societe', nom_societe_base,
                'majeur',
                "Le nom du bailleur extrait ne correspond pas a la societe "
                "proprietaire de ce bien."
            ))

    return ecarts

def _regles_societe(donnees_ia: dict, entite: dict) -> list[dict]:
    """Documentation retirée de la version publique."""
    ecarts: list[dict] = []

    bailleur_ia = donnees_ia.get('bailleur_nom')
    nom_societe_base = entite.get('nom_societe')
    if _est_present(bailleur_ia) and _est_present(nom_societe_base):
        ratio = _fuzzy_ratio(bailleur_ia, nom_societe_base)
        if ratio < SEUIL_RATIO_NOM:
            ecarts.append(_ecart(
                'bailleur_nom', bailleur_ia,
                'nom_societe', nom_societe_base,
                'bloquant',
                "Le nom du bailleur extrait ne correspond pas a la societe "
                "selectionnee comme origine de l'import."
            ))

    siren_ia = donnees_ia.get('siren')
    siren_base = entite.get('siren')
    if _est_present(siren_ia) and _est_present(siren_base):

        clean_ia = re.sub(r'\D', '', str(siren_ia))
        clean_base = re.sub(r'\D', '', str(siren_base))
        if clean_ia and clean_base and clean_ia != clean_base:
            ecarts.append(_ecart(
                'siren', siren_ia,
                'siren', siren_base,
                'bloquant',
                "Le SIREN extrait ne correspond pas au SIREN enregistre "
                "pour cette societe."
            ))

    return ecarts

def _regles_artisan(donnees_ia: dict, entite: dict) -> list[dict]:
    """Documentation retirée de la version publique."""
    ecarts: list[dict] = []

    nom_ia = donnees_ia.get('artisan_nom')
    nom_base = entite.get('nom')
    if _est_present(nom_ia) and _est_present(nom_base):
        ratio = _fuzzy_ratio(nom_ia, nom_base)
        if ratio < SEUIL_RATIO_NOM:
            ecarts.append(_ecart(
                'artisan_nom', nom_ia,
                'nom', nom_base,
                'bloquant',
                "Le nom de l'artisan extrait ne correspond pas a l'artisan "
                "selectionne comme origine de l'import."
            ))

    siret_ia = donnees_ia.get('siret')
    siret_base = entite.get('siret') if 'siret' in entite else None
    if _est_present(siret_ia) and _est_present(siret_base):
        clean_ia = re.sub(r'\D', '', str(siret_ia))
        clean_base = re.sub(r'\D', '', str(siret_base))
        if clean_ia and clean_base and clean_ia != clean_base:
            ecarts.append(_ecart(
                'siret', siret_ia,
                'siret', siret_base,
                'bloquant',
                "Le SIRET extrait ne correspond pas au SIRET enregistre "
                "pour cet artisan."
            ))

    return ecarts

def comparer_ia_vs_base(
    donnees_ia: dict | None,
    origine: str | None,
    id_entite_source: str | None,
) -> list[dict]:
    """Documentation retirée de la version publique."""
    if not donnees_ia:
        return []
    origine_norm = (origine or '').strip().lower()
    if origine_norm in ('', 'global'):

        return []

    entite = _charger_entite_origine(origine_norm, id_entite_source)
    if entite is None:

        return []

    try:
        if origine_norm == 'locataire':
            return _regles_locataire(donnees_ia, entite)
        if origine_norm == 'bien':
            return _regles_bien(donnees_ia, entite)
        if origine_norm == 'societe':
            return _regles_societe(donnees_ia, entite)
        if origine_norm == 'artisan':
            return _regles_artisan(donnees_ia, entite)
    except Exception as exc:  # noqa: BLE001
        logging.info(
            "Detection ecarts : echec regles %s (%s)", origine_norm, exc,
        )
        return []

    return []

def comporte_ecart_bloquant(ecarts: list[dict] | None) -> bool:
    """Documentation retirée de la version publique."""
    if not ecarts:
        return False
    return any(
        (e.get('severite') or '').lower() == 'bloquant' for e in ecarts
    )
