# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3

import pytest

from db.fiscal.tva_echeance import (PHRASE_QUITTANCE_NON_CALCULEE, PIED_TVA_PAS_FACTURE, PIED_TVA_REFERENCE, SIGNAL_FORFAIT,
                                    TEXTE_BLOQUE_FORFAIT_TTC)
from db.loyers import ajouter_paiement_detail, generer_flux_mensuels
from tests.test_fonc1b_a2bis_7c3b3_une_page import (SOC, SOC_T, _apercu, _cocher, _lecteur, _lignes_pdf, _pages, _pdf,  # noqa: F401
                                                    _sans_blancs, _texte, _url, moteur_pdf, semis)

LOC, SOC_F = "loc_l2a1", "soc_l2a1"
FACTURES3 = [{'numero': 'F-001', 'date': '05/01/2026'}, {'numero': 'F-002', 'date': '05/02/2026'}, {'numero': 'F-003', 'date': '05/03/2026'}]
LIGNE_FACTURE3 = ("Factures n° F-001 du 05/01/2026, n° F-002 du 05/02/2026 et n° F-003 du 05/03/2026, émises par {nom}.")

def renseigner_bail_regularise(db):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db)
    c.execute("UPDATE locataires SET provisions_regularisees = 'oui', impots_refactures = 0")
    c.commit()
    c.close()

def _semer_fictif(db, figes=None, nature='ht', forfait=False, loyer_appele=61237, regime='Commercial 3-6-9'):
    """Documentation retirée de la version publique."""
    figes = figes or {m: (1000, 6124) for m in ("2026-01", "2026-02", "2026-03")}
    c = sqlite3.connect(db)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, assujetti_tva, archive) "
              "VALUES (?, 'SCI Fictive L2a', 'IS', 'SCI', 1, 0)", (SOC_F,))
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, type_lot, regime_location, numero_lot, taux_tva, "
              "archive) VALUES ('bien_l2a1', ?, '1 rue Fictive, Ville', 40.0, 'Local commercial', ?, '3', 10, 0)", (SOC_F, regime))
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, "
              "loyer_hc_bail, charges_bail, solde_ouverture, type_charges) VALUES (?, 'Preneur Fictif', 'bien_l2a1', '2025-01-01', "
              "'Actif', 61237, 8000, 0, ?)", (LOC, 'Forfait' if forfait else 'Provision'))
    if nature is not None:
        c.execute("INSERT INTO parametres (cle, valeur, id_societe) VALUES ('tva_nature_loyer:bien_l2a1', ?, ?)", (nature, SOC_F))
    c.commit()
    c.close()
    for mois in figes:
        generer_flux_mensuels(mois)
    c = sqlite3.connect(db)
    for mois, fige in figes.items():
        taux, tva = fige if fige else (None, 0)

        c.execute("UPDATE flux_financiers SET taux_tva_pdm=?, tva_appelee=?, tva_base_ht=NULL, loyer_hc_appele=?, total_appele=? "
                  "WHERE id_locataire=? AND mois_facturation=?", (taux, tva, loyer_appele, loyer_appele + tva + 8000, LOC, mois))
    c.commit()
    c.close()
    for mois, fige in figes.items():
        ajouter_paiement_detail(f"Q-{mois}-{LOC}", f"{mois}-15", loyer_appele + (fige[1] if fige else 0) + 8000, "Virement", "REF-L2A1", "",
                                autoriser_trop_percu=True, autoriser_date_future=True)

@pytest.fixture
def semis_tva(semis):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(semis)
    for soc, prefixe in ((SOC, "loc_7c3b3"), (SOC_T, "loc_7c3b4t")):
        c.execute("UPDATE societes SET regime_fiscal='IS' WHERE id_societe=?", (soc,))
        for genre in ("q", "r"):
            loc = f"{prefixe}_commercial_{genre}"
            c.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, 'ht', ?)", (f"tva_nature_loyer:bien_{loc}", soc))
            c.execute("UPDATE flux_financiers SET taux_tva_pdm=1000, tva_appelee=6000 WHERE id_locataire=?", (loc,))
            c.execute("UPDATE biens SET regime_location='Commercial 3-6-9' WHERE id_bien=?", (f"bien_{loc}",))

            c.execute("UPDATE biens SET regime_location='Vide' WHERE id_bien=?", (f"bien_{prefixe}_habitation_{genre}",))
    c.commit()
    c.close()
    return semis

def _pdf_texte(octets):
    return _sans_blancs(" ".join(p.extract_text() or "" for p in _lecteur(octets).pages))

URL_T = f"/quittances/trimestrielle/{LOC}?annee=2026&trimestre=1"
URL_A = f"/quittances/annuelle/{LOC}?annee=2026"

def _rendu(client, moteur_pdf, url_pdf):
    octets, html = _pdf(client, moteur_pdf, url_pdf)
    return _pdf_texte(octets), html

def test_t8_o12_trimestrielle_somme_des_tva_mensuelles_figees(app_test, moteur_pdf, db_test):
    _semer_fictif(db_test)

    texte, _ = _rendu(app_test, moteur_pdf, f"/quittances/trimestrielle/{LOC}/pdf?annee=2026&trimestre=1")

    for attendu in ("LoyerHTdutrimestre1837,11€", "TVA10%dutrimestre183,72€", "240,00€", "612,37€"):
        assert attendu in texte, attendu
    assert texte.count("612,37€") >= 3 and "183,71" not in texte and "horsTVA" in texte

def _pied_cadre_mm(html):
    return float(re.search(r"@frame pied_frame\s*\{[^}]*?top:\s*([0-9.]+)cm", html).group(1)) * 10

def _mesures(octets, html):
    """Documentation retirée de la version publique."""
    haut = _pied_cadre_mm(html)
    lignes = _lignes_pdf(octets)
    corps = [y for y, _x, _t, _p, _txt in lignes if y < haut]
    pied = [y for y, _x, _t, _p, _txt in lignes if y >= haut]
    assert corps and pied
    return max(corps), min(pied), haut

@pytest.mark.parametrize("facture", [False, True], ids=["sans_facture", "avec_3_factures"])
@pytest.mark.parametrize("qr", [False, True], ids=["qr_decoche", "qr_coche"])
@pytest.mark.parametrize("typique", [True, False], ids=["typique", "charge"])
@pytest.mark.parametrize("doc", ("quittance_trimestrielle", "recu_trimestriel"))
def test_une_page_trimestrielle_commerciale_taxee(app_test, moteur_pdf, semis_tva, monkeypatch, record_property, doc, typique, qr, facture):
    monkeypatch.setattr("db.quittances_tva.factures_du_document", lambda conn, ids: FACTURES3 if facture else [])
    _cocher('1' if qr else '0', SOC_T if typique else SOC)
    octets, html = _pdf(app_test, moteur_pdf, _url(doc, "commercial", True, typique=typique))
    cas = f"{doc}/{'typique' if typique else 'charge'}/{'qr' if qr else 'sans_qr'}/{'3 factures' if facture else 'sans facture'}"
    assert _pages(octets) == 1, cas
    bas_corps, haut_pied, haut_cadre = _mesures(octets, html)
    record_property("mesures_mm", f"{cas} : bas du corps {bas_corps:.1f}, haut du pied {haut_pied:.1f}, cadre {haut_cadre:.1f}")
    assert bas_corps < haut_pied, cas
    assert "TVA10%dutrimestre" in _pdf_texte(octets), cas

@pytest.mark.parametrize("facture", [False, True], ids=["sans_facture", "avec_3_factures"])
@pytest.mark.parametrize("qr", [False, True], ids=["qr_decoche", "qr_coche"])
def test_verrou_d1_qr_pied_complet_quatre_rendus(app_test, moteur_pdf, semis_tva, monkeypatch, qr, facture):

    bs4 = pytest.importorskip("bs4")
    monkeypatch.setattr("db.quittances_tva.factures_du_document", lambda conn, ids: FACTURES3 if facture else [])
    _cocher('1' if qr else '0')
    octets, html = _pdf(app_test, moteur_pdf, _url("quittance_trimestrielle", "commercial", True))
    pied = bs4.BeautifulSoup(html, "html.parser").find(id="pied")
    attendu = _sans_blancs(pied.get_text(" "))
    haut = _pied_cadre_mm(html)
    reel = _sans_blancs(" ".join(t for y, _x, _t, _p, t in _lignes_pdf(octets) if y >= haut))
    assert reel == attendu, (reel, attendu)
    assert PIED_TVA_PAS_FACTURE.replace(" ", "") in reel
    assert ("img" in str(pied)) is (qr and not facture)
    if facture:
        nom = "SCIExemplePatrimoineImmobilierFamilialdelaVallée"
        assert LIGNE_FACTURE3.format(nom="SCI Exemple Patrimoine Immobilier Familial de la Vallée").replace(" ", "") in reel and nom in reel

def test_ligne_de_facture_une_deux_trois_formes_exactes():
    from db.quittances_tva import texte_facture
    f = FACTURES3
    assert texte_facture(f[:1], "SCI X") == PIED_TVA_REFERENCE.format(numero="F-001", date="05/01/2026", nom_societe="SCI X")
    assert texte_facture(f[:2], "SCI X") == "Factures n° F-001 du 05/01/2026 et n° F-002 du 05/02/2026, émises par SCI X."
    assert texte_facture(f, "SCI X") == LIGNE_FACTURE3.format(nom="SCI X")
    assert texte_facture([], "SCI X") == ""

@pytest.mark.parametrize("url_pdf", ["/quittances/trimestrielle/{l}/pdf?annee=2026&trimestre=1", "/quittances/annuelle/{l}/pdf?annee=2026"])
def test_t10_p4_pied_de_la_constante_commercial_taxe(app_test, moteur_pdf, db_test, monkeypatch, url_pdf):
    _semer_fictif(db_test)
    monkeypatch.setattr("db.quittances_tva.factures_du_document", lambda conn, ids: [])
    texte, html = _rendu(app_test, moteur_pdf, url_pdf.format(l=LOC))
    assert PIED_TVA_PAS_FACTURE.replace(" ", "") in texte and "Facturen°" not in texte and "Facturesn°" not in texte
    assert "nestpasunefacture" not in texte and "TVAcollect" not in texte
    monkeypatch.setattr("db.quittances_tva.factures_du_document", lambda conn, ids: FACTURES3[:1])
    texte, _ = _rendu(app_test, moteur_pdf, url_pdf.format(l=LOC))
    assert "Facturen°F-001du05/01/2026,émisepar" in texte

@pytest.mark.parametrize("doc", ("quittance_trimestrielle", "recu_trimestriel"))
def test_t10_habitation_ni_phrase_ni_facture(app_test, moteur_pdf, semis_tva, monkeypatch, doc):
    monkeypatch.setattr("db.quittances_tva.factures_du_document", lambda conn, ids: FACTURES3)
    texte, _ = _rendu(app_test, moteur_pdf, _url(doc, "habitation", True))
    assert "nevautpasfacture" not in texte and "Facturen°" not in texte and "Facturesn°" not in texte and "TVA" not in texte

def _verifier_jamais_garde(client, moteur_pdf, url_apercu, url_pdf):
    """Documentation retirée de la version publique."""
    r = client.get(url_apercu)
    corps = r.get_data(as_text=True)
    assert r.status_code == 200 and "Document bloqué" not in corps and "TVA à renseigner" not in corps, url_apercu
    octets, _html = _pdf(client, moteur_pdf, url_pdf)
    assert octets.startswith(b"%PDF")

@pytest.mark.parametrize("doc", ("quittance_trimestrielle", "recu_trimestriel"))
def test_temoin_habitation_jamais_gardee(app_test, moteur_pdf, semis_tva, doc):
    _verifier_jamais_garde(app_test, moteur_pdf, _url(doc, "habitation", False), _url(doc, "habitation", True))

def test_temoin_commercial_non_taxe_jamais_garde(app_test, moteur_pdf, db_test):
    _semer_fictif(db_test, {m: None for m in ("2026-01", "2026-02", "2026-03")}, nature='non_soumis')
    c = sqlite3.connect(db_test)
    c.execute("UPDATE biens SET taux_tva=0 WHERE id_bien='bien_l2a1'")
    c.commit()
    c.close()
    _verifier_jamais_garde(app_test, moteur_pdf, URL_T, f"/quittances/trimestrielle/{LOC}/pdf?annee=2026&trimestre=1")

def test_temoin_meuble_non_assujetti_jamais_garde(app_test, moteur_pdf, db_test):
    _semer_fictif(db_test, {m: None for m in ("2026-01", "2026-02", "2026-03")}, nature='non_soumis')
    c = sqlite3.connect(db_test)
    c.execute("UPDATE societes SET regime_fiscal='LMNP', assujetti_tva=0 WHERE id_societe=?", (SOC_F,))
    c.execute("UPDATE biens SET taux_tva=0, type_lot='Appartement' WHERE id_bien='bien_l2a1'")
    c.commit()
    c.close()
    _verifier_jamais_garde(app_test, moteur_pdf, URL_T, f"/quittances/trimestrielle/{LOC}/pdf?annee=2026&trimestre=1")

def test_plusieurs_taux_un_couple_par_taux(app_test, moteur_pdf, db_test):

    _semer_fictif(db_test, {"2026-01": (1000, 6124), "2026-02": (1000, 6124), "2026-03": (2000, 12247)})
    texte, _ = _rendu(app_test, moteur_pdf, f"/quittances/trimestrielle/{LOC}/pdf?annee=2026&trimestre=1")
    assert "LoyerHTdutrimestre1224,74€TVA10%dutrimestre122,48€LoyerHTdutrimestre612,37€TVA20%dutrimestre122,47€" in texte

def test_tva_comprise_le_ht_du_mois_est_lu_du_fige_pas_du_loyer_appele(app_test, moteur_pdf, db_test):

    _semer_fictif(db_test, {m: (1000, 0) for m in ("2026-01", "2026-02", "2026-03")}, nature='ttc', loyer_appele=67361)
    texte, _ = _rendu(app_test, moteur_pdf, f"/quittances/trimestrielle/{LOC}/pdf?annee=2026&trimestre=1")
    assert texte.count("612,37€") >= 3 and "673,61" not in texte
    assert "LoyerHTdutrimestre1837,11€TVA10%dutrimestre183,72€" in texte

def test_mois_non_calcule_phrase_et_somme_des_deux_mois_calcules(app_test, moteur_pdf, db_test):

    _semer_fictif(db_test, {"2026-01": (1000, 6124), "2026-02": (1000, 6124), "2026-03": None})
    renseigner_bail_regularise(db_test)
    texte, _ = _rendu(app_test, moteur_pdf, f"/quittances/trimestrielle/{LOC}/pdf?annee=2026&trimestre=1")
    assert "LoyerHTdutrimestre1224,74€TVA10%dutrimestre122,48€" in texte
    assert _sans_blancs(PHRASE_QUITTANCE_NON_CALCULEE) in texte and "Moisconcernés:Mars2026" in texte

@pytest.mark.parametrize("url", [URL_T, URL_A])
def test_texte_b_aperçu_message_seul_pdf_409(app_test, db_test, url):

    _semer_fictif(db_test, {m: (1000, 0) for m in ("2026-01", "2026-02", "2026-03")}, nature='ttc', forfait=True, loyer_appele=67361)
    r = app_test.get(url)
    corps = html_lib.unescape(r.get_data(as_text=True))
    assert r.status_code == 200 and TEXTE_BLOQUE_FORFAIT_TTC in corps and "/pdf" not in corps and "€" not in corps.replace(TEXTE_BLOQUE_FORFAIT_TTC, "")
    p = app_test.get(url.replace(f"{LOC}?", f"{LOC}/pdf?"))
    assert p.status_code == 409 and TEXTE_BLOQUE_FORFAIT_TTC in html_lib.unescape(p.get_data(as_text=True)) and b"%PDF" not in p.get_data()

@pytest.mark.parametrize("url", [URL_T, URL_A])
def test_texte_f_signal_a_l_apercu_absent_du_pdf(app_test, moteur_pdf, db_test, url):
    _semer_fictif(db_test, nature='ht', forfait=True)
    assert SIGNAL_FORFAIT in html_lib.unescape(app_test.get(url).get_data(as_text=True))
    texte, _ = _rendu(app_test, moteur_pdf, url.replace(f"{LOC}?", f"{LOC}/pdf?"))
    assert "Chargesauforfait" not in texte and "Loyer" in texte

@pytest.mark.parametrize("url", [URL_T, URL_A])
def test_tva_illisible_message_sans_montant_jamais_500(app_test, db_test, url):

    _semer_fictif(db_test)
    c = sqlite3.connect(db_test)

    c.execute("DROP TRIGGER IF EXISTS trg_tva_flux_update")
    c.execute("UPDATE flux_financiers SET taux_tva_pdm=NULL WHERE id_locataire=? AND mois_facturation='2026-02'", (LOC,))
    c.commit()
    c.close()
    r = app_test.get(url)
    corps = html_lib.unescape(r.get_data(as_text=True))
    assert r.status_code == 200 and "TVA illisible" in corps and "Février 2026" in corps and "Preneur Fictif" in corps
    assert "61,24" not in corps and "€" not in corps
    p = app_test.get(url.replace(f"{LOC}?", f"{LOC}/pdf?"))
    assert p.status_code == 409 and b"%PDF" not in p.get_data()

def test_annuelle_lignes_somme_des_figes_pages_mesurees(app_test, moteur_pdf, db_test, record_property):
    _semer_fictif(db_test)
    octets, _ = _pdf(app_test, moteur_pdf, f"/quittances/annuelle/{LOC}/pdf?annee=2026")
    texte = _pdf_texte(octets)
    assert "LoyerHT1837,11€" in texte and "TVA10%183,72€" in texte and "183,71" not in texte
    record_property("pages_annuelle", str(_pages(octets)))

def test_annuelle_pages_qr_decoche(app_test, moteur_pdf, db_test, record_property):

    _semer_fictif(db_test)
    _cocher('0', SOC_F)
    octets, _ = _pdf(app_test, moteur_pdf, f"/quittances/annuelle/{LOC}/pdf?annee=2026")
    assert octets.startswith(b"%PDF")
    record_property("pages_annuelle_qr_decoche", str(_pages(octets)))

def test_le_declencheur_refuse_tva_sans_taux(db_test):

    from db.migration_tva_loyers import MSG_SQL
    _semer_fictif(db_test)
    c = sqlite3.connect(db_test)
    assert c.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='trg_tva_flux_update'").fetchone()
    with pytest.raises(sqlite3.IntegrityError, match="TVA incoherente"):
        c.execute("UPDATE flux_financiers SET taux_tva_pdm=NULL WHERE id_locataire=? AND mois_facturation='2026-02'", (LOC,))
    assert MSG_SQL.startswith("TVA incoherente")
    c.close()

def _habitation_non_declaree(db, regime, activite='', type_lot='Appartement'):
    """Documentation retirée de la version publique."""
    _semer_fictif(db, {m: None for m in ("2026-01", "2026-02", "2026-03")}, nature=None, regime=regime)
    c = sqlite3.connect(db)
    c.execute("UPDATE biens SET taux_tva=0, type_lot=?, type_activite_lmnp=? WHERE id_bien='bien_l2a1'", (type_lot, activite))
    c.commit()
    c.close()

_PAIRES = (("apercu_t", URL_T, f"/quittances/trimestrielle/{LOC}/pdf?annee=2026&trimestre=1"),
           ("apercu_a", URL_A, f"/quittances/annuelle/{LOC}/pdf?annee=2026"))

@pytest.mark.parametrize("regime", ["Vide", "Meublé"], ids=["bail_nu_usage_vide", "bail_meuble_classique"])
@pytest.mark.parametrize("paire", _PAIRES, ids=[p[0] for p in _PAIRES])
def test_temoin_habitation_nature_non_declaree_jamais_gardee(app_test, moteur_pdf, db_test, regime, paire):

    _habitation_non_declaree(db_test, regime)
    _verifier_jamais_garde(app_test, moteur_pdf, paire[1], paire[2])
    octets, _html = _pdf(app_test, moteur_pdf, paire[2])
    assert "TVA" not in _pdf_texte(octets)

@pytest.mark.parametrize("cas", ["parahotellerie", "regime_vide"])
@pytest.mark.parametrize("paire", _PAIRES, ids=[p[0] for p in _PAIRES])
def test_temoin_bloque_parahotellerie_ou_regime_vide(app_test, db_test, cas, paire):

    if cas == "parahotellerie":
        _habitation_non_declaree(db_test, "Meublé", activite="parahotellerie")
    else:
        _habitation_non_declaree(db_test, "")
    r = app_test.get(paire[1])
    corps = html_lib.unescape(r.get_data(as_text=True))
    assert r.status_code == 200 and "Document bloqué" in corps and "€" not in corps
    p = app_test.get(paire[2])
    assert p.status_code == 409 and b"%PDF" not in p.get_data()

@pytest.mark.parametrize("paire", _PAIRES, ids=[p[0] for p in _PAIRES])
def test_temoin_c_local_commercial_regime_vide_bloque(app_test, db_test, paire):

    _habitation_non_declaree(db_test, "Vide", type_lot="Local commercial")
    r = app_test.get(paire[1])
    corps = html_lib.unescape(r.get_data(as_text=True))
    assert r.status_code == 200 and "Document bloqué" in corps and "€" not in corps
    p = app_test.get(paire[2])
    assert p.status_code == 409 and b"%PDF" not in p.get_data()

@pytest.mark.parametrize("paire", _PAIRES, ids=[p[0] for p in _PAIRES])
def test_temoin_d1_tva_figee_sur_bail_nu_nature_ht_imprimee(app_test, moteur_pdf, db_test, paire):

    _semer_fictif(db_test, nature='ht', regime="Vide")
    c = sqlite3.connect(db_test)
    c.execute("UPDATE biens SET type_lot='Appartement', type_activite_lmnp='' WHERE id_bien='bien_l2a1'")
    c.commit()
    c.close()
    assert "Document bloqué" not in html_lib.unescape(app_test.get(paire[1]).get_data(as_text=True))
    p = app_test.get(paire[2])
    assert p.status_code == 200 and p.get_data().startswith(b"%PDF")
    texte = _pdf_texte(p.get_data())
    if paire[0] == "apercu_t":
        attendus = ("LoyerHTdutrimestre1837,11€", "TVA10%dutrimestre183,72€")
    else:
        attendus = ("LoyerHT1837,11€", "TVA10%183,72€")
    for attendu in attendus:
        assert attendu in texte, attendu

@pytest.mark.parametrize("paire", _PAIRES, ids=[p[0] for p in _PAIRES])
def test_temoin_d2_tva_figee_sur_bail_nu_nature_non_declaree_bloque(app_test, moteur_pdf, db_test, paire):

    _semer_fictif(db_test, nature=None, regime="Vide")
    c = sqlite3.connect(db_test)
    c.execute("UPDATE biens SET type_lot='Appartement', type_activite_lmnp='' WHERE id_bien='bien_l2a1'")
    c.commit()
    c.close()
    corps = html_lib.unescape(app_test.get(paire[1]).get_data(as_text=True))
    assert "Document bloqué" in corps and "€" not in corps
    p = app_test.get(paire[2])
    assert p.status_code == 409 and b"%PDF" not in p.get_data()

def _cellules(html, selecteur):
    bs4 = pytest.importorskip("bs4")
    ligne = bs4.BeautifulSoup(html, "html.parser").select_one(selecteur)
    assert ligne is not None, selecteur
    return [_sans_blancs(td.get_text(" ")).replace("+", "") for td in ligne.find_all(["td", "th"])]

@pytest.mark.parametrize("periode", ["trimestrielle", "annuelle"])
def test_bilan_ttc_trois_mois_payes_au_ttc_exact(app_test, moteur_pdf, db_test, periode):

    _semer_fictif(db_test)
    url = (f"/quittances/trimestrielle/{LOC}/pdf?annee=2026&trimestre=1" if periode == "trimestrielle"
           else f"/quittances/annuelle/{LOC}/pdf?annee=2026")
    _octets, html = _pdf(app_test, moteur_pdf, url)
    texte = _sans_blancs(html_lib.unescape(re.sub(r"<[^>]+>", " ", html)))
    assert "Trop-perçu" not in texte
    if periode == "trimestrielle":
        assert "affectésàdesdettes" not in texte
        cases = _cellules(html, "table.bilan tr:nth-of-type(2)")
        assert cases[1:] == ["2260,83€", "2260,83€", "2260,83€", "0,00€"], cases
    else:
        assert "envotrefaveur" not in texte
        cases = _cellules(html, "tfoot tr.total")
        assert cases[3] == "2260,83€" and cases[4] == "2260,83€", cases
