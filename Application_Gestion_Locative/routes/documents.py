"""Documentation retirée de la version publique."""
from flask import (
    Blueprint, render_template, request, redirect, url_for, flash, abort,
    jsonify, current_app,
)

from database import (
    get_documents, count_documents, get_document, execute, fetchone, fetchall,
    enregistrer_action, archiver_entite, get_locataires, get_biens, get_societes,
    get_artisans, TOUS_TYPES_DOCS, TYPES_DOCS_LOCATAIRE, TYPES_DOCS_BIEN,
    TYPES_DOCS_ARTISAN, TYPES_DOCS_ASSURANCE, TYPES_DOCS_REGULARISATION,
    UPLOAD_DIR, BASE_DIR, get_documents_expirants,
)
from db.documents import (
    lier_document_a_locataire, delier_document_de_locataire,
    lier_document_a_bien, delier_document_de_bien,
    get_biens_par_document, get_locataires_par_document,
    get_document_par_hash_md5,
    ajouter_document_enrichi,
    valider_liaison_document_locataire,
    valider_document_bail_unique_locataire,
    synchroniser_attestation_assurance_locataire,
)
from db.choix_formulaire import (
    ChoixRefuse, STATUTS_DOCUMENT_CHOIX, construire_choix, options_avec_actuelle, valider_choix,
)
from db.rattachement_document import garder_si_inchange, rattachement_a_l_ajout, rattachement_apres_modification
from db.alertes import _MAPPING_TYPES_DOC_BIENS, _label_humain_type_niveau3
from db.recherche import extraire_date_document, extraire_metadonnees_document
from services.validite_dpe import est_dpe_individuel, evaluer_validite_dpe
from helpers import paginer, safe_int, safe_float, save_uploaded_file, allowed_file
from helpers import dossier_upload_confine, chemin_document_confine, reponse_piece_jointe
import os, re, logging, sqlite3
import hashlib
import uuid
import json
from datetime import date, datetime, timedelta
from werkzeug.utils import secure_filename
from helpers_flash import flash_db_error
from markupsafe import Markup
from urllib.parse import urlsplit
from services.carte_interne import est_carte_interne, refus_carte_interne, verification_carte_interne
from services.refus_metier import MESSAGE_IA_INDISPONIBLE, RefusMetier, message_pour_utilisateur
from helpers import euros_to_cents_ou_none
from services.navigation_unifiee import destination_navigation, reponse_navigation, rediriger_localement

bp = Blueprint('documents', __name__)

MODES_DOCUMENTS_LISTE = (
    'tous',
    'expirants',
    'sans_date',
    'sans_ocr',
    'sans_rattachement',
    'archives',
)

def _documents_retour(valeur='', defaut=None):
    """Documentation retirée de la version publique."""
    defaut = defaut or url_for('documents.documents_liste')
    if not valeur or '\\' in valeur or any(ord(c) < 32 for c in valeur):
        return defaut
    try:
        cible = urlsplit(valeur)
        origine = urlsplit(request.host_url)
        if cible.netloc and (cible.scheme, cible.netloc.lower()) != (origine.scheme, origine.netloc.lower()):
            return defaut
        if cible.scheme and not cible.netloc or not cible.path.startswith('/') or cible.path.startswith('//'):
            return defaut
        return cible.path + ('?' + cible.query if cible.query else '') + ('#' + cible.fragment if cible.fragment else '')
    except ValueError:
        return defaut

def _documents_contexte(titre, type_entite='', id_entite='', retour=''):
    chemin = ['Documents']
    rattachement = {}

    tables = {'bien': ('biens', 'id_bien', 'adresse_complete'),
              'locataire': ('locataires', 'id_locataire', 'identite_complete'),
              'societe': ('societes', 'id_societe', 'nom_societe'),
              'artisan': ('artisans', 'id_artisan', 'nom'),
              'syndic': ('syndics', 'id_syndic', 'nom')}
    if id_entite and id_entite != 'general':
        if type_entite in tables:
            table, pk, label = tables[type_entite]
            objet = fetchone(f'SELECT {label} AS libelle FROM {table} WHERE {pk}=?', (id_entite,))
            if not objet:
                abort(404)
            chemin.append(f"{objet['libelle']} · {id_entite}")
            rattachement = {
                'type_entite': type_entite,
                'type_libelle': {
                    'bien': 'Bien', 'locataire': 'Locataire', 'societe': 'Société',
                    'artisan': 'Artisan', 'syndic': 'Syndic',
                }.get(type_entite, type_entite.capitalize()),
                'id_entite': id_entite,
                'libelle': objet['libelle'],
                'societe': objet['libelle'] if type_entite == 'societe' else '',
                'bien': objet['libelle'] if type_entite == 'bien' else '',
                'locataire': objet['libelle'] if type_entite == 'locataire' else '',
            }
            if type_entite == 'bien':
                parent = fetchone("""SELECT s.nom_societe AS societe
                                   FROM biens b LEFT JOIN societes s ON s.id_societe=b.id_societe
                                   WHERE b.id_bien=?""", (id_entite,))
                rattachement['societe'] = (parent or {}).get('societe') or ''
            elif type_entite == 'locataire':
                parent = fetchone("""SELECT b.adresse_complete AS bien, s.nom_societe AS societe
                                   FROM locataires l
                                   LEFT JOIN biens b ON b.id_bien=l.id_bien_affecte
                                   LEFT JOIN societes s ON s.id_societe=b.id_societe
                                   WHERE l.id_locataire=?""", (id_entite,))
                rattachement['bien'] = (parent or {}).get('bien') or ''
                rattachement['societe'] = (parent or {}).get('societe') or ''
        else:
            chemin.append(f'{type_entite} · {id_entite}')
            rattachement = {
                'type_entite': type_entite,
                'type_libelle': type_entite.replace('_', ' ').capitalize(),
                'id_entite': id_entite,
                'libelle': id_entite,
                'societe': '',
                'bien': '',
                'locataire': '',
            }
    else:
        chemin.append('Portée globale')
    return {'chemin': chemin, 'titre': titre, 'retour_url': _documents_retour(retour),
            'retour_libelle': 'Retour aux documents', 'rattachement': rattachement}

def _documents_action(action, id_document=None, **params):
    if id_document is not None:
        params['id_document'] = id_document
    return url_for('documents.documents_' + action, **params)

def _documents_verification(action, id_document=None, action_url=None, cle=None):
    """Documentation retirée de la version publique."""
    return verification_carte_interne(
        cle or f'document:{action}' + (f':{id_document}' if id_document else ''),
        action_url or _documents_action(action, id_document),
        'Une partie de l’opération a pu être enregistrée. Vérifiez le document et ses rattachements.',
        _documents_action('modifier', id_document, vue_fiche='lecture') if id_document and not id_document.startswith('DL-') else _documents_action('liste'))

def _montant_document_en_centimes(saisie):
    """Documentation retirée de la version publique."""
    brut = (saisie or '').strip()
    if not brut:
        return None
    centimes = euros_to_cents_ou_none(brut)
    if centimes is None:
        from helpers import avec_raison
        raise RefusMetier(avec_raison(f"Montant illisible : « {brut[:40]} » n'est pas un montant en euros ; "
                          "saisissez par exemple 123,45.", brut))
    return centimes

def _annee_de_la_date(date_emission):
    """Documentation retirée de la version publique."""
    texte = (date_emission or '').strip()
    return safe_int(texte[:4], None) if len(texte) >= 4 and texte[:4].isdigit() else None

def _refus_doublon_document(existants, autre_piece_ok, modification=False):
    """Documentation retirée de la version publique."""
    if not existants:
        return None
    identiques = [e for e in existants if e.get('identique')]
    cible = (identiques or existants)[0]
    nom = cible.get('nom_affiche') or cible.get('nom_fichier') or cible['id_document']
    rien = "Rien n'a été modifié." if modification else "Rien n'a été enregistré."
    if identiques:
        return (f"Ce document est déjà enregistré : même type, même numéro de pièce et même fichier que « {nom} » "
                f"({cible['id_document']}). {rien} Si c'est une autre pièce, corrigez le numéro.", False)
    if autre_piece_ok:
        return None
    detail = "avec le même montant" if cible.get('meme_montant') else "avec un autre montant ou sans montant comparable"
    return (f"Un document du même type porte déjà ce numéro de pièce, {detail} : « {nom} » "
            f"({cible['id_document']}). {rien} Si c'est une autre pièce, cochez « C'est bien une autre pièce » "
            "puis validez de nouveau.", True)

def _suggestions_document(meta_auto, date_extraite_auto, locataires):
    """Documentation retirée de la version publique."""
    meta_auto = meta_auto or {}
    suggestions = {}
    if date_extraite_auto:
        suggestions['date_emission'] = date_extraite_auto
    if meta_auto.get('montant_cents') is not None:
        suggestions['montant_euros'] = '%.2f' % (meta_auto['montant_cents'] / 100)
    if meta_auto.get('numero_piece'):
        suggestions['numero_piece'] = meta_auto['numero_piece']

    cle_type = meta_auto.get('type_document') or ''
    type_catalogue = cle_type if cle_type in {v for v, _ in _liste_types_document()} else _GEMMA_TYPE_MAP.get(cle_type, '')
    if type_catalogue in {v for v, _ in _liste_types_document()}:
        suggestions['type_document'] = type_catalogue
    if meta_auto.get('locataire_suggere_id'):
        libelle = next((l.get('identite_complete') for l in locataires
                        if l.get('id_locataire') == meta_auto['locataire_suggere_id']), None)
        suggestions['locataire_suggere'] = {'valeur': meta_auto['locataire_suggere_id'],
                                            'libelle': libelle or meta_auto['locataire_suggere_id']}
    if meta_auto.get('entite_detectee_id'):
        suggestions['societe'] = {'valeur': meta_auto['entite_detectee_id'],
                                  'libelle': meta_auto.get('entite_detectee') or meta_auto['entite_detectee_id']}
    return suggestions

def _documents_formulaire(doc, action, pre_type, pre_entite, retour, etat='propre',
                          type_document_preselection='',
                          type_document_preselection_label='', **details):
    """Documentation retirée de la version publique."""
    contexte = _docs_form_context()
    doc_persiste = doc
    if request.method == 'POST':
        doc = dict(doc or {}, **request.form.to_dict())

        doc['id_document'] = request.view_args.get('id_document')
        details['liaisons_biens'] = [{'id_bien': v} for v in request.form.getlist('biens_lies')]
        details['liaisons_locataires'] = [{'id_locataire': v} for v in request.form.getlist('locataires_lies')]
    elif action == 'Ajouter' and pre_entite and pre_entite != 'general':
        if pre_type == 'bien':
            details['liaisons_biens'] = [{'id_bien': pre_entite}]
        elif pre_type == 'locataire':
            details['liaisons_locataires'] = [{'id_locataire': pre_entite}]
    for liste, pk, table, liaisons in (
        ('biens', 'id_bien', 'biens', details.get('liaisons_biens', [])),
        ('locataires', 'id_locataire', 'locataires', details.get('liaisons_locataires', [])),
    ):
        connus = {o[pk] for o in contexte[liste]}
        for liaison in liaisons:
            ident = liaison[pk]
            if ident not in connus:
                objet = fetchone(f'SELECT * FROM {table} WHERE {pk}=?', (ident,))
                if objet:
                    contexte[liste].append(objet)
                    connus.add(ident)
                    if liste == 'locataires' and objet.get('id_bien_affecte'):
                        contexte['biens_locataires'].setdefault(objet['id_bien_affecte'], []).append(ident)

    societes_liees = []
    societe_du_bien = {b['id_bien']: (b.get('id_societe') or '') for b in contexte['biens']}
    for liaison in details.get('liaisons_biens', []):
        s = societe_du_bien.get(liaison['id_bien'], '')
        if s and s not in societes_liees:
            societes_liees.append(s)
    connues_soc = {s['id_societe'] for s in contexte['societes']}
    for s in societes_liees:
        if s not in connues_soc:
            objet = fetchone('SELECT id_societe, nom_societe FROM societes WHERE id_societe=?', (s,))
            if objet:
                contexte['societes'].append(objet)

    if request.method == 'POST':
        affichee_choix = request.form
    elif action == 'Modifier':
        affichee_choix = doc_persiste
    else:
        affichee_choix = {'statut': 'Valide'}
    choix_document = construire_choix({'statut': STATUTS_DOCUMENT_CHOIX}, affichee_choix,
                                      doc_persiste if action == 'Modifier' else None)
    types_liste = _liste_types_document()
    catalogue_types = {v for v, _ in types_liste}
    type_actuel = (doc_persiste or {}).get('type_document') if action == 'Modifier' else None
    type_affiche = (request.form['type_document'] if request.method == 'POST' and 'type_document' in request.form
                    else type_actuel)
    libelles_types = {v: _libelle_type_document_hors_catalogue(v) for v in (type_actuel, type_affiche) if v}

    type_options_hors_liste = [
        (v, libelles_types.get(v) or l, s) for v, l, s in options_avec_actuelle(
            types_liste, type_actuel, type_affiche, {k: x for k, x in libelles_types.items() if x})
        if v not in catalogue_types and v != ''] if action == 'Modifier' else []
    id_doc = (doc or {}).get('id_document') if action == 'Modifier' else None
    action_url = (_documents_action('modifier', id_doc) if id_doc else
                  _documents_action('ajouter', type_entite=pre_type, id_entite=pre_entite))
    fiche_contexte = _documents_contexte(
        (doc or {}).get('nom_affiche') or (doc or {}).get('nom_fichier') or action + ' un document',
        pre_type, pre_entite, retour)
    rattachement_navigation = fiche_contexte.get('rattachement') or {}
    meta_auto = details.get('meta_auto') or {}
    if request.method == 'POST':
        type_document_effectif = request.form.get('type_document', '')
    elif action == 'Modifier':
        type_document_effectif = (doc or {}).get('type_document') or ''
    else:
        type_document_effectif = type_document_preselection

    suggestions = _suggestions_document(
        meta_auto, details.get('date_extraite_auto'), contexte['locataires']) if action == 'Modifier' else {}
    type_document_effectif_label = (
        type_document_preselection_label
        if request.method != 'POST'
        and action != 'Modifier'
        and type_document_effectif == type_document_preselection
        else _libelle_type_document_hors_catalogue(type_document_effectif)
    )
    return render_template('documents_form.html', doc=doc, action=action,
        pre_type=pre_type, pre_entite=pre_entite, retour=retour,
        type_document_preselection=type_document_preselection,
        type_document_preselection_label=type_document_preselection_label,
        type_document_effectif=type_document_effectif,
        type_document_effectif_label=type_document_effectif_label,
        suggestions=suggestions,
        choix_document=choix_document,
        type_document_choisi=type_affiche or '',
        type_options_hors_liste=type_options_hors_liste,
        societes_liees=societes_liees,
        rattachement_initial=fiche_contexte.get('rattachement') or {},
        nav_scope=(
            {'niveau': rattachement_navigation.get('type_entite'),
             'libelle': rattachement_navigation.get('libelle')}
            if rattachement_navigation.get('id_entite') else None),
        document_action_url=action_url,
        document_cle=f'document:modifier:{id_doc}' if id_doc else f'document:ajouter:{pre_type}:{pre_entite or "general"}',
        document_etat=etat,
        fiche_mode='lecture' if request.method == 'GET' and action == 'Modifier' and request.args.get('vue_fiche') == 'lecture' else 'edition',
        fiche_contexte=fiche_contexte,
        **details, **contexte)

def _retour_navigation(defaut):
    destination = destination_navigation(defaut)
    return reponse_navigation('succes', destination=destination) or rediriger_localement(destination, url_for('documents.documents_liste'))

def _nb_imports_auto_non_revus() -> int:
    """Documentation retirée de la version publique."""
    try:
        from services.import_auto import compter_imports_auto
        return compter_imports_auto(revu=False)
    except Exception:  # noqa: BLE001
        logging.warning(
            "Comptage imports automatiques non revus indisponible — le badge "
            "« imports à vérifier » retombe à 0 alors que des imports non "
            "revus peuvent exister",
            exc_info=True,
        )
        return 0

def _normaliser_type_document_affichage(type_document: str) -> str:
    return " ".join(
        str(type_document or "")
        .strip()
        .lower()
        .replace("_", " ")
        .replace("-", " ")
        .split()
    )

def _type_document_preselection_canonique(valeur: str) -> tuple[str, str]:
    """Documentation retirée de la version publique."""
    valeur = (valeur or '').strip()
    if not valeur:
        return '', ''
    types_formulaire = {
        type_document
        for _, types_documents in TOUS_TYPES_DOCS.values()
        for type_document in types_documents
    }
    if valeur in types_formulaire:
        return valeur, ''
    libelle_humain = _label_humain_type_niveau3(valeur)
    if libelle_humain in types_formulaire:
        return libelle_humain, ''
    correspondances = [
        libelle for libelle, aliases in _MAPPING_TYPES_DOC_BIENS.items()
        if valeur in aliases and libelle in types_formulaire
    ]
    libelle_normalise = _normaliser_type_document_affichage(libelle_humain)
    correspondances_compatibles = [
        libelle for libelle in correspondances
        if libelle_normalise in _normaliser_type_document_affichage(libelle)
    ]
    if len(correspondances_compatibles) == 1:
        return correspondances_compatibles[0], ''
    cles_checklist = {
        alias for aliases in _MAPPING_TYPES_DOC_BIENS.values() for alias in aliases
    }
    if valeur in cles_checklist:

        return valeur, libelle_humain
    return '', ''

def _liste_types_document():
    """Documentation retirée de la version publique."""
    vus = []
    for _, types_documents in TOUS_TYPES_DOCS.values():
        for type_document in types_documents:
            if type_document and type_document not in vus:
                vus.append(type_document)
    return tuple((t, t) for t in vus)

def _libelle_type_document_hors_catalogue(valeur: str) -> str:
    """Documentation retirée de la version publique."""
    valeur = (valeur or '').strip()
    if not valeur:
        return ''
    types_formulaire = {
        type_document
        for _, types_documents in TOUS_TYPES_DOCS.values()
        for type_document in types_documents
    }
    if valeur in types_formulaire:
        return ''
    cles_checklist = {
        alias for aliases in _MAPPING_TYPES_DOC_BIENS.values() for alias in aliases
    }
    if valeur in cles_checklist:
        return _label_humain_type_niveau3(valeur)
    return ''

def _periode_document_lisible(doc: dict) -> str:
    source = " ".join(
        str(doc.get(cle) or "")
        for cle in ("nom_affiche", "nom_fichier")
    )
    match = re.search(r"\b(\d{2})\s*T\s*([1-4])\b", source, re.I)
    if match:
        annee = int(match.group(1))
        annee += 2000 if annee < 80 else 1900
        return f"{annee} T{match.group(2)}"

    match = re.search(r"\b(20\d{2})[-_/ ]?(0[1-9]|1[0-2])\b", source)
    if match:
        return f"{match.group(1)}-{match.group(2)}"

    date_emission = (doc.get("date_emission") or "").strip()
    if re.match(r"^20\d{2}-\d{2}-\d{2}$", date_emission):
        return date_emission[:7]

    annee = doc.get("annee_document")
    if annee:
        return f"Annee {annee}"
    return ""

def _libelle_document_lisible(doc: dict) -> str:
    original = doc.get("nom_affiche") or doc.get("nom_fichier") or "Fichier"
    extension = os.path.splitext(original)[1]
    type_norm = _normaliser_type_document_affichage(doc.get("type_document"))
    concerne = doc.get("libelle_entite") or doc.get("nom_societe_via_nn") or doc.get("id_entite") or ""

    if type_norm == "quittance loyer":
        periode = _periode_document_lisible(doc)
        parties = ["Quittance de loyer"]
        if periode:
            parties.append(periode)
        if concerne:
            parties.append(str(concerne))
        return " - ".join(parties) + extension

    if type_norm in ("bail", "contrat de bail"):
        periode = _periode_document_lisible(doc)
        parties = ["Bail"]
        if periode:
            parties.append(periode)
        if concerne:
            parties.append(str(concerne))
        return " - ".join(parties) + extension

    if "attestation" in type_norm and "assurance" in type_norm:
        periode = _periode_document_lisible(doc)
        parties = ["Attestation assurance MRH"]
        if periode:
            parties.append(periode)
        if concerne:
            parties.append(str(concerne))
        return " - ".join(parties) + extension

    return original

def _marqueurs_import_auto(ids_documents):
    """Documentation retirée de la version publique."""
    ids = [str(i) for i in (ids_documents or []) if i]
    if not ids:
        return {}
    try:
        placeholders = ','.join('?' for _ in ids)
        lignes = fetchall(
            f"""SELECT id_document_cree, MAX(revu) AS revu
                  FROM journal_imports_auto
                 WHERE id_document_cree IN ({placeholders})
                   AND id_document_cree != ''
                 GROUP BY id_document_cree""",
            ids,
        )
        return {l['id_document_cree']: bool(l['revu']) for l in lignes}
    except Exception:  # noqa: BLE001
        logging.warning(
            "Enrichissement du marqueur import auto indisponible — le "
            "badge « Importé automatiquement » peut manquer sur cette page",
            exc_info=True,
        )
        return {}

def _enrichir_documents_lisibles(docs):
    marqueurs_import_auto = _marqueurs_import_auto(
        doc.get('id_document') for doc in docs
    )
    for doc in docs:
        doc["nom_lisible"] = _libelle_document_lisible(doc)
        if est_dpe_individuel(doc):
            if doc.get('source_dl'):
                doc['validite_dpe'] = {
                    'statut': 'inconnu', 'motif': "La date d'ajout ne prouve pas la date d'émission du DPE.",
                    'echeance': None,
                }
            else:
                doc['validite_dpe'] = evaluer_validite_dpe(doc, date.today())
        revu = marqueurs_import_auto.get(doc.get('id_document'))

        doc["import_auto_non_revu"] = revu is not None and not revu
    return docs

def _repertoires_autorises_niveau3():
    """Documentation retirée de la version publique."""
    project_root = os.path.dirname(BASE_DIR)
    racines = [
        os.path.realpath(os.path.join(project_root, 'Import_Vague_2_Source')),
        os.path.realpath(os.path.join(project_root, 'Import_Extranets')),
        os.path.realpath(UPLOAD_DIR),
    ]

    vues = set()
    resultat = []
    for r in racines:
        if r not in vues:
            vues.add(r)
            resultat.append(r)
    return tuple(resultat)

def _chemin_est_autorise(chemin_absolu: str) -> bool:
    """Documentation retirée de la version publique."""
    if not chemin_absolu:
        return False
    try:
        chemin_resolu = os.path.realpath(os.path.abspath(chemin_absolu))
    except (OSError, ValueError):
        return False
    for racine in _repertoires_autorises_niveau3():
        if chemin_resolu == racine:
            return True
        if chemin_resolu.startswith(racine + os.sep):
            return True
    return False

_MOTIF_RACINE_PIECES = re.compile(
    r'[\\/](Import_Vague_2_Source|Import_Extranets|Application_Gestion_Locative)[\\/](.+)$')

def _reloger_chemin_piece(chemin):
    """Documentation retirée de la version publique."""
    if os.path.isfile(chemin):
        return chemin
    m = _MOTIF_RACINE_PIECES.search(chemin)
    if not m:
        return chemin
    racine = BASE_DIR if m.group(1) == 'Application_Gestion_Locative' \
        else os.path.join(os.path.dirname(BASE_DIR), m.group(1))
    candidat = os.path.join(racine, *re.split(r'[\\/]', m.group(2)))
    return candidat if os.path.isfile(candidat) else chemin

def _resoudre_chemin_document_niveau3(doc):
    """Documentation retirée de la version publique."""
    if not doc:
        return None
    chemin = (doc.get('chemin_fichier_absolu') or '').strip()
    if not chemin:
        return None
    chemin = _reloger_chemin_piece(chemin)
    if not _chemin_est_autorise(chemin):
        logging.warning(
            "Tentative d'accès fichier hors zone autorisée refusée : doc=%s chemin=%r",
            doc.get('id_document'), chemin
        )
        return None
    chemin_resolu = os.path.realpath(os.path.abspath(chemin))
    if not os.path.isfile(chemin_resolu):
        return None
    return chemin_resolu

def _mimetype_depuis_nom(nom_fichier: str) -> str:
    """Documentation retirée de la version publique."""
    nom = (nom_fichier or '').lower()
    if nom.endswith('.pdf'):
        return 'application/pdf'
    if nom.endswith('.jpg') or nom.endswith('.jpeg'):
        return 'image/jpeg'
    if nom.endswith('.png'):
        return 'image/png'
    if nom.endswith('.gif'):
        return 'image/gif'
    if nom.endswith('.webp'):
        return 'image/webp'
    if nom.endswith('.bmp'):
        return 'image/bmp'
    return 'application/octet-stream'

def _docs_form_context(selection_type='', selection_id=''):
    """Documentation retirée de la version publique."""
    biens = get_biens()
    locataires = get_locataires()

    societes_biens = {}
    for b in biens:
        id_soc = b['id_societe']
        if not id_soc:
            continue
        societes_biens.setdefault(id_soc, []).append(b['id_bien'])

    biens_locataires = {}
    for l in locataires:
        id_bien = l.get('id_bien_affecte')
        if not id_bien:
            continue
        biens_locataires.setdefault(id_bien, []).append(l['id_locataire'])
    contexte = {
        'locataires':       locataires,
        'biens':            biens,
        'artisans':         get_artisans(),
        'tous_types':       TOUS_TYPES_DOCS,

        'societes':         fetchall(
            "SELECT DISTINCT id_societe, nom_societe FROM societes "
            "WHERE archive=0 ORDER BY nom_societe"
        ),
        'societes_biens':   societes_biens,
        'biens_locataires': biens_locataires,
    }
    options = {'bien': ('biens', 'id_bien'), 'locataire': ('locataires', 'id_locataire'),
               'societe': ('societes', 'id_societe'), 'artisan': ('artisans', 'id_artisan')}
    if selection_id and selection_type in options:
        table, pk = options[selection_type]
        if not any(obj[pk] == selection_id for obj in contexte[table]):
            courant = fetchone(f'SELECT * FROM {table} WHERE {pk}=?', (selection_id,))
            if courant:
                contexte[table].append(courant)
    return contexte

@bp.route('/documents')
def documents_liste():
    filtre    = request.args.get('type', '')
    id_entite = request.args.get('entite', '')
    page      = max(1, safe_int(request.args.get('page'), 1))
    par_page  = 10

    filtre_archive = request.args.get('archive', '').strip().lower()
    afficher_archives_legacy = request.args.get('archives') in ('1', 'oui', 'true')
    if filtre_archive not in ('actifs', 'archives', 'tous'):
        filtre_archive = 'actifs'
    mode_documents = request.args.get('mode', '').strip().lower()
    if mode_documents not in MODES_DOCUMENTS_LISTE:
        mode_documents = 'archives' if filtre_archive == 'archives' else 'tous'
    if filtre_archive == 'archives':
        mode_documents = 'archives'
    elif mode_documents == 'archives':
        filtre_archive = 'archives'

    afficher_archives = afficher_archives_legacy or filtre_archive in ('tous',)
    if mode_documents == 'archives':
        afficher_archives = False
    filtres_communs = dict(
        inclure_archives=(afficher_archives if mode_documents != 'archives' else True),
        mode=mode_documents,
    )

    if not filtre and id_entite:
        total = count_documents(id_societe=id_entite, **filtres_communs)
        offset_val = (page - 1) * par_page
        docs = get_documents(id_societe=id_entite, limit=par_page, offset=offset_val,
                             **filtres_communs)
    else:
        total = count_documents(filtre or None, id_entite or None, **filtres_communs)
        offset_val = (page - 1) * par_page
        docs = get_documents(filtre or None, id_entite or None,
                             limit=par_page, offset=offset_val, **filtres_communs)

    nb_pages  = max(1, (total + par_page - 1) // par_page)
    page      = max(1, min(page, nb_pages))
    debut_fen = max(1, page - 2)
    fin_fen   = min(nb_pages, page + 2)
    debut_idx = (page - 1) * par_page
    pg = {
        'page':     page,
        'par_page': par_page,
        'total':    total,
        'nb_pages': nb_pages,
        'a_prec':   page > 1,
        'a_suiv':   page < nb_pages,
        'debut':    debut_idx + 1 if total else 0,
        'fin':      min(debut_idx + par_page, total),
        'pages':    list(range(debut_fen, fin_fen + 1)),
    }

    contexte = _documents_contexte('Documents · ' + mode_documents, filtre or 'societe', id_entite)
    docs = _enrichir_documents_lisibles(docs)
    expirants = get_documents_expirants(60)
    return render_template('documents_liste.html', docs=docs, pg=pg, expirants=expirants,
                           filtre=filtre, id_entite=id_entite, fiche_mode='lecture', fiche_contexte=contexte,
                           afficher_archives=afficher_archives,
                           filtre_archive=filtre_archive,
                           mode_documents=mode_documents,
                           nb_imports_auto_non_revus=_nb_imports_auto_non_revus(),
                           **_docs_form_context(filtre or 'societe', id_entite))

def indexer_texte_pdf(id_document, chemin, absolu=False):
    """Documentation retirée de la version publique."""
    try:
        from ocr_service import texte_pdf_natif
        texte = texte_pdf_natif(chemin if absolu else chemin_document_confine(chemin)) if chemin else ''
        execute("UPDATE documents SET ocr_texte_integral=?, date_ocr=? WHERE id_document=?",
                (texte, datetime.now().strftime('%Y-%m-%dT%H:%M:%S') if texte else None, id_document))
    except Exception:
        logging.warning('Texte du document %s non indexé', id_document, exc_info=True)

@bp.route('/documents/ajouter', methods=['GET', 'POST'])
def documents_ajouter():
    pre_type = request.args.get('type_entite', 'locataire')
    pre_entite = request.args.get('id_entite', '')
    type_document_preselection, type_document_preselection_label = (
        _type_document_preselection_canonique(request.args.get('type_document', ''))
    )
    retour = _documents_retour(request.form.get('retour') if request.method == 'POST' else request.args.get('retour'))

    _documents_contexte('Ajouter un document', pre_type, pre_entite, retour)
    if request.method == 'POST':
        f = request.form
        id_doc = f"DOC-{uuid.uuid4().hex[:10].upper()}"
        type_entite = f.get('type_entite') or pre_type or 'document'
        id_entite = f.get('id_entite') or pre_entite or 'general'
        _documents_contexte('Ajouter un document', type_entite, id_entite, retour)
        alerte_doublon_document = False

        biens_coches = [b for b in dict.fromkeys(f.getlist('biens_lies')) if b]
        locataires_coches = [l for l in dict.fromkeys(f.getlist('locataires_lies')) if l]
        biens_d_origine = {id_entite} if type_entite == 'bien' and id_entite != 'general' else set()
        try:
            fichier = request.files.get('fichier')

            type_entite, id_entite = rattachement_a_l_ajout(type_entite, id_entite, biens_coches, locataires_coches)

            biens_lies, locataires_lies = set(biens_coches), set(locataires_coches)
            if id_entite != 'general':
                if type_entite == 'bien':
                    biens_lies.add(id_entite)
                elif type_entite == 'locataire':
                    locataires_lies.add(id_entite)

            if fichier and fichier.filename:
                try:
                    dossier_upload_confine(type_entite, id_entite)
                except ValueError as exc_dossier:

                    logging.warning("Dossier du fichier refusé (ajout de document %s/%s) : %s", type_entite, id_entite,
                                    exc_dossier, exc_info=exc_dossier)
                    if type_entite == 'bien':
                        raise RefusMetier("Dossier documentaire non autorisé. Le bien choisi ne permet pas de ranger un "
                                          "fichier : choisissez un autre bien, ou une société, avant d'y joindre un fichier.")
                    raise RefusMetier("Dossier documentaire non autorisé. Rattachez le document à un bien ou à une société "
                                      "avant d'y joindre un fichier.")

            societes_des_biens = []
            for id_bien_coche in biens_coches:
                ligne_bien = fetchone("SELECT id_societe FROM biens WHERE id_bien = ?", (id_bien_coche,))
                if not ligne_bien:
                    raise RefusMetier('Bien introuvable : décochez-le, puis enregistrez.')
                societes_des_biens.append(ligne_bien.get('id_societe'))

            if (biens_coches and set(biens_coches) != biens_d_origine and not any(f.getlist('societes_selection'))
                    and not any(societes_des_biens)):
                raise RefusMetier('Cochez au moins une société')
            for id_locataire_lie in sorted(locataires_lies):
                valider_liaison_document_locataire(id_doc, id_locataire_lie, biens_lies=biens_lies)
            a_juger = locataires_lies | ({id_entite} if type_entite == 'locataire' else set())
            for id_locataire_lie in sorted(a_juger):
                valider_document_bail_unique_locataire(id_doc, id_locataire_lie,
                    type_document=f.get('type_document', ''), statut=f.get('statut', 'Valide'), archive=0)
            if fichier and fichier.filename and not allowed_file(fichier.filename):
                raise RefusMetier('Ce type de fichier n’est pas accepté.')

            montant_cents_ajout = _montant_document_en_centimes(f.get('montant_euros'))
            if montant_cents_ajout is not None and montant_cents_ajout < 0:
                raise RefusMetier('Montant négatif invalide')
            if (f.get('date_emission') and f.get('date_expiration')
                    and f.get('date_expiration') < f.get('date_emission')):
                raise RefusMetier("Date d'expiration avant date d'émission")

            from db.core import get_db_context
            from db.doublons_depenses import doublons_de_document
            empreinte_ajout = ''
            if fichier and fichier.filename:
                import hashlib
                empreinte_ajout = hashlib.md5(fichier.read()).hexdigest()
                fichier.seek(0)
            with get_db_context() as conn_d1:
                existants = doublons_de_document(conn_d1, f.get('numero_piece'), f.get('type_document'),
                                                 montant_cents=montant_cents_ajout, hash_md5=empreinte_ajout)

            if empreinte_ajout and get_document_par_hash_md5(empreinte_ajout):
                empreinte_ajout = ''
            refus_d1 = _refus_doublon_document(existants, (f.get('autre_piece_ok') or '').strip() in ('1', 'on'))
            if refus_d1:
                alerte_doublon_document = refus_d1[1]
                raise RefusMetier(refus_d1[0])
        except ValueError as exc:
            flash(message_pour_utilisateur(exc), 'danger')
            reponse = None if alerte_doublon_document else reponse_navigation('refus')
            if reponse is not None:
                return reponse
            page = _documents_formulaire(
                None, 'Ajouter', pre_type, pre_entite, retour, 'refus',
                type_document_preselection=type_document_preselection,
                type_document_preselection_label=type_document_preselection_label,
                alerte_doublon_document=alerte_doublon_document,
            )

            return reponse_navigation('refus', formulaire_html=page) or (page, 200 if est_carte_interne() else 400)
        try:
            try:
                nom_affiche, chemin = save_uploaded_file(request.files.get('fichier'), type_entite, id_entite)
            except RefusMetier as refus_fichier:

                flash(message_pour_utilisateur(refus_fichier), 'danger')
                reponse = reponse_navigation('refus')
                if reponse is not None:
                    return reponse
                return _documents_formulaire(
                    None, 'Ajouter', pre_type, pre_entite, retour, 'refus',
                    type_document_preselection=type_document_preselection,
                    type_document_preselection_label=type_document_preselection_label,
                ), (200 if est_carte_interne() else 400)
            nom_fichier = nom_affiche or f.get('nom_fichier', '')
            execute("""INSERT INTO documents
                       (id_document, type_entite, id_entite, type_document,
                        nom_fichier, date_emission, date_expiration, statut, notes,
                        chemin_fichier, nom_affiche, montant_cents, numero_piece, hash_md5, annee_document)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (id_doc, type_entite, id_entite, f.get('type_document', ''),
                     nom_fichier, f.get('date_emission', ''), f.get('date_expiration', ''),
                     f.get('statut', 'Valide'), f.get('notes', ''), chemin or '', nom_affiche or '',
                     montant_cents_ajout, (f.get('numero_piece') or '').strip(), empreinte_ajout,
                     _annee_de_la_date(f.get('date_emission'))))
            _synchroniser_liaisons_nn(id_doc, set(), biens_lies, set(), locataires_lies)
            enregistrer_action('creation', 'document', id_doc,
                               f"Document {f.get('type_document','')} ajouté", ip_source=request.remote_addr)
            synchroniser_attestation_assurance_locataire(id_doc, locataires_lies)
            indexer_texte_pdf(id_doc, chemin)
            flash('Document enregistré.', 'success')
            return _retour_navigation(retour)
        except Exception:
            logging.exception('Résultat ajout document à vérifier')
            if est_carte_interne():
                return _documents_verification('ajouter', action_url=_documents_action('ajouter', type_entite=pre_type, id_entite=pre_entite),
                    cle=f'document:ajouter:{pre_type}:{pre_entite or "general"}')
            flash('Une partie de l’opération a pu être enregistrée. Vérifiez les documents et leurs fichiers.', 'danger')
            reponse = reponse_navigation(
                'a_verifier', destination=_documents_action('liste'))
            if reponse is not None:
                return reponse
            return _documents_formulaire(
                None, 'Ajouter', pre_type, pre_entite, retour, 'a_verifier',
                type_document_preselection=type_document_preselection,
                type_document_preselection_label=type_document_preselection_label,
            ), 500
    return _documents_formulaire(
        None, 'Ajouter', pre_type, pre_entite, retour,
        type_document_preselection=type_document_preselection,
        type_document_preselection_label=type_document_preselection_label,
    )

@bp.route('/documents/<id_document>/modifier', methods=['GET', 'POST'])
def documents_modifier(id_document):

    if id_document.startswith('DL-'):
        flash('Ce document provient de la fiche locataire et ne peut pas être modifié depuis cette page. '
              'Rendez-vous sur la fiche du locataire pour le gérer.', 'info')
        return redirect(url_for('documents.documents_liste'))
    doc = get_document(id_document)
    if not doc: abort(404)
    retour = _documents_retour(request.args.get('retour', ''))

    liaisons_biens = get_biens_par_document(id_document)
    liaisons_locataires = get_locataires_par_document(id_document)

    marqueur_import_auto = _marqueurs_import_auto([id_document])
    revu_import_auto = marqueur_import_auto.get(id_document)
    import_auto_non_revu = revu_import_auto is not None and not revu_import_auto

    if request.method == 'POST':
        f      = request.form
        retour = _documents_retour(f.get('retour', ''))

        fichier = request.files.get('fichier')
        fichier_joint = bool(fichier and fichier.filename)
        _biens_form_raw = [b for b in f.getlist('biens_lies') if b]
        type_entite, id_entite = rattachement_apres_modification(
            doc.get('type_entite'), doc.get('id_entite'),
            {b['id_bien'] for b in liaisons_biens}, _biens_form_raw, fichier_joint=fichier_joint)

        montant_cents_update = None
        erreur_montant = None
        try:
            montant_cents_update = _montant_document_en_centimes(f.get('montant_euros'))
        except RefusMetier as refus_montant:

            erreur_montant = message_pour_utilisateur(refus_montant)

        if montant_cents_update is None and doc.get('montant_cents') is not None:
            montant_cents_update = doc['montant_cents']

        numero_piece_poste = (f.get('numero_piece') or '').strip()
        if numero_piece_poste == (doc.get('numero_piece') or '').strip():
            numero_piece_update = doc.get('numero_piece')
        else:
            numero_piece_update = numero_piece_poste or doc.get('numero_piece') or ''

        biens_lies_form = f.getlist('biens_lies')
        societes_selection_form = [
            s for s in f.getlist('societes_selection') if s
        ]
        alerte_doublon_document = False
        erreur_validation = ('Ce type de fichier n’est pas accepté.' if fichier_joint and not allowed_file(fichier.filename) else None)
        if erreur_validation is None:
            erreur_validation = erreur_montant

        if fichier_joint:
            try:
                dossier_upload_confine(type_entite, id_entite)
            except ValueError as exc:
                logging.warning("Dossier du fichier joint refusé (document %s) : %s", id_document, exc, exc_info=exc)

                erreur_validation = ("Dossier documentaire non autorisé. Rattachez le document à un bien ou à une société avant d'y joindre un "
                                     "fichier" + ("." if _biens_form_raw else " (cochez un bien dans « Rattachements »)."))

        statut_ecrit, type_document_ecrit = doc.get('statut'), doc.get('type_document')
        if erreur_validation is None:
            try:
                statut_ecrit = valider_choix('statut', f.get('statut'), STATUTS_DOCUMENT_CHOIX,
                                             actuelle=doc.get('statut'), present='statut' in f)
                type_document_ecrit = valider_choix('type_document', f.get('type_document'), _liste_types_document(),
                                                    actuelle=doc.get('type_document'), present='type_document' in f)
            except ChoixRefuse as refus:
                erreur_validation = ' '.join(refus.erreurs)

        biens_coches_changent = ({b for b in biens_lies_form if b}
                                 != {b['id_bien'] for b in liaisons_biens})
        if biens_lies_form and not societes_selection_form and biens_coches_changent:
            societes_deduites = set()
            for id_bien_coche in biens_lies_form:
                if not id_bien_coche:
                    continue
                ligne_bien = fetchone(
                    "SELECT id_societe FROM biens WHERE id_bien = ?",
                    (id_bien_coche,),
                )
                if ligne_bien and ligne_bien.get('id_societe'):
                    societes_deduites.add(ligne_bien['id_societe'])
            if not societes_deduites:
                erreur_validation = "Cochez au moins une société"

        if fichier_joint and id_document.startswith('docgen-'):
            erreur_validation = ("Ce document a été produit et remis par le logiciel : son fichier ne se remplace pas. "
                                 "Ajoutez l'autre fichier comme un nouveau document.")

        if erreur_validation is None:
            date_emission_raw = (f.get('date_emission') or '').strip()
            date_expiration_raw = (f.get('date_expiration') or '').strip()
            if date_emission_raw and date_expiration_raw:
                if date_expiration_raw < date_emission_raw:
                    erreur_validation = "Date d'expiration avant date d'émission"
            if (erreur_validation is None
                    and montant_cents_update is not None
                    and montant_cents_update < 0):
                erreur_validation = "Montant négatif invalide"

            type_apres_d1 = type_document_ecrit
            from db.doublons_depenses import doublons_de_document, normaliser_fournisseur, normaliser_numero
            if (erreur_validation is None
                    and (normaliser_numero(numero_piece_update) != normaliser_numero(doc.get('numero_piece'))
                         or normaliser_fournisseur(type_apres_d1) != normaliser_fournisseur(doc.get('type_document'))
                         or montant_cents_update != doc.get('montant_cents'))):
                from db.core import get_db_context
                with get_db_context() as conn_d1:
                    existants_d1 = doublons_de_document(conn_d1, numero_piece_update, type_apres_d1,
                                                        exclure_id=id_document, montant_cents=montant_cents_update,
                                                        hash_md5=doc.get('hash_md5') or '')
                refus_d1 = _refus_doublon_document(existants_d1, (f.get('autre_piece_ok') or '').strip() in ('1', 'on'),
                                                   modification=True)
                if refus_d1:
                    erreur_validation = refus_d1[0]
                    alerte_doublon_document = refus_d1[1]

        if erreur_validation is None:
            nouveaux_biens_validation = {b for b in f.getlist('biens_lies') if b}
            locataires_cibles_validation = {l for l in f.getlist('locataires_lies') if l}
            if type_entite == 'locataire' and id_entite:
                locataires_cibles_validation.add(id_entite)
            for id_locataire_coche in locataires_cibles_validation:
                try:
                    if id_locataire_coche in {l for l in f.getlist('locataires_lies') if l}:
                        valider_liaison_document_locataire(
                            id_document,
                            id_locataire_coche,
                            biens_lies=nouveaux_biens_validation,
                        )
                    valider_document_bail_unique_locataire(
                        id_document,
                        id_locataire_coche,
                        type_document=type_document_ecrit or '',
                        statut=statut_ecrit or 'Valide',
                        archive=doc.get('archive') or 0,
                    )
                except ValueError as exc:
                    erreur_validation = message_pour_utilisateur(exc)
                    break

        if erreur_validation is not None:
            flash(erreur_validation, 'danger')
            reponse = None if alerte_doublon_document else reponse_navigation('refus')
            if reponse is not None:
                return reponse
            page = _documents_formulaire(doc, 'Modifier', doc['type_entite'], doc['id_entite'], retour, 'refus',
                liaisons_biens=liaisons_biens, liaisons_locataires=liaisons_locataires,
                import_auto_non_revu=import_auto_non_revu,
                alerte_doublon_document=alerte_doublon_document)
            return reponse_navigation('refus', formulaire_html=page) or (page, 200 if est_carte_interne() else 400)

        try:

            empreinte_jointe = ''
            if fichier_joint:
                import hashlib
                empreinte_jointe = hashlib.md5(fichier.read()).hexdigest()
                fichier.seek(0)

            try:
                nom_affiche, chemin = save_uploaded_file(
                    request.files.get('fichier'), type_entite, id_entite)
            except RefusMetier as refus_fichier:

                flash(message_pour_utilisateur(refus_fichier), 'danger')
                reponse = reponse_navigation('refus')
                if reponse is not None:
                    return reponse
                return _documents_formulaire(doc, 'Modifier', doc['type_entite'], doc['id_entite'], retour, 'refus',
                    liaisons_biens=liaisons_biens, liaisons_locataires=liaisons_locataires,
                    import_auto_non_revu=import_auto_non_revu,
                    alerte_doublon_document=alerte_doublon_document), (200 if est_carte_interne() else 400)
            nouveau_fichier = bool(chemin)
            if chemin:

                nom_fichier = nom_affiche or f.get('nom_fichier', doc.get('nom_fichier', ''))
                nom_affiche_ecrit = nom_affiche or ''
            else:

                chemin = doc.get('chemin_fichier')
                nom_affiche_ecrit = doc.get('nom_affiche')
                nom_fichier = garder_si_inchange(f.get('nom_fichier', doc.get('nom_fichier')), doc.get('nom_fichier'))

            absolu_ecrit, empreinte_ecrite = doc.get('chemin_fichier_absolu'), doc.get('hash_md5')
            if nouveau_fichier:
                autre = get_document_par_hash_md5(empreinte_jointe)
                if absolu_ecrit:
                    absolu_ecrit = os.path.join(UPLOAD_DIR, chemin)
                empreinte_ecrite = '' if autre and autre['id_document'] != id_document else empreinte_jointe

            date_ecrite = garder_si_inchange(f.get('date_emission', ''), doc.get('date_emission'))
            annee_ecrite = (doc.get('annee_document') if date_ecrite == doc.get('date_emission')
                            else _annee_de_la_date(date_ecrite))
            execute("""UPDATE documents SET type_entite=?, id_entite=?,
                       type_document=?, nom_fichier=?, date_emission=?,
                       date_expiration=?, statut=?, notes=?,
                       chemin_fichier=?, nom_affiche=?,
                       montant_cents=?, numero_piece=?, annee_document=?,
                       chemin_fichier_absolu=?, hash_md5=?
                       WHERE id_document=?""",
                    (type_entite, id_entite,
                     type_document_ecrit,
                     nom_fichier,
                     date_ecrite,
                     garder_si_inchange(f.get('date_expiration', ''), doc.get('date_expiration')),
                     statut_ecrit,
                     garder_si_inchange(f.get('notes', ''), doc.get('notes')),
                     chemin, nom_affiche_ecrit,
                     montant_cents_update,
                     numero_piece_update,
                     annee_ecrite,
                     absolu_ecrit, empreinte_ecrite,
                     id_document))
            if nouveau_fichier:
                indexer_texte_pdf(id_document, chemin)

            _synchroniser_liaisons_nn(
                id_document,
                anciens_biens={b['id_bien'] for b in liaisons_biens},
                nouveaux_biens=set(f.getlist('biens_lies')),
                anciens_locataires={l['id_locataire'] for l in liaisons_locataires},
                nouveaux_locataires=set(f.getlist('locataires_lies')),
            )

            synchroniser_attestation_assurance_locataire(
                id_document,
                locataires_cibles_validation,
            )

            flash('Document mis à jour.', 'success')
            return _retour_navigation(
                retour or url_for('documents.documents_liste'))
        except Exception:
            logging.exception('Résultat modification document à vérifier')
            if est_carte_interne():
                return _documents_verification('modifier', id_document)
            flash('Une partie de l’opération a pu être enregistrée. Vérifiez le document et ses rattachements.', 'danger')
            reponse = reponse_navigation(
                'a_verifier',
                destination=_documents_action('modifier', id_document, vue_fiche='lecture'),
            )
            if reponse is not None:
                return reponse
            return _documents_formulaire(doc, 'Modifier', doc['type_entite'], doc['id_entite'], retour, 'a_verifier',
                liaisons_biens=liaisons_biens, liaisons_locataires=liaisons_locataires,
                import_auto_non_revu=import_auto_non_revu), 500

    date_extraite_auto = None
    if not (doc.get('date_emission') or '').strip():
        ocr = (doc.get('ocr_texte_integral') or '').strip()
        if ocr:
            date_extraite_auto = extraire_date_document(ocr)
            if date_extraite_auto:

                pass

    meta_auto = {
        'type_document':        None,
        'montant_cents':        None,
        'numero_piece':         None,
        'locataire_suggere_id': None,
        'entite_detectee':      None,
        'entite_detectee_id':   None,
    }
    ocr_pour_meta = (doc.get('ocr_texte_integral') or '').strip()
    if ocr_pour_meta:

        id_bien_pour_meta = (
            liaisons_biens[0]['id_bien'] if liaisons_biens else None
        )
        meta_brut = extraire_metadonnees_document(
            ocr_texte=ocr_pour_meta,
            nom_fichier=(doc.get('nom_fichier') or ''),
            id_bien=id_bien_pour_meta,
        )

        if not (doc.get('type_document') or '').strip():
            meta_auto['type_document'] = meta_brut.get('type_document')
        if doc.get('montant_cents') is None:
            meta_auto['montant_cents'] = meta_brut.get('montant_cents')
        if not (doc.get('numero_piece') or '').strip():
            meta_auto['numero_piece'] = meta_brut.get('numero_piece')

        meta_auto['locataire_suggere_id'] = meta_brut.get('locataire_suggere_id')

        meta_auto['entite_detectee']    = meta_brut.get('entite_detectee')
        meta_auto['entite_detectee_id'] = meta_brut.get('entite_detectee_id')

    auto_filled_info = []
    if date_extraite_auto:
        auto_filled_info.append({
            'champ':   'date_emission',
            'label':   "Date d'émission",
            'valeur':  date_extraite_auto,
            'source':  'Texte du document — extraction automatique',
        })
    if meta_auto.get('type_document'):
        auto_filled_info.append({
            'champ':   'type_document',
            'label':   'Type de document',
            'valeur':  meta_auto['type_document'],
            'source':  'Texte du document — classification automatique',
        })
    if meta_auto.get('montant_cents') is not None:
        auto_filled_info.append({
            'champ':   'montant_euros',
            'label':   'Montant',
            'valeur':  '{:.2f} €'.format(meta_auto['montant_cents'] / 100),
            'source':  'Texte du document — extraction automatique',
        })
    if meta_auto.get('numero_piece'):
        auto_filled_info.append({
            'champ':   'numero_piece',
            'label':   'N° pièce / référence',
            'valeur':  meta_auto['numero_piece'],
            'source':  'Texte du document — extraction automatique',
        })
    if meta_auto.get('locataire_suggere_id'):
        auto_filled_info.append({
            'champ':   'locataire_suggere',
            'label':   'Locataire concerné',
            'valeur':  meta_auto['locataire_suggere_id'],
            'source':  'Texte du document — matching bien → locataire',
        })
    if meta_auto.get('entite_detectee'):
        auto_filled_info.append({
            'champ':   'entite_detectee',
            'label':   'Entité / société',
            'valeur':  meta_auto['entite_detectee'],
            'source':  'Texte du document — dénomination K-bis',
        })

    return _documents_formulaire(doc, 'Modifier', doc['type_entite'], doc['id_entite'], retour,
                           liaisons_biens=liaisons_biens,
                           liaisons_locataires=liaisons_locataires,
                           date_extraite_auto=date_extraite_auto,
                           meta_auto=meta_auto,
                           auto_filled_info=auto_filled_info,
                           import_auto_non_revu=import_auto_non_revu)

_GEMMA_TYPE_MAP = {

    'kbis':                          'K-bis (extrait RCS)',
    'k_bis':                         'K-bis (extrait RCS)',
    'k-bis':                         'K-bis (extrait RCS)',
    'extrait_kbis':                  'K-bis (extrait RCS)',
    'extrait_k_bis':                 'K-bis (extrait RCS)',
    'extrait_k-bis':                 'K-bis (extrait RCS)',
    'kbis_extrait_rcs':              'K-bis (extrait RCS)',
    'extrait_rcs':                   'K-bis (extrait RCS)',
    'immatriculation':               'K-bis (extrait RCS)',
    'immatriculation_rcs':           'K-bis (extrait RCS)',
    'extrait_immatriculation':       'K-bis (extrait RCS)',
    'statuts':                       'Statuts signés (version en vigueur)',
    'statuts_signes':                'Statuts signés (version en vigueur)',
    'avis_sirene':                   'Avis de situation SIRENE',
    'avis_de_situation_sirene':      'Avis de situation SIRENE',
    'attestation_immatriculation':   "Attestation d'immatriculation",
    'pv_ago':                        'PV Assemblée Générale Ordinaire (AGO)',
    'pv_assemblee_generale':         'PV Assemblée Générale Ordinaire (AGO)',
    'pv_ag':                         'PV Assemblée Générale Ordinaire (AGO)',
    'pv_age':                        'PV Assemblée Générale Extraordinaire (AGE)',
    'rapport_de_gestion':            'Rapport de gestion annuel',
    'comptes_annuels':               'Comptes annuels approuvés',
    'liasse_fiscale':                'Liasse fiscale',
    'declaration_fiscale':           'Déclaration fiscale annuelle (2044/2031/2065)',
    'rib':                           'RIB professionnel',
    'rib_professionnel':             'RIB professionnel',
    'acte_de_cession':               'Acte de cession de parts',
    'cession_de_parts':              'Acte de cession de parts',

    'dpe':                           'DPE (Diagnostic de Performance Énergétique)',
    'diagnostic_de_performance':     'DPE (Diagnostic de Performance Énergétique)',
    'diagnostic_energetique':        'DPE (Diagnostic de Performance Énergétique)',
    'diagnostic_amiante':            'Diagnostic amiante (DTA — avant 1997)',
    'dta':                           'Diagnostic amiante (DTA — avant 1997)',
    'diagnostic_plomb':              'Diagnostic plomb (CREP — avant 1949)',
    'crep':                          'Diagnostic plomb (CREP — avant 1949)',
    'diagnostic_electricite':        'Diagnostic électricité (installation > 15 ans)',
    'diagnostic_gaz':                'Diagnostic gaz (installation > 15 ans)',
    'erp':                           'État des risques et pollutions (ERP)',
    'etat_des_risques':              'État des risques et pollutions (ERP)',
    'etat_des_risques_et_pollutions':'État des risques et pollutions (ERP)',
    'taxe_fonciere':                 'Taxe foncière',
    'titre_de_propriete':            'Titre de propriété',
    'acte_vente':                    'Titre de propriété',
    'acte_de_vente':                 'Titre de propriété',
    'acte_notarie_acquisition':      'Titre de propriété',
    'acte_notarie':                  'Titre de propriété',
    'acte_notarial':                 'Titre de propriété',
    'acte_notarie_de_vente':         'Titre de propriété',
    'acte_authentique':              'Titre de propriété',
    'reglement_copropriete':         'Règlement de copropriété',
    'pv_ag_copropriete':             'Procès-verbal AG copropriété',
    'contrat_syndic':                'Contrat de syndic',
    'assurance_pno':                 'Assurance PNO (Propriétaire Non Occupant)',

    'bail':                          'Contrat de bail',
    'contrat_bail':                  'Contrat de bail',
    'contrat_de_bail':               'Contrat de bail',
    'bail_de_location':              'Contrat de bail',
    'avenant_bail':                  'Avenant au bail',
    'avenant_au_bail':               'Avenant au bail',
    'etat_des_lieux_entree':         'État des lieux entrée',
    'etat_des_lieux_de_entree':      'État des lieux entrée',
    'edl_entree':                    'État des lieux entrée',
    'etat_des_lieux_sortie':         'État des lieux sortie',
    'etat_des_lieux_de_sortie':      'État des lieux sortie',
    'edl_sortie':                    'État des lieux sortie',
    'quittance':                     'Quittances de loyer',
    'quittance_loyer':               'Quittances de loyer',
    'quittances_de_loyer':           'Quittances de loyer',
    'attestation_assurance_mrh':     'Attestation assurance MRH',
    'assurance_habitation':          'Attestation assurance MRH',
    'attestation_mrh':               'Attestation assurance MRH',
    'acte_de_cautionnement':         'Acte de cautionnement (garant)',
    'caution':                       'Acte de cautionnement (garant)',
    'cautionnement':                 'Acte de cautionnement (garant)',
    'solde_de_tout_compte':          'Solde de tout compte signé',

    'facture':                       'Facture travaux',
    'facture_travaux':               'Facture travaux',
    'devis':                         'Devis',
    'bon_intervention':              "Bon d'intervention",
    'bon_de_intervention':           "Bon d'intervention",
    'garantie_decennale':            'Garantie décennale',

    'declaration_sinistre':          'Déclaration de sinistre',
    'declaration_de_sinistre':       'Déclaration de sinistre',
    'rapport_expertise':             "Rapport d'expertise",

    'appel_charges':                 'Appel de charges syndic',
    'appel_de_charges':              'Appel de charges syndic',
    'decompte_charges':              'Décompte de charges définitif',
    'decompte_de_charges':           'Décompte de charges définitif',
    'releve_compteur':               'Relevé de compteur',

    'autre':                         'Autre',
    'other':                         'Autre',
    'inconnu':                       '',
    'unknown':                       '',
    'non_identifie':                 '',
    'non_classe':                    '',
}

def _normaliser_type_gemma(type_brut: str) -> str:
    """Documentation retirée de la version publique."""
    if not type_brut:
        return type_brut
    import re as _re

    import unicodedata as _ud
    def _normaliser(s):

        s = _ud.normalize('NFD', s)
        s = ''.join(c for c in s if _ud.category(c) != 'Mn')
        s = s.lower().strip()
        s = _re.sub(r'[\s\-/]+', '_', s)
        s = _re.sub(r'[^\w]', '', s)
        return s

    cle = _normaliser(type_brut)
    if cle in _GEMMA_TYPE_MAP:
        valeur = _GEMMA_TYPE_MAP[cle]
        if valeur != type_brut:
            logging.debug(
                "Gemma type normalisé : %r → %r (clé=%r)",
                type_brut, valeur, cle
            )
        return valeur

    logging.debug(
        "Gemma type non reconnu dans _GEMMA_TYPE_MAP : %r (cle normalisee=%r) "
        "— laissé tel quel, le bailleur corrigera manuellement.",
        type_brut, cle
    )
    return type_brut

@bp.route('/documents/<id_document>/analyser_gemma', methods=['POST'])
def documents_analyser_gemma(id_document):
    """Documentation retirée de la version publique."""
    from services.ia import gemma_import_client

    doc = get_document(id_document)
    if not doc:
        abort(404)

    from services import lecture_ia
    if not lecture_ia.lecture_ia_active():
        return jsonify({'statut': 'erreur', 'message': lecture_ia.PHRASE_LECTURE_ETEINTE,
                        'detail': lecture_ia.PHRASE_LECTURE_ETEINTE, 'duree_s': 0.0, 'moteur': None})

    chemin_absolu = _resoudre_chemin_document_niveau3(doc)
    if not chemin_absolu:
        chemin_legacy = (doc.get('chemin_fichier') or '').strip()
        if chemin_legacy:
            candidat = chemin_legacy
            if not os.path.isabs(candidat):
                candidat = os.path.join(BASE_DIR, candidat)
            candidat = os.path.realpath(os.path.abspath(candidat))
            if os.path.isfile(candidat):
                chemin_absolu = candidat

    if not chemin_absolu:
        return jsonify({
            'statut':   'erreur',
            'message':  'IA non disponible',
            'detail':   'Fichier du document introuvable sur le disque.',
            'duree_s':  0.0,
            'moteur':   None,
        })

    try:
        resultat = gemma_import_client.analyser_document(chemin_absolu)
    except Exception:  # noqa: BLE001 — defensif, jamais de 500
        logging.warning(
            "Gemma analyser_document a leve une exception pour doc=%s",
            id_document, exc_info=True,
        )
        return jsonify({
            'statut':   'erreur',
            'message':  'IA non disponible',
            'detail':   MESSAGE_IA_INDISPONIBLE,
            'duree_s':  0.0,
            'moteur':   None,
        })

    duree_ms = int(resultat.get('duree_ms') or 0)
    duree_s = round(duree_ms / 1000.0, 3)
    moteur_runtime = resultat.get('runtime_utilise')
    moteur_modele = resultat.get('modele_utilise')
    if moteur_runtime and moteur_modele:
        moteur = f"{moteur_runtime}:{moteur_modele}"
    else:
        moteur = moteur_runtime or moteur_modele or None

    if resultat.get('statut') != 'ok':

        return jsonify({
            'statut':   'erreur',
            'message':  'IA non disponible',
            'detail':   resultat.get('erreur') or '',
            'duree_s':  duree_s,
            'moteur':   moteur,
        })

    donnees = resultat.get('donnees') or {}
    montant_euros = donnees.get('montant_euros')
    montant_cents = None
    if isinstance(montant_euros, (int, float)):
        try:
            montant_cents = int(round(float(montant_euros) * 100))
        except (TypeError, ValueError):
            montant_cents = None

    extraction = {
        'type':             donnees.get('type_document'),
        'date':             donnees.get('date_document'),
        'montant_cents':    montant_cents,
        'numero_piece':     donnees.get('numero_piece'),
        'entite_acquereur': donnees.get('bailleur_nom'),
        'adresse_bien':     donnees.get('adresse_bien'),
    }

    if extraction.get('type'):
        extraction['type'] = _normaliser_type_gemma(extraction['type'])

    return jsonify({
        'statut':      'ok',
        'extraction':  extraction,
        'duree_s':     duree_s,
        'moteur':      moteur,
    })

def _synchroniser_liaisons_nn(id_document: str,
                              anciens_biens: set, nouveaux_biens: set,
                              anciens_locataires: set, nouveaux_locataires: set) -> None:
    """Documentation retirée de la version publique."""

    for id_bien in nouveaux_biens - anciens_biens:
        if id_bien:
            lier_document_a_bien(id_document, id_bien)
    for id_bien in anciens_biens - nouveaux_biens:
        if id_bien:
            delier_document_de_bien(id_document, id_bien)

    for id_locataire in nouveaux_locataires - anciens_locataires:
        if id_locataire:
            lier_document_a_locataire(
                id_document, id_locataire, biens_lies=nouveaux_biens,
            )
    for id_locataire in anciens_locataires - nouveaux_locataires:
        if id_locataire:
            delier_document_de_locataire(id_document, id_locataire)

@bp.route('/documents/<id_document>/supprimer', methods=['POST'])
def documents_supprimer(id_document):
    retour = _documents_retour(request.form.get('retour'))

    if id_document.startswith('DL-'):
        from database import get_document_locataire_by_id
        try:
            real_id = int(id_document[3:])
        except ValueError:
            abort(404)
        if not get_document_locataire_by_id(real_id):
            abort(404)
        try:
            from database import supprimer_document_locataire
            supprimer_document_locataire(real_id)
            enregistrer_action('ARCHIVER', 'document_locataire', id_document,
                               "Document locataire archivé", ip_source=request.remote_addr)
            flash('Document archivé.', 'success')
        except Exception as e:
            if est_carte_interne():
                return _documents_verification('supprimer', id_document)
            logging.critical(f"Erreur archivage document locataire {id_document} : {e}", exc_info=True)
            flash("Opération impossible. Veuillez réessayer.", 'danger')
        return rediriger_localement(retour, url_for('documents.documents_liste'))
    if not get_document(id_document):
        abort(404)
    try:
        archiver_entite('documents', 'id_document', id_document)
        enregistrer_action('ARCHIVER', 'document', id_document,
                           "Document archivé", ip_source=request.remote_addr)
        flash('Document archivé.', 'success')
    except sqlite3.OperationalError as e:
        if est_carte_interne():
            return _documents_verification('supprimer', id_document)
        flash_db_error(e, "ce document")
    except Exception as e:
        if est_carte_interne():
            return _documents_verification('supprimer', id_document)
        logging.critical(f"Erreur inattendue archivage document : {e}", exc_info=True)
        flash("Opération impossible. Veuillez réessayer.", 'danger')
    return rediriger_localement(retour, url_for('documents.documents_liste'))

@bp.route('/documents/<id_document>/desarchiver', methods=['POST'])
def documents_desarchiver(id_document):
    """Documentation retirée de la version publique."""

    if id_document.startswith('DL-'):
        if est_carte_interne():
            return refus_carte_interne(f'document:desarchiver:{id_document}', _documents_action('desarchiver', id_document), 'Ce document doit être géré depuis la fiche locataire.')
        flash("Ce document provient de la fiche locataire et ne peut pas etre desarchive depuis cette page.",
              'info')
        fallback_dl = _documents_retour(request.form.get('retour') or request.referrer)
        if not fallback_dl:
            for endpoint in ('documents.documents_liste', 'documents_liste'):
                try:
                    fallback_dl = url_for(endpoint)
                    break
                except Exception:  # noqa: BLE001
                    continue
            if not fallback_dl:
                fallback_dl = '/documents'
        return rediriger_localement(fallback_dl, url_for('documents.documents_liste'))
    doc = get_document(id_document)
    if not doc:
        abort(404)

    retour = _documents_retour(request.form.get('retour') or request.referrer, url_for('documents.documents_liste', archives=1))
    if not retour:
        for endpoint in ('documents.documents_liste', 'documents_liste'):
            try:
                retour = url_for(endpoint, archives=1)
                break
            except Exception:  # noqa: BLE001
                continue
        if not retour:
            retour = '/documents?archives=1'
    statut_courant = (doc.get('statut') or '').strip()
    if statut_courant != 'Archive':
        if est_carte_interne():
            return refus_carte_interne(f'document:desarchiver:{id_document}', _documents_action('desarchiver', id_document), 'Ce document n’est pas archivé.')
        flash(f"Ce document n'est pas archive (statut actuel : {statut_courant or 'inconnu'}).",
              'warning')
        return rediriger_localement(retour, url_for('documents.documents_liste', archives=1))
    try:
        execute(
            "UPDATE documents SET statut='Valide', date_archive=NULL "
            "WHERE id_document = ?",
            (id_document,),
        )
        enregistrer_action('modification', 'document', id_document,
                           "Document desarchive (statut Archive -> Valide)",
                           ip_source=request.remote_addr)
        logging.info("Document %s desarchive par l'utilisateur", id_document)
        flash('Document desarchive.', 'success')
    except sqlite3.OperationalError as e:
        if est_carte_interne():
            return _documents_verification('desarchiver', id_document)
        flash_db_error(e, "ce document")
    except Exception as e:
        if est_carte_interne():
            return _documents_verification('desarchiver', id_document)
        logging.critical("Erreur desarchivage document %s : %s",
                         id_document, e, exc_info=True)
        flash("Operation impossible. Veuillez reessayer.", 'danger')
    return rediriger_localement(retour, url_for('documents.documents_liste', archives=1))

@bp.route('/documents/<id_document>/telecharger')
def documents_telecharger(id_document):

    if id_document.startswith('DL-'):
        from database import get_document_locataire_by_id
        try:
            real_id = int(id_document[3:])
        except (ValueError, IndexError):
            abort(404)
        doc = get_document_locataire_by_id(real_id)
        if not doc or not doc.get('chemin_fichier'):
            abort(404)
        try:
            chemin = chemin_document_confine(doc['chemin_fichier'])
        except ValueError:
            abort(403, description='Chemin du document non autorisé.')
        if not os.path.isfile(chemin):
            abort(404)
        return reponse_piece_jointe(chemin, doc.get('nom_fichier'))

    doc = get_document(id_document)
    if not doc or not doc.get('chemin_fichier'):
        abort(404)
    if doc.get('chemin_fichier_absolu'):

        chemin_niveau3 = _resoudre_chemin_document_niveau3(doc)
        if chemin_niveau3:
            return reponse_piece_jointe(chemin_niveau3, doc.get('nom_affiche') or doc.get('nom_fichier'))
    try:
        chemin = chemin_document_confine(doc['chemin_fichier'])
    except ValueError:
        abort(403, description='Chemin du document non autorisé.')
    if not os.path.isfile(chemin):
        abort(404)
    return reponse_piece_jointe(chemin, doc.get('nom_affiche'))

@bp.route('/documents/<id_document>/apercu')
def documents_apercu_niveau3(id_document):
    """Documentation retirée de la version publique."""
    doc = get_document(id_document)
    if not doc:
        abort(404)
    chemin_resolu = _resoudre_chemin_document_niveau3(doc)
    if chemin_resolu is None:

        chemin_brut = (doc.get('chemin_fichier_absolu') or '').strip()
        if chemin_brut and not _chemin_est_autorise(_reloger_chemin_piece(chemin_brut)):
            abort(403)
        abort(404)
    return reponse_piece_jointe(chemin_resolu, doc.get('nom_fichier'))

@bp.route('/documents/<id_document>/telecharger_niveau3')
def documents_telecharger_niveau3(id_document):
    """Documentation retirée de la version publique."""
    doc = get_document(id_document)
    if not doc:
        abort(404)
    chemin_resolu = _resoudre_chemin_document_niveau3(doc)
    if chemin_resolu is None:
        chemin_brut = (doc.get('chemin_fichier_absolu') or '').strip()
        if chemin_brut and not _chemin_est_autorise(_reloger_chemin_piece(chemin_brut)):
            abort(403)
        abort(404)
    return reponse_piece_jointe(chemin_resolu, doc.get('nom_fichier'), telechargement=True)

@bp.route('/documents/<id_document>/rattacher_locataire', methods=['POST'])
def documents_rattacher_locataire(id_document):
    """Documentation retirée de la version publique."""
    id_locataire = (request.form.get('id_locataire') or '').strip()
    retour = _documents_retour(request.form.get('retour') or request.referrer)
    if not id_locataire:
        if est_carte_interne():
            return refus_carte_interne(f'document:rattacher_locataire:{id_document}', _documents_action('rattacher_locataire', id_document), 'Aucun locataire sélectionné.')
        flash("Aucun locataire sélectionné.", 'danger')
        return rediriger_localement(retour, url_for('documents.documents_liste')), 400
    doc = get_document(id_document)
    if not doc:
        abort(404)
    locataire = fetchone(
        "SELECT id_locataire, id_bien_affecte, identite_complete FROM locataires WHERE id_locataire = ?",
        (id_locataire,)
    )
    if not locataire:
        if est_carte_interne():
            return refus_carte_interne(f'document:rattacher_locataire:{id_document}', _documents_action('rattacher_locataire', id_document), 'Locataire introuvable.')
        flash("Locataire introuvable.", 'danger')
        return rediriger_localement(retour, url_for('documents.documents_liste')), 400

    biens_du_document = {b['id_bien'] for b in get_biens_par_document(id_document)}
    if biens_du_document and locataire.get('id_bien_affecte') not in biens_du_document:
        if est_carte_interne():
            return refus_carte_interne(f'document:rattacher_locataire:{id_document}', _documents_action('rattacher_locataire', id_document), 'Ce locataire n’est pas rattaché à un bien lié à ce document.')
        flash(
            "Ce locataire n'est pas rattaché à un bien lié à ce document. "
            "Rattachement refusé.",
            'danger'
        )
        return rediriger_localement(retour, url_for('documents.documents_liste')), 400
    try:
        valider_liaison_document_locataire(id_document, id_locataire)
        valider_document_bail_unique_locataire(id_document, id_locataire, type_document=doc.get('type_document'), statut=doc.get('statut'), archive=doc.get('archive') or 0)
    except ValueError as exc:
        texte_refus = message_pour_utilisateur(exc)
        if est_carte_interne():
            return refus_carte_interne(f'document:rattacher_locataire:{id_document}', _documents_action('rattacher_locataire', id_document), texte_refus)
        flash(texte_refus, 'danger')
        return rediriger_localement(retour, url_for('documents.documents_liste')), 400
    try:
        lier_document_a_locataire(id_document, id_locataire)
        enregistrer_action(
            'modification', 'document', id_document,
            f"Rattachement locataire {id_locataire}",
            ip_source=request.remote_addr
        )
        flash(f"Document rattaché au locataire « {locataire.get('identite_complete') or id_locataire} ».",
              'success')
    except Exception as e:
        if est_carte_interne():
            return _documents_verification('rattacher_locataire', id_document)
        logging.critical("Erreur rattachement locataire %s / %s : %s",
                         id_document, id_locataire, e, exc_info=True)
        flash("Opération impossible. Veuillez réessayer.", 'danger')
    return rediriger_localement(retour, url_for('documents.documents_liste'))

@bp.route('/documents/<id_document>/delier_locataire', methods=['POST'])
def documents_delier_locataire(id_document):
    """Documentation retirée de la version publique."""
    id_locataire = (request.form.get('id_locataire') or '').strip()
    retour = _documents_retour(request.form.get('retour') or request.referrer)
    if not id_locataire:
        if est_carte_interne():
            return refus_carte_interne(f'document:delier_locataire:{id_document}', _documents_action('delier_locataire', id_document), 'Aucun locataire sélectionné.')
        flash("Aucun locataire sélectionné.", 'danger')
        return rediriger_localement(retour, url_for('documents.documents_liste')), 400
    doc = get_document(id_document)
    if not doc:
        abort(404)
    try:
        delier_document_de_locataire(id_document, id_locataire)
        enregistrer_action(
            'modification', 'document', id_document,
            f"Déliaison locataire {id_locataire}",
            ip_source=request.remote_addr
        )
        flash("Liaison au locataire supprimée.", 'success')
    except Exception as e:
        if est_carte_interne():
            return _documents_verification('delier_locataire', id_document)
        logging.critical("Erreur déliaison locataire %s / %s : %s",
                         id_document, id_locataire, e, exc_info=True)
        flash("Opération impossible. Veuillez réessayer.", 'danger')
    return rediriger_localement(retour, url_for('documents.documents_liste'))

@bp.route('/documents/archivage')
def documents_archivage():
    """Documentation retirée de la version publique."""
    from db.documents import (
        get_candidats_archivage, count_candidats_archivage,
        SEUIL_ARCHIVAGE_ANNEE,
    )
    page       = max(1, safe_int(request.args.get('page'), 1))
    par_page   = 20
    filtre_annee   = safe_int(request.args.get('annee'), None)
    filtre_type    = request.args.get('type', '').strip() or None
    filtre_societe = request.args.get('societe', '').strip() or None
    filtre_bien    = request.args.get('bien', '').strip() or None

    total  = count_candidats_archivage(
        annee_max=filtre_annee or SEUIL_ARCHIVAGE_ANNEE,
        type_document=filtre_type,
        id_societe=filtre_societe,
        id_bien=filtre_bien,
    )
    offset = (page - 1) * par_page
    docs   = get_candidats_archivage(
        annee_max=filtre_annee or SEUIL_ARCHIVAGE_ANNEE,
        type_document=filtre_type,
        id_societe=filtre_societe,
        id_bien=filtre_bien,
        limit=par_page,
        offset=offset,
    )

    nb_pages  = max(1, (total + par_page - 1) // par_page)
    page      = max(1, min(page, nb_pages))
    debut_idx = (page - 1) * par_page
    pg = {
        'page':     page,
        'par_page': par_page,
        'total':    total,
        'nb_pages': nb_pages,
        'a_prec':   page > 1,
        'a_suiv':   page < nb_pages,
        'debut':    debut_idx + 1 if total else 0,
        'fin':      min(debut_idx + par_page, total),
        'pages':    list(range(max(1, page - 2), min(nb_pages, page + 2) + 1)),
    }

    return render_template(
        'documents_archivage.html',
        fiche_mode='lecture', fiche_contexte=_documents_contexte('Archivage prudent', 'bien' if filtre_bien else 'societe', filtre_bien or filtre_societe),
        docs=docs,
        pg=pg,
        seuil_annee=filtre_annee or SEUIL_ARCHIVAGE_ANNEE,
        filtre_type=filtre_type or '',
        filtre_societe=filtre_societe or '',
        filtre_bien=filtre_bien or '',
        **_docs_form_context(),
    )

@bp.route('/documents/sans_date')
def documents_sans_date():
    """Documentation retirée de la version publique."""
    from db.documents import get_documents_sans_date, count_documents_sans_date
    page     = max(1, safe_int(request.args.get('page'), 1))
    par_page = 20
    total    = count_documents_sans_date()
    offset   = (page - 1) * par_page
    docs     = get_documents_sans_date(limit=par_page, offset=offset)

    nb_pages  = max(1, (total + par_page - 1) // par_page)
    page      = max(1, min(page, nb_pages))
    debut_idx = (page - 1) * par_page
    pg = {
        'page':     page,
        'par_page': par_page,
        'total':    total,
        'nb_pages': nb_pages,
        'a_prec':   page > 1,
        'a_suiv':   page < nb_pages,
        'debut':    debut_idx + 1 if total else 0,
        'fin':      min(debut_idx + par_page, total),
        'pages':    list(range(max(1, page - 2), min(nb_pages, page + 2) + 1)),
    }

    return render_template('documents_sans_date.html', docs=docs, pg=pg, fiche_mode='lecture', fiche_contexte=_documents_contexte('Documents sans date'))

@bp.route('/documents/<id_document>/archiver_prudent', methods=['POST'])
def documents_archiver_prudent(id_document):
    """Documentation retirée de la version publique."""
    from db.documents import archiver_document as _archiver
    doc = get_document(id_document)
    if not doc:
        abort(404)
    retour = _documents_retour(request.form.get('retour'), url_for('documents.documents_archivage'))
    try:
        modifie = _archiver(id_document)
        if modifie:
            enregistrer_action('ARCHIVER', 'document', id_document,
                               "Archivage prudent P5.07j (archive=1)",
                               ip_source=request.remote_addr)
            flash('Document archivé.', 'success')
        else:
            flash('Ce document est déjà archivé.', 'info')
    except Exception as exc:
        if est_carte_interne():
            return _documents_verification('archiver_prudent', id_document)
        logging.critical("Erreur archivage prudent doc %s : %s", id_document, exc, exc_info=True)
        flash("Opération impossible. Veuillez réessayer.", 'danger')
    if retour:
        return rediriger_localement(retour, url_for('documents.documents_archivage'))
    for endpoint in ('documents.documents_archivage', 'documents_archivage'):
        try:
            return redirect(url_for(endpoint))
        except Exception:  # noqa: BLE001
            continue
    return redirect('/documents/archivage')

@bp.route('/documents/<id_document>/desarchiver_prudent', methods=['POST'])
def documents_desarchiver_prudent(id_document):
    """Documentation retirée de la version publique."""
    from db.documents import desarchiver_document as _desarchiver
    doc = get_document(id_document)
    if not doc:
        abort(404)
    retour = _documents_retour(request.form.get('retour'))
    try:
        modifie = _desarchiver(id_document)
        if modifie:
            enregistrer_action('modification', 'document', id_document,
                               "Désarchivage prudent P5.07j (archive=0)",
                               ip_source=request.remote_addr)
            flash('Document désarchivé.', 'success')
        else:
            flash('Ce document n\'est pas archivé.', 'info')
    except Exception as exc:
        if est_carte_interne():
            return _documents_verification('desarchiver_prudent', id_document)
        logging.critical("Erreur desarchivage prudent doc %s : %s", id_document, exc, exc_info=True)
        flash("Opération impossible. Veuillez réessayer.", 'danger')
    if retour:
        return rediriger_localement(retour, url_for('documents.documents_liste'))
    return redirect('/documents')

@bp.route('/documents/archiver_multiple', methods=['POST'])
def documents_archiver_multiple():
    """Documentation retirée de la version publique."""
    from db.documents import archiver_documents_multiples

    if request.is_json:
        data = request.get_json(silent=True) or {}
        ids = data.get('ids', [])
    else:
        ids = request.form.getlist('ids[]') or request.form.getlist('ids')

    interne_natif = est_carte_interne() and not request.is_json
    if not ids:
        if interne_natif:
            return refus_carte_interne('document:archiver_multiple', _documents_action('archiver_multiple'), 'Aucun document sélectionné.')
        return jsonify({'error': 'Aucun identifiant fourni'}), 400

    try:
        nb = archiver_documents_multiples(ids)
        for id_doc in ids:
            enregistrer_action('ARCHIVER', 'document', id_doc,
                               f"Archivage multiple P5.07j ({nb} docs)",
                               ip_source=request.remote_addr)
        if interne_natif:
            flash(f'{nb} document(s) archivé(s).', 'success')
            return rediriger_localement(_documents_retour(request.form.get('retour'), _documents_action('archivage')), url_for('documents.documents_archivage'))
        return jsonify({'archive': nb})
    except Exception as exc:
        if interne_natif:
            return _documents_verification('archiver_multiple')
        logging.critical("Erreur archivage multiple : %s", exc, exc_info=True)
        return jsonify({'error': 'Erreur interne'}), 500

@bp.route('/documents/<id_document>/definir_annee', methods=['POST'])
def documents_definir_annee(id_document):
    """Documentation retirée de la version publique."""
    from db.documents import definir_annee_document
    doc = get_document(id_document)
    if not doc:
        abort(404)
    annee  = safe_int(request.form.get('annee'), None)
    retour = _documents_retour(request.form.get('retour'), url_for('documents.documents_sans_date'))
    if not annee or annee < 1990 or annee > 2099:
        if est_carte_interne():
            return refus_carte_interne(f'document:definir_annee:{id_document}', _documents_action('definir_annee', id_document), 'Année invalide. Saisissez une valeur entre 1990 et 2099.')
        flash("Année invalide. Saisissez une valeur entre 1990 et 2099.", 'warning')
        return rediriger_localement(retour or '/documents/sans_date', url_for('documents.documents_sans_date'))
    try:
        modifie = definir_annee_document(id_document, annee)
        if modifie:
            enregistrer_action('modification', 'document', id_document,
                               f"Année définie manuellement : {annee} (P5.07j)",
                               ip_source=request.remote_addr)
            flash(f'Année {annee} enregistrée.', 'success')
        else:
            flash('Document introuvable.', 'warning')
    except Exception as exc:
        if est_carte_interne():
            return _documents_verification('definir_annee', id_document)
        logging.critical("Erreur définition année doc %s : %s", id_document, exc, exc_info=True)
        flash("Opération impossible. Veuillez réessayer.", 'danger')
    return rediriger_localement(retour or '/documents/sans_date', url_for('documents.documents_sans_date'))

from routes import documents_import  # noqa: E402,F401

from routes.documents_import import (  # noqa: E402,F401
    _extension_normalisee, _verifier_fichier_importable, _chemin_stockage_import,
    _cascade_a_echoue_extraction, _session_import_payload,
    _capturer_corrections_gemma_import, _locataires_pour_bien,
    documents_importer_formulaire, _aplatir_extraction_pure_pour_preview,
    documents_importer_analyser, documents_importer_preview,
    documents_importer_preview_fichier, _cible_document_import_ia,
    _executer_ecriture_document_import, documents_importer_sauvegarder,
    _MAGIC_BYTES_PAR_EXT, _TAILLE_MAX_IMPORT,
)
