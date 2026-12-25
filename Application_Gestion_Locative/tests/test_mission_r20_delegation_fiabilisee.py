"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.gestion_deleguee_synthese import (
    calculer_ecart_versement,
    TOLERANCE_ECART_CENTIMES,
)
from db.gestion_deleguee import (
    insert_versement_gestionnaire,
    update_versement_gestionnaire,
    get_versement_by_id,
)

class TestCalculerEcartVersement:
    """Documentation retirée de la version publique."""

    def test_cas_nominal_sans_ecart(self):
        """Documentation retirée de la version publique."""
        v = {
            'loyer_brut_encaisse': 100000, 'honoraires_gestionnaire': 9000,
            'autres_retenues': 0, 'montant_net_recu': 91000,
        }
        r = calculer_ecart_versement(v)
        assert r['en_ecart'] is False
        assert r['justifie'] is False
        assert r['ecart'] == 0

    def test_cas_ecart_non_justifie(self):
        """Documentation retirée de la version publique."""
        v = {
            'loyer_brut_encaisse': 100000, 'honoraires_gestionnaire': 9000,
            'autres_retenues': 0, 'montant_net_recu': 90000,
        }
        r = calculer_ecart_versement(v)
        assert r['en_ecart'] is True
        assert r['justifie'] is False
        assert r['attendu'] == 91000
        assert r['ecart'] == 1000

    def test_cas_ecart_justifie_avec_motif(self):
        """Documentation retirée de la version publique."""
        v = {
            'loyer_brut_encaisse': 100000, 'honoraires_gestionnaire': 9000,
            'autres_retenues': 0, 'montant_net_recu': 90000,
            'motif_ecart': 'Régularisation ponctuelle du gestionnaire',
        }
        r = calculer_ecart_versement(v)
        assert r['en_ecart'] is True
        assert r['justifie'] is True
        assert r['motif'] == 'Régularisation ponctuelle du gestionnaire'

    def test_motif_espaces_seuls_non_considere_comme_justifie(self):
        """Documentation retirée de la version publique."""
        v = {
            'loyer_brut_encaisse': 100000, 'honoraires_gestionnaire': 9000,
            'autres_retenues': 0, 'montant_net_recu': 90000,
            'motif_ecart': '   ',
        }
        r = calculer_ecart_versement(v)
        assert r['en_ecart'] is True
        assert r['justifie'] is False

    def test_montant_net_zero_jamais_en_ecart(self):
        """Documentation retirée de la version publique."""
        v = {
            'loyer_brut_encaisse': 100000, 'honoraires_gestionnaire': 9000,
            'autres_retenues': 0, 'montant_net_recu': 0,
        }
        r = calculer_ecart_versement(v)
        assert r['en_ecart'] is False

    def test_tous_montants_a_zero(self):
        """Documentation retirée de la version publique."""
        v = {
            'loyer_brut_encaisse': 0, 'honoraires_gestionnaire': 0,
            'autres_retenues': 0, 'montant_net_recu': 0,
        }
        r = calculer_ecart_versement(v)
        assert r['en_ecart'] is False
        assert r['ecart'] == 0

    def test_avec_autres_retenues(self):
        """Documentation retirée de la version publique."""
        v = {
            'loyer_brut_encaisse': 100000, 'honoraires_gestionnaire': 9000,
            'autres_retenues': 5000, 'montant_net_recu': 86000,
        }
        r = calculer_ecart_versement(v)
        assert r['en_ecart'] is False

    def test_montant_eleve(self):
        """Documentation retirée de la version publique."""
        v = {
            'loyer_brut_encaisse': 5_000_000, 'honoraires_gestionnaire': 450_000,
            'autres_retenues': 0, 'montant_net_recu': 4_500_000,
        }
        r = calculer_ecart_versement(v)
        assert r['en_ecart'] is True
        assert r['attendu'] == 4_550_000
        assert r['ecart'] == 50_000

    def test_champs_absents_traites_comme_zero(self):
        """Documentation retirée de la version publique."""
        r = calculer_ecart_versement({})
        assert r['en_ecart'] is False
        assert r['brut'] == 0
        assert r['net'] == 0

    def test_motif_requis_ecart_au_dela_tolerance_sans_motif(self):
        """Documentation retirée de la version publique."""
        v = {
            'loyer_brut_encaisse': 100000, 'honoraires_gestionnaire': 9000,
            'autres_retenues': 0, 'montant_net_recu': 90000,
        }
        r = calculer_ecart_versement(v)
        assert r['motif_requis'] is True

    def test_motif_requis_faux_si_motif_fourni(self):
        """Documentation retirée de la version publique."""
        v = {
            'loyer_brut_encaisse': 100000, 'honoraires_gestionnaire': 9000,
            'autres_retenues': 0, 'montant_net_recu': 90000,
            'motif_ecart': 'Taxe foncière prélevée',
        }
        r = calculer_ecart_versement(v)
        assert r['motif_requis'] is False

    def test_motif_requis_faux_dans_la_tolerance(self):
        """Documentation retirée de la version publique."""
        v = {
            'loyer_brut_encaisse': 100000, 'honoraires_gestionnaire': 9000,
            'autres_retenues': 0, 'montant_net_recu': 90950,
        }
        r = calculer_ecart_versement(v)
        assert r['en_ecart'] is True
        assert r['motif_requis'] is False

    def test_motif_requis_limite_exacte_tolerance(self):
        """Documentation retirée de la version publique."""
        v = {
            'loyer_brut_encaisse': 100000, 'honoraires_gestionnaire': 9000,
            'autres_retenues': 0, 'montant_net_recu': 90900,
        }
        r = calculer_ecart_versement(v)
        assert (r['attendu'] - r['net']) == TOLERANCE_ECART_CENTIMES
        assert r['motif_requis'] is False

    def test_motif_requis_ecart_negatif_au_dela_tolerance(self):
        """Documentation retirée de la version publique."""
        v = {
            'loyer_brut_encaisse': 100000, 'honoraires_gestionnaire': 9000,
            'autres_retenues': 0, 'montant_net_recu': 92000,
        }
        r = calculer_ecart_versement(v)
        assert r['ecart'] == -1000
        assert r['motif_requis'] is True

    def test_motif_requis_faux_si_net_zero(self):
        """Documentation retirée de la version publique."""
        v = {
            'loyer_brut_encaisse': 100000, 'honoraires_gestionnaire': 9000,
            'autres_retenues': 0, 'montant_net_recu': 0,
        }
        r = calculer_ecart_versement(v)
        assert r['motif_requis'] is False

    def test_accepte_sqlite_row(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        conn.execute("""
            INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES ('S1', 'SCI Test')
        """)
        conn.execute("""
            INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, gestion_deleguee, archive)
            VALUES ('B1', 'S1', '1 rue Test', 30.0, 1, 0)
        """)
        conn.execute("""
            INSERT INTO versements_gestionnaire
                (id_versement, id_bien, date_versement, loyer_brut_encaisse,
                 honoraires_gestionnaire, autres_retenues, montant_net_recu, motif_ecart)
            VALUES ('V1', 'B1', '2026-02-01', 100000, 9000, 0, 90000, '')
        """)
        conn.commit()
        row = conn.execute("SELECT * FROM versements_gestionnaire WHERE id_versement='V1'").fetchone()
        conn.close()
        r = calculer_ecart_versement(row)
        assert r['en_ecart'] is True
        assert r['justifie'] is False

class TestPersistanceMotifEcart:
    """Documentation retirée de la version publique."""

    @pytest.fixture
    def bien_delegue(self, db_test):
        conn = sqlite3.connect(db_test)
        conn.execute("""
            INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES ('soc_r20', 'SCI R20')
        """)
        conn.execute("""
            INSERT OR IGNORE INTO biens
                (id_bien, id_societe, adresse_complete, surface_m2, gestion_deleguee, archive)
            VALUES ('bien_r20', 'soc_r20', '1 rue R20', 40.0, 1, 0)
        """)
        conn.commit()
        conn.close()
        return 'bien_r20'

    def test_insertion_avec_motif_ecart(self, bien_delegue, db_test):
        """Documentation retirée de la version publique."""
        data = {
            'id_bien': 'bien_r20', 'date_versement': '2026-02-01',
            'loyer_brut_encaisse': 100000, 'honoraires_gestionnaire': 9000,
            'autres_retenues': 0, 'montant_net_recu': 90000,
            'gestionnaire_nom': 'Agence R20', 'motif_ecart': 'Taxe foncière prélevée',
        }
        id_v = insert_versement_gestionnaire(data)
        row = get_versement_by_id(id_v)
        assert row['motif_ecart'] == 'Taxe foncière prélevée'

    def test_insertion_sans_motif_ecart_vide_par_defaut(self, bien_delegue, db_test):
        """Documentation retirée de la version publique."""
        data = {
            'id_bien': 'bien_r20', 'date_versement': '2026-02-01',
            'montant_net_recu': 90000,
        }
        id_v = insert_versement_gestionnaire(data)
        row = get_versement_by_id(id_v)
        assert row['motif_ecart'] == ''

    def test_update_ajoute_un_motif_ecart(self, bien_delegue, db_test):
        """Documentation retirée de la version publique."""
        data = {
            'id_bien': 'bien_r20', 'date_versement': '2026-02-01',
            'loyer_brut_encaisse': 100000, 'honoraires_gestionnaire': 9000,
            'autres_retenues': 0, 'montant_net_recu': 90000,
        }
        id_v = insert_versement_gestionnaire(data)
        assert get_versement_by_id(id_v)['motif_ecart'] == ''

        data['motif_ecart'] = 'Régularisation ponctuelle'
        update_versement_gestionnaire(id_v, data)
        assert get_versement_by_id(id_v)['motif_ecart'] == 'Régularisation ponctuelle'

class TestVerifierDependancesSocieteEtendue:
    """Documentation retirée de la version publique."""

    def test_cles_historiques_preservees_societe_vide(self, db_test):
        """Documentation retirée de la version publique."""
        from db.operations import verifier_dependances_societe
        conn = sqlite3.connect(db_test)
        conn.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('S-vide', 'SCI Vide')")
        conn.commit()
        conn.close()
        deps = verifier_dependances_societe('S-vide')
        assert deps == {}

    def test_biens_actifs_toujours_comptes(self, db_test):
        """Documentation retirée de la version publique."""
        from db.operations import verifier_dependances_societe
        conn = sqlite3.connect(db_test)
        conn.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('S-biens', 'SCI Biens')")
        conn.execute("""
            INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive)
            VALUES ('B-dep1', 'S-biens', '1 rue Dep', 25.0, 0)
        """)
        conn.commit()
        conn.close()
        deps = verifier_dependances_societe('S-biens')
        assert deps.get('biens') == 1

    def test_documents_rattaches_comptes(self, db_test):
        """Documentation retirée de la version publique."""
        from db.operations import verifier_dependances_societe
        conn = sqlite3.connect(db_test)
        conn.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('S-docs', 'SCI Docs')")
        conn.execute("""
            INSERT INTO documents (id_document, type_entite, id_entite, type_document, nom_fichier)
            VALUES ('D1', 'societe', 'S-docs', 'Statuts', 'statuts.pdf')
        """)
        conn.commit()
        conn.close()
        deps = verifier_dependances_societe('S-docs')
        assert deps.get('documents') == 1

        from db.operations import archiver_societe
        succes, message = archiver_societe('S-docs')
        assert succes is False
        assert 'document' in message

    def test_baux_actifs_comptes(self, db_test):
        """Documentation retirée de la version publique."""
        from db.operations import verifier_dependances_societe
        conn = sqlite3.connect(db_test)
        conn.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('S-baux', 'SCI Baux')")
        conn.execute("""
            INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive)
            VALUES ('B-baux', 'S-baux', '1 rue Baux', 25.0, 0)
        """)
        conn.execute("""
            INSERT INTO locataires (id_locataire, id_bien_affecte, archive, statut_locataire)
            VALUES ('L-baux', 'B-baux', 0, 'Actif')
        """)
        conn.execute("""
            INSERT INTO baux (id_locataire, statut, date_debut)
            VALUES ('L-baux', 'Actif', '2026-01-01')
        """)
        conn.commit()
        conn.close()
        deps = verifier_dependances_societe('S-baux')

        assert deps.get('biens') == 1
        assert deps.get('baux') == 1

@pytest.fixture
def contexte_versement(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES ('SOC-BLQ', 'SCI Blocage')"
    )
    conn.execute("""
        INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2,
                           archive, gestion_deleguee)
        VALUES ('BIEN-BLQ', 'SOC-BLQ', '1 rue Blocage', 40.0, 0, 1)
    """)
    conn.execute("""
        INSERT INTO gestionnaires (id_gestionnaire, nom, statut, date_creation)
        VALUES ('GES-BLQ', 'Agence Blocage', 'Actif', '2026-01-01T00:00:00')
    """)
    conn.execute("""
        INSERT INTO bien_gestionnaires (id_bien, id_gestionnaire, date_debut_mandat,
                                        date_fin_mandat, type_mandat, notes)
        VALUES ('BIEN-BLQ', 'GES-BLQ', '2026-01-01', '', 'gestion_locative', '')
    """)
    conn.commit()
    conn.close()
    return db_test

def _nb_versements(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    nb = conn.execute("SELECT COUNT(*) FROM versements_gestionnaire").fetchone()[0]
    conn.close()
    return nb

def _post_versement(client, montant_net='900.00', motif='', honoraires='90.00'):
    """Documentation retirée de la version publique."""
    return client.post('/gestion-deleguee/versement/nouveau', data={
        'id_bien': 'BIEN-BLQ', 'id_gestionnaire': 'GES-BLQ',
        'date_versement': '2026-02-15',
        'loyer_brut_encaisse': '1000.00', 'honoraires_gestionnaire': honoraires,
        'autres_retenues': '0.00', 'montant_net_recu': montant_net,
        'motif_ecart': motif,
    }, follow_redirects=True)

class TestControleBloquantEcart:
    """Documentation retirée de la version publique."""

    def test_ecart_sans_motif_refuse_rien_en_base(self, contexte_versement, app_test):
        """Documentation retirée de la version publique."""
        resp = _post_versement(app_test, montant_net='900.00', motif='')
        html = resp.data.decode('utf-8')
        assert resp.status_code == 200
        assert 'doit être expliqué ou corrigé avant enregistrement' in html
        assert _nb_versements(contexte_versement) == 0

    def test_ecart_sans_motif_formulaire_reste_prerempli(self, contexte_versement, app_test):
        """Documentation retirée de la version publique."""
        resp = _post_versement(app_test, montant_net='900.00', motif='')
        html = resp.data.decode('utf-8')

        assert 'value="1000.00"' in html
        assert 'value="900.00"' in html

    def test_ecart_avec_motif_accepte(self, contexte_versement, app_test):
        """Documentation retirée de la version publique."""
        resp = _post_versement(app_test, montant_net='900.00',
                               motif='Régularisation ponctuelle')
        assert resp.status_code == 200
        assert 'enregistré' in resp.data.decode('utf-8')
        assert _nb_versements(contexte_versement) == 1
        conn = sqlite3.connect(contexte_versement)
        motif = conn.execute(
            "SELECT motif_ecart FROM versements_gestionnaire"
        ).fetchone()[0]
        conn.close()
        assert motif == 'Régularisation ponctuelle'

    def test_pas_ecart_sans_motif_accepte_sans_friction(self, contexte_versement, app_test):
        """Documentation retirée de la version publique."""
        resp = _post_versement(app_test, montant_net='910.00', motif='')
        html = resp.data.decode('utf-8')
        assert 'enregistré' in html
        assert 'doit être expliqué' not in html
        assert _nb_versements(contexte_versement) == 1

    def test_ecart_dans_tolerance_sans_motif_accepte(self, contexte_versement, app_test):
        """Documentation retirée de la version publique."""
        resp = _post_versement(app_test, montant_net='909.50', motif='')
        assert 'enregistré' in resp.data.decode('utf-8')
        assert _nb_versements(contexte_versement) == 1

    def test_modification_versement_historique_incoherent_exige_motif(
            self, contexte_versement, app_test):
        """Documentation retirée de la version publique."""

        conn = sqlite3.connect(contexte_versement)
        conn.execute("""
            INSERT INTO versements_gestionnaire
                (id_versement, id_bien, date_versement, loyer_brut_encaisse,
                 honoraires_gestionnaire, autres_retenues, montant_net_recu,
                 gestionnaire_nom, id_gestionnaire, notes, date_import, motif_ecart)
            VALUES ('VERS-HISTO', 'BIEN-BLQ', '2026-01-20', 100000, 9000, 0, 90000,
                    'Agence Blocage', 'GES-BLQ', '', '2026-01-20T10:00:00', '')
        """)
        conn.commit()
        conn.close()

        donnees_modif = {
            'id_bien': 'BIEN-BLQ', 'id_gestionnaire': 'GES-BLQ',
            'date_versement': '2026-01-20',
            'loyer_brut_encaisse': '1000.00', 'honoraires_gestionnaire': '90.00',
            'autres_retenues': '0.00', 'montant_net_recu': '900.00',
            'motif_ecart': '',
        }

        resp = app_test.post('/gestion-deleguee/versement/VERS-HISTO/modifier',
                             data=donnees_modif, follow_redirects=True)
        assert 'doit être expliqué ou corrigé avant enregistrement' in resp.data.decode('utf-8')
        conn = sqlite3.connect(contexte_versement)
        row = conn.execute(
            "SELECT motif_ecart, date_versement FROM versements_gestionnaire "
            "WHERE id_versement='VERS-HISTO'"
        ).fetchone()
        conn.close()
        assert row == ('', '2026-01-20')

        donnees_modif['motif_ecart'] = 'Écart historique vérifié sur CRG papier'
        resp = app_test.post('/gestion-deleguee/versement/VERS-HISTO/modifier',
                             data=donnees_modif, follow_redirects=True)
        assert 'mis à jour' in resp.data.decode('utf-8')
        conn = sqlite3.connect(contexte_versement)
        motif = conn.execute(
            "SELECT motif_ecart FROM versements_gestionnaire "
            "WHERE id_versement='VERS-HISTO'"
        ).fetchone()[0]
        conn.close()
        assert motif == 'Écart historique vérifié sur CRG papier'
