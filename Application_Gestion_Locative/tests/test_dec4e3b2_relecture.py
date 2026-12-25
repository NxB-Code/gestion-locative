"""Documentation retirée de la version publique."""
import ast
import re
from datetime import date
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from db import balance_importee as bi
from db.core import get_db_context
from db.fiscal import d2065_balance as ab
from services import liasse_is_ecran as E
from tests.ec1a_outils import exercice as semer_exercice
from tests.ec1a_outils import lecture, sql
from tests.ec1a_outils import societe as semer_societe

RACINE = Path(__file__).resolve().parent.parent
GABARITS = [RACINE / 'templates' / 'fiscal_2065.html', RACINE / 'templates' / 'fiscal_2065_choix.html']
FICHIERS_PYTHON = [RACINE / 'services' / 'liasse_is_ecran.py'] + sorted(Path(__file__).parent.glob('test_dec4e3*.py'))
IDENT = 'SOC-IS'
ANNEE = 2000 + 26
PHRASE = 'Effet non mesurable : des cases sont encore à renseigner.'
INTERDITS = {'smtplib', 'requests', 'urllib', 'socket', 'http'}

def _noms_importes(arbre):
    noms = []
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Import):
            noms += [a.name for a in noeud.names]
        elif isinstance(noeud, ast.ImportFrom):
            noms.append(noeud.module or '')
    return noms

COMPLEMENTS_A = ('WD WE WF WG RA RB XX XZ XY WL L7 I8 ZN WN WO XR SU SW M8 R-WQ-AUT WT WV WH WP WW XB I6 WZ XA 2A ZX ZY XD HT L2 L5 ØV K3 PA '
                 'PP 1F XC PC PB R-XF-AUT XS X9 YH YA YC YB YD YI ZI YL R-XG-AUT ZL').split()
COMPLEMENTS_B = 'K4-TER ZV ZW 8X 8Y 8Z 9A 9B 9C 9D 9E 9F 9G 9H 9J 9M 9N 9P 9R 9S 9T L1'.split()
ZERO = {'2058-A': {c: 0 for c in COMPLEMENTS_A}, '2058-B': {c: 0 for c in COMPLEMENTS_B + ['K4-BIS', 'R-TF-REINTEGRE-N-1']},
        '2052': {'FB': 0, 'FE': 0, 'FH': 0}}
BENEFICE = {'101300': -150000, '706100': -1000000, '512000': 1150000}

def _importer(db, id_exercice, soldes):
    montant = lambda c: f"{c // 100},{c % 100:02d}"
    saisie = [(c, 'x', montant(v) if v > 0 else '', montant(-v) if v < 0 else '') for c, v in sorted(soldes.items()) if v]
    conn = lecture(db)
    try:
        bi.importer_saisie(conn, IDENT, id_exercice, 'cloture', saisie)
        conn.commit()
    finally:
        conn.close()

@pytest.fixture
def monde(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('db.revision_irl.aujourdhui', lambda: date(2026, 11, 15))
    sql(db_test, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2023', '')")
    semer_societe(db_test, IDENT, regime_2026='IS', regime='IS', forme='SCI', cloture='30/06')
    semer_exercice(db_test, '2025-07-01', '2026-06-30', statut='ouvert', id_societe=IDENT)
    _importer(db_test, f'EX-{IDENT}-2025-07-01', BENEFICE)
    semer_exercice(db_test, '2024-07-01', '2025-06-30', statut='ouvert', id_societe=IDENT)
    _importer(db_test, f'EX-{IDENT}-2024-07-01', {'101300': -150000, '512000': 150000})
    conn = lecture(db_test)
    try:
        ab.enregistrer_complements_liasse_is(conn, IDENT, f'EX-{IDENT}-2025-07-01', {f: dict(par) for f, par in ZERO.items()})
        conn.commit()
    finally:
        conn.close()

def _page(client):
    r = client.get(f'/fiscal/2065/{IDENT}', query_string={'annee': ANNEE})
    assert r.status_code == 200
    return r.get_data(as_text=True)

def _variantes():
    with get_db_context() as conn:
        calcul = ab.calculer_depuis_la_balance(conn, IDENT, ANNEE)
        tables = ab.charger_tables_is()[calcul.resultat.millesime]
        return {c['identifiant']: c for c in E.presenter(calcul, tables, 'tout', ab.comparer_au_flux(conn, calcul))['variantes']}

def test_ca41_aucun_import_reseau_dans_aucun_fichier_du_lot_gabarits_module_et_tests():
    assert len(FICHIERS_PYTHON) >= 5 and Path(__file__) in FICHIERS_PYTHON
    for chemin in FICHIERS_PYTHON:
        noms = _noms_importes(ast.parse(chemin.read_text(encoding='utf-8')))
        assert not [n for n in noms if n.split('.')[0] in INTERDITS], (chemin.name, noms)
    for gabarit in GABARITS:
        assert len(GABARITS) == 2 and not re.search(r'https?://', gabarit.read_text(encoding='utf-8')), gabarit.name

def test_ca41_le_balayage_voit_un_import_reseau_meme_en_from():
    for source in ('import urllib.parse', 'from urllib.parse import quote', 'import socket as s', 'from http import client'):
        assert [n for n in _noms_importes(ast.parse(source)) if n.split('.')[0] in INTERDITS], source

def test_xn_a_servir_les_cartes_de_taux_sont_non_mesurables_pas_sans_effet(monde):
    cartes = _variantes()
    for identifiant in ('taux-is-15', 'taux-is-25'):
        c = cartes[identifiant]
        assert c['etat'] == 'chiffree' and c['ecarts'] == [] and c['nombre_ecarts'] == 0
        assert c['impot'] == {'centimes': None, 'absent': 'à renseigner'}
        assert c['sans_effet'] is False and c['non_mesurable'] == PHRASE

def test_la_phrase_de_la_spec_est_exacte_mot_pour_mot():
    assert E.TEXTE_NON_MESURABLE == 'Effet non mesurable : des cases sont encore à renseigner.'

def test_une_carte_chiffree_et_sans_ecart_dont_les_cases_sont_servies_reste_sans_effet(monde):
    c = _variantes()['455-en-EA']
    assert c['etat'] == 'chiffree' and c['ecarts'] == [] and c['sans_effet'] is True and c['non_mesurable'] == ''

def test_une_variante_non_chiffree_ou_signalee_ne_porte_jamais_la_phrase(monde):
    cartes = _variantes()
    assert cartes['stock-recalcule']['non_mesurable'] == '' and cartes['regime-simplifie']['non_mesurable'] == ''
    assert not cartes['stock-recalcule']['sans_effet'] and not cartes['regime-simplifie']['sans_effet']

def test_l_en_tete_du_flux_dit_le_sens_de_l_ecart_en_minuscule(monde, app_test):

    flux = BeautifulSoup(_page(app_test), 'html.parser').find(attrs={'data-testid': 'liasse-is-flux'})
    assert [th.get_text(strip=True) for th in flux.find_all('th')] == ['Ligne', 'Synthèse fiscale', 'Liasse', 'écart (liasse − synthèse)', 'Statut']

@pytest.mark.parametrize('nombre,texte', [(1, '1 case change.'), (2, '2 cases changent.'), (13, '13 cases changent.')])
def test_le_nombre_de_cases_qui_changent_s_accorde(monde, app_test, monkeypatch, nombre, texte):
    reel = E.presenter

    def modifie(*a, **k):
        p = reel(*a, **k)
        for c in p['variantes']:
            if c['identifiant'] == 'tf-avec-reprise':
                c.update(etat='chiffree', nombre_ecarts=nombre, mention=E.MENTION_COMPAREE, ecarts=[], sans_effet=False)
        return p
    monkeypatch.setattr(E, 'presenter', modifie)
    page = BeautifulSoup(_page(app_test), 'html.parser')
    c = page.find(attrs={'data-testid': 'liasse-is-variante', 'data-variante': 'tf-avec-reprise'})
    assert texte in c.get_text(' ', strip=True)
    assert ('1 cases' not in c.get_text()) and (nombre != 1 or 'cases changent' not in c.get_text())

def test_les_avertissements_replies_s_ouvrent_avant_l_impression_sans_dupliquer_un_texte(monde, app_test):
    html = _page(app_test)
    page = BeautifulSoup(html, 'html.parser')
    suite = page.find(attrs={'data-testid': 'liasse-is-avertissements-suite'})
    assert suite is not None and suite.name == 'details' and not suite.has_attr('open')
    scripts = [s.string or '' for s in page.find_all('script') if 'liasse-is-avertissements-suite' in (s.string or '')]
    assert len(scripts) == 1 and 'beforeprint' in scripts[0] and '.open = true' in scripts[0]
    textes = [li.get_text() for li in page.find(attrs={'data-testid': 'liasse-is-avertissements'}).find_all('li')]
    assert len(textes) == len(set(textes)) > 3

def test_sans_avertissement_replie_aucun_script_d_impression(monde, app_test, monkeypatch):
    reel = E.presenter
    monkeypatch.setattr(E, 'presenter', lambda *a, **k: {**reel(*a, **k), 'avertissements': ['un seul']})
    html = _page(app_test)
    assert 'liasse-is-avertissements-suite' not in html
