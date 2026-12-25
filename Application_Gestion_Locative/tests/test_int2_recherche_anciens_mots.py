"""Documentation retirée de la version publique."""
from urllib.parse import urlsplit
import json
import re
import unicodedata

import pytest

AJAX = {'X-Requested-With': 'XMLHttpRequest'}

SIX = [
    ('compta_hub', 'Comptabilité', 'comptabilite.hub_comptabilite', '/comptabilite', 'Vue d’ensemble'),
    ('fiscal', 'Fiscalité', 'fiscal.fiscal_hub', '/fiscal/hub', 'Déclarations'),
    ('compta_balances', 'Balances reçues', 'comptabilite_import.balances_liste', '/comptabilite/balances', 'Balance'),
    ('compta_cloture', 'Liste de clôture', 'comptabilite_import.cloture_liste', '/comptabilite/cloture', 'Clôture'),
    ('tva_controle', 'Contrôle de la TVA', 'tva_controle.controle', '/tva/controle', 'TVA'),
    ('compta_controle', 'Contrôles comptables', 'comptabilite.comptabilite_controle_vue', '/comptabilite-controle', 'Vue comptable de contrôle'),
]
CLES_CATALOGUE = {'id', 'groupe', 'rubrique', 'libelle', 'endpoint', 'precision'}

def _sans_accents_majuscules(texte):
    decompose = unicodedata.normalize('NFD', texte)
    return ''.join(c for c in decompose if not unicodedata.combining(c)).upper()

def _chemin(app_test, endpoint):
    with app_test.application.test_request_context():
        return app_test.application.url_for(endpoint)

def _sans_barre(chemin):
    return chemin.rstrip('/') or '/'

def _suggestions(app_test, requete):
    reponse = app_test.get('/recherche', query_string={'q': requete}, headers=AJAX)
    assert reponse.status_code == 200
    return reponse.get_json()

def _identifiants_du_menu():
    import navigation
    return {lien[0] for _, _, liens in navigation.GROUPES for lien in liens}

def _requetes(mot):
    return [mot, _sans_accents_majuscules(mot)]

@pytest.mark.parametrize('variante', [0, 1], ids=['exacte', 'majuscules_sans_accents'])
@pytest.mark.parametrize('identifiant,mot,endpoint,chemin,neuf', SIX, ids=[s[0] for s in SIX])
def test_ancien_mot_du_menu_mene_encore_a_la_fonction(app_test, identifiant, mot, endpoint, chemin, neuf, variante):
    requete = _requetes(mot)[variante]
    suggestions = _suggestions(app_test, requete)
    assert suggestions, requete
    sortie = urlsplit(suggestions[0]['url']).path
    assert _sans_barre(sortie) == chemin, requete
    assert _sans_barre(_chemin(app_test, endpoint)) == chemin

@pytest.mark.parametrize('identifiant,mot,endpoint,chemin,neuf', SIX, ids=[s[0] for s in SIX])
def test_aucun_ancien_mot_n_est_affiche(app_test, identifiant, mot, endpoint, chemin, neuf):
    suggestion = _suggestions(app_test, mot)[0]

    assert suggestion['libelle'] == neuf and suggestion['libelle'] != mot
    assert mot not in (suggestion.get('contexte') or '')

    html = app_test.get('/recherche', query_string={'q': mot}).get_data(as_text=True)
    ancre = 'href="' + suggestion['url'].replace('&', '&amp;') + '"'
    assert ancre in html
    lien = re.search(re.escape(ancre) + r'[^>]*>(.*?)</a>', html, re.S).group(1)
    assert neuf in lien and mot not in lien

def test_le_menu_rendu_n_affiche_aucun_ancien_libelle_comme_libelle_de_lien(app_test):
    html = app_test.get('/cartographie-patrimoine').get_data(as_text=True)
    donnees = re.search(r'<script id="navigation-unifiee-data" type="application/json">(.*?)</script>', html, re.S)
    liens = [lien for groupe in json.loads(donnees.group(1)) for lien in groupe['liens']]
    libelles = {lien['libelle'] for lien in liens}
    assert len(liens) > 30 and 'Déclarations' in libelles
    for _, mot, _, _, _ in SIX:
        assert mot not in libelles, mot

def test_vue_d_ensemble_mene_d_abord_a_la_carte_et_garde_la_comptabilite_trouvable(app_test):
    suggestions = _suggestions(app_test, 'vue d ensemble')
    carte = _chemin(app_test, 'parametres.cartographie_patrimoine')
    compta = _sans_barre(_chemin(app_test, 'comptabilite.hub_comptabilite'))
    chemins = [_sans_barre(urlsplit(s['url']).path) for s in suggestions]
    assert chemins[0] == carte == '/cartographie-patrimoine'
    assert compta in chemins and chemins.index(compta) > 0

    from db.recherche import _items_navigation_recherche
    with app_test.application.test_request_context('/'):
        notes = {i['id']: i['score'] for i in _items_navigation_recherche('vue d ensemble', [])
                 if i['id'] in ('cartographie_patrimoine', 'compta_hub')}
    assert set(notes) == {'cartographie_patrimoine', 'compta_hub'}, notes
    assert notes['cartographie_patrimoine'] > notes['compta_hub'], notes

    assert _sans_barre(urlsplit(_suggestions(app_test, 'comptabilité')[0]['url']).path) == compta

def test_libelle_partage_a_une_destination_principale_declaree():
    import navigation
    from db.recherche import normaliser_libelle_navigation as normaliser
    assert navigation.DESTINATION_PRINCIPALE_PAR_LIBELLE == {'Vue d’ensemble': 'cartographie_patrimoine'}
    principales = {normaliser(libelle): ident for libelle, ident in navigation.DESTINATION_PRINCIPALE_PAR_LIBELLE.items()}
    ids_par_libelle = {}
    for _, _, liens in navigation.GROUPES:
        for lien in liens:
            ids_par_libelle.setdefault(normaliser(lien[1]), []).append(lien[0])
    partages = {libelle: ids for libelle, ids in ids_par_libelle.items() if len(ids) > 1}
    assert normaliser('Vue d’ensemble') in partages
    for libelle, ids in partages.items():
        principale = principales.get(libelle)
        assert principale in ids, libelle

def test_homonyme_a_apostrophe_droite_suit_la_meme_regle_que_la_carte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import navigation
    from db.recherche import _items_navigation_recherche, normaliser_libelle_navigation as normaliser
    assert normaliser("Vue d'ensemble") == normaliser('Vue d’ensemble')
    groupes = list(navigation.GROUPES)
    identifiant, titre, liens = groupes[0]
    groupes[0] = (identifiant, titre, (('vue_ensemble_droite_test', "Vue d'ensemble", 'dashboard.aujourdhui', 'Entrée fictive de test.'),) + liens)
    monkeypatch.setattr(navigation, 'GROUPES', tuple(groupes))
    with app_test.application.test_request_context('/'):
        notes = {i['id']: i['score'] for i in _items_navigation_recherche('vue d ensemble', [])}
    assert {'vue_ensemble_droite_test', 'cartographie_patrimoine', 'compta_hub'} <= set(notes), notes
    assert notes['vue_ensemble_droite_test'] < notes['cartographie_patrimoine'], notes
    chemins = [_sans_barre(urlsplit(s['url']).path) for s in _suggestions(app_test, 'vue d ensemble')]
    assert chemins[0] == '/cartographie-patrimoine'

def test_liste_en_dur_et_mots_de_recherche_ont_exactement_les_six_memes_entrees():
    import navigation
    assert len(SIX) == 6
    assert set(navigation.MOTS_RECHERCHE) == {s[0] for s in SIX}
    for identifiant, mot, _, _, _ in SIX:
        assert mot in navigation.MOTS_RECHERCHE[identifiant]
    existants = _identifiants_du_menu()
    assert set(navigation.MOTS_RECHERCHE) <= existants
    assert set(navigation.DESTINATION_PRINCIPALE_PAR_LIBELLE.values()) <= existants

def test_catalogue_navigation_ne_porte_aucune_cle_neuve(app_test):
    import navigation
    entrees = list(navigation.catalogue_navigation())
    assert entrees
    for entree in entrees:
        assert set(entree) == CLES_CATALOGUE, entree
