def test_route_verifier_affiche_resultat_et_codes(app_test, monkeypatch):
    def faux_resultat(_token, _secret):
        return {
            "valide": True,
            "message": "Signature valide",
            "code_verification": "ABCD-1234-EF56-7890",
            "code_calcule": "ABCD-1234-EF56-7890",
            "emetteur": "Gestion Locative",
            "algorithme": "HMAC-SHA256-16",
            "correspondance_code": True,
            "donnees": {"type": "quittance"},
        }

    monkeypatch.setattr("pdf_service.verifier_authenticite", faux_resultat)

    response = app_test.get("/verifier/token-test")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Document authentique" in html
    assert "Code de vérification" in html
    assert "Code recalculé" in html
    assert "ABCD-1234-EF56-7890" in html
