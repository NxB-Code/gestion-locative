"""Documentation retirée de la version publique."""
import re
import sqlite3

import database
from helpers import compacter_flashes

def _seed_journal(n):
    for i in range(1, n + 1):
        database.enregistrer_action(
            'modification', 'locataire', f'LOC-{i}', f'Action {i}')

def test_journal_audit_affiche_le_total_reel_non_plafonne(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_journal(220)
    resp = app_test.get('/journal')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'data-testid="journal-audit-total-reel"' in html
    assert '220' in html

    assert 'limite=500' in html
    assert 'limite=1000' in html

def test_journal_audit_limite_fonctionnelle_500_leve_le_plafond(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_journal(220)
    resp = app_test.get('/journal?limite=500')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'data-testid="journal-audit-total-reel"' in html
    assert '220' in html
    assert 'Élargir la limite' not in html

def test_journal_audit_sous_le_plafond_ne_propose_pas_le_controle_elargir(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_journal(5)
    resp = app_test.get('/journal')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'data-testid="journal-audit-total-reel"' in html
    assert 'limite=500' not in html

def test_journal_audit_pagination_conserve_limite_et_filtres(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_journal(220)
    resp = app_test.get('/journal?limite=500&entite_type=locataire')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    liens_page2 = re.findall(r'href="([^"]*page=2[^"]*)"', html)
    assert liens_page2, "aucun lien de pagination vers la page 2"
    assert any(
        'limite=500' in lien and 'entite_type=locataire' in lien
        for lien in liens_page2
    ), f"limite/filtre perdus dans les liens de pagination : {liens_page2}"

def test_journal_audit_derniere_page_atteint_les_entrees_les_plus_anciennes(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_journal(220)
    resp = app_test.get('/journal?page=5&limite=500')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200

    assert re.search(r'Action 1(?!\d)', html), \
        "l'entrée la plus ancienne (Action 1) est inaccessible"

    assert not re.search(r'Action 21(?!\d)', html)

def test_journal_audit_recherche_conserve_la_limite(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_journal(220)
    resp = app_test.get('/journal?limite=500')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert re.search(r'<input type="hidden" name="limite" value="500">', html), \
        "la barre de recherche ne conserve pas la limite élargie"

def test_journal_audit_champ_limite_sans_contraintes_bloquantes(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_journal(5)
    resp = app_test.get('/journal')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    champ = re.search(r'<input[^>]*name="limite"[^>]*>', html)
    assert champ, "champ limite introuvable"
    assert 'step="50"' not in champ.group(0)
    assert 'max=' not in champ.group(0)

def test_compacter_flashes_sous_le_seuil_reste_intact():
    """Documentation retirée de la version publique."""
    flashes = [('info', f'msg {i}') for i in range(10)]
    resultat = compacter_flashes(list(flashes))
    assert resultat == flashes
    assert len(resultat) == 10

def test_compacter_flashes_au_dela_du_seuil_compacte_avec_message_exact():
    """Documentation retirée de la version publique."""
    flashes = [('info', f'msg {i}') for i in range(60)]
    resultat = compacter_flashes(list(flashes))
    assert len(resultat) == 21
    categorie, message = resultat[0]
    assert categorie == 'info'
    assert '40' in message
    assert 'regroup' in message

    assert resultat[1:] == flashes[-20:]

def test_compacter_flashes_pile_au_seuil_ne_compacte_pas():
    """Documentation retirée de la version publique."""
    flashes = [('info', f'msg {i}') for i in range(50)]
    resultat = compacter_flashes(list(flashes))
    assert resultat == flashes

def test_compacter_flashes_liste_vide_ou_none_ne_plante_pas():
    assert compacter_flashes([]) == []
    assert compacter_flashes(None) is None

def test_filet_flash_compacte_60_flashs_empiles_dans_la_session(app_test):
    with app_test.session_transaction() as sess:
        sess['_flashes'] = [('info', f'msg {i}') for i in range(60)]
    resp = app_test.get('/route-inexistante-qa-f6b-warn11')
    assert resp.status_code == 404
    with app_test.session_transaction() as sess:
        flashes = sess.get('_flashes', [])
    assert len(flashes) == 21
    categorie, message = flashes[0]
    assert categorie == 'info'
    assert '40' in message
    assert 'regroup' in message
    assert flashes[1:] == [('info', f'msg {i}') for i in range(40, 60)]

def test_filet_flash_10_flashs_restent_intacts_apres_une_requete(app_test):
    with app_test.session_transaction() as sess:
        sess['_flashes'] = [('info', f'msg {i}') for i in range(10)]
    resp = app_test.get('/route-inexistante-qa-f6b-warn11')
    assert resp.status_code == 404
    with app_test.session_transaction() as sess:
        flashes = sess.get('_flashes', [])
    assert flashes == [('info', f'msg {i}') for i in range(10)]

def _seed_societe(db_path, id_societe='SOC-QAF6B'):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        (id_societe, 'SCI Test QA-F6b'),
    )
    conn.commit()
    conn.close()

def test_cave_et_terrain_presents_dans_le_select_du_formulaire_biens(app_test):
    resp = app_test.get('/biens/ajouter')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert '>Cave</option>' in html
    assert '>Terrain</option>' in html

def test_cave_acceptee_en_post_et_enregistree_en_base(app_test, db_test):
    _seed_societe(db_test)
    resp = app_test.post('/biens/ajouter', data={
        'id_bien': 'BIEN-QAF6B-CAVE',
        'id_societe': 'SOC-QAF6B',
        'adresse_numero_rue': '1 rue de la Cave',
        'type_lot': 'Cave',
        'usage_bien': 'parking',
        'regime_location': 'Vide',
        'statut_bien': 'Loué',
    }, follow_redirects=False)
    assert resp.status_code == 302
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT type_lot FROM biens WHERE id_bien=?", ('BIEN-QAF6B-CAVE',)
    ).fetchone()
    conn.close()
    assert row is not None
    assert row[0] == 'Cave'

def test_terrain_accepte_en_post_et_enregistre_en_base(app_test, db_test):
    _seed_societe(db_test)
    resp = app_test.post('/biens/ajouter', data={
        'id_bien': 'BIEN-QAF6B-TERRAIN',
        'id_societe': 'SOC-QAF6B',
        'adresse_numero_rue': '2 rue du Terrain',
        'type_lot': 'Terrain',
        'usage_bien': 'parking',
        'regime_location': 'Vide',
        'statut_bien': 'Loué',
    }, follow_redirects=False)
    assert resp.status_code == 302
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT type_lot FROM biens WHERE id_bien=?", ('BIEN-QAF6B-TERRAIN',)
    ).fetchone()
    conn.close()
    assert row is not None
    assert row[0] == 'Terrain'
