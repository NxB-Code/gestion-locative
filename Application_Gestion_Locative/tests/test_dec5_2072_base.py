"""Documentation retirée de la version publique."""
import hashlib
import re
import sqlite3

import pytest

from db import balance_importee as bi
from db import releves_liasse as R
from db.fiscal import controle_liasse as CL
from db.fiscal import d2072_balance as a72
from db.fiscal.liasse.correspondance import charger_correspondance
from tests.ec1a_outils import exercice as semer_exercice
from tests.ir4_outils import adresse, bien, depense, emprunt, locataire, loyers, rattacher, societe, sql

DEBUT, FIN = '2025-01-01', '2025-12-31'

MOTIF = "La période n'est pas une année civile : la 2072 couvre l'année civile."
ISSUE = {'libelle': "Choisir une année civile", 'endpoint': 'fiscal.fiscal_synthese'}
BALANCE_C15A = [('706', '', '9600,00'), ('6226', '412,60', ''), ('616', '318,75', ''), ('615', '1204,80', ''),
                ('661', '1210,00', ''), ('512', '6453,85', '')]

def _ouvrir(db):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys = ON')
    return c

def _semer_societe(db, ident):
    societe(db, ident)
    sql(db, "UPDATE societes SET nb_parts_total = 100 WHERE id_societe = ?", (ident,))
    for rang, (id_associe, nom, parts) in enumerate((('ASSO-1', 'Associe Un', 60), ('ASSO-2', 'Associe Deux', 40)), 1):
        sql(db, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, nb_parts, statut, numero_fiscal) "
                "VALUES (?, ?, ?, ?, ?, 'Actif', ?)", (id_associe, ident, nom, float(parts), parts, f'999999999999{rang}'))
    semer_exercice(db, DEBUT, FIN, statut='ouvert', id_societe=ident)

def _importer_balance(db, ident):
    c = _ouvrir(db)
    try:
        bi.importer_saisie(c, ident, f'EX-{ident}-{DEBUT}', 'cloture', [(compte, 'x', d, k) for compte, d, k in BALANCE_C15A])
        c.commit()
    finally:
        c.close()

@pytest.fixture
def louee(db_test):
    """Documentation retirée de la version publique."""
    ident = 'SOC-L'
    _semer_societe(db_test, ident)
    bien(db_test, 'BL', ident)
    locataire(db_test, 'LOC-L', 'BL', entree='2024-01-01')
    loyers(db_test, 'LOC-L', range(1, 13), loyer=80000, annee=2025)
    depense(db_test, 'D-G', 'Frais de gestion', 41260, '2025-03-10', ident, 'BL')
    depense(db_test, 'D-A', 'Assurance PNO', 31875, '2025-04-10', ident, 'BL')
    depense(db_test, 'D-T', 'Travaux / Entretien', 120480, '2025-05-10', ident, 'BL')
    emprunt(db_test, ident, 'BL', 121000, date_echeance='2025-06-15')
    _importer_balance(db_test, ident)
    return db_test, ident

@pytest.fixture
def deux_biens(db_test):
    """Documentation retirée de la version publique."""
    ident = 'SOC-G'
    _semer_societe(db_test, ident)
    for id_bien, type_lot, usage in (('GAR', 'Parking', 'parking'), ('LOG', 'Appartement', 'habitation_nu')):
        bien(db_test, id_bien, ident, type_lot, 'Loué', usage=usage)
        adresse(db_test, id_bien, '10 rue Fictive 99100 Villefictive')
        locataire(db_test, 'L-' + id_bien, id_bien, entree='2024-01-01')
        loyers(db_test, 'L-' + id_bien, range(1, 13), loyer=80000, annee=2025)
    _importer_balance(db_test, ident)
    return db_test, ident

def _grille(db, ident, formulaire):
    corr = charger_correspondance('2072', 'cerfa', 2026, CL.inventaire_des_cases('2072', 2026))
    return {(code, colonne): genre for code, colonne, genre, _, _ in corr.codes_de_saisie(formulaire)}

def _saisir(db, ident, id_releve, formulaire, portee, valeurs, portees=None):
    c = _ouvrir(db)
    try:
        saisies = {(code, 'N'): str(v) for code, v in valeurs.items()}
        R.enregistrer_cases(c, id_releve, formulaire, portee, saisies, _grille(db, ident, formulaire), R.jeton_etat(c, id_releve),
                            (), portees)
        c.commit()
    finally:
        c.close()

def _releve_c15a(db, ident):
    c = _ouvrir(db)
    try:
        id_releve = R.creer_releve(c, ident, '2072', DEBUT, FIN, 'cerfa')
        c.commit()
    finally:
        c.close()
    _saisir(db, ident, id_releve, '2072-A1', 'BL', {'1': 9600, '5': 9600, '6': 412, '8': 318, '9': 1204, '16': 1934, '17': 1210},
            {'BL'})
    _saisir(db, ident, id_releve, '2072-SD', '', {'R1': 9600, 'R2': 1204, 'R4': 1210})
    return id_releve

def _empreinte(db):
    c = sqlite3.connect(db)
    try:
        return hashlib.sha256('\n'.join(c.iterdump()).encode('utf-8')).hexdigest()
    finally:
        c.close()

def test_c15a_par_la_base_neuf_cases_comparees_sur_dix_et_aucune_ecriture(louee):
    db, ident = louee
    _releve_c15a(db, ident)
    avant = _empreinte(db)
    c = _ouvrir(db)
    try:
        changements = c.total_changes
        controle = CL.controler(c, ident, '2072', DEBUT, FIN)

        assert c.total_changes == changements and not c.in_transaction
    finally:
        c.close()
    assert _empreinte(db) == avant
    res, liasse = controle.resultat, controle.liasse
    assert (res.saisies, res.comparees, res.decompte['non_comparable']) == (10, 9, 1)
    assert res.verdict.startswith("Contrôle partiel : 9 cases comparées sur 10 saisies ; 1 n'est pas comparable")

    assert sorted(l.etat for l in res.lignes if l.recu is not None and l.case != '16') == ['concorde'] * 7 + ['egal_incertain'] * 2
    assert liasse.motif == '' and liasse.millesime == 2026 and liasse.notes == (CL.NOTE_REVENU_NET,)
    assert liasse.portees['2072-A1'] == (('BL', 'BL'),) and sorted(liasse.portees['2072-A2']) == [('ASSO-1', 'A.U.'), ('ASSO-2', 'A.D.')]
    assert controle.releve['presentation'] == 'cerfa' and controle.correspondance.presentation == 'cerfa'

def test_c15b_le_refus_du_calcul_est_repris_tel_quel_et_rien_ne_se_compare(louee):
    db, ident = louee
    id_releve = _releve_c15a(db, ident)
    sql(db, "DELETE FROM parametres WHERE cle = 'annee_plancher_saisie' AND id_societe = ''")
    c = _ouvrir(db)
    try:
        liasse = CL.liasse_calculee(c, ident, '2072', DEBUT, FIN)
        controle = CL.controler(c, ident, '2072', DEBUT, FIN)
    finally:
        c.close()
    assert liasse.cases == {} and liasse.portees == {} and liasse.notes == ()
    assert liasse.motif.startswith('Année antérieure au plancher') and liasse.issue['endpoint'] == 'fiscal.fiscal_synthese'
    assert set(liasse.inventaire) == set(CL.FORMULAIRES_2072)
    assert {l.raison_code for l in controle.resultat.lignes if l.etat == 'non_comparable'} == {'sans_calcul'}
    assert controle.resultat.comparees == 0 and controle.releve['id'] == id_releve

def test_sans_releve_en_vigueur_le_controle_ne_rend_ni_correspondance_ni_resultat(louee):
    db, ident = louee
    c = _ouvrir(db)
    try:
        controle = CL.controler(c, ident, '2072', DEBUT, FIN)
    finally:
        c.close()
    assert (controle.releve, controle.correspondance, controle.resultat) == (None, None, None) and controle.liasse.cases

def test_une_periode_qui_n_est_pas_une_annee_civile_est_un_motif_sans_calcul(louee):
    db, ident = louee
    c = _ouvrir(db)
    try:
        liasse = CL.liasse_calculee(c, ident, '2072', '2025-04-01', '2026-03-31')
    finally:
        c.close()
    assert liasse.cases == {} and liasse.motif == MOTIF and liasse.issue == ISSUE
    assert not re.search(r'(?<![0-9])(19|20)[0-9]{2}(?![0-9])', CL.MOTIF_PERIODE.replace('2072', ''))
    with pytest.raises(CL.ErreurLiasse):
        CL.liasse_calculee(None, ident, 'CA3', DEBUT, FIN)

@pytest.mark.parametrize('debut,fin', [('2025-07-01', '2026-06-30'),
                                       ('2025-02-01', '2025-12-31'),
                                       ('2025-01-01', '2025-11-30'),
                                       ('2025-01-01', '2026-12-31')])
def test_r2_chaque_bord_d_une_periode_non_civile_est_refuse_avec_la_phrase_et_l_issue(louee, debut, fin):
    db, ident = louee
    assert CL._annee_civile(debut, fin) is None
    c = _ouvrir(db)
    try:
        liasse = CL.liasse_calculee(c, ident, '2072', debut, fin)
    finally:
        c.close()
    assert liasse.cases == {} and liasse.portees == {}
    assert liasse.motif == MOTIF and liasse.issue == ISSUE

def test_r2_une_annee_civile_complete_est_acceptee():
    assert CL._annee_civile('2025-01-01', '2025-12-31') == 2025
    assert CL._annee_civile('2024-01-01', '2024-12-31') == 2024

def test_c13_deux_biens_non_regroupes_puis_c13b_regroupes_puis_le_releve_ancien_tombe_en_immeuble_inconnu(deux_biens):
    db, ident = deux_biens
    c = _ouvrir(db)
    try:
        distincts = CL.liasse_calculee(c, ident, '2072', DEBUT, FIN)
    finally:
        c.close()

    assert distincts.portees['2072-A1'] == (('GAR', 'GAR'), ('LOG', 'LOG')) and distincts.notes == ()
    assert set(distincts.motifs_de_portee) == {('2072-A1', 'GAR'), ('2072-A1', 'LOG')}
    assert all(cc.valeur is None for k, cc in distincts.cases.items() if k[0] == '2072-A1' and k[1])

    c = _ouvrir(db)
    try:
        id_releve = R.creer_releve(c, ident, '2072', DEBUT, FIN, 'cerfa')
        c.commit()
    finally:
        c.close()
    _saisir(db, ident, id_releve, '2072-A1', 'GAR', {'1': 960, '6': 41}, {'GAR', 'LOG'})
    c = _ouvrir(db)
    try:
        avant = CL.controler(c, ident, '2072', DEBUT, FIN)
    finally:
        c.close()
    assert {(l.raison_code, l.raison.split(' : ')[0]) for l in avant.resultat.lignes if l.portee == 'GAR' and l.recu is not None} \
        == {('a_servir', 'case à servir au calcul')}

    rattacher(db, 'GAR', 'LOG')
    c = _ouvrir(db)
    try:
        apres = CL.controler(c, ident, '2072', DEBUT, FIN)
    finally:
        c.close()
    liasse = apres.liasse
    assert liasse.portees['2072-A1'] == (('LOG', 'LOG'),) and liasse.notes == (CL.NOTE_REVENU_NET,) and liasse.motifs_de_portee == {}
    assert len([k for k in liasse.cases if k[0] == '2072-A1']) == len(a72.charger_tables(None, 2026)['A1'].lignes)
    assert sum(1 for (f, _, cs, col), cc in liasse.cases.items()
               if cc.valeur is not None and apres.correspondance.code_de_la_piece(f, cs, col) is not None) == 21
    assert liasse.cases[('2072-A1', 'LOG', '7', 'N')].etat == 'a_servir' and liasse.cases[('2072-A1', 'LOG', '9bis', 'N')].etat == 'a_servir'
    lignes = [l for l in apres.resultat.lignes if l.portee == 'GAR']
    assert [(l.etat, l.raison_code, l.raison) for l in lignes] == [('non_comparable', 'portee_absente', 'immeuble inconnu du calcul')] * 2
    assert apres.resultat.verdict.startswith("Contrôle partiel : 0 case comparée sur 2 saisies ; 2 ne sont pas comparables")

    sql(db, "UPDATE biens SET id_bien_principal = NULL WHERE id_bien = 'GAR'")
    c = _ouvrir(db)
    try:
        detache = CL.controler(c, ident, '2072', DEBUT, FIN)
    finally:
        c.close()
    assert {l.raison_code for l in detache.resultat.lignes if l.portee == 'GAR' and l.recu is not None} == {'a_servir'}
