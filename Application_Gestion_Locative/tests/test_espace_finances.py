"""Documentation retirée de la version publique."""
import hashlib
import sqlite3
from pathlib import Path

import pytest
from tests.test_vc02_operations_contextuelles import operations
from tests.test_portefeuille_visuel import portefeuille

def construire(client, **kwargs):
    from services.espace_finances import construire_operations
    with client.application.test_request_context('/espace/finances?id_societe=VC-S1'):
        return construire_operations(**kwargs)

def test_depenses_selection_perimetre_et_piece_non_inventee(operations):
    client, _ = operations
    data = construire(client, id_societe='VC-S1', periode='2026-08', selection='depense:VC-D1')
    assert {o['cle'] for o in data['operations']} == {'depense:VC-D1','depense:VC-DS'}
    selected = data['selection']
    assert selected['montant'] == 12345
    assert selected['societe'] == 'Société fictive 1'
    assert selected['bien'] == 'Adresse fictive 1'
    assert any('/portefeuille/biens/VC-B1' in l['url'] for l in selected['liens'])
    assert not any('document' in l['url'] for l in selected['liens'])
    sans_bien = construire(client,id_societe='VC-S1',selection='depense:VC-DS')['selection']
    assert sans_bien['bien'] == 'Sans bien renseigné'
    assert not any('/portefeuille/' in l['url'] for l in sans_bien['liens'])

@pytest.mark.parametrize('kwargs', [
    {'source':'inconnue'}, {'id_societe':'absente'}, {'periode':'2026-13'},
    {'id_societe':'VC-S1','selection':'depense:VC-D2'},
    {'id_societe':'VC-S1','selection':'depense:effacee'},
    {'id_societe':'VC-S1','selection':'depense:VC-D1','periode':'2026-09'},
    {'source':'banque','selection':'depense:VC-D1'},
])
def test_selection_incoherente_refuse(operations, kwargs):
    client,_=operations
    with pytest.raises(ValueError): construire(client, **kwargs)

def test_sources_vides(app_test):
    for source in ('depenses','encaissements','banque'):
        result=construire(app_test,source=source)
        assert result['operations']==[] and result['selection'] is None

@pytest.mark.parametrize('detail,attendu', [(3000,10000),(20000,20000)])
def test_encaissement_convention_legacy_detail_et_justificatif(operations,detail,attendu):
    client,path=operations
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO flux_paiements_details(id_transaction,date_paiement,montant_paye) VALUES ('VC-F1','2026-09-03',?)",(detail,))
        db.execute("INSERT INTO documents_flux(id_transaction,nom_fichier,chemin_fichier) VALUES ('VC-F1','Justificatif fictif.pdf','fictif.pdf')")
        db.execute("INSERT INTO documents_flux(id_transaction,nom_fichier,archive) VALUES ('VC-F1','Archive.pdf',1)")
        db.execute("UPDATE flux_financiers SET total_encaisse_reel=0 WHERE id_transaction='VC-F2'")
    result=construire(client,source='encaissements',id_societe='VC-S1',periode='2026-08')
    assert len(result['operations'])==1
    row=result['selection']
    assert row['montant']==attendu and row['montant']!=55000
    assert row['date']=='2026-08' and result['periode_libelle']=='Mois de loyer'
    assert row['nature']=='Cumul encaissé du mois de loyer'
    assert [l['libelle'] for l in row['liens'] if '/flux/document/' in l['url']] == ['Justificatif fictif.pdf']
    assert construire(client,source='encaissements',id_societe='VC-S2')['operations']==[]
    assert construire(client,source='encaissements',id_societe='VC-S1',periode='2026-09')['operations']==[]

def test_banque_liaison_etrangere_non_exposee_sources_distinctes(operations):
    client,path=operations
    with sqlite3.connect(path) as db:
        for ident,soc,cible in [('BK1','VC-S1','VC-F1'),('BK2','VC-S1','VC-F2'),('BK3','VC-S2','VC-F2')]:
            db.execute("INSERT INTO releve_bancaire(id_ligne,id_societe,date_operation,montant,id_transaction,libelle) VALUES (?,?,'2026-08-03',10000,?,'Virement fictif')",(ident,soc,cible))
    data=construire(client,source='banque',id_societe='VC-S1',selection='banque:BK2')
    assert {o['cle'] for o in data['operations']}=={'banque:BK1','banque:BK2'}
    assert data['selection']['bien']=='Sans bien renseigné'
    assert data['selection']['rattachement']=='Rattachement indisponible ou incohérent'
    assert not any('VC-F2' in l['url'] or 'VC-B2' in l['url'] for l in data['selection']['liens'])
    assert 'total' not in data
    linked=construire(client,source='banque',id_societe='VC-S1',selection='banque:BK1')['selection']
    assert linked['bien']=='Adresse fictive 1'
    assert any('/flux/VC-F1/paiement' in l['url'] for l in linked['liens'])
    with pytest.raises(ValueError): construire(client,source='banque',id_societe='VC-S1',selection='banque:BK3')

def test_services_lecture_ne_materialisent_aucun_bail(operations):
    client,path=operations
    avant=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    for source in ('depenses','encaissements','banque'):
        construire(client,source=source,id_societe='VC-S1')
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==avant

def test_societe_archivee_et_bien_etranger_ne_deviennent_pas_dossier(operations):
    client,path=operations
    with sqlite3.connect(path) as db:
        db.execute("UPDATE depenses SET id_bien='VC-B2' WHERE id_depense='VC-D1'")
        db.execute("UPDATE societes SET archive=1 WHERE id_societe='VC-S2'")
    with pytest.raises(ValueError): construire(client,id_societe='VC-S2')
    detail=construire(client,id_societe='VC-S1',selection='depense:VC-D1')['selection']
    assert detail['bien']=='Bien à vérifier'
    assert not any('/portefeuille/' in l['url'] for l in detail['liens'])

def _acces(client, url):
    from tests.test_portefeuille_visuel import page
    from urllib.parse import urlsplit, parse_qs
    soup = page(client, url)
    nav = soup.select_one('.eo-barre nav.eo-acces')
    liens = {a.get_text(strip=True): a['href'] for a in nav.select('a')} if nav else {}
    return soup, nav, liens, urlsplit, parse_qs

def test_acces_directs_finances_cibles_et_societe(portefeuille):
    client, _, _ = portefeuille
    soup, nav, liens, urlsplit, parse_qs = _acces(client, '/espace/finances?id_societe=PV-H')
    assert nav['aria-label'] == 'Accès directs'
    assert set(liens) == {'Comptabilité', 'Fiscalité (2072, 2044)'}
    compta = urlsplit(liens['Comptabilité'])
    assert compta.path == '/comptabilite'
    assert parse_qs(compta.query)['id_societe'] == ['PV-H']
    assert urlsplit(liens['Fiscalité (2072, 2044)']).path == '/fiscal/hub'
    for href in liens.values():
        assert client.get(href).status_code == 200
    assert 'vue=fonctions' in soup.select_one('.eo-secondaire')['href']
    assert nav.find_next_sibling('a', class_='eo-secondaire') is not None

def test_acces_directs_finances_sans_societe_et_hors_barre_modes(portefeuille):
    client, _, _ = portefeuille
    soup, nav, liens, urlsplit, parse_qs = _acces(client, '/espace/finances')
    assert 'id_societe' not in parse_qs(urlsplit(liens['Comptabilité']).query)
    assert 'id_societe' not in parse_qs(urlsplit(liens['Fiscalité (2072, 2044)']).query)
    modes = soup.select_one('.eo-modes')
    assert modes.select('a') and not modes.select('.eo-acces, [href*="/comptabilite"], [href*="/fiscal"]')
    assert not nav.find_parent(class_='eo-modes')

    assert len(modes.select('a[aria-current=page]')) == 1

def test_acces_directs_absents_des_autres_espaces(portefeuille):
    client, _, _ = portefeuille
    from tests.test_portefeuille_visuel import page
    for espace in ('gestion_locative', 'documents', 'pilotage', 'reglages'):
        assert not page(client, '/espace/' + espace).select('.eo-acces')
