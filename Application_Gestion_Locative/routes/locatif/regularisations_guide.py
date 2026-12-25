"""Documentation retirée de la version publique."""
from flask import flash, request, url_for
from markupsafe import Markup

from database import (
    fetchone, get_preview_regularisations, sauvegarder_regularisations_groupees,
)
from db.core import connexion_de_lecture, lecture_pendant_un_envoi
from db.loyers import calculer_charges_reelles, empreinte_vu_du_guide, ligne_ecrite_par_le_guide, lire_provisions
from db.quittances_presentation import date_jj_mm_aaaa
from helpers import montant_fr
from routes.locatif._vues_contextuelles import render_operations
from services.annees_regularisation import annee_proposee, annees_a_montrer, est_parti, loyers_a_creer, phrases_d_annee, provisions_retenues
from services.mention_decompte import (PHRASE_TVA, PHRASE_TVA_A_RENSEIGNER, PHRASE_TVA_ILLISIBLE,
                                       raison_sans_regularisation)

from . import bp
from .regularisations import (
    _MAX_ENTIER_SQLITE, _annee_plausible, _case_cochee, _centimes_appelees, _centimes_reelles, _identites,
)
from .regularisations_statut import (
    MESSAGE_SANS_DATE_GUIDE, contexte_alerte_guide, date_du_guide, guide_refuse_sans_date, message_guide_statuts_refuses,
    message_guide_dossiers_payes, statuts_du_guide,
)

def _preview_avec_saisie_en_cours(annee, form, ecartes=None):
    """Documentation retirée de la version publique."""
    preview = get_preview_regularisations(annee, ecartes)
    for r in preview:
        id_loc = r['id_locataire']

        if form.get(f'vu_{id_loc}') not in (None, r['vu']):
            continue
        cr_brut = form.get(f'cr_{id_loc}')
        if cr_brut is not None:

            r['charges_reelles_saisie_brute'] = cr_brut

            valeur_cents = _centimes_reelles(cr_brut or 0)
            if valeur_cents is not None:
                r['charges_reelles'] = valeur_cents

                r['ecart'] = (None if cr_brut == ''
                              else valeur_cents - r['charges_appelees'])
        statut_brut = form.get(f'statut_{id_loc}')
        if statut_brut:
            r['statut'] = statut_brut

        notes_brut = form.get(f'notes_{id_loc}')
        if notes_brut is not None:
            r['notes'] = notes_brut

        r['confirmer_zero_coche'] = _case_cochee(
            form.get(f'confirmer_zero_{id_loc}'))
        r['remplacer_ventilation_coche'] = _case_cochee(
            form.get(f'remplacer_ventilation_{id_loc}'))
    return preview

def _mention_fiscale(traitees):
    """Documentation retirée de la version publique."""
    nb = sum(int(t.get('non_recup_efface') or 0) for t in traitees)
    if not nb:
        return ''
    montant = sum(int(t.get('non_recup_efface_montant') or 0) for t in traitees)
    return (
        f" Attention : {nb} de ces postes étaient NON récupérables et déductibles "
        f"({montant_fr(montant)}). Ils alimentaient la réintégration des "
        "provisions de copropriété de votre déclaration 2072 (case D3) : ce "
        "montant n'y sera plus repris."
    )

def _non_proposes(ecartes):
    """Documentation retirée de la version publique."""
    motifs = {PHRASE_TVA: 'bail soumis à la TVA', PHRASE_TVA_A_RENSEIGNER: 'TVA du bien à renseigner',
              PHRASE_TVA_ILLISIBLE: 'TVA du bien illisible'}
    return [f"{nom} ({motifs.get(raison, 'charges au forfait')})" for nom, raison in ecartes]

def _formulaire_apres_refus(annee):
    """Documentation retirée de la version publique."""
    ecartes = []
    preview = _preview_avec_saisie_en_cours(annee, request.form, ecartes)
    nb_saisies = sum(1 for r in preview if r['deja_saisie'])
    return render_operations('regularisation_guide.html',
                             preview=preview,
                             non_proposes=_non_proposes(ecartes),
                             annee=annee,
                             annees=annees_a_montrer(annee),
                             date_saisie=request.form.get('date_reg'),
                             nb_saisies=nb_saisies,
                             nb_restantes=len(preview) - nb_saisies, phrases_annee=phrases_d_annee(annee),
                             **contexte_alerte_guide(annee))

@bp.route('/regularisation/guide', methods=['GET', 'POST'])
def regularisation_guide():

    annee = _annee_plausible(request.args.get('annee'), int(annee_proposee()))
    annees = annees_a_montrer(annee)

    if request.method == 'POST':
        annee_post = _annee_plausible(request.form.get('annee'), annee)
        lignes = []
        ids = request.form.getlist('id_locataire')

        ids_ignores = []
        ids_illisibles = []
        ids_negatifs = []

        ids_cause_saisie = []
        ids_cause_donnees = []

        ids_inchanges, ids_perimes, ids_intouchees, ids_loyers_changes = set(), set(), set(), set()
        ids_sans_montant, noms_montant_vide, ids_a_saisir, partis_a_reprendre = set(), [], [], []
        loyers_manquants = []
        ids_laisses_vides = []
        loyers_du_jour = None
        with lecture_pendant_un_envoi():
            statuts_guide, ids_statut_refuses, ids_payes_refuses = statuts_du_guide(request.form, ids, annee_post)
            date_guide = date_du_guide(request.form)
            for id_loc in ids:
                cr_poste = request.form.get(f'cr_{id_loc}')
                statut_poste = request.form.get(f'statut_{id_loc}')
                notes_postees = request.form.get(f'notes_{id_loc}')
                vu_poste = request.form.get(f'vu_{id_loc}')
                champ_vide = not (cr_poste or '').strip()
                charges_reelles = _centimes_reelles(cr_poste or 0)

                with connexion_de_lecture() as conn:
                    ligne = ligne_ecrite_par_le_guide(conn, id_loc, annee_post,
                                                      request.form.get(f'id_reg_{id_loc}') or f"REG-{annee_post}-{id_loc}")
                    actif = None
                    if (ligne is not None and ligne['archive'] in (0, None) and ligne['id_locataire'] == id_loc
                            and str(ligne['annee']) == str(annee_post)):
                        actif = ligne
                    vu = empreinte_vu_du_guide(conn, actif)
                    memes_champs = actif is not None and charges_reelles is not None and empreinte_vu_du_guide(
                        conn, actif, {'charges_reelles': charges_reelles, 'statut': statuts_guide[id_loc],
                                      'notes': notes_postees}) == vu

                if (None not in (vu_poste, cr_poste, statut_poste, notes_postees)
                        and (champ_vide or charges_reelles is not None)
                        and empreinte_vu_du_guide(None, None, montre=(
                            None if champ_vide else charges_reelles, statut_poste, notes_postees))
                        == vu_poste.split('.')[0]):
                    ids_intouchees.add(id_loc)
                    if id_loc in ids_statut_refuses:
                        ids_statut_refuses.remove(id_loc)
                    if id_loc in ids_payes_refuses:
                        ids_payes_refuses.remove(id_loc)
                    if champ_vide and actif is None and (_centimes_appelees(request.form.get(f'ca_{id_loc}')) or 0) > 0:
                        ids_laisses_vides.append(id_loc)
                    continue
                if id_loc in ids_statut_refuses or id_loc in ids_payes_refuses:
                    ids_ignores.append(id_loc)
                    ids_illisibles.append(id_loc)
                    continue

                if loyers_du_jour is None:
                    with connexion_de_lecture() as conn:
                        loyers_du_jour = lire_provisions(conn, annee_post)
                if actif is None:
                    charges_appelees = _centimes_appelees(request.form.get(f'ca_{id_loc}'))
                else:
                    charges_appelees = provisions_retenues(dict(actif), loyers_du_jour.get(id_loc))

                if champ_vide and charges_appelees == 0:
                    ids_sans_montant.add(id_loc)
                    if actif is not None:
                        noms_montant_vide.append((id_loc, actif['charges_reelles'] or 0))
                    elif (request.form.get(f'notes_{id_loc}') or '').strip() or statuts_guide[id_loc] == 'Régularisé':
                        ids_a_saisir.append(id_loc)
                    continue
                if memes_champs:
                    ids_inchanges.add(id_loc)
                    continue
                if charges_reelles is not None and vu_poste not in (None, vu):
                    ids_perimes.add(id_loc)
                    continue

                if (actif is None and None not in (vu_poste, charges_reelles, charges_appelees)
                        and charges_appelees != loyers_du_jour.get(id_loc, {'total': 0})['total']):
                    ids_loyers_changes.add(id_loc)
                    continue

                if charges_appelees == loyers_du_jour.get(id_loc, {'total': 0})['total'] and (manque := loyers_a_creer(id_loc, annee_post)):
                    ids_sans_montant.add(id_loc)
                    loyers_manquants.append((id_loc, manque, url_for('locataires.locataire_sortie_bilan', id_locataire=id_loc)
                                             + '#mois_sans_loyer', 'Ouvrir le bilan de sortie'))
                    continue

                if (actif is not None and charges_reelles == (actif['charges_reelles'] or 0)
                        and charges_appelees != (actif['charges_appelees'] or 0) and est_parti(id_loc)):
                    calcul = calculer_charges_reelles(id_loc, annee_post)
                    if calcul['detail'] and calcul['total'] != charges_reelles:
                        ids_sans_montant.add(id_loc)
                        partis_a_reprendre.append((id_loc, calcul['total'], charges_reelles))
                        continue

                loyers = loyers_du_jour.get(id_loc, {'total': 0})['total']
                if (actif is not None and est_parti(id_loc) and charges_appelees == (actif['charges_appelees'] or 0) != loyers
                        and charges_reelles not in (None, actif['charges_reelles'] or 0)):
                    du_jour = calculer_charges_reelles(id_loc, annee_post)
                    if du_jour['detail'] and du_jour['total'] == charges_reelles:
                        ids_sans_montant.add(id_loc)
                        loyers_manquants.append((id_loc, f"Ses loyers donnent maintenant {montant_fr(loyers)} de provisions, le dossier est "
                                                 f"enregistré à {montant_fr(charges_appelees)}. Corrigez les deux montants dans sa fiche.",
                                                 url_for('locatif.regularisation_ajouter', locataire=id_loc, annee=annee_post), 'Ouvrir sa fiche'))
                        continue

                confirmee = _case_cochee(request.form.get(f'confirmer_zero_{id_loc}'))

                ecart_hors_bornes = (
                    charges_appelees is not None and charges_reelles is not None
                    and abs(charges_reelles - charges_appelees) > _MAX_ENTIER_SQLITE
                )

                appelees_negatives = (
                    charges_appelees is not None and charges_appelees < 0
                )
                if (charges_appelees is None or charges_reelles is None
                        or ecart_hors_bornes or appelees_negatives):

                    ids_illisibles.append(id_loc)
                    ids_ignores.append(id_loc)

                    if charges_reelles is None:
                        ids_cause_saisie.append(id_loc)
                    else:
                        ids_cause_donnees.append(id_loc)
                elif charges_appelees > 0 and charges_reelles == 0 and not confirmee:
                    ids_ignores.append(id_loc)
                elif charges_reelles < 0:

                    ids_negatifs.append(id_loc)

            if ids_statut_refuses:
                flash(message_guide_statuts_refuses(_identites(ids_statut_refuses)), 'danger')
            if ids_payes_refuses:
                flash(message_guide_dossiers_payes(_identites(ids_payes_refuses)), 'danger')
            if ids_cause_saisie:
                flash(
                    "Montant de charges réelles inexploitable pour : "
                    f"{', '.join(_identites(ids_cause_saisie))}. Ces lignes n'ont "
                    "pas été enregistrées — vérifiez le montant saisi.",
                    'danger',
                )
            if ids_cause_donnees:
                flash(
                    "Charges appelées inexploitables pour : "
                    f"{', '.join(_identites(ids_cause_donnees))}. Ces lignes n'ont "
                    "pas été enregistrées. Ce montant n'est pas saisi ici : le "
                    "logiciel le calcule depuis les flux de l'année — ce sont donc "
                    "les flux de ce ou ces locataires qu'il faut vérifier.",
                    'danger',
                )

            lignes_bloquantes = ids_ignores

            for id_loc, montant_garde in noms_montant_vide:
                flash(
                    f"Montant vidé pour : {', '.join(_identites([id_loc]))}. Le dossier garde "
                    f"{montant_fr(montant_garde)} ; tapez 0 pour l'enregistrer à 0 €.",
                    'warning',
                )
            if ids_a_saisir:
                flash(
                    f"Montant à saisir pour : {', '.join(_identites(ids_a_saisir))}. Rien n'a été créé pour "
                    f"{'ce locataire' if len(ids_a_saisir) == 1 else 'ces locataires'}.",
                    'warning',
                )
            for id_loc, total_detail, montant_garde in partis_a_reprendre:
                flash(Markup(
                    "Ligne non enregistrée pour : {}. Le détail de ses charges donne maintenant {}, le dossier est enregistré à {}. "
                    '<a href="{}">Ouvrez sa fiche</a>, cliquez sur « Reprendre ce total », puis enregistrez.').format(
                        ', '.join(_identites([id_loc])), montant_fr(total_detail), montant_fr(montant_garde),
                        url_for('locatif.regularisation_ajouter', locataire=id_loc, annee=annee_post)),
                    'danger')
            for id_loc, phrase, adresse, libelle in loyers_manquants:
                flash(Markup('Ligne non enregistrée pour : {}. {} <a href="{}">{}</a>').format(
                    ', '.join(_identites([id_loc])), phrase, adresse, libelle), 'danger')

            ids_valides = [id_loc for id_loc in ids if id_loc not in ids_ignores and id_loc not in ids_sans_montant]

            if ids_perimes:
                flash(
                    "Dossier modifié ailleurs depuis l'ouverture du guide pour : "
                    f"{', '.join(_identites([i for i in ids if i in ids_perimes]))}. Rien n'a été enregistré pour "
                    f"{'ce dossier' if len(ids_perimes) == 1 else 'ces dossiers'} ; rouvrez le guide pour voir les valeurs "
                    "enregistrées.",
                    'danger',
                )
            if ids_loyers_changes:
                flash(
                    "Des loyers ont changé depuis l'ouverture du guide pour : "
                    f"{', '.join(_identites([i for i in ids if i in ids_loyers_changes]))}. Rien n'a été enregistré pour "
                    f"{'ce locataire' if len(ids_loyers_changes) == 1 else 'ces locataires'} ; rouvrez le guide, il reprend "
                    "les loyers du jour.",
                    'danger',
                )
            ids_touchees = [i for i in ids_valides if i not in ids_intouchees]
            ids_dates = [i for i in ids_touchees if i not in ids_inchanges | ids_perimes | ids_loyers_changes]
            refus_date = guide_refuse_sans_date(annee_post, statuts_guide, ids_dates, date_guide,
                                                {i: request.form.get(f'id_reg_{i}') or '' for i in ids_dates})
            if refus_date:
                flash(MESSAGE_SANS_DATE_GUIDE, 'danger')
            if refus_date or (ids_ignores and not ids_touchees):

                ids_zero = [i for i in ids_ignores if i not in ids_illisibles]
                noms = []
                for id_loc in ids_zero:
                    loc = fetchone(
                        "SELECT identite_complete FROM locataires WHERE id_locataire = ?",
                        (id_loc,),
                    )
                    noms.append(loc['identite_complete'] if loc else id_loc)
                if noms:
                    flash(
                        "Enregistrement bloqué : le(s) locataire(s) suivant(s) ont une "
                        "ligne de charges réelles à 0 € alors que des charges ont été "
                        f"appelées : {', '.join(noms)}. Vérifiez la saisie, ou cochez "
                        "la case de confirmation sur chaque ligne concernée si ce 0 € "
                        "est bien volontaire.",
                        'danger',
                    )
                return _formulaire_apres_refus(annee_post)

        for id_loc in ids_valides:

            lignes.append({
                'id_locataire':    id_loc,
                'charges_appelees': _centimes_appelees(request.form.get(f'ca_{id_loc}')),
                'charges_reelles':  _centimes_reelles(request.form.get(f'cr_{id_loc}', 0) or 0),
                'id_reg':           request.form.get(f'id_reg_{id_loc}') or None,
                'statut':           (request.form.get(f'statut_{id_loc}') if id_loc in ids_intouchees
                                     else statuts_guide[id_loc]),
                'non_touchee':      id_loc in ids_intouchees,
                'date_reg':         date_guide,
                'notes':            request.form.get(f'notes_{id_loc}'),
                'vu':               request.form.get(f'vu_{id_loc}'),

                'remplacer_ventilation': _case_cochee(
                    request.form.get(f'remplacer_ventilation_{id_loc}')),
            })
        crees, maj, ids_reg_traites = sauvegarder_regularisations_groupees(annee_post, lignes)

        with lecture_pendant_un_envoi():
            noms_negatifs = [
                t['identite_complete'] for t in ids_reg_traites
                if t['id_locataire'] in ids_negatifs and not t.get('refus') and not t.get('inchange')
            ]
            if noms_negatifs:
                flash(
                    "Montant de charges réelles NÉGATIF enregistré pour : "
                    f"{', '.join(noms_negatifs)}. La saisie a bien été conservée — "
                    "vérifiez qu'il s'agit bien d'un avoir ou d'un remboursement "
                    "exceptionnel, et non d'une erreur de signe.",
                    'warning',
                )

            ventilation_a_confirmer = [
                t for t in ids_reg_traites
                if t.get('refus') == 'ventilation détaillée à confirmer'
            ]
            if ventilation_a_confirmer:
                details = ', '.join(
                    f"{t['identite_complete']} "
                    f"({t['nb_lignes_ventilation']} poste(s), "
                    f"{montant_fr(t['total_ventile'])})"
                    for t in ventilation_a_confirmer
                )
                flash(
                    "Ventilation détaillée non remplacée pour : "
                    f"{details}. Le montant global saisi ne correspond pas au "
                    "détail par poste déjà enregistré, et le décompte remis au "
                    "locataire porterait un tableau qui ne totalise pas. Ces "
                    "lignes n'ont PAS été enregistrées : cochez « Remplacer la "
                    "ventilation détaillée » sur la ligne concernée pour imposer "
                    "le montant global (les postes seront effacés), ou modifiez "
                    "la ventilation depuis la fiche du locataire.",
                    'danger',
                )

            ventilation_effacee = [
                t for t in ids_reg_traites
                if t.get('ventilation_effacee')
                and not t.get('ventilation_effacee_sans_confirmation')
            ]
            if ventilation_effacee:
                details = ', '.join(
                    f"{t['identite_complete']} ({t['ventilation_effacee']} poste(s))"
                    for t in ventilation_effacee
                )
                flash(
                    "Ventilation détaillée REMPLACÉE par le montant global pour : "
                    f"{details}. Les postes détaillés ont été effacés — le "
                    "décompte du locataire n'affichera plus de tableau par poste, "
                    "seulement le total."
                    + _mention_fiscale(ventilation_effacee),
                    'warning',
                )

            reactivations = [t for t in ids_reg_traites if t.get('reactivation')]
            if reactivations:
                details = ', '.join(
                    f"{t['identite_complete']}" for t in reactivations
                )
                effacees = [t for t in reactivations
                            if t.get('ventilation_effacee_sans_confirmation')]
                if effacees:
                    detail_postes = ', '.join(
                        f"{t['identite_complete']} ({t['ventilation_effacee']} poste(s))"
                        for t in effacees
                    )
                    suite = (
                        " La ventilation détaillée de la version supprimée a été "
                        f"effacée avec elle ({detail_postes}) — le montant global "
                        "que vous venez de saisir fait foi."
                        + _mention_fiscale(effacees)
                    )
                else:
                    suite = (
                        " Son montant correspond exactement au détail par poste "
                        "déjà enregistré : la ventilation a donc été conservée "
                        "telle quelle."
                    )
                flash(
                    f"Régularisation supprimée puis ressaisie pour : {details}."
                    + suite,
                    'warning',
                )

            autres_refus = [
                t for t in ids_reg_traites
                if t.get('refus') and t['refus'] != 'ventilation détaillée à confirmer' and not t.get('perime')
                and not t.get('detail_a_mettre_a_jour')
            ]
            detail_refuses = [t for t in ids_reg_traites if t.get('detail_a_mettre_a_jour')]
            for t in detail_refuses:
                flash(Markup(
                    "Statut « Régularisé » refusé pour : {}. Le détail donne {}, le dossier est enregistré à {}. "
                    '<a href="{}">Ouvrez la fiche</a> pour mettre le détail à jour.').format(
                        t['identite_complete'], montant_fr(t['total_detail']), montant_fr(t['total_enregistre']),
                        url_for('locatif.regularisation_ajouter', locataire=t['id_locataire'], annee=annee_post)),
                    'danger')

            for t in ids_reg_traites:
                if t.get('anciennes'):
                    flash(f"Dossier supprimé repris pour : {t['identite_complete']}. Anciennes dates effacées : "
                          f"{t['anciennes']} (gardées dans le journal des actions).", 'warning')
            dates_ajoutees = [t['identite_complete'] for t in ids_reg_traites if t.get('date_ajoutee')]
            if dates_ajoutees:
                flash(f"Date du {date_jj_mm_aaaa(date_guide)} ajoutée à : {', '.join(dates_ajoutees)}.", 'info')
            if autres_refus:
                details = ', '.join(
                    f"{t['identite_complete']} ({t['refus']})" for t in autres_refus
                )
                flash(
                    "Lignes refusées à l'enregistrement : "
                    f"{details}. Elles n'ont PAS été enregistrées.",
                    'danger',
                )

            for t in ids_reg_traites:
                for m in t.get('points_bloquants', []):
                    flash(f"{t['identite_complete']} : {m}", 'warning')

            ids_zero_non_confirme = [i for i in ids_ignores if i not in ids_illisibles]
            if ids_zero_non_confirme:
                noms_ignores = []
                for id_loc in ids_zero_non_confirme:
                    loc = fetchone(
                        "SELECT identite_complete FROM locataires WHERE id_locataire = ?",
                        (id_loc,),
                    )
                    noms_ignores.append(loc['identite_complete'] if loc else id_loc)
                flash(
                    f"{crees} régularisation(s) créée(s), {maj} mise(s) à jour pour {annee_post}. "
                    f"{len(ids_zero_non_confirme)} ligne(s) ignorée(s) (0 € non confirmé) : "
                    f"{', '.join(noms_ignores)}.",
                    'warning',
                )
            elif (not ids_ignores and not noms_negatifs and not noms_montant_vide and not ids_a_saisir and not partis_a_reprendre
                    and not loyers_manquants and not [t for t in ids_reg_traites if t.get('refus')]):

                if crees or maj:
                    flash(f'{crees} régularisation(s) créée(s), {maj} mise(s) à jour pour {annee_post}.', 'success')
                else:
                    flash("Aucune ligne modifiée : rien n'a été enregistré.", 'info')

            if partis_a_reprendre or ventilation_a_confirmer or loyers_manquants or noms_montant_vide or ids_a_saisir or detail_refuses:
                if crees or maj:
                    flash(
                        f"{crees} régularisation(s) créée(s), {maj} mise(s) à jour "
                        f"pour {annee_post} — celles-là sont bien enregistrées. Il "
                        "ne reste qu'à traiter la ou les lignes signalées "
                        "ci-dessus.",
                        'info',
                    )
                return _formulaire_apres_refus(annee_post)

            ids_laisses_vides = [i for i in ids_laisses_vides if not raison_sans_regularisation(i)]
            if ids_laisses_vides:
                flash(
                    f"Pas encore de montant pour : {', '.join(_identites(ids_laisses_vides))}. Rien n'a été enregistré "
                    f"pour {'ce locataire' if len(ids_laisses_vides) == 1 else 'ces locataires'}.",
                    'info',
                )

            return render_operations('regularisation_guide_resume.html',
                                   annee=annee_post,
                                   regularisations=ids_reg_traites,
                                   crees=crees, maj=maj,

                                   nb_ignorees=len(ids_zero_non_confirme),

                                   nb_negatifs=len(noms_negatifs),

                                   nb_illisibles=len([i for i in ids_illisibles
                                                      if i not in ids_statut_refuses and i not in ids_payes_refuses]),
                                   nb_statut_refuses=len(ids_statut_refuses),
                                   nb_payes_refuses=len(ids_payes_refuses))

    ecartes = []
    preview = get_preview_regularisations(annee, ecartes)
    nb_saisies  = sum(1 for r in preview if r['deja_saisie'])
    nb_restantes = len(preview) - nb_saisies
    return render_operations('regularisation_guide.html',
                           preview=preview,
                           non_proposes=_non_proposes(ecartes),
                           annee=annee,
                           annees=annees,
                           nb_saisies=nb_saisies,
                           nb_restantes=nb_restantes, phrases_annee=phrases_d_annee(annee), **contexte_alerte_guide(annee))
