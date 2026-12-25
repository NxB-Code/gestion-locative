"""Documentation retirée de la version publique."""
import hashlib
import json
import os
import sqlite3
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

import pytest
from bs4 import BeautifulSoup
from tests.test_vc02_operations_contextuelles import operations, rendu, form_data
from tests.test_vc02_correction_operations import etat_db
from tests.test_vc01_concurrence import APP, browser, page, parent, repondre

ORIGIN = 'http://correction-vc01.test'
LISTE = '/flux?carte_interne=1&origine=carte&locataire=VC-L1&mois_debut=2026-08&mois_fin=2026-08&tri=total_appele&ordre=ASC&page=1'

def preuve(nom, html, result, page=None):
    dossier = os.environ.get('VC02_ACTION_PREUVES')
    if dossier:
        target = Path(dossier)
        target.mkdir(parents=True, exist_ok=True)
        (target / (nom + '.html')).write_text(html, encoding='utf-8')
        result['socle_sha256'] = hashlib.sha256((APP / 'static/js/carte_interne.js').read_bytes()).hexdigest()
        (target / (nom + '.json')).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        if page:
            page.screenshot(path=str(target / (nom + '.png')), full_page=True)

def formulaire_reel(page, response, url, data, selector='form[data-carte-formulaire]', script_contenant=''):
    soup = BeautifulSoup(response.text, 'html.parser')
    form = soup.select_one(selector)
    assert form and form.has_attr('action')
    retour = soup.select_one('[data-fiche-retour]')
    frame = parent(page, str(form) + (str(retour) if retour else ''))
    frame.locator('base').evaluate('(e,url)=>e.href=url', urljoin(ORIGIN, url))
    page.evaluate('(url)=>ficheInterneUrl=url', urljoin(ORIGIN, url))
    if script_contenant:

        (script,) = [s.string for s in soup.find_all('script') if s.string and script_contenant in s.string]
        frame.add_script_tag(content=script)
    frame.evaluate('''donnees => {
      for (const champ of formInitial.elements) {
        if (!(champ.name in donnees)) continue;
        if (['checkbox','radio'].includes(champ.type)) champ.checked=champ.value===donnees[champ.name];
        else champ.value=donnees[champ.name];
      }
    }''', data)
    return frame, form, retour

def soumettre(page, frame, client):
    page.on('dialog', lambda dialog: dialog.accept())
    frame.locator('form[data-carte-formulaire] button[type=submit]').click()
    page.wait_for_function('fetches.length===1')
    post = page.evaluate('''() => ({url:fetches[0].url, method:fetches[0].options.method,
      data:Object.fromEntries(fetches[0].options.body.entries())})''')
    assert post['method'] == 'POST' and post['data']['csrf_token']
    url = urlsplit(post['url'])
    response = client.post(url.path + ('?' + url.query if url.query else ''), data=post['data'])
    return response, post

def recevoir(page, frame, response, post):
    assert response.is_json
    repondre(page, status=response.status_code, type=response.mimetype, json=response.json, url=post['url'])
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    assert frame.evaluate('document===documentInitial && document.querySelector("form")===formInitial')
    assert page.locator('.carto-fiche-erreur').count() == 0
    assert frame.evaluate('carteInterneEtatSaisie().modifiee')

def verifier_retour(client, retour):
    assert retour
    href = retour.select_one('a[href]')['href']
    params = parse_qs(urlsplit(href).query)
    for key, value in {'locataire':'VC-L1', 'mois_debut':'2026-08', 'mois_fin':'2026-08',
                       'tri':'appele', 'ordre':'ASC', 'page':'1'}.items():
        assert params[key] == [value]
    with rendu(client) as captures:
        assert client.get(href).status_code == 200
    ctx = captures[-1][1]
    assert ctx['filtre_mois_debut'] == ctx['filtre_mois_fin'] == '2026-08'
    assert [row['id_transaction'] for row in ctx['flux']] == ['VC-F1']

def ouvrir_paiement(client):
    liste = client.get(LISTE)
    lien = BeautifulSoup(liste.text, 'html.parser').select_one('[data-testid=flux-table-contextuelle] a[href*="/paiement"]')['href']
    get = client.get(lien)
    data = form_data(get.text)
    data.update(montant='100.00', date_paiement='2026-08-20', mode_paiement='Virement',
                reference_paiement='CR1-PAIEMENT-UNIQUE', notes='Paiement CR1 fictif')
    retour_params = parse_qs(urlsplit(data['retour_liste']).query)
    attendus = parse_qs(urlsplit(LISTE).query)
    attendus['tri'] = ['appele']
    for key, value in attendus.items():
        assert retour_params[key] == value
    assert retour_params['societe'] == ['VC-S1'] and retour_params['bien'] == ['VC-B1']
    return get, lien, data

def test_cr1_paiement_depuis_liste_garde_verrou_consultation_et_retour(operations, monkeypatch, page):
    import routes.flux as route_flux
    client, path = operations
    client.application.config['WTF_CSRF_ENABLED'] = True
    get, lien, data = ouvrir_paiement(client)
    frame, form, retour = formulaire_reel(page, get, lien, data)
    avant = etat_db(path)
    original = route_flux.log_action

    def panne(*args, **kwargs):
        raise sqlite3.OperationalError('Panne CR1 fictive après paiement commité (journal)')
    monkeypatch.setattr(route_flux, 'log_action', panne)
    response, post = soumettre(page, frame, client)
    assert response.status_code == 500
    recevoir(page, frame, response, post)
    bloc = frame.locator('[data-carte-verification]')
    assert bloc.count() == 1 and 'Résultat à vérifier' in bloc.inner_text()
    assert frame.locator('form[data-carte-formulaire]').get_attribute('data-carte-etat-saisie') == 'a_verifier'
    assert frame.locator('button[type=submit]').is_disabled()
    assert frame.locator('[name=retour_liste]').input_value() == data['retour_liste']
    assert frame.locator('[name=reference_paiement]').input_value() == data['reference_paiement']
    assert frame.locator('[name=montant]').input_value() == '100.00'
    frame.evaluate('formInitial.requestSubmit();formInitial.submit()')
    assert page.evaluate('fetches.length') == 1
    monkeypatch.setattr(route_flux, 'log_action', original)
    dto = response.json['carte_verification']
    apres = etat_db(path)
    with rendu(client) as captures:
        consultation = client.get(dto['verification']['url'])
    assert captures[-1][1]['total_paye'] == 20000 and len(captures[-1][1]['paiements']) == 1
    assert apres == etat_db(path)
    assert apres['flux_financiers'][1] == avant['flux_financiers'][1]

    def popup_route(route):
        if route.request.resource_type == 'document':
            route.fulfill(content_type='text/html', body=consultation.text)
        else:
            route.abort()
    page.context.route('**/*', popup_route)
    with page.expect_popup() as opened:
        bloc.get_by_role('link').click()
    opened.value.wait_for_load_state()
    assert opened.value.url.endswith(dto['verification']['url'])
    opened.value.close()
    frame.evaluate('formInitial.submit()')
    assert page.evaluate('fetches.length') == 1 and frame.locator('button[type=submit]').is_disabled()
    verifier_retour(client, retour)
    preuve('r1_paiement_liste', get.text, {'get_url':lien, 'formulaire':dict(form.attrs),
        'post_reel':post, 'response_json':response.json, 'garde_reelle_acceptee':True,
        'verrou_apres_consultation':True, 'retour_liste':data['retour_liste'],
        'avant':avant, 'apres':apres, 'apres_consultation':etat_db(path)}, page)

def test_cr1_paiement_partiel_action_rendue_et_retour_periode(operations):
    client, path = operations
    client.application.config['WTF_CSRF_ENABLED'] = True
    get, lien, data = ouvrir_paiement(client)
    soup = BeautifulSoup(get.text, 'html.parser')
    form = soup.select_one('form[data-carte-formulaire]')
    response = client.post(form['action'], data=data)
    assert response.status_code == 302
    with sqlite3.connect(path) as db:
        assert dict(db.execute('SELECT id_transaction,total_encaisse_reel FROM flux_financiers')) == {'VC-F1':20000, 'VC-F2':10000}
        assert db.execute('SELECT COUNT(*) FROM flux_paiements_details').fetchone()[0] == 1
    verifier_retour(client, soup.select_one('[data-fiche-retour]'))
    assert parse_qs(urlsplit(form['action']).query).keys() <= {'carte_interne','origine','carte_noeud','carte_etat','carte_actualiser'}

@pytest.mark.parametrize('cause', ['dpe','chronologie'])
def test_cr1_revision_refus_recu_par_garde_puis_correction(operations, page, cause):
    client, path = operations
    client.application.config['WTF_CSRF_ENABLED'] = True
    with sqlite3.connect(path) as db:
        if cause == 'dpe':
            db.execute("UPDATE biens SET dpe_classe='F' WHERE id_bien='VC-B1'")
        else:
            db.execute("INSERT INTO historique_revisions(id_locataire,date_revision,ancien_loyer,nouveau_loyer) VALUES ('VC-L1','2026-08-31',49000,50000)")
    url = '/revision/manuelle?carte_interne=1&origine=carte&locataire=VC-L1'
    get = client.get(url)
    form = BeautifulSoup(get.text, 'html.parser').select_one('#formManuel')
    choice = next(o['value'] for o in form.select('select[name=irl_ref_cle] option') if o.get('value'))
    data = form_data(get.text, '#formManuel')
    data.update(irl_ref_cle=choice, irl_nouveau_cle=choice, nouveau_loyer='550.00' if cause=='dpe' else '500.00',
                date_revision='2026-09-01' if cause=='dpe' else '2026-08-20')
    assert data['id_locataire'] == 'VC-L1' and data['retour_liste'] == '/revision'
    frame, form, _ = formulaire_reel(page, get, url, data, '#formManuel',
                                     script_contenant='function demanderConfirmation')
    avant = etat_db(path)
    response, post = soumettre(page, frame, client)
    assert response.status_code == 422 and etat_db(path) == avant
    recevoir(page, frame, response, post)
    motif = response.json['carte_refus']['message']
    assert frame.locator('[data-carte-message-serveur]').inner_text() == motif
    assert frame.locator('#formManuel').get_attribute('data-carte-etat-saisie') == 'refus'
    assert frame.locator('[name=nouveau_loyer]').input_value() == data['nouveau_loyer']
    assert frame.locator('[name=id_locataire]').input_value() == 'VC-L1'
    assert frame.locator('button[type=submit]').is_enabled()
    data.update(nouveau_loyer='500.00', date_revision='2026-09-01')
    correction = client.post(form['action'], data=data)
    assert correction.status_code == 302
    apres = etat_db(path)
    assert apres['locataires'][1] == avant['locataires'][1]
    assert len(apres['historique_revisions']) == len(avant['historique_revisions'])+1
    preuve('r3_revision_'+cause, get.text, {'get_url':url, 'formulaire':dict(form.attrs), 'post_reel':post,
        'response_json':response.json, 'garde_reelle_acceptee':True, 'motif_visible':motif,
        'refus_sans_delta':True, 'correction_status':correction.status_code, 'avant':avant, 'apres':apres}, page)

def test_cr1_actions_voisines_explicites_et_champs_utiles(operations):
    client, path = operations
    for url, selector, attendu, champs in (
        ('/flux/ajouter?carte_interne=1&origine=carte&id_locataire=VC-L1', 'form[data-carte-formulaire^=flux_form]', '/flux/ajouter', {'id_locataire':'VC-L1'}),
        ('/flux/VC-F1/modifier?carte_interne=1&retour_liste=%2Fflux%3Fmois_debut%3D2026-08', 'form[data-carte-formulaire^=flux_form]', '/flux/VC-F1/modifier', {'id_locataire':'VC-L1'}),
        ('/regularisation/ajouter?carte_interne=1&locataire=VC-L1&annee=2026', 'form[data-carte-formulaire^=regularisation_form]', '/regularisation/ajouter', {'id_locataire':'VC-L1','annee':'2026'}),
        ('/dg/VC-L1?carte_interne=1&retour_liste=%2Fdg', '#formRestitutionDG', '/dg/VC-L1', {}),
        ('/indices-irl?carte_interne=1&added=IRL-T1-2026', 'form[data-carte-formulaire="indices_irl-1"]', '/indices-irl', {}),
        ('/depenses/VC-D1/modifier?carte_interne=1&retour_liste=%2Fdepenses%3Fannee%3D2026', 'form[data-carte-formulaire^=depense_form]', '/depenses/VC-D1/modifier', {'id_societe':'VC-S1'}),
    ):
        response = client.get(url)
        assert response.status_code == 200
        form = BeautifulSoup(response.text,'html.parser').select_one(selector)
        action = urlsplit(form['action'])
        assert action.path == attendu
        assert parse_qs(action.query).keys() <= {'carte_interne','origine','carte_noeud','carte_etat','carte_actualiser'}
        data = form_data(response.text, selector)
        for key, value in champs.items():
            assert data[key] == value
    response = client.get('/flux/VC-F1/paiement?carte_interne=1&retour_liste=https%3A%2F%2Fexterne.test%2Fflux')
    soup = BeautifulSoup(response.text,'html.parser')
    assert soup.select_one('[name=retour_liste]')['value'] == '/flux?locataire=VC-L1'
    assert 'externe.test' not in soup.select_one('form[data-carte-formulaire]')['action']
