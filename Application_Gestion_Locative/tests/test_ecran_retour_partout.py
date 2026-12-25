"""Documentation retirée de la version publique."""
import os

from bs4 import BeautifulSoup
from flask import Response

from services import navigation_unifiee as nav

LISTE = '/syndics'
AUTRE = '/gestionnaires'
TROISIEME = '/artisans'
FORMULAIRE = '/syndics/ajouter'

def _retour(reponse):
    lien = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').select_one('p.un-retour a')
    return lien

def _href(reponse):
    lien = _retour(reponse)
    return lien['href'] if lien else None

def _pile(client):
    with client.session_transaction() as s:
        return list(s.get(nav.CLE_PILE, []))

def _poser_pile(client, pile):
    with client.session_transaction() as s:
        s[nav.CLE_PILE] = pile

def test_a_puis_b_b_propose_le_retour_vers_a(app_test):
    premiere = app_test.get(LISTE)
    assert premiere.status_code == 200 and _retour(premiere) is None
    seconde = app_test.get(AUTRE)
    assert _href(seconde) == LISTE
    assert _retour(seconde).get_text(strip=True) == 'Retour'

def test_a_b_c_puis_clic_retour_tronque_la_pile(app_test):
    app_test.get(LISTE)
    app_test.get(AUTRE)
    c = app_test.get(TROISIEME)
    assert _href(c) == AUTRE
    assert _pile(app_test) == [LISTE, AUTRE, TROISIEME]
    b = app_test.get(_href(c))
    assert _href(b) == LISTE
    assert _pile(app_test) == [LISTE, AUTRE]

def test_recharger_la_page_ne_double_pas_la_pile(app_test):
    app_test.get(LISTE)
    app_test.get(AUTRE)
    app_test.get(AUTRE)
    assert _pile(app_test) == [LISTE, AUTRE]

def _liste_puis_formulaire(client):
    client.get(AUTRE)
    client.get(LISTE)
    formulaire = client.get(FORMULAIRE)
    return formulaire

def test_apres_envoi_reussi_le_retour_ne_ramene_jamais_au_formulaire(app_test):
    formulaire = _liste_puis_formulaire(app_test)
    assert _href(formulaire) == LISTE
    envoi = app_test.post(FORMULAIRE, data={'nom': 'Syndic Retour'}, headers={'Referer': 'http://localhost' + FORMULAIRE})
    assert envoi.status_code == 302 and envoi.headers['Location'].endswith(LISTE)
    assert FORMULAIRE not in _pile(app_test)
    liste = app_test.get(envoi.headers['Location'])
    assert _href(liste) == AUTRE
    assert FORMULAIRE not in liste.get_data(as_text=True).split('un-retour')[1].split('</p>')[0]

def test_envoi_sans_referent_retire_la_derniere_page_visitee(app_test):
    _liste_puis_formulaire(app_test)
    app_test.post(FORMULAIRE, data={'nom': 'Syndic Sans Referent'})
    assert _pile(app_test) == [AUTRE, LISTE]

def test_envoi_depuis_une_autre_origine_ne_retire_rien(app_test):
    _liste_puis_formulaire(app_test)
    app_test.post(FORMULAIRE, data={'nom': 'Syndic Etranger'}, headers={'Referer': 'http://autre.example/page'})
    assert _pile(app_test) == [AUTRE, LISTE, FORMULAIRE]

def test_envoi_refuse_garde_le_formulaire_et_propose_encore_le_retour(app_test):
    _liste_puis_formulaire(app_test)
    refus = app_test.post(FORMULAIRE, data={'nom': ''}, headers={'Referer': 'http://localhost' + FORMULAIRE})
    assert refus.status_code == 200
    assert _pile(app_test) == [AUTRE, LISTE, FORMULAIRE]
    assert _href(refus) == LISTE

def test_succes_json_du_mode_navigation_unifiee_retire_aussi_le_formulaire(app_test):
    _liste_puis_formulaire(app_test)
    reponse = app_test.post(FORMULAIRE, data={'nom': 'Syndic Json'},
                            headers={'X-Navigation-Unifiee': '1', 'Referer': 'http://localhost' + FORMULAIRE})
    assert reponse.get_json()['etat'] == 'succes'
    assert _pile(app_test) == [AUTRE, LISTE]

def test_json_statique_fetch_et_cadre_n_empilent_rien(app_test):
    app_test.get(LISTE)
    assert app_test.get('/api/ia/statut').status_code == 200
    app_test.get('/static/css/navigation_unifiee.css')
    app_test.get(AUTRE, headers={'Sec-Fetch-Dest': 'empty', 'Sec-Fetch-Mode': 'cors'})
    app_test.get(AUTRE, headers={'Sec-Fetch-Dest': 'iframe', 'Sec-Fetch-Mode': 'navigate'})
    app_test.get(AUTRE, headers={'X-Requested-With': 'XMLHttpRequest'})
    app_test.get(AUTRE + '?carte_interne=1')
    app_test.get('/page-qui-n-existe-pas')
    assert _pile(app_test) == [LISTE]

def test_navigation_du_navigateur_est_empilee(app_test):
    app_test.get(LISTE)
    app_test.get(AUTRE, headers={'Sec-Fetch-Dest': 'document', 'Sec-Fetch-Mode': 'navigate'})
    assert _pile(app_test) == [LISTE, AUTRE]

def test_reponses_non_html_ne_sont_pas_des_pages_completes(app_test):
    with app_test.application.test_request_context('/syndics'):
        page = Response('<!DOCTYPE html><html><body>x</body></html>', mimetype='text/html')
        assert nav._page_html_complete(page)
        assert not nav._page_html_complete(Response('<p>fragment</p>', mimetype='text/html'))
        assert not nav._page_html_complete(Response('{}', mimetype='application/json'))
        assert not nav._page_html_complete(Response('{"html": "<html><body>x</body></html>"}', mimetype='application/json'))
        assert not nav._page_html_complete(Response(b'%PDF', mimetype='application/pdf'))
        telechargement = Response('<html></html>', mimetype='text/html')
        telechargement.headers['Content-Disposition'] = 'attachment; filename=x.html'
        assert not nav._page_html_complete(telechargement)
        assert not nav._page_html_complete(Response('<html></html>', status=302, mimetype='text/html'))
        flux = Response((c for c in ['<html>']), mimetype='text/html')
        assert not nav._page_html_complete(flux)
        passthrough = Response(['<html>'], mimetype='text/html', direct_passthrough=True)
        assert not nav._page_html_complete(passthrough)

def test_le_jeton_nav_retour_prime_et_porte_le_meme_libelle(app_test):
    app_test.get(LISTE)
    with app_test.application.test_request_context(LISTE):
        jeton = nav.signer_retour(TROISIEME)
    reponse = app_test.get(AUTRE + '?nav_retour=' + jeton)
    lien = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').select_one('a[data-nav-retour]')
    assert lien['href'] == TROISIEME and lien.get_text(strip=True) == 'Retour'
    assert reponse.get_data(as_text=True).count('class="un-retour"') == 1
    assert _pile(app_test) == [LISTE, AUTRE]

def test_retour_portefeuille_prime_sur_la_pile(app_test):
    app_test.get(LISTE)
    reponse = app_test.get(AUTRE + '?origine=portefeuille&portefeuille_type=bien&portefeuille_id=B1')
    corps = reponse.get_data(as_text=True)
    assert 'data-testid="retour-portefeuille"' in corps
    assert 'data-nav-pile' not in corps

def test_pile_bornee_en_nombre_et_en_taille(app_test):
    assert (nav.PILE_MAX, nav.BUDGET_PILE, nav.SESSION_MAX_SANS_PILE) == (6, 800, 2000)
    for i in range(15):
        app_test.get(LISTE + '?q=' + 'x' * 60 + str(i))
    pile = _pile(app_test)
    assert len(pile) == nav.PILE_MAX
    assert pile[-1].endswith('14')
    _poser_pile(app_test, [])
    for i in range(10):
        app_test.get(LISTE + '?q=' + 'y' * 120 + str(i))
    pile = _pile(app_test)
    assert 2 <= len(pile) < nav.PILE_MAX
    assert len(nav.json.dumps(pile)) <= nav.BUDGET_PILE
    longue = LISTE + '?q=' + 'z' * (nav.ENTREE_MAX + 10)
    app_test.get(longue)
    assert _pile(app_test) == pile

def _taille_cookie(client):
    cookie = client.get_cookie('session')
    return len(cookie.value) if cookie else 0

def test_session_deja_grosse_la_pile_n_est_pas_ecrite_et_le_cookie_ne_grossit_pas(app_test):
    gros = os.urandom(1500).hex()
    app_test.get(LISTE, headers={'Sec-Fetch-Dest': 'empty'})
    with app_test.session_transaction() as s:
        s['import_demande_x'] = gros
    avant = _taille_cookie(app_test)
    app_test.get(LISTE)
    reponse = app_test.get(AUTRE)
    assert _pile(app_test) == []
    assert _retour(reponse) is None
    with app_test.session_transaction() as s:
        assert s['import_demande_x'] == gros
    assert _taille_cookie(app_test) <= avant

def test_session_devenue_grosse_retire_la_pile_existante(app_test):
    app_test.get(LISTE)
    app_test.get(AUTRE)
    assert _pile(app_test) == [LISTE, AUTRE]
    with app_test.session_transaction() as s:
        s['import_demande_x'] = os.urandom(1500).hex()
    avec_pile_et_grosse_cle = _taille_cookie(app_test)
    app_test.get(TROISIEME)
    assert _pile(app_test) == []
    assert _taille_cookie(app_test) < avec_pile_et_grosse_cle

def test_session_moyenne_garde_la_pile(app_test):
    with app_test.session_transaction() as s:
        s['import_demande_x'] = 'a' * 1500
    app_test.get(LISTE)
    assert _href(app_test.get(AUTRE)) == LISTE

def test_entrees_non_locales_de_la_session_sont_ignorees(app_test):
    _poser_pile(app_test, ['//evil.example/x', 'http://evil.example/y', 'javascript:alert(1)', 5])
    reponse = app_test.get(AUTRE)
    assert _retour(reponse) is None
    assert _pile(app_test) == [AUTRE]

def test_parametres_sensibles_ne_sont_pas_conserves_dans_la_pile(app_test):
    app_test.get(LISTE + '?q=a&csrf_token=secret&nav_retour=abc')
    assert _pile(app_test) == [LISTE + '?q=a']
