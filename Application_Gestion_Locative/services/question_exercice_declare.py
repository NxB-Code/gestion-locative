"""Documentation retirée de la version publique."""
from flask import request

from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation

def construire_questions(decision, question_de, phrase_de, cle, noms_societes=None):
    """Documentation retirée de la version publique."""
    from db import garde_exercice_clos as garde
    from db.depenses_rattachement import jeton_question
    from db.fiscal._commun import euros_fr
    questions = []
    for t in decision['touchees']:
        if t['etat'] == garde.ETAT_PRESCRITE:
            continue
        q = question_de(t)
        intitule = garde._intitule(t)
        if noms_societes:
            intitule = f"{noms_societes.get(t['id_societe'], t['id_societe'])} : {intitule}"
        questions.append({'cle': cle(t), 'intitule': intitule, 'depot': garde._segment_depot(t),
                          'ecart': euros_fr(abs(t['delta_centimes'])), 'sens': t['sens'],
                          'phrase': phrase_de(t), 'jeton': jeton_question(t),
                          'question': q['question'], 'choix': q['choix'],
                          'reponse': decision['reponses'].get(cle(t), '')})
    return questions

def champs_postes():
    """Documentation retirée de la version publique."""
    return [(k, v) for k, v in request.form.items(multi=True)
            if k != 'csrf_token' and not k.startswith(('reponse__', 'jeton__'))]

def nav_formulaire_pose():
    """Documentation retirée de la version publique."""
    if not est_navigation_unifiee():
        return ''
    return request.form.get('nav_formulaire') or request.headers.get('X-Nav-Formulaire', '')

def reponse_a_la_question(page):
    """Documentation retirée de la version publique."""
    reponse = reponse_navigation('confirmation', formulaire_html=page)
    return page if reponse is None else reponse

def _noms_si_plusieurs_societes(conn, decision):
    """Documentation retirée de la version publique."""
    from db import garde_exercice_clos as garde
    from db.balance_importee import nom_societe
    ids = {t['id_societe'] for t in decision['touchees'] if t['etat'] != garde.ETAT_PRESCRITE}
    if len(ids) < 2:
        return None
    return {i: (nom_societe(conn, i) or i) for i in ids}

def rendre_question_exercice_declare(conn, decision, retour_url, titre_geste, phrase_de=None, champs=None, cle=None,
                                     textes_tete=None):
    """Documentation retirée de la version publique."""
    from db import garde_exercice_clos as garde
    from db.garde_gestes import _cle_reponse, phrase_ecart_loyers, verifier_cles_uniques
    from routes.locatif._vues_contextuelles import render_operations
    cle = cle or _cle_reponse
    verifier_cles_uniques(decision['touchees'], cle)
    questions = construire_questions(decision, garde.question_de, phrase_de or phrase_ecart_loyers, cle,
                                     noms_societes=_noms_si_plusieurs_societes(conn, decision))
    page = render_operations('flux_exercice_declare.html', questions=questions,
                             champs=champs_postes() if champs is None else list(champs),
                             textes_tete=list(textes_tete or []), action_url=request.full_path.rstrip('?'),
                             titre_geste=titre_geste, url_annuler=retour_url, nav_formulaire=nav_formulaire_pose())
    return reponse_a_la_question(page)

def textes_apres_geste(textes):
    """Documentation retirée de la version publique."""
    from flask import flash
    for texte in textes or []:
        flash(texte, 'warning')
