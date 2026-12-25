"""Documentation retirée de la version publique."""
import ast
import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from db import indexation_commerciale as ic
from db import schema
from db.indexation_commerciale_chaine import (
    M_BASE_DISCORDANTE, M_DEPEND, M_HAUSSE_SEULE, M_INDICE, M_L112, M_PAS_PLEIN_DROIT, M_PLAFOND_DEPASSE,
    M_PLAFOND_ILLISIBLE, M_PLAFOND_VERIFIE, M_PME, M_REF_ABSENTES, M_UNITE, calculer_chaine_commerciale,
    depasse_le_plafond, plafond_du_bail,
)

DATES_T1 = {2019: ('114.64', '2019-06-21', '158'), 2020: ('116.23', '2020-06-30', '165'),
            2021: ('116.73', '2021-06-23', '155'), 2022: ('120.61', '2022-06-22', '158'),
            2023: ('128.68', '2023-06-23', '159'), 2024: ('134.58', '2024-06-28', '167'),
            2025: ('135.87', '2025-06-24', '160'), 2026: ('135.26', '2026-06-24', '154')}

DATES_T1_EN_BASE = {2014: None, 2015: None, 2016: None, 2017: None, 2018: None,
                    2019: '2019-06-21', 2020: '2020-06-30', 2021: '2021-06-23', 2022: '2022-06-22',
                    2023: '2023-06-23', 2024: '2024-06-28', 2025: '2025-06-24', 2026: '2026-06-24'}
JUSQU_AU = date(2026, 12, 9)

def _serie(valeurs=None, dates=None, non_verifies=(), retires=()):
    lignes = []
    for trimestre, annee, valeur, _publie, _ir in ic.GRAINE_ILC:
        if trimestre == 'T1':
            valeur, publie, ir = DATES_T1[annee]
        else:
            publie, ir = None, None
        valeur = (valeurs or {}).get((trimestre, annee), valeur)
        publie = (dates or {}).get((trimestre, annee), publie)
        if (trimestre, annee) in retires:
            continue
        lignes.append({'indice': 'ILC', 'trimestre': trimestre, 'annee': annee, 'valeur': valeur,
                       'publie_le': publie, 'numero_ir': ir, 'source': 'x',
                       'verifie': 0 if (trimestre, annee) in non_verifies else 1})
    return lignes

def _refs(**s):
    refs = dict(type_indexation='echelle_mobile', indice='ILC', trimestre='T1', base_trimestre='T1',
                base_annee=2020, base_valeur='116.23', jour_indexation=20, mois_indexation=9, de_plein_droit=1,
                unite_loyer='an', loyer_base=3141600, plafond_contractuel_pct=None, clause_hausse_seule=0)
    refs.update(s)
    return refs

def _pme(oui=(), non=(), inconnu=()):
    resultat = {}
    for statut, annees in (('oui', oui), ('non', non), ('inconnu', inconnu)):
        for annee in annees:
            resultat[f'{annee}-09-20'] = {'statut': statut}
    return resultat

def _par_date(resultat):
    return {e['date_effet']: e for e in resultat['echeances']}

def _loyers(resultat):
    return {d[:4]: e['loyer_apres'] for d, e in _par_date(resultat).items()}

S1 = {'2021': 3155115, '2022': 3259988, '2023': 3478113, '2024': 3637585, '2025': 3672453,
      '2026': 3655965}
S2 = {'2021': 3155115, '2022': 3259988, '2023': 3374088, '2024': 3492181, '2025': 3525655,
      '2026': 3509826}

def test_s1_pme_non_colonne_entiere():
    r = calculer_chaine_commerciale(_refs(), _serie(), _pme(non=(2023, 2024)), JUSQU_AU)
    assert r['refus'] == ''
    assert _loyers(r) == S1
    assert not any(e['plafonne'] for e in r['echeances'])
    e26 = _par_date(r)['2026-09-20']
    assert (e26['terme_mensuel'], e26['ecart_arrondi_annuel']) == (304663, -9)
    assert all(e['statut'] == 'calculee' and e['motif'] == '' for e in r['echeances'])

def test_s2_pme_oui_colonne_entiere_et_plafond():
    r = calculer_chaine_commerciale(_refs(), _serie(), _pme(oui=(2023, 2024)), JUSQU_AU)
    assert _loyers(r) == S2
    assert {d[:4] for d, e in _par_date(r).items() if e['plafonne']} == {'2023', '2024'}
    e26 = _par_date(r)['2026-09-20']
    assert (e26['terme_mensuel'], e26['ecart_arrondi_annuel']) == (292485, -6)
    assert _par_date(r)['2023-09-20']['loyer_avant'] == 3259988

@pytest.mark.parametrize('pme', [_pme(inconnu=(2023,)), {}], ids=['inconnu_ecrit', 'ligne_absente'])
def test_s3_pme_inconnu_bloque_la_chaine(pme):
    r = calculer_chaine_commerciale(_refs(), _serie(), pme, JUSQU_AU)
    par = _par_date(r)
    for annee in ('2021', '2022'):
        assert par[f'{annee}-09-20']['statut'] == 'calculee'
    e23 = par['2023-09-20']
    assert e23['statut'] == 'refusee'
    assert e23['motif'] == M_PME.format(identite='le preneur', date='20/09/2023')
    assert e23['motif'].startswith('Statut PME de le preneur à renseigner pour l\'échéance du 20/09/2023')
    assert (e23['loyer_apres'], e23['terme_mensuel'], e23['ecart_arrondi_annuel']) == (None, None, None)
    for annee in ('2024', '2025', '2026'):
        e = par[f'{annee}-09-20']
        assert e['statut'] == 'refusee'
        assert e['motif'] == "Non calculée : dépend de l'échéance du 20/09/2023, à débloquer d'abord."
    assert '3478113' not in repr(r) and '3374088' not in repr(r)

def test_s3bis_alignement_fenetre_exacte():
    r = calculer_chaine_commerciale(_refs(), _serie(), _pme(oui=(2023, 2024), inconnu=(2025,)), JUSQU_AU)
    assert _loyers(r) == S2
    r2 = calculer_chaine_commerciale(_refs(), _serie(), _pme(oui=(2023, 2024)), JUSQU_AU)
    assert _loyers(r2) == S2
    assert [e['date'] for e in ic.echeances_fenetre_pme(_refs())] == ['2023-09-20', '2024-09-20']
    assert ic.intervalle_touche_la_fenetre((2024, 2)) is False
    assert ic.intervalle_touche_la_fenetre((2025, 1)) is False
    assert ic.intervalle_touche_la_fenetre((2022, 2)) is True
    assert ic.intervalle_touche_la_fenetre((2024, 1)) is True
    assert ic.intervalle_touche_la_fenetre((2022, 1)) is False

def test_s4_publication_tardive():
    s = _serie(dates={('T1', 2025): '2025-09-21'})
    r = calculer_chaine_commerciale(_refs(), s, _pme(non=(2023, 2024)), JUSQU_AU)
    par = _par_date(r)
    assert par['2025-09-20']['loyer_apres'] == 3672453
    assert par['2025-09-20']['publication_tardive'] is True
    assert par['2024-09-20']['publication_tardive'] is False

def test_s5bis_loyer_base_impair():
    r = calculer_chaine_commerciale(_refs(loyer_base=3141607), _serie(), _pme(non=(2023, 2024)), JUSQU_AU)
    assert _loyers(r)['2026'] == 3655973

def test_s6_pme_non_pas_de_plafond():
    r = calculer_chaine_commerciale(_refs(), _serie(), _pme(non=(2023, 2024)), JUSQU_AU)
    e = _par_date(r)['2023-09-20']
    assert e['plafonne'] is False and e['loyer_apres'] == 3478113

def test_s7_date_effet():
    r = calculer_chaine_commerciale(_refs(), _serie(), _pme(non=(2023, 2024)), JUSQU_AU)
    assert _par_date(r)['2025-09-20']['date_effet'] == '2025-09-20'
    assert [e['date_effet'] for e in r['echeances']][0] == '2021-09-20'

def test_s9_trimestre_different_refus_l112():
    r = calculer_chaine_commerciale(_refs(trimestre='T2'), _serie(), _pme(), JUSQU_AU)
    assert r['echeances'] == []
    assert r['refus'] == M_L112.format(t='2e trimestre', tb='1er trimestre')
    assert '(2e trimestre)' in r['refus'] and '(1er trimestre)' in r['refus']

def test_s10_ecarts_d_arrondi():
    r = calculer_chaine_commerciale(_refs(), _serie(), _pme(non=(2023, 2024)), JUSQU_AU)
    par = _par_date(r)

    assert (par['2021-09-20']['terme_mensuel'], par['2021-09-20']['ecart_arrondi_annuel']) == (262926, -3)
    assert (par['2022-09-20']['terme_mensuel'], par['2022-09-20']['ecart_arrondi_annuel']) == (271665, -8)
    assert par['2026-09-20']['ecart_arrondi_annuel'] == -9

def test_s11_plafond_sur_indice_haut():
    s = _serie(valeurs={('T1', 2025): '140.00'})
    r = calculer_chaine_commerciale(_refs(), s, _pme(oui=(2023, 2024, 2025)), JUSQU_AU)
    assert _par_date(r)['2025-09-20']['loyer_apres'] == 3632823

def test_s12_plafond_2022_hors_fenetre():
    s = _serie(valeurs={('T1', 2022): '122.00'})
    r = calculer_chaine_commerciale(_refs(), s, _pme(oui=(2022, 2023, 2024)), JUSQU_AU)
    assert _par_date(r)['2022-09-20']['loyer_apres'] == 3297559

def test_s13_base_2022():
    r = calculer_chaine_commerciale(_refs(base_annee=2022, base_valeur='120.61', loyer_base=3304700), _serie(),
                                    _pme(oui=(2023,)), JUSQU_AU)
    e = _par_date(r)['2023-09-20']
    assert e['loyer_apres'] == 3420365 and e['plafonne'] is True
    assert '2022-09-20' not in _par_date(r)

def test_s14_loyer_base_arrondi_2021():
    r = calculer_chaine_commerciale(_refs(loyer_base=3146868), _serie(), _pme(non=(2023, 2024)), JUSQU_AU)
    assert _par_date(r)['2021-09-20']['loyer_apres'] == 3160405

@pytest.mark.parametrize('loyer_base, loyer_2026, terme, ecart', [
    (2931027, 3410916, 284243, 0), (2931032, 3410921, 284243, -5), (2931033, 3410922, 284243, -6),
    (2931036, 3410927, 284243, -11), (2931037, 3410928, 284244, 0)],
    ids=['tombe_juste', 'cinq_centimes', 'six_centimes', 'onze_centimes', 'douzieme_suivant'])
def test_s15_bis_terme_au_centime_inferieur(loyer_base, loyer_2026, terme, ecart):
    """Documentation retirée de la version publique."""
    r = calculer_chaine_commerciale(_refs(loyer_base=loyer_base), _serie(), _pme(non=(2023, 2024)), JUSQU_AU)
    e26 = _par_date(r)['2026-09-20']
    assert (e26['loyer_apres'], e26['terme_mensuel'], e26['ecart_arrondi_annuel']) == (loyer_2026, terme, ecart)
    assert all(-11 <= e['ecart_arrondi_annuel'] <= 0 for e in r['echeances'])

def test_s15_terme_mensuel_arrondi():
    r = calculer_chaine_commerciale(_refs(loyer_base=3141601), _serie(), _pme(non=(2023, 2024)), JUSQU_AU)
    assert _par_date(r)['2026-09-20']['terme_mensuel'] == 304663

def test_s17_ilat_sans_plafond():
    refs = _refs(indice='ILAT', base_annee=2022, base_valeur='120.00')
    serie = [{'indice': 'ILAT', 'trimestre': 'T1', 'annee': 2022, 'valeur': '120.00', 'publie_le': None,
              'numero_ir': None, 'source': 'x', 'verifie': 1},
             {'indice': 'ILAT', 'trimestre': 'T1', 'annee': 2023, 'valeur': '126.00', 'publie_le': None,
              'numero_ir': None, 'source': 'x', 'verifie': 1}]
    r = calculer_chaine_commerciale(refs, serie, _pme(oui=(2023,)), date(2023, 12, 31))
    e = _par_date(r)['2023-09-20']
    assert e['loyer_apres'] == 3298680 and e['plafonne'] is False
    assert ic.echeances_fenetre_pme(refs) == []

def test_s18_indice_non_verifie_est_absent():
    s = _serie(non_verifies={('T1', 2025)})
    r = calculer_chaine_commerciale(_refs(), s, _pme(non=(2023, 2024)), JUSQU_AU)
    par = _par_date(r)
    assert par['2025-09-20']['statut'] == 'refusee'
    assert par['2025-09-20']['motif'] == (
        "L'ILC du 1er trimestre 2025 n'est pas dans la série vérifiée. S'il est paru, ajoutez-le dans « Indices des loyers commerciaux ». "
        "En attendant, le loyer en vigueur ne change pas et l'échéance du 20/09/2025 n'est pas calculée.")
    assert par['2025-09-20']['motif'] == M_INDICE.format(indice='ILC', trimestre='1er trimestre', annee=2025,
                                                         date='20/09/2025')
    assert par['2026-09-20']['motif'] == M_DEPEND.format(date='20/09/2025')

def test_s19_base_discordante_et_base_absente():
    r = calculer_chaine_commerciale(_refs(base_valeur='116.00'), _serie(), _pme(), JUSQU_AU)
    assert r['echeances'] == [] and r['refus'] == M_BASE_DISCORDANTE.format(valeur_ref='116,00',
                                                                           valeur_serie='116,23')
    r = calculer_chaine_commerciale(_refs(), _serie(retires={('T1', 2020)}), _pme(), JUSQU_AU)
    assert r['echeances'] == []
    assert r['refus'] == M_BASE_DISCORDANTE.format(valeur_ref='116,23', valeur_serie='absent de la série')
    assert 'absent de la série' in r['refus']

def test_s20_publication_inconnue_none():
    s = _serie(dates={('T1', 2024): None})
    r = calculer_chaine_commerciale(_refs(), s, _pme(non=(2023, 2024)), JUSQU_AU)
    e = _par_date(r)['2024-09-20']
    assert e['loyer_apres'] == 3637585 and e['publication_tardive'] is None

def test_s21_pas_d_echeance_apres_jusqu_au():
    r = calculer_chaine_commerciale(_refs(), _serie(), _pme(non=(2023, 2024)), date(2026, 9, 14))
    assert r['echeances'][-1]['date_effet'] == '2025-09-20'

def test_refus_references_absentes():
    r = calculer_chaine_commerciale(None, _serie(), _pme(), JUSQU_AU)
    assert r == {'refus': M_REF_ABSENTES, 'echeances': []}

def test_refus_triennale():
    refs = _refs(type_indexation='triennale_L145-38')
    r = calculer_chaine_commerciale(refs, _serie(), _pme(), JUSQU_AU)
    assert r['refus'] == ic.motif_triennale(refs) and r['refus'] and r['echeances'] == []

def test_refus_pas_de_plein_droit():
    r = calculer_chaine_commerciale(_refs(de_plein_droit=0), _serie(), _pme(), JUSQU_AU)
    assert r['refus'] == M_PAS_PLEIN_DROIT and r['echeances'] == []

def test_refus_unite_trimestre():
    r = calculer_chaine_commerciale(_refs(unite_loyer='trimestre'), _serie(), _pme(), JUSQU_AU)
    assert r['refus'] == M_UNITE.format(unite='trimestre') and 'trimestre' in r['refus']
    assert r['echeances'] == []

def test_refus_hausse_seule():
    r = calculer_chaine_commerciale(_refs(clause_hausse_seule=1), _serie(), _pme(), JUSQU_AU)
    assert r['refus'] == M_HAUSSE_SEULE and r['echeances'] == []

def test_plafond_du_bail_jamais_atteint_ne_change_aucun_montant():
    """Documentation retirée de la version publique."""
    for saisi, affiche in (('8', '8'), ('8.5', '8,5'), ('6.70', '6,7')):
        r = calculer_chaine_commerciale(_refs(plafond_contractuel_pct=saisi), _serie(), _pme(non=(2023, 2024)), JUSQU_AU)
        assert r['refus'] == '' and _loyers(r) == S1
        assert all(e['statut'] == 'calculee' for e in r['echeances'])
        assert r['note_plafond'] == M_PLAFOND_VERIFIE.format(plafond=affiche)
        assert r['note_plafond'].startswith(f'Plafond de {affiche} % par an prévu au bail : aucune hausse annuelle')
    sans = calculer_chaine_commerciale(_refs(), _serie(), _pme(non=(2023, 2024)), JUSQU_AU)
    assert sans['note_plafond'] == '' and _loyers(sans) == S1

def test_plafond_du_bail_depasse_refuse_l_echeance_et_les_suivantes():

    r = calculer_chaine_commerciale(_refs(plafond_contractuel_pct='6.69'), _serie(), _pme(non=(2023, 2024)), JUSQU_AU)
    par_date = _par_date(r)
    assert r['refus'] == '' and r['note_plafond'] == ''
    assert {d[:4]: e['loyer_apres'] for d, e in par_date.items() if e['statut'] == 'calculee'} == {
        k: v for k, v in S1.items() if k < '2023'}
    e23 = par_date['2023-09-20']
    assert e23['statut'] == 'refusee' and e23['loyer_apres'] is None

    assert e23['motif'] == M_PLAFOND_DEPASSE.format(hausse='6,691', date='20/09/2023', plafond='6,69')
    assert '20/09/2023' in e23['motif'] and 'plafond de 6,69 % du bail' in e23['motif']
    for annee in (2024, 2025, 2026):
        assert par_date[f'{annee}-09-20']['motif'] == M_DEPEND.format(date='20/09/2023')

def test_plafond_du_bail_sans_aucune_echeance_calculee_ne_dit_pas_qu_il_est_verifie():
    """Documentation retirée de la version publique."""
    r = calculer_chaine_commerciale(_refs(plafond_contractuel_pct='8'), _serie(retires=[('T1', 2021)]), _pme(non=(2023, 2024)), JUSQU_AU)
    assert r['refus'] == '' and len(r['echeances']) == 6 and all(e['statut'] == 'refusee' for e in r['echeances'])
    assert r['note_plafond'] == ''

def _serie_base_cent(valeur_2021):
    """Documentation retirée de la version publique."""
    return _serie(valeurs={('T1', 2020): '100.00', ('T1', 2021): valeur_2021})

def test_plafond_du_bail_limite_exacte_permise():

    r = calculer_chaine_commerciale(_refs(base_valeur='100.00', plafond_contractuel_pct='8'), _serie_base_cent('108.00'),
                                    _pme(non=(2023, 2024)), date(2021, 12, 31))
    e21 = _par_date(r)['2021-09-20']
    assert e21['statut'] == 'calculee' and e21['loyer_apres'] == 3392928
    assert r['note_plafond'] == M_PLAFOND_VERIFIE.format(plafond='8')

    r = calculer_chaine_commerciale(_refs(base_valeur='100.00', plafond_contractuel_pct='7.99'),
                                    _serie_base_cent('108.00'), _pme(), date(2021, 12, 31))
    assert _par_date(r)['2021-09-20']['statut'] == 'refusee'
    assert _par_date(r)['2021-09-20']['motif'] == M_PLAFOND_DEPASSE.format(hausse='8,00', date='20/09/2021',
                                                                              plafond='7,99')

def test_plafond_compare_les_loyers_jamais_un_pourcentage_arrondi():

    serie = _serie(valeurs={('T1', 2020): '1000.00', ('T1', 2021): '1080.04'})
    r = calculer_chaine_commerciale(_refs(base_valeur='1000.00', plafond_contractuel_pct='8'), serie, _pme(),
                                    date(2021, 12, 31))
    e21 = _par_date(r)['2021-09-20']
    assert e21['statut'] == 'refusee' and r['note_plafond'] == ''
    assert e21['motif'] == M_PLAFOND_DEPASSE.format(hausse='8,004', date='20/09/2021', plafond='8')
    assert depasse_le_plafond(3141600, 3392928, Decimal('8')) is False
    assert depasse_le_plafond(3141600, 3392929, Decimal('8')) is True
    assert depasse_le_plafond(3141600, 3000000, Decimal('8')) is False

@pytest.mark.parametrize('saisi', ['abc', '0', '-1', '150', 'nan', 'inf'])
def test_plafond_illisible_refuse_tout(saisi):
    r = calculer_chaine_commerciale(_refs(plafond_contractuel_pct=saisi), _serie(), _pme(), JUSQU_AU)
    assert r['refus'] == M_PLAFOND_ILLISIBLE and r['echeances'] == []
    assert plafond_du_bail(_refs(plafond_contractuel_pct=saisi)) is False
    assert plafond_du_bail(_refs(plafond_contractuel_pct='  ')) is None

def test_purete_du_module_de_calcul():
    source = (Path(__file__).resolve().parent.parent / 'db' / 'indexation_commerciale_chaine.py').read_text(
        encoding='utf-8')
    for noeud in ast.walk(ast.parse(source)):
        if isinstance(noeud, ast.Name):
            assert noeud.id not in ('request', 'conn', 'float', 'round'), noeud.id
        if isinstance(noeud, ast.arg):
            assert noeud.arg not in ('request', 'conn'), noeud.arg
        if isinstance(noeud, ast.Attribute):
            assert noeud.attr not in ('execute', 'request', 'conn'), noeud.attr
        if isinstance(noeud, ast.Constant):
            assert not isinstance(noeud.value, float), noeud.value

def _connexion(chemin):
    conn = sqlite3.connect(chemin)
    return conn

def _dates_en_base(chemin):
    conn = _connexion(chemin)
    try:
        return dict(conn.execute("SELECT annee, publie_le FROM series_ilc_verifiees "
                                 "WHERE indice='ILC' AND trimestre='T1'").fetchall())
    finally:
        conn.close()

def _remettre_a_null(chemin):
    conn = _connexion(chemin)
    try:
        conn.execute("UPDATE series_ilc_verifiees SET publie_le=NULL, numero_ir=NULL WHERE indice='ILC' "
                     "AND trimestre='T1' AND annee IN (2019, 2021, 2022, 2023, 2024)")
        conn.commit()
    finally:
        conn.close()

def _migrer(chemin):
    conn = _connexion(chemin)
    try:
        ic.migrer_dates_ilc_t1(conn)
        conn.commit()
    finally:
        conn.close()

def test_migration_apres_init_db_les_8_dates(db_test):
    assert _dates_en_base(db_test) == DATES_T1_EN_BASE

def test_migration_depuis_des_dates_nulles(db_test):
    _remettre_a_null(db_test)
    assert _dates_en_base(db_test)[2021] is None
    _migrer(db_test)
    assert _dates_en_base(db_test) == DATES_T1_EN_BASE
    conn = _connexion(db_test)
    try:

        assert conn.execute("SELECT COUNT(*) FROM journal_audit WHERE entite_type='serie_ilc'").fetchone()[0] == 0
        assert conn.execute("SELECT numero_ir FROM series_ilc_verifiees WHERE indice='ILC' AND trimestre='T1' "
                            "AND annee=2024").fetchone()[0] == '167'
    finally:
        conn.close()

def test_migration_date_differente_gardee_et_journalisee(db_test):
    conn = _connexion(db_test)
    try:
        conn.execute("UPDATE series_ilc_verifiees SET publie_le='2021-06-30' WHERE indice='ILC' "
                     "AND trimestre='T1' AND annee=2021")
        conn.commit()
    finally:
        conn.close()
    _migrer(db_test)
    assert _dates_en_base(db_test)[2021] == '2021-06-30'
    conn = _connexion(db_test)
    try:
        lignes = conn.execute("SELECT entite_id, detail_avant, detail_apres FROM journal_audit "
                              "WHERE type_action='ecart_date_indice'").fetchall()
    finally:
        conn.close()
    assert lignes == [('ILC-T1-2021', '2021-06-30', '2021-06-23')]

def test_migration_idempotente_deux_passages(db_test):
    _remettre_a_null(db_test)
    _migrer(db_test)
    conn = _connexion(db_test)
    try:
        avant = (conn.execute("SELECT * FROM series_ilc_verifiees ORDER BY indice, annee, trimestre").fetchall(),
                 conn.execute("SELECT COUNT(*) FROM journal_audit").fetchone()[0])
    finally:
        conn.close()
    _migrer(db_test)
    conn = _connexion(db_test)
    try:
        apres = (conn.execute("SELECT * FROM series_ilc_verifiees ORDER BY indice, annee, trimestre").fetchall(),
                 conn.execute("SELECT COUNT(*) FROM journal_audit").fetchone()[0])
    finally:
        conn.close()
    assert avant == apres

def test_migration_derniere_du_registre_non_tolerante():

    ids = [m[0] for m in schema.MIGRATIONS_VERSIONNEES]
    i_dates, i_preuves = ids.index(ic.MIGRATION_DATES_ILC_ID), ids.index(ic.MIGRATION_PREUVES_COMMERCIALES_ID)
    assert ids.index(schema.ID_MIGRATION_TVALOY_L7T1C_ADRESSE_PRENEUR) < i_dates < i_preuves
    identifiant, fonction, tolerante = schema.MIGRATIONS_VERSIONNEES[i_dates]
    assert identifiant == ic.MIGRATION_DATES_ILC_ID == '20261209_dates_ilc_t1'
    assert fonction is ic.migrer_dates_ilc_t1
    assert tolerante is False
    assert [m[0] for m in schema.MIGRATIONS_VERSIONNEES].count(identifiant) == 1

def test_douze_termes_egaux_arrondis_sans_terme_d_ajustement():
    """Documentation retirée de la version publique."""
    r = calculer_chaine_commerciale(_refs(), _serie(), _pme(non=(2023, 2024)), JUSQU_AU)
    cles = {'date_effet', 'indice_ancien', 'indice_nouveau', 'facteur', 'plafonne', 'loyer_avant', 'loyer_apres',
            'terme_mensuel', 'ecart_arrondi_annuel', 'publication_tardive', 'statut', 'motif'}
    assert all(set(e) == cles for e in r['echeances'])
    e26 = _par_date(r)['2026-09-20']
    assert e26['terme_mensuel'] == 304663 and 12 * e26['terme_mensuel'] == 3655956
    assert e26['ecart_arrondi_annuel'] == 12 * e26['terme_mensuel'] - e26['loyer_apres'] == -9

@pytest.mark.parametrize('loyer_base', [3000000, 2765431, 3141600, 1234567])
def test_plafond_du_bail_egal_au_plafond_pme_n_est_jamais_depasse(loyer_base):
    """Documentation retirée de la version publique."""
    r = calculer_chaine_commerciale(_refs(loyer_base=loyer_base, plafond_contractuel_pct='3.5'), _serie(),
                                    _pme(oui=(2023, 2024)), JUSQU_AU)
    assert [e['statut'] for e in r['echeances']] == ['calculee'] * 6

def test_plafond_un_centime_au_dessus_du_loyer_au_plafond_est_un_depassement():

    assert depasse_le_plafond(2898551, 3000000, Decimal('3.5')) is False
    assert depasse_le_plafond(2898551, 3000001, Decimal('3.5')) is True

    assert depasse_le_plafond(10010, 10360, Decimal('3.5')) is False and depasse_le_plafond(10010, 10361, Decimal('3.5')) is True
    assert depasse_le_plafond(1000, 1001, Decimal('0.05')) is False and depasse_le_plafond(1000, 1002, Decimal('0.05')) is True
