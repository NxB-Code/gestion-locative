"""Documentation retirée de la version publique."""
import json
from datetime import date

import pytest

from db.loyer_du_bail import appliquer_renouvellements_echus, fiche_pour_mois
from db.loyers import generer_flux_mensuels
from tests.test_loyer_du_bail import LOC, _appel, _bail, _fiche, _locataire, base  # noqa: F401

AVANT, APRES = 75000, 76178

def _revise(conn, jour="2027-01-20", ancien=AVANT, nouveau=APRES, indice="IRL", notes=""):
    curseur = conn.execute(
        "INSERT INTO historique_revisions (id_locataire, date_revision, ancien_loyer, nouveau_loyer, indice, notes) "
        "VALUES (?, ?, ?, ?, ?, ?)", (LOC, jour, ancien, nouveau, indice, notes))
    conn.commit()
    return curseur.lastrowid

def _loyers(conn, *mois):
    return [_appel(conn, m)[0] for m in mois]

def _revise_le_locataire(conn):
    _locataire(conn, loyer_hc_bail=AVANT, loyer_hc_indexe=APRES, date_expiration_bail="2029-06-30")

def test_les_mois_anterieurs_a_la_demande_gardent_l_ancien_loyer(base):
    _revise_le_locataire(base)
    _revise(base)
    assert _loyers(base, "2026-12", "2027-01", "2027-02") == [AVANT, AVANT, APRES]
    copie = fiche_pour_mois(base, _fiche(base), "2026-12")
    assert copie["loyer_hc_bail"] == AVANT and copie["date_expiration_bail"] == "2029-06-30"

def test_une_demande_le_premier_compte_des_ce_mois(base):
    _revise_le_locataire(base)
    _revise(base, jour="2027-01-01")
    assert _loyers(base, "2026-12", "2027-01") == [AVANT, APRES]

def test_les_loyers_crees_apres_la_revision_suivent_le_mois(base):
    _revise_le_locataire(base)
    _revise(base)
    base.commit()
    for mois in ("2027-01", "2027-02"):
        generer_flux_mensuels(mois)
    crees = base.execute("SELECT mois_facturation, loyer_hc_appele FROM flux_financiers WHERE id_locataire = ? "
                         "ORDER BY mois_facturation", (LOC,)).fetchall()
    assert [tuple(c) for c in crees] == [("2027-01", AVANT), ("2027-02", APRES)]

def test_un_rattrapage_ne_change_pas_les_mois_anterieurs(base):
    _revise_le_locataire(base)
    _revise(base, ancien=70000, indice="MANUEL",
            notes="Rattrapage : hausse déjà appliquée, le loyer appelé n'a pas changé.")
    assert _loyers(base, "2026-12") == [APRES]

def test_la_plus_ancienne_revision_posterieure_donne_le_loyer(base):
    _locataire(base, loyer_hc_bail=70000, loyer_hc_indexe=78000)
    _revise(base, jour="2026-01-10", ancien=70000, nouveau=AVANT)
    _revise(base, jour="2027-01-20", ancien=AVANT, nouveau=78000)
    assert _loyers(base, "2025-12", "2026-12", "2027-02") == [70000, AVANT, 78000]

def test_une_correction_le_meme_jour_reprend_le_loyer_d_avant_la_premiere(base):
    _revise_le_locataire(base)
    _revise(base, nouveau=90000, indice="MANUEL")
    _revise(base, nouveau=APRES, indice="MANUEL")
    assert _loyers(base, "2027-01", "2027-02") == [AVANT, APRES]

@pytest.mark.parametrize("remplacee,attendu", [(True, APRES), (False, AVANT)])
def test_une_indexation_refaite_remplacee_ne_compte_plus(base, remplacee, attendu):
    _revise_le_locataire(base)
    ident = _revise(base, indice="ILC")
    contenu = {"loyer_apres": APRES, **({"remplacee_le": "2027-03-01"} if remplacee else {})}
    base.execute("INSERT INTO preuves_revision_commerciale (id_revision, contenu) VALUES (?, ?)",
                 (ident, json.dumps(contenu)))
    base.commit()
    assert _loyers(base, "2027-01") == [attendu]

@pytest.mark.parametrize("avant_renouvellement,juin", [(False, AVANT), (True, 70000)])
def test_avec_un_renouvellement_la_plus_ancienne_ligne_donne_le_loyer(base, avant_renouvellement, juin):
    """Documentation retirée de la version publique."""
    _locataire(base, loyer_hc_bail=70000, loyer_hc_indexe=AVANT)
    _bail(base)
    if avant_renouvellement:
        _revise(base, jour="2026-06-20", ancien=70000, nouveau=AVANT)
    appliquer_renouvellements_echus(base, date(2026, 7, 2))
    base.commit()
    if not avant_renouvellement:
        _revise(base, jour="2027-01-20", ancien=80000, nouveau=81000)
    assert _loyers(base, "2026-06", "2026-07") == [juin, 80000]
