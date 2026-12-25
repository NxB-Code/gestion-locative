"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3
from datetime import date, timedelta
from io import BytesIO

import pytest
from dateutil.relativedelta import relativedelta
from pypdf import PdfReader

AUJ = date(2026, 10, 22)
MENTION = "Majoration de l'art. 22 non applicable (bail commercial ou précaire)"

def _dg():
    from db import depot_garantie
    return depot_garantie

def _texte_html(page):
    texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)).replace("\xa0", " ")
    return html_lib.unescape(texte)

def _texte_pdf(data):
    texte = " ".join(p.extract_text() or "" for p in PdfReader(BytesIO(data)).pages)
    return texte.replace("\xa0", " ")

def _semer(db_path, regime, loyer_bail=70000, indexe=70000, id_loc="loc_g6"):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe) "
                 "VALUES ('soc_g6', 'SCI Fictive G6')")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, "
                 "regime_location) VALUES ('bien_g6', 'soc_g6', '1 rue Fictive G6', 40, ?)",
                 (regime,))
    conn.execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, "
                 "statut_locataire, date_entree_bail, date_expiration_bail, loyer_hc_bail, "
                 "loyer_hc_indexe, charges_bail, depot_garantie) "
                 "VALUES (?, 'bien_g6', 'Locataire Fictif G6', 'Sorti', '2024-01-01', "
                 "'2026-01-01', ?, ?, 8000, 70000)", (id_loc, loyer_bail, indexe))
    conn.commit()
    conn.close()
    return id_loc

def _rest(cles, restitution="", statut="Restitué"):
    return {"montant_dg": 70000, "depot_initial": 70000, "deductions": 0,
            "retenue_loyers": 0, "retenue_degradations": 0, "retenue_nettoyage": 0,
            "retenue_autres": 0, "presence_degradations": 0, "statut": statut,
            "date_remise_cles": cles, "date_restitution": restitution}

def _calc(rest, id_loc="loc_g6"):
    return _dg().calculer_majoration_dg(id_loc, rest, 70000, AUJ)

def _s1():
    return _rest("2026-07-15", "2026-09-20")

def _inserer_rest_en_cours(db_path, id_loc):
    """Documentation retirée de la version publique."""
    cles = date.today() - relativedelta(months=2) - timedelta(days=10)
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO restitutions_dg (id_restitution, id_locataire, date_restitution, "
                 "date_remise_cles, depot_initial, montant_dg, deductions, retenue_loyers, "
                 "montant_restitue, statut, presence_degradations) "
                 "VALUES ('rest_g6', ?, '', ?, 70000, 70000, 0, 0, 70000, 'En cours', 0)",
                 (id_loc, cles.isoformat()))

    conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, archive) "
                 "VALUES ('annule_g6', ?, ?, 1)", (f"{cles:%Y-%m}", id_loc))
    conn.commit()
    conn.close()

def _capter_contextes(flask_app):
    from flask import template_rendered
    vus = []

    def _enregistrer(sender, template, context, **extra):
        vus.append((template.name, dict(context)))

    template_rendered.connect(_enregistrer, flask_app)
    return vus, lambda: template_rendered.disconnect(_enregistrer, flask_app)

def test_h1_commercial_hors_loi_89(db_test):
    _semer(db_test, "Commercial 3-6-9")
    res = _calc(_s1())
    assert res["qualification"] == "hors_loi_89"
    assert (res["majoration"], res["nb_mois"], res["assiette"]) == (0, 0, 0)
    assert (res["net_restant_du"], res["total_a_restituer"]) == (70000, 70000)

def test_h2_precaire_hors_loi_89(db_test):
    _semer(db_test, "Précaire")
    res = _calc(_s1())
    assert res["qualification"] == "hors_loi_89"
    assert (res["majoration"], res["nb_mois"], res["total_a_restituer"]) == (0, 0, 70000)

def test_h3_commercial_sans_loyer_aucune_exception(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, "Commercial 3-6-9", loyer_bail=0, indexe=None)
    res = _calc(_s1())
    assert res["qualification"] == "hors_loi_89" and res["majoration"] == 0

def test_h3_commercial_dates_incoherentes_aucune_exception(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, "Commercial 3-6-9")
    assert _calc(_rest("2026-07-15", "2026-07-01"))["qualification"] == "hors_loi_89"
    assert _calc(_rest("2026-07-15", "2027-03-01"))["qualification"] == "hors_loi_89"
    assert _calc(_rest("pas-une-date", ""))["qualification"] == "hors_loi_89"

def test_h3_precaire_sans_loyer_aucune_exception(db_test):
    _semer(db_test, "Précaire", loyer_bail=0, indexe=0)
    assert _calc(_s1())["qualification"] == "hors_loi_89"

def test_h3_commercial_sans_ligne_de_restitution(db_test):
    _semer(db_test, "Commercial 3-6-9")
    res = _dg().calculer_majoration_dg("loc_g6", None, 70000, AUJ)
    assert (res["qualification"], res["majoration"], res["total_a_restituer"]) == ("hors_loi_89", 0, 70000)

def test_h4_meuble_reste_dans_la_loi(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, "Meublé")
    res = _calc(_s1())
    assert res["qualification"] == "du"
    assert (res["nb_mois"], res["majoration"], res["total_a_restituer"]) == (2, 14000, 84000)

def test_h6_vide_temoin(db_test):
    _semer(db_test, "Vide")
    res = _calc(_s1())
    assert (res["qualification"], res["majoration"]) == ("du", 14000)

@pytest.mark.parametrize("regime", ("", None))
def test_regime_vide_ou_null_comportement_g3(db_test, regime):
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES ('soc_g6', 'S')")
    conn.commit()
    conn.close()
    _semer(db_test, "Vide")
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE biens SET regime_location = ? WHERE id_bien = 'bien_g6'", (regime,))
    conn.commit()
    conn.close()
    assert _calc(_s1())["majoration"] == 14000

def test_bien_introuvable_comportement_g3(db_test):
    _semer(db_test, "Vide")
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE locataires SET id_bien_affecte = 'bien_inexistant' WHERE id_locataire = 'loc_g6'")
    conn.commit()
    conn.close()
    assert _calc(_s1())["majoration"] == 14000

def test_contre_b2_type_lot_commercial_sans_regime_ne_change_rien(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, "Vide")
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE biens SET type_lot = 'Commercial' WHERE id_bien = 'bien_g6'")
    conn.commit()
    conn.close()
    assert _calc(_s1())["majoration"] == 14000

def test_liste_des_regimes_exclus_est_exactement_commercial_et_precaire():
    assert set(_dg().REGIMES_HORS_LOI_89) == {"Commercial 3-6-9", "Précaire"}

def test_h1_ecran_de_sortie_porte_la_mention(db_test, app_test):
    id_loc = _semer(db_test, "Commercial 3-6-9")
    _inserer_rest_en_cours(db_test, id_loc)
    reponse = app_test.get(f"/locataires/{id_loc}/sortie")
    assert reponse.status_code == 200
    texte = _texte_html(reponse.get_data(as_text=True))
    assert MENTION in texte
    assert "Majoration due" not in texte and "à calculer" not in texte
    assert "Montant total à restituer" not in texte

def test_h1_liste_dg_porte_la_mention(db_test, app_test):
    id_loc = _semer(db_test, "Commercial 3-6-9")
    _inserer_rest_en_cours(db_test, id_loc)
    reponse = app_test.get("/dg")
    assert reponse.status_code == 200
    texte = _texte_html(reponse.get_data(as_text=True))
    assert texte.count(MENTION) == 1
    assert "Pénalité :" not in texte and "à calculer" not in texte

def test_h1_bilan_html_et_pdf_portent_la_mention(db_test, app_test):
    from db.operations import calculer_solde_tout_compte
    id_loc = _semer(db_test, "Commercial 3-6-9")
    _inserer_rest_en_cours(db_test, id_loc)
    synthese = calculer_solde_tout_compte(id_loc, date.today().isoformat())["synthese"]
    assert synthese["penalite_retard_dg"] == 0
    assert synthese["penalite_retard_dg_hors_loi_89"] == MENTION
    bilan = app_test.get(f"/locataires/{id_loc}/sortie/bilan")
    assert bilan.status_code == 200
    texte = _texte_html(bilan.get_data(as_text=True))
    assert MENTION in texte and "Pénalité de retard" not in texte
    pdf = app_test.get(f"/locataires/{id_loc}/sortie/bilan/pdf")
    assert pdf.status_code == 200
    assert MENTION in _texte_pdf(pdf.data)

def test_h1_alerte_dg_porte_la_mention(db_test, app_test):
    from db.alertes import get_alertes_dg_delai
    id_loc = _semer(db_test, "Commercial 3-6-9")
    _inserer_rest_en_cours(db_test, id_loc)
    alerte = next(a for a in get_alertes_dg_delai(jours_horizon=100000) if a["id_locataire"] == id_loc)
    assert alerte["qualification"] == "hors_loi_89" and alerte["penalite"] == 0
    texte = _texte_html(app_test.get("/a-traiter").get_data(as_text=True))
    assert "dépôt à rendre, clés remises le" in texte and "deadline dépassée" not in texte
    assert MENTION in texte
    assert "Pénalité :" not in texte and "Majoration à calculer" not in texte

def test_h1_lettre_sans_ligne_de_majoration(db_test, app_test):
    id_loc = _semer(db_test, "Commercial 3-6-9")
    _inserer_rest_en_cours(db_test, id_loc)
    lettre = app_test.get(f"/dg/{id_loc}/lettre")
    assert lettre.status_code == 200
    texte = _texte_html(lettre.get_data(as_text=True))
    assert "Majoration" not in texte and "retard de" not in texte
    assert MENTION not in texte

def test_h6_vide_les_ecrans_gardent_la_majoration_et_pas_la_mention(db_test, app_test):
    id_loc = _semer(db_test, "Vide")
    _inserer_rest_en_cours(db_test, id_loc)
    sortie = _texte_html(app_test.get(f"/locataires/{id_loc}/sortie").get_data(as_text=True))
    assert "Majoration due" in sortie and "140,00" in sortie and MENTION not in sortie
    liste = _texte_html(app_test.get("/dg").get_data(as_text=True))
    assert "140,00" in liste and MENTION not in liste
