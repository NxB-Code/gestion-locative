"""Documentation retirée de la version publique."""
from db.fiscal._commun import (
    CATEGORIE_FRAIS_AVANCES, CATEGORIES_SYSTEME, SQL_TRAVAIL_NON_PAYE_PAR_DEPENSE,
    REGIME_BIC_IS, REGIME_FONCIER, REGIME_MICRO_FONCIER, SORT_CASE, SORT_NON_DEDUCTIBLE, _depenses_reelles_par_case,
    sort_categorie, est_frais_bancaire_au_forfait, teom_retenue, fonds_retenu,
    a_colonnes_rattachement, part_de_depense, societe_assujettie, sql_depense_dans_exercice, _fr as _fr_jour,
)
from db.fiscal.amortissements import (
    _REGIMES_AMORTISSABLES, CAUSE_MONTANT_HT_MANQUANT, SQL_TRAVAUX_EN_CHARGE, lire_travaux_engages,
    travaux_en_charge_a_corriger,
)
from db.fiscal.exercice import bornes_exercice, sql_date_dans_exercice, sql_prefixe_dans_exercice
from db.fiscal.moteur_ir import LIBELLES_LIGNES, lire_travaux_payes
from db.fiscal.regimes_fiscaux import REGIMES_FISCAUX
from db.nature_travaux import est_amelioration_hors_habitation, est_construction

LIBELLE_A_CLASSER = 'à classer (non déduit)'
LIBELLE_NON_DEDUCTIBLE = 'non déductible (choix du bailleur)'

LIBELLE_FRAIS_BANCAIRE_FORFAIT = 'non déductible (couvert par le forfait de 20 € par local)'

LIBELLE_AVANCE_AUTRUI = "avance pour compte d'autrui (non déductible)"
LIBELLE_FRAIS_AVANCES = 'frais avancés pour un locataire (non déductibles)'
LIBELLE_RECUPERABLE = 'récupérable sur le locataire (non déduite ici)'
LIBELLE_TRAVAIL_NON_DEDUIT = 'non déduit'
LIBELLE_CONSTRUCTION = 'non déductible : construction, reconstruction, agrandissement (art. 31 CGI)'
LIBELLE_HORS_HABITATION = "non déductible : amélioration d'un local autre que d'habitation (art. 31 CGI)"

LIGNE_2072_PAR_CASE = {'221': '2d', '222': '2f', '223': '2c', '224': '2b', '225': '2e', '227': '2a',
                       '229': '2g', '250': '3'}

ETAT_DEDUITE = 'deduite'
ETAT_RECUPERABLE = 'recuperable'
ETAT_NON_DEDUCTIBLE = 'non_deductible'
ETAT_A_CLASSER = 'a_classer'
ETAT_PRET = 'pret_gratuit'
ETAT_MEUBLE = 'meuble_hors_2044'
LIBELLE_MEUBLE = 'Location meublée : BIC, hors 2044 (art. 35 CGI)'
ETAT_MICRO = 'micro_foncier'

LIBELLE_PRET = 'bien prêté gratuitement : charges non déductibles (art. 15 II CGI et BOI-RFPI-CHAMP-20-20)'

LIBELLE_MICRO = 'Micro-foncier : abattement forfaitaire de 30 %, charges réelles non déduites'

def regime_du_moteur(regime_fiscal):
    """Documentation retirée de la version publique."""
    regime = (regime_fiscal or 'IR').strip() or 'IR'
    if regime not in REGIMES_FISCAUX:
        regime = 'IR'
    return regime, (REGIME_BIC_IS if regime in _REGIMES_AMORTISSABLES else REGIME_FONCIER)

def libelle_ligne_fiscale(case, regime_moteur):
    """Documentation retirée de la version publique."""
    nom = LIBELLES_LIGNES.get(case, '')
    if regime_moteur == REGIME_BIC_IS:
        return f"charge déduite du résultat ({nom or 'rubrique ' + case})"
    return f"2044 ligne {case} · 2072 ligne {LIGNE_2072_PAR_CASE.get(case, '?')} ({nom})"

def _entier(valeur):
    try:
        return int(valeur or 0)
    except (TypeError, ValueError):
        return 0

def _evaluer_depense(d, regime_fiscal):
    """Documentation retirée de la version publique."""
    regime, regime_moteur = regime_du_moteur(regime_fiscal)
    montant = _entier(d.get('montant'))
    sort, case = sort_categorie(d.get('categorie'), regime_moteur)
    teom = 0
    d.update(regime=regime, regime_moteur=regime_moteur, case=None, deductible=0, part_teom_retenue=0)
    if _entier(d.get('recuperable')) != 0:
        d.update(etat=ETAT_RECUPERABLE, ligne_fiscale=LIBELLE_RECUPERABLE)
    elif regime == REGIME_MICRO_FONCIER:
        d.update(etat=ETAT_MICRO, ligne_fiscale=LIBELLE_MICRO)
    elif sort == SORT_CASE and case == '224' and regime_moteur == REGIME_FONCIER and est_construction(d.get('nature_travaux')):
        d.update(etat=ETAT_NON_DEDUCTIBLE, ligne_fiscale=LIBELLE_CONSTRUCTION)
    elif (sort == SORT_CASE and case == '224' and regime_moteur == REGIME_FONCIER
          and est_amelioration_hors_habitation(d.get('nature_travaux'), d.get('bien_usage'))):
        d.update(etat=ETAT_NON_DEDUCTIBLE, ligne_fiscale=LIBELLE_HORS_HABITATION)
    elif sort == SORT_CASE:

        if case == '227' and regime_moteur == REGIME_FONCIER:
            montant = int(round(d.get('montant') or 0))
            teom = teom_retenue(montant, d.get('part_teom'))
        d.update(case=case, deductible=montant - teom, part_teom_retenue=teom, etat=ETAT_DEDUITE,
                 ligne_fiscale=libelle_ligne_fiscale(case, regime_moteur))
    elif sort == SORT_NON_DEDUCTIBLE:
        if d.get('categorie') == CATEGORIE_FRAIS_AVANCES:
            libelle = LIBELLE_FRAIS_AVANCES
        elif d.get('categorie') in CATEGORIES_SYSTEME:
            libelle = LIBELLE_AVANCE_AUTRUI
        elif regime_moteur == REGIME_FONCIER and est_frais_bancaire_au_forfait(d.get('categorie')):
            libelle = LIBELLE_FRAIS_BANCAIRE_FORFAIT
        else:
            libelle = LIBELLE_NON_DEDUCTIBLE
        d.update(etat=ETAT_NON_DEDUCTIBLE, ligne_fiscale=libelle)
    else:
        d.update(etat=ETAT_A_CLASSER, ligne_fiscale=LIBELLE_A_CLASSER)
    return d

def _evaluer_travail(t, regime_fiscal):
    """Documentation retirée de la version publique."""
    regime, regime_moteur = regime_du_moteur(regime_fiscal)
    amortit = regime in _REGIMES_AMORTISSABLES
    t.update(regime=regime, regime_moteur=regime_moteur, deductible_centimes=0, case='224')
    if amortit:

        fin = (t.get('date_fin') or '').strip()
        t['rattachement'] = fin or (t.get('date_debut') or '').strip()
        if t.get('statut') != 'Terminé':
            motif_manque = "travail non « Terminé » : non déduit"
        elif not fin:
            motif_manque = "date de fin des travaux manquante : non déduit"
        else:
            motif_manque = ''
    else:
        t['rattachement'] = (t.get('date_paiement') or '').strip() if t.get('annee_paiement') else (
            (t.get('date_fin') or '').strip() or (t.get('date_debut') or '').strip())
        motif_manque = ('' if t.get('annee_paiement')
                        else "sans date de paiement : non déduit (art. 29 et 31 CGI, année du paiement)")
    if regime == REGIME_MICRO_FONCIER:
        t['motif'] = LIBELLE_MICRO
    elif _entier(t.get('paye_par_depense')) == 1:

        t['motif'] = f"payé par la dépense {t.get('id_depense_payeuse')} (non déduit ici)"
    elif _entier(t.get('deductible')) != 1:
        t['motif'] = "marqué non déductible"
    elif _entier(t.get('en_charge')) != 1:
        t['motif'] = "immobilisé (amortissable) : seule sa dotation compte"
    else:
        t['motif'] = motif_manque
    return t

def _annee_exercice_de(conn, id_societe, date_iso):
    """Documentation retirée de la version publique."""
    texte = (date_iso or '').strip()
    texte = texte + '-01' if len(texte) == 7 else texte[:10]
    if len(texte) != 10 or not texte[:4].isdigit():
        return None
    for annee in (int(texte[:4]), int(texte[:4]) + 1):
        exercice = bornes_exercice(conn, id_societe, annee)
        if exercice['debut'] <= texte <= exercice['fin']:
            return annee
    return None

MOTIF_HT_MANQUANT = "montant hors taxe des travaux à saisir : non déduit"

def _ids_travaux_deduits(conn, travaux):
    """Documentation retirée de la version publique."""
    cache, retenus, causes = {}, {}, {}
    for t in travaux:
        if t['regime'] == REGIME_MICRO_FONCIER:
            continue
        if t['regime_moteur'] == REGIME_FONCIER:
            if not t.get('annee_paiement'):
                continue
            cle = ('paiement', t['id_societe'], t['annee_paiement'])
            if cle not in cache:
                cache[cle] = ({r['id_travaux']: None for r in lire_travaux_payes(conn, t['annee_paiement'], t['id_societe'])},
                              {})
        else:
            annee = _annee_exercice_de(conn, t['id_societe'], t['rattachement'])
            if annee is None:
                continue
            cle = ('exercice', t['id_societe'], annee)
            if cle not in cache:
                exercice = bornes_exercice(conn, t['id_societe'], annee)
                cache[cle] = ({r['id_travaux']: r['montant_retenu'] for r in lire_travaux_engages(
                                   conn, t['id_societe'], exercice['debut'], exercice['fin'])},
                              {a['id_travaux']: a['cause'] for a in travaux_en_charge_a_corriger(
                                   conn, t['id_societe'], exercice['debut'], exercice['fin'])})
        if t['id_travaux'] in cache[cle][0]:
            retenus[t['id_travaux']] = cache[cle][0][t['id_travaux']]
        elif t['id_travaux'] in cache[cle][1]:
            causes[t['id_travaux']] = cache[cle][1][t['id_travaux']]
    return retenus, causes

def _marquer_travaux(conn, travaux, ids_deduits=None, causes=None):
    """Documentation retirée de la version publique."""
    if ids_deduits is None:
        ids_deduits, causes = _ids_travaux_deduits(conn, travaux)
    causes = causes or {}
    for t in travaux:
        if t['id_travaux'] in ids_deduits:
            retenu = ids_deduits[t['id_travaux']]
            t.update(deductible_centimes=_entier(t.get('montant_ttc') if retenu is None else retenu), motif='',
                     ligne_fiscale=libelle_ligne_fiscale('224', t['regime_moteur']))
        else:
            motif = t['motif'] or ("non déduit par le moteur fiscal pour cette période"
                                   if causes.get(t['id_travaux']) != CAUSE_MONTANT_HT_MANQUANT else MOTIF_HT_MANQUANT)
            t.update(deductible_centimes=0, motif=motif, ligne_fiscale=f"{LIBELLE_TRAVAIL_NON_DEDUIT} ({motif})")

_SQL_DEPENSES = """
    SELECT d.*, b.adresse_complete AS bien_adresse, s.nom_societe AS nom_societe,
           s.regime_fiscal AS regime_societe, b.usage_bien AS bien_usage
    FROM depenses d
    LEFT JOIN biens b ON b.id_bien = d.id_bien
    LEFT JOIN societes s ON s.id_societe = d.id_societe
    WHERE COALESCE(d.archive, 0) = 0
"""

_SQL_TRAVAUX = """
    SELECT t.*, bt.adresse_complete AS bien_adresse, bt.id_societe AS id_societe,
           s.nom_societe AS nom_societe, s.regime_fiscal AS regime_societe,
           CASE WHEN """ + SQL_TRAVAUX_EN_CHARGE + """ THEN 1 ELSE 0 END AS en_charge,
           CASE WHEN """ + SQL_TRAVAIL_NON_PAYE_PAR_DEPENSE + """ THEN 0 ELSE 1 END AS paye_par_depense,
           (SELECT dl.id_depense FROM depenses dl
             WHERE dl.id_travaux = t.id_travaux AND COALESCE(dl.archive, 0) = 0
             ORDER BY dl.date_depense, dl.id_depense LIMIT 1) AS id_depense_payeuse,
           strftime('%Y', t.date_paiement) AS annee_paiement
    FROM travaux t
    JOIN biens bt ON bt.id_bien = t.id_bien
    LEFT JOIN societes s ON s.id_societe = bt.id_societe
    WHERE COALESCE(t.archive, 0) = 0
"""

def _lire_travaux(conn, id_societe=None, id_bien=None, ids_deduits=None, causes=None):
    sql, params = _SQL_TRAVAUX, []
    if id_societe:
        sql += " AND bt.id_societe = ?"
        params.append(id_societe)
    if id_bien:
        sql += " AND t.id_bien = ?"
        params.append(id_bien)
    sql += " ORDER BY t.id_travaux"
    travaux = [_evaluer_travail(dict(r), dict(r).get('regime_societe')) for r in conn.execute(sql, params).fetchall()]
    _marquer_travaux(conn, travaux, ids_deduits, causes)
    return travaux

def _lire_depenses(conn, id_societe=None, id_bien=None, filtre_date=None):
    """Documentation retirée de la version publique."""
    sql, params = _SQL_DEPENSES, []
    if id_societe:
        sql += " AND d.id_societe = ?"
        params.append(id_societe)
    if id_bien:
        sql += " AND d.id_bien = ?"
        params.append(id_bien)
    if filtre_date:
        sql += " AND " + filtre_date[0]
        params.extend(filtre_date[1])
    sql += " ORDER BY d.date_depense, d.id_depense"
    return [_evaluer_depense(dict(r), dict(r).get('regime_societe')) for r in conn.execute(sql, params).fetchall()]

def _cles_retirees(id_societe, annee, cache):
    """Documentation retirée de la version publique."""
    cle = (id_societe, int(annee))
    if cle not in cache:
        from db.fiscal import get_synthese_2044
        vue = get_synthese_2044(id_societe, int(annee)) or {}

        cache[cle] = ({t['id_bien'] for t in (vue.get('biens_pretes_gratuitement') or []) if not t.get('partiel')},
                      {t['id_bien'] for t in (vue.get('biens_meubles_hors_2044') or [])})
    return cache[cle]

def _appliquer_retraits(conn, depenses, travaux, cache=None):
    """Documentation retirée de la version publique."""
    cache = {} if cache is None else cache
    biens = {}

    def cle_de(item, id_societe):
        if id_societe not in biens:
            biens[id_societe] = {r['id_bien'] for r in conn.execute(
                "SELECT id_bien FROM biens WHERE id_societe = ?", (id_societe,)).fetchall()}
        id_bien = item.get('id_bien') or ''
        return id_bien if id_bien in biens[id_societe] else ''

    for d in depenses:
        annee = (d.get('date_depense') or '')[:4]
        if d['regime'] == 'IR' and d['etat'] == ETAT_DEDUITE and annee.isdigit() and d.get('id_societe'):
            pretes, meubles = _cles_retirees(d['id_societe'], annee, cache)
            cle = cle_de(d, d['id_societe'])
            if cle in meubles:
                d.update(etat=ETAT_MEUBLE, deductible=0, part_teom_retenue=0, case=None, ligne_fiscale=LIBELLE_MEUBLE)
            elif cle in pretes:
                d.update(etat=ETAT_PRET, deductible=0, part_teom_retenue=0, case=None, ligne_fiscale=LIBELLE_PRET)
    for t in travaux:
        annee = (t.get('rattachement') or '')[:4]
        if t['regime'] == 'IR' and t['deductible_centimes'] and annee.isdigit() and t.get('id_societe'):
            pretes, meubles = _cles_retirees(t['id_societe'], annee, cache)
            cle = cle_de(t, t['id_societe'])
            motif = LIBELLE_MEUBLE if cle in meubles else LIBELLE_PRET if cle in pretes else ''
            if motif:
                t.update(deductible_centimes=0, motif=motif,
                         ligne_fiscale=f"{LIBELLE_TRAVAIL_NON_DEDUIT} ({motif})")

def _retirer_fonds_travaux(depenses):
    """Documentation retirée de la version publique."""
    for d in depenses:
        if (d.get('case') == '229' and d.get('regime_moteur') == REGIME_FONCIER
                and d.get('id_regularisation_source') is None):
            f = fonds_retenu(int(round(d.get('montant') or 0)), d.get('part_fonds_travaux'))
            d['deductible'] -= f
            d['part_fonds_retenue'] = f

def lire_lignes_export(conn, id_societe=None, id_bien=None, date_debut=None, date_fin=None):
    """Documentation retirée de la version publique."""
    filtre = None
    if date_debut or date_fin:
        morceaux, params = [], []
        if date_debut:
            morceaux.append("substr(d.date_depense, 1, 10) >= ?")
            params.append(str(date_debut)[:10])
        if date_fin:
            morceaux.append("substr(d.date_depense, 1, 10) <= ?")
            params.append(str(date_fin)[:10])
        filtre = (" AND ".join(morceaux), params)
    depenses = _lire_depenses(conn, id_societe, id_bien, filtre)
    _retirer_fonds_travaux(depenses)
    tous = _lire_travaux(conn, id_societe, id_bien)
    travaux = tous
    if date_debut:
        travaux = [t for t in travaux if (t['rattachement'] or '')[:10] >= str(date_debut)[:10]]
    if date_fin:
        travaux = [t for t in travaux if (t['rattachement'] or '')[:10] <= str(date_fin)[:10]]
    _appliquer_retraits(conn, depenses, travaux)
    return {'depenses': depenses, 'travaux': travaux}

def _travail_dans_la_periode(t, regime_moteur, annee, bornes):
    """Documentation retirée de la version publique."""
    if regime_moteur == REGIME_FONCIER:
        if t.get('annee_paiement'):
            return t['annee_paiement'] == str(annee)

        return (t.get('rattachement') or '')[:4] == str(annee)
    return t['_dans_exercice'] == 1

def lire_lignes_fiscales(conn, id_societe, annee, id_bien=None):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    soc = conn.execute("SELECT regime_fiscal FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
    regime, regime_moteur = regime_du_moteur(soc['regime_fiscal'] if soc else None)
    if regime_moteur == REGIME_BIC_IS:
        exercice = bornes_exercice(conn, id_societe, annee)
        debut, fin = exercice['debut'], exercice['fin']
        bornes = (debut, fin)
    else:
        debut, fin, bornes = f"{annee:04d}-01-01", f"{annee:04d}-12-31", None
    cpt6 = regime_moteur == REGIME_BIC_IS and a_colonnes_rattachement(conn)

    filtre_date = (sql_depense_dans_exercice('d.', debut, fin) if cpt6
                   else sql_date_dans_exercice('d.date_depense', debut, fin))
    depenses = _lire_depenses(conn, id_societe, id_bien, filtre_date)
    _retirer_fonds_travaux(depenses)
    if cpt6:
        assujettie = societe_assujettie(conn, id_societe)
        for d in depenses:

            part = part_de_depense({**d, 'montant': _entier(d.get('montant'))}, debut, fin, assujettie)
            if part != _entier(d.get('montant')):
                d['montant'] = part
                if d.get('etat') == ETAT_DEDUITE:
                    d['deductible'] = part
            if d.get('date_service') and d.get('fin_service') and d['fin_service'] > d['date_service']:
                d['mention_rattachement'] = (f"part de l'exercice (prestation du {_fr_jour(d['date_service'])} "
                                             f"au {_fr_jour(d['fin_service'])})")

    causes = {}
    if regime == REGIME_MICRO_FONCIER:
        ids_moteur = {}
    elif regime_moteur == REGIME_FONCIER:
        ids_moteur = {r['id_travaux']: None for r in lire_travaux_payes(conn, annee, id_societe)}
    else:

        ids_moteur = {r['id_travaux']: r['montant_retenu'] for r in lire_travaux_engages(conn, id_societe, debut, fin)}
        causes = {a['id_travaux']: a['cause'] for a in travaux_en_charge_a_corriger(conn, id_societe, debut, fin)}
    tous = _lire_travaux(conn, id_societe, id_bien, ids_deduits=ids_moteur, causes=causes)
    if regime_moteur == REGIME_BIC_IS:

        sql_debut, p_debut = sql_prefixe_dans_exercice('t.date_debut', debut, fin)
        sql_fin, p_fin = sql_prefixe_dans_exercice('t.date_fin', debut, fin)
        dans = {r['id_travaux']: r['dans'] for r in conn.execute(
            "SELECT t.id_travaux, CASE WHEN (" + sql_fin + " OR (TRIM(COALESCE(t.date_fin,'')) = '' AND " + sql_debut
            + ")) THEN 1 ELSE 0 END AS dans FROM travaux t", (*p_fin, *p_debut)).fetchall()}
        for t in tous:
            t['_dans_exercice'] = dans.get(t['id_travaux'], 0)

    travaux = [t for t in tous
               if t['id_travaux'] in ids_moteur or t['id_travaux'] in causes
               or _travail_dans_la_periode(t, regime_moteur, annee, bornes)]

    cache_prets = {}
    pretes, meubles = _cles_retirees(id_societe, annee, cache_prets) if regime == 'IR' else (set(), set())
    retires = pretes | meubles
    biens_societe = {r['id_bien'] for r in conn.execute(
        "SELECT id_bien FROM biens WHERE id_societe = ?", (id_societe,)).fetchall()}

    def retire(cle):
        return (cle if cle in biens_societe else '') in retires

    par_case_bien, _totaux_case, _non_mappees = _depenses_reelles_par_case(
        conn, id_societe, annee, regime=regime_moteur, bornes=bornes)
    moteur_250 = {k: int(v) for k, v in par_case_bien.get('250', {}).items()}
    nos_250 = {}
    for d in depenses:
        if d['case'] == '250':
            cle = d.get('id_bien') or ''
            nos_250[cle] = nos_250.get(cle, 0) + d['deductible']
    cles_250 = {id_bien} if id_bien else set(moteur_250) | set(nos_250)
    ajustement = 0 if regime == REGIME_MICRO_FONCIER else sum(
        moteur_250.get(k, 0) - nos_250.get(k, 0) for k in cles_250 if not retire(k))
    _appliquer_retraits(conn, depenses, travaux, cache_prets)
    honoraires = _honoraires_gestion_deleguee(id_societe, annee, id_bien, regime, meubles)
    ajustement_emprunt = None
    if ajustement:
        ajustement_emprunt = {
            'montant': ajustement,
            'libelle': "Intérêts d'emprunt : écart avec le tableau d'amortissement du prêt (lu du moteur fiscal)",
            'ligne_fiscale': libelle_ligne_fiscale('250', regime_moteur),
        }
    total = (sum(d['deductible'] for d in depenses) + sum(t['deductible_centimes'] for t in travaux)
             + ajustement + sum(h['deductible'] for h in honoraires))
    return {'regime': regime, 'regime_moteur': regime_moteur, 'debut': debut, 'fin': fin,
            'depenses': depenses, 'travaux': travaux, 'ajustement_emprunt': ajustement_emprunt,
            'honoraires': honoraires, 'total_deductible': total}

def _honoraires_gestion_deleguee(id_societe, annee, id_bien, regime, cles_meubles=()):
    """Documentation retirée de la version publique."""
    if regime != 'IR':
        return []
    from db.gestion_deleguee import get_versements_deleguee_societe
    lignes = []
    for v in get_versements_deleguee_societe(id_societe):
        montant = _entier(v.get('honoraires_gestionnaire'))
        if v['fiscal']['annee'] != int(annee) or not montant or (id_bien and v['id_bien'] != id_bien):
            continue
        if v['id_bien'] in cles_meubles:
            continue
        lignes.append({
            'id_versement': v['id_versement'], 'id_bien': v['id_bien'],
            'bien_adresse': v.get('adresse_complete') or '',
            'date': v.get('periode_fin') or v.get('periode_debut') or v.get('date_versement') or '',
            'montant': montant, 'deductible': montant,
            'ligne_fiscale': libelle_ligne_fiscale('221', REGIME_FONCIER),
        })
    return lignes

def _fr(date_iso):
    return f"{date_iso[8:10]}/{date_iso[5:7]}/{date_iso[:4]}"

def note_periode(lues, annee, plancher):
    """Documentation retirée de la version publique."""
    if lues['regime_moteur'] != REGIME_BIC_IS:
        return ''
    debut, fin = lues['debut'], lues['fin']
    morceaux = []
    if (debut, fin) != (f"{int(annee):04d}-01-01", f"{int(annee):04d}-12-31"):
        morceaux.append(f"Dépenses et travaux de l'exercice du {_fr(debut)} au {_fr(fin)} ; "
                        f"loyers et provisions des sections ci-dessus sur l'année civile {int(annee)}")
    debut_donnees = f"{int(plancher):04d}-01-01"
    if debut < debut_donnees:
        morceaux.append(f"le logiciel ne contient des données qu'à partir du {_fr(debut_donnees)} : "
                        "exercice incomplet, résultat à ne pas déclarer en l'état")
    return ' ; '.join(morceaux)

