"""Documentation retirée de la version publique."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import json
import sqlite3
import pytest
from db.revision_irl import calcul_ratio, calculer_revision, appliquer_revision, migrer_revision_irl

@pytest.fixture(autouse=True)
def horloge_fixee(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('db.revision_irl.aujourdhui', lambda: date(2026, 9, 27))

@pytest.mark.parametrize('territoire,annee,trimestre,avant,apres', [
    ('continental',2022,'T2','131.12','135.84'),
    ('corse',2022,'T2','131.12','135.84'),
    ('article73',2022,'T2','131.12','135.84'),
    ('continental',2022,'T3','131.67','136.27'),
    ('corse',2022,'T3','131.67','134.30'),
    ('article73',2022,'T3','131.67','134.96'),
    ('continental',2024,'T1','138.61','143.46'),
    ('corse',2024,'T1','136.60','139.33'),
    ('article73',2024,'T1','137.27','140.70'),
    ('continental',2024,'T2','140.59','145.17'),
    ('corse',2024,'T2','138.55','143.07'),
    ('article73',2024,'T2','139.23','143.77'),
])
def test_oracle_insee(db_test, territoire, annee, trimestre, avant, apres):

    with sqlite3.connect(db_test) as c:
        a,b = [c.execute('SELECT valeur FROM series_irl_verifiees WHERE territoire=? AND trimestre=? AND annee=?',
            (territoire,trimestre,y)).fetchone()[0] for y in (annee-1,annee)]
    assert (a,b) == (avant,apres)
    attendu = int((Decimal(100000)*Decimal(apres)/Decimal(avant)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    assert calcul_ratio(100000,a,b)[0] == attendu
    assert calcul_ratio(100000,a,b)[2] is False

@pytest.mark.parametrize('base,ref,new,resultat', [(100000,100,104,104000),
    (100000,104,100,96154),(1,100,150,2),(0,100,104,0),
    (100000,100,100,100000),(999999999,100,104,1039999999)])
def test_ratio_centimes(base, ref, new, resultat):
    assert calcul_ratio(base,ref,new)[0] == resultat

@pytest.fixture
def contrat(db_test):
    with sqlite3.connect(db_test) as c:
        c.executescript('''INSERT INTO societes(id_societe,nom_societe) VALUES ('A','Fictive A'),('B','Fictive B');
            INSERT INTO biens(id_bien,id_societe,dpe_classe,surface_m2) VALUES ('BA','A','D',50),('BB','B','D',50);
            INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,statut_locataire,
                date_entree_bail,loyer_hc_bail,loyer_hc_indexe,trimestre_irl_ref,periodicite_revision)
                VALUES ('LA','Fictif A','BA','Actif','2024-09-01',100000,100000,'T2-2024','Annuelle'),
                ('LB','Fictif B','BB','Actif','2024-09-01',200000,200000,'T2-2024','Annuelle');''')
        for loc in ('LA','LB'):
            c.execute('INSERT INTO contrats_revision_irl VALUES (?,?,?,?,?,?,?,?,?,?)',
                (loc,1,'continental','T2','2025-09-01',2025,'2024-09-01','2026-09-15','Bail fictif, clause 5','Notification fictive, lettre et preuve d’envoi'))

        c.execute("INSERT OR REPLACE INTO series_irl_verifiees VALUES ('continental','T2',2026,'104','2026-07-15','https://www.insee.fr/fixture',1)")
        c.execute("UPDATE series_irl_verifiees SET valeur='100' WHERE territoire='continental' AND trimestre='T2' AND annee=2025")
    return db_test

def calc(path, loc='LA', today=date(2026,9,27)):
    with sqlite3.connect(path) as c:
        c.row_factory = sqlite3.Row
        return calculer_revision(c,loc,today)

def snapshot(path):
    with sqlite3.connect(path) as c:
        return tuple(tuple(c.execute('SELECT * FROM ' + table).fetchall()) for table in
                     ('locataires','historique_revisions','flux_financiers','preuves_revision_irl'))

def test_trimestre_contractuel_et_annee_sans_rattrapage(contrat):
    with sqlite3.connect(contrat) as c:

        c.execute("INSERT OR REPLACE INTO series_irl_verifiees VALUES ('continental','T3',2026,'999','2026-09-01','https://www.insee.fr/fixture',1)")
    p=calc(contrat)
    assert (p['trimestre_ref'],p['trimestre_nouveau'],p['nouveau_loyer']) == ('T2-2025','T2-2026',104000)
    assert p['date_effet'] == '2026-09-15'

@pytest.mark.parametrize('sql,motif', [
    ("UPDATE contrats_revision_irl SET clause=NULL",'clause'),
    ("UPDATE contrats_revision_irl SET clause=0",'clause'),
    ("UPDATE contrats_revision_irl SET territoire=NULL",'territoire'),
    ("UPDATE contrats_revision_irl SET trimestre='T3'",'discordant'),
    ("UPDATE contrats_revision_irl SET date_demande='2025-09-15'",'Saisie historique à vérifier'),
    ("UPDATE contrats_revision_irl SET date_demande='2027-09-15'",'futures'),
    ("DELETE FROM series_irl_verifiees WHERE annee=2026",'manquant'),
    ("UPDATE series_irl_verifiees SET verifie=0 WHERE annee=2026",'vérifié'),
    ("UPDATE series_irl_verifiees SET publie_le='2026-10-15' WHERE annee=2026",'publié'),
    ("UPDATE biens SET dpe_classe='F'",'DPE F'),
    ("UPDATE biens SET dpe_classe='G'",'DPE G'),
    ("UPDATE biens SET dpe_classe=''",'DPE inconnue'),
])
def test_refus_sans_mutation(contrat,sql,motif):
    with sqlite3.connect(contrat) as c:
        c.execute(sql)
    avant=snapshot(contrat)
    with pytest.raises(ValueError,match=motif):
        calc(contrat)
    assert snapshot(contrat)==avant

def test_baisse_ordinaire_hors_gel(contrat):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE series_irl_verifiees SET valeur='96' WHERE annee=2026")
    assert calc(contrat)['nouveau_loyer']==96000

def test_verrou_et_preuve_immuable(contrat):
    p=calc(contrat)
    with sqlite3.connect(contrat) as c:
        c.row_factory=sqlite3.Row
        c.execute('BEGIN IMMEDIATE')
        applied=appliquer_revision(c,'LA',p['empreinte'],date(2026,9,27))
    with sqlite3.connect(contrat) as c:
        saved=json.loads(c.execute('SELECT contenu FROM preuves_revision_irl').fetchone()[0])
        assert saved['serie']=='001515333'
        assert saved['date_effet']=='2026-09-15'
        assert c.execute("SELECT loyer_hc_indexe FROM locataires WHERE id_locataire='LB'").fetchone()[0]==200000
        c.execute("UPDATE series_irl_verifiees SET valeur='999' WHERE annee=2026")
        assert json.loads(c.execute('SELECT contenu FROM preuves_revision_irl').fetchone()[0])==saved
    with pytest.raises(ValueError,match='déjà'):
        calc(contrat)

def test_concurrence_refuse_avant_ecriture(contrat):
    p=calc(contrat)
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE locataires SET loyer_hc_indexe=100001 WHERE id_locataire='LA'")
    avant=snapshot(contrat)
    with sqlite3.connect(contrat) as c:
        c.row_factory=sqlite3.Row
        with pytest.raises(ValueError,match='modifié'):
            appliquer_revision(c,'LA',p['empreinte'],date(2026,9,27))
    assert snapshot(contrat)==avant

def test_migration_idempotente_preserve_historique(contrat):
    avant=snapshot(contrat)
    with sqlite3.connect(contrat) as c:
        migrer_revision_irl(c)
        migrer_revision_irl(c)
        assert c.execute("SELECT valeur FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T2' AND annee=2025").fetchone()[0]=='100'
    assert snapshot(contrat)==avant

def test_routes_serveur_unitaire_collectif_courrier(contrat,app_test):
    p=calc(contrat)
    avant=snapshot(contrat)
    assert app_test.post('/revision/LA/appliquer',data={'nouveau_loyer':'1','indice':'MANUEL'}).status_code==302
    assert snapshot(contrat)==avant
    html=app_test.get('/revision').get_data(as_text=True)
    assert p['empreinte'] in html
    assert 'Références du bail' in html
    response=app_test.post('/revision/LA/appliquer',data={'irl_empreinte':p['empreinte'],'nouveau_loyer':'1','indice':'ILC'})
    assert 'id_revision=' in response.location
    lettre=app_test.get(response.location+'&nouveau_loyer=1&irl_ref=999').get_data(as_text=True)
    assert '001515333' in lettre and '15/09/2026' in lettre and '104' in lettre
    assert '1<sup>er</sup> 15/09/2026' not in lettre
    assert 'id_revision=' in lettre
    p2=calc(contrat,'LB')
    response=app_test.post('/revision/appliquer-tous',data={'ids':['LB'],'irl_empreinte_LB':p2['empreinte']})
    assert response.status_code==200
    with sqlite3.connect(contrat) as c:
        assert c.execute('SELECT COUNT(*) FROM historique_revisions').fetchone()[0]==2
        assert c.execute("SELECT loyer_hc_indexe FROM locataires WHERE id_locataire='LB'").fetchone()[0]==208000

def test_saisie_references_et_indices(contrat,app_test):
    assert app_test.get('/revision/LA/references').status_code==200
    response=app_test.post('/revision/LA/references',data=dict(operation='indice',territoire='corse',trimestre='T2',annee='2026',
        valeur='144.56',publie_le='2026-07-15',source='https://www.insee.fr/fr/statistiques/fixture',verifie='1'))
    assert response.status_code==302

@pytest.mark.parametrize('territoire', ['continental','corse','article73'])
@pytest.mark.parametrize('annee,trimestre', [(2022,'T2'),(2022,'T3'),(2024,'T1'),(2024,'T2')])
def test_parcours_historique_territorial(contrat,territoire,annee,trimestre):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE locataires SET date_entree_bail='2021-01-01',trimestre_irl_ref=?", (trimestre+'-2021',))
        c.execute('''UPDATE contrats_revision_irl SET territoire=?,trimestre=?,
            premiere_echeance='2022-11-01',premiere_annee_indice=2022,
            date_contrat_regime='2021-01-01',date_demande=?''', (territoire,trimestre,f'{annee}-11-01'))
    p=calc(contrat,today=date(annee,11,1))
    assert p['trimestre_nouveau']==f'{trimestre}-{annee}'
    assert p['trimestre_ref']==f'{trimestre}-{annee-1}'
    assert p['territoire']==territoire
    assert p['nouveau_loyer']==int((Decimal(100000)*Decimal(p['irl_nouveau'])/Decimal(p['irl_ref'])).quantize(Decimal('1'),rounding=ROUND_HALF_UP))

def test_g8_erreur_technique_annule_historique_et_loyer(contrat,app_test):
    p=calc(contrat)
    with sqlite3.connect(contrat) as c:
        c.execute("CREATE TRIGGER panne_revision BEFORE UPDATE ON locataires BEGIN SELECT RAISE(ABORT,'PANNE FICTIVE'); END")
    avant=snapshot(contrat)
    response=app_test.post('/revision/LA/appliquer',data={'irl_empreinte':p['empreinte']})
    assert response.status_code==302
    assert snapshot(contrat)==avant
    response=app_test.post('/revision/appliquer-tous',data={'ids':['LA'],'irl_empreinte_LA':p['empreinte']})
    assert response.status_code==200
    assert 'Échec technique' in response.get_data(as_text=True)
    assert snapshot(contrat)==avant

def test_pdf_meme_preuve_que_courrier(contrat,app_test,monkeypatch):
    p=calc(contrat)
    app_test.post('/revision/LA/appliquer',data={'irl_empreinte':p['empreinte']})
    from routes.locatif import revisions
    import pdf_service
    monkeypatch.setattr(pdf_service,'get_pdf_engine',lambda: 'fixture')
    capture={}
    def rendu(template,donnees,nom):
        capture.update(donnees)
        return 'PDF fictif'
    monkeypatch.setattr(revisions,'generer_pdf_depuis_template',rendu)
    assert app_test.get('/revision/LA/pdf?nouveau_loyer=1&irl_nouveau=999').status_code==200
    assert capture['nouveau_loyer']==104000
    assert capture['irl_nouveau']==104
    assert capture['date_effet_label']=='15/09/2026'
    assert capture['serie_irl']=='001515333'

@pytest.mark.parametrize('sql', ["UPDATE series_irl_verifiees SET valeur='105' WHERE annee=2026",
    "UPDATE contrats_revision_irl SET clause=0 WHERE id_locataire='LA'",
    "UPDATE biens SET dpe_classe='G' WHERE id_bien='BA'"])
def test_post_collectif_refuse_changement_concurrent(contrat,app_test,sql):
    p=calc(contrat)
    with sqlite3.connect(contrat) as c:
        c.execute(sql)
    avant=snapshot(contrat)
    r=app_test.post('/revision/appliquer-tous',data={'ids':['LA'],'irl_empreinte_LA':p['empreinte']})
    assert r.status_code==200
    assert 'Erreur' in r.get_data(as_text=True)
    assert snapshot(contrat)==avant

def test_bissextile_date_contractuelle(contrat):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE locataires SET date_entree_bail='2023-02-28',trimestre_irl_ref='T4-2022'")
        c.execute("UPDATE contrats_revision_irl SET trimestre='T4',premiere_echeance='2024-02-29',premiere_annee_indice=2023,date_contrat_regime='2023-02-28',date_demande='2025-02-28'")
    p=calc(contrat,today=date(2025,2,28))
    assert p['echeance']=='2025-02-28'
    assert p['trimestre_nouveau']=='T4-2024'

def test_courrier_ancien_historique_preserve(contrat,app_test):
    with sqlite3.connect(contrat) as c:
        c.execute("INSERT INTO historique_revisions(id_locataire,date_revision,ancien_loyer,nouveau_loyer,variation_pct,indice,trimestre_ref,irl_ref,trimestre_nouveau,irl_nouveau) VALUES ('LA','2024-11-20',99000,100000,1.01,'IRL','T2-2023',140.59,'T2-2024',145.17)")
    avant=snapshot(contrat)
    r=app_test.get('/revision/LA/lettre?nouveau_loyer=1')
    assert r.status_code==200
    assert 'non documentée' in r.get_data(as_text=True)
    assert 'Justificatif de notification : non documenté' in r.get_data(as_text=True)
    assert snapshot(contrat)==avant

@pytest.mark.parametrize('classe', ['F','G'])
def test_r1_reconduction_connue_perime_qualification(contrat,app_test,classe):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE biens SET regime_location='Meublé',dpe_classe=? WHERE id_bien='BA'", (classe,))
        c.execute("UPDATE locataires SET date_entree_bail='2021-09-01',date_dernier_renouvellement='2025-09-01' WHERE id_locataire='LA'")
        c.execute("UPDATE contrats_revision_irl SET premiere_echeance='2022-09-01',premiere_annee_indice=2022,date_contrat_regime='2021-09-01' WHERE id_locataire='LA'")
    avant=snapshot(contrat)
    with pytest.raises(ValueError,match='qualification IRL périmée'):
        calc(contrat)
    assert app_test.post('/revision/LA/appliquer',data={'irl_empreinte':'ancien'}).status_code==302
    result=app_test.post('/revision/appliquer-tous',data={'ids':['LA'],'irl_empreinte_LA':'ancien'})
    assert 'qualification IRL périmée' in result.get_data(as_text=True)
    assert snapshot(contrat)==avant
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE contrats_revision_irl SET date_contrat_regime='2025-09-01' WHERE id_locataire='LA'")
    with pytest.raises(ValueError,match='DPE '+classe):
        calc(contrat)

@pytest.mark.parametrize('classe', ['F','G'])
def test_r1_ancien_bail_hors_champ_sans_reconduction_inventee(contrat,classe):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE biens SET dpe_classe=? WHERE id_bien='BA'",(classe,))
        c.execute("UPDATE locataires SET date_entree_bail='2021-09-01',date_dernier_renouvellement='' WHERE id_locataire='LA'")
        c.execute("UPDATE contrats_revision_irl SET premiere_echeance='2022-09-01',premiere_annee_indice=2022,date_contrat_regime='2021-08-20' WHERE id_locataire='LA'")
    assert calc(contrat)['nouveau_loyer']==104000
    with sqlite3.connect(contrat) as c:
        assert c.execute("SELECT date_dernier_renouvellement FROM locataires WHERE id_locataire='LA'").fetchone()[0]==''

def test_r1_renouvellement_apres_apercu_invalide_le_post(contrat,app_test):
    p=calc(contrat)
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE locataires SET date_dernier_renouvellement='2025-09-01' WHERE id_locataire='LA'")
    avant=snapshot(contrat)
    app_test.post('/revision/LA/appliquer',data={'irl_empreinte':p['empreinte']})
    assert snapshot(contrat)==avant

def test_r2_signature_avant_entree_apercu_et_post(contrat,app_test):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE contrats_revision_irl SET date_contrat_regime='2024-08-20' WHERE id_locataire='LA'")
    p=calc(contrat)
    assert p['empreinte'] in app_test.get('/revision').get_data(as_text=True)
    response=app_test.post('/revision/LA/appliquer',data={'irl_empreinte':p['empreinte']})
    assert 'id_revision=' in response.location
    with sqlite3.connect(contrat) as c:
        assert c.execute("SELECT loyer_hc_indexe FROM locataires WHERE id_locataire='LA'").fetchone()[0]==104000

def test_r3_demande_tardive_ne_decale_pas_calendrier(contrat,app_test):
    from db.loyers import get_revision_locataires, get_alertes_irl
    p=calc(contrat)
    app_test.post('/revision/LA/appliquer',data={'irl_empreinte':p['empreinte']})
    r=next(x for x in get_revision_locataires() if x['id_locataire']=='LA')
    assert r['prochaine_revision']=='2027-09-01'
    assert r['jours_avant_revision']==(date(2027,9,1)-date(2026,9,27)).days
    assert r['derniere_echeance_due']=='2026-09-01'
    assert r['nouveau_loyer'] is None
    alerte=next(x for x in get_alertes_irl(jours_horizon=365) if x['id_locataire']=='LA')
    assert '2027-09-01' in alerte['action_recommandee']
    assert '2027-09-15' not in alerte['action_recommandee']

def test_r3_echeance_distincte_anniversaire_entree(contrat):
    from db.loyers import get_revision_locataires
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE contrats_revision_irl SET premiere_echeance='2025-08-01' WHERE id_locataire='LA'")
    r=next(x for x in get_revision_locataires() if x['id_locataire']=='LA')
    assert r['prochaine_revision']=='2027-08-01'
    assert r['derniere_echeance_due']=='2026-08-01'

def test_r3_calendrier_inconnu_sans_repli_sur_entree(contrat):
    from db.loyers import get_revision_locataires
    with sqlite3.connect(contrat) as c:
        c.execute("DELETE FROM contrats_revision_irl WHERE id_locataire='LA'")
    r=next(x for x in get_revision_locataires() if x['id_locataire']=='LA')
    assert r['prochaine_revision'] is None and r['jours_avant_revision'] is None

def test_r4_nouvelle_saisie_manuelle_et_reimpression(contrat,app_test,monkeypatch):
    response=app_test.post('/revision/manuelle',data={'id_locataire':'LA','nouveau_loyer':'1001.00',
        'date_revision':'2026-09-20','soumission_revision':'e'*32})
    assert response.status_code==302 and 'id_revision=' in response.location
    html=app_test.get(response.location).get_data(as_text=True)
    assert 'saisie manuellement' in html and '20/09/2026' in html
    assert 'ancien historique' not in html and "publié par l'INSEE" not in html
    assert 'Indice (MANUEL)' not in html and 'Conformément à' not in html
    with sqlite3.connect(contrat) as c:
        id_revision=c.execute("SELECT id_revision FROM historique_revisions WHERE id_locataire='LA'").fetchone()[0]
        assert c.execute('SELECT COUNT(*) FROM preuves_revision_irl').fetchone()[0]==0
    response2=app_test.post('/revision/manuelle',data={'id_locataire':'LA','nouveau_loyer':'1002.00',
        'date_revision':'2026-09-21','soumission_revision':'f'*32})
    assert response2.status_code==302
    old=app_test.get(f'/revision/LA/lettre?id_revision={id_revision}').get_data(as_text=True)
    assert '20/09/2026' in old and '21/09/2026' not in old
    from routes.locatif import revisions
    import pdf_service
    capture={}
    monkeypatch.setattr(pdf_service,'get_pdf_engine',lambda:'fixture')
    def rendu(t,d,n):
        capture.update(d)
        return 'PDF fictif'
    monkeypatch.setattr(revisions,'generer_pdf_depuis_template',rendu)
    assert app_test.get(f'/revision/LA/pdf?id_revision={id_revision}').status_code==200
    assert capture['revision_manuelle'] is True
    assert capture['date_effet_label']=='20/09/2026' and capture['nouveau_loyer']==100100

def test_r3_pas_echeance_avant_premiere_date():
    from db.revision_irl import calendrier_contractuel
    _, due, prochaine = calendrier_contractuel(date(2027,9,1),date(2026,2,1))
    assert due is None and prochaine==date(2027,9,1)

@pytest.mark.parametrize('territoire', ['continental','corse','article73'])
@pytest.mark.parametrize('classe', ['F','G'])
@pytest.mark.parametrize('valeur', ['96','100','104'])
def test_r2_gel_fg_interdit_tous_signes(contrat,app_test,territoire,classe,valeur):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE biens SET dpe_classe=? WHERE id_bien='BA'",(classe,))
        c.execute("UPDATE contrats_revision_irl SET territoire=? WHERE id_locataire='LA'",(territoire,))
        c.execute("UPDATE series_irl_verifiees SET valeur='100' WHERE territoire=? AND trimestre='T2' AND annee=2025",(territoire,))
        c.execute("INSERT OR REPLACE INTO series_irl_verifiees VALUES (?,'T2',2026,?,'2026-07-15','https://www.insee.fr/fixture',1)",(territoire,valeur))
    avant=snapshot(contrat)
    with pytest.raises(ValueError,match='Indexation automatique refusée'):
        calc(contrat)
    response=app_test.post('/revision/LA/appliquer',data={'irl_empreinte':'avant-changement'})
    assert response.status_code==302
    response=app_test.post('/revision/appliquer-tous',data={'ids':['LA'],'irl_empreinte_LA':'avant-changement'})
    assert 'Indexation automatique refusée' in response.get_data(as_text=True)
    assert snapshot(contrat)==avant

@pytest.mark.parametrize('classe', ['F','G'])
def test_r2_baisse_ancien_contrat_hors_champ(contrat,classe):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE biens SET dpe_classe=? WHERE id_bien='BA'",(classe,))
        c.execute("UPDATE locataires SET date_entree_bail='2021-09-01',date_dernier_renouvellement='' WHERE id_locataire='LA'")
        c.execute("UPDATE contrats_revision_irl SET premiere_echeance='2022-09-01',premiere_annee_indice=2022,date_contrat_regime='2021-08-20' WHERE id_locataire='LA'")
        c.execute("UPDATE series_irl_verifiees SET valeur='96' WHERE territoire='continental' AND annee=2026")
    assert calc(contrat)['nouveau_loyer']==96000

def test_r2_baisse_dpe_d_appliquee(contrat,app_test):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE series_irl_verifiees SET valeur='96' WHERE annee=2026")
    p=calc(contrat)
    response=app_test.post('/revision/LA/appliquer',data={'irl_empreinte':p['empreinte']})
    assert 'id_revision=' in response.location
    with sqlite3.connect(contrat) as c:
        assert c.execute("SELECT loyer_hc_indexe FROM locataires WHERE id_locataire='LA'").fetchone()[0]==96000

def test_r2_dpe_inconnu_ne_qualifie_pas_une_baisse(contrat):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE biens SET dpe_classe='' WHERE id_bien='BA'")
        c.execute("UPDATE series_irl_verifiees SET valeur='96' WHERE annee=2026")
    with pytest.raises(ValueError,match='DPE inconnue'):
        calc(contrat)

def test_r2_notification_dans_delai_saisie_tardive(contrat,app_test):
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE contrats_revision_irl SET date_demande='2025-09-15',source_notification='Courrier 15/09/2025, preuve fictive NF-25' WHERE id_locataire='LA'")
    avant=snapshot(contrat)
    with pytest.raises(ValueError,match='Saisie historique à vérifier') as erreur:
        calc(contrat)
    assert 'échéance forclose' not in str(erreur.value)
    assert 'montants déjà appliqués' in str(erreur.value)
    response=app_test.post('/revision/LA/appliquer',data={'irl_empreinte':'ancienne'},follow_redirects=True)
    assert 'Saisie historique à vérifier' in response.get_data(as_text=True)
    response=app_test.post('/revision/appliquer-tous',data={'ids':['LA'],'irl_empreinte_LA':'ancienne'})
    assert 'Saisie historique à vérifier' in response.get_data(as_text=True)
    assert snapshot(contrat)==avant
    with sqlite3.connect(contrat) as c:
        assert c.execute("SELECT date_demande,source_notification FROM contrats_revision_irl WHERE id_locataire='LA'").fetchone()==('2025-09-15','Courrier 15/09/2025, preuve fictive NF-25')

@pytest.mark.parametrize('champ,valeur', [('date_demande',''),('source_notification',''),('source_notification',None),('source_notification','  ')])
def test_r2_notification_inconnue_refusee(contrat,app_test,champ,valeur):
    with sqlite3.connect(contrat) as c:
        c.execute('UPDATE contrats_revision_irl SET '+champ+"=? WHERE id_locataire='LA'",(valeur,))
    avant=snapshot(contrat)
    with pytest.raises(ValueError):
        calc(contrat)
    assert app_test.post('/revision/LA/appliquer',data={'irl_empreinte':'inconnue'}).status_code==302
    assert snapshot(contrat)==avant

def test_r2_source_notification_formulaire_et_preuve_figee(contrat,app_test):
    donnees=dict(clause='1',territoire='continental',trimestre='T2',premiere_echeance='2025-09-01',
        premiere_annee_indice='2025',date_contrat_regime='2024-09-01',date_demande='2026-09-15',
        source_contrat='Bail fictif, clause 5',source_notification='Lettre et preuve fictives N-2026')
    assert app_test.post('/revision/LA/references',data=donnees).status_code==302
    p=calc(contrat)
    assert p['source_notification']=='Lettre et preuve fictives N-2026'
    assert app_test.post('/revision/LA/appliquer',data={'irl_empreinte':p['empreinte']}).status_code==302
    with sqlite3.connect(contrat) as c:
        preuve=json.loads(c.execute('SELECT contenu FROM preuves_revision_irl').fetchone()[0])
        assert preuve['date_demande']=='2026-09-15' and preuve['source_notification']=='Lettre et preuve fictives N-2026'
        c.execute("UPDATE contrats_revision_irl SET source_notification='Autre événement',date_demande='2026-09-16' WHERE id_locataire='LA'")
        assert json.loads(c.execute('SELECT contenu FROM preuves_revision_irl').fetchone()[0])==preuve

def test_r2_migration_source_notification_sans_invention():
    from db.revision_irl import migrer_notification_irl
    with sqlite3.connect(':memory:') as c:
        c.execute('CREATE TABLE contrats_revision_irl(id_locataire TEXT PRIMARY KEY,date_demande TEXT,source_contrat TEXT)')
        c.execute("INSERT INTO contrats_revision_irl VALUES ('OLD','2025-09-18','Bail existant')")
        migrer_notification_irl(c)
        migrer_notification_irl(c)
        assert c.execute('SELECT * FROM contrats_revision_irl').fetchone()==('OLD','2025-09-18','Bail existant','')
        c.execute("UPDATE contrats_revision_irl SET source_notification='Justificatif contrôlé'")
        migrer_notification_irl(c)
        assert c.execute('SELECT source_notification FROM contrats_revision_irl').fetchone()[0]=='Justificatif contrôlé'

@pytest.mark.parametrize('suffixe,notification', [
    ('courte','NF-2026-015 - courrier recommande du 15/09/2026'),
    ('interne',r'C:\Dossiers_prives\preuve_notification.pdf - NOTE_INTERNE_NON_IMPRIMABLE'),
    ('longue','NF-2026-015 - courrier recommande du 15/09/2026 avec preuve de depot et copie de la demande archivees dans le dossier locatif. Reference complementaire : notification annuelle relative au deuxieme trimestre contractuel, remise et montant controles avant enregistrement.')])
def test_r3_pdf_reel_legal_provenance_pagination(contrat,app_test,suffixe,notification):
    from pathlib import Path
    from io import BytesIO
    from pypdf import PdfReader
    import pypdfium2 as pdfium
    import pdf_service
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE contrats_revision_irl SET source_notification=? WHERE id_locataire='LA'",(notification,))
        c.execute("UPDATE societes SET nom_societe='SCI Exemple fictif',representant_legal='Camille Exemple',adresse_siege='14 rue des Lilas, 99100 Villefictive' WHERE id_societe='A'")
        c.execute("UPDATE biens SET adresse_complete='12 avenue des Jardins, appartement 3, 99100 Villefictive' WHERE id_bien='BA'")
        if suffixe=='longue':
            c.execute("UPDATE locataires SET identite_complete='Camille Dominique Alexandre Exemple et Marie Louise Catherine Exemple' WHERE id_locataire='LA'")
            c.execute("UPDATE biens SET adresse_complete='Residence fictive des Jardins de la Mediterranee, batiment A, appartement 303, 12 avenue des Jardins, 99100 Villefictive' WHERE id_bien='BA'")
    p=calc(contrat)
    applied=app_test.post('/revision/LA/appliquer',data={'irl_empreinte':p['empreinte']})
    assert 'id_revision=' in applied.location
    with sqlite3.connect(contrat) as c:
        identifiant=c.execute("SELECT id_revision FROM historique_revisions WHERE id_locataire='LA'").fetchone()[0]
        c.execute("UPDATE contrats_revision_irl SET source_notification='NE-PAS-UTILISER-NOUVELLE-SOURCE' WHERE id_locataire='LA'")
    html=app_test.get(applied.location).get_data(as_text=True)
    assert notification in html and '17-1 c)' not in html
    assert 'Date de demande enregistrée : 15/09/2026' in html
    assert 'Traçabilité interne de cette révision (non imprimée)' in html
    response=app_test.get(f'/revision/LA/pdf?id_revision={identifiant}')
    assert response.status_code==200 and response.mimetype=='application/pdf'
    contenu=response.get_data()
    assert contenu.startswith(b'%PDF-')
    reader=PdfReader(BytesIO(contenu))
    texte='\n'.join(page.extract_text() for page in reader.pages)
    normalise=' '.join(texte.split())
    assert '17-1 c)' not in normalise and '17-1, I' in normalise
    assert '15/09/2026' in texte and '001515333' in texte
    assert notification not in normalise
    assert 'NOTE_INTERNE_NON_IMPRIMABLE' not in texte and 'Dossiers_prives' not in texte
    assert 'NE-PAS-UTILISER-NOUVELLE-SOURCE' not in texte
    assert len(reader.pages)==1
    dossier=Path(contrat).parents[3]/'pdf_r3'
    dossier.mkdir(exist_ok=True)
    fichier=dossier/f'r3_auto_{suffixe}.pdf'
    fichier.write_bytes(contenu)
    assert fichier.is_file() and fichier.stat().st_size==len(contenu)
    (dossier/f'r3_auto_{suffixe}.txt').write_text(texte,encoding='utf-8')
    document=pdfium.PdfDocument(contenu)
    for i in range(len(document)):
        page=document[i]
        page.render(scale=1.5).to_pil().save(dossier/f'r3_auto_{suffixe}_{i+1}.png')
        page.close()
    document.close()
    (dossier/f'r3_auto_{suffixe}_evidence.json').write_text(json.dumps(dict(engine=pdf_service.get_pdf_engine(),pages=len(reader.pages),bytes=len(contenu),notification=notification),ensure_ascii=False),encoding='utf-8')

def test_r3_pdf_reel_manuel_reste_distinct(contrat,app_test):
    from pathlib import Path
    from io import BytesIO
    from pypdf import PdfReader
    import pypdfium2 as pdfium
    response=app_test.post('/revision/manuelle',data={'id_locataire':'LA','nouveau_loyer':'1001.00',
        'date_revision':'2026-09-20','soumission_revision':'a'*32})
    assert response.status_code==302
    with sqlite3.connect(contrat) as c:
        identifiant=c.execute("SELECT id_revision FROM historique_revisions WHERE id_locataire='LA'").fetchone()[0]
    response=app_test.get(f'/revision/LA/pdf?id_revision={identifiant}')
    assert response.status_code==200 and response.mimetype=='application/pdf'
    contenu=response.get_data()
    reader=PdfReader(BytesIO(contenu))
    texte='\n'.join(p.extract_text() for p in reader.pages)
    assert '20/09/2026' in texte and 'saisie manuellement' in texte

    import re
    sans_code = re.sub(r'(?<![0-9A-F])[0-9A-F]{4}(?:-[0-9A-F]{4}){3}(?![0-9A-F])', '', texte)
    assert 'INSEE' not in sans_code and '17-1' not in sans_code
    assert len(reader.pages)==1
    dossier=Path(contrat).parents[3]/'pdf_r3'
    dossier.mkdir(exist_ok=True)
    (dossier/'r3_manuel.pdf').write_bytes(contenu)
    (dossier/'r3_manuel.txt').write_text(texte,encoding='utf-8')
    document=pdfium.PdfDocument(contenu)
    document[0].render(scale=1.5).to_pil().save(dossier/'r3_manuel_1.png')
    document.close()
