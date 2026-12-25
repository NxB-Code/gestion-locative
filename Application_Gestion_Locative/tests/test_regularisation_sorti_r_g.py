"""Documentation retirée de la version publique."""
import json
import re
import shutil
import sqlite3
import subprocess
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

from tests import aides_html
from tests.test_arborescence_actions_lot_a import _ChoixLocataire, _fichiers_isoles
from tests.test_arborescence_modifications_g import (
    Formulaires, contexte, etat, etat_url, messages, refs as refs_g,
)

SORTI = 'ui_loc_complete'
ACTIF = 'ui_loc_limite'
REG_SORTI = f'REG-2026-{SORTI}'

@pytest.fixture
def client(app_test, db_test, refs_g, monkeypatch):
    with sqlite3.connect(db_test) as conn:
        conn.execute("UPDATE locataires SET statut_locataire='Sorti' WHERE id_locataire IN (?, 'ui_loc_bank')", (SORTI,))
        conn.execute("""INSERT INTO regularisations_charges
            (id_reg,id_locataire,annee,charges_appelees,charges_reelles,ecart,notes,charges_appelees_modifiee_manuellement)
            VALUES (?, ?, 2026, 6000, 9000, 3000, 'Témoin actif intact', 1)""",
            (f'REG-2026-{ACTIF}', ACTIF))
        conn.execute("""INSERT INTO regularisations_charges
            (id_reg,id_locataire,annee,charges_appelees,charges_reelles,ecart,notes,charges_appelees_modifiee_manuellement)
            VALUES (?, ?, 2025, 3000, 5000, 2000, 'Autre exercice intact', 1)""",
            (f'REG-2025-{SORTI}', SORTI))
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    return app_test

def url_form(carte, locataire=SORTI, annee='2026'):
    return '/regularisation/ajouter?' + urlencode({
        'locataire': locataire, 'annee': annee, **(contexte() if carte else {}),
    })

def lignes(db_test):
    with sqlite3.connect(db_test) as conn:
        return conn.execute("SELECT * FROM regularisations_charges ORDER BY id_reg").fetchall()

def saisie(response, locataire=SORTI, annee='2026', carte=False):
    assert response.status_code == 200, messages(response)
    html = response.get_data(as_text=True)
    parsed = Formulaires(html)
    assert not parsed.imbrications
    principal = next(f for f in parsed.forms if 'charges_reelles' in f['champs'])
    assert principal['data']['id_locataire'] == locataire
    assert principal['data']['annee'] == annee
    assert _ChoixLocataire(html).selection == [locataire]
    assert 'required' in principal['champs']['id_locataire']
    assert any(a.get('type') == 'submit' and owner is principal for a, owner in parsed.boutons)
    assert principal['data']['csrf_token']
    if carte:
        assert json.loads(principal['data']['carte_etat']) == etat()
        assert etat()['noeud'] == {'type': 'bien', 'id': 'ui_bien_complete'}
    else:
        assert 'origine' not in principal['data']
    return principal

def aucun_loyer_du(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import mois_sans_loyer_avant_sortie
    from db.operations import date_sortie_proposee
    manquants = mois_sans_loyer_avant_sortie(SORTI, date_sortie_proposee(SORTI))['manquants']
    assert manquants
    with sqlite3.connect(db_test) as conn:
        conn.executemany('INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,'
                         ' total_appele) VALUES (?, ?, ?, 0, 0, 0)', [(f"G-NUL-{m['mois']}", m['mois'], SORTI) for m in manquants])

@pytest.mark.parametrize('carte', [False, True], ids=['classique', 'carte_a3'])
@pytest.mark.parametrize('autre_societe', [False, True], ids=['sans_filtre', 'autre_societe'])
@pytest.mark.parametrize('manuel', [True, False], ids=['manuel_100', 'recalcul_400'])
def test_sorti_notes_confirmation_meme_dossier(client, db_test, carte, autre_societe, manuel):
    if autre_societe:
        with client.session_transaction() as session:
            session['id_societe'] = 'AAA-G'
    if not manuel:
        with sqlite3.connect(db_test) as conn:
            conn.execute('UPDATE regularisations_charges SET charges_appelees_modifiee_manuellement=0 WHERE id_reg=?', (REG_SORTI,))
        aucun_loyer_du(db_test)
    avant = lignes(db_test)
    url = url_form(carte)
    initial = saisie(client.get(url), carte=carte)
    assert initial['data']['saisie_source_loc'] == SORTI
    assert initial['data']['saisie_source_annee'] == '2026'
    assert float(initial['data']['charges_reelles']) == 80
    assert float(initial['data']['charges_appelees']) == (100 if manuel else 400)
    assert initial['data']['notes'] == 'Note G initiale'
    confirmation = saisie(client.post(url, data={**initial['data'], 'notes': 'Note Sorti modifiée'}), carte=carte)
    if not manuel:

        assert 'confirmer_ecrasement' not in confirmation['champs']
        assert 'garder_charges' in confirmation['champs'] and 'garder_charges' not in confirmation['data']
        assert confirmation['data']['notes'] == 'Note Sorti modifiée' and lignes(db_test) == avant
        confirmation = saisie(client.post(url, data={**confirmation['data'], 'garder_charges': '1'}), carte=carte)
        assert confirmation['data']['garder_charges'] == '1'
    assert 'confirmer_ecrasement' in confirmation['champs']
    assert 'confirmer_ecrasement' not in confirmation['data']
    assert confirmation['data']['notes'] == 'Note Sorti modifiée'
    assert lignes(db_test) == avant
    succes = client.post(url, data={**confirmation['data'], 'confirmer_ecrasement': '1'})
    assert succes.status_code == 302, messages(succes)
    if carte:
        assert etat_url(succes.location) == etat()
    with sqlite3.connect(db_test) as conn:
        assert conn.execute('''SELECT id_locataire,annee,charges_appelees,charges_reelles,
            ecart,notes,charges_appelees_modifiee_manuellement FROM regularisations_charges WHERE id_reg=?''',
            (REG_SORTI,)).fetchone() == (SORTI, 2026, 10000 if manuel else 40000, 8000,
                -2000 if manuel else -32000, 'Note Sorti modifiée', int(manuel))
    apres = lignes(db_test)
    assert len(apres) == len(avant)
    assert [r for r in apres if r[0] != REG_SORTI] == [r for r in avant if r[0] != REG_SORTI]

@pytest.mark.parametrize('carte', [False, True], ids=['classique', 'carte_a3'])
@pytest.mark.parametrize('champ,valeur', [
    ('charges_appelees', '-1'), ('charges_reelles', 'illisible'), ('annee', '2O26'),
    ('annee', '1800'), ('annee', '2201'),
], ids=['refus_negatif', 'refus_montant', 'annee_illisible', 'annee_trop_basse', 'annee_trop_haute'])
def test_sorti_refus_conserve_saisie_et_annulation(client, db_test, carte, champ, valeur):
    avant = lignes(db_test)
    url = url_form(carte)
    initial = saisie(client.get(url), carte=carte)
    response = client.post(url, data={**initial['data'], champ: valeur, 'notes': 'Saisie refusée conservée'})
    refus = saisie(response, annee=valeur if champ == 'annee' else '2026', carte=carte)
    assert refus['data'][champ] == valeur
    assert refus['data']['notes'] == 'Saisie refusée conservée'
    assert refus['data']['saisie_source_loc'] == SORTI
    assert refus['data']['saisie_source_annee'] == '2026'
    assert lignes(db_test) == avant
    if champ == 'annee':
        second = saisie(client.post(url, data=refus['data']), annee=valeur, carte=carte)
        assert second['data']['saisie_source_annee'] == '2026'
        assert float(second['data']['charges_appelees']) == 100
        assert float(second['data']['charges_reelles']) == 80
        assert second['data']['notes'] == 'Saisie refusée conservée'
        corrige = saisie(client.post(url, data={**second['data'], 'annee': '2026'}), carte=carte)
        assert 'confirmer_ecrasement' in corrige['champs']
        assert lignes(db_test) == avant
    annuler = next(a['href'] for a in Formulaires(response.get_data(as_text=True)).liens
                   if a.get('data-testid') == 'retour-carte') if carte else '/regularisation'
    if carte:
        assert etat_url(annuler) == etat()
    assert client.get(annuler).status_code == 200
    assert lignes(db_test) == avant

@pytest.mark.parametrize('carte', [False, True], ids=['classique', 'carte_a3'])
def test_sorti_erreur_sql_conserve_formulaire(client, db_test, monkeypatch, carte):
    import routes.locatif.regularisations as route
    avant = lignes(db_test)
    url = url_form(carte)
    initial = saisie(client.get(url), carte=carte)
    confirmation = saisie(client.post(url, data=initial['data']), carte=carte)
    execute_original = route.execute

    def ecriture_refusee(sql, params=()):
        if sql.startswith('UPDATE regularisations_charges SET'):
            raise sqlite3.OperationalError('database is locked')
        return execute_original(sql, params)

    monkeypatch.setattr(route, 'execute', ecriture_refusee)
    response = client.post(url, data={**confirmation['data'], 'confirmer_ecrasement': '1', 'notes': 'Réessayer ensuite'})
    refus = saisie(response, carte=carte)
    assert refus['data']['notes'] == 'Réessayer ensuite'
    assert float(refus['data']['charges_appelees']) == 100
    assert float(refus['data']['charges_reelles']) == 80
    assert lignes(db_test) == avant

@pytest.mark.parametrize('carte', [False, True], ids=['classique', 'carte_a3'])
@pytest.mark.parametrize('locataire,annee', [(ACTIF, '2026'), (SORTI, '2025')], ids=['autre_locataire', 'autre_annee'])
def test_sorti_changement_couple_ne_transfere_pas_ancien_dossier(client, db_test, carte, locataire, annee):
    avant = lignes(db_test)
    url = url_form(carte)
    initial = saisie(client.get(url), carte=carte)
    response = client.post(url, data={**initial['data'], 'id_locataire': locataire, 'annee': annee})
    refus = saisie(response, locataire, annee, carte)
    assert float(refus['data']['charges_reelles']) == 0
    assert float(refus['data']['charges_appelees']) == (200 if locataire == ACTIF else 0)
    assert refus['data']['notes'] == ''
    assert any("diffère" in m for m in messages(response))
    assert lignes(db_test) == avant

@pytest.mark.parametrize('carte', [False, True], ids=['classique', 'carte_a3'])
@pytest.mark.parametrize('locataire,annee', [(ACTIF, '2026'), (SORTI, '2025')], ids=['autre_locataire', 'autre_annee'])
def test_sorti_confirmation_source_ne_confirme_pas_nouvelle_cible(client, db_test, carte, locataire, annee):
    avant = lignes(db_test)
    url = url_form(carte)
    initial = saisie(client.get(url), carte=carte)
    confirmation = saisie(client.post(url, data=initial['data']), carte=carte)
    response = client.post(url, data={**confirmation['data'], 'confirmer_ecrasement': '1',
        'id_locataire': locataire, 'annee': annee, 'charges_appelees': '135',
        'charges_reelles': '155', 'notes': 'Nouvelle saisie de la cible'})
    nouvelle = saisie(response, locataire, annee, carte)
    assert 'confirmer_ecrasement' in nouvelle['champs']
    assert 'confirmer_ecrasement' not in nouvelle['data']
    assert nouvelle['data']['notes'] == 'Nouvelle saisie de la cible'
    assert lignes(db_test) == avant

@pytest.mark.parametrize('carte', [False, True], ids=['classique', 'carte_a3'])
def test_sorti_archive_reouverture_et_confirmation(client, db_test, carte):
    with sqlite3.connect(db_test) as conn:
        conn.execute("UPDATE regularisations_charges SET archive=1,date_archive='2026-08-01' WHERE id_reg=?", (REG_SORTI,))
    avant = lignes(db_test)
    url = url_form(carte)
    page = client.get(url)
    assert 'regularisation-form-archivee' in page.get_data(as_text=True)
    initial = saisie(page, carte=carte)
    response = client.post(url, data=initial['data'])
    confirmation = saisie(response, carte=carte)
    assert 'regularisation-form-archivee' in response.get_data(as_text=True)
    assert lignes(db_test) == avant
    assert client.post(url, data={**confirmation['data'], 'confirmer_ecrasement': '1'}).status_code == 302
    with sqlite3.connect(db_test) as conn:
        assert conn.execute('SELECT archive,charges_appelees,charges_reelles FROM regularisations_charges WHERE id_reg=?',
                            (REG_SORTI,)).fetchone() == (0, 10000, 8000)

@pytest.mark.parametrize('carte', [False, True], ids=['classique', 'carte_a3'])
def test_creation_propose_actifs_sans_ouvrir_tous_les_sortis(client, db_test, carte):
    avant = lignes(db_test)
    for locataire, annee in [(SORTI, '2024'), ('ui_loc_bank', '2024'), ('', '2024'), ('', '2026')]:
        page = client.get(url_form(carte, locataire, annee))
        assert page.status_code == 200
        choix = _ChoixLocataire(page.get_data(as_text=True))

        partis = {SORTI, 'ui_loc_bank'}
        assert partis & set(choix.options) == (partis if annee == '2026' else set())
        assert ACTIF in choix.options
    assert lignes(db_test) == avant

@pytest.mark.parametrize('carte', [False, True], ids=['classique', 'carte_a3'])
@pytest.mark.parametrize('appelees,reelles', [('100', '80'), ('135', '155')], ids=['montants_herites', 'montants_neufs'])
def test_changement_vers_annee_neuve_sorti_refuse_sans_effacer_saisie(client, db_test, carte, appelees, reelles):
    avant = lignes(db_test)
    url = url_form(carte)
    initial = saisie(client.get(url), carte=carte)
    response = client.post(url, data={**initial['data'], 'annee': '2024', 'notes': 'Conserver après refus',
                                      'charges_appelees': appelees, 'charges_reelles': reelles})
    refus = saisie(response, annee='2024', carte=carte)
    assert refus['data']['notes'] == 'Conserver après refus'
    assert refus['data']['saisie_source_annee'] == '2026'
    assert float(refus['data']['charges_appelees']) == float(appelees)
    assert float(refus['data']['charges_reelles']) == float(reelles)
    assert any('Aucune régularisation' in m for m in messages(response))
    second = saisie(client.post(url, data={**refus['data'], 'confirmer_ecrasement': '1'}), annee='2024', carte=carte)
    assert second['data']['notes'] == 'Conserver après refus'
    assert float(second['data']['charges_reelles']) == float(reelles)
    assert second['data']['saisie_source_annee'] == '2026'
    assert lignes(db_test) == avant
    corrige = saisie(client.post(url, data={**second['data'], 'annee': '2026'}), carte=carte)
    assert 'confirmer_ecrasement' in corrige['champs']
    assert lignes(db_test) == avant
    assert client.post(url, data={**corrige['data'], 'confirmer_ecrasement': '1'}).status_code == 302
    with sqlite3.connect(db_test) as conn:
        assert conn.execute('SELECT charges_appelees,charges_reelles,notes FROM regularisations_charges WHERE id_reg=?',
                            (REG_SORTI,)).fetchone() == (int(appelees) * 100, int(reelles) * 100, 'Conserver après refus')
    assert [r for r in lignes(db_test) if r[0] != REG_SORTI] == [r for r in avant if r[0] != REG_SORTI]

def test_sorti_liste_relais_et_csrf_reel(client, db_test):
    page = client.get('/regularisation', query_string={'annee': '2026', **contexte()})
    lien = next(a['href'] for a in Formulaires(page.get_data(as_text=True)).liens
                if urlsplit(a['href']).path == '/regularisation/ajouter'
                and parse_qs(urlsplit(a['href']).query).get('locataire') == [SORTI])
    initial = saisie(client.get(lien), carte=True)
    avant = lignes(db_test)
    data = {k: v for k, v in initial['data'].items() if k != 'csrf_token'}
    assert client.post(lien, data=data).status_code == 400
    assert lignes(db_test) == avant

@pytest.mark.parametrize('carte', [False, True], ids=['classique', 'carte_a3'])
def test_creation_active_reste_possible(client, db_test, carte):
    avant = lignes(db_test)
    url = url_form(carte, ACTIF, '2024')
    initial = saisie(client.get(url), ACTIF, '2024', carte)
    response = client.post(url, data={**initial['data'], 'charges_appelees': '100',
                                    'charges_reelles': '80', 'notes': 'Création témoin'})
    assert response.status_code == 302, messages(response)
    with sqlite3.connect(db_test) as conn:
        assert conn.execute('SELECT id_locataire,annee,charges_appelees,charges_reelles FROM regularisations_charges WHERE id_reg=?',
                            (f'REG-2024-{ACTIF}',)).fetchone() == (ACTIF, 2024, 10000, 8000)
    assert [r for r in lignes(db_test) if r[0] != f'REG-2024-{ACTIF}'] == avant

def test_locataire_archive_non_reinjecte(client, db_test):
    with sqlite3.connect(db_test) as conn:
        conn.execute('UPDATE locataires SET archive=1 WHERE id_locataire=?', (SORTI,))
    avant = lignes(db_test)
    page = client.get(url_form(False))
    assert SORTI not in _ChoixLocataire(page.get_data(as_text=True)).options
    assert lignes(db_test) == avant

@pytest.mark.parametrize('carte', [False, True], ids=['classique', 'carte_a3'])
@pytest.mark.parametrize('annee', ['2024', '1800', '2O26'], ids=['annee_absente', 'annee_hors_bornes', 'annee_illisible'])
def test_refus_sorti_rejoue_ventilation_neuve(client, db_test, carte, annee):
    from flask import template_rendered
    avant = lignes(db_test)
    url = url_form(carte)
    initial = saisie(client.get(url), carte=carte)
    ventilation = {
        'ligne_poste': '_libre', 'ligne_libelle': 'Poste neuf Sorti',
        'ligne_parent': 'ascenseur', 'ligne_recuperable': '1',
        'ligne_montant_total_syndic': '200', 'ligne_quote_part': '155',
        'ligne_notes': 'Note de ligne Sorti',
    }
    contextes = []

    def contexte_rendu(sender, template, context, **extra):
        if template.name == 'regularisation_form.html':
            contextes.append(context)

    data = {**initial['data'], **ventilation, 'annee': annee,
            'charges_appelees': '135', 'charges_reelles': '155', 'notes': 'Saisie neuve'}
    with template_rendered.connected_to(contexte_rendu, client.application):
        for _ in range(2):
            response = client.post(url, data=data)
            rendu = saisie(response, annee=annee, carte=carte)
            assert contextes[-1]['lignes_existantes'] == [{
                'poste': 'Poste neuf Sorti', 'poste_libre': 1, 'poste_parent': 'ascenseur',
                'recuperable': 1, 'montant_total_syndic': 20000,
                'quote_part_locataire': 15500, 'notes': 'Note de ligne Sorti',
                'nature_fiscale': 'deductible',
            }]
            html = response.get_data(as_text=True)
            assert '"Poste neuf Sorti"' in html and '"Note de ligne Sorti"' in html
            assert 'if (mt) mt.value = 200.0;' in html
            assert 'if (qp) qp.value = 155.0;' in html
            assert rendu['data']['saisie_source_annee'] == '2026'
            assert rendu['data']['notes'] == 'Saisie neuve'
            data = {**rendu['data'], **ventilation}
    assert lignes(db_test) == avant

@pytest.mark.parametrize('carte', [False, True], ids=['classique', 'carte_a3'])
@pytest.mark.parametrize('etape', ['get', 'confirmation', 'refus'], ids=['get', 'confirmation', 'refus'])
def test_scripts_rendus_compilent_et_fonctions_formulaire_disponibles(client, carte, etape):
    url = url_form(carte)
    response = client.get(url)
    if etape != 'get':
        data = saisie(response, carte=carte)['data']
        if etape == 'refus':
            data = {**data, 'annee': '1800', 'ligne_poste': '_libre',
                    'ligne_libelle': 'Poste script rendu', 'ligne_parent': '',
                    'ligne_recuperable': '1', 'ligne_montant_total_syndic': '200',
                    'ligne_quote_part': '155', 'ligne_notes': 'Ligne rejouee'}
        response = client.post(url, data=data)
    assert response.status_code == 200
    scripts = [script for attrs, script in aides_html.scripts(response.get_data(as_text=True))
               if script.strip() and not any('application/json' in (valeur or '') for valeur in attrs.values())]
    assert scripts
    node = shutil.which('node')
    assert node, 'Node est requis pour compiler le JavaScript réellement rendu'
    harness = r'''
const fs = require('fs'), vm = require('vm');
const scripts = JSON.parse(fs.readFileSync(0, 'utf8'));
const compiled = scripts.map((script, i) => new vm.Script(script, {filename:`rendu_${i}.js`}));
const index = scripts.findIndex(script => script.includes('function chargesAuto()'));
if (index < 0) throw new Error('Script de regularisation absent');
function classes(...values) {
  const items = new Set(values);
  return {contains: value => items.has(value), toggle(value) {
    if (items.has(value)) items.delete(value); else items.add(value);
  }};
}
const elements = {
  'section-ventilation': {classList:classes('d-none')},
  'chevron-ventilation': {classList:classes('bi-chevron-right')},
  ch_appelees:{getAttribute:name => name === 'data-valeur-calculee' ? '400.0' : null},
  charges_pre_calculee:{value:''},
};
const context = {document:{addEventListener(){}, querySelectorAll(){return [];},
  getElementById:id => elements[id]}};
vm.createContext(context);
compiled[index].runInContext(context);
const names = ['chargesAuto', 'syncChargesPreCalculee', 'toggleVentilation', '_ajouterLigne'];
const functions = names.map(name => typeof context[name]);
context.toggleVentilation();
context.syncChargesPreCalculee();
process.stdout.write(JSON.stringify({compiled:compiled.length, functions,
  opened:!elements['section-ventilation'].classList.contains('d-none'),
  reference:elements.charges_pre_calculee.value}));
'''
    result = subprocess.run([node, '-e', harness], input=json.dumps(scripts),
                            capture_output=True, text=True, encoding='utf-8', check=False)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {'compiled': len(scripts),
        'functions': ['function'] * 4, 'opened': True, 'reference': '400.0'}
