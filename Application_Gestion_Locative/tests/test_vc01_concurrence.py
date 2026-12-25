"""Documentation retirée de la version publique."""
import re
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

APP = Path(__file__).resolve().parents[1]
PARENT = (APP / 'static/js/cartographie_patrimoine.js').read_text(encoding='utf-8')

def fonction(nom):
    debut = re.search(r'^( +)(?:async )?function ' + nom + r'\(', PARENT, re.M)
    fin = re.search(r'^' + debut.group(1) + r'}', PARENT[debut.end():], re.M)
    return PARENT[debut.start():debut.end() + fin.end()]

FORM_A = '''<form id="A" method="post" enctype="multipart/form-data" data-carte-formulaire="A" action="/edition">
  <input name="titre" value="Initial"><input type="file" name="pieces" multiple>
  <input type="hidden" name="csrf_token" value="CSRF-FICTIF">
  <input type="hidden" name="repetee" value="1"><input type="hidden" name="repetee" value="2">
  <input type="hidden" name="metier" value="avant"><input name="inactif" value="ignore" disabled>
  <button name="action" value="enregistrer">Enregistrer A</button></form>'''
FORM_B = '''<form id="B" method="post" data-carte-formulaire="B" action="/associes/ajouter">
  <input name="associe" value="Fictif"><button>Enregistrer B</button></form>'''

@pytest.fixture(scope='module')
def browser():
    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True)
        yield navigateur
        navigateur.close()

@pytest.fixture
def page(browser):
    p = browser.new_page()
    p.route('http://correction-vc01.test/**', lambda route: route.fulfill(content_type='text/html', body='<body>Fictif</body>'))
    p.goto('http://correction-vc01.test/carte')
    erreurs = []
    p.on('pageerror', lambda erreur: erreurs.append(str(erreur)))
    yield p
    p.close()
    assert not erreurs, erreurs

def parent(page, html=FORM_A):
    page.set_content('''<div id="detail" class="carto-detail-inline"><button class="carto-fiche-retour">Retour</button>
      <div id="grid"></div><div id="destinations"></div><iframe id="fiche"></iframe>
      <a href="/autre">Autre fiche</a></div><button data-detail-type="bien" data-detail-id="B">Noeud B</button>''')
    page.evaluate('''() => {
      window.ficheInterne=document.querySelector('iframe');window.selectedEl=document.querySelector('[data-detail-type]');
      window.ficheInterneUrl='http://correction-vc01.test/edition';window.requeteFiche=0;
      window.soumissionFicheEnCours=false;window.carteDoitActualiser=false;window.navigationFicheApresPost=null;
      window.detailContainerInline=document.querySelector('#detail');window.detailGrid=document.querySelector('#grid');
      window.detailDestinations=document.querySelector('#destinations');window.navigationAutorisee=false;
      window.decisionsGesteCarte=new WeakMap();
      window.positionHistorique=0;window.restaurationHistorique=false;window.etatUrlApplique='';
      window.navigationHistoriqueFiche=null;
      window.etatNavigationCarte=()=>({v:1});window.modeDetail='inline';
      window.positionnerDetailInline=()=>{};window.escapeHtml=s=>s.replaceAll('&','&amp;').replaceAll('"','&quot;');
      window.rafraichirCarte=()=>{window.reloaded=true};window.reloaded=false;
      window.fetches=[];window.fetch=(url,options)=>new Promise((resolve,reject)=>fetches.push({url,options,resolve,reject}));
      window.repondre=(n,configuration={})=>{
        const html=configuration.html || '<html><head></head><body id="resultat">Cible</body></html>';
        fetches[n].resolve({url:configuration.url || fetches[n].url,ok:!configuration.status || configuration.status<400,
          status:configuration.status || 200,redirected:!!configuration.redirected,
          headers:new Headers({'Content-Type':configuration.type || 'text/html'}),
          text:()=>configuration.corpsDiffere ? new Promise(resolve=>window.livrerCorps=resolve) : Promise.resolve(html),
          json:async()=>configuration.json});
      };
    }''')
    names = ['ecrireHistorique', 'etatSaisieFiche', 'autoriserDepartFiche', 'restaurerHistoriqueFiche', 'garderGesteCarte',
             'afficherDocumentFiche', 'afficherErreurFiche', 'chargerFicheInterne', 'transporterFicheCarte',
             'restaurerFragmentTransporte', 'urlEcranFiche', 'surChangementHash', 'ouvrirLienDansCarte',
             'ouvrirFicheInterne', 'urlFicheDansCarte', 'fermerFicheInterne']
    page.add_script_tag(content='\n'.join(fonction(n) for n in names))
    frame = page.frames[1]
    frame.set_content('<base href="http://correction-vc01.test/edition"><body>' + html +
                      '<a href="/cible">Liste</a><a href="/cible2">Liste 2</a></body>')
    frame.add_script_tag(path=str(APP / 'static/js/carte_interne.js'))
    frame.evaluate('window.documentInitial=document;window.formInitial=document.querySelector("form")')
    return frame

def modifier(frame, texte='Saisie à conserver'):
    frame.locator('[name=titre]').fill(texte)
    frame.locator('[name=pieces]').set_input_files([
        {'name': 'preuve.txt', 'mimeType': 'text/plain', 'buffer': b'FICHIER FICTIF A'},
        {'name': 'preuve2.txt', 'mimeType': 'text/plain', 'buffer': b'FICHIER FICTIF B'}])
    frame.evaluate('window.filesInitiaux=Array.from(document.querySelector("[name=pieces]").files)')

def conserve(frame, texte='Saisie à conserver'):
    assert not frame.is_detached()
    assert frame.evaluate('document===documentInitial && document.querySelector("form")===formInitial')
    assert frame.locator('[name=titre]').input_value() == texte
    assert frame.evaluate('Array.from(document.querySelector("[name=pieces]").files).every((f,i)=>f===filesInitiaux[i])')
    assert frame.evaluate('async()=>await Promise.all(Array.from(document.querySelector("[name=pieces]").files).map(f=>f.text()))') == ['FICHIER FICTIF A', 'FICHIER FICTIF B']

def dialogs(page, decisions):
    messages = []
    choix = iter(decisions)
    def traiter(dialog):
        messages.append(dialog.message)
        dialog.accept() if next(choix) else dialog.dismiss()
    page.on('dialog', traiter)
    return messages

def repondre(page, n=0, **configuration):
    page.evaluate('(p)=>repondre(p.n,p.configuration)', {'n': n, 'configuration': configuration})

def resultat(page):
    page.wait_for_function('ficheInterne.contentDocument.querySelector("#resultat")!==null')

@pytest.mark.parametrize('abandon', [False])
@pytest.mark.parametrize('corps_differe', [False, True])
def test_get_lent_saisie_et_file_apres_depart(page, abandon, corps_differe):
    frame = parent(page)
    messages = dialogs(page, [abandon])
    taille = page.evaluate('history.length')
    frame.get_by_text('Liste', exact=True).click()
    if corps_differe:
        repondre(page, corpsDiffere=True)
        page.wait_for_function('typeof livrerCorps==="function"')
    modifier(frame)
    if corps_differe:
        page.evaluate('livrerCorps("<body id=resultat>Cible</body>")')
    else:
        repondre(page)
    page.wait_for_function('fetches.length===1')
    if abandon:
        resultat(page)
        assert frame.is_detached()
        assert page.evaluate('history.length') == taille + 1
    else:
        conserve(frame)
        assert page.evaluate('history.length') == taille
    assert len(messages) == 1

def test_deux_get_rapides_reponse_ancienne_jamais_appliquee(page):
    frame = parent(page)
    messages = dialogs(page, [False])
    frame.get_by_text('Liste', exact=True).click()
    frame.get_by_text('Liste 2', exact=True).click()
    modifier(frame)
    repondre(page, 0)
    assert not frame.is_detached() and messages == []
    repondre(page, 1)
    conserve(frame)
    assert len(messages) == 1
    assert page.evaluate('fetches.length') == 2

def test_get_accord_initial_ne_couvre_pas_nouvelle_saisie(page):
    frame = parent(page)
    modifier(frame)
    messages = dialogs(page, [True, False])
    frame.get_by_text('Liste', exact=True).click()
    frame.locator('[name=titre]').fill('Nouvelle saisie après accord')
    repondre(page)
    conserve(frame, 'Nouvelle saisie après accord')
    assert len(messages) == 2

@pytest.mark.parametrize('abandon', [False, True])
def test_get_retour_carte_recontrole_avant_rechargement(page, abandon):
    frame = parent(page)
    messages = dialogs(page, [abandon])
    frame.get_by_text('Liste', exact=True).click()
    modifier(frame)
    repondre(page, url='http://correction-vc01.test/cartographie-patrimoine', redirected=True)
    assert page.evaluate('reloaded') is abandon
    if not abandon:
        conserve(frame)
    assert len(messages) == 1

@pytest.mark.parametrize('abandon', [False])
def test_post_b_voisin_a_sale_file_avant_envoi(page, abandon):
    frame = parent(page, FORM_A + FORM_B)
    messages = dialogs(page, [abandon])
    modifier(frame)
    frame.get_by_text('Enregistrer B', exact=True).click()
    if abandon:
        assert page.evaluate('fetches.length') == 1
        repondre(page)
        resultat(page)
        assert frame.is_detached()
    else:
        frame.wait_for_function('!carteInterneEtatSaisie().enCours')
        assert page.evaluate('fetches.length') == 0
        conserve(frame)
        assert frame.locator('#B button').is_enabled()
    assert len(messages) == 1

@pytest.mark.parametrize('abandon', [False])
def test_post_b_saisie_voisine_commence_pendant_envoi(page, abandon):
    frame = parent(page, FORM_A + FORM_B)
    messages = dialogs(page, [abandon])
    frame.get_by_text('Enregistrer B', exact=True).click()
    modifier(frame)
    repondre(page)
    if abandon:
        resultat(page)
    else:
        frame.wait_for_function('!carteInterneEtatSaisie().enCours')
        conserve(frame)
        assert frame.locator('#B button').is_enabled()
    assert len(messages) == 1
    assert page.evaluate('fetches.length') == 1

def test_post_b_accord_initial_ne_couvre_pas_nouvelle_saisie_a(page):
    frame = parent(page, FORM_A + FORM_B)
    messages = dialogs(page, [True, False])
    modifier(frame)
    frame.get_by_text('Enregistrer B', exact=True).click()
    frame.locator('[name=titre]').fill('Encore modifié après accord')
    repondre(page)
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    conserve(frame, 'Encore modifié après accord')
    assert len(messages) == 2

@pytest.mark.parametrize('clavier', [False, True])
def test_garde_capture_et_bubbling_meme_geste_puis_autre_geste(page, clavier):
    frame = parent(page)
    modifier(frame)
    messages = dialogs(page, [True, False])
    page.evaluate('document.addEventListener("click",garderGesteCarte,true); document.body.addEventListener("click",ouvrirLienDansCarte)')
    lien = page.get_by_text('Autre fiche', exact=True)
    lien.press('Enter') if clavier else lien.click()
    assert len(messages) == 1 and page.evaluate('fetches.length') == 1
    lien.press('Enter') if clavier else lien.click()
    assert len(messages) == 2 and page.evaluate('fetches.length') == 1
    conserve(frame)

@pytest.mark.parametrize('abandon', [False])
def test_ctrl_clic_bouton_reste_garde(page, abandon):
    frame = parent(page)
    modifier(frame)
    messages = dialogs(page, [abandon])
    page.evaluate('document.addEventListener("click",garderGesteCarte,true); document.querySelector("[data-detail-type]").addEventListener("click",fermerFicheInterne)')
    page.get_by_text('Noeud B', exact=True).click(modifiers=['Control'])
    assert len(messages) == 1
    if abandon:
        assert frame.is_detached()
    else:
        conserve(frame)

def test_refus_422_json_sans_formulaire_preserve_file_et_motif_texte(page):
    frame = parent(page)
    modifier(frame)
    frame.get_by_text('Enregistrer A', exact=True).click()
    motif = 'Refus métier témoin : dépendance active. <img src=x onerror="window.injecte=true">'
    repondre(page, status=422, type='application/json; charset=utf-8', json={
        'carte_refus': {'version': 1, 'formulaire': 'A', 'action': '/edition', 'message': motif}})
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    conserve(frame)
    alerte = frame.get_by_role('alert')
    assert alerte.inner_text() == motif
    assert alerte.locator('img').count() == 0
    assert alerte.evaluate('(e)=>document.activeElement===e')
    assert page.locator('.carto-fiche-erreur').count() == 0
    assert frame.evaluate('carteInterneEtatSaisie().modifiee')
    assert frame.locator('[name=inactif]').is_disabled()
    assert frame.locator('button').is_enabled()
    assert page.evaluate('fetches.length') == 1

def test_refus_422_preserve_controles_confirmation_200_precedente(page):
    frame = parent(page)
    modifier(frame)
    frame.get_by_text('Enregistrer A', exact=True).click()
    repondre(page, html='''<form method="post" action="/edition" data-carte-formulaire="A" data-carte-etat-saisie="confirmation">
      <p class="alert">Confirmation nécessaire</p><div data-carte-confirmation>
      <input name="precision" value=""><input name="accord" type="checkbox" required>
      </div></form>''')
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    frame.locator('[name=precision]').fill('Précision à conserver')
    frame.locator('[name=accord]').check()
    frame.evaluate('window.precisionInitiale=document.querySelector("[name=precision]")')
    frame.get_by_text('Enregistrer A', exact=True).click()
    repondre(page, 1, status=422, type='application/json', json={
        'carte_refus': {'version': 1, 'formulaire': 'A', 'action': '/edition', 'message': 'Refus précis'}})
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    conserve(frame)
    assert frame.locator('[name=precision]').input_value() == 'Précision à conserver'
    assert frame.evaluate('document.querySelector("[name=precision]")===precisionInitiale')
    assert frame.locator('[name=accord]').is_checked()
    assert frame.get_by_role('alert').inner_text() == 'Refus précis'
    assert page.evaluate('fetches.length') == 2

def test_post_suspend_depart_et_ne_rejoue_pas_apres_refus_422(page):
    frame = parent(page)
    modifier(frame)
    messages = dialogs(page, [])
    page.evaluate('document.addEventListener("click",garderGesteCarte,true); document.body.addEventListener("click",ouvrirLienDansCarte)')
    frame.get_by_text('Enregistrer A', exact=True).click()
    page.get_by_text('Autre fiche', exact=True).click()
    frame.evaluate('formInitial.requestSubmit()')
    assert page.evaluate('fetches.length') == 1
    assert 'Enregistrement en cours' in page.locator('.carto-fiche-erreur').inner_text()
    repondre(page, status=422, type='application/json', json={
        'carte_refus': {'version': 1, 'formulaire': 'A', 'action': '/edition', 'message': 'Refus précis'}})
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    conserve(frame)
    assert messages == [] and page.evaluate('fetches.length') == 1
    assert page.locator('.carto-fiche-erreur').count() == 0

@pytest.mark.parametrize('cas', ['500', 'reseau', '422_html', '422_cle', '422_action', '422_origine', '422_version'])
def test_resultat_incertain_ne_devient_pas_refus_certain(page, cas):
    frame = parent(page)
    modifier(frame)
    frame.get_by_text('Enregistrer A', exact=True).click()
    if cas == 'reseau':
        page.evaluate('fetches[0].reject(new Error("Réseau interrompu"))')
    elif cas == '500':
        repondre(page, status=500)
    elif cas == '422_html':
        repondre(page, status=422, html='<p class="alert">Non contractuel</p>')
    else:
        refus = {'version': 1, 'formulaire': 'A', 'action': '/edition', 'message': 'Ne pas attribuer ce refus'}
        if cas == '422_cle':
            refus['formulaire'] = 'B'
        elif cas == '422_action':
            refus['action'] = '/autre'
        elif cas == '422_origine':
            refus['action'] = 'https://autre.test/edition'
        else:
            refus['version'] = 2
        repondre(page, status=422, type='application/json', json={'carte_refus': refus})
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    conserve(frame)
    assert 'Résultat de l’enregistrement à vérifier' in page.locator('.carto-fiche-erreur').inner_text()
    assert frame.locator('[data-carte-retour-serveur]').count() == 0
    assert page.evaluate('fetches.length') == 1

def test_helper_422_sans_application_ni_db():

    import importlib.util
    from flask import Flask
    spec = importlib.util.spec_from_file_location('socle_carte_interne', APP / 'services/carte_interne.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    app = Flask('fixture_vc01_sans_db')
    with app.test_request_context('/archiver', method='POST'):
        reponse, statut = module.refus_carte_interne('archivage-1', '/archiver', 'Dépendance active')
        assert statut == 422 and reponse.mimetype == 'application/json'
        assert reponse.get_json() == {'carte_refus': {'version': 1, 'formulaire': 'archivage-1',
                                                   'action': '/archiver', 'message': 'Dépendance active'}}
