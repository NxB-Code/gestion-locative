"""Documentation retirée de la version publique."""
import csv
import io
import sqlite3

def _seed_socle(db_path, suffixe='K'):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        f"VALUES ('SOC_{suffixe}', 'SCI Lot {suffixe}', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2,
                gestion_deleguee, archive)
           VALUES (?, ?, '1 rue du Contrôle', 40.0, 0, 0)""",
        (f'BIEN_{suffixe}', f'SOC_{suffixe}'))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail,
                charges_bail, solde_ouverture)
           VALUES (?, 'Locataire Contrôle', ?, '2024-01-01', 'Actif',
                   100000, 20000, 0)""",
        (f'LOC_{suffixe}', f'BIEN_{suffixe}'))
    conn.commit()
    conn.close()

def _insert_flux(db_path, idtx, id_loc, mois, loyer, charges, report,
                 encaisse, statut):
    total_appele = max(0, loyer + charges + report)
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, solde_comptable, report_mois_precedent,
                statut_paiement, type_document, rapproche, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Quittance', 0, 0)""",
        (idtx, mois, id_loc, loyer, charges, total_appele, encaisse,
         loyer + charges + report - encaisse, report, statut))
    conn.commit()
    conn.close()

def _synthese(db_path, id_societe='SOC_K', annee=2026):
    from services.comptabilite_controle import synthese_entite
    return synthese_entite(id_societe, annee)

class TestVentilationEncaisse:
    def test_k1_rattrapage_arriere_chaine_prorata_du_mois_facture(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _insert_flux(db_test, 'TXK1_JAN', 'LOC_K', '2026-01',
                     100000, 20000, 0, 0, 'Impayé')
        _insert_flux(db_test, 'TXK1_FEV', 'LOC_K', '2026-02',
                     100000, 20000, 120000, 240000, 'Soldé')
        b = _synthese(db_test)['B_revenus_locatifs']
        assert b['loyers_encaisses_centimes'] == 200000
        assert b['provisions_encaissees'] == 40000
        assert (b['loyers_encaisses_centimes'] + b['provisions_encaissees']
                == 240000)

    def test_k2_credit_roulant_ne_sort_pas_plus_que_le_cash(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _insert_flux(db_test, 'TXK2_MAR', 'LOC_K', '2026-03',
                     100000, 20000, -30000, 90000, 'Soldé')
        b = _synthese(db_test)['B_revenus_locatifs']
        assert b['loyers_encaisses_centimes'] == 75000
        assert b['provisions_encaissees'] == 15000
        assert (b['loyers_encaisses_centimes'] + b['provisions_encaissees']
                == 90000)

def _seed_syndic(db_path, rapproche=0, montant=30000, id_dep='DEP_SYN_1'):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO syndics (id_syndic, nom) "
        "VALUES ('SYN_K', 'Syndic Contrôle')")
    conn.execute(
        "INSERT OR IGNORE INTO bien_syndics (id_bien, id_syndic, date_debut) "
        "VALUES ('BIEN_K', 'SYN_K', '2024-01-01')")
    conn.execute(
        """INSERT INTO depenses
               (id_depense, date_depense, categorie, libelle, montant,
                id_societe, id_bien, recuperable, rapproche)
           VALUES (?, '2026-02-15', 'Charges de copropriété',
                   'Appel de fonds T1', ?, 'SOC_K', 'BIEN_K', 0, ?)""",
        (id_dep, montant, rapproche))
    conn.commit()
    conn.close()

def _lignes_csv(client, id_societe='SOC_K', annee=2026):
    resp = client.get(
        f'/comptabilite-controle/export.csv?id_societe={id_societe}&annee={annee}')
    assert resp.status_code == 200
    texte = resp.data.decode('utf-8-sig')
    return list(csv.reader(io.StringIO(texte), delimiter=';'))

class TestCsvSansDoubleCompteSyndic:
    def test_k3_appel_de_fonds_emis_une_seule_fois_en_sortant(
            self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_syndic(db_test)
        lignes = _lignes_csv(app_test)
        entetes, corps = lignes[0], lignes[1:]
        i_type = entetes.index('type_operation')
        i_sens = entetes.index('sens')
        i_montant = entetes.index('montant_centimes') \
            if 'montant_centimes' in entetes else 6
        sortants = [int(l[i_montant]) for l in corps if l[i_sens] == 'sortant']
        assert sum(sortants) == 30000
        assert all(l[i_type] != 'appel_de_fonds_syndic' for l in corps)

class TestVersementMandatClos:
    def test_k4_honoraires_du_solde_de_gestion_comptes(self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        conn = sqlite3.connect(db_test)
        conn.execute(
            "INSERT OR IGNORE INTO gestionnaires (id_gestionnaire, nom) "
            "VALUES ('GEST_K', 'Gerimmo Contrôle')")
        conn.execute(
            """INSERT OR IGNORE INTO bien_gestionnaires
                   (id_bien, id_gestionnaire, date_debut_mandat,
                    date_fin_mandat)
               VALUES ('BIEN_K', 'GEST_K', '2024-01-01', '2025-12-20')""")
        conn.execute(
            """INSERT INTO versements_gestionnaire
                   (id_versement, id_bien, date_versement,
                    honoraires_gestionnaire, montant_net_recu,
                    gestionnaire_nom)
               VALUES ('VERS_K', 'BIEN_K', '2026-01-05', 12000, 88000,
                       'Gerimmo Contrôle')""")
        conn.commit()
        conn.close()

        gest = _synthese(db_test)['D_paiements_tiers']['gestionnaires']
        totaux = sum(g['honoraires_centimes'] for g in gest)
        assert totaux == 12000
        ligne = next(g for g in gest if g['honoraires_centimes'] == 12000)
        assert 'mandat clos' in ligne['nom']

        lignes = _lignes_csv(app_test)
        entetes, corps = lignes[0], lignes[1:]
        i_code, i_montant = entetes.index('categorie_code'), 6
        frais = [int(l[i_montant]) for l in corps
                 if l[i_code] == 'FRAIS_GESTION']
        assert frais == [12000]

class TestPaiementsSyndicProuves:
    def test_k5_seuls_les_appels_rapproches_comptent_en_paiement(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_syndic(db_test, rapproche=0, montant=30000, id_dep='DEP_SYN_NR')
        _seed_syndic(db_test, rapproche=1, montant=20000, id_dep='DEP_SYN_R')
        syn = _synthese(db_test)['D_paiements_tiers']['syndics']
        assert len(syn) == 1
        assert syn[0]['appels_de_fonds_centimes'] == 50000
        assert syn[0]['paiements_effectues_centimes'] == 20000
        assert syn[0]['ecart'] == 30000

class TestHubLoyersNonEncaisses:
    def test_k6_deux_mois_chaines_impayes_total_sans_double_compte(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _insert_flux(db_test, 'TXK6_JAN', 'LOC_K', '2026-01',
                     100000, 20000, 0, 0, 'Impayé')
        _insert_flux(db_test, 'TXK6_FEV', 'LOC_K', '2026-02',
                     100000, 20000, 120000, 0, 'Impayé')
        from services.comptabilite_alertes import loyers_non_encaisses
        lignes = loyers_non_encaisses(id_societe='SOC_K', annee=2026,
                                      limite_jours=30)
        assert len(lignes) == 2
        assert sum(l['ecart_centimes'] for l in lignes) == 240000
        assert all(l['montant_attendu_centimes'] == 120000 for l in lignes)

class TestVentilationEncaisseVueBien:
    def test_a1_vue_bien_meme_ventilation_que_vue_entite(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _insert_flux(db_test, 'TXA1_JAN', 'LOC_K', '2026-01',
                     100000, 20000, 0, 0, 'Impayé')
        _insert_flux(db_test, 'TXA1_FEV', 'LOC_K', '2026-02',
                     100000, 20000, 120000, 240000, 'Soldé')
        from services.comptabilite_controle import synthese_bien
        s = synthese_bien('BIEN_K', 2026)
        assert s['A_revenus']['loyers_encaisses'] == 200000
        assert s['A_revenus']['provisions_encaissees'] == 40000

class TestPaiementsSyndicRapprochementGenerique:
    def test_b2_rapprochement_generique_valide_compte_en_paiement(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_syndic(db_test, rapproche=0, montant=30000, id_dep='DEP_SYN_B2')
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO rapprochements
                   (id_origine, type_flux, id_flux, montant_centimes, statut,
                    methode, type_origine)
               VALUES ('DEP_SYN_B2', 'flux_bancaire_ligne', 'LIG_B2', 30000,
                       'rapproche_total', 'manuel', 'appel_fonds_syndic')""")
        conn.commit()
        conn.close()
        syn = _synthese(db_test)['D_paiements_tiers']['syndics']
        assert len(syn) == 1
        assert syn[0]['appels_de_fonds_centimes'] == 30000
        assert syn[0]['paiements_effectues_centimes'] == 30000
        assert syn[0]['ecart'] == 0

class TestVersementMandatClosAvecIdGestionnaire:
    def test_c8_id_gestionnaire_evite_la_fusion_par_nom(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        conn = sqlite3.connect(db_test)
        conn.execute(
            "INSERT OR IGNORE INTO gestionnaires (id_gestionnaire, nom) "
            "VALUES ('GEST_C8', 'Gerimmo Contrôle')")
        conn.execute(
            """INSERT OR IGNORE INTO bien_gestionnaires
                   (id_bien, id_gestionnaire, date_debut_mandat,
                    date_fin_mandat)
               VALUES ('BIEN_K', 'GEST_C8', '2024-01-01', '2025-12-20')""")
        conn.execute(
            """INSERT INTO versements_gestionnaire
                   (id_versement, id_bien, id_gestionnaire, date_versement,
                    honoraires_gestionnaire, montant_net_recu,
                    gestionnaire_nom)
               VALUES ('VERS_C8', 'BIEN_K', 'GEST_C8', '2026-01-05', 12000,
                       88000, 'Gerimmo Contrôle')""")
        conn.commit()
        conn.close()

        gest = _synthese(db_test)['D_paiements_tiers']['gestionnaires']
        ligne = next(g for g in gest if g['honoraires_centimes'] == 12000)
        assert ligne['id_gestionnaire'] == 'GEST_C8'
