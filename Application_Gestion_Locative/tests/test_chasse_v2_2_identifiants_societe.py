"""Documentation retirée de la version publique."""
import sqlite3

import openpyxl
import pytest
from bs4 import BeautifulSoup

INSECABLE, FINE = '\u00a0', '\u202f'

def _lire(db, requete, params=()):
    c = sqlite3.connect(db)
    try:
        return c.execute(requete, params).fetchall()
    finally:
        c.close()

def _identifiants(db, societe='CHV2-S'):
    return _lire(db, "SELECT siren, siret, num_tva FROM societes WHERE id_societe = ?", (societe,))

def _creer(app, **champs):
    donnees = {'id_societe': 'CHV2-S', 'nom_societe': 'SCI Fictive V2', 'regime_fiscal': 'IR', 'forme_juridique': 'SCI',
               'mode_suivi_defaut': 'suivi_complet', 'date_cloture_exercice': '31/12'}
    donnees.update(champs)
    return app.post('/societes/ajouter', data=donnees)

def _page(reponse):
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')

@pytest.mark.parametrize('separateur', [' ', INSECABLE, FINE])
def test_espaces_otes_a_la_creation_puis_a_la_modification(db_test, app_test, separateur):
    s = separateur
    assert _creer(app_test, siren=f'000{s}000{s}001', siret=f'000{s}000{s}001{s}00001',
                  num_tva=f'FR{s}00{s}000000001').status_code == 302
    assert _identifiants(db_test) == [('000000001', '00000000100001', 'FR00000000001')]
    reponse = app_test.post('/societes/CHV2-S/modifier', data={
        'nom_societe': 'SCI Fictive V2', 'date_cloture_exercice': '31/12', 'siren': f'000{s}000{s}002',
        'siret': f'000{s}000{s}002{s}00002', 'num_tva': f'FR{s}00{s}000000002'})
    assert reponse.status_code == 302
    assert _identifiants(db_test) == [('000000002', '00000000200002', 'FR00000000002')]

def test_la_fiche_ne_coupe_plus_la_saisie(app_test, db_test):
    page = _page(app_test.get('/societes/ajouter'))
    assert not page.select_one('#siren').has_attr('maxlength') and not page.select_one('#siret').has_attr('maxlength')

CAS = [('siren', '0000001', 'SIREN : 9 chiffres attendus, 7 saisis.'),
       ('siren', '0000000001', 'SIREN : 9 chiffres attendus, 10 saisis.'),
       ('siren', '00000000A', 'SIREN : 9 chiffres attendus, sans lettre ni autre signe.'),
       ('siret', '0000000000001', 'SIRET : 14 chiffres attendus, 13 saisis.'),
       ('num_tva', 'FR 001', 'Numéro de TVA : 13 signes attendus, 5 saisis.')]

@pytest.mark.parametrize('champ, saisie, message', CAS)
def test_refus_a_la_creation_saisie_gardee_rien_d_ecrit(db_test, app_test, champ, saisie, message):
    reponse = _creer(app_test, **{champ: saisie})
    assert reponse.status_code == 200
    page = _page(reponse)
    assert message in page.get_text() and page.select_one(f'#{champ}')['value'] == saisie
    assert _identifiants(db_test) == []

@pytest.mark.parametrize('champ, saisie, message', CAS)
def test_refus_a_la_modification_rien_d_ecrit(db_test, app_test, champ, saisie, message):
    assert _creer(app_test, siren='000000001').status_code == 302
    reponse = app_test.post('/societes/CHV2-S/modifier', data={
        'nom_societe': 'Autre nom', 'date_cloture_exercice': '31/12', 'siren': '000000001', champ: saisie})
    assert reponse.status_code == 200 and message in _page(reponse).get_text()
    assert _lire(db_test, "SELECT nom_societe, siren FROM societes WHERE id_societe = 'CHV2-S'") == [
        ('SCI Fictive V2', '000000001')]

def test_valeur_ancienne_inchangee_s_enregistre_avec_un_avertissement(db_test, app_test):
    assert _creer(app_test).status_code == 302
    c = sqlite3.connect(db_test)
    c.execute("UPDATE societes SET siren = '1234', num_tva = 'FR99' WHERE id_societe = 'CHV2-S'")
    c.commit()
    c.close()
    reponse = app_test.post('/societes/CHV2-S/modifier', data={
        'nom_societe': 'Autre nom', 'date_cloture_exercice': '31/12', 'siren': '1234', 'siret': '', 'num_tva': 'FR99'})
    assert reponse.status_code == 302
    assert _lire(db_test, "SELECT nom_societe, siren, num_tva FROM societes WHERE id_societe = 'CHV2-S'") == [
        ('Autre nom', '1234', 'FR99')]
    with app_test.session_transaction() as sess:
        flashs = ' '.join(str(m) for _, m in sess.get('_flashes', []))
    assert 'SIREN : 9 chiffres attendus, 4 saisis.' in flashs
    assert 'Numéro de TVA : 13 signes attendus, 4 saisis.' in flashs

def test_import_meme_fonction(db_test, tmp_path):
    import importer
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    ws = wb.create_sheet('T_Societes')
    ws.append(['Feuille : T_Societes'])
    ws.append(['ID_Societe', 'Nom_Societe', 'Regime_Fiscal', 'SIREN', 'SIRET', 'Num_TVA'])
    ws.append(['CHV2-I', 'Importée', 'IR', f'000{INSECABLE}000 001', '000 000 001 00001', f'FR 00{INSECABLE}000000001'])
    ws.append(['CHV2-J', 'Courte', 'IR', '0001', '', ''])
    ws.append(['CHV2-K', 'Numéro court', 'IR', '', '', 'FR 001'])
    chemin = str(tmp_path / 'v2.xlsx')
    wb.save(chemin)
    resultat = importer.importer_excel(chemin, mode='insert')
    assert 'SIREN : 9 chiffres attendus, 4 saisis' in str(resultat['erreurs'])
    assert 'Numéro de TVA : 13 signes attendus, 5 saisis' in str(resultat['erreurs'])
    assert _lire(db_test, "SELECT id_societe, siren, siret, num_tva FROM societes WHERE id_societe LIKE 'CHV2-%'") == [
        ('CHV2-I', '000000001', '00000000100001', 'FR00000000001')]

@pytest.mark.parametrize('champ, entete, ancien', [
    ('siren', 'SIREN', '1234'), ('siren', 'SIREN', '000 000 1'), ('num_tva', 'Num_TVA', 'FR 001'),
], ids=['siren', 'siren_avec_espaces', 'tva_avec_espaces'])
def test_import_mise_a_jour_valeur_ancienne_inchangee(db_test, tmp_path, champ, entete, ancien):
    import importer
    c = sqlite3.connect(db_test)
    c.execute(f"INSERT INTO societes (id_societe, nom_societe, regime_fiscal, {champ}) VALUES ('CHV2-V', 'Avant', 'IR', ?)",
              (ancien,))
    c.commit()
    c.close()
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    ws = wb.create_sheet('T_Societes')
    ws.append(['Feuille : T_Societes'])
    ws.append(['ID_Societe', 'Nom_Societe', entete])
    ws.append(['CHV2-V', 'Après', ancien])
    chemin = str(tmp_path / 'maj.xlsx')
    wb.save(chemin)
    resultat = importer.importer_excel(chemin, mode='update')
    assert resultat['erreurs'] == {}, resultat['erreurs']
    assert _lire(db_test, f"SELECT nom_societe, {champ} FROM societes WHERE id_societe = 'CHV2-V'") == [('Après', ancien)]
    ws.cell(3, 2).value, ws.cell(3, 3).value = 'Encore', ancien + '5'
    wb.save(chemin)
    assert 'attendus' in str(importer.importer_excel(chemin, mode='update')['erreurs'])
    assert _lire(db_test, f"SELECT nom_societe, {champ} FROM societes WHERE id_societe = 'CHV2-V'") == [('Après', ancien)]
