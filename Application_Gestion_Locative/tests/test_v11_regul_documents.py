# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3
from datetime import date
from io import BytesIO

import pytest
from pypdf import PdfReader

ANNEE = 2026
SOC, BIEN, LOC = "SOC_V11", "BIEN_V11", "LOC_V11"

def _executer(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, params)
        conn.commit()
    finally:
        conn.close()

def _semer(db, *, annee=ANNEE, entree="2026-07-01", expiration="2029-06-30", statut="Actif", quote_part=None,
           type_lot="Appartement", regime="Vide", sejours=(), remise_cles=None, depense=100000, lignes=(),
           teom=None, cle=None, provisions=0, charges_reelles=None):
    """Documentation retirée de la version publique."""
    id_reg = f"REG-{annee}-{LOC}"
    _executer(db, "INSERT INTO societes (id_societe, nom_societe, adresse_siege, regime_fiscal, archive) "
                  "VALUES (?, 'SCI Fictive V11', '2 rue Fictive', 'IR', 0)", (SOC,))
    _executer(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2, "
                  "archive) VALUES (?, ?, '1 rue Fictive', ?, ?, 40.0, 0)", (BIEN, SOC, type_lot, regime))
    _executer(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                  "date_expiration_bail, statut_locataire, type_charges, quote_part_charges, archive) "
                  "VALUES (?, 'Locataire Fictif V11', ?, ?, ?, ?, 'Provision', ?, 0)",
              (LOC, BIEN, entree, expiration, statut, quote_part))
    for debut, fin in sejours:
        _executer(db, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin) "
                      "VALUES (?, ?, ?, ?)", (BIEN, LOC, debut, fin))
    if remise_cles:
        _executer(db, "INSERT INTO restitutions_dg (id_restitution, id_locataire, date_remise_cles) "
                      "VALUES ('R-V11', ?, ?)", (LOC, remise_cles))
    if depense is not None:
        _executer(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, "
                      "id_bien, recuperable, archive) VALUES ('DEP-V11', ?, 'Entretien', 'Charge fictive', ?, ?, ?, 1, 0)",
                  (f"{annee}-06-01", depense, SOC, BIEN))
    if teom is not None:
        _executer(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, "
                      "id_bien, recuperable, archive, part_teom) "
                      "VALUES ('TF-V11', ?, 'Taxe foncière', 'Avis fictif', 100000, ?, ?, 0, 0, ?)",
                  (f"{annee}-10-15", SOC, BIEN, teom))
    _executer(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, "
                  "charges_reelles, ecart, statut, cle_teom_pdm, archive) "
                  "VALUES (?, ?, ?, ?, 0, 0, 'A régulariser', ?, 0)", (id_reg, annee, LOC, provisions, cle))
    for ordre, montant in enumerate(lignes):
        _executer(db, "INSERT INTO regularisation_lignes (id_reg, ordre, poste, poste_libre, poste_parent, "
                      "recuperable, montant_total_syndic, quote_part_locataire, notes) "
                      "VALUES (?, ?, 'entretien_communs', 0, '', 1, ?, ?, '')", (id_reg, ordre, montant * 2, montant))
    if charges_reelles is None:
        from db.loyers import calculer_charges_reelles
        charges_reelles = calculer_charges_reelles(LOC, annee)["total"]
    _executer(db, "UPDATE regularisations_charges SET charges_reelles = ?, ecart = ? WHERE id_reg = ?",
              (charges_reelles, charges_reelles - provisions, id_reg))
    return id_reg, charges_reelles

def _serre(texte):
    return re.sub(r"\s+", "", texte)

class _Texte(str):
    """Documentation retirée de la version publique."""

    def __contains__(self, phrase):
        return _serre(phrase) in _serre(str(self))

def _plat(texte):
    return _Texte(re.sub(r"\s+", " ", texte).strip())

def _notice(app_test, id_reg):
    r = app_test.get(f"/regularisation/{id_reg}/notice")
    assert r.status_code == 200

    brut = re.sub(r"<(style|script|title)\b.*?</\1>", " ", r.get_data(as_text=True), flags=re.S)
    texte = _plat(html_lib.unescape(re.sub(r"<[^>]+>", " ", brut)))
    assert "Modalités de règlement" in texte
    return texte

def _decompte(app_test, id_reg):
    r = app_test.get(f"/regularisation/{id_reg}/decompte/pdf")
    assert r.status_code == 200 and r.mimetype == "application/pdf"
    texte = _plat(" ".join(p.extract_text() or "" for p in PdfReader(BytesIO(r.data)).pages))
    assert "Document émis le" in texte
    return texte

def _controle_sejours(annee, attendus):
    """Documentation retirée de la version publique."""
    from db.loyers import calculer_prorata_temporis
    from services.documents_regularisation import sejours_dans_l_annee
    sejours = sejours_dans_l_annee(LOC, annee)
    assert sejours == [(date.fromisoformat(a), date.fromisoformat(b)) for a, b in attendus]
    jours_annee = (date(annee, 12, 31) - date(annee, 1, 1)).days + 1
    jours = sum((b - a).days + 1 for a, b in sejours)
    assert round(jours / jours_annee, 4) == calculer_prorata_temporis(LOC, annee)

def _sans_date_iso_ni_fin_prevue(texte, *fins):
    assert re.search(r"\d{4}-\d{2}-\d{2}", _serre(texte)) is None, texte
    for fin in fins:
        assert fin not in texte

LOGEMENT = "Les charges du logement sont comptées pour cette période : {} %."
HORS_SYNDIC = "Les charges qui ne viennent pas du décompte du syndic sont comptées pour cette période : {} %."

def test_d1_entree_au_1er_juillet_locataire_en_place(db_test, app_test):

    id_reg, total = _semer(db_test)
    assert total == 50410
    _controle_sejours(ANNEE, [("2026-07-01", "2026-12-31")])
    notice, decompte = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    assert "Période couverte : du 01/07/2026 au 31/12/2026, soit 184 jours sur 365." in notice
    assert "Période couverte du 01/07/2026 au 31/12/2026" in decompte
    for texte in (notice, decompte):
        assert LOGEMENT.format("50,41") in texte
        assert "Votre part des charges" not in texte
        _sans_date_iso_ni_fin_prevue(texte, "30/06/2029")
    assert "Prorata temporis" not in notice

def test_d2_entree_en_mars_la_fin_prevue_du_bail_n_est_jamais_imprimee(db_test, app_test):

    id_reg, total = _semer(db_test, entree="2026-03-16", expiration="2029-03-15")
    assert total == 79730
    _controle_sejours(ANNEE, [("2026-03-16", "2026-12-31")])
    notice, decompte = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    assert "Période couverte : du 16/03/2026 au 31/12/2026, soit 291 jours sur 365." in notice
    assert "Période couverte du 16/03/2026 au 31/12/2026" in decompte
    for texte in (notice, decompte):
        assert LOGEMENT.format("79,73") in texte
        _sans_date_iso_ni_fin_prevue(texte, "15/03/2029")

@pytest.mark.parametrize("dossier", [
    {"expiration": "2028-12-31", "sejours": (("2024-01-01", "2026-09-30"),)},
    {"expiration": "2028-12-31", "remise_cles": "2026-09-30"},
    {"expiration": "2026-09-30"},
], ids=["historique", "remise_des_cles", "echeance"])
def test_d3_parti_le_30_septembre(db_test, app_test, dossier):

    id_reg, total = _semer(db_test, entree="2024-01-01", statut="Sorti", **dossier)
    assert total == 74790
    _controle_sejours(ANNEE, [("2026-01-01", "2026-09-30")])
    notice, decompte = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    assert "Période couverte : du 01/01/2026 au 30/09/2026, soit 273 jours sur 365." in notice
    assert "Période couverte du 01/01/2026 au 30/09/2026" in decompte
    for texte in (notice, decompte):
        assert LOGEMENT.format("74,79") in texte
        _sans_date_iso_ni_fin_prevue(texte, "31/12/2028")

def test_d4_parti_puis_revenu_deux_sejours(db_test, app_test):

    id_reg, total = _semer(db_test, entree="2026-10-01", expiration="2029-09-30",
                           sejours=(("2024-01-01", "2026-03-31"), ("2026-10-01", None)))
    assert total == 49860
    _controle_sejours(ANNEE, [("2026-01-01", "2026-03-31"), ("2026-10-01", "2026-12-31")])
    notice, decompte = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    periode = "du 01/01/2026 au 31/03/2026 et du 01/10/2026 au 31/12/2026"
    assert f"Période couverte : {periode}, soit 182 jours sur 365." in notice
    assert f"Période couverte {periode}" in decompte
    for texte in (notice, decompte):
        assert LOGEMENT.format("49,86") in texte
        _sans_date_iso_ni_fin_prevue(texte, "30/09/2029")

def test_d5_annee_complete(db_test, app_test):

    id_reg, total = _semer(db_test, entree="2024-01-01", expiration="2029-12-31")
    assert total == 100000
    _controle_sejours(ANNEE, [("2026-01-01", "2026-12-31")])
    notice, decompte = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    assert "Période couverte du 01/01/2026 au 31/12/2026" in decompte
    assert "Provisions appelées dans l'année" in notice
    assert "Période couverte" not in notice
    for texte in (notice, decompte):
        assert "comptées pour cette période" not in texte and "Votre part des charges" not in texte

def test_d6_annee_bissextile(db_test, app_test):

    id_reg, total = _semer(db_test, annee=2028, entree="2028-07-01", expiration="2031-06-30")
    assert total == 50270
    _controle_sejours(2028, [("2028-07-01", "2028-12-31")])
    notice, decompte = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    assert "Période couverte : du 01/07/2028 au 31/12/2028, soit 184 jours sur 366." in notice
    assert "Période couverte du 01/07/2028 au 31/12/2028" in decompte
    for texte in (notice, decompte):
        assert LOGEMENT.format("50,27") in texte

@pytest.mark.parametrize("entree", ["", "01/07/2026"], ids=["vide", "illisible"])
def test_d7_entree_inconnue_aucune_date_affirmee(db_test, app_test, entree):

    from services.documents_regularisation import sejours_dans_l_annee
    id_reg, total = _semer(db_test, entree=entree)
    assert total == 100000
    assert sejours_dans_l_annee(LOC, ANNEE) is None
    notice, decompte = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    assert "Période couverte Année 2026" in decompte
    assert "Provisions appelées dans l'année" in notice and "Provisions appelées dans l'année" in decompte
    assert "Période couverte" not in notice
    for texte in (notice, decompte):
        assert "comptées pour cette période" not in texte
        _sans_date_iso_ni_fin_prevue(texte, "30/06/2029")

def test_absent_toute_l_annee_la_ligne_de_periode_n_est_pas_imprimee(db_test, app_test):

    id_reg, total = _semer(db_test, entree="2027-03-01", expiration="2030-02-28", depense=None)
    assert total == 0
    _controle_sejours(ANNEE, [])
    notice, decompte = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    assert "Provisions appelées dans l'année" in notice and "Provisions appelées dans l'année" in decompte
    assert "Période couverte" not in decompte and "Période couverte" not in notice

@pytest.mark.parametrize("dossier", [
    {"lignes": (50410,)},
    {"lignes": (50410,), "quote_part": 0.335},
    {"charges_reelles": 50410},
], ids=["syndic", "syndic_et_quote_part", "montant_global"])
def test_d8_montant_deja_part_du_locataire_aucune_phrase_de_reduction(db_test, app_test, dossier):

    id_reg, total = _semer(db_test, depense=None, **dossier)
    assert total == 50410
    if "charges_reelles" in dossier:
        _remettre(db_test, id_reg)
    _controle_sejours(ANNEE, [("2026-07-01", "2026-12-31")])
    notice, decompte = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    assert "Période couverte : du 01/07/2026 au 31/12/2026, soit 184 jours sur 365." in notice
    assert "Période couverte du 01/07/2026 au 31/12/2026" in decompte
    for texte in (notice, decompte):
        assert "comptées pour cette période" not in texte

        assert "Votre part des charges" not in texte and "Quote-part locataire :" not in texte

def test_d9_postes_du_syndic_et_une_depense(db_test, app_test):

    id_reg, total = _semer(db_test, lignes=(30000,))
    assert total == 30000 + 50410
    _controle_sejours(ANNEE, [("2026-07-01", "2026-12-31")])
    for texte in (_notice(app_test, id_reg), _decompte(app_test, id_reg)):
        assert HORS_SYNDIC.format("50,41") in texte
        assert "Les charges du logement sont comptées" not in texte

def test_d10_quote_part_a_deux_decimales(db_test, app_test):

    id_reg, total = _semer(db_test, entree="2024-01-01", expiration="2029-12-31", quote_part=0.335)
    assert total == 33500
    _controle_sejours(ANNEE, [("2026-01-01", "2026-12-31")])
    notice, decompte = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    for texte in (notice, decompte):
        assert "Votre part des charges : 33,50 %." in texte
        assert "comptées pour cette période" not in texte
    assert "34%" not in notice and "Quote-part locataire :" not in notice

def test_teom_seule_la_reduction_est_expliquee(db_test, app_test):

    id_reg, total = _semer(db_test, depense=None, teom=52900, cle=6200)
    assert total == 16533
    for texte in (_notice(app_test, id_reg), _decompte(app_test, id_reg)):
        assert LOGEMENT.format("50,41") in texte

def test_un_local_n_est_pas_appele_logement(db_test, app_test):

    id_reg, total = _semer(db_test, type_lot="Local commercial", regime="Commercial 3-6-9")
    assert total == 50410
    for texte in (_notice(app_test, id_reg), _decompte(app_test, id_reg)):
        assert "Les charges du local sont comptées pour cette période : 50,41 %." in texte
        assert "Les charges du logement" not in texte

@pytest.mark.parametrize("provisions,phrase", [
    (0, "Les charges réelles dépassent les provisions appelées."),
    (100000, "Les provisions appelées dépassent les charges réelles."),
    (50410, "Les provisions appelées sont égales aux charges réelles."),
], ids=["complement", "remboursement", "solde"])
def test_les_provisions_sont_dites_appelees(db_test, app_test, provisions, phrase):

    id_reg, _total = _semer(db_test, provisions=provisions)
    notice, decompte = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    assert phrase in notice
    for texte in (notice, decompte):
        assert "Provisions appelées dans l'année" in texte
        assert "versées" not in texte

def test_texte_de_la_periode():

    from services.documents_regularisation import texte_periode
    trois = [(date(2026, 1, 1), date(2026, 1, 31)), (date(2026, 3, 1), date(2026, 3, 31)),
             (date(2026, 5, 1), date(2026, 5, 31))]
    assert texte_periode(trois, 2026) == ("du 01/01/2026 au 31/01/2026, du 01/03/2026 au 31/03/2026 et "
                                          "du 01/05/2026 au 31/05/2026")
    assert texte_periode(None, 2026) == "Année 2026"
    assert texte_periode([], 2026) == ""

REMIS = "2027-02-20"
A_COMPLETER, A_CORRIGER = "Décompte à compléter avant remise", "Décompte à corriger avant remise"

def _remettre(db, id_reg):
    _executer(db, "UPDATE regularisations_charges SET date_envoi_decompte = ? WHERE id_reg = ?", (REMIS, id_reg))

def _poste(db, id_reg, ordre, code, montant, recuperable=1):
    _executer(db, "INSERT INTO regularisation_lignes (id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
                  "montant_total_syndic, quote_part_locataire, notes) VALUES (?, ?, ?, 0, '', ?, ?, ?, '')",
              (id_reg, ordre, code, recuperable, montant * 2, montant))

def _depense(db, id_dep, categorie, montant):
    _executer(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
                  "recuperable, archive) VALUES (?, '2026-07-01', ?, 'Charge fictive', ?, ?, ?, 1, 0)",
              (id_dep, categorie, montant, SOC, BIEN))

def _dossier(db, postes=(), depenses=(), **semis):
    """Documentation retirée de la version publique."""
    semis = {"entree": "2024-01-01", "expiration": "2029-12-31", "depense": None, **semis}
    id_reg, _zero = _semer(db, charges_reelles=0, **semis)
    for ordre, (code, montant, *recuperable) in enumerate(postes):
        _poste(db, id_reg, ordre, code, montant, *recuperable)
    for rang, (categorie, montant) in enumerate(depenses):
        _depense(db, f"DEP-{rang}", categorie, montant)
    from db.loyers import calculer_charges_reelles
    total = calculer_charges_reelles(LOC, ANNEE)["total"]
    _executer(db, "UPDATE regularisations_charges SET charges_reelles = ?, ecart = ? WHERE id_reg = ?",
              (total, total, id_reg))
    return id_reg, total

def _page(app_test, id_reg):
    """Documentation retirée de la version publique."""
    r = app_test.get(f"/regularisation/{id_reg}/notice")
    assert r.status_code == 200
    brut = r.get_data(as_text=True)
    sans_style = re.sub(r"<(style|script)\b.*?</\1>", " ", brut, flags=re.S)
    return _plat(html_lib.unescape(re.sub(r"<[^>]+>", " ", sans_style))), brut

def _pdf(app_test, id_reg):
    r = app_test.get(f"/regularisation/{id_reg}/decompte/pdf")
    assert r.status_code == 200 and r.mimetype == "application/pdf"
    return _plat(" ".join(p.extract_text() or "" for p in PdfReader(BytesIO(r.data)).pages))

def test_d11_les_postes_sont_nommes_en_francais(db_test, app_test):

    id_reg, total = _dossier(db_test, postes=(("ordures_menageres", 8000), ("electricite_communs", 4500)))
    assert total == 12500
    for texte in (_notice(app_test, id_reg), _decompte(app_test, id_reg)):
        assert "Ordures ménagères (décompte du syndic)" in texte and "Électricité parties communes" in texte
        assert "_" not in texte and "Décompte du syndic" in texte

DEUX_POSTES = (("eau_froide", 20000), ("menage", 10000))

def test_d12_postes_et_depense_toutes_les_lignes_sur_les_deux_documents(db_test, app_test):

    id_reg, total = _dossier(db_test, postes=DEUX_POSTES, depenses=(("Travaux / Entretien", 12000),))
    assert total == 42000
    for texte in (_notice(app_test, id_reg), _decompte(app_test, id_reg)):
        for attendu in ("Eau froide parties communes", "Ménage parties communes", "Travaux / Entretien", "420,00",
                        "Répartition", "Décompte du syndic", "En totalité"):
            assert attendu in texte, attendu
        assert "période couverte" not in texte

def test_repartition_d_une_depense_quote_part_et_periode(db_test, app_test):

    id_reg, _total = _dossier(db_test, depenses=(("Entretien", 100000),), quote_part=0.335, entree="2026-07-01")
    for texte in (_notice(app_test, id_reg), _decompte(app_test, id_reg)):
        assert "Votre part : 33,50 %, période couverte" in texte

def _d13(db):
    id_reg, total = _dossier(db, postes=DEUX_POSTES, depenses=(("Travaux / Entretien", 12000),))
    assert total == 42000
    _depense(db, "DEP-APRES", "Entretien", 5000)
    return id_reg

def test_d13_logement_sans_detail_qui_donne_le_total_page_a_completer(db_test, app_test):

    id_reg = _d13(db_test)
    (notice, brut), decompte = _page(app_test, id_reg), _pdf(app_test, id_reg)
    for texte in (notice, decompte):
        assert A_COMPLETER in texte
        assert PERIME.format("420,00", "470,00") in texte
        assert "Aucun poste" not in texte
        assert "Eau froide" not in texte and "Complément" not in texte and "Provisions" not in texte
    assert f"/regularisation/ajouter?locataire={LOC}&annee={ANNEE}" in brut.replace("&amp;", "&")

def test_d14_le_meme_deja_remis_reste_imprimable(db_test, app_test):

    id_reg = _d13(db_test)
    _remettre(db_test, id_reg)
    notice, decompte = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    assert "420,00" in notice and "420,00" in decompte
    assert ("Ce décompte a déjà été remis le 20/02/2027 : il reste imprimable. Le détail enregistré ne donne pas "
            "son total.") in notice
    assert "déjà été remis" not in decompte and A_COMPLETER not in decompte

    assert "Détail par poste non disponible" in notice and "montant global" not in notice

def test_d15_montant_global_sans_poste_page_a_completer(db_test, app_test):

    id_reg, _total = _semer(db_test, entree="2024-01-01", depense=None, charges_reelles=50000)
    for texte in (_page(app_test, id_reg)[0], _pdf(app_test, id_reg)):
        assert A_COMPLETER in texte and "Aucun poste n'est saisi." in texte and "500,00" in texte
        assert "Provisions" not in texte

def test_d16_montant_global_d_un_local_commercial_le_document_sort(db_test, app_test):

    id_reg, _total = _semer(db_test, entree="2024-01-01", depense=None, charges_reelles=50000,
                            type_lot="Local commercial", regime="Commercial 3-6-9")
    for texte in (_notice(app_test, id_reg), _decompte(app_test, id_reg)):
        assert "500,00" in texte and A_COMPLETER not in texte
    assert "Détail par poste non disponible — charges saisies en montant global" in _notice(app_test, id_reg)

def test_d17_total_nul_sans_poste_recuperable_le_document_sort(db_test, app_test):

    id_reg, total = _dossier(db_test, postes=(("eau_froide", 20000, 0),))
    assert total == 0
    notice, _decompte_sorti = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    assert "aucune charge de ce décompte" in notice and A_COMPLETER not in notice

def test_d18_point_bloquant_deja_remis(db_test, app_test):

    id_reg, total = _dossier(db_test, depenses=(("Ordures ménagères", 10000),), teom=52900, cle=6200)
    (avant, _brut) = _page(app_test, id_reg)
    assert A_CORRIGER in avant
    _remettre(db_test, id_reg)
    for document in (_page(app_test, id_reg)[0], _pdf(app_test, id_reg)):
        assert A_CORRIGER in document and "Double compte de la TEOM" in document
        assert total == 42798 and "427,98" not in document and "Provisions" not in document
    liste = _plat(html_lib.unescape(app_test.get(f"/regularisation?annee={ANNEE}").get_data(as_text=True)))
    assert "Ce décompte ne peut pas sortir, même avec sa date d'envoi. Double compte de la TEOM" in liste
    assert "il reste imprimable" not in liste

def _societe(db, forme, capital, rcs, greffe, siege="2 rue Fictive"):
    _executer(db, "UPDATE societes SET forme_juridique = ?, capital_social = ?, rcs = ?, greffe = ?, "
                  "adresse_siege = ? WHERE id_societe = ?", (forme, capital, rcs, greffe, siege, SOC))

def test_d19_societe_sans_capital_ni_rcs_champs_nommes_a_l_ecran(db_test, app_test):

    id_reg, _total = _semer(db_test)
    _societe(db_test, "SCI", None, "", "Paris")
    notice, decompte = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    for texte in (notice, decompte):
        assert "Siège social : 2 rue Fictive" in texte
    phrase = "Fiche de la société incomplète : il manque son capital social et son numéro RCS."
    assert phrase in notice and phrase not in decompte
    assert f"/societes/{SOC}/modifier" in _page(app_test, id_reg)[1]

def test_d20_bailleur_en_nom_propre_ni_mention_ni_signal(db_test, app_test):

    id_reg, _total = _semer(db_test)
    _societe(db_test, "Nom propre", None, "", "", siege="")
    for texte in (_notice(app_test, id_reg), _decompte(app_test, id_reg)):
        assert "Siège social" not in texte and "Fiche de la société" not in texte

def test_d21_taxe_d_ordures_et_un_poste(db_test, app_test):

    id_reg, total = _dossier(db_test, postes=(("eau_froide", 20000),), teom=10000, cle=6200)
    assert total == 26200
    for texte in (_notice(app_test, id_reg), _decompte(app_test, id_reg)):
        for attendu in ("200,00", "62,00", "262,00", "Part du local : 62,00 %", "Décompte du syndic"):
            assert attendu in texte, attendu

PERIME = ("Le total enregistré est de {} €, mais le détail des charges donne aujourd'hui {} €. Un décompte remis au "
          "locataire doit montrer chaque charge. Ouvrez la fiche et enregistrez-la de nouveau.")
PRESENCE = "Les charges du logement sont comptées au prorata de votre présence dans l'année : {} %."

def test_d22_reduction_sans_date_imprimee(db_test, app_test):

    id_reg, total = _semer(db_test, entree="", statut="Sorti", expiration="2026-09-30")
    assert total == 74790
    for texte in (_notice(app_test, id_reg), _decompte(app_test, id_reg)):
        assert PRESENCE.format("74,79") in texte
        assert "En totalité, prorata de présence" in texte
        assert "cette période" not in texte and "période couverte" not in texte

@pytest.mark.parametrize("semis,total_attendu,phrases,repartition", [

    ({"entree": "2026-07-01"}, 23125, (HORS_SYNDIC.format("50,41"),),
     "Part du local : 62,00 %, période couverte"),

    ({"quote_part": 0.335}, 22077, ("Votre part des charges qui ne viennent pas du décompte du syndic : 33,50 %.",),
     "Part du local : 62,00 %, votre part : 33,50 %"),
], ids=["d23_periode", "d24_quote_part"])
def test_d23_d24_la_taxe_d_ordures_ajoutee_aux_postes_est_expliquee(db_test, app_test, semis, total_attendu,
                                                                    phrases, repartition):
    id_reg, total = _dossier(db_test, postes=(("eau_froide", 20000),), teom=10000, cle=6200, **semis)
    assert total == total_attendu
    for texte in (_notice(app_test, id_reg), _decompte(app_test, id_reg)):
        for phrase in phrases:
            assert phrase in texte, phrase
        assert repartition in texte
        assert "Les charges du logement sont comptées" not in texte

def test_d25_total_venu_d_une_depense_puis_une_depense_de_plus(db_test, app_test):

    id_reg, total = _semer(db_test, entree="2024-01-01", depense=50000)
    assert total == 50000
    _depense(db_test, "DEP-APRES", "Entretien", 5000)
    for texte in (_page(app_test, id_reg)[0], _pdf(app_test, id_reg)):
        assert A_COMPLETER in texte and PERIME.format("500,00", "550,00") in texte
        assert "Aucun poste" not in texte

def test_la_note_d_un_poste_reste_sur_le_decompte_seulement(db_test, app_test):

    id_reg, _total = _dossier(db_test, postes=(("eau_froide", 20000),))
    _executer(db_test, "UPDATE regularisation_lignes SET notes = 'Note fictive a part' WHERE id_reg = ?", (id_reg,))
    notice, decompte = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    assert "Note fictive a part" in decompte
    assert "Eau froide parties communes" in notice and "Note fictive a part" not in notice

def test_d26_total_enregistre_nul_puis_une_depense_page_a_completer(db_test, app_test):

    id_reg, _total = _semer(db_test, entree="2024-01-01", depense=None, provisions=120000, charges_reelles=0)
    _depense(db_test, "DEP-APRES", "Entretien", 50000)
    for texte in (_page(app_test, id_reg)[0], _pdf(app_test, id_reg)):
        assert A_COMPLETER in texte and PERIME.format("0,00", "500,00") in texte
        assert "1 200,00" not in texte

def test_d27_quote_part_avec_un_poste_du_syndic_et_une_depense(db_test, app_test):

    id_reg, total = _dossier(db_test, postes=(("eau_froide", 20000),), depenses=(("Entretien", 100000),),
                             quote_part=0.335)
    assert total == 53500
    for texte in (_notice(app_test, id_reg), _decompte(app_test, id_reg)):
        assert "Votre part des charges qui ne viennent pas du décompte du syndic : 33,50 %." in texte
        assert "Votre part des charges : " not in texte

def test_d28_sorti_sans_date_de_depart_aucune_date_affirmee(db_test, app_test):

    from services.documents_regularisation import sejours_dans_l_annee
    id_reg, _total = _semer(db_test, entree="2024-01-01", statut="Sorti", expiration="")
    assert sejours_dans_l_annee(LOC, ANNEE) is None
    notice, decompte = _notice(app_test, id_reg), _decompte(app_test, id_reg)
    assert "Période couverte Année 2026" in decompte
    for texte in (notice, decompte):
        assert "31/12/2026" not in texte

def _cellules(html):
    """Documentation retirée de la version publique."""
    table = html[html.index('<table class="table"'):]
    table = table[:table.index("</table>")]
    return [[html_lib.unescape(re.sub(r"<[^>]+>", " ", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)]
            for r in re.findall(r"<tr[^>]*>(.*?)</tr>", table, re.S)]

def _centimes(montant):
    return int(re.sub(r"[^\d-]", "", montant.replace("−", "-")))

def _somme_des_parts_de_la_notice(app_test, id_reg):
    """Documentation retirée de la version publique."""
    lignes = _cellules(_page(app_test, id_reg)[1])
    postes = [c for c in lignes if len(c) == 4]
    total = next(c[-1] for c in lignes if c and "Total charges réelles constatées" in c[0])
    assert postes and sum(_centimes(c[-1]) for c in postes) == _centimes(total), lignes
    return postes

@pytest.mark.parametrize("postes,depenses,teom", [
    ((("eau_froide", 20000), ("menage", 10000)), (), None),
    ((), (("Entretien", 100000), ("Travaux / Entretien", 12345)), None),
    ((("eau_froide", 20000),), (("Entretien", 100000),), None),
    ((("eau_froide", 20000),), (), 10000),
], ids=["postes", "depenses", "postes_et_depense", "postes_et_taxe"])
def test_la_somme_des_parts_imprimees_fait_le_total(db_test, app_test, postes, depenses, teom):
    id_reg, _total = _dossier(db_test, postes=postes, depenses=depenses, teom=teom, cle=6200 if teom else None,
                              quote_part=0.335, entree="2026-07-01")
    _somme_des_parts_de_la_notice(app_test, id_reg)

def test_d21_la_ligne_de_la_taxe_cellule_par_cellule(db_test, app_test):

    id_reg, _total = _dossier(db_test, postes=(("eau_froide", 20000),), teom=10000, cle=6200)
    taxe = next(c for c in _somme_des_parts_de_la_notice(app_test, id_reg) if "TEOM" in c[0])
    assert (_centimes(taxe[2]), _centimes(taxe[3])) == (10000, 6200)

def test_trois_postes_dont_un_nul_la_note_reste_en_face_du_sien(db_test, app_test, monkeypatch):
    from xhtml2pdf import pisa
    vu = {}
    vrai = pisa.CreatePDF

    def _espion(source, *args, **kwargs):
        vu["html"] = source.decode("utf-8") if isinstance(source, bytes) else source
        return vrai(source, *args, **kwargs)
    monkeypatch.setattr(pisa, "CreatePDF", _espion)
    id_reg, total = _dossier(db_test, postes=(("eau_froide", 20000), ("menage", 0), ("ascenseur", 10000)))
    assert total == 30000
    _executer(db_test, "UPDATE regularisation_lignes SET notes = 'Note du troisieme' WHERE id_reg = ? AND poste = "
                       "'ascenseur'", (id_reg,))
    _somme_des_parts_de_la_notice(app_test, id_reg)
    _pdf(app_test, id_reg)
    postes = [c for c in _cellules(vu["html"]) if len(c) == 5 and c[0] and "Total" not in c[0]]
    assert [c[0] for c in postes] == ["Eau froide parties communes", "Ménage parties communes", "Ascenseur — entretien"]
    assert ["Note du troisieme" in c[4] for c in postes] == [False, False, True]
