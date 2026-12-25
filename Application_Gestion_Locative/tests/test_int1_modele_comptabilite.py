"""Documentation retirée de la version publique."""
from __future__ import annotations

import pytest
from bs4 import BeautifulSoup

URLS = ['/comptabilite/?annee=%d', '/comptabilite/?onglet=vue-ensemble&annee=%d']

def _annee_proposee():
    """Documentation retirée de la version publique."""
    from routes.comptabilite import _annees_disponibles
    return _annees_disponibles()[-2]

def _fmt(centimes):
    """Documentation retirée de la version publique."""
    s = '{:,.2f}'.format(int(centimes) / 100).replace(',', ' ').replace('.', ',').replace('-', '−')
    return s + ' €'

@pytest.fixture
def societes(app_test):
    from db.core import execute
    execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC_INT1A', 'SCI Int1 A', 0)")
    execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC_INT1B', 'SCI Int1 B', 0)")

def _page(app_test, url):
    rv = app_test.get(url % _annee_proposee() if '%d' in url else url)
    assert rv.status_code == 200
    return BeautifulSoup(rv.get_data(as_text=True), 'html.parser')

def _texte(el):
    return ' '.join(el.get_text(' ', strip=True).split())

@pytest.mark.parametrize('url', URLS)
def test_trois_montants_egaux_aux_totaux(app_test, societes, url):
    from services.comptabilite_controle import dashboard_global
    totaux = dashboard_global(_annee_proposee())['totaux']
    page = _page(app_test, url)
    montants = page.select('[data-testid^="compta-montant-"]')
    assert [m['data-testid'] for m in montants] == [
        'compta-montant-revenus', 'compta-montant-depenses', 'compta-montant-solde']
    attendu = [_fmt(totaux['total_revenus_centimes']), _fmt(totaux['total_depenses_centimes']),
               _fmt(totaux['solde_centimes'])]
    assert [_texte(m) for m in montants] == attendu
    for m in montants:
        assert 'gl-montant-global' in m['class'] and 'ui-amount' in m['class']

    assert len(page.select('.gl-kpis > .gl-kpi')) == 4
    assert len(page.select('.gl-kpis .gl-kpi-valeur')) == 3

    texte = _texte(page)
    for mot in ('Excédent', 'Déficit', 'Équilibre'):
        assert mot not in texte

@pytest.mark.parametrize('url', URLS)
def test_trois_montants_distincts_solde_negatif(app_test, societes, monkeypatch, url):

    import routes.comptabilite as rc
    vrai = rc.dashboard_global

    def faux(annee, *a, **k):
        data = vrai(annee, *a, **k)
        data['totaux'] = {'total_revenus_centimes': 1234567, 'total_depenses_centimes': 2345678,
                          'solde_centimes': -1111111}
        return data
    monkeypatch.setattr(rc, 'dashboard_global', faux)
    montants = _page(app_test, url).select('[data-testid^="compta-montant-"]')
    assert [m['data-testid'] for m in montants] == [
        'compta-montant-revenus', 'compta-montant-depenses', 'compta-montant-solde']
    assert [_texte(m) for m in montants] == ['12 345,67 €', '23 456,78 €', '−11 111,11 €']
    assert '−' in _texte(montants[2]) and '-' not in _texte(montants[2])
    assert 'text-success' in montants[0]['class'] and 'text-danger' not in montants[0]['class']
    assert 'text-danger' in montants[2]['class'] and 'text-success' not in montants[2]['class']

def test_sans_annee_demandee_une_option_est_selectionnee(app_test, societes):
    page = _page(app_test, '/comptabilite/')
    select = page.select_one('[data-outils-fixe] select[name="annee"]')
    assert select is not None
    assert len(select.select('option[selected]')) == 1

@pytest.mark.parametrize('url', URLS)
def test_une_carte_de_compteurs_a_trois_liens(app_test, societes, url):
    page = _page(app_test, url)
    cartes = page.select('[data-testid="compta-compteurs"]')
    assert len(cartes) == 1
    liens = cartes[0].select('a[href]')
    assert [_texte(a.find('span')) for a in liens] == [
        'Paiements à vérifier', 'Alertes', 'Régularisations à vérifier']
    for a in liens:
        assert 'onglet=a-verifier' in a['href'] and 'annee=%d' % _annee_proposee() in a['href']
        assert 'btn' not in ' '.join(a.get('class', []))

@pytest.mark.parametrize('url', URLS)
def test_annee_sur_la_ligne_du_titre_sans_filtrer_ni_alertes(app_test, societes, url):
    page = _page(app_test, url)
    blocs = page.select('[data-outils-fixe]')
    assert len(blocs) == 1
    bloc = blocs[0]
    select = bloc.select_one('select[name="annee"]')
    assert select is not None
    assert [o['value'] for o in select.select('option')]
    assert select.select_one('option[selected]')['value'] == str(_annee_proposee())
    form = select.find_parent('form')
    assert form['method'].lower() == 'get'
    assert form.select_one('input[type="hidden"][name="onglet"]')['value'] == 'vue-ensemble'

    assert page.select_one('.gl-entete-page [data-outils-page]') is not None
    scripts = ' '.join(s.string or '' for s in page.find_all('script'))
    assert 'data-outils-page' in scripts and 'gl-annee' in scripts

    textes_boutons = [_texte(b) for b in page.select('button, a.btn, input[type="submit"]')]
    texte = _texte(page)
    for interdit in ('Filtrer', 'Réinitialiser', 'Voir les alertes'):
        assert not any(interdit in t for t in textes_boutons)
        assert interdit not in texte

@pytest.mark.parametrize('url', URLS)
def test_explication_repliee_derriere_un_i(app_test, societes, url):
    page = _page(app_test, url)
    cible = page.find(string=lambda t: t and 'Avance / consultation ponctuelle' in t)
    assert cible is not None
    details = cible.find_parent('details')
    assert details is not None and not details.has_attr('open')
    resume = details.find('summary')
    assert resume.get('title') and resume.get('aria-label')
    assert 'Vue globale comptable.' in _texte(details)

    assert not page.select('#contenu-principal .alert.alert-info')

@pytest.mark.parametrize('url', URLS)
def test_tableau_des_entites_et_liens_detail(app_test, societes, url):
    page = _page(app_test, url)
    table = page.select_one('[data-testid="compta-dashboard-table-responsive"] table.sortable')
    assert table is not None
    total = table.select_one('tfoot tr[data-testid="compta-dashboard-total"]')
    assert total is not None
    lignes = table.select('tbody tr')
    assert len(lignes) >= 2

    entetes = [_texte(th) for th in table.select('thead th')]
    assert 'Forme' in entetes and 'Baux actifs' not in entetes and 'Action' not in entetes
    assert entetes[-1] == ''
    assert [int(th['data-col']) for th in table.select('thead th[data-col]')] == list(range(6))

    liens = table.select('tbody a[href]')
    assert len(liens) == len(lignes)
    for a in liens:
        assert _texte(a) == 'Détail →'
        assert 'btn' not in ' '.join(a.get('class', []))
    assert 'Voir détail' not in ' '.join(_texte(a) for a in page.select('a'))

    assert table.select('.gl-repartition .gl-barre')

@pytest.mark.parametrize('url', URLS)
def test_baux_actifs_absent_de_la_vue_d_ensemble(app_test, societes, url):

    page = _page(app_test, url)
    assert 'Baux actifs' not in _texte(page)

@pytest.mark.parametrize('url', URLS)
def test_acces_rapides_en_liens_sobres(app_test, societes, url):
    page = _page(app_test, url)
    bloc = page.select_one('[data-testid="compta-acces-rapides"]')
    assert bloc is not None
    assert [_texte(a) for a in bloc.select('a[href]')] == [
        'Comptes et exercices', 'Rapprochements', 'Catégories comptables']
    for el in [bloc] + bloc.find_all(True):
        assert 'btn' not in ' '.join(el.get('class', []))
    assert 'Accès rapides' not in _texte(page)

    assert 'Synthèse par entité' not in _texte(page)

    carte = bloc.find_parent(class_='ui-table-card')
    assert carte is not None and carte.select_one('table.sortable')

CLES_COMPTEURS = [('nb_flux_non_rapproches', 0, 'gl-pastille-attention'),
                  ('nb_alertes_total', 1, 'gl-pastille-erreur'),
                  ('nb_regul_a_rapprocher', 2, 'gl-pastille-attention')]

def _avec_indicateurs(monkeypatch, valeurs):
    import routes.comptabilite as rc
    vrai = rc.dashboard_global

    def faux(annee, *a, **k):
        data = vrai(annee, *a, **k)
        data['indicateurs_globaux'] = dict(data['indicateurs_globaux'], **valeurs)
        return data
    monkeypatch.setattr(rc, 'dashboard_global', faux)

def _classes(el):
    return ' '.join(c for e in [el] + el.find_all(True) for c in e.get('class', []))

@pytest.mark.parametrize('cle,rang,classe_alerte', CLES_COMPTEURS)
def test_compteur_a_zero_en_succes_avec_coche(app_test, societes, monkeypatch, cle, rang, classe_alerte):
    _avec_indicateurs(monkeypatch, {c: 0 for c, _, _ in CLES_COMPTEURS})
    ligne = _page(app_test, URLS[1]).select('[data-testid="compta-compteurs"] a')[rang]
    valeur = ligne.find_all('span', recursive=False)[1]
    assert _texte(valeur) == '0 ✓' and 'gl-compteur-ok' in valeur['class']
    for alerte in ('gl-pastille', 'text-warning', 'text-danger', 'ui-status-red', 'ui-status-yellow'):
        assert alerte not in _classes(ligne)

@pytest.mark.parametrize('cle,rang,classe_alerte', CLES_COMPTEURS)
def test_compteur_positif_en_alerte(app_test, societes, monkeypatch, cle, rang, classe_alerte):
    _avec_indicateurs(monkeypatch, {c: 0 for c, _, _ in CLES_COMPTEURS} | {cle: 7})
    lignes = _page(app_test, URLS[1]).select('[data-testid="compta-compteurs"] a')
    valeur = lignes[rang].find_all('span', recursive=False)[1]
    assert _texte(valeur) == '7' and classe_alerte in valeur['class']
    assert '✓' not in _texte(lignes[rang])

    assert all('gl-pastille' not in _classes(a) for i, a in enumerate(lignes) if i != rang)
