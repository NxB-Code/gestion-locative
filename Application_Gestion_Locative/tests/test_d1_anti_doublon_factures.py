# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re
import sqlite3

import pytest

from db.doublons_depenses import (
    controler_depense, doublons_de_document, normaliser_fournisseur, normaliser_numero, paires_doublons_possibles)
from tests.aides_neutres_224c import _formulaire
from tests.test_moteur_ir_unique import _bien, _societe, _sql

SA, SB = 'SOC-D1A', 'SOC-D1B'
BA, BB = 'BIEN-D1A', 'BIEN-D1B'
FOURN = 'Plomberie Durand'
REQUIS = ('Travaux / Entretien', 'Honoraires (comptable / avocat)', 'Frais de gestion')

@pytest.fixture
def sem(db_test):
    for soc, bien in ((SA, BA), (SB, BB)):
        _societe(db_test, soc)
        _bien(db_test, bien, soc)
    return db_test

def dep(db, id_dep, fournisseur=FOURN, reference='FA-0012', montant=35000, date='2026-06-10', soc=SA, bien=BA,
        categorie='Travaux / Entretien', archive=0, notes=''):
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
             "fournisseur, reference, archive, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
         (id_dep, date, categorie, 'LIB-' + id_dep, montant, soc, bien, fournisseur, reference, archive, notes))

def form(**sur):
    d = dict(date_depense='2026-06-10', montant='350.00', categorie='Travaux / Entretien', libelle='Fuite cuisine',
             id_societe=SA, id_bien=BA, fournisseur=FOURN, reference='FA-0012', recuperable='0')
    d.update(sur)
    return {k: v for k, v in d.items() if v is not None}

def nb(db, table='depenses', where='1=1'):
    return _sql(db, f"SELECT COUNT(*) FROM {table} WHERE {where}")[0][0]

def bloc(page):
    """Documentation retirée de la version publique."""
    m = re.search(r'<section[^>]*data-testid="depense-doublons"[^>]*>(.*?)</section>', page, re.S)
    return m.group(1) if m else None

def _testid(page, nom):
    return re.search(r'data-testid="' + nom + r'"', page) is not None

@pytest.mark.parametrize('a, b', [
    ('FA-0012', 'fa 12'), ('FA-0012', 'FA12'), ('FA/0012', 'fa.12'), ('N° 0012', '12'), ('Facture n°12', '12'),
    ('FACT-2025-001', '2025 1'), ('É-0007', 'e 7'), ('2024-0012', '2024/12'), ('  FA - 12  ', 'fa12'), ('000', '0'),
], ids=['zeros_espace', 'sans_separateur', 'point_slash', 'mot_n', 'mot_facture', 'mot_fact', 'accent', 'annee_zeros',
        'espaces', 'zeros_seuls'])
def test_numeros_equivalents(a, b):
    assert normaliser_numero(a) == normaliser_numero(b) != ''

@pytest.mark.parametrize('a, b', [
    ('FA-12', 'FA-21'), ('FA-10-12', 'FA-1012'), ('FA-12', '12'), ('A1', 'A10'), ('FA-120', 'FA-12'), ('1', '10'),
    ('2024-12', '202412'), ('12A', 'A12'),
], ids=['chiffres', 'frontieres', 'prefixe_fa', 'a1_a10', 'dizaine', 'un_dix', 'annee_collee', 'ordre'])
def test_numeros_distincts(a, b):
    assert normaliser_numero(a) != normaliser_numero(b)

def test_numero_vide_ou_ponctuation_n_est_pas_un_numero():
    assert normaliser_numero('') == normaliser_numero(None) == normaliser_numero(' -/. ') == ''
    assert normaliser_numero('N°') == ''

@pytest.mark.parametrize('a, b', [
    ('W.X.Y.Z.', 'WXYZ'), ('Leroy-Merlin', 'leroy merlin'), ('Générale  des Eaux', 'GENERALE DES EAUX'),
    ('Plomberie Durand', 'plomberie  DURAND '),
], ids=['points', 'tiret', 'accents_casse', 'espaces'])
def test_fournisseurs_equivalents(a, b):
    assert normaliser_fournisseur(a) == normaliser_fournisseur(b) != ''

@pytest.mark.parametrize('a, b', [
    ('Dupont', 'Durand'), ('Dupont SARL', 'Dupont'), ('Martin Plomberie', 'Plomberie Martin'), ('AB', 'AC'),
    ('SCI 1', 'SCI 2'), ('Agence 12', 'Agence 13'),
], ids=['noms', 'forme_juridique', 'ordre', 'lettre', 'sci_1_2', 'agence_12_13'])
def test_fournisseurs_distincts(a, b):
    assert normaliser_fournisseur(a) != normaliser_fournisseur(b)

def test_creation_refusee_meme_fournisseur_meme_numero_autre_entite(app_test, sem):
    dep(sem, 'DEP-X', soc=SB, bien=BB)
    avant = nb(sem)
    r = app_test.post('/depenses/ajouter', data=form(fournisseur='plomberie  DURAND', reference='fa 0012'))
    assert r.status_code == 200 and nb(sem) == avant
    b = bloc(r.get_data(as_text=True))
    assert b is not None and 'href="/depenses/DEP-X/modifier"' in b and 'data-testid="depense-doublon-numero"' in b
    page = r.get_data(as_text=True)
    assert 'value="fa 0012"' in page and 'value="350.00"' in page
    assert 'Cette facture est déjà enregistrée' in page and 'Rien n&#39;a été enregistré' in page

    t = app_test.post('/depenses/ajouter', data=form(reference='FA-0013'))
    assert t.status_code == 302 and nb(sem) == avant + 1

def test_creation_autorisee_si_archivee_ou_autre_fournisseur_ou_autre_numero(app_test, sem):
    dep(sem, 'DEP-ARCH', archive=1)
    dep(sem, 'DEP-AUTRE', fournisseur='Électricité Martin', reference='FA-0020')
    dep(sem, 'DEP-FRONT', fournisseur='Plomberie Durand', reference='FA-1012')
    dep(sem, 'DEP-A1', fournisseur='Plomberie Durand', reference='A1')
    n = nb(sem)
    assert app_test.post('/depenses/ajouter', data=form()).status_code == 302
    assert app_test.post('/depenses/ajouter', data=form(fournisseur='Électricité Martin', reference='FA-0012',
                                                       date_depense='2026-07-01')).status_code == 302
    assert app_test.post('/depenses/ajouter', data=form(reference='FA-10-12', date_depense='2026-07-02')).status_code == 302
    assert app_test.post('/depenses/ajouter', data=form(reference='A10', date_depense='2026-07-03')).status_code == 302
    assert nb(sem) == n + 4

def test_creation_sans_fournisseur_n_est_jamais_un_doublon(app_test, sem):
    dep(sem, 'DEP-X')
    r = app_test.post('/depenses/ajouter', data=form(fournisseur='', date_depense='2026-07-01'))
    assert r.status_code == 302 and nb(sem) == 2

def test_refus_creation_les_parts_d_une_facture_repartie_comptent_comme_existantes(app_test, sem):
    p = app_test.post('/factures-reparties/nouvelle', data=_facture(reference='FR-77'))
    assert p.status_code == 302
    avant = nb(sem)
    r = app_test.post('/depenses/ajouter', data=form(reference='fr 77', fournisseur='ENTREPRISE TEST', date_depense='2026-08-20'))
    assert r.status_code == 200 and nb(sem) == avant
    assert '/factures-reparties/' in bloc(r.get_data(as_text=True))

def test_modification_ne_refuse_pas_une_paire_deja_en_base_tant_que_la_cle_ne_change_pas(app_test, sem):
    dep(sem, 'DEP-A', reference='FA-0012')
    dep(sem, 'DEP-B', reference='fa 12', soc=SB, bien=BB, date='2026-09-01')
    donnees = _formulaire(app_test, '/depenses/DEP-A/modifier', '/depenses/DEP-A/modifier', notes='corrigé')
    r = app_test.post('/depenses/DEP-A/modifier', data=donnees)
    assert r.status_code == 302 and _sql(sem, "SELECT notes FROM depenses WHERE id_depense='DEP-A'")[0][0] == 'corrigé'

def test_modification_refusee_si_le_nouveau_numero_est_celui_d_une_autre(app_test, sem):
    dep(sem, 'DEP-A', reference='FA-0001')
    dep(sem, 'DEP-B', reference='FA-0012', soc=SB, bien=BB)
    donnees = _formulaire(app_test, '/depenses/DEP-A/modifier', '/depenses/DEP-A/modifier',
                          reference='FA12', notes='ne doit pas être écrit')
    r = app_test.post('/depenses/DEP-A/modifier', data=donnees)
    assert r.status_code == 200 and 'href="/depenses/DEP-B/modifier"' in bloc(r.get_data(as_text=True))
    assert _sql(sem, "SELECT reference, notes FROM depenses WHERE id_depense='DEP-A'") == [('FA-0001', '')]

    donnees['reference'] = 'FA-0002'
    assert app_test.post('/depenses/DEP-A/modifier', data=donnees).status_code == 302
    assert _sql(sem, "SELECT reference FROM depenses WHERE id_depense='DEP-A'") == [('FA-0002',)]

def test_modification_ne_se_compte_pas_elle_meme(app_test, sem):
    dep(sem, 'DEP-A', reference='FA-0012')
    donnees = _formulaire(app_test, '/depenses/DEP-A/modifier', '/depenses/DEP-A/modifier', reference='fa 12',
                          fournisseur='PLOMBERIE DURAND')
    assert app_test.post('/depenses/DEP-A/modifier', data=donnees).status_code == 302

def test_modification_d_une_part_de_facture_repartie_ne_la_compare_pas_a_ses_soeurs(app_test, sem):
    app_test.post('/factures-reparties/nouvelle', data=_facture(reference='FR-88'))
    ids = [r[0] for r in _sql(sem, "SELECT id_depense FROM depenses WHERE id_facture_repartie IS NOT NULL ORDER BY id_depense")]
    assert len(ids) == 2

    for id_dep in ids:
        donnees = _formulaire(app_test, f'/depenses/{id_dep}/modifier', f'/depenses/{id_dep}/modifier', reference='FR-90')
        assert app_test.post(f'/depenses/{id_dep}/modifier', data=donnees).status_code == 302, id_dep
    assert _sql(sem, "SELECT COUNT(*) FROM depenses WHERE reference = 'FR-90'") == [(2,)]

    dep(sem, 'DEP-ORD', fournisseur='Entreprise Test', reference='ZZ-1')
    donnees = _formulaire(app_test, '/depenses/DEP-ORD/modifier', '/depenses/DEP-ORD/modifier', reference='FR-90')
    assert app_test.post('/depenses/DEP-ORD/modifier', data=donnees).status_code == 200

@pytest.mark.parametrize('date_nouvelle, alerte', [
    ('2026-06-10', True), ('2026-06-14', True), ('2026-06-15', True), ('2026-06-16', False),
    ('2026-06-05', True), ('2026-06-04', False),
], ids=['meme_jour', 'plus4', 'plus5_pile', 'plus6', 'moins5_pile', 'moins6'])
def test_alerte_de_proximite_borne_a_cinq_jours(app_test, sem, date_nouvelle, alerte):
    dep(sem, 'DEP-X', reference='')
    avant = nb(sem)
    r = app_test.post('/depenses/ajouter', data=form(reference='', categorie='Assurance', date_depense=date_nouvelle))
    if alerte:
        assert r.status_code == 200 and nb(sem) == avant
        b = bloc(r.get_data(as_text=True))
        assert 'data-testid="depense-doublon-probable"' in b and 'name="autre_facture_ok"' in b
        assert 'href="/depenses/DEP-X/modifier"' in b
    else:
        assert r.status_code == 302 and nb(sem) == avant + 1

def test_alerte_levee_par_la_case_et_jamais_pre_cochee(app_test, sem):
    dep(sem, 'DEP-X', reference='')
    avant = nb(sem)
    r = app_test.post('/depenses/ajouter', data=form(reference='', categorie='Assurance'))
    b = bloc(r.get_data(as_text=True))
    assert re.search(r'name="autre_facture_ok"[^>]*>', b) and 'checked' not in re.search(r'<input[^>]*autre_facture_ok[^>]*>', b).group(0)
    assert nb(sem) == avant
    ok = app_test.post('/depenses/ajouter', data=form(reference='', categorie='Assurance', autre_facture_ok='1'))
    assert ok.status_code == 302 and nb(sem) == avant + 1

def test_case_cochee_sans_attribut_value_est_comprise(app_test, sem):
    """Documentation retirée de la version publique."""
    dep(sem, 'DEP-X', reference='')
    ok = app_test.post('/depenses/ajouter', data=form(reference='', autre_facture_ok='on', sans_numero='on'))
    assert ok.status_code == 302 and nb(sem) == 2

def test_alerte_montant_ou_fournisseur_different_ne_declenche_rien(app_test, sem):
    dep(sem, 'DEP-X', reference='')
    n = nb(sem)
    assert app_test.post('/depenses/ajouter', data=form(reference='', categorie='Assurance', montant='350.01')).status_code == 302
    assert app_test.post('/depenses/ajouter', data=form(reference='', categorie='Assurance', fournisseur='Autre',
                                                       libelle='x')).status_code == 302
    assert nb(sem) == n + 2

def test_alerte_seulement_quand_une_des_deux_est_sans_numero(app_test, sem):
    """Documentation retirée de la version publique."""
    dep(sem, 'DEP-X', reference='FA-0001')
    r = app_test.post('/depenses/ajouter', data=form(reference='FA-0099'))
    assert r.status_code == 302 and nb(sem) == 2

def test_alerte_d_une_existante_avec_numero_si_la_nouvelle_n_en_a_pas(app_test, sem):
    dep(sem, 'DEP-X', reference='FA-0012')
    r = app_test.post('/depenses/ajouter', data=form(reference='', categorie='Assurance'))
    assert r.status_code == 200 and 'depense-doublon-probable' in bloc(r.get_data(as_text=True)) and nb(sem) == 1

@pytest.mark.parametrize('categorie', REQUIS, ids=['travaux', 'honoraires', 'gestion'])
def test_numero_requis_refuse_puis_leve_par_la_case(app_test, sem, categorie):
    r = app_test.post('/depenses/ajouter', data=form(reference='', categorie=categorie))
    assert r.status_code == 200 and nb(sem) == 0
    assert 'name="sans_numero"' in bloc(r.get_data(as_text=True))
    ok = app_test.post('/depenses/ajouter', data=form(reference='', categorie=categorie, sans_numero='1'))
    assert ok.status_code == 302 and nb(sem) == 1

    assert app_test.post('/depenses/ajouter', data=form(reference='T-1', categorie=categorie,
                                                       date_depense='2026-07-01')).status_code == 302

@pytest.mark.parametrize('categorie', ['Taxe foncière', 'Assurance', 'Charges de copropriété', 'Frais bancaires',
                                       "Intérêts d'emprunt", 'Assurance emprunteur', "Frais d'emprunt (dossier, garantie)",
                                       'Remboursement DG', 'Autre', 'Autre dépense non déductible'])
def test_categories_sans_facture_par_nature_jamais_bloquees(app_test, sem, categorie):
    r = app_test.post('/depenses/ajouter', data=form(reference='', categorie=categorie, fournisseur=''))
    assert r.status_code == 302 and nb(sem) == 1

def test_numero_requis_levee_pour_une_depense_creee_depuis_une_ligne_bancaire(app_test, sem):
    _sql(sem, "INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant, sens, id_societe, statut) "
              "VALUES ('L1', '2026-06-10', 'PRLV', -35000, 'debit', ?, 'Non rapproché')", (SA,))
    r = app_test.post('/depenses/ajouter', data=form(reference='', id_ligne_bancaire='L1'))
    assert r.status_code == 302 and nb(sem) == 1

    assert app_test.post('/depenses/ajouter', data=form(reference='', date_depense='2026-07-02')).status_code == 200

def test_impasse_les_deux_cases_se_donnent_sans_se_perdre(app_test, sem):
    """Documentation retirée de la version publique."""
    dep(sem, 'DEP-X', reference='')
    r1 = app_test.post('/depenses/ajouter', data=form(reference=''))
    b1 = bloc(r1.get_data(as_text=True))
    assert 'name="sans_numero"' in b1 and 'name="autre_facture_ok"' in b1 and nb(sem) == 1
    r2 = app_test.post('/depenses/ajouter', data=form(reference='', sans_numero='1'))
    b2 = bloc(r2.get_data(as_text=True))
    assert r2.status_code == 200 and nb(sem) == 1
    assert 'checked' in re.search(r'<input[^>]*name="sans_numero"[^>]*>', b2).group(0)
    assert 'autre_facture_ok' in b2
    r3 = app_test.post('/depenses/ajouter', data=form(reference='', sans_numero='1', autre_facture_ok='1'))
    assert r3.status_code == 302 and nb(sem) == 2

def test_modification_ne_force_pas_un_numero_sur_une_donnee_ancienne(app_test, sem):
    dep(sem, 'DEP-OLD', reference='', fournisseur='')
    donnees = _formulaire(app_test, '/depenses/DEP-OLD/modifier', '/depenses/DEP-OLD/modifier', notes='ok')
    assert app_test.post('/depenses/DEP-OLD/modifier', data=donnees).status_code == 302

def test_modification_qui_efface_un_numero_en_categorie_de_facture_est_refusee_sauf_case(app_test, sem):
    dep(sem, 'DEP-A', reference='FA-0001')
    donnees = _formulaire(app_test, '/depenses/DEP-A/modifier', '/depenses/DEP-A/modifier', reference='', notes='x')
    r = app_test.post('/depenses/DEP-A/modifier', data=donnees)
    assert r.status_code == 200 and 'name="sans_numero"' in bloc(r.get_data(as_text=True))
    assert _sql(sem, "SELECT reference, notes FROM depenses WHERE id_depense='DEP-A'") == [('FA-0001', '')]
    donnees['sans_numero'] = '1'
    assert app_test.post('/depenses/DEP-A/modifier', data=donnees).status_code == 302
    assert _sql(sem, "SELECT reference FROM depenses WHERE id_depense='DEP-A'") == [('',)]

def _facture(id_facture='FAC-00000000D1', **sur):
    d = dict(id_facture=id_facture, date_facture='2026-03-02', date_paiement='2026-03-15', fournisseur='Entreprise Test',
             reference='F-001', libelle='Toiture', categorie='Travaux / Entretien', montant_total='1200.00',
             payeuse=SA, nommee=SA, cle='montants', ligne_1=f'{SA}|{BA}', valeur_1='720.00',
             ligne_2=f'{SB}|{BB}', valeur_2='480.00')
    d.update(sur)
    return {k: v for k, v in d.items() if v is not None}

def _statut(r):
    m = re.search(r'data-testid="facture-message" data-statut="([a-z]+)"', r.get_data(as_text=True))
    return m.group(1) if m else None

def test_facture_repartie_refusee_si_le_numero_existe_deja(app_test, sem):
    dep(sem, 'DEP-X', fournisseur='ENTREPRISE test', reference='f 0001', date='2026-03-15', montant=120000, soc=SB, bien=BB)
    avant_d, avant_f = nb(sem), nb(sem, 'factures_reparties')
    r = app_test.post('/factures-reparties/nouvelle', data=_facture())
    page = r.get_data(as_text=True)
    assert r.status_code == 200 and _statut(r) == 'refus'
    assert 'href="/depenses/DEP-X/modifier"' in page
    assert (nb(sem), nb(sem, 'factures_reparties')) == (avant_d, avant_f)
    t = app_test.post('/factures-reparties/nouvelle', data=_facture(reference='F-002'))
    assert t.status_code == 302 and nb(sem) == avant_d + 2

def test_facture_repartie_parts_ne_sont_pas_des_doublons_entre_elles(app_test, sem):
    assert app_test.post('/factures-reparties/nouvelle', data=_facture()).status_code == 302
    assert _sql(sem, "SELECT COUNT(*), COUNT(DISTINCT reference) FROM depenses") == [(2, 1)]
    with sqlite3.connect(sem) as conn:
        assert paires_doublons_possibles(conn) == []

def test_facture_repartie_modifier_la_repartition_garde_son_numero(app_test, sem):
    assert app_test.post('/factures-reparties/nouvelle', data=_facture()).status_code == 302
    r = app_test.post('/factures-reparties/nouvelle',
                      data=_facture(id_facture='FAC-00000000D2', remplace='FAC-00000000D1', valeur_1='700.00', valeur_2='500.00'))
    assert r.status_code == 302
    assert _sql(sem, "SELECT COUNT(*) FROM depenses WHERE archive = 0") == [(2,)]

def test_facture_repartie_sans_numero_requis_puis_case(app_test, sem):
    r = app_test.post('/factures-reparties/nouvelle', data=_facture(reference=''))
    assert r.status_code == 200 and _statut(r) == 'numero' and nb(sem) == 0
    assert 'name="sans_numero"' in r.get_data(as_text=True)
    ok = app_test.post('/factures-reparties/nouvelle', data=_facture(reference='', sans_numero='1'))
    assert ok.status_code == 302 and nb(sem) == 2

def test_facture_repartie_proximite_sans_numero_puis_case_ce_n_est_pas_la_meme(app_test, sem):
    """Documentation retirée de la version publique."""
    dep(sem, 'DEP-X', fournisseur='Entreprise Test', reference='', montant=120000, date='2026-03-17', soc=SB, bien=BB)
    r = app_test.post('/factures-reparties/nouvelle', data=_facture(reference='', sans_numero='1'))
    assert r.status_code == 200 and _statut(r) == 'doublon' and nb(sem) == 1
    page = r.get_data(as_text=True)
    assert 'checked' in re.search(r'<input[^>]*name="sans_numero"[^>]*>', page).group(0)
    ok = app_test.post('/factures-reparties/nouvelle', data=_facture(reference='', sans_numero='1', doublon_ok='1'))
    assert ok.status_code == 302

def test_part_de_facture_repartie_sans_numero_ne_se_prend_pas_pour_un_doublon_de_sa_soeur(app_test, sem):
    """Documentation retirée de la version publique."""
    egales = dict(reference='FR-5', valeur_1='600.00', valeur_2='600.00')
    assert app_test.post('/factures-reparties/nouvelle', data=_facture(**egales)).status_code == 302
    id_part = _sql(sem, "SELECT id_depense FROM depenses WHERE id_societe = ? ", (SA,))[0][0]
    donnees = _formulaire(app_test, f'/depenses/{id_part}/modifier', f'/depenses/{id_part}/modifier',
                          reference='', sans_numero='1')
    r = app_test.post(f'/depenses/{id_part}/modifier', data=donnees)
    assert r.status_code == 302 and _sql(sem, "SELECT reference FROM depenses WHERE id_depense = ?", (id_part,)) == [('',)]

    dep(sem, 'DEP-ORD', fournisseur='Entreprise Test', reference='', montant=60000, date='2026-03-20', categorie='Assurance')
    donnees = _formulaire(app_test, '/depenses/DEP-ORD/modifier', '/depenses/DEP-ORD/modifier', date_depense='2026-03-16')
    assert app_test.post('/depenses/DEP-ORD/modifier', data=donnees).status_code == 200

def _doc(**sur):
    d = {'type_document': 'Facture travaux', 'nom_fichier': 'Facture', 'date_emission': '2026-06-10', 'statut': 'Valide',
         'montant_euros': '350,00', 'numero_piece': 'FA-0012', 'notes': ''}
    d.update(sur)
    return d

def test_document_meme_numero_meme_type_est_arrete_avant_ecriture(app_test, db_test):
    assert app_test.post('/documents/ajouter', data=_doc()).status_code in (200, 302)
    assert nb(db_test, 'documents', "numero_piece = 'FA-0012'") == 1
    r = app_test.post('/documents/ajouter', data=_doc(numero_piece='fa 12', type_document='facture TRAVAUX'), follow_redirects=True)
    assert 'name="autre_piece_ok"' in r.get_data(as_text=True)
    assert nb(db_test, 'documents', "numero_piece = 'fa 12'") == 0

    for sur in (dict(numero_piece='fa 12', type_document='Devis'), dict(numero_piece='FA-0013'), dict(numero_piece='')):
        n = nb(db_test, 'documents')
        app_test.post('/documents/ajouter', data=_doc(**sur))
        assert nb(db_test, 'documents') == n + 1, sur

def test_document_archive_ne_compte_pas(app_test, db_test):
    app_test.post('/documents/ajouter', data=_doc())
    _sql(db_test, "UPDATE documents SET archive = 1 WHERE numero_piece = 'FA-0012'")
    n = nb(db_test, 'documents')
    app_test.post('/documents/ajouter', data=_doc())
    assert nb(db_test, 'documents') == n + 1

def test_document_modification_refusee_seulement_si_le_numero_change(app_test, db_test):
    app_test.post('/documents/ajouter', data=_doc(numero_piece='FA-0012'))
    app_test.post('/documents/ajouter', data=_doc(numero_piece='FA-0013'))
    id_b = _sql(db_test, "SELECT id_document FROM documents WHERE numero_piece = 'FA-0013'")[0][0]
    donnees = _doc(numero_piece='fa 12', notes='ne doit pas être écrit')
    r = app_test.post(f'/documents/{id_b}/modifier', data=donnees, follow_redirects=True)
    assert 'name="autre_piece_ok"' in r.get_data(as_text=True)
    assert _sql(db_test, "SELECT numero_piece, notes FROM documents WHERE id_document = ?", (id_b,)) == [('FA-0013', '')]

    app_test.post(f'/documents/{id_b}/modifier', data=_doc(numero_piece='FA-0014'), follow_redirects=True)
    assert _sql(db_test, "SELECT numero_piece FROM documents WHERE id_document = ?", (id_b,)) == [('FA-0014',)]
    _sql(db_test, "UPDATE documents SET numero_piece = 'fa 12' WHERE id_document = ?", (id_b,))
    app_test.post(f'/documents/{id_b}/modifier', data=_doc(numero_piece='fa 12', notes='ok'), follow_redirects=True)
    assert _sql(db_test, "SELECT notes FROM documents WHERE id_document = ?", (id_b,)) == [('ok',)]

def _empreinte(db):
    return _sql(db, "SELECT id_depense, reference, fournisseur, montant, date_depense, archive, notes FROM depenses ORDER BY id_depense")

def test_ecran_doublons_liste_les_paires_et_ne_modifie_rien(app_test, sem):
    dep(sem, 'N1', reference='FA-0012')
    dep(sem, 'N2', reference='fa 12', soc=SB, bien=BB, date='2026-09-01')
    dep(sem, 'M1', fournisseur='Électricité Martin', reference='', montant=9900, date='2026-06-01')
    dep(sem, 'M2', fournisseur='ELECTRICITE MARTIN', reference='', montant=9900, date='2026-06-06')
    dep(sem, 'H1', fournisseur='Jardin Vert', reference='', montant=5000, date='2026-06-01')
    dep(sem, 'H2', fournisseur='Jardin Vert', reference='', montant=5000, date='2026-06-07')
    dep(sem, 'H3', fournisseur='Vitrier Bon', reference='V-1', montant=5000, date='2026-06-01')
    dep(sem, 'H4', fournisseur='Vitrier Bon', reference='V-2', montant=5000, date='2026-06-01')
    dep(sem, 'H5', fournisseur='Peintre Gris', reference='P-1', archive=1)
    dep(sem, 'H6', fournisseur='Peintre Gris', reference='P-1')
    avant = _empreinte(sem)
    page = app_test.get('/depenses/doublons-possibles').get_data(as_text=True)
    lignes = re.findall(r'data-testid="doublon-paire" data-genre="([a-z_]+)"', page)
    assert sorted(lignes) == ['montant_date', 'numero']
    assert 'href="/depenses/N1/modifier"' in page and 'href="/depenses/N2/modifier"' in page
    assert 'href="/depenses/M1/modifier"' in page and 'href="/depenses/M2/modifier"' in page
    for absent in ('H1', 'H2', 'H3', 'H4', 'H5', 'H6'):
        assert f'/depenses/{absent}/modifier' not in page
    assert _empreinte(sem) == avant

def test_ecran_doublons_vide_et_lien_depuis_la_liste(app_test, sem):
    page = app_test.get('/depenses/doublons-possibles').get_data(as_text=True)
    assert _testid(page, 'doublons-vide') and not _testid(page, 'doublon-paire')
    assert _testid(app_test.get('/depenses').get_data(as_text=True), 'depenses-doublons-possibles')

def test_controle_en_lecture_seule(sem):
    dep(sem, 'X1')
    conn = sqlite3.connect(sem)
    try:
        avant = conn.total_changes
        controler_depense(conn, fournisseur=FOURN, reference='FA-12', montant=35000, date_depense='2026-06-10',
                          categorie='Assurance')
        paires_doublons_possibles(conn)
        assert conn.total_changes == avant
    finally:
        conn.close()

def test_fonction_document_exclut_le_document_indique(db_test):
    _sql(db_test, "INSERT INTO documents (id_document, type_document, numero_piece, statut, archive) "
                  "VALUES ('DOC-1', 'Facture', 'FA-0012', 'Valide', 0)")
    conn = sqlite3.connect(db_test)
    try:
        assert [d['id_document'] for d in doublons_de_document(conn, 'fa 12', 'FACTURE')] == ['DOC-1']
        assert doublons_de_document(conn, 'fa 12', 'FACTURE', exclure_id='DOC-1') == []
        assert doublons_de_document(conn, 'fa 12', 'Devis') == [] and doublons_de_document(conn, '', 'Facture') == []
    finally:
        conn.close()

def test_fonction_exclusions_et_avant(sem):
    dep(sem, 'X1', reference='FA-0012')
    conn = sqlite3.connect(sem)
    try:
        base = dict(fournisseur=FOURN, reference='fa12', montant=35000, date_depense='2026-06-10', categorie='Travaux / Entretien')
        assert [d['id_depense'] for d in controler_depense(conn, **base)['doublon']] == ['X1']
        assert controler_depense(conn, exclure_ids=('X1',), **base)['doublon'] == []
        avant = dict(fournisseur=FOURN, reference='FA-0012', montant=35000, date_depense='2026-06-10')
        assert controler_depense(conn, avant=avant, **base)['doublon'] == []
        assert controler_depense(conn, avant={**avant, 'reference': 'FA-0001'}, **base)['doublon'] != []
        assert controler_depense(conn, avant={**avant, 'fournisseur': 'Autre'}, **base)['doublon'] != []
    finally:
        conn.close()
