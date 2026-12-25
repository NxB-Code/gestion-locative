"""Documentation retirée de la version publique."""
import sqlite3

import openpyxl
import pytest

SOC = 'SOC-T'
BIEN = 'BIEN-T'

@pytest.fixture
def client(app_test, db_test):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db_test)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive) VALUES (?, 'SCI T', 'IR', 0)",
              (SOC,))
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, regime_location, archive) "
              "VALUES (?, ?, '1 rue du Test', 40.0, 'Vide', 0)", (BIEN, SOC))
    c.commit()
    c.close()
    app_test.db_path = db_test
    _REGIME['r'] = 'Vide'
    return app_test

def sql(client, req, params=()):
    c = sqlite3.connect(client.db_path)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(req, params).fetchall()]
    finally:
        c.close()

def ecrire(client, req, params=()):
    c = sqlite3.connect(client.db_path)
    try:
        c.execute(req, params)
        c.commit()
    finally:
        c.close()

def une(client, req, params=()):
    lignes = sql(client, req, params)
    return lignes[0] if lignes else None

def classeur(chemin, **feuilles):
    """Documentation retirée de la version publique."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for titre, (entetes, lignes) in feuilles.items():
        ws = wb.create_sheet(titre)
        ws.append(['Feuille : ' + titre])

        ajout = {c: v for c, v in CHOIX_CREATION.get(titre, {}).items() if c not in entetes}
        if _REGIME['r'] == 'Mobilité' and 'Type_Charges' in ajout:
            ajout['Type_Charges'] = 'Forfait'
        ws.append(list(entetes) + list(ajout))
        for ligne in lignes:
            vide = not isinstance(ligne, dict) and all(c is None or str(c).strip() == '' for c in ligne)
            ws.append(([ligne.get(e) for e in entetes] if isinstance(ligne, dict) else list(ligne))
                      + ([None] * len(ajout) if vide else list(ajout.values())))
    wb.save(chemin)
    return str(chemin)

_REGIME = {'r': 'Vide'}
CHOIX_CREATION = {'T_Societes': {'Regime_Fiscal': 'IR'},
                  'T_Biens': {'Type_Lot': 'Appartement', 'Regime_Location': 'Vide', 'Statut_Bien': 'Loué',
                              'Usage_Bien': 'habitation_nu'},
                  'T_Locataires': {'Statut_Locataire': 'Actif', 'Periodicite_Revision': 'Annuelle', 'Type_Charges': 'Provision',
                                   'Indice_Type_Commercial': 'ILC'}}

def importer(chemin, mode='insert', dry_run=False):
    import importer as imp
    return imp.importer_excel(str(chemin), mode=mode, dry_run=dry_run)
