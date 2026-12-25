"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3

import pytest

LOC, BIEN, REG = "loc_d1s2a4e", "bien_d1s2a4e", "REG-2025-loc_d1s2a4e"

MASTER_BASE_LEGALE = "Base légale : Article 23 de la loi 89-462 du 6 juillet 1989."
MASTER_PHRASE_ART_23 = ("Conformément à l'article 23 de la loi n°89-462, le présent décompte est adressé au locataire un mois "
                        "avant la régularisation des charges, et les pièces justificatives sont tenues à disposition du "
                        "locataire pendant six mois à compter de l'envoi du présent décompte.")
MASTER_PIED_NOTICE = ("Document établi conformément à l'article 23 de la loi n°89-462 du 6 juillet 1989 et au décret "
                      "n°87-713 du 26 août 1987 fixant la liste des charges récupérables.")
MEUBLE_BASE = ("Base légale : articles 25-10, 1°, et 23 de la loi n° 89-462 du 6 juillet 1989 "
               "(logement meublé loué avec provisions pour charges).")
COMMERCIAL_BASE = "Base légale : articles L. 145-40-2 et R. 145-36 du code de commerce."

def _texte(html):
    texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    texte = html_lib.unescape(texte).strip().replace("\xa0", " ").replace(" ", " ")
    return re.sub(r" ([,.)])", r"\1", texte)

@pytest.fixture
def poser(db_test, app_test, monkeypatch):
    prises = []
    import routes.locatif.regularisations as R
    reel = R.render_template

    def espion(*args, **kwargs):
        html = reel(*args, **kwargs)
        prises.append(html)
        return html
    monkeypatch.setattr(R, "render_template", espion)

    def _poser(regime, type_charges, mode_commercial="", signature="2024-01-01", type_lot="Appartement"):
        c = sqlite3.connect(db_test)
        c.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, adresse_siege, archive) "
                  "VALUES ('soc_d1s2a4e', 'SCI D1S2A4E', '1 rue Test', 0)")
        c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2, "
                  "archive) VALUES (?, 'soc_d1s2a4e', '1 rue D1S2A4E', ?, ?, 40.0, 0)", (BIEN, type_lot, regime))
        c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, type_charges, "
                  "mode_charges_commercial, date_dernier_renouvellement, statut_locataire, archive) "
                  "VALUES (?, 'Locataire D1S2A4E', ?, ?, ?, '', 'Actif', 0)", (LOC, BIEN, type_charges, mode_commercial))
        c.execute("INSERT INTO baux (id_locataire, version, statut, date_signature, date_debut, regime_location) "
                  "VALUES (?, 1, 'Actif', ?, '2024-01-01', '')", (LOC, signature))
        c.execute("INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, "
                  "charges_reelles, ecart, statut, archive) VALUES (?, 2025, ?, 100000, 105000, 5000, "
                  "'A regulariser', 0)", (REG, LOC))
        c.execute("INSERT INTO regularisation_lignes (id_reg, ordre, poste, recuperable, montant_total_syndic, "
                  "quote_part_locataire) VALUES (?, 0, 'eau_froide', 1, 105000, 105000)", (REG,))
        c.commit()
        c.close()
        return prises
    return _poser

def _decompte(app_test, prises):
    r = app_test.get(f"/regularisation/{REG}/decompte/pdf")
    assert r.status_code == 200 and r.mimetype == "application/pdf"
    page = _texte(prises[-1])
    assert "Document émis le" in page
    return page

def _notice(app_test):
    r = app_test.get(f"/regularisation/{REG}/notice")
    assert r.status_code == 200
    page = _texte(r.get_data(as_text=True))
    assert "Le locataire est invité à régler le complément" in page
    return page

@pytest.mark.parametrize("regime,type_charges", [("Vide", "Forfait"), ("Vide", "Provision"),
                                                 ("Mixte", "Forfait"), ("Mixte", "Provision")])
def test_vide_et_mixte_article_23_comme_sur_master_quel_que_soit_le_type_de_charges(app_test, poser, regime, type_charges):
    prises = poser(regime, type_charges)
    decompte = _decompte(app_test, prises)
    assert MASTER_BASE_LEGALE in decompte and MASTER_PHRASE_ART_23 in decompte
    assert decompte.index(MASTER_BASE_LEGALE) < decompte.index(MASTER_PHRASE_ART_23)
    assert decompte.count("Base légale") == 1
    notice = _notice(app_test)
    assert MASTER_PHRASE_ART_23 in notice and MASTER_PIED_NOTICE in notice
    assert "un mois calendaire" in notice

def test_vide_au_forfait_meme_mention_que_master_fb4f4dd2_pour_une_regularisation_existante(app_test, poser):
    """Documentation retirée de la version publique."""
    prises = poser("Vide", "Forfait")
    decompte = _decompte(app_test, prises)
    assert f"{MASTER_BASE_LEGALE} {MASTER_PHRASE_ART_23}" in decompte

def test_meuble_aux_provisions_la_table_donne_25_10_et_23(app_test, poser):
    prises = poser("Meublé", "Provision")
    decompte = _decompte(app_test, prises)
    assert f"{MEUBLE_BASE} {MASTER_PHRASE_ART_23}" in decompte
    assert decompte.count("Base légale") == 1
    notice = _notice(app_test)
    assert MEUBLE_BASE in notice and MASTER_PIED_NOTICE in notice

def test_meuble_au_forfait_meme_mention_que_le_meuble_aux_provisions_et_avertissement_sur_la_page(app_test, poser):
    """Documentation retirée de la version publique."""
    prises = poser("Meublé", "Forfait")
    decompte = _decompte(app_test, prises)
    assert f"{MEUBLE_BASE} {MASTER_PHRASE_ART_23}" in decompte
    assert decompte.count("Base légale") == 1 and "Base légale : Article 23" not in decompte
    assert "Cette régularisation est enregistrée" not in decompte
    page = app_test.get(f"/regularisation/{REG}/notice")
    texte = _texte(page.get_data(as_text=True))
    assert ("Cette régularisation est enregistrée, mais le bien est aujourd'hui en meublé au forfait : vérifiez "
            "qu'elle était due avant de remettre ce document.") in texte
    assert MEUBLE_BASE in texte and MASTER_PIED_NOTICE in texte and MASTER_PHRASE_ART_23 in texte
    assert "un mois calendaire" in texte

@pytest.mark.parametrize("type_charges,mode", [("Provision", "provisions"), ("Forfait", "forfait_contractuel"),
                                               ("Forfait", "")])
def test_commercial_recent_la_table_donne_le_code_de_commerce_quel_que_soit_le_mode_de_charges(
        app_test, poser, type_charges, mode):
    prises = poser("Commercial 3-6-9", type_charges, mode_commercial=mode, signature="2020-01-01", type_lot="Local commercial")
    decompte = _decompte(app_test, prises)
    assert COMMERCIAL_BASE in decompte and "article 23" not in decompte.lower()
    notice = _notice(app_test)
    assert "L. 145-40-2" in notice and "article 23" not in notice.lower()

def test_commercial_ancien_aucune_mention(app_test, poser):
    prises = poser("Commercial 3-6-9", "Forfait", signature="2010-01-01", type_lot="Local commercial")
    decompte = _decompte(app_test, prises)
    assert "Base légale" not in decompte and "L. 145-40-2" not in decompte

@pytest.mark.parametrize("regime", ["Précaire", "Mobilité", ""])
@pytest.mark.parametrize("type_charges", ["Forfait", "Provision"])
def test_precaire_mobilite_inconnu_aucune_mention_quel_que_soit_le_type_de_charges(app_test, poser, regime, type_charges):
    prises = poser(regime, type_charges)
    decompte = _decompte(app_test, prises)
    assert "Base légale" not in decompte and "article 23" not in decompte.lower() and "L. 145-40-2" not in decompte
    notice = _notice(app_test)
    assert "article 23" not in notice.lower() and "mois calendaire" not in notice

def test_vide_parking_au_forfait_aucune_mention_la_loi_de_1989_ne_regit_pas_un_parking(app_test, poser):
    prises = poser("Vide", "Forfait", type_lot="Parking")
    decompte = _decompte(app_test, prises)
    assert "Base légale" not in decompte and "article 23" not in decompte.lower()
