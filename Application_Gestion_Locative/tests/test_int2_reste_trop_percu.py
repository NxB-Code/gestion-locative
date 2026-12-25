"""Documentation retirée de la version publique."""
import re
import sqlite3
from urllib.parse import quote

import pytest

from db.entites import enrichir_lignes_flux, get_flux
from db.loyers import generer_flux_mensuels
from tests.test_ca1_4b2_montants_flux import _eur, _kpi, _lignes, _page, _payer, _recaler, _sql, _total_page, _tx, mois

LOYER = 60000
KS = (-4, -3, -2, -1)

LOCATAIRES = {'S4': 0, 'AV': 0, 'NE': 0, 'RE': 0, 'OU': -80000, 'O2': -10000, 'RP': -5000,
              'AR': 0, 'OD': 10000}

EXCEDENT = {
    'S4': {-4: 0, -3: 5000, -2: 0, -1: 8000},
    'AV': {-4: 10000, -3: 0, -2: 0, -1: 0},
    'NE': {-4: 5000, -3: 0, -2: 0, -1: 0},
    'RE': {-4: 0, -3: 0, -2: 0, -1: 0},
    'OU': {-4: 0, -3: 0, -2: 0, -1: 0},
    'O2': {-4: 5000, -3: 0, -2: 0, -1: 0},
    'RP': {-4: None, -3: None, -2: 2000, -1: 0},

    'AR': {-4: 0, -3: 5000, -2: 0, -1: 0},

    'OD': {-4: 5000, -3: 0, -2: 0, -1: 0},
}

def _semer(db):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('soc_i2', 'SCI I2', 0)")
    for loc, ouverture in LOCATAIRES.items():
        conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                     "VALUES (?, 'soc_i2', '1 rue I2', 40.0, 0)", (f'bien_{loc}',))
        conn.execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                     "statut_locataire, loyer_hc_bail, charges_bail, solde_ouverture, email_contact, consentement_email) "
                     "VALUES (?, 'Locataire I2', ?, '2024-01-01', 'Actif', ?, 0, ?, 'i2@example.test', 1)",
                     (loc, f'bien_{loc}', LOYER, ouverture))
    conn.commit()
    conn.close()
    for k in KS:
        generer_flux_mensuels(mois(k))
    for k, centimes in zip(KS, (60000, 65000, 60000, 68000)):
        _payer('S4', mois(k), centimes)
    _sql(db, "UPDATE flux_financiers SET loyer_hc_appele=-10000, charges_appelees=0 WHERE id_transaction=?", (_tx(mois(-4), 'AV'),))
    _recaler('AV')
    _payer('NE', mois(-4), 65000)
    _payer('RE', mois(-4), 60000)
    _sql(db, "UPDATE flux_financiers SET loyer_hc_appele=0, charges_appelees=0, total_encaisse_reel=-10000 WHERE id_transaction=?",
         (_tx(mois(-3), 'RE'),))
    _recaler('RE')
    _payer('OU', mois(-4), 60000)
    _payer('OU', mois(-3), 60000)
    _payer('O2', mois(-4), 65000)
    _sql(db, "UPDATE locataires SET mois_reprise=? WHERE id_locataire='RP'", (mois(-2),))
    _payer('RP', mois(-2), 62000)
    _recaler('RP')
    _payer('AR', mois(-3), 125000)
    _payer('OD', mois(-4), 75000)

def _n(texte):
    """Documentation retirée de la version publique."""
    return re.sub(r'[\s\xa0 ]+', ' ', texte or '').strip()

ATTENDU_S4 = {
    -4: ('0,00 €', 'Soldé', 'Compte créditeur de 130,00 €'),
    -3: ('+ 50,00 € trop-perçu', 'Trop-perçu', 'Compte créditeur de 130,00 €'),
    -2: ('0,00 €', 'Soldé', 'Compte créditeur de 130,00 €'),
    -1: ('+ 80,00 € trop-perçu', 'Trop-perçu', 'Compte créditeur de 130,00 €'),
}

def _classes(el):
    return set(el.get('class') or [])

def _titre(el):
    return None if el is None or not el.get('title') else _n(el['title'])

def _texte_reste(el):
    return '<absent>' if el is None else _n(el.get_text(' ', strip=True).replace('⚠', ''))

@pytest.mark.parametrize('loc', sorted(EXCEDENT))
def test_trop_percu_mois_est_l_excedent_ne_ce_mois_la(app_test, db_test, loc):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    lignes = enrichir_lignes_flux(get_flux(id_locataire=loc, statut=None))
    obtenu = {k: next(f for f in lignes if f['mois_facturation'] == mois(k)).get('trop_percu_mois', '<absent>') for k in KS}
    assert obtenu == EXCEDENT[loc], loc

@pytest.mark.parametrize('k', KS)
def test_ecran_flux_liste_reste_vignette_et_infobulle(app_test, db_test, k):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    ligne = _lignes(_page(app_test, '/flux?locataire=S4'))[mois(k)]
    reste = ligne['td_reste'].select_one('[data-testid="flux-reste"]')
    badge = ligne['td_statut'].select_one('.badge')
    assert (_texte_reste(reste), _n(badge.get_text()), _titre(badge)) == ATTENDU_S4[k], mois(k)
    assert not (_classes(reste) & {'text-success', 'text-danger'}), (mois(k), _classes(reste))

@pytest.mark.parametrize('k', KS)
def test_ecran_paiement_reste_et_statut(app_test, db_test, k):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    page = _page(app_test, f'/flux/{_tx(mois(k), "S4")}/paiement')
    reste = page.select_one('[data-testid="paiement-reste-mois"] [data-testid="flux-reste"]')
    statut = page.select_one('[data-testid="paiement-statut"]')
    assert (_texte_reste(reste), _n(statut.get_text()), _titre(statut)) == ATTENDU_S4[k], mois(k)
    assert not (_classes(reste) & {'text-success', 'text-danger'}), mois(k)

@pytest.mark.parametrize('k', KS)
def test_ecran_carte_interne_table_contextuelle(app_test, db_test, k):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    page = _page(app_test, '/flux?locataire=S4&carte_interne=1')
    for tr in page.select('[data-testid="flux-table-contextuelle"] tbody tr'):
        if _n(tr.select_one('.ux-flux-mois').get_text()).replace('Mois', '').strip() != mois(k):
            continue
        reste = tr.select_one('[data-testid="flux-reste"]')
        cellule = tr.select_one('.ux-flux-statut')
        vignette = next(s for s in cellule.find_all('span', recursive=False) if 'ux-cell-label' not in (s.get('class') or []))
        assert (_texte_reste(reste), _n(vignette.get_text()), _titre(vignette)) == ATTENDU_S4[k], mois(k)
        assert not (_classes(reste) & {'text-success', 'text-danger'}), mois(k)
        return
    pytest.fail(f'ligne {mois(k)} absente de la table contextuelle')

@pytest.mark.parametrize('k', KS)
def test_ecran_fiche_portefeuille_loyers(app_test, db_test, k):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    page = _page(app_test, '/portefeuille/locataires/S4?rubrique=loyers')
    for ligne in page.select('article.pat-rentrow'):
        if _n(ligne.select_one('.pat-period strong').get_text()) != mois(k):
            continue
        reste = ligne.select_one('[data-testid="flux-reste"]')
        vignette = ligne.select_one('.pat-rentstatus')
        assert (_texte_reste(reste), _n(vignette.get_text()), _titre(vignette)) == ATTENDU_S4[k], mois(k)
        assert not (_classes(reste) & {'text-success', 'text-danger'}), mois(k)
        return
    pytest.fail(f'ligne {mois(k)} absente de la fiche')

@pytest.mark.parametrize('k', KS)
def test_ecran_bureau_vignette(app_test, db_test, k):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    page = _page(app_test, f'/espace/gestion_locative?id_societe=soc_i2&periode={mois(k)}&id_bien=bien_S4&id_locataire=S4&vue=bureau')
    assert _n(page.select_one('.eo-echeance p').get_text()) == f'{mois(k)} · {ATTENDU_S4[k][1]}', mois(k)

def test_filtre_trop_percu_ne_liste_que_les_lignes_avec_un_montant(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)

    def liste(statut):
        return sorted(_lignes(_page(app_test, f'/flux?locataire=S4&statut={quote(statut)}')))
    assert liste('Trop-perçu') == [mois(-3), mois(-1)]
    assert liste('Soldé') == [mois(-4), mois(-2)]

@pytest.mark.parametrize('loc', sorted(EXCEDENT))
def test_aucune_mention_trop_percu_sans_son_montant(app_test, db_test, loc):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    lignes = enrichir_lignes_flux(get_flux(id_locataire=loc, statut=None))
    excedent = {f['mois_facturation']: f.get('trop_percu_mois') for f in lignes}
    page = _page(app_test, f'/flux?locataire={loc}')
    vus = _lignes(page)
    assert set(vus) >= {mois(k) for k in KS if EXCEDENT[loc][k] is not None}, (loc, sorted(vus))
    for m, ligne in vus.items():
        cellule = _texte_reste(ligne['td_reste'])
        if 'trop-perçu' in cellule.lower():
            assert re.fullmatch(r'\+ [\d ]+,\d\d € trop-perçu', cellule), (loc, m, cellule)
        if not excedent.get(m):
            assert 'trop-perçu' not in (cellule + ' ' + ligne['statut']).lower(), (loc, m, cellule, ligne['statut'])

def test_reste_du_inchange_rouge_et_totaux_inchanges(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    ne = _lignes(_page(app_test, '/flux?locataire=NE'))[mois(-3)]
    reste = ne['td_reste'].select_one('[data-testid="flux-reste"]')
    assert _texte_reste(reste) == _eur(55000) and 'text-danger' in _classes(reste)
    page = _page(app_test, '/flux?locataire=S4')
    assert _total_page(page)['reste'] == _eur(0)
    assert _kpi(page)['Reste dû'] == _eur(0)

@pytest.mark.parametrize('loc, attendu', [('NE', ('+ 50,00 € trop-perçu', 'Soldé')), ('AV', ('+ 100,00 € trop-perçu', 'Soldé'))])
def test_excedent_ne_puis_repris_par_un_mois_suivant(app_test, db_test, loc, attendu):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    ligne = _lignes(_page(app_test, f'/flux?locataire={loc}'))[mois(-4)]
    reste = ligne['td_reste'].select_one('[data-testid="flux-reste"]')
    assert (_texte_reste(reste), ligne['statut']) == attendu
    assert 'text-success' not in _classes(reste)

@pytest.mark.parametrize('loc, k', [('AR', -3), ('OD', -4)])
def test_ecran_mois_du_plus_x_arriere_rattrape_ou_ouverture_debitrice(app_test, db_test, loc, k):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    ligne = _lignes(_page(app_test, f'/flux?locataire={loc}'))[mois(k)]
    reste = ligne['td_reste'].select_one('[data-testid="flux-reste"]')
    assert (_texte_reste(reste), ligne['statut']) == ('+ 50,00 € trop-perçu', 'Soldé'), (loc, mois(k))
    assert 'text-danger' not in _classes(reste) and _titre(reste) is None

def test_tous_les_locataires_d_un_seul_appel_dans_les_deux_ordres(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    attendu = {(loc, mois(k)): v for loc, par_mois in EXCEDENT.items() for k, v in par_mois.items()}
    for sens in (1, -1):
        lignes = get_flux(id_societe='soc_i2', statut=None)[::sens]
        enrichir_lignes_flux(lignes)
        obtenu = {(f['id_locataire'], f['mois_facturation']): f.get('trop_percu_mois', '<absent>') for f in lignes}
        assert {c: obtenu.get(c, '<ligne absente>') for c in attendu} == attendu, sens

def test_infobulle_du_montant_est_le_credit_final(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    s4 = _lignes(_page(app_test, '/flux?locataire=S4'))[mois(-3)]['td_reste'].select_one('[data-testid="flux-reste"]')
    assert _titre(s4) == 'Compte créditeur de 130,00 €'
    ne = _lignes(_page(app_test, '/flux?locataire=NE'))[mois(-4)]['td_reste'].select_one('[data-testid="flux-reste"]')
    assert _titre(ne) is None

def _cartes_suivi(page):
    """Documentation retirée de la version publique."""
    return {_n(a.select_one('h3').get_text()): a for a in page.select('.eo-suivi article.eo-mois')}

def test_suivi_du_mois_range_les_cartes_selon_la_vignette(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    page = _page(app_test, f'/espace/gestion_locative?id_societe=soc_i2&periode={mois(-2)}&vue=mois')
    cartes = _cartes_suivi(page)
    carte = cartes['bien_S4']
    assert 'eo-solde' in _classes(carte) and 'eo-suivre' not in _classes(carte)
    assert _n(carte.select_one('.eo-pastille').get_text()) == 'Soldé'
    nb_soldes = sum('eo-solde' in _classes(c) for c in cartes.values())
    nb_a_suivre = len(cartes) - nb_soldes
    synthese = _n(page.select_one('.eo-synthese').get_text())
    assert f'✓ {nb_soldes} soldé' in synthese
    assert (f'⚠ {nb_a_suivre} à suivre' in synthese) if nb_a_suivre else ('Tout est en ordre' in synthese)

    for bien, c in cartes.items():
        assert (_n(c.select_one('.eo-pastille').get_text()) == 'Soldé') == ('eo-solde' in _classes(c)), bien

@pytest.mark.parametrize('k', KS)
def test_bureau_reste_est_la_cellule_commune_sous_la_vignette(app_test, db_test, k):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    cellule, vignette = ATTENDU_S4[k][0], ATTENDU_S4[k][1]
    bureau = _page(app_test, f'/espace/gestion_locative?id_societe=soc_i2&periode={mois(k)}&id_bien=bien_S4&id_locataire=S4&vue=bureau')
    assert _n(bureau.select_one('.eo-echeance p').get_text()).endswith(vignette)
    reste = bureau.select('.eo-echeance .eo-chiffres > div')[2]
    assert _n(reste.select_one('small').get_text()) == 'Reste'
    assert _n(reste.select_one('strong').get_text()) == cellule, mois(k)
    carte = _cartes_suivi(_page(app_test, f'/espace/gestion_locative?id_societe=soc_i2&periode={mois(k)}&vue=mois'))['bien_S4']
    if vignette == 'Trop-perçu':
        assert _n(carte.select_one('.eo-montant').get_text()) == cellule, mois(k)

def test_accueil_la_vignette_trop_percu_dit_son_montant_dans_l_infobulle(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    _sql(db_test, "UPDATE flux_financiers SET archive=1 WHERE id_locataire != 'S4'")
    page = _page(app_test, '/aujourdhui')
    vus = {}
    for tr in page.select('table.mode-clean-assets-table tbody tr'):
        tds = tr.find_all('td', recursive=False)
        if len(tds) == 5 and re.fullmatch(r'\d{4}-\d{2}', _n(tds[0].get_text())):
            badge = tds[4].select_one('.badge')
            vus[_n(tds[0].get_text())] = (_n(badge.get_text()), _titre(badge))

    assert vus == {mois(-4): ('Soldé', 'Compte créditeur de 130,00 €'), mois(-3): ('Trop-perçu', 'Compte créditeur de 130,00 €'),
                   mois(-2): ('Soldé', 'Compte créditeur de 130,00 €'), mois(-1): ('Trop-perçu', 'Compte créditeur de 130,00 €')}
    assert vus == {mois(k): (vignette, infobulle) for k, (_, vignette, infobulle) in ATTENDU_S4.items()}

def test_calcul_sur_toute_la_chaine_meme_si_la_page_est_filtree_sur_un_mois(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    lignes = _lignes(_page(app_test, f'/flux?locataire=S4&mois_debut={mois(-2)}&mois_fin={mois(-2)}'))
    assert list(lignes) == [mois(-2)]
    ligne = lignes[mois(-2)]
    reste = ligne['td_reste'].select_one('[data-testid="flux-reste"]')
    assert (_texte_reste(reste), ligne['statut']) == ('0,00 €', 'Soldé')
