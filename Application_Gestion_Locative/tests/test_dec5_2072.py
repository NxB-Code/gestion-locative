"""Documentation retirée de la version publique."""
import dataclasses
import re
import types
from fractions import Fraction
from pathlib import Path

import pytest

from db.fiscal import controle_liasse as CL
from db.fiscal import d2072_balance as a72
from db.fiscal.liasse import controle_releve as K
from db.fiscal.liasse import declaration_2072 as d2
from db.fiscal.liasse.controle_releve import CaseRelevee
from db.fiscal.liasse.correspondance import charger_correspondance
from db.fiscal.liasse.moteur import arrondir_euro

RACINE = Path(__file__).resolve().parents[1]
SOURCE = (RACINE / 'db' / 'fiscal' / 'controle_liasse.py').read_text(encoding='utf-8')
ANNEE, MILLESIME = 2025, 2026
TABLES = a72.charger_tables(None, MILLESIME)
INVENTAIRE = CL.inventaire_des_cases('2072', MILLESIME)

MILLESIME_SANS_TABLES = next(m for m in range(MILLESIME + 1, MILLESIME + 200)
                             if not any((a72.REPERTOIRE_TABLES / f"{nom}_{m}.csv").is_file() for _, nom in a72.NOMS_TABLES))
assert a72.charger_tables(None, MILLESIME_SANS_TABLES) is None
CORR = charger_correspondance('2072', 'cerfa', MILLESIME, INVENTAIRE)

def entrees(immeubles, balance, associes=(('1', 'A.U.', 60), ('2', 'A.D.', 40)), complements=None):
    return d2.Entrees2072(annee=ANNEE, exercice_debut='2025-01-01', exercice_fin='2025-12-31', balance=tuple(balance),
                          immeubles=tuple(immeubles), associes=tuple(d2.Associe(*a) for a in associes),
                          complements=complements or {})

def calculer(e, tables=TABLES):
    return d2.calculer_2072(e, {MILLESIME: tables} if tables is not None else {})

def adapter(res, tables=TABLES):
    return CL.liasse_depuis_2072(res, tables)[0]

def liasse(res, tables=TABLES):
    cases, portees = CL.liasse_depuis_2072(res, tables)
    return CL.LiasseCalculee(MILLESIME, INVENTAIRE, cases, portees, CL.motifs_de_portee_2072(res), notes=CL.notes_2072(res))

BAL_A = (('706', None, 0, 960000), ('6226', None, 41260, 0), ('616', None, 31875, 0), ('615', None, 120480, 0),
         ('661', None, 121000, 0), ('63512', None, 100600, 0), ('614', None, 150000, 0), ('512', None, 394785, 0))
COMPL_A = {'BL': {'10': 0, '12TEOM': 14000, '13CR': 3000, '14': 21540}}

def res_a():
    return calculer(entrees([d2.Immeuble('BL', 'BL', (), nb_locaux=2)], BAL_A, complements=COMPL_A))

_LIGNES_B = (('706', 'A', 0, 960000), ('706', 'B', 0, 720000), ('6226', 'A', 41260, 0), ('6226', 'B', 20035, 0),
             ('616', 'A', 31875, 0), ('616', 'B', 10049, 0), ('615', 'A', 120480, 0), ('615', 'B', 80070, 0),
             ('661', 'A', 121000, 0), ('661', 'B', 55555, 0), ('63512', 'A', 100600, 0), ('63512', 'B', 70001, 0),
             ('614', 'A', 150000, 0), ('614', 'B', 99999, 0))
BAL_B = _LIGNES_B + (('512', None, sum(l[3] for l in _LIGNES_B) - sum(l[2] for l in _LIGNES_B), 0),)
COMPL_B = {'A': {'10': 0, '12TEOM': 14000, '13CR': 3000, '14': 21540}, 'B': {'10': 333, '12TEOM': 9999, '13CR': 1001, '14': 777}}

def res_b():
    return calculer(entrees([d2.Immeuble('A', 'A', ('A',), nb_locaux=2), d2.Immeuble('B', 'B', ('B',), nb_locaux=1)], BAL_B,
                            associes=(('1', 'A.U.', 1), ('2', 'A.D.', 1), ('3', 'P.H.', 1)), complements=COMPL_B))

BAL_C15A = (('706', None, 0, 960000), ('6226', None, 41260, 0), ('616', None, 31875, 0), ('615', None, 120480, 0),
            ('661', None, 121000, 0), ('512', None, 645385, 0))

def res_prod(code='BL', immeubles=None):
    return calculer(entrees(immeubles or [d2.Immeuble(code, code, ())], BAL_C15A))

def res_prete():
    return calculer(entrees([d2.Immeuble('MAI', 'MAI', (), prete_toute_annee=True)],
                            (('6226', None, 12050, 0), ('616', None, 8000, 0), ('512', None, 0, 20050))))

def res_mixte():
    return calculer(entrees([d2.Immeuble('LOG', 'LOG', (), a_servir=a72.MOTIF_IMMEUBLE_MIXTE)], BAL_C15A))

def res_deux_immeubles_sans_axe():
    return calculer(entrees([d2.Immeuble('LOG', 'LOG', ()), d2.Immeuble('B2', 'B2', ())], BAL_C15A))

def res_sans_tables():
    return calculer(entrees([d2.Immeuble('BL', 'BL', ())], BAL_C15A), tables=None)

TOUS = {'loue_complements': (res_a, TABLES), 'deux_immeubles': (res_b, TABLES), 'production': (res_prod, TABLES),
        'prete': (res_prete, TABLES), 'mixte': (res_mixte, TABLES), 'distincts': (res_deux_immeubles_sans_axe, TABLES),
        'sans_tables': (res_sans_tables, None)}

def rel(formulaire, portee, code, valeur):
    return CaseRelevee(formulaire, portee, code, 'N', 'montant', valeur, '')

def a1(portee, code, valeur):
    return rel('2072-A1', portee, code, valeur)

def sd(code, valeur):
    return rel('2072-SD', '', code, valeur)

def a2(portee, code, valeur):
    return rel('2072-A2', portee, code, valeur)

def controle(res, relevees, tables=TABLES):
    return CL.controle_depuis(liasse(res, tables), relevees, CORR)

def ligne_de(resultat, formulaire, portee, code):
    trouvees = [l for l in resultat.lignes if (l.formulaire, l.portee, l.code_recu) == (formulaire, portee, code)]
    assert len(trouvees) == 1, (formulaire, portee, code, len(trouvees))
    return trouvees[0]

def part_du_calcul(cases, cle):
    """Documentation retirée de la version publique."""
    total = cases[cle]
    somme = 0
    for signe, terme in total.termes:
        t = cases[terme]
        if t.valeur is None and t.etat == 'vide':
            continue
        assert t.valeur is not None, terme
        somme += signe * t.valeur
    return total.valeur - somme

FORMULES = {'5': ((1, '1'), (1, '2'), (1, '3'), (1, '4')), '12': ((1, '12TF'), (-1, '12TEOM')), '13': ((1, '13SY'), (1, '13CR')),
            '16': ((1, '6'), (1, '7'), (1, '8'), (1, '9'), (1, '10'), (1, '11'), (1, '12'), (1, '13'), (-1, '14'), (1, '15')),
            '18': ((1, '5'), (-1, '16'), (-1, '17')), '21': ((1, '18'), (1, '19'), (-1, '20')), '23': ((1, '21'), (1, '22'))}
SD_DEPUIS = {'R1': '5', 'R2': '9', 'R3': '16', 'R4': '17', 'R5': '23'}

def arrondi(f):
    """Documentation retirée de la version publique."""
    e = int(abs(f) + Fraction(1, 2))
    return e if f >= 0 else -e

def euros(centimes):
    return Fraction(centimes, 100)

class Independant:
    """Documentation retirée de la version publique."""

    def __init__(self, exact):
        self.exact, self.total_euros = dict(exact), {}

    def valeur(self, case):
        """Documentation retirée de la version publique."""
        if case in FORMULES:
            return Fraction(self.euros_entiers(case))
        return self.exact.get(case, Fraction(0))

    def euros_entiers(self, case):
        if case in FORMULES:
            if case not in self.total_euros:
                self.total_euros[case] = sum(s * arrondi(self.valeur(t)) for s, t in FORMULES[case])
            return self.total_euros[case]
        return arrondi(self.valeur(case))

    def part(self, case):
        """Documentation retirée de la version publique."""
        return 100 * self.euros_entiers(case) - 100 * sum(s * self.valeur(t) for s, t in FORMULES[case])

EXACT_A = {'1': euros(960000), '6': euros(41260), '7': euros(4000), '8': euros(31875), '9': euros(120480), '10': euros(0),
           '12TF': euros(100600), '12TEOM': euros(14000), '13SY': euros(150000), '13CR': euros(3000), '14': euros(21540),
           '17': euros(121000)}
EXACT_B = {'1': euros(720000), '6': euros(20035), '7': euros(2000), '8': euros(10049), '9': euros(80070), '10': euros(333),
           '12TF': euros(70001), '12TEOM': euros(9999), '13SY': euros(99999), '13CR': euros(1001), '14': euros(777),
           '17': euros(55555)}

def parts_sd(immeubles, ligne_sd):
    case = SD_DEPUIS[ligne_sd]
    return sum(100 * i.euros_entiers(case) for i in immeubles) - sum(100 * i.valeur(case) for i in immeubles)

def test_la_part_du_calcul_est_recalculee_en_fractions_et_vaut_les_attendus_ecrits_en_dur():
    """Documentation retirée de la version publique."""
    a, b = Independant(EXACT_A), Independant(EXACT_B)

    assert {c: a.part(c) for c in FORMULES} == {'5': 0, '12': 0, '13': 0, '16': 125, '18': 0, '21': 0, '23': 0}
    assert {c: b.part(c) for c in FORMULES} == {'5': 0, '12': -2, '13': 0, '16': -110, '18': -45, '21': 0, '23': 0}
    assert [parts_sd([a], r) for r in SD_DEPUIS] == [0, 20, 0, 0, 0]
    assert [parts_sd([a, b], r) for r in SD_DEPUIS] == [0, 50, 0, 45, 0]

def test_les_attendus_de_l_adaptateur_sont_ceux_du_recalcul_en_fractions_comparés_directement():
    """Documentation retirée de la version publique."""
    a, b = Independant(EXACT_A), Independant(EXACT_B)
    cases_a, cases_b = adapter(res_a()), adapter(res_b())
    for c in FORMULES:
        assert part_du_calcul(cases_a, ('2072-A1', 'BL', c, 'N')) == a.part(c), c
        assert part_du_calcul(cases_b, ('2072-A1', 'A', c, 'N')) == a.part(c), c
        assert part_du_calcul(cases_b, ('2072-A1', 'B', c, 'N')) == b.part(c), c
    for ligne_sd in SD_DEPUIS:
        assert part_du_calcul(cases_a, ('2072-SD', '', ligne_sd, 'N')) == parts_sd([a], ligne_sd), ligne_sd
        assert part_du_calcul(cases_b, ('2072-SD', '', ligne_sd, 'N')) == parts_sd([a, b], ligne_sd), ligne_sd

def test_les_termes_sont_en_centimes_exacts_jeu_c7m():
    cases = adapter(res_a())
    attendu = {'5': 0, '12': 0, '13': 0, '16': 125, '18': 0, '21': 0, '23': 0}
    assert {c: part_du_calcul(cases, ('2072-A1', 'BL', c, 'N')) for c in attendu} == attendu
    assert [part_du_calcul(cases, ('2072-SD', '', r, 'N')) for r in ('R1', 'R2', 'R3', 'R4', 'R5')] == [0, 20, 0, 0, 0]
    for associe in ('1', '2'):
        assert part_du_calcul(cases, ('2072-A2', associe, 'E', 'N')) == 0

def test_les_termes_sont_en_centimes_exacts_deux_immeubles():
    cases = adapter(res_b())
    attendu_a = {'5': 0, '12': 0, '13': 0, '16': 125, '18': 0, '21': 0, '23': 0}
    attendu_b = {'5': 0, '12': -2, '13': 0, '16': -110, '18': -45, '21': 0, '23': 0}
    for code, attendu in (('A', attendu_a), ('B', attendu_b)):
        assert {c: part_du_calcul(cases, ('2072-A1', code, c, 'N')) for c in attendu} == attendu
    assert [part_du_calcul(cases, ('2072-SD', '', r, 'N')) for r in ('R1', 'R2', 'R4', 'R5')] == [0, 50, 45, 0]
    assert part_du_calcul(cases, ('2072-SD', '', 'R3', 'N')) == 0
    assert all(part_du_calcul(cases, ('2072-A2', i, 'E', 'N')) == 0 for i in ('1', '2', '3'))

def test_le_nombre_de_termes_est_celui_du_moteur_lu_pas_ecrit_en_dur():
    """Documentation retirée de la version publique."""
    n = len(TABLES['A1'].ligne('16').termes)
    cases = adapter(res_a())
    ligne16 = cases[('2072-A1', 'BL', '16', 'N')]
    assert len(ligne16.termes) == n
    assert [t[1][2] for t in ligne16.termes] == [terme for _, terme in TABLES['A1'].ligne('16').termes]
    assert abs(part_du_calcul(cases, ligne16.cle)) == 125 and 125 <= K.BORNE_PART_CALCUL_CENTIMES * n
    nb_immeubles = len(res_b().a1)
    assert len(adapter(res_b())[('2072-SD', '', 'R2', 'N')].termes) == nb_immeubles == 2

def test_toute_part_du_calcul_reste_sous_la_borne_sur_les_jeux_du_moteur():
    for nom in ('loue_complements', 'deux_immeubles', 'production'):
        cases = adapter(TOUS[nom][0]())
        for cc in cases.values():
            if cc.termes and cc.valeur is not None and all(cases[k].valeur is not None or cases[k].etat == 'vide' for _, k in cc.termes):
                assert abs(part_du_calcul(cases, cc.cle)) <= K.BORNE_PART_CALCUL_CENTIMES * len(cc.termes), (nom, cc.cle)

def _scenario(cases, cle_total, p):
    """Documentation retirée de la version publique."""
    sens = 1 if p > 0 else -1
    nouveau, recus, somme, recu_total = dict(cases), [], 0, 0
    for signe, terme in cases[cle_total].termes:
        t = cases[terme]
        if t.valeur is None:
            continue
        recu = arrondir_euro(t.valeur)
        nouveau[terme] = dataclasses.replace(t, valeur_centimes=100 * recu + 90 * sens * signe)
        somme += signe * nouveau[terme].valeur
        recu_total += signe * recu
        recus.append((terme, recu))
    nouveau[cle_total] = dataclasses.replace(cases[cle_total], valeur_centimes=somme + p)
    return nouveau, recus, recu_total

def _joue(res, cle_total, p):
    cases, portees = CL.liasse_depuis_2072(res, TABLES)
    nouveau, recus, recu_total = _scenario(cases, cle_total, p)
    relevees = [rel(f, po, CORR.code_de_la_piece(f, c, col), r) for (f, po, c, col), r in
                [(k, r) for k, r in recus] + [(cle_total, recu_total)]]
    liasse_modifiee = CL.LiasseCalculee(MILLESIME, INVENTAIRE, nouveau, portees)
    resultat = CL.controle_depuis(liasse_modifiee, relevees, CORR)
    f, po, c, _ = cle_total
    return ligne_de(resultat, f, po, CORR.code_de_la_piece(f, c, 'N'))

@pytest.mark.parametrize('p,etat', [(100, 'arrondi_du_recu'), (101, 'a_expliquer'), (-100, 'arrondi_du_recu'),
                                    (-101, 'a_expliquer'), (0, 'arrondi_du_recu')])
def test_borne_de_la_part_du_calcul_de_r2_avec_n_lu_dans_le_resultat(p, etat):
    """Documentation retirée de la version publique."""
    res = res_b()
    assert len(res.a1) == 2
    ligne = _joue(res, ('2072-SD', '', 'R2', 'N'), p)
    if p == 0:
        assert ligne.etat in ('concorde', 'arrondi_du_recu')
        return
    assert ligne.etat == etat, ligne.decomposition.phrase
    assert ligne.decomposition.part_du_calcul == -p
    if etat == 'a_expliquer':
        montant = f"{'−' if p < 0 else ''}1,01 €"
        assert ligne.decomposition.phrase == f"le total calculé n'est pas la somme de ses lignes calculées : écart de {montant}"

@pytest.mark.parametrize('p,etat', [(500, 'arrondi_du_recu'), (501, 'a_expliquer'), (-500, 'arrondi_du_recu'), (-501, 'a_expliquer')])
def test_borne_de_la_ligne_16_avec_n_lu_dans_le_moteur(p, etat):
    """Documentation retirée de la version publique."""
    n = len(TABLES['A1'].ligne('16').termes)
    assert K.BORNE_PART_CALCUL_CENTIMES * n == 500
    ligne = _joue(res_a(), ('2072-A1', 'BL', '16', 'N'), p)
    assert ligne.etat == etat, ligne.decomposition.phrase
    assert ligne.decomposition.part_du_calcul == -p
    if etat == 'a_expliquer':
        montant = f"{'−' if p < 0 else ''}5,01 €"
        assert ligne.decomposition.phrase == (f"le total calculé n'est pas la somme de ses lignes calculées : écart de {montant}"
                                              " ; ligne 11 vide comptée 0 ; ligne 15 vide comptée 0")

def test_c7g_la_ligne_16_est_un_ecart_d_arrondi_du_recu_avec_une_part_du_calcul_de_125():
    """Documentation retirée de la version publique."""
    recu = [a1('BL', '6', 412), a1('BL', '7', 40), a1('BL', '8', 318), a1('BL', '9', 1204), a1('BL', '10', 0),
            a1('BL', '12', 866), a1('BL', '13', 1530), a1('BL', '14', 215), a1('BL', '16', 4155)]
    ligne = ligne_de(controle(res_a(), recu), '2072-A1', 'BL', '16')
    assert (ligne.etat, ligne.ecart_centimes) == ('arrondi_du_recu', -300)
    assert ligne.decomposition.part_du_calcul == -125 and ligne.decomposition.part_du_recu == 0

@pytest.mark.parametrize('nom', sorted(TOUS))
def test_chaque_terme_d_un_total_a_le_genre_de_ce_total_et_existe(nom):
    cases = adapter(TOUS[nom][0](), TOUS[nom][1])
    for cc in cases.values():
        for signe, terme in cc.termes:
            assert signe in (1, -1)
            assert terme in cases, (cc.cle, terme)
            assert cases[terme].genre == cc.genre == 'montant', (cc.cle, terme)
    a_termes_a1 = any(cc.termes for cc in cases.values() if cc.formulaire == '2072-A1')
    assert a_termes_a1 == (nom in ('loue_complements', 'deux_immeubles', 'production'))
    assert any(cc.termes for cc in cases.values() if cc.formulaire == '2072-SD') and any(cc.termes for cc in cases.values() if cc.case == 'E')

def _cles_inventaire(inventaire):
    return {(f, c.case, c.colonne) for f, cases in inventaire.items() for c in cases}

@pytest.mark.parametrize('nom', sorted(TOUS))
def test_toutes_les_cles_calculees_sont_dans_l_inventaire(nom):
    res, tables = TOUS[nom][0](), TOUS[nom][1]
    cases, portees = CL.liasse_depuis_2072(res, tables)
    inventaire = _cles_inventaire(CL.inventaire_des_cases('2072', MILLESIME) if tables is not None
                                  else CL.inventaire_des_cases('2072', MILLESIME_SANS_TABLES))
    assert cases
    assert {(f, c, col) for f, _, c, col in cases} <= inventaire
    for cc in cases.values():
        assert {(t[0], t[2], t[3]) for _, t in cc.termes} <= inventaire

def test_l_inventaire_de_la_2072_est_celui_des_tables_livrees():
    attendu_a1 = {(l.case, l.colonne) for nom in ('A1', 'A1-PRETE') for l in TABLES[nom].lignes}
    assert {(c.case, c.colonne) for c in INVENTAIRE['2072-A1']} == attendu_a1
    assert len(INVENTAIRE['2072-A1']) == len(TABLES['A1'].lignes)
    assert [c.case for c in INVENTAIRE['2072-SD']] == list(d2.CODES_SD)
    assert [c.case for c in INVENTAIRE['2072-A2']] == list(CL.CASES_A2)
    assert all(c.genre == 'montant' and c.colonne == 'N' for cases in INVENTAIRE.values() for c in cases)
    libelles = {c.case: c.libelle for c in INVENTAIRE['2072-A1']}
    assert libelles['16'] == TABLES['A1'].ligne('16').libelle and libelles['9bis']

def test_inventaire_sans_tables_du_millesime(tmp_path):
    vide = CL.inventaire_des_cases('2072', MILLESIME, tmp_path)
    assert [c.case for c in vide['2072-A1']] == list(d2.CODES_A1) and all(c.libelle == '' for c in vide['2072-A1'])
    assert vide['2072-SD'] == INVENTAIRE['2072-SD'] and vide['2072-A2'] == INVENTAIRE['2072-A2']
    with pytest.raises(CL.ErreurLiasse):
        CL.inventaire_des_cases('CA3', MILLESIME)

def test_la_fusion_de_l_a1_des_biens_pretes_ajoute_une_case_propre_a_cette_table():
    """Documentation retirée de la version publique."""
    propre = types.SimpleNamespace(case='99', colonne='N', libelle='case propre aux biens prêtés')
    commune = types.SimpleNamespace(case='1', colonne='N', libelle='case commune')
    tables = {'A1': types.SimpleNamespace(lignes=(commune,)), 'A1-PRETE': types.SimpleNamespace(lignes=(commune, propre))}
    a1_inv = CL._inventaire_depuis_tables(tables)['2072-A1']
    assert [(c.case, c.colonne, c.libelle) for c in a1_inv] == [('1', 'N', 'case commune'), ('99', 'N', 'case propre aux biens prêtés')]
    tables['A1-PRETE'] = types.SimpleNamespace(lignes=(commune,))
    assert [c.case for c in CL._inventaire_depuis_tables(tables)['2072-A1']] == ['1']

def test_exhaustivite_sur_le_millesime_livre_les_nombres_sont_lus_dans_les_tables():
    loue = [k for k in adapter(res_prod()) if k[0] == '2072-A1']
    assert len(loue) == len(TABLES['A1'].lignes)
    prete = [k for k in adapter(res_prete()) if k[0] == '2072-A1']
    assert len(prete) == len(TABLES['A1-PRETE'].lignes)
    a_servir = [k for k in adapter(res_mixte()) if k[0] == '2072-A1']
    assert len(a_servir) == len(d2.CODES_A1)
    cases = adapter(res_prod())
    assert len([k for k in cases if k[0] == '2072-SD']) == len(d2.CODES_SD)
    assert all(len([k for k in cases if k[:2] == ('2072-A2', i)]) == len(CL.CASES_A2) for i in ('1', '2'))
    assert len(adapter(res_sans_tables(), None)) == len(d2.CODES_A1) + len(d2.CODES_SD) + 2 * len(CL.CASES_A2)

def test_parite_cases_a2_et_formule_de_e_avec_le_coeur():
    for res in (res_prod(), res_b()):
        for colonne in res.a2:
            assert set(colonne.cases) == set(CL.CASES_A2) and list(colonne.cases) == list(CL.CASES_A2)
            c = colonne.cases
            if None in (c['A'].valeur_euros, c['B'].valeur_euros, c['D'].valeur_euros):
                assert c['E'].valeur_euros is None
            else:
                assert c['E'].valeur_euros == c['A'].valeur_euros - c['B'].valeur_euros - c['D'].valeur_euros
    assert CL.TERMES_E_A2 == ((1, 'A'), (-1, 'B'), (-1, 'D'))
    cases = adapter(res_b())
    for i in ('1', '2', '3'):
        e = cases[('2072-A2', i, 'E', 'N')]
        assert e.termes == tuple((s, ('2072-A2', i, t, 'N')) for s, t in CL.TERMES_E_A2)
        assert e.valeur_euros == sum(s * cases[k].valeur_euros for s, k in ((s, ('2072-A2', i, t, 'N')) for s, t in CL.TERMES_E_A2))

@pytest.mark.parametrize('nom', sorted(TOUS))
def test_chaque_formulaire_a_portee_porte_un_nom(nom):
    cases, portees = CL.liasse_depuis_2072(TOUS[nom][0](), TOUS[nom][1])
    avec_portee = {f for f, p, _, _ in cases if p} | {f for f, lot in portees.items() if lot}
    assert avec_portee and avec_portee <= set(CL.NOMS_DE_PORTEE)
    assert set(CL.NOMS_DE_PORTEE) == {'2072-A1', '2072-A2'} and set(CL.NOMS_DE_PORTEE.values()) == set(K.NOMS_DE_PORTEE)
    assert CL.LiasseCalculee(MILLESIME, {}, {}, {}).noms_de_portee == CL.NOMS_DE_PORTEE
    assert not {f for f, p, _, _ in cases if not p} & set(CL.NOMS_DE_PORTEE)

def test_les_portees_sont_les_codes_du_calcul_sans_interpretation():
    res = res_b()
    cases, portees = CL.liasse_depuis_2072(res, TABLES)
    assert portees['2072-A1'] == (('A', 'A'), ('B', 'B')) and tuple(c for c, _ in portees['2072-A1']) == tuple(res.a1)
    assert portees['2072-A2'] == (('1', 'A.U.'), ('2', 'A.D.'), ('3', 'P.H.'))
    assert {p for f, p, _, _ in cases if f == '2072-A1'} == {'A', 'B'} and '2072-SD' not in portees
    assert {p for f, p, _, _ in cases if f == '2072-SD'} == {''}

def test_une_portee_inconnue_du_calcul_est_un_immeuble_inconnu_et_un_formulaire_sans_nom_est_refuse():
    res = res_prod()
    resultat = controle(res, [a1('GAR', '9', 100), a1('BL', '9', 1204)])
    inconnue = ligne_de(resultat, '2072-A1', 'GAR', '9')
    assert (inconnue.etat, inconnue.raison_code, inconnue.raison) == ('non_comparable', 'portee_absente', 'immeuble inconnu du calcul')
    assert ligne_de(resultat, '2072-A1', 'BL', '9').etat == 'concorde'
    sans_nom = dataclasses.replace(liasse(res), noms_de_portee={})
    with pytest.raises(K.ErreurComparaison, match='portée sans nom'):
        CL.controle_depuis(sans_nom, [a1('BL', '9', 1204)], CORR)

def test_motifs_de_portee_seulement_pour_les_immeubles_a_servir():
    assert CL.motifs_de_portee_2072(res_mixte()) == {('2072-A1', 'LOG'): a72.MOTIF_IMMEUBLE_MIXTE}
    motif = "axe par bien absent de la balance : l'A1 ne peut pas être servie"
    assert CL.motifs_de_portee_2072(res_deux_immeubles_sans_axe()) == {('2072-A1', 'B2'): motif, ('2072-A1', 'LOG'): motif}
    for res in (res_prod(), res_prete(), res_b(), res_a()):
        assert CL.motifs_de_portee_2072(res) == {}

def test_une_ligne_23_absente_ne_leve_pas_d_erreur_et_ne_pose_pas_de_note():
    """Documentation retirée de la version publique."""
    res = res_prod()
    sans_23 = dataclasses.replace(res, a1={code: {k: v for k, v in lignes.items() if k != '23'} for code, lignes in res.a1.items()})
    assert all('23' not in lignes for lignes in sans_23.a1.values())
    erreur, notes = None, None
    try:
        notes = CL.notes_2072(sans_23)
    except (KeyError, AttributeError, TypeError) as e:
        erreur = e
    assert erreur is None and notes == ()
    assert CL.notes_2072(res) == (CL.NOTE_REVENU_NET,)

def test_la_note_revenu_net_n_est_posee_que_pour_un_immeuble_loue_dont_la_ligne_23_est_a_servir():
    assert CL.notes_2072(res_prod()) == (CL.NOTE_REVENU_NET,)
    assert CL.NOTE_REVENU_NET == ("Le revenu net de l'immeuble ne se compare pas, faute de compléments de pièces au calcul : "
                                  "ce n'est pas un écart.")
    for res in (res_a(), res_b(), res_mixte(), res_deux_immeubles_sans_axe()):
        assert CL.notes_2072(res) == ()
    assert CL.notes_2072(res_prete()) == (CL.NOTE_REGULARISATION_IMMEUBLE_PRETE,)
    assert CL.notes_2072(res_sans_tables()) == ()

def test_cor_ir_sl1d3_immeuble_prete_sans_regularisation_saisie_a_sa_note_et_pas_quand_0_est_confirme():
    """Documentation retirée de la version publique."""
    assert CL.NOTE_REGULARISATION_IMMEUBLE_PRETE == (
        "Immeuble prêté : indiquez sur l'écran de la 2072 la régularisation de charges de copropriété de l'année précédente (0,00 € s'il n'y en a pas) "
        "pour que ces cases soient calculées.")
    sans_saisie = res_prete()
    assert sans_saisie.etats_immeubles == {'MAI': 'prete'} and sans_saisie.a1['MAI']['14'].etat == 'a_servir'
    assert CL.notes_2072(sans_saisie) == (CL.NOTE_REGULARISATION_IMMEUBLE_PRETE,)
    confirme = calculer(entrees([d2.Immeuble('MAI', 'MAI', (), prete_toute_annee=True)],
                                (('6226', None, 12050, 0), ('616', None, 8000, 0), ('512', None, 0, 20050)),
                                complements={'MAI': {'14': 0}}))
    assert confirme.a1['MAI']['14'].etat != 'a_servir'
    assert CL.notes_2072(confirme) == ()

def test_une_case_non_calculee_garde_son_etat_et_sa_raison_jamais_un_zero():
    cases = adapter(res_prod())
    for case in ('7', '9bis', '10', '12', '13', '14', '16', '18', '21', '23'):
        cc = cases[('2072-A1', 'BL', case, 'N')]
        assert (cc.etat, cc.valeur, cc.valeur_euros, cc.valeur_centimes) == ('a_servir', None, None, None), case
    for case in ('2', '4', '11', '15', '19', '20', '22'):
        assert cases[('2072-A1', 'BL', case, 'N')].valeur is None and cases[('2072-A1', 'BL', case, 'N')].etat == 'vide'
    for ligne_sd, associe in (('R3', None), ('R5', None)):
        assert cases[('2072-SD', '', ligne_sd, 'N')].valeur is None
    assert all(cases[('2072-A2', i, c, 'N')].valeur is None for i in ('1', '2') for c in ('B', 'E'))
    assert cases[('2072-A1', 'BL', '3', 'N')].etat == 'zero' and cases[('2072-A1', 'BL', '3', 'N')].valeur == 0
    sans_valeur = [cc for cc in cases.values() if cc.etat in ('a_servir', 'vide')]
    assert len(sans_valeur) == 17 + 4 + 4 + 2 and all(cc.valeur is None for cc in sans_valeur)
    assert all(cc.raisons for cc in cases.values() if cc.etat == 'a_servir')

def test_les_21_lignes_comparables_d_une_sci_louee_sont_celles_de_t0_a():
    cases = adapter(res_prod())
    avec_valeur = sorted((f, p, c) for (f, p, c, col), cc in cases.items()
                         if cc.valeur is not None and CORR.code_de_la_piece(f, c, col) is not None)
    assert len(avec_valeur) == 21
    assert [c for f, p, c in avec_valeur if f == '2072-A1'] == sorted(['1', '3', '5', '6', '8', '9', '17'])
    assert [c for f, p, c in avec_valeur if f == '2072-SD'] == ['R1', 'R2', 'R4', 'R6']
    assert sorted((p, c) for f, p, c in avec_valeur if f == '2072-A2') == sorted((i, c) for i in ('1', '2') for c in ('A', 'D', '22', '23', '24'))

RELEVE_C15A = [a1('BL', '1', 9600), a1('BL', '5', 9600), a1('BL', '6', 412), a1('BL', '8', 318), a1('BL', '9', 1204),
               a1('BL', '16', 1934), a1('BL', '17', 1210), sd('R1', 9600), sd('R2', 1204), sd('R4', 1210)]
RELEVE_C15D = [a1('BL', '18', 6456), a1('BL', '21', 0), a1('BL', '23', 6456), sd('R3', 1934), sd('R5', 6456),
               a2('1', 'B', 1160), a2('1', 'E', 3874), a2('2', 'B', 774), a2('2', 'E', 2582)]

def test_c15a_neuf_cases_comparees_sur_dix_saisies():
    res = controle(res_prod(), RELEVE_C15A)
    attendu = {('2072-A1', '1'): 0, ('2072-A1', '5'): 0, ('2072-A1', '6'): -60, ('2072-A1', '8'): -75, ('2072-A1', '9'): -80,
               ('2072-A1', '17'): 0, ('2072-SD', 'R1'): 0, ('2072-SD', 'R2'): -100, ('2072-SD', 'R4'): 0}

    incertaines = {('2072-A1', '5'), ('2072-A1', '8')}
    for (f, code), ecart in attendu.items():
        ligne = ligne_de(res, f, 'BL' if f == '2072-A1' else '', code)
        assert (ligne.etat, ligne.ecart_centimes) == (('egal_incertain' if (f, code) in incertaines else 'concorde'), ecart), (f, code)
    assert (res.decompte['concorde'], res.decompte['egal_incertain']) == (7, 2)
    sans = ligne_de(res, '2072-A1', 'BL', '16')
    assert (sans.etat, sans.raison_code, sans.ecart_centimes) == ('non_comparable', 'a_servir', None)
    assert (res.saisies, res.comparees, res.decompte['non_comparable']) == (10, 9, 1)
    assert res.verdict.startswith("Contrôle partiel : 9 cases comparées sur 10 saisies ; 1 n'est pas comparable")

def test_c15d_aucune_ligne_de_resultat_a_servir_n_est_comparee_ni_comptee_zero():
    res = controle(res_prod(), RELEVE_C15A + RELEVE_C15D)
    assert (res.saisies, res.comparees, res.decompte['non_comparable']) == (19, 9, 10)
    assert res.verdict.startswith("Contrôle partiel : 9 cases comparées sur 19 saisies ; 10 ne sont pas comparables")
    for f, p, code in [('2072-A1', 'BL', c) for c in ('16', '18', '21', '23')] + [('2072-SD', '', c) for c in ('R3', 'R5')] + \
            [('2072-A2', i, c) for i in ('1', '2') for c in ('B', 'E')]:
        ligne = ligne_de(res, f, p, code)
        assert (ligne.etat, ligne.raison_code, ligne.ecart_centimes) == ('non_comparable', 'a_servir', None), (f, p, code)
    assert ligne_de(res, '2072-A1', 'BL', '21').recu == 0
    cc = adapter(res_prod())
    for ligne in res.lignes:
        cle = (ligne.formulaire, ligne.portee, ligne.case, ligne.colonne)
        if ligne.etat != 'non_rapprochee' and cle in cc and cc[cle].valeur is None:
            assert ligne.etat == 'non_comparable', cle

def test_c15e_la_ligne_3_calculee_a_zero_est_un_ecart_pas_un_non_comparable():
    ligne = ligne_de(controle(res_prod(), [a1('BL', '3', 250)]), '2072-A1', 'BL', '3')
    assert (ligne.etat, ligne.ecart_centimes, ligne.calcule_centimes) == ('a_expliquer', 25000, 0)

MOTIF_A1 = "case à servir au calcul : axe par bien absent de la balance : l'A1 ne peut pas être servie"

def test_c13_deux_immeubles_distincts_tout_est_a_servir_et_le_verdict_est_partiel():
    res = res_deux_immeubles_sans_axe()
    six = [a1('LOG', c, 100) for c in ('1', '5', '6', '9')] + [a1('B2', c, 100) for c in ('1', '17')]
    resultat = controle(res, six)
    assert [l.raison for l in resultat.lignes if l.etat == 'non_comparable'] == [MOTIF_A1] * 6
    assert resultat.verdict == "Contrôle partiel : 0 case comparée sur 6 saisies ; 6 ne sont pas comparables."
    assert resultat.a_regarder == 0 and 'concorde' not in resultat.verdict
    assert CL.notes_2072(res) == () and len(adapter(res)) == 2 * len(d2.CODES_A1) + len(d2.CODES_SD) + 2 * len(CL.CASES_A2)

def test_c13_le_releve_qui_porte_aussi_r1_a_r5_et_l_a2_garde_ces_cases_non_comparables_avec_leur_motif():
    resultat = controle(res_deux_immeubles_sans_axe(), [a1('LOG', '1', 100), sd('R1', 1), sd('R2', 1), sd('R3', 1), sd('R4', 1),
                                                         sd('R5', 1), sd('R6', 0)] +
                        [a2('1', c, 0) for c in ('A', 'B', 'D', 'E', '22', '23', '24')])
    motifs = {(l.formulaire, l.code_recu): l.raison for l in resultat.lignes if l.etat == 'non_comparable'}
    base = 'case à servir au calcul : '
    assert motifs == {('2072-A1', '1'): MOTIF_A1,
                      ('2072-SD', 'R1'): base + 'la formule cite une case à renseigner : 5, 5',
                      ('2072-SD', 'R2'): base + 'la formule cite une case à renseigner : 9, 9',
                      ('2072-SD', 'R3'): base + 'la formule cite une case à renseigner : 16, 16',
                      ('2072-SD', 'R4'): base + 'la formule cite une case à renseigner : 17, 17',
                      ('2072-SD', 'R5'): base + 'la formule cite une case à renseigner : 23, 23',
                      ('2072-A2', 'A'): base + 'R1 à renseigner : la quote-part ne se calcule pas',
                      ('2072-A2', 'B'): base + 'R3 à renseigner : la quote-part ne se calcule pas',
                      ('2072-A2', 'D'): base + 'R4 à renseigner : la quote-part ne se calcule pas',
                      ('2072-A2', 'E'): base + 'la formule cite une case à renseigner : A, B, D'}
    comparees = sorted((l.formulaire, l.code_recu) for l in resultat.lignes if l.etat == 'concorde')

    assert comparees == [('2072-A2', '22'), ('2072-A2', '23'), ('2072-A2', '24')]
    assert [(l.formulaire, l.code_recu) for l in resultat.lignes if l.etat == 'egal_incertain'] == [('2072-SD', 'R6')]
    assert resultat.comparees == 4 and resultat.saisies == 14

def test_c13b_les_biens_regroupes_font_un_immeuble_loue_21_lignes_comparables_et_la_note():
    res = res_prod('LOG')
    cases, portees = CL.liasse_depuis_2072(res, TABLES)
    assert portees['2072-A1'] == (('LOG', 'LOG'),) and res.etats_immeubles == {'LOG': 'loue'}
    assert sum(1 for (f, _, c, col), cc in cases.items() if cc.valeur is not None and CORR.code_de_la_piece(f, c, col)) == 21
    assert cases[('2072-A1', 'LOG', '7', 'N')].etat == 'a_servir' and cases[('2072-A1', 'LOG', '9bis', 'N')].etat == 'a_servir'
    assert CL.notes_2072(res) == (CL.NOTE_REVENU_NET,)
    resultat = controle(res, [a1('LOG', '1', 9600), a1('LOG', '16', 1934)])
    assert resultat.verdict.startswith("Contrôle partiel : 1 case comparée sur 2 saisies ; 1 n'est pas comparable")
    ancien = controle(res, [a1('GAR', '9', 1204), a1('GAR', '9bis', 0)])
    assert [(l.etat, l.raison_code, l.raison) for l in ancien.lignes if l.portee == 'GAR'] == \
        [('non_comparable', 'portee_absente', 'immeuble inconnu du calcul')] * 2

def test_c13_un_recu_en_9bis_sur_deux_immeubles_distincts_est_une_case_non_calculee_axe_par_bien_absent():
    """Documentation retirée de la version publique."""
    motif = "axe par bien absent de la balance : l'A1 ne peut pas être servie"
    resultat = controle(res_deux_immeubles_sans_axe(), [a1('LOG', '9bis', 500), a1('B2', '9bis', 500)])
    lignes = [ligne_de(resultat, '2072-A1', p, '9bis') for p in ('LOG', 'B2')]
    assert [(l.etat, l.raison_code, l.raison) for l in lignes] == [('non_comparable', 'case_absente',
                                                                  "case non calculée pour cet immeuble : " + motif)] * 2

def test_c13c_un_immeuble_mixte_est_a_servir_avec_son_motif_et_sans_note_revenu_net():
    res = res_mixte()
    cases, portees = CL.liasse_depuis_2072(res, TABLES)
    assert res.etats_immeubles == {'LOG': 'a_servir'} and portees['2072-A1'] == (('LOG', 'LOG'),)
    assert len([k for k in cases if k[0] == '2072-A1']) == len(d2.CODES_A1) and ('2072-A1', 'LOG', '9bis', 'N') not in cases
    assert CL.notes_2072(res) == ()
    ligne = ligne_de(controle(res, [a1('LOG', '9bis', 500)]), '2072-A1', 'LOG', '9bis')
    assert (ligne.etat, ligne.raison_code) == ('non_comparable', 'case_absente')
    assert ligne.raison == "case non calculée pour cet immeuble : " + a72.MOTIF_IMMEUBLE_MIXTE

def test_millesime_sans_tables_tout_est_a_servir_et_les_relevees_ne_se_comparent_pas():
    res = res_sans_tables()
    resultat = controle(res, [a1('BL', '1', 9600), sd('R1', 9600), a2('1', 'A', 5760)], tables=None)
    assert resultat.comparees == 0 and resultat.decompte['non_comparable'] == 3
    assert {l.raison_code for l in resultat.lignes if l.etat == 'non_comparable'} == {'a_servir'}
    assert CL.motifs_de_portee_2072(res) == {('2072-A1', 'BL'): res.avertissements[0]}

def test_le_module_n_ecrit_rien_et_ne_lit_aucune_table_source():
    for interdit in ('execute', 'commit', 'INSERT', 'UPDATE', 'DELETE', 'flux_financiers', 'depenses', 'travaux',
                     'avis_taxe_fonciere', 'valeurs_depos'):
        assert interdit not in SOURCE, interdit
    assert not re.search(r'liasse_(recue|ie)|recue_(ie|d_ie)', SOURCE, re.I)
    assert 'db.fiscal.liasse.' not in SOURCE.replace('from .liasse', '')
    assert not re.search(r'(?<![0-9A-Za-z_-])2026(?![0-9A-Za-z_-])', SOURCE)

def test_le_coeur_et_l_adaptateur_de_calcul_ne_sont_pas_remplaces_a_l_execution_par_le_module():
    avant = (d2.calculer_2072, a72.calculer_depuis_la_balance, d2.SD_DEPUIS_A1)
    adapter(res_prod())
    CL.liasse_depuis_2072(res_b(), TABLES)
    assert (d2.calculer_2072, a72.calculer_depuis_la_balance, d2.SD_DEPUIS_A1) == avant
    assert d2.SD_DEPUIS_A1 == (('R1', '5'), ('R2', '9'), ('R3', '16'), ('R4', '17'), ('R5', '23'))
