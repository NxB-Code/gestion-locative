"""Documentation retirée de la version publique."""
import sqlite3

import openpyxl
import pytest

SOC, BIEN = 'SOC-T', 'BIEN-T'

@pytest.fixture
def client(app_test, db_test):
    c = sqlite3.connect(db_test)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive) VALUES (?, 'SCI T', 'IR', 0)", (SOC,))
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, regime_location, archive) "
              "VALUES (?, ?, '1 rue du Test', 40.0, 'Vide', 0)", (BIEN, SOC))
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, regime_location, archive) "
              "VALUES ('B-MEU', ?, '2 rue Meublée', 20.0, 'Meublé', 0)", (SOC,))
    c.commit()
    c.close()
    app_test.db_path = db_test
    return app_test

def une(client, req, params=()):
    c = sqlite3.connect(client.db_path)
    c.row_factory = sqlite3.Row
    try:
        r = c.execute(req, params).fetchone()
        return dict(r) if r else None
    finally:
        c.close()

def ecrire(client, req, params=()):
    c = sqlite3.connect(client.db_path)
    try:
        c.execute(req, params)
        c.commit()
    finally:
        c.close()

def classeur(chemin, **feuilles):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for titre, (entetes, lignes) in feuilles.items():
        ws = wb.create_sheet(titre)
        ws.append(['Feuille : ' + titre])
        ws.append(list(entetes))
        for ligne in lignes:
            ws.append(list(ligne))
    wb.save(chemin)
    return str(chemin)

def importer(chemin, mode='update'):
    import importer as imp
    return imp.importer_excel(str(chemin), mode=mode)

def test_n4e_zero_mois_en_base_est_lisible_au_changement_de_bien(client, tmp_path):
    """Documentation retirée de la version publique."""
    ecrire(client, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, loyer_hc_bail, nb_mois_dg, "
                   "depot_garantie) VALUES ('L-Z', 'Zéro', 'B-MEU', 50000, 0, 0)")
    r = importer(classeur(tmp_path / 'z.xlsx', T_Locataires=(['ID_Locataire', 'ID_Bien_Affecte'], [['L-Z', BIEN]])))
    assert r['stats']['locataires_a_modifier'] == 1, r['erreurs']
    assert une(client, "SELECT id_bien_affecte AS b FROM locataires WHERE id_locataire='L-Z'")['b'] == BIEN

def test_av1_montant_infini_en_base_n_abat_pas_le_fichier(client, tmp_path):
    """Documentation retirée de la version publique."""
    ecrire(client, "UPDATE biens SET loyer_hc_base = 9e999 WHERE id_bien=?", (BIEN,))
    assert une(client, "SELECT typeof(loyer_hc_base) AS t FROM biens WHERE id_bien=?", (BIEN,))['t'] == 'real'
    r = importer(classeur(tmp_path / 'i.xlsx', T_Biens=(['ID_Bien', 'Loyer_HC_Base'], [[BIEN, 600]])))
    assert r['stats']['biens_a_modifier'] == 1
    assert 'Loyer_HC_Base' in r['modifications']['biens'][0]
    assert une(client, "SELECT loyer_hc_base AS l FROM biens WHERE id_bien=?", (BIEN,))['l'] == 60000
