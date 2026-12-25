"""Documentation retirée de la version publique."""
import inspect
import json
import os
import re
import sqlite3
from datetime import date
from pathlib import Path
from urllib.parse import unquote

import pytest
from bs4 import BeautifulSoup

import db.entites as entites
import db.ventilation_loyers as vl
from db.core import get_db_context
from db.loyers import ajouter_paiement_detail, generer_flux_mensuels, recaler_chaine_locataire
from db.ventilation_loyers import dernier_mois_echu_defaut, ventiler_chaine_locataire
from tests.test_ca1_1_quittances_ventilation import P, _seed

APP = Path(__file__).resolve().parent.parent
VARIANTES = ('juste', 'perime')

def mois(k):
    """Documentation retirée de la version publique."""
    n = date.today().year * 12 + date.today().month - 1 + k
    return f'{n // 12:04d}-{n % 12 + 1:02d}'

def _tx(m, loc):
    return f'Q-{m}-{loc}'

def _sql(db, requete, params=()):
    c = sqlite3.connect(db)
    c.execute(requete, params)
    c.commit()
    c.close()

def _payer(loc, m, centimes, jour=15):
    ajouter_paiement_detail(_tx(m, loc), f'{m}-{jour:02d}', centimes, 'Virement', 'REF', '',
                            autoriser_trop_percu=True, autoriser_date_future=True)

def _recaler(loc):
    with get_db_context(commit=True) as c:
        recaler_chaine_locataire(loc, c, cause='test 4b2')

COLONNES_CACHE = ('report_mois_precedent', 'total_appele', 'solde_comptable', 'statut_paiement')

def _cache(db, loc):
    c = sqlite3.connect(db)
    lignes = {i: tuple(r) for i, *r in c.execute(
        "SELECT id_transaction, report_mois_precedent, total_appele, solde_comptable, statut_paiement "
        "FROM flux_financiers WHERE id_locataire=? AND archive=0", (loc,)).fetchall()}
    c.close()
    return lignes

def _planter(db, cache):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db)
    for idt, (report, total, solde, statut) in cache.items():
        c.execute("UPDATE flux_financiers SET report_mois_precedent=?, total_appele=?, solde_comptable=?, statut_paiement=? "
                  "WHERE id_transaction=?", (report, total, solde, statut, idt))
    c.commit()
    c.close()

def _gen(loc, ks, ouverture=0):
    _seed_loc(loc, ouverture)
    for k in ks:
        generer_flux_mensuels(mois(k))

_DB = {}

def _seed_loc(loc, ouverture=0):
    _seed(_DB['db'], id_loc=loc, ouverture=ouverture)

def semis_s_inv(db):
    """Documentation retirée de la version publique."""
    _DB['db'] = db
    _gen('locA', (-3, -2, -1))
    s0 = _cache(db, 'locA')
    _payer('locA', mois(-1), 150000)
    _payer('locA', mois(-3), 30000)
    return 'locA', s0

def semis_b1(db):
    _DB['db'] = db
    _gen('locB', (-1, 0, 1))
    return 'locB', _cache(db, 'locB')

def semis_ne(db):
    """Documentation retirée de la version publique."""
    _DB['db'] = db
    _gen('locNE', (-1, 0))
    s0 = _cache(db, 'locNE')
    _payer('locNE', mois(-1), P + 10000)
    return 'locNE', s0

def semis_g(db):
    """Documentation retirée de la version publique."""
    _DB['db'] = db
    _gen('locG', (-2, -1))
    s0 = _cache(db, 'locG')
    _sql(db, "UPDATE flux_financiers SET loyer_hc_appele=-10000, charges_appelees=0 WHERE id_transaction=?", (_tx(mois(-2), 'locG'),))
    _recaler('locG')
    return 'locG', s0

def semis_d(db):
    """Documentation retirée de la version publique."""
    _DB['db'] = db
    _gen('locD', (-1,), ouverture=-80000)
    return 'locD', _cache(db, 'locD')

def semis_h(db):
    """Documentation retirée de la version publique."""
    _DB['db'] = db
    _gen('locH', (-1,), ouverture=100000)
    s0 = _cache(db, 'locH')
    _payer('locH', mois(-1), 50000)
    return 'locH', s0

def semis_h2(db):
    """Documentation retirée de la version publique."""
    _DB['db'] = db
    _gen('locH2', (-2, -1), ouverture=100000)
    s0 = _cache(db, 'locH2')
    _payer('locH2', mois(-2), 50000)
    return 'locH2', s0

def semis_ro(db):
    """Documentation retirée de la version publique."""
    _DB['db'] = db
    _gen('locR2', (-3, -2, -1, 0), ouverture=50000)
    _sql(db, "UPDATE flux_financiers SET total_encaisse_reel=64631 WHERE id_locataire=? AND mois_facturation=?", ('locR2', mois(-3)))
    _sql(db, "UPDATE flux_financiers SET total_encaisse_reel=30000 WHERE id_locataire=? AND mois_facturation=?", ('locR2', mois(-2)))
    s_avant = _cache(db, 'locR2')
    _sql(db, "UPDATE locataires SET mois_reprise=? WHERE id_locataire=?", (mois(-1), 'locR2'))
    _recaler('locR2')
    return 'locR2', s_avant

def semis_e(db):
    """Documentation retirée de la version publique."""
    _DB['db'] = db
    _gen('locE', (-2, -1))
    s0 = _cache(db, 'locE')
    _payer('locE', mois(-1), 2 * P)
    return 'locE', s0

def semis_c(db):
    """Documentation retirée de la version publique."""
    _DB['db'] = db
    _gen('locC', (-3, -2))
    s0 = _cache(db, 'locC')
    _sql(db, "UPDATE flux_financiers SET loyer_hc_appele=0, charges_appelees=0 WHERE id_transaction=?", (_tx(mois(-2), 'locC'),))
    _recaler('locC')
    return 'locC', s0

EXCES = 3214

def semis_reel(db):
    """Documentation retirée de la version publique."""
    _DB['db'] = db
    ks = (-8, -7, -6, -5, -4, -3)
    _gen('locR', ks)
    s0 = _cache(db, 'locR')
    _sql(db, "UPDATE flux_financiers SET total_encaisse_reel = ?, date_encaissement = mois_facturation || '-05', rapproche = 1 "
             "WHERE id_locataire = ?", (P + EXCES, 'locR'))
    _recaler('locR')
    juste = _cache(db, 'locR')
    premier = _tx(mois(ks[0]), 'locR')
    return 'locR', {k: (juste[k] if k == premier else s0[k]) for k in juste}

def semis_reprise(db):
    """Documentation retirée de la version publique."""
    _DB['db'] = db
    _gen('locP', (-3, -2, -1, 0), ouverture=-31872)
    _sql(db, "UPDATE flux_financiers SET total_encaisse_reel=64631 WHERE id_locataire=? AND mois_facturation=?", ('locP', mois(-3)))
    _sql(db, "UPDATE flux_financiers SET total_encaisse_reel=30000 WHERE id_locataire=? AND mois_facturation=?", ('locP', mois(-2)))
    s_avant = _cache(db, 'locP')
    _sql(db, "UPDATE locataires SET mois_reprise=? WHERE id_locataire=?", (mois(-1), 'locP'))
    _recaler('locP')
    return 'locP', s_avant

def semis_f(db):
    """Documentation retirée de la version publique."""
    _DB['db'] = db
    _gen('locF', (-3, -2))
    s0 = _cache(db, 'locF')
    _payer('locF', mois(-3), P)
    _sql(db, "UPDATE flux_financiers SET loyer_hc_appele=0, charges_appelees=0, total_encaisse_reel=-10000 WHERE id_transaction=?",
         (_tx(mois(-2), 'locF'),))
    _recaler('locF')
    return 'locF', s0

SEMIS = {'H2': semis_h2, 'RO': semis_ro, 'S-inv': semis_s_inv, 'B1': semis_b1, 'NE': semis_ne, 'G': semis_g, 'D': semis_d, 'H': semis_h, 'E': semis_e,
         'C': semis_c, 'REEL': semis_reel, 'REPRISE': semis_reprise, 'F': semis_f}

def _poser(db, nom, variante):
    loc, s0 = SEMIS[nom](db)
    if variante == 'perime':
        _planter(db, s0)
    return loc

def _txt(el):
    """Documentation retirée de la version publique."""
    if el is None:
        return '<absent>'
    return re.sub(r'\s+', ' ', el.get_text(' ', strip=True).replace('\xa0', ' ').replace(' ', ' ')).strip()

def _page(client, url):
    try:
        r = client.get(url)
    except Exception as exc:
        raise AssertionError(f'{url} : la page a levé {type(exc).__name__}') from None
    assert r.status_code == 200, url
    return BeautifulSoup(r.get_data(as_text=True), 'html.parser')

def _lignes(page):
    """Documentation retirée de la version publique."""
    lignes = {}
    for tr in page.select('table.table-hover tbody tr'):
        tds = tr.find_all('td', recursive=False)
        if len(tds) < 12 or not re.fullmatch(r'\d{4}-\d{2}', _txt(tds[0])):
            continue
        lignes[_txt(tds[0])] = {'appele': _txt(tds[4]), 'encaisse': _txt(tds[5]), 'reste': _txt(tds[6]), 'statut': _txt(tds[7]),
                                'td_encaisse': tds[5], 'td_statut': tds[7], 'td_reste': tds[6], 'tr': tr}
    return lignes

def _eur(centimes):
    """Documentation retirée de la version publique."""
    signe = '-' if centimes < 0 else ''
    entier, dec = divmod(abs(centimes), 100)
    return f"{signe}{entier:,}".replace(',', ' ') + f',{dec:02d} €'

def _kpi(page):
    kpi = {}
    for carte in page.select('.card-body.py-3'):
        t = _txt(carte)
        for nom in ('Flux', 'Appelé', 'Encaissé', 'Reste dû', 'À traiter'):
            if t.startswith(nom + ' '):
                kpi[nom] = t[len(nom) + 1:]
    return kpi

def _total_page(page):
    tr = page.select_one('[data-testid="flux-total-page"]')
    return None if tr is None else {'libelle': _txt(tr.find_all('td', recursive=False)[0]),
                                    'appele': _txt(tr.select_one('[data-testid="flux-total-appele"]')),
                                    'encaisse': _txt(tr.select_one('[data-testid="flux-total-encaisse"]')),
                                    'reste': _txt(tr.select_one('[data-testid="flux-total-reste"]'))}

ATTENDU = {
    'S-inv': {-1: (64631, 150000, 13893, 'Partiel'), -2: (64631, 0, 0, 'Soldé'), -3: (64631, 30000, 0, 'Soldé')},
    'B1': {1: (64631, 0, 64631, 'En attente'), 0: (64631, 0, 64631, 'En attente'), -1: (64631, 0, 64631, 'Impayé')},
    'NE': {0: (64631, 0, 54631, 'Partiel'), -1: (64631, 74631, 0, 'Soldé')},
    'G': {-1: (64631, 0, 54631, 'Partiel'), -2: (-10000, 0, 0, 'Soldé')},
    'D': {-1: (64631, 0, 0, 'Soldé')},
    'H': {-1: (64631, 50000, 64631, 'Impayé')},
    'H2': {-2: (64631, 50000, 64631, 'Impayé'), -1: (64631, 0, 64631, 'Impayé')},
    'E': {-1: (64631, 129262, 0, 'Soldé'), -2: (64631, 0, 0, 'Soldé')},
    'C': {-2: (0, 0, 0, 'Soldé'), -3: (64631, 0, 64631, 'Impayé')},
    'REEL': {k: (64631, 64631 + EXCES, 0, 'Trop-perçu') for k in (-8, -7, -6, -5, -4, -3)},
    'F': {-2: (0, -10000, 10000, 'À restituer'), -3: (64631, 64631, 0, 'Soldé')},
}

EXCEDENT_NE = {('NE', -1): 10000, ('G', -2): 10000, **{('REEL', k): EXCES for k in (-8, -7, -6, -5, -4, -3)}}

def _texte_reste(nom, k, reste):
    """Documentation retirée de la version publique."""
    ne = EXCEDENT_NE.get((nom, k))
    return f'+ {_eur(ne)} trop-perçu' if ne and reste == 0 else _eur(reste)

def _reste_du(cellule):
    """Documentation retirée de la version publique."""
    texte = cellule.replace(' ⚠', '').strip()
    return 0 if 'trop-perçu' in texte else int(round(float(texte.replace('€', '').replace(' ', '').replace(',', '.')) * 100))

OUVERTURE_NON_COUVERTE = {'H': 50000, 'H2': 50000}
TOTAUX = {'S-inv': (193893, 180000, 13893), 'B1': (193893, 0, 193893), 'NE': (129262, 74631, 54631), 'G': (54631, 0, 54631),
          'D': (64631, 0, 0), 'H': (64631, 50000, 64631), 'H2': (129262, 50000, 129262), 'E': (129262, 129262, 0), 'C': (64631, 0, 64631),
          'REEL': (6 * 64631, 6 * (P + EXCES), 0), 'F': (64631, 54631, 10000)}

def test_temoin_date_simulee():
    """Documentation retirée de la version publique."""
    cible = os.environ.get('CA10D_DATE')
    if not cible:
        pytest.skip('date réelle : rien à prouver')
    assert date.today().isoformat() == cible
    assert dernier_mois_echu_defaut() == mois(-1)

@pytest.mark.parametrize('variante', VARIANTES)
@pytest.mark.parametrize('nom', sorted(ATTENDU))
def test_m1_m2_appele_encaisse_et_reste_sont_ceux_de_la_ventilation(app_test, db_test, nom, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, nom, variante)
    lignes = _lignes(_page(app_test, f'/flux?locataire={loc}'))
    assert set(lignes) == {mois(k) for k in ATTENDU[nom]}
    for k, (appele, encaisse, reste, statut) in ATTENDU[nom].items():
        ligne = lignes[mois(k)]
        assert ligne['appele'] == _eur(appele), (nom, variante, mois(k), 'Appelé')
        assert 'Report' not in ligne['tr'].get_text()
        assert ligne['encaisse'] == _eur(encaisse), (nom, variante, mois(k), 'Encaissé')
        assert ligne['reste'].replace(' ⚠', '').strip() == _texte_reste(nom, k, reste), (nom, variante, mois(k), 'Reste')
        assert ligne['statut'] == statut, (nom, variante, mois(k), 'Statut')

        classes = ligne['td_reste'].select_one('[data-testid="flux-reste"]')['class']
        assert (('text-danger' in classes) == (reste > 0) and ('text-body' in classes) == (reste == 0)
                and 'text-success' not in classes), (nom, variante, mois(k), classes)

@pytest.mark.parametrize('variante', VARIANTES)
@pytest.mark.parametrize('nom', sorted(ATTENDU))
def test_m2_un_seul_verdict_par_ligne_statut_et_reste_ne_se_contredisent_jamais(app_test, db_test, nom, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, nom, variante)
    for mois_ligne, ligne in _lignes(_page(app_test, f'/flux?locataire={loc}')).items():
        reste_nul = _reste_du(ligne['reste']) == 0
        if ligne['statut'] in ('Soldé', 'Trop-perçu'):
            assert reste_nul, (nom, variante, mois_ligne, ligne['statut'], ligne['reste'])
        else:
            assert not reste_nul, (nom, variante, mois_ligne, ligne['statut'], ligne['reste'])

LIBELLE_RESTITUTION = 'Somme à restituer par le locataire (remboursement au-delà de son crédit)'

def test_m2_un_seul_libelle_de_restitution_dans_le_code():
    """Documentation retirée de la version publique."""
    occurrences, inverses = {}, []
    for dossier in ('db', 'routes', 'services', 'templates'):
        for chemin in (APP / dossier).rglob('*'):
            if chemin.is_file() and chemin.suffix in ('.py', '.html'):
                texte = chemin.read_bytes().decode('utf-8', errors='replace')
                if 'À restituer au locataire' in texte:
                    inverses.append(chemin.name)
                if LIBELLE_RESTITUTION in texte:
                    occurrences[chemin.name] = texte.count(LIBELLE_RESTITUTION)
    assert inverses == []
    assert occurrences == {'_montants_flux.html': 1}

def _titre(cellule):
    return re.sub(r'[\xa0 ]', ' ', cellule.select_one('[data-testid="flux-reste"]').get('title', ''))

@pytest.mark.parametrize('variante', VARIANTES)
def test_m2_les_infobulles_du_reste_disent_la_nature_de_la_ligne(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    lignes = _lignes(_page(app_test, f'/flux?locataire={_poser(db_test, "F", variante)}'))

    assert _titre(lignes[mois(-2)]['td_reste']) == LIBELLE_RESTITUTION and lignes[mois(-2)]['statut'] == 'À restituer'
    assert _titre(lignes[mois(-3)]['td_reste']) == ''

@pytest.mark.parametrize('variante', VARIANTES)
def test_m2_infobulle_du_reste_du(app_test, db_test, variante):
    lignes = _lignes(_page(app_test, f'/flux?locataire={_poser(db_test, "S-inv", variante)}'))
    assert _titre(lignes[mois(-1)]['td_reste']) == 'Reste dû sur ce mois'

def test_m2_infobulle_de_la_ligne_avant_reprise(app_test, db_test):
    lignes = _lignes(_page(app_test, f'/flux?locataire={_poser(db_test, "REPRISE", "juste")}'))
    for k in (-2, -3):
        assert _titre(lignes[mois(k)]['td_reste']).startswith('Avant le point de reprise : aucun reste n’est calculé')

def test_m2_le_reste_n_est_pas_le_reste_cumule(app_test, db_test):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, 'B1', 'juste')
    cumul = {m.mois: vl.reste_du_a_ce_jour(ventiler_chaine_locataire(loc), m.id_transaction)
             for m in ventiler_chaine_locataire(loc).mois}
    assert cumul[mois(1)] == 3 * P and cumul[mois(-1)] == P
    assert _lignes(_page(app_test, f'/flux?locataire={loc}'))[mois(1)]['reste'].replace(' ⚠', '').strip() == _eur(P)

def test_m2_le_reste_n_est_pas_le_solde_du_compte(app_test, db_test):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, 'S-inv', 'juste')
    sept = [m for m in ventiler_chaine_locataire(loc).mois if m.mois == mois(-2)][0]
    assert sept.solde_apres == 99262 and sept.reste == 0
    assert _lignes(_page(app_test, f'/flux?locataire={loc}'))[mois(-2)]['reste'].replace(' ⚠', '').strip() == _eur(0)

INFOBULLES = {

    ('S-inv', -1): ('1 500,00 €', "Imputé sur ce loyer : 507,38 € ; sur d'autres mois ou l'arriéré d'ouverture : 992,62 €"),
    ('S-inv', -2): ('0,00 €', 'Payé par le crédit du compte : 646,31 €'),
    ('S-inv', -3): ('300,00 €', 'Imputé sur ce loyer : 646,31 € ; dont payé par le crédit du compte : 346,31 €'),
    ('H', -1): ('500,00 €', "Imputé sur ce loyer : 0,00 € ; sur d'autres mois ou l'arriéré d'ouverture : 500,00 €"),
    ('D', -1): ('0,00 €', 'Payé par le crédit du compte : 646,31 €'),
}

@pytest.mark.parametrize('variante', VARIANTES)
@pytest.mark.parametrize('nom,k', [('S-inv', -1), ('S-inv', -2), ('S-inv', -3), ('H', -1), ('D', -1)])
def test_m3_l_encaisse_dit_en_chiffres_la_part_imputee_sur_ce_loyer(app_test, db_test, nom, k, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, nom, variante)
    cellule = _lignes(_page(app_test, f'/flux?locataire={loc}'))[mois(k)]['td_encaisse'].select_one('[data-testid="flux-encaisse"]')
    encaisse, texte = INFOBULLES[(nom, k)]
    assert _txt(cellule) == encaisse
    titre, aria = (re.sub(r'[\xa0 ]', ' ', cellule.get(a, '<absent>')) for a in ('title', 'aria-label'))
    assert titre == texte
    assert aria == f'Encaissé {encaisse}. {texte}'

@pytest.mark.parametrize('variante', VARIANTES)
def test_m3_sans_ecart_pas_d_infobulle(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    _DB['db'] = db_test
    _gen('locX', (-2, -1))
    s0 = _cache(db_test, 'locX')
    _payer('locX', mois(-2), P)
    _payer('locX', mois(-1), P)
    if variante == 'perime':
        _planter(db_test, s0)
    for ligne in _lignes(_page(app_test, '/flux?locataire=locX')).values():
        cellule = ligne['td_encaisse'].select_one('[data-testid="flux-encaisse"]')
        assert _txt(cellule) == _eur(P) and not cellule.has_attr('title') and not cellule.has_attr('aria-label')

@pytest.mark.parametrize('variante', VARIANTES)
@pytest.mark.parametrize('nom', sorted(TOTAUX))
def test_m4_total_page_est_la_somme_des_trois_colonnes_affichees(app_test, db_test, nom, variante):
    loc = _poser(db_test, nom, variante)
    page = _page(app_test, f'/flux?locataire={loc}')
    appele, encaisse, reste = TOTAUX[nom]
    total = _total_page(page)
    assert (total['appele'], total['encaisse'], total['reste']) == (_eur(appele), _eur(encaisse), _eur(reste)), (nom, variante)
    lignes = _lignes(page)
    assert total['libelle'] == f'Total page ({len(lignes)} / {len(lignes)} lignes)'
    assert total['reste'] == _eur(sum(_reste_du(l['reste']) for l in lignes.values()))

@pytest.mark.parametrize('variante', VARIANTES)
@pytest.mark.parametrize('nom', sorted(TOTAUX))
def test_m5_kpi_sont_les_sommes_du_perimetre_sur_la_ventilation(app_test, db_test, nom, variante):
    loc = _poser(db_test, nom, variante)
    kpi = _kpi(_page(app_test, f'/flux?locataire={loc}'))
    appele, encaisse, reste = TOTAUX[nom]
    reste += OUVERTURE_NON_COUVERTE.get(nom, 0)
    assert kpi['Flux'] == str(len(ATTENDU[nom]))
    assert (kpi['Appelé'], kpi['Encaissé'], kpi['Reste dû']) == (_eur(appele), _eur(encaisse), _eur(reste)), (nom, variante)
    assert 'Dû' not in kpi

def _solde_global(page):
    lignes = [tr for tr in page.select('table.table-hover tbody tr') if 'SOLDE GLOBAL' in tr.get_text()]
    assert len(lignes) == 1
    return lignes[0].find_all('td', recursive=False)

@pytest.mark.parametrize('variante', VARIANTES)
@pytest.mark.parametrize('nom,solde_global', [('H', 'Arriéré 1 146,31 €'), ('H2', 'Arriéré 1 792,62 €'), ('S-inv', 'Arriéré 138,93 €'), ('F', 'Arriéré 100,00 €')])
def test_mb_le_kpi_reste_du_est_le_solde_global_sans_filtre_de_periode(app_test, db_test, nom, solde_global, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, nom, variante)
    page = _page(app_test, f'/flux?locataire={loc}')
    assert _txt(_solde_global(page)[6]) == solde_global
    carte = page.select_one('[data-testid="flux-kpi-reste"]')
    assert _txt(carte) == solde_global.replace('Arriéré ', '')
    ouverture = OUVERTURE_NON_COUVERTE.get(nom, 0)
    titre = re.sub(r'[\xa0 ]', ' ', carte.get('title', '<absent>'))
    aria = re.sub(r'[\xa0 ]', ' ', carte.get('aria-label', '<absent>'))
    assert titre == f'dont arriéré d\'ouverture non couvert : {_eur(ouverture)}'
    assert aria == f'Reste dû {solde_global.replace("Arriéré ", "")}, {titre}'

@pytest.mark.parametrize('variante', VARIANTES)
def test_mb_avec_un_filtre_de_mois_le_kpi_ne_compte_que_les_mois_affiches(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, 'H', variante)
    for filtre in (f'mois_debut={mois(-1)}', f'mois_fin={mois(-1)}', f'mois_debut={mois(-1)}&mois_fin={mois(-1)}'):
        page = _page(app_test, f'/flux?locataire={loc}&{filtre}')
        carte = page.select_one('[data-testid="flux-kpi-reste"]')
        assert _txt(carte) == _eur(64631), filtre
        assert carte.get('title', '<absent>') == 'mois affichés seulement', filtre
        assert re.sub(r'[\xa0 ]', ' ', carte.get('aria-label', '<absent>')) == f'Reste dû {_eur(64631)}, mois affichés seulement', filtre
        assert _txt(_solde_global(page)[6]) == 'Arriéré 1 146,31 €'

@pytest.mark.parametrize('variante', VARIANTES)
def test_mb_les_lignes_d_avant_la_reprise_n_apportent_pas_l_arriere_d_ouverture(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, 'RO', variante)
    complet = _kpi(_page(app_test, f'/flux?locataire={loc}'))
    v = ventiler_chaine_locataire(loc)
    assert v.reste_ouverture == 50000
    assert complet['Reste dû'] == _eur(sum(m.reste for m in v.mois) + 50000)
    filtre = _page(app_test, f'/flux?locataire={loc}&statut=Avant+reprise')
    assert _kpi(filtre)['Reste dû'] == _eur(0) and len(_lignes(filtre)) == 2
    assert _txt(_solde_global(_page(app_test, f'/flux?locataire={loc}'))[6]) == 'Arriéré ' + complet['Reste dû']

def _titre_kpi(page):
    return re.sub(r'[\xa0 ]', ' ', page.select_one('[data-testid="flux-kpi-reste"]').get('title', '<absent>'))

@pytest.mark.parametrize('variante', VARIANTES)
@pytest.mark.parametrize('nom', sorted(SEMIS))
def test_n1_invariant_le_kpi_sans_filtre_est_l_arriere_de_la_solde_globale(app_test, db_test, nom, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, nom, variante)
    page = _page(app_test, f'/flux?locataire={loc}')
    solde = [tr for tr in page.select('table.table-hover tbody tr') if 'SOLDE GLOBAL' in tr.get_text()]
    attendu = _eur(0)
    if solde:
        texte = _txt(solde[0].find_all('td', recursive=False)[6])
        assert texte.startswith(('Arriéré ', 'Crédit ')), texte
        attendu = texte[len('Arriéré '):] if texte.startswith('Arriéré ') else _eur(0)
    assert _kpi(page)['Reste dû'] == attendu, (nom, variante)

def _seed_ouverture_sans_flux(db, loc='locN', ouverture=50000, statut=None):
    """Documentation retirée de la version publique."""
    _DB['db'] = db
    _seed_loc(loc, ouverture)
    if statut:
        _sql(db, "UPDATE locataires SET statut_locataire=? WHERE id_locataire=?", (statut, loc))
    _recaler(loc)

@pytest.mark.parametrize('variante', VARIANTES)
def test_n1_un_solde_d_ouverture_sans_aucun_flux_est_dans_le_kpi(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    _seed_ouverture_sans_flux(db_test)
    page = _page(app_test, '/flux?locataire=locN')
    assert _lignes(page) == {} and _kpi(page)['Reste dû'] == _eur(50000)
    assert _txt(_solde_global(page)[6]) == 'Arriéré ' + _eur(50000)
    assert _titre_kpi(page) == f"dont arriéré d'ouverture non couvert : {_eur(50000)}"

@pytest.mark.parametrize('variante', VARIANTES)
def test_n1_toutes_les_lignes_d_avant_la_reprise_l_arriere_est_dans_le_kpi(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    _DB['db'] = db_test
    _gen('locT', (-3, -2), ouverture=50000)
    s0 = _cache(db_test, 'locT')
    _sql(db_test, "UPDATE locataires SET mois_reprise=? WHERE id_locataire=?", (mois(-1), 'locT'))
    _recaler('locT')
    if variante == 'perime':
        _planter(db_test, s0)
    page = _page(app_test, '/flux?locataire=locT')
    assert {l['statut'] for l in _lignes(page).values()} == {'Avant reprise'}
    assert _kpi(page)['Reste dû'] == _eur(50000) and _txt(_solde_global(page)[6]) == 'Arriéré ' + _eur(50000)
    assert _titre_kpi(page) == f"dont arriéré d'ouverture non couvert : {_eur(50000)}"

@pytest.mark.parametrize('variante', VARIANTES)
def test_n1_un_locataire_parti_qui_doit_encore_son_arriere_compte(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    _seed_ouverture_sans_flux(db_test, statut='Sorti')
    for url in ('/flux?locataire=locN', '/flux?bien=bien_locN', '/flux?societe=soc_ca11'):
        assert _kpi(_page(app_test, url))['Reste dû'] == _eur(50000), url

def test_n1_un_locataire_archive_qui_doit_encore_son_arriere_compte(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_ouverture_sans_flux(db_test)
    _sql(db_test, "UPDATE locataires SET archive=1 WHERE id_locataire='locN'")
    page = _page(app_test, '/flux?locataire=locN')
    assert _txt(_solde_global(page)[6]) == 'Arriéré ' + _eur(50000) and _kpi(page)['Reste dû'] == _eur(50000)
    assert _kpi(_page(app_test, '/flux?societe=soc_ca11'))['Reste dû'] == _eur(50000)

@pytest.mark.parametrize('variante', VARIANTES)
def test_n1_le_perimetre_est_celui_des_filtres_locataire_bien_societe(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    loc_h = _poser(db_test, 'H', variante)
    _seed_loc('locN', 50000)
    _recaler('locN')

    _sql(db_test, "INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_autre', 'SCI Autre', 0)")
    _sql(db_test, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) VALUES ('bien_autre', 'soc_autre', '2 rue du Modèle, 99999 Ville-Exemple', 30.0, 0)")
    _sql(db_test, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, loyer_hc_bail, "
                  "charges_bail, solde_ouverture) VALUES ('locAutre', 'Locataire Autre', 'bien_autre', '2024-01-01', 'Actif', 60000, 4631, 30000)")
    _recaler('locAutre')
    assert _kpi(_page(app_test, '/flux?societe=soc_autre'))['Reste dû'] == _eur(30000)
    assert _kpi(_page(app_test, '/flux'))['Reste dû'] == _eur(64631 + 50000 + 50000 + 30000)
    assert _kpi(_page(app_test, '/flux?societe=soc_ca11'))['Reste dû'] == _eur(64631 + 50000 + 50000)
    assert _kpi(_page(app_test, '/flux?bien=bien_locN'))['Reste dû'] == _eur(50000)
    assert _kpi(_page(app_test, f'/flux?bien=bien_{loc_h}'))['Reste dû'] == _eur(64631 + 50000)
    assert _kpi(_page(app_test, f'/flux?locataire={loc_h}'))['Reste dû'] == _eur(64631 + 50000)

@pytest.mark.parametrize('variante', VARIANTES)
def test_n1_plusieurs_lignes_d_un_meme_locataire_l_arriere_est_compte_une_fois(app_test, db_test, variante):
    loc = _poser(db_test, 'H2', variante)
    assert _kpi(_page(app_test, f'/flux?locataire={loc}'))['Reste dû'] == _eur(2 * 64631 + 50000)
    assert _kpi(_page(app_test, '/flux'))['Reste dû'] == _eur(2 * 64631 + 50000)

@pytest.mark.parametrize('variante', VARIANTES)
def test_n2_avec_un_filtre_de_statut_le_kpi_ne_compte_que_les_lignes_affichees(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    _DB['db'] = db_test
    _gen('locS', (-1,), ouverture=100000)
    s0 = _cache(db_test, 'locS')
    _sql(db_test, "UPDATE flux_financiers SET loyer_hc_appele=0, charges_appelees=0 WHERE id_transaction=?", (_tx(mois(-1), 'locS'),))
    _recaler('locS')
    if variante == 'perime':
        _planter(db_test, s0)
    sans = _page(app_test, '/flux?locataire=locS')
    assert _kpi(sans)['Reste dû'] == _eur(100000) and _txt(_solde_global(sans)[6]) == 'Arriéré ' + _eur(100000)
    for url in ('/flux?locataire=locS&statut=Soldé', '/flux?locataire=locS&statut=Soldé&mois_debut=' + mois(-1)):
        filtre = _page(app_test, url)
        assert {l['statut'] for l in _lignes(filtre).values()} == {'Soldé'} and _kpi(filtre)['Reste dû'] == _eur(0), url
        carte = filtre.select_one('[data-testid="flux-kpi-reste"]')
        assert _titre_kpi(filtre) == 'lignes affichées seulement'
        assert re.sub(r'[\xa0 ]', ' ', carte.get('aria-label', '<absent>')) == f'Reste dû {_eur(0)}, lignes affichées seulement', url

    assert _titre_kpi(_page(app_test, '/flux?locataire=locS&mois_debut=' + mois(-1))) == 'mois affichés seulement'

def test_mb_une_seule_source_pour_l_arriere_d_ouverture():
    """Documentation retirée de la version publique."""
    source = inspect.getsource(entites.reste_ouverture_du_perimetre)
    assert "ventilation.reste_ouverture" in source and "solde_ouverture" not in source
    assert "solde_ouverture" not in inspect.getsource(entites.synthese_flux_derives)
    import routes.flux as routes_flux
    assert "reste_ouverture_du_perimetre(" in inspect.getsource(routes_flux.flux_liste)

@pytest.mark.parametrize('variante', VARIANTES)
def test_m4_m5_l_etat_reel_a_un_reste_nul_et_le_total_n_est_pas_le_cache(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, 'REEL', variante)
    page = _page(app_test, f'/flux?locataire={loc}')
    assert all(l['reste'] == f'+ {_eur(EXCES)} trop-perçu' and l['statut'] == 'Trop-perçu' for l in _lignes(page).values())
    assert _total_page(page)['reste'] == _eur(0) and _kpi(page)['Reste dû'] == _eur(0)

def _seed_reprise_page(client, db, variante):
    loc = _poser(db, 'REPRISE', variante)
    return loc, _page(client, f'/flux?locataire={loc}')

@pytest.mark.parametrize('variante', VARIANTES)
def test_m5_avant_reprise_est_affiche_etiquete_et_compte_a_part(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    loc, page = _seed_reprise_page(app_test, db_test, variante)
    lignes = _lignes(page)
    assert list(lignes) == [mois(0), mois(-1), mois(-2), mois(-3)]
    for k, encaisse in ((-2, 30000), (-3, 64631)):
        ligne = lignes[mois(k)]
        assert ligne['statut'] == 'Avant reprise' and ligne['reste'] == '–'
        assert ligne['appele'] == _eur(P) and ligne['encaisse'] == _eur(encaisse)
    assert (lignes[mois(0)]['reste'].replace(' ⚠', ''), lignes[mois(-1)]['reste'].replace(' ⚠', '')) == (_eur(64631), _eur(32759))

    kpi = _kpi(page)
    assert kpi == {'Flux': '2', 'Appelé': _eur(2 * P), 'Encaissé': _eur(0), 'Reste dû': _eur(64631 + 32759), 'À traiter': '1'}
    dont = _txt(page.select_one('[data-testid="flux-dont-avant-reprise-kpi"]'))
    assert dont == f'dont avant reprise : 2 flux · Appelé {_eur(2 * P)} · Encaissé {_eur(94631)}'
    total = _total_page(page)
    assert (total['appele'], total['encaisse'], total['reste']) == (_eur(2 * P), _eur(0), _eur(64631 + 32759))
    assert total['libelle'] == 'Total page (4 / 4 lignes, dont 2 avant reprise)'
    assert _txt(page.select_one('[data-testid="flux-total-page-dont-avant-reprise"]')) == dont

def test_m5_sans_avant_reprise_pas_de_ligne_dont(app_test, db_test):
    loc = _poser(db_test, 'S-inv', 'juste')
    page = _page(app_test, f'/flux?locataire={loc}')
    assert page.select_one('[data-testid="flux-dont-avant-reprise-kpi"]') is None
    assert page.select_one('[data-testid="flux-total-page-dont-avant-reprise"]') is None

@pytest.mark.parametrize('variante', VARIANTES)
def test_m5_le_filtre_de_statut_avant_reprise_ne_compte_rien_dans_les_kpi(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, 'REPRISE', variante)
    page = _page(app_test, f'/flux?locataire={loc}&statut=Avant+reprise')
    assert list(_lignes(page)) == [mois(-2), mois(-3)]
    assert _kpi(page) == {'Flux': '0', 'Appelé': _eur(0), 'Encaissé': _eur(0), 'Reste dû': _eur(0), 'À traiter': '0'}
    assert _txt(page.select_one('[data-testid="flux-dont-avant-reprise-kpi"]')).startswith('dont avant reprise : 2 flux')

def test_m5_carte_interne_resume_et_dont_avant_reprise(app_test, db_test):
    loc = _poser(db_test, 'REPRISE', 'juste')
    page = _page(app_test, f'/flux?locataire={loc}&carte_interne=1')
    assert _txt(page.select_one('[data-testid="flux-resume-contextuel"]')) == \
        f'2 flux · Appelé {_eur(2 * P)} · Encaissé {_eur(0)} · Reste {_eur(64631 + 32759)} · 1 à traiter'
    assert _txt(page.select_one('[data-testid="flux-dont-avant-reprise-kpi"]')).startswith('dont avant reprise : 2 flux')

@pytest.mark.parametrize('variante', VARIANTES)
@pytest.mark.parametrize('nom', ['S-inv', 'B1', 'C'])
def test_carte_interne_table_contextuelle_dit_les_memes_trois_montants(app_test, db_test, nom, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, nom, variante)
    page = _page(app_test, f'/flux?locataire={loc}&carte_interne=1')
    cellules = {}
    for tr in page.select('[data-testid="flux-table-contextuelle"] tbody tr'):
        cellules[_txt(tr.select_one('.ux-flux-mois')).replace('Mois', '').strip()] = [
            _txt(td).replace('Appelé', '').replace('Encaissé', '').replace('Reste', '').strip() for td in tr.select('.ux-flux-montant')]
    for k, (appele, encaisse, reste, _) in ATTENDU[nom].items():
        assert cellules[mois(k)] == [_eur(appele), _eur(encaisse), _eur(reste)], (nom, variante, mois(k))

def _ordre(client, url):
    return [m for m in _lignes(_page(client, url))]

@pytest.mark.parametrize('variante', VARIANTES)
def test_m6_tri_par_montant_sur_la_valeur_affichee(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, 'C', variante)
    base = f'/flux?locataire={loc}'
    assert _ordre(app_test, base + '&tri=appele&ordre=DESC') == [mois(-3), mois(-2)]
    assert _ordre(app_test, base + '&tri=appele&ordre=ASC') == [mois(-2), mois(-3)]
    assert _ordre(app_test, base + '&tri=reste&ordre=DESC') == [mois(-3), mois(-2)]
    assert _ordre(app_test, base + '&tri=reste&ordre=ASC') == [mois(-2), mois(-3)]
    assert _ordre(app_test, base + '&tri=encaisse&ordre=DESC') == [mois(-2), mois(-3)]

@pytest.mark.parametrize('variante', VARIANTES)
def test_m6_tri_encaisse_et_reste_de_s_inv(app_test, db_test, variante):
    loc = _poser(db_test, 'S-inv', variante)
    base = f'/flux?locataire={loc}'
    assert _ordre(app_test, base + '&tri=encaisse&ordre=DESC') == [mois(-1), mois(-3), mois(-2)]
    assert _ordre(app_test, base + '&tri=encaisse&ordre=ASC') == [mois(-2), mois(-3), mois(-1)]
    assert _ordre(app_test, base + '&tri=reste&ordre=DESC')[0] == mois(-1)
    assert _ordre(app_test, base + '&tri=reste&ordre=ASC')[-1] == mois(-1)

@pytest.mark.parametrize('variante', VARIANTES)
def test_m6_anciennes_cles_d_url_traduites(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, 'C', variante)
    base = f'/flux?locataire={loc}'
    assert _ordre(app_test, base + '&tri=total_appele&ordre=ASC') == _ordre(app_test, base + '&tri=appele&ordre=ASC') == [mois(-2), mois(-3)]
    assert _ordre(app_test, base + '&tri=solde_comptable&ordre=ASC') == _ordre(app_test, base + '&tri=reste&ordre=ASC') == [mois(-2), mois(-3)]
    assert _ordre(app_test, base + '&tri=total_encaisse_reel&ordre=DESC') == _ordre(app_test, base + '&tri=encaisse&ordre=DESC')
    assert _ordre(app_test, base + '&tri=nimporte') == _ordre(app_test, base)

@pytest.mark.parametrize('ordre', ('ASC', 'DESC'))
@pytest.mark.parametrize('tri', ('appele', 'encaisse', 'reste'))
def test_m6_les_lignes_avant_reprise_sont_en_fin_de_tri_par_montant(app_test, db_test, tri, ordre):
    loc = _poser(db_test, 'REPRISE', 'perime')
    ordre_lignes = _ordre(app_test, f'/flux?locataire={loc}&tri={tri}&ordre={ordre}')
    assert set(ordre_lignes[-2:]) == {mois(-2), mois(-3)} and set(ordre_lignes[:2]) == {mois(0), mois(-1)}

def test_m6_les_en_tetes_triables_sont_appele_encaisse_reste(app_test, db_test):
    loc = _poser(db_test, 'S-inv', 'juste')
    entetes = [_txt(th) for th in _page(app_test, f'/flux?locataire={loc}').select('table.table-hover thead th')]
    assert entetes[4:7] == ['Appelé', 'Encaissé', 'Reste'] and 'Solde' not in entetes
    liens = {_txt(a): a['href'] for a in _page(app_test, f'/flux?locataire={loc}').select('table.table-hover thead th a')}
    assert 'tri=appele' in liens['Appelé'] and 'tri=encaisse' in liens['Encaissé'] and 'tri=reste' in liens['Reste']

def _choix(page):
    """Documentation retirée de la version publique."""
    option = page.select_one('[data-testid="flux-filtre-avant-reprise"] option[selected]')
    return option['value'] if option is not None else '<aucune>'

def _semer_longue(db):
    """Documentation retirée de la version publique."""
    _DB['db'] = db
    _seed_loc('locL')
    c = sqlite3.connect(db)
    for i in range(72):
        m = f'{2019 + i // 12:04d}-{i % 12 + 1:02d}'
        c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
                  "total_appele, total_encaisse_reel, statut_paiement, rapproche, archive) VALUES (?, ?, 'locL', 60000, 4631, 64631, "
                  "64631, 'Soldé', 0, 0)", (_tx(m, 'locL'), m))
    c.execute("UPDATE locataires SET mois_reprise='2020-01' WHERE id_locataire='locL'")
    c.commit()
    c.close()

def test_m10_le_filtre_masquer_est_conserve_au_tri_a_la_pagination_et_au_retour(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer_longue(db_test)
    page = _page(app_test, '/flux?locataire=locL&avant_reprise=masquer')
    lignes = _lignes(page)
    assert len(lignes) == 50 and all(l['statut'] == 'Soldé' for l in lignes.values())
    assert page.select_one('[data-testid="flux-dont-avant-reprise-kpi"]') is None
    assert page.select_one('[data-testid="flux-total-page-dont-avant-reprise"]') is None
    assert _kpi(page)['Flux'] == '60' and _total_page(page)['libelle'] == 'Total page (50 / 60 lignes)'

    assert _total_page(page)['appele'] == _eur(50 * P) and _kpi(page)['Appelé'] == _eur(60 * P)

    retours = [unquote(unquote(a['href'])) for a in page.select('a[href*="retour_liste"]')]
    assert retours and all('avant_reprise=masquer' in r for r in retours)
    selection = page.select_one('[data-testid="flux-filtre-avant-reprise"] option[selected]')
    assert _choix(page) == 'masquer' and _txt(selection) == 'Masquer'
    liens_tri = [a['href'] for a in page.select('table.table-hover thead th a')]
    assert liens_tri and all('avant_reprise=masquer' in href for href in liens_tri)
    liens_pages = [a['href'] for a in page.select('nav[aria-label="Pagination"] a.page-link')]
    assert liens_pages and all('avant_reprise=masquer' in href for href in liens_pages)
    suivante = [h for h in liens_pages if 'page=2' in h][0]
    page2 = _page(app_test, suivante)
    assert len(_lignes(page2)) == 10 and _total_page(page2)['libelle'] == 'Total page (10 / 60 lignes)'
    assert _total_page(page2)['appele'] == _eur(10 * P)
    assert 'avant_reprise=masquer' in page2.select_one('nav[aria-label="Pagination"] a.page-link')['href']
    assert any('avant_reprise=masquer' in f.get('action', '') or f.select_one('input[name="avant_reprise"]') or f.select_one('select[name="avant_reprise"]')
               for f in page2.select('form'))

    complet = _page(app_test, '/flux?locataire=locL')
    assert _kpi(complet)['Flux'] == '60'
    assert _txt(complet.select_one('[data-testid="flux-dont-avant-reprise-kpi"]')) == f'dont avant reprise : 12 flux · Appelé {_eur(12 * P)} · Encaissé {_eur(12 * P)}'
    assert _choix(complet) == ''

    assert _total_page(complet)['libelle'] == 'Total page (50 / 72 lignes, dont 12 avant reprise)'
    assert _total_page(_page(app_test, '/flux?locataire=locL&page=2'))['libelle'] == 'Total page (22 / 72 lignes, dont 12 avant reprise)'

def test_m10_carte_interne_conserve_le_filtre_aux_deux_paginations(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer_longue(db_test)
    page = _page(app_test, '/flux?locataire=locL&carte_interne=1&avant_reprise=masquer')
    navs = page.select('nav[aria-label="Pagination"]')
    assert len(navs) == 2
    for nav in navs:
        liens = [a['href'] for a in nav.select('a.page-link')]
        assert liens and all('avant_reprise=masquer' in h for h in liens)

@pytest.mark.parametrize('variante', VARIANTES)
def test_m3_une_restitution_n_a_pas_d_infobulle_d_imputation(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    lignes = _lignes(_page(app_test, f'/flux?locataire={_poser(db_test, "F", variante)}'))
    cellule = lignes[mois(-2)]['td_encaisse'].select_one('[data-testid="flux-encaisse"]')
    assert _txt(cellule) == _eur(-10000) and not cellule.has_attr('title') and not cellule.has_attr('aria-label')

@pytest.mark.parametrize('variante', VARIANTES)
def test_m9_pas_d_infobulle_de_credit_sur_une_ligne_avant_reprise(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    _DB['db'] = db_test
    _gen('locQ', (-3, -2, -1, 0), ouverture=-200000)
    s0 = _cache(db_test, 'locQ')
    _sql(db_test, "UPDATE locataires SET mois_reprise=? WHERE id_locataire=?", (mois(-1), 'locQ'))
    _recaler('locQ')
    if variante == 'perime':
        _planter(db_test, s0)
    assert ventiler_chaine_locataire('locQ').credit == 200000 - 2 * P
    lignes = _lignes(_page(app_test, '/flux?locataire=locQ'))
    for k in (0, -1):
        assert lignes[mois(k)]['statut'] == 'Soldé'
        assert re.sub(r'[\xa0 ]', ' ', lignes[mois(k)]['td_statut'].select_one('span.badge').get('title', '<absent>')) == \
            f'Compte créditeur de {_eur(200000 - 2 * P)}'
    for k in (-2, -3):
        assert lignes[mois(k)]['statut'] == 'Avant reprise'
        assert not lignes[mois(k)]['td_statut'].select_one('span.badge').has_attr('title')

def test_m10_une_valeur_inconnue_du_filtre_vaut_afficher(app_test, db_test):
    _semer_longue(db_test)
    page = _page(app_test, '/flux?locataire=locL&avant_reprise=nimporte')
    assert page.select_one('[data-testid="flux-dont-avant-reprise-kpi"]') is not None
    assert _choix(page) == ''

def test_m10_masquer_puis_statut_avant_reprise_n_affiche_rien_mais_dit_pourquoi(app_test, db_test):
    loc = _poser(db_test, 'REPRISE', 'juste')
    page = _page(app_test, f'/flux?locataire={loc}&avant_reprise=masquer&statut=Avant+reprise')
    assert _lignes(page) == {} and 'Aucun résultat ne correspond aux filtres actifs' in page.get_text()
    assert 'Avant reprise: masqué' in page.get_text()

@pytest.mark.parametrize('variante', VARIANTES)
def test_m7_accueil_dit_l_appel_propre_et_l_encaisse_rattache_de_flux(app_test, db_test, variante):
    loc = _poser(db_test, 'S-inv', variante)
    page = _page(app_test, '/aujourdhui')
    lignes = {}
    for tr in page.select('tr'):
        tds = tr.find_all('td', recursive=False)
        if len(tds) == 5 and re.fullmatch(r'\d{4}-\d{2}', _txt(tds[0])):
            lignes[_txt(tds[0])] = [_txt(t) for t in tds[2:5]]
    for k, (appele, encaisse, _, statut) in ATTENDU['S-inv'].items():
        assert lignes[mois(k)] == [_eur(appele), _eur(encaisse), statut], (variante, mois(k))

@pytest.mark.parametrize('variante', VARIANTES)
@pytest.mark.parametrize('nom', ['S-inv', 'B1', 'C'])
def test_m7_fiche_portefeuille_dit_les_memes_nombres_et_le_reste(app_test, db_test, nom, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, nom, variante)
    page = _page(app_test, f'/portefeuille/locataires/{loc}?rubrique=loyers')
    lignes = {}
    for ligne in page.select('article.pat-rentrow'):
        cellules = {_txt(c.select_one('.pat-cell-label')): _txt(c).replace(_txt(c.select_one('.pat-cell-label')), '', 1).strip()
                    for c in ligne.find_all('div', recursive=False) if c.select_one('.pat-cell-label')}
        lignes[_txt(ligne.select_one('.pat-period strong'))] = (cellules, _txt(ligne.select_one('.pat-rentstatus')))
    for k, (appele, encaisse, reste, statut) in ATTENDU[nom].items():
        cellules, st = lignes[mois(k)]
        assert (cellules['Appelé'], cellules['Encaissé'], cellules['Reste'], st) == (_eur(appele), _eur(encaisse), _eur(reste), statut), (nom, variante, mois(k))

@pytest.mark.parametrize('variante', VARIANTES)
def test_m7_fiche_portefeuille_trie_en_python_sur_la_valeur_affichee(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, 'C', variante)

    def ordre(url):
        return [_txt(s) for s in _page(app_test, url).select('article.pat-rentrow .pat-period strong')]
    base = f'/portefeuille/locataires/{loc}?rubrique=loyers'
    assert ordre(base + '&tri=appele&ordre=DESC') == [mois(-3), mois(-2)] and ordre(base + '&tri=appele&ordre=ASC') == [mois(-2), mois(-3)]
    assert ordre(base + '&tri=total_appele&ordre=ASC') == [mois(-2), mois(-3)]
    assert ordre(base + '&tri=reste&ordre=DESC') == [mois(-3), mois(-2)]

def _bureau(client, loc, k):
    return _page(client, f'/espace/gestion_locative?id_societe=soc_ca11&periode={mois(k)}&id_bien=bien_{loc}&id_locataire={loc}&vue=bureau')

def _suivi(client, k):
    return _page(client, f'/espace/gestion_locative?id_societe=soc_ca11&periode={mois(k)}&vue=mois')

@pytest.mark.parametrize('variante', VARIANTES)
def test_m7_m8_bureau_septembre_solde_n_offre_pas_de_paiement_et_dit_les_memes_nombres(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, 'S-inv', variante)
    sept = _bureau(app_test, loc, -2).select_one('.eo-echeance')
    assert 'Soldé' in _txt(sept.select_one('p'))
    texte = _txt(sept)
    assert f'Appelé {_eur(P)}' in texte and f'Encaissé {_eur(0)}' in texte and f'Reste {_eur(0)}' in texte
    assert 'Report' not in texte and 'Total appelé' not in texte
    assert [a.get_text() for a in sept.select('.eo-actions a')] == ['Détail du loyer']
    octobre = _bureau(app_test, loc, -1).select_one('.eo-echeance')
    texte = _txt(octobre)
    assert 'Partiel' in _txt(octobre.select_one('p'))
    assert f'Appelé {_eur(P)}' in texte and f'Encaissé {_eur(150000)}' in texte and f'Reste {_eur(13893)}' in texte
    assert [a.get_text() for a in octobre.select('.eo-actions a')] == ['Détail du loyer', 'Enregistrer un paiement']

CARTES_SUIVI = [

    ('S-inv', -1, f'Reste dû {_eur(13893)}', True, False),
    ('S-inv', -2, _eur(0), False, True),
    ('B1', -1, f'Reste dû {_eur(P)}', True, False),
    ('B1', 0, f'Reste dû {_eur(P)}', True, False),
    ('B1', 1, f'Reste dû {_eur(P)}', True, False),
    ('D', -1, _eur(0), False, True),
    ('E', -1, _eur(129262), False, True),
    ('REEL', -3, f'+ {_eur(EXCES)} trop-perçu', False, False),
]

@pytest.mark.parametrize('variante', VARIANTES)
@pytest.mark.parametrize('nom,k,montant,bouton,solde', CARTES_SUIVI)
def test_m7_suivi_du_mois_dit_le_reste_du_mois_et_decide_le_bouton_sur_le_reste_a_ce_jour(app_test, db_test, nom, k, montant, bouton,
                                                                                         solde, variante):
    _poser(db_test, nom, variante)
    cartes = _suivi(app_test, k).select('article.eo-mois')
    assert len(cartes) == 1
    carte = cartes[0]
    assert _txt(carte.select_one('.eo-montant')) == montant
    assert bool([a for a in carte.select('a') if a.get_text() == 'Enregistrer un paiement']) == bouton
    assert bool(carte.select('.eo-paiement')) == bouton
    assert ('eo-solde' in carte['class']) == solde

@pytest.mark.parametrize('variante', VARIANTES)
def test_m9_le_credit_de_l_infobulle_est_celui_de_la_regle_du_statut(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, 'REEL', variante)
    credit = ventiler_chaine_locataire(loc).credit
    assert credit == 19284
    lignes = _lignes(_page(app_test, f'/flux?locataire={loc}'))
    assert len(lignes) == 6
    for ligne in lignes.values():
        badge = ligne['td_statut'].select_one('span.badge')
        assert ligne['statut'] == 'Trop-perçu'
        assert re.sub(r'[\xa0 ]', ' ', badge.get('title', '<absent>')) == f'Compte créditeur de {_eur(credit)}'
    assert len({m.solde_apres for m in ventiler_chaine_locataire(loc).mois}) == 6

@pytest.mark.parametrize('variante', VARIANTES)
def test_m9_sans_credit_pas_d_infobulle(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, 'NE', variante)
    assert ventiler_chaine_locataire(loc).credit == 0
    for ligne in _lignes(_page(app_test, f'/flux?locataire={loc}')).values():
        assert not ligne['td_statut'].select_one('span.badge').has_attr('title')

@pytest.mark.parametrize('variante', VARIANTES)
def test_m9_le_solde_global_dit_le_credit_du_compte(app_test, db_test, variante):
    loc = _poser(db_test, 'REEL', variante)
    page = _page(app_test, f'/flux?locataire={loc}')
    tds = _solde_global(page)

    cellule = tds[6]
    assert _txt(cellule) == 'Crédit ' + _eur(19284) and 'text-success' in cellule['class'] and '+' not in _txt(cellule)
    assert _txt(tds[7]) == 'Solde net du compte (inclut les flux listés)'

@pytest.mark.parametrize('variante', VARIANTES)
def test_ma_le_solde_global_d_un_debiteur_est_positif_rouge_et_dit_arriere(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, 'S-inv', variante)
    page = _page(app_test, f'/flux?locataire={loc}')
    cellule = _solde_global(page)[6]
    assert _txt(cellule) == 'Arriéré ' + _eur(13893) and 'text-danger' in cellule['class'] and '-' not in _txt(cellule)
    assert _lignes(page)[mois(-1)]['reste'].replace(' ⚠', '') == _eur(13893)

@pytest.mark.parametrize('variante', VARIANTES)
@pytest.mark.parametrize('nom,attendu', [
    ('S-inv', {-1: True, -2: False, -3: False}),
    ('B1', {1: True, 0: True, -1: True}),
    ('C', {-2: True, -3: True}),
])
def test_m8_flux_ne_propose_marquer_paye_que_sur_un_reste_a_ce_jour_et_le_bureau_le_meme_nombre(app_test, db_test, nom, attendu, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, nom, variante)
    flux = _lignes(_page(app_test, f'/flux?locataire={loc}'))
    marquer = {m: bool(l['tr'].select_one(f'form[action$="/{_tx(m, loc)}/marquer_paye"]')) for m, l in flux.items()}
    bureau = {mois(k): bool([a for a in _bureau(app_test, loc, k).select('.eo-echeance .eo-actions a') if a.get_text() == 'Enregistrer un paiement'])
              for k in attendu}
    assert marquer == bureau == {mois(k): v for k, v in attendu.items()}

@pytest.mark.parametrize('variante', VARIANTES)
def test_m1_le_geste_sur_un_mois_solde_dit_qu_il_porte_sur_les_mois_anterieurs(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    loc = _poser(db_test, 'C', variante)
    ligne = _lignes(_page(app_test, f'/flux?locataire={loc}'))[mois(-2)]
    assert ligne['statut'] == 'Soldé' and ligne['reste'].replace(' ⚠', '') == _eur(0)
    bouton = ligne['tr'].select_one(f'form[action$="/{_tx(mois(-2), loc)}/marquer_paye"] button')
    titre, aria = (re.sub(r'[\xa0 ]', ' ', bouton.get(a, '<absent>')) for a in ('title', 'aria-label'))
    assert titre == f'Payer le reste dû à ce jour, mois antérieurs compris : {_eur(64631)}'
    assert aria == f'Marquer comme payé : reste dû à ce jour, mois antérieurs compris, {_eur(64631)}'
    confirmation = re.sub(r'[\xa0 ]', ' ', ligne['tr'].select_one(f'form[action$="/{_tx(mois(-2), loc)}/marquer_paye"]')['onsubmit'])

    appel = re.fullmatch(r"return confirm\((.*)\)", confirmation)
    assert appel, confirmation
    phrase = json.loads(appel.group(1)).replace('\xa0', ' ').replace('\u202f', ' ')
    assert phrase == f'Marquer payé : enregistrer le reste dû à ce jour, mois antérieurs compris ({_eur(64631)}) ?'
    liens = [a for a in _bureau(app_test, loc, -2).select('.eo-echeance .eo-actions a') if a.get_text() == 'Enregistrer un paiement']
    assert len(liens) == 1, 'lien « Enregistrer un paiement » absent du Bureau'
    lien = liens[0]
    assert re.sub(r'[\xa0 ]', ' ', lien.get('title', '<absent>')) == f'Reste dû à ce jour, mois antérieurs compris : {_eur(64631)}'

@pytest.mark.parametrize('variante', VARIANTES)
def test_md_aucun_abandon_de_creance_sur_un_mois_d_avant_la_reprise(app_test, db_test, variante):
    """Documentation retirée de la version publique."""
    _DB['db'] = db_test
    _gen('locY', (-3, -2, -1, 0))
    s0 = _cache(db_test, 'locY')
    _sql(db_test, "UPDATE flux_financiers SET total_encaisse_reel=? WHERE id_locataire='locY' AND mois_facturation=?", (P - 50, mois(-3)))
    _sql(db_test, "UPDATE locataires SET mois_reprise=? WHERE id_locataire='locY'", (mois(-2),))
    _recaler('locY')
    if variante == 'perime':
        _planter(db_test, s0)
    import routes.flux as routes_flux
    avant = _lignes(_page(app_test, '/flux?locataire=locY'))[mois(-3)]
    assert avant['statut'] == 'Avant reprise' and avant['reste'] == '–'
    assert [b for b in avant['tr'].select('button.dropdown-item') if 'Solder par une remise' in b.get_text()] == []

    brute = [f for f in entites.get_flux_derives(id_locataire='locY') if f['mois_facturation'] == mois(-3)][0]
    _, rapports = routes_flux._chaines_perimees([brute])
    assert routes_flux._reste_abandonnable(brute, rapports.get('locY')) is None
    from db.loyers import _restes_abandon
    assert _restes_abandon(brute)[0] == 50

def test_abandon_de_creance_le_montant_offert_est_le_reste_affiche_quand_ils_coincident(app_test, db_test):
    """Documentation retirée de la version publique."""
    _DB['db'] = db_test
    _gen('locAb', (-2, -1))
    _payer('locAb', mois(-1), P - 50)
    _payer('locAb', mois(-2), P)
    lignes = _lignes(_page(app_test, '/flux?locataire=locAb'))
    assert lignes[mois(-1)]['reste'].replace(' ⚠', '') == _eur(50)
    bouton = [b for b in lignes[mois(-1)]['tr'].select('button.dropdown-item') if 'Solder par une remise' in b.get_text()]
    assert len(bouton) == 1 and _txt(bouton[0]) == f'Solder par une remise ({_eur(50)})'

def test_abandon_de_creance_ecart_mesure_le_montant_offert_est_celui_que_le_geste_solde(app_test, db_test):
    """Documentation retirée de la version publique."""
    _DB['db'] = db_test
    _gen('locAc', (-2, -1))
    _payer('locAc', mois(-2), P - 50)
    _payer('locAc', mois(-1), P)
    lignes = _lignes(_page(app_test, '/flux?locataire=locAc'))
    assert (lignes[mois(-2)]['reste'].replace(' ⚠', ''), lignes[mois(-1)]['reste'].replace(' ⚠', '')) == (_eur(0), _eur(50))
    boutons = {m: [_txt(b) for b in l['tr'].select('button.dropdown-item') if 'Solder par une remise' in b.get_text()] for m, l in lignes.items()}
    assert boutons == {mois(-2): [f'Solder par une remise ({_eur(50)})'], mois(-1): []}

NOMS_CACHE = re.compile(r'\b(?:total_appele|solde_comptable|report_mois_precedent)\b')
FICHIERS_DU_LOT = ('templates/flux_liste.html', 'templates/flux_table_contextuel.html', 'templates/index.html',
                   'templates/portefeuille_fiche.html', 'templates/espaces_operationnels.html', 'templates/_montants_flux.html',
                   'services/espaces_operationnels.py', 'services/portefeuille_visuel.py')

@pytest.mark.parametrize('fichier', FICHIERS_DU_LOT)
def test_structurel_aucun_ecran_du_lot_ne_cite_une_colonne_chainee(fichier):
    texte = (APP / fichier).read_text(encoding='utf-8')
    assert not NOMS_CACHE.search(texte), (fichier, NOMS_CACHE.search(texte).group(0))

def test_structurel_la_route_et_la_fonction_d_enrichissement_ne_lisent_pas_le_cache():
    import routes.flux as routes_flux
    for source in (inspect.getsource(routes_flux.flux_liste), inspect.getsource(entites.enrichir_lignes_flux),
                   inspect.getsource(entites.get_flux_derives), inspect.getsource(entites.synthese_flux_derives),
                   inspect.getsource(entites.totaux_page_flux), inspect.getsource(entites._imputation_du_mois), inspect.getsource(entites.reste_ouverture_du_perimetre)):
        assert not NOMS_CACHE.search(source), NOMS_CACHE.search(source).group(0)
    liste = inspect.getsource(routes_flux.flux_liste)
    assert 'get_flux(' not in liste and 'get_flux_synthese' not in liste and 'totaux_page_flux' in liste

ADDITION_A_LA_MAIN = re.compile(r'(?:loyer_hc_appele|loyer_hc)[^\n]{0,80}\+[^\n]{0,80}(?:charges_appelees|charges)\b'
                                r'|(?:charges_appelees|charges)\b[^\n]{0,80}\+[^\n]{0,80}(?:loyer_hc_appele|loyer_hc)'
                                r'|sum\(attribute=.(?:loyer_hc_appele|charges_appelees)')

@pytest.mark.parametrize('fichier', FICHIERS_DU_LOT)
def test_structurel_aucune_addition_loyer_plus_charges_hors_de_la_porte_unique(fichier):
    texte = (APP / fichier).read_text(encoding='utf-8')
    assert not ADDITION_A_LA_MAIN.search(texte), (fichier, ADDITION_A_LA_MAIN.search(texte).group(0))
    source = inspect.getsource(entites.enrichir_lignes_flux)
    assert 'appel_propre_flux(f)' in source and not ADDITION_A_LA_MAIN.search(source)

def test_structurel_les_ecrans_du_lot_lisent_les_champs_poses_par_la_fonction_unique():
    """Documentation retirée de la version publique."""
    champs = {'statut_affiche', 'a_traiter', 'reste_a_ce_jour', 'paiement_offert', 'document_offert', 'document_libelle', 'appel_propre',
              'encaisse_rattache', 'avant_reprise', 'reste_mois', 'reste_nature', 'credit_compte', 'imputation'}
    source = inspect.getsource(entites.enrichir_lignes_flux)
    assert all(f"f['{c}']" in source for c in champs)
    assert 'enrichir_lignes_flux' in inspect.getsource(entites.get_flux_derives)
    import services.espaces_operationnels as espaces
    assert 'enrichir_lignes_flux(flux_recents)' in (APP / 'routes' / 'dashboard.py').read_text(encoding='utf-8')
    assert 'get_flux_derives(' in (APP / 'services' / 'portefeuille_visuel.py').read_text(encoding='utf-8')
    assert 'enrichir_lignes_flux(' in inspect.getsource(espaces.construire_bureau)

def test_structurel_le_tri_par_montant_n_est_plus_en_sql():
    assert set(entites.TRIS_MONTANTS_FLUX) == {'appele', 'encaisse', 'reste'}
    assert not set(entites.TRIS_SQL_FLUX_DERIVES) & {'total_appele', 'total_encaisse_reel', 'solde_comptable', 'statut_paiement'}
    import routes.flux as routes_flux
    assert routes_flux.traduire_tri_flux('solde_comptable') == 'reste' and routes_flux.traduire_tri_flux('total_appele') == 'appele'
    assert routes_flux.traduire_tri_flux('total_encaisse_reel') == 'encaisse' and routes_flux.traduire_tri_flux('x') == 'mois_facturation'

PAGES_COUT = ['/flux', '/aujourdhui', '/espace/gestion_locative?vue=mois&periode=2026-01']

@pytest.mark.parametrize('url', PAGES_COUT)
def test_cout_une_ventilation_calculee_par_locataire_a_n_12(app_test, db_test, monkeypatch, url):
    """Documentation retirée de la version publique."""
    from tests.test_ca1_4a_ventilation_par_requete import _mesurer_page, _semer_locataires
    _semer_locataires(db_test, 0, 3)
    d3, c3, _, _ = _mesurer_page(app_test, url, monkeypatch)
    _semer_locataires(db_test, 3, 12)
    d12, c12, _, _ = _mesurer_page(app_test, url, monkeypatch)
    assert d3 >= 3 and d12 >= 12
    assert (c3, c12) == (3, 12)
