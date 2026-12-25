"""Documentation retirée de la version publique."""
import io
import sqlite3
from urllib.parse import urlsplit, parse_qs

import pytest
from bs4 import BeautifulSoup
from tests.test_vc02_operations_contextuelles import rendu, form_data

@pytest.fixture
def maintenance(app_test, db_test, monkeypatch, tmp_path):
    import helpers
    from routes import edl
    from database import creer_etat_lieux
    monkeypatch.setattr(helpers, 'UPLOAD_DIR', str(tmp_path / 'uploads'))
    monkeypatch.setattr(edl, 'UPLOAD_DIR', str(tmp_path / 'uploads'))
    app_test.application.config['WTF_CSRF_ENABLED'] = True
    with sqlite3.connect(db_test) as db:
        for n in (1, 2):
            db.execute("INSERT INTO societes(id_societe,nom_societe,archive) VALUES (?,?,0)", (f'M-S{n}',f'Société maintenance {n}'))
            db.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,archive,surface_m2) VALUES (?,?,?,0,45)", (f'M-B{n}', f'M-S{n}', f'Adresse maintenance {n}'))
            db.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,date_entree_bail) VALUES (?,?,?,'Actif','2026-01-01')", (f'M-L{n}',f'M-B{n}','Dossier homonyme'))
            db.execute("INSERT INTO travaux(id_travaux,id_bien,description,montant_ht,montant_ttc,taux_tva,statut) VALUES (?,?,?,10000,12000,200,'En cours')", (f'M-T{n}',f'M-B{n}',f'Chantier {n}'))
            db.execute("INSERT INTO sinistres(id_sinistre,id_bien,nature,montant_estime,montant_indemnise,statut,date_sinistre) VALUES (?,?,'Dégât des eaux',15000,10000,'Déclaré','2026-08-01')", (f'M-N{n}',f'M-B{n}'))
            db.execute("INSERT INTO artisans(id_artisan,nom,metier,note_perso,nb_interventions,derniere_intervention) VALUES (?,?,'Plombier',3,2,'2026-08-10')", (f'M-A{n}',f'Artisan {n}'))
    eid = creer_etat_lieux('M-L1','M-B1','Sortie','2026-08-30','Expert fictif')
    with sqlite3.connect(db_test) as db:
        db.execute("UPDATE locataires SET statut_locataire='Sorti' WHERE id_locataire='M-L1'")
        db.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,date_entree_bail) VALUES ('M-L3','M-B1','Dossier homonyme','Actif','2026-09-01')")
        db.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,date_entree_bail) VALUES ('M-L4','M-B1','Dossier homonyme','Actif','2026-08-17')")
    return app_test, db_test, eid

def _soup(response):
    assert response.status_code == 200, response.text[:300]
    return BeautifulSoup(response.text, 'html.parser')

def _post(client, get_url, values, selector='form[data-carte-formulaire]'):
    page = client.get(get_url)
    form = _soup(page).select_one(selector)
    data = form_data(page.text, selector)
    data.update(values)
    return client.post(form['action'], data=data), form

@pytest.mark.parametrize('family,pk,id_', [('travaux','id_travaux','M-T1'),('sinistres','id_sinistre','M-N1'),('artisans','id_artisan','M-A1')])
def test_consultation_creation_et_champs_conserves(maintenance, family, pk, id_):
    client, _, _ = maintenance
    base = f'/{family}/{id_}/modifier'
    classique = _soup(client.get(base))
    interne = _soup(client.get(base+'?carte_interne=1&vue_fiche=lecture&carte_etat=invente'))
    assert len(interne.select('[data-fiche-contexte]')) == 1
    assert id_ in interne.select_one('[data-fiche-contexte]').text
    assert 'invente' not in interne.select_one('[data-fiche-contexte]').text
    edition = interne.select_one(f'#{family}-edition')
    assert not edition.has_attr('open')
    before = [(e.name,e.get('name'),e.get('type')) for e in classique.select_one('form[data-carte-formulaire]').select('input[name],select[name],textarea[name]') if e.get('name') not in ('carte_interne','carte_actualiser')]
    after = [(e.name,e.get('name'),e.get('type')) for e in interne.select_one('form[data-carte-formulaire]').select('input[name],select[name],textarea[name]') if e.get('name') not in ('carte_interne','carte_actualiser')]
    assert before == after
    form = edition.select_one('form')
    assert form['data-carte-formulaire'] == f'{family}-modifier-{id_}'
    assert urlsplit(form['action']).path == base
    assert not any(e.has_attr('disabled') for e in form.select('input,select,textarea'))
    assert _soup(client.get(base+'?carte_interne=1')).select_one(f'#{family}-edition').has_attr('open')
    assert _soup(client.get(f'/{family}/ajouter?carte_interne=1&vue_fiche=lecture')).select_one(f'#{family}-edition').has_attr('open')

@pytest.mark.parametrize('family,key,id_', [('travaux','id_travaux','M-T1'),('sinistres','id_sinistre','M-N1')])
def test_listes_contexte_reel_stats_globales_et_retour(maintenance, family, key, id_):
    client, _, _ = maintenance
    url=f'/{family}?carte_interne=1&bien=M-B1&societe=M-S1&q=&page=1'
    with rendu(client) as captures:
        page=client.get(url)
    ctx=captures[-1][1]
    assert [r[key] for r in ctx[family]] == [id_]
    soup=_soup(page)
    assert 'M-B1' in soup.select_one('[data-fiche-contexte]').text
    assert 'M-S2' not in soup.select_one('[data-fiche-contexte]').text
    assert page.text.index('<table') < page.text.index(f'id="{family}-complements"')
    assert 'Indicateurs globaux' in soup.select_one(f'#{family}-complements').text
    link=next(a['href'] for a in soup.select('a[href]') if a.text.strip()=='Consulter')
    detail=_soup(client.get(link))
    retour=detail.select_one('.fiche-retour')['href']
    assert parse_qs(urlsplit(retour).query)['bien']==['M-B1']
    assert parse_qs(urlsplit(retour).query)['societe']==['M-S1']
    global_= _soup(client.get(f'/{family}?carte_interne=1&carte_noeud=bien:M-B1'))
    assert 'liste globale' in global_.select_one('[data-fiche-contexte]').text
    for query in ('bien=absent','societe=absent','bien=M-B1&societe=M-S2'):
        assert client.get(f'/{family}?carte_interne=1&{query}').status_code == 404

def test_annuaire_global_actions_distinctes(maintenance):
    client,_,_=maintenance
    page=client.get('/artisans?carte_interne=1&carte_noeud=bien:M-B1')
    soup=_soup(page)
    assert 'liste globale' in soup.select_one('[data-fiche-contexte]').text
    assert page.text.index('<table') < page.text.index('id="artisans-complements"')
    keys=[f['data-carte-formulaire'] for f in soup.select('form[method=post]')]
    assert len(keys)==len(set(keys))==4

@pytest.mark.parametrize('family,id_,values', [
    ('travaux','M-T1',{'montant_ttc':'invalide'}),
    ('sinistres','M-N1',{'montant_indemnise':'invalide'}),
    ('artisans','M-A1',{'nom':'  '}),
])
def test_refus_metier_action_et_cle_du_formulaire_reel(maintenance, family, id_, values):
    client,_,_=maintenance
    response,form=_post(client,f'/{family}/{id_}/modifier?carte_interne=1&bien=M-B1&page=2',values)
    assert response.status_code==422
    dto=response.json['carte_refus']
    assert dto['formulaire']==form['data-carte-formulaire']
    assert urlsplit(dto['action']).path==urlsplit(form['action']).path
    for key in (('page',) if family=='artisans' else ('bien','page')):
        assert parse_qs(urlsplit(dto['action']).query)[key]==parse_qs(urlsplit(form['action']).query)[key]

@pytest.mark.parametrize('family,id_', [('travaux','M-T1'),('sinistres','M-N1'),('artisans','M-A1')])
def test_enregistrement_csrf_et_echec_apres_effet(maintenance, monkeypatch, family, id_):
    import importlib
    client,path,_=maintenance
    module=importlib.import_module('routes.'+family)
    url=f'/{family}/{id_}/modifier?carte_interne=1'
    page=_soup(client.get(url)); action=page.select_one('form[data-carte-formulaire]')['action']
    assert client.post(action,data={'notes':'sans jeton'}).status_code==400
    response,_=_post(client,url,{'notes':'mise à jour fictive'})
    assert response.status_code==302
    original=module.execute
    def apres_effet(*args,**kwargs):
        original(*args,**kwargs)
        raise RuntimeError('défaillance après commit simulée')
    monkeypatch.setattr(module,'execute',apres_effet)
    response,form=_post(client,url,{'notes':'écriture à vérifier'})
    assert response.status_code==500
    assert response.json['carte_verification']['formulaire']==form['data-carte-formulaire']
    with sqlite3.connect(path) as db:
        assert db.execute(f'SELECT notes FROM {family} WHERE '+{'travaux':'id_travaux','sinistres':'id_sinistre','artisans':'id_artisan'}[family]+'=?',(id_,)).fetchone()[0]=='écriture à vérifier'

def test_edl_historique_confirmation_et_sauvegarde(maintenance):
    client,path,eid=maintenance
    soup=_soup(client.get('/bien/M-B1/edl?carte_interne=1'))
    assert 'M-L1' in soup.text and 'Consulter' in soup.text
    url=f'/edl/{eid}?carte_interne=1&vue_fiche=lecture'
    soup=_soup(client.get(url))
    assert 'M-L1' in soup.select_one('[data-fiche-contexte]').text
    assert not soup.select_one('#edl-edition').has_attr('open')
    assert soup.select_one('#edl-consultation table')
    assert soup.select_one('a[href*="/pdf"]')['target']=='_blank'
    response,form=_post(client,url,{},'#formValiderEdl')
    confirmation=_soup(response)
    merged=confirmation.select_one('form[data-carte-formulaire]')
    assert merged['data-carte-formulaire']==form['data-carte-formulaire']
    assert merged['data-carte-etat-saisie']=='confirmation'
    assert merged.select_one('[data-carte-confirmation] input[name=force]')['value']=='1'
    data=form_data(response.text)
    response=client.post(merged['action'],data=data)
    assert response.status_code==302
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT statut FROM etats_lieux WHERE id_edl=?',(eid,)).fetchone()[0]=='Validé'
    response,_=_post(client,url,{'compteur_eau':'123 fictif','observations':'Observation conservée'})
    assert response.status_code==302
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT releve_compteur_eau FROM etats_lieux WHERE id_edl=?',(eid,)).fetchone()[0]=='123 fictif'

def test_edl_creation_file_refus_choix_puis_succes(maintenance):
    client,path,_=maintenance
    url='/bien/M-B1/edl/nouveau?carte_interne=1'
    soup=_soup(client.get(url))
    choices=soup.select('select[name=id_locataire] option')
    assert {o.get('value') for o in choices}=={'','M-L3','M-L4'}
    assert all('M-L' in o.text for o in choices if o.get('value'))
    payload={'id_locataire':'M-L2','date_edl':'2026-09-06','document_edl':(io.BytesIO(b'%PDF-1.4 fictif'), 'pv.pdf')}
    response,form=_post(client,url,payload)
    assert response.status_code==422 and response.json['carte_refus']['formulaire']=='edl-nouveau-M-B1'
    payload.update(id_locataire='M-L3',document_edl=(io.BytesIO(b'%PDF-1.4 fictif'), 'pv.pdf'))
    response,_=_post(client,url,payload)
    assert response.status_code==302
    with sqlite3.connect(path) as db:
        row=db.execute("SELECT document_chemin FROM etats_lieux WHERE id_locataire='M-L3'").fetchone()
    assert row and row[0]

def test_edl_echec_apres_elements_et_validation(maintenance, monkeypatch):
    from routes import edl
    client,path,eid=maintenance
    original=edl.execute
    def echec(*args,**kwargs):
        raise RuntimeError('relevés indisponibles après éléments')
    monkeypatch.setattr(edl,'execute',echec)
    response,_=_post(client,f'/edl/{eid}?carte_interne=1',{'observations':'à préserver'})
    assert response.status_code==500 and 'carte_verification' in response.json
    monkeypatch.setattr(edl,'execute',original)
    monkeypatch.setattr(edl,'enregistrer_action',echec)
    response,_=_post(client,f'/edl/{eid}?carte_interne=1',{'force':'1'},'#formValiderEdl')
    assert response.status_code==500 and response.json['carte_verification']['formulaire']==f'edl-valider-{eid}'
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT statut FROM etats_lieux WHERE id_edl=?',(eid,)).fetchone()[0]=='Validé'

@pytest.mark.parametrize('family,id_', [('travaux','M-T1'),('sinistres','M-N1'),('artisans','M-A1')])
def test_archiver_effet_reel_et_echec_audit(maintenance, monkeypatch, family, id_):
    import importlib
    client,path,_=maintenance
    module=importlib.import_module('routes.'+family)
    page=client.get(f'/{family}?carte_interne=1')
    selector=f'form[data-carte-formulaire="{family}-supprimer-{id_}"]'
    form=_soup(page).select_one(selector)
    def echec_audit(*a,**k):
        raise sqlite3.OperationalError('audit indisponible après archivage')
    monkeypatch.setattr(module,'enregistrer_action',echec_audit)
    response=client.post(form['action'],data=form_data(page.text,selector))
    assert response.status_code==500
    assert response.json['carte_verification']['formulaire']==form['data-carte-formulaire']
    key={'travaux':'id_travaux','sinistres':'id_sinistre','artisans':'id_artisan'}[family]
    with sqlite3.connect(path) as db:
        assert db.execute(f'SELECT archive FROM {family} WHERE {key}=?',(id_,)).fetchone()[0]==1

def test_artisan_intervention_et_integrite_sql_refusee(maintenance):
    client,path,_=maintenance
    response,_=_post(client,'/artisans?carte_interne=1&metier=Plombier',{},'form[data-carte-formulaire="artisans-intervention-M-A1"]')
    assert response.status_code==302 and 'metier=Plombier' in response.headers['Location']
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT nb_interventions FROM artisans WHERE id_artisan='M-A1'").fetchone()[0]==3
    response,form=_post(client,'/travaux/ajouter?carte_interne=1',{'id_travaux':'M-T1','id_bien':'M-B1','description':'Doublon fictif'})
    assert response.status_code==422
    assert response.json['carte_refus']['formulaire']==form['data-carte-formulaire']
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT description FROM travaux WHERE id_travaux='M-T1'").fetchone()[0]=='Chantier 1'
