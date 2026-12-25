"""Documentation retirée de la version publique."""
from html.parser import HTMLParser
from urllib.parse import urlsplit, parse_qs, unquote, urlencode
import json
import re
import sqlite3
import shutil
import subprocess

import pytest

from tests import aides_html
from tests.test_arborescence_actions_lot_a import _fichiers_isoles
from tests.test_mode_suivi_ui_surfaces import _seed_modes

class Formulaires(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.forms, self.stack, self.liens = [], [], []
        self.imbrications = []
        self.boutons = []
        self.select = self.texte = self.option = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'a' and a.get('href'):
            self.liens.append(a)
        if tag == 'form':
            if self.stack:
                self.imbrications.append(a)
            f = {'attrs':a, 'data':{}, 'champs':{}}
            self.forms.append(f)
            self.stack.append(f)
        if tag == 'button':
            self.boutons.append((a, self.stack[-1] if self.stack else None))
        if not self.stack:
            return
        f = self.stack[-1]
        nom = a.get('name')
        if nom and tag in ('input','textarea','select'):
            f['champs'][nom] = a
        if tag == 'input' and nom and a.get('type') not in ('file','submit','button'):
            if a.get('type') not in ('checkbox','radio') or 'checked' in a:
                f['data'][nom] = a.get('value','on' if a.get('type') in ('checkbox','radio') else '')
        elif tag == 'select':
            self.select = nom
        elif tag == 'option' and self.select:
            self.option = {'attrs': a, 'texte': ''}
        elif tag == 'textarea' and nom:
            self.texte = nom
            f['data'][nom] = ''

    def handle_data(self, data):
        if self.option is not None:
            self.option['texte'] += data
        if self.stack and self.texte:
            self.stack[-1]['data'][self.texte] += data

    def handle_endtag(self, tag):
        if tag == 'option' and self.option is not None and self.stack and self.select:
            a = self.option['attrs']
            if self.select not in self.stack[-1]['data'] or 'selected' in a:
                self.stack[-1]['data'][self.select] = a.get('value', self.option['texte'].strip())
            self.option = None
        if tag == 'form' and self.stack:
            self.stack.pop()
        elif tag == 'textarea':
            self.texte = None
        elif tag == 'select':
            self.select = None

def form(html, champ):
    return next(f for f in Formulaires(html).forms if champ in f['champs'])

def messages(response):
    blocs = re.findall(r'<div[^>]*class="alert[^>]*>(.*?)</div>', response.get_data(as_text=True), re.S)
    return [' '.join(re.sub('<[^>]+>', '', b).split()) for b in blocs]

def etat(vue='intermediaire', alt=3, type_noeud='bien', identifiant='ui_bien_complete', societe='ui_soc_complete'):
    return {'v':1,'vue':vue,'alt':alt,'societe':societe,'noeud':{'type':type_noeud,'id':identifiant}}

def contexte(source=None):
    return {'origine':'carte', 'carte_etat':json.dumps(source or etat())}

def etat_url(url):
    return json.loads(unquote(urlsplit(url).fragment.removeprefix('carte=')))

def retour_liste(url, chemin):
    """Documentation retirée de la version publique."""
    morceaux = urlsplit(url)
    assert morceaux.path == chemin
    requete = parse_qs(morceaux.query)
    assert requete['origine'] == ['carte']
    return json.loads(requete['carte_etat'][0])

@pytest.fixture
def refs(db_test):
    refs = _seed_modes(db_test)
    with sqlite3.connect(db_test) as conn:

        conn.execute("UPDATE locataires SET nb_mois_dg=1,depot_garantie=70000,date_expiration_bail='2032-01-01' WHERE id_locataire='ui_loc_complete'")
        conn.execute("INSERT INTO societes(id_societe,nom_societe,mode_suivi_defaut) VALUES ('AAA-G','AAA premier témoin','suivi_complet')")
        for identifiant, mois, report, appele, encaisse, solde in [
            ('G-CUMUL','2026-07',10000,90000,30000,60000),
            ('G-ADDITION','2026-08',0,80000,30000,50000),
        ]:
            conn.execute("""INSERT INTO flux_financiers(id_transaction,id_locataire,mois_facturation,
                loyer_hc_appele,charges_appelees,report_mois_precedent,total_appele,total_encaisse_reel,
                solde_comptable,statut_paiement,type_document,archive,rapproche)
                VALUES (?,'ui_loc_complete',?,70000,10000,?,?,?,?,'Partiel','Reçu partiel',0,0)""",
                (identifiant,mois,report,appele,encaisse,solde))
        conn.execute("""INSERT INTO depenses(id_depense,id_societe,id_bien,date_depense,montant,categorie,libelle,recuperable,archive)
            VALUES ('G-DEP','ui_soc_complete','ui_bien_complete','2026-06-15',12345,'Entretien','Facture G',1,0)""")
        conn.execute("""INSERT INTO regularisations_charges(id_reg,id_locataire,annee,charges_appelees,charges_reelles,ecart,notes,charges_appelees_modifiee_manuellement)
            VALUES ('REG-2026-ui_loc_complete','ui_loc_complete',2026,10000,8000,-2000,'Note G initiale',1)""")
    return refs

@pytest.mark.parametrize('url,champ,valeur,table,cle,id_objet,source', [
    ('/societes/ui_soc_limite/modifier','objet_social','Objet social G conservé','societes','id_societe','ui_soc_limite',etat('detenteur',2,'societe','ui_soc_limite','ui_soc_limite')),
    ('/biens/ui_bien_complete/modifier','adresse_numero_rue','20 rue G','biens','id_bien','ui_bien_complete',etat()),
    ('/locataires/ui_loc_complete/modifier','notes','Note locataire G','locataires','id_locataire','ui_loc_complete',etat('detenteur')),
], ids=['societe_non_premiere','bien_intermediaire','locataire_depuis_bien_a3'])
def test_trois_fiches_modifier_et_annuler_gardent_source(app_test, db_test, refs, url, champ, valeur, table, cle, id_objet, source):
    page = app_test.get(url, query_string=contexte(source))
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    formulaire = form(html, champ)
    assert json.loads(formulaire['data']['carte_etat']) == source
    annuler = next(a['href'] for a in Formulaires(html).liens if a.get('data-testid')=='retour-carte')
    assert etat_url(annuler) == source
    data = {**formulaire['data'], champ:valeur}
    response = app_test.post(url, data=data)
    assert response.status_code == 302, {'messages': messages(response), 'loyer': data.get('loyer_hc_bail'), 'dg': data.get('depot_garantie')}
    assert etat_url(response.location) == source
    with sqlite3.connect(db_test) as conn:
        assert conn.execute('SELECT COUNT(*) FROM '+table+' WHERE '+cle+'=?',(id_objet,)).fetchone()[0] == 1
        assert conn.execute('SELECT '+champ+' FROM '+table+' WHERE '+cle+'=?',(id_objet,)).fetchone()[0] == valeur

def relais_modifier(client, liste, chemin, source=None):
    page = client.get(liste, query_string=contexte(source))
    assert page.status_code == 200
    cible = next(a['href'] for a in Formulaires(page.get_data(as_text=True)).liens if urlsplit(a['href']).path == chemin)
    assert parse_qs(urlsplit(cible).query)['origine'] == ['carte']
    assert json.loads(parse_qs(urlsplit(cible).query)['carte_etat'][0]) == (source or etat())
    return cible, client.get(cible)

def test_flux_modifier_cumul_report_et_refus_sans_double_compter(app_test, db_test, refs):
    url, page = relais_modifier(app_test, '/flux', '/flux/G-CUMUL/modifier')
    formulaire = form(page.get_data(as_text=True),'loyer_hc_appele')

    assert formulaire['data']['total_appele_display'] == '800.00'
    data = {**formulaire['data'],'total_encaisse_reel':'500.00','notes_paiement':'Cumul G'}
    refus = app_test.post(url, data={**data,'mois_facturation':''})
    assert refus.status_code == 200
    reaffiche = form(refus.get_data(as_text=True),'loyer_hc_appele')['data']
    assert reaffiche['total_encaisse_reel']=='500.00' and reaffiche['notes_paiement']=='Cumul G'
    assert reaffiche['mois_facturation']==''
    for _ in range(2):
        succes = app_test.post(url,data=data)
        assert succes.status_code == 302 and retour_liste(succes.location, '/flux')==etat()
    with sqlite3.connect(db_test) as conn:

        assert conn.execute("SELECT report_mois_precedent,total_appele,total_encaisse_reel,solde_comptable FROM flux_financiers WHERE id_transaction='G-CUMUL'").fetchone() == (80000,160000,50000,110000)

def test_paiement_additionnel_garde_saisie_et_compte_seulement_l_ajout(app_test, db_test, refs):
    url, page = relais_modifier(app_test, '/flux', '/flux/G-ADDITION/paiement')
    formulaire = form(page.get_data(as_text=True),'montant')
    data = {**formulaire['data'],'montant':'200.00','date_paiement':'2026-08-15','reference_paiement':'G-VIREMENT','notes':'Addition G'}
    refus = app_test.post(url, data={**data,'date_paiement':''})
    assert refus.status_code == 200
    reaffiche = form(refus.get_data(as_text=True),'montant')['data']
    assert reaffiche['montant']=='200.00' and reaffiche['date_paiement']==''
    assert reaffiche['reference_paiement']=='G-VIREMENT' and reaffiche['notes']=='Addition G'
    succes = app_test.post(url,data=data)
    assert succes.status_code == 302 and retour_liste(succes.location, '/flux')==etat()
    with sqlite3.connect(db_test) as conn:

        assert conn.execute("SELECT total_appele,total_encaisse_reel,solde_comptable FROM flux_financiers WHERE id_transaction='G-ADDITION'").fetchone() == (210000,50000,160000)

def test_depense_modifier_relais_refus_et_retour(app_test, db_test, refs):
    url, page = relais_modifier(app_test,'/depenses','/depenses/G-DEP/modifier')
    data = {**form(page.get_data(as_text=True),'montant')['data'],'montant':'150.25','libelle':'Facture G modifiée'}
    refus = app_test.post(url,data={**data,'date_depense':'2025-12-01'})
    assert refus.status_code==200
    reaffiche=form(refus.get_data(as_text=True),'montant')['data']
    assert reaffiche['montant']=='150.25' and reaffiche['libelle']=='Facture G modifiée'
    assert reaffiche['date_depense']=='2025-12-01'
    succes=app_test.post(url,data=data)
    assert succes.status_code==302 and retour_liste(succes.location, '/depenses')==etat()
    with sqlite3.connect(db_test) as conn:
        assert conn.execute("SELECT montant,libelle FROM depenses WHERE id_depense='G-DEP'").fetchone()==(15025,'Facture G modifiée')

def test_regularisation_reouvrir_confirmer_et_revenir_sans_nouveau_dossier(app_test, db_test, refs):
    url,page=relais_modifier(app_test,'/regularisation','/regularisation/ajouter')

    liens=Formulaires(app_test.get('/regularisation',query_string={**contexte(),'annee':'2026'}).get_data(as_text=True)).liens
    url=next(a['href'] for a in liens if urlsplit(a['href']).path=='/regularisation/ajouter' and parse_qs(urlsplit(a['href']).query).get('locataire')==['ui_loc_complete'])
    page=app_test.get(url)
    formulaire=form(page.get_data(as_text=True),'charges_reelles')
    assert formulaire['data']['charges_reelles'] in ('80.0','80.00','80')
    data={**formulaire['data'],'notes':'Note régularisation G modifiée'}
    confirmation=app_test.post(url,data=data)
    assert confirmation.status_code==200, messages(confirmation)
    formulaire=form(confirmation.get_data(as_text=True),'charges_reelles')
    assert 'confirmer_ecrasement' in formulaire['champs'], messages(confirmation)
    assert formulaire['data']['notes']=='Note régularisation G modifiée'
    assert json.loads(formulaire['data']['carte_etat'])==etat()
    data={**formulaire['data'],'confirmer_ecrasement':'1'}
    succes=app_test.post(url,data=data)
    assert succes.status_code==302, messages(succes)
    assert etat_url(succes.location)==etat()
    with sqlite3.connect(db_test) as conn:
        assert conn.execute("SELECT charges_appelees,charges_reelles,notes FROM regularisations_charges WHERE id_reg='REG-2026-ui_loc_complete'").fetchone()==(10000,8000,'Note régularisation G modifiée')

@pytest.mark.parametrize('url,champ,erreur,champ_note,note', [
    ('/biens/ui_bien_complete/modifier','mode_suivi_override','mode-inconnu','adresse_numero_rue','Adresse conservée G'),
    ('/locataires/ui_loc_complete/modifier','email_contact','email-invalide','notes','Note conservée G'),
], ids=['bien_refus_mode','locataire_refus_email'])
def test_refus_fiche_conserve_saisie_et_annulation_source_a3(app_test, db_test, refs, url, champ, erreur, champ_note, note):
    source=etat('detenteur')
    page=app_test.get(url,query_string=contexte(source))
    data={**form(page.get_data(as_text=True),champ_note)['data'],champ:erreur,champ_note:note}
    response=app_test.post(url,data=data)
    assert response.status_code==200
    html=response.get_data(as_text=True)
    reaffiche=form(html,champ_note)['data']
    assert reaffiche[champ_note]==note
    assert json.loads(reaffiche['carte_etat'])==source
    annuler=next(a['href'] for a in Formulaires(html).liens if a.get('data-testid')=='retour-carte')
    assert etat_url(annuler)==source

@pytest.mark.parametrize('url,champ,destination', [
    ('/societes/ui_soc_complete/modifier','objet_social','/societes'),
    ('/biens/ui_bien_complete/modifier','adresse_numero_rue','/biens'),
    ('/locataires/ui_loc_complete/modifier','notes','/locataires'),
    ('/flux/G-CUMUL/modifier','notes_paiement','/flux'),
    ('/depenses/G-DEP/modifier','libelle','/depenses'),
], ids=['classique_societe','classique_bien','classique_locataire','classique_flux','classique_depense'])
def test_modification_classique_garde_destination_historique(app_test, refs, url, champ, destination):
    page=app_test.get(url)
    formulaire=form(page.get_data(as_text=True),champ)
    assert 'origine' not in formulaire['data']
    response=app_test.post(url,data={**formulaire['data'],champ:'Modification classique G'})
    assert response.status_code==302,messages(response)
    assert response.location==destination

def test_changement_mode_et_confirmation_retour_conservent_la_carte(app_test, db_test, refs):
    source=etat('societe',2,'societe','ui_soc_complete')
    url='/societes/ui_soc_complete/modifier'
    page=app_test.get(url,query_string=contexte(source))
    data={**form(page.get_data(as_text=True),'objet_social')['data'],'mode_suivi_defaut':'suivi_locatif_limite'}
    response=app_test.post(url,data=data)
    assert response.status_code==302 and etat_url(response.location)==source
    page=app_test.get(response.location)
    confirmation=form(page.get_data(as_text=True),'confirmation_retour_mode_suivi')
    assert confirmation['data']['confirmation_retour_mode_suivi']=='1'
    assert etat_url(confirmation['data']['next'])==source
    retour=app_test.post(confirmation['attrs']['action'],data=confirmation['data'])
    assert retour.status_code==302 and etat_url(retour.location)==source
    with sqlite3.connect(db_test) as conn:
        assert conn.execute("SELECT mode_suivi_defaut FROM societes WHERE id_societe='ui_soc_complete'").fetchone()[0]=='suivi_complet'

def test_modification_carte_csrf_et_retour_hostile(app_test, db_test, refs, monkeypatch):
    url='/societes/ui_soc_complete/modifier'
    page=app_test.get(url,query_string={'origine':'carte','carte_etat':'https://exemple.test/interdit'})
    formulaire=form(page.get_data(as_text=True),'objet_social')
    assert 'carte_etat' not in formulaire['data']
    monkeypatch.setitem(app_test.application.config,'WTF_CSRF_ENABLED',True)
    data={**formulaire['data'],'objet_social':'Ne doit pas être écrit'}
    data.pop('csrf_token',None)
    assert app_test.post(url,data=data).status_code==400
    with sqlite3.connect(db_test) as conn:
        assert conn.execute("SELECT objet_social FROM societes WHERE id_societe='ui_soc_complete'").fetchone()[0]!='Ne doit pas être écrit'

@pytest.mark.parametrize('dependance', ['actifs', 'historique'])
def test_transfert_bien_refuse_conserve_autres_champs(app_test, db_test, refs, dependance):
    if dependance == 'historique':
        with sqlite3.connect(db_test) as conn:
            conn.execute("UPDATE locataires SET statut_locataire='Sorti' WHERE id_bien_affecte='ui_bien_complete'")
    url='/biens/ui_bien_complete/modifier'
    page=app_test.get(url,query_string=contexte())
    data={**form(page.get_data(as_text=True),'adresse_numero_rue')['data'],
          'id_societe':'AAA-G','adresse_numero_rue':'30 rue G refus','justif_complement':'Transfert refusé G'}
    refus=app_test.post(url,data=data)
    assert refus.status_code==200
    assert any('Impossible de changer la société' in m for m in messages(refus)),messages(refus)
    reaffiche=form(refus.get_data(as_text=True),'adresse_numero_rue')['data']
    assert reaffiche['adresse_numero_rue']=='30 rue G refus'
    assert reaffiche['id_societe']=='AAA-G' and reaffiche['justif_complement']=='Transfert refusé G'
    with sqlite3.connect(db_test) as conn:
        assert conn.execute("SELECT id_societe FROM biens WHERE id_bien='ui_bien_complete'").fetchone()[0]=='ui_soc_complete'

def test_flux_formulaires_auxiliaires_hors_formulaire_modifier(app_test, db_test, refs):
    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT INTO documents_flux(id_transaction,nom_fichier,chemin_fichier) VALUES ('G-CUMUL','Justificatif fictif G.pdf','metadata-only.pdf')")
        conn.execute("UPDATE flux_financiers SET rapproche=1 WHERE id_transaction='G-CUMUL'")
    page=app_test.get('/flux/G-CUMUL/modifier',query_string=contexte())
    html=page.get_data(as_text=True)
    parsed=Formulaires(html)
    assert parsed.imbrications==[]
    principal=next(f for f in parsed.forms if 'loyer_hc_appele' in f['champs'])
    assert principal['data']['carte_etat']
    auxiliaries=[f for f in parsed.forms if f['attrs'].get('action','').endswith(('/supprimer','/derapprocher'))]
    assert len(auxiliaries)==2
    for f in auxiliaries:
        assert f is not principal and 'csrf_token' in f['data']
        assert f['attrs']['onsubmit'].startswith('return confirm(')
        assert any(a.get('form')==f['attrs']['id'] for a,owner in parsed.boutons)
    assert any(a.get('type')=='submit' and not a.get('form') and owner is principal for a,owner in parsed.boutons)

    for f in auxiliaries:
        reponse=app_test.post(f['attrs']['action'],data=f['data'])
        assert reponse.status_code==302
        assert urlsplit(reponse.location).path=='/flux/G-CUMUL/modifier'
        assert json.loads(parse_qs(urlsplit(reponse.location).query)['carte_etat'][0])==etat()
    with sqlite3.connect(db_test) as conn:
        assert conn.execute("SELECT archive FROM documents_flux WHERE id_transaction='G-CUMUL'").fetchone()[0]==1
        assert conn.execute("SELECT rapproche,total_appele,total_encaisse_reel,report_mois_precedent FROM flux_financiers WHERE id_transaction='G-CUMUL'").fetchone()==(0,160000,30000,80000)

@pytest.mark.parametrize('apres_refus', [False, True], ids=['get_initial','corriger_apres_refus'])
def test_flux_total_reagit_au_mois_et_locataire_script_rendu(app_test, refs, apres_refus):
    url='/flux/G-CUMUL/modifier'
    page=app_test.get(url,query_string=contexte())
    if apres_refus:
        data=form(page.get_data(as_text=True),'loyer_hc_appele')['data']
        page=app_test.post(url,data={**data,'mois_facturation':''})
        assert page.status_code==200
    html=page.get_data(as_text=True)
    donnees=form(html,'loyer_hc_appele')
    valeurs={a['id']:donnees['data'].get(n,'') for n,a in donnees['champs'].items() if a.get('id')}
    script=next(s for _attributs,s in aides_html.scripts(html) if 'function calcTotal()' in s)
    node=shutil.which('node')
    assert node,'Node requis pour exécuter le script réellement rendu'
    harness=r'''
const fs=require('fs'),vm=require('vm'),p=JSON.parse(fs.readFileSync(0,'utf8'));
const elements={};for(const [id,value] of Object.entries(p.valeurs)){
 elements[id]={value,listeners:{},addEventListener(type,fn){this.listeners[type]=fn;},
 dispatch(type){if(this.listeners[type])this.listeners[type]();}};
}
const context={document:{getElementById:id=>elements[id]}};vm.createContext(context);vm.runInContext(p.script,context);
const result=[];function changer(id,value){elements[id].value=value;elements[id].dispatch('change');result.push(elements.total_display.value);}
changer('mois_facturation','2026-07');changer('mois_facturation','2026-06');changer('mois_facturation','2026-07');
changer('id_locataire','ui_loc_limite');changer('id_locataire','ui_loc_complete');
process.stdout.write(JSON.stringify(result));
'''
    result=subprocess.run([node,'-e',harness],input=json.dumps({'script':script,'valeurs':valeurs}),capture_output=True,encoding='utf-8',check=True)

    assert json.loads(result.stdout)==['800.00']*5
    assert 'report' not in script.lower()

def test_regularisation_existante_autre_societe_garde_eligibilite_classique(app_test, db_test, refs):
    with app_test.session_transaction() as session:
        session['id_societe']='AAA-G'
    url='/regularisation/ajouter?locataire=ui_loc_complete&annee=2026'
    classique=app_test.get(url)
    original=form(classique.get_data(as_text=True),'charges_reelles')['data']
    assert original['id_locataire']=='ui_loc_complete'

    confirme=app_test.post(url,data={**original,'notes':'Témoin autre société'})
    assert 'confirmer_ecrasement' in form(confirme.get_data(as_text=True),'charges_reelles')['champs']
    page=app_test.get(url+'&'+urlencode(contexte()))
    carte=form(page.get_data(as_text=True),'charges_reelles')['data']
    assert carte['id_locataire']==original['id_locataire']
    assert carte['charges_reelles']==original['charges_reelles']
    confirme=app_test.post(url,data={**carte,'notes':'Témoin autre société G'})
    confirme_form=form(confirme.get_data(as_text=True),'charges_reelles')
    assert 'confirmer_ecrasement' in confirme_form['champs'],messages(confirme)
    succes=app_test.post(url,data={**confirme_form['data'],'confirmer_ecrasement':'1'})
    assert succes.status_code==302 and etat_url(succes.location)==etat()
    with sqlite3.connect(db_test) as conn:
        assert conn.execute("SELECT charges_appelees,charges_reelles,notes FROM regularisations_charges WHERE id_reg='REG-2026-ui_loc_complete'").fetchone()==(10000,8000,'Témoin autre société G')

def test_paiement_recapitulatif_total_stocke_et_report_explicite(app_test, refs):
    html=app_test.get('/flux/G-CUMUL/paiement',query_string=contexte()).get_data(as_text=True)
    ligne=re.search(r'<tr class="table-light">(.*?)</tr>',html,re.S).group(1)

    assert 'Appelé' in ligne and '800,00' in ligne and '(report inclus)' not in ligne and '900,00' not in ligne
    assert 'Revenir à la carte' in html
    sans_report=app_test.get('/flux/G-ADDITION/paiement').get_data(as_text=True)
    assert '(report inclus)' not in sans_report and 'Retour aux flux' in sans_report
