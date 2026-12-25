"""Documentation retirée de la version publique."""
import sqlite3

import pytest
from bs4 import BeautifulSoup
from tests.test_vc02_operations_contextuelles import operations, rendu

@pytest.fixture
def analyses(operations):
    client,path=operations
    with sqlite3.connect(path) as db:
        db.execute("UPDATE societes SET regime_fiscal='IR'")
    return client,path

@pytest.mark.parametrize('url',[
    '/comptabilite', '/comptabilite?onglet=par-entite&id_societe=VC-S1&annee=2026',
    '/comptabilite?onglet=par-bien&id_bien=VC-B1&annee=2026',
    '/comptabilite?onglet=a-verifier&id_societe=VC-S1&annee=2026',
    '/comptabilite-controle?id_societe=VC-S1&id_bien=VC-B1&annee=2026',
    '/comptabilite/entite/VC-S1?annee=2026', '/comptabilite/bien/VC-B1?annee=2026',
    '/comptabilite/socle?id_societe=VC-S1', '/comptabilite/cockpit/VC-S1?annee=2026',
    '/comptabilite/alertes?id_societe=VC-S1&annee=2026',
    '/comptabilite/rapprochements?id_societe=VC-S1&annee=2026',
    '/parametres/categories-comptables', '/rentabilite', '/fiscal/hub',
    '/fiscal?societe=VC-S1&annee=2026', '/fiscal/consolidee?annee=2026',
    '/fiscal/2072/VC-S1?annee=2026', '/fiscal/preparation?annee=2026',
    '/rapprochement?id_societe=VC-S1',
])
def test_vues_contexte_unique_et_montants_classiques(analyses,url):
    client,_=analyses
    with rendu(client) as captures:
        classique=client.get(url)
    assert classique.status_code==200
    avant=captures[-1][1]
    with rendu(client) as captures:
        interne=client.get(url+('&' if '?' in url else '?')+'carte_interne=1')
    assert interne.status_code==200
    apres=captures[-1][1]
    soup=BeautifulSoup(interne.text,'html.parser')
    assert len(soup.select('[data-fiche-contexte]'))==1

    for key in ('synthese','synthese_2044','synthese_v2','cartes_synthese','biens','releves','stats','socle'):
        if key in avant:
            assert apres.get(key)==avant[key],key
    assert 'fiche_contexte' in apres

@pytest.mark.parametrize('url',[
    '/comptabilite/entite/INCONNU', '/comptabilite/bien/INCONNU',
    '/comptabilite/cockpit/INCONNU','/comptabilite/socle?id_societe=INCONNU',
    '/rapprochement?id_societe=INCONNU','/fiscal?societe=INCONNU',
])
def test_identifiant_inconnu_ne_rend_pas_global(analyses,url):
    client,_=analyses
    assert client.get(url+('&' if '?' in url else '?')+'carte_interne=1').status_code==404

def test_portee_entite_bien_et_export_identiques(analyses):
    client,_=analyses
    url='/comptabilite-controle?id_societe=VC-S1&id_bien=VC-B1&annee=2026'
    with rendu(client) as captures:
        response=client.get(url+'&carte_interne=1')
    assert response.status_code==200
    soup=BeautifulSoup(response.text,'html.parser')
    assert not soup.select('select[name=id_societe],select[name=id_bien]')
    assert soup.select_one('input[name=id_societe]')['value']=='VC-S1'
    assert soup.select_one('input[name=id_bien]')['value']=='VC-B1'
    csv='/comptabilite-controle/export.csv?id_societe=VC-S1&id_bien=VC-B1&annee=2026'
    classique=client.get(csv);interne=client.get(csv+'&carte_interne=1')
    assert classique.status_code==interne.status_code==200
    assert classique.data==interne.data
    assert b'VC-B2' not in interne.data and b'VC-L2' not in interne.data
    assert client.get('/comptabilite/entite/VC-S1?carte_interne=1&id_bien=VC-B2').status_code==400
    assert client.get('/comptabilite-controle/export.csv?carte_interne=1&id_societe=VC-S1&id_bien=VC-B2').status_code==400

def test_banque_vide_sans_mouvement_ou_filtre_et_ordre_classique(analyses):
    client,path=analyses
    get=client.get('/rapprochement?carte_interne=1&id_societe=VC-S1')
    soup=BeautifulSoup(get.text,'html.parser')
    assert soup.select_one('[data-testid=vc05-resultats-vides]')['data-etat-vide']=='aucun-mouvement'
    assert 'Aucun mouvement bancaire enregistré' in soup.text
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO releve_bancaire(id_ligne,id_societe,date_operation,libelle,montant,statut) VALUES ('VC05-VIDE','VC-S1','2026-08-20','Mouvement existant',10000,'Rapproché')")
    get=client.get('/rapprochement?carte_interne=1&id_societe=VC-S1&statut=Non+rapproch%C3%A9')
    soup=BeautifulSoup(get.text,'html.parser')
    vide=soup.select_one('[data-testid=vc05-resultats-vides]')
    assert vide['data-etat-vide']=='filtre'
    assert 'Aucun relevé importé' not in soup.text
    visible=client.get(vide.select_one('a')['href'])
    assert 'Mouvement existant' in visible.text
    assert get.text.index('data-testid="vc05-banque-resultats"') < get.text.index('id="vc05-banque-import"')
    classique=client.get('/rapprochement?id_societe=VC-S1')
    assert classique.text.index('Importer un relevé bancaire (CSV)') < classique.text.index('data-testid="vc05-banque-resultats"')
