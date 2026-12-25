"""Documentation retirée de la version publique."""
import re
import sqlite3
from datetime import date

from bs4 import BeautifulSoup

def _mois(decalage):
    n = date.today().year * 12 + date.today().month - 1 + decalage
    return f'{n // 12:04d}-{n % 12 + 1:02d}'

ECHU = _mois(-2)
COURANT = _mois(0)

LIGNES = {
    'RL-ECHU': ('loc_rl_a', ECHU, 'En attente', 70000, 0),
    'RL-COURANT': ('loc_rl_b', COURANT, 'En attente', 70000, 0),
    'RL-SOLDE': ('loc_rl_c', ECHU, 'Soldé', 70000, 70000),
    'RL-IMPAYE': ('loc_rl_d', ECHU, 'Impayé', 70000, 0),
}

def _semer(db_test):
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('soc_rl', 'SCI RL', 0)")
    for i, (id_tr, (loc, mois, statut, appele, encaisse)) in enumerate(LIGNES.items()):
        bien = f'bien_rl_{i}'
        conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                     "VALUES (?, 'soc_rl', ?, 40.0, 0)", (bien, f'{i} rue RL'))
        conn.execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
                     "date_entree_bail, statut_locataire, loyer_hc_bail) VALUES (?, ?, ?, '2025-01-01', 'Actif', 70000)",
                     (loc, f'Loc RL {i}', bien))
        conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                     "charges_appelees, total_appele, total_encaisse_reel, statut_paiement, rapproche) "
                     "VALUES (?, ?, ?, ?, 0, ?, ?, ?, 0)", (id_tr, mois, loc, appele, appele, encaisse, statut))
    conn.commit()
    conn.close()

def _page(app_test, db_test, url='/flux'):
    _semer(db_test)
    reponse = app_test.get(url)
    assert reponse.status_code == 200
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')

def _ligne_de(page, id_tr):
    """Documentation retirée de la version publique."""
    for tr in page.select('tbody tr'):
        if tr.find('a', href=re.compile(re.escape(f'/{id_tr}/'))) or id_tr in str(tr):
            return tr
    raise AssertionError(f'ligne {id_tr} introuvable')

def _boutons_relancer(page):
    return {tr_id: _ligne_de(page, tr_id).select('[data-testid="flux-relancer"]') for tr_id in LIGNES}

def test_relancer_seulement_sur_les_echus_avec_reste_du(app_test, db_test):
    boutons = _boutons_relancer(_page(app_test, db_test))
    assert len(boutons['RL-ECHU']) == 1
    assert len(boutons['RL-IMPAYE']) == 1
    assert boutons['RL-COURANT'] == []
    assert boutons['RL-SOLDE'] == []

def test_relancer_vise_la_page_de_relance_du_bon_locataire(app_test, db_test):
    page = _page(app_test, db_test)
    for id_tr, loc in (('RL-ECHU', 'loc_rl_a'), ('RL-IMPAYE', 'loc_rl_d')):
        lien = _ligne_de(page, id_tr).select_one('[data-testid="flux-relancer"]')
        assert lien['href'].split('?')[0] == f'/relances/{loc}', lien['href']
        assert lien['title'] == 'Relancer ce locataire'
        assert lien.select_one('i.bi-envelope') is not None

def test_la_page_de_relance_s_ouvre_et_propose_le_retour_vers_la_liste(app_test, db_test):

    page = _page(app_test, db_test, '/flux?statut=Impayé')
    lien = _ligne_de(page, 'RL-ECHU').select_one('[data-testid="flux-relancer"]')
    reponse = app_test.get(lien['href'])
    assert reponse.status_code == 200
    retour = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').select_one('a[data-nav-retour]')
    assert retour is not None
    from urllib.parse import unquote_plus
    assert retour['href'].startswith('/flux') and 'statut=Impayé' in unquote_plus(retour['href'])

def test_badge_relances_cliquable_vers_le_bon_locataire(app_test, db_test):
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO communications (id_locataire, type_communication, date_communication) "
                 "VALUES ('loc_rl_a', 'Relance', '2026-01-05')")
    conn.commit()
    conn.close()
    page = _page(app_test, db_test)
    badge = _ligne_de(page, 'RL-ECHU').select_one('[data-testid="flux-relances-badge"]')
    assert badge is not None and badge.name == 'a'
    assert badge['href'].split('?')[0] == '/relances/loc_rl_a'
    assert badge.get_text(strip=True) == '1'

def test_tuile_a_traiter_cliquable_vers_les_relances(app_test, db_test):
    page = _page(app_test, db_test)
    lien = page.select_one('[data-testid="flux-a-traiter-lien"]')
    assert lien is not None and lien['href'].split('?')[0] == '/relances'
    assert 'stretched-link' in lien['class']
    assert 'À traiter' in lien.find_parent(class_='card').get_text()
    assert app_test.get(lien['href']).status_code == 200

def test_classes_de_ligne_attente_et_impaye(app_test, db_test):
    page = _page(app_test, db_test)

    assert 'flux-ligne-impaye' in _ligne_de(page, 'RL-ECHU')['class']
    assert 'flux-ligne-attente' not in _ligne_de(page, 'RL-ECHU')['class']
    assert 'flux-ligne-attente' in _ligne_de(page, 'RL-COURANT')['class']
    assert 'flux-ligne-impaye' in _ligne_de(page, 'RL-IMPAYE')['class']
    assert not {'flux-ligne-attente', 'flux-ligne-impaye'} & set(_ligne_de(page, 'RL-SOLDE').get('class', []))

def _css(page):
    return '\n'.join(s.get_text() for s in page.find_all('style'))

def test_css_lignes_sans_texte_noir_force_et_couleurs_par_variables_des_deux_themes(app_test, db_test):
    css = _css(_page(app_test, db_test))
    regles = re.findall(r'([^{}]+)\{([^}]*)\}', css)
    assert regles
    for sel, corps in regles:
        if 'flux-ligne' in sel:
            assert '#212529' not in corps and '#fff3cd' not in corps.lower(), sel

            assert not re.search(r'#[0-9a-fA-F]{3,6}|rgba?\(', corps), (sel, corps)
    for variable in ('--flux-attente-fond', '--flux-attente-barre', '--flux-impaye-fond', '--flux-impaye-barre',
                     '--flux-texte-danger', '--flux-texte-succes', '--flux-texte-attenue'):
        assert css.count(variable + ':') == 2, variable
    assert any(s.strip() == ':root' for s, _ in regles)
    assert any(s.strip() == '[data-theme="dark"]' for s, _ in regles)
