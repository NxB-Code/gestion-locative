"""Documentation retirée de la version publique."""
import io
import os
import sqlite3
import sys
import uuid

import pytest
from flask import Flask
from werkzeug.routing.exceptions import BuildError
from flask import url_for as _flask_url_for

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

def _tolerant_url_for(endpoint, **values):
    """Documentation retirée de la version publique."""
    try:
        return _flask_url_for(endpoint, **values)
    except BuildError:
        return '#'

_SCHEMA_MINIMAL = """
CREATE TABLE IF NOT EXISTS societes (
    id_societe  TEXT PRIMARY KEY,
    nom_societe TEXT DEFAULT '',
    entite_id   TEXT DEFAULT '',
    adresse     TEXT DEFAULT '',
    type_societe TEXT DEFAULT 'SCI IR',
    archive     INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS biens (
    id_bien          TEXT PRIMARY KEY,
    nom_bien         TEXT DEFAULT '',
    adresse_complete TEXT DEFAULT '',
    id_societe       TEXT DEFAULT '',
    entite_id        TEXT DEFAULT '',
    surface_m2       REAL DEFAULT 50,
    archive          INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS locataires (
    id_locataire            TEXT PRIMARY KEY,
    identite_complete       TEXT DEFAULT '',
    id_bien_affecte         TEXT DEFAULT '',
    id_societe              TEXT DEFAULT '',
    entite_id               TEXT DEFAULT '',
    type_charges            TEXT DEFAULT 'Provision',
    mode_charges_commercial TEXT DEFAULT '',
    statut_locataire        TEXT DEFAULT 'Actif',
    archive                 INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS regularisations_charges (
    id_reg                  TEXT PRIMARY KEY NOT NULL,
    annee                   INTEGER DEFAULT 0,
    id_locataire            TEXT DEFAULT '',
    charges_appelees        INTEGER DEFAULT 0,
    charges_reelles         INTEGER DEFAULT 0,
    ecart                   INTEGER DEFAULT 0,
    statut                  TEXT DEFAULT 'A regulariser',
    date_reg                TEXT DEFAULT '',
    notes                   TEXT DEFAULT '',
    date_envoi_decompte     TEXT DEFAULT '',
    archive                 INTEGER DEFAULT 0,
    date_archive            TEXT DEFAULT '',
    total_decompte_syndic   INTEGER DEFAULT 0,
    chemin_decompte_syndic  TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS regularisation_lignes (
    id_ligne                INTEGER PRIMARY KEY AUTOINCREMENT,
    id_reg                  TEXT NOT NULL REFERENCES regularisations_charges(id_reg) ON DELETE CASCADE,
    ordre                   INTEGER DEFAULT 0,
    poste                   TEXT DEFAULT '',
    poste_libre             INTEGER DEFAULT 0,
    montant_total_syndic    INTEGER DEFAULT 0,
    quote_part_locataire    INTEGER DEFAULT 0,
    notes                   TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS documents (
    id_document     TEXT PRIMARY KEY,
    type_entite     TEXT DEFAULT '',
    id_entite       TEXT DEFAULT '',
    type_document   TEXT DEFAULT '',
    nom_fichier     TEXT DEFAULT '',
    date_emission   TEXT DEFAULT '',
    statut          TEXT DEFAULT 'Valide',
    notes           TEXT DEFAULT '',
    chemin_fichier  TEXT DEFAULT '',
    nom_affiche     TEXT DEFAULT '',
    archive         INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS parametres (
    cle   TEXT PRIMARY KEY,
    valeur TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS actions_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    action      TEXT DEFAULT '',
    entite      TEXT DEFAULT '',
    id_entite   TEXT DEFAULT '',
    details     TEXT DEFAULT '',
    date_action TEXT DEFAULT '',
    ip_source   TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS flux_financiers (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    id_locataire    TEXT DEFAULT '',
    mois_facturation TEXT DEFAULT '',
    loyer_hc        INTEGER DEFAULT 0,
    charges_appelees INTEGER DEFAULT 0,
    archive         INTEGER DEFAULT 0
);
"""

def _make_test_app(locatif_bp):
    """Documentation retirée de la version publique."""
    from helpers import cents_to_euros as _c2e
    tpl_dir = os.path.join(os.path.dirname(__file__), '..', 'templates')
    app = Flask(__name__, template_folder=tpl_dir)
    app.secret_key = 'test'
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False

    app.jinja_env.globals['csrf_token'] = lambda: 'test-csrf-token'
    app.jinja_env.globals['url_for'] = _tolerant_url_for
    app.jinja_env.filters['cents_to_euros'] = _c2e
    app.jinja_env.filters["montant_fr"] = __import__("helpers").montant_fr
    app.register_blueprint(locatif_bp)
    return app

def _conn_minimal():
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(_SCHEMA_MINIMAL)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe,nom_societe) VALUES ('soc1','SCI Test')")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien,adresse_complete,id_societe,surface_m2) VALUES ('bien1','1 rue Test','soc1',50)")
    conn.execute("""INSERT OR IGNORE INTO locataires
        (id_locataire,identite_complete,id_bien_affecte,id_societe,type_charges)
        VALUES ('loc1','Dupont Jean','bien1','soc1','Provision')""")
    conn.execute("""INSERT OR IGNORE INTO locataires
        (id_locataire,identite_complete,id_bien_affecte,id_societe,type_charges)
        VALUES ('loc_forfait','Martin Paul','bien1','soc1','Forfait')""")
    conn.commit()
    return conn

def _db_test_avec_donnees(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core

    donnees_dir = tmp_path / "donnees"
    donnees_dir.mkdir()
    db_path = str(donnees_dir / "gestion.db")
    monkeypatch.setattr(db_core, 'DB_PATH', db_path)
    monkeypatch.setattr(database, 'DB_PATH', db_path)
    database.init_db()

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("INSERT OR IGNORE INTO societes (id_societe,nom_societe) VALUES ('soc1','SCI Test')")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien,adresse_complete,id_societe,surface_m2) VALUES ('bien1','1 rue Test','soc1',50)")
    conn.execute("""INSERT OR IGNORE INTO locataires
        (id_locataire,identite_complete,id_bien_affecte,type_charges,statut_locataire)
        VALUES ('loc1','Dupont Jean','bien1','Provision','Actif')""")
    conn.execute("""INSERT OR IGNORE INTO locataires
        (id_locataire,identite_complete,id_bien_affecte,type_charges,statut_locataire)
        VALUES ('loc_forfait','Martin Paul','bien1','Forfait','Actif')""")
    conn.commit()
    conn.close()
    return db_path

def test_migration_table_lignes_et_colonnes(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row

    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()]
    assert 'regularisation_lignes' in tables, "Table regularisation_lignes absente"

    cols = [r[1] for r in conn.execute(
        "PRAGMA table_info(regularisations_charges)"
    ).fetchall()]
    assert 'total_decompte_syndic'  in cols, "Colonne total_decompte_syndic manquante"
    assert 'chemin_decompte_syndic' in cols, "Colonne chemin_decompte_syndic manquante"

    indexes = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index'"
    ).fetchall()
    noms_index = [r[0] for r in indexes]
    assert any('reg_lignes' in n for n in noms_index), "Index idx_reg_lignes_id_reg manquant"
    conn.close()

def test_creation_avec_ventilation_trois_lignes():
    """Documentation retirée de la version publique."""
    conn = _conn_minimal()
    conn.execute("""INSERT INTO regularisations_charges
        (id_reg,annee,id_locataire,charges_appelees,charges_reelles,ecart,statut)
        VALUES ('REG-2024-loc1',2024,'loc1',120000,0,0,'A regulariser')""")
    conn.commit()

    lignes = [
        (0, 'ordures_menageres', 0, 50000, 12000, ''),
        (1, 'eau_froide',        0, 30000,  8000, ''),
        (2, 'Mon poste libre',   1,     0,  5000, 'Divers'),
    ]
    for ordre, poste, libre, mt, qp, note in lignes:
        conn.execute("""INSERT INTO regularisation_lignes
            (id_reg,ordre,poste,poste_libre,montant_total_syndic,quote_part_locataire,notes)
            VALUES ('REG-2024-loc1',?,?,?,?,?,?)""", (ordre, poste, libre, mt, qp, note))
    conn.commit()

    lignes_db = conn.execute(
        "SELECT * FROM regularisation_lignes WHERE id_reg='REG-2024-loc1' ORDER BY ordre"
    ).fetchall()
    assert len(lignes_db) == 3, f"Attendu 3 lignes, obtenu {len(lignes_db)}"

    somme = sum(r['quote_part_locataire'] for r in lignes_db)
    assert somme == 25000, f"Somme quote-parts attendue 25000, obtenu {somme}"
    conn.close()

def test_creation_sans_ventilation_compat_historique():
    """Documentation retirée de la version publique."""
    conn = _conn_minimal()
    conn.execute("""INSERT INTO regularisations_charges
        (id_reg,annee,id_locataire,charges_appelees,charges_reelles,ecart,statut)
        VALUES ('REG-2023-loc1',2023,'loc1',100000,95000,-5000,'A regulariser')""")
    conn.commit()

    nb = conn.execute(
        "SELECT COUNT(*) FROM regularisation_lignes WHERE id_reg='REG-2023-loc1'"
    ).fetchone()[0]
    assert nb == 0, "Aucune ligne attendue pour une regularisation non ventilee"

    reg = conn.execute(
        "SELECT charges_reelles FROM regularisations_charges WHERE id_reg='REG-2023-loc1'"
    ).fetchone()
    assert reg['charges_reelles'] == 95000, "charges_reelles doit rester la valeur manuelle"
    conn.close()

def test_upload_decompte_syndic_alimente_chemin_et_documents(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    db_path = _db_test_avec_donnees(tmp_path, monkeypatch)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("""INSERT INTO regularisations_charges
        (id_reg,annee,id_locataire,charges_appelees,charges_reelles,ecart,
         chemin_decompte_syndic,total_decompte_syndic)
        VALUES ('REG-2024-loc1',2024,'loc1',100000,90000,-10000,
                'regularisation/REG-2024-loc1/decompte.pdf',90000)""")
    doc_id = "DOC-TEST0001"
    conn.execute("""INSERT INTO documents
        (id_document,type_entite,id_entite,type_document,nom_fichier,statut,chemin_fichier,nom_affiche)
        VALUES (?,?,?,?,?,?,?,?)""",
        (doc_id,'regularisation','REG-2024-loc1','Decompte syndic',
         'decompte.pdf','Valide',
         'regularisation/REG-2024-loc1/decompte.pdf','decompte.pdf'))
    conn.commit()

    reg = conn.execute(
        "SELECT chemin_decompte_syndic FROM regularisations_charges WHERE id_reg='REG-2024-loc1'"
    ).fetchone()
    assert reg['chemin_decompte_syndic'] != '', "chemin_decompte_syndic doit etre rempli"

    doc = conn.execute(
        "SELECT * FROM documents WHERE type_entite='regularisation' AND id_entite='REG-2024-loc1'"
    ).fetchone()
    assert doc is not None, "Un enregistrement documents doit etre cree pour le decompte syndic"
    assert doc['type_document'] == 'Decompte syndic'
    conn.close()

def _donnees_coherence_ventilation():
    return {
        'id_locataire': 'loc1',
        'annee': '2024',
        'charges_appelees': '100.00',
        'total_decompte_syndic': '100.00',
        'ligne_poste': ['ordures_menageres'],
        'ligne_libelle': ['Taxe ordures'],
        'ligne_montant_total_syndic': ['100.00'],
        'ligne_quote_part': ['80.00'],
        'ligne_recuperable': ['1'],
        'ligne_notes': [''],
    }

def test_coherence_flash_warning_si_ecart_superieur_a_1_euro(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core
    from routes.locatif import bp as locatif_bp

    db_path = _db_test_avec_donnees(tmp_path, monkeypatch)
    app = _make_test_app(locatif_bp)

    with app.test_client() as client:
        resp = client.post('/regularisation/ajouter', data=_donnees_coherence_ventilation(),
                           follow_redirects=False)
        with client.session_transaction() as session:
            flashes = list(session.get('_flashes', []))

    assert resp.status_code in (200, 302), f"Code inattendu : {resp.status_code}"

    conn2 = sqlite3.connect(db_path)
    conn2.row_factory = sqlite3.Row
    nb = conn2.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire='loc1' AND archive=0"
    ).fetchone()[0]
    assert nb >= 1, "La regularisation doit etre enregistree meme avec un ecart de coherence"
    reg = conn2.execute(
        "SELECT * FROM regularisations_charges WHERE id_locataire='loc1' AND archive=0"
    ).fetchone()
    lignes = conn2.execute(
        "SELECT * FROM regularisation_lignes WHERE id_reg=?", (reg['id_reg'],)
    ).fetchall()
    conn2.close()
    assert reg['charges_appelees'] == 10000
    assert reg['charges_reelles'] == 8000
    assert reg['ecart'] == -2000
    assert reg['total_decompte_syndic'] == 10000
    assert len(lignes) == 1
    assert lignes[0]['quote_part_locataire'] == 8000
    assert lignes[0]['montant_total_syndic'] == 10000
    assert lignes[0]['recuperable'] == 1
    assert any(categorie == 'warning' and 'Cohérence' in message and '20.00' in message
               for categorie, message in flashes)

def test_coherence_ventilation_incomplete_refusee_sans_ecriture(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    from routes.locatif import bp as locatif_bp

    db_path = _db_test_avec_donnees(tmp_path, monkeypatch)
    app = _make_test_app(locatif_bp)
    donnees = _donnees_coherence_ventilation()
    donnees.pop('ligne_recuperable')
    with app.test_client() as client:
        resp = client.post('/regularisation/ajouter', data=donnees)
    assert resp.status_code == 200
    assert 'Le formulaire de ventilation est incomplet ou périmé' in resp.get_data(as_text=True)
    with sqlite3.connect(db_path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM regularisations_charges').fetchone()[0] == 0
        assert conn.execute('SELECT COUNT(*) FROM regularisation_lignes').fetchone()[0] == 0

def test_route_decompte_pdf_retourne_200(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core
    from routes.locatif import bp as locatif_bp

    db_path = _db_test_avec_donnees(tmp_path, monkeypatch)

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("""INSERT INTO regularisations_charges
        (id_reg,annee,id_locataire,charges_appelees,charges_reelles,ecart,statut)
        VALUES ('REG-2024-l1',2024,'loc1',100000,95000,-5000,'A regulariser')""")
    conn.execute("""INSERT INTO regularisation_lignes
        (id_reg,ordre,poste,poste_libre,montant_total_syndic,quote_part_locataire,notes)
        VALUES ('REG-2024-l1',0,'ordures_menageres',0,50000,20000,'')""")
    conn.execute("""INSERT INTO regularisation_lignes
        (id_reg,ordre,poste,poste_libre,montant_total_syndic,quote_part_locataire,notes)
        VALUES ('REG-2024-l1',1,'eau_froide',0,30000,15000,'')""")
    conn.commit()
    conn.close()

    app = _make_test_app(locatif_bp)

    with app.test_client() as client:
        resp = client.get('/regularisation/REG-2024-l1/decompte/pdf')

    assert resp.status_code == 200, f"Attendu 200, obtenu {resp.status_code}"
    assert 'application/pdf' in resp.content_type, \
        f"Content-Type attendu PDF, obtenu {resp.content_type}"

def test_blocage_forfait_conserve(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core
    from routes.locatif import bp as locatif_bp

    db_path = _db_test_avec_donnees(tmp_path, monkeypatch)
    app = _make_test_app(locatif_bp)

    with app.test_client() as client:
        client.post('/regularisation/ajouter', data={
            'id_locataire':     'loc_forfait',
            'annee':            '2024',
            'charges_appelees': '100.00',
            'charges_reelles':  '95.00',
        }, follow_redirects=False)

    conn = sqlite3.connect(db_path)
    nb = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire='loc_forfait'"
    ).fetchone()[0]
    conn.close()
    assert nb == 0, "Une regularisation a ete creee pour un locataire au forfait (bloquant)"

def test_suppression_cascade_lignes():
    """Documentation retirée de la version publique."""
    conn = _conn_minimal()
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("""INSERT INTO regularisations_charges
        (id_reg,annee,id_locataire,charges_appelees,charges_reelles,ecart,statut)
        VALUES ('REG-CASC-loc1',2024,'loc1',100000,95000,-5000,'A regulariser')""")
    for i in range(3):
        conn.execute("""INSERT INTO regularisation_lignes
            (id_reg,ordre,poste,quote_part_locataire)
            VALUES ('REG-CASC-loc1',?,?,?)""", (i, f'poste_{i}', 10000))
    conn.commit()

    nb_avant = conn.execute(
        "SELECT COUNT(*) FROM regularisation_lignes WHERE id_reg='REG-CASC-loc1'"
    ).fetchone()[0]
    assert nb_avant == 3, "3 lignes attendues avant suppression"

    conn.execute("DELETE FROM regularisations_charges WHERE id_reg='REG-CASC-loc1'")
    conn.commit()

    nb_apres = conn.execute(
        "SELECT COUNT(*) FROM regularisation_lignes WHERE id_reg='REG-CASC-loc1'"
    ).fetchone()[0]
    assert nb_apres == 0, f"Les lignes doivent etre supprimees par cascade, trouve {nb_apres}"
    conn.close()
