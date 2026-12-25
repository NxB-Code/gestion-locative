"""Documentation retirée de la version publique."""

from __future__ import annotations

import sqlite3
from urllib.parse import quote, unquote

import services.taches_a_faire  # noqa: E402,F401

def _monkeypatch_db(db_test, monkeypatch) -> None:
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)

def _set_societe_session(client, id_societe: str) -> None:
    with client.session_transaction() as sess:
        sess["id_societe"] = id_societe

def _seed_lot7(db_path: str) -> dict:
    """Documentation retirée de la version publique."""
    refs = {
        "id_societe_a": "soc_l7a",
        "id_societe_b": "soc_l7b",
        "id_bien_a": "bien_l7a",
        "id_bien_b": "bien_l7b",
        "id_bien_sans_societe": "bien_l7_sansoc",
        "id_bien_accent": "Bien Été 1",
        "id_locataire_a": "loc_l7a",
        "id_locataire_b": "loc_l7b",
        "id_locataire_sans_bien": "loc_l7_sansbien",
    }
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        (refs["id_societe_a"], "SCI Lot7 A"),
    )
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        (refs["id_societe_b"], "SCI Lot7 B"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
           VALUES (?, ?, ?, 'Appartement', 40.0, 'Loué', 0)""",
        (refs["id_bien_a"], refs["id_societe_a"], "9 rue Test Lot7 A"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
           VALUES (?, ?, ?, 'Appartement', 35.0, 'Loué', 0)""",
        (refs["id_bien_b"], refs["id_societe_b"], "5 rue Test Lot7 B"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
           VALUES (?, ?, ?, 'Appartement', 20.0, 'Vacant', 0)""",
        (refs["id_bien_sans_societe"], None, ""),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
           VALUES (?, ?, ?, 'Appartement', 25.0, 'Vacant', 0)""",
        (refs["id_bien_accent"], refs["id_societe_a"], "1 rue Accentuée"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive,
            date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie)
           VALUES (?, ?, ?, 'Actif', 0, '2026-01-01', '2029-12-31', 70000, 5000, 140000)""",
        (refs["id_locataire_a"], refs["id_bien_a"], "Martin Dupond"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive,
            date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie)
           VALUES (?, ?, ?, 'Actif', 0, '2026-01-01', '2029-12-31', 60000, 4000, 120000)""",
        (refs["id_locataire_b"], refs["id_bien_b"], "Durand Camille"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive,
            date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie)
           VALUES (?, ?, ?, 'Actif', 0, '', '', 0, 0, 0)""",
        (refs["id_locataire_sans_bien"], None, ""),
    )
    conn.commit()
    conn.close()
    return refs

def test_fiche_bien_bandeau_segments_et_lien_carte(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    refs = _seed_lot7(db_test)

    resp = app_test.get(f"/biens/{refs['id_bien_a']}/modifier")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'data-testid="vous-etes-ici"' in html

    url_societe = f"/societes/{refs['id_societe_a']}/modifier"
    lien_societe = f'<a class="vei-segment" href="{url_societe}">SCI Lot7 A</a>'
    assert lien_societe in html

    texte_adresse = '<span class="vei-texte">9 rue Test Lot7 A</span>'
    assert texte_adresse in html

    assert "9 rue Test Lot7 A</a>" not in html

    courant_bien = f'<span class="vei-courant">{refs["id_bien_a"]}</span>'
    assert courant_bien in html

    assert html.index(lien_societe) < html.index(texte_adresse) < html.index(courant_bien)

    href_carte = f"/cartographie-patrimoine#noeud=bien:{refs['id_bien_a']}"
    assert f'href="{href_carte}"' in html

def test_fiche_locataire_bandeau_cas_vicieux_hors_societe_session(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    refs = _seed_lot7(db_test)
    _set_societe_session(app_test, refs["id_societe_a"])

    resp = app_test.get(f"/locataires/{refs['id_locataire_b']}/modifier")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'data-testid="vous-etes-ici"' in html

    url_societe_b = f"/societes/{refs['id_societe_b']}/modifier"
    lien_societe = f'<a class="vei-segment" href="{url_societe_b}">SCI Lot7 B</a>'
    assert lien_societe in html

    url_bien_b = f"/biens/{refs['id_bien_b']}/modifier"
    lien_bien = f'<a class="vei-segment" href="{url_bien_b}">{refs["id_bien_b"]}</a>'
    assert lien_bien in html

    courant_locataire = '<span class="vei-courant">Durand Camille</span>'
    assert courant_locataire in html

    assert html.index(lien_societe) < html.index(lien_bien) < html.index(courant_locataire)

    href_carte = f"/cartographie-patrimoine#noeud=locataire:{refs['id_locataire_b']}"
    assert f'href="{href_carte}"' in html

def test_fiche_societe_bandeau_segment_unique(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    refs = _seed_lot7(db_test)

    resp = app_test.get(f"/societes/{refs['id_societe_a']}/modifier")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'data-testid="vous-etes-ici"' in html
    assert '<span class="vei-courant">SCI Lot7 A</span>' in html
    assert '<span class="vei-sep">' not in html

    href_carte = f"/cartographie-patrimoine#noeud=societe:{refs['id_societe_a']}"
    assert f'href="{href_carte}"' in html

def test_ajouter_bien_locataire_societe_aucun_bandeau(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    _seed_lot7(db_test)

    for chemin in ("/biens/ajouter", "/locataires/ajouter", "/societes/ajouter"):
        resp = app_test.get(chemin)
        assert resp.status_code == 200, chemin
        html = resp.get_data(as_text=True)
        assert 'data-testid="vous-etes-ici"' not in html, chemin

def test_fragment_carte_encode_id_avec_espace_et_accent(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    refs = _seed_lot7(db_test)
    id_bien = refs["id_bien_accent"]

    resp = app_test.get(f"/biens/{quote(id_bien, safe='')}/modifier")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    fragment_attendu = "#noeud=bien:" + quote(id_bien, safe="")
    assert fragment_attendu in html

    partie_apres_noeud_egal = fragment_attendu.split("noeud=", 1)[1]
    _type, id_encode = partie_apres_noeud_egal.split(":", 1)
    assert _type == "bien"
    assert unquote(id_encode) == id_bien

def test_defensif_bien_sans_societe_segments_reduits(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    refs = _seed_lot7(db_test)

    resp = app_test.get(f"/biens/{refs['id_bien_sans_societe']}/modifier")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'data-testid="vous-etes-ici"' in html
    assert f'<span class="vei-courant">{refs["id_bien_sans_societe"]}</span>' in html
    assert '<span class="vei-sep">' not in html

def test_defensif_locataire_sans_bien_segments_reduits(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    refs = _seed_lot7(db_test)

    resp = app_test.get(f"/locataires/{refs['id_locataire_sans_bien']}/modifier")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'data-testid="vous-etes-ici"' in html
    assert f'<span class="vei-courant">{refs["id_locataire_sans_bien"]}</span>' in html
    assert '<span class="vei-sep">' not in html

def test_defensif_panne_simulee_lookup_fiche_sans_bandeau(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    refs = _seed_lot7(db_test)

    import routes.biens as routes_biens
    reel_url_for = routes_biens.url_for

    def _url_for_qui_panne(endpoint, **kwargs):
        if endpoint == "parametres.cartographie_patrimoine":
            raise RuntimeError("panne simulee (test lot 7, defensif)")
        return reel_url_for(endpoint, **kwargs)

    monkeypatch.setattr(routes_biens, "url_for", _url_for_qui_panne)

    resp = app_test.get(f"/biens/{refs['id_bien_a']}/modifier")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'data-testid="vous-etes-ici"' not in html
