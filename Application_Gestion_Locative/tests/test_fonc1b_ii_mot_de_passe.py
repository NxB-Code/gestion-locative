"""Documentation retirée de la version publique."""
import pytest

from tests.aides_neutres_c1d2 import _param, _poser, _texte

ANCIEN = 'ancien-mdp-factice-f1b2'
NEUF = 'neuf-mdp-factice-f1b2'

@pytest.fixture
def ecran(app_test, db_test):
    for cle, valeur in {'smtp_host': 'smtp.example.test', 'smtp_port': '587', 'smtp_user': 'bailleur@example.test',
                        'smtp_mdp': ANCIEN, 'smtp_password': ANCIEN, 'smtp_from': 'bailleur@example.test',
                        'envoi_courriels_actif': '1'}.items():
        _poser(db_test, cle, valeur)
    return app_test

def _poster(client, **champs):
    base = {'smtp_host': 'smtp.example.test', 'smtp_port': '587', 'smtp_user': 'bailleur@example.test',
            'smtp_from': 'bailleur@example.test', 'smtp_mdp': ''}
    base.update(champs)
    return client.post('/parametres', data=base)

def _mdp_lu():
    from db.operations import get_parametres_smtp_bruts
    return get_parametres_smtp_bruts()['smtp_mdp']

def test_la_page_rendue_ne_contient_jamais_le_mot_de_passe(ecran):
    html = _texte(ecran.get('/parametres'))
    assert ANCIEN not in html
    assert 'name="smtp_mdp"' in html
    _poster(ecran, smtp_mdp=NEUF)
    html = _texte(ecran.get('/parametres'))
    assert NEUF not in html and ANCIEN not in html

def test_la_page_rendue_ne_contient_pas_non_plus_l_ancienne_cle(app_test, db_test):
    _poser(db_test, 'smtp_password', ANCIEN)
    assert ANCIEN not in _texte(app_test.get('/parametres'))

def test_le_champ_du_mot_de_passe_est_affiche_vide(ecran):
    from tests.aides_neutres_fonc1b_ii import _formulaire
    champs = _formulaire(_texte(ecran.get('/parametres'))).champs
    assert champs['smtp_mdp'] == ''

def test_poste_vide_le_mot_de_passe_est_garde(ecran, db_test):
    _poster(ecran, smtp_mdp='')
    assert _param(db_test, 'smtp_mdp') == ANCIEN and _param(db_test, 'smtp_password') == ANCIEN
    assert _mdp_lu() == ANCIEN

def test_poste_vide_garde_aussi_l_ancienne_cle_seule(app_test, db_test):
    _poser(db_test, 'smtp_password', ANCIEN)
    _poster(app_test, smtp_mdp='')
    assert _param(db_test, 'smtp_password') == ANCIEN and _mdp_lu() == ANCIEN

def test_poste_neuf_le_mot_de_passe_est_remplace(ecran, db_test):
    _poster(ecran, smtp_mdp=NEUF)
    assert _param(db_test, 'smtp_mdp') == NEUF
    assert _mdp_lu() == NEUF, 'l\'ancienne clé ne doit pas masquer le mot de passe neuf'

def test_case_effacer_efface_le_mot_de_passe(ecran, db_test):
    _poster(ecran, effacer_smtp_mdp='1')
    assert _param(db_test, 'smtp_mdp') == '' and _param(db_test, 'smtp_password') == ''
    assert _mdp_lu() == ''

def test_case_effacer_decochee_n_efface_rien(ecran, db_test):
    _poster(ecran)
    assert _mdp_lu() == ANCIEN

def test_les_phrases_arretees_sont_affichees(ecran):
    html = _texte(ecran.get('/parametres'))
    assert 'Laissez vide pour garder le mot de passe enregistré.' in html
    assert 'Effacer le mot de passe enregistré' in html

def test_enregistrer_les_autres_champs_garde_le_mot_de_passe(ecran, db_test):
    _poster(ecran, smtp_host='smtp2.example.test')
    assert _param(db_test, 'smtp_host') == 'smtp2.example.test'
    assert _mdp_lu() == ANCIEN
