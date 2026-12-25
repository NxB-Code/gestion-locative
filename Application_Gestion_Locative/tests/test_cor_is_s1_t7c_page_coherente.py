"""Documentation retirée de la version publique."""
import ast
import re
from datetime import date
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from bs4.element import Comment

from db import balance_importee as bi
from tests.ec1a_outils import exercice as semer_exercice
from tests.ec1a_outils import lecture, sql
from tests.ec1a_outils import societe as semer_societe

RACINE = Path(__file__).resolve().parent.parent
FICHIERS_PY = ('db/fiscal/liasse/moteur.py', 'db/fiscal/liasse/fiscal_is.py', 'db/fiscal/liasse/declaration_2065.py',
               'db/fiscal/liasse/liasse_is.py', 'db/fiscal/d2065_balance.py')

TOLERES = ('centimes entiers attendus (ou None = à servir)',)
IDENT = 'SOC-IS'
ANNEE = 2026
BENEFICE = {'101300': -150000, '706100': -1000000, '512000': 1150000}

def _textes_lus(chemin):
    arbre = ast.parse((RACINE / chemin).read_text(encoding='utf-8'))
    docstrings = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            corps = noeud.body
            if corps and isinstance(corps[0], ast.Expr) and isinstance(corps[0].value, ast.Constant) and isinstance(corps[0].value.value, str):
                docstrings.add(id(corps[0].value))
    return [n for n in ast.walk(arbre) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings]

def _ligne_du_journal_d_audit():
    """Documentation retirée de la version publique."""
    lignes = (RACINE / 'db/fiscal/d2065_balance.py').read_text(encoding='utf-8').splitlines()
    trouvees = [i for i, ligne in enumerate(lignes, 1) if "{avant or 'à servir'}" in ligne]
    assert len(trouvees) == 1, trouvees
    return trouvees[0]

def test_i_aucun_a_servir_dans_les_litteraux_des_cinq_fichiers_de_production():
    """Documentation retirée de la version publique."""
    ligne_journal = _ligne_du_journal_d_audit()
    restes = [(chemin, noeud.lineno, noeud.value) for chemin in FICHIERS_PY for noeud in _textes_lus(chemin)
              if re.search(r'\bservir\b', noeud.value)]
    assert restes, "la tolérance doit couvrir quelque chose"
    inattendus = [(c, n, t) for c, n, t in restes if not any(ok in t for ok in TOLERES) and not (c.endswith('d2065_balance.py') and n == ligne_journal)]
    assert inattendus == []

def test_i_le_journal_d_audit_garde_son_a_servir_nomme():
    """Documentation retirée de la version publique."""
    assert _ligne_du_journal_d_audit() >= 1

def _saisie(soldes):
    montant = lambda c: f"{c // 100},{c % 100:02d}"
    return [(c, 'x', montant(v) if v > 0 else '', montant(-v) if v < 0 else '') for c, v in sorted(soldes.items()) if v]

@pytest.fixture
def nu(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('db.revision_irl.aujourdhui', lambda: date(2026, 11, 15))
    sql(db_test, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2023', '')")
    semer_societe(db_test, IDENT, regime_2026='IS', regime='IS', forme='SCI', cloture='30/06')
    semer_exercice(db_test, '2025-07-01', '2026-06-30', statut='ouvert', id_societe=IDENT)
    conn = lecture(db_test)
    try:
        bi.importer_saisie(conn, IDENT, f'EX-{IDENT}-2025-07-01', 'cloture', _saisie(BENEFICE))
        conn.commit()
    finally:
        conn.close()
    semer_exercice(db_test, '2024-07-01', '2025-06-30', statut='ouvert', id_societe=IDENT)
    conn = lecture(db_test)
    try:
        bi.importer_saisie(conn, IDENT, f'EX-{IDENT}-2024-07-01', 'cloture', _saisie({'101300': -150000, '512000': 150000}))
        conn.commit()
    finally:
        conn.close()
    return db_test

def _page(client):
    r = client.get(f'/fiscal/2065/{IDENT}', query_string={'annee': ANNEE, 'formulaire': 'tout'})
    assert r.status_code == 200
    return BeautifulSoup(r.get_data(as_text=True), 'html.parser')

def _visible(noeud):
    """Documentation retirée de la version publique."""
    morceaux = [t for t in noeud.find_all(string=True)
                if not isinstance(t, Comment) and t.parent.name not in ('script', 'style', 'head', 'title')]
    return [re.sub(r'[\s\xa0]+', ' ', t).strip() for t in morceaux if t.strip()]

def _texte(noeud):
    return re.sub(r'[\s\xa0]+', ' ', noeud.get_text(' ')).strip()

def test_ii_page_2065_rendue_dit_a_renseigner_aux_quatre_endroits_et_jamais_a_servir(nu, app_test):
    page = _page(app_test)

    xo = next(r for r in page.find_all('tr', attrs={'data-testid': 'liasse-is-ligne'})
              if (r['data-form'], r['data-case'], r['data-colonne']) == ('2058-A', 'XO', 'N'))
    assert xo['data-etat'] == 'a_servir'
    assert _texte(xo.find(attrs={'data-testid': 'liasse-is-valeur'})) == 'à renseigner'

    assert _texte(xo.find(attrs={'data-testid': 'liasse-is-raison'})) == 'case à renseigner : dépend de XJ'

    tuile = next(t for t in page.find_all(attrs={'data-testid': 'liasse-is-tuile'}) if t['data-tuile'] == 'XO')
    assert _texte(tuile.find(attrs={'data-testid': 'liasse-is-tuile-valeur'})) == 'à renseigner'

    bloc = page.find(attrs={'data-testid': 'liasse-is-avertissements'})
    assert bloc is not None and 'restent à renseigner' in _texte(bloc)

    restes = [t for t in _visible(page) if re.search(r'\bserv(ir|ie|ies|is)\b', t, re.I)]
    assert restes == []

def test_iii_page_de_controle_du_releve_colonne_calcule_dit_a_renseigner(app_test):
    """Documentation retirée de la version publique."""
    from types import SimpleNamespace
    from routes import controle_liasse as route
    ligne = SimpleNamespace(calcule_euros=None, calcule_centimes=None, raison_code='')
    env = app_test.application.jinja_env
    rendu = env.from_string('{{ calcule | case_fr }}').render(calcule=route._calcule(ligne))
    assert rendu == 'à renseigner'
