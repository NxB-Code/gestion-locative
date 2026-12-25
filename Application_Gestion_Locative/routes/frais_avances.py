"""Documentation retirée de la version publique."""
import logging

from flask import Blueprint, abort, flash, redirect, request, url_for

from db import frais_avances as frais
from db import frais_banque as banque
from db.core import connexion_de_lecture, get_db_context
from db.loyers import ventiler_chaine_locataire
from db.pieces_operations import liens_ligne_releve, pieces_de
from db.quittances_presentation import mois_en_lettres
from db.regularisation_paiements import MOYENS
from routes.depenses import _garde_depense, _journaliser_garde
from routes.locatif._vues_contextuelles import render_operations
from services.navigation_unifiee import reponse_navigation
from services.refus_metier import RefusMetier, message_pour_utilisateur

bp = Blueprint('frais_avances', __name__)

def _page_de(id_depense):
    return url_for('frais_avances.frais_depense', id_depense=id_depense)

def _sans_facture(dep):
    if (dep.get('id_document_principal') or '').strip():
        return False
    try:
        return not pieces_de('depense', [dep['id_depense']]).get(dep['id_depense'])
    except Exception:
        logging.exception('Pièces de la dépense non lues')
        return False

def _verse_en_trop(ouvert):
    """Documentation retirée de la version publique."""
    if not ouvert or ouvert['date_paiement']:
        return 0
    ventilation = ventiler_chaine_locataire(ouvert['id_locataire'])
    return max(0, ventilation.credit) if ventilation is not None else 0

def _page(id_depense, saisie=None, message=None):
    """Documentation retirée de la version publique."""
    with connexion_de_lecture() as conn:
        dep, refus = frais.depense_et_refus(conn, id_depense)
        ouvert = frais.frais_vivant(conn, id_depense) if dep else None
        mois, locataires, nom = [], [], ''
        if dep and not ouvert and not refus:
            mois = frais.mois_proposes(dep['date_depense'], frais.aujourd_hui())
            locataires = frais.locataires_possibles(conn, dep, mois)
            if mois and not locataires:
                refus = frais.refus_sans_locataire(conn, dep, mois)

        seul, ce_mois = locataires[0][0] if len(locataires) == 1 else '', frais.aujourd_hui().isoformat()[:7]
        propose = next((m for m in mois if m >= ce_mois and not (seul and frais.refus_du_locataire(conn, dep, seul, m))),
                       mois[0] if mois else '')
        if ouvert:
            ligne = conn.execute('SELECT identite_complete FROM locataires WHERE id_locataire = ?',
                                 (ouvert['id_locataire'],)).fetchone()
            nom = (ligne[0] if ligne else '') or ouvert['id_locataire']
        loyer = frais.loyer_du_virement(conn, ouvert['id_ligne_bancaire']) if ouvert else ''
    if dep is None:
        flash(refus, 'warning')
        return reponse_navigation('refus') or redirect(url_for('depenses.depenses_liste'))
    valeurs = {'id_locataire': seul, 'mois': propose,
               'nature': (dep.get('libelle') or '')[:frais.NATURE_MAX], 'date_paiement': frais.aujourd_hui().isoformat(),
               'moyen': MOYENS[0]}
    valeurs.update(saisie or {})
    return render_operations(
        'frais_avances.html', dep=dep, frais=ouvert, nom_locataire=nom, refus=None if ouvert else refus, message=message,
        valeurs=valeurs, mois=[(m, mois_en_lettres(m)) for m in mois], locataires=locataires,
        moyens=(*MOYENS, frais.MOYEN_DEPOT), verse_en_trop=_verse_en_trop(ouvert),
        loyer_du_virement=loyer, phrase_partage=frais.PHRASE_VIREMENT_PARTAGE,
        mois_frais=mois_en_lettres(ouvert['mois']) if ouvert else '', sans_facture=_sans_facture(dep),
        carte_etat_saisie='refus' if message else 'propre')

def _garde(textes):
    """Documentation retirée de la version publique."""
    def garde(conn, avant, apres):
        decision = _garde_depense(conn, avant, apres, {})
        if decision['manque']:
            raise RefusMetier(frais.PHRASE_EXERCICE)
        textes.extend(_journaliser_garde(conn, decision))
    return garde

def _fait(id_depense, message, textes=()):
    for texte in textes:
        flash(texte, 'warning')
    flash(message, 'success')
    page = _page_de(id_depense)
    return reponse_navigation('succes', destination=page) or redirect(page)

def _refus(id_depense, refus):
    flash(message_pour_utilisateur(refus), 'warning')
    return reponse_navigation('refus') or redirect(_page_de(id_depense))

@bp.app_template_global()
def frais_du_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    lignes, du = frais.frais_du_locataire(id_locataire)
    return [dict(ligne, mois_lettres=mois_en_lettres(ligne['mois'])) for ligne in lignes], du

@bp.route('/rapprochement/<id_ligne>/frais', methods=['GET', 'POST'])
def rapprochement_frais(id_ligne):
    """Documentation retirée de la version publique."""
    with connexion_de_lecture() as conn:
        rang = conn.execute('SELECT * FROM releve_bancaire WHERE id_ligne = ?', (id_ligne,)).fetchone()
    if rang is None:
        abort(404)
    ligne = dict(rang)
    retour = url_for('rapprochement.rapprochement', id_societe=ligne.get('id_societe') or '')
    if request.method == 'POST':
        geste, ids, adresse_ip = request.form.get('geste', ''), request.form.get('ids', ''), request.remote_addr or ''
        try:
            if geste == 'partager':
                banque.partager_depuis_la_banque(id_ligne, ids, request.form.get('partage', ''),
                                                 request.form.get('choix', ''), adresse_ip)
            elif geste == 'relier':
                banque.relier_a_la_banque(id_ligne, ids, adresse_ip)
            else:
                banque.noter_depuis_la_banque(id_ligne, ids, adresse_ip)
        except (RefusMetier, ValueError) as refus:
            flash(message_pour_utilisateur(refus), 'warning')
            return reponse_navigation('refus') or redirect(retour)
        flash('Ligne rapprochée.', 'success')
        return reponse_navigation('succes', destination=retour) or redirect(retour)
    with get_db_context() as conn:
        liens = {id_ligne: liens_ligne_releve(id_ligne, conn)}
        lot = banque.propositions_de_frais(conn, [ligne], liens).get(id_ligne)
        partages = banque.partages_de_la_page(conn, id_ligne, lot['partager']) if lot else []
    if not lot:
        flash("Aucun frais avancé n'attend cette ligne.", 'info')
        return redirect(retour)
    jour = str(ligne['date_operation'] or '')[:10]
    return render_operations('rapprochement_frais.html', ligne=ligne, lot=lot, partages=partages,
                             date_banque=f'{jour[8:10]}/{jour[5:7]}/{jour[:4]}')

@bp.route('/depenses/<id_depense>/frais', methods=['GET', 'POST'])
def frais_depense(id_depense):
    if request.method == 'GET':
        return _page(id_depense)
    saisie = {nom: request.form.get(nom, '') for nom in ('id_locataire', 'mois', 'nature')}
    textes = []
    try:
        frais.demander(id_depense, saisie['id_locataire'], saisie['mois'], saisie['nature'], _garde(textes),
                       request.remote_addr or '')
    except RefusMetier as refus:
        return _page(id_depense, saisie, message_pour_utilisateur(refus))
    return _fait(id_depense, "Frais demandé au locataire.", textes)

@bp.route('/depenses/<id_depense>/frais/<int:id_frais>/annuler', methods=['POST'])
def frais_annuler(id_depense, id_frais):
    textes = []
    try:
        frais.annuler_demande(id_depense, id_frais, _garde(textes), request.remote_addr or '')
    except RefusMetier as refus:
        return _refus(id_depense, refus)
    return _fait(id_depense, "Demande annulée : la dépense retrouve sa catégorie.", textes)

@bp.route('/depenses/<id_depense>/frais/<int:id_frais>/paiement', methods=['POST'])
def frais_paiement(id_depense, id_frais):
    saisie = {nom: request.form.get(nom, '') for nom in ('date_paiement', 'moyen')}
    try:
        frais.noter_paiement(id_depense, id_frais, saisie['date_paiement'], saisie['moyen'], request.remote_addr or '')
    except RefusMetier as refus:
        return _page(id_depense, saisie, message_pour_utilisateur(refus))
    return _fait(id_depense, "Paiement du frais noté.")

@bp.route('/depenses/<id_depense>/frais/<int:id_frais>/paiement/annuler', methods=['POST'])
def frais_paiement_annuler(id_depense, id_frais):
    try:
        frais.annuler_paiement(id_depense, id_frais, request.remote_addr or '')
    except RefusMetier as refus:
        return _refus(id_depense, refus)
    return _fait(id_depense, "Paiement annulé.")
