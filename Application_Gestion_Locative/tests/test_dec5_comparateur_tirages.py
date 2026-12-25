"""Documentation retirée de la version publique."""
import random
import re
from collections import Counter

import pytest

from db.fiscal.liasse import controle_releve as K
from db.fiscal.liasse.controle_releve import CaseCalculee, CaseRelevee, comparer_releve
from db.fiscal.liasse.correspondance import (CaseInventaire, ErreurCorrespondance, SansEquivalent, charger_correspondance)
from db.fiscal.liasse.moteur import arrondir_euro

MILLESIME_ESSAI = 2030
ENTETE = ';'.join(('formulaire', 'code_recu', 'colonne', 'formulaire_calcule', 'case_calculee', 'libelle_recu', 'reserve',
                   'source'))
FORMULAIRES = {'F1': ('P1', 'P2'), 'F2': ('',)}
CASES_F3 = ('L1', 'L2', 'L3', 'T')

def _inventaire(rng):
    inventaire, cellules = {}, {}
    for f in FORMULAIRES:
        cases, cells = [], []
        for i in range(rng.randint(4, 7)):
            genre = 'nombre' if rng.random() < 0.15 else 'montant'
            for colonne in (('N', 'N-1') if rng.random() < 0.3 else ('N',)):
                cases.append(CaseInventaire(f'c{i:02d}', colonne, genre, f'lib c{i:02d}'))
                cells.append((f'c{i:02d}', colonne))
        inventaire[f], cellules[f] = tuple(cases), cells
    inventaire['F3'] = tuple(CaseInventaire(c, 'N', 'montant', f'lib {c}') for c in CASES_F3)
    cellules['F3'] = [(c, 'N') for c in CASES_F3]
    return inventaire, cellules

def _lignes(rng, presentation, cellules):
    """Documentation retirée de la version publique."""
    lignes, hors, offertes = [], {}, []
    for f, cells in cellules.items():
        mis_hors = {c for c in cells if rng.random() < 0.15} if f != 'F3' else set()
        if len(cells) - len(mis_hors) < 3:
            mis_hors = set()
        hors[f] = mis_hors
        for idx, (case, col) in enumerate(cells):
            if (case, col) in mis_hors:
                lignes.append(f'{f};;{col};{f};{case};aide;;essai')
                continue
            offertes.append((f, case, col))
            if presentation == 'cabinet':
                lignes.append(f'{f};k{idx:02d};{col};{f};{case};lib cabinet;;essai')
            elif rng.random() < 0.2:
                lignes.append(f'{f};{case};{col};{f};{case};lib explicite;une réserve;essai')
        for s in range(rng.randint(1, 2)):
            lignes.append(f'{f};S{s};N;;;ligne propre;réserve propre;essai')
    return lignes, hors, offertes

def _defaut(rng, presentation, offertes):
    """Documentation retirée de la version publique."""
    f, case, col = rng.choice(offertes)
    sorte = rng.choice((1, 2, 3) if presentation == 'cerfa' else (2, 3))
    if sorte == 1:
        return sorte, [f'{f};ZZ1;{col};{f};{case};;;essai'], case
    if sorte == 2:
        return sorte, [f'{f};;{col};{f};{case};aide;;essai', f'{f};ZZ2;{col};{f};{case};;;essai'], case
    return sorte, [f'{f};ZA;{col};{f};{case};;;essai', f'{f};ZB;{col};{f};{case};;;essai'], case

def _calcul(rng, inventaire, portees):
    calculees = {}
    for f, cases in inventaire.items():
        if f == 'F3':
            continue
        for portee in (portees if f == 'F1' else ('',)):
            vues = []
            for ci in cases:
                cle = (f, portee, ci.case, ci.colonne)
                precedentes = list(vues)
                if ci.genre == 'montant':
                    vues.append(cle)
                if rng.random() < 0.3:
                    continue
                calculees[cle] = _case(rng, cle, ci.genre, precedentes)
    return calculees

def _case(rng, cle, genre, precedentes):
    f, portee, case, col = cle
    tirage = rng.random()
    etat = ('servi' if tirage < 0.45 else 'zero' if tirage < 0.55 else 'vide' if tirage < 0.65 else 'a_servir'
            if tirage < 0.8 else 'incertain')
    centimes = 0 if etat == 'zero' else rng.randint(0, 500000)
    if genre == 'nombre':
        euros, centimes = (0 if etat == 'zero' else rng.randint(0, 3)), None
    else:
        euros = arrondir_euro(centimes)
    if etat in ('vide', 'a_servir') or (etat == 'incertain' and rng.random() < 0.5):
        euros = centimes = None
    degre = rng.choice(('incertain', 'a_verifier')) if etat == 'incertain' else rng.choice(('certain', 'certain', 'incertain'))
    termes = ()
    if genre == 'montant' and etat == 'servi' and precedentes and rng.random() < 0.3:
        termes = tuple((rng.choice((1, -1)), k) for k in rng.sample(precedentes, min(len(precedentes), rng.randint(1, 3))))
    raisons = (f'avertissement {case}', f'règle {case}') if rng.random() < 0.5 else ()
    return CaseCalculee(f, portee, case, col, genre, etat, euros, centimes, degre, f'lib {case}', raisons, termes)

def _releve(rng, corr, calculees, portees_de_releve):
    relevees = []
    for f, portees in portees_de_releve.items():
        for portee in portees:
            for code, col, genre, _lib, case in corr.codes_de_saisie(f):
                if rng.random() > 0.45:
                    continue
                valeur = rng.randint(0, 5000)
                cc = calculees.get((f, portee, case, col))
                if cc is not None and cc.valeur is not None:
                    base = cc.valeur // 100 if cc.genre == 'montant' else cc.valeur
                    valeur = max(0, base + rng.choice((0, 0, 0, 1, -1, 2, 50)))
                if rng.random() < 0.1:
                    genre = 'nombre' if genre == 'montant' else 'montant'
                relevees.append(CaseRelevee(f, portee, code, col, genre, valeur, f'lu {code}'))
            if rng.random() < 0.2:
                relevees.append(CaseRelevee(f, portee, 'Q9', 'N', 'montant', rng.randint(0, 50), 'code inconnu'))
    return relevees

def _calcul_f3(rng, propre=False):
    """Documentation retirée de la version publique."""
    n = rng.choice((2, 3))
    signes = [1] + [rng.choice((1, -1)) for _ in range(n - 1)]
    calculees, base = {}, 0
    for i in range(n):
        tirage = 0 if propre else rng.random()
        etat = 'servi' if tirage < 0.85 else 'zero' if tirage < 0.9 else 'vide' if tirage < 0.95 else None
        valeur = 0 if etat == 'zero' else rng.randint(500000, 900000) if i == 0 else rng.randint(1000, 200000)
        if etat == 'vide':
            calculees[('F3', '', f'L{i + 1}', 'N')] = CaseCalculee('F3', '', f'L{i + 1}', 'N', 'montant', 'vide')
        elif etat:
            base += signes[i] * valeur
            calculees[('F3', '', f'L{i + 1}', 'N')] = CaseCalculee('F3', '', f'L{i + 1}', 'N', 'montant', etat, arrondir_euro(valeur), valeur)
    tirage = 0 if propre else rng.random()
    delta = (rng.randint(-50 * n, 50 * n) if tirage < 0.4 else
             rng.choice((1, -1)) * rng.randint(50 * n + 1, 100000) if tirage < 0.7 else 0)
    total = max(0, base + delta)
    termes = tuple((signes[i], ('F3', '', f'L{i + 1}', 'N')) for i in range(n))
    if propre or rng.random() > 0.03:
        degre = rng.choice(('certain', 'certain', 'incertain'))
        etat = 'incertain' if not propre and rng.random() < 0.1 else 'servi'
        calculees[('F3', '', 'T', 'N')] = CaseCalculee('F3', '', 'T', 'N', 'montant', etat, arrondir_euro(total), total, degre,
                                                       'lib T', (), termes)
    return calculees

def _releve_f3(rng, corr, calculees, propre=False):
    code = {case: c for c, _col, _genre, _lib, case in corr.codes_de_saisie('F3')}
    recus = {}
    for case in ('L1', 'L2', 'L3'):
        cc = calculees.get(('F3', '', case, 'N'))
        if propre or rng.random() < 0.8:
            base = arrondir_euro(cc.valeur) if cc is not None and cc.valeur is not None else rng.randint(0, 100)
            recus[case] = max(0, base + (0 if propre or rng.random() < 0.7 else rng.choice((1, -1, 3, 40))))
    t = calculees.get(('F3', '', 'T', 'N'))
    if t is not None and (propre or rng.random() < 0.9):
        somme = sum(s * recus.get(k[2], 0) for s, k in t.termes)
        recus['T'] = max(0, somme + (0 if propre or rng.random() < 0.55 else rng.choice((-3, -1, 1, 2, 3, 50))))
    return [CaseRelevee('F3', '', code[case], 'N', 'montant', v, f'lu {case}') for case, v in recus.items()]

def _attendu_total(releve, calculees, corr):
    """Documentation retirée de la version publique."""
    recus = {}
    for r in releve:
        cible = corr.rapprocher(r.formulaire, r.code_recu, r.colonne) if r.formulaire == 'F3' else None
        if cible is not None and not isinstance(cible, SansEquivalent):
            recus[cible.case] = r.valeur
    t = calculees.get(('F3', '', 'T', 'N'))
    if t is None or 'T' not in recus:
        return None
    ecart = recus['T'] * 100 - t.valeur
    if abs(ecart) <= 100:
        return ('egal_incertain' if t.incertaine else 'concorde'), ecart, None
    impossible = mauvaise = False
    somme_recu = somme_calcul = 0
    for s, k in t.termes:
        cc, rv = calculees.get(k), recus.get(k[2])
        if cc is None or (cc.valeur is None and (cc.etat != 'vide' or rv is not None)) or (cc.valeur is not None and rv is None):
            impossible = True
        elif cc.valeur is not None:
            mauvaise = mauvaise or abs(rv * 100 - cc.valeur) > 100
            somme_recu, somme_calcul = somme_recu + s * rv, somme_calcul + s * cc.valeur
    if impossible:
        return 'a_expliquer', ecart, None
    parts = (100 * (recus['T'] - somme_recu), somme_calcul - t.valeur)
    arrondi = not mauvaise and parts[0] == 0 and abs(parts[1]) <= 50 * len(t.termes)
    return ('arrondi_du_recu' if arrondi else 'a_expliquer'), ecart, parts

def _verdict_attendu(corr, releve, calculees, resultat):
    etats = [l.etat for l in resultat.lignes]
    comparees = sum(e in ('concorde', 'egal_incertain', 'arrondi_du_recu', 'a_expliquer') for e in etats)
    non_comp = etats.count('non_comparable')
    regarder = sum(e in ('a_expliquer', 'releve_seul', 'non_rapprochee') for e in etats)
    regarder += sum(1 for l in resultat.lignes if l.etat == 'calcul_seul' and calculees[(l.formulaire, l.portee, l.case, l.colonne)].valeur != 0)
    par_cle = {(l.formulaire, l.portee, l.code_recu, l.colonne): l for l in resultat.lignes if l.etat != 'calcul_seul'}
    cibles = [(r, corr.rapprocher(r.formulaire, r.code_recu, r.colonne)) for r in releve]
    incertaines = sum(calculees[(c.formulaire, r.portee, c.case, c.colonne)].incertaine for r, c in cibles
                      if par_cle[(r.formulaire, r.portee, r.code_recu, r.colonne)].etat in ('egal_incertain', 'arrondi_du_recu'))
    n = len(releve)

    def acc(k, un, plusieurs):
        return f"{k} {un if k < 2 else plusieurs}"
    if n == 0:
        return "Aucune case de la liasse reçue n'est saisie."
    if non_comp:
        suite = "n'est pas comparable" if non_comp == 1 else 'ne sont pas comparables'
        texte = f"Contrôle partiel : {acc(comparees, 'case comparée', 'cases comparées')} sur {acc(n, 'saisie', 'saisies')} ; {non_comp} {suite}"
        return texte + (f" ; {acc(regarder, 'case à regarder', 'cases à regarder')}" if regarder else '') + '.'
    if regarder:
        return f"{acc(regarder, 'case à regarder', 'cases à regarder')} sur {acc(n, 'saisie', 'saisies')}."
    texte = "La case saisie concorde avec le recalcul" if n == 1 else f"Les {n} cases saisies concordent avec le recalcul"
    return texte + (f" (dont {incertaines} sur une valeur incertaine)" if incertaines else '') + '.'

def _ecrire(tmp_path, presentation, lignes, inventaire):
    (tmp_path / f'ESSAI_{presentation}_{MILLESIME_ESSAI}.csv').write_text('\n'.join([ENTETE, *lignes]) + '\n', encoding='utf-8')
    return charger_correspondance('ESSAI', presentation, MILLESIME_ESSAI, inventaire, tmp_path)

def _tirage(graine, tmp_path):
    """Documentation retirée de la version publique."""
    rng = random.Random(graine)
    presentation = 'cerfa' if graine % 2 == 0 else 'cabinet'
    inventaire, cellules = _inventaire(rng)
    lignes, hors, offertes = _lignes(rng, presentation, cellules)
    plante = rng.random() < 0.35
    sorte, ajout, visee = 0, [], ''
    if plante:
        sorte, ajout, visee = _defaut(rng, presentation, offertes)
    try:
        corr = _ecrire(tmp_path, presentation, lignes + ajout, inventaire)
    except ErreurCorrespondance as erreur:
        return plante, sorte, erreur, visee, None
    portees = ('P1', 'P2') if rng.random() < 0.7 else ('P1',)
    seul = graine % 5 == 1
    propre = seul or rng.random() < 0.5
    calculees = {} if seul else _calcul(rng, inventaire, portees)
    calculees.update(_calcul_f3(rng, propre))
    portees_releve = {} if seul else {'F1': ('P1', 'P2', 'PX') if rng.random() < 0.5 else ('P1', 'P2'), 'F2': ('',)}
    releve = _releve(rng, corr, calculees, portees_releve) + _releve_f3(rng, corr, calculees, propre)
    motif = 'pas de calcul' if rng.random() < 0.05 else ''
    options = dict(portees_calculees={'F1': set(portees)}, noms_de_portee={'F1': 'immeuble'},
                   motifs_de_portee={('F1', 'P1'): 'motif de P1'} if rng.random() < 0.5 else {}, motif_sans_calcul=motif)
    return plante, sorte, corr, visee, (releve, calculees, options)

def _verifier(corr, releve, calculees, options, resultat):
    motif = options['motif_sans_calcul']
    cles = Counter((r.formulaire, r.portee, r.code_recu, r.colonne) for r in releve)
    lignes_releve = [l for l in resultat.lignes if l.etat != 'calcul_seul']
    assert Counter((l.formulaire, l.portee, l.code_recu, l.colonne) for l in lignes_releve) == cles
    assert all(n == 1 for n in cles.values())
    cibles = Counter()
    for r in releve:
        cible = corr.rapprocher(r.formulaire, r.code_recu, r.colonne)
        if cible is not None and not isinstance(cible, SansEquivalent):
            cibles[(cible.formulaire, r.portee, cible.case, cible.colonne)] += 1
    visees = set(cibles)
    seuls = Counter((l.formulaire, l.portee, l.case, l.colonne) for l in resultat.lignes if l.etat == 'calcul_seul')
    assert all(n == 1 for n in seuls.values())
    assert all(n == 1 for n in (cibles + seuls).values())
    attendus = set()
    if not motif:
        for cle, cc in calculees.items():
            if cle not in visees and (cc.case, cc.colonne) not in corr.hors_formulaire(cc.formulaire) and cc.valeur is not None:
                attendus.add(cle)
    assert set(seuls) == attendus and not set(seuls) & visees
    assert all(l.etat in K.ETATS_CONTROLE for l in resultat.lignes)
    assert sum(resultat.decompte.values()) == len(resultat.lignes)
    d = resultat.decompte
    assert resultat.saisies == len(releve) == resultat.comparees + d['non_comparable'] + d['releve_seul'] + d['non_rapprochee']
    assert resultat.verdict == _verdict_attendu(corr, releve, calculees, resultat)
    for ligne in resultat.lignes:
        if ligne.etat == 'non_comparable':
            assert ligne.raison_code in K.RAISONS_NON_COMPARABLE and ligne.raison and K.libelle_etat(ligne).startswith('non compar')
            assert ligne.ecart_centimes is None
        else:
            assert ligne.raison_code == ''
    par_cle = {(l.formulaire, l.portee, l.code_recu, l.colonne): l for l in lignes_releve}
    for r in releve:
        ligne = par_cle[(r.formulaire, r.portee, r.code_recu, r.colonne)]
        cible = corr.rapprocher(r.formulaire, r.code_recu, r.colonne)
        if cible is None:
            assert ligne.etat == 'non_rapprochee'
        elif isinstance(cible, SansEquivalent):
            assert ligne.etat == 'releve_seul'
        elif motif:
            assert (ligne.etat, ligne.raison) == ('non_comparable', motif)
        else:
            cc = calculees.get((cible.formulaire, r.portee, cible.case, cible.colonne))
            if cc is not None and cc.valeur is None:
                assert ligne.etat == 'non_comparable' and ligne.ecart_centimes is None
            if cc is None:
                assert ligne.etat == 'non_comparable' and ligne.raison_code in ('portee_absente', 'case_absente')
            elif cc.valeur is not None and cc.genre == r.genre and not cc.termes:
                ecart = r.valeur * 100 - cc.valeur if r.genre == 'montant' else r.valeur - cc.valeur
                limite = 100 if r.genre == 'montant' else 0
                attendu = 'a_expliquer' if abs(ecart) > limite else ('egal_incertain' if cc.incertaine else 'concorde')
                assert (ligne.etat, ligne.ecart_centimes) == (attendu, ecart)
            elif cc.valeur is not None and cc.genre != r.genre:
                assert (ligne.etat, ligne.raison_code) == ('non_comparable', 'genre')
        if ligne.decomposition is not None and ligne.decomposition.reste is not None:
            t = ligne.decomposition
            assert t.reste == t.part_du_recu + t.part_du_calcul and t.ecart_total == t.somme_ecarts_lignes + t.reste
    attendu = _attendu_total(releve, calculees, corr)
    if attendu is not None and not motif:
        ligne = next(l for l in lignes_releve if l.formulaire == 'F3' and corr.rapprocher('F3', l.code_recu, 'N').case == 'T')
        assert (ligne.etat, ligne.ecart_centimes) == attendu[:2], attendu
        decomposition = ligne.decomposition
        if attendu[2] is not None:
            assert (decomposition.part_du_recu, decomposition.part_du_calcul) == attendu[2]
        elif attendu[0] == 'a_expliquer':
            assert decomposition is None or decomposition.reste is None

def test_500_tirages_une_case_une_ligne(tmp_path_factory):
    plantes, par_sorte, etats, raisons, decompositions, appels = 0, Counter(), Counter(), Counter(), 0, 0
    formes, accord = set(), 0
    for graine in range(500):
        dossier = tmp_path_factory.mktemp(f't{graine}')
        plante, sorte, corr, visee, donnees = _tirage(graine, dossier)
        if plante:
            assert isinstance(corr, ErreurCorrespondance), graine
            assert visee in str(corr), (graine, str(corr))
            plantes += 1
            par_sorte[sorte] += 1
            continue
        assert not isinstance(corr, ErreurCorrespondance), (graine, str(corr))
        releve, calculees, options = donnees
        resultat = comparer_releve(releve, calculees, corr, **options)
        appels += 1
        _verifier(corr, releve, calculees, options, resultat)
        etats.update(l.etat for l in resultat.lignes)
        raisons.update(l.raison_code for l in resultat.lignes if l.etat == 'non_comparable')
        decompositions += sum(1 for l in resultat.lignes if l.decomposition is not None and l.decomposition.reste is not None)
        formes.add(re.sub(r'\d+', 'N', resultat.verdict))
        accord += 'concord' in resultat.verdict
    assert plantes >= 50 and all(par_sorte[s] >= 10 for s in (1, 2, 3)), (plantes, par_sorte)
    assert appels + plantes == 500
    assert set(etats) == set(K.ETATS_CONTROLE), set(K.ETATS_CONTROLE) - set(etats)
    assert etats['arrondi_du_recu'] >= 20 and etats['a_expliquer'] >= 20, etats
    assert set(raisons) == set(K.RAISONS_NON_COMPARABLE), set(K.RAISONS_NON_COMPARABLE) - set(raisons)
    assert decompositions >= 50, decompositions
    assert len(formes) >= 4 and accord >= 20, (formes, accord)
    assert 'Les N cases saisies concordent avec le recalcul (dont N sur une valeur incertaine).' in formes, formes

def test_semis_immeuble_prete_et_portee_disparue(tmp_path):
    """Documentation retirée de la version publique."""
    inventaire = {'F1': (CaseInventaire('1', 'N', 'montant', ''), CaseInventaire('9bis', 'N', 'montant', ''))}
    corr = _ecrire(tmp_path, 'cerfa', [], inventaire)
    calculees = {('F1', 'P1', '1', 'N'): CaseCalculee('F1', 'P1', '1', 'N', 'montant', 'servi', 10, 1000),
                 ('F1', 'P2', '1', 'N'): CaseCalculee('F1', 'P2', '1', 'N', 'montant', 'servi', 20, 2000)}
    releve = [CaseRelevee('F1', 'P1', '9bis', 'N', 'montant', 500), CaseRelevee('F1', 'P3', '1', 'N', 'montant', 7200),
              CaseRelevee('F1', 'P2', '1', 'N', 'montant', 20)]
    resultat = comparer_releve(releve, calculees, corr, portees_calculees={'F1': {'P1', 'P2'}},
                               noms_de_portee={'F1': 'immeuble'})
    raisons = {(l.portee, l.code_recu): l.raison for l in resultat.lignes if l.etat == 'non_comparable'}
    assert raisons == {('P1', '9bis'): 'case non calculée pour cet immeuble', ('P3', '1'): 'immeuble inconnu du calcul'}
    _verifier(corr, releve, calculees, dict(motif_sans_calcul=''), resultat)
