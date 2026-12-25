"""Documentation retirée de la version publique."""
import json
import re
import shutil
import sqlite3
import hashlib
import subprocess
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from tests import test_au3_import_csv_montant as au3
from tests import test_ecran_rapprochement_lisible as t_ecran
from tests import test_fonc1a_montant_euros as t_regul
from tests import test_k1_acemoney as t_k1
from tests import test_sec_codeql_7f2 as t7f2
from tests import test_sec_codeql_7h3 as t7h3
from tests.test_ecran_rapprochement_lisible import ecran  # noqa: F401  (fixture de l'écran générique)
from tests.test_lot_f2a_majeurs_auto import (  # noqa: F401  (fixtures et aides de la vraie route automatique)
    TYPE_BAIL, _PDF_FICTIF, _mock_extraction_pure, _poster_analyse, client_f2a, db_f2a)

PLAFOND = 10 ** 12

FORMES = [
    ('12,50', 1250), ('12.5', 1250), ('0', 0), ('7', 700), ('-5', -500), ('- 12,50', -1250), ('-  12,50', -1250),
    ('1 234,56', 123456), ('1\u00a0234,56', 123456), ('1\u202f234,56', 123456), ('1\u2009234,56', 123456),
    ('1\u2007234,56', 123456), ('1.234,56', 123456), ('1,234.56', 123456), ('1 234.56', 123456), ('1234,56', 123456),
    ('12 345 678,90', 1234567890), ('1.234.567,89', 123456789), ('1,234,567.89', 123456789), ('-1 234,56', -123456),
    ('  12,50 ', 1250), ('12,50\n', 1250), ('1 234', 123400), ('1\u00a0234 567', 123456700),
    ('1.234', None), ('1,234', None), ('12,345', None), ('12,500', None), ('12 50', None), ('1 2.345,67', None),
    ('1  234', None), ('1234 567', None), ('1 234.567,89', None), ('1.234 567,8', None), ('1\t234', None),
    ('1\n234', None), ('12\u00a0\u00a0500', None), ('1.234.567', None), ('1,234,567', None), ('1,234.56,7', None),
    ('1.2,3', None), ('1,2.3', None), ('', None), ('   ', None), ('-', None), ('+5', None), ('1e2', None), ('1_5', None),
    ('inf', None), ('nan', None), ('.5', 50), ('5.', 500), ('--5', None), ('1234.567,89', None), ('１２', None),

    ('25,', 2500), ('25.', 2500), (',25', 25), ('.25', 25), ('-,25', -25), ('1 254,', 125400), ('1.254,', 125400),
    (',', None), ('.', None), ('-,', None), (',254', None), ('25,,', None), (',25,', None), ('1,254,', None),
    ('1 , ', None),
]

@pytest.mark.parametrize('saisie,centimes', FORMES)
def test_la_regle_commune_sur_les_deux_lecteurs(saisie, centimes):
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents_ou_none
    from services.validations_metier import to_float_tolerant
    assert euros_to_cents_ou_none(saisie) == centimes
    lu = to_float_tolerant(saisie)
    assert (lu is None) if centimes is None else (lu == pytest.approx(centimes / 100))

@pytest.mark.parametrize('saisie,centimes', [
    ('10000000000', PLAFOND), ('10 000 000 000,00', PLAFOND), ('-10000000000', -PLAFOND), ('10000000000,01', None),
    ('10 000 000 000,01', None), ('-10000000000,01', None), ('1' * 5000, None),
])
def test_la_borne_en_texte_sur_les_deux_lecteurs(saisie, centimes):
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents_ou_none
    from services.validations_metier import to_float_tolerant
    assert euros_to_cents_ou_none(saisie) == centimes
    lu = to_float_tolerant(saisie)
    assert (lu is None) if centimes is None else (lu == pytest.approx(centimes / 100))

@pytest.mark.parametrize('nombre,centimes', [
    (10 ** 10, PLAFOND), (-10 ** 10, -PLAFOND), (10 ** 10 + 0.01, None), (-(10 ** 10 + 0.01), None), (1e20, None),
    (float('inf'), None), (float('-inf'), None), (float('nan'), None), (10 ** 400, None), (12.5, 1250),
])
def test_la_borne_sur_un_nombre_pour_les_deux_lecteurs(nombre, centimes):
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents_ou_none
    from services.validations_metier import to_float_tolerant
    assert euros_to_cents_ou_none(nombre) == centimes
    lu = to_float_tolerant(nombre)
    assert (lu is None) if centimes is None else (lu == pytest.approx(centimes / 100))

def test_euros_to_cents_garde_son_contrat():
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents
    assert euros_to_cents('12,345') == 1234
    assert euros_to_cents('12 50') == 125000
    assert euros_to_cents('douze') == 0

@pytest.mark.parametrize('saisie', ['12,345', '12 50'])
def test_depense_ajouter_refuse_la_saisie_et_la_cite(app_test, monkeypatch, saisie):
    """Documentation retirée de la version publique."""
    t7f2._preparer_route_depenses(monkeypatch)
    libelle = 'Libelle 7j refus'
    reponse = app_test.post('/depenses/ajouter', data=dict(t7f2.DONNEES_DEPENSE, montant=saisie, libelle=libelle))
    assert reponse.status_code < 500 and t7f2._texte_montant_illisible(saisie) in t7f2._corps(reponse)
    assert t7f2._montant_en_base(libelle) is None

@pytest.mark.parametrize('saisie', ['12,345', '12 50'])
def test_documents_ajouter_refuse_la_saisie_et_la_cite(app_test, monkeypatch, saisie):
    """Documentation retirée de la version publique."""
    numero = 'NUM-7J-REFUS'
    reponse = t7f2._poster_ajout_document(app_test, monkeypatch, {'montant_euros': saisie, 'numero_piece': numero})
    assert reponse.status_code == 400 and t7f2._texte_montant_illisible(saisie) in t7f2._corps(reponse)
    assert t7f2._centimes_du_document(numero) is None

@pytest.mark.parametrize('brut', ['20000000000', '-12,345', '12 50', 1.254])
def test_import_automatique_n_ecrit_rien_d_aberrant(client_f2a, db_f2a, monkeypatch, brut):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    from services.import_auto import definir_mode_import
    donnees = {'date_debut': '2025-06-01', 'loyer_hc_eur': brut, 'locataire_nom': 'Locataire Lot F2A',
               'bailleur_nom': 'SCI Test F2A', 'adresse_bien': '3 rue Lot F2A'}
    monkeypatch.setattr(gic, 'analyser_document_extraction_pure', _mock_extraction_pure(donnees))
    assert definir_mode_import(TYPE_BAIL, 'auto') is True
    nom = f'bail_7j_{hashlib.md5(str(brut).encode()).hexdigest()[:6]}.pdf'
    reponse = _poster_analyse(client_f2a, TYPE_BAIL, nom, bien=db_f2a['id_bien'], locataire=db_f2a['id_locataire'],
                              contenu=_PDF_FICTIF + nom.encode('ascii'))
    assert reponse.status_code in (302, 303)
    assert '/documents/importer/preview/' in reponse.headers['Location']
    conn = sqlite3.connect(db_f2a['db_path'])
    try:
        montants = [m for (m,) in conn.execute("SELECT montant_cents FROM documents")]
    finally:
        conn.close()
    assert all(m is None for m in montants), f"montant écrit pour {brut!r} : {montants}"

ENTETE_ACE = 'Date,Catégorie,Tiers,Commentaire,Retrait,Dépôt,Total\n'

def _ligne_ace(retrait='', depot=''):
    from routes.dashboard import _analyser_lignes_acemoney
    csv = ENTETE_ACE + f'10/04/2026,Travaux,Artisan,Plomberie,"{retrait}","{depot}",0\n'
    return _analyser_lignes_acemoney(csv, 'SOC-7J')['lignes'][0]

@pytest.mark.parametrize('colonne', ['Retrait', 'Dépôt'])
@pytest.mark.parametrize('brut', ['1_5', '1e3', '+5', '12,345', '12 50'])
def test_acemoney_refuse_en_nommant_la_colonne(colonne, brut):
    """Documentation retirée de la version publique."""
    ligne = _ligne_ace(brut, '') if colonne == 'Retrait' else _ligne_ace('', brut)
    assert ligne['statut'] == 'erreur'
    assert f'colonne « {colonne} »' in ligne['message'] and brut in ligne['message']

@pytest.mark.parametrize('brut,centimes', [('12,50', 1250), ('1 200', 120000), ('950.00', 95000), ('-12,50', -1250)])
def test_acemoney_lit_comme_avant(brut, centimes):
    """Documentation retirée de la version publique."""
    ligne = _ligne_ace(brut, '')
    assert ligne['statut'] == 'a_importer' and ligne['retrait_centimes'] == centimes

def test_acemoney_vide_vaut_zero_et_identifiant_de_ligne_inchange():
    """Documentation retirée de la version publique."""
    ligne = _ligne_ace('12,50', '')
    attendu = hashlib.sha1('SOC-7J|2026-04-10|Artisan|-1250|0'.encode('utf-8')).hexdigest()[:12].upper()
    assert ligne['id_ligne'] == f'ACM-{attendu}'
    assert ligne['depot_centimes'] == 0

def _importer_releve(app_test, db_test, contenu):
    au3._seed_societe(db_test)
    return au3._upload(app_test, contenu)

@pytest.mark.parametrize('brut,centimes', [('+1 234,56', 123456), ('-45,20', 4520), ('1.234,56', 123456)])
def test_releve_lit_les_formes_des_banques(app_test, db_test, brut, centimes):
    """Documentation retirée de la version publique."""
    reponse = _importer_releve(app_test, db_test, f'Date;Libellé;Montant\n05/03/2026;Ligne fictive;{brut}\n')
    assert au3._rejets(reponse) == []
    assert [abs(ligne[1]) for ligne in au3._lignes(db_test)] == [pytest.approx(centimes)]

@pytest.mark.parametrize('brut', ['1e3', '1_5', '12 50', '12,345', '+-5', '++5'])
def test_releve_rejette_avec_le_numero_de_ligne_montant_unique(app_test, db_test, brut):
    """Documentation retirée de la version publique."""
    reponse = _importer_releve(app_test, db_test, f'Date;Libellé;Montant\n05/03/2026;Ligne fictive;{brut}\n')
    assert any('Ligne 2 : montant illisible — à vérifier.' in rejet for rejet in au3._rejets(reponse))
    assert au3._nb_lignes(db_test) == 0

@pytest.mark.parametrize('brut', ['1e3', '1_5', '12 50'])
def test_releve_rejette_debit_credit_separes(app_test, db_test, brut):
    """Documentation retirée de la version publique."""
    reponse = _importer_releve(app_test, db_test, f'Date;Libellé;Débit;Crédit\n05/03/2026;Ligne fictive;{brut};\n')
    assert any('Ligne 2: montant absent ou invalide — à vérifier.' in rejet for rejet in au3._rejets(reponse))
    assert au3._nb_lignes(db_test) == 0

def test_proposer_d_une_origine_absente_montre_le_texte_a_verifier(app_test, db_test):
    """Documentation retirée de la version publique."""
    reponse = app_test.post('/rapprochement/document/ORIG-ABSENTE/proposer')
    assert reponse.status_code == 404 and reponse.get_json()['candidats'] == []
    assert reponse.get_json()['erreur'] == (
        "Ce rapprochement est impossible : l'élément d'origine ou la ligne choisie est introuvable, ou sa société n'est pas "
        "connue. Rechargez la page et vérifiez les deux, puis recommencez.")

PHRASE_DECIMALES = 'Deux chiffres au plus après la virgule.'
PHRASE_REGUL = "Montant illisible : écrivez-le en euros, par exemple 150 ou 150,25. Rien n'a été enregistré."

@pytest.mark.parametrize('saisie,rendu', [(',25', '0.25'), ('25,', '25'), ('.5', '0.5'), ('-,25', '-0.25'), ('1.254,', '1254')])
def test_le_texte_rendu_reste_lisible_par_float(saisie, rendu):
    """Documentation retirée de la version publique."""
    from helpers import texte_montant_saisi_ou_none
    assert texte_montant_saisi_ou_none(saisie) == rendu

@pytest.mark.parametrize('saisie,centimes', [
    ('€ 12,50 €', 1250), ('12,50€', 1250), ('  ,25 ', 25), ('25, €', 2500), ('-,25', -25), ('0,29', 29),
    ('12 €50', None), ('12€50', None), ('+5', None), ('1\t2', None), ('€', None), ('', None), (None, None), ('10 000 000 000,01', None),
])
def test_l_aide_commune_rend_des_centimes_exacts(saisie, centimes):
    """Documentation retirée de la version publique."""
    from helpers import centimes_saisis_ou_none
    lu = centimes_saisis_ou_none(saisie)
    assert lu == centimes and (centimes is None or type(lu) is int)

def _lire_rapprochement(brut):
    from routes.comptabilite import _euros_en_centimes
    return _euros_en_centimes(brut)

def _lire_regularisation(brut):
    from helpers import euros_saisis_en_centimes
    return euros_saisis_en_centimes(brut)

def _lire_avis(brut):
    from db.avis_taxe_fonciere import lire_montant
    return lire_montant(brut, 'Montant')

def _lire_tva(brut):
    from db.ca3_deposees import lire_centimes
    return lire_centimes(brut, 'Montant')

def _lire_affectation(brut):
    from routes.comptabilite_import import _affectation_demandee
    lues, message = _affectation_demandee({'aff_nature': 'benefice', 'aff_compte': '110000', 'aff_montant': brut})
    if lues is None:
        raise ValueError(message)
    return lues[0].montant_centimes

def _lire_indexation(brut):
    from db.indexation_commerciale import lire_montant_euros
    return lire_montant_euros(brut, 'Loyer')

LECTEURS = [_lire_rapprochement, _lire_regularisation, _lire_avis, _lire_tva, _lire_affectation, _lire_indexation]

@pytest.mark.parametrize('lecteur', LECTEURS)
@pytest.mark.parametrize('brut,centimes', [(',25', 25), ('25,', 2500), ('1.234,56', 123456), ('1 234,56', 123456)])
def test_chaque_lecteur_lit_les_memes_formes(lecteur, brut, centimes):
    """Documentation retirée de la version publique."""
    assert lecteur(brut) == centimes

@pytest.mark.parametrize('lecteur', LECTEURS)
@pytest.mark.parametrize('brut', ['12 50', '1.254', '+5'])
def test_chaque_lecteur_refuse_les_memes_formes(lecteur, brut):
    """Documentation retirée de la version publique."""
    with pytest.raises(ValueError):
        lecteur(brut)

def _refus(lecteur, brut):
    with pytest.raises(ValueError) as erreur:
        lecteur(brut)
    return str(erreur.value)

@pytest.mark.parametrize('lecteur,texte', [
    (_lire_avis, 'Montant : montant illisible, saisissez-le comme 1 234,56.'),
    (_lire_tva, "Montant : montant illisible, saisissez-le comme 1 234,56 (saisissez 0 s'il n'y a rien)."),
])
def test_le_refus_dit_pourquoi_apres_son_texte(lecteur, texte):
    """Documentation retirée de la version publique."""
    assert _refus(lecteur, '1.254') == f'{texte} {PHRASE_DECIMALES}'
    assert _refus(lecteur, '12 50') == texte

def test_le_refus_d_affectation_dit_pourquoi():
    """Documentation retirée de la version publique."""
    avec, sans = _refus(_lire_affectation, '1.254'), _refus(_lire_affectation, '12 50')
    assert avec.startswith('Affectation illisible : ') and avec == f'{sans} {PHRASE_DECIMALES}'
    assert sans.endswith(').')

@pytest.mark.parametrize('brut,texte', [
    ('1.254', 'Loyer : deux chiffres au plus après la virgule.'), ('12,345', 'Loyer : deux chiffres au plus après la virgule.'),
    ('99999999999,999', 'Loyer : deux chiffres au plus après la virgule.'), ('99999999999', 'Loyer : montant trop grand.'),
    ('12 50', 'Loyer : saisissez un montant positif (exemple : 1 250,00).'),
    ('-12,345', 'Loyer : saisissez un montant positif (exemple : 1 250,00).'),
    ('-5', 'Loyer : saisissez un montant positif (exemple : 1 250,00).'),
    ('', 'Loyer : saisissez un montant positif (exemple : 1 250,00).'),
])
def test_les_trois_textes_de_l_indexation_sont_figes(brut, texte):
    assert _refus(_lire_indexation, brut) == texte

def _saisir_solde(db, brut):
    from db.balance_importee import saisir_releve_solde
    au3._seed_societe(db)
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        saisir_releve_solde(conn, au3.ID_SOCIETE, '512000', '2026-06-30', brut)
        conn.commit()
    finally:
        conn.close()
    conn = sqlite3.connect(db)
    try:
        return [c for (c,) in conn.execute("SELECT solde_centimes FROM releves_soldes")]
    finally:
        conn.close()

@pytest.mark.parametrize('brut,centimes', [(',25', 25), ('25,', 2500), ('1.234,56', 123456), ('-1 234,56', -123456)])
def test_solde_lu_sur_le_releve(db_test, brut, centimes):
    """Documentation retirée de la version publique."""
    assert _saisir_solde(db_test, brut) == [centimes]

@pytest.mark.parametrize('brut,suite', [('1.254', ' ' + PHRASE_DECIMALES), ('12 50', '')])
def test_solde_illisible_dit_pourquoi(db_test, brut, suite):
    with pytest.raises(ValueError) as erreur:
        _saisir_solde(db_test, brut)
    assert str(erreur.value) == (
        f"Solde illisible « {brut} ». Il n'est pas lu comme 0 : écrivez par exemple 1234,56 ou 1 234,56 (négatif si le compte "
        f"est à découvert).{suite}")

@pytest.mark.parametrize('brut,centimes', [(',25', 25), ('25,', 2500)])
def test_la_2072_lit_deja_la_regle(brut, centimes):
    """Documentation retirée de la version publique."""
    from db.constats_charges import lire_montant_saisi
    assert lire_montant_saisi(brut) == centimes

@pytest.mark.parametrize('saisie,phrase', [
    ('1.254', PHRASE_DECIMALES), ('12,345', PHRASE_DECIMALES), ('1 234,567', PHRASE_DECIMALES), ('12 50', ''),
    ('1.234.567', ''), ('abc', ''),
])
def test_la_raison_du_refus(saisie, phrase):
    """Documentation retirée de la version publique."""
    from helpers import raison_montant_illisible
    assert raison_montant_illisible(saisie) == phrase

@pytest.mark.parametrize('brut,attendu', [('1.254', True), ('12 50', False)])
def test_acemoney_et_releve_disent_pourquoi(app_test, db_test, brut, attendu):
    """Documentation retirée de la version publique."""
    assert (PHRASE_DECIMALES in _ligne_ace(brut, '')['message']) is attendu
    reponse = _importer_releve(app_test, db_test, f'Date;Libellé;Montant\n05/03/2026;Ligne fictive;{brut}\n')
    assert any((PHRASE_DECIMALES in rejet) is attendu and 'montant illisible' in rejet for rejet in au3._rejets(reponse))
    reponse = au3._upload(app_test, f'Date;Libellé;Débit;Crédit\n05/03/2026;Ligne fictive;{brut};\n')
    assert any((PHRASE_DECIMALES in rejet) is attendu and 'montant absent ou invalide' in rejet
               for rejet in au3._rejets(reponse))

@pytest.mark.parametrize('contenu,debut', [
    ('Date;Libellé;Montant\n05/03/2026;Ligne fictive;+1.254\n', 'Ligne 2 : montant illisible'),
    ('Date;Libellé;Débit;Crédit\n05/03/2026;Ligne fictive;;1.254\n', 'Ligne 2: montant absent ou invalide'),
    ('Date;Libellé;Débit;Crédit\n05/03/2026;Ligne fictive;;+1.254\n', 'Ligne 2: montant absent ou invalide'),
])
def test_releve_dit_pourquoi_apres_un_plus_et_pour_le_credit(app_test, db_test, contenu, debut):
    """Documentation retirée de la version publique."""
    reponse = _importer_releve(app_test, db_test, contenu)
    assert any(debut in rejet and PHRASE_DECIMALES in rejet for rejet in au3._rejets(reponse))
    assert au3._nb_lignes(db_test) == 0

def test_la_depense_refusee_dit_pourquoi(app_test, monkeypatch):
    t7f2._preparer_route_depenses(monkeypatch)
    reponse = app_test.post('/depenses/ajouter', data=dict(t7f2.DONNEES_DEPENSE, montant='12,345', libelle='Libelle 7j raison'))
    assert PHRASE_DECIMALES in t7f2._corps(reponse) and t7f2._montant_en_base('Libelle 7j raison') is None

@pytest.mark.parametrize('saisie,suite', [('1.254', ' ' + PHRASE_DECIMALES), ('12 50', '')])
def test_le_document_et_son_import_refuses_disent_pourquoi(app_test, monkeypatch, saisie, suite):
    """Documentation retirée de la version publique."""
    numero = 'NUM-7J-RAISON'
    corps = t7f2._corps(t7f2._poster_ajout_document(app_test, monkeypatch, {'montant_euros': saisie, 'numero_piece': numero}))
    assert t7f2._texte_montant_illisible(saisie) + suite in corps and (PHRASE_DECIMALES in corps) is bool(suite)
    assert t7f2._centimes_du_document(numero) is None
    reponse, ecritures = t7h3._poster_sauvegarde_import(app_test, monkeypatch, saisie)
    corps = t7f2._corps(reponse)
    assert t7h3._texte_import_illisible(saisie) + suite in corps and (PHRASE_DECIMALES in corps) is bool(suite)
    assert ecritures == []

def _poster_generique(ecran_, saisie):
    client, db = ecran_
    form = t_ecran._soup(client).select_one('#formRapprochementManuel')
    donnees = t_ecran._champs(form)
    donnees.update(type_flux='releve_bancaire', id_flux='R-A', montant_euros=saisie)
    return client.post(form['action'], data=donnees, follow_redirects=True), db

def _montants_rapproches(db):
    conn = sqlite3.connect(db)
    try:
        return [m for (m,) in conn.execute("SELECT montant_centimes FROM rapprochements WHERE id_flux='R-A' "
                                           "AND id_origine='F-S1-08'")]
    finally:
        conn.close()

@pytest.mark.parametrize('saisie,centimes', [(',25', 25), ('25,', 2500), ('1 234,56', 123456), ('1.234,56', 123456)])
def test_rapprochement_generique_ecrit_la_bonne_valeur(ecran, saisie, centimes):
    reponse, db = _poster_generique(ecran, saisie)
    assert reponse.status_code == 200 and _montants_rapproches(db) == [centimes]

@pytest.mark.parametrize('saisie,suite', [('12 50', ''), ('1.254', ' ' + PHRASE_DECIMALES)])
def test_rapprochement_generique_refuse_et_dit_pourquoi(ecran, saisie, suite):
    """Documentation retirée de la version publique."""
    reponse, db = _poster_generique(ecran, saisie)

    assert PHRASE_REGUL + suite in t_regul._alertes(reponse)
    assert _montants_rapproches(db) == []

@pytest.mark.parametrize('saisie,centimes', [(',25', 25), ('25,', 2500), ('1 234,56', 123456)])
def test_rapprochement_de_regularisation_ecrit_la_bonne_valeur(app_test, db_test, saisie, centimes):
    t_regul._semis(db_test)
    reponse = t_regul._poster_manuel(app_test, saisie)
    assert reponse.status_code == 302, t_regul._alertes(reponse)
    assert [ligne[3] for ligne in t_regul._rapprochements(db_test)] == [centimes]

@pytest.mark.parametrize('saisie,suite', [('12 50', ''), ('1.254', ' ' + PHRASE_DECIMALES)])
def test_rapprochement_de_regularisation_refuse_et_dit_pourquoi(app_test, db_test, saisie, suite):
    t_regul._semis(db_test)
    reponse = t_regul._poster_manuel(app_test, saisie)
    assert t_regul._alertes(reponse) == [PHRASE_REGUL + suite]
    assert t_regul._rapprochements(db_test) == []

def test_le_script_de_l_ecran_lit_les_memes_formes_que_le_serveur():
    """Documentation retirée de la version publique."""
    from helpers import euros_saisis_en_centimes
    node = shutil.which('node')
    if node is None:
        pytest.skip('node absent de ce poste')
    gabarit = (Path(__file__).resolve().parents[1] / 'templates' / 'rapprochement_generique.html').read_text(encoding='utf-8')
    fonction = re.search(r'function eurosEnCentimes\(saisie\) \{.*?\n[ \t]*\}[ \t]*\n', gabarit, re.S).group(0)
    cas = [(',25', 25), ('25,', 2500), ('.5', 50), ('1 234,56', 123456), ('1.234,56', 123456), ('1,234.56', 123456),
           ('1.254,', 125400), ('€ 12', 1200), ('150,25 €', 15025), ('0', 0), ('12 50', None), ('1.254', None),
           ('12,345', None), ('-5', None), ('+5', None), ('', None), (',', None), ('1\t2', None), ('1,254,', None),
           ('10000000000,01', None),

           ('1234,567', None), ('1 234,567', None), (',254', None)]
    for saisie, attendu in cas:
        if attendu is None:
            with pytest.raises(ValueError):
                euros_saisis_en_centimes(saisie)
        else:
            assert euros_saisis_en_centimes(saisie) == attendu, saisie
    programme = fonction + 'console.log(JSON.stringify(' + json.dumps([s for s, _ in cas]) + '.map(eurosEnCentimes)));'
    sortie = subprocess.run([node, '-e', programme], capture_output=True, text=True, encoding='utf-8', check=True).stdout
    assert json.loads(sortie) == [attendu for _, attendu in cas]
    assert 'pattern=' not in re.search(r'<input[^>]*name="montant_euros"[^>]*>', gabarit, re.S).group(0)

def _jouer_envois(page, saisies, montant_attendu):
    """Documentation retirée de la version publique."""
    node = shutil.which('node')
    if node is None:
        pytest.skip('node absent de ce poste')
    champ = BeautifulSoup(page, 'html.parser').select_one('#rapprMontantEuros')
    script = re.search(r"\(function \(\) \{\s*const champMontant = .*?\n\}\)\(\);", page, re.S).group(0)
    donnees = {'montantAttenduCentimes': montant_attendu, 'refusIllisible': champ['data-refus-illisible']}
    programme = f"""
const evts = {{}}, zone = {{textContent: ''}}, ecart = {{textContent: '', innerHTML: ''}};
let focus = 0, invalide = false;
const champ = {{value: '', dataset: {json.dumps(donnees)}, focus() {{ focus++; }},
  classList: {{toggle(nom, oui) {{ if (nom === 'is-invalid') invalide = oui; }}}},
  addEventListener(nom, f) {{ evts['champ ' + nom] = f; }}}};
const formulaire = {{addEventListener(nom, f) {{ evts[nom] = f; }}}};
const document = {{getElementById(id) {{ return {{rapprMontantEuros: champ, rapprEcartAffiche: ecart,
  formRapprochementManuel: formulaire, rapprMontantRefus: zone}}[id]; }}}};
const confirm = () => true, eurosAffichesP5_07l = String;
{script}
console.log(JSON.stringify({json.dumps(saisies)}.map(function (saisie) {{
  let arrete = false; focus = 0; champ.value = saisie;
  evts.submit({{preventDefault() {{ arrete = true; }}}});
  const vu = [arrete, zone.textContent, invalide, focus];
  evts['champ input']();
  return vu.concat([zone.textContent, invalide]);
}})));
"""
    return json.loads(subprocess.run([node, '-e', programme], capture_output=True, text=True, encoding='utf-8',
                                     check=True).stdout)

REFUS_A_L_ECRAN = [
    ('1.254', f'{PHRASE_REGUL} {PHRASE_DECIMALES}'), ('12,345 €', f'{PHRASE_REGUL} {PHRASE_DECIMALES}'),
    ('-12,345', f'{PHRASE_REGUL} {PHRASE_DECIMALES}'), ('12 50', PHRASE_REGUL), ('1.234.567', PHRASE_REGUL),
    ('abc', PHRASE_REGUL), ('€', PHRASE_REGUL), ('-5', 'Montant ou score invalide.'),
]

@pytest.mark.parametrize('montant_attendu', ['30000', '0'])
def test_l_ecran_arrete_l_envoi_d_un_montant_illisible_et_dit_pourquoi(ecran, montant_attendu):
    """Documentation retirée de la version publique."""
    client, _ = ecran
    page = client.get(t_ecran.URL_LOYER).get_data(as_text=True)
    refus = [(saisie, texte) for saisie, texte in REFUS_A_L_ECRAN]
    assert _jouer_envois(page, [s for s, _ in refus], montant_attendu) == [[True, t, True, 1, '', False] for _, t in refus]
    lisibles = ['300,00', ',25', '1 234,56', '0']
    assert _jouer_envois(page, lisibles, montant_attendu) == [[False, '', False, 0, '', False]] * len(lisibles)

@pytest.mark.parametrize('saisie,texte', REFUS_A_L_ECRAN)
def test_le_serveur_garde_le_meme_refus_que_l_ecran(ecran, saisie, texte):
    """Documentation retirée de la version publique."""
    reponse, db = _poster_generique(ecran, saisie)
    assert texte in t_regul._alertes(reponse) and _montants_rapproches(db) == []

def _alertes_metier(donnees):
    from services.validations_metier import valider_donnees_extraction
    return valider_donnees_extraction(donnees)

def _texte_illisible(valeur, champ='montant_eur'):
    return (f"Le montant « {valeur} » du champ « {champ} » n'est pas lisible : vérifiez-le sur le document avant "
            "d'enregistrer.")

@pytest.mark.parametrize('valeur', ['-12,345', '12 50', 'abc'])
def test_montant_non_vide_illisible_donne_une_alerte_majeure(valeur):
    """Documentation retirée de la version publique."""
    alertes = _alertes_metier({'montant_eur': valeur})
    assert [(a['champ_ia'], a['severite'], a['message']) for a in alertes] == [
        ('montant_eur', 'majeur', _texte_illisible(valeur))]

@pytest.mark.parametrize('nombre', [1.254, 850.105, -12.345, 0.004])
def test_un_nombre_a_plus_de_deux_decimales_donne_la_meme_alerte(nombre):
    """Documentation retirée de la version publique."""
    from services.validations_metier import to_float_tolerant
    assert to_float_tolerant(nombre) is None
    assert [(a['champ_ia'], a['severite'], a['message']) for a in _alertes_metier({'montant_eur': nombre})] == [
        ('montant_eur', 'majeur', _texte_illisible(nombre))]

@pytest.mark.parametrize('nombre', [850.1, 1234.56, 0.1 + 0.2, 4.35, 12, 12.0])
def test_un_nombre_au_centime_passe_sans_alerte(nombre):
    """Documentation retirée de la version publique."""
    from services.validations_metier import to_float_tolerant
    assert to_float_tolerant(nombre) == nombre and _alertes_metier({'montant_eur': nombre}) == []

def test_un_tres_grand_nombre_au_centime_reste_lu():
    from services.validations_metier import to_float_tolerant
    assert [to_float_tolerant(n) for n in (9999999999.99, -9876543210.13)] == [9999999999.99, -9876543210.13]

def test_avoir_au_montant_illisible_une_seule_alerte():
    alertes = _alertes_metier({'montant_eur': '12,345', 'adresse_bien': 'Solde crediteur en votre faveur'})
    assert [(a['champ_ia'], a['message']) for a in alertes] == [('montant_eur', _texte_illisible('12,345'))]

def test_la_valeur_citee_est_coupee_a_40_caracteres():
    alertes = _alertes_metier({'montant_eur': 'x' * 60})
    assert [a['message'] for a in alertes] == [_texte_illisible('x' * 40)]

@pytest.mark.parametrize('donnees', [{'montant_eur': ''}, {'montant_eur': '   '}, {'montant_eur': None}, {},
                                     {'montant_eur': '1 234,56 €'}, {'montant_eur': True}])
def test_montant_vide_absent_ou_lisible_aucune_alerte(donnees):
    assert _alertes_metier(donnees) == []

@pytest.mark.parametrize('brut,centimes', [(',25', -25), ('25.', -2500), ('12,50', -1250)])
def test_acemoney_identifiant_de_ligne_inchange(brut, centimes):
    """Documentation retirée de la version publique."""
    attendu = hashlib.sha1(f'SOC-7J|2026-04-10|Artisan|{centimes}|0'.encode('utf-8')).hexdigest()[:12].upper()
    assert _ligne_ace(brut, '')['id_ligne'] == f'ACM-{attendu}'

@pytest.mark.parametrize('brut', [',25', '25.', '12,50'])
def test_acemoney_reimport_n_ajoute_rien(app_test, db_test, monkeypatch, brut):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('routes.dashboard.ACEMONEY_OUVERT', True)
    t_k1._semer(db_test)
    csv = ENTETE_ACE + f'10/04/2026,Travaux,Artisan,Plomberie,"{brut}","",0\n'

    def _compte():
        conn = sqlite3.connect(db_test)
        try:
            return tuple(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                         for table in ('releve_bancaire', 'depenses'))
        finally:
            conn.close()

    avant = _compte()
    t_k1._importer(app_test, csv)
    apres = _compte()
    t_k1._importer(app_test, csv)
    assert apres != avant and _compte() == apres

@pytest.mark.parametrize('brut,centimes', [('12,50', 1250), (',25', 25)])
def test_releve_identifiant_inchange_et_reimport_sans_ajout(app_test, db_test, brut, centimes):
    """Documentation retirée de la version publique."""
    contenu = f'Date;Libellé;Montant\n05/03/2026;Ligne fictive;{brut}\n'
    _importer_releve(app_test, db_test, contenu)
    au3._upload(app_test, contenu)
    attendu = hashlib.sha256(f'CSV|{au3.ID_SOCIETE}|2026-03-05|Ligne fictive|{centimes}|C|'.encode('utf-8')).hexdigest()
    conn = sqlite3.connect(db_test)
    try:
        assert [h for (h,) in conn.execute("SELECT hash_ligne FROM releve_bancaire")] == [attendu]
    finally:
        conn.close()
