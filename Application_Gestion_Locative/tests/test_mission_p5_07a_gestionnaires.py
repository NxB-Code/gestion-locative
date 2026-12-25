"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.gestionnaires import (
    get_gestionnaires,
    get_gestionnaire,
    insert_gestionnaire,
    update_gestionnaire,
    delete_gestionnaire,
    get_biens_par_gestionnaire,
    get_gestionnaires_par_bien,
    get_gestionnaire_actuel_du_bien,
    lier_bien_gestionnaire,
    delier_bien_gestionnaire,
)
from db.documents import get_documents
from db.gestion_deleguee import (
    insert_versement_gestionnaire,
    update_versement_gestionnaire,
    get_versement_by_id,
)
from routes.gestionnaires import get_versements_gestionnaire_par_gest

@pytest.fixture
def bien_base(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute("""
        INSERT OR IGNORE INTO societes
            (id_societe, nom_societe, forme_juridique, archive)
        VALUES ('soc_g07', 'SCI G07', 'SCI IR', 0)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, type_lot, regime_location,
             surface_m2, loyer_hc_base, charges_base, archive, gestion_deleguee)
        VALUES ('bien_g07', 'soc_g07', '5 avenue Test, 75001 Paris',
                'Appartement', 'Vide', 45.0, 70000, 5000, 0, 1)
    """)
    conn.commit()
    conn.close()
    return 'bien_g07'

@pytest.fixture
def gestionnaire_actif(db_test):
    """Documentation retirée de la version publique."""
    donnees = {
        'nom': 'Agence Test SARL',
        'forme_juridique': 'SARL',
        'siret': '12345678900010',
        'telephone': '0123456789',
        'email': 'exemple12@example.invalid',
        'statut': 'Actif',
    }
    id_gest = insert_gestionnaire(donnees)
    return id_gest

class TestCreationGestionnaire:
    """Documentation retirée de la version publique."""

    def test_c1_creation_id_format_et_statut(self, db_test):
        """Documentation retirée de la version publique."""
        id_gest = insert_gestionnaire({'nom': 'Agence Nationale', 'statut': 'Actif'})
        assert id_gest.startswith('GES-'), f"Préfixe attendu GES-, obtenu : {id_gest}"
        assert len(id_gest) == 12, f"Format GES-XXXXXXXX (12 chars), obtenu : {id_gest}"
        row = get_gestionnaire(id_gest)
        assert row is not None
        assert row['nom'] == 'Agence Nationale'
        assert row['statut'] == 'Actif'

    def test_c2_rejet_sans_nom(self, db_test):
        """Documentation retirée de la version publique."""
        with pytest.raises(ValueError, match="nom"):
            insert_gestionnaire({'nom': '', 'statut': 'Actif'})

    def test_c2_rejet_nom_whitespace_seul(self, db_test):
        """Documentation retirée de la version publique."""
        with pytest.raises(ValueError, match="nom"):
            insert_gestionnaire({'nom': '   ', 'statut': 'Actif'})

class TestMajGestionnaire:
    """Documentation retirée de la version publique."""

    def test_c3_maj_nom_et_statut(self, db_test, gestionnaire_actif):
        """Documentation retirée de la version publique."""
        result = update_gestionnaire(gestionnaire_actif, {
            'nom': 'Nouveau Nom Agence',
            'statut': 'Inactif',
        })

        if isinstance(result, tuple):
            ok = result[0]
        else:
            ok = bool(result)
        assert ok
        row = get_gestionnaire(gestionnaire_actif)
        assert row['nom'] == 'Nouveau Nom Agence'
        assert row['statut'] == 'Inactif'

class TestSuppressionGestionnaire:
    """Documentation retirée de la version publique."""

    def test_c4_suppression_refusee_si_biens_actifs(self, db_test, gestionnaire_actif, bien_base):
        """Documentation retirée de la version publique."""
        lier_bien_gestionnaire(
            id_bien='bien_g07',
            id_gestionnaire=gestionnaire_actif,
            date_debut='2026-01-15',
            type_mandat='gestion_locative',
            notes='',
        )
        ok, msg = delete_gestionnaire(gestionnaire_actif)
        assert not ok
        assert msg

    def test_c5_suppression_autorisee_si_aucun_bien_actif(self, db_test):
        """Documentation retirée de la version publique."""
        id_gest = insert_gestionnaire({'nom': 'Agence Orpheline', 'statut': 'Actif'})
        ok, msg = delete_gestionnaire(id_gest)
        assert ok, f"Suppression échouée : {msg}"
        assert get_gestionnaire(id_gest) is None

class TestLiaisonsBienGestionnaire:
    """Documentation retirée de la version publique."""

    def test_c6_liaison_valide(self, db_test, gestionnaire_actif, bien_base):
        """Documentation retirée de la version publique."""
        ok = lier_bien_gestionnaire(
            id_bien='bien_g07',
            id_gestionnaire=gestionnaire_actif,
            date_debut='2026-03-01',
            type_mandat='gestion_locative',
            notes='Mandat principal',
        )
        assert ok
        biens = get_biens_par_gestionnaire(gestionnaire_actif, actifs_seulement=True)
        assert any(b['id_bien'] == 'bien_g07' for b in biens)

    def test_c7_rejet_date_avant_2026(self, db_test, gestionnaire_actif, bien_base):
        """Documentation retirée de la version publique."""
        with pytest.raises(ValueError, match="2026"):
            lier_bien_gestionnaire(
                id_bien='bien_g07',
                id_gestionnaire=gestionnaire_actif,
                date_debut='2025-12-31',
                type_mandat='gestion_locative',
                notes='',
            )

class TestResiliationMandat:
    """Documentation retirée de la version publique."""

    def test_c8_resiliation_conserve_ligne(self, db_test, gestionnaire_actif, bien_base):
        """Documentation retirée de la version publique."""
        lier_bien_gestionnaire(
            id_bien='bien_g07',
            id_gestionnaire=gestionnaire_actif,
            date_debut='2026-02-01',
            type_mandat='gestion_locative',
            notes='',
        )
        ok = delier_bien_gestionnaire(
            id_bien='bien_g07',
            id_gestionnaire=gestionnaire_actif,
            date_debut_mandat='2026-02-01',
            date_fin='2026-06-30',
        )
        assert ok

        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT date_fin_mandat FROM bien_gestionnaires "
            "WHERE id_bien=? AND id_gestionnaire=? AND date_debut_mandat=?",
            ('bien_g07', gestionnaire_actif, '2026-02-01')
        ).fetchone()
        conn.close()
        assert row is not None
        assert row['date_fin_mandat'] == '2026-06-30'

class TestGestionnaireActuelDuBien:
    """Documentation retirée de la version publique."""

    def test_c9_retourne_mandat_actif(self, db_test, gestionnaire_actif, bien_base):
        """Documentation retirée de la version publique."""
        lier_bien_gestionnaire(
            id_bien='bien_g07',
            id_gestionnaire=gestionnaire_actif,
            date_debut='2026-01-01',
            type_mandat='gestion_locative',
            notes='',
        )
        gest = get_gestionnaire_actuel_du_bien('bien_g07')
        assert gest is not None
        assert gest['id_gestionnaire'] == gestionnaire_actif

    def test_c10_retourne_none_si_aucun_mandat(self, db_test, bien_base):
        """Documentation retirée de la version publique."""

        result = get_gestionnaire_actuel_du_bien('bien_g07')
        assert result is None

    def test_c10_retourne_none_apres_resiliation(self, db_test, gestionnaire_actif, bien_base):
        """Documentation retirée de la version publique."""
        lier_bien_gestionnaire(
            id_bien='bien_g07',
            id_gestionnaire=gestionnaire_actif,
            date_debut='2026-01-01',
            type_mandat='gestion_locative',
            notes='',
        )
        delier_bien_gestionnaire(
            id_bien='bien_g07',
            id_gestionnaire=gestionnaire_actif,
            date_debut_mandat='2026-01-01',
            date_fin='2026-03-31',
        )
        result = get_gestionnaire_actuel_du_bien('bien_g07')
        assert result is None

class TestDocumentsPolymorphes:
    """Documentation retirée de la version publique."""

    def test_c11_get_documents_gestionnaire_liste_vide(self, db_test, gestionnaire_actif):
        """Documentation retirée de la version publique."""
        docs = get_documents(type_entite='gestionnaire', id_entite=gestionnaire_actif)
        assert isinstance(docs, list)
        assert docs == []

    def test_c11_get_documents_gestionnaire_avec_doc(self, db_test, gestionnaire_actif):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        conn.execute("""
            INSERT INTO documents
                (id_document, type_entite, id_entite, type_document,
                 nom_fichier, chemin_fichier, date_emission)
            VALUES ('DOC-TEST-01', 'gestionnaire', ?, 'Mandat de gestion',
                    'mandat.pdf', 'uploads/mandat.pdf', '2026-02-01')
        """, (gestionnaire_actif,))
        conn.commit()
        conn.close()

        docs = get_documents(type_entite='gestionnaire', id_entite=gestionnaire_actif)
        assert len(docs) == 1
        assert docs[0]['type_document'] == 'Mandat de gestion'

class TestSchemaMigration:
    """Documentation retirée de la version publique."""

    def test_c12_colonne_id_gestionnaire_existe(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        cur = conn.execute("PRAGMA table_info(versements_gestionnaire)")
        colonnes = [row[1] for row in cur.fetchall()]
        conn.close()
        assert 'id_gestionnaire' in colonnes, (
            f"Colonne id_gestionnaire absente. Colonnes trouvées : {colonnes}"
        )

    def test_c12bis_insert_versement_alimente_id_gestionnaire(self, db_test, bien_base, gestionnaire_actif):
        """Documentation retirée de la version publique."""
        data = {
            "id_bien": "bien_g07",
            "date_versement": "2026-03-01",
            "periode_debut": "2026-03-01",
            "periode_fin": "2026-03-31",
            "loyer_brut_encaisse": 70000,
            "honoraires_gestionnaire": 3500,
            "autres_retenues": 0,
            "montant_net_recu": 66500,
            "gestionnaire_nom": "Agence Test SARL",
            "id_gestionnaire": gestionnaire_actif,
        }
        id_versement = insert_versement_gestionnaire(data)

        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT id_gestionnaire FROM versements_gestionnaire WHERE id_versement = ?",
            (id_versement,),
        ).fetchone()
        conn.close()

        assert row is not None, "Versement introuvable après insert."
        assert row["id_gestionnaire"] is not None, (
            "id_gestionnaire est NULL après insert — ANO-01 non corrigé."
        )
        assert row["id_gestionnaire"] == gestionnaire_actif, (
            f"id_gestionnaire attendu '{gestionnaire_actif}', "
            f"obtenu '{row['id_gestionnaire']}'."
        )

    def test_c12ter_update_versement_preserve_id_gestionnaire(self, db_test, bien_base, gestionnaire_actif):
        """Documentation retirée de la version publique."""

        data = {
            "id_bien": "bien_g07",
            "date_versement": "2026-04-01",
            "periode_debut": "2026-04-01",
            "periode_fin": "2026-04-30",
            "loyer_brut_encaisse": 70000,
            "honoraires_gestionnaire": 3500,
            "autres_retenues": 0,
            "montant_net_recu": 66500,
            "gestionnaire_nom": "Agence Test SARL",
            "id_gestionnaire": gestionnaire_actif,
        }
        id_versement = insert_versement_gestionnaire(data)

        data_maj = dict(data)
        data_maj["notes"] = "Mise à jour test ANO-01"
        update_versement_gestionnaire(id_versement, data_maj)

        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT id_gestionnaire FROM versements_gestionnaire WHERE id_versement = ?",
            (id_versement,),
        ).fetchone()
        conn.close()

        assert row is not None, "Versement introuvable après update."
        assert row["id_gestionnaire"] is not None, (
            "id_gestionnaire est NULL après update — Bloc B ANO-01 non corrigé."
        )
        assert row["id_gestionnaire"] == gestionnaire_actif

    def test_c12quater_get_versements_par_gest_retourne_versement_lie(self, db_test, bien_base, gestionnaire_actif):
        """Documentation retirée de la version publique."""
        data = {
            "id_bien": "bien_g07",
            "date_versement": "2026-05-01",
            "periode_debut": "2026-05-01",
            "periode_fin": "2026-05-31",
            "loyer_brut_encaisse": 70000,
            "honoraires_gestionnaire": 3500,
            "autres_retenues": 0,
            "montant_net_recu": 66500,
            "gestionnaire_nom": "Agence Test SARL",
            "id_gestionnaire": gestionnaire_actif,
        }
        id_versement = insert_versement_gestionnaire(data)

        versements = get_versements_gestionnaire_par_gest(gestionnaire_actif)
        ids_trouves = [v["id_versement"] for v in versements]

        assert id_versement in ids_trouves, (
            f"Versement '{id_versement}' absent de get_versements_gestionnaire_par_gest "
            f"pour gestionnaire '{gestionnaire_actif}'. "
            f"Versements trouvés : {ids_trouves}. "
            "ANO-01 : id_gestionnaire non stocké en base."
        )

class TestFormatMontants:
    """Documentation retirée de la version publique."""

    def test_c13_forfait_stocke_en_centimes(self, db_test):
        """Documentation retirée de la version publique."""

        id_gest = insert_gestionnaire({
            'nom': 'Agence Forfait',
            'forfait_honoraires_centimes': 5000,
            'statut': 'Actif',
        })
        row = get_gestionnaire(id_gest)
        assert row['forfait_honoraires_centimes'] == 5000
        assert isinstance(row['forfait_honoraires_centimes'], int)

class TestFiltreActifs:
    """Documentation retirée de la version publique."""

    def test_c14_filtre_actifs_exclut_inactifs(self, db_test):
        """Documentation retirée de la version publique."""
        insert_gestionnaire({'nom': 'Actif A', 'statut': 'Actif'})
        id_inactif = insert_gestionnaire({'nom': 'Inactif B', 'statut': 'Inactif'})

        actifs = get_gestionnaires(actifs_seulement=True)
        ids_actifs = [g['id_gestionnaire'] for g in actifs]
        assert id_inactif not in ids_actifs

    def test_c14_filtre_desactive_inclut_tous(self, db_test):
        """Documentation retirée de la version publique."""
        id_inactif = insert_gestionnaire({'nom': 'Inactif C', 'statut': 'Inactif'})

        tous = get_gestionnaires(actifs_seulement=False)
        ids_tous = [g['id_gestionnaire'] for g in tous]
        assert id_inactif in ids_tous

class TestIbanSaisieManuelleGestionnaire:
    def _post_ajout(self, app_test, iban, nom='Agence IBAN Test'):
        return app_test.post('/gestionnaires/ajouter', data={
            'nom': nom, 'statut': 'Actif', 'iban': iban,
        }, follow_redirects=False)

    def _existe(self, db_path, nom):
        import sqlite3 as _sq
        conn = _sq.connect(db_path)
        row = conn.execute(
            "SELECT COUNT(*) FROM gestionnaires WHERE nom = ?", (nom,)
        ).fetchone()
        conn.close()
        return row[0] > 0

    def test_iban_mod97_invalide_refuse_rien_enregistre(self, app_test, db_test):
        resp = self._post_ajout(app_test, 'FR7699999000011234567890153',
                                nom='Agence KO mod97')
        assert resp.status_code == 200
        assert 'mod-97' in resp.get_data(as_text=True)
        assert not self._existe(db_test, 'Agence KO mod97')

    def test_iban_cle_rib_incoherente_refuse(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        resp = self._post_ajout(app_test, 'FR7599998000010000000000707',
                                nom='Agence KO cleRIB')
        assert resp.status_code == 200
        assert 'clé RIB' in resp.get_data(as_text=True)
        assert not self._existe(db_test, 'Agence KO cleRIB')

    def test_iban_francais_valide_enregistre_sans_bruit(self, app_test, db_test):
        resp = self._post_ajout(app_test, 'FR76 9999 9000 0112 3456 7890 152',
                                nom='Agence OK FR')
        assert resp.status_code == 302
        assert self._existe(db_test, 'Agence OK FR')

    def test_iban_etranger_valide_accepte_avec_avertissement(self, app_test, db_test):
        resp = app_test.post('/gestionnaires/ajouter', data={
            'nom': 'Agence DE', 'statut': 'Actif',
            'iban': 'DE89370400440532013000',
        }, follow_redirects=True)
        assert resp.status_code == 200
        assert 'non français' in resp.get_data(as_text=True)
        assert self._existe(db_test, 'Agence DE')

    def test_iban_vide_toujours_accepte(self, app_test, db_test):
        resp = self._post_ajout(app_test, '', nom='Agence sans IBAN')
        assert resp.status_code == 302
        assert self._existe(db_test, 'Agence sans IBAN')

    def test_iban_fr_tronque_mod97_valide_refuse(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        resp = self._post_ajout(app_test, 'FR789999900001123456789018',
                                nom='Agence KO tronque')
        assert resp.status_code == 200
        assert 'longueur' in resp.get_data(as_text=True)
        assert not self._existe(db_test, 'Agence KO tronque')

    def test_iban_monegasque_valide_accepte_avec_avertissement_exact(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        resp = app_test.post('/gestionnaires/ajouter', data={
            'nom': 'Agence MC', 'statut': 'Actif',
            'iban': 'MC5899999000011234567890152',
        }, follow_redirects=True)
        assert resp.status_code == 200
        corps = resp.get_data(as_text=True)
        assert 'monégasque' in corps and 'vérifiées' in corps
        assert self._existe(db_test, 'Agence MC')
