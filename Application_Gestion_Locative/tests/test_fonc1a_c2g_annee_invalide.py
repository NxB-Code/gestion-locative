"""Documentation retirée de la version publique."""
import datetime as _dt
import sqlite3

import pytest

MESSAGE = "Année invalide. Saisissez une valeur entre 1990 et 2099."

JOURS_FIGES = [
    (_dt.date(2026, 6, 15), 2026),
    (_dt.date(2026, 12, 15), 2026),
    (_dt.date(2027, 1, 3), 2027),
]

def _figer(monkeypatch, jour):
    class _Date(_dt.date):
        @classmethod
        def today(cls):
            return cls(jour.year, jour.month, jour.day)
    monkeypatch.setattr('routes.flux.date', _Date)

@pytest.fixture
def bien_delegue(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES ('SOC-C2G', 'SCI C2G')"
    )
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, "
        "archive, gestion_deleguee) VALUES ('BIEN-C2G', 'SOC-C2G', '1 rue C2G', 40.0, 0, 1)"
    )
    conn.commit()
    conn.close()
    return db_test

def _page(client, suite=''):
    r = client.get('/gestion-deleguee' + suite)
    assert r.status_code == 200
    return r.data.decode('utf-8')

@pytest.mark.parametrize('jour,attendue', JOURS_FIGES)
@pytest.mark.parametrize('valeur', ['abc', '1989', '2100', '', '20x6', '-5'])
def test_annee_invalide_affiche_le_message_et_l_annee_courante(
        app_test, monkeypatch, jour, attendue, valeur):
    _figer(monkeypatch, jour)
    html = _page(app_test, '?annee=' + valeur)
    assert MESSAGE in html
    assert f'option value="{attendue}" selected' in html

@pytest.mark.parametrize('valeur', ['1990', '2026', '2099'])
def test_annee_valide_aucun_message(bien_delegue, app_test, valeur):
    html = _page(app_test, '?annee=' + valeur)
    assert MESSAGE not in html
    assert f'Synthèse annuelle {valeur}' in html

@pytest.mark.parametrize('jour,attendue', JOURS_FIGES)
def test_sans_parametre_aucun_message(app_test, monkeypatch, jour, attendue):
    _figer(monkeypatch, jour)
    html = _page(app_test)
    assert MESSAGE not in html
    assert f'option value="{attendue}" selected' in html
