"""Documentation retirée de la version publique."""

import html
import json
import re
import shutil
import sqlite3
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.test_mode_suivi_ui_surfaces import _seed_modes

APP_DIR = Path(__file__).resolve().parent.parent

@pytest.fixture(autouse=True)
def _fichiers_isoles(db_test, tmp_path, monkeypatch):
    import database
    import db.core as core

    monkeypatch.setenv("FLASK_SECRET_KEY", "test-arborescence-isole")
    for nom, dossier in (("UPLOAD_DIR", "uploads"), ("BACKUP_DIR", "backups")):
        chemin = tmp_path / dossier
        chemin.mkdir()
        monkeypatch.setattr(core, nom, str(chemin))
        monkeypatch.setattr(database, nom, str(chemin))
    assert Path(core.__file__).resolve().is_relative_to(APP_DIR)
    assert Path(core.DB_PATH).resolve() == Path(db_test).resolve()

class _ChoixLocataire(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.dans_select = False
        self.selection = []
        self.options = []
        self.feed(body)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "select":
            self.dans_select = attrs.get("name") == "id_locataire"
        elif tag == "option" and self.dans_select:
            self.options.append(attrs.get("value"))
            if "selected" in attrs:
                self.selection.append(attrs.get("value"))

    def handle_endtag(self, tag):
        if tag == "select":
            self.dans_select = False

def _destination_quittances(client, id_locataire):
    """Documentation retirée de la version publique."""
    response = client.get("/espace/gestion_locative", query_string={"id_locataire": id_locataire})
    assert response.status_code == 200
    lien = re.search(r'<a href="([^"]*)">Quittances du locataire</a>', response.get_data(as_text=True))
    if not lien:
        pytest.fail("Locataire absent du dossier locatif")
    return html.unescape(lien.group(1))

@pytest.mark.parametrize("mode", ["complete", "limite"])
def test_carte_quittances_preserve_locataire_sans_generer(app_test, db_test, monkeypatch, mode):
    refs = _seed_modes(db_test)
    id_locataire = refs[mode]["locataire"]
    destination = _destination_quittances(app_test, id_locataire)

    def generation_interdite(**kwargs):
        pytest.fail("Le clic sur Quittances doit ouvrir le choix de période, sans génération")

    for endpoint in ("flux.quittance_apercu", "flux.quittance_pdf", "flux.quittance_trimestrielle"):
        monkeypatch.setitem(app_test.application.view_functions, endpoint, generation_interdite)
    response = app_test.get(destination, follow_redirects=True)
    assert response.status_code == 200
    assert response.request.path == "/quittances"
    assert _ChoixLocataire(response.get_data(as_text=True)).selection == [id_locataire]
    assert 'name="mois"' in response.get_data(as_text=True)

@pytest.mark.parametrize("params", [{}, {"mois": "2026-02"}, {"mois": "incorrect"}])
def test_periode_absente_ou_sans_paiement_conserve_contexte(app_test, db_test, params):
    id_locataire = _seed_modes(db_test)["complete"]["locataire"]
    response = app_test.get("/quittances/a-la-demande", query_string={"id_locataire": id_locataire, **params})
    assert response.status_code == 302
    assert parse_qs(urlsplit(response.location).query).get("id_locataire") == [id_locataire]
    page = app_test.get(response.location)
    assert _ChoixLocataire(page.get_data(as_text=True)).selection == [id_locataire]

def test_mois_choisi_ouvre_document_du_bon_locataire(app_test, db_test):
    refs = _seed_modes(db_test)
    id_locataire = refs["limite"]["locataire"]
    response = app_test.get("/quittances/a-la-demande", query_string={"id_locataire": id_locataire, "mois": "2026-03"})
    assert response.status_code == 302
    assert urlsplit(response.location).path == "/quittances/ui_flux_paid_limite"
    document = app_test.get(response.location)
    assert document.status_code == 200
    body = document.get_data(as_text=True)
    assert "Locataire UI limite" in body
    assert "Locataire UI complete" not in body

@pytest.mark.parametrize("id_locataire", ["inexistant", 'inconnu\"><script>alert(1)</script>', "ui_loc_bank", "ui_loc_patrimoine", "ui_loc_archive"])
def test_contexte_invalide_ou_hors_suivi_ne_selectionne_pas_locataire(app_test, db_test, id_locataire):
    _seed_modes(db_test)
    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT INTO locataires (id_locataire, identite_complete, statut_locataire, archive) VALUES ('ui_loc_archive', 'Locataire archive', 'Actif', 1)")
    for url in ("/quittances", "/quittances/a-la-demande"):
        response = app_test.get(url, query_string={"id_locataire": id_locataire}, follow_redirects=True)
        assert response.status_code == 200
        choix = _ChoixLocataire(response.get_data(as_text=True))
        assert not choix.selection
        assert id_locataire not in choix.options

def test_quittances_sans_contexte_garde_choix_libre_et_modes(app_test, db_test):
    refs = _seed_modes(db_test)
    choix = _ChoixLocataire(app_test.get("/quittances").get_data(as_text=True))
    assert not choix.selection
    assert refs["complete"]["locataire"] in choix.options
    assert refs["limite"]["locataire"] in choix.options
    assert refs["bank"]["locataire"] not in choix.options
    assert refs["patrimoine"]["locataire"] not in choix.options

@pytest.mark.parametrize("actions", [[], [{"priorite": "P1", "titre": '<img src=x onerror="alert(1)">', "detail": 'Détail <b>à vérifier</b>', "lien": '/a-traiter?bien=A&note="test"'}]])
def test_renderer_a3_affiche_memes_actions_echappees(actions):
    """Documentation retirée de la version publique."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node requis pour exécuter le renderer JavaScript")
    source = (APP_DIR / "static/js/cartographie_patrimoine.js").read_text(encoding="utf-8")

    noms = ("escapeHtml", "bandeauAnomalieBien", "row", "ficheLink", "destinationsRowHtml", "destinationsBienAvecLocataire", "dossiersActifs", "libelleOccupation", "sparklineBlocHtml", "actionItemHtml", "actionsSectionHtml", "ficheA3Html")
    fonctions = []
    for nom in noms:
        fonctions.append(re.search(r"^  function " + nom + r"\([^\n]*\).*?^  }", source, re.M | re.S).group())
    constantes = [re.search(r"^  const " + nom + r" = .*?;$", source, re.M).group() for nom in ("BADGE_PRIORITE_CLASS", "SEUIL_ACTIONS_DEUX_COLONNES")]
    script = "\n".join(constantes + fonctions) + "\nconst payload = {}; const bien = " + json.dumps({"id_bien": "B1", "statut_occupation": "vacant", "actions": actions}) + ";\nconsole.log(JSON.stringify({a3: ficheA3Html(bien), actions: actionsSectionHtml(bien.actions)}));"
    resultat = subprocess.run([node, "-e", script], capture_output=True, encoding="utf-8", check=True)
    rendu = json.loads(resultat.stdout)
    assert rendu["actions"] in rendu["a3"]
    assert "<img" not in rendu["a3"]
    if actions:
        assert "&lt;img" in rendu["a3"]
        assert '&amp;note=&quot;test&quot;' in rendu["a3"]
