"""Documentation retirée de la version publique."""
import json
import os
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit
from threading import Thread

import pytest
from tests.test_vc02_operations_contextuelles import operations
from tests.test_vc01_concurrence import browser, parent
from tests.test_vc05_rapprochement import semis, photo

@pytest.fixture
def banque(operations,browser,monkeypatch):
    from flask import request
    from werkzeug.serving import make_server
    client,path,data=semis(operations)
    events=[];errors=[];externes=[]
    def enregistrer(response):
        events.append({'method':request.method,'url':request.url,'status':response.status_code})
        return response
    monkeypatch.setitem(client.application.after_request_funcs,None,
                        [*client.application.after_request_funcs.get(None,[]),enregistrer])
    serveur=make_server('127.0.0.1',0,client.application,threaded=True)
    origine='http://127.0.0.1:'+str(serveur.server_port)
    thread=Thread(target=serveur.serve_forever,daemon=True);thread.start()
    page=browser.new_page(viewport={'width':1440,'height':1000})
    try:
        page.on('pageerror',lambda error:errors.append(str(error)))
        def servir(route):
            req=route.request;url=urlsplit(req.url)
            if not req.url.startswith(origine+'/'):
                externes.append(req.url);route.abort();return
            if url.path=='/carte-test-vc05':
                route.fulfill(content_type='text/html',body='<html><body>Parent de test VC05</body></html>');return
            route.continue_()
        page.context.route('**/*',servir)
        page.goto(origine+'/carte-test-vc05')
        page.evaluate('()=>{window.fetchNativeVC05=window.fetch;}')
        frame=parent(page)
        page.add_style_tag(content='iframe{width:100%;height:900px;border:0} #detail{width:100%}')
        url=origine+'/rapprochement?carte_interne=1&id_societe=VC-S1&statut=Non+rapproch%C3%A9&q=Dossier&page=1'
        page.evaluate('(url)=>{window.fetch=window.fetchNativeVC05;ficheInterneUrl=url;}',url)
        frame.goto(url,wait_until='networkidle')
        frame.evaluate('window.documentInitialVC05=document;window.formInitialVC05=document.getElementById("formMatcher")')
        yield page,frame,path,events
    finally:
        page.close()
        serveur.shutdown();serveur.server_close();thread.join(timeout=5)
    assert not errors,errors
    assert not externes,externes

def ouvrir_recherche(frame):
    """Documentation retirée de la version publique."""
    frame.locator('button[data-bs-target="#modalSuggestions"]').first.click()
    frame.wait_for_function("""() => {
        const fenetre = document.querySelector('#modalSuggestions.show .modal-dialog');
        return fenetre && getComputedStyle(fenetre).transform === 'none';
    }""")
    frame.locator('#sugg_manual_btn').click()
    frame.locator('#modalMatcher.show').wait_for(state='visible')

def choisir_flux(frame,nom='Dossier fictif 1'):
    ouvrir_recherche(frame)
    assert '100,00' in frame.locator('#matcher_montant').inner_text()
    frame.locator('#matcher_tbody tr').filter(has_text=nom).first.click()
    assert frame.locator('#formMatcher').get_attribute('data-carte-formulaire')=='vc05-/rapprochement/VC05-R1/matcher'
    frame.locator('#matcher_submit').click()

def preuve(nom,page,frame,path,events):
    out=os.environ.get('VC05_PREUVES')
    if out:
        p=Path(out);p.mkdir(parents=True,exist_ok=True)
        (p/(nom+'.json')).write_text(json.dumps({'http':events,'sql':photo(path)},ensure_ascii=False,indent=2),encoding='utf-8')
        (p/(nom+'.html')).write_text(frame.content(),encoding='utf-8')
        page.screenshot(path=str(p/(nom+'.png')),full_page=True)

def test_renderer_bancaire_panne_du_recalage_refus_visible_rien_d_ecrit_puis_repetition(banque,monkeypatch):
    """Documentation retirée de la version publique."""
    import db.loyers as loyers
    page,frame,path,events=banque
    original=loyers.recaler_chaine_locataire
    def panne(*args,**kwargs):
        raise sqlite3.OperationalError('Panne VC05 fictive du recalage dans la transaction')
    monkeypatch.setattr(loyers,'recaler_chaine_locataire',panne)
    avant=photo(path)
    choisir_flux(frame)
    frame.locator('#formMatcher[data-carte-etat-saisie="refus"]').wait_for()
    assert frame.evaluate('document===documentInitialVC05 && document.getElementById("formMatcher")===formInitialVC05')
    assert frame.locator('#matcher_id_transaction').input_value()=='VC-F1'
    assert 'abandonnée' in frame.locator('#formMatcher [data-carte-message-serveur]').first.inner_text()
    assert frame.locator('#matcher_submit').is_enabled()
    assert page.locator('.carto-fiche-erreur').count()==0
    assert photo(path)==avant
    assert [e['status'] for e in events if e['method']=='POST']==[422]
    preuve('renderer_panne_recalage',page,frame,path,events)
    monkeypatch.setattr(loyers,'recaler_chaine_locataire',original)

    with page.expect_response(lambda r:r.request.method=='POST' and urlsplit(r.url).path.endswith('/matcher'),timeout=60000):
        frame.evaluate('formInitialVC05.requestSubmit()')
    assert len([e for e in events if e['method']=='POST'])==2
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT total_encaisse_reel,rapproche FROM flux_financiers WHERE id_transaction='VC-F1'").fetchone()==(20000,1)
        assert db.execute('SELECT COUNT(*) FROM flux_paiements_details').fetchone()[0]==1

def test_impression_retablit_sections_sans_modifier_saisie(banque):
    page,frame,path,events=banque
    closed=frame.locator('details.fiche-section:not([open])').count()
    assert closed>0
    avant=frame.locator('form input[name=retour_liste]').first.input_value()
    frame.evaluate('window.dispatchEvent(new Event("beforeprint"))')
    assert frame.locator('details.fiche-section:not([open])').count()==0
    frame.evaluate('window.dispatchEvent(new Event("afterprint"))')
    assert frame.locator('details.fiche-section:not([open])').count()==closed
    assert frame.locator('form input[name=retour_liste]').first.input_value()==avant
    assert not [e for e in events if e['method']=='POST']
