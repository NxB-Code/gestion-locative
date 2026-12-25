"""Documentation retirée de la version publique."""
import hashlib
import io
import re
import sqlite3
import uuid
from types import SimpleNamespace

import pytest

from services.qif_import import import_qif_file

LIBELLE = "Virement fictif"
LIGNE = f"04/03/2026;{LIBELLE};10,00"
NON_RAPPROCHE = "Non rapproché"

def _semer(db_path, *societes):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    try:
        for id_societe in societes:
            conn.execute("INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive)"
                         " VALUES (?, 'Societe fictive', 'SCI', 'IR', 0)", (id_societe,))
            conn.execute("INSERT INTO comptes_bancaires (id_compte, id_societe, libelle, banque, compte_comptable,"
                         " journal, actif, archive) VALUES (?, ?, 'Compte', 'Banque', '512100', 'BQ', 1, 0)",
                         (f"BANK_{id_societe}", id_societe))
            conn.execute("INSERT INTO exercices_comptables (id_exercice, id_societe, date_debut, date_fin, libelle,"
                         " statut, archive) VALUES (?, ?, '2026-01-01', '2026-12-31', 'Exercice', 'ouvert', 0)",
                         (f"EX_{id_societe}", id_societe))
            conn.execute("INSERT INTO qif_mapping_comptes (compte_qif, id_societe) VALUES (?, ?)",
                         (f"Compte {id_societe}", id_societe))
        conn.commit()
    finally:
        conn.close()

def _requete(db_path, sql, parametres=()):
    conn = sqlite3.connect(db_path)
    try:
        lignes = conn.execute(sql, parametres).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

def _nombre(db_path, id_societe="SOC_A"):
    return _requete(db_path, "SELECT COUNT(*) FROM releve_bancaire WHERE id_societe = ?", (id_societe,))[0][0]

def _empreintes(db_path, id_societe="SOC_A"):
    return {h for (h,) in _requete(db_path, "SELECT hash_ligne FROM releve_bancaire WHERE id_societe = ?",
                                   (id_societe,))}

def _sha256(texte):
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()

def _empreinte_csv_rang_1(id_societe="SOC_A", reference=""):
    return _sha256(f"CSV|{id_societe}|2026-03-04|{LIBELLE}|1000|C|{reference}")

def _importer_csv(client, db_path, lignes, id_societe="SOC_A", colonnes="Date;Libelle;Montant"):
    """Documentation retirée de la version publique."""
    avant = _nombre(db_path, id_societe)
    corps = "\n".join([colonnes, *lignes]) + "\n"
    with client.session_transaction() as sess:
        sess.pop("_flashes", None)
    reponse = client.post("/rapprochement/upload", content_type="multipart/form-data",
                          data={"id_societe": id_societe,
                                "fichier": (io.BytesIO(corps.encode("utf-8")), "releve.csv")})
    assert reponse.status_code == 302
    with client.session_transaction() as sess:
        messages = " ".join(texte for _, texte in sess.get("_flashes", []))
    annonce = int(re.search(r"(\d+) ligne\(s\) importée\(s\) pour", messages).group(1))
    ajoutees = _nombre(db_path, id_societe) - avant
    assert annonce == ajoutees, messages
    return SimpleNamespace(ajoutees=ajoutees, messages=messages, adresse=reponse.headers["Location"])

def test_c1_lignes_identiques_toutes_importees_une_seule_fois(db_test, app_test):
    _semer(db_test, "SOC_A")

    assert _importer_csv(app_test, db_test, [LIGNE, LIGNE]).ajoutees == 2
    assert _empreinte_csv_rang_1() in _empreintes(db_test)
    assert len(_empreintes(db_test)) == 2

    reimport = _importer_csv(app_test, db_test, [LIGNE, LIGNE])
    assert reimport.ajoutees == 0
    assert "2 ligne(s) déjà enregistrée(s), non reprise(s)." in reimport.messages
    assert "hash" not in reimport.messages
    recapitulatif = app_test.get(reimport.adresse).get_data(as_text=True)
    assert ", 2 ligne(s) déjà enregistrée(s), non reprise(s)" in recapitulatif

    assert _importer_csv(app_test, db_test, [LIGNE, LIGNE, LIGNE]).ajoutees == 1
    assert _nombre(db_test) == 3

def test_c2_reference_qui_se_repete_chaque_mois(db_test, app_test):
    _semer(db_test, "SOC_A")
    colonnes = "Date;Libelle;Montant;Reference"
    lignes = ["04/01/2026;Loyer fictif;500,00;VIR-LOYER",
              "04/02/2026;Loyer fictif;500,00;VIR-LOYER",
              "04/03/2026;Loyer fictif;510,00;VIR-LOYER"]

    assert _importer_csv(app_test, db_test, lignes, colonnes=colonnes).ajoutees == 3
    assert _importer_csv(app_test, db_test, lignes, colonnes=colonnes).ajoutees == 0
    mois_suivant = "04/04/2026;Loyer fictif;500,00;VIR-LOYER"
    assert _importer_csv(app_test, db_test, [mois_suivant], colonnes=colonnes).ajoutees == 1

    sans_reference = "04/01/2026;Loyer fictif;500,00"
    assert _importer_csv(app_test, db_test, [sans_reference, sans_reference]).ajoutees == 1

def test_c2_meme_date_et_montant_reference_differente(db_test, app_test):
    _semer(db_test, "SOC_A")
    colonnes = "Date;Libelle;Montant;Reference"

    assert _importer_csv(app_test, db_test, [f"{LIGNE};REF-1"], colonnes=colonnes).ajoutees == 1
    fichier = [f"{LIGNE};REF-2", f"{LIGNE};REF-2"]
    assert _importer_csv(app_test, db_test, fichier, colonnes=colonnes).ajoutees == 2
    assert _importer_csv(app_test, db_test, fichier, colonnes=colonnes).ajoutees == 0

@pytest.mark.parametrize("fichier", ([f"{LIGNE};REF-1", f"{LIGNE};"], [f"{LIGNE};", f"{LIGNE};REF-1"]))
def test_c2_une_ligne_en_base_ne_compte_que_pour_une_operation(db_test, app_test, fichier):
    """Documentation retirée de la version publique."""
    _semer(db_test, "SOC_A")
    colonnes = "Date;Libelle;Montant;Reference"

    assert _importer_csv(app_test, db_test, [f"{LIGNE};REF-1"], colonnes=colonnes).ajoutees == 1
    assert _importer_csv(app_test, db_test, fichier, colonnes=colonnes).ajoutees == 1
    assert _importer_csv(app_test, db_test, fichier, colonnes=colonnes).ajoutees == 0

@pytest.mark.parametrize("premier", ([f"{LIGNE};REF-1", f"{LIGNE};"], [f"{LIGNE};", f"{LIGNE};REF-1"]))
def test_c2_reimport_dans_un_autre_ordre(db_test, app_test, premier):
    """Documentation retirée de la version publique."""
    _semer(db_test, "SOC_A")
    colonnes = "Date;Libelle;Montant;Reference"

    assert _importer_csv(app_test, db_test, premier, colonnes=colonnes).ajoutees == 2
    assert _importer_csv(app_test, db_test, premier, colonnes=colonnes).ajoutees == 0
    assert _importer_csv(app_test, db_test, premier[::-1], colonnes=colonnes).ajoutees == 0

def test_c3_ancienne_empreinte_md5_ne_couvre_qu_une_reference(db_test, app_test):
    _semer(db_test, "SOC_A")
    _semer_ligne(db_test, hashlib.md5(f"2026-03-04|{LIBELLE}|1000|C".encode("utf-8")).hexdigest())
    colonnes = "Date;Libelle;Montant;Reference"
    fichier = [f"{LIGNE};REF-1", f"{LIGNE};REF-2"]

    assert _importer_csv(app_test, db_test, fichier, colonnes=colonnes).ajoutees == 1
    assert _importer_csv(app_test, db_test, fichier, colonnes=colonnes).ajoutees == 0
    assert _importer_csv(app_test, db_test, fichier[::-1], colonnes=colonnes).ajoutees == 0

def _semer_ligne(db_path, empreinte):
    """Documentation retirée de la version publique."""
    _requete(db_path, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens,"
                      " statut, hash_ligne) VALUES ('RB_AVANT', 'SOC_A', '2026-03-04', 'Libelle corrige', 1000,"
                      " 'credit', ?, ?)", (NON_RAPPROCHE, empreinte))

def test_c3_ligne_sous_ancienne_empreinte_md5_reconnue(db_test, app_test):
    _semer(db_test, "SOC_A")
    _semer_ligne(db_test, hashlib.md5(f"2026-03-04|{LIBELLE}|1000|C".encode("utf-8")).hexdigest())

    assert _importer_csv(app_test, db_test, [LIGNE]).ajoutees == 0
    assert _importer_csv(app_test, db_test, [LIGNE, LIGNE]).ajoutees == 1
    assert _importer_csv(app_test, db_test, [LIGNE, LIGNE]).ajoutees == 0

def test_c3_ligne_sous_empreinte_sha256_de_rang_1_reconnue(db_test, app_test):
    _semer(db_test, "SOC_A")
    _semer_ligne(db_test, _empreinte_csv_rang_1())

    assert _importer_csv(app_test, db_test, [LIGNE]).ajoutees == 0
    assert _importer_csv(app_test, db_test, [LIGNE, LIGNE]).ajoutees == 1
    assert _importer_csv(app_test, db_test, [LIGNE, LIGNE]).ajoutees == 0

def test_c3_ligne_de_rang_2_au_libelle_corrige_reconnue(db_test, app_test):
    _semer(db_test, "SOC_A")
    assert _importer_csv(app_test, db_test, [LIGNE, LIGNE]).ajoutees == 2
    _requete(db_test, "UPDATE releve_bancaire SET libelle = 'Libelle corrige' WHERE hash_ligne != ?",
             (_empreinte_csv_rang_1(),))

    assert _importer_csv(app_test, db_test, [LIGNE, LIGNE]).ajoutees == 0

def test_c4_rang_1_supprime_puis_reimport(db_test, app_test):
    _semer(db_test, "SOC_A")
    assert _importer_csv(app_test, db_test, [LIGNE, LIGNE]).ajoutees == 2
    _requete(db_test, "DELETE FROM releve_bancaire WHERE hash_ligne = ?", (_empreinte_csv_rang_1(),))

    reimport = _importer_csv(app_test, db_test, [LIGNE, LIGNE])
    assert reimport.ajoutees == 1
    assert "à vérifier" not in reimport.messages
    assert _nombre(db_test) == 2
    assert _empreinte_csv_rang_1() in _empreintes(db_test)

def test_c5_chaque_societe_a_les_siennes(db_test, app_test):
    _semer(db_test, "SOC_A", "SOC_B")

    assert _importer_csv(app_test, db_test, [LIGNE, LIGNE]).ajoutees == 2
    assert _importer_csv(app_test, db_test, [LIGNE, LIGNE], id_societe="SOC_B").ajoutees == 2
    assert _importer_csv(app_test, db_test, [LIGNE, LIGNE], id_societe="SOC_B").ajoutees == 0
    assert (_nombre(db_test, "SOC_A"), _nombre(db_test, "SOC_B")) == (2, 2)

def test_c7_une_ligne_non_ecrite_n_est_pas_comptee(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, "SOC_A")
    toujours_le_meme = uuid.UUID(int=1)
    monkeypatch.setattr(uuid, "uuid4", lambda: toujours_le_meme)

    resultat = _importer_csv(app_test, db_test, [LIGNE, "05/03/2026;Autre virement fictif;20,00"])
    assert resultat.ajoutees == 1
    assert "1 ligne(s) à vérifier." in resultat.messages

def _ecrire_qif(chemin, *operations, id_societe="SOC_A"):
    """Documentation retirée de la version publique."""
    blocs = [f"!Account\nNCompte {id_societe}\nTBank\n^\n!Type:Bank"]
    blocs += [f"D04/03/2026\nT{montant}\nM{libelle}\n^" for libelle, montant in operations]
    chemin.write_text("\n".join(blocs) + "\n", encoding="utf-8")
    return chemin

def _importer_qif(db_path, chemin):
    """Documentation retirée de la version publique."""
    avant = _nombre(db_path)
    apercu = import_qif_file(chemin, db_path=db_path, execute=False, create_backup=False)
    assert _nombre(db_path) == avant
    bilan = import_qif_file(chemin, db_path=db_path, create_backup=False)
    ajoutees = _nombre(db_path) - avant
    for cle in ("total_to_import", "total_duplicates", "total_to_verify"):
        assert apercu["plan"][cle] == bilan["plan"][cle], cle
    assert apercu["plan"]["total_to_import"] == bilan["inserted_count"] == ajoutees
    return SimpleNamespace(ajoutees=ajoutees, repris=bilan["plan"]["total_duplicates"], bilan=bilan)

def _empreinte_qif_rang_1(libelle_normalise):
    return _sha256(f"SOC_A|Compte SOC_A|2026-03-04|1000|{libelle_normalise}||")

def test_c6_qif_deux_operations_identiques(db_test, tmp_path):
    _semer(db_test, "SOC_A")
    qif = _ecrire_qif(tmp_path / "releve.qif", (LIBELLE, "10.00"), (LIBELLE, "10.00"))

    premier = _importer_qif(db_test, qif)
    assert premier.ajoutees == 2
    assert premier.bilan["doublons_exacts"] == 1
    assert _empreinte_qif_rang_1("virement fictif") in _empreintes(db_test)
    assert len(_empreintes(db_test)) == 2

    second = _importer_qif(db_test, qif)
    assert (second.ajoutees, second.repris) == (0, 2)

def test_c6_qif_ecarte_la_ligne_qui_est_en_base_pas_la_premiere(db_test, tmp_path):
    _semer(db_test, "SOC_A")
    seul_b = _ecrire_qif(tmp_path / "b.qif", ("Operation B", "10.00"))
    assert _importer_qif(db_test, seul_b).ajoutees == 1

    a_et_b = _ecrire_qif(tmp_path / "ab.qif", ("Operation A", "10.00"), ("Operation B", "10.00"))
    resultat = _importer_qif(db_test, a_et_b)
    assert (resultat.ajoutees, resultat.repris) == (1, 1)
    libelles = sorted(l for (l,) in _requete(db_test, "SELECT libelle FROM releve_bancaire"))
    assert libelles == ["Operation A", "Operation B"]
    assert _importer_qif(db_test, a_et_b).ajoutees == 0

def test_c6_qif_rang_1_supprime_puis_reimport(db_test, tmp_path):
    _semer(db_test, "SOC_A")
    qif = _ecrire_qif(tmp_path / "releve.qif", (LIBELLE, "10.00"), (LIBELLE, "10.00"))
    assert _importer_qif(db_test, qif).ajoutees == 2
    _requete(db_test, "DELETE FROM releve_bancaire WHERE hash_ligne = ?",
             (_empreinte_qif_rang_1("virement fictif"),))

    assert _importer_qif(db_test, qif).ajoutees == 1
    assert _nombre(db_test) == 2
    assert _empreinte_qif_rang_1("virement fictif") in _empreintes(db_test)

def test_c6_qif_mouvement_deja_venu_d_un_csv_non_repris(db_test, app_test, tmp_path):
    """Documentation retirée de la version publique."""
    _semer(db_test, "SOC_A")
    assert _importer_csv(app_test, db_test, ["04/03/2026;Libelle de la banque;10,00"]).ajoutees == 1

    qif = _ecrire_qif(tmp_path / "releve.qif", (LIBELLE, "10.00"), (LIBELLE, "10.00"))
    resultat = _importer_qif(db_test, qif)
    assert (resultat.ajoutees, resultat.repris) == (1, 1)

def test_c6_apercu_dit_que_les_repetitions_sont_gardees(db_test, app_test):
    _semer(db_test, "SOC_A")
    bloc = f"D04/03/2026\nT10.00\nM{LIBELLE}\n^"
    corps = "\n".join(["!Account\nNCompte SOC_A\nTBank\n^\n!Type:Bank", bloc, bloc]) + "\n"

    apercu = app_test.post("/import/qif", content_type="multipart/form-data",
                           data={"fichier": (io.BytesIO(corps.encode("utf-8")), "releve.qif")})

    assert apercu.status_code == 200
    page = apercu.get_data(as_text=True)
    assert "Doublons exacts internes QIF" not in page
    assert re.search(r"Opérations répétées à l'identique dans le fichier \(toutes gardées\) :</strong> 1<", page)
