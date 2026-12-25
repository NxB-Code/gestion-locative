"""Documentation retirée de la version publique."""
from db.core import get_db_context
from ._commun import _arrondi_demi_haut

































































TAUX_CRL_PCT = 2.5
DUREE_ELIGIBILITE_CRL_ANNEES = 15
SEUIL_EXONERATION_CRL_CENTIMES = 183000


def _bien_soumis_tva_crl(conn, id_bien):
    """Documentation retirée de la version publique."""
    row = conn.execute(
        "SELECT taux_tva FROM biens WHERE id_bien = ?", (id_bien,)
    ).fetchone()
    if row and (row['taux_tva'] or 0) > 0:
        return True, "loyers soumis à la TVA (taux de TVA renseigné sur la fiche du bien)"












    row_bail = conn.execute("""
        SELECT 1
        FROM baux ba
        JOIN locataires l ON l.id_locataire = ba.id_locataire
        WHERE l.id_bien_affecte = ?
          AND COALESCE(l.archive, 0) = 0
          AND (l.statut_locataire IS NULL OR l.statut_locataire != 'Sorti')
          AND ba.statut IN ('Signé', 'Signe', 'Actif', 'En cours', 'Importé', 'Importe')
          AND ba.tva_taux IS NOT NULL AND ba.tva_taux > 0
          AND ba.version = (
              SELECT MAX(b2.version) FROM baux b2
              WHERE b2.id_locataire = ba.id_locataire
                AND b2.statut IN ('Signé', 'Signe', 'Actif', 'En cours', 'Importé', 'Importe')
          )
        LIMIT 1
    """, (id_bien,)).fetchone()
    if row_bail:
        return True, "loyers soumis à la TVA (bail commercial en vigueur avec option TVA)"

    return False, None


def get_crl_societe(id_societe, annee):
    """Documentation retirée de la version publique."""
    annee = int(annee)

    with get_db_context() as conn:
        soc_row = conn.execute(
            "SELECT regime_fiscal FROM societes WHERE id_societe = ?",
            (id_societe,),
        ).fetchone()

        resultat_hors_champ = {
            'id_societe':          id_societe,
            'annee':               annee,
            'regime_fiscal':       (soc_row['regime_fiscal'] or '') if soc_row else '',
            'applicable':          False,
            'taux_pct':            TAUX_CRL_PCT,
            'lignes':              [],
            'biens_non_eligibles': [],
            'biens_a_renseigner':  [],
            'total_assiette':      0,
            'total_crl':           0,
            'avertissements':      [],
        }

        if not soc_row:
            resultat_hors_champ['avertissements'].append(
                f"Société {id_societe} introuvable : CRL non calculée."
            )
            return resultat_hors_champ

        regime = (soc_row['regime_fiscal'] or '').strip()
        if regime != 'IS':




            return resultat_hors_champ









        loyers_rows = conn.execute("""
            SELECT b.id_bien, b.adresse_complete, b.annee_construction,
                   COALESCE(SUM(f.loyer_hc_appele), 0) AS assiette
            FROM biens b
            LEFT JOIN locataires l ON l.id_bien_affecte = b.id_bien
            LEFT JOIN flux_financiers f ON f.id_locataire = l.id_locataire
                                       AND f.mois_facturation LIKE ?
                                       AND f.archive = 0
            WHERE b.id_societe = ?
            GROUP BY b.id_bien
            ORDER BY b.id_bien
        """, (f"{annee}-%", id_societe)).fetchall()

        lignes         = []
        non_eligibles  = []
        a_renseigner   = []
        avertissements = []
        total_assiette = 0
        total_crl      = 0

        for row in loyers_rows:
            id_bien = row['id_bien']
            adresse = row['adresse_complete'] or id_bien
            annee_construction = row['annee_construction']
            assiette = int(row['assiette'] or 0)



            if not annee_construction:
                a_renseigner.append({'id_bien': id_bien, 'adresse': adresse})
                continue

            age_ans = annee - int(annee_construction)











            if age_ans < DUREE_ELIGIBILITE_CRL_ANNEES:
                non_eligibles.append({
                    'id_bien': id_bien,
                    'adresse': adresse,
                    'motif': (
                        f"achevé depuis moins de {DUREE_ELIGIBILITE_CRL_ANNEES} ans "
                        f"(construction {annee_construction}, soit {age_ans} an(s) "
                        f"au 1er janvier {annee})"
                    ),
                })
                continue
            if age_ans == DUREE_ELIGIBILITE_CRL_ANNEES:
                non_eligibles.append({
                    'id_bien': id_bien,
                    'adresse': adresse,
                    'motif': (
                        f"à vérifier : achevé en {annee_construction}, à la limite "
                        f"des {DUREE_ELIGIBILITE_CRL_ANNEES} ans requis au 1er janvier "
                        f"{annee} — l'éligibilité dépend de la date exacte "
                        f"d'achèvement (non compté automatiquement)"
                    ),
                })
                avertissements.append(
                    f"Bien « {adresse} » : achèvement en {annee_construction}, à la "
                    f"limite d'éligibilité CRL (15 ans au moins au 1er janvier "
                    f"{annee}). Non compté par prudence — vérifiez la date exacte "
                    f"d'achèvement."
                )
                continue

            soumis_tva, motif_tva = _bien_soumis_tva_crl(conn, id_bien)
            if soumis_tva:
                non_eligibles.append({'id_bien': id_bien, 'adresse': adresse, 'motif': motif_tva})
                continue

            if assiette <= SEUIL_EXONERATION_CRL_CENTIMES:
                non_eligibles.append({
                    'id_bien': id_bien,
                    'adresse': adresse,
                    'motif': (
                        f"loyer annuel ({assiette / 100:.2f} €) ≤ seuil d'exonération "
                        f"({SEUIL_EXONERATION_CRL_CENTIMES / 100:.0f} €)"
                    ),
                })
                continue








            crl_bien = _arrondi_demi_haut(assiette * 25, 1000)
            total_assiette += assiette
            total_crl      += crl_bien
            lignes.append({
                'id_bien':            id_bien,
                'adresse':            adresse,
                'annee_construction': int(annee_construction),
                'age_ans':            age_ans,
                'assiette':           assiette,
                'crl':                crl_bien,
            })














            brouillon_tva = conn.execute("""
                SELECT 1
                FROM baux ba
                JOIN locataires l ON l.id_locataire = ba.id_locataire
                WHERE l.id_bien_affecte = ?
                  AND COALESCE(l.archive, 0) = 0
                  AND (l.statut_locataire IS NULL OR l.statut_locataire != 'Sorti')
                  AND ba.statut = 'Brouillon'
                  AND ba.tva_taux IS NOT NULL AND ba.tva_taux > 0
                  AND NOT EXISTS (
                      SELECT 1 FROM baux b2
                      WHERE b2.id_locataire = ba.id_locataire
                        AND b2.version >= ba.version
                        AND b2.statut IN ('Signé', 'Signe', 'Actif',
                                          'En cours', 'Importé', 'Importe')
                  )
                LIMIT 1
            """, (id_bien,)).fetchone()
            if brouillon_tva:
                avertissements.append(
                    f"Bien « {adresse} » : un bail avec option TVA existe en "
                    f"statut 'Brouillon' (non signé) — il n'exonère PAS de la "
                    f"CRL tant qu'il n'est pas signé, le bien reste donc "
                    f"compté. Si ses loyers sont réellement soumis à la TVA, "
                    f"signez/mettez à jour le bail avant de déclarer (sinon "
                    f"la CRL affichée est due à tort sur ce bien)."
                )

        if a_renseigner:
            noms = ', '.join(b['adresse'] for b in a_renseigner)
            avertissements.append(
                "Année de construction/achèvement manquante pour : " + noms +
                " — bien(s) exclu(s) du calcul de la CRL tant que le champ "
                "n'est pas renseigné sur la fiche du bien (jamais compté "
                "par défaut)."
            )

        if lignes:
            avertissements.append(
                "Approximation retenue : l'année de construction de la "
                "fiche bien est utilisée comme année d'achèvement au sens "
                "de la CRL (art. 234 nonies CGI) — à vérifier en cas de "
                "rénovation lourde ayant valu un nouvel achèvement fiscal."
            )
            avertissements.append(
                "Assiette calculée sur les loyers hors charges appelés de l'année ; "
                "la loi retient les recettes perçues (art. 234 duodecies du CGI) : "
                "écart possible en cas d'impayé ou de paiement d'avance."
            )
            avertissements.append(
                "Montants affichés au centime à titre indicatif : les bases et "
                "la cotisation portées sur la déclaration s'arrondissent à "
                "l'euro le plus proche (art. 1657 CGI)."
            )






            avertissements.append(
                "L'assiette rattache les loyers de l'année au bien "
                "ACTUELLEMENT occupé par chaque locataire : si un locataire "
                "a changé de bien en cours d'année (ou depuis), ses loyers "
                "passés suivent son bien actuel — vérifiez et corrigez "
                "manuellement l'assiette par local dans ce cas (éligibilité "
                "15 ans et seuil de 1 830 € compris)."
            )

        return {
            'id_societe':          id_societe,
            'annee':               annee,
            'regime_fiscal':       regime,
            'applicable':          True,
            'taux_pct':            TAUX_CRL_PCT,
            'lignes':              lignes,
            'biens_non_eligibles': non_eligibles,
            'biens_a_renseigner':  a_renseigner,
            'total_assiette':      total_assiette,
            'total_crl':           total_crl,
            'avertissements':      avertissements,
        }
