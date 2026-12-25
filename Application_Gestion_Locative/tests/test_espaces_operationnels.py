"""Documentation retirée de la version publique."""
import sqlite3
from urllib.parse import urlsplit, parse_qs
from pathlib import Path
import re
import json
import shutil
import subprocess

import pytest
from tests import aides_html
from tests.test_portefeuille_visuel import portefeuille, page


def test_bureau_selection_vacant_et_lecture_sans_bail_materialise(portefeuille):
    client, db, _ = portefeuille
    with sqlite3.connect(db) as conn:
        avant = list(conn.iterdump())
    soup = page(client, '/espace/gestion_locative?id_societe=PV-H&periode=2026-08&id_bien=PV-A&id_locataire=PV-CAM')
    assert len(soup.select('.eo-dossier')) == 2
    assert 'Camille Fictive' in soup.select_one('#eo-detail').get_text()
    assert 'Aucun bail enregistré' in soup.get_text()
    assert 'PV-C' not in soup.select_one('.eo-liste').get_text()
    vacant = page(client, '/espace/gestion_locative?id_societe=PV-R')
    assert 'Aucun locataire actif' in vacant.get_text()
    assert 'Enregistrer un paiement' not in vacant.get_text()
    assert 'Ancien Occupant' not in vacant.get_text()
    with sqlite3.connect(db) as conn:
        assert list(conn.iterdump()) == avant


@pytest.mark.parametrize('params',[
    'id_societe=PV-R&id_bien=PV-A', 'id_societe=PV-H&id_locataire=PV-SORTI',
    'id_bien=PV-A&id_locataire=PV-ALEX', 'id_societe=ABSENTE'])
def test_selection_incoherente_rejetee(portefeuille, params):
    client, _, _ = portefeuille
    assert client.get('/espace/gestion_locative?' + params).status_code == 404


def test_mois_et_retour_paiement_conservent_periode_societe(portefeuille):
    client, db, _ = portefeuille
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO flux_financiers(id_transaction,id_locataire,mois_facturation,loyer_hc_appele,charges_appelees,total_appele,total_encaisse_reel,solde_comptable,statut_paiement,archive,report_mois_precedent) VALUES('EO-F','PV-CAM','2026-08',82000,9000,131000,51000,80000,'Partiel',0,40000)")
    soup = page(client, '/espace/gestion_locative?id_societe=PV-H&periode=2026-08&vue=mois')




    assert 'Reste dû 400,00' in soup.select_one('.eo-mois').get_text()
    assert 'Report antérieur' not in soup.get_text() and 'Total appelé, report compris' not in soup.get_text()
    lien = next(a['href'] for a in soup.select('.eo-mois a') if a.text == 'Enregistrer un paiement')
    token = parse_qs(urlsplit(lien).query)['nav_retour'][0]
    from services.navigation_unifiee import lire_retour
    with client.application.test_request_context('/'):
        retour = lire_retour(token)
        assert parse_qs(urlsplit(retour).query) == {'id_societe':['PV-H'], 'periode':['2026-08'], 'vue':['mois']}
    assert client.get('/espace/gestion_locative?periode=2026-19').status_code == 400


def test_cinq_accueils_et_catalogues_secondaires_vides(app_test):
    for espace in ('gestion_locative','finances','documents','pilotage','reglages'):
        soup=page(app_test, '/espace/'+espace)
        assert soup.select_one('[data-espace-operationnel="'+espace+'"]')
        assert len(soup.select('h1')) == 1
        assert not soup.select('.global-breadcrumb, .un-page-title, .un-portee')
        if espace in ('gestion_locative','finances'):
            assert soup.select_one('.eo-barre .eo-modes')
            assert soup.select_one('.eo-barre .eo-periode')
        secondaire=soup.select_one('.eo-secondaire')['href']
        catalogue=page(app_test, secondaire)
        assert catalogue.select('.un-hub-groupe')


def test_reglages_valeurs_reelles_post_retour_et_secret_non_expose(portefeuille):
    client, db, _ = portefeuille
    from database import set_parametre, get_parametre
    set_parametre('envoi_courriels_actif','1')
    set_parametre('smtp_host','smtp.fictif.invalid')
    set_parametre('smtp_mdp','SECRET_QA_NON_AFFICHABLE')
    soup=page(client,'/espace/reglages?section=courriers&id_societe=PV-H')
    assert soup.select_one('[name=smtp_host]')['value']=='smtp.fictif.invalid'
    assert 'SECRET_QA_NON_AFFICHABLE' not in str(soup)
    form=soup.select_one('.eo-form')
    champs={e['name']:e.get('value','') for e in form.select('input[name]')}
    champs['smtp_host']='smtp.nouveau.invalid'
    response=client.post(form['action'], data=champs)
    assert response.status_code==302
    assert urlsplit(response.location).path=='/espace/reglages'
    assert parse_qs(urlsplit(response.location).query)=={'section':['courriers']}
    assert get_parametre('smtp_host')=='smtp.nouveau.invalid'
    assert get_parametre('smtp_mdp')=='SECRET_QA_NON_AFFICHABLE'
    assert 'Paramètres sauvegardés.' in page(client,response.location).get_text()
    assert 'Paramètres sauvegardés.' not in page(client,response.location).get_text()


def test_pilotage_source_reelle_et_selection_perimee(portefeuille):
    client, _, _ = portefeuille
    soup=page(client,'/espace/pilotage?id_societe=PV-H')
    assert 'Échéances et actions' in soup.get_text()
    assert client.get('/espace/pilotage?id_societe=PV-H&selection=INEXISTANTE').status_code==404


def test_rattachement_sans_url_reste_texte_et_changement_societe_garde_vue(portefeuille):
    client, db, _ = portefeuille
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO documents(id_document,type_entite,id_entite,nom_fichier,type_document,archive) VALUES('EO-META','artisan','META-1','Pièce sans dossier','Autre',0)")
    soup=page(client,'/espace/documents?selection=EO-META')
    assert soup.select_one('#eo-detail .eo-actions span') is not None
    assert not soup.select('#eo-detail a[href=""]')
    for source in ('encaissements','banque'):
        soup=page(client,'/espace/finances?id_societe=PV-H&source='+source+'&periode=2026-08')
        form=soup.select_one('.eo-contexte')
        assert form.select_one('[name=source]')['value']==source
        assert form.select_one('[name=periode]')['value']=='2026-08'
        assert not form.select('[name=selection]')
    soup=page(client,'/espace/documents?id_societe=PV-H&q=assurance')
    assert soup.select_one('.eo-contexte [name=q]')['value']=='assurance'


def test_theme_initial_sombre_et_patrimoine_preserve(portefeuille):
    client, _, _ = portefeuille
    soup=page(client,'/portefeuille')
    assert soup.html['data-theme']=='dark' and soup.html['data-bs-theme']=='dark'
    assert len(soup.select('article[data-bien]'))==3
    base=Path('templates/base.html').read_text(encoding='utf8')
    assert "return 'dark';" in base
    assert "if (theme === 'dark' || theme === 'light') return theme;" in base


def test_theme_execute_sans_choix_avec_choix_et_stockage_indisponible():
    base=Path('templates/base.html').read_text(encoding='utf8')
    script=next(s for attributs,s in aides_html.scripts(base) if not attributs and 'function storedTheme()' in s)
    node=shutil.which('node')
    if not node:
        pytest.skip('Node indisponible ; recette native requise pour le thème')
    programme=r'''
const vm=require('node:vm');
for(const initial of [null,'light','dark','invalide','bloque']){
  let saved=initial, click;const attrs={};
  const root={setAttribute(k,v){attrs[k]=v},getAttribute(k){return attrs[k]}};
  const button={setAttribute(){},addEventListener(_,fn){click=fn}};
  const localStorage={getItem(){if(initial==='bloque')throw Error('storage');return saved},setItem(k,v){if(initial==='bloque')throw Error('storage');saved=v}};
  const document={documentElement:root,querySelector(s){return s==='[data-theme-toggle]'?button:null}};
  vm.runInNewContext(SOURCE,{document,localStorage});
  const attendu=initial==='light'?'light':'dark';
  if(attrs['data-theme']!==attendu||attrs['data-bs-theme']!==attendu)throw Error('initial '+initial);
  click();const suivant=attendu==='light'?'dark':'light';
  if(attrs['data-theme']!==suivant)throw Error('bascule');
  if(initial!=='bloque'&&saved!==suivant)throw Error('persistance');
}
'''.replace('SOURCE',json.dumps(script))
    resultat=subprocess.run([node,'-e',programme],capture_output=True,text=True)
    assert resultat.returncode==0,resultat.stderr
