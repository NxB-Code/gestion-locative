"""Documentation retirée de la version publique."""


import re
import unicodedata



















SORT_CASE = 'case'
SORT_NON_DEDUCTIBLE = 'non_deductible'
SORT_A_CLASSER = 'a_classer'

REGIME_FONCIER = 'foncier'
REGIME_BIC_IS = 'bic_is'


PLAFOND_DEFICIT_REVENU_GLOBAL = 1070000


def ventiler_deficit_foncier(deficit, interets_non_couverts):
    """Documentation retirée de la version publique."""
    imputable_global = min(max(deficit - max(interets_non_couverts, 0), 0),
                           PLAFOND_DEFICIT_REVENU_GLOBAL)
    return imputable_global, deficit - imputable_global


CATEGORIE_FILTRE_SANS = '__sans_categorie__'
LIBELLE_SANS_CATEGORIE = '(sans catégorie)'




CATEGORIE_AVANCE_COMPTE_AUTRUI = "Avance pour compte d'autrui (non déductible)"


CATEGORIE_FRAIS_AVANCES = 'Frais avancés pour un locataire (non déductible)'
CATEGORIES_SYSTEME = (CATEGORIE_AVANCE_COMPTE_AUTRUI, CATEGORIE_FRAIS_AVANCES)

CATEGORIES_NON_DEDUCTIBLES = (
    'Remboursement DG',
    'Distribution aux associés (non déductible)',
    "Prix ou frais d'acquisition, rente viagère (non déductible)",
    "Remboursement du capital d'emprunt (non déductible)",
    'Autre dépense non déductible',
    CATEGORIE_AVANCE_COMPTE_AUTRUI,
    CATEGORIE_FRAIS_AVANCES,
)

_CATEGORIES_BIC_IS_INFORMATION = (
    'Remboursement DG',
    'Distribution aux associés (non déductible)',
    "Remboursement du capital d'emprunt (non déductible)",
    CATEGORIE_AVANCE_COMPTE_AUTRUI,
    CATEGORIE_FRAIS_AVANCES,
)


def normaliser_categorie(categorie):
    """Documentation retirée de la version publique."""
    texte = unicodedata.normalize('NFD', str(categorie or ''))
    texte = ''.join(ch for ch in texte if not unicodedata.combining(ch))
    for guillemet in ('\u2019', '\u2018', '\u02bc', '\u2032', '`', '\u00b4'):
        texte = texte.replace(guillemet, "'")
    return re.sub(r'\s+', ' ', texte).strip().casefold()




LIBELLE_CFE = 'CFE (cotisation foncière des entreprises)'
_CFE_NORMALISEE = normaliser_categorie(LIBELLE_CFE)

_NON_DEDUCTIBLES_NORMALISEES = frozenset(
    normaliser_categorie(c) for c in CATEGORIES_NON_DEDUCTIBLES)
_BIC_IS_INFORMATION_NORMALISEES = frozenset(
    normaliser_categorie(c) for c in _CATEGORIES_BIC_IS_INFORMATION)




_MOTS_QUI_L_EMPORTENT_SUR_LA_TEOM = (
    'foncier', 'gestion', 'honoraires', 'frais', 'copro', 'syndic', 'travaux', 'entretien', 'reparation',
    'assurance', 'bancaire', 'interet', 'emprunt',
)


def est_teom_normalisee(c):
    """Documentation retirée de la version publique."""
    return ('ordures' in c or 'teom' in c) and not any(mot in c for mot in _MOTS_QUI_L_EMPORTENT_SUR_LA_TEOM)


class DepensesParCase(dict):
    """Documentation retirée de la version publique."""
    teom_227 = None
    reel_227_hors_teom = False


def _exiger_depenses_par_case(par_case_bien, bic_is):
    """Documentation retirée de la version publique."""
    if bic_is and not isinstance(par_case_bien, DepensesParCase):
        raise TypeError("Dépenses par case en BIC / IS : un `DepensesParCase` est exigé (la part TEOM de la 227 s'y trouve) ; "
                        f"reçu {type(par_case_bien).__name__}, une copie qui perd ses attributs.")


def cases_reelles_hors_teom(par_case_bien, bic_is):
    """Documentation retirée de la version publique."""
    _exiger_depenses_par_case(par_case_bien, bic_is)
    cases = set(par_case_bien)
    if getattr(par_case_bien, 'teom_227', None) and not par_case_bien.reel_227_hors_teom:
        cases.discard('227')
    return cases


def teom_227_par_bien(par_case_bien, bic_is):
    """Documentation retirée de la version publique."""
    _exiger_depenses_par_case(par_case_bien, bic_is)
    return getattr(par_case_bien, 'teom_227', None) or {}






SQL_TRAVAIL_NON_PAYE_PAR_DEPENSE = (
    "NOT EXISTS (SELECT 1 FROM depenses dl "
    "WHERE dl.id_travaux = t.id_travaux AND COALESCE(dl.archive, 0) = 0)"
)


def sort_categorie(categorie, regime=REGIME_FONCIER, regle_teom=True, pour_deduction=True):
    """Documentation retirée de la version publique."""
    c = normaliser_categorie(categorie)


    if c == _CFE_NORMALISEE:
        return (SORT_CASE, '227') if regime == REGIME_BIC_IS else (SORT_A_CLASSER, None)
    if regime == REGIME_BIC_IS:
        if c in _BIC_IS_INFORMATION_NORMALISEES:
            return SORT_NON_DEDUCTIBLE, None
        if c in _NON_DEDUCTIBLES_NORMALISEES:
            return SORT_A_CLASSER, None
    elif c in _NON_DEDUCTIBLES_NORMALISEES:
        return SORT_NON_DEDUCTIBLE, None











    if 'notaire' in c or 'acquisition' in c or 'mutation' in c:
        if any(mot in c for mot in ('interet', 'emprunt', 'pret', 'hypothec', 'garantie')):
            return SORT_CASE, '250'
        if 'bail' in c or 'gestion' in c:
            return SORT_A_CLASSER, None
        return (SORT_A_CLASSER if regime == REGIME_BIC_IS else SORT_NON_DEDUCTIBLE), None








    if regle_teom and est_teom_normalisee(c):
        return (SORT_CASE, '227') if regime == REGIME_BIC_IS else (SORT_NON_DEDUCTIBLE, None)


    if 'taxe' in c and 'habitation' in c:
        return SORT_A_CLASSER, None
    if 'taxe' in c or 'foncier' in c:
        return SORT_CASE, '227'


    if 'assurance' in c and 'emprunt' in c:
        return SORT_CASE, '250'
    if 'assurance' in c:
        return SORT_CASE, '223'











    if ('bancaire' in c and pour_deduction and regime == REGIME_FONCIER
            and not any(mot in c for mot in ('interet', 'emprunt', 'pret'))):
        return SORT_NON_DEDUCTIBLE, None
    if 'gestion' in c or 'honoraires' in c or 'bancaire' in c:
        return SORT_CASE, '221'
    if 'interet' in c or 'emprunt' in c:
        return SORT_CASE, '250'
    if 'copro' in c or 'syndic' in c:
        return SORT_CASE, '229'





    if 'travaux' in c or 'entretien' in c or 'reparation' in c:
        return SORT_CASE, '224'
    return SORT_A_CLASSER, None


def est_frais_bancaire_au_forfait(categorie):
    """Documentation retirée de la version publique."""
    c = normaliser_categorie(categorie)
    return ('bancaire' in c and c not in _NON_DEDUCTIBLES_NORMALISEES
            and sort_categorie(categorie)[0] == SORT_NON_DEDUCTIBLE)


CODE_POINT_FRAIS_BANCAIRES = 'frais_bancaires_au_forfait'
CODE_POINT_BANCAIRE_EMPRUNT = 'bancaire_emprunt_en_gestion'


def est_libelle_bancaire_emprunt(categorie):
    """Documentation retirée de la version publique."""
    c = normaliser_categorie(categorie)
    return 'bancaire' in c and any(mot in c for mot in ('interet', 'emprunt', 'pret')) and sort_categorie(categorie) == (SORT_CASE, '221')


def point_bancaire_emprunt(categorie, total, id_societe='', annee=''):
    """Documentation retirée de la version publique."""
    from urllib.parse import quote
    lien = (f"/depenses?categorie={quote(str(categorie), safe='')}&id_societe={quote(str(id_societe), safe='')}"
            f"&annee={annee}")
    return {
        'code': CODE_POINT_BANCAIRE_EMPRUNT, 'nombre': 1, 'montant': int(total), 'information': True,
        'message': (f"Dépenses « {categorie} » ({euros_fr(total)}) : elles sont comptées en frais de gestion. "
                    "Si ce sont des intérêts d'emprunt, changez leur catégorie en « Intérêts d'emprunt »."),
        'lien': lien, 'libelle_lien': 'Voir les dépenses'}


def point_frais_bancaires(total, id_societe='', annee=''):
    """Documentation retirée de la version publique."""
    if not total:
        return None
    from urllib.parse import quote
    lien = f"/depenses?categorie=Frais%20bancaires&id_societe={quote(str(id_societe), safe='')}&annee={annee}"
    return {
        'code': CODE_POINT_FRAIS_BANCAIRES, 'nombre': 1, 'montant': int(total), 'information': True,
        'message': (f"Frais bancaires ({euros_fr(total)}) : couverts par le forfait de 20 € par local (ligne 222). "
                    "S'ils sont liés à un emprunt, classez-les en frais d'emprunt (ligne 250, intérêts d'emprunt)."),
        'lien': lien, 'libelle_lien': 'Voir les dépenses'}


def euros_fr(centimes):
    """Documentation retirée de la version publique."""
    centimes = int(centimes)
    signe = '-' if centimes < 0 else ''
    c = abs(centimes)
    return f"{signe}{c // 100:,}".replace(',', ' ') + f",{c % 100:02d} €"


def libelle_et_filtre_categorie(categorie):
    """Documentation retirée de la version publique."""
    if (categorie or '').strip():
        return categorie, categorie
    return LIBELLE_SANS_CATEGORIE, CATEGORIE_FILTRE_SANS


def _case_pour_categorie(categorie):
    """Documentation retirée de la version publique."""
    sort, case = sort_categorie(categorie)
    return case if sort == SORT_CASE else None


LIBELLE_TEOM_INFORMATION = 'TEOM payée, non déductible'



REGIME_MICRO_FONCIER = 'Micro-foncier'


def teom_retenue(montant, part):
    """Documentation retirée de la version publique."""
    if part is None:
        return 0
    return min(max(int(part), 0), max(montant, 0))


def lire_227(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    lignes = conn.execute("""
        SELECT id_depense, id_bien, categorie, montant, part_teom, date_depense
        FROM depenses
        WHERE id_societe = ?
          AND strftime('%Y', date_depense) = ?
          AND recuperable = 0
          AND archive = 0
        ORDER BY date_depense, id_depense
    """, (id_societe, str(annee))).fetchall()
    resultat = {'par_bien': {}, 'brut': 0, 'teom': 0, 'net': 0, 'nombre': 0, 'teom_nombre': 0,
                'sans_part': {'nombre': 0, 'montant': 0, 'depenses': []}, 'lignes': []}
    for r in lignes:
        sort, case = sort_categorie(r['categorie'])
        if sort != SORT_CASE or case != '227':
            continue
        montant = int(round(r['montant'] or 0))
        part = r['part_teom']
        teom = teom_retenue(montant, part)
        cle = r['id_bien'] or ''
        resultat['par_bien'][cle] = resultat['par_bien'].get(cle, 0) + montant - teom
        resultat['brut'] += montant
        resultat['teom'] += teom
        resultat['net'] += montant - teom
        resultat['nombre'] += 1
        resultat['lignes'].append({
            'id_depense': r['id_depense'], 'id_bien': cle, 'date': r['date_depense'],
            'categorie': (r['categorie'] or '').strip(), 'montant': montant, 'teom': teom})
        if teom > 0:
            resultat['teom_nombre'] += 1
        if part is None:
            resultat['sans_part']['nombre'] += 1
            resultat['sans_part']['montant'] += montant
            resultat['sans_part']['depenses'].append({
                'id_depense': r['id_depense'], 'id_bien': cle,
                'categorie': (r['categorie'] or '').strip(), 'montant': montant})
    return resultat


def ligne_information_teom(lecture_227):
    """Documentation retirée de la version publique."""
    if not lecture_227['teom']:
        return None
    return {'categorie': LIBELLE_TEOM_INFORMATION, 'filtre': '',
            'nombre': lecture_227['teom_nombre'], 'montant': lecture_227['teom']}


LIBELLE_FONDS_TRAVAUX_INFORMATION = 'Cotisation au fonds de travaux (copropriété), non déductible à son versement'


def fonds_retenu(montant, part):
    """Documentation retirée de la version publique."""
    if part is None:
        return 0
    part = int(part)
    if part < 0 or part > max(montant, 0):
        return 0
    return part


def lire_229(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    lignes = conn.execute("""
        SELECT id_depense, id_bien, categorie, montant, part_fonds_travaux, id_regularisation_source, date_depense
        FROM depenses
        WHERE id_societe = ?
          AND strftime('%Y', date_depense) = ?
          AND recuperable = 0
          AND archive = 0
        ORDER BY date_depense, id_depense
    """, (id_societe, str(annee))).fetchall()
    resultat = {'brut': 0, 'fonds': 0, 'net': 0, 'nombre': 0, 'fonds_nombre': 0, 'par_bien': {}, 'lignes': [],
                'sans_part': {'nombre': 0, 'montant': 0, 'depenses': []}, 'renseignees': 0}
    for r in lignes:
        sort, case = sort_categorie(r['categorie'])
        if sort != SORT_CASE or case != '229':
            continue
        montant = int(round(r['montant'] or 0))
        part = r['part_fonds_travaux']
        pont = r['id_regularisation_source'] is not None
        fonds = 0 if pont else fonds_retenu(montant, part)
        cle = r['id_bien'] or ''
        resultat['brut'] += montant
        resultat['fonds'] += fonds
        resultat['net'] += montant - fonds
        resultat['nombre'] += 1
        if fonds > 0:
            resultat['fonds_nombre'] += 1
            resultat['par_bien'][cle] = resultat['par_bien'].get(cle, 0) + fonds
        resultat['lignes'].append({
            'id_depense': r['id_depense'], 'id_bien': cle, 'date': r['date_depense'],
            'categorie': (r['categorie'] or '').strip(), 'montant': montant, 'part': part, 'fonds': fonds,
            'pont': pont})
        if pont or montant <= 0:
            continue
        incoherente = part is not None and (int(part) < 0 or int(part) > montant)
        if part is None or incoherente:
            resultat['sans_part']['nombre'] += 1
            resultat['sans_part']['montant'] += montant
            resultat['sans_part']['depenses'].append({
                'id_depense': r['id_depense'], 'id_bien': cle,
                'categorie': (r['categorie'] or '').strip(), 'montant': montant, 'part_incoherente': incoherente})
        else:
            resultat['renseignees'] += 1
    return resultat


def ligne_information_fonds_travaux(lecture_229):
    """Documentation retirée de la version publique."""
    if not lecture_229['fonds']:
        return None
    return {'categorie': LIBELLE_FONDS_TRAVAUX_INFORMATION, 'filtre': '',
            'nombre': lecture_229['fonds_nombre'], 'montant': lecture_229['fonds']}


def point_part_fonds_non_saisie(depenses, id_societe, annee):
    """Documentation retirée de la version publique."""
    if not depenses:
        return None
    from urllib.parse import quote
    n = len(depenses)
    montant = sum(d['montant'] for d in depenses)
    mot = 'appel de copropriété' if n == 1 else 'appels de copropriété'
    incoherentes = sum(1 for d in depenses if d.get('part_incoherente'))
    a_verifier = ('' if not incoherentes else
                  f" {incoherentes} de ces appels portent une part saisie supérieure au montant de l'appel (ou négative) : "
                  "à vérifier, elle n'est pas retenue.")
    return {
        'code': 'part_fonds_travaux_non_saisie',
        'nombre': n, 'montant': montant,
        'message': (f"{n} {mot} sans part « fonds de travaux » renseignée ({euros_fr(montant)}) : la cotisation au "
                    "fonds de travaux n'est pas déductible quand elle est versée ; elle reste comprise pour l'instant "
                    f"dans la ligne des provisions pour charges de copropriété (229 de la 2044) de {annee}. Saisissez "
                    "la part lue sur l'appel du syndic (0,00 € s'il n'y en a pas)." + a_verifier),
        'lien': f"/fiscal/2072/{quote(str(id_societe), safe='')}?annee={annee}#fonds-travaux",
        'libelle_lien': 'Renseigner le fonds de travaux',
        'id_depense': depenses[0]['id_depense'],
    }


def _depenses_reelles_par_case(conn, id_societe, annee, regime=REGIME_FONCIER,
                               avec_information=False, bornes=None):
    """Documentation retirée de la version publique."""
    from .exercice import sql_date_dans_exercice
    debut_ex, fin_ex = bornes if bornes else (f"{int(annee):04d}-01-01", f"{int(annee):04d}-12-31")
    sql_date, params_date = sql_date_dans_exercice('date_depense', debut_ex, fin_ex)
    if regime == REGIME_BIC_IS and a_colonnes_rattachement(conn):


        rows = conn.execute("""
        SELECT id_bien, categorie, SUM(montant) AS total, COUNT(*) AS nombre,
               SUM(CASE WHEN ? = 1 AND facture_au_nom = 'entite' AND montant_tva_deductible IS NOT NULL
                        THEN montant_tva_deductible ELSE 0 END) AS tva_retiree
        FROM depenses
        WHERE id_societe = ?
          AND date_service IS NULL
          AND """ + sql_date + """
          AND recuperable = 0
          AND archive = 0
        GROUP BY id_bien, categorie
    """, (1 if societe_assujettie(conn, id_societe) else 0, id_societe, *params_date)).fetchall()
        groupes = {}
        for r in rows:
            groupes[(r['id_bien'], r['categorie'])] = {
                'id_bien': r['id_bien'], 'categorie': r['categorie'],
                'total': int(r['total'] or 0) - int(r['tva_retiree'] or 0), 'nombre': r['nombre']}

        for d in depenses_rattachees(conn, id_societe, debut_ex, fin_ex, avec_service=True):
            g = groupes.setdefault((d['id_bien'], d['categorie']),
                                   {'id_bien': d['id_bien'], 'categorie': d['categorie'], 'total': 0, 'nombre': 0})
            g['total'] += d['part']
            g['nombre'] += 1
        rows = list(groupes.values())
    else:
        rows = conn.execute("""
        SELECT id_bien, categorie, SUM(montant) AS total, COUNT(*) AS nombre
        FROM depenses
        WHERE id_societe = ?
          AND """ + sql_date + """
          AND recuperable = 0
          AND archive = 0
        GROUP BY id_bien, categorie
    """, (id_societe, *params_date)).fetchall()

    par_case_bien = DepensesParCase()
    totaux_case   = {}
    non_mappees   = {}
    information   = {}
    for r in rows:
        sort, case = sort_categorie(r['categorie'], regime)
        montant = int(r['total'] or 0)
        if sort == SORT_NON_DEDUCTIBLE:
            cat = libelle_et_filtre_categorie(r['categorie'])[0]
            ligne = information.setdefault(
                cat, {'categorie': cat, 'nombre': 0, 'montant': 0})
            ligne['nombre'] += int(r['nombre'] or 0)
            ligne['montant'] += montant
            continue
        if sort == SORT_A_CLASSER:
            cat = libelle_et_filtre_categorie(r['categorie'])[0]
            non_mappees[cat] = non_mappees.get(cat, 0) + montant
            continue
        if case == '227' and regime == REGIME_FONCIER:
            continue
        biens_case = par_case_bien.setdefault(case, {})
        bien_key = r['id_bien'] or ''
        biens_case[bien_key] = biens_case.get(bien_key, 0) + montant
        if case == '227' and regime == REGIME_BIC_IS:
            if est_teom_normalisee(normaliser_categorie(r['categorie'])):
                if par_case_bien.teom_227 is None:
                    par_case_bien.teom_227 = {}
                par_case_bien.teom_227[bien_key] = par_case_bien.teom_227.get(bien_key, 0) + montant
            else:
                par_case_bien.reel_227_hors_teom = True
        totaux_case[case] = totaux_case.get(case, 0) + montant






    if regime == REGIME_FONCIER:
        lecture_227 = lire_227(conn, id_societe, annee)
        if lecture_227['nombre']:
            par_case_bien['227'] = dict(lecture_227['par_bien'])
            totaux_case['227'] = lecture_227['net']
        ligne_teom = ligne_information_teom(lecture_227)
        if ligne_teom:
            information[ligne_teom['categorie']] = ligne_teom
        lecture_229 = lire_229(conn, id_societe, annee)
        if lecture_229['fonds']:
            for cle, fonds in lecture_229['par_bien'].items():
                par_case_bien['229'][cle] -= fonds
            totaux_case['229'] -= lecture_229['fonds']
            information[LIBELLE_FONDS_TRAVAUX_INFORMATION] = ligne_information_fonds_travaux(lecture_229)





    from .emprunts_fiscal import interets_emprunt, deduction_tableau
    emprunts = interets_emprunt(conn, id_societe, annee, bornes=bornes)
    for r in emprunts['remplacees']:
        par_case_bien['250'][r['cle_bien']] -= r['montant']
        totaux_case['250'] -= r['montant']
    for cle, entree in emprunts['tableau'].items():
        biens_250 = par_case_bien.setdefault('250', {})
        biens_250[cle] = biens_250.get(cle, 0) + deduction_tableau(entree)
        totaux_case['250'] = totaux_case.get('250', 0) + deduction_tableau(entree)
    if avec_information:
        return (par_case_bien, totaux_case, non_mappees,
                sorted(information.values(), key=lambda x: x['categorie']))
    return par_case_bien, totaux_case, non_mappees


def _calcul_charges_bien(b, params, travaux_map, depenses_bien=None, cases_reelles=None, teom_227=0):
    """Documentation retirée de la version publique."""
    depenses_bien = depenses_bien or {}
    cases_reelles = cases_reelles or set()

    def _reel_ou_fixe(case, valeur_fixe):
        if case in cases_reelles:
            return int(depenses_bien.get(case, 0))
        return valeur_fixe

    gestion_pct = params.get('frais_gestion_pct') or 0

    base_gestion = b.get('loyers_appeles', b.get('loyers_hc', 0))
    gestion_estimee = int(round(base_gestion * gestion_pct / 100))



    teom_227 = int(teom_227 or 0)
    if teom_227 and '227' in depenses_bien:
        depenses_bien = {**depenses_bien, '227': int(depenses_bien['227']) - teom_227}
    taxe    = _reel_ou_fixe('227', params.get('taxe_fonciere') or 0) + teom_227
    assur   = _reel_ou_fixe('223', params.get('assurance_annuelle') or 0)
    interet = _reel_ou_fixe('250', params.get('interet_emprunt') or 0)
    gestion = _reel_ou_fixe('221', gestion_estimee)
    trav    = int(travaux_map.get(b['id_bien'], 0)) + int(depenses_bien.get('224', 0))
    copro   = int(depenses_bien.get('229', 0))
    total   = taxe + assur + interet + gestion + trav + copro + int(b['charges_encaissees'])
    return {
        'taxe_fonciere':    taxe,
        'assurance':        assur,
        'interet_emprunt':  interet,
        'frais_gestion':    gestion,
        'travaux':          trav,
        'copro':            copro,
        'charges_encaissees': int(b['charges_encaissees']),
        'gestion_estimee':  gestion_estimee,
        'total':            total,
    }


def _arrondi_demi_haut(numerateur, denominateur):
    """Documentation retirée de la version publique."""
    return (numerateur + denominateur // 2) // denominateur








def a_colonnes_rattachement(conn):
    """Documentation retirée de la version publique."""
    return 'date_service' in {r[1] for r in conn.execute('PRAGMA table_info(depenses)')}


def societe_assujettie(conn, id_societe):
    """Documentation retirée de la version publique."""
    ligne = conn.execute('SELECT assujetti_tva FROM societes WHERE id_societe = ?', (id_societe,)).fetchone()
    try:
        return bool(ligne) and int(ligne[0] or 0) == 1
    except (TypeError, ValueError):
        return False


def _branches_exercice(alias, debut, fin):
    """Documentation retirée de la version publique."""
    from .exercice import sql_date_dans_exercice
    sql_paiement, params_paiement = sql_date_dans_exercice(f'{alias}date_depense', debut, fin)
    sans = (f"({alias}date_service IS NULL AND {sql_paiement})", list(params_paiement))
    avec = (f"({alias}date_service IS NOT NULL AND {alias}date_service <= ? "
            f"AND COALESCE({alias}fin_service, {alias}date_service) >= ?)", [str(fin), str(debut)])
    return sans, avec


def sql_depense_dans_exercice(alias, debut, fin):
    """Documentation retirée de la version publique."""
    sans, avec = _branches_exercice(alias, debut, fin)
    return f"({sans[0]} OR {avec[0]})", sans[1] + avec[1]


def _jour(iso):
    from datetime import date
    return date.fromisoformat(str(iso)[:10])


def part_dans_periode(montant, debut_r, fin_r, debut, fin):
    """Documentation retirée de la version publique."""
    from datetime import timedelta
    montant = int(montant)
    d0, d1, bas, haut = _jour(debut_r), _jour(fin_r), _jour(debut), _jour(fin)
    if d0 == d1:
        return montant if bas <= d0 <= haut else 0
    if haut < d0 or bas > d1:
        return 0
    nb_jours = (d1 - d0).days + 1

    def cumul(t):
        if t < d0:
            return 0
        if t >= d1:
            return montant
        return _arrondi_demi_haut(montant * ((t - d0).days + 1), nb_jours)

    return cumul(min(haut, d1)) - cumul(max(bas, d0) - timedelta(days=1))





SQL_MONTANT_LU = 'montant + 0'


def entier_comme_sqlite(valeur):
    """Documentation retirée de la version publique."""
    try:
        return int(valeur or 0)
    except (TypeError, ValueError, OverflowError):
        return 0


def montant_lu_par_sqlite(conn, valeur):
    """Documentation retirée de la version publique."""
    if isinstance(valeur, (int, float)) or valeur is None:
        return entier_comme_sqlite(valeur)
    return entier_comme_sqlite(conn.execute('SELECT ? + 0', (valeur,)).fetchone()[0])


def montant_charge(d, assujettie):
    """Documentation retirée de la version publique."""
    montant = entier_comme_sqlite(d.get('montant'))
    tva = d.get('montant_tva_deductible')
    if assujettie and d.get('facture_au_nom') == 'entite' and tva is not None:
        return montant - int(tva)
    return montant


def part_de_depense(d, debut, fin, assujettie):
    """Documentation retirée de la version publique."""
    retenu = montant_charge(d, assujettie)
    if not d.get('date_service'):
        return retenu
    return part_dans_periode(retenu, d['date_service'], d.get('fin_service') or d['date_service'], debut, fin)


def depenses_rattachees(conn, id_societe, debut, fin, avec_service=None):
    """Documentation retirée de la version publique."""
    sans, avec = _branches_exercice('', debut, fin)
    if avec_service is True:
        condition, params = avec
    elif avec_service is False:
        condition, params = sans
    else:
        condition, params = f"({sans[0]} OR {avec[0]})", sans[1] + avec[1]
    assujettie = societe_assujettie(conn, id_societe)
    lignes = conn.execute(
        "SELECT id_depense, id_bien, categorie, " + SQL_MONTANT_LU + " AS montant, date_depense, "
        "date(date_depense) AS date_paiement_lue, "
        "date_service, fin_service, paye_par, id_associe_payeur, payeur_libelle, facture_au_nom, "
        "montant_tva_deductible, id_ligne_bancaire FROM depenses "
        "WHERE id_societe = ? AND recuperable = 0 AND archive = 0 AND " + condition +
        " ORDER BY date_depense, id_depense", (id_societe, *params)).fetchall()
    resultat = []
    for r in lignes:
        d = dict(r)
        retenu = montant_charge(d, assujettie)
        if d['date_service']:
            d['debut_r'] = d['date_service']
            d['fin_r'] = d['fin_service'] or d['date_service']
            d['source'] = 'prestation' if d['fin_r'] > d['debut_r'] else 'service'
            part = part_dans_periode(retenu, d['debut_r'], d['fin_r'], debut, fin)
        else:
            d['debut_r'] = d['fin_r'] = d['date_paiement_lue']
            d['source'] = 'paiement' if d['date_paiement_lue'] else 'aucune'
            part = retenu
        d['retenu'] = retenu
        d['part'] = part
        d['montant'] = entier_comme_sqlite(d['montant'])
        if part:
            resultat.append(d)
    return resultat


def _nature_declaration(regime):
    """Documentation retirée de la version publique."""
    return '2065' if regime == 'IS' else '2031'


def _regime_synthese(conn, id_societe):
    from db.depenses_rattachement import regime_de_la_societe
    return regime_de_la_societe(conn, id_societe)


def _remplacee_par_tableau(conn, d, id_societe, annee, ex):
    """Documentation retirée de la version publique."""
    from . import emprunts_fiscal as ef
    categorie = normaliser_categorie(d.get('categorie'))
    if categorie not in (ef._INTERETS_NORMALISEE, ef._ASSURANCE_NORMALISEE):
        return False
    resultat = {'tableau': ef._tableau_de_l_annee(conn, id_societe, annee, (ex['debut'], ex['fin']))}
    couvrante = ef.entree_couvrante(resultat, d.get('id_bien') or '')
    if couvrante is None:
        return False
    return categorie == ef._INTERETS_NORMALISEE or couvrante['assurance'] > 0


def faits_de_depense(conn, d):
    """Documentation retirée de la version publique."""
    from .amortissements import _REGIMES_AMORTISSABLES
    from .exercice import bornes_exercice
    id_societe = d.get('id_societe')
    regime = _regime_synthese(conn, id_societe)
    if regime not in _REGIMES_AMORTISSABLES or int(d.get('archive') or 0) or int(d.get('recuperable') or 0):
        return []
    if sort_categorie(d.get('categorie'), REGIME_BIC_IS)[0] != SORT_CASE:
        return []
    montant = montant_lu_par_sqlite(conn, d.get('montant'))
    if d.get('date_service'):
        debut_r, fin_r = d['date_service'], d.get('fin_service') or d['date_service']
    else:
        ligne = conn.execute('SELECT date(?)', (d.get('date_depense'),)).fetchone()
        debut_r = fin_r = ligne[0] if ligne else None
    if not debut_r:
        return []
    assujettie = societe_assujettie(conn, id_societe)
    faits = []
    for annee in range(int(debut_r[:4]), int(fin_r[:4]) + 2):
        ex = bornes_exercice(conn, id_societe, annee)
        if _remplacee_par_tableau(conn, d, id_societe, annee, ex):
            continue
        part = part_de_depense({**d, 'montant': montant}, ex['debut'], ex['fin'], assujettie) \
            if (d.get('date_service') or ex['debut'] <= debut_r <= ex['fin']) else 0
        if not part:
            continue
        faits.append({'id_societe': id_societe, 'nature': _nature_declaration(regime), 'periode': (ex['debut'], ex['fin']),
                      'montant_centimes': -int(part), 'montant_connu': True,
                      'origine': ('depense', d.get('id_depense') or '__nouvelle__'),
                      'date': max(debut_r, ex['debut']), 'id_locataire': None})
    return faits


def _fr(iso):
    texte = str(iso)[:10]
    return f"{texte[8:10]}/{texte[5:7]}/{texte[0:4]}" if len(texte) == 10 else texte


def _information(code, nombre, montant, message, lien, libelle_lien='Voir les dépenses'):
    return {'code': code, 'nombre': nombre, 'montant': montant, 'message': message, 'lien': lien,
            'libelle_lien': libelle_lien}


def _borne_i2(conn, id_societe, nature, debut, fin):
    """Documentation retirée de la version publique."""
    from db.garde_exercice_clos import date_limite_depot
    from db.declarations_deposees import deposees_pour
    candidats = [date_limite_depot(nature, debut, fin)]
    candidats += [str(dep['date_depot'])[:10] for dep in deposees_pour(conn, id_societe, nature, debut, fin)]
    ex = conn.execute("SELECT id_exercice FROM exercices_comptables WHERE id_societe = ? AND date_debut = ? AND date_fin = ? "
                      "AND COALESCE(archive, 0) = 0", (id_societe, debut, fin)).fetchone()
    if ex:
        from db.journal_clotures import etat_exercice
        arrete = etat_exercice(conn, ex[0])['arrete']
        if arrete:
            candidats.append(str(arrete['date_arrete'])[:10])
    return min(candidats)


def informations_rattachement(conn, id_societe, exercice, regime):
    """Documentation retirée de la version publique."""
    debut, fin, annee = exercice['debut'], exercice['fin'], exercice['annee']
    lien = f"/depenses?id_societe={id_societe}&annee={annee}"
    nature = _nature_declaration(regime)
    informations = []
    base = "FROM depenses WHERE id_societe = ? AND recuperable = 0 AND archive = 0 AND date_service IS NULL AND "
    n, total = conn.execute("SELECT COUNT(*), SUM(montant) " + base + "date(date_depense) IS NULL", (id_societe,)).fetchone()
    if n:
        informations.append(_information(
            'depenses_sans_date', n, int(total or 0),
            f"{n} dépense(s) sans date lisible ({euros_fr(int(total or 0))}) : comptées dans aucun exercice. "
            "Saisissez leur date de paiement ou du service.", lien))
    borne = _borne_i2(conn, id_societe, nature, debut, fin)
    n, total = conn.execute("SELECT COUNT(*), SUM(montant) " + base + "date(date_depense) > ? AND date(date_depense) <= ?",
                            (id_societe, fin, borne)).fetchone()
    if n:
        informations.append(_information(
            'depenses_payees_apres_cloture', n, int(total or 0),
            f"{n} dépense(s) payée(s) après la clôture, jusqu'au {_fr(borne)}, sans date du service ({euros_fr(int(total or 0))}) : "
            "si le service a été rendu avant la clôture, saisissez sa date (charge de cet exercice, R-102, R-124).", lien))
    from db.declarations_deposees import deposees_pour
    deposees = deposees_pour(conn, id_societe, nature, debut, fin)
    if deposees:
        informations.append(_information(
            'exercice_declare', len(deposees), 0,
            f"Déclaration déposée le {_fr(deposees[0]['date_depot'])} : le résultat affiché suit la règle de rattachement ; "
            "une différence avec la déclaration déposée n'y est pas reportée par le logiciel. Les changements faits depuis "
            "sont listés dans le journal.", lien, 'Voir le journal'))

    rattachees = depenses_rattachees(conn, id_societe, debut, fin)
    if regime in ('LMNP', 'LMP'):
        reparties = [d for d in rattachees if d['source'] == 'prestation' and d['part'] < d['retenu']]
        if reparties:
            total = sum(d['part'] for d in reparties)
            informations.append(_information(
                'lmnp_super_simplifiee', len(reparties), total,
                f"{len(reparties)} charge(s) réparties au jour entre deux exercices ({euros_fr(total)} dans celui-ci). "
                "Si la comptabilité super-simplifiée a été choisie, les frais payés à échéances régulières d'un an au plus "
                "ne se répartissent pas (R-088, R-103). Option non connue : le logiciel garde la répartition.", lien))

    n, total = conn.execute(
        "SELECT COUNT(*), SUM(montant) FROM depenses WHERE id_societe = ? AND recuperable = 0 AND archive = 0 "
        "AND paye_par IS NOT NULL AND COALESCE(id_ligne_bancaire, '') <> ''", (id_societe,)).fetchone()
    if n:
        informations.append(_information(
            'hors_banque_rapprochee', n, int(total or 0),
            f"{n} dépense(s) indiquée(s) payée(s) hors banque mais rapprochée(s) d'une ligne de banque : l'une des deux "
            "informations est fausse.", lien))

    if not societe_assujettie(conn, id_societe):
        avec_tva = [d for d in rattachees if d['montant_tva_deductible'] is not None]
        if avec_tva:
            informations.append(_information(
                'tva_non_assujettie', len(avec_tva), sum(int(d['montant_tva_deductible']) for d in avec_tva),
                f"TVA saisie sur {len(avec_tva)} dépense(s) d'une entité non assujettie : non déductible, charges comptées TTC.",
                lien))
    return informations


def point_tva_nom_facture(conn, id_societe, exercice):
    """Documentation retirée de la version publique."""
    if not societe_assujettie(conn, id_societe):
        return None
    lignes = [d for d in depenses_rattachees(conn, id_societe, exercice['debut'], exercice['fin'])
              if (d['montant_tva_deductible'] or 0) > 0 and not d['facture_au_nom']]
    if not lignes:
        return None
    total = sum(int(d['montant_tva_deductible']) for d in lignes)
    return {'code': 'tva_nom_facture_a_verifier', 'nombre': len(lignes), 'montant': total,
            'message': (f"TVA de {len(lignes)} facture(s) ({euros_fr(total)}) : déductible seulement si la facture est au nom de "
                        "la société (R-124, R-001) ; nom non vérifié, charge comptée TTC. Indiquez le nom porté sur la facture."),
            'lien': f"/depenses?id_societe={id_societe}&annee={exercice['annee']}", 'libelle_lien': 'Voir les dépenses',
            'rend_provisoire': True}




COMPTE_FOURNISSEURS = '401000'
COMPTE_TIERS = '467000'
COMPTE_EXPLOITANT = '108000'
COMPTE_PERTE_ERREUR = '678000'
TEXTE_TVA_R126 = ("TVA : service, déductible le mois du paiement (sauf option du prestataire pour les débits, à lire sur la "
                  "facture) ; bien, à la livraison (R-126).")
TEXTE_COMPTES_TVA = ("Compte de TVA à choisir : 44586 (en attente) jusqu'au paiement pour un service, 445660 dès la livraison "
                     "pour un bien.")
TEXTE_RECLAMATION_IS = ("Déduction dans l'exercice d'origine : par réclamation, jusqu'au 31/12 de la deuxième année qui suit le "
                        "versement de l'impôt contesté (R-125).")


def contrepartie_hors_banque(profil, paye_par, compte_associe=None):
    """Documentation retirée de la version publique."""
    if profil is None or not paye_par:
        return None
    if paye_par == 'tiers':
        return {'compte': COMPTE_TIERS, 'libelle': 'Compte de tiers, à confirmer', 'statut': 'a_confirmer',
                'regle': 'R-021', 'question': 27}
    if profil == 'exploitant' and paye_par == 'exploitant':
        return {'compte': COMPTE_EXPLOITANT, 'libelle': "Compte de l'exploitant", 'statut': 'propose', 'regle': 'R-124 / R-061',
                'question': None}
    if profil in ('societe_is', 'sci_ir') and paye_par == 'associe':
        if compte_associe:
            return {'compte': compte_associe, 'libelle': "Compte courant de l'associé qui a payé", 'statut': 'propose',
                    'regle': 'R-124', 'question': None}
        return {'compte': None, 'libelle': "455 : sous-compte de l'associé à créer", 'statut': 'a_servir', 'regle': 'R-124',
                'question': None}
    return {'compte': None, 'libelle': "Payeur incompatible avec le profil de l'entité : à corriger", 'statut': 'a_servir',
            'regle': 'R-124', 'question': None}


def compte_rattache_associe(conn, id_societe, id_associe):
    """Documentation retirée de la version publique."""
    if not id_associe:
        return None
    ligne = conn.execute(
        "SELECT compte FROM cpt_rattachements WHERE id_societe = ? AND id_associe = ? AND substr(compte, 1, 3) = '455' "
        "ORDER BY compte LIMIT 1", (id_societe, id_associe)).fetchone()
    return ligne[0] if ligne else None


def _exercice_fiscal_de(conn, id_societe, jour):
    from .exercice import bornes_exercice
    for annee in (int(jour[:4]), int(jour[:4]) + 1):
        ex = bornes_exercice(conn, id_societe, annee)
        if ex['debut'] <= jour <= ex['fin']:
            return ex
    return None


def _exercice_comptable_de(conn, id_societe, jour):
    return conn.execute(
        "SELECT * FROM exercices_comptables WHERE id_societe = ? AND date_debut <= ? AND date_fin >= ? "
        "AND COALESCE(archive, 0) = 0 ORDER BY date_debut LIMIT 1", (id_societe, jour, jour)).fetchone()


def _texte_nom_et_tva(d, assujettie, retenu):
    """Documentation retirée de la version publique."""
    tva = d.get('montant_tva_deductible')
    montant = int(d['montant'])
    if tva is None:

        if assujettie and d.get('facture_au_nom') == 'tiers':
            return "Facture au nom d'un tiers : aucune TVA déductible (R-001), charge TTC."
        return ''
    if not assujettie:
        return "Entité non assujettie : TVA non déductible, la charge reste TTC."
    if d.get('facture_au_nom') == 'entite':
        return (f"TVA déductible {euros_fr(int(tva))} : à reporter sur la CA3 de la période d'exigibilité ; charge hors taxe "
                f"{euros_fr(retenu)}.")
    if d.get('facture_au_nom') == 'tiers':
        return "Facture au nom d'un tiers : aucune TVA déductible (R-001), charge TTC."
    return (f"Si la facture est au nom de la société et liée à ses opérations taxées : TVA déductible {euros_fr(int(tva))}, "
            f"charge {euros_fr(montant - int(tva))} ; sinon : TVA non déductible, charge {euros_fr(montant)} (R-124, R-001). "
            "Pièce à voir (alerte A-102).")


def ecriture_proposee(conn, d, contrepartie, assujettie, regime):
    """Documentation retirée de la version publique."""
    from db import journal_clotures as jc
    debut_r = d['debut_r']
    montant, retenu = int(d['montant']), int(d['retenu'])
    tva = montant - retenu
    resultat = {'statut': 'propose', 'issue': None, 'message': '', 'exercice': None, 'date_effective': debut_r,
                'survenance': None, 'variantes_compte': None, 'mentions': [], 'ecritures': []}
    ex = _exercice_comptable_de(conn, d['id_societe'], debut_r) if debut_r else None
    manque = {'statut': 'a_servir', 'issue': 'comptabilite.socle_comptes_exercices',
              'message': "Ouvrez l'exercice suivant dans « Comptes et exercices »."}
    if ex is None:
        resultat.update(manque)
        return resultat
    etat = jc.etat_exercice(conn, ex['id_exercice'])['etat']
    cible = ex
    if etat in ('verrouille', 'arrete', 'herite'):
        cible = jc.exercice_de_correction(conn, ex['id_exercice'])
        if cible is None:
            resultat.update(manque)
            resultat['exercice'] = {'debut': ex['date_debut'], 'fin': ex['date_fin'], 'etat': etat}
            return resultat
        resultat['date_effective'] = cible['date_debut']
        resultat['survenance'] = debut_r
        resultat['message'] = ((jc.message_si_verrouille(conn, ex['id_exercice'], restauration=False) if etat != 'herite'
                                else jc.message_exercice_verrouille(conn, ex['id_exercice'], restauration=False)) or '')
        resultat['variantes_compte'] = [
            "678000 proposé si c'est une erreur (charge oubliée d'un exercice clos, R-075, R-037), à confirmer avec votre cabinet",
            "sinon, une charge tardive va au compte par nature de classe 6"]
        nature = '2065' if regime == 'IS' else '2031'
        origine = _exercice_fiscal_de(conn, d['id_societe'], debut_r)
        delai = TEXTE_RECLAMATION_IS
        if origine and nature == '2031':
            from db.garde_exercice_clos import fin_reclamation
            fin = fin_reclamation(nature, origine['debut'], origine['fin'])
            if fin:
                delai = f"Déduction dans l'exercice d'origine : par réclamation, au plus tard le {_fr(fin)}."
        resultat['mentions'] += [
            "Fiscalement, la charge reste à l'exercice d'origine (le résultat affiché par le logiciel l'y compte déjà). Si "
            "l'écriture passe en 678 dans l'exercice de correction, ce montant n'y est pas déductible : il se RÉINTÈGRE au "
            "tableau du résultat fiscal (2058-A au régime réel normal, 2033-B au régime simplifié, selon la liasse de "
            "l'entité), et la déduction s'obtient par RÉCLAMATION sur l'exercice d'origine.",
            delai, "Réclamation facultative : contribuable lésé (R-063) ; voir le cabinet."]
        ex_effectif = cible
    else:
        ex_effectif = ex
    resultat['exercice'] = {'debut': ex_effectif['date_debut'], 'fin': ex_effectif['date_fin'], 'etat': etat}
    date_eff = resultat['date_effective']
    paiement = d.get('date_paiement_lue')
    libelle_charge = ("Charge : 678000 si erreur, sinon compte par nature de classe 6"
                      if resultat['variantes_compte'] else f"Charge ({d['categorie']}), compte de classe 6 à choisir")
    if resultat['survenance']:
        libelle_charge += f" -- survenance le {_fr(resultat['survenance'])}"
    debits = [{'sens': 'debit', 'compte': None, 'libelle': libelle_charge, 'montant': retenu}]
    if tva:
        debits.append({'sens': 'debit', 'compte': None, 'libelle': "TVA déductible, compte à choisir. " + TEXTE_COMPTES_TVA,
                       'montant': tva})
        resultat['mentions'] += [TEXTE_TVA_R126, TEXTE_COMPTES_TVA]
    elif d.get('montant_tva_deductible') is not None and not d.get('facture_au_nom'):
        resultat['mentions'].append("TVA : à compléter selon le nom porté sur la facture.")
    nom_contrepartie = contrepartie['compte'] if contrepartie and contrepartie['compte'] else None
    libelle_contrepartie = contrepartie['libelle'] if contrepartie else ''
    if d['source'] == 'prestation':
        resultat['mentions'].append("Prestation à cheval sur plusieurs exercices : à étaler en 486 à la clôture (R-088).")
    paiement_apres = bool(paiement) and paiement > ex_effectif['date_fin']
    if paiement_apres:
        resultat['ecritures'].append({'date': date_eff, 'lignes': debits + [
            {'sens': 'credit', 'compte': COMPTE_FOURNISSEURS, 'libelle': 'Fournisseurs', 'montant': montant}]})
        resultat['mentions'].append("408 si la facture n'était pas reçue à la clôture (R-102) ; si le plan n'a pas de 408 : "
                                    "408 à créer.")
        resultat['ecritures'].append({'date': paiement, 'lignes': [
            {'sens': 'debit', 'compte': COMPTE_FOURNISSEURS, 'libelle': 'Fournisseurs', 'montant': montant},
            {'sens': 'credit', 'compte': nom_contrepartie, 'libelle': libelle_contrepartie, 'montant': montant}]})
    else:
        resultat['ecritures'].append({'date': date_eff, 'lignes': debits + [
            {'sens': 'credit', 'compte': nom_contrepartie, 'libelle': libelle_contrepartie, 'montant': montant}]})
    return resultat


def lire_depenses_hors_banque(conn, id_societe):
    """Documentation retirée de la version publique."""
    assujettie = societe_assujettie(conn, id_societe)
    resultat = []
    for r in conn.execute(
            "SELECT id_depense, id_societe, id_bien, categorie, " + SQL_MONTANT_LU + " AS montant, date_depense, "
            "date(date_depense) AS date_paiement_lue, "
            "date_service, fin_service, paye_par, id_associe_payeur, payeur_libelle, facture_au_nom, montant_tva_deductible, "
            "id_ligne_bancaire FROM depenses WHERE id_societe = ? AND recuperable = 0 AND archive = 0 "
            "AND paye_par IS NOT NULL ORDER BY date_depense, id_depense", (id_societe,)).fetchall():
        d = dict(r)
        d['montant'] = entier_comme_sqlite(d['montant'])
        d['retenu'] = montant_charge(d, assujettie)
        if d['date_service']:
            d['debut_r'] = d['date_service']
            d['fin_r'] = d['fin_service'] or d['date_service']
            d['source'] = 'prestation' if d['fin_r'] > d['debut_r'] else 'service'
        else:
            d['debut_r'] = d['fin_r'] = d['date_paiement_lue']
            d['source'] = 'paiement' if d['date_paiement_lue'] else 'aucune'
        resultat.append(d)
    return resultat


def _payeur_texte(conn, d):
    if d['paye_par'] == 'associe':
        ligne = conn.execute('SELECT nom_complet FROM associes WHERE id_associe = ?', (d['id_associe_payeur'],)).fetchone()
        return f"{(ligne[0] if ligne and ligne[0] else d['id_associe_payeur'])} (associé)"
    if d['paye_par'] == 'exploitant':
        return "l'exploitant" + (f" ({d['payeur_libelle']})" if d.get('payeur_libelle') else '')
    return f"{d.get('payeur_libelle') or '?'} (autre personne)"


def depenses_hors_banque(conn, id_societe, exercice, regime):
    """Documentation retirée de la version publique."""
    from db import journal_clotures as jc
    profil = jc.profil_entite(conn, id_societe)
    assujettie = societe_assujettie(conn, id_societe)
    sorties = []
    for d in depenses_rattachees(conn, id_societe, exercice['debut'], exercice['fin']):
        if not d['paye_par']:
            continue
        compte = compte_rattache_associe(conn, id_societe, d['id_associe_payeur']) if d['paye_par'] == 'associe' else None
        contrepartie = contrepartie_hors_banque(profil, d['paye_par'], compte)
        d['id_societe'] = id_societe
        proposition = ecriture_proposee(conn, d, contrepartie, assujettie, regime) if contrepartie else None
        sorties.append({
            'id_depense': d['id_depense'], 'date_service': d['date_service'], 'date_paiement': d['date_paiement_lue'],
            'montant': d['montant'], 'part': d['part'], 'retenu': d['retenu'], 'payeur': _payeur_texte(conn, d),
            'nom_porte': {'entite': 'la société', 'tiers': 'un tiers'}.get(d['facture_au_nom'], 'non vérifié'),
            'contrepartie': contrepartie, 'proposition': proposition,
            'texte_tva': _texte_nom_et_tva(d, assujettie, d['retenu']),
            'information': None if profil else "Entité sans comptabilité en partie double : aucune écriture proposée."})
    return sorties


def corrections_proposees(conn, id_societe, exercice, regime):
    """Documentation retirée de la version publique."""
    from db import journal_clotures as jc
    entrees = []
    for d in lire_depenses_hors_banque(conn, id_societe):
        if not d['debut_r']:
            continue
        ex = _exercice_comptable_de(conn, id_societe, d['debut_r'])
        if ex is None or jc.etat_exercice(conn, ex['id_exercice'])['etat'] not in ('verrouille', 'arrete', 'herite'):
            continue
        cible = jc.exercice_de_correction(conn, ex['id_exercice'])
        if cible is None or not (exercice['debut'] <= cible['date_debut'] <= exercice['fin']):
            continue
        origine = _exercice_fiscal_de(conn, id_societe, d['debut_r'])
        entrees.append({'id_depense': d['id_depense'],
                        'exercice_origine': (origine['debut'], origine['fin']) if origine else (ex['date_debut'], ex['date_fin']),
                        'date_survenance': d['debut_r'], 'montant': d['retenu'], 'compte_si_erreur': COMPTE_PERTE_ERREUR,
                        'variante_nature': 'classe 6', 'a_reintegrer_si_678': d['retenu'], 'renvoi': 'DEC-3a, DEC-4'})
    return {'entrees': entrees, 'total': sum(e['a_reintegrer_si_678'] for e in entrees)} if entrees else None
