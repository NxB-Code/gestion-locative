# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from db.core import get_db_context, fetchall, fetchone
from db.ventilation_loyers import dernier_mois_echu_defaut, sql_appel_propre, sql_flux_vivant, ventiler_chaine_locataire

CATEGORIES_DEPENSES = [
    'Travaux / Entretien',
    'Taxe foncière',

    'CFE (cotisation foncière des entreprises)',
    'Assurance',
    'Charges de copropriété',
    'Frais bancaires',
    'Honoraires (comptable / avocat)',
    'Frais de gestion',
    'Intérêts d\'emprunt',

    'Assurance emprunteur',

    "Frais d'emprunt (dossier, garantie)",
    'Remboursement DG',

    'Distribution aux associés (non déductible)',
    'Prix ou frais d\'acquisition, rente viagère (non déductible)',
    'Remboursement du capital d\'emprunt (non déductible)',
    'Autre dépense non déductible',
    'Autre',
]

FILTRE_SANS_CATEGORIE = '__sans_categorie__'

def get_depenses(id_societe=None, id_bien=None, categorie=None, annee=None):
    conditions, params = ["d.archive=0"], []
    if id_societe:
        conditions.append("d.id_societe = ?"); params.append(id_societe)
    if id_bien:
        conditions.append("d.id_bien = ?"); params.append(id_bien)
    if categorie == FILTRE_SANS_CATEGORIE:
        conditions.append("COALESCE(TRIM(d.categorie), '') = ''")
    elif categorie:
        conditions.append("d.categorie = ?"); params.append(categorie)
    if annee:
        conditions.append("strftime('%Y', d.date_depense) = ?"); params.append(str(annee))
    q = """
        SELECT d.*,
               COALESCE(s.nom_societe, '') AS nom_societe,
               COALESCE(b.adresse_complete, '') AS adresse_bien,
               COALESCE(rb.date_operation, '') AS rb_date_operation,
               COALESCE(rb.libelle, '')         AS rb_libelle,
               COALESCE(rb.montant, 0)          AS rb_montant,
               COALESCE(rb.id_ligne, '')        AS rb_id_ligne
        FROM depenses d
        LEFT JOIN societes s       ON s.id_societe = d.id_societe
        LEFT JOIN biens b          ON b.id_bien    = d.id_bien
        LEFT JOIN releve_bancaire rb ON rb.id_ligne = d.id_ligne_bancaire
    """
    q += " WHERE " + " AND ".join(conditions)
    q += " ORDER BY d.date_depense DESC"
    return fetchall(q, params) if params else fetchall(q)

def get_depense(id_depense):
    return fetchone("SELECT * FROM depenses WHERE id_depense = ?", (id_depense,))

def get_stats_depenses(id_societe=None, annee=None):
    conditions, params = ["archive = 0"], []
    if id_societe:
        conditions.append("id_societe = ?"); params.append(id_societe)
    if annee:
        conditions.append("strftime('%Y', date_depense) = ?"); params.append(str(annee))
    where = "WHERE " + " AND ".join(conditions)
    with get_db_context() as conn:
        total_montant = conn.execute(
            f"SELECT COALESCE(SUM(montant), 0) FROM depenses {where}", params
        ).fetchone()[0]
        nb_depenses = conn.execute(
            f"SELECT COUNT(*) FROM depenses {where}", params
        ).fetchone()[0]

        par_categorie = conn.execute(
            f"""SELECT categorie, COALESCE(SUM(montant),0) AS total, COUNT(*) AS nb
                FROM depenses {where}
                GROUP BY categorie ORDER BY total DESC""", params
        ).fetchall()
    return {
        'total_montant': int(round(total_montant)),
        'nb_depenses':   nb_depenses,
        'par_categorie': [dict(r) for r in par_categorie],
    }

def get_annees_depenses():
    rows = fetchall(
        "SELECT DISTINCT strftime('%Y', date_depense) AS annee FROM depenses "
        "WHERE date_depense != '' ORDER BY annee DESC"
    )
    return [r['annee'] for r in rows if r['annee']]

_MOIS_FR = {
    1: 'Janvier', 2: 'Février', 3: 'Mars', 4: 'Avril',
    5: 'Mai', 6: 'Juin', 7: 'Juillet', 8: 'Août',
    9: 'Septembre', 10: 'Octobre', 11: 'Novembre', 12: 'Décembre',
}

def get_donnees_rapport_mensuel(mois, id_societe=None):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        params_flux = [mois + '%']
        filtre_societe_sql = ""
        if id_societe:
            filtre_societe_sql = " AND b.id_societe = ?"
            params_flux.append(id_societe)

        flux_mois = conn.execute(f"""
            SELECT f.*, l.identite_complete, b.adresse_complete, s.nom_societe
            FROM flux_financiers f
            LEFT JOIN locataires l ON f.id_locataire = l.id_locataire
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            LEFT JOIN societes s ON b.id_societe = s.id_societe
            WHERE f.mois_facturation LIKE ? AND f.archive = 0
              {filtre_societe_sql}
            ORDER BY l.identite_complete
        """, params_flux).fetchall()
        flux_mois = [dict(r) for r in flux_mois]

        from db.ventilation_loyers import appel_affiche_flux

        for f in flux_mois:
            f['appel_du_mois'] = appel_affiche_flux(f)
        total_appele = sum(f['appel_du_mois'] for f in flux_mois)
        total_encaisse = sum(f.get('total_encaisse_reel', 0) or 0 for f in flux_mois)

        from db.loyers import statut_affiche_flux

        for f in flux_mois:
            f['statut_affiche'] = statut_affiche_flux(f)
        nb_soldes = sum(1 for f in flux_mois if f['statut_affiche'] == 'Soldé')
        nb_impayes_mois = sum(1 for f in flux_mois if f['statut_affiche'] in ('En attente', 'Partiel', 'Impayé'))
        taux_recouvrement = round((total_encaisse / total_appele * 100), 1) if total_appele > 0 else 0

        from db.loyers import lister_sommes_dues
        impayes_cumul = lister_sommes_dues(id_societe or None, perimetre_relance=False)
        total_impayes = sum(i.get('montant_du', 0) for i in impayes_cumul)

        params_dep = [mois + '%']
        filtre_dep = ""
        if id_societe:
            filtre_dep = " AND (d.id_societe = ? OR b.id_societe = ?)"
            params_dep.extend([id_societe, id_societe])

        depenses_mois = conn.execute(f"""
            SELECT d.*, b.adresse_complete
            FROM depenses d
            LEFT JOIN biens b ON d.id_bien = b.id_bien
            WHERE d.date_depense LIKE ? AND d.archive = 0
              {filtre_dep}
            ORDER BY d.date_depense
        """, params_dep).fetchall()
        depenses_mois = [dict(r) for r in depenses_mois]
        total_depenses = sum(abs(d.get('montant', 0) or 0) for d in depenses_mois)

        from db.regularisation_paiements import paiements_de_la_periode, recus_et_rendus
        reguls_recues, reguls_rendues = recus_et_rendus(
            paiements_de_la_periode(f'{mois}-01', f'{mois}-31', id_societe, conn=conn))
        from db.frais_avances import frais_payes_de_la_periode
        frais_rembourses = sum(f['montant'] for f in
                               frais_payes_de_la_periode(f'{mois}-01', f'{mois}-31', id_societe, conn=conn))

        from db.choix_formulaire import STATUT_BIEN_FAMILLE
        params_biens = [STATUT_BIEN_FAMILLE]
        filtre_biens = ""
        if id_societe:
            filtre_biens = " AND b.id_societe = ?"
            params_biens.append(id_societe)

        r_biens = conn.execute(f"""
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN statut_bien = 'Loué' THEN 1 ELSE 0 END) AS loues,
                   SUM(CASE WHEN statut_bien = 'Vacant' THEN 1 ELSE 0 END) AS vacants,
                   SUM(CASE WHEN statut_bien = ? THEN 1 ELSE 0 END) AS famille
            FROM biens b
            WHERE b.archive = 0
              {filtre_biens}
        """, params_biens).fetchone()

        a_louer = (r_biens[0] or 0) - (r_biens[3] or 0)
        biens_stats = {
            'total': r_biens[0] or 0,
            'loues': r_biens[1] or 0,
            'vacants': r_biens[2] or 0,
            'famille': r_biens[3] or 0,
            'taux_occupation': round((r_biens[1] or 0) / a_louer * 100, 1) if a_louer else 0,
        }

        societe = None
        if id_societe:
            row = conn.execute(
                "SELECT * FROM societes WHERE id_societe = ?", (id_societe,)
            ).fetchone()
            if row:
                societe = dict(row)

    return {
        'mois': mois,
        'societe': societe,
        'flux_mois': flux_mois,
        'total_appele': int(round(total_appele)),
        'total_encaisse': int(round(total_encaisse)),
        'solde_mois': int(round(total_encaisse - total_appele)),
        'nb_soldes': nb_soldes,
        'nb_impayes_mois': nb_impayes_mois,
        'taux_recouvrement': taux_recouvrement,
        'impayes_cumul': impayes_cumul,
        'total_impayes': int(round(total_impayes)),
        'depenses_mois': depenses_mois,
        'total_depenses': int(round(total_depenses)),
        'reguls_recues': reguls_recues,
        'reguls_rendues': reguls_rendues,
        'resultat_net': int(round(total_encaisse - total_depenses)) + reguls_recues - reguls_rendues + frais_rembourses,
        **({'frais_rembourses': frais_rembourses} if frais_rembourses else {}),
        'biens': biens_stats,
    }

def _statuts_des_mois_ecoules(conn, premier_mois, dernier_mois, jour):
    """Documentation retirée de la version publique."""
    mois_suivis = {}
    for f in conn.execute(f"""
            SELECT f.id_transaction, f.id_locataire, f.mois_facturation AS mois, {sql_appel_propre('f')} AS appele,
                   f.total_encaisse_reel AS encaisse
            FROM flux_financiers f
            WHERE f.mois_facturation >= ? AND f.mois_facturation <= ? AND {sql_flux_vivant('f')}
    """, (premier_mois, dernier_mois)).fetchall():
        suivi = mois_suivis.setdefault(f['mois'], [0, 0, False])
        ventilation = ventiler_chaine_locataire(f['id_locataire'], conn=conn)
        if ventilation is None:
            reste = max(0, f['appele'] - (f['encaisse'] or 0))
        else:
            ligne = next((m for m in ventilation.mois if m.id_transaction == f['id_transaction']), None)
            if ligne is None:
                suivi[2] = True
                continue
            reste = ligne.reste_loyer
        suivi[0], suivi[1] = suivi[0] + f['appele'], suivi[1] + reste
    echu = dernier_mois_echu_defaut(jour)
    return {mois: (('Avant reprise' if avant_reprise else 'À jour') if reste == 0
                   else 'Partiel' if avant_reprise or reste < appele else 'Impayé' if mois <= echu else 'En attente')
            for mois, (appele, reste, avant_reprise) in mois_suivis.items()}

def get_tresorerie_previsionnelle(nb_mois_futur=12, nb_mois_passe=6, aujourd_hui=None):
    """Documentation retirée de la version publique."""
    from datetime import date as _date
    import calendar as _calendar

    with get_db_context() as conn:

        today = aujourd_hui or _date.today()

        def _add_months(d, n):
            """Documentation retirée de la version publique."""
            month = d.month - 1 + n
            year  = d.year + month // 12
            month = month % 12 + 1
            day   = min(d.day, _calendar.monthrange(year, month)[1])
            return d.replace(year=year, month=month, day=day)

        mois_debut = _add_months(today.replace(day=1), 1 - nb_mois_passe)
        mois_list  = []
        for i in range(nb_mois_passe + nb_mois_futur):
            m = _add_months(mois_debut, i)
            mois_list.append(m.strftime('%Y-%m'))

        noms_mois = ['','Jan','Fév','Mar','Avr','Mai','Jun',
                     'Jul','Aoû','Sep','Oct','Nov','Déc']

        mois_actuel = today.strftime('%Y-%m')
        reels = {}
        rows = conn.execute(f"""
            SELECT f.mois_facturation,
                   COALESCE(SUM({sql_appel_propre('f')}),0) AS appele,
                   COALESCE(SUM(f.total_encaisse_reel),0) AS encaisse
            FROM flux_financiers f
            WHERE f.mois_facturation >= ? AND f.mois_facturation <= ? AND {sql_flux_vivant('f')}
            GROUP BY f.mois_facturation
        """, (mois_list[0], mois_actuel)).fetchall()
        for r in rows:
            r = dict(r)
            reels[r['mois_facturation']] = {
                'appele': r['appele'], 'encaisse': r['encaisse']
            }

        statuts = _statuts_des_mois_ecoules(conn, mois_list[0], mois_actuel, today)

        actifs = [dict(r) for r in conn.execute("""
            SELECT l.id_locataire, l.identite_complete, l.statut_locataire, l.id_bien_affecte,
                   l.date_entree_bail, l.date_expiration_bail, l.renouvellement_tacite,
                   l.date_conge_locataire, l.date_conge_bailleur, l.motif_fin_loyer, l.date_fin_loyer, l.logement_au_depart, l.suivants_connus,
                   l.fin_bail_a_la_sortie,
                   COALESCE(NULLIF(l.loyer_hc_indexe,0), l.loyer_hc_bail) AS loyer,
                   l.charges_bail,
                   b.adresse_complete, b.id_bien,
                   b.regime_location AS bail_regime, b.type_lot AS bail_type_lot,
                   b.zone_tendue AS bail_zone_tendue, b.id_societe AS bail_id_societe,
                   s.forme_juridique AS bail_forme_juridique
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            LEFT JOIN societes s ON b.id_societe = s.id_societe
            WHERE l.statut_locataire = 'Actif'
        """).fetchall()]

        from db.gestion import analyser_fin_bail
        for loc in actifs:
            loc['fin_reelle'] = analyser_fin_bail(loc, avec_points=False)['fin']

    resultat = []
    for mois in mois_list:
        est_futur = mois > mois_actuel
        y, m = int(mois[:4]), int(mois[5:7])
        label = f"{noms_mois[m]} {y}"

        if not est_futur:
            r = reels.get(mois, {'appele': 0, 'encaisse': 0})
            taux = round(r['encaisse'] / r['appele'] * 100, 1) if r['appele'] > 0 else None
            resultat.append({
                'mois':                 mois,
                'label':                label,
                'appele_reel':          int(round(r['appele'])),
                'encaisse_reel':        int(round(r['encaisse'])),
                'projete':              None,
                'est_futur':            False,
                'taux_encaissement':    taux,
                'statut':               statuts.get(mois) if r['appele'] > 0 else None,
                'nb_locataires':        None,
                'baux_echeance_proche': None,
            })
        else:

            projete = 0
            nb_loc  = 0

            baux_echeance_proche = []
            for loc in actifs:
                debut = loc['date_entree_bail'] or ''
                fin   = loc['fin_reelle']
                if debut and debut[:7] > mois:
                    continue
                if fin and fin[:7] < mois:
                    continue
                projete += (loc['loyer'] or 0) + (loc['charges_bail'] or 0)
                nb_loc  += 1

                echeance = loc['date_expiration_bail'] or ''
                if echeance and echeance[:7] == mois:
                    baux_echeance_proche.append(loc['identite_complete'] or '—')
            resultat.append({
                'mois':                 mois,
                'label':                label,
                'appele_reel':          None,
                'encaisse_reel':        None,
                'projete':              int(round(projete)),
                'est_futur':            True,
                'taux_encaissement':    None,
                'statut':               None,
                'nb_locataires':        nb_loc,
                'baux_echeance_proche': baux_echeance_proche,
            })

    return resultat
