"""Documentation retirée de la version publique."""
import os
import sqlite3
import sys
from html import unescape
from html.parser import HTMLParser

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TEXTE_ACCORDE = ("La société n'a pas été enregistrée : l'ouverture de sa comptabilité a échoué. "
                 "Réessayez ; si l'erreur revient, notez ce message.")
ID_MIGRATION = '20261205_reg1_registre_societes_creees'
JOURNAUX = ['AC', 'AN', 'BQ', 'OD', 'VT']
TABLES_CPT = ('cpt_entites', 'cpt_plan', 'cpt_journaux', 'cpt_passage_pcg')

class _Formulaire(HTMLParser):
    """Documentation retirée de la version publique."""

    def __init__(self):
        super().__init__()
        self.forms, self._f, self._sel = [], None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'form':
            self._f = {}
            self.forms.append(self._f)
        elif self._f is not None:
            if tag == 'input':
                nom, genre = a.get('name'), (a.get('type') or 'text').lower()
                if nom and genre not in ('submit', 'button', 'file'):
                    if genre in ('checkbox', 'radio'):
                        if 'checked' in a:
                            self._f[nom] = a.get('value', 'on')
                    else:
                        self._f[nom] = a.get('value', '')
            elif tag == 'select':
                self._sel = a.get('name')
                if self._sel:
                    self._f.setdefault(self._sel, '')
            elif tag == 'option' and self._sel and 'selected' in a:
                self._f[self._sel] = a.get('value')
            elif tag == 'textarea' and a.get('name'):
                self._f.setdefault(a['name'], '')

    def handle_endtag(self, tag):
        if tag == 'form':
            self._f = None
        if tag == 'select':
            self._sel = None

def _champs_du_formulaire(client, url):
    f = _Formulaire()
    f.feed(client.get(url).get_data(as_text=True))
    for champs in f.forms:
        if 'nom_societe' in champs:
            return dict(champs)
    raise AssertionError('formulaire de société introuvable dans la page rendue : ' + url)

def _creer(client, ids, forme, regime):
    url = '/societes/ajouter'
    champs = _champs_du_formulaire(client, url)
    champs.update({'id_societe': ids, 'nom_societe': 'Societe ' + ids, 'forme_juridique': forme, 'regime_fiscal': regime})
    return client.post(url, data=champs, follow_redirects=True)

def _modifier(client, ids, **sur):
    url = f'/societes/{ids}/modifier'
    champs = _champs_du_formulaire(client, url)
    champs.update(sur)
    return client.post(url, data=champs, follow_redirects=True)

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        return conn.execute(requete, params).fetchall()
    finally:
        conn.close()

def _registre(db, ids):
    """Documentation retirée de la version publique."""
    return (
        _sql(db, 'SELECT partie_double FROM cpt_entites WHERE id_societe = ?', (ids,)),
        _sql(db, 'SELECT code, libelle FROM cpt_journaux WHERE id_societe = ? ORDER BY code', (ids,)),
        _sql(db, 'SELECT compte, libelle, actif, origine FROM cpt_plan WHERE id_societe = ? ORDER BY compte', (ids,)),
        _sql(db, 'SELECT compte, compte_pcg, niveau FROM cpt_passage_pcg WHERE id_societe = ? ORDER BY compte', (ids,)),
    )

def _compte(db, ids, numero):
    return _sql(db, 'SELECT libelle, actif FROM cpt_plan WHERE id_societe = ? AND compte = ?', (ids, numero))

def _nb_lignes_cpt(db, ids):
    return sum(_sql(db, f'SELECT COUNT(*) FROM {t} WHERE id_societe = ?', (ids,))[0][0] for t in TABLES_CPT)

def _societe(db, ids):
    return _sql(db, 'SELECT forme_juridique, regime_fiscal, nom_societe FROM societes WHERE id_societe = ?', (ids,))

PROFILS = {
    'IS': ('SCI', 'IS', 56, ('706100', 'Loyers'), ('444000', "État, impôt sur les bénéfices"), None),
    'LMNP': ('Nom propre', 'LMNP', 57, ('706100', 'Loyers'), ('108000', "Compte de l'exploitant"), '444000'),
    'IR': ('SCI', 'IR', 46, ('706100', 'Loyers'), ('512000', 'Banque'), '444000'),
}

@pytest.mark.parametrize('cle', ['IS', 'LMNP', 'IR'])
def test_creation_ouvre_le_registre(app_test, db_test, cle):
    forme, regime, nb_comptes, nomme1, nomme2, absent = PROFILS[cle]
    ids = 'T-' + cle
    _creer(app_test, ids, forme, regime)
    assert _societe(db_test, ids) == [(forme, regime, 'Societe ' + ids)]
    entite, journaux, plan, passage = _registre(db_test, ids)
    assert entite == [(1,)]
    assert [j[0] for j in journaux] == JOURNAUX
    assert len(plan) == nb_comptes and all(ligne[2] == 1 for ligne in plan)
    assert len(passage) == nb_comptes
    assert _compte(db_test, ids, nomme1[0]) == [(nomme1[1], 1)]
    assert _compte(db_test, ids, nomme2[0]) == [(nomme2[1], 1)]
    if absent:
        assert _compte(db_test, ids, absent) == []

def test_creation_au_nom_propre_ne_cree_aucun_registre(app_test, db_test):
    _creer(app_test, 'T-NP', 'Nom propre', 'IR')
    assert _societe(db_test, 'T-NP') == [('Nom propre', 'IR', 'Societe T-NP')]
    assert _nb_lignes_cpt(db_test, 'T-NP') == 0

@pytest.mark.parametrize('cle', ['IS', 'LMNP', 'IR'])
def test_modifications_sans_changement_laissent_le_registre_identique(app_test, db_test, monkeypatch, cle):
    forme, regime = PROFILS[cle][0], PROFILS[cle][1]
    ids = 'T-' + cle
    _creer(app_test, ids, forme, regime)
    avant = _registre(db_test, ids)
    assert len(avant[2]) == PROFILS[cle][2]
    from db import registre_cpt
    appels = []
    reel = registre_cpt.aligner_entite
    monkeypatch.setattr(registre_cpt, 'aligner_entite', lambda *a, **k: appels.append(a) or reel(*a, **k))
    _modifier(app_test, ids, nom_societe='Premier nom')
    _modifier(app_test, ids, nom_societe='Second nom')
    assert _societe(db_test, ids)[0][2] == 'Second nom'
    assert appels == []
    assert _registre(db_test, ids) == avant
    assert all(ligne[2] == 1 for ligne in _registre(db_test, ids)[2])

def test_nom_propre_modifie_en_societe_a_l_is_ouvre_le_registre(app_test, db_test):
    _creer(app_test, 'T-NP', 'Nom propre', 'IR')
    assert _nb_lignes_cpt(db_test, 'T-NP') == 0
    _modifier(app_test, 'T-NP', forme_juridique='SCI', regime_fiscal='IS')
    assert _societe(db_test, 'T-NP')[0][:2] == ('SCI', 'IS')
    entite, journaux, plan, passage = _registre(db_test, 'T-NP')
    assert entite == [(1,)]
    assert [j[0] for j in journaux] == JOURNAUX
    assert len(plan) == 56 and len(passage) == 56

def test_societe_sans_registre_modifiee_sans_changement_n_ecrit_aucune_ligne_cpt(app_test, db_test, monkeypatch):

    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal) VALUES (?,?,?,?)",
                 ('T-ANC', 'Societe T-ANC', 'SCI', 'IS'))
    conn.commit()
    conn.close()
    assert _nb_lignes_cpt(db_test, 'T-ANC') == 0
    from db import registre_cpt
    appels = []
    reel = registre_cpt.aligner_entite
    monkeypatch.setattr(registre_cpt, 'aligner_entite', lambda *a, **k: appels.append(a) or reel(*a, **k))
    _modifier(app_test, 'T-ANC', nom_societe='Nouveau nom')
    assert _societe(db_test, 'T-ANC')[0][2] == 'Nouveau nom'
    assert appels == []
    assert _nb_lignes_cpt(db_test, 'T-ANC') == 0

def _inserer_anciennes_societes(db):

    conn = sqlite3.connect(db)
    for ids, forme, regime in (('R-IS', 'SCI', 'IS'), ('R-LMNP', 'Nom propre', 'LMNP'), ('R-NP', 'Nom propre', 'IR')):
        conn.execute("INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal) VALUES (?,?,?,?)",
                     (ids, 'Societe ' + ids, forme, regime))
    conn.commit()
    conn.close()

def _fonction_de_rattrapage():
    from db import registre_cpt
    fonction = getattr(registre_cpt, 'migrer_reg1_registre_manquant', None)
    assert fonction is not None, 'la fonction de rattrapage migrer_reg1_registre_manquant est absente de db/registre_cpt.py'
    return fonction

def _tout_le_registre(db):
    return [_sql(db, f'SELECT * FROM {t} ORDER BY 1, 2') for t in ('cpt_entites', 'cpt_journaux', 'cpt_plan', 'cpt_passage_pcg')]

def test_la_migration_est_au_registre_des_migrations():
    from db import schema
    ids = [m[0] for m in schema.MIGRATIONS_VERSIONNEES]
    assert ids.count(ID_MIGRATION) == 1
    assert [m for m in schema.MIGRATIONS_VERSIONNEES if m[0] == ID_MIGRATION][0][2] is False

def test_rattrapage_ouvre_les_registres_manquants_une_seule_fois(db_test):
    from db import schema
    _inserer_anciennes_societes(db_test)
    assert [_nb_lignes_cpt(db_test, i) for i in ('R-IS', 'R-LMNP', 'R-NP')] == [0, 0, 0]

    conn = sqlite3.connect(db_test)
    conn.execute('DELETE FROM schema_migrations WHERE id = ?', (ID_MIGRATION,))
    conn.commit()
    schema._appliquer_migrations_versionnees(conn)
    conn.commit()
    conn.close()
    assert _sql(db_test, 'SELECT COUNT(*) FROM schema_migrations WHERE id = ?', (ID_MIGRATION,)) == [(1,)]
    assert [len(_registre(db_test, i)[2]) for i in ('R-IS', 'R-LMNP', 'R-NP')] == [56, 57, 0]
    assert [_registre(db_test, i)[0] for i in ('R-IS', 'R-LMNP', 'R-NP')] == [[(1,)], [(1,)], []]
    assert [j[0] for j in _registre(db_test, 'R-IS')[1]] == JOURNAUX
    assert _nb_lignes_cpt(db_test, 'R-NP') == 0
    apres_un = _tout_le_registre(db_test)

    migrer_reg1_registre_manquant = _fonction_de_rattrapage()
    conn = sqlite3.connect(db_test)
    conn.execute('PRAGMA foreign_keys = ON')
    migrer_reg1_registre_manquant(conn)
    conn.commit()
    migrer_reg1_registre_manquant(conn)
    conn.commit()
    conn.close()
    assert _tout_le_registre(db_test) == apres_un

def test_rattrapage_ne_touche_pas_un_registre_existant(app_test, db_test):
    migrer_reg1_registre_manquant = _fonction_de_rattrapage()
    _creer(app_test, 'T-IS', 'SCI', 'IS')
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE cpt_plan SET actif = 0 WHERE id_societe = 'T-IS' AND compte = '706100'")
    conn.commit()
    avant = _registre(db_test, 'T-IS')
    conn.execute('PRAGMA foreign_keys = ON')
    migrer_reg1_registre_manquant(conn)
    conn.commit()
    conn.close()
    assert _registre(db_test, 'T-IS') == avant
    assert _compte(db_test, 'T-IS', '706100') == [('Loyers', 0)]

def _faire_echouer(monkeypatch):
    """Documentation retirée de la version publique."""
    from db import registre_cpt
    reel = registre_cpt.aligner_entite
    plans_vus = []

    def _echec(conn, id_societe, *args, **kwargs):
        reel(conn, id_societe, *args, **kwargs)
        plans_vus.append([tuple(ligne) for ligne in conn.execute(
            'SELECT compte, actif FROM cpt_plan WHERE id_societe = ? ORDER BY compte', (id_societe,)).fetchall()])
        raise RuntimeError('échec simulé après écriture')
    monkeypatch.setattr(registre_cpt, 'aligner_entite', _echec)
    return plans_vus

def _etat_commun(db):
    """Documentation retirée de la version publique."""
    return (_sql(db, 'SELECT * FROM parametres ORDER BY rowid'), _sql(db, 'SELECT * FROM journal_audit ORDER BY rowid'))

def test_echec_a_la_creation_n_enregistre_rien(app_test, db_test, monkeypatch):
    avant = _etat_commun(db_test)
    plans_vus = _faire_echouer(monkeypatch)
    reponse = _creer_avec_calendrier(app_test, 'T-ECHEC', 'SCI', 'IS', 'TAMARIX')
    assert len(plans_vus) == 1 and len(plans_vus[0]) == 56
    assert reponse.status_code == 200
    assert reponse.history == ()
    assert _societe(db_test, 'T-ECHEC') == []
    assert _nb_lignes_cpt(db_test, 'T-ECHEC') == 0
    assert _sql(db_test, "SELECT COUNT(*) FROM parametres WHERE id_societe = 'T-ECHEC'") == [(0,)]
    assert _etat_commun(db_test) == avant
    assert TEXTE_ACCORDE in unescape(reponse.get_data(as_text=True))

def test_echec_a_la_modification_n_enregistre_rien(app_test, db_test, monkeypatch):
    _creer(app_test, 'T-MODIF', 'SCI', 'IS')
    avant = _registre(db_test, 'T-MODIF')
    etat_avant = _etat_commun(db_test)
    plans_vus = _faire_echouer(monkeypatch)
    reponse = _modifier(app_test, 'T-MODIF', forme_juridique='Nom propre', regime_fiscal='LMNP', nom_societe='Autre nom',
                        entite_referentiel='ORMAIE')
    assert len(plans_vus) == 1 and plans_vus[0] != [(c[0], c[2]) for c in avant[2]]
    assert len(plans_vus[0]) == 64
    assert sum(1 for _, actif in plans_vus[0] if actif) == 57
    assert reponse.status_code == 200
    assert reponse.history == ()
    assert _societe(db_test, 'T-MODIF') == [('SCI', 'IS', 'Societe T-MODIF')]
    assert _registre(db_test, 'T-MODIF') == avant
    assert _etat_commun(db_test) == etat_avant
    assert TEXTE_ACCORDE in unescape(reponse.get_data(as_text=True))

def _creer_avec_calendrier(client, ids, forme, regime, calendrier):
    url = '/societes/ajouter'
    champs = _champs_du_formulaire(client, url)
    champs.update({'id_societe': ids, 'nom_societe': 'Societe ' + ids, 'forme_juridique': forme, 'regime_fiscal': regime,
                   'entite_referentiel': calendrier})
    return client.post(url, data=champs, follow_redirects=True)
