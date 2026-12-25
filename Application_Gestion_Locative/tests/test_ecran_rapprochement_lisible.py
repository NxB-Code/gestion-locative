"""Documentation retirée de la version publique."""
from __future__ import annotations

import sqlite3

import pytest
from bs4 import BeautifulSoup

URL_LOYER = "/rapprochement/flux_loyer_attendu/F-S1-08"

def _semis(db_path, lignes_s1=None):
    conn = sqlite3.connect(db_path)
    for n in (1, 2):
        conn.execute("INSERT INTO societes(id_societe,nom_societe,archive) VALUES (?,?,0)",
                     (f"S{n}", f"Société fictive {n}"))
        conn.execute("INSERT INTO comptes_bancaires(id_compte,id_societe,libelle) VALUES (?,?,?)",
                     (f"C{n}", f"S{n}", f"Compte fictif {n}"))
        conn.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,archive,surface_m2) "
                     "VALUES (?,?,?,0,45)", (f"B{n}", f"S{n}", f"{n} rue Fictive"))
        conn.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,"
                     "statut_locataire,date_entree_bail,loyer_hc_bail,charges_bail) "
                     "VALUES (?,?,?,'Actif','2026-01-01',45000,5000)",
                     (f"L{n}", f"B{n}", f"Locataire fictif {n}"))
        conn.execute("INSERT INTO flux_financiers(id_transaction,id_locataire,mois_facturation,"
                     "loyer_hc_appele,charges_appelees,total_appele,total_encaisse_reel,"
                     "statut_paiement,solde_comptable) VALUES (?,?,'2026-08',45000,5000,50000,20000,"
                     "'Partiel',30000)", (f"F-S{n}-08", f"L{n}"))
    lignes = lignes_s1 if lignes_s1 is not None else [
        ("R-A", "C1", "2026-08-04", 50000, "", ""),
        ("R-B", "C1", "2026-09-10", 49900, "", ""),
        ("R-STATUT", "C1", "2026-08-02", 50000, "Rapproché", "Q-X"),
        ("R-TABLE", "C1", "2026-08-05", 50000, "", ""),
        ("R-DEBIT", "C1", "2026-08-03", -50000, "", ""),
        ("R-LOIN", "C1", "2026-10-10", 50000, "", ""),
        ("R-S2", "C2", "2026-08-03", 50000, "", ""),
    ]
    for id_ligne, compte, jour, montant, statut, trx in lignes:
        conn.execute(
            "INSERT INTO releve_bancaire(id_ligne,date_operation,libelle,montant,sens,id_compte,"
            "statut,id_transaction,id_transaction_matched) VALUES (?,?,?,?,?,?,?,?,?)",
            (id_ligne, jour, f"VIR {id_ligne}", montant, "credit" if montant > 0 else "debit",
             compte, statut or "Non rapproché", trx, trx))
    if lignes_s1 is None:
        conn.execute("INSERT INTO rapprochements(id_origine,type_flux,id_flux,montant_centimes,"
                     "type_origine) VALUES ('AUTRE-ORIGINE','releve_bancaire','R-TABLE',50000,"
                     "'flux_loyer_attendu')")
    conn.commit()
    conn.close()

@pytest.fixture
def ecran(app_test, db_test):
    _semis(db_test)
    return app_test, db_test

def _soup(client, url=URL_LOYER):
    reponse = client.get(url)
    assert reponse.status_code == 200
    return BeautifulSoup(reponse.get_data(as_text=True), "html.parser")

def _candidates(soup):
    return [tr["data-ligne"] for tr in soup.select('[data-testid="lignes-candidates"] tr[data-ligne]')]

def _champs(form):
    """Documentation retirée de la version publique."""
    return {i["name"]: i.get("value", "") for i in form.select("input[name]")}

def _nb_rapprochements(db_path, id_origine=None):
    with sqlite3.connect(db_path) as conn:
        if id_origine:
            return conn.execute("SELECT COUNT(*) FROM rapprochements WHERE id_origine=?",
                                (id_origine,)).fetchone()[0]
        return conn.execute("SELECT COUNT(*) FROM rapprochements").fetchone()[0]

def test_carte_operation_rappelle_qui_quoi_combien(ecran):
    client, _ = ecran
    soup = _soup(client)
    carte = soup.select_one('[data-testid="carte-operation"]')
    assert carte is not None
    assert carte.select_one('[data-testid="operation-titre"]').get_text(strip=True) == \
        "Loyer de août 2026 — Locataire fictif 1 — 1 rue Fictive"
    assert carte.select_one('[data-testid="operation-attendu"]').get_text(strip=True).startswith("500,00")
    assert carte.select_one('[data-testid="operation-encaisse"]').get_text(strip=True).startswith("200,00")
    assert carte.select_one('[data-testid="operation-reste"]').get_text(strip=True).startswith("300,00")

def test_carte_depense_fournisseur_categorie_date_montant(app_test, db_test):
    _semis(db_test)
    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT INTO depenses(id_depense,id_societe,id_bien,date_depense,categorie,"
                     "libelle,fournisseur,montant) VALUES ('D-1','S1','B1','2026-08-01',"
                     "'Charges de copropriété','Appel T3','Syndic Fictif',50000)")
    soup = _soup(app_test, "/rapprochement/appel_fonds_syndic/D-1")
    carte = soup.select_one('[data-testid="carte-operation"]').get_text(" ", strip=True)
    assert "Syndic Fictif" in carte and "Charges de copropriété" in carte
    assert "01/08/2026" in carte and "500,00" in carte

    assert _candidates(soup) == ["R-DEBIT"]

def test_ecran_lisible_un_seul_retour_et_vocabulaire_francais(ecran):
    client, _ = ecran
    reponse = client.get(URL_LOYER + "?nav_retour=jeton")
    html = reponse.get_data(as_text=True)
    assert "Retour comptabilite" not in html
    assert "Retour au parcours" not in html
    for ancien in ("A — ", "B — ", "C — ", "Identifiant du flux", "Montant (centimes)", "Type d'origine"):
        assert ancien not in html
    soup = BeautifulSoup(html, "html.parser")
    avance = soup.select_one("#formRapprochementManuel").find_parent("details")
    assert "Autre pièce (saisie avancée)" in avance.select_one("summary").get_text()
    assert avance.select_one("#formRapprochementManuel") is not None
    options = {o["value"]: o.get_text(strip=True) for o in avance.select("select[name=type_flux] option")}
    assert options["releve_bancaire"] == "Ligne du relevé bancaire"
    assert options["depense"] == "Dépense" and options["flux_financier"] == "Loyer"

    assert avance.select_one("input[name=montant_euros]") is not None
    assert avance.select_one("input[name=montant_centimes]") is None

def test_candidates_dans_l_ordre_societe_libre_sens_fenetre(ecran):
    client, _ = ecran
    soup = _soup(client)

    assert _candidates(soup) == ["R-A", "R-B"]
    lignes = {tr["data-ligne"]: tr.get_text(" ", strip=True)
              for tr in soup.select('[data-testid="lignes-candidates"] tr[data-ligne]')}
    assert "04/08/2026" in lignes["R-A"] and "Montant exact" in lignes["R-A"]
    assert "499,00" in lignes["R-B"] and "1,00" in lignes["R-B"] and "de moins" in lignes["R-B"]

def test_candidate_sans_saisie_le_bouton_lier_porte_tout(ecran):
    client, _ = ecran
    soup = _soup(client)
    form = soup.select_one('tr[data-ligne="R-A"] form')
    assert form["action"].endswith("/rapprochement/flux_loyer_attendu/F-S1-08/creer")
    champs = _champs(form)
    assert champs["type_flux"] == "releve_bancaire" and champs["id_flux"] == "R-A"
    assert champs["montant_centimes"] == "50000" and champs["csrf_token"]
    assert [i for i in form.select("input") if i.get("type") not in ("hidden",)] == []
    assert form.select_one("button").get_text(strip=True) == "Lier"

def test_fenetre_60_jours_borne_incluse_tri_montant_puis_date(app_test, db_test):

    _semis(db_test, lignes_s1=[
        ("W-60", "C1", "2026-09-30", 50000, "", ""),
        ("W-61", "C1", "2026-10-01", 50000, "", ""),
        ("W-M60", "C1", "2026-06-02", 50000, "", ""),
        ("W-M61", "C1", "2026-06-01", 50000, "", ""),
        ("W-J1", "C1", "2026-08-02", 50000, "", ""),
        ("W-PROCHE-MONTANT", "C1", "2026-09-29", 50010, "", ""),
        ("W-SURPLUS", "C1", "2026-08-01", 49000, "", ""),
    ])
    soup = _soup(app_test)

    assert _candidates(soup) == ["W-J1", "W-60", "W-M60", "W-PROCHE-MONTANT", "W-SURPLUS"]

def test_dix_candidates_au_plus(app_test, db_test):
    _semis(db_test, lignes_s1=[(f"N-{n:02d}", "C1", "2026-08-03", 50000, "", "") for n in range(12)])
    assert _candidates(_soup(app_test)) == [f"N-{n:02d}" for n in range(10)]

def test_aucune_candidate_phrase_courte_et_lien_vers_l_import(app_test, db_test):
    _semis(db_test, lignes_s1=[])
    zone = _soup(app_test).select_one('[data-testid="lignes-candidates"]')
    assert "Aucune ligne de relevé bancaire libre" in zone.get_text()
    lien = zone.select_one("a")
    assert lien.get_text(strip=True) == "Importer le relevé bancaire"
    assert lien["href"].startswith("/rapprochement") and "id_societe=S1" in lien["href"]
    assert zone.select_one("form") is None

def test_lier_cree_le_rapprochement_retire_la_ligne_et_refuse_le_rejeu(ecran):
    client, db = ecran
    form = _soup(client).select_one('tr[data-ligne="R-A"] form')
    donnees = _champs(form)
    avant = _nb_rapprochements(db)

    reussi = client.post(form["action"], data=donnees)
    assert reussi.status_code == 302
    assert _nb_rapprochements(db) == avant + 1
    with sqlite3.connect(db) as conn:
        ligne = conn.execute("SELECT type_origine,id_origine,type_flux,id_flux,montant_centimes,"
                             "statut FROM rapprochements WHERE id_flux='R-A'").fetchone()
    assert ligne == ("flux_loyer_attendu", "F-S1-08", "releve_bancaire", "R-A", 50000,
                     "rapprochement_propose")
    assert _candidates(_soup(client)) == ["R-B"]

    rejoue = client.post(form["action"], data=donnees, follow_redirects=True)
    assert "Un rapprochement existe déjà" in rejoue.get_data(as_text=True)
    assert _nb_rapprochements(db) == avant + 1

def test_lier_une_ligne_deja_prise_par_une_autre_operation_est_refuse(ecran):
    """Documentation retirée de la version publique."""
    client, db = ecran
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO flux_financiers(id_transaction,id_locataire,mois_facturation,"
                     "loyer_hc_appele,charges_appelees,total_appele,total_encaisse_reel,"
                     "statut_paiement,solde_comptable) VALUES ('F-S1-09','L1','2026-09',45000,5000,"
                     "50000,0,'Impayé',50000)")
    form = _soup(client).select_one('tr[data-ligne="R-A"] form')
    assert client.post(form["action"], data=_champs(form)).status_code == 302
    assert _nb_rapprochements(db) == 2

    autre = client.post("/rapprochement/flux_loyer_attendu/F-S1-09/creer", data=_champs(form),
                        follow_redirects=True)
    assert "déjà rapprochée" in autre.get_data(as_text=True)
    assert _nb_rapprochements(db) == 2
    assert _nb_rapprochements(db, "F-S1-09") == 0

def test_lier_une_ligne_au_statut_rapproche_est_refuse(ecran):
    client, db = ecran
    form = _soup(client).select_one('tr[data-ligne="R-A"] form')
    donnees = _champs(form)
    donnees["id_flux"] = "R-STATUT"
    avant = _nb_rapprochements(db)
    reponse = client.post(form["action"], data=donnees, follow_redirects=True)
    assert "déjà rapprochée" in reponse.get_data(as_text=True)
    assert _nb_rapprochements(db) == avant

@pytest.mark.parametrize("saisie, centimes", [
    ("19,99", 1999),
    ("0,29", 29),
    ("1.15", 115),
    ("1 234,50", 123450),
    ("500", 50000),
    ("500,5 €", 50050),
])
def test_saisie_en_euros_convertie_au_centime(ecran, saisie, centimes):
    client, db = ecran
    form = _soup(client).select_one("#formRapprochementManuel")
    donnees = _champs(form)
    donnees.update(type_flux="releve_bancaire", id_flux="R-A", montant_euros=saisie)
    assert client.post(form["action"], data=donnees).status_code == 302
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT montant_centimes FROM rapprochements WHERE id_flux='R-A' "
                            "AND id_origine='F-S1-08'").fetchone() == (centimes,)

@pytest.mark.parametrize("saisie", ["12,345", "-5", "abc", "1,2,3"])
def test_saisie_en_euros_invalide_refusee_sans_ecriture(ecran, saisie):
    client, db = ecran
    form = _soup(client).select_one("#formRapprochementManuel")
    donnees = _champs(form)
    donnees.update(type_flux="releve_bancaire", id_flux="R-A", montant_euros=saisie)
    avant = _nb_rapprochements(db)
    reponse = client.post(form["action"], data=donnees, follow_redirects=True)
    attendu = "Montant ou score invalide" if saisie == "-5" else "Montant illisible : "

    alertes = BeautifulSoup(reponse.get_data(as_text=True), "html.parser").select("div.alert[role=alert]")
    assert any(attendu in a.get_text() for a in alertes)
    assert _nb_rapprochements(db) == avant
