# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re
import sqlite3

import pytest

from tests.test_arborescence_saisie_lot_b import Formulaire, contexte, refs  # noqa: F401
from tests.test_couverture_navigation import _seed_bien, _seed_societe
from tests.test_mission_aujourdhui_v2_carte_pastilles import (
    _action,
    _article_bien,
    _patch_actions_vue_ensemble,
    _seed_carte_pastilles,
)

_ALERTE = re.compile(
    r'<div class="alert alert-(\w+) alert-dismissible[^"]*"[^>]*>(.*?)</div>', re.S)
_BLOC_COUVERTURE = re.compile(
    r'<div class="un-couverture" data-testid="navigation-couverture">(.*?)</div>', re.S)

def _alertes(html):
    import html as _h
    return [_h.unescape(corps) for _, corps in _ALERTE.findall(html)]

def _bloc_couverture(html):
    m = _BLOC_COUVERTURE.search(html)
    return m.group(1) if m else None

def _semer(db_test, cas):
    with sqlite3.connect(db_test) as conn:
        if cas == 'partiel':
            _seed_societe(conn, 'SOC-D1', 'suivi_bancaire')
            _seed_bien(conn, 'B-D1-BANQUE', 'SOC-D1')
            _seed_bien(conn, 'B-D1-LOCATIF', 'SOC-D1', mode_override='suivi_locatif_limite')
        elif cas == 'hors_perimetre':
            _seed_societe(conn, 'SOC-D1', 'suivi_patrimonial_veille')
            _seed_bien(conn, 'B-D1-PATRIM', 'SOC-D1')
        else:
            _seed_societe(conn, 'SOC-D1', 'suivi_complet')
            _seed_bien(conn, 'B-D1-COMPLET', 'SOC-D1')

@pytest.mark.parametrize('cas,statut,domaines', [
    ('partiel', 'partiel', ('locatif', 'bancaire')),
    ('hors_perimetre', 'hors_perimetre', ('locatif', 'bancaire')),
], ids=['partiel', 'hors_perimetre'])
def test_d1_bandeau_couverture_affiche_chaque_domaine_et_corriger_mene_au_geste(
        app_test, db_test, cas, statut, domaines):
    _semer(db_test, cas)
    html = app_test.get('/parametres/hub').get_data(as_text=True)
    bloc = _bloc_couverture(html)
    assert bloc, f"cas {cas} : aucun bandeau de couverture dans le cadre unifie."
    for domaine in domaines:
        assert (f'data-testid="nav-couverture-{domaine}"' in bloc
                and f'data-nav-domain="{domaine}" data-nav-statut="{statut}"' in bloc), (
            f"cas {cas} : le domaine {domaine} n'est pas signale « {statut} » "
            f"dans le bloc. Bloc : {bloc.strip()[:300]}")
    lien = re.search(r'<a class="un-couverture-corriger" href="([^"]+)"', bloc)
    assert lien, "le bandeau n'offre aucun lien « corriger »."

    page = app_test.get(lien.group(1))
    assert page.status_code == 200
    corps = page.get_data(as_text=True)
    assert 'name="confirmation_perimetre_suivi"' in corps
    assert re.search(r'name="mode_bien_B-D1-[A-Z]+"', corps), (
        "l'ecran du lien « corriger » ne permet pas de regler le mode d'un bien.")

def test_d1_temoin_couverture_complete_aucun_bandeau(app_test, db_test):
    _semer(db_test, 'complet')
    html = app_test.get('/parametres/hub').get_data(as_text=True)
    assert _bloc_couverture(html) is None
    assert 'navigation-couverture' not in html
    assert 'nav-couverture-' not in html

def test_d1_le_geste_du_lien_corriger_leve_le_bandeau(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 'partiel')
    html = app_test.get('/parametres/hub').get_data(as_text=True)
    assert _bloc_couverture(html)
    href = re.search(r'<a class="un-couverture-corriger" href="([^"]+)"', _bloc_couverture(html)).group(1)
    reponse = app_test.post(href, data={
        'confirmation_perimetre_suivi': '1',
        'mode_societe_SOC-D1': 'suivi_complet',
        'mode_bien_B-D1-LOCATIF': '',
    }, follow_redirects=True)
    assert reponse.status_code == 200
    apres = app_test.get('/parametres/hub').get_data(as_text=True)
    assert _bloc_couverture(apres) is None, (
        "le geste prescrit par « corriger » n'a pas leve le bandeau.")

def test_d2_refus_de_rattachement_rien_n_est_preselectionne(app_test, refs):  # noqa: F811
    with app_test.session_transaction() as sess:
        sess['id_societe'] = refs['limite']['societe']
    page = app_test.get('/biens/ajouter', query_string={
        **contexte(), 'id_societe': 'ui_soc_complete'})
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert any('Rattachement indisponible' in a for a in _alertes(html)), (
        "le refus n'est pas explique DANS un bandeau d'alerte.")
    assert not Formulaire(html).selections.get('id_societe'), (
        "la societe refusee est quand meme presselectionnee.")

def test_d2_temoin_meme_societe_presselection_sans_refus(app_test, refs):  # noqa: F811
    with app_test.session_transaction() as sess:
        sess['id_societe'] = refs['complete']['societe']
    page = app_test.get('/biens/ajouter', query_string={
        **contexte(), 'id_societe': 'ui_soc_complete'})
    html = page.get_data(as_text=True)
    assert Formulaire(html).selections.get('id_societe') == 'ui_soc_complete'
    assert not any('Rattachement indisponible' in a for a in _alertes(html))

def test_d2_temoin_lien_simple_sans_carte_presselectionne(app_test, refs):  # noqa: F811
    """Documentation retirée de la version publique."""
    html = app_test.get('/biens/ajouter', query_string={
        'id_societe': 'ui_soc_complete'}).get_data(as_text=True)
    assert Formulaire(html).selections.get('id_societe') == 'ui_soc_complete'
    assert not any('Rattachement indisponible' in a for a in _alertes(html))

def test_d3_bien_archive_ecarte_avec_message_dans_le_bandeau(app_test, refs):  # noqa: F811
    page = app_test.get('/depenses/ajouter', query_string={
        **contexte(), 'id_societe': 'ui_soc_complete', 'id_bien': 'B-ARCHIVE'})
    html = page.get_data(as_text=True)
    assert any("Le bien n'est pas disponible dans la société choisie" in a
               for a in _alertes(html)), "le bien ecarte n'est pas explique."
    assert not Formulaire(html).selections.get('id_bien')

def test_d3_bien_archive_sans_origine_carte_aussi_explique(app_test, refs):  # noqa: F811
    """Documentation retirée de la version publique."""
    page = app_test.get('/depenses/ajouter', query_string={
        'id_societe': 'ui_soc_complete', 'id_bien': 'B-ARCHIVE'})
    assert any("Le bien n'est pas disponible" in a
               for a in _alertes(page.get_data(as_text=True)))

def test_d3_temoin_bien_valide_presselectionne_sans_message(app_test, refs):  # noqa: F811
    page = app_test.get('/depenses/ajouter', query_string={
        **contexte(), 'id_societe': 'ui_soc_complete', 'id_bien': 'B-VACANT'})
    html = page.get_data(as_text=True)
    assert Formulaire(html).selections.get('id_bien') == 'B-VACANT'
    assert not any("n'est pas disponible" in a for a in _alertes(html))

def test_d5_bandeau_ia_absent_tant_que_la_lecture_est_eteinte(app_test, db_test):
    """Documentation retirée de la version publique."""
    page = app_test.get('/parametres/hub')
    html = page.get_data(as_text=True)
    assert page.status_code == 200 and '</body>' in html
    assert 'id="bandeau-ia-statut"' not in html and 'bandeau_ia_statut.js' not in html

def test_d5_bandeau_ia_present_dans_la_page_rendue_et_masque_par_defaut(app_test, db_test, monkeypatch):
    from services import lecture_ia
    monkeypatch.setattr(lecture_ia, 'lecture_ia_active', lambda: True)
    html = app_test.get('/parametres/hub').get_data(as_text=True)
    ouvrant = re.search(r'<div id="bandeau-ia-statut"[^>]*>', html, re.S)
    assert ouvrant, "le bandeau d'etat IA n'est plus rendu dans le cadre."

    assert 'display:none' in ouvrant.group(0).replace(' ', '')
    assert '/static/js/bandeau_ia_statut.js' in html
    assert app_test.get('/static/js/bandeau_ia_statut.js').status_code == 200

@pytest.mark.parametrize('nb,attendu', [
    (0, None), (1, '1 action à traiter'), (2, '2 actions à traiter'),
], ids=['zero', 'un', 'deux'])
def test_d6_compteur_d_actions_accord(app_test, db_test, monkeypatch, nb, attendu):
    import database
    import db.core as db_core

    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(database, 'DB_PATH', db_test)
    _seed_carte_pastilles(db_test)
    actions = [_action(f'd6-{i}', f'Action {i}', 'P1', id_societe='soc_a',
                       id_bien='bien_rouge', lien=f'/flux/d6-{i}') for i in range(nb)]
    _patch_actions_vue_ensemble(monkeypatch, actions)
    body = app_test.get('/cartographie-patrimoine').get_data(as_text=True)
    article = _article_bien(body, 'bien_rouge')
    resume = re.findall(r'<summary>(.*?)</summary>', article)
    if attendu is None:
        assert resume == [], "aucun resume d'actions ne doit s'afficher a 0."
    else:
        assert resume == [attendu]
