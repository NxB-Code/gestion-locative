"""Documentation retirée de la version publique."""
import io
import sqlite3
from datetime import date, timedelta

import pytest
from bs4 import BeautifulSoup

from db.quittances_presentation import mois_en_lettres
from tests.test_mission_r04_garde_fous_actes_engageants import _seed_bien, _seed_locataire, _seed_societe

COMPTE = 'loc_ref'
MOIS = (date.today().replace(day=1) - timedelta(days=40)).strftime('%Y-%m')
AVANT = (date.today().replace(day=1) - timedelta(days=70)).strftime('%Y-%m')

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

@pytest.fixture
def monde(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_ref', 'SCI Fictive', 'IR')
    _seed_bien(conn, 'bien_ref', 'soc_ref')
    _seed_bien(conn, 'bien_vide', 'soc_ref')
    _seed_locataire(conn, COMPTE, 'bien_ref')
    conn.commit()
    conn.close()
    return app_test, db_test

def _loyer(db, mois, encaisse=0, statut='Impayé', rapproche=0, ident=None):
    _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
             "charges_appelees, total_appele, report_mois_precedent, total_encaisse_reel, statut_paiement, archive, "
             "rapproche) VALUES (?, ?, ?, 70000, 6000, 76000, 0, ?, ?, 0, ?)",
         (ident or f'FLX-{mois}', mois, COMPTE, encaisse, statut, rapproche))

def _texte(element):
    return ' '.join(element.get_text(' ').split()).replace('\xa0', ' ').replace('’', "'")

def _soupe(reponse):
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')

def _alertes(reponse):
    return ' | '.join(_texte(a) for a in _soupe(reponse).select('.alert'))

def test_un_loyer_en_double_dit_ou_noter_le_paiement(monde):
    client, db = monde
    _loyer(db, MOIS)
    saisie = {'id_locataire': COMPTE, 'mois_facturation': MOIS, 'loyer_hc_appele': '700.00', 'charges_appelees': '60.00',
              'total_appele_display': '760.00', 'total_encaisse_reel': '', 'date_encaissement': '',
              'type_document': 'Quittance', 'notes_paiement': ''}
    refus = client.post('/flux/ajouter', data={**saisie, 'id_transaction': 'MANUEL-1'})
    assert refus.status_code == 200
    attendu = (f'Le loyer de {mois_en_lettres(MOIS)} existe déjà pour ce locataire. Pour noter un paiement, ouvrez Gestion '
               'locative, Loyers & paiements, puis le bouton « Détail paiements » de la ligne.')
    assert attendu in _alertes(refus)
    assert 'transaction' not in _alertes(refus)
    voisin = client.post('/flux/ajouter', data={**saisie, 'id_transaction': 'MANUEL-2', 'mois_facturation': AVANT})
    assert voisin.status_code == 302

def test_deplacer_un_loyer_sur_un_mois_pris_dit_de_choisir_un_autre_mois(monde):
    client, db = monde
    _loyer(db, MOIS)
    _loyer(db, AVANT)
    refus = client.post(f'/flux/FLX-{MOIS}/modifier', data={
        'mois_facturation': AVANT, 'id_locataire': COMPTE, 'loyer_hc_appele': '700.00', 'charges_appelees': '60.00',
        'total_encaisse_reel': '0.00', 'date_encaissement': '', 'type_document': 'Quittance', 'notes_paiement': ''})
    assert refus.status_code == 200
    assert f'Le loyer de {mois_en_lettres(AVANT)} existe déjà pour ce locataire. Choisissez un autre mois.' in _alertes(refus)
    assert _sql(db, "SELECT mois_facturation FROM flux_financiers WHERE id_transaction = ?", (f'FLX-{MOIS}',)) == [(MOIS,)]

def _demander(client, mois=MOIS):
    reponse = client.get('/quittances/a-la-demande', query_string={'id_locataire': COMPTE, 'mois': mois,
                                                                  'type_periode': 'mensuelle'})
    assert reponse.status_code == 302
    return reponse, _alertes(client.get(reponse.headers['Location']))

def test_sans_loyer_cree_on_dit_de_generer(monde):
    client, _ = monde
    assert 'Aucun loyer n\'a été créé pour ce mois. Générez d\'abord les loyers.' in _demander(client)[1]

def test_sans_paiement_note_on_dit_de_le_noter(monde):
    client, db = monde
    _loyer(db, MOIS)
    message = _demander(client)[1]
    assert 'Notez d\'abord le paiement' in message and 'Générez' not in message

def test_un_paiement_parti_sur_un_mois_plus_ancien_est_dit(monde):
    client, db = monde
    _loyer(db, AVANT)
    _loyer(db, MOIS, encaisse=76000, statut='Soldé')
    message = _demander(client)[1]
    assert 'a servi à un mois plus ancien resté dû' in message
    assert 'Notez d\'abord' not in message and 'Générez' not in message

def test_un_loyer_paye_donne_son_document(monde):
    client, db = monde
    _loyer(db, MOIS, encaisse=76000, statut='Soldé')
    reponse = client.get('/quittances/a-la-demande', query_string={'id_locataire': COMPTE, 'mois': MOIS,
                                                                  'type_periode': 'mensuelle'})
    assert reponse.status_code == 302 and f'FLX-{MOIS}' in reponse.headers['Location']

def test_une_ligne_rapprochee_dit_comment_la_deverrouiller(monde):
    client, db = monde
    _loyer(db, MOIS, encaisse=76000, statut='Soldé', rapproche=1)
    page = _soupe(client.get('/flux', query_string={'mois_debut': MOIS, 'mois_fin': MOIS}))
    menus = [_texte(m) for m in page.select('ul.dropdown-menu') if 'Modification verrouillée' in _texte(m)]
    assert menus and all('Annulez d\'abord le rapprochement (flèche à gauche)' in m for m in menus)
    assert all('Archivage verrouillé' in m for m in menus)

def test_une_ligne_libre_n_a_pas_cette_consigne(monde):
    client, db = monde
    _loyer(db, MOIS)
    page = _soupe(client.get('/flux', query_string={'mois_debut': MOIS, 'mois_fin': MOIS}))
    assert 'Annulez d\'abord le rapprochement' not in _texte(page)

def _importer(client, corps_csv):
    reponse = client.post('/rapprochement/upload', data={
        'id_societe': 'soc_ref', 'importer_tout_historique': '1',
        'fichier': (io.BytesIO(corps_csv.encode('utf-8')), 'releve-fictif.csv')},
        content_type='multipart/form-data', follow_redirects=True)
    assert reponse.status_code == 200
    return _texte(_soupe(reponse))

def test_les_lignes_rejetees_disent_quoi_faire_et_la_reimportation_ne_double_rien(monde):
    client, db = monde
    entete = 'Date;Libellé;Montant\n'
    bonne = f'05/{MOIS[5:]}/{MOIS[:4]};VIREMENT FICTIF;760,00\n'
    page = _importer(client, entete + bonne + f'06/{MOIS[5:]}/{MOIS[:4]};PRELEVEMENT FICTIF;illisible\n')
    assert ('Corrigez ces lignes dans le fichier de la banque, puis importez-le de nouveau : les lignes déjà enregistrées '
            'ne seront pas doublées. Une ligne de total ou de solde n\'a rien à corriger.') in page
    _importer(client, entete + bonne + f'06/{MOIS[5:]}/{MOIS[:4]};PRELEVEMENT FICTIF;-10,00\n')
    assert _sql(db, "SELECT COUNT(*) FROM releve_bancaire") == [(2,)]

def test_un_import_sans_rejet_ne_dit_rien_de_plus(monde):
    client, _ = monde
    page = _importer(client, f'Date;Libellé;Montant\n05/{MOIS[5:]}/{MOIS[:4]};VIREMENT FICTIF;760,00\n')
    assert 'Corrigez ces lignes' not in page

@pytest.mark.parametrize('genre, table_lien, colonne_debut', [
    ('syndic', 'bien_syndics', 'date_debut'),
    ('gestionnaire', 'bien_gestionnaires', 'date_debut_mandat')])
def test_un_tiers_a_mandat_dit_de_le_passer_inactif(monde, genre, table_lien, colonne_debut):
    client, db = monde
    _sql(db, f"INSERT INTO {genre}s (id_{genre}, nom) VALUES ('TIERS-1', 'Tiers fictif')")
    _sql(db, f"INSERT INTO {genre}s (id_{genre}, nom) VALUES ('TIERS-2', 'Autre tiers fictif')")
    _sql(db, f"INSERT INTO {table_lien} (id_bien, id_{genre}, {colonne_debut}) VALUES ('bien_ref', 'TIERS-1', '2025-01-01')")
    refus = client.post(f'/{genre}s/TIERS-1/supprimer', follow_redirects=True)
    assert (f'Ce {genre} a déjà eu un mandat : sa fiche ne se supprime plus. Pour ne plus le proposer, passez son statut '
            'à « Inactif » sur sa fiche.') in _alertes(refus)
    client.post(f'/{genre}s/TIERS-2/supprimer')
    assert _sql(db, f"SELECT id_{genre} FROM {genre}s ORDER BY 1") == [('TIERS-1',)]

def test_un_bien_sans_locataire_dit_comment_en_rattacher_un(monde):
    client, _ = monde
    page = _soupe(client.get('/bien/bien_vide/edl/nouveau'))
    assert ('Créez d\'abord sa fiche (Patrimoine, puis le bouton d\'ajout d\'un locataire), ou choisissez ce bien sur sa '
            'fiche.') in _texte(page)
    assert 'Créez d\'abord sa fiche' not in _texte(_soupe(client.get('/bien/bien_ref/edl/nouveau')))
