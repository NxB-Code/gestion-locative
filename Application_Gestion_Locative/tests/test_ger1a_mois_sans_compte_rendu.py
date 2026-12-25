"""Documentation retirée de la version publique."""
from __future__ import annotations

import calendar
import re
import sqlite3
from datetime import date, timedelta

import pytest

from services import gestion_deleguee_synthese as svc

N = date.today().year - 1
ID_BIEN = "BIEN-S1"
MOIS_12 = ["01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12"]

def _mois(annee, *numeros):
    return [f"{annee}-{m}" for m in numeros]

def _ids(lignes):
    """Documentation retirée de la version publique."""
    return [p["id_versement"] for p in lignes] if isinstance(lignes, list) else lignes

def _tous_sauf(annee, *couverts):
    return [f"{annee}-{m}" for m in MOIS_12 if m not in couverts]

def _semer(db_path, versements, avec_bien=True):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    if avec_bien:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe, archive) "
            "VALUES ('SOC-T', 'SCI T.', 0)"
        )
        conn.execute(
            """
            INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2,
                               gestion_deleguee, gestionnaire_nom,
                               gestionnaire_commission_pct, archive)
            VALUES (?, 'SOC-T', 'Studio S1', 30.0, 1, 'Agence Z.', 6.0, 0)
            """,
            (ID_BIEN,),
        )
    for id_v, date_v, debut, fin in versements:
        conn.execute(
            """
            INSERT INTO versements_gestionnaire (
                id_versement, id_bien, date_versement, periode_debut, periode_fin,
                loyer_brut_encaisse, honoraires_gestionnaire, autres_retenues,
                montant_net_recu, gestionnaire_nom, pdf_cr_chemin, date_import
            ) VALUES (?, ?, ?, ?, ?, 61729, 0, 0, 61729, 'Agence Z.',
                      'uploads/cr_agence_z.pdf', '2026-01-01T10:00:00')
            """,
            (id_v, ID_BIEN, date_v, debut, fin),
        )
    conn.commit()
    conn.close()

class _FauxDate(date):
    """Documentation retirée de la version publique."""
    _aujourdhui = None

    @classmethod
    def today(cls):
        return cls._aujourdhui

def _synthese(monkeypatch, annee, today=None):
    """Documentation retirée de la version publique."""
    if today is None:
        return svc.calculer_synthese_par_bien(ID_BIEN, annee)
    try:
        return svc.calculer_synthese_par_bien(ID_BIEN, annee, today=today)
    except TypeError:
        _FauxDate._aujourdhui = today
        monkeypatch.setattr(svc, "date", _FauxDate)
        return svc.calculer_synthese_par_bien(ID_BIEN, annee)

def test_t4_periode_trimestre_versee_en_octobre_liste_exacte(db_test, monkeypatch):
    _semer(db_test, [("V-T4", f"{N}-10-05", f"{N}-07-01", f"{N}-09-30")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _mois(N, "01", "02", "03", "04", "05", "06", "10", "11", "12")
    assert s.get("nb_mois_manquants") == 9
    assert s.get("periodes_a_verifier") == []
    assert s.get("periodes_a_completer") == []

def test_t4_libelles_francais_exacts(db_test, monkeypatch):
    _semer(db_test, [("V-T4", f"{N}-10-05", f"{N}-07-01", f"{N}-09-30")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _mois(N, "01", "02", "03", "04", "05", "06", "10", "11", "12")
    assert s.get("mois_manquants_libelles") == [
        f"janvier {N}", f"février {N}", f"mars {N}", f"avril {N}", f"mai {N}",
        f"juin {N}", f"octobre {N}", f"novembre {N}", f"décembre {N}",
    ]

def test_libelles_des_douze_mois_sans_aucun_versement(db_test, monkeypatch):
    _semer(db_test, [])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N)
    assert s.get("mois_manquants_libelles") == [
        f"janvier {N}", f"février {N}", f"mars {N}", f"avril {N}", f"mai {N}",
        f"juin {N}", f"juillet {N}", f"août {N}", f"septembre {N}", f"octobre {N}",
        f"novembre {N}", f"décembre {N}",
    ]

def test_t4b_periode_fin_d_annee_versee_en_janvier(db_test, monkeypatch):
    _semer(db_test, [("V-T4B", f"{N + 1}-01-07", f"{N}-10-01", f"{N}-12-31")])
    s_n = _synthese(monkeypatch, N)
    assert s_n["mois_manquants"] == _mois(N, "01", "02", "03", "04", "05", "06", "07", "08", "09")

    assert s_n["nb_versements"] == 0
    assert s_n["net_recu"] == 0
    assert s_n["recettes_brutes"] == 0

def test_t4b_annee_suivante_janvier_manquant_et_totaux_inchanges(db_test, monkeypatch):
    _semer(db_test, [("V-T4B", f"{N + 1}-01-07", f"{N}-10-01", f"{N}-12-31")])
    s_n1 = _synthese(monkeypatch, N + 1, today=date(N + 1, 1, 31))
    assert s_n1["mois_manquants"] == _mois(N + 1, "01")
    assert s_n1["nb_versements"] == 1
    assert s_n1["net_recu"] == 61729
    assert s_n1["recettes_brutes"] == 61729

def test_t5_temoin_sans_periode_le_mois_de_versement_est_couvert(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-SANS", f"{N}-03-14", "", "")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N, "03")

def test_t5_temoin_periode_a_cheval_sur_deux_annees(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-CHEVAL", f"{N}-01-25", f"{N - 1}-11-01", f"{N}-01-31")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N, "01")

def test_t5_fin_avant_debut_aucun_mois_et_periode_a_verifier(db_test, monkeypatch):
    _semer(db_test, [("V-FINAVANT", f"{N}-06-10", f"{N}-06-01", f"{N}-05-31")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N)
    assert _ids(s.get("periodes_a_verifier")) == ["V-FINAVANT"]
    assert s.get("periodes_a_verifier")[0]["date_versement_affichee"] == f"10/06/{N}"
    assert s.get("periodes_a_completer") == []

def test_t5_debut_illisible_aucun_mois_et_periode_a_verifier(db_test, monkeypatch):
    _semer(db_test, [("V-ABC", f"{N}-04-15", "abc", f"{N}-04-30")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N)
    assert _ids(s.get("periodes_a_verifier")) == ["V-ABC"]
    assert s.get("periodes_a_completer") == []

def test_t5_date_a_huit_chiffres_est_illisible(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-8CH", f"{N}-06-05", f"{N}0501", f"{N}-05-31")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N)
    assert _ids(s.get("periodes_a_verifier")) == ["V-8CH"]

def test_t5_debut_seul_couvre_le_mois_du_bord_et_periode_a_completer(db_test, monkeypatch):
    _semer(db_test, [("V-DEBSEUL", f"{N}-06-20", f"{N}-05-01", "")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N, "05")
    assert _ids(s.get("periodes_a_completer")) == ["V-DEBSEUL"]
    assert s.get("periodes_a_completer")[0]["date_versement_affichee"] == f"20/06/{N}"
    assert s.get("periodes_a_verifier") == []

def test_t5_fin_seule_couvre_le_mois_du_bord_et_periode_a_completer(db_test, monkeypatch):
    _semer(db_test, [("V-FINSEULE", f"{N}-09-05", "", f"{N}-08-31")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N, "08")
    assert _ids(s.get("periodes_a_completer")) == ["V-FINSEULE"]
    assert s.get("periodes_a_verifier") == []

def test_t5_bord_seul_hors_de_l_annee_ne_couvre_rien_dans_l_annee(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-BORDHORS", f"{N}-02-10", f"{N - 1}-12-01", "")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N)
    assert _ids(s.get("periodes_a_completer")) == ["V-BORDHORS"]

def test_t5_bord_illisible_retenu_dans_deux_annees_ligne_dans_les_deux(db_test, monkeypatch):
    _semer(db_test, [("V-DEUXANS", f"{N + 1}-01-05", "abc", f"{N}-12-31")])
    s_n = _synthese(monkeypatch, N)
    assert s_n["mois_manquants"] == _tous_sauf(N)
    assert _ids(s_n.get("periodes_a_verifier")) == ["V-DEUXANS"]
    s_n1 = _synthese(monkeypatch, N + 1, today=date(N + 1, 12, 31))
    assert s_n1["mois_manquants"] == _tous_sauf(N + 1)
    assert _ids(s_n1.get("periodes_a_verifier")) == ["V-DEUXANS"]

def test_t5_valeur_brute_illisible_affichee_telle_quelle(db_test, monkeypatch):
    _semer(db_test, [("V-BRUT", "date-a-revoir", f"{N}-03-01", f"{N}-02-01")])
    s = _synthese(monkeypatch, N)

    assert s["mois_manquants"] == _tous_sauf(N)
    assert _ids(s.get("periodes_a_verifier")) == ["V-BRUT"]
    assert s.get("periodes_a_verifier")[0]["date_versement_affichee"] == "date-a-revoir"

def test_bord_periode_d_un_jour_au_premier_janvier(db_test, monkeypatch):
    _semer(db_test, [("V-1J", f"{N}-01-05", f"{N}-01-01", f"{N}-01-01")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N, "01")

def test_bord_periode_31_decembre_au_premier_janvier(db_test, monkeypatch):
    _semer(db_test, [("V-CHEV2", f"{N + 1}-01-05", f"{N}-12-31", f"{N + 1}-01-01")])
    s_n = _synthese(monkeypatch, N)
    assert s_n["mois_manquants"] == _tous_sauf(N, "12")
    s_n1 = _synthese(monkeypatch, N + 1, today=date(N + 1, 12, 31))
    assert s_n1["mois_manquants"] == _tous_sauf(N + 1, "01")

def test_bord_periode_finissant_le_premier_janvier(db_test, monkeypatch):
    _semer(db_test, [("V-FIN0101", f"{N}-01-03", f"{N - 1}-12-01", f"{N}-01-01")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N, "01")

def test_bord_periode_commencant_le_31_decembre(db_test, monkeypatch):
    _semer(db_test, [("V-DEB3112", f"{N + 1}-02-05", f"{N}-12-31", f"{N + 1}-01-31")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N, "12")

def test_date_de_versement_ne_couvre_rien_quand_la_periode_est_complete(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-AVRMAI", f"{N}-06-10", f"{N}-04-01", f"{N}-05-31")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N, "04", "05")

def _figer_aujourdhui(monkeypatch, jour):
    """Documentation retirée de la version publique."""
    _FauxDate._aujourdhui = jour
    monkeypatch.setattr(svc, "date", _FauxDate)

def _mois_par_chemin(chemin, annee):
    """Documentation retirée de la version publique."""
    if chemin == "synthese_par_bien":
        return svc.calculer_synthese_par_bien(ID_BIEN, annee)["mois_manquants"]
    synth = svc.construire_synthese_annuelle(annee)
    return synth["biens_delegues"][0]["synthese"]["mois_manquants"]

CHEMINS = ["synthese_par_bien", "synthese_annuelle"]

@pytest.mark.parametrize("chemin", CHEMINS)
def test_today_par_defaut_milieu_d_annee_janvier_a_juin_exactement(db_test, monkeypatch, chemin):
    """Documentation retirée de la version publique."""
    A = N + 1
    _semer(db_test, [])
    _figer_aujourdhui(monkeypatch, date(A, 6, 15))
    assert _mois_par_chemin(chemin, A) == _mois(A, "01", "02", "03", "04", "05", "06")
    assert _mois_par_chemin(chemin, A - 1) == _tous_sauf(A - 1)
    assert _mois_par_chemin(chemin, A + 1) == []

@pytest.mark.parametrize("chemin", CHEMINS)
def test_today_par_defaut_en_decembre_douze_mois_verifies(db_test, monkeypatch, chemin):
    """Documentation retirée de la version publique."""
    A = N + 1
    _semer(db_test, [])
    _figer_aujourdhui(monkeypatch, date(A, 12, 15))
    assert _mois_par_chemin(chemin, A) == _tous_sauf(A)

@pytest.mark.parametrize("chemin", CHEMINS)
def test_today_par_defaut_en_janvier_seul_janvier_puis_annee_precedente_complete(db_test, monkeypatch, chemin):
    """Documentation retirée de la version publique."""
    A = N + 1
    _semer(db_test, [])
    _figer_aujourdhui(monkeypatch, date(A, 1, 5))
    assert _mois_par_chemin(chemin, A) == _mois(A, "01")
    assert _mois_par_chemin(chemin, A - 1) == _tous_sauf(A - 1)

def test_today_au_premier_janvier_seul_janvier_est_verifie(db_test, monkeypatch):
    _semer(db_test, [])
    s = _synthese(monkeypatch, N + 1, today=date(N + 1, 1, 1))
    assert s["mois_manquants"] == _mois(N + 1, "01")

def test_today_29_fevrier_annee_bissextile_janvier_et_fevrier(db_test, monkeypatch):
    bissextile = next(a for a in range(date.today().year, date.today().year + 9) if calendar.isleap(a))
    _semer(db_test, [])
    s = _synthese(monkeypatch, bissextile, today=date(bissextile, 2, 29))
    assert s["mois_manquants"] == _mois(bissextile, "01", "02")

def test_today_31_decembre_douze_mois_verifies(db_test, monkeypatch):
    _semer(db_test, [])
    s = _synthese(monkeypatch, N + 1, today=date(N + 1, 12, 31))
    assert s["mois_manquants"] == _tous_sauf(N + 1)

def test_annee_future_aucun_mois_a_verifier(db_test, monkeypatch):
    _semer(db_test, [])
    s = _synthese(monkeypatch, N + 3, today=date(N + 1, 6, 15))
    assert s["mois_manquants"] == []

def test_construire_synthese_annuelle_transmet_today(db_test, monkeypatch):
    _semer(db_test, [])
    try:
        synth = svc.construire_synthese_annuelle(N + 1, today=date(N + 1, 1, 1))
    except TypeError:
        _FauxDate._aujourdhui = date(N + 1, 1, 1)
        monkeypatch.setattr(svc, "date", _FauxDate)
        synth = svc.construire_synthese_annuelle(N + 1)
    item = synth["biens_delegues"][0]
    assert item["synthese"]["mois_manquants"] == _mois(N + 1, "01")
    assert synth["totaux_societe"]["nb_mois_manquants"] == 1

CAS_T6 = [
    (59, "success", "Récent (59 jours)"),
    (60, "warning", "À relancer (60 jours sans compte rendu)"),
    (61, "warning", "À relancer (61 jours sans compte rendu)"),
    (89, "warning", "À relancer (89 jours sans compte rendu)"),
    (90, "danger", "Critique (90 jours sans compte rendu)"),
    (91, "danger", "Critique (91 jours sans compte rendu)"),
]

@pytest.mark.parametrize("jours,couleur,_libelle", CAS_T6)
def test_t6_couleurs_des_seuils_inchangees(db_test, jours, couleur, _libelle):
    """Documentation retirée de la version publique."""
    aujourdhui = date.today()
    _semer(db_test, [("V-T6", (aujourdhui - timedelta(days=jours)).isoformat(), "", "")])
    st = svc._statut_dernier_crg(ID_BIEN, today=aujourdhui)
    assert st["jours_depuis"] == jours
    assert st["couleur"] == couleur

@pytest.mark.parametrize("jours,couleur,libelle", CAS_T6)
def test_t6_libelles_sans_sigle_et_exacts(db_test, jours, couleur, libelle):
    aujourdhui = date.today()
    _semer(db_test, [("V-T6", (aujourdhui - timedelta(days=jours)).isoformat(), "", "")])
    st = svc._statut_dernier_crg(ID_BIEN, today=aujourdhui)
    assert st["libelle"] == libelle
    assert "CRG" not in st["libelle"]

def test_t6_libelles_des_cas_particuliers(db_test):
    aujourdhui = date.today()
    _semer(db_test, [])
    assert svc._statut_dernier_crg(ID_BIEN, today=aujourdhui)["libelle"] == "Aucun compte rendu"

def test_t6_date_illisible_et_date_a_venir(db_test):
    aujourdhui = date.today()
    _semer(db_test, [("V-ILL", "xx", "", "")])
    assert svc._statut_dernier_crg(ID_BIEN, today=aujourdhui)["libelle"] == "Date du dernier compte rendu à vérifier"
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE versements_gestionnaire SET date_versement = ?",
                 ((aujourdhui + timedelta(days=3)).isoformat(),))
    conn.commit()
    conn.close()
    st = svc._statut_dernier_crg(ID_BIEN, today=aujourdhui)
    assert st["libelle"] == "Récent (date à venir)"
    assert st["couleur"] == "success"

def test_page_rendue_libelles_et_lignes_de_periode(db_test, monkeypatch):
    from app import app as flask_app
    from db import core as db_core
    import database

    aujourdhui = date.today()
    _semer(db_test, [

        ("V-TRIM", f"{N}-10-05", f"{N}-07-01", f"{N}-09-30"),

        ("V-VERIF", f"{N}-06-10", f"{N}-06-01", f"{N}-05-31"),

        ("V-RECENT", aujourdhui.isoformat(), aujourdhui.isoformat(), aujourdhui.isoformat()),
    ])
    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    flask_app.config["WTF_CSRF_ENABLED"] = False
    flask_app.config["TESTING"] = True
    client = flask_app.test_client()

    resp = client.get(f"/gestion-deleguee?annee={N}")
    assert resp.status_code == 200, resp.get_data(as_text=True)[:500]
    body = resp.get_data(as_text=True)

    assert "Studio S1" in body

    assert (
        f"9 mois sans compte rendu de gérance : janvier {N}, février {N}, mars {N}, "
        f"avril {N}, mai {N}, juin {N}, octobre {N}, novembre {N}, décembre {N}."
    ) in body
    assert "Tous les mois de l'année sont examinés, y compris ceux d'avant le début du mandat." in body
    assert "Ce n'est pas un impayé du locataire." in body

    assert f"Période à vérifier : compte rendu versé le 10/06/{N}" in body
    assert "/gestion-deleguee/versement/V-VERIF/modifier" in body
    assert "Période à compléter" not in body

    assert "Dernier compte rendu :" in body
    assert "Aucune alerte de gestion déléguée." in body
    assert "CRG" not in body
    assert "[bien_delegue_sans_crg_recent]" not in body
    assert "loyer_brut_encaisse" not in body
    assert "montant_net_recu" not in body
    assert "Pas d'export CSV" not in body
    assert "Montants en euros, selon les comptes rendus de l'agence." in body
    assert "Synthèse annuelle" in body
    assert "Mois sans compte rendu" in body
    assert "1 bien(s) délégué(s) — 9 mois sans compte rendu" in body
    assert "TOTAL societe" not in body
    assert "Total de la société" in body

ID_BIEN2 = "BIEN-S2"

def _semer_bien2(db_path, versements, commission=12.5):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2,
                           gestion_deleguee, gestionnaire_nom,
                           gestionnaire_commission_pct, archive)
        VALUES (?, 'SOC-T', 'Studio S2', 25.0, 1, 'Agence Z.', ?, 0)
        """,
        (ID_BIEN2, commission),
    )
    for id_v, date_v, debut, fin in versements:
        conn.execute(
            """
            INSERT INTO versements_gestionnaire (
                id_versement, id_bien, date_versement, periode_debut, periode_fin,
                loyer_brut_encaisse, honoraires_gestionnaire, autres_retenues,
                montant_net_recu, gestionnaire_nom, pdf_cr_chemin, date_import
            ) VALUES (?, ?, ?, ?, ?, 40000, 0, 0, 40000, 'Agence Z.',
                      'uploads/cr_agence_z.pdf', '2026-01-01T10:00:00')
            """,
            (id_v, ID_BIEN2, date_v, debut, fin),
        )
    conn.commit()
    conn.close()

def _client(monkeypatch, db_test):
    """Documentation retirée de la version publique."""
    from app import app as flask_app
    from db import core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    flask_app.config["WTF_CSRF_ENABLED"] = False
    flask_app.config["TESTING"] = True
    monkeypatch.setitem(flask_app.config, "PROPAGATE_EXCEPTIONS", False)
    return flask_app.test_client()

def _page(client, annee):
    resp = client.get(f"/gestion-deleguee?annee={annee}")
    assert resp.status_code == 200, resp.get_data(as_text=True)[:300]
    return resp.get_data(as_text=True)

def _plat(texte):
    """Documentation retirée de la version publique."""
    return " ".join(texte.split())

def test_annee_des_tests_calculee_jamais_un_litteral():
    """Documentation retirée de la version publique."""
    import ast
    from pathlib import Path

    assert N == date.today().year - 1
    arbre = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    entiers = [
        n.value for n in ast.walk(arbre)
        if isinstance(n, ast.Constant) and type(n.value) is int
        and len(str(n.value)) == 4 and str(n.value)[:2] in ("19", "20")
    ]
    assert entiers == []

def test_date_de_versement_avec_heure_lue_sur_ses_10_premiers_caracteres(db_test, monkeypatch):
    _semer(db_test, [("V-HEURE", f"{N}-03-14 10:00:00", "", "")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N, "03")

def test_date_de_versement_avec_heure_affichee_en_jj_mm_aaaa_dans_la_ligne(db_test, monkeypatch):
    _semer(db_test, [("V-HEUREL", f"{N}-03-14 10:00:00", f"{N}-05-01", "")])
    s = _synthese(monkeypatch, N)
    assert _ids(s.get("periodes_a_completer")) == ["V-HEUREL"]
    assert s.get("periodes_a_completer")[0]["date_versement_affichee"] == f"14/03/{N}"

def test_date_heure_du_dernier_compte_rendu_lue_sur_ses_10_premiers_caracteres(db_test):
    """Documentation retirée de la version publique."""
    aujourdhui = date.today()
    veille = aujourdhui - timedelta(days=3)
    _semer(db_test, [("V-STH", f"{veille.isoformat()} 10:00:00", "", "")])
    st = svc._statut_dernier_crg(ID_BIEN, today=aujourdhui)
    assert st["jours_depuis"] == 3
    assert st["libelle"] == "Récent (3 jours)"
    assert st["date_dernier"] == veille.isoformat()

def test_seuls_none_et_chaine_vide_sont_des_bords_vides(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-NONE", f"{N}-07-10", None, None), ("V-VIDE", f"{N}-09-10", "", "")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N, "07", "09")
    assert s.get("periodes_a_verifier") == []
    assert s.get("periodes_a_completer") == []

def test_ligne_a_completer_dans_les_deux_annees(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-ACOMPL", f"{N + 1}-01-05", f"{N}-12-01", "")])
    s_n = _synthese(monkeypatch, N)
    assert s_n["mois_manquants"] == _tous_sauf(N, "12")
    assert _ids(s_n.get("periodes_a_completer")) == ["V-ACOMPL"]
    s_n1 = _synthese(monkeypatch, N + 1, today=date(N + 1, 12, 31))
    assert s_n1["mois_manquants"] == _tous_sauf(N + 1)
    assert _ids(s_n1.get("periodes_a_completer")) == ["V-ACOMPL"]
    assert s_n1.get("periodes_a_verifier") == []

def test_page_lignes_a_completer_dans_chaque_annee_ou_le_versement_est_retenu(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-DEUX", f"{N + 1}-01-05", f"{N}-12-01", "")])
    client = _client(monkeypatch, db_test)
    for annee in (N, N + 1):
        plat = _plat(_page(client, annee))
        assert f"Période à compléter : compte rendu versé le 05/01/{N + 1}" in plat, annee

def test_page_lignes_a_verifier_dans_chaque_annee_ou_le_versement_est_retenu(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-DEUXV", f"{N + 1}-01-05", "abc", f"{N}-12-31")])
    client = _client(monkeypatch, db_test)
    for annee in (N, N + 1):
        plat = _plat(_page(client, annee))
        assert f"Période à vérifier : compte rendu versé le 05/01/{N + 1}" in plat, annee

def test_page_ligne_periode_a_completer_seule_et_encadre_des_mois(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-DEBSEUL", f"{N}-06-20", f"{N}-05-01", "")])
    body = _page(_client(monkeypatch, db_test), N)
    plat = _plat(body)
    assert f"Période à compléter : compte rendu versé le 20/06/{N} (une seule date de période)." in plat
    assert "/gestion-deleguee/versement/V-DEBSEUL/modifier" in body
    assert "Compléter</a>" in body
    assert "Période à vérifier" not in body
    onze = ["janvier", "février", "mars", "avril", "juin", "juillet", "août",
            "septembre", "octobre", "novembre", "décembre"]
    assert f"11 mois sans compte rendu de gérance : {', '.join(f'{m} {N}' for m in onze)}." in plat

def test_page_colonne_du_tableau_nombre_et_info_bulle(db_test, monkeypatch):
    _semer(db_test, [
        ("V-TRIM", f"{N}-10-05", f"{N}-07-01", f"{N}-09-30"),
        ("V-VERIF", f"{N}-06-10", f"{N}-06-01", f"{N}-05-31"),
    ])
    body = _page(_client(monkeypatch, db_test), N)
    m = re.search(r'<span class="badge bg-warning text-dark"\s+title="([^"]*)">\s*(\d+)\s*</span>', body)
    assert m, "badge de la colonne « Mois sans compte rendu » absent"
    assert m.group(1) == (
        f"janvier {N}, février {N}, mars {N}, avril {N}, mai {N}, juin {N}, "
        f"octobre {N}, novembre {N}, décembre {N}"
    )
    assert m.group(2) == "9"

def test_page_avec_alerte_rendue_badge_sans_sigle_ni_code_interne(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    vieux = date.today() - timedelta(days=61)
    _semer(db_test, [("V-VIEUX", vieux.isoformat(), "", "")])
    body = _page(_client(monkeypatch, db_test), N)
    assert "1 alerte(s) de gestion déléguée" in body
    assert ">avertissement</span>" in body
    assert "À relancer (61 jours sans compte rendu)" in body
    assert re.search(r'border ms-1">\s*Compte rendu\s*</span>', body)
    assert not re.search(r'border ms-1">\s*CRG\s*</span>', body)
    assert "bien_delegue_sans_crg_recent" not in body

def test_deux_biens_les_versements_d_un_bien_ne_couvrent_pas_l_autre(db_test, monkeypatch):
    _semer(db_test, [("V-S1", f"{N}-10-05", f"{N}-07-01", f"{N}-09-30")])
    _semer_bien2(db_test, [
        ("V-S2-ANNEE", f"{N}-12-20", f"{N}-01-01", f"{N}-12-31"),
        ("V-S2-ABC", f"{N}-05-05", "abc", f"{N}-05-31"),
    ])
    s1 = svc.calculer_synthese_par_bien(ID_BIEN, N)
    s2 = svc.calculer_synthese_par_bien(ID_BIEN2, N)
    assert s1["mois_manquants"] == _mois(N, "01", "02", "03", "04", "05", "06", "10", "11", "12")
    assert s1["periodes_a_verifier"] == []
    assert s1["periodes_a_completer"] == []
    assert s1["nb_versements"] == 1
    assert s2["mois_manquants"] == []
    assert _ids(s2["periodes_a_verifier"]) == ["V-S2-ABC"]
    assert s2["nb_versements"] == 2

@pytest.mark.parametrize("annee", ["-5", "0", "10000", "99999999999999999999"])
def test_p1_annee_hors_plage_la_page_repond_200_sans_mois_inventes(db_test, monkeypatch, annee):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-P1", f"{N}-03-14", "", "")])

    _FauxDate._aujourdhui = date(N + 1, 6, 15)
    monkeypatch.setattr("routes.flux.date", _FauxDate)
    monkeypatch.setattr(svc, "date", _FauxDate)
    client = _client(monkeypatch, db_test)
    resp = client.get(f"/gestion-deleguee?annee={annee}")
    assert resp.status_code == 200, resp.status_code
    corps = resp.get_data(as_text=True)
    assert "Studio S1" in corps
    assert "Année invalide. Saisissez une valeur entre 1990 et 2099." in corps
    assert f'option value="{N + 1}" selected' in corps
    assert f"janvier {annee}" not in corps
    assert f"Synthèse annuelle {annee}" not in corps

@pytest.mark.parametrize("brut", ["20250501", "2025-13-45", "2025/05/01", "abc"])
def test_p2_date_illisible_du_dernier_compte_rendu_a_verifier(db_test, brut):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-P2", brut, "", "")])
    st = svc._statut_dernier_crg(ID_BIEN, today=date.today())
    assert st["libelle"] == "Date du dernier compte rendu à vérifier"
    assert st["couleur"] == "secondary"
    assert st["jours_depuis"] is None
    assert st["date_dernier"] == brut

def test_p3_date_entouree_d_espaces_est_illisible_ligne_a_verifier(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-ESP", f"{N}-06-05", f" {N}-05-01 ", f"{N}-05-31")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N)
    assert _ids(s.get("periodes_a_verifier")) == ["V-ESP"]
    assert s.get("periodes_a_completer") == []

def test_p3_bord_de_blancs_seuls_est_illisible_et_non_vide(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-BLANC", f"{N}-06-05", "   ", f"{N}-05-31")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N)
    assert _ids(s.get("periodes_a_verifier")) == ["V-BLANC"]
    assert s.get("periodes_a_completer") == []

def test_p3_deux_bords_de_blancs_ne_valent_pas_sans_periode(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-2BL", f"{N}-06-05", "   ", "  ")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N)
    assert _ids(s.get("periodes_a_verifier")) == ["V-2BL"]

def test_p4_date_de_versement_vide_ou_de_blancs_affichee_vide_par_le_service(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, [("V-DVIDE", "", f"{N}-03-01", ""), ("V-DBL", "   ", f"{N}-04-01", "")])
    s = _synthese(monkeypatch, N)
    assert s["mois_manquants"] == _tous_sauf(N, "03", "04")
    lignes = {p["id_versement"]: p["date_versement_affichee"] for p in s.get("periodes_a_completer")}
    assert lignes == {"V-DVIDE": "", "V-DBL": ""}

def test_p4_ligne_de_periode_page_date_vide_et_date_illisible(db_test, monkeypatch):
    _semer(db_test, [
        ("V-DVIDE", "", f"{N}-03-01", ""),
        ("V-DVIDE2", "", "abc", f"{N}-02-28"),
        ("V-DBRUTE", f"{N}-13-45", f"{N}-03-01", ""),
    ])
    body = _plat(_page(_client(monkeypatch, db_test), N))
    assert "Période à compléter : compte rendu sans date de versement (une seule date de période)." in body
    assert "Période à vérifier : compte rendu sans date de versement (dates illisibles, ou fin avant le début)." in body
    assert f"Période à compléter : compte rendu versé le {N}-13-45 (une seule date de période)." in body
    assert "versé le (" not in body
    assert "versé le )" not in body

@pytest.mark.parametrize("jours,libelle", [
    (0, "Récent (0 jour)"),
    (1, "Récent (1 jour)"),
    (2, "Récent (2 jours)"),
])
def test_p5_jours_au_singulier_pour_zero_et_un(db_test, jours, libelle):
    """Documentation retirée de la version publique."""
    aujourdhui = date.today()
    _semer(db_test, [("V-P5", (aujourdhui - timedelta(days=jours)).isoformat(), "", "")])
    st = svc._statut_dernier_crg(ID_BIEN, today=aujourdhui)
    assert st["jours_depuis"] == jours
    assert st["libelle"] == libelle

def test_p6_date_dernier_affichee_en_jj_mm_aaaa_et_cle_ancienne_inchangee(db_test):
    """Documentation retirée de la version publique."""
    aujourdhui = date.today()
    d = aujourdhui - timedelta(days=10)
    _semer(db_test, [("V-P6", d.isoformat(), "", "")])
    st = svc._statut_dernier_crg(ID_BIEN, today=aujourdhui)
    assert st.get("date_dernier_affichee") == d.strftime("%d/%m/%Y")
    assert st["date_dernier"] == d.isoformat()

def test_p6_date_dernier_affichee_date_heure(db_test):
    aujourdhui = date.today()
    d = aujourdhui - timedelta(days=10)
    _semer(db_test, [("V-P6H", f"{d.isoformat()} 08:30:00", "", "")])
    st = svc._statut_dernier_crg(ID_BIEN, today=aujourdhui)
    assert st.get("date_dernier_affichee") == d.strftime("%d/%m/%Y")

def test_p6_date_dernier_affichee_illisible_valeur_brute(db_test):
    _semer(db_test, [("V-P6X", "20250501", "", "")])
    st = svc._statut_dernier_crg(ID_BIEN, today=date.today())
    assert st.get("date_dernier_affichee") == "20250501"

def test_p6_date_dernier_affichee_aucun_versement_vide(db_test):
    _semer(db_test, [])
    st = svc._statut_dernier_crg(ID_BIEN, today=date.today())
    assert st.get("date_dernier_affichee") == ""
    assert st["date_dernier"] == ""

def test_p6_p7_page_date_en_jj_mm_aaaa_et_commission_a_virgule(db_test, monkeypatch):
    vieux = date.today() - timedelta(days=61)
    _semer(db_test, [("V-VIEUX", vieux.isoformat(), "", "")])
    _semer_bien2(db_test, [], commission=12.5)
    body = _page(_client(monkeypatch, db_test), N)

    assert "À relancer (61 jours sans compte rendu)" in body

    assert re.search(r"Commission :</strong>\s*6,00 %", body)
    assert re.search(r"Commission :</strong>\s*12,50 %", body)
    assert "6.00 %" not in body
    assert "12.50 %" not in body

    m = re.search(r"Dernier compte rendu :</strong>\s*(\S+)", body)
    assert m and m.group(1) == vieux.strftime("%d/%m/%Y")
    assert vieux.isoformat() not in body
