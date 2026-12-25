"""Documentation retirée de la version publique."""
from __future__ import annotations

import logging
import math
import re
import unicodedata
from datetime import date
from typing import Any

ANNEE_MIN_PLAUSIBLE = 1990
"""Borne basse par defaut pour la plausibilite d'une date/annee extraite."""

ANNEE_MARGE_FUTURE = 2
"""Marge (en annees) au-dela de l'annee courante toleree avant alerte."""

ANNEE_MIN_DATE_REELLE = 1900
ANNEE_MAX_DATE_REELLE = 2100
"""Bornes de la regle transversale de date CALENDAIRE stricte (Lot QA-F2,
FAIL-003) — distincte de `ANNEE_MIN_PLAUSIBLE`/`ANNEE_MARGE_FUTURE` (regle 3
historique, fourchette METIER plus etroite). Cette regle-ci ne verifie que
le realisme CALENDAIRE (mois 1-12, jour valide pour le mois/annee, annee
dans une fourchette large) : une syntaxe de date impossible (mois > 12,
jour inexistant) ou une annee hors [1900;2100] est BLOQUANTE (court-
circuite la regle 3 historique pour ce champ, pas de double alerte) ; une
date reelle DANS [1900;2100] mais hors de la fourchette metier plus etroite
de la regle 3 (ex. annee 1950 < 1990) reste signalee par la regle 3 en
'majeur', comme avant ce lot."""

CLASSES_ENERGIE_VALIDES = frozenset('ABCDEFG')
"""Classes DPE (energie et GES) valides : une seule lettre A a G."""

MOTS_CLEFS_CREDITEUR = (
    'solde crediteur', 'soldes crediteurs',
    'balance creditrice', 'balances creditrices',
    'crediteur', 'crediteurs', 'creditrice', 'creditrices',
    'en votre faveur',
    'trop-percu', 'trop percus',
    'trop verse', 'trop verses',
    'solde excedentaire', 'soldes excedentaires',
    'avoir de', 'votre avoir', 'vos avoirs',
)
"""Locutions creditrices NON AMBIGUES qui, combinees a un montant extrait
positif, signalent un solde en faveur du destinataire (donc conceptuellement
negatif d'un point de vue comptable bailleur).

Lot F1 (R2-B2 / R1-M2, 2026-07-07) : le verbe isole 'avoir' est RETIRE — en
sous-chaine il matchait « s_avoir_ », « reconnait _avoir_ recu », « apres
_avoir_ regle », soit une fausse alerte BLOQUANTE sur quasi toute quittance
PDF native (fatigue d'acquittement = erreur silencieuse differee). Seules
les locutions ou le mot est discriminant restent ('votre avoir', 'avoir
de'...). La correspondance se fait desormais a FRONTIERES DE MOT (\\b) sur
le corpus normalise (minuscules, sans accents, ponctuation ecrasee en
espace — voir `_normaliser_texte` : 'trop-percu' et 'trop percu' convergent
donc vers la meme forme). Les pluriels utiles sont listes explicitement
(pas de 's?' automatique : 'avoir de' + s matcherait « pour avoir des
informations »).

Lot F4 (N-M1, 2026-07-07) : les mots isoles 'remboursement(s)',
'excedent(s)' et 'a deduire' ajoutes par F1 sont RETIRES — ce sont des
termes ROUTINIERS des documents de gestion locative (« remboursement du
capital de l'emprunt » d'un compte rendu de gestion, « honoraires a
deduire », « excedent budgetaire », « remboursement de caution » mentionne
sur une quittance) : 4 faux positifs BLOQUANTS a suggestion de signe
inverse ont ete PROUVES par la revue de cloture, reintroduisant la fatigue
d'acquittement que F1 combattait et rendant l'auto des quittances/CR de
gestion erratique. Ajout du COMPOSE non ambigu 'solde excedentaire' (un
« solde excedentaire » designe un solde en faveur du destinataire, la ou
l'« excedent » isole designe le plus souvent un excedent budgetaire) ;
« remboursement en votre faveur » et « excedent en votre faveur » restent
couverts par la locution 'en votre faveur' deja presente."""

SEUILS_MONTANT_PAR_MOTIF: tuple[tuple[str, float], ...] = (
    ('loyer', 15000.0),
    ('charges', 15000.0),
    ('montant', 500000.0),
    ('capital', 5_000_000.0),
)
SEUIL_MONTANT_DEFAUT = 500000.0

MOTIFS_CHAMPS_MONTANT = ('montant', 'loyer', 'charges', 'capital')

CHAMPS_FLOAT_NON_MONETAIRES = frozenset({'tantiemes', 'surface_m2'})
"""Champs float des schemas d'extraction qui ne sont PAS des montants
(tantiemes de copropriete, surfaces) — jamais soumis aux regles montant."""

def est_champ_montant(nom_champ: Any) -> bool:
    """Documentation retirée de la version publique."""
    nom = str(nom_champ or '').strip().lower()
    if not nom or nom in CHAMPS_FLOAT_NON_MONETAIRES:
        return False
    if nom.endswith('_eur') or nom.endswith('_euros'):
        return True
    return any(m in nom for m in MOTIFS_CHAMPS_MONTANT)

MOIS_FR = {
    'janvier': 1, 'fevrier': 2, 'mars': 3, 'avril': 4, 'mai': 5, 'juin': 6,
    'juillet': 7, 'aout': 8, 'septembre': 9, 'octobre': 10, 'novembre': 11,
    'decembre': 12,
}
MOIS_ABREV_FR = {
    'janv': 1, 'fevr': 2, 'fev': 2, 'mars': 3, 'avr': 4, 'mai': 5, 'juin': 6,
    'juil': 7, 'aout': 8, 'sept': 9, 'oct': 10, 'nov': 11, 'dec': 12,
}
MOIS_ABREV_EN = {
    'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6, 'jul': 7,
    'aug': 8, 'sep': 9, 'sept': 9, 'oct': 10, 'nov': 11, 'dec': 12,
}
"""Piege mesure le 2026-07-06/07 : le modele a produit 'Jun/2025' (abreviation
anglaise) malgre un prompt en francais. On tolere ces abreviations EN en
LECTURE (normalisation), la forme CANONIQUE produite reste toujours
'MM/AAAA' (celle des schemas d'extraction, arbitrage Lot F1) — jamais
d'anglais en sortie de validation."""

CHAMPS_PERIODE_CONNUS = ('periode',)

CHAMPS_DATE_ISO_SUPPLEMENTAIRES = (
    'exercice_debut', 'exercice_fin', 'periode_debut', 'periode_fin',
)

CHAMPS_SIREN = ('siren',)
CHAMPS_SIRET = ('siret',)
CHAMPS_IBAN = ('iban',)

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

def _to_float(val: Any) -> float | None:
    """Documentation retirée de la version publique."""
    if val is None:
        return None
    if isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):

        from helpers import PLAFOND_MONTANT_CENTIMES  # noqa: PLC0415
        try:
            en_centimes = float(val) * 100
            centimes = int(round(en_centimes))
        except (ValueError, OverflowError):
            return None
        if not math.isclose(en_centimes, centimes, rel_tol=1e-14, abs_tol=1e-6):
            return None
        return None if abs(centimes) > PLAFOND_MONTANT_CENTIMES else float(val)
    s = str(val).strip()
    if not s:
        return None

    s = s.strip('€$£').strip()
    if not s:
        return None

    from helpers import texte_montant_saisi_ou_none  # noqa: PLC0415
    s = texte_montant_saisi_ou_none(s)
    return None if s is None else float(s)

def to_float_tolerant(val: Any) -> float | None:
    """Documentation retirée de la version publique."""
    return _to_float(val)

def _est_present(valeur: Any) -> bool:
    if valeur is None:
        return False
    if isinstance(valeur, str):
        return bool(valeur.strip())
    return True

def _alerte(
    champ_ia: str,
    valeur_ia: Any,
    severite: str,
    message: str,
    valeur_suggeree: Any = '',
) -> dict:
    """Documentation retirée de la version publique."""
    return {
        'champ_ia': champ_ia,
        'valeur_ia': '' if valeur_ia is None else str(valeur_ia),
        'champ_base': '',
        'valeur_base': '',
        'severite': severite,
        'message': message,
        'categorie': 'validation_metier',
        'valeur_suggeree': (
            '' if valeur_suggeree in (None, '') else str(valeur_suggeree)
        ),
    }

def _champs_montant(donnees_ia: dict) -> list[str]:
    """Documentation retirée de la version publique."""
    return [cle for cle in donnees_ia if est_champ_montant(cle)]

def _contient_mot_clef_crediteur(corpus_norm: str) -> str | None:
    """Documentation retirée de la version publique."""
    for mot in MOTS_CLEFS_CREDITEUR:
        mot_norm = _normaliser_texte(mot)
        if not mot_norm:
            continue
        if re.search(rf"\b{re.escape(mot_norm)}\b", corpus_norm):
            return mot
    return None

def _corpus_crediteur(donnees_ia: dict, texte_source: str) -> str:
    """Documentation retirée de la version publique."""
    textes = [texte_source or '']
    for v in donnees_ia.values():
        if isinstance(v, str):
            textes.append(v)
    return _normaliser_texte(' '.join(textes))

def _detecter_solde_crediteur(donnees_ia: dict, texte_source: str) -> list[dict]:
    """Documentation retirée de la version publique."""
    alertes: list[dict] = []
    corpus_norm = _corpus_crediteur(donnees_ia, texte_source)
    if not corpus_norm:
        return alertes

    mot_trouve = _contient_mot_clef_crediteur(corpus_norm)
    if not mot_trouve:
        return alertes

    for champ in _champs_montant(donnees_ia):
        valeur = donnees_ia.get(champ)
        f = _to_float(valeur)
        if f is None or f <= 0:
            continue
        alertes.append(_alerte(
            champ, valeur, 'bloquant',
            (
                f"Le document mentionne « {mot_trouve} » et le champ "
                f"« {champ} » a été extrait positif ({f:g}). Un solde "
                "créditeur/avoir est normalement négatif — vérifiez le "
                "signe avant sauvegarde."
            ),
            valeur_suggeree=-abs(f),
        ))
    return alertes

def normaliser_periode(valeur: Any) -> str | None:
    """Documentation retirée de la version publique."""
    if valeur is None:
        return None
    s = str(valeur).strip()
    if not s:
        return None

    m = re.match(r'^[Tt]\s?([1-4])[\s/\-]?(\d{4})$', s)
    if m:
        return f"T{m.group(1)}/{m.group(2)}"

    m = re.match(r'^(\d{1,2})[/\-.](\d{4})$', s)
    if m:
        mois, annee = int(m.group(1)), int(m.group(2))
        if 1 <= mois <= 12:
            return f"{mois:02d}/{annee:04d}"
        return None

    m = re.match(r'^(\d{4})[-/](\d{1,2})$', s)
    if m:
        annee, mois = int(m.group(1)), int(m.group(2))
        if 1 <= mois <= 12:
            return f"{mois:02d}/{annee:04d}"
        return None

    s_norm = _normaliser_texte(s)
    m = re.match(r'^([a-z]+)[\s./\-]*(\d{4})$', s_norm)
    if m:
        mot_mois, annee_s = m.group(1), m.group(2)
        annee = int(annee_s)
        mois = (
            MOIS_FR.get(mot_mois)
            or MOIS_ABREV_FR.get(mot_mois)
            or MOIS_ABREV_EN.get(mot_mois)
        )

        if mois is None:
            for radical, num in {**MOIS_ABREV_FR, **MOIS_ABREV_EN}.items():
                if mot_mois.startswith(radical):
                    mois = num
                    break
        if mois is not None:
            return f"{mois:02d}/{annee:04d}"

    return None

def _valider_periodes(donnees_ia: dict) -> list[dict]:
    """Documentation retirée de la version publique."""
    alertes: list[dict] = []
    for champ in CHAMPS_PERIODE_CONNUS:
        if champ not in donnees_ia:
            continue
        valeur = donnees_ia.get(champ)
        if not _est_present(valeur):
            continue
        canon = normaliser_periode(valeur)
        if canon is None:
            alertes.append(_alerte(
                champ, valeur, 'majeur',
                (
                    f"Période « {valeur} » dans un format non reconnu "
                    "(formats attendus : MM/AAAA, T1/AAAA à T4/AAAA, "
                    "AAAA-MM ou mois en toutes lettres). Vérifiez et "
                    "corrigez manuellement."
                ),
            ))
        elif str(valeur).strip() != canon:

            alertes.append(_alerte(
                champ, valeur, 'mineur',
                (
                    f"Période « {valeur} » reconnue, forme normalisée "
                    f"suggérée : « {canon} »."
                ),
                valeur_suggeree=canon,
            ))
    return alertes

def _parser_date_stricte(valeur: Any) -> tuple[date | None, bool]:
    """Documentation retirée de la version publique."""
    if valeur is None:
        return (None, False)
    s = str(valeur).strip()
    if not s:
        return (None, False)

    m_heure = re.match(
        r'^(.+?)[T ]\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?$',
        s,
    )
    if m_heure:
        s = m_heure.group(1).strip()

    m = re.match(r'^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$', s)
    if m:
        a, mo, j = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m = re.match(r'^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})$', s)
        if not m:
            return (None, False)
        j, mo, a = int(m.group(1)), int(m.group(2)), int(m.group(3))

    try:
        return (date(a, mo, j), True)
    except ValueError:
        return (None, True)

def _parse_annee_depuis_champ(champ: str, valeur: Any) -> int | None:
    """Documentation retirée de la version publique."""
    if valeur is None:
        return None
    if isinstance(valeur, int) and 1000 <= valeur <= 9999:
        return valeur
    s = str(valeur).strip()
    if not s:
        return None
    m = re.match(r'^(\d{4})', s)
    if m:
        return int(m.group(1))
    canon = normaliser_periode(s)
    if canon:
        m2 = re.search(r'(\d{4})', canon)
        if m2:
            return int(m2.group(1))
    return None

def _valider_plausibilite(
    donnees_ia: dict,
    annee_min: int = ANNEE_MIN_PLAUSIBLE,
    marge_future: int = ANNEE_MARGE_FUTURE,
    contexte_crediteur: bool = False,
) -> list[dict]:
    """Documentation retirée de la version publique."""
    alertes: list[dict] = []
    annee_max = date.today().year + marge_future

    for champ, valeur in donnees_ia.items():
        if not _est_present(valeur):
            continue
        champ_l = champ.lower()

        est_champ_date = (
            champ_l.startswith('date_') or champ_l.startswith('annee')
            or champ_l in CHAMPS_DATE_ISO_SUPPLEMENTAIRES
        )
        champ_montant = est_champ_montant(champ_l)

        if isinstance(valeur, (list, dict)) and (est_champ_date or champ_montant):
            alertes.append(_alerte(
                champ, valeur, 'majeur',
                (
                    f"Type de valeur inattendu (liste ou objet) pour "
                    f"« {champ} » — une valeur simple (date ou montant) "
                    "est attendue. Corrigez la valeur avant sauvegarde."
                ),
            ))
            continue

        if est_champ_date:
            date_obj, syntaxe_reconnue = _parser_date_stricte(valeur)
            if not syntaxe_reconnue:

                est_annee_brute = (
                    isinstance(valeur, (int, float))
                    and float(valeur).is_integer()
                    and 1000 <= int(valeur) <= 9999
                ) or bool(re.match(r'^\d{4}$', str(valeur).strip()))
                if not est_annee_brute and normaliser_periode(valeur) is None:
                    alertes.append(_alerte(
                        champ, valeur, 'majeur',
                        (
                            f"Format de date non reconnu pour « {champ} » : "
                            f"« {valeur} » (formats attendus : AAAA-MM-JJ, "
                            "JJ/MM/AAAA, annee seule ou periode MM/AAAA). "
                            "Vérifiez et corrigez manuellement."
                        ),
                    ))
                    continue
            if syntaxe_reconnue:
                if date_obj is None:
                    alertes.append(_alerte(
                        champ, valeur, 'bloquant',
                        (
                            f"Date « {valeur} » invalide pour « {champ} » "
                            "— le jour ou le mois n'existe pas dans le "
                            "calendrier. Corrigez la valeur avant "
                            "sauvegarde."
                        ),
                    ))
                    continue
                if not (ANNEE_MIN_DATE_REELLE <= date_obj.year <= ANNEE_MAX_DATE_REELLE):
                    alertes.append(_alerte(
                        champ, valeur, 'bloquant',
                        (
                            f"Annee {date_obj.year} hors plage calendaire "
                            f"admise [{ANNEE_MIN_DATE_REELLE} ; "
                            f"{ANNEE_MAX_DATE_REELLE}] pour le champ "
                            f"« {champ} »."
                        ),
                    ))
                    continue
            annee = _parse_annee_depuis_champ(champ, valeur)
            if annee is not None and not (annee_min <= annee <= annee_max):
                alertes.append(_alerte(
                    champ, valeur, 'majeur',
                    (
                        f"Annee {annee} hors plage raisonnable "
                        f"[{annee_min} ; {annee_max}] pour le champ "
                        f"« {champ} »."
                    ),
                ))
            continue

        if champ_l in ('classe_energie', 'classe_ges'):
            lettre = str(valeur).strip().upper()
            if lettre not in CLASSES_ENERGIE_VALIDES:
                alertes.append(_alerte(
                    champ, valeur, 'majeur',
                    (
                        f"Classe « {valeur} » invalide pour « {champ} » — "
                        "une seule lettre A a G est attendue."
                    ),
                ))
            continue

        if champ_montant:
            f = _to_float(valeur)
            if f is None:

                if valeur is not None and not isinstance(valeur, bool) and str(valeur).strip():
                    alertes.append(_alerte(
                        champ, valeur, 'majeur',
                        (
                            f"Le montant « {str(valeur)[:40]} » du champ « {champ} » n'est pas lisible : "
                            "vérifiez-le sur le document avant d'enregistrer."
                        ),
                    ))
                continue
            if f == 0:
                alertes.append(_alerte(
                    champ, valeur, 'majeur',
                    (
                        f"Montant nul (0) inattendu pour « {champ} » — "
                        "verifiez que le champ a bien ete lu sur le "
                        "document."
                    ),
                ))
                continue
            if f < 0 and not contexte_crediteur:
                alertes.append(_alerte(
                    champ, valeur, 'bloquant',
                    (
                        f"Montant « {f:g} » negatif pour « {champ} » — "
                        "a confirmer manuellement avant sauvegarde (signe "
                        "possiblement errone)."
                    ),
                ))
                continue
            seuil = SEUIL_MONTANT_DEFAUT
            for motif, s in SEUILS_MONTANT_PAR_MOTIF:
                if motif in champ_l:
                    seuil = s
                    break
            if abs(f) > seuil:
                alertes.append(_alerte(
                    champ, valeur, 'majeur',
                    (
                        f"Montant « {f:g} » superieur au seuil de "
                        f"plausibilite ({seuil:g}) pour « {champ} » — "
                        "verifiez qu'il ne s'agit pas d'une erreur de "
                        "lecture (virgule/point, chiffre en trop)."
                    ),
                ))
    return alertes

def _luhn_valide(chiffres: str) -> bool:
    """Documentation retirée de la version publique."""
    if not chiffres or not chiffres.isdigit():
        return False
    total = 0
    parite = len(chiffres) % 2
    for i, c in enumerate(chiffres):
        n = int(c)
        if i % 2 == parite:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0

def valider_checksum_siren(siren: Any) -> bool:
    """Documentation retirée de la version publique."""
    s = re.sub(r'\s', '', str(siren or ''))
    if len(s) != 9 or not s.isdigit():
        return False
    return _luhn_valide(s)

def valider_checksum_siret(siret: Any) -> bool:
    """Documentation retirée de la version publique."""
    s = re.sub(r'\s', '', str(siret or ''))
    if len(s) != 14 or not s.isdigit():
        return False
    return _luhn_valide(s)

def valider_checksum_iban(iban: Any) -> bool:
    """Documentation retirée de la version publique."""
    s = re.sub(r'\s', '', str(iban or '')).upper()
    if len(s) < 15 or len(s) > 34:
        return False
    if not re.match(r'^[A-Z0-9]+$', s):
        return False
    rearrange = s[4:] + s[:4]
    chiffres = []
    for c in rearrange:
        if c.isdigit():
            chiffres.append(c)
        elif 'A' <= c <= 'Z':
            chiffres.append(str(ord(c) - ord('A') + 10))
        else:
            return False
    nombre_str = ''.join(chiffres)
    try:
        return int(nombre_str) % 97 == 1
    except ValueError:
        return False

_LETTRES_CLE_RIB = {
    'A': '1', 'B': '2', 'C': '3', 'D': '4', 'E': '5', 'F': '6', 'G': '7',
    'H': '8', 'I': '9',
    'J': '1', 'K': '2', 'L': '3', 'M': '4', 'N': '5', 'O': '6', 'P': '7',
    'Q': '8', 'R': '9',
    'S': '2', 'T': '3', 'U': '4', 'V': '5', 'W': '6', 'X': '7', 'Y': '8',
    'Z': '9',
}

def valider_cle_rib_francaise(iban: Any) -> bool:
    """Documentation retirée de la version publique."""
    s = re.sub(r'\s', '', str(iban or '')).upper()
    if not s.startswith(('FR', 'MC')):
        return True
    if len(s) != 27:
        return False
    bban = s[4:]
    banque, guichet, compte, cle = bban[:5], bban[5:10], bban[10:21], bban[21:]
    if not (re.fullmatch(r'[0-9]{5}', banque)
            and re.fullmatch(r'[0-9]{5}', guichet)
            and re.fullmatch(r'[0-9]{2}', cle)):
        return False
    compte_num = ''
    for c in compte:
        if '0' <= c <= '9':
            compte_num += c
        elif c in _LETTRES_CLE_RIB:
            compte_num += _LETTRES_CLE_RIB[c]
        else:
            return False
    reste = (89 * int(banque) + 15 * int(guichet) + 3 * int(compte_num)) % 97
    return int(cle) == 97 - reste

def _valider_checksums(donnees_ia: dict) -> list[dict]:
    """Documentation retirée de la version publique."""
    alertes: list[dict] = []
    for champ in CHAMPS_SIREN:
        if champ in donnees_ia and _est_present(donnees_ia[champ]):
            v = donnees_ia[champ]
            if not valider_checksum_siren(v):
                alertes.append(_alerte(
                    champ, v, 'bloquant',
                    (
                        f"SIREN « {v} » invalide (echec de la cle de "
                        "controle / Luhn, ou format inattendu — 9 chiffres "
                        "requis). Verifiez la valeur avant sauvegarde."
                    ),
                ))
    for champ in CHAMPS_SIRET:
        if champ in donnees_ia and _est_present(donnees_ia[champ]):
            v = donnees_ia[champ]
            if not valider_checksum_siret(v):
                alertes.append(_alerte(
                    champ, v, 'bloquant',
                    (
                        f"SIRET « {v} » invalide (echec de la cle de "
                        "controle / Luhn, ou format inattendu — 14 chiffres "
                        "requis). Verifiez la valeur avant sauvegarde."
                    ),
                ))
    for champ in CHAMPS_IBAN:
        if champ in donnees_ia and _est_present(donnees_ia[champ]):
            v = donnees_ia[champ]
            if not valider_checksum_iban(v):
                alertes.append(_alerte(
                    champ, v, 'bloquant',
                    (
                        f"IBAN « {v} » invalide (echec du controle mod-97). "
                        "Verifiez la valeur avant sauvegarde."
                    ),
                ))
                continue

            s_iban = re.sub(r'\s', '', str(v)).upper()
            if s_iban.startswith(('FR', 'MC')):

                if not valider_cle_rib_francaise(s_iban):
                    alertes.append(_alerte(
                        champ, v, 'bloquant',
                        (
                            f"IBAN « {v} » : longueur invalide (un IBAN "
                            f"{s_iban[:2]} fait 27 caractères) ou clé RIB "
                            "incohérente (le contrôle interne banque/"
                            "guichet/compte échoue alors que la clé IBAN "
                            "passe) — lecture très probablement erronée. "
                            "Vérifiez chiffre à chiffre avant sauvegarde."
                        ),
                    ))
                elif s_iban.startswith('MC'):

                    alertes.append(_alerte(
                        champ, v, 'majeur',
                        (
                            f"IBAN monégasque « {v} » : clés de contrôle "
                            "vérifiées (mod-97 et clé RIB), mais compte "
                            "hors France — contrôlez-le avant toute "
                            "utilisation pour un virement."
                        ),
                    ))
            else:

                alertes.append(_alerte(
                    champ, v, 'majeur',
                    (
                        f"IBAN « {v} » non français ({s_iban[:2]}) : "
                        "inhabituel pour un RIB de société française, et la "
                        "double vérification (clé RIB) n'est pas possible. "
                        "Contrôlez l'IBAN chiffre à chiffre avant toute "
                        "utilisation pour un virement."
                    ),
                ))
    return alertes

def valider_donnees_extraction(
    donnees_ia: dict | None,
    type_document: str | None = None,
    texte_source: str = '',
) -> list[dict]:
    """Documentation retirée de la version publique."""
    if not donnees_ia:
        return []

    alertes: list[dict] = []

    contexte_crediteur = False
    try:
        corpus_norm = _corpus_crediteur(donnees_ia, texte_source)
        contexte_crediteur = bool(
            corpus_norm and _contient_mot_clef_crediteur(corpus_norm)
        )
    except Exception as exc:  # noqa: BLE001
        logging.info(
            "Validations metier : detection du contexte crediteur ignoree "
            "suite a une erreur interne (%s).", exc,
        )

    for nom_regle, fonction in (
        ('solde_crediteur', lambda: _detecter_solde_crediteur(
            donnees_ia, texte_source)),
        ('periodes', lambda: _valider_periodes(donnees_ia)),
        ('plausibilite', lambda: _valider_plausibilite(
            donnees_ia, contexte_crediteur=contexte_crediteur)),
        ('checksums', lambda: _valider_checksums(donnees_ia)),
    ):
        try:
            alertes.extend(fonction())
        except Exception as exc:  # noqa: BLE001
            logging.info(
                "Validations metier : regle %s ignoree suite a une erreur "
                "interne (%s). Les autres regles restent actives.",
                nom_regle, exc,
            )

    return alertes

def comporte_alerte_bloquante(alertes: list[dict] | None) -> bool:
    """Documentation retirée de la version publique."""
    if not alertes:
        return False
    return any((a.get('severite') or '').lower() == 'bloquant' for a in alertes)
