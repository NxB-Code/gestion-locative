"""Documentation retirée de la version publique."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_file, send_from_directory

from database import (
    get_travaux, get_travail, get_travaux_stats, get_biens, get_bien, get_societes,
    get_artisans, execute, enregistrer_action, archiver_entite,
)
from helpers import (
    paginer, safe_int, safe_float, save_uploaded_file, allowed_file,
    euros_to_cents, valider_montant_saisi, MontantInvalideError,
)
from helpers_flash import flash_db_error
from db.choix_formulaire import (
    ChoixRefuse, resoudre_choix, construire_choix, LISTES_TRAVAUX, DEFAUTS_CREATION_TRAVAUX, LIBELLES_CODES_TAUX_TVA,
    vide_et_inconnu, liste_entites, libelle_lien_actuel,
)
from db.core import get_db_context
from db.fiscal.synthese_2044 import travaux_sans_date_paiement
from db.travaux_paiement import valider_date_paiement, DatePaiementInvalide
from services.refus_metier import message_pour_utilisateur
from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation, destination_navigation
from services.carte_interne import est_carte_interne, refus_carte_interne, verification_carte_interne
import os, re, logging, sqlite3
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

bp = Blueprint('travaux', __name__)

def _montant_ht_centimes(formulaire, ttc, taux_tva):
    """Documentation retirée de la version publique."""
    saisi = (formulaire.get('montant_ht') or '').strip()
    if saisi:
        return euros_to_cents(saisi)
    return int((Decimal(ttc) * 1000 / (1000 + taux_tva)).quantize(
        Decimal('1'), rounding=ROUND_HALF_UP))

def _filtres_retour():
    return {k: request.args[k] for k in ('q', 'page', 'bien', 'societe', 'statut') if request.args.get(k)}

def _action_fiche():
    return url_for(request.endpoint, **(request.view_args or {}), **_filtres_retour())

def _cle_fiche():
    action = request.endpoint.rsplit('_', 1)[-1]
    return 'travaux-' + action + '-' + str((request.view_args or {}).get('id_travaux', 'nouveau'))

def _retour_liste():
    return destination_navigation(url_for('travaux.travaux_liste', **_filtres_retour()))

def _depenses_liees(id_travaux):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        lignes = conn.execute(
            "SELECT id_depense, date_depense, montant FROM depenses "
            "WHERE id_travaux = ? AND COALESCE(archive, 0) = 0 ORDER BY date_depense, id_depense",
            (id_travaux,)).fetchall()
        ttc = conn.execute("SELECT montant_ttc FROM travaux WHERE id_travaux = ?", (id_travaux,)).fetchone()
    if not lignes:
        return None
    liste = [{'id_depense': r['id_depense'], 'date': r['date_depense'] or '', 'montant': int(r['montant'] or 0)}
             for r in lignes]
    total = sum(d['montant'] for d in liste)
    ttc = int((ttc['montant_ttc'] if ttc else 0) or 0)
    dates = []
    for d in liste:
        iso = d['date']
        texte = f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}" if len(iso) >= 10 and iso[4] == '-' else iso
        if texte and texte not in dates:
            dates.append(texte)
    return {'nombre': len(liste), 'total': total, 'dates': dates, 'liste': liste,
            'reste': ttc - total if total < ttc else 0}

def _libelle_bien_travail(b):
    """Documentation retirée de la version publique."""
    return f"{b['id_bien']} — {(b.get('adresse_complete') or '')[:50]}"

def _listes_travaux(biens):
    """Documentation retirée de la version publique."""
    return {**LISTES_TRAVAUX, 'id_bien': liste_entites(biens, 'id_bien', _libelle_bien_travail, '— Choisir un bien —')}

def _refuser_choix(refus, travail, biens, action):
    """Documentation retirée de la version publique."""
    if est_navigation_unifiee():
        return reponse_navigation('refus', messages=refus.erreurs)
    if est_carte_interne():
        return refus_carte_interne(_cle_fiche(), _action_fiche(), ' '.join(refus.erreurs))
    for erreur in refus.erreurs:
        flash(erreur, 'danger')
    return _rendre('travaux_form.html', travail=travail, biens=biens, action=action)

def _taux_tva_a_ecrire(valeur, actuel):
    """Documentation retirée de la version publique."""
    if valeur is None:
        return None
    if actuel is not None and str(valeur) == str(actuel):
        return actuel
    return int(valeur)

def _taux_pour_calcul(taux):
    """Documentation retirée de la version publique."""
    if taux is None:
        return Decimal(200)
    try:
        d = Decimal(str(taux).strip())
    except InvalidOperation:
        return None
    return d if d.is_finite() and d > -1000 else None

def _rendre(template, **donnees):
    objet = donnees.get('travail') or {}
    if template == 'travaux_form.html':

        persistant = get_travail(objet['id_travaux']) if (
            donnees.get('action') == 'Modifier' and objet.get('id_travaux')) else None
        donnees['choix'] = construire_choix(
            _listes_travaux(donnees.get('biens', [])), objet or None, persistant,
            {'taux_tva': LIBELLES_CODES_TAUX_TVA,

             'id_bien': libelle_lien_actuel((persistant or {}).get('id_bien'), get_bien, _libelle_bien_travail, ' (bien archivé)')})
    if template == 'travaux_form.html' and objet.get('id_travaux'):
        donnees.setdefault('depenses_liees', _depenses_liees(objet['id_travaux']))
    chemin = ['Travaux — liste globale']
    bien_id = objet.get('id_bien') or donnees.get('filtre_bien') or donnees.get('pre_bien')
    bien = next((b for b in donnees.get('biens', []) if b['id_bien'] == bien_id), None)
    if not bien and objet.get('id_bien'):
        bien = get_bien(objet['id_bien'])
    societe = next((v for v in donnees.get('societes', [])
                    if v['id_societe'] == donnees.get('filtre_societe')), None)
    if societe:
        chemin = [societe.get('nom_societe') or societe['id_societe']]
    if bien:
        chemin = [bien.get('id_societe') or 'Société non renseignée',
                  bien['id_bien'] + ' · ' + (bien.get('adresse_complete') or '')]
    if objet.get('id_travaux'):
        chemin.append(str(objet['id_travaux']))
    titre = 'Travaux'
    if donnees.get('action'):
        titre = objet.get('nom') or objet.get('description') or objet.get('nature') or ('Nouvelle fiche' if donnees['action'] == 'Ajouter' else 'Travaux')
    lecture = (donnees.get('action') == 'Modifier' and request.method == 'GET'
               and request.args.get('vue_fiche') == 'lecture')
    contexte = {'chemin': chemin, 'titre': titre}
    if donnees.get('action'):
        contexte.update(retour_url=_retour_liste(), retour_libelle='Retour à la liste')
    return render_template(template, **donnees, fiche_contexte=contexte,
                           fiche_mode='lecture' if lecture or not donnees.get('action') else 'edition',
                           fiche_action=_action_fiche(), fiche_cle=_cle_fiche(),
                           fiche_filtres=_filtres_retour(), fiche_retour=_retour_liste(),
                           fiche_etat='propre')

@bp.route('/travaux')
def travaux_liste():
    page       = safe_int(request.args.get('page'), 1)
    recherche  = request.args.get('q', '').strip()
    id_bien    = request.args.get('bien','')
    id_societe = request.args.get('societe','')
    biens      = get_biens()
    societes   = get_societes()
    bien_filtre = next((b for b in biens if b['id_bien'] == id_bien), None)
    if id_bien and not bien_filtre:
        abort(404)
    if id_societe and not any(s['id_societe'] == id_societe for s in societes):
        abort(404)
    if bien_filtre and id_societe and bien_filtre['id_societe'] != id_societe:
        abort(404)
    if id_societe:
        biens_soc = [b['id_bien'] for b in biens if b['id_societe'] == id_societe]
    travaux_all = get_travaux(id_bien if id_bien else None)
    if id_societe:
        travaux_all = [t for t in travaux_all if t['id_bien'] in biens_soc]
    if id_societe:
        biens = [b for b in biens if b['id_societe'] == id_societe]
    stats = get_travaux_stats()
    if recherche:
        r = recherche.lower()
        travaux_all = [t for t in travaux_all
                       if r in (t.get('description') or '').lower()
                       or r in (t.get('prestataire') or '').lower()
                       or r in (t.get('id_bien') or '').lower()
                       or r in (t.get('type_travaux') or '').lower()]

    ids_sans_paiement = set()
    annee_a_faire = safe_int(request.args.get('annee'), 0)
    if request.args.get('a_faire') == 'date_paiement' and id_societe and 2000 <= annee_a_faire <= 2100:
        with get_db_context() as conn:
            point = travaux_sans_date_paiement(conn, id_societe, annee_a_faire)
        ids_sans_paiement = {t['id_travaux'] for t in point['travaux']}
        travaux_all = [t for t in travaux_all if t['id_travaux'] in ids_sans_paiement]
    travaux, pg = paginer(travaux_all, page, par_page=25)
    return _rendre('travaux_liste.html', travaux=travaux, pg=pg,
                           biens=biens, filtre_bien=id_bien, stats=stats,
                           societes=societes, filtre_societe=id_societe,
                           ids_sans_paiement=ids_sans_paiement,
                           recherche=recherche, placeholder="Rechercher un chantier…")

@bp.route('/travaux/ajouter', methods=['GET','POST'])
def travaux_ajouter():
    biens = get_biens()
    if request.method == 'POST':
        f = request.form
        import uuid
        id_t = f.get('id_travaux','').strip() or f"TRV-{uuid.uuid4().hex[:8].upper()}"

        try:
            valider_montant_saisi(f.get('montant_ttc'), "Montant TTC")
            valider_montant_saisi(f.get('montant_ht'), "Montant HT")
            date_paiement = valider_date_paiement(f.get('date_paiement'))
        except (MontantInvalideError, DatePaiementInvalide) as exc:
            texte_refus = message_pour_utilisateur(exc)
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=[texte_refus])
            if est_carte_interne():
                return refus_carte_interne(_cle_fiche(), _action_fiche(), texte_refus)
            flash(texte_refus, 'danger')
            return _rendre('travaux_form.html', travail=dict(request.form),
                                   biens=biens, action='Ajouter')

        try:
            choix = resoudre_choix(f, LISTES_TRAVAUX, defauts=DEFAUTS_CREATION_TRAVAUX)
        except ChoixRefuse as refus:
            return _refuser_choix(refus, dict(request.form), biens, 'Ajouter')
        taux_tva = int(choix['taux_tva'])
        ttc  = euros_to_cents(f.get('montant_ttc'))
        ht   = _montant_ht_centimes(f, ttc, taux_tva)
        try:
            execute("""INSERT INTO travaux
                       (id_travaux, id_bien, date_debut, date_fin,
                        description, prestataire, montant_ht, montant_ttc,
                        type_travaux, statut, deductible, notes, taux_tva, date_paiement)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (id_t, f['id_bien'], f.get('date_debut',''), f.get('date_fin',''),
                     f.get('description',''), f.get('prestataire',''),
                     ht, ttc, choix['type_travaux'],
                     choix['statut'],
                     1 if f.get('deductible') else 0,
                     f.get('notes',''), taux_tva, date_paiement))
            flash(f'Travaux ajoutés : {f.get("description","")}', 'success')
            return reponse_navigation('succes', _retour_liste()) or redirect(_retour_liste())
        except sqlite3.IntegrityError as e:
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=["Enregistrement refusé par la base ; corrigez les valeurs ou vérifiez la disponibilité."])
            if est_carte_interne():
                return refus_carte_interne(_cle_fiche(), _action_fiche(), "Enregistrement refusé par la base ; corrigez les valeurs ou vérifiez la disponibilité.")
            flash_db_error(e, "ces travaux")
            return _rendre('travaux_form.html', travail=dict(request.form),
                                   biens=biens, action='Ajouter')
        except sqlite3.OperationalError as e:
            if est_navigation_unifiee():
                return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["La base n’a pas confirmé l’opération. Consultez la liste avant une nouvelle saisie."])
            if est_carte_interne():
                return verification_carte_interne(_cle_fiche(), _action_fiche(), "La base n’a pas confirmé l’opération. Consultez la liste avant une nouvelle saisie.", _retour_liste())
            flash_db_error(e, "ces travaux")
            return _rendre('travaux_form.html', travail=dict(request.form),
                                   biens=biens, action='Ajouter')
        except Exception as e:
            if est_navigation_unifiee():
                return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["L’enregistrement n’a pas pu être confirmé. Consultez la liste avant toute nouvelle opération."])
            if est_carte_interne():
                return verification_carte_interne(_cle_fiche(), _action_fiche(), "L’enregistrement n’a pas pu être confirmé. Consultez la liste avant toute nouvelle opération.", _retour_liste())
            logging.critical(f"Erreur inattendue ajout travaux : {e}", exc_info=True)
            flash("Une erreur inattendue s'est produite. Contactez l'administrateur.", 'danger')
    return _rendre('travaux_form.html', travail=None, biens=biens, action='Ajouter')

@bp.route('/travaux/<id_travaux>/modifier', methods=['GET','POST'])
def travaux_modifier(id_travaux):
    travail = get_travail(id_travaux)
    biens   = get_biens()
    if not travail: abort(404)
    if request.method == 'POST':
        f = request.form

        liees = _depenses_liees(id_travaux)
        try:
            valider_montant_saisi(f.get('montant_ttc'), "Montant TTC")
            valider_montant_saisi(f.get('montant_ht'), "Montant HT")
            date_paiement = ((travail.get('date_paiement') or '') if liees
                             else valider_date_paiement(f.get('date_paiement')))
        except (MontantInvalideError, DatePaiementInvalide) as exc:
            texte_refus = message_pour_utilisateur(exc)
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=[texte_refus])
            if est_carte_interne():
                return refus_carte_interne(_cle_fiche(), _action_fiche(), texte_refus)
            flash(texte_refus, 'danger')
            return _rendre('travaux_form.html', travail={**dict(request.form), "id_travaux": id_travaux},
                                   biens=biens, action='Modifier')

        if liees and (f.get('id_bien') != travail.get('id_bien') or not f.get('deductible')):
            message = "Retirez d'abord les dépenses qui paient ce travail."
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=[message])
            if est_carte_interne():
                return refus_carte_interne(_cle_fiche(), _action_fiche(), message)
            flash(message, 'warning')
            return _rendre('travaux_form.html', travail={**dict(request.form), "id_travaux": id_travaux},
                                   biens=biens, action='Modifier')

        try:

            choix = resoudre_choix(f, _listes_travaux(biens), actuel=travail)
        except ChoixRefuse as refus:
            return _refuser_choix(refus, {**dict(request.form), "id_travaux": id_travaux}, biens, 'Modifier')
        taux_tva = _taux_tva_a_ecrire(choix['taux_tva'], travail.get('taux_tva'))
        taux_calcul = _taux_pour_calcul(taux_tva)
        ttc = euros_to_cents(f.get('montant_ttc'))
        if taux_calcul is None:

            saisi_ht = (f.get('montant_ht') or '').strip()
            ht = euros_to_cents(saisi_ht) if saisi_ht else int(travail.get('montant_ht') or 0)
            flash(f"Le taux de TVA enregistré « {taux_tva} » n'est pas un nombre : il est conservé tel quel et le montant HT "
                  "n'a pas été recalculé. Choisissez un taux dans la liste pour le corriger.", 'warning')
        else:
            ht = _montant_ht_centimes(f, ttc, taux_calcul)
        try:
            execute("""UPDATE travaux SET id_bien=?, date_debut=?, date_fin=?,
                       description=?, prestataire=?, montant_ht=?, montant_ttc=?,
                       type_travaux=?, statut=?, deductible=?, notes=?, taux_tva=?,
                       date_paiement=?
                       WHERE id_travaux=?""",
                    (choix['id_bien'], f.get('date_debut',''), f.get('date_fin',''),
                     f.get('description',''), f.get('prestataire',''),

                     (None if vide_et_inconnu(f.get('montant_ht'), travail.get('montant_ht')) and vide_et_inconnu(
                         f.get('montant_ttc'), travail.get('montant_ttc')) else ht),
                     (None if vide_et_inconnu(f.get('montant_ttc'), travail.get('montant_ttc')) else ttc),
                     choix['type_travaux'],
                     choix['statut'],
                     1 if f.get('deductible') else 0,
                     f.get('notes',''), taux_tva, date_paiement, id_travaux))
            flash('Travaux mis à jour.', 'success')
            return reponse_navigation('succes', _retour_liste()) or redirect(_retour_liste())
        except sqlite3.IntegrityError as e:
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=["Enregistrement refusé par la base ; corrigez les valeurs ou vérifiez la disponibilité."])
            if est_carte_interne():
                return refus_carte_interne(_cle_fiche(), _action_fiche(), "Enregistrement refusé par la base ; corrigez les valeurs ou vérifiez la disponibilité.")
            flash_db_error(e, "ces travaux")
            return _rendre('travaux_form.html', travail={**dict(request.form), "id_travaux": id_travaux},
                                   biens=biens, action='Modifier')
        except sqlite3.OperationalError as e:
            if est_navigation_unifiee():
                return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["La base n’a pas confirmé l’opération. Consultez la liste avant une nouvelle saisie."])
            if est_carte_interne():
                return verification_carte_interne(_cle_fiche(), _action_fiche(), "La base n’a pas confirmé l’opération. Consultez la liste avant une nouvelle saisie.", _retour_liste())
            flash_db_error(e, "ces travaux")
            return _rendre('travaux_form.html', travail={**dict(request.form), "id_travaux": id_travaux},
                                   biens=biens, action='Modifier')
        except Exception as e:
            if est_navigation_unifiee():
                return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["L’enregistrement n’a pas pu être confirmé. Consultez la liste avant toute nouvelle opération."])
            if est_carte_interne():
                return verification_carte_interne(_cle_fiche(), _action_fiche(), "L’enregistrement n’a pas pu être confirmé. Consultez la liste avant toute nouvelle opération.", _retour_liste())
            logging.critical(f"Erreur inattendue modification travaux : {e}", exc_info=True)
            flash("Une erreur inattendue s'est produite. Contactez l'administrateur.", 'danger')
    return _rendre('travaux_form.html', travail=travail, biens=biens, action='Modifier')

@bp.route('/travaux/<id_travaux>/supprimer', methods=['POST'])
def travaux_supprimer(id_travaux):
    if not get_travail(id_travaux):
        abort(404)
    try:
        archiver_entite('travaux', 'id_travaux', id_travaux)
        enregistrer_action('ARCHIVER', 'travaux', id_travaux, "Travaux archivé")
        flash("Travaux archivé avec succès.", 'success')
        return reponse_navigation('succes', _retour_liste()) or redirect(_retour_liste())
    except Exception:
        if est_navigation_unifiee():
            return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["L’archivage doit être vérifié dans la liste et les archives."])
        if est_carte_interne():
            return verification_carte_interne(_cle_fiche(), _action_fiche(), "L’archivage doit être vérifié dans la liste et les archives.", _retour_liste())
        raise
