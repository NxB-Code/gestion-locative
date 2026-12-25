"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3

import pytest

from tests.test_v11_regul_documents import ANNEE, BIEN, LOC, SOC, _executer, _page, _pdf, _plat, _remettre, _semer

PHRASE_TVA = ("Ce bail est soumis à la TVA : le logiciel n'établit pas encore la régularisation de ses charges. "
              "Établissez-la hors du logiciel.")
PHRASE_RENSEIGNER = ("La TVA de ce bien n'est pas renseignée : le logiciel ne peut pas établir la régularisation de "
                     "ses charges. Complétez d'abord la fiche du bien.")
TITRE = "Décompte à établir hors du logiciel pour l'instant"
REMIS_TVA = ("Ce décompte a déjà été remis le 20/02/2027 : il reste imprimable. Ce bail est soumis à la TVA, et le "
             "document n'en porte aucune.")
ID_REG = f"REG-{ANNEE}-{LOC}"

def _societe_a_tva(db):
    _executer(db, "UPDATE societes SET regime_fiscal = 'IS', assujetti_tva = 1 WHERE id_societe = ?", (SOC,))

def _nature(db, valeur):
    _executer(db, "INSERT INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)",
              (f"tva_nature_loyer:{BIEN}", valeur, SOC))

def _resto(db, *, taux=20, nature="ht", forfait=False, dossier=False):
    """Documentation retirée de la version publique."""
    _semer(db, type_lot="Local commercial", regime="Commercial 3-6-9", entree="2024-01-01",
           expiration="2032-12-31", depense=None, provisions=240000, charges_reelles=290000)
    _societe_a_tva(db)
    _executer(db, "UPDATE biens SET taux_tva = ? WHERE id_bien = ?", (taux, BIEN))
    if nature:
        _nature(db, nature)
    if forfait:
        _executer(db, "UPDATE locataires SET type_charges = 'Forfait' WHERE id_locataire = ?", (LOC,))
    if not dossier:
        _executer(db, "DELETE FROM regularisations_charges WHERE id_reg = ?", (ID_REG,))

def _soumis_et_a_renseigner():
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    from db.tva_saisie import preneurs_soumis_a_la_tva
    with get_db_context() as conn:
        return preneurs_soumis_a_la_tva(conn, [{"id_locataire": LOC}])

def _dossiers(db):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(ligne) for ligne in conn.execute("SELECT * FROM regularisations_charges ORDER BY id_reg")]
    finally:
        conn.close()

def _saisir(app_test, reelles):
    """Documentation retirée de la version publique."""
    reponse = app_test.post("/regularisation/ajouter", follow_redirects=True,
                            data={"id_locataire": LOC, "annee": str(ANNEE), "statut": "A régulariser",
                                  "charges_appelees": "2400.00", "charges_reelles": reelles})
    assert reponse.status_code == 200
    brut = reponse.get_data(as_text=True)
    return _plat(html_lib.unescape(brut)), brut

def _avertissement(app_test, url):
    """Documentation retirée de la version publique."""
    reponse = app_test.get(url)
    assert reponse.status_code == 200
    brut = reponse.get_data(as_text=True)

    assert f"/regularisation/{ID_REG}/decompte/pdf" in brut or f"/regularisation/{ID_REG}/notice" in brut
    blocs = re.findall(r'data-testid="avertissement-regularisation"[^>]*>(.*?)</div>', brut, flags=re.S)
    return _plat(html_lib.unescape(" ".join(blocs)))

def _lignes_d_alerte(app_test, url):
    """Documentation retirée de la version publique."""
    reponse = app_test.get(url)
    assert reponse.status_code == 200
    blocs = re.findall(r'style="white-space: pre-line" data-testid="avertissement-regularisation">(.*?)</div>',
                       reponse.get_data(as_text=True), flags=re.S)
    return [_plat(ligne) for bloc in blocs for ligne in html_lib.unescape(bloc).split("\n") if ligne.strip()]

def test_t1_local_taxe_solde_du_au_bailleur_refuse(db_test, app_test):
    """Documentation retirée de la version publique."""
    _resto(db_test)
    assert _soumis_et_a_renseigner() == ([LOC], [])
    page, _brut = _saisir(app_test, "2900.00")
    assert PHRASE_TVA in page
    assert _dossiers(db_test) == []

def test_t2_local_taxe_trop_percu_refuse(db_test, app_test):
    """Documentation retirée de la version publique."""
    _resto(db_test)
    assert _soumis_et_a_renseigner() == ([LOC], [])
    page, _brut = _saisir(app_test, "2100.00")
    assert PHRASE_TVA in page
    assert _dossiers(db_test) == []

def test_t4_tva_a_renseigner_refuse_et_mene_a_la_fiche_du_bien(db_test, app_test):
    """Documentation retirée de la version publique."""
    _resto(db_test, nature=None)
    assert _soumis_et_a_renseigner() == ([LOC], [LOC])
    page, brut = _saisir(app_test, "2900.00")
    assert PHRASE_RENSEIGNER in page and PHRASE_TVA not in page
    assert _dossiers(db_test) == []
    liens = dict((ident, href) for href, ident in re.findall(
        r'<a href="([^"]+)"\s+class="[^"]*"\s+id="(lien-fiche-(?:bien|locataire))"', brut))
    assert liens == {"lien-fiche-bien": f"/biens/{BIEN}/modifier"}
    assert app_test.get(liens["lien-fiche-bien"]).status_code == 200

def test_lecture_de_la_tva_impossible_refus_sans_page_en_erreur(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.tva_saisie

    def _en_panne(conn, locataires):
        raise sqlite3.OperationalError("lecture impossible (simulée)")

    _resto(db_test)
    monkeypatch.setattr(db.tva_saisie, "preneurs_soumis_a_la_tva", _en_panne)
    page, _brut = _saisir(app_test, "2900.00")
    assert "La TVA de ce bail n'a pas pu être lue : la régularisation n'est pas établie." in page
    assert PHRASE_TVA not in page
    assert _dossiers(db_test) == []

def test_t5_dossier_enregistre_documents_remplaces_sans_montant(db_test, app_test):
    """Documentation retirée de la version publique."""
    _resto(db_test, dossier=True)
    assert _soumis_et_a_renseigner() == ([LOC], [])
    notice, _html = _page(app_test, ID_REG)
    for texte in (notice, _pdf(app_test, ID_REG)):
        assert TITRE in texte and PHRASE_TVA in texte
        assert "500,00" not in texte and "2 900,00" not in texte and "€" not in str(texte)

def test_t5_tva_a_renseigner_page_de_remplacement_et_fiche_du_bien(db_test, app_test):
    """Documentation retirée de la version publique."""
    _resto(db_test, nature=None, dossier=True)
    assert _soumis_et_a_renseigner() == ([LOC], [LOC])
    notice, brut = _page(app_test, ID_REG)
    assert TITRE in notice and PHRASE_RENSEIGNER in notice and "500,00" not in notice
    assert f'href="/biens/{BIEN}/modifier"' in brut
    decompte = _pdf(app_test, ID_REG)
    assert PHRASE_RENSEIGNER in decompte and "500,00" not in decompte

def test_t5_modification_refusee_rien_n_est_ecrit_archivage_possible(db_test, app_test):
    """Documentation retirée de la version publique."""
    _resto(db_test, dossier=True)
    avant = _dossiers(db_test)
    assert _soumis_et_a_renseigner() == ([LOC], [])
    page, _brut = _saisir(app_test, "3100.00")
    assert PHRASE_TVA in page
    assert _dossiers(db_test) == avant
    assert app_test.post(f"/regularisation/{ID_REG}/supprimer").status_code in (302, 303)
    assert [d["archive"] for d in _dossiers(db_test)] == [1]

def test_t5_liste_et_fiche_l_avertissement_donne_la_phrase(db_test, app_test):
    """Documentation retirée de la version publique."""
    _resto(db_test, dossier=True)
    assert _soumis_et_a_renseigner() == ([LOC], [])
    for url in ("/regularisation", f"/regularisation/{ID_REG}/rapprochement"):
        alerte = _avertissement(app_test, url)
        assert PHRASE_TVA in alerte and "Fiche de la société incomplète" in alerte
        assert "déjà été remis" not in alerte
        (tva,) = [ligne for ligne in _lignes_d_alerte(app_test, url) if PHRASE_TVA in ligne]
        assert "Fiche de la société incomplète" not in tva

def test_t6_deja_remis_le_document_sort_et_l_ecran_avertit(db_test, app_test):
    """Documentation retirée de la version publique."""
    _resto(db_test, dossier=True)
    _remettre(db_test, ID_REG)
    assert _soumis_et_a_renseigner() == ([LOC], [])
    notice, brut = _page(app_test, ID_REG)
    decompte = _pdf(app_test, ID_REG)
    assert REMIS_TVA in notice
    bandeau = re.search(r'<div class="no-print" data-testid="decompte-deja-remis"[^>]*>(.*?)</div>', brut, flags=re.S)
    assert REMIS_TVA in _plat(html_lib.unescape(bandeau.group(1)))
    assert re.search(r"@media print\s*\{.*?\.no-print\s*\{\s*display:\s*none", brut, flags=re.S)
    assert TITRE not in notice and "500,00" in notice
    assert TITRE not in decompte and "500,00" in decompte
    assert "TVA" not in str(decompte)
    for url in ("/regularisation", f"/regularisation/{ID_REG}/rapprochement"):
        alerte = _avertissement(app_test, url)
        assert PHRASE_TVA in alerte and REMIS_TVA in alerte

def test_t7_logement_jamais_concerne(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, entree="2024-01-01", depense=None, provisions=240000, charges_reelles=290000)
    _societe_a_tva(db_test)
    _executer(db_test, "UPDATE biens SET taux_tva = 20 WHERE id_bien = ?", (BIEN,))
    _executer(db_test, "DELETE FROM regularisations_charges WHERE id_reg = ?", (ID_REG,))
    assert _soumis_et_a_renseigner() == ([], [])
    page, _brut = _saisir(app_test, "2900.00")
    assert PHRASE_TVA not in page and PHRASE_RENSEIGNER not in page
    assert [d["ecart"] for d in _dossiers(db_test)] == [50000]

def _loyer_avec_tva(db, type_lot, regime, statut="Soldé", lignes=()):
    """Documentation retirée de la version publique."""
    _semer(db, type_lot=type_lot, regime=regime, entree="2024-01-01", expiration="2032-12-31", depense=None,
           provisions=2000, charges_reelles=3000, lignes=lignes)
    _societe_a_tva(db)
    _executer(db, "UPDATE biens SET taux_tva = 20 WHERE id_bien = ?", (BIEN,))
    _nature(db, "ht")
    _executer(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                  "charges_appelees, tva_appelee, taux_tva_pdm, total_appele, total_encaisse_reel, statut_paiement) "
                  "VALUES ('TX-TVA', ?, ?, 10000, 2000, 2400, 2000, 14400, 14400, ?)", (f"{ANNEE}-01", LOC, statut))

def test_t11_parking_dont_les_loyers_portent_la_tva_refuse(db_test, app_test):
    """Documentation retirée de la version publique."""
    _loyer_avec_tva(db_test, "Parking", "Vide")
    assert _soumis_et_a_renseigner() == ([], [])
    for texte in (_page(app_test, ID_REG)[0], _pdf(app_test, ID_REG)):
        assert PHRASE_TVA in texte and "30,00" not in texte
    _executer(db_test, "DELETE FROM regularisations_charges WHERE id_reg = ?", (ID_REG,))
    page, _brut = _saisir(app_test, "30.00")
    assert PHRASE_TVA in page and _dossiers(db_test) == []

def test_t11_meuble_avec_services_sans_type_d_activite_refuse(db_test, app_test):
    """Documentation retirée de la version publique."""
    _loyer_avec_tva(db_test, "Appartement", "Meublé")
    assert _soumis_et_a_renseigner() == ([], [])
    assert PHRASE_TVA in _page(app_test, ID_REG)[0]

def test_t11_bien_remis_sans_tva_ou_loyer_annule_rien_n_est_refuse(db_test, app_test):
    """Documentation retirée de la version publique."""
    _loyer_avec_tva(db_test, "Parking", "Vide")
    _executer(db_test, "UPDATE biens SET taux_tva = 0 WHERE id_bien = ?", (BIEN,))
    _executer(db_test, "UPDATE parametres SET valeur = 'non_soumis' WHERE cle = ?", (f"tva_nature_loyer:{BIEN}",))
    assert PHRASE_TVA not in _page(app_test, ID_REG)[0]
    _executer(db_test, "UPDATE biens SET taux_tva = 20 WHERE id_bien = ?", (BIEN,))
    _executer(db_test, "UPDATE parametres SET valeur = 'ht' WHERE cle = ?", (f"tva_nature_loyer:{BIEN}",))
    assert PHRASE_TVA in _page(app_test, ID_REG)[0]
    _executer(db_test, "UPDATE flux_financiers SET statut_paiement = 'Annulé'")
    assert PHRASE_TVA not in _page(app_test, ID_REG)[0]

@pytest.mark.parametrize("type_lot,regime", [("Parking", "Vide"), ("Appartement", "Meublé")])
def test_t11_bien_a_la_tva_mais_loyers_sans_tva_la_regularisation_sort(db_test, app_test, type_lot, regime):
    """Documentation retirée de la version publique."""
    _loyer_avec_tva(db_test, type_lot, regime, lignes=(3000,))
    assert PHRASE_TVA in _page(app_test, ID_REG)[0]
    _executer(db_test, "UPDATE flux_financiers SET tva_appelee = 0, total_appele = 12000, total_encaisse_reel = 12000")
    for texte in (_page(app_test, ID_REG)[0], _pdf(app_test, ID_REG)):
        assert PHRASE_TVA not in texte and "20,00" in texte and "30,00" in texte and "10,00" in texte
    _executer(db_test, "DELETE FROM regularisation_lignes WHERE id_reg = ?", (ID_REG,))
    _executer(db_test, "DELETE FROM regularisations_charges WHERE id_reg = ?", (ID_REG,))
    page, _brut = _saisir(app_test, "2430.00")
    assert PHRASE_TVA not in page
    assert [d["ecart"] for d in _dossiers(db_test)] == [3000]

def test_t7_local_commercial_sans_tva_rien_ne_change(db_test, app_test):
    """Documentation retirée de la version publique."""
    _resto(db_test, taux=0, nature="non_soumis")
    assert _soumis_et_a_renseigner() == ([], [])
    page, _brut = _saisir(app_test, "2900.00")
    assert PHRASE_TVA not in page and PHRASE_RENSEIGNER not in page
    assert [d["ecart"] for d in _dossiers(db_test)] == [50000]

def test_t8_local_taxe_au_forfait_la_phrase_du_forfait(db_test, app_test):
    """Documentation retirée de la version publique."""
    _resto(db_test, forfait=True)
    assert _soumis_et_a_renseigner() == ([LOC], [])
    page, _brut = _saisir(app_test, "2900.00")
    assert "est au forfait de charges" in page and PHRASE_TVA not in page
    assert _dossiers(db_test) == []

def test_t10_local_taxe_passe_au_forfait_les_deux_phrases(db_test, app_test):
    """Documentation retirée de la version publique."""
    from services.mention_decompte import AVERTISSEMENT_REGULARISATION, MOTIF_FICHE_FORFAIT
    _resto(db_test, forfait=True, dossier=True)
    forfait = _plat(AVERTISSEMENT_REGULARISATION.format(motif=MOTIF_FICHE_FORFAIT))
    for url in ("/regularisation", f"/regularisation/{ID_REG}/rapprochement"):
        lignes = _lignes_d_alerte(app_test, url)
        assert any(forfait in ligne for ligne in lignes), url
        assert any(PHRASE_TVA in ligne and forfait not in ligne for ligne in lignes), url
