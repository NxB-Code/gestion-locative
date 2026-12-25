"""Documentation retirée de la version publique."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort

from db import emprunts as db_emprunts
from db.core import fetchall
from db.emprunts import RefusEmprunt, date_fr, montant_saisi_en_centimes
from db.entites import get_societe, get_bien

bp = Blueprint('emprunts', __name__)

def _societe_ou_404(id_societe):
    societe = get_societe(id_societe) if id_societe else None
    if not societe:
        abort(404)
    return societe

def _emprunt_ou_404(id_emprunt):
    emprunt = db_emprunts.get_emprunt(id_emprunt)
    if not emprunt:
        abort(404)
    return emprunt

def _biens_selectionnables(id_societe, id_bien_courant):
    """Documentation retirée de la version publique."""
    return fetchall('SELECT id_bien, adresse_complete FROM biens WHERE id_societe=? '
                    'AND (archive=0 OR id_bien=?) ORDER BY adresse_complete, id_bien',
                    (id_societe, id_bien_courant or ''))

def _periode(echeances):
    if not echeances:
        return ''
    return f"{date_fr(echeances[0]['date_echeance'])} → {date_fr(echeances[-1]['date_echeance'])}"

def _rendre_liste(societe, id_bien, formulaire=None, erreur=None, statut=200):
    cartes = []
    for emprunt in db_emprunts.lister_emprunts(societe['id_societe'], id_bien):
        echeances = db_emprunts.lister_echeances(emprunt['id_emprunt'])
        cartes.append({'emprunt': emprunt, 'nb_echeances': len(echeances), 'periode': _periode(echeances),
                       'etat': db_emprunts.etat_emprunt(emprunt, echeances)})
    biens = _biens_selectionnables(societe['id_societe'], id_bien)
    bien = get_bien(id_bien) if id_bien else None
    formulaire = formulaire or {'libelle': '', 'preteur': '', 'id_bien': id_bien or '', 'capital': ''}
    return render_template('emprunts_liste.html', societe=societe, bien=bien, cartes=cartes, biens=biens,
                           formulaire=formulaire, erreur=erreur), statut

def _rendre_detail(emprunt, collage='', erreur=None, formulaire_modif=None, statut=200):
    id_emprunt = emprunt['id_emprunt']
    echeances = db_emprunts.lister_echeances(id_emprunt)
    etat = db_emprunts.etat_emprunt(emprunt, echeances)
    biens = _biens_selectionnables(emprunt['id_societe'], emprunt['id_bien'])
    societe = get_societe(emprunt['id_societe'])
    modif = formulaire_modif or {
        'libelle': emprunt['libelle'], 'preteur': emprunt['preteur'], 'id_bien': emprunt['id_bien'] or '',
        'capital': f"{emprunt['capital_emprunte'] // 100},{emprunt['capital_emprunte'] % 100:02d}"}
    return render_template(
        'emprunt_detail.html', emprunt=emprunt, societe=societe, biens=biens, etat=etat,
        echeances=echeances, totaux=db_emprunts.totaux_par_annee(echeances), periode=_periode(echeances),
        date_fr=date_fr, collage=collage, erreur=erreur, formulaire_modif=modif), statut

@bp.route('/emprunts')
def emprunts_liste():
    societe = _societe_ou_404(request.args.get('societe'))
    id_bien = (request.args.get('bien') or '').strip() or None
    if id_bien:
        bien = get_bien(id_bien)
        if not bien or bien['id_societe'] != societe['id_societe']:
            abort(404)
    return _rendre_liste(societe, id_bien)

@bp.route('/emprunts/creer', methods=['POST'])
def emprunts_creer():
    societe = _societe_ou_404(request.form.get('societe'))
    id_bien = (request.form.get('id_bien') or '').strip() or None
    formulaire = {'libelle': request.form.get('libelle', ''), 'preteur': request.form.get('preteur', ''),
                  'id_bien': id_bien or '', 'capital': request.form.get('capital', '')}

    filtre = (request.form.get('filtre_bien') or '').strip() or None
    capital = montant_saisi_en_centimes(formulaire['capital'])
    try:
        if capital is None:
            raise RefusEmprunt("Capital emprunté illisible : saisissez un montant en euros, par exemple "
                               "120 000,00.")
        id_emprunt = db_emprunts.creer_emprunt(societe['id_societe'], formulaire['libelle'],
                                               formulaire['preteur'], id_bien, capital)
    except RefusEmprunt as refus:
        return _rendre_liste(societe, filtre, formulaire=formulaire, erreur=refus.message, statut=422)
    flash("Emprunt créé. Collez maintenant son tableau d'amortissement.", 'success')
    return redirect(url_for('emprunts.emprunt_detail', id_emprunt=id_emprunt))

@bp.route('/emprunts/<int:id_emprunt>')
def emprunt_detail(id_emprunt):
    return _rendre_detail(_emprunt_ou_404(id_emprunt))

@bp.route('/emprunts/<int:id_emprunt>/tableau', methods=['POST'])
def emprunt_coller_tableau(id_emprunt):
    emprunt = _emprunt_ou_404(id_emprunt)
    collage = request.form.get('collage', '')
    try:
        analyse = db_emprunts.analyser_collage(collage)
        nb = db_emprunts.ajouter_echeances(id_emprunt, analyse['lignes'])
    except RefusEmprunt as refus:
        return _rendre_detail(emprunt, collage=collage, erreur=refus.message, statut=422)
    message = f"{nb} échéance(s) enregistrée(s)."
    if analyse['ignorees']:
        message += " Colonne(s) ignorée(s) : " + ', '.join(analyse['ignorees']) + '.'
    if analyse['sans_assurance']:
        message += " Pas de colonne assurance : assurance à 0,00 €."
    flash(message, 'success')
    return redirect(url_for('emprunts.emprunt_detail', id_emprunt=id_emprunt))

@bp.route('/emprunts/<int:id_emprunt>/modifier', methods=['POST'])
def emprunt_modifier(id_emprunt):
    emprunt = _emprunt_ou_404(id_emprunt)
    formulaire = {'libelle': request.form.get('libelle', ''), 'preteur': request.form.get('preteur', ''),
                  'id_bien': (request.form.get('id_bien') or '').strip(), 'capital': request.form.get('capital', '')}
    capital = montant_saisi_en_centimes(formulaire['capital'])
    try:
        if capital is None:
            raise RefusEmprunt("Capital emprunté illisible : saisissez un montant en euros, par exemple "
                               "120 000,00.")
        db_emprunts.modifier_emprunt(id_emprunt, formulaire['libelle'], formulaire['preteur'],
                                     formulaire['id_bien'], capital)
    except RefusEmprunt as refus:
        return _rendre_detail(emprunt, erreur=refus.message, formulaire_modif=formulaire, statut=422)
    flash('Emprunt modifié.', 'success')
    return redirect(url_for('emprunts.emprunt_detail', id_emprunt=id_emprunt))

@bp.route('/emprunts/<int:id_emprunt>/tableau/supprimer', methods=['POST'])
def emprunt_supprimer_tableau(id_emprunt):
    emprunt = _emprunt_ou_404(id_emprunt)
    try:
        nb = db_emprunts.supprimer_tableau(id_emprunt, request.form.get('confirmer') == '1')
    except RefusEmprunt as refus:
        return _rendre_detail(emprunt, erreur=refus.message, statut=422)
    flash(f"Tableau supprimé ({nb} échéance(s)). Vous pouvez le recoller.", 'warning')
    return redirect(url_for('emprunts.emprunt_detail', id_emprunt=id_emprunt))

@bp.route('/emprunts/<int:id_emprunt>/supprimer', methods=['POST'])
def emprunt_supprimer(id_emprunt):
    emprunt = _emprunt_ou_404(id_emprunt)
    try:
        id_societe = db_emprunts.supprimer_emprunt(id_emprunt)
    except RefusEmprunt as refus:
        return _rendre_detail(emprunt, erreur=refus.message, statut=422)
    flash('Emprunt supprimé.', 'warning')
    return redirect(url_for('emprunts.emprunts_liste', societe=id_societe))
