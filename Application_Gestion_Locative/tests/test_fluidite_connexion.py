"""Documentation retirée de la version publique."""
import contextvars
import os
import shutil
import sqlite3
import threading

import pytest
from flask import Flask, Response, redirect, send_file, stream_with_context

from db import core as db_core

def _creer_base(chemin, valeurs):
    conn = sqlite3.connect(chemin)
    conn.execute('CREATE TABLE t (v INTEGER)')
    conn.executemany('INSERT INTO t VALUES (?)', [(v,) for v in valeurs])
    conn.commit()
    conn.close()
    return chemin

@pytest.fixture
def base(tmp_path, monkeypatch):
    chemin = _creer_base(str(tmp_path / 'fictive.db'), (1, 2, 3))
    monkeypatch.setattr(db_core, 'DB_PATH', chemin)
    return chemin

@pytest.fixture
def ouvertes(monkeypatch):
    """Documentation retirée de la version publique."""
    liste = []
    vraie = db_core.get_db

    def get_db_tracee():
        conn = vraie()
        liste.append(conn)
        return conn

    monkeypatch.setattr(db_core, 'get_db', get_db_tracee)
    return liste

@pytest.fixture
def mini():
    application = Flask(__name__)
    application.teardown_appcontext(db_core.fermer_lecture_de_page)
    return application

def _fermee(conn):
    try:
        conn.execute('SELECT 1')
    except sqlite3.ProgrammingError:
        return True
    return False

def _somme():
    return db_core.fetchone('SELECT SUM(v) AS s FROM t')['s']

def _remplacer(chemin):
    copie = chemin + '.neuve'
    shutil.copyfile(chemin, copie)
    os.replace(copie, chemin)

@pytest.mark.parametrize('methode', ['GET', 'HEAD'])
def test_une_page_de_lecture_n_ouvre_qu_une_connexion(base, ouvertes, mini, methode):
    with mini.test_request_context('/', method=methode):
        for _ in range(5):
            assert _somme() == 6
            assert [r['v'] for r in db_core.fetchall('SELECT v FROM t ORDER BY v')] == [1, 2, 3]
        assert db_core.fetchone('SELECT v FROM t WHERE v > ?', (99,)) is None
        assert len(ouvertes) == 1 and not _fermee(ouvertes[0])
    assert _fermee(ouvertes[0])

def test_post_et_hors_requete_ouvrent_une_connexion_par_lecture(base, ouvertes, mini):
    with mini.test_request_context('/'):
        _somme()
        _somme()
    assert len(ouvertes) == 1
    with mini.test_request_context('/', method='POST'):
        _somme()
        _somme()
        assert len(ouvertes) == 3 and all(_fermee(c) for c in ouvertes[1:])
    _somme()
    _somme()
    assert len(ouvertes) == 5 and all(_fermee(c) for c in ouvertes)

def test_ecriture_de_la_meme_page_vue_et_sans_verrou(base, ouvertes, mini):
    """Documentation retirée de la version publique."""
    with mini.test_request_context('/'):
        assert db_core.fetchone('SELECT v FROM t ORDER BY v')['v'] == 1
        with db_core.get_db_context(commit=True) as conn:
            conn.execute('PRAGMA busy_timeout = 100')
            conn.execute('INSERT INTO t VALUES (10)')
        assert _somme() == 16
        assert len(ouvertes) == 2

def test_une_lecture_qui_ouvre_une_transaction_est_annulee(base, ouvertes, mini):
    """Documentation retirée de la version publique."""
    with mini.test_request_context('/'):
        db_core.fetchall('INSERT INTO t VALUES (50)')
        assert len(ouvertes) == 1 and not ouvertes[0].in_transaction
        with db_core.get_db_context(commit=True) as conn:
            conn.execute('PRAGMA busy_timeout = 100')
            conn.execute('INSERT INTO t VALUES (10)')
        assert _somme() == 16
        assert len(ouvertes) == 2

def test_changement_de_base_en_cours_de_page(base, ouvertes, mini, tmp_path, monkeypatch):
    autre = _creer_base(str(tmp_path / 'autre.db'), (40,))
    with mini.test_request_context('/'):
        assert (_somme(), _somme()) == (6, 6)
        monkeypatch.setattr(db_core, 'DB_PATH', autre)
        assert (_somme(), _somme()) == (40, 40)
        assert len(ouvertes) == 2 and _fermee(ouvertes[0])
        _remplacer(base)

@pytest.mark.parametrize('lecture', [db_core.fetchall, db_core.fetchone])
def test_apres_une_erreur_la_connexion_est_jetee(base, ouvertes, mini, lecture):
    with mini.test_request_context('/'):
        _somme()
        with pytest.raises(sqlite3.OperationalError, match='no such table'):
            lecture('SELECT * FROM absente')
        assert len(ouvertes) == 1 and _fermee(ouvertes[0])
        assert (_somme(), _somme()) == (6, 6)
        assert len(ouvertes) == 2

def test_la_garde_de_la_base_est_appelee_a_chaque_lecture(base, ouvertes, mini, monkeypatch):
    appels = []
    monkeypatch.setattr(db_core, '_assert_db_path_non_prod_pendant_pytest', appels.append)
    with mini.test_request_context('/'):
        _somme()
        appels.clear()
        _somme()
        assert appels and len(ouvertes) == 1

def test_un_autre_fil_ne_partage_pas_la_connexion(base, ouvertes, mini):
    with mini.test_request_context('/'):
        _somme()
        resultats = []
        contexte = contextvars.copy_context()
        fil = threading.Thread(target=contexte.run, args=(lambda: resultats.append(_somme()),))
        fil.start()
        fil.join(10)
        assert resultats == [6]
        assert _somme() == 6
        assert len(ouvertes) == 2

def test_deux_pages_en_meme_temps_ont_chacune_leur_connexion(base, ouvertes, mini):
    rendez_vous = threading.Barrier(2, timeout=10)
    resultats, fermetures = [], []

    def page():
        with mini.test_request_context('/'):
            premier = _somme()
            conn = db_core._lecture_de_page()
            rendez_vous.wait()
            resultats.append((premier, _somme(), conn))
        fermetures.append(_fermee(conn))

    fils = [threading.Thread(target=page) for _ in range(2)]
    for fil in fils:
        fil.start()
    for fil in fils:
        fil.join(10)
    assert [(a, b) for a, b, _ in resultats] == [(6, 6), (6, 6)]
    assert len(ouvertes) == 2 and resultats[0][2] is not resultats[1][2]
    assert fermetures == [True, True]

def test_un_contexte_imbrique_ne_casse_pas_la_page(base, ouvertes, mini):
    with mini.test_request_context('/'):
        assert _somme() == 6
        with mini.test_request_context('/'):
            assert _somme() == 6
        assert _somme() == 6
        assert len(ouvertes) <= 2
    assert all(_fermee(c) for c in ouvertes)

def test_fermer_deux_fois_ne_leve_pas(base, ouvertes, mini):
    with mini.test_request_context('/'):
        _somme()
        db_core.fermer_lecture_de_page()
        db_core.fermer_lecture_de_page()
        assert _somme() == 6 and len(ouvertes) == 2
    db_core.fermer_lecture_de_page()

@pytest.mark.parametrize('adresse, statut', [
    ('/page', 200), ('/panne', 500), ('/ailleurs', 302), ('/fichier', 200), ('/flux', 200),
])
def test_la_base_reste_remplacable_apres_la_reponse(base, ouvertes, mini, tmp_path, adresse, statut):
    """Documentation retirée de la version publique."""
    joint = tmp_path / 'joint.txt'
    joint.write_text('fictif', encoding='utf-8')

    def lire():
        return f'{_somme()}{_somme()}'

    @mini.route('/page')
    def page():
        return lire()

    @mini.route('/panne')
    def panne():
        lire()
        raise RuntimeError('panne fictive')

    @mini.route('/ailleurs')
    def ailleurs():
        lire()
        return redirect('/page')

    @mini.route('/fichier')
    def fichier():
        lire()
        return send_file(str(joint), as_attachment=True)

    @mini.route('/flux')
    def flux():
        def suite():
            yield lire()
            yield lire()
        return Response(stream_with_context(suite()), mimetype='text/plain')

    reponse = mini.test_client().get(adresse)
    assert reponse.status_code == statut
    reponse.get_data()
    reponse.close()
    if adresse == '/flux':
        assert ouvertes
    else:
        assert len(ouvertes) == 1
    assert all(_fermee(c) for c in ouvertes)
    _remplacer(base)

def test_des_ecritures_pendant_une_page_longue(base, ouvertes, mini):
    """Documentation retirée de la version publique."""
    @mini.route('/ecrire', methods=['POST'])
    def ecrire():
        with db_core.get_db_context(commit=True) as conn:
            conn.execute('PRAGMA busy_timeout = 100')
            conn.execute('INSERT INTO t VALUES (10)')
        return 'fait'

    statuts = []

    def poster():
        statuts.append(mini.test_client().post('/ecrire').status_code)

    with mini.test_request_context('/'):
        for numero in range(1, 21):
            assert db_core.fetchone('SELECT v FROM t ORDER BY v')['v'] == 1
            fil = threading.Thread(target=poster)
            fil.start()
            fil.join(10)
            assert statuts == [200] * numero
            assert _somme() == 6 + 10 * numero
        assert len(ouvertes) == 1 + 20

def test_une_sauvegarde_par_l_ecran_pendant_une_page_longue(app_test, db_test, tmp_path):
    from db import backup

    dossier = tmp_path / 'sauvegardes_fictives'
    assert backup.definir_destination_backup(str(dossier))['ok']
    application, reponses = app_test.application, []

    def sauvegarder():
        reponses.append(application.test_client().post('/backup', data={'action': 'sauvegarder'}).status_code)

    def derniere():
        return db_core.fetchone("SELECT valeur FROM parametres WHERE cle='derniere_sauvegarde_auto'")

    with application.test_request_context('/'):
        assert db_core.fetchone('SELECT cle FROM parametres ORDER BY cle')
        assert derniere() is None
        page = db_core._lecture_de_page()
        fil = threading.Thread(target=sauvegarder)
        fil.start()
        fil.join(30)
        assert reponses == [302]
        assert derniere()['valeur']
        assert db_core._lecture_de_page() is page
    copies = list(dossier.glob('gestion_backup_*.db'))
    assert len(copies) == 1
    conn = sqlite3.connect(copies[0])
    assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    conn.close()

def test_le_logiciel_ferme_la_connexion_a_la_fin_de_chaque_page(app_test, db_test, ouvertes):
    application = app_test.application
    assert db_core.fermer_lecture_de_page in application.teardown_appcontext_funcs
    reponse = app_test.get('/biens')
    assert reponse.status_code == 200
    reponse.close()
    assert ouvertes and all(_fermee(c) for c in ouvertes)
    deja = len(ouvertes)
    db_core.fetchone('SELECT 1 AS un')
    assert len(ouvertes) == deja + 1 and _fermee(ouvertes[-1])
    _remplacer(db_test)
