"""Documentation retirée de la version publique."""
import hashlib
import pathlib
import re
import shutil
import sqlite3

import pytest

from db import balance_importee as bi
from db import releves_liasse as R
from db.fiscal import controle_liasse as CL
from db.fiscal import d2033_balance as a33
from db.fiscal.liasse import declaration_2031 as d31
from db.fiscal.liasse.controle_releve import ErreurComparaison, comparer_releve
from db.fiscal.liasse.correspondance import charger_correspondance
from tests.ec1a_outils import exercice as semer_exercice
from tests.ec1a_outils import societe as semer_societe
from tests.ec1a_outils import sql
from tests.test_dec5_comparateur import calc, corr, inv, rel

DEBUT, FIN = '2025-01-01', '2025-12-31'
DOSSIER_TABLES = a33.REPERTOIRE_TABLES
BALANCE_C16A = [('706', '', '14250,40'), ('512', '14250,40', '')]
FORMULAIRES = ('2033-A', '2033-B', '2033-C', '2033-D', '2033-E', '2031')
G_MESURES = {'2033-A': 58, '2033-B': 80, '2033-C': 93, '2033-D': 81, '2033-E': 34, '2031': 76}
TERMES_232 = ('210', '214', '218', '222', '224', '226', '230')
MOTIF_PLANCHER = "Année antérieure au plancher"
LIBELLE_PLANCHER = "Choisir une année à partir du plancher ou régler le plancher de saisie"
SEPT = ('A-DENOMINATION', 'A-ADRESSE', 'A-SIREN', 'EXO-DEBUT', 'EXO-FIN', 'REGIME', 'B-ACTIVITES')
AIDES = {'2033-B': {('R330-658', 'N'), ('R330-678', 'N')}, '2033-E': {('R2033E-SEUIL', 'N')}}

def _ouvrir(db):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys = ON')
    return c

def _semer(db, ident, debut, fin, cloture=''):
    sql(db, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2025', '')")
    semer_societe(db, ident, regime_2026='LMNP-BIC', regime='LMNP', forme='SCI', cloture=cloture)
    semer_exercice(db, debut, fin, statut='ouvert', id_societe=ident)
    c = _ouvrir(db)
    try:
        bi.importer_saisie(c, ident, f'EX-{ident}-{debut}', 'cloture', [(compte, 'x', d, k) for compte, d, k in BALANCE_C16A])
        c.commit()
    finally:
        c.close()

@pytest.fixture
def lmnp(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'SOC-M', DEBUT, FIN)
    return db_test, 'SOC-M'

@pytest.fixture
def decale(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'SOC-D', '2024-07-01', '2025-06-30', cloture='30/06')
    return db_test, 'SOC-D'

def _grille(formulaire='2031', millesime=2026):
    corr_ = charger_correspondance('2031', 'cerfa', millesime, CL.inventaire_des_cases('2031', millesime))
    return corr_, {(c, col): genre for c, col, genre, _, _ in corr_.codes_de_saisie(formulaire)}

def _releve(db, ident, saisies, debut=DEBUT, fin=FIN):
    """Documentation retirée de la version publique."""
    c = _ouvrir(db)
    try:
        id_releve = R.creer_releve(c, ident, '2031', debut, fin, 'cerfa')
        c.commit()
        for formulaire, valeurs in saisies.items():
            _, grille = _grille(formulaire)
            R.enregistrer_cases(c, id_releve, formulaire, '', {(code, 'N'): str(v) for code, v in valeurs.items()}, grille,
                                R.jeton_etat(c, id_releve), (), None)
            c.commit()
    finally:
        c.close()
    return id_releve

def _controler(db, ident, debut=DEBUT, fin=FIN):
    c = _ouvrir(db)
    try:
        return CL.controler(c, ident, '2031', debut, fin)
    finally:
        c.close()

def _liasse(db, ident, debut=DEBUT, fin=FIN, repertoire=None):
    c = _ouvrir(db)
    try:
        return CL.liasse_calculee(c, ident, '2031', debut, fin, repertoire)
    finally:
        c.close()

def _empreinte(db):
    c = sqlite3.connect(db)
    try:
        return hashlib.sha256('\n'.join(c.iterdump()).encode('utf-8')).hexdigest()
    finally:
        c.close()

def test_c16a_218_et_232_concordent_par_l_adaptateur_et_rien_n_est_ecrit(lmnp):
    db, ident = lmnp
    _releve(db, ident, {'2033-B': {'218': 14250, '232': 14250}})
    avant = _empreinte(db)
    c = _ouvrir(db)
    try:
        changements = c.total_changes
        controle = CL.controler(c, ident, '2031', DEBUT, FIN)
        assert c.total_changes == changements and not c.in_transaction
    finally:
        c.close()
    assert _empreinte(db) == avant
    res, liasse = controle.resultat, controle.liasse
    assert liasse.motif == '' and liasse.millesime == 2026 and liasse.portees == {} and not liasse.noms_de_portee
    assert (res.saisies, res.comparees, res.a_regarder) == (2, 2, 9)
    par_code = {l.code_recu: l for l in res.lignes}
    assert par_code['218'].etat == 'concorde' and par_code['218'].ecart_centimes == -40 and par_code['218'].degre == 'probable'
    assert par_code['232'].etat == 'concorde' and par_code['232'].ecart_centimes == 0 and par_code['232'].degre == 'certain'
    assert par_code['232'].calcule_centimes == 1425000 and par_code['218'].calcule_centimes == 1425040
    assert res.verdict == "9 cases à regarder sur 2 saisies." and res.decompte['concorde'] == 2 and res.decompte['a_expliquer'] == 0

def test_c16b_plancher_le_refus_de_l_adaptateur_est_repris_tel_quel(lmnp):
    db, ident = lmnp
    _releve(db, ident, {'2033-B': {'218': 14250}})
    sql(db, "DELETE FROM parametres WHERE cle = 'annee_plancher_saisie' AND id_societe = ''")
    liasse = _liasse(db, ident)
    controle = _controler(db, ident)
    assert liasse.cases == {} and liasse.portees == {} and liasse.notes == ()
    assert liasse.motif.startswith(MOTIF_PLANCHER) and liasse.issue['libelle'] == LIBELLE_PLANCHER
    assert liasse.issue['endpoint'] == 'fiscal.fiscal_synthese'
    assert set(liasse.inventaire) == set(FORMULAIRES) and all(liasse.inventaire[f] for f in FORMULAIRES)
    assert {l.raison_code for l in controle.resultat.lignes} == {'sans_calcul'} and controle.resultat.comparees == 0
    assert liasse.motif == controle.liasse.motif and controle.liasse.issue == liasse.issue

def test_un_refus_du_calcul_est_repris_tel_quel_motif_et_issue_complets(db_test):
    semer_societe(db_test, 'SOC-P', regime_2026='LMP', regime='LMP', forme='Nom propre')
    liasse = _liasse(db_test, 'SOC-P')
    refus = a33.calculer_depuis_la_balance('SOC-P', 2025)
    assert isinstance(refus, a33.Refus2033) and refus.motif == a33.MOTIF_LMP
    assert (liasse.motif, liasse.issue) == (refus.motif, refus.issue) and liasse.cases == {}

def test_la_nature_hors_liste_reste_refusee():
    assert CL.NATURES_CONTROLEES == ('2072', '2031', '2065')
    with pytest.raises(CL.ErreurLiasse):
        CL.liasse_calculee(None, 'SOC-M', 'CA3', DEBUT, FIN)
    with pytest.raises(CL.ErreurLiasse):
        CL.inventaire_des_cases('CA3', 2026)
    with pytest.raises(CL.ErreurLiasse):
        CL.liasse_calculee(None, 'SOC-M', '2031', DEBUT, 'sans date')

def test_c14_option_non_choisie_les_douze_cases_sont_non_comparables_avec_l_option_nommee(lmnp):
    db, ident = lmnp
    assert len(d31.CASES_DEPENDANT_DE_L_OPTION) == 12
    _releve(db, ident, {'2031': {code: 900 for code in d31.CASES_DEPENDANT_DE_L_OPTION}})
    controle = _controler(db, ident)
    for code in d31.CASES_DEPENDANT_DE_L_OPTION:
        cc = controle.liasse.cases[('2031', '', code, 'N')]
        assert cc.etat == 'a_servir' and cc.valeur is None and cc.raisons[0] == d31.MOTIF_OPTION
    lignes = [l for l in controle.resultat.lignes if l.recu is not None]
    assert len(lignes) == 12 and {l.etat for l in lignes} == {'non_comparable'} and {l.raison_code for l in lignes} == {'a_servir'}
    assert all(l.raison == "case à servir au calcul : " + d31.MOTIF_OPTION and 'art. 39 C' in l.raison for l in lignes)
    assert controle.resultat.comparees == 0 and controle.resultat.verdict.startswith("Contrôle partiel : 0 case comparée sur 12")

def test_option_choisie_les_douze_cases_ne_portent_plus_le_motif_de_l_option(lmnp):
    db, ident = lmnp
    sql(db, "INSERT INTO parametres (cle, valeur, id_societe) VALUES (?, 'a', ?)", (f'39c_option:EX-{ident}-{DEBUT}', ident))
    liasse = _liasse(db, ident)
    cases = [liasse.cases[('2031', '', code, 'N')] for code in d31.CASES_DEPENDANT_DE_L_OPTION]
    assert all(cc.raisons and cc.raisons[0] != d31.MOTIF_OPTION and 'art. 39 C' not in cc.raisons[0] for cc in cases)
    assert liasse.cases[('2031', '', 'C1-BENEFICE', 'N')].raisons[0] == 'la formule cite une case à renseigner : 352'

def test_la_grille_par_formulaire_est_celle_de_la_mesure_et_totalise_422():
    corr_, _ = _grille()
    assert {f: len(corr_.codes_de_saisie(f)) for f in FORMULAIRES} == G_MESURES and sum(G_MESURES.values()) == 422
    inventaire = CL.inventaire_des_cases('2031', 2026)
    assert {f: len(inventaire[f]) for f in FORMULAIRES} == {'2033-A': 58, '2033-B': 82, '2033-C': 93, '2033-D': 81, '2033-E': 35,
                                                           '2031': 76}

def test_l_inventaire_couvre_le_calcul_et_les_genres_viennent_de_l_inventaire(lmnp):
    db, ident = lmnp
    liasse = _liasse(db, ident)
    genres = {(f, c.case, c.colonne): c.genre for f, cases in liasse.inventaire.items() for c in cases}
    assert set(liasse.cases) and all(k[1] == '' and (k[0], k[2], k[3]) in genres for k in liasse.cases)
    assert all(cc.genre == genres[(cc.formulaire, cc.case, cc.colonne)] for cc in liasse.cases.values())
    assert {k[0] for k in liasse.cases} == set(FORMULAIRES) and len(liasse.cases) == 422
    assert sum(1 for cc in liasse.cases.values() if cc.valeur is not None) == 189
    assert ('2033-C', '490', 'N-1') in {(k[0], k[2], k[3]) for k in liasse.cases}

def test_aucun_des_sept_codes_de_texte_n_est_offert_ni_calcule(lmnp):
    db, ident = lmnp
    assert CL.CODES_TEXTE_2031 == SEPT
    corr_, grille = _grille('2031')
    assert not {code for code, _ in grille} & set(SEPT) and len(grille) == 76
    liasse = _liasse(db, ident)
    assert not {c.case for c in liasse.inventaire['2031']} & set(SEPT)
    assert not {k[2] for k in liasse.cases if k[0] == '2031'} & set(SEPT)
    calcul = CL.a31.calculer_liasse_lmnp(ident, 2025)
    assert {c for c, v in calcul.resultat2031.cases.items() if isinstance(v, d31.CaseTexte)} == set(SEPT)
    assert liasse.notes == (CL.NOTE_RUBRIQUES_2031,) and 'SIREN' in CL.NOTE_RUBRIQUES_2031

def test_les_trois_lignes_d_aide_sont_hors_formulaire_et_les_reperes_imprimes_restent_dans_la_grille():
    corr_, _ = _grille()
    for formulaire in FORMULAIRES:
        assert set(corr_.hors_formulaire(formulaire)) == AIDES.get(formulaire, set())
        offerts = {code for code, *_ in corr_.codes_de_saisie(formulaire)}
        assert not {code for code, _ in AIDES.get(formulaire, set())} & offerts
    assert corr_.rapprocher('2033-B', 'R330-658', 'N') is None and corr_.rapprocher('2033-E', 'R2033E-SEUIL', 'N') is None
    d = {code for code, *_ in corr_.codes_de_saisie('2033-D')}
    e = {code for code, *_ in corr_.codes_de_saisie('2033-E')}
    assert {f'IC-L{i}' for i in range(1, 8)} <= d and {'E-DUREE', 'E-CESSATION'} <= e

def test_les_cases_nombre_sont_relevees_dans_les_tables_et_seules_elles_sont_des_nombres():
    mots = re.compile(r"effectif|apprentis|handicapés|nombre d'|durée de l'exercice en mois", re.I)
    tables = CL._tables_lmnp(None, 2026)
    trouvees = {(f, l.case) for f, t in tables.items() for l in t.lignes if mots.search(l.libelle)}
    cochees = {('2031', c) for c in CL.CASES_A_COCHER_2031}
    assert trouvees | cochees == set(CL.CASES_NOMBRE_LMNP) and len(trouvees) == 7 and len(CL.CASES_NOMBRE_LMNP) == 17
    libelles = {l.case: l.libelle for l in tables['2031'].lignes}
    assert all(libelles[c].endswith('(case à cocher)') for c in CL.CASES_A_COCHER_2031)
    corr_, _ = _grille()
    genres = {(f, code): genre for f in FORMULAIRES for code, _, genre, _, _ in corr_.codes_de_saisie(f)}
    assert {k for k, g in genres.items() if g == 'nombre'} == set(CL.CASES_NOMBRE_LMNP)
    assert genres[('2033-E', 'E-DUREE')] == 'nombre' and genres[('2033-B', '218')] == 'montant'

def test_les_termes_sont_ceux_des_formules_des_tables_avec_le_genre_de_leur_total(lmnp):
    db, ident = lmnp
    liasse = _liasse(db, ident)
    tables = CL._tables_lmnp(None, 2026)
    attendus = {}
    for f, t in tables.items():
        for l in t.lignes:
            if l.mode == 'formule':
                attendus[(f, '', l.case, l.colonne)] = tuple((s, (f, '', c, l.colonne)) for s, c in l.termes)
    avec = {k: cc.termes for k, cc in liasse.cases.items() if cc.termes}
    assert attendus == avec and len(attendus) == 31
    assert avec[('2033-B', '', '232', 'N')] == tuple((1, ('2033-B', '', c, 'N')) for c in TERMES_232)
    for cle, termes in avec.items():
        for signe, kt in termes:
            assert signe in (1, -1) and kt in liasse.cases
            assert liasse.cases[kt].genre == liasse.cases[cle].genre == 'montant'

def test_la_part_du_calcul_de_chaque_total_reste_sous_la_borne_sur_les_jeux_de_test(lmnp):
    db, ident = lmnp
    liasse = _liasse(db, ident)
    comptes = 0
    for cle, cc in liasse.cases.items():
        if cc.termes and cc.valeur is not None and all(liasse.cases[kt].valeur is not None for _, kt in cc.termes):
            part = cc.valeur - sum(s * liasse.cases[kt].valeur for s, kt in cc.termes)
            assert abs(part) <= 50 * len(cc.termes), cle
            comptes += 1
    assert comptes >= 5
    assert liasse.cases[('2033-B', '', '218', 'N')].valeur_centimes == 1425040
    assert liasse.cases[('2033-B', '', '232', 'N')].valeur == 1425000

def _jeu(tmp_path, genre, total_centimes):
    """Documentation retirée de la version publique."""
    correspondance = corr(tmp_path, inv('F', 'T', 'a', 'n/n' if genre == 'nombre' else 'n'))
    n = calc('n', euros=7, genre='nombre') if genre == 'nombre' else calc('n', centimes=800)
    calculees = {('F', '', 'T', 'N'): calc('T', centimes=total_centimes, termes=((1, ('F', '', 'a', 'N')), (1, ('F', '', 'n', 'N')))),
                 ('F', '', 'a', 'N'): calc('a', centimes=50100), ('F', '', 'n', 'N'): n}
    return [rel('T', 507), rel('a', 500), rel('n', 7, genre=genre)], calculees, correspondance

def test_a3bis_un_total_montant_dont_un_terme_est_un_nombre_leve_l_erreur_de_comparaison(tmp_path):
    releves, calculees, correspondance = _jeu(tmp_path, 'nombre', 50107)
    with pytest.raises(ErreurComparaison, match="le terme n du total T est un nombre"):
        comparer_releve(releves, calculees, correspondance)

def test_a3bis_la_sonde_des_201_cas_aucun_ne_se_rend_ecart_d_arrondi_a_tort(tmp_path):

    levees = faux = 0
    for centimes in range(50007, 50208):
        releves, calculees, correspondance = _jeu(tmp_path, 'nombre', centimes)
        try:
            res = comparer_releve(releves, calculees, correspondance)
        except ErreurComparaison:
            levees += 1
            continue
        faux += sum(1 for l in res.lignes if l.etat == 'arrondi_du_recu')
    assert (levees, faux) == (201, 0)

def test_a3bis_le_garde_ne_vise_que_les_nombres_un_total_de_montants_se_requalifie_encore(tmp_path):
    releves, calculees, correspondance = _jeu(tmp_path, 'montant', 50900)
    res = comparer_releve(releves, calculees, correspondance)
    assert {l.code_recu: l.etat for l in res.lignes} == {'T': 'arrondi_du_recu', 'a': 'concorde', 'n': 'concorde'}

REFUS_FIN = ("Contrôle impossible : la déclaration enregistrée porte sur la période du {a} au {b}, le calcul sur l'exercice du "
             "{c} au {d}. Corrigez les dates de l'exercice si elles sont fausses. "
             "La période d'une déclaration enregistrée ne se modifie pas encore dans le logiciel.")
NOTE_4 = ("Exercice retenu par le calcul : du {c} au {d}. La déclaration enregistrée indique du {a} au {b}.")

def test_une_periode_identique_est_acceptee_sans_aucune_note(lmnp):
    db, ident = lmnp
    liasse = _liasse(db, ident, DEBUT, FIN)
    assert liasse.motif == '' and liasse.cases and liasse.issue is None
    assert liasse.notes == (CL.NOTE_RUBRIQUES_2031,) and not [n for n in liasse.notes if n.startswith('Exercice retenu')]

def test_la_sonde_du_premier_exercice_est_acceptee_avec_une_note_qui_porte_les_quatre_dates(db_test):
    _semer(db_test, 'SOC-1', '2025-03-15', FIN)
    liasse = _liasse(db_test, 'SOC-1', DEBUT, FIN)
    assert liasse.motif == '' and liasse.cases and liasse.issue is None
    note = NOTE_4.format(a='01/01/2025', b='31/12/2025', c='15/03/2025', d='31/12/2025')
    assert liasse.notes == (note, CL.NOTE_RUBRIQUES_2031)
    assert 'no-print' not in note and CL.NOTE_PERIODE_LMNP.format(debut_exercice='15/03/2025', fin_exercice='31/12/2025',
                                                                 debut_releve='01/01/2025', fin_releve='31/12/2025') == note
    exact = _liasse(db_test, 'SOC-1', '2025-03-15', FIN)
    assert exact.motif == '' and exact.notes == (CL.NOTE_RUBRIQUES_2031,)

def test_une_fin_decalee_d_un_jour_avant_ou_apres_est_refusee_meme_avec_le_bon_debut(decale):
    db, ident = decale
    assert _liasse(db, ident, '2024-07-01', '2025-06-30').motif == ''
    avant = _liasse(db, ident, '2024-07-01', '2025-06-29')
    apres = _liasse(db, ident, '2024-07-01', '2025-07-01')
    assert avant.cases == {} and avant.notes == () and set(avant.inventaire) == set(FORMULAIRES)
    assert avant.motif == REFUS_FIN.format(a='01/07/2024', b='29/06/2025', c='01/07/2024', d='30/06/2025')
    assert apres.cases == {} and apres.motif == REFUS_FIN.format(a='01/07/2024', b='01/07/2025', c='01/07/2024', d='30/06/2025')
    civile = _liasse(db, ident, DEBUT, FIN)
    assert civile.cases == {} and civile.motif.startswith("Contrôle impossible")
    assert CL._fr('2025-06-30') == '30/06/2025' and CL._fr('pas une date') == 'pas une date'

def test_deux_exercices_dans_la_periode_avec_une_fin_egale_sont_refuses(db_test):
    _semer(db_test, 'SOC-2', '2025-07-01', FIN)
    semer_exercice(db_test, '2025-01-01', '2025-06-30', statut='clos', id_societe='SOC-2')
    liasse = _liasse(db_test, 'SOC-2', DEBUT, FIN)
    assert liasse.cases == {} and liasse.motif == CL.MOTIF_EXERCICES_RECOUPENT.format(debut='01/01/2025', fin='31/12/2025')
    assert "le calcul sur l'exercice du" not in liasse.motif and liasse.issue == {**CL.ISSUE_EXERCICE_LMNP, 'params': {'id_societe': 'SOC-2'}}
    assert liasse.notes == ()
    seul = _liasse(db_test, 'SOC-2', '2025-07-01', FIN)
    assert seul.motif == '' and seul.cases and seul.notes == (CL.NOTE_RUBRIQUES_2031,)
    sql(db_test, "UPDATE exercices_comptables SET archive = 1 WHERE id_exercice = 'EX-SOC-2-2025-01-01'")
    assert _liasse(db_test, 'SOC-2', DEBUT, FIN).motif == ''

def test_v1_deux_exercices_qui_recoupent_avec_une_fin_differente_gardent_l_ancien_motif_de_la_fin(db_test):
    _semer(db_test, 'SOC-2', '2025-07-01', FIN)
    semer_exercice(db_test, '2025-01-01', '2025-06-30', statut='clos', id_societe='SOC-2')
    liasse = _liasse(db_test, 'SOC-2', DEBUT, '2025-12-30')
    assert liasse.cases == {} and liasse.motif == REFUS_FIN.format(a='01/01/2025', b='30/12/2025', c='01/07/2025', d='31/12/2025')
    assert 'plusieurs exercices recoupent' not in liasse.motif
    assert liasse.motif != CL.MOTIF_EXERCICES_RECOUPENT.format(debut='01/01/2025', fin='30/12/2025')
    assert liasse.issue == {**CL.ISSUE_EXERCICE_LMNP, 'params': {'id_societe': 'SOC-2'}}

def test_le_refus_ne_porte_aucun_lien_vers_le_registre_et_l_issue_mene_aux_dates_de_l_exercice(lmnp, app_test):
    fixes = [CL.MOTIF_EXERCICE_LMNP, CL.MOTIF_EXERCICES_RECOUPENT, CL.ISSUE_EXERCICE_LMNP['libelle'], CL.NOTE_PERIODE_LMNP, CL.NOTE_RUBRIQUES_2031.replace('2031', '')]
    assert not [t for t in fixes if re.search(r'(?<![0-9])(19|20)[0-9]{2}(?![0-9])', t)]
    assert 'liasse reçue' not in ' '.join(fixes).lower()
    assert CL.ISSUE_EXERCICE_LMNP == {'libelle': "Corriger les dates de l'exercice", 'endpoint': 'comptabilite.socle_comptes_exercices'}
    db, ident = lmnp
    liasse = _liasse(db, ident, '2025-01-01', '2025-12-30')
    assert liasse.cases == {} and not re.search(r'href|http|registre|déposée?s? ?\(|<a|/comptabilite', liasse.motif)
    assert liasse.issue['endpoint'] != 'comptabilite.declarations_deposees_vue' and 'période' not in liasse.issue['libelle']
    assert 'Corrigez la période' not in liasse.motif
    assert not re.search(r'archiv|ajout', liasse.motif, re.I)
    assert liasse.motif == REFUS_FIN.format(a='01/01/2025', b='30/12/2025', c='01/01/2025', d='31/12/2025')
    assert liasse.issue == {**CL.ISSUE_EXERCICE_LMNP, 'params': {'id_societe': ident}}
    from flask import url_for
    with app_test.application.test_request_context():
        adresse = url_for(liasse.issue['endpoint'], **liasse.issue['params'])
    reponse = app_test.get(adresse)
    assert reponse.status_code == 200 and ident in adresse

def test_la_2072_reste_a_l_annee_civile_et_ne_bouge_pas():
    assert CL._annee_civile('2025-01-01', '2025-12-31') == 2025 and CL._annee_civile('2025-03-15', '2025-12-31') is None
    assert CL._annee_civile('2024-07-01', '2025-06-30') is None
    liasse = CL.liasse_calculee(None, 'SOC-M', '2072', '2025-03-15', '2025-12-31')
    assert (liasse.motif, liasse.issue, liasse.cases, liasse.notes) == (CL.MOTIF_PERIODE, CL.ISSUE_PERIODE, {}, ())
    assert CL.MOTIF_PERIODE == "La période n'est pas une année civile : la 2072 couvre l'année civile."

def _dossier_2026_seul(tmp_path):
    dest = tmp_path / 'tables'
    dest.mkdir()
    for f in DOSSIER_TABLES.glob('*_2026.csv'):
        shutil.copy(f, dest / f.name)
    return dest

def test_millesime_sans_fichier_la_liste_vient_du_millesime_complet_sans_aucune_valeur(db_test, tmp_path):
    dossier = _dossier_2026_seul(tmp_path)
    assert not list(dossier.glob('*_2027.csv'))
    _semer(db_test, 'SOC-F', '2026-01-01', '2026-12-31')
    liasse = _liasse(db_test, 'SOC-F', '2026-01-01', '2026-12-31', dossier)
    assert liasse.millesime == 2027 and liasse.motif == ''
    assert liasse.inventaire == CL.inventaire_des_cases('2031', 2027, dossier) and sum(len(v) for v in liasse.inventaire.values()) == 425
    assert liasse.cases and all(cc.valeur is None for cc in liasse.cases.values())
    assert ('2033-C', '', '490', 'N-1') in liasse.cases
    vide = tmp_path / 'vide'
    vide.mkdir()
    assert all(v == () for v in CL.inventaire_des_cases('2031', 2027, vide).values())

def test_aucun_refus_ni_exercice_ne_laisse_d_ecriture_sur_la_connexion_de_l_appelant(lmnp):
    db, ident = lmnp
    avant = _empreinte(db)
    c = _ouvrir(db)
    try:
        base = c.total_changes
        for debut, fin in ((DEBUT, FIN), ('2025-03-01', FIN)):
            CL.controler(c, ident, '2031', debut, fin)
            CL.liasse_calculee(c, ident, '2031', debut, fin)
        assert c.total_changes == base and not c.in_transaction
    finally:
        c.close()
    assert _empreinte(db) == avant

def test_une_case_cochee_contre_un_calcul_a_zero_est_a_expliquer_et_une_case_vide_ne_sort_pas_en_ecart(lmnp):
    db, ident = lmnp
    avant = _liasse(db, ident)
    assert all(avant.cases[('2031', '', c, 'N')].etat == 'a_servir' for c in CL.CASES_A_COCHER_2031)
    c = _ouvrir(db)
    try:
        CL.a31.enregistrer_complement_2033b(c, ident, f'EX-{ident}-{DEBUT}', '342', 0)
        c.commit()
    finally:
        c.close()
    liasse = _liasse(db, ident)
    for code in CL.CASES_A_COCHER_2031:
        cc = liasse.cases[('2031', '', code, 'N')]
        assert cc.genre == 'nombre' and cc.valeur == 0 and cc.etat == 'zero'
    _releve(db, ident, {'2031': {'C6-ZRR': 1, 'C6-JEI': 0}})
    res = _controler(db, ident).resultat
    par_code = {l.code_recu: l for l in res.lignes}
    assert par_code['C6-ZRR'].etat == 'a_expliquer' and par_code['C6-ZRR'].ecart_centimes == 1 and par_code['C6-ZRR'].genre == 'nombre'
    assert par_code['C6-JEI'].etat == 'concorde' and par_code['C6-JEI'].ecart_centimes == 0
    assert 'C6-FRR' not in par_code or par_code['C6-FRR'].etat != 'a_expliquer'
    assert res.decompte['a_expliquer'] == 1

def test_la_note_de_1d1_est_accordee_au_code_des_cases_a_cocher():
    assert len(CL.CASES_A_COCHER_2031) == 10 and set(CL.CASES_A_COCHER_2031) <= {c for f, c in CL.CASES_NOMBRE_LMNP}
    assert {c for f, c in CL.CASES_NOMBRE_LMNP if c.startswith('C6-')} == set(CL.CASES_A_COCHER_2031)
    assert 'C6-OPT-OUTREMER' not in CL.CASES_A_COCHER_2031

def _sans_correspondance(dossier_tables, dossier_correspondances):
    """Documentation retirée de la version publique."""
    from db.fiscal.liasse.correspondance import nom_du_fichier
    manques = []
    for nature, modele in (('2031', r'2031_(\d{4})\.csv'), ('2072', r'2072-A1_(\d{4})\.csv'), ('2065', r'2065_(\d{4})\.csv')):
        trouves = (re.fullmatch(modele, f.name) for f in dossier_tables.iterdir())
        for millesime in sorted({int(m.group(1)) for m in trouves if m}):
            if not (dossier_correspondances / nom_du_fichier(nature, 'cerfa', millesime)).is_file():
                manques.append((nature, millesime))
    return manques

def test_chaque_millesime_qui_a_des_tables_a_son_fichier_de_correspondance(tmp_path):
    from db.fiscal.liasse.correspondance import REPERTOIRE_CORRESPONDANCES
    assert _sans_correspondance(DOSSIER_TABLES, REPERTOIRE_CORRESPONDANCES) == []
    tables, corr_ = tmp_path / 'tables', tmp_path / 'corr'
    tables.mkdir()
    corr_.mkdir()
    for nom in ('2031_2027.csv', '2072-A1_2027.csv', '2065_2027.csv', '2031_2026.csv', '2065_2026.csv'):
        (tables / nom).write_text('x', encoding='utf-8')
    (corr_ / '2031_cerfa_2026.csv').write_text('x', encoding='utf-8')
    assert _sans_correspondance(tables, corr_) == [('2031', 2027), ('2072', 2027), ('2065', 2026), ('2065', 2027)]

def _cas_nombre(valeur_euros, valeur_centimes):
    from types import SimpleNamespace
    from db.fiscal.liasse.moteur import ResultatCase
    rc = ResultatCase('E-DUREE', 'N', valeur_euros, valeur_centimes, 'servi', (), '', 'certain', None, (), {})
    calcul = SimpleNamespace(resultat2033=SimpleNamespace(a={}, b={}, c={}), resultat2033de=SimpleNamespace(d={}, e={'E-DUREE': rc}),
                             resultat2031=SimpleNamespace(cases={}))
    inventaire = {'2033-E': (CL.CaseInventaire('E-DUREE', 'N', 'nombre', 'durée'),)}
    tables = {f: None for f in FORMULAIRES}
    return CL._cases_lmnp(calcul, inventaire, tables)

def test_un_nombre_a_valeur_entiere_est_porte_par_les_unites_et_un_nombre_a_centimes_est_refuse():
    cc = _cas_nombre(12, 1200)[('2033-E', '', 'E-DUREE', 'N')]
    assert cc.genre == 'nombre' and cc.valeur_euros == 12 and cc.valeur_centimes is None and cc.valeur == 12
    for centimes in (1250, 1201, 1299, -50):
        with pytest.raises(CL.ErreurLiasse, match="centimes non nuls"):
            _cas_nombre(12, centimes)

def test_r6_le_registre_ne_laisse_choisir_que_les_periodes_proposees_donc_une_seule_issue(lmnp, app_test):
    texte = (pathlib.Path(__file__).resolve().parent.parent / 'routes' / 'comptabilite.py').read_text(encoding='utf-8')
    assert "if saisie['periode'] not in propose:" in texte and "p = propose[saisie['periode']]" in texte
    assert "p['nature'], p['debut'], p['fin']" in texte
    db, ident = lmnp
    liasse = _liasse(db, ident, DEBUT, '2025-11-30')
    assert liasse.issue['endpoint'] == 'comptabilite.socle_comptes_exercices' and set(liasse.issue['params']) == {'id_societe'}
    from flask import url_for
    with app_test.application.test_request_context():
        adresse = url_for(liasse.issue['endpoint'], **liasse.issue['params'])
    assert app_test.get(adresse).status_code == 200

def test_o1_meme_debut_fin_differente_est_refuse_avec_les_quatre_dates(lmnp):
    db, ident = lmnp
    liasse = _liasse(db, ident, DEBUT, '2025-11-30')
    assert liasse.cases == {} and liasse.notes == ()
    assert liasse.motif.startswith(CL.MOTIF_EXERCICE_LMNP[:40])
    assert liasse.motif == REFUS_FIN.format(a='01/01/2025', b='30/11/2025', c='01/01/2025', d='31/12/2025')

def test_o2_un_terme_nombre_non_saisi_leve_l_erreur_de_comparaison(tmp_path):
    releves, calculees, correspondance = _jeu(tmp_path, 'nombre', 50107)
    sans_n = [r for r in releves if r.code_recu != 'n']
    assert len(sans_n) == 2
    with pytest.raises(ErreurComparaison, match="le terme n du total T est un nombre"):
        comparer_releve(sans_n, calculees, correspondance)

def test_o2_un_terme_nombre_a_servir_leve_l_erreur_de_comparaison(tmp_path):
    releves, calculees, correspondance = _jeu(tmp_path, 'nombre', 50107)
    calculees[('F', '', 'n', 'N')] = calc('n', genre='nombre', etat='a_servir')
    with pytest.raises(ErreurComparaison, match="le terme n du total T est un nombre"):
        comparer_releve(releves, calculees, correspondance)

def test_les_valeurs_de_l_option_choisie_les_douze_cases_restent_a_servir_faute_des_complements(lmnp):
    db, ident = lmnp
    sql(db, "INSERT INTO parametres (cle, valeur, id_societe) VALUES (?, 'a', ?)", (f'39c_option:EX-{ident}-{DEBUT}', ident))
    liasse = _liasse(db, ident)
    cases = [liasse.cases[('2031', '', code, 'N')] for code in d31.CASES_DEPENDANT_DE_L_OPTION]
    assert {(cc.etat, cc.valeur) for cc in cases} == {('a_servir', None)}

def test_les_libelles_de_l_inventaire_du_lmnp_sont_ceux_des_tables(lmnp):
    db, ident = lmnp
    libelles = {(f, c.case, c.colonne): c.libelle for f, cases in _liasse(db, ident).inventaire.items() for c in cases}
    assert libelles[('2033-B', '218', 'N')] == "Production vendue, services"
    assert libelles[('2033-B', '232', 'N')] == "Total des produits d'exploitation hors TVA (I)"
    assert all(libelles.values())
