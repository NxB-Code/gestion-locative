"""Documentation retirée de la version publique."""
from __future__ import annotations

import re
import unicodedata
from datetime import date as _date
from typing import Any

from db.core import get_db_context
from db.quittances_presentation import motifs_numero_stocke, numero_affiche_flux

_MOIS_FR = {
    'janvier': 1, 'février': 2, 'fevrier': 2, 'mars': 3,
    'avril': 4, 'mai': 5, 'juin': 6, 'juillet': 7,
    'août': 8, 'aout': 8, 'septembre': 9, 'octobre': 10,
    'novembre': 11, 'décembre': 12, 'decembre': 12,
}

_PATTERN_NUMERIQUE = r'(\d{1,2})[/\-\.](\d{1,2})[/\-\.](\d{4})'

_PATTERN_ISO = r'(\d{4})-(\d{2})-(\d{2})'

_PATTERN_LITTERALE = (
    r'(\d{1,2})\s+'
    r'(janvier|f[eé]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|'
    r'octobre|novembre|d[eé]cembre)\s+'
    r'(\d{4})'
)

_PATTERN_NUMERIQUE_ESPACES = r'(\d{1,2})\s+(\d{1,2})\s+(\d{4})'

_PATTERN_MOIS_ANNEE = (
    r'(janvier|f[eé]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|'
    r'octobre|novembre|d[eé]cembre)\s+'
    r'(\d{4})'
)

_CONTEXTE_NUMERIQUE = [
    re.compile(
        r"(?:le|en\s+date\s+du|date\s+d['\u2019]?[e\xe9]mission)\s*[:\s]*"
        + _PATTERN_NUMERIQUE,
        re.IGNORECASE
    ),
    re.compile(
        r'(?:fait\s+[àa]\s+\S+\s+le|[àa]\s+\S+\s+le)\s*[:\s]*'
        + _PATTERN_NUMERIQUE,
        re.IGNORECASE
    ),

    re.compile(
        r"(?:mis\s+en\s+recouvrement\s+le|date\s+limite\s+de\s+paiement\s*[:\s]*"
        r"|date\s+d['\u2019]?[e\xe9]tablissement\s*[:\s]*"
        r"|[e\xe9]mis\s+le|[e\xe9]tabli\s+le|d[e\xe9]pos[e\xe9]\s+le)\s*[:\s]*"
        + _PATTERN_NUMERIQUE,
        re.IGNORECASE
    ),
]
_CONTEXTE_ISO = [
    re.compile(
        r"(?:le|en\s+date\s+du|date\s+d['\u2019]?[e\xe9]mission)\s*[:\s]*"
        + _PATTERN_ISO,
        re.IGNORECASE
    ),
]
_CONTEXTE_LITTERALE = [
    re.compile(
        r"(?:le|en\s+date\s+du|date\s+d['\u2019]?[e\xe9]mission|"
        r'fait\s+[àa]\s+\S+\s+le|[àa]\s+\S+\s+le)\s*[:\s]*'
        + _PATTERN_LITTERALE,
        re.IGNORECASE
    ),

    re.compile(
        r'(?:mis\s+en\s+recouvrement\s+le|date\s+limite\s+de\s+paiement\s*[:\s]*'
        r'|[eé]mis\s+le|[eé]tabli\s+le|d[eé]pos[eé]\s+le'
        r'|p[eé]riode\s*:\s*du)\s*[:\s]*'
        + _PATTERN_LITTERALE,
        re.IGNORECASE
    ),
]

_CONTEXTE_NUMERIQUE_ESPACES = [
    re.compile(
        r'(?:le|mis\s+en\s+recouvrement\s+le|date\s+limite[^\n]{0,40}?'
        r'|[eé]mis\s+le)\s*[:\s]*'
        + _PATTERN_NUMERIQUE_ESPACES,
        re.IGNORECASE
    ),
]

_CONTEXTE_MOIS_ANNEE = [
    re.compile(
        r"(?:exercice\s*(?:\d{4}\s*[/\-]\s*)?|p[e\xe9]riode\s+d['\u2019]?imposition\s*[:\s]*"
        r"|ann[e\xe9]e\s*[:\s]*|[e\xe9]mis\s+en\s+)\s*"
        + _PATTERN_MOIS_ANNEE,
        re.IGNORECASE
    ),
]

_FALLBACK_NUMERIQUE = re.compile(_PATTERN_NUMERIQUE)
_FALLBACK_ISO = re.compile(_PATTERN_ISO)
_FALLBACK_LITTERALE = re.compile(_PATTERN_LITTERALE, re.IGNORECASE)
_FALLBACK_NUMERIQUE_ESPACES = re.compile(_PATTERN_NUMERIQUE_ESPACES)
_FALLBACK_MOIS_ANNEE = re.compile(_PATTERN_MOIS_ANNEE, re.IGNORECASE)

_ANNEE_MIN = 1900

_ANNEE_MAX_DELTA = 10

def _annee_max() -> int:
    """Documentation retirée de la version publique."""
    return _date.today().year + _ANNEE_MAX_DELTA

def _valider_date(jour: int, mois: int, annee: int) -> str | None:
    """Documentation retirée de la version publique."""
    if not (_ANNEE_MIN <= annee <= _annee_max()):
        return None
    if not (1 <= mois <= 12):
        return None
    if not (1 <= jour <= 31):
        return None
    try:
        d = _date(annee, mois, jour)
        return d.isoformat()
    except ValueError:
        return None

def _extraire_depuis_patterns(texte: str,
                               patterns_ctx: list,
                               patterns_fallback: list,
                               mode: str) -> str | None:
    """Documentation retirée de la version publique."""

    for pat in patterns_ctx:
        m = pat.search(texte)
        if m:
            result = _convertir_match(m, mode)
            if result:
                return result

    for pat in patterns_fallback:
        m = pat.search(texte)
        if m:
            result = _convertir_match(m, mode)
            if result:
                return result
    return None

def _convertir_match(m: re.Match, mode: str) -> str | None:
    """Documentation retirée de la version publique."""
    try:
        groups = m.groups()
        if mode in ('numerique', 'numerique_espaces'):

            j, mo, a = int(groups[-3]), int(groups[-2]), int(groups[-1])

        elif mode == 'iso':
            a, mo, j = int(groups[-3]), int(groups[-2]), int(groups[-1])
        elif mode == 'litterale':
            j = int(groups[-3])
            mo = _MOIS_FR.get(groups[-2].lower())
            a = int(groups[-1])
            if mo is None:
                return None
        elif mode == 'mois_annee':

            mo = _MOIS_FR.get(groups[-2].lower())
            a = int(groups[-1])
            if mo is None:
                return None
            j = 1
        else:
            return None
        return _valider_date(j, mo, a)
    except (ValueError, TypeError, IndexError):
        return None

def extraire_date_document(ocr_texte: str) -> str | None:
    """Documentation retirée de la version publique."""
    if not ocr_texte or not ocr_texte.strip():
        return None

    texte = ocr_texte

    for pat in _CONTEXTE_LITTERALE:
        m = pat.search(texte)
        if m:
            result = _convertir_match(m, 'litterale')
            if result:
                return result

    for pat in _CONTEXTE_NUMERIQUE:
        m = pat.search(texte)
        if m:
            result = _convertir_match(m, 'numerique')
            if result:
                return result

    for pat in _CONTEXTE_ISO:
        m = pat.search(texte)
        if m:
            result = _convertir_match(m, 'iso')
            if result:
                return result

    for pat in _CONTEXTE_NUMERIQUE_ESPACES:
        m = pat.search(texte)
        if m:
            result = _convertir_match(m, 'numerique_espaces')
            if result:
                return result

    for pat in _CONTEXTE_MOIS_ANNEE:
        m = pat.search(texte)
        if m:
            result = _convertir_match(m, 'mois_annee')
            if result:
                return result

    m = _FALLBACK_LITTERALE.search(texte)
    if m:
        result = _convertir_match(m, 'litterale')
        if result:
            return result

    m = _FALLBACK_NUMERIQUE.search(texte)
    if m:
        result = _convertir_match(m, 'numerique')
        if result:
            return result

    m = _FALLBACK_ISO.search(texte)
    if m:
        result = _convertir_match(m, 'iso')
        if result:
            return result

    m = _FALLBACK_NUMERIQUE_ESPACES.search(texte)
    if m:
        result = _convertir_match(m, 'numerique_espaces')
        if result:
            return result

    m = _FALLBACK_MOIS_ANNEE.search(texte)
    if m:
        result = _convertir_match(m, 'mois_annee')
        if result:
            return result

    return None

_TOKEN_SPLIT = re.compile(r"\s+")

def _preparer_requete_fts5(requete: str) -> str:
    """Documentation retirée de la version publique."""
    if not requete:
        return None
    tokens = _TOKEN_SPLIT.split(requete.strip())
    tokens_valides = []
    for t in tokens:
        t = t.strip().strip('"').strip()
        if not t:
            continue

        if not re.search(r"\w", t):
            continue

        t_quote = t.replace('"', '""')
        tokens_valides.append(f'"{t_quote}"')
    if not tokens_valides:
        return None
    return " AND ".join(tokens_valides)

_TYPES_RECHERCHE = {
    'action':    {'label': 'Action', 'pluriel': 'Écrans et actions', 'icone': 'bi-lightning-charge', 'ordre': 0},
    'locataire': {'label': 'Locataire', 'pluriel': 'Locataires', 'icone': 'bi-person', 'ordre': 10},
    'bien':      {'label': 'Bien', 'pluriel': 'Biens', 'icone': 'bi-houses', 'ordre': 20},
    'document':  {'label': 'Document', 'pluriel': 'Documents', 'icone': 'bi-file-earmark-text', 'ordre': 30},
    'depense':   {'label': 'Depense', 'pluriel': 'Depenses', 'icone': 'bi-receipt', 'ordre': 40},
    'flux':      {'label': 'Flux', 'pluriel': 'Flux financiers', 'icone': 'bi-cash-stack', 'ordre': 50},
    'travaux':   {'label': 'Travaux', 'pluriel': 'Travaux', 'icone': 'bi-tools', 'ordre': 60},
    'sinistre':  {'label': 'Sinistre', 'pluriel': 'Sinistres', 'icone': 'bi-exclamation-triangle', 'ordre': 70},
    'artisan':   {'label': 'Artisan', 'pluriel': 'Artisans', 'icone': 'bi-person-workspace', 'ordre': 80},
    'societe':   {'label': 'Societe', 'pluriel': 'Societes', 'icone': 'bi-building', 'ordre': 90},
}

_RACCOURCIS_RECHERCHE = (
    {
        'id': 'a_traiter',
        'label': 'A traiter',
        'context': 'Actions prioritaires et travaux du jour',
        'endpoint': 'dashboard.a_traiter',
        'params': {},
        'keywords': ('action', 'actions', 'a traiter', 'aujourd hui', 'priorite', 'prioritaire'),
    },
    {
        'id': 'alertes',
        'label': 'Alertes',
        'context': 'Alertes centralisees par categorie',
        'endpoint': 'dashboard.alertes_page',
        'params': {},
        'keywords': ('alerte', 'alertes', 'echeance', 'expiration', 'conformite'),
    },
    {
        'id': 'recherche_documents',
        'label': 'Recherche documentaire',
        'context': 'Recherche dediee dans les documents indexes',
        'endpoint': 'recherche_documents.recherche_documents',
        'params': {},
        'keywords': ('document', 'documents', 'ocr', 'piece', 'pieces', 'fichier', 'pdf'),
    },
    {
        'id': 'depenses',
        'label': 'Depenses',
        'context': 'Liste des depenses et rattachements',
        'endpoint': 'depenses.depenses_liste',
        'params': {},
        'keywords': ('depense', 'depenses', 'charge', 'charges', 'facture', 'fournisseur'),
    },
)

def _fetchall_dict(query: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
    with get_db_context() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]

def _texte_lisible(*valeurs: Any) -> str:
    parties = []
    for valeur in valeurs:
        texte = str(valeur or '').strip()
        if texte:
            parties.append(texte)
    return ' - '.join(parties)

def _est_archive(row: dict[str, Any]) -> bool:
    statut = str(row.get('statut') or '').strip().lower()
    try:
        archive = int(row.get('archive') or 0)
    except (TypeError, ValueError):
        archive = 0
    return archive == 1 or statut == 'archive'

def _score_recherche(query: str, valeurs: list[Any], base: int) -> int:
    q = _normaliser_texte(query or '').strip()
    if not q:
        return base
    tokens = [t for t in q.split() if t]
    textes = [_normaliser_texte(str(v or '')).strip() for v in valeurs if str(v or '').strip()]
    combine = ' '.join(textes)
    score = base
    if any(t == q for t in textes):
        score += 35
    elif any(t.startswith(q) for t in textes):
        score += 25
    elif q in combine:
        score += 15
    if tokens and all(token in combine for token in tokens):
        score += 8
    return score

def _ajouter_item(
    items: list[dict[str, Any]],
    type_resultat: str,
    identifiant: str,
    label: str,
    contexte: str,
    action: str,
    endpoint: str,
    params: dict[str, Any],
    statut: str = '',
    archive: bool = False,
    score: int = 0,
) -> None:
    meta = _TYPES_RECHERCHE[type_resultat]
    item = {
        'type': type_resultat,
        'type_label': meta['label'],
        'icone': meta['icone'],
        'id': identifiant,
        'label': label,
        'libelle': label,
        'sub': contexte,
        'contexte': contexte,
        'action': action,
        'endpoint': endpoint,
        'params': params,
        'statut': statut,
        'archive': archive,
        'score': score,
    }
    items.append(item)

def _items_raccourcis_recherche(query: str) -> list[dict[str, Any]]:
    q = _normaliser_texte(query or '').strip()
    if len(q) < 2:
        return []

    items: list[dict[str, Any]] = []
    tokens = [t for t in q.split() if t]
    for raccourci in _RACCOURCIS_RECHERCHE:
        index = _normaliser_texte(
            ' '.join([raccourci['label'], raccourci['context'], *raccourci['keywords']])
        )
        if q not in index and not (tokens and all(token in index for token in tokens)):
            continue
        score = 125 if any(_normaliser_texte(k) == q for k in raccourci['keywords']) else 95
        _ajouter_item(
            items,
            'action',
            raccourci['id'],
            raccourci['label'],
            raccourci['context'],
            'Ouvrir',
            raccourci['endpoint'],
            dict(raccourci['params']),
            score=score,
        )
    return items

def _trier_items_recherche(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        items,
        key=lambda item: (
            -int(item.get('score') or 0),
            1 if item.get('archive') else 0,
            _TYPES_RECHERCHE.get(item.get('type'), {}).get('ordre', 999),
            item.get('label') or '',
        ),
    )

def normaliser_libelle_navigation(texte: str) -> str:
    """Documentation retirée de la version publique."""
    return ' '.join(_normaliser_texte(texte or '').replace('’', "'").replace('&', ' et ').split())

def _items_navigation_recherche(query: str, raccourcis: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Documentation retirée de la version publique."""
    from navigation import (DESTINATION_PRINCIPALE_PAR_LIBELLE, MOTS_RECHERCHE,
                            catalogue_navigation, parametres_navigation)

    normaliser = normaliser_libelle_navigation
    principales = {normaliser(libelle): ident for libelle, ident in DESTINATION_PRINCIPALE_PAR_LIBELLE.items()}

    q = normaliser(query)
    if len(q) < 2:
        return []
    tokens = q.split()
    deja = {(item['endpoint'], tuple(sorted(item['params'].items()))) for item in raccourcis}
    items = []
    entrees = list(catalogue_navigation())
    ids_par_libelle: dict[str, list[str]] = {}
    for entree in entrees:
        ids_par_libelle.setdefault(normaliser(entree['libelle']), []).append(entree['id'])
    for entree in entrees:
        creation = entree['id'].startswith('creer_')
        label = ('Créer ' + entree['libelle'][0].lower() + entree['libelle'][1:]) if creation else entree['libelle']
        mots = MOTS_RECHERCHE.get(entree['id'], ())

        libelle_norme = normaliser(entree['libelle'])
        principale = principales.get(libelle_norme)
        libelle_partage = (principale is not None and entree['id'] != principale
                           and principale in ids_par_libelle[libelle_norme])
        index = normaliser(' '.join((label, entree['rubrique'], entree['precision'], *mots)))
        if q not in index and not all(token in index for token in tokens):
            continue
        params = parametres_navigation(entree['id'], entree['endpoint'])
        if (entree['endpoint'], tuple(sorted(params.items()))) in deja:
            continue
        _ajouter_item(items, 'action', entree['id'], label,
                      _texte_lisible(entree['rubrique'], entree['precision']),
                      'Ouvrir le parcours' if creation else 'Ouvrir',
                      entree['endpoint'], params,

                      score=_score_recherche(q, [*([] if libelle_partage else [normaliser(label)]),
                                                 *(normaliser(m) for m in mots)], 100))
        items[-1]['source'] = 'navigation'
        items[-1]['type_label'] = 'Action' if creation else 'Écran'
    return items

def _selectionner_suggestions(items: list[dict[str, Any]], limite: int = 12) -> list[dict[str, Any]]:
    tries = _trier_items_recherche(items)
    selection: list[dict[str, Any]] = []
    deja = set()
    compte_par_type: dict[str, int] = {}

    for item in tries:
        cle = (item.get('type'), item.get('id'))
        if cle in deja:
            continue
        type_resultat = item.get('type') or ''
        if compte_par_type.get(type_resultat, 0) >= 2:
            continue
        selection.append(item)
        deja.add(cle)
        compte_par_type[type_resultat] = compte_par_type.get(type_resultat, 0) + 1
        if len(selection) >= limite:
            return selection

    for item in tries:
        cle = (item.get('type'), item.get('id'))
        if cle in deja:
            continue
        selection.append(item)
        deja.add(cle)
        if len(selection) >= limite:
            break
    return selection

def _construire_sections_recherche(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groupes: dict[str, list[dict[str, Any]]] = {}
    for item in _trier_items_recherche(items):
        groupes.setdefault(item['type'], []).append(item)

    sections = []
    for type_resultat, section_items in groupes.items():
        meta = _TYPES_RECHERCHE[type_resultat]
        sections.append({
            'type': type_resultat,
            'label': meta['pluriel'],
            'icone': meta['icone'],
            'ordre': meta['ordre'],
            'items': section_items,
            'total': len(section_items),
            'nb_archives': sum(1 for item in section_items if item.get('archive')),
            'score_max': max(int(item.get('score') or 0) for item in section_items),
        })

    sections.sort(key=lambda section: (-section['score_max'], section['ordre'], section['label']))
    return sections

def recherche_globale(query: str, limite_par_type: int = 20) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    query = (query or '').strip()
    if not query:
        return {
            'locataires': [], 'biens': [], 'flux': [], 'travaux': [], 'documents': [],
            'depenses': [], 'sinistres': [], 'artisans': [], 'societes': [],
            'raccourcis': [], 'items': [], 'suggestions': [], 'sections': [],
            'total': 0,
        }

    q = f'%{query}%'
    limite = max(1, min(int(limite_par_type or 20), 50))
    params_like = (q,)

    locataires = _fetchall_dict("""
        SELECT l.id_locataire, l.identite_complete, l.email_contact, l.telephone,
               l.statut_locataire, COALESCE(l.archive, 0) AS archive,
               b.id_bien, b.adresse_complete
          FROM locataires l
          LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
         WHERE l.id_locataire LIKE ? OR l.identite_complete LIKE ?
            OR l.email_contact LIKE ? OR l.telephone LIKE ?
            OR b.adresse_complete LIKE ?
         ORDER BY COALESCE(l.archive, 0), l.identite_complete
         LIMIT ?
    """, params_like * 5 + (limite,))

    biens = _fetchall_dict("""
        SELECT b.id_bien, b.adresse_complete, b.type_lot, b.statut_bien,
               b.loyer_hc_base, COALESCE(b.archive, 0) AS archive,
               s.id_societe, s.nom_societe
          FROM biens b
          LEFT JOIN societes s ON b.id_societe = s.id_societe
         WHERE b.id_bien LIKE ? OR b.adresse_complete LIKE ?
            OR b.type_lot LIKE ? OR s.nom_societe LIKE ?
         ORDER BY COALESCE(b.archive, 0), b.adresse_complete
         LIMIT ?
    """, params_like * 4 + (limite,))

    motifs_imprimes = tuple(motifs_numero_stocke(query))
    suffixes_exacts = (query, *motifs_imprimes) if motifs_imprimes else ()
    ou_numero_imprime = ''.join(' OR lower(substr(f.numero_quittance, -length(?))) = lower(?)' for _ in suffixes_exacts)
    ou_numero_imprime += ' OR lower(f.id_transaction) = lower(?)' if motifs_imprimes else ''
    params_suffixes = tuple(valeur for suffixe in suffixes_exacts for valeur in (suffixe, suffixe))
    params_suffixes += (query,) if motifs_imprimes else ()
    contenance_transaction = '(0 AND f.id_transaction LIKE ?)' if motifs_imprimes else 'f.id_transaction LIKE ?'
    contenance_numero = '(0 AND f.numero_quittance LIKE ?)' if motifs_imprimes else 'f.numero_quittance LIKE ?'
    flux = _fetchall_dict(f"""
        SELECT f.id_transaction, f.id_locataire, f.mois_facturation, f.total_appele,
               f.total_encaisse_reel, f.statut_paiement, f.numero_quittance,
               COALESCE(f.archive, 0) AS archive,
               l.identite_complete, b.adresse_complete
          FROM flux_financiers f
          LEFT JOIN locataires l ON f.id_locataire = l.id_locataire
          LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
         WHERE {contenance_transaction} OR f.mois_facturation LIKE ?
            OR {contenance_numero} OR f.notes_paiement LIKE ?
            OR l.identite_complete LIKE ? OR b.adresse_complete LIKE ?{ou_numero_imprime}
         ORDER BY COALESCE(f.archive, 0), f.mois_facturation DESC
         LIMIT ?
    """, params_like * 6 + params_suffixes + (limite,))

    travaux_res = _fetchall_dict("""
        SELECT t.id_travaux, t.description, t.statut, t.montant_ttc,
               t.type_travaux, t.prestataire, t.date_debut,
               COALESCE(t.archive, 0) AS archive,
               b.adresse_complete
          FROM travaux t
          LEFT JOIN biens b ON t.id_bien = b.id_bien
         WHERE t.id_travaux LIKE ? OR t.description LIKE ?
            OR t.prestataire LIKE ? OR t.type_travaux LIKE ?
            OR t.notes LIKE ? OR b.adresse_complete LIKE ?
         ORDER BY COALESCE(t.archive, 0), t.date_debut DESC
         LIMIT ?
    """, params_like * 6 + (limite,))

    documents_res = _fetchall_dict("""
        SELECT d.id_document, d.type_entite, d.id_entite, d.type_document,
               d.nom_fichier, d.nom_affiche, d.date_emission, d.date_expiration,
               d.statut, d.notes, COALESCE(d.archive, 0) AS archive,
               d.annee_document, d.niveau_exploitation,
               CASE d.type_entite
                 WHEN 'locataire' THEN l.identite_complete
                 WHEN 'bien'      THEN b.adresse_complete
                 WHEN 'societe'   THEN s.nom_societe
                 WHEN 'artisan'   THEN a.nom
               END AS libelle_entite
          FROM documents d
          LEFT JOIN locataires l ON d.type_entite = 'locataire' AND d.id_entite = l.id_locataire
          LEFT JOIN biens b      ON d.type_entite = 'bien'      AND d.id_entite = b.id_bien
          LEFT JOIN societes s   ON d.type_entite = 'societe'   AND d.id_entite = s.id_societe
          LEFT JOIN artisans a   ON d.type_entite = 'artisan'   AND d.id_entite = a.id_artisan
         WHERE d.id_document LIKE ? OR d.type_document LIKE ?
            OR d.nom_fichier LIKE ? OR d.nom_affiche LIKE ?
            OR d.notes LIKE ? OR CAST(d.annee_document AS TEXT) LIKE ?
            OR l.identite_complete LIKE ? OR b.adresse_complete LIKE ?
            OR s.nom_societe LIKE ? OR a.nom LIKE ?
         ORDER BY COALESCE(d.archive, 0), d.date_emission DESC, d.id_document DESC
         LIMIT ?
    """, params_like * 10 + (limite,))

    depenses = _fetchall_dict("""
        SELECT d.id_depense, d.date_depense, d.categorie, d.sous_categorie,
               d.libelle, d.montant, d.fournisseur, d.reference, d.rapproche,
               COALESCE(d.archive, 0) AS archive,
               b.adresse_complete, s.nom_societe
          FROM depenses d
          LEFT JOIN biens b ON d.id_bien = b.id_bien
          LEFT JOIN societes s ON d.id_societe = s.id_societe
         WHERE d.id_depense LIKE ? OR d.libelle LIKE ?
            OR d.categorie LIKE ? OR d.sous_categorie LIKE ?
            OR d.fournisseur LIKE ? OR d.reference LIKE ?
            OR d.notes LIKE ? OR b.adresse_complete LIKE ?
            OR s.nom_societe LIKE ?
         ORDER BY COALESCE(d.archive, 0), d.date_depense DESC
         LIMIT ?
    """, params_like * 9 + (limite,))

    sinistres = _fetchall_dict("""
        SELECT s.id_sinistre, s.date_sinistre, s.nature, s.description,
               s.assureur, s.num_declaration, s.statut,
               COALESCE(s.archive, 0) AS archive,
               b.adresse_complete
          FROM sinistres s
          LEFT JOIN biens b ON s.id_bien = b.id_bien
         WHERE s.id_sinistre LIKE ? OR s.nature LIKE ?
            OR s.description LIKE ? OR s.assureur LIKE ?
            OR s.num_declaration LIKE ? OR s.notes LIKE ?
            OR b.adresse_complete LIKE ?
         ORDER BY COALESCE(s.archive, 0), s.date_sinistre DESC
         LIMIT ?
    """, params_like * 7 + (limite,))

    artisans = _fetchall_dict("""
        SELECT id_artisan, nom, metier, telephone, email, adresse,
               nb_interventions, derniere_intervention, COALESCE(archive, 0) AS archive
          FROM artisans
         WHERE id_artisan LIKE ? OR nom LIKE ? OR metier LIKE ?
            OR telephone LIKE ? OR email LIKE ? OR adresse LIKE ? OR notes LIKE ?
         ORDER BY COALESCE(archive, 0), nom
         LIMIT ?
    """, params_like * 7 + (limite,))

    societes = _fetchall_dict("""
        SELECT id_societe, nom_societe, forme_juridique, siren, siret,
               adresse_siege, regime_fiscal, COALESCE(archive, 0) AS archive
          FROM societes
         WHERE id_societe LIKE ? OR nom_societe LIKE ?
            OR forme_juridique LIKE ? OR siren LIKE ?
            OR siret LIKE ? OR adresse_siege LIKE ?
         ORDER BY COALESCE(archive, 0), nom_societe
         LIMIT ?
    """, params_like * 6 + (limite,))

    items: list[dict[str, Any]] = _items_raccourcis_recherche(query)
    items.extend(_items_navigation_recherche(query, items))

    for row in locataires:
        archive = _est_archive(row)
        statut = row.get('statut_locataire') or ('Archive' if archive else '')
        _ajouter_item(
            items, 'locataire', row['id_locataire'],
            row.get('identite_complete') or row['id_locataire'],
            _texte_lisible(row.get('adresse_complete'), row.get('email_contact')),
            'Ouvrir fiche', 'locataires.locataires_modifier',
            {'id_locataire': row['id_locataire']},
            statut=statut, archive=archive,
            score=_score_recherche(query, [
                row.get('identite_complete'), row.get('id_locataire'),
                row.get('email_contact'), row.get('adresse_complete')
            ], 100),
        )

    for row in biens:
        archive = _est_archive(row)
        statut = row.get('statut_bien') or ('Archive' if archive else '')
        _ajouter_item(
            items, 'bien', row['id_bien'],
            row.get('adresse_complete') or row['id_bien'],
            _texte_lisible(row.get('type_lot'), row.get('nom_societe')),
            'Ouvrir bien', 'biens.biens_modifier',
            {'id_bien': row['id_bien']},
            statut=statut, archive=archive,
            score=_score_recherche(query, [
                row.get('adresse_complete'), row.get('id_bien'),
                row.get('type_lot'), row.get('nom_societe')
            ], 95),
        )

    for row in documents_res:
        archive = _est_archive(row)
        statut = 'Archive' if archive else (row.get('statut') or '')
        label = row.get('type_document') or row.get('nom_affiche') or row.get('nom_fichier') or row['id_document']
        contexte = _texte_lisible(
            row.get('libelle_entite') or row.get('id_entite'),
            row.get('nom_affiche') or row.get('nom_fichier'),
            row.get('date_expiration') and f"Expire le {row.get('date_expiration')}",
        )
        _ajouter_item(
            items, 'document', row['id_document'],
            label, contexte,
            'Ouvrir document', 'documents.documents_modifier',
            {'id_document': row['id_document']},
            statut=statut, archive=archive,
            score=_score_recherche(query, [
                row.get('type_document'), row.get('nom_affiche'), row.get('nom_fichier'),
                row.get('notes'), row.get('libelle_entite'), row.get('annee_document')
            ], 90),
        )

    for row in depenses:
        archive = _est_archive(row)
        statut = 'Archive' if archive else ('Rapprochee' if row.get('rapproche') else 'A rapprocher')
        _ajouter_item(
            items, 'depense', row['id_depense'],
            row.get('libelle') or row.get('reference') or row['id_depense'],
            _texte_lisible(row.get('categorie'), row.get('fournisseur'), row.get('adresse_complete'), row.get('date_depense')),
            'Ouvrir depense', 'depenses.depense_modifier',
            {'id_depense': row['id_depense']},
            statut=statut, archive=archive,
            score=_score_recherche(query, [
                row.get('libelle'), row.get('categorie'), row.get('sous_categorie'),
                row.get('fournisseur'), row.get('reference'), row.get('adresse_complete'),
                row.get('nom_societe')
            ], 88),
        )

    from db.loyers import statut_affiche_flux
    for row in flux:
        archive = _est_archive(row)
        statut = statut_affiche_flux(row) or ('Archive' if archive else '')
        numero_imprime = numero_affiche_flux(row)
        _ajouter_item(
            items, 'flux', row['id_transaction'],
            numero_imprime or row.get('id_transaction') or 'Flux',
            _texte_lisible(row.get('mois_facturation'), row.get('identite_complete'), row.get('adresse_complete')),
            'Voir quittance', 'flux.quittance_apercu',
            {'id_transaction': row['id_transaction']},
            statut=statut, archive=archive,
            score=_score_recherche(query, [
                row.get('id_transaction'), row.get('mois_facturation'), row.get('numero_quittance'), numero_imprime,
                row.get('identite_complete'), row.get('adresse_complete')
            ], 84),
        )

    for row in travaux_res:
        archive = _est_archive(row)
        statut = row.get('statut') or ('Archive' if archive else '')
        _ajouter_item(
            items, 'travaux', row['id_travaux'],
            row.get('description') or row['id_travaux'],
            _texte_lisible(row.get('type_travaux'), row.get('prestataire'), row.get('adresse_complete')),
            'Ouvrir travaux', 'travaux.travaux_modifier',
            {'id_travaux': row['id_travaux']},
            statut=statut, archive=archive,
            score=_score_recherche(query, [
                row.get('description'), row.get('prestataire'), row.get('type_travaux'),
                row.get('adresse_complete')
            ], 82),
        )

    for row in sinistres:
        archive = _est_archive(row)
        statut = row.get('statut') or ('Archive' if archive else '')
        _ajouter_item(
            items, 'sinistre', row['id_sinistre'],
            row.get('nature') or row.get('description') or row['id_sinistre'],
            _texte_lisible(row.get('adresse_complete'), row.get('assureur'), row.get('date_sinistre')),
            'Ouvrir sinistre', 'sinistres.sinistres_modifier',
            {'id_sinistre': row['id_sinistre']},
            statut=statut, archive=archive,
            score=_score_recherche(query, [
                row.get('nature'), row.get('description'), row.get('assureur'),
                row.get('num_declaration'), row.get('adresse_complete')
            ], 78),
        )

    for row in artisans:
        archive = _est_archive(row)
        _ajouter_item(
            items, 'artisan', row['id_artisan'],
            row.get('nom') or row['id_artisan'],
            _texte_lisible(row.get('metier'), row.get('telephone'), row.get('email')),
            'Ouvrir artisan', 'artisans.artisans_modifier',
            {'id_artisan': row['id_artisan']},
            statut='Archive' if archive else '',
            archive=archive,
            score=_score_recherche(query, [
                row.get('nom'), row.get('metier'), row.get('telephone'),
                row.get('email'), row.get('adresse')
            ], 74),
        )

    for row in societes:
        archive = _est_archive(row)
        _ajouter_item(
            items, 'societe', row['id_societe'],
            row.get('nom_societe') or row['id_societe'],
            _texte_lisible(row.get('forme_juridique'), row.get('siren'), row.get('adresse_siege')),
            'Ouvrir societe', 'societes.societes_modifier',
            {'id_societe': row['id_societe']},
            statut='Archive' if archive else (row.get('regime_fiscal') or ''),
            archive=archive,
            score=_score_recherche(query, [
                row.get('nom_societe'), row.get('id_societe'), row.get('forme_juridique'),
                row.get('siren'), row.get('siret'), row.get('adresse_siege')
            ], 70),
        )

    items = _trier_items_recherche(items)
    sections = _construire_sections_recherche(items)
    return {
        'locataires': locataires,
        'biens': biens,
        'flux': flux,
        'travaux': travaux_res,
        'documents': documents_res,
        'depenses': depenses,
        'sinistres': sinistres,
        'artisans': artisans,
        'societes': societes,
        'raccourcis': [item for item in items if item['type'] == 'action'],
        'items': items,
        'suggestions': _selectionner_suggestions(items),
        'sections': sections,
        'total': len(items),
        'types_couverts': [section['type'] for section in sections],
    }

def rechercher_documents(
    requete: str,
    type_document: str | None = None,
    annee_document: int | None = None,
    id_bien: str | None = None,
    page: int = 1,
    par_page: int = 20,
    inclure_archives: bool = False,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""

    page = max(1, int(page or 1))
    par_page = max(1, min(100, int(par_page or 20)))
    offset = (page - 1) * par_page

    filtres_appliques = {
        'type_document': type_document or '',
        'annee_document': annee_document or None,
        'id_bien': id_bien or '',
        'inclure_archives': bool(inclure_archives),
    }

    requete_fts = _preparer_requete_fts5(requete)

    if not requete_fts:
        return {
            'requete_saisie': requete or '',
            'requete_fts': None,
            'resultats': [],
            'total': 0,
            'page': page,
            'par_page': par_page,
            'pages_total': 0,
            'filtres_appliques': filtres_appliques,
        }

    clauses = ["documents_fts MATCH ?"]
    params: list[Any] = [requete_fts]

    if type_document:
        clauses.append("d.type_document = ?")
        params.append(type_document)
    if annee_document:
        clauses.append("d.annee_document = ?")
        params.append(int(annee_document))

    if not inclure_archives:
        clauses.append("(d.statut IS NULL OR d.statut != 'Archive')")
    joins_extra = ""
    if id_bien:
        joins_extra = " JOIN document_biens db ON db.id_document = d.id_document"
        clauses.append("db.id_bien = ?")
        params.append(id_bien)

    where_sql = " AND ".join(clauses)

    sql_data = f"""
        SELECT
            d.id_document,
            d.nom_fichier,
            d.type_document,
            d.type_document_sous_type,
            d.annee_document,
            d.niveau_exploitation,
            d.chemin_fichier_absolu,
            d.date_emission,
            snippet(documents_fts, 3, '[[MARK]]', '[[/MARK]]', '…', 20) AS snippet_texte,
            bm25(documents_fts) AS score_bm25
        FROM documents_fts
        JOIN documents d ON d.rowid = documents_fts.rowid
        {joins_extra}
        WHERE {where_sql}
        ORDER BY score_bm25 ASC
        LIMIT ? OFFSET ?
    """

    sql_count = f"""
        SELECT COUNT(*)
        FROM documents_fts
        JOIN documents d ON d.rowid = documents_fts.rowid
        {joins_extra}
        WHERE {where_sql}
    """

    with get_db_context() as conn:
        total = conn.execute(sql_count, params).fetchone()[0]
        rows = conn.execute(
            sql_data, [*params, par_page, offset]
        ).fetchall()

    resultats = []
    for r in rows:
        resultats.append({
            'id_document': r['id_document'],
            'nom_fichier': r['nom_fichier'] or '',
            'type_document': r['type_document'] or '',
            'type_document_sous_type': r['type_document_sous_type'] or '',
            'annee_document': r['annee_document'],
            'niveau_exploitation': r['niveau_exploitation'] or '',
            'chemin_fichier_absolu': r['chemin_fichier_absolu'] or '',
            'date_emission': r['date_emission'] or '',
            'snippet': r['snippet_texte'] or '',
            'score_bm25': r['score_bm25'],
        })

    pages_total = (total + par_page - 1) // par_page if total else 0
    return {
        'requete_saisie': requete or '',
        'requete_fts': requete_fts,
        'resultats': resultats,
        'total': total,
        'page': page,
        'par_page': par_page,
        'pages_total': pages_total,
        'filtres_appliques': filtres_appliques,
    }

def rebuild_fts_index() -> int:
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute("DELETE FROM documents_fts")
        conn.execute("""
            INSERT INTO documents_fts(rowid, id_document, nom_fichier,
                                       type_document, ocr_texte_integral)
            SELECT rowid, id_document, nom_fichier,
                   type_document, COALESCE(ocr_texte_integral, '')
            FROM documents
        """)
        nb = conn.execute("SELECT COUNT(*) FROM documents_fts").fetchone()[0]
    return int(nb)

def compter_documents_indexes() -> dict[str, int]:
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        nb_docs = conn.execute(
            "SELECT COUNT(*) FROM documents"
        ).fetchone()[0]
        nb_ocr = conn.execute(
            "SELECT COUNT(*) FROM documents "
            "WHERE ocr_texte_integral IS NOT NULL "
            "  AND TRIM(ocr_texte_integral) != ''"
        ).fetchone()[0]
        nb_fts = conn.execute(
            "SELECT COUNT(*) FROM documents_fts"
        ).fetchone()[0]
    return {
        'nb_documents': int(nb_docs),
        'nb_documents_avec_ocr': int(nb_ocr),
        'nb_documents_fts': int(nb_fts),
    }

def lister_types_documents_indexes() -> list[str]:
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        rows = conn.execute("""
            SELECT DISTINCT type_document
            FROM documents
            WHERE type_document IS NOT NULL AND TRIM(type_document) != ''
            ORDER BY type_document
        """).fetchall()
    return [r['type_document'] for r in rows]

def lister_annees_documents_indexes() -> list[int]:
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        rows = conn.execute("""
            SELECT DISTINCT annee_document
            FROM documents
            WHERE annee_document IS NOT NULL
            ORDER BY annee_document DESC
        """).fetchall()
    return [int(r['annee_document']) for r in rows]

_TYPE_DOC_REGLES: list[tuple[re.Pattern, str]] = []

def _init_regles_type_doc() -> None:
    """Documentation retirée de la version publique."""

    regles_brutes = [

        (r'QUITTANCE\s+DE\s+LOYER|quittance', 'quittance_loyer', True),

        (r'DECOMPTE\s+(?:DES?\s+)?FRAIS\s+NOTARI'
         r'|FRAIS\s+NOTARI[EÉeé]'
         r'|HONORAIRES\s+NOTARI',
         'decompte_frais_notaries', True),

        (r'ACTE\s+(?:DE\s+)?VENTE|ACTE\s+AUTHENTIQUE', 'acte_notarie_acquisition', True),

        (r'PROC[EÈeè]S[\s\-]VERBAL|PV\s+AG|\bAssembl[eé]e\s+G[eé]n[eé]rale\b', 'pv_ag_sci', True),

        (r'\bLiasse\b.*2072|2072.*\bLiasse\b|\b2072\b', 'liasse_fiscale_2072', True),

        (r'\bLiasse\b.*2065|2065.*\bLiasse\b|\b2065\b', 'liasse_fiscale_2065', True),

        (r'(?:bail|contrat\s+de\s+location)[^\n]{0,80}meub[lL][eéèê]'
         r'|meub[lL][eéèê][^\n]{0,80}(?:bail|contrat\s+de\s+location)',
         'bail_meuble', False),

        (r'BAIL|contrat\s+de\s+location|bail\s+habitation', 'bail_nu', True),

        (r'TAXE\s+FONCI[EÈeè]RE'
         r'|AVIS\s+DE\s+TAXE\s+FONCI[EÈeè]RE'
         r'|taxe\s+fonci[eè]re'
         r'|imp[oô]t\s+foncier'
         r'|propri[eé]t[eé]s?\s+b[aâ]ties',
         'taxe_fonciere', True),

        (r'\bDPE\b|Diagnostic\s+de\s+Performance\s+[EÉeé]nerg', 'diagnostic_dpe', True),

        (r'K[\s\-]?bis|KBIS|extrait\s+Kbis', 'kbis', True),

        (r'\bSTATUTS\b', 'statuts_sci', True),

        (r'[EÉeé]tat\s+des\s+lieux.*sortie|sortie.*[EÉeé]tat\s+des\s+lieux', 'etat_des_lieux_sortie', True),

        (r'[EÉeé]tat\s+des\s+lieux', 'etat_des_lieux_entree', True),

        (r'ATTESTATION\s+ASSURANCE|PNO|propri[eé]taire\s+non\s+occupant', 'assurance_pno', True),

        (r'R[EÉeé]GULARISATION\s+DE\s+CHARGES', 'regularisation_charges', True),

        (r'd[eé]compte\s+frais\s+notari|frais\s+notari[eé]s?', 'decompte_frais_notaries', True),

        (r'd[eé]compte.*charges|charges.*d[eé]compte', 'decompte_charges_annuel', True),

        (r'D[EÉeé]COMPTE|CRG|gestion\s+locative', 'compte_rendu_gestion_mensuel', True),

        (r'\bDEVIS\b', 'devis_travaux', True),

        (r'\bFACTURE\b', 'facture_travaux', True),
    ]
    for pattern_str, type_doc, dotall in regles_brutes:
        try:
            flags = re.IGNORECASE | re.UNICODE
            if dotall:
                flags |= re.DOTALL
            _TYPE_DOC_REGLES.append((re.compile(pattern_str, flags), type_doc))
        except re.error:

            pass

_init_regles_type_doc()

_MOTS_CLES_MONTANT_FINAL_FORT = (
    r'(?:TOTAL\s+FINAL|TOTAL\s+TTC|TOTAL\s+TAXE|Net\s+[àa]\s+payer|Prix\s+de\s+vente)'
)

_FORMAT_MONTANT_SANS_EURO = (
    r'(\d{1,3}(?:[\s\xa0]\d{3})*[,.]\d{1,2}|\d{4,}[,.]\d{1,2})'
)
_PAT_MONTANT_FINAL_SANS_EURO = re.compile(
    _MOTS_CLES_MONTANT_FINAL_FORT
    + r'[^\d]{0,100}'
    + _FORMAT_MONTANT_SANS_EURO,
    re.IGNORECASE,
)

_MOTS_CLES_MONTANT_FINAL = (
    r'(?:TOTAL\s+FINAL|TOTAL\s+TTC|TOTAL\s+TAXE|Prix\s+de\s+vente|Net\s+[àa]\s+payer)'
    r'\s*[:\s]*'
)

_MOTS_CLES_MONTANT = (
    r'(?:Montant|Total|TTC|Net\s+[àa]\s+payer|Somme\s+de|R[eè]glement)'
    r'\s*[:\s]*'
)

_FORMAT_MONTANT = (
    r'(\d{1,3}(?:[\s\xa0]\d{3})*(?:[.,]\d{1,2})?|\d+[.,]\d{1,2})'
    r'\s*(?:EUR|€|euros?)'
)
_PAT_MONTANT_FINAL = re.compile(
    _MOTS_CLES_MONTANT_FINAL + _FORMAT_MONTANT, re.IGNORECASE
)
_PAT_MONTANT_CONTEXTUEL = re.compile(
    _MOTS_CLES_MONTANT + _FORMAT_MONTANT, re.IGNORECASE
)
_PAT_MONTANT_FALLBACK = re.compile(_FORMAT_MONTANT, re.IGNORECASE)

_MONTANT_MAX_CENTS = 100_000_000

_MONTANT_MAX_CENTS_ACTE = 10_000_000_000

_PAT_NUMERO_PIECE = re.compile(
    r'(?:N[o°]\.?\s|Ref(?:erence)?\.?\s*:\s*|[Rr][eé]f[eé]rence\s*:\s*)'
    r'([A-Z0-9][A-Z0-9/\-]{2,19})',
    re.IGNORECASE
)

_PAT_DENOMINATION_KBIS = re.compile(
    r'D[eé]nomination(?:\s+ou\s+raison\s+sociale)?\s*:?\s*([A-ZÉÈÊËÀÂÙÛÜÎÏÔŒÆÇ'
    r'0-9][A-ZÉÈÊËÀÂÙÛÜÎÏÔŒÆÇ0-9 \-\'.&]{0,79})'
    r'|Raison\s+sociale\s*:?\s*([A-ZÉÈÊËÀÂÙÛÜÎÏÔŒÆÇ0-9][A-ZÉÈÊËÀÂÙÛÜÎÏÔŒÆÇ0-9 \-\'.&]{0,79})',
    re.IGNORECASE,
)

def _normaliser_texte(texte: str) -> str:
    """Documentation retirée de la version publique."""
    nfd = unicodedata.normalize('NFD', texte)
    sans_accents = ''.join(c for c in nfd if unicodedata.category(c) != 'Mn')
    return sans_accents.lower()

def _extraire_type_document(texte_complet: str) -> tuple[str | None, float]:
    """Documentation retirée de la version publique."""
    if not texte_complet:
        return None, 0.0
    for pattern, type_doc in _TYPE_DOC_REGLES:
        if pattern.search(texte_complet):
            return type_doc, 0.85
    return None, 0.0

def _montant_str_vers_cents(montant_str: str) -> int | None:
    """Documentation retirée de la version publique."""
    if not montant_str:
        return None
    try:

        s = montant_str.strip().replace('\xa0', '').replace(' ', '')

        if ',' in s and '.' in s:

            s = s.replace('.', '').replace(',', '.')
        elif ',' in s:
            s = s.replace(',', '.')
        valeur = float(s)
        return int(round(valeur * 100))
    except (ValueError, TypeError):
        return None

def _extraire_montant_cents(texte: str, type_document: str | None = None) -> tuple[int | None, float]:
    """Documentation retirée de la version publique."""
    if not texte:
        return None, 0.0

    seuil = _MONTANT_MAX_CENTS_ACTE if type_document == 'acte_notarie_acquisition' else _MONTANT_MAX_CENTS

    tous_finals_sans_euro = list(_PAT_MONTANT_FINAL_SANS_EURO.finditer(texte))
    if tous_finals_sans_euro:
        m = tous_finals_sans_euro[-1]
        cents = _montant_str_vers_cents(m.group(1))
        if cents is not None and 0 < cents <= seuil:
            return cents, 0.9

    tous_finals = list(_PAT_MONTANT_FINAL.finditer(texte))
    if tous_finals:
        m = tous_finals[-1]
        cents = _montant_str_vers_cents(m.group(1))
        if cents is not None and 0 < cents <= seuil:
            return cents, 0.9

    m = _PAT_MONTANT_CONTEXTUEL.search(texte)
    if m:
        cents = _montant_str_vers_cents(m.group(1))
        if cents is not None and 0 < cents <= seuil:
            return cents, 0.8

    m = _PAT_MONTANT_FALLBACK.search(texte)
    if m:
        cents = _montant_str_vers_cents(m.group(1))
        if cents is not None and 0 < cents <= seuil:
            return cents, 0.5

    return None, 0.0

def _extraire_numero_piece(texte: str) -> tuple[str | None, float]:
    """Documentation retirée de la version publique."""
    if not texte:
        return None, 0.0
    m = _PAT_NUMERO_PIECE.search(texte)
    if m:
        valeur = (m.group(1) or '').strip()
        if valeur:
            return valeur, 0.75
    return None, 0.0

def _chercher_locataire_suggere(
    texte: str,
    id_bien: str,
) -> tuple[str | None, float]:
    """Documentation retirée de la version publique."""
    if not texte or not id_bien:
        return None, 0.0

    try:
        with get_db_context() as conn:
            rows = conn.execute(
                """SELECT id_locataire, identite_complete
                     FROM locataires
                    WHERE id_bien_affecte = ?
                      AND (archive = 0 OR archive IS NULL)
                    ORDER BY statut_locataire, identite_complete""",
                (id_bien,)
            ).fetchall()
    except Exception:  # noqa: BLE001
        return None, 0.0

    if not rows:
        return None, 0.0

    texte_norme = _normaliser_texte(texte)
    candidats = []

    for row in rows:
        identite = (row['identite_complete'] or '').strip()
        if not identite:
            continue
        identite_norme = _normaliser_texte(identite)

        if identite_norme in texte_norme:
            candidats.append((row['id_locataire'], 0.9))
            continue

        tokens = [t for t in identite_norme.split() if len(t) >= 3]
        tokens_presents = [t for t in tokens if t in texte_norme]
        if len(tokens) >= 2 and len(tokens_presents) >= 2:
            candidats.append((row['id_locataire'], 0.7))
        elif len(tokens) == 1 and len(tokens_presents) == 1:
            candidats.append((row['id_locataire'], 0.5))

    if len(candidats) == 1:
        return candidats[0][0], candidats[0][1]

    return None, 0.0

def _extraire_denomination_kbis(texte: str) -> tuple[str | None, float]:
    """Documentation retirée de la version publique."""
    if not texte:
        return None, 0.0
    m = _PAT_DENOMINATION_KBIS.search(texte)
    if not m:
        return None, 0.0

    nom_brut = (m.group(1) or m.group(2) or '').strip()
    if not nom_brut:
        return None, 0.0
    nom = nom_brut.upper().strip()
    return nom, 0.85

def _chercher_societe_par_denomination(
    nom_entite: str,
) -> tuple[str | None, float]:
    """Documentation retirée de la version publique."""
    if not nom_entite:
        return None, 0.0
    nom_norme = _normaliser_texte(nom_entite)
    try:
        with get_db_context() as conn:
            rows = conn.execute(
                "SELECT id_societe, nom_societe FROM societes "
                "WHERE archive = 0 OR archive IS NULL "
                "ORDER BY nom_societe"
            ).fetchall()
    except Exception:  # noqa: BLE001
        return None, 0.0

    candidats = []
    for row in rows:
        nom_soc = (row['nom_societe'] or '').strip()
        if not nom_soc:
            continue
        nom_soc_norme = _normaliser_texte(nom_soc)

        if nom_norme == nom_soc_norme:
            return row['id_societe'], 0.95

        if len(nom_soc_norme) >= 4 and len(nom_norme) >= 4:
            if nom_soc_norme in nom_norme or nom_norme in nom_soc_norme:
                candidats.append((row['id_societe'], 0.75))

    if len(candidats) == 1:
        return candidats[0][0], candidats[0][1]

    return None, 0.0

def extraire_metadonnees_document(
    ocr_texte: str,
    nom_fichier: str = '',
    id_bien: str | None = None,
) -> dict:
    """Documentation retirée de la version publique."""
    ocr = (ocr_texte or '').strip()
    nom = (nom_fichier or '').strip()

    texte_complet = (ocr + '\n' + nom) if nom else ocr

    type_doc, conf_type = _extraire_type_document(texte_complet)

    montant_cents, conf_montant = _extraire_montant_cents(ocr, type_doc)

    numero_piece, conf_num = _extraire_numero_piece(ocr)

    locataire_id, conf_loc = (None, 0.0)
    if id_bien and ocr:
        locataire_id, conf_loc = _chercher_locataire_suggere(ocr, id_bien)

    entite_detectee, conf_entite = (None, 0.0)
    entite_detectee_id = None
    if ocr:
        entite_detectee, conf_entite = _extraire_denomination_kbis(ocr)
        if entite_detectee:
            entite_detectee_id, _ = _chercher_societe_par_denomination(entite_detectee)

    return {
        'type_document':        type_doc,
        'montant_cents':        montant_cents,
        'numero_piece':         numero_piece,
        'locataire_suggere_id': locataire_id,
        'entite_detectee':      entite_detectee,
        'entite_detectee_id':   entite_detectee_id,
        'confiance': {
            'type_document':        conf_type,
            'montant_cents':        conf_montant,
            'numero_piece':         conf_num,
            'locataire_suggere_id': conf_loc,
            'entite_detectee':      conf_entite,
        },
    }
