import base64
import json
import re

import pdf_service


def _encoder_payload(payload):
    return base64.urlsafe_b64encode(
        json.dumps(payload, ensure_ascii=False).encode("utf-8")
    ).decode("ascii")


def _decoder_token(token):
    return json.loads(base64.urlsafe_b64decode(token.encode("ascii")).decode("utf-8"))


def test_calculer_code_verification_format_stable():
    donnees = {"type": "quittance", "id": "Q-001", "montant": 12500}

    code = pdf_service.calculer_code_verification(donnees, "secret-test")

    assert re.fullmatch(r"[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}", code)
    assert code == pdf_service.calculer_code_verification(donnees, "secret-test")


def test_preparer_trace_authenticite_encode_code_emetteur_algorithme(monkeypatch):
    donnees = {"type": "avis", "id": "A-42"}
    capture = {}

    def fake_qr_base64(contenu):
        capture["contenu"] = contenu
        return "png-base64"

    monkeypatch.setattr(pdf_service, "_generer_qr_base64", fake_qr_base64)

    trace = pdf_service.preparer_trace_authenticite(
        donnees,
        "secret-test",
        "http://localhost:5000",
    )

    assert trace["qr_base64"] == "png-base64"
    assert trace["qr_src"] == "data:image/png;base64,png-base64"
    assert trace["donnees"] == donnees
    assert trace["emetteur"] == "Gestion Locative"
    assert trace["algorithme"] == "HMAC-SHA256-16"

    token = capture["contenu"].rsplit("/verifier/", 1)[1]
    payload = _decoder_token(token)
    assert payload["d"] == donnees
    assert payload["c"] == trace["code_verification"]
    assert payload["e"] == trace["emetteur"]
    assert payload["a"] == trace["algorithme"]


def test_generer_qr_authenticite_conserve_retour_base64_brut(monkeypatch):
    monkeypatch.setattr(pdf_service, "_generer_qr_base64", lambda _contenu: "png-base64")

    resultat = pdf_service.generer_qr_authenticite(
        {"type": "relance", "id": "R-7"},
        "secret-test",
        "http://localhost:5000",
    )

    assert resultat == "png-base64"


def test_verifier_authenticite_accepte_ancien_token_sans_code():
    donnees = {"type": "quittance", "id": "Q-OLD"}
    hash_doc = pdf_service._generer_hash_authenticite(donnees, "secret-test")
    token = _encoder_payload({"d": donnees, "h": hash_doc[:16]})

    resultat = pdf_service.verifier_authenticite(token, "secret-test")

    assert resultat["valide"] is True
    assert resultat["donnees"] == donnees
    assert resultat["code_verification"] == resultat["code_calcule"]
    assert resultat["correspondance_code"] is True
    assert resultat["emetteur"] == "Gestion Locative"
    assert resultat["algorithme"] == "HMAC-SHA256-16"


def test_verifier_authenticite_compare_code_nouveau_token():
    donnees = {"type": "dg", "id": "DG-1"}
    payload = pdf_service._construire_payload_authenticite(donnees, "secret-test")
    token = _encoder_payload(payload)

    resultat = pdf_service.verifier_authenticite(token, "secret-test")

    assert resultat["valide"] is True
    assert resultat["code_verification"] == payload["c"]
    assert resultat["code_calcule"] == payload["c"]
    assert resultat["correspondance_code"] is True


def test_verifier_authenticite_refuse_code_nouveau_token_incoherent():
    donnees = {"type": "dg", "id": "DG-2"}
    payload = pdf_service._construire_payload_authenticite(donnees, "secret-test")
    payload["c"] = "0000-0000-0000-0000"
    token = _encoder_payload(payload)

    resultat = pdf_service.verifier_authenticite(token, "secret-test")

    assert resultat["valide"] is False
    assert resultat["code_verification"] == "0000-0000-0000-0000"
    assert resultat["code_calcule"] != "0000-0000-0000-0000"
    assert resultat["correspondance_code"] is False
