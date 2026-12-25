"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3
from pathlib import Path

import pytest

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"
LOC, BIEN, REG = "loc_d1s2a5", "bien_d1s2a5", "REG-2025-loc_d1s2a5"
ADRESSE = "12 rue du Siège, 75001 Ville-Test"

def _texte(html):
    texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    texte = html_lib.unescape(texte).strip().replace("\xa0", " ").replace(" ", " ")
    return re.sub(r" ([,.)])", r"\1", texte)

@pytest.fixture
def poser(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    prises = []
    import routes.locatif.regularisations as R
    reel = R.render_template

    def espion(*args, **kwargs):
        html = reel(*args, **kwargs)
        prises.append(html)
        return html
    monkeypatch.setattr(R, "render_template", espion)

    def _poser(regime_bien, regime_bail=None, type_charges="Provision", type_lot="Appartement", statut_bail="Actif",
               signature="2024-01-01", renouvellement="", mode_commercial="", ecart=-5000):
        c = sqlite3.connect(db_test)
        c.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, adresse_siege, archive) "
                  "VALUES ('soc_d1s2a5', 'SCI D1S2A5', ?, 0)", (ADRESSE,))
        c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2, "
                  "archive) VALUES (?, 'soc_d1s2a5', '1 rue D1S2A5', ?, ?, 40.0, 0)", (BIEN, type_lot, regime_bien))
        c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, type_charges, "
                  "mode_charges_commercial, date_dernier_renouvellement, statut_locataire, archive) "
                  "VALUES (?, 'Locataire D1S2A5', ?, ?, ?, ?, 'Actif', 0)",
                  (LOC, BIEN, type_charges, mode_commercial, renouvellement))
        if regime_bail is not None:
            c.execute("INSERT INTO baux (id_locataire, version, statut, date_signature, date_debut, regime_location) "
                      "VALUES (?, 1, ?, ?, '2024-01-01', ?)", (LOC, statut_bail, signature, regime_bail))
        c.execute("INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, "
                  "charges_reelles, ecart, statut, archive) VALUES (?, 2025, ?, 100000, ?, ?, "
                  "'A regulariser', 0)", (REG, LOC, 100000 + ecart, ecart))
        c.execute("INSERT INTO regularisation_lignes (id_reg, ordre, poste, recuperable, montant_total_syndic, "
                  "quote_part_locataire) VALUES (?, 0, 'eau_froide', 1, ?, ?)",
                  (REG, 100000 + ecart, 100000 + ecart))
        c.commit()
        c.close()
        return prises
    return _poser

def _decompte(app_test, prises):
    r = app_test.get(f"/regularisation/{REG}/decompte/pdf")
    assert r.status_code == 200 and r.mimetype == "application/pdf"
    return _texte(prises[-1])

def _notice(app_test, prises):
    r = app_test.get(f"/regularisation/{REG}/notice")
    assert r.status_code == 200
    return _texte(r.get_data(as_text=True))

def _bloc_rendu(page):

    assert "Code de vérification" in page or "Document émis le" in page

def test_vide_decompte_porte_l_article_23(app_test, poser):
    prises = poser("Vide")
    page = _decompte(app_test, prises)
    _bloc_rendu(page)
    assert "Base légale : Article 23 de la loi 89-462 du 6 juillet 1989." in page
    assert ("Conformément à l'article 23 de la loi n°89-462, le présent décompte est adressé au locataire un mois "
            "avant la régularisation des charges") in page
    assert "L. 145-40-2" not in page
    assert "25-10" not in page

def test_vide_notice_porte_l_article_23(app_test, poser):
    prises = poser("Vide")
    page = _notice(app_test, prises)
    assert "Conformément à l'article 23 de la loi n°89-462" in page
    assert "L. 145-40-2" not in page

def test_meuble_provisions_mention_25_10_puis_texte_art_23(app_test, poser):
    prises = poser("Meublé")
    page = _decompte(app_test, prises)
    _bloc_rendu(page)

    mention = ("Base légale : articles 25-10, 1°, et 23 de la loi n° 89-462 du 6 juillet 1989 "
               "(logement meublé loué avec provisions pour charges).")
    assert mention in page
    assert page.count("Base légale") == 1
    assert "Base légale : Article 23" not in page
    assert page.index(mention) < page.index("Conformément à l'article 23 de la loi n°89-462")

def _alerte(motif):
    return f"Cette régularisation est enregistrée, mais {motif} : vérifiez qu'elle était due avant de remettre ce document."

ALERTE_MARQUE = "Cette régularisation est enregistrée"

def _document_sort_avec_alerte_sur_la_page(app_test, prises, motif, base_legale=False):
    """Documentation retirée de la version publique."""
    notice = app_test.get(f"/regularisation/{REG}/notice")
    assert notice.status_code == 200 and notice.mimetype == "text/html"
    page = _texte(notice.get_data(as_text=True))
    assert _alerte(motif) in page and "n'est pas produit" not in page
    assert ("Base légale" in page) is base_legale and "RÉGULARISATION DES CHARGES" in page
    pdf = _decompte(app_test, prises)
    _bloc_rendu(pdf)
    assert ALERTE_MARQUE not in pdf and "n'est pas produit" not in pdf and ("Base légale" in pdf) is base_legale

def test_meuble_au_forfait_regularisation_existante_sort_avec_alerte(app_test, poser):
    """Documentation retirée de la version publique."""
    prises = poser("Meublé", type_charges="Forfait")
    _document_sort_avec_alerte_sur_la_page(app_test, prises, "le bien est aujourd'hui en meublé au forfait",
                                           base_legale=True)

def test_commercial_decompte_code_de_commerce_sans_article_23(app_test, poser):
    prises = poser("Commercial 3-6-9", regime_bail="", signature="2020-01-01")
    page = _decompte(app_test, prises)
    _bloc_rendu(page)
    assert ("Base légale : articles L. 145-40-2 et R. 145-36 du code de commerce. Le présent document constitue "
            "l'état récapitulatif annuel des charges ; les pièces justificatives vous sont communiquées à votre "
            "demande.") in page
    assert "article 23" not in page.lower()
    assert "25-10" not in page

def test_commercial_notice_code_de_commerce_sans_article_23(app_test, poser):
    prises = poser("Commercial 3-6-9", regime_bail="", signature="2020-01-01")
    page = _notice(app_test, prises)
    assert "L. 145-40-2" in page
    assert "article 23" not in page.lower()

@pytest.mark.parametrize("signature,renouvellement,attendu", [
    ("2014-11-06", "", True),
    ("2014-11-05", "", False),
    ("2010-03-01", "2015-03-01", True),
    ("", "", False),
])
def test_commercial_mention_selon_la_date_de_conclusion_ou_de_renouvellement(
        app_test, poser, signature, renouvellement, attendu):
    prises = poser("Commercial 3-6-9", regime_bail="", signature=signature, renouvellement=renouvellement)
    page = _decompte(app_test, prises)
    _bloc_rendu(page)
    assert ("L. 145-40-2" in page) is attendu
    assert ("Base légale" in page) is attendu
    assert "article 23" not in page.lower()

def test_appartement_vide_porte_la_mention_et_le_delai_d_un_mois(app_test, poser):
    prises = poser("Vide", ecart=5000)
    page = _notice(app_test, prises)
    assert "Le locataire est invité à régler le complément" in page
    assert "Conformément à l'article 23 de la loi n°89-462" in page
    assert "un mois calendaire" in page
    assert "décret n°87-713" in page

def test_parking_vide_aucune_mention_ni_delai_d_un_mois(app_test, poser):
    prises = poser("Vide", type_lot="Parking", ecart=5000)
    page = _notice(app_test, prises)
    assert "Le locataire est invité à régler le complément" in page
    assert "article 23" not in page.lower()
    assert "mois calendaire" not in page
    assert "décret n°87-713" not in page
    decompte = _decompte(app_test, prises)
    _bloc_rendu(decompte)
    assert "Base légale" not in decompte
    assert "article 23" not in decompte.lower()

def test_commercial_notice_sans_delai_d_un_mois(app_test, poser):
    prises = poser("Commercial 3-6-9", regime_bail="", signature="2020-01-01", ecart=5000)
    page = _notice(app_test, prises)
    assert "Le locataire est invité à régler le complément" in page
    assert "L. 145-40-2" in page
    assert "mois calendaire" not in page

def test_mobilite_meme_note_provision_regularisation_existante_sort_avec_alerte(app_test, poser):
    prises = poser("Mobilité", type_charges="Provision")
    _document_sort_avec_alerte_sur_la_page(app_test, prises, "le bien est aujourd'hui en bail mobilité")

def test_commercial_au_forfait_contractuel_regularisation_existante_sort_avec_alerte(app_test, poser):
    """Documentation retirée de la version publique."""
    prises = poser("Commercial 3-6-9", regime_bail="", signature="2020-01-01", mode_commercial="forfait_contractuel")
    _document_sort_avec_alerte_sur_la_page(app_test, prises, "la fiche indique aujourd'hui un forfait de charges",
                                           base_legale=True)

def test_commercial_a_provisions_produit_le_decompte(app_test, poser):
    """Documentation retirée de la version publique."""
    prises = poser("Commercial 3-6-9", regime_bail="", signature="2020-01-01", mode_commercial="provisions")
    page = _decompte(app_test, prises)
    assert "Base légale : articles L. 145-40-2" in page

def test_bail_brouillon_ignore_le_regime_du_bien_est_lu(app_test, poser):
    prises = poser("Vide", regime_bail="Commercial 3-6-9", statut_bail="Brouillon")
    page = _decompte(app_test, prises)
    _bloc_rendu(page)
    assert "Base légale : Article 23 de la loi 89-462 du 6 juillet 1989." in page
    assert "L. 145-40-2" not in page

def test_bail_brouillon_recent_repli_sur_le_bail_signe_precedent(app_test, db_test, poser):
    """Documentation retirée de la version publique."""
    prises = poser("Vide")
    c = sqlite3.connect(db_test)
    c.execute("INSERT INTO baux (id_locataire, version, statut, date_signature, date_debut, regime_location) "
              "VALUES (?, 1, 'Actif', '2020-01-01', '2020-01-01', 'Commercial 3-6-9')", (LOC,))
    c.execute("INSERT INTO baux (id_locataire, version, statut, date_signature, date_debut, regime_location) "
              "VALUES (?, 2, 'Brouillon', '', '2024-01-01', 'Vide')", (LOC,))
    c.commit()
    c.close()
    page = _decompte(app_test, prises)
    _bloc_rendu(page)
    assert "Base légale : articles L. 145-40-2" in page
    assert "article 23" not in page.lower()

@pytest.mark.parametrize("regime", ["Précaire", ""])
def test_precaire_inconnu_aucune_mention_decompte(app_test, poser, regime):
    prises = poser(regime)
    page = _decompte(app_test, prises)
    _bloc_rendu(page)
    assert "Document émis le" in page
    assert "Base légale" not in page
    assert "article 23" not in page.lower()
    assert "L. 145-40-2" not in page
    assert "25-10" not in page

@pytest.mark.parametrize("regime", ["Précaire", ""])
def test_precaire_inconnu_aucune_mention_notice(app_test, poser, regime):
    prises = poser(regime)
    page = _notice(app_test, prises)
    assert "charges" in page.lower()
    assert "article 23" not in page.lower()
    assert "L. 145-40-2" not in page

def test_regime_du_bail_prioritaire_sur_celui_du_bien(app_test, poser):
    prises = poser("Vide", regime_bail="Commercial 3-6-9")
    page = _decompte(app_test, prises)
    _bloc_rendu(page)
    assert "L. 145-40-2" in page
    assert "article 23" not in page.lower()

def test_bail_sans_regime_repli_sur_le_bien(app_test, poser):
    prises = poser("Commercial 3-6-9", regime_bail="")
    page = _decompte(app_test, prises)
    assert "L. 145-40-2" in page

def test_adresse_du_bailleur_imprimee(app_test, poser):
    prises = poser("Vide")
    page = _decompte(app_test, prises)
    assert "Société / Bailleur SCI D1S2A5" in page
    assert "Adresse " + ADRESSE in page

def test_source_decompte_sans_cle_morte_adresse_et_accent():
    source = (TEMPLATES_DIR / "regularisation_decompte_locataire_pdf.html").read_text(encoding="utf-8")
    assert "societe['adresse_siege']" in source
    assert "societe['adresse']" not in source
    assert "ce decompte" not in source
    assert "ce décompte vient du logiciel" in source

GRAS = "<strong>Base légale :</strong>"
SUITE_VIDE = "Article 23 de la loi 89-462 du 6 juillet 1989."
SUITE_MEUBLE = ("articles 25-10, 1°, et 23 de la loi n° 89-462 du 6 juillet 1989 "
                "(logement meublé loué avec provisions pour charges).")
SUITE_COMMERCIAL = "articles L. 145-40-2 et R. 145-36 du code de commerce."
COMMERCIAL_REGLAGES = {"regime_bail": "", "signature": "2020-01-01"}

def _brut_decompte(app_test, prises):
    r = app_test.get(f"/regularisation/{REG}/decompte/pdf")
    assert r.status_code == 200 and r.mimetype == "application/pdf"
    return prises[-1]

def _brut_notice(app_test):
    r = app_test.get(f"/regularisation/{REG}/notice")
    assert r.status_code == 200
    return r.get_data(as_text=True)

@pytest.mark.parametrize("regime,reglages,document,suite", [
    ("Vide", {}, "décompte", SUITE_VIDE),
    ("Meublé", {}, "décompte", SUITE_MEUBLE),
    ("Commercial 3-6-9", COMMERCIAL_REGLAGES, "décompte", SUITE_COMMERCIAL),
    ("Meublé", {}, "notice", SUITE_MEUBLE),
    ("Commercial 3-6-9", COMMERCIAL_REGLAGES, "notice", SUITE_COMMERCIAL),
], ids=["decompte_vide", "decompte_meuble", "decompte_commercial", "notice_meuble", "notice_commercial"])
def test_base_legale_en_gras_dans_chaque_document(app_test, poser, regime, reglages, document, suite):
    """Documentation retirée de la version publique."""
    prises = poser(regime, **reglages)
    brut = _brut_decompte(app_test, prises) if document == "décompte" else _brut_notice(app_test)
    assert f"{GRAS} {suite}" in brut
    assert brut.count("Base légale") == 1
    assert brut.count(GRAS) == 1

def test_notice_vide_n_imprime_aucune_ligne_de_base_legale(app_test, poser):
    """Documentation retirée de la version publique."""
    prises = poser("Vide")
    brut = _brut_notice(app_test)
    assert "Conformément à l'article 23 de la loi n°89-462" in _texte(brut)
    assert "Base légale" not in brut

def test_les_gabarits_ecrivent_le_libelle_en_gras_et_jamais_en_texte_simple():
    """Documentation retirée de la version publique."""
    partiel = (TEMPLATES_DIR / "_mention_art23_decompte.html").read_text(encoding="utf-8")
    decompte = (TEMPLATES_DIR / "regularisation_decompte_locataire_pdf.html").read_text(encoding="utf-8")
    notice = (TEMPLATES_DIR / "regularisation_notice.html").read_text(encoding="utf-8")
    assert partiel.count("Base légale") == 2 and partiel.count(GRAS) == 2
    assert decompte.count("Base légale") == 1 and decompte.count(GRAS) == 1
    assert "Base légale" not in notice
    assert "{{ mention_base_legale }}" in partiel and "{{ mention_base_legale }}" in decompte
