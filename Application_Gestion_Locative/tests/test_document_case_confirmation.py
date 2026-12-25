"""Documentation retirée de la version publique."""
import pytest
from bs4 import BeautifulSoup

from tests.test_d1_anti_doublon_factures import _doc, nb
from tests.test_moteur_ir_unique import _sql

AJOUT = '/documents/ajouter'

def _entetes(ident):
    return {'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'doc-1', 'X-Nav-Formulaire': ident}

def _identifiant(client, url):
    """Documentation retirée de la version publique."""
    return BeautifulSoup(client.get(url).get_data(as_text=True), 'html.parser').select_one(
        'form[data-form-document]')['data-nav-formulaire']

@pytest.fixture
def semis(app_test, db_test):
    """Documentation retirée de la version publique."""
    for numero in ('FA-0012', 'FA-0013'):
        assert app_test.post(AJOUT, data=_doc(numero_piece=numero)).status_code == 302
    return db_test

def _second(db):
    return _sql(db, "SELECT id_document FROM documents WHERE numero_piece = 'FA-0013'")[0][0]

def _bloc(reponse, ident, action):
    assert reponse.status_code == 422 and reponse.json['etat'] == 'refus' and reponse.json['formulaire'] == ident
    assert any('cochez « C\'est bien une autre pièce »' in m for m in reponse.json['messages'])
    formes = [f for f in BeautifulSoup(reponse.json['formulaire_html'] or '', 'html.parser').select('form')
              if f.get('data-nav-formulaire') == ident]
    assert len(formes) == 1 and formes[0]['action'].split('?')[0] == action
    blocs = formes[0].select('[data-carte-confirmation]')
    assert len(blocs) == 1 and not blocs[0].select('form, script, iframe, input[type=file]')
    cases = blocs[0].select('input[type=checkbox]')
    assert [(c['name'], c['value'], c.has_attr('checked')) for c in cases] == [('autre_piece_ok', '1', False)]
    return blocs[0]

def test_navigation_unifiee_ajout_le_refus_porte_sa_case_puis_le_document_est_enregistre(app_test, semis):

    ident = _identifiant(app_test, AJOUT)
    donnees = dict(_doc(montant_euros='1280,00'), nav_formulaire=ident)
    _bloc(app_test.post(AJOUT, data=donnees, headers=_entetes(ident)), ident, AJOUT)
    assert nb(semis, 'documents') == 2
    r = app_test.post(AJOUT, data=dict(donnees, autre_piece_ok='1'), headers=_entetes(ident))
    assert r.status_code == 200 and r.json['etat'] == 'succes' and nb(semis, 'documents') == 3

def test_navigation_unifiee_modification_le_refus_porte_sa_case_puis_le_numero_est_ecrit(app_test, semis):

    ident_doc = _second(semis)
    url = f'/documents/{ident_doc}/modifier'
    ident = _identifiant(app_test, url)
    donnees = dict(_doc(numero_piece='FA-0012'), nav_formulaire=ident)
    _bloc(app_test.post(url, data=donnees, headers=_entetes(ident)), ident, url)
    lu = "SELECT numero_piece FROM documents WHERE id_document = ?"
    assert _sql(semis, lu, (ident_doc,)) == [('FA-0013',)]
    r = app_test.post(url, data=dict(donnees, autre_piece_ok='1'), headers=_entetes(ident))
    assert r.status_code == 200 and r.json['etat'] == 'succes' and _sql(semis, lu, (ident_doc,)) == [('FA-0012',)]

@pytest.mark.parametrize('quoi', ['ajout', 'modification'])
def test_navigation_unifiee_un_refus_sans_case_reste_un_message(app_test, semis, quoi):

    url = AJOUT if quoi == 'ajout' else f'/documents/{_second(semis)}/modifier'
    ident = _identifiant(app_test, url)
    r = app_test.post(url, data=dict(_doc(numero_piece='FA-0099', montant_euros='-5,00'), nav_formulaire=ident),
                      headers=_entetes(ident))
    assert r.status_code == 422 and r.json['etat'] == 'refus' and r.json['formulaire_html'] is None

@pytest.mark.parametrize('quoi', ['ajout', 'modification'])
@pytest.mark.parametrize('carte, code', [(False, 400), (True, 200)], ids=['classique', 'carte_interne'])
def test_page_entiere_la_case_y_est_et_le_code_ne_change_pas(app_test, semis, quoi, carte, code):
    url = (AJOUT if quoi == 'ajout' else f'/documents/{_second(semis)}/modifier') + ('?carte_interne=1' if carte else '')
    r = app_test.post(url, data=dict(_doc(montant_euros='1280,00'), **({'carte_interne': '1'} if carte else {})))
    forme = BeautifulSoup(r.get_data(as_text=True), 'html.parser').select_one('form[data-form-document]')
    assert r.status_code == code and forme['data-carte-etat-saisie'] == 'refus'
    assert len(forme.select('[data-carte-confirmation] input[name=autre_piece_ok]')) == 1
    assert nb(semis, 'documents') == 2
