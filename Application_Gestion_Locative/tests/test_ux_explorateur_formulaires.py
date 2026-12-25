"""Documentation retirée de la version publique."""
import io
import sqlite3
from urllib.parse import parse_qs, quote, urlsplit

import pytest
from bs4 import BeautifulSoup

from tests.test_vc02_operations_contextuelles import operations
from tests.test_vc06c_documents import docs, form, soup

def test_annuler_flux_revient_a_la_liste_validee(operations):
    client, _ = operations
    retour = (
        "/flux?carte_interne=1&locataire=VC-L1&mois_debut=2026-08"
        "&mois_fin=2026-08&tri=total_appele&ordre=ASC&page=1"
    )
    response = client.get(
        "/flux/VC-F1/modifier?carte_interne=1&retour_liste=" + quote(retour, safe="")
    )
    assert response.status_code == 200
    page = BeautifulSoup(response.text, "html.parser")
    assert "ux-formulaire" in page.select_one("form[data-carte-formulaire]").find_parent("div", class_="card")["class"]
    actions = page.select_one(".ux-form-actions")
    annuler = actions.select_one("a")
    params = parse_qs(urlsplit(annuler["href"]).query)
    assert urlsplit(annuler["href"]).path == "/flux"
    assert params["locataire"] == ["VC-L1"]
    assert params["mois_debut"] == params["mois_fin"] == ["2026-08"]
    assert params["tri"] == ["total_appele"]
    assert params["ordre"] == ["ASC"]
    assert params["page"] == ["1"]

def test_ajouter_document_affiche_cible_et_type_canonique(docs):
    client, _, _ = docs
    response = client.get(
        "/documents/ajouter?carte_interne=1&type_entite=bien&id_entite=C-B1"
        "&type_document=diagnostic_dpe&retour=/biens/C-B1/documents-obligatoires"
    )
    page = soup(response)
    formulaire = page.select_one("form[data-form-document]")
    assert "ux-formulaire" in formulaire.find_parent("div", class_="row")["class"]
    assert formulaire.select_one(".ux-form-actions")

    contexte = formulaire.select_one(".ux-document-context")
    assert "Adresse fictive 1" in contexte.text
    assert contexte["data-context-societe"] == "Société fictive 1"
    assert contexte["data-context-bien"] == "Adresse fictive 1"
    assert contexte["data-context-locataire"] == ""

    selection = formulaire.select_one("select[name=type_document] option[selected]")
    assert selection["value"] == "DPE (Diagnostic de Performance Énergétique)"
    assert formulaire.select_one("#headingRattach button")["aria-expanded"] == "false"
    assert "show" not in formulaire.select_one("#collapseRattach")["class"]
    assert formulaire.select_one("#headingIdentif button")["aria-expanded"] == "true"
    assert "show" in formulaire.select_one("#collapseIdentif")["class"]

def test_type_post_corrige_prime_apres_refus(docs):
    client, path, folder = docs
    with sqlite3.connect(path) as db:
        db.execute(
            "INSERT INTO documents(id_document,type_entite,id_entite,type_document,nom_fichier,statut) "
            "VALUES ('C-BAIL','locataire','C-L1','Contrat de bail','existant.pdf','Valide')"
        )
    node, data = form(
        client,
        "/documents/ajouter?carte_interne=1&type_entite=locataire&id_entite=C-L1"
        "&type_document=diagnostic_dpe",
    )
    data["type_document"] = "Contrat de bail"
    data["fichier"] = (io.BytesIO(b"%PDF-refus"), "bail.pdf")

    response = client.post(node["action"], data=data)
    page = soup(response)
    assert page.select_one("form[data-carte-etat-saisie=refus]")
    assert page.select_one("select[name=type_document] option[selected]")["value"] == "Contrat de bail"
    assert not any(folder.rglob("*"))

def test_cle_checklist_est_transmise_sans_reduire_les_types(docs):
    client, _, _ = docs
    response = client.get("/biens/C-B1/checklist-documents")
    page = soup(response)
    liens = page.select('.ck-card a.btn[href*="/documents/ajouter"]')
    assert liens
    cles = [parse_qs(urlsplit(lien["href"]).query).get("type_document") for lien in liens]
    assert all(cle and cle[0] for cle in cles)

    ajout = soup(client.get(liens[0]["href"]))
    options = ajout.select("select[name=type_document] option")
    assert len(options) > 10

def test_cle_checklist_sans_equivalent_reste_canonique_et_lisible(docs):
    client, _, _ = docs
    page = soup(client.get(
        "/documents/ajouter?type_entite=bien&id_entite=C-B1"
        "&type_document=rapport_technique_amiante"
    ))
    selection = page.select_one("select[name=type_document] option[selected]")
    assert selection["value"] == "rapport_technique_amiante"
    assert selection.text.strip() == "Rapport technique amiante"
    assert len(page.select("select[name=type_document] option")) > 10

def test_type_document_libre_n_est_pas_injecte(docs):
    client, _, _ = docs
    page = soup(client.get(
        "/documents/ajouter?type_entite=bien&id_entite=C-B1"
        "&type_document=type_invente"
    ))
    assert not page.select_one("select[name=type_document] option[selected]")
    assert "type_invente" not in [o.get("value") for o in page.select("option")]

@pytest.mark.parametrize(
    "valeur_post, valeur_selectionnee",
    [("rapport_technique_amiante", "rapport_technique_amiante"), ("", None)],
)
def test_refus_classique_conserve_valeur_post_hors_catalogue_meme_videe(
    docs, valeur_post, valeur_selectionnee
):
    client, _, folder = docs
    node, data = form(
        client,
        "/documents/ajouter?type_entite=bien&id_entite=C-B1"
        "&type_document=rapport_technique_amiante",
    )
    data["type_document"] = valeur_post
    data["fichier"] = (io.BytesIO(b"fichier refuse"), "piece.exe")

    response = client.post(node["action"], data=data)
    assert response.status_code == 400
    page = BeautifulSoup(response.text, "html.parser")
    selection = page.select_one("select[name=type_document] option[selected]")
    assert (selection["value"] if selection else None) == valeur_selectionnee
    assert not any(folder.rglob("*"))

def test_modifier_represente_type_reconnu_hors_catalogue(docs):
    client, path, _ = docs
    with sqlite3.connect(path) as db:
        db.execute(
            "UPDATE documents SET type_document='rapport_technique_amiante' "
            "WHERE id_document='C-D1'"
        )

    page = soup(client.get("/documents/C-D1/modifier"))
    selection = page.select_one("select[name=type_document] option[selected]")
    assert selection["value"] == "rapport_technique_amiante"
    assert selection.text.strip() == "Rapport technique amiante"

def test_memo_bail_est_specifique_sans_casser_absence_locataire():
    from services.saisie_guidee import _MEMOS, _trouver_memo

    memo_bail = _trouver_memo("Générer ou importer le bail du locataire actif")
    assert memo_bail == _MEMOS["bail"]
    assert "statut En cours" in memo_bail
    assert "PDF" in memo_bail
    assert "ne crée pas ce bail métier" in memo_bail
    assert _trouver_memo("Rattacher un locataire actif") == _MEMOS["locataire_actif"]
