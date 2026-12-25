"""Documentation retirée de la version publique."""
from datetime import date, datetime
from db.core import get_db_context, fetchall, fetchone, execute
from db.regularisation_paiements import restes_a_payer
from services.refus_metier import RefusMetier

def resoudre_perimetre_export(filtres):
    """Documentation retirée de la version publique."""
    filtres = dict(filtres or {})
    if filtres.get('id_locataire') or filtres.get('id_bail'):
        q = '''SELECT l.id_locataire, l.id_bien_affecte AS id_bien, b.id_societe
               FROM locataires l LEFT JOIN biens b ON b.id_bien=l.id_bien_affecte
               WHERE 1=1'''
        params = []
        if filtres.get('id_locataire'):
            q += ' AND l.id_locataire=?'
            params.append(filtres['id_locataire'])
        if filtres.get('id_bail'):
            q += ' AND EXISTS (SELECT 1 FROM baux ba WHERE ba.id_locataire=l.id_locataire AND ba.id_bail=?)'
            params.append(filtres['id_bail'])
        contexte = fetchone(q, params)
        if not contexte:
            raise RefusMetier('Locataire ou bail introuvable dans le périmètre sélectionné.')
        if not contexte['id_bien']:
            raise RefusMetier('Le locataire sélectionné doit être rattaché à un bien pour cet export filtré.')
        for cle in ('id_locataire', 'id_bien', 'id_societe'):
            if filtres.get(cle) and filtres[cle] != contexte[cle]:
                raise RefusMetier('Les filtres sélectionnés appartiennent à des périmètres différents.')
            if contexte[cle]:
                filtres[cle] = contexte[cle]
    if filtres.get('id_societe') and filtres.get('id_bien'):
        if not fetchone('SELECT 1 FROM biens WHERE id_bien=? AND id_societe=?',
                        (filtres['id_bien'], filtres['id_societe'])):
            raise RefusMetier('Le bien sélectionné n’appartient pas à la société sélectionnée.')
    return filtres

def get_export_societes(id_societe=None, id_bien=None, id_locataire=None, id_bail=None):
    """Documentation retirée de la version publique."""
    query = 'SELECT s.* FROM societes s WHERE 1=1'
    params = []
    if id_societe:
        query += ' AND s.id_societe=?'
        params.append(id_societe)
    if id_bien or id_locataire or id_bail:
        query += ''' AND EXISTS (SELECT 1 FROM biens b
            LEFT JOIN locataires l ON l.id_bien_affecte=b.id_bien
            LEFT JOIN baux ba ON ba.id_locataire=l.id_locataire
            WHERE b.id_societe=s.id_societe'''
        for value, column in ((id_bien, 'b.id_bien'), (id_locataire, 'l.id_locataire'), (id_bail, 'ba.id_bail')):
            if value:
                query += ' AND ' + column + '=?'
                params.append(value)
        query += ')'
    return fetchall(query + ' ORDER BY s.id_societe', params)

def get_export_locataires(id_societe=None, id_bien=None, id_locataire=None):
    """Documentation retirée de la version publique."""
    q = """
        SELECT l.*, b.adresse_complete, b.id_societe
        FROM locataires l LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
        WHERE 1=1
    """
    params = []
    if id_locataire:
        q += " AND l.id_locataire=?"
        params.append(id_locataire)
    if id_bien:
        q += " AND l.id_bien_affecte=?"
        params.append(id_bien)
    if id_societe:
        q += " AND b.id_societe=?"
        params.append(id_societe)
    q += " ORDER BY l.statut_locataire DESC, l.identite_complete"
    return fetchall(q, params)

def get_export_biens():
    """Documentation retirée de la version publique."""
    return fetchall("""
        SELECT b.*, s.nom_societe FROM biens b
        LEFT JOIN societes s ON b.id_societe=s.id_societe
        ORDER BY b.adresse_complete
    """)

def get_export_travaux():
    """Documentation retirée de la version publique."""
    return fetchall("""
        SELECT t.*, b.adresse_complete FROM travaux t
        LEFT JOIN biens b ON t.id_bien=b.id_bien
        ORDER BY t.date_debut DESC
    """)

def get_export_documents():
    """Documentation retirée de la version publique."""
    return fetchall("""
        SELECT d.*,
               CASE d.type_entite
                 WHEN 'locataire' THEN l.identite_complete
                 WHEN 'bien'      THEN b.adresse_complete
               END AS nom_entite,
               CASE
                 WHEN d.date_expiration != ''
                 THEN CAST(julianday(d.date_expiration) - julianday('now') AS INTEGER)
                 ELSE NULL
               END AS jours_restants
        FROM documents d
        LEFT JOIN locataires l ON d.type_entite='locataire' AND d.id_entite=l.id_locataire
        LEFT JOIN biens b ON d.type_entite='bien' AND d.id_entite=b.id_bien
        ORDER BY d.date_expiration
    """)

def get_export_regularisations(id_societe=None, id_bien=None, id_locataire=None,
                               date_debut=None, date_fin=None):
    """Documentation retirée de la version publique."""
    q = """
        SELECT rc.*, l.identite_complete, b.adresse_complete, b.id_societe
        FROM regularisations_charges rc
        LEFT JOIN locataires l ON rc.id_locataire = l.id_locataire
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        WHERE (rc.archive = 0 OR rc.archive IS NULL)
    """
    params = []
    if id_locataire:
        q += " AND rc.id_locataire=?"
        params.append(id_locataire)
    if id_bien:
        q += " AND l.id_bien_affecte=?"
        params.append(id_bien)
    if id_societe:
        q += " AND b.id_societe=?"
        params.append(id_societe)
    if date_debut:
        q += " AND rc.annee>=?"
        params.append(date_debut[:4])
    if date_fin:
        q += " AND rc.annee<=?"
        params.append(date_fin[:4])
    q += " ORDER BY rc.annee DESC, l.identite_complete"
    regs = fetchall(q, params)
    restes = restes_a_payer([r['id_reg'] for r in regs])
    for r in regs:
        lu = restes[r['id_reg']]
        r.update(paye=lu['recus'] - lu['rendus'], reste=lu['reste'])
    return regs

def get_export_releve_bancaire():
    """Documentation retirée de la version publique."""
    return fetchall("""
        SELECT rb.*, s.nom_societe
        FROM releve_bancaire rb
        LEFT JOIN societes s ON rb.id_societe = s.id_societe
        ORDER BY rb.date_operation DESC
    """)

def get_export_locataires_filtre(id_societe=None, id_bien=None, id_locataire=None):
    """Documentation retirée de la version publique."""
    return get_export_locataires(id_societe=id_societe, id_bien=id_bien, id_locataire=id_locataire)

def get_export_biens_filtre(id_societe=None, id_bien=None):
    """Documentation retirée de la version publique."""
    q = """
        SELECT b.*, s.nom_societe FROM biens b
        LEFT JOIN societes s ON b.id_societe=s.id_societe
        WHERE 1=1
    """
    params = []
    if id_bien:
        q += " AND b.id_bien=?"
        params.append(id_bien)
    if id_societe:
        q += " AND b.id_societe=?"
        params.append(id_societe)
    q += " ORDER BY b.adresse_complete"
    return fetchall(q, params)

def get_export_flux_filtre(id_societe=None, id_bien=None, id_locataire=None,
                           id_bail=None, date_debut=None, date_fin=None):
    """Documentation retirée de la version publique."""
    q = """
        SELECT f.*, l.identite_complete, b.adresse_complete, b.id_societe
        FROM flux_financiers f
        LEFT JOIN locataires l ON f.id_locataire=l.id_locataire
        LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
        WHERE (f.archive = 0 OR f.archive IS NULL)
    """
    params = []
    if id_locataire:
        q += " AND f.id_locataire=?"
        params.append(id_locataire)
    if id_bien:
        q += " AND l.id_bien_affecte=?"
        params.append(id_bien)
    if id_societe:
        q += " AND b.id_societe=?"
        params.append(id_societe)
    if date_debut:
        q += " AND f.mois_facturation>=?"
        params.append(date_debut[:7])
    if date_fin:
        q += " AND f.mois_facturation<=?"
        params.append(date_fin[:7])
    q += " ORDER BY f.mois_facturation DESC"
    return fetchall(q, params)

def get_export_travaux_filtre(id_societe=None, id_bien=None, date_debut=None, date_fin=None):
    """Documentation retirée de la version publique."""
    q = """
        SELECT t.*, b.adresse_complete, b.id_societe FROM travaux t
        LEFT JOIN biens b ON t.id_bien=b.id_bien
        WHERE 1=1
    """
    params = []
    if id_bien:
        q += " AND t.id_bien=?"
        params.append(id_bien)
    if id_societe:
        q += " AND b.id_societe=?"
        params.append(id_societe)
    if date_debut:
        q += " AND t.date_debut>=?"
        params.append(date_debut)
    if date_fin:
        q += " AND t.date_debut<=?"
        params.append(date_fin)
    q += " ORDER BY t.date_debut DESC"
    return fetchall(q, params)

def get_export_sinistres_filtre(id_societe=None, id_bien=None, date_debut=None, date_fin=None):
    """Documentation retirée de la version publique."""
    q = """
        SELECT s.*, b.adresse_complete, b.id_societe
        FROM sinistres s LEFT JOIN biens b ON s.id_bien=b.id_bien
        WHERE s.archive=0
    """
    params = []
    if id_bien:
        q += " AND s.id_bien=?"
        params.append(id_bien)
    if id_societe:
        q += " AND b.id_societe=?"
        params.append(id_societe)
    if date_debut:
        q += " AND s.date_sinistre>=?"
        params.append(date_debut)
    if date_fin:
        q += " AND s.date_sinistre<=?"
        params.append(date_fin)
    q += " ORDER BY s.date_sinistre DESC"
    return fetchall(q, params)

def get_export_documents_filtre(id_societe=None, id_bien=None, id_locataire=None):
    """Documentation retirée de la version publique."""
    q = """
        SELECT d.*,
               CASE d.type_entite
                 WHEN 'locataire' THEN l.identite_complete
                 WHEN 'bien'      THEN b.adresse_complete
               END AS nom_entite,
               CASE
                 WHEN d.date_expiration != ''
                 THEN CAST(julianday(d.date_expiration) - julianday('now') AS INTEGER)
                 ELSE NULL
               END AS jours_restants
        FROM documents d
        LEFT JOIN locataires l ON d.type_entite='locataire' AND d.id_entite=l.id_locataire
        LEFT JOIN biens b ON d.type_entite='bien' AND d.id_entite=b.id_bien
        LEFT JOIN biens bl ON bl.id_bien=l.id_bien_affecte
        WHERE 1=1
    """
    params = []
    if id_locataire:
        q += " AND d.type_entite='locataire' AND d.id_entite=?"
        params.append(id_locataire)
    if id_bien:
        q += " AND (b.id_bien=? OR bl.id_bien=?)"
        params.extend([id_bien, id_bien])
    if id_societe:
        q += " AND (b.id_societe=? OR bl.id_societe=? OR (d.type_entite='societe' AND d.id_entite=?))"
        params.extend([id_societe, id_societe, id_societe])
    q += " ORDER BY d.date_expiration"
    return fetchall(q, params)

def get_export_regularisations_filtre(id_societe=None, id_bien=None, id_locataire=None,
                                       date_debut=None, date_fin=None):
    """Documentation retirée de la version publique."""
    return get_export_regularisations(
        id_societe=id_societe, id_bien=id_bien, id_locataire=id_locataire,
        date_debut=date_debut, date_fin=date_fin,
    )

def get_export_releve_bancaire_filtre(id_societe=None, date_debut=None, date_fin=None,
                                     id_bien=None, id_locataire=None):
    """Documentation retirée de la version publique."""
    q = """
        SELECT rb.*, s.nom_societe
        FROM releve_bancaire rb
        LEFT JOIN societes s ON rb.id_societe = s.id_societe
        WHERE 1=1
    """
    params = []
    if id_societe:
        q += " AND rb.id_societe=?"
        params.append(id_societe)
    if id_bien or id_locataire:

        du_locataire, valeurs = '', []
        if id_bien:
            du_locataire += ' AND l.id_bien_affecte=?'
            valeurs.append(id_bien)
        if id_locataire:
            du_locataire += ' AND l.id_locataire=?'
            valeurs.append(id_locataire)
        q += f''' AND (EXISTS (
            SELECT 1 FROM flux_financiers f
            JOIN locataires l ON l.id_locataire=f.id_locataire
            JOIN biens bi ON bi.id_bien=l.id_bien_affecte
            WHERE f.id_transaction IN (rb.id_transaction, rb.id_transaction_matched)
              AND bi.id_societe=rb.id_societe{du_locataire})
          OR EXISTS (
            SELECT 1 FROM regularisation_paiements p
            JOIN regularisations_charges r ON r.id_reg=p.id_reg
            JOIN locataires l ON l.id_locataire=r.id_locataire
            JOIN biens bi ON bi.id_bien=l.id_bien_affecte
            WHERE p.id_ligne_bancaire=rb.id_ligne AND p.date_annulation=''
              AND bi.id_societe=rb.id_societe{du_locataire})
          OR EXISTS (
            SELECT 1 FROM frais_avances fa
            JOIN locataires l ON l.id_locataire=fa.id_locataire
            JOIN biens bi ON bi.id_bien=l.id_bien_affecte
            WHERE fa.id_ligne_bancaire=rb.id_ligne AND fa.date_annulation=''
              AND bi.id_societe=rb.id_societe{du_locataire})'''
        params += valeurs * 3
        if id_bien and not id_locataire:
            q += ''' OR EXISTS (SELECT 1 FROM depenses d
                WHERE d.id_societe=rb.id_societe AND d.id_bien=?
                AND (d.id_ligne_bancaire=rb.id_ligne
                     OR d.id_depense IN (rb.id_transaction, rb.id_transaction_matched)))'''
            params.append(id_bien)
        q += ')'
    if date_debut:
        q += " AND rb.date_operation>=?"
        params.append(date_debut)
    if date_fin:
        q += " AND rb.date_operation<=?"
        params.append(date_fin)
    q += " ORDER BY rb.date_operation DESC"
    return fetchall(q, params)

def get_export_baux_filtre(id_societe=None, id_bien=None, id_locataire=None, id_bail=None):
    """Documentation retirée de la version publique."""
    q = """
        SELECT b.*, l.identite_complete, bi.adresse_complete, bi.id_societe
        FROM baux b
        LEFT JOIN locataires l ON b.id_locataire = l.id_locataire
        LEFT JOIN biens bi ON l.id_bien_affecte = bi.id_bien
        WHERE 1=1
    """
    params = []
    if id_bail:
        q += " AND b.id_bail=?"
        params.append(id_bail)
    if id_locataire:
        q += " AND b.id_locataire=?"
        params.append(id_locataire)
    if id_bien:
        q += " AND l.id_bien_affecte=?"
        params.append(id_bien)
    if id_societe:
        q += " AND bi.id_societe=?"
        params.append(id_societe)
    q += " ORDER BY b.date_signature DESC"
    return fetchall(q, params)

def get_export_historique_revisions(id_societe=None, id_bien=None, id_locataire=None,
                                    date_debut=None, date_fin=None):
    """Documentation retirée de la version publique."""
    q = """
        SELECT hr.*, l.identite_complete, b.adresse_complete
        FROM historique_revisions hr
        LEFT JOIN locataires l ON hr.id_locataire = l.id_locataire
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        WHERE 1=1
    """
    params = []
    for value, column, operator in ((id_societe,'b.id_societe','='),
            (id_bien,'b.id_bien','='), (id_locataire,'hr.id_locataire','='),
            (date_debut,'hr.date_revision','>='), (date_fin,'hr.date_revision','<=')):
        if value:
            q += ' AND ' + column + operator + '?'
            params.append(value)
    return fetchall(q + ' ORDER BY hr.date_revision DESC', params)

def get_export_etats_lieux(id_societe=None, id_bien=None, id_locataire=None,
                         date_debut=None, date_fin=None):
    """Documentation retirée de la version publique."""
    q = """
        SELECT el.id_edl, el.type_edl, el.date_edl, el.realise_par, el.statut,
               el.releve_compteur_eau, el.releve_compteur_elec, el.releve_compteur_gaz,
               el.nb_jeux_cles, el.observations_generales,
               l.identite_complete, b.adresse_complete,
               (SELECT COUNT(*) FROM edl_pieces WHERE id_edl = el.id_edl) as nb_pieces,
               (SELECT COUNT(*) FROM edl_elements ee
                JOIN edl_pieces ep ON ee.id_piece = ep.id_piece
                WHERE ep.id_edl = el.id_edl AND ee.etat IN ('Dégradé', 'Hors service')) as nb_degradations
        FROM etats_lieux el
        LEFT JOIN locataires l ON el.id_locataire = l.id_locataire
        LEFT JOIN biens b ON el.id_bien = b.id_bien
        WHERE (el.archive = 0 OR el.archive IS NULL)
    """
    params = []
    for value, column, operator in ((id_societe,'b.id_societe','='),
            (id_bien,'el.id_bien','='), (id_locataire,'el.id_locataire','='),
            (date_debut,'el.date_edl','>='), (date_fin,'el.date_edl','<=')):
        if value:
            q += ' AND ' + column + operator + '?'
            params.append(value)
    return fetchall(q + ' ORDER BY el.date_edl DESC', params)
