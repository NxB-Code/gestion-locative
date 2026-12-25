"""Documentation retirée de la version publique."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from db import ca3_deposees as tva
from db import journal_clotures as jc
from db import tva_exigibilite
from db import tva_factures_tiers as tft
from db import tva_omissions as tva_om
from db.core import get_db_context
from db.fiscal.tva_lmnp import points_tva_des_loyers
from db.tva_periodicite import periodicite_proposee, periodicite_tva
from services import controle_tva as ct
from services import regularisation_tva as rt
from services import import_balance as ib
from services.refus_metier import message_pour_utilisateur

bp = Blueprint('tva_controle', __name__, url_prefix='/tva')

LIBELLES_PERIODICITE = {'mensuelle': 'mensuelle', 'trimestrielle': 'trimestrielle', 'annuelle': 'annuelle'}

def _concernee(societe, conn=None):
    """Documentation retirée de la version publique."""
    return tva_exigibilite.societe_concernee_tva(societe, conn)

def _contexte(conn, valeurs, apres_refus=False):
    """Documentation retirée de la version publique."""
    societes = tva.societes(conn)
    demandee = (valeurs.get('societe') or '').strip()
    societe = next((s for s in societes if s['id_societe'] == demandee), None)

    refusee = bool(demandee) and societe is None and not apres_refus
    if societe is None and not apres_refus and not demandee:
        societe = next((s for s in societes if _concernee(s, conn)), societes[0] if societes else None)
    exercices = tva.exercices_de(conn, societe['id_societe']) if societe else []
    voulu = (valeurs.get('exercice') or '').strip()
    exercice = next((e for e in exercices if e['id_exercice'] == voulu), exercices[0] if exercices else None)
    return {'societes': societes, 'societe': societe, 'id_societe': societe['id_societe'] if societe else '',
            'concernee': bool(societe) and _concernee(societe, conn), 'exercices': exercices, 'exercice': exercice,
            'societe_refusee': refusee}

def _exercice_choisi(conn, id_societe, valeurs):
    """Documentation retirée de la version publique."""
    voulu = (valeurs.get('exercice') or '').strip()
    if voulu and any(e['id_exercice'] == voulu for e in tva.exercices_de(conn, id_societe)):
        return {'exercice': voulu}
    return {}

def _periodicite(conn, id_societe):
    """Documentation retirée de la version publique."""
    return periodicite_tva(id_societe, conn), periodicite_proposee(id_societe, conn)

def _lien_issue(issue, id_societe, exercice=None):
    """Documentation retirée de la version publique."""
    if not issue:
        return None
    genre = issue.get('type')
    ex = {'exercice': exercice} if exercice else {}
    if genre == 'rectifier_ca3':
        return url_for('tva_controle.ca3', societe=id_societe, rectifie=issue['id'], **ex), 'Rectifier cette CA3'
    if genre == 'remplacer_comptabilisee':
        return url_for('tva_controle.comptabilisee', societe=id_societe, remplace=issue['id'], **ex), 'Remplacer cette ligne'
    if genre in ('ressaisir_ca3', 'ressaisir_comptabilisee'):
        ecran = 'tva_controle.ca3' if genre == 'ressaisir_ca3' else 'tva_controle.comptabilisee'
        return url_for(ecran, societe=id_societe, periode_debut=issue['debut'], periode_fin=issue['fin'], **ex), \
            'Saisir de nouveau cette période'
    if genre == 'annuler_ca3':
        return url_for('tva_controle.ca3', societe=id_societe, _anchor='ligne-ca3-%d' % issue['id'], **ex), 'Annuler cette CA3'
    if genre == 'societe_archivee':
        return url_for('societes.societes_modifier', id_societe=issue['id']), 'Ouvrir la fiche de la société'

    if genre == 'exercice':
        return url_for('comptabilite.socle_comptes_exercices'), 'Ouvrir « Comptes et exercices »'
    if genre == 'fiche_assujetti':
        return url_for('societes.societes_modifier', id_societe=issue['id']) + '#assujetti_tva', 'Ouvrir la fiche de la société'
    if genre == 'fiche_periodicite':
        return url_for('societes.societes_modifier', id_societe=issue['id']) + '#periodicite_tva', 'Régler la périodicité sur la fiche'
    if genre == 'saisir_ca3':
        return url_for('tva_controle.ca3', societe=id_societe, periode_debut=issue['debut'], periode_fin=issue['fin'], **ex), \
            'Saisir cette CA3 au registre'
    if genre == 'voir_omission':
        return url_for('tva_controle.omissions', societe=id_societe, _anchor='ligne-%d' % issue['id'], **ex), 'Voir cette ligne'
    if genre == 'annuler_prelevement':
        return url_for('tva_controle.prelevements', societe=id_societe, _anchor='prelevement-%d' % issue['id'], **ex), \
            'Voir ce prélèvement'
    return None

def _rendre(gabarit, ctx, status=200, erreur=None, issue=None, **donnees):
    exercice = ctx['exercice']['id_exercice'] if ctx.get('exercice') else None
    return render_template(gabarit, ctx=ctx, erreur=erreur, lien_issue=_lien_issue(issue, ctx['id_societe'], exercice),
                           euros=ib.euros, date_fr=ib.date_fr, **donnees), status

def _periode_proposee(conn, ctx):
    """Documentation retirée de la version publique."""
    if not ctx['exercice']:
        return '', ''
    periodicite = periodicite_tva(ctx['id_societe'], conn)

    saisies = {(c['periode_debut'], c['periode_fin']) for c in ct.ca3_en_vigueur(tva.ca3_de(conn, ctx['id_societe']))}
    for debut, fin in ct.periodes_attendues(ctx['exercice'], periodicite):
        if (debut, fin) not in saisies:
            return debut, fin
    return '', ''

def _points_des_loyers(ctx):
    """Documentation retirée de la version publique."""
    points = points_tva_des_loyers(int(ctx['exercice']['date_fin'][:4]), ctx['id_societe'])
    if points is not None and tva_exigibilite.exigibilite_tva(ctx['id_societe']) == 'debits':
        points = {**points, 'provisions_negatives': []}
    return points

@bp.route('/controle', methods=['GET'])
def controle():
    with get_db_context() as conn:
        ctx = _contexte(conn, request.args)
        resultat, periodicite, proposition, points_des_loyers = None, None, None, None
        if ctx['concernee'] and ctx['exercice']:
            periodicite, proposition = _periodicite(conn, ctx['id_societe'])
            resultat = ct.controle_exercice(
                ctx['exercice'], periodicite, tva.comptabilisees_de(conn, ctx['id_societe']),
                tva.ca3_de(conn, ctx['id_societe']), tva.prelevements_de(conn, ctx['id_societe']))
            points_des_loyers = _points_des_loyers(ctx)
        elif ctx['concernee']:
            periodicite, proposition = _periodicite(conn, ctx['id_societe'])
        return _rendre('tva_controle.html', ctx, resultat=resultat, periodicite=periodicite, proposition=proposition,
                       points_des_loyers=points_des_loyers)

CHAMPS_FORMULAIRE_CA3 = ('periode_debut', 'periode_fin', 'tva_collectee', 'tva_deductible', 'credit_impute', 'net_a_payer',
                         'credit_a_reporter', 'date_depot', 'reference')

CLES_LIGNES_CA3 = tuple(cle for cle, _nom in tva.LIGNES_CA3)

def _champs_ca3_vides():
    """Documentation retirée de la version publique."""
    champs = {c: '' for c in CHAMPS_FORMULAIRE_CA3}
    champs.update({'credit_impute': '0', 'credit_a_reporter': '0'})
    champs.update({cle: '0' for cle in CLES_LIGNES_CA3})
    return champs

def _champs_ca3_depuis(ligne):
    """Documentation retirée de la version publique."""
    return {**{cle: ('' if ligne.get(cle + '_euros') is None else str(ligne[cle + '_euros'])) for cle in CLES_LIGNES_CA3},
            **{'periode_debut': ligne['periode_debut'], 'periode_fin': ligne['periode_fin'],
            'tva_collectee': str(ligne['tva_collectee_euros']), 'tva_deductible': str(ligne['tva_deductible_euros']),
            'credit_impute': str(ligne['credit_impute_euros']), 'net_a_payer': str(ligne['net_a_payer_euros']),
            'credit_a_reporter': str(ligne['credit_a_reporter_euros']), 'date_depot': ligne['date_depot'],
            'reference': ligne['reference']}}

def _etat_des_lignes(lignes):
    """Documentation retirée de la version publique."""
    derniere = {}
    for ligne in lignes:
        cle = (ligne['periode_debut'], ligne['periode_fin'])
        if cle not in derniere or ligne['id'] > derniere[cle]['id']:
            derniere[cle] = ligne
    en_vigueur = {l['id'] for l in derniere.values() if l['annule_id'] is None}
    return en_vigueur, {l['annule_id'] for l in lignes if l['annule_id'] is not None}

def _liberee_par(conn, id_societe, lignes, identifiant):
    """Documentation retirée de la version publique."""
    ligne = next((l for l in lignes if l['id'] == identifiant), None)
    if ligne is None:
        return {}
    parametres = {'periode_debut': ligne['periode_debut'], 'periode_fin': ligne['periode_fin']}
    exercice = next((e for e in tva.exercices_de(conn, id_societe) if ct.dans_exercice(e, ligne['periode_fin'])), None)
    if exercice:
        parametres['exercice'] = exercice['id_exercice']
    return parametres

def _rendre_ca3(conn, ctx, champs, rectifie_id, status=200, erreur=None, issue=None, annulation=None):
    lignes = tva.ca3_de(conn, ctx['id_societe']) if ctx['id_societe'] else []
    en_vigueur, annulees = _etat_des_lignes(lignes)
    incoherentes = {l['id']: tva.incoherences_ca3(l) for l in lignes if l['id'] in en_vigueur and tva.ca3_incoherente(l)}
    return _rendre('tva_ca3.html', ctx, status, erreur, issue, champs=champs, rectifie_id=rectifie_id, lignes=lignes,
                   ids_en_vigueur=en_vigueur, ids_annules=annulees, ids_incoherents=incoherentes,
                   annulation=annulation or {'id': '', 'motif': ''},
                   libelles_champs=dict(tva.CHAMPS_CA3), lignes_ca3=tva.LIGNES_CA3,
                   libelles_lignes=dict(tva.LIGNES_CA3), periodicite=periodicite_tva(ctx['id_societe'], conn))

@bp.route('/ca3', methods=['GET', 'POST'])
def ca3():
    if request.method == 'GET':
        with get_db_context() as conn:
            ctx = _contexte(conn, request.args)
            champs, rectifie_id = _champs_ca3_vides(), ''
            cible = (request.args.get('rectifie') or '').strip()
            ligne = next((l for l in tva.ca3_de(conn, ctx['id_societe']) if str(l['id']) == cible), None) if cible else None
            if ligne:
                champs, rectifie_id = _champs_ca3_depuis(ligne), str(ligne['id'])
            else:
                debut, fin = (request.args.get('periode_debut') or '').strip(), (request.args.get('periode_fin') or '').strip()
                if not (debut and fin):
                    debut, fin = _periode_proposee(conn, ctx)
                champs['periode_debut'], champs['periode_fin'] = debut, fin
            return _rendre_ca3(conn, ctx, champs, rectifie_id)
    id_societe = (request.form.get('societe') or '').strip()
    if (request.form.get('geste') or '').strip() == 'annuler':
        annulation = {'id': (request.form.get('id_ligne') or '').strip(), 'motif': (request.form.get('motif') or '').strip()}
        try:
            with get_db_context(commit=True) as conn:
                nouveau = tva.annuler_ca3(conn, id_societe, annulation['id'], annulation['motif'])
                liberee = {**_exercice_choisi(conn, id_societe, request.form),
                           **_liberee_par(conn, id_societe, tva.ca3_de(conn, id_societe), nouveau)}
        except tva.TvaSaisieInvalide as refus:
            with get_db_context() as conn:
                return _rendre_ca3(conn, _contexte(conn, request.form, apres_refus=True), _champs_ca3_vides(), '', refus.statut,
                                   message_pour_utilisateur(refus), refus.issue, annulation)
        flash("CA3 annulée : elle ne compte plus, sa trace reste dans la liste. Vous pouvez saisir de nouveau la période.",
              'success')
        return redirect(url_for('tva_controle.ca3', societe=id_societe, **liberee))
    champs = {c: (request.form.get(c) or '').strip() for c in CHAMPS_FORMULAIRE_CA3}
    champs.update({cle: (request.form.get(cle) or '').strip() for cle in CLES_LIGNES_CA3})
    rectifie_id = (request.form.get('rectifie_id') or '').strip()
    avertissements = []
    try:

        absentes = [nom for cle, nom in tva.LIGNES_CA3 if cle not in request.form]
        if absentes:
            raise tva.TvaSaisieInvalide(
                "Une ou plusieurs lignes n'ont pas été envoyées : relisez la pièce, complétez ci-dessous la ou les lignes restées "
                "vides, puis enregistrez.", {'type': 'recharger'})
        with get_db_context(commit=True) as conn:
            identifiant = tva.saisir_ca3(conn, id_societe, champs, rectifie_id or None)
            avertissements = tva.avertissements_ca3(conn, identifiant)
            choisi = _exercice_choisi(conn, id_societe, request.form)
    except tva.TvaSaisieInvalide as refus:
        with get_db_context() as conn:
            return _rendre_ca3(conn, _contexte(conn, request.form, apres_refus=True), champs, rectifie_id, refus.statut,
                               message_pour_utilisateur(refus), refus.issue)
    flash("CA3 rectifiée : la nouvelle ligne fait foi, l'ancienne reste dans l'historique." if rectifie_id
          else "CA3 enregistrée.", 'success')
    for avertissement in avertissements:
        flash(avertissement, 'warning')
    return redirect(url_for('tva_controle.ca3', societe=id_societe, **choisi))

CHAMPS_FORMULAIRE_COMPTABILISEE = ('periode_debut', 'periode_fin', 'collectee', 'deductible', 'origine')

def _texte_euros(centimes):
    """Documentation retirée de la version publique."""
    return '%d,%02d' % divmod(centimes, 100)

def _rendre_comptabilisee(conn, ctx, champs, remplace_id, status=200, erreur=None, issue=None, annulation=None):
    lignes = tva.comptabilisees_de(conn, ctx['id_societe']) if ctx['id_societe'] else []
    en_vigueur, annulees = _etat_des_lignes(lignes)
    return _rendre('tva_comptabilisee.html', ctx, status, erreur, issue, champs=champs, remplace_id=remplace_id,
                   lignes=lignes, ids_en_vigueur=en_vigueur, ids_annules=annulees,
                   annulation=annulation or {'id': '', 'motif': ''})

@bp.route('/comptabilisee', methods=['GET', 'POST'])
def comptabilisee():
    if request.method == 'GET':
        with get_db_context() as conn:
            ctx = _contexte(conn, request.args)
            champs, remplace_id = {c: '' for c in CHAMPS_FORMULAIRE_COMPTABILISEE}, ''
            cible = (request.args.get('remplace') or '').strip()
            ligne = next((l for l in tva.comptabilisees_de(conn, ctx['id_societe']) if str(l['id']) == cible), None) \
                if cible else None
            if ligne:
                champs = {'periode_debut': ligne['periode_debut'], 'periode_fin': ligne['periode_fin'],
                          'collectee': _texte_euros(ligne['collectee_centimes']),
                          'deductible': _texte_euros(ligne['deductible_centimes']),
                          'origine': ligne['origine']}
                remplace_id = str(ligne['id'])
            else:
                champs['periode_debut'] = (request.args.get('periode_debut') or '').strip()
                champs['periode_fin'] = (request.args.get('periode_fin') or '').strip()
            return _rendre_comptabilisee(conn, ctx, champs, remplace_id)
    id_societe = (request.form.get('societe') or '').strip()
    if (request.form.get('geste') or '').strip() == 'annuler':
        annulation = {'id': (request.form.get('id_ligne') or '').strip(), 'motif': (request.form.get('motif') or '').strip()}
        try:
            with get_db_context(commit=True) as conn:
                nouveau = tva.annuler_comptabilisee(conn, id_societe, annulation['id'], annulation['motif'])
                liberee = {**_exercice_choisi(conn, id_societe, request.form),
                           **_liberee_par(conn, id_societe, tva.comptabilisees_de(conn, id_societe), nouveau)}
        except tva.TvaSaisieInvalide as refus:
            with get_db_context() as conn:
                return _rendre_comptabilisee(conn, _contexte(conn, request.form, apres_refus=True), {c: '' for c in CHAMPS_FORMULAIRE_COMPTABILISEE},
                                             '', refus.statut, message_pour_utilisateur(refus), refus.issue, annulation)
        flash("TVA comptabilisée annulée : elle ne compte plus, sa trace reste dans la liste. Vous pouvez saisir de nouveau "
              "la période.", 'success')
        return redirect(url_for('tva_controle.comptabilisee', societe=id_societe, **liberee))
    champs = {c: (request.form.get(c) or '').strip() for c in CHAMPS_FORMULAIRE_COMPTABILISEE}
    remplace_id = (request.form.get('remplace_id') or '').strip()
    try:
        with get_db_context(commit=True) as conn:
            tva.saisir_comptabilisee(conn, id_societe, champs, remplace_id or None)
            choisi = _exercice_choisi(conn, id_societe, request.form)
    except tva.TvaSaisieInvalide as refus:
        with get_db_context() as conn:
            return _rendre_comptabilisee(conn, _contexte(conn, request.form, apres_refus=True), champs, remplace_id, refus.statut,
                                         message_pour_utilisateur(refus), refus.issue)
    flash("TVA comptabilisée remplacée : la nouvelle ligne fait foi, l'ancienne reste dans l'historique." if remplace_id
          else "TVA comptabilisée enregistrée.", 'success')
    return redirect(url_for('tva_controle.comptabilisee', societe=id_societe, **choisi))

CHAMPS_MANUEL = ('date_prelevement', 'montant', 'periode_debut', 'periode_fin')

def _rendre_prelevements(conn, ctx, status=200, erreur=None, issue=None, saisie=None, motif_saisi=None):
    """Documentation retirée de la version publique."""
    id_societe = ctx['id_societe']
    motif = tva.motif_prelevement(id_societe) if id_societe else ''
    candidats, total = tva.candidats_prelevement(conn, id_societe, motif) if id_societe else ([], 0)
    periodicite = periodicite_tva(id_societe, conn) if id_societe else None
    saisie = saisie or {'geste': '', 'id_ligne': '', 'valeurs': {}}
    geste, id_ligne, valeurs = saisie['geste'], saisie['id_ligne'], saisie['valeurs']
    for c in candidats:
        if geste == 'rattacher' and c['id_ligne'] == id_ligne:
            c['periode_debut'], c['periode_fin'] = valeurs.get('periode_debut', ''), valeurs.get('periode_fin', '')
        else:
            proposee = ct.periode_precedente(c['date_operation'], periodicite) if c['date_operation'] else None
            c['periode_debut'], c['periode_fin'] = proposee or ('', '')
    lignes = tva.prelevements_de(conn, id_societe) if id_societe else []
    annulees = {l['annule_id'] for l in lignes if l['annule_id'] is not None}
    manuel = valeurs if geste == 'manuel' else {c: '' for c in CHAMPS_MANUEL}
    return _rendre('tva_prelevements.html', ctx, status, erreur, issue, motif=motif if motif_saisi is None else motif_saisi,
                   candidats=candidats, total_candidats=total, limite=tva.LIMITE_CANDIDATS, lignes=lignes,
                   annulees=annulees, manuel=manuel)

@bp.route('/prelevements', methods=['GET', 'POST'])
def prelevements():
    if request.method == 'GET':
        with get_db_context() as conn:
            return _rendre_prelevements(conn, _contexte(conn, request.args))

    geste = (request.form.get('geste') or '').strip()
    id_societe = (request.form.get('societe') or '').strip()
    id_ligne = (request.form.get('id_ligne') or '').strip()
    valeurs = {c: (request.form.get(c) or '').strip() for c in CHAMPS_MANUEL}
    try:
        with get_db_context(commit=True) as conn:
            if geste == 'rattacher':
                tva.rattacher_prelevement(conn, id_societe, id_ligne, valeurs['periode_debut'], valeurs['periode_fin'])
                message = "Prélèvement rattaché à sa période."
            elif geste == 'manuel':
                tva.saisir_prelevement_manuel(conn, id_societe, valeurs)
                message = "Prélèvement enregistré."
            elif geste == 'annuler':
                tva.annuler_prelevement(conn, id_societe, request.form.get('id_prelevement'))
                message = "Rattachement annulé : le prélèvement ne compte plus, sa trace reste dans la liste."
            elif geste == 'motif':
                tva.enregistrer_motif(conn, id_societe, request.form.get('motif'))
                message = "Motif enregistré."
            else:
                raise tva.TvaSaisieInvalide("Geste inconnu : rouvrez l'écran des prélèvements.")
            choisi = _exercice_choisi(conn, id_societe, request.form)
    except tva.TvaSaisieInvalide as refus:
        with get_db_context() as conn:
            return _rendre_prelevements(conn, _contexte(conn, request.form, apres_refus=True), refus.statut, message_pour_utilisateur(refus), refus.issue,
                                        {'geste': geste, 'id_ligne': id_ligne, 'valeurs': valeurs},
                                        (request.form.get('motif') or '').strip() if geste == 'motif' else None)
    flash(message, 'success')
    return redirect(url_for('tva_controle.prelevements', societe=id_societe, **choisi))

CHAMPS_OMISSION = ('sens', 'periode_debut', 'periode_fin', 'taux', 'base', 'tva', 'date_decouverte', 'reponse_origine')

def _champs_omission(valeurs, aujourdhui):
    """Documentation retirée de la version publique."""
    champs = {c: (valeurs.get(c) or '').strip() for c in CHAMPS_OMISSION}
    if 'date_decouverte' not in valeurs:
        champs['date_decouverte'] = aujourdhui
    return champs

def _rendre_omissions(conn, ctx, champs, aujourdhui, status=200, erreur=None, issue=None, decision=None, autre=False,
                      geste_pose=None):
    """Documentation retirée de la version publique."""
    liste, contexte_om = None, None
    if ctx['id_societe']:
        contexte_om = tva_om.contexte(conn, ctx['id_societe'], ctx['concernee'], aujourdhui)
        liste = rt.vue_liste(contexte_om, aujourdhui)
    lien_question = None
    if decision is not None and (decision.question or decision.issue):
        lien_question = _lien_issue(decision.question[2] if decision.question else decision.issue, ctx['id_societe'],
                                    ctx['exercice']['id_exercice'] if ctx.get('exercice') else None)
    return _rendre('tva_omissions.html', ctx, status, erreur, issue, champs=champs, decision=decision, liste=liste, rt=rt,
                   texte_tva=rt.texte_tva, source_tva=rt.source_tva, sans_centimes=rt.euros_sans_centimes, autre=autre,
                   reponses=tva_om.LIBELLES_REPONSES, taux=rt.LIBELLES_TAUX, lien_question=lien_question,
                   etiquette=ct.etiquette_periode, contexte_om=contexte_om, geste_pose=geste_pose or {},
                   lien_de=lambda issue: _lien_issue(issue, ctx['id_societe'],
                                                     ctx['exercice']['id_exercice'] if ctx.get('exercice') else None))

def _autre_recette(valeurs):
    return (valeurs.getlist('autre_recette') or [''])[-1] == '1'

@bp.route('/omissions', methods=['GET', 'POST'])
def omissions():
    aujourdhui = jc.aujourdhui_defaut()
    if request.method == 'GET':
        with get_db_context() as conn:
            ctx = _contexte(conn, request.args)
            return _rendre_omissions(conn, ctx, _champs_omission(request.args, aujourdhui), aujourdhui)
    geste = (request.form.get('geste') or '').strip()
    id_societe = (request.form.get('societe') or '').strip()
    champs = _champs_omission(request.form, aujourdhui)
    autre = _autre_recette(request.form)
    if geste in ('fait', 'annuler'):
        pose = {c: (request.form.get(c) or '').strip() for c in ('id_ligne', 'date_faite', 'voie_suivie', 'reference', 'motif')}
        try:
            with get_db_context(commit=True) as conn:
                if geste == 'fait':
                    tva_om.marquer_faite(conn, id_societe, pose['id_ligne'], pose, aujourdhui)
                else:
                    tva_om.annuler(conn, id_societe, pose['id_ligne'], pose['motif'])
                choisi = _exercice_choisi(conn, id_societe, request.form)
        except tva.TvaSaisieInvalide as refus:
            with get_db_context() as conn:
                return _rendre_omissions(conn, _contexte(conn, request.form, apres_refus=True), champs, aujourdhui, refus.statut,
                                         message_pour_utilisateur(refus), refus.issue, autre=autre,
                                         geste_pose={'geste': geste, **pose})
        flash("Omission marquée faite." if geste == 'fait' else "Ligne annulée : elle ne compte plus, sa trace reste dans la liste.",
              'success')
        return redirect(url_for('tva_controle.omissions', societe=id_societe, **choisi))
    if geste not in ('voir', 'enregistrer'):
        with get_db_context() as conn:
            return _rendre_omissions(conn, _contexte(conn, request.form, apres_refus=True), champs, aujourdhui, 422,
                                     "Geste inconnu : rouvrez l'écran des recettes oubliées.", None, autre=autre)
    with get_db_context() as conn:
        ctx = _contexte(conn, request.form, apres_refus=True)
        decision = None
        if ctx['id_societe']:
            decision = tva_om.preparer(conn, ctx['id_societe'], champs_poste(request.form), ctx['concernee'], aujourdhui)[1]
        if decision is None or decision.refus:
            refus = decision.refus if decision else None
            return _rendre_omissions(conn, ctx, champs, aujourdhui, 422,
                                     refus[1] if refus else "Société introuvable : choisissez une société de la liste.",
                                     refus[2] if refus else None, autre=autre)
        if decision.question or geste == 'voir':
            return _rendre_omissions(conn, ctx, champs, aujourdhui, 200, None, None, decision, autre)
        if decision.sens != rt.SENS_TRESOR:
            return _rendre_omissions(conn, ctx, champs, aujourdhui, 422,
                                     "TVA déclarée en trop : rien ne s'enregistre ici.", None, decision, autre)
    try:
        with get_db_context(commit=True) as conn:
            tva_om.enregistrer_omission(conn, id_societe, champs_poste(request.form), ctx['concernee'], aujourdhui, autre)
            choisi = _exercice_choisi(conn, id_societe, request.form)
    except tva.TvaSaisieInvalide as refus:
        with get_db_context() as conn:
            return _rendre_omissions(conn, _contexte(conn, request.form, apres_refus=True), champs, aujourdhui, refus.statut,
                                     message_pour_utilisateur(refus), refus.issue, decision, autre)
    flash("Omission enregistrée à faire.", 'success')
    return redirect(url_for('tva_controle.omissions', societe=id_societe, **choisi))

def champs_poste(formulaire):
    """Documentation retirée de la version publique."""
    return {c: formulaire.get(c) for c in CHAMPS_OMISSION}

def _rendre_tiers(conn, ctx, status=200, erreur=None):
    """Documentation retirée de la version publique."""
    lignes, exploitant = [], False
    if ctx['id_societe'] and ctx['concernee']:
        lignes = tft.factures_tiers(conn, ctx['id_societe'])
        exploitant = tft.est_exploitant(conn, ctx['id_societe'])
    return _rendre('tva_factures_tiers.html', ctx, status, erreur, None, lignes=lignes, exploitant=exploitant)

@bp.route('/tiers', methods=['GET', 'POST'])
def tiers():
    if request.method == 'GET':
        with get_db_context() as conn:
            return _rendre_tiers(conn, _contexte(conn, request.args))

    geste = (request.form.get('geste') or '').strip()
    id_societe = (request.form.get('societe') or '').strip()
    id_depense = (request.form.get('id_depense') or '').strip()
    try:
        with get_db_context(commit=True) as conn:
            if geste == 'verifier':
                tft.verifier(conn, id_societe, id_depense, jc.aujourdhui_defaut())
                message = "Vérification enregistrée."
            elif geste == 'annuler':
                tft.annuler_verification(conn, id_societe, id_depense)
                message = "Vérification annulée : la facture est de nouveau à vérifier."
            else:
                raise tft.FactureTiersRefus("Geste inconnu : rouvrez l'écran des factures au nom d'un tiers.")
            choisi = _exercice_choisi(conn, id_societe, request.form)
    except tva.TvaSaisieInvalide as refus:
        with get_db_context() as conn:
            return _rendre_tiers(conn, _contexte(conn, request.form, apres_refus=True), refus.statut, message_pour_utilisateur(refus))
    flash(message, 'success')
    return redirect(url_for('tva_controle.tiers', societe=id_societe, _anchor='depense-%s' % id_depense, **choisi))
