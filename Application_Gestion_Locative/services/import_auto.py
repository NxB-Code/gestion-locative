"""Documentation retirée de la version publique."""
from __future__ import annotations

import json
import logging
import re
import unicodedata
from datetime import datetime
from typing import Any

MODE_AUTO = 'auto'
MODE_PREPARER = 'preparer'
MODES_AUTORISES = (MODE_AUTO, MODE_PREPARER)
MODE_DEFAUT = MODE_PREPARER
"""DÉFAUT ABSOLU du mandat : tout type inconnu, non configuré, ou dont la
valeur stockée serait corrompue/inattendue retombe sur 'preparer' — jamais
sur 'auto' par défaut (confiance progressive, même principe que
`db.automatisation.VALEUR_DEFAUT`)."""

PREFIXE_CLE_PARAMETRE_MODE_IMPORT = 'import_auto_mode_'

TYPE_DOCUMENT_JAMAIS_AUTO = 'Autre'
"""Lot F1 (R3-m6) : type fourre-tout dont le schéma n'a aucun champ
obligatoire — jamais éligible au mode automatique (refusé à l'écriture du
réglage ET à la décision, défense en profondeur)."""

def _types_connus() -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import SCHEMAS_EXTRACTION_PURE
    return SCHEMAS_EXTRACTION_PURE

def _slug_type_document(type_document: Any) -> str:
    """Documentation retirée de la version publique."""
    s = str(type_document or '').strip().lower()
    if not s:
        return ''
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r'[^a-z0-9]+', '_', s)
    return s.strip('_')

def _cle_parametre_mode_import(type_document: Any) -> str:
    return f"{PREFIXE_CLE_PARAMETRE_MODE_IMPORT}{_slug_type_document(type_document)}"

def lire_mode_import(type_document: Any) -> str:
    """Documentation retirée de la version publique."""
    type_document = (type_document or '').strip()
    if not type_document:
        return MODE_DEFAUT
    try:
        if type_document not in _types_connus():
            return MODE_DEFAUT
    except Exception as exc:  # noqa: BLE001
        logging.warning(
            "lire_mode_import : referentiel des types indisponible, repli "
            "'preparer' pour %r (%s)", type_document, exc,
        )
        return MODE_DEFAUT
    try:
        from db.operations import get_parametre
        valeur = get_parametre(
            _cle_parametre_mode_import(type_document), MODE_DEFAUT,
        )
    except Exception as exc:  # noqa: BLE001
        logging.info(
            "lire_mode_import : lecture parametre impossible pour %r (%s)",
            type_document, exc,
        )
        return MODE_DEFAUT
    valeur = (valeur or '').strip().lower()
    if valeur not in MODES_AUTORISES:
        return MODE_DEFAUT
    return valeur

def definir_mode_import(type_document: Any, mode: Any) -> bool:
    """Documentation retirée de la version publique."""
    type_document = (type_document or '').strip()
    mode = (mode or '').strip().lower()
    if mode not in MODES_AUTORISES:
        return False
    if not type_document or type_document not in _types_connus():
        return False
    if mode == MODE_AUTO and type_document == TYPE_DOCUMENT_JAMAIS_AUTO:
        return False
    try:
        from db.operations import set_parametre
        set_parametre(_cle_parametre_mode_import(type_document), mode)
    except Exception as exc:  # noqa: BLE001
        logging.warning(
            "definir_mode_import : ecriture parametre impossible pour %r (%s)",
            type_document, exc,
        )
        return False
    return True

MOTIF_MODE_NON_AUTO = 'mode_non_auto'
MOTIF_VERDICT_NON_CORRECT = 'verdict_non_correct'
MOTIF_ECART_BLOQUANT_OU_MAJEUR = 'ecart_bloquant_ou_majeur'
MOTIF_WARNING_BLOQUANT = 'warning_bloquant'
MOTIF_SUGGESTION_EN_ATTENTE = 'suggestion_en_attente'

MOTIF_CONTROLE_NON_PROUVE = 'controle_non_prouve'
"""R1-B3/R3-B1 : au moins une couche de contrôle (garde-fous anti-
hallucination, détection d'écarts, validations métier) n'a pas pu tourner
jusqu'au bout — « contrôle en panne » n'est plus jamais indiscernable de
« contrôle passé sans rien trouver » (fail-closed)."""
MOTIF_SEVERITE_INCONNUE = 'severite_inconnue'
"""R1-M1 : une alerte porte une sévérité hors de la liste BLANCHE des
sévérités connues — l'inconnu est un doute, il fait basculer en 'preparer'
(liste blanche au lieu de liste noire)."""
MOTIF_TYPE_AUTRE_JAMAIS_AUTO = 'type_autre_jamais_auto'
"""R3-m6 : le type 'Autre' n'est jamais éligible à l'auto-acceptation
(défense en profondeur, même si un réglage 'auto' avait été écrit en base
par un autre canal)."""

MOTIF_ERREUR_DECISION = 'erreur_decision'
"""Motif posé par `routes/documents.py` (PAS par ce module) quand
`decider_auto_acceptation` lui-même lève une exception : le repli
'preparer' de la route porte ce motif. Déclaré ici comme constante pour
que le bandeau pédagogique de la preview (mapping `LIBELLES_MOTIFS_AUTO`)
le couvre sans chaîne magique dispersée."""

MOTIF_SCORE_INSUFFISANT = 'score_confiance_insuffisant'
"""Design `Optimisation_IA/Design_Score_Confiance_Par_Champ_2026-07.md`
§6.1 — condition 7, ADDITIVE et opt-in (arbitrage A6 : même interrupteur
que le mode 'auto', aucun nouveau réglage) : au moins un champ CRITIQUE du
type n'est pas au niveau « Sûr » selon les seuils calibrés, ou au moins un
champ du schéma est « Douteux ». Ne peut JAMAIS transformer un 'preparer'
en 'auto' — voir `_condition7_confiance_suffisante`."""

SEVERITES_NON_BLOQUANTES = frozenset({'', 'mineur', 'info'})
"""Liste BLANCHE des sévérités qui n'empêchent pas l'auto-acceptation
(R1-M1). Une sévérité absente de cette liste ET différente de
'bloquant'/'majeur' (déjà bloquantes par la condition 3) est INCONNUE :
motif `MOTIF_SEVERITE_INCONNUE` → 'preparer'. None est normalisé en ''."""

SEVERITES_BLOQUANTES_CONNUES = frozenset({'bloquant', 'majeur'})

def _champs_critiques_pour_type(type_document: str) -> list[str]:
    """Documentation retirée de la version publique."""
    try:
        schema = _types_connus().get(type_document) or {}
        champs = schema.get('champs') or []
        return [
            str(c['nom']) for c in champs
            if isinstance(c, dict) and c.get('nom') and not c.get('optionnel')
        ]
    except Exception:  # noqa: BLE001
        return []

def _condition7_confiance_suffisante(
    resultat_analyse: dict, type_document: str,
) -> bool:
    """Documentation retirée de la version publique."""
    champs_critiques = _champs_critiques_pour_type(type_document)
    if not champs_critiques:
        return False
    try:
        from services.score_confiance import (  # noqa: PLC0415
            calculer_scores, NIVEAU_SUR, NIVEAU_DOUTEUX,
        )
        donnees = resultat_analyse.get('donnees')
        correspondance = (
            donnees.get('_correspondance_champs_bruts')
            if isinstance(donnees, dict) else None
        )
        scores_par_champ = calculer_scores(resultat_analyse, correspondance)
    except Exception:  # noqa: BLE001
        return False
    if any(
        (info or {}).get('niveau') == NIVEAU_DOUTEUX
        for info in scores_par_champ.values()
    ):
        return False
    return all(
        (scores_par_champ.get(champ) or {}).get('niveau') == NIVEAU_SUR
        for champ in champs_critiques
    )

def decider_auto_acceptation(
    resultat_analyse: dict | None,
) -> tuple[str, list[str]]:
    """Documentation retirée de la version publique."""
    resultat_analyse = resultat_analyse or {}
    motifs: list[str] = []

    type_document = (resultat_analyse.get('type_document_selectionne') or '').strip()
    mode_type_document = lire_mode_import(type_document)
    if mode_type_document != MODE_AUTO:
        motifs.append(MOTIF_MODE_NON_AUTO)

    if type_document == TYPE_DOCUMENT_JAMAIS_AUTO:
        motifs.append(MOTIF_TYPE_AUTRE_JAMAIS_AUTO)

    verdict = (resultat_analyse.get('verdict_local') or '').strip().lower()
    if verdict != 'correct':
        motifs.append(MOTIF_VERDICT_NON_CORRECT)

    ecarts_base = resultat_analyse.get('ecarts_base') or []
    severites_ecarts = [
        (e.get('severite') or '').strip().lower() for e in ecarts_base
    ]
    if any(s in SEVERITES_BLOQUANTES_CONNUES for s in severites_ecarts):
        motifs.append(MOTIF_ECART_BLOQUANT_OU_MAJEUR)

    warnings_ia = resultat_analyse.get('warnings_ia') or []
    severites_warnings = [
        (w.get('severite') or '').strip().lower() for w in warnings_ia
    ]

    if any(s in SEVERITES_BLOQUANTES_CONNUES for s in severites_warnings):
        motifs.append(MOTIF_WARNING_BLOQUANT)

    if any(
        s not in SEVERITES_NON_BLOQUANTES
        and s not in SEVERITES_BLOQUANTES_CONNUES
        for s in severites_ecarts + severites_warnings
    ):
        motifs.append(MOTIF_SEVERITE_INCONNUE)

    if any(
        (e.get('valeur_suggeree') or '') not in ('', None)
        for e in ecarts_base
    ):
        motifs.append(MOTIF_SUGGESTION_EN_ATTENTE)

    if (
        not bool(resultat_analyse.get('controles_complets', False))
        or bool(resultat_analyse.get('garde_fous_erreur_technique', False))
    ):
        motifs.append(MOTIF_CONTROLE_NON_PROUVE)

    if mode_type_document == MODE_AUTO:
        if not _condition7_confiance_suffisante(resultat_analyse, type_document):
            motifs.append(MOTIF_SCORE_INSUFFISANT)

    decision = MODE_PREPARER if motifs else MODE_AUTO
    return decision, motifs

LIBELLES_MOTIFS_AUTO: dict[str, str] = {
    MOTIF_VERDICT_NON_CORRECT: (
        "l'extraction n'est pas complète (au moins un champ obligatoire "
        "est manquant ou mal lu)"
    ),
    MOTIF_ECART_BLOQUANT_OU_MAJEUR: (
        "une alerte importante (bloquante ou majeure) a été détectée sur "
        "les données extraites"
    ),
    MOTIF_WARNING_BLOQUANT: (
        "un garde-fou anti-hallucination a signalé un problème bloquant "
        "ou majeur"
    ),
    MOTIF_SUGGESTION_EN_ATTENTE: (
        "une correction est suggérée et attend votre arbitrage"
    ),
    MOTIF_CONTROLE_NON_PROUVE: (
        "au moins un contrôle automatique n'a pas pu être mené à son "
        "terme (l'absence d'alerte ne prouve alors rien)"
    ),
    MOTIF_SEVERITE_INCONNUE: (
        "une alerte d'un niveau de gravité inconnu a été rencontrée "
        "(prudence : traitée comme un doute)"
    ),
    MOTIF_TYPE_AUTRE_JAMAIS_AUTO: (
        "le type « Autre » n'est jamais importé automatiquement (type "
        "trop générique)"
    ),
    MOTIF_ERREUR_DECISION: (
        "la décision automatique a rencontré une erreur technique "
        "(repli prudent sur la validation manuelle)"
    ),
    MOTIF_SCORE_INSUFFISANT: (
        "au moins un champ important n'atteint pas le niveau de confiance "
        "requis pour un enregistrement automatique (relecture recommandée)"
    ),
}
"""Mapping motif technique -> phrase française destinée au bailleur, pour
le bandeau pédagogique de la preview (« Mode automatique actif pour ce
type — import préparé pour votre validation car : ... »).

Couvre TOUS les motifs susceptibles d'être affichés. `MOTIF_MODE_NON_AUTO`
est volontairement ABSENT : le bandeau n'est montré que si le mode auto est
actif pour le type, ce motif n'y apparaît donc jamais (il est filtré par la
route) — et un code inconnu n'est JAMAIS avalé (voir
`libelles_motifs_auto` : rendu sous forme technique lisible)."""

def libelles_motifs_auto(motifs: list | None) -> list[str]:
    """Documentation retirée de la version publique."""
    libelles: list[str] = []
    vus: set[str] = set()
    for motif in motifs or []:
        code = str(motif or '').strip()
        if not code or code in vus:
            continue
        vus.add(code)
        libelles.append(
            LIBELLES_MOTIFS_AUTO.get(code) or f"motif technique : {code}"
        )
    return libelles

_LIBELLES_AFFICHAGE_TYPES: dict[str, str] = {
    'Budget previsionnel': 'Budget prévisionnel',
    'Decompte annuel de charges': 'Décompte annuel de charges',
    'Reglement de copropriete': 'Règlement de copropriété',
}
"""Lot F2a (R3-m3, 2026-07-07) — mapping d'AFFICHAGE uniquement : trois clés
de `SCHEMAS_EXTRACTION_PURE` (famille syndic) sont stockées SANS accents et
côtoient à l'écran des libellés correctement accentués (« Décompte de
charges définitif », « État comptable copropriété ») — pour le bailleur,
cela ressemble à des fautes.

Les clés ne sont PAS renommées (identifiants stockés en base, dans les
paramètres `import_auto_mode_*`, le journal et les référentiels
`FAMILLE_SYNDIC`/`TYPES_DOCS_SYNDIC`) et les POST continuent d'envoyer la
clé exacte. Vérifié le 2026-07-07 : le référentiel canonique ne fournit PAS
de forme accentuée DE CES clés — `db/familles_types_documents.py::
FAMILLE_SYNDIC` répète les mêmes formes non accentuées, et le glossaire
(`db/glossaire_import.py`) cible d'AUTRES libellés canoniques (« Budget
prévisionnel copropriété », « Règlement de copropriété » = type distinct de
la famille bien, absent de `SCHEMAS_EXTRACTION_PURE` — aucune ambiguïté
d'affichage possible). D'où ce dict local documenté de 3 entrées."""

def libelle_affichage_type_document(type_document: Any) -> str:
    """Documentation retirée de la version publique."""
    cle = str(type_document or '')
    return _LIBELLES_AFFICHAGE_TYPES.get(cle, cle)

SOURCE_ALERTE_ECART_MINEUR = 'ecart_mineur'
SOURCE_ALERTE_ECART_INFO = 'ecart_info'
SOURCE_ALERTE_WARNING_IA = 'warning_ia'

_CATEGORIES_WARNINGS_COPIES_ECARTS = frozenset({
    'ecart_base', 'validation_metier',
})

def construire_alertes_journal(
    ecarts_base: list | None,
    warnings_ia: list | None,
) -> list[dict]:
    """Documentation retirée de la version publique."""
    alertes: list[dict] = []
    vues: set[tuple] = set()

    def _ajouter(entree: dict) -> None:

        cle = (
            str(entree.get('champ_ia') or ''),
            str(entree.get('message') or ''),
            str(entree.get('source') or ''),
            str(entree.get('valeur_ia') or ''),
        )
        if cle in vues:
            return
        vues.add(cle)
        alertes.append(entree)

    for e in ecarts_base or []:
        if not isinstance(e, dict):
            continue
        severite = (e.get('severite') or '').strip().lower()
        if severite == 'mineur':
            _ajouter({**e, 'source': SOURCE_ALERTE_ECART_MINEUR})
        elif severite == 'info':
            _ajouter({**e, 'source': SOURCE_ALERTE_ECART_INFO})

    for w in warnings_ia or []:
        if not isinstance(w, dict):
            continue
        if (w.get('categorie') or '') in _CATEGORIES_WARNINGS_COPIES_ECARTS:
            continue
        severite = (w.get('severite') or '').strip().lower()
        if severite not in SEVERITES_NON_BLOQUANTES:

            continue
        _ajouter({
            'champ_ia': w.get('champ') or w.get('champ_ia') or '',
            'valeur_ia': w.get('valeur_ia') or '',
            'champ_base': '',
            'valeur_base': '',
            'severite': severite,
            'message': w.get('message') or w.get('code') or '',
            'categorie': w.get('categorie') or 'garde_fou_ia',
            'valeur_suggeree': '',
            'source': SOURCE_ALERTE_WARNING_IA,
        })

    return alertes

def enregistrer_import_auto(
    type_document: str,
    nom_fichier: str,
    donnees: dict | None,
    alertes_mineures: list[dict] | None,
    id_document_cree: str,
) -> int:
    """Documentation retirée de la version publique."""
    from db.core import get_db_context

    horodatage = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    donnees_json = json.dumps(donnees or {}, ensure_ascii=False, default=str)
    alertes_json = json.dumps(
        alertes_mineures or [], ensure_ascii=False, default=str,
    )
    with get_db_context(commit=True) as conn:
        cur = conn.execute(
            """INSERT INTO journal_imports_auto (
                    horodatage, type_document, nom_fichier, donnees_json,
                    alertes_mineures_json, id_document_cree, revu
               ) VALUES (?, ?, ?, ?, ?, ?, 0)""",
            (
                horodatage, type_document or '', nom_fichier or '',
                donnees_json, alertes_json, id_document_cree or '',
            ),
        )
        return cur.lastrowid

def completer_import_auto(id_journal: int, id_document_cree: str) -> bool:
    """Documentation retirée de la version publique."""
    from db.core import get_db_context

    with get_db_context(commit=True) as conn:
        cur = conn.execute(
            "UPDATE journal_imports_auto SET id_document_cree = ? WHERE id = ?",
            (id_document_cree or '', int(id_journal)),
        )
        return cur.rowcount > 0

def supprimer_import_auto(id_journal: int) -> bool:
    """Documentation retirée de la version publique."""
    from db.core import get_db_context

    with get_db_context(commit=True) as conn:
        cur = conn.execute(
            "DELETE FROM journal_imports_auto WHERE id = ?",
            (int(id_journal),),
        )
        return cur.rowcount > 0

def _ligne_vers_dict(row: dict) -> dict:
    """Documentation retirée de la version publique."""
    entree_illisible = False
    donnees = {}
    alertes_mineures: list = []
    try:
        donnees = json.loads(row.get('donnees_json') or '{}')
    except (TypeError, ValueError):
        donnees = {}
        entree_illisible = True
    if not isinstance(donnees, dict):
        donnees = {}
        entree_illisible = True
    try:
        alertes_mineures = json.loads(row.get('alertes_mineures_json') or '[]')
    except (TypeError, ValueError):
        alertes_mineures = []
        entree_illisible = True
    if not isinstance(alertes_mineures, list):
        alertes_mineures = []
        entree_illisible = True
    return {
        'id': row.get('id'),
        'horodatage': row.get('horodatage'),
        'type_document': row.get('type_document'),
        'nom_fichier': row.get('nom_fichier'),
        'donnees': donnees,
        'alertes_mineures': alertes_mineures,
        'id_document_cree': row.get('id_document_cree'),
        'revu': bool(row.get('revu')),
        'entree_illisible': entree_illisible,
    }

def lister_imports_auto(
    limit: int = 50,
    offset: int = 0,
    revu: bool | None = None,
) -> list[dict]:
    """Documentation retirée de la version publique."""
    from db.core import get_db_context

    conditions = []
    params: list = []
    if revu is not None:
        conditions.append("revu = ?")
        params.append(1 if revu else 0)
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ''
    params.extend([int(limit), int(offset)])

    with get_db_context(commit=False) as conn:
        rows = conn.execute(
            f"""SELECT id, horodatage, type_document, nom_fichier,
                       donnees_json, alertes_mineures_json,
                       id_document_cree, revu
                  FROM journal_imports_auto
                  {where}
                 ORDER BY horodatage DESC, id DESC
                 LIMIT ? OFFSET ?""",
            params,
        ).fetchall()
    return [_ligne_vers_dict(dict(r)) for r in rows]

def compter_imports_auto(revu: bool | None = None) -> int:
    """Documentation retirée de la version publique."""
    from db.core import get_db_context

    conditions = []
    params: list = []
    if revu is not None:
        conditions.append("revu = ?")
        params.append(1 if revu else 0)
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ''

    with get_db_context(commit=False) as conn:
        row = conn.execute(
            f"SELECT COUNT(*) AS n FROM journal_imports_auto {where}",
            params,
        ).fetchone()
    return int(row['n']) if row else 0

def marquer_revu(id_journal: int, revu: bool = True) -> bool:
    """Documentation retirée de la version publique."""
    from db.core import get_db_context

    with get_db_context(commit=True) as conn:
        cur = conn.execute(
            "UPDATE journal_imports_auto SET revu = ? WHERE id = ?",
            (1 if revu else 0, id_journal),
        )
        return cur.rowcount > 0
