"""Documentation retirée de la version publique."""
import sqlite3

def _creer_societe(conn, id_societe, regime_fiscal='IR', nom=None):
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal) "
        "VALUES (?, ?, ?)",
        (id_societe, nom or f"SCI {id_societe}", regime_fiscal),
    )

def _creer_bien_avec_locataire_et_flux(conn, id_bien, id_societe, id_locataire,
                                        annee, mois='01',
                                        total_appele=100000, total_encaisse=100000,
                                        charges_appelees=0):
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, archive)
           VALUES (?, ?, ?, 70000, 6000, 40.0, 0)""",
        (id_bien, id_societe, f"Adresse {id_bien}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail)
           VALUES (?, ?, ?, '2025-01-01', 'Actif', 70000)""",
        (id_locataire, f"Locataire {id_locataire}", id_bien),
    )
    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                total_appele, total_encaisse_reel, charges_appelees,
                statut_paiement, archive)
           VALUES (?, ?, ?, ?, ?, ?, 'Soldé', 0)""",
        (f"FLX-{id_locataire}", f"{annee}-{mois}", id_locataire,
         total_appele, total_encaisse, charges_appelees),
    )

def _ajouter_depense(conn, id_dep, id_societe, id_bien, date_dep, categorie,
                      montant, recuperable=0, archive=0):
    conn.execute(
        """INSERT OR IGNORE INTO depenses
               (id_depense, date_depense, categorie, libelle, montant,
                id_societe, id_bien, recuperable, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (id_dep, date_dep, categorie, categorie, montant,
         id_societe, id_bien, recuperable, archive),
    )

def _ajouter_associe(conn, id_associe, id_societe, nom, pct,
                      numero='1234567890123'):
    conn.execute(
        """INSERT OR IGNORE INTO associes
               (id_associe, id_societe, nom_complet, pourcentage, statut,
                numero_fiscal)
           VALUES (?, ?, ?, ?, 'Actif', ?)""",
        (id_associe, id_societe, nom, pct, numero),
    )

def test_copro_incluse_2072_au_centime_et_parite_2044(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2044, get_synthese_2072

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC2072A')
    _creer_bien_avec_locataire_et_flux(
        conn, 'BIEN2072A', 'SOC2072A', 'LOC2072A', 2026,
        total_appele=20000, total_encaisse=20000,
    )
    _ajouter_depense(conn, 'DEP-TAX-A', 'SOC2072A', 'BIEN2072A',
                      '2026-02-01', 'Taxe foncière', 100)
    _ajouter_depense(conn, 'DEP-ASS-A', 'SOC2072A', 'BIEN2072A',
                      '2026-02-02', 'Assurance', 100)
    _ajouter_depense(conn, 'DEP-GES-A', 'SOC2072A', 'BIEN2072A',
                      '2026-02-03', 'Frais de gestion', 100)
    _ajouter_depense(conn, 'DEP-INT-A', 'SOC2072A', 'BIEN2072A',
                      '2026-02-04', "Intérêts d'emprunt", 100)

    _ajouter_depense(conn, 'DEP-COP-NONRECUP-A', 'SOC2072A', 'BIEN2072A',
                      '2026-02-05', 'Charges de copropriété', 8034,
                      recuperable=0)

    _ajouter_depense(conn, 'DEP-COP-RECUP-A', 'SOC2072A', 'BIEN2072A',
                      '2026-02-05', 'Charges de copropriété', 3000,
                      recuperable=1)
    conn.commit()
    conn.close()

    s2044 = get_synthese_2044('SOC2072A', 2026)
    s2072 = get_synthese_2072('SOC2072A', 2026)
    lignes2072 = s2072['lignes']

    assert lignes2072['2f']['montant'] == 2000

    assert lignes2072['2g']['montant'] == 8034
    assert s2044['lignes']['229']['montant'] == 8034

    assert lignes2072['2e']['montant'] == 0
    assert s2072['recuperables_payees']['montant'] == 3000
    assert lignes2072['2']['montant'] == 100 + 100 + 100 + 0 + 2000 + 8034
    resultat_attendu = 20000 - lignes2072['2']['montant'] - 100
    assert lignes2072['4']['montant'] == resultat_attendu

    assert lignes2072['4']['montant'] == s2044['lignes']['261']['montant']

def test_calculer_repartition_resultat_fallback_synchronise_avec_2072(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2072, calculer_repartition_resultat

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC2072B')
    _creer_bien_avec_locataire_et_flux(
        conn, 'BIEN2072B', 'SOC2072B', 'LOC2072B', 2026,
        total_appele=150000, total_encaisse=150000, charges_appelees=10000,
    )
    _ajouter_depense(conn, 'DEP-TAX-B', 'SOC2072B', 'BIEN2072B',
                      '2026-02-01', 'Taxe foncière', 7000)
    _ajouter_depense(conn, 'DEP-ASS-B', 'SOC2072B', 'BIEN2072B',
                      '2026-02-02', 'Assurance', 3000)
    _ajouter_depense(conn, 'DEP-GES-B', 'SOC2072B', 'BIEN2072B',
                      '2026-02-03', 'Frais de gestion', 4000)
    _ajouter_depense(conn, 'DEP-TRV-B', 'SOC2072B', 'BIEN2072B',
                      '2026-02-04', 'Travaux / Entretien', 6000)
    _ajouter_depense(conn, 'DEP-INT-B', 'SOC2072B', 'BIEN2072B',
                      '2026-02-05', "Intérêts d'emprunt", 2000)
    _ajouter_depense(conn, 'DEP-COP-B', 'SOC2072B', 'BIEN2072B',
                      '2026-02-06', 'Charges de copropriété', 12000)
    _ajouter_associe(conn, 'ASSOC-B1', 'SOC2072B', 'Associé Un', 60.0,
                      '1111111111111')
    _ajouter_associe(conn, 'ASSOC-B2', 'SOC2072B', 'Associé Deux', 40.0,
                      '2222222222222')
    conn.commit()
    conn.close()

    s2072 = get_synthese_2072('SOC2072B', 2026)
    rep_fallback = calculer_repartition_resultat('SOC2072B', 2026)

    assert rep_fallback['resultat_fiscal'] == s2072['resultat_fiscal']
    assert rep_fallback['resultat_fiscal'] == s2072['lignes']['4']['montant']

    quotes_2072 = {a['id_associe']: a['quote_part']
                   for a in s2072['repartition']['associes']}
    quotes_fallback = {a['id_associe']: a['quote_part']
                       for a in rep_fallback['associes']}
    assert quotes_fallback == quotes_2072

    assert sum(quotes_2072.values()) == s2072['lignes']['4']['montant']

def test_calculer_repartition_resultat_fallback_synchronise_avec_2072_reintegration_non_nulle(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import (get_synthese_2072, calculer_repartition_resultat,
                           enregistrer_reintegration_copro)

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC2072G')
    _creer_bien_avec_locataire_et_flux(
        conn, 'BIEN2072G', 'SOC2072G', 'LOC2072G', 2026,
        total_appele=150000, total_encaisse=150000, charges_appelees=10000,
    )
    _ajouter_depense(conn, 'DEP-TAX-G', 'SOC2072G', 'BIEN2072G',
                      '2026-02-01', 'Taxe foncière', 7000)
    _ajouter_depense(conn, 'DEP-COP-G', 'SOC2072G', 'BIEN2072G',
                      '2026-02-06', 'Charges de copropriété', 12000)
    _ajouter_associe(conn, 'ASSOC-G1', 'SOC2072G', 'Associé Un', 60.0,
                      '1111111111111')
    _ajouter_associe(conn, 'ASSOC-G2', 'SOC2072G', 'Associé Deux', 40.0,
                      '2222222222222')
    conn.commit()
    conn.close()

    enregistrer_reintegration_copro('SOC2072G', 2026, 4500, notes='test synchro')

    s2072 = get_synthese_2072('SOC2072G', 2026)
    rep_fallback = calculer_repartition_resultat('SOC2072G', 2026)

    assert s2072['lignes']['2h']['montant'] == 4500
    assert rep_fallback['resultat_fiscal'] == s2072['resultat_fiscal']
    assert rep_fallback['resultat_fiscal'] == s2072['lignes']['4']['montant']

    quotes_2072 = {a['id_associe']: a['quote_part']
                   for a in s2072['repartition']['associes']}
    quotes_fallback = {a['id_associe']: a['quote_part']
                       for a in rep_fallback['associes']}
    assert quotes_fallback == quotes_2072

    assert sum(quotes_2072.values()) == s2072['lignes']['4']['montant']

def test_forfait_20_par_local_exact_plusieurs_locaux(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2044, get_synthese_2072

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC2072C')
    for i in range(1, 4):
        _creer_bien_avec_locataire_et_flux(
            conn, f'BIEN2072C-{i}', 'SOC2072C', f'LOC2072C-{i}', 2026,
            total_appele=50000, total_encaisse=50000,
        )
    conn.commit()
    conn.close()

    s2044 = get_synthese_2044('SOC2072C', 2026)
    s2072 = get_synthese_2072('SOC2072C', 2026)

    assert s2044['nb_locaux'] == 3
    assert s2044['lignes']['222']['montant'] == 6000
    assert s2072['lignes']['2f']['montant'] == 6000

def test_depense_copro_archivee_exclue_2072(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2044, get_synthese_2072

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC2072D')
    _creer_bien_avec_locataire_et_flux(
        conn, 'BIEN2072D', 'SOC2072D', 'LOC2072D', 2026,
        total_appele=50000, total_encaisse=50000,
    )
    _ajouter_depense(conn, 'DEP-COP-ACTIVE-D', 'SOC2072D', 'BIEN2072D',
                      '2026-03-01', 'Charges de copropriété', 3000,
                      archive=0)
    _ajouter_depense(conn, 'DEP-COP-ARCHIVEE-D', 'SOC2072D', 'BIEN2072D',
                      '2026-03-02', 'Charges de copropriété', 5000,
                      archive=1)
    conn.commit()
    conn.close()

    s2044 = get_synthese_2044('SOC2072D', 2026)
    s2072 = get_synthese_2072('SOC2072D', 2026)

    assert s2044['lignes']['229']['montant'] == 3000
    assert s2072['lignes']['2g']['montant'] == 3000

def test_2072_indisponible_pour_societe_is_2044_reste_calculable(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2044, get_synthese_2072

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC2072E', regime_fiscal='IS')
    _creer_bien_avec_locataire_et_flux(
        conn, 'BIEN2072E', 'SOC2072E', 'LOC2072E', 2026,
        total_appele=50000, total_encaisse=50000,
    )
    _ajouter_depense(conn, 'DEP-COP-E', 'SOC2072E', 'BIEN2072E',
                      '2026-03-01', 'Charges de copropriété', 4500)
    conn.commit()
    conn.close()

    assert get_synthese_2072('SOC2072E', 2026) is None
    s2044 = get_synthese_2044('SOC2072E', 2026)
    assert s2044['lignes']['229']['montant'] == 4500

def test_get_synthese_2044_independante_de_2072_pas_de_double_comptage(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2044, get_synthese_2072

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC2072F')
    _creer_bien_avec_locataire_et_flux(
        conn, 'BIEN2072F', 'SOC2072F', 'LOC2072F', 2026,
        total_appele=50000, total_encaisse=50000,
    )
    _ajouter_depense(conn, 'DEP-COP-F', 'SOC2072F', 'BIEN2072F',
                      '2026-03-01', 'Charges de copropriété', 6789)
    conn.commit()
    conn.close()

    s2044_avant = get_synthese_2044('SOC2072F', 2026)
    get_synthese_2072('SOC2072F', 2026)
    s2044_apres = get_synthese_2044('SOC2072F', 2026)

    assert s2044_avant['lignes']['229']['montant'] == 6789
    assert s2044_apres['lignes']['229']['montant'] == 6789
    assert s2044_avant['lignes']['240']['montant'] == s2044_apres['lignes']['240']['montant']
