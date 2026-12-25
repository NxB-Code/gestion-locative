"""Documentation retirée de la version publique."""
import sqlite3
from pathlib import Path

import pytest

from db import releves_liasse as R
from db.releves_liasse import RefusReleve

RACINE = Path(__file__).resolve().parents[1]
F = '2072-A1'
GRILLE = {('1', 'N'): 'montant', ('2', 'N'): 'montant', ('9bis', 'N'): 'montant', ('7', 'N'): 'nombre', ('1', 'N-1'): 'montant'}

@pytest.fixture
def conn(db_test):
    c = sqlite3.connect(db_test)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys = ON')
    c.execute("INSERT INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2025', '')")
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique) VALUES ('SOC-A', 'Entité A', 'IR', 'SCI')")
    yield c
    c.close()

@pytest.fixture
def releve(conn):
    return R.creer_releve(conn, 'SOC-A', '2072', '2025-01-01', '2025-12-31', 'cerfa')

def _saisir(c, r, saisies, libres=(), portee='', formulaire=F, grille=GRILLE, portees=None, jeton=None):
    jeton = R.jeton_etat(c, r) if jeton is None else jeton
    return R.enregistrer_cases(c, r, formulaire, portee, saisies, grille, jeton, libres, portees)

def _lignes(c, r):
    return [tuple(x) for x in c.execute("SELECT code_recu, colonne, valeur, retire, remplace_id, libelle_lu, genre FROM "
                                        "releves_liasse_cases WHERE id_releve = ? ORDER BY id", (r,))]

def _valeurs(c, r):
    return {(x['code_recu'], x['colonne']): x['valeur'] for x in R.cases_en_vigueur(c, r)}

def _lu(appel, *args, **kw):
    """Documentation retirée de la version publique."""
    try:
        return appel(*args, **kw)
    except RefusReleve as exc:
        return 'REFUS ' + exc.type

def _refus(type_refus, appel, *args, **kw):
    with pytest.raises(RefusReleve) as exc:
        appel(*args, **kw)
    assert exc.value.type == type_refus, (exc.value.type, exc.value.message)
    return exc.value

@pytest.mark.parametrize('texte, attendu', [
    ('', None), ('   ', None), (None, None), (' ', None), ('0', 0), ('-0', 0), ('1234', 1234), ('1 234', 1234),
    ('1 234', 1234), ('1 234', 1234), ('-1 234', -1234), ('−1 234', -1234), ('–1234', -1234), (' 12 ', 12),
    ('007', 7), (5, 5), ('9' * 12, 10 ** 12 - 1), ('1 234', 1234), ('‒1234', -1234), ('1 234', 1234)])
def test_e1_montants_lus(texte, attendu):
    assert _lu(R.lire_euros_signes, texte) == attendu

@pytest.mark.parametrize('texte', ['abc', '12,50', '12.5', '1 234,56 €', '1e3', '+5', '--5', '5-', '1 234 €', '0x10', '١٢', '12\n3', '9' * 13,
                                   '- ', '€', '1.000', '1,000'])
def test_e1b_montants_illisibles_refuses_jamais_zero(texte):
    refus = _refus('montant', R.lire_euros_signes, texte)
    assert refus.message == 'Montant illisible : la liasse est en euros entiers, sans centimes.' and refus.statut == 422

@pytest.mark.parametrize('texte, attendu', [('1', '1'), ('  9bis ', '9bis'), ('9   BIS', '9 BIS'), ('2072-A1', '2072-A1'), ('a/b.c', 'a/b.c'),
                                            ('x' * 30, 'x' * 30), ('9 ter', '9 ter')])
def test_e2_codes_normalises(texte, attendu):
    assert _lu(R.normaliser_code, texte) == attendu

@pytest.mark.parametrize('texte', ['', '   ', None, 'x' * 31, 'é', '9_bis', '9;', 'a\x00b', '12,5', '€', 'ø', '∅', 'Ö', 'Ω', 'Ø̸'])
def test_e2b_codes_refuses(texte):
    assert _refus('code', R.normaliser_code, texte).message.startswith('Code de case illisible')

def test_e2c_le_o_barre_des_cases_officielles_est_admis_nommement():
    """Documentation retirée de la version publique."""
    assert _lu(R.normaliser_code, 'ØU') == 'ØU' and _lu(R.normaliser_code, '  AØ  1 ') == 'AØ 1'

def test_e2d_chaque_code_de_chaque_table_passe_sans_modification():
    """Documentation retirée de la version publique."""
    import csv
    import io
    fichiers = sorted((RACINE / 'db' / 'fiscal' / 'liasse' / 'tables').glob('*.csv'))
    assert len(fichiers) >= 20
    vus, avec_o_barre = 0, 0
    for fichier in fichiers:
        texte = fichier.read_text(encoding='utf-8')
        for ligne in csv.DictReader(io.StringIO(texte), delimiter=';'):
            code = ligne['case']
            assert _lu(R.normaliser_code, code) == code, (fichier.name, code)
            vus += 1
            avec_o_barre += 'Ø' in code
    assert vus > 1000 and avec_o_barre >= 30

def test_e2e_types_de_refus_un_par_cause(conn, releve):
    """Documentation retirée de la version publique."""
    assert 'Code de case illisible' not in _refus('libelle', _saisir, conn, releve, {}, libres=[('X', 'l' * 81, 'N', '1')]).message
    assert 'Code de case illisible' not in _refus('case_double', _saisir, conn, releve, {('1', 'N'): '1', ('1 ', 'N'): '2'}).message
    assert 'saisi deux fois' in _refus('case_double', _saisir, conn, releve, {}, libres=[('X', '', 'N', '1'), (' X', '', 'N', '2')]).message
    assert _compte_lignes(conn) == 0

def test_c9_correction_retrait_et_nouvelle_saisie(conn, releve):
    g = {('X', 'N'): 'montant'}
    a = _saisir(conn, releve, {('X', 'N'): '1500'}, grille=g)
    assert (a.crees, a.corrigees, a.retirees, a.inchangees) == (1, 0, 0, 0)
    id_a = conn.execute("SELECT id FROM releves_liasse_cases").fetchone()[0]
    b = _saisir(conn, releve, {('X', 'N'): '1550'}, grille=g)
    assert (b.crees, b.corrigees) == (0, 1) and _valeurs(conn, releve) == {('X', 'N'): 1550}
    historique = R.historique_case(conn, releve, F, '', 'X', 'N')
    assert [(h['valeur'], h['retire'], h['remplace_id']) for h in historique] == [(1500, 0, None), (1550, 0, id_a)]
    for requete in ("UPDATE releves_liasse_cases SET valeur = 1 WHERE id = ?", "DELETE FROM releves_liasse_cases WHERE id = ?"):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(requete, (id_a,))
    c = _saisir(conn, releve, {('X', 'N'): ''}, grille=g)
    assert (c.retirees, c.crees, c.corrigees) == (1, 0, 0) and _valeurs(conn, releve) == {}
    ligne_c = R.historique_case(conn, releve, F, '', 'X', 'N')[-1]
    assert (ligne_c['retire'], ligne_c['valeur'], ligne_c['remplace_id']) == (1, None, historique[-1]['id'])
    d = _saisir(conn, releve, {('X', 'N'): '1600'}, grille=g)
    assert (d.crees, d.corrigees) == (1, 0)
    ligne_d = R.historique_case(conn, releve, F, '', 'X', 'N')[-1]
    assert (ligne_d['valeur'], ligne_d['remplace_id']) == (1600, ligne_c['id']) and len(R.historique_case(conn, releve, F, '', 'X', 'N')) == 4
    assert _valeurs(conn, releve) == {('X', 'N'): 1600}
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO releves_liasse_cases (id_releve, formulaire, portee, code_recu, colonne, valeur, remplace_id) "
                     "VALUES (?, ?, '', 'X', 'N', 9, ?)", (releve, F, id_a))

def test_r1_regle_par_case_chaque_ligne(conn, releve):
    g = {('1', 'N'): 'montant'}
    assert _saisir(conn, releve, {('1', 'N'): ''}, grille=g).inchangees == 1 and _lignes(conn, releve) == []
    assert _saisir(conn, releve, {('1', 'N'): '100'}, grille=g).crees == 1
    assert len(_lignes(conn, releve)) == 1
    bilan = _saisir(conn, releve, {('1', 'N'): '100'}, grille=g)
    assert (bilan.inchangees, bilan.crees, bilan.corrigees) == (1, 0, 0) and len(_lignes(conn, releve)) == 1
    assert _saisir(conn, releve, {('1', 'N'): '101'}, grille=g).corrigees == 1
    assert _saisir(conn, releve, {('1', 'N'): '-101'}, grille=g).corrigees == 1
    assert _saisir(conn, releve, {('1', 'N'): ''}, grille=g).retirees == 1
    assert _saisir(conn, releve, {('1', 'N'): ''}, grille=g).inchangees == 1
    assert _saisir(conn, releve, {('1', 'N'): '0'}, grille=g).crees == 1
    assert _valeurs(conn, releve) == {('1', 'N'): 0}
    assert [(l[2], l[3]) for l in _lignes(conn, releve)] == [(100, 0), (101, 0), (-101, 0), (None, 1), (0, 0)]

def test_r2_tout_ou_rien_sur_un_champ_illisible(conn, releve):
    _saisir(conn, releve, {('1', 'N'): '10'})
    avant = (_lignes(conn, releve), conn.execute("SELECT COUNT(*) FROM journal_audit").fetchone()[0])
    for mauvais in ('12,50', 'abc', '1e3'):
        refus = _refus('montant', _saisir, conn, releve, {('1', 'N'): '11', ('2', 'N'): '20', ('9bis', 'N'): mauvais})
        assert refus.statut == 422
        assert (_lignes(conn, releve), conn.execute("SELECT COUNT(*) FROM journal_audit").fetchone()[0]) == avant
    assert _valeurs(conn, releve) == {('1', 'N'): 10}

def test_r3_jeton_perime_sans_ecriture(conn, releve):
    j0 = R.jeton_etat(conn, releve)
    assert j0 == 0
    bilan = _saisir(conn, releve, {('1', 'N'): '10'})
    assert bilan.jeton == R.jeton_etat(conn, releve) > j0
    refus = _refus('perime', R.enregistrer_cases, conn, releve, F, '', {('1', 'N'): '99'}, GRILLE, j0)
    assert refus.message == "La saisie a changé depuis l'affichage de cette page : rechargez-la."
    for faux in (None, '0', -1, bilan.jeton + 1):
        _refus('perime', R.enregistrer_cases, conn, releve, F, '', {('1', 'N'): '99'}, GRILLE, faux)
    assert _valeurs(conn, releve) == {('1', 'N'): 10}
    assert _saisir(conn, releve, {('1', 'N'): '99'}, jeton=bilan.jeton).corrigees == 1
    assert R.jeton_etat(conn, releve) > bilan.jeton

def test_r4_un_releve_a_son_propre_jeton(conn, releve):
    autre = R.creer_releve(conn, 'SOC-A', '2072', '2025-01-01', '2025-12-31', 'cabinet', '', 'rectificative')
    _saisir(conn, releve, {('1', 'N'): '10'})
    assert R.jeton_etat(conn, autre) == 0 and R.jeton_etat(conn, releve) > 0
    _saisir(conn, autre, {('1', 'N'): '20'})
    assert _valeurs(conn, releve) == {('1', 'N'): 10} and _valeurs(conn, autre) == {('1', 'N'): 20}

def test_r4b_le_jeton_est_le_plus_grand_identifiant_du_releve_pas_un_compte(conn, releve):
    """Documentation retirée de la version publique."""
    autre = R.creer_releve(conn, 'SOC-A', '2072', '2025-01-01', '2025-12-31', 'cabinet', '', 'rectificative')
    _saisir(conn, releve, {('1', 'N'): '10'})
    _saisir(conn, releve, {('2', 'N'): '20'})
    _saisir(conn, autre, {('1', 'N'): '30'})
    _saisir(conn, releve, {('9bis', 'N'): '40'})
    _saisir(conn, autre, {('2', 'N'): '50'})
    assert (R.jeton_etat(conn, releve), R.jeton_etat(conn, autre)) == (4, 5)
    assert conn.execute("SELECT COUNT(*) FROM releves_liasse_cases WHERE id_releve = ?", (releve,)).fetchone()[0] == 3

def test_r5_colonnes_genres_portees_et_formulaires_independants(conn, releve):
    _saisir(conn, releve, {('1', 'N'): '10', ('1', 'N-1'): '7', ('7', 'N'): '3'})
    _saisir(conn, releve, {('1', 'N'): '50'}, portee='IMM-A', portees={'IMM-A', 'IMM-B'})
    _saisir(conn, releve, {('1', 'N'): '60'}, portee='IMM-B', portees={'IMM-A', 'IMM-B'})
    _saisir(conn, releve, {('1', 'N'): '70'}, formulaire='2072-SD')
    trouvees = {(x['formulaire'], x['portee'], x['code_recu'], x['colonne']): (x['valeur'], x['genre']) for x in R.cases_en_vigueur(conn, releve)}
    assert trouvees == {(F, '', '1', 'N'): (10, 'montant'), (F, '', '1', 'N-1'): (7, 'montant'), (F, '', '7', 'N'): (3, 'nombre'),
                        (F, 'IMM-A', '1', 'N'): (50, 'montant'), (F, 'IMM-B', '1', 'N'): (60, 'montant'),
                        ('2072-SD', '', '1', 'N'): (70, 'montant')}
    _saisir(conn, releve, {('1', 'N'): '11'})
    assert _valeurs(conn, releve)[('1', 'N-1')] == 7 and len(R.cases_en_vigueur(conn, releve)) == 6

def test_r6_portees(conn, releve):
    _refus('portee', _saisir, conn, releve, {('1', 'N'): '5'}, portee='IMM-A')
    _refus('portee', _saisir, conn, releve, {('1', 'N'): '5'}, portee='IMM-C', portees={'IMM-A'})
    _refus('portee', _saisir, conn, releve, {('1', 'N'): '5'}, portee='', portees={'IMM-A'})
    _refus('portee', _saisir, conn, releve, {('1', 'N'): '5'}, portee='p' * 61, portees={'p' * 61})
    assert _saisir(conn, releve, {('1', 'N'): '5'}, portee='p' * 60, portees={'p' * 60}).crees == 1
    assert [x.statut for x in (_refus('portee', _saisir, conn, releve, {('1', 'N'): '5'}, portee='IMM-C', portees={'IMM-A'}),)] == [400]
    assert _compte_lignes(conn) == 1

def _compte_lignes(c):
    return c.execute("SELECT COUNT(*) FROM releves_liasse_cases").fetchone()[0]

def test_r7_releve_annule_ou_inconnu(conn, releve):
    _saisir(conn, releve, {('1', 'N'): '5'})
    annulation = R.annuler_releve(conn, releve, 'erreur')
    for cible in (releve, annulation):
        assert _refus('annule', R.enregistrer_cases, conn, cible, F, '', {('1', 'N'): '6'}, GRILLE, 0).params == {'id_releve': cible}
    for cible in (99999, 0, None, '1', True):
        assert _refus('perime', R.enregistrer_cases, conn, cible, F, '', {('1', 'N'): '6'}, GRILLE, 0).statut == 400
    assert _compte_lignes(conn) == 1

def test_r8_formulaire_et_colonne_fabriques(conn, releve):
    for formulaire in ('', ' x', 'f' * 21, None):
        _refus('code', _saisir, conn, releve, {('1', 'N'): '5'}, formulaire=formulaire)
    _refus('code', _saisir, conn, releve, {('1', 'N-2'): '5'})
    _refus('code', _saisir, conn, releve, {('1', 'N'): '5'}, grille={('1', 'N'): 'texte'})
    refus = _refus('case_double', _saisir, conn, releve, {('1', 'N'): '5', ('1  ', 'N'): '6'})
    assert 'saisi deux fois' in refus.message
    assert _compte_lignes(conn) == 0

def test_c19_ligne_libre(conn, releve):
    bilan = _saisir(conn, releve, {}, libres=[('9 TER', 'Dont travaux d\'urgence', 'N', '300')])
    assert bilan.crees == 1
    ligne = [dict(x) for x in conn.execute("SELECT * FROM releves_liasse_cases")][0]
    assert (ligne['code_recu'], ligne['libelle_lu'], ligne['valeur'], ligne['genre'], ligne['colonne'], ligne['portee']) == \
        ('9 TER', "Dont travaux d'urgence", 300, 'montant', 'N', '')

    refus = _refus('code_de_la_grille', _saisir, conn, releve, {}, libres=[('9 BIS', 'x', 'N', '5')])
    assert refus.params == {'code': '9 BIS'} and '9 BIS' in refus.message
    _refus('code_de_la_grille', _saisir, conn, releve, {}, libres=[('1', '', 'N', '5')])
    _refus('code_de_la_grille', _saisir, conn, releve, {}, libres=[(' 9BIS', '', 'N', '5')])
    _refus('code_de_la_grille', _saisir, conn, releve, {}, libres=[('1', '', 'N-1', '5')])

    for ligne_incomplete in (('9 QUATER', 'x', 'N', ''), ('', 'x', 'N', '5'), ('', '', 'N', '5'), ('  ', '', 'N', '0'), ('8', '', 'N', None)):
        _refus('ligne_libre_incomplete', _saisir, conn, releve, {}, libres=[ligne_incomplete])
    assert _compte_lignes(conn) == 1

def test_c19a_la_grille_se_juge_sur_le_couple_code_et_colonne(conn, releve):
    """Documentation retirée de la version publique."""
    assert getattr(_lu(_saisir, conn, releve, {}, libres=[(' 9BIS', 'imprimé en N-1', 'N-1', '5')]), 'crees', None) == 1
    assert getattr(_lu(_saisir, conn, releve, {('9BIS', 'N-1'): '6'}), 'corrigees', None) == 1
    assert _valeurs(conn, releve) == {('9BIS', 'N-1'): 6}
    _refus('code_de_la_grille', _saisir, conn, releve, {}, libres=[('9 bis', '', 'N', '7')])
    for colonne in ('N', 'N-1'):
        _refus('code_de_la_grille', _saisir, conn, releve, {}, libres=[(' 1 ', '', colonne, '7')])

def test_c19b_ligne_libre_ignoree_corrigee_et_retiree(conn, releve):
    assert _saisir(conn, releve, {}, libres=[('', '', 'N', ''), ('  ', ' ', 'N', None)]).crees == 0 and _compte_lignes(conn) == 0
    _saisir(conn, releve, {}, libres=[('X1', 'libellé un', 'N', '10')])
    bilan = _saisir(conn, releve, {}, libres=[('X1', 'libellé un', 'N', '10')])
    assert (bilan.inchangees, _compte_lignes(conn)) == (1, 1)
    assert _saisir(conn, releve, {}, libres=[('X1', 'libellé deux', 'N', '10')]).corrigees == 1
    assert R.cases_en_vigueur(conn, releve)[0]['libelle_lu'] == 'libellé deux'
    assert _saisir(conn, releve, {}, libres=[('x1', 'casse', 'N', '10')]).crees == 1

    assert _saisir(conn, releve, {('X1', 'N'): '10'}).inchangees == 1
    assert _saisir(conn, releve, {('X1', 'N'): '12'}).corrigees == 1
    assert [x['libelle_lu'] for x in R.cases_en_vigueur(conn, releve) if x['code_recu'] == 'X1'] == ['libellé deux']
    assert _saisir(conn, releve, {('X1', 'N'): ''}).retirees == 1
    assert 'X1' not in {x['code_recu'] for x in R.cases_en_vigueur(conn, releve)}
    assert 'Libellé lu' in _refus('libelle', _saisir, conn, releve, {}, libres=[('X2', 'l' * 81, 'N', '1')]).message
    _refus('libelle', _saisir, conn, releve, {}, libres=[('X2', 'a\x00b', 'N', '1')])
    _refus('case_double', _saisir, conn, releve, {}, libres=[('X2', '', 'N', '1'), ('X2', '', 'N', '2')])
    _refus('montant', _saisir, conn, releve, {}, libres=[('X2', '', 'N', '1,5')])
    _refus('code', _saisir, conn, releve, {}, libres=[('X2', '', 'N-2', '1')])

def test_c19c_code_de_la_grille_rejoue_sous_une_autre_orthographe(conn, releve):
    _refus('code_de_la_grille', _saisir, conn, releve, {('9BIS', 'N'): '5'})
    _refus('code_de_la_grille', _saisir, conn, releve, {('9 bis', 'N'): '5'})
    assert _saisir(conn, releve, {('9bis', 'N'): '5'}).crees == 1
    assert _compte_lignes(conn) == 1

def test_c19d_code_et_valeur_normalises_a_l_ecriture(conn, releve):
    _saisir(conn, releve, {('  1 ', 'N'): ' 1 234 '}, grille={('1', 'N'): 'montant'})
    assert _valeurs(conn, releve) == {('1', 'N'): 1234}

def test_l1_lectures_ordonnees_et_isolees(conn, releve):
    _saisir(conn, releve, {('2', 'N'): '20', ('1', 'N-1'): '11', ('1', 'N'): '10'})
    _saisir(conn, releve, {('2', 'N'): '21'}, formulaire='2072-A0')
    assert [(x['formulaire'], x['code_recu'], x['colonne']) for x in R.cases_en_vigueur(conn, releve)] == \
        [('2072-A0', '2', 'N'), (F, '1', 'N'), (F, '1', 'N-1'), (F, '2', 'N')]
    assert R.cases_en_vigueur(conn, 99999) == [] and R.historique_case(conn, releve, F, '', 'inconnue', 'N') == []
    assert R.jeton_etat(conn, 99999) == 0
    maxi = conn.execute("SELECT MAX(id) FROM releves_liasse_cases").fetchone()[0]
    assert R.jeton_etat(conn, releve) == maxi

def test_j1_journal_une_ligne_par_saisie_qui_ecrit(conn, releve):
    def lignes():
        return [tuple(x) for x in conn.execute("SELECT type_action, entite_id, id_societe FROM journal_audit WHERE entite_type = "
                                               "'releves_liasse' AND type_action = 'releve_liasse_cases_saisies'")]
    assert lignes() == []
    _saisir(conn, releve, {('1', 'N'): '5', ('2', 'N'): '6'})
    assert lignes() == [('releve_liasse_cases_saisies', str(releve), 'SOC-A')]
    _saisir(conn, releve, {('1', 'N'): '5'})
    assert len(lignes()) == 1
    _saisir(conn, releve, {('1', 'N'): '7', ('2', 'N'): ''})
    assert len(lignes()) == 2

def test_k1_course_entre_deux_onglets(conn, releve, monkeypatch):
    """Documentation retirée de la version publique."""
    _saisir(conn, releve, {('1', 'N'): '5'})
    vraie = R._ligne

    def peremptoire(c, requete, params=()):
        return None if requete.startswith('SELECT * FROM releves_liasse_cases') else vraie(c, requete, params)

    monkeypatch.setattr(R, '_ligne', peremptoire)
    avant = _lignes(conn, releve)
    refus = _refus('course', R.enregistrer_cases, conn, releve, F, '', {('2', 'N'): '9', ('1', 'N'): '6'}, GRILLE,
                   R.jeton_etat(conn, releve))
    assert 'rechargez-la' in refus.message
    assert _lignes(conn, releve) == avant

def test_k2_course_sur_une_correction(conn, releve, monkeypatch):
    """Documentation retirée de la version publique."""
    _saisir(conn, releve, {('1', 'N'): '5'})
    perimee = [dict(x) for x in conn.execute("SELECT * FROM releves_liasse_cases ORDER BY id DESC LIMIT 1")][0]
    _saisir(conn, releve, {('1', 'N'): '6'})
    vraie = R._ligne
    monkeypatch.setattr(R, '_ligne', lambda c, requete, params=(): perimee if requete.startswith('SELECT * FROM releves_liasse_cases')
                        else vraie(c, requete, params))
    avant = _lignes(conn, releve)
    _refus('course', R.enregistrer_cases, conn, releve, F, '', {('1', 'N'): '7'}, GRILLE, R.jeton_etat(conn, releve))
    assert _lignes(conn, releve) == avant and _valeurs(conn, releve) == {('1', 'N'): 6}

def test_s1_le_module_n_ecrit_que_ses_tables_et_le_journal(conn, releve):
    """Documentation retirée de la version publique."""
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
                                          "AND name NOT LIKE 'releves_liasse%' AND name NOT IN ('journal_audit', 'schema_migrations')")]
    avant = {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
    _saisir(conn, releve, {('1', 'N'): '5'}, libres=[('Z', 'libre', 'N', '3')])
    R.annuler_releve(conn, releve, 'essai')
    assert {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables} == avant
