"""Documentation retirée de la version publique."""
from __future__ import annotations

import logging
from datetime import date as _date, datetime as _datetime
from typing import Any
from urllib.parse import quote

from dateutil.relativedelta import relativedelta

from db.core import fetchall, fetchone, get_db_context
from db.ventilation_loyers import ventiler_chaine_locataire
from db.alertes import (
    _MAPPING_TYPES_DOC_BIENS,
    _charger_durees_validite_niveau3,
    _label_humain_type_niveau3,
    _obligations_pour_usage,
    types_couvrant,
)
from services.controle_bascule import (
    STATUTS_REPRISE_DIRECT,
    STATUT_REPRISE_A_PREPARER,
    STATUT_REPRISE_PRET_SAISIE,
    STATUT_REPRISE_DOUBLE_SUIVI,
    STATUT_REPRISE_EXPLOITABLE,
    determiner_statut_reprise_direct,
    diagnostiquer_bien,
)
from services.gestion_deleguee_synthese import (
    resumer_preuves_gestion_deleguee_bien,
)
from services.validite_dpe import (
    choisir_dpe, est_dpe_individuel, evaluer_validite_dpe, nom_evoque_collectif,
)

SEUIL_BIENTOT_EXPIRE_JOURS = 90
DPE_COPROPRIETE_TYPES = {'dpe_copropriete'}
STATUTS_PREUVE = ('present', 'manquant', 'incertain', 'non_evaluable')

_META_STATUTS_PREUVE = {
    'present': {'libelle': 'Present', 'classe': 'success'},
    'manquant': {'libelle': 'Manquant', 'classe': 'danger'},
    'incertain': {'libelle': 'Incertain', 'classe': 'warning'},
    'non_evaluable': {'libelle': 'Non evaluable', 'classe': 'secondary'},
}

def _parse_date_iso(valeur: str | None) -> _date | None:
    """Documentation retirée de la version publique."""
    if not valeur:
        return None
    try:
        return _datetime.strptime(valeur.strip()[:10], '%Y-%m-%d').date()
    except (ValueError, AttributeError):
        return None

def _documents_lies_au_bien(id_bien: str) -> list[dict[str, Any]]:
    """Documentation retirée de la version publique."""
    legacy = fetchall("""
        SELECT id_document, type_document, date_emission, date_expiration,
               nom_affiche, nom_fichier, statut, archive,
               niveau_exploitation, date_ocr, score_classification,
               'legacy' AS origine_lien
        FROM documents
        WHERE type_entite = 'bien'
          AND id_entite = ?
          AND COALESCE(archive, 0) = 0
          AND (statut IS NULL OR statut != 'Archivé')
    """, (id_bien,))

    niveau3 = fetchall("""
        SELECT d.id_document, d.type_document, d.date_emission, d.date_expiration,
               d.nom_affiche, d.nom_fichier, d.statut, d.archive,
               d.niveau_exploitation, d.date_ocr, d.score_classification,
               'niveau3' AS origine_lien
        FROM documents d
        JOIN document_biens db ON db.id_document = d.id_document
        WHERE db.id_bien = ?
          AND COALESCE(d.archive, 0) = 0
          AND (d.statut IS NULL OR d.statut != 'Archivé')
    """, (id_bien,))

    vus: dict[str, dict[str, Any]] = {}
    for row in list(legacy) + list(niveau3):
        d = dict(row)
        cle = d['id_document']
        if cle not in vus:
            vus[cle] = d
    return list(vus.values())

def _documents_par_type(documents_lies: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Documentation retirée de la version publique."""
    index: dict[str, list[dict[str, Any]]] = {}
    for d in documents_lies:
        cle = (d.get('type_document') or '').strip()
        if not cle:
            continue
        index.setdefault(cle, []).append(d)
    return index

def _matcher_documents_pour_obligation(
    type_technique: str,
    label_humain: str,
    docs_par_type: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Documentation retirée de la version publique."""
    cles_acceptees: set[str] = {label_humain} | types_couvrant(type_technique)

    cles_acceptees -= DPE_COPROPRIETE_TYPES

    trouves: list[dict[str, Any]] = []
    for cle in cles_acceptees:
        for d in docs_par_type.get(cle, []):
            trouves.append(d)

    vus: set[str] = set()
    uniques: list[dict[str, Any]] = []
    for d in trouves:
        if d['id_document'] not in vus:
            vus.add(d['id_document'])
            uniques.append(d)
    return uniques

def _duree_validite_pour_type(type_document: str | None,
                              durees: dict[str, Any]) -> int | None:
    """Documentation retirée de la version publique."""
    t = (type_document or '').strip()
    if not t:
        return None
    if t in durees and durees[t]:
        return durees[t]
    for tech in _MAPPING_TYPES_DOC_BIENS.get(t, []):
        if durees.get(tech):
            return durees[tech]
    return None

def _evaluer_statut(documents_couvrants: list[dict[str, Any]],
                    aujourd_hui: _date | None = None,
                    durees_validite: dict[str, Any] | None = None) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    if aujourd_hui is None:
        aujourd_hui = _date.today()

    if not documents_couvrants:
        return {
            'code_statut':         'manquant',
            'libelle_statut':      'Manquant',
            'classe_css':          'danger',
            'document_principal':  None,
            'jours_restants':      None,
            'tous_documents':      [],
            'raison_statut':       'Aucun document rattache ne couvre cette piece attendue.',
        }

    candidats: list[tuple[int, dict[str, Any]]] = []
    PRIORITE = {
        'present_valide':  0,
        'bientot_expire':  1,
        'a_verifier':      2,
        'expire':          3,
    }

    for d in documents_couvrants:
        if est_dpe_individuel(d):
            validite = evaluer_validite_dpe(d, aujourd_hui)
            jours = ((validite['echeance'] - aujourd_hui).days
                     if validite['echeance'] else None)
            code = ('a_verifier' if validite['statut'] == 'inconnu' else
                    'expire' if validite['statut'] == 'expire' else
                    'bientot_expire' if jours <= SEUIL_BIENTOT_EXPIRE_JOURS else
                    'present_valide')
            evaluation = {'code': code, 'doc': d, 'jours_restants': jours,
                          'raison': validite['motif']}
            candidats.append((PRIORITE[code], evaluation))
            continue
        date_exp = _parse_date_iso(d.get('date_expiration'))
        date_em = _parse_date_iso(d.get('date_emission'))

        if date_exp:
            jours = (date_exp - aujourd_hui).days
            if jours <= 0:
                code = 'expire'
                raison = 'Document trouve, mais sa date d expiration est depassee.'
            elif jours <= SEUIL_BIENTOT_EXPIRE_JOURS:
                code = 'bientot_expire'
                raison = 'Document trouve, mais son echeance est proche.'
            else:
                code = 'present_valide'
                raison = 'Document rattache avec date d expiration exploitable.'
            evaluation = {'code': code, 'doc': d, 'jours_restants': jours, 'raison': raison}
        elif date_em:

            if durees_validite is None:
                durees_validite = _charger_durees_validite_niveau3()
            duree_mois = _duree_validite_pour_type(d.get('type_document'), durees_validite)
            if duree_mois:
                exp_deduite = date_em + relativedelta(months=int(duree_mois))
                jours = (exp_deduite - aujourd_hui).days
                if jours <= 0:
                    code = 'expire'
                elif jours <= SEUIL_BIENTOT_EXPIRE_JOURS:
                    code = 'bientot_expire'
                else:
                    code = 'present_valide'
                evaluation = {
                    'code': code,
                    'doc': d,
                    'jours_restants': jours,
                    'raison': (f"Echeance deduite : emission {date_em.isoformat()} "
                               f"+ {int(duree_mois)} mois de validite legale "
                               f"-> {exp_deduite.isoformat()}."),
                }
            else:
                evaluation = {
                    'code': 'a_verifier',
                    'doc': d,
                    'jours_restants': None,
                    'raison': 'Document present, mais date d expiration absente.',
                }
        else:

            raison = 'Document present, mais aucune date exploitable.'
            if _ocr_non_exploitable(d):
                raison = 'Document présent, mais ni date ni texte exploitables.'
            evaluation = {'code': 'a_verifier', 'doc': d, 'jours_restants': None, 'raison': raison}
        candidats.append((PRIORITE[evaluation['code']], evaluation))

    if all(est_dpe_individuel(d) for d in documents_couvrants):
        retenu, _ = choisir_dpe(documents_couvrants, aujourd_hui)
        candidats.sort(key=lambda t: t[1]['doc']['id_document'] != retenu['id_document'])
    else:
        candidats.sort(key=lambda t: t[0])
    meilleur = candidats[0][1]

    LIBELLES = {
        'present_valide':  'Présent et valide',
        'bientot_expire':  'Bientôt expiré',
        'expire':          'Expiré',
        'a_verifier':      'À vérifier (date manquante)',
    }
    CLASSES_CSS = {
        'present_valide':  'success',
        'bientot_expire':  'warning',
        'expire':          'danger',
        'a_verifier':      'secondary',
    }

    code = meilleur['code']
    return {
        'code_statut':         code,
        'libelle_statut':      LIBELLES[code],
        'classe_css':          CLASSES_CSS[code],
        'document_principal':  meilleur['doc'],
        'jours_restants':      meilleur['jours_restants'],
        'tous_documents':      [c[1]['doc'] for c in candidats],
        'evaluations_documents': [c[1] for c in candidats],
        'raison_statut':       meilleur.get('raison') or meilleur.get('reason') or '',
    }

def _ocr_non_exploitable(document: dict[str, Any]) -> bool:
    niveau = (document.get('niveau_exploitation') or '').strip().lower()
    date_ocr = (document.get('date_ocr') or '').strip()
    score = document.get('score_classification')
    return niveau in ('', 'indetermine', 'inconnu', 'non_exploitable') and not date_ocr and score is None

def _statut_preuve_depuis_code(code_statut: str) -> str:
    if code_statut == 'present_valide':
        return 'present'
    if code_statut == 'manquant':
        return 'manquant'
    if code_statut in ('bientot_expire', 'expire', 'a_verifier'):
        return 'incertain'
    return 'incertain'

def _enrichir_statut_preuve(item: dict[str, Any], raison: str = '') -> dict[str, Any]:
    statut_preuve = item.get('statut_preuve') or _statut_preuve_depuis_code(item.get('code_statut') or '')
    meta = _META_STATUTS_PREUVE.get(statut_preuve, _META_STATUTS_PREUVE['incertain'])
    item['statut_preuve'] = statut_preuve
    item['libelle_statut_preuve'] = meta['libelle']
    item['classe_preuve'] = meta['classe']
    item['raison_preuve'] = raison or item.get('raison_preuve') or item.get('libelle_statut') or ''
    return item

def _types_obligations_attendus(usage_bien: str,
                                annee_construction: int,
                                regime_location: str) -> list[tuple[str, str, bool, str]]:
    """Documentation retirée de la version publique."""
    annee_courante = _date.today().year
    annee_limite_installs = annee_courante - 15
    obligations_table = _obligations_pour_usage(usage_bien)

    if usage_bien == 'parking':

        return []

    if not obligations_table:

        return []

    resultats: list[tuple[str, str, bool, str]] = []
    for oblig in obligations_table:
        typ = oblig['type_document']
        label = _label_humain_type_niveau3(typ)
        applicable = True
        raison = ''

        if typ == 'diagnostic_amiante':
            if not annee_construction or annee_construction >= 1997:
                applicable = False
                raison = 'Bien construit en 1997 ou après (DTA non requis)'
        elif typ == 'diagnostic_plomb':
            if not annee_construction or annee_construction >= 1949:
                applicable = False
                raison = 'Bien construit en 1949 ou après (CREP plomb non requis)'
        elif typ in ('diagnostic_electricite', 'diagnostic_gaz'):
            if not annee_construction or annee_construction >= annee_limite_installs:
                libelle = 'électricité' if typ == 'diagnostic_electricite' else 'gaz'
                applicable = False
                raison = f"Installation {libelle} récente (≤ 15 ans, diagnostic non requis)"
        elif typ == 'diagnostic_surface':
            if usage_bien not in ('habitation_nu', 'habitation_meuble'):
                applicable = False
                raison = 'Mesurage loi Boutin réservé aux locations d\'habitation'
            elif (regime_location or '').strip() not in ('Vide', 'Meublé'):
                applicable = False
                raison = f"Régime de location « {regime_location or '—'} » non concerné"

        resultats.append((typ, label, applicable, raison))

    return resultats

def _types_techniques_obligations_globaux() -> set[str]:
    """Documentation retirée de la version publique."""
    rows = fetchall(
        "SELECT DISTINCT type_document FROM documents_obligatoires_par_usage"
    )
    return {(r['type_document'] or '').strip() for r in rows if r['type_document']}

def _alias_techniques_obligations() -> set[str]:
    """Documentation retirée de la version publique."""
    cles = _types_techniques_obligations_globaux()

    for label, alias_list in _MAPPING_TYPES_DOC_BIENS.items():
        cles.add(label)
        cles.update(alias_list)
    return cles

def _lister_orphelins_par_type() -> list[dict[str, Any]]:
    """Documentation retirée de la version publique."""
    cles_acceptees = _alias_techniques_obligations()
    if not cles_acceptees:
        return []

    placeholders = ','.join('?' for _ in cles_acceptees)
    cles_list = list(cles_acceptees)

    sql = f"""
        SELECT d.id_document, d.type_document, d.type_entite, d.id_entite,
               d.date_emission, d.date_expiration, d.nom_affiche, d.nom_fichier,
               d.statut, d.archive
        FROM documents d
        WHERE COALESCE(d.archive, 0) = 0
          AND (d.statut IS NULL OR d.statut != 'Archivé')
          AND d.type_document IN ({placeholders})
          AND NOT (d.type_entite = 'bien' AND d.id_entite IS NOT NULL AND d.id_entite != '')
          AND NOT EXISTS (
              SELECT 1 FROM document_biens db WHERE db.id_document = d.id_document
          )
    """
    rows = fetchall(sql, tuple(cles_list))
    return [dict(r) for r in rows]

def _lister_dpe_copropriete_lies(id_bien: str) -> list[dict[str, Any]]:
    """Documentation retirée de la version publique."""
    docs_lies = _documents_lies_au_bien(id_bien)
    return [d for d in docs_lies
            if (d.get('type_document') or '').strip() in DPE_COPROPRIETE_TYPES]

def construire_checklist_bien(id_bien: str,
                              aujourd_hui: _date | None = None) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    if aujourd_hui is None:
        aujourd_hui = _date.today()

    bien = fetchone("""
        SELECT id_bien, adresse_complete, annee_construction, regime_location,
               usage_bien, statut_bien, zone_tendue, id_societe
        FROM biens
        WHERE id_bien = ?
    """, (id_bien,))

    if not bien:
        return {
            'bien':                          None,
            'usage_bien':                    '',
            'usage_bien_libelle':            '',
            'aucune_obligation':             True,
            'message_aucune_obligation':     'Bien introuvable.',
            'obligations_actives':           [],
            'non_applicables':               [],
            'dpe_copropriete_lien_possible': [],
            'documents_a_rapprocher':        [],
            'score_global':                  _score_neutre(),
            'score_preuve':                  _score_preuve([], []),
            'date_evaluation':               aujourd_hui.isoformat(),
        }

    usage = (bien['usage_bien'] or 'habitation_nu').strip()
    annee = bien['annee_construction'] or 0
    regime = (bien['regime_location'] or '').strip()

    LIBELLES_USAGE = {
        'habitation_nu':      'Habitation nue',
        'habitation_meuble':  'Habitation meublée',
        'parking':            'Parking / box',
        'commercial':         'Local commercial',
        'professionnel':      'Local professionnel',
    }
    usage_libelle = LIBELLES_USAGE.get(usage, usage)

    if usage == 'parking':
        return {
            'bien':                          dict(bien),
            'usage_bien':                    usage,
            'usage_bien_libelle':            usage_libelle,
            'aucune_obligation':             True,
            'message_aucune_obligation':     'Bien parking : aucune obligation documentaire spécifique.',
            'obligations_actives':           [],
            'non_applicables':               [],
            'dpe_copropriete_lien_possible': _lister_dpe_copropriete_lies(id_bien),
            'documents_a_rapprocher':        [],
            'score_global':                  _score_neutre(),
            'score_preuve':                  _score_preuve([], []),
            'date_evaluation':               aujourd_hui.isoformat(),
        }

    obligations_attendues = _types_obligations_attendus(usage, annee, regime)
    if not obligations_attendues:
        return {
            'bien':                          dict(bien),
            'usage_bien':                    usage,
            'usage_bien_libelle':            usage_libelle,
            'aucune_obligation':             True,
            'message_aucune_obligation':     f"Aucune obligation référencée pour l'usage « {usage_libelle} ».",
            'obligations_actives':           [],
            'non_applicables':               [],
            'dpe_copropriete_lien_possible': _lister_dpe_copropriete_lies(id_bien),
            'documents_a_rapprocher':        [],
            'score_global':                  _score_neutre(),
            'score_preuve':                  _score_preuve([], []),
            'date_evaluation':               aujourd_hui.isoformat(),
        }

    docs_lies = _documents_lies_au_bien(id_bien)
    docs_par_type = _documents_par_type(docs_lies)

    obligations_actives: list[dict[str, Any]] = []
    non_applicables: list[dict[str, Any]] = []

    for type_tech, label, applicable, raison in obligations_attendues:
        if not applicable:

            non_applicables.append(_enrichir_statut_preuve({
                'type_technique':           type_tech,
                'label':                    label,
                'raison_non_applicable':    raison,
                'statut_preuve':            'non_evaluable',
                'raison_preuve':            raison,
            }))
            continue

        docs_couvrants = _matcher_documents_pour_obligation(type_tech, label, docs_par_type)
        documents_exclus = []
        documents_nom_evocateur = []
        if type_tech == 'diagnostic_dpe':
            documents_exclus = [d for d in docs_couvrants if not est_dpe_individuel(d)]
            docs_couvrants = [d for d in docs_couvrants if est_dpe_individuel(d)]
            documents_nom_evocateur = [d for d in docs_couvrants if nom_evoque_collectif(d)]
        statut = _evaluer_statut(docs_couvrants, aujourd_hui)
        obligations_actives.append(_enrichir_statut_preuve({
            'type_technique':       type_tech,
            'label':                label,
            'code_statut':          statut['code_statut'],
            'libelle_statut':       statut['libelle_statut'],
            'classe_css':           statut['classe_css'],
            'document_principal':   statut['document_principal'],
            'jours_restants':       statut['jours_restants'],
            'tous_documents':       statut['tous_documents'],
            'evaluations_documents': statut.get('evaluations_documents', []),
            'documents_exclus':   documents_exclus,
            'documents_nom_evocateur': documents_nom_evocateur,
            'raison_preuve':         statut.get('raison_statut', ''),
        }))

    ORDRE_TRI = {'manquant': 0, 'expire': 1, 'bientot_expire': 2,
                 'a_verifier': 3, 'present_valide': 4}
    obligations_actives.sort(
        key=lambda o: (ORDRE_TRI.get(o['code_statut'], 99), o['label'])
    )

    dpe_copro = _lister_dpe_copropriete_lies(id_bien)

    orphelins = _lister_orphelins_par_type()

    nb_obligations = len(obligations_actives)
    nb_satisfaites = sum(1 for o in obligations_actives
                         if o['code_statut'] == 'present_valide')
    nb_alertes = sum(1 for o in obligations_actives
                     if o['code_statut'] in ('bientot_expire', 'a_verifier'))
    nb_critiques = sum(1 for o in obligations_actives
                       if o['code_statut'] in ('manquant', 'expire'))

    if nb_obligations == 0:
        pourcentage = 100
        niveau = 'vert'
    else:
        pourcentage = round(nb_satisfaites / nb_obligations * 100)
        if nb_critiques > 0:
            niveau = 'rouge'
        elif nb_alertes > 0:
            niveau = 'orange'
        elif pourcentage >= 90:
            niveau = 'vert'
        else:
            niveau = 'orange'

    return {
        'bien':                          dict(bien),
        'usage_bien':                    usage,
        'usage_bien_libelle':            usage_libelle,
        'aucune_obligation':             False,
        'message_aucune_obligation':     '',
        'obligations_actives':           obligations_actives,
        'non_applicables':               non_applicables,
        'dpe_copropriete_lien_possible': dpe_copro,
        'documents_a_rapprocher':        orphelins,
        'score_global': {
            'pourcentage':    pourcentage,
            'niveau':         niveau,
            'nb_obligations': nb_obligations,
            'nb_satisfaites': nb_satisfaites,
            'nb_alertes':     nb_alertes,
            'nb_critiques':   nb_critiques,
        },
        'score_preuve': _score_preuve(obligations_actives, non_applicables),
        'date_evaluation': aujourd_hui.isoformat(),
    }

def _score_neutre() -> dict[str, Any]:
    return {
        'pourcentage':    100,
        'niveau':         'vert',
        'nb_obligations': 0,
        'nb_satisfaites': 0,
        'nb_alertes':     0,
        'nb_critiques':   0,
    }

def _score_preuve(obligations: list[dict[str, Any]],
                  non_applicables: list[dict[str, Any]]) -> dict[str, int]:
    presents = sum(1 for item in obligations if item.get('statut_preuve') == 'present')
    manquants = sum(1 for item in obligations if item.get('statut_preuve') == 'manquant')
    incertains = sum(1 for item in obligations if item.get('statut_preuve') == 'incertain')
    non_evaluables = len(non_applicables)
    total_evaluable = presents + manquants + incertains
    return {
        'total': total_evaluable + non_evaluables,
        'evaluables': total_evaluable,
        'present': presents,
        'manquant': manquants,
        'incertain': incertains,
        'non_evaluable': non_evaluables,
        'pourcentage_present': round(presents / total_evaluable * 100) if total_evaluable else 0,
    }

_ETATS_REPRISE = {
    'ok': {'libelle': 'OK', 'classe': 'success'},
    'a_preparer': {'libelle': 'A preparer', 'classe': 'danger'},
    'a_verifier': {'libelle': 'A verifier', 'classe': 'warning'},
    'manuel': {'libelle': 'Manuel', 'classe': 'info'},
    'non_applicable': {'libelle': 'Non applicable', 'classe': 'secondary'},
}

_STATUTS_REPRISE_META = {
    STATUT_REPRISE_A_PREPARER: {
        'libelle': 'A preparer',
        'classe': 'danger',
        'description': 'Pieces ou informations indispensables manquantes.',
    },
    STATUT_REPRISE_PRET_SAISIE: {
        'libelle': 'Pret pour saisie manuelle',
        'classe': 'warning',
        'description': 'Les preuves principales sont visibles, les actes restent a faire dans les ecrans existants.',
    },
    STATUT_REPRISE_DOUBLE_SUIVI: {
        'libelle': 'A verifier manuellement',
        'classe': 'info',
        'description': 'Le bien est en direct, mais le premier cycle doit encore etre controle avant reference logiciel.',
    },
    STATUT_REPRISE_EXPLOITABLE: {
        'libelle': 'Direct logiciel exploitable',
        'classe': 'success',
        'description': 'Statut reserve a une validation bailleur explicite apres premier cycle direct controle.',
    },
}

def _path_bien(id_bien: str, suffixe: str = 'modifier') -> str:
    return f"/biens/{quote(str(id_bien), safe='')}/{suffixe}"

def _item_reprise(
    code: str,
    libelle: str,
    etat: str,
    detail: str = '',
    *,
    action_url: str = '',
    action_libelle: str = '',
    preuves: list[str] | None = None,
) -> dict[str, Any]:
    meta = _ETATS_REPRISE.get(etat, _ETATS_REPRISE['a_verifier'])
    return {
        'code': code,
        'libelle': libelle,
        'etat': etat,
        'libelle_etat': meta['libelle'],
        'classe': meta['classe'],
        'detail': detail,
        'action_url': action_url,
        'action_libelle': action_libelle,
        'preuves': preuves or [],
    }

def _row_dict(row: Any) -> dict[str, Any] | None:
    if row is None:
        return None
    if isinstance(row, dict):
        return row
    return dict(row)

def _locataire_actif_bien(id_bien: str) -> dict[str, Any] | None:
    return _row_dict(fetchone(
        """
        SELECT * FROM locataires
        WHERE id_bien_affecte = ?
          AND COALESCE(archive, 0) = 0
          AND statut_locataire IN ('Actif', 'actif')
        ORDER BY date_entree_bail DESC
        LIMIT 1
        """,
        (id_bien,),
    ))

def _bail_actif_locataire(id_locataire: str | None) -> dict[str, Any] | None:
    if not id_locataire:
        return None
    return _row_dict(fetchone(
        """
        SELECT * FROM baux
        WHERE id_locataire = ?
          AND statut IN ('En cours', 'Actif', 'Signe', 'Signé', 'Importe', 'Importé')
        ORDER BY date_debut DESC, id_bail DESC
        LIMIT 1
        """,
        (id_locataire,),
    ))

def _mandats_gestionnaire_bien(id_bien: str) -> list[dict[str, Any]]:
    rows = fetchall(
        """
        SELECT g.id_gestionnaire, g.nom, g.siret, g.email,
               bg.date_debut_mandat, bg.date_fin_mandat, bg.type_mandat,
               bg.notes AS notes_mandat
        FROM bien_gestionnaires bg
        LEFT JOIN gestionnaires g ON g.id_gestionnaire = bg.id_gestionnaire
        WHERE bg.id_bien = ?
        ORDER BY bg.date_debut_mandat DESC
        """,
        (id_bien,),
    )
    return [dict(r) for r in rows]

def _comptes_bancaires_societe(id_societe: str | None) -> list[dict[str, Any]]:
    if not id_societe:
        return []
    rows = fetchall(
        """
        SELECT id_compte, libelle, banque, iban_masque, reference_interne
        FROM comptes_bancaires
        WHERE id_societe = ?
          AND actif = 1
          AND COALESCE(archive, 0) = 0
        ORDER BY libelle COLLATE NOCASE
        """,
        (id_societe,),
    )
    return [dict(r) for r in rows]

def _compter_documents_mots(id_bien: str, mots: list[str]) -> int:
    docs = _documents_lies_au_bien(id_bien)
    nb = 0
    mots_norm = [m.lower() for m in mots]
    for doc in docs:
        texte = " ".join(str(doc.get(cle) or '') for cle in (
            'type_document', 'nom_affiche', 'nom_fichier',
        )).lower()
        if any(mot in texte for mot in mots_norm):
            nb += 1
    return nb

def _compter_flux_directs(id_locataire: str | None) -> dict[str, int]:
    if not id_locataire:
        return {'total': 0, 'soldes': 0}
    row = fetchone(
        """
        SELECT COUNT(*) AS total
        FROM flux_financiers
        WHERE id_locataire = ?
          AND COALESCE(archive, 0) = 0
        """,
        (id_locataire,),
    )

    ventilation = ventiler_chaine_locataire(id_locataire)
    soldes = sum(1 for m in (ventilation.mois if ventilation else ()) if m.appele_propre > 0 and m.reste == 0)
    return {'total': int(row['total'] or 0) if row else 0, 'soldes': soldes}

def _diagnostic_bien_controle_bascule(bien: dict[str, Any]) -> dict[str, Any]:
    try:
        with get_db_context() as conn:
            return diagnostiquer_bien(conn, bien)
    except Exception:  # noqa: BLE001

        logging.exception("Checklist de reprise : contrôle de bascule indisponible")
        return {
            'severite': 'orange',
            'constats': [{'severite': 'orange', 'message': 'Contrôle indisponible : relancez la vérification ; le détail est dans le journal.'}],
            'actions': [],
        }

def construire_checklist_reprise_direct_bien(
    id_bien: str,
    aujourd_hui: _date | None = None,
    *,
    validation_bailleur: bool = False,
    premier_cycle_direct_valide: bool = False,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    if aujourd_hui is None:
        aujourd_hui = _date.today()

    bien_row = fetchone("SELECT * FROM biens WHERE id_bien = ?", (id_bien,))
    if not bien_row:
        return {
            'bien': None,
            'statut': STATUT_REPRISE_A_PREPARER,
            'statut_meta': _STATUTS_REPRISE_META[STATUT_REPRISE_A_PREPARER],
            'statuts_possibles': [
                {'code': code, **_STATUTS_REPRISE_META[code], 'verrouille': code == STATUT_REPRISE_EXPLOITABLE}
                for code in STATUTS_REPRISE_DIRECT
            ],
            'sections': [],
            'risques': ['Bien introuvable.'],
            'compteurs': {'a_preparer': 1, 'a_verifier': 0, 'ok': 0},
            'date_evaluation': aujourd_hui.isoformat(),
        }

    bien = dict(bien_row)
    id_societe = bien.get('id_societe')
    mode_direct = not bool(bien.get('gestion_deleguee'))
    occupe = (bien.get('statut_bien') or '').strip() in {'Loué', 'Loue', 'loué', 'loue'}
    locataire = _locataire_actif_bien(id_bien)
    bail = _bail_actif_locataire((locataire or {}).get('id_locataire'))
    mandats = _mandats_gestionnaire_bien(id_bien)
    mandat_actif = next((m for m in mandats if not (m.get('date_fin_mandat') or '').strip()), None)
    mandat_termine = next((m for m in mandats if (m.get('date_fin_mandat') or '').strip()), None)
    comptes = _comptes_bancaires_societe(id_societe)
    flux_directs = _compter_flux_directs((locataire or {}).get('id_locataire'))
    preuves_deleguees = resumer_preuves_gestion_deleguee_bien(
        id_bien,
        annee=aujourd_hui.year,
        today=aujourd_hui,
    )
    checklist_doc = construire_checklist_bien(id_bien, aujourd_hui=aujourd_hui)
    diagnostic = _diagnostic_bien_controle_bascule(bien)

    sections: list[dict[str, Any]] = []

    items_mandat = []
    if mode_direct:
        items_mandat.append(_item_reprise(
            'mode_bien',
            'Mode de gestion du bien',
            'ok',
            'La fiche bien est en gestion directe. Cela ne vaut pas reprise effective sans preuves controlees.',
            action_url=_path_bien(id_bien),
            action_libelle='Voir la fiche bien',
        ))
    else:
        items_mandat.append(_item_reprise(
            'mode_bien',
            'Mode de gestion du bien',
            'a_verifier',
            'Le bien est encore marque en gestion deleguee : ne pas attendre de flux locataire direct tant que la reprise n est pas saisie manuellement.',
            action_url=_path_bien(id_bien),
            action_libelle='Voir la fiche bien',
        ))

    legacy_gestionnaire = (bien.get('gestionnaire_nom') or '').strip()
    if mandat_actif:
        items_mandat.append(_item_reprise(
            'mandat_actif',
            'Mandat de gestion',
            'a_preparer',
            'Un mandat gestionnaire canonique est actif. La fin doit etre confirmee et saisie manuellement.',
            action_url=f"/gestionnaires/{quote(str(mandat_actif.get('id_gestionnaire') or ''), safe='')}",
            action_libelle='Voir le gestionnaire',
            preuves=[mandat_actif.get('nom') or mandat_actif.get('id_gestionnaire') or 'Mandat actif'],
        ))
    elif legacy_gestionnaire:
        items_mandat.append(_item_reprise(
            'mandat_legacy',
            'Mandat de gestion',
            'a_verifier',
            'La fiche bien contient un gestionnaire legacy. Verifier s il existe aussi un mandat canonique.',
            action_url=_path_bien(id_bien),
            action_libelle='Controler la fiche bien',
            preuves=[legacy_gestionnaire],
        ))
    else:
        items_mandat.append(_item_reprise(
            'mandat_absent',
            'Mandat de gestion',
            'a_preparer' if not mode_direct else 'a_verifier',
            'Aucun gestionnaire ni mandat actif visible. Verifier le mandat conserve avant reprise.',
            action_url=_path_bien(id_bien),
            action_libelle='Controler la fiche bien',
        ))

    fin_legacy = (bien.get('gestionnaire_date_fin') or '').strip()
    if mandat_termine or fin_legacy:
        preuve_fin = (mandat_termine or {}).get('date_fin_mandat') or fin_legacy
        items_mandat.append(_item_reprise(
            'fin_gestion',
            'Fin de gestion',
            'ok',
            'Une date de fin est visible. Elle reste a rapprocher de la preuve juridique.',
            action_url=_path_bien(id_bien),
            action_libelle='Voir les dates',
            preuves=[preuve_fin],
        ))
    else:
        items_mandat.append(_item_reprise(
            'fin_gestion',
            'Fin de gestion',
            'a_preparer',
            'Aucune date de fin de gestion visible : ne pas considerer le mandat cloture automatiquement.',
            action_url=_path_bien(id_bien),
            action_libelle='Saisir/Verifier manuellement',
        ))
    sections.append({'code': 'mandat', 'titre': 'Mandat et fin de gestion', 'items': items_mandat})

    items_locatif = []
    if not occupe:
        items_locatif.append(_item_reprise(
            'locataire_actif',
            'Locataire en place',
            'non_applicable',
            'Le bien n est pas marque loue. Aucun locataire ne doit etre cree automatiquement.',
            action_url='/locataires',
            action_libelle='Voir les locataires',
        ))
    elif locataire:
        items_locatif.append(_item_reprise(
            'locataire_actif',
            'Locataire en place',
            'ok',
            'Un locataire actif est rattache au bien.',
            action_url=f"/locataires/{quote(str(locataire['id_locataire']), safe='')}/modifier",
            action_libelle='Voir le locataire',
            preuves=[locataire.get('identite_complete') or locataire['id_locataire']],
        ))
    else:
        items_locatif.append(_item_reprise(
            'locataire_actif',
            'Locataire en place',
            'a_preparer',
            'Bien loue sans locataire actif rattache. Creer ou rattacher manuellement depuis la preuve, jamais depuis un CRG seul.',
            action_url=f"/locataires/ajouter?bien={quote(str(id_bien), safe='')}",
            action_libelle='Saisie manuelle locataire',
        ))

    if not locataire:
        items_locatif.append(_item_reprise(
            'bail',
            'Bail et dates d effet',
            'non_applicable' if not occupe else 'a_preparer',
            'Aucun bail ne peut etre controle sans locataire actif rattache.',
            action_url='/baux',
            action_libelle='Voir les baux',
        ))
        items_locatif.append(_item_reprise(
            'depot_garantie',
            'Depot de garantie',
            'non_applicable' if not occupe else 'a_preparer',
            'Aucun depot de garantie ne peut etre controle sans locataire actif rattache.',
            action_url='/locataires',
            action_libelle='Voir les locataires',
        ))
    else:
        if bail:
            items_locatif.append(_item_reprise(
                'bail',
                'Bail et dates d effet',
                'ok',
                'Un bail actif/importe est visible pour le locataire.',
                action_url=f"/locataire/{quote(str(locataire['id_locataire']), safe='')}/baux",
                action_libelle='Voir les baux du locataire',
                preuves=[str(bail.get('id_bail'))],
            ))
        else:
            items_locatif.append(_item_reprise(
                'bail',
                'Bail et dates d effet',
                'a_preparer',
                'Aucun bail actif/importe visible. Importer ou saisir manuellement depuis le bail signe.',
                action_url=f"/locataire/{quote(str(locataire['id_locataire']), safe='')}/baux",
                action_libelle='Voir les baux du locataire',
            ))
        depot_loc = int((locataire or {}).get('depot_garantie') or 0)
        depot_bail = int((bail or {}).get('depot_garantie_bail') or 0)
        items_locatif.append(_item_reprise(
            'depot_garantie',
            'Depot de garantie',
            'ok' if depot_loc > 0 or depot_bail > 0 else 'a_verifier',
            'Controle du montant conserve ou transfere ; ne pas deduire depuis le seul CRG.',
            action_url=f"/locataires/{quote(str(locataire['id_locataire']), safe='')}/modifier",
            action_libelle='Verifier le locataire',
            preuves=[f"{max(depot_loc, depot_bail) / 100:.2f} EUR"] if depot_loc > 0 or depot_bail > 0 else [],
        ))
    sections.append({'code': 'locatif', 'titre': 'Locataire, bail et depot de garantie', 'items': items_locatif})

    nb_mandat_docs = _compter_documents_mots(id_bien, ['mandat', 'gestion'])
    nb_crg_docs = _compter_documents_mots(id_bien, ['crg', 'compte rendu', 'gestionnaire'])
    score_doc = checklist_doc.get('score_preuve', {})
    items_documents = [
        _item_reprise(
            'documents_obligatoires',
            'Documents obligatoires du bien',
            'a_preparer' if score_doc.get('manquant', 0) else ('a_verifier' if score_doc.get('incertain', 0) else 'ok'),
            'La checklist documentaire existante reste la reference pour les pieces du bien.',
            action_url=_path_bien(id_bien, 'checklist-documents'),
            action_libelle='Ouvrir la checklist documents',
            preuves=[f"{score_doc.get('present', 0)} present(s)", f"{score_doc.get('manquant', 0)} manquant(s)"],
        ),
        _item_reprise(
            'preuves_mandat',
            'Mandat et preuve de fin de mandat',
            'ok' if nb_mandat_docs else 'a_verifier',
            'Conserver le mandat et la preuve de fin comme documents rattaches ; aucune notification juridique n est envoyee.',
            action_url=f"/documents/ajouter?type_entite=bien&id_entite={quote(str(id_bien), safe='')}",
            action_libelle='Ajouter une preuve',
            preuves=[f"{nb_mandat_docs} document(s)"] if nb_mandat_docs else [],
        ),
        _item_reprise(
            'preuves_crg',
            'CRG, decomptes et quittances importees',
            'ok' if preuves_deleguees['nb_versements'] or preuves_deleguees['nb_quittances_importees'] or nb_crg_docs else 'a_preparer',
            'Les CRG et quittances importees restent des preuves externes, pas des flux locataire directs.',
            action_url='/gestion-deleguee',
            action_libelle='Voir la synthese deleguee',
            preuves=[
                f"{preuves_deleguees['nb_versements']} versement(s)",
                f"{preuves_deleguees['nb_quittances_importees']} quittance(s) importee(s)",
            ],
        ),
    ]
    sections.append({'code': 'documents', 'titre': 'Documents et preuves', 'items': items_documents})

    statut_crg = preuves_deleguees.get('statut_crg') or {}
    items_flux = [
        _item_reprise(
            'dernier_crg',
            'Dernier CRG / versement gestionnaire',
            'ok' if preuves_deleguees['dernier_versement'] else ('a_preparer' if not mode_direct else 'a_verifier'),
            'Le dernier CRG est une archive de gestion deleguee. Il ne cree ni loyer direct ni impaye locataire.',
            action_url=f"/gestion-deleguee/versement/nouveau?id_bien={quote(str(id_bien), safe='')}",
            action_libelle='Saisir un versement gestionnaire',
            preuves=[statut_crg.get('libelle', '')] if statut_crg else [],
        ),
        _item_reprise(
            'pdf_crg',
            'PDF CRG rattache aux versements',
            'a_verifier' if preuves_deleguees['nb_versements_sans_document'] else 'ok',
            'Les versements gestionnaire sans PDF doivent rester a rapprocher manuellement.',
            action_url='/gestion-deleguee',
            action_libelle='Controler les versements',
            preuves=[f"{preuves_deleguees['nb_versements_sans_document']} sans PDF"],
        ),
        _item_reprise(
            'flux_directs',
            'Flux attendus en direct',
            'a_verifier' if (not mode_direct or flux_directs['total'] == 0) else 'ok',
            'Definir manuellement le premier mois direct et verifier l absence de doublon avec le gestionnaire.',
            action_url='/flux',
            action_libelle='Voir les flux',
            preuves=[f"{flux_directs['total']} flux direct(s)"],
        ),
    ]
    if not mode_direct and flux_directs['total'] > 0:
        items_flux.append(_item_reprise(
            'risque_doublon_flux',
            'Risque doublon gestionnaire/direct',
            'a_verifier',
            'Des flux locataire directs existent alors que le bien reste delegue : verifier qu ils ne doublonnent pas les versements gestionnaire.',
            action_url='/flux',
            action_libelle='Controler les flux',
        ))
    sections.append({'code': 'flux', 'titre': 'CRG, versements gestionnaire et flux directs', 'items': items_flux})

    items_banque = [
        _item_reprise(
            'compte_bancaire',
            'Compte bancaire de reception',
            'ok' if comptes else 'a_verifier',
            'Verifier le compte qui recevra les loyers directs. La checklist ne change aucun compte bancaire.',
            action_url='/comptabilite/socle',
            action_libelle='Voir les comptes',
            preuves=[c.get('libelle') or c.get('id_compte') for c in comptes[:2]],
        ),
        _item_reprise(
            'premiere_quittance',
            'Premiere quittance a la demande',
            'a_verifier',
            'DEC-049 : quittance ou recu seulement sur demande explicite du locataire, sans periodicite ni envoi automatique.',
            action_url='/quittances/a-la-demande',
            action_libelle='Ouvrir le choix manuel',
            preuves=[f"{flux_directs['soldes']} flux solde(s)"] if flux_directs['soldes'] else [],
        ),
    ]
    sections.append({'code': 'banque_quittance', 'titre': 'Compte bancaire et premiere quittance', 'items': items_banque})

    constats = diagnostic.get('constats') or []
    nb_rouges = sum(1 for c in constats if c.get('severite') == 'rouge')
    nb_oranges = sum(1 for c in constats if c.get('severite') == 'orange')
    items_controle = [
        _item_reprise(
            'controle_bascule',
            'Controle qualite avant bascule',
            'a_preparer' if nb_rouges else ('a_verifier' if nb_oranges else 'ok'),
            'Diagnostic global utilise comme reference, sans transformer SP-12 en PASS global.',
            action_url='/parametres/controle-bascule',
            action_libelle='Voir le controle global',
            preuves=[f"{nb_rouges} rouge(s)", f"{nb_oranges} orange(s)"],
        ),
        _item_reprise(
            'controle_ponctuel',
            'Controle manuel ponctuel',
            'a_verifier',
            'Pas de recopie systematique : conserver un controle ponctuel jusqu au premier cycle direct valide.',
            action_url=_path_bien(id_bien, 'timeline'),
            action_libelle='Voir la timeline',
        ),
        _item_reprise(
            'validation_bailleur',
            'Validation explicite bailleur',
            'manuel',
            'Seule une validation explicite apres revue des preuves peut permettre un statut direct logiciel exploitable.',
        ),
    ]
    sections.append({'code': 'controle', 'titre': 'Controle qualite et bascule manuelle', 'items': items_controle})

    tous_items = [item for section in sections for item in section['items']]
    nb_a_preparer = sum(1 for item in tous_items if item['etat'] == 'a_preparer')
    nb_a_verifier = sum(1 for item in tous_items if item['etat'] in {'a_verifier', 'manuel'})
    nb_ok = sum(1 for item in tous_items if item['etat'] == 'ok')
    statut = determiner_statut_reprise_direct(
        mode_direct=mode_direct,
        nb_points_a_preparer=nb_a_preparer,
        nb_points_a_verifier=nb_a_verifier,
        validation_bailleur=validation_bailleur,
        premier_cycle_direct_valide=premier_cycle_direct_valide,
    )

    risques = [
        'La fin de mandat doit etre prouvee et confirmee : le logiciel ne notifie pas le gestionnaire.',
        'Aucun locataire, bail, flux, quittance ou compte bancaire n est cree ou modifie depuis cette checklist.',
        'Les CRG, versements gestionnaire et quittances importees restent distincts des flux locataire directs.',
        'Aucune conclusion fiscale n est tiree des versements, honoraires, retenues ou travaux de gestion deleguee.',
        'Un controle manuel ponctuel reste necessaire tant que le premier cycle direct n est pas controle.',
    ]

    return {
        'bien': bien,
        'mode_direct': mode_direct,
        'statut': statut,
        'statut_meta': _STATUTS_REPRISE_META[statut],
        'statuts_possibles': [
            {
                'code': code,
                **_STATUTS_REPRISE_META[code],
                'verrouille': code == STATUT_REPRISE_EXPLOITABLE and not (
                    validation_bailleur and premier_cycle_direct_valide
                ),
            }
            for code in STATUTS_REPRISE_DIRECT
        ],
        'sections': sections,
        'risques': risques,
        'compteurs': {
            'a_preparer': nb_a_preparer,
            'a_verifier': nb_a_verifier,
            'ok': nb_ok,
            'total': len(tous_items),
        },
        'diagnostic_controle_bascule': diagnostic,
        'preuves_gestion_deleguee': preuves_deleguees,
        'checklist_documents': checklist_doc,
        'date_evaluation': aujourd_hui.isoformat(),
    }
