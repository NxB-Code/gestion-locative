"""Documentation retirée de la version publique."""

def lire_paiements(conn, id_societe=None, id_bien=None, id_locataire=None, date_debut=None, date_fin=None):
    """Documentation retirée de la version publique."""
    sql = """
        SELECT pd.id, pd.id_transaction, pd.date_paiement, pd.montant_paye, pd.mode_paiement,
               pd.reference_paiement, pd.notes, f.mois_facturation, f.id_locataire, f.rapproche,
               l.identite_complete, b.id_bien, b.adresse_complete, b.id_societe, s.nom_societe
        FROM flux_paiements_details pd
        JOIN flux_financiers f ON f.id_transaction = pd.id_transaction
        LEFT JOIN locataires l ON l.id_locataire = f.id_locataire
        LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte
        LEFT JOIN societes s ON s.id_societe = b.id_societe
        WHERE COALESCE(f.archive, 0) = 0
    """
    params = []
    if id_societe:
        sql += " AND b.id_societe = ?"
        params.append(id_societe)
    if id_bien:
        sql += " AND l.id_bien_affecte = ?"
        params.append(id_bien)
    if id_locataire:
        sql += " AND f.id_locataire = ?"
        params.append(id_locataire)
    if date_debut:
        sql += " AND substr(pd.date_paiement, 1, 10) >= ?"
        params.append(str(date_debut)[:10])
    if date_fin:
        sql += " AND substr(pd.date_paiement, 1, 10) <= ?"
        params.append(str(date_fin)[:10])
    sql += " ORDER BY pd.date_paiement, pd.id"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]

def lire_remises(conn, id_societe=None, id_bien=None, id_locataire=None, date_debut=None, date_fin=None):
    """Documentation retirée de la version publique."""
    from db.loyers import compte_remise_de_la_societe
    sql = """
        SELECT f.id_transaction, f.mois_facturation, f.id_locataire, f.remise_base, f.remise_taxe, f.date_remise,
               l.identite_complete, b.id_bien, b.adresse_complete, b.id_societe, s.nom_societe
        FROM flux_financiers f
        LEFT JOIN locataires l ON l.id_locataire = f.id_locataire
        LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte
        LEFT JOIN societes s ON s.id_societe = b.id_societe
        WHERE COALESCE(f.archive, 0) = 0
          AND COALESCE(f.statut_paiement, '') <> 'Annulé'
          AND COALESCE(f.remise_base, 0) + COALESCE(f.remise_taxe, 0) > 0
    """
    params = []
    if id_societe:
        sql += " AND b.id_societe = ?"
        params.append(id_societe)
    if id_bien:
        sql += " AND l.id_bien_affecte = ?"
        params.append(id_bien)
    if id_locataire:
        sql += " AND f.id_locataire = ?"
        params.append(id_locataire)
    if date_debut:
        sql += " AND substr(f.date_remise, 1, 10) >= ?"
        params.append(str(date_debut)[:10])
    if date_fin:
        sql += " AND substr(f.date_remise, 1, 10) <= ?"
        params.append(str(date_fin)[:10])
    sql += " ORDER BY f.date_remise, f.id_transaction"
    remises = [dict(r) for r in conn.execute(sql, params).fetchall()]
    comptes = {}
    for r in remises:
        soc = r['id_societe']
        if soc not in comptes:
            ligne = conn.execute("SELECT * FROM societes WHERE id_societe = ?", (soc,)).fetchone() if soc else None
            comptes[soc] = compte_remise_de_la_societe(ligne)
        r['compte'] = comptes[soc]
    return remises
