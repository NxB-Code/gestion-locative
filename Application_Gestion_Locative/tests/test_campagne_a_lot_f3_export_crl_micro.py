"""Documentation retirée de la version publique."""
import sqlite3

def _seed_societe(db_path, id_soc, regime, forme=''):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes "
        "(id_societe, nom_societe, regime_fiscal, forme_juridique) "
        "VALUES (?, ?, ?, ?)", (id_soc, f'Entité {id_soc}', regime, forme))
    conn.commit()
    conn.close()

def _seed_bien_loc_flux(db_path, id_soc, id_bien, id_loc, loyer, encaisse,
                        annee_construction=None, mois='2026-01'):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, archive,
                annee_construction)
           VALUES (?, ?, ?, 40.0, 0, ?)""",
        (id_bien, id_soc, f'1 rue {id_bien}', annee_construction))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail)
           VALUES (?, ?, ?, '2024-01-01', 'Actif', ?)""",
        (id_loc, f'Locataire {id_loc}', id_bien, loyer))
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, statut_paiement, type_document, archive)
           VALUES (?, ?, ?, ?, 0, ?, ?, 'Soldé', 'Quittance', 0)""",
        (f'FLX_{id_loc}_{mois}', mois, id_loc, loyer, loyer, encaisse))
    conn.commit()
    conn.close()

def _seed_associes(db_path, id_soc, parts):
    conn = sqlite3.connect(db_path)
    for i, pct in enumerate(parts, 1):
        conn.execute(
            """INSERT INTO associes
                   (id_associe, id_societe, nom_complet, pourcentage, statut)
               VALUES (?, ?, ?, ?, 'Actif')""",
            (f'AS_{id_soc}_{i}', id_soc, f'Associé {i}', pct))
    conn.commit()
    conn.close()

def _seed_depense(db_path, id_dep, id_soc, id_bien, cat, montant):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO depenses
               (id_depense, date_depense, categorie, libelle, montant,
                id_societe, id_bien, recuperable, archive)
           VALUES (?, '2026-03-01', ?, ?, ?, ?, ?, 0, 0)""",
        (id_dep, cat, cat, montant, id_soc, id_bien))
    conn.commit()
    conn.close()

class TestExport2042ParAssocie:
    def test_f3a_benefice_multi_associes_quotes_parts_personnelles(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import generer_export_fiscal, get_synthese_2044
        _seed_societe(db_test, 'SOC_F3A', 'IR')
        _seed_bien_loc_flux(db_test, 'SOC_F3A', 'B_F3A', 'L_F3A',
                            1000000, 1000000)
        _seed_associes(db_test, 'SOC_F3A', [50.0, 50.0])
        export = generer_export_fiscal(2026, 'SOC_F3A')
        assert '4BA' not in export['cases']
        cases_4ba = {k: v for k, v in export['cases'].items()
                     if k.startswith('4BA — ')}
        assert len(cases_4ba) == 2
        revenu_net = get_synthese_2044('SOC_F3A', 2026)['revenu_net']
        assert sum(v['valeur'] for v in cases_4ba.values()) == revenu_net
        assert any('PERSONNELLES' in a for a in export['alertes'])

    def test_f3b_associe_unique_100_pct_inchange(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import generer_export_fiscal, get_synthese_2044
        _seed_societe(db_test, 'SOC_F3B', 'IR')
        _seed_bien_loc_flux(db_test, 'SOC_F3B', 'B_F3B', 'L_F3B',
                            1000000, 1000000)
        _seed_associes(db_test, 'SOC_F3B', [100.0])
        export = generer_export_fiscal(2026, 'SOC_F3B')
        assert '4BA' in export['cases']
        assert export['cases']['4BA']['valeur'] == \
            get_synthese_2044('SOC_F3B', 2026)['revenu_net']

    def test_f3c_deficit_multi_associes_plafond_par_associe(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import generer_export_fiscal
        _seed_societe(db_test, 'SOC_F3C', 'IR')
        _seed_bien_loc_flux(db_test, 'SOC_F3C', 'B_F3C', 'L_F3C', 100, 0)
        _seed_depense(db_test, 'D_F3C_INT', 'SOC_F3C', 'B_F3C',
                      "Intérêts d'emprunt", 1000000)
        _seed_depense(db_test, 'D_F3C_TAX', 'SOC_F3C', 'B_F3C',
                      'Taxe foncière', 2000000)
        _seed_associes(db_test, 'SOC_F3C', [50.0, 50.0])
        export = generer_export_fiscal(2026, 'SOC_F3C')
        cases_4bc = [v['valeur'] for k, v in export['cases'].items()
                     if k.startswith('4BC — ')]
        cases_4bb = [v['valeur'] for k, v in export['cases'].items()
                     if k.startswith('4BB — ')]
        assert sorted(cases_4bc) == [1001000, 1001000]
        assert sorted(cases_4bb) == [500000, 500000]

class TestMicroFoncier:
    def test_f3d_sci_jamais_orientee_vers_le_micro(self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_societe(db_test, 'SOC_F3D', 'IR', forme='SCI')
        _seed_bien_loc_flux(db_test, 'SOC_F3D', 'B_F3D', 'L_F3D',
                            80000, 80000)
        resp = app_test.get('/fiscal?societe=SOC_F3D&annee=2026')
        html = resp.data.decode('utf-8')
        assert 'pas éligibles au micro-foncier' in html
        assert 'micro-foncier est plus avantageux' not in html

    def test_f3e_nom_propre_reserve_seuil_foyer(self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_societe(db_test, 'SOC_F3E', 'IR', forme='Entreprise individuelle')
        _seed_bien_loc_flux(db_test, 'SOC_F3E', 'B_F3E', 'L_F3E',
                            800000, 800000)
        resp = app_test.get('/fiscal?societe=SOC_F3E&annee=2026')
        html = resp.data.decode('utf-8')
        if 'micro-foncier est plus avantageux' in html:
            assert 'foyer' in html

class TestCrl:
    def test_f3f_arrondi_demi_vers_le_haut_et_avertissement_bien_actuel(
            self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_crl_societe
        _seed_societe(db_test, 'SOC_F3F', 'IS')
        _seed_bien_loc_flux(db_test, 'SOC_F3F', 'B_F3F', 'L_F3F',
                            183060, 183060, annee_construction=1990)
        crl = get_crl_societe('SOC_F3F', 2026)
        ligne = next(l for l in crl['lignes'] if l['id_bien'] == 'B_F3F')
        assert ligne['assiette'] == 183060
        assert ligne['crl'] == 4577
        assert any('ACTUELLEMENT occupé' in a for a in crl['avertissements'])
