"""Documentation retirée de la version publique."""
import os
import sqlite3
import sys

import pytest

_APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

def _insert_fixtures_p5_07l(db_path: str):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute(
        "INSERT INTO societes (id_societe, nom_societe, forme_juridique, archive) "
        "VALUES ('SOC_L1', 'Soc P507l', 'SCI IS', 0)"
    )

    cur.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, "
        " surface_m2, loyer_hc_base, archive) "
        "VALUES ('BIEN_L1', 'SOC_L1', '12 rue Test, 75001 Paris', "
        "        50, 70000, 0)"
    )

    cur.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, archive) "
        "VALUES ('LOC_L1', 'Tenant Test', 'BIEN_L1', 0)"
    )

    cur.execute(
        "INSERT INTO syndics (id_syndic, nom, statut) "
        "VALUES ('SYN_L1', 'Cabinet TestSyndic', 'Actif')"
    )
    cur.execute(
        "INSERT INTO bien_syndics (id_bien, id_syndic, date_debut, date_fin) "
        "VALUES ('BIEN_L1', 'SYN_L1', '2026-01-01', '')"
    )

    cur.execute(
        "INSERT INTO gestionnaires (id_gestionnaire, nom, statut) "
        "VALUES ('GES_L1', 'AgenceTestGest', 'Actif')"
    )
    cur.execute(
        "INSERT INTO bien_gestionnaires (id_bien, id_gestionnaire, "
        "date_debut_mandat, date_fin_mandat) "
        "VALUES ('BIEN_L1', 'GES_L1', '2026-01-01', '')"
    )

    cur.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, total_decompte_syndic, "
        " charges_appelees, charges_reelles, ecart, statut, "
        " date_envoi_decompte, id_syndic, id_gestionnaire, "
        " statut_rapprochement, archive) "
        "VALUES ('REG_L1', 2026, 'LOC_L1', 120000, 100000, 120000, 20000, "
        "        'A regulariser', '2026-03-15', 'SYN_L1', 'GES_L1', "
        "        'non_rapproche', 0)"
    )

    cur.execute(
        "INSERT INTO flux_financiers "
        "(id_transaction, mois_facturation, id_locataire, total_appele, "
        " loyer_hc_appele, charges_appelees, total_encaisse_reel, "
        " statut_paiement, archive) "
        "VALUES ('FF_L1', '2026-03', 'LOC_L1', 80000, 70000, 10000, 0, "
        "        'En attente', 0)"
    )

    cur.execute(
        "INSERT INTO depenses "
        "(id_depense, date_depense, categorie, libelle, montant, "
        " id_societe, id_bien, fournisseur, reference, archive) "
        "VALUES ('DEP_AF1', '2026-03-20', 'Charges de copropriete', "
        "        'Appel de fonds T1 2026', 50000, 'SOC_L1', 'BIEN_L1', "
        "        'Cabinet TestSyndic', 'AF-T1-2026', 0)"
    )

    cur.execute(
        "INSERT INTO versements_gestionnaire "
        "(id_versement, id_bien, id_locataire, date_versement, "
        " loyer_brut_encaisse, honoraires_gestionnaire, montant_net_recu, "
        " gestionnaire_nom) "
        "VALUES ('VG_L1', 'BIEN_L1', 'LOC_L1', '2026-03-25', "
        "        80000, 8000, 72000, 'AgenceTestGest')"
    )

    cur.execute(
        "INSERT INTO releve_bancaire "
        "(id_ligne, date_operation, libelle, montant, sens, statut) "
        "VALUES ('RB_CR1', '2026-03-05', 'VIR LOYER LOC_L1', 80000, "
        "        'credit', 'Non rapproche')"
    )

    cur.execute(
        "INSERT INTO releve_bancaire "
        "(id_ligne, date_operation, libelle, montant, sens, statut) "
        "VALUES ('RB_DB1', '2026-03-22', 'VIR Cabinet TestSyndic AF', "
        "        -50000, 'debit', 'Non rapproche')"
    )

    cur.execute(
        "INSERT INTO documents "
        "(id_document, type_entite, id_entite, type_document, nom_fichier, "
        " date_emission) "
        "VALUES ('DOC_L1', 'bien', 'BIEN_L1', 'quittance', 'quittance.pdf', "
        "        '2026-03-10')"
    )
    conn.commit()
    conn.close()

    return {
        'id_societe':    'SOC_L1',
        'id_bien':       'BIEN_L1',
        'id_locataire':  'LOC_L1',
        'id_syndic':     'SYN_L1',
        'id_gestionnaire': 'GES_L1',
        'id_reg':        'REG_L1',
        'id_transaction': 'FF_L1',
        'id_depense':    'DEP_AF1',
        'id_versement':  'VG_L1',
        'id_ligne_credit': 'RB_CR1',
        'id_ligne_debit':  'RB_DB1',
        'id_document':   'DOC_L1',
    }

@pytest.fixture
def db_p5_07l(db_test):
    """Documentation retirée de la version publique."""
    ids = _insert_fixtures_p5_07l(db_test)
    return db_test, ids

class TestSchemaTypeOrigine:
    """Documentation retirée de la version publique."""

    def test_k1_colonne_type_origine_presente(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        try:
            cols = [r[1] for r in conn.execute(
                "PRAGMA table_info(rapprochements)"
            ).fetchall()]
            assert 'type_origine' in cols, (
                f"Colonne type_origine absente : {cols}"
            )
        finally:
            conn.close()

    def test_k1_default_value_regularisation(self, db_test):
        """Documentation retirée de la version publique."""
        ids = _insert_fixtures_p5_07l(db_test)
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute(
                "INSERT INTO rapprochements "
                "(id_origine, type_flux, id_flux, montant_centimes) "
                "VALUES (?, 'flux_financier', 'X1', 1000)",
                (ids['id_reg'],)
            )
            conn.commit()
            row = conn.execute(
                "SELECT type_origine FROM rapprochements "
                "WHERE id_origine = ? AND id_flux = 'X1'",
                (ids['id_reg'],)
            ).fetchone()
            assert row is not None
            assert row['type_origine'] == 'regularisation'
        finally:
            conn.close()

    def test_k2_index_type_origine_present(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        try:
            rows = conn.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='index' AND name='idx_rappr_type_origine'"
            ).fetchall()
            assert len(rows) == 1, (
                "INDEX idx_rappr_type_origine introuvable dans sqlite_master"
            )
        finally:
            conn.close()

class TestRetroCompatP5_07i:
    """Documentation retirée de la version publique."""

    def test_creer_rapprochement_via_wrapper_historique(self, db_p5_07l):
        """Documentation retirée de la version publique."""
        db_path, ids = db_p5_07l
        from db.rapprochement_regularisation import creer_rapprochement

        rid = creer_rapprochement(
            id_reg=ids['id_reg'],
            type_flux='flux_financier',
            id_flux=ids['id_transaction'],
            montant_centimes=80000,
            methode='manuel',
            score=80,
            notes='retro 07i',
        )
        assert isinstance(rid, int) and rid > 0

    def test_get_rapprochements_par_regularisation_voit_seulement_regul(
            self, db_p5_07l):
        """Documentation retirée de la version publique."""
        db_path, ids = db_p5_07l
        from db.rapprochement_regularisation import (
            creer_rapprochement_generique, get_rapprochements_par_regularisation,
        )

        creer_rapprochement_generique(
            type_origine='regularisation',
            id_origine=ids['id_reg'],
            type_flux='depense',
            id_flux=ids['id_depense'],
            montant_centimes=50000,
        )

        creer_rapprochement_generique(
            type_origine='appel_fonds_syndic',
            id_origine=ids['id_depense'],
            type_flux='releve_bancaire',
            id_flux=ids['id_ligne_debit'],
            montant_centimes=50000,
        )
        result = get_rapprochements_par_regularisation(ids['id_reg'])
        assert len(result) == 1
        assert result[0]['type_origine'] == 'regularisation'

    def test_supprimer_rapprochement_par_id_fonctionne(self, db_p5_07l):
        """Documentation retirée de la version publique."""
        db_path, ids = db_p5_07l
        from db.rapprochement_regularisation import (
            creer_rapprochement, supprimer_rapprochement,
        )
        rid = creer_rapprochement(
            id_reg=ids['id_reg'],
            type_flux='depense',
            id_flux=ids['id_depense'],
            montant_centimes=50000,
        )
        assert supprimer_rapprochement(rid) is True

        assert supprimer_rapprochement(rid) is False

class TestEngineFactorise:
    """Documentation retirée de la version publique."""

    def test_engine_module_importable(self):
        """Documentation retirée de la version publique."""
        from services.rapprochement_engine import (
            calculer_score, SCORE_SEUIL, TYPES_FLUX_VALIDES,
            TYPES_ORIGINE_VALIDES,
        )
        assert callable(calculer_score)
        assert SCORE_SEUIL == 70
        assert len(TYPES_FLUX_VALIDES) == 5
        assert len(TYPES_ORIGINE_VALIDES) == 5

    def test_k19_regression_numerique_scoring_regul(self, db_p5_07l):
        """Documentation retirée de la version publique."""
        db_path, ids = db_p5_07l
        from db.rapprochement_regularisation import calculer_score

        regul = {
            'id_reg':                ids['id_reg'],
            'total_decompte_syndic': 50000,
            'date_envoi_decompte':   '2026-03-15',
            'id_locataire':          'LOC_L1',
            'id_syndic':             None,
            'id_gestionnaire':       None,
            'notes':                 '',
        }
        flux_proche = {
            'id_depense':   ids['id_depense'],
            'date_depense': '2026-03-20',
            'libelle':      'Quelque chose sans rapport',
            'fournisseur':  '',
            'reference':    '',
            'montant':      50000,
            'id_bien':      '',
        }
        score = calculer_score(regul, flux_proche, 'depense')

        assert score == 65, f"Regression scoring : score={score} attendu 65"

    def test_k3_engine_score_3_args_identique_a_4_args(self, db_p5_07l):
        """Documentation retirée de la version publique."""
        db_path, ids = db_p5_07l
        from services.rapprochement_engine import (
            calculer_score, calculer_score_regul,
        )
        regul = {
            'id_reg':                ids['id_reg'],
            'total_decompte_syndic': 50000,
            'date_envoi_decompte':   '2026-03-15',
            'id_locataire':          'LOC_L1',
            'id_syndic':             None,
            'id_gestionnaire':       None,
            'notes':                 '',
        }
        flux = {
            'id_depense':   ids['id_depense'],
            'date_depense': '2026-03-20',
            'libelle':      'Quelque chose',
            'fournisseur':  '',
            'reference':    '',
            'montant':      50000,
            'id_bien':      '',
        }
        s3 = calculer_score_regul(regul, flux, 'depense')
        s4 = calculer_score(regul, 'regularisation', flux, 'depense')
        assert s3 == s4

    def test_k3_engine_supporte_type_origine_inconnu(self):
        """Documentation retirée de la version publique."""
        from services.rapprochement_engine import calculer_score
        assert calculer_score({}, 'inconnu', {}, 'depense') == 0

class TestProposerPourOrigine:
    """Documentation retirée de la version publique."""

    def test_k4_regularisation(self, db_p5_07l):
        """Documentation retirée de la version publique."""
        db_path, ids = db_p5_07l
        from services.rapprochement_propositions import proposer_pour_origine
        result = proposer_pour_origine('regularisation', ids['id_reg'])
        assert isinstance(result, list)

    def test_k4_flux_loyer_attendu(self, db_p5_07l):
        """Documentation retirée de la version publique."""
        db_path, ids = db_p5_07l
        from services.rapprochement_propositions import proposer_pour_origine
        result = proposer_pour_origine('flux_loyer_attendu', ids['id_transaction'])
        assert isinstance(result, list)

        for c in result:
            assert c['score'] >= 70

    def test_k4_appel_fonds_syndic(self, db_p5_07l):
        """Documentation retirée de la version publique."""
        db_path, ids = db_p5_07l
        from services.rapprochement_propositions import proposer_pour_origine
        result = proposer_pour_origine('appel_fonds_syndic', ids['id_depense'])

        assert any(
            c['type_flux'] == 'releve_bancaire' and c['id_flux'] == ids['id_ligne_debit']
            for c in result
        ), f"Candidat releve_bancaire debit attendu, recu : {result}"

    def test_k4_honoraires_gestionnaire(self, db_p5_07l):
        """Documentation retirée de la version publique."""
        db_path, ids = db_p5_07l
        from services.rapprochement_propositions import proposer_pour_origine
        result = proposer_pour_origine('honoraires_gestionnaire', ids['id_versement'])
        assert isinstance(result, list)
        for c in result:
            assert c['score'] >= 70

    def test_k4_document(self, db_p5_07l):
        """Documentation retirée de la version publique."""
        db_path, ids = db_p5_07l
        from services.rapprochement_propositions import proposer_pour_origine
        result = proposer_pour_origine('document', ids['id_document'])
        assert isinstance(result, list)

class TestRouteGenerique:
    """Documentation retirée de la version publique."""

    def test_k6_get_route_generique_regularisation_http_200(self, app_test):
        """Documentation retirée de la version publique."""
        ids = _insert_fixtures_p5_07l(_get_db_path_from_app_test(app_test))
        resp = app_test.get(
            f"/rapprochement/regularisation/{ids['id_reg']}"
        )
        assert resp.status_code == 200

    def test_k6_get_route_generique_appel_fonds_syndic_http_200(self, app_test):
        """Documentation retirée de la version publique."""
        ids = _insert_fixtures_p5_07l(_get_db_path_from_app_test(app_test))
        resp = app_test.get(
            f"/rapprochement/appel_fonds_syndic/{ids['id_depense']}"
        )
        assert resp.status_code == 200

    def test_k6_get_type_origine_invalide_404(self, app_test):
        """Documentation retirée de la version publique."""
        resp = app_test.get("/rapprochement/inconnu/X1")
        assert resp.status_code == 404

    def test_k7_post_proposer_retourne_json(self, app_test):
        """Documentation retirée de la version publique."""
        ids = _insert_fixtures_p5_07l(_get_db_path_from_app_test(app_test))
        resp = app_test.post(
            f"/rapprochement/regularisation/{ids['id_reg']}/proposer"
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert 'candidats' in data
        assert isinstance(data['candidats'], list)

class TestAliasRegulPluriel:
    """Documentation retirée de la version publique."""

    def test_k9_alias_redirige_302(self, app_test):
        """Documentation retirée de la version publique."""
        ids = _insert_fixtures_p5_07l(_get_db_path_from_app_test(app_test))
        resp = app_test.get(
            f"/regularisations/{ids['id_reg']}/rapprochement",
            follow_redirects=False,
        )
        assert resp.status_code in (301, 302)

    def test_k9_alias_aboutit_200_avec_follow_redirects(self, app_test):
        """Documentation retirée de la version publique."""
        ids = _insert_fixtures_p5_07l(_get_db_path_from_app_test(app_test))
        resp = app_test.get(
            f"/regularisations/{ids['id_reg']}/rapprochement",
            follow_redirects=True,
        )
        assert resp.status_code == 200

class TestUIComptabiliteControle:
    """Documentation retirée de la version publique."""

    def test_k10_section_b_bouton_loyer_attendu(self, app_test):
        """Documentation retirée de la version publique."""
        ids = _insert_fixtures_p5_07l(_get_db_path_from_app_test(app_test))
        resp = app_test.get(f"/comptabilite-controle?id_societe={ids['id_societe']}&annee=2026")
        assert resp.status_code == 200
        body = resp.data.decode('utf-8')

        assert '/rapprochement/flux_loyer_attendu/' in body, (
            "Bouton Rapprocher (flux_loyer_attendu) absent dans section B."
        )

    def test_k10_section_c_bouton_appel_fonds_syndic(self, app_test):
        """Documentation retirée de la version publique."""
        ids = _insert_fixtures_p5_07l(_get_db_path_from_app_test(app_test))
        resp = app_test.get(f"/comptabilite-controle?id_societe={ids['id_societe']}&annee=2026")
        assert resp.status_code == 200
        body = resp.data.decode('utf-8')
        assert '/rapprochement/appel_fonds_syndic/' in body, (
            "Bouton Rapprocher (appel_fonds_syndic) absent dans section C."
        )

    def test_k10_section_d_bouton_honoraires_gestionnaire(self, app_test):
        """Documentation retirée de la version publique."""
        ids = _insert_fixtures_p5_07l(_get_db_path_from_app_test(app_test))
        resp = app_test.get(f"/comptabilite-controle?id_societe={ids['id_societe']}&annee=2026")
        assert resp.status_code == 200
        body = resp.data.decode('utf-8')
        assert '/rapprochement/honoraires_gestionnaire/' in body, (
            "Bouton Rapprocher (honoraires_gestionnaire) absent dans section D."
        )

class TestInvariants:
    """Documentation retirée de la version publique."""

    def test_k18_engine_module_aucun_insert_update_delete(self):
        """Documentation retirée de la version publique."""
        from services import rapprochement_engine
        path = rapprochement_engine.__file__
        with open(path, 'r', encoding='utf-8') as f:
            source = f.read().upper()

        for pattern in ('INSERT INTO', 'UPDATE ', 'DELETE FROM'):

            lignes_source = source.splitlines()
            for ligne in lignes_source:

                ligne_strip = ligne.lstrip()
                if ligne_strip.startswith('#'):
                    continue
                if pattern in ligne and 'EXECUTE' in ligne:
                    pytest.fail(
                        f"engine contient un appel SQL d'ecriture : {ligne.strip()}"
                    )

    def test_k17_propositions_module_lecture_seule(self):
        """Documentation retirée de la version publique."""
        from services import rapprochement_propositions
        path = rapprochement_propositions.__file__
        with open(path, 'r', encoding='utf-8') as f:
            source = f.read().upper()
        for pattern in ('INSERT INTO', 'UPDATE RAPPROCHEMENT_', 'DELETE FROM'):
            for ligne in source.splitlines():
                if ligne.lstrip().startswith('#'):
                    continue
                if pattern in ligne and ('EXECUTE' in ligne or 'CONN.' in ligne):
                    pytest.fail(
                        f"propositions contient un appel SQL d'ecriture : {ligne.strip()}"
                    )

def _recreer_table_avec_fk_heritee(db_path: str):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("DROP TABLE IF EXISTS rapprochement_regularisation_flux")

        conn.execute("""
            CREATE TABLE rapprochement_regularisation_flux (
                id_rapprochement    INTEGER PRIMARY KEY AUTOINCREMENT,
                id_reg              TEXT NOT NULL REFERENCES regularisations_charges(id_reg) ON UPDATE CASCADE,
                type_flux           TEXT NOT NULL,
                id_flux             TEXT NOT NULL,
                montant_centimes    INTEGER NOT NULL DEFAULT 0,
                statut              TEXT NOT NULL DEFAULT 'rapprochement_propose',
                methode             TEXT NOT NULL DEFAULT 'manuel',
                score_confiance     INTEGER DEFAULT 0,
                notes               TEXT DEFAULT '',
                date_rapprochement  TEXT DEFAULT '',
                type_origine        TEXT NOT NULL DEFAULT 'regularisation',
                UNIQUE (id_reg, type_flux, id_flux)
            )
        """)
        conn.commit()
    finally:
        conn.close()

class TestCorrectionFKHeritee:
    """Documentation retirée de la version publique."""

    def test_fk_heritee_absente_apres_correction(self, db_test):
        """Documentation retirée de la version publique."""
        from db import core as db_core

        _recreer_table_avec_fk_heritee(db_test)

        conn = sqlite3.connect(db_test)
        try:
            fks = conn.execute(
                "PRAGMA foreign_key_list(rapprochement_regularisation_flux)"
            ).fetchall()
            a_fk = any(fk[2] == 'regularisations_charges' and fk[3] == 'id_reg'
                       for fk in fks)
            assert a_fk, "Setup invalide : la FK heritee aurait du etre presente."
        finally:
            conn.close()

        conn = sqlite3.connect(db_test)
        try:
            db_core._migrate(conn)
            conn.commit()
        finally:
            conn.close()

        conn = sqlite3.connect(db_test)
        try:
            fks = conn.execute(
                "PRAGMA foreign_key_list(rapprochements)"
            ).fetchall()
            a_fk_apres = any(
                fk[2] == 'regularisations_charges'
                for fk in fks
            )
            assert not a_fk_apres, (
                f"FK heritee toujours presente apres _migrate : {[dict(zip(['id','seq','table','from','to','on_update','on_delete','match'], fk)) for fk in fks]}"
            )

            indexes = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='index' AND tbl_name='rapprochements'"
            ).fetchall()}
            for idx in ('idx_rappr_origine', 'idx_rappr_flux',
                        'idx_rappr_statut', 'idx_rappr_type_origine'):
                assert idx in indexes, (
                    f"INDEX {idx} absent apres recopie : {indexes}"
                )
        finally:
            conn.close()

    def test_insert_non_regul_reussit_avec_fk_on(self, db_test):
        """Documentation retirée de la version publique."""
        from db import core as db_core

        _recreer_table_avec_fk_heritee(db_test)

        ids = _insert_fixtures_p5_07l(db_test)

        conn = sqlite3.connect(db_test)
        try:
            db_core._migrate(conn)
            conn.commit()
        finally:
            conn.close()

        conn = sqlite3.connect(db_test)
        try:
            conn.execute("PRAGMA foreign_keys = ON")

            conn.execute(
                "INSERT INTO rapprochements "
                "(id_origine, type_flux, id_flux, montant_centimes, type_origine) "
                "VALUES (?, 'flux_financier', 'X1', 70000, 'flux_loyer_attendu')",
                (ids['id_transaction'],)
            )
            conn.commit()
            row = conn.execute(
                "SELECT type_origine, id_origine FROM rapprochements "
                "WHERE id_flux = 'X1'"
            ).fetchone()
            assert row is not None
            assert row[0] == 'flux_loyer_attendu'
            assert row[1] == ids['id_transaction']
        finally:
            conn.close()

    def test_4_types_non_regul_inserent_avec_fk_on(self, db_test):
        """Documentation retirée de la version publique."""
        from db import core as db_core

        _recreer_table_avec_fk_heritee(db_test)
        ids = _insert_fixtures_p5_07l(db_test)

        conn = sqlite3.connect(db_test)
        try:
            db_core._migrate(conn)
            conn.commit()
        finally:
            conn.close()

        cas = [
            ('flux_loyer_attendu',     ids['id_transaction'], 'flux_financier',  'F1'),
            ('appel_fonds_syndic',     ids['id_depense'],     'depense',         'D1'),
            ('honoraires_gestionnaire', ids['id_versement'],  'versement_gestionnaire', 'V1'),
            ('document',                ids['id_document'],   'document',        'X1'),
        ]
        conn = sqlite3.connect(db_test)
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            for type_origine, id_origine, type_flux, id_flux in cas:
                conn.execute(
                    "INSERT INTO rapprochements "
                    "(id_origine, type_flux, id_flux, montant_centimes, type_origine) "
                    "VALUES (?, ?, ?, 50000, ?)",
                    (id_origine, type_flux, id_flux, type_origine)
                )
            conn.commit()
            count = conn.execute(
                "SELECT COUNT(*) FROM rapprochements "
                "WHERE type_origine != 'regularisation'"
            ).fetchone()[0]
            assert count == 4, f"4 lignes non-regul attendues, trouvees : {count}"
        finally:
            conn.close()

def _get_db_path_from_app_test(app_test):
    """Documentation retirée de la version publique."""
    from db import core as db_core
    return db_core.DB_PATH
