"""Documentation retirée de la version publique."""
from urllib.parse import urlsplit

from services.carte_interne import est_carte_interne, verification_carte_interne

from flask import abort, flash, g, redirect, render_template as flask_render_template, request, url_for

VUES = {
    'flux_liste.html': ('Loyers et paiements', 'flux.flux_liste'),
    'flux_form.html': ('Paiement', 'flux.flux_liste'),
    'flux_paiement.html': ('Enregistrer un paiement', 'flux.flux_liste'),
    'flux_generer.html': ('Générer les loyers — tous dossiers éligibles', 'flux.flux_liste'),
    'depenses_liste.html': ('Dépenses', 'depenses.depenses_liste'),
    'depense_form.html': ('Dépense', 'depenses.depenses_liste'),
    'quittances_liste.html': ('Quittances — tous dossiers', 'flux.quittances_liste'),
    'quittance_envoyer.html': ('Envoyer le document', 'flux.quittances_liste'),
    'quittances_envoyer_mois.html': ('Envoi de quittances — tous dossiers éligibles', 'flux.quittances_liste'),
    'quittance_importee_form.html': ('Importer une quittance', 'flux.quittances_liste'),
    'versement_gestionnaire_form.html': ('Versement gestionnaire', 'flux.gestion_deleguee_synthese'),
    'gestion_deleguee_synthese.html': ('Gestion déléguée — ensemble des biens éligibles', 'flux.gestion_deleguee_synthese'),
    'avis_liste.html': ('Avis d’échéance — tous dossiers éligibles', 'locatif.avis_liste'),
    'avis_envoyer_mois.html': ('Envoi des avis — tous dossiers éligibles', 'locatif.avis_liste'),
    'relances_liste.html': ('Relances — tous dossiers éligibles', 'locatif.relances_liste'),
    'revision_liste.html': ('Révisions — tous dossiers éligibles', 'locatif.revision_liste'),
    'revision_manuelle.html': ('Saisir une révision', 'locatif.revision_liste'),
    'revision_appliquer_tous.html': ('Révisions en masse — dossiers éligibles', 'locatif.revision_liste'),
    'regularisation_liste.html': ('Régularisations — tous dossiers', 'locatif.regularisation_liste'),
    'regularisation_form.html': ('Régularisation des charges', 'locatif.regularisation_liste'),
    'regularisation_guide.html': ('Régularisation guidée — tous dossiers éligibles', 'locatif.regularisation_liste'),
    'regularisation_guide_resume.html': ('Résultat des régularisations', 'locatif.regularisation_liste'),
    'regularisation_rapprochement.html': ('Rapprochement de la régularisation', 'locatif.regularisation_liste'),
    'regularisation_paiement.html': ('Paiement de la régularisation', 'locatif.regularisation_liste'),
    'dg_liste.html': ('Dépôts de garantie — tous dossiers', 'locatif.dg_liste'),
    'dg_restitution_form.html': ('Restitution du dépôt', 'locatif.dg_liste'),
    'conges_liste.html': ('Congés — tous dossiers', 'locatif.conges_liste'),
    'conge_detail.html': ('Suivi du congé', 'locatif.conges_liste'),
    'contentieux_liste.html': ('Contentieux — tous dossiers', 'locatif.contentieux_liste'),
    'contentieux_detail.html': ('Dossier contentieux', 'locatif.contentieux_liste'),
    'rapports.html': ('Rapports — choisir le périmètre', 'locatif.rapports_liste'),
    'indices_hub.html': ('Indices — référentiel commun', 'juridique.indices_hub'),
    'indices_irl.html': ('Indices IRL — référentiel commun', 'juridique.indices_irl'),
    'indices_irl_import_apercu.html': ('Vérifier l’import IRL — référentiel commun', 'juridique.indices_irl'),
    'indices_commerciaux.html': ('Indices commerciaux — référentiel commun', 'locatif.indices_commerciaux_liste'),
}

FORMULAIRES_EDITION = {
    'flux_form.html', 'flux_paiement.html', 'depense_form.html',
    'versement_gestionnaire_form.html', 'quittance_importee_form.html',
    'regularisation_form.html', 'dg_restitution_form.html',
    'revision_manuelle.html', 'regularisation_paiement.html',
}

def _choix(lignes, cle, valeur):
    return next((dict(ligne) for ligne in (lignes or [])
                 if str(ligne.get(cle) or '') == str(valeur or '') and valeur), {})

def perimetre_dossiers():
    """Documentation retirée de la version publique."""
    from database import fetchall, fetchone
    filtres = {k: request.args.get(k, '').strip()
               for k in ('societe', 'bien', 'locataire') if request.args.get(k)}
    if not filtres:
        return None, [], {}
    chemin = []
    for nom, sql, champ in (
        ('societe', 'SELECT nom_societe FROM societes WHERE id_societe=?', 'nom_societe'),
        ('bien', 'SELECT adresse_complete FROM biens WHERE id_bien=?', 'adresse_complete'),
        ('locataire', 'SELECT identite_complete FROM locataires WHERE id_locataire=?', 'identite_complete'),
    ):
        if nom in filtres:
            row = fetchone(sql, (filtres[nom],))
            if not row:
                abort(404)
            chemin.append((row.get(champ) or filtres[nom]) + ' · ' + filtres[nom])
    rows = fetchall('''SELECT l.id_locataire FROM locataires l
                      LEFT JOIN biens b ON b.id_bien=l.id_bien_affecte
                      WHERE (?='' OR b.id_societe=?) AND (?='' OR b.id_bien=?)
                        AND (?='' OR l.id_locataire=?)''',
                    tuple(v for k in ('societe', 'bien', 'locataire')
                          for v in (filtres.get(k, ''), filtres.get(k, ''))))
    return {r['id_locataire'] for r in rows}, chemin, filtres

def render_operations(template, **ctx):
    if template not in VUES:
        return flask_render_template(template, **ctx)
    titre, liste = VUES[template]
    if ctx.get('filtres_dossiers'):
        titre = titre.split(' — ')[0]
    if ctx.get('dossier_quittances'):
        titre = 'Quittances du dossier'
        ctx['loc'] = ctx['dossier_quittances']
    fixe = {}
    chemin = list(ctx.get('chemin_dossiers', []))

    for collection, cle, filtre, label, param in (
        ('societes', 'id_societe', 'filtre_societe', 'nom_societe', 'societe'),
        ('biens', 'id_bien', 'filtre_bien', 'adresse_complete', 'bien'),
        ('locataires', 'id_locataire', 'filtre_loc', 'identite_complete', 'locataire'),
    ):
        objet = _choix(ctx.get(collection), cle, ctx.get(filtre))
        if objet:
            chemin.append(objet.get(label) or objet[cle])
            fixe[param] = objet[cle]

    objet = next((ctx[k] for k in ('loc', 'transaction', 'depense', 'reg', 't')
                  if isinstance(ctx.get(k), dict) and ctx[k]), {})
    if isinstance(ctx.get('flux'), dict):
        objet = ctx['flux']
    if not objet and ctx.get('pre_loc'):
        objet = _choix(ctx.get('locataires'), 'id_locataire', ctx['pre_loc'])
    if objet:
        for cle in ('nom_societe', 'adresse_complete', 'identite_complete'):
            if objet.get(cle) and objet[cle] not in chemin:
                chemin.append(objet[cle])
        if objet.get('id_locataire'):
            chemin.append('Dossier ' + objet['id_locataire'])
        elif objet.get('id_depense'):
            chemin.append(objet['id_depense'])

    periode = (ctx.get('mois') or ctx.get('annee') or ctx.get('pre_annee')
               or ctx.get('filtre_annee') or objet.get('mois_facturation') or '')
    if template == 'flux_liste.html':
        debut, fin = ctx.get('filtre_mois_debut'), ctx.get('filtre_mois_fin')
        periode = f"{debut or 'Début'} → {fin or 'aujourd’hui et au-delà'}" if debut or fin else 'Toutes périodes'
    retour_args = {}
    if liste == 'flux.flux_liste' and objet.get('id_locataire'):
        retour_args['locataire'] = objet['id_locataire']
    if liste == 'depenses.depenses_liste' and objet.get('id_societe'):
        retour_args['id_societe'] = objet['id_societe']
        if objet.get('id_bien'):
            retour_args['id_bien'] = objet['id_bien']
    if liste == 'locatif.regularisation_liste' and periode:
        retour_args['annee'] = periode
    retour = url_for(liste, **retour_args)

    propose = request.form.get('retour_liste') or request.args.get('retour_liste', '')
    parsed = urlsplit(propose)
    if propose.startswith('/') and not parsed.netloc and not parsed.scheme and parsed.path == url_for(liste):
        retour = propose
    elif request.endpoint == liste:
        carte = getattr(g, 'retour_carte', None)
        retour = carte.get('url', '') if carte else ''
    ctx.setdefault('fiche_mode', 'edition' if template in FORMULAIRES_EDITION else 'lecture')
    ctx.setdefault('fiche_contexte', {'titre': titre, 'chemin': chemin,
                                    'periode': str(periode), 'retour_url': retour,
                                    'retour_libelle': 'Retour à la liste' if request.endpoint != liste else 'Retour à la carte'})
    carte = getattr(g, 'retour_carte', None) or {}
    valeurs = ctx.get('saisie') or ctx.get('form') or objet
    id_loc = (valeurs.get('id_locataire') or ctx.get('pre_loc')
              or (carte.get('parent') if template == 'flux_form.html' else ''))
    id_soc = valeurs.get('id_societe') or ctx.get('pre_societe')
    id_bien = valeurs.get('id_bien') or ctx.get('pre_bien')
    ctx['vc02_cibles'] = {}
    for cle, valeur, collection, label in (
        ('id_locataire', id_loc, 'locataires', 'identite_complete'),
        ('id_societe', id_soc, 'societes', 'nom_societe'),
        ('id_bien', id_bien, 'biens', 'adresse_complete'),
    ):
        connu = _choix(ctx.get(collection), cle, valeur)
        if connu:
            ctx['vc02_cibles'][cle] = (connu.get(label) or valeur) + ' · ' + valeur
    if template == 'regularisation_form.html':
        saisie = dict(ctx.get('saisie') or {})

        for nom in ('saisie_source_loc', 'saisie_source_annee', 'id_syndic_charge',
                    'id_gestionnaire_charge', 'fiche_vide_signalee'):
            if nom in ctx:
                saisie[nom] = ctx[nom]
        ctx['vc02_resynchroniser'] = [nom for nom in request.form
                                      if nom in saisie and str(saisie[nom]) != request.form[nom]]
        ctx['vc02_rejouer_ventilation'] = any(
            nom in ctx['vc02_resynchroniser'] for nom in ('saisie_source_loc', 'saisie_source_annee'))
    ctx['vc02_filtres_fixes'] = fixe
    ctx['vc02_retour_liste'] = retour

    if request.method == 'GET':
        ctx.setdefault('carte_etat_saisie', 'propre')
    elif template in FORMULAIRES_EDITION and 'carte_etat_saisie' not in ctx:
        raise RuntimeError('État serveur explicite manquant pour ' + template)
    from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation
    if est_navigation_unifiee() and ctx.get('carte_etat_saisie') in ('refus', 'confirmation', 'a_verifier'):
        etat = ctx['carte_etat_saisie']
        if etat == 'a_verifier':
            return reponse_navigation(etat, destination=ctx.get('carte_verification_url') or retour or url_for(liste),
                messages=[MESSAGE_RESULTAT_A_VERIFIER])
        return reponse_navigation(etat, formulaire_html=flask_render_template(template, **ctx))
    if ctx.get('carte_etat_saisie') == 'a_verifier':
        if not ctx.get('carte_verification_url'):
            ctx['carte_verification_url'] = retour or url_for(liste)
        if est_carte_interne():
            action_url = url_for(request.endpoint, **(request.view_args or {}))
            return verification_carte_interne(
                ctx.get('carte_formulaire') or template.removesuffix('.html') + '-' + action_url, action_url,
                MESSAGE_RESULTAT_A_VERIFIER, ctx['carte_verification_url'])
    return flask_render_template(template, **ctx)

MESSAGE_RESULTAT_A_VERIFIER = (
    "Résultat à vérifier : l'opération peut être enregistrée en tout ou partie. "
    "Consultez les données enregistrées avant toute nouvelle saisie. "
    "Ne renvoyez pas ce formulaire pour répéter l'opération.")

def flash_resultat_a_verifier():
    """Documentation retirée de la version publique."""
    if not est_carte_interne():
        flash(MESSAGE_RESULTAT_A_VERIFIER, 'warning')

def _phrase_trimestre_a_cheval(refus, id_locataire, annee, trimestre):
    """Documentation retirée de la version publique."""
    from markupsafe import Markup
    from db.point_de_reprise import date_reprise_fr
    from db.quittances_presentation import mois_du_trimestre, mois_en_lettres
    reprise = refus['mois_reprise']
    mois_trimestre = mois_du_trimestre(annee, trimestre)
    suivis = [m for m in mois_trimestre if m >= reprise]
    if not suivis or reprise <= mois_trimestre[0]:
        return None
    liens = Markup(', ').join(
        Markup('<a href="{}">{}</a>').format(
            url_for('flux.quittance_a_la_demande', id_locataire=id_locataire, type_periode='mensuelle', mois=m),
            mois_en_lettres(m))
        for m in suivis)
    return Markup('Trimestre à cheval sur le point de reprise ({}) : une quittance ne peut pas certifier un mois que le '
                  'logiciel ne suit pas. Éditez les quittances mensuelles des mois suivis : {}. ').format(
                      date_reprise_fr(reprise), liens)

def phrase_refus_document(refus, id_locataire, trimestre=None):
    """Documentation retirée de la version publique."""
    from markupsafe import Markup, escape
    if refus.get('versement_futur'):
        return escape(refus['message'])
    url_fiche = url_for('locataires.locataires_modifier', id_locataire=id_locataire,
                        _anchor='accordion-documents-niveau3')
    tete = _phrase_trimestre_a_cheval(refus, id_locataire, *trimestre) if trimestre else None
    morceaux = [tete if tete is not None else Markup('{} ').format(refus['message'])]
    if refus['pieces']:
        liens = Markup(', ').join(
            Markup('<a href="{}">{}</a>').format(
                url_for('documents.documents_telecharger_niveau3', id_document=p['id_document']), p['nom'])
            for p in refus['pieces'])
        morceaux.append(Markup('Pièce de la direction déjà jointe : {}. ').format(liens))
    morceaux.append(Markup('<a href="{}">Joindre le document de la direction à la fiche du locataire</a>.').format(url_fiche))
    return Markup('').join(morceaux)

def flash_refus_document(refus, id_locataire, trimestre=None):
    """Documentation retirée de la version publique."""
    flash(phrase_refus_document(refus, id_locataire, trimestre), 'warning')

def _refuser_document_taux_tva_invalide(t):
    """Documentation retirée de la version publique."""
    from db.quittances_presentation import MESSAGE_DOCUMENT_TAUX_INVALIDE, document_a_taux_tva_invalide
    if not document_a_taux_tva_invalide(t):
        return None
    flash(MESSAGE_DOCUMENT_TAUX_INVALIDE, 'danger')
    return redirect(url_for('flux.quittances_liste', id_locataire=t.get('id_locataire')))
