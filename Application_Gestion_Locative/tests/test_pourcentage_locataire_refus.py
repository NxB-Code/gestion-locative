"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from tests.test_arborescence_actions_lot_a import _fichiers_isoles
from tests.test_arborescence_modifications_g import form, contexte, refs
from tests.test_arborescence_saisie_lot_b import Formulaire

URL = '/locataires/ui_loc_complete/modifier'

def _params(interne):
    return {**contexte(), 'carte_interne': '1'} if interne else {}

def _champ(html):
    return Formulaire(html).inputs['quote_part_charges']

def _etat(db):
    with sqlite3.connect(db) as conn:
        return dict((r[0], r[1:]) for r in conn.execute(
            'SELECT id_locataire,quote_part_charges,identite_complete,notes FROM locataires'))

@pytest.mark.parametrize('interne', [False, True], ids=['classique', 'dans-arbre'])
@pytest.mark.parametrize('fraction,affiche', [(1.0, '100'), (0.0, '0'), (0.375, '37.5'), (0.3333, '33.33'), (None, '100')])
def test_get_affiche_fraction_en_pourcentage_sans_perdre_zero_ou_decimales(app_test, db_test, refs, interne, fraction, affiche):
    with sqlite3.connect(db_test) as conn:
        conn.execute("UPDATE locataires SET quote_part_charges=? WHERE id_locataire='ui_loc_complete'", (fraction,))
    avant = _etat(db_test)
    page = app_test.get(URL, query_string=_params(interne))
    assert page.status_code == 200
    champ = _champ(page.get_data(as_text=True))
    assert champ['value'] == affiche
    assert (champ['min'], champ['max'], champ['step']) == ('0', '100', 'any')
    assert _etat(db_test) == avant

@pytest.mark.parametrize('interne', [False, True], ids=['classique', 'dans-arbre'])
@pytest.mark.parametrize('pourcentage,fraction', [('100', 1.0), ('0', 0.0), ('37.50', 0.375), ('33.333', 0.3333)])
def test_deux_refus_puis_succes_conservent_saisie_et_conversion_existante(app_test, db_test, refs, monkeypatch, interne, pourcentage, fraction):
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    page = app_test.get(URL, query_string=_params(interne))
    data = form(page.get_data(as_text=True), 'quote_part_charges')['data']
    data.update(quote_part_charges=pourcentage, identite_complete='Nom conservé après refus',
                notes='Note conservée après refus')
    avant = _etat(db_test)
    for email in ['adresse-invalide', 'encore-invalide']:
        response = app_test.post(URL, data={**data, 'email_contact': email})
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert 'alert-danger' in html
        assert _champ(html)['value'] == pourcentage
        data = form(html, 'quote_part_charges')['data']
        assert data['identite_complete'] == 'Nom conservé après refus'
        assert data['notes'] == 'Note conservée après refus'
        assert _etat(db_test) == avant
    response = app_test.post(URL, data={**data, 'email_contact': 'valide@example.invalid'})
    assert response.status_code == 302
    apres = _etat(db_test)
    assert apres['ui_loc_complete'] == (fraction, 'Nom conservé après refus', 'Note conservée après refus')
    assert {k: v for k, v in apres.items() if k != 'ui_loc_complete'} == {
        k: v for k, v in avant.items() if k != 'ui_loc_complete'}
    relu = _champ(app_test.get(URL, query_string=_params(interne)).get_data(as_text=True))
    assert float(relu['value']) == pytest.approx(fraction * 100)

@pytest.mark.parametrize('interne', [False, True], ids=['classique', 'dans-arbre'])
@pytest.mark.parametrize('pourcentage', [None, '', 'invalide', '-1', '101'])
def test_absence_et_valeur_invalide_ne_sont_pas_transformees_au_refus(app_test, db_test, refs, interne, pourcentage):
    page = app_test.get(URL, query_string=_params(interne))
    data = form(page.get_data(as_text=True), 'quote_part_charges')['data']
    data.update(email_contact='adresse-invalide', notes='Conserver cette note')
    if pourcentage is None:
        data.pop('quote_part_charges', None)
    else:
        data['quote_part_charges'] = pourcentage
    avant = _etat(db_test)
    response = app_test.post(URL, data=data)
    assert response.status_code == 200
    assert _champ(response.get_data(as_text=True))['value'] == (pourcentage or '')
    assert _etat(db_test) == avant
    data['email_contact'] = 'valide@example.invalid'
    response = app_test.post(URL, data=data)
    if pourcentage in (None, ''):

        assert response.status_code == 302
        assert _etat(db_test)['ui_loc_complete'][0] == 1.0
    else:
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert 'alert-danger' in html
        assert _champ(html)['value'] == pourcentage
        assert form(html, 'quote_part_charges')['data']['notes'] == 'Conserver cette note'
        assert _etat(db_test) == avant

@pytest.mark.parametrize('interne', [False, True], ids=['classique', 'dans-arbre'])
def test_ajout_valeur_non_numerique_refusee_puis_pourcentage_stocke(app_test, db_test, refs, interne):
    with sqlite3.connect(db_test) as conn:
        conn.execute("""INSERT INTO biens(id_bien,id_societe,adresse_complete,statut_bien,surface_m2,regime_location)
            VALUES ('QUOTE-VACANT','ui_soc_complete','Rue quote-part','Vacant',40,'Vide')""")
    page = app_test.get('/locataires/ajouter', query_string={**_params(interne), 'id_bien_affecte': 'QUOTE-VACANT'})
    data = {cle: attribut.get('value', '') for cle, attribut in Formulaire(page.get_data(as_text=True)).inputs.items()
            if attribut.get('type') == 'hidden'}
    data.update(id_locataire='QUOTE-NOUVEAU', identite_complete='Personne quote-part',
                id_bien_affecte='QUOTE-VACANT', date_entree_bail='2026-01-01',
                date_expiration_bail='2032-01-01', loyer_hc_bail='700', charges_bail='50',
                nb_mois_dg='1', statut_locataire='Actif', type_charges='Provision',
                quote_part_charges='invalide', notes='Note création conservée')
    avant = _etat(db_test)
    refus = app_test.post('/locataires/ajouter', data=data)
    assert refus.status_code == 200
    html = refus.get_data(as_text=True)
    assert 'doit être un nombre' in html
    assert _champ(html)['value'] == 'invalide'
    assert form(html, 'quote_part_charges')['data']['notes'] == 'Note création conservée'
    assert _etat(db_test) == avant
    succes = app_test.post('/locataires/ajouter', data={**data, 'quote_part_charges': '37.5'})
    assert succes.status_code == 302
    apres = _etat(db_test)
    assert apres.pop('QUOTE-NOUVEAU') == (0.375, 'Personne quote-part', 'Note création conservée')
    assert apres == avant
