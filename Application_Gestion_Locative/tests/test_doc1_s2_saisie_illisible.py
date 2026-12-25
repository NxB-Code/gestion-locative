"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3
from datetime import date, timedelta

import pytest

from routes.locatif.dg import MSG_DEPOT_ILLISIBLE, MSG_RETENUE_ILLISIBLE

ID = "loc_d1s2z"
ILLISIBLES = ["abc", "50 €", "50 EUR"]
CHAMPS_DG = [("montant_dg", MSG_DEPOT_ILLISIBLE), ("deductions", MSG_RETENUE_ILLISIBLE)]
CHAMPS_SORTIE = [("dg_montant", MSG_DEPOT_ILLISIBLE), ("dg_loyers", MSG_RETENUE_ILLISIBLE),
                 ("dg_degradations", MSG_RETENUE_ILLISIBLE), ("dg_nettoyage", MSG_RETENUE_ILLISIBLE),
                 ("dg_autres", MSG_RETENUE_ILLISIBLE)]

def _texte(page):
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)).replace("\xa0", " ")
    return html_lib.unescape(t).strip()

def _semer(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES ('soc_d1s2z', 'SCI Fictive D1S2Z')")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2) "
                 "VALUES ('bien_d1s2z', 'soc_d1s2z', '1 rue Fictive D1S2Z', 40)")
    conn.execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, statut_locataire, "
                 "date_entree_bail, date_expiration_bail, loyer_hc_bail, loyer_hc_indexe, charges_bail, "
                 "depot_garantie) VALUES (?, 'bien_d1s2z', 'Locataire Fictif D1S2Z', 'Actif', '2024-01-01', "
                 "'', 70000, 70000, 8000, 70000)", (ID,))
    conn.commit()
    conn.close()

def _etat_base(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    etat = {}
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    for t in tables:
        etat[t] = sorted(repr(r) for r in conn.execute(f'SELECT * FROM "{t}"'))
    conn.close()
    return etat

def _lignes(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    res = conn.execute("SELECT * FROM restitutions_dg WHERE id_locataire=?", (ID,)).fetchall()
    conn.close()
    return res

def _cles():
    return (date.today() - timedelta(days=30)).isoformat()

def _poster_dg(client, **champs):
    data = {"montant_dg": "700", "deductions": "0", "statut": "En cours", "date_remise_cles": _cles(),
            "date_restitution": ""}
    data.update(champs)
    return client.post(f"/dg/{ID}", data=data)

def _poster_sortie(client, **champs):
    data = {"date_sortie": date.today().isoformat(), "dg_montant": "700", "dg_loyers": "0",
            "dg_degradations": "0", "dg_nettoyage": "0", "dg_autres": "0", "statut_dg": "En cours",
            "remise_cles": _cles(), "exception_edl_sortie": "on",
            "exception_edl_note": "EDL papier, numérisation en attente.", "notes_edl": "RAS"}
    data.update(champs)
    return client.post(f"/locataires/{ID}/sortie", data=data)

def _alertes_illisibles(reponse):
    """Documentation retirée de la version publique."""
    brut = reponse.get_data(as_text=True)
    blocs = re.findall(r'<div class="alert alert-[a-z]+[^"]*" role="alert">(.*?)<button', brut, flags=re.S)
    return [_texte(b) for b in blocs if "n'a pas pu être lu" in _texte(b)]

def _valeur_champ(reponse, nom):
    brut = reponse.get_data(as_text=True)
    balise = re.search(r'<input[^>]*\bname="' + nom + r'"[^>]*>', brut, flags=re.S)
    assert balise, f"champ {nom} absent de la page ré-affichée"
    valeur = re.search(r'\bvalue="([^"]*)"', balise.group(0))
    assert valeur, f"champ {nom} sans attribut value"
    return html_lib.unescape(valeur.group(1))

def _attendu(modele, saisie):
    return _texte(modele.format(saisie=saisie))

@pytest.mark.parametrize("saisie", ILLISIBLES)
@pytest.mark.parametrize("champ,modele", CHAMPS_DG, ids=["depot", "retenue"])
def test_dg_illisible_refuse_rien_ecrit(db_test, app_test, champ, modele, saisie):
    _semer(db_test)
    avant = _etat_base(db_test)
    rep = _poster_dg(app_test, **{champ: saisie})
    assert rep.status_code == 200
    assert _alertes_illisibles(rep) == [_attendu(modele, saisie)]
    assert _valeur_champ(rep, champ) == saisie
    assert _lignes(db_test) == []
    assert _etat_base(db_test) == avant

def test_dg_deux_illisibles_deux_messages_dans_l_ordre(db_test, app_test):
    _semer(db_test)
    avant = _etat_base(db_test)
    rep = _poster_dg(app_test, montant_dg="abc", deductions="50 €")
    assert rep.status_code == 200
    assert _alertes_illisibles(rep) == [_attendu(MSG_DEPOT_ILLISIBLE, "abc"),
                                        _attendu(MSG_RETENUE_ILLISIBLE, "50 €")]
    assert _valeur_champ(rep, "montant_dg") == "abc"
    assert _valeur_champ(rep, "deductions") == "50 €"
    assert _etat_base(db_test) == avant

def test_dg_vide_accepte_zero_enregistre(db_test, app_test):
    _semer(db_test)
    rep = _poster_dg(app_test, deductions="")
    assert rep.status_code in (200, 302)
    lignes = _lignes(db_test)
    assert len(lignes) == 1
    assert lignes[0]["deductions"] == 0
    assert lignes[0]["montant_dg"] == 70000

def test_dg_retenue_lisible_5050_enregistre(db_test, app_test):
    _semer(db_test)
    rep = _poster_dg(app_test, deductions="50,5")
    assert rep.status_code in (200, 302)
    lignes = _lignes(db_test)
    assert len(lignes) == 1
    assert lignes[0]["deductions"] == 5050
    assert lignes[0]["montant_restitue"] == 70000 - 5050

@pytest.mark.parametrize("saisie", ILLISIBLES)
@pytest.mark.parametrize("champ,modele", CHAMPS_SORTIE,
                         ids=["depot", "loyers", "degradations", "nettoyage", "autres"])
def test_sortie_illisible_refuse_rien_ecrit(db_test, app_test, champ, modele, saisie):
    _semer(db_test)
    avant = _etat_base(db_test)
    rep = _poster_sortie(app_test, **{champ: saisie})
    assert rep.status_code == 200
    assert _alertes_illisibles(rep) == [_attendu(modele, saisie)]
    assert _valeur_champ(rep, champ) == saisie
    assert _lignes(db_test) == []
    assert _etat_base(db_test) == avant

def test_sortie_deux_illisibles_deux_messages_dans_l_ordre(db_test, app_test):
    _semer(db_test)
    avant = _etat_base(db_test)
    rep = _poster_sortie(app_test, dg_nettoyage="50 EUR", dg_loyers="abc")
    assert rep.status_code == 200
    assert _alertes_illisibles(rep) == [_attendu(MSG_RETENUE_ILLISIBLE, "abc"),
                                        _attendu(MSG_RETENUE_ILLISIBLE, "50 EUR")]
    assert _valeur_champ(rep, "dg_loyers") == "abc"
    assert _valeur_champ(rep, "dg_nettoyage") == "50 EUR"
    assert _etat_base(db_test) == avant

def test_sortie_vide_accepte_zero_enregistre(db_test, app_test):
    _semer(db_test)
    rep = _poster_sortie(app_test, dg_loyers="", dg_autres="")
    assert rep.status_code in (200, 302)
    lignes = _lignes(db_test)
    assert len(lignes) == 1
    assert lignes[0]["retenue_loyers"] == 0
    assert lignes[0]["retenue_autres"] == 0
    assert lignes[0]["montant_dg"] == 70000

def test_sortie_retenue_lisible_5050_enregistre(db_test, app_test):
    _semer(db_test)
    rep = _poster_sortie(app_test, dg_loyers="50,5", dg_nettoyage="1 234,56", dg_montant="2000")
    assert rep.status_code in (200, 302)
    lignes = _lignes(db_test)
    assert len(lignes) == 1
    assert lignes[0]["retenue_loyers"] == 5050
    assert lignes[0]["retenue_nettoyage"] == 123456
    assert lignes[0]["montant_restitue"] == 200000 - 5050 - 123456
