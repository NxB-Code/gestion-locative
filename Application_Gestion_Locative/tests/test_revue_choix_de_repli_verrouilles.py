# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pytest

from db import core as db_core

ANNEE_A = 2018
ANNEE_B = 2019
ANNEE_VALIDE = 2019
ENTIER_GEANT = "99999999999999999999"

@pytest.fixture
def base_semee(db_test):
    """Documentation retirée de la version publique."""
    db_core.execute(
        "INSERT INTO societes (id_societe, nom_societe, representant_legal) "
        "VALUES ('SOC-REVUE', 'SCI Revue', 'Jean Bailleur')")
    db_core.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, "
        "loyer_hc_base) VALUES ('BIEN-REVUE', 'SOC-REVUE', "
        "'7 rue de la Revue, 99100 Villefictive', 40, 60000)")
    db_core.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, "
        "id_bien_affecte, statut_locataire) "
        "VALUES ('LOC-REVUE', 'Paul Locataire', 'BIEN-REVUE', 'Actif')")
    db_core.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, "
        "id_bien_affecte, statut_locataire) "
        "VALUES ('LOC-REVUE-2', 'Marie Locataire', 'BIEN-REVUE', 'Actif')")

    for i, id_loc in enumerate(("LOC-REVUE", "LOC-REVUE-2")):
        for mois in ("01", "02"):
            db_core.execute(
                "INSERT INTO flux_financiers (id_transaction, mois_facturation, "
                " id_locataire, loyer_hc_appele, charges_appelees, total_appele, "
                " total_encaisse_reel, statut_paiement, type_document, archive) "
                "VALUES (?, ?, ?, 60000, 10000, 70000, 70000, 'Soldé', "
                "        'Quittance', 0)",
                (f"TR-{id_loc}-{mois}", f"{ANNEE_B}-{mois}", id_loc))
    for suffixe, annee in (("A", ANNEE_A), ("B", ANNEE_B)):
        db_core.execute(
            "INSERT INTO regularisations_charges "
            "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, "
            " ecart, statut) VALUES (?, ?, 'LOC-REVUE', 120000, 130000, "
            " 10000, 'A régulariser')",
            (f"REG-REVUE-{suffixe}", annee))

def test_annee_illisible_ne_filtre_pas_la_liste(app_test, base_semee):
    """Documentation retirée de la version publique."""

    def nb_lignes(url):
        reponse = app_test.get(url)
        assert reponse.status_code == 200, f"{url} rend {reponse.status_code}"
        return reponse.get_data(as_text=True).count("Complément à réclamer")

    filtre = nb_lignes(f"/regularisation?annee={ANNEE_B}")
    illisible = nb_lignes("/regularisation?annee=abcd")

    assert filtre == 1, (
        f"le temoin filtre rend {filtre} ligne(s) au lieu d'une : le test ne "
        "saurait pas distinguer un filtre actif d'un filtre absent")
    assert illisible == 2, (
        f"l'annee illisible rend {illisible} ligne(s) au lieu des 2 attendues : "
        "elle a filtre la liste au lieu de l'ignorer, donc le repli est tombe "
        "sur 0 au lieu de None")

def test_annee_illisible_n_affiche_pas_un_exercice_qui_n_existe_pas(
        app_test, base_semee):
    """Documentation retirée de la version publique."""
    corps = app_test.get(
        "/regularisation?annee=abcd", follow_redirects=True).get_data(as_text=True)
    assert "Exercice abcd" not in corps, (
        "l'ecran titre encore un exercice qui n'existe pas")
    assert "abcd" not in corps, (
        "la saisie illisible est encore propagee quelque part dans la page "
        "(menu, boutons Guide/Ajouter, pagination)")
    assert "toutes années" in corps, (
        "l'ecran doit NOMMER l'etat dans lequel il a atterri ; « Exercice » "
        "suivi de rien laisse le bailleur deviner ce qu'il regarde")

def test_annee_illisible_le_dit_au_bailleur(app_test, base_semee):
    """Documentation retirée de la version publique."""
    corps = app_test.get(
        "/regularisation?annee=abcd", follow_redirects=True).get_data(as_text=True)
    assert "illisible" in corps.lower(), (
        "aucun message n'avertit que l'annee demandee a ete ignoree")

@pytest.mark.parametrize("url", [
    "/regularisation?annee=" + ENTIER_GEANT,
    "/regularisation/guide?annee=" + ENTIER_GEANT,
])
def test_annee_geante_ne_plante_pas_les_ecrans_de_regularisation(
        app_test, base_semee, url):
    """Documentation retirée de la version publique."""
    reponse = app_test.get(url, follow_redirects=True)
    assert reponse.status_code == 200, (
        f"{url} rend {reponse.status_code} : le 500 a seulement change de porte")

def test_annee_valide_reste_filtrante(app_test, base_semee):
    """Documentation retirée de la version publique."""
    corps = app_test.get(f"/regularisation?annee={ANNEE_B}").get_data(as_text=True)
    assert f"Exercice {ANNEE_B}" in corps
    assert "illisible" not in corps.lower()

def test_annee_illisible_n_emet_pas_de_quittance(app_test, base_semee):
    """Documentation retirée de la version publique."""
    for url in ("/quittances/trimestrielle/LOC-REVUE?annee=abcd&trimestre=1",
                "/quittances/trimestrielle/LOC-REVUE/pdf?annee=abcd&trimestre=1"):
        reponse = app_test.get(url)
        assert reponse.status_code == 404, (
            f"{url} rend {reponse.status_code} au lieu de 404")

def test_annee_geante_n_emet_pas_de_quittance(app_test, base_semee):
    """Documentation retirée de la version publique."""
    reponse = app_test.get(
        f"/quittances/trimestrielle/LOC-REVUE?annee={ENTIER_GEANT}&trimestre=1")
    assert reponse.status_code == 404, (
        f"un entier geant rend {reponse.status_code} au lieu de 404")

def test_annee_valide_rend_toujours_la_quittance(app_test, base_semee):
    """Documentation retirée de la version publique."""

    db_core.execute("UPDATE locataires SET date_expiration_bail=?, renouvellement_tacite=0 "
                    "WHERE id_locataire='LOC-REVUE'", (f"{ANNEE_VALIDE}-02-28",))
    reponse = app_test.get(
        f"/quittances/trimestrielle/LOC-REVUE?annee={ANNEE_VALIDE}&trimestre=1")
    assert reponse.status_code == 200, (
        "la borne d'annee rejette aussi les annees valides : elle est trop stricte")

def test_centimes_appelees_distingue_illisible_et_zero():
    """Documentation retirée de la version publique."""
    from routes.locatif.regularisations import _centimes_appelees

    assert _centimes_appelees("1350.0") == 1350, (
        "l'etage float a saute : `int('1350.0')` leve, d'ou cette conversion")
    assert _centimes_appelees("1350") == 1350
    assert _centimes_appelees("") == 0, "champ vide = zero legitime"
    assert _centimes_appelees(None) == 0
    assert _centimes_appelees("abc") is None, (
        "une valeur illisible doit se distinguer d'un zero legitime")

@pytest.mark.parametrize("valeur", ["inf", "-inf", "1e400", "9" * 400, "nan",
                                    "1e300"])
def test_centimes_appelees_ne_leve_jamais_meme_sur_l_infini(valeur):
    """Documentation retirée de la version publique."""
    from routes.locatif.regularisations import _centimes_appelees

    resultat = _centimes_appelees(valeur)
    assert resultat is None, (
        f"{valeur!r} devrait etre refuse comme illisible, obtenu {resultat!r}")

def test_montant_appele_infini_ne_provoque_pas_de_500(app_test, base_semee):
    """Documentation retirée de la version publique."""
    for valeur in ("inf", "1e400", "9" * 400):
        db_core.execute("DELETE FROM regularisations_charges")
        reponse = app_test.post("/regularisation/guide", data={
            "annee": str(ANNEE_B),
            "id_locataire": "LOC-REVUE",
            "ca_LOC-REVUE": valeur,
            "cr_LOC-REVUE": "1350.50",
        }, follow_redirects=True)
        assert reponse.status_code == 200, (
            f"ca_={valeur[:12]}... rend {reponse.status_code}")
        lignes = db_core.fetchall("SELECT id_reg FROM regularisations_charges")
        assert lignes == [], (
            f"ca_={valeur[:12]}... a ete enregistre : {lignes}")

def test_montant_appele_illisible_n_ecrit_pas_un_decompte_a_zero(
        app_test, base_semee):
    """Documentation retirée de la version publique."""
    db_core.execute("DELETE FROM regularisations_charges")
    app_test.post("/regularisation/guide", data={
        "annee": str(ANNEE_B),
        "id_locataire": "LOC-REVUE",
        "ca_LOC-REVUE": "abc",
        "cr_LOC-REVUE": "1350.50",
    }, follow_redirects=True)
    lignes = db_core.fetchall(
        "SELECT charges_appelees, charges_reelles FROM regularisations_charges")
    assert lignes == [], (
        f"une ligne a ete enregistree malgre un montant appele illisible : "
        f"{[dict(l) for l in lignes]}")

def test_montant_appele_illisible_le_dit_au_bailleur(app_test, base_semee):
    """Documentation retirée de la version publique."""
    db_core.execute("DELETE FROM regularisations_charges")
    corps = app_test.post("/regularisation/guide", data={
        "annee": str(ANNEE_B),
        "id_locataire": "LOC-REVUE",
        "ca_LOC-REVUE": "abc",
        "cr_LOC-REVUE": "1350.50",
    }, follow_redirects=True).get_data(as_text=True)

    assert "pas été enregistrées" in corps,(
        "la ligne a ete ecartee sans que le bailleur en soit averti")

def test_montant_illisible_n_entraine_pas_un_second_message_faux(
        app_test, base_semee):
    """Documentation retirée de la version publique."""
    db_core.execute("DELETE FROM regularisations_charges")
    corps = app_test.post("/regularisation/guide", data={
        "annee": str(ANNEE_B),
        "id_locataire": "LOC-REVUE",
        "ca_LOC-REVUE": "abc",
        "cr_LOC-REVUE": "1350.50",
    }, follow_redirects=True).get_data(as_text=True)

    assert "pas été enregistrées" in corps, "le motif reel n'est pas annonce"
    assert "Charges appelées inexploitables" in corps, (
        "la cause annoncee doit designer le montant APPELE : le `cr_` valait "
        "1350,50 EUR et n'est pour rien dans ce refus")

    assert "Enregistrement bloqué" not in corps, (
        "un second message attribue au refus une cause fausse : les charges "
        "reelles valaient 1350,50 EUR, le refus vient du montant APPELE")

def test_montant_reel_demesure_n_emporte_pas_la_ligne_saine(
        app_test, base_semee):
    """Documentation retirée de la version publique."""
    db_core.execute("DELETE FROM regularisations_charges")
    reponse = app_test.post("/regularisation/guide", data={
        "annee": str(ANNEE_B),
        "id_locataire": ["LOC-REVUE", "LOC-REVUE-2"],
        "ca_LOC-REVUE": "120000",
        "cr_LOC-REVUE": "1350.50",
        "ca_LOC-REVUE-2": "120000",
        "cr_LOC-REVUE-2": "1e300",
    }, follow_redirects=True)

    assert reponse.status_code == 200, (
        f"un montant demesure rend {reponse.status_code} : le lot entier tombe")
    saines = db_core.fetchall(
        "SELECT id_locataire FROM regularisations_charges WHERE id_locataire='LOC-REVUE'")
    assert len(saines) == 1, (
        "la ligne SAINE du meme lot a ete emportee par la ligne demesuree")
    fautives = db_core.fetchall(
        "SELECT id_locataire FROM regularisations_charges "
        "WHERE id_locataire='LOC-REVUE-2'")
    assert fautives == [], f"le montant demesure a ete enregistre : {fautives}"

    corps = reponse.get_data(as_text=True)
    assert "0 € non confirmé" not in corps, (
        "le bandeau range un montant hors bornes parmi les « 0 € non "
        "confirmé » : cause fausse affichee au bailleur")

@pytest.mark.parametrize("saisie", ["1e400", "inf", "-1e400"])
def test_montant_infini_dans_le_reaffichage_ne_fait_pas_tomber_l_ecran(
        app_test, base_semee, saisie):
    """Documentation retirée de la version publique."""
    db_core.execute("DELETE FROM regularisations_charges")
    reponse = app_test.post("/regularisation/guide", data={
        "annee": str(ANNEE_B),
        "id_locataire": ["LOC-REVUE", "LOC-REVUE-2"],
        "ca_LOC-REVUE": "120000",
        "cr_LOC-REVUE": saisie,
        "ca_LOC-REVUE-2": "120000",
        "cr_LOC-REVUE-2": "0",
    }, follow_redirects=True)

    assert reponse.status_code == 200, (
        f"la saisie {saisie!r} fait tomber le reaffichage de l'ecran "
        f"({reponse.status_code})")

def test_ligne_refusee_n_est_pas_annoncee_comme_enregistree(
        app_test, base_semee):
    """Documentation retirée de la version publique."""
    db_core.execute("DELETE FROM regularisations_charges")
    corps = app_test.post("/regularisation/guide", data={
        "annee": str(ANNEE_B),
        "id_locataire": ["LOC-REVUE", "LOC-FANTOME"],
        "ca_LOC-REVUE": "120000",
        "cr_LOC-REVUE": "1350.50",
        "ca_LOC-FANTOME": "120000",
        "cr_LOC-FANTOME": "1350.50",
    }, follow_redirects=True).get_data(as_text=True)

    assert "Non enregistrée" in corps, (
        "la ligne refusee n'est pas signalee comme telle")
    assert f"REG-{ANNEE_B}-LOC-FANTOME/rapprochement" not in corps, (
        "un lien est propose vers une fiche qui n'a jamais ete creee")
    assert "refusée(s)" in corps, (
        "le bandeau ne mentionne pas le refus, il comptera donc autre chose "
        "que ce que le tableau affiche")

    assert "0 € non confirmé" not in corps, (
        "le bandeau range le refus parmi les « 0 € non confirmé » : cause "
        "fausse, alors que la ligne a ete refusee pour une tout autre raison")

def test_montant_appele_lisible_s_enregistre_toujours(app_test, base_semee):
    """Documentation retirée de la version publique."""
    db_core.execute("DELETE FROM regularisations_charges")
    app_test.post("/regularisation/guide", data={
        "annee": str(ANNEE_B),
        "id_locataire": "LOC-REVUE",
        "ca_LOC-REVUE": "120000",
        "cr_LOC-REVUE": "1350.50",
    }, follow_redirects=True)
    lignes = db_core.fetchall(
        "SELECT charges_appelees, charges_reelles FROM regularisations_charges")
    assert len(lignes) == 1, f"la ligne saine n'a pas ete enregistree : {lignes}"
    assert lignes[0]['charges_appelees'] == 120000
    assert lignes[0]['charges_reelles'] == 135050, (
        "le format francais n'est plus tolere, ou l'unite a derive")

def test_annee_de_formulaire_illisible_replie_sur_l_annee_validee_pas_sur_zero(
        app_test, base_semee):
    """Documentation retirée de la version publique."""
    db_core.execute("DELETE FROM regularisations_charges")
    app_test.post("/regularisation/guide", data={
        "annee": "abcd",
        "id_locataire": "LOC-REVUE",
        "ca_LOC-REVUE": "120000",
        "cr_LOC-REVUE": "1350.50",
    }, follow_redirects=True)
    zeros = db_core.fetchall(
        "SELECT id_reg FROM regularisations_charges WHERE annee = 0")
    assert zeros == [], (
        f"une regularisation a ete enregistree sous l'annee 0 : {zeros}. "
        "Le repli de annee_post est tombe sur 0 au lieu de l'annee validee.")

def test_retour_annee_valide_conserve_recherche_et_contexte(app_test, base_semee):
    from bs4 import BeautifulSoup
    from urllib.parse import parse_qs, urlsplit
    response = app_test.get(f'/regularisation?annee={ANNEE_B}&q=Recherche+fictive&page=1&carte_interne=1')
    assert response.status_code == 200
    lien = BeautifulSoup(response.text, 'html.parser').select_one('a[href*="retour_liste="]')
    retour = parse_qs(urlsplit(lien['href']).query)['retour_liste'][0]
    params = parse_qs(urlsplit(retour).query, keep_blank_values=True)
    assert urlsplit(retour).path == '/regularisation'
    assert params['annee'] == [str(ANNEE_B)]
    assert params['q'] == ['Recherche fictive']
    assert params['page'] == ['1']
    assert params['carte_interne'] == ['1']

def test_retour_annee_illisible_reste_explicitement_toutes_annees(app_test, base_semee):
    from bs4 import BeautifulSoup
    from urllib.parse import parse_qs, urlsplit
    response = app_test.get('/regularisation?annee=abcd')
    assert response.status_code == 200
    liens = BeautifulSoup(response.text, 'html.parser').select('a[href*="retour_liste="]')
    assert liens
    for lien in liens:
        retour = parse_qs(urlsplit(lien['href']).query)['retour_liste'][0]
        assert parse_qs(urlsplit(retour).query, keep_blank_values=True)['annee'] == ['']
        assert 'abcd' not in retour
    retrouvee = app_test.get(retour)
    assert retrouvee.status_code == 200
    assert 'toutes années' in retrouvee.text
    assert retrouvee.text.count('Complément à réclamer') == 2
