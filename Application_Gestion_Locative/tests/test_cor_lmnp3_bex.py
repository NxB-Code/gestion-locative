"""Documentation retirée de la version publique."""
import re
import sqlite3
from datetime import date

import pytest
from bs4 import BeautifulSoup

import services.comptes_exercices as ce
from services.comptes_exercices import (
    RefusCreationExercice,
    creer_compte_provisoire,
    creer_exercice_suivant,
    exercice_creable,
    initialiser_socle_2026_entite,
)
from services.preparation_fiscale_assistee import _construire_controle_qualite_fiscale

SOC = "S_BX"
JOUR = "2026-12-15"
CHEMIN = "Finances › Comptabilité › Clôture, lien « Comptes et exercices »"

MSG_DOUBLON = "Un exercice existe déjà sur cette période : corrigez ses dates avec « Mettre à jour »."
MSG_TROU = (
    "Le nouvel exercice ne suit pas le dernier (date de clôture changée ?). Si les dates du dernier exercice sont "
    "fausses, corrigez-les avec « Mettre à jour » ; sinon, l'exercice de transition se crée avec votre comptable."
)
MSG_SOCIETE = "Société introuvable ou archivée."
MSG_CLOTURE = "Renseignez d'abord la date de clôture dans la fiche de la société."
MSG_COMPTE_PRIS = "Un compte provisoire existe déjà, inactif ou archivé : réactivez-le."

def msg_visee(annee):
    return f"L'exercice {annee} existe déjà ou n'est plus le suivant : rechargez la page."

def msg_lointain(annee):
    return f"L'exercice {annee} commence dans plus d'un an : créez-le plus tard."

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

def _societe(db, id_soc=SOC, cloture="31/12", archive=0, forme="SCI", regime="IR", regime_2026="2072-IR"):
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, regime_fiscal_2026, "
             "date_cloture_exercice, archive) VALUES (?, ?, ?, ?, ?, ?, ?)",
         (id_soc, "Société BX", forme, regime, regime_2026, cloture, archive))

def _exercice(db, id_ex, debut, fin, statut="ouvert", archive=0, soc=SOC):
    _sql(db, "INSERT INTO exercices_comptables (id_exercice, id_societe, date_debut, date_fin, libelle, statut, "
             "regime_fiscal, archive) VALUES (?, ?, ?, ?, ?, ?, '2072-IR', ?)",
         (id_ex, soc, debut, fin, "Exercice " + id_ex, statut, archive))

def _compte(db, id_compte="BANQUE-BX", actif=1, archive=0, libelle="Compte courant", banque="Banque Fictive",
            reference="REF-BX", soc=SOC):
    _sql(db, "INSERT INTO comptes_bancaires (id_compte, id_societe, libelle, banque, iban_masque, reference_interne, "
             "compte_comptable, journal, actif, archive) VALUES (?, ?, ?, ?, '', ?, '512', 'BQ', ?, ?)",
         (id_compte, soc, libelle, banque, reference, actif, archive))

def _etat(db):
    """Documentation retirée de la version publique."""
    return (_sql(db, "SELECT * FROM comptes_bancaires ORDER BY id_compte"),
            _sql(db, "SELECT * FROM exercices_comptables ORDER BY id_exercice"))

def _exercices(db, soc=SOC):
    return _sql(db, "SELECT id_exercice, date_debut, date_fin, statut, libelle, regime_fiscal FROM exercices_comptables "
                    "WHERE id_societe = ? ORDER BY date_debut", (soc,))

def _comptes(db, soc=SOC):
    return _sql(db, "SELECT id_compte, libelle, banque, reference_interne, actif, archive FROM comptes_bancaires "
                    "WHERE id_societe = ? ORDER BY id_compte", (soc,))

@pytest.fixture
def jour(monkeypatch):
    """Documentation retirée de la version publique."""
    def fixer(iso):
        monkeypatch.setattr(ce, "aujourdhui", lambda: date.fromisoformat(iso))
    fixer(JOUR)
    return fixer

@pytest.fixture
def base(db_test, jour):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _exercice(db_test, "EX-2026", "2026-01-01", "2026-12-31")
    _compte(db_test)
    return db_test

def _refus(db, appel, code, message):
    """Documentation retirée de la version publique."""
    avant = _etat(db)
    with pytest.raises(RefusCreationExercice) as exc:
        appel()
    assert (exc.value.code, exc.value.message) == (code, message)
    assert _etat(db) == avant

def test_a_aucun_exercice_le_demarrage_est_cree_avec_son_compte(db_test, jour):
    _societe(db_test)
    creable = exercice_creable(SOC)
    assert (creable["annee"], creable["debut"], creable["fin"]) == (2026, "2026-01-01", "2026-12-31")
    assert creable["refus"] is None and creable["compte_a_creer"] is True
    resultat = creer_exercice_suivant(SOC, 2026)
    assert resultat["exercice_cree"] is True and resultat["compte_cree"] is True
    assert _exercices(db_test) == [("SOCLE_2026_S_BX_EX", "2026-01-01", "2026-12-31", "a_verifier",
                                    "Exercice 2026 à vérifier - Société BX", "2072-IR")]
    assert _comptes(db_test) == [("SOCLE_2026_S_BX_512", "Compte bancaire provisoire à vérifier", "À préciser",
                                  "Provisoire à vérifier", 1, 0)]

def test_b_exercice_2024_seul_le_demarrage_2026_se_cree_sans_garde_de_trou(db_test, jour):
    _societe(db_test)
    _exercice(db_test, "EX-2024", "2024-01-01", "2024-12-31", "clos")
    creable = exercice_creable(SOC)
    assert (creable["annee"], creable["refus"]) == (2026, None)
    creer_exercice_suivant(SOC, 2026)
    assert [e[0] for e in _exercices(db_test)] == ["EX-2024", "SOCLE_2026_S_BX_EX"]

def test_c_demarrage_absent_mais_2027_present_le_demarrage_est_creable(db_test, jour):
    _societe(db_test)
    _exercice(db_test, "EX-2027", "2027-01-01", "2027-12-31")
    creable = exercice_creable(SOC)
    assert (creable["annee"], creable["refus"]) == (2026, None)
    creer_exercice_suivant(SOC, 2026)
    assert [e[0] for e in _exercices(db_test)] == ["SOCLE_2026_S_BX_EX", "EX-2027"]

def test_d_exercice_a_verifier_et_archive_comptent_selon_leur_archivage(db_test, jour):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _exercice(db_test, "EX-2026-AV", "2026-01-01", "2026-12-31", "a_verifier")
    assert exercice_creable(SOC)["annee"] == 2027
    _sql(db_test, "UPDATE exercices_comptables SET archive = 1")
    assert exercice_creable(SOC)["annee"] == 2026

def test_e_trou_entre_deux_exercices_existants_l_annee_creable_est_la_suivante_du_dernier(db_test, jour):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _exercice(db_test, "EX-2026", "2026-01-01", "2026-12-31")
    _exercice(db_test, "EX-2028", "2028-01-01", "2028-12-31")
    assert exercice_creable(SOC)["annee"] == 2029
    jour("2028-12-15")
    creer_exercice_suivant(SOC, 2029)
    assert [e[0] for e in _exercices(db_test)] == ["EX-2026", "EX-2028", "SOCLE_2029_S_BX_EX"]

def test_f_2026_au_31_12_donne_2027_du_01_01_au_31_12_sans_compte_de_plus(base):
    creable = exercice_creable(SOC)
    assert (creable["annee"], creable["debut"], creable["fin"], creable["refus"], creable["compte_a_creer"]) == (
        2027, "2027-01-01", "2027-12-31", None, False)
    resultat = creer_exercice_suivant(SOC, 2027)
    assert resultat["compte_cree"] is False
    assert _exercices(base)[-1] == ("SOCLE_2027_S_BX_EX", "2027-01-01", "2027-12-31", "a_verifier",
                                    "Exercice 2027 à vérifier - Société BX", "2072-IR")
    assert [c[0] for c in _comptes(base)] == ["BANQUE-BX"]

def test_g_cloture_au_30_06_l_exercice_va_du_01_07_au_30_06(db_test, jour):
    _societe(db_test, cloture="30/06")
    _exercice(db_test, "EX-2026", "2025-07-01", "2026-06-30")
    _compte(db_test)
    creer_exercice_suivant(SOC, 2027)
    assert [(e[1], e[2]) for e in _exercices(db_test)] == [("2025-07-01", "2026-06-30"), ("2026-07-01", "2027-06-30")]

    creer_exercice_suivant(SOC, 2028)
    assert _exercices(db_test)[-1][1:3] == ("2027-07-01", "2028-06-30")

    _refus(db_test, lambda: creer_exercice_suivant(SOC, 2029), "trop_lointain", msg_lointain(2029))

def test_h_g1_doublon_un_exercice_chevauche_la_periode(db_test, jour):
    """Documentation retirée de la version publique."""
    _societe(db_test, cloture="30/06")
    _exercice(db_test, "EX-CIVIL", "2026-01-01", "2026-12-31", "a_verifier")
    creable = exercice_creable(SOC)
    assert (creable["annee"], creable["debut"], creable["refus"]["code"]) == (2027, "2026-07-01", "doublon")
    _refus(db_test, lambda: creer_exercice_suivant(SOC, 2027), "doublon", MSG_DOUBLON)

def test_i_g2_trou_le_nouvel_exercice_ne_suit_pas_le_dernier(db_test, jour):
    _societe(db_test)
    _exercice(db_test, "EX-COURT", "2026-01-01", "2026-06-30")
    creable = exercice_creable(SOC)
    assert (creable["annee"], creable["debut"], creable["refus"]["code"]) == (2027, "2027-01-01", "trou")
    _refus(db_test, lambda: creer_exercice_suivant(SOC, 2027), "trou", MSG_TROU)

def test_j_g3_societe_archivee_ou_introuvable(db_test, jour):
    _societe(db_test, archive=1)
    for ident in (SOC, "S_INCONNUE"):
        assert exercice_creable(ident)["refus"] == {"code": "societe", "message": MSG_SOCIETE}
        _refus(db_test, lambda ident=ident: creer_exercice_suivant(ident, 2026), "societe", MSG_SOCIETE)
        _refus(db_test, lambda ident=ident: creer_compte_provisoire(ident), "societe", MSG_SOCIETE)
    with pytest.raises(ValueError):
        initialiser_socle_2026_entite(SOC)

def test_k_g5_avant_le_demarrage(base, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(ce, "_annee_creable", lambda plancher, depart, exercices: (plancher - 1, False))
    creable = exercice_creable(SOC)
    assert creable["refus"] == {
        "code": "avant_demarrage",
        "message": "L'exercice 2025 est antérieur au démarrage des données : voyez-le avec votre comptable."}
    _refus(base, lambda: creer_exercice_suivant(SOC, 2025), "avant_demarrage", creable["refus"]["message"])

def test_l_g6_annee_visee_absente_non_entiere_ou_autre(base):
    _refus(base, lambda: creer_exercice_suivant(SOC, None), "annee_visee", msg_visee(2027))
    _refus(base, lambda: creer_exercice_suivant(SOC, ""), "annee_visee", msg_visee(2027))
    _refus(base, lambda: creer_exercice_suivant(SOC, "abc"), "annee_visee", msg_visee(2027))
    _refus(base, lambda: creer_exercice_suivant(SOC, "2027.0"), "annee_visee", msg_visee(2027))
    _refus(base, lambda: creer_exercice_suivant(SOC, 2026), "annee_visee", msg_visee(2026))
    _refus(base, lambda: creer_exercice_suivant(SOC, 2028), "annee_visee", msg_visee(2028))

def test_m_g6_deux_envois_identiques_ne_creent_qu_un_exercice(base):
    creer_exercice_suivant(SOC, "2027")
    _refus(base, lambda: creer_exercice_suivant(SOC, "2027"), "annee_visee", msg_visee(2027))
    assert [e[0] for e in _exercices(base)] == ["EX-2026", "SOCLE_2027_S_BX_EX"]

def test_n_g6_identifiant_d_exercice_deja_pris_n_est_jamais_dit_cree(base):
    """Documentation retirée de la version publique."""
    _exercice(base, "SOCLE_2027_S_BX_EX", "2027-01-01", "2027-12-31", archive=1)
    _refus(base, lambda: creer_exercice_suivant(SOC, 2027), "annee_visee", msg_visee(2027))

def test_o_g7_trop_lointain_exemples_et_bornes(base, jour):
    creer_exercice_suivant(SOC, 2027)
    creable = exercice_creable(SOC)
    assert (creable["annee"], creable["refus"]) == (2028, {"code": "trop_lointain", "message": msg_lointain(2028)})
    _refus(base, lambda: creer_exercice_suivant(SOC, 2028), "trop_lointain", msg_lointain(2028))
    jour("2026-12-31")
    _refus(base, lambda: creer_exercice_suivant(SOC, 2028), "trop_lointain", msg_lointain(2028))
    jour("2027-01-01")
    creer_exercice_suivant(SOC, 2028)
    assert _exercices(base)[-1][0] == "SOCLE_2028_S_BX_EX"

def test_p_g7_le_29_fevrier_devient_le_28_fevrier(jour):
    assert ce._un_an_apres(date(2028, 2, 29)) == date(2029, 2, 28)
    assert ce._un_an_apres(date(2026, 12, 15)) == date(2027, 12, 15)

def test_q_g8_cloture_inconnue_refuse_s_il_existe_un_dernier(db_test, jour):
    _societe(db_test, cloture="")
    _exercice(db_test, "EX-2026", "2026-01-01", "2026-12-31")
    creable = exercice_creable(SOC)
    assert (creable["annee"], creable["refus"]) == (2027, {"code": "cloture_inconnue", "message": MSG_CLOTURE})
    _refus(db_test, lambda: creer_exercice_suivant(SOC, 2027), "cloture_inconnue", MSG_CLOTURE)

@pytest.mark.parametrize("regime, regime_2026, cloture", [
    ("IR", "2072-IR", ""), ("IR", "", ""), ("Micro-foncier", "", ""), ("", "2072-IR", ""),
    ("IS", "2065-IS", ""), ("LMNP", "LMNP-BIC", ""), ("", "", ""),
    ("IR", "2065-IS", ""),
    ("IR", "2072-IR", "31-12"),
], ids=["ir", "ir_historique", "micro_foncier", "ir_2026", "is", "lmnp", "regime_vide", "regimes_contradictoires",
        "ir_cloture_illisible"])
def test_r_g8_premier_exercice_sans_cloture_refuse_tous_regimes(db_test, jour, regime, regime_2026, cloture):
    """Documentation retirée de la version publique."""
    _societe(db_test, cloture=cloture, regime=regime, regime_2026=regime_2026)
    creable = exercice_creable(SOC)
    assert (creable["annee"], creable["refus"]) == (2026, {"code": "cloture_inconnue", "message": MSG_CLOTURE})
    _refus(db_test, lambda: creer_exercice_suivant(SOC, 2026), "cloture_inconnue", MSG_CLOTURE)
    assert _exercices(db_test) == [] and _comptes(db_test) == []

@pytest.mark.parametrize("forme, regime, regime_2026", [
    ("Nom propre", "LMNP", "LMNP-BIC"),
    ("Personne physique", "LMNP", "LMNP-BIC"),
    ("SCI", "IR", "2072-IR"),
], ids=["nom_propre", "personne_physique", "temoin_sci"])
def test_r_g9_personne_physique_sans_cloture_annee_civile(db_test, jour, forme, regime, regime_2026):
    """Documentation retirée de la version publique."""
    _societe(db_test, cloture="", forme=forme, regime=regime, regime_2026=regime_2026)
    creable = exercice_creable(SOC)
    if forme == "SCI":
        assert (creable["annee"], creable["refus"]) == (2026, {"code": "cloture_inconnue", "message": MSG_CLOTURE})
        _refus(db_test, lambda: creer_exercice_suivant(SOC, 2026), "cloture_inconnue", MSG_CLOTURE)
        assert _exercices(db_test) == [] and _comptes(db_test) == []
        return
    assert (creable["annee"], creable["refus"]) == (2026, None)
    assert creer_exercice_suivant(SOC, 2026)["exercice_cree"] is True
    assert [(e[1], e[2]) for e in _exercices(db_test)] == [("2026-01-01", "2026-12-31")]

@pytest.mark.parametrize("libelle, banque, reference", [
    ("Compte bancaire a verifier - Société BX", "Socle provisoire a verifier", "Socle 2026 provisoire a verifier"),
    ("Compte bancaire à vérifier - Société BX", "Socle provisoire à vérifier", "Socle 2026 provisoire à vérifier"),
    ("Compte courant", "Banque Fictive", "REF-BX"),
], ids=["ancien_sans_accent", "ancien_accentue", "compte_quelconque"])
def test_s_un_compte_actif_existant_empeche_tout_second_compte(db_test, jour, libelle, banque, reference):
    _societe(db_test)
    _exercice(db_test, "EX-2026", "2026-01-01", "2026-12-31")
    _compte(db_test, "SOCLE_2026_S_BX_512", libelle=libelle, banque=banque, reference=reference)
    assert exercice_creable(SOC)["compte_a_creer"] is False
    assert creer_exercice_suivant(SOC, 2027)["compte_cree"] is False
    assert [c[0] for c in _comptes(db_test)] == ["SOCLE_2026_S_BX_512"]

def test_t_identifiant_de_compte_deja_pris_refus_reactivez_le(db_test, jour):
    _societe(db_test)
    _compte(db_test, "SOCLE_2026_S_BX_512", actif=0, archive=1)
    _refus(db_test, lambda: creer_exercice_suivant(SOC, 2026), "compte_existant", MSG_COMPTE_PRIS)
    assert _exercices(db_test) == []
    _refus(db_test, lambda: creer_compte_provisoire(SOC), "compte_existant", MSG_COMPTE_PRIS)

def test_u_le_compte_seul_ne_cree_jamais_d_exercice(db_test, jour):
    _societe(db_test)
    _exercice(db_test, "EX-2026", "2026-01-01", "2026-12-31")
    resultat = creer_compte_provisoire(SOC)
    assert resultat["compte_cree"] is True
    assert [e[0] for e in _exercices(db_test)] == ["EX-2026"]
    assert _comptes(db_test) == [("SOCLE_2026_S_BX_512", "Compte bancaire provisoire à vérifier", "À préciser",
                                  "Provisoire à vérifier", 1, 0)]
    _refus(db_test, lambda: creer_compte_provisoire(SOC), "compte_present",
           "Un compte bancaire actif existe déjà pour cette société.")

def test_v_l_enveloppe_historique_ne_cree_rien_au_second_appel(db_test, jour):
    _societe(db_test)
    premier = initialiser_socle_2026_entite(SOC)
    second = initialiser_socle_2026_entite(SOC)
    assert (premier["compte_cree"], premier["exercice_cree"]) == (True, True)
    assert (second["compte_cree"], second["exercice_cree"]) == (False, False)
    assert len(_exercices(db_test)) == 1 and len(_comptes(db_test)) == 1

URL_PAGE = f"/comptabilite/socle?id_societe={SOC}"
URL_CREER = f"/comptabilite/socle/{SOC}/initialiser-2026"
URL_COMPTE = f"/comptabilite/socle/{SOC}/compte-provisoire"
NAV = {"X-Navigation-Unifiee": "1"}

def _page(client, url=URL_PAGE):
    reponse = client.get(url)
    assert reponse.status_code == 200
    return BeautifulSoup(reponse.get_data(as_text=True), "html.parser")

def _texte(element):
    return re.sub(r"\s+", " ", element.get_text(" ")).strip()

def _flashes(client):
    with client.session_transaction() as session:
        return [message for _, message in session.get("_flashes", [])]

def test_w_la_page_propose_le_bon_bouton_avec_la_bonne_annee(base, app_test):
    page = _page(app_test)
    bouton = page.select_one('[data-testid="socle-bouton-creer-exercice"]')
    assert _texte(bouton) == "Créer l'exercice 2027"
    assert page.select_one('[data-testid="socle-bouton-compte-provisoire"]') is None
    assert page.select_one('[data-testid="socle-creation-refus"]') is None
    formulaire = page.select_one('form[action="/comptabilite/socle/S_BX/initialiser-2026"]')
    assert formulaire.select_one('input[name="annee"]')["value"] == "2027"
    modale = _texte(page.select_one("#modalInitialiserSocle2026"))
    assert "Créer l'exercice 2027" in modale
    assert "Cette action crée l'exercice 2027, du 01/01/2027 au 31/12/2027." in modale
    assert "compte bancaire provisoire" not in modale

def test_x_la_fenetre_annonce_le_compte_quand_il_manque(db_test, jour, app_test):
    _societe(db_test)
    page = _page(app_test)
    assert _texte(page.select_one('[data-testid="socle-bouton-creer-exercice"]')) == "Créer l'exercice 2026"
    modale = _texte(page.select_one("#modalInitialiserSocle2026"))
    assert ("Cette action crée l'exercice 2026, du 01/01/2026 au 31/12/2026, ainsi qu'un compte bancaire provisoire, "
            "à compléter.") in modale

def test_y_une_garde_remplace_le_bouton_par_sa_phrase(base, jour, app_test):
    creer_exercice_suivant(SOC, 2027)
    page = _page(app_test)
    assert page.select_one('[data-testid="socle-bouton-creer-exercice"]') is None
    assert page.select_one("#modalInitialiserSocle2026") is None
    assert _texte(page.select_one('[data-testid="socle-creation-refus"]')) == msg_lointain(2028)

def test_z_le_bouton_du_compte_n_apparait_que_si_le_bouton_principal_est_masque(db_test, jour, app_test):
    _societe(db_test)
    _exercice(db_test, "EX-2026", "2026-01-01", "2026-12-31")
    _exercice(db_test, "EX-2027", "2027-01-01", "2027-12-31")
    page = _page(app_test)
    assert page.select_one('[data-testid="socle-bouton-creer-exercice"]') is None
    assert _texte(page.select_one('[data-testid="socle-bouton-compte-provisoire"]')) == (
        "Ajouter un compte bancaire provisoire")
    avant = _etat(db_test)
    reponse = app_test.post(URL_COMPTE, data={"confirmation_metier": "1"})
    assert reponse.status_code == 302
    apres = _etat(db_test)
    assert apres[1] == avant[1] and len(apres[0]) == 1
    assert _flashes(app_test)[-1] == "Compte bancaire provisoire créé : complétez-le avec la banque et la référence."
    page = _page(app_test)
    assert page.select_one('[data-testid="socle-bouton-compte-provisoire"]') is None

def test_aa_la_page_ne_montre_aucun_mot_interne(db_test, jour, app_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    pages = [_page(app_test)]
    _exercice(db_test, "EX-2026", "2026-01-01", "2026-12-31")
    pages.append(_page(app_test))
    _compte(db_test)
    creer_exercice_suivant(SOC, 2027)
    pages.append(_page(app_test))
    _sql(db_test, "UPDATE comptes_bancaires SET actif = 0")
    pages.append(_page(app_test))
    for page in pages:
        for balise in page.select("script, style"):
            balise.decompose()
        visible = _texte(page)
        for mot in ("socle", "Socle", "entite", "Entite", "metier", "Metier", "métier", "P6"):
            assert mot not in visible, (mot, re.findall(r".{30}" + mot + ".{30}", visible)[:2])

def test_ab_trois_modes_creation_reussie_classique_carte_et_navigation(base, app_test):
    reponse = app_test.post(URL_CREER, data={"confirmation_metier": "1", "annee": "2027"})
    assert reponse.status_code == 302
    assert _flashes(app_test)[-1] == (
        "Exercice 2027 créé, du 01/01/2027 au 31/12/2027, à vérifier : passez-le à « ouvert » avec « Mettre à jour » "
        "quand ses dates sont justes.")

    assert ce.message_exercice_cree({"annee": 2026, "debut": "2026-01-01", "fin": "2026-12-31", "compte_cree": True}) == (
        "Exercice 2026 créé, du 01/01/2026 au 31/12/2026, à vérifier : passez-le à « ouvert » avec « Mettre à jour » "
        "quand ses dates sont justes. Compte bancaire provisoire créé.")
    suite = app_test.post(URL_CREER, data={"confirmation_metier": "1", "annee": "2028"}, headers=NAV)
    assert suite.status_code == 422
    assert suite.get_json()["messages"] == [msg_lointain(2028)]

@pytest.mark.parametrize("mode", ["classique", "carte", "navigation"])
def test_ac_g3_dans_les_trois_modes_d_affichage(db_test, jour, app_test, mode):
    _societe(db_test, archive=1)
    donnees = {"confirmation_metier": "1", "annee": "2026"}
    avant = _etat(db_test)
    if mode == "classique":
        reponse = app_test.post(URL_CREER, data=donnees)
        assert reponse.status_code == 302
        assert _flashes(app_test)[-1] == MSG_SOCIETE
    elif mode == "carte":
        reponse = app_test.post(URL_CREER, data={**donnees, "carte_interne": "1"})
        assert reponse.status_code == 422
        assert reponse.get_json()["carte_refus"]["message"] == MSG_SOCIETE
    else:
        reponse = app_test.post(URL_CREER, data=donnees, headers=NAV)
        assert reponse.status_code == 422
        assert reponse.get_json()["messages"] == [MSG_SOCIETE]
    assert _etat(db_test) == avant

def test_ad_la_route_refuse_sans_confirmation_ni_annee_et_n_ecrit_rien(base, app_test):
    avant = _etat(base)
    app_test.post(URL_CREER, data={"annee": "2027"})
    assert _flashes(app_test)[-1] == "Création non effectuée : confirmez d'abord la création de l'exercice."
    app_test.post(URL_CREER, data={"confirmation_metier": "1"})
    assert _flashes(app_test)[-1] == msg_visee(2027)
    app_test.post(URL_CREER, data={"confirmation_metier": "1", "annee": "2027.0"})
    assert _flashes(app_test)[-1] == msg_visee(2027)
    app_test.post(URL_CREER, data={"confirmation_metier": "1", "annee": "2026"})
    assert _flashes(app_test)[-1] == msg_visee(2026)
    assert _etat(base) == avant

def test_ae_deux_envois_identiques_par_la_route_creent_un_seul_exercice(base, app_test):
    donnees = {"confirmation_metier": "1", "annee": "2027"}
    assert app_test.post(URL_CREER, data=donnees).status_code == 302
    assert app_test.post(URL_CREER, data=donnees).status_code == 302
    assert _flashes(app_test)[-1] == msg_visee(2027)
    assert [e[0] for e in _exercices(base)] == ["EX-2026", "SOCLE_2027_S_BX_EX"]

def _n19(annee, soc=SOC):
    dossier = {"societe": {"id_societe": soc}, "annee": annee, "statut": "prete"}
    controle = _construire_controle_qualite_fiscale(dossier, None, {"exercice": {}})
    points = [p for p in controle["points"] if p["code"] == "exercice_manquant"]
    assert len(points) == 1
    return points[0]

def test_af_point_19_annee_creable_dit_ou_et_comment_la_creer(base):
    point = _n19(2027)
    assert point["detail"] == (
        f"Aucun exercice comptable ne couvre 2027 : créez-le depuis {CHEMIN} (bouton « Créer l'exercice 2027 »), "
        "puis passez-le à « ouvert » avec « Mettre à jour ».")
    assert (point["action_label"], point["action_url"], point["a_faire"]) == (
        "Créer l'exercice 2027", "/comptabilite/socle?id_societe=S_BX&a_faire=creer_exercice", "")

def test_ag_point_19_annee_au_dela_de_l_annee_creable_dit_de_creer_d_abord_la_creable(base):
    point = _n19(2028)
    assert point["detail"] == (
        f"Aucun exercice comptable ne couvre 2028 : créez d'abord l'exercice 2027 depuis {CHEMIN}, puis les suivants.")
    assert (point["action_label"], point["action_url"], point["a_faire"]) == (
        "Créer l'exercice 2027", "/comptabilite/socle?id_societe=S_BX&a_faire=creer_exercice", "")

def test_ah_point_19_garde_trop_lointain_sur_l_annee_du_point(base):
    creer_exercice_suivant(SOC, 2027)
    for annee in (2028, 2029):
        point = _n19(annee)
        assert point["detail"] == msg_lointain(annee)
        assert (point["action_label"], point["action_url"], point["a_faire"]) == ("", "", msg_lointain(annee))

@pytest.mark.parametrize("cloture, exercice, message", [
    ("31/12", ("2026-01-01", "2026-06-30"), MSG_TROU),
    ("", ("2026-01-01", "2026-12-31"), MSG_CLOTURE),
    ("30/06", ("2026-01-01", "2026-12-31"), MSG_DOUBLON),
], ids=["g2", "g8", "g1"])
def test_ai_point_19_garde_de_trou_de_cloture_ou_de_doublon_dit_le_message_de_la_garde(db_test, jour, cloture,
                                                                                     exercice, message):
    _societe(db_test, cloture=cloture)
    _exercice(db_test, "EX-X", *exercice)
    point = _n19(2027)
    assert point["detail"] == message
    assert (point["action_label"], point["action_url"], point["a_faire"]) == ("", "", message)

def test_aj_point_19_garde_avant_demarrage_dit_le_message_de_la_garde(base, monkeypatch):
    monkeypatch.setattr(ce, "_annee_creable", lambda plancher, depart, exercices: (plancher - 1, False))
    message = "L'exercice 2025 est antérieur au démarrage des données : voyez-le avec votre comptable."
    point = _n19(2025)
    assert point["detail"] == message
    assert (point["action_label"], point["action_url"], point["a_faire"]) == ("", "", message)

def test_ak_point_19_annee_deja_depassee_renvoie_au_comptable(db_test, jour):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _exercice(db_test, "EX-2026", "2026-01-01", "2026-12-31")
    _exercice(db_test, "EX-2028", "2028-01-01", "2028-12-31")
    point = _n19(2027)
    assert point["detail"] == (
        "Aucun exercice comptable ne couvre 2027 ; le logiciel ne crée que l'exercice qui suit le dernier : "
        "demandez à votre comptable la balance de 2027.")
    assert (point["action_label"], point["action_url"], point["a_faire"]) == (
        "", "", "voyez 2027 avec votre comptable.")

def test_al_point_19_societe_archivee_dit_le_message_de_la_garde(db_test, jour):
    _societe(db_test, archive=1)
    point = _n19(2026)
    assert point["detail"] == MSG_SOCIETE
    assert (point["action_label"], point["action_url"], point["a_faire"]) == ("", "", MSG_SOCIETE)

def test_am_point_19_cloture_au_30_06_geste_et_detail_coherents(db_test, jour, app_test):
    _societe(db_test, cloture="30/06")
    _exercice(db_test, "EX-2026", "2025-07-01", "2026-06-30")
    _compte(db_test)
    point = _n19(2027)
    assert point["detail"].startswith("Aucun exercice comptable ne couvre 2027 : créez-le depuis ")
    assert "(bouton « Créer l'exercice 2027 »)" in point["detail"]
    assert point["action_label"] == "Créer l'exercice 2027"
    assert _page_texte_bandeau(db_test, "creer_exercice", client=app_test) == (
        "Cliquez « Créer l'exercice 2027 » : l'exercice 2027 est créé « à vérifier ». "
        "Passez-le ensuite à « ouvert » avec « Mettre à jour ».")

def _page_texte_bandeau(db, code, extra="", client=None):
    reponse = client.get(f"/comptabilite/socle?id_societe={SOC}&a_faire={code}{extra}")
    assert reponse.status_code == 200
    page = BeautifulSoup(reponse.get_data(as_text=True), "html.parser")
    bandeau = page.select_one('[data-testid="bandeau-a-faire"]')
    assert bandeau is not None
    return _texte(bandeau).removeprefix("Pour lever le point :").strip()

def test_an_bandeau_creer_exercice_cite_le_bouton_de_la_page_pas_l_annee_de_l_adresse(base, app_test):
    attendu = ("Cliquez « Créer l'exercice 2027 » : l'exercice 2027 est créé « à vérifier ». "
               "Passez-le ensuite à « ouvert » avec « Mettre à jour ».")
    assert _page_texte_bandeau(base, "creer_exercice", client=app_test) == attendu
    assert _page_texte_bandeau(base, "creer_exercice", "&annee=2026", client=app_test) == attendu
    html = app_test.get(f"/comptabilite/socle?id_societe={SOC}&a_faire=creer_exercice").get_data(as_text=True)
    assert '[data-testid="socle-bouton-creer-exercice"]{outline' in html

def test_ao_bandeau_creer_exercice_dit_la_phrase_de_refus_quand_le_bouton_est_masque(base, app_test):
    creer_exercice_suivant(SOC, 2027)
    assert _page_texte_bandeau(base, "creer_exercice", client=app_test) == msg_lointain(2028)

def test_ap_bandeau_compte_vise_son_propre_bouton(db_test, jour, app_test):
    _societe(db_test)

    assert _page_texte_bandeau(db_test, "initialiser_socle", client=app_test) == (
        "Cliquez « Créer l'exercice 2026 » : un compte bancaire provisoire est créé en même temps que l'exercice 2026.")

    _exercice(db_test, "EX-2026", "2026-01-01", "2026-12-31")
    _exercice(db_test, "EX-2027", "2027-01-01", "2027-12-31")
    assert _page_texte_bandeau(db_test, "initialiser_socle", client=app_test) == (
        "Cliquez « Ajouter un compte bancaire provisoire » : un compte bancaire provisoire est créé pour cette "
        "société, sans exercice.")
    html = app_test.get(f"/comptabilite/socle?id_societe={SOC}&a_faire=initialiser_socle").get_data(as_text=True)
    assert '[data-testid="socle-bouton-compte-provisoire"]{outline' in html
    _compte(db_test)
    assert _page_texte_bandeau(db_test, "initialiser_socle", client=app_test) == (
        "Un compte bancaire actif existe déjà pour cette société.")

def test_aq_le_geste_du_compte_manquant_mene_au_bandeau_du_compte(db_test, jour):
    from services.preparation_fiscale_gestes import geste_point
    geste = geste_point("compte_bancaire_manquant", SOC, 2026)
    assert geste["url"] == "/comptabilite/socle?id_societe=S_BX&a_faire=initialiser_socle"

def test_ar_calcul_impossible_les_deux_bandeaux_disent_l_echec_jamais_un_succes(db_test, jour, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.comptabilite as rc

    def panne(*args, **kwargs):
        raise RuntimeError("panne simulée")

    _societe(db_test)
    monkeypatch.setattr(rc, "exercice_creable", panne)
    echec = "Rechargez la page : l'exercice à créer n'a pas pu être calculé."
    for code in ("creer_exercice", "initialiser_socle"):
        assert _page_texte_bandeau(db_test, code, client=app_test) == echec, code
        html = app_test.get(f"/comptabilite/socle?id_societe={SOC}&a_faire={code}").get_data(as_text=True)
        assert "{outline" not in html, code
    page = _page(app_test)
    assert page.select_one('[data-testid="socle-creation-indisponible"]') is not None
    assert page.select_one('[data-testid="socle-bouton-creer-exercice"]') is None
    assert page.select_one('[data-testid="socle-bouton-compte-provisoire"]') is None
