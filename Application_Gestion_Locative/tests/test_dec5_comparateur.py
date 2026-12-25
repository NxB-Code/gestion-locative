"""Documentation retirée de la version publique."""
import ast
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from db.fiscal.liasse import controle_releve as K
from db.fiscal.liasse.controle_releve import (CaseCalculee, CaseRelevee, ErreurComparaison, case_depuis_resultat,
                                              classer_ecart_releve, comparer_releve, libelle_etat)
from db.fiscal.liasse.correspondance import CaseInventaire, charger_correspondance
from db.fiscal.liasse.moteur import ResultatCase, arrondir_euro
from db.fiscal.liasse.table import charger_table

DOSSIER_LIASSE = Path(__file__).resolve().parent.parent / 'db' / 'fiscal' / 'liasse'
MILLESIME = 2026
MILLESIME_ESSAI = 2030

def corr(tmp_path, inventaire, lignes=None, presentation='cerfa'):
    """Documentation retirée de la version publique."""
    if lignes is not None:
        entete = ';'.join(('formulaire', 'code_recu', 'colonne', 'formulaire_calcule', 'case_calculee', 'libelle_recu',
                           'reserve', 'source'))
        (tmp_path / f'ESSAI_{presentation}_{MILLESIME_ESSAI}.csv').write_text('\n'.join([entete, *lignes]) + '\n',
                                                                              encoding='utf-8')
    return charger_correspondance('ESSAI', presentation, MILLESIME_ESSAI, inventaire, tmp_path)

def inv(formulaire, *cases):
    sortie = []
    for c in cases:
        nom, _, reste = c.partition('/')
        genre = 'nombre' if reste == 'n' else 'montant'
        colonne = 'N-1' if reste == 'p' else 'N'
        sortie.append(CaseInventaire(nom, colonne, genre, f'lib {nom}'))
    return {formulaire: tuple(sortie)}

def calc(case, euros=None, centimes=None, etat='servi', formulaire='F', portee='', colonne='N', genre='montant',
         degre='certain', raisons=(), termes=()):
    """Documentation retirée de la version publique."""
    if centimes is not None and euros is None:
        euros = arrondir_euro(centimes)
    if etat in ('a_servir', 'vide'):
        euros = centimes = None
    if genre == 'nombre':
        centimes = None
    return CaseCalculee(formulaire, portee, case, colonne, genre, etat, euros, centimes, degre, f'lib {case}', raisons, termes)

def rel(code, valeur, formulaire='F', portee='', colonne='N', genre='montant', libelle=''):
    return CaseRelevee(formulaire, portee, code, colonne, genre, valeur, libelle)

def dict_calc(*cases):
    return {c.cle: c for c in cases}

def un(res):
    """Documentation retirée de la version publique."""
    lignes = [l for l in res.lignes if l.etat != 'calcul_seul']
    assert len(lignes) == 1, [l.etat for l in res.lignes]
    return lignes[0]

def comparer1(tmp_path, case_calc, recu, **options):
    c = corr(tmp_path, inv('F', 'X'))
    return un(comparer_releve([rel('X', recu)], dict_calc(case_calc) if case_calc else {}, c, **options))

@pytest.mark.parametrize('recu,calcule,etat,ecart', [
    (2001, 200000, 'concorde', 100),
    (1999, 200000, 'concorde', -100),
    (2002, 200000, 'a_expliquer', 200),
    (2001, 199999, 'a_expliquer', 101),
    (2999, 300049, 'a_expliquer', -149),
    (5318, 531887, 'concorde', -87),
    (1250, 125000, 'concorde', 0),
    (1998, 200000, 'a_expliquer', -200),
    (2000, 199899, 'a_expliquer', 101),
    (2000, 200101, 'a_expliquer', -101),
    (0, 100, 'concorde', -100),
    (0, 101, 'a_expliquer', -101),
])
def test_seuil_borne_et_signe(recu, calcule, etat, ecart):
    assert classer_ecart_releve(recu, calcule) == (etat, ecart)
    assert classer_ecart_releve(recu, calcule, incertaine=True) == ('egal_incertain' if etat == 'concorde' else 'a_expliquer',
                                                                    ecart)

def test_le_seuil_est_une_constante_a_100_et_strict():
    assert K.SEUIL_ECART_CENTIMES == 100
    assert classer_ecart_releve(0, 100)[0] == 'concorde' and classer_ecart_releve(0, 101)[0] == 'a_expliquer'
    assert classer_ecart_releve(0, -100)[0] == 'concorde' and classer_ecart_releve(0, -101)[0] == 'a_expliquer'

def test_nombre_se_compare_a_l_unite_sans_seuil():
    assert classer_ecart_releve(1, 1, genre='nombre') == ('concorde', 0)
    assert classer_ecart_releve(0, 1, genre='nombre') == ('a_expliquer', -1)
    assert classer_ecart_releve(2, 1, genre='nombre') == ('a_expliquer', 1)
    assert classer_ecart_releve(1, 1, genre='nombre', incertaine=True) == ('egal_incertain', 0)

def test_classer_refuse_une_valeur_absente_ou_non_entiere():
    with pytest.raises(ErreurComparaison):
        classer_ecart_releve(0, None)
    for mauvais in (True, 1.5, '3'):
        with pytest.raises(ErreurComparaison):
            classer_ecart_releve(mauvais, 100)
        with pytest.raises(ErreurComparaison):
            classer_ecart_releve(1, mauvais)
    with pytest.raises(ErreurComparaison):
        classer_ecart_releve(1, 1, genre='texte')

def test_constantes_fermees_et_libelles_exacts():
    assert K.ETATS_CONTROLE == ('concorde', 'egal_incertain', 'arrondi_du_recu', 'a_expliquer', 'non_comparable',
                                'releve_seul', 'calcul_seul', 'non_rapprochee')
    assert K.RAISONS_NON_COMPARABLE == ('sans_calcul', 'portee_absente', 'case_absente', 'a_servir', 'vide',
                                        'incertain_sans_valeur', 'genre')
    assert set(K.LIBELLES_ETATS) == set(K.ETATS_CONTROLE)
    assert K.LIBELLES_ETATS == {
        'concorde': 'concorde', 'egal_incertain': 'égal, valeur incertaine', 'arrondi_du_recu': "écart d'arrondi",
        'a_expliquer': 'à expliquer', 'non_comparable': 'non comparable', 'releve_seul': 'reçue seulement',
        'calcul_seul': 'calculée seulement', 'non_rapprochee': 'non rapprochée'}

def test_c1_c2_c3_par_le_comparateur(tmp_path):
    for centimes, recu, etat, ecart in ((125000, 1250, 'concorde', 0), (200000, 2001, 'concorde', 100),
                                         (200000, 1999, 'concorde', -100), (199999, 2001, 'a_expliquer', 101),
                                         (300049, 2999, 'a_expliquer', -149), (531887, 5318, 'concorde', -87)):
        ligne = comparer1(tmp_path, calc('X', centimes=centimes), recu)
        assert (ligne.etat, ligne.ecart_centimes, ligne.recu) == (etat, ecart, recu)
        assert ligne.calcule_centimes == centimes and ligne.raison_code == '' and libelle_etat(ligne) == K.LIBELLES_ETATS[etat]

def test_valeur_calculee_en_euros_seuls_vaut_euros_fois_100(tmp_path):
    ligne = comparer1(tmp_path, calc('X', euros=2000), 2001)
    assert (ligne.etat, ligne.ecart_centimes, ligne.calcule_centimes) == ('concorde', 100, 200000)
    assert comparer1(tmp_path, calc('X', euros=2000), 2002).etat == 'a_expliquer'

def test_c4_case_sans_valeur_jamais_un_zero(tmp_path):
    for etat in ('a_servir', 'vide'):
        for recu in (4200, 0):
            ligne = comparer1(tmp_path, calc('X', etat=etat, raisons=('la formule cite une case à servir : 10, 12',)), recu)
            assert (ligne.etat, ligne.raison_code, ligne.ecart_centimes) == ('non_comparable', etat, None)
            assert ligne.raison.startswith({'a_servir': 'case à servir au calcul', 'vide': 'case vide sur le formulaire'}[etat])
            assert 'la formule cite une case à servir : 10, 12' in ligne.raison
            assert libelle_etat(ligne) == f'non comparable : {ligne.raison}'

def test_c5_valeur_incertaine(tmp_path):
    a = comparer1(tmp_path, calc('X', euros=780, etat='incertain', degre='incertain', raisons=('R-1',)), 780)
    assert (a.etat, a.ecart_centimes) == ('egal_incertain', 0) and a.degre == 'incertain'
    assert comparer1(tmp_path, calc('X', euros=780, etat='incertain'), 781).etat == 'egal_incertain'
    c = comparer1(tmp_path, calc('X', euros=780, etat='incertain', degre='a_verifier', raisons=('règle R-9',)), 790)
    assert (c.etat, c.ecart_centimes) == ('a_expliquer', 1000)
    assert c.raison == 'valeur calculée incertaine : règle R-9' and c.degre == 'a_verifier'
    d = comparer1(tmp_path, calc('X', etat='incertain', raisons=('à vérifier',)), 790)
    assert (d.etat, d.raison_code, d.ecart_centimes) == ('non_comparable', 'incertain_sans_valeur', None)
    assert d.raison.startswith('valeur incertaine, non calculée')
    e = comparer1(tmp_path, calc('X', euros=780, etat='servi', degre='incertain'), 780)
    assert e.etat == 'egal_incertain'
    assert comparer1(tmp_path, calc('X', euros=780, etat='servi', degre='probable'), 780).etat == 'concorde'

def test_c6_non_rapprochee_et_releve_seul(tmp_path):

    c = corr(tmp_path, inv('F', 'X', 'H'), ['F;11;N;F;X;lib;;essai', 'F;;N;F;H;aide;;essai',
                                            'F;18;N;;;Ligne propre;réserve du cabinet;essai'], 'cabinet')
    res = comparer_releve([rel('ZZ9', 300, libelle='inconnu'), rel('18', 300), rel('X', 300)], {}, c)
    par_code = {l.code_recu: l for l in res.lignes}
    assert par_code['ZZ9'].etat == 'non_rapprochee' and par_code['ZZ9'].libelle == 'inconnu'
    assert par_code['18'].etat == 'releve_seul' and par_code['18'].reserve == 'réserve du cabinet'
    assert par_code['X'].etat == 'non_rapprochee'
    assert [l.recu for l in res.lignes] == [300, 300, 300]
    assert res.a_regarder == 3 and res.comparees == 0

def test_c8_motif_global_repris_tel_quel(tmp_path):
    c = corr(tmp_path, inv('F', 'X'), ['F;11;N;F;X;lib;;essai', 'F;18;N;;;Propre;;essai'], 'cabinet')
    motif = 'Aucune balance de clôture importée pour la période.'
    res = comparer_releve([rel('11', 1000), rel('ZZ', 5), rel('18', 7)], dict_calc(calc('X', euros=1000)), c,
                          motif_sans_calcul=motif)
    par_code = {l.code_recu: l for l in res.lignes}
    assert (par_code['11'].etat, par_code['11'].raison_code, par_code['11'].raison) == ('non_comparable', 'sans_calcul', motif)
    assert par_code['ZZ'].etat == 'non_rapprochee' and par_code['18'].etat == 'releve_seul'
    assert libelle_etat(par_code['11']) == f'non comparable : {motif}'
    assert res.hors_formulaire == 0 and res.calcul_seul_nuls == 0 and len(res.lignes) == 3

def test_c11_calcul_seul_et_nul(tmp_path):
    c = corr(tmp_path, inv('F', 'X', 'Y', 'Z', 'W'))
    res = comparer_releve([], dict_calc(calc('X', euros=5000), calc('Y', euros=0, etat='zero'), calc('Z', etat='a_servir'),
                                        calc('W', euros=7)), c)
    etats = {l.code_recu: l for l in res.lignes}
    assert set(etats) == {'X', 'Y', 'W'}
    assert all(l.etat == 'calcul_seul' and l.recu is None and l.ecart_centimes is None for l in res.lignes)
    assert (etats['X'].nulle, etats['Y'].nulle, etats['W'].nulle) == (False, True, False)
    assert (res.calcul_seul_nuls, res.sans_valeur_des_deux_cotes, res.hors_formulaire) == (1, 1, 0)
    assert res.a_regarder == 2 and res.saisies == 0 and res.comparees == 0

def test_b1_case_hors_formulaire_comptee_pas_listee(tmp_path):
    c = corr(tmp_path, inv('F', 'X', 'AIDE'), ['F;;N;F;AIDE;aide;;essai'])
    res = comparer_releve([rel('X', 10)], dict_calc(calc('X', euros=10), calc('AIDE', euros=3), calc('AIDE', etat='a_servir',
                                                                                                   portee='P')), c,
                          portees_calculees={'F': {'P'}}, noms_de_portee={'F': 'immeuble'})
    assert [l.etat for l in res.lignes] == ['concorde']
    assert (res.hors_formulaire, res.sans_valeur_des_deux_cotes, res.calcul_seul_nuls) == (2, 0, 0)

def test_c18a_c18b_c18c_c18e_raisons_d_absence(tmp_path):
    noms = {'F': 'immeuble'}
    c = corr(tmp_path, inv('F', '1', '9bis'))
    base = dict_calc(calc('1', euros=100, portee='A'))
    options = dict(portees_calculees={'F': {'A'}}, noms_de_portee=noms)
    a = un(comparer_releve([rel('9bis', 500, portee='A')], base, c, **options))
    assert (a.etat, a.raison_code, a.raison) == ('non_comparable', 'case_absente', 'case non calculée pour cet immeuble')
    b = un(comparer_releve([rel('1', 7200, portee='IMM-Z')], base, c, **options))
    assert (b.etat, b.raison_code, b.raison) == ('non_comparable', 'portee_absente', 'immeuble inconnu du calcul')
    ca = corr(tmp_path, inv('F', '1', '1/p'))
    cc = un(comparer_releve([rel('1', 2000, portee='A', colonne='N-1')], base, ca, **options))
    assert (cc.etat, cc.raison_code, cc.raison) == ('non_comparable', 'case_absente', 'case non calculée dans cette colonne')
    ce = corr(tmp_path, inv('F', '1'))
    assert un(comparer_releve([rel('1', 2000, portee='A', colonne='N-1')], base, ce, **options)).etat == 'non_rapprochee'
    assert a.ecart_centimes is None and b.ecart_centimes is None

def test_portee_associe_et_nom_obligatoire(tmp_path):
    c = corr(tmp_path, inv('G', 'A', 'B'))
    base = dict_calc(calc('A', euros=1, formulaire='G', portee='ASS1'))
    options = dict(portees_calculees={'G': {'ASS1'}}, noms_de_portee={'G': 'associé'})
    r = un(comparer_releve([rel('A', 5, formulaire='G', portee='ASS9')], base, c, **options))
    assert r.raison == 'associé inconnu du calcul'
    r = un(comparer_releve([rel('B', 5, formulaire='G', portee='ASS1')], base, c, **options))
    assert r.raison == 'case non calculée pour cet associé'
    with pytest.raises(ErreurComparaison):
        comparer_releve([rel('A', 5, formulaire='G', portee='ASS9')], base, c, portees_calculees={'G': {'ASS1'}})
    with pytest.raises(ErreurComparaison):
        comparer_releve([rel('B', 5, formulaire='G', portee='ASS1')], base, c, portees_calculees={'G': {'ASS1'}},
                        noms_de_portee={'AUTRE': 'immeuble'})

def test_r4_les_noms_de_portee_sont_controles_des_l_entree(tmp_path):
    """Documentation retirée de la version publique."""
    c = corr(tmp_path, inv('G', 'A'))
    base = dict_calc(calc('A', euros=5, formulaire='G', portee='ASS1'))
    releve = [rel('A', 5, formulaire='G', portee='ASS1')]
    portees = {'G': {'ASS1'}}
    with pytest.raises(ErreurComparaison, match='sans nom'):
        comparer_releve(releve, base, c, portees_calculees=portees)
    for nom in ('société', 'Immeuble', 'bien', ''):
        with pytest.raises(ErreurComparaison, match='nom de portée inconnu'):
            comparer_releve(releve, base, c, portees_calculees=portees, noms_de_portee={'G': nom})
    with pytest.raises(ErreurComparaison, match='nom de portée inconnu'):
        comparer_releve([], {}, c, noms_de_portee={'AUTRE': 'société'})
    for nom in ('immeuble', 'associé'):
        res = comparer_releve(releve, base, c, portees_calculees=portees, noms_de_portee={'G': nom})
        assert [l.etat for l in res.lignes] == ['concorde']

def test_r4_une_portee_saisie_sur_un_formulaire_sans_nom_est_refusee(tmp_path):
    c = corr(tmp_path, inv('SD', 'R1'))
    with pytest.raises(ErreurComparaison, match='sans nom'):
        comparer_releve([rel('R1', 5, formulaire='SD', portee='P1')], {}, c)

    res = comparer_releve([rel('R1', 5, formulaire='SD')], {}, c)
    assert [l.etat for l in res.lignes] == ['non_comparable']

def test_r6_portees_calculees_recoupees_avec_les_cles_du_calcul(tmp_path):
    c = corr(tmp_path, inv('F', '1', '9bis'))
    base = dict_calc(calc('1', euros=100, portee='A'))
    noms = {'F': 'immeuble'}
    with pytest.raises(ErreurComparaison, match='portées du calcul'):
        comparer_releve([rel('9bis', 500, portee='A')], base, c, portees_calculees={'F': {'B'}}, noms_de_portee=noms)
    with pytest.raises(ErreurComparaison, match='portées du calcul'):
        comparer_releve([rel('9bis', 500, portee='A')], base, c, noms_de_portee=noms)
    res = comparer_releve([rel('9bis', 500, portee='A')], base, c, portees_calculees={'F': {'A', 'B'}}, noms_de_portee=noms)
    assert un(res).raison == 'case non calculée pour cet immeuble'

def test_c18f_motif_de_portee_dans_la_raison(tmp_path):
    c = corr(tmp_path, inv('F', '1', '9bis'))
    base = dict_calc(calc('1', etat='a_servir', portee='A'))
    ligne = un(comparer_releve([rel('9bis', 500, portee='A')], base, c, portees_calculees={'F': {'A'}},
                               noms_de_portee={'F': 'immeuble'}, motifs_de_portee={('F', 'A'): 'immeuble non loué, R-114'}))
    assert ligne.raison == 'case non calculée pour cet immeuble : immeuble non loué, R-114'
    autre = un(comparer_releve([rel('9bis', 500, portee='A')], base, c, portees_calculees={'F': {'A'}},
                               noms_de_portee={'F': 'immeuble'}, motifs_de_portee={('F', 'B'): 'autre'}))
    assert autre.raison == 'case non calculée pour cet immeuble'

def test_formulaire_sans_portee_case_absente(tmp_path):
    ligne = comparer1(tmp_path, None, 12)
    assert (ligne.etat, ligne.raison_code, ligne.raison) == ('non_comparable', 'case_absente', 'case non calculée pour ce formulaire')

def test_c18d_genre(tmp_path):
    c = corr(tmp_path, inv('F', 'X/n'))
    a = un(comparer_releve([rel('X', 1, genre='montant')], dict_calc(calc('X', euros=1, genre='nombre')), c))
    assert (a.etat, a.raison_code, a.raison) == ('non_comparable', 'genre', 'la pièce porte un montant, le calcul un nombre')
    b = un(comparer_releve([rel('X', 1, genre='nombre')], dict_calc(calc('X', euros=1)), c))
    assert b.raison == 'la pièce porte un nombre, le calcul un montant'
    nombre = un(comparer_releve([rel('X', 0, genre='nombre')], dict_calc(calc('X', euros=1, genre='nombre')), c))
    assert (nombre.etat, nombre.ecart_centimes, nombre.genre) == ('a_expliquer', -1, 'nombre')
    ok = un(comparer_releve([rel('X', 1, genre='nombre')], dict_calc(calc('X', euros=1, genre='nombre')), c))
    assert ok.etat == 'concorde'

def test_c19_ligne_libre_libelle_montre(tmp_path):
    c = corr(tmp_path, inv('F', '9bis'))
    ligne = un(comparer_releve([rel('9 TER', 300, libelle="Dont travaux d'urgence")], {}, c))
    assert (ligne.etat, ligne.libelle, ligne.recu) == ('non_rapprochee', "Dont travaux d'urgence", 300)

def test_une_case_du_releve_en_double_est_refusee(tmp_path):
    c = corr(tmp_path, inv('F', 'X'))
    with pytest.raises(ErreurComparaison):
        comparer_releve([rel('X', 1), rel('X', 2)], {}, c)
    with pytest.raises(ErreurComparaison):
        comparer_releve([rel('ZZ', 1), rel('ZZ', 2)], {}, c)

def test_une_case_calculee_inconnue_de_la_correspondance_est_refusee(tmp_path):
    c = corr(tmp_path, inv('F', 'X'))
    with pytest.raises(ErreurComparaison):
        comparer_releve([], dict_calc(calc('Q', euros=1)), c)

def test_case_calculee_refuse_etats_incoherents():
    with pytest.raises(ValueError):
        CaseCalculee('F', '', 'X', 'N', 'montant', 'a_servir', 0, 0)
    with pytest.raises(ValueError):
        CaseCalculee('F', '', 'X', 'N', 'montant', 'servi', None, None)
    with pytest.raises(ValueError):
        CaseCalculee('F', '', 'X', 'N', 'montant', 'inconnu', 1, 100)

def lignes_somme(tmp_path, signes='+++', extra=()):
    c = corr(tmp_path, inv('F', 'L1', 'L2', 'L3', 'T', *extra))
    termes = tuple((1 if s == '+' else -1, ('F', '', f'L{i + 1}', 'N')) for i, s in enumerate(signes))
    return c, termes

def total(tmp_path, exacts, recus, t_calcule, t_recu, signes='+++', omis=()):
    c, termes = lignes_somme(tmp_path, signes)
    cases = [calc(f'L{i + 1}', centimes=v) for i, v in enumerate(exacts)]
    cases.append(calc('T', centimes=t_calcule, termes=termes))
    relevees = [rel(f'L{i + 1}', v) for i, v in enumerate(recus) if f'L{i + 1}' not in omis]
    relevees.append(rel('T', t_recu))
    res = comparer_releve(relevees, dict_calc(*cases), c)
    return {l.code_recu: l for l in res.lignes}, res

def test_c7a_total_exact_ecart_d_arrondi(tmp_path):
    lignes, res = total(tmp_path, (10060, 20060, 30060), (100, 200, 300), 60180, 600)
    t = lignes['T'].decomposition
    assert lignes['T'].etat == 'arrondi_du_recu' and lignes['T'].ecart_centimes == -180
    assert (t.ecart_total, t.somme_ecarts_lignes, t.reste, t.part_du_recu, t.part_du_calcul) == (-180, -180, 0, 0, 0)
    assert all(lignes[c].etat == 'concorde' and lignes[c].ecart_centimes == -60 for c in ('L1', 'L2', 'L3'))
    assert res.a_regarder == 0 and libelle_etat(lignes['T']) == "écart d'arrondi" and lignes['T'].decomposition.phrase

def test_c7b_somme_des_cases_arrondies(tmp_path):
    lignes, _ = total(tmp_path, (10060, 20060, 30060), (100, 200, 300), 60300, 600)
    t = lignes['T'].decomposition
    assert lignes['T'].etat == 'arrondi_du_recu'
    assert (t.ecart_total, t.somme_ecarts_lignes, t.reste, t.part_du_recu, t.part_du_calcul) == (-300, -180, -120, 0, -120)
    assert t.reste == t.part_du_recu + t.part_du_calcul

def test_c7c_total_recu_faux(tmp_path):
    lignes, _ = total(tmp_path, (10060, 20060, 30060), (100, 200, 300), 60180, 597)
    t = lignes['T'].decomposition
    assert lignes['T'].etat == 'a_expliquer'
    assert (t.ecart_total, t.somme_ecarts_lignes, t.reste, t.part_du_recu, t.part_du_calcul) == (-480, -180, -300, -300, 0)
    assert 'le total reçu n\'est pas la somme de ses lignes reçues : écart de −3 €' in t.phrase
    assert 'écart vient de ses lignes' not in t.phrase

def test_c7d_une_ligne_a_expliquer(tmp_path):
    lignes, _ = total(tmp_path, (10060, 20060, 30060), (100, 250, 300), 60180, 650)
    t = lignes['T'].decomposition
    assert lignes['L2'].etat == 'a_expliquer' and lignes['T'].etat == 'a_expliquer'
    assert (t.ecart_total, t.somme_ecarts_lignes, t.reste, t.part_du_recu, t.part_du_calcul) == (4820, 4820, 0, 0, 0)
    assert "l'écart vient de ses lignes (L2 : +49,40 €)" in t.phrase

def test_c7f_ligne_non_saisie(tmp_path):
    lignes, res = total(tmp_path, (10060, 20060, 30060), (100, 200, 300), 60180, 600, omis=('L3',))
    t = lignes['T'].decomposition
    assert lignes['T'].etat == 'a_expliquer' and t.somme_ecarts_lignes is None and t.reste is None
    assert t.ecart_total == -180 and t.lignes_en_cause == ('L3',)
    assert 'décomposition impossible, ligne non saisie : L3' in t.phrase
    assert lignes['L3'].etat == 'calcul_seul' and lignes['L3'].recu is None

def test_c7e_ligne_retranchee(tmp_path):
    lignes, _ = total(tmp_path, (50070, 30070, 10020), (500, 300, 100), 70120, 700, signes='++-')
    t = lignes['T'].decomposition
    assert [lignes[c].ecart_centimes for c in ('L1', 'L2', 'L3')] == [-70, -70, -20]
    assert lignes['T'].etat == 'arrondi_du_recu'
    assert (t.ecart_total, t.somme_ecarts_lignes, t.reste, t.part_du_recu, t.part_du_calcul) == (-120, -120, 0, 0, 0)

@pytest.mark.parametrize('signe', [2, 0, '+', '-', None])
def test_m1_seuls_les_signes_1_et_moins_1_sont_admis(tmp_path, signe):
    """Documentation retirée de la version publique."""
    c = corr(tmp_path, inv('F', 'L1', 'T'))
    cases = dict_calc(calc('L1', centimes=10060), calc('T', centimes=10060, termes=((1, ('F', '', 'L1', 'N')),)))
    res = comparer_releve([rel('L1', 100), rel('T', 105)], cases, c)
    assert {l.code_recu: l.etat for l in res.lignes}['T'] == 'a_expliquer'
    cases = dict_calc(calc('L1', centimes=10060), calc('T', centimes=10060, termes=((signe, ('F', '', 'L1', 'N')),)))
    with pytest.raises(ErreurComparaison, match='signe de terme inconnu'):
        comparer_releve([rel('L1', 100), rel('T', 105)], cases, c)

PORTEE_A2 = dict(portees_calculees={'A2': {'ASS'}}, noms_de_portee={'A2': 'associé'})

def test_c7j_total_construit_hors_table_a2(tmp_path):
    c = corr(tmp_path, inv('A2', 'A', 'B', 'D', 'E'))
    termes = ((1, ('A2', 'ASS', 'A', 'N')), (-1, ('A2', 'ASS', 'B', 'N')), (-1, ('A2', 'ASS', 'D', 'N')))
    cases = dict_calc(calc('A', euros=6000, formulaire='A2', portee='ASS'), calc('B', euros=2500, formulaire='A2', portee='ASS'),
                      calc('D', euros=1000, formulaire='A2', portee='ASS'),
                      calc('E', euros=2500, formulaire='A2', portee='ASS', termes=termes))
    relevees = [rel(x, v, formulaire='A2', portee='ASS') for x, v in (('A', 6000), ('B', 2500), ('D', 1000), ('E', 2503))]
    lignes = {l.code_recu: l for l in comparer_releve(relevees, cases, c, **PORTEE_A2).lignes}
    t = lignes['E'].decomposition
    assert lignes['E'].etat == 'a_expliquer' and lignes['E'].ecart_centimes == 300
    assert (t.somme_ecarts_lignes, t.part_du_recu, t.part_du_calcul) == (0, 300, 0)
    assert "le total reçu n'est pas la somme de ses lignes reçues : écart de 3 €" in t.phrase
    sans = dict_calc(*(c_ for c_ in cases.values() if c_.case != 'E'), calc('E', euros=2500, formulaire='A2', portee='ASS'))
    simple = {l.code_recu: l for l in comparer_releve(relevees, sans, c, **PORTEE_A2).lignes}['E']
    assert simple.etat == 'a_expliquer' and simple.decomposition is None

def test_c7k_total_a_termes_hors_formulaire_est_une_case_simple(tmp_path):
    c = corr(tmp_path, inv('F', '12', '12TF', '12TEOM'), ['F;;N;F;12TF;aide;;essai', 'F;;N;F;12TEOM;aide;;essai'])
    termes = ((1, ('F', '', '12TF', 'N')), (1, ('F', '', '12TEOM', 'N')))
    cases = dict_calc(calc('12', euros=866, termes=termes), calc('12TF', euros=600), calc('12TEOM', euros=266))
    ligne = un(comparer_releve([rel('12', 870)], cases, c))
    assert (ligne.etat, ligne.ecart_centimes) == ('a_expliquer', 400)
    assert ligne.decomposition is None
    assert '12TF' not in ' '.join(str(v) for v in vars(ligne).values())

def test_c7l_termes_dans_un_autre_formulaire_et_deux_portees(tmp_path):
    c = corr(tmp_path, {'A1': (CaseInventaire('9', 'N', 'montant', ''),), 'SD': (CaseInventaire('R2', 'N', 'montant', ''),)})
    termes = ((1, ('A1', 'IMM-A', '9', 'N')), (1, ('A1', 'IMM-B', '9', 'N')))
    cases = dict_calc(calc('9', centimes=120480, formulaire='A1', portee='IMM-A'),
                      calc('9', centimes=80070, formulaire='A1', portee='IMM-B'),
                      calc('R2', centimes=200600, formulaire='SD', termes=termes))
    relevees = [rel('9', 1204, formulaire='A1', portee='IMM-A'), rel('9', 800, formulaire='A1', portee='IMM-B'),
                rel('R2', 2004, formulaire='SD')]
    res = comparer_releve(relevees, cases, c, portees_calculees={'A1': {'IMM-A', 'IMM-B'}}, noms_de_portee={'A1': 'immeuble'})
    r2 = [l for l in res.lignes if l.code_recu == 'R2'][0]
    t = r2.decomposition
    assert r2.etat == 'arrondi_du_recu'
    assert (t.ecart_total, t.somme_ecarts_lignes, t.reste, t.part_du_recu, t.part_du_calcul) == (-200, -150, -50, 0, -50)

def test_sous_total_arrondi_compte_comme_ligne_concordante(tmp_path):
    c = corr(tmp_path, inv('F', 'L1', 'L2', 'S', 'T'))
    s_termes = ((1, ('F', '', 'L1', 'N')), (1, ('F', '', 'L2', 'N')))
    t_termes = ((1, ('F', '', 'S', 'N')), (1, ('F', '', 'L2', 'N')))
    cases = dict_calc(calc('L1', centimes=10060), calc('L2', centimes=20060), calc('S', centimes=30120, termes=s_termes),
                      calc('T', centimes=50180, termes=t_termes))
    relevees = [rel('L1', 100), rel('L2', 200), rel('S', 300), rel('T', 500)]
    etats = {l.code_recu: l.etat for l in comparer_releve(relevees, cases, c).lignes}
    assert etats == {'L1': 'concorde', 'L2': 'concorde', 'S': 'arrondi_du_recu', 'T': 'arrondi_du_recu'}
    relevees = [rel('L1', 100), rel('L2', 200), rel('S', 297), rel('T', 497)]
    etats = {l.code_recu: l.etat for l in comparer_releve(relevees, cases, c).lignes}
    assert etats['S'] == 'a_expliquer' and etats['T'] == 'a_expliquer'
    relevees = [rel('L1', 100), rel('L2', 200), rel('S', 300), rel('T', 497)]
    lignes = {l.code_recu: l for l in comparer_releve(relevees, cases, c).lignes}
    assert lignes['T'].etat == 'a_expliquer' and lignes['T'].decomposition.part_du_recu == -300

def test_termes_en_boucle_refuses(tmp_path):
    c = corr(tmp_path, inv('F', 'A', 'B'))
    cases = dict_calc(calc('A', centimes=100000, termes=((1, ('F', '', 'B', 'N')),)),
                      calc('B', centimes=100000, termes=((1, ('F', '', 'A', 'N')),)))
    with pytest.raises(ErreurComparaison):
        comparer_releve([rel('A', 2000), rel('B', 2000)], cases, c)

def table_a1():
    return charger_table(DOSSIER_LIASSE / 'tables' / f'2072-A1_{MILLESIME}.csv')

def cas_c7g(tmp_path, ligne_11_recue=None):
    """Documentation retirée de la version publique."""
    table = table_a1()
    index = {l.case: l for l in table.lignes}
    assert index['16'].formule == '6+7+8+9+10+11+12+13-14+15'
    assert index['11'].mode == 'vide' and index['15'].mode == 'vide'
    c = corr(tmp_path, {'A1': tuple(CaseInventaire(l.case, l.colonne, 'montant', l.libelle) for l in table.lignes
                                    if l.colonne == 'N' and l.case in {'6', '7', '8', '9', '10', '11', '12', '13', '14', '15',
                                                                         '16', '12TF', '12TEOM', '13SY', '13CR'})},
             ['A1;;N;A1;12TF;aide;;essai', 'A1;;N;A1;12TEOM;aide;;essai', 'A1;;N;A1;13SY;aide;;essai',
              'A1;;N;A1;13CR;aide;;essai'])
    signes = {'6': 1, '7': 1, '8': 1, '9': 1, '10': 1, '11': 1, '12': 1, '13': 1, '14': -1, '15': 1}
    termes16 = tuple((s, ('A1', 'IMM', k, 'N')) for k, s in signes.items())
    termes12 = ((1, ('A1', 'IMM', '12TF', 'N')), (1, ('A1', 'IMM', '12TEOM', 'N')))
    termes13 = ((1, ('A1', 'IMM', '13SY', 'N')), (1, ('A1', 'IMM', '13CR', 'N')))
    exacts = {'6': 41260, '7': 4000, '8': 31875, '9': 120480, '10': 0, '12': 86600, '13': 153000, '14': 21540}
    cases = [calc(k, centimes=v, portee='IMM', formulaire='A1', etat='zero' if v == 0 else 'servi') for k, v in exacts.items()]
    cases += [calc('11', etat='vide', formulaire='A1', portee='IMM'), calc('15', etat='vide', formulaire='A1', portee='IMM')]
    cases = [calc(x.case, centimes=x.valeur_centimes, formulaire='A1', portee='IMM', termes=termes12) if x.case == '12' else x
             for x in cases]
    cases = [calc(x.case, centimes=x.valeur_centimes, formulaire='A1', portee='IMM', termes=termes13) if x.case == '13' else x
             for x in cases]
    cases.append(calc('16', euros=4158, centimes=415800, formulaire='A1', portee='IMM', termes=termes16))
    recus = {'6': 412, '7': 40, '8': 318, '9': 1204, '10': 0, '12': 866, '13': 1530, '14': 215, '16': 4155}
    if ligne_11_recue is not None:
        recus['11'] = ligne_11_recue
        recus['16'] = 4205
    relevees = [rel(k, v, formulaire='A1', portee='IMM') for k, v in recus.items()]
    return comparer_releve(relevees, dict_calc(*cases), c, portees_calculees={'A1': {'IMM'}}, noms_de_portee={'A1': 'immeuble'})

def test_c7g_total_16_lignes_vides_comptees_zero(tmp_path):
    res = cas_c7g(tmp_path)
    lignes = {l.code_recu: l for l in res.lignes}
    assert set(lignes) == {'6', '7', '8', '9', '10', '12', '13', '14', '16'}
    assert [lignes[k].ecart_centimes for k in ('6', '7', '8', '9', '10', '12', '13', '14')] == [-60, 0, -75, -80, 0, 0, 0, -40]
    assert all(lignes[k].etat == 'concorde' for k in ('6', '7', '8', '9', '10', '12', '13', '14'))
    sel = lignes['16']
    t = sel.decomposition
    assert sel.etat == 'arrondi_du_recu' and sel.ecart_centimes == -300
    assert (t.ecart_total, t.somme_ecarts_lignes, t.reste, t.part_du_recu, t.part_du_calcul) == (-300, -175, -125, 0, -125)
    assert t.lignes_vides_comptees_zero == ('11', '15')
    assert 'ligne 11 vide comptée 0' in t.phrase and 'ligne 15 vide comptée 0' in t.phrase
    assert (res.saisies, res.comparees, res.a_regarder, res.decompte['non_comparable']) == (9, 9, 0, 0)
    assert res.verdict == 'Les 9 cases saisies concordent avec le recalcul.'

def test_c7h_ligne_11_vide_au_calcul_et_recue(tmp_path):
    res = cas_c7g(tmp_path, ligne_11_recue=50)
    lignes = {l.code_recu: l for l in res.lignes}
    t = lignes['16'].decomposition
    assert lignes['16'].etat == 'a_expliquer' and lignes['16'].ecart_centimes == 4700
    assert t.somme_ecarts_lignes is None and t.ecart_total == 4700 and t.lignes_en_cause == ('11',)
    assert 'la ligne 11 est vide au calcul et porte 50 € sur la pièce' in t.phrase
    assert (lignes['11'].etat, lignes['11'].raison_code) == ('non_comparable', 'vide')
    assert lignes['11'].raison.startswith('case vide sur le formulaire')
    assert (res.saisies, res.comparees, res.decompte['non_comparable']) == (10, 9, 1)

def test_lignes_vide_sans_valeur_recue_et_ligne_sans_valeur_au_calcul(tmp_path):
    c, termes = lignes_somme(tmp_path)
    cases = dict_calc(calc('L1', centimes=10000), calc('L2', etat='a_servir'), calc('L3', centimes=10000),
                      calc('T', centimes=20000, termes=termes))
    res = comparer_releve([rel('L1', 100), rel('L3', 100), rel('T', 300)], cases, c)
    t = [l for l in res.lignes if l.code_recu == 'T'][0].decomposition
    assert t.somme_ecarts_lignes is None and 'ligne sans valeur au calcul : L2' in t.phrase and t.lignes_en_cause == ('L2',)
    cases = dict_calc(calc('L1', centimes=10000), calc('L3', centimes=10000), calc('T', centimes=20000, termes=termes))
    res = comparer_releve([rel('L1', 100), rel('L3', 100), rel('T', 300)], cases, c)
    t = [l for l in res.lignes if l.code_recu == 'T'][0].decomposition
    assert 'ligne absente du calcul : L2' in t.phrase

def test_une_ligne_non_comparable_du_total_rend_la_decomposition_impossible(tmp_path):
    c, termes = lignes_somme(tmp_path)
    cases = dict_calc(calc('L1', centimes=10000), calc('L2', centimes=10000), calc('L3', centimes=10000),
                      calc('T', centimes=30000, termes=termes))
    res = comparer_releve([rel('L1', 100), rel('L2', 100, genre='nombre'), rel('L3', 100), rel('T', 305)], cases, c)
    t = [l for l in res.lignes if l.code_recu == 'T'][0]
    assert t.etat == 'a_expliquer' and 'ligne non comparable : L2' in t.decomposition.phrase

def total_a_part(tmp_path, signe, part, degre='certain'):
    """Documentation retirée de la version publique."""
    c, termes = lignes_somme(tmp_path, '++')
    exact = 10000 - signe * 49
    cases = dict_calc(calc('L1', centimes=exact), calc('L2', centimes=exact),
                      calc('T', centimes=2 * exact - signe * part, termes=termes, degre=degre))
    res = comparer_releve([rel('L1', 100), rel('L2', 100), rel('T', 200)], cases, c)
    return {l.code_recu: l for l in res.lignes}, res

def test_a1a_total_calcule_non_recompose_la_sonde(tmp_path):
    c, termes = lignes_somme(tmp_path, '++')
    cases = dict_calc(calc('L1', centimes=10000), calc('L2', centimes=20000), calc('T', centimes=1000000, termes=termes))
    res = comparer_releve([rel('L1', 100), rel('L2', 200), rel('T', 300)], cases, c)
    lignes = {l.code_recu: l for l in res.lignes}
    t = lignes['T'].decomposition
    assert (lignes['L1'].etat, lignes['L2'].etat, lignes['T'].etat) == ('concorde', 'concorde', 'a_expliquer')
    assert (t.ecart_total, t.somme_ecarts_lignes, t.part_du_recu, t.part_du_calcul) == (-970000, 0, 0, -970000)
    assert t.phrase == "le total calculé n'est pas la somme de ses lignes calculées : écart de 9 700,00 €"
    assert res.verdict == '1 case à regarder sur 3 saisies.'

@pytest.mark.parametrize('signe', [1, -1])
def test_a1b_a1c_la_borne_de_la_part_du_calcul(tmp_path, signe):
    ok, res_ok = total_a_part(tmp_path, signe, 100)
    t = ok['T'].decomposition
    assert ok['T'].etat == 'arrondi_du_recu' and t.part_du_calcul == signe * 100 and t.part_du_recu == 0
    assert res_ok.verdict == 'Les 3 cases saisies concordent avec le recalcul.'
    trop, res_trop = total_a_part(tmp_path, signe, 101)
    t = trop['T'].decomposition
    assert trop['T'].etat == 'a_expliquer' and t.part_du_calcul == signe * 101
    assert t.phrase == ("le total calculé n'est pas la somme de ses lignes calculées : écart de "
                        f"{'−' if signe > 0 else ''}1,01 €")
    assert res_trop.verdict == '1 case à regarder sur 3 saisies.'

def test_a2a_un_total_incertain_requalifie_reste_compte_dans_k(tmp_path):
    sans, res_sans = total_a_part(tmp_path, 1, 100)
    avec, res_avec = total_a_part(tmp_path, 1, 100, degre='incertain')
    assert sans['T'].etat == avec['T'].etat == 'arrondi_du_recu'
    assert res_sans.verdict == 'Les 3 cases saisies concordent avec le recalcul.'
    assert res_avec.verdict == 'Les 3 cases saisies concordent avec le recalcul (dont 1 sur une valeur incertaine).'
    assert avec['T'].incertaine and not sans['T'].incertaine

@pytest.mark.parametrize('part, etat', [(150, 'arrondi_du_recu'), (151, 'a_expliquer')])
def test_m2_une_ligne_vide_compte_dans_n_de_la_borne(tmp_path, part, etat):
    """Documentation retirée de la version publique."""
    c, termes = lignes_somme(tmp_path)
    cases = dict_calc(calc('L1', centimes=9951), calc('L2', centimes=9951), calc('L3', etat='vide'),
                      calc('T', centimes=2 * 9951 - part, termes=termes))
    res = comparer_releve([rel('L1', 100), rel('L2', 100), rel('T', 200)], cases, c)
    t = {l.code_recu: l for l in res.lignes}['T']
    assert t.decomposition.lignes_vides_comptees_zero == ('L3',) and t.decomposition.part_du_calcul == part
    assert t.decomposition.part_du_recu == 0 and t.etat == etat

def test_r3_deux_cases_du_releve_visant_la_meme_case_calculee_sont_refusees():
    class CorrespondanceFausse:
        def rapprocher(self, formulaire, code, colonne):
            return SimpleNamespace(formulaire='F', case='9bis', colonne='N', libelle_recu='', reserve='')
        code_de_la_piece, hors_formulaire, codes_de_saisie = (lambda *a: '9bis'), (lambda *a: ()), (lambda *a: ())

    with pytest.raises(ErreurComparaison) as erreur:
        comparer_releve([rel('9bis', 500), rel('9 TER', 300)], {}, CorrespondanceFausse())
    assert str(erreur.value) == "la case calculée ('F', '', '9bis', 'N') est visée par deux cases du relevé"

def test_r5_un_nombre_n_est_jamais_porte_par_des_centimes():
    for euros, centimes in ((None, 3), (3, 300), (3, 3)):
        with pytest.raises(ValueError, match='nombre'):
            CaseCalculee('G', '', 'X', 'N', 'nombre', 'servi', euros, centimes)
    assert CaseCalculee('G', '', 'X', 'N', 'nombre', 'servi', 3).valeur == 3
    assert CaseCalculee('G', '', 'X', 'N', 'montant', 'servi', None, 300).valeur == 300

def test_r7_les_libelles_et_les_textes_sont_en_lecture_seule():
    for table in (K.LIBELLES_ETATS, K._TEXTES_RAISONS):
        with pytest.raises(TypeError):
            table['concorde'] = 'autre'

@pytest.mark.parametrize('t_recu', [599, 601])
def test_r9_total_recu_faux_d_exactement_un_euro_n_est_pas_un_ecart_d_arrondi(tmp_path, t_recu):
    lignes, res = total(tmp_path, (10060, 20060, 30060), (100, 200, 300), 60300, t_recu)
    t = lignes['T'].decomposition
    assert lignes['T'].etat == 'a_expliquer'
    assert t.part_du_recu == (t_recu - 600) * 100 and t.part_du_calcul == -120
    assert f"le total reçu n'est pas la somme de ses lignes reçues : écart de {'−' if t_recu < 600 else ''}1 €" in t.phrase

def test_r10_la_raison_cite_le_premier_avertissement_sinon_la_regle(tmp_path):
    avertissement_puis_regle = ('avertissement A', 'règle B')
    for etat, debut in (('a_servir', 'case à servir au calcul'), ('vide', 'case vide sur le formulaire')):
        ligne = comparer1(tmp_path, calc('X', etat=etat, raisons=avertissement_puis_regle), 5)
        assert ligne.raison == f'{debut} : avertissement A'
        assert comparer1(tmp_path, calc('X', etat=etat, raisons=('règle B',)), 5).raison == f'{debut} : règle B'
        assert comparer1(tmp_path, calc('X', etat=etat), 5).raison == debut
    d = comparer1(tmp_path, calc('X', etat='incertain', raisons=avertissement_puis_regle), 5)
    assert d.raison == 'valeur incertaine, non calculée : avertissement A'
    e = comparer1(tmp_path, calc('X', euros=780, etat='incertain', raisons=avertissement_puis_regle), 790)
    assert e.raison == 'valeur calculée incertaine : avertissement A'
    assert comparer1(tmp_path, calc('X', euros=780, etat='incertain', degre='incertain'), 790).raison.endswith(': degré incertain')

def test_r10_case_depuis_resultat_avertissements_puis_regle():
    resultat = ResultatCase(case='9', colonne='N', valeur_euros=12, valeur_centimes=1204, etat='servi', comptes_sources=(),
                            regle='règle R', degre='probable', variante=None, avertissements=('avert 1', 'avert 2'),
                            arrondi={}, libelle='lib 9')
    c = case_depuis_resultat('A1', None, resultat, termes=[(1, ('A1', '', '8', 'N'))])
    assert c.raisons == ('avert 1', 'avert 2', 'règle R')
    assert (c.formulaire, c.portee, c.case, c.colonne, c.genre, c.etat) == ('A1', '', '9', 'N', 'montant', 'servi')
    assert (c.valeur_euros, c.valeur_centimes, c.degre, c.libelle, c.cle) == (12, 1204, 'probable', 'lib 9', ('A1', '', '9', 'N'))
    assert c.termes == ((1, ('A1', '', '8', 'N')),)
    sans_regle = ResultatCase(case='9', colonne='N', valeur_euros=None, valeur_centimes=None, etat='a_servir', comptes_sources=(),
                              regle='', degre='certain', variante=None, avertissements=('seul',), arrondi={})
    p = case_depuis_resultat('A2', 'ASS', sans_regle, colonne='N-1')
    assert (p.portee, p.colonne, p.raisons) == ('ASS', 'N-1', ('seul',))

def test_r10_degre_a_verifier_sur_une_case_servie(tmp_path):
    a = comparer1(tmp_path, calc('X', euros=780, etat='servi', degre='a_verifier', raisons=('règle R-9',)), 780)
    assert (a.etat, a.ecart_centimes, a.degre) == ('egal_incertain', 0, 'a_verifier')
    b = comparer1(tmp_path, calc('X', euros=780, etat='servi', degre='a_verifier', raisons=('règle R-9',)), 790)
    assert (b.etat, b.raison) == ('a_expliquer', 'valeur calculée incertaine : règle R-9')

def test_r10_nulle_se_juge_sur_la_valeur_et_non_sur_l_etat(tmp_path):
    c = corr(tmp_path, inv('F', 'S', 'I', 'Z', 'P'))
    cases = dict_calc(calc('S', euros=0, etat='servi'), calc('I', euros=0, etat='incertain'), calc('Z', euros=0, etat='zero'),
                      calc('P', euros=5, etat='servi'))
    res = comparer_releve([], cases, c)
    assert {l.code_recu: l.nulle for l in res.lignes} == {'S': True, 'I': True, 'Z': True, 'P': False}

def test_la_portee_d_un_terme_figure_dans_la_phrase_d_une_decomposition_impossible(tmp_path):
    c = corr(tmp_path, {'A1': (CaseInventaire('9', 'N', 'montant', ''),), 'SD': (CaseInventaire('R2', 'N', 'montant', ''),)})
    termes = ((1, ('A1', 'IMM-A', '9', 'N')), (1, ('A1', 'IMM-B', '9', 'N')))
    cases = dict_calc(calc('9', centimes=120480, formulaire='A1', portee='IMM-A'),
                      calc('9', centimes=80070, formulaire='A1', portee='IMM-B'),
                      calc('R2', centimes=200600, formulaire='SD', termes=termes))
    res = comparer_releve([rel('9', 1204, formulaire='A1', portee='IMM-A'), rel('R2', 2004, formulaire='SD')], cases, c,
                          portees_calculees={'A1': {'IMM-A', 'IMM-B'}}, noms_de_portee={'A1': 'immeuble'})
    r2 = [l for l in res.lignes if l.code_recu == 'R2'][0]
    assert r2.etat == 'a_expliquer' and r2.decomposition.lignes_en_cause == ('9 (IMM-B)',)
    assert r2.decomposition.phrase == 'décomposition impossible, ligne non saisie : 9 (IMM-B)'

def test_verdicts_exacts_et_accords(tmp_path):
    c = corr(tmp_path, inv('F', 'X', 'Y', 'Z'))

    def verdict(relevees, calculees):
        return comparer_releve(relevees, dict_calc(*calculees), c).verdict

    assert verdict([], []) == "Aucune case de la liasse reçue n'est saisie."
    assert verdict([rel('X', 10)], [calc('X', euros=10)]) == 'La case saisie concorde avec le recalcul.'
    assert verdict([rel('X', 10), rel('Y', 5)], [calc('X', euros=10), calc('Y', euros=5)]) == \
        'Les 2 cases saisies concordent avec le recalcul.'
    assert verdict([rel('X', 10), rel('Y', 5)], [calc('X', euros=10), calc('Y', euros=5, degre='incertain')]) == \
        'Les 2 cases saisies concordent avec le recalcul (dont 1 sur une valeur incertaine).'
    assert verdict([rel('X', 99)], [calc('X', euros=10)]) == '1 case à regarder sur 1 saisie.'
    assert verdict([rel('X', 99), rel('Y', 99)], [calc('X', euros=10), calc('Y', euros=5)]) == '2 cases à regarder sur 2 saisies.'
    assert verdict([rel('X', 5)], [calc('X', etat='a_servir')]) == \
        "Contrôle partiel : 0 case comparée sur 1 saisie ; 1 n'est pas comparable."
    assert verdict([rel(x, 5) for x in 'XYZ'], [calc(x, etat='a_servir') for x in 'XYZ']) == \
        'Contrôle partiel : 0 case comparée sur 3 saisies ; 3 ne sont pas comparables.'
    assert verdict([rel('X', 10), rel('Y', 5)], [calc('X', euros=10), calc('Y', etat='a_servir')]) == \
        "Contrôle partiel : 1 case comparée sur 2 saisies ; 1 n'est pas comparable."
    assert verdict([rel('X', 10), rel('Y', 5), rel('Z', 4)], [calc('X', euros=10), calc('Y', etat='a_servir'),
                                                               calc('Z', euros=9)]) == \
        "Contrôle partiel : 2 cases comparées sur 3 saisies ; 1 n'est pas comparable ; 1 case à regarder."
    assert verdict([rel('X', 10), rel('Y', 5), rel('ZZ', 4)], [calc('X', euros=10), calc('Y', etat='a_servir'),
                                                               calc('Z', euros=9)]) == \
        "Contrôle partiel : 1 case comparée sur 3 saisies ; 1 n'est pas comparable ; 2 cases à regarder."

def test_decompte_et_invariant(tmp_path):
    c = corr(tmp_path, inv('F', 'A', 'B', 'C', 'D', 'E'), ['F;11;N;F;A;;;essai', 'F;12;N;F;B;;;essai', 'F;13;N;F;C;;;essai',
                                                           'F;14;N;F;D;;;essai', 'F;15;N;F;E;;;essai', 'F;99;N;;;propre;;essai'],
             'cabinet')
    cases = dict_calc(calc('A', euros=10), calc('B', euros=10), calc('C', etat='a_servir'), calc('D', euros=4))
    res = comparer_releve([rel('11', 10), rel('12', 50), rel('13', 1), rel('99', 1), rel('77', 1)], cases, c)
    assert dict(res.decompte) == {'concorde': 1, 'egal_incertain': 0, 'arrondi_du_recu': 0, 'a_expliquer': 1,
                                  'non_comparable': 1, 'releve_seul': 1, 'calcul_seul': 1, 'non_rapprochee': 1}
    assert res.saisies == 5 and res.comparees == 2
    assert res.saisies == res.comparees + res.decompte['non_comparable'] + res.decompte['releve_seul'] + \
        res.decompte['non_rapprochee']
    assert res.a_regarder == 1 + 1 + 1 + 1 and res.sans_valeur_des_deux_cotes == 0
    assert sum(res.decompte.values()) == len(res.lignes)

def test_ordre_de_la_grille_puis_ligne_libre_par_code(tmp_path):
    c = corr(tmp_path, inv('F', 'C', 'A', 'B'))
    res = comparer_releve([rel('B', 1), rel('Z9', 1), rel('A', 1), rel('Y1', 1), rel('C', 1)],
                          dict_calc(calc('C', euros=1), calc('A', euros=1), calc('B', euros=1)), c)
    assert [l.code_recu for l in res.lignes] == ['C', 'A', 'B', 'Y1', 'Z9']

def test_calcul_seul_trouve_sa_place_dans_la_grille(tmp_path):
    c = corr(tmp_path, inv('F', 'C', 'A', 'B'))
    res = comparer_releve([rel('A', 1)], dict_calc(calc('C', euros=1), calc('A', euros=1), calc('B', euros=9)), c)
    assert [(l.code_recu, l.etat) for l in res.lignes] == [('C', 'calcul_seul'), ('A', 'concorde'), ('B', 'calcul_seul')]

def test_aucune_ligne_de_resultat_a_servir_n_est_comparee(tmp_path):
    """Documentation retirée de la version publique."""
    c = corr(tmp_path, inv('F', '16', '18', '21', '23'))
    cases = dict_calc(*(calc(k, etat='a_servir', raisons=('R-114',)) for k in ('16', '18', '21', '23')))
    res = comparer_releve([rel('16', 1934), rel('18', 6456), rel('21', 0), rel('23', 6456)], cases, c)
    assert all(l.etat == 'non_comparable' and l.raison_code == 'a_servir' and l.ecart_centimes is None for l in res.lignes)
    assert res.comparees == 0 and res.verdict == 'Contrôle partiel : 0 case comparée sur 4 saisies ; 4 ne sont pas comparables.'

def inventaire_2072():
    a1 = {}
    for nom in ('2072-A1', '2072-A1-PRETE'):
        for l in charger_table(DOSSIER_LIASSE / 'tables' / f'{nom}_{MILLESIME}.csv').lignes:
            a1.setdefault((l.case, l.colonne), CaseInventaire(l.case, l.colonne, 'montant', l.libelle))
    return {'2072-A1': tuple(a1.values()),
            '2072-SD': tuple(CaseInventaire(c, 'N', 'montant', '') for c in ('R1', 'R2', 'R3', 'R4', 'R5', 'R6', 'R7', 'R8')),
            '2072-A2': tuple(CaseInventaire(c, 'N', 'montant', '') for c in ('A', 'B', 'D', 'E', '22', '23', '24'))}

def test_c10_cabinet_decale_par_la_donnee_livree():
    c = charger_correspondance('2072', 'cabinet', MILLESIME, inventaire_2072())
    cases = dict_calc(*(calc(k, euros=v, formulaire='2072-A1') for k, v in (('10', 640), ('11', 75), ('16', 3915), ('17', 1210))))
    releve = [rel(code, v, formulaire='2072-A1') for code, v in (('11', 640), ('12', 75), ('17', 3915), ('20', 1210), ('18', 300))]
    res = comparer_releve(releve, cases, c)
    par_code = {l.code_recu: l for l in res.lignes}
    assert [par_code[k].etat for k in ('11', '12', '17', '20')] == ['concorde'] * 4
    assert [par_code[k].case for k in ('11', '12', '17', '20')] == ['10', '11', '16', '17']
    assert par_code['18'].etat == 'releve_seul' and par_code['18'].reserve
    assert res.verdict == '1 case à regarder sur 5 saisies.'
    identite = charger_correspondance('2072', 'cerfa', MILLESIME, inventaire_2072())
    faux = comparer_releve([rel('11', 640, formulaire='2072-A1')], cases, identite)
    assert un(faux).etat == 'a_expliquer'

MODULES_INTERDITS = {'datetime', 'time', 'sqlite3', 'flask', 'os', 'io', 'pathlib', 'sys', 'csv', 'json', 'shutil', 'importlib'}

def test_le_module_est_pur_et_ne_cite_pas_le_coeur_de_la_2065():
    source = (DOSSIER_LIASSE / 'controle_releve.py').read_text(encoding='utf-8')
    arbre = ast.parse(source)
    importes = []
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Import):
            importes += [a.name for a in noeud.names]
        elif isinstance(noeud, ast.ImportFrom):
            importes.append(('.' * noeud.level) + (noeud.module or ''))
            importes += [(noeud.module or '') + '.' + a.name for a in noeud.names]
    assert importes, 'aucun import lu : le test serait creux'
    for nom in importes:
        morceaux = {m for m in nom.replace('.', ' ').split()}
        assert not morceaux & MODULES_INTERDITS, nom
        assert 'd2065_balance' not in nom and 'declaration_2065' not in nom, nom
    appeles = {n.id for n in ast.walk(arbre) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(arbre) if isinstance(n, ast.Attribute)}
    assert not appeles & {'open', 'datetime', 'time', 'read_text', 'write_text', '__import__', 'importlib'}, appeles
    annee = re.compile(r'(?<!\d)(19|20)\d\d(?!\d)')
    chaines = [n.value for n in ast.walk(arbre) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    for chaine in chaines:
        assert not annee.search(chaine), chaine
    jetons_pieces_ie = ('liasse_' + 'recue', 'recue_' + 'ie', 'recue_d_' + 'ie', 'liasse_' + 'ie')
    for interdit in ('sqlite3', 'flask', 'Flask', 'valeurs_deposees') + jetons_pieces_ie:
        assert interdit not in source, interdit
    assert not annee.search(source), 'une année en commentaire ou en docstring'
