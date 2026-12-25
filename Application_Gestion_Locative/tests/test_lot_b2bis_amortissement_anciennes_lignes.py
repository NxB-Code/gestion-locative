"""Documentation retirée de la version publique."""
from datetime import date

import pytest
from bs4 import BeautifulSoup

import database as db
from db.fiscal.amortissements import (
    initialiser_amortissements_bien, preparer_initialisation_amortissements,
)
from tests.test_lot_b2_amortissement_par_travaux import (
    BIEN, _ancienne, _lignes, _semer, _travaux,
)

AUTRE = 'B-AUTRE'
ECART = 'déjà existant — écart avec la fiche travaux'

CETTE_ANNEE = f'{date.today().year}-01-15'

def _statuts():
    return {l['id_source']: l['statut']
            for l in preparer_initialisation_amortissements(BIEN)['lignes']
            if 'id_source' in l}

def _autre_bien():
    db.execute("INSERT INTO biens (id_bien,id_societe,valeur_achat,date_acquisition,surface_m2) "
               "VALUES (?,?,0,'2020-01-01',50)", (AUTRE, 'S-B2'))

def test_ancien_format_travaux_id_reconnu_sans_question(db_test):
    """Documentation retirée de la version publique."""
    _semer([('TRV-9', None, 300000, '2025-03-15', 10),
            ('TRV-8', 'Rénovation', 100000, '2025-03-15', 10)])
    _ancienne('Travaux TRV-9', valeur=999)
    assert _statuts() == {'TRV-9': 'déjà existant — écart avec la fiche travaux',
                          'TRV-8': 'à créer'}
    assert initialiser_amortissements_bien(BIEN)['crees'] == 1
    assert len(_lignes()) == 2

@pytest.mark.parametrize('montant_ligne, attendu', [
    pytest.param(1000000, 'déjà existant (ancien libellé)', id='meme_montant'),
    pytest.param(900000, 'à vérifier', id='montant_different'),
])
def test_ancienne_meme_type_et_montant_reconnue_sinon_a_verifier(db_test, montant_ligne, attendu):
    """Documentation retirée de la version publique."""
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10)])
    _ancienne('Rénovation', valeur=montant_ligne)
    assert _statuts() == {'TRV-1': attendu}
    res = initialiser_amortissements_bien(BIEN)
    assert res['crees'] == 0
    assert [l[0] for l in _lignes()] == ['Rénovation']

def test_ancienne_ambigue_deux_travaux_meme_type_et_montant(db_test):
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10),
            ('TRV-2', 'Rénovation', 1000000, '2026-06-01', 10)])
    _ancienne('Rénovation', valeur=1000000)
    assert _statuts() == {'TRV-1': 'à vérifier', 'TRV-2': 'à vérifier'}

def test_ancienne_ligne_d_un_travaux_deja_pourvu_reste_a_verifier(db_test):
    """Documentation retirée de la version publique."""
    _semer([('TRV-9', None, 300000, '2025-03-15', 10)])
    initialiser_amortissements_bien(BIEN)
    _ancienne('Travaux TRV-9', valeur=300000)
    _travaux('TRV-8', 'Rénovation', 100000, '2026-01-01', 10)
    assert _statuts() == {'TRV-9': 'déjà existant', 'TRV-8': 'à vérifier'}

def test_ancienne_reconnue_puis_second_travaux_de_montant_different_cree(db_test):
    """Documentation retirée de la version publique."""
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10),
            ('TRV-2', 'Rénovation', 500000, '2026-06-01', 5)])
    _ancienne('Rénovation', valeur=1000000)
    assert _statuts() == {'TRV-1': 'déjà existant (ancien libellé)', 'TRV-2': 'à créer'}
    assert initialiser_amortissements_bien(BIEN)['crees'] == 1

def test_changement_de_type_ne_contourne_plus_a_verifier(db_test):
    """Documentation retirée de la version publique."""
    _semer([('TRV-1', 'Toiture', 1000000, '2025-03-15', 10)])
    _ancienne('Rénovation', valeur=900000)
    assert _statuts() == {'TRV-1': 'à vérifier'}
    assert initialiser_amortissements_bien(BIEN)['crees'] == 0

def test_ligne_d_un_autre_bien_ne_bloque_jamais(db_test):
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10)])
    _autre_bien()
    _ancienne('Rénovation', valeur=700000, id_amort='AMORT-AUTRE', bien=AUTRE)
    assert _statuts() == {'TRV-1': 'à créer'}
    assert initialiser_amortissements_bien(BIEN)['crees'] == 1

def test_lignes_bati_et_mobilier_ne_sont_pas_des_anciennes_lignes(db_test):
    """Documentation retirée de la version publique."""
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10)], achat=10000000)
    db.execute("UPDATE biens SET valeur_mobilier=200000 WHERE id_bien=?", (BIEN,))
    assert initialiser_amortissements_bien(BIEN)['crees'] == 3
    _travaux('TRV-2', 'Toiture', 300000, '2026-01-01', 10)
    assert _statuts() == {'TRV-1': 'déjà existant', 'TRV-2': 'à créer'}

def test_priorite_deja_existant_sur_a_verifier(db_test):
    """Documentation retirée de la version publique."""
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10)])
    initialiser_amortissements_bien(BIEN)
    _ancienne('Rénovation', valeur=700000)
    _travaux('TRV-2', 'Toiture', 300000, '2026-01-01', 10)
    assert _statuts() == {'TRV-1': 'déjà existant', 'TRV-2': 'à vérifier'}

@pytest.mark.parametrize('ancienne', [
    pytest.param(True, id='avec_ancienne_ligne'),
    pytest.param(False, id='temoin_sans_ancienne_ligne'),
])
def test_date_invalide_sur_ligne_a_verifier_ne_bloque_pas_les_autres(db_test, ancienne):
    """Documentation retirée de la version publique."""
    _semer([('TRV-1', 'Rénovation', 1000000, 'pas-une-date', 10)], achat=10000000)
    if ancienne:
        _ancienne('Rénovation', valeur=700000)
    apercu = preparer_initialisation_amortissements(BIEN)
    res = initialiser_amortissements_bien(BIEN)
    assert apercu['erreurs'] == []
    assert res['crees'] == 1
    ligne = next(l for l in apercu['lignes'] if l.get('id_source') == 'TRV-1')
    assert ligne['statut'] == 'à vérifier' and ligne['cause'] == 'date_fin'
    assert 'date de fin' in ligne['message'].lower() and 'invalide' in ligne['message']

def test_identifiants_qui_se_terminent_l_un_comme_l_autre(db_test):
    """Documentation retirée de la version publique."""
    _semer([('X(1', 'Rénovation', 700000, '2025-03-15', 10)])
    initialiser_amortissements_bien(BIEN)
    _travaux('1', 'Toiture', 300000, '2025-03-15', 10)
    assert _statuts() == {'X(1': 'déjà existant', '1': 'à créer'}

def test_ligne_orpheline_de_x1_n_est_pas_attribuee_a_1(db_test):
    """Documentation retirée de la version publique."""
    _semer([('X(1', 'Rénovation', 700000, '2025-03-15', 10)])
    initialiser_amortissements_bien(BIEN)
    db.execute("DELETE FROM travaux WHERE id_travaux='X(1'")
    _travaux('1', 'Toiture', 300000, '2025-03-15', 10)
    assert _statuts() == {'1': 'à vérifier'}

def test_identifiant_cite_dans_le_type_mais_pas_en_fin_de_libelle(db_test):
    """Documentation retirée de la version publique."""
    _semer([('T5', 'Peinture (TRV-100) bis', 700000, '2025-03-15', 10)])
    initialiser_amortissements_bien(BIEN)
    _travaux('TRV-100', 'Toiture', 300000, '2025-03-15', 10)
    assert _statuts() == {'T5': 'déjà existant', 'TRV-100': 'à créer'}

def test_le_plus_long_identifiant_l_emporte(db_test):
    """Documentation retirée de la version publique."""
    _semer([('A (B', 'Rénovation', 700000, '2025-03-15', 10)])
    initialiser_amortissements_bien(BIEN)
    _travaux('B', 'Toiture', 300000, '2025-03-15', 10)
    assert _statuts() == {'A (B': 'déjà existant', 'B': 'à créer'}

@pytest.mark.parametrize('debut, fin, attendu, attendu_fr', [
    pytest.param('2025-01-10', '2025-03-15', '2025-03-15', '15/03/2025', id='fin_prime'),
])
def test_date_retenue_du_travaux(db_test, debut, fin, attendu, attendu_fr):
    _semer([('TRV-1', 'Rénovation', 700000, fin, 10)])
    db.execute("UPDATE travaux SET date_debut=? WHERE id_travaux='TRV-1'", (debut,))
    ligne = preparer_initialisation_amortissements(BIEN)['lignes'][0]
    assert ligne['date_debut'] == attendu
    assert attendu_fr in ligne['libelle']
    initialiser_amortissements_bien(BIEN)
    [(libelle, _, _, date_debut)] = _lignes()
    assert date_debut == attendu and attendu_fr in libelle

@pytest.mark.parametrize('champ, sql, args', [
    pytest.param('montant', "UPDATE travaux SET montant_ttc=1200000 WHERE id_travaux='TRV-1'",
                 (), id='montant_seul'),
    pytest.param('date', "UPDATE travaux SET date_debut=?, date_fin=? WHERE id_travaux='TRV-1'",
                 ('2026-09-01', '2026-09-01'), id='date_seule'),
])
def test_ecart_fiche_travaux_montre_les_valeurs_enregistrees(db_test, champ, sql, args):
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10)])
    initialiser_amortissements_bien(BIEN)
    db.execute(sql, args)
    avant = _lignes()
    ligne = preparer_initialisation_amortissements(BIEN)['lignes'][0]
    assert ligne['statut'] == ECART

    assert (ligne['valeur_origine'], ligne['date_debut']) == (1000000, '2025-03-15')
    message = ligne['message'].replace(' ', ' ')
    assert '10 000,00 €' in message and '15/03/2025' in message
    if champ == 'montant':
        assert '12 000,00 €' in message
    else:
        assert '01/09/2026' in message
    assert initialiser_amortissements_bien(BIEN)['crees'] == 0
    assert _lignes() == avant

def test_sans_ecart_statut_simple_et_sans_message(db_test):
    """Documentation retirée de la version publique."""
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10)])
    initialiser_amortissements_bien(BIEN)
    ligne = preparer_initialisation_amortissements(BIEN)['lignes'][0]
    assert ligne['statut'] == 'déjà existant'
    assert 'message' not in ligne

@pytest.fixture
def client(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    monkeypatch.setitem(flask_app_module.app.config, 'WTF_CSRF_ENABLED', True)
    return app_test

def _page(client):
    reponse = client.get(f'/biens/{BIEN}/amortissement')
    assert reponse.status_code == 200
    return BeautifulSoup(reponse.text, 'html.parser')

def _champs(formulaire):
    return {c['name']: c.get('value', '') for c in formulaire.select('input[name]')}

def _form_init(page):
    return page.select_one('form[action$="/amortissement/init"]')

def _formulaires_suppression(page):
    return page.select('form[action*="/supprimer-ancienne"]')

def _poster_init(client):
    f = _form_init(_page(client))
    return client.post(f['action'], data=_champs(f), follow_redirects=True)

def _alertes(reponse, categorie):
    page = BeautifulSoup(reponse.text, 'html.parser')
    return [a.get_text(' ', strip=True) for a in page.select(f'div.alert-{categorie}')]

def test_creation_partielle_avec_a_verifier_est_un_avertissement(client, db_test):
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10)], achat=10000000)
    _ancienne('Rénovation', valeur=700000)
    reponse = _poster_init(client)
    assert len(_lignes()) == 2
    avertissements = _alertes(reponse, 'warning')
    assert len(avertissements) == 1 and '1 ligne(s)' in avertissements[0]
    assert '1 travaux à vérifier' in avertissements[0]
    assert _alertes(reponse, 'success') == []

def test_rien_cree_a_cause_de_a_verifier_ne_dit_pas_que_tout_existe(client, db_test):
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10)])
    _ancienne('Rénovation', valeur=700000)
    res = initialiser_amortissements_bien(BIEN)
    assert (res['crees'], res['a_verifier'], res['categorie']) == (0, 1, 'warning')
    assert "existent déjà" not in res['message']
    assert 'Supprimer cette ancienne ligne' in res['message']
    reponse = _poster_init(client)
    assert len(_alertes(reponse, 'warning')) == 1
    assert _alertes(reponse, 'info') == [] and _alertes(reponse, 'success') == []

def test_tout_existe_deja_reste_une_information(client, db_test):
    """Documentation retirée de la version publique."""
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10)])
    initialiser_amortissements_bien(BIEN)
    reponse = _poster_init(client)
    infos = _alertes(reponse, 'info')
    assert len(infos) == 1 and "existent déjà" in infos[0]
    assert _alertes(reponse, 'warning') == []

def test_creation_complete_est_un_succes(client, db_test):
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10)])
    reponse = _poster_init(client)
    assert len(_alertes(reponse, 'success')) == 1
    assert _alertes(reponse, 'warning') == []

def _journal(type_action):
    return db.fetchall("SELECT * FROM journal_audit WHERE type_action=? AND entite_id=?",
                       (type_action, BIEN))

def test_geste_supprimer_ancienne_ligne_puis_reinitialisation(client, db_test):
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10),
            ('TRV-2', 'Rénovation', 500000, '2026-06-01', 5)])
    _ancienne('Rénovation', valeur=700000, debut=CETTE_ANNEE)
    page = _page(client)

    assert page.select_one('#amort-anciennes-lignes') is not None
    formulaires = _formulaires_suppression(page)
    assert len(formulaires) == 1
    assert 'Supprimer cette ancienne ligne' in formulaires[0].get_text()
    champs = _champs(formulaires[0])
    action = formulaires[0]['action']

    sans_jeton = {k: v for k, v in champs.items() if k != 'csrf_token'}
    assert client.post(action, data=sans_jeton).status_code == 400
    assert len(_lignes()) == 1 and _journal('suppression_ancienne_ligne_amortissement') == []

    reponse = client.post(action, data=champs, follow_redirects=True)
    assert _lignes() == []
    assert len(_alertes(reponse, 'success')) == 1
    journal = _journal('suppression_ancienne_ligne_amortissement')
    assert len(journal) == 1 and 'AMORT-OLD' in journal[0]['detail_avant']

    assert _statuts() == {'TRV-1': 'à créer', 'TRV-2': 'à créer'}
    _poster_init(client)
    assert sorted(l[1] for l in _lignes()) == [500000, 1000000]
    assert all('(TRV-' in l[0] for l in _lignes())

def test_geste_refuse_si_deja_amorti_motif_dit_et_rien_supprime(client, db_test):
    """Documentation retirée de la version publique."""
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10)])
    _ancienne('Rénovation', valeur=700000, cumul=1, id_amort='AMORT-UTILISEE')
    _ancienne('Toiture', valeur=600000, cumul=0, id_amort='AMORT-VIERGE', debut=CETTE_ANNEE)
    page = _page(client)
    formulaires = _formulaires_suppression(page)
    assert [f['action'].split('/')[-2] for f in formulaires] == ['AMORT-VIERGE']
    texte = page.select_one('#amort-anciennes-lignes').get_text(' ', strip=True)
    assert 'déjà amorti' in texte and 'phase C' in texte

    champs = _champs(formulaires[0])
    url_utilisee = formulaires[0]['action'].replace('AMORT-VIERGE', 'AMORT-UTILISEE')
    reponse = client.post(url_utilisee, data=champs, follow_redirects=True)
    assert {l[0] for l in _lignes()} == {'Rénovation', 'Toiture'}
    avertissements = _alertes(reponse, 'warning')
    assert len(avertissements) == 1 and 'conservée' in avertissements[0]
    assert 'déjà amorti' in avertissements[0]
    assert _journal('suppression_ancienne_ligne_amortissement') == []

    client.post(formulaires[0]['action'], data=champs)
    assert [l[0] for l in _lignes()] == ['Rénovation']
    assert len(_journal('suppression_ancienne_ligne_amortissement')) == 1

def test_geste_ne_supprime_que_les_anciennes_lignes_de_ce_bien(client, db_test):
    """Documentation retirée de la version publique."""
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10)])
    initialiser_amortissements_bien(BIEN)
    id_propre = db.fetchall("SELECT id_amort FROM amortissements WHERE id_bien=?",
                            (BIEN,))[0]['id_amort']
    _autre_bien()
    _ancienne('Rénovation', valeur=700000, id_amort='AMORT-AUTRE', bien=AUTRE)
    f = _form_init(_page(client))
    champs = _champs(f)
    avant = db.fetchall("SELECT id_amort FROM amortissements ORDER BY id_amort")
    for cible in (id_propre, 'AMORT-AUTRE', 'AMORT-INCONNU'):
        url = f'/biens/{BIEN}/amortissement/{cible}/supprimer-ancienne'
        reponse = client.post(url, data=champs, follow_redirects=True)
        assert len(_alertes(reponse, 'warning')) == 1
    assert db.fetchall("SELECT id_amort FROM amortissements ORDER BY id_amort") == avant
    assert _journal('suppression_ancienne_ligne_amortissement') == []

    assert client.post('/biens/B-INCONNU/amortissement/AMORT-AUTRE/supprimer-ancienne',
                       data=champs).status_code == 404

@pytest.mark.parametrize('annees_avant, supprimable', [(0, True), (1, False), (2, False)],
                         ids=['annee_en_cours', 'un_an_avant', 'deux_ans_avant'])
def test_deja_amorti_reconstitue_meme_si_la_colonne_reste_a_zero(db_test, annees_avant, supprimable):
    """Documentation retirée de la version publique."""
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10)])
    _ancienne('Rénovation', valeur=700000, cumul=0, id_amort='AMORT-X',
              debut=f'{date.today().year - annees_avant}-01-15')
    apercu = preparer_initialisation_amortissements(BIEN)
    [ligne] = [a for a in apercu['anciennes_lignes'] if a['id_amort'] == 'AMORT-X']
    assert ligne['supprimable'] is supprimable
    assert (ligne['cumul_amorti'] == 0) is supprimable
