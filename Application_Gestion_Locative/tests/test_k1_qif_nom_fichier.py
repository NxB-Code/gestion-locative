"""Documentation retirée de la version publique."""
import io
import sqlite3
from pathlib import Path

import pytest

from services.qif_import import (
    analyser_qif_multi_comptes,
    import_qif_file,
    nom_compte_depuis_fichier,
    parse_qif_file,
)

NOM_FICHIER = "2. SCI Tamarins.qif"
COMPTE = "2. SCI Tamarins"
SOC = "SOC_K1"

def _corps_qif(type_qif="CCard"):
    return (
        f"!Type:{type_qif}\n"
        "D15/02/2026\nT-45,67\nPArtisan\nMFacture plomberie\nLTravaux\n^\n"
        "D20/02/2026\nT100,00\nPLocataire A\nMLoyer fevrier\nLLoyer\n^\n"
    )

def _ecrire(tmp_path, nom, corps):
    chemin = tmp_path / nom
    chemin.write_text(corps, encoding="utf-8")
    return chemin

def _semer(db_path, avec_mapping=True):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive) "
            "VALUES (?, 'Societe K1', 'SCI', 'IR', 0)", (SOC,))
        conn.execute(
            "INSERT INTO comptes_bancaires (id_compte, id_societe, libelle, banque, compte_comptable, "
            "journal, actif, archive) VALUES ('BANK_K1', ?, 'Compte K1', 'Banque', '512100', 'BQ', 1, 0)",
            (SOC,))
        conn.execute(
            "INSERT INTO exercices_comptables (id_exercice, id_societe, date_debut, date_fin, libelle, "
            "statut, archive) VALUES ('EX_K1', ?, '2026-01-01', '2026-12-31', 'Exercice 2026', 'ouvert', 0)",
            (SOC,))
        if avec_mapping:
            conn.execute("INSERT INTO qif_mapping_comptes (compte_qif, id_societe) VALUES (?, ?)",
                         (COMPTE, SOC))
        conn.commit()
    finally:
        conn.close()

def _lignes(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(
            "SELECT id_societe, date_operation, montant, sens, id_compte, id_exercice FROM releve_bancaire "
            "ORDER BY date_operation")]
    finally:
        conn.close()

@pytest.mark.parametrize("brut,attendu", [
    (NOM_FICHIER, COMPTE),
    ("C:\\Exports\\QIF\\" + NOM_FICHIER, COMPTE),
    ("dossier/" + NOM_FICHIER, COMPTE),
    ("Compte.QIF", "Compte"),
    ("sans_extension", "sans_extension"),
    ("", ""),
    (None, ""),
])
def test_nom_compte_depuis_fichier(brut, attendu):
    assert nom_compte_depuis_fichier(brut) == attendu

@pytest.mark.parametrize("type_qif", ["CCard", "Bank"])
def test_sans_bloc_account_le_nom_du_fichier_est_le_compte(db_test, tmp_path, type_qif):
    _semer(db_test)
    chemin = _ecrire(tmp_path, NOM_FICHIER, _corps_qif(type_qif))

    analyse = analyser_qif_multi_comptes(chemin, db_path=db_test)

    assert analyse["accounts"] == [COMPTE]
    assert analyse["total_transactions"] == 2
    candidats = analyse["candidats"]["candidats"]
    assert len(candidats) == 2
    assert {c["id_societe"] for c in candidats} == {SOC}
    assert {c["montant_centimes"] for c in candidats} == {-4567, 10000}
    assert analyse["alertes_fichier"] == []
    assert analyse["comptes_non_mappes"] == {}

def test_import_ecrit_les_lignes_de_la_societe_du_compte_fichier(db_test, tmp_path):
    _semer(db_test)
    chemin = _ecrire(tmp_path, NOM_FICHIER, _corps_qif("CCard"))

    resultat = import_qif_file(chemin, db_path=db_test, execute=True, create_backup=False)

    assert resultat["inserted_count"] == 2
    lignes = _lignes(db_test)
    assert [(l["id_societe"], l["montant"], l["sens"], l["id_compte"], l["id_exercice"]) for l in lignes] == [
        (SOC, -4567, "debit", "BANK_K1", "EX_K1"),
        (SOC, 10000, "credit", "BANK_K1", "EX_K1"),
    ]

def test_nom_explicite_prime_sur_le_nom_du_fichier_temporaire(db_test, tmp_path):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    temporaire = _ecrire(tmp_path, "tmpa1b2c3d4.qif", _corps_qif("CCard"))

    sans_nom = analyser_qif_multi_comptes(temporaire, db_path=db_test)
    avec_nom = analyser_qif_multi_comptes(temporaire, db_path=db_test, nom_compte_defaut=COMPTE)

    assert sans_nom["accounts"] == ["tmpa1b2c3d4"] and sans_nom["candidats"]["candidats"] == []
    assert avec_nom["accounts"] == [COMPTE] and len(avec_nom["candidats"]["candidats"]) == 2

def test_compte_du_fichier_inconnu_message_explicite_et_rien_ecrit(db_test, tmp_path):
    _semer(db_test, avec_mapping=False)
    chemin = _ecrire(tmp_path, NOM_FICHIER, _corps_qif("CCard"))

    resultat = import_qif_file(chemin, db_path=db_test, execute=True, create_backup=False)

    assert resultat["inserted_count"] == 0 and _lignes(db_test) == []
    alertes = resultat["alertes_fichier"]
    assert len(alertes) == 1
    assert COMPTE in alertes[0] and "sans en-tete de compte" in alertes[0]
    assert "Correspondances QIF" in alertes[0]

    assert resultat["comptes_non_mappes"] == {COMPTE: 2}

def test_fichier_sans_aucun_mouvement_lisible_le_dit(db_test, tmp_path):
    _semer(db_test)
    chemin = _ecrire(tmp_path, NOM_FICHIER, "!Type:Memo\nD15/02/2026\nT-1,00\n^\n")

    resultat = import_qif_file(chemin, db_path=db_test, execute=True, create_backup=False)

    assert resultat["total_transactions"] == 0 and resultat["inserted_count"] == 0
    assert any("Aucun mouvement lu" in a for a in resultat["alertes_fichier"])

def test_bloc_account_explicite_garde_le_comportement_historique(db_test, tmp_path):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    corps = "!Account\nN" + COMPTE + "\nTCCard\n^\n" + _corps_qif("CCard")
    chemin = _ecrire(tmp_path, NOM_FICHIER, corps)

    analyse = analyser_qif_multi_comptes(chemin, db_path=db_test)

    assert analyse["accounts"] == [COMPTE]
    assert analyse["total_transactions"] == 0
    assert any("Aucun mouvement lu" in a for a in analyse["alertes_fichier"])
    assert not any("sans en-tete de compte" in a for a in analyse["alertes_fichier"])

    chemin_bank = _ecrire(tmp_path, "autre.qif",
                          "!Account\nN" + COMPTE + "\nTBank\n^\n" + _corps_qif("Bank"))
    assert analyser_qif_multi_comptes(chemin_bank, db_path=db_test)["total_transactions"] == 2

def test_parse_direct_sans_nom_ni_account_renvoie_le_nom_du_fichier(tmp_path):
    chemin = _ecrire(tmp_path, NOM_FICHIER, _corps_qif("CCard"))
    parsed = parse_qif_file(chemin, mapping={COMPTE: SOC})
    assert parsed["compte_depuis_nom_fichier"] == COMPTE
    assert {t["id_societe"] for t in parsed["transactions"]} == {SOC}

    assert parse_qif_file(chemin, nom_compte_defaut="")["total_transactions"] == 0

@pytest.mark.parametrize("corps", [
    _corps_qif("CCard"),
    "!Account\nN" + COMPTE + "\nTBank\n^\n" + _corps_qif("Bank"),
])
def test_bom_utf8_ne_masque_pas_la_premiere_ligne(db_test, tmp_path, corps):
    _semer(db_test)
    chemin = tmp_path / NOM_FICHIER
    chemin.write_bytes(b"\xef\xbb\xbf" + corps.encode("utf-8"))

    analyse = analyser_qif_multi_comptes(chemin, db_path=db_test)

    assert analyse["accounts"] == [COMPTE]
    assert analyse["total_transactions"] == 2
    assert len(analyse["candidats"]["candidats"]) == 2
    assert analyse["alertes_fichier"] == []

MESSAGE_CATEGORIES = (
    "Ce fichier QIF est une liste de categories (!Type:Cat), pas un releve de compte : "
    "il n'y a aucun mouvement a importer. Exportez le releve du compte (section "
    "!Type:Bank ou !Type:CCard)."
)
CORPS_CAT = "!Type:Cat\nNSalaire\nI\n^\nNCourses\nE\n^\n"

def test_fichier_de_categories_ne_cree_ni_compte_fantome_ni_alerte_trompeuse(db_test, tmp_path):
    _semer(db_test, avec_mapping=False)
    chemin = _ecrire(tmp_path, NOM_FICHIER, CORPS_CAT)

    resultat = import_qif_file(chemin, db_path=db_test, execute=True, create_backup=False)

    assert resultat["accounts"] == []
    assert resultat["comptes_non_mappes"] == {}
    assert resultat["alertes_comptes_non_mappes"] == []
    assert resultat["alertes_fichier"] == [MESSAGE_CATEGORIES]
    assert resultat["inserted_count"] == 0 and _lignes(db_test) == []

def test_categories_puis_releve_le_releve_est_lu_et_le_nom_n_est_pris_que_pour_lui(db_test, tmp_path):
    _semer(db_test)

    chemin = _ecrire(tmp_path, NOM_FICHIER, CORPS_CAT + _corps_qif("CCard"))
    analyse = analyser_qif_multi_comptes(chemin, db_path=db_test)
    assert analyse["accounts"] == [COMPTE] and analyse["total_transactions"] == 2
    assert analyse["alertes_fichier"] == []

    chemin2 = _ecrire(tmp_path, "Export complet.qif",
                      CORPS_CAT + "!Account\nN" + COMPTE + "\nTBank\n^\n" + _corps_qif("Bank"))
    analyse2 = analyser_qif_multi_comptes(chemin2, db_path=db_test)
    assert analyse2["accounts"] == [COMPTE] and analyse2["total_transactions"] == 2
    assert analyse2["alertes_fichier"] == []

def test_categories_puis_releve_vide_garde_le_message_generique(db_test, tmp_path):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    chemin = _ecrire(tmp_path, NOM_FICHIER, CORPS_CAT + "!Type:Bank\n")
    alertes = analyser_qif_multi_comptes(chemin, db_path=db_test)["alertes_fichier"]
    assert len(alertes) == 1 and alertes[0].startswith("Aucun mouvement lu")

def test_type_inconnu_garde_le_message_generique(db_test, tmp_path):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    chemin = _ecrire(tmp_path, NOM_FICHIER, "!Type:Memo\nD15/02/2026\nT-1,00\n^\n")
    alertes = analyser_qif_multi_comptes(chemin, db_path=db_test)["alertes_fichier"]
    assert len(alertes) == 1 and alertes[0].startswith("Aucun mouvement lu") and alertes[0] != MESSAGE_CATEGORIES

def _televerser(app_test, corps, nom=NOM_FICHIER):
    return app_test.post("/import/qif",
                         data={"fichier": (io.BytesIO(corps.encode("utf-8")), nom)},
                         content_type="multipart/form-data")

def test_ecran_apercu_puis_confirmation_utilisent_le_nom_du_fichier(app_test, db_test):
    _semer(db_test)
    apercu = _televerser(app_test, _corps_qif("CCard"))
    assert apercu.status_code == 200
    page = apercu.get_data(as_text=True)
    assert COMPTE in page
    assert 'data-testid="qif-alertes-fichier"' not in page
    assert _lignes(db_test) == []
    with app_test.session_transaction() as sess:
        jeton = sess["qif_import_preview"]["token"]

    confirmation = app_test.post("/import/qif", data={"qif_action": "confirm", "qif_preview_token": jeton})

    assert confirmation.status_code == 302
    assert [(l["id_societe"], l["montant"]) for l in _lignes(db_test)] == [(SOC, -4567), (SOC, 10000)]

def test_ecran_compte_inconnu_affiche_le_message_a_l_apercu_et_a_la_confirmation(app_test, db_test):
    _semer(db_test, avec_mapping=False)
    apercu = _televerser(app_test, _corps_qif("CCard"))
    page = apercu.get_data(as_text=True)
    assert 'data-testid="qif-alertes-fichier"' in page
    bloc = page.split('data-testid="qif-alertes-fichier"', 1)[1].split("</div>", 1)[0]
    assert "sans en-tete de compte" in bloc and COMPTE in bloc
    with app_test.session_transaction() as sess:
        jeton = sess["qif_import_preview"]["token"]

    confirmation = app_test.post("/import/qif", data={"qif_action": "confirm", "qif_preview_token": jeton},
                                 follow_redirects=True)

    texte = confirmation.get_data(as_text=True)
    assert "sans en-tete de compte" in texte
    assert _lignes(db_test) == []
