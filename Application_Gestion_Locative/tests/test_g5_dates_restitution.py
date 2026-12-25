"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3
from datetime import date, timedelta

import pytest

ID = "loc_g5"
DEMAIN = lambda: date.today() + timedelta(days=1)
HIER = lambda: date.today() - timedelta(days=1)

def _texte(page):
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)).replace("\xa0", " ")
    return html_lib.unescape(t)

def _semer(db_path, id_loc=ID, statut_loc="Sorti"):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe) "
                 "VALUES ('soc_g5', 'SCI Fictive G5')")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2) "
                 "VALUES ('bien_g5', 'soc_g5', '1 rue Fictive G5', 40)")
    conn.execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, "
                 "statut_locataire, date_entree_bail, date_expiration_bail, loyer_hc_bail, "
                 "loyer_hc_indexe, charges_bail, depot_garantie) "
                 "VALUES (?, 'bien_g5', 'Locataire Fictif G5', ?, '2024-01-01', "
                 "'', 70000, 70000, 8000, 70000)", (id_loc, statut_loc))
    conn.commit()
    conn.close()
    return id_loc

def _lignes(db_path, id_loc=ID):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    lignes = conn.execute("SELECT * FROM restitutions_dg WHERE id_locataire=?", (id_loc,)).fetchall()
    conn.close()
    return lignes

def _poster_dg(client, cles, restitution, statut):
    return client.post(f"/dg/{ID}", data={
        "montant_dg": "700", "deductions": "0", "statut": statut,
        "date_remise_cles": cles.isoformat() if cles else "",
        "date_restitution": restitution.isoformat() if restitution else ""})

def _poster_sortie(client, cles, restitution, statut):
    data = {"date_sortie": date.today().isoformat(), "dg_montant": "700", "dg_loyers": "0",
            "dg_degradations": "0", "dg_nettoyage": "0", "dg_autres": "0",
            "statut_dg": statut, "remise_cles": cles.isoformat(),
            "exception_edl_sortie": "on", "exception_edl_note": "EDL papier, numérisation en attente.",
            "notes_edl": "RAS"}
    if restitution is not None:
        data["date_restitution"] = restitution.isoformat()
    return client.post(f"/locataires/{ID}/sortie", data=data)

def _poster(forme, client, cles, restitution, statut):
    return (_poster_dg if forme == "dg" else _poster_sortie)(client, cles, restitution, statut)

def _texte_reponse(rep):
    return _texte(rep.get_data(as_text=True))

def _majoration(restitution_iso, cles_iso, statut):
    from db import depot_garantie
    rest = {"montant_dg": 70000, "depot_initial": 70000, "deductions": 0, "retenue_loyers": 0,
            "retenue_degradations": 0, "retenue_nettoyage": 0, "retenue_autres": 0,
            "presence_degradations": 0, "statut": statut, "date_remise_cles": cles_iso,
            "date_restitution": restitution_iso}
    return depot_garantie.calculer_majoration_dg(ID, rest, 70000, date.today())

FORMES = ("dg", "sortie")
MSG_FUTUR = "La date de restitution ne peut pas être postérieure à aujourd'hui"

@pytest.mark.parametrize("forme", FORMES)
def test_d1_restitue_demain_refuse_rien_ecrit_temoin_hier_enregistre(db_test, app_test, forme):
    _semer(db_test)
    cles = date.today() - timedelta(days=30)
    rep = _poster(forme, app_test, cles, DEMAIN(), "Restitué")
    assert rep.status_code == 200
    assert MSG_FUTUR in _texte_reponse(rep)
    assert _lignes(db_test) == []

    rep = _poster(forme, app_test, cles, HIER(), "Restitué")
    assert rep.status_code in (200, 302)
    lignes = _lignes(db_test)
    assert len(lignes) == 1 and lignes[0]["date_restitution"] == HIER().isoformat()

@pytest.mark.parametrize("statut", ("En cours", "Litige"))
@pytest.mark.parametrize("forme", FORMES)
def test_d2_date_prevue_future_acceptee_et_jamais_une_borne(db_test, app_test, forme, statut):
    _semer(db_test)
    cles = date.today() - timedelta(days=90)
    prevue = date.today() + timedelta(days=30)
    rep = _poster(forme, app_test, cles, prevue, statut)
    assert rep.status_code in (200, 302)
    lignes = _lignes(db_test)
    assert len(lignes) == 1 and lignes[0]["date_restitution"] == prevue.isoformat()
    res = _majoration(prevue.isoformat(), cles.isoformat(), statut)
    assert res["date_fin"] == date.today()

@pytest.mark.parametrize("forme", FORMES)
def test_d3_restitue_avant_les_cles_refuse_avec_les_deux_dates(db_test, app_test, forme):
    _semer(db_test)
    cles = date.today() - timedelta(days=30)
    restitution = cles - timedelta(days=14)
    rep = _poster(forme, app_test, cles, restitution, "Restitué")
    texte = _texte_reponse(rep)
    assert (f"La date de restitution ({restitution.strftime('%d/%m/%Y')}) est antérieure "
            f"à la remise des clés ({cles.strftime('%d/%m/%Y')}) : vérifiez les deux dates.") in texte
    assert _lignes(db_test) == []

@pytest.mark.parametrize("forme", FORMES)
def test_d4_restitue_le_jour_des_cles_accepte_majoration_zero(db_test, app_test, forme):
    _semer(db_test)
    cles = date.today() - timedelta(days=30)
    rep = _poster(forme, app_test, cles, cles, "Restitué")
    assert rep.status_code in (200, 302)
    lignes = _lignes(db_test)
    assert len(lignes) == 1 and lignes[0]["date_restitution"] == cles.isoformat()
    assert _majoration(cles.isoformat(), cles.isoformat(), "Restitué")["majoration"] == 0

@pytest.mark.parametrize("forme", FORMES)
def test_restitue_sans_date_refuse(db_test, app_test, forme):
    _semer(db_test)
    rep = _poster(forme, app_test, date.today() - timedelta(days=30), None, "Restitué")
    assert "Indiquez la date de restitution effective." in _texte_reponse(rep)
    assert _lignes(db_test) == []

def test_d5_sortie_restitue_sans_champ_date_refusee_et_locataire_inchange(db_test, app_test):
    _semer(db_test, statut_loc="Actif")
    rep = _poster_sortie(app_test, date.today() - timedelta(days=30), None, "Restitué")
    assert "Indiquez la date de restitution effective." in _texte_reponse(rep)
    assert _lignes(db_test) == []
    conn = sqlite3.connect(db_test)
    statut = conn.execute("SELECT statut_locataire FROM locataires WHERE id_locataire=?", (ID,)).fetchone()[0]
    conn.close()
    assert statut == "Actif"

def test_d5_sortie_avec_date_clés_plus_67_jours_la_lettre_dit_140_00(db_test, app_test):
    _semer(db_test, statut_loc="Actif")
    cles = date.today() - timedelta(days=90)
    restitution = cles + timedelta(days=67)
    rep = _poster_sortie(app_test, cles, restitution, "Restitué")
    assert rep.status_code in (200, 302)
    lignes = _lignes(db_test)
    assert len(lignes) == 1 and lignes[0]["date_restitution"] == restitution.isoformat()
    lettre = app_test.get(f"/dg/{ID}/lettre")
    assert lettre.status_code == 200
    assert "140,00" in _texte_reponse(lettre)

def test_d5_sortie_en_cours_champ_vide_ecrit_null_pas_la_date_de_sortie(db_test, app_test):
    _semer(db_test, statut_loc="Actif")
    rep = _poster_sortie(app_test, date.today() - timedelta(days=30), None, "En cours")
    assert rep.status_code in (200, 302)
    lignes = _lignes(db_test)
    assert len(lignes) == 1
    assert lignes[0]["date_restitution"] is None
    assert lignes[0]["date_restitution"] != date.today().isoformat()

def test_gabarit_de_sortie_porte_le_champ_date_de_restitution(db_test, app_test):
    _semer(db_test, statut_loc="Actif")
    page = app_test.get(f"/locataires/{ID}/sortie").get_data(as_text=True)
    assert 'name="date_restitution"' in page
