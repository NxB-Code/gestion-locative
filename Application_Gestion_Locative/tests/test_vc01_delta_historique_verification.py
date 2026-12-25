"""Documentation retirée de la version publique."""
import importlib.util

import pytest
from .test_vc01_concurrence import (
    APP, FORM_A, FORM_B, browser, page, parent, modifier, conserve, dialogs, repondre, resultat,
)

def historique(page, source, hashes=False):
    page.evaluate('''p=>{
      window.appliques=[];
      window.selectionInitiale=selectedEl;
      window.contexteInitial=detailContainerInline;
      detailContainerInline.dataset.vue='vue-source';
      detailContainerInline.dataset.contexte='contexte-source';
      document.body.style.minHeight='3000px';
      window.appliquerEtatUrl=()=>{
        appliques.push(location.hash);etatUrlApplique=location.hash;
        detailContainerInline.dataset.vue='vue-cible';detailContainerInline.dataset.contexte='contexte-cible';
      };
      for(let i=0;i<4;i++){
        const fiche=i===p.source?'edition':'fiche-'+i;
        const contexte=JSON.stringify({vue:'societe',noeud:{type:'bien',id:'B'+i}});
        const hash=p.hashes?'#carte='+encodeURIComponent(contexte):'';
        ecrireHistorique({carteFiche:'http://correction-vc01.test/'+fiche+'?carte_etat='+encodeURIComponent(contexte),
          temoin:{entree:i,contexte:'source-'+i}},'/carte'+hash,i!==0);
      }
      if(p.source!==3)history.go(p.source-3);
    }''', {'source': source, 'hashes': hashes})
    page.wait_for_function('(source)=>history.state.cartePosition===source', arg=source)
    page.evaluate('''() => {
      positionHistorique=history.state.cartePosition;etatUrlApplique=location.hash;
      window.scrollTo(0,350);
      window.snapshotHistorique={etat:history.state,url:location.href,taille:history.length,hash:etatUrlApplique};
      window.addEventListener('popstate',surChangementHash);window.addEventListener('hashchange',surChangementHash);
    }''')

def curseur_retabli(page, source):
    page.wait_for_function('(source)=>history.state.cartePosition===source && !restaurationHistorique', arg=source)
    assert page.evaluate('''() => ({
      etat:JSON.stringify(history.state)===JSON.stringify(snapshotHistorique.etat),
      url:location.href===snapshotHistorique.url,taille:history.length===snapshotHistorique.taille,
      position:positionHistorique===snapshotHistorique.etat.cartePosition,
      hash:etatUrlApplique===snapshotHistorique.hash,selection:selectedEl===selectionInitiale,
      panneau:detailContainerInline===contexteInitial,vue:detailContainerInline.dataset.vue,
      contexte:detailContainerInline.dataset.contexte,appliques:appliques.length,
    })''') == {'etat': True, 'url': True, 'taille': True, 'position': True, 'hash': True,
               'selection': True, 'panneau': True, 'vue': 'vue-source', 'contexte': 'contexte-source', 'appliques': 0}
    page.wait_for_function('window.scrollY===350')

def test_cr1_deux_back_reponse_perimee_ne_restaure_pas_curseur_plus_recent(page):
    frame = parent(page)
    historique(page, 3, True)
    messages = dialogs(page, [False])
    page.evaluate('history.back()')
    page.wait_for_function('fetches.length===1')
    page.evaluate('history.back()')
    page.wait_for_function('fetches.length===2')
    modifier(frame)
    repondre(page, 0)
    assert page.evaluate('history.state.cartePosition') == 1
    assert messages == []
    repondre(page, 1)
    conserve(frame)
    curseur_retabli(page, 3)
    assert len(messages) == 1

def test_cr1_back_en_attente_nouveau_refus_initial_annule_ancien_get(page):
    frame = parent(page)
    historique(page, 3, True)
    messages = dialogs(page, [False])
    page.evaluate('history.back()')
    page.wait_for_function('fetches.length===1')
    modifier(frame)
    page.evaluate('history.back()')
    curseur_retabli(page, 3)
    repondre(page)
    conserve(frame)
    assert len(messages) == 1 and page.evaluate('fetches.length') == 1

def dto(**changements):
    valeur = {'version': 1, 'etat': 'a_verifier', 'formulaire': 'A', 'action': '/edition',
              'message': 'Un effet a pu avoir lieu. <script>danger()</script>',
              'verification': {'url': '/operations?carte_interne=1#operation-fictive', 'libelle': 'Consulter le résultat fictif'}}
    valeur.update(changements)
    return {'carte_verification': valeur}

def test_a_verifier_garde_file_valeurs_texte_lien_et_bloque_submits(page):
    frame = parent(page, FORM_A + FORM_B)
    modifier(frame)
    frame.evaluate('window.soumissionsMetier=0;formInitial.addEventListener("submit",()=>soumissionsMetier++)')
    frame.get_by_text('Enregistrer A', exact=True).click()
    repondre(page, status=500, type='application/json', json=dto())
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    conserve(frame)
    bloc = frame.locator('[data-carte-verification]')
    assert bloc.get_attribute('role') == 'alert'
    assert '<script>danger()</script>' in bloc.inner_text()
    assert bloc.locator('script').count() == 0
    assert bloc.evaluate('(e)=>document.activeElement===e')
    assert frame.locator('[name=metier]').input_value() == 'avant'
    assert frame.locator('[name=inactif]').is_disabled()
    assert frame.locator('#A button').is_disabled() and frame.locator('#B button').is_enabled()
    assert frame.locator('#A').get_attribute('data-carte-etat-saisie') == 'a_verifier'
    assert frame.evaluate('carteInterneEtatSaisie().modifiee')
    assert page.locator('.carto-fiche-erreur').count() == 0
    lien = bloc.get_by_role('link')
    assert lien.get_attribute('target') == '_blank'
    assert set(lien.get_attribute('rel').split()) == {'noopener', 'noreferrer'}
    assert lien.get_attribute('href') == 'http://correction-vc01.test/operations#operation-fictive'

    frame.evaluate('formInitial.requestSubmit();formInitial.submit();HTMLFormElement.prototype.submit.call(formInitial)')
    frame.locator('[name=titre]').press('Enter')
    assert page.evaluate('fetches.length') == 1 and frame.evaluate('soumissionsMetier') == 1

    frame.evaluate('formInitial.dataset.carteEtatSaisie="propre";formInitial.target="_blank";document.querySelector("#A button").disabled=false;formInitial.requestSubmit();formInitial.submit()')
    assert page.evaluate('fetches.length') == 1 and frame.locator('#A button').is_disabled()
    page.context.route('http://correction-vc01.test/operations', lambda route: route.fulfill(content_type='text/html', body='<body>Résultat fictif à consulter</body>'))
    with page.expect_popup() as popup:
        lien.click()
    popup.value.wait_for_load_state()
    assert popup.value.url.endswith('/operations#operation-fictive')
    popup.value.close()
    conserve(frame)
    frame.evaluate('formInitial.submit()')
    assert page.evaluate('fetches.length') == 1

def test_a_verifier_preserve_confirmation_200_sans_resynchronisation(page):
    frame = parent(page)
    modifier(frame)
    frame.get_by_text('Enregistrer A', exact=True).click()
    repondre(page, html='''<form action="/edition" data-carte-formulaire="A" data-carte-etat-saisie="confirmation">
      <input name="metier" type="hidden" value="serveur-200" data-carte-resynchroniser>
      <div data-carte-confirmation><input name="accord" type="checkbox" required></div></form>''')
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    frame.locator('[name=accord]').check()
    frame.evaluate('window.resynchronisations=0;formInitial.addEventListener("carte:saisie-resynchronisee",()=>resynchronisations++)')
    frame.get_by_text('Enregistrer A', exact=True).click()
    repondre(page, 1, status=500, type='application/json', json=dto(resynchroniser={'metier': 'interdit'}))
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    conserve(frame)
    assert frame.locator('[name=accord]').is_checked()
    assert frame.locator('[name=metier]').input_value() == 'serveur-200'
    assert frame.evaluate('resynchronisations') == 0
    assert frame.locator('#A button').is_disabled()

@pytest.mark.parametrize('variation', ['cle', 'action', 'origine', 'lien_externe', 'lien_script', 'version', 'etat'])
def test_a_verifier_dto_non_concordant_reste_500_generique(page, variation):
    frame = parent(page)
    modifier(frame)
    frame.get_by_text('Enregistrer A', exact=True).click()
    changements = {
        'cle': {'formulaire': 'B'}, 'action': {'action': '/autre'},
        'origine': {'action': 'https://autre.test/edition'}, 'version': {'version': 2},
        'etat': {'etat': 'refus'},
        'lien_externe': {'verification': {'url': 'https://autre.test/operation', 'libelle': 'Ouvrir'}},
        'lien_script': {'verification': {'url': 'javascript:alert(1)', 'libelle': 'Ouvrir'}},
    }
    repondre(page, status=500, type='application/json', json=dto(**changements[variation]))
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    conserve(frame)
    assert 'Résultat de l’enregistrement à vérifier' in page.locator('.carto-fiche-erreur').inner_text()
    assert frame.locator('[data-carte-verification]').count() == 0
    assert frame.locator('#A button').is_enabled()
    assert page.evaluate('fetches.length') == 1

def test_helper_a_verifier_sans_application_metier_ni_db():
    from flask import Flask
    spec = importlib.util.spec_from_file_location('verification_socle', APP / 'services/carte_interne.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with Flask('fixture_verification').test_request_context('/edition', method='POST'):
        reponse, statut = module.verification_carte_interne('A', '/edition', 'Effet possible', '/operations#O')
        assert statut == 500 and reponse.mimetype == 'application/json'
        assert reponse.get_json() == {'carte_verification': {
            'version': 1, 'etat': 'a_verifier', 'formulaire': 'A', 'action': '/edition', 'message': 'Effet possible',
            'verification': {'url': '/operations#O', 'libelle': 'Consulter le résultat'}}}

def test_depart_a_verifier_ne_qualifie_pas_operation_enregistree(page):
    frame = parent(page)
    modifier(frame)
    frame.get_by_text('Enregistrer A', exact=True).click()
    message_resultat = 'L’opération a pu être enregistrée. Vérifiez le résultat.'
    repondre(page, status=500, type='application/json', json=dto(message=message_resultat))
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    messages = dialogs(page, [False])
    page.evaluate('document.addEventListener("click",garderGesteCarte,true);document.body.addEventListener("click",ouvrirLienDansCarte)')
    page.get_by_text('Autre fiche', exact=True).click()
    assert messages == ['Quitter cette saisie et poursuivre ?\nOK : quitter le formulaire et poursuivre.\nAnnuler : rester dans le formulaire.']
    assert 'non enregistrées' not in messages[0]
    assert message_resultat in frame.locator('[data-carte-verification]').inner_text()
    assert frame.locator('#A').get_attribute('data-carte-etat-saisie') == 'a_verifier'
    assert frame.locator('#A button').is_disabled()
    conserve(frame)
    assert page.evaluate('fetches.length') == 1
