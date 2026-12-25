"""Documentation retirée de la version publique."""
import json
import mimetypes
import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from tests.test_vc01_concurrence import browser, parent
from tests.test_vc02_operations_contextuelles import operations
from tests.test_vc05_completude import generique

APP = Path(__file__).resolve().parents[1]
CANDIDAT = dict(type_flux='releve_bancaire', id_flux='VC05-G1',
                montant_centimes=10000, score=90, libelle='Fictif Chromium')

@pytest.fixture
def ecran(generique, browser):
    client, _, url, _, _ = generique
    page = browser.new_page(viewport={'width': 1440, 'height': 1000})
    externes, erreurs = [], []

    def resource(route):
        uri = urlsplit(route.request.url)
        if uri.hostname != 'correction-vc01.test':
            externes.append(route.request.url)
            route.abort()
        elif uri.path.startswith('/static/'):
            local = APP / uri.path.lstrip('/')
            route.fulfill(body=local.read_bytes(), content_type=mimetypes.guess_type(local)[0] or 'application/octet-stream')
        else:
            route.fulfill(body='<body>Consultation témoin</body>', content_type='text/html')

    page.context.route('**/*', resource)
    page.on('pageerror', lambda error: erreurs.append(str(error)))
    page.goto('http://correction-vc01.test/carte')
    frame = parent(page)
    page.add_style_tag(content='iframe{width:100%;height:900px}')
    html = client.get(url).text.replace('<head>', '<head><base href="http://correction-vc01.test' + url + '">', 1)
    frame.set_content(html, wait_until='load')
    frame.evaluate('''() => {
      window.documentInitial=document;
      window.analyses=[];
      window.fetch=(url, options)=>new Promise(resolve=>analyses.push({url,options,resolve}));
      window.livrerAnalyse=(n,candidats)=>analyses[n].resolve({json:async()=>({candidats})});
    }''')
    try:
        yield page, frame, url
    finally:
        page.close()
    assert not externes
    assert not erreurs

def proposer(frame, n, candidats):
    frame.locator('#btn-proposer').click()
    frame.wait_for_function(f'analyses.length === {n + 1}')
    frame.evaluate('(p)=>livrerAnalyse(p.n,p.candidats)', dict(n=n, candidats=candidats))
    frame.wait_for_function('!document.querySelector("#btn-proposer").disabled')

def initialiser(frame):
    proposer(frame, 0, [CANDIDAT])
    frame.locator('#candidats-container form').wait_for()
    frame.evaluate('''() => {
      window.formCandidatInitial=document.querySelector('#candidats-container form');
      window.valeursCandidat=()=>JSON.stringify(Array.from(formCandidatInitial.elements)
        .filter(el=>el.name).map(el=>[el.name,el.value]));
      window.valeursInitiales=valeursCandidat();
    }''')

def envoyer(page, frame):
    frame.locator('#candidats-container form button').click()
    page.wait_for_function('fetches.length === 1')
    frame.wait_for_function('carteInterneEtatSaisie().enCours')

def repondre(page, frame, url, etat):
    identite = frame.evaluate('''() => ({
      formulaire:formCandidatInitial.dataset.carteFormulaire,
      action:new URL(formCandidatInitial.action).pathname
    })''')
    contenu = dict(version=1, **identite, message='Incident fictif après effet possible' if etat == 'a_verifier' else 'Refus fictif certain')
    if etat == 'a_verifier':
        contenu.update(etat=etat, verification=dict(url=url, libelle='Consulter le résultat'))
    page.evaluate('(p)=>repondre(0,p)', dict(
        status=500 if etat == 'a_verifier' else 422, type='application/json',
        json={('carte_verification' if etat == 'a_verifier' else 'carte_refus'): contenu}))
    frame.wait_for_function('(etat)=>formCandidatInitial.dataset.carteEtatSaisie===etat && !carteInterneEtatSaisie().enCours', arg=etat)

def photo(page, frame):
    etat = frame.evaluate('''() => ({
      documentIdentique:document===documentInitial,
      formulaireIdentique:document.querySelector('#candidats-container form')===formCandidatInitial,
      ancienConnecte:formCandidatInitial.isConnected,
      valeursIdentiques:valeursCandidat()===valeursInitiales,
      etat:carteInterneEtatSaisie(), statut:formCandidatInitial.dataset.carteEtatSaisie,
      avertissements:formCandidatInitial.querySelectorAll('[data-carte-verification]').length,
      consultation:formCandidatInitial.querySelector('[data-carte-verification] a')?.getAttribute('href'),
      submitDesactive:formCandidatInitial.querySelector('button').disabled,
      proposerDesactive:document.querySelector('#btn-proposer').disabled,
      analyses:analyses.length, message:document.querySelector('#proposer-status').textContent
    })''')
    etat['transports_post'] = page.evaluate('fetches.length')
    return etat

def preuve(page, frame, nom):
    etat = photo(page, frame)
    if dossier := os.environ.get('VC05_PREUVES'):
        dossier = Path(dossier)
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / (nom + '.json')).write_text(json.dumps(etat, ensure_ascii=False, indent=2), encoding='utf-8')
        page.screenshot(path=str(dossier / (nom + '.png')), full_page=True)
    return etat

def conserve(etat):
    assert etat['documentIdentique'] and etat['formulaireIdentique'] and etat['ancienConnecte']
    assert etat['valeursIdentiques'] and etat['transports_post'] == 1

def test_incertain_proposer_ne_recree_pas_le_formulaire(ecran):
    page, frame, url = ecran
    initialiser(frame)
    envoyer(page, frame)
    repondre(page, frame, url, 'a_verifier')
    assert frame.locator('#btn-proposer').is_disabled()

    frame.locator('#btn-proposer').click(force=True)
    frame.evaluate('''() => {
      proposerAutoP5_07l(); formCandidatInitial.requestSubmit(); formCandidatInitial.submit();
    }''')
    etat = preuve(page, frame, 'incertain_proposer')
    conserve(etat)
    consultation = 'http://correction-vc01.test' + url.replace('?carte_interne=1&', '?')
    assert etat['avertissements'] == 1 and etat['consultation'] == consultation
    assert etat['statut'] == 'a_verifier' and etat['etat']['modifiee']
    assert etat['submitDesactive'] and etat['proposerDesactive'] and etat['analyses'] == 1
    assert 'Consultez son lien' in etat['message']
    with page.expect_popup() as ouverture:
        frame.locator('[data-carte-verification] a').click()
    popup = ouverture.value
    assert popup.url == consultation
    popup.close()
    conserve(photo(page, frame))
    assert frame.locator('#candidats-container form button').is_disabled()

@pytest.mark.parametrize('etat', ['en_cours', 'a_verifier', 'refus'])
def test_reponse_proposer_tardive_conserve_etat_de_soumission(ecran, etat):
    page, frame, url = ecran
    initialiser(frame)
    frame.locator('#btn-proposer').click()
    frame.wait_for_function('analyses.length === 2')

    assert frame.evaluate('formCandidatInitial.isConnected')
    envoyer(page, frame)
    if etat != 'en_cours':
        repondre(page, frame, url, etat)
    frame.evaluate('(c)=>livrerAnalyse(1,c)', [dict(CANDIDAT, id_flux='VC05-G2')])
    frame.wait_for_function('document.querySelector("#proposer-status").textContent !== "Analyse en cours..."')
    etat_photo = preuve(page, frame, 'reponse_tardive_' + etat)
    conserve(etat_photo)
    assert etat_photo['analyses'] == 2
    if etat == 'en_cours':
        assert etat_photo['etat']['enCours'] and 'suspendue' in etat_photo['message']
        frame.locator('#btn-proposer').click()
        assert frame.evaluate('analyses.length') == 2
        repondre(page, frame, url, 'a_verifier')
    elif etat == 'a_verifier':
        assert etat_photo['avertissements'] == 1 and etat_photo['proposerDesactive']
    else:
        assert etat_photo['statut'] == 'refus' and 'changé' in etat_photo['message']
        proposer(frame, 2, [dict(CANDIDAT, libelle='Analyse demandée après refus certain')])
        assert frame.evaluate('document.querySelector("#candidats-container form") !== formCandidatInitial')
        assert page.evaluate('fetches.length') == 1

@pytest.mark.parametrize('vide', [False, True])
def test_rafraichissement_normal_reste_disponible(ecran, vide):
    page, frame, _ = ecran
    initialiser(frame)
    proposer(frame, 1, [] if vide else [dict(CANDIDAT, libelle='Résultat actualisé')])
    assert not frame.evaluate('formCandidatInitial.isConnected')
    assert not frame.locator('#btn-proposer').is_disabled()
    assert page.evaluate('fetches.length') == 0
    if vide:
        assert frame.locator('#candidats-container form').count() == 0
        assert 'Aucune correspondance' in frame.locator('#candidats-container').inner_text()
    else:
        assert 'Résultat actualisé' in frame.locator('#candidats-container').inner_text()
        assert frame.locator('#candidats-container form').get_attribute('data-carte-etat-saisie') == 'propre'
        assert frame.locator('#candidats-container input[name=retour_liste]').input_value() == '/comptabilite/rapprochements?id_societe=VC-S1&annee=2026&page=1'
    preuve(page, frame, 'normal_' + ('vide' if vide else 'actualise'))
