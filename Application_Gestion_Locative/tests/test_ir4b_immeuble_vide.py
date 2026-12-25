"""Documentation retirée de la version publique."""
import importlib.util
from pathlib import Path

import pytest

import db.constats_charges as cc
from db.constats_charges import _collecter, _collecter_occupation, _intervalles_bien, biens_sans_occupation, jours_vacants
from tests.ir4_outils import N, SOC, bien, preter, societe, sql

APP = Path(__file__).resolve().parent.parent
AUTRE = 'SOC-AUT'
ANNEES = (N - 1, N, N + 1)

BIENS_SOC = ['P-ARC', 'P-ENT', 'P-HIS', 'P-INV', 'P-OCC', 'P-PRE', 'P-SOR', 'P-SSD', 'P-VID']
TOUS_LES_BIENS = BIENS_SOC + ['AUT']

ATTENDU = {
    N - 1: ['P-ARC', 'P-ENT', 'P-INV', 'P-PRE', 'P-VID', 'AUT'],
    N: ['P-ARC', 'P-HIS', 'P-INV', 'P-PRE', 'P-VID', 'AUT'],
    N + 1: ['P-ARC', 'P-HIS', 'P-INV', 'P-PRE', 'P-SOR', 'P-VID', 'AUT'],
}

def _semer_panel(db):
    societe(db, SOC)
    societe(db, AUTRE)
    for id_bien in ('P-VID', 'P-SSD', 'P-SOR', 'P-PRE', 'P-OCC', 'P-INV', 'P-HIS', 'P-ENT', 'P-ARC'):
        bien(db, id_bien, SOC, 'Maison', 'Loué')
    bien(db, 'AUT', AUTRE, 'Maison', 'Loué')
    ligne = ("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
             "date_expiration_bail, statut_locataire, archive) VALUES (?, ?, ?, ?, ?, ?, ?)")

    for ident, id_bien, entree, expiration, statut, archive in [
            ('L3', 'P-SOR', f'{N - 6}-01-01', f'{N}-03-31', 'Sorti', 0),
            ('L1', 'P-OCC', f'{N - 5}-01-01', '', 'Actif', 0),
            ('L9', 'AUT', f'{N - 5}-01-01', '', 'Actif', 0),
            ('L2', 'P-ENT', f'{N}-07-01', '', 'Actif', 0),
            ('L4', 'P-ARC', f'{N - 7}-01-01', '', 'Actif', 1),
            ('L5', 'P-SSD', f'{N - 4}-01-01', '', 'Sorti', 0)]:
        sql(db, ligne, (ident, 'Locataire ' + ident, id_bien, entree, expiration, statut, archive))

    for ident in ('L7', 'L8', 'L10'):
        sql(db, ligne, (ident, 'Ancien ' + ident, None, '', '', 'Sorti', 0))
    histo = "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin) VALUES (?, ?, ?, ?)"
    sql(db, histo, ('P-HIS', 'L7', f'{N - 1}-02-01', f'{N - 1}-11-30'))
    sql(db, histo, ('AUT', 'L10', f'{N}-01-01', f'{N}-12-31'))
    sql(db, histo, ('P-INV', 'L8', f'{N}-05-01', f'{N}-04-01'))
    preter(db, 'P-PRE', f'{N - 5}-01-01', '', 'X.')

def _historique_trie(faits):
    return sorted(faits['historique'], key=lambda h: repr(sorted(h.items())))

def _pareil(vu_par_collecter, vu_par_lecteur):
    """Documentation retirée de la version publique."""
    return (vu_par_collecter['locataires'] == vu_par_lecteur['locataires']
            and _historique_trie(vu_par_collecter) == _historique_trie(vu_par_lecteur))

def _sans_occupation_vu_par_collecter(annee, ids):
    """Documentation retirée de la version publique."""
    faits = _collecter(SOC, annee)
    sans = []
    for id_bien in ids:
        intervalles = _intervalles_bien(id_bien, faits)
        if not intervalles or jours_vacants(intervalles, annee)[0] == jours_vacants(intervalles, annee)[1]:
            sans.append(id_bien)
    return sans

@pytest.mark.parametrize('annee', ANNEES)
def test_c28_parite_des_locataires_et_de_l_historique(db_test, annee):
    _semer_panel(db_test)
    ancien, neuf = _collecter(SOC, annee), _collecter_occupation(SOC)
    assert set(neuf) == {'locataires', 'historique'}
    assert ancien['locataires'] == neuf['locataires']
    assert _historique_trie(ancien) == _historique_trie(neuf)

    assert [l['id_locataire'] for l in neuf['locataires']] == ['L1', 'L2', 'L3', 'L4', 'L5']
    assert len(neuf['historique']) == 2

def test_c28_l_autre_societe_est_absente_des_deux_listes(db_test):
    _semer_panel(db_test)
    neuf = _collecter_occupation(SOC)
    assert 'L9' not in {l['id_locataire'] for l in neuf['locataires']}
    assert 'AUT' not in {h['id_bien'] for h in neuf['historique']}
    autre = _collecter_occupation(AUTRE)
    assert [l['id_locataire'] for l in autre['locataires']] == ['L9']
    assert [h['id_bien'] for h in autre['historique']] == ['AUT']

@pytest.mark.parametrize('id_bien, annee, attendu', [
    ('P-OCC', N, (0, 365)),
    ('P-ENT', N, (181, 365)),
    ('P-SOR', N, (275, 365)),
    ('P-HIS', N - 1, (62, 366)),
    ('P-HIS', N, (365, 365)),
    ('P-SSD', N + 1, (0, 365)),
])
def test_c28_jours_vacants_vus_par_collecter(db_test, id_bien, annee, attendu):
    _semer_panel(db_test)
    faits = _collecter(SOC, annee)
    assert jours_vacants(_intervalles_bien(id_bien, faits), annee) == attendu

@pytest.mark.parametrize('annee', ANNEES)
def test_c28_biens_sans_occupation_attendus_a_la_main(db_test, annee):
    _semer_panel(db_test)
    assert biens_sans_occupation(SOC, annee, TOUS_LES_BIENS) == [b for b in TOUS_LES_BIENS if b in ATTENDU[annee]]

@pytest.mark.parametrize('annee', ANNEES)
def test_c28_le_lecteur_neuf_concorde_bien_par_bien_avec_collecter(db_test, annee):
    _semer_panel(db_test)
    for id_bien in TOUS_LES_BIENS:
        vu_par_collecter = id_bien in _sans_occupation_vu_par_collecter(annee, [id_bien])
        vu_par_le_lecteur = id_bien in biens_sans_occupation(SOC, annee, [id_bien])
        assert vu_par_collecter == vu_par_le_lecteur == (id_bien in ATTENDU[annee]), (id_bien, annee)

def test_c28_les_trois_annees_donnent_trois_listes_differentes(db_test):
    _semer_panel(db_test)
    listes = [tuple(biens_sans_occupation(SOC, a, TOUS_LES_BIENS)) for a in ANNEES]
    assert len(set(listes)) == 3

def test_le_panel_compte_dix_biens_dont_un_pret_un_vide_un_occupe(db_test):
    _semer_panel(db_test)
    assert len(TOUS_LES_BIENS) == 10
    ids = {r[0] for r in sql(db_test, "SELECT id_bien FROM biens")}
    assert set(TOUS_LES_BIENS) <= ids
    assert 'P-OCC' not in biens_sans_occupation(SOC, N, TOUS_LES_BIENS)
    assert {'P-PRE', 'P-VID'} <= set(biens_sans_occupation(SOC, N, TOUS_LES_BIENS))

def test_sans_bien_demande_rien_n_est_rendu(db_test):
    _semer_panel(db_test)
    assert biens_sans_occupation(SOC, N, []) == []

def _copie_mutee(tmp_path, nom, ancien, nouveau):
    """Documentation retirée de la version publique."""
    source = (APP / 'db' / 'constats_charges.py').read_text(encoding='utf-8')
    debut, fin = source.index('def _collecter_occupation('), source.index('def biens_sans_occupation(')
    corps = source[debut:fin]
    assert corps.count(ancien) == 1, (nom, corps.count(ancien))
    chemin = tmp_path / f'constats_charges_mute_{nom}.py'
    chemin.write_text(source[:debut] + corps.replace(ancien, nouveau) + source[fin:], encoding='utf-8')
    spec = importlib.util.spec_from_file_location(f'constats_charges_mute_{nom}', chemin)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

MUTATIONS = {
    'sans_filtre_locataires': ('WHERE b.id_societe = ? ORDER BY l.id_locataire', 'WHERE ? IS NOT NULL ORDER BY l.id_locataire'),
    'sans_filtre_historique': ('WHERE b.id_societe = ?\n    """, (id_societe,))\n    return', 'WHERE ? IS NOT NULL\n    """, (id_societe,))\n    return'),
    'sans_tri': (' ORDER BY l.id_locataire', ''),
    'sans_depart': ("l['depart'] = date_depart_fiscale(l['id_locataire'])", "l['depart'] = None"),
    'sans_colonne': ('l.statut_locataire, ', ''),
}

def test_temoin_la_copie_non_falsifiee_garde_la_parite(db_test, tmp_path):
    _semer_panel(db_test)
    copie = _copie_mutee(tmp_path, 'intacte', 'WHERE b.id_societe = ? ORDER BY', 'WHERE b.id_societe = ? ORDER BY')
    assert _pareil(_collecter(SOC, N), copie._collecter_occupation(SOC))

@pytest.mark.parametrize('nom', sorted(MUTATIONS))
def test_temoin_une_copie_falsifiee_fait_tomber_la_parite(db_test, tmp_path, nom):
    _semer_panel(db_test)
    ancien, nouveau = MUTATIONS[nom]
    copie = _copie_mutee(tmp_path, nom, ancien, nouveau)
    assert not _pareil(_collecter(SOC, N), copie._collecter_occupation(SOC)), nom

def test_temoin_la_boucle_depart_retiree_change_la_liste_de_2026(db_test, tmp_path):
    _semer_panel(db_test)
    copie = _copie_mutee(tmp_path, 'depart_2026', *MUTATIONS['sans_depart'])
    assert 'P-SOR' in biens_sans_occupation(SOC, N + 1, TOUS_LES_BIENS)
    faits = copie._collecter_occupation(SOC)
    intervalles = _intervalles_bien('P-SOR', faits)
    assert jours_vacants(intervalles, N + 1) == (0, 365)

def test_c28_le_lecteur_neuf_n_est_pas_appele_par_collecter():
    import inspect
    assert '_collecter_occupation' not in inspect.getsource(cc._collecter)
    assert '_collecter(' not in inspect.getsource(cc.biens_sans_occupation)

from db.fiscal.immeubles_2072 import (  # noqa: E402
    STATUT_DU_RANG, annexes_par_immeuble, controle_annexes, decision_statut_immeuble, decisions_du_cadre,
    repartir_charges_communes,
)
from db.repartition import repartir_detail  # noqa: E402
from tests.test_ir4b_calcul import (  # noqa: E402
    BQ, CHARGES, HON, LOGC, PAR_BIEN, PNO, TF, _chaque_charge_exacte, _charge, _l, _repartir, _societe, _somme_exacte,
)

PAR_BIEN5 = dict(PAR_BIEN, GAR0=_l(c227=15000))
ORDRE5 = ('B2', 'B3', 'GAR', 'GAR0', 'LOG')
K6 = {'id_cle': 6, 'nom': 'B2 et GAR0', 'note': '', 'archive': 0, 'parts': {'B2': 5000, 'GAR0': 5000}, 'nb_emplois': 0}

def _cadre5(etat_gar0):
    return [('B2', 'attribue'), ('B3', 'prete'), ('GAR', 'attribue'), ('GAR0', etat_gar0), ('LOG', 'attribue')]

def _gar0(etat, **options):
    return _repartir(_cadre5(etat), par_bien=PAR_BIEN5, **options)[0]

def _revenus5(sortie):
    return [sortie['par_immeuble'][c]['261'] for c in ORDRE5]

def test_gar0_a_renseigner_il_compte_et_sa_part_reste_non_attribuee_en_attente():
    s = _gar0('a_renseigner')
    tf = _charge(s, 'D-TF-COM')
    assert (tf['parts'], tf['reste'], tf['motifs_reste']) == ({'B2': 24000, 'GAR': 24000, 'LOG': 24000}, 48000, ['prete', 'a_renseigner'])
    assert tf['restes'] == {'prete': 24000, 'a_renseigner': 24000} and (tf['en_attente'], tf['reste_hors_attente']) == (24000, 24000)
    lg = _charge(s, 'D-LOG-COM')
    assert (lg['parts'], lg['reste']) == ({'B2': 2001, 'GAR': 2000, 'LOG': 2000}, 4000)
    assert [s['par_immeuble'][c]['221'] for c in ORDRE5] == [15002, 0, 15000, 0, 15000]
    gar0 = s['par_immeuble']['GAR0']
    assert (gar0['227'], gar0['221'], gar0['261']) == (15000, 0, -15000)
    assert s['non_attribue'] == {'prete': 45000, 'absent': 0, 'a_renseigner': 45000, 'non_offert': 0, 'aucun_participant': 0}
    assert s['restes_par_immeuble'] == {'B3': 45000, 'GAR0': 45000} and s['lignes_fermees'] == []
    assert _chaque_charge_exacte(s) and _somme_exacte(s, PAR_BIEN5)

def test_gar0_oui_offert_sa_part_lui_revient():
    s = _gar0('attribue')
    tf = _charge(s, 'D-TF-COM')
    assert (tf['parts'], tf['reste']) == ({'B2': 24000, 'GAR': 24000, 'GAR0': 24000, 'LOG': 24000}, 24000)
    gar0 = s['par_immeuble']['GAR0']
    assert [gar0[c] for c in ('221', '223', '227', '240', '261')] == [15000, 6000, 39000, 60000, -60000]
    assert s['non_attribue'] == {'prete': 45000, 'absent': 0, 'a_renseigner': 0, 'non_offert': 0, 'aucun_participant': 0}
    assert sum(c['en_attente'] for c in s['charges']) == 0 and s['colonnes_reste']['en_attente'] is False
    assert _chaque_charge_exacte(s) and _somme_exacte(s, PAR_BIEN5)

def test_gar0_non_il_ne_compte_pas_la_charge_se_partage_entre_les_autres():
    s = _gar0('non_offert')
    tf = _charge(s, 'D-TF-COM')
    assert (tf['parts'], tf['reste'], tf['motifs_reste']) == ({'B2': 30000, 'GAR': 30000, 'LOG': 30000}, 30000, ['prete'])
    sans, _ = _repartir()
    for code in ('221', '223', '227'):
        assert [s['par_immeuble'][c][code] for c in ('B2', 'B3', 'GAR', 'LOG')] == [sans['par_immeuble'][c][code] for c in ('B2', 'B3', 'GAR', 'LOG')]
    assert s['par_immeuble']['GAR0']['261'] == -15000
    assert s['non_attribue'] == {'prete': 56250, 'absent': 0, 'a_renseigner': 0, 'non_offert': 0, 'aucun_participant': 0}
    assert _chaque_charge_exacte(s) and _somme_exacte(s, PAR_BIEN5)

def test_gar0_separation_des_trois_etats_et_des_lectures_candidates():
    pr, po, pn = _gar0('a_renseigner'), _gar0('attribue'), _gar0('non_offert')
    assert pr['par_immeuble']['B2']['227'] != pn['par_immeuble']['B2']['227']
    assert pr['par_immeuble']['GAR0']['261'] != po['par_immeuble']['GAR0']['261']
    assert pr['non_attribue']['a_renseigner'] != po['non_attribue']['a_renseigner']
    compte_quand_meme = _gar0('a_renseigner')
    assert pn['par_immeuble']['B2']['227'] != compte_quand_meme['par_immeuble']['B2']['227']
    redistribue = 50000 + repartir_detail(120000, [1, 1, 1])[0][0]
    assert pr['par_immeuble']['B2']['227'] != redistribue
    assert (pr['par_immeuble']['B2']['227'], pn['par_immeuble']['B2']['227'], redistribue) == (74000, 80000, 90000)
    assert len({tuple(sum(l[c] for l in s['par_immeuble'].values()) + s['non_reparti'][c] for c in ('211', '240', '261'))
                for s in (pr, po, pn)}) == 1

@pytest.mark.parametrize('etat, parts, motifs', [
    ('a_renseigner', {'B2': 60000}, ['a_renseigner']),
    ('attribue', {'B2': 60000, 'GAR0': 60000}, []),
    ('non_offert', {'B2': 60000}, ['non_offert'])])
def test_gar0_une_cle_qui_nomme_l_immeuble_vide_meme_regle_de_pose(etat, parts, motifs):
    s = _gar0(etat, choix={('depense', 'D-TF-COM'): 6}, cles=[K6])
    tf = _charge(s, 'D-TF-COM')
    assert (tf['parts'], tf['motifs_reste']) == (parts, motifs)
    assert _chaque_charge_exacte(s) and _somme_exacte(s, PAR_BIEN5)

def test_gar0_la_part_de_chaque_immeuble_vide_n_est_jamais_le_total_a_renseigner():
    par_bien = dict(PAR_BIEN5, A0=_l())
    cadre = [('A0', 'a_renseigner'), ('B2', 'attribue'), ('B3', 'prete'), ('GAR', 'attribue'), ('GAR0', 'a_renseigner'), ('LOG', 'attribue')]
    s, _ = _repartir(cadre, par_bien=par_bien)
    assert (s['restes_par_immeuble']['A0'], s['restes_par_immeuble']['GAR0'], s['non_attribue']['a_renseigner'],
            s['non_attribue']['prete']) == (37501, 37500, 75001, 37501)
    assert s['restes_par_immeuble']['A0'] + s['restes_par_immeuble']['GAR0'] == s['non_attribue']['a_renseigner']
    bq = _charge(s, 'D-BQ-COM')
    assert (bq['en_attente'], bq['reste_hors_attente']) == (834 + 833, 834)
    assert bq['en_attente'] != bq['reste_hors_attente']
    assert _chaque_charge_exacte(s) and _somme_exacte(s, par_bien)

def test_gar0_par_charge_les_colonnes_montant_attribue_en_attente_non_attribue():
    s = _gar0('a_renseigner')
    lignes = [(c['id'], c['montant'], sum(c['parts'].values()), c['en_attente'], c['reste_hors_attente']) for c in s['charges'] if c['repartissable']]
    assert lignes == [('D-HON-COM', 60000, 36000, 12000, 12000), ('D-LOG-COM', 10001, 6001, 2000, 2000),
                      ('D-BQ-COM', 5001, 3001, 1000, 1000), ('D-PNO-COM', 30000, 18000, 6000, 6000),
                      ('D-TF-COM', 120000, 72000, 24000, 24000)]
    assert s['colonnes_reste'] == {'en_attente': True, 'non_attribue': True}
    assert sum(c['en_attente'] for c in s['charges']) == s['non_attribue']['a_renseigner'] == 45000

def test_colonnes_reste_se_lit_cellule_par_cellule_jamais_sur_une_somme():
    """Documentation retirée de la version publique."""
    par_bien = {c: _l(c211=1) for c in ('A', 'B')}
    par_bien[''] = _l(c221=0)
    cadre = [('A', 'attribue'), ('B', 'prete')]
    charges = [dict(HON, id='X1', montant=1000), dict(HON, id='X2', montant=-1000)]
    s, _ = _repartir(cadre, charges, par_bien=par_bien)
    assert s['non_attribue']['prete'] == 0
    assert s['colonnes_reste'] == {'en_attente': False, 'non_attribue': True}

PAR_BIEN1 = {'GAR0': _l(c227=15000), '': PAR_BIEN['']}
AUCUN = {'prete': 0, 'absent': 0, 'a_renseigner': 0, 'non_offert': 0, 'aucun_participant': 225002}

def test_aucun_participant_un_seul_immeuble_non_offert():
    s, _ = _repartir([('GAR0', 'non_offert')], par_bien=PAR_BIEN1)
    sans_regul = [c for c in s['charges'] if c['repartissable']]
    assert [(c['id'], c['parts'], c['reste'], c['motifs_reste']) for c in sans_regul] == [
        ('D-HON-COM', {}, 60000, ['aucun_participant']), ('D-LOG-COM', {}, 10001, ['aucun_participant']),
        ('D-BQ-COM', {}, 5001, ['aucun_participant']), ('D-PNO-COM', {}, 30000, ['aucun_participant']),
        ('D-TF-COM', {}, 120000, ['aucun_participant'])]
    assert s['non_attribue'] == AUCUN and s['lignes_fermees'] == []
    assert s['par_immeuble']['GAR0']['261'] == -15000
    assert all(c['restes'] == {'aucun_participant': c['montant']} for c in sans_regul)
    assert all((c['en_attente'], c['reste_hors_attente']) == (0, c['montant']) for c in sans_regul)
    assert _chaque_charge_exacte(s) and _somme_exacte(s, PAR_BIEN1)
    assert s['restes_par_immeuble'] == {}

def test_aucun_participant_deux_immeubles_tous_deux_non_offerts():
    par_bien = {'GAR0': _l(c227=15000), 'GARB': _l(), '': PAR_BIEN['']}
    s, _ = _repartir([('GAR0', 'non_offert'), ('GARB', 'non_offert')], par_bien=par_bien)
    assert s['non_attribue'] == AUCUN and _chaque_charge_exacte(s) and _somme_exacte(s, par_bien)
    assert s['par_immeuble']['GAR0']['261'] == -15000 and s['par_immeuble']['GARB']['261'] == 0

def test_aucun_participant_un_pret_et_un_non_offert_le_pret_est_le_seul_participant():
    par_bien = {'B3': _l(), 'GAR0': _l(c227=15000), '': PAR_BIEN['']}
    s, _ = _repartir([('B3', 'prete'), ('GAR0', 'non_offert')], par_bien=par_bien)
    assert s['non_attribue'] == dict(AUCUN, prete=225002, aucun_participant=0)
    assert _charge(s, 'D-TF-COM')['motifs_reste'] == ['prete'] and _chaque_charge_exacte(s)

def test_aucun_participant_ne_nait_que_des_parts_egales_une_cle_a_toujours_une_part():
    s, _ = _repartir([('GAR0', 'non_offert')], par_bien=PAR_BIEN1, choix={('depense', 'D-TF-COM'): 6}, cles=[K6])
    tf = _charge(s, 'D-TF-COM')
    assert (tf['parts'], tf['restes'], tf['reste']) == ({}, {'absent': 60000, 'non_offert': 60000}, 120000)
    assert s['non_attribue']['aucun_participant'] == 105002
    assert s['non_attribue']['absent'] == 60000 and s['non_attribue']['non_offert'] == 60000
    assert _chaque_charge_exacte(s) and _somme_exacte(s, PAR_BIEN1)

def test_aucun_participant_separation_reste_entier_ou_reste_nul():
    s, _ = _repartir([('GAR0', 'non_offert')], par_bien=PAR_BIEN1)
    entier = _charge(s, 'D-TF-COM')['reste']
    assert entier != 0 and entier == 120000
    assert sum(_charge(s, 'D-TF-COM')['parts'].values()) + entier == _charge(s, 'D-TF-COM')['montant']

@pytest.mark.parametrize('etat', ['a_renseigner', 'attribue', 'non_offert'])
@pytest.mark.parametrize('choix_cle', [False, True])
def test_chaque_charge_attribue_plus_non_attribue_egale_la_charge(etat, choix_cle):
    options = {'choix': {('depense', c['id']): 6 for c in (HON, LOGC, BQ, PNO, TF)}, 'cles': [K6]} if choix_cle else {}
    s = _gar0(etat, **options)
    for c in s['charges']:
        if c['repartissable']:
            assert sum(c['parts'].values()) + c['reste'] == c['montant'], c['id']
            assert c['reste'] == sum(c['restes'].values()) == c['en_attente'] + c['reste_hors_attente'], c['id']
    assert _somme_exacte(s, PAR_BIEN5)

N_ANNEE = 2025

def _st(retire=False, occupe=False, reponse='', dates=(), a_un_logement=False):
    return decision_statut_immeuble(retire, occupe, reponse, list(dates), N_ANNEE, a_un_logement)['statut']

def test_statut_20_1_les_bords_de_la_date():
    assert [_st(dates=d) for d in ([], ['2025-12-31'], ['2026-01-01'])] == ['a_renseigner', 'attribue', 'a_renseigner']

def test_statut_20_2_une_date_anterieure_ou_une_seule_date_lisible_suffit():
    assert [_st(dates=d) for d in (['2019-03-01'], ['2026-06-01', '2024-01-15'])] == ['attribue', 'attribue']
    assert _st(dates=['', '']) == 'a_renseigner'

def test_statut_20_3_non_offert_l_emporte_sur_la_date():
    assert [_st(reponse='non_offert', dates=d) for d in (['2019-03-01'], [])] == ['non_offert', 'non_offert']

def test_statut_20_4_occupe_toujours_et_prete_toute_l_annee_d_abord():
    assert [_st(occupe=True, reponse='non_offert'), _st(occupe=True), _st(retire=True, occupe=True, reponse='non_offert')] == [
        'attribue', 'attribue', 'prete']

def test_statut_20_5_la_reponse_offert_d_un_immeuble_sans_logement():
    assert _st(reponse='offert') == 'attribue'

def test_statut_23_1_offert_ne_vaut_que_sans_logement_verifie_a_la_lecture():
    cas = [(([], False), 'attribue'), (([], True), 'a_renseigner'), ((['2025-12-31'], True), 'attribue'),
           ((['2026-01-01'], True), 'a_renseigner')]
    assert [_st(reponse='offert', dates=d, a_un_logement=l) for (d, l), _ in cas] == [attendu for _, attendu in cas]

def test_statut_23_2_la_priorite_en_six_rangs_chaque_rang_decide_a_son_tour():
    cas = [
        (dict(retire=True, reponse='offert', a_un_logement=True), 1, 'prete'),
        (dict(occupe=True, reponse='offert', a_un_logement=True), 2, 'attribue'),
        (dict(reponse='non_offert', dates=['2019-03-01'], a_un_logement=True), 3, 'non_offert'),
        (dict(reponse='non_offert', a_un_logement=False), 3, 'non_offert'),
        (dict(reponse='offert', dates=['2026-01-01'], a_un_logement=False), 4, 'attribue'),
        (dict(dates=['2019-03-01'], a_un_logement=True), 5, 'attribue'),
        (dict(), 6, 'a_renseigner')]
    for faits, rang, statut in cas:
        decision = decision_statut_immeuble(faits.get('retire', False), faits.get('occupe', False), faits.get('reponse', ''),
                                            faits.get('dates', []), N_ANNEE, faits.get('a_un_logement', False))
        assert (decision['rang'], decision['statut']) == (rang, statut), faits
        assert STATUT_DU_RANG[decision['rang']] == decision['statut']
    assert sorted(set(STATUT_DU_RANG)) == [1, 2, 3, 4, 5, 6]

def test_statut_les_rangs_4_et_5_ne_se_recouvrent_jamais_sur_toutes_les_combinaisons():
    """Documentation retirée de la version publique."""
    for reponse in ('', 'offert', 'non_offert'):
        for logement in (False, True):
            for dates in ([], ['2019-03-01'], ['2026-01-01']):
                d = decision_statut_immeuble(False, False, reponse, dates, N_ANNEE, logement)
                if d['rang'] == 4:
                    assert logement is False
                assert d['par_date'] == (d['rang'] == 5)
                assert (d['date_offre'] != '') == (d['rang'] == 5)

def test_statut_date_offre_est_la_plus_ancienne_des_dates_retenues():
    d = decision_statut_immeuble(False, False, '', ['2024-01-15', '2019-03-01', '2026-06-01'], N_ANNEE, True)
    assert (d['rang'], d['par_date'], d['date_offre']) == (5, True, '2019-03-01')
    d = decision_statut_immeuble(False, False, '', ['2026-06-01'], N_ANNEE, True)
    assert (d['rang'], d['par_date'], d['date_offre']) == (6, False, '')

def test_statut_separations_20a_20b_20c_23a_23b():
    def borne_stricte(dates):
        return 'attribue' if any(d < '2025-12-31' for d in dates) else 'a_renseigner'
    assert _st(dates=['2025-12-31']) != borne_stricte(['2025-12-31'])
    avant = _st(reponse='non_offert', dates=['2019-03-01'])
    assert avant != _st(dates=['2019-03-01'])
    assert _st(occupe=True, reponse='non_offert') != _st(reponse='non_offert')
    avec = _st(reponse='offert', a_un_logement=True)
    lecture_v21 = 'attribue'
    assert avec != lecture_v21 and _st(reponse='offert', a_un_logement=False) != avec

def test_decisions_et_statuts_du_cadre_gardent_l_ordre_du_cadre():
    faits = [dict(code='B2', occupe=True), dict(code='B3', retire=True),
             dict(code='GAR0', reponse='non_offert'), dict(code='APV', dates=['2025-03-01'], a_un_logement=True), dict(code='PK')]
    assert [(d['code'], d['statut']) for d in decisions_du_cadre(faits, N_ANNEE)] == [
        ('B2', 'attribue'), ('B3', 'prete'), ('GAR0', 'non_offert'), ('APV', 'attribue'), ('PK', 'a_renseigner')]
    assert [d['rang'] for d in decisions_du_cadre(faits, N_ANNEE)] == [2, 1, 3, 5, 6]

def test_23_3_gar0_parking_offert_puis_devenu_logement_la_part_redevient_en_attente():
    """Documentation retirée de la version publique."""
    sans = decision_statut_immeuble(False, False, 'offert', [], N_ANNEE, False)['statut']
    avec = decision_statut_immeuble(False, False, 'offert', [], N_ANNEE, True)['statut']
    assert (sans, avec) == ('attribue', 'a_renseigner')
    a, b = _gar0(sans), _gar0(avec)
    assert a['non_attribue']['a_renseigner'] == 0 and a['non_attribue']['prete'] == 45000
    assert b['non_attribue']['a_renseigner'] == 45000 and b['non_attribue']['prete'] == 45000

def test_les_quatre_cas_de_gar0_par_la_chaine_complete_statuts_puis_repartition():
    """Documentation retirée de la version publique."""
    base = [dict(code='B2', occupe=True), dict(code='B3', retire=True), dict(code='GAR', occupe=True)]
    fin = [dict(code='LOG', occupe=True)]
    montants = {}
    for nom, gar0 in (('renseigner', dict(code='GAR0')), ('offert', dict(code='GAR0', reponse='offert')),
                      ('non', dict(code='GAR0', reponse='non_offert'))):
        cadre = [(d['code'], d['statut']) for d in decisions_du_cadre(base + [gar0] + fin, N_ANNEE)]
        s, _ = _repartir(cadre, par_bien=PAR_BIEN5)
        montants[nom] = (s['par_immeuble']['GAR0']['261'], s['non_attribue']['prete'], s['non_attribue']['a_renseigner'])
    assert montants == {'renseigner': (-15000, 45000, 45000), 'offert': (-60000, 45000, 0), 'non': (-15000, 56250, 0)}
