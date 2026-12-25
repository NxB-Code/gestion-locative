"""Documentation retirée de la version publique."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from db import comptes_miroir as cm
from db.core import get_db_context
from services import comptes_miroir as sc
from services import import_balance as ib
from services.refus_metier import message_pour_utilisateur

bp = Blueprint('comptes_miroir', __name__, url_prefix='/comptabilite')

GESTES = ('ajouter', 'retirer')
CHAMPS_FORMULAIRE = ('id_societe_a', 'compte_a', 'compte_aux_a', 'id_societe_b', 'compte_b', 'compte_aux_b')
LIBELLES_NATURE = {'cloture': 'clôture', 'ouverture': 'ouverture'}

def _rendre(erreur=None, status=200, champs=None):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        donnees = cm.tableau(conn, request.values.getlist('arrete'))
        entites_listees = cm.societes(conn)
    return render_template('comptes_miroir.html', erreur=erreur, champs=champs or {c: '' for c in CHAMPS_FORMULAIRE},
                           entites_listees=entites_listees, euros=ib.euros, date_fr=ib.date_fr, statuts=sc.STATUTS,
                           libelles_nature=LIBELLES_NATURE, mentions_etat=sc.MENTIONS_ETAT,
                           mention_affectation=sc.MENTION_AFFECTATION, **donnees), status

@bp.route('/comptes-entre-entites', methods=['GET'])
def ecran():
    return _rendre()

@bp.route('/comptes-entre-entites/reglage', methods=['POST'])
def reglage():
    geste = (request.form.get('geste') or '').strip()
    if geste not in GESTES:
        abort(400)
    champs = {c: (request.form.get(c) or '').strip() for c in CHAMPS_FORMULAIRE}
    avertissements = []
    try:
        with get_db_context(commit=True) as conn:
            if geste == 'ajouter':
                identifiant = cm.ajouter_reglage(conn, *(champs[c] for c in CHAMPS_FORMULAIRE))
                avertissements = cm.avertissements_reglage(conn, identifiant)
            else:
                cm.retirer_reglage(conn, request.form.get('id_reglage'), request.form.get('motif') or '')
    except sc.ReglageInvalide as refus:
        return _rendre(message_pour_utilisateur(refus), 422, champs if geste == 'ajouter' else None)
    flash('Correspondance ajoutée.' if geste == 'ajouter' else 'Correspondance retirée : sa trace reste en base.', 'success')
    for avertissement in avertissements:
        flash(avertissement, 'warning')
    return redirect(url_for('comptes_miroir.ecran', arrete=request.form.getlist('arrete')))
