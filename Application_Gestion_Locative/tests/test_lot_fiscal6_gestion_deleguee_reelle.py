"""Documentation retirée de la version publique."""
import sqlite3

from flask import Flask

from routes import fiscal

def _inserer_societe(conn, id_societe, regime="LMNP"):
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal) "
        "VALUES (?, ?, ?)",
        (id_societe, f"Société {id_societe}", regime),
    )

def _inserer_bien_gestion_deleguee(conn, id_societe, suffixe,
                                    loyer_garanti=100000, commission_pct=10.0):
    """Documentation retirée de la version publique."""
    id_bien = f"bien-{suffixe}"
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base,
                surface_m2, archive, gestion_deleguee, gestionnaire_nom,
                gestionnaire_loyer_garanti, gestionnaire_commission_pct)
           VALUES (?, ?, ?, 450000, 50000, 60.0, 0, 1, 'Exploitant Test', ?, ?)""",
        (id_bien, id_societe, f"1 rue {suffixe}", loyer_garanti, commission_pct),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail)
           VALUES (?, ?, ?, '2025-01-01', 'Actif', 450000)""",
        (f"loc-{suffixe}", f"Locataire {suffixe}", id_bien),
    )
    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                charges_appelees, total_appele, total_encaisse_reel,
                statut_paiement, archive)
           VALUES (?, '2026-01', ?, 450000, 50000, 500000, 500000, 'Soldé', 0)""",
        (f"FLX-{suffixe}", f"loc-{suffixe}"),
    )
    return id_bien

def _inserer_versement(conn, id_versement, id_bien, date_versement,
                        loyer_brut_encaisse, honoraires_gestionnaire,
                        autres_retenues=0, montant_net_recu=None):
    if montant_net_recu is None:
        montant_net_recu = loyer_brut_encaisse - honoraires_gestionnaire - autres_retenues
    conn.execute(
        """INSERT OR IGNORE INTO versements_gestionnaire
               (id_versement, id_bien, date_versement, loyer_brut_encaisse,
                honoraires_gestionnaire, autres_retenues, montant_net_recu,
                gestionnaire_nom, date_import)
           VALUES (?, ?, ?, ?, ?, ?, ?, 'Exploitant Test', '2026-01-01T10:00:00')""",
        (id_versement, id_bien, date_versement, loyer_brut_encaisse,
         honoraires_gestionnaire, autres_retenues, montant_net_recu),
    )

def _fiscal_kwargs(monkeypatch, societe, annee=2026):
    """Documentation retirée de la version publique."""
    app = Flask(__name__)
    app.secret_key = "cle-test-lf6"
    app.register_blueprint(fiscal.bp)
    captured = {}

    def fake_render_template(template_name, **kwargs):
        captured["template"] = template_name
        captured["kwargs"] = kwargs
        return ""

    monkeypatch.setattr(fiscal, "render_template", fake_render_template)
    with app.test_request_context(f"/fiscal?societe={societe}&annee={annee}"):
        fiscal.fiscal_synthese()
    assert captured["template"] == "fiscal_synthese.html"
    return captured["kwargs"]

def test_versements_reels_priment_et_ecart_averti(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "LF6-REEL")
    id_bien = _inserer_bien_gestion_deleguee(
        conn, "LF6-REEL", "reel", loyer_garanti=100000, commission_pct=10.0,
    )
    _inserer_versement(conn, "VERS-REEL-1", id_bien, "2026-02-10",
                        loyer_brut_encaisse=95000, honoraires_gestionnaire=9500,
                        autres_retenues=500)
    _inserer_versement(conn, "VERS-REEL-2", id_bien, "2026-05-10",
                        loyer_brut_encaisse=95000, honoraires_gestionnaire=9500,
                        autres_retenues=500)
    conn.commit()
    conn.close()

    kwargs = _fiscal_kwargs(monkeypatch, "LF6-REEL")
    gd = kwargs["gestion_deleguee_fiscal"]

    assert gd["source"] == "reel"

    assert gd["total_loyers_garantis"] == 190000

    assert gd["total_commissions"] == 20000
    assert len(gd["biens"]) == 1

    assert len(gd["avertissements"]) == 2
    texte = " ".join(gd["avertissements"])

    assert "(1900.00 € sur 2 versement(s)" in texte
    assert "(12000.00 €/an)" in texte
    assert "(200.00 € sur 2 versement(s)" in texte
    assert "(1200.00 €/an)" in texte
    assert "ignoré" in texte
    assert "BRUTS" in texte

def test_aucun_versement_source_aucun_et_totaux_a_zero(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "LF6-EST")
    _inserer_bien_gestion_deleguee(
        conn, "LF6-EST", "est", loyer_garanti=80000, commission_pct=8.0,
    )
    conn.commit()
    conn.close()

    kwargs = _fiscal_kwargs(monkeypatch, "LF6-EST")
    gd = kwargs["gestion_deleguee_fiscal"]

    assert gd["source"] == "aucun"
    assert gd["total_loyers_garantis"] == 0
    assert gd["total_commissions"] == 0
    assert gd["avertissements"] == []

def test_versement_autre_annee_ignore_source_aucun(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "LF6-AUTRE")
    id_bien = _inserer_bien_gestion_deleguee(
        conn, "LF6-AUTRE", "autre", loyer_garanti=90000, commission_pct=9.0,
    )
    _inserer_versement(conn, "VERS-2025", id_bien, "2025-06-10",
                        loyer_brut_encaisse=85000, honoraires_gestionnaire=8500)
    conn.commit()
    conn.close()

    kwargs = _fiscal_kwargs(monkeypatch, "LF6-AUTRE", annee=2026)
    gd = kwargs["gestion_deleguee_fiscal"]

    assert gd["source"] == "aucun"
    assert gd["total_loyers_garantis"] == 0
    assert gd["avertissements"] == []

def test_route_http_affiche_reel_et_aucun_versement_saisi_sans_estimation(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "LF6-HTTP-R")
    id_bien_r = _inserer_bien_gestion_deleguee(
        conn, "LF6-HTTP-R", "httpr", loyer_garanti=100000, commission_pct=10.0,
    )
    _inserer_versement(conn, "VERS-HTTP-1", id_bien_r, "2026-03-10",
                        loyer_brut_encaisse=95000, honoraires_gestionnaire=9500)

    _inserer_societe(conn, "LF6-HTTP-E")
    _inserer_bien_gestion_deleguee(
        conn, "LF6-HTTP-E", "httpe", loyer_garanti=70000, commission_pct=7.0,
    )
    conn.commit()
    conn.close()

    resp = app_test.get("/fiscal?societe=LF6-HTTP-R&annee=2026")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Réel (versements saisis)" in html

    resp = app_test.get("/fiscal?societe=LF6-HTTP-E&annee=2026")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Aucun versement saisi" in html and "Estimation (champs fixes" not in html

def test_l6_01_vacance_garantie_le_net_recu_vient_de_montant_net_recu(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "LF6-VAC")
    id_bien = _inserer_bien_gestion_deleguee(conn, "LF6-VAC", "lf6vac")
    _inserer_versement(conn, "V-LF6-VAC", id_bien, "2026-04-05",
                       loyer_brut_encaisse=0, honoraires_gestionnaire=0,
                       autres_retenues=0, montant_net_recu=90000)
    conn.commit()
    conn.close()

    kwargs = _fiscal_kwargs(monkeypatch, "LF6-VAC")
    gd = kwargs["gestion_deleguee_fiscal"]

    assert gd["source"] == "reel"
    assert gd["total_loyers_garantis"] == 0
    assert gd["total_commissions"] == 0

    assert gd["total_net_recu"] == 90000
    assert gd["nb_versements"] == 1

def test_l6_03_couverture_exposee_et_sans_versement_net_a_zero(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "LF6-COUV")
    id_bien = _inserer_bien_gestion_deleguee(conn, "LF6-COUV", "lf6couv")
    _inserer_versement(conn, "V-LF6-COUV", id_bien, "2026-02-05",
                       loyer_brut_encaisse=95000, honoraires_gestionnaire=9500)
    conn.commit()
    conn.close()

    kwargs = _fiscal_kwargs(monkeypatch, "LF6-COUV")
    gd = kwargs["gestion_deleguee_fiscal"]
    assert gd["nb_versements"] == 1
    assert gd["total_net_recu"] == 95000 - 9500

    texte = " ".join(gd["avertissements"])
    assert "1 versement(s)" in texte
    assert "année incomplète" in texte

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "LF6-EST2")
    _inserer_bien_gestion_deleguee(conn, "LF6-EST2", "lf6est2")
    conn.commit()
    conn.close()
    kwargs2 = _fiscal_kwargs(monkeypatch, "LF6-EST2")
    gd2 = kwargs2["gestion_deleguee_fiscal"]
    assert gd2["source"] == "aucun"
    assert gd2["nb_versements"] == 0

    assert gd2["total_net_recu"] == 0 and gd2["total_loyers_garantis"] == 0
