"""Documentation retirée de la version publique."""
import random
import re
from collections import Counter
from pathlib import Path

import pytest

from db.fiscal.liasse import correspondance as C
from db.fiscal.liasse import declaration_2072 as D2
from db.fiscal.liasse.correspondance import (SANS_EQUIVALENT, CaseInventaire, ErreurCorrespondance, Rapprochement,
                                             charger_correspondance, presentations_disponibles)
from db.fiscal.liasse.table import charger_table

DOSSIER_LIASSE = Path(__file__).resolve().parent.parent / 'db' / 'fiscal' / 'liasse'
MILLESIME = 2026
MILLESIME_ESSAI = 2030
CASES_A2 = ('A', 'B', 'D', 'E', '22', '23', '24')
AIDES_A1 = {('12TF', 'N'), ('12TEOM', 'N'), ('13SY', 'N'), ('13CR', 'N')}

def ligne(formulaire, code, case='', colonne='N', fc=None, libelle='', reserve='', source='essai'):
    """Documentation retirée de la version publique."""
    if fc is None:
        fc = formulaire if case else ''
    return ';'.join((formulaire, code, colonne, fc, case, libelle, reserve, source))

def ecrire(tmp_path, presentation, lignes, nature='ESSAI'):
    nom = f"{nature}_{presentation}_{MILLESIME_ESSAI}.csv"
    (tmp_path / nom).write_text('\n'.join([';'.join(C.COLONNES_CSV), *lignes]) + '\n', encoding='utf-8')
    return nom

def charger(tmp_path, presentation, inventaire, lignes=None, nature='ESSAI'):
    if lignes is not None:
        ecrire(tmp_path, presentation, lignes, nature)
    return charger_correspondance(nature, presentation, MILLESIME_ESSAI, inventaire, tmp_path)

def refuse(tmp_path, presentation, inventaire, lignes, motif):
    with pytest.raises(ErreurCorrespondance, match=re.escape(motif)) as erreur:
        charger(tmp_path, presentation, inventaire, lignes)
    return str(erreur.value)

def inv(*cases, formulaire='F'):
    """Documentation retirée de la version publique."""
    sortie = []
    for c in cases:
        case, _, colonne = c.partition('/')
        sortie.append(CaseInventaire(case, colonne or 'N', 'montant', f'libellé {case}'))
    return {formulaire: tuple(sortie)}

def inventaire_2072():
    a1 = {}
    for nom in ('2072-A1', '2072-A1-PRETE'):
        for l in charger_table(DOSSIER_LIASSE / 'tables' / f'{nom}_{MILLESIME}.csv').lignes:
            a1.setdefault((l.case, l.colonne), CaseInventaire(l.case, l.colonne, 'montant', l.libelle))
    return {'2072-A1': tuple(a1.values()),
            '2072-SD': tuple(CaseInventaire(c, 'N', 'montant', '') for c in D2.CODES_SD),
            '2072-A2': tuple(CaseInventaire(c, 'N', 'montant', '') for c in CASES_A2)}

def livree(presentation):
    return charger_correspondance('2072', presentation, MILLESIME, inventaire_2072())

def test_donnee_livree_cerfa_se_charge_et_la_grille_est_exhaustive():
    c, inventaire = livree('cerfa'), inventaire_2072()
    assert len(inventaire['2072-A1']) == 28
    assert [(x[0], x[4]) for x in c.codes_de_saisie('2072-A1')][:3] == [('1', '1'), ('2', '2'), ('3', '3')]
    assert len(c.codes_de_saisie('2072-A1')) == 24
    assert c.hors_formulaire('2072-A1') == AIDES_A1
    assert len(c.codes_de_saisie('2072-SD')) == 8 and len(c.codes_de_saisie('2072-A2')) == 7
    for formulaire, cases in inventaire.items():
        assert len(c.codes_de_saisie(formulaire)) == len(cases) - len(c.hors_formulaire(formulaire))
    codes = {x[0] for x in c.codes_de_saisie('2072-A1')}
    assert '9bis' in codes and not codes & {a[0] for a in AIDES_A1}
    assert c.rapprocher('2072-A1', '12TF', 'N') is None
    assert c.rapprocher('2072-A1', '10', 'N') == Rapprochement(
        '2072-A1', '10', 'N', 'Charges récupérables non récupérées au départ du locataire', '')

RESERVE_BASE = 'repère du logiciel, numéro officiel non vérifié'

RESERVES_Q4 = {
    ('2072-SD', 'R7'): RESERVE_BASE + ", libellé proposé par le logiciel, la notice n'en donne pas",
    ('2072-SD', 'R8'): RESERVE_BASE + ", libellé : proposition du logiciel",
    ('2072-A2', 'A'): RESERVE_BASE + ", libellé proposé par le logiciel, la notice n'en donne pas",
    ('2072-A2', 'B'): RESERVE_BASE + ", libellé proposé par le logiciel, la notice n'en donne pas",
    ('2072-A2', 'D'): RESERVE_BASE + ", libellé proposé par le logiciel, la notice n'en donne pas",
    ('2072-A2', 'E'): RESERVE_BASE + ", libellé proposé par le logiciel, la notice n'en donne pas",
    ('2072-A2', '22'): RESERVE_BASE + ", libellé : proposition du logiciel",
    ('2072-A2', '23'): RESERVE_BASE + ", libellé repris de la notice (notice p. 16)",
    ('2072-A2', '24'): RESERVE_BASE + ", libellé repris de la notice (notice p. 16)"}

def test_donnee_livree_sd_et_a2_portent_leur_libelle_et_leur_reserve():
    c = livree('cerfa')
    for formulaire, codes in (('2072-SD', D2.CODES_SD), ('2072-A2', CASES_A2)):
        for code in codes:
            r = c.rapprocher(formulaire, code, 'N')
            assert (r.formulaire, r.case, r.colonne) == (formulaire, code, 'N')
            assert r.reserve == RESERVES_Q4.get((formulaire, code), RESERVE_BASE) and r.libelle_recu
            assert c.code_de_la_piece(formulaire, code, 'N') == code

def test_donnee_livree_cabinet_decalage_et_lignes_propres():
    c = livree('cabinet')
    for code, case in (('1', '1'), ('9', '9'), ('11', '10'), ('12', '11'), ('17', '16'), ('20', '17'), ('26', '23')):
        r = c.rapprocher('2072-A1', code, 'N')
        assert (r.formulaire, r.case, r.colonne) == ('2072-A1', case, 'N'), code
        assert c.code_de_la_piece('2072-A1', case, 'N') == code
    for code in ('10', '18', '19'):
        r = c.rapprocher('2072-A1', code, 'N')
        assert isinstance(r, SANS_EQUIVALENT) and r.reserve and r.code_recu == code
    assert 'pas confirmée' in c.rapprocher('2072-A1', '10', 'N').reserve
    assert c.rapprocher('2072-A1', 'ZZ9', 'N') is None
    assert c.rapprocher('2072-A1', '27', 'N') is None
    assert c.rapprocher('2072-A1', '9bis', 'N') is None
    assert c.hors_formulaire('2072-A1') == AIDES_A1 | {('9bis', 'N')}
    assert c.code_de_la_piece('2072-A1', '9bis', 'N') is None
    grille = c.codes_de_saisie('2072-A1')
    assert len(grille) == 26 and sum(1 for x in grille if x[4] is None) == 3
    assert c.rapprocher('2072-SD', 'R1', 'N').reserve == 'rapprochement par libellé, non vérifié sur la pièce'
    assert len(c.codes_de_saisie('2072-SD')) == 8 and len(c.codes_de_saisie('2072-A2')) == 7

def test_presentations_disponibles_et_noms_de_fichier(tmp_path):
    assert presentations_disponibles('2072', MILLESIME) == ('cerfa', 'cabinet')
    assert presentations_disponibles('2031', MILLESIME) == ('cerfa',)
    assert presentations_disponibles('ESSAI', MILLESIME_ESSAI, tmp_path) == ('cerfa',)
    ecrire(tmp_path, 'cabinet', [])
    ecrire(tmp_path, 'edi', [])
    assert presentations_disponibles('ESSAI', MILLESIME_ESSAI, tmp_path) == ('cerfa', 'cabinet', 'edi')
    assert C.nom_du_fichier('2072', 'cabinet', 2031) == '2072_cabinet_2031.csv'

def test_arguments_invalides(tmp_path):
    for nature, presentation, millesime in (('..', 'cerfa', 2030), ('a/b', 'cerfa', 2030), ('', 'cerfa', 2030),
                                            ('X', 'papier', 2030), ('X', 'cerfa', '2030'), ('X', 'cerfa', 30),
                                            ('X', 'cerfa', True)):
        with pytest.raises(ErreurCorrespondance):
            charger_correspondance(nature, presentation, millesime, inv('1'), tmp_path)

def test_fichier_cerfa_absent_vaut_un_fichier_vide_tout_est_identite(tmp_path):
    c = charger_correspondance('ABSENT', 'cerfa', MILLESIME_ESSAI, inv('1', '2', '3/N-1'), tmp_path)
    assert [x[:2] + x[4:] for x in c.codes_de_saisie('F')] == [('1', 'N', '1'), ('2', 'N', '2'), ('3', 'N-1', '3')]
    assert c.rapprocher('F', '2', 'N') == Rapprochement('F', '2', 'N', 'libellé 2', '')
    assert c.rapprocher('F', '3', 'N') is None
    assert c.rapprocher('G', '1', 'N') is None and c.rapprocher('F', '4', 'N') is None

def test_fichier_cabinet_absent_est_refuse(tmp_path):
    with pytest.raises(ErreurCorrespondance, match='fichier de correspondance absent'):
        charger_correspondance('ABSENT', 'cabinet', MILLESIME_ESSAI, inv('1'), tmp_path)

def test_cabinet_et_edi_n_ont_jamais_de_repli_sur_l_identite(tmp_path):
    lignes = [ligne('F', 'a', '1'), ligne('F', 'b', '2'), ligne('F', 'c', '3')]
    for presentation in ('cabinet', 'edi'):
        c = charger(tmp_path, presentation, inv('1', '2', '3'), lignes)
        assert c.rapprocher('F', 'a', 'N').case == '1'
        assert c.rapprocher('F', '1', 'N') is None and c.rapprocher('F', '2', 'N') is None
    assert charger(tmp_path, 'cerfa', inv('1', '2'), [ligne('F', '1', '1')]).rapprocher('F', '2', 'N').case == '2'

def test_decalage_du_cabinet_sur_un_inventaire_fictif(tmp_path):
    cases = [str(n) for n in range(1, 8)]
    lignes = [ligne('F', c, c) for c in cases[:3]] + [ligne('F', '4', '', reserve='propre')] \
        + [ligne('F', '5', '3x'), ligne('F', '6', '4x'), ligne('F', '7', '5x')]
    cases_calculees = cases[:3] + ['3x', '4x', '5x']
    c = charger(tmp_path, 'cabinet', inv(*cases_calculees), lignes)
    assert (c.rapprocher('F', '5', 'N').case, c.rapprocher('F', '6', 'N').case) == ('3x', '4x')
    assert isinstance(c.rapprocher('F', '4', 'N'), SANS_EQUIVALENT) and c.rapprocher('F', '4', 'N').reserve == 'propre'
    assert c.code_de_la_piece('F', '5x', 'N') == '7' and c.code_de_la_piece('F', '3', 'N') == '3'

def test_une_colonne_n_moins_1_se_juge_avec_la_case(tmp_path):
    c = charger(tmp_path, 'cerfa', inv('X'))
    assert c.rapprocher('F', 'X', 'N-1') is None and c.rapprocher('F', 'X', 'N').case == 'X'
    c2 = charger(tmp_path, 'cerfa', inv('X', 'X/N-1'))
    assert c2.rapprocher('F', 'X', 'N-1') == Rapprochement('F', 'X', 'N-1', 'libellé X', '')
    assert c2.code_de_la_piece('F', 'X', 'N-1') == 'X'

def test_grille_ordre_genre_et_libelle(tmp_path):
    inventaire = {'F': (CaseInventaire('1', 'N', 'nombre', 'un'), CaseInventaire('2', 'N', 'montant', 'deux'),
                        CaseInventaire('3', 'N', 'montant', 'trois'))}
    c = charger(tmp_path, 'cerfa', inventaire, [ligne('F', '2', '2', libelle='lu sur la pièce'), ligne('F', 'S', '', reserve='r')])
    assert c.codes_de_saisie('F') == (('2', 'N', 'montant', 'lu sur la pièce', '2'), ('S', 'N', 'montant', '', None),
                                      ('1', 'N', 'nombre', 'un', '1'), ('3', 'N', 'montant', 'trois', '3'))
    assert c.codes_de_saisie('inconnu') == ()

def test_refus_1_une_ligne_sans_source(tmp_path):
    refuse(tmp_path, 'cabinet', inv('1'), [ligne('F', 'a', '1', source='')], 'ligne 2 : la source est obligatoire')
    refuse(tmp_path, 'cabinet', inv('1', '2'), [ligne('F', 'a', '1'), ligne('F', '', '2', source='')],
           'ligne 3 : la source est obligatoire')
    refuse(tmp_path, 'cabinet', inv('1'), [ligne('F', 'a', '1'), ligne('F', 'S', '', source='')],
           'ligne 3 : la source est obligatoire')

def test_refus_2_doublon_de_code_et_doublon_hors_formulaire(tmp_path):
    refuse(tmp_path, 'cabinet', inv('1', '2'), [ligne('F', 'a', '1'), ligne('F', 'a', '2')],
           'ligne 3 : le code a (colonne N) du formulaire F est déjà défini à la ligne 2')
    refuse(tmp_path, 'cabinet', inv('1', '2'), [ligne('F', 'a', '1'), ligne('F', '', '2'), ligne('F', '', '2')],
           'ligne 4 : la case 2 du formulaire F est déjà déclarée hors formulaire à la ligne 3')
    charger(tmp_path, 'cabinet', inv('1', '2/N-1'), [ligne('F', 'a', '1'), ligne('F', 'a', '2', colonne='N-1')])

def test_le_fichier_livre_a_quatre_lignes_d_aide_au_code_vide_sans_etre_un_doublon(tmp_path):
    lignes = [ligne('F', '', case) for case in ('1', '2', '3', '4')]
    c = charger(tmp_path, 'cerfa', inv('1', '2', '3', '4', '5'), lignes)
    assert c.hors_formulaire('F') == {('1', 'N'), ('2', 'N'), ('3', 'N'), ('4', 'N')}
    assert [x[0] for x in c.codes_de_saisie('F')] == ['5']

def test_refus_3_ni_code_ni_case(tmp_path):
    refuse(tmp_path, 'cabinet', inv('1'), [ligne('F', 'a', '1'), ligne('F', '', '')], 'ligne 3 : ni code lu sur la pièce ni case calculée')

def test_refus_4_case_absente_de_l_inventaire_case_et_colonne(tmp_path):
    refuse(tmp_path, 'cabinet', inv('1'), [ligne('F', 'a', '1'), ligne('F', 'b', '9')], 'ligne 3 : la case 9 (colonne N) du formulaire F est absente')
    refuse(tmp_path, 'cabinet', inv('1'), [ligne('F', 'a', '1'), ligne('F', 'b', '1', colonne='N-1')], 'ligne 3 : la case 1 (colonne N-1)')
    refuse(tmp_path, 'cabinet', inv('1'), [ligne('F', 'a', '1'), ligne('F', '', '9')], 'ligne 3 : la case 9')
    refuse(tmp_path, 'cabinet', inv('1'), [ligne('G', 'a', '1')], 'ligne 2 : la case 1 (colonne N) du formulaire G')

def test_refus_8_un_formulaire_calcule_different_du_formulaire_de_la_piece(tmp_path):
    """Documentation retirée de la version publique."""
    inventaire = {'F': inv('1')['F'], 'G': inv('1', formulaire='G')['G']}
    for presentation in ('cabinet', 'cerfa'):
        texte = refuse(tmp_path, presentation, inventaire, [ligne('F', 'a', '1', fc='G'), ligne('G', 'b', '1')],
                       'ligne 2 : le formulaire calculé G diffère du formulaire de la pièce F')
        assert 'ligne 2' in texte
    refuse(tmp_path, 'cabinet', inventaire, [ligne('F', '', '1', fc='G'), ligne('F', 'a', '1'), ligne('G', 'b', '1')],
           'ligne 2 : le formulaire calculé G diffère')
    c = charger(tmp_path, 'cabinet', inventaire, [ligne('F', 'a', '1', fc='F'), ligne('G', 'b', '1')])
    assert c.code_de_la_piece('F', '1', 'N') == 'a' and c.code_de_la_piece('G', '1', 'N') == 'b'
    assert c.rapprocher('F', 'a', 'N').formulaire == 'F'

def test_refus_8_cas_exact_v1_deux_lignes_qui_seraient_acceptees_sans_lui(tmp_path):
    """Documentation retirée de la version publique."""
    inventaire = {'F': inv('1')['F'], 'G': inv('1', formulaire='G')['G']}
    for presentation in ('cabinet', 'cerfa'):
        refuse(tmp_path, presentation, inventaire, [ligne('F', 'a', '1', fc='G'), ligne('F', 'b', '1', fc='F')],
               'ligne 2 : le formulaire calculé G diffère du formulaire de la pièce F')

def test_lignes_de_forme_incorrecte(tmp_path):
    refuse(tmp_path, 'cabinet', inv('1'), [ligne('', 'a', '1', fc='F')], 'ligne 2 : le formulaire est obligatoire')
    refuse(tmp_path, 'cabinet', inv('1'), [ligne('F', 'a', '1', colonne='N+1')], 'ligne 2 : colonne inconnue')
    refuse(tmp_path, 'cabinet', inv('1'), [ligne('F', 'a', '', fc='F')], 'ligne 2 : un formulaire calculé sans case calculée')
    refuse(tmp_path, 'cabinet', inv('1'), ['F;a;N;F;1'], 'ligne 2 : 8 champs attendus, 5 trouvés')
    (tmp_path / 'ESSAI_cabinet_2030.csv').write_text('formulaire;code_recu;colonne;truc\n', encoding='utf-8')
    with pytest.raises(ErreurCorrespondance, match='ligne 1 : colonne inconnue dans l.en-tête : truc'):
        charger(tmp_path, 'cabinet', inv('1'))
    (tmp_path / 'ESSAI_cabinet_2030.csv').write_text('formulaire;code_recu\n', encoding='utf-8')
    with pytest.raises(ErreurCorrespondance, match='ligne 1 : colonne manquante'):
        charger(tmp_path, 'cabinet', inv('1'))
    (tmp_path / 'ESSAI_cabinet_2030.csv').write_text('', encoding='utf-8')
    with pytest.raises(ErreurCorrespondance, match='ligne 1 : le fichier est vide'):
        charger(tmp_path, 'cabinet', inv('1'))

def test_refus_9_en_cerfa_le_code_lu_est_la_case_calculee_aucune_permutation(tmp_path):
    """Documentation retirée de la version publique."""
    permutation = [ligne('F', '1', '2'), ligne('F', '2', '1')]
    refuse(tmp_path, 'cerfa', inv('1', '2'), permutation,
           'ligne 2 : sur le formulaire officiel, le code 1 vise la case 2 : le code lu sur la pièce doit être la case calculée.')
    c = charger(tmp_path, 'cabinet', inv('1', '2'), permutation)
    assert (c.rapprocher('F', '1', 'N').case, c.rapprocher('F', '2', 'N').case) == ('2', '1')
    refuse(tmp_path, 'cerfa', inv('1', '2'), [ligne('F', '1', '1'), ligne('F', '2', '', reserve='r'), ligne('F', 'a', '2')],
           'ligne 4 : sur le formulaire officiel, le code a vise la case 2')
    refuse(tmp_path, 'cerfa', inv('1/N-1', '1'), [ligne('F', '1', '1'), ligne('F', '1', '', colonne='N-1', reserve='r'),
                                                  ligne('F', 'a', '1', colonne='N-1')],
           'ligne 4 : sur le formulaire officiel, le code a vise la case 1')
    charger(tmp_path, 'cerfa', inv('1', '2'), [ligne('F', '1', '1'), ligne('F', '2', '2')])

def test_refus_10_en_tete_avec_une_colonne_en_double_ou_inconnue(tmp_path):
    """Documentation retirée de la version publique."""
    entete = list(C.COLONNES_CSV)
    for doublon in ('colonne', 'case_calculee', 'source'):
        champs = entete + [doublon]
        (tmp_path / 'ESSAI_cabinet_2030.csv').write_text(';'.join(champs) + '\n' + ';'.join(['F', 'a', 'N', 'F', '1', '', '', 's', 'x']) + '\n',
                                                         encoding='utf-8')
        with pytest.raises(ErreurCorrespondance, match=f"ligne 1 : colonne en double dans l.en-tête : {doublon}$"):
            charger(tmp_path, 'cabinet', inv('1'))
    (tmp_path / 'ESSAI_cabinet_2030.csv').write_text(';'.join(entete + ['truc']) + '\nF;a;N;F;1;;;s;x\n', encoding='utf-8')
    with pytest.raises(ErreurCorrespondance, match='ligne 1 : colonne inconnue dans l.en-tête : truc'):
        charger(tmp_path, 'cabinet', inv('1'))
    (tmp_path / 'ESSAI_cabinet_2030.csv').write_text(';'.join(entete) + '\nF;a;N;F;1;;;s\n', encoding='utf-8')
    assert charger(tmp_path, 'cabinet', inv('1')).rapprocher('F', 'a', 'N').case == '1'

def test_inventaire_refuse_doublon_colonne_et_genre(tmp_path):
    for mauvais in ({'F': (CaseInventaire('1', 'N'), CaseInventaire('1', 'N'))}, {'F': (CaseInventaire('1', 'X'),)},
                    {'F': (CaseInventaire('1', 'N', 'texte'),)}, {'F': ('1',)}):
        with pytest.raises(ErreurCorrespondance, match='inventaire F'):
            charger_correspondance('ABSENT', 'cerfa', MILLESIME_ESSAI, mauvais, tmp_path)

def test_ma1_a_identite_et_fichier_la_case_9bis_et_le_code_9_ter(tmp_path):
    inventaire = inv('9', '9bis')
    lignes = [ligne('F', '9 TER', '9bis')]
    message = refuse(tmp_path, 'cerfa', inventaire, lignes,
                     'ligne 2 : la case 9bis du formulaire F est déjà atteinte par son propre code ; le code 9 TER ne peut pas la viser aussi.')
    assert '9bis' in message and '9 TER' in message
    c = charger(tmp_path, 'cabinet', inventaire, [ligne('F', '9', '9'), *lignes])
    assert c.rapprocher('F', '9 TER', 'N').case == '9bis' and c.rapprocher('F', '9bis', 'N') is None

def test_ma1_a_code_detourne_vers_une_autre_case(tmp_path):
    refuse(tmp_path, 'cerfa', inv('8', '9'), [ligne('F', '8', '9')],
           'ligne 2 : la case 9 du formulaire F est déjà atteinte par son propre code ; le code 8 ne peut pas la viser aussi.')

def test_ma1_a_deux_lignes_vers_la_meme_case_message_exact(tmp_path):
    refuse(tmp_path, 'cabinet', inv('1', '2'), [ligne('F', 'a', '1'), ligne('F', 'b', '2'), ligne('F', 'c', '1')],
           'ligne 4 : la case 1 du formulaire F est déjà visée par le code a (ligne 2).')
    refuse(tmp_path, 'cerfa', inv('1', '2'), [ligne('F', '1', '', reserve='r'), ligne('F', 'a', '1'), ligne('F', 'c', '1')],
           'ligne 4 : la case 1 du formulaire F est déjà visée par le code a (ligne 3).')
    refuse(tmp_path, 'cabinet', inv('1/N-1'), [ligne('F', 'a', '1', colonne='N-1'), ligne('F', 'b', '1', colonne='N-1')],
           'ligne 3 : la case 1 du formulaire F est déjà visée par le code a (ligne 2).')

def test_ma1_a_une_case_en_colonnes_differentes_n_est_pas_la_meme_case(tmp_path):
    c = charger(tmp_path, 'cabinet', inv('1', '1/N-1'), [ligne('F', 'a', '1'), ligne('F', 'b', '1', colonne='N-1')])
    assert c.rapprocher('F', 'a', 'N').colonne == 'N' and c.rapprocher('F', 'b', 'N-1').colonne == 'N-1'

def test_ma1_b_une_case_dans_la_grille_et_hors_formulaire_dans_les_deux_ordres(tmp_path):
    message = 'est déclarée hors formulaire à la ligne'
    for lignes, attendue in (([ligne('F', '', '12TF'), ligne('F', 'X', '12TF')], 'ligne 3 : la case 12TF est déclarée hors formulaire à la ligne 2 ;'),
                             ([ligne('F', 'X', '12TF'), ligne('F', '', '12TF')], 'ligne 2 : la case 12TF est déclarée hors formulaire à la ligne 3 ;')):
        for presentation in ('cabinet', 'cerfa'):
            texte = refuse(tmp_path, presentation, inv('12TF'), lignes, message)
            assert texte.startswith(attendue) and texte.endswith('elle ne peut pas être offerte à la saisie.')

def test_ma1_b_une_case_hors_formulaire_n_est_jamais_rapprochee_par_identite(tmp_path):
    c = charger(tmp_path, 'cerfa', inv('1', '12TF'), [ligne('F', '', '12TF')])
    assert c.rapprocher('F', '12TF', 'N') is None and c.hors_formulaire('F') == {('12TF', 'N')}
    assert c.code_de_la_piece('F', '12TF', 'N') is None

def test_ma1_identite_explicite_admise_et_une_seule_fois_dans_la_grille(tmp_path):
    c = charger(tmp_path, 'cerfa', inv('R1', 'R2'), [ligne('F', 'R1', 'R1', libelle='Recettes', reserve='repère du logiciel')])
    assert [x[0] for x in c.codes_de_saisie('F')] == ['R1', 'R2']
    assert c.rapprocher('F', 'R1', 'N') == Rapprochement('F', 'R1', 'N', 'Recettes', 'repère du logiciel')
    assert c.rapprocher('F', 'R2', 'N').reserve == ''

def test_un_code_de_l_inventaire_dont_la_ligne_le_renvoie_ailleurs_laisse_sa_case_sans_code(tmp_path):
    texte = refuse(tmp_path, 'cerfa', inv('1', '2'), [ligne('F', '1', '', reserve='propre')], "la case 1 du formulaire F (colonne N) n'est ni offerte")
    assert not texte.startswith('ligne')

def test_refus_7_exhaustivite_jugee_apres_les_refus_5_et_6(tmp_path):
    refuse(tmp_path, 'cabinet', inv('1', '2', '3'), [ligne('F', 'a', '1'), ligne('F', 'b', '2')],
           "la case 3 du formulaire F (colonne N) n'est ni offerte à la saisie ni hors formulaire")
    refuse(tmp_path, 'cabinet', inv('1', '2'), [ligne('F', 'a', '1'), ligne('F', '', '2'), ligne('F', 'b', '2')], 'ligne 4 : la case 2 est déclarée hors')

    texte = refuse(tmp_path, 'cabinet', inv('1', '2', '3'), [ligne('F', 'a', '1'), ligne('F', 'b', '1')],
                   'ligne 3 : la case 1 du formulaire F est déjà visée par le code a (ligne 2).')
    assert "n'est ni offerte" not in texte
    texte = refuse(tmp_path, 'cabinet', inv('1', '2', '3'), [ligne('F', 'a', '1'), ligne('F', '', '2'), ligne('F', 'b', '2')],
                   'ligne 4 : la case 2 est déclarée hors formulaire à la ligne 3')
    assert "n'est ni offerte" not in texte
    charger(tmp_path, 'cabinet', inv('1', '2', '3'), [ligne('F', 'a', '1'), ligne('F', 'b', '2'), ligne('F', '', '3')])
    refuse(tmp_path, 'cabinet', inv('1', '1/N-1'), [ligne('F', 'a', '1')], "la case 1 du formulaire F (colonne N-1) n'est ni")

def test_la_propriete_garantie_sur_la_donnee_livree(tmp_path):
    for presentation in ('cerfa', 'cabinet'):
        c, inventaire = livree(presentation), inventaire_2072()
        for formulaire, cases in inventaire.items():
            atteintes = Counter((x[4], x[1]) for x in c.codes_de_saisie(formulaire) if x[4] is not None)
            for ci in cases:
                est_hors = (ci.case, ci.colonne) in c.hors_formulaire(formulaire)
                assert atteintes[(ci.case, ci.colonne)] == (0 if est_hors else 1), (presentation, formulaire, ci.case)

TIRAGES = 500
DEFAUTS = ('i', 'ii', 'iii')

def _fabriquer(i):
    """Documentation retirée de la version publique."""
    rng = random.Random(7000 + i)
    inventaire = {}
    for f in ('F1', 'F2')[:rng.randint(1, 2)]:
        cases = []
        for k in range(rng.randint(3, 7)):
            cases.append(CaseInventaire(f'{f}-C{k}', 'N', rng.choice(('montant', 'nombre')), f'libellé {k}'))
            if rng.random() < 0.25:
                cases.append(CaseInventaire(f'{f}-C{k}', 'N-1', rng.choice(('montant', 'nombre')), f'libellé {k}'))
        inventaire[f] = tuple(cases)
    cles = [(f, ci.case, ci.colonne) for f, cases in inventaire.items() for ci in cases]
    hors = set(rng.sample(cles, rng.randint(0, 2)))
    libres = [k for k in cles if k not in hors]
    cerfa = [ligne(f, '', case, col) for (f, case, col) in sorted(hors)]
    cabinet = list(cerfa)
    for rang, (f, case, col) in enumerate(libres):
        if rng.random() < 0.3:
            cerfa.append(ligne(f, case, case, col, libelle='lu'))
        cabinet.append(ligne(f, f'Q{rang}', case, col))
    for f in inventaire:
        for j in range(rng.randint(0, 2)):
            cerfa.append(ligne(f, f'{f}-S{j}', '', reserve='propre'))
            cabinet.append(ligne(f, f'{f}-S{j}', '', reserve='propre'))
    defaut = rng.choice((None, None, 'i', 'ii', 'iii'))
    cible = rng.choice(libres)
    f, case, col = cible
    if defaut == 'i':
        cerfa.append(ligne(f, f'X-{i}', case, col))
    elif defaut == 'ii':
        for lignes in (cerfa, cabinet):
            lignes.append(ligne(f, '', case, col))
        cerfa.append(ligne(f, f'X-{i}', case, col))
    elif defaut == 'iii':
        cerfa.extend((ligne(f, f'X-{i}', case, col), ligne(f, f'Y-{i}', case, col)))
        cabinet.append(ligne(f, f'X-{i}', case, col))
    return inventaire, cles, hors, cerfa, cabinet, defaut, cible

def _verifier_fermeture(c, inventaire, cles, hors):
    """Documentation retirée de la version publique."""
    sondes = {'ZZ9', ''} | {x[0] for f in inventaire for x in c.codes_de_saisie(f)} | {k[1] for k in cles}
    atteintes = Counter()
    for f in inventaire:
        for code in sondes:
            for colonne in C.COLONNES:
                r = c.rapprocher(f, code, colonne)
                assert r is None or isinstance(r, (Rapprochement, SANS_EQUIVALENT))
                if isinstance(r, Rapprochement):
                    assert r.colonne == colonne and (f, code, colonne) not in hors
                    atteintes[(r.formulaire, r.case, r.colonne)] += 1
    assert set(atteintes) <= set(cles)
    for cle in cles:
        assert atteintes[cle] == (0 if cle in hors else 1), cle
        f, case, colonne = cle
        assert (case, colonne) in c.hors_formulaire(f) if cle in hors else True
    for f, cases in inventaire.items():
        grille = c.codes_de_saisie(f)
        assert len([x for x in grille if x[4] is not None]) == len([k for k in cles if k[0] == f and k not in hors])
        for code, colonne, genre, _, case in grille:
            if case is not None:
                assert c.code_de_la_piece(f, case, colonne) == code
                assert genre == next(ci.genre for ci in cases if (ci.case, ci.colonne) == (case, colonne))

def test_500_tirages_fermeture_et_defauts_plantes_refuses_au_chargement(tmp_path):
    compte = Counter()
    for i in range(TIRAGES):
        inventaire, cles, hors, cerfa, cabinet, defaut, cible = _fabriquer(i)
        compte[defaut] += 1
        for presentation, lignes in (('cerfa', cerfa), ('cabinet', cabinet)):
            ecrire(tmp_path, presentation, lignes)
            plante = defaut is not None and not (defaut == 'i' and presentation == 'cabinet')
            if plante:
                with pytest.raises(ErreurCorrespondance) as erreur:
                    charger_correspondance('ESSAI', presentation, MILLESIME_ESSAI, inventaire, tmp_path)
                assert cible[1] in str(erreur.value), (i, presentation, defaut)
                continue
            c = charger_correspondance('ESSAI', presentation, MILLESIME_ESSAI, inventaire, tmp_path)
            _verifier_fermeture(c, inventaire, cles, hors)
    assert sum(compte[d] for d in DEFAUTS) >= 50
    assert all(compte[d] >= 10 for d in DEFAUTS), compte
    assert compte[None] >= 50

def test_le_temoin_du_tirage_voit_deux_lignes_pour_une_case(tmp_path):
    """Documentation retirée de la version publique."""
    inventaire = inv('1', '2')
    c = charger(tmp_path, 'cerfa', inventaire, [ligne('F', '2', '2')])
    pirate = C.Correspondance('ESSAI', 'cerfa', MILLESIME_ESSAI, {**c._vers, ('F', 'X', 'N'): Rapprochement('F', '1', 'N')},
                              {'F': c._ordre['F'] + (('X', 'N'),)}, c._genres, c._inverse, c._hors)
    cles = [('F', '1', 'N'), ('F', '2', 'N')]
    _verifier_fermeture(c, inventaire, cles, set())
    with pytest.raises(AssertionError):
        _verifier_fermeture(pirate, inventaire, cles, set())
