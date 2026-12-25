"""Documentation retirée de la version publique."""
import os
import sqlite3
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_reg1_registre_a_la_creation import (   # noqa: E402
    JOURNAUX, PROFILS, TEXTE_ACCORDE, _compte, _nb_lignes_cpt, _registre, _sql,
)

ENTETES = ('ID_Societe', 'Nom_Societe', 'Forme_Juridique', 'Regime_Fiscal')

def _classeur(chemin, lignes):
    """Documentation retirée de la version publique."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'T_Societes'
    ws.append(['Feuille : T_Societes'])
    ws.append(list(ENTETES))
    for ligne in lignes:
        ws.append(list(ligne))
    wb.save(chemin)
    return str(chemin)

def _importer(chemin, mode='insert', dry_run=False):
    import importer as imp
    return imp.importer_excel(str(chemin), mode=mode, dry_run=dry_run)

def _semer_societe(db, ids, forme, regime):
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal) VALUES (?,?,?,?)",
                 (ids, 'Societe ' + ids, forme, regime))
    conn.commit()
    conn.close()

def _espionner(monkeypatch):
    """Documentation retirée de la version publique."""
    from db import registre_cpt
    appels = []
    reel = registre_cpt.aligner_entite

    def _espion(conn, id_societe, regime, forme_juridique='', **k):
        appels.append((id_societe, regime, forme_juridique))
        return reel(conn, id_societe, regime, forme_juridique, **k)
    monkeypatch.setattr(registre_cpt, 'aligner_entite', _espion)
    return appels

def _echouer_apres_ecriture(monkeypatch, ids_en_echec):
    """Documentation retirée de la version publique."""
    from db import registre_cpt
    reel = registre_cpt.aligner_entite
    plans_vus = []

    def _echec(conn, id_societe, *args, **kwargs):
        bilan = reel(conn, id_societe, *args, **kwargs)
        if id_societe == ids_en_echec:
            plans_vus.append([tuple(ligne) for ligne in conn.execute(
                'SELECT compte, actif FROM cpt_plan WHERE id_societe = ? ORDER BY compte', (id_societe,)).fetchall()])
            raise RuntimeError('échec simulé après écriture')
        return bilan
    monkeypatch.setattr(registre_cpt, 'aligner_entite', _echec)
    return plans_vus

def _societes(db, ids):
    return _sql(db, 'SELECT forme_juridique, regime_fiscal, nom_societe FROM societes WHERE id_societe = ?', (ids,))

def _journal(db):
    return _sql(db, 'SELECT * FROM journal_audit ORDER BY rowid')

@pytest.mark.parametrize('cle', ['IS', 'LMNP', 'IR'])
def test_import_qui_cree_une_societe_ouvre_le_registre(app_test, db_test, tmp_path, monkeypatch, cle):
    forme, regime, nb_comptes, nomme1, nomme2, absent = PROFILS[cle]
    ids = 'I-' + cle
    appels = _espionner(monkeypatch)
    resultat = _importer(_classeur(tmp_path / 'c.xlsx', [(ids, 'Societe ' + ids, forme, regime)]))
    assert resultat['stats']['societes_a_creer'] == 1 and resultat['stats']['societes_refusees'] == 0
    assert _societes(db_test, ids) == [(forme, regime, 'Societe ' + ids)]
    assert appels == [(ids, regime, forme)]
    entite, journaux, plan, passage = _registre(db_test, ids)
    assert entite == [(1,)]
    assert [j[0] for j in journaux] == JOURNAUX
    assert len(plan) == nb_comptes and all(ligne[2] == 1 for ligne in plan)
    assert len(passage) == nb_comptes
    assert _compte(db_test, ids, nomme1[0]) == [(nomme1[1], 1)]
    assert _compte(db_test, ids, nomme2[0]) == [(nomme2[1], 1)]
    if absent:
        assert _compte(db_test, ids, absent) == []

def test_import_qui_cree_une_societe_au_nom_propre_n_ouvre_rien(app_test, db_test, tmp_path):
    _importer(_classeur(tmp_path / 'c.xlsx', [('I-NP', 'Societe I-NP', 'Nom propre', 'IR')]))
    assert _societes(db_test, 'I-NP') == [('Nom propre', 'IR', 'Societe I-NP')]
    assert _nb_lignes_cpt(db_test, 'I-NP') == 0

def test_import_qui_change_le_regime_de_nom_propre_a_is_ouvre_le_registre(app_test, db_test, tmp_path, monkeypatch):
    _semer_societe(db_test, 'I-MOD', 'Nom propre', 'IR')
    assert _nb_lignes_cpt(db_test, 'I-MOD') == 0
    appels = _espionner(monkeypatch)
    resultat = _importer(_classeur(tmp_path / 'm.xlsx', [('I-MOD', 'Societe I-MOD', 'SCI', 'IS')]), mode='update')
    assert resultat['stats']['societes_a_modifier'] == 1
    assert _societes(db_test, 'I-MOD')[0][:2] == ('SCI', 'IS')
    assert appels == [('I-MOD', 'IS', 'SCI')]
    entite, journaux, plan, passage = _registre(db_test, 'I-MOD')
    assert entite == [(1,)]
    assert [j[0] for j in journaux] == JOURNAUX
    assert len(plan) == 56 and len(passage) == 56

def test_import_qui_modifie_une_autre_colonne_n_appelle_pas_aligner_entite(app_test, db_test, tmp_path, monkeypatch):

    _semer_societe(db_test, 'I-ANC', 'SCI', 'IS')
    appels = _espionner(monkeypatch)
    resultat = _importer(_classeur(tmp_path / 'a.xlsx', [('I-ANC', 'Nouveau nom', 'SCI', 'IS')]), mode='update')
    assert resultat['stats']['societes_a_modifier'] == 1
    assert _societes(db_test, 'I-ANC')[0][2] == 'Nouveau nom'
    assert appels == []
    assert _nb_lignes_cpt(db_test, 'I-ANC') == 0

def test_echec_a_la_creation_par_l_import_n_enregistre_rien(app_test, db_test, tmp_path, monkeypatch):
    plans_vus = _echouer_apres_ecriture(monkeypatch, 'I-ECHEC')
    resultat = _importer(_classeur(tmp_path / 'e.xlsx', [('I-ECHEC', 'Societe I-ECHEC', 'SCI', 'IS'),
                                                          ('I-VOISIN', 'Societe I-VOISIN', 'SCI', 'IS')]))
    assert len(plans_vus) == 1 and len(plans_vus[0]) == 56
    assert _societes(db_test, 'I-ECHEC') == []
    assert _nb_lignes_cpt(db_test, 'I-ECHEC') == 0
    assert [ligne[0] for ligne in _sql(db_test, "SELECT entite_id FROM journal_audit WHERE entite_type = 'societe' ORDER BY rowid")] \
        == ['I-VOISIN']
    assert resultat['stats']['societes_refusees'] == 1 and resultat['stats']['societes_a_creer'] == 1
    assert len(resultat['erreurs']['societes']) == 1
    assert TEXTE_ACCORDE in resultat['erreurs']['societes'][0]
    assert _societes(db_test, 'I-VOISIN') == [('SCI', 'IS', 'Societe I-VOISIN')]
    assert len(_registre(db_test, 'I-VOISIN')[2]) == 56

def test_echec_a_la_modification_par_l_import_n_enregistre_rien(app_test, db_test, tmp_path, monkeypatch):
    _semer_societe(db_test, 'I-MODEC', 'Nom propre', 'IR')
    avant_journal = _journal(db_test)
    plans_vus = _echouer_apres_ecriture(monkeypatch, 'I-MODEC')
    resultat = _importer(_classeur(tmp_path / 'e.xlsx', [('I-MODEC', 'Autre nom', 'SCI', 'IS')]), mode='update')
    assert len(plans_vus) == 1 and len(plans_vus[0]) == 56
    assert _societes(db_test, 'I-MODEC') == [('Nom propre', 'IR', 'Societe I-MODEC')]
    assert _nb_lignes_cpt(db_test, 'I-MODEC') == 0
    assert _journal(db_test) == avant_journal
    assert resultat['stats']['societes_refusees'] == 1 and resultat['stats']['societes_a_modifier'] == 0
    assert TEXTE_ACCORDE in resultat['erreurs']['societes'][0]

def test_apercu_n_ecrit_rien(app_test, db_test, tmp_path, monkeypatch):
    avant_journal = _journal(db_test)
    appels = _espionner(monkeypatch)
    resultat = _importer(_classeur(tmp_path / 'p.xlsx', [('I-APER', 'Societe I-APER', 'SCI', 'IS')]), dry_run=True)
    assert resultat['stats']['societes_a_creer'] == 1
    assert appels == [('I-APER', 'IS', 'SCI')]
    assert _societes(db_test, 'I-APER') == []
    assert _nb_lignes_cpt(db_test, 'I-APER') == 0
    assert _journal(db_test) == avant_journal
