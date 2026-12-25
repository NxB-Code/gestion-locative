"""Documentation retirée de la version publique."""
from db.core import get_db_context
from db.ventilation_loyers import sql_flux_vivant




def get_rentabilite_biens():
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        biens = conn.execute("""
            SELECT b.*, s.nom_societe
            FROM biens b LEFT JOIN societes s ON b.id_societe=s.id_societe
            ORDER BY b.id_bien
        """).fetchall()

        resultats = []
        for b in biens:
            id_bien = b['id_bien']

            row = conn.execute(f"""
                SELECT COALESCE(SUM(f.loyer_hc_appele),0) AS loyers_annuels
                FROM flux_financiers f
                JOIN locataires l ON f.id_locataire=l.id_locataire
                WHERE l.id_bien_affecte=?
                  AND {sql_flux_vivant('f')}
                  AND f.mois_facturation >= strftime('%Y-%m', date('now','-12 months'))
                  AND f.mois_facturation < strftime('%Y-%m', date('now'))
            """, (id_bien,)).fetchone()
            loyers_annuels = row['loyers_annuels'] if row else 0


            if loyers_annuels == 0:
                loyers_annuels = (b['loyer_hc_base'] or 0) * 12


            valeur_raw  = b['valeur_achat']
            taxe_raw    = b['taxe_fonciere']
            assur_raw   = b['assurance_annuelle']
            interet_raw = b['interet_emprunt']


            valeur = valeur_raw or 0
            taxe   = taxe_raw or 0
            assur  = assur_raw or 0
            interet= interet_raw or 0
            gestion= int(round(loyers_annuels * (b['frais_gestion_pct'] or 0) / 100))


            t_row = conn.execute("""
                SELECT COALESCE(SUM(montant_ttc),0) AS montant
                FROM travaux WHERE id_bien=? AND statut='Terminé' AND deductible=1
                  AND date_fin >= strftime('%Y-%m-%d', date('now','-365 days'))
            """, (id_bien,)).fetchone()
            travaux_annuels = int(t_row['montant']) if t_row else 0

            charges_nettes = taxe + assur + gestion + interet + travaux_annuels
            revenu_net     = loyers_annuels - charges_nettes

            rent_brute = round(loyers_annuels / valeur * 100, 2) if valeur > 0 else None
            rent_nette = round(revenu_net    / valeur * 100, 2) if valeur > 0 else None

            resultats.append({
                'id_bien':        id_bien,
                'adresse':        b['adresse_complete'],
                'nom_societe':    b['nom_societe'],
                'statut':         b['statut_bien'],

                'valeur_achat':   valeur,
                'loyers_annuels': loyers_annuels,
                'charges_nettes': charges_nettes,
                'revenu_net':     revenu_net,
                'rent_brute':     rent_brute,
                'rent_nette':     rent_nette,
                'taxe_fonciere':  taxe,
                'assurance':      assur,
                'gestion':        gestion,
                'interet':        interet,
                'travaux':        travaux_annuels,

                'valeur_achat_raw':  valeur_raw,
                'taxe_fonciere_raw': taxe_raw,
                'assurance_raw':     assur_raw,
                'interet_raw':       interet_raw,
            })
    return resultats



