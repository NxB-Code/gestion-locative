"""Documentation retirée de la version publique."""

from __future__ import annotations

import re
import sqlite3

def _seed(db_path: str) -> None:
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = OFF")

    conn.executescript(
        """
        INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive)
        VALUES ('soc_a', 'SCI Périgueux', 0);
        INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive)
        VALUES ('soc_b', 'SCI Beta', 0);
        """
    )

    biens = [
        ("bien_occupe", "soc_a", "1 rue Occupée", "Loué"),
        ("bien_anomalie", "soc_a", "2 rue Anomalie", "Loué"),
        ("bien_vacant", "soc_a", "3 rue Vacante", "Disponible"),
        ("bien_gest_2a", "soc_a", "4 rue du Gestionnaire", "Disponible"),
        ("bien_mandat_expire", "soc_a", "5 rue Mandat Expiré", "Disponible"),
        ("bien_b", "soc_b", "1 rue de Beta", "Disponible"),
    ]
    for id_bien, id_societe, adresse, statut in biens:
        conn.execute(
            """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
               VALUES (?, ?, ?, 'Appartement', 40.0, ?, 0)""",
            (id_bien, id_societe, adresse, statut),
        )

    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive,
            date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie)
           VALUES ('loc_martin', 'bien_occupe', 'Martin Paul', 'Actif', 0,
                   '2026-01-01', '2029-12-31', 70000, 5000, 140000)"""
    )

    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive,
            date_entree_bail, date_expiration_bail)
           VALUES ('loc_ancien', 'bien_anomalie', 'Ancien Occupant', 'Sorti', 0,
                   '2024-01-01', '2026-03-15')"""
    )

    conn.execute(
        "INSERT OR IGNORE INTO gestionnaires (id_gestionnaire, nom, contact_principal, statut) "
        "VALUES ('GES-1', 'Agence Test', 'Mme Dupont', 'Actif')"
    )
    conn.execute(
        "INSERT OR IGNORE INTO bien_gestionnaires (id_bien, id_gestionnaire, date_debut_mandat, date_fin_mandat) "
        "VALUES ('bien_vacant', 'GES-1', '2026-01-01', '')"
    )
    conn.execute(
        "INSERT OR IGNORE INTO bien_gestionnaires (id_bien, id_gestionnaire, date_debut_mandat, date_fin_mandat) "
        "VALUES ('bien_gest_2a', 'GES-1', '2026-01-01', '')"
    )

    conn.execute(
        "INSERT OR IGNORE INTO bien_gestionnaires (id_bien, id_gestionnaire, date_debut_mandat, date_fin_mandat) "
        "VALUES ('bien_mandat_expire', 'GES-1', '2025-01-01', '2026-06-01')"
    )

    conn.execute(
        "INSERT OR IGNORE INTO syndics (id_syndic, nom, contact_principal, statut) "
        "VALUES ('SYN-1', 'Syndic Test', 'M. Durand', 'Actif')"
    )
    conn.execute(
        "INSERT OR IGNORE INTO bien_syndics (id_bien, id_syndic, date_debut, date_fin) "
        "VALUES ('bien_occupe', 'SYN-1', '2026-01-01', '')"
    )

    conn.commit()
    conn.close()

def test_route_200_organigramme_boites_presentes(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    resp = app_test.get("/cartographie-patrimoine")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    groupe = _groupe_vue_ensemble(body, "SCI Périgueux")
    assert 'href="/portefeuille?id_societe=soc_a&amp;' in groupe
    assert 'href="/portefeuille/biens/bien_occupe?id_societe=soc_a&amp;' in groupe

    portefeuille = app_test.get("/portefeuille?id_societe=soc_a").get_data(as_text=True)
    assert 'href="/portefeuille/locataires/loc_martin?id_societe=soc_a"' in portefeuille

def test_badges_occupe_vacant_anomalie_sur_seed_dedie(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    resp = app_test.get("/portefeuille?id_societe=soc_a")
    body = resp.get_data(as_text=True)

    def _etat(id_bien):
        debut = body.index('data-bien="%s"' % id_bien)
        carte = body[debut:body.index("</article>", debut)]
        return re.search(r'<span class="pat-status[^"]*">([^<]+)</span>', carte).group(1)

    assert _etat("bien_occupe") == "Loué"
    assert _etat("bien_anomalie") == "Occupation à vérifier"
    assert _etat("bien_vacant") == "Vacant"

def test_payload_json_detail_present_et_ascii(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    resp = app_test.get("/cartographie-patrimoine?id_societe=soc_a")
    body = resp.get_data(as_text=True)

    balise = '<script id="vue-ensemble-liens" type="application/json">'
    debut = body.index(balise) + len(balise)
    payload_brut = body[debut:body.index("</script>", debut)]

    assert payload_brut.strip(), "Le JSON embarque est vide."
    assert all(ord(ch) < 128 for ch in payload_brut), "Le JSON n'est pas pur ASCII (piege tojson)."
    assert "societe:soc_a" in payload_brut

    assert "SCI Périgueux" in body
    assert "Périgueux" not in payload_brut

def test_liens_ouvrir_la_fiche_corrects(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    resp = app_test.get("/cartographie-patrimoine?id_societe=soc_a")
    liens = _liens_vue_ensemble(resp.get_data(as_text=True))

    assert liens["societe:soc_a"].startswith("/portefeuille?id_societe=soc_a")
    assert liens["bien:bien_occupe"].startswith("/portefeuille/biens/bien_occupe?id_societe=soc_a")
    assert liens["locataire:loc_martin"].startswith("/portefeuille/locataires/loc_martin?id_societe=soc_a")

def test_id_societe_predeploie(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    resp = app_test.get("/cartographie-patrimoine?id_societe=soc_b")
    body = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "<h2>SCI Beta</h2>" in body
    assert "<h2>SCI Périgueux</h2>" not in body
    assert re.search(r'id_societe=soc_b[^"]*" aria-current="page">SCI Beta</a>', body)

def test_vue_intermediaires_gestionnaire_syndic_gestion_directe(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    resp = app_test.get("/cartographie-patrimoine?lecture=intermediaire")
    body = resp.get_data(as_text=True)

    assert "Agence Test" in body
    assert "Syndic Test" in body
    assert "Gestion directe" in body
    gest = _groupe_vue_ensemble(body, "Agence Test")
    assert "bien_vacant" in gest and "bien_gest_2a" in gest
    assert "bien_mandat_expire" not in gest
    directe = _groupe_vue_ensemble(body, "Gestion directe")
    assert "bien_mandat_expire" in directe and "bien_anomalie" in directe
    assert "bien_vacant" not in directe and "bien_occupe" not in directe

    from services.cartographie_patrimoine import construire_cartographie_patrimoine
    import db.core as db_core
    import database

    original_db_core = db_core.DB_PATH
    original_database = database.DB_PATH
    db_core.DB_PATH = db_test
    database.DB_PATH = db_test
    try:
        graph = construire_cartographie_patrimoine()
    finally:
        db_core.DB_PATH = original_db_core
        database.DB_PATH = original_database

    inter = graph["intermediaires"]
    gestionnaire = next(g for g in inter["gestionnaires"] if g["id_gestionnaire"] == "GES-1")
    biens_gestionnaire = {b["id_bien"] for b in gestionnaire["biens"]}
    assert biens_gestionnaire == {"bien_vacant", "bien_gest_2a"}
    assert "bien_mandat_expire" not in biens_gestionnaire

    syndic = next(s for s in inter["syndics"] if s["id_syndic"] == "SYN-1")
    assert {b["id_bien"] for b in syndic["biens"]} == {"bien_occupe"}

    biens_directs = {b["id_bien"] for b in inter["gestion_directe"]["biens"]}
    assert "bien_mandat_expire" in biens_directs
    assert "bien_anomalie" in biens_directs
    assert "bien_vacant" not in biens_directs
    assert "bien_occupe" not in biens_directs

def _seed_bien_delegue_sans_mandat(db_path: str) -> None:
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien,
            archive, gestion_deleguee, gestionnaire_nom)
           VALUES ('bien_delegue_fantome', 'soc_a', '6 rue du Fantôme', 'Appartement',
                   40.0, 'Disponible', 0, 1, 'Agence Fantôme')"""
    )
    conn.commit()
    conn.close()

def test_gestion_deleguee_sans_mandat_coherente_entre_les_deux_vues(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _seed_bien_delegue_sans_mandat(db_test)

    resp_societe = app_test.get("/cartographie-patrimoine?id_societe=soc_a")
    assert resp_societe.status_code == 200
    assert "<strong>bien_delegue_fantome</strong>" in resp_societe.get_data(as_text=True)

    body_inter = app_test.get("/cartographie-patrimoine?lecture=intermediaire").get_data(as_text=True)
    assert "bien_delegue_fantome" not in _groupe_vue_ensemble(body_inter, "Gestion directe"), (
        "L'ecran se contredirait : bien liste en vue societe mais range "
        "dans 'Gestion directe' en vue intermediaires (C-1)."
    )
    assert "bien_delegue_fantome" in _groupe_vue_ensemble(body_inter, "Autres biens du périmètre")

    from services.cartographie_patrimoine import construire_cartographie_patrimoine
    import db.core as db_core
    import database

    original_db_core = db_core.DB_PATH
    original_database = database.DB_PATH
    db_core.DB_PATH = db_test
    database.DB_PATH = db_test
    try:
        graph = construire_cartographie_patrimoine()
    finally:
        db_core.DB_PATH = original_db_core
        database.DB_PATH = original_database

    inter = graph["intermediaires"]
    biens_directs = {b["id_bien"] for b in inter["gestion_directe"]["biens"]}
    assert "bien_delegue_fantome" not in biens_directs

    sans_mandat = inter["gestion_deleguee_sans_mandat"]
    assert sans_mandat["nb_biens"] == 1
    groupe = next(g for g in sans_mandat["groupes"] if g["gestionnaire_nom"] == "Agence Fantôme")
    assert {b["id_bien"] for b in groupe["biens"]} == {"bien_delegue_fantome"}

def _seed_bien_societe_archivee(db_path: str) -> None:
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('soc_archivee', 'SCI Archivée', 1)"
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
           VALUES ('bien_orphelin_archive', 'soc_archivee', '7 rue Orpheline', 'Appartement',
                   30.0, 'Disponible', 0)"""
    )
    conn.commit()
    conn.close()

def test_warning_bien_actif_societe_archivee(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _seed_bien_societe_archivee(db_test)

    resp = app_test.get("/cartographie-patrimoine")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert "rattache(s) a une societe archivee" in body
    assert "7 rue Orpheline" in body

def test_route_parametres_cartographie_supprimee_404(db_test, app_test):
    """Documentation retirée de la version publique."""
    resp = app_test.get("/parametres/cartographie")
    assert resp.status_code == 404

def test_sidebar_et_hub_sans_cartographie_graphe(db_test, app_test):
    """Documentation retirée de la version publique."""
    resp = app_test.get("/parametres/hub")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert 'data-navid="cartographie_graphe"' not in body
    assert "Cartographie graphe" not in body

def test_payload_bien_anomalie_expose_libelle_et_url_action_rattacher(db_test, app_test):
    """Documentation retirée de la version publique."""
    import html as _html

    _seed(db_test)
    body = _html.unescape(app_test.get("/cartographie-patrimoine?id_societe=soc_a").get_data(as_text=True))

    def _article(id_bien):
        debut = body.index('<strong>%s</strong>' % id_bien)
        return body[debut:body.index("</article>", debut)]

    url_action = re.search(r'href="(/locataires\?[^"]*action_code=rattacher_locataire_actif[^"]*)"', _article("bien_anomalie"))
    assert url_action, "Action de rattachement absente ou vide pour le bien en anomalie."
    assert "focus_bien=bien_anomalie" in url_action.group(1)
    assert "rattacher_locataire_actif" not in _article("bien_occupe"), (
        "Un bien sain (occupe) ne doit pas exposer d'action de rattachement."
    )

    portefeuille = app_test.get("/portefeuille?id_societe=soc_a").get_data(as_text=True)
    debut = portefeuille.index('data-bien="bien_anomalie"')
    assert "Occupation à vérifier" in portefeuille[debut:portefeuille.index("</article>", debut)]

def test_fiche_bien_bandeau_anomalie_locataire_actif(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)

    resp_anomalie = app_test.get("/biens/bien_anomalie/modifier")
    assert resp_anomalie.status_code == 200
    body_anomalie = resp_anomalie.get_data(as_text=True)
    assert "Anomalie : bien loué sans locataire actif" in body_anomalie
    assert "impossible de générer quittances et flux" in body_anomalie
    assert "alert-danger" in body_anomalie
    assert "Rattacher un locataire actif" in body_anomalie
    assert "action_code=rattacher_locataire_actif" in body_anomalie

    resp_sain = app_test.get("/biens/bien_occupe/modifier")
    assert resp_sain.status_code == 200
    body_sain = resp_sain.get_data(as_text=True)
    assert "Anomalie : bien loué sans locataire actif" not in body_sain

def test_flux_liste_en_tete_triable_d_inline_flex(app_test):
    """Documentation retirée de la version publique."""
    resp = app_test.get("/flux")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "d-inline-flex align-items-center gap-1" in body
    assert 'd-flex align-items-center gap-1"' not in body

def _seed_groupes_adresse(db_path: str) -> None:
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('soc_grp', 'SCI Groupes', 0)"
    )
    biens = [
        ("bien_appart_x", "soc_grp", "12 Rue Foo", "Appartement"),
        ("bien_garage_x", "soc_grp", "  12   rue   foo ", "Garage"),
        ("bien_bar", "soc_grp", "34 Rue Bar", "Appartement"),
        ("bien_sans_adresse", "soc_grp", "", "Cave"),
    ]
    for id_bien, id_societe, adresse, type_lot in biens:
        conn.execute(
            """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
               VALUES (?, ?, ?, ?, 15.0, 'Disponible', 0)""",
            (id_bien, id_societe, adresse, type_lot),
        )
    conn.commit()
    conn.close()

def test_groupes_adresse_invariant_partition(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.core as db_core
    import database
    from services.cartographie_patrimoine import construire_cartographie_patrimoine

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_groupes_adresse(db_test)

    graph = construire_cartographie_patrimoine()
    societe = next(s for s in graph["societes"] if s["id_societe"] == "soc_grp")

    ids_plate = {b["id_bien"] for b in societe["biens"]}
    assert ids_plate == {"bien_appart_x", "bien_garage_x", "bien_bar", "bien_sans_adresse"}

    groupes = societe["groupes_adresse"]
    ids_groupes = [b["id_bien"] for g in groupes for b in g["biens"]]
    assert sorted(ids_groupes) == sorted(ids_plate), (
        "La somme des biens des groupes doit correspondre exactement a la liste plate."
    )
    assert len(ids_groupes) == len(set(ids_groupes)), "Un bien apparaît dans plus d'un groupe."

    groupe_foo = next(g for g in groupes if g["cle"] == "12 rue foo")
    assert {b["id_bien"] for b in groupe_foo["biens"]} == {"bien_appart_x", "bien_garage_x"}, (
        "Deux orthographes (casse/espaces) de la même adresse doivent fusionner en un seul groupe."
    )

    groupe_bar = next(g for g in groupes if g["adresse"] == "34 Rue Bar")
    assert {b["id_bien"] for b in groupe_bar["biens"]} == {"bien_bar"}

    groupe_vide = groupes[-1]
    assert groupe_vide["adresse"] == "Adresse non renseignée"
    assert {b["id_bien"] for b in groupe_vide["biens"]} == {"bien_sans_adresse"}, (
        "Adresse vide doit retomber dans le groupe dédié, placé en dernier."
    )

def test_nom_affichage_bien_repli_type_lot_numero_puis_id_bien():
    """Documentation retirée de la version publique."""
    from services.cartographie_patrimoine import _nom_affichage_bien

    assert _nom_affichage_bien({"id_bien": "A-Aquila"}) == "A-Aquila"
    assert _nom_affichage_bien({"id_bien": "", "type_lot": "Garage", "numero_lot": "12"}) == "Garage 12"
    assert _nom_affichage_bien({"id_bien": "", "type_lot": "Garage", "numero_lot": ""}) == "Garage"
    assert _nom_affichage_bien({"id_bien": "", "type_lot": "", "numero_lot": ""}) == ""

def test_titre_boite_bien_est_le_nom_adresse_au_chapeau(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    body = app_test.get("/cartographie-patrimoine?id_societe=soc_a").get_data(as_text=True)

    debut = body.index("<strong>bien_occupe</strong>")
    contenu = body[debut:body.index("</article>", debut)]
    assert '<strong>bien_occupe</strong></a><p class="text-muted">1 rue Occupée</p>' in contenu

    portefeuille = app_test.get("/portefeuille?id_societe=soc_a").get_data(as_text=True)
    debut = portefeuille.index('data-bien="bien_occupe"')
    fiche = portefeuille[debut:portefeuille.index("</article>", debut)]
    assert "Appartement · 40,0 m²" in fiche
    assert '<span class="pat-status">Loué</span>' in fiche

def _seed_groupe_locataires(db_path: str) -> None:
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('soc_duo', 'SCI Duo', 0)"
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
           VALUES ('bien_appart_duo', 'soc_duo', '9 Allée Duo', 'Appartement', 40.0, 'Loué', 0)"""
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
           VALUES ('bien_garage_duo', 'soc_duo', '9 Allée Duo', 'Garage', 12.0, 'Loué', 0)"""
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive,
            date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie)
           VALUES ('loc_appart_duo', 'bien_appart_duo', 'Appart Locataire', 'Actif', 0,
                   '2026-01-01', '2029-12-31', 60000, 4000, 120000)"""
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive,
            date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie)
           VALUES ('loc_garage_duo', 'bien_garage_duo', 'Garage Locataire', 'Actif', 0,
                   '2026-01-01', '2029-12-31', 5000, 0, 10000)"""
    )
    conn.commit()
    conn.close()

def test_chip_locataire_rattachee_au_bon_bien_dans_le_groupe(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed_groupe_locataires(db_test)
    body = app_test.get("/portefeuille?id_societe=soc_duo").get_data(as_text=True)

    def _fiche(id_bien):
        debut = body.index('data-bien="%s"' % id_bien)
        return body[debut:body.index("</article>", debut)]

    appart = _fiche("bien_appart_duo")
    garage = _fiche("bien_garage_duo")
    assert "Appart Locataire" in appart and "Garage Locataire" not in appart
    assert "Garage Locataire" in garage and "Appart Locataire" not in garage

def test_intermediaires_chip_titre_nom_sous_titre_adresse(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    body = app_test.get("/cartographie-patrimoine?lecture=intermediaire").get_data(as_text=True)

    contenu = _groupe_vue_ensemble(body, "Agence Test")
    debut = contenu.index("<strong>bien_gest_2a</strong>")
    contenu = contenu[debut:contenu.index("</article>", debut)]
    assert '<strong>bien_gest_2a</strong></a><p class="text-muted">4 rue du Gestionnaire</p>' in contenu

def _groupe_vue_ensemble(body: str, titre: str) -> str:
    """Documentation retirée de la version publique."""
    debut = body.index("<h2>%s</h2>" % titre)
    debut = body.rindex('<section class="un-vue-groupe"', 0, debut)
    return body[debut:body.index("</section>", debut)]

def _liens_vue_ensemble(body: str) -> dict:
    import json

    balise = '<script id="vue-ensemble-liens" type="application/json">'
    debut = body.index(balise) + len(balise)
    return json.loads(body[debut:body.index("</script>", debut)])
