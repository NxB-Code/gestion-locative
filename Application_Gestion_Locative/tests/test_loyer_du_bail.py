"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest

from db.loyer_du_bail import (appliquer_renouvellements_echus, fiche_pour_mois, lire_phrase_des_charges,
                              phrase_des_charges)
from db.loyers import get_montants_appel_locataire
from services.refus_metier import RefusMetier

LOC = "loc_ldb"
AVANT, APRES = (75000, 6000), (80000, 7000)

@pytest.fixture
def base(db_test):
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_ldb', 'SCI LDB', 0)")
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                 "VALUES ('bien_ldb', 'soc_ldb', 'Adresse fictive A', 40.0, 0), ('bien_2', 'soc_ldb', 'Adresse fictive B', 40.0, 0)")
    conn.commit()
    yield conn
    conn.close()

def _inserer(conn, table, colonnes):
    conn.execute(f"INSERT INTO {table} (" + ",".join(colonnes) + ") VALUES (" + ",".join("?" * len(colonnes)) + ")",
                 list(colonnes.values()))
    conn.commit()

def _locataire(conn, ident=LOC, **autres):
    """Documentation retirée de la version publique."""
    _inserer(conn, "locataires", {**dict(
        id_locataire=ident, identite_complete="Locataire fictif " + ident, id_bien_affecte="bien_ldb",
        date_entree_bail="2023-07-01", date_expiration_bail="2026-06-30", statut_locataire="Actif", archive=0,
        loyer_hc_bail=70000, loyer_hc_indexe=75000, charges_bail=5000, charges_actuelles=6000), **autres})

def _bail(conn, ident=LOC, debut="2026-07-01", loyer=80000, charges=7000, fin="2029-06-30", **autres):
    _inserer(conn, "baux", {**dict(
        id_locataire=ident, version=2, type_bail="Renouvellement", statut="Signé", date_generation="2026-05-01",
        date_debut=debut, date_fin=fin, loyer_hc_bail=loyer, charges_bail=charges), **autres})

def _fiche(conn, ident=LOC):
    curseur = conn.execute("SELECT * FROM locataires WHERE id_locataire = ?", (ident,))
    return dict(zip([c[0] for c in curseur.description], curseur.fetchone()))

def _appel(conn, mois, ident=LOC):
    return get_montants_appel_locataire(fiche_pour_mois(conn, _fiche(conn, ident), mois))

def _historique(conn, ident=LOC):
    return conn.execute("SELECT date_revision, ancien_loyer, nouveau_loyer, indice, notes FROM historique_revisions "
                        "WHERE id_locataire = ? ORDER BY id_revision", (ident,)).fetchall()

def test_effet_le_premier_du_mois(base):
    _locataire(base)
    _bail(base)
    assert _appel(base, "2026-06") == AVANT and _appel(base, "2026-07") == APRES
    assert fiche_pour_mois(base, _fiche(base), "2026-07")["date_expiration_bail"] == "2029-06-30"

def test_effet_en_cours_de_mois_compte_du_mois_suivant(base):
    _locataire(base)
    _bail(base, debut="2026-07-15")
    assert _appel(base, "2026-07") == AVANT and _appel(base, "2026-08") == APRES
    appliquer_renouvellements_echus(base, date(2026, 7, 20))
    assert _fiche(base)["loyer_hc_indexe"] == 80000
    assert _appel(base, "2026-07") == AVANT and _appel(base, "2026-08") == APRES

@pytest.mark.parametrize("fin_avant,mois_avant", [("2026-07-14", "2026-06"), ("2026-06-30", "2026-06")])
def test_mois_a_cheval_sur_deux_baux_du_en_entier(base, fin_avant, mois_avant):
    """Documentation retirée de la version publique."""
    from db.gestion import analyser_fin_bail
    from db.loyers import calculer_prorata_loyer
    _locataire(base, date_expiration_bail=fin_avant, renouvellement_tacite=0)
    _bail(base, debut="2026-07-15")
    for ecrits in (0, 1):
        assert len(_historique(base)) == ecrits
        juillet = fiche_pour_mois(base, _fiche(base), "2026-07")
        assert get_montants_appel_locataire(juillet) == AVANT
        assert analyser_fin_bail(juillet, avec_points=False)["fin"] == "2029-06-30"
        assert calculer_prorata_loyer(juillet, "2026-07") == {"appliquer": False}
        juin = fiche_pour_mois(base, _fiche(base), mois_avant)
        assert get_montants_appel_locataire(juin) == AVANT and juin["date_expiration_bail"] == fin_avant
        assert fiche_pour_mois(base, _fiche(base), "2026-08")["date_expiration_bail"] == "2029-06-30"
        appliquer_renouvellements_echus(base, date(2026, 7, 20))
        base.commit()

def test_deux_renouvellements_ecrits_la_fin_est_celle_du_bail_commence(base):
    _locataire(base, renouvellement_tacite=0)
    _bail(base, debut="2026-07-15", fin="2027-07-14")
    _bail(base, debut="2027-07-15", loyer=90000, charges=8000, fin="2030-07-14", version=3)
    mois = {"2026-06": "2026-06-30", "2026-07": "2027-07-14", "2027-06": "2027-07-14", "2027-07": "2030-07-14"}
    lues = [{m: fiche_pour_mois(base, _fiche(base), m)["date_expiration_bail"] for m in mois}]
    appliquer_renouvellements_echus(base, date(2027, 8, 1))
    lues.append({m: fiche_pour_mois(base, _fiche(base), m)["date_expiration_bail"] for m in mois})
    assert lues == [mois, mois]

def test_effet_futur_rien_n_est_ecrit(base):
    _locataire(base)
    _bail(base)
    avant = _fiche(base)
    assert appliquer_renouvellements_echus(base, date(2026, 6, 30)) == []
    assert _fiche(base) == avant and _historique(base) == []

@pytest.mark.parametrize("colonne,valeur", [("statut", "Brouillon"), ("date_generation", ""),
                                            ("type_bail", "Nouveau"), ("date_debut", "")])
def test_bail_non_pris_en_compte(base, colonne, valeur):
    _locataire(base)
    _bail(base, **({} if colonne == "date_debut" else {colonne: valeur}))
    if colonne == "date_debut":
        base.execute("UPDATE baux SET date_debut = '', date_fin = ''")
    fiche = _fiche(base)
    assert fiche_pour_mois(base, fiche, "2026-09") == fiche
    assert appliquer_renouvellements_echus(base, date(2026, 9, 1)) == []
    assert _fiche(base) == fiche

def test_ecriture_a_la_date_d_effet(base):
    _locataire(base)
    _bail(base)
    rendu = appliquer_renouvellements_echus(base, date(2026, 7, 1))
    assert rendu == [{"id_locataire": LOC, "identite_complete": "Locataire fictif " + LOC, "date_effet": "2026-07-01",
                      "ancien_loyer": 75000, "nouveau_loyer": 80000}]
    fiche = _fiche(base)
    assert [fiche[c] for c in ("loyer_hc_bail", "loyer_hc_indexe", "charges_bail", "charges_actuelles",
                               "date_expiration_bail", "date_dernier_renouvellement")] == [
        80000, 80000, 7000, 7000, "2029-06-30", "2026-07-01"]
    [ligne] = _historique(base)
    assert ligne[:4] == ("2026-07-01", 75000, 80000, "Renouvellement")
    assert lire_phrase_des_charges(ligne[4]) == (6000, 7000, "2026-06-30")
    ancienne = fiche_pour_mois(base, fiche, "2026-06")
    assert get_montants_appel_locataire(ancienne) == AVANT and ancienne["date_expiration_bail"] == "2026-06-30"

@pytest.mark.parametrize("debut", ["2026-07-01", "2026-07-15"])
def test_meme_montant_par_mois_avant_et_apres_l_ecriture(base, debut):
    _locataire(base)
    _bail(base, debut=debut)
    mois = ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09"]
    avant = [_appel(base, m) for m in mois]
    assert avant[0] == AVANT and avant[-1] == APRES
    assert len(appliquer_renouvellements_echus(base, date(2026, 8, 1))) == 1
    assert [_appel(base, m) for m in mois] == avant

def test_second_appel_n_ecrit_rien(base):
    _locataire(base)
    _bail(base)
    appliquer_renouvellements_echus(base, date(2026, 7, 1))
    fiche, changements = _fiche(base), base.total_changes
    assert appliquer_renouvellements_echus(base, date(2026, 8, 1)) == []
    assert base.total_changes == changements and _fiche(base) == fiche and len(_historique(base)) == 1

def test_deux_renouvellements_successifs(base):
    _locataire(base)
    _bail(base)
    _bail(base, debut="2027-07-01", loyer=90000, charges=8000, fin="2030-06-30", version=3)
    mois = ["2026-06", "2026-07", "2027-06", "2027-07"]
    attendus = [AVANT, APRES, APRES, (90000, 8000)]
    assert [_appel(base, m) for m in mois] == attendus
    rendu = appliquer_renouvellements_echus(base, date(2027, 8, 1))
    assert [(r["ancien_loyer"], r["nouveau_loyer"]) for r in rendu] == [(75000, 80000), (80000, 90000)]
    assert [_appel(base, m) for m in mois] == attendus

def test_charges_passees_a_zero(base):
    _locataire(base)
    _bail(base, charges=0)
    assert _appel(base, "2026-07") == (80000, 0)
    appliquer_renouvellements_echus(base, date(2026, 7, 1))
    assert get_montants_appel_locataire(_fiche(base)) == (80000, 0)
    assert _appel(base, "2026-07") == (80000, 0) and _appel(base, "2026-06") == AVANT

def test_sans_renouvellement_copie_egale_cle_par_cle(base):
    _locataire(base)
    fiche = _fiche(base)
    copie = fiche_pour_mois(base, fiche, "2026-07")
    assert copie == fiche and copie is not fiche

def test_lecture_seule_et_aucun_commit(base):
    _locataire(base)
    _bail(base)
    changements = base.total_changes
    fiche_pour_mois(base, _fiche(base), "2026-07")
    assert base.total_changes == changements
    fiche = _fiche(base)
    appliquer_renouvellements_echus(base, date(2026, 7, 1))
    base.rollback()
    assert _fiche(base) == fiche and _historique(base) == []

@pytest.mark.parametrize("statut,archive,ecrit", [("Sorti", 0, 0), ("Actif", 1, 0), ("En préavis", 0, 1)])
def test_sorti_et_archive_intacts_preavis_comme_actif(base, statut, archive, ecrit):
    _locataire(base, statut_locataire=statut, archive=archive)
    _bail(base)
    assert len(appliquer_renouvellements_echus(base, date(2026, 7, 1))) == ecrit
    assert len(_historique(base)) == ecrit

@pytest.mark.parametrize("table,colonne", [("baux", "charges_bail"), ("baux", "loyer_hc_bail"),
                                           ("baux", "date_fin"), ("locataires", "loyer_hc_indexe")])
def test_locataire_illisible_laisse_tel_quel_les_autres_passent(base, table, colonne):
    _locataire(base, ident="loc_a")
    _locataire(base, ident="loc_b", id_bien_affecte="bien_2")
    _bail(base, ident="loc_a")
    _bail(base, ident="loc_b")
    valeur = "2x26-01-01" if colonne == "date_fin" else "abc"
    base.execute("PRAGMA ignore_check_constraints = ON")
    base.execute(f"UPDATE {table} SET {colonne} = ? WHERE id_locataire = 'loc_a'", (valeur,))
    base.commit()
    avant = _fiche(base, "loc_a")
    rendu = appliquer_renouvellements_echus(base, date(2026, 7, 1))
    assert [r["id_locataire"] for r in rendu] == ["loc_b"]
    assert _fiche(base, "loc_a") == avant and _historique(base, "loc_a") == []
    with pytest.raises(RefusMetier) as refus:
        fiche_pour_mois(base, avant, "2026-07")
    assert "Locataire fictif loc_a" in refus.value.message_utilisateur
    assert _appel(base, "2026-07", "loc_b") == APRES

def test_fiche_refusee_par_la_base_ne_bloque_pas_les_autres(base):
    """Documentation retirée de la version publique."""
    _locataire(base, ident="loc_a")
    _locataire(base, ident="loc_s", date_entree_bail="2026-08-01", date_expiration_bail="2029-07-31")
    _locataire(base, ident="loc_z", id_bien_affecte="bien_2")
    _bail(base, ident="loc_a")
    _bail(base, ident="loc_z")
    avant, refus = _fiche(base, "loc_a"), []
    rendu = appliquer_renouvellements_echus(base, date(2026, 7, 1), refus)
    base.commit()
    assert [r["id_locataire"] for r in rendu] == ["loc_z"] and _historique(base, "loc_z") != []
    assert _fiche(base, "loc_a") == avant and _historique(base, "loc_a") == []
    assert refus == ["La fiche de Locataire fictif loc_a n'a pas été mise à jour : un autre locataire occupe le même bien sur "
                     "cette période. Corrigez le statut ou les dates de l'une des deux fiches."]
    assert _appel(base, "2026-07", "loc_a") == APRES
    assert appliquer_renouvellements_echus(base, date(2026, 7, 1)) == []
    base.execute("UPDATE locataires SET statut_locataire = 'Sorti' WHERE id_locataire = 'loc_s'")
    assert [r["id_locataire"] for r in appliquer_renouvellements_echus(base, date(2026, 7, 1))] == ["loc_a"]

def test_un_seul_locataire_inscrit_sur_demande(base):
    _locataire(base, ident="loc_a")
    _locataire(base, ident="loc_z", id_bien_affecte="bien_2")
    _bail(base, ident="loc_a")
    _bail(base, ident="loc_z")
    rendu = appliquer_renouvellements_echus(base, date(2026, 7, 1), seulement="loc_z")
    assert [r["id_locataire"] for r in rendu] == ["loc_z"] and _historique(base, "loc_a") == []

def test_phrase_illisible_refuse_le_mois_anterieur_jamais_zero(base):
    _locataire(base)
    _bail(base)
    appliquer_renouvellements_echus(base, date(2026, 7, 1))
    base.execute("UPDATE historique_revisions SET notes = 'note reprise à la main'")
    with pytest.raises(RefusMetier) as refus:
        fiche_pour_mois(base, _fiche(base), "2026-06")
    assert "2026" in refus.value.message_utilisateur and "charges" in refus.value.message_utilisateur
    assert _appel(base, "2026-07") == APRES

@pytest.mark.parametrize("avant,apres,fin", [(0, 0, None), (5000, 0, date(2026, 6, 30)), (0, 123456, None),
                                             (7, 100, date(2028, 2, 29))])
def test_phrase_des_charges_aller_et_retour(avant, apres, fin):
    assert lire_phrase_des_charges(phrase_des_charges(avant, apres, fin)) == (avant, apres,
                                                                              fin.isoformat() if fin else "")
