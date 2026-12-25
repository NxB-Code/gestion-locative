"""Documentation retirée de la version publique."""
import re
import sqlite3

import pytest

from helpers import montant_fr
from tests.test_doc1_s2b_bilan_sortie import (  # noqa: F401  (fixtures et assistants du fichier voisin)
    DEDUCTION, DEPOT, LOC, MOTIF, _bilan_pdf, _ligne_en_base, _poster_depot, _texte, moteur_pdf, sortie,
)

def _m(centimes):
    """Documentation retirée de la version publique."""
    return montant_fr(centimes).replace("\xa0", " ")

LIGNE_ECRAN = re.compile(r'<tr[^>]*data-testid="bilan-ligne-deduction"[^>]*>(.*?)</tr>', re.S)
LIEN_CORRIGER = re.compile(r'<a\b[^>]*data-testid="bilan-lien-(?:depot|ecran-sortie)"[^>]*>', re.S)

def _inserer(db, deductions=0, motif="", montant_restitue=None, **retenues):
    """Documentation retirée de la version publique."""
    colonnes = ["id_restitution", "id_locataire", "date_restitution", "depot_initial", "montant_restitue",
                "montant_dg", "deductions", "motif_deductions", "statut"]
    valeurs = ["r_d1s2b_ronde", LOC, "2026-04-20", DEPOT,
               DEPOT - sum(retenues.values()) if montant_restitue is None else montant_restitue,
               DEPOT, deductions, motif, "Restitué"]
    for nom, montant in retenues.items():
        colonnes.append(nom)
        valeurs.append(montant)
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO restitutions_dg (" + ",".join(colonnes) + ") VALUES ("
                 + ",".join("?" for _ in colonnes) + ")", valeurs)
    conn.commit()
    conn.close()

def _ecran(client):
    r = client.get(f"/locataires/{LOC}/sortie/bilan")
    assert r.status_code == 200, r.status_code
    return r.get_data(as_text=True)

def _lien_corriger(html):
    balise = LIEN_CORRIGER.search(html)
    assert balise, "lien pour détailler la déduction absent"
    href = re.search(r'href="([^"]+)"', balise.group(0))
    assert href
    return href.group(1)

def _dire(db, motif=None):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    conn.execute("UPDATE restitutions_dg SET provision_dite = 10000, motif_deductions = COALESCE(?, motif_deductions)"
                 " WHERE id_restitution = 'r_d1s2b_ronde'", (motif,))
    conn.commit()
    conn.close()

def test_sortie_ventilee_sans_deduction_globale_loyers_et_nettoyage(sortie, app_test, moteur_pdf):
    """Documentation retirée de la version publique."""
    _inserer(sortie, deductions=0, retenue_loyers=10000, retenue_nettoyage=5000)
    _dire(sortie, 'Provision sur charges, en attendant les comptes de la copropriété')
    page = _bilan_pdf(app_test, moteur_pdf)
    assert "Montant DG initial 800,00 €" in page
    assert "Provision sur charges, en attendant les comptes de la copropriété - 100,00 €" in page
    assert "Retenue nettoyage - 50,00 €" in page
    assert "Montant à restituer 650,00 €" in page
    assert "Déductions" not in page
    assert "Bilan à vérifier" not in page

def test_sortie_ventilee_sans_deduction_globale_degradations_et_autres(sortie, app_test, moteur_pdf):
    _inserer(sortie, deductions=0, retenue_degradations=4000, retenue_autres=2500)
    page = _bilan_pdf(app_test, moteur_pdf)
    assert "Montant DG initial 800,00 €" in page
    assert "Retenue dégradations - 40,00 €" in page
    assert "Retenue autres - 25,00 €" in page
    assert "Montant à restituer 735,00 €" in page
    assert "Déductions" not in page
    assert "Bilan à vérifier" not in page

def test_deduction_egale_a_la_somme_des_quatre_retenues_ni_ligne_ni_diagnostic(sortie, app_test, moteur_pdf):
    """Documentation retirée de la version publique."""
    _inserer(sortie, deductions=21500, motif=MOTIF, retenue_loyers=10000, retenue_degradations=4000,
             retenue_nettoyage=5000, retenue_autres=2500)
    _dire(sortie)
    page = _bilan_pdf(app_test, moteur_pdf)
    assert "Provision sur charges, en attendant les comptes de la copropriété - 100,00 €" in page and "Retenue autres - 25,00 €" in page
    assert "Montant à restituer 585,00 €" in page
    assert "Déductions" not in page
    assert "Bilan à vérifier" not in page

def test_ecran_deduction_saisie_au_depot_ligne_entre_le_depot_et_le_montant_a_restituer(sortie, app_test):
    _poster_depot(app_test)
    html = _ecran(app_test)
    ligne = LIGNE_ECRAN.search(html)
    assert ligne, "ligne de déduction absente de l'écran"
    texte = _texte(html)
    assert f"Déductions ({MOTIF}) - 150,00 €" in texte
    assert "Montant à restituer 650,00 €" in texte
    assert texte.index("Montant DG initial") < texte.index("Déductions (") < texte.index("Montant à restituer")
    assert 'data-centimes="15000"' in ligne.group(0)

@pytest.mark.parametrize("deduction", [DEDUCTION, 23750])
def test_ecran_montant_de_la_ligne_egal_au_pdf_et_a_la_base(sortie, app_test, moteur_pdf, deduction):
    _poster_depot(app_test, deduction=deduction)
    en_base = _ligne_en_base(sortie)[0][0]
    assert en_base == deduction
    html = _ecran(app_test)
    ligne = LIGNE_ECRAN.search(html)
    assert ligne
    assert int(re.search(r'data-centimes="(-?\d+)"', ligne.group(0)).group(1)) == en_base
    assert f"Déductions ({MOTIF}) - {_m(en_base)}" in _texte(html)
    assert f"Déductions ({MOTIF}) - {_m(en_base)}" in _bilan_pdf(app_test, moteur_pdf)

def test_ecran_deduction_a_zero_pas_de_ligne(sortie, app_test):
    _poster_depot(app_test, deduction=0, motif="")
    html = _ecran(app_test)
    texte = _texte(html)
    assert "Montant DG initial" in texte and "Montant à restituer" in texte
    assert not LIGNE_ECRAN.search(html)
    assert "Déductions" not in texte

def test_ecran_deduction_deja_ventilee_pas_de_ligne(sortie, app_test):
    _inserer(sortie, deductions=DEDUCTION, motif=MOTIF, retenue_degradations=DEDUCTION)
    html = _ecran(app_test)
    texte = _texte(html)
    assert "Dégradations - 150,00 €" in texte
    assert not LIGNE_ECRAN.search(html)
    assert "Déductions" not in texte

def test_ligne_de_deduction_lue_en_base_pas_recalculee_depuis_le_montant_restitue(sortie, app_test, moteur_pdf):
    """Documentation retirée de la version publique."""
    _inserer(sortie, deductions=DEDUCTION, motif=MOTIF, montant_restitue=62000)
    assert _ligne_en_base(sortie) == [(DEDUCTION, MOTIF, 62000)]
    html = _ecran(app_test)
    texte = _texte(html)
    assert f"Déductions ({MOTIF}) - 150,00 €" in texte and "Montant à restituer 620,00 €" in texte
    assert 'data-centimes="15000"' in LIGNE_ECRAN.search(html).group(0)
    page = _bilan_pdf(app_test, moteur_pdf)
    assert f"Déductions ({MOTIF}) - 150,00 €" in page and "Montant à restituer 620,00 €" in page

@pytest.mark.parametrize("deduction", [DEDUCTION, 23750])
def test_a_verifier_nomme_la_deduction_lue_en_base_et_renvoie_a_la_page_du_depot(
        sortie, app_test, moteur_pdf, deduction):
    """Documentation retirée de la version publique."""
    _poster_depot(app_test, deduction=deduction, statut="En cours")
    en_base = _ligne_en_base(sortie)[0][0]
    attendu = (f"Bilan à vérifier : la déduction de {_m(en_base)} n'est pas détaillée. "
               "Détaillez-la sur la page du dépôt de garantie.")
    html = _ecran(app_test)
    assert attendu in _texte(html)
    href = _lien_corriger(html)
    assert href == f"/dg/{LOC}"
    assert app_test.get(href).status_code == 200

    page = _bilan_pdf(app_test, moteur_pdf)
    assert attendu in page
    assert f"/locataires/{LOC}/sortie" not in moteur_pdf[-1] and f"/dg/{LOC}" not in moteur_pdf[-1]

@pytest.mark.parametrize("statut, synthese", [("En cours", "Le bailleur doit au locataire 800,00 €"),
                                              ("Restitué", "Compte soldé — aucun montant restant dû")])
def test_pas_de_lien_quand_le_bilan_est_calculable(sortie, app_test, statut, synthese):
    _poster_depot(app_test, deduction=0, motif="", statut=statut)
    html = _ecran(app_test)
    texte = _texte(html)
    assert synthese in texte
    assert not LIEN_CORRIGER.search(html)
    assert "Bilan à vérifier" not in texte

def test_detailler_la_deduction_sur_l_ecran_de_sortie_leve_a_verifier_et_rend_le_solde(
        sortie, app_test, moteur_pdf, monkeypatch):
    """Documentation retirée de la version publique."""
    from db.operations import calculer_solde_tout_compte
    monkeypatch.setattr("db.loyers.calculer_charges_reelles", lambda *_a, **_k: {"ecart": 0})
    _poster_depot(app_test, statut="En cours")
    avant = calculer_solde_tout_compte(LOC, "2026-03-31")["synthese"]
    assert avant["sens"] == "a_verifier" and avant["solde_final"] is None
    ecran = _ecran(app_test)
    assert "Bilan à vérifier" in _texte(ecran)

    reponse = app_test.post(f"/locataires/{LOC}/sortie", data={
        "date_sortie": "2026-03-31", "dg_montant": "800.00", "dg_loyers": "0", "dg_degradations": "150.00",
        "dg_nettoyage": "0", "dg_autres": "0", "statut_dg": "En cours", "remise_cles": "2026-03-31",
        "notes_edl": "RAS", "exception_edl_sortie": "on", "exception_edl_note": "EDL papier signé.",
        "jeton_restitution": "jeton-sortie-d1s2b",
    })
    assert reponse.status_code in (302, 303), reponse.status_code
    conn = sqlite3.connect(sortie)
    derniere = conn.execute("SELECT deductions, retenue_degradations, montant_restitue FROM restitutions_dg "
                            "WHERE id_locataire = ? ORDER BY rowid DESC LIMIT 1", (LOC,)).fetchone()
    conn.close()
    assert derniere == (0, 15000, 65000)

    apres = calculer_solde_tout_compte(LOC, "2026-03-31")["synthese"]
    assert apres["diagnostic"] is None and apres["sens"] == "bailleur_doit" and apres["solde_final"] == 65000
    ecran = _ecran(app_test)
    texte = _texte(ecran)
    assert "Synthèse — Solde de tout compte" in texte
    assert "Le bailleur doit au locataire 650,00 €" in texte
    assert "Bilan à vérifier" not in texte and not LIEN_CORRIGER.search(ecran)
    page = _bilan_pdf(app_test, moteur_pdf)
    assert "Le bailleur doit au locataire 650,00 €" in page and "Retenue dégradations - 150,00 €" in page
    assert "Bilan à vérifier" not in page and "Déductions" not in page

def test_motif_sans_espaces_autour_sur_ecran_et_pdf(sortie, app_test, moteur_pdf):
    _inserer(sortie, deductions=DEDUCTION, motif="   Remise en état   ", montant_restitue=DEPOT - DEDUCTION)
    attendu = "Déductions (Remise en état) - 150,00 €"
    assert attendu in _texte(_ecran(app_test))
    assert attendu in _bilan_pdf(app_test, moteur_pdf)

def test_motif_echappe_sur_ecran_et_pdf(sortie, app_test, moteur_pdf):
    motif = "Cuisine <b>& joints"
    _inserer(sortie, deductions=DEDUCTION, motif=motif, montant_restitue=DEPOT - DEDUCTION)
    ecran = _ecran(app_test)
    page = _bilan_pdf(app_test, moteur_pdf)
    for brut, texte in ((ecran, _texte(ecran)), (moteur_pdf[-1], page)):
        assert f"Déductions ({motif}) - 150,00 €" in texte
        assert "<b>& joints" not in brut and "&lt;b&gt;" in brut
