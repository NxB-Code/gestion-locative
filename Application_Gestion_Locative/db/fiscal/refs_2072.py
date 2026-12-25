"""Documentation retirée de la version publique."""
import hashlib
import json
from datetime import datetime
from urllib.parse import quote
from db.biens_immeubles import biens_de_l_immeuble, immeuble_du_bien, memes_adresses, rattachements_de
from db.biens_prets_gratuits import lire_prets_gratuits
from db.prets_occupants import personnes_des_prets
from db.deduction_loi import est_logement
from db.core import fetchone, fetchall, get_db_context
from db.formes_juridiques import nature_fiscale_entite, entite_depose_2072, A_CONFIRMER


from db.glossaire_syndic import poste_est_fonds_travaux
from db.migration_nature_fiscale import DEDUCTIBLE, NON_DEDUCTIBLE
from ._commun import _case_pour_categorie, euros_fr, lire_229


from .copro_n1 import (  # noqa: F401
    get_reintegration_copro, point_copro_n1_inconnue, reintegration_copro_existe,
)
from .synthese_2044 import get_synthese_2044
from .immeubles_2072 import (
    annee_n1_connue, annexes_par_immeuble, controle_annexes, decision_regularisation, decisions_du_cadre,
    immeubles_du_cadre, membre_sans_objet, point_regularisation, repartir_charges_communes,
)
from db.plancher import annee_plancher
from .par_regime import regime_lu_par_la_synthese

from db.cles_repartition import cles_des_charges, lire_cles, reponses_des_immeubles
from db.constats_charges import biens_sans_occupation
from db.premiere_location import est_logement_candidat, etat_mise_en_location
from .moteur_ir import (CODE_POINT_ANNEE_NON_TERMINEE, CODE_POINT_PARTS_INCOHERENTES, LIGNES_PAR_BIEN, _prorata_jours, point_parts_incoherentes,
                        point_total_parts_non_renseigne, resultat_ir)
from .associes import calculer_repartition_resultat, parts_a_corriger




LIGNES_2072 = {
    '1':  'Revenus bruts des immeubles',
    '2':  'Total frais et charges (hors intérêts)',
    '2a': 'Taxe foncière',
    '2b': 'Travaux déductibles',
    '2c': 'Assurance PNO',
    '2d': 'Frais de gestion',
    '2e': 'Charges récupérables non récupérées',



    '2f': 'Autres frais de gestion — forfait 20 € par local (2072-S-A1 l.7)',
    '2g': 'Provisions pour charges de copropriété versées (2072-S-A1 l.13)',





    '2h': 'Régularisation des provisions de copropriété déduites N−1 (2072-S-A1 l.14)',
    '3':  "Intérêts d'emprunt",
    '4':  'Résultat fiscal (ligne 1 - ligne 2 - ligne 3)',
}




_NATURE_A = {'maison': 'M', 'appartement': 'AP', 'parking': 'P'}




_FORMES_DEPENDANCE = {
    'appartement': ("l'appartement", 'prêté lui aussi', 'son'),
    'maison': ('la maison', 'prêtée elle aussi', 'son'),
    'cave': ('la cave', 'prêtée elle aussi', 'son'),
    'bureaux': ('les bureaux', 'prêtés eux aussi', 'leur'),
}
_NATURES_MASCULINES = ('local commercial', 'parking', 'studio', 'terrain')


def _phrase_dependance_sans_pret(type_lot, adresse):
    """Documentation retirée de la version publique."""
    nature = (type_lot or '').strip().lower()
    if nature in _FORMES_DEPENDANCE:
        article_nature, prete, possessif = _FORMES_DEPENDANCE[nature]
        sujet, verbe = f"{article_nature} {adresse}", ('sont' if nature == 'bureaux' else 'est')
    else:
        prete, possessif, verbe = 'prêté lui aussi', 'son', 'est'
        if nature in _NATURES_MASCULINES:
            sujet = f"le {nature} {adresse}"
        elif nature:
            sujet = f"le bien {adresse} ({nature})"
        else:
            sujet = f"le bien {adresse}"
    return (f"Si {sujet} {verbe} {prete}, saisissez {possessif} prêt ; sinon l'immeuble reçoit une part des charges communes.")


def _immeubles_et_tiers(id_societe, annee, calcul):
    """Documentation retirée de la version publique."""
    par_bien = calcul['par_bien']
    with get_db_context() as conn:
        prets = lire_prets_gratuits(conn, id_societe, annee)
        personnes = personnes_des_prets(conn, [p for pret in prets.values() for p in pret['periodes']])
        prets_n1 = lire_prets_gratuits(conn, id_societe, annee - 1)
        rattachements = rattachements_de(conn, id_societe)
        memes = memes_adresses(conn, id_societe, rattachements)
    biens = fetchall(
        "SELECT id_bien, adresse_complete, type_lot, usage_bien, COALESCE(archive, 0) AS archive, "
        "COALESCE(date_archive, '') AS date_archive FROM biens "
        "WHERE id_societe = ? ORDER BY id_bien", (id_societe,))
    fiches = {b['id_bien']: b for b in biens}
    annexes = annexes_par_immeuble(calcul, rattachements, archives={m for m, f in fiches.items() if f['archive']})


    sans_objet = {m for m, f in fiches.items() if membre_sans_objet(f['archive'], par_bien.get(m))}
    immeubles, numeros, candidats = [], {}, {}

    cadre = {code: (membres, comptes) for code, membres, comptes in immeubles_du_cadre(
        list(fiches), {m for m, f in fiches.items() if f['archive']}, par_bien, rattachements)}
    for b in biens:
        code = b['id_bien']
        if code not in cadre:
            continue
        membres, comptes = cadre[code]
        numero = f"IV-{len(immeubles) + 1}"
        for m in membres:
            numeros[m] = numero
        lignes = annexes['par_immeuble'].get(code) or {}
        prets_membres = [prets.get(m) for m in comptes]
        retires = [bool((par_bien.get(m) or {}).get('pret_gratuit')) for m in comptes]


        candidats[code] = (not all(retires)
                           and not any((par_bien.get(m) or {}).get('local') or prets.get(m) is not None for m in comptes))



        dependances_sans_pret = []
        if code in comptes and retires[comptes.index(code)]:
            dependances_sans_pret = [
                {'id_bien': m, 'lien': f"/biens/{quote(str(m), safe='')}/modifier",
                 'phrase': _phrase_dependance_sans_pret(fiches[m]['type_lot'], fiches[m]['adresse_complete'] or m)}
                for m in comptes if m != code and prets.get(m) is None and not (par_bien.get(m) or {}).get('local')
                and not fiches[m]['archive']]


        locaux_rattaches = [m for m in comptes if m != code
                            if (par_bien.get(m) or {}).get('local') or est_logement(fiches[m]['type_lot'])]
        immeubles.append({
            'numero': numero, 'id_bien': code, 'adresse': b['adresse_complete'] or code,
            'nature_a': _NATURE_A.get((b['type_lot'] or '').strip().lower(), 'AU'), 'nature_b': 'B',
            'revenu': lignes.get('261', 0),
            'prete': any(p is not None for p in prets_membres),
            'prete_toute_annee': all(bool(p and p['annee_entiere']) for p in prets_membres),
            'retire': all(retires),


            'biens': membres, 'comptes': comptes, 'pret_mixte': any(retires) and not all(retires),


            'nb_locaux': (1 if code in comptes else 0) + len(locaux_rattaches),
            'nb_locaux_forfait': annexes['locaux_forfait'].get(code, 0),
            'lignes': lignes, 'dependances_sans_pret': dependances_sans_pret,
        })


    charges = calcul['charges_societe']
    choix, cles = {}, []
    reponses, dates_par_immeuble, logements = {}, {}, {}
    codes_vides, examiner = [], False
    if charges:
        with get_db_context() as conn:
            choix = cles_des_charges(conn, id_societe, annee)
            cles = lire_cles(conn, id_societe, avec_archives=True)
            a_examiner = [i for i in immeubles if candidats[i['id_bien']]]
            examiner = any(c['repartissable'] for c in charges) and bool(a_examiner)
            if examiner:
                sans_occupation = set(biens_sans_occupation(id_societe, annee, [m for i in a_examiner for m in i['comptes']]))
                codes_vides = [i['id_bien'] for i in a_examiner if all(m in sans_occupation for m in i['comptes'])]
            if codes_vides:
                societe = conn.execute("SELECT regime_fiscal FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
                en_ir = societe is not None and regime_lu_par_la_synthese({'regime_fiscal': societe[0]}) == 'IR'

                logements = {i['id_bien']: [m for m in i['biens'] if en_ir and not fiches[m]['archive']
                                            and est_logement_candidat(fiches[m]['usage_bien'], fiches[m]['type_lot'])]
                             for i in immeubles if i['id_bien'] in codes_vides}
                reponses = reponses_des_immeubles(conn, id_societe, annee)
                tous_logements = [m for liste in logements.values() for m in liste]
                etats = etat_mise_en_location(conn, tous_logements) if tous_logements else {}
                dates_par_immeuble = {code: [etats[m]['destine_depuis'] for m in liste
                                             if m in etats and etats[m]['destine_depuis']]
                                      for code, liste in logements.items()}
    faits = [{'code': i['id_bien'], 'retire': i['retire'],
              'occupe': not i['retire'] and (not candidats[i['id_bien']] or (examiner and i['id_bien'] not in codes_vides)),
              'reponse': reponses.get(i['id_bien'], '') if i['id_bien'] in codes_vides else '',
              'dates': dates_par_immeuble.get(i['id_bien'], ()), 'a_un_logement': bool(logements.get(i['id_bien']))}
             for i in immeubles]
    decisions = decisions_du_cadre(faits, annee)



    debut_n1 = f"{annee - 1}-01-01"
    def existants_n1(biens_i):
        return [m for m in biens_i if not (fiches[m]['archive'] and fiches[m]['date_archive'][:10]
                                           and fiches[m]['date_archive'][:10] < debut_n1)]
    regularisation = decision_regularisation(
        [{'code': i['id_bien'], 'adresse': i['adresse'], 'biens_n1': existants_n1(i['biens']),
          'adresses': {m: fiches[m]['adresse_complete'] for m in i['biens']}} for i in immeubles],
        prets_n1, annee_n1_connue(annee, annee_plancher()))
    annexes = repartir_charges_communes(annexes, [(d['code'], d['statut']) for d in decisions], charges, choix, cles,
                                        rattachements, calcul['reste_arrondi'], regularisation)
    for ligne in immeubles:
        reparties = annexes['par_immeuble'].get(ligne['id_bien']) or {}
        ligne['lignes'] = reparties
        ligne['revenu'] = reparties.get('261', 0)
    par_code = {d['code']: d for d in decisions}
    vides = []
    for ligne in immeubles:
        code = ligne['id_bien']
        if code not in codes_vides:
            continue
        brute = reponses.get(code, '')
        avec_logement = bool(logements[code])
        vides.append({
            'id_bien': code, 'numero': ligne['numero'], 'adresse': ligne['adresse'], 'statut': par_code[code]['statut'],
            'a_un_logement': avec_logement, 'id_bien_fiche': logements[code][0] if avec_logement else None,

            'reponse': 'non_offert' if brute == 'non_offert' else ('offert' if brute == 'offert' and not avec_logement else ''),
            'par_date': par_code[code]['par_date'], 'date_offre': par_code[code]['date_offre'],
            'non_attribue': annexes['restes_par_immeuble'].get(code, 0),
        })
    annexes['immeubles_vides'] = vides
    annexes['cles'] = cles
    annexes['date_decide'] = any(v['par_date'] or (v['statut'] == 'a_renseigner' and v['a_un_logement']) for v in vides)
    tiers, immeubles_associes, sans_occupant = [], {}, []
    adresses = {m: i['adresse'] for i in immeubles for m in i['biens']}
    for id_bien, pret in prets.items():
        numero = numeros.get(id_bien)
        if numero is None or id_bien in sans_objet:
            continue
        if any(not (p['occupant'] or '').strip() for p in pret['periodes']):
            sans_occupant.append((id_bien, adresses[id_bien]))
        for personne in (x for periode in pret['periodes'] for x in personnes[periode['id_pret']]):
            occupant = (personne['nom'] or '').strip()
            if personne['id_associe']:
                numeros_associe = immeubles_associes.setdefault(personne['id_associe'], [])
                if numero not in numeros_associe:
                    numeros_associe.append(numero)
            elif occupant and not any(t['immeuble'] == numero and t['occupant'] == occupant for t in tiers):
                tiers.append({'occupant': occupant, 'immeuble': numero, 'id_bien': id_bien,
                              'adresse': adresses[id_bien]})
    points = []
    if sans_occupant:
        n = len(sans_occupant)
        points.append({
            'code': 'occupant_non_saisi', 'nombre': n, 'montant': 0,
            'message': (f"{n} bien{'s' if n > 1 else ''} prêté{'s' if n > 1 else ''} gratuitement sans occupant "
                        "renseigné : la 2072 ne peut pas nommer le bénéficiaire (cadre V). Indiquez qui occupe le bien."),
            'lien': (f"/biens/{quote(str(sans_occupant[0][0]), safe='')}/modifier" if n == 1 else '/biens'),
            'libelle_lien': 'Indiquer l\'occupant',
        })

    point_regul = point_regularisation(regularisation, annexes['regularisation_230']['montant'], id_societe, annee)
    if point_regul:
        points.append(point_regul)
    return immeubles, tiers, immeubles_associes, points, annexes, memes


def points_provisoires_2072(id_societe, annee, resultat=None, synthese=None):
    """Documentation retirée de la version publique."""
    if synthese is None:
        synthese = get_synthese_2072(id_societe, annee, resultat=resultat)
    if synthese is None:
        return None
    return list(synthese.get('alertes_provisoires') or [])


def get_synthese_2072(id_societe, annee, resultat=None, aujourdhui=None):
    """Documentation retirée de la version publique."""
    annee = int(annee)


    soc = fetchone("SELECT * FROM societes WHERE id_societe=?", (id_societe,))
    if not soc:
        return None
    soc = dict(soc)

    regime = (soc.get('regime_fiscal') or '').strip()
    if regime != 'IR':
        return None



    calcul = resultat_ir(id_societe, annee, resultat)
    synthese_2044 = get_synthese_2044(id_societe, annee, resultat=calcul)




    flux_sans_bien = synthese_2044.get('flux_sans_bien', {})


    encaissements_sans_date = synthese_2044.get('encaissements_sans_date', {})
    encaissements_a_confirmer = synthese_2044.get('encaissements_a_confirmer', {})



    a_classer = synthese_2044.get('categories_non_mappees') or []



    depenses_a_classer = {
        'nb': sum(c.get('nombre', 0) for c in a_classer),
        'nb_depenses': sum(c.get('nombre', 0) for c in a_classer
                           if not c.get('versements')),
        'nb_retenues': sum(c.get('nombre', 0) for c in a_classer
                           if c.get('versements')),
        'montant': sum(c.get('montant', 0) for c in a_classer),
        'categories': a_classer,
    }
    non_deductibles = synthese_2044.get('depenses_non_deductibles') or []
    depenses_non_deductibles = {
        'nb': sum(c.get('nombre', 0) for c in non_deductibles),
        'montant': sum(c.get('montant', 0) for c in non_deductibles),
        'categories': non_deductibles,
    }




    alertes_emprunt = synthese_2044.get('alertes_emprunt') or []


    alertes_provisoires = list(synthese_2044.get('alertes_provisoires') or [])
    interets_detail = synthese_2044.get('interets_detail') or {}
    interets_remplacees = synthese_2044.get('interets_remplacees') or {}
    encaissements_hors_annee = synthese_2044.get('encaissements_hors_annee', {})
    trop_percus = synthese_2044.get('trop_percus', {})




    gestion_deleguee = synthese_2044.get('gestion_deleguee', {})
    temoins_gestion = {
        cle: synthese_2044.get(cle, {})
        for cle in ('versements_sans_periode', 'versements_a_cheval',
                    'versements_sans_date', 'flux_couverts_par_gestionnaire',
                    'doublon_possible', 'frais_gestion_double',
                    'recette_superieure_au_brut', 'provisions_possibles',
                    'provisions_probables')
    }












    lignes = synthese_2044.get('lignes', {})
    loyers_bruts = lignes.get('211', {}).get('montant', 0)
    taxe_fonciere = lignes.get('227', {}).get('montant', 0)
    travaux = lignes.get('224', {}).get('montant', 0)
    assurance = lignes.get('223', {}).get('montant', 0)
    frais_gestion = lignes.get('221', {}).get('montant', 0)
    charges_non_recup = lignes.get('225', {}).get('montant', 0)
    forfait_20_local = lignes.get('222', {}).get('montant', 0)
    provisions_copro = lignes.get('229', {}).get('montant', 0)
    interets = lignes.get('250', {}).get('montant', 0)




    reintegration_provisions = lignes.get('230', {}).get('montant', 0)



    total_charges_hors_int = lignes.get('240', {}).get('montant', 0)
    resultat_fiscal = lignes.get('261', {}).get('montant', 0)

    lignes_2072 = {
        '1':  {'label': LIGNES_2072['1'],  'montant': int(round(loyers_bruts))},
        '2':  {'label': LIGNES_2072['2'],  'montant': total_charges_hors_int},
        '2a': {'label': LIGNES_2072['2a'], 'montant': int(round(taxe_fonciere))},
        '2b': {'label': LIGNES_2072['2b'], 'montant': int(round(travaux))},
        '2c': {'label': LIGNES_2072['2c'], 'montant': int(round(assurance))},
        '2d': {'label': LIGNES_2072['2d'], 'montant': int(round(frais_gestion))},
        '2e': {'label': LIGNES_2072['2e'], 'montant': int(round(charges_non_recup))},
        '2f': {'label': LIGNES_2072['2f'], 'montant': int(round(forfait_20_local))},
        '2g': {'label': LIGNES_2072['2g'], 'montant': int(round(provisions_copro))},
        '2h': {'label': LIGNES_2072['2h'], 'montant': int(round(reintegration_provisions))},
        '3':  {'label': LIGNES_2072['3'],  'montant': int(round(interets))},
        '4':  {'label': LIGNES_2072['4'],  'montant': resultat_fiscal},
    }







    repartition = calculer_repartition_resultat(
        id_societe, annee,
        resultat_fiscal=resultat_fiscal,
        total_interets=interets,
        recettes_brutes=lignes.get('215', {}).get('montant', 0),
    )



    immeubles, tiers_occupants, immeubles_associes, points_occupants, annexes, memes = _immeubles_et_tiers(
        id_societe, annee, calcul)
    alertes_provisoires.extend(points_occupants)
    if repartition:
        for part in repartition.get('associes', []):
            if part['id_associe'] in immeubles_associes:
                part['immeubles_gratuits'] = immeubles_associes[part['id_associe']]
        for personne in repartition.get('personnes', []):
            numeros = sorted({n for i in personne['ids_associe'] for n in immeubles_associes.get(i, [])})
            if numeros:
                personne['immeubles_gratuits'] = numeros


    identification = {
        'nom_societe':       soc.get('nom_societe', ''),
        'siren':             soc.get('siren', ''),
        'siret':             soc.get('siret', ''),
        'adresse_siege':     soc.get('adresse_siege', ''),
        'representant_legal': soc.get('representant_legal', ''),
        'capital_social':    soc.get('capital_social', ''),
        'rcs':               soc.get('rcs', ''),
        'objet_social':      soc.get('objet_social', ''),
        'date_creation':     soc.get('date_creation', ''),
        'date_cloture_exercice': soc.get('date_cloture_exercice', '31/12'),
    }


    alertes = []
    if not soc.get('siren'):
        alertes.append("Le numéro SIREN de la société n'est pas renseigné.")
    if not soc.get('representant_legal'):
        alertes.append("Le représentant légal n'est pas renseigné.")
    if not soc.get('adresse_siege'):
        alertes.append("L'adresse du siège social n'est pas renseignée.")


    if repartition:
        alertes.extend(repartition.get('alertes', []))


        if not repartition.get('associes'):


            alertes_provisoires.extend({'code': CODE_POINT_PARTS_INCOHERENTES, 'message': texte}
                                       for texte in repartition.get('alertes', []))
        elif parts_a_corriger(repartition):

            alertes_provisoires.append(point_parts_incoherentes(id_societe, soc.get('nom_societe')))
        if repartition.get('associes') and repartition.get('nb_parts_total_renseigne') is False:

            alertes_provisoires.append(point_total_parts_non_renseigne(id_societe, soc.get('nom_societe')))
    else:
        alertes.append("Impossible de calculer la répartition du résultat.")










    proposition_reint = calculer_proposition_reintegration_copro(id_societe, annee, aujourdhui)
    saisie_existe = reintegration_copro_existe(id_societe, annee)


    point_fonds_n1 = (proposition_reint.get('fonds_travaux_n1') or {}).get('point')
    if point_fonds_n1:
        alertes_provisoires.append(point_fonds_n1)


























































    divergence_saisie = abs(reintegration_provisions - (proposition_reint.get('proposition') or 0))
    ventilation_incomplete_liste = proposition_reint.get('regularisations_ventilation_incomplete') or []
    potentiel_ventilation_incomplete = min(
        sum(
            int(r.get('ecart') or 0) for r in ventilation_incomplete_liste
            if r.get('sens') == 'insuffisante'
        ),
        int(proposition_reint.get('p229') or 0),
    )










































































    neutralise_par_ventilation_incomplete = (
        bool(ventilation_incomplete_liste)

        and int(proposition_reint.get('fonds_inclus_n1') or 0) <= reintegration_provisions <= (proposition_reint.get('proposition') or 0)
        and potentiel_ventilation_incomplete >= divergence_saisie
    )





    divergence_neutralisee_par_ventilation_incomplete = bool(
        saisie_existe
        and proposition_reint.get('proposition') is not None
        and proposition_reint['proposition'] != reintegration_provisions
        and not proposition_reint.get('regularisations_sans_ventilation')
        and neutralise_par_ventilation_incomplete
    )

















































































    potentiel_rnr_quote_parts_absentes = int(proposition_reint.get('p229') or 0)
    neutralise_par_rnr_quote_parts_absentes = (
        bool(proposition_reint.get('rnr_quote_parts_absentes'))


        and reintegration_provisions <= (proposition_reint.get('proposition') or 0)
        and reintegration_provisions >= int(proposition_reint.get('fonds_inclus_n1') or 0)
        and potentiel_rnr_quote_parts_absentes >= divergence_saisie
    )





    divergence_neutralisee_par_rnr_quote_parts_absentes = bool(
        saisie_existe
        and proposition_reint.get('proposition') is not None
        and proposition_reint['proposition'] != reintegration_provisions
        and not proposition_reint.get('regularisations_sans_ventilation')
        and neutralise_par_rnr_quote_parts_absentes
    )
































    neutralise_par_sans_ventilation = (
        bool(proposition_reint.get('regularisations_sans_ventilation'))
        and int(proposition_reint.get('fonds_inclus_n1') or 0) <= reintegration_provisions <= (proposition_reint.get('proposition') or 0)
    )




    divergence_neutralisee_par_sans_ventilation = bool(
        saisie_existe
        and proposition_reint.get('proposition') is not None
        and proposition_reint['proposition'] != reintegration_provisions
        and neutralise_par_sans_ventilation
    )






    question_fonds_n1_ouverte = not proposition_reint.get('proposition_tranchee', True)
    if (proposition_reint.get('p229_brut', 0) if question_fonds_n1_ouverte else proposition_reint.get('p229', 0)) > 0 \
            and not saisie_existe:
        montant_d8 = (f"({_format_euros_fr(proposition_reint['p229'])})" if not question_fonds_n1_ouverte
                      else "(montant à confirmer : voir la question sur le fonds de travaux)")
        alertes.append(
            "Des provisions de copropriété ont été déduites en "
            f"{annee - 1} {montant_d8} : "
            "vérifiez la régularisation à porter ligne 14 (rubrique "
            "ci-dessous)."
        )




    point_forme = None
    if nature_fiscale_entite(soc.get('forme_juridique')) == A_CONFIRMER:
        point_forme = {
            'code': 'forme_juridique_a_confirmer',
            'message': 'Forme juridique à renseigner : la 2072 ne concerne que les sociétés.',
            'lien': f"/societes/{quote(str(id_societe), safe='')}/modifier",
            'libelle_lien': 'Renseigner la forme',
        }

    return {
        'annee':          annee,
        'id_societe':     id_societe,
        'identification': identification,
        'point_forme':    point_forme,
        'lignes':         lignes_2072,
        'resultat_fiscal': resultat_fiscal,
        'repartition':    repartition,
        'alertes':        alertes,
        'flux_sans_bien':  flux_sans_bien,
        'encaissements_sans_date':  encaissements_sans_date,
        'encaissements_a_confirmer': encaissements_a_confirmer,
        'depenses_a_classer':        depenses_a_classer,
        'depenses_non_deductibles':  depenses_non_deductibles,
        'alertes_emprunt':           alertes_emprunt,

        'alertes_provisoires':       ([p for p in alertes_provisoires if p.get('code') != CODE_POINT_ANNEE_NON_TERMINEE]
                                      + [p for p in alertes_provisoires if p.get('code') == CODE_POINT_ANNEE_NON_TERMINEE]),


        'points_information':        list(synthese_2044.get('points_information') or []),


        'immeubles':                 immeubles,

        'annexes':                   annexes,



        'regularisation_230':        annexes.get('regularisation_230') or {},
        'non_reparti':               {'lignes': annexes['non_reparti'],
                                      'visible': any(annexes['non_reparti'][c] for c in LIGNES_PAR_BIEN)},
        'controle_annexes':          controle_annexes(annexes, calcul['lignes']),

        'charges_communes':          {'charges': annexes['charges'], 'lignes_fermees': annexes['lignes_fermees'],
                                      'non_attribue': annexes['non_attribue'], 'defaut_applique': annexes['defaut_applique'],
                                      'cles': annexes['cles'], 'immeubles_vides': annexes['immeubles_vides'],
                                      'colonnes_reste': annexes['colonnes_reste'], 'date_decide': annexes['date_decide']},
        'rattachement_existe':       any(len(i['biens']) > 1 for i in immeubles),
        'memes_adresses':            memes,
        'tiers_occupants':           tiers_occupants,
        'biens_pretes_gratuitement': synthese_2044.get('biens_pretes_gratuitement') or [],


        'recuperables_payees':       synthese_2044.get('recuperables_payees') or {},
        'constats_225':              synthese_2044.get('constats_225') or {},
        'interets_detail':           interets_detail,
        'interets_remplacees':       interets_remplacees,
        'encaissements_hors_annee': encaissements_hors_annee,
        'trop_percus':              trop_percus,
        'gestion_deleguee':         gestion_deleguee,
        **temoins_gestion,



        'divergence_neutralisee_par_ventilation_incomplete':
            divergence_neutralisee_par_ventilation_incomplete,



        'divergence_neutralisee_par_sans_ventilation':
            divergence_neutralisee_par_sans_ventilation,
        'divergence_neutralisee_par_rnr_quote_parts_absentes':
            divergence_neutralisee_par_rnr_quote_parts_absentes,
    }















_format_euros_fr = euros_fr


def enregistrer_reintegration_copro(id_societe, annee, montant, notes='', detail=None):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    montant = int(montant)
    if montant < 0:
        raise ValueError(
            f"Le montant de réintégration ne peut pas être négatif (reçu {montant})."
        )
    detail_json = json.dumps(detail or {}, ensure_ascii=True)
    date_saisie = datetime.now().isoformat(timespec='seconds')

    existant = fetchone(
        """
        SELECT id_reintegration FROM reintegrations_provisions_copro
        WHERE id_societe = ? AND annee = ? AND COALESCE(archive, 0) = 0
        """,
        (id_societe, annee),
    )
    if existant:
        with get_db_context(commit=True) as conn:
            conn.execute(
                """
                UPDATE reintegrations_provisions_copro
                SET montant = ?, notes = ?, detail_calcul = ?, date_saisie = ?
                WHERE id_reintegration = ?
                """,
                (montant, notes or '', detail_json, date_saisie,
                 existant['id_reintegration']),
            )
        return existant['id_reintegration']

    with get_db_context(commit=True) as conn:
        cur = conn.execute(
            """
            INSERT INTO reintegrations_provisions_copro
                (id_societe, annee, montant, notes, detail_calcul, date_saisie)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (id_societe, annee, montant, notes or '', detail_json, date_saisie),
        )
        return cur.lastrowid











COLONNES_LIGNES_NR = "id_reg, poste, poste_libre, quote_part_locataire, montant_total_syndic, nature_fiscale"
CONDITION_LIGNE_NR = "recuperable = 0"


def ligne_entre_dans_rnr(poste, libelle_libre, nature_ligne):
    """Documentation retirée de la version publique."""
    return (not poste_est_fonds_travaux(poste, libelle_libre)
            and (nature_ligne or DEDUCTIBLE) != NON_DEDUCTIBLE)



MOTIF_BORNE_BASSE = 'borne_basse'
MOTIF_BORNE_HAUTE = 'borne_haute'
MOTIF_COMPOSANTE_NEGATIVE = 'composante_negative'
MOTIF_VENTILATION_INCOMPLETE = 'ventilation_incomplete'


MOTIF_FONDS_A_RENSEIGNER = 'fonds_travaux_a_renseigner'


MOTIF_PLANCHER_FONDS = 'plancher_fonds_travaux'


def _composition_proposition(p229, rnr, proposition, non_deductibles, recuperables, dont_fonds_travaux=0,
                             ventilation_a_verifier=False, fonds_a_renseigner=False, fonds_inclus=0):
    """Documentation retirée de la version publique."""
    if proposition is None:
        return {'composante_non_deductibles': 0, 'composante_dont_fonds_travaux': 0, 'composante_recuperables': 0,
                'composante_solde': None, 'composition_affichable': False, 'composition_motif': None}
    solde = proposition - non_deductibles - recuperables
    if fonds_a_renseigner:
        motif = MOTIF_FONDS_A_RENSEIGNER
    elif proposition > 0 and proposition > p229 - rnr and fonds_inclus > 0:
        motif = MOTIF_PLANCHER_FONDS
    elif p229 - rnr < 0:
        motif = MOTIF_BORNE_BASSE
    elif p229 - rnr > p229:
        motif = MOTIF_BORNE_HAUTE
    elif ventilation_a_verifier:
        motif = MOTIF_VENTILATION_INCOMPLETE
    elif min(non_deductibles, recuperables, solde) < 0:
        motif = MOTIF_COMPOSANTE_NEGATIVE
    else:
        motif = None
    return {'composante_non_deductibles': non_deductibles, 'composante_dont_fonds_travaux': dont_fonds_travaux,
            'composante_recuperables': recuperables, 'composante_solde': solde,
            'composition_affichable': motif is None, 'composition_motif': motif}



ETATS_FONDS_COMPTES = ('aucune', 'avant_plancher', 'depose_compris', 'depose_sans_signal', 'compris')

ETATS_FONDS_QUESTION = ('depose_a_renseigner', 'a_confirmer')

ETATS_POINT_PARTS = ('depose_compris', 'depose_sans_signal', 'compris')


def _date_fr_fonds(iso):
    iso = str(iso or '')
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def _proposition_230(p229, f_n1, rnr):
    """Documentation retirée de la version publique."""
    return min(p229, max(f_n1, p229 - rnr))


def _retraits_nuls():
    """Documentation retirée de la version publique."""
    return {'montant_brut': 0, 'montant_fonds': 0, 'biens': [], 'partiel_brut': 0, 'partiel_fonds': 0}


def _biens_retires_n1(calcul_n1):
    """Documentation retirée de la version publique."""
    temoins = calcul_n1['temoins']
    prets = temoins.get('biens_pretes_gratuitement') or []
    entiers = ({t['id_bien'] for t in prets if not t['partiel']}
               | {t['id_bien'] for t in temoins.get('biens_meubles_hors_2044') or []})
    partiels = {t['id_bien']: t for t in prets if t['partiel'] and t['id_bien'] not in entiers}
    return entiers, partiels


def base_p229_n1(conn, id_societe, annee_n1, avec_parts=True, calcul_n1=None):
    """Documentation retirée de la version publique."""
    lecture = lire_229(conn, id_societe, annee_n1)
    hors_pont = [ligne for ligne in lecture['lignes'] if not ligne['pont']]
    retraits = _retraits_nuls()
    if not avec_parts:
        return {'brut': sum(ligne['montant'] for ligne in hors_pont), 'fonds': 0, 'renseignees': 0,
                'sans_part': {'nombre': 0, 'montant': 0, 'depenses': []}, 'retraits': retraits, 'calcul_n1': None}
    lignes, renseignees, sans_part = hors_pont, lecture['renseignees'], lecture['sans_part']
    if hors_pont:
        calcul_n1 = resultat_ir(id_societe, annee_n1, calcul_n1)
        entiers, partiels = _biens_retires_n1(calcul_n1)
        lignes = [ligne for ligne in hors_pont if ligne['id_bien'] not in entiers]
        retirees = [ligne for ligne in hors_pont if ligne['id_bien'] in entiers]
        sans_ids = {d['id_depense'] for d in sans_part['depenses']}
        sortis = {ligne['id_depense'] for ligne in retirees}
        renseignees -= sum(1 for ligne in retirees if ligne['montant'] > 0 and ligne['id_depense'] not in sans_ids)
        if sans_ids & sortis:
            gardees = [d for d in sans_part['depenses'] if d['id_depense'] not in sortis]
            sans_part = {'nombre': len(gardees), 'montant': sum(d['montant'] for d in gardees), 'depenses': gardees}
        retraits['montant_brut'] = sum(ligne['montant'] for ligne in retirees)
        retraits['montant_fonds'] = sum(ligne['fonds'] for ligne in retirees)
        retraits['biens'] = sorted({ligne['id_bien'] for ligne in retirees})
        for id_bien, temoin in partiels.items():
            jours, jours_annee = temoin['jours'], temoin['jours_annee']
            pont_b = sum(ligne['montant'] for ligne in lecture['lignes'] if ligne['pont'] and ligne['id_bien'] == id_bien)
            fonds_b = sum(ligne['fonds'] for ligne in lignes if ligne['id_bien'] == id_bien)


            retrait_net = max(temoin['cases']['229'] - _prorata_jours(pont_b, jours, jours_annee), 0)
            retrait_fonds = _prorata_jours(fonds_b, jours, jours_annee)
            retraits['partiel_brut'] += retrait_net + retrait_fonds
            retraits['partiel_fonds'] += retrait_fonds
            if retrait_net + retrait_fonds > 0:
                retraits['biens'] = sorted(set(retraits['biens']) | {id_bien})
        retraits['montant_brut'] += retraits['partiel_brut']
        retraits['montant_fonds'] += retraits['partiel_fonds']
    return {'brut': sum(ligne['montant'] for ligne in lignes), 'fonds': sum(ligne['fonds'] for ligne in lignes),
            'renseignees': renseignees, 'sans_part': sans_part, 'retraits': retraits, 'calcul_n1': calcul_n1}


def _p229_n1(etat, base, reponse=None):
    """Documentation retirée de la version publique."""
    retraits = base.get('retraits') or {}
    brut, fonds = base['brut'] - retraits.get('partiel_brut', 0), base['fonds'] - retraits.get('partiel_fonds', 0)
    if etat == 'aucune':
        return 0
    if etat in ('avant_plancher', 'depose_compris', 'depose_sans_signal'):
        return brut
    if etat == 'depose_exclu':
        return max(0, brut - _exclu_effectif(reponse, retraits))
    return brut - fonds


def _exclu_effectif(reponse, retraits):
    """Documentation retirée de la version publique."""
    return max(0, int((reponse or {}).get('fonds_exclu') or 0) - (retraits or {}).get('partiel_fonds', 0))


def _fonds_inclus_n1(etat, base, complet, fonds_reg, reponse=None):
    """Documentation retirée de la version publique."""
    if etat in ETATS_FONDS_QUESTION:
        return 0
    retraits = base.get('retraits') or {}
    brut, fonds = base['brut'] - retraits.get('partiel_brut', 0), base['fonds'] - retraits.get('partiel_fonds', 0)
    total = fonds if (complet and fonds > 0) else max(fonds, fonds_reg)
    if etat == 'depose_exclu':
        reponse = reponse or {}
        exclu = _exclu_effectif(reponse, retraits)
        if exclu > brut:
            return 0
        if not complet and reponse.get('fonds_vu') == reponse.get('fonds_exclu'):
            return 0
    elif etat in ('exclu', 'partiel'):
        exclu = fonds
    else:
        exclu = 0
    return max(0, total - exclu)


def _fonds_travaux_n1(conn, id_societe, annee_n1, fonds_reg, aujourdhui=None, regularisation=True, calcul_n1=None,
                      regs_retirees=False):
    """Documentation retirée de la version publique."""
    from db.fonds_travaux_copro import etat_depot_fonds, non_deposee_possible, reponse_fonds_229_deposee, reponse_valide
    from db.plancher import annee_plancher
    annee_n1 = int(annee_n1)
    annee_n = annee_n1 + 1
    fonds_reg = int(fonds_reg or 0)
    avant_plancher = annee_n1 < annee_plancher()
    base = base_p229_n1(conn, id_societe, annee_n1, avec_parts=not avant_plancher, calcul_n1=calcul_n1)
    brut, fonds, renseignees = base['brut'], base['fonds'], base['renseignees']
    retraits = base.get('retraits') or _retraits_nuls()
    lien_soc = quote(str(id_societe), safe='')
    reponse = None
    complet = True
    resultat = {'etat': None, 'annee_n1': annee_n1, 'p229': 0, 'fonds_inclus': 0, 'fonds_reg': fonds_reg, 'brut': brut,
                'fonds': fonds, 'complet': True, 'renseignees': renseignees, 'retraits': retraits,
                'nombre_nulles': 0, 'depot': None, 'reponse': None, 'reponse_perimee': False, 'tranchee': True,
                'question': None, 'non_deposee_possible': False, 'point': None, 'point_parts_si_borne': False,
                'compter_fonds_reg': False, 'dont': 0,
                'composition_masquee': False, 'rappel_non_deposee': None, 'parts_a_zero': None, 'parts_ecart_reg': None,
                'exclu_au_dela_de_b': False, 'exclu_vu_offert': False, 'fonds_vu_reponse': None, 'fonds_exclu_reponse': None,
                'prefixe': '', 'texte_question': None, 'texte_etat': None, 'texte_rappel': None, 'texte_parts_a_zero': None,
                'texte_parts_ecart_reg': None,
                'regs_retirees': bool(regs_retirees)}

    def conclure(etat, nulles=()):
        f_n1 = _fonds_inclus_n1(etat, base, complet, fonds_reg, reponse)


        resultat.update(etat=etat, p229=_p229_n1(etat, base, reponse), fonds_inclus=f_n1,
                        dont=0 if resultat['composition_masquee'] else f_n1,
                        compter_fonds_reg=etat in ETATS_FONDS_COMPTES, nombre_nulles=len(nulles),
                        point_parts_si_borne=(not complet and etat in ETATS_POINT_PARTS),


                        exclu_offert=not (complet and fonds == 0))
        return resultat

    if avant_plancher:
        return conclure('avant_plancher' if brut > 0 else 'aucune')
    if brut == 0:
        return conclure('aucune')

    depot = etat_depot_fonds(conn, id_societe, annee_n1, _depose_une_2072(conn, id_societe), aujourdhui)
    reponse = reponse_fonds_229_deposee(conn, id_societe, annee_n1)
    valide = reponse_valide(reponse, depot, fonds)
    perimee = reponse is not None and not valide
    perimee_par_parts = perimee and reponse['depot_vu'] == depot['signature'] and reponse['reponse'] == 'exclu'
    resultat.update(depot=depot, reponse=reponse, reponse_perimee=perimee,
                    non_deposee_possible=non_deposee_possible(depot),
                    fonds_vu_reponse=(reponse['fonds_vu'] if reponse else None),
                    fonds_exclu_reponse=(reponse['fonds_exclu'] if reponse else None))
    sans_part = base['sans_part']
    if sans_part['nombre'] == 0:
        nulles = []
    elif renseignees >= 1 or depot['code'] in ('depose', 'a_confirmer'):


        calcul = base.get('calcul_n1') or resultat_ir(id_societe, annee_n1)
        nulles = ((calcul['temoins'].get('fonds_travaux_229') or {}).get('sans_part') or [])
    else:
        nulles = sans_part['depenses']
    complet = not nulles
    resultat['complet'] = complet
    nature = depot['nature']
    n1 = annee_n1
    montant_parts = f" ({euros_fr(fonds)} d'après vos parts saisies)" if fonds > 0 else ''
    date_reponse = _date_fr_fonds((reponse or {}).get('date_saisie', '')[:10]) if reponse else ''
    reponse_non_deposee_valide = valide and reponse['reponse'] == 'non_deposee'
    resultat['date_reponse'] = date_reponse
    fin_sans_regularisation = (f" Aucune régularisation de charges de {n1} n'est comptée (biens retirés)" if regs_retirees
                               else f" Aucune régularisation de charges de {n1} n'est saisie : aucune réintégration n'est calculée")

    def signaler_parts():
        """Documentation retirée de la version publique."""
        if complet and renseignees >= 1 and fonds == 0 and fonds_reg > 0:
            resultat['parts_a_zero'] = fonds_reg
            resultat['texte_parts_a_zero'] = (f"Vos parts de {n1} sont à 0 alors que la régularisation porte "
                                              f"{euros_fr(fonds_reg)} de fonds de travaux : vérifiez-les.")
        if regularisation and renseignees >= 1 and fonds > 0 and ((complet and fonds != fonds_reg)
                                                                  or (not complet and fonds > fonds_reg)):
            resultat['parts_ecart_reg'] = {'parts': fonds, 'regularisation': fonds_reg, 'complet': complet}
            if complet:
                resultat['texte_parts_ecart_reg'] = (
                    f"Vos parts du fonds de travaux de {n1} ({euros_fr(fonds)}) diffèrent du fonds de travaux porté par la "
                    f"régularisation de charges de {n1} ({euros_fr(fonds_reg)}) : vérifiez-les.")
            else:
                resultat['texte_parts_ecart_reg'] = (
                    f"Vos parts du fonds de travaux de {n1} déjà saisies ({euros_fr(fonds)}) dépassent le fonds de travaux "
                    f"porté par la régularisation de charges de {n1} ({euros_fr(fonds_reg)}) : vérifiez-les.")

    if depot['code'] == 'depose' and valide and reponse['reponse'] == 'compris':
        f_n1 = _fonds_inclus_n1('depose_compris', base, complet, fonds_reg, reponse)
        debut = (f"Votre réponse : la ligne des provisions déposée pour {n1} comprenait la cotisation au fonds de travaux "
                 f"(dépôt du {_date_fr_fonds(depot['dernier']['date_depot'])})")
        if regularisation:
            resultat['texte_etat'] = debut + " : elle est réintégrée ici."
        elif f_n1 > 0:
            resultat['texte_etat'] = (debut + "." + fin_sans_regularisation + f" ; à réintégrer : au moins {euros_fr(f_n1)} "
                                      "— comptez-la dans le montant que vous saisissez.")
        else:
            resultat['texte_etat'] = (debut + "." + fin_sans_regularisation + " ; comptez la cotisation au fonds de travaux "
                                      f"de {n1} dans le montant que vous saisissez.")
        signaler_parts()
        return conclure('depose_compris')
    if depot['code'] == 'depose' and valide and reponse['reponse'] == 'exclu':
        x = int(reponse['fonds_exclu'] or 0)
        f_n1 = _fonds_inclus_n1('depose_exclu', base, complet, fonds_reg, reponse)
        debut = f"Votre réponse : la ligne des provisions déposée pour {n1} "




        x_eff = _exclu_effectif(reponse, retraits)
        b_net = _p229_n1('depose_compris', base, reponse)
        if x_eff > b_net:
            apres_x = f"excluait {euros_fr(x)} de cotisation au fonds de travaux"
            if x_eff != x:
                apres_x += f", soit {euros_fr(x_eff)} une fois ôtée la part du bien prêté,"
            nets = ", nettes de la part du bien prêté (" if b_net != brut else " ("
            resultat.update(exclu_au_dela_de_b=True, composition_masquee=True,
                            point=_point_fonds_n1_a_renseigner(lien_soc, annee_n1, annee_n, 'question'),
                            texte_etat=(debut + apres_x + (" " if x_eff != x else ", ") + f"plus que les dépenses de copropriété "
                                        f"de {n1} rangées en ligne des provisions{nets}{euros_fr(b_net)}) : "
                                        "à vérifier (corrigez la réponse ou les dépenses)."))
        else:
            if x == fonds:
                resultat['texte_etat'] = (debut + "ne comprenait pas la cotisation au fonds de travaux : rien à réintégrer à "
                                          "ce titre.")
            elif x < fonds:
                resultat['texte_etat'] = (debut + f"excluait {euros_fr(x)} de cotisation au fonds de travaux ; les "
                                          f"{euros_fr(f_n1)} saisis depuis y restaient compris")
                if regularisation:
                    resultat['texte_etat'] += " : ils sont réintégrés ici."
                else:
                    resultat['texte_etat'] += ("." + fin_sans_regularisation + f" ; à réintégrer : au moins {euros_fr(f_n1)} "
                                               "— comptez-la dans le montant que vous saisissez.")
            else:
                resultat['texte_etat'] = (debut + f"excluait {euros_fr(x)} de cotisation au fonds de travaux (vos parts "
                                          f"d'aujourd'hui : {euros_fr(fonds)}) : rien à réintégrer à ce titre.")
            if nulles:
                resultat['texte_etat'] += f" Parts de {n1} à renseigner."
                resultat['composition_masquee'] = True
                resultat['point'] = _point_fonds_n1_a_renseigner(lien_soc, annee_n1, annee_n, 'parts')
        signaler_parts()
        return conclure('depose_exclu', nulles)
    garde_exclu_perimee = (reponse is not None and reponse['reponse'] == 'exclu' and not valide
                           and (reponse['fonds_exclu'] or 0) > 0)
    if depot['code'] == 'depose' and fonds == 0 and fonds_reg == 0 and not garde_exclu_perimee:
        return conclure('depose_sans_signal')
    if depot['code'] == 'depose':
        etat = 'depose_a_renseigner'
        vues = str(reponse['depot_vu']).split('#', 1)[1].split('|') if reponse else []
        rectificatives_vues = sum(1 for v in vues if v.endswith(':1'))
        if perimee_par_parts:
            resultat['question'] = 'parts_changees'
            x = int(reponse['fonds_exclu'] or 0)
            resultat['exclu_vu_offert'] = (x != fonds and 0 < x <= brut)
            if retraits['montant_fonds'] > 0:
                resultat['prefixe'] = (f"Le fonds de travaux des biens prêtés gratuitement ou loués en meublé "
                                       f"({euros_fr(retraits['montant_fonds'])}) n'est plus compté dans les provisions de {n1}. ")
            resultat['texte_question'] = (
                f"Vos parts du fonds de travaux de {n1} ont changé depuis votre réponse du {date_reponse} "
                f"({euros_fr(reponse['fonds_vu'])} → {euros_fr(fonds)}) : la ligne des provisions pour charges de copropriété "
                f"(229 de la 2044) de votre {nature} de {n1}, déposée le "
                f"{_date_fr_fonds(depot['dernier']['date_depot'])}, comprenait-elle la cotisation au fonds de travaux ?")
        elif perimee and reponse['reponse'] == 'compris' and depot['rectificatives'] > rectificatives_vues:
            resultat['question'] = 'rectificative'
            resultat['texte_question'] = (
                f"Une déclaration rectificative de {n1} a été saisie (déposée le "
                f"{_date_fr_fonds(depot['dernier']['date_depot'])}) après votre réponse du {date_reponse} : a-t-elle retiré "
                "la cotisation au fonds de travaux de la ligne des provisions pour charges de copropriété ?")
        else:
            resultat['question'] = 'depot'
            if perimee and reponse['reponse'] == 'non_deposee':
                resultat['prefixe'] = (f"Un dépôt de {n1} a été saisi depuis votre réponse « pas déposée » du "
                                       f"{date_reponse} : ")
            elif perimee:
                resultat['prefixe'] = f"Le dépôt de {n1} a changé depuis votre réponse du {date_reponse} : "
            resultat['texte_question'] = (
                f"La ligne des provisions pour charges de copropriété (229 de la 2044) de votre {nature} de {n1}, déposée le "
                f"{_date_fr_fonds(depot['dernier']['date_depot'])}, comprenait-elle la cotisation au fonds de travaux"
                f"{montant_parts} ?")
    elif (depot['code'] == 'a_confirmer' and not reponse_non_deposee_valide and (fonds > 0 or fonds_reg > 0)):
        etat = 'a_confirmer'
        resultat['question'] = 'depot_non_saisi'
        if perimee and reponse['reponse'] == 'non_deposee' and depot['motif'] == 'atteste':
            resultat['prefixe'] = (f"Le référentiel atteste maintenant un envoi de {n1}, contrairement à votre réponse « pas "
                                   f"déposée » du {date_reponse} : ")
        elif perimee:
            resultat['prefixe'] = f"La situation du dépôt de {n1} a changé depuis votre réponse du {date_reponse} : "
        if depot['motif'] == 'atteste':
            cause = "alors que le référentiel des échéances atteste un envoi"
        elif depot['motif'] == 'echeance_passee' and depot.get('echeance_etablie'):
            cause = f"alors que l'échéance du {_date_fr_fonds(depot['echeance'])} est passée"
        elif depot['motif'] == 'echeance_passee':
            cause = (f"alors que la date limite prudente du {_date_fr_fonds(depot['echeance'])} est dépassée (le délai de "
                     "l'année n'est pas encore publié)")
        else:
            cause = "et la table des échéances est illisible"
        resultat['texte_question'] = (
            f"Aucun dépôt de {n1} n'est saisi au registre {cause} : si la déclaration est déposée, saisissez son dépôt, "
            "puis répondez à la question sur le fonds de travaux.")
    elif renseignees == 0:
        if reponse_non_deposee_valide:
            resultat['rappel_non_deposee'] = _rappel_non_deposee(reponse, n1, resultat)
        return conclure('compris')
    elif nulles:
        resultat.update(composition_masquee=True,
                        texte_etat=f"Composition non affichée : la part du fonds de travaux de {n1} n'est pas renseignée "
                                   "pour toutes les dépenses.",
                        point=_point_fonds_n1_a_renseigner(lien_soc, annee_n1, annee_n, 'parts'))
        if reponse_non_deposee_valide:
            resultat['rappel_non_deposee'] = _rappel_non_deposee(reponse, n1, resultat)
        return conclure('partiel', nulles)
    else:
        f_n1 = _fonds_inclus_n1('exclu', base, complet, fonds_reg, reponse)
        if fonds_reg > 0 and f_n1 == 0:
            resultat['texte_etat'] = (f"Fonds de travaux de la régularisation ({euros_fr(fonds_reg)}) : non déduit en {n1}, "
                                      "rien à réintégrer.")
        signaler_parts()
        if reponse_non_deposee_valide:
            resultat['rappel_non_deposee'] = _rappel_non_deposee(reponse, n1, resultat)
        return conclure('exclu')


    resultat.update(tranchee=False, composition_masquee=True,
                    point=_point_fonds_n1_a_renseigner(lien_soc, annee_n1, annee_n, 'question'))
    signaler_parts()
    return conclure(etat, nulles)


def _depose_une_2072(conn, id_societe):
    """Documentation retirée de la version publique."""
    soc = conn.execute("SELECT regime_fiscal, forme_juridique FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
    return bool(soc) and entite_depose_2072(soc['regime_fiscal'], soc['forme_juridique'])


def _rappel_non_deposee(reponse, n1, resultat):
    """Documentation retirée de la version publique."""
    prudente = '~prudente' in str(reponse['depot_vu'])
    resultat['texte_rappel'] = (
        f"Votre réponse du {_date_fr_fonds(str(reponse['date_saisie'])[:10])} : déclaration de {n1} non déposée"
        + (" (donnée sous la date limite prudente ; le délai de l'année n'était pas publié)" if prudente else '')
        + ". Si elle a été déposée depuis, saisissez son dépôt : la réintégration en dépend.")
    return {'date': reponse['date_saisie'], 'prudente': prudente}


def _point_fonds_n1_a_renseigner(lien_soc, annee_n1, annee_n, nature):
    """Documentation retirée de la version publique."""
    if nature == 'question':
        return {'code': 'fonds_travaux_n1_a_renseigner',
                'message': (f"La régularisation des provisions (230 de la 2044) dépend de la déclaration déposée de {annee_n1} : "
                            "répondez à la question sur le fonds de travaux."),
                'lien': f"/fiscal/2072/{lien_soc}?annee={annee_n}#fonds-travaux-n1", 'libelle_lien': 'Répondre'}
    return {'code': 'fonds_travaux_n1_a_renseigner',
            'message': (f"Parts du fonds de travaux de {annee_n1} à renseigner : la régularisation des provisions "
                        "(230 de la 2044) reste provisoire ; saisissez 0,00 € si l'immeuble n'a pas de fonds de travaux."),
            'lien': f"/fiscal/2072/{lien_soc}?annee={annee_n1}#fonds-travaux", 'libelle_lien': f'Renseigner {annee_n1}'}


def _cles_fonds_n1(n1, rnr, proposition_est_none):
    """Documentation retirée de la version publique."""
    variantes = None
    detail = dict(n1)
    detail.pop('regs_retirees', None)
    base = {'brut': n1['brut'], 'fonds': n1['fonds'], 'retraits': n1['retraits']}
    complet, fonds_reg, annee_n1 = n1['complet'], n1['fonds_reg'], n1['annee_n1']
    if n1['etat'] in ETATS_FONDS_QUESTION and not proposition_est_none:
        def bouton(etat, reponse=None):
            return _proposition_230(_p229_n1(etat, base, reponse), _fonds_inclus_n1(etat, base, complet, fonds_reg, reponse),
                                    rnr)
        variantes = {'si_compris': bouton('depose_compris'),
                     'si_exclu': (bouton('depose_exclu', {'fonds_exclu': n1['fonds'], 'fonds_vu': n1['fonds']})
                                  if complet else None)}
        phrase_exclu = (euros_fr(variantes['si_exclu']) if variantes['si_exclu'] is not None
                        else f"saisissez d'abord les parts de {annee_n1}")
        if n1['question'] == 'parts_changees':
            valeurs = (f"Si la ligne déposée comprenait le fonds de travaux : réintégration de {euros_fr(variantes['si_compris'])}. "
                       f"Si elle excluait {euros_fr(n1['fonds'])} : {phrase_exclu}.")
            if n1['exclu_vu_offert']:
                variantes['si_exclu_vu'] = bouton('depose_exclu', {'fonds_exclu': n1['fonds_exclu_reponse'],
                                                                    'fonds_vu': n1['fonds']})
                valeurs += (f" Si elle excluait {euros_fr(n1['fonds_exclu_reponse'])} seulement : "
                            f"{euros_fr(variantes['si_exclu_vu'])}.")
        else:
            valeurs = (f"Si la ligne déposée comprenait le fonds de travaux : réintégration de "
                       f"{euros_fr(variantes['si_compris'])}. Si elle l'excluait : {phrase_exclu}.")
        detail['texte_valeurs'] = valeurs
    elif n1['etat'] in ETATS_FONDS_QUESTION:
        detail['texte_sans_regularisation'] = (
            (f"Aucune régularisation de charges de {annee_n1} n'est comptée (biens retirés). " if n1.get('regs_retirees')
             else f"Aucune régularisation de charges de {annee_n1} n'est saisie : aucune réintégration n'est calculée. ")
            + "Si la ligne déposée comprenait la cotisation au fonds de travaux"
            + (f" ({euros_fr(n1['fonds'])} d'après vos parts saisies)" if n1['fonds'] > 0 and n1['complet'] else '')
            + ", comptez-la dans le montant que vous saisissez.")
    return {'p229_brut': n1['brut'], 'fonds_n1': n1['fonds'], 'fonds_inclus_n1': n1['fonds_inclus'],
            'proposition_tranchee': n1['tranchee'], 'variantes': variantes, 'fonds_travaux_n1': detail}


def _ventiler_lignes_non_recuperables(lignes_r):
    """Documentation retirée de la version publique."""
    lignes_detail = []
    sous_total = 0
    nb_retenues = 0
    nb_retenues_non_nulles = 0
    for lg in lignes_r:
        libelle_libre = lg['poste'] if lg['poste_libre'] else ''
        exclu = poste_est_fonds_travaux(lg['poste'], libelle_libre)

        nature_ligne = lg.get('nature_fiscale') or DEDUCTIBLE
        non_deductible = nature_ligne == NON_DEDUCTIBLE
        entre_dans_rnr = ligne_entre_dans_rnr(lg['poste'], libelle_libre, nature_ligne)
        quote_part = int(lg['quote_part_locataire'] or 0)
        if entre_dans_rnr:
            sous_total += quote_part
            nb_retenues += 1
            if quote_part != 0:
                nb_retenues_non_nulles += 1
        lignes_detail.append({
            'poste':                 lg['poste'],
            'poste_libre':           bool(lg['poste_libre']),
            'quote_part_locataire':  quote_part,
            'exclu_fonds_travaux':   exclu,


            'nature_fiscale':        nature_ligne,
            'exclu_non_deductible':  non_deductible,
            'entre_dans_rnr':        entre_dans_rnr,





            'montant_total_syndic':  int(lg.get('montant_total_syndic') or 0),
        })
    return sous_total, lignes_detail, nb_retenues, nb_retenues_non_nulles


def _empreinte_qp_nr_nulles(lignes_detail):
    """Documentation retirée de la version publique."""


    retenues = [lg for lg in lignes_detail
                if lg.get('entre_dans_rnr', not lg['exclu_fonds_travaux'])]
    retenues_nulles = sorted(
        [lg['poste'],
         1 if lg['poste_libre'] else 0,
         int(lg.get('montant_total_syndic') or 0)]
        for lg in retenues
        if int(lg['quote_part_locataire'] or 0) == 0
    )
    if not retenues_nulles:
        return ''



















    canonique = json.dumps([len(retenues), retenues_nulles],
                           ensure_ascii=True, separators=(',', ':'))
    return hashlib.sha256(canonique.encode('utf-8')).hexdigest()


def empreinte_acquittement_qp_nr(id_reg):
    """Documentation retirée de la version publique."""
    lignes_r = fetchall(
        f"SELECT {COLONNES_LIGNES_NR} "
        f"FROM regularisation_lignes "
        f"WHERE id_reg = ? AND {CONDITION_LIGNE_NR} "
        f"ORDER BY id_reg, id_ligne",
        (id_reg,),
    )
    _, lignes_detail, _, _ = _ventiler_lignes_non_recuperables(lignes_r)
    return _empreinte_qp_nr_nulles(lignes_detail)
















_PERIMETRE_SOCIETE = """
    id_locataire IN (
        SELECT l.id_locataire FROM locataires l
        JOIN biens b ON b.id_bien = l.id_bien_affecte
        WHERE b.id_societe = ?
    )
"""


def acquitter_qp_nr_nulles(id_reg, id_societe, annee_regularisation, empreinte):
    """Documentation retirée de la version publique."""
    if not empreinte:
        return False
    with get_db_context(commit=True) as conn:
        cur = conn.execute(
            f"""
            UPDATE regularisations_charges
            SET qp_nr_zero_acquittee_empreinte = ?,
                qp_nr_zero_acquittee_le = ?
            WHERE id_reg = ?
              AND annee = ?
              AND statut = 'Régularisé'
              AND COALESCE(archive, 0) = 0
              AND {_PERIMETRE_SOCIETE}
            """,
            (empreinte, datetime.now().isoformat(timespec='seconds'),
             id_reg, annee_regularisation, id_societe),
        )
        return cur.rowcount == 1


def revenir_sur_acquittement_qp_nr(id_reg, id_societe):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        cur = conn.execute(
            f"""
            UPDATE regularisations_charges
            SET qp_nr_zero_acquittee_empreinte = '',
                qp_nr_zero_acquittee_le = ''
            WHERE id_reg = ?
              AND qp_nr_zero_acquittee_empreinte != ''
              AND {_PERIMETRE_SOCIETE}
            """,
            (id_reg, id_societe),
        )
        if cur.rowcount == 1:
            return 'retire'

        dans_perimetre = conn.execute(
            f"SELECT 1 FROM regularisations_charges "
            f"WHERE id_reg = ? AND {_PERIMETRE_SOCIETE}",
            (id_reg, id_societe),
        ).fetchone()
    return 'rien_a_retirer' if dans_perimetre else 'hors_perimetre'


def calculer_proposition_reintegration_copro(id_societe, annee, aujourdhui=None):
    """Calcule la proposition semi-automatique de réintégration des
    provisions de copropriété N-1 — D3 (jamais saisie automatiquement, D2).

    Pour la société S et l'année de déclaration A (la proposition porte sur
    les provisions déduites l'année précédente, A-1) :

        P229 = Σ dépenses de S, catégorie mappée case 229
               (_case_pour_categorie), recuperable=0, archive=0, année A-1,
               HORS dépenses générées par le pont lot fiscal 5
               (id_regularisation_source IS NULL) — ces dépenses sont des
               charges réelles déjà constatées, pas des provisions : elles
               ne se réintègrent pas une seconde fois.
               ⚠ IR-1 : P229 est ce qui a RÉELLEMENT été déduit en A-1, établi
               par `_fonds_travaux_n1` (la cotisation au fonds de travaux n'est
               pas une provision) : B − F quand A-1 n'est pas déposée, la
               réponse du bailleur quand elle l'est ; aux états « à
               renseigner » deux valeurs (`variantes`), jamais « la
               proposition » (`proposition_tranchee` faux).
        RNR   = Σ quote_part_locataire des lignes de régularisation
                (regularisation_lignes) recuperable=0, HORS fonds travaux
                ALUR (poste_est_fonds_travaux, D6) ET HORS lignes déclarées
                `nature_fiscale = 'non_deductible'` (OR-C1, CGI art. 31 :
                RNR = charges non récupérables ET déductibles ; décision
                unique `ligne_entre_dans_rnr`, deux mécanismes qui coexistent :
                le fonds travaux est exclu par son NOM, la nature est un choix
                explicite du bailleur), sur les régularisations
                de S dont annee=A-1, statut='Régularisé', archive=0.
                ⚠ D5 (Mission Q3/Q4, 2026-07-29) : cette jointure N'EST
                PAS identique à celle de
                db/loyers.py::resoudre_cible_depense_regularisation — le
                jumeau fait un LEFT JOIN et renvoie explicitement None
                quand le bien ou la société manque ; ici la requête reste
                un INNER JOIN filtré par société, et les régularisations
                orphelines (locataire sans société résolvable) sont
                traitées par une requête séparée (regularisations_sans_
                societe, D2) — jamais comptées dans ce RNR-ci.

    S'il n'existe AUCUNE régularisation 'Régularisé' d'exercice A-1 pour S,
    la proposition est None (saisie libre uniquement) — même si P229 > 0 :
    le bailleur n'a alors aucune base de calcul RNR fiable.

    ⚠ CAS VOISIN, TRANCHÉ AUTREMENT PAR LE BAILLEUR (29/07). Une
    régularisation qui existe mais n'a AUCUNE ligne de ventilation — la
    production normale du workflow guidé, qui ne saisit qu'un montant
    global — n'a pas non plus de base RNR fiable : sa part non récupérable
    est INCONNUE, pas nulle, et la proposition dégénère silencieusement vers
    P229 entier. On aurait pu, par symétrie avec l'alinéa ci-dessus, rendre
    `proposition = None`. **Arbitrage du bailleur, verbatim : « la case D3
    doit ALERTER, pas refuser. »** La proposition est donc conservée, et
    `regularisations_sans_ventilation` nomme les régularisations concernées.
    Même doctrine que les charges réelles négatives (27/07) : accepter et
    alerter, jamais refuser.

    Args:
        id_societe (str)
        annee (int|str) : année de déclaration A.

    Returns:
        dict : {
            'proposition': int|None,
            'p229':        int,
            'rnr':         int,
            # IR-1 (additifs, aux DEUX retours) : `p229_brut` (B), `fonds_n1`
            # (F), `proposition_tranchee` (False aux états « à renseigner » :
            # `proposition` n'est alors qu'une référence interne P(B − F)),
            # `variantes` (None, ou {'si_compris', 'si_exclu'}), `fonds_travaux_n1`
            # (l'état, le dépôt, la réponse, la question, le point, les textes).
            # OR-C1 (additifs) : les trois composantes de la notice 2044,
            # rubrique 230 -- non déductibles + récupérables + solde =
            # proposition (quand elle n'est pas bornée et qu'aucune
            # composante n'est négative). `composante_solde = proposition -
            # non_deductibles - recuperables` (solde positif des provisions
            # non utilisées). `composante_non_deductibles` = lignes marquées
            # non déductibles + fonds de travaux exclu du RNR ; sa part
            # fonds de travaux : `composante_dont_fonds_travaux`.
            # `composition_affichable` False => `composition_motif` ('borne_basse',
            # 'borne_haute', 'ventilation_incomplete' ou 'composante_negative') dit pourquoi.
            'composante_non_deductibles': int,
            'composante_dont_fonds_travaux': int,
            'composante_recuperables':    int,
            'composante_solde':           int|None,
            'composition_affichable':     bool,
            'composition_motif':          str|None,
            'rnr_quote_parts_absentes': bool,  # des lignes NR retenues
                # existent mais TOUTES leurs quotes-parts sont à 0 (flux de
                # saisie réels : Gemma et le formulaire pré-remplissent 0
                # pour les postes non récupérables) — la proposition dégénère
                # alors en P229 entier : le calcul interne peut être surestimé ; à signaler
                # au bailleur comme information (revue adversariale 16/07, MOYEN-2 fiscal).
            'regularisations_sans_ventilation': [
                {'id_reg', 'locataire', 'adresse'}, ...
            ],  # AUCUN poste saisi : part non récupérable INCONNUE, et non
                # nulle. Témoin DISTINCT du précédent — « des postes à 0 € »
                # et « aucun poste » appellent des gestes opposés (vérifier
                # des montants, ou ventiler). Les confondre rendrait
                # l'avertissement inactionnable.
            'regularisations': [
                {'id_reg', 'locataire', 'adresse',
                 'lignes_non_recuperables': [...], 'sous_total_rnr',
                 'sans_ventilation': bool},
                ...
            ],
            'regularisations_sans_societe': [
                {'id_reg', 'locataire', 'rnr_non_compte'}, ...
            ],  # D2 (Q3b) : régularisations 'Régularisé' de A-1 dont le
                # locataire n'a NI bien ni société résolvable — non
                # comptées dans p229/rnr/proposition ci-dessus (aucun
                # centime ne change), nommées ici pour que le bailleur
                # sache qu'une part non récupérable existe hors de toute
                # société.
            'regularisations_ventilation_incomplete': [
                {'id_reg', 'locataire', 'adresse', 'total_decompte',
                 'somme_qp_recuperable', 'ecart', 'sens'}, ...
            ],  # D3 (Q4) : décompte partiellement ventilé — au moins une
                # ligne existe (sinon : regularisations_sans_ventilation),
                # total_decompte_syndic > 0, et l'écart avec la somme des
                # quotes-parts RÉCUPÉRABLES dépasse 100 centimes (seuil
                # repris de checkCoherence, regularisation_form.html).
                # 'sens' : 'insuffisante' (somme < décompte, postes
                # manquants — compléter la ventilation) ou 'excedentaire'
                # (somme > décompte, poste saisi en trop — corriger un
                # poste ou vérifier le décompte). Correction adversariale
                # (29/07 soir) : les deux sens appellent des gestes
                # OPPOSÉS, jamais le même conseil.
                # ⚠ R8 (ronde 2, panel 29/07 soir) — LIMITE STRUCTURELLE,
                # NON RÉPARABLE (aucun total de référence côté NON
                # récupérable n'existe dans le schéma) : ce témoin compare
                # des lignes RÉCUPÉRABLES (COALESCE(recuperable,1)=1) ; le
                # RNR ci-dessus somme les lignes NON récupérables
                # (recuperable=0). Les deux ensembles sont DISJOINTS. Un
                # écart détecté ici est un INDICE qu'une ventilation est
                # incomplète (donc que la part non récupérable pourrait,
                # elle aussi, être incomplète) — CE N'EST PAS une mesure ni
                # un majorant de l'impact sur le RNR ou sur `proposition`.
                # Un poste d'honoraires non récupérable oublié, avec un
                # décompte par ailleurs parfaitement couvert côté
                # récupérable, laisse ce témoin MUET alors que le calcul interne peut être
                # surestimé — précisément le type de
                # poste manquant que ce témoin ne peut pas voir. Ne pas
                # lire 'ecart' comme un montant de RNR sous-estimé.
        }

    Limitation documentée (revue 16/07, mineur) : les quotes-parts NR sont
    sommées PAR RÉGULARISATION — si le même décompte annuel d'un bien est
    saisi intégralement sur DEUX locataires successifs (déménagement en
    cours d'année), le RNR peut être compté deux fois (proposition
    sous-estimée, sens sur-déclaration impossible : max(0, ...) écrête à 0).
    """
    annee = int(annee)
    annee_precedente = annee - 1









































    regs_orphelines_rows = fetchall(
        """
        SELECT rc.id_reg, rc.id_locataire,
               CASE WHEN l.id_locataire IS NULL THEN 'Locataire supprimé'
                    ELSE COALESCE(NULLIF(l.identite_complete, ''), '(sans nom)')
               END AS locataire
        FROM regularisations_charges rc
        LEFT JOIN locataires l ON l.id_locataire = rc.id_locataire
        LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte
        LEFT JOIN societes s ON s.id_societe = b.id_societe
        WHERE rc.annee = ?
          AND rc.statut = 'Régularisé'
          AND COALESCE(rc.archive, 0) = 0
          AND (l.id_locataire IS NULL -- T7 : redondante, gardee pour nommer R2 (voir commentaire ci-dessus)
               OR l.id_bien_affecte IS NULL OR TRIM(l.id_bien_affecte) = ''
               OR b.id_bien IS NULL OR b.id_societe IS NULL OR TRIM(b.id_societe) = ''
               OR s.id_societe IS NULL)
        ORDER BY rc.id_reg
        """,
        (annee_precedente,),
    )
    regularisations_sans_societe = []
    if regs_orphelines_rows:
        ids_orphelins = [r['id_reg'] for r in regs_orphelines_rows]
        marques_orph = ','.join('?' * len(ids_orphelins))






        nb_par_reg_orph = {
            row['id_reg']: int(row['n'])
            for row in fetchall(
                f"SELECT id_reg, COUNT(*) AS n FROM regularisation_lignes "
                f"WHERE id_reg IN ({marques_orph}) GROUP BY id_reg",
                ids_orphelins,
            )
        }
        lignes_nr_orphelines = {}
        for row in fetchall(
            f"SELECT {COLONNES_LIGNES_NR} "
            f"FROM regularisation_lignes "
            f"WHERE id_reg IN ({marques_orph}) AND {CONDITION_LIGNE_NR} "
            f"ORDER BY id_reg, id_ligne",
            ids_orphelins,
        ):
            lignes_nr_orphelines.setdefault(row['id_reg'], []).append(row)
        for r_orph in regs_orphelines_rows:
            lignes_orph = lignes_nr_orphelines.get(r_orph['id_reg'], [])
            (sous_total_orph, _detail_orph, nb_retenues_orph,
             _nb_nn_orph) = _ventiler_lignes_non_recuperables(lignes_orph)
            regularisations_sans_societe.append({
                'id_reg':             r_orph['id_reg'],
                'id_locataire':       r_orph['id_locataire'],
                'locataire':          r_orph['locataire'],
                'rnr_non_compte':     sous_total_orph,





                'sans_ventilation':   nb_par_reg_orph.get(r_orph['id_reg'], 0) == 0,
                'nb_lignes_retenues': nb_retenues_orph,
            })






















    regs_rows = fetchall(
        """
        SELECT rc.id_reg, rc.id_locataire, l.identite_complete AS locataire,
               b.id_bien AS id_bien, b.adresse_complete AS adresse, rc.total_decompte_syndic,
               rc.qp_nr_zero_acquittee_empreinte, rc.qp_nr_zero_acquittee_le
        FROM regularisations_charges rc
        JOIN locataires l ON l.id_locataire = rc.id_locataire
        JOIN biens b ON b.id_bien = l.id_bien_affecte
        WHERE b.id_societe = ?
          AND rc.annee = ?
          AND rc.statut = 'Régularisé'
          AND COALESCE(rc.archive, 0) = 0
        ORDER BY rc.id_reg
        """,
        (id_societe, annee_precedente),
    )







    from db.plancher import annee_plancher
    regularisations_bien_retire = []
    calcul_n1 = None
    if regs_rows and annee_precedente >= annee_plancher():
        calcul_n1 = resultat_ir(id_societe, annee_precedente)
        entiers = _biens_retires_n1(calcul_n1)[0]
        sortantes = [r for r in regs_rows if r['id_bien'] in entiers]
        if sortantes:
            regs_rows = [r for r in regs_rows if r['id_bien'] not in entiers]
            ids_sortantes = [r['id_reg'] for r in sortantes]
            marques_sortantes = ','.join('?' * len(ids_sortantes))
            lignes_sortantes = {}
            for row in fetchall(
                f"SELECT {COLONNES_LIGNES_NR} "
                f"FROM regularisation_lignes "
                f"WHERE id_reg IN ({marques_sortantes}) AND {CONDITION_LIGNE_NR} "
                f"ORDER BY id_reg, id_ligne",
                ids_sortantes,
            ):
                lignes_sortantes.setdefault(row['id_reg'], []).append(row)

            nb_par_reg_sortantes = {
                row['id_reg']: int(row['n'])
                for row in fetchall(
                    f"SELECT id_reg, COUNT(*) AS n FROM regularisation_lignes "
                    f"WHERE id_reg IN ({marques_sortantes}) GROUP BY id_reg",
                    ids_sortantes,
                )
            }
            for r in sortantes:
                sous_total_s, _detail_s, nb_retenues_s, _nb_nn_s = _ventiler_lignes_non_recuperables(
                    lignes_sortantes.get(r['id_reg'], []))
                regularisations_bien_retire.append({
                    'id_reg':         r['id_reg'],
                    'id_locataire':   r['id_locataire'],
                    'locataire':      r['locataire'],
                    'adresse':        r['adresse'],
                    'rnr_non_compte': sous_total_s,
                    'sans_ventilation':   nb_par_reg_sortantes.get(r['id_reg'], 0) == 0,
                    'nb_lignes_retenues': nb_retenues_s,
                })

    if not regs_rows:
        with get_db_context() as conn_n1:
            n1 = _fonds_travaux_n1(conn_n1, id_societe, annee_precedente, 0, aujourdhui, regularisation=False,
                                   calcul_n1=calcul_n1, regs_retirees=bool(regularisations_bien_retire))
        p229 = n1['p229']
        cles_n1 = _cles_fonds_n1(n1, 0, True)
        if n1['point_parts_si_borne']:
            cles_n1['fonds_travaux_n1']['point'] = _point_fonds_n1_a_renseigner(
                quote(str(id_societe), safe=''), annee_precedente, annee_precedente + 1, 'parts')








        return {'proposition': None, 'p229': p229, 'rnr': 0,
                **_composition_proposition(p229, 0, None, 0, 0),
                **cles_n1,
                'rnr_quote_parts_absentes': False,
                'regularisations_sans_ventilation': [],
                'rnr_quote_parts_partielles': [],
                'rnr_quote_parts_partielles_acquittees': [],
                'regularisations': [],
                'regularisations_sans_societe': regularisations_sans_societe,
                'regularisations_bien_retire': regularisations_bien_retire,
                'regularisations_ventilation_incomplete': []}
















    ids_regs = [r['id_reg'] for r in regs_rows]
    marques = ','.join('?' * len(ids_regs))
    nb_par_reg = {
        row['id_reg']: int(row['n'])
        for row in fetchall(
            f"SELECT id_reg, COUNT(*) AS n FROM regularisation_lignes "
            f"WHERE id_reg IN ({marques}) GROUP BY id_reg",
            ids_regs,
        )
    }







    lignes_nr_par_reg = {}
    for row in fetchall(
        f"SELECT {COLONNES_LIGNES_NR} "
        f"FROM regularisation_lignes "
        f"WHERE id_reg IN ({marques}) AND {CONDITION_LIGNE_NR} "
        f"ORDER BY id_reg, id_ligne",
        ids_regs,
    ):
        lignes_nr_par_reg.setdefault(row['id_reg'], []).append(row)

























    somme_qp_recuperable_par_reg = {
        row['id_reg']: int(row['total'] or 0)
        for row in fetchall(
            f"SELECT id_reg, SUM(quote_part_locataire) AS total "
            f"FROM regularisation_lignes "
            f"WHERE id_reg IN ({marques}) AND COALESCE(recuperable, 1) = 1 "
            f"GROUP BY id_reg",
            ids_regs,
        )
    }

    regularisations_detail = []
    sans_ventilation = []
    ventilation_incomplete_liste = []
    quote_parts_partielles = []
    quote_parts_partielles_acquittees = []
    rnr = 0


    composante_non_deductibles = 0
    composante_dont_fonds_travaux = 0
    composante_recuperables = 0
    nb_lignes_nr_retenues = 0
    nb_lignes_nr_non_nulles = 0
    for r in regs_rows:
















        aucune_ventilation = nb_par_reg.get(r['id_reg'], 0) == 0
        if aucune_ventilation:
            sans_ventilation.append({
                'id_reg':      r['id_reg'],
                'id_locataire': r['id_locataire'],
                'locataire':   r['locataire'],
                'adresse':     r['adresse'],
            })

        lignes_r = lignes_nr_par_reg.get(r['id_reg'], [])
        (sous_total, lignes_detail, nb_retenues,
         nb_retenues_non_nulles) = _ventiler_lignes_non_recuperables(lignes_r)
        nb_lignes_nr_retenues += nb_retenues
        nb_lignes_nr_non_nulles += nb_retenues_non_nulles
        rnr += sous_total




        composante_non_deductibles += sum(
            int(lg['quote_part_locataire'] or 0) for lg in lignes_detail
            if lg['exclu_non_deductible'] or lg['exclu_fonds_travaux'])
        composante_dont_fonds_travaux += sum(
            int(lg['quote_part_locataire'] or 0) for lg in lignes_detail if lg['exclu_fonds_travaux'])
        composante_recuperables += int(somme_qp_recuperable_par_reg.get(r['id_reg'], 0))

















































        if nb_retenues > 0 and nb_retenues_non_nulles < nb_retenues:




























            empreinte = _empreinte_qp_nr_nulles(lignes_detail)
            acquittee = bool(
                empreinte
                and (r.get('qp_nr_zero_acquittee_empreinte') or '') == empreinte
            )
            entree = {
                'id_reg':       r['id_reg'],
                'id_locataire': r['id_locataire'],
                'locataire':    r['locataire'],
                'adresse':      r['adresse'],
                'nb_lignes':    nb_retenues,
                'nb_renseignees': nb_retenues_non_nulles,




                'empreinte':    empreinte,
                'acquittee_le': (r.get('qp_nr_zero_acquittee_le') or ''),
            }
            if acquittee:
                quote_parts_partielles_acquittees.append(entree)
            else:
                quote_parts_partielles.append(entree)














        total_decompte = int(r['total_decompte_syndic'] or 0)
        ventilation_incomplete = False
        ecart_ventilation = 0
        sens_ventilation = None
        if not aucune_ventilation and total_decompte > 0:
            somme_recuperable = int(somme_qp_recuperable_par_reg.get(r['id_reg'], 0))
            ecart_ventilation = abs(total_decompte - somme_recuperable)
            if ecart_ventilation > 100:
                ventilation_incomplete = True












                sens_ventilation = (
                    'insuffisante' if somme_recuperable < total_decompte
                    else 'excedentaire'
                )
                ventilation_incomplete_liste.append({
                    'id_reg':               r['id_reg'],
                    'id_locataire':         r['id_locataire'],
                    'locataire':            r['locataire'],
                    'adresse':              r['adresse'],
                    'total_decompte':       total_decompte,
                    'somme_qp_recuperable': somme_recuperable,
                    'ecart':                ecart_ventilation,
                    'sens':                 sens_ventilation,
                })

        regularisations_detail.append({
            'id_reg':                  r['id_reg'],
            'locataire':               r['locataire'],
            'adresse':                 r['adresse'],
            'lignes_non_recuperables': lignes_detail,
            'sous_total_rnr':          sous_total,


            'sans_ventilation':        aucune_ventilation,
            'ventilation_incomplete':  ventilation_incomplete,
            'ecart_ventilation':       ecart_ventilation,
            'sens_ventilation':        sens_ventilation,
        })























































    rnr_quote_parts_absentes = (nb_lignes_nr_retenues > 0
                                and nb_lignes_nr_non_nulles == 0)






    if rnr_quote_parts_absentes:
        quote_parts_partielles = []
        quote_parts_partielles_acquittees = []



    with get_db_context() as conn_n1:
        n1 = _fonds_travaux_n1(conn_n1, id_societe, annee_precedente, composante_dont_fonds_travaux, aujourdhui,
                               calcul_n1=calcul_n1)
    p229 = n1['p229']
    cles_n1 = _cles_fonds_n1(n1, rnr, False)



    composante_non_deductibles = composante_non_deductibles - composante_dont_fonds_travaux + n1['dont']
    composante_dont_fonds_travaux = n1['dont']
    proposition = _proposition_230(p229, n1['fonds_inclus'], rnr)
    if n1['point_parts_si_borne'] and (proposition < p229 or n1['etat'] == 'compris'):





        cles_n1['fonds_travaux_n1']['point'] = _point_fonds_n1_a_renseigner(
            quote(str(id_societe), safe=''), annee_precedente, annee_precedente + 1, 'parts')






    ventilation_a_verifier = bool(sans_ventilation or ventilation_incomplete_liste or quote_parts_partielles
                                  or (rnr_quote_parts_absentes and p229 > 0))
    composition = _composition_proposition(p229, rnr, proposition, composante_non_deductibles,
                                           composante_recuperables, composante_dont_fonds_travaux,
                                           ventilation_a_verifier, n1['composition_masquee'], n1['fonds_inclus'])
    return {
        'proposition':     proposition,
        'p229':            p229,
        'rnr':             rnr,
        **composition,
        **cles_n1,













        'rnr_quote_parts_absentes': rnr_quote_parts_absentes,
        'regularisations_sans_ventilation': sans_ventilation,






        'rnr_quote_parts_partielles': quote_parts_partielles,











        'rnr_quote_parts_partielles_acquittees': quote_parts_partielles_acquittees,
        'regularisations': regularisations_detail,
        'regularisations_sans_societe': regularisations_sans_societe,
        'regularisations_bien_retire': regularisations_bien_retire,
        'regularisations_ventilation_incomplete': ventilation_incomplete_liste,
    }




