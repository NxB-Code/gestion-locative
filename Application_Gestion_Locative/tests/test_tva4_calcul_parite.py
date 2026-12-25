# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re
import sqlite3
from fractions import Fraction

import pytest

from db.fiscal import tva_lmnp
from db.fiscal.tva_lmnp import (get_tva_collectee_is, get_tva_collectee_lmnp, get_tva_collectee_lmnp_debits,
                                regime_carte_tva, societe_tva_collectee_is)
from tests.test_tvaloy_l2a1_periode import renseigner_bail_regularise

SOC_IS, SOC_LMNP = 'SOC-IS-4', 'SOC-LM-4'

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        res = conn.execute(requete, params).fetchall()
        conn.commit()
        return res
    finally:
        conn.close()

def _plancher(db):
    _sql(db, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2015', '')")

def _societe(db, ident, regime, case=1, cloture='31/12'):
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, assujetti_tva, "
             "date_cloture_exercice, archive) VALUES (?, ?, ?, 'SCI', ?, ?, 0)", (ident, 'Société ' + ident, regime, case, cloture))

def _nature(db, id_bien, id_societe, valeur):
    _sql(db, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)",
         ('tva_nature_loyer:' + id_bien, valeur, id_societe))

def _bien(db, ident, societe, adresse, taux, nature, type_lmnp='', archive=0):
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, taux_tva, type_activite_lmnp, surface_m2, "
             "archive) VALUES (?, ?, ?, 'habitation_meuble', ?, ?, 40, ?)", (ident, societe, adresse, taux, type_lmnp, archive))
    _sql(db, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete) VALUES (?, ?, ?)",
         ('L-' + ident, ident, 'Locataire ' + ident))
    if nature is not None:
        _nature(db, ident, societe, nature)

def _flux(db, idf, id_bien, mois, loyer, prov, encaisse, date=None, statut='Soldé'):
    _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
             "total_appele, total_encaisse_reel, date_encaissement, statut_paiement, archive) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)",
         (idf, mois, 'L-' + id_bien, loyer, prov, loyer + prov, encaisse, date, statut))

def _detail_paiement(db, id_flux, date, montant):
    _sql(db, "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, mode_paiement) "
             "VALUES (?, ?, ?, 'Virement')", (id_flux, date, montant))

def _demi_haut(fraction):
    f = Fraction(fraction)
    return (f.numerator + f.denominator // 2) // f.denominator

def _oracle_part(nature, E, L, C, p):
    """Documentation retirée de la version publique."""
    if nature == 'ttc':
        return Fraction(E) if (L + C <= 0 or E == 0) else Fraction((E * L) // (L + C))
    dessous = L * (10000 + p) + C * 10000
    return Fraction(E) if (L + C <= 0 or dessous <= 0) else Fraction(E * L * (10000 + p), dessous)

def _oracle_tva(nature, flux, p, variante):
    """Documentation retirée de la version publique."""
    par_mois = {}
    for mois, L, C, E in flux:
        if variante == 'encaissements':
            par_mois[mois] = par_mois.get(mois, Fraction(0)) + _oracle_part(nature, E, L, C, p)
        else:
            par_mois[mois] = par_mois.get(mois, 0) + L
    if variante == 'encaissements':
        return {m: _demi_haut(s * p / (10000 + p)) for m, s in par_mois.items()}
    return {m: _demi_haut(Fraction(L * p, 10000 if nature == 'ht' else 10000 + p)) for m, L in par_mois.items()}

FLUX_N1 = [
    ('A', 1, '2025-03', 100005, 0, 100005), ('A', 2, '2025-03', 80003, 25001, 70000),
    ('A', 1, '2025-04', 100005, 0, 90000), ('A', 2, '2025-04', 80003, 25001, 105004),
    ('B', 1, '2025-03', 60007, 0, 60007), ('B', 2, '2025-04', 50001, -10000, 40001),
    ('A', 1, '2026-03', 120007, 0, 120007), ('A', 2, '2026-03', 90009, 15003, 105012),
    ('B', 1, '2026-05', 70011, 0, 35000), ('B', 2, '2026-05', 60003, 33001, 93004),
    ('B', 1, '2026-03', 70011, 0, 70011),
]

def _semer_n1(db):
    _plancher(db)
    _societe(db, SOC_IS, 'IS')
    _societe(db, SOC_LMNP, 'LMNP')
    for suffixe, societe, type_lmnp in (('I', SOC_IS, ''), ('L', SOC_LMNP, 'para_hotellerie')):
        for cle, adresse in (('A', '1 rue Alpha'), ('B', '2 rue Beta')):
            _bien(db, f'{cle}-{suffixe}', societe, adresse, 10.0, 'ht', type_lmnp)
        _sql(db, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete) VALUES (?, ?, ?)",
             (f'L2-A-{suffixe}', f'A-{suffixe}', 'Second A'))
        _sql(db, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete) VALUES (?, ?, ?)",
             (f'L2-B-{suffixe}', f'B-{suffixe}', 'Second B'))
        for n, (cle, rang, mois, L, C, E) in enumerate(FLUX_N1):
            conn = sqlite3.connect(db)
            conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                         "charges_appelees, total_appele, total_encaisse_reel, statut_paiement, archive) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?, 'Soldé', 0)",
                         (f'FX-{suffixe}-{9999 - n}', mois, f'L-{cle}-{suffixe}' if rang == 1 else f'L2-{cle}-{suffixe}',
                          L, C, L + C, E))
            conn.commit()
            conn.close()
    renseigner_bail_regularise(db)

def _regler(db, taux, nature):
    for suffixe, societe in (('I', SOC_IS), ('L', SOC_LMNP)):
        for cle in ('A', 'B'):
            _sql(db, "UPDATE biens SET taux_tva = ? WHERE id_bien = ?", (taux, f'{cle}-{suffixe}'))
            _nature(db, f'{cle}-{suffixe}', societe, nature)

def _normalise(res):
    """Documentation retirée de la version publique."""
    return {
        'tva_collectee': res['tva_collectee'], 'periodes': res['periodes'],
        'detail': [{k: v for k, v in d.items() if k not in ('id_bien', 'activite')} for d in res['detail']],
        'a_renseigner': [{k: v for k, v in a.items() if k != 'id_bien'} for a in res['a_renseigner']],
        'provisions_negatives': [{k: v for k, v in n.items() if k not in ('id_bien', 'id_flux')}
                                 for n in res['provisions_negatives']],
    }

@pytest.mark.parametrize('taux', [5.5, 10.0, 20.0])
@pytest.mark.parametrize('nature', ['ht', 'ttc'])
@pytest.mark.parametrize('variante', ['encaissements', 'debits'])
def test_n1_parite_du_saule_et_du_lmnp_sur_deux_exercices(db_test, taux, nature, variante):
    """Documentation retirée de la version publique."""
    _semer_n1(db_test)
    _regler(db_test, taux, nature)
    p = int(round(taux * 100))
    totaux = {}
    for annee in (2025, 2026):
        res_is = get_tva_collectee_is(annee, SOC_IS, 'mois', variante)
        res_lm = (get_tva_collectee_lmnp if variante == 'encaissements' else get_tva_collectee_lmnp_debits)(annee, SOC_LMNP, 'mois')
        assert res_is['regime_tva'] == 'IS' and res_lm['regime_tva'] == 'LMNP'
        assert _normalise(res_is) == _normalise(res_lm)
        attendu = {}
        for cle in ('A', 'B'):
            flux = [(m, L, C, E) for (c, _r, m, L, C, E) in FLUX_N1 if c == cle and m.startswith(str(annee))]
            attendu[cle] = _oracle_tva(nature, flux, p, variante)
        assert res_lm['tva_collectee'] == sum(sum(v.values()) for v in attendu.values())
        par_adresse = {d['adresse']: d['tva'] for d in res_lm['detail']}
        assert par_adresse == {'1 rue Alpha': sum(attendu['A'].values()), '2 rue Beta': sum(attendu['B'].values())}
        mois_non_nuls = {pe['periode']: pe['tva'] for pe in res_lm['periodes'] if pe['tva']}
        cumul = {}
        for v in attendu.values():
            for m, t in v.items():
                cumul[m] = cumul.get(m, 0) + t
        assert mois_non_nuls == {m: t for m, t in cumul.items() if t}
        assert len(res_lm['periodes']) == 12 and all(pe['periode'].startswith(str(annee)) for pe in res_lm['periodes'])
        totaux[annee] = res_lm['tva_collectee']
    assert totaux[2025] != totaux[2026]

def test_n1_les_provisions_negatives_sont_signalees_en_ht_seulement_et_aussi_pour_le_lmnp(db_test):
    _semer_n1(db_test)
    _regler(db_test, 10.0, 'ht')
    res_is = get_tva_collectee_is(2025, SOC_IS, 'annee')
    res_lm = get_tva_collectee_lmnp(2025, SOC_LMNP, 'annee')
    assert [(n['adresse'], n['mois'], n['libelle_mois']) for n in res_lm['provisions_negatives']] == [
        ('2 rue Beta', '2025-04', 'avril 2025')]
    assert [(n['adresse'], n['mois']) for n in res_is['provisions_negatives']] == [('2 rue Beta', '2025-04')]
    _regler(db_test, 10.0, 'ttc')
    assert get_tva_collectee_lmnp(2025, SOC_LMNP, 'annee')['provisions_negatives'] == []

CAS_N2 = [
    ('lmnp4', 10.0, [('2026-03', 100000, 0, 110000), ('2026-04', 110000, 0, 110000)], 20000, 21000, 20000, 19091, False),
    ('2a', 10.0, [('2026-03', 100000, 33000, 143000)], 10000, 10000, 9774, 9091, False),
    ('2b', 10.0, [('2026-03', 100000, 33000, 133000)], 9301, 10000, 9091, 9091, False),
    ('2c', 10.0, [('2026-03', 100000, 33000, 100000)], 6993, 10000, 6835, 9091, False),
    ('3a', 10.0, [('2026-03', 10000, -10000, 5000)], 455, 1000, 455, 909, True),
    ('3b', 10.0, [('2026-03', 100000, -10000, 50000)], 5000, 10000, 5050, 9091, True),
    ('3c', 10.0, [('2026-03', 10000, -33000, -22000)], -2000, 1000, -2000, 909, True),
    ('3d', 10.0, [('2026-03', 0, -10000, -10000)], -909, 0, -909, 0, True),
    ('4', 10.0, [('2026-03', 100000, 0, 0)], 0, 10000, 0, 9091, False),
    ('5,5 %', 5.5, [('2026-03', 13333, 0, 13333)], 695, None, 695, None, False),
    ('8,75 %', 8.75, [('2026-03', 10000, 0, 10000)], 805, None, 805, None, False),
]

@pytest.mark.parametrize('cas', CAS_N2, ids=[c[0] for c in CAS_N2])
@pytest.mark.parametrize('societe', ['IS', 'LMNP'])
def test_n2_oracles_du_paragraphe_8(db_test, cas, societe):
    nom, taux, flux, ht_enc, ht_deb, ttc_enc, ttc_deb, signalee = cas
    _plancher(db_test)
    ident = SOC_IS if societe == 'IS' else SOC_LMNP
    _societe(db_test, ident, 'IS' if societe == 'IS' else 'LMNP')
    _bien(db_test, 'BN2', ident, '3 rue Gamma', taux, 'ht')
    renseigner_bail_regularise(db_test)
    for n, (mois, L, C, E) in enumerate(flux):
        _flux(db_test, f'FN2-{9999 - n}', 'BN2', mois, L, C, E)
    enc = get_tva_collectee_is if societe == 'IS' else get_tva_collectee_lmnp
    deb = (lambda a, s, g: get_tva_collectee_is(a, s, g, 'debits')) if societe == 'IS' else get_tva_collectee_lmnp_debits
    for nature, attendu_enc, attendu_deb in (('ht', ht_enc, ht_deb), ('ttc', ttc_enc, ttc_deb)):
        _nature(db_test, 'BN2', ident, nature)
        res = enc(2026, ident, 'annee')
        assert res['tva_collectee'] == attendu_enc, (nom, nature, 'encaissements')
        assert [d['tva'] for d in res['detail']] == [attendu_enc]
        if attendu_deb is not None:
            assert deb(2026, ident, 'annee')['tva_collectee'] == attendu_deb, (nom, nature, 'debits')
        signalees = [n['mois'] for n in res['provisions_negatives']]
        assert signalees == (['2026-03'] if (signalee and nature == 'ht') else []), (nom, nature)

@pytest.mark.parametrize('nature', ['ht', 'ttc'])
@pytest.mark.parametrize('societe', ['IS', 'LMNP'])
def test_n3_bord_du_demi_centime_a_20_pour_cent(db_test, nature, societe):
    """Documentation retirée de la version publique."""
    assert Fraction(12351 * 2000, 12000) == Fraction(4117, 2)
    assert _demi_haut(Fraction(4117, 2)) == 2059 and round(Fraction(4117, 2)) == 2058
    _plancher(db_test)
    ident = SOC_IS if societe == 'IS' else SOC_LMNP
    _societe(db_test, ident, 'IS' if societe == 'IS' else 'LMNP')
    _bien(db_test, 'BN3', ident, '4 rue Delta', 20.0, nature)
    _flux(db_test, 'FN3-1', 'BN3', '2026-03', 12351, 0, 12351)
    enc = get_tva_collectee_is if societe == 'IS' else get_tva_collectee_lmnp
    assert enc(2026, ident, 'mois')['tva_collectee'] == 2059

def _periodes(res):
    return {p['periode']: p['tva'] for p in res['periodes']}

@pytest.mark.parametrize('societe', ['IS', 'LMNP'])
def test_n4a_paiement_prouve_d_une_autre_annee_compte_a_sa_date(db_test, societe):
    """Documentation retirée de la version publique."""
    _plancher(db_test)
    ident = SOC_IS if societe == 'IS' else SOC_LMNP
    _societe(db_test, ident, 'IS' if societe == 'IS' else 'LMNP')
    _bien(db_test, 'BN4', ident, '5 rue Epsilon', 10.0, 'ht')
    _flux(db_test, 'FN4-1', 'BN4', '2025-12', 100000, 0, 110000)
    _detail_paiement(db_test, 'FN4-1', '2026-01-05', 110000)
    enc = get_tva_collectee_is if societe == 'IS' else get_tva_collectee_lmnp
    deb = (lambda a, s, g: get_tva_collectee_is(a, s, g, 'debits')) if societe == 'IS' else get_tva_collectee_lmnp_debits
    r25, r26 = enc(2025, ident, 'mois'), enc(2026, ident, 'mois')
    assert _periodes(r25)['2025-12'] == 0 and r25['tva_collectee'] == 0 and r25['temoins_sans_date'] == 0
    assert _periodes(r26)['2026-01'] == 10000 and r26['tva_collectee'] == 10000 and r26['temoins_sans_date'] == 0
    assert r26['detail'][0]['loyers_ht'] == 100000
    assert _periodes(deb(2025, ident, 'mois'))['2025-12'] == 10000
    assert deb(2026, ident, 'annee')['tva_collectee'] == 0

@pytest.mark.parametrize('societe', ['IS', 'LMNP'])
def test_n4b_la_seule_date_d_encaissement_d_une_autre_annee_ne_deplace_pas(db_test, societe):
    """Documentation retirée de la version publique."""
    _plancher(db_test)
    ident = SOC_IS if societe == 'IS' else SOC_LMNP
    _societe(db_test, ident, 'IS' if societe == 'IS' else 'LMNP')
    _bien(db_test, 'BN4', ident, '5 rue Epsilon', 10.0, 'ht')
    _flux(db_test, 'FN4-1', 'BN4', '2025-12', 100000, 0, 110000, date='2026-01-05')
    enc = get_tva_collectee_is if societe == 'IS' else get_tva_collectee_lmnp
    deb = (lambda a, s, g: get_tva_collectee_is(a, s, g, 'debits')) if societe == 'IS' else get_tva_collectee_lmnp_debits
    r25, r26 = enc(2025, ident, 'mois'), enc(2026, ident, 'mois')
    assert _periodes(r25)['2025-12'] == 10000 and r25['tva_collectee'] == 10000 and r25['temoins_sans_date'] == 1
    assert r25['detail'][0]['loyers_ht'] == 100000
    assert _periodes(r26)['2026-01'] == 0 and r26['tva_collectee'] == 0
    assert _periodes(deb(2025, ident, 'mois'))['2025-12'] == 10000

@pytest.mark.parametrize('societe', ['IS', 'LMNP'])
def test_n4c_controle_positif_meme_annee_la_date_seule_suffit(db_test, societe):
    """Documentation retirée de la version publique."""
    _plancher(db_test)
    ident = SOC_IS if societe == 'IS' else SOC_LMNP
    _societe(db_test, ident, 'IS' if societe == 'IS' else 'LMNP')
    _bien(db_test, 'BN4', ident, '5 rue Epsilon', 10.0, 'ht')
    _flux(db_test, 'FN4-1', 'BN4', '2026-03', 100000, 0, 110000, date='2026-04-05')
    enc = get_tva_collectee_is if societe == 'IS' else get_tva_collectee_lmnp
    deb = (lambda a, s, g: get_tva_collectee_is(a, s, g, 'debits')) if societe == 'IS' else get_tva_collectee_lmnp_debits
    res = enc(2026, ident, 'mois')
    assert _periodes(res)['2026-04'] == 10000 and _periodes(res)['2026-03'] == 0 and res['temoins_sans_date'] == 0
    assert _periodes(deb(2026, ident, 'mois'))['2026-03'] == 10000

def test_n5_societe_non_concernee_aucun_calcul_et_biens_listes(db_test, monkeypatch):
    _plancher(db_test)
    _societe(db_test, SOC_LMNP, 'LMNP', case=0)
    _bien(db_test, 'B-TAUX', SOC_LMNP, '1 rue du Taux', 10.0, 'ht')
    _bien(db_test, 'B-TYPE', SOC_LMNP, '2 rue du Type', 0, None, type_lmnp='para_hotellerie')
    _bien(db_test, 'B-RIEN', SOC_LMNP, '3 rue de Rien', 0, None)
    _bien(db_test, 'B-ARCH', SOC_LMNP, '4 rue Archivée', 10.0, 'ht', archive=1)
    _flux(db_test, 'FN5-1', 'B-TAUX', '2026-03', 100000, 0, 110000)

    def interdit(*args, **kwargs):
        raise AssertionError("le moteur ne doit pas être appelé pour une société non concernée")

    monkeypatch.setattr(tva_lmnp, '_tva_collectee_par_nature', interdit)
    for fonction in (get_tva_collectee_lmnp, get_tva_collectee_lmnp_debits):
        res = fonction(2026, SOC_LMNP, 'mois')
        assert (res['tva_collectee'], res['detail'], res['periodes'], res['a_renseigner'], res['non_soumis_avec_loyers'],
                res['provisions_negatives'], res['temoins_sans_date'], res['has_assujetti'], res['nb_biens_assujettis']) == (
            0, [], [], [], [], [], 0, False, 0)
        assert res['societe_concernee'] is False and res['regime_tva'] == 'LMNP'
        assert res['exigibilite'] == ('encaissements' if fonction is get_tva_collectee_lmnp else 'debits')
        assert res['granularite'] == 'mois'
        assert set(res['exercice']) == {'annee', 'debut', 'fin', 'libelle'}
        assert (res['exercice']['debut'], res['exercice']['fin']) == ('2026-01-01', '2026-12-31')
        assert res['biens_hors_assujettissement'] == [{'id_bien': 'B-TAUX', 'adresse': '1 rue du Taux'},
                                                      {'id_bien': 'B-TYPE', 'adresse': '2 rue du Type'}]
        assert res['exercice']['libelle'] == 'Exercice 2026'
    assert get_tva_collectee_lmnp_debits(2026, SOC_LMNP)['exigibilite'] == 'debits'

def test_n5_societe_non_concernee_sans_bien_a_taux_liste_vide(db_test):
    _plancher(db_test)
    _societe(db_test, SOC_LMNP, 'LMNP', case=0)
    _bien(db_test, 'B-RIEN', SOC_LMNP, '3 rue de Rien', 0, None)
    res = get_tva_collectee_lmnp(2026, SOC_LMNP)
    assert res['societe_concernee'] is False and res['biens_hors_assujettissement'] == []

def test_n5_societe_concernee_est_calculee_et_non_listee(db_test):
    _plancher(db_test)
    _societe(db_test, SOC_LMNP, 'LMNP', case=1)
    _bien(db_test, 'B-TAUX', SOC_LMNP, '1 rue du Taux', 10.0, 'ht')
    _flux(db_test, 'FN5-1', 'B-TAUX', '2026-03', 100000, 0, 110000)
    res = get_tva_collectee_lmnp(2026, SOC_LMNP)
    assert res['societe_concernee'] is True and res['biens_hors_assujettissement'] == [] and res['tva_collectee'] == 10000

@pytest.mark.parametrize('regime,case,ident,attendu', [
    ('IS', 1, 'X1', 'IS'), ('LMNP', 1, 'X2', 'LMNP'), ('LMP', 1, 'X3', 'LMNP'),
    ('IS', 0, 'X4', None), ('LMNP', 0, 'X5', None), ('LMP', 0, 'X6', None),
    ('IR', 1, 'X7', None), ('', 1, 'X8', None), ('MICRO_FONCIER', 1, 'X9', None),
    ('LMNP', 0, 'SOC-RATTACHEE', 'LMNP'),
    ('IR', 0, 'SOC-RATTACHEE', None),
    ('LMNP', 0, 'BIC', None),
])
def test_n5_regime_carte_tva_table_ecrite_a_la_main(db_test, regime, case, ident, attendu):
    if ident == 'SOC-RATTACHEE':
        from tests.ec1a_outils import regler_calendrier, societe as semer_societe
        semer_societe(db_test, ident, regime_2026='LMNP-BIC')
        regler_calendrier(db_test, ident, 'LMNP')
    soc = {'id_societe': ident, 'regime_fiscal': regime, 'assujetti_tva': case}
    assert regime_carte_tva(soc) == attendu
    assert societe_tva_collectee_is(soc) is (attendu == 'IS')

def test_n5_regime_carte_tva_sans_societe():
    assert regime_carte_tva(None) is None and regime_carte_tva({}) is None
    assert societe_tva_collectee_is(None) is False and societe_tva_collectee_is({}) is False

def test_n6_type_d_activite_vide_avec_taux_est_taxe_taux_vide_avec_loyers_a_renseigner(db_test):
    _plancher(db_test)
    _societe(db_test, SOC_LMNP, 'LMNP')
    _bien(db_test, 'B-SANS-TYPE', SOC_LMNP, '1 rue Sans Type', 10.0, 'ht', type_lmnp='')
    _bien(db_test, 'B-SANS-TAUX', SOC_LMNP, '2 rue Sans Taux', 0, 'ht', type_lmnp='para_hotellerie')
    _bien(db_test, 'B-NUL', SOC_LMNP, '3 rue Nulle', None, None, type_lmnp='para_hotellerie')
    _bien(db_test, 'B-REPOS', SOC_LMNP, '4 rue du Repos', 0, None, type_lmnp='')
    _flux(db_test, 'FN6-1', 'B-SANS-TYPE', '2026-03', 100000, 0, 110000)
    _flux(db_test, 'FN6-2', 'B-SANS-TAUX', '2026-03', 100000, 0, 110000)
    for fonction in (get_tva_collectee_lmnp, get_tva_collectee_lmnp_debits):
        res = fonction(2026, SOC_LMNP)
        assert [d['id_bien'] for d in res['detail']] == ['B-SANS-TYPE'] and res['detail'][0]['activite'] == ''
        assert res['tva_collectee'] == 10000
        assert [(a['id_bien'], a['motif']) for a in res['a_renseigner']] == [('B-SANS-TAUX', 'taux')]
        assert res['has_assujetti'] is True and res['nb_biens_assujettis'] == 1

    _sql(db_test, "UPDATE biens SET type_activite_lmnp = 'tourisme_classe' WHERE id_bien = 'B-SANS-TYPE'")
    assert get_tva_collectee_lmnp(2026, SOC_LMNP)['detail'][0]['activite'] == 'tourisme_classe'

def test_n6_bien_sans_nature_est_a_renseigner_et_n_est_pas_calcule(db_test):
    _plancher(db_test)
    _societe(db_test, SOC_LMNP, 'LMNP')
    _bien(db_test, 'B-SANS-NATURE', SOC_LMNP, '1 rue Sans Nature', 10.0, None, type_lmnp='para_hotellerie')
    _flux(db_test, 'FN6-1', 'B-SANS-NATURE', '2026-03', 100000, 0, 110000)
    res = get_tva_collectee_lmnp(2026, SOC_LMNP)
    assert res['tva_collectee'] == 0 and res['detail'] == []
    assert [(a['id_bien'], a['motif']) for a in res['a_renseigner']] == [('B-SANS-NATURE', 'nature')]
    _nature(db_test, 'B-SANS-NATURE', SOC_LMNP, 'non_soumis')
    res = get_tva_collectee_lmnp(2026, SOC_LMNP)
    assert [(a['id_bien'], a['motif']) for a in res['a_renseigner']] == [('B-SANS-NATURE', 'contradiction')]

@pytest.mark.parametrize('regime,case', [('IS', 1), ('LMNP', 1), ('LMNP', 0), ('LMP', 1), ('IR', 1), ('IR', 0), ('IS', 0)])
@pytest.mark.parametrize('periode', ['annee', 'trimestre', 'mois'])
def test_route_fiscal_sert_toute_societe_a_carte_ou_sans_carte(app_test, db_test, regime, case, periode):
    _plancher(db_test)
    _societe(db_test, 'SOC-R4', regime, case=case)
    _bien(db_test, 'BR4', 'SOC-R4', '9 rue Route', 10.0, 'ht', type_lmnp='para_hotellerie' if regime in ('LMNP', 'LMP') else '')
    _flux(db_test, 'FR4-1', 'BR4', '2026-03', 100000, 0, 110000)
    reponse = app_test.get('/fiscal?societe=SOC-R4&annee=2026&tva_periode=' + periode)
    assert reponse.status_code == 200

@pytest.mark.parametrize('regime,case,carte', [('LMNP', 1, 1), ('LMP', 1, 1), ('LMNP', 0, 0), ('IR', 1, 0), ('IR', 0, 0)])
def test_route_fiscal_la_carte_du_lmnp_suit_la_decision_de_carte(app_test, db_test, regime, case, carte):
    """Documentation retirée de la version publique."""
    _plancher(db_test)
    _societe(db_test, 'SOC-R4', regime, case=case)
    _bien(db_test, 'BR4', 'SOC-R4', '9 rue Route', 10.0, 'ht', type_lmnp='para_hotellerie')
    _flux(db_test, 'FR4-1', 'BR4', '2026-03', 100000, 0, 110000)
    page = app_test.get('/fiscal?societe=SOC-R4&annee=2026&tva_periode=annee').get_data(as_text=True)
    assert page.count('data-testid="fiscal-synthese-tva-table-responsive"') == carte
    assert 'data-testid="tva-is-' not in page

def test_n15_synthese_fiscale_sans_societe_choisie_est_servie_sans_carte_tva(app_test, db_test):
    """Documentation retirée de la version publique."""
    for url in ('/fiscal', '/fiscal?societe=', '/fiscal?annee=2026&tva_periode=mois'):
        reponse = app_test.get(url)
        assert reponse.status_code == 200, url
        page = reponse.get_data(as_text=True)
        assert 'fiscal-synthese-tva-table-responsive' not in page and 'data-testid="tva-is-' not in page
    _plancher(db_test)
    _societe(db_test, 'SOC-R4', 'LMNP', case=1)
    page = app_test.get('/fiscal?societe=&annee=2026').get_data(as_text=True)
    assert 'fiscal-synthese-tva-table-responsive' not in page

def test_route_fiscal_ecarts_ca3_du_lmnp_lisent_toutes_les_periodes_du_moteur():
    """Documentation retirée de la version publique."""
    from pathlib import Path
    source = (Path(__file__).resolve().parent.parent / 'routes' / 'fiscal.py').read_text(encoding='utf-8')
    appels = re.findall(r'ecarts_ca3_de_la_societe\(([^)]*)\)', source)
    assert appels == ["conn_ca3, id_societe, calcul['periodes']"]
