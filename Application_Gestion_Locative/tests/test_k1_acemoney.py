"""Documentation retirée de la version publique."""
import io
import sqlite3

import pytest

from routes.dashboard import (
    _analyser_lignes_acemoney,
    _mapper_categorie_acemoney,
)

@pytest.fixture(autouse=True)
def _import_acemoney_allume(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('routes.dashboard.ACEMONEY_OUVERT', True)

SOC = "SOC_K1A"
SOC_AMBIGU = "SOC_K1B"

ENTETE = "Date,Categorie,Tiers,Commentaire,Retrait,Depot,Total\n"

@pytest.mark.parametrize("categorie,attendu", [

    ("Emprunt immobilier", "Autre"),
    ("Remboursement emprunt", "Autre"),
    ("Credit immo", "Autre"),
    ("Crédit immobilier", "Autre"),
    ("Intérêts d'emprunt", "Autre"),

    ("Impôt sur le revenu", "Autre"),
    ("Impot", "Autre"),
    ("Trésor public", "Autre"),
    ("Tresor public acompte IS", "Autre"),
    ("Taxe d'habitation", "Autre"),
    ("CFE", "Autre"),
    ("Cfe 2026", "Autre"),
    ("Prélèvements sociaux", "Autre"),

    ("Taxe foncière", "Taxe foncière"),
    ("Taxe fonciere 2026", "Taxe foncière"),
    ("Impôt foncier", "Taxe foncière"),
    ("Foncier", "Taxe foncière"),
    ("Intérêts", "Intérêts d'emprunt"),
    ("Interets bancaires", "Intérêts d'emprunt"),
    ("Assurance emprunt", "Assurance"),
    ("Travaux", "Travaux / Entretien"),
    ("Inconnue", "Autre"),
])
def test_classement_des_categories(categorie, attendu):
    assert _mapper_categorie_acemoney(categorie) == attendu

def test_reclassement_manuel_reste_prioritaire():
    assert _mapper_categorie_acemoney("Emprunt immobilier", {"emprunt immobilier": "Intérêts d'emprunt"}) \
        == "Intérêts d'emprunt"

def test_une_mensualite_d_emprunt_reste_proposee_au_reclassement():
    """Documentation retirée de la version publique."""
    csv = (ENTETE
           + "01/04/2026,Emprunt immobilier,Banque,Mensualite,800.00,,100.00\n"
           + "02/04/2026,Taxe fonciere,Tresor,TF,450.00,,100.00\n")
    analyse = _analyser_lignes_acemoney(csv, SOC)
    assert set(analyse["categories_non_reconnues"]) == {"Emprunt immobilier"}
    assert analyse["categories_non_reconnues"]["Emprunt immobilier"]["montant_centimes"] == 80000
    par_cat = {l["categorie"]: l for l in analyse["lignes"]}
    assert par_cat["Emprunt immobilier"]["categorie_reconnue"] is False
    assert par_cat["Emprunt immobilier"]["categorie_app"] == "Autre"
    assert par_cat["Taxe fonciere"]["categorie_reconnue"] is True

CSV_IMPORT = (
    ENTETE
    + "10/04/2026,Travaux,Artisan,Plomberie,100.00,,900.00\n"
    + "10/04/2026,Emprunt immobilier,Banque,Mensualite,800.00,,100.00\n"
    + "11/04/2026,Impot sur le revenu,DGFIP,Acompte,300.00,,0.00\n"
    + "12/04/2026,Taxe fonciere 2026,Tresor,TF,450.00,,0.00\n"
    + "13/04/2026,Loyer,Locataire,Avril,,700.00,700.00\n"
    + "14/04/2026,Assurance emprunt,Assureur,Prime,25.00,,675.00\n"
    + "30/12/2025,Travaux,Artisan,Hors exercice,10.00,,665.00\n"
)

def _semer(db_path):
    conn = sqlite3.connect(db_path)
    try:
        for soc in (SOC, SOC_AMBIGU):
            conn.execute(
                "INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive) "
                "VALUES (?, ?, 'SCI', 'IR', 0)", (soc, "Societe " + soc))

        conn.execute("INSERT INTO comptes_bancaires (id_compte, id_societe, libelle, banque, compte_comptable, "
                     "journal, actif, archive) VALUES ('BANK_A', ?, 'Compte A', 'B', '512100', 'BQ', 1, 0)", (SOC,))
        conn.execute("INSERT INTO exercices_comptables (id_exercice, id_societe, date_debut, date_fin, libelle, "
                     "statut, archive) VALUES ('EX_A', ?, '2026-01-01', '2026-12-31', 'Ex A', 'ouvert', 0)", (SOC,))

        for i in (1, 2):
            conn.execute("INSERT INTO comptes_bancaires (id_compte, id_societe, libelle, banque, compte_comptable, "
                         "journal, actif, archive) VALUES (?, ?, 'Compte', 'B', '512100', 'BQ', 1, 0)",
                         (f"BANK_B{i}", SOC_AMBIGU))
        conn.execute("INSERT INTO exercices_comptables (id_exercice, id_societe, date_debut, date_fin, libelle, "
                     "statut, archive) VALUES ('EX_B', ?, '2026-01-01', '2026-12-31', 'Ex B', 'ouvert', 0)",
                     (SOC_AMBIGU,))
        conn.commit()
    finally:
        conn.close()

def _importer(app_test, csv, id_societe=SOC, reclassements=None):
    apercu = app_test.post("/import/acemoney", content_type="multipart/form-data",
                           data={"id_societe": id_societe,
                                 "fichier": (io.BytesIO(csv.encode("utf-8")), "acemoney.csv")})
    assert apercu.status_code == 200
    with app_test.session_transaction() as sess:
        jeton = sess["acemoney_import_preview"]["token"]
    donnees = {"acemoney_action": "confirm", "acemoney_preview_token": jeton}
    donnees.update(reclassements or {})
    return app_test.post("/import/acemoney", data=donnees, follow_redirects=True)

def _lire(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql, params)]
    finally:
        conn.close()

def _releves(db_path, id_societe):
    return {r["libelle"]: r for r in _lire(
        db_path, "SELECT * FROM releve_bancaire WHERE id_societe=?", (id_societe,))}

def _depenses(db_path, id_societe):
    return {r["libelle"]: r for r in _lire(
        db_path, "SELECT * FROM depenses WHERE id_societe=?", (id_societe,))}

def test_import_sens_selon_le_signe_et_compte_exercice_uniques(app_test, db_test):
    _semer(db_test)
    _importer(app_test, CSV_IMPORT)
    releves = _releves(db_test, SOC)
    assert len(releves) == 7
    sens = {lib.split(" — ")[0]: r["sens"] for lib, r in releves.items()}

    assert sorted(r["sens"] for r in releves.values() if r["montant"] < 0) == ["debit"] * 6
    assert [r["sens"] for r in releves.values() if r["montant"] > 0] == ["credit"]
    assert all((r["sens"] == "debit") == (r["montant"] < 0) for r in releves.values()), sens

    en_2026 = [r for r in releves.values() if r["date_operation"] >= "2026-01-01"]
    assert len(en_2026) == 6
    assert {(r["id_compte"], r["id_exercice"]) for r in en_2026} == {("BANK_A", "EX_A")}
    hors = [r for r in releves.values() if r["date_operation"] < "2026-01-01"]
    assert [(r["id_compte"], r["id_exercice"]) for r in hors] == [("BANK_A", "")]

def test_import_rien_n_est_devine_quand_les_comptes_sont_plusieurs(app_test, db_test):
    _semer(db_test)
    _importer(app_test, CSV_IMPORT, id_societe=SOC_AMBIGU)
    releves = _releves(db_test, SOC_AMBIGU)
    assert len(releves) == 7

    assert {(r["id_compte"], r["id_exercice"]) for r in releves.values() if r["date_operation"] >= "2026"} \
        == {("", "EX_B")}
    assert {(r["id_compte"], r["id_exercice"]) for r in releves.values() if r["date_operation"] < "2026"} \
        == {("", "")}
    assert all((r["sens"] == "debit") == (r["montant"] < 0) for r in releves.values())

def test_import_les_depenses_autre_ne_sont_ni_rapprochees_ni_liees(app_test, db_test):
    _semer(db_test)
    reponse = _importer(app_test, CSV_IMPORT)
    depenses = _depenses(db_test, SOC)
    releves = _releves(db_test, SOC)
    categories = {lib: d["categorie"] for lib, d in depenses.items()}

    assert len(depenses) == 6, categories
    autres = {lib: d for lib, d in depenses.items() if d["categorie"] == "Autre"}
    assert sorted(autres) == ["Banque — Mensualite", "DGFIP — Acompte"]
    for lib, dep in autres.items():
        assert dep["rapproche"] == 0 and dep["id_ligne_bancaire"] == "", lib
        assert "A classer" in dep["notes"]

    for lib in autres:
        ligne = releves[lib]
        assert ligne["statut"] == "Non rapproché" and (ligne["id_transaction"] or "") == "", lib

    classees = {lib: d for lib, d in depenses.items() if d["categorie"] != "Autre"}
    assert sorted(d["categorie"] for d in classees.values()) == sorted(
        ["Travaux / Entretien", "Travaux / Entretien", "Taxe foncière", "Assurance"])
    for lib, dep in classees.items():
        assert dep["rapproche"] == 1 and dep["id_ligne_bancaire"] == releves[lib]["id_ligne"], lib
        assert releves[lib]["statut"] == "Rapproché" and releves[lib]["id_transaction"] == dep["id_depense"]

    texte = reponse.get_data(as_text=True)
    assert "2 dépense(s) en catégorie « Autre » à classer" in texte

CSV_MENSUALITE = ENTETE + "10/04/2026,Emprunt immobilier,Banque,Mensualite,800.00,,100.00\n"

def _semer_depense_et_ligne(db_path, id_dep=None, montant_dep=0, jour_dep='2026-04-02',
                            id_ligne=None, montant_ligne=0, jour_ligne='2026-04-05'):
    conn = sqlite3.connect(db_path)
    try:
        if id_dep:
            conn.execute("INSERT INTO depenses (id_depense, date_depense, montant, libelle, categorie, id_societe, "
                         "rapproche, archive) VALUES (?, ?, ?, 'Facture voisine', 'Travaux / Entretien', ?, 0, 0)",
                         (id_dep, jour_dep, montant_dep, SOC))
        if id_ligne:
            conn.execute("INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, "
                         "statut) VALUES (?, ?, ?, 'PRLV ANCIEN', ?, 'debit', 'Non rapproché')",
                         (id_ligne, SOC, jour_ligne, -montant_ligne))
        conn.commit()
    finally:
        conn.close()

def test_la_ligne_autre_n_est_pas_appariee_a_une_depense_etrangere(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    _semer_depense_et_ligne(db_test, id_dep='DEP-PLOMB', montant_dep=80050)
    _importer(app_test, CSV_MENSUALITE)
    plombier = _lire(db_test, "SELECT * FROM depenses WHERE id_depense='DEP-PLOMB'")[0]
    assert plombier["rapproche"] == 0 and plombier["id_ligne_bancaire"] == ""
    (ligne,) = _releves(db_test, SOC).values()
    assert ligne["statut"] == "Non rapproché" and (ligne["id_transaction"] or "") == ""
    autre = [d for d in _depenses(db_test, SOC).values() if d["categorie"] == "Autre"]
    assert len(autre) == 1 and autre[0]["rapproche"] == 0

def test_la_depense_autre_n_attire_pas_une_ancienne_ligne_et_le_reste_est_rapproche(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    _semer_depense_et_ligne(db_test, id_ligne='RB-OLD', montant_ligne=80050, jour_ligne='2026-04-05')
    _semer_depense_et_ligne(db_test, id_dep='DEP-TEMOIN', montant_dep=12000, jour_dep='2026-04-03',
                            id_ligne='RB-TEMOIN', montant_ligne=12000, jour_ligne='2026-04-06')
    _importer(app_test, CSV_MENSUALITE)
    ancien = _lire(db_test, "SELECT * FROM releve_bancaire WHERE id_ligne='RB-OLD'")[0]
    assert ancien["statut"] == "Non rapproché" and (ancien["id_transaction"] or "") == ""
    temoin = _lire(db_test, "SELECT * FROM releve_bancaire WHERE id_ligne='RB-TEMOIN'")[0]
    assert temoin["statut"] == "Rapproché" and temoin["id_transaction"] == "DEP-TEMOIN"
    assert _lire(db_test, "SELECT rapproche FROM depenses WHERE id_depense='DEP-TEMOIN'")[0]["rapproche"] == 1

def test_lignes_exclues_du_rapprochement_automatique_par_la_fonction(db_test):
    """Documentation retirée de la version publique."""
    from db.operations import tenter_rapprochement_auto
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive) "
                     "VALUES (?, 'S', 'SCI', 'IR', 0)", (SOC,))
        for i, (d, m) in enumerate((("DEP-A", 80000), ("DEP-B", 90000)), 1):
            conn.execute("INSERT INTO depenses (id_depense, date_depense, montant, libelle, categorie, id_societe, "
                         "rapproche, archive) VALUES (?, '2026-04-02', ?, 'F', 'Travaux / Entretien', ?, 0, 0)",
                         (d, m, SOC))
            conn.execute("INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, "
                         "statut) VALUES (?, ?, '2026-04-05', 'PRLV', ?, 'debit', 'Non rapproché')",
                         (f"RB-{i}", SOC, -m))
        conn.commit()
        res = tenter_rapprochement_auto(conn, id_societe=SOC, lignes_exclues=['RB-1'])
        conn.commit()
        statuts = {r["id_ligne"]: r["statut"] for r in conn.execute("SELECT id_ligne, statut FROM releve_bancaire")}
    finally:
        conn.close()
    assert statuts == {"RB-1": "Non rapproché", "RB-2": "Rapproché"} and res["depenses"] == 1

def test_import_reclassement_manuel_d_une_mensualite_la_range_et_la_rapproche(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    csv = ENTETE + "10/04/2026,Emprunt immobilier,Banque,Interets du mois,120.00,,100.00\n"
    _importer(app_test, csv, reclassements={"reclassement__emprunt immobilier": "Intérêts d'emprunt"})
    (dep,) = _depenses(db_test, SOC).values()
    assert dep["categorie"] == "Intérêts d'emprunt" and dep["rapproche"] == 1
    assert dep["id_ligne_bancaire"] != ""

def test_import_deux_fois_ne_duplique_rien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    _importer(app_test, CSV_IMPORT)
    _importer(app_test, CSV_IMPORT)
    assert len(_releves(db_test, SOC)) == 7
    assert len(_depenses(db_test, SOC)) == 6
