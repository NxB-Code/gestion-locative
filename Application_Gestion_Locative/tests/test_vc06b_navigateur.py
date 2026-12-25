"""Documentation retirée de la version publique."""
import io
from bs4 import BeautifulSoup
import pytest
from .test_vc01_concurrence import browser, page, parent, repondre
from .test_vc06b_maintenance import maintenance, _post

@pytest.mark.parametrize('issue', ['refus','verification'])
def test_edl_fichier_natif_conserve_sur_reponse_metier(page, maintenance, monkeypatch, issue):
    from routes import edl
    client,_,_=maintenance
    url='/bien/M-B1/edl/nouveau?carte_interne=1'
    html=client.get(url).text
    form=BeautifulSoup(html,'html.parser').select_one('form[data-carte-formulaire]')
    frame=parent(page,str(form))
    frame.locator('[name=id_locataire]').select_option('M-L3')
    frame.locator('[name=date_edl]').fill('2026-09-06')
    frame.locator('[name=realise_par]').fill('Expert fictif conservé')
    frame.locator('[name=document_edl]').set_input_files({'name':'pv.pdf','mimeType':'application/pdf','buffer':b'%PDF-1.4 FICTIF'})
    frame.evaluate('window.fileInitial=document.querySelector("[name=document_edl]").files[0]')
    frame.get_by_role('button',name='Créer et compléter').click()
    assert page.evaluate('fetches.length')==1
    assert page.evaluate('fetches[0].options.body.get("realise_par")')=='Expert fictif conservé'
    if issue=='refus':
        monkeypatch.setattr(edl,'save_uploaded_file',lambda *a: ('',None))
    else:
        def apres_creation(*a,**k):
            raise RuntimeError('audit indisponible après création fictive')
        monkeypatch.setattr(edl,'enregistrer_action',apres_creation)
    response,_=_post(client,url,{'id_locataire':'M-L3','date_edl':'2026-09-06','realise_par':'Expert fictif conservé','document_edl':(io.BytesIO(b'%PDF-1.4 FICTIF'),'pv.pdf')})
    assert response.status_code==(422 if issue=='refus' else 500)
    repondre(page,status=response.status_code,type='application/json',json=response.json)
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    assert frame.evaluate('document.querySelector("[name=document_edl]").files[0]===fileInitial')
    assert frame.locator('[name=realise_par]').input_value()=='Expert fictif conservé'
    assert frame.evaluate('carteInterneEtatSaisie().modifiee')
    if issue=='verification':
        assert frame.locator('[data-carte-verification] a').get_attribute('target')=='_blank'
        assert frame.get_by_role('button',name='Créer et compléter').is_disabled()
    else:
        assert frame.locator('[role=alert]').is_visible()
        assert frame.get_by_role('button',name='Créer et compléter').is_enabled()
    assert page.evaluate('fetches.length')==1

def test_edl_confirmation_fusionnee_dans_le_formulaire_vivant(page, maintenance):
    client,_,eid=maintenance
    url=f'/edl/{eid}?carte_interne=1'
    soup=BeautifulSoup(client.get(url).text,'html.parser')
    section=soup.select_one('#edl-edition')
    frame=parent(page,str(section))
    page.on('dialog',lambda dialogue: dialogue.accept())
    frame.get_by_role('button',name="Valider l'EDL",exact=True).click()
    response,form=_post(client,url,{},'#formValiderEdl')
    assert response.status_code==200
    repondre(page,html=response.text)
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    assert not frame.is_detached()
    assert frame.locator('#formValiderEdl [data-carte-confirmation] [name=force]').input_value()=='1'
    assert frame.locator('#formValiderEdl').get_attribute('data-carte-etat-saisie')=='confirmation'
    frame.get_by_role('button',name='Valider quand même',exact=False).click()
    assert page.evaluate('fetches.length')==2
    assert page.evaluate('fetches[1].options.body.get("force")')=='1'
    assert page.evaluate('fetches[1].options.body.get("csrf_token")')

    repondre(page,1,status=422,type='application/json',json={'carte_refus':{'version':1,'formulaire':f'edl-valider-{eid}','action':f'/edl/{eid}/valider','message':'Fin du contrôle fictif'}})
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')

def test_panneaux_reels_liste_avant_details_et_edition_accessible(browser, maintenance):
    from pathlib import Path
    from urllib.parse import urlsplit
    client,_,eid=maintenance
    screenshots=Path(__file__).resolve().parents[5] / 'Preuves' / 'Vues_Contextuelles_2026-09-06' / 'vc06b_visuel'
    screenshots.mkdir(parents=True,exist_ok=True)
    page=browser.new_page(viewport={'width':980,'height':760})
    errors=[]
    page.on('pageerror',lambda error: errors.append(str(error)))
    page.on('dialog',lambda dialog: dialog.accept())
    def servir(route):
        url=urlsplit(route.request.url)
        if url.netloc!='maintenance-vc06b.test' or route.request.method!='GET':
            route.abort()
            return
        response=client.application.test_client().get(url.path+('?' + url.query if url.query else ''))
        route.fulfill(status=response.status_code,body=response.data,content_type=response.content_type)
    page.route('**/*',servir)
    try:
        for family in ('travaux','sinistres','artisans'):
            page.goto(f'http://maintenance-vc06b.test/{family}?carte_interne=1')
            table=page.locator('table').first
            assert table.is_visible()
            assert table.bounding_box()['y']<500
            assert page.locator(f'#{family}-complements').bounding_box()['y']>table.bounding_box()['y']
            page.screenshot(path=str(screenshots/(family+'.png')),full_page=True)
        page.goto('http://maintenance-vc06b.test/travaux/M-T1/modifier?carte_interne=1&vue_fiche=lecture')
        assert page.locator('[name=description]').is_hidden()
        page.screenshot(path=str(screenshots/'travaux_consultation.png'),full_page=True)
        page.locator('#travaux-edition > summary').click()
        assert page.locator('[name=description]').is_visible()
        page.locator('[name=description]').fill('Brouillon de vérification visuelle')
        page.goto(f'http://maintenance-vc06b.test/edl/{eid}?carte_interne=1&vue_fiche=lecture')
        assert page.locator('[name=compteur_eau]').is_hidden()
        page.screenshot(path=str(screenshots/'edl_consultation.png'),full_page=True)
    finally:
        page.close()
    assert not errors,errors
