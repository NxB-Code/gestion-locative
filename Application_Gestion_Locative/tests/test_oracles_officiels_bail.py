"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest

from db.revision_irl import (RefusGelDpe, calcul_ratio, calculer_revision,
                             calendrier_contractuel)
from services.depot_garantie import calculer_depot

@pytest.fixture(autouse=True)
def _horloge_interdite(monkeypatch):
    """Documentation retirée de la version publique."""
    import db.depot_garantie as dg
    import db.revision_irl as rev

    def _interdit(*args, **kwargs):
        raise AssertionError("lecture de l'horloge : passer la date en parametre")

    monkeypatch.setattr(rev, "aujourdhui", _interdit)
    monkeypatch.setattr(dg, "_aujourdhui", _interdit)

def test_temoin_l_horloge_est_bien_interdite():
    """Documentation retirée de la version publique."""
    import db.depot_garantie as dg
    import db.revision_irl as rev
    with pytest.raises(AssertionError, match="horloge"):
        rev.aujourdhui()
    with pytest.raises(AssertionError, match="horloge"):
        dg._aujourdhui()

def _semer_irl(db_path, *, entree, trimestre_ref, loyer, contrat, dpe="D"):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO societes(id_societe, nom_societe) VALUES ('S1', 'Societe fictive')")
    conn.execute("INSERT INTO biens(id_bien, id_societe, dpe_classe, surface_m2) "
                 "VALUES ('B1', 'S1', ?, 50)", (dpe,))
    conn.execute("INSERT INTO locataires(id_locataire, identite_complete, id_bien_affecte, "
                 "statut_locataire, date_entree_bail, loyer_hc_bail, loyer_hc_indexe, "
                 "trimestre_irl_ref, periodicite_revision) "
                 "VALUES ('L1', 'Locataire fictif', 'B1', 'Actif', ?, ?, ?, ?, 'Annuelle')",
                 (entree, loyer, loyer, trimestre_ref))
    conn.execute("INSERT INTO contrats_revision_irl VALUES (?,?,?,?,?,?,?,?,?,?)",
                 ("L1",) + tuple(contrat))
    conn.commit()
    conn.close()

def _calculer(db_path, jour):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return calculer_revision(conn, "L1", jour)
    finally:
        conn.close()

def _lire_serie(db_path, table):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(table).fetchall()
    finally:
        conn.close()

def test_b01_irl_service_public_600_euros_606_91_pur():
    """Documentation retirée de la version publique."""

    assert calcul_ratio(60000, "146.68", "148.37") == (60691, 1.15, False)

def test_b01_irl_service_public_chaine_complete(db_test):
    """Documentation retirée de la version publique."""
    _semer_irl(db_test, entree="2025-07-20", trimestre_ref="T2-2025", loyer=60000,
               contrat=(1, "continental", "T2", "2026-07-20", 2026, "2025-07-20",
                        "2026-07-20", "Bail fictif", "Notification fictive"))
    res = _calculer(db_test, date(2026, 9, 27))
    assert (res["irl_ref"], res["irl_nouveau"]) == ("146.68", "148.37")
    assert res["ancien_loyer"] == 60000
    assert res["nouveau_loyer"] == 60691
    assert res["variation_pct"] == 1.15
    assert res["trimestre_ref"] == "T2-2025"
    assert res["trimestre_nouveau"] == "T2-2026"
    assert res["date_effet"] == "2026-07-20"

def test_b02_irl_anil_500_euros_517_47():
    """Documentation retirée de la version publique."""

    assert calcul_ratio(50000, "133.93", "138.61")[0] == 51747

def test_b03_irl_anil_500_euros_517_48_la_source_tronque():
    """Documentation retirée de la version publique."""

    ecart = calcul_ratio(50000, "137.26", "142.06")[0] - 51748
    assert 0 <= ecart <= 1

SERIE_IRL_INSEE = {
    (2025, "T2"): ("2025-07-11", "146.68", "144.56", "145.27"),
    (2025, "T3"): ("2025-10-15", "145.77", "141.58", "142.97"),
    (2025, "T4"): ("2026-01-15", "145.78", "141.59", "142.98"),
    (2026, "T1"): ("2026-04-15", "146.60", "142.38", "143.78"),
    (2026, "T2"): ("2026-07-10", "148.37", "146.22", "146.94"),

    (2026, "T3"): ("2026-10-15", "148.06", "143.80", "145.21"),
}

def test_b04_serie_irl_t2_2025_a_t2_2026_identique_a_l_insee(db_test):
    """Documentation retirée de la version publique."""
    lues = _lire_serie(db_test, "SELECT territoire, trimestre, annee, valeur, publie_le "
                                "FROM series_irl_verifiees")
    base = {(t, q, a): (v, p) for t, q, a, v, p in lues}
    for (annee, trimestre), (publication, continental, corse, article73) in SERIE_IRL_INSEE.items():
        assert base[("continental", trimestre, annee)] == (continental, publication)
        assert base[("corse", trimestre, annee)] == (corse, publication)
        assert base[("article73", trimestre, annee)] == (article73, publication)

@pytest.mark.parametrize("premiere, jour, echeance_attendue", [
    (date(2025, 3, 13), date(2026, 3, 12), date(2025, 3, 13)),
    (date(2025, 3, 13), date(2026, 3, 13), date(2026, 3, 13)),
    (date(2025, 3, 13), date(2025, 6, 13), date(2025, 3, 13)),
    (date(2023, 6, 1), date(2024, 6, 1), date(2024, 6, 1)),
], ids=["dernier_jour_2026_03_12", "lendemain_2026_03_13", "demande_13_06_2025", "demande_01_06_2024"])
def test_b05_fenetre_d_un_an_calendrier_contractuel(premiere, jour, echeance_attendue):
    """Documentation retirée de la version publique."""
    assert calendrier_contractuel(premiere, jour)[1] == echeance_attendue

def test_b05_demande_anil_du_01_09_2023_chaine(db_test):
    """Documentation retirée de la version publique."""
    _semer_irl(db_test, entree="2022-06-01", trimestre_ref="T1-2022", loyer=50000,
               contrat=(1, "continental", "T1", "2023-06-01", 2023, "2022-06-01",
                        "2023-09-01", "Bail fictif", "Notification fictive"))
    res = _calculer(db_test, date(2023, 9, 1))
    assert (res["irl_ref"], res["irl_nouveau"]) == ("133.93", "138.61")
    assert res["nouveau_loyer"] == 51747
    assert res["echeance"] == "2023-06-01"
    assert res["date_effet"] == "2023-09-01"

def _gel(db_path, territoire, classe, date_regime):
    """Documentation retirée de la version publique."""
    _semer_irl(db_path, entree="2024-09-01", trimestre_ref="T2-2024", loyer=100000, dpe=classe,
               contrat=(1, territoire, "T2", "2025-09-01", 2025, date_regime,
                        "2026-09-15", "Bail fictif, clause 5", "Notification fictive"))
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE series_irl_verifiees SET valeur='100' "
                 "WHERE territoire=? AND trimestre='T2' AND annee=2025", (territoire,))
    conn.execute("INSERT OR REPLACE INTO series_irl_verifiees VALUES (?,'T2',2026,'96',"
                 "'2026-07-15','https://www.insee.fr/fixture',1)", (territoire,))
    conn.commit()
    conn.close()

@pytest.mark.parametrize("territoire, classe, date_regime, refuse", [
    ("continental", "F", "2024-09-01", True),
    ("continental", "F", "2023-06-01", True),
    ("continental", "G", "2022-06-01", False),
    ("corse", "G", "2024-09-01", True),
    ("corse", "G", "2023-06-01", True),
    ("article73", "F", "2024-09-01", True),
    ("article73", "F", "2023-06-01", False),

    ("continental", "F", "2022-08-23", False),
    ("continental", "F", "2022-08-24", True),
    ("corse", "G", "2022-08-23", False),
    ("corse", "G", "2022-08-24", True),

    ("article73", "F", "2024-06-30", False),
    ("article73", "F", "2024-07-02", True),
], ids=["metropole_f_2024", "metropole_f_2023", "metropole_g_2022_hors_gel", "corse_g_2024",
        "corse_g_2023", "outre_mer_f_2024", "outre_mer_f_2023_hors_gel",
        "metropole_f_23_08_2022_hors_gel", "metropole_f_24_08_2022_gele",
        "corse_g_23_08_2022_hors_gel", "corse_g_24_08_2022_gele",
        "outre_mer_f_30_06_2024_hors_gel", "outre_mer_f_02_07_2024_gele"])
def test_b06_gel_des_loyers_dpe_f_et_g(db_test, territoire, classe, date_regime, refuse):
    """Documentation retirée de la version publique."""
    _gel(db_test, territoire, "D", date_regime)
    assert _calculer(db_test, date(2026, 9, 27))["nouveau_loyer"] == 96000
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE biens SET dpe_classe=? WHERE id_bien='B1'", (classe,))
    conn.commit()
    conn.close()
    if refuse:
        with pytest.raises(RefusGelDpe, match="Indexation automatique refus"):
            _calculer(db_test, date(2026, 9, 27))
    else:
        assert _calculer(db_test, date(2026, 9, 27))["nouveau_loyer"] == 96000

def _semer_dg(db_path, *, loyer, depot):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('S1', 'Societe fictive')")
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2) "
                 "VALUES ('B1', 'S1', '1 rue Fictive', 40)")
    conn.execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, "
                 "statut_locataire, date_entree_bail, date_expiration_bail, loyer_hc_bail, "
                 "loyer_hc_indexe, charges_bail, depot_garantie) "
                 "VALUES ('L1', 'B1', 'Locataire fictif', 'Sorti', '2024-01-01', '2026-01-01', "
                 "?, ?, 0, ?)", (loyer, loyer, depot))
    conn.commit()
    conn.close()

def _restitution(cles, restitution, statut, depot):
    """Documentation retirée de la version publique."""
    return {"montant_dg": depot, "depot_initial": depot, "deductions": 0, "retenue_loyers": 0,
            "retenue_degradations": 0, "retenue_nettoyage": 0, "retenue_autres": 0,
            "presence_degradations": 0, "statut": statut,
            "date_remise_cles": cles, "date_restitution": restitution}

def _majoration(rest, depot, aujourd_hui):
    from db.depot_garantie import calculer_majoration_dg
    return calculer_majoration_dg("L1", rest, depot, aujourd_hui)

def test_b07_majoration_service_public_90_120_5_mois_150_pur():
    """Documentation retirée de la version publique."""
    from db.loyers import calculer_penalite_dg
    assert calculer_penalite_dg(date(2026, 1, 15), date(2026, 7, 1), 12000, edl_conforme=True) == 6000

def test_b07_majoration_service_public_90_120_5_mois_150_chaine(db_test):
    """Documentation retirée de la version publique."""
    _semer_dg(db_test, loyer=12000, depot=9000)
    res = _majoration(_restitution("2026-01-15", "2026-07-01", "Restitué", 9000), 9000,
                      date(2026, 10, 22))
    assert res["nb_mois"] == 5
    assert res["majoration"] == 6000
    assert res["net_restant_du"] == 9000
    assert res["total_a_restituer"] == 15000

@pytest.mark.parametrize("cles", ["2026-01-06", "2026-02-01", "2026-02-04"],
                         ids=["cles_06_01", "cles_01_02", "cles_04_02"])
def test_b08_adil_66_majoration_70_euros_au_5_mars(db_test, cles):
    """Documentation retirée de la version publique."""
    _semer_dg(db_test, loyer=70000, depot=80000)
    res = _majoration(_restitution(cles, "", "En cours", 80000), 80000, date(2026, 3, 5))
    assert (res["nb_mois"], res["majoration"]) == (1, 7000)

@pytest.mark.parametrize("cles, presence_degradations, mini, maxi", [
    ("2026-02-01", 0, date(2026, 2, 28), date(2026, 3, 1)),
    ("2026-02-01", 1, date(2026, 3, 31), date(2026, 4, 1)),
    ("2026-03-15", 0, date(2026, 4, 14), date(2026, 4, 15)),
    ("2026-03-15", 1, date(2026, 5, 14), date(2026, 5, 15)),
], ids=["edl_conforme_1_mois", "edl_non_conforme_2_mois", "edl_conforme_mi_mars", "edl_non_conforme_mi_mars"])
def test_b08_date_limite_de_restitution(db_test, cles, presence_degradations, mini, maxi):
    """Documentation retirée de la version publique."""
    _semer_dg(db_test, loyer=70000, depot=80000)
    rest = _restitution(cles, "", "En cours", 80000)
    rest["presence_degradations"] = presence_degradations
    res = _majoration(rest, 80000, date(2026, 6, 30))
    assert mini <= res["date_limite"] <= maxi

def test_b08_adil_66_majoration_70_euros_pur():
    """Documentation retirée de la version publique."""
    from db.loyers import calculer_penalite_dg
    assert calculer_penalite_dg(date(2026, 2, 1), date(2026, 3, 5), 70000, True) == 7000

@pytest.mark.parametrize("date_fin, edl_conforme, periodes", [
    (date(2026, 3, 15), True, 1),
    (date(2026, 3, 15), False, 0),
    (date(2026, 4, 15), False, 1),
    (date(2026, 4, 15), True, 2),
], ids=["conforme_mi_mars", "non_conforme_mi_mars", "non_conforme_mi_avril", "conforme_mi_avril"])
def test_b13_delai_un_mois_si_edl_conforme_deux_mois_sinon(date_fin, edl_conforme, periodes):
    """Documentation retirée de la version publique."""
    from db.loyers import compter_periodes_retard_dg
    assert compter_periodes_retard_dg(date(2026, 2, 1), date_fin, edl_conforme) == periodes

def test_b09_plafond_depot_logement_vide_un_mois():
    """Documentation retirée de la version publique."""
    assert calculer_depot("1", 60000, "Vide") == (1.0, 60000)
    for depasse in ("1.01", "2"):
        with pytest.raises(ValueError, match=r"\b1 mois\b"):
            calculer_depot(depasse, 60000, "Vide")

def test_b10_plafond_depot_logement_meuble_deux_mois():
    """Documentation retirée de la version publique."""
    assert calculer_depot("2", 60000, "Meublé") == (2.0, 120000)
    for depasse in ("2.01", "3"):
        with pytest.raises(ValueError, match=r"\b2 mois\b"):
            calculer_depot(depasse, 60000, "Meublé")

def test_b11_bail_mobilite_aucun_depot():
    """Documentation retirée de la version publique."""
    assert calculer_depot("0", 60000, "Mobilité") == (0.0, 0)
    for depasse in ("0.01", "1"):
        with pytest.raises(ValueError, match=r"\b0 mois\b"):
            calculer_depot(depasse, 60000, "Mobilité")

ILC_INSEE = {
    ("T4", 2018): "114.06", ("T1", 2019): "114.64",
    ("T1", 2020): "116.23", ("T4", 2020): "115.79",
    ("T1", 2021): "116.73", ("T4", 2021): "118.59",
    ("T1", 2022): "120.61", ("T4", 2022): "126.05",
    ("T1", 2023): "128.68", ("T4", 2023): "132.63",
    ("T1", 2024): "134.58", ("T4", 2024): "135.30",
    ("T1", 2025): "135.87", ("T4", 2025): "134.62",
    ("T1", 2026): "135.26", ("T2", 2026): "137.16",

    ("T2", 2018): "112.59",
    ("T2", 2020): "115.42", ("T3", 2020): "115.70",
    ("T2", 2021): "118.41", ("T3", 2021): "119.70",
    ("T2", 2022): "123.65", ("T3", 2022): "126.13",
    ("T2", 2023): "131.81", ("T3", 2023): "133.66",
    ("T2", 2024): "136.72", ("T3", 2024): "137.71",
    ("T2", 2025): "136.81", ("T3", 2025): "137.09",
}

def test_b16_serie_ilc_semee_identique_a_l_insee(db_test):
    """Documentation retirée de la version publique."""
    lignes = _lire_serie(db_test, "SELECT trimestre, annee, valeur, publie_le, numero_ir "
                                  "FROM series_ilc_verifiees WHERE indice='ILC'")
    base = {(q, a): (v, p, n) for q, a, v, p, n in lignes}
    for cle, valeur in ILC_INSEE.items():
        assert base[cle][0] == valeur, cle
    assert base[("T2", 2026)][1] == "2026-09-23"
    assert base[("T2", 2026)][2] == "227"

def test_b17_fenetre_du_plafonnement_pme_t2_2022_a_t1_2024():
    """Documentation retirée de la version publique."""
    from db.indexation_commerciale import FENETRE_PME, intervalle_touche_la_fenetre
    assert FENETRE_PME == ((2022, 2), (2024, 1))
    debut, fin = FENETRE_PME
    for trimestre in ((2022, 2), (2023, 2), (2023, 4), (2024, 1)):
        assert debut <= trimestre <= fin, trimestre
    assert not (debut <= (2024, 2) <= fin)
    assert not (debut <= (2022, 1) <= fin)
    assert intervalle_touche_la_fenetre((2022, 2)) is True
    assert intervalle_touche_la_fenetre((2024, 1)) is True
    assert intervalle_touche_la_fenetre((2022, 1)) is False
