"""Documentation retirée de la version publique."""
import sqlite3
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup

def _seed_historique(db_path):
    with sqlite3.connect(db_path) as db:
        db.execute(
            "INSERT INTO societes(id_societe,nom_societe,archive) VALUES ('BAUX-S1','SCI Baux fictive',0)"
        )
        db.execute(
            """INSERT INTO biens(id_bien,id_societe,adresse_complete,surface_m2,archive)
               VALUES ('BAUX-B1','BAUX-S1','1 rue des Baux fictifs',45,0)"""
        )
        db.execute(
            """INSERT INTO locataires(
                   id_locataire,id_bien_affecte,identite_complete,statut_locataire,
                   date_entree_bail,archive)
               VALUES ('BAUX-L1','BAUX-B1','Locataire Baux','Actif','2026-01-01',0)"""
        )
        for version, type_bail, statut, genere in (
            (1, "Nouveau", "Remplacé", 1),
            (2, "Renouvellement", "Expiré", 1),
            (3, "Nouveau", "Brouillon", 1),
            (4, "Importé", "Importé", 0),
            (5, "Nouveau", "Signé", 1),
        ):
            db.execute(
                """INSERT INTO baux(
                       id_locataire,version,type_bail,statut,date_generation,
                       date_signature,date_debut,date_fin,notes,chemin_fichier,genere_app)
                   VALUES (?,?,?,?,?,?,?,?,?,'',?)""",
                (
                    "BAUX-L1", version, type_bail, statut,
                    f"2026-0{min(version,9)}-02 10:30:00",
                    "2026-05-03" if statut == "Signé" else "",
                    "2026-01-01", "2029-01-01",
                    f"Note version {version}", genere,
                ),
            )

def test_historique_baux_rendu_a_dates_fr_et_actions_lisibles(app_test, db_test):
    _seed_historique(db_test)
    response = app_test.get("/locataire/BAUX-L1/baux")
    assert response.status_code == 200
    page = BeautifulSoup(response.text, "html.parser")
    historique = page.select_one("[data-baux-historique]")
    assert historique is not None
    assert page.select_one('link[href$="/static/css/baux_historique.css"]')

    texte = " ".join(historique.stripped_strings)
    assert "01/01/2026" in texte
    assert "03/05/2026" in texte
    assert "2026-01-01" not in texte
    assert "Fichier" in texte and "📎" not in texte
    for libelle in ("Aperçu", "Word", "Modifier", "Signer", "Archiver", "Supprimer"):
        assert libelle in texte

    lignes = historique.select("tbody > tr[data-statut]")
    assert {ligne["data-statut"] for ligne in lignes} == {
        "remplacé", "expiré", "brouillon", "importé", "signé",
    }
    assert not historique.select("tr.table-success,tr.table-warning,tr.table-info")
    assert all(cell.get("data-label") for cell in historique.select("tr[data-statut] > td"))

def test_fonctions_et_contrats_post_baux_restent_presents(app_test, db_test):
    _seed_historique(db_test)
    response = app_test.get("/locataire/BAUX-L1/baux")
    page = BeautifulSoup(response.text, "html.parser")

    assert page.select_one('a[href*="/bail/assistant"]')
    assert page.select_one('a[href*="/baux/importer"]')
    assert page.select_one('a[href*="/bail/echeance"]')
    liens_versions = [
        next(a["href"] for a in page.find_all("a") if a.get_text(strip=True) == libelle)
        for libelle in ("Aperçu", "Word")
    ]
    for lien in liens_versions:
        parametres = parse_qs(urlsplit(lien).query)
        assert parametres["id_bail"] == ["5"]
        assert "nav_retour" in parametres
        from services.navigation_unifiee import lire_retour
        with app_test.application.test_request_context():
            assert lire_retour(parametres["nav_retour"][0]) == "/locataire/BAUX-L1/baux"

    formulaires = page.select("[data-baux-historique] form[method=post]")
    assert formulaires
    assert any(form.get("enctype") == "multipart/form-data" for form in formulaires)
    for formulaire in formulaires:
        assert formulaire.select_one('input[name="csrf_token"]')
        assert formulaire.get("data-nav-formulaire")

    css = (Path(__file__).resolve().parents[1] / "static/css/baux_historique.css").read_text(encoding="utf-8")
    assert "var(--un-paper)" in css
    assert "var(--un-ink)" in css
    assert 'html[data-bs-theme="light"] .layout-unifiee .baux-historique .btn-outline-secondary' in css
    assert "--bs-btn-color: var(--baux-ink)" in css
    assert "--bs-btn-hover-bg: var(--baux-accent)" in css
    assert "@media (max-width: 760px)" in css
    assert "#1a2035" not in css
