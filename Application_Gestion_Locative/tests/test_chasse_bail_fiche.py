"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date, timedelta

import pytest

from db.loyers import get_montants_appel_locataire
from db.quittances_presentation import mois_en_lettres
from helpers import montant_fr
from tests.aides_neutres_224c import _Formulaire

LOC = "loc_cbf"
MAJ_BAIL = "Le bail actif a été mis à jour"
URL = f"/locataires/{LOC}/modifier"

class _Fiche(_Formulaire):
    """Documentation retirée de la version publique."""

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if tag == "form":
            self.dans = dict(attrs).get("id") == "formLocataireEdit"

@pytest.fixture
def base(db_test, app_test):
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_cbf', 'SCI CBF', 0)")
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                 "VALUES ('bien_cbf', 'soc_cbf', 'Adresse fictive A', 40.0, 0)")
    conn.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        "date_expiration_bail, statut_locataire, archive, loyer_hc_bail, loyer_hc_indexe, charges_bail, "
        "charges_actuelles, depot_garantie, solde_ouverture) "
        "VALUES (?, 'L. CBF', 'bien_cbf', '2024-01-01', '2029-12-31', 'Actif', 0, 90000, 90000, 5000, 0, 0, 0)",
        (LOC,))
    conn.commit()
    yield conn
    conn.close()

def _champs(client):
    page = client.get(URL)
    assert page.status_code == 200, page.status_code
    lecteur = _Fiche("")
    lecteur.feed(page.get_data(as_text=True))
    assert "loyer_hc_bail" in lecteur.champs and "loyer_hc_actuel" in lecteur.champs
    return lecteur.champs

def _corriger(client, **surcharges):
    """Documentation retirée de la version publique."""
    reponse = client.post(URL, data={**_champs(client), **surcharges})
    assert reponse.status_code in (302, 303), reponse.status_code
    with client.session_transaction() as session:
        return " | ".join(str(m) for _, m in session.pop("_flashes", []))

def _appele(conn):
    curseur = conn.execute("SELECT * FROM locataires WHERE id_locataire = ?", (LOC,))
    return get_montants_appel_locataire(dict(zip([c[0] for c in curseur.description], curseur.fetchone())))

def _fixer(conn, **colonnes):
    for colonne, valeur in colonnes.items():
        conn.execute(f"UPDATE locataires SET {colonne} = ? WHERE id_locataire = ?", (valeur, LOC))
    conn.commit()

@pytest.mark.parametrize("stocke", [90000, 0])
def test_le_loyer_appele_suit_la_correction_du_bail(base, app_test, stocke):
    _fixer(base, loyer_hc_indexe=stocke)
    messages = _corriger(app_test, loyer_hc_bail="950.00")
    assert _appele(base) == (95000, 5000)
    assert "reste" not in messages
    assert (f"Le loyer appelé passe de {montant_fr(90000)} à {montant_fr(95000)}. "
            "Pour un autre montant, modifiez Loyer HC actuel.") in messages

def test_un_loyer_actuel_different_ne_bouge_pas_et_c_est_dit(base, app_test):
    _fixer(base, loyer_hc_indexe=92000)
    messages = _corriger(app_test, loyer_hc_bail="950.00")
    assert _appele(base)[0] == 92000
    assert (f"Le loyer appelé reste {montant_fr(92000)}. Pour le changer, modifiez Loyer HC actuel.") in messages

def test_une_revision_empeche_de_suivre(base, app_test):
    base.execute("INSERT INTO historique_revisions (id_locataire, date_revision, ancien_loyer, nouveau_loyer, indice) "
                 "VALUES (?, '2025-01-01', 88000, 90000, 'IRL')", (LOC,))
    base.commit()
    messages = _corriger(app_test, loyer_hc_bail="950.00")
    assert _appele(base)[0] == 90000 and "Le loyer appelé reste" in messages

@pytest.mark.parametrize("ou", ["envoi", "base"])
def test_une_date_de_revision_sur_la_fiche_empeche_de_suivre(base, app_test, ou):
    """Documentation retirée de la version publique."""
    if ou == "base":
        _fixer(base, date_derniere_revision="2025-07-01")
    saisie = {"date_derniere_revision": "2025-07-01"} if ou == "envoi" else {}
    messages = _corriger(app_test, loyer_hc_bail="850.00", **saisie)
    assert _appele(base)[0] == 90000 and f"Le loyer appelé reste {montant_fr(90000)}" in messages

def test_une_date_de_revision_ne_retient_pas_un_loyer_actuel_non_renseigne(base, app_test):
    _fixer(base, date_derniere_revision="2025-07-01", loyer_hc_indexe=0)
    messages = _corriger(app_test, loyer_hc_bail="950.00")
    assert _appele(base)[0] == 95000 and "reste" not in messages

@pytest.mark.parametrize("ligne,attendu", [(True, 95000), (False, 90000)])
def test_la_borne_est_le_dernier_renouvellement_inscrit(base, app_test, ligne, attendu):
    """Documentation retirée de la version publique."""
    _fixer(base, date_derniere_revision="2025-01-01", date_dernier_renouvellement="2026-01-01")
    if ligne:
        base.execute("INSERT INTO historique_revisions (id_locataire, date_revision, ancien_loyer, nouveau_loyer, "
                     "indice) VALUES (?, '2026-01-01', 88000, 90000, 'Renouvellement')", (LOC,))
        base.commit()
    _corriger(app_test, loyer_hc_bail="950.00")
    assert _appele(base)[0] == attendu

@pytest.mark.parametrize("saisie", [{"loyer_hc_bail": ""}, {"loyer_hc_bail": "0"},
                                    {"loyer_hc_bail": "", "loyer_hc_actuel": ""}])
def test_un_loyer_du_bail_vide_ne_met_pas_le_loyer_appele_a_zero(base, app_test, saisie):
    messages = _corriger(app_test, **saisie)
    assert _appele(base) == (90000, 5000) and f"Le loyer appelé reste {montant_fr(90000)}" in messages

@pytest.mark.parametrize("actuel,attendu", [("930.00", 93000), ("", 95000)])
def test_les_deux_saisies_ou_le_champ_vide(base, app_test, actuel, attendu):
    _corriger(app_test, loyer_hc_bail="950.00", loyer_hc_actuel=actuel)
    assert _appele(base)[0] == attendu

@pytest.mark.parametrize("stocke,attendu", [(0, 7000), (5000, 7000), (6000, 6000)])
def test_les_charges_suivent_la_meme_regle(base, app_test, stocke, attendu):
    _fixer(base, charges_actuelles=stocke)
    messages = _corriger(app_test, charges_bail="70.00")
    assert _appele(base)[1] == attendu
    assert ("Les charges appelées restent" in messages) == (stocke == 6000)

def _bail(conn, debut, type_bail="Nouveau", genere=""):
    conn.execute("INSERT INTO baux (id_locataire, version, type_bail, statut, date_debut, date_generation, "
                 "loyer_hc_bail, charges_bail) VALUES (?, 1, ?, 'Signé', ?, ?, 90000, 5000)",
                 (LOC, type_bail, debut, genere))
    conn.commit()

def _loyers_des_baux(conn):
    return [r[0] for r in conn.execute("SELECT loyer_hc_bail FROM baux ORDER BY id_bail")]

def test_le_bail_a_venir_n_est_pas_ecrase(base, app_test):
    demain = (date.today() + timedelta(days=1)).isoformat()
    _bail(base, "2024-01-01")
    _bail(base, demain, "Renouvellement", date.today().isoformat())
    messages = _corriger(app_test, loyer_hc_bail="950.00")
    assert _loyers_des_baux(base) == [95000, 90000] and MAJ_BAIL in messages

@pytest.mark.parametrize("type_bail,attendu", [("Nouveau", 95000), ("Renouvellement", 90000)])
def test_un_bail_a_venir_suit_la_fiche_sauf_un_renouvellement(base, app_test, type_bail, attendu):
    """Documentation retirée de la version publique."""
    _bail(base, (date.today() + timedelta(days=30)).isoformat(), type_bail)
    messages = _corriger(app_test, loyer_hc_bail="950.00")
    assert _loyers_des_baux(base) == [attendu] and (MAJ_BAIL in messages) == (attendu == 95000)

DEBUT = date.today() - timedelta(days=10)
INSCRIT = (f"Le bail renouvelé au {DEBUT.strftime('%d/%m/%Y')} vient d'être inscrit sur la fiche : loyer "
           f"{montant_fr(100000)}. Refaites votre modification.")

@pytest.fixture
def echu(base):
    _bail(base, DEBUT.isoformat(), "Renouvellement", "2025-12-01")
    base.execute("UPDATE baux SET loyer_hc_bail = 100000, charges_bail = 9000, date_fin = '2032-12-31'")
    base.commit()
    return base

def _generer(conn):
    """Documentation retirée de la version publique."""
    from db.loyer_du_bail import appliquer_renouvellements_echus
    faits = appliquer_renouvellements_echus(conn)
    conn.commit()
    return faits

@pytest.mark.parametrize("saisie,attendu", [({"loyer_hc_actuel": "950.00"}, (95000, 9000)),
                                            ({"charges_actuelles": "120.00"}, (100000, 12000)),
                                            ({"loyer_hc_bail": "950.00"}, (95000, 9000))])
def test_correction_apres_l_effet_inscrit_d_abord_puis_tient(echu, app_test, saisie, attendu):
    messages = _corriger(app_test, telephone="0600", **saisie)
    assert INSCRIT in messages and "Locataire mis à jour" not in messages
    assert _appele(echu) == (100000, 9000)
    assert echu.execute("SELECT COALESCE(telephone, ''), date_expiration_bail FROM locataires").fetchone() == (
        "", "2032-12-31")
    assert "vient d'être inscrit" not in _corriger(app_test, **saisie)
    assert _appele(echu) == attendu
    assert _generer(echu) == [] and _appele(echu) == attendu

def test_la_fin_du_bail_changee_seule_inscrit_aussi(echu, app_test):
    assert INSCRIT in _corriger(app_test, date_expiration_bail="2030-12-31")

def test_telephone_seul_n_inscrit_rien_et_est_enregistre(echu, app_test):
    messages = _corriger(app_test, telephone="0600")
    assert "vient d'être inscrit" not in messages and _appele(echu) == (90000, 5000)
    assert echu.execute("SELECT telephone FROM locataires").fetchone() == ("0600",)
    assert len(_generer(echu)) == 1 and _appele(echu) == (100000, 9000)

def test_bail_illisible_la_correction_est_enregistree(echu, app_test):
    echu.execute("UPDATE baux SET loyer_hc_bail = 0")
    echu.commit()
    assert "vient d'être inscrit" not in _corriger(app_test, loyer_hc_actuel="950.00")
    assert _appele(echu) == (95000, 5000)

def test_la_fiche_est_relue_jamais_gardee_a_l_ecran(echu, app_test):
    """Documentation retirée de la version publique."""
    reponse = app_test.post(URL, data={**_champs(app_test), "loyer_hc_actuel": "950.00"},
                            headers={"X-Navigation-Unifiee": "1"})
    donnees = reponse.get_json()
    assert reponse.status_code == 200 and donnees["etat"] == "succes" and URL in donnees["destination"]
    assert INSCRIT in donnees["messages"]

def test_pas_d_annonce_sans_bail_mis_a_jour(base, app_test):
    assert MAJ_BAIL not in _corriger(app_test, loyer_hc_bail="950.00")

def test_mois_deja_appele_nomme_et_non_reecrit(base, app_test):
    mois = date.today().isoformat()[:7]
    base.execute("INSERT INTO flux_financiers (id_transaction, id_locataire, mois_facturation, loyer_hc_appele, "
                 "charges_appelees, statut_paiement) VALUES ('flux_cbf', ?, ?, 90000, 5000, 'En attente')", (LOC, mois))
    base.commit()
    messages = _corriger(app_test, loyer_hc_bail="950.00")
    assert "non réécrits : " + mois_en_lettres(mois) in messages
    assert base.execute("SELECT loyer_hc_appele FROM flux_financiers").fetchall() == [(90000,)]
