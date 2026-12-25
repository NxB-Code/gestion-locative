"""Documentation retirée de la version publique."""
import io
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit
from werkzeug.datastructures import MultiDict
from tests.test_vc01_concurrence import browser, page, parent, repondre
from tests.test_vc06c_documents import docs, soup, snapshot

def transmettre(page, client, index=0):
    payload=page.evaluate('''async i => {
      const appel=fetches[i], data=[];
      for (const [key,value] of appel.options.body.entries()) {
        data.push(typeof value.arrayBuffer === 'function' ? [key, {filename:value.name, bytes:Array.from(new Uint8Array(await value.arrayBuffer()))}] : [key,value]);
      }
      return {url:appel.url,data};
    }''', index)
    data=MultiDict()
    for key,value in payload['data']:
        data.add(key,(io.BytesIO(bytes(value['bytes'])),value['filename']) if isinstance(value,dict) else value)
    cible=urlsplit(payload['url'])
    return client.post(cible.path + ('?' + cible.query if cible.query else ''), data=data)

def test_file_natif_refus_correction_succes_octets_reels(page,docs):
    client,path,folder=docs
    def servir_static(route):
        root=Path(__file__).resolve().parents[1]/'static'
        resource=(root/urlsplit(route.request.url).path.removeprefix('/static/')).resolve()
        assert resource.is_relative_to(root)
        route.fulfill(path=str(resource))
    page.route('**/static/**',servir_static)
    form=soup(client.get('/documents/C-D1/modifier?carte_interne=1')).select_one('form[data-form-document]')
    frame=parent(page,str(form))
    frame.locator('[name=notes]').fill('Brouillon navigateur')
    frame.locator('[name=date_expiration]').fill('2025-01-01')
    frame.locator('[name=fichier]').set_input_files({'name':'preuve.pdf','mimeType':'application/pdf','buffer':b'%PDF-1.4 natif\x00\xff'})
    frame.evaluate('window.fileInitial=document.querySelector("[name=fichier]").files[0]')
    before=snapshot(path,folder)
    frame.locator('button[type=submit]').click()
    response=transmettre(page,client)
    assert response.status_code==200 and 'data-carte-etat-saisie="refus"' in response.text
    repondre(page,html=response.text)
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    assert frame.evaluate('document.querySelector("[name=fichier]").files[0]===fileInitial')
    assert frame.locator('[name=notes]').input_value()=='Brouillon navigateur'
    assert snapshot(path,folder)==before
    frame.locator('[name=date_expiration]').fill('2027-01-01')
    frame.locator('button[type=submit]').click()
    response=transmettre(page,client,1)
    assert response.status_code==302
    with sqlite3.connect(path) as db:
        target=db.execute('SELECT chemin_fichier,notes FROM documents WHERE id_document="C-D1"').fetchone()
        assert target[1]=='Brouillon navigateur'
        assert db.execute('SELECT notes FROM documents WHERE id_document="C-D2"').fetchone()[0]=='Initial'
    assert (folder/target[0]).read_bytes()==b'%PDF-1.4 natif\x00\xff'
    result=client.get(response.location)
    repondre(page,1,html=result.text)
    assert page.evaluate('fetches.length')==2

def test_effet_partiel_garde_file_et_verrou_sans_retry(page,docs,monkeypatch):
    from routes import documents
    client,path,folder=docs
    form=soup(client.get('/documents/C-D1/modifier?carte_interne=1')).select_one('form[data-form-document]')
    frame=parent(page,str(form))
    frame.locator('[name=notes]').fill('Effet incertain conservé')
    frame.locator('[name=fichier]').set_input_files({'name':'partiel.pdf','mimeType':'application/pdf','buffer':b'%PDF-effet possible'})
    frame.evaluate('window.fileInitial=document.querySelector("[name=fichier]").files[0]')
    original=documents.execute
    def apres(*a,**k):
        original(*a,**k)
        raise RuntimeError('écriture fictive réussie, réponse échouée')
    monkeypatch.setattr(documents,'execute',apres)
    frame.locator('button[type=submit]').click()
    response=transmettre(page,client)
    assert response.status_code==500
    repondre(page,status=500,type='application/json',json=response.json)
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    assert frame.evaluate('document.querySelector("[name=fichier]").files[0]===fileInitial')
    assert frame.locator('[name=notes]').input_value()=='Effet incertain conservé'
    assert frame.locator('[data-carte-verification] a').get_attribute('target')=='_blank'
    assert frame.locator('button[type=submit]').is_disabled()
    frame.evaluate('document.querySelector("form").requestSubmit(); document.querySelector("form").submit()')
    assert page.evaluate('fetches.length')==1
    assert 'réessayer' not in frame.locator('[data-carte-verification]').inner_text().lower()
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT notes FROM documents WHERE id_document="C-D1"').fetchone()[0]=='Effet incertain conservé'
    assert any(p.read_bytes()==b'%PDF-effet possible' for p in folder.rglob('*') if p.is_file())
