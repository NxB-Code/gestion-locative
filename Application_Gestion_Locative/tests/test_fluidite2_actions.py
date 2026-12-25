"""Documentation retirée de la version publique."""
import re

import pytest

from services import a_traiter

_ACTION = {
    'id_societe': '',
    'params': {'id_bien': 'bien_plein', 'detail': {'rang': 1}},
    'titre': 'Fictive',
}

@pytest.fixture
def calculs(monkeypatch):
    """Documentation retirée de la version publique."""
    liste = []
    vraie = a_traiter._actions_depuis_alertes

    def espion(id_societe, indexes):
        liste.append(id_societe)
        return vraie(id_societe, indexes)

    monkeypatch.setattr(a_traiter, '_actions_depuis_alertes', espion)
    return liste

@pytest.mark.parametrize('adresse, societe', [
    ('/aujourdhui', None),
    ('/aujourdhui?id_societe=soc_test', 'soc_test'),
])
def test_la_synthese_calcule_la_liste_une_seule_fois(app_test, db_avec_locataire, calculs, adresse, societe):
    from services.taches_a_faire import get_taches_a_faire

    with app_test.application.app_context():
        attendu = len(get_taches_a_faire(id_societe=societe))
    del calculs[:]

    reponse = app_test.get(adresse)
    assert reponse.status_code == 200
    assert calculs == [societe]

    bloc = reponse.get_data(as_text=True).split('data-testid="accueil-a-faire-total"', 1)[1]
    assert int(re.search(r'<strong>(\d+)</strong>', bloc).group(1)) == attendu

def test_modifier_la_premiere_liste_ne_change_pas_la_seconde(app_test, monkeypatch):
    appels = []

    def source(id_societe, indexes):
        appels.append(id_societe)
        return [dict(_ACTION, params={'id_bien': 'bien_plein', 'detail': {'rang': 1}})]

    for nom in ('_actions_depuis_saisie_guidee', '_actions_depuis_comptabilite',
                '_actions_depuis_pre_comptabilite'):
        monkeypatch.setattr(a_traiter, nom, lambda *a, **k: [])
    monkeypatch.setattr(a_traiter, '_actions_depuis_alertes', source)
    for nom in ('filtrer_actions_par_mode_suivi', 'dedoublonner_actions'):
        monkeypatch.setattr(a_traiter, nom, lambda actions: list(actions))
    monkeypatch.setattr(a_traiter, 'regrouper_pieces_sans_echeance', lambda actions, annee: list(actions))

    with app_test.application.test_request_context('/aujourdhui'):
        premiere = a_traiter.construire_actions_a_traiter()
        premiere[0]['titre'] = 'modifié'
        premiere[0]['params']['detail']['rang'] = 9
        premiere.append({})
        seconde = a_traiter.construire_actions_a_traiter()
        seconde[0]['params']['id_bien'] = 'autre'
        troisieme = a_traiter.construire_actions_a_traiter()

    assert appels == [None]
    assert troisieme == [_ACTION]

def test_deux_requetes_font_deux_calculs(app_test, calculs):
    application = app_test.application
    with application.app_context():
        for _ in range(2):
            with application.test_request_context('/aujourdhui'):
                a_traiter.construire_actions_a_traiter()
                a_traiter.construire_actions_a_traiter()
    assert len(calculs) == 2

def test_un_calcul_qui_echoue_n_est_pas_garde(app_test, monkeypatch):
    appels = []

    def source(id_societe, indexes):
        appels.append(id_societe)
        if len(appels) == 1:
            raise RuntimeError('source fictive indisponible')
        return []

    monkeypatch.setattr(a_traiter, '_actions_depuis_alertes', source)

    with app_test.application.test_request_context('/aujourdhui'):
        with pytest.raises(RuntimeError):
            a_traiter.construire_actions_a_traiter()
        a_traiter.construire_actions_a_traiter()
        a_traiter.construire_actions_a_traiter()
    assert len(appels) == 2
