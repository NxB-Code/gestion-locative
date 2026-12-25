"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest

from db.depot_garantie import preparer_attestation_restitution

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"
LOC = "loc_d1s2a"

def _texte(html):
    texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    texte = html_lib.unescape(texte).strip().replace("\xa0", " ").replace(" ", " ")
    return re.sub(r" ([,.)])", r"\1", texte).replace("( ", "(")

@pytest.fixture
def moteur_pdf(monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    prises = []
    reel = pdf_service.html_vers_pdf
    moteur = pdf_service.get_pdf_engine()

    def espion(html):
        prises.append(html)
        return reel(html) if moteur else b"%PDF-1.4\n% DOC1S2A"
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: moteur or "fake")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", espion)
    return prises

@pytest.fixture
def dossier(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, adresse_siege, archive) "
                 "VALUES ('soc_d1s2a', 'SCI D1S2A', '12 rue de Test, 75001 Ville-Test', 0)")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                 "VALUES ('bien_d1s2a', 'soc_d1s2a', '1 rue D1S2A', 40.0, 0)")
    conn.execute(
        "INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        "statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, solde_ouverture, email_contact) "
        "VALUES (?, 'Locataire D1S2A', 'bien_d1s2a', '2024-01-01', 'Sorti', 60000, 5000, 80000, 0, 'd1s2a@example.test')",
        (LOC,))
    conn.commit()
    conn.close()

    def poser(statut, deductions=0, motif="", restitue=None, date_rest="2026-03-10", depot=80000, **retenues):
        net = max(0, depot - deductions) if restitue is None else restitue
        colonnes = {"id_restitution": f"R-{statut}-{deductions}-{net}", "id_locataire": LOC,
                    "date_restitution": date_rest, "depot_initial": depot, "montant_dg": depot,
                    "deductions": deductions, "motif_deductions": motif, "montant_restitue": net,
                    "statut": statut, "date_remise_cles": "2026-02-28"}
        colonnes.update(retenues)
        c = sqlite3.connect(db_test)
        c.execute("INSERT INTO restitutions_dg (" + ",".join(colonnes) + ") VALUES ("
                  + ",".join("?" * len(colonnes)) + ")", list(colonnes.values()))
        c.commit()
        c.close()
    return poser

def _apercu(client):
    r = client.get(f"/dg/{LOC}/apercu")
    assert r.status_code == 200
    return _texte(r.get_data(as_text=True))

def test_restitue_avec_deduction_phrase_complete(app_test, dossier):
    dossier("Restitué", deductions=15000, motif="remise en état de la cuisine")
    page = _apercu(app_test)
    assert "Détail de la restitution" in page
    assert ("Le bailleur certifie avoir restitué la somme de 650,00 € le 10/03/2026, "
            "sur un dépôt de garantie de 800,00 €, déduction faite de 150,00 € "
            "(remise en état de la cuisine)") in page
    assert "Projet :" not in page

def test_restitue_sans_deduction_phrase_arretee_apres_le_depot(app_test, dossier):
    dossier("Restitué")
    page = _apercu(app_test)
    assert "Détail de la restitution" in page
    assert ("Le bailleur certifie avoir restitué la somme de 800,00 € le 10/03/2026, "
            "sur un dépôt de garantie de 800,00 €.") in page
    assert "déduction faite" not in page

def test_restitue_deduction_ventilee_motif_tire_des_libelles(app_test, dossier):
    dossier("Restitué", deductions=0, restitue=70000, retenue_nettoyage=10000)
    page = _apercu(app_test)
    assert "Détail de la restitution" in page
    assert "déduction faite de 100,00 € (remise en état / nettoyage)" in page

def test_restitue_incoherent_pas_d_attestation_et_raison_dite(app_test, dossier):
    dossier("Restitué", deductions=15000, restitue=80000)
    page = _apercu(app_test)
    assert "Détail de la restitution" in page
    assert "certifie" not in page
    assert "Projet : restitution non certifiable" in page
    assert "ne concordent pas" in page

def test_restitue_sans_date_pas_d_attestation(app_test, dossier):
    dossier("Restitué", date_rest="")
    page = _apercu(app_test)
    assert "Détail de la restitution" in page
    assert "certifie" not in page
    assert "la date de restitution n'est pas renseignée" in page

@pytest.mark.parametrize("statut,bandeau", [
    ("Litige", "Projet : restitution en litige"),
    ("En cours", "Projet : restitution non encore effectuée"),
    ("En attente", "Projet : restitution non encore effectuée"),
])
def test_statut_non_restitue_apercu_sans_certifie(app_test, dossier, statut, bandeau):
    dossier(statut, deductions=15000, motif="dégradations")
    page = _apercu(app_test)
    assert "Détail de la restitution" in page
    assert statut in page
    assert bandeau in page
    assert "certifie" not in page

@pytest.mark.parametrize("statut", ["Litige", "En cours", "En attente"])
def test_statut_non_restitue_pdf_refuse(app_test, dossier, moteur_pdf, statut):
    dossier(statut)
    r = app_test.get(f"/dg/{LOC}/pdf", follow_redirects=False)
    assert r.status_code in (302, 303)
    assert r.headers["Location"].endswith(f"/dg/{LOC}?pdf_refuse=1")
    assert moteur_pdf == []

def _refus_pdf(app_test, moteur_pdf):
    """Documentation retirée de la version publique."""
    r = app_test.get(f"/dg/{LOC}/pdf", follow_redirects=False)
    assert r.status_code in (302, 303)
    assert moteur_pdf == []
    return _texte(app_test.get(r.headers["Location"]).get_data(as_text=True))

def test_pdf_refuse_dit_pourquoi(app_test, dossier, moteur_pdf):
    dossier("En cours")
    page = _refus_pdf(app_test, moteur_pdf)
    assert "Restitution DG" in page
    assert ("Le PDF de restitution n'est pas produit : la restitution n'est pas encore effectuée. "
            "L'aperçu « Projet » reste consultable.") in page

def test_pdf_refuse_lien_vers_apercu_projet_de_bout_en_bout(app_test, dossier, moteur_pdf):
    """Documentation retirée de la version publique."""
    dossier("En cours")
    r = app_test.get(f"/dg/{LOC}/pdf", follow_redirects=False)
    assert r.status_code in (302, 303)
    suivie = app_test.get(r.headers["Location"])
    assert suivie.status_code == 200
    brut = suivie.get_data(as_text=True)
    assert "L'aperçu « Projet » reste consultable." in _texte(brut)
    liens = re.findall(r'<a href="([^"]+)"[^>]*>Voir l\'aperçu</a>', brut)
    assert liens == [f"/dg/{LOC}/apercu"]
    apercu = app_test.get(liens[0])
    assert apercu.status_code == 200
    assert "Projet : restitution non encore effectuée" in _texte(apercu.get_data(as_text=True))
    assert moteur_pdf == []

def test_formulaire_sans_refus_pas_de_lien_voir_l_apercu(app_test, dossier):
    dossier("En cours")
    brut = app_test.get(f"/dg/{LOC}").get_data(as_text=True)
    assert "Restitution DG" in _texte(brut)
    assert "Voir l'aperçu" not in brut

def test_pdf_incoherent_refuse(app_test, dossier, moteur_pdf):
    dossier("Restitué", deductions=15000, restitue=80000)
    page = _refus_pdf(app_test, moteur_pdf)
    assert "Restitution DG" in page
    assert ("Le PDF de restitution n'est pas produit : le dépôt, la déduction et le montant restitué enregistrés "
            "ne concordent pas.") in page

def test_pdf_restitue_produit_avec_attestation_et_sans_projet(app_test, dossier, moteur_pdf):
    dossier("Restitué", deductions=15000, motif="dégradations")
    r = app_test.get(f"/dg/{LOC}/pdf")
    assert r.status_code == 200 and r.mimetype == "application/pdf"
    assert len(moteur_pdf) == 1
    page = _texte(moteur_pdf[0])
    assert "Détail de la restitution" in page
    assert "Le bailleur certifie avoir restitué la somme de 650,00 €" in page
    assert "Projet :" not in page

def test_apercu_sans_restitution_enregistree_pas_de_certifie(app_test, dossier):
    page = _apercu(app_test)
    assert "AUCUNE restitution enregistrée" in page
    assert "certifie" not in page

def test_lettre_sans_fait_a_ville(app_test, dossier):
    dossier("Restitué", deductions=15000, motif="dégradations")
    r = app_test.get(f"/dg/{LOC}/lettre")
    assert r.status_code == 200
    page = _texte(r.get_data(as_text=True))
    assert "SCI D1S2A" in page
    assert "12 rue de Test, 75001 Ville-Test" in page
    aujourdhui = date.today().strftime("%d/%m/%Y")
    assert "Le bailleur" in page
    assert "Le " + aujourdhui in page
    assert page.index("Le " + aujourdhui) < page.index("Le bailleur")
    assert "[ville]" not in page
    assert "Fait à" not in page

def test_lettre_source_sans_cles_mortes_ville():
    source = (TEMPLATES_DIR / "dg_lettre_restitution.html").read_text(encoding="utf-8")
    assert "adresse_siege" in source
    assert "ville_siege" not in source
    assert "code_postal_siege" not in source
    assert "Fait à" not in source

def test_apercu_cite_l_article_22_sans_le_22_1_et_dit_le_bien(app_test, dossier):
    dossier("Restitué", deductions=15000, motif="dégradations")
    page = _apercu(app_test)
    assert "Détail de la restitution" in page
    assert "Conformément à l'article 22 de la loi n°89-462 du 6 juillet 1989" in page
    assert "22-1" not in page
    assert "du bien situé au 1 rue D1S2A" in page
    assert "du logement situé au" not in page

@pytest.mark.parametrize("type_lot,regime", [("Parking", "Vide"), ("Appartement", "Commercial 3-6-9"),
                                              ("Appartement", "Précaire")])
def test_article_22_non_cite_hors_logement_d_habitation(app_test, db_test, dossier, type_lot, regime):
    dossier("Restitué")
    c = sqlite3.connect(db_test)
    c.execute("UPDATE biens SET type_lot=?, regime_location=? WHERE id_bien='bien_d1s2a'", (type_lot, regime))
    c.commit()
    c.close()
    page = _apercu(app_test)
    assert "Document généré automatiquement le" in page
    assert "Le bailleur certifie avoir restitué la somme de 800,00 €" in page
    assert "article 22" not in page.lower()
    lettre = _texte(app_test.get(f"/dg/{LOC}/lettre").get_data(as_text=True))
    assert "procède à la restitution de votre dépôt de garantie" in lettre
    assert "Conformément à l'article 22" not in lettre
    assert "Art. 22 loi" not in lettre

@pytest.mark.parametrize("avec_bail_commercial", [True, False])
def test_article_22_lit_le_bail_signe_pas_seulement_le_bien(app_test, db_test, dossier, avec_bail_commercial):
    """Documentation retirée de la version publique."""
    dossier("Restitué")
    c = sqlite3.connect(db_test)
    c.execute("UPDATE biens SET type_lot='Appartement', regime_location='Vide' WHERE id_bien='bien_d1s2a'")
    if avec_bail_commercial:
        c.execute("INSERT INTO baux (id_locataire, version, statut, date_signature, date_debut, regime_location) "
                  "VALUES (?, 1, 'Actif', '2020-01-01', '2020-01-01', 'Commercial 3-6-9')", (LOC,))
    c.commit()
    c.close()
    apercu = _apercu(app_test)
    assert "Le bailleur certifie avoir restitué la somme de 800,00 €" in apercu
    lettre = _texte(app_test.get(f"/dg/{LOC}/lettre").get_data(as_text=True))
    assert "procède à la restitution de votre dépôt de garantie" in lettre
    assert ("Conformément à l'article 22" in apercu) is (not avec_bail_commercial)
    assert ("Conformément à l'article 22" in lettre) is (not avec_bail_commercial)
    assert ("Art. 22 loi" in lettre) is (not avec_bail_commercial)

@pytest.mark.parametrize("regime", ["Vide", "Meublé"])
def test_article_22_cite_pour_un_logement_d_habitation(app_test, db_test, dossier, regime):
    dossier("Restitué")
    c = sqlite3.connect(db_test)
    c.execute("UPDATE biens SET regime_location=? WHERE id_bien='bien_d1s2a'", (regime,))
    c.commit()
    c.close()
    lettre = _texte(app_test.get(f"/dg/{LOC}/lettre").get_data(as_text=True))
    assert "Conformément à l'article 22 de la loi n° 89-462 du 6 juillet 1989 modifiée, je procède à la restitution" in lettre
    assert "Art. 22 loi n° 89-462 du 6 juillet 1989" in lettre

@pytest.mark.parametrize("chemin,presence,citations", [
    ("pdf", "Le bailleur certifie avoir restitué la somme de 800,00 €", ("Conformément à l'article 22",)),
    ("lettre/pdf", "procède à la restitution de votre dépôt de garantie",
     ("Conformément à l'article 22", "Art. 22 loi")),
])
@pytest.mark.parametrize("type_lot,citee", [("Parking", False), ("Appartement", True)])
def test_pdf_article_22_suit_le_drapeau_loi_89_comme_l_ecran(
        app_test, db_test, dossier, moteur_pdf, chemin, presence, citations, type_lot, citee):
    """Documentation retirée de la version publique."""
    dossier("Restitué")
    c = sqlite3.connect(db_test)
    c.execute("UPDATE biens SET type_lot=?, regime_location='Vide' WHERE id_bien='bien_d1s2a'", (type_lot,))
    c.commit()
    c.close()
    r = app_test.get(f"/dg/{LOC}/{chemin}")
    assert r.status_code == 200 and r.mimetype == "application/pdf"
    assert len(moteur_pdf) == 1
    page = _texte(moteur_pdf[0])
    assert presence in page
    for citation in citations:
        assert (citation in page) is citee, citation

def test_date_de_restitution_a_venir_pas_d_attestation(app_test, dossier, moteur_pdf):
    demain = (date.today() + timedelta(days=1)).isoformat()
    dossier("Restitué", date_rest=demain)
    page = _apercu(app_test)
    assert "Détail de la restitution" in page
    assert "certifie" not in page
    assert "la date de restitution est postérieure à aujourd'hui" in page
    assert "Le PDF de restitution n'est pas produit : la date de restitution est postérieure" in _refus_pdf(
        app_test, moteur_pdf)

def test_date_de_restitution_du_jour_est_certifiable(app_test, dossier):
    """Documentation retirée de la version publique."""
    dossier("Restitué", date_rest=date.today().isoformat())
    page = _apercu(app_test)
    assert "Détail de la restitution" in page
    assert "Le bailleur certifie avoir restitué la somme de 800,00 €" in page

def test_deductions_egales_ou_superieures_au_depot_pas_de_certifie_zero_euro(app_test, dossier):
    dossier("Restitué", deductions=90000, restitue=0, motif="dégradations")
    page = _apercu(app_test)
    assert "Détail de la restitution" in page
    assert "certifie" not in page
    assert "restitué la somme de 0,00" not in page
    assert "les sommes retenues atteignent ou dépassent le dépôt de garantie" in page

@pytest.mark.parametrize("statut", ["restitué", "Restitue", "Restitué "])
def test_seule_la_valeur_exacte_restitue_est_certifiable(app_test, dossier, moteur_pdf, statut):
    dossier(statut)
    page = _apercu(app_test)
    assert "Détail de la restitution" in page
    assert "certifie" not in page
    assert "Projet : restitution non encore effectuée" in page
    _refus_pdf(app_test, moteur_pdf)

def _ligne(**changements):
    ligne = {"statut": "Restitué", "montant_dg": 80000, "depot_initial": 80000, "montant_restitue": 80000,
             "deductions": 0, "date_restitution": "2026-03-10"}
    ligne.update(changements)
    return ligne

def test_attestation_temoin_certifiable():
    a = preparer_attestation_restitution(_ligne())
    assert a["certifiable"] is True and a["depot"] == 80000 and a["montant_restitue"] == 80000
    assert a["date_restitution"] == "10/03/2026" and a["deduction"] == 0

def test_attestation_depot_nul_non_certifiable():
    a = preparer_attestation_restitution(_ligne(montant_dg=0, depot_initial=0, montant_restitue=0))
    assert a["certifiable"] is False and a["raison"] == "le dépôt de garantie enregistré est nul"

def test_attestation_montants_illisibles_non_certifiables():
    a = preparer_attestation_restitution(_ligne(montant_restitue="abc"))
    assert a["certifiable"] is False and a["raison"] == "les montants enregistrés sont illisibles"
    assert preparer_attestation_restitution(_ligne(montant_restitue=None, montant_dg=0, depot_initial=0))[
        "raison"] == "le dépôt de garantie enregistré est nul"

def test_attestation_repli_sur_depot_initial_quand_montant_dg_absent():
    a = preparer_attestation_restitution(_ligne(montant_dg=0, depot_initial=123456, montant_restitue=123456))
    assert a["certifiable"] is True and a["depot"] == 123456

    b = preparer_attestation_restitution(_ligne(montant_dg=80000, depot_initial=123456, montant_restitue=80000))
    assert b["certifiable"] is True and b["depot"] == 80000
    assert preparer_attestation_restitution(_ligne(montant_dg=None, depot_initial=123456,
                                                   montant_restitue=123456))["depot"] == 123456

@pytest.mark.parametrize("statut", [None, "", "En cours", "Litige", "restitué"])
def test_attestation_statut_autre_que_restitue_non_certifiable(statut):
    assert preparer_attestation_restitution(_ligne(statut=statut))["certifiable"] is False

def test_attestation_les_deductions_saisies_priment_sur_les_retenues():
    a = preparer_attestation_restitution(_ligne(deductions=10000, retenue_nettoyage=5000, montant_restitue=70000))
    assert a["certifiable"] is True and a["deduction"] == 10000

def test_attestation_plusieurs_retenues_motif_separe_par_une_virgule():
    a = preparer_attestation_restitution(_ligne(retenue_loyers=10000, retenue_degradations=5000,
                                                montant_restitue=65000))
    assert a["certifiable"] is True and a["deduction"] == 15000
    assert a["motif"] == "loyers et charges dus, dégradations"
    b = preparer_attestation_restitution(_ligne(retenue_loyers=10000, montant_restitue=70000,
                                                motif_deductions="loyer de mars"))
    assert b["motif"] == "loyer de mars"

def test_attestation_date_a_venir_limite_stricte():
    ligne = _ligne(date_restitution="2026-03-11")
    assert preparer_attestation_restitution(ligne, aujourdhui=date(2026, 3, 11))["certifiable"] is True
    a = preparer_attestation_restitution(ligne, aujourdhui=date(2026, 3, 10))
    assert a["certifiable"] is False and a["raison"] == "la date de restitution est postérieure à aujourd'hui"

def test_attestation_deductions_atteignant_le_depot_non_certifiable_limite():
    base = dict(montant_restitue=0)
    egal = preparer_attestation_restitution(_ligne(deductions=80000, **base))
    assert egal["certifiable"] is False and "atteignent ou dépassent" in egal["raison"]
    juste_sous = preparer_attestation_restitution(_ligne(deductions=79999, montant_restitue=1))
    assert juste_sous["certifiable"] is True and juste_sous["montant_restitue"] == 1

def test_dossier_ou_seul_depot_initial_est_connu_seul_le_statut_le_rend_non_certifiable():
    """Documentation retirée de la version publique."""
    dossier = dict(montant_dg=0, depot_initial=123456, montant_restitue=123456, deductions=0,
                   date_restitution="2026-06-01")
    restitue = preparer_attestation_restitution(_ligne(statut="Restitué", **dossier))
    assert restitue["certifiable"] is True and restitue["depot"] == 123456 and restitue["montant_restitue"] == 123456
    en_cours = preparer_attestation_restitution(_ligne(statut="En cours", **dossier))
    assert en_cours["certifiable"] is False
    assert en_cours["raison"] == "la restitution n'est pas encore effectuée"

_DEBUT = "Le PDF de restitution n'est pas produit : "
_CORRIGEZ = " Corrigez la restitution du dépôt de garantie, puis revenez ici."
_APERCU = " L'aperçu « Projet » reste consultable."
_ENREGISTREZ = " Enregistrez la restitution du dépôt de garantie, puis revenez ici."

def _message_refus(brut):
    """Documentation retirée de la version publique."""
    blocs = re.findall(r'<div class="alert alert-[a-z]+[^"]*" role="alert">(.*?)<button', brut, flags=re.S)
    trouves = [_texte(b) for b in blocs if _DEBUT.strip() in _texte(b)]
    assert len(trouves) == 1, f"{len(trouves)} bloc(s) de refus trouvé(s) sur {len(blocs)} alerte(s), un seul attendu"
    return trouves[0]

_RAISONS_REFUS = [
    ("aucune", None,
     _DEBUT + "aucune restitution n'est enregistrée." + _ENREGISTREZ + _APERCU, True),
    ("litige", dict(statut="Litige"),
     _DEBUT + "la restitution est en litige." + _CORRIGEZ + _APERCU, True),
    ("pas_effectuee", dict(statut="En cours"),
     _DEBUT + "la restitution n'est pas encore effectuée." + _APERCU, True),

    ("illisible", dict(statut="Restitué", deductions="abc", restitue=0),
     _DEBUT + "les montants enregistrés sont illisibles." + _CORRIGEZ, False),
    ("sans_date", dict(statut="Restitué", date_rest=""),
     _DEBUT + "la date de restitution n'est pas renseignée." + _CORRIGEZ + _APERCU, True),

    ("date_a_venir", dict(statut="Restitué", date_rest="DEMAIN"),
     _DEBUT + "la date de restitution est postérieure à aujourd'hui." + _CORRIGEZ + _APERCU, True),
    ("depot_nul", dict(statut="Restitué", depot=0, restitue=0),
     _DEBUT + "le dépôt de garantie enregistré est nul." + _CORRIGEZ + _APERCU, True),
    ("retenues_au_depot", dict(statut="Restitué", deductions=90000, restitue=0, motif="dégradations"),
     _DEBUT + "les sommes retenues atteignent ou dépassent le dépôt de garantie : aucune somme n'est restituée."
     + _CORRIGEZ + _APERCU, True),
    ("ne_concordent_pas", dict(statut="Restitué", deductions=15000, restitue=80000),
     _DEBUT + "le dépôt, la déduction et le montant restitué enregistrés ne concordent pas." + _CORRIGEZ + _APERCU, True),
]

@pytest.mark.parametrize("nom,pose,attendu,apercu_repond", _RAISONS_REFUS, ids=[r[0] for r in _RAISONS_REFUS])
def test_refus_pdf_texte_exact_par_raison_et_apercu_promis_seulement_s_il_repond(
        app_test, dossier, moteur_pdf, nom, pose, attendu, apercu_repond):
    if pose is not None:
        pose = dict(pose)
        if pose.get("date_rest") == "DEMAIN":
            pose["date_rest"] = (date.today() + timedelta(days=1)).isoformat()
        dossier(pose.pop("statut"), **pose)
    r = app_test.get(f"/dg/{LOC}/pdf", follow_redirects=False)
    assert r.status_code in (302, 303)
    assert moteur_pdf == []
    assert r.headers["Location"].endswith("?pdf_refuse=1" if apercu_repond else "?pdf_refuse=sans_apercu")
    suivie = app_test.get(r.headers["Location"])
    assert suivie.status_code == 200
    brut = suivie.get_data(as_text=True)
    page = _texte(brut)
    assert "Restitution DG" in page
    assert attendu in page

    message = _message_refus(brut)
    assert message.startswith(_DEBUT) and attendu == message
    assert ".." not in message and ". ." not in message
    apres = message.split(_DEBUT, 1)[1]
    assert apres[0].islower()
    liens = re.findall(r'<a href="([^"]+)"[^>]*>Voir l\'aperçu</a>', brut)
    if apercu_repond:
        assert liens == [f"/dg/{LOC}/apercu"]
        assert "L'aperçu « Projet » reste consultable." in page
        assert app_test.get(liens[0]).status_code == 200
    else:
        assert liens == []
        assert "reste consultable" not in page

def test_aucune_restitution_dit_d_enregistrer_et_non_de_corriger_et_l_apercu_repond(app_test, dossier, moteur_pdf):
    """Documentation retirée de la version publique."""
    r = app_test.get(f"/dg/{LOC}/pdf", follow_redirects=False)
    assert r.status_code in (302, 303) and moteur_pdf == []
    brut = app_test.get(r.headers["Location"]).get_data(as_text=True)
    page = _texte(brut)
    assert "Restitution DG" in page
    assert "Enregistrez la restitution du dépôt de garantie, puis revenez ici." in page
    assert "Corrigez" not in page
    liens = re.findall(r'<a href="([^"]+)"[^>]*>Voir l\'aperçu</a>', brut)
    assert liens == [f"/dg/{LOC}/apercu"]
    apercu = app_test.get(liens[0])
    assert apercu.status_code == 200
    assert "AUCUNE restitution enregistrée" in _texte(apercu.get_data(as_text=True))
