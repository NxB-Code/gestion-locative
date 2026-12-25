"""Documentation retirée de la version publique."""
import json
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit, parse_qs

from werkzeug.datastructures import MultiDict

from tests.test_vc01_concurrence import APP, browser, page, parent, repondre
from tests.test_vc06c_documents import docs, soup

def rendu_widget(page, client, url):
    """Documentation retirée de la version publique."""
    parsed = soup(client.get(url))

    scripts = parsed.find_all('script')
    tete = [s for s in parsed.head.select('script:not([src])') if s.string and 'function adresseLocaleSure(' in s.string]
    assert len(tete) == 1, "la garde adresseLocaleSure doit être définie dans le <head> de la page rendue"
    for script in parsed.select('script[src]'):
        source = (APP / 'static' / urlsplit(script['src']).path.removeprefix('/static/')).resolve()
        if source.is_file() and 'adresseLocaleSure(' in source.read_text(encoding='utf-8'):
            assert scripts.index(tete[0]) < scripts.index(script), script['src']
    tete = [tete[0].string]
    for script in parsed.select('script[src]'):
        filename = urlsplit(script['src']).path.removeprefix('/static/')
        if filename in ('js/carte_interne.js', 'js/navigation_arborescence.js'):

            script.decompose()
            continue
        asset = (APP / 'static' / filename).resolve()
        assert asset.is_relative_to((APP / 'static').resolve()) and asset.is_file()
        script.attrs = {}
        script.string = asset.read_text(encoding='utf-8')
    garde = parsed.new_tag('script')
    garde.string = re.search(r'function adresseLocaleSure\(url\) \{.*?\n    \}', tete[0], re.S).group(0)
    parsed.body.insert(0, garde)
    body = parsed.body.decode_contents()
    frame = parent(page, body)
    frame.add_style_tag(path=str(APP / 'static/vendor/bootstrap/5.3.2/css/bootstrap.min.css'))
    page.set_viewport_size({'width': 1280, 'height': 1000})
    page.locator('iframe').evaluate("e=>{e.style.width='100%';e.style.height='940px'}")
    return frame

def fermer(modal):
    modal.evaluate("""el=>{
        delete el.dataset.testHidden;
        el.addEventListener('hidden.bs.modal',()=>el.dataset.testHidden='1',{once:true});
    }""")
    modal.get_by_role('button', name='Annuler', exact=True).click()
    modal.page.wait_for_function("""id=>document.querySelector('iframe').contentDocument
        .getElementById(id).dataset.testHidden==='1'""", arg=modal.get_attribute('id'))

def candidats(path):
    with sqlite3.connect(path) as db:
        db.execute("UPDATE documents SET annee_document=2020 WHERE id_document IN ('C-D1','C-D2')")

def archives(path):
    with sqlite3.connect(path) as db:
        return dict(db.execute("SELECT id_document,archive FROM documents WHERE id_document IN ('C-D1','C-D2') ORDER BY id_document"))

def dossier_preuves(tmp_path):

    folder = tmp_path / 'widgets_browser'
    folder.mkdir(parents=True, exist_ok=True)
    return folder

def preuve(tmp_path, name, value):
    (tmp_path / (name + '.json')).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')

def test_bulk_interne_vrai_bouton_formdata_cible_et_handler(page, docs, tmp_path):
    tmp_path = dossier_preuves(tmp_path)
    client, path, _ = docs
    candidats(path)
    frame = rendu_widget(page, client, '/documents/archivage?carte_interne=1')
    assert not frame.evaluate('carteInterneEtatSaisie().modifiee')
    frame.locator('.doc-checkbox[value="C-D2"]').check()
    assert frame.evaluate('carteInterneEtatSaisie().modifiee')
    frame.get_by_role('button', name='Archiver la selection', exact=True).click()
    modal = frame.locator('#modalArchiverMultiple')
    modal.wait_for(state='visible')
    assert modal.locator('#modalSelectionCount').inner_text() == '1'
    modal.screenshot(path=str(tmp_path / 'bulk_interne_confirmation.png'))
    modal.locator('#btnConfirmerArchiverMultiple').click()
    page.wait_for_function('fetches.length===1')
    sent = page.evaluate("""()=>({url:fetches[0].url,method:fetches[0].options.method,
        entries:Array.from(fetches[0].options.body.entries()),
        ids:fetches[0].options.body.getAll('ids[]')})""")
    assert sent['method'] == 'POST'
    assert sent['ids'] == ['C-D2']
    assert urlsplit(sent['url']).path == '/documents/archiver_multiple'
    assert frame.locator('#formArchiverMultiple').get_attribute('data-carte-formulaire') == 'document:archiver_multiple'
    target = urlsplit(sent['url'])
    response = client.post(target.path + ('?' + target.query if target.query else ''), data=MultiDict(sent['entries']))
    assert response.status_code == 302
    assert archives(path) == {'C-D1': 0, 'C-D2': 1}
    preuve(tmp_path, 'bulk_interne', {'method': sent['method'], 'ids': sent['ids'], 'status': response.status_code, 'archives': archives(path)})

def test_bulk_classique_fetch_json_conserve(page, docs, tmp_path):
    tmp_path = dossier_preuves(tmp_path)
    client, path, _ = docs
    candidats(path)
    frame = rendu_widget(page, client, '/documents/archivage')
    assert frame.locator('#formArchiverMultiple').count() == 0
    frame.evaluate("""()=>{
        window.jsonFetches=[];window.reloadCount=0;
        window.rechargerDepuisFiche=()=>window.reloadCount++;
        window.fetch=(url,options)=>new Promise(resolve=>jsonFetches.push({url,options,resolve}));
    }""")
    frame.locator('.doc-checkbox[value="C-D1"]').check()
    frame.get_by_role('button', name='Archiver la selection', exact=True).click()
    frame.locator('#btnConfirmerArchiverMultiple').click()
    frame.wait_for_function('jsonFetches.length===1')
    sent = frame.evaluate('()=>({url:jsonFetches[0].url,options:jsonFetches[0].options})')
    assert sent['options']['method'] == 'POST'
    assert sent['options']['headers']['Content-Type'] == 'application/json'
    assert json.loads(sent['options']['body']) == {'ids': ['C-D1']}
    response = client.post(sent['url'], json=json.loads(sent['options']['body']), headers=sent['options']['headers'])
    assert response.status_code == 200 and response.json == {'archive': 1}
    frame.evaluate('(data)=>jsonFetches[0].resolve({json:async()=>data})', response.json)
    frame.wait_for_function('reloadCount===1')
    assert archives(path) == {'C-D1': 1, 'C-D2': 0}
    preuve(tmp_path, 'bulk_classique', {'body': json.loads(sent['options']['body']), 'status': response.status_code, 'archives': archives(path), 'reloads': 1})

def test_sans_date_cible_reelle_saisie_et_refus_conserves(page, docs, tmp_path):
    tmp_path = dossier_preuves(tmp_path)
    client, path, _ = docs
    frame = rendu_widget(page, client, '/documents/sans_date?carte_interne=1')
    alerts = []
    page.on('dialog', lambda dialog: (alerts.append(dialog.message), dialog.accept()))
    modal = frame.locator('#modalDefinirAnnee')
    first = frame.locator('[data-bs-target="#modalDefinirAnnee"][data-doc-id="C-D1"]')
    second = frame.locator('[data-bs-target="#modalDefinirAnnee"][data-doc-id="C-D2"]')
    form = frame.locator('#formDefinirAnnee')
    first.click()
    assert form.get_attribute('data-carte-formulaire') == 'document:definir_annee:C-D1'
    fermer(modal)
    second.click()
    assert form.get_attribute('data-carte-formulaire') == 'document:definir_annee:C-D2'
    assert urlsplit(form.get_attribute('action')).path == '/documents/C-D2/definir_annee'
    frame.locator('#inputAnnee').fill('2022')
    fermer(modal)
    second.click()
    assert frame.locator('#inputAnnee').input_value() == '2022'
    modal.screenshot(path=str(tmp_path / 'sans_date_saisie_conservee.png'))
    modal.get_by_role('button', name="Enregistrer l'annee", exact=True).click()
    page.wait_for_function('fetches.length===1')
    sent = page.evaluate("()=>({url:fetches[0].url,annee:fetches[0].options.body.get('annee')})")
    assert urlsplit(sent['url']).path == '/documents/C-D2/definir_annee' and sent['annee'] == '2022'
    repondre(page, status=422, type='application/json', json={'carte_refus': {
        'version': 1, 'formulaire': 'document:definir_annee:C-D2',
        'action': '/documents/C-D2/definir_annee', 'message': 'Refus témoin sans écriture'}})
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    assert form.get_attribute('data-carte-etat-saisie') == 'refus'
    fermer(modal)
    first.click()
    assert len(alerts) == 1
    assert form.get_attribute('data-carte-formulaire') == 'document:definir_annee:C-D2'
    assert frame.locator('#inputAnnee').input_value() == '2022'
    assert not modal.is_visible()
    second.click()
    modal.wait_for(state='visible')
    assert frame.locator('#inputAnnee').input_value() == '2022'
    assert 'Refus témoin sans écriture' in form.inner_text()
    preuve(tmp_path, 'sans_date', {'key': form.get_attribute('data-carte-formulaire'), 'year': '2022', 'state': 'refus', 'target_change_blocked': len(alerts) == 1})

def test_sans_date_confirmation_archiver_meme_cible(page, docs, tmp_path):
    tmp_path = dossier_preuves(tmp_path)
    client, _, _ = docs
    frame = rendu_widget(page, client, '/documents/sans_date?carte_interne=1')
    alerts = []
    page.on('dialog', lambda dialog: (alerts.append(dialog.message), dialog.accept()))
    modal = frame.locator('#modalArchiverSansDate')
    first = frame.locator('[data-bs-target="#modalArchiverSansDate"][data-doc-id="C-D1"]')
    second = frame.locator('[data-bs-target="#modalArchiverSansDate"][data-doc-id="C-D2"]')
    first.click()
    assert frame.locator('#btnArchiverSansDate').is_disabled()
    fermer(modal)
    second.click()
    form = frame.locator('#formArchiverSansDate')
    assert form.get_attribute('data-carte-formulaire') == 'document:archiver_prudent:C-D2'
    frame.locator('#confirmArchiverSansDate').check()
    fermer(modal)
    second.click()
    assert frame.locator('#confirmArchiverSansDate').is_checked()
    assert frame.locator('#btnArchiverSansDate').is_enabled()
    fermer(modal)
    first.click()
    assert len(alerts) == 1 and not modal.is_visible()
    assert form.get_attribute('data-carte-formulaire') == 'document:archiver_prudent:C-D2'
    second.click()
    modal.screenshot(path=str(tmp_path / 'sans_date_confirmation_conservee.png'))
    frame.locator('#btnArchiverSansDate').click()
    page.wait_for_function('fetches.length===1')
    sent = page.evaluate("()=>({url:fetches[0].url,confirmation:fetches[0].options.body.get('confirmation_sans_date')})")
    assert urlsplit(sent['url']).path == '/documents/C-D2/archiver_prudent'
    assert sent['confirmation'] == 'on'
    preuve(tmp_path, 'sans_date_archiver', {'action': urlsplit(sent['url']).path, 'confirmation': sent['confirmation'], 'target_change_blocked': True})

def test_completude_details_dans_body_ne_replie_pas_documents(page, docs, tmp_path):
    from flask import render_template
    client, _, _ = docs
    with client.application.test_request_context('/biens/C-B1/modifier?carte_interne=1'):
        html = render_template('_documents_niveau3_tab.html', carte_interne=True,
            contexte_entite='bien', id_entite='C-B1', documents_niveau3=[], nb_direct=0, nb_multi=0,
            locataires_du_bien=[], documents_orphelins=[], retour_url='/biens/C-B1/modifier',
            completude_bien={'documents_attendus': 2, 'documents_presents': 1,
                'pourcentage': 50, 'niveau': 'jaune', 'liste_manquants': ['Document fictif absent'],
                'manquants_detail': [{'type_document': 'facture', 'label': 'Document fictif absent'}]})
    bootstrap = (APP/'static/vendor/bootstrap/5.3.2/js/bootstrap.bundle.min.js').read_text(encoding='utf-8')
    frame = parent(page, '<script>' + bootstrap + '</script>' + html)
    frame.add_style_tag(path=str(APP/'static/vendor/bootstrap/5.3.2/css/bootstrap.min.css'))
    page.set_viewport_size({'width': 1280, 'height': 1000})
    page.locator('iframe').evaluate("e=>{e.style.width='100%';e.style.height='940px'}")
    section = frame.locator('#collapse-documents-niveau3 > .card-body > details')
    assert section.count() == 1
    assert frame.locator('.card-header details').count() == 0
    assert section.locator('[role=alert]').count() == 1
    assert not section.locator('[role=alert]').is_visible()
    importer = frame.get_by_role('link', name='Importer nouveau document', exact=True)
    assert importer.is_visible()
    section.locator('summary').click()
    assert section.get_attribute('open') is not None
    assert section.locator('[role=alert]').is_visible()
    assert section.locator('.js-btn-importer-manquant').is_visible()
    assert importer.is_visible()
    assert 'show' in frame.locator('#collapse-documents-niveau3').get_attribute('class')
    for link in (importer, section.locator('.js-btn-importer-manquant')):
        target = urlsplit(link.get_attribute('href'))
        assert target.path == '/documents/importer'
        params = parse_qs(target.query)
        assert params['origine'] == ['bien'] and params['id_entite'] == params['bien'] == ['C-B1']
    payload = {'alert_inside_details': True, 'importer_after_open': importer.is_visible(),
               'documents_still_open': True, 'origine': urlsplit(importer.get_attribute('href')).query}
    section.locator('summary').click()
    assert not section.locator('[role=alert]').is_visible()
    assert importer.is_visible()
    proof_dir=dossier_preuves(tmp_path)
    page.screenshot(path=str(proof_dir/'completude_repliee_import_visible.png'), full_page=True)
    preuve(proof_dir, 'completude', payload)
