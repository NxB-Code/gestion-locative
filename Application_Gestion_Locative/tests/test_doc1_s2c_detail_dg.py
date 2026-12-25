"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3
from html.parser import HTMLParser

import pytest

from helpers import montant_fr
from tests.test_doc1_s2b_bilan_sortie import (  # noqa: F401  (fixtures et assistants du fichier voisin)
    DEPOT, LOC, _poster_depot, _texte, sortie,
)

CHAMPS = ("retenue_loyers", "retenue_degradations", "retenue_nettoyage", "retenue_autres")

def _m(centimes):
    return montant_fr(centimes).replace("\xa0", " ")

class _Formulaire(HTMLParser):
    """Documentation retirée de la version publique."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.dans = False
        self.valeurs = {}
        self._select = None
        self._options = []
        self._textarea = None
        self._tampon = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form" and a.get("id") == "formRestitutionDG":
            self.dans = True
            return
        if not self.dans:
            return
        if tag == "input":
            nom, genre = a.get("name"), (a.get("type") or "text").lower()
            if not nom or genre in ("submit", "button"):
                return
            if genre in ("checkbox", "radio"):
                if "checked" in a:
                    self.valeurs[nom] = a.get("value") or "on"
                return
            self.valeurs[nom] = a.get("value") or ""
        elif tag == "select":
            self._select, self._options = a.get("name"), []
        elif tag == "option" and self._select:
            self._options.append((a.get("value"), "selected" in a))
        elif tag == "textarea":
            self._textarea, self._tampon = a.get("name"), []

    def handle_endtag(self, tag):
        if tag == "form":
            self.dans = False
        elif tag == "select" and self._select:
            choisie = next((v for v, sel in self._options if sel), self._options[0][0] if self._options else "")
            self.valeurs[self._select] = choisie or ""
            self._select = None
        elif tag == "textarea" and self._textarea:
            texte = "".join(self._tampon)
            self.valeurs[self._textarea] = texte[1:] if texte.startswith("\n") else texte
            self._textarea = None

    def handle_data(self, data):
        if self._textarea:
            self._tampon.append(data)

def _formulaire(client):
    r = client.get(f"/dg/{LOC}")
    assert r.status_code == 200, r.status_code
    p = _Formulaire()
    p.feed(r.get_data(as_text=True))
    assert "jeton_restitution" in p.valeurs and "montant_dg" in p.valeurs
    return p.valeurs

def _poster(client, **surcharges):
    """Documentation retirée de la version publique."""
    donnees = _formulaire(client)
    donnees.update(surcharges)
    return client.post(f"/dg/{LOC}", data=donnees)

def _lignes(db):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM restitutions_dg WHERE id_locataire = ? ORDER BY rowid", (LOC,))]
    finally:
        conn.close()

def _ecran_bilan(client):
    r = client.get(f"/locataires/{LOC}/sortie/bilan")
    assert r.status_code == 200, r.status_code
    return _texte(r.get_data(as_text=True))

def _solde(monkeypatch):
    from db.operations import calculer_solde_tout_compte
    monkeypatch.setattr("db.loyers.calculer_charges_reelles", lambda *_a, **_k: {"ecart": 0})
    return calculer_solde_tout_compte(LOC, "2026-03-31")["synthese"]

def _complet(monkeypatch):
    from db.operations import calculer_solde_tout_compte
    monkeypatch.setattr("db.loyers.calculer_charges_reelles", lambda *_a, **_k: {"ecart": 0})
    return calculer_solde_tout_compte(LOC, "2026-03-31")

def _a_verifier(centimes):
    """Documentation retirée de la version publique."""
    return (f"Bilan à vérifier : la déduction de {_m(centimes)} n'est pas détaillée. "
            "Détaillez-la sur la page du dépôt de garantie.")

def test_ancienne_ligne_sans_detail_reste_a_verifier_sans_rien_toucher(sortie, app_test):
    _poster_depot(app_test, deduction=30000, motif="")
    avant = _lignes(sortie)
    assert len(avant) == 1 and avant[0]["deductions"] == 30000 and avant[0]["retenue_loyers"] == 0
    formulaire = _formulaire(app_test)
    assert [formulaire[c] for c in CHAMPS] == ["", "", "", ""]
    assert formulaire["deductions"] == "300.00"

    reponse = app_test.post(f"/dg/{LOC}", data=formulaire)
    assert reponse.status_code in (302, 303), reponse.status_code
    apres = _lignes(sortie)
    assert len(apres) == 2
    assert apres[-1]["deductions"] == 30000
    assert [apres[-1][c] for c in CHAMPS] == [0, 0, 0, 0]
    assert apres[-1]["montant_restitue"] == avant[0]["montant_restitue"] == DEPOT - 30000
    assert _a_verifier(30000) in _ecran_bilan(app_test)

@pytest.mark.parametrize("statut, solde, dit", [("En cours", 50000, "Le bailleur doit au locataire 500,00 €"),
                                                ("Restitué", 0, "Compte soldé — aucun montant restant dû")])
def test_detail_saisi_sur_la_meme_fiche_leve_a_verifier(sortie, app_test, monkeypatch, statut, solde, dit):

    semis = app_test.post("/flux/ajouter", data={
        "id_transaction": "flux_d1s2c_fevrier", "id_locataire": LOC, "mois_facturation": "2026-02",
        "loyer_hc_appele": "100", "charges_appelees": "0", "total_encaisse_reel": "0"})
    assert semis.status_code in (302, 303), semis.status_code
    avant_depot = _complet(monkeypatch)
    assert avant_depot["bilan_flux"]["solde"] == -10000 and avant_depot["bilan_flux"]["total_du"] == 10000
    _poster_depot(app_test, deduction=30000, motif="", statut=statut)
    reponse = _poster(app_test, retenue_loyers="100", retenue_degradations="200")
    assert reponse.status_code in (302, 303), reponse.status_code
    derniere = _lignes(sortie)[-1]
    assert derniere["deductions"] == 30000
    assert [derniere[c] for c in CHAMPS] == [10000, 20000, 0, 0]
    assert derniere["montant_restitue"] == 50000
    assert "Bilan à vérifier" not in _ecran_bilan(app_test)
    synthese = _solde(monkeypatch)
    assert synthese["diagnostic"] is None and synthese["solde_final"] == solde
    assert dit in _ecran_bilan(app_test)

def test_detail_partiel_un_seul_champ_rempli(sortie, app_test):
    reponse = _poster(app_test, montant_dg="800.00", deductions="0", retenue_loyers="",
                      retenue_degradations="75", retenue_nettoyage="", retenue_autres="",
                      date_remise_cles="2026-03-31", statut="En cours")
    assert reponse.status_code in (302, 303), reponse.status_code
    ligne = _lignes(sortie)[-1]
    assert ligne["deductions"] == 7500 and [ligne[c] for c in CHAMPS] == [0, 7500, 0, 0]
    assert ligne["montant_restitue"] == DEPOT - 7500

def test_la_somme_l_emporte_sur_le_total_poste(sortie, app_test):
    reponse = _poster(app_test, montant_dg="800.00", deductions="999", retenue_loyers="100",
                      retenue_degradations="", retenue_nettoyage="25,50", retenue_autres="",
                      date_remise_cles="2026-03-31", statut="En cours")
    assert reponse.status_code in (302, 303), reponse.status_code
    ligne = _lignes(sortie)[-1]
    assert ligne["deductions"] == 12550 and [ligne[c] for c in CHAMPS] == [10000, 0, 2550, 0]
    assert ligne["montant_restitue"] == DEPOT - 12550

def test_arrondi_dix_et_vingt_centimes_font_trente_centimes(sortie, app_test):
    reponse = _poster(app_test, montant_dg="800.00", deductions="0", retenue_loyers="0,1",
                      retenue_degradations="0,2", retenue_nettoyage="", retenue_autres="",
                      date_remise_cles="2026-03-31", statut="En cours")
    assert reponse.status_code in (302, 303), reponse.status_code
    ligne = _lignes(sortie)[-1]
    assert ligne["deductions"] == 30 and [ligne[c] for c in CHAMPS] == [10, 20, 0, 0]
    assert ligne["montant_restitue"] == DEPOT - 30

def test_apres_une_sortie_detaillee_dg_ne_change_rien(sortie, app_test, monkeypatch):
    monkeypatch.setattr("db.loyers.calculer_charges_reelles", lambda *_a, **_k: {"ecart": 0})
    sortie_ok = app_test.post(f"/locataires/{LOC}/sortie", data={
        "date_sortie": "2026-03-31", "dg_montant": "800.00", "dg_loyers": "100", "dg_degradations": "150",
        "dg_nettoyage": "50", "dg_autres": "25", "statut_dg": "Restitué", "remise_cles": "2026-03-31",
        "date_restitution": "2026-04-20", "notes_edl": "RAS", "motif_sortie": "Fin de bail",
        "exception_edl_sortie": "on", "exception_edl_note": "EDL papier signé.",
        "jeton_restitution": "jeton-sortie-s2c",
    })
    assert sortie_ok.status_code in (302, 303), sortie_ok.status_code
    sortie_ligne = _lignes(sortie)[-1]
    assert [sortie_ligne[c] for c in CHAMPS] == [10000, 15000, 5000, 2500]
    assert sortie_ligne["statut"] == "Restitué" and "Motif de sortie : Fin de bail" in sortie_ligne["notes"]
    solde_avant = _solde(monkeypatch)
    assert solde_avant["diagnostic"] is None

    formulaire = _formulaire(app_test)
    assert [formulaire[c] for c in CHAMPS] == ["100.00", "150.00", "50.00", "25.00"]
    reponse = app_test.post(f"/dg/{LOC}", data=formulaire)
    assert reponse.status_code in (302, 303), reponse.status_code
    lignes = _lignes(sortie)
    assert len(lignes) == 2
    relue = lignes[-1]
    for colonne in CHAMPS + ("statut", "date_remise_cles", "notes", "date_restitution",
                             "presence_degradations", "montant_restitue", "montant_dg"):
        assert relue[colonne] == sortie_ligne[colonne], colonne
    assert relue["deductions"] == 32500
    assert "Bilan à vérifier" not in _ecran_bilan(app_test)
    assert _solde(monkeypatch)["solde_final"] == solde_avant["solde_final"]

MSG = ("Le montant des retenues n'a pas pu être lu : « {saisie} ». Rien n'a été enregistré. "
       "Écrivez un montant en euros, par exemple 150 ou 150,25.")

def test_detail_illisible_refuse_avant_toute_ecriture(sortie, app_test):
    _poster_depot(app_test, deduction=30000, motif="")
    avant = _lignes(sortie)
    reponse = _poster(app_test, retenue_nettoyage="abc")
    assert reponse.status_code == 200
    html = reponse.get_data(as_text=True)
    assert MSG.format(saisie="abc") in _texte(html)
    assert 'value="abc"' in html
    assert _lignes(sortie) == avant

MSG_ILLISIBLE_ABC = MSG.format(saisie="abc")

def test_deux_details_illisibles_deux_messages_dans_l_ordre(sortie, app_test):
    reponse = _poster(app_test, montant_dg="800.00", retenue_loyers="x1", retenue_degradations="",
                      retenue_nettoyage="", retenue_autres="y2", date_remise_cles="2026-03-31")
    assert reponse.status_code == 200
    texte = _texte(reponse.get_data(as_text=True))
    premier, second = MSG.format(saisie="x1"), MSG.format(saisie="y2")
    assert premier in texte and second in texte
    assert texte.index(premier) < texte.index(second)
    assert _lignes(sortie) == []

def _retenues_calculees(**montants):
    base = dict(dg_initial=DEPOT, retenue_loyers=0, retenue_degradations=0, retenue_nettoyage=0,
                retenue_autres=0, montant_restitue=DEPOT, avertissement_edl=None, degradations_detail=[],
                nb_degradations_nouvelles=0, source="stc")
    base.update(montants)
    base["total_retenues"] = sum(base[c] for c in CHAMPS)
    base["montant_restitue"] = DEPOT - base["total_retenues"]
    return base

def test_sans_ligne_les_champs_de_detail_restent_vides_et_le_total_calcule_est_dans_le_total(
        sortie, app_test, monkeypatch):
    calcul = _retenues_calculees(retenue_loyers=12000, retenue_degradations=5000)
    monkeypatch.setattr("routes.locatif.dg.get_retenues_dg_auto", lambda _id: calcul)
    assert _lignes(sortie) == []
    formulaire = _formulaire(app_test)
    assert [formulaire[c] for c in CHAMPS] == ["", "", "", ""]
    assert formulaire["deductions"] == "170.00" and formulaire["montant_dg"] == "800.00"
    assert formulaire["date_remise_cles"] == "" and formulaire["notes"] == ""

    formulaire["deductions"] = "90"
    formulaire["date_remise_cles"] = "2026-03-31"
    reponse = app_test.post(f"/dg/{LOC}", data=formulaire)
    assert reponse.status_code in (302, 303), reponse.status_code
    ligne = _lignes(sortie)[-1]
    assert ligne["deductions"] == 9000 and [ligne[c] for c in CHAMPS] == [0, 0, 0, 0]
    assert ligne["montant_restitue"] == DEPOT - 9000

def test_sans_ligne_un_detail_calcule_a_zero_laisse_les_champs_vides(sortie, app_test, monkeypatch):
    calcul = _retenues_calculees()
    monkeypatch.setattr("routes.locatif.dg.get_retenues_dg_auto", lambda _id: calcul)
    assert _lignes(sortie) == []
    formulaire = _formulaire(app_test)
    assert [formulaire[c] for c in CHAMPS] == ["", "", "", ""]
    assert formulaire["deductions"] == "0.00"

    formulaire["date_remise_cles"] = "2026-03-31"
    reponse = app_test.post(f"/dg/{LOC}", data=formulaire)
    assert reponse.status_code in (302, 303), reponse.status_code
    ligne = _lignes(sortie)[-1]
    assert ligne["deductions"] == 0 and [ligne[c] for c in CHAMPS] == [0, 0, 0, 0]

def test_ligne_mixte_reste_sur_l_ancien_chemin_total_inchange(sortie, app_test):
    """Documentation retirée de la version publique."""
    _poster_depot(app_test, deduction=30000, motif="")
    conn = sqlite3.connect(sortie)
    try:
        conn.execute("UPDATE restitutions_dg SET retenue_loyers = 10000, retenue_degradations = 5000 "
                     "WHERE id_locataire = ?", (LOC,))
        conn.commit()
    finally:
        conn.close()
    avant = _lignes(sortie)
    assert len(avant) == 1 and avant[0]["deductions"] == 30000
    assert [avant[0][c] for c in CHAMPS] == [10000, 5000, 0, 0]

    formulaire = _formulaire(app_test)
    assert [formulaire[c] for c in CHAMPS] == ["", "", "", ""]
    assert formulaire["deductions"] == "300.00"

    reponse = app_test.post(f"/dg/{LOC}", data=formulaire)
    assert reponse.status_code in (302, 303), reponse.status_code
    apres = _lignes(sortie)
    assert len(apres) == 2
    assert apres[-1]["deductions"] == 30000
    assert [apres[-1][c] for c in CHAMPS] == [0, 0, 0, 0]
    assert apres[-1]["montant_restitue"] == avant[0]["montant_restitue"]
    assert _a_verifier(30000) in _ecran_bilan(app_test)

def _semer_texte(db, colonne, texte):
    conn = sqlite3.connect(db)
    try:
        conn.execute(f"UPDATE restitutions_dg SET {colonne} = ? WHERE id_locataire = ?", (texte, LOC))
        conn.commit()
    finally:
        conn.close()

def test_total_enregistre_illisible_gardes_ancien_chemin_refus_a_l_envoi_et_bilan_sans_plantage(sortie, app_test):
    _poster_depot(app_test, deduction=30000, motif="")
    _semer_texte(sortie, "deductions", "abc")
    avant = _lignes(sortie)
    assert len(avant) == 1 and avant[0]["deductions"] == "abc"
    formulaire = _formulaire(app_test)
    assert [formulaire[c] for c in CHAMPS] == ["", "", "", ""]
    assert formulaire["deductions"] == "abc"

    reponse = app_test.post(f"/dg/{LOC}", data=formulaire)
    assert reponse.status_code == 200
    assert MSG_ILLISIBLE_ABC in _texte(reponse.get_data(as_text=True))
    assert _lignes(sortie) == avant

    bilan = app_test.get(f"/locataires/{LOC}/sortie/bilan")
    assert bilan.status_code == 200
    texte = _texte(bilan.get_data(as_text=True))
    assert "gardés de plus que ce qui est dû" not in texte and "La retenue dépasse de" not in texte

def test_retenue_loyers_enregistree_illisible_la_fiche_reste_sur_le_total_enregistre(sortie, app_test):
    _poster_depot(app_test, deduction=30000, motif="")
    _semer_texte(sortie, "retenue_loyers", "xyz")
    formulaire = _formulaire(app_test)
    assert [formulaire[c] for c in CHAMPS] == ["", "", "", ""]
    assert formulaire["deductions"] == "300.00"

def test_champ_deductions_porte_sa_valeur_initiale_pour_le_script(sortie, app_test):
    """Documentation retirée de la version publique."""
    _poster_depot(app_test, deduction=30000, motif="")
    html = app_test.get(f"/dg/{LOC}").get_data(as_text=True)
    champ = re.search(r'<input[^>]*name="deductions"[^>]*>', html, re.S)
    assert champ and 'data-total-initial="300.00"' in champ.group(0)
    script = html[html.index("function calcRestitution()"):]
    script = script[:script.index("\n}\n")]
    assert "champDed.value = champDed.dataset.totalInitial" in script

