"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path

import pytest
from dateutil.relativedelta import relativedelta
from pypdf import PdfReader

AUJ = date(2026, 10, 22)
RACINE = Path(__file__).resolve().parent.parent

def _dg():
    from db import depot_garantie
    return depot_garantie

def _texte_html(page):
    texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)).replace("\xa0", " ")
    return html_lib.unescape(texte)

def _texte_pdf(data):
    texte = " ".join(p.extract_text() or "" for p in PdfReader(BytesIO(data)).pages)
    return texte.replace("\xa0", " ")

def _semer(db_path, loyer_bail=70000, indexe=70000, charges=8000, depot=70000,
           revisions=(), id_loc="loc_g3"):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe) "
                 "VALUES ('soc_g3', 'SCI Fictive G3')")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2) "
                 "VALUES ('bien_g3', 'soc_g3', '1 rue Fictive G3', 40)")
    conn.execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, "
                 "statut_locataire, date_entree_bail, date_expiration_bail, loyer_hc_bail, "
                 "loyer_hc_indexe, charges_bail, depot_garantie) "
                 "VALUES (?, 'bien_g3', 'Locataire Fictif G3', 'Sorti', '2024-01-01', "
                 "'2026-01-01', ?, ?, ?, ?)",
                 (id_loc, loyer_bail, indexe, charges, depot))
    for date_revision, ancien, nouveau in revisions:
        conn.execute("INSERT INTO historique_revisions (id_locataire, date_revision, "
                     "ancien_loyer, nouveau_loyer) VALUES (?, ?, ?, ?)",
                     (id_loc, date_revision, ancien, nouveau))
    conn.commit()
    conn.close()
    return id_loc

def _rest(cles, restitution="", statut="Restitué", degradations=0, **retenues):
    """Documentation retirée de la version publique."""
    ligne = {"montant_dg": 70000, "depot_initial": 70000, "deductions": 0,
             "retenue_loyers": 0, "retenue_degradations": 0, "retenue_nettoyage": 0,
             "retenue_autres": 0, "presence_degradations": degradations,
             "statut": statut, "date_remise_cles": cles, "date_restitution": restitution}
    ligne.update(retenues)
    return ligne

def _calc(rest, depot=70000, id_loc="loc_g3", aujourdhui=AUJ):
    return _dg().calculer_majoration_dg(id_loc, rest, depot, aujourdhui)

def _inserer_rest(db_path, id_loc, cles, restitution="", statut="En cours", degradations=0,
                  loyers=0, deductions=0, depot=70000):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO restitutions_dg (id_restitution, id_locataire, date_restitution, "
                 "date_remise_cles, depot_initial, montant_dg, deductions, retenue_loyers, "
                 "montant_restitue, statut, presence_degradations) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 ("rest_" + id_loc, id_loc, restitution, cles, depot, depot, deductions, loyers,
                  max(0, depot - max(loyers, deductions)), statut, degradations))
    conn.commit()
    conn.close()

def _annuler_le_mois(db_path, id_loc, jour):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, archive) "
                 "VALUES (?, ?, ?, 1)", ("annule_" + id_loc, f"{jour:%Y-%m}", id_loc))
    conn.commit()
    conn.close()

def _cles_relatives_s6():
    """Documentation retirée de la version publique."""
    return date.today() - relativedelta(months=2) - timedelta(days=10)

def _semer_s6_ecrans(db_path, retenue_loyers=0, loyer_hc=71000):
    """Documentation retirée de la version publique."""
    cles = _cles_relatives_s6()
    revision = (cles - timedelta(days=120)).isoformat()
    id_loc = _semer(db_path, loyer_bail=70000, indexe=loyer_hc,
                    revisions=((revision, 70000, loyer_hc),))
    _inserer_rest(db_path, id_loc, cles.isoformat(), restitution="", statut="En cours",
                  loyers=retenue_loyers)
    return id_loc

def _capter_contextes(flask_app):
    from flask import template_rendered
    vus = []

    def _enregistrer(sender, template, context, **extra):
        vus.append((template.name, dict(context)))

    template_rendered.connect(_enregistrer, flask_app)
    return vus, lambda: template_rendered.disconnect(_enregistrer, flask_app)

@pytest.mark.parametrize("cles, fin, attendu", (
    (date(2026, 1, 15), date(2026, 2, 15), 0),
    (date(2026, 1, 15), date(2026, 2, 16), 1),
    (date(2026, 1, 15), date(2026, 3, 15), 1),
    (date(2026, 1, 15), date(2026, 3, 16), 2),
    (date(2025, 12, 31), date(2026, 3, 1), 2),
    (date(2026, 1, 31), date(2026, 3, 31), 1),
    (date(2026, 1, 31), date(2026, 4, 1), 2),
))
def test_compter_periodes_retard_depuis_les_cles(cles, fin, attendu):
    from db.loyers import compter_periodes_retard_dg
    assert compter_periodes_retard_dg(cles, fin, True) == attendu

def test_compter_periodes_delai_deux_mois():
    from db.loyers import compter_periodes_retard_dg
    assert compter_periodes_retard_dg(date(2026, 7, 15), date(2026, 9, 15), False) == 0
    assert compter_periodes_retard_dg(date(2026, 7, 15), date(2026, 9, 16), False) == 1

def test_s1_borne_restitution_effective_pas_aujourdhui(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    res = _calc(_rest("2026-07-15", "2026-09-20"))
    assert (res["nb_mois"], res["majoration"]) == (2, 14000)
    assert res["date_fin"] == date(2026, 9, 20) and res["date_limite"] == date(2026, 8, 15)
    assert res["qualification"] == "du" and res["assiette"] == 70000

def test_s2_restitue_le_jour_de_la_limite(db_test):
    _semer(db_test)
    res = _calc(_rest("2026-07-15", "2026-08-15"))
    assert (res["nb_mois"], res["majoration"], res["total_a_restituer"]) == (0, 0, 70000)

def test_s3_un_jour_de_retard_une_periode_entiere(db_test):
    _semer(db_test)
    res = _calc(_rest("2026-07-15", "2026-08-16"))
    assert (res["nb_mois"], res["majoration"]) == (1, 7000)

def test_s4_vingt_neuf_jours_apres_la_limite_deux_periodes(db_test):
    _semer(db_test)
    res = _calc(_rest("2026-01-15", "2026-03-16"))
    assert (res["nb_mois"], res["majoration"]) == (2, 14000)

def test_s5_fin_de_mois_deux_periodes(db_test):
    _semer(db_test)
    res = _calc(_rest("2025-12-31", "2026-03-01"))
    assert (res["nb_mois"], res["majoration"]) == (2, 14000)

@pytest.mark.parametrize("restitution, periodes", (("2026-03-31", 1), ("2026-04-01", 2)))
def test_s5bis_cles_31_janvier(db_test, restitution, periodes):
    _semer(db_test)
    res = _calc(_rest("2026-01-31", restitution))
    assert (res["nb_mois"], res["majoration"]) == (periodes, 7000 * periodes)

def test_s6_dossier_en_cours_borne_aujourdhui_loyer_revise(db_test):
    _semer(db_test, indexe=71000, revisions=(("2026-03-01", 70000, 71000),))
    res = _calc(_rest("2026-07-22", "", statut="En cours"))
    assert (res["nb_mois"], res["assiette"], res["majoration"]) == (2, 71000, 14200)
    assert res["date_fin"] == AUJ and res["date_limite"] == date(2026, 8, 22)

def test_s7_revision_posterieure_aux_cles_ignoree(db_test):
    _semer(db_test, indexe=72000,
           revisions=(("2026-03-01", 70000, 71000), ("2026-09-01", 71000, 72000)))
    res = _calc(_rest("2026-07-22", "", statut="En cours"))
    assert (res["assiette"], res["majoration"]) == (71000, 14200)

def test_s8_edl_non_conforme_delai_deux_mois(db_test):
    _semer(db_test)
    res = _calc(_rest("2026-07-15", "2026-09-10", degradations=1))
    assert (res["nb_mois"], res["majoration"]) == (0, 0)

def test_s9_majoration_s_ajoute_au_net_restant_du(db_test):
    _semer(db_test)
    res = _calc(_rest("2026-07-15", "2026-09-20", retenue_loyers=30000))
    assert res["majoration"] == 14000
    assert res["net_restant_du"] == 40000
    assert res["total_a_restituer"] == 54000

def test_s9_net_avec_retenues_globales(db_test):
    _semer(db_test)
    res = _calc(_rest("2026-07-15", "2026-09-20", deductions=30000))
    assert (res["net_restant_du"], res["total_a_restituer"]) == (40000, 54000)

def test_s10_depot_entierement_retenu_aucune_majoration(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    res = _calc(_rest("2026-05-15", "2026-09-20", degradations=1,
                      retenue_degradations=70000, deductions=70000))
    assert res["qualification"] == "aucun"
    assert (res["nb_mois"], res["majoration"], res["net_restant_du"], res["total_a_restituer"]) == (0, 0, 0, 0)

def test_s11_loyer_introuvable_leve_une_erreur_dediee(db_test):
    _semer(db_test, loyer_bail=0, indexe=None)
    assert issubclass(_dg().MajorationDGIncalculable, ValueError)
    with pytest.raises(_dg().MajorationDGIncalculable) as exc:
        _calc(_rest("2026-07-15", "2026-09-20"))
    message = str(exc.value)
    assert "Loyer en principal introuvable pour Locataire Fictif G3" in message
    assert "renseignez le loyer HC du bail sur la fiche du locataire" in message

def test_s11_pas_de_repli_sur_un_autre_champ_de_loyer(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, loyer_bail=0, indexe=0, charges=8000)
    with pytest.raises(_dg().MajorationDGIncalculable):
        _calc(_rest("2026-07-15", "2026-09-20"))

def test_s12_loyer_introuvable_mais_restitue_dans_le_delai(db_test):
    _semer(db_test, loyer_bail=0, indexe=None)
    res = _calc(_rest("2026-07-15", "2026-08-10"))
    assert (res["nb_mois"], res["majoration"], res["total_a_restituer"]) == (0, 0, 70000)

def test_s13_charges_exclues_de_l_assiette(db_test):
    _semer(db_test, charges=8000)
    res = _calc(_rest("2026-07-15", "2026-08-16"))
    assert (res["assiette"], res["majoration"]) == (70000, 7000)

def test_s14_arrondi_une_seule_fois_nb_mois_compte(db_test):
    _semer(db_test, loyer_bail=70005, indexe=70005)
    res = _calc(_rest("2026-07-15", "2026-09-20"))
    assert res["nb_mois"] == 2
    assert res["majoration"] == 14001

def test_s14_calculer_penalite_dg_meme_arrondi():
    from db.loyers import calculer_penalite_dg
    assert calculer_penalite_dg(date(2026, 7, 15), date(2026, 9, 20), 70005, True) == 14001

def test_s16b_restitution_avant_les_cles(db_test):
    _semer(db_test)
    with pytest.raises(_dg().MajorationDGIncalculable) as exc:
        _calc(_rest("2026-07-15", "2026-07-01"))
    assert "01/07/2026" in str(exc.value) and "15/07/2026" in str(exc.value)

def test_s16c_restitue_dans_le_futur(db_test):
    _semer(db_test)
    with pytest.raises(_dg().MajorationDGIncalculable) as exc:
        _calc(_rest("2026-07-15", "2027-03-01"))
    assert "01/03/2027" in str(exc.value) and "22/10/2026" in str(exc.value)

def test_s16_date_future_acceptee_si_dossier_en_cours(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    res = _calc(_rest("2026-07-22", "2027-03-01", statut="En cours"))
    assert res["date_fin"] == AUJ and res["nb_mois"] == 2

def test_dossier_restitue_sans_date_replie_sur_aujourdhui_et_le_dit(db_test):
    _semer(db_test)
    res = _calc(_rest("2026-07-22", "", statut="Restitué"))
    assert res["repli_restitue_sans_date"] is True and res["date_fin"] == AUJ
    assert _calc(_rest("2026-07-15", "2026-09-20"))["repli_restitue_sans_date"] is False

def test_plus_aucun_ceil_de_jours_de_retard_dans_les_routes_et_la_couche_db():
    for dossier in ("routes", "db"):
        for fichier in (RACINE / dossier).rglob("*.py"):
            assert "ceil(jours_retard" not in fichier.read_text(encoding="utf-8"), fichier

def test_routes_dg_reexporte_les_fonctions_deplacees():
    from routes.locatif import dg as routes_dg
    assert routes_dg._calc_date_limite_dg is _dg()._calc_date_limite_dg
    assert routes_dg._qualifier_solde_dg_a_echeance is _dg()._qualifier_solde_dg_a_echeance

def test_s15_les_cinq_ecrans_affichent_142_00_et_2_periodes(db_test, app_test):
    import app as flask_app_module
    from db.alertes import get_alertes_dg_delai
    from db.operations import calculer_solde_tout_compte
    id_loc = _semer_s6_ecrans(db_test)
    _annuler_le_mois(db_test, id_loc, _cles_relatives_s6())
    vus, deconnecter = _capter_contextes(flask_app_module.app)
    try:
        lettre = app_test.get(f"/dg/{id_loc}/lettre")
        pdf = app_test.get(f"/dg/{id_loc}/lettre/pdf")
        liste = app_test.get("/dg")
        sortie = app_test.get(f"/locataires/{id_loc}/sortie")
    finally:
        deconnecter()
    assert (lettre.status_code, pdf.status_code, liste.status_code, sortie.status_code) == (200, 200, 200, 200)

    texte_lettre = _texte_html(lettre.get_data(as_text=True))
    assert "142,00" in texte_lettre and re.search(r"soit 2 périodes : 142,00 €", texte_lettre)
    texte_pdf = _texte_pdf(pdf.data)
    assert "142,00" in texte_pdf and re.search(r"soit 2 périodes : 142,00 €", re.sub(r"\s+", " ", texte_pdf))

    contexte_liste = next(c for nom, c in vus if nom == "dg_liste.html")
    ligne = next(l for l in contexte_liste["locataires_dg"] if l["id_locataire"] == id_loc)
    assert (ligne["penalite"], ligne["nb_mois_retard"]) == (14200, 2)
    texte_liste = _texte_html(liste.get_data(as_text=True))
    assert "142,00" in texte_liste and "2 périodes" in texte_liste

    contexte_sortie = next(c for nom, c in vus if nom == "locataire_sortie.html")
    pen = contexte_sortie["penalite_dg"]
    assert (pen["majoration"], pen["nb_mois"]) == (14200, 2)
    texte_sortie = _texte_html(sortie.get_data(as_text=True))
    assert "142,00" in texte_sortie and "2 période(s)" in texte_sortie
    assert "Délai légal dépassé : 2 période(s) mensuelle(s) commencée(s) depuis le" in texte_sortie
    assert "dépassé depuis 2 mois" not in texte_sortie

    texte_alertes = _texte_html(app_test.get("/a-traiter").get_data(as_text=True))
    assert "142,00 € (2 périodes mensuelles commencées)" in texte_alertes
    assert "142.00" not in texte_alertes

    stc = calculer_solde_tout_compte(id_loc, date.today().isoformat())["synthese"]
    assert (stc["penalite_retard_dg"], stc["penalite_retard_dg_nb_mois"]) == (14200, 2)
    bilan = app_test.get(f"/locataires/{id_loc}/sortie/bilan")
    assert bilan.status_code == 200
    texte_bilan = _texte_html(bilan.get_data(as_text=True))
    assert "142,00" in texte_bilan and re.search(r"\b2 p[ée]riodes", texte_bilan)

    alerte = next(a for a in get_alertes_dg_delai(jours_horizon=100000) if a["id_locataire"] == id_loc)
    assert (alerte["penalite"], alerte["nb_mois_retard"]) == (14200, 2)
    assert alerte["montant_total_du"] == 70000 + 14200

    assert len({pen["majoration"], ligne["penalite"], stc["penalite_retard_dg"], alerte["penalite"]}) == 1

def test_ecran_sortie_total_est_net_plus_majoration(db_test, app_test):
    """Documentation retirée de la version publique."""
    id_loc = _semer_s6_ecrans(db_test, retenue_loyers=30000)
    texte = _texte_html(app_test.get(f"/locataires/{id_loc}/sortie").get_data(as_text=True))
    assert "Montant total à restituer : 542,00" in texte
    assert "842,00" not in texte
    assert "Art. 22 loi 89-462" in texte and "al. 7" not in texte

def _semer_s11_ecrans(db_path):
    """Documentation retirée de la version publique."""
    id_loc = _semer(db_path, loyer_bail=0, indexe=None)
    cles = date.today() - relativedelta(months=4)
    _inserer_rest(db_path, id_loc, cles.isoformat(), statut="En cours")
    return id_loc

@pytest.mark.parametrize("chemin", ("/dg/loc_g3/lettre", "/dg/loc_g3/lettre/pdf"))
@pytest.mark.parametrize("confirmer", ("", "?confirmer_sans_penalite=1"))
def test_s11_lettre_refusee_et_la_confirmation_ne_contourne_pas(db_test, app_test, chemin, confirmer):
    _annuler_le_mois(db_test, _semer_s11_ecrans(db_test), date.today() - relativedelta(months=4))
    refus = app_test.get(chemin + confirmer, follow_redirects=False)
    assert (refus.status_code, refus.headers["Location"]) == (302, "/dg/loc_g3")
    assert "blocage_penalite=1" not in refus.headers["Location"]
    suite = app_test.get(chemin + confirmer, follow_redirects=True)
    texte = _texte_html(suite.get_data(as_text=True))
    assert "Loyer en principal introuvable pour Locataire Fictif G3" in texte
    assert "renseignez le loyer HC du bail sur la fiche du locataire" in texte

def test_s11_liste_dg_mention_pas_zero(db_test, app_test):
    import app as flask_app_module
    id_loc = _semer_s11_ecrans(db_test)
    vus, deconnecter = _capter_contextes(flask_app_module.app)
    try:
        reponse = app_test.get("/dg")
    finally:
        deconnecter()
    assert reponse.status_code == 200
    contexte = next(c for nom, c in vus if nom == "dg_liste.html")
    ligne = next(l for l in contexte["locataires_dg"] if l["id_locataire"] == id_loc)
    assert ligne["penalite"] is None
    assert "Loyer en principal introuvable" in ligne["penalite_erreur"]
    texte = _texte_html(reponse.get_data(as_text=True))
    assert "majoration à calculer" in texte.lower()
    assert "Pénalité : 0,00" not in texte

def test_s11_ecran_de_sortie_affiche_le_message(db_test, app_test):
    id_loc = _semer_s11_ecrans(db_test)
    reponse = app_test.get(f"/locataires/{id_loc}/sortie")
    assert reponse.status_code == 200
    assert "Loyer en principal introuvable pour Locataire Fictif G3" in _texte_html(reponse.get_data(as_text=True))

def test_s11_solde_de_tout_compte_mention_pas_zero(db_test, app_test):
    from db.operations import calculer_solde_tout_compte
    id_loc = _semer_s11_ecrans(db_test)
    synthese = calculer_solde_tout_compte(id_loc, date.today().isoformat())["synthese"]
    assert synthese["penalite_retard_dg"] is None
    assert "Loyer en principal introuvable" in synthese["penalite_retard_dg_erreur"]
    bilan = app_test.get(f"/locataires/{id_loc}/sortie/bilan")
    assert bilan.status_code == 200
    assert "Loyer en principal introuvable" in _texte_html(bilan.get_data(as_text=True))

def test_s11_alerte_porte_la_mention_pas_zero(db_test):
    from db.alertes import get_alertes_dg_delai
    id_loc = _semer_s11_ecrans(db_test)
    alerte = next(a for a in get_alertes_dg_delai(jours_horizon=100000) if a["id_locataire"] == id_loc)
    assert alerte["penalite"] is None and alerte["nb_mois_retard"] is None
    assert "Loyer en principal introuvable" in alerte["penalite_erreur"]

@pytest.mark.parametrize("cas, fragments", (
    ("avant_cles", ("antérieure à la remise des clés",)),
    ("futur", ("postérieure à aujourd'hui",)),
))
@pytest.mark.parametrize("chemin", ("/dg/loc_g3/lettre", "/dg/loc_g3/lettre/pdf"))
def test_s16_lettre_refusee_sur_dates_incoherentes_sans_500(db_test, app_test, chemin, cas, fragments):
    _semer(db_test)
    cles = date.today() - timedelta(days=40)
    if cas == "avant_cles":
        restitution = cles - timedelta(days=14)
    else:
        restitution = date.today() + timedelta(days=30)
    _inserer_rest(db_test, "loc_g3", cles.isoformat(), restitution.isoformat(), statut="Restitué")
    refus = app_test.get(chemin + "?confirmer_sans_penalite=1")
    assert refus.status_code == 302
    texte = _texte_html(app_test.get(chemin, follow_redirects=True).get_data(as_text=True))
    for fragment in fragments:
        assert fragment in texte
    assert restitution.strftime("%d/%m/%Y") in texte

MENTION_A_VERIFIER = ("Majoration à vérifier : la retenue enregistrée couvre tout le dépôt "
                      "sans être ventilée")

def _semer_a_verifier(db_path):
    """Documentation retirée de la version publique."""
    id_loc = _semer(db_path)
    cles = date.today() - relativedelta(months=4) - timedelta(days=10)
    _inserer_rest(db_path, id_loc, cles.isoformat(), statut="En cours", deductions=70000)
    _annuler_le_mois(db_path, id_loc, cles)
    return id_loc

def test_p1_a_traiter_affiche_la_majoration_a_calculer_sur_s11(db_test, app_test):
    _semer_s11_ecrans(db_test)
    reponse = app_test.get("/a-traiter")
    assert reponse.status_code == 200
    texte = _texte_html(reponse.get_data(as_text=True))
    assert "deadline dépassée de" in texte
    assert "Majoration à calculer : Loyer en principal introuvable pour Locataire Fictif G3" in texte
    assert "renseignez le loyer HC du bail sur la fiche du locataire" in texte

def test_p2_a_verifier_la_fonction_compte_les_periodes_sans_majoration(db_test):
    _semer(db_test)
    res = _calc(_rest("2026-06-22", "", statut="En cours", deductions=70000), aujourdhui=AUJ)
    assert res["qualification"] == "a_verifier"
    assert res["nb_mois"] == 3 and res["date_fin"] == AUJ
    assert (res["majoration"], res["assiette"]) == (0, 0)

def test_p2_a_verifier_sans_loyer_pas_d_exception(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, loyer_bail=0, indexe=None)
    res = _calc(_rest("2026-06-22", "", statut="En cours", deductions=70000))
    assert (res["qualification"], res["nb_mois"], res["majoration"]) == ("a_verifier", 3, 0)

def test_p2_a_verifier_visible_sur_sortie_stc_bilan_et_alertes(db_test, app_test):
    from db.alertes import get_alertes_dg_delai
    from db.operations import calculer_solde_tout_compte
    id_loc = _semer_a_verifier(db_test)
    attendu = f"{MENTION_A_VERIFIER} (4 période(s) mensuelle(s) commencée(s))."
    sortie = _texte_html(app_test.get(f"/locataires/{id_loc}/sortie").get_data(as_text=True))
    assert attendu in sortie
    synthese = calculer_solde_tout_compte(id_loc, date.today().isoformat())["synthese"]
    assert synthese["penalite_retard_dg_a_verifier"] == attendu
    assert (synthese["penalite_retard_dg"], synthese["penalite_retard_dg_nb_mois"]) == (0, 4)
    bilan = _texte_html(app_test.get(f"/locataires/{id_loc}/sortie/bilan").get_data(as_text=True))
    assert attendu in bilan
    bilan_pdf = app_test.get(f"/locataires/{id_loc}/sortie/bilan/pdf")
    assert bilan_pdf.status_code == 200 and "4 période(s)" in _texte_pdf(bilan_pdf.data)
    alerte = next(a for a in get_alertes_dg_delai(jours_horizon=100000) if a["id_locataire"] == id_loc)
    assert (alerte["qualification"], alerte["nb_mois_retard"], alerte["penalite"]) == ("a_verifier", 4, 0)
    a_traiter = _texte_html(app_test.get("/a-traiter").get_data(as_text=True))
    assert attendu in a_traiter
    assert "Pénalité :" not in a_traiter

def test_p2_a_verifier_la_lettre_reste_muette(db_test, app_test):
    id_loc = _semer_a_verifier(db_test)
    lettre = app_test.get(f"/dg/{id_loc}/lettre")
    assert lettre.status_code == 200
    texte = _texte_html(lettre.get_data(as_text=True))
    assert "vérifier" not in texte.lower() and "Majoration" not in texte

def test_p3_net_est_le_montant_restitue_stocke_pas_le_depot_de_la_fiche(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, depot=80000)
    rest = _rest("2026-07-15", "2026-09-20", retenue_loyers=30000, montant_restitue=40000)
    res = _calc(rest, depot=80000)
    assert res["net_restant_du"] == 40000
    assert (res["majoration"], res["total_a_restituer"]) == (14000, 54000)

def test_p3_le_montant_stocke_prime_meme_quand_le_calcul_donnerait_autre_chose(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    res = _calc(_rest("2026-07-15", "2026-09-20", retenue_loyers=30000, montant_restitue=35000))
    assert (res["net_restant_du"], res["total_a_restituer"]) == (35000, 49000)

def test_p3_sans_montant_stocke_le_depot_de_la_restitution_prime_sur_la_fiche(db_test):
    _semer(db_test, depot=80000)
    res = _calc(_rest("2026-07-15", "2026-09-20", retenue_loyers=30000), depot=80000)
    assert (res["net_restant_du"], res["total_a_restituer"]) == (40000, 54000)

def test_p3_repli_sur_depot_initial_puis_sur_la_fiche(db_test):
    _semer(db_test, depot=80000)
    rest = _rest("2026-07-15", "2026-09-20", retenue_loyers=30000, montant_dg=0)
    assert _calc(rest, depot=80000)["net_restant_du"] == 40000
    rest["depot_initial"] = 0
    assert _calc(rest, depot=80000)["net_restant_du"] == 50000

def test_p3_ecran_de_sortie_total_egal_net_de_la_lettre_plus_majoration(db_test, app_test):
    cles = _cles_relatives_s6()
    id_loc = _semer(db_test, depot=80000)
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO restitutions_dg (id_restitution, id_locataire, date_restitution, "
                 "date_remise_cles, depot_initial, montant_dg, deductions, retenue_nettoyage, "
                 "montant_restitue, statut, presence_degradations) VALUES "
                 "('r3', ?, '', ?, 70000, 70000, 0, 30000, 40000, 'En cours', 0)",
                 (id_loc, cles.isoformat()))
    conn.commit()
    conn.close()
    _annuler_le_mois(db_test, id_loc, cles)
    lettre = _texte_html(app_test.get(f"/dg/{id_loc}/lettre").get_data(as_text=True))
    assert re.search(r"Montant net à vous restituer 400,00", lettre)
    sortie = _texte_html(app_test.get(f"/locataires/{id_loc}/sortie").get_data(as_text=True))
    assert "Montant total à restituer : 470,00" in sortie
    assert "640,00" not in sortie and "540,00" not in sortie

@pytest.mark.parametrize("statut", ("En cours", "Litige"))
def test_p4_date_prevue_avant_les_cles_jamais_une_erreur(db_test, statut):
    _semer(db_test)
    res = _calc(_rest("2026-07-15", "2026-07-13", statut=statut))
    assert res["date_fin"] == AUJ and res["nb_mois"] == 3 and res["majoration"] == 21000

def test_p4_formulaire_de_sortie_cles_apres_la_date_de_sortie_lettre_acceptee(db_test, app_test):
    id_loc = _semer(db_test)
    date_sortie = date.today() - timedelta(days=5)
    cles = date_sortie + timedelta(days=2)
    _inserer_rest(db_test, id_loc, cles.isoformat(), date_sortie.isoformat(), statut="En cours")
    _annuler_le_mois(db_test, id_loc, cles)
    lettre = app_test.get(f"/dg/{id_loc}/lettre")
    assert lettre.status_code == 200
    sortie = app_test.get(f"/locataires/{id_loc}/sortie")
    assert sortie.status_code == 200
    assert "antérieure à la remise des clés" not in _texte_html(sortie.get_data(as_text=True))

def test_p7_stc_restitue_sans_date_porte_le_repli_et_l_affiche(db_test, app_test):
    from db.operations import calculer_solde_tout_compte
    id_loc = _semer(db_test)
    cles = date.today() - relativedelta(months=2) - timedelta(days=10)
    _inserer_rest(db_test, id_loc, cles.isoformat(), "", statut="Restitué")
    _annuler_le_mois(db_test, id_loc, cles)
    synthese = calculer_solde_tout_compte(id_loc, date.today().isoformat())["synthese"]
    assert synthese["penalite_retard_dg_repli"] is True
    assert synthese["penalite_retard_dg"] == 14000
    bilan = _texte_html(app_test.get(f"/locataires/{id_loc}/sortie/bilan").get_data(as_text=True))
    assert "borne : aujourd'hui — date de restitution à renseigner" in bilan
    pdf = app_test.get(f"/locataires/{id_loc}/sortie/bilan/pdf")
    assert pdf.status_code == 200
    assert "date de restitution à renseigner" in _texte_pdf(pdf.data)

def test_p7_stc_restitue_avec_date_pas_de_repli(db_test, app_test):
    from db.operations import calculer_solde_tout_compte
    id_loc = _semer(db_test)
    cles = date.today() - relativedelta(months=2) - timedelta(days=10)
    fin = cles + relativedelta(months=1) + timedelta(days=5)
    _inserer_rest(db_test, id_loc, cles.isoformat(), fin.isoformat(), statut="Restitué")
    synthese = calculer_solde_tout_compte(id_loc, date.today().isoformat())["synthese"]
    assert synthese["penalite_retard_dg_repli"] is False
    assert synthese["penalite_retard_dg"] == 7000
    bilan = _texte_html(app_test.get(f"/locataires/{id_loc}/sortie/bilan").get_data(as_text=True))
    assert "date de restitution à renseigner" not in bilan
