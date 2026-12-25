"""Documentation retirée de la version publique."""
import sqlite3

def _seed_locataire_sortie(db_path, id_locataire="LOC_R3", id_bien="BIEN_R3",
                            depot_garantie=100000):
    conn = sqlite3.connect(db_path)
    conn.execute("""
        INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive)
        VALUES ('SOC_R3', 'SCI Garde R3', 0)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, loyer_hc_base,
             charges_base, surface_m2, statut_bien, archive)
        VALUES (?, 'SOC_R3', '3 rue de la Garde', 80000,
                5000, 45.0, 'Loué', 0)
    """, (id_bien,))
    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, charges_actuelles)
        VALUES (?, 'Locataire Garde R3', ?, '2025-01-01', '',
                'Actif', 80000, 5000, ?, 80000, 5000)
    """, (id_locataire, id_bien, depot_garantie))
    conn.commit()
    conn.close()
    return id_locataire, id_bien

def _post_sortie(client, id_locataire, dg_montant, dg_loyers=0,
                  dg_degradations=0, dg_nettoyage=0, dg_autres=0,
                  extra=None):
    data = {
        "date_sortie": "2026-05-02",
        "dg_montant": dg_montant,
        "dg_loyers": dg_loyers,
        "dg_degradations": dg_degradations,
        "dg_nettoyage": dg_nettoyage,
        "dg_autres": dg_autres,
        "statut_dg": "En cours",
        "remise_cles": "2026-05-02",
        "notes_edl": "RAS",
        "exception_edl_sortie": "on",
        "exception_edl_note": "EDL papier signe, numerisation en attente.",
    }
    if extra:
        data.update(extra)
    return client.post(f"/locataires/{id_locataire}/sortie", data=data)

class TestGardeSurRetenueSortie:
    def test_r3_1_deductions_superieures_au_depot_bloquees(
            self, app_test, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        monkeypatch.setattr(
            "db.loyers.calculer_charges_reelles",
            lambda *_a, **_k: {"ecart": 0},
        )
        id_locataire, id_bien = _seed_locataire_sortie(
            db_test, depot_garantie=100000)

        response = _post_sortie(
            app_test, id_locataire,
            dg_montant="1000.00",
            dg_loyers="500.00", dg_degradations="500.00",
            dg_nettoyage="300.00", dg_autres="200.00")

        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert "Vérifiez les montants" in html

        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        nb_rest = conn.execute(
            "SELECT COUNT(*) FROM restitutions_dg WHERE id_locataire=?",
            (id_locataire,)).fetchone()[0]
        loc = conn.execute(
            "SELECT statut_locataire FROM locataires WHERE id_locataire=?",
            (id_locataire,)).fetchone()
        bien = conn.execute(
            "SELECT statut_bien FROM biens WHERE id_bien=?",
            (id_bien,)).fetchone()
        conn.close()

        assert nb_rest == 0
        assert loc["statut_locataire"] == "Actif"
        assert bien["statut_bien"] == "Loué"

    def test_r3_2_limite_exacte_deductions_egales_au_depot_enregistree(
            self, app_test, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        monkeypatch.setattr(
            "db.loyers.calculer_charges_reelles",
            lambda *_a, **_k: {"ecart": 0},
        )
        id_locataire, _id_bien = _seed_locataire_sortie(
            db_test, id_locataire="LOC_R3_2", id_bien="BIEN_R3_2",
            depot_garantie=100000)

        response = _post_sortie(
            app_test, id_locataire,
            dg_montant="1000.00", dg_loyers="1000.00")

        assert response.status_code == 302
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        rest = conn.execute(
            "SELECT montant_restitue FROM restitutions_dg WHERE id_locataire=?",
            (id_locataire,)).fetchone()
        loc = conn.execute(
            "SELECT statut_locataire FROM locataires WHERE id_locataire=?",
            (id_locataire,)).fetchone()
        conn.close()
        assert rest["montant_restitue"] == 0
        assert loc["statut_locataire"] == "Sorti"

    def test_r3_3_nominal_deductions_inferieures_au_depot(
            self, app_test, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        monkeypatch.setattr(
            "db.loyers.calculer_charges_reelles",
            lambda *_a, **_k: {"ecart": 0},
        )
        id_locataire, _id_bien = _seed_locataire_sortie(
            db_test, id_locataire="LOC_R3_3", id_bien="BIEN_R3_3",
            depot_garantie=100000)

        response = _post_sortie(
            app_test, id_locataire,
            dg_montant="1000.00", dg_degradations="400.00")

        assert response.status_code == 302
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        rest = conn.execute(
            "SELECT montant_restitue FROM restitutions_dg WHERE id_locataire=?",
            (id_locataire,)).fetchone()
        conn.close()
        assert rest["montant_restitue"] == 60000

    def test_r3_4_depot_nul_deductions_positives_bloquees(
            self, app_test, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        monkeypatch.setattr(
            "db.loyers.calculer_charges_reelles",
            lambda *_a, **_k: {"ecart": 0},
        )
        id_locataire, _id_bien = _seed_locataire_sortie(
            db_test, id_locataire="LOC_R3_4", id_bien="BIEN_R3_4",
            depot_garantie=0)

        response = _post_sortie(
            app_test, id_locataire,
            dg_montant="0.00", dg_autres="50.00")

        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert "Vérifiez les montants" in html
        conn = sqlite3.connect(db_test)
        nb_rest = conn.execute(
            "SELECT COUNT(*) FROM restitutions_dg WHERE id_locataire=?",
            (id_locataire,)).fetchone()[0]
        conn.close()
        assert nb_rest == 0

    def test_r3_5_avertissement_js_present_sur_le_formulaire(
            self, app_test, db_test):
        """Documentation retirée de la version publique."""
        id_locataire, _id_bien = _seed_locataire_sortie(
            db_test, id_locataire="LOC_R3_5", id_bien="BIEN_R3_5")

        response = app_test.get(f"/locataires/{id_locataire}/sortie")

        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert 'id="dg_warning"' in html
        assert "créance distincte" in html
