"""Documentation retirée de la version publique."""
from urllib.parse import quote

from db.biens_immeubles import biens_de_l_immeuble, immeuble_du_bien
from ._commun import euros_fr
from .moteur_ir import LIGNES_PAR_BIEN, _totaux_240_261

LIBELLES_ANNEXE = {
    '211': "Montant brut des fermages ou loyers encaissés",
    '221': "Frais d'administration et de gestion",
    '222': "Autres frais de gestion (forfait de 20 € par local)",
    '223': "Primes d'assurance",
    '224': "Dépenses de réparation, d'entretien et d'amélioration",
    '225': "Charges récupérables non récupérées au départ du locataire",
    '227': "Impositions (y compris la CRL payée au titre de l'année)",
    '229': "Provisions pour charges de copropriété payées au titre de l'année",
    '230': "Régularisation des provisions pour charges de copropriété déduites au titre de l'année antérieure",
    '240': "Total des déductions, frais et charges",
    '250': "Intérêts des emprunts",
    '261': "Revenu (+) ou déficit (−) de l'immeuble",
}

FORFAIT_PAR_LOCAL = 2000

def membre_sans_objet(archive, entree):
    """Documentation retirée de la version publique."""
    entree = entree or {}
    return (bool(archive) and not any(entree.get(code) for code in LIGNES_PAR_BIEN)
            and not entree.get('pret_gratuit') and not entree.get('pret_gratuit_partiel')
            and not entree.get('meuble_hors_2044'))

def immeubles_du_cadre(ids_biens, archives, par_bien, rattachements):
    """Documentation retirée de la version publique."""
    sans_objet = {m for m in ids_biens if membre_sans_objet(m in archives, par_bien.get(m))}
    sortie = []
    for code in ids_biens:
        if immeuble_du_bien(code, rattachements) != code:
            continue
        membres = biens_de_l_immeuble(code, list(ids_biens), rattachements)
        if all(m in sans_objet for m in membres):
            continue
        sortie.append((code, membres, [m for m in membres if m not in sans_objet]))
    return sortie

def annee_n1_connue(annee, plancher):
    """Documentation retirée de la version publique."""
    return annee - 1 >= plancher

TEXTE_REGUL_SANS_IMMEUBLE = ("La régularisation des provisions de copropriété ({montant}) est saisie pour toute la société : "
                             "la ligne 14 de chaque immeuble concerné est à reporter à la main sur la déclaration.")
TEXTE_REGUL_CONTRADICTION = ("La régularisation des provisions de copropriété ({montant}) est saisie, mais aucun immeuble ne peut la "
                             "recevoir : tous étaient prêtés gratuitement toute l'année précédente. Vérifiez le montant saisi.")
TEXTE_REGUL_AUCUN_IMMEUBLE = ("La régularisation des provisions de copropriété ({montant}) est saisie, mais la déclaration ne décrit "
                              "aucun immeuble : elle est à reporter à la main sur la déclaration.")

def _enumerer(elements):
    """Documentation retirée de la version publique."""
    elements = list(elements)
    if len(elements) <= 1:
        return ''.join(elements)
    return ', '.join(elements[:-1]) + ' et ' + elements[-1]

def _etat_pret_n1(biens_n1, prets_n1):
    """Documentation retirée de la version publique."""
    if not biens_n1:
        return None
    entrees = [prets_n1.get(m) or {} for m in biens_n1]
    if not all(e.get('annee_entiere') for e in entrees):
        return None
    return 'dates' if any(e.get('dates_a_confirmer') for e in entrees) else 'certain'

def decision_regularisation(immeubles, prets_n1, n1_connue):
    """Documentation retirée de la version publique."""
    zeros, candidats, en_dates = [], [], []
    for im in immeubles:
        etat = _etat_pret_n1(im['biens_n1'], prets_n1)
        if etat == 'certain' and n1_connue:
            zeros.append(im['code'])
        else:
            candidats.append(im)
            if etat == 'dates':
                en_dates.append(im)
    decision = {'cas': 'a_renseigner', 'immeuble': None, 'zeros': zeros, 'concernes': [], 'irait_a': None, 'attente_dates': []}
    if not immeubles:
        decision['cas'] = 'aucun'
    elif len(zeros) == len(immeubles):
        decision.update(cas='contradiction', concernes=[im['code'] for im in immeubles])
    elif len(immeubles) == 1:
        decision.update(cas='unique', immeuble=immeubles[0]['code'])
    elif n1_connue and len(candidats) == 1:
        decision.update(cas='sur', immeuble=candidats[0]['code'])
    else:
        decision['concernes'] = [im['code'] for im in (candidats or immeubles)]
        restants = [im for im in candidats if im not in en_dates]
        if n1_connue and en_dates and len(restants) == 1:
            decision['irait_a'] = {'code': restants[0]['code'], 'adresse': restants[0]['adresse']}
            for im in en_dates:
                biens = [m for m in im['biens_n1'] if (prets_n1.get(m) or {}).get('dates_a_confirmer')]
                adresses = (im.get('adresses') or {})
                du_bien = list(dict.fromkeys(adresses.get(m) or m for m in biens))
                decision['attente_dates'].append({'code': im['code'], 'adresse': _enumerer(du_bien) if du_bien else im['adresse'],
                                                  'adresses': du_bien or [im['adresse']], 'biens': biens})
    return decision

def point_regularisation(decision, montant, id_societe, annee):
    """Documentation retirée de la version publique."""
    if not montant or decision['immeuble'] is not None:
        return None
    lien = f"/fiscal/2072/{quote(str(id_societe), safe='')}?annee={annee}"
    if decision['cas'] == 'contradiction':
        return {'code': 'regularisation_copro_contradiction', 'nombre': 1, 'montant': montant,
                'message': TEXTE_REGUL_CONTRADICTION.format(montant=euros_fr(montant)),
                'lien': f"{lien}#reintegration-montant", 'libelle_lien': 'Vérifier le montant saisi'}
    texte = TEXTE_REGUL_AUCUN_IMMEUBLE if decision['cas'] == 'aucun' else TEXTE_REGUL_SANS_IMMEUBLE
    point = {'code': 'regularisation_copro_sans_immeuble', 'nombre': 1, 'montant': montant,
             'message': texte.format(montant=euros_fr(montant)), 'lien': lien, 'libelle_lien': 'Voir la 2072'}
    if decision['irait_a']:
        attente = decision['attente_dates']
        adresses = _enumerer([a for entree in attente for a in entree.get('adresses') or [entree['adresse']]])
        biens = [b for a in attente for b in a['biens']]
        pluriel = len(biens) > 1
        point.update(
            message=(f"La régularisation des provisions de copropriété ({euros_fr(montant)}) irait à {decision['irait_a']['adresse']} : "
                     f"les dates {'des prêts gratuits' if pluriel else 'du prêt gratuit'} de {adresses} en {annee - 1} sont à confirmer. "
                     f"Confirmez-les sur la fiche {'de chaque bien' if pluriel else 'du bien'}."),
            nombre=len(biens), biens=biens, libelle_lien='Confirmer les dates',
            lien=(f"/biens/{quote(str(biens[0]), safe='')}/modifier#carte-occupation-gratuite" if len(biens) == 1 else '/biens'))
    return point

def annexes_par_immeuble(calcul, rattachements, archives=()):
    """Documentation retirée de la version publique."""
    par_immeuble, biens, ordre = {}, {}, []
    non_reparti = {code: 0 for code in LIGNES_PAR_BIEN}
    for cle, entree in calcul['par_bien'].items():
        if cle == '':
            cible, code_immeuble = non_reparti, ''
        else:
            code_immeuble = immeuble_du_bien(cle, rattachements)
            cible = par_immeuble.setdefault(code_immeuble, {code: 0 for code in LIGNES_PAR_BIEN})
            membres = biens.setdefault(code_immeuble, [])
            if not membre_sans_objet(cle in archives, entree):
                membres.append(cle)
        if code_immeuble not in ordre:
            ordre.append(code_immeuble)
        for code in LIGNES_PAR_BIEN:
            cible[code] += entree.get(code, 0)
    for lignes in list(par_immeuble.values()) + [non_reparti]:
        lignes['215'] = lignes['211']
        _totaux_240_261(lignes)
    return {
        'par_immeuble': par_immeuble, 'non_reparti': non_reparti, 'biens': biens, 'ordre': ordre,
        'locaux_forfait': {code: lignes['222'] // FORFAIT_PAR_LOCAL for code, lignes in par_immeuble.items()},
    }

def controle_annexes(annexes, lignes_societe):
    """Documentation retirée de la version publique."""
    en_attente = (annexes.get('regularisation_230') or {}).get('en_attente') or {}
    sortie = []
    for code, libelle in LIBELLES_ANNEXE.items():
        somme = sum(lignes[code] for lignes in annexes['par_immeuble'].values())
        reparti = annexes['non_reparti'][code]
        societe = lignes_societe[code]
        attente = en_attente.get(code, 0)
        sortie.append({'code': code, 'libelle': libelle, 'somme_annexes': somme, 'non_reparti': reparti, 'en_attente': attente,
                       'societe': societe, 'egal': somme + reparti + attente == societe})
    return sortie

LIGNES_REPARTIES = ('221', '223', '224', '227', '229', '250')

STATUTS = ('attribue', 'prete', 'a_renseigner', 'non_offert')

MOTIFS_NON_ATTRIBUE = ('prete', 'absent', 'a_renseigner', 'non_offert', 'aucun_participant')

STATUT_DU_RANG = {1: 'prete', 2: 'attribue', 3: 'non_offert', 4: 'attribue', 5: 'attribue', 6: 'a_renseigner'}

def _participants_parts_egales(immeubles):
    """Documentation retirée de la version publique."""
    return [code for code, statut in immeubles if statut != 'non_offert']

def _choix_de(choix, origine, ident):
    """Documentation retirée de la version publique."""
    for cle in ((origine, ident), (origine, str(ident))):
        if cle in choix:
            return True, choix[cle]
    return False, None

def repartir_charges_communes(annexes, immeubles, charges, choix, cles, rattachements, reste_arrondi, regularisation=None):
    """Documentation retirée de la version publique."""
    from db.repartition import repartir_detail
    statut = dict(immeubles)
    for code, etat in statut.items():
        if etat not in STATUTS:
            raise ValueError(f"Statut d'immeuble inconnu pour {code} : {etat!r}.")
    par_immeuble = {code: dict(lignes) for code, lignes in annexes['par_immeuble'].items()}
    non_reparti = dict(annexes['non_reparti'])
    non_attribue = {motif: 0 for motif in MOTIFS_NON_ATTRIBUE}
    sortie = {
        'par_immeuble': par_immeuble, 'non_reparti': non_reparti,
        'biens': {code: list(ids) for code, ids in annexes['biens'].items()}, 'ordre': list(annexes['ordre']),
        'locaux_forfait': dict(annexes['locaux_forfait']),
        'charges': [], 'lignes_fermees': [], 'non_attribue': non_attribue, 'defaut_applique': False,
        'colonnes_reste': {'en_attente': False, 'non_attribue': False}, 'restes_par_immeuble': {},
    }
    restes_par_immeuble = sortie['restes_par_immeuble']
    if regularisation is not None:
        attente = _poser_regularisation(sortie, regularisation)
        for lignes in list(par_immeuble.values()) + [non_reparti]:
            lignes['215'] = lignes['211']
            _totaux_240_261(lignes)
        if attente is not None:
            _totaux_240_261(attente)
            sortie['regularisation_230']['en_attente'] = {'230': attente['230'], '240': attente['240'], '261': attente['261']}
    if not [code for code, etat in immeubles if etat != 'prete']:
        return sortie

    fermees = sortie['lignes_fermees']
    for code in LIGNES_REPARTIES:
        attendu = non_reparti[code] - reste_arrondi.get(code, 0)
        detail = sum(entree['montant'] for entree in charges if entree['code'] == code)
        if detail != attendu:
            fermees.append({'code': code, 'libelle': LIBELLES_ANNEXE[code], 'ecart': attendu - detail})
    codes_fermes = {ligne['code'] for ligne in fermees}
    cles_par_id = {cle['id_cle']: cle for cle in cles}

    for entree in charges:
        code, montant = entree['code'], entree['montant']
        posee, id_cle = _choix_de(choix, entree['origine'], entree['id'])
        cle = cles_par_id.get(id_cle) if id_cle is not None else None
        charge = {
            'origine': entree['origine'], 'id': entree['id'], 'code': code, 'libelle_ligne': LIBELLES_ANNEXE.get(code, ''),
            'libelle': entree.get('libelle', ''), 'date': entree.get('date', ''), 'montant': montant,
            'repartissable': entree['repartissable'], 'motif': entree.get('motif', ''), 'fermee': code in codes_fermes,
            'cle': ({k: cle[k] for k in ('id_cle', 'nom', 'note', 'archive')} if cle is not None else None),
            'choisie': posee, 'parts': {}, 'reste': 0, 'motifs_reste': [], 'restes': {}, 'en_attente': 0,
            'reste_hors_attente': 0, 'restes_immeubles': {},
        }
        sortie['charges'].append(charge)
        if not entree['repartissable'] or code not in LIGNES_REPARTIES or code in codes_fermes or not montant:
            continue
        if not posee:
            sortie['defaut_applique'] = True
        if cle is None:
            cibles = _participants_parts_egales(immeubles)
            poids = [1] * len(cibles)
        else:
            cibles = sorted(cle['parts'])
            poids = [cle['parts'][id_bien] for id_bien in cibles]
        if not cibles:
            charge['reste'] = montant
            charge['motifs_reste'] = ['aucun_participant']
            charge['restes'] = {'aucun_participant': montant}
            non_attribue['aucun_participant'] += montant
        else:
            if len(poids) > 1:
                absolues, _ecarts = repartir_detail(abs(montant), poids)
                morceaux = absolues if montant > 0 else [-part for part in absolues]
            else:
                morceaux = [montant]
            for cible, part in zip(cibles, morceaux):
                immeuble = cible if cle is None else immeuble_du_bien(cible, rattachements)
                if statut.get(immeuble) == 'attribue':
                    cible_annexe = par_immeuble.setdefault(immeuble, {c: 0 for c in LIGNES_PAR_BIEN})
                    cible_annexe[code] += part
                    non_reparti[code] -= part
                    if part:
                        charge['parts'][immeuble] = charge['parts'].get(immeuble, 0) + part
                elif part:
                    motif = statut.get(immeuble, 'absent')
                    charge['reste'] += part
                    charge['restes'][motif] = charge['restes'].get(motif, 0) + part
                    if motif not in charge['motifs_reste']:
                        charge['motifs_reste'].append(motif)
                    non_attribue[motif] += part
                    charge['restes_immeubles'][immeuble] = charge['restes_immeubles'].get(immeuble, 0) + part
                    restes_par_immeuble[immeuble] = restes_par_immeuble.get(immeuble, 0) + part
        charge['en_attente'] = charge['restes'].get('a_renseigner', 0)
        charge['reste_hors_attente'] = charge['reste'] - charge['en_attente']
        if charge['en_attente']:
            sortie['colonnes_reste']['en_attente'] = True
        if charge['reste_hors_attente']:
            sortie['colonnes_reste']['non_attribue'] = True

    for lignes in list(par_immeuble.values()) + [non_reparti]:
        lignes['215'] = lignes['211']
        _totaux_240_261(lignes)
    return sortie

def _poser_regularisation(sortie, decision):
    """Documentation retirée de la version publique."""
    non_reparti, par_immeuble = sortie['non_reparti'], sortie['par_immeuble']
    montant = non_reparti['230']
    sortie['regularisation_230'] = dict(decision, montant=montant, en_attente={})
    if not montant:
        return None
    cible, attente = decision['immeuble'], None
    if cible is not None:
        colonne = par_immeuble.setdefault(cible, {code: 0 for code in LIGNES_PAR_BIEN})
        colonne['230'] += montant
        if cible not in sortie['ordre']:
            sortie['ordre'].append(cible)
    else:
        attente = {code: 0 for code in LIGNES_PAR_BIEN}
        attente.update({'230': montant, '215': 0})
    non_reparti['230'] = 0
    return attente

def decision_statut_immeuble(retire, occupe, reponse, dates, annee, a_un_logement=False):
    """Documentation retirée de la version publique."""
    fin = f"{annee:04d}-12-31"
    retenues = sorted(date for date in dates if date and date <= fin)
    if retire:
        rang = 1
    elif occupe:
        rang = 2
    elif reponse == 'non_offert':
        rang = 3
    elif reponse == 'offert' and not a_un_logement:
        rang = 4
    elif retenues:
        rang = 5
    else:
        rang = 6
    return {'rang': rang, 'statut': STATUT_DU_RANG[rang], 'par_date': rang == 5,
            'date_offre': retenues[0] if rang == 5 else ''}

def decisions_du_cadre(faits, annee):
    """Documentation retirée de la version publique."""
    return [dict(code=fait['code'], **decision_statut_immeuble(
        fait.get('retire', False), fait.get('occupe', False), fait.get('reponse', ''), fait.get('dates', ()), annee,
        fait.get('a_un_logement', False))) for fait in faits]
