"""Documentation retirée de la version publique."""
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

from tests import aides_html
from tests.test_arborescence_actions_lot_a import _fichiers_isoles
from tests.test_arborescence_modifications_g import refs, form, Formulaires, contexte, etat_url

FICHES = [
    ('/societes/ui_soc_complete/modifier', 'objet_social', 'Objet complet intégré',
     'societes', 'id_societe', 'ui_soc_complete', 'mode_suivi_defaut', 'invalide'),
    ('/biens/ui_bien_complete/modifier', 'adresse_numero_rue', '24 rue Intégrée',
     'biens', 'id_bien', 'ui_bien_complete', 'mode_suivi_override', 'invalide'),
    ('/locataires/ui_loc_complete/modifier', 'notes', 'Note locataire intégrée',
     'locataires', 'id_locataire', 'ui_loc_complete', 'email_contact', 'email-invalide'),
]

@pytest.mark.parametrize('fiche', FICHES, ids=['societe', 'bien', 'locataire'])
def test_formulaire_integre_conserve_tous_les_champs_et_scripts(app_test, refs, fiche):
    url, champ, *_ = fiche
    classique = app_test.get(url, query_string=contexte()).get_data(as_text=True)
    response = app_test.get(url, query_string={**contexte(), 'carte_interne': '1'})
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert response.headers['X-Frame-Options'] == 'SAMEORIGIN'
    assert '<body class="layout-carte-interne"' in html

    assert 'data-testid="navigation-unifiee"' not in html
    assert 'class="topbar no-print"' not in html

    assert re.findall(r'<iframe[^>]*id="([^"]+)"', html) == re.findall(r'<iframe[^>]*id="([^"]+)"', classique)
    assert 'id="carto-data"' not in html
    assert '<body class="layout-unifiee">' in classique
    complet, integre = form(classique, champ), form(html, champ)
    assert set(integre['champs']) - {'carte_interne'} == set(complet['champs'])
    assert integre['data']['carte_interne'] == '1'
    assert integre['data']['csrf_token']
    assert parse_qs(urlsplit(integre['attrs']['action']).query)['carte_interne'] == ['1']
    assert 'bootstrap.bundle.min.js' in html and 'js/carte_interne.js' in html
    assert 'name="csrf-token"' in html
    assert not Formulaires(html).imbrications

    scripts = [texte for _attributs, texte in aides_html.scripts(classique)]
    metier = [s for s in scripts if 'formBienEdit' in s or 'formLocataireEdit' in s]
    assert all(script in html for script in metier)

@pytest.mark.parametrize('fiche', FICHES, ids=['societe', 'bien', 'locataire'])
def test_post_refus_et_succes_restent_dans_cadre_avec_csrf(app_test, db_test, refs, monkeypatch, fiche):
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    url, champ, valeur, table, cle, identifiant, invalide, mauvaise_valeur = fiche
    page = app_test.get(url, query_string={**contexte(), 'carte_interne': '1'})
    data = {**form(page.get_data(as_text=True), champ)['data'], champ: valeur}
    with sqlite3.connect(db_test) as conn:
        avant = conn.execute(f'SELECT {champ} FROM {table} WHERE {cle}=?', (identifiant,)).fetchone()[0]
    sans_csrf = {k: v for k, v in data.items() if k != 'csrf_token'}
    refus_csrf = app_test.post(url, data=sans_csrf)
    assert refus_csrf.status_code == 400
    assert refus_csrf.headers['X-Frame-Options'] == 'SAMEORIGIN'
    refus = app_test.post(url, data={**data, invalide: mauvaise_valeur})
    assert refus.status_code == 200
    html = refus.get_data(as_text=True)
    assert '<body class="layout-carte-interne" data-carte-interne-actualiser="1">' in html
    assert form(html, champ)['data'][champ] == valeur
    assert form(html, champ)['data']['carte_interne'] == '1'
    assert 'alert-danger' in html
    with sqlite3.connect(db_test) as conn:
        assert conn.execute(f'SELECT {champ} FROM {table} WHERE {cle}=?', (identifiant,)).fetchone()[0] == avant
    succes = app_test.post(url, data=data)
    assert succes.status_code == 302
    assert parse_qs(urlsplit(succes.location).query)['carte_interne'] == ['1']
    assert parse_qs(urlsplit(succes.location).query)['carte_retour_fragment'] == [urlsplit(succes.location).fragment]
    assert etat_url(succes.location) == json.loads(data['carte_etat'])
    with sqlite3.connect(db_test) as conn:
        assert conn.execute(f'SELECT {champ} FROM {table} WHERE {cle}=?', (identifiant,)).fetchone()[0] == valeur
    retour = app_test.get(succes.location)
    body = retour.get_data(as_text=True)
    assert retour.status_code == 200
    assert 'data-carte-interne-retour="1"' in body
    assert 'carte-interne-messages' in body and 'success' in body
    assert 'id="carto-data"' not in body and '<iframe' not in body
    with app_test.session_transaction() as session:
        assert any(categorie == 'success' for categorie, _ in session['_flashes'])

@pytest.mark.parametrize('marqueur', ['', '0', 'true', '2'])
def test_marqueur_autre_que_un_ne_change_pas_presentation(app_test, refs, marqueur):
    html = app_test.get('/biens/ui_bien_complete/modifier', query_string={'carte_interne': marqueur}).get_data(as_text=True)
    assert '<body class="layout-unifiee">' in html
    assert 'data-testid="navigation-unifiee"' in html
    assert 'js/carte_interne.js' not in html

def test_liens_get_formulaires_auxiliaires_et_fichiers(app_test, refs):
    from services.carte_interne import _NavigationHTML
    source = '''<a href="/biens/B/modifier?onglet=2#documents">Fiche</a>
<a href="#documents">Onglet</a><a href="https://externe.invalid/">Externe</a>
<a href="/documents/D/telecharger">Télécharger</a><a href="/export.csv" download>CSV</a>
<form action="/flux" method="get"><input name="bien" value="B"></form>
<form action="/societes/S/associes/enregistrer" method="post"><input name="csrf_token" value="jeton"></form>
<script>const lien = '<a href="/intact">';</script>'''
    with app_test.application.test_request_context('/biens/B/modifier?carte_interne=1'):
        html = _NavigationHTML(source, {'carte_interne': '1', 'origine': 'carte'}).resultat()
    parsed = Formulaires(html)
    params = parse_qs(urlsplit(parsed.liens[0]['href']).query)
    assert params == {'onglet': ['2'], 'carte_interne': ['1'], 'origine': ['carte']}
    assert urlsplit(parsed.liens[0]['href']).fragment == 'documents'
    assert parsed.liens[1]['href'] == '#documents'
    assert parsed.liens[2]['href'] == 'https://externe.invalid/'
    assert parsed.liens[3]['href'] == '/documents/D/telecharger' and parsed.liens[3]['target'] == '_blank'
    assert parsed.liens[4]['href'] == '/export.csv'
    for formulaire in parsed.forms:
        assert formulaire['data']['carte_interne'] == '1'
        assert formulaire['data']['origine'] == 'carte'
    assert "const lien = '<a href=\"/intact\">';" in html

def test_redirections_externes_et_reponses_fichier_inchangees(app_test, refs):
    from flask import Response
    hook = next(fn for fn in app_test.application.after_request_funcs[None] if fn.__name__ == 'propager_presentation_carte')
    with app_test.application.test_request_context('/biens/B/modifier?carte_interne=1'):
        externe = hook(Response(status=302, headers={'Location': 'https://externe.invalid/fichier'}))
        assert externe.location == 'https://externe.invalid/fichier'
        fichier = hook(Response(b'%PDF-fictif', mimetype='application/pdf', headers={'Content-Disposition': 'attachment; filename=fiche.pdf'}))
        assert fichier.data == b'%PDF-fictif'
        sans_marqueur = hook(Response(status=302, headers={'Location': '/biens/B/modifier#baux'}))
        assert parse_qs(urlsplit(sans_marqueur.location).query)['carte_interne'] == ['1']
        assert urlsplit(sans_marqueur.location).fragment == 'baux'

def test_signal_enfant_ne_cree_pas_son_propre_historique():
    script = (Path(__file__).resolve().parent.parent / 'static/js/carte_interne.js').read_text(encoding='utf-8')
    assert 'window.parent.postMessage(message, origine)' in script
    assert 'const courante = new URL(document.baseURI)' in script
    assert '"carte-interne-retour"' in script and '"carte-interne-navigation"' in script
    assert 'history.pushState(' not in script and 'history.replaceState(' not in script
    assert 'if (!event.defaultPrevented && envoyer(event.target, event.submitter))' in script

@pytest.mark.parametrize('destination,referent,redirection', [
    ('iframe', 'http://localhost/fiche', True),
    ('document', 'http://localhost/fiche', False),
    ('empty', 'http://localhost/fiche', False),
    ('iframe', 'https://externe.test/fiche', False),
    ('iframe', 'https://localhost/fiche', False),
])
def test_navigation_script_reprise_limitee_au_cadre_meme_origine(app_test, refs, destination, referent, redirection):
    params = {**contexte(), 'carte_interne': '1', 'note_privee': 'ne pas propager'}
    headers = {'Sec-Fetch-Dest': destination, 'Referer': referent + '?' + urlencode(params)}
    reponse = app_test.get('/regularisation/guide?annee=2025', headers=headers)
    if redirection:
        assert reponse.status_code == 302
        query = parse_qs(urlsplit(reponse.location).query)
        assert query['annee'] == ['2025']
        assert query['carte_interne'] == ['1']
        assert query['carte_etat'] == [params['carte_etat']]
        assert 'note_privee' not in query
        suite = app_test.get(reponse.location, headers=headers)
        assert suite.status_code == 200
        assert 'layout-carte-interne' in suite.get_data(as_text=True)
    else:
        assert reponse.status_code == 200
        assert '<body class="layout-unifiee">' in reponse.get_data(as_text=True)

def test_reessayer_page_erreur_interne_reste_un_lien_local(app_test, refs):
    from services.carte_interne import _NavigationHTML
    with app_test.application.test_request_context('/biens/B/modifier?carte_interne=1'):
        html = _NavigationHTML('<a href="javascript:location.reload()">Réessayer</a>',
                               {'carte_interne': '1'}).resultat()
    assert 'javascript:' not in html
    assert '/biens/B/modifier?carte_interne=1' in html
