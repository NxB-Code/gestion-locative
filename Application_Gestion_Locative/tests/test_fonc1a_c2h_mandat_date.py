"""Documentation retirée de la version publique."""
import datetime as _dt
import html
import sqlite3

import pytest

import helpers

MSG_REFUS_CREATION = ("Versement refusé : ce gestionnaire actif n'est pas "
                      "rattaché au bien sélectionné.")

def _semer(db_path, debut, fin):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('SOC-C2HC', 'SCI C2HC')")
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, "
        "archive, gestion_deleguee) VALUES ('BIEN-C2HC', 'SOC-C2HC', '1 rue C2HC', 40.0, 0, 1)")
    conn.execute(
        "INSERT INTO gestionnaires (id_gestionnaire, nom, statut, date_creation) "
        "VALUES ('GES-C2HC', 'Agence C2HC', 'Actif', '2026-01-01T00:00:00')")
    conn.execute(
        "INSERT INTO bien_gestionnaires (id_bien, id_gestionnaire, date_debut_mandat, "
        "date_fin_mandat, type_mandat, notes) "
        "VALUES ('BIEN-C2HC', 'GES-C2HC', ?, ?, 'gestion_locative', '')",
        (debut, fin))
    conn.commit()
    conn.close()

def _figer(monkeypatch, jour):
    """Documentation retirée de la version publique."""
    class _Date(_dt.date):
        @classmethod
        def today(cls):
            return cls(jour.year, jour.month, jour.day)
    monkeypatch.setattr('routes.flux.date', _Date)

@pytest.fixture
def isole(db_test, tmp_path, monkeypatch):
    monkeypatch.setattr(helpers, 'UPLOAD_DIR', str(tmp_path / 'pieces'))
    _figer(monkeypatch, _dt.date(2026, 6, 15))
    return db_test

def _donnees(date_versement, **plus):
    d = {
        'id_bien': 'BIEN-C2HC', 'id_gestionnaire': 'GES-C2HC',
        'date_versement': date_versement,
        'loyer_brut_encaisse': '1000.00', 'honoraires_gestionnaire': '90.00',
        'autres_retenues': '0.00', 'montant_net_recu': '910.00',
    }
    d.update(plus)
    return d

def _lignes(db_path):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(
            "SELECT * FROM versements_gestionnaire ORDER BY id_versement").fetchall()
    finally:
        conn.close()

def _dates(db_path):
    return [l[0] for l in _lignes_dates(db_path)]

def _lignes_dates(db_path):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute("SELECT date_versement FROM versements_gestionnaire").fetchall()
    finally:
        conn.close()

def test_mandat_avec_fin_versement_pendant_le_mandat_accepte(isole, app_test):
    _semer(isole, '2026-01-01', '2026-12-31')
    r = app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees('2026-03-10'))
    assert r.status_code == 302
    assert len(_lignes(isole)) == 1
    assert _dates(isole) == ['2026-03-10']

    conn = sqlite3.connect(isole)
    id_v = conn.execute("SELECT id_versement FROM versements_gestionnaire").fetchone()[0]
    conn.close()
    r2 = app_test.post(f'/gestion-deleguee/versement/{id_v}/modifier',
                       data=_donnees('2026-03-10', notes='modifie'))
    assert r2.status_code == 302

def test_mandat_avec_fin_versement_apres_la_fin_refuse(isole, app_test):
    _semer(isole, '2026-01-01', '2026-12-31')
    avant = _lignes(isole)
    r = app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees('2027-01-15'))
    assert r.status_code == 200
    assert MSG_REFUS_CREATION in html.unescape(r.data.decode('utf-8'))
    assert _lignes(isole) == avant == []

def test_versement_avant_le_debut_du_mandat_refuse(isole, app_test):

    _semer(isole, '2026-03-01', '')
    avant = _lignes(isole)
    r = app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees('2026-02-10'))
    assert r.status_code == 200
    assert MSG_REFUS_CREATION in html.unescape(r.data.decode('utf-8'))
    assert _lignes(isole) == avant == []

def test_mandat_sans_fin_versement_accepte_comme_avant(isole, app_test):
    _semer(isole, '2026-01-01', '')
    r = app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees('2026-03-10'))
    assert r.status_code == 302
    assert _dates(isole) == ['2026-03-10']

@pytest.mark.parametrize('jour', ['2026-03-01', '2026-12-31'], ids=['jour_du_debut', 'jour_de_la_fin'])
def test_bornes_du_mandat_incluses(isole, app_test, jour):
    _semer(isole, '2026-03-01', '2026-12-31')
    r = app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees(jour))
    assert r.status_code == 302
    assert _dates(isole) == [jour]

@pytest.mark.parametrize('aujourdhui,fin', [
    (_dt.date(2026, 6, 15), '2026-06-14'),
    (_dt.date(2026, 12, 15), '2026-12-14'),
], ids=['juin', 'decembre'])
def test_mandat_termine_hier_versement_pendant_le_mandat_refuse(
        isole, app_test, monkeypatch, aujourdhui, fin):
    _figer(monkeypatch, aujourdhui)
    _semer(isole, '2026-01-01', fin)
    r = app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees('2026-03-10'))
    assert r.status_code == 200
    assert MSG_REFUS_CREATION in html.unescape(r.data.decode('utf-8'))
    assert _lignes(isole) == []

@pytest.mark.parametrize('aujourdhui', [_dt.date(2026, 6, 15), _dt.date(2026, 12, 15)],
                         ids=['juin', 'decembre'])
def test_mandat_qui_finit_aujourd_hui_accepte(isole, app_test, monkeypatch, aujourdhui):
    _figer(monkeypatch, aujourdhui)
    _semer(isole, '2026-01-01', aujourdhui.isoformat())
    r = app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees('2026-03-10'))
    assert r.status_code == 302
    assert _dates(isole) == ['2026-03-10']
