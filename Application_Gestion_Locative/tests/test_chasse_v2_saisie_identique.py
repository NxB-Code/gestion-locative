"""Documentation retirée de la version publique."""
import pytest
from bs4 import BeautifulSoup

from db import copro_controle as cc
from tests.test_syc1_suivi_compte import SOC, amorce, ouvrir

CASE = 'input[name="confirmer_identique"]'

@pytest.fixture
def monde(app_test, db_test):
    amorce(db_test)
    c = ouvrir(db_test)
    ids = {}
    ids['copro'] = cc.creer_copropriete(c, nom='Résidence fictive', adresse='Adresse fictive', id_syndic='SYN-C1',
                                        id_societe=SOC)
    ids['cG'] = cc.creer_cle(c, id_copro=ids['copro'], libelle='Générale', type='generale', total_tantiemes=1000)
    ids['cA'] = cc.creer_cle(c, id_copro=ids['copro'], libelle='Ascenseur', type='speciale', total_tantiemes=1000)
    ids['lot'] = cc.creer_lot(c, id_copro=ids['copro'], numero_lot='7', designation='Appartement', id_bien='BIEN-C1')
    cc.definir_tantiemes(c, ids['lot'], ids['cG'], 1000)
    cc.definir_tantiemes(c, ids['lot'], ids['cA'], 1000)
    ids['exo'] = cc.creer_exercice(c, id_copro=ids['copro'], date_debut='2025-01-01', date_fin='2025-12-31', nb_appels=4)
    c.commit()
    c.close()
    return app_test, db_test, ids

def _nombre(db, table):
    c = ouvrir(db)
    try:
        return c.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
    finally:
        c.close()

def _soupe(reponse):
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')

def _message(reponse):
    bloc = _soupe(reponse).select_one('[data-testid="copro-erreur"]')
    return ' '.join(bloc.get_text(' ').split()).replace('\xa0', ' ').replace('\u202f', ' ')

def _portes(ids):
    """Documentation retirée de la version publique."""
    lot = ids['lot']
    return {
        'paiement': ('/copro/creer/paiement', {'id_lot': lot, 'date_paiement': '2025-01-05', 'montant_centimes': '1000,00'},
                     'copro_paiements', 'Un paiement identique est déjà enregistré (05/01/2025, 1 000,00 €).'),
        'appel': ('/copro/creer/appel', {'id_lot': lot, 'id_exercice': ids['exo'], 'rang': '1',
                                         'date_exigibilite': '2025-01-05', 'total_annonce_centimes': '1000,00'},
                  'copro_appels', 'Un appel de fonds identique est déjà enregistré (05/01/2025, 1 000,00 €).'),
        'grille': (f'/copro/lot/{lot}/appel/nouveau?exercice={ids["exo"]}',
                   {'id_exercice': ids['exo'], 'rang': '1', 'date_exigibilite': '2025-01-05',
                    'total_annonce_centimes': '1000,00', f'cle_{ids["cG"]}': '1000,00'},
                   'copro_appels', 'Un appel de fonds identique est déjà enregistré (05/01/2025, 1 000,00 €).'),
        'releve': ('/copro/creer/releve', {'id_lot': lot, 'date_arrete': '2025-03-31', 'solde_annonce_centimes': '1000,00'},
                   'copro_releves', 'Un relevé identique est déjà enregistré (31/03/2025, 1 000,00 €).'),
        'releve_ecran': (f'/copro/lot/{lot}/releve/nouveau', {'date_arrete': '2025-03-31', 'solde_annonce_centimes': '1000,00'},
                         'copro_releves', 'Un relevé identique est déjà enregistré (31/03/2025, 1 000,00 €).'),
        'travaux': ('/copro/creer/travaux', {'id_copro': ids['copro'], 'date_ag': '2025-02-10', 'numero_resolution': '12',
                                             'objet': 'Toiture fictive', 'montant_vote_centimes': '1000,00',
                                             'id_cle': ids['cG']},
                    'copro_travaux', 'Des travaux identiques sont déjà enregistrés (10/02/2025, 1 000,00 €).'),
        'copropriete': ('/copro/creer/copropriete', {'nom': 'Seconde fictive', 'adresse': '2 rue Fictive',
                                                     'id_societe': SOC, 'mois_debut_exercice': '1'},
                        'copro_coproprietes', 'Une copropriété identique est déjà enregistrée (Seconde fictive).'),
    }

PORTES = ('paiement', 'appel', 'grille', 'releve', 'releve_ecran', 'travaux', 'copropriete')

@pytest.mark.parametrize('porte', PORTES)
def test_deux_envois_identiques_puis_avec_la_case(monde, porte):
    client, db, ids = monde
    adresse, champs, table, attendu = _portes(ids)[porte]
    avant = _nombre(db, table)
    premier = client.post(adresse, data=champs)
    assert premier.status_code == 302, premier.get_data(as_text=True)[:600]
    refus = client.post(adresse, data=champs)
    assert refus.status_code == 422
    assert attendu in _message(refus)
    assert _nombre(db, table) == avant + 1
    case = _soupe(refus).select(CASE)
    assert len(case) == 1
    assert 'C\'est bien une seconde opération : l\'enregistrer aussi' in ' '.join(_soupe(refus).get_text(' ').split())
    saisie = next(v for k, v in champs.items() if k in ('montant_centimes', 'total_annonce_centimes',
                                                         'solde_annonce_centimes', 'montant_vote_centimes', 'nom'))
    assert _soupe(refus).select(f'input[value="{saisie}"]'), 'la saisie est gardée'
    assert client.post(adresse, data={**champs, 'confirmer_identique': '1'}).status_code == 302
    assert _nombre(db, table) == avant + 2

@pytest.mark.parametrize('champ, autre', [('montant_centimes', '1000,01'), ('date_paiement', '2025-01-06')])
def test_un_centime_ou_un_jour_d_ecart_ne_refuse_rien(monde, champ, autre):
    client, db, ids = monde
    adresse, champs, table, _ = _portes(ids)['paiement']
    assert client.post(adresse, data=champs).status_code == 302
    assert client.post(adresse, data={**champs, champ: autre}).status_code == 302
    assert _nombre(db, table) == 2

def test_les_notes_et_le_debit_ne_font_pas_une_autre_saisie(monde):
    """Documentation retirée de la version publique."""
    client, db, ids = monde
    lot = ids['lot']
    libre = {'id_lot': lot, 'date_paiement': '2025-02-03', 'montant_centimes': '350,00'}
    assert client.post('/copro/creer/paiement', data=libre).status_code == 302
    avec_debit = client.post('/copro/creer/paiement', data={**libre, 'id_releve_bancaire': 'RB-1'})
    assert avec_debit.status_code == 302
    assert client.post('/copro/creer/paiement', data={**libre, 'notes': 'autre note'}).status_code == 422
    assert _nombre(db, 'copro_paiements') == 2

def test_des_lignes_differentes_font_un_autre_appel(monde):
    client, db, ids = monde
    adresse, champs, table, _ = _portes(ids)['grille']
    assert client.post(adresse, data=champs).status_code == 302
    autres = {k: v for k, v in champs.items() if k != f'cle_{ids["cG"]}'}
    autres[f'cle_{ids["cA"]}'] = '1000,00'
    assert client.post(adresse, data=autres).status_code == 302
    assert _nombre(db, table) == 2

def test_la_case_du_total_et_celle_du_doublon_se_cumulent(monde):
    client, db, ids = monde
    adresse, champs, table, _ = _portes(ids)['grille']
    champs = {**champs, 'total_annonce_centimes': '1200,00'}
    total = {**champs, 'total_confirme': '100000:120000'}
    assert client.post(adresse, data=champs).status_code == 422
    assert client.post(adresse, data=total).status_code == 302
    refus = client.post(adresse, data=total)
    assert refus.status_code == 422
    assert _soupe(refus).select_one('input[name="total_confirme"]')['value'] == '100000:120000'
    assert client.post(adresse, data={**total, 'confirmer_identique': '1'}).status_code == 302
    assert _nombre(db, table) == 2

def test_la_case_n_existe_pas_avant_le_refus(monde):
    client, _, ids = monde
    for adresse in ('/copro/', f'/copro/{ids["copro"]}', f'/copro/lot/{ids["lot"]}',
                    f'/copro/lot/{ids["lot"]}/releve/nouveau', f'/copro/lot/{ids["lot"]}/appel/nouveau?exercice={ids["exo"]}'):
        page = client.get(adresse)
        assert page.status_code == 200
        assert not _soupe(page).select(CASE), adresse

def test_modifier_un_objet_existant_n_est_jamais_concerne(monde):
    client, db, ids = monde
    adresse, champs, table, _ = _portes(ids)['paiement']
    assert client.post(adresse, data=champs).status_code == 302
    assert client.post(adresse, data={**champs, 'date_paiement': '2025-01-06'}).status_code == 302
    c = ouvrir(db)
    second = c.execute("SELECT id_paiement FROM copro_paiements WHERE date_paiement='2025-01-06'").fetchone()[0]
    c.close()
    reponse = client.post(f'/copro/paiement/{second}/modifier',
                          data={'date_paiement': '2025-01-05', 'montant_centimes': '1000,00'})
    assert reponse.status_code == 302, reponse.get_data(as_text=True)[:600]
    assert _nombre(db, table) == 2
