"""Documentation retirée de la version publique."""
import hashlib
import json
import logging

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from database import CATEGORIES_DEPENSES
from db import factures_reparties as fr
from db.core import get_db_context
from db.fiscal._commun import SORT_CASE, sort_categorie

bp = Blueprint('factures_reparties', __name__)

COULEURS = ('#2f6fb3', '#c0652d', '#3f9a6b', '#8a5fb0', '#b3a02f', '#b34a6b')
CLES_LIBELLES = (('montants', 'Montants saisis'), ('pourcentages', 'Pourcentages'), ('parts_egales', 'Parts égales'),
                 ('tantiemes', 'Tantièmes du bien'), ('surfaces', 'Surfaces des biens'))

def empreinte_facture(f):
    """Documentation retirée de la version publique."""
    base = [f['id_facture'], f['scellee'], f['archive'], f['montant_total'],
            [(p['id_depense'], p['montant'], p.get('archive') or 0, p.get('id_ligne_bancaire') or '') for p in f['parts']]]
    return hashlib.sha256(json.dumps(base, sort_keys=True).encode('utf-8')).hexdigest()[:16]

def _categories_menu():
    return [c for c in CATEGORIES_DEPENSES if sort_categorie(c, pour_deduction=False)[0] == SORT_CASE]

def _contexte_formulaire(conn, saisie, resultat=None):
    from services.depense_document import contexte_pieces
    fr.decorer_lignes(conn, saisie, resultat)
    statut = (resultat or {}).get('statut')
    couleurs = {}
    for l in saisie['lignes']:
        societe = l['ligne'].partition('|')[0]
        if societe and societe not in couleurs:
            couleurs[societe] = COULEURS[len(couleurs) % len(COULEURS)]
    contexte = dict(
        s=saisie, message=(resultat or {}).get('message', ''), statut=statut,
        doublons=(resultat or {}).get('doublons', []), libelle_case_doublon=(resultat or {}).get('libelle_case_doublon', ''),
        empreinte_pertes=(resultat or {}).get('empreinte_pertes', ''),
        options_lignes=fr.options_lignes(conn, saisie.get('remplace') or ''),
        options_societes=fr.options_societes(conn), categories=_categories_menu(), cles=CLES_LIBELLES,
        choix_personne=fr.CHOIX_PERSONNE, couleurs=couleurs)
    contexte.update(contexte_pieces(saisie.get('id_document_principal') or None))
    return contexte

def _rendre_liste(message=None):
    with get_db_context() as conn:
        factures = fr.liste_factures(conn)
        anomalies = fr.controler(conn)
        distinctes = [d for d in fr.doublons_k6(conn) if d['levee']]
    return render_template('factures_reparties_liste.html', factures=factures, anomalies=anomalies, distinctes=distinctes,
                           message=message, mention_distinctes=fr.MENTION_K6_DISTINCTES,
                           libelle_declarer=fr.LIBELLE_K6_DECLARER, libelle_annuler=fr.LIBELLE_K6_ANNULER)

@bp.route('/factures-reparties')
def factures_liste():
    return _rendre_liste()

@bp.route('/factures-reparties/distinctes', methods=['POST'])
def factures_distinctes():
    """Documentation retirée de la version publique."""
    geste = (request.form.get('geste') or '').strip()
    if geste not in ('declarer', 'annuler'):
        abort(400)
    try:
        ok, texte = fr.geste_distinctes((request.form.get('id_facture') or '').strip(),
                                        (request.form.get('id_depense') or '').strip(), annuler=(geste == 'annuler'),
                                        ip=request.remote_addr or '')
    except Exception:
        logging.exception("Doublon probable d'une facture répartie : geste annulé")
        ok, texte = False, fr.MSG_K6_ECHEC
    if not ok:
        return _rendre_liste(texte)
    flash(texte, 'success')
    return redirect(url_for('factures_reparties.factures_liste'))

@bp.route('/factures-reparties/nouvelle', methods=['GET', 'POST'])
def facture_nouvelle():
    if request.method == 'POST':
        ip = request.remote_addr
        resultat = None
        try:
            with get_db_context(commit=True) as conn:
                conn.execute('BEGIN IMMEDIATE')
                resultat = fr.traiter(conn, request.form, ip)
                if resultat['statut'] != 'ecrit':
                    conn.rollback()
        except Exception:
            logging.exception("Répartition d'une facture : écriture annulée")
            resultat = {'statut': 'refus', 'saisie': fr.lire_saisie(request.form), 'lignes': [], 'doublons': [],
                        'message': "L'enregistrement a échoué ; rien n'a été écrit. Vérifiez la saisie puis réessayez."}
        if resultat['statut'] == 'ecrit':
            flash("Facture répartie.", 'success')
            return redirect(url_for('factures_reparties.facture_etat', id_facture=resultat['id_facture']))
        if resultat['statut'] == 'deja':
            flash("Déjà enregistrée.", 'info')
            return redirect(url_for('factures_reparties.facture_etat', id_facture=resultat['id_facture']))
        with get_db_context() as conn:
            return render_template('facture_repartie_form.html',
                                   **_contexte_formulaire(conn, resultat['saisie'], resultat))
    depuis = (request.args.get('depuis') or '').strip()
    with get_db_context() as conn:
        saisie = fr.formulaire_depuis(conn, depuis) if depuis else None
        if depuis and saisie is None:
            flash("Cette facture est introuvable ou déjà annulée : saisissez-en une nouvelle.", 'warning')
        return render_template('facture_repartie_form.html',
                               **_contexte_formulaire(conn, saisie or fr.saisie_vide()))

@bp.route('/factures-reparties/<id_facture>')
def facture_etat(id_facture):
    with get_db_context() as conn:
        f = fr.etat_facture(conn, id_facture)
        if f is None:
            abort(404)
        couleurs = {}
        for p in f['parts']:
            couleurs.setdefault(p['id_societe'], COULEURS[len(couleurs) % len(COULEURS)])
        from services.depense_document import contexte_pieces
        piece = contexte_pieces(f.get('id_document_principal') or None)['piece_principale'] \
            if f.get('id_document_principal') else None
    return render_template('facture_repartie_etat.html', f=f, couleurs=couleurs, piece=piece,
                           empreinte=empreinte_facture(f), cles=dict(CLES_LIBELLES), message=None)

@bp.route('/factures-reparties/<id_facture>/piece')
def facture_piece(id_facture):
    """Documentation retirée de la version publique."""
    from services.depense_document import etat_piece
    with get_db_context() as conn:
        f = fr.lire_facture(conn, id_facture)
        doc = None
        if f and f.get('id_document_principal'):
            r = conn.execute('SELECT * FROM documents WHERE id_document = ?', (f['id_document_principal'],)).fetchone()
            doc = dict(r) if r else None
    if not f or not f.get('id_document_principal'):
        abort(404, description='Aucune pièce associée à cette facture répartie.')
    chemin, alerte = etat_piece(doc)
    if not chemin:
        abort(404, description=alerte)
    from routes.documents import reponse_piece_jointe
    return reponse_piece_jointe(chemin, doc.get('nom_affiche') or doc.get('nom_fichier'), telechargement=True)

@bp.route('/factures-reparties/<id_facture>/annuler', methods=['POST'])
def facture_annuler(id_facture):
    ip = request.remote_addr
    message = None
    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            f = fr.lire_facture(conn, id_facture)
            if f is None:
                abort(404)
            n = len([p for p in f['parts'] if not int(p.get('archive') or 0)])
            if request.form.get('empreinte', '') != empreinte_facture(f):
                message = "La facture a changé : rechargez-la."
            elif request.form.get('confirmer') != '1':
                message = f"Cochez la case pour confirmer : les {n} parts seront archivées."
            else:
                ok, texte = fr.annuler(conn, id_facture, ip)
                if not ok:
                    message = texte
            if message:
                conn.rollback()
    except Exception as exc:
        if getattr(exc, 'code', None) == 404:
            raise
        logging.exception("Annulation d'une facture répartie : annulée")
        message = "L'annulation a échoué ; rien n'a été modifié. Vous pouvez réessayer."
    if message:
        with get_db_context() as conn:
            f = fr.etat_facture(conn, id_facture)
            if f is None:
                abort(404)
            couleurs = {}
            for p in f['parts']:
                couleurs.setdefault(p['id_societe'], COULEURS[len(couleurs) % len(COULEURS)])
            from services.depense_document import contexte_pieces
            piece = contexte_pieces(f['id_document_principal'])['piece_principale'] if f.get('id_document_principal') else None
        return render_template('facture_repartie_etat.html', f=f, couleurs=couleurs, piece=piece,
                               empreinte=empreinte_facture(f), cles=dict(CLES_LIBELLES), message=message)
    flash("Répartition annulée : la facture et ses parts sont archivées.", 'success')
    return redirect(url_for('factures_reparties.facture_etat', id_facture=id_facture))
