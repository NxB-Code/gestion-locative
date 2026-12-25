"""Documentation retirée de la version publique."""
import io
import sqlite3

from bs4 import BeautifulSoup

from tests.test_vc06c_documents import docs, form

NAV_HEADERS = {
    "X-Navigation-Unifiee": "1",
    "X-Nav-Requete": "nav-b-test",
}

def _jeton(client, destination="/portefeuille"):
    from services.navigation_unifiee import signer_retour

    with client.application.test_request_context(destination):
        return signer_retour(destination)

def _formulaire(client, url):
    response = client.get(url)
    assert response.status_code == 200
    page = BeautifulSoup(response.text, "html.parser")
    node = page.select_one("form[data-nav-formulaire]")
    assert node is not None
    data = {}
    for champ in node.select("input[name], select[name], textarea[name]"):
        if champ.has_attr("disabled") or champ.get("type") == "file":
            continue
        if champ.get("type") in ("checkbox", "radio") and not champ.has_attr("checked"):
            continue
        if champ.name == "select":
            option = champ.select_one("option[selected]") or champ.select_one("option")
            data[champ["name"]] = option.get("value", option.text) if option else ""
        elif champ.name == "textarea":
            data[champ["name"]] = champ.text
        else:
            data[champ["name"]] = champ.get("value", "")
    data["nav_formulaire"] = node["data-nav-formulaire"]
    assert data["nav_retour"]
    return node, data, page

def _post_navigation(client, action, data):
    response = client.post(action, data=data, headers=NAV_HEADERS)
    assert response.is_json
    assert response.json["navigation_unifiee"] == 1
    assert response.json["formulaire"] == data["nav_formulaire"]
    assert response.json["requete"] == "nav-b-test"
    return response

def _seed_dossier(db_path, suffix="X"):
    with sqlite3.connect(db_path) as db:
        db.execute(
            "INSERT INTO societes(id_societe,nom_societe,archive) VALUES (?,?,0)",
            (f"NAV-S-{suffix}", f"SCI Navigation {suffix}"),
        )
        db.execute(
            "INSERT INTO biens(id_bien,id_societe,adresse_complete,surface_m2,archive) "
            "VALUES (?,?,?,?,0)",
            (f"NAV-B-{suffix}", f"NAV-S-{suffix}", f"{suffix} rue Navigation", 45),
        )
        db.execute(
            "INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,"
            "statut_locataire,date_entree_bail) VALUES (?,?,?,'Actif','2026-01-01')",
            (f"NAV-L-{suffix}", f"NAV-B-{suffix}", f"Locataire Navigation {suffix}"),
        )
    return f"NAV-S-{suffix}", f"NAV-B-{suffix}", f"NAV-L-{suffix}"

def test_creation_societe_bien_locataire_conserve_retour_et_parent_valide(
    app_test, db_test
):
    client = app_test
    jeton = _jeton(client)

    form_societe, societe, page = _formulaire(
        client, f"/societes/ajouter?nav_retour={jeton}"
    )
    assert "layout-unifiee" in page.select_one("body")["class"]
    societe.update(
        id_societe="NAV-S1",
        nom_societe="SCI Navigation fictive",
        mode_suivi_defaut="suivi_complet",
        date_cloture_exercice="31/12",
        regime_fiscal="IR",
    )
    resultat = _post_navigation(client, form_societe.get("action") or "/societes/ajouter", societe)
    assert resultat.status_code == 200
    assert resultat.json["etat"] == "succes"
    assert resultat.json["destination"] == "/portefeuille"

    form_bien, bien, page = _formulaire(
        client, f"/biens/ajouter?id_societe=NAV-S1&nav_retour={jeton}"
    )
    assert page.select_one('select[name="id_societe"] option[selected]')["value"] == "NAV-S1"
    bien.update(
        id_bien="NAV-B1",
        id_societe="NAV-S1",
        adresse_numero_rue="1 rue Navigation",
        type_lot="Appartement",
        regime_location="Vide",
        statut_bien="Loué",
    )
    resultat = _post_navigation(client, form_bien.get("action") or "/biens/ajouter", bien)
    assert resultat.status_code == 200
    assert resultat.json["etat"] == "succes"
    assert resultat.json["destination"] == "/portefeuille"
    assert any(
        "Vous pouvez compléter ses informations depuis son dossier." in message
        for message in resultat.json["messages"]
    )
    assert all("ci-dessous" not in message for message in resultat.json["messages"])

    form_locataire, locataire, page = _formulaire(
        client, f"/locataires/ajouter?id_bien=NAV-B1&nav_retour={jeton}"
    )
    assert page.select_one('select[name="id_bien_affecte"] option[selected]')["value"] == "NAV-B1"
    locataire.update(
        id_locataire="NAV-L1",
        id_bien_affecte="NAV-B1",
        identite_complete="Locataire Navigation",
        statut_locataire="Actif",
        type_charges="Provision",
        loyer_hc_bail="700",
        charges_bail="50",
        nb_mois_dg="1",
    )
    resultat = _post_navigation(
        client, form_locataire.get("action") or "/locataires/ajouter", locataire
    )
    assert resultat.status_code == 200
    assert resultat.json["etat"] == "succes"
    assert resultat.json["destination"] == "/portefeuille"

    with sqlite3.connect(db_test) as db:
        assert db.execute(
            "SELECT nom_societe FROM societes WHERE id_societe='NAV-S1'"
        ).fetchone()[0] == "SCI Navigation fictive"
        assert db.execute(
            "SELECT id_societe FROM biens WHERE id_bien='NAV-B1'"
        ).fetchone()[0] == "NAV-S1"
        assert db.execute(
            "SELECT id_bien_affecte FROM locataires WHERE id_locataire='NAV-L1'"
        ).fetchone()[0] == "NAV-B1"
        assert db.execute(
            "SELECT COUNT(*) FROM baux WHERE id_locataire='NAV-L1'"
        ).fetchone()[0] == 0

def test_refus_societe_navigation_est_422_sans_ecriture(app_test, db_test):
    jeton = _jeton(app_test)
    node, data, _ = _formulaire(app_test, f"/societes/ajouter?nav_retour={jeton}")
    data.update(
        id_societe="NAV-REFUS",
        nom_societe="SCI Refus",
        mode_suivi_defaut="mode-inconnu",
    )
    response = _post_navigation(app_test, node.get("action") or "/societes/ajouter", data)
    assert response.status_code == 422
    assert response.json["etat"] == "refus"
    assert response.json["destination"] is None
    with sqlite3.connect(db_test) as db:
        assert db.execute(
            "SELECT COUNT(*) FROM societes WHERE id_societe='NAV-REFUS'"
        ).fetchone()[0] == 0

def test_document_refus_file_puis_succes_garde_cible_et_retour(docs):
    client, db_path, uploads = docs
    jeton = _jeton(client)
    node, data = form(
        client,
        "/documents/ajouter?type_entite=bien&id_entite=C-B1"
        f"&type_document=diagnostic_dpe&nav_retour={jeton}",
    )
    data["nav_formulaire"] = node["data-nav-formulaire"]
    data["fichier"] = (io.BytesIO(b"refus"), "preuve.exe")
    refuse = _post_navigation(client, node["action"], data)
    assert refuse.status_code == 422
    assert refuse.json["etat"] == "refus"
    with sqlite3.connect(db_path) as db:
        assert db.execute(
            "SELECT COUNT(*) FROM documents WHERE id_entite='C-B1' "
            "AND type_document LIKE 'DPE%'"
        ).fetchone()[0] == 0
    assert not any(uploads.rglob("*"))

    data["fichier"] = (io.BytesIO(b"DOCUMENT FICTIF NAV"), "preuve.txt")
    succes = _post_navigation(client, node["action"], data)
    assert succes.status_code == 200
    assert succes.json["etat"] == "succes"
    assert succes.json["destination"] == "/portefeuille"
    with sqlite3.connect(db_path) as db:
        document = db.execute(
            "SELECT type_entite,id_entite,type_document,chemin_fichier "
            "FROM documents WHERE nom_affiche='preuve.txt'"
        ).fetchone()
    assert document[:3] == (
        "bien", "C-B1", "DPE (Diagnostic de Performance Énergétique)"
    )
    assert (uploads / document[3]).read_bytes() == b"DOCUMENT FICTIF NAV"

def test_parent_inconnu_n_est_jamais_preselectionne(app_test):
    jeton = _jeton(app_test)
    _, _, page_bien = _formulaire(
        app_test, f"/biens/ajouter?id_societe=ABSENTE&nav_retour={jeton}"
    )
    assert not page_bien.select_one('select[name="id_societe"] option[selected]')

    _, _, page_locataire = _formulaire(
        app_test, f"/locataires/ajouter?id_bien=ABSENT&nav_retour={jeton}"
    )
    assert not page_locataire.select_one(
        'select[name="id_bien_affecte"] option[selected]'
    )

def test_communication_refus_et_succes_suivent_le_contrat_navigation(
    app_test, db_test
):
    _, _, id_locataire = _seed_dossier(db_test, "COMM")
    jeton = _jeton(app_test)
    node, data, _ = _formulaire(
        app_test,
        f"/communications/ajouter?locataire={id_locataire}&nav_retour={jeton}",
    )
    data.update(
        id_locataire="ABSENT",
        objet="Échange fictif",
        type_communication="Note",
        statut="Envoyé",
    )
    refuse = _post_navigation(app_test, node["action"], data)
    assert refuse.status_code == 422
    assert refuse.json["etat"] == "refus"

    data["id_locataire"] = id_locataire
    succes = _post_navigation(app_test, node["action"], data)
    assert succes.status_code == 200
    assert succes.json["etat"] == "succes"
    assert succes.json["destination"] == "/portefeuille"
    with sqlite3.connect(db_test) as db:
        assert db.execute(
            "SELECT COUNT(*) FROM communications WHERE id_locataire=? AND objet=?",
            (id_locataire, "Échange fictif"),
        ).fetchone()[0] == 1

def test_photos_et_entretien_restent_dans_leur_sous_vue(
    app_test, db_test, tmp_path, monkeypatch
):
    from routes import biens as routes_biens

    _, id_bien, _ = _seed_dossier(db_test, "SUIVI")
    dossier_photos = tmp_path / "photos"
    monkeypatch.setattr(routes_biens, "UPLOAD_DIR_PHOTOS", str(dossier_photos))
    jeton = _jeton(app_test)

    form_photo, photo, _ = _formulaire(
        app_test, f"/biens/{id_bien}/photos?nav_retour={jeton}"
    )
    photo["photos"] = (io.BytesIO(b"IMAGE FICTIVE"), "bien.png")
    photo["legende"] = "Photo fictive"
    resultat_photo = _post_navigation(app_test, form_photo["action"], photo)
    assert resultat_photo.status_code == 200
    assert resultat_photo.json["etat"] == "succes"
    assert resultat_photo.json["destination"].startswith(f"/biens/{id_bien}/photos?")
    assert "nav_retour=" in resultat_photo.json["destination"]

    form_entretien, entretien, _ = _formulaire(
        app_test, f"/biens/{id_bien}/entretien?nav_retour={jeton}"
    )
    entretien.update(type_entretien="Chaudière", periodicite_mois="12")
    resultat_entretien = _post_navigation(
        app_test, form_entretien["action"], entretien
    )
    assert resultat_entretien.status_code == 200
    assert resultat_entretien.json["etat"] == "succes"
    assert resultat_entretien.json["destination"].startswith(
        f"/biens/{id_bien}/entretien?"
    )
    with sqlite3.connect(db_test) as db:
        assert db.execute(
            "SELECT COUNT(*) FROM entretien_bien WHERE id_bien=?",
            (id_bien,),
        ).fetchone()[0] == 1

def test_import_document_conserve_retour_signe_dans_le_formulaire(app_test):
    jeton = _jeton(app_test)
    response = app_test.get(f"/documents/importer?nav_retour={jeton}")
    assert response.status_code == 200
    page = BeautifulSoup(response.text, "html.parser")
    formulaire = page.select_one('form[action*="/documents/importer/analyser"]')
    assert formulaire.select_one('input[name="nav_retour"]')["value"] == jeton
    assert page.select_one("body.layout-unifiee")

def test_amortissement_utilise_shell_a_et_conserve_tableau_print_initialisation(
    app_test, db_test
):
    id_societe, id_bien, _ = _seed_dossier(db_test, "AMORT")
    with sqlite3.connect(db_test) as db:
        db.execute(
            "UPDATE societes SET regime_fiscal='LMNP' WHERE id_societe=?",
            (id_societe,),
        )
        db.execute(
            "UPDATE biens SET valeur_achat=12000000, type_lot='Appartement', "
            "date_acquisition='2024-01-01' "
            "WHERE id_bien=?",
            (id_bien,),
        )
    jeton = _jeton(app_test)
    response = app_test.get(
        f"/biens/{id_bien}/amortissement?nav_retour={jeton}"
    )
    assert response.status_code == 200
    page = BeautifulSoup(response.text, "html.parser")
    assert page.select_one("body.layout-unifiee")
    assert page.select_one('[data-testid="navigation-unifiee"]')
    assert page.select_one('button[onclick="window.print()"]')

    assert "Initialisation volontaire du plan" in page.text
    assert "85 %" in page.text
    assert "Valeur amortissable totale" not in page.text
    with sqlite3.connect(db_test) as db:
        assert db.execute(
            "SELECT COUNT(*) FROM amortissements WHERE id_bien=?", (id_bien,)
        ).fetchone()[0] == 0
        assert db.execute(
            "SELECT COUNT(*) FROM journal_audit WHERE entite_id=? "
            "AND type_action='initialisation_amortissements'", (id_bien,)
        ).fetchone()[0] == 0
    assert response.text.lower().count("<html") == 1

    formulaire = page.select_one('form[action*="/amortissement/init"]')
    data = {
        champ["name"]: champ.get("value", "")
        for champ in formulaire.select("input[name]")
    }
    data["nav_formulaire"] = formulaire["data-nav-formulaire"]
    resultat = _post_navigation(app_test, formulaire["action"], data)
    assert resultat.status_code == 200
    assert resultat.json["etat"] == "succes"
    assert resultat.json["destination"].startswith(
        f"/biens/{id_bien}/amortissement?"
    )
    assert "nav_retour=" in resultat.json["destination"]

    apres = app_test.get(resultat.json["destination"])
    assert apres.status_code == 200
    page_apres = BeautifulSoup(apres.text, "html.parser")
    assert page_apres.select_one("body.layout-unifiee")
    assert page_apres.select_one('[data-testid="navigation-unifiee"]')
    assert page_apres.select_one('button[onclick="window.print()"]')
    assert "Valeur amortissable totale" in page_apres.text
    assert "Valeur nette comptable" in page_apres.text
    assert apres.text.lower().count("<html") == 1
    with sqlite3.connect(db_test) as db:
        plan = db.execute(
            "SELECT * FROM amortissements WHERE id_bien=? ORDER BY id_amort", (id_bien,)
        ).fetchall()
        assert len(plan) == 1
        assert db.execute(
            "SELECT valeur_origine FROM amortissements WHERE id_bien=?", (id_bien,)
        ).fetchone()[0] == 10200000
        db.execute("UPDATE biens SET valeur_achat=13000000 WHERE id_bien=?", (id_bien,))

    formulaire, nouveau_data, _ = _formulaire(app_test, resultat.json["destination"])
    with sqlite3.connect(db_test) as db:
        assert db.execute(
            "SELECT * FROM amortissements WHERE id_bien=? ORDER BY id_amort", (id_bien,)
        ).fetchall() == plan
    rejeu = _post_navigation(app_test, formulaire["action"], nouveau_data)
    assert rejeu.status_code == 200
    assert rejeu.json["etat"] == "succes"
    with sqlite3.connect(db_test) as db:
        assert db.execute(
            "SELECT * FROM amortissements WHERE id_bien=? ORDER BY id_amort", (id_bien,)
        ).fetchall() == plan
        assert db.execute(
            "SELECT COUNT(*) FROM journal_audit WHERE entite_id=? "
            "AND type_action='initialisation_amortissements'", (id_bien,)
        ).fetchone()[0] == 1
