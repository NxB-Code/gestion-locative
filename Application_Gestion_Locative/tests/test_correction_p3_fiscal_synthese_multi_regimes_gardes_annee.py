"""Documentation retirée de la version publique."""
from datetime import date

from flask import Flask

from routes import comptabilite, fiscal

def _synthese_fiscale_vide():
    """Documentation retirée de la version publique."""
    cases = {code: 0 for code in ("211", "221", "222", "223", "224", "225", "227", "229", "230", "250")}
    return {
        "total_loyers_encaisses": 0,
        "total_loyers_appeles":   0,
        "total_charges":          0,
        "revenu_foncier_net":     0,
        "lignes":                 [],
        "societes":               [],
        "colonnes_visibles":      [],
        "total": {"cases": cases, "total_charges": 0, "revenu_net": 0,
                  "loyers_appeles": 0, "loyers_encaisses": 0, "charges_encaissees": 0},
    }

def _synthese_2044(loyers_bruts=500000, revenu_net=400000):
    """Documentation retirée de la version publique."""
    return {
        "annee":        2026,
        "id_societe":   "QA-SOC-IR",
        "loyers_bruts": loyers_bruts,
        "lignes": {
            "211": {"label": "Loyers bruts encaissés", "montant": loyers_bruts},
            "261": {"label": "Revenu (ou déficit) foncier net", "montant": revenu_net},
        },
        "total_charges":          loyers_bruts - revenu_net,
        "revenu_net":             revenu_net,
        "charges_par_categorie":  {},
    }

def _build_app_et_contexte(monkeypatch, societes, synthese_2044=None, synthese_v2=None):
    """Documentation retirée de la version publique."""
    app = Flask(__name__)
    app.secret_key = "cle-test"
    app.register_blueprint(fiscal.bp)

    monkeypatch.setattr(fiscal, "get_societes", lambda: societes)
    monkeypatch.setattr(fiscal, "get_annees_flux", lambda: ["2024", "2025", "2026"])

    monkeypatch.setattr(fiscal, "get_synthese_fiscale", lambda a, calculs_ir=None: _synthese_fiscale_vide())
    monkeypatch.setattr(
        fiscal, "get_synthese_2044",

        lambda s, a, **options: synthese_2044 if synthese_2044 is not None else _synthese_2044(0, 0),
    )
    monkeypatch.setattr(
        fiscal, "get_synthese_fiscale_v2",
        lambda a, id_societe=None, **options: {"societes": [synthese_v2]} if synthese_v2 else {"societes": []},
    )
    monkeypatch.setattr(fiscal, "fetchall", lambda q, p=None: [])
    monkeypatch.setattr(fiscal, "get_tva_collectee_lmnp", lambda a, s, **kw: None)

    monkeypatch.setattr(
        fiscal, "get_totaux_versements_gestionnaire_annee",
        lambda id_societe, annee: {
            "nb_versements": 0, "total_loyer_brut": 0, "total_honoraires": 0,
            "total_autres_retenues": 0, "total_net_recu": 0,
        },
    )

    monkeypatch.setattr(fiscal, "points_provisoires_2072", lambda *a, **kw: None)

    monkeypatch.setattr(fiscal, "annee_plancher", lambda conn=None: 2025)
    monkeypatch.setattr(fiscal, "libelle_plancher", lambda conn=None: "01/01/2025")

    def fetchone_societes(requete, params=()):
        assert "FROM societes" in requete, requete
        return next((s for s in societes if s["id_societe"] == params[0]), None)

    monkeypatch.setattr(comptabilite, "fetchone", fetchone_societes)

    captured = {}

    def fake_render_template(template_name, **kwargs):
        captured["template"] = template_name
        captured["kwargs"]   = kwargs
        return ""

    monkeypatch.setattr(fiscal, "render_template", fake_render_template)

    return app, captured

def test_fiscal_synthese_annee_invalide_ne_crashe_pas(monkeypatch):
    """Documentation retirée de la version publique."""
    societes = [{"id_societe": "QA-SOC-IR", "regime_fiscal": "IR"}]
    app, captured = _build_app_et_contexte(
        monkeypatch, societes, synthese_2044=_synthese_2044(500000, 300000),
    )

    import db.revision_irl as revision_irl
    monkeypatch.setattr(revision_irl, "aujourdhui", lambda: date(2027, 6, 1))
    with app.test_request_context("/fiscal?societe=QA-SOC-IR&annee=abc"):
        fiscal.fiscal_synthese()

    annee_canonique = "2026"
    assert captured["template"] == "fiscal_synthese.html"
    assert captured["kwargs"]["annee"] == annee_canonique, (
        f"Attendu annee canonique {annee_canonique}, recu {captured['kwargs']['annee']}"
    )

def test_fiscal_synthese_regime_ir_loyers_eleves_regime_info_complet(monkeypatch):
    """Documentation retirée de la version publique."""
    societes = [{"id_societe": "QA-SOC-IR", "regime_fiscal": "IR"}]
    app, captured = _build_app_et_contexte(
        monkeypatch, societes,
        synthese_2044=_synthese_2044(loyers_bruts=5000000, revenu_net=3000000),
    )

    with app.test_request_context("/fiscal?societe=QA-SOC-IR&annee=2026"):
        fiscal.fiscal_synthese()

    regime_info = captured["kwargs"]["regime_info"]

    for cle in ("regime_obligatoire", "regime_optimal", "message", "type",
                "abattement_micro", "imposable_micro", "imposable_reel"):
        assert cle in regime_info, f"Champ manquant dans regime_info : {cle}"

    assert regime_info["regime_obligatoire"] == "réel"
    assert regime_info["regime_optimal"] == ""
    assert regime_info["abattement_micro"] == 0
    assert regime_info["imposable_micro"] == 0
    assert regime_info["imposable_reel"] == 3000000

def test_fiscal_synthese_regime_ir_loyers_faibles_comparaison_presente(monkeypatch):
    """Documentation retirée de la version publique."""

    societes = [{"id_societe": "QA-SOC-IR", "regime_fiscal": "IR", "forme_juridique": "Nom propre"}]
    app, captured = _build_app_et_contexte(
        monkeypatch, societes,
        synthese_2044=_synthese_2044(loyers_bruts=10000, revenu_net=5000),
    )

    with app.test_request_context("/fiscal?societe=QA-SOC-IR&annee=2026"):
        fiscal.fiscal_synthese()

    regime_info = captured["kwargs"]["regime_info"]
    assert regime_info["regime_optimal"] in ("réel", "micro-foncier")
    assert regime_info["abattement_micro"] > 0
    assert regime_info["imposable_micro"] > 0

def test_fiscal_synthese_micro_foncier_compare_des_centimes(monkeypatch):
    """Documentation retirée de la version publique."""

    societes = [{"id_societe": "QA-SOC-IR", "regime_fiscal": "IR", "forme_juridique": "Nom propre"}]

    app, captured = _build_app_et_contexte(
        monkeypatch, societes,
        synthese_2044=_synthese_2044(loyers_bruts=1_499_900, revenu_net=900_000),
    )
    with app.test_request_context("/fiscal?societe=QA-SOC-IR&annee=2026"):
        fiscal.fiscal_synthese()
    assert captured["kwargs"]["regime_info"]["regime_obligatoire"] == ""
    assert captured["kwargs"]["regime_info"]["imposable_micro"] == 1_049_930

    app, captured = _build_app_et_contexte(
        monkeypatch, societes,
        synthese_2044=_synthese_2044(loyers_bruts=1_500_100, revenu_net=900_000),
    )
    with app.test_request_context("/fiscal?societe=QA-SOC-IR&annee=2026"):
        fiscal.fiscal_synthese()
    assert captured["kwargs"]["regime_info"]["regime_obligatoire"] == "réel"
    assert captured["kwargs"]["regime_info"]["imposable_micro"] == 0

def test_fiscal_synthese_regime_lmnp_skip_2044(monkeypatch, db_test):
    """Documentation retirée de la version publique."""
    societes = [{"id_societe": "QA-SOC-LMNP", "regime_fiscal": "LMNP"}]
    synthese_v2_lmnp = {

        "id_societe":    "QA-SOC-LMNP",
        "nom_societe":   "Société QA-SOC-LMNP",
        "regime_fiscal": "LMNP",
        "formulaire":    "2031",
        "alertes":       [],
        "lignes":        [],
        "totaux":        {"loyers_bruts": 0, "amortissements": 0},
        "lignes_formulaire": {
            "recettes_bic":         0,
            "charges_bic":          0,
            "resultat_avant_amort": 0,
            "amortissements_bic":   0,
            "amort_deductible":     0,
            "amort_differe":        0,
            "resultat_bic":         0,
        },
    }
    app, captured = _build_app_et_contexte(
        monkeypatch, societes, synthese_v2=synthese_v2_lmnp,
    )

    with app.test_request_context("/fiscal?societe=QA-SOC-LMNP&annee=2026"):
        fiscal.fiscal_synthese()

    assert captured["kwargs"]["synthese_2044"] is None, (
        "synthese_2044 ne doit pas etre calcule pour un regime amortissable."
    )
    assert captured["kwargs"]["regime_info"] == {}, (
        "regime_info doit rester vide pour un regime amortissable."
    )
    assert captured["kwargs"]["synthese_v2"] is not None, (
        "synthese_v2 doit etre rempli pour LMNP."
    )

def test_fiscal_synthese_regime_is_skip_2044(monkeypatch, db_test):
    """Documentation retirée de la version publique."""
    societes = [{"id_societe": "QA-SOC-IS", "regime_fiscal": "IS"}]
    synthese_v2_is = {

        "id_societe":        "QA-SOC-IS",
        "nom_societe":       "Société QA-SOC-IS",
        "regime_fiscal":     "IS",
        "formulaire":        "2065",
        "alertes":           [],
        "lignes":            [],
        "totaux":            {"loyers_bruts": 0, "amortissements": 0},
        "lignes_formulaire": {
            "resultat_avant_amort_is": 0,
            "amortissements_is":       0,
            "resultat_fiscal_is":      0,
            "is_tranche_reduite":      0,
            "is_tranche_normale":      0,
            "is_total":                0,
        },
    }
    app, captured = _build_app_et_contexte(
        monkeypatch, societes, synthese_v2=synthese_v2_is,
    )

    with app.test_request_context("/fiscal?societe=QA-SOC-IS&annee=2026"):
        fiscal.fiscal_synthese()

    assert captured["kwargs"]["synthese_2044"] is None
    assert captured["kwargs"]["regime_info"] == {}
    assert captured["kwargs"]["synthese_v2"] is not None

def test_fiscal_synthese_regime_vide_utilise_2044(monkeypatch):
    """Documentation retirée de la version publique."""
    societes = [{"id_societe": "QA-SOC-VIDE", "regime_fiscal": ""}]
    app, captured = _build_app_et_contexte(
        monkeypatch, societes,
        synthese_2044=_synthese_2044(loyers_bruts=0, revenu_net=0),
    )

    with app.test_request_context("/fiscal?societe=QA-SOC-VIDE&annee=2026"):
        fiscal.fiscal_synthese()

    assert captured["kwargs"]["synthese_2044"] is not None

    regime_info = captured["kwargs"]["regime_info"]
    for cle in ("abattement_micro", "imposable_micro", "imposable_reel",
                "regime_obligatoire", "regime_optimal", "message", "type"):
        assert cle in regime_info

def test_template_fiscal_synthese_garde_comparaison_corrigee():
    """Documentation retirée de la version publique."""
    import os
    template_path = os.path.join(
        os.path.dirname(__file__), "..", "templates", "fiscal_synthese.html",
    )
    with open(template_path, encoding="utf-8") as f:
        source = f.read()

    assert "regime_info.get('imposable_micro') is defined" not in source, (
        "La garde cassee 'is defined' sur un dict est revenue dans le template."
    )
    assert "regime_info.get('regime_optimal')" in source, (
        "La garde corrigee sur regime_optimal est absente du template."
    )
