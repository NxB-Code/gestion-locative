"""Documentation retirée de la version publique."""
import re

from flask import request, redirect, url_for, flash
from routes.locatif._vues_contextuelles import render_operations

from database import get_indices_ilc_ilat, fetchall
from services.refus_metier import message_pour_utilisateur
from . import bp

def _revisions_utilisant_indice(type_indice, trimestre, annee):
    """Documentation retirée de la version publique."""
    trim = str(trimestre or '').strip().upper()
    if trim and not trim.startswith('T'):
        trim = f"T{trim}"
    cle_trim = f"{trim}-{annee}"
    rows = fetchall(
        """
        SELECT hr.id_revision, hr.id_locataire, hr.date_revision,
               l.identite_complete AS identite
        FROM historique_revisions hr
        LEFT JOIN locataires l ON hr.id_locataire = l.id_locataire
        WHERE UPPER(COALESCE(hr.indice,'')) = ?
          AND (hr.trimestre_ref = ? OR hr.trimestre_nouveau = ?)
        ORDER BY hr.date_revision DESC
        """,
        (str(type_indice or '').upper(), cle_trim, cle_trim),
    )
    return [dict(r) for r in rows] if rows else []

MOTIF_SAISIE_FERMEE = ("La saisie libre des indices des loyers commerciaux est fermée : un indice se saisit avec sa "
                       "date de publication et son lien INSEE (série vérifiée).")

def _page_des_indices(serie, **plus):
    """Documentation retirée de la version publique."""
    from db import indexation_commerciale as ic
    return render_operations('indices_commerciaux.html', indices=get_indices_ilc_ilat(), serie=serie,
                             indices_possibles=ic.INDICES, sources=ic.SOURCES_SERIES, noms=ic.NOMS_INDICES,
                             indice_affiche=ic.indice_affiche, trimestres=ic.TRIMESTRES, **plus)

@bp.route('/indices-commerciaux')
def indices_commerciaux_liste():
    """Documentation retirée de la version publique."""
    from db import indexation_commerciale as ic
    from db.core import get_db_context
    with get_db_context() as conn:
        serie = ic.lire_serie(conn)
        corrige = _apres_correction(conn, request.args.get('corrige', ''))
    return _page_des_indices(serie, apres_correction=corrige)

def _apres_correction(conn, cle):
    """Documentation retirée de la version publique."""
    from db import revision_irl
    from db.indexation_commerciale_application import locataires_touches_par_l_indice
    trouve = re.fullmatch(r'(ILC|ILAT|ICC)-(T[1-4])-(\d{4})', cle)
    if not trouve:
        return None
    a_refaire, base = locataires_touches_par_l_indice(conn, trouve[1], trouve[2], int(trouve[3]),
                                                      revision_irl.aujourdhui())
    return {'cle': cle, 'a_refaire': a_refaire, 'base': base}

@bp.route('/indices-commerciaux/corriger', methods=['POST'])
def indice_commercial_corriger():
    """Documentation retirée de la version publique."""
    from db import indexation_commerciale as ic
    from db import revision_irl
    from db.core import get_db_context
    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            cle = ic.corriger_indice_verifie(conn, request.form, request.remote_addr, revision_irl.aujourdhui())
        flash(f'Indice {cle} corrigé. Aucun loyer n\'a été modifié.', 'success')
        return redirect(url_for('locatif.indices_commerciaux_liste', corrige=cle))
    except ic.IndiceRefuse as exc:
        with get_db_context() as conn:
            serie = ic.lire_serie(conn)
        return _page_des_indices(serie, saisie_correction=request.form,
                                 erreur_correction=message_pour_utilisateur(exc), carte_etat_saisie='refus')

@bp.route('/indices-commerciaux/verifie', methods=['POST'])
def indice_commercial_verifie():
    """Documentation retirée de la version publique."""
    from db import indexation_commerciale as ic
    from db import revision_irl
    from db.core import get_db_context
    try:
        with get_db_context(commit=True) as conn:
            cle = ic.enregistrer_indice_verifie(conn, request.form, request.remote_addr, revision_irl.aujourdhui())
        flash(f'Indice {cle} vérifié enregistré. Rechargez les aperçus avant toute décision.', 'success')
        return redirect(url_for('locatif.indices_commerciaux_liste'))
    except ic.IndiceRefuse as exc:

        with get_db_context() as conn:
            serie = ic.lire_serie(conn)
        return _page_des_indices(serie, saisie_indice=request.form,
                                 erreur_indice=message_pour_utilisateur(exc),
                                 carte_etat_saisie='refus')

@bp.route('/indices-commerciaux/ajouter', methods=['POST'])
def indice_commercial_ajouter():
    """Documentation retirée de la version publique."""
    from db import indexation_commerciale as ic
    from db.core import get_db_context
    flash(MOTIF_SAISIE_FERMEE, 'danger')
    if request.args.get('carte_interne') == '1' or request.form.get('carte_interne') == '1':
        with get_db_context() as conn:
            serie = ic.lire_serie(conn)
        return _page_des_indices(serie, carte_etat_saisie='refus')
    return redirect(url_for('locatif.indices_commerciaux_liste'))

@bp.route('/indices-commerciaux/<int:id_indice>/supprimer', methods=['POST'])
def indice_commercial_supprimer(id_indice):
    """Documentation retirée de la version publique."""
    flash("Suppression fermée : l'ancienne saisie des indices des loyers commerciaux est conservée en lecture "
          "seule.", 'danger')
    return redirect(url_for('locatif.indices_commerciaux_liste'))
