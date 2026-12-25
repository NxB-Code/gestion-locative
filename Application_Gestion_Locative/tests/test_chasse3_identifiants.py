"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import openpyxl
import pytest
from bs4 import BeautifulSoup

from tests.test_tvaloy_l4b_saisie import _formulaire, _semer, _sql

MSG_LOYER = ("La référence du paiement ne doit contenir que lettres sans accent, chiffres, tirets et traits bas, sans espace "
             "ni « / ». Exemple : LOYER-MARTIN-01.")
MSG_SOCIETE = ("L'identifiant de la société ne doit contenir que lettres sans accent, chiffres, tirets et traits bas, sans "
               "espace ni « / ». Exemple : SCI-TILLEULS.")
ANCIENNE = 'SCI ALPHA É'
MOIS = date.today().strftime('%Y-%m')

def _page(reponse):
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')

def _societe(app, identifiant, nom):
    return app.post('/societes/ajouter', data={'id_societe': identifiant, 'nom_societe': nom, 'regime_fiscal': 'IR',
                                               'forme_juridique': 'SCI', 'mode_suivi_defaut': 'suivi_complet',
                                               'date_cloture_exercice': '31/12'})

def _ancienne_societe(db):
    c = sqlite3.connect(db)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, archive) "
              "VALUES (?, 'SCI Alpha fictive', 'IR', 'SCI', 0)", (ANCIENNE,))
    c.commit()
    c.close()

@pytest.mark.parametrize('reference', ['LOY/01', 'LOY 01', 'LOYÉ-01', ''])
def test_reference_de_loyer_refusee_saisie_gardee_rien_d_ecrit(db_test, app_test, reference):
    loc = _semer(db_test)
    reponse = app_test.post('/flux/ajouter', data=_formulaire(reference, loc, '1000.00', '80.00', mois=MOIS, notes='Note gardée'))
    page = _page(reponse)
    assert MSG_LOYER in page.get_text()
    assert page.select_one('#id_transaction')['value'] == reference
    assert page.select_one('#loyer')['value'] == '1000.00'
    assert page.select_one('#notes_paiement').get_text() == 'Note gardée'
    assert not page.select_one('#id_transaction').has_attr('readonly')
    assert _sql(db_test, "SELECT COUNT(*) FROM flux_financiers") == [(0,)]

@pytest.mark.parametrize('identifiant', ['SCI/ALPHA', 'SCI ALPHA', 'SCI-É'])
def test_identifiant_de_societe_refuse_et_corrigeable(db_test, app_test, identifiant):
    page = _page(_societe(app_test, identifiant, 'SCI Fictive Refus'))
    assert MSG_SOCIETE in page.get_text()
    champ = page.select_one('#id_societe')
    assert champ['value'] == identifiant and not champ.has_attr('readonly')
    assert page.select_one('#nom_societe')['value'] == 'SCI Fictive Refus'
    assert _sql(db_test, "SELECT COUNT(*) FROM societes WHERE nom_societe = 'SCI Fictive Refus'") == [(0,)]
    assert _societe(app_test, 'SCI-ALPHA_1', 'SCI Fictive Refus').status_code in (200, 302)
    assert _sql(db_test, "SELECT id_societe FROM societes WHERE nom_societe = 'SCI Fictive Refus'") == [('SCI-ALPHA_1',)]

def test_fiche_deja_enregistree_s_ouvre_et_se_modifie(db_test, app_test):
    _ancienne_societe(db_test)
    assert _page(_societe(app_test, 'SCI NEUVE', 'SCI Neuve')).select_one('#id_societe') is not None
    assert app_test.get(f'/societes/{ANCIENNE}/modifier').status_code == 200
    app_test.post(f'/societes/{ANCIENNE}/modifier', data={'nom_societe': 'SCI Alpha modifiée', 'date_cloture_exercice': '31/12'})
    assert _sql(db_test, "SELECT nom_societe FROM societes WHERE id_societe = ?", (ANCIENNE,)) == [('SCI Alpha modifiée',)]

def _classeur(chemin, lignes):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    ws = wb.create_sheet('T_Societes')
    ws.append(['Feuille : T_Societes'])
    ws.append(['ID_Societe', 'Nom_Societe', 'Regime_Fiscal'])
    for ligne in lignes:
        ws.append(list(ligne))
    wb.save(chemin)
    return str(chemin)

def test_import_societe_neuve_refusee_ancienne_importee(db_test, tmp_path):
    import importer
    _ancienne_societe(db_test)
    resultat = importer.importer_excel(_classeur(tmp_path / 's.xlsx', [
        ['SCI/NEUVE', 'SCI Neuve barre', 'IR'], [ANCIENNE, 'SCI Alpha importée', 'IR'], ['SCI-BETA', 'SCI Bêta', 'IR']]),
        mode='update')
    assert "l'identifiant de la société ne doit contenir que lettres" in str(resultat['erreurs'])
    assert _sql(db_test, "SELECT id_societe, nom_societe FROM societes WHERE id_societe IN (?, 'SCI/NEUVE', 'SCI-BETA') "
                         "ORDER BY id_societe", (ANCIENNE,)) == [(ANCIENNE, 'SCI Alpha importée'), ('SCI-BETA', 'SCI Bêta')]

def test_la_regle_est_ecrite_une_seule_fois():
    from validators import identifiant_valide
    assert identifiant_valide('A-1_b') and not identifiant_valide('a/b') and not identifiant_valide('a\n')
    from pathlib import Path
    app = Path(__file__).resolve().parent.parent
    ecrite = {nom: (app / nom).read_text(encoding='utf-8').count('A-Za-z0-9_-]')
              for nom in ('validators.py', 'importer.py', 'routes/flux.py', 'routes/societes.py')}
    assert ecrite == {'validators.py': 1, 'importer.py': 0, 'routes/flux.py': 0, 'routes/societes.py': 0}
