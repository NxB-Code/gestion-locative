from routes.locatif.avis import _calculer_montants_avis

def test_total_avis_deduit_trop_percu():
    loc = {
        "loyer_hc_bail": 70000,
        "loyer_hc_indexe": 60000,
        "charges_bail": 6000,
        "charges_actuelles": 4631,
        "solde_report": -9642,
    }

    montants = _calculer_montants_avis(loc)

    assert montants["total_brut"] == 64631
    assert montants["report_type"] == "credit"
    assert montants["report_abs"] == 9642
    assert montants["total"] == 54989

def test_total_avis_ajoute_arriere():
    loc = {
        "loyer_hc_bail": 50000,
        "charges_bail": 10000,
        "solde_report": 12345,
    }

    montants = _calculer_montants_avis(loc)

    assert montants["total_brut"] == 60000
    assert montants["report_type"] == "arriere"
    assert montants["report_abs"] == 12345
    assert montants["total"] == 72345

def test_total_avis_ne_devient_pas_negatif():
    loc = {
        "loyer_hc_bail": 50000,
        "charges_bail": 10000,
        "solde_report": -90000,
    }

    montants = _calculer_montants_avis(loc)

    assert montants["total_brut"] == 60000
    assert montants["report_type"] == "credit"
    assert montants["total"] == 0

def test_page_avis_affiche_total_net_et_situation(app_test, monkeypatch):
    import routes.locatif.avis as avis_module

    loc = {
        "id_locataire": "LOC-FICTIF-A",
        "identite_complete": "Locataire Test",
        "id_bien_affecte": "BIEN-1",
        "loyer_hc_bail": 70000,
        "loyer_hc_indexe": 60000,
        "charges_bail": 6000,
        "charges_actuelles": 4631,
        "solde_report": -9642,
    }
    monkeypatch.setattr(avis_module, "get_locataires", lambda _statut: [loc])
    monkeypatch.setattr(avis_module, "get_locataire_pour_avis", lambda _id: loc)

    response = app_test.get("/avis?mois=2026-05")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Total à régler" in body
    assert "Trop-perçu déduit" in body

    assert "646,31" in body
    assert "549,89" in body

def test_template_avis_reste_compatible_sans_enrichissement(app_test):
    from flask import render_template

    loc = {
        "id_locataire": "LOC-FICTIF-A",
        "identite_complete": "Locataire Test",
        "id_bien_affecte": "BIEN-1",
        "loyer_hc_bail": 70000,
        "loyer_hc_indexe": 60000,
        "charges_bail": 6000,
        "charges_actuelles": 4631,
        "solde_report": -9642,
    }

    with app_test.application.test_request_context("/avis?mois=2026-05"):
        body = render_template(
            "avis_liste.html",
            locataires=[loc],
            mois="2026-05",
            today_mois="2026-05",
        )

    assert "Trop-perçu déduit" in body

    assert "549,89" in body

def test_template_avis_conserve_filtres_dossiers_fournis(app_test):
    from flask import render_template
    from bs4 import BeautifulSoup
    loc = {'id_locataire': 'LOC-FICTIF', 'identite_complete': 'Locataire fictif',
           'id_bien_affecte': 'BIEN-FICTIF', 'loyer_hc_bail': 70000,
           'loyer_hc_indexe': 60000, 'charges_bail': 6000,
           'charges_actuelles': 4631, 'solde_report': -9642}
    with app_test.application.test_request_context('/avis?mois=2026-05'):
        body = render_template('avis_liste.html', locataires=[loc], mois='2026-05',
            today_mois='2026-05', filtres_dossiers={'societe': 'SOC-FICTIVE', 'bien': 'BIEN-FICTIF'})
    formulaire = BeautifulSoup(body, 'html.parser').select_one('#formAvis')
    assert {el['name']: el['value'] for el in formulaire.select('input[type=hidden]')} == {
        'societe': 'SOC-FICTIVE', 'bien': 'BIEN-FICTIF'}
    assert '549,89' in body and 'Trop-perçu déduit' in body
