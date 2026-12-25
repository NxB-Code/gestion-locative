"""Documentation retirée de la version publique."""
import sqlite3

import pytest

@pytest.fixture
def isole(tmp_path, monkeypatch, db_test):
    """Documentation retirée de la version publique."""
    from db import backup
    donnees = tmp_path / 'donnees'
    monkeypatch.setattr(backup, '_dossier_donnees', lambda: str(donnees))
    return backup, donnees

def _marqueur_existe(backup):
    import os
    return os.path.exists(backup._chemin_marqueur_en_attente())

def test_p1_fichier_vide_refuse_sans_marqueur(isole, tmp_path, db_test):
    backup, _ = isole
    vide = tmp_path / 'vide.db'
    vide.write_bytes(b'')
    avant = open(db_test, 'rb').read()
    res = backup.preparer_restauration(vide)
    assert res['ok'] is False and res['marqueur'] is None
    assert 'vide' in res['motif']
    assert not _marqueur_existe(backup)
    assert open(db_test, 'rb').read() == avant

def test_p2_base_etrangere_refusee_motif_nomme_les_tables(isole, tmp_path):
    backup, _ = isole
    etranger = tmp_path / 'etranger.db'
    c = sqlite3.connect(etranger)
    c.execute('create table x(id integer)')
    c.commit()
    c.close()
    res = backup.preparer_restauration(etranger)
    assert res['ok'] is False and res['marqueur'] is None
    for t in ('locataires', 'biens', 'societes', 'schema_migrations'):
        assert t in res['motif']
    assert not _marqueur_existe(backup)

def test_p2b_une_seule_table_manquante_est_nommee(isole, tmp_path, db_test):
    backup, _ = isole
    partiel = tmp_path / 'partiel.db'
    import shutil
    shutil.copyfile(db_test, partiel)
    c = sqlite3.connect(partiel)
    c.execute('PRAGMA foreign_keys=OFF')
    c.execute('DROP TABLE schema_migrations')
    c.commit()
    c.close()
    res = backup.preparer_restauration(partiel)
    assert res['ok'] is False
    assert 'schema_migrations' in res['motif'] and 'locataires' not in res['motif']

def test_p3_vraie_base_du_logiciel_acceptee(isole, tmp_path, db_test):
    backup, _ = isole
    copie = tmp_path / 'sauvegarde.db'
    import shutil
    shutil.copyfile(db_test, copie)
    res = backup.preparer_restauration(copie)
    assert res['ok'] is True and res['marqueur'] is not None
    assert _marqueur_existe(backup)

def test_p4_base_sans_aucun_locataire_acceptee(isole, tmp_path, db_test):
    backup, _ = isole
    copie = tmp_path / 'neuf.db'
    import shutil
    shutil.copyfile(db_test, copie)
    c = sqlite3.connect(copie)
    assert c.execute('SELECT COUNT(*) FROM locataires').fetchone()[0] == 0
    c.close()
    assert backup.preparer_restauration(copie)['ok'] is True

def test_p5_refus_ne_modifie_pas_le_candidat(isole, tmp_path):
    """Documentation retirée de la version publique."""
    backup, _ = isole
    etranger = tmp_path / 'etranger2.db'
    c = sqlite3.connect(etranger)
    c.execute('create table x(id integer)')
    c.commit()
    c.close()
    avant = etranger.read_bytes()
    backup.preparer_restauration(etranger)
    assert etranger.read_bytes() == avant

MSG = "Ce loyer est annulé : aucune quittance ne peut être émise."

@pytest.fixture
def loyer_paye(app_test, db_test):
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES ('soc_h12', 'SCI H12')")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base, "
                 "charges_base) VALUES ('bien_h12', 'soc_h12', '1 rue Test', 42.0, 70000, 10000)")
    conn.execute("INSERT OR IGNORE INTO locataires (id_locataire, id_bien_affecte, identite_complete, email_contact, "
                 "consentement_email, statut_locataire, date_entree_bail, date_expiration_bail, loyer_hc_bail, "
                 "charges_bail, depot_garantie, loyer_hc_indexe) VALUES ('loc_h12', 'bien_h12', 'locataire H12', "
                 "'h12@example.test', 1, 'Actif', '2026-01-01', '2026-12-31', 70000, 10000, 70000, 70000)")
    conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                 "charges_appelees, total_appele, total_encaisse_reel, date_encaissement, solde_comptable, "
                 "statut_paiement, type_document, numero_quittance, archive) VALUES ('Q-H12', '2026-01', 'loc_h12', "
                 "70000, 10000, 80000, 80000, '2026-01-05', 0, 'Soldé', 'Quittance', 'Q-2026-01-H12', 0)")
    conn.commit()
    conn.close()
    return 'Q-H12'

def _archiver(db_test, id_t):
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE flux_financiers SET archive=1 WHERE id_transaction=?", (id_t,))
    conn.commit()
    conn.close()

@pytest.fixture
def espion(monkeypatch):
    appels = []
    from routes import flux

    def faux(id_t, force=False, document=None):
        appels.append((id_t, force))
        return {'ok': True, 'dest': 'x@example.test'}
    monkeypatch.setattr(flux, 'envoyer_quittance_email', faux)
    return appels

def test_q2_temoin_loyer_non_archive_apercu_et_pdf_200(app_test, loyer_paye):
    assert app_test.get(f'/quittances/{loyer_paye}').status_code == 200
    from pdf_service import get_pdf_engine
    if get_pdf_engine():
        assert app_test.get(f'/quittances/{loyer_paye}/pdf').status_code == 200

def test_q1_apercu_archive_404(app_test, db_test, loyer_paye):
    _archiver(db_test, loyer_paye)
    assert app_test.get(f'/quittances/{loyer_paye}').status_code == 404

def test_q1_pdf_archive_404(app_test, db_test, loyer_paye):
    _archiver(db_test, loyer_paye)
    assert app_test.get(f'/quittances/{loyer_paye}/pdf').status_code == 404

def test_q1_pdf_archive_404_meme_sans_moteur_pdf(app_test, db_test, loyer_paye, monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: None)
    _archiver(db_test, loyer_paye)
    assert app_test.get(f'/quittances/{loyer_paye}/pdf').status_code == 404

def test_q1_envoi_archive_sans_appel_et_avec_message(app_test, db_test, loyer_paye, espion):
    _archiver(db_test, loyer_paye)
    rep = app_test.post(f'/quittances/{loyer_paye}/envoyer')
    assert rep.status_code == 302 and '/flux' in rep.headers['Location']
    assert espion == []
    with app_test.session_transaction() as s:
        assert MSG in [m for _, m in s['_flashes']]

def test_q1_envoi_apercu_get_archive_redirige(app_test, db_test, loyer_paye, espion):
    _archiver(db_test, loyer_paye)
    assert app_test.get(f'/quittances/{loyer_paye}/envoyer').status_code == 302
    assert espion == []

def test_q2_temoin_envoi_non_archive_appelle_le_service(app_test, loyer_paye, espion):
    app_test.post(f'/quittances/{loyer_paye}/envoyer')
    assert espion == [(loyer_paye, True)]

def test_q3_fonction_d_envoi_refuse_un_flux_archive(db_test, loyer_paye, monkeypatch):
    """Documentation retirée de la version publique."""
    import helpers
    _archiver(db_test, loyer_paye)
    res = helpers.envoyer_quittance_email(loyer_paye, force=True)
    assert res['ok'] is False and res['erreur'] == MSG

def test_q4_get_transaction_continue_de_lire_un_flux_archive(db_test, loyer_paye):
    """Documentation retirée de la version publique."""
    from database import get_transaction
    _archiver(db_test, loyer_paye)
    t = get_transaction(loyer_paye)
    assert t is not None and t['archive'] == 1
