"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3
from pathlib import Path

import pytest

from services import mention_decompte as M
from tests.test_doc1_s2a_corr3 import ANNEE, _lignes, _seed, _semer_regularisation

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
MARQUE = "Cette régularisation est enregistrée"
MOTIF_FICHE = "la fiche indique aujourd'hui un forfait de charges"
MOTIF_MOBILITE = "le bien est aujourd'hui en bail mobilité"
MOTIF_MEUBLE = "le bien est aujourd'hui en meublé au forfait"

def _alerte(motif):
    return f"Cette régularisation est enregistrée, mais {motif} : vérifiez qu'elle était due avant de remettre ce document."

def _plat(reponse):
    return html_lib.unescape(re.sub(r"\s+", " ", reponse.get_data(as_text=True)))

SITUATIONS = [
    pytest.param("MOB", "Mobilité", "Provision", "", MOTIF_MOBILITE, M.PHRASE_MOBILITE, id="bail_mobilite"),
    pytest.param("MEU", "Meublé", "Forfait", "", MOTIF_MEUBLE, M.PHRASE_MEUBLE_FORFAIT, id="meuble_au_forfait"),
    pytest.param("FOR", "Vide", "Forfait", "", MOTIF_FICHE, "Impossible : Locataire D1C4 FOR est au forfait de charges.",
                 id="fiche_au_forfait_de_charges"),
    pytest.param("COM", "Commercial 3-6-9", "Provision", "forfait_contractuel", MOTIF_FICHE, M.PHRASE_COMMERCIAL_FORFAIT,
                 id="commercial_forfait_contractuel"),
    pytest.param("VCO", "Vide", "Provision", "forfait_contractuel", MOTIF_FICHE, M.PHRASE_FORFAIT_CONTRACTUEL_AUTRE_REGIME,
                 id="vide_au_mode_forfait_contractuel"),
]

def _poser(db_test, suffixe, regime, type_charges, mode, avec_lignes=False):
    """Documentation retirée de la version publique."""
    id_loc, _ = _seed(db_test, suffixe, regime, f"Locataire D1C4 {suffixe}", type_charges, mode)
    _semer_regularisation(db_test, id_loc, ecart=-5000)
    id_reg = f"REG-{ANNEE}-{id_loc}"
    if avec_lignes:
        c = sqlite3.connect(db_test)
        c.execute("INSERT INTO regularisation_lignes (id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
                  "montant_total_syndic, quote_part_locataire, notes) VALUES (?, 1, 'Eau', 0, '', 0, 5000, 5000, '')",
                  (id_reg,))
        c.commit()
        c.close()
    return id_loc, id_reg

def _pages_du_lien_du_decompte(app_test, id_reg):
    """Documentation retirée de la version publique."""
    return {
        "liste": app_test.get(f"/regularisation?annee={ANNEE}"),
        "rapprochement": app_test.get(f"/regularisation/{id_reg}/rapprochement"),
        "rapprochement_generique": app_test.get(f"/rapprochement/regularisation/{id_reg}"),
    }

@pytest.mark.parametrize("suffixe,regime,type_charges,mode,motif,refus", SITUATIONS)
def test_notice_d_une_regularisation_existante_sort_avec_l_avertissement_hors_impression(
        app_test, db_test, suffixe, regime, type_charges, mode, motif, refus):
    _, id_reg = _poser(db_test, suffixe, regime, type_charges, mode)
    reponse = app_test.get(f"/regularisation/{id_reg}/notice")
    assert reponse.status_code == 200 and reponse.mimetype == "text/html"
    page = _plat(reponse)
    assert "RÉGULARISATION DES CHARGES" in page
    assert _alerte(motif) in page
    assert "n'est pas produit" not in page and "Impossible :" not in page
    brut = reponse.get_data(as_text=True)
    assert re.search(r'<div class="no-print" id="avertissement-regularisation"', brut)

@pytest.mark.parametrize("suffixe,regime,type_charges,mode,motif,refus", SITUATIONS)
def test_pdf_du_decompte_sort_sans_l_avertissement(
        app_test, db_test, monkeypatch, suffixe, regime, type_charges, mode, motif, refus):
    import routes.locatif.regularisations as R
    prises = []
    reel = R.render_template

    def espion(*args, **kwargs):
        html = reel(*args, **kwargs)
        prises.append(html)
        return html
    monkeypatch.setattr(R, "render_template", espion)
    _, id_reg = _poser(db_test, suffixe, regime, type_charges, mode)
    reponse = app_test.get(f"/regularisation/{id_reg}/decompte/pdf")
    assert reponse.status_code == 200 and reponse.mimetype == "application/pdf"
    assert reponse.data.startswith(b"%PDF")
    html = _plat_texte(prises[-1])
    assert "Code de vérification" in html or "Document émis le" in html
    assert MARQUE not in html and "vérifiez qu'elle était due" not in html and "n'est pas produit" not in html

def _plat_texte(html):
    return html_lib.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)))

@pytest.mark.parametrize("suffixe,regime,type_charges,mode,motif,refus", SITUATIONS)
def test_chaque_page_qui_offre_le_lien_du_decompte_porte_l_avertissement(
        app_test, db_test, suffixe, regime, type_charges, mode, motif, refus):
    _, id_reg = _poser(db_test, suffixe, regime, type_charges, mode, avec_lignes=True)
    lien = f"/regularisation/{id_reg}/decompte/pdf"
    pages = _pages_du_lien_du_decompte(app_test, id_reg)
    assert set(pages) == {"liste", "rapprochement", "rapprochement_generique"}
    for nom, reponse in pages.items():
        assert reponse.status_code == 200, nom
        assert lien in reponse.get_data(as_text=True), nom
        assert _alerte(motif) in _plat(reponse), nom

def test_liste_les_avertissements_sont_par_ligne_le_jumeau_n_en_a_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    _, reg_mob = _poser(db_test, "MOB", "Mobilité", "Provision", "", avec_lignes=True)
    _, reg_vide = _poser(db_test, "VID", "Vide", "Provision", "", avec_lignes=True)
    brut = app_test.get(f"/regularisation?annee={ANNEE}").get_data(as_text=True)
    lignes = re.split(r"<tr\b", brut)
    ligne_mob = next(c for c in lignes if f"/regularisation/{reg_mob}/decompte/pdf" in c)
    ligne_vide = next(c for c in lignes if f"/regularisation/{reg_vide}/decompte/pdf" in c)
    assert _alerte(MOTIF_MOBILITE) in html_lib.unescape(re.sub(r"\s+", " ", ligne_mob))
    assert MARQUE not in html_lib.unescape(ligne_vide)

@pytest.mark.parametrize("suffixe,regime,type_charges,mode,motif,refus", SITUATIONS)
def test_la_creation_reste_refusee_alors_que_le_document_existant_sort(
        app_test, db_test, suffixe, regime, type_charges, mode, motif, refus):
    id_loc, _ = _seed(db_test, suffixe, regime, f"Locataire D1C4 {suffixe}", type_charges, mode)
    donnees = {"id_locataire": id_loc, "annee": str(ANNEE), "statut": "A régulariser",
               "charges_appelees": "100.00", "charges_reelles": "90.00"}
    reponse = app_test.post("/regularisation/ajouter", data=donnees)
    assert reponse.status_code == 200 and refus in _plat(reponse)
    assert _lignes(db_test, id_loc) == 0
    _semer_regularisation(db_test, id_loc, ecart=-5000)
    assert app_test.get(f"/regularisation/REG-{ANNEE}-{id_loc}/notice").status_code == 200
    assert _lignes(db_test, id_loc) == 1

def test_vide_a_provisions_aucun_avertissement_nulle_part(app_test, db_test, monkeypatch):
    _, id_reg = _poser(db_test, "VID", "Vide", "Provision", "", avec_lignes=True)

    c = sqlite3.connect(db_test)
    c.execute("UPDATE societes SET forme_juridique = 'SCI', capital_social = 1000, rcs = 'RCS fictif', "
              "greffe = 'Ville-Test' WHERE id_societe = 'SOC-D1C3'")
    c.commit()
    c.close()
    lien = f"/regularisation/{id_reg}/decompte/pdf"
    notice = app_test.get(f"/regularisation/{id_reg}/notice")
    assert notice.status_code == 200 and "RÉGULARISATION DES CHARGES" in _plat(notice)
    assert MARQUE not in _plat(notice) and "avertissement-regularisation" not in notice.get_data(as_text=True)
    for nom, reponse in _pages_du_lien_du_decompte(app_test, id_reg).items():
        assert reponse.status_code == 200 and lien in reponse.get_data(as_text=True), nom
        assert MARQUE not in _plat(reponse), nom
        assert "avertissement-regularisation" not in reponse.get_data(as_text=True), nom
    assert app_test.get(lien).status_code == 200

def test_mode_charges_commercial_forfait_contractuel_donne_la_variante_fiche_au_forfait(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_loc, id_reg = _poser(db_test, "COM", "Commercial 3-6-9", "Provision", "forfait_contractuel")
    page = _plat(app_test.get(f"/regularisation/{id_reg}/notice"))
    assert _alerte(MOTIF_FICHE) in page
    assert "bail mobilité" not in page and "meublé au forfait" not in page
    loc = {"id_locataire": id_loc, "regime_location": "Commercial 3-6-9", "type_charges": "Provision",
           "mode_charges_commercial": "forfait_contractuel"}
    assert M.avertissement_regularisation_existante(loc) == _alerte(MOTIF_FICHE)
    assert M.avertissement_regularisation_existante({**loc, "mode_charges_commercial": "provision_charges_reelles"}) is None

def test_la_phrase_vient_de_la_decision_du_refus_un_motif_par_situation():
    """Documentation retirée de la version publique."""
    assert M.avertissement_regularisation_existante({"regime_location": "Vide", "type_charges": "Provision"}) is None
    assert M.avertissement_regularisation_existante(None) is None
    assert M.avertissement_regularisation_du_locataire(None) is None
    assert M.avertissement_de_la_regularisation(None) is None
    assert M.avertissement_regularisation_existante({"regime_location": "Mobilité"}) == _alerte(MOTIF_MOBILITE)
    assert M.avertissement_regularisation_existante(
        {"regime_location": "Mobilité", "type_charges": "Forfait"}) == _alerte(MOTIF_MOBILITE)
    assert M.avertissement_regularisation_existante(
        {"regime_location": "Meublé", "type_charges": "Forfait"}) == _alerte(MOTIF_MEUBLE)
    assert M.avertissement_regularisation_existante(
        {"regime_location": "Vide", "type_charges": "Forfait"}) == _alerte(MOTIF_FICHE)
    assert M.avertissement_regularisation_existante(
        {"regime_location": "Commercial 3-6-9", "mode_charges_commercial": "forfait_contractuel"}) == _alerte(MOTIF_FICHE)

GABARITS_QUI_OFFRENT_LE_LIEN = {"regularisation_liste.html", "regularisation_rapprochement.html"}

def test_un_gabarit_neuf_qui_offre_le_lien_du_decompte_sans_avertissement_casse_ce_test():
    """Documentation retirée de la version publique."""
    offrent = {}
    for gabarit in TEMPLATES.rglob("*.html"):
        texte = gabarit.read_text(encoding="utf-8")
        if re.search(r"regularisation_decompte_pdf|decompte/pdf", texte):
            offrent[gabarit.relative_to(TEMPLATES).as_posix()] = texte
    assert set(offrent) == GABARITS_QUI_OFFRENT_LE_LIEN
    for nom, texte in offrent.items():
        assert "avertissement_regularisation" in texte, nom
