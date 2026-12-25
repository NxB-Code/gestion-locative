"""Documentation retirée de la version publique."""
import json
import os
import sqlite3
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from bs4 import BeautifulSoup
from tests.test_vc02_operations_contextuelles import operations, rendu, form_data
from tests.test_vc02_correction_operations import etat_db
from tests.test_vc01_concurrence import browser, page, parent

def preuve(name, response, values, page=None):
    dossier=os.environ.get('VC02_PERIMETRE_PREUVES')
    if dossier:
        target=Path(dossier); target.mkdir(parents=True,exist_ok=True)
        (target/(name+'.html')).write_text(response.text,encoding='utf-8')
        (target/(name+'.json')).write_text(json.dumps(values,ensure_ascii=False,indent=2),encoding='utf-8')
        if page:
            page.screenshot(path=str(target/(name+'.png')),full_page=True)

def charger(client,url):
    with rendu(client) as captures:
        response=client.get(url)
    assert response.status_code==200
    return response,captures[-1][1],BeautifulSoup(response.text,'html.parser')

def contexte_alpha(ctx,soup,locataire=''):
    assert ctx['filtre_societe']=='VC-S1' and ctx['filtre_bien']=='VC-B1'
    assert ctx['filtre_loc']==locataire
    assert [f['id_transaction'] for f in ctx['flux']]==['VC-F1']
    assert ctx['nb_total']==1 and ctx['synthese']['appele']==55000 and ctx['synthese']['encaisse']==10000
    form=soup.select_one('form[method=get]')
    assert form.select_one('input[type=hidden][name=societe]')['value']=='VC-S1'
    assert form.select_one('select[name=societe]') is None
    assert form.select_one('[name=bien]')['value']=='VC-B1'
    assert 'Société fictive 1' in soup.select_one('[data-fiche-contexte]').text
    assert 'Société fictive 2' not in soup.select_one('[data-fiche-contexte]').text
    assert not form.select('select[name=locataire] option[value="VC-L2"]')

def test_bien_alpha_vrai_lien_flux_beta_absente_et_filtrer(operations,page):
    client,path=operations
    avant=etat_db(path)

    _,carte,_=charger(client,'/cartographie-patrimoine')
    alpha=next(s for s in carte['graph_data']['societes'] if s['id_societe']=='VC-S1')
    bien=next(b for b in alpha['biens'] if b['id_bien']=='VC-B1')
    lien=next(d['url'] for d in bien['destinations'] if d['libelle']=='Flux')
    response,ctx,soup=charger(client,lien+'&carte_interne=1')
    contexte_alpha(ctx,soup)
    filtre=soup.select_one('form[method=get]').find_parent('details')
    assert filtre and not filtre.has_attr('open')
    frame=parent(page,str(soup.select_one('[data-fiche-contexte]'))+str(soup.select_one('[data-testid=flux-barre-contextuelle]'))+str(filtre))
    frame.get_by_text('Période et filtres',exact=True).click()
    assert frame.locator('select[name=societe]').count()==0
    assert frame.locator('input[name=societe]').input_value()=='VC-S1'
    frame.locator('[name=mois_debut]').fill('2026-08')
    frame.locator('[name=mois_fin]').fill('2026-08')
    frame.locator('[name=statut]').select_option('Partiel')
    frame.get_by_role('button',name='Filtrer',exact=True).click()
    page.wait_for_function('fetches.length===1')
    demande=page.evaluate('fetches[0].url')
    parsed=urlsplit(demande)
    valeurs=parse_qs(parsed.query)
    assert valeurs['societe']==['VC-S1'] and valeurs['bien']==['VC-B1']
    response,ctx,soup=charger(client,parsed.path+'?'+parsed.query)
    contexte_alpha(ctx,soup)
    assert ctx['filtre_mois_debut']==ctx['filtre_mois_fin']=='2026-08'
    assert ctx['filtre_statut']=='Partiel'
    assert etat_db(path)==avant
    preuve('bien_alpha_filtrer',response,{'destination_reelle':lien,'demande_browser':demande,
        'societe_beta_proposee':False,'ids':[f['id_transaction'] for f in ctx['flux']],
        'appele':ctx['synthese']['appele'],'temoins_inchanges':True},page)

@pytest.mark.parametrize('alias',['societe','id_societe'])
def test_bien_alpha_query_beta_normalisee_et_retours_coherents(operations,alias):
    client,path=operations
    avant=etat_db(path)
    url='/flux?carte_interne=1&bien=VC-B1&'+alias+'=VC-S2&mois_debut=2026-08&mois_fin=2026-08&tri=total_appele&ordre=ASC'
    response,ctx,soup=charger(client,url)
    contexte_alpha(ctx,soup)
    assert 'corrigée' in soup.select_one('[data-testid=flux-contexte-corrige]').text
    assert ctx['tri']=='appele' and ctx['ordre']=='ASC'
    lien=soup.select_one('[data-testid=flux-table-contextuelle] a[href*="/paiement"]')['href']
    paiement=client.get(lien)
    retour=form_data(paiement.text)['retour_liste']
    params=parse_qs(urlsplit(retour).query)
    assert params['societe']==['VC-S1'] and params['bien']==['VC-B1']
    assert params['mois_debut']==params['mois_fin']==['2026-08']
    assert params['tri']==['appele'] and params['ordre']==['ASC']
    assert 'id_societe' not in params
    _,retour_ctx,retour_soup=charger(client,retour)
    contexte_alpha(retour_ctx,retour_soup)
    assert not retour_soup.select_one('[data-testid=flux-contexte-corrige]')
    for a in soup.select('[data-testid=flux-table-contextuelle] th a[href]'):
        query=parse_qs(urlsplit(a['href']).query)
        assert query['societe']==['VC-S1'] and query['bien']==['VC-B1']
    assert etat_db(path)==avant
    preuve('contradiction_'+alias,response,{'query':url,'retour':retour,'ids':[f['id_transaction'] for f in ctx['flux']],
        'contexte':ctx['fiche_contexte'],'message':ctx['message_contexte_flux'],'temoins_inchanges':True})

def test_session_beta_preservee_dossier_alpha_prioritaire(operations):
    client,path=operations
    with client.session_transaction() as session:
        session['id_societe']='VC-S2'
    avant=etat_db(path)
    response,ctx,soup=charger(client,'/flux?carte_interne=1&bien=VC-B2&societe=VC-S2&locataire=VC-L1')
    contexte_alpha(ctx,soup,'VC-L1')
    assert 'bien du filtre a été remplacé' in ctx['message_contexte_flux']
    assert 'session reste inchangé' in ctx['message_contexte_flux']
    with client.session_transaction() as session:
        assert session['id_societe']=='VC-S2'
    assert etat_db(path)==avant
    preuve('dossier_alpha_session_beta',response,{'contexte':ctx['fiche_contexte'],'message':ctx['message_contexte_flux'],
        'retour':ctx['url_liste_flux'],'session_societe':'VC-S2','temoins_inchanges':True})

@pytest.mark.parametrize('cle',['bien','locataire','societe'])
def test_scope_inconnu_ne_devient_pas_global(operations,cle):
    client,path=operations
    avant=etat_db(path)
    assert client.get('/flux?carte_interne=1&'+cle+'=INCONNU').status_code==404
    assert etat_db(path)==avant

def test_dossier_sans_bien_ne_garde_pas_ancetres_contradictoires(operations):
    client,path=operations
    with sqlite3.connect(path) as db:
        db.execute("UPDATE locataires SET id_bien_affecte=NULL WHERE id_locataire='VC-L1'")
    response,ctx,soup=charger(client,'/flux?carte_interne=1&locataire=VC-L1&bien=VC-B2&societe=VC-S2')
    assert ctx['filtre_bien']==ctx['filtre_societe']==''
    assert ctx['filtre_loc']=='VC-L1'
    assert [f['id_transaction'] for f in ctx['flux']]==['VC-F1']
    assert 'aucune société' in ctx['message_contexte_flux']
    assert not soup.select('form[method=get] select[name=societe],form[method=get] select[name=bien]')

def test_contexte_archive_reste_nomme_et_classique_reste_modifiable(operations):
    client,path=operations
    normal,ctx,soup=charger(client,'/flux?bien=VC-B1&societe=VC-S1')
    assert soup.select_one('select[name=societe]') and soup.select_one('select[name=bien]')
    assert soup.select_one('[data-testid=flux-filtres-actifs]')
    with sqlite3.connect(path) as db:
        db.execute("UPDATE societes SET archive=1 WHERE id_societe='VC-S1'")
        db.execute("UPDATE biens SET archive=1 WHERE id_bien='VC-B1'")
        db.execute("UPDATE locataires SET archive=1 WHERE id_locataire='VC-L1'")
    response,ctx,soup=charger(client,'/flux?carte_interne=1&locataire=VC-L1')
    contexte_alpha(ctx,soup,'VC-L1')
    assert soup.select_one('[data-testid=flux-barre-contextuelle]')
    filtre=soup.select_one('form[method=get]')
    assert not filtre.select('a[href*="/flux/ajouter"]')
    assert not soup.select_one('[data-testid=flux-filtres-actifs]')
