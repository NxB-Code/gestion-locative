import os

def _read_template(name: str) -> str:
    path = os.path.join(os.path.dirname(__file__), "..", "templates", name)
    with open(path, encoding="utf-8") as f:
        return f.read()

def test_tresorerie_chart_convertit_centimes_en_euros():
    source = _read_template("tresorerie.html")

    assert "const toEuros" in source
    assert ".map(toEuros)" in source
    assert "const appele" in source and ".map(toEuros);" in source
    assert "const encaisse" in source and ".map(toEuros);" in source
    assert "const projete" in source and ".map(toEuros);" in source
    assert "c.parsed.y.toFixed(2)" in source

def test_tresorerie_kpi_et_tableaux_restent_en_cents_to_euros():

    source = _read_template("tresorerie.html")

    assert source.count("|montant_fr") >= 8

def test_prudence_fiscale_historique_presente_dans_hub_et_rapports():

    hub = _read_template("fiscal_hub.html")
    fiscal_2072 = _read_template("fiscal_2072.html")
    consolidee = _read_template("fiscal_consolidee.html")
    bandeau_mutualise = _read_template("_bandeau_fiscal_qualite.html")

    assert "Avant de préparer votre déclaration" in hub
    assert "restent consultatives" in hub
    assert "fiscal.fiscal_preparation" in hub

    for source in (fiscal_2072, consolidee):
        assert "_bandeau_fiscal_qualite.html" in source

    assert "fiscal.fiscal_preparation" in bandeau_mutualise
