"""Documentation retirée de la version publique."""
import contextlib
import random
import re
import sqlite3
import struct

import pytest

import db.loyers as loyers
import db.ventilation_loyers as vl
from db import core as db_core
from db.alertes import vider_cache_alertes
from db.gestion import ouvrir_contentieux
from db.loyers import calculer_solde_chaine_independant, generer_flux_mensuels
from db.ventilation_loyers import (_ventiler_chaine_directe, ventilations_du_perimetre, ventiler_chaine_locataire)
from tests.test_ca1_ventilation_loyers import (MOIS, VARIANTES, P, _construire, _payer, _seed_locataire, _sql, _tx)

def _flask():
    import app as app_module
    return app_module.app

def _contexte(methode='GET'):
    return _flask().test_request_context('/', method=methode)

@contextlib.contextmanager
def _contexte_neuf(methode='GET'):
    """Documentation retirée de la version publique."""
    with _flask().app_context():
        with _flask().test_request_context('/', method=methode):
            yield

def _memo_range(g):
    """Documentation retirée de la version publique."""
    return getattr(g, vl._CLE_G_MEMO, None)

MOIS_TIRAGE = [f'2026-{m:02d}' for m in range(1, 13)]

def _peupler(c, hasard, stats):
    """Documentation retirée de la version publique."""
    c.execute("PRAGMA foreign_keys = OFF")
    c.execute("DELETE FROM flux_financiers")
    c.execute("DELETE FROM locataires")
    for i in range(hasard.randint(10, 18)):
        ouverture = hasard.choice([None, 0, 0, 30000, -45000, 12345])
        reprise = hasard.choice([None, None, None, '2026-03', '2026-06', '2026-09', '2027-01'])
        c.execute("INSERT INTO locataires (id_locataire, identite_complete, solde_ouverture) VALUES (?, 'Loc', ?)",
                  (f'L{i}', ouverture))
        stats['locataires'] += 1
        stats['ouverture_null'] += ouverture is None
        stats['ouverture_negative'] += (ouverture or 0) < 0
        nb = hasard.choice([0, 0, 1, 3, 6, 12])
        stats['sans_flux'] += nb == 0
        stats['reprise_sans_flux'] += nb == 0 and reprise is not None
        mois_tires = hasard.sample(MOIS_TIRAGE + [''], nb) + ([None] if hasard.random() < 0.15 else [])
        for rang, mois in enumerate(mois_tires):
            archive = hasard.choice([0, 0, 0, 1, None])
            encaisse = hasard.choice([0, 0, 64631, 30000, -30000, 150000])
            c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                      "charges_appelees, total_encaisse_reel, date_encaissement, archive) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                      (f'T-{i}-{rang}', mois, f'L{i}', hasard.choice([60000, 60000, 0, -10000, None]),
                       hasard.choice([4631, 0, None]), encaisse, hasard.choice(['', '2026-02-15', None]), archive))
            stats['archives'] += archive == 1
            stats['archive_null'] += archive is None
            stats['encaisse_negatif'] += encaisse < 0
            stats['mois_vide_ou_null'] += not mois
            stats['avoir'] += False
            stats['avant_reprise'] += bool(reprise) and archive == 0 and (mois or '') < reprise
        if reprise and nb and all((m or '') < reprise for m in mois_tires):
            stats['reprise_posterieure'] += 1
        c.execute("UPDATE locataires SET mois_reprise = ? WHERE id_locataire = ?", (reprise, f'L{i}'))
    for rang in range(hasard.choice([0, 1, 2])):
        c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                  "charges_appelees, total_encaisse_reel, archive) VALUES (?, ?, ?, 60000, 4631, 0, 0)",
                  (f'O-{rang}', f'2026-0{rang + 1}', hasard.choice(['FANTOME', None])))
        stats['orphelins'] += 1
    c.commit()

def test_v1_le_dictionnaire_du_perimetre_egale_la_ventilation_individuelle_sur_60_tirages(db_test):
    """Documentation retirée de la version publique."""
    stats = {k: 0 for k in ('locataires', 'ouverture_null', 'ouverture_negative', 'sans_flux', 'reprise_sans_flux',
                            'archives', 'archive_null', 'encaisse_negatif', 'mois_vide_ou_null', 'avant_reprise',
                            'reprise_posterieure', 'orphelins', 'avoir')}
    ecarts = []
    for tirage in range(60):
        hasard = random.Random(20261101 * 1000 + tirage)
        c = sqlite3.connect(db_test)
        c.row_factory = sqlite3.Row
        try:
            _peupler(c, hasard, stats)
            dictionnaire = ventilations_du_perimetre(c)
            ids = [r['id_locataire'] for r in c.execute("SELECT id_locataire FROM locataires")]
            assert sorted(dictionnaire) == sorted(ids)
            for ident in ids:
                individuel = ventiler_chaine_locataire(ident, conn=c)
                if dictionnaire[ident] != individuel:
                    ecarts.append((tirage, ident))
                assert dictionnaire[ident].solde_net == calculer_solde_chaine_independant(ident, conn=c)
            for inconnu in ('FANTOME', '', None):
                assert inconnu not in dictionnaire
        finally:
            c.close()
    assert ecarts == []
    assert stats['locataires'] >= 600
    for forme in ('ouverture_null', 'ouverture_negative', 'sans_flux', 'reprise_sans_flux', 'archives', 'archive_null',
                  'encaisse_negatif', 'mois_vide_ou_null', 'avant_reprise', 'reprise_posterieure', 'orphelins'):
        assert stats[forme] >= 20, (forme, stats)

def test_v1_ouverture_seule_reprise_et_orphelin_a_la_main(db_test):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db_test)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = OFF")
    for ident, ouverture in (('A', 25000), ('B', 0), ('C', -7000)):
        c.execute("INSERT INTO locataires (id_locataire, identite_complete, solde_ouverture) VALUES (?, 'x', ?)",
                  (ident, ouverture))
    for tx, mois, loc, enc, archive in (('B1', '2026-01', 'B', 0, 0), ('B2', '2026-02', 'B', 0, 0),
                                        ('B3', '2026-03', 'B', 0, 1), ('O1', '2026-01', 'FANTOME', 0, 0)):
        c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                  "charges_appelees, total_encaisse_reel, archive) VALUES (?, ?, ?, 60000, 4631, ?, ?)",
                  (tx, mois, loc, enc, archive))
    c.execute("UPDATE locataires SET mois_reprise = '2026-02' WHERE id_locataire = 'B'")
    c.commit()
    d = ventilations_du_perimetre(c)
    c.close()
    assert sorted(d) == ['A', 'B', 'C']
    assert d['A'].solde_net == 25000 and d['A'].mois == () and d['A'].reste_ouverture == 25000
    assert d['C'].solde_net == -7000 and d['C'].credit == 7000
    assert [m.id_transaction for m in d['B'].mois] == ['B2'] and d['B'].mois_reprise == '2026-02'
    assert d['B'].solde_net == P

PAGES_V2 = ['/flux', '/relances', '/aujourdhui', '/a-traiter', '/contentieux', '/locataires']

PAGES_SANS_VENTILATION = ['/biens']
RE_LOCATAIRES = 'solde_ouverture, mois_reprise FROM locataires'
RE_FLUX = 'f.date_encaissement FROM flux_financiers f'

def _semer_locataires(db_path, debut, fin):
    """Documentation retirée de la version publique."""
    for i in range(debut, fin):
        _seed_locataire(db_path, f'loc_v2_{i}', {0: 0, 1: 30000, 2: -20000, 3: 0}[i % 4])
    for mois in MOIS:
        generer_flux_mensuels(mois)
    for i in range(debut, fin):
        profil = i % 3
        for rang in range(1, 5):
            if profil == 0:
                _payer(f'loc_v2_{i}', rang, P)
            elif profil == 2 and rang <= 2:
                _payer(f'loc_v2_{i}', rang, 30000)

def _ouvrir_un_dossier_par_locataire(debut, fin):
    """Documentation retirée de la version publique."""
    for i in range(debut, fin):
        ouvrir_contentieux(f'loc_v2_{i}', 10000 + i)

def _mesurer_page(client, url, monkeypatch):
    """Documentation retirée de la version publique."""
    demandees, calculees, sql, profondeur = [], [], [], [0]
    reel_vcl, reel_vp, reel_connect = vl.ventiler_chaine_locataire, vl.ventiler_paiements, sqlite3.connect

    def vcl(identifiant, **kw):
        if profondeur[0] == 0:
            demandees.append(identifiant)
        profondeur[0] += 1
        try:
            return reel_vcl(identifiant, **kw)
        finally:
            profondeur[0] -= 1

    def vp(*a, **kw):
        calculees.append(1)
        return reel_vp(*a, **kw)

    def connecter(*a, **kw):
        c = reel_connect(*a, **kw)
        c.set_trace_callback(sql.append)
        return c

    with monkeypatch.context() as m:
        m.setattr(vl, 'ventiler_chaine_locataire', vcl)
        m.setattr(loyers, 'ventiler_chaine_locataire', vcl)
        m.setattr(vl, 'ventiler_paiements', vp)
        m.setattr(sqlite3, 'connect', connecter)
        vider_cache_alertes()
        reponse = client.get(url, follow_redirects=True)
    assert reponse.status_code == 200, url
    return (len(demandees), len(calculees), sum(RE_LOCATAIRES in s for s in sql), sum(RE_FLUX in s for s in sql))

@pytest.mark.parametrize('url', PAGES_V2)
def test_v2_nombre_de_ventilations_et_de_requetes_independant_de_n(app_test, db_test, monkeypatch, url):
    """Documentation retirée de la version publique."""
    _semer_locataires(db_test, 0, 3)
    if url == '/contentieux':
        _ouvrir_un_dossier_par_locataire(0, 3)
    demandees3, calculees3, req_loc3, req_flux3 = _mesurer_page(app_test, url, monkeypatch)
    _semer_locataires(db_test, 3, 12)
    if url == '/contentieux':
        _ouvrir_un_dossier_par_locataire(3, 12)
    demandees12, calculees12, req_loc12, req_flux12 = _mesurer_page(app_test, url, monkeypatch)
    assert demandees3 >= 3 and demandees12 >= 12
    assert (calculees3, calculees12) == (3, 12)
    assert (req_loc3, req_flux3) == (1, 1) and (req_loc12, req_flux12) == (1, 1)

@pytest.mark.parametrize('url', PAGES_SANS_VENTILATION)
def test_v2_une_page_qui_n_en_montre_rien_ne_ventile_pas(app_test, db_test, monkeypatch, url):
    """Documentation retirée de la version publique."""
    _semer_locataires(db_test, 0, 3)
    assert _mesurer_page(app_test, url, monkeypatch) == (0, 0, 0, 0)
    assert _mesurer_page(app_test, '/flux', monkeypatch)[1] == 3

LOC = 'loc_v3'

def _ecrire_paiement(db):
    _payer(LOC, 1, 30000)
    return -30000

def _ecrire_update_direct(db):
    _sql(db, "UPDATE flux_financiers SET total_encaisse_reel = total_encaisse_reel + 12345 WHERE id_transaction = ?",
         (_tx(LOC, 2),))
    return -12345

def _ecrire_ouverture(db):
    _sql(db, "UPDATE locataires SET solde_ouverture = 25000 WHERE id_locataire = ?", (LOC,))
    return 25000 - 10000

def _ecrire_archivage(db):
    _sql(db, "UPDATE flux_financiers SET archive = 1 WHERE id_transaction = ?", (_tx(LOC, 2),))
    return -P

def _ecrire_reprise(db):
    _sql(db, "UPDATE locataires SET mois_reprise = '2026-03' WHERE id_locataire = ?", (LOC,))
    return -2 * P

ECRIVAINS = {'paiement_detail': _ecrire_paiement, 'update_direct': _ecrire_update_direct,
             'solde_ouverture': _ecrire_ouverture, 'archivage': _ecrire_archivage, 'mois_reprise': _ecrire_reprise}

@pytest.mark.parametrize('lecture_avec_conn', [False, True], ids=['sans_conn', 'avec_conn'])
@pytest.mark.parametrize('famille', sorted(ECRIVAINS))
def test_v3_ecriture_commitee_puis_lecture_dans_la_meme_requete_est_fraiche(db_test, famille, lecture_avec_conn):
    """Documentation retirée de la version publique."""
    _construire(db_test, LOC, 10000)
    ecrire = ECRIVAINS[famille]
    conn = db_core.get_db() if lecture_avec_conn else None
    try:
        with _contexte() as _:
            from flask import g
            avant = ventiler_chaine_locataire(LOC, conn=conn)
            assert _memo_range(g) is not None
            assert avant.solde_net == 10000 + 4 * P
            variation = ecrire(db_test)
            apres = ventiler_chaine_locataire(LOC, conn=conn)
            assert apres.solde_net == avant.solde_net + variation
            assert apres != avant
            assert apres == _ventiler_chaine_directe(LOC)
            assert apres.solde_net == calculer_solde_chaine_independant(LOC)
    finally:
        if conn is not None:
            conn.close()

def test_v3_ecriture_commitee_sur_la_conn_passee_puis_lecture_est_fraiche(db_test):
    """Documentation retirée de la version publique."""
    _construire(db_test, LOC, 10000)
    conn = db_core.get_db()
    try:
        with _contexte() as _:
            from flask import g
            avant = ventiler_chaine_locataire(LOC, conn=conn)
            assert _memo_range(g) is not None
            conn.execute("UPDATE flux_financiers SET total_encaisse_reel = 9000 WHERE id_transaction = ?", (_tx(LOC, 3),))
            conn.commit()
            apres = ventiler_chaine_locataire(LOC, conn=conn)
            assert apres.solde_net == avant.solde_net - 9000
    finally:
        conn.close()

def test_v3_deux_ecritures_successives_deux_lectures_fraiches(db_test):
    """Documentation retirée de la version publique."""
    _construire(db_test, LOC, 0)
    with _contexte() as _:
        a = ventiler_chaine_locataire(LOC)
        _payer(LOC, 1, 10000)
        b = ventiler_chaine_locataire(LOC)
        _payer(LOC, 2, 20000)
        c = ventiler_chaine_locataire(LOC)
    assert (a.solde_net, b.solde_net, c.solde_net) == (4 * P, 4 * P - 10000, 4 * P - 30000)

def test_v3_une_lecture_sans_ecriture_ne_recalcule_pas(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _construire(db_test, LOC, 0)
    _seed_locataire(db_test, 'loc_v3_bis', 5000)
    calculs = []
    reel = vl.ventiler_paiements
    monkeypatch.setattr(vl, 'ventiler_paiements', lambda *a, **k: calculs.append(1) or reel(*a, **k))
    with _contexte() as _:
        for _tour in range(3):
            ventiler_chaine_locataire(LOC)
            ventiler_chaine_locataire('loc_v3_bis')
    assert len(calculs) == 2

def test_v3_compteur_d_entete_change_a_chaque_commit_modes_delete_et_fixtures(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    def compteur():
        with open(db_test, 'rb') as f:
            return struct.unpack('>I', f.read(100)[24:28])[0]
    for mode in ('delete', 'memory'):
        valeurs = [compteur()]
        for k in range(20):
            c = sqlite3.connect(db_test)
            c.execute(f"PRAGMA journal_mode={mode}")
            c.execute("UPDATE locataires SET solde_ouverture = ? WHERE id_locataire = 'inexistant'", (k,))
            c.execute("CREATE TABLE IF NOT EXISTS ca14a_t (a INTEGER)")
            c.execute("INSERT INTO ca14a_t VALUES (?)", (k,))
            c.commit()
            c.close()
            valeurs.append(compteur())
        assert all(b != a for a, b in zip(valeurs, valeurs[1:])), (mode, valeurs)
        c = sqlite3.connect(db_test)
        c.execute(f"PRAGMA journal_mode={mode}")
        c.execute("UPDATE ca14a_t SET a = a WHERE a = -1")
        c.commit()
        c.close()
        assert compteur() == valeurs[-1]

    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    assert vl._signature_de_la_base() == (db_test, compteur())
    w = sqlite3.connect(db_test)
    try:
        assert w.execute("PRAGMA journal_mode=WAL").fetchone()[0] == 'wal'
        w.execute("INSERT INTO ca14a_t VALUES (99)")
        w.commit()
        assert vl._signature_de_la_base() is None
    finally:
        w.close()

def test_v3_ecriture_commitee_pendant_le_calcul_du_perimetre_la_lecture_suivante_est_fraiche(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _construire(db_test, 'loc_s3', 0)
    reel = vl.ventilations_du_perimetre
    deja = []

    def calcul_puis_ecriture_concurrente(conn):
        resultat = reel(conn)
        if not deja:
            deja.append(1)
            _sql(db_test, "UPDATE flux_financiers SET total_encaisse_reel = 7000 WHERE id_transaction = ?",
                 (_tx('loc_s3', 1),))
        return resultat
    monkeypatch.setattr(vl, 'ventilations_du_perimetre', calcul_puis_ecriture_concurrente)
    with _contexte() as _:
        premiere = ventiler_chaine_locataire('loc_s3')
        seconde = ventiler_chaine_locataire('loc_s3')
    assert deja == [1]
    assert premiere.solde_net == 4 * P
    assert seconde.solde_net == 4 * P - 7000
    assert seconde == _ventiler_chaine_directe('loc_s3')

def test_v4_borne_vide_n_est_jamais_servie_par_le_memo(db_test):
    """Documentation retirée de la version publique."""
    _construire(db_test, 'loc_s5', 0)
    with _contexte() as _:
        complete = ventiler_chaine_locataire('loc_s5')
        assert len(complete.mois) == 4
        bornee = ventiler_chaine_locataire('loc_s5', jusqu_au_mois='')
        assert bornee == _ventiler_chaine_directe('loc_s5', jusqu_au_mois='')
        assert bornee != complete and bornee.mois == ()

@pytest.mark.parametrize('forme', ['actif', 'archive_sorti'])
def test_m1_donnee_illisible_chez_un_autre_locataire_ne_casse_pas_un_locataire_sain(app_test, db_test, monkeypatch,
                                                                                    caplog, forme):
    """Documentation retirée de la version publique."""
    import logging
    _construire(db_test, 'loc_sain', 0)
    _seed_locataire(db_test, 'loc_casse', 0)
    _sql(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                  "charges_appelees, total_encaisse_reel, archive) VALUES ('X-casse', '2026-01', 'loc_casse', '12,50', 0, 0, 0)")
    if forme == 'archive_sorti':
        _sql(db_test, "UPDATE locataires SET archive = 1, statut_locataire = 'Sorti' WHERE id_locataire = 'loc_casse'")
    urls = ('/locataires/loc_sain/modifier?vue_fiche=lecture', '/locataires/loc_sain/sortie', '/locataires/loc_sain/sortie/bilan')
    codes = {}
    for actif in (False, True):
        monkeypatch.setattr(vl, '_MEMO_ACTIF', actif)
        codes[actif] = []
        for url in urls:
            vider_cache_alertes()
            codes[actif].append(app_test.get(url).status_code)
    assert codes[True] == codes[False] == [200, 200, 200]

    for actif in (False, True):
        monkeypatch.setattr(vl, '_MEMO_ACTIF', actif)
        with _contexte_neuf():
            with pytest.raises(ValueError):
                ventiler_chaine_locataire('loc_casse')

    monkeypatch.setattr(vl, '_MEMO_ACTIF', True)
    essais = []
    reel = vl.ventilations_du_perimetre
    monkeypatch.setattr(vl, 'ventilations_du_perimetre', lambda conn: essais.append(1) or reel(conn))
    caplog.clear()
    with caplog.at_level(logging.ERROR, logger='db.ventilation_loyers'):
        with _contexte_neuf():
            from flask import g
            vues = [ventiler_chaine_locataire('loc_sain') for _ in range(4)]
            assert _memo_range(g) is None and getattr(g, vl._CLE_G_ECHEC) is True
    assert len(essais) == 1
    assert all(v == _ventiler_chaine_directe('loc_sain') for v in vues)
    erreurs = [r for r in caplog.records if r.name == 'db.ventilation_loyers' and r.levelno == logging.ERROR]
    assert len(erreurs) == 1 and erreurs[0].exc_info and erreurs[0].exc_info[0] is ValueError

    message = erreurs[0].getMessage()
    assert 'loc_sain' not in message and 'loc_casse' not in message and '12,50' not in message
    assert '2 locataires' in message

    with _contexte_neuf():
        ventiler_chaine_locataire('loc_sain')
    assert len(essais) == 2

def _casser_le_perimetre(db_test):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, 'loc_casse', 0)
    _sql(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                  "charges_appelees, total_encaisse_reel, archive) VALUES ('X-casse', '2026-01', 'loc_casse', '12,50', 0, 0, 0)")

@pytest.mark.parametrize('avec_conn', [False, True], ids=['sans_conn', 'avec_conn'])
def test_m1_repli_apres_memo_chaud_rend_l_etat_frais(db_test, avec_conn):
    """Documentation retirée de la version publique."""
    _construire(db_test, 'loc_sain', 0)
    conn = db_core.get_db() if avec_conn else None
    try:
        with _contexte_neuf():
            from flask import g
            avant = ventiler_chaine_locataire('loc_sain', conn=conn)
            assert _memo_range(g) is not None
            _casser_le_perimetre(db_test)
            _payer('loc_sain', 1, 10000)
            apres = ventiler_chaine_locataire('loc_sain', conn=conn)
            assert getattr(g, vl._CLE_G_ECHEC, False) is True
            assert apres.solde_net == avant.solde_net - 10000
            assert apres == _ventiler_chaine_directe('loc_sain')
            assert ventiler_chaine_locataire('loc_sain', conn=conn) == apres
    finally:
        if conn is not None:
            conn.close()

def test_m1_erreur_passagere_du_perimetre_ne_sert_rien_de_perime(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _construire(db_test, 'loc_s7', 0)
    reel = vl.ventilations_du_perimetre
    tours = []

    def perimetre_puis_verrou(conn):
        tours.append(1)
        if len(tours) == 2:
            raise sqlite3.OperationalError('database is locked')
        return reel(conn)
    monkeypatch.setattr(vl, 'ventilations_du_perimetre', perimetre_puis_verrou)
    with _contexte_neuf():
        a = ventiler_chaine_locataire('loc_s7')
        _payer('loc_s7', 2, 5000)
        b = ventiler_chaine_locataire('loc_s7')
        _payer('loc_s7', 3, 6000)
        c = ventiler_chaine_locataire('loc_s7')
    assert (b.solde_net, c.solde_net) == (a.solde_net - 5000, a.solde_net - 11000)
    assert len(tours) == 2

@pytest.mark.parametrize('methode,memo', [('GET', True), ('HEAD', True), ('POST', False), ('PUT', False),
                                          ('DELETE', False), ('PATCH', False)])
def test_v4_le_memo_n_existe_qu_en_get_et_head(db_test, monkeypatch, methode, memo):
    """Documentation retirée de la version publique."""
    _construire(db_test, LOC, 0)
    lectures = []
    reel = vl._signature_de_la_base
    monkeypatch.setattr(vl, '_signature_de_la_base', lambda: lectures.append(1) or reel())
    with _contexte(methode) as _:
        from flask import g
        avant = ventiler_chaine_locataire(LOC)
        _payer(LOC, 1, 10000)
        apres = ventiler_chaine_locataire(LOC)
        assert apres.solde_net == avant.solde_net - 10000
        assert (_memo_range(g) is not None) is memo
    assert (len(lectures) > 0) is memo

def test_v4_hors_requete_aucun_memo_et_aucune_erreur(db_test):
    """Documentation retirée de la version publique."""
    _construire(db_test, LOC, 0)
    from flask import has_request_context
    assert not has_request_context()
    avant = ventiler_chaine_locataire(LOC)
    _payer(LOC, 1, 10000)
    assert ventiler_chaine_locataire(LOC).solde_net == avant.solde_net - 10000

def test_v4_borne_jusqu_au_mois_contourne_le_memo(db_test):
    """Documentation retirée de la version publique."""
    _construire(db_test, LOC, 0)
    with _contexte() as _:
        complete = ventiler_chaine_locataire(LOC)
        bornee = ventiler_chaine_locataire(LOC, jusqu_au_mois='2026-02')
        assert len(complete.mois) == 4 and len(bornee.mois) == 2
        assert bornee == _ventiler_chaine_directe(LOC, jusqu_au_mois='2026-02')

def test_v4_identifiant_inconnu_vide_ou_non_texte(db_test):
    """Documentation retirée de la version publique."""
    _construire(db_test, LOC, 0)
    _seed_locataire(db_test, '777', 4200)
    with _contexte() as _:
        assert ventiler_chaine_locataire(LOC) is not None
        assert ventiler_chaine_locataire('INCONNU') is None
        assert ventiler_chaine_locataire('') is None and ventiler_chaine_locataire(None) is None
        assert ventiler_chaine_locataire(12345) is None
        assert _ventiler_chaine_directe(777).solde_net == 4200
        assert ventiler_chaine_locataire(777) == _ventiler_chaine_directe(777)
        assert ventiler_chaine_locataire('777').solde_net == 4200

def test_signature_illisible_ou_non_sqlite_coupe_le_memo(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    absent = str(tmp_path / 'absent.db')
    court = tmp_path / 'court.db'
    court.write_bytes(b'SQLite format 3\x00' + b'\x00' * 40)
    autre = tmp_path / 'autre.db'
    autre.write_bytes(b'Pas une base SQLite.\x00' + b'\x00' * 200)
    for chemin in (absent, str(court), str(autre)):
        monkeypatch.setattr(db_core, 'DB_PATH', chemin)
        assert vl._signature_de_la_base() is None, chemin

def test_v6_conn_sans_attribut_in_transaction_n_est_pas_servie_par_le_memo(db_test):
    """Documentation retirée de la version publique."""
    _construire(db_test, LOC, 0)
    reelle = db_core.get_db()

    class Mandataire:
        def execute(self, *args):
            return reelle.execute(*args)
    try:
        with _contexte() as _:
            from flask import g
            vue = ventiler_chaine_locataire(LOC, conn=Mandataire())
            assert vue == _ventiler_chaine_directe(LOC)
            assert _memo_range(g) is None
    finally:
        reelle.close()

PAGES_V5 = ['/flux', '/relances', '/aujourdhui', '/a-traiter', '/biens', '/locataires']

def _normaliser(html):
    texte = html.decode('utf-8', 'replace')
    texte = re.sub(r'csrf-token" content="[^"]*"', 'csrf-token', texte)
    texte = re.sub(r'name="csrf_token"[^>]*>', '', texte)
    texte = re.sub(r'[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27}', 'JETON_SIGNE', texte)
    texte = re.sub(r'\d{2}:\d{2}:\d{2}', 'HH:MM:SS', texte)
    return texte

def _plat(texte):
    return re.sub(r'[\s  ]+', ' ', texte)

def _semis_v5(db_test):
    """Documentation retirée de la version publique."""
    from datetime import date, timedelta
    _seed_locataire(db_test, 'loc_v5_courant', 0)
    generer_flux_mensuels((date.today().replace(day=1) - timedelta(days=1)).strftime('%Y-%m'))
    for nom, ident in (('inv', 'loc_v5_inv'), ('ann', 'loc_v5_ann'), ('ouv_neg', 'loc_v5_neg'), ('rep', 'loc_v5_rep')):
        ouverture, preparation, *_ = VARIANTES[nom]
        _construire(db_test, ident, ouverture)
        preparation(db_test, ident)
    _construire(db_test, 'loc_v5_repris', 20000)
    _payer('loc_v5_repris', 3, 30000)
    _sql(db_test, "UPDATE locataires SET mois_reprise = '2026-03' WHERE id_locataire = 'loc_v5_repris'")

@pytest.mark.parametrize('url', PAGES_V5)
def test_v5_pages_identiques_a_l_octet_memo_active_ou_desactive(app_test, db_test, monkeypatch, url):
    """Documentation retirée de la version publique."""
    _semis_v5(db_test)
    rendus, lectures = {}, {}
    for actif in (False, True):
        monkeypatch.setattr(vl, '_MEMO_ACTIF', actif)
        compteur = []
        reel = vl._ventilation_du_memo
        with monkeypatch.context() as m:
            m.setattr(vl, '_ventilation_du_memo', lambda *a, **k: compteur.append(1) or reel(*a, **k))
            vider_cache_alertes()
            app_test.get(url, follow_redirects=True)
            del compteur[:]
            vider_cache_alertes()
            reponse = app_test.get(url, follow_redirects=True)
        assert reponse.status_code == 200
        rendus[actif] = _normaliser(reponse.get_data())
        lectures[actif] = len(compteur)
    assert lectures[False] == 0
    assert (lectures[True] > 0) == (url not in PAGES_SANS_VENTILATION)
    assert rendus[False] == rendus[True]
    assert len(rendus[True]) > 2000
    plat = _plat(rendus[True])

    attendus = {'/flux': ['785,24', '138,93'], '/relances': ['785,24', '1 738,93', '1 885,24'],
                '/aujourdhui': ['646,31'], '/a-traiter': ['Locataire CA1', '3231.55'], '/biens': ['1 rue CA1'],
                '/locataires': ['785,24', '1 738,93', '1 885,24', '1 192,62']}
    for fragment in attendus[url]:
        assert fragment in plat, (url, fragment)

def test_v6_conn_en_transaction_voit_sa_propre_ecriture_non_commitee(db_test):
    """Documentation retirée de la version publique."""
    _construire(db_test, LOC, 0)
    conn = db_core.get_db()
    try:
        with _contexte() as _:
            from flask import g
            avant = ventiler_chaine_locataire(LOC)
            assert _memo_range(g) is not None
            conn.execute("UPDATE flux_financiers SET total_encaisse_reel = 5000 WHERE id_transaction = ?", (_tx(LOC, 1),))
            assert conn.in_transaction
            vue = ventiler_chaine_locataire(LOC, conn=conn)
            assert vue.solde_net == avant.solde_net - 5000
            assert ventiler_chaine_locataire(LOC) == avant
            conn.rollback()
            assert not conn.in_transaction
            assert ventiler_chaine_locataire(LOC, conn=conn) == avant
    finally:
        conn.close()

def test_v6_conn_hors_transaction_sur_la_base_courante_est_servie_par_le_memo(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _construire(db_test, LOC, 0)
    calculs = []
    reel = vl.ventiler_paiements
    monkeypatch.setattr(vl, 'ventiler_paiements', lambda *a, **k: calculs.append(1) or reel(*a, **k))
    conn = db_core.get_db()
    try:
        with _contexte() as _:
            ventiler_chaine_locataire(LOC)
            ventiler_chaine_locataire(LOC, conn=conn)
            ventiler_chaine_locataire(LOC, conn=conn)
    finally:
        conn.close()
    assert len(calculs) == 1

def test_v7_deux_requetes_successives_recalculent_meme_sans_ecriture(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _construire(db_test, LOC, 0)
    _seed_locataire(db_test, 'loc_v7_bis', 5000)
    calculs = []
    reel = vl.ventiler_paiements
    monkeypatch.setattr(vl, 'ventiler_paiements', lambda *a, **k: calculs.append(1) or reel(*a, **k))
    for _requete in range(2):
        with _contexte() as _:
            ventiler_chaine_locataire(LOC)
            ventiler_chaine_locataire('loc_v7_bis')
    assert len(calculs) == 4

def test_v7_un_paiement_entre_deux_requetes_est_vu_par_la_seconde(app_test, db_test):
    """Documentation retirée de la version publique."""
    _construire(db_test, LOC, 0)

    def lire():
        vider_cache_alertes()
        return _plat(re.sub(r'<[^>]+>', ' ', app_test.get('/flux', follow_redirects=True).get_data(as_text=True)))
    avant = lire()
    assert '2 585,24' in avant and '2 485,24' not in avant
    _payer(LOC, 1, 10000)
    apres = lire()
    assert '2 485,24' in apres

def test_v8_en_wal_le_memo_est_coupe_et_la_lecture_reste_fraiche(db_test):
    """Documentation retirée de la version publique."""
    _construire(db_test, LOC, 0)
    w = sqlite3.connect(db_test)
    try:
        assert w.execute("PRAGMA journal_mode=WAL").fetchone()[0] == 'wal'
        with _contexte() as _:
            from flask import g
            avant = ventiler_chaine_locataire(LOC)
            assert _memo_range(g) is None
            w.execute("UPDATE flux_financiers SET total_encaisse_reel = 7000 WHERE id_transaction = ?", (_tx(LOC, 1),))
            w.commit()
            apres = ventiler_chaine_locataire(LOC)
            assert apres.solde_net == avant.solde_net - 7000
    finally:
        w.close()

def test_v9_conn_d_une_autre_base_n_est_pas_servie_par_le_memo_de_la_base_courante(db_test, tmp_path):
    """Documentation retirée de la version publique."""
    autre = str(tmp_path / 'autre_base.db')
    import shutil
    shutil.copyfile(db_test, autre)
    _seed_locataire(db_test, 'loc_commun', 10000)
    _seed_locataire(autre, 'loc_commun', 50000)
    _seed_locataire(autre, 'loc_seulement_b', 777)
    conn_b = sqlite3.connect(autre)
    conn_b.row_factory = sqlite3.Row
    memoire = sqlite3.connect(':memory:')
    memoire.row_factory = sqlite3.Row
    memoire.executescript(
        "CREATE TABLE locataires (id_locataire TEXT PRIMARY KEY, solde_ouverture INTEGER, mois_reprise TEXT);"
        "CREATE TABLE flux_financiers (id_transaction TEXT PRIMARY KEY, id_locataire TEXT, mois_facturation TEXT, "
        "loyer_hc_appele INTEGER, charges_appelees INTEGER, total_encaisse_reel INTEGER, date_encaissement TEXT, "
        "archive INTEGER DEFAULT 0, "
        "remise_base INTEGER NOT NULL DEFAULT 0 CHECK (typeof(remise_base) = 'integer' AND remise_base >= 0), "
        "remise_taxe INTEGER NOT NULL DEFAULT 0 CHECK (typeof(remise_taxe) = 'integer' AND remise_taxe >= 0), "
        "date_remise TEXT DEFAULT NULL CHECK (date_remise IS NULL OR date(date_remise) IS date_remise), "

        "taux_tva_pdm INTEGER DEFAULT NULL, tva_appelee INTEGER NOT NULL DEFAULT 0, tva_base_ht INTEGER DEFAULT NULL);"
        "INSERT INTO locataires VALUES ('loc_commun', 90000, NULL);")
    try:
        with _contexte() as _:
            from flask import g
            assert ventiler_chaine_locataire('loc_commun').solde_net == 10000
            assert _memo_range(g) is not None
            assert ventiler_chaine_locataire('loc_commun', conn=conn_b).solde_net == 50000
            assert ventiler_chaine_locataire('loc_seulement_b', conn=conn_b).solde_net == 777
            assert ventiler_chaine_locataire('loc_seulement_b') is None
            assert ventiler_chaine_locataire('loc_commun', conn=memoire).solde_net == 90000
            assert ventiler_chaine_locataire('loc_commun').solde_net == 10000
    finally:
        conn_b.close()
        memoire.close()

def test_v9_la_meme_base_ecrite_autrement_est_reconnue_comme_la_base_courante(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import os
    _construire(db_test, LOC, 0)
    graphies = [db_test.replace('\\', '/')]
    if os.name == 'nt':
        graphies.append(db_test[0].swapcase() + db_test[1:])
    for graphie in graphies:
        monkeypatch.setattr(db_core, 'DB_PATH', db_test)
        conn = db_core.get_db()
        monkeypatch.setattr(db_core, 'DB_PATH', graphie)
        calculs = []
        reel = vl.ventiler_paiements
        with monkeypatch.context() as m:
            m.setattr(vl, 'ventiler_paiements', lambda *a, **k: calculs.append(1) or reel(*a, **k))
            try:
                with _contexte() as _:
                    ventiler_chaine_locataire(LOC, conn=conn)
                    ventiler_chaine_locataire(LOC, conn=conn)
            finally:
                conn.close()
        assert len(calculs) == 1, graphie

def test_v9_la_base_courante_change_dans_la_requete_le_chemin_fait_partie_de_la_signature(db_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import shutil
    autre = str(tmp_path / 'autre_base_courante.db')
    shutil.copyfile(db_test, autre)
    _seed_locataire(db_test, 'loc_commun', 10000)
    _seed_locataire(autre, 'loc_commun', 50000)
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    signature_a = vl._signature_de_la_base()
    monkeypatch.setattr(db_core, 'DB_PATH', autre)
    signature_b = vl._signature_de_la_base()
    assert signature_a[1] == signature_b[1] and signature_a != signature_b
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    with _contexte() as _:
        from flask import g
        assert ventiler_chaine_locataire('loc_commun').solde_net == 10000
        assert _memo_range(g) is not None
        monkeypatch.setattr(db_core, 'DB_PATH', autre)
        assert ventiler_chaine_locataire('loc_commun').solde_net == 50000

def test_parite_sommes_dues_et_solde_dans_une_requete_get(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db.entites import get_solde_locataire
    _construire(db_test, LOC, 15000)
    _payer(LOC, 2, 40000)
    direct = vl.sommes_dues(_ventiler_chaine_directe(LOC), '2026-04')
    with _contexte() as _:
        assert vl.sommes_dues_locataire(LOC, dernier_mois_echu='2026-04') == direct
        fiche = get_solde_locataire(LOC)
        assert fiche['solde_du'] == calculer_solde_chaine_independant(LOC)
        with monkeypatch.context() as m:
            m.setattr(vl, '_MEMO_ACTIF', False)
            assert get_solde_locataire(LOC) == fiche
        _payer(LOC, 3, 20000)
        assert vl.sommes_dues_locataire(LOC, dernier_mois_echu='2026-04') == vl.sommes_dues(
            _ventiler_chaine_directe(LOC), '2026-04')
        assert vl.sommes_dues_locataire(LOC, dernier_mois_echu='2026-04')['total_du'] != direct['total_du']
