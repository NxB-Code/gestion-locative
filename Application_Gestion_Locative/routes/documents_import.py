"""Documentation retirée de la version publique."""
from flask import (
    render_template, request, redirect, url_for, flash, abort, send_file, session, g,
)

from database import fetchone, fetchall, enregistrer_action, UPLOAD_DIR
from db.documents import get_document_par_hash_md5, ajouter_document_enrichi
import os, logging, sqlite3
import hashlib
import uuid
from datetime import datetime
from functools import wraps
from services.carte_interne import (
    est_carte_interne, refus_carte_interne, verification_carte_interne,
)
from helpers import safe_int
from helpers_flash import flash_db_error
from markupsafe import Markup
from services.navigation_unifiee import nav_url
from services.refus_metier import RefusMetier, message_pour_utilisateur

from routes.documents import (
    bp, _nb_imports_auto_non_revus, _chemin_est_autorise, _mimetype_depuis_nom,
    _liste_types_document, _type_document_preselection_canonique,
)

_LIBELLES_ANCIENS_TYPES = {
    'quittance_loyer': 'Quittance de loyer', 'crg': 'Compte-rendu de gestion (CRG)', 'facture': 'Facture',
    'avis_echeance': "Avis d'echeance", 'bail': 'Bail', 'etat_des_lieux_entree': 'Etat des lieux — entree',
    'etat_des_lieux_sortie': 'Etat des lieux — sortie', 'avis_impot': "Avis d'imposition / taxe fonciere",
    'courrier': 'Courrier', 'attestation': 'Attestation', 'assurance': 'Assurance', 'autre': 'Autre',
}

def _type_canonique_import(valeur):
    """Documentation retirée de la version publique."""
    valeur = (valeur or '').strip()
    if not valeur or valeur in _LIBELLES_ANCIENS_TYPES:
        return valeur, _LIBELLES_ANCIENS_TYPES.get(valeur, '')
    canonique, libelle = _type_document_preselection_canonique(valeur)
    return (canonique, libelle) if canonique else (valeur, '')

def _choix_type_document(valeur):
    """Documentation retirée de la version publique."""
    valeur, libelle = _type_canonique_import(valeur or 'Autre')
    types = list(_liste_types_document())
    if valeur not in {v for v, _ in types}:
        types.append((valeur, libelle or valeur))
    return types, valeur

MESSAGE_ANALYSE_INTERNE = "Erreur interne lors de l'analyse ; le detail est dans le journal."
MESSAGE_ANALYSE_INTERNE_EXTRACTION = (
    "Erreur interne lors de l'analyse (extraction pure) ; le detail est dans le journal."
)

_DEMANDES_GARDEES = 4
_BROUILLONS_GARDES = 2

def _creer_en_session(prefixe, ident, valeur, garder):
    """Documentation retirée de la version publique."""
    session['import_rang'] = session.get('import_rang', 0) + 1
    valeur['rang'] = session['import_rang']
    session[prefixe + ident] = valeur
    cles = sorted((c for c in session if c.startswith(prefixe)), reverse=True,
                  key=lambda c: session[c].get('rang', 0) if isinstance(session[c], dict) else 0)
    for cle in cles[garder:]:
        session.pop(cle)

_ORIGINES_SANS_BIEN = ('societe', 'artisan', 'syndic')
_FICHES_ORIGINE = {
    'bien': ('biens.biens_modifier', 'id_bien'),
    'locataire': ('locataires.locataires_modifier', 'id_locataire'),
    'societe': ('societes.societes_modifier', 'id_societe'),
    'artisan': ('artisans.artisans_modifier', 'id_artisan'),
    'syndic': ('syndics.syndic_detail', 'id_syndic'),
}

def _bien_facultatif(origine, id_entite_source):
    return (origine or '') in _ORIGINES_SANS_BIEN and bool(id_entite_source)

def _retour_apres_import(origine, id_entite_source, id_bien):
    """Documentation retirée de la version publique."""
    if origine in _FICHES_ORIGINE and id_entite_source:
        endpoint, cle = _FICHES_ORIGINE[origine]
        return redirect(nav_url(endpoint, nav_conserver_retour=True, **{cle: id_entite_source}))
    if id_bien:
        return redirect(nav_url('biens.biens_modifier', nav_conserver_retour=True, id_bien=id_bien))
    return redirect(nav_url('documents.documents_liste', nav_conserver_retour=True))

def _biens_de_l_origine(biens, origine, id_entite_source):
    """Documentation retirée de la version publique."""
    if origine == 'societe':
        return [b for b in biens if b['id_societe'] == id_entite_source]
    if origine == 'locataire':
        fiche = fetchone('SELECT id_bien_affecte FROM locataires WHERE id_locataire = ?', (id_entite_source,))
        id_bien = fiche['id_bien_affecte'] if fiche else None
    elif origine == 'bien':
        id_bien = id_entite_source
    else:
        return biens
    if not id_bien:
        return biens
    return [b for b in _avec_biens(biens, id_bien) if b['id_bien'] == id_bien]

def _avec_biens(biens, *ids_bien):
    """Documentation retirée de la version publique."""
    biens = list(biens)
    for id_bien in ids_bien:
        if id_bien and all(b['id_bien'] != id_bien for b in biens):
            fiche = fetchone('SELECT * FROM biens WHERE id_bien = ?', (id_bien,))
            if fiche:
                biens.append(dict(fiche))
    return biens

def _retour_vers_formulaire(origine, id_entite_source, bien, locataire, type_document):
    """Documentation retirée de la version publique."""
    kwargs = {'bien': bien, 'locataire': locataire, 'type_document': type_document,
              'origine': origine, 'id_entite': id_entite_source}
    try:
        _contexte_import(origine, id_entite_source, bien, locataire)
    except ValueError:
        del kwargs['bien'], kwargs['locataire']
        try:
            _contexte_import(origine, id_entite_source)
        except ValueError:
            del kwargs['origine'], kwargs['id_entite']

    return redirect(nav_url('documents.documents_importer_formulaire', nav_conserver_retour=True,
                            **{cle: valeur for cle, valeur in kwargs.items() if valeur}))

def _contexte_import(origine, source, bien='', locataire=''):
    """Documentation retirée de la version publique."""
    requetes = {
        'bien': 'SELECT * FROM biens WHERE id_bien = ?',
        'locataire': 'SELECT * FROM locataires WHERE id_locataire = ?',
        'societe': 'SELECT * FROM societes WHERE id_societe = ?',
        'artisan': 'SELECT * FROM artisans WHERE id_artisan = ?',
        'syndic': 'SELECT * FROM syndics WHERE id_syndic = ?',
    }
    if origine not in ('', 'global', *requetes):
        raise RefusMetier("Origine d'import inconnue.")
    if bool(source) != (origine in requetes):
        raise RefusMetier("L'entité source de l'import est manquante ou incompatible.")
    objet = fetchone(requetes[origine], (source,)) if source else None
    if source and not objet:
        raise RefusMetier("L'entité source de l'import n'existe plus.")
    objet = dict(objet) if objet else {}
    b = fetchone(requetes['bien'], (bien,)) if bien else None
    l = fetchone(requetes['locataire'], (locataire,)) if locataire else None
    if (bien and not b) or (locataire and not l):
        raise RefusMetier("Le bien ou le locataire sélectionné n'existe plus.")
    if l and bien and l['id_bien_affecte'] != bien:
        raise RefusMetier("Le locataire sélectionné ne correspond pas au bien.")
    if origine == 'bien' and bien and source != bien:
        raise RefusMetier("Le bien sélectionné ne correspond pas à la fiche source.")
    if origine == 'locataire' and ((locataire and source != locataire) or
                                  (bien and objet.get('id_bien_affecte') != bien)):
        raise RefusMetier("La sélection ne correspond pas au locataire source.")
    if origine == 'societe' and b and b['id_societe'] != source:
        raise RefusMetier("Le bien sélectionné n'appartient pas à la société source.")
    libelle = next((objet.get(k) for k in ('identite_complete', 'adresse_complete',
                   'nom_societe', 'nom') if objet.get(k)), source)
    chemin = ['Documents']
    if source:
        chemin.append(f'{libelle} · {source}')
    elif b:
        chemin.append(f"{dict(b).get('adresse_complete') or bien} · {bien}")
    return {'chemin': chemin, 'titre': 'Importer un document',
            'retour_url': url_for('documents.documents_liste'),
            'retour_libelle': 'Documents'}

def _verification_import_analyse(message):
    demande = getattr(g, 'import_demande', None)
    if demande:
        demande['etat'] = 'a_verifier'
        session['import_demande_' + g.import_jeton] = demande
    if est_carte_interne() and demande:
        return verification_carte_interne(
            'import-analyse-' + g.import_jeton,
            url_for('documents.documents_importer_analyser'), message,
            url_for('documents.documents_liste'))
    flash(message + ' Consultez les documents avant de recommencer.', 'warning')
    return redirect(nav_url(
        'documents.documents_liste', nav_conserver_retour=True))

def _encadrer_analyse_import(fonction):
    """Documentation retirée de la version publique."""
    @wraps(fonction)
    def executer():
        jeton = (request.form.get('import_demande') or '').strip()
        demande = session.get('import_demande_' + jeton) if jeton else None
        if (jeton or est_carte_interne()) and not demande:

            message = "Demande d'import expirée ou inconnue. Rouvrez le formulaire."
            if est_carte_interne():
                return refus_carte_interne('import-analyse-' + jeton,
                                           url_for('documents.documents_importer_analyser'), message)
            flash(message, 'warning')
            poste = {cle: (request.form.get(cle) or '').strip() for cle in (
                'origine', 'id_entite_source', 'bien', 'locataire', 'type_document_selectionne', 'type_document_prefer')}
            return _retour_vers_formulaire(
                poste['origine'].lower(), poste['id_entite_source'], poste['bien'], poste['locataire'],
                poste['type_document_selectionne'] or poste['type_document_prefer'])
        g.import_jeton, g.import_demande = jeton, demande
        if demande and demande.get('etat') != 'propre':
            return _verification_import_analyse("Cet envoi a déjà été traité ou son résultat reste à vérifier.")
        try:
            resultat = fonction()
        except Exception:
            if demande and demande.get('effet_possible'):
                logging.exception("Import : issue de l'analyse à vérifier")
                return _verification_import_analyse("L'import a été interrompu après un stockage ou une écriture possible.")
            raise
        if demande and demande.get('effet_possible') and demande.get('etat') == 'propre':
            demande['etat'] = 'traite'
            session['import_demande_' + jeton] = demande
        return resultat
    return executer

def _ecrire_cache_ia_succes(
    resultat_ia: dict,
    hash_md5: str,
    type_document_selectionne: str,
    modele_pour_cache: str | None,
    pipeline_utilise: str | None,
) -> None:
    """Documentation retirée de la version publique."""
    try:
        if (resultat_ia.get('statut') or '').lower() != 'ok':
            return
        if (resultat_ia.get('verdict_local') or '').lower() not in {
            'correct', 'partiel',
        }:
            return
        from services.cache_ia import ecrire_cache  # noqa: PLC0415
        modele_cache_ecriture = (
            resultat_ia.get('modele_utilise') or modele_pour_cache
        )
        if not modele_cache_ecriture:
            return

        from services.import_auto import (  # noqa: PLC0415
            _CATEGORIES_WARNINGS_COPIES_ECARTS,
        )
        warnings_pour_cache = [
            w for w in (resultat_ia.get('warnings') or [])
            if not (
                isinstance(w, dict)
                and (w.get('categorie') or '')
                in _CATEGORIES_WARNINGS_COPIES_ECARTS
            )
        ]
        ecrire_cache(
            hash_md5=hash_md5,
            type_document=type_document_selectionne,
            modele=modele_cache_ecriture,
            pipeline=resultat_ia.get('pipeline_utilise')
            or pipeline_utilise or 'multimodal_direct',
            donnees=resultat_ia.get('donnees') or {},
            warnings=warnings_pour_cache,
            duree_ms=resultat_ia.get('duree_ms'),
        )
    except Exception as exc_cache_w:  # noqa: BLE001

        logging.info("Cache IA : ecriture ignoree (%s)", exc_cache_w)

_MAGIC_BYTES_PAR_EXT = {
    '.pdf':  (b'%PDF-',),
    '.jpg':  (b'\xff\xd8\xff',),
    '.jpeg': (b'\xff\xd8\xff',),
    '.png':  (b'\x89PNG\r\n\x1a\n',),
    '.webp': (b'RIFF',),
}

_TAILLE_MAX_IMPORT = 15 * 1024 * 1024

def taille_max_fichier_mo():
    return _TAILLE_MAX_IMPORT // (1024 * 1024)

bp.add_app_template_global(taille_max_fichier_mo)

_EXTENSIONS_IMPORT = {
    '.pdf': '.pdf',
    '.jpg': '.jpg',
    '.jpeg': '.jpeg',
    '.png': '.png',
    '.webp': '.webp',
}

def _extension_affichee(nom_fichier: str) -> str:
    """Documentation retirée de la version publique."""
    if not nom_fichier or '.' not in nom_fichier:
        return ''
    return '.' + nom_fichier.rsplit('.', 1)[1].lower()

def _extension_normalisee(nom_fichier: str) -> str:
    """Documentation retirée de la version publique."""
    return _EXTENSIONS_IMPORT.get(_extension_affichee(nom_fichier), '')

def _verifier_fichier_importable(contenu: bytes, nom_fichier: str) -> tuple[bool, str]:
    """Documentation retirée de la version publique."""
    if not contenu:
        return False, "Fichier vide."
    if len(contenu) > _TAILLE_MAX_IMPORT:
        return False, (
            f"Fichier trop volumineux : {len(contenu) // (1024 * 1024)} Mo "
            f"> limite {_TAILLE_MAX_IMPORT // (1024 * 1024)} Mo."
        )
    extension = _extension_normalisee(nom_fichier)
    if extension not in _MAGIC_BYTES_PAR_EXT:
        extension_refusee = _extension_affichee(nom_fichier)
        return False, (
            f"Extension non autorisee : {extension_refusee or '(aucune)'}. "
            "Attendu : PDF, JPG, JPEG, PNG, WEBP."
        )
    signatures = _MAGIC_BYTES_PAR_EXT[extension]
    debut = contenu[:16]
    if not any(debut.startswith(sig) for sig in signatures):
        return False, (
            "Signature du fichier incompatible avec son extension "
            f"({extension}). Fichier potentiellement corrompu ou usurpe."
        )

    if extension == '.webp' and contenu[8:12] != b'WEBP':
        return False, "Fichier .webp invalide (marqueur WEBP absent)."
    return True, ''

def _chemin_stockage_import(annee: int, id_document: str, extension: str) -> str:
    """Documentation retirée de la version publique."""
    annee_int = int(annee) if annee else datetime.now().year
    dossier = os.path.join(UPLOAD_DIR, str(annee_int))
    os.makedirs(dossier, exist_ok=True)
    nom_physique = f"{id_document}{extension}"
    return os.path.join(dossier, nom_physique)

def _cascade_a_echoue_extraction(resultat_ia: dict | None) -> bool:
    """Documentation retirée de la version publique."""
    if not isinstance(resultat_ia, dict):
        return False
    if (resultat_ia.get('pipeline_utilise') or '') != 'ocr_cascade':
        return False
    verdict = (resultat_ia.get('verdict_local') or '').lower()
    if verdict in {'rate_contenu', 'rate_timeout'}:
        return True
    if resultat_ia.get('timeout_depasse') is True:
        return True
    donnees = resultat_ia.get('donnees') or {}
    if not isinstance(donnees, dict):
        return False

    if donnees and not any(
        (v not in (None, '', [], {})) for v in donnees.values()
    ):
        return True
    if not donnees:
        return True
    return False

def _session_import_payload(
    id_session: str,
    id_document: str,
    chemin_absolu: str,
    nom_fichier_original: str,
    hash_md5: str,
    extension: str,
    taille_octets: int,
    donnees_ia: dict,
    statut_ia: str,
    erreur_ia: str | None,
    id_bien_prefer: str,
    id_locataire_prefer: str,
    type_document_prefer: str = '',
    origine: str = '',
    id_entite_source: str = '',
    warnings_ia: list | None = None,
    pipeline_utilise: str = 'multimodal_direct',
    cascade_doute: bool = False,
    ecarts_base: list | None = None,
    comporte_ecart_bloquant: bool = False,
    identite_entite_source: str = '',
    garde_fous_erreur_technique: bool = False,
    mode_auto_actif_pour_type: bool = False,
    auto_motifs_libelles: list | None = None,
    scores_confiance: dict | None = None,
) -> dict:
    """Documentation retirée de la version publique."""
    donnees_ia = dict(donnees_ia or {})

    if type_document_prefer and not (donnees_ia.get('type_document') or '').strip():
        donnees_ia['type_document'] = type_document_prefer
    return {
        'id_session': id_session,
        'id_document': id_document,
        'chemin_absolu': chemin_absolu,
        'nom_fichier_original': nom_fichier_original,
        'hash_md5': hash_md5,
        'extension': extension,
        'taille_octets': taille_octets,
        'donnees_ia': donnees_ia,
        'statut_ia': statut_ia,
        'erreur_ia': erreur_ia,
        'id_bien_prefer': id_bien_prefer or '',
        'id_locataire_prefer': id_locataire_prefer or '',
        'type_document_prefer': type_document_prefer or '',

        'origine': origine or '',
        'id_entite_source': id_entite_source or '',

        'warnings_ia': warnings_ia or [],

        'pipeline_utilise': pipeline_utilise or 'multimodal_direct',

        'cascade_doute': bool(cascade_doute),

        'ecarts_base': ecarts_base or [],
        'comporte_ecart_bloquant': bool(comporte_ecart_bloquant),
        'identite_entite_source': identite_entite_source or '',

        'garde_fous_erreur_technique': bool(garde_fous_erreur_technique),

        'mode_auto_actif_pour_type': bool(mode_auto_actif_pour_type),
        'auto_motifs_libelles': auto_motifs_libelles or [],

        'scores_confiance': scores_confiance or None,
        'timestamp': datetime.now().isoformat(),
    }

def _capturer_corrections_gemma_import(
    payload: dict,
    id_document: str,
    valeurs_finales: dict,
) -> int:
    """Documentation retirée de la version publique."""
    if not payload or not id_document or not valeurs_finales:
        return 0
    if payload.get('lecture_indisponible'):
        return 0
    donnees_ia = payload.get('donnees_ia') or {}

    signature = (
        (payload.get('hash_md5') or '')[:12]
        or payload.get('nom_fichier_original', '')
    )

    correspondance = [
        ('type_document', 'type_document'),
        ('id_societe',    'id_societe_candidat'),
        ('id_bien',       'id_bien_candidat'),
    ]

    try:
        from services.ia.gemma_import_client import (  # noqa: PLC0415
            enregistrer_correction_import,
        )
    except Exception as exc:  # noqa: BLE001
        logging.info(
            "Hook capture : import gemma_import_client impossible : %s", exc
        )
        return 0

    nb_inserees = 0
    for champ_final, champ_ia in correspondance:
        valeur_finale = (valeurs_finales.get(champ_final) or '').strip()
        valeur_ia_raw = donnees_ia.get(champ_ia)
        valeur_ia = (str(valeur_ia_raw).strip()
                     if valeur_ia_raw is not None else '')
        if not valeur_finale:
            continue

        if valeur_ia == valeur_finale:
            continue
        ok = enregistrer_correction_import(
            id_document=id_document,
            champ_corrige=champ_final,
            valeur_brute_ia=valeur_ia,
            valeur_corrigee_utilisateur=valeur_finale,
            signature_document=signature,
        )
        if ok:
            nb_inserees += 1
    return nb_inserees

def _locataires_pour_bien(id_bien: str) -> list:
    """Documentation retirée de la version publique."""
    if not id_bien:
        return []
    return fetchall(
        """SELECT id_locataire, identite_complete, statut_locataire
             FROM locataires
            WHERE id_bien_affecte = ?
              AND (archive = 0 OR archive IS NULL)
            ORDER BY statut_locataire, identite_complete""",
        (id_bien,)
    )

@bp.route('/documents/importer', methods=['GET'])
def documents_importer_formulaire():
    """Documentation retirée de la version publique."""
    id_bien_prefer = (request.args.get('bien') or '').strip()
    id_locataire_prefer = (request.args.get('locataire') or '').strip()

    type_document_prefer = _type_canonique_import(request.args.get('type_document'))[0]

    origine = (request.args.get('origine') or '').strip().lower()
    if origine == 'carte' and not request.args.get('id_entite'):
        origine = ''
    id_entite_source = (request.args.get('id_entite') or '').strip()

    try:
        fiche_contexte = _contexte_import(origine, id_entite_source,
                                          id_bien_prefer, id_locataire_prefer)
    except ValueError as exc:
        abort(400, message_pour_utilisateur(exc))
    import_demande = uuid.uuid4().hex
    _creer_en_session('import_demande_', import_demande,
                      {'origine': origine, 'id_entite_source': id_entite_source, 'etat': 'propre'}, _DEMANDES_GARDEES)

    from database import get_biens as _get_biens
    from database import get_locataires as _get_locataires

    biens = _get_biens() or []
    locataires = _get_locataires() or []

    from services import lecture_ia
    ollama_ok = False
    if lecture_ia.lecture_ia_active():
        try:
            from services.ia.gemma_import_client import ollama_est_joignable
            ollama_ok = ollama_est_joignable()
        except Exception:  # noqa: BLE001
            ollama_ok = False

    types_attendus_famille: list[str] | None = None
    libelle_origine_ui = ''
    try:
        from db.familles_types_documents import (  # noqa: PLC0415
            types_attendus_pour_origine, libelle_origine,
        )
        types_attendus_famille = types_attendus_pour_origine(origine)
        libelle_origine_ui = libelle_origine(origine)
    except Exception:  # noqa: BLE001

        types_attendus_famille = None
        libelle_origine_ui = ''

    return render_template(
        'documents_import_formulaire.html',
        fiche_mode='edition', fiche_contexte=fiche_contexte,
        import_demande=import_demande,
        biens=_biens_de_l_origine(biens, origine, id_entite_source),
        bien_facultatif=_bien_facultatif(origine, id_entite_source),
        locataires=locataires,
        id_bien_prefer=id_bien_prefer,
        id_locataire_prefer=id_locataire_prefer,
        type_document_prefer=type_document_prefer,
        origine=origine,
        id_entite_source=id_entite_source,
        types_attendus_famille=types_attendus_famille,
        libelle_origine_ui=libelle_origine_ui,
        ollama_ok=ollama_ok,
        taille_max_mo=_TAILLE_MAX_IMPORT // (1024 * 1024),
        nb_imports_auto_non_revus=_nb_imports_auto_non_revus(),
    )

def _aplatir_extraction_pure_pour_preview(
    donnees_schema: dict,
    type_document_selectionne: str,
) -> dict:
    """Documentation retirée de la version publique."""
    correspondance_champs_bruts: dict[str, str] = {}

    def _premier_present(cles, champ_aplati=None):
        for c in cles:
            v = donnees_schema.get(c)
            if v is not None and v != '':
                if champ_aplati and c != champ_aplati:
                    correspondance_champs_bruts[champ_aplati] = c
                return v
        return None

    res: dict = {
        'type_document': type_document_selectionne,
        'type_document_sous_type': '',
        'date_document': _premier_present([
            'date_debut', 'date_diagnostic', 'date_facture',
            'date_devis', 'date_edl', 'date_emission',
            'date_acte', 'date_ag', 'date_avenant',
            'date_debut_bail', 'date_document',
        ], champ_aplati='date_document'),
        'montant_euros': _premier_present([
            'montant_total_eur', 'montant_eur',
            'loyer_hc_eur', 'loyer_eur',
            'montant_total_euros', 'montant_euros', 'capital_euros',
        ], champ_aplati='montant_euros'),
        'numero_piece': _premier_present([
            'numero_facture', 'numero_devis', 'numero_contrat', 'siren',
        ], champ_aplati='numero_piece'),
        'locataire_nom': donnees_schema.get('locataire_nom'),
        'bailleur_nom': _premier_present([
            'bailleur_nom', 'nom_societe', 'artisan_nom', 'syndic_nom',
        ], champ_aplati='bailleur_nom'),
        'adresse_bien': _premier_present([
            'adresse_bien', 'adresse_garage',
        ], champ_aplati='adresse_bien'),
        'annee_document': donnees_schema.get('annee_document'),
        'id_societe_candidat': None,
        'id_bien_candidat': None,
        'score_confiance': None,

        'extraction_pure_raw': dict(donnees_schema),

        '_correspondance_champs_bruts': correspondance_champs_bruts,
    }

    if res['annee_document'] is None and res['date_document']:
        try:
            val = str(res['date_document']).strip()
            if len(val) >= 4 and val[:4].isdigit():
                res['annee_document'] = int(val[:4])
        except (TypeError, ValueError):
            pass

    return res

@bp.route('/documents/importer/analyser', methods=['POST'])
@_encadrer_analyse_import
def documents_importer_analyser():
    """Documentation retirée de la version publique."""
    fichier = request.files.get('fichier')
    id_bien_prefer = (request.form.get('bien') or '').strip()
    id_locataire_prefer = (request.form.get('locataire') or '').strip()

    type_document_prefer = (request.form.get('type_document_prefer') or '').strip()

    origine = (request.form.get('origine') or '').strip().lower()
    id_entite_source = (request.form.get('id_entite_source') or '').strip()

    type_document_selectionne = (
        request.form.get('type_document_selectionne') or ''
    ).strip()

    def _retour_formulaire(message="Import refusé avant stockage. Vérifiez le fichier et la sélection.",
                           selection_refusee=False):
        if est_carte_interne():
            return refus_carte_interne(
                'import-analyse-' + g.import_jeton,
                url_for('documents.documents_importer_analyser'), message)

        if selection_refusee:

            flash(message, 'danger')
        return _retour_vers_formulaire(origine, id_entite_source, id_bien_prefer, id_locataire_prefer,
                                       type_document_selectionne or type_document_prefer)

    demande = getattr(g, 'import_demande', None)
    if demande and (origine != demande['origine'] or
                    id_entite_source != demande['id_entite_source']):
        return _retour_formulaire("L'origine métier de cet envoi a changé. Rouvrez l'import depuis la fiche source.")
    try:
        _contexte_import(origine, id_entite_source, id_bien_prefer, id_locataire_prefer)
    except ValueError as exc:
        return _retour_formulaire(message_pour_utilisateur(exc), selection_refusee=True)

    if not fichier or not fichier.filename:
        flash("Aucun fichier selectionne.", 'danger')
        return _retour_formulaire("Aucun fichier sélectionné.")

    contenu = fichier.read()
    ok, msg_erreur = _verifier_fichier_importable(contenu, fichier.filename)
    if not ok:
        flash(f"Import refuse : {msg_erreur}", 'danger')
        logging.warning(
            "Import IA : fichier refuse (nom=%r, raison=%s)",
            fichier.filename, msg_erreur,
        )
        return _retour_formulaire(msg_erreur)

    hash_md5 = hashlib.md5(contenu).hexdigest()
    doublon = get_document_par_hash_md5(hash_md5)
    if doublon:
        flash(
            f"Ce document est deja en base (id : {doublon['id_document']}). "
            "Import ignore pour eviter les doublons.",
            'warning'
        )
        return _retour_formulaire("Ce document est déjà en base. Aucun nouvel import effectué.")

    extension = _extension_normalisee(fichier.filename)
    id_document = f"DOC-{uuid.uuid4().hex[:10].upper()}"
    annee_probable = datetime.now().year
    if demande:
        demande['effet_possible'] = True
        demande['id_document'] = id_document
        session['import_demande_' + g.import_jeton] = demande
    chemin_absolu = _chemin_stockage_import(annee_probable, id_document, extension)

    racine_stockage = os.path.realpath(UPLOAD_DIR)
    cible_stockage = os.path.realpath(chemin_absolu)
    if not cible_stockage.startswith(racine_stockage + os.sep):
        logging.critical("Import IA : chemin de stockage hors du dossier autorise, refuse.")
        flash("Impossible d'enregistrer le fichier sur le disque.", 'danger')
        return _verification_import_analyse("Le stockage du fichier a échoué ; aucun fichier n'a été écrit.")
    if demande:
        demande['chemin_absolu'] = chemin_absolu
        session['import_demande_' + g.import_jeton] = demande
    try:
        with open(cible_stockage, 'wb') as fp:
            fp.write(contenu)
    except OSError as exc:
        logging.critical("Import IA : ecriture fichier impossible : %s", exc, exc_info=True)
        flash("Impossible d'enregistrer le fichier sur le disque.", 'danger')
        return _verification_import_analyse("Le stockage du fichier a échoué ; un fichier partiel peut subsister.")

    types_attendus_ia: list[str] | None = None
    try:
        from db.familles_types_documents import (  # noqa: PLC0415
            types_attendus_pour_origine,
        )
        types_attendus_ia = types_attendus_pour_origine(origine)
    except Exception:  # noqa: BLE001
        types_attendus_ia = None

    mode_extraction_pure = bool(type_document_selectionne)
    from services import lecture_ia
    lecture_eteinte = not lecture_ia.lecture_ia_active()

    cache_hit_payload: dict | None = None
    modele_pour_cache: str | None = None
    if mode_extraction_pure and not lecture_eteinte:
        try:
            from services.cache_ia import (  # noqa: PLC0415
                lire_cache, obtenir_modele_actif_pour_cache,
            )
            modele_pour_cache = obtenir_modele_actif_pour_cache()
            if modele_pour_cache:
                cache_hit_payload = lire_cache(
                    hash_md5, type_document_selectionne, modele_pour_cache,
                )
        except Exception as exc_cache:  # noqa: BLE001

            logging.info(
                "Cache IA : lookup ignore (%s)", exc_cache,
            )
            cache_hit_payload = None

    if cache_hit_payload is not None:

        flash(
            "Document deja analyse precedemment (resultat depuis cache "
            "local).",
            'info',
        )
        resultat_ia = {
            'statut': 'ok',
            'erreur': None,
            'donnees': cache_hit_payload.get('donnees') or {},
            'duree_ms': 0,
            'modele_utilise': cache_hit_payload.get('modele_utilise'),
            'pipeline_utilise': cache_hit_payload.get('pipeline_utilise')
            or 'multimodal_direct',
            'warnings': cache_hit_payload.get('warnings') or [],
            'extraction_pure': True,
            'type_document_selectionne': type_document_selectionne,
            'source': 'cache',
            'date_cache': cache_hit_payload.get('date_cache'),
        }
        pipeline_utilise = resultat_ia['pipeline_utilise']
        warnings_ia = resultat_ia['warnings']
        cascade_doute = False

        _cache_court_circuit = True
    else:
        _cache_court_circuit = False
    if lecture_eteinte:
        resultat_ia = {'statut': 'eteinte', 'erreur': None, 'donnees': {}}
        pipeline_utilise = 'multimodal_direct'
        warnings_ia = []
        _cache_court_circuit = True

    if not _cache_court_circuit:
        pipeline_utilise = 'multimodal_direct'
    cascade_markdown: str | None = None
    cascade_meta: dict | None = None
    if mode_extraction_pure and not _cache_court_circuit:
        try:
            from services.scan_detector import (  # noqa: PLC0415
                analyser_extractibilite_pdf,
            )
            scan_info = analyser_extractibilite_pdf(cible_stockage)
        except Exception as exc_scan:  # noqa: BLE001
            logging.info(
                "Import IA : detection scan impossible, fallback multimodal "
                "(%s)", exc_scan,
            )
            scan_info = {'est_scan_degrade': False, 'erreur': 'detection du scan impossible'}

        if scan_info.get('est_scan_degrade'):
            logging.info(
                "Import IA : scan degrade detecte (raison=%s), bascule "
                "cascade Nanonets -> Qianfan.",
                scan_info.get('raison'),
            )
            try:
                from services.ocr_cascade import (  # noqa: PLC0415
                    transcrire_pdf_via_nanonets,
                )
                cascade_meta = transcrire_pdf_via_nanonets(cible_stockage)
                if cascade_meta.get('statut') == 'ok':
                    cascade_markdown = cascade_meta.get('markdown') or ''
                    pipeline_utilise = 'ocr_cascade'
            except Exception as exc_cascade:  # noqa: BLE001
                logging.warning(
                    "Import IA : echec OCR cascade Nanonets (%s). Retombee "
                    "sur multimodal direct.",
                    exc_cascade,
                )
                cascade_meta = {
                    'statut': 'erreur',

                    'erreur': "echec cascade ; le detail est dans le journal",
                }

    if mode_extraction_pure and not _cache_court_circuit:

        try:
            from services.ia.gemma_import_client import (  # noqa: PLC0415
                analyser_document_extraction_pure,
                TIMEOUT_EXTRACTION_PURE_DEFAUT,
            )
            if cascade_markdown and pipeline_utilise == 'ocr_cascade':

                try:
                    from services.ia.gemma_import_client import (  # noqa: PLC0415
                        analyser_document_extraction_pure_texte,
                        TIMEOUT_EXTRACTION_TEXTE_DEFAUT,
                    )
                    resultat_pur = analyser_document_extraction_pure_texte(
                        cascade_markdown,
                        type_document_selectionne,
                        timeout=TIMEOUT_EXTRACTION_TEXTE_DEFAUT,
                    )
                except Exception as exc_texte:  # noqa: BLE001
                    logging.warning(
                        "Import IA : echec extraction texte-only (%s). "
                        "Retombee sur multimodal direct.",
                        exc_texte,
                    )
                    pipeline_utilise = 'multimodal_direct'
                    cascade_markdown = None
                    resultat_pur = analyser_document_extraction_pure(
                        cible_stockage,
                        type_document_selectionne,
                        timeout=TIMEOUT_EXTRACTION_PURE_DEFAUT,
                    )
            else:
                try:
                    resultat_pur = analyser_document_extraction_pure(
                        cible_stockage,
                        type_document_selectionne,
                        timeout=TIMEOUT_EXTRACTION_PURE_DEFAUT,
                    )
                except TypeError:

                    resultat_pur = analyser_document_extraction_pure(
                        cible_stockage, type_document_selectionne,
                    )

            donnees_compat = _aplatir_extraction_pure_pour_preview(
                resultat_pur.get('donnees') or {},
                type_document_selectionne,
            )
            resultat_ia = {
                'statut': resultat_pur.get('statut') or 'erreur',
                'erreur': resultat_pur.get('erreur'),
                'donnees': donnees_compat,
                'duree_ms': resultat_pur.get('duree_ms'),
                'runtime_utilise': resultat_pur.get('runtime_utilise'),
                'modele_utilise': resultat_pur.get('modele_utilise'),
                'extraction_pure': True,
                'type_document_selectionne': type_document_selectionne,
                'verdict_local': resultat_pur.get('verdict_local'),
                'details_validation': resultat_pur.get('details_validation'),
                'longueur_prompt': resultat_pur.get('longueur_prompt'),
                'timeout_depasse': resultat_pur.get('timeout_depasse'),

                'pipeline_utilise': pipeline_utilise,
                'ocr_cascade_meta': cascade_meta,

                'texte_natif': resultat_pur.get('texte_natif') or '',

                'done_reason': resultat_pur.get('done_reason'),
            }
        except Exception as exc:  # noqa: BLE001

            from services.ia.gemma_import_client import _texte_erreur_appel_ollama  # noqa: PLC0415
            logging.warning("Import IA : echec extraction pure", exc_info=True)
            resultat_ia = {
                'statut': 'erreur',
                'erreur': _texte_erreur_appel_ollama(exc, MESSAGE_ANALYSE_INTERNE_EXTRACTION),
                'donnees': {},
                'extraction_pure': True,
            }
    elif not mode_extraction_pure and not lecture_eteinte:
        try:
            from services.ia.gemma_import_client import analyser_document
            if types_attendus_ia:

                try:
                    resultat_ia = analyser_document(
                        cible_stockage,
                        types_attendus=types_attendus_ia,
                        famille_origine=origine,
                    )
                except TypeError:

                    resultat_ia = analyser_document(cible_stockage)
            else:
                resultat_ia = analyser_document(cible_stockage)
        except Exception as exc:  # noqa: BLE001

            from services.ia.gemma_import_client import _texte_erreur_appel_ollama  # noqa: PLC0415
            logging.warning("Import IA : echec analyse Gemma", exc_info=True)
            resultat_ia = {
                'statut': 'erreur',
                'erreur': _texte_erreur_appel_ollama(exc, MESSAGE_ANALYSE_INTERNE),
                'donnees': {},
            }

    cascade_doute = _cascade_a_echoue_extraction(resultat_ia)
    if cascade_doute:
        flash(
            "Document scanne peu lisible. L'IA n'a pas pu extraire les "
            "informations automatiquement. Merci de renseigner les champs "
            "manuellement ci-dessous.",
            'warning',
        )

    _statut_ia = (resultat_ia.get('statut') or '').lower()
    _erreur_ia_texte = (resultat_ia.get('erreur') or '').lower()
    _indicateurs_ollama_ko = (
        "n'est pas joignable",
        "ollama indisponible",
        "aucun modele local utilisable",
        "aucun modele gemma local",
        "n'est pas dispo dans ollama",
        "apres 3 tentatives",
        "module services.gemma_client indisponible",
    )

    lecture_indisponible = lecture_eteinte or bool(resultat_ia.get('timeout_depasse')) or (_statut_ia == 'erreur' and any(
        indicateur in _erreur_ia_texte
        for indicateur in _indicateurs_ollama_ko
    ))
    if lecture_indisponible and not lecture_eteinte:
        flash(
            "La lecture automatique n'est pas disponible. Votre fichier est gardé : "
            "remplissez les champs ci-dessous, puis enregistrez.",
            'warning',
        )
    if lecture_indisponible:
        resultat_ia['donnees'] = {}

    controles_complets = True
    if not _cache_court_circuit:
        warnings_ia = []
        garde_fous_erreur_technique = False
        try:
            from services.ia.gemma_import_client import (  # noqa: PLC0415
                appliquer_gardes_fous,
            )
            try:
                from database import get_biens as _get_biens_check  # noqa: PLC0415
                biens_actifs_check = _get_biens_check() or []
            except Exception:  # noqa: BLE001
                biens_actifs_check = []
            warnings_ia = appliquer_gardes_fous(
                resultat_ia.get('donnees') or {},
                fichier.filename,
                biens_actifs=biens_actifs_check,
            )
        except Exception as exc:  # noqa: BLE001

            from helpers import log_exception_visible
            log_exception_visible(
                "routes/documents.py:appliquer_gardes_fous (garde-fous anti-hallucination)",
                exc,
            )
            warnings_ia = []
            garde_fous_erreur_technique = True

            controles_complets = False
        resultat_ia['warnings'] = warnings_ia
        resultat_ia['garde_fous_erreur_technique'] = garde_fous_erreur_technique

    if resultat_ia.get('garde_fous_erreur_technique'):
        controles_complets = False

    ecarts_base: list[dict] = []
    a_un_ecart_bloquant = False
    identite_entite_source_label = ''
    try:
        from services.detection_ecarts import (  # noqa: PLC0415
            comparer_ia_vs_base,
            comporte_ecart_bloquant as _a_ecart_bloquant,
        )
        ecarts_base = comparer_ia_vs_base(
            resultat_ia.get('donnees') or {},
            origine, id_entite_source,
        )
        a_un_ecart_bloquant = _a_ecart_bloquant(ecarts_base)

        if ecarts_base and (origine or '').strip().lower() in {
            'locataire', 'bien', 'societe', 'artisan',
        }:
            try:
                from services.detection_ecarts import (  # noqa: PLC0415
                    _charger_entite_origine,
                )
                _ent = _charger_entite_origine(origine, id_entite_source)
                if _ent:
                    if origine.strip().lower() == 'locataire':
                        identite_entite_source_label = (
                            _ent.get('identite_complete')
                            or id_entite_source or ''
                        )
                    elif origine.strip().lower() == 'bien':
                        identite_entite_source_label = (
                            _ent.get('adresse_complete')
                            or id_entite_source or ''
                        )
                    elif origine.strip().lower() == 'societe':
                        identite_entite_source_label = (
                            _ent.get('nom_societe')
                            or id_entite_source or ''
                        )
                    else:
                        identite_entite_source_label = (
                            _ent.get('nom') or id_entite_source or ''
                        )
            except Exception as _exc_label:  # noqa: BLE001
                logging.info(
                    "Detection ecarts : libelle entite ignore (%s)",
                    _exc_label,
                )
                identite_entite_source_label = id_entite_source or ''

        if ecarts_base:
            for e in ecarts_base:
                warnings_ia.append({
                    'champ': e.get('champ_ia'),
                    'code': f"ecart_base_{(e.get('severite') or '').lower()}",
                    'message': e.get('message') or '',
                    'categorie': 'ecart_base',
                    'severite': e.get('severite') or '',
                    'valeur_ia': e.get('valeur_ia') or '',
                    'valeur_base': e.get('valeur_base') or '',
                    'champ_base': e.get('champ_base') or '',
                })
            resultat_ia['warnings'] = warnings_ia
    except Exception as exc_de:  # noqa: BLE001

        logging.error(
            "Detection ecarts IA vs base : echec de la couche de controle "
            "(auto-acceptation interdite pour cette analyse) : %s",
            exc_de, exc_info=True,
        )
        ecarts_base = []
        a_un_ecart_bloquant = False
        identite_entite_source_label = ''
        controles_complets = False

    try:
        from services.validations_metier import (  # noqa: PLC0415
            valider_donnees_extraction,
            comporte_alerte_bloquante as _a_alerte_bloquante,
        )

        texte_source_validation = resultat_ia.get('texte_natif') or ''

        donnees_analysees = resultat_ia.get('donnees') or {}
        donnees_brutes_schema = donnees_analysees.get('extraction_pure_raw')
        donnees_pour_validation = (
            donnees_brutes_schema
            if isinstance(donnees_brutes_schema, dict) and donnees_brutes_schema
            else {
                k: v for k, v in donnees_analysees.items()
                if k != 'extraction_pure_raw'
            }
        )
        alertes_metier = valider_donnees_extraction(
            donnees_pour_validation,
            type_document=type_document_selectionne,
            texte_source=texte_source_validation,
        )
        if alertes_metier:

            a_un_ecart_bloquant = (
                a_un_ecart_bloquant or _a_alerte_bloquante(alertes_metier)
            )
            ecarts_base = list(ecarts_base) + alertes_metier
            for a in alertes_metier:
                warnings_ia.append({
                    'champ': a.get('champ_ia'),
                    'code': f"validation_metier_{(a.get('severite') or '').lower()}",
                    'message': a.get('message') or '',
                    'categorie': 'validation_metier',
                    'severite': a.get('severite') or '',
                    'valeur_ia': a.get('valeur_ia') or '',
                    'valeur_base': '',
                    'champ_base': '',
                })
            resultat_ia['warnings'] = warnings_ia
    except Exception as exc_vm:  # noqa: BLE001

        logging.error(
            "Validations metier post-extraction : echec de la couche de "
            "controle (auto-acceptation interdite pour cette analyse) : %s",
            exc_vm, exc_info=True,
        )
        controles_complets = False

    mode_auto_actif_pour_type = False
    auto_motifs_libelles: list[str] = []
    if lecture_indisponible:
        warnings_ia, ecarts_base, a_un_ecart_bloquant, controles_complets = [], [], False, False
    if mode_extraction_pure and not _cache_court_circuit and not lecture_indisponible:
        try:
            from services.import_auto import (  # noqa: PLC0415
                decider_auto_acceptation, enregistrer_import_auto,
                completer_import_auto, supprimer_import_auto,
                construire_alertes_journal,
            )
            resultat_pour_decision = dict(resultat_ia)
            resultat_pour_decision['ecarts_base'] = ecarts_base
            resultat_pour_decision['warnings_ia'] = warnings_ia

            resultat_pour_decision['controles_complets'] = controles_complets
            auto_decision, auto_motifs = decider_auto_acceptation(
                resultat_pour_decision,
            )
        except Exception as exc_dec:  # noqa: BLE001
            logging.info(
                "Decision auto-acceptation : echec silencieux, repli sur "
                "'preparer' (%s)", exc_dec,
            )

            auto_decision, auto_motifs = 'preparer', ['erreur_decision']

        if auto_decision == 'auto':

            cible_auto = _cible_document_import_ia(
                {'origine': origine, 'id_entite_source': id_entite_source},
                id_bien_prefer,
            )
            if cible_auto.get('id_entite'):
                donnees_finales = resultat_ia.get('donnees') or {}

                annee_document_auto = None
                _annee_brute = donnees_finales.get('annee_document')
                if _annee_brute not in (None, ''):
                    try:
                        annee_document_auto = int(_annee_brute)
                    except (TypeError, ValueError):
                        annee_document_auto = None

                montant_cents_auto = None
                _montant_brut = donnees_finales.get('montant_euros')
                if _montant_brut not in (None, ''):
                    try:
                        from services.validations_metier import (  # noqa: PLC0415
                            to_float_tolerant,
                        )
                        _montant_euros_auto = to_float_tolerant(_montant_brut)
                        if _montant_euros_auto is not None:
                            montant_cents_auto = int(
                                round(_montant_euros_auto * 100)
                            )
                    except Exception:  # noqa: BLE001
                        montant_cents_auto = None

                payload_ecriture_auto = {
                    'chemin_absolu': chemin_absolu,
                    'id_document': id_document,
                    'extension': extension,
                    'nom_fichier_original': fichier.filename,
                    'hash_md5': hash_md5,
                    'origine': origine,
                    'id_entite_source': id_entite_source,
                    'donnees_ia': donnees_finales,
                }

                alertes_journal_auto = construire_alertes_journal(
                    ecarts_base, warnings_ia,
                )

                id_journal_auto = None
                try:
                    id_journal_auto = enregistrer_import_auto(
                        type_document=type_document_selectionne,
                        nom_fichier=fichier.filename,
                        donnees=donnees_finales,
                        alertes_mineures=alertes_journal_auto,
                        id_document_cree=id_document,
                    )
                except Exception as exc_journal_avant:  # noqa: BLE001
                    logging.critical(
                        "Auto-acceptation : trace journal impossible AVANT "
                        "ecriture — import automatique suspendu (aucun "
                        "document ecrit), repli sur la preview manuelle : %s",
                        exc_journal_avant, exc_info=True,
                    )
                    flash(
                        "Import automatique suspendu : la trace de journal "
                        "n'a pas pu être écrite. Aucun document n'a été "
                        "enregistré — vérifiez les champs et confirmez "
                        "manuellement ci-dessous.",
                        'warning',
                    )

                if id_journal_auto is not None:

                    ecriture_auto_reussie = False
                    id_document_cree_auto = None
                    try:
                        id_document_cree_auto = _executer_ecriture_document_import(
                            payload_ecriture_auto,
                            id_bien=id_bien_prefer,
                            id_locataire=id_locataire_prefer,
                            type_document=type_document_selectionne,
                            type_document_sous_type=(
                                donnees_finales.get('type_document_sous_type') or ''
                            ),
                            date_document=(donnees_finales.get('date_document') or ''),
                            annee_document=annee_document_auto,
                            montant_cents=montant_cents_auto,
                            numero_piece=(donnees_finales.get('numero_piece') or ''),
                            remote_addr=request.remote_addr,
                        )
                        if demande:
                            demande['chemin_absolu'] = payload_ecriture_auto['chemin_absolu']
                        ecriture_auto_reussie = True
                    except Exception as exc_auto:  # noqa: BLE001

                        logging.error(
                            "Auto-acceptation : echec de l'ecriture du "
                            "document (%s)",
                            exc_auto, exc_info=True,
                        )

                        document_auto_en_base = None
                        try:
                            document_auto_en_base = fetchone(
                                "SELECT 1 AS present FROM documents "
                                "WHERE id_document = ?",
                                (id_document,),
                            ) is not None
                        except Exception as exc_verif:  # noqa: BLE001

                            logging.critical(
                                "Auto-acceptation : impossible de verifier "
                                "si le document %s est en base apres "
                                "l'echec d'ecriture — trace journal "
                                "CONSERVEE par prudence : %s",
                                id_document, exc_verif, exc_info=True,
                            )

                        if document_auto_en_base is False:

                            try:
                                supprimer_import_auto(id_journal_auto)
                            except Exception as exc_compensation:  # noqa: BLE001
                                logging.critical(
                                    "Auto-acceptation : compensation de la trace "
                                    "journal impossible (id=%s) — une entrée de "
                                    "journal SANS document peut subsister (bénin "
                                    "par construction, mais à vérifier dans le "
                                    "journal des imports automatiques) : %s",
                                    id_journal_auto, exc_compensation,
                                    exc_info=True,
                                )
                            flash(
                                "L'analyse automatique a abouti mais "
                                "l'enregistrement a échoué : aucun document n'a "
                                "été créé. Vérifiez les champs et confirmez "
                                "manuellement ci-dessous.",
                                'warning',
                            )

                            chemin_absolu = (
                                payload_ecriture_auto.get('chemin_absolu')
                                or chemin_absolu
                            )
                        else:

                            logging.critical(
                                "Auto-acceptation : document %s EN BASE mais "
                                "une etape post-commit (liaisons N-N / "
                                "synchronisation) a echoue — trace journal "
                                "conservee et completee, liaisons a "
                                "verifier : %s",
                                id_document, exc_auto, exc_info=True,
                            )
                            try:
                                completer_import_auto(
                                    id_journal_auto, id_document,
                                )
                            except Exception as exc_completion:  # noqa: BLE001

                                logging.critical(
                                    "Auto-acceptation : completion de la "
                                    "trace journal impossible (id=%s) apres "
                                    "l'echec post-commit — la trace "
                                    "d'intention Phase A reste en place : %s",
                                    id_journal_auto, exc_completion,
                                    exc_info=True,
                                )
                            flash(
                                "L’enregistrement automatique est à vérifier ; "
                                "certaines liaisons ou étapes ont pu "
                                "échouer — vérifiez le document "
                                f"{id_document} et le journal des imports "
                                "automatiques.",
                                'warning',
                            )
                            if demande:
                                demande['chemin_absolu'] = payload_ecriture_auto['chemin_absolu']
                            return _verification_import_analyse(
                                "L'enregistrement automatique ou ses liaisons restent à vérifier.")

                    if ecriture_auto_reussie:

                        try:
                            trace_confirmee = completer_import_auto(
                                id_journal_auto, id_document_cree_auto,
                            )
                            if not trace_confirmee:
                                raise RuntimeError(
                                    "ligne de journal introuvable "
                                    f"(id={id_journal_auto})"
                                )
                        except Exception as exc_journal_apres:  # noqa: BLE001
                            logging.critical(
                                "Auto-acceptation : document %s ENREGISTRE "
                                "mais la confirmation de la trace journal a "
                                "echoue (id journal=%s) — import valide, "
                                "trace a verifier : %s",
                                id_document_cree_auto, id_journal_auto,
                                exc_journal_apres, exc_info=True,
                            )
                            flash(
                                "Attention : la mise à jour de la trace de "
                                "journal a échoué — vérifiez le document "
                                f"{id_document_cree_auto} dans le journal "
                                "des imports automatiques.",
                                'warning',
                            )
                            if est_carte_interne():
                                return _verification_import_analyse(
                                    "Le document a été écrit mais la confirmation du journal a échoué.")

                        try:
                            lien_document_auto = url_for(
                                'documents.documents_modifier',
                                id_document=id_document_cree_auto,
                            )
                            lien_journal_auto = url_for(
                                'parametres.parametres_import_auto',
                            )
                            flash(
                                Markup(
                                    "Document importé et enregistré automatiquement : "
                                    '<a href="{url_doc}" class="alert-link">{id_doc}</a>'
                                    " — mode automatique actif pour ce type de document. "
                                    '<a href="{url_journal}" class="alert-link">'
                                    "Voir le journal des imports automatiques</a>."
                                ).format(
                                    url_doc=lien_document_auto,
                                    id_doc=id_document_cree_auto,
                                    url_journal=lien_journal_auto,
                                ),
                                'success',
                            )
                        except Exception:  # noqa: BLE001

                            flash(
                                "Document importé et enregistré automatiquement "
                                f"(id : {id_document_cree_auto}) — mode automatique "
                                "actif pour ce type de document. Vérifiez-le dans le "
                                "journal des imports automatiques.",
                                'success',
                            )

                        _ecrire_cache_ia_succes(
                            resultat_ia, hash_md5, type_document_selectionne,
                            modele_pour_cache, pipeline_utilise,
                        )

                        return _retour_apres_import(origine, id_entite_source, id_bien_prefer)

        if auto_decision == 'preparer':
            try:
                from services.import_auto import (  # noqa: PLC0415
                    lire_mode_import as _lire_mode_import_f2a,
                    libelles_motifs_auto as _libelles_motifs_auto_f2a,
                    MODE_AUTO as _MODE_AUTO_F2A,
                    MOTIF_MODE_NON_AUTO as _MOTIF_MODE_NON_AUTO_F2A,
                )
                if _lire_mode_import_f2a(
                    type_document_selectionne,
                ) == _MODE_AUTO_F2A:
                    mode_auto_actif_pour_type = True
                    auto_motifs_libelles = _libelles_motifs_auto_f2a([
                        m for m in (auto_motifs or [])
                        if m != _MOTIF_MODE_NON_AUTO_F2A
                    ])
            except Exception as exc_motifs:  # noqa: BLE001
                logging.warning(
                    "Bandeau motifs de non-auto : construction impossible "
                    "(%s) — la preview reste affichee sans le bandeau.",
                    exc_motifs, exc_info=True,
                )
                mode_auto_actif_pour_type = False
                auto_motifs_libelles = []

    if mode_extraction_pure and not _cache_court_circuit and not lecture_indisponible:
        _ecrire_cache_ia_succes(
            resultat_ia, hash_md5, type_document_selectionne,
            modele_pour_cache, pipeline_utilise,
        )

    scores_confiance_preview = None
    if mode_extraction_pure and not lecture_indisponible:
        try:
            from services.score_confiance import (  # noqa: PLC0415
                preparer_payload_preview,
            )
            resultat_pour_scores = dict(resultat_ia)
            resultat_pour_scores['ecarts_base'] = ecarts_base
            resultat_pour_scores['warnings_ia'] = warnings_ia

            _donnees_pour_scores = resultat_pour_scores.get('donnees')
            correspondance_champs_bruts = (
                _donnees_pour_scores.get('_correspondance_champs_bruts')
                if isinstance(_donnees_pour_scores, dict) else None
            )
            scores_confiance_preview = preparer_payload_preview(
                resultat_pour_scores,
                correspondance_champs_bruts=correspondance_champs_bruts,
            )
        except Exception as exc_scores:  # noqa: BLE001
            logging.warning(
                "Score de confiance : calcul preview impossible (%s) — "
                "badge absent, protections existantes intactes.",
                exc_scores,
            )
            scores_confiance_preview = None

    id_session = uuid.uuid4().hex
    payload = _session_import_payload(
        id_session=id_session,
        id_document=id_document,
        chemin_absolu=chemin_absolu,
        nom_fichier_original=fichier.filename,
        hash_md5=hash_md5,
        extension=extension,
        taille_octets=len(contenu),
        donnees_ia=resultat_ia.get('donnees') or {},
        statut_ia=resultat_ia.get('statut') or 'erreur',
        erreur_ia=resultat_ia.get('erreur'),
        id_bien_prefer=id_bien_prefer,
        id_locataire_prefer=id_locataire_prefer,

        type_document_prefer=((type_document_selectionne or type_document_prefer)
                              if lecture_eteinte or lecture_indisponible else type_document_prefer),
        origine=origine,
        id_entite_source=id_entite_source,
        warnings_ia=warnings_ia,
        pipeline_utilise=(resultat_ia.get('pipeline_utilise')
                          or pipeline_utilise or 'multimodal_direct'),
        cascade_doute=cascade_doute,
        ecarts_base=ecarts_base,
        comporte_ecart_bloquant=a_un_ecart_bloquant,
        identite_entite_source=identite_entite_source_label,
        garde_fous_erreur_technique=resultat_ia.get('garde_fous_erreur_technique', False),
        mode_auto_actif_pour_type=mode_auto_actif_pour_type,
        auto_motifs_libelles=auto_motifs_libelles,
        scores_confiance=scores_confiance_preview,
    )
    payload['lecture_indisponible'] = lecture_indisponible
    payload['lecture_eteinte'] = lecture_eteinte

    _creer_en_session('import_ia_', id_session, payload, _BROUILLONS_GARDES)

    return redirect(nav_url(
        'documents.documents_importer_preview',
        nav_conserver_retour=True,
        id_session=id_session,
    ))

@bp.route('/documents/importer/preview/<id_session>', methods=['GET'])
def documents_importer_preview(id_session, etat_saisie='propre'):
    """Documentation retirée de la version publique."""
    payload = session.get('import_ia_' + id_session)
    if not payload:
        flash("Session d'import expiree ou invalide. Recommencez.", 'danger')
        return redirect(nav_url(
            'documents.documents_importer_formulaire', nav_conserver_retour=True))

    from database import get_biens as _get_biens
    from database import get_locataires as _get_locataires

    biens = _get_biens() or []
    locataires = _get_locataires() or []
    locataires_du_bien = _locataires_pour_bien(payload.get('id_bien_prefer'))
    try:
        fiche_contexte = _contexte_import(payload.get('origine') or '',
                                          payload.get('id_entite_source') or '')
    except ValueError as exc:
        abort(400, message_pour_utilisateur(exc))
    fiche_contexte['titre'] = 'Vérifier et valider le document'
    saisie = payload.get('saisie_finale') or {}
    biens = _avec_biens(biens, saisie.get('id_bien'), payload.get('id_bien_prefer'))
    types_document, type_document_choisi = _choix_type_document(
        saisie['type_document'] if 'type_document' in saisie
        else (payload.get('donnees_ia') or {}).get('type_document'))

    return render_template(
        'documents_import_preview.html',
        types_document=types_document, type_document_choisi=type_document_choisi,
        bien_facultatif=_bien_facultatif(payload.get('origine'), payload.get('id_entite_source')),
        fiche_mode='edition', fiche_contexte=fiche_contexte,
        etat_saisie=etat_saisie,
        payload=payload,
        biens=biens,
        locataires=locataires,
        locataires_du_bien=locataires_du_bien,
        id_session=id_session,
    )

@bp.route('/documents/importer/preview/<id_session>/fichier', methods=['GET'])
def documents_importer_preview_fichier(id_session):
    """Documentation retirée de la version publique."""
    payload = session.get('import_ia_' + id_session)
    if not payload:
        abort(404)
    chemin = payload.get('chemin_absolu') or ''
    if not _chemin_est_autorise(chemin):
        abort(403)
    chemin_resolu = os.path.realpath(os.path.abspath(chemin))
    if not os.path.isfile(chemin_resolu):
        abort(404)
    mimetype = _mimetype_depuis_nom(payload.get('nom_fichier_original') or chemin_resolu)
    return send_file(
        chemin_resolu,
        mimetype=mimetype,
        as_attachment=False,
        download_name=payload.get('nom_fichier_original') or os.path.basename(chemin_resolu),
    )

def _cible_document_import_ia(payload, id_bien):
    """Documentation retirée de la version publique."""
    origine = (payload.get('origine') or '').strip().lower()
    id_entite_source = (payload.get('id_entite_source') or '').strip()
    cible = {
        'type_entite': 'bien',
        'id_entite': id_bien,
        'biens_lies': [(id_bien, 'direct')] if id_bien else [],
    }
    if _bien_facultatif(origine, id_entite_source):
        cible['type_entite'] = origine
        cible['id_entite'] = id_entite_source
    return cible

def _executer_ecriture_document_import(
    payload: dict,
    id_bien: str,
    id_locataire: str,
    type_document: str,
    type_document_sous_type: str,
    date_document: str,
    annee_document,
    montant_cents,
    numero_piece: str,
    remote_addr: str | None = None,
) -> str:
    """Documentation retirée de la version publique."""

    hash_md5_paye = (payload.get('hash_md5') or '').strip()
    if hash_md5_paye:
        doublon_ecriture = get_document_par_hash_md5(hash_md5_paye)
        if doublon_ecriture:
            raise RefusMetier(
                "Ce document est deja en base "
                f"(id : {doublon_ecriture['id_document']}). "
                "Import ignore pour eviter les doublons."
            )

    chemin_absolu = payload['chemin_absolu']
    if annee_document and str(annee_document) not in os.path.basename(
            os.path.dirname(chemin_absolu) or ''):
        try:
            nouveau_chemin = _chemin_stockage_import(
                annee_document, payload['id_document'], payload['extension']
            )

            racine_stockage = os.path.realpath(UPLOAD_DIR)
            source_deplacement = os.path.realpath(chemin_absolu)
            if not source_deplacement.startswith(racine_stockage + os.sep):
                raise OSError("chemin source hors du dossier autorise")
            destination_deplacement = os.path.realpath(nouveau_chemin)
            if not destination_deplacement.startswith(racine_stockage + os.sep):
                raise OSError("chemin de destination hors du dossier autorise")
            if os.path.exists(source_deplacement) and nouveau_chemin != chemin_absolu:
                os.replace(source_deplacement, destination_deplacement)
                chemin_absolu = nouveau_chemin

                payload['chemin_absolu'] = chemin_absolu
        except OSError as exc:
            logging.warning("Import IA : deplacement fichier impossible : %s", exc)

    cible_document = _cible_document_import_ia(payload, id_bien)
    ajouter_document_enrichi(
        id_document=payload['id_document'],
        type_entite=cible_document['type_entite'],
        id_entite=cible_document['id_entite'],
        type_document=type_document,
        type_document_sous_type=type_document_sous_type,
        nom_fichier=payload['nom_fichier_original'],
        nom_affiche=payload['nom_fichier_original'],
        date_emission=date_document or '',
        chemin_fichier_absolu=chemin_absolu,
        hash_md5=payload['hash_md5'],
        niveau_exploitation='A',
        annee_document=annee_document,
        montant_cents=montant_cents,
        numero_piece=numero_piece,
        biens_lies=cible_document['biens_lies'],
        locataires_lies=[id_locataire] if id_locataire else None,
    )

    from routes.documents import indexer_texte_pdf
    indexer_texte_pdf(payload['id_document'], chemin_absolu, absolu=True)
    from services import lecture_ia
    enregistrer_action(
        'creation', 'document', payload['id_document'],
        f"{'Import IA Gemma' if lecture_ia.lecture_ia_active() else 'Import de document'} — type={type_document}, bien={id_bien}",
        ip_source=remote_addr,
    )

    try:

        id_societe_final = ''
        try:
            from database import get_bien as _get_bien_h  # noqa: PLC0415
            bien_row = _get_bien_h(id_bien) if id_bien else None
            if bien_row:
                try:
                    id_societe_final = (bien_row['id_societe'] or '').strip()
                except (KeyError, IndexError, TypeError):
                    id_societe_final = str(
                        getattr(bien_row, 'id_societe', '') or ''
                    ).strip()
        except Exception:  # noqa: BLE001
            id_societe_final = ''

        _capturer_corrections_gemma_import(
            payload=payload,
            id_document=payload['id_document'],
            valeurs_finales={
                'type_document': type_document,
                'id_societe': id_societe_final,
                'id_bien': id_bien,
            },
        )
    except Exception as _exc_capture:  # noqa: BLE001
        logging.info(
            "Hook capture correction Gemma import : %s", _exc_capture
        )

    return payload['id_document']

@bp.route('/documents/importer/sauvegarder', methods=['POST'])
def documents_importer_sauvegarder():
    """Documentation retirée de la version publique."""
    id_session = (request.form.get('id_session') or '').strip()
    if not id_session:
        flash("Session d'import manquante.", 'danger')
        return redirect(nav_url(
            'documents.documents_importer_formulaire', nav_conserver_retour=True))

    payload = session.get('import_ia_' + id_session)
    if not payload:
        flash("Session d'import expiree ou invalide. Recommencez.", 'danger')
        return redirect(nav_url(
            'documents.documents_importer_formulaire', nav_conserver_retour=True))

    f = request.form
    action = url_for('documents.documents_importer_sauvegarder')
    cle = 'import-sauvegarde-' + id_session

    def a_verifier():
        payload['issue_a_verifier'] = True
        session['import_ia_' + id_session] = payload
        message = "L'enregistrement ou ses liaisons restent à vérifier. Ne renvoyez pas cette validation."
        if est_carte_interne():
            return verification_carte_interne(cle, action, message,
                url_for('documents.documents_liste'))
        flash(message, 'warning')
        return redirect(nav_url(
            'documents.documents_importer_preview',
            nav_conserver_retour=True,
            id_session=id_session,
        ))

    if payload.get('issue_a_verifier'):
        return a_verifier()
    payload['saisie_finale'] = {nom: f.get(nom, '') for nom in (
        'type_document', 'type_document_sous_type', 'date_document',
        'annee_document', 'montant_euros', 'numero_piece', 'id_bien', 'id_locataire')}
    session['import_ia_' + id_session] = payload

    def refuser(message):
        if est_carte_interne():
            return refus_carte_interne(cle, action, message)
        flash(message, 'danger')
        return documents_importer_preview(id_session, etat_saisie='refus')

    if payload.get('comporte_ecart_bloquant'):
        confirme = (f.get('confirme_ecarts_bloquants') or '').strip()
        if confirme not in ('1', 'true', 'on', 'yes'):
            identite_label = (
                payload.get('identite_entite_source')
                or payload.get('id_entite_source')
                or 'cette entite'
            )
            flash(
                "Sauvegarde refusee : des ecarts bloquants ont ete detectes "
                f"avec {identite_label}. Cochez la case d'acquittement avant "
                "d'enregistrer.",
                'danger',
            )
            return documents_importer_preview(id_session, etat_saisie='confirmation')

    type_document = (f.get('type_document') or '').strip() or 'autre'
    type_document_sous_type = (f.get('type_document_sous_type') or '').strip()
    date_document = (f.get('date_document') or '').strip()
    annee_document_raw = (f.get('annee_document') or '').strip()
    montant_euros_raw = (f.get('montant_euros') or '').strip()
    numero_piece = (f.get('numero_piece') or '').strip()
    id_bien = (f.get('id_bien') or '').strip()
    id_locataire = (f.get('id_locataire') or '').strip()

    if not id_bien and not _bien_facultatif(payload.get('origine'), payload.get('id_entite_source')):
        flash("Veuillez choisir un bien concerne.", 'danger')
        return refuser("Veuillez choisir un bien concerné.")
    if not id_bien and id_locataire:
        return refuser("Choisissez aussi le bien du locataire, ou laissez le locataire vide.")

    try:
        _contexte_import(payload.get('origine') or '', payload.get('id_entite_source') or '',
                          id_bien, id_locataire)
    except ValueError as exc:
        return refuser(message_pour_utilisateur(exc))

    annee_document = None
    if annee_document_raw:
        try:
            annee_document = int(annee_document_raw)
        except ValueError:

            return refuser(f"Année illisible : « {annee_document_raw[:40]} » n'est pas une année ; "
                           "saisissez l'année en chiffres, ou laissez le champ vide.")

    if annee_document is None and len(date_document) == 10 and date_document[:4].isdigit():
        annee_document = safe_int(date_document[:4], None)

    montant_cents = None
    if montant_euros_raw:

        from helpers import PLAFOND_MONTANT_CENTIMES  # noqa: PLC0415
        from services.validations_metier import (  # noqa: PLC0415
            to_float_tolerant,
        )
        montant_euros = to_float_tolerant(montant_euros_raw)
        if montant_euros is not None:
            try:
                montant_cents = int(round(montant_euros * 100))
            except (OverflowError, ValueError):
                montant_cents = None
        if montant_cents is None or abs(montant_cents) > PLAFOND_MONTANT_CENTIMES:
            from helpers import avec_raison
            return refuser(avec_raison(f"Montant illisible : « {montant_euros_raw[:40]} » n'est pas un montant en euros ; "
                           "saisissez par exemple 123,45, ou laissez le champ vide.", montant_euros_raw))

    confirmation_nouvelle = False
    try:
        from services.validations_metier import (  # noqa: PLC0415
            valider_donnees_extraction as _valider_valeurs_finales,
        )
        alertes_finales = _valider_valeurs_finales(
            {
                'date_document': date_document,
                'montant_euros': montant_euros_raw,
                'annee_document': annee_document_raw,
            },
            type_document=type_document,
        )
        valeurs_bloquantes_connues = {
            str(e.get('valeur_ia') or '')
            for e in (payload.get('ecarts_base') or [])
            if isinstance(e, dict)
            and (e.get('severite') or '').lower() == 'bloquant'
        }
        nouvelles_bloquantes = [
            a for a in alertes_finales
            if (a.get('severite') or '').lower() == 'bloquant'
            and str(a.get('valeur_ia') or '') not in valeurs_bloquantes_connues
        ]
        if nouvelles_bloquantes:
            ecarts_payload = list(payload.get('ecarts_base') or [])
            cles_presentes = {
                (e.get('champ_ia'), e.get('message'), e.get('valeur_ia'))
                for e in ecarts_payload if isinstance(e, dict)
            }
            for a in nouvelles_bloquantes:
                cle_alerte = (
                    a.get('champ_ia'), a.get('message'), a.get('valeur_ia'),
                )
                if cle_alerte not in cles_presentes:
                    ecarts_payload.append(a)
                    cles_presentes.add(cle_alerte)
            payload['ecarts_base'] = ecarts_payload
            payload['comporte_ecart_bloquant'] = True
            session['import_ia_' + id_session] = payload
            flash(
                "Sauvegarde refusée : les valeurs saisies comportent une "
                "anomalie bloquante (voir le bandeau d'alertes). Corrigez "
                "les champs, ou cochez la case d'acquittement pour "
                "enregistrer malgré tout.",
                'danger',
            )
            confirmation_nouvelle = True
    except Exception as exc_revalidation:  # noqa: BLE001
        logging.error(
            "Re-validation des valeurs finales du formulaire impossible — "
            "la confirmation manuelle reste permise (un humain est dans la "
            "boucle) : %s", exc_revalidation, exc_info=True,
        )

    if confirmation_nouvelle:
        return documents_importer_preview(id_session, etat_saisie='confirmation')

    try:
        id_document_cree = _executer_ecriture_document_import(
            payload,
            id_bien=id_bien,
            id_locataire=id_locataire,
            type_document=type_document,
            type_document_sous_type=type_document_sous_type,
            date_document=date_document,
            annee_document=annee_document,
            montant_cents=montant_cents,
            numero_piece=numero_piece,
            remote_addr=request.remote_addr,
        )
        flash(
            f"Document importe avec succes (id : {id_document_cree}).",
            'success'
        )
    except ValueError as exc:

        session['import_ia_' + id_session] = payload
        flash(message_pour_utilisateur(exc), 'danger')
        return a_verifier()
    except sqlite3.IntegrityError as exc:
        session['import_ia_' + id_session] = payload
        flash_db_error(exc, "ce document")
        return a_verifier()
    except Exception as exc:  # noqa: BLE001
        session['import_ia_' + id_session] = payload
        logging.critical("Import IA : insertion impossible : %s", exc, exc_info=True)
        flash("Une erreur inattendue s'est produite lors de l'enregistrement.", 'danger')
        return a_verifier()

    session.pop('import_ia_' + id_session, None)
    return _retour_apres_import(payload.get('origine'), payload.get('id_entite_source'), id_bien)
