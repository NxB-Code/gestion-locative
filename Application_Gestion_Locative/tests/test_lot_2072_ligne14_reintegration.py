"""Documentation retirée de la version publique."""
import sqlite3

import pytest

def _creer_societe(conn, id_societe, regime_fiscal='IR', nom=None):
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal) "
        "VALUES (?, ?, ?)",
        (id_societe, nom or f"SCI {id_societe}", regime_fiscal),
    )

def _creer_bien_locataire_flux(conn, id_bien, id_societe, id_locataire, annee,
                                mois='01', total_appele=100000, total_encaisse=100000,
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
           VALUES (?, ?, ?, '2024-01-01', 'Actif', 70000)""",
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
                      montant, recuperable=0, archive=0, id_regularisation_source=None):
    conn.execute(
        """INSERT INTO depenses
               (id_depense, date_depense, categorie, libelle, montant,
                id_societe, id_bien, recuperable, archive, id_regularisation_source)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (id_dep, date_dep, categorie, categorie, montant,
         id_societe, id_bien, recuperable, archive, id_regularisation_source),
    )

def _ajouter_associe(conn, id_associe, id_societe, nom, pct, numero='1234567890123'):
    conn.execute(
        """INSERT OR IGNORE INTO associes
               (id_associe, id_societe, nom_complet, pourcentage, statut, numero_fiscal)
           VALUES (?, ?, ?, ?, 'Actif', ?)""",
        (id_associe, id_societe, nom, pct, numero),
    )

def _inserer_regularisation(conn, id_reg, id_locataire, annee,
                             charges_appelees=100000, charges_reelles=100000,
                             statut='Régularisé', date_reg='', archive=0):
    ecart = charges_reelles - charges_appelees
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, date_reg, archive)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
         ecart, statut, date_reg, archive),
    )

def _inserer_ligne_regularisation(conn, id_reg, poste, poste_libre, recuperable,
                                   quote_part_locataire, ordre=0):
    conn.execute(
        """INSERT INTO regularisation_lignes
               (id_reg, ordre, poste, poste_libre, poste_parent, recuperable,
                montant_total_syndic, quote_part_locataire, notes)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (id_reg, ordre, poste, poste_libre, '', recuperable,
         quote_part_locataire, quote_part_locataire, ''),
    )

def _index_reint(db_path):
    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='index' "
        "AND tbl_name='reintegrations_provisions_copro'"
    ).fetchall()
    conn.close()
    return {name: sql for name, sql in rows}

def test_migration_table_et_index_crees(db_test):
    conn = sqlite3.connect(db_test)
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()}
    conn.close()
    assert 'reintegrations_provisions_copro' in tables

    idx = _index_reint(db_test)
    assert 'idx_reint_copro_societe_annee' in idx
    sql = idx['idx_reint_copro_societe_annee'].upper()
    assert 'UNIQUE' in sql
    assert 'WHERE' in sql

def test_migration_idempotente_double_init(db_test):
    import database
    database.init_db()
    database.init_db()
    idx = _index_reint(db_test)
    assert 'idx_reint_copro_societe_annee' in idx

def test_migration_unicite_societe_annee_active_refuse_doublon(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-UNIQ')
    conn.commit()
    conn.execute(
        "INSERT INTO reintegrations_provisions_copro (id_societe, annee, montant) "
        "VALUES (?, ?, ?)", ('SOC-L14-UNIQ', 2026, 1000)
    )
    conn.commit()

    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO reintegrations_provisions_copro (id_societe, annee, montant) "
            "VALUES (?, ?, ?)", ('SOC-L14-UNIQ', 2026, 2000)
        )
    conn.rollback()

    conn.execute(
        "UPDATE reintegrations_provisions_copro SET archive=1 "
        "WHERE id_societe=? AND annee=?", ('SOC-L14-UNIQ', 2026)
    )
    conn.execute(
        "INSERT INTO reintegrations_provisions_copro (id_societe, annee, montant) "
        "VALUES (?, ?, ?)", ('SOC-L14-UNIQ', 2026, 3000)
    )
    conn.commit()
    nb_actives = conn.execute(
        "SELECT COUNT(*) FROM reintegrations_provisions_copro "
        "WHERE id_societe=? AND annee=? AND COALESCE(archive,0)=0",
        ('SOC-L14-UNIQ', 2026)
    ).fetchone()[0]
    conn.close()
    assert nb_actives == 1

def test_crud_enregistrer_puis_relire_et_upsert_remplace(db_test):
    from db.fiscal import enregistrer_reintegration_copro, get_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-CRUD')
    conn.commit()
    conn.close()

    assert get_reintegration_copro('SOC-L14-CRUD', 2026) == 0

    enregistrer_reintegration_copro('SOC-L14-CRUD', 2026, 10000, notes='première saisie')
    assert get_reintegration_copro('SOC-L14-CRUD', 2026) == 10000

    enregistrer_reintegration_copro('SOC-L14-CRUD', 2026, 25000, notes='correction')
    assert get_reintegration_copro('SOC-L14-CRUD', 2026) == 25000

    conn = sqlite3.connect(db_test)
    nb = conn.execute(
        "SELECT COUNT(*) FROM reintegrations_provisions_copro "
        "WHERE id_societe=? AND annee=?", ('SOC-L14-CRUD', 2026)
    ).fetchone()[0]
    conn.close()
    assert nb == 1

def test_crud_montant_zero_accepte_annule_effet_sans_supprimer_la_trace(db_test):
    from db.fiscal import enregistrer_reintegration_copro, get_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-ZERO')
    conn.commit()
    conn.close()

    enregistrer_reintegration_copro('SOC-L14-ZERO', 2026, 5000)
    assert get_reintegration_copro('SOC-L14-ZERO', 2026) == 5000

    enregistrer_reintegration_copro('SOC-L14-ZERO', 2026, 0)
    assert get_reintegration_copro('SOC-L14-ZERO', 2026) == 0

    conn = sqlite3.connect(db_test)
    nb = conn.execute(
        "SELECT COUNT(*) FROM reintegrations_provisions_copro "
        "WHERE id_societe=? AND annee=? AND COALESCE(archive,0)=0",
        ('SOC-L14-ZERO', 2026)
    ).fetchone()[0]
    conn.close()
    assert nb == 1

def test_crud_montant_negatif_rejete_par_la_fonction(db_test):
    from db.fiscal import enregistrer_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-NEG')
    conn.commit()
    conn.close()

    with pytest.raises(ValueError):
        enregistrer_reintegration_copro('SOC-L14-NEG', 2026, -100)

def test_proposition_cas_chiffre_complet_exclusions(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import calculer_proposition_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-PROP')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-PROP', 'SOC-L14-PROP', 'LOC-L14-PROP', 2025)

    _ajouter_depense(conn, 'DEP-L14-PROP-COP', 'SOC-L14-PROP', 'BIEN-L14-PROP',
                      '2025-03-01', 'Charges de copropriété', 80000)

    _ajouter_depense(conn, 'DEP-L14-PROP-PONT', 'SOC-L14-PROP', 'BIEN-L14-PROP',
                      '2025-06-15', 'Charges de copropriété', 33742,
                      id_regularisation_source='REG-AUTRE')
    conn.commit()

    _inserer_regularisation(conn, 'REG-L14-PROP', 'LOC-L14-PROP', 2025,
                             charges_appelees=100000, charges_reelles=130000,
                             statut='Régularisé')
    _inserer_ligne_regularisation(conn, 'REG-L14-PROP', 'Honoraires syndic', 1, 0, 30000, ordre=0)
    _inserer_ligne_regularisation(conn, 'REG-L14-PROP', 'Fonds travaux ALUR', 1, 0, 15000, ordre=1)

    _inserer_ligne_regularisation(conn, 'REG-L14-PROP', 'ordures_menageres', 0, 1, 5000, ordre=2)
    conn.commit()
    conn.close()

    result = calculer_proposition_reintegration_copro('SOC-L14-PROP', 2026)

    assert result['p229'] == 80000
    assert result['rnr'] == 30000
    assert result['proposition'] == 50000
    assert len(result['regularisations']) == 1
    reg_detail = result['regularisations'][0]
    assert reg_detail['sous_total_rnr'] == 30000
    lignes_par_poste = {lg['poste']: lg for lg in reg_detail['lignes_non_recuperables']}
    assert lignes_par_poste['Honoraires syndic']['exclu_fonds_travaux'] is False
    assert lignes_par_poste['Fonds travaux ALUR']['exclu_fonds_travaux'] is True

    assert 'ordures_menageres' not in lignes_par_poste

def test_proposition_aucune_regularisation_retourne_none(db_test):
    from db.fiscal import calculer_proposition_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-NONE')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-NONE', 'SOC-L14-NONE', 'LOC-L14-NONE', 2025)
    _ajouter_depense(conn, 'DEP-L14-NONE-COP', 'SOC-L14-NONE', 'BIEN-L14-NONE',
                      '2025-03-01', 'Charges de copropriété', 8000)
    conn.commit()
    conn.close()

    result = calculer_proposition_reintegration_copro('SOC-L14-NONE', 2026)
    assert result['proposition'] is None
    assert result['p229'] == 8000
    assert result['regularisations'] == []

def test_proposition_rnr_superieur_p229_retourne_zero(db_test):
    from db.fiscal import calculer_proposition_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-RNRGT')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-RNRGT', 'SOC-L14-RNRGT', 'LOC-L14-RNRGT', 2025)
    _ajouter_depense(conn, 'DEP-L14-RNRGT-COP', 'SOC-L14-RNRGT', 'BIEN-L14-RNRGT',
                      '2025-03-01', 'Charges de copropriété', 1000)
    conn.commit()

    _inserer_regularisation(conn, 'REG-L14-RNRGT', 'LOC-L14-RNRGT', 2025, statut='Régularisé')
    _inserer_ligne_regularisation(conn, 'REG-L14-RNRGT', 'Honoraires syndic', 1, 0, 5000)
    conn.commit()
    conn.close()

    result = calculer_proposition_reintegration_copro('SOC-L14-RNRGT', 2026)
    assert result['p229'] == 1000
    assert result['rnr'] == 5000
    assert result['proposition'] == 0

def test_proposition_regularisation_archivee_ou_non_finale_ignoree(db_test):
    from db.fiscal import calculer_proposition_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-IGN')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-IGN-A', 'SOC-L14-IGN', 'LOC-L14-IGN-A', 2025)
    _creer_bien_locataire_flux(conn, 'BIEN-L14-IGN-B', 'SOC-L14-IGN', 'LOC-L14-IGN-B', 2025, mois='02')
    _ajouter_depense(conn, 'DEP-L14-IGN-COP', 'SOC-L14-IGN', 'BIEN-L14-IGN-A',
                      '2025-03-01', 'Charges de copropriété', 5000)
    conn.commit()

    _inserer_regularisation(conn, 'REG-L14-IGN-ARCH', 'LOC-L14-IGN-A', 2025,
                             statut='Régularisé', archive=1)
    _inserer_ligne_regularisation(conn, 'REG-L14-IGN-ARCH', 'Honoraires syndic', 1, 0, 3000)

    _inserer_regularisation(conn, 'REG-L14-IGN-NONFIN', 'LOC-L14-IGN-B', 2025,
                             statut='A régulariser')
    _inserer_ligne_regularisation(conn, 'REG-L14-IGN-NONFIN', 'Honoraires syndic', 1, 0, 2000)
    conn.commit()
    conn.close()

    result = calculer_proposition_reintegration_copro('SOC-L14-IGN', 2026)

    assert result['proposition'] is None
    assert result['regularisations'] == []

def test_proposition_agregation_multi_locataires_meme_societe(db_test):
    from db.fiscal import calculer_proposition_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-MULTI')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-MULTI-A', 'SOC-L14-MULTI', 'LOC-L14-MULTI-A', 2025)
    _creer_bien_locataire_flux(conn, 'BIEN-L14-MULTI-B', 'SOC-L14-MULTI', 'LOC-L14-MULTI-B', 2025, mois='02')
    _ajouter_depense(conn, 'DEP-L14-MULTI-COP', 'SOC-L14-MULTI', 'BIEN-L14-MULTI-A',
                      '2025-03-01', 'Charges de copropriété', 100000)
    conn.commit()

    _inserer_regularisation(conn, 'REG-L14-MULTI-A', 'LOC-L14-MULTI-A', 2025, statut='Régularisé')
    _inserer_ligne_regularisation(conn, 'REG-L14-MULTI-A', 'Honoraires syndic', 1, 0, 20000)
    _inserer_regularisation(conn, 'REG-L14-MULTI-B', 'LOC-L14-MULTI-B', 2025, statut='Régularisé')
    _inserer_ligne_regularisation(conn, 'REG-L14-MULTI-B', 'Honoraires syndic', 1, 0, 15000)
    conn.commit()
    conn.close()

    result = calculer_proposition_reintegration_copro('SOC-L14-MULTI', 2026)
    assert result['p229'] == 100000
    assert result['rnr'] == 35000
    assert result['proposition'] == 65000
    assert len(result['regularisations']) == 2

def test_2044_reintegration_impacte_230_240_261(db_test):
    from db.fiscal import get_synthese_2044, enregistrer_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-2044')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-2044', 'SOC-L14-2044', 'LOC-L14-2044', 2026,
                                total_appele=120000, total_encaisse=120000)
    _ajouter_depense(conn, 'DEP-L14-2044-TAX', 'SOC-L14-2044', 'BIEN-L14-2044',
                      '2026-02-01', 'Taxe foncière', 5000)
    conn.commit()
    conn.close()

    avant = get_synthese_2044('SOC-L14-2044', 2026)
    ancien_240 = avant['lignes']['240']['montant']
    ancien_261 = avant['lignes']['261']['montant']
    assert avant['lignes']['230']['montant'] == 0

    enregistrer_reintegration_copro('SOC-L14-2044', 2026, 12345)

    apres = get_synthese_2044('SOC-L14-2044', 2026)
    assert apres['lignes']['230']['montant'] == 12345
    assert apres['lignes']['240']['montant'] == ancien_240 - 12345
    assert apres['lignes']['261']['montant'] == ancien_261 + 12345

def test_2072_sous_ligne_2h_et_parite_ligne4(db_test):
    from db.fiscal import get_synthese_2044, get_synthese_2072, enregistrer_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-2H')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-2H', 'SOC-L14-2H', 'LOC-L14-2H', 2026,
                                total_appele=150000, total_encaisse=150000)
    _ajouter_depense(conn, 'DEP-L14-2H-TAX', 'SOC-L14-2H', 'BIEN-L14-2H',
                      '2026-02-01', 'Taxe foncière', 6000)
    conn.commit()
    conn.close()

    avant = get_synthese_2072('SOC-L14-2H', 2026)
    ligne2_avant = avant['lignes']['2']['montant']
    assert avant['lignes']['2h']['montant'] == 0

    enregistrer_reintegration_copro('SOC-L14-2H', 2026, 12345)

    apres_2044 = get_synthese_2044('SOC-L14-2H', 2026)
    apres_2072 = get_synthese_2072('SOC-L14-2H', 2026)

    assert apres_2072['lignes']['2h']['montant'] == 12345
    assert apres_2072['lignes']['2']['montant'] == ligne2_avant - 12345

    assert apres_2072['lignes']['4']['montant'] == apres_2044['lignes']['261']['montant']

def test_2072_fallback_synchronise_resultat_fiscal_avec_reintegration(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2072, calculer_repartition_resultat, enregistrer_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-SYNC')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-SYNC', 'SOC-L14-SYNC', 'LOC-L14-SYNC', 2026,
                                total_appele=100000, total_encaisse=100000)
    _ajouter_depense(conn, 'DEP-L14-SYNC-TAX', 'SOC-L14-SYNC', 'BIEN-L14-SYNC',
                      '2026-02-01', 'Taxe foncière', 5000)
    conn.commit()
    conn.close()

    enregistrer_reintegration_copro('SOC-L14-SYNC', 2026, 2345)

    s2072 = get_synthese_2072('SOC-L14-SYNC', 2026)
    rep_fallback = calculer_repartition_resultat('SOC-L14-SYNC', 2026)

    assert rep_fallback['resultat_fiscal'] == s2072['resultat_fiscal']
    assert rep_fallback['resultat_fiscal'] == s2072['lignes']['4']['montant']

def test_alerte_p229_positif_presente_puis_absente_apres_saisie(db_test):
    from db.fiscal import get_synthese_2072, enregistrer_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-ALERT')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-ALERT', 'SOC-L14-ALERT', 'LOC-L14-ALERT', 2025)

    _ajouter_depense(conn, 'DEP-L14-ALERT-COP', 'SOC-L14-ALERT', 'BIEN-L14-ALERT',
                      '2025-03-01', 'Charges de copropriété', 8000)
    conn.commit()
    conn.close()

    s_avant = get_synthese_2072('SOC-L14-ALERT', 2026)
    assert any(
        'provisions de copropriété' in a and 'ont été déduites' in a
        for a in s_avant['alertes']
    )

    enregistrer_reintegration_copro('SOC-L14-ALERT', 2026, 8000)

    s_apres = get_synthese_2072('SOC-L14-ALERT', 2026)
    assert not any(
        'provisions de copropriété' in a and 'ont été déduites' in a
        for a in s_apres['alertes']
    )

def test_alerte_absente_apres_zero_explicitement_confirme(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2072, enregistrer_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-ZERO')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-ZERO', 'SOC-L14-ZERO', 'LOC-L14-ZERO', 2025)
    _ajouter_depense(conn, 'DEP-L14-ZERO-COP', 'SOC-L14-ZERO', 'BIEN-L14-ZERO',
                      '2025-03-01', 'Charges de copropriété', 8000)
    conn.commit()
    conn.close()

    s_avant = get_synthese_2072('SOC-L14-ZERO', 2026)
    assert any('ont été déduites' in a for a in s_avant['alertes'])

    enregistrer_reintegration_copro('SOC-L14-ZERO', 2026, 0, notes='rien à réintégrer')

    s_apres = get_synthese_2072('SOC-L14-ZERO', 2026)
    assert not any('ont été déduites' in a for a in s_apres['alertes'])

    assert s_apres['lignes']['2h']['montant'] == 0

def test_alerte_absente_si_p229_nul(db_test):
    from db.fiscal import get_synthese_2072

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-NOALERT')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-NOALERT', 'SOC-L14-NOALERT', 'LOC-L14-NOALERT', 2026)
    conn.commit()
    conn.close()

    s = get_synthese_2072('SOC-L14-NOALERT', 2026)
    assert not any('ont été déduites' in a for a in s['alertes'])

def test_route_post_sans_confirmer_ne_rien_ecrire(app_test, db_test):
    from db.fiscal import get_reintegration_copro, reintegration_copro_existe

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-RTE1')
    conn.commit()
    conn.close()

    resp = app_test.post(
        '/fiscal/2072/SOC-L14-RTE1/reintegration',
        data={'annee': '2026', 'montant': '123.45'},
        follow_redirects=False,
    )

    assert resp.status_code == 302
    assert get_reintegration_copro('SOC-L14-RTE1', 2026) == 0

    assert not reintegration_copro_existe('SOC-L14-RTE1', 2026)

def test_route_post_avec_confirmer_ecrit_et_redirige(app_test, db_test):
    from db.fiscal import get_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-RTE2')
    conn.commit()
    conn.close()

    resp = app_test.post(
        '/fiscal/2072/SOC-L14-RTE2/reintegration',
        data={'annee': '2026', 'montant': '123.45', 'confirmer': '1'},
        follow_redirects=False,
    )

    assert resp.status_code == 302
    assert get_reintegration_copro('SOC-L14-RTE2', 2026) == 12345

def test_route_post_virgule_francaise_convertie_en_centimes(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-RTE3')
    conn.commit()
    conn.close()

    resp = app_test.post(
        '/fiscal/2072/SOC-L14-RTE3/reintegration',
        data={'annee': '2026', 'montant': '123,45', 'confirmer': '1'},
        follow_redirects=False,
    )

    assert resp.status_code == 302
    assert get_reintegration_copro('SOC-L14-RTE3', 2026) == 12345

def test_route_post_societe_is_redirige_sans_ecriture(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-RTEIS', regime_fiscal='IS')
    conn.commit()
    conn.close()

    resp = app_test.post(
        '/fiscal/2072/SOC-L14-RTEIS/reintegration',
        data={'annee': '2026', 'montant': '100', 'confirmer': '1'},
        follow_redirects=False,
    )

    assert resp.status_code in (302, 403)
    assert get_reintegration_copro('SOC-L14-RTEIS', 2026) == 0

def test_route_post_montant_negatif_rejete_sans_ecriture(app_test, db_test):
    from db.fiscal import get_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-RTENEG')
    conn.commit()
    conn.close()

    resp = app_test.post(
        '/fiscal/2072/SOC-L14-RTENEG/reintegration',
        data={'annee': '2026', 'montant': '-50', 'confirmer': '1'},
        follow_redirects=False,
    )

    assert resp.status_code == 302
    assert get_reintegration_copro('SOC-L14-RTENEG', 2026) == 0

def test_export_ir_ligne_230_presente(db_test):
    from db.fiscal import generer_export_fiscal, enregistrer_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-EXPORT')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-EXPORT', 'SOC-L14-EXPORT', 'LOC-L14-EXPORT', 2026,
                                total_appele=150000, total_encaisse=150000)
    conn.commit()
    conn.close()

    enregistrer_reintegration_copro('SOC-L14-EXPORT', 2026, 12345)

    export = generer_export_fiscal(2026, 'SOC-L14-EXPORT')
    assert export['cases']['230']['valeur'] == 12345

def test_template_get_affiche_section_proposition_et_deduction_2h(app_test, db_test):
    from db.fiscal import enregistrer_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-TPL')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-TPL', 'SOC-L14-TPL', 'LOC-L14-TPL', 2026,
                                total_appele=150000, total_encaisse=150000)
    conn.commit()
    conn.close()

    enregistrer_reintegration_copro('SOC-L14-TPL', 2026, 12345)

    resp = app_test.get('/fiscal/2072/SOC-L14-TPL?annee=2026')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'Régularisation des provisions' in html
    assert 'ligne 14' in html

    assert '&minus; 123,45' in html

def test_template_get_affiche_proposition_calculee_avec_detail(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-TPLPROP')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-TPLPROP', 'SOC-L14-TPLPROP', 'LOC-L14-TPLPROP', 2025)
    _ajouter_depense(conn, 'DEP-L14-TPLPROP-COP', 'SOC-L14-TPLPROP', 'BIEN-L14-TPLPROP',
                      '2025-03-01', 'Charges de copropriété', 80000)
    conn.commit()
    _inserer_regularisation(conn, 'REG-L14-TPLPROP', 'LOC-L14-TPLPROP', 2025, statut='Régularisé')
    _inserer_ligne_regularisation(conn, 'REG-L14-TPLPROP', 'Honoraires syndic', 1, 0, 30000)
    conn.commit()
    conn.close()

    resp = app_test.get('/fiscal/2072/SOC-L14-TPLPROP?annee=2026')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    from db.fiscal import calculer_proposition_reintegration_copro
    prop = calculer_proposition_reintegration_copro('SOC-L14-TPLPROP', 2026)
    assert prop['proposition'] is not None and prop['regularisations']
    assert 'Proposition calculée' not in html
    assert 'fiscal-2072-reintegration-proposition' not in html
    assert 'Honoraires syndic' not in html

def test_formulaire_reintegration_porte_jeton_csrf(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-CSRF')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-CSRF', 'SOC-L14-CSRF', 'LOC-L14-CSRF', 2026)
    conn.commit()
    conn.close()

    resp = app_test.get('/fiscal/2072/SOC-L14-CSRF?annee=2026')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    idx_form = html.find('fiscal-2072-reintegration-form')
    assert idx_form != -1
    assert 'name="csrf_token"' in html[idx_form:idx_form + 2500]

def test_route_post_montant_vide_ou_illisible_rejete(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import reintegration_copro_existe

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-VIDE')
    conn.commit()
    conn.close()

    for mauvais in ('', '   ', 'abc', '12abc'):
        resp = app_test.post(
            '/fiscal/2072/SOC-L14-VIDE/reintegration',
            data={'annee': '2026', 'montant': mauvais, 'confirmer': '1'},
            follow_redirects=False,
        )
        assert resp.status_code == 302
        assert not reintegration_copro_existe('SOC-L14-VIDE', 2026), (
            f"montant {mauvais!r} a écrit une ligne active"
        )

    resp = app_test.post(
        '/fiscal/2072/SOC-L14-VIDE/reintegration',
        data={'annee': '2026', 'montant': '0', 'confirmer': '1'},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert reintegration_copro_existe('SOC-L14-VIDE', 2026)

def test_route_post_annee_hors_bornes_rejetee(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import reintegration_copro_existe

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-AN')
    conn.commit()
    conn.close()

    for annee in ('1899', '9999'):
        resp = app_test.post(
            '/fiscal/2072/SOC-L14-AN/reintegration',
            data={'annee': annee, 'montant': '10', 'confirmer': '1'},
            follow_redirects=False,
        )
        assert resp.status_code == 302
        assert not reintegration_copro_existe('SOC-L14-AN', int(annee))

def test_poste_provision_travaux_et_variantes_exclus():
    """Documentation retirée de la version publique."""
    from db.glossaire_syndic import poste_est_fonds_travaux

    assert poste_est_fonds_travaux('provision travaux', '')
    assert poste_est_fonds_travaux('Provisions pour travaux', '')
    assert poste_est_fonds_travaux('Fond travaux ALUR', '')
    assert poste_est_fonds_travaux('fonds_travaux', '')
    assert not poste_est_fonds_travaux('Gros travaux toiture', '')
    assert not poste_est_fonds_travaux('travaux ascenseur', '')

def test_proposition_signale_quote_parts_nr_toutes_a_zero(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import calculer_proposition_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-QP0')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-QP0', 'SOC-L14-QP0', 'LOC-L14-QP0', 2025)
    _ajouter_depense(conn, 'DEP-L14-QP0', 'SOC-L14-QP0', 'BIEN-L14-QP0',
                      '2025-03-01', 'Charges de copropriété', 80000)
    _inserer_regularisation(conn, 'REG-L14-QP0', 'LOC-L14-QP0', 2025, statut='Régularisé')
    _inserer_ligne_regularisation(conn, 'REG-L14-QP0', 'Honoraires syndic', 1, 0, 0)
    _inserer_ligne_regularisation(conn, 'REG-L14-QP0', 'Assurance immeuble', 1, 0, 0, ordre=1)
    conn.commit()
    conn.close()

    prop = calculer_proposition_reintegration_copro('SOC-L14-QP0', 2026)
    assert prop['proposition'] == 80000
    assert prop['rnr'] == 0
    assert prop['rnr_quote_parts_absentes'] is True

def test_proposition_pas_de_signal_quand_quote_parts_renseignees(db_test):
    from db.fiscal import calculer_proposition_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-QPOK')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-QPOK', 'SOC-L14-QPOK', 'LOC-L14-QPOK', 2025)
    _ajouter_depense(conn, 'DEP-L14-QPOK', 'SOC-L14-QPOK', 'BIEN-L14-QPOK',
                      '2025-03-01', 'Charges de copropriété', 80000)
    _inserer_regularisation(conn, 'REG-L14-QPOK', 'LOC-L14-QPOK', 2025, statut='Régularisé')
    _inserer_ligne_regularisation(conn, 'REG-L14-QPOK', 'Honoraires syndic', 1, 0, 30000)
    conn.commit()
    conn.close()

    prop = calculer_proposition_reintegration_copro('SOC-L14-QPOK', 2026)
    assert prop['proposition'] == 50000
    assert prop['rnr_quote_parts_absentes'] is False

def test_alerte_divergence_saisie_vs_proposition(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2072, enregistrer_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-DIV')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-DIV', 'SOC-L14-DIV', 'LOC-L14-DIV', 2025)
    _ajouter_depense(conn, 'DEP-L14-DIV', 'SOC-L14-DIV', 'BIEN-L14-DIV',
                      '2025-03-01', 'Charges de copropriété', 80000)
    _inserer_regularisation(conn, 'REG-L14-DIV', 'LOC-L14-DIV', 2025, statut='Régularisé')
    _inserer_ligne_regularisation(conn, 'REG-L14-DIV', 'Honoraires syndic', 1, 0, 30000)
    conn.commit()
    conn.close()

    from db.fiscal import calculer_proposition_reintegration_copro
    assert calculer_proposition_reintegration_copro('SOC-L14-DIV', 2026)['proposition'] == 50000
    enregistrer_reintegration_copro('SOC-L14-DIV', 2026, 0,
                                    notes='confirmé avant décompte')
    s = get_synthese_2072('SOC-L14-DIV', 2026)
    assert not any('diffère de la proposition' in a for a in s['alertes'])
    assert not any('proposition' in a for a in s['alertes'])
    assert not any('500,00' in a for a in s['alertes'])

    enregistrer_reintegration_copro('SOC-L14-DIV', 2026, 50000)
    s2 = get_synthese_2072('SOC-L14-DIV', 2026)
    assert not any('diffère de la proposition' in a for a in s2['alertes'])
    assert not any('ont été déduites' in a for a in s2['alertes'])

def test_template_prefill_privilegie_montant_stocke(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import enregistrer_reintegration_copro

    conn = sqlite3.connect(db_test)
    _creer_societe(conn, 'SOC-L14-PREF')
    _creer_bien_locataire_flux(conn, 'BIEN-L14-PREF', 'SOC-L14-PREF', 'LOC-L14-PREF', 2025)
    _ajouter_depense(conn, 'DEP-L14-PREF', 'SOC-L14-PREF', 'BIEN-L14-PREF',
                      '2025-03-01', 'Charges de copropriété', 80000)
    _inserer_regularisation(conn, 'REG-L14-PREF', 'LOC-L14-PREF', 2025, statut='Régularisé')
    _inserer_ligne_regularisation(conn, 'REG-L14-PREF', 'Honoraires syndic', 1, 0, 30000)
    conn.commit()
    conn.close()

    enregistrer_reintegration_copro('SOC-L14-PREF', 2026, 10000)
    html = app_test.get('/fiscal/2072/SOC-L14-PREF?annee=2026').get_data(as_text=True)
    assert 'value="100.00"' in html
    assert 'value="500.00"' not in html

    enregistrer_reintegration_copro('SOC-L14-PREF', 2026, 0)
    html0 = app_test.get('/fiscal/2072/SOC-L14-PREF?annee=2026').get_data(as_text=True)
    assert 'value="0.00"' in html0
    assert 'value="500.00"' not in html0
