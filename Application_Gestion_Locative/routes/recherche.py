"""Documentation retirée de la version publique."""
from __future__ import annotations

from flask import Blueprint, render_template, request, abort, url_for

from db.recherche import (
    rechercher_documents,
    lister_types_documents_indexes,
    lister_annees_documents_indexes,
    compter_documents_indexes,
)
from database import get_biens, get_bien
from helpers import safe_int

bp = Blueprint('recherche_documents', __name__)

@bp.route('/recherche/documents')
def recherche_documents():
    """Documentation retirée de la version publique."""
    requete       = (request.args.get('q') or '').strip()
    type_document = (request.args.get('type_document') or '').strip()
    annee_raw     = (request.args.get('annee') or '').strip()
    id_bien       = (request.args.get('id_bien') or '').strip()
    page          = safe_int(request.args.get('page'), 1) or 1
    bien_contexte = get_bien(id_bien) if id_bien else None
    if id_bien and not bien_contexte:
        abort(404)

    afficher_archives = request.args.get('archives') in ('1', 'oui', 'true')

    annee_document = None
    if annee_raw:
        try:
            annee_document = int(annee_raw)
        except (TypeError, ValueError):
            annee_document = None

    if requete:
        recherche = rechercher_documents(
            requete=requete,
            type_document=type_document or None,
            annee_document=annee_document,
            id_bien=id_bien or None,
            page=page,
            par_page=20,
            inclure_archives=afficher_archives,
        )
    else:
        recherche = {
            'requete_saisie': '',
            'requete_fts': None,
            'resultats': [],
            'total': 0,
            'page': 1,
            'par_page': 20,
            'pages_total': 0,
            'filtres_appliques': {
                'type_document': type_document,
                'annee_document': annee_document,
                'id_bien': id_bien,
                'inclure_archives': afficher_archives,
            },
        }

    biens_disponibles = get_biens()
    if bien_contexte and not any(b['id_bien'] == id_bien for b in biens_disponibles):
        biens_disponibles.insert(0, bien_contexte)
    return render_template(
        'recherche_documents.html',
        recherche=recherche,
        types_disponibles=lister_types_documents_indexes(),
        annees_disponibles=lister_annees_documents_indexes(),
        biens_disponibles=biens_disponibles,
        stats_indexation=compter_documents_indexes(),
        type_document_actif=type_document,
        annee_actif=annee_document,
        id_bien_actif=id_bien,
        afficher_archives=afficher_archives,
        fiche_mode='lecture', fiche_etat_saisie='propre',
        fiche_contexte={'chemin': ['Documents', 'Recherche'],
                         'titre': 'Recherche documentaire' + (' — ' + (bien_contexte.get('adresse_complete') or '') + ' · ' + id_bien if bien_contexte else ' — tous les biens'),
                         'retour_url': url_for('documents.documents_liste', type='bien', entite=id_bien) if bien_contexte else url_for('documents.documents_liste'),
                         'retour_libelle': 'Documents'},
    )
