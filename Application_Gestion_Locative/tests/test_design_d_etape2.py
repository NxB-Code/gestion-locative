import pytest
"""Direction de design D, étape 2 : finitions de l'écran Comptabilité (ligne Total, mini-barres) sans changer de fonction.

Rendu du partiel avec des données fictives en mémoire : aucune base.
"""
from bs4 import BeautifulSoup
from flask import render_template

from tests import aides_html

def _entite(ids, nom, revenus, depenses, biens=1, baux=1):
    return {'id_societe': ids, 'nom': nom, 'forme': 'SCI', 'total_revenus_centimes': revenus,
            'total_depenses_centimes': depenses, 'solde_centimes': revenus - depenses,
            'nb_biens': biens, 'nb_baux_actifs': baux}

def _rendu(app_test, entites):
    rev = sum(e['total_revenus_centimes'] for e in entites)
    dep = sum(e['total_depenses_centimes'] for e in entites)
    data = {'annee': 2026, 'entites': entites,
            'totaux': {'total_revenus_centimes': rev, 'total_depenses_centimes': dep, 'solde_centimes': rev - dep},
            'indicateurs_globaux': {'nb_regul_a_rapprocher': 0, 'nb_flux_non_rapproches': 0, 'nb_alertes_total': 0}}
    with app_test.application.test_request_context('/comptabilite'):
        return BeautifulSoup(render_template('_comptabilite_dashboard_contenu.html', data=data), 'html.parser')

def test_ligne_total_hors_zone_triee_et_sommes(app_test):
    page = _rendu(app_test, [_entite('A', 'SCI A', 400000, 100000, 2, 1), _entite('B', 'SCI B', 100000, 250000, 3, 2)])
    table = page.select_one('[data-testid="compta-dashboard-table-responsive"] table.sortable')
    total = table.select_one('tfoot tr[data-testid="compta-dashboard-total"]')
    assert total is not None and total.find_parent('tbody') is None
    cellules = [td.get_text(strip=True) for td in total.find_all('td')]
    assert cellules[0] == 'Total' and cellules[2] == '5'
    assert cellules[3] == '5 000,00 €' and cellules[4] == '3 500,00 €' and cellules[5] == '1 500,00 €'

    entetes = table.select('thead th')
    assert len(total.find_all('td')) == len(entetes) == len(table.select('tbody tr')[0].find_all('td'))
    assert [int(th['data-col']) for th in entetes if th.has_attr('data-col')] == list(range(6))
    assert 'Baux actifs' not in [th.get_text(strip=True) for th in entetes]
    assert not any(th.has_attr('data-col') for th in entetes if th.get_text(strip=True) == 'Répartition')

def test_mini_barres_a_l_echelle_de_la_plus_grande_valeur(app_test):
    page = _rendu(app_test, [_entite('A', 'SCI A', 400000, 100000), _entite('B', 'SCI B', 100000, 250000)])
    lignes = page.select('tbody tr')
    largeurs = [[i['style'] for i in tr.select('.gl-barre > i')] for tr in lignes]
    assert largeurs == [['width:100.0%', 'width:25.0%'], ['width:25.0%', 'width:62.5%']]

def test_mini_barres_sans_montant_ni_division_par_zero(app_test):
    page = _rendu(app_test, [_entite('A', 'SCI A', 0, 0)])
    assert [i['style'] for i in page.select('.gl-barre > i')] == ['width:0%', 'width:0%']

def test_outils_de_page_montent_dans_la_ligne_du_titre(app_test):

    page = BeautifulSoup(app_test.get('/biens').get_data(as_text=True), 'html.parser')
    entete = page.select_one('.gl-entete-page')
    assert entete and entete.select_one('h1.un-page-title') and entete.select_one('[data-outils-page][hidden]')
    assert page.select_one('form.gl-recherche-locale input[name="q"]')
    assert page.select_one('.ui-filter-card form.ui-filter-form')
    script = next(s.string for s in page.find_all('script') if s.string and 'data-outils-page' in s.string)
    assert "layout-carte-interne" in script and "details, .tab-pane, .modal" in script
    assert "button[type=\"button\"]" in script

    assert "gl-filtres-en-ligne" not in script and "form.eo-contexte" in script and "form.eo-periode" in script

    assert "form.ui-filter-form" in script and 'form[method="post" i], input[type="file"], .card-header' in script

def test_montants_de_synthese_arrondis_a_l_euro_avec_le_montant_exact_au_survol():

    import json, re, shutil, subprocess
    from pathlib import Path
    node = shutil.which('node')
    if not node:
        pytest.skip('Node indisponible')
    base = (Path(__file__).resolve().parents[1] / 'templates' / 'base.html').read_text(encoding='utf-8')
    script = next(s for attributs, s in aides_html.scripts(base) if not attributs and 'gl-montants-arrondis' in s)
    cas = {'86 403,27 €': '86 403 €', '-5 218,14 €': '-5 218 €', '0,50 €': '1 €',
           '2 499,49 €': '2 499 €', '999 999,50 €': '1 000 000 €',
           'Personne physique': 'Personne physique', '12': '12', '38,70 %': '38,70 %'}
    programme = r'''
const vm=require('node:vm'); const cas=CAS; const elems=Object.keys(cas).map(t=>({textContent:t,title:''}));
const document={querySelector(){return null},getElementById(){return null},body:{classList:{contains(){return false}}},
  querySelectorAll(s){
    if(s.includes('gl-montant-global')) return elems.slice(0,4);
    if(s.includes('table.gl-montants-arrondis')) return [table];
    return [];}};
const table={querySelectorAll(){return elems.slice(4).concat([imbriquee])}}; const autre={};
elems.forEach(e=>{e.closest=()=>table;});
const imbriquee={textContent:'1 234,56 €',title:'',closest:()=>autre};
vm.runInNewContext(SOURCE,{document,window:{location:{search:''},addEventListener(){}},URLSearchParams});
const faux=[]; elems.forEach((e,i)=>{const avant=Object.keys(cas)[i]; const attendu=cas[avant];
  if(e.textContent!==attendu) faux.push(avant+' -> '+JSON.stringify(e.textContent));
  if(attendu!==avant && e.title!==avant.trim()) faux.push('infobulle '+avant);
  if(attendu===avant && e.title) faux.push('infobulle inattendue '+avant);});
if(imbriquee.textContent!=='1 234,56 €') faux.push('table imbriquée arrondie');
if(faux.length){console.error(faux.join('\n'));process.exit(1);}
'''.replace('SOURCE', json.dumps(script)).replace('CAS', json.dumps(cas))
    resultat = subprocess.run([node, '-e', programme], capture_output=True, text=True)
    assert resultat.returncode == 0, resultat.stderr