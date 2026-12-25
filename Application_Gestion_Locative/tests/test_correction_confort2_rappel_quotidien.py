# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pytest

from scripts import rappel_quotidien as rq

def test_selection_exclut_info_et_trie_critiques_avant():
    brut = [
        {'severite': 'info', 'categorie': 'documents', 'message': 'info A'},
        {'severite': 'avertissement', 'categorie': 'baux', 'message': 'avert B'},
        {'severite': 'critique', 'categorie': 'conformite', 'message': 'crit C'},
    ]
    res = rq.selectionner_alertes(brut)
    assert [a['severite'] for a in res] == ['critique', 'avertissement']
    assert all(a['severite'] != 'info' for a in res)

def test_selection_liste_vide():
    assert rq.selectionner_alertes([]) == []
    assert rq.selectionner_alertes([{'severite': 'info', 'message': 'x'}]) == []

def test_message_compte_et_categorise():
    alertes = [
        {'severite': 'critique', 'categorie': 'conformite', 'message': 'DPE G'},
        {'severite': 'avertissement', 'categorie': 'baux', 'message': 'bail expire'},
    ]
    sujet, corps = rq.construire_message(alertes, '13/06/2026')
    assert '1 alerte(s) critique(s)' in sujet
    assert '1 avertissement(s)' in sujet
    assert '13/06/2026' in sujet
    assert 'DPE G' in corps and 'bail expire' in corps
    assert 'CRITIQUE' in corps and 'AVERTISSEMENT' in corps

def test_envoyer_rien_a_signaler(monkeypatch):
    import database
    monkeypatch.setattr(database, 'get_toutes_alertes',
                        lambda *a, **k: [{'severite': 'info', 'message': 'x'}])
    res = rq.envoyer_rappel()
    assert res['statut'] == 'rien_a_signaler'
    assert res['nb_alertes'] == 0

def test_envoyer_dry_run_ne_touche_pas_smtp(monkeypatch, capsys):
    import database
    monkeypatch.setattr(database, 'get_toutes_alertes', lambda *a, **k: [
        {'severite': 'critique', 'categorie': 'conformite', 'message': 'DPE G'},
    ])

    monkeypatch.setattr(database, 'get_parametres_smtp',
                        lambda: (_ for _ in ()).throw(AssertionError("SMTP sollicité en dry-run")))
    res = rq.envoyer_rappel(dry_run=True)
    assert res['statut'] == 'dry_run'
    assert res['nb_alertes'] == 1
    out = capsys.readouterr().out
    assert 'DPE G' in out

def test_envoyer_smtp_absent(monkeypatch):
    import database
    monkeypatch.setattr(database, 'get_toutes_alertes', lambda *a, **k: [
        {'severite': 'critique', 'categorie': 'conformite', 'message': 'DPE G'},
    ])
    monkeypatch.setattr(database, 'get_parametres_smtp',
                        lambda: {'smtp_host': '', 'smtp_user': ''})
    monkeypatch.setattr(database, 'get_parametre', lambda *a, **k: '')
    res = rq.envoyer_rappel()
    assert res['statut'] == 'smtp_absent'

def test_main_retourne_zero_meme_sans_alerte(monkeypatch):
    import database
    monkeypatch.setattr(database, 'get_toutes_alertes', lambda *a, **k: [])
    assert rq.main(['--dry-run']) == 0
