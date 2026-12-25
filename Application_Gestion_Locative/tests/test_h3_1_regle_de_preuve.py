"""Documentation retirée de la version publique."""
import re
import sqlite3

import pytest

from db import journal_clotures as jc

SOC = 'SCI-H31'
LOC = 'LOC-H31'
BIEN = 'BIEN-H31'
LOYER = 70000
CHARGES = 8000
TOTAL = LOYER + CHARGES
SIXANTE = 46800
RESTE = TOTAL - SIXANTE
Q_211_2025 = SIXANTE * LOYER // TOTAL
Q_211_2026 = LOYER - Q_211_2025

@pytest.fixture(autouse=True)
def _jour_de_decision(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(jc, 'aujourdhui_defaut', lambda: '2026-03-15')

@pytest.fixture
def client(app_test, db_test):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db_test)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive) "
              "VALUES (?, 'SCI H31 Test', 'IR', 0)", (SOC,))
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
              "surface_m2, statut_bien, archive) VALUES (?, ?, '1 rue du Test', ?, ?, 40.0, 'Loué', 0)",
              (BIEN, SOC, LOYER, CHARGES))
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
              "date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, "
              "loyer_hc_indexe, charges_actuelles) "
              "VALUES (?, 'Locataire H31', ?, '2025-01-01', '', 'Actif', ?, ?, 0, ?, ?)",
              (LOC, BIEN, LOYER, CHARGES, LOYER, CHARGES))

    c.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) "
              "VALUES ('annee_plancher_saisie', '2025', '')")
    c.commit()
    c.close()
    app_test.db_path = db_test
    return app_test

def sql(client, req, params=()):
    c = sqlite3.connect(client.db_path)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(req, params).fetchall()]
    finally:
        c.close()

def flux(client, id_tr):
    r = sql(client, "SELECT * FROM flux_financiers WHERE id_transaction=?", (id_tr,))
    return r[0] if r else None

def details(client, id_tr):
    return [(d['date_paiement'], d['montant_paye']) for d in sql(
        client, "SELECT date_paiement, montant_paye FROM flux_paiements_details "
                "WHERE id_transaction=? ORDER BY id", (id_tr,))]

def references(client, id_tr):
    return [d['reference_paiement'] for d in sql(
        client, "SELECT reference_paiement FROM flux_paiements_details "
                "WHERE id_transaction=? ORDER BY id", (id_tr,))]

def journal(client, id_tr, type_action=None):
    req = "SELECT * FROM journal_audit WHERE entite_id=?"
    params = [id_tr]
    if type_action:
        req += " AND type_action=?"
        params.append(type_action)
    return sql(client, req + " ORDER BY id_action", params)

def fiscal(annee):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2044, get_synthese_2072
    s44 = get_synthese_2044(SOC, annee)
    s72 = get_synthese_2072(SOC, annee)
    a_conf = s44.get('encaissements_a_confirmer') or {}
    return {
        '211': s44['lignes']['211']['montant'],
        '2072_l1': s72['lignes']['1']['montant'],
        'a_confirmer': a_conf.get('nb', 0),
        'motifs': a_conf.get('motifs', {}),
        'excedent': (s44.get('trop_percus') or {}).get('excedent', 0),
    }

def flashes(client):
    with client.session_transaction() as s:
        return [m for _cat, m in s.pop('_flashes', [])]

def ajouter(client, id_tr, mois, encaisse, date_enc):
    """Documentation retirée de la version publique."""
    rep = client.post('/flux/ajouter', data={
        'id_transaction': id_tr, 'mois_facturation': mois, 'id_locataire': LOC,
        'loyer_hc_appele': f'{LOYER/100:.2f}', 'charges_appelees': f'{CHARGES/100:.2f}',
        'total_appele_display': f'{TOTAL/100:.2f}',
        'total_encaisse_reel': f'{encaisse/100:.2f}' if encaisse else '',
        'date_encaissement': date_enc, 'type_document': 'Quittance', 'notes_paiement': ''})
    assert rep.status_code == 302, flashes(client)
    flashes(client)
    return rep

def paiement(client, id_tr, montant, date_p):
    """Documentation retirée de la version publique."""
    page = client.get(f'/flux/{id_tr}/paiement').get_data(as_text=True)
    jeton = re.search(r'name="soumission_paiement" value="([0-9a-f]{32})"', page).group(1)
    rep = client.post(f'/flux/{id_tr}/paiement', data={
        'montant': f'{montant/100:.2f}', 'date_paiement': date_p, 'mode_paiement': 'Virement',
        'reference_paiement': '', 'notes': '', 'soumission_paiement': jeton})
    assert rep.status_code == 302
    return rep, flashes(client)

def champs_modifier(client, id_tr, **changements):
    """Documentation retirée de la version publique."""
    f = flux(client, id_tr)
    champs = {
        'mois_facturation': f['mois_facturation'], 'id_locataire': f['id_locataire'],
        'loyer_hc_appele': f"{f['loyer_hc_appele']/100:.2f}", 'charges_appelees': f"{f['charges_appelees']/100:.2f}",
        'total_appele_display': f"{f['total_appele']/100:.2f}",
        'total_encaisse_reel': f"{f['total_encaisse_reel']/100:.2f}" if f['total_encaisse_reel'] else '',
        'date_encaissement': f['date_encaissement'] or '', 'type_document': f['type_document'] or 'Quittance',
        'notes_paiement': f['notes_paiement'] or ''}
    champs.update(changements)
    return champs

def modifier(client, id_tr, **changements):
    rep = client.post(f'/flux/{id_tr}/modifier', data=champs_modifier(client, id_tr, **changements))
    assert rep.status_code == 302, flashes(client)
    flashes(client)
    return rep

def flux_ancien(client, id_tr, mois, encaisse, date_enc, appele=TOTAL, report=0):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(client.db_path)
    c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
              "charges_appelees, total_appele, total_encaisse_reel, date_encaissement, solde_comptable, "
              "statut_paiement, type_document, report_mois_precedent) VALUES (?,?,?,?,?,?,?,?,?,?,'Quittance',?)",
              (id_tr, mois, LOC, LOYER, CHARGES, appele, encaisse, date_enc, appele - encaisse,
               'Partiel' if encaisse < appele else 'Soldé', report))
    c.commit()
    c.close()

def aucun_point(*annees):
    for a in annees:
        f = fiscal(a)
        assert f['a_confirmer'] == 0, (a, f)

def test_p1_ajouter_puis_detail_chaque_paiement_garde_sa_date(client):
    ajouter(client, 'Q-2025-12', '2025-12', SIXANTE, '2025-12-28')
    paiement(client, 'Q-2025-12', RESTE, '2026-01-05')
    assert details(client, 'Q-2025-12') == [('2025-12-28', SIXANTE), ('2026-01-05', RESTE)]
    assert references(client, 'Q-2025-12')[0] == 'Création du loyer'
    assert flux(client, 'Q-2025-12')['total_encaisse_reel'] == TOTAL
    a25, a26 = fiscal(2025), fiscal(2026)
    assert (a25['211'], a26['211']) == (Q_211_2025, Q_211_2026)
    assert (a25['2072_l1'], a26['2072_l1']) == (Q_211_2025, Q_211_2026)
    aucun_point(2025, 2026)

def test_p2_ajouter_ecrit_le_detail_et_la_recette_va_en_2026(client):
    ajouter(client, 'Q-2025-12', '2025-12', TOTAL, '2026-01-05')
    assert details(client, 'Q-2025-12') == [('2026-01-05', TOTAL)]
    assert (fiscal(2026)['211'], fiscal(2025)['211']) == (LOYER, 0)
    assert (fiscal(2026)['2072_l1'], fiscal(2025)['2072_l1']) == (LOYER, 0)
    aucun_point(2025, 2026)

def test_p3_ancien_flux_avec_trop_percu_garde_la_date_du_premier_paiement(client):
    flux_ancien(client, 'Q-2025-12', '2025-12', SIXANTE, '2025-12-28')
    _rep, msgs = paiement(client, 'Q-2025-12', RESTE + 1000, '2026-01-05')
    assert details(client, 'Q-2025-12') == [('2025-12-28', SIXANTE), ('2026-01-05', RESTE + 1000)]
    assert references(client, 'Q-2025-12')[0] == 'Repris à sa date'
    assert flux(client, 'Q-2025-12')['total_encaisse_reel'] == TOTAL + 1000
    assert any('Trop-perçu' in m for m in msgs), msgs
    a25, a26 = fiscal(2025), fiscal(2026)
    assert (a25['211'], a26['211']) == (Q_211_2025, (TOTAL + 1000) * LOYER // TOTAL - Q_211_2025)
    assert (a25['211'], a26['211']) == (42000, 28897)
    assert fiscal(2025)['excedent'] == 1000
    aucun_point(2025, 2026)

def test_p4_une_date_d_une_autre_annee_n_est_pas_une_preuve(client):
    flux_ancien(client, 'Q-2025-12', '2025-12', TOTAL, '2026-10-23')
    modifier(client, 'Q-2025-12', total_encaisse_reel=f'{SIXANTE/100:.2f}')
    assert details(client, 'Q-2025-12') == []
    paiement(client, 'Q-2025-12', RESTE, '2026-01-05')
    assert details(client, 'Q-2025-12') == [('2026-01-05', RESTE)]
    assert flux(client, 'Q-2025-12')['total_encaisse_reel'] == TOTAL
    a25, a26 = fiscal(2025), fiscal(2026)
    assert (a25['211'], a26['211']) == (LOYER, 0)
    assert a25['a_confirmer'] == 1 and a25['motifs'].get('montant_different') == 1
    assert a26['a_confirmer'] == 0

def test_p5_report_crediteur_ecart_repris_a_sa_date(client):
    flux_ancien(client, 'Q-2025-12', '2025-12', 58000, '2025-12-28', appele=58000, report=-20000)
    paiement(client, 'Q-2025-12', 20000, '2026-01-05')
    assert details(client, 'Q-2025-12') == [('2025-12-28', 58000), ('2026-01-05', 20000)]
    assert flux(client, 'Q-2025-12')['total_encaisse_reel'] == TOTAL
    a25, a26 = fiscal(2025), fiscal(2026)
    assert (a25['211'], a26['211']) == (58000 * LOYER // TOTAL, LOYER - 58000 * LOYER // TOTAL)
    assert (a25['211'], a26['211']) == (52051, 17949)
    aucun_point(2025, 2026)

def test_p5b_report_crediteur_date_du_jour_n_est_pas_une_preuve(client):
    flux_ancien(client, 'Q-2025-12', '2025-12', 58000, '2026-10-23', appele=58000, report=-20000)
    paiement(client, 'Q-2025-12', 20000, '2026-01-05')
    assert details(client, 'Q-2025-12') == [('2026-01-05', 20000)]
    a25, a26 = fiscal(2025), fiscal(2026)
    assert (a25['211'], a26['211']) == (LOYER, 0)
    assert a25['a_confirmer'] == 1

def test_p6_deux_paiements_a_la_suite_une_seule_ligne_d_ecart(client):
    flux_ancien(client, 'Q-2025-12', '2025-12', SIXANTE, '2025-12-28')
    paiement(client, 'Q-2025-12', 10000, '2026-01-05')
    paiement(client, 'Q-2025-12', RESTE - 10000, '2026-01-10')
    assert details(client, 'Q-2025-12') == [('2025-12-28', SIXANTE), ('2026-01-05', 10000),
                                            ('2026-01-10', RESTE - 10000)]
    assert flux(client, 'Q-2025-12')['total_encaisse_reel'] == TOTAL
    assert len([r for r in references(client, 'Q-2025-12') if r == 'Repris à sa date']) == 1

def test_p6b_deuxieme_paiement_alors_que_la_date_d_encaissement_est_encore_une_preuve(client):
    """Documentation retirée de la version publique."""
    flux_ancien(client, 'Q-2025-12', '2025-12', SIXANTE, '2025-12-28')
    paiement(client, 'Q-2025-12', 10000, '2025-12-29')
    paiement(client, 'Q-2025-12', RESTE - 10000, '2025-12-30')
    assert details(client, 'Q-2025-12') == [('2025-12-28', SIXANTE), ('2025-12-29', 10000),
                                            ('2025-12-30', RESTE - 10000)]
    assert flux(client, 'Q-2025-12')['total_encaisse_reel'] == TOTAL
    assert flux(client, 'Q-2025-12')['date_encaissement'] == '2025-12-30'
    assert len(journal(client, 'Q-2025-12', 'paiement_repris_a_sa_date')) == 1

def test_p7_meme_montant_meme_date_avertit_et_journalise(client):
    flux_ancien(client, 'Q-2025-12', '2025-12', 30000, '2025-12-28')
    _rep, msgs = paiement(client, 'Q-2025-12', 30000, '2025-12-28')
    assert details(client, 'Q-2025-12') == [('2025-12-28', 30000), ('2025-12-28', 30000)]
    assert flux(client, 'Q-2025-12')['total_encaisse_reel'] == 60000
    assert any('même montant et même date' in m for m in msgs), msgs
    lignes = journal(client, 'Q-2025-12', 'paiement_doublon_possible')
    assert len(lignes) == 1 and '300.00' in lignes[0]['description']
    assert fiscal(2025)['211'] == 60000 * LOYER // TOTAL
    assert fiscal(2025)['211'] == 53846

def test_p7_temoin_deux_paiements_differents_pas_d_avertissement(client):
    flux_ancien(client, 'Q-2025-12', '2025-12', 30000, '2025-12-28')
    _rep, msgs = paiement(client, 'Q-2025-12', 30000, '2025-12-29')
    assert not any('même montant et même date' in m for m in msgs), msgs
    _rep, msgs = paiement(client, 'Q-2025-12', 100, '2025-12-28')
    assert not any('même montant et même date' in m for m in msgs), msgs
    assert journal(client, 'Q-2025-12', 'paiement_doublon_possible') == []

def test_p8_modifier_de_zero_a_positif_ecrit_le_detail(client):
    ajouter(client, 'Q-2025-12', '2025-12', 0, '')
    assert details(client, 'Q-2025-12') == []
    modifier(client, 'Q-2025-12', total_encaisse_reel=f'{TOTAL/100:.2f}', date_encaissement='2026-01-05')
    assert details(client, 'Q-2025-12') == [('2026-01-05', TOTAL)]
    assert references(client, 'Q-2025-12') == ['Création du loyer']
    assert (fiscal(2026)['211'], fiscal(2025)['211']) == (LOYER, 0)
    aucun_point(2025, 2026)

def test_p8_temoin_modifier_de_zero_a_positif_sans_date_n_ecrit_rien(client):
    ajouter(client, 'Q-2025-12', '2025-12', 0, '')
    modifier(client, 'Q-2025-12', total_encaisse_reel=f'{TOTAL/100:.2f}', date_encaissement='')
    assert details(client, 'Q-2025-12') == []
    assert flux(client, 'Q-2025-12')['total_encaisse_reel'] == TOTAL

def test_p9_modifier_un_encaisse_existant_n_ecrit_pas_de_detail(client):
    flux_ancien(client, 'Q-2025-12', '2025-12', SIXANTE, '2025-12-28')
    modifier(client, 'Q-2025-12', total_encaisse_reel=f'{TOTAL/100:.2f}')
    assert details(client, 'Q-2025-12') == []
    f = flux(client, 'Q-2025-12')
    assert (f['total_encaisse_reel'], f['date_encaissement']) == (TOTAL, '2025-12-28')
    assert (fiscal(2025)['211'], fiscal(2026)['211']) == (LOYER, 0)

def test_p9_temoin_modifier_les_notes_d_un_flux_a_detail_n_ajoute_rien(client):
    ajouter(client, 'Q-2025-12', '2025-12', TOTAL, '2026-01-05')
    avant = details(client, 'Q-2025-12')
    modifier(client, 'Q-2025-12', notes_paiement='une note')
    assert details(client, 'Q-2025-12') == avant

def test_p10_ajouter_encaisse_zero_aucun_detail(client):
    ajouter(client, 'Q-2025-12', '2025-12', 0, '2025-12-28')
    assert details(client, 'Q-2025-12') == []

def test_p10_ajouter_encaisse_sans_date_aucun_detail(client):
    ajouter(client, 'Q-2025-12', '2025-12', SIXANTE, '')
    assert details(client, 'Q-2025-12') == []
    assert flux(client, 'Q-2025-12')['total_encaisse_reel'] == SIXANTE

def test_p11_ancien_flux_sans_date_rien_d_invente(client):
    flux_ancien(client, 'Q-2025-12', '2025-12', SIXANTE, '')
    paiement(client, 'Q-2025-12', RESTE, '2026-01-05')
    assert details(client, 'Q-2025-12') == [('2026-01-05', RESTE)]
    assert flux(client, 'Q-2025-12')['total_encaisse_reel'] == TOTAL
    a25 = fiscal(2025)
    assert a25['211'] == LOYER and a25['a_confirmer'] == 1
    assert a25['motifs'].get('montant_different') == 1

def test_p12_date_encaissement_est_la_plus_recente_des_details(client):
    ajouter(client, 'Q-2025-12', '2025-12', 0, '')
    paiement(client, 'Q-2025-12', RESTE, '2026-01-05')
    paiement(client, 'Q-2025-12', SIXANTE, '2025-12-28')
    assert flux(client, 'Q-2025-12')['date_encaissement'] == '2026-01-05'
    assert (fiscal(2025)['211'], fiscal(2026)['211']) == (Q_211_2025, Q_211_2026)

def test_ecart_non_repris_apres_un_premier_detail_meme_si_la_date_semble_une_preuve(client):
    """Documentation retirée de la version publique."""
    flux_ancien(client, 'Q-2025-12', '2025-12', SIXANTE, '2026-10-23')
    paiement(client, 'Q-2025-12', 10000, '2025-12-30')
    paiement(client, 'Q-2025-12', 20000, '2026-01-05')
    assert details(client, 'Q-2025-12') == [('2025-12-30', 10000), ('2026-01-05', 20000)]
    assert 'Repris à sa date' not in references(client, 'Q-2025-12')

def test_la_reprise_de_l_ecart_est_journalisee_avec_avant_et_apres(client):
    flux_ancien(client, 'Q-2025-12', '2025-12', SIXANTE, '2025-12-28')
    avant = len(journal(client, 'Q-2025-12'))
    paiement(client, 'Q-2025-12', RESTE, '2026-01-05')
    lignes = journal(client, 'Q-2025-12', 'paiement_repris_a_sa_date')
    assert len(lignes) == 1
    assert '468.00' in lignes[0]['description'] and '2025-12-28' in lignes[0]['description']
    assert 'total_encaisse_reel=46800' in lignes[0]['detail_avant']
    assert 'total_encaisse_reel=46800' in lignes[0]['detail_apres']
    assert len(journal(client, 'Q-2025-12')) > avant

def test_ajouter_avec_detail_journalise_la_creation(client):
    ajouter(client, 'Q-2025-12', '2025-12', SIXANTE, '2025-12-28')
    lignes = journal(client, 'Q-2025-12', 'paiement_detail_cree')
    assert len(lignes) == 1 and '468.00' in lignes[0]['description']

def test_un_refus_n_ecrit_pas_l_ecart(client):
    """Documentation retirée de la version publique."""
    flux_ancien(client, 'Q-2025-12', '2025-12', SIXANTE, '2025-12-28')
    page = client.get('/flux/Q-2025-12/paiement').get_data(as_text=True)
    jeton = re.search(r'name="soumission_paiement" value="([0-9a-f]{32})"', page).group(1)
    rep = client.post('/flux/Q-2025-12/paiement', data={
        'montant': '0.00', 'date_paiement': '2026-01-05', 'mode_paiement': '', 'reference_paiement': '',
        'notes': '', 'soumission_paiement': jeton})
    flashes(client)
    assert rep.status_code == 200
    assert details(client, 'Q-2025-12') == []
    assert flux(client, 'Q-2025-12')['total_encaisse_reel'] == SIXANTE

@pytest.mark.parametrize('mois', ['2025-12', '2026-01', '', None, 'n/a'])
@pytest.mark.parametrize('date_enc', ['2025-12-28', '2026-01-05', '2026-10-23', '', None, '2025-02-30',
                                      'abc', ' 2025-12-28 ', '28/12/2025', '2025-12'])
def test_date_encaissement_prouvee_equivaut_au_lecteur_fiscal(mois, date_enc):
    from db.fiscal.encaissements import paiements_datees_du_flux, SOURCE_ENCAISSEMENT
    from db.loyers import date_encaissement_prouvee
    fx = {'id_transaction': 'F', 'mois_facturation': mois, 'date_encaissement': date_enc,
          'total_encaisse_reel': 10000}
    source, par_date, _motif = paiements_datees_du_flux(fx, {}, {})
    prouvee = date_encaissement_prouvee(mois, date_enc)
    if source == SOURCE_ENCAISSEMENT:
        assert prouvee is not None and par_date == {prouvee: 10000}
    else:
        assert prouvee is None

def _semis_rapprochement(conn, mois, encaisse, appele):
    conn.execute("INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive) "
                 "VALUES ('SOC_RB', 'Societe RB', 'SCI', 'IR', 0)")
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                 "VALUES ('BIEN_RB', 'SOC_RB', '2 rue Test', 35, 0)")
    conn.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
                 "statut_locataire, archive) VALUES ('LOC_RB', 'Marc Petit', 'BIEN_RB', 'Actif', 0)")

    conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                 "total_appele, total_encaisse_reel, statut_paiement, rapproche) VALUES ('FLUX_RB', ?, 'LOC_RB', ?, "
                 "?, ?, 'En attente', 0)", (mois, appele, appele, encaisse))

def _auto(db_test, monkeypatch, date_operation, mois):
    """Documentation retirée de la version publique."""
    from db.operations import tenter_rapprochement_auto
    appels = []
    monkeypatch.setattr('db.loyers.ajouter_paiement_detail',
                        lambda *a, **k: appels.append((a, k)) or 'Partiel')
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _semis_rapprochement(conn, mois, encaisse=30000, appele=90000)
        conn.execute("INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, "
                     "sens, statut) VALUES ('RB1', 'SOC_RB', ?, 'Virement loyer', 30000, 'credit', "
                     "'Non rapproché')", (date_operation,))
        conn.commit()
        res = tenter_rapprochement_auto(conn, id_societe='SOC_RB')
        ligne = dict(conn.execute("SELECT * FROM releve_bancaire WHERE id_ligne='RB1'").fetchone())
        fl = dict(conn.execute("SELECT * FROM flux_financiers WHERE id_transaction='FLUX_RB'").fetchone())
    finally:
        conn.close()
    return res, appels, ligne, fl

def test_p13_rapprochement_auto_sans_date_operation_aucun_detail(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    res, appels, ligne, fl = _auto(db_test, monkeypatch, '', '')
    assert res['total'] == 0
    assert appels == []
    assert fl['rapproche'] == 0 and ligne['statut'] == 'Non rapproché'
    assert res['details'] == [] and res['paiements_auto_echecs'] == 0
    assert res['refus_sans_date'] == 1 and res['lignes_refusees_sans_date'][0]['id_ligne'] == 'RB1'

def test_p13_temoin_rapprochement_auto_avec_date_operation_ecrit_le_detail(db_test, monkeypatch):
    res, appels, _ligne, fl = _auto(db_test, monkeypatch, '2026-01-05', '2026-01')
    assert res['total'] == 1 and fl['rapproche'] == 1
    assert len(appels) == 1
    args, kwargs = appels[0]
    assert args[1] == '2026-01-05' and args[2] == 30000
    assert res['details'][0]['paiement_auto_ok'] is True
    assert res['refus_sans_date'] == 0

def _manuel(db_test, date_operation):
    from db.loyers import rapprocher_ligne_bancaire_manuellement
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    _semis_rapprochement(conn, '2026-01', encaisse=0, appele=90000)
    conn.execute("INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, "
                 "sens, statut) VALUES ('RB1', 'SOC_RB', ?, 'Virement loyer', 30000, 'credit', "
                 "'Non rapproché')", (date_operation,))
    conn.commit()
    conn.close()
    res = rapprocher_ligne_bancaire_manuellement('RB1', 'FLUX_RB')
    c = sqlite3.connect(db_test)
    c.row_factory = sqlite3.Row
    det = [(d['date_paiement'], d['montant_paye']) for d in c.execute(
        "SELECT * FROM flux_paiements_details WHERE id_transaction='FLUX_RB'").fetchall()]
    fl = dict(c.execute("SELECT * FROM flux_financiers WHERE id_transaction='FLUX_RB'").fetchone())
    c.close()
    return res, det, fl

def test_p13_rapprochement_manuel_avec_date_iso_ecrit_le_detail_a_la_date_de_la_banque(db_test):
    res, det, fl = _manuel(db_test, '2026-01-05')
    assert det == [('2026-01-05', 30000)] and res['paiement_cree'] is True
    assert fl['rapproche'] == 1 and fl['total_encaisse_reel'] == 30000

def test_p13_rapprochement_manuel_sans_date_iso_est_refuse_sans_effet(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import RefusRapprochementManuel
    with pytest.raises(RefusRapprochementManuel, match="Date d'opération"):
        _manuel(db_test, '2026-01')
    c = sqlite3.connect(db_test)
    assert c.execute("SELECT rapproche FROM flux_financiers WHERE id_transaction='FLUX_RB'").fetchone()[0] == 0
    assert c.execute("SELECT statut FROM releve_bancaire WHERE id_ligne='RB1'").fetchone()[0] == 'Non rapproché'
    assert c.execute("SELECT COUNT(*) FROM flux_paiements_details").fetchone()[0] == 0
    c.close()
