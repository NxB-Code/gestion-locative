"""Documentation retirée de la version publique."""
import json
import sqlite3

import pytest
from bs4 import BeautifulSoup

import modules
import navigation

RUBRIQUES_ATTENDUES = [
    ('Banque et dépenses', [('depenses', 'Dépenses'), ('rapprochement', 'Relevés bancaires'),
                            ('compta_rappr', 'Rapprochements comptables'), ('controle_syndic', 'Contrôle du syndic')]),
    ('Comptabilité', [('compta_hub', 'Vue d’ensemble'), ('compta_balances', 'Balance'),
                      ('compta_cloture', 'Clôture'), ('compta_comptes_miroir', 'Comptes entre entités')]),
    ('Fiscalité', [('fiscal', 'Déclarations'), ('tva_controle', 'TVA'), ('das2_honoraires', 'Honoraires versés (DAS2)'),
                   ('calendrier_echeances', 'Calendrier des échéances')]),
    ('Analyse du portefeuille', [('rentabilite', 'Rentabilité'), ('tresorerie', 'Trésorerie prévisionnelle')]),
]
SORTIES = ['compta_socle', 'compta_cat', 'compta_taxe_fonciere', 'compta_faits_cloture', 'compta_controle']

PAGES_COMPTA = [
    ('/comptabilite', 'Vue d’ensemble'),
    ('/comptabilite/balances', 'Balance'),
    ('/comptabilite/cloture', 'Clôture'),
]

ANCIEN_MENU_ENDPOINTS = {
    'comptabilite.socle_comptes_exercices', 'comptabilite.hub_comptabilite', 'comptabilite.comptabilite_controle_vue',
    'comptabilite.categories_comptables_lecture', 'comptabilite_import.balances_liste', 'comptabilite_import.taxe_fonciere',
    'comptabilite_import.cloture_liste', 'comptabilite_import.faits_cloture', 'comptes_miroir.ecran',
    'comptabilite.calendrier_echeances', 'comptabilite.das2_honoraires', 'tva_controle.controle', 'fiscal.fiscal_hub',
}

@pytest.fixture
def monde(app_test, db_test):
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes(id_societe,nom_societe,forme_juridique,archive) "
                 "VALUES ('I4S','SCI fictive INT2 P4','SCI',0)")
    conn.commit()
    conn.close()
    return app_test

def _soupe(client, url):
    r = client.get(url)
    assert r.status_code == 200, (url, r.status_code)
    return BeautifulSoup(r.get_data(as_text=True), 'html.parser')

def _menu_finances(client):
    """Documentation retirée de la version publique."""
    soupe = _soupe(client, '/espace/finances?vue=fonctions')
    rubriques = []
    for section in soupe.select('section.un-hub-groupe'):
        liens = [(a['data-navid'], a['data-navlabel']) for a in section.select('a[data-navid]')]
        rubriques.append((section.find('h2').get_text(strip=True), liens))
    return rubriques

def _endpoint_de(app, href):
    chemin = href.split('?')[0].split('#')[0]
    return app.url_map.bind('localhost').match(chemin, method='GET')[0]

def _titres(client, url):
    soupe = _soupe(client, url)
    return soupe.title.get_text(strip=True), soupe.select_one('h1.un-page-title').get_text(strip=True)

def test_deux_rubriques_huit_lignes_dans_l_ordre(monde):
    rendu = _menu_finances(monde)
    assert rendu == RUBRIQUES_ATTENDUES

    assert [(titre, [libelle for _, libelle in lignes]) for titre, lignes in rendu if titre in ('Comptabilité', 'Fiscalité')] == [
        ('Comptabilité', ['Vue d’ensemble', 'Balance', 'Clôture', 'Comptes entre entités']),
        ('Fiscalité', ['Déclarations', 'TVA', 'Honoraires versés (DAS2)', 'Calendrier des échéances']),
    ]

def test_le_menu_des_onglets_porte_les_memes_rubriques(monde):
    """Documentation retirée de la version publique."""
    soupe = _soupe(monde, '/espace/finances?vue=fonctions')
    donnees = json.loads(soupe.find('script', id='navigation-menus-data').string)
    assert [(titre, list(ids)) for titre, ids in donnees['rubriques']['finances']] == \
        [(titre, [i for i, _ in lignes]) for titre, lignes in RUBRIQUES_ATTENDUES]

def test_les_pages_sorties_du_menu_restent_trouvables_par_la_recherche(monde):
    catalogue = {e['id']: e['libelle'] for e in navigation.catalogue_navigation() if e['groupe'] == 'finances'}
    assert set(SORTIES) <= set(catalogue)
    assert catalogue['compta_controle'] == 'Vue comptable de contrôle'
    assert 'Écritures' not in catalogue.values()

def test_chaque_page_sortie_a_un_lien_entrant_rendu(monde):
    """Documentation retirée de la version publique."""
    attendu = {
        'comptabilite.categories_comptables_lecture': ['/comptabilite'],
        'comptabilite.comptabilite_controle_vue': ['/comptabilite?onglet=par-entite', '/parametres/categories-comptables'],
        'comptabilite.socle_comptes_exercices': ['/comptabilite', '/comptabilite/cloture?id_societe=I4S'],
        'comptabilite_import.faits_cloture': ['/comptabilite/cloture'],
        'comptabilite_import.taxe_fonciere': ['/comptabilite/cloture'],
    }
    for endpoint, pages in attendu.items():
        for page in pages:
            soupe = _soupe(monde, page)
            cibles = {_endpoint_de(monde.application, a['href']) for a in soupe.select('a[href]')
                      if a['href'].startswith('/') and not a['href'].startswith('/static')}
            assert endpoint in cibles, (endpoint, page)

def test_les_liens_neufs_de_la_page_cloture_gardent_l_entite_et_sont_sobres(monde):
    soupe = _soupe(monde, '/comptabilite/cloture?id_societe=I4S')
    faits = soupe.select_one('a[data-testid="cloture-lien-faits"]')
    taxe = soupe.select_one('a[data-testid="cloture-lien-taxe-fonciere"]')
    assert faits.get_text(strip=True) == 'Faits de clôture' and taxe.get_text(strip=True) == 'Taxe foncière'
    assert _endpoint_de(monde.application, faits['href']) == 'comptabilite_import.faits_cloture'
    assert _endpoint_de(monde.application, taxe['href']) == 'comptabilite_import.taxe_fonciere'
    assert 'id_societe=I4S' in faits['href'] and 'id_societe=I4S' in taxe['href']
    for lien in (faits, taxe):
        assert 'btn' not in ' '.join(lien.get('class', []))

def test_module_coupe_les_liens_neufs_disparaissent(monde, db_test):
    from flask import render_template
    contexte = dict(societes=[], societe=None, exercices=[], exercice=None, arrete='', brut_arrete='', statuts={},
                    euros=str, date_fr=str, famille='', lignes=[], message='', lien_exercices=False, erreur_arrete='', liens={})
    with monde.application.test_request_context('/comptabilite/cloture'):
        assert 'cloture-lien-faits' in render_template('comptabilite_cloture.html', **contexte)
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO parametres (cle, valeur, id_societe) VALUES (?, '0', '')",
                 (modules.cle_parametre('compta_ailleurs'),))
    conn.commit()
    conn.close()
    with monde.application.test_request_context('/comptabilite/cloture'):
        html = render_template('comptabilite_cloture.html', **contexte)
    assert 'cloture-lien-faits' not in html and 'cloture-lien-taxe-fonciere' not in html

@pytest.mark.parametrize('url,titre', PAGES_COMPTA)
def test_libelle_du_menu_egal_titre_et_h1_de_la_page(monde, url, titre):
    assert _titres(monde, url) == (titre, titre)

def test_titre_pages_fiscalite(monde):
    """Documentation retirée de la version publique."""
    assert _titres(monde, '/fiscal/hub') == ('Déclarations', 'Déclarations')
    assert _titres(monde, '/tva/controle') == ('TVA', 'TVA')

def test_les_autres_pages_ne_nomment_plus_les_anciens_titres(monde):
    """Documentation retirée de la version publique."""
    for url in ('/comptabilite/balances', '/comptabilite/import-balance', '/comptabilite/saisie-balance'):
        assert 'Balances reçues' not in _soupe(monde, url).get_text(' ', strip=True), url
    categories = _soupe(monde, '/parametres/categories-comptables').get_text(' ', strip=True)
    assert 'Comptabilité de contrôle' not in categories and 'Vue comptable de contrôle' in categories

def test_homonyme_vue_d_ensemble_finances_et_pilotage_reste_distinct(monde):
    """Documentation retirée de la version publique."""
    from db.recherche import _items_navigation_recherche
    with monde.application.test_request_context('/'):
        items = [i for i in _items_navigation_recherche('vue d’ensemble', []) if i['label'] == 'Vue d’ensemble']
    textes = [str(i) for i in items]
    assert len(items) == 2 and any('Finances' in t for t in textes) and any('Pilotage' in t for t in textes)
    fil = _soupe(monde, '/comptabilite').select('ol.breadcrumb li')
    assert [li.get_text(' ', strip=True) for li in fil][-2:] == ['Finances', 'Vue d’ensemble']

def test_aucune_adresse_du_menu_ne_devient_injoignable(monde):
    nouveaux = {navigation._ENTREES[i][2] for _, lignes in _menu_finances(monde) for i, _ in lignes}
    sortis = {navigation._ENTREES[i][2] for i in SORTIES}
    assert ANCIEN_MENU_ENDPOINTS <= nouveaux | sortis
    assert sortis == ANCIEN_MENU_ENDPOINTS - nouveaux

def test_la_vue_comptable_de_controle_reste_servie_a_son_adresse(monde):
    """Documentation retirée de la version publique."""
    assert _titres(monde, '/comptabilite-controle') == ('Vue comptable de contrôle', 'Vue comptable de contrôle')

def test_la_vue_d_ensemble_mene_a_la_vue_comptable_de_controle(monde):
    """Documentation retirée de la version publique."""
    for url, avec_societe in (('/comptabilite?onglet=par-entite', False), ('/comptabilite?onglet=par-entite&id_societe=I4S', True)):
        lien = _soupe(monde, url).select_one('p[data-testid="compta-lien-vue-controle"] a')
        assert lien is not None, url
        assert lien.get_text(strip=True) == 'Vue comptable de contrôle'
        assert _endpoint_de(monde.application, lien['href']) == 'comptabilite.comptabilite_controle_vue'
        assert lien['href'].split('?')[0] == '/comptabilite-controle'
        assert ('id_societe=I4S' in lien['href']) == avec_societe, lien['href']
        assert 'btn' not in ' '.join(lien.get('class', []))
