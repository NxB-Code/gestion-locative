"""Documentation retirée de la version publique."""
import json
import re
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

APP = Path(__file__).resolve().parents[1]

def fonction(nom):
    source = (APP / 'static/js/cartographie_patrimoine.js').read_text(encoding='utf-8')
    debut = re.search(r'^( +)(?:async )?function ' + nom + r'\(', source, re.M)
    fin = re.search(r'^' + debut.group(1) + r'}', source[debut.end():], re.M)
    return source[debut.start():debut.end() + fin.end()]

@pytest.fixture
def navigateur():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.route('http://vc01.test/**', lambda route: route.fulfill(content_type='text/html', body='<html><body></body></html>'))
        page.goto('http://vc01.test/carte')
        yield page
        browser.close()

def enfant(page):
    page.set_content('''<iframe id="fiche"></iframe><script>
      window.requetes=[];
      window.transporterFicheCarte=(source,url,options)=>{window.requetes.push(options);
        return new Promise(resolve=>window.finir=resolve);};
      </script>''')
    frame = page.frames[1]
    frame.set_content('''<html><head><base href="http://vc01.test/flux/F/modifier?carte_interne=1"></head><body>
      <form method="post" enctype="multipart/form-data" data-carte-formulaire="flux-F" data-carte-etat-saisie="propre">
        <details><summary>Compléments</summary><details><summary>Pièces</summary>
        <input id="texte" name="texte" required value="Initial"><input name="pieces" type="file" multiple>
        </details></details><input name="calcul" value="ancien" disabled><input name="temoin" type="hidden" value="avant">
        <button type="submit">Enregistrer</button>
      </form></body></html>''')
    frame.add_script_tag(path=str(APP / 'static/js/carte_interne.js'))
    return frame

def test_vc01_dirty_retour_valeur_initiale_et_required_deplie(navigateur):
    frame = enfant(navigateur)
    assert frame.evaluate('carteInterneEtatSaisie().modifiee') is False
    frame.evaluate("document.querySelector('#texte').value='0'")
    assert frame.evaluate('carteInterneEtatSaisie().modifiee') is True
    frame.evaluate("document.querySelector('#texte').value='Initial'")
    assert frame.evaluate('carteInterneEtatSaisie().modifiee') is False
    frame.evaluate("document.querySelector('#texte').value=''; document.querySelector('form').requestSubmit()")
    assert frame.evaluate("Array.from(document.querySelectorAll('details')).every(d=>d.open)")
    assert navigateur.evaluate('requetes.length') == 0

def test_vc01_refus200_conserve_file_handlers_confirmation_et_resynchronisation(navigateur):
    frame = enfant(navigateur)
    frame.locator('input[type=file]').set_input_files([
        {'name': 'a.txt', 'mimeType': 'text/plain', 'buffer': b'PREUVE-A'},
        {'name': 'b.txt', 'mimeType': 'text/plain', 'buffer': b'PREUVE-B'},
    ])
    frame.evaluate("window.piecesInitiales=Array.from(document.querySelector('[name=pieces]').files); window.formInitial=document.querySelector('form'); window.appels=0; formInitial.addEventListener('submit',()=>appels++); formInitial.requestSubmit()")
    assert frame.evaluate("Array.from(formInitial.elements).every(c=>c.disabled)")
    refus = '''<form data-carte-formulaire="flux-F" data-carte-etat-saisie="confirmation">
      <p class="alert">Confirmez la saisie sur ce dossier.</p>
      <input name="temoin" type="hidden" value="actualise" data-carte-resynchroniser>
      <input name="calcul" value="serveur" data-carte-resynchroniser>
      <div data-carte-confirmation><label><input type="checkbox" name="confirmer" required value="1">Confirmer</label></div>
      </form>'''
    assert frame.evaluate('(html)=>carteInterneRecevoirRefus(html,document.baseURI)', refus) is True
    navigateur.evaluate('finir(false)')
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    assert frame.evaluate("formInitial===document.querySelector('form') && Array.from(document.querySelector('[name=pieces]').files).every((f,i)=>f===piecesInitiales[i])")
    assert frame.evaluate('carteInterneEtatSaisie().modifiee') is True
    assert frame.locator('[name=calcul]').input_value() == 'serveur'
    assert frame.locator('[name=calcul]').is_enabled()
    assert frame.locator('[name=temoin]').input_value() == 'actualise'
    frame.locator('[name=confirmer]').check()
    frame.locator('button').click()
    assert frame.evaluate('appels') == 2
    assert navigateur.evaluate("async()=>await Promise.all(requetes[1].body.getAll('pieces').map(f=>f.text()))") == ['PREUVE-A', 'PREUVE-B']

def test_vc01_back_refuse_saut_puis_abandon_sans_cran_ajoute(navigateur):
    fonctions = '\n'.join(fonction(n) for n in ('ecrireHistorique', 'etatSaisieFiche', 'autoriserDepartFiche', 'surChangementHash'))
    navigateur.evaluate('''() => {
      window.modifiee=true; window.post=false; window.appliques=[];
      window.ficheInterne={contentWindow:{carteInterneEtatSaisie:()=>({modifiee,enCours:post})}};
      window.ficheInterneUrl='http://vc01.test/fiche'; window.soumissionFicheEnCours=false;
      window.positionHistorique=0; window.restaurationHistorique=false;window.navigationAutorisee=false;
      window.decisionsGesteCarte=new WeakMap();
      window.navigationHistoriqueFiche=null;
      window.etatUrlApplique='';window.afficherErreurFiche=()=>{};
      window.ouvrirFicheInterne=(url,ajouter,geste,navigation)=>{if(navigation)positionHistorique=navigation.positionCible;appliques.push(url)};window.fermerFicheInterne=()=>appliques.push('fermer');
      window.appliquerEtatUrl=()=>appliques.push(location.hash);
    }''')
    navigateur.add_script_tag(content=fonctions + '''
      ecrireHistorique(null, '/carte#zero', false);
      ecrireHistorique({carteFiche:'/un'}, '/carte#un', true);
      ecrireHistorique({carteFiche:'/deux'}, '/carte#deux', true);
      etatUrlApplique='#deux';
      window.addEventListener('popstate',surChangementHash);window.addEventListener('hashchange',surChangementHash);
    ''')

    navigateur.evaluate("ecrireHistorique({carteFiche:'/trois'}, '/carte#trois', true); modifiee=false; history.back()")
    navigateur.wait_for_function("location.hash==='#deux'")
    navigateur.evaluate('window.modifiee=true; window.appliques=[]')
    taille = navigateur.evaluate('history.length')
    navigateur.on('dialog', lambda dialog: dialog.dismiss())
    navigateur.evaluate('history.go(-2)')
    navigateur.wait_for_function("location.hash==='#deux' && !restaurationHistorique")
    assert navigateur.evaluate('history.length') == taille
    assert navigateur.evaluate('appliques') == []
    navigateur.evaluate('history.back(); history.back()')
    navigateur.wait_for_function("location.hash==='#deux' && !restaurationHistorique")
    assert navigateur.evaluate('history.length') == taille
    assert navigateur.evaluate('appliques') == []
    navigateur.evaluate('window.modifiee=false; history.go(-2)')
    navigateur.wait_for_function("location.hash==='#zero'")
    assert navigateur.evaluate('history.length') == taille
    assert navigateur.evaluate('appliques') == ['#zero']
    navigateur.evaluate('window.post=true; history.forward()')
    navigateur.wait_for_function("location.hash==='#zero' && !restaurationHistorique")
    assert navigateur.evaluate('history.length') == taille
    assert navigateur.evaluate('appliques') == ['#zero']
    navigateur.evaluate('window.post=false; history.forward()')
    navigateur.wait_for_function("location.hash==='#un'")
    assert navigateur.evaluate('history.length') == taille
