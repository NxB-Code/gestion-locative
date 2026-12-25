"""Documentation retirée de la version publique."""
import sqlite3

def _preparer_societe_ir(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal) "
        "VALUES ('soc2044', 'Nom Propre Reel', 'IR')"
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base,
             surface_m2, archive)
        VALUES ('bien2044', 'soc2044', '5 rue du Reel, 99100 Villefictive', 100000, 10000,
                45.0, 0)
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte,
             date_entree_bail, statut_locataire, loyer_hc_bail)
        VALUES ('loc2044', 'Martin Reel', 'bien2044', '2025-01-01', 'Actif', 100000)
        """
    )

    conn.execute(
        """
        INSERT OR IGNORE INTO flux_financiers
            (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
             total_appele, total_encaisse_reel, charges_appelees,
             statut_paiement, archive)
        VALUES ('FLX2044-01', '2026-01', 'loc2044', 100000, 110000, 132000,
                10000, 'Soldé', 0)
        """
    )
    depenses = [
        ('DEP-GES', '2026-02-01', 'Frais de gestion',        5000, 0),
        ('DEP-ASS', '2026-02-02', 'Assurance',               4000, 0),
        ('DEP-TAX', '2026-02-03', 'Taxe foncière',           9000, 0),
        ('DEP-INT', '2026-02-04', "Intérêts d'emprunt",      3000, 0),
        ('DEP-COP', '2026-02-05', 'Charges de copropriété',  8000, 0),
        ('DEP-BAN', '2026-02-06', 'Frais bancaires',         1000, 0),
        ('DEP-REC', '2026-02-07', 'Charges de copropriété', 15000, 1),
    ]
    for id_dep, d, cat, montant, recup in depenses:
        conn.execute(
            """
            INSERT OR IGNORE INTO depenses
                (id_depense, date_depense, categorie, libelle, montant,
                 id_societe, id_bien, recuperable, archive)
            VALUES (?, ?, ?, ?, ?, 'soc2044', 'bien2044', ?, 0)
            """,
            (id_dep, d, cat, cat, montant, recup),
        )
    conn.execute(
        """
        INSERT OR IGNORE INTO travaux
            (id_travaux, id_bien, date_debut, date_fin, description,
             montant_ttc, statut, deductible, date_paiement)
        VALUES ('TRV2044', 'bien2044', '2026-03-01', '2026-03-15',
                'Réfection peinture', 20000, 'Terminé', 1, '2026-03-15')
        """
    )
    conn.commit()
    conn.close()

def test_synthese_2044_cases_cerfa(db_test):
    from db.fiscal import get_synthese_2044

    _preparer_societe_ir(db_test)
    s = get_synthese_2044('soc2044', 2026)
    lignes = s['lignes']

    assert set(lignes.keys()) == {
        '211', '215', '221', '222', '223', '224', '225',
        '227', '229', '230', '240', '250', '261',
    }

    assert lignes['211']['montant'] == 120000
    assert lignes['215']['montant'] == 120000

    assert lignes['221']['montant'] == 5000
    assert lignes['222']['montant'] == 2000
    assert lignes['223']['montant'] == 4000
    assert lignes['224']['montant'] == 20000

    assert lignes['225']['montant'] == 0
    assert s['recuperables_payees']['montant'] == 15000
    assert lignes['227']['montant'] == 9000
    assert lignes['229']['montant'] == 8000

    assert lignes['230']['montant'] == 0

    assert lignes['240']['montant'] == 48000
    assert lignes['250']['montant'] == 3000

    assert lignes['261']['montant'] == 120000 - 48000 - 3000
    assert s['revenu_net'] == 69000

def test_synthese_2044_categories_non_mappees_exposees(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2044

    _preparer_societe_ir(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT OR IGNORE INTO depenses
               (id_depense, date_depense, categorie, libelle, montant,
                id_societe, id_bien, recuperable, archive)
           VALUES ('DEP-DG', '2026-02-08', 'Remboursement DG',
                   'Restitution dépôt de garantie', 60000, 'soc2044', 'bien2044', 0, 0)""",
    )
    conn.execute(
        """INSERT OR IGNORE INTO depenses
               (id_depense, date_depense, categorie, libelle, montant,
                id_societe, id_bien, recuperable, archive)
           VALUES ('DEP-AUTRE', '2026-02-09', 'Autre',
                   'Inclassable', 25000, 'soc2044', 'bien2044', 0, 0)""",
    )
    conn.commit()
    conn.close()

    s = get_synthese_2044('soc2044', 2026)

    non_mappees = {c['categorie']: c['montant'] for c in s['categories_non_mappees']}

    assert non_mappees == {'Autre': 25000}
    assert {c['categorie']: c['montant'] for c in s['depenses_non_deductibles']} == {
        'Remboursement DG': 60000, 'Frais bancaires': 1000}

def test_synthese_2072_reprend_toutes_les_charges_2044_parite(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2044, get_synthese_2072

    _preparer_societe_ir(db_test)
    s2044 = get_synthese_2044('soc2044', 2026)
    s2072 = get_synthese_2072('soc2044', 2026)

    lignes = s2072['lignes']

    assert lignes['1']['montant'] == 120000

    assert lignes['2']['montant'] == 48000
    assert lignes['2e']['montant'] == 0
    assert lignes['2f']['montant'] == 2000
    assert lignes['2g']['montant'] == 8000
    assert lignes['3']['montant'] == 3000
    assert lignes['4']['montant'] == 120000 - 48000 - 3000

    assert lignes['4']['montant'] == s2044['lignes']['261']['montant']

def test_v2_forfait_et_frais_reels_non_inverses(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_fiscale_v2

    _preparer_societe_ir(db_test)
    synthese = get_synthese_fiscale_v2(2026, 'soc2044')
    s = next(x for x in synthese['societes'] if x['id_societe'] == 'soc2044')
    lf = s['lignes_formulaire']

    assert lf['222'] == len(s['lignes']) * 2000
    assert lf['221'] == sum(l['frais_gestion'] for l in s['lignes'])

def _ajouter_associes(db_path, repartition):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    for id_assoc, nom, pct, num in repartition:
        conn.execute(
            """INSERT OR IGNORE INTO associes
                   (id_associe, id_societe, nom_complet, pourcentage, statut, numero_fiscal)
               VALUES (?, 'soc2044', ?, ?, 'Actif', ?)""",
            (id_assoc, nom, pct, num),
        )
    conn.commit()
    conn.close()

def _renseigner_params_bien_divergents(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """UPDATE biens
              SET taxe_fonciere = 500000,      -- 5 000 € (vs 90 € réels en dépenses)
                  assurance_annuelle = 300000,  -- 3 000 € (vs 40 € réels)
                  interet_emprunt = 700000,     -- 7 000 € (vs 30 € réels)
                  frais_gestion_pct = 15.0
            WHERE id_bien = 'bien2044'""",
    )
    conn.commit()
    conn.close()

def test_t2_identite_repartition_egale_resultat_affiche_benefice(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2072

    _preparer_societe_ir(db_test)
    _renseigner_params_bien_divergents(db_test)
    _ajouter_associes(db_test, [
        ('assoc_A', 'Associé A', 60.0, '1111111111111'),
        ('assoc_B', 'Associé B', 40.0, '2222222222222'),
    ])

    s2072 = get_synthese_2072('soc2044', 2026)
    resultat_affiche = s2072['lignes']['4']['montant']
    rep = s2072['repartition']

    somme_quotes_parts = sum(a['quote_part'] for a in rep['associes'])
    assert somme_quotes_parts == resultat_affiche, (
        f"Identité violée : somme quotes-parts={somme_quotes_parts} "
        f"!= résultat fiscal affiché={resultat_affiche}"
    )

    assert rep['resultat_fiscal'] == resultat_affiche

    assert s2072['resultat_fiscal'] == resultat_affiche

    assert rep['type_resultat'] == 'benefice'

def test_t2_identite_repartition_egale_resultat_affiche_deficit(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2072

    _preparer_societe_ir(db_test)

    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO depenses
               (id_depense, date_depense, categorie, libelle, montant,
                id_societe, id_bien, recuperable, archive)
           VALUES ('DEP-GROS-TF', '2026-02-10', 'Taxe foncière',
                   'Rappel taxe', 200000, 'soc2044', 'bien2044', 0, 0)""",
    )
    conn.commit()
    conn.close()
    _ajouter_associes(db_test, [
        ('assoc_C', 'Associé C', 50.0, '3333333333333'),
        ('assoc_D', 'Associé D', 50.0, '4444444444444'),
    ])

    s2072 = get_synthese_2072('soc2044', 2026)
    resultat_affiche = s2072['lignes']['4']['montant']
    rep = s2072['repartition']

    assert rep['type_resultat'] == 'deficit'
    assert resultat_affiche < 0
    somme_quotes_parts = sum(a['quote_part'] for a in rep['associes'])
    assert somme_quotes_parts == resultat_affiche, (
        f"Identité (déficit) violée : somme quotes-parts={somme_quotes_parts} "
        f"!= résultat fiscal affiché={resultat_affiche}"
    )

def test_t2_identite_via_route_et_attestation(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2072

    _preparer_societe_ir(db_test)
    _renseigner_params_bien_divergents(db_test)
    _ajouter_associes(db_test, [
        ('assoc_seul', 'Associé Unique', 100.0, '5555555555555'),
    ])

    s2072 = get_synthese_2072('soc2044', 2026)
    associe = s2072['repartition']['associes'][0]

    assert associe['quote_part'] == s2072['resultat_fiscal']

    resp = app_test.get('/fiscal/2072/soc2044/attestation/assoc_seul?annee=2026')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'ATTESTATION DE QUOTE-PART' in html
    assert 'répartition des parts incohérente' not in html
