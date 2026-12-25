"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from tests.test_lot_b7bis import _etat, _flashs, _semer_flux_abandon, _texte_html

MARS, AVRIL, MAI = "flux_ab", "flux_avr", "flux_mai"

def _flux(db_path, id_flux):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    ligne = conn.execute("SELECT * FROM flux_financiers WHERE id_transaction=?", (id_flux,)).fetchone()
    conn.close()
    return dict(ligne)

def _sql(db_path, requete, params=()):
    conn = sqlite3.connect(db_path)
    valeur = conn.execute(requete, params).fetchall()
    conn.commit()
    conn.close()
    return valeur

def _t1(db_path, encaisse_mars=80000):
    """Documentation retirée de la version publique."""
    _semer_flux_abandon(db_path, 1)
    _semer_flux_abandon(db_path, 1, mois="2026-04", id_flux=AVRIL, report=1)
    _sql(db_path, "UPDATE flux_financiers SET total_encaisse_reel=?, solde_comptable=?, statut_paiement=? "
                  "WHERE id_transaction=?",
         (encaisse_mars, 80000 - encaisse_mars, "Soldé" if encaisse_mars >= 80000 else "Partiel", MARS))

def _page(app_test):
    return app_test.get("/flux?locataire=loc_ab").get_data(as_text=True)

def _categories(client):
    with client.session_transaction() as session:
        return [categorie for categorie, _ in session.get("_flashes", [])]

def test_t1_le_geste_est_propose_sur_les_lignes_d_une_chaine_perimee(db_test, app_test):
    """Documentation retirée de la version publique."""
    _t1(db_test)
    html = _page(app_test)
    assert f"/flux/{AVRIL}/recaler_report" in html and f"/flux/{MARS}/recaler_report" in html
    assert "Recaler la chaîne (1 mois)" in _texte_html(html)
    formulaire = html[html.find(f"/flux/{AVRIL}/recaler_report"):][:900]
    assert 'name="csrf_token"' in formulaire

def test_t1_l_abandon_nomme_le_recalage_et_marquer_paye_se_decide_sur_la_chaine_fraiche(db_test, app_test):
    _t1(db_test)
    avant = _etat(db_test)
    app_test.post(f"/flux/{AVRIL}/abandonner_reste")
    message = " ".join(_flashs(app_test))

    assert "Aucun reste dû" in message and "Modifier" not in message
    assert _etat(db_test) == avant

    avant = _etat(db_test)
    app_test.post(f"/flux/{AVRIL}/marquer_paye")
    message = _flashs(app_test)[-1]
    assert "déjà couvert par les paiements imputés" in message and "Modifier" not in message
    assert _etat(db_test) == avant

def test_t1_le_recalage_solde_avril_sans_rien_abandonner(db_test, app_test):
    from db.loyers import get_impayes, get_quittances_unifiees
    _t1(db_test)
    mars_avant = _flux(db_test, MARS)
    details_avant = _sql(db_test, "SELECT id_transaction, montant_paye FROM flux_paiements_details ORDER BY id")
    assert [i["identite_complete"] for i in get_impayes()] == []
    reponse = app_test.post(f"/flux/{AVRIL}/recaler_report")
    assert reponse.status_code == 302
    avril = _flux(db_test, AVRIL)
    assert (avril["report_mois_precedent"], avril["total_appele"], avril["solde_comptable"]) == (0, 80000, 0)
    assert avril["statut_paiement"] == "Soldé"
    assert avril["loyer_hc_appele"] == 70000 and avril["total_encaisse_reel"] == 80000
    assert _flux(db_test, MARS) == mars_avant
    assert _sql(db_test, "SELECT id_transaction, montant_paye FROM flux_paiements_details ORDER BY id") == details_avant
    assert _sql(db_test, "SELECT solde_report FROM locataires WHERE id_locataire='loc_ab'") == [(0,)]
    q = {x["id_ref"]: (x["statut_affiche"], x["type_document_paiement"])
         for x in get_quittances_unifiees(id_societe="soc_ab")}
    assert q[AVRIL] == ("Soldé", "quittance")
    flash = " ".join(_flashs(app_test))
    assert "Chaîne recalée : 1 mois corrigé(s) (2026-04)" in flash and "Aucun loyer réduit" in flash
    assert "/recaler_report" not in _page(app_test)

def test_le_recalage_n_est_pas_un_abandon_dans_le_journal(db_test, app_test):
    _t1(db_test)
    _, _, journal0 = _etat(db_test)
    app_test.post(f"/flux/{AVRIL}/recaler_report")
    _, _, journal = _etat(db_test)
    nouveaux = journal[len(journal0):]

    assert [(n["type_action"], n["entite_id"]) for n in nouveaux] == [("recalage_chaine", AVRIL)]
    audit = nouveaux[0]
    assert "report_mois_precedent=1" in audit["detail_avant"] and "solde_comptable=1" in audit["detail_avant"]
    assert "report_mois_precedent=0" in audit["detail_apres"] and "solde_comptable=0" in audit["detail_apres"]
    assert "Recaler la chaîne" in audit["description"] and "abandon" not in audit["description"]

def test_double_post_du_recalage_refuse_sans_deuxieme_effet(db_test, app_test):
    _t1(db_test)
    app_test.post(f"/flux/{AVRIL}/recaler_report")
    apres_premier = _etat(db_test)
    app_test.post(f"/flux/{AVRIL}/recaler_report")
    assert _etat(db_test) == apres_premier
    assert "déjà à jour" in " ".join(_flashs(app_test))

def test_recalage_get_interdit_et_flux_inconnu(db_test, app_test):
    _t1(db_test)
    avant = _etat(db_test)
    assert app_test.get(f"/flux/{AVRIL}/recaler_report").status_code == 405
    assert app_test.post("/flux/flux_inexistant/recaler_report").status_code == 404
    assert _etat(db_test) == avant

def test_recalage_atomique_si_le_journal_est_en_panne(db_test, app_test):
    _t1(db_test)
    _sql(db_test, "DROP TABLE journal_audit")
    avant = [_flux(db_test, AVRIL), _flux(db_test, MARS)]
    app_test.post(f"/flux/{AVRIL}/recaler_report")
    assert [_flux(db_test, AVRIL), _flux(db_test, MARS)] == avant

@pytest.mark.parametrize("report, perime", ((-1, True), (0, False), (1, True), (100, True)),
                         ids=("moins1", "juste", "plus1", "plus100"))
def test_peremption_exacte_au_centime_mars_solde(db_test, app_test, report, perime):
    """Documentation retirée de la version publique."""
    _semer_flux_abandon(db_test, 0, encaisse=80000)
    _semer_flux_abandon(db_test, 0, mois="2026-04", id_flux=AVRIL, report=report, encaisse=80000 + report)
    assert (f"/flux/{AVRIL}/recaler_report" in _page(app_test)) is perime

def test_report_deja_juste_aucun_geste_nulle_part(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer_flux_abandon(db_test, 1)
    _semer_flux_abandon(db_test, 1, mois="2026-04", id_flux=AVRIL, report=1)
    assert "/recaler_report" not in _page(app_test)

def test_peremption_a_la_hausse_mars_corrige_a_la_baisse(db_test, app_test):
    """Documentation retirée de la version publique."""
    _t1(db_test, encaisse_mars=79900)
    assert "Recaler la chaîne (1 mois)" in _texte_html(_page(app_test))
    app_test.post(f"/flux/{AVRIL}/recaler_report")
    avril = _flux(db_test, AVRIL)
    assert (avril["report_mois_precedent"], avril["total_appele"], avril["solde_comptable"]) == (100, 80100, 100)
    assert avril["statut_paiement"] == "Partiel"

def test_peremption_vers_un_credit_trop_percu_reporte(db_test, app_test):
    """Documentation retirée de la version publique."""
    _t1(db_test, encaisse_mars=80050)
    app_test.post(f"/flux/{AVRIL}/recaler_report")
    avril = _flux(db_test, AVRIL)
    assert (avril["report_mois_precedent"], avril["total_appele"], avril["solde_comptable"]) == (-50, 79950, -50)
    assert avril["statut_paiement"] == "Trop-perçu"

def test_sans_mois_precedent_non_archive_le_report_est_recale_a_zero(db_test, app_test):
    _semer_flux_abandon(db_test, 1)
    _semer_flux_abandon(db_test, 1, mois="2026-04", id_flux=AVRIL, report=1)
    _sql(db_test, "UPDATE flux_financiers SET archive=1 WHERE id_transaction=?", (MARS,))
    assert f"/flux/{AVRIL}/recaler_report" in _page(app_test)
    app_test.post(f"/flux/{AVRIL}/recaler_report")
    assert _flux(db_test, AVRIL)["report_mois_precedent"] == 0
    assert _flux(db_test, MARS)["archive"] == 1

def test_le_solde_d_ouverture_est_le_report_attendu_du_premier_flux(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer_flux_abandon(db_test, 0, encaisse=80500, report=500)
    _sql(db_test, "UPDATE locataires SET solde_ouverture=500 WHERE id_locataire='loc_ab'")
    assert "/recaler_report" not in _page(app_test)
    _sql(db_test, "UPDATE flux_financiers SET report_mois_precedent=0 WHERE id_transaction=?", (MARS,))

    assert "Recaler la chaîne (1 mois)" in _texte_html(_page(app_test))
    app_test.post(f"/flux/{MARS}/recaler_report")
    mars = _flux(db_test, MARS)
    assert (mars["report_mois_precedent"], mars["total_appele"], mars["solde_comptable"]) == (500, 80500, 0)

def test_mois_precedent_archive_est_ignore_pour_la_peremption(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer_flux_abandon(db_test, 1, mois="2026-02", id_flux="flux_fev")
    _semer_flux_abandon(db_test, 0, mois="2026-03", id_flux=MARS, encaisse=80000)
    _semer_flux_abandon(db_test, 1, mois="2026-04", id_flux=AVRIL, report=1)
    _sql(db_test, "UPDATE flux_financiers SET archive=1 WHERE id_transaction=?", (MARS,))
    assert "/recaler_report" not in _page(app_test)

def test_un_mois_rapproche_est_recale_un_flux_archive_est_refuse(db_test, app_test):
    """Documentation retirée de la version publique."""
    _t1(db_test)
    _sql(db_test, "UPDATE flux_financiers SET rapproche=1 WHERE id_transaction=?", (AVRIL,))
    avril_avant = _flux(db_test, AVRIL)

    assert f"/flux/{AVRIL}/recaler_report" in _page(app_test)
    assert f"/flux/{MARS}/recaler_report" in _page(app_test)
    app_test.post(f"/flux/{AVRIL}/recaler_report")
    avril = _flux(db_test, AVRIL)
    assert (avril["report_mois_precedent"], avril["solde_comptable"], avril["rapproche"]) == (0, 0, 1)
    assert (avril["total_encaisse_reel"], avril["date_encaissement"]) == (
        avril_avant["total_encaisse_reel"], avril_avant["date_encaissement"])
    _sql(db_test, "UPDATE flux_financiers SET rapproche=0, archive=1 WHERE id_transaction=?", (AVRIL,))
    avant = _etat(db_test)
    app_test.post(f"/flux/{AVRIL}/recaler_report")
    assert _etat(db_test) == avant
    assert "archivé" in " ".join(_flashs(app_test))

def _t1_trois_mois(db_path):
    _t1(db_path)
    _semer_flux_abandon(db_path, 1, mois="2026-05", id_flux=MAI, report=1)

def test_chaine_de_trois_mois_le_geste_dit_combien_de_mois_il_corrige(db_test, app_test):
    """Documentation retirée de la version publique."""
    _t1_trois_mois(db_test)
    html = _page(app_test)
    assert f"/flux/{AVRIL}/recaler_report" in html and f"/flux/{MAI}/recaler_report" in html
    assert "Recaler la chaîne (2 mois)" in _texte_html(html)

def test_chaine_de_trois_mois_le_recalage_se_propage_et_se_journalise_par_mois(db_test, app_test):
    _t1_trois_mois(db_test)
    _, _, journal0 = _etat(db_test)
    app_test.post(f"/flux/{AVRIL}/recaler_report")
    for id_flux in (AVRIL, MAI):
        ligne = _flux(db_test, id_flux)
        assert (ligne["report_mois_precedent"], ligne["total_appele"], ligne["solde_comptable"]) == (0, 80000, 0), id_flux
        assert ligne["statut_paiement"] == "Soldé", id_flux
    _, _, journal = _etat(db_test)
    assert [(n["type_action"], n["entite_id"]) for n in journal[len(journal0):]] == [
        ("recalage_chaine", AVRIL), ("recalage_chaine", MAI)]
    assert "2026-05" in " ".join(_flashs(app_test))

def test_toute_la_chaine_est_recalee_meme_un_report_sans_rapport_avec_le_mois_precedent(db_test, app_test):
    """Documentation retirée de la version publique."""
    _t1(db_test)
    _semer_flux_abandon(db_test, 0, mois="2026-05", id_flux=MAI, report=500)
    assert f"/flux/{MAI}/recaler_report" in _page(app_test)
    app_test.post(f"/flux/{AVRIL}/recaler_report")
    mai = _flux(db_test, MAI)
    assert (mai["report_mois_precedent"], mai["total_appele"], mai["solde_comptable"], mai["statut_paiement"]) \
        == (0, 80000, -500, "Trop-perçu")
    assert "/recaler_report" not in _page(app_test)

def test_la_propagation_garde_la_part_propre_des_mois_suivants(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer_flux_abandon(db_test, 0, encaisse=80000)
    _semer_flux_abandon(db_test, 1, mois="2026-04", id_flux=AVRIL, report=1, encaisse=79999)
    _semer_flux_abandon(db_test, 0, mois="2026-05", id_flux=MAI, report=2, encaisse=80000)
    app_test.post(f"/flux/{AVRIL}/recaler_report")
    avril, mai = _flux(db_test, AVRIL), _flux(db_test, MAI)
    assert (avril["report_mois_precedent"], avril["solde_comptable"]) == (0, 1)
    assert (mai["report_mois_precedent"], mai["solde_comptable"], mai["statut_paiement"]) == (1, 1, "Partiel")

def test_le_recalage_accepte_le_trop_percu_d_un_mois_suivant_contrairement_a_l_abandon(db_test, app_test):
    """Documentation retirée de la version publique."""
    _t1(db_test)
    _semer_flux_abandon(db_test, 0, mois="2026-05", id_flux=MAI, report=1, encaisse=80001)
    app_test.post(f"/flux/{AVRIL}/recaler_report")
    assert _flux(db_test, AVRIL)["report_mois_precedent"] == 0
    mai = _flux(db_test, MAI)
    assert (mai["report_mois_precedent"], mai["solde_comptable"], mai["statut_paiement"]) == (0, -1, "Trop-perçu")

def test_journal_mentionne_un_mois_suivant_rapproche_touche_par_le_recalage(db_test, app_test):
    _t1_trois_mois(db_test)
    _sql(db_test, "UPDATE flux_financiers SET rapproche=1 WHERE id_transaction=?", (MAI,))
    app_test.post(f"/flux/{AVRIL}/recaler_report")
    _, _, journal = _etat(db_test)
    par_flux = {j["entite_id"]: j["description"] for j in journal if j["type_action"] == "recalage_chaine"}
    assert "Mois rapproché" in par_flux[MAI] and "encaissé, date et ligne bancaire inchangés" in par_flux[MAI]
    assert "rapproché" not in par_flux[AVRIL]
    assert _flux(db_test, MAI)["rapproche"] == 1 and _flux(db_test, MAI)["report_mois_precedent"] == 0

def test_journal_mentionne_un_mois_suivant_rapproche_touche_par_l_abandon(db_test, app_test):
    _semer_flux_abandon(db_test, 1)
    _semer_flux_abandon(db_test, 1, mois="2026-04", id_flux=AVRIL, report=1, rapproche=1)
    app_test.post(f"/flux/{MARS}/abandonner_reste")
    _, _, journal = _etat(db_test)
    lignes = [j for j in journal if j["type_action"] == "recalage_chaine" and j["entite_id"] == AVRIL]
    assert len(lignes) == 1, lignes
    ligne = lignes[0]
    assert "Mois rapproché" in ligne["description"] and "remise de" in ligne["description"]
    assert _flux(db_test, AVRIL)["rapproche"] == 1 and _flux(db_test, AVRIL)["total_encaisse_reel"] == 80000

def test_journal_ne_mentionne_pas_le_rapprochement_quand_le_mois_n_est_pas_rapproche(db_test, app_test):
    _semer_flux_abandon(db_test, 1)
    _semer_flux_abandon(db_test, 1, mois="2026-04", id_flux=AVRIL, report=1)
    app_test.post(f"/flux/{MARS}/abandonner_reste")
    _, _, journal = _etat(db_test)
    lignes = [j for j in journal if j["type_action"] == "recalage_chaine" and j["entite_id"] == AVRIL]
    assert len(lignes) == 1, lignes
    ligne = lignes[0]
    assert "rapproché" not in ligne["description"]

def test_abandon_sur_mois_mixte_dit_le_reste_et_nomme_le_mois_d_origine(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer_flux_abandon(db_test, 30)
    _semer_flux_abandon(db_test, 0, mois="2026-04", id_flux=AVRIL, report=30, encaisse=79950)
    app_test.post(f"/flux/{AVRIL}/abandonner_reste")
    message = " ".join(_flashs(app_test))
    assert "Reste de 0.50 € soldé" in message
    assert "Il reste 0.30 €" in message and "(2026-03)" in message and "mois d'origine" in message

def test_abandon_sur_mois_non_mixte_ne_parle_pas_d_un_reste(db_test, app_test):
    _semer_flux_abandon(db_test, 1)
    app_test.post(f"/flux/{MARS}/abandonner_reste")
    assert "Il reste" not in " ".join(_flashs(app_test))

def test_abandon_sur_mois_mixte_au_report_perime_est_calcule_sur_la_chaine_fraiche(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer_flux_abandon(db_test, 0, encaisse=80000)
    _semer_flux_abandon(db_test, 0, mois="2026-04", id_flux=AVRIL, report=30, encaisse=79950)
    app_test.post(f"/flux/{AVRIL}/abandonner_reste")
    message = " ".join(_flashs(app_test))
    assert "Reste de 0.50 € soldé" in message and "Il reste" not in message and "mois d'origine" not in message
    avril = _flux(db_test, AVRIL)
    assert (avril["report_mois_precedent"], avril["solde_comptable"], avril["statut_paiement"]) == (0, 0, "Soldé")
