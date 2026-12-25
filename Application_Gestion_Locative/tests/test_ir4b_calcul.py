"""Documentation retirée de la version publique."""
import pytest

from db.fiscal.immeubles_2072 import (
    LIBELLES_ANNEXE, annexes_par_immeuble, controle_annexes, repartir_charges_communes,
)
from db.repartition import repartir_detail

CODES = ('211', '221', '222', '223', '224', '225', '227', '229', '230', '250')

def _l(**valeurs):
    """Documentation retirée de la version publique."""
    lignes = {code: 0 for code in CODES}
    lignes.update({cle[1:]: v for cle, v in valeurs.items()})
    return lignes

PAR_BIEN = {
    'B2': _l(c211=720000, c222=2000, c227=50000),
    'B3': _l(),
    'GAR': _l(c211=96000, c222=2000),
    'LOG': _l(c211=960000, c222=2000, c223=30000, c229=90000, c250=200000),
    '': _l(c221=75002, c223=30000, c227=120000, c230=70000),
}

def _ch(ident, code, montant, origine='depense', repartissable=True, motif=''):
    return {'origine': origine, 'id': ident, 'code': code, 'montant': montant, 'date': '2025-06-01',
            'libelle': ident, 'repartissable': repartissable, 'motif': motif}

HON, LOGC, BQ = _ch('D-HON-COM', '221', 60000), _ch('D-LOG-COM', '221', 10001), _ch('D-BQ-COM', '221', 5001)
PNO, TF = _ch('D-PNO-COM', '223', 30000), _ch('D-TF-COM', '227', 120000)
REG = _ch('REG', '230', 70000, origine='regularisation', repartissable=False, motif='regularisation')
CHARGES = [HON, LOGC, BQ, PNO, TF, REG]

CADRE = [('B2', 'attribue'), ('B3', 'prete'), ('GAR', 'attribue'), ('LOG', 'attribue')]
ORDRE4 = ('B2', 'B3', 'GAR', 'LOG')

def _societe(par_bien):
    """Documentation retirée de la version publique."""
    s = {code: sum(l[code] for l in par_bien.values()) for code in CODES}
    s['215'] = s['211']
    s['240'] = s['221'] + s['222'] + s['223'] + s['224'] + s['225'] + s['227'] + s['229'] - s['230']
    s['261'] = s['215'] - s['240'] - s['250']
    return s

def _repartir(cadre=CADRE, charges=CHARGES, choix=None, cles=(), rattachements=None, reste_arrondi=None, par_bien=PAR_BIEN):
    rattachements = rattachements or {}
    annexes = annexes_par_immeuble({'par_bien': par_bien}, rattachements)
    sortie = repartir_charges_communes(annexes, cadre, charges, choix or {}, list(cles), rattachements, reste_arrondi or {})
    return sortie, annexes

def _charge(sortie, ident):
    return next(c for c in sortie['charges'] if c['id'] == ident)

def _montants(sortie, code, codes_immeubles=ORDRE4):
    return [sortie['par_immeuble'][c][code] for c in codes_immeubles]

def _chaque_charge_exacte(sortie):
    """Documentation retirée de la version publique."""
    return all(sum(c['parts'].values()) + c['reste'] == c['montant'] and c['reste'] == c['en_attente'] + c['reste_hors_attente']
               for c in sortie['charges'] if c['repartissable'] and not c['fermee'])

def _somme_exacte(sortie, par_bien=PAR_BIEN):
    """Documentation retirée de la version publique."""
    controle = controle_annexes(sortie, _societe(par_bien))
    return len(controle) == 12 and all(ligne['egal'] for ligne in controle)

def _modele_parts(montant, poids):
    return repartir_detail(abs(montant), poids)[0]

def test_c0_le_brut_avant_la_repartition():
    annexes = annexes_par_immeuble({'par_bien': PAR_BIEN}, {})
    assert [annexes['par_immeuble'][c]['261'] for c in ORDRE4] == [668000, 0, 94000, 638000]
    assert [annexes['non_reparti'][c] for c in ('221', '223', '227', '230', '261')] == [75002, 30000, 120000, 70000, -155002]
    assert _societe(PAR_BIEN)['261'] == 1244998

def test_c1_parts_egales_quatre_immeubles_le_prete_compte_et_sa_part_reste():
    sortie, _ = _repartir()
    assert _charge(sortie, 'D-TF-COM')['parts'] == {'B2': 30000, 'GAR': 30000, 'LOG': 30000}
    assert _charge(sortie, 'D-TF-COM')['reste'] == 30000
    assert _charge(sortie, 'D-TF-COM')['motifs_reste'] == ['prete']
    assert (_charge(sortie, 'D-LOG-COM')['parts'], _charge(sortie, 'D-LOG-COM')['reste']) == (
        {'B2': 2501, 'GAR': 2500, 'LOG': 2500}, 2500)
    assert (_charge(sortie, 'D-BQ-COM')['parts'], _charge(sortie, 'D-BQ-COM')['reste']) == (
        {'B2': 1251, 'GAR': 1250, 'LOG': 1250}, 1250)
    assert _montants(sortie, '221') == [18752, 0, 18750, 18750]
    assert _montants(sortie, '223') == [7500, 0, 7500, 37500]
    assert _montants(sortie, '227') == [80000, 0, 30000, 30000]
    assert _montants(sortie, '261') == [611748, 0, 37750, 581750]
    assert [sortie['non_reparti'][c] for c in ('221', '223', '227', '230', '240', '261')] == [18750, 7500, 30000, 70000, -13750, 13750]
    assert sortie['lignes_fermees'] == []
    assert sortie['non_attribue'] == {'prete': 56250, 'absent': 0, 'a_renseigner': 0, 'non_offert': 0, 'aucun_participant': 0}
    assert _chaque_charge_exacte(sortie) and _somme_exacte(sortie)
    assert sortie['defaut_applique'] is True

def test_c1_forme_de_la_sortie_et_brut_non_modifie():
    annexes = annexes_par_immeuble({'par_bien': PAR_BIEN}, {})
    avant = {c: dict(l) for c, l in annexes['par_immeuble'].items()}, dict(annexes['non_reparti'])
    sortie = repartir_charges_communes(annexes, CADRE, CHARGES, {}, [], {}, {})
    assert ({c: dict(l) for c, l in annexes['par_immeuble'].items()}, dict(annexes['non_reparti'])) == avant
    assert set(sortie) == {'par_immeuble', 'non_reparti', 'biens', 'ordre', 'locaux_forfait', 'charges', 'lignes_fermees',
                           'non_attribue', 'defaut_applique', 'colonnes_reste', 'restes_par_immeuble'}
    assert 'repartition' not in sortie
    assert sortie['ordre'] == annexes['ordre'] and sortie['biens'] == annexes['biens']
    assert sortie['locaux_forfait'] == annexes['locaux_forfait']

    assert [c['id'] for c in sortie['charges']] == ['D-HON-COM', 'D-LOG-COM', 'D-BQ-COM', 'D-PNO-COM', 'D-TF-COM', 'REG']
    assert _charge(sortie, 'D-TF-COM')['libelle_ligne'] == LIBELLES_ANNEXE['227']
    cles_charge = set(_charge(sortie, 'D-TF-COM'))
    assert cles_charge == {'origine', 'id', 'code', 'libelle_ligne', 'libelle', 'date', 'montant', 'repartissable', 'motif',
                           'fermee', 'cle', 'choisie', 'parts', 'reste', 'motifs_reste', 'restes', 'en_attente',
                           'reste_hors_attente', 'restes_immeubles'}

    reg = _charge(sortie, 'REG')
    assert (reg['parts'], reg['reste'], reg['motif'], reg['fermee'], reg['repartissable']) == ({}, 0, 'regularisation', False, False)
    assert sortie['non_reparti']['230'] == 70000

def test_c1_chaque_charge_est_repartie_seule_jamais_la_somme_de_la_ligne():
    sortie, _ = _repartir()

    assert sum(_charge(sortie, i)['parts']['B2'] for i in ('D-HON-COM', 'D-LOG-COM', 'D-BQ-COM')) == 18752
    assert _modele_parts(75002, [1, 1, 1, 1])[0] == 18751

def test_c1_la_part_de_chaque_immeuble_n_est_jamais_posee_deux_fois():
    sortie, annexes = _repartir()
    for code in ('221', '223', '227'):
        assert sum(l[code] for l in sortie['par_immeuble'].values()) + sortie['non_reparti'][code] == \
            sum(l[code] for l in annexes['par_immeuble'].values()) + annexes['non_reparti'][code]

def test_c2_un_bien_rattache_se_regroupe_sous_son_principal():
    cadre = [('B2', 'attribue'), ('B3', 'prete'), ('LOG', 'attribue')]
    sortie, _ = _repartir(cadre, rattachements={'GAR': 'LOG'})
    assert (_charge(sortie, 'D-LOG-COM')['parts'], _charge(sortie, 'D-LOG-COM')['reste']) == ({'B2': 3334, 'LOG': 3333}, 3334)
    assert [sortie['par_immeuble'][c]['221'] for c in ('B2', 'LOG')] == [25001, 25000]
    assert sortie['non_reparti']['221'] == 25001
    assert [sortie['par_immeuble'][c]['261'] for c in ('B2', 'B3', 'LOG')] == [592999, 0, 657000]
    assert sortie['non_reparti']['261'] == -5001
    assert _somme_exacte(sortie) and _chaque_charge_exacte(sortie)

KS = {'id_cle': 1, 'nom': 'Surfaces', 'note': '', 'archive': 0, 'parts': {'LOG': 5000, 'B2': 3000, 'B3': 2000}, 'nb_emplois': 1}

def test_c3_cle_surfaces_sur_la_taxe_seule():
    sortie, _ = _repartir(choix={('depense', 'D-TF-COM'): 1}, cles=[KS])
    tf = _charge(sortie, 'D-TF-COM')
    assert (tf['parts'], tf['reste'], tf['motifs_reste']) == ({'B2': 36000, 'LOG': 60000}, 24000, ['prete'])
    assert tf['cle'] == {'id_cle': 1, 'nom': 'Surfaces', 'note': '', 'archive': 0} and tf['choisie'] is True
    assert _charge(sortie, 'D-HON-COM')['parts'] == {'B2': 15000, 'GAR': 15000, 'LOG': 15000}
    assert _charge(sortie, 'D-HON-COM')['cle'] is None and _charge(sortie, 'D-HON-COM')['choisie'] is False
    assert [sortie['par_immeuble'][c]['227'] for c in ('B2', 'GAR', 'LOG')] == [86000, 0, 60000]
    assert sortie['non_reparti']['227'] == 24000
    assert _somme_exacte(sortie) and _chaque_charge_exacte(sortie)

def test_c4_cle_en_tiers_le_centime_au_plus_fort_reste():
    k2 = {'id_cle': 2, 'nom': 'Tiers', 'note': '', 'archive': 0, 'parts': {'B2': 3333, 'B3': 3333, 'LOG': 3334}, 'nb_emplois': 1}
    sortie, _ = _repartir(choix={('depense', 'D-LOG-COM'): 2}, cles=[k2])
    c = _charge(sortie, 'D-LOG-COM')
    assert (c['parts'], c['reste']) == ({'B2': 3333, 'LOG': 3335}, 3333)
    assert _chaque_charge_exacte(sortie) and _somme_exacte(sortie)

def test_c4b_ordre_croissant_des_identifiants_et_non_ordre_de_saisie():
    k5 = {'id_cle': 5, 'nom': 'Moitié', 'note': '', 'archive': 0, 'parts': {'LOG': 5000, 'B2': 5000}, 'nb_emplois': 1}
    assert list(k5['parts']) == ['LOG', 'B2']
    sortie, _ = _repartir(choix={('depense', 'D-LOG-COM'): 5}, cles=[k5])
    assert _charge(sortie, 'D-LOG-COM')['parts'] == {'B2': 5001, 'LOG': 5000}

    ordre_saisie = _modele_parts(10001, [k5['parts'][b] for b in k5['parts']])
    assert ordre_saisie[0] == 5001 and _charge(sortie, 'D-LOG-COM')['parts']['LOG'] == 5000
    assert _charge(sortie, 'D-LOG-COM')['parts']['B2'] != ordre_saisie[1]

def test_c4b_le_tri_ne_depend_pas_de_l_ordre_des_lignes_lues():
    a = {'id_cle': 6, 'nom': 'A', 'note': '', 'archive': 0, 'parts': {'B2': 2500, 'GAR': 2500, 'LOG': 2500, 'B3': 2500}, 'nb_emplois': 0}
    b = dict(a, parts={'LOG': 2500, 'B3': 2500, 'B2': 2500, 'GAR': 2500})
    sa, _ = _repartir(choix={('depense', 'D-LOG-COM'): 6}, cles=[a])
    sb, _ = _repartir(choix={('depense', 'D-LOG-COM'): 6}, cles=[b])
    assert _charge(sa, 'D-LOG-COM') == _charge(sb, 'D-LOG-COM')
    assert _charge(sa, 'D-LOG-COM')['parts'] == {'B2': 2501, 'GAR': 2500, 'LOG': 2500}

def test_c5_cle_qui_nomme_un_bien_rattache():
    k3 = {'id_cle': 3, 'nom': 'Garage-Logement', 'note': '', 'archive': 0, 'parts': {'GAR': 4000, 'LOG': 6000}, 'nb_emplois': 0}
    cadre = [('B2', 'attribue'), ('B3', 'prete'), ('LOG', 'attribue')]
    sortie, _ = _repartir(cadre, choix={('depense', 'D-TF-COM'): 3}, cles=[k3], rattachements={'GAR': 'LOG'})
    tf = _charge(sortie, 'D-TF-COM')
    assert (tf['parts'], tf['reste'], sortie['non_reparti']['227']) == ({'LOG': 120000}, 0, 0)

def test_c6_cle_qui_nomme_un_immeuble_absent():
    k4 = {'id_cle': 4, 'nom': 'Vendu', 'note': '', 'archive': 0, 'parts': {'B2': 5000, 'VENDU': 5000}, 'nb_emplois': 0}
    sortie, _ = _repartir(choix={('depense', 'D-TF-COM'): 4}, cles=[k4])
    tf = _charge(sortie, 'D-TF-COM')
    assert (tf['parts'], tf['reste'], sortie['non_reparti']['227'], tf['motifs_reste']) == ({'B2': 60000}, 60000, 60000, ['absent'])
    assert sortie['non_attribue'] == {'prete': 26250, 'absent': 60000, 'a_renseigner': 0, 'non_offert': 0, 'aucun_participant': 0}
    assert _somme_exacte(sortie) and _chaque_charge_exacte(sortie)

def test_c7_un_seul_immeuble_reste_d_arrondi_et_regularisation():
    par_bien = {'U': _l(c211=500000, c222=2000), '': _l(c221=10001, c230=4000)}
    charges = [_ch('D1', '221', 10000), _ch('REG', '230', 4000, origine='regularisation', repartissable=False, motif='regularisation')]
    sortie, _ = _repartir([('U', 'attribue')], charges, par_bien=par_bien, reste_arrondi={'221': 1})
    assert (sortie['par_immeuble']['U']['221'], sortie['non_reparti']['221'], sortie['non_reparti']['230']) == (10000, 1, 4000)
    assert (sortie['par_immeuble']['U']['261'], sortie['non_reparti']['261']) == (488000, 3999)
    assert sortie['lignes_fermees'] == [] and _chaque_charge_exacte(sortie)
    assert _charge(sortie, 'D1')['parts'] == {'U': 10000}

def test_c7_l_identite_sans_le_reste_d_arrondi_ferme_la_ligne():
    par_bien = {'U': _l(c211=500000, c222=2000), '': _l(c221=10001, c230=4000)}
    sortie, _ = _repartir([('U', 'attribue')], [_ch('D1', '221', 10000)], par_bien=par_bien, reste_arrondi={})
    assert [f['code'] for f in sortie['lignes_fermees']] == ['221']
    assert sortie['lignes_fermees'][0]['ecart'] == 1

def test_c8_tous_les_immeubles_prets():
    cadre = [(c, 'prete') for c, _ in CADRE]
    sortie, annexes = _repartir(cadre)
    assert sortie['non_reparti'] == annexes['non_reparti'] and sortie['par_immeuble'] == annexes['par_immeuble']
    assert (sortie['charges'], sortie['lignes_fermees'], sortie['defaut_applique']) == ([], [], False)
    assert sortie['non_attribue'] == {'prete': 0, 'absent': 0, 'a_renseigner': 0, 'non_offert': 0, 'aucun_participant': 0}
    assert sortie['colonnes_reste'] == {'en_attente': False, 'non_attribue': False}
    assert (sortie['non_reparti']['221'], sortie['non_reparti']['227']) == (75002, 120000)
    assert _somme_exacte(sortie)

def test_c9_une_charge_manque_la_ligne_des_frais_est_fermee():
    sortie, _ = _repartir(charges=[c for c in CHARGES if c['id'] != 'D-BQ-COM'])
    assert sortie['lignes_fermees'] == [{'code': '221', 'libelle': LIBELLES_ANNEXE['221'], 'ecart': 5001}]
    assert (sortie['non_reparti']['221'], sortie['par_immeuble']['B2']['221'], sortie['non_reparti']['227']) == (75002, 0, 30000)
    for ident in ('D-HON-COM', 'D-LOG-COM'):
        c = _charge(sortie, ident)
        assert (c['fermee'], c['parts'], c['reste'], c['restes']) == (True, {}, 0, {})
    assert _charge(sortie, 'D-TF-COM')['fermee'] is False and _charge(sortie, 'D-TF-COM')['parts']
    assert _somme_exacte(sortie) and _chaque_charge_exacte(sortie)
    assert sortie['non_attribue']['prete'] == 37500

def test_c9_une_charge_de_trop_ferme_aussi_la_ligne():
    sortie, _ = _repartir(charges=CHARGES + [_ch('D-EN-TROP', '223', 100)])
    assert [f['code'] for f in sortie['lignes_fermees']] == ['223']
    assert sortie['lignes_fermees'][0]['ecart'] == -100
    assert _charge(sortie, 'D-PNO-COM')['fermee'] is True and sortie['non_reparti']['223'] == 30000

def test_c10_avoir_de_moins_100_01_en_quatre():
    par_bien = {c: _l(c211=100000) for c in ('A', 'B', 'C', 'D')}
    par_bien[''] = _l(c221=-10001)
    cadre = [(c, 'attribue') for c in ('A', 'B', 'C', 'D')]
    sortie, _ = _repartir(cadre, [_ch('AVOIR', '221', -10001)], par_bien=par_bien)
    assert _charge(sortie, 'AVOIR')['parts'] == {'A': -2501, 'B': -2500, 'C': -2500, 'D': -2500}
    assert (_charge(sortie, 'AVOIR')['reste'], sortie['non_reparti']['221']) == (0, 0)
    assert _chaque_charge_exacte(sortie) and _somme_exacte(sortie, par_bien)

def test_c10_avoir_avec_un_immeuble_prete_la_part_negative_reste():
    par_bien = {c: _l(c211=100000) for c in ('A', 'B', 'C', 'D')}
    par_bien[''] = _l(c221=-10001)
    cadre = [('A', 'attribue'), ('B', 'prete'), ('C', 'attribue'), ('D', 'attribue')]
    sortie, _ = _repartir(cadre, [_ch('AVOIR', '221', -10001)], par_bien=par_bien)
    c = _charge(sortie, 'AVOIR')
    assert (c['parts'], c['reste'], c['restes']) == ({'A': -2501, 'C': -2500, 'D': -2500}, -2500, {'prete': -2500})
    assert sortie['non_attribue']['prete'] == -2500 and sortie['non_reparti']['221'] == -2500
    assert _chaque_charge_exacte(sortie) and _somme_exacte(sortie, par_bien)

def _euros(centimes):
    quotient = (abs(centimes) + 50) // 100
    return quotient if centimes >= 0 else -quotient

def test_c12_colonnes_de_la_comparaison_sur_c1():
    sortie, _ = _repartir()
    assert [_euros(sortie['non_reparti']['221'])] + [_euros(sortie['par_immeuble'][c]['221']) for c in ('B2', 'GAR', 'LOG')] == [188] * 4
    assert (_euros(sortie['non_reparti']['227']), _euros(sortie['par_immeuble']['B2']['227'])) == (300, 800)
    assert _euros(sortie['non_reparti']['230']) == 700

def test_defaut_applique_est_faux_quand_chaque_charge_a_son_choix():
    k = {'id_cle': 1, 'nom': 'K', 'note': '', 'archive': 0, 'parts': {'B2': 5000, 'LOG': 5000}, 'nb_emplois': 5}
    choix = {('depense', c['id']): 1 for c in (HON, LOGC, BQ, PNO, TF)}
    sortie, _ = _repartir(choix=choix, cles=[k])
    assert sortie['defaut_applique'] is False and all(c['choisie'] for c in sortie['charges'] if c['repartissable'])

def test_parts_egales_choisies_expres_comptent_comme_un_choix():
    choix = {('depense', c['id']): None for c in (HON, LOGC, BQ, PNO, TF)}
    sortie, _ = _repartir(choix=choix)
    assert sortie['defaut_applique'] is False
    assert _charge(sortie, 'D-TF-COM')['choisie'] is True and _charge(sortie, 'D-TF-COM')['cle'] is None
    assert _charge(sortie, 'D-TF-COM')['parts'] == {'B2': 30000, 'GAR': 30000, 'LOG': 30000}

def test_une_cle_archivee_se_rend_avec_son_etat_et_se_repartit():
    k = {'id_cle': 9, 'nom': 'Ancienne', 'note': 'n', 'archive': 1, 'parts': {'B2': 5000, 'LOG': 5000}, 'nb_emplois': 1}
    sortie, _ = _repartir(choix={('depense', 'D-TF-COM'): 9}, cles=[k])
    tf = _charge(sortie, 'D-TF-COM')
    assert tf['cle'] == {'id_cle': 9, 'nom': 'Ancienne', 'note': 'n', 'archive': 1}
    assert tf['parts'] == {'B2': 60000, 'LOG': 60000}

def test_une_charge_nette_nulle_est_rendue_sans_part_et_sans_defaut():
    sortie, _ = _repartir(charges=CHARGES + [_ch('Z', '221', 0)])
    z = _charge(sortie, 'Z')
    assert (z['parts'], z['reste'], z['fermee']) == ({}, 0, False)
    assert sortie['lignes_fermees'] == []

def test_une_charge_qui_n_est_pas_repartissable_reste_dans_le_non_reparti():
    autre = _ch('D-AUTRE-SOC', '227', 1000, repartissable=False, motif='autre_societe')
    par_bien = dict(PAR_BIEN)
    par_bien[''] = dict(PAR_BIEN[''], **{'227': 121000})
    sortie, _ = _repartir(charges=CHARGES + [autre], par_bien=par_bien)
    assert _charge(sortie, 'D-AUTRE-SOC')['parts'] == {} and sortie['non_reparti']['227'] == 30000 + 1000
    assert sortie['lignes_fermees'] == [] and _somme_exacte(sortie, par_bien)

def test_un_statut_inconnu_est_refuse():
    annexes = annexes_par_immeuble({'par_bien': PAR_BIEN}, {})
    with pytest.raises(ValueError):
        repartir_charges_communes(annexes, [('B2', 'offert')], CHARGES, {}, [], {}, {})

def test_une_part_attribuee_a_un_immeuble_sans_annexe_garde_les_egalites():
    annexes = annexes_par_immeuble({'par_bien': PAR_BIEN}, {})
    cadre = CADRE + [('NEUF', 'attribue')]
    sortie = repartir_charges_communes(annexes, cadre, CHARGES, {}, [], {}, {})
    assert sortie['par_immeuble']['NEUF']['227'] == 24000
    assert sum(l['227'] for l in sortie['par_immeuble'].values()) + sortie['non_reparti']['227'] == 170000
    assert _chaque_charge_exacte(sortie) and _somme_exacte(sortie)

def test_oracle_12_separations_des_lectures_candidates():
    juste, _ = _repartir()
    b2_221, b2_227, b3_227 = juste['par_immeuble']['B2']['221'], juste['par_immeuble']['B2']['227'], juste['par_immeuble']['B3']['227']

    sans_prete, _ = _repartir([c for c in CADRE if c[0] != 'B3'])
    assert b2_227 != sans_prete['par_immeuble']['B2']['227']
    assert (b2_227, sans_prete['par_immeuble']['B2']['227']) == (80000, 90000)

    def dernier_recoit(montant, n):
        part = (2 * montant + n) // (2 * n)
        return part
    candidat_b = sum(dernier_recoit(c['montant'], 4) for c in (HON, LOGC, BQ))
    assert b2_221 != candidat_b and (b2_221, candidat_b) == (18752, 18750)

    assert b2_221 != _modele_parts(75002, [1, 1, 1, 1])[0]

    avec_cle, _ = _repartir(choix={('depense', 'D-TF-COM'): 1}, cles=[KS])
    assert avec_cle['par_immeuble']['LOG']['227'] != juste['par_immeuble']['LOG']['227']

    posee, _ = _repartir([('B2', 'attribue'), ('B3', 'attribue'), ('GAR', 'attribue'), ('LOG', 'attribue')])
    assert b3_227 != posee['par_immeuble']['B3']['227'] and (b3_227, posee['par_immeuble']['B3']['227']) == (0, 30000)

    prorata = _modele_parts(120000, [720000, 96000, 960000])[0]
    assert _charge(juste, 'D-TF-COM')['parts']['B2'] != prorata

    redistribuee = 50000 + _modele_parts(120000, [1, 1, 1])[0]
    assert b2_227 != redistribuee
