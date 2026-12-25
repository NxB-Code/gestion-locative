"""Documentation retirée de la version publique."""
import inspect
import json
import os
import re
import sqlite3
import textwrap
from datetime import date, timedelta

import pytest
from bs4 import BeautifulSoup

import db.ventilation_loyers as vl
from db.entites import get_flux_derives, get_solde_locataire
from db.ventilation_loyers import (STATUT_A_RATTACHER, STATUT_ANNULE, STATUT_AVANT_REPRISE, STATUT_RESTITUTION,
                                   dernier_mois_echu_defaut, document_du_mois, est_a_traiter, reste_du_a_ce_jour,
                                   statut_derive, statut_du_flux, ventiler_paiements)

LOY, CHA = 60000, 4631
P = LOY + CHA

def mois(decalage):
    """Documentation retirée de la version publique."""
    n = date.today().year * 12 + date.today().month - 1 + decalage
    return f'{n // 12:04d}-{n % 12 + 1:02d}'

def _f(m, enc=0, loyer=LOY, charges=CHA):
    """Documentation retirée de la version publique."""
    return {'id_transaction': f'Q-{m}', 'mois_facturation': m, 'loyer_hc_appele': loyer, 'charges_appelees': charges,
            'total_encaisse_reel': enc, 'taux_tva_pdm': None, 'tva_appelee': 0}

def _statuts(flux, ouverture=0, echu=None):
    """Documentation retirée de la version publique."""
    v = ventiler_paiements(flux, ouverture)
    echu = echu or mois(-1)
    return [statut_derive(m, dernier_mois_echu=echu, credit=v.credit) for m in v.mois], v

def test_temoin_date_simulee():
    """Documentation retirée de la version publique."""
    cible = os.environ.get('CA10D_DATE')
    if not cible:
        pytest.skip("date réelle : rien à prouver")
    assert date.today().isoformat() == cible
    assert dernier_mois_echu_defaut() == mois(-1)

def test_s1_echu_non_paye_est_impaye_et_non_echu_en_attente():
    """Documentation retirée de la version publique."""
    statuts, _ = _statuts([_f(mois(-2)), _f(mois(-1)), _f(mois(0)), _f(mois(1))])
    assert statuts == ['Impayé', 'Impayé', 'En attente', 'En attente']

@pytest.mark.parametrize('echu, attendu', [
    ('2026-10', ['Impayé', 'En attente']),
    ('2026-09', ['Impayé', 'En attente']),
    ('2026-12', ['Impayé', 'Impayé']),
    ('2026-11', ['Impayé', 'En attente']),
    ('2027-01', ['Impayé', 'Impayé']),
])
def test_s10_borne_au_mois_pres_impaye_a_l_egalite_en_attente_au_mois_suivant(echu, attendu):
    """Documentation retirée de la version publique."""
    paires = {'2026-10': ('2026-10', '2026-11'), '2026-09': ('2026-09', '2026-10'), '2026-12': ('2026-11', '2026-12'),
              '2026-11': ('2026-11', '2026-12'), '2027-01': ('2026-12', '2027-01')}[echu]
    v = ventiler_paiements([_f(paires[0]), _f(paires[1])], 0)
    assert [statut_derive(m, dernier_mois_echu=echu, credit=v.credit) for m in v.mois] == attendu

def test_s10_bord_de_fin_d_annee_et_29_fevrier():
    """Documentation retirée de la version publique."""
    v = ventiler_paiements([_f('2026-12'), _f('2027-01')], 0)
    assert [statut_derive(m, dernier_mois_echu='2026-12', credit=v.credit) for m in v.mois] == ['Impayé', 'En attente']
    v = ventiler_paiements([_f('2028-02'), _f('2028-03')], 0)
    assert [statut_derive(m, dernier_mois_echu='2028-02', credit=v.credit) for m in v.mois] == ['Impayé', 'En attente']

def test_s2_part_imputee_sur_un_mois_non_echu_est_partiel():
    """Documentation retirée de la version publique."""
    statuts, v = _statuts([_f(mois(-1), P + 10000), _f(mois(0))])
    assert statuts[1] == 'Partiel'
    assert v.mois[1].impute == 10000 and v.mois[1].reste_loyer == P - 10000

def test_s2_partiel_echu_et_partiel_non_echu_sont_tous_deux_partiel():
    v = ventiler_paiements([_f(mois(-1), 30000)], 0)
    assert statut_derive(v.mois[0], dernier_mois_echu=mois(-1), credit=v.credit) == 'Partiel'
    assert statut_derive(v.mois[0], dernier_mois_echu=mois(-2), credit=v.credit) == 'Partiel'

def test_s3_restitution_seule_n_est_ni_impaye_ni_solde():
    """Documentation retirée de la version publique."""
    statuts, v = _statuts([_f(mois(-2), P), _f(mois(-1), -10000, 0, 0)])
    assert statuts == ['Soldé', STATUT_RESTITUTION]
    assert STATUT_RESTITUTION == 'À restituer'
    assert v.mois[1].reste_loyer == 0 and v.mois[1].reste_remboursement == 10000

def test_s3_le_loyer_prime_sur_la_restitution_quand_les_deux_restent():
    """Documentation retirée de la version publique."""
    statuts, v = _statuts([_f(mois(-2), -10000, 0, 0), _f(mois(-1), 5000)])
    assert statuts == [STATUT_RESTITUTION, 'Impayé']
    assert v.mois[1].reste_loyer == P and v.mois[0].reste_remboursement == 5000

def test_s4_trop_percu_exige_un_compte_createur():
    """Documentation retirée de la version publique."""
    assert _statuts([_f(mois(-1))], ouverture=-80000)[0] == ['Trop-perçu']
    assert _statuts([_f(mois(-2)), _f(mois(-1), 2 * P)])[0] == ['Soldé', 'Soldé']
    reel, v = _statuts([_f(mois(-6 + i), 67845) for i in range(6)])
    assert reel == ['Trop-perçu'] * 6 and v.credit == 19284

def test_s4_ne_m1_excedent_repris_par_le_mois_suivant_n_est_plus_un_trop_percu():
    """Documentation retirée de la version publique."""
    flux = [_f(mois(-1), P + 10000), _f(mois(0))]
    v = ventiler_paiements(flux, 0)
    assert v.credit == 0 and v.mois[0].solde_apres == -10000
    assert statut_derive(v.mois[0], dernier_mois_echu=mois(-1), credit=v.credit) == 'Soldé'
    assert document_du_mois(v, f'Q-{mois(-1)}')['statut'] == 'Soldé'

    v2 = ventiler_paiements([_f(mois(-1), P + 10000), _f(mois(0), P)], 0)
    assert v2.credit == 10000
    assert [statut_derive(m, dernier_mois_echu=mois(-1), credit=v2.credit) for m in v2.mois] == ['Trop-perçu'] * 2
    assert document_du_mois(v2, f'Q-{mois(-1)}')['statut'] == 'Trop-perçu'

def test_s4_un_mois_paye_juste_dont_le_suivant_est_sur_paye_dit_comme_sa_quittance():
    """Documentation retirée de la version publique."""
    flux = [_f(mois(-2), P), _f(mois(-1), P + 50000)]
    statuts, v = _statuts(flux)
    assert v.credit == 50000 and statuts == ['Trop-perçu', 'Trop-perçu']
    assert [document_du_mois(v, f'Q-{mois(k)}')['statut'] for k in (-2, -1)] == statuts

def test_parite_statut_derive_et_statut_du_document_sur_tirages_a_graine_fixe():
    """Documentation retirée de la version publique."""
    import random
    hasard = random.Random(20261102)
    appels = [(LOY, CHA), (LOY, CHA), (LOY, CHA), (0, 0), (-5000, 0)]
    encaisses = [0, P, P // 2, 2 * P, -P // 3, P + 7000, P + 1, P - 1, 30000, 150000]
    compares, vus = 0, {}
    for _ in range(900):
        n = hasard.randint(3, 9)
        flux = []
        for rang in range(n):
            loyer, charges = hasard.choice(appels)
            flux.append(_f(f'2026-{rang + 1:02d}', hasard.choice(encaisses), loyer, charges))
        v = ventiler_paiements(flux, hasard.choice([0, 0, 30000, -45000, 100000, -80000]))
        for m in v.mois:
            doc = document_du_mois(v, m.id_transaction)
            if doc['code'] in ('quittance', 'recu_partiel') and m.reste_remboursement == 0:
                derive = statut_derive(m, dernier_mois_echu='2026-06', credit=v.credit)
                assert derive == doc['statut'], (m, derive, doc['statut'])
                compares += 1
                vus[derive] = vus.get(derive, 0) + 1
    assert compares >= 2000, compares
    assert {'Soldé', 'Trop-perçu', 'Partiel'} <= set(vus), vus

def test_arriere_d_ouverture_non_couvert_et_borne_de_a_traiter():
    v = ventiler_paiements([_f(mois(-1))], 100000)
    assert v.reste_ouverture == 100000
    assert reste_du_a_ce_jour(v, f'Q-{mois(-1)}') == 100000 + P
    assert reste_du_a_ce_jour(v, 'inconnu') is None

@pytest.mark.parametrize('echu, attendu', [(mois(-1), True), (mois(-2), False)], ids=['mois_echu', 'mois_non_echu'])
def test_est_a_traiter_borne_au_mois_pres(echu, attendu):
    v = ventiler_paiements([_f(mois(-1))], 0)
    assert est_a_traiter(v.mois[0], dernier_mois_echu=echu) is attendu

def test_est_a_traiter_un_mois_echu_sans_reste_n_est_pas_a_traiter():
    """Documentation retirée de la version publique."""
    v = ventiler_paiements([_f(mois(-1), P)], 0)
    assert v.mois[0].reste == 0
    assert est_a_traiter(v.mois[0], dernier_mois_echu=mois(-1)) is False
    assert est_a_traiter(v.mois[0], dernier_mois_echu=mois(0)) is False

def test_est_a_traiter_une_restitution_est_toujours_exigible():
    v = ventiler_paiements([_f(mois(0), -10000, 0, 0)], 0)
    assert v.mois[0].reste_remboursement == 10000
    assert est_a_traiter(v.mois[0], dernier_mois_echu=mois(-1)) is True

def test_reste_du_a_ce_jour_est_cumule_jusqu_au_flux_inclus():
    """Documentation retirée de la version publique."""
    v = ventiler_paiements([_f(mois(-3), 30000), _f(mois(-2)), _f(mois(-1), 150000)], 0)
    assert [reste_du_a_ce_jour(v, f'Q-{mois(k)}') for k in (-3, -2, -1)] == [0, 0, 13893]
    assert [m.solde_apres for m in v.mois] == [34631, 99262, 13893]

SOC, BIEN = 'SOC-4B1', 'BIEN-4B1'

def _semer(db, loc, flux=(), ouverture=0, reprise=None, nom=None):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db)
    c.execute("PRAGMA foreign_keys = OFF")
    c.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, 'SCI 4B1', 0)", (SOC,))
    c.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
              "VALUES (?, ?, '1 rue 4B1', 40.0, 0)", (f'{BIEN}-{loc}', SOC))
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
              "statut_locataire, loyer_hc_bail, charges_bail, solde_ouverture) "
              "VALUES (?, ?, ?, '2024-01-01', 'Actif', ?, ?, ?)",
              (loc, nom or f'Loc {loc}', f'{BIEN}-{loc}', LOY, CHA, ouverture))
    for m, enc, cache, *extras in flux:
        ex = extras[0] if extras else {}
        c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                  "charges_appelees, total_appele, total_encaisse_reel, statut_paiement, rapproche, archive, "
                  "date_encaissement) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                  (ex.get('id', f'Q-{m}-{loc}'), m, loc, LOY, CHA, ex.get('total', P), enc, cache,
                   ex.get('rapproche', 0), ex.get('archive', 0), ex.get('date_enc')))
    if reprise:
        c.execute("UPDATE locataires SET mois_reprise = ? WHERE id_locataire = ?", (reprise, loc))
    c.commit()
    c.close()

def _tx(m, loc):
    return f'Q-{m}-{loc}'

def _page(app_test, url='/flux'):
    reponse = app_test.get(url)
    assert reponse.status_code == 200, url
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')

def _ligne(page, id_tr):
    lignes = [tr for tr in page.select('tbody tr') if id_tr in str(tr)]
    assert len(lignes) == 1, f'{id_tr}: {len(lignes)} ligne(s)'
    return lignes[0]

def _badge(page, id_tr):
    return _ligne(page, id_tr).select_one('td:nth-of-type(8) span.badge').get_text(strip=True)

def _formulaire(page, id_tr, geste=None):
    """Documentation retirée de la version publique."""
    trouves = []
    for form in _ligne(page, id_tr).find_all('form'):
        if form.get('action', '').endswith(f'/flux/{id_tr}/marquer_paye'):
            annule = form.find('input', {'name': 'geste', 'value': 'annuler'}) is not None
            if annule == (geste == 'annuler'):
                trouves.append(form)
    assert len(trouves) <= 1
    return trouves[0] if trouves else None

def _champs(form):
    return {i['name']: i.get('value', '') for i in form.find_all('input') if i.get('name')}

def _sql(db, requete, params=()):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    try:
        lignes = [dict(r) for r in c.execute(requete, params).fetchall()]
        c.commit()
        return lignes
    finally:
        c.close()

def test_s1_s5_loyer_echu_non_paye_est_impaye_en_rouge_malgre_un_cache_en_attente(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-A', [(mois(-2), 0, 'En attente'), (mois(0), 0, 'En attente')])
    page = _page(app_test)
    echu, courant = _tx(mois(-2), 'LOC-A'), _tx(mois(0), 'LOC-A')
    assert _badge(page, echu) == 'Impayé' and 'flux-ligne-impaye' in _ligne(page, echu)['class']
    assert _badge(page, courant) == 'En attente' and 'flux-ligne-attente' in _ligne(page, courant)['class']
    impaye = _page(app_test, '/flux?statut=Impayé')
    assert [tr for tr in impaye.select('tbody tr') if echu in str(tr)] and not [tr for tr in impaye.select('tbody tr') if courant in str(tr)]
    attente = _page(app_test, '/flux?statut=En+attente')
    assert [tr for tr in attente.select('tbody tr') if courant in str(tr)] and not [tr for tr in attente.select('tbody tr') if echu in str(tr)]

def test_s5_cache_perime_un_paiement_rattache_a_un_autre_mois_solde_les_lignes(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-S', [(mois(-3), 30000, 'Partiel'), (mois(-2), 0, 'En attente'), (mois(-1), 150000, 'Partiel')])
    page = _page(app_test)
    assert [_badge(page, _tx(mois(k), 'LOC-S')) for k in (-3, -2, -1)] == ['Soldé', 'Soldé', 'Partiel']
    assert 'flux-ligne-attente' not in _ligne(page, _tx(mois(-2), 'LOC-S')).get('class', [])
    solde = _page(app_test, '/flux?statut=Soldé')
    ids = [tx for tx in (_tx(mois(k), 'LOC-S') for k in (-3, -2, -1)) if [tr for tr in solde.select('tbody tr') if tx in str(tr)]]
    assert ids == [_tx(mois(-3), 'LOC-S'), _tx(mois(-2), 'LOC-S')]

def test_s4_ne_sur_la_page_et_sur_la_fiche_l_excedent_repris_n_est_pas_un_trop_percu(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-NE', [(mois(-1), P + 10000, 'Trop-perçu'), (mois(0), 0, 'En attente')])
    page = _page(app_test)
    assert [_badge(page, _tx(mois(k), 'LOC-NE')) for k in (-1, 0)] == ['Soldé', 'Partiel']
    statuts = {d['mois_facturation']: d['statut'] for d in get_solde_locataire('LOC-NE')['derniers_flux']}
    assert statuts == {mois(-1): 'Soldé', mois(0): 'Partiel'}
    assert get_solde_locataire('LOC-NE')['flux'][0]['statut_affiche'] == 'Soldé'

    _semer(db_test, 'LOC-NE2', [(mois(-1), P + 10000, 'Soldé'), (mois(0), P, 'Soldé')])
    page = _page(app_test)

    assert [_badge(page, _tx(mois(k), 'LOC-NE2')) for k in (-1, 0)] == ['Trop-perçu', 'Soldé']
    assert {d['statut'] for d in get_solde_locataire('LOC-NE2')['derniers_flux']} == {'Trop-perçu'}

def test_s4_etat_reel_tout_rapproche_six_trop_percu_quittance_offerte_a_traiter_zero(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import ventiler_chaine_locataire
    flux = [(mois(-6 + i), 67845, 'En attente' if i else 'Trop-perçu', {'rapproche': 1}) for i in range(6)]
    _semer(db_test, 'LOC-R', flux)
    assert ventiler_chaine_locataire('LOC-R').credit == 19284
    page = _page(app_test)
    for i in range(6):
        id_tr = _tx(mois(-6 + i), 'LOC-R')
        assert _badge(page, id_tr) == 'Trop-perçu', i
        assert _ligne(page, id_tr).select_one('a[title="Aperçu quittance"]') is not None, i
    carte = page.select_one('[data-testid="flux-a-traiter-lien"]').find_parent(class_='card')
    assert carte.select_one('.fs-4').get_text(strip=True) == '0'

def _semer_cinq_statuts(db):
    """Documentation retirée de la version publique."""
    _semer(db, 'LOC-X1', [(mois(-1), 0, 'Trop-perçu')])
    _semer(db, 'LOC-X2', [(mois(0), 0, 'Soldé')])
    _semer(db, 'LOC-X3', [(mois(-1), P, 'Partiel')])
    _semer(db, 'LOC-X4', [(mois(-1), P + 5000, 'Impayé'), (mois(0), P, 'Impayé')])
    _semer(db, 'LOC-X5', [(mois(-1), 30000, 'En attente')])

def test_s5_compteur_a_traiter_tri_par_statut_et_filtre_lisent_la_ventilation(app_test, db_test):
    _semer_cinq_statuts(db_test)
    page = _page(app_test)

    carte = page.select_one('[data-testid="flux-a-traiter-lien"]').find_parent(class_='card')
    assert carte.select_one('.fs-4').get_text(strip=True) == '2'

    asc = _page(app_test, '/flux?tri=statut_paiement&ordre=ASC&locataire=')
    badges = [tr.select_one('td:nth-of-type(8) span.badge').get_text(strip=True) for tr in asc.select('tbody tr')
              if tr.select_one('td:nth-of-type(8) span.badge')]

    assert badges == ['En attente', 'Impayé', 'Partiel', 'Soldé', 'Soldé', 'Trop-perçu']
    desc =_page(app_test, '/flux?tri=statut_paiement&ordre=DESC')
    badges = [tr.select_one('td:nth-of-type(8) span.badge').get_text(strip=True) for tr in desc.select('tbody tr')
              if tr.select_one('td:nth-of-type(8) span.badge')]
    assert badges == ['Trop-perçu', 'Soldé', 'Soldé', 'Partiel', 'Impayé', 'En attente']

def test_tri_et_filtre_par_statut_lisent_la_meme_cle_la_vignette(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.entites import filtrer_flux_par_statut
    _semer_cinq_statuts(db_test)
    for ordre in ('ASC', 'DESC'):
        triees = get_flux_derives(tri='statut_paiement', ordre=ordre)
        vignettes = [f['vignette_flux'] for f in triees]
        assert len(vignettes) == 6
        for statut in set(vignettes):
            positions = [i for i, v in enumerate(vignettes) if v == statut]
            assert positions == list(range(positions[0], positions[-1] + 1)), (ordre, statut, vignettes)
            assert [f['id_transaction'] for f in filtrer_flux_par_statut(triees, statut)] == \
                   [triees[i]['id_transaction'] for i in positions], (ordre, statut)

def test_filtre_statut_propose_toutes_les_valeurs_et_chacune_filtre(app_test, db_test):
    _semer_cinq_statuts(db_test)
    page = _page(app_test)
    options = [o['value'] for o in page.select('select[name="statut"] option')]
    assert options == [''] + list(vl.STATUTS_FILTRE_FLUX)
    assert 'Annulé' not in options

    attendu = {'En attente': 1, 'Partiel': 1, 'Impayé': 1, 'Soldé': 2, 'Trop-perçu': 1, 'Avant reprise': 0,
               'À restituer': 0, 'À rattacher': 0}
    for statut, nb in attendu.items():
        resultat = _page(app_test, '/flux?statut=' + statut)
        lignes = [tr for tr in resultat.select('tbody tr') if tr.select_one('span.badge')]
        assert len(lignes) == nb, (statut, len(lignes))
        assert all(tr.select_one('td:nth-of-type(8) span.badge').get_text(strip=True) == statut for tr in lignes)

def test_pagination_en_python_sur_le_statut_derive(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-P', [(mois(-60 + i), 0, 'En attente') for i in range(60)])
    p1 = _page(app_test, '/flux?statut=Impayé')
    p2 = _page(app_test, '/flux?statut=Impayé&page=2')
    assert len([tr for tr in p1.select('tbody tr') if tr.select_one('span.badge')]) == 50
    assert len([tr for tr in p2.select('tbody tr') if tr.select_one('span.badge')]) == 10
    assert 'Total page (10 / 60 lignes)' in re.sub(r'\s+', ' ', p2.get_text())

def test_s8_le_meme_statut_sur_tous_les_ecrans_pour_un_flux_echu_non_paye(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-8', [(mois(-2), 0, 'En attente')], nom='Locataire Huit')
    id_tr = _tx(mois(-2), 'LOC-8')
    assert _badge(_page(app_test), id_tr) == 'Impayé'
    suivi = _page(app_test, f'/espace/gestion_locative?id_societe={SOC}&periode={mois(-2)}&vue=mois')
    texte = re.sub(r'\s+', ' ', suivi.get_text())
    assert 'Locataire Huit' in texte and 'Impayé' in texte and 'En attente' not in texte.replace("En attente d", "")
    bureau = _page(app_test, f'/espace/gestion_locative?id_societe={SOC}&periode={mois(-2)}&id_bien={BIEN}-LOC-8&id_locataire=LOC-8')
    dossier = [p for p in bureau.select('.eo-echeance p') if mois(-2) in p.get_text()]
    assert dossier and 'Impayé' in dossier[0].get_text() and 'En attente' not in dossier[0].get_text()
    fiche = _page(app_test, f'/portefeuille/locataires/LOC-8?rubrique=loyers&id_societe={SOC}')
    assert 'Impayé' in fiche.get_text() and 'En attente' not in fiche.get_text()
    rapprochement = app_test.get('/rapprochement').get_data(as_text=True)
    bloc = re.search(r'id:\s*"%s".*?statut:\s*"([^"]*)"' % re.escape(id_tr), rapprochement, re.S)
    assert bloc and json.loads('"' + bloc.group(1) + '"') == 'Impayé'
    derniers = get_solde_locataire('LOC-8')['derniers_flux']
    assert [d['statut'] for d in derniers] == ['Impayé']
    assert get_solde_locataire('LOC-8')['flux'][0]['statut_affiche'] == 'Impayé'

def test_s8_tableau_de_bord_dernieres_transactions(app_test, db_test):
    _semer(db_test, 'LOC-9', [(mois(-2), 0, 'En attente')], nom='Locataire Neuf')
    page = _page(app_test, '/aujourdhui')
    ligne = [tr for tr in page.select('tr') if 'Locataire Neuf' in tr.get_text()]
    assert ligne and 'Impayé' in ligne[0].get_text()

def test_s8_suivi_du_mois_regroupe_sur_le_statut_derive(app_test, db_test):
    """Documentation retirée de la version publique."""
    from services.espaces_operationnels import regrouper_suivi_du_mois
    _semer(db_test, 'LOC-V', [(mois(-3), 30000, 'Partiel'), (mois(-2), 0, 'En attente'), (mois(-1), 150000, 'Partiel')])
    _semer(db_test, 'LOC-W', [(mois(-2), 0, 'Soldé')])
    lignes = get_flux_derives(mois_debut=mois(-2), mois_fin=mois(-2))
    groupes = regrouper_suivi_du_mois(lignes, mois(-2))
    assert sorted(l['id_locataire'] for l in groupes['soldes']) == ['LOC-V']
    assert sorted(l['id_locataire'] for l in groupes['a_suivre']) == ['LOC-W']

def test_s9_avant_reprise_est_une_etiquette_sans_geste_ni_quittance(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-AR', [(mois(-3), P, 'Soldé'), (mois(-1), 0, 'En attente')], reprise=mois(-1))
    page = _page(app_test)
    ancien, repris = _tx(mois(-3), 'LOC-AR'), _tx(mois(-1), 'LOC-AR')
    assert _badge(page, ancien) == STATUT_AVANT_REPRISE
    ligne = _ligne(page, ancien)
    assert _formulaire(page, ancien) is None and _formulaire(page, ancien, 'annuler') is None
    assert ligne.select_one('a[title="Aperçu quittance"]') is None
    assert _badge(page, repris) == 'Impayé'
    filtre = _page(app_test, '/flux?statut=' + STATUT_AVANT_REPRISE)
    assert [tr for tr in filtre.select('tbody tr') if ancien in str(tr)]
    carte = page.select_one('[data-testid="flux-a-traiter-lien"]').find_parent(class_='card')
    assert carte.select_one('.fs-4').get_text(strip=True) == '1'

def test_s9_flux_hors_ventilation_d_un_locataire_connu_est_a_rattacher_pas_solde():
    """Documentation retirée de la version publique."""
    v = ventiler_paiements([_f(mois(-1))], 0)
    fantome = {'id_transaction': 'Q-FANTOME', 'id_locataire': 'LOC-X', 'mois_facturation': mois(-1), 'archive': 0}
    assert statut_du_flux(fantome, ventilation=v) == STATUT_A_RATTACHER
    present = {'id_transaction': f'Q-{mois(-1)}', 'id_locataire': 'LOC-X', 'mois_facturation': mois(-1), 'archive': 0}
    assert statut_du_flux(present, ventilation=v) == 'Impayé'

def test_c_rapprochement_ne_lance_aucune_requete_par_ligne(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from pathlib import Path
    _semer(db_test, 'LOC-RQ', [(mois(-2), 0, 'En attente')])
    id_tr = _tx(mois(-2), 'LOC-RQ')
    v = ventiler_paiements([_f(mois(-2))], 0)
    ligne = {'id_transaction': f'Q-{mois(-2)}', 'id_locataire': 'LOC-RQ', 'mois_facturation': mois(-2), 'archive': 0}

    def interdit(*a, **k):
        raise AssertionError("relecture SQL de la ligne par statut_du_flux")
    d_origine = vl.get_db_context
    monkeypatch.setattr(vl, 'get_db_context', interdit)
    assert statut_du_flux(ligne, ventilation=v) == 'Impayé'
    monkeypatch.setattr(vl, 'get_db_context', d_origine)
    gabarit = (Path(__file__).resolve().parent.parent / 'templates' / 'rapprochement.html').read_text(encoding='utf-8')
    assert "r['flux_id_locataire']" in gabarit and "r['flux_archive']" in gabarit and "'id_locataire': f.id_locataire" not in gabarit
    from db.operations import get_flux_non_rapproches, get_releve_bancaire
    colonnes = set(get_flux_non_rapproches()[0].keys())
    assert {'id_locataire', 'archive', 'mois_facturation'} <= colonnes
    _sql(db_test, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, statut, id_transaction) "
                  "VALUES ('RB-RQ', ?, ?, 'VIR', ?, 'credit', 'Rapproché', ?)", (SOC, f'{mois(-2)}-10', P, id_tr))
    assert {'flux_id_locataire', 'flux_archive', 'flux_mois'} <= set(get_releve_bancaire('Rapproché', None)[0].keys())

def test_s9_flux_sans_locataire_archive_et_inconnu(app_test, db_test):
    c = sqlite3.connect(db_test)
    c.execute("PRAGMA foreign_keys = OFF")
    c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
              "total_appele, total_encaisse_reel, statut_paiement, rapproche, archive) "
              "VALUES ('Q-ORPH', ?, NULL, ?, ?, ?, 0, 'Soldé', 0, 0)", (mois(-2), LOY, CHA, P))
    c.commit()
    c.close()
    _semer(db_test, 'LOC-AN', [(mois(-2), 0, 'En attente', {'archive': 1})])
    assert statut_du_flux('Q-ORPH') == STATUT_A_RATTACHER
    assert statut_du_flux(_tx(mois(-2), 'LOC-AN')) == STATUT_ANNULE
    assert statut_du_flux('Q-INCONNU') == ''
    ligne = {'id_transaction': 'Q-ORPH', 'id_locataire': None, 'mois_facturation': mois(-2), 'archive': 0}
    assert statut_du_flux(ligne) == STATUT_A_RATTACHER
    page = _page(app_test, '/flux?statut=' + STATUT_A_RATTACHER)
    assert [tr for tr in page.select('tbody tr') if 'Q-ORPH' in str(tr)]

def test_parite_bouton_relancer_et_compteur_a_traiter(app_test, db_test):
    _semer_cinq_statuts(db_test)
    _semer(db_test, 'LOC-F', [(mois(-2), P, 'Soldé'), (mois(-1), -10000, 'Soldé')])
    c = sqlite3.connect(db_test)
    c.execute("UPDATE flux_financiers SET loyer_hc_appele = 0, charges_appelees = 0, total_appele = 0 "
              "WHERE id_transaction = ?", (_tx(mois(-1), 'LOC-F'),))
    c.commit()
    c.close()
    page = _page(app_test)
    derives = {f['id_transaction']: f for f in get_flux_derives()}
    assert derives[_tx(mois(-1), 'LOC-F')]['statut_affiche'] == STATUT_RESTITUTION
    offerts = {tx for tx in derives if _ligne(page, tx).select_one('[data-testid="flux-relancer"]')}
    assert offerts == {tx for tx, f in derives.items() if f['a_traiter']}
    assert len(offerts) == 3
    carte = page.select_one('[data-testid="flux-a-traiter-lien"]').find_parent(class_='card')
    assert int(carte.select_one('.fs-4').get_text(strip=True)) == len(offerts)

def test_parite_statut_document_et_statut_derive_sur_les_semis():
    """Documentation retirée de la version publique."""
    cas = {
        'S-inv': ([_f(mois(-3), 30000), _f(mois(-2)), _f(mois(-1), 150000)], 0),
        'E': ([_f(mois(-2)), _f(mois(-1), 2 * P)], 0),
        'D': ([_f(mois(-1))], -80000),
        'NE': ([_f(mois(-1), P + 10000), _f(mois(0))], 0),
        'NE2': ([_f(mois(-1), P + 10000), _f(mois(0), P)], 0),
        'reel': ([_f(mois(-6 + i), 67845) for i in range(6)], 0),
    }
    for nom, (flux, ouverture) in cas.items():
        v = ventiler_paiements(flux, ouverture)
        for m in v.mois:
            doc = document_du_mois(v, m.id_transaction)
            if doc['code'] in ('quittance', 'recu_partiel'):
                derive = statut_derive(m, dernier_mois_echu=mois(-1), credit=v.credit)
                assert derive == doc['statut'], (nom, m.mois, derive, doc['statut'])

GABARITS_S24 = ('flux_liste.html', 'flux_table_contextuel.html', 'espaces_operationnels.html', 'index.html',
                'portefeuille_fiche.html', 'rapprochement.html')
LECTURE_CACHE = re.compile(r"""(\[['"]statut_paiement['"]\]|\.statut_paiement\b|get\(\s*['"]statut_paiement['"]\s*\)|"""
                           r"""statut_cache_flux|\|\s*statut_affiche_flux\s*\}\}.*statut_paiement)""")

@pytest.mark.parametrize('gabarit', GABARITS_S24)
def test_structurel_aucune_lecture_du_cache_dans_les_gabarits_du_s24(gabarit):
    from pathlib import Path
    texte = (Path(__file__).resolve().parent.parent / 'templates' / gabarit).read_text(encoding='utf-8')
    assert not LECTURE_CACHE.search(texte), (gabarit, LECTURE_CACHE.search(texte).group(0))

def test_structurel_la_liste_et_les_gestes_ne_lisent_pas_le_cache():
    import routes.flux as routes_flux
    liste = inspect.getsource(routes_flux.flux_liste)
    assert 'get_flux_synthese' not in liste and 'statut_affiche_flux' not in liste and 'get_flux(' not in liste
    assert 'get_flux_derives' in liste and 'filtrer_flux_par_statut' in liste
    geste = inspect.getsource(routes_flux.flux_marquer_paye) + inspect.getsource(routes_flux._annuler_marquage_du_jour) \
        + inspect.getsource(routes_flux.marquage_du_jour)
    assert 'statut_paiement' not in geste and 'base_fraiche_flux' not in geste and 'total_appele' not in geste

def test_structurel_le_filtre_jinja_est_le_statut_derive_et_plus_aucun_ecran_ne_garde_le_cache():
    import app as app_module
    assert app_module.app.jinja_env.filters['statut_affiche_flux'] is vl.statut_du_flux
    from pathlib import Path
    racine = Path(__file__).resolve().parent.parent / 'templates'
    utilisateurs = sorted(p.name for p in racine.glob('*.html') if 'statut_cache_flux' in p.read_text(encoding='utf-8'))

    assert utilisateurs == []
    assert 'statut_cache_flux' not in app_module.app.jinja_env.filters

def _poster(app_test, form, **plus):
    champs = _champs(form)
    champs.update(plus)
    return app_test.post(form['action'], data=champs, follow_redirects=False)

def _alertes(app_test):
    page = _page(app_test)
    return [a.get_text(' ', strip=True) for a in page.select('.alert')]

def _etat(db, id_tr):
    return (_sql(db, "SELECT total_encaisse_reel, date_encaissement, statut_paiement FROM flux_financiers WHERE id_transaction=?", (id_tr,)),
            _sql(db, "SELECT id, montant_paye, reference_paiement FROM flux_paiements_details WHERE id_transaction=? ORDER BY id", (id_tr,)))

def test_s6_marquer_paye_enregistre_le_reste_cumule_au_centime_et_s_annule_le_jour_meme(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-M', [(mois(-2), 0, 'En attente'), (mois(-1), 0, 'En attente')])
    a, b = _tx(mois(-2), 'LOC-M'), _tx(mois(-1), 'LOC-M')
    page = _page(app_test)
    assert _champs(_formulaire(page, a))['montant_attendu'] == str(P)
    form = _formulaire(page, b)
    assert _champs(form)['montant_attendu'] == str(2 * P)
    reponse = _poster(app_test, form, date_encaissement=date.today().isoformat())
    assert reponse.status_code == 302
    _, details = _etat(db_test, b)
    assert [d['montant_paye'] for d in details] == [2 * P] and details[0]['reference_paiement'] == 'Marquer payé'
    page = _page(app_test)
    assert [_badge(page, t) for t in (a, b)] == ['Soldé', 'Soldé']
    assert _formulaire(page, a) is None and _formulaire(page, a, 'annuler') is None
    assert _formulaire(page, b) is None
    annuler = _formulaire(page, b, 'annuler')
    assert annuler is not None
    assert _sql(db_test, "SELECT COUNT(*) AS n FROM journal_audit WHERE entite_id=? AND description LIKE '%[marquer_paye_auto]%'", (b,))[0]['n'] == 1
    _poster(app_test, annuler)
    enc, details = _etat(db_test, b)
    assert details == [] and enc[0]['total_encaisse_reel'] == 0
    page = _page(app_test)
    assert [_badge(page, t) for t in (a, b)] == ['Impayé', 'Impayé']
    assert _formulaire(page, b) is not None and _formulaire(page, b, 'annuler') is None

def test_s6_mois_couvert_par_imputation_pas_de_bouton_et_post_refuse_sans_ecriture(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-C', [(mois(-3), 30000, 'Partiel'), (mois(-2), 0, 'En attente'), (mois(-1), 150000, 'Partiel')])
    couvert = _tx(mois(-2), 'LOC-C')
    page = _page(app_test)
    assert _formulaire(page, couvert) is None
    avant = _etat(db_test, couvert)
    reponse = app_test.post(f'/flux/{couvert}/marquer_paye', data={'date_encaissement': date.today().isoformat()})
    assert reponse.status_code == 302
    assert _etat(db_test, couvert) == avant
    assert _sql(db_test, "SELECT COUNT(*) AS n FROM flux_paiements_details")[0]['n'] == 0
    messages = _alertes(app_test)
    assert any('déjà couvert par les paiements imputés' in m and 'Détail paiements' in m for m in messages), messages

    assert _champs(_formulaire(page, _tx(mois(-1), 'LOC-C')))['montant_attendu'] == '13893'

def test_s6_le_post_paie_le_reste_relu_pas_le_montant_de_la_page(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-U', [(mois(-1), 0, 'En attente')])
    id_tr = _tx(mois(-1), 'LOC-U')
    form = _formulaire(_page(app_test), id_tr)
    assert _champs(form)['montant_attendu'] == str(P)
    _sql(db_test, "UPDATE flux_financiers SET total_encaisse_reel = 10000 WHERE id_transaction = ?", (id_tr,))
    avant = _etat(db_test, id_tr)
    _poster(app_test, form, date_encaissement=date.today().isoformat())
    assert _etat(db_test, id_tr) == avant
    assert any('reste dû a changé' in m and '546.31' in m for m in _alertes(app_test))
    champs = {k: v for k, v in _champs(form).items() if k != 'montant_attendu'}
    champs['date_encaissement'] = date.today().isoformat()
    app_test.post(form['action'], data=champs)
    _, details = _etat(db_test, id_tr)
    assert [d['montant_paye'] for d in details] == [P - 10000]

def test_s6_garde_serveur_sans_date_et_champ_illisible(app_test, db_test):
    _semer(db_test, 'LOC-G', [(mois(-1), 0, 'En attente')])
    id_tr = _tx(mois(-1), 'LOC-G')
    avant = _etat(db_test, id_tr)
    app_test.post(f'/flux/{id_tr}/marquer_paye', data={'date_encaissement': date.today().isoformat(), 'montant_attendu': 'abc'})
    assert _etat(db_test, id_tr) == avant
    app_test.post(f'/flux/{id_tr}/marquer_paye', data={'date_encaissement': (date.today() + timedelta(days=3)).isoformat()})
    assert _etat(db_test, id_tr) == avant
    assert any('futur' in m for m in _alertes(app_test))

def test_s6_ancien_appel_sans_date_ecrit_le_reste_sans_detail_et_s_annule(app_test, db_test):
    _semer(db_test, 'LOC-L', [(mois(-2), 0, 'En attente'), (mois(-1), 0, 'En attente')])
    b = _tx(mois(-1), 'LOC-L')
    app_test.post(f'/flux/{b}/marquer_paye', data={})
    enc, details = _etat(db_test, b)
    assert enc[0]['total_encaisse_reel'] == 2 * P and details == []
    assert enc[0]['date_encaissement'] == date.today().isoformat()
    page = _page(app_test)
    assert _formulaire(page, b, 'annuler') is not None
    _poster(app_test, _formulaire(page, b, 'annuler'))
    enc, _ = _etat(db_test, b)
    assert enc[0]['total_encaisse_reel'] == 0 and enc[0]['date_encaissement'] is None

def test_s6_un_encaissement_existant_sans_detail_refuse_l_ancien_chemin_sans_date(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-E', [(mois(-1), 10000, 'Partiel')])
    id_tr = _tx(mois(-1), 'LOC-E')
    avant = _etat(db_test, id_tr)
    app_test.post(f'/flux/{id_tr}/marquer_paye', data={})
    assert _etat(db_test, id_tr) == avant
    assert any("indiquez la date" in m for m in _alertes(app_test))

def test_s7_annuler_suit_la_trace_du_jour_pas_le_cache(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""

    monkeypatch.setitem(app_test.application.config, 'PROPAGATE_EXCEPTIONS', False)
    _semer(db_test, 'LOC-T', [(mois(-3), 0, 'En attente'), (mois(-2), 0, 'En attente')])
    _semer(db_test, 'LOC-T2', [(mois(-1), P, 'Soldé')])
    a, c = _tx(mois(-3), 'LOC-T'), _tx(mois(-1), 'LOC-T2')
    _poster(app_test, _formulaire(_page(app_test), a), date_encaissement=date.today().isoformat())
    page = _page(app_test)
    assert _formulaire(page, a, 'annuler') is not None and _formulaire(page, c, 'annuler') is None

    _sql(db_test, "UPDATE journal_audit SET date_action = date('now', 'localtime', '-1 day') WHERE entite_id = ?", (a,))
    page = _page(app_test)
    assert _formulaire(page, a, 'annuler') is None
    avant = _etat(db_test, a)
    reponse = app_test.post(f'/flux/{a}/marquer_paye', data={'geste': 'annuler'})
    assert reponse.status_code == 302 and _etat(db_test, a) == avant
    assert any('rien à annuler' in m for m in _alertes(app_test))

    avant = _etat(db_test, c)
    app_test.post(f'/flux/{c}/marquer_paye', data={'geste': 'annuler'})
    assert _etat(db_test, c) == avant

def test_s7_page_perimee_marquer_puis_annuler_deux_fois(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-D', [(mois(-1), 0, 'En attente')])
    id_tr = _tx(mois(-1), 'LOC-D')
    form = _formulaire(_page(app_test), id_tr)
    _poster(app_test, form, date_encaissement=date.today().isoformat())
    apres_marquage = _etat(db_test, id_tr)
    _poster(app_test, form, date_encaissement=date.today().isoformat())
    assert _etat(db_test, id_tr) == apres_marquage
    assert any('déjà soldé' in m for m in _alertes(app_test))
    annuler = _formulaire(_page(app_test), id_tr, 'annuler')
    _poster(app_test, annuler)
    vide = _etat(db_test, id_tr)
    _poster(app_test, annuler)
    assert _etat(db_test, id_tr) == vide and vide[1] == []

def test_s7_un_detail_saisi_par_le_bailleur_n_est_jamais_supprime_par_l_annulation(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import ajouter_paiement_detail
    _semer(db_test, 'LOC-K', [(mois(-1), 0, 'En attente')])
    id_tr = _tx(mois(-1), 'LOC-K')
    _poster(app_test, _formulaire(_page(app_test), id_tr), date_encaissement=date.today().isoformat())
    ajouter_paiement_detail(id_tr, date.today().isoformat(), 5000, 'Virement', 'REF', '', autoriser_trop_percu=True)
    assert _formulaire(_page(app_test), id_tr, 'annuler') is None
    avant = _etat(db_test, id_tr)
    app_test.post(f'/flux/{id_tr}/marquer_paye', data={'geste': 'annuler'})
    assert _etat(db_test, id_tr) == avant and len(avant[1]) == 2

def test_s7_un_seul_detail_d_une_autre_reference_n_est_pas_un_marquage_du_jour(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import ajouter_paiement_detail
    _semer(db_test, 'LOC-J', [(mois(-1), 0, 'En attente')])
    id_tr = _tx(mois(-1), 'LOC-J')
    ajouter_paiement_detail(id_tr, date.today().isoformat(), P, 'Virement', 'REF-BANQUE', '', autoriser_trop_percu=True)
    _sql(db_test, "INSERT INTO journal_audit (entite_type, entite_id, type_action, description) VALUES "
                  "('flux', ?, 'MODIFIER', ?)", (id_tr, f'[marquer_paye_auto] montant={P} trace du jour sans rapport avec ce paiement'))
    assert _formulaire(_page(app_test), id_tr, 'annuler') is None
    avant = _etat(db_test, id_tr)
    assert len(avant[1]) == 1 and avant[1][0]['reference_paiement'] == 'REF-BANQUE'
    app_test.post(f'/flux/{id_tr}/marquer_paye', data={'geste': 'annuler'})
    assert _etat(db_test, id_tr) == avant

def test_s7_un_detail_marquer_paye_parmi_plusieurs_n_est_pas_un_marquage_du_jour(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-Y', [(mois(-1), P, 'Soldé')])
    id_tr = _tx(mois(-1), 'LOC-Y')
    for jour, montant, ref in ((1, P, 'Marquer payé'), (2, 5000, 'REF-BANQUE')):
        _sql(db_test, "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, reference_paiement) "
                      "VALUES (?, ?, ?, ?)", (id_tr, f'{mois(-1)}-0{jour}', montant, ref))
    _sql(db_test, "INSERT INTO journal_audit (entite_type, entite_id, type_action, description) VALUES "
                  "('flux', ?, 'MODIFIER', ?)", (id_tr, f'[marquer_paye_auto] montant={P} trace du jour'))
    assert _formulaire(_page(app_test), id_tr, 'annuler') is None
    avant = _etat(db_test, id_tr)
    app_test.post(f'/flux/{id_tr}/marquer_paye', data={'geste': 'annuler'})
    assert _etat(db_test, id_tr) == avant and len(avant[1]) == 2

def test_s8_rapprochement_infobulle_du_flux_rapproche_dit_le_statut_derive(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-RB', [(mois(-2), 0, 'En attente')], nom='Locataire Banque')
    id_tr = _tx(mois(-2), 'LOC-RB')
    _sql(db_test, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, statut, id_transaction) "
                  "VALUES ('RB-4B1', ?, ?, 'VIR TEST', ?, 'credit', 'Rapproché', ?)", (SOC, f'{mois(-2)}-10', P, id_tr))
    page = _page(app_test, '/rapprochement?statut=Rapproché')
    badges = [a.get('data-flux-statut') for a in page.select('a[data-flux-statut]')]
    assert badges == ['Impayé'], badges

def _corriger(app_test, id_tr, id_detail, montant_euros, date_p):
    return app_test.post(f'/flux/{id_tr}/paiement/{id_detail}/corriger',
                         data={'montant': montant_euros, 'date_paiement': date_p})

def test_b1_un_paiement_corrige_apres_marquer_paye_n_est_pas_annulable(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setitem(app_test.application.config, 'PROPAGATE_EXCEPTIONS', False)
    _semer(db_test, 'LOC-B1', [(mois(-1), 0, 'En attente')])
    id_tr = _tx(mois(-1), 'LOC-B1')
    _poster(app_test, _formulaire(_page(app_test), id_tr), date_encaissement=date.today().isoformat())
    assert _formulaire(_page(app_test), id_tr, 'annuler') is not None
    detail = _etat(db_test, id_tr)[1][0]
    assert _corriger(app_test, id_tr, detail['id'], '600.00', date.today().isoformat()).status_code == 302
    enc, details = _etat(db_test, id_tr)
    assert enc[0]['total_encaisse_reel'] == 60000 and [d['montant_paye'] for d in details] == [60000]
    assert details[0]['reference_paiement'] == 'Marquer payé'
    assert _formulaire(_page(app_test), id_tr, 'annuler') is None
    avant = _etat(db_test, id_tr)
    reponse = app_test.post(f'/flux/{id_tr}/marquer_paye', data={'geste': 'annuler'})
    assert reponse.status_code == 302 and _etat(db_test, id_tr) == avant

def test_b1_un_encaisse_saisi_sans_detail_apres_marquer_paye_n_est_pas_annulable(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setitem(app_test.application.config, 'PROPAGATE_EXCEPTIONS', False)
    _semer(db_test, 'LOC-B2', [(mois(-1), 0, 'En attente')])
    id_tr = _tx(mois(-1), 'LOC-B2')
    _poster(app_test, _formulaire(_page(app_test), id_tr), date_encaissement=date.today().isoformat())
    detail = _etat(db_test, id_tr)[1][0]
    assert app_test.post(f'/flux/{id_tr}/paiement/{detail["id"]}/supprimer').status_code == 302
    _sql(db_test, "UPDATE flux_financiers SET total_encaisse_reel = 30000, date_encaissement = ? WHERE id_transaction = ?",
         (date.today().isoformat(), id_tr))
    assert _formulaire(_page(app_test), id_tr, 'annuler') is None
    avant = _etat(db_test, id_tr)
    reponse = app_test.post(f'/flux/{id_tr}/marquer_paye', data={'geste': 'annuler'})
    assert reponse.status_code == 302 and _etat(db_test, id_tr) == avant and avant[0][0]['total_encaisse_reel'] == 30000

def test_b1_sans_ecriture_au_journal_le_montant_de_la_trace_garde_encore(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setitem(app_test.application.config, 'PROPAGATE_EXCEPTIONS', False)
    _semer(db_test, 'LOC-B3', [(mois(-1), 0, 'En attente')])
    _semer(db_test, 'LOC-B4', [(mois(-1), 0, 'En attente')])
    a, b = _tx(mois(-1), 'LOC-B3'), _tx(mois(-1), 'LOC-B4')
    _poster(app_test, _formulaire(_page(app_test), a), date_encaissement=date.today().isoformat())
    app_test.post(f'/flux/{b}/marquer_paye', data={})
    page = _page(app_test)
    assert _formulaire(page, a, 'annuler') is not None and _formulaire(page, b, 'annuler') is not None
    _sql(db_test, "UPDATE flux_financiers SET total_encaisse_reel = 60000 WHERE id_transaction = ?", (a,))
    _sql(db_test, "UPDATE flux_paiements_details SET montant_paye = 60000 WHERE id_transaction = ?", (a,))
    _sql(db_test, "UPDATE flux_financiers SET total_encaisse_reel = 30000 WHERE id_transaction = ?", (b,))
    page = _page(app_test)
    assert _formulaire(page, a, 'annuler') is None and _formulaire(page, b, 'annuler') is None
    avant = (_etat(db_test, a), _etat(db_test, b))
    for id_tr in (a, b):
        assert app_test.post(f'/flux/{id_tr}/marquer_paye', data={'geste': 'annuler'}).status_code == 302
    assert (_etat(db_test, a), _etat(db_test, b)) == avant

def test_b1_une_date_corrigee_apres_marquer_paye_n_est_pas_annulable_meme_montant(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setitem(app_test.application.config, 'PROPAGATE_EXCEPTIONS', False)
    _semer(db_test, 'LOC-B5', [(mois(-1), 0, 'En attente')])
    id_tr = _tx(mois(-1), 'LOC-B5')
    _poster(app_test, _formulaire(_page(app_test), id_tr), date_encaissement=date.today().isoformat())
    assert _formulaire(_page(app_test), id_tr, 'annuler') is not None
    detail = _etat(db_test, id_tr)[1][0]
    hier = (date.today() - timedelta(days=1)).isoformat()
    assert _corriger(app_test, id_tr, detail['id'], f'{P / 100:.2f}', hier).status_code == 302
    enc, details = _etat(db_test, id_tr)
    assert enc[0]['total_encaisse_reel'] == P and [d['montant_paye'] for d in details] == [P]
    assert _formulaire(_page(app_test), id_tr, 'annuler') is None
    avant = _etat(db_test, id_tr)
    assert app_test.post(f'/flux/{id_tr}/marquer_paye', data={'geste': 'annuler'}).status_code == 302
    assert _etat(db_test, id_tr) == avant

def test_b1_un_detail_different_de_l_encaisse_n_est_pas_un_marquage_pur(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setitem(app_test.application.config, 'PROPAGATE_EXCEPTIONS', False)
    _semer(db_test, 'LOC-B6', [(mois(-1), 0, 'En attente')])
    id_tr = _tx(mois(-1), 'LOC-B6')
    _poster(app_test, _formulaire(_page(app_test), id_tr), date_encaissement=date.today().isoformat())
    assert _formulaire(_page(app_test), id_tr, 'annuler') is not None
    _sql(db_test, "UPDATE flux_paiements_details SET montant_paye = 60000 WHERE id_transaction = ?", (id_tr,))
    assert _formulaire(_page(app_test), id_tr, 'annuler') is None
    avant = _etat(db_test, id_tr)
    assert app_test.post(f'/flux/{id_tr}/marquer_paye', data={'geste': 'annuler'}).status_code == 302
    assert _etat(db_test, id_tr) == avant

def test_b1_la_trace_ecrit_le_montant_et_le_predicat_appelle_le_helper_commun():
    """Documentation retirée de la version publique."""
    import ast
    import routes.flux as routes_flux
    source = textwrap.dedent(inspect.getsource(routes_flux.marquage_du_jour))
    appels = [n.func.id for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    assert '_detail_marquer_paye_seul' in appels
    assert 'LIBELLE_MARQUER_PAYE' not in [n.id for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Name)]
    assert routes_flux._MOTIF_TRACE_MARQUAGE.search('[marquer_paye_auto] montant=64631 Marqué payé').group(1) == '64631'

def _a_le_bouton_document(page, id_tr):
    return _ligne(page, id_tr).select_one('a[title="Aperçu quittance"]') is not None

def test_m2_recu_de_versement_sur_arriere_d_ouverture_garde_son_bouton(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import ventiler_chaine_locataire
    _semer(db_test, 'LOC-RV', [(mois(-1), 50000, 'En attente')], ouverture=100000)
    id_tr = _tx(mois(-1), 'LOC-RV')
    document = document_du_mois(ventiler_chaine_locataire('LOC-RV'), id_tr)
    assert document['code'] == 'recu_versement'
    page = _page(app_test)
    assert _badge(page, id_tr) == 'Impayé' and _a_le_bouton_document(page, id_tr)

def test_m2_a_restituer_avec_une_quittance_garde_son_bouton_et_sans_document_n_en_a_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import ventiler_chaine_locataire
    c = sqlite3.connect(db_test)
    c.execute("PRAGMA foreign_keys = OFF")
    c.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, 'SCI 4B1', 0)", (SOC,))
    c.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) VALUES (?, ?, '1 rue', 40.0, 0)",
              (f'{BIEN}-LOC-RS', SOC))
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, "
              "loyer_hc_bail, charges_bail, solde_ouverture) VALUES ('LOC-RS', 'Loc RS', ?, '2024-01-01', 'Actif', ?, ?, 0)",
              (f'{BIEN}-LOC-RS', LOY, CHA))
    lignes = [(mois(-2), LOY, CHA, -4800), (mois(-1), 0, 0, P + 2400)]
    for m, loyer, charges, enc in lignes:
        c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
                  "total_appele, total_encaisse_reel, statut_paiement, rapproche, archive) VALUES (?, ?, 'LOC-RS', ?, ?, ?, ?, 'En attente', 0, 0)",
                  (_tx(m, 'LOC-RS'), m, loyer, charges, loyer + charges, enc))
    c.commit()
    c.close()
    v = ventiler_chaine_locataire('LOC-RS')
    premier, second = (_tx(mois(-2), 'LOC-RS'), _tx(mois(-1), 'LOC-RS'))
    assert statut_du_flux(premier) == STATUT_RESTITUTION and document_du_mois(v, premier)['code'] == 'quittance'
    page = _page(app_test)
    assert _a_le_bouton_document(page, premier)
    for id_tr in (premier, second):
        assert _a_le_bouton_document(page, id_tr) == (document_du_mois(v, id_tr)['code'] != 'aucun'), id_tr

    _semer(db_test, 'LOC-RF', [(mois(-2), P, 'Soldé')])
    c = sqlite3.connect(db_test)
    c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, total_appele, "
              "total_encaisse_reel, statut_paiement, rapproche, archive) VALUES (?, ?, 'LOC-RF', 0, 0, 0, -10000, 'En attente', 0, 0)",
              (_tx(mois(-1), 'LOC-RF'), mois(-1)))
    c.commit()
    c.close()
    v = ventiler_chaine_locataire('LOC-RF')
    id_tr = _tx(mois(-1), 'LOC-RF')
    assert document_du_mois(v, id_tr)['code'] == 'aucun' and statut_du_flux(id_tr) == STATUT_RESTITUTION
    assert not _a_le_bouton_document(_page(app_test), id_tr)

def test_m2_le_bouton_document_suit_le_document_sur_les_semis_de_la_specification(app_test, db_test):
    from db.ventilation_loyers import ventiler_chaine_locataire
    _semer(db_test, 'LOC-S1', [(mois(-3), 30000, 'Partiel'), (mois(-2), 0, 'En attente'), (mois(-1), 150000, 'Partiel')])
    _semer(db_test, 'LOC-S2', [(mois(-1), 0, 'En attente')])
    _semer(db_test, 'LOC-S3', [(mois(-2), 0, 'En attente'), (mois(-1), 2 * P, 'En attente')])
    page = _page(app_test)
    for loc in ('LOC-S1', 'LOC-S2', 'LOC-S3'):
        v = ventiler_chaine_locataire(loc)
        for m in v.mois:
            assert _a_le_bouton_document(page, m.id_transaction) == (document_du_mois(v, m.id_transaction)['code'] != 'aucun'), m.id_transaction

def test_m3_a_traiter_est_le_nombre_de_boutons_relancer_gestion_deleguee_et_suivi_bancaire_compris(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-N1', [(mois(-1), 0, 'En attente')])
    _semer(db_test, 'LOC-N2', [(mois(-2), 0, 'En attente')])
    _semer(db_test, 'LOC-DEL', [(mois(-1), 0, 'En attente')])
    _semer(db_test, 'LOC-BAN', [(mois(-1), 0, 'En attente')])
    _sql(db_test, "UPDATE biens SET gestion_deleguee = 1 WHERE id_bien = ?", (f'{BIEN}-LOC-DEL',))
    _sql(db_test, "UPDATE biens SET mode_suivi_override = 'suivi_bancaire' WHERE id_bien = ?", (f'{BIEN}-LOC-BAN',))
    page = _page(app_test)
    for loc in ('LOC-DEL', 'LOC-BAN'):
        id_tr = _tx(mois(-1), loc)
        assert _badge(page, id_tr) == 'Impayé' and not _ligne(page, id_tr).select('[data-testid="flux-relancer"]')
    boutons = [tr for tr in page.select('tbody tr') if tr.select('[data-testid="flux-relancer"]')]
    assert len(boutons) == 2
    carte = page.select_one('[data-testid="flux-a-traiter-lien"]').find_parent(class_='card')
    assert carte.select_one('.fs-4').get_text(strip=True) == str(len(boutons)) == '2'
    derives = {f['id_transaction']: f['a_traiter'] for f in get_flux_derives()}
    assert sorted(t for t, a_traiter in derives.items() if a_traiter) == sorted([_tx(mois(-1), 'LOC-N1'), _tx(mois(-2), 'LOC-N2')])

def test_m3_le_perimetre_de_relance_est_une_seule_definition():
    """Documentation retirée de la version publique."""
    import db.loyers as loyers
    assert '_sql_perimetre_relance()' in inspect.getsource(loyers.lister_sommes_dues)
    assert '_sql_perimetre_relance()' in inspect.getsource(loyers.ids_locataires_perimetre_relance)
    assert 'gestion_deleguee' not in inspect.getsource(loyers.lister_sommes_dues)

def test_gardes_anterieures_reprise_rapproche_archive_restent_avant(app_test, db_test):
    _semer(db_test, 'LOC-Z', [(mois(-3), 0, 'En attente'), (mois(-1), 0, 'En attente', {'rapproche': 1}),
                              (mois(-2), 0, 'En attente', {'archive': 1})], reprise=mois(-2))
    avant = _sql(db_test, "SELECT * FROM flux_financiers ORDER BY id_transaction")
    for m in (-3, -2, -1):
        app_test.post(f'/flux/{_tx(mois(m), "LOC-Z")}/marquer_paye', data={'date_encaissement': date.today().isoformat()})
        messages = ' | '.join(_alertes(app_test))

        attendu = {-3: 'point de reprise', -2: 'archivé', -1: 'rapproché'}[m]
        assert attendu in messages, (m, messages)
        app_test.post(f'/flux/{_tx(mois(m), "LOC-Z")}/marquer_paye', data={'geste': 'annuler'})
        assert attendu in ' | '.join(_alertes(app_test)), m
    assert _sql(db_test, "SELECT * FROM flux_financiers ORDER BY id_transaction") == avant
    assert _sql(db_test, "SELECT COUNT(*) AS n FROM flux_paiements_details")[0]['n'] == 0

def test_restitution_comptee_dans_le_reste_du_a_ce_jour():
    """Documentation retirée de la version publique."""
    v = ventiler_paiements([_f(mois(-2), P), _f(mois(-1), -10000, 0, 0)], 0)
    assert [reste_du_a_ce_jour(v, f'Q-{mois(k)}') for k in (-2, -1)] == [0, 10000]

def test_statut_du_flux_prend_la_borne_donnee_par_l_appelant(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-B', [(mois(0), 0, 'En attente')])
    id_tr = _tx(mois(0), 'LOC-B')
    assert statut_du_flux(id_tr) == 'En attente'
    assert statut_du_flux(id_tr, dernier_mois_echu=mois(0)) == 'Impayé'
    assert get_solde_locataire('LOC-B', pour_sortie=True)['derniers_flux'][0]['statut'] == 'Impayé'
    assert get_solde_locataire('LOC-B')['derniers_flux'][0]['statut'] == 'En attente'

def test_bouton_marquer_paye_porte_l_arriere_d_ouverture_non_couvert(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-O', [(mois(-1), 0, 'En attente')], ouverture=100000)
    form = _formulaire(_page(app_test), _tx(mois(-1), 'LOC-O'))
    assert _champs(form)['montant_attendu'] == str(100000 + P)

def test_kpi_appele_et_encaisse_sont_les_sommes_du_perimetre_filtre(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-Q', [(mois(-2), 0, 'En attente', {'total': P}), (mois(-1), 20000, 'En attente', {'total': 2 * P})])

    def kpi(url, nom):
        page = _page(app_test, url)
        textes = [re.sub(r'[\s  ]+', ' ', c.get_text(' ', strip=True)) for c in page.select('.card-body')]
        return [t for t in textes if t.startswith(nom)][0]
    assert kpi('/flux', 'Appelé') == 'Appelé 1 292,62 €' and kpi('/flux', 'Encaissé') == 'Encaissé 200,00 €'
    assert kpi('/flux?statut=Impayé', 'Appelé') == 'Appelé 646,31 €' and kpi('/flux?statut=Impayé', 'Encaissé') == 'Encaissé 200,00 €'
    assert kpi('/flux?statut=Partiel', 'Appelé') == 'Appelé 646,31 €' and kpi('/flux?statut=Partiel', 'Encaissé') == 'Encaissé 0,00 €'

def test_table_contextuelle_de_la_carte_interne_dit_le_statut_derive(app_test, db_test):
    _semer(db_test, 'LOC-CI', [(mois(-2), 0, 'En attente')])
    page = _page(app_test, '/flux?carte_interne=1&locataire=LOC-CI')
    cellule = page.select_one('[data-testid="flux-table-contextuelle"] .ux-flux-statut')
    assert cellule is not None and 'Impayé' in cellule.get_text() and 'En attente' not in cellule.get_text()

def test_marquage_du_jour_sans_detail_date_d_hier_n_est_pas_un_marquage_du_jour(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'LOC-H', [(mois(-1), 0, 'En attente')])
    id_tr = _tx(mois(-1), 'LOC-H')
    app_test.post(f'/flux/{id_tr}/marquer_paye', data={})
    assert _formulaire(_page(app_test), id_tr, 'annuler') is not None
    hier = (date.today() - timedelta(days=1)).isoformat()
    _sql(db_test, "UPDATE flux_financiers SET date_encaissement = ? WHERE id_transaction = ?", (hier, id_tr))
    assert _formulaire(_page(app_test), id_tr, 'annuler') is None
    avant = _etat(db_test, id_tr)
    app_test.post(f'/flux/{id_tr}/marquer_paye', data={'geste': 'annuler'})
    assert _etat(db_test, id_tr) == avant

def test_predicat_unique_refuse_rapproche_et_archive_meme_avec_trace_du_jour(app_test, db_test):
    """Documentation retirée de la version publique."""
    import routes.flux as routes_flux
    _semer(db_test, 'LOC-PR', [(mois(-1), P, 'Soldé', {'date_enc': date.today().isoformat()})])
    id_tr = _tx(mois(-1), 'LOC-PR')
    _sql(db_test, "INSERT INTO journal_audit (entite_type, entite_id, type_action, description) VALUES "
                  "('flux', ?, 'MODIFIER', ?)", (id_tr, f'[marquer_paye_auto] montant={P} test'))
    ligne = _sql(db_test, "SELECT * FROM flux_financiers WHERE id_transaction = ?", (id_tr,))[0]
    with app_test.application.app_context():
        assert routes_flux.marquage_du_jour(dict(ligne)) == {'detail': None, 'montant': P}
        assert routes_flux.marquage_du_jour(dict(ligne, rapproche=1)) is None
        assert routes_flux.marquage_du_jour(dict(ligne, archive=1)) is None
        assert routes_flux.marquage_du_jour(dict(ligne, total_encaisse_reel=0)) is None
