"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date, timedelta
import pytest

@pytest.fixture
def app_test(db_test):
    """Documentation retirée de la version publique."""
    import app as application
    application.app.config['TESTING'] = True
    application.app.config['WTF_CSRF_ENABLED'] = False
    return application.app

@pytest.fixture
def bien_avec_doc_expirant(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)

    conn.execute("""INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, archive)
                    VALUES ('soc_b2', 'SCI B2 Test', 'SCI IR', 0)""")
    conn.execute("""INSERT OR IGNORE INTO biens
                    (id_bien, adresse_complete, id_societe, usage_bien, surface_m2, archive)
                    VALUES ('B2-BIEN1', '1 rue B2', 'soc_b2', 'habitation_nu', 50, 0)""")

    exp = (date.today() + timedelta(days=45)).isoformat()
    conn.execute("""INSERT INTO documents
                    (id_document, type_entite, id_entite, type_document,
                     nom_fichier, date_emission, date_expiration, statut)
                    VALUES ('DOC-B2-DPE', 'bien', 'B2-BIEN1',
                            'diagnostic_electricite', 'electricite.pdf', '2020-01-01', ?, 'Valide')""",
                 (exp,))
    conn.commit()
    conn.close()
    return {
        'id_bien': 'B2-BIEN1',
        'id_societe': 'soc_b2',
        'date_expiration': exp,
    }

class TestGetEcheancierDocumentaire:
    """Documentation retirée de la version publique."""

    def test_structure_retournee(self, db_test):
        """Documentation retirée de la version publique."""
        from db.alertes import get_echeancier_documentaire
        data = get_echeancier_documentaire(horizon_jours=365)
        assert isinstance(data, dict)
        assert 'horizon_jours' in data
        assert 'total' in data
        assert 'groupes' in data
        assert 'filtres_actifs' in data
        assert data['horizon_jours'] == 365

        assert len(data['groupes']) == 5
        cles = [g['cle'] for g in data['groupes']]
        assert cles == ['j_30', 'j_30_60', 'j_60_90', 'j_90_180', 'j_180_365']

    def test_chaque_groupe_a_les_champs_requis(self, db_test):
        """Documentation retirée de la version publique."""
        from db.alertes import get_echeancier_documentaire
        data = get_echeancier_documentaire()
        for g in data['groupes']:
            assert 'libelle' in g
            assert 'classe_css' in g
            assert 'nb_documents' in g
            assert 'documents' in g
            assert isinstance(g['documents'], list)
            assert g['nb_documents'] == len(g['documents'])

    def test_document_dpe_45j_dans_groupe_30_60(self, db_test, bien_avec_doc_expirant):
        """Documentation retirée de la version publique."""
        from db.alertes import get_echeancier_documentaire
        data = get_echeancier_documentaire(horizon_jours=365)
        groupe_30_60 = next(g for g in data['groupes'] if g['cle'] == 'j_30_60')
        ids = [d.get('id_document') for d in groupe_30_60['documents']]
        assert 'DOC-B2-DPE' in ids, f"DPE 45j absent du groupe 30-60, ids={ids}"

    def test_horizon_30_exclut_doc_180_jours(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        conn.execute("""INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, archive)
                        VALUES ('soc_x', 'SCI X', 'SCI IR', 0)""")
        conn.execute("""INSERT OR IGNORE INTO biens (id_bien, adresse_complete, id_societe, usage_bien, surface_m2, archive)
                        VALUES ('B2-BIEN2', '2 rue X', 'soc_x', 'habitation_nu', 50, 0)""")
        exp_180 = (date.today() + timedelta(days=180)).isoformat()
        conn.execute("""INSERT INTO documents
                        (id_document, type_entite, id_entite, type_document,
                         nom_fichier, date_emission, date_expiration, statut)
                        VALUES ('DOC-B2-LOIN', 'bien', 'B2-BIEN2',
                                'diagnostic_electricite', 'electricite.pdf', '2020-01-01', ?, 'Valide')""",
                     (exp_180,))
        conn.commit()
        conn.close()
        from db.alertes import get_echeancier_documentaire
        data = get_echeancier_documentaire(horizon_jours=30)
        all_ids = [d.get('id_document') for g in data['groupes'] for d in g['documents']]
        assert 'DOC-B2-LOIN' not in all_ids

    def test_filtre_type_document(self, db_test, bien_avec_doc_expirant):
        """Documentation retirée de la version publique."""
        from db.alertes import get_echeancier_documentaire
        data = get_echeancier_documentaire(type_document='diagnostic_electricite')
        for g in data['groupes']:
            for d in g['documents']:
                assert d.get('type_document') == 'diagnostic_electricite'

        vide = get_echeancier_documentaire(type_document='type_inexistant_xyz')
        assert vide['total'] == 0

    def test_filtre_id_societe(self, db_test, bien_avec_doc_expirant):
        """Documentation retirée de la version publique."""
        from db.alertes import get_echeancier_documentaire
        data_filtre = get_echeancier_documentaire(id_societe='soc_b2')

        all_ids = [d.get('id_document') for g in data_filtre['groupes'] for d in g['documents']]
        assert 'DOC-B2-DPE' in all_ids

        data_vide = get_echeancier_documentaire(id_societe='soc_inexistante')
        assert data_vide['total'] == 0

    def test_horizon_invalide_fallback_365(self, db_test):
        """Documentation retirée de la version publique."""
        from db.alertes import get_echeancier_documentaire
        data = get_echeancier_documentaire(horizon_jours=-1)

        assert data['horizon_jours'] >= 30
        data_bad = get_echeancier_documentaire(horizon_jours='pasunnombre')
        assert data_bad['horizon_jours'] == 365

    def test_total_coherent_avec_groupes(self, db_test, bien_avec_doc_expirant):
        """Documentation retirée de la version publique."""
        from db.alertes import get_echeancier_documentaire
        data = get_echeancier_documentaire()
        somme = sum(g['nb_documents'] for g in data['groupes'])
        assert data['total'] == somme

class TestGetAlertesPourBien:
    """Documentation retirée de la version publique."""

    def test_id_bien_vide_retourne_liste_vide(self, db_test):
        """Documentation retirée de la version publique."""
        from db.alertes import get_alertes_pour_bien
        assert get_alertes_pour_bien('') == []
        assert get_alertes_pour_bien(None) == []

    def test_bien_sans_alerte_retourne_liste_vide(self, db_test):
        """Documentation retirée de la version publique."""
        from db.alertes import get_alertes_pour_bien
        result = get_alertes_pour_bien('B2-BIEN-INEXISTANT')
        assert isinstance(result, list)
        assert result == []

    def test_alertes_documents_manquants_rattachees_au_bien(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        conn.execute("""INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, archive)
                        VALUES ('soc_z', 'SCI Z', 'SCI IR', 0)""")
        conn.execute("""INSERT OR IGNORE INTO biens
                        (id_bien, adresse_complete, id_societe, usage_bien,
                         annee_construction, regime_location, surface_m2, archive)
                        VALUES ('B2-HAB-NU', '3 rue Hab Nu', 'soc_z', 'habitation_nu',
                                2010, 'Vide', 50, 0)""")
        conn.commit()
        conn.close()
        from db.alertes import get_alertes_pour_bien

        resultats = get_alertes_pour_bien('B2-HAB-NU')

        for a in resultats:
            assert 'severite' in a
            assert 'categorie' in a
            assert 'message' in a

    def test_alertes_via_locataire_remontent_au_bien(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        conn.execute("""INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, archive)
                        VALUES ('soc_lr', 'SCI LR', 'SCI IR', 0)""")
        conn.execute("""INSERT OR IGNORE INTO biens
                        (id_bien, adresse_complete, id_societe, usage_bien, surface_m2, archive)
                        VALUES ('B2-BIEN-LOC', '4 rue Loc', 'soc_lr', 'habitation_nu', 50, 0)""")

        exp_bail = (date.today() + timedelta(days=10)).isoformat()
        conn.execute("""INSERT OR IGNORE INTO locataires
                        (id_locataire, identite_complete, id_bien_affecte,
                         date_entree_bail, date_expiration_bail, statut_locataire,
                         loyer_hc_bail, charges_bail, depot_garantie,
                         loyer_hc_indexe, solde_report)
                        VALUES ('LOC-B2', 'Durand Marie', 'B2-BIEN-LOC',
                                '2023-01-01', ?, 'Actif',
                                70000, 6000, 70000, 70000, 0)""",
                     (exp_bail,))
        conn.commit()
        conn.close()
        from db.alertes import get_alertes_pour_bien
        alertes = get_alertes_pour_bien('B2-BIEN-LOC')

        assert isinstance(alertes, list)

        for a in alertes:
            lien = a.get('lien', '')
            est_lien_bien = lien.startswith('/biens/B2-BIEN-LOC')
            est_lien_loc = lien.startswith('/locataires/LOC-B2')
            assert est_lien_bien or est_lien_loc, f"Lien imprévu : {lien}"

class TestCompletudeBienManquantsDetail:
    """Documentation retirée de la version publique."""

    def test_manquants_detail_present_et_typed(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        conn.execute("""INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, archive)
                        VALUES ('soc_c', 'SCI C', 'SCI IR', 0)""")
        conn.execute("""INSERT OR IGNORE INTO biens
                        (id_bien, adresse_complete, id_societe, usage_bien,
                         annee_construction, regime_location, surface_m2, archive)
                        VALUES ('B2-COMPL', '5 rue C', 'soc_c', 'habitation_nu',
                                2010, 'Vide', 50, 0)""")
        conn.commit()
        conn.close()
        from db.alertes import calculer_completude_bien
        result = calculer_completude_bien('B2-COMPL')
        assert 'manquants_detail' in result
        assert isinstance(result['manquants_detail'], list)

        for m in result['manquants_detail']:
            assert 'type_document' in m and m['type_document']
            assert 'label' in m and m['label']

    def test_manquants_detail_alignement_avec_liste_manquants(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        conn.execute("""INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, archive)
                        VALUES ('soc_d', 'SCI D', 'SCI IR', 0)""")
        conn.execute("""INSERT OR IGNORE INTO biens
                        (id_bien, adresse_complete, id_societe, usage_bien, surface_m2, archive)
                        VALUES ('B2-ALIGN', '6 rue D', 'soc_d', 'habitation_nu', 50, 0)""")
        conn.commit()
        conn.close()
        from db.alertes import calculer_completude_bien
        result = calculer_completude_bien('B2-ALIGN')
        assert len(result['manquants_detail']) == len(result['liste_manquants'])

    def test_parking_manquants_detail_vide(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        conn.execute("""INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, archive)
                        VALUES ('soc_p', 'SCI P', 'SCI IR', 0)""")
        conn.execute("""INSERT OR IGNORE INTO biens
                        (id_bien, adresse_complete, id_societe, usage_bien, surface_m2, archive)
                        VALUES ('B2-PARK', '7 rue Park', 'soc_p', 'parking', 12, 0)""")
        conn.commit()
        conn.close()
        from db.alertes import calculer_completude_bien
        result = calculer_completude_bien('B2-PARK')
        assert result['manquants_detail'] == []
        assert result['pourcentage'] == 100

class TestRouteEcheancier:
    """Documentation retirée de la version publique."""

    def test_route_echeancier_redirige_vers_a_traiter(self, app_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as c:
            resp = c.get('/alertes/echeancier')
        assert resp.status_code == 302
        assert '/a-traiter' in resp.headers['Location']
        assert 'categorie=documents' in resp.headers['Location']

    def test_route_echeancier_redirection_aboutit_a_200(self, app_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as c:
            resp = c.get('/alertes/echeancier', follow_redirects=True)
        assert resp.status_code == 200
        html = resp.data.decode('utf-8')
        assert 'À faire' in html

    def test_route_echeancier_filtre_societe_ne_plante_pas(self, app_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as c:
            resp = c.get('/alertes/echeancier?id_societe=soc_inexistante', follow_redirects=True)
        assert resp.status_code == 200

    def test_route_echeancier_filtre_type_document_ignore_sciemment(self, app_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as c:
            resp = c.get('/alertes/echeancier?type_document=diagnostic_dpe', follow_redirects=True)
        assert resp.status_code == 200

class TestFicheBienAlertesEtSimulation:
    """Documentation retirée de la version publique."""

    @pytest.fixture
    def bien_test(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        conn.execute("""INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, archive)
                        VALUES ('soc_f', 'SCI F', 'SCI IR', 0)""")
        conn.execute("""INSERT OR IGNORE INTO biens
                        (id_bien, adresse_complete, id_societe, usage_bien,
                         annee_construction, regime_location, surface_m2, archive)
                        VALUES ('B2-FICHE', '8 rue Fiche', 'soc_f', 'habitation_nu',
                                2010, 'Vide', 50, 0)""")
        conn.commit()
        conn.close()
        return 'B2-FICHE'

    def test_volet_alertes_present_dans_fiche_bien(self, app_test, bien_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as c:
            resp = c.get(f'/biens/{bien_test}/modifier')
        assert resp.status_code == 200
        html = resp.data.decode('utf-8')
        assert 'card-alertes-bien' in html
        assert 'Alertes de ce bien' in html

    def test_simulation_completude_presente_si_manquants(self, app_test, bien_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as c:
            resp = c.get(f'/biens/{bien_test}/modifier')
        html = resp.data.decode('utf-8')

        assert 'js-simulation-completude' in html
        assert 'Pour atteindre 100' in html

    def test_bouton_importer_manquant_pointe_vers_url_pre_remplie(self, app_test, bien_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as c:
            resp = c.get(f'/biens/{bien_test}/modifier')
        html = resp.data.decode('utf-8')
        assert 'js-btn-importer-manquant' in html

        assert f'bien={bien_test}' in html or f'bien=B2-FICHE' in html
        assert 'type_document=' in html

class TestImportFormulairePreremplissageType:
    """Documentation retirée de la version publique."""

    def test_route_importer_avec_type_document_200(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        with sqlite3.connect(db_test) as conn:
            conn.execute("INSERT INTO societes(id_societe,nom_societe) VALUES ('soc_preselect','Société préselection fictive')")
            conn.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,surface_m2) VALUES ('X','soc_preselect','Adresse préselection fictive',45)")
        with app_test.test_client() as c:
            resp = c.get('/documents/importer?bien=X&type_document=diagnostic_dpe')
        assert resp.status_code == 200

    def test_formulaire_contient_hidden_type_document_prefer(self, app_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as c:
            resp = c.get('/documents/importer?type_document=diagnostic_dpe')
        html = resp.data.decode('utf-8')
        assert 'name="type_document_prefer"' in html
        assert 'value="DPE (Diagnostic de Performance Énergétique)">' in html

    def test_formulaire_bandeau_si_type_document_prefer(self, app_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as c:
            resp = c.get('/documents/importer?type_document=assurance_pno')
        html = resp.data.decode('utf-8')
        assert 'Import pre-rempli' in html
        assert '<code>Assurance PNO (Propriétaire Non Occupant)</code>' in html

    def test_formulaire_sans_type_document_pas_de_bandeau(self, app_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as c:
            resp = c.get('/documents/importer')
        html = resp.data.decode('utf-8')
        assert 'Import pre-rempli' not in html
