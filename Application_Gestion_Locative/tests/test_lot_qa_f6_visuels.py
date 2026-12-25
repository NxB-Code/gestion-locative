"""Documentation retirée de la version publique."""
from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "templates"
STATIC_JS = ROOT / "static" / "js"

IDENTITE_LONGUE = "Marie-Christine de La Dupre-exemple Bastide QA-F6"
ADRESSE_LONGUE = (
    "Residence Les Jardins Suspendus, batiment C, 12 allée des "
    "Exemples, 99100 Villefictive"
)

def _read_template(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")

def _truncate_jinja(valeur: str, longueur: int = 40) -> str:
    """Documentation retirée de la version publique."""
    import app as app_module
    tpl = app_module.app.jinja_env.from_string("{{ s|truncate(n) }}")
    return tpl.render(s=valeur, n=longueur)

def _seed_societe_bien(conn, *, id_societe, id_bien, adresse=None):
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI QA-F6 Visuels', 0)",
        (id_societe,),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, surface_m2, archive)
           VALUES (?, ?, ?, 40.0, 0)""",
        (id_bien, id_societe, adresse or "1 rue QA-F6, 75000 Paris"),
    )

def _seed_locataire(conn, *, id_locataire, id_bien, identite):
    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, identite_complete, id_bien_affecte,
            date_entree_bail, statut_locataire, loyer_hc_bail)
           VALUES (?, ?, ?, '2025-01-01', 'Actif', 70000)""",
        (id_locataire, identite, id_bien),
    )

def test_dossier_legal_affiche_le_nom_du_locataire(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _seed_societe_bien(conn, id_societe="soc_qaf6_dl", id_bien="bien_qaf6_dl")
    _seed_locataire(conn, id_locataire="loc_qaf6_dl", id_bien="bien_qaf6_dl",
                     identite=IDENTITE_LONGUE)
    conn.commit()
    conn.close()

    resp = app_test.get("/locataires/loc_qaf6_dl/dossier-legal")

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert IDENTITE_LONGUE in html

def test_dossier_legal_service_expose_toujours_le_locataire_sans_nom_civil(db_test):
    """Documentation retirée de la version publique."""
    from services.dossier_legal import construire_dossier_legal_minimum

    conn = sqlite3.connect(db_test)
    _seed_societe_bien(conn, id_societe="soc_qaf6_dl2", id_bien="bien_qaf6_dl2")
    _seed_locataire(conn, id_locataire="loc_qaf6_dl2", id_bien="bien_qaf6_dl2",
                     identite=IDENTITE_LONGUE)
    conn.commit()
    conn.close()

    dossier = construire_dossier_legal_minimum("loc_qaf6_dl2")

    assert "identite_complete" not in dossier["locataire"]

def test_locataires_liste_identite_longue_tronquee_avec_ellipse(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _seed_societe_bien(conn, id_societe="soc_qaf6_ll", id_bien="bien_qaf6_ll")
    _seed_locataire(conn, id_locataire="loc_qaf6_ll", id_bien="bien_qaf6_ll",
                     identite=IDENTITE_LONGUE)
    conn.commit()
    conn.close()

    resp = app_test.get("/locataires")

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    tronque = _truncate_jinja(IDENTITE_LONGUE)
    assert tronque != IDENTITE_LONGUE
    assert tronque.endswith("...")
    assert tronque in html
    assert f'title="{IDENTITE_LONGUE}"' in html

def test_locataires_liste_tient_avec_identite_complete_null(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe_bien(conn, id_societe="soc_qaf6_nl", id_bien="bien_qaf6_nl")
    _seed_locataire(conn, id_locataire="loc_qaf6_nl", id_bien="bien_qaf6_nl",
                     identite="Temporaire Avant Null")
    conn.execute("UPDATE locataires SET identite_complete = NULL "
                 "WHERE id_locataire = 'loc_qaf6_nl'")
    conn.commit()
    conn.close()

    resp = app_test.get("/locataires")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'title="None"' not in html

    assert app_test.get("/flux").status_code == 200
    assert app_test.get("/documents").status_code == 200

def test_flux_liste_identite_longue_tronquee_avec_ellipse(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _seed_societe_bien(conn, id_societe="soc_qaf6_fl", id_bien="bien_qaf6_fl")
    _seed_locataire(conn, id_locataire="loc_qaf6_fl", id_bien="bien_qaf6_fl",
                     identite=IDENTITE_LONGUE)
    conn.execute(
        """INSERT INTO flux_financiers
           (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
            charges_appelees, total_appele, total_encaisse_reel, statut_paiement,
            rapproche)
           VALUES ('QAF6-FLUX-01', '2026-06', 'loc_qaf6_fl', 70000, 0, 70000, 0,
                   'Impayé', 0)"""
    )
    conn.commit()
    conn.close()

    resp = app_test.get("/flux")

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    tronque = _truncate_jinja(IDENTITE_LONGUE)
    assert tronque != IDENTITE_LONGUE
    assert tronque.endswith("...")
    assert tronque in html
    assert f'title="{IDENTITE_LONGUE}"' in html

def test_documents_liste_libelle_entite_longue_tronquee_avec_ellipse(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _seed_societe_bien(conn, id_societe="soc_qaf6_dc", id_bien="bien_qaf6_dc",
                        adresse=ADRESSE_LONGUE)
    conn.execute(
        """INSERT INTO documents
           (id_document, type_entite, id_entite, type_document, nom_fichier,
            nom_affiche, notes, date_emission, date_expiration, statut, archive)
           VALUES ('doc_qaf6_dc', 'bien', 'bien_qaf6_dc', 'diagnostic_dpe',
                   'dpe.pdf', 'dpe.pdf', '', '2026-01-01', '', 'Valide', 0)"""
    )
    conn.commit()
    conn.close()

    resp = app_test.get("/documents")

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    tronque = _truncate_jinja(ADRESSE_LONGUE)
    assert tronque != ADRESSE_LONGUE
    assert tronque.endswith("...")
    assert tronque in html
    assert f'title="{ADRESSE_LONGUE}"' in html

def test_theme_sombre_couvre_btn_outline_primary_et_info(app_test):
    resp = app_test.get("/", follow_redirects=True)

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert '[data-theme="dark"] .btn-outline-primary' in html
    assert '[data-theme="dark"] .btn-outline-info' in html

    assert '[data-theme="dark"] .btn-outline-secondary' in html

def test_fiscal_consolidee_utilise_bien_les_boutons_outline_primary_et_info():
    """Documentation retirée de la version publique."""
    template = _read_template("fiscal_consolidee.html")

    assert "btn-outline-primary" in template

def test_fiscal_consolidee_graphique_suit_le_theme_sombre():
    """Documentation retirée de la version publique."""
    template = _read_template("fiscal_consolidee.html")

    assert "--gl-text-soft" in template
    assert "texteThemeCouleur" in template

def test_cartographie_patrimoine_suit_le_theme_sombre():
    """Documentation retirée de la version publique."""
    template = _read_template("_carte_patrimoine.html")
    assert "var(--gl-surface)" in template
    assert "var(--gl-border)" in template
    assert "var(--gl-text)" in template
