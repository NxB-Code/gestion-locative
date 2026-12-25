"""Documentation retirée de la version publique."""
import datetime as _dt
import html
import io
import os
import sqlite3

import pytest

import helpers
from db.gestion_deleguee import _msg_date_plancher
from routes.locatif._vues_contextuelles import MESSAGE_RESULTAT_A_VERIFIER

MSG_VIDE = ("La date du versement est obligatoire (jour, mois et année valides). "
            "Rien n'a été enregistré.")

def _msg_illisible(saisie):
    return (f"La date du versement n'a pas pu être lue : « {saisie} ». "
            "Rien n'a été enregistré. Choisissez une date au format JJ/MM/AAAA.")

@pytest.fixture(params=['', '2026-12-31'], ids=['mandat_sans_fin', 'mandat_avec_fin'])
def contexte(request, db_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(helpers, 'UPLOAD_DIR', str(tmp_path / 'pieces'))

    class _Date(_dt.date):
        @classmethod
        def today(cls):
            return cls(2026, 6, 15)
    monkeypatch.setattr('routes.flux.date', _Date)
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('SOC-C2H', 'SCI C2H')")
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, "
        "archive, gestion_deleguee) VALUES ('BIEN-C2H', 'SOC-C2H', '1 rue C2H', 40.0, 0, 1)")
    conn.execute(
        "INSERT INTO gestionnaires (id_gestionnaire, nom, statut, date_creation) "
        "VALUES ('GES-C2H', 'Agence C2H', 'Actif', '2026-01-01T00:00:00')")
    conn.execute(
        "INSERT INTO bien_gestionnaires (id_bien, id_gestionnaire, date_debut_mandat, "
        "date_fin_mandat, type_mandat, notes) "
        "VALUES ('BIEN-C2H', 'GES-C2H', '2026-01-01', ?, 'gestion_locative', '')",
        (request.param,))
    conn.commit()
    conn.close()
    return db_test

def _donnees(date_versement, **plus):
    d = {
        'id_bien': 'BIEN-C2H', 'id_gestionnaire': 'GES-C2H',
        'date_versement': date_versement,
        'loyer_brut_encaisse': '1000.00', 'honoraires_gestionnaire': '90.00',
        'autres_retenues': '0.00', 'montant_net_recu': '910.00',
    }
    d.update(plus)
    return d

def _empreinte(db_path):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(
            "SELECT * FROM versements_gestionnaire ORDER BY id_versement").fetchall()
    finally:
        conn.close()

def _fichiers(tmp_path):
    racine = tmp_path / 'pieces'
    if not racine.exists():
        return []
    return sorted(os.path.relpath(os.path.join(d, f), racine)
                  for d, _, fs in os.walk(racine) for f in fs)

SAISIES_ILLISIBLES = ['demain', '20x6-05-01', '20250501', '2026-02-30', '2026-5-1']

@pytest.mark.parametrize('saisie', SAISIES_ILLISIBLES)
def test_creation_date_illisible_refusee_rien_enregistre(contexte, app_test, saisie):
    avant = _empreinte(contexte)
    r = app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees(saisie))
    assert r.status_code == 200
    assert _msg_illisible(saisie) in html.unescape(r.data.decode('utf-8'))
    assert _empreinte(contexte) == avant == []

def test_creation_date_vide_refusee(contexte, app_test):
    r = app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees(''))
    texte = html.unescape(r.data.decode('utf-8'))
    assert MSG_VIDE in texte
    assert 'Le logiciel démarre au' not in texte
    assert _empreinte(contexte) == []

def test_creation_avant_le_plancher_message_existant(contexte, app_test):
    r = app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees('2025-12-31'))
    texte = html.unescape(r.data.decode('utf-8'))
    assert _msg_date_plancher() in texte
    assert 'Le logiciel démarre au' in texte
    assert 'n\'a pas pu être lue' not in texte
    assert _empreinte(contexte) == []

def test_creation_date_valide_enregistree(contexte, app_test):
    r = app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees('2026-03-10'))
    assert r.status_code == 302
    lignes = _empreinte(contexte)
    assert len(lignes) == 1
    conn = sqlite3.connect(contexte)
    try:
        assert conn.execute(
            "SELECT date_versement FROM versements_gestionnaire").fetchone()[0] == '2026-03-10'
    finally:
        conn.close()

def _id_unique(db_path):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute("SELECT id_versement FROM versements_gestionnaire").fetchone()[0]
    finally:
        conn.close()

@pytest.mark.parametrize('saisie', SAISIES_ILLISIBLES)
def test_modification_date_illisible_refusee_rien_modifie(contexte, app_test, saisie):
    app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees('2026-03-10'))
    id_v = _id_unique(contexte)
    avant = _empreinte(contexte)
    r = app_test.post(f'/gestion-deleguee/versement/{id_v}/modifier',
                      data=_donnees(saisie, notes='modifie'))
    assert r.status_code == 200
    texte = html.unescape(r.data.decode('utf-8'))
    assert _msg_illisible(saisie) in texte

    assert "rattaché au bien à la date du versement" not in texte
    assert _empreinte(contexte) == avant

def test_modification_date_vide_refusee(contexte, app_test):
    app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees('2026-03-10'))
    id_v = _id_unique(contexte)
    avant = _empreinte(contexte)
    r = app_test.post(f'/gestion-deleguee/versement/{id_v}/modifier',
                      data=_donnees('', notes='modifie'))
    texte = html.unescape(r.data.decode('utf-8'))
    assert MSG_VIDE in texte
    assert "rattaché au bien à la date du versement" not in texte
    assert _empreinte(contexte) == avant

def test_modification_avant_le_plancher_message_existant(contexte, app_test):
    app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees('2026-03-10'))
    id_v = _id_unique(contexte)
    avant = _empreinte(contexte)
    r = app_test.post(f'/gestion-deleguee/versement/{id_v}/modifier',
                      data=_donnees('2025-12-31', notes='modifie'))
    texte = html.unescape(r.data.decode('utf-8'))
    assert _msg_date_plancher() in texte
    assert _empreinte(contexte) == avant

def test_modification_date_valide_enregistree(contexte, app_test):
    app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees('2026-03-10'))
    id_v = _id_unique(contexte)
    r = app_test.post(f'/gestion-deleguee/versement/{id_v}/modifier',
                      data=_donnees('2026-04-12', notes='modifie'))
    assert r.status_code == 302
    conn = sqlite3.connect(contexte)
    try:
        date_v, notes = conn.execute(
            "SELECT date_versement, notes FROM versements_gestionnaire").fetchone()
    finally:
        conn.close()
    assert (date_v, notes) == ('2026-04-12', 'modifie')

def _pdf():
    return (io.BytesIO(b'%PDF-1.4 piece de test'), 'cr_c2h.pdf')

@pytest.mark.parametrize('saisie', ['demain', '2026-02-30', '', '2025-12-31'])
def test_modification_refus_avec_piece_jointe_aucun_fichier_laisse(
        contexte, app_test, tmp_path, saisie):
    """Documentation retirée de la version publique."""
    app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees('2026-03-10'))
    id_v = _id_unique(contexte)
    avant_base = _empreinte(contexte)
    avant_fichiers = _fichiers(tmp_path)
    r = app_test.post(f'/gestion-deleguee/versement/{id_v}/modifier',
                      data=_donnees(saisie, pdf_cr=_pdf()),
                      content_type='multipart/form-data')
    texte = html.unescape(r.data.decode('utf-8'))
    attendu = (_msg_illisible(saisie) if saisie in ('demain', '2026-02-30')
               else MSG_VIDE if saisie == '' else _msg_date_plancher())
    assert attendu in texte
    assert html.unescape(MESSAGE_RESULTAT_A_VERIFIER) not in texte
    assert _fichiers(tmp_path) == avant_fichiers
    assert _empreinte(contexte) == avant_base

def test_modification_valide_avec_piece_jointe_ecrit_le_fichier(contexte, app_test, tmp_path):
    """Documentation retirée de la version publique."""
    app_test.post('/gestion-deleguee/versement/nouveau', data=_donnees('2026-03-10'))
    id_v = _id_unique(contexte)
    r = app_test.post(f'/gestion-deleguee/versement/{id_v}/modifier',
                      data=_donnees('2026-04-12', pdf_cr=_pdf()),
                      content_type='multipart/form-data')
    assert r.status_code == 302
    assert len(_fichiers(tmp_path)) == 1
