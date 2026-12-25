"""Documentation retirée de la version publique."""
import re
import sqlite3
from pathlib import Path
from urllib.parse import quote, unquote

import pytest

SOC, BIEN, LOC, ID_REG = "SOC_’œ", "BIEN_’œ", "LOC_NOM", "REG-2026-LOC_NOM"

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, params)
        conn.commit()
    finally:
        conn.close()

def _semer(db, identite="Jeanne d’Essai-Lecœur"):
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, adresse_siege, regime_fiscal, archive) "
             "VALUES (?, 'SCI Fictive', '2 rue Fictive', 'IR', 0)", (SOC,))
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2, archive) "
             "VALUES (?, ?, '1 rue Fictive', 'Appartement', 'Vide', 40.0, 0)", (BIEN, SOC))
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, date_expiration_bail, "
             "statut_locataire, type_charges, loyer_hc_bail, charges_bail, archive) "
             "VALUES (?, ?, ?, '2024-01-01', '2032-12-31', 'Actif', 'Provision', 70000, 12000, 0)", (LOC, identite, BIEN))
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, "
             "archive) VALUES ('DEP-NOM', '2026-03-01', 'Entretien', 'Charge fictive', 120000, ?, ?, 1, 0)", (SOC, BIEN))
    _sql(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, statut, "
             "archive) VALUES (?, 2026, ?, 144000, 120000, -24000, 'Régularisé', 0)", (ID_REG, LOC))

def _fichier(reponse):
    """Documentation retirée de la version publique."""
    assert reponse.status_code == 200
    entete = reponse.headers["Content-Disposition"]
    entete.encode("latin-1")
    assert entete.startswith("attachment")
    etendu = re.search(r"filename\*=UTF-8''([^;]+)", entete)
    return (unquote(etendu.group(1)) if etendu else re.search(r'filename="?([^";]+)', entete).group(1)), reponse.data[:5]

@pytest.mark.parametrize("identite", ["Dupont Fictif", "Élise Fictif", "Jeanne d’Essai", "Lecœur Fictif"])
def test_decompte_de_regularisation(db_test, app_test, identite):
    _semer(db_test, identite)
    nom, debut = _fichier(app_test.get(f"/regularisation/{ID_REG}/decompte/pdf"))
    assert nom == f"Decompte_charges_2026_{identite.replace(' ', '_')}.pdf" and debut == b"%PDF-"

@pytest.mark.parametrize("url, nom, debut", [
    (f"/fiscal/export/{quote(SOC)}?annee=2026", f"fiscal_2026_{SOC}.xlsx", b"PK"),
    (f"/fiscal/preparation/export/{quote(SOC)}?annee=2026", f"preparation_fiscale_2026_{SOC}.csv", b"\xef\xbb\xbf"),
    (f"/comptabilite-controle/export.csv?id_societe={quote(SOC)}&annee=2026&id_bien={quote(BIEN)}",
     f"comptabilite_controle_{SOC}_2026_{BIEN}.csv", b"\xef\xbb\xbf"),
], ids=["fiscal", "preparation_fiscale", "comptabilite"])
def test_exports_d_une_societe(db_test, app_test, url, nom, debut):
    _semer(db_test)
    reponse = app_test.get(url)
    lu, octets = _fichier(reponse)
    assert lu == nom and octets.startswith(debut)
    if nom.endswith(".csv"):
        assert reponse.headers["Content-Type"] == "text/csv; charset=utf-8"

def test_aucun_en_tete_de_telechargement_ecrit_a_la_main():
    """Documentation retirée de la version publique."""
    racine = Path(__file__).resolve().parent.parent
    fautifs = []
    for dossier in ("routes", "services", "db"):
        for chemin in (racine / dossier).rglob("*.py"):
            texte = chemin.read_text(encoding="utf-8")
            fautifs += [f"{chemin.name} : {m.group(0)}" for m in
                        re.finditer(r"""Content-Disposition['"]\]?\s*[:=]\s*f['"][^\n]*""", texte)]
    assert fautifs == []
