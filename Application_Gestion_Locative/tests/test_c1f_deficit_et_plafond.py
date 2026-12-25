"""Documentation retirée de la version publique."""
import sqlite3

import pytest

ANNEE = 2026
SOC = 'SOC-C1F'
BIEN = 'BIEN-C1F'
LOC = 'LOC-C1F'
INT = "Intérêts d'emprunt"
AUTRES = 'Taxe foncière'
E = 100

SEMIS = [
    ('S1', 1000000, 800000, 1500000, 1302000,
     (1070000, 232000),
     [(1070000, 101800), (130200, 0)],
     (1302000, 1070000, 232000)),
    ('S2', 1000000, 400000, 1500000, 902000,
     (902000, 0),
     [(811800, 0), (90200, 0)],
     (902000, 902000, 0)),
    ('S3', 100000, 2000000, 0, 1902000,
     (2000, 1900000),
     [(1800, 1710000), (200, 190000)],
     (1902000, 2000, 1900000)),
    ('S4a', 1000000, 1000000, 500000, 502000,
     (502000, 0),
     [(451800, 0), (50200, 0)],
     (502000, 502000, 0)),
    ('S4b', 1000000, 1050000, 500000, 552000,
     (502000, 50000),
     [(451800, 45000), (50200, 5000)],
     (552000, 502000, 50000)),
    ('S5', 100000, 0, 2000000, 1902000,
     (1070000, 832000),
     [(1070000, 641800), (190200, 0)],
     (1902000, 1070000, 832000)),
]
IDS = [s[0] for s in SEMIS]

def _semer(db, regime, recettes, interets, autres, pcts=()):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal) VALUES (?, 'SCI C1F', ?)",
                 (SOC, regime))
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                 "VALUES (?, ?, '1 rue C1F', 40.0, 0)", (BIEN, SOC))
    conn.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                 "statut_locataire, loyer_hc_bail) VALUES (?, 'Locataire C1F', ?, '2024-01-01', 'Actif', ?)",
                 (LOC, BIEN, recettes))
    conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                 "charges_appelees, total_appele, total_encaisse_reel, statut_paiement, type_document, archive) "
                 "VALUES ('FLX-C1F', '2026-01', ?, ?, 0, ?, ?, 'Soldé', 'Quittance', 0)",
                 (LOC, recettes, recettes, recettes))
    for id_dep, categorie, montant in (('DEP-C1F-INT', INT, interets), ('DEP-C1F-AUT', AUTRES, autres)):
        if montant:
            conn.execute("INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, "
                         "id_bien, recuperable, archive) VALUES (?, '2026-03-01', ?, ?, ?, ?, ?, 0, 0)",
                         (id_dep, categorie, categorie, montant, SOC, BIEN))
    for i, pct in enumerate(pcts, 1):
        conn.execute("INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut) "
                     "VALUES (?, ?, ?, ?, 'Actif')", (f'ASSO-C1F-{i}', SOC, f'Associe {i}', pct))
    conn.commit()
    conn.close()

def _cases(export):
    return {k: v['valeur'] for k, v in export['cases'].items()}

def _par_associe(cases):
    """Documentation retirée de la version publique."""
    bc = {k.split(' — ')[1][:2]: v for k, v in cases.items() if k.startswith('4BC — ')}
    bb = {k.split(' — ')[1][:2]: v for k, v in cases.items() if k.startswith('4BB — ')}
    assert sorted(bc) == sorted(bb) == ['1.', '2.']
    return [(bc[r], bb[r]) for r in ('1.', '2.')]

@pytest.mark.parametrize('deficit, non_couverts, attendu', [
    (1302000, 0, (1070000, 232000)),
    (1070000, 0, (1070000, 0)),
    (1070001, 0, (1070000, 1)),
    (902000, 0, (902000, 0)),
    (1902000, 1900000, (2000, 1900000)),
    (552000, 50000, (502000, 50000)),
    (902000, -168000, (902000, 0)),
    (1902000, 0, (1070000, 832000)),
    (500000, 900000, (0, 500000)),
    (0, 0, (0, 0)),
])
def test_helper_ventiler_deficit_foncier(deficit, non_couverts, attendu):
    from db.fiscal._commun import ventiler_deficit_foncier, PLAFOND_DEFICIT_REVENU_GLOBAL
    assert PLAFOND_DEFICIT_REVENU_GLOBAL == 1070000
    assert ventiler_deficit_foncier(deficit, non_couverts) == attendu

@pytest.mark.parametrize('avec_associe', [True, False], ids=['associe100', 'sans_associe'])
@pytest.mark.parametrize('id_semis, recettes, interets, autres, deficit, mono, multi, v2', SEMIS, ids=IDS)
def test_mono_export_ir(db_test, id_semis, recettes, interets, autres, deficit, mono, multi, v2, avec_associe):
    from db.fiscal import generer_export_fiscal
    _semer(db_test, 'IR', recettes, interets, autres, pcts=(100.0,) if avec_associe else ())
    export = generer_export_fiscal(ANNEE, SOC)
    val = _cases(export)

    assert val['215'] == recettes and val['250'] == interets and val['222'] == 2000
    assert val['261'] == -deficit
    if not avec_associe:

        assert not [k for k in val if k.startswith('4B')]
        assert export['alertes'][0] == "2072 PROVISOIRE : parts des associés non renseignées"
        return
    assert (val['4BC'], val['4BB']) == mono
    assert val['4BC'] + val['4BB'] == deficit

@pytest.mark.parametrize('id_semis, recettes, interets, autres, deficit, mono, multi, v2', SEMIS, ids=IDS)
def test_export_v2_regime_vide(db_test, id_semis, recettes, interets, autres, deficit, mono, multi, v2):
    from db.fiscal import generer_export_fiscal
    _semer(db_test, '', recettes, interets, autres)
    export = generer_export_fiscal(ANNEE, SOC)
    assert export['regime'] == 'Non renseigné'
    val = _cases(export)
    assert val['110'] == recettes and val['250'] == interets and val['222'] == 2000
    assert val['430'] == v2[0]
    assert (val['4BC'], val['4BB']) == v2[1:]
    assert val['4BC'] + val['4BB'] == v2[0]

@pytest.mark.parametrize('id_semis, recettes, interets, autres, deficit, mono, multi, v2', SEMIS, ids=IDS)
def test_multi_associes_export_et_2072(db_test, id_semis, recettes, interets, autres, deficit, mono, multi, v2):
    from db.fiscal import generer_export_fiscal, get_synthese_2072
    _semer(db_test, 'IR', recettes, interets, autres, pcts=(90.0, 10.0))

    export = _cases(generer_export_fiscal(ANNEE, SOC))
    assert export['215'] == recettes and export['250'] == interets and export['261'] == -deficit
    assert _par_associe(export) == multi

    s = get_synthese_2072(SOC, ANNEE)
    assert s['lignes']['1']['montant'] == recettes
    assert s['lignes']['3']['montant'] == interets
    assert s['lignes']['4']['montant'] == -deficit
    rep = s['repartition']
    assert rep['type_resultat'] == 'deficit'
    assert [(a['deficit_hors_interets'], a['deficit_interets']) for a in rep['associes']] == multi

    for a in rep['associes']:
        assert a['deficit_hors_interets'] + a['deficit_interets'] == abs(a['quote_part'])
    assert sum(abs(a['quote_part']) for a in rep['associes']) == deficit

def test_multi_associes_attestation_libelles_et_montants(app_test, db_test):
    """Documentation retirée de la version publique."""
    import re
    from html import unescape
    _semer(db_test, 'IR', 100000, 2000000, 0, pcts=(100.0,))
    r = app_test.get(f'/fiscal/2072/{SOC}/attestation/ASSO-C1F-1?annee={ANNEE}')
    assert r.status_code == 200
    texte = re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]+>', ' ', r.get_data(as_text=True)))).replace('\xa0', ' ')
    assert 'Case 4BC' in texte and 'Case 4BB' in texte
    assert re.search(r'Case 4BC[^:]*: 20,00 €', texte)
    assert re.search(r'Case 4BB[^:]*: 19 000,00 €', texte)
    assert 'intérêts non couverts par les loyers et excédent au-delà de 10 700 €' in texte
    assert "Les intérêts d'emprunt s'imputent d'abord sur les loyers" in texte

def test_repli_recettes_brutes_relues_de_la_2044_si_un_des_trois_est_none(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import calculer_repartition_resultat
    _semer(db_test, 'IR', 100000, 2000000, 0, pcts=(100.0,))
    for kwargs in ({},
                   {'resultat_fiscal': -1902000, 'total_interets': 2000000},
                   {'resultat_fiscal': -1902000, 'recettes_brutes': 100000},
                   {'total_interets': 2000000, 'recettes_brutes': 100000},
                   {'resultat_fiscal': -1902000, 'total_interets': 2000000, 'recettes_brutes': 100000}):
        a = calculer_repartition_resultat(SOC, ANNEE, **kwargs)['associes'][0]
        assert (a['deficit_hors_interets'], a['deficit_interets']) == (2000, 1900000), kwargs

def test_recettes_brutes_explicites_prennent_le_pas_sur_la_2044(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import calculer_repartition_resultat
    _semer(db_test, 'IR', 100000, 2000000, 0, pcts=(100.0,))
    a = calculer_repartition_resultat(SOC, ANNEE, resultat_fiscal=-1902000, total_interets=2000000,
                                      recettes_brutes=0)['associes'][0]
    assert (a['deficit_hors_interets'], a['deficit_interets']) == (0, 1902000)

    b = calculer_repartition_resultat(SOC, ANNEE, resultat_fiscal=-902000, total_interets=400000,
                                      recettes_brutes=1000000)['associes'][0]
    assert (b['deficit_hors_interets'], b['deficit_interets']) == (902000, 0)

def test_ver11_parts_996_pour_mille_alerte_et_aucune_reaffectation_du_residu(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import calculer_repartition_resultat
    _semer(db_test, 'IR', 0, 0, 0, pcts=(59.6, 40.0))
    rep = calculer_repartition_resultat(SOC, ANNEE, resultat_fiscal=-100000, total_interets=0, recettes_brutes=0)
    assert [a['quote_part'] for a in rep['associes']] == [-59600, -40000]
    assert sum(a['quote_part'] for a in rep['associes']) == -99600
    assert rep['resultat_fiscal'] == -100000
    assert rep['total_pct'] == 99.6
    assert rep['parts_coherentes'] is False
    assert rep['alertes'] == ["Du 01/01/2026 au 31/12/2026, les parts détenues totalisent 99,60 % (attendu 100 %) : vérifiez les dates d'entrée et de sortie."]

def test_ver11_frontiere_parts_59_99_plus_40_tolerees_residu_reaffecte(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import calculer_repartition_resultat
    _semer(db_test, 'IR', 0, 0, 0, pcts=(59.99, 40.0))
    rep = calculer_repartition_resultat(SOC, ANNEE, resultat_fiscal=-100000, total_interets=0, recettes_brutes=0)
    assert rep['parts_coherentes'] is True
    assert rep['alertes'] == []
    assert [a['quote_part'] for a in rep['associes']] == [-59990, -40010]
    assert sum(a['quote_part'] for a in rep['associes']) == -100000

def test_ver11_frontiere_associe_seul_a_99_99_meme_verdict(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import calculer_repartition_resultat
    _semer(db_test, 'IR', 0, 0, 0, pcts=(99.99,))
    rep = calculer_repartition_resultat(SOC, ANNEE, resultat_fiscal=-100000, total_interets=0, recettes_brutes=0)
    assert rep['parts_coherentes'] is True
    assert rep['alertes'] == []
    assert [a['quote_part'] for a in rep['associes']] == [-100000]

def test_ver11_frontiere_parts_59_989_plus_40_alerte_sans_reaffectation(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import calculer_repartition_resultat
    _semer(db_test, 'IR', 0, 0, 0, pcts=(59.989, 40.0))
    rep = calculer_repartition_resultat(SOC, ANNEE, resultat_fiscal=-100000, total_interets=0, recettes_brutes=0)
    assert rep['parts_coherentes'] is False
    assert rep['alertes'] == ["Du 01/01/2026 au 31/12/2026, les parts détenues totalisent 99,989 % (attendu 100 %) : vérifiez les dates d'entrée et de sortie."]
    assert [a['quote_part'] for a in rep['associes']] == [-59989, -40000]
    assert sum(a['quote_part'] for a in rep['associes']) == -99989

def test_ver11_parts_59_98_plus_40_alerte(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import calculer_repartition_resultat
    _semer(db_test, 'IR', 0, 0, 0, pcts=(59.98, 40.0))
    rep = calculer_repartition_resultat(SOC, ANNEE, resultat_fiscal=-100000, total_interets=0, recettes_brutes=0)
    assert rep['parts_coherentes'] is False
    assert rep['alertes'] == ["Du 01/01/2026 au 31/12/2026, les parts détenues totalisent 99,98 % (attendu 100 %) : vérifiez les dates d'entrée et de sortie."]
    assert [a['quote_part'] for a in rep['associes']] == [-59980, -40000]
    assert sum(a['quote_part'] for a in rep['associes']) == -99980

def test_ver11_parts_100_02_alerte(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import calculer_repartition_resultat
    _semer(db_test, 'IR', 0, 0, 0, pcts=(60.02, 40.0))
    rep = calculer_repartition_resultat(SOC, ANNEE, resultat_fiscal=-100000, total_interets=0, recettes_brutes=0)
    assert rep['parts_coherentes'] is False
    assert rep['alertes'] == ["Du 01/01/2026 au 31/12/2026, les parts détenues totalisent 100,02 % (attendu 100 %) : vérifiez les dates d'entrée et de sortie."]
    assert [a['quote_part'] for a in rep['associes']] == [-60020, -40000]

def test_parts_sommant_a_100_valeurs_directes():
    from db.fiscal.associes import parts_sommant_a_100
    for total, attendu in ((100.0, True), (99.99, True), (59.99 + 40.0, True), (100.01, True), (99.9999, True),

                           (0.01 + 33.16 + 66.82, True),

                           (99.9899, False), (100.0101, False),
                           (99.989, False), (99.98, False), (100.02, False), (99.6, False), (0, False)):
        assert parts_sommant_a_100(total) is attendu, total

def test_export_associe_unique_a_99_6_prend_le_chemin_multi_associes(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import generer_export_fiscal
    _semer(db_test, 'IR', 100000, 2000000, 0, pcts=(99.6,))
    export = generer_export_fiscal(ANNEE, SOC)
    cases = _cases(export)
    assert not [k for k in cases if k.startswith('4B')]
    assert export['alertes'][0] == "2072 PROVISOIRE : parts des associés à corriger (total 99,60 %)"
    assert not any('PERSONNELLES' in a for a in export['alertes'])

def test_arrondi_semis_centimes_prorata_apres_la_difference(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import generer_export_fiscal, get_synthese_2072
    _semer(db_test, 'IR', 1000004, 1050006, 500000, pcts=(90.0, 10.0))
    attendu = [(451801, 45001), (50199, 5001)]
    export = _cases(generer_export_fiscal(ANNEE, SOC))
    assert export['261'] == -552002
    assert _par_associe(export) == attendu
    rep = get_synthese_2072(SOC, ANNEE)['repartition']
    assert [(p['deficit_hors_interets'], p['deficit_interets']) for p in rep['personnes']] == attendu
    assert [a['quote_part'] for a in rep['associes']] == [-496802, -55200]

def test_resultat_nul_export_mono_est_un_benefice_4ba_zero(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import generer_export_fiscal
    _semer(db_test, 'IR', 100000, 0, 98000, pcts=(100.0,))
    val = _cases(generer_export_fiscal(ANNEE, SOC))
    assert val['261'] == 0
    assert val['4BA'] == 0
    assert '4BB' not in val and '4BC' not in val

def test_resultat_nul_export_v2_est_un_benefice_4ba_zero(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import generer_export_fiscal
    _semer(db_test, '', 100000, 0, 98000)
    val = _cases(generer_export_fiscal(ANNEE, SOC))
    assert val['110'] == 100000 and val['260'] == 100000 and val['222'] == 2000
    assert val['4BA'] == 0
    assert '4BB' not in val and '4BC' not in val

def test_attestation_refusee_a_99_6_pour_cent(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'IR', 100000, 2000000, 0, pcts=(59.6, 40.0))
    r = app_test.get(f'/fiscal/2072/{SOC}/attestation/ASSO-C1F-1?annee={ANNEE}', follow_redirects=True)
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert 'Attestation non générée : la répartition des parts associés est incohérente' in html
    from html import unescape
    assert ('(Du 01/01/2026 au 31/12/2026, les parts détenues totalisent 99,60 % (attendu 100 %) : '
            "vérifiez les dates d'entrée et de sortie.)") in unescape(html)
    assert 'ATTESTATION DE QUOTE-PART' not in html

def test_ver11_parts_100_pour_100_deficit_residu_reaffecte_a_la_derniere(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import calculer_repartition_resultat
    _semer(db_test, 'IR', 0, 0, 0, pcts=(33.33, 33.33, 33.34))
    rep = calculer_repartition_resultat(SOC, ANNEE, resultat_fiscal=-100001, total_interets=0, recettes_brutes=0)
    assert [a['quote_part'] for a in rep['associes']] == [-33330, -33330, -33341]
    assert sum(a['quote_part'] for a in rep['associes']) == -100001
    for a in rep['associes']:
        assert a['deficit_hors_interets'] == abs(a['quote_part']) and a['deficit_interets'] == 0

def test_ver11_resultat_zero_est_un_benefice_case_4ba(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import calculer_repartition_resultat
    _semer(db_test, 'IR', 0, 0, 0, pcts=(60.0, 40.0))
    rep = calculer_repartition_resultat(SOC, ANNEE, resultat_fiscal=0, total_interets=0, recettes_brutes=0)
    assert rep['type_resultat'] == 'benefice'
    assert len(rep['associes']) == 2
    for a in rep['associes']:
        assert a['case_2044'] == '4BA'
        assert a['quote_part'] == 0 and a['montant_a_declarer'] == 0
        assert a['deficit_hors_interets'] == 0 and a['deficit_interets'] == 0
