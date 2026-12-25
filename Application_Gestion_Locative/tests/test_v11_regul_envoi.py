"""Documentation retirée de la version publique."""
import sqlite3

import pytest

import db.core
import db.loyers
import routes.locatif.regularisations_guide as route_guide
from tests.test_v11_regul_guide import (ANNEE, DURAND, PETIT, REG_D, REG_P, _champs, _dossier, _dossier_saisi, _page,
                                        _petit, _sql)
from tests.test_v11_regul_vitesse import _semer

DATE = f'{ANNEE + 1}-06-10'

def _vider(db):
    for requete in ("DELETE FROM regularisation_lignes WHERE id_reg LIKE 'REG-%-LOC-VIT-%'",
                    "DELETE FROM regularisations_charges WHERE id_locataire LIKE 'LOC-VIT-%'",
                    "DELETE FROM flux_financiers WHERE id_locataire LIKE 'LOC-VIT-%'",
                    "DELETE FROM locataires WHERE id_locataire LIKE 'LOC-VIT-%'",
                    "DELETE FROM biens WHERE id_bien LIKE 'BIEN-VIT-%'"):
        _sql(db, requete)

def _envoi(client, cas):
    """Documentation retirée de la version publique."""
    champs = _champs(_page(client))
    champs['date_reg'] = [DATE if cas == 'accepté daté' else '']
    for loc in champs['id_locataire']:
        if cas == 'accepté':
            champs[f'cr_{loc}'] = ['1350.00']
        elif cas in ('refusé sans date', 'accepté daté'):
            champs[f'cr_{loc}'] = ['1350.00']
            champs[f'statut_{loc}'] = ['Régularisé']
        elif cas == 'dossiers déjà datés':
            champs[f'cr_{loc}'] = ['1360.00']
    return champs

def _ouvertures_de_l_envoi(client, monkeypatch, cas):
    """Documentation retirée de la version publique."""
    champs = _envoi(client, cas)
    origine, sauvegarde = db.core.get_db, route_guide.sauvegarder_regularisations_groupees
    ouvertes, pendant = [], []

    def compter():
        ouvertes.append(1)
        return origine()

    def sauvegarder(*args, **kwargs):
        avant = len(ouvertes)
        try:
            return sauvegarde(*args, **kwargs)
        finally:
            pendant.append(len(ouvertes) - avant)

    with monkeypatch.context() as correctif:
        correctif.setattr(db.core, 'get_db', compter)
        correctif.setattr(route_guide, 'sauvegarder_regularisations_groupees', sauvegarder)
        reponse = client.post('/regularisation/guide', data=champs)
    assert reponse.status_code == 200
    return len(ouvertes) - sum(pendant), reponse.get_data(as_text=True)

@pytest.mark.parametrize('cas', ['refusé sans date', 'accepté', 'accepté daté', 'rien de saisi', 'dossiers déjà datés'])
def test_e1_le_nombre_de_connexions_de_l_envoi_ne_depend_pas_du_nombre_de_locataires(app_test, db_test, monkeypatch,
                                                                                    cas):
    """Documentation retirée de la version publique."""
    def remettre(fin):
        _vider(db_test)
        _semer(db_test, 0, fin)
        if cas == 'dossiers déjà datés':
            _sql(db_test, "INSERT OR IGNORE INTO regularisations_charges (id_reg, annee, id_locataire, "
                          "charges_appelees, charges_reelles, ecart, statut, date_reg, date_envoi_decompte, "
                          f"statut_rapprochement, archive) SELECT 'REG-{ANNEE}-' || id_locataire, {ANNEE}, id_locataire, "
                          f"120000, 135000, 15000, 'Régularisé', '{DATE}', '{DATE}', 'non_rapproche', 0 FROM locataires "
                          "WHERE id_locataire LIKE 'LOC-VIT-%'")

    def une_fois(fin):
        remettre(fin)
        _ouvertures_de_l_envoi(app_test, monkeypatch, cas)
        remettre(fin)
        nombre, page = _ouvertures_de_l_envoi(app_test, monkeypatch, cas)
        assert all(f'VITESSE{i:02d}' in page for i in range(fin))
        return nombre

    assert une_fois(12) == une_fois(3)

def test_e2_pendant_la_sauvegarde_aucune_connexion_de_page(app_test, db_test, monkeypatch):
    _semer(db_test, 0, 3)
    champs = _envoi(app_test, 'accepté')
    origine, pretes = db.core._lecture_de_page, []
    sauvegarde, vues = route_guide.sauvegarder_regularisations_groupees, []

    def lecture():
        conn = origine()
        pretes.append(conn)
        return conn

    def sauvegarder(*args, **kwargs):
        from flask import g
        vues.append((g.get('_lecture'), db.core._lecture_de_page()))
        return sauvegarde(*args, **kwargs)

    monkeypatch.setattr(db.core, '_lecture_de_page', lecture)
    monkeypatch.setattr(route_guide, 'sauvegarder_regularisations_groupees', sauvegarder)
    assert app_test.post('/regularisation/guide', data=champs).status_code == 200
    assert vues == [(None, None)]
    assert any(conn is not None for conn in pretes), 'la connexion de page sert bien à cet envoi'

@pytest.mark.parametrize('erreur', [None, RuntimeError])
def test_e3_a_la_fin_du_bloc_ni_autorisation_ni_connexion(app_test, erreur):
    from flask import g
    with app_test.application.test_request_context('/', method='POST'):
        assert db.core._lecture_de_page() is None
        try:
            with db.core.lecture_pendant_un_envoi():
                pretee = db.core._lecture_de_page()
                assert pretee is not None and db.core._lecture_de_page() is pretee
                if erreur:
                    raise erreur('fictive')
        except RuntimeError:
            assert erreur is RuntimeError
        assert db.core._lecture_de_page() is None
        assert g.get('_lecture') is None
        with pytest.raises(sqlite3.ProgrammingError):
            pretee.execute('SELECT 1')

def test_e4_un_autre_envoi_n_emploie_jamais_la_connexion_de_page(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, 1, 2)
    loc = 'LOC-VIT-01'
    fiche = _champs(app_test.get(f'/regularisation/ajouter?locataire={loc}&annee={ANNEE}').get_data(as_text=True),
                    contient='charges_reelles')
    origine, pretes = db.core._lecture_de_page, []

    def lecture():
        conn = origine()
        pretes.append(conn)
        return conn

    monkeypatch.setattr(db.core, '_lecture_de_page', lecture)
    reponse = app_test.post('/regularisation/ajouter', data=dict(fiche, charges_reelles='1350.00'))
    assert reponse.status_code in (200, 302)
    assert _sql(db_test, 'SELECT charges_reelles FROM regularisations_charges WHERE id_locataire = ?',
                (loc,))[0]['charges_reelles'] == 135000
    assert pretes and all(conn is None for conn in pretes)

def test_e5_apres_la_sauvegarde_l_ecran_montre_les_montants_enregistres(app_test, db_test):
    """Documentation retirée de la version publique."""
    _petit(db_test)
    _dossier_saisi(db_test, PETIT, 0, 30000)
    avant = _champs(_page(app_test))
    envoi = dict(avant, **{f'cr_{DURAND}': '1470.00', f'cr_{PETIT}': ''})
    reponse = app_test.post('/regularisation/guide', data=envoi)
    assert reponse.status_code == 200
    assert _dossier(db_test, REG_D)['charges_reelles'] == 147000
    apres = _champs(reponse.get_data(as_text=True))
    assert float(apres[f'cr_{DURAND}'][0]) == 1470.0
    assert apres[f'vu_{DURAND}'] != avant[f'vu_{DURAND}'], 'le dossier créé est lu après la sauvegarde'
    assert apres[f'cr_{PETIT}'] == [''], 'le champ vidé, lui, reste comme tapé'
    assert _dossier(db_test, REG_P)['charges_reelles'] == 30000

def _trois_sans_dossier(db):
    for i in (1, 3, 5):
        _semer(db, i, i + 1)

def _nb_dossiers_semes(db):
    return _sql(db, "SELECT COUNT(*) AS n FROM regularisations_charges WHERE id_locataire LIKE 'LOC-VIT-%'")[0]['n']

def _panne(appels, rang, fonction):
    """Documentation retirée de la version publique."""
    def remplacant(*args, **kwargs):
        appels.append(1)
        if len(appels) == rang:
            raise RuntimeError('panne fictive')
        return fonction(*args, **kwargs)
    return remplacant

def _envoyer_jusqu_a_la_panne(client, champs):
    try:
        reponse = client.post('/regularisation/guide', data=champs)
    except RuntimeError as erreur:
        assert str(erreur) == 'panne fictive'
    else:
        assert reponse.status_code == 500

def test_e6a_une_erreur_pendant_le_controle_ne_cree_rien(app_test, db_test, monkeypatch):
    _trois_sans_dossier(db_test)
    champs = _envoi(app_test, 'accepté')
    origine, pretes, appels = db.core._lecture_de_page, [], []

    def lecture():
        conn = origine()
        pretes.append(conn)
        return conn

    with monkeypatch.context() as correctif:
        correctif.setattr(db.core, '_lecture_de_page', lecture)
        correctif.setattr(route_guide, 'empreinte_vu_du_guide',
                          _panne(appels, 3, route_guide.empreinte_vu_du_guide))
        _envoyer_jusqu_a_la_panne(app_test, champs)
    assert len(appels) == 3 and _nb_dossiers_semes(db_test) == 0
    pretees = [conn for conn in pretes if conn is not None]
    assert pretees
    for conn in pretees:
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute('SELECT 1')

def test_e6b_une_erreur_au_milieu_de_la_sauvegarde_n_ecrit_aucun_dossier(app_test, db_test, monkeypatch):
    _trois_sans_dossier(db_test)
    champs = _envoi(app_test, 'accepté')
    appels = []
    with monkeypatch.context() as correctif:
        correctif.setattr(db.loyers, '_composer_conn', _panne(appels, 2, db.loyers._composer_conn))
        _envoyer_jusqu_a_la_panne(app_test, champs)
    assert len(appels) == 2, 'la panne tombe au 2e locataire, le 1er déjà écrit dans la transaction'
    assert _nb_dossiers_semes(db_test) == 0
    assert app_test.post('/regularisation/guide', data=champs).status_code == 200
    assert _nb_dossiers_semes(db_test) == 3
