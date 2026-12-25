"""Documentation retirée de la version publique."""
import html as html_lib
import io
import re
import sqlite3
from datetime import date, timedelta

import pytest

from db.quittances_presentation import mois_en_lettres

LOC = "loc_cbr"
CE_MOIS = date.today().replace(day=1)
MOIS_PROCHAIN = (CE_MOIS + timedelta(days=32)).replace(day=1)

@pytest.fixture
def base(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr("routes.baux._valider_dpe_bail", lambda *_a, **_k: None)
    monkeypatch.setattr("routes.baux._dpe_du_bien", lambda *_a, **_k: None)
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_cbr', 'SCI CBR', 0)")
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive, dpe_classe) "
                 "VALUES ('bien_cbr', 'soc_cbr', 'Adresse fictive A', 40.0, 0, 'D')")
    conn.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        "date_expiration_bail, statut_locataire, archive, loyer_hc_bail, loyer_hc_indexe, charges_bail, "
        "charges_actuelles) VALUES (?, 'L. CBR', 'bien_cbr', '2020-01-01', '2029-12-31', 'Actif', 0, 70000, 75000, "
        "5000, 6000)", (LOC,))
    conn.commit()
    yield conn
    conn.close()

def _bail_initial(conn, debut):
    conn.execute("INSERT INTO baux (id_locataire, version, type_bail, statut, date_debut, date_fin, loyer_hc_bail, "
                 "charges_bail) VALUES (?, 1, 'Nouveau', 'Signé', '2020-01-01', ?, 70000, 5000)",
                 (LOC, (debut - timedelta(days=1)).isoformat()))
    conn.commit()

def _renouveler(client, conn, debut, loyer="750,00", charges="", initial=True):
    if initial:
        _bail_initial(conn, debut)
    reponse = client.post(f"/locataire/{LOC}/bail/renouveler", data={
        "date_debut": debut.isoformat(), "date_fin": (debut + timedelta(days=1095)).isoformat(),
        "loyer_hc_bail": loyer, "charges_bail": charges, "motif_renouvellement": "Tacite"})
    assert reponse.status_code == 302, reponse.status_code
    return _flashes(client)

def _flashes(client):
    with client.session_transaction() as session:
        return " | ".join(str(m) for _, m in session.pop("_flashes", []))

def _signer(client, conn):
    id_bail = conn.execute("SELECT MAX(id_bail) FROM baux WHERE type_bail = 'Renouvellement'").fetchone()[0]
    assert client.post(f"/bail/{id_bail}/signer", data={"date_signature": date.today().isoformat()}).status_code == 302
    return _flashes(client)

def _fiche(conn):
    return conn.execute("SELECT loyer_hc_bail, loyer_hc_indexe, charges_bail, charges_actuelles "
                        "FROM locataires WHERE id_locataire = ?", (LOC,)).fetchone()

def _nouveau_bail(conn):
    return conn.execute("SELECT loyer_hc_bail, charges_bail, date_generation, statut FROM baux "
                        "WHERE type_bail = 'Renouvellement' ORDER BY id_bail DESC LIMIT 1").fetchone()

@pytest.mark.parametrize("saisie,charges", [("", 6000), ("0", 0), ("12,50", 1250)])
def test_renouveler_n_ecrit_rien_sur_la_fiche_et_dit_le_mois(base, app_test, saisie, charges):
    messages = _renouveler(app_test, base, MOIS_PROCHAIN, charges=saisie)
    assert _fiche(base) == (70000, 75000, 5000, 6000)
    assert _nouveau_bail(base)[:2] == (75000, charges) and _nouveau_bail(base)[2]
    assert (f"Le nouveau loyer sera appelé à partir de {mois_en_lettres(MOIS_PROCHAIN.isoformat()[:7])}, "
            "une fois ce bail marqué signé.") in messages
    assert "mise à jour avec le loyer" not in messages

def test_signature_a_date_d_effet_atteinte_ecrit_la_fiche(base, app_test):
    _renouveler(app_test, base, CE_MOIS, loyer="740,00", charges="70")
    messages = _signer(app_test, base)
    assert _fiche(base) == (74000, 74000, 7000, 7000)
    assert base.execute("SELECT ancien_loyer, nouveau_loyer, indice FROM historique_revisions").fetchall() == [
        (75000, 74000, "Renouvellement")]
    assert "est inscrit sur la fiche" in messages

def test_signature_avant_l_effet_ne_change_rien_et_dit_le_mois(base, app_test):
    _renouveler(app_test, base, MOIS_PROCHAIN, loyer="740,00")
    messages = _signer(app_test, base)
    assert _fiche(base) == (70000, 75000, 5000, 6000) and _nouveau_bail(base)[3] == "Signé"
    assert f"sera appelé à partir de {mois_en_lettres(MOIS_PROCHAIN.isoformat()[:7])}" in messages

def test_signature_quand_un_autre_locataire_occupe_le_bien(base, app_test):
    """Documentation retirée de la version publique."""
    base.execute("UPDATE locataires SET date_expiration_bail = ?", (CE_MOIS.isoformat(),))
    base.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                 "date_expiration_bail, statut_locataire, archive, loyer_hc_bail) "
                 "VALUES ('loc_suivant', 'S. CBR', 'bien_cbr', ?, '2099-12-31', 'Actif', 0, 60000)",
                 (MOIS_PROCHAIN.isoformat(),))
    base.commit()
    _renouveler(app_test, base, CE_MOIS, loyer="740,00")
    messages = _signer(app_test, base)
    assert _nouveau_bail(base)[3] == "Signé" and "La fiche du locataire n'a pas été mise à jour" in messages
    assert _fiche(base) == (70000, 75000, 5000, 6000)
    assert base.execute("SELECT COUNT(*) FROM historique_revisions").fetchone() == (0,)

def _importer(client, debut, **autres):
    hier = (date.today() - timedelta(days=1)).isoformat()
    return client.post(f"/locataire/{LOC}/baux/importer", content_type="multipart/form-data", data={
        "date_debut": debut.isoformat(), "date_fin": (debut + timedelta(days=1095)).isoformat(),
        "date_signature": hier, "notes": "", **autres})

def test_importer_le_pdf_garde_le_renouvellement_signe_et_son_loyer(base, app_test):
    _renouveler(app_test, base, MOIS_PROCHAIN, loyer="740,00")
    _signer(app_test, base)
    assert _importer(app_test, MOIS_PROCHAIN).status_code == 302
    assert base.execute("SELECT COUNT(*) FROM baux WHERE statut = 'Importé'").fetchone() == (1,)
    assert _nouveau_bail(base)[3] == "Signé"
    _appliquer(base, MOIS_PROCHAIN)
    assert _fiche(base)[:2] == (74000, 74000)

def test_importer_avant_la_signature_est_refuse_sans_garder_le_fichier(base, app_test, monkeypatch):
    def _jamais(*_a, **_k):
        raise AssertionError("fichier enregistré avant le refus")
    monkeypatch.setattr("routes.baux.save_uploaded_file", _jamais)
    _renouveler(app_test, base, MOIS_PROCHAIN, loyer="740,00")
    reponse = _importer(app_test, MOIS_PROCHAIN, fichier_bail=(io.BytesIO(b"%PDF-1.4"), "bail.pdf"))
    page = html_lib.unescape(reponse.get_data(as_text=True))
    assert "Un renouvellement attend sa signature : marquez-le signé, ou supprimez-le, puis importez le PDF." in page
    assert "Votre fichier n'a pas été gardé" in page
    assert _nouveau_bail(base)[3] == "Brouillon"
    assert base.execute("SELECT COUNT(*) FROM baux WHERE statut = 'Importé'").fetchone() == (0,)

def test_importer_remplace_toujours_un_bail_genere_ordinaire(base, app_test):
    _bail_initial(base, MOIS_PROCHAIN)
    assert _importer(app_test, CE_MOIS).status_code == 302
    assert base.execute("SELECT statut FROM baux ORDER BY id_bail").fetchall() == [("Remplacé",), ("Importé",)]

@pytest.mark.parametrize("type_bail,genere,attendu", [("Renouvellement", "2026-01-05", 0), ("Renouvellement", "", 5000),
                                                      ("Nouveau", "2026-01-05", 5000)])
def test_charges_a_zero_du_bail_imprime(type_bail, genere, attendu):
    from routes.baux import _fusionner_locataire_et_bail
    bail = {"type_bail": type_bail, "date_generation": genere, "loyer_hc_bail": 74000, "charges_bail": 0}
    fusion = _fusionner_locataire_et_bail({"loyer_hc_bail": 70000, "charges_bail": 5000}, bail)
    assert (fusion["loyer_hc_bail"], fusion["charges_bail"]) == (74000, attendu)

@pytest.mark.parametrize("classe", ["F", "G"])
def test_hausse_refusee_en_dpe_f_ou_g_au_renouvellement(base, app_test, classe):
    base.execute("UPDATE biens SET dpe_classe = ?", (classe,))
    base.commit()
    messages = _renouveler(app_test, base, MOIS_PROCHAIN, loyer="760,00")
    assert f"DPE {classe}" in messages and _nouveau_bail(base) is None

def test_hausse_refusee_en_dpe_g_a_la_signature(base, app_test):
    _renouveler(app_test, base, CE_MOIS, loyer="760,00")
    base.execute("UPDATE biens SET dpe_classe = 'G'")
    base.commit()
    messages = _signer(app_test, base)
    assert "DPE G" in messages and _nouveau_bail(base)[3] == "Brouillon"
    assert _fiche(base) == (70000, 75000, 5000, 6000)

def test_hausse_en_habitation_rappel_non_bloquant_et_baisse_sans_rappel(base, app_test):
    assert "art. 17-2" in _renouveler(app_test, base, MOIS_PROCHAIN, loyer="760,00")
    assert _nouveau_bail(base)[0] == 76000
    assert "art. 17-2" not in _renouveler(app_test, base, MOIS_PROCHAIN, loyer="740,00", initial=False)

def test_mois_deja_appele_nomme_avec_l_ecart_effet_au_premier(base, app_test):
    base.execute("INSERT INTO flux_financiers (id_transaction, id_locataire, mois_facturation, loyer_hc_appele, "
                 "charges_appelees, statut_paiement) VALUES ('flux_cbr', ?, ?, 75000, 6000, 'En attente')",
                 (LOC, CE_MOIS.isoformat()[:7]))
    base.commit()
    messages = _renouveler(app_test, base, CE_MOIS, loyer="740,00")
    assert "non réécrits : " + mois_en_lettres(CE_MOIS.isoformat()[:7]) in messages and "-10,00" in messages
    assert base.execute("SELECT loyer_hc_appele FROM flux_financiers").fetchall() == [(75000,)]

def test_formulaire_propose_les_montants_appeles(base, app_test):
    _bail_initial(base, MOIS_PROCHAIN)
    page = html_lib.unescape(app_test.get(f"/locataire/{LOC}/bail/renouveler").get_data(as_text=True))
    valeurs = {nom: re.search(rf'name="{nom}"[^>]*?value="([^"]*)"', page, re.S)[1]
               for nom in ("loyer_hc_bail", "charges_bail")}
    assert valeurs == {"loyer_hc_bail": "750.00", "charges_bail": "60.00"}

def test_montant_illisible_refuse(base, app_test):
    messages = _renouveler(app_test, base, MOIS_PROCHAIN, charges="abc")
    assert "illisible" in messages and _nouveau_bail(base) is None

def test_brouillon_d_avant_modifie_garde_sa_date_de_generation_vide(base, app_test):
    base.execute("INSERT INTO baux (id_locataire, version, type_bail, statut, date_debut, date_generation) "
                 "VALUES (?, 2, 'Renouvellement', 'Brouillon', '2025-01-01', '')", (LOC,))
    base.commit()
    id_bail = base.execute("SELECT MAX(id_bail) FROM baux").fetchone()[0]
    assert app_test.post(f"/bail/{id_bail}/modifier",
                         data={"date_debut": "2025-02-01", "date_fin": "", "notes": "n"}).status_code == 302
    assert base.execute("SELECT date_debut, date_generation FROM baux WHERE id_bail = ?",
                        (id_bail,)).fetchone() == ("2025-02-01", "")
    base.execute("UPDATE baux SET loyer_hc_bail = 80000 WHERE id_bail = ?", (id_bail,))
    base.commit()
    _signer(app_test, base)
    assert _nouveau_bail(base)[3] == "Signé" and _fiche(base) == (70000, 75000, 5000, 6000)
    assert base.execute("SELECT COUNT(*) FROM historique_revisions").fetchone() == (0,)

def test_renouvellement_signe_pas_encore_a_effet_reste_signe(base, app_test):
    _renouveler(app_test, base, MOIS_PROCHAIN, loyer="740,00")
    _signer(app_test, base)
    premier = base.execute("SELECT MAX(id_bail) FROM baux").fetchone()[0]
    second = MOIS_PROCHAIN + timedelta(days=1096)
    _renouveler(app_test, base, second, loyer="730,00", initial=False)
    assert base.execute("SELECT statut FROM baux WHERE id_bail = ?", (premier,)).fetchone() == ("Signé",)
    _signer(app_test, base)
    _appliquer(base, second + timedelta(days=1))
    assert _effets(base) == [(MOIS_PROCHAIN.isoformat(), 75000, 74000), (second.isoformat(), 74000, 73000)]

def _appliquer(conn, jour):
    from db.loyer_du_bail import appliquer_renouvellements_echus
    appliquer_renouvellements_echus(conn, jour)
    conn.commit()

def _effets(conn):
    return conn.execute("SELECT date_revision, ancien_loyer, nouveau_loyer FROM historique_revisions "
                        "ORDER BY date_revision").fetchall()

def test_effet_atteint_pas_encore_ecrit_est_applique_avant_le_renouvellement_suivant(base, app_test):
    base.execute("INSERT INTO baux (id_locataire, version, type_bail, statut, date_debut, date_fin, date_generation, "
                 "loyer_hc_bail, charges_bail) VALUES (?, 2, 'Renouvellement', 'Signé', ?, ?, ?, 74000, 5000)",
                 (LOC, CE_MOIS.isoformat(), (MOIS_PROCHAIN - timedelta(days=1)).isoformat(), CE_MOIS.isoformat()))
    base.commit()
    premier = base.execute("SELECT MAX(id_bail) FROM baux").fetchone()[0]
    _renouveler(app_test, base, MOIS_PROCHAIN, loyer="730,00", initial=False)
    assert _fiche(base)[:2] == (74000, 74000)
    assert base.execute("SELECT statut FROM baux WHERE id_bail = ?", (premier,)).fetchone() == ("Renouvelé",)
    _signer(app_test, base)
    _appliquer(base, MOIS_PROCHAIN)
    assert _effets(base) == [(CE_MOIS.isoformat(), 75000, 74000), (MOIS_PROCHAIN.isoformat(), 74000, 73000)]
    assert _fiche(base)[:2] == (73000, 73000)
