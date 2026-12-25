"""Documentation retirée de la version publique."""
import os
import sys

import pytest
from flask import Flask

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db import alertes as alertes_module
from db import gestion as gestion_module
from db import juridique as juridique_module
from db import loyers as loyers_module
from db import operations as operations_module
from db.alertes import get_toutes_alertes

def _patch_sources_alertes(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(loyers_module, "get_impayes", lambda id_societe=None: [])
    monkeypatch.setattr(loyers_module, "get_alertes_irl", lambda jours_horizon=60, id_societe=None: [
        {
            "identite_complete": "Jean Dupont",
            "revision_forclose": False,
        }
    ])
    monkeypatch.setattr(gestion_module, "get_baux_a_renouveler", lambda jours_horizon=90, id_societe=None: [
        {
            "id_locataire": "loc_test_plein",
            "identite_complete": "Jean Dupont",
        }
    ])
    monkeypatch.setattr(gestion_module, "get_entretiens_en_retard", lambda id_societe=None: [])
    monkeypatch.setattr(operations_module, "get_stats_rapprochement", lambda id_societe=None: {"non_rapproches": 0})
    monkeypatch.setattr(juridique_module, "get_alertes_juridiques", lambda: [])
    monkeypatch.setattr(juridique_module, "get_rss_alertes", lambda: [])

    monkeypatch.setattr(alertes_module, "get_alertes_encadrement", lambda id_societe=None: [])
    monkeypatch.setattr(alertes_module, "get_alertes_baux_dashboard", lambda jours=90, id_societe=None: [
        {
            "id_locataire": "loc_test_plein",
            "identite_complete": "Jean Dupont",
            "adresse_complete": "1 rue Test",
            "jours": 10,
            "date_expiration_bail": "2026-04-20",
        }
    ])
    monkeypatch.setattr(alertes_module, "get_alertes_dg_delai", lambda jours_horizon=30, id_societe=None: [])
    monkeypatch.setattr(alertes_module, "get_alertes_dg_non_restituees", lambda id_societe=None: [])
    monkeypatch.setattr(alertes_module, "get_alertes_dg_manquantes", lambda id_societe=None: [])
    monkeypatch.setattr(alertes_module, "get_documents_expirants", lambda jours=60, id_societe=None: [])
    monkeypatch.setattr(alertes_module, "get_documents_manquants_biens", lambda id_societe=None: [
        {
            "id_bien": "bien_test",
            "document_manquant": "DPE",
            "adresse_complete": "1 rue Test",
        }
    ])
    monkeypatch.setattr(alertes_module, "get_documents_manquants_locataires", lambda id_societe=None: [])
    monkeypatch.setattr(alertes_module, "get_documents_manquants_societes", lambda: [
        {
            "id_societe": "soc_test",
            "document_manquant": "Statuts",
            "nom_societe": "SCI Test",
        }
    ])
    monkeypatch.setattr(alertes_module, "get_alertes_assurance_locataires", lambda jours_horizon=60, id_societe=None: [])
    monkeypatch.setattr(alertes_module, "get_alertes_gli", lambda jours_horizon=60, id_societe=None: [])
    monkeypatch.setattr(alertes_module, "get_alertes_dpe", lambda id_societe=None: [])
    monkeypatch.setattr(alertes_module, "get_alertes_decompte_charges", lambda: [
        {
            "message": "Décompte de charges à envoyer",
            "locataire": "Jean Dupont",
        }
    ])
    monkeypatch.setattr(alertes_module, "get_alertes_travaux_en_cours", lambda id_societe=None: [
        {
            "description": "Peinture cage d'escalier",
            "adresse_complete": "1 rue Test",
            "date_fin": "2026-04-30",
        }
    ])
    monkeypatch.setattr(alertes_module, "get_alertes_sinistres", lambda id_societe=None: [
        {
            "id_bien": "bien_test",
            "type_sinistre": "Fuite",
            "adresse_complete": "1 rue Test",
            "date_sinistre": "2026-04-01",
        }
    ])

@pytest.fixture
def app_test():
    """Documentation retirée de la version publique."""
    app = Flask(__name__)
    app.config["TESTING"] = True

    @app.get("/locataires/<id_locataire>/modifier")
    def locataire_modifier(id_locataire):
        return f"locataire:{id_locataire}"

    @app.get("/biens/<id_bien>/modifier")
    def bien_modifier(id_bien):
        return f"bien:{id_bien}"

    @app.get("/societes/<id_societe>/modifier")
    def societe_modifier(id_societe):
        return f"societe:{id_societe}"

    @app.get("/biens/<id_bien>/entretien")
    def bien_entretien(id_bien):
        return f"entretien:{id_bien}"

    @app.get("/revision")
    def revision():
        return "revision"

    @app.get("/regularisation")
    def regularisation():
        return "regularisation"

    @app.get("/documents")
    def documents():
        return "documents"

    @app.get("/relances")
    def relances():
        return "relances"

    @app.get("/dg")
    def dg():
        return "dg"

    @app.get("/textes_juridiques")
    def textes_juridiques():
        return "textes_juridiques"

    @app.get("/rapprochement")
    def rapprochement():
        return "rapprochement"

    @app.get("/locataires")
    def locataires():
        return "locataires"

    @app.get("/biens")
    def biens():
        return "biens"

    @app.get("/societes")
    def societes():
        return "societes"

    @app.get("/renouvellement")
    def renouvellement():
        return "renouvellement"

    return app

def _assert_not_404(client, lien):
    """Documentation retirée de la version publique."""
    response = client.get(lien, follow_redirects=False)
    assert response.status_code != 404, f"Lien en 404: {lien}"

    if response.status_code in {301, 302, 303, 307, 308}:
        cible = response.headers.get("Location", "")
        assert cible, f"Redirection vide pour le lien: {lien}"
        suivi = client.get(cible, follow_redirects=False)
        assert suivi.status_code != 404, f"Redirection finale en 404: {lien} -> {cible}"

def test_source_alertes_remplace_les_routes_mortes():
    """Documentation retirée de la version publique."""
    source = open(alertes_module.__file__, encoding="utf-8").read()

    assert "_lien_fiche_locataire" in source
    assert "_lien_fiche_bien" in source
    assert "_lien_fiche_societe" in source
    assert "lien='/revision'" in source
    assert "lien='/regularisation'" in source
    assert "fallback='/documents'" in source

    assert 'lien=f"/locataires/{b.get(\'id_locataire\', \'\')}"' not in source
    assert 'lien=f"/locataires/{d.get(\'id_locataire\', \'\')}"' not in source
    assert 'lien=f"/locataires/{a.get(\'id_locataire\', \'\')}"' not in source
    assert 'lien=f"/biens/{d.get(\'id_bien\', \'\')}"' not in source
    assert 'lien=f"/biens/{a.get(\'id_bien\', \'\')}"' not in source
    assert 'lien=f"/societes/{d.get(\'id_societe\', \'\')}"' not in source
    assert "lien='/revisions'" not in source
    assert "lien='/regularisations'" not in source

def test_routes_representatives_des_liens_corriges_repondent_sans_404(app_test):
    """Documentation retirée de la version publique."""
    liens = [
        "/locataires/loc_test_plein/modifier",
        "/biens/bien_test/modifier",
        "/societes/soc_test/modifier",
        "/revision",
        "/regularisation",
        "/documents",
    ]

    with app_test.test_client() as client:
        for lien in liens:
            _assert_not_404(client, lien)

def test_chaque_lien_retourne_par_get_toutes_alertes_evite_les_404(monkeypatch, app_test):
    """Documentation retirée de la version publique."""
    _patch_sources_alertes(monkeypatch)
    liens = sorted({alerte["lien"] for alerte in get_toutes_alertes(id_societe="soc_test") if alerte.get("lien")})

    with app_test.test_client() as client:
        for lien in liens:
            _assert_not_404(client, lien)
