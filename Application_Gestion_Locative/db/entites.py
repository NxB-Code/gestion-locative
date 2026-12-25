"""Documentation retirée de la version publique."""
from datetime import date, datetime
from db.core import get_db_context, fetchall, fetchone, execute

def get_societes():

    return fetchall("SELECT * FROM societes WHERE archive=0 ORDER BY nom_societe")

def get_societe(id_societe):
    return fetchone("SELECT * FROM societes WHERE id_societe=?", (id_societe,))

def est_assujettie_tva(id_societe) -> bool:
    """Documentation retirée de la version publique."""
    if not id_societe:
        return False
    try:
        row = fetchone(
            "SELECT assujetti_tva FROM societes WHERE id_societe=?",
            (id_societe,)
        )
    except Exception:

        return False
    if not row:
        return False

    try:
        flag = row['assujetti_tva']
    except (KeyError, IndexError, TypeError):
        try:
            flag = row[0]
        except Exception:
            return False
    if flag is None:
        return False
    try:
        return int(flag) == 1
    except (TypeError, ValueError):
        return False

def get_biens(id_societe=None):

    _base_query = """
        SELECT b.*, s.nom_societe,
               COUNT(DISTINCT CASE WHEN p.archive = 0 THEN p.id_photo END) AS nb_photos,
               COUNT(DISTINCT CASE WHEN l.statut_locataire != 'Sorti'
                                    AND (l.archive = 0 OR l.archive IS NULL)
                               THEN l.id_locataire END) AS nb_locataires_actifs
        FROM biens b
        LEFT JOIN societes s ON b.id_societe = s.id_societe
        LEFT JOIN photos_bien p ON p.id_bien = b.id_bien
        LEFT JOIN locataires l ON l.id_bien_affecte = b.id_bien
        WHERE b.archive = 0
    """
    if id_societe:
        return fetchall(_base_query + " AND b.id_societe = ? GROUP BY b.id_bien ORDER BY b.id_bien",
                        (id_societe,))
    return fetchall(_base_query + " GROUP BY b.id_bien ORDER BY b.id_bien")

def get_biens_actifs():
    """Documentation retirée de la version publique."""
    return fetchall(
        "SELECT * FROM biens WHERE (archive=0 OR archive IS NULL) ORDER BY id_bien"
    )

def compter_locataires_actifs_bien(id_bien):
    """Documentation retirée de la version publique."""
    row = fetchone(
        """SELECT COUNT(*) as nb FROM locataires
           WHERE id_bien_affecte=?
           AND statut_locataire != 'Sorti'
           AND (archive = 0 OR archive IS NULL)""",
        (id_bien,)
    )
    return row['nb'] if row else 0

def get_bien(id_bien):
    return fetchone("""
        SELECT b.*, s.nom_societe, s.adresse_siege
        FROM biens b LEFT JOIN societes s ON b.id_societe=s.id_societe
        WHERE b.id_bien=?""", (id_bien,))

def get_locataires(statut=None, id_societe=None):
    q = """
        SELECT l.*, b.adresse_complete, b.type_lot, b.id_societe, s.nom_societe
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
        LEFT JOIN societes s ON b.id_societe=s.id_societe
    """
    conds, params = ["l.archive=0"], []
    if statut:
        conds.append("l.statut_locataire=?"); params.append(statut)
    if id_societe:
        conds.append("b.id_societe=?"); params.append(id_societe)
    where = " WHERE " + " AND ".join(conds)
    return fetchall(q + where + " ORDER BY l.statut_locataire DESC, l.identite_complete", params)

def get_locataire(id_locataire):
    return fetchone("""
        SELECT l.*, b.adresse_complete, b.type_lot, b.regime_location,
               s.nom_societe, s.adresse_siege, s.representant_legal,
               s.forme_juridique, s.capital_social
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
        LEFT JOIN societes s ON b.id_societe=s.id_societe
        WHERE l.id_locataire=?""", (id_locataire,))

def _flux_filtres(id_locataire=None, id_bien=None, id_societe=None,
                  statut=None, mois_debut=None, mois_fin=None):
    """Documentation retirée de la version publique."""
    conditions, params = ["f.archive=0"], []
    if id_locataire:
        conditions.append("f.id_locataire = ?"); params.append(id_locataire)
    if id_bien:
        conditions.append("l.id_bien_affecte = ?"); params.append(id_bien)
    if id_societe:
        conditions.append("b.id_societe = ?");     params.append(id_societe)
    if statut:

        from db.loyers import sql_statut_affiche_flux
        conditions.append(sql_statut_affiche_flux('f') + " = ?"); params.append(statut)
    if mois_debut:
        conditions.append("f.mois_facturation >= ?"); params.append(mois_debut)
    if mois_fin:
        conditions.append("f.mois_facturation <= ?");  params.append(mois_fin)
    return "WHERE " + " AND ".join(conditions), params

_TRIS_SQL_FLUX = {cle: cle for cle in (
    'mois_facturation', 'identite_complete', 'adresse_complete', 'total_appele', 'total_encaisse_reel',
    'solde_comptable', 'statut_paiement', 'id_locataire', 'date_encaissement',
)}
_TRIS_SQL_FLUX['id_societe'] = 'b.id_societe'

def get_flux(id_locataire=None, id_bien=None, id_societe=None,
             statut=None, mois_debut=None, mois_fin=None,
             tri='mois_facturation', ordre='DESC',
             limit=None, offset=0):
    """Documentation retirée de la version publique."""

    colonne = _TRIS_SQL_FLUX.get(tri, 'mois_facturation')

    ordre = 'ASC' if str(ordre).upper() == 'ASC' else 'DESC'

    where, params = _flux_filtres(id_locataire, id_bien, id_societe,
                                  statut, mois_debut, mois_fin)
    limite_sql = ""
    if limit is not None:
        limite_sql = "LIMIT ? OFFSET ?"
        params = params + [int(limit), int(offset)]
    q = f"""
        SELECT f.*, l.identite_complete, l.id_bien_affecte,
               b.adresse_complete, b.id_societe,
               s.nom_societe,
               (SELECT COUNT(*) FROM documents_flux df
                WHERE df.id_transaction = f.id_transaction AND df.archive = 0) AS nb_documents
        FROM flux_financiers f
        LEFT JOIN locataires l ON f.id_locataire = l.id_locataire
        LEFT JOIN biens b      ON l.id_bien_affecte = b.id_bien
        LEFT JOIN societes s   ON b.id_societe = s.id_societe
        {where}
        ORDER BY {colonne} {ordre}, f.id_locataire
        {limite_sql}
    """
    return fetchall(q, params)

def get_flux_synthese(id_locataire=None, id_bien=None, id_societe=None,
                      statut=None, mois_debut=None, mois_fin=None):
    """Documentation retirée de la version publique."""
    from db.loyers import sql_statut_affiche_flux
    from db.ventilation_loyers import sql_appel_propre
    where, params = _flux_filtres(id_locataire, id_bien, id_societe,
                                  statut, mois_debut, mois_fin)
    row = fetchone(f"""
        SELECT COUNT(*)                                AS nb_total,
               COALESCE(SUM({sql_appel_propre('f')}), 0) AS total_appele,
               COALESCE(SUM(f.total_encaisse_reel), 0) AS total_encaisse,
               COALESCE(SUM(CASE WHEN {sql_statut_affiche_flux('f')} NOT IN ('Soldé', 'Encaissé', 'Trop-perçu')
                                 THEN 1 ELSE 0 END), 0) AS nb_impayes
        FROM flux_financiers f
        LEFT JOIN locataires l ON f.id_locataire = l.id_locataire
        LEFT JOIN biens b      ON l.id_bien_affecte = b.id_bien
        {where}
    """, params)
    return row or {'nb_total': 0, 'total_appele': 0,
                   'total_encaisse': 0, 'nb_impayes': 0}

def _cle_tri_statut(libelle):
    """Documentation retirée de la version publique."""
    import unicodedata
    return unicodedata.normalize('NFD', libelle or '').encode('ascii', 'ignore').decode().lower()

TRIS_MONTANTS_FLUX = {'appele': 'appel_propre', 'encaisse': 'encaisse_rattache', 'reste': 'reste_mois'}

TRIS_SQL_FLUX_DERIVES = ('mois_facturation', 'identite_complete', 'adresse_complete', 'id_societe', 'id_locataire',
                         'date_encaissement')

def _imputation_du_mois(mois_ventile, encaisse):
    """Documentation retirée de la version publique."""
    if mois_ventile is None or encaisse < 0 or mois_ventile.impute == encaisse:
        return None
    genre = 'credit' if mois_ventile.impute > encaisse else 'autres_mois'
    return {'genre': genre, 'impute': mois_ventile.impute, 'encaisse': encaisse, 'ecart': abs(mois_ventile.impute - encaisse)}

def enrichir_lignes_flux(lignes):
    """Documentation retirée de la version publique."""
    from db.loyers import ids_locataires_perimetre_relance
    from db.ventilation_loyers import (ventiler_chaine_locataire, lecteur_du_mois_exigible, statut_du_flux, est_a_traiter,
                                       document_du_mois, appel_propre_flux, STATUT_AVANT_REPRISE)
    mois_exigible, echus = lecteur_du_mois_exigible(), {}
    perimetre_relance = ids_locataires_perimetre_relance()
    ventilations, index, excedents = {}, {}, {}
    for f in lignes:
        loc = f.get('id_locataire')
        if loc not in ventilations:
            ventilation = ventiler_chaine_locataire(loc) if loc else None
            ventilations[loc] = ventilation
            cumul, restes, nes = (ventilation.reste_ouverture if ventilation else 0), {}, {}
            credit_avant = max(0, -int(ventilation.solde_ouverture or 0)) if ventilation else 0
            for m in (ventilation.mois if ventilation else ()):
                cumul += m.reste
                restes[m.id_transaction] = (m, cumul)
                credit_apres = max(0, -m.solde_apres)
                nes[m.id_transaction] = max(0, credit_apres - credit_avant)
                credit_avant = credit_apres
            index[loc] = restes
            echus[loc] = mois_exigible(loc)
            excedents[loc] = nes
        f['statut_affiche'] = statut_du_flux(f, ventilation=ventilations[loc], dernier_mois_echu=echus[loc])
        f['trop_percu_mois'] = excedents[loc].get(f.get('id_transaction'))

        f['vignette_flux'] = ('Soldé' if f['statut_affiche'] == 'Trop-perçu' and not f['trop_percu_mois'] else f['statut_affiche'])
        trouve = index[loc].get(f.get('id_transaction'))
        f['a_traiter'] = bool(trouve and loc in perimetre_relance and est_a_traiter(trouve[0], dernier_mois_echu=echus[loc]))
        f['reste_a_ce_jour'] = trouve[1] if trouve else None
        f['paiement_offert'] = bool(trouve and trouve[1] > 0 and not int(f.get('rapproche') or 0))
        document = document_du_mois(ventilations[loc], f.get('id_transaction')) if trouve else None
        f['document_offert'] = bool(document and document['code'] != 'aucun')
        f['document_libelle'] = document['libelle'] if document else ''
        mois_ventile = trouve[0] if trouve else None
        f['appel_propre'] = appel_propre_flux(f)
        f['encaisse_rattache'] = int(f.get('total_encaisse_reel') or 0)
        f['avant_reprise'] = f['statut_affiche'] == STATUT_AVANT_REPRISE
        f['reste_mois'] = mois_ventile.reste if mois_ventile else None
        f['reste_nature'] = ('restitution' if mois_ventile and mois_ventile.reste_loyer == 0
                             and mois_ventile.reste_remboursement > 0 else None)
        f['credit_compte'] = ventilations[loc].credit if ventilations[loc] is not None else None
        f['imputation'] = _imputation_du_mois(mois_ventile, f['encaisse_rattache'])
    return lignes

def get_flux_derives(id_locataire=None, id_bien=None, id_societe=None, mois_debut=None, mois_fin=None,
                     tri='mois_facturation', ordre='DESC'):
    """Documentation retirée de la version publique."""
    desc = str(ordre).upper() == 'DESC'
    lignes = get_flux(id_locataire=id_locataire, id_bien=id_bien, id_societe=id_societe, statut=None,
                      mois_debut=mois_debut, mois_fin=mois_fin,
                      tri=tri if tri in TRIS_SQL_FLUX_DERIVES else 'mois_facturation', ordre=ordre)
    enrichir_lignes_flux(lignes)
    if tri == 'statut_paiement':

        lignes.sort(key=lambda f: _cle_tri_statut(f.get('vignette_flux', f['statut_affiche'])), reverse=desc)
    elif tri in TRIS_MONTANTS_FLUX:
        champ = TRIS_MONTANTS_FLUX[tri]
        avec = [f for f in lignes if not f['avant_reprise'] and f[champ] is not None]
        sans = [f for f in lignes if f['avant_reprise'] or f[champ] is None]
        avec.sort(key=lambda f: f[champ], reverse=desc)
        lignes = avec + sans
    return lignes

def filtrer_flux_par_statut(lignes, statut):
    """Documentation retirée de la version publique."""
    return [f for f in lignes if f.get('vignette_flux', f['statut_affiche']) == statut] if statut else list(lignes)

def sans_avant_reprise(lignes):
    """Documentation retirée de la version publique."""
    return [f for f in lignes if not f['avant_reprise']]

def _totaux_des_colonnes(lignes):
    """Documentation retirée de la version publique."""
    return (len(lignes), sum(f['appel_propre'] for f in lignes), sum(f['encaisse_rattache'] for f in lignes),
            sum(f['reste_mois'] or 0 for f in lignes))

def totaux_page_flux(lignes):
    """Documentation retirée de la version publique."""
    compte = [f for f in lignes if not f['avant_reprise']]
    avant = [f for f in lignes if f['avant_reprise']]
    nb, appele, encaisse, reste = _totaux_des_colonnes(compte)
    nb_avant, appele_avant, encaisse_avant, _ = _totaux_des_colonnes(avant)
    return {'nb': nb, 'appele': appele, 'encaisse': encaisse, 'reste': reste,
            'avant_reprise': ({'nb': nb_avant, 'appele': appele_avant, 'encaisse': encaisse_avant} if nb_avant else None)}

def reste_ouverture_du_perimetre(id_locataire=None, id_bien=None, id_societe=None):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import ventiler_chaine_locataire
    conditions, params = [], []
    if id_locataire:
        conditions.append("l.id_locataire = ?"); params.append(id_locataire)
    if id_bien:
        conditions.append("l.id_bien_affecte = ?"); params.append(id_bien)
    if id_societe:
        conditions.append("b.id_societe = ?"); params.append(id_societe)
    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    total = 0
    for ligne in fetchall("SELECT l.id_locataire FROM locataires l LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien" + where, params):
        ventilation = ventiler_chaine_locataire(ligne['id_locataire'])
        total += ventilation.reste_ouverture if ventilation is not None else 0
    return total

def synthese_flux_derives(lignes, *, reste_ouverture=None, seulement=''):
    """Documentation retirée de la version publique."""
    totaux = totaux_page_flux(lignes)
    ouverture = reste_ouverture or 0
    return {'nb_total': totaux['nb'], 'appele': totaux['appele'], 'encaisse': totaux['encaisse'],
            'reste': totaux['reste'] + ouverture, 'reste_mois': totaux['reste'], 'reste_ouverture': ouverture,
            'avec_ouverture': reste_ouverture is not None, 'seulement': seulement,
            'nb_impayes': sum(1 for f in lignes if f.get('a_traiter')), 'avant_reprise': totaux['avant_reprise']}

def get_solde_locataire(id_locataire, *, pour_sortie=False):
    """Documentation retirée de la version publique."""

    from db.loyers import calculer_solde_chaine_independant
    flux = fetchall("""
        SELECT * FROM flux_financiers
        WHERE id_locataire=? AND (archive=0 OR archive IS NULL)
        ORDER BY mois_facturation ASC
    """, (id_locataire,))
    from db.ventilation_loyers import appel_propre_flux
    total_appele  = sum(appel_propre_flux(f) for f in flux)
    total_encaisse = sum(int(f.get('total_encaisse_reel', 0) or 0) for f in flux)
    row_ouv        = fetchone(
        "SELECT solde_ouverture, jour_limite_paiement, date_entree_bail FROM locataires WHERE id_locataire=?",
        (id_locataire,))
    solde_ouverture = int((row_ouv or {}).get('solde_ouverture') or 0)
    solde_du       = calculer_solde_chaine_independant(id_locataire)
    if solde_du is None:

        solde_du = total_appele - total_encaisse
    solde          = -solde_du

    from db.ventilation_loyers import (ventiler_chaine_locataire, sommes_dues, dernier_mois_exigible,
                                       statut_derive, statut_du_flux)
    ventilation = ventiler_chaine_locataire(id_locataire)
    flux_impayes, derniers_flux, arriere_ouverture, total_restitution, nb_impayes, a_echoir, impaye_echu = \
        [], [], 0, 0, 0, 0, 0
    taux_recouvrement_echu = None
    dernier_echu = dernier_mois_exigible(row_ouv)
    if ventilation is not None and pour_sortie:
        dernier_echu = max([dernier_echu] + [m.mois for m in ventilation.mois])

    for f in flux:
        f['statut_affiche'] = statut_du_flux(f, ventilation=ventilation, dernier_mois_echu=dernier_echu)
    if ventilation is not None:
        sommes = sommes_dues(ventilation, dernier_echu)
        a_echoir = max(0, ventilation.solde_net) - sommes['total_du']
        arriere_ouverture, total_restitution = sommes['arriere_ouverture'], sommes['total_restitution']
        nb_impayes = sommes['nb_mois']
        impaye_echu = sommes['total_du']
        flux_impayes = [{'id_transaction': m.id_transaction, 'mois_facturation': m.mois,
                         'appele_propre': m.appele_propre, 'impute': m.impute,
                         'encaisse_rattache': m.encaisse_rattache, 'reste_loyer': m.reste_loyer}
                        for m in sommes['mois_loyer']]

        mois_echus = [m for m in ventilation.mois if m.mois <= dernier_echu]
        appele_echu = sum(max(0, m.appele_propre) for m in mois_echus)
        reste_echu = sum(m.reste_loyer for m in mois_echus)
        if appele_echu > 0:
            taux_recouvrement_echu = round(100 * (appele_echu - reste_echu) / appele_echu)
        for m in sorted(ventilation.mois, key=lambda x: (x.mois, x.id_transaction), reverse=True)[:6]:
            derniers_flux.append({'mois_facturation': m.mois, 'appele_propre': m.appele_propre,
                                  'encaisse_rattache': m.encaisse_rattache, 'reste_loyer': m.reste_loyer,
                                  'statut': statut_derive(m, dernier_mois_echu=dernier_echu, credit=ventilation.credit)})
    return {
        'flux':           flux,
        'total_appele':   total_appele,
        'total_encaisse': total_encaisse,
        'solde':          solde,
        'solde_du':       solde_du,
        'solde_ouverture': solde_ouverture,
        'nb_impayes':     nb_impayes,
        'flux_impayes':   flux_impayes,
        'arriere_ouverture': arriere_ouverture,
        'total_restitution': total_restitution,
        'a_echoir':       a_echoir,
        'impaye_echu':    impaye_echu,
        'derniers_flux':  derniers_flux,
        'solde_du_echu':  solde_du - a_echoir,
        'taux_recouvrement_echu': taux_recouvrement_echu,
    }

def get_transaction(id_transaction):
    """Documentation retirée de la version publique."""
    return fetchone("""
        SELECT f.*, l.identite_complete, l.email_contact, l.telephone,
               l.co_titulaire_nom, l.co_titulaire_email,
               l.mode_charges_commercial, l.consentement_email,
               b.adresse_complete, b.type_lot, b.numero_lot, b.regime_location, b.id_societe,
               b.gestion_deleguee, b.gestionnaire_nom, b.gestionnaire_email,
               b.gestionnaire_adresse, b.gestionnaire_type_mandat,
               b.gestionnaire_loyer_garanti,
               b.type_activite_lmnp, b.taux_tva,
               b.dpe_classe, b.zone_tendue,
               b.loyer_reference, b.loyer_reference_majore, b.surface_m2,
               s.nom_societe, s.adresse_siege, s.representant_legal,
               s.forme_juridique, s.capital_social, s.num_tva, s.siret,
               s.rcs, s.greffe,
               hr.date_revision AS irl_date_revision,
               hr.trimestre_nouveau AS irl_trimestre,
               hr.irl_nouveau AS irl_valeur
        FROM flux_financiers f
        LEFT JOIN locataires l ON f.id_locataire=l.id_locataire
        LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
        LEFT JOIN societes s ON b.id_societe=s.id_societe
        LEFT JOIN (
            SELECT id_locataire, date_revision, trimestre_nouveau, irl_nouveau
            FROM historique_revisions
            WHERE indice='IRL'
            GROUP BY id_locataire
            HAVING date_revision = MAX(date_revision)
        ) hr ON f.id_locataire=hr.id_locataire
        WHERE f.id_transaction=?""", (id_transaction,))

def get_annees_flux():
    """Documentation retirée de la version publique."""
    rows = fetchall("SELECT DISTINCT substr(mois_facturation,1,4) AS annee FROM flux_financiers ORDER BY annee DESC")
    return [r['annee'] for r in rows if r['annee']]

