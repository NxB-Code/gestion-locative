"""Documentation retirée de la version publique."""
import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import date, datetime, timedelta

from flask import render_template, request, redirect, url_for, flash, abort, Response
from routes.locatif._vues_contextuelles import render_operations, perimetre_dossiers
from db.relances_tva import garde_relances
from db.quittances_tva import page_document_bloque
from db.documents import phrase_refus_envoi_modele

from database import (
    get_locataire_pour_avis, get_impayes,
    get_parametres_smtp, rendre_template_email,
    ajouter_communication, enregistrer_action,
    get_contentieux_locataire, ajouter_action_contentieux,
    fetchone, fetchall, DELAIS_RELANCE,
    get_palier_impaye, get_montant_du_et_detail, PALIERS_IMPAYES, get_db_context,
)
from db.gestion import compter_relances, TYPES_COMMUNICATION_RELANCE
from helpers import generer_pdf_depuis_template, cents_to_euros, montant_fr
from . import bp

_CANAL_PAR_TYPE = {'Relance email': 'E-mail', 'Relance': 'Saisie manuelle'}

def calculer_prochaine_relance(id_locataire, aujourdhui=None):
    """Documentation retirée de la version publique."""
    aujourdhui = aujourdhui or date.today()
    rel = compter_relances(id_locataire)
    nb = rel['nb']
    resultat = {'nb_relances': nb, 'derniere_date': None,
                'prochaine_date': None, 'disponible': True}
    if nb > 0 and rel['derniere_date']:
        try:
            d_dern = datetime.strptime(rel['derniere_date'][:10], '%Y-%m-%d').date()
            delai = DELAIS_RELANCE.get(min(nb, 2), 0)
            prochaine = d_dern + timedelta(days=delai)
            resultat['derniere_date'] = d_dern
            resultat['prochaine_date'] = prochaine
            resultat['disponible'] = aujourdhui >= prochaine
        except (ValueError, TypeError):
            pass
    return resultat

def historique_relances(id_locataire):
    """Documentation retirée de la version publique."""
    marques = ','.join('?' for _ in TYPES_COMMUNICATION_RELANCE)
    rows = fetchall(
        "SELECT id_communication, date_communication, type_communication "
        f"FROM communications WHERE id_locataire=? AND type_communication IN ({marques}) "
        "ORDER BY date_communication ASC, id_communication ASC",
        (id_locataire,) + TYPES_COMMUNICATION_RELANCE
    )
    rang_email = 0
    lignes = []
    for r in rows:
        palier = None
        if r['type_communication'] == 'Relance email':
            rang_email += 1
            palier = min(rang_email, 3)
        date_txt = (r['date_communication'] or '')[:10]
        try:
            date_aff = datetime.strptime(date_txt, '%Y-%m-%d').strftime('%d/%m/%Y')
        except ValueError:
            date_aff = date_txt or '—'
        lignes.append({
            'date': date_aff,
            'palier': palier,
            'palier_label': PALIERS_IMPAYES[palier]['label'] if palier else '—',
            'canal': _CANAL_PAR_TYPE.get(r['type_communication'], r['type_communication']),
        })
    lignes.reverse()
    return lignes

_NOMS_MOIS = ['', 'Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin',
              'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre']

def mois_en_clair(mois):
    """Documentation retirée de la version publique."""
    try:
        annee, numero = str(mois).split('-')[:2]
        return f"{_NOMS_MOIS[int(numero)]} {int(annee):04d}" if 1 <= int(numero) <= 12 else str(mois)
    except (ValueError, TypeError):
        return str(mois)

_TYPES_LOT_HORS_LOGEMENT = ('parking', 'cave', 'terrain')
_TYPES_LOT_PROFESSIONNELS = ('bureaux', 'local commercial')

def categorie_regime_relance(regime, type_lot=None):
    """Documentation retirée de la version publique."""
    lot = (type_lot or '').strip().lower()
    if lot in _TYPES_LOT_HORS_LOGEMENT:
        return 'autre'
    texte = (regime or '').strip().lower()
    if texte.startswith('commercial'):
        return 'commercial'
    if lot in _TYPES_LOT_PROFESSIONNELS:
        return 'autre'
    if texte in ('mobilité', 'mobilite'):
        return 'mobilite'
    if texte in ('', 'vide', 'meublé', 'meuble'):
        return 'habitation'
    return 'autre'

_COMMANDEMENT_DEBUT = "À défaut, nous ferons délivrer par commissaire de justice un commandement de payer"
_FIN_COMMANDEMENT = {
    'habitation': " visant la clause résolutoire de votre bail (article 24 de la loi n° 89-462 du 6 juillet 1989).",
    'commercial': " visant la clause résolutoire de votre bail (article L145-41 du Code de commerce).",
    'mobilite': ", selon la procédure prévue à votre contrat.",
    'autre': ", selon la procédure prévue à votre contrat.",
}
_PHRASE_FSL = ("Nous vous rappelons que vous pouvez saisir le Fonds de Solidarité pour le Logement (FSL) "
               "de votre département pour obtenir une aide.")

_A_UN_PARTI = "À défaut, nous saisirons le tribunal compétent pour obtenir le paiement de cette somme."

def phrase_commandement(categorie, sommes=None):
    """Documentation retirée de la version publique."""
    if sommes and sommes.get('parti'):
        return _A_UN_PARTI
    mixte = bool(sommes) and sommes['total_restitution'] > 0 and sommes['loyers_charges'] > 0
    if not mixte:
        return _COMMANDEMENT_DEBUT + _FIN_COMMANDEMENT[categorie]
    vise = min(sommes['loyers_charges'], sommes.get('total_du', sommes['loyers_charges']))
    objet = f" les loyers et charges impayés ({montant_fr(vise)})"
    fin = _FIN_COMMANDEMENT[categorie]
    return _COMMANDEMENT_DEBUT + objet + (fin if fin.startswith(',') else ',' + fin)

def textes_palier3(regime, type_lot=None, sommes=None):
    """Documentation retirée de la version publique."""
    categorie = categorie_regime_relance(regime, type_lot)
    return {'phrase_commandement': phrase_commandement(categorie, sommes),
            'phrase_fsl': _PHRASE_FSL if categorie == 'habitation' else ''}

MOIS_PRESCRIPTION = 36

def avertissements_prescription(sommes, regime, aujourd_hui=None, type_lot=None):
    """Documentation retirée de la version publique."""
    if not sommes or categorie_regime_relance(regime, type_lot) not in ('habitation', 'mobilite'):
        return []
    jour = aujourd_hui or date.today()
    seuil = jour.year * 12 + jour.month - 1 - MOIS_PRESCRIPTION
    messages = []
    mois = sorted(m.mois for m in sommes['mois_loyer'] if m.mois)
    if mois:
        try:
            plus_ancien = int(mois[0][:4]) * 12 + int(mois[0][5:7]) - 1
        except ValueError:
            plus_ancien = None
        if plus_ancien is not None and plus_ancien <= seuil:

            annee_limite, mois_limite = divmod(seuil + 1, 12)
            messages.append(
                f"Des loyers antérieurs au {mois_limite + 1:02d}/{annee_limite:04d} peuvent être prescrits "
                "(art. 7-1 de la loi n° 89-462 : trois ans). Une relance n'interrompt pas la prescription.")
    if sommes['arriere_ouverture'] > 0:
        messages.append("Arriéré antérieur repris : vérifiez qu'il ne date pas de plus de trois ans (art. 7-1).")
    return messages

def mois_du_courriel(flux_impayes, periodes):
    """Documentation retirée de la version publique."""
    mois = ', '.join(r['mois_facturation'] for r in flux_impayes)
    if mois:
        return mois
    parties = ['arriéré antérieur'] if periodes['arriere'] else []
    parties += [f"remboursement du {r['date']}" for r in periodes['restitutions']]
    parties += [f"régularisation des charges de {a['annee']}" for a in periodes.get('ajustements', ()) if a.get('annee')]
    return ', '.join(parties)

def lignes_detail_courriel(periodes, en_clair=False):
    """Documentation retirée de la version publique."""
    cle = 'mois_libelle' if en_clair else 'mois'
    lignes = '\n'.join(f"  - {l[cle]} : {cents_to_euros(l['reste']):.2f} €" for l in periodes['lignes'])
    if periodes['arriere']:
        lignes += f"\n  - Arriéré antérieur : {cents_to_euros(periodes['arriere']):.2f} €"
    for r in periodes['restitutions']:
        lignes += (f"\n  - Remboursement du {r['date']} excédant votre crédit, à restituer : "
                   f"{cents_to_euros(r['montant']):.2f} €")
    for a in periodes.get('ajustements', ()):
        lignes += f"\n  - {a['libelle']} : {cents_to_euros(a['montant']):.2f} €"
    return lignes.lstrip('\n')

def restitution_seule(sommes):
    """Documentation retirée de la version publique."""
    return (sommes['nb_mois'] == 0 and sommes['arriere_ouverture'] == 0 and sommes['total_restitution'] > 0
            and not sommes.get('regularisation'))

def phrases_restitution(restitutions, periodes=None):
    """Documentation retirée de la version publique."""
    if periodes and periodes.get('ajustements'):
        return ([f"Sauf erreur de notre part, la somme de {montant_fr(periodes['total'])} reste à restituer "
                 "(art. 1302-1 du Code civil), compte tenu de ce qui suit :"]
                + [f"  - {montant_fr(r['montant'])} : remboursement du {r['date']} qui excédait votre crédit"
                   for r in restitutions]
                + [f"  - {montant_fr(a['montant'])} : {a['libelle']}" for a in periodes['ajustements']])
    if len(restitutions) == 1:
        r = restitutions[0]
        return [f"Sauf erreur de notre part, la somme de {montant_fr(r['montant'])}, correspondant au "
                f"remboursement du {r['date']} qui excédait votre crédit, reste à restituer "
                "(art. 1302-1 du Code civil)."]
    return (["Sauf erreur de notre part, les sommes suivantes restent à restituer (art. 1302-1 du Code civil) :"]
            + [f"  - {montant_fr(r['montant'])} : remboursement du {r['date']} qui excédait votre crédit"
               for r in restitutions])

def regularisation_seule(sommes):
    """Documentation retirée de la version publique."""
    regul = sommes.get('regularisation')
    return bool(sommes['nb_mois'] == 0 and sommes['arriere_ouverture'] == 0 and sommes['total_restitution'] == 0
                and regul and regul['montant'] > 0)

def textes_regularisation_seule(sommes, adresse, palier):
    """Documentation retirée de la version publique."""
    regul = f"régularisation des charges de {sommes['regularisation']['annee']}"
    objet = {1: f"Rappel — {regul}", 2: f"Relance — {regul}"}.get(palier, f"Mise en demeure de payer — {regul}")
    return {'objet': objet, 'phrase': f"Sauf erreur de notre part, la {regul} du bien situé {adresse} reste à payer :"}

def texte_regularisation_seule(loc, periodes, sommes, bailleur, niveau):
    """Documentation retirée de la version publique."""
    textes = textes_regularisation_seule(sommes, loc['adresse_complete'], niveau)
    lignes = '\n'.join(f"  - {a['libelle']} : {montant_fr(a['montant'])}" for a in periodes['ajustements'])
    if niveau == 1:
        fin = ("Nous vous remercions de bien vouloir régulariser cette situation dans les meilleurs délais, ou de nous "
               "contacter si vous rencontrez une difficulté passagère.")
    elif niveau == 2:
        fin = ("Nous vous demandons de bien vouloir régulariser cette situation sans délai. À défaut de retour de votre "
               "part, nous serons contraints d'engager une procédure de mise en demeure.")
    else:
        suite = textes_palier3(loc.get('regime_location'), loc.get('type_lot'), sommes)
        fin = '\n\n'.join(filter(None, ["Nous vous mettons en demeure de régler cette somme sous huit jours.",
                                        suite['phrase_commandement'], suite['phrase_fsl']]))
    corps = (f"Madame, Monsieur {loc['identite_complete']},\n\n{textes['phrase']}\n\n{lignes}\n"
             f"Total dû : {montant_fr(sommes['total_du'])}\n\n{fin}\n\nCordialement,\n{bailleur}")
    return f"{textes['objet']} — {loc['adresse_complete']}", corps

def contexte_restitution(detail, periodes, adresse=None, palier=1):
    """Documentation retirée de la version publique."""
    seule = restitution_seule(detail['sommes'])
    regul = (textes_regularisation_seule(detail['sommes'], adresse or '—', palier)
             if regularisation_seule(detail['sommes']) else None)
    return {'restitution_seule': seule, 'regul_seule': regul,
            'phrase_restitution': phrases_restitution(periodes['restitutions'], periodes)[0] if seule else ''}

def texte_restitution_seule(loc, periodes, bailleur):
    """Documentation retirée de la version publique."""
    phrase = '\n'.join(phrases_restitution(periodes['restitutions'], periodes))
    sujet = f"Somme à restituer — {loc['adresse_complete']}"
    corps = (f"Madame, Monsieur {loc['identite_complete']},\n\n{phrase}\n\n"
             f"Bien : {loc['adresse_complete']}\n\nCordialement,\n{bailleur}")
    return sujet, corps

def ajustements_du_depart(sommes):
    """Documentation retirée de la version publique."""
    lignes = []
    if sommes.get('parti') and sommes.get('credit'):
        lignes.append({'libelle': "Versé en trop sur vos loyers", 'montant': -sommes['credit']})
    regul = sommes.get('regularisation')
    if regul:

        nom = 'Régularisation' if regul.get('ecart_compte', regul['montant']) == regul['montant'] else 'Reste de la régularisation'
        lignes.append({'libelle': f"{nom} des charges de l'année {regul['annee']}", 'montant': regul['montant'],
                       'annee': regul['annee']})
    if sommes.get('depot_deduit'):
        depot = sommes['depot']
        libelle = ('Retenu sur votre dépôt de garantie de {}' if depot['rendu'] or depot['retenue_loyers'] > 0
                   else 'Dépôt de garantie de {}, conservé et déduit')
        lignes.append({'libelle': libelle.format(montant_fr(depot['depot'])), 'montant': -sommes['depot_deduit']})
    return lignes

def lignes_periodes_relance(detail):
    """Documentation retirée de la version publique."""
    sommes = detail['sommes']
    lignes = [{'mois': f['mois_facturation'], 'mois_libelle': mois_en_clair(f['mois_facturation']),
               'appele': f['appele_propre'],
               'encaisse': f['impute'], 'reste': f['reste_loyer']} for f in detail['flux_impayes']]
    return {'lignes': lignes, 'arriere': sommes['arriere_ouverture'],
            'loyers_charges': sommes['loyers_charges'], 'restitutions': sommes['restitutions_detail'],
            'total_restitution': sommes['total_restitution'], 'ajustements': ajustements_du_depart(sommes),
            'total': detail['montant_total_centimes']}

MESSAGE_AUCUNE_SOMME_DUE = "Aucune somme due : pas de lettre de relance."

def gardes_tva_relances(details):
    """Documentation retirée de la version publique."""
    citees = {i: [(mois_en_clair(f['mois_facturation']), f['id_transaction']) for f in d['flux_impayes']
                  if f.get('id_transaction')] for i, d in details.items()}
    citees = {i: c for i, c in citees.items() if c}
    if not citees:
        return {}
    with get_db_context() as conn:
        return garde_relances(conn, citees)

def aucune_somme_due(detail):
    """Documentation retirée de la version publique."""
    return detail['montant_total_centimes'] <= 0

@bp.route('/relances')
def relances_liste():
    lignes = get_impayes(avec_regul_retenue=True)
    ids_dossiers, chemin_dossiers, filtres_dossiers = perimetre_dossiers()
    if ids_dossiers is not None:
        lignes = [l for l in lignes if l['id_locataire'] in ids_dossiers]
    impayes = [l for l in lignes if l['montant_du'] > 0]

    today = date.today()
    gardes = gardes_tva_relances({imp['id_locataire']: get_montant_du_et_detail(imp['id_locataire']) for imp in impayes})
    for imp in impayes:
        id_loc = imp['id_locataire']
        imp['garde_tva'] = gardes.get(id_loc)
        calc = calculer_prochaine_relance(id_loc, today)
        imp['nb_relances'] = calc['nb_relances']
        imp['prochaine_relance_date'] = calc['prochaine_date']
        imp['prochaine_relance_disponible'] = calc['disponible']

        palier_info = get_palier_impaye(id_loc)
        imp['palier'] = palier_info
        if palier_info['contentieux_ouvert']:
            imp['contentieux_ouvert'] = get_contentieux_locataire(id_loc)
    return render_operations('relances_liste.html', impayes=impayes, regul_retenues=[l for l in lignes if l['montant_du'] <= 0],
                           chemin_dossiers=chemin_dossiers, filtres_dossiers=filtres_dossiers,
                           delais_relance=DELAIS_RELANCE,
                           paliers_impayes=PALIERS_IMPAYES)

@bp.route('/relances/<id_locataire>')
def relance_apercu(id_locataire):
    loc = get_locataire_pour_avis(id_locataire)
    if not loc: abort(404)

    palier_info = get_palier_impaye(id_locataire)
    palier_force = request.args.get('palier_force', type=int)

    if palier_info['palier'] == 4 and not palier_force:
        flash("Ce locataire est au palier 4 (Contentieux) — la relance simple n'est plus "
              "l'outil adapté. Consultez le dossier contentieux pour les actions à mener.",
              'warning')
        return redirect(url_for('locatif.contentieux_detail', id_locataire=id_locataire))

    detail = get_montant_du_et_detail(id_locataire)
    flux_impayes = detail['flux_impayes']
    montant_total = detail['montant_total_centimes']
    regul_retenue = detail['sommes']['regul_retenue']
    if aucune_somme_due(detail):

        return render_template('relance_apercu.html', loc=loc, aucune_somme=True, regul_retenue=regul_retenue,
                               message_aucune_somme=MESSAGE_AUCUNE_SOMME_DUE,
                               historique=historique_relances(id_locataire))
    sommes = detail['sommes']
    if sommes.get('depot_a_verifier'):

        return render_template('relance_apercu.html', loc=loc, depot_a_verifier=sommes['depot_a_verifier'], regul_retenue=regul_retenue,
                               historique=historique_relances(id_locataire))
    garde_tva = gardes_tva_relances({id_locataire: detail}).get(id_locataire)
    if garde_tva and garde_tva['bloquant']:

        return render_template('relance_apercu.html', loc=loc, garde_tva=garde_tva, regul_retenue=regul_retenue,
                               historique=historique_relances(id_locataire))
    today = date.today().strftime('%d/%m/%Y')
    periodes = lignes_periodes_relance(detail)
    calc = calculer_prochaine_relance(id_locataire)
    recommandation = {
        'palier': palier_info['palier'],
        'label': palier_info['label'],
        'motif': palier_info['motif'],
        'contentieux': palier_info['palier'] == 4,
        'disponible': calc['disponible'],
        'date': calc['prochaine_date'].strftime('%d/%m/%Y') if calc['prochaine_date'] else None,
    }
    if palier_force and 1 <= palier_force <= 4:

        palier_affiche = max(palier_force, palier_info['palier']) if palier_force < palier_info['palier'] else palier_force
    else:
        palier_affiche = palier_info['palier']
    depot = sommes.get('depot')
    return render_template('relance_apercu.html', loc=loc, garde_tva=garde_tva, regul_retenue=regul_retenue,
                           depot_non_enregistre=(sommes['depot_deduit'] if depot and not depot['enregistre'] else 0),
                           regul_a_verifier=(sommes.get('regularisation') or {}).get('a_verifier', ''),
                           flux_impayes=flux_impayes,
                           montant_total=montant_total, today=today,
                           periodes=periodes, **contexte_restitution(detail, periodes, loc['adresse_complete'], palier_affiche),
                           historique=historique_relances(id_locataire),
                           recommandation=recommandation,
                           palier=palier_affiche, palier_reel=palier_info['palier'],
                           paliers_impayes=PALIERS_IMPAYES,
                           avertissements_prescription=avertissements_prescription(
                               detail['sommes'], loc.get('regime_location'), type_lot=loc.get('type_lot')),
                           **textes_palier3(loc.get('regime_location'), loc.get('type_lot'), detail['sommes']))

@bp.route('/relances/<id_locataire>/pdf')
def relance_pdf(id_locataire):
    """Documentation retirée de la version publique."""
    from flask import current_app
    from pdf_service import calculer_code_verification, html_vers_pdf, generer_qr_authenticite, get_pdf_engine

    lu = get_montant_du_et_detail(id_locataire)
    garde_tva = gardes_tva_relances({id_locataire: lu}).get(id_locataire)
    if garde_tva and garde_tva['bloquant']:
        return Response(page_document_bloque(garde_tva['message']), status=409, mimetype='text/html')
    if lu['sommes'].get('depot_a_verifier'):
        return redirect(url_for('locatif.relance_apercu', id_locataire=id_locataire))

    if not get_pdf_engine():
        flash("Aucun moteur PDF installé. Exécutez : pip install weasyprint  ou  pip install xhtml2pdf", 'danger')
        return redirect(url_for('locatif.relance_apercu', id_locataire=id_locataire))

    loc = get_locataire_pour_avis(id_locataire)
    if not loc: abort(404)

    palier_info = get_palier_impaye(id_locataire)
    palier_force = request.args.get('palier_force', type=int)

    if palier_info['palier'] == 4 and not palier_force:
        flash("Ce locataire est au palier 4 (Contentieux) — la relance simple n'est plus "
              "l'outil adapté. Consultez le dossier contentieux pour les actions à mener.",
              'warning')
        return redirect(url_for('locatif.contentieux_detail', id_locataire=id_locataire))

    detail = get_montant_du_et_detail(id_locataire)
    flux_impayes = detail['flux_impayes']
    montant_total = detail['montant_total_centimes']
    if aucune_somme_due(detail):

        return redirect(url_for('locatif.relance_apercu', id_locataire=id_locataire))
    today_str = date.today().strftime('%d/%m/%Y')

    if palier_force and 1 <= palier_force <= 4:
        palier_affiche = max(palier_force, palier_info['palier']) if palier_force < palier_info['palier'] else palier_force
    else:
        palier_affiche = palier_info['palier']

    donnees_qr = {
        'type': 'relance',
        'id_locataire': id_locataire,
        'locataire': loc['identite_complete'],

        'montant_total': round(float(montant_total) / 100, 2),
        'nb_impayes': detail['sommes']['nb_mois'],
        'palier': palier_affiche,
        'date_generation': datetime.now().isoformat(),
    }
    base_url = request.url_root.rstrip('/')
    qr_base64 = generer_qr_authenticite(donnees_qr, current_app.secret_key, base_url)
    code_verification = calculer_code_verification(donnees_qr, current_app.secret_key)

    nom = f"Relance_{loc['identite_complete']}_{date.today().strftime('%Y-%m-%d')}.pdf".replace(' ', '_')
    periodes_lettre = lignes_periodes_relance(detail)
    return generer_pdf_depuis_template('relance_pdf.html', {
        'loc': loc, 'flux_impayes': flux_impayes,
        'periodes': periodes_lettre, **contexte_restitution(detail, periodes_lettre, loc.get('adresse_complete'), palier_affiche),
        'phrase_tva': garde_tva['phrase'] if garde_tva else None,
        'montant_total': montant_total, 'today': today_str,
        'palier': palier_affiche, 'paliers_impayes': PALIERS_IMPAYES,
        'qr_base64': qr_base64,
        'code_verification': code_verification,
        'mode_pdf': True,
        **textes_palier3(loc.get('regime_location'), loc.get('type_lot'), detail['sommes']),
    }, nom)

@bp.route('/relances/<id_locataire>/email', methods=['POST'])
def relance_email(id_locataire):
    """Documentation retirée de la version publique."""
    smtp = get_parametres_smtp()
    if not smtp['smtp_host'] or not smtp['smtp_user']:
        flash(smtp.get('envoi_desactive_motif') or 'Configurez d\'abord les paramètres SMTP (menu Paramètres).', 'warning')
        return redirect(url_for('locatif.relances_liste'))

    loc = get_locataire_pour_avis(id_locataire)
    if not loc or not loc['email_contact']:
        flash('Ce locataire n\'a pas d\'adresse email renseignée.', 'warning')
        return redirect(url_for('locatif.relances_liste'))

    detail = get_montant_du_et_detail(id_locataire)
    if aucune_somme_due(detail):

        flash(MESSAGE_AUCUNE_SOMME_DUE, 'warning')
        return redirect(url_for('locatif.relances_liste'))
    if detail['sommes'].get('depot_a_verifier'):
        flash(detail['sommes']['depot_a_verifier'], 'danger')
        return redirect(url_for('locatif.relance_apercu', id_locataire=id_locataire))

    garde_tva = gardes_tva_relances({id_locataire: detail}).get(id_locataire)
    if garde_tva and garde_tva['bloquant']:
        flash(garde_tva['message'], 'danger')
        return redirect(url_for('locatif.relance_apercu', id_locataire=id_locataire))
    flux_impayes = detail['flux_impayes']

    montant_total = cents_to_euros(detail['montant_total_centimes'])

    periodes = lignes_periodes_relance(detail)
    lignes_detail = lignes_detail_courriel(periodes)
    bailleur = f"{loc.get('representant_legal') or loc.get('nom_societe', '')}\n{loc.get('nom_societe', '')}"

    rel_faites = compter_relances(id_locataire)
    nb_relances = rel_faites['nb']

    if nb_relances > 0:
        derniere_relance = ({'date_communication': rel_faites['derniere_date']}
                            if rel_faites['derniere_date'] else None)
        if derniere_relance and derniere_relance['date_communication']:
            from datetime import datetime as _dt_relance
            try:
                d_derniere = _dt_relance.strptime(
                    derniere_relance['date_communication'][:10], '%Y-%m-%d').date()
                delta = (date.today() - d_derniere).days
                delai_requis = DELAIS_RELANCE.get(min(nb_relances, 2), 0)
                if delta < delai_requis:

                    palier_suivant_idx = min(nb_relances + 1, 3)
                    niveau_suivant = PALIERS_IMPAYES[palier_suivant_idx]['label']
                    prochaine = (d_derniere + timedelta(days=delai_requis)).strftime('%d/%m/%Y')
                    flash(f"Délai insuffisant pour passer au palier « {niveau_suivant} ». "
                          f"Dernière relance envoyée il y a {delta} jour(s), "
                          f"délai minimum requis : {delai_requis} jours. "
                          f"Prochaine relance possible le {prochaine}.",
                          'warning')
                    return redirect(url_for('locatif.relances_liste'))
            except (ValueError, TypeError):
                pass

    palier_info = get_palier_impaye(id_locataire)
    niveau_idx = min(palier_info['palier'] - 1, 2)
    niveau_label = PALIERS_IMPAYES[niveau_idx + 1]['label']
    id_modele_relance = ['relance_niveau1', 'relance_niveau2', 'relance_niveau3'][niveau_idx]
    contexte_relance = {
        'identite_complete': loc['identite_complete'],
        'adresse_complete':  loc['adresse_complete'],
        'montant_total':     f"{montant_total:.2f}",

        'montant_du':        montant_fr(detail['montant_total_centimes']).rsplit(None, 1)[0],

        'mois_facturation':  mois_du_courriel(flux_impayes, periodes),
        'lignes_detail':     lignes_detail,
        'bailleur':          bailleur,
        'nom_societe':       loc.get('nom_societe', ''),

        'representant_legal': loc.get('representant_legal') or '',
        **textes_palier3(loc.get('regime_location'), loc.get('type_lot'), detail['sommes']),
    }

    texte_dedie = texte_restitution_seule(loc, periodes, bailleur) if restitution_seule(detail['sommes']) else None
    if regularisation_seule(detail['sommes']):
        texte_dedie = texte_regularisation_seule(loc, periodes, detail['sommes'], bailleur, niveau_idx + 1)
    rendu_relance = None if texte_dedie else rendre_template_email(id_modele_relance, contexte_relance)
    if rendu_relance and rendu_relance.get('erreur'):

        flash(phrase_refus_envoi_modele(rendu_relance, avec_lien=True), 'danger')
        return redirect(url_for('locatif.relances_liste'))
    if texte_dedie:
        sujet, corps = texte_dedie
    elif rendu_relance:
        sujet = rendu_relance['sujet']
        corps  = rendu_relance['corps']
    else:

        if niveau_idx == 0:
            sujet = f"Rappel — Loyer impayé — {loc['adresse_complete']}"
            corps = (f"Madame, Monsieur {loc['identite_complete']},\n\n"
                     f"Sauf erreur de notre part, nous constatons un solde impayé de "
                     f"{montant_total:.2f} € pour le bien situé au {loc['adresse_complete']} :\n\n"
                     f"{lignes_detail}\n\nCordialement,\n{bailleur}")
        elif niveau_idx == 1:
            sujet = f"2ème relance — Loyer impayé — {loc['adresse_complete']}"
            corps = (f"Madame, Monsieur {loc['identite_complete']},\n\n"
                     f"Malgré notre précédente relance, le solde de {montant_total:.2f} € "
                     f"reste impayé pour le bien au {loc['adresse_complete']} :\n\n"
                     f"{lignes_detail}\n\nCordialement,\n{bailleur}")
        else:

            textes = textes_palier3(loc.get('regime_location'), loc.get('type_lot'), detail['sommes'])
            sujet = f"MISE EN DEMEURE — dernier avis — {loc['adresse_complete']}"
            lignes_clair = lignes_detail_courriel(periodes, en_clair=True)
            corps = (f"Madame, Monsieur {loc['identite_complete']},\n\n"
                     "Sauf erreur de notre part, la somme ci-dessous reste impayée.\n\n"
                     f"Montant total dû : {montant_fr(detail['montant_total_centimes'])}\n"
                     f"Bien : {loc['adresse_complete']}\n{lignes_clair}\n\n"
                     "Nous vous mettons en demeure de régler cette somme sous huit jours.\n\n"
                     f"{textes['phrase_commandement']}\n\n"
                     + (f"{textes['phrase_fsl']}\n\n" if textes['phrase_fsl'] else "")
                     + f"{bailleur}")

    try:
        msg = MIMEMultipart()
        msg['From']    = smtp['smtp_from'] or smtp['smtp_user']
        msg['To']      = loc['email_contact']
        msg['Subject'] = sujet
        msg.attach(MIMEText(corps, 'plain', 'utf-8'))

        with smtplib.SMTP(smtp['smtp_host'], int(smtp['smtp_port'] or 587)) as srv:
            srv.ehlo()
            srv.starttls()
            srv.login(smtp['smtp_user'], smtp.get('smtp_password') or smtp.get('smtp_mdp', ''))
            srv.sendmail(msg['From'], msg['To'], msg.as_string())

        ajouter_communication(
            id_locataire=id_locataire,
            type_communication='Relance email',
            objet=sujet,
            contenu=corps,
            destinataire=loc['email_contact'],
            envoye_par=smtp['smtp_from'] or smtp['smtp_user'],
            date_communication=date.today().isoformat(),
            statut='Envoyé',
        )
        flash(f'Email envoyé à {loc["email_contact"]} ({niveau_label}).', 'success')

        contentieux_ouvert = get_contentieux_locataire(id_locataire)
        if contentieux_ouvert:
            ajouter_action_contentieux(
                contentieux_ouvert['id_contentieux'],
                'Relance email envoyée',
                f'{niveau_label} envoyée — montant dû : {montant_total:.2f} €'
            )

    except smtplib.SMTPAuthenticationError:
        flash("Échec authentification email. Vérifiez les paramètres SMTP.", 'danger')
    except smtplib.SMTPRecipientsRefused:
        flash("Adresse email du destinataire refusée.", 'danger')
    except smtplib.SMTPException as e:
        logging.warning(f"Erreur SMTP temporaire relance {id_locataire} : {type(e).__name__}")
        flash("Erreur temporaire d'envoi. Réessayez dans quelques instants.", 'warning')
    except Exception as e:
        logging.critical(f"Erreur inattendue envoi relance {id_locataire} : {e}", exc_info=True)
        flash("Erreur système lors de l'envoi.", 'danger')

    return redirect(url_for('locatif.relances_liste'))
