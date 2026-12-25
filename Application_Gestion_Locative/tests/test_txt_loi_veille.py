"""Documentation retirée de la version publique."""
import hashlib
import sqlite3

import pytest

import legifrance_api

ARTICLES_ATTENDUS = [
    ('Art. 3 loi 89-462', 'LEGIARTI000039369598'),
    ('Art. 7 loi 89-462', 'LEGIARTI000051748585'),
    ('Art. 7-1 loi 89-462', 'LEGIARTI000028777184'),
    ('Art. 10 loi 89-462', 'LEGIARTI000028806675'),
    ('Art. 15 loi 89-462', 'LEGIARTI000047900030'),
    ('Art. 17-1 loi 89-462', 'LEGIARTI000043977085'),
    ('Art. 21 loi 89-462', 'LEGIARTI000028806698'),
    ('Art. 22 loi 89-462', 'LEGIARTI000028806696'),
    ('Art. 22-2 loi 89-462', 'LEGIARTI000028806691'),
    ('Art. 23 loi 89-462', 'LEGIARTI000041587263'),
    ('Art. 24 loi 89-462', 'LEGIARTI000047900019'),
    ('Art. 25-7 loi 89-462', 'LEGIARTI000028779189'),
    ('Art. 140 loi ELAN', 'LEGIARTI000055125155'),
    ('Art. 8 CGI', 'LEGIARTI000025842591'),
    ('Art. 32 CGI', 'LEGIARTI000053544766'),
    ('Art. 50-0 CGI', 'LEGIARTI000054373853'),
]

TEXTE = "Texte fictif de l'article."
HASH_TEXTE = hashlib.sha256(TEXTE.encode('utf-8')).hexdigest()
LID = 'LEGIARTI000099999999'
IMPOSSIBLE = "Vérification impossible : l'état de l'article n'a pas pu être lu."

def _api(monkeypatch, **champs):
    """Documentation retirée de la version publique."""
    reponse = {'id': LID, 'texte': TEXTE, 'titre': 'Article fictif', 'date_debut': '', 'date_fin': '', 'num': '1',
               'texte_id': 'LEGITEXT000000000000'}
    reponse.update(champs)
    monkeypatch.setattr(legifrance_api, 'recuperer_article', lambda _lid: dict(reponse))
    monkeypatch.setattr(legifrance_api.time, 'sleep', lambda _s: None)

def test_les_seize_articles_suivis_sont_ceux_de_la_verification():
    assert [(a['reference'], a['legifrance_id']) for a in legifrance_api.ARTICLES_SUIVIS] == ARTICLES_ATTENDUS

def test_l_article_7_1_est_la_prescription_des_actions_nees_du_bail():
    art = next(a for a in legifrance_api.ARTICLES_SUIVIS if a['reference'] == 'Art. 7-1 loi 89-462')
    assert art['titre'].startswith('Prescription des actions nées du bail')
    assert art['module_concerne'] == 'autre'

def test_etat_vigueur_et_meme_texte_pas_d_alerte(monkeypatch):
    _api(monkeypatch, etat='VIGUEUR')
    r = legifrance_api.verifier_modifications_article(LID, HASH_TEXTE)
    assert (r['succes'], r['modifie'], r['etat']) == (True, False, 'VIGUEUR')

def test_etat_modifie_leve_l_alerte_meme_si_le_texte_est_le_meme(monkeypatch):
    _api(monkeypatch, etat='MODIFIE')
    r = legifrance_api.verifier_modifications_article(LID, HASH_TEXTE)
    assert (r['succes'], r['modifie'], r['etat']) == (True, True, 'MODIFIE')

def test_etat_abroge_leve_l_alerte_meme_si_le_texte_est_le_meme(monkeypatch):
    _api(monkeypatch, etat='ABROGE')
    r = legifrance_api.verifier_modifications_article(LID, HASH_TEXTE)
    assert (r['succes'], r['modifie'], r['etat']) == (True, True, 'ABROGE')

def test_un_texte_change_leve_toujours_l_alerte_meme_en_vigueur(monkeypatch):
    _api(monkeypatch, etat='VIGUEUR')
    r = legifrance_api.verifier_modifications_article(LID, hashlib.sha256(b'ancien texte').hexdigest())
    assert (r['succes'], r['modifie']) == (True, True)

ETATS_ILLISIBLES = ['__absent__', '', None, '   ', 'x 1', 12]

@pytest.mark.parametrize('etat', ETATS_ILLISIBLES, ids=lambda v: repr(v))
def test_etat_absent_ou_illisible_donne_verification_impossible(monkeypatch, etat):
    champs = {} if etat == '__absent__' else {'etat': etat}
    _api(monkeypatch, **champs)
    r = legifrance_api.verifier_modifications_article(LID, HASH_TEXTE)
    assert (r['succes'], r['modifie'], r['erreur']) == (False, False, IMPOSSIBLE)

def _un_seul_texte(db_path, hash_contenu=HASH_TEXTE):
    with sqlite3.connect(db_path) as conn:
        conn.execute('DELETE FROM textes_juridiques')
        conn.execute("INSERT INTO textes_juridiques (id_texte, reference, titre, statut, legifrance_id, hash_contenu, "
                     "alerte_modification) VALUES ('TXT-FICTIF', 'Art. fictif', 'Article fictif', 'En vigueur', ?, ?, 0)",
                     (LID, hash_contenu))

def _verifier(monkeypatch, db_path, **champs):
    _api(monkeypatch, **champs)
    monkeypatch.setattr(legifrance_api, 'api_configuree', lambda: True)
    resultat = legifrance_api.verifier_tous_les_textes()
    with sqlite3.connect(db_path) as conn:
        ligne = conn.execute("SELECT statut, alerte_modification, hash_contenu FROM textes_juridiques "
                             "WHERE id_texte = 'TXT-FICTIF'").fetchone()
    return resultat, ligne

def test_texte_en_vigueur_et_inchange_est_dit_inchange(monkeypatch, db_test):
    _un_seul_texte(db_test)
    resultat, ligne = _verifier(monkeypatch, db_test, etat='VIGUEUR')
    assert (resultat['verifies'], resultat['modifies'], resultat['erreurs']) == (1, 0, 0)
    assert 'Inchangé' in resultat['details'][0]['message']
    assert ligne == ('En vigueur', 0, HASH_TEXTE)

def test_etat_modifie_compte_une_modification_et_marque_l_alerte(monkeypatch, db_test):
    _un_seul_texte(db_test)
    resultat, ligne = _verifier(monkeypatch, db_test, etat='MODIFIE')
    assert (resultat['verifies'], resultat['modifies'], resultat['erreurs']) == (1, 1, 0)
    assert 'MODIFICATION DÉTECTÉE' in resultat['details'][0]['message']
    assert 'modifié' in resultat['details'][0]['message']
    assert ligne == ('En vigueur', 1, HASH_TEXTE)

def test_etat_abroge_compte_une_modification_et_passe_le_texte_a_abroge(monkeypatch, db_test):
    _un_seul_texte(db_test)
    resultat, ligne = _verifier(monkeypatch, db_test, etat='ABROGE')
    assert (resultat['verifies'], resultat['modifies'], resultat['erreurs']) == (1, 1, 0)
    assert 'abrogé' in resultat['details'][0]['message']
    assert ligne == ('Abrogé', 1, HASH_TEXTE)

def test_message_exact_etat_connu_non_vigueur(monkeypatch, db_test):
    _un_seul_texte(db_test)
    resultat, _ligne = _verifier(monkeypatch, db_test, etat='MODIFIE')
    assert resultat['details'][0]['message'] == (
        "⚠ MODIFICATION DÉTECTÉE — Art. fictif : la version suivie est modifié")

def test_message_exact_etat_inconnu_est_une_alerte(monkeypatch, db_test):
    _un_seul_texte(db_test)
    resultat, ligne = _verifier(monkeypatch, db_test, etat='PERIME')
    message = resultat['details'][0]['message']
    assert message == "État inconnu pour la version suivie (PERIME) : vérifiez le texte en vigueur."
    assert 'Inchangé' not in message
    assert (resultat['verifies'], resultat['modifies'], resultat['erreurs']) == (1, 1, 0)
    assert ligne == ('En vigueur', 1, HASH_TEXTE)

def test_message_exact_etat_vigueur_est_inchange(monkeypatch, db_test):
    _un_seul_texte(db_test)
    resultat, _ligne = _verifier(monkeypatch, db_test, etat='VIGUEUR')
    assert resultat['details'][0]['message'] == "✓ Inchangé — Art. fictif"

@pytest.mark.parametrize('etat', ETATS_ILLISIBLES, ids=lambda v: repr(v))
def test_etat_absent_ou_illisible_n_est_jamais_dit_inchange(monkeypatch, db_test, etat):
    _un_seul_texte(db_test, hash_contenu='')
    champs = {} if etat == '__absent__' else {'etat': etat}
    resultat, ligne = _verifier(monkeypatch, db_test, **champs)
    message = resultat['details'][0]['message']
    assert (resultat['verifies'], resultat['modifies'], resultat['erreurs']) == (0, 0, 1)
    assert message == IMPOSSIBLE
    assert 'Inchangé' not in message
    assert ligne == ('En vigueur', 0, '')
