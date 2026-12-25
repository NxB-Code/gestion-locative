"""Documentation retirée de la version publique."""
import io
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

import pytest
from bs4 import BeautifulSoup
from werkzeug.datastructures import MultiDict

@pytest.fixture
def docs(app_test, db_test, monkeypatch, tmp_path):
    import helpers
    from routes import documents
    folder = tmp_path / 'uploads'
    folder.mkdir()
    monkeypatch.setattr(helpers, 'UPLOAD_DIR', str(folder))
    monkeypatch.setattr(documents, 'UPLOAD_DIR', str(folder))
    app_test.application.config['WTF_CSRF_ENABLED'] = True
    with sqlite3.connect(db_test) as db:
        for n in (1, 2):
            db.execute('INSERT INTO societes(id_societe,nom_societe) VALUES (?,?)', (f'C-S{n}', f'Société fictive {n}'))
            db.execute('INSERT INTO biens(id_bien,id_societe,adresse_complete,surface_m2) VALUES (?,?,?,45)', (f'C-B{n}', f'C-S{n}', f'Adresse fictive {n}'))
            db.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,date_entree_bail) VALUES (?,?,?,'Actif','2026-01-01')", (f'C-L{n}', f'C-B{n}', f'Locataire fictif {n}'))
            db.execute("INSERT INTO documents(id_document,type_entite,id_entite,type_document,nom_fichier,statut,date_emission,notes,montant_cents) VALUES (?,'bien',?,'Autre',?,'Valide','2026-01-01','Initial',12345)", (f'C-D{n}', f'C-B{n}', f'Fichier {n}'))
            db.execute('INSERT INTO document_biens(id_document,id_bien) VALUES (?,?)', (f'C-D{n}',f'C-B{n}'))
    return app_test, db_test, folder

def soup(response):
    assert response.status_code == 200, response.text[:500]
    return BeautifulSoup(response.text, 'html.parser')

def form(client, url, selector='form[data-form-document]'):
    node=soup(client.get(url)).select_one(selector)
    assert node
    data=MultiDict()
    for el in node.select('input[name],select[name],textarea[name]'):
        if el.has_attr('disabled') or el.get('type')=='file':
            continue
        if el.get('type') in ('checkbox','radio') and not el.has_attr('checked'):
            continue
        if el.name=='select':
            chosen=el.select('option[selected]') or el.select('option')[:1]
            for opt in chosen:
                data.add(el['name'],opt.get('value',opt.text))
        else:
            data.add(el['name'],el.text if el.name=='textarea' else el.get('value',''))
    return node,data

def snapshot(path, folder):
    with sqlite3.connect(path) as db:
        dump='\n'.join(db.iterdump())
    return dump, {str(p.relative_to(folder)):p.read_bytes() for p in folder.rglob('*') if p.is_file()}

def test_modifier_refus_200_avant_fichier_puis_octets_cible(docs):
    client,path,folder=docs
    node,data=form(client,'/documents/C-D1/modifier?carte_interne=1&vue_fiche=lecture')
    before=snapshot(path,folder)
    for k,v in {'date_expiration':'2025-01-01','notes':'Saisie à conserver','montant_euros':'543.21','fichier':(io.BytesIO(b'%PDF-1.4 VC06C exact\x00\xff'),'preuve.pdf')}.items(): data[k]=v
    response=client.post(node['action'],data=data)
    refused=soup(response).select_one('form[data-carte-etat-saisie=refus]')
    assert refused['data-carte-formulaire']==node['data-carte-formulaire']=='document:modifier:C-D1'
    assert urlsplit(refused['action']).path=='/documents/C-D1/modifier'
    assert refused.select_one('[name=montant_euros]')['value']=='543.21'
    assert refused.select_one('[name=biens_lies][checked]')['value']=='C-B1'
    assert snapshot(path,folder)==before
    data['date_expiration']='2027-01-01'
    data['fichier']=(io.BytesIO(b'%PDF-1.4 VC06C exact\x00\xff'),'preuve.pdf')
    assert client.post(node['action'],data=data).status_code==302
    with sqlite3.connect(path) as db:
        row=db.execute('SELECT chemin_fichier,notes,montant_cents,id_entite FROM documents WHERE id_document="C-D1"').fetchone()
        assert row[1:]==('Saisie à conserver',54321,'C-B1')
        assert db.execute('SELECT notes,montant_cents FROM documents WHERE id_document="C-D2"').fetchone()==('Initial',12345)
    assert (folder/row[0]).read_bytes()==b'%PDF-1.4 VC06C exact\x00\xff'
    assert len([p for p in folder.rglob('*') if p.is_file()])==1

def test_ajouter_query_metier_et_refus_bail_sans_stockage(docs):
    client,path,folder=docs
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO documents(id_document,type_entite,id_entite,type_document,nom_fichier,statut) VALUES ('C-BAIL','locataire','C-L1','Bail','existant.pdf','Valide')")
    node,data=form(client,'/documents/ajouter?carte_interne=1&type_entite=locataire&id_entite=C-L1&origine=carte')
    assert parse_qs(urlsplit(node['action']).query)['id_entite']==['C-L1']
    before=snapshot(path,folder)
    data['type_document']='Bail'
    data['fichier']=(io.BytesIO(b'%PDF-test'),'bail.pdf')
    assert soup(client.post(node['action'],data=data)).select_one('[data-carte-etat-saisie=refus]')
    assert snapshot(path,folder)==before
    data['type_document']='Autre'
    data['fichier']=(io.BytesIO(b'%PDF-test'),'piece.pdf')
    assert client.post(node['action'],data=data).status_code==302
    with sqlite3.connect(path) as db:
        row=db.execute("SELECT type_entite,id_entite,chemin_fichier FROM documents WHERE nom_affiche='piece.pdf'").fetchone()
    assert row[:2]==('locataire','C-L1')
    assert (folder/row[2]).read_bytes()==b'%PDF-test'

@pytest.mark.parametrize('action',['ajouter','modifier'])
def test_effet_possible_dto_et_temoins(docs,monkeypatch,action):
    from routes import documents
    client,path,folder=docs
    url='/documents/C-D1/modifier?carte_interne=1' if action=='modifier' else '/documents/ajouter?carte_interne=1&type_entite=bien&id_entite=C-B1'
    node,data=form(client,url)
    original=documents.execute
    def apres(*a,**k):
        result=original(*a,**k)
        raise RuntimeError('après effet fictif')
    monkeypatch.setattr(documents,'execute',apres)
    data['notes']='Effet possible'
    data['fichier']=(io.BytesIO(b'%PDF-partiel'),'partiel.pdf')
    response=client.post(node['action'],data=data)
    assert response.status_code==500
    dto=response.json['carte_verification']
    assert dto['formulaire']==node['data-carte-formulaire']
    assert urlsplit(dto['action']).path==urlsplit(node['action']).path
    assert 'réessayer' not in dto['message'].lower()
    assert dto['verification']['url'].startswith('/documents')
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM documents WHERE notes='Effet possible'").fetchone()[0]==1
        assert db.execute("SELECT notes FROM documents WHERE id_document='C-D2'").fetchone()[0]=='Initial'
    assert any(p.read_bytes()==b'%PDF-partiel' for p in folder.rglob('*') if p.is_file())

def test_csrf_et_filtres_inconnus(docs):
    client,_,_=docs
    assert client.post('/documents/C-D1/modifier?carte_interne=1',data={'notes':'sans csrf'}).status_code==400
    for url in ('/documents?type=bien&entite=ABSENT','/documents?entite=ABSENT','/documents/ajouter?type_entite=bien&id_entite=ABSENT'):
        assert client.get(url+'&carte_interne=1').status_code==404
    _,data=form(client,'/documents/C-D1/modifier?carte_interne=1')
    for ident in ('ABSENT','DL-invalide','DL-999999'):
        assert client.post(f'/documents/{ident}/supprimer?carte_interne=1',data={'csrf_token':data['csrf_token']}).status_code==404

def test_multiple_classique_json_et_interne_form_cible(docs):
    client,path,folder=docs
    token=soup(client.get('/documents/archivage?carte_interne=1')).select_one('[name=csrf_token]')['value']
    before=snapshot(path,folder)
    r=client.post('/documents/archiver_multiple?carte_interne=1',data={'csrf_token':token})
    assert r.status_code==422 and r.json['carte_refus']['formulaire']=='document:archiver_multiple'
    assert snapshot(path,folder)==before
    r=client.post('/documents/archiver_multiple',json={'ids':['C-D1']},headers={'X-CSRFToken':token})
    assert r.status_code==200 and r.json=={'archive':1}
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT archive FROM documents WHERE id_document="C-D2"').fetchone()[0]==0
    r=client.post('/documents/archiver_multiple?carte_interne=1',data={'csrf_token':token,'ids[]':'C-D2','retour':'//example.invalid'})
    assert r.status_code==302 and urlsplit(r.location).path=='/documents/archivage'

@pytest.mark.parametrize('action,extra,expected',[('definir_annee',{'annee':'1600'},422),('rattacher_locataire',{'id_locataire':'C-L2'},422),('desarchiver',{},422)])
def test_actions_refus_cle_exacte_sans_effet(docs,action,extra,expected):
    client,path,folder=docs
    _,data=form(client,'/documents/C-D1/modifier?carte_interne=1')
    before=snapshot(path,folder)
    response=client.post(f'/documents/C-D1/{action}?carte_interne=1',data={'csrf_token':data['csrf_token'],**extra})
    assert response.status_code==expected
    dto=response.json['carte_refus']
    assert dto['formulaire']==f'document:{action}:C-D1'
    assert dto['action']==f'/documents/C-D1/{action}'
    assert snapshot(path,folder)==before

@pytest.mark.parametrize('action',['supprimer','archiver_prudent','desarchiver_prudent','definir_annee','rattacher_locataire','delier_locataire'])
def test_actions_panne_apres_effet_a_verifier(docs,monkeypatch,action):
    from routes import documents
    client,path,folder=docs
    _,data=form(client,'/documents/C-D1/modifier?carte_interne=1')
    if action=='desarchiver_prudent':
        with sqlite3.connect(path) as db:
            db.execute("UPDATE documents SET archive=1 WHERE id_document='C-D1'")
    def echec(*a,**k): raise RuntimeError('journal fictif indisponible')
    monkeypatch.setattr(documents,'enregistrer_action',echec)
    response=client.post(f'/documents/C-D1/{action}?carte_interne=1',data={'csrf_token':data['csrf_token'],'annee':'2025','id_locataire':'C-L1'})
    assert response.status_code==500
    assert response.json['carte_verification']['formulaire']==f'document:{action}:C-D1'

def test_widgets_liens_origines_et_cles(docs):
    from flask import render_template
    client,path,_=docs
    from routes.documents import get_document
    with client.application.test_request_context('/biens/C-B1/modifier?carte_interne=1'):
        for kind in ('bien','locataire','artisan','syndic','societe','travaux','entretien','regularisation'):
            html=render_template('_documents_widget.html',widget_type_entite=kind,widget_id_entite='C-B1',widget_docs=[get_document('C-D1')])
            parsed=BeautifulSoup(html,'html.parser')
            assert parsed.select_one('form')['data-carte-formulaire']=='document:supprimer:C-D1'
            if kind in ('bien','locataire','artisan','syndic','societe'):
                link=parsed.select_one('a[href*="/importer"]')['href']
                assert parse_qs(urlsplit(link).query)['origine']==[kind]
                assert parse_qs(urlsplit(link).query)['id_entite']==['C-B1']

def test_liste_filtre_historique_reste_selectionne(docs):
    client,path,_=docs
    with sqlite3.connect(path) as db:
        db.execute("UPDATE societes SET archive=1 WHERE id_societe='C-S1'")
        db.execute("UPDATE locataires SET archive=1,statut_locataire='Sorti' WHERE id_locataire='C-L1'")
    for query,ident in [('entite=C-S1','C-S1'),('type=locataire&entite=C-L1','C-L1')]:
        parsed=soup(client.get('/documents?carte_interne=1&'+query))
        assert parsed.select_one('select[name=entite] option[selected]')['value']==ident
        assert ident in parsed.select_one('[data-fiche-contexte]').text
