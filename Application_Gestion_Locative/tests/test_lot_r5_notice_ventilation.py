"""Documentation retirée de la version publique."""
import sqlite3

import pytest

def _seed_base(db_test, id_locataire='loc1', id_bien='bien1'):
    conn = sqlite3.connect(db_test)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("""INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive)
                     VALUES ('soc1', 'SCI Test', 0)""")
    conn.execute("""INSERT OR IGNORE INTO biens
                     (id_bien, id_societe, adresse_complete, surface_m2, archive)
                     VALUES (?, 'soc1', '1 rue Test', 50.0, 0)""", (id_bien,))
    conn.execute("""INSERT OR IGNORE INTO locataires
                     (id_locataire, identite_complete, id_bien_affecte,
                      type_charges, statut_locataire, archive)
                     VALUES (?, 'Dupont Jean', ?, 'Provision', 'Actif', 0)""",
                 (id_locataire, id_bien))
    conn.commit()
    conn.close()

def _inserer_regularisation(db_test, id_reg, id_locataire, annee, charges_appelees,
                             charges_reelles):
    ecart = charges_reelles - charges_appelees
    conn = sqlite3.connect(db_test)
    conn.execute("""INSERT INTO regularisations_charges
        (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, statut, archive)
        VALUES (?,?,?,?,?,?, 'A regulariser', 0)""",
        (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart))
    conn.commit()
    conn.close()

def _remettre(db_test, id_reg):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE regularisations_charges SET date_envoi_decompte='2025-02-20' WHERE id_reg=?", (id_reg,))
    conn.commit()
    conn.close()

def _inserer_lignes(db_test, id_reg, lignes):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    for idx, (poste, montant_syndic, quote_part, recuperable) in enumerate(lignes):
        conn.execute("""INSERT INTO regularisation_lignes
            (id_reg, ordre, poste, poste_libre, poste_parent, recuperable,
             montant_total_syndic, quote_part_locataire, notes)
            VALUES (?,?,?,0,'',?,?,?,'')""",
            (id_reg, idx, poste, recuperable, montant_syndic, quote_part))
    conn.commit()
    conn.close()

def test_notice_ventilee_par_lignes(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _inserer_regularisation(db_test, 'REG-2024-loc1', 'loc1', 2024,
                             charges_appelees=60000, charges_reelles=51000)
    _inserer_lignes(db_test, 'REG-2024-loc1', [
        ('ordures_menageres', 65000, 32550, 1),
        ('eau_froide',        37000, 18450, 1),
        ('assurance_immeuble', 24000, 12000, 0),
    ])

    resp = app_test.get('/regularisation/REG-2024-loc1/notice')
    assert resp.status_code == 200, f"Attendu 200, obtenu {resp.status_code}"
    html = resp.get_data(as_text=True)

    assert 'Ordures ménagères (décompte du syndic)' in html
    assert 'Eau froide parties communes' in html
    assert '325,50' in html
    assert '184,50' in html
    assert 'assurance_immeuble' not in html, "Le poste non recuperable ne doit pas figurer dans le tableau"
    assert '120,00' in html, "Le montant non recuperable (120,00) doit figurer dans la mention"
    assert 'non imputées au locataire' in html
    assert 'Détail par poste non disponible' not in html

def test_notice_priorite_detail_live(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("""INSERT INTO depenses
        (id_depense, date_depense, categorie, montant, id_bien, recuperable, archive)
        VALUES ('dep1', '2024-03-15', 'Travaux / Entretien', 42000, 'bien1', 1, 0)""")
    conn.commit()
    conn.close()

    _inserer_regularisation(db_test, 'REG-2024-loc1', 'loc1', 2024,
                             charges_appelees=50000, charges_reelles=47000)
    _inserer_lignes(db_test, 'REG-2024-loc1', [
        ('ordures_menageres', 10000, 5000, 1),
    ])

    resp = app_test.get('/regularisation/REG-2024-loc1/notice')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'Travaux / Entretien' in html
    assert 'Répartition' in html and 'En totalité' in html
    assert '420,00' in html

    assert 'Ordures ménagères (décompte du syndic)' in html and '50,00' in html
    assert 'Détail par poste non disponible' not in html

def test_notice_ventilation_seule_quand_le_total_stocke_ne_comprend_pas_les_depenses(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("""INSERT INTO depenses
        (id_depense, date_depense, categorie, montant, id_bien, recuperable, archive)
        VALUES ('dep1', '2024-03-15', 'Travaux / Entretien', 42000, 'bien1', 1, 0)""")
    conn.commit()
    conn.close()
    _inserer_regularisation(db_test, 'REG-2024-loc1', 'loc1', 2024,
                             charges_appelees=50000, charges_reelles=5000)
    _inserer_lignes(db_test, 'REG-2024-loc1', [('ordures_menageres', 10000, 5000, 1)])
    html = app_test.get('/regularisation/REG-2024-loc1/notice').get_data(as_text=True)
    assert 'Décompte du syndic' in html and 'Ordures ménagères (décompte du syndic)' in html
    assert 'Travaux / Entretien' not in html

def test_notice_sommes_divergentes_repli(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _inserer_regularisation(db_test, 'REG-2024-loc1', 'loc1', 2024,
                             charges_appelees=60000, charges_reelles=99999)
    _inserer_lignes(db_test, 'REG-2024-loc1', [
        ('ordures_menageres', 65000, 32550, 1),
        ('eau_froide',        37000, 18450, 1),
    ])
    _remettre(db_test, 'REG-2024-loc1')

    resp = app_test.get('/regularisation/REG-2024-loc1/notice')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'Détail par poste non disponible' in html
    assert 'Ordures ménagères (décompte du syndic)' not in html

def test_notice_rien_repli(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _inserer_regularisation(db_test, 'REG-2024-loc1', 'loc1', 2024,
                             charges_appelees=60000, charges_reelles=51000)
    _remettre(db_test, 'REG-2024-loc1')

    resp = app_test.get('/regularisation/REG-2024-loc1/notice')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'Détail par poste non disponible' in html

def test_notice_bouclage_exact_centime(db_test):
    """Documentation retirée de la version publique."""
    from database import get_regularisation

    _seed_base(db_test)
    _inserer_regularisation(db_test, 'REG-2024-loc1', 'loc1', 2024,
                             charges_appelees=60000, charges_reelles=51000)
    _inserer_lignes(db_test, 'REG-2024-loc1', [
        ('ordures_menageres', 65000, 32550, 1),
        ('eau_froide',        37000, 18450, 1),
        ('assurance_immeuble', 24000, 12000, 0),
    ])

    reg = get_regularisation('REG-2024-loc1')
    assert reg['detail_source'] == 'lignes'
    somme_affichee = sum(p['montant'] for p in reg['detail_postes'])
    assert somme_affichee == reg['charges_reelles'] == 51000
    assert reg['total_non_recuperable'] == 12000

def test_decompte_pdf_donnees_qr_en_euros(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _inserer_regularisation(db_test, 'REG-2024-loc1', 'loc1', 2024,
                             charges_appelees=100000, charges_reelles=95000)
    _inserer_lignes(db_test, 'REG-2024-loc1', [
        ('ordures_menageres', 50000, 95000, 1),
    ])

    captures = {}

    def _fake_generer_qr(donnees_document, cle_secrete, base_url):
        captures['donnees'] = donnees_document
        return None

    def _fake_calculer_code(donnees_document, cle_secrete):
        return 'AAAA-BBBB-CCCC-DDDD'

    import pdf_service
    monkeypatch.setattr(pdf_service, 'generer_qr_authenticite', _fake_generer_qr)
    monkeypatch.setattr(pdf_service, 'calculer_code_verification', _fake_calculer_code)

    resp = app_test.get('/regularisation/REG-2024-loc1/decompte/pdf')
    assert resp.status_code == 200
    assert 'application/pdf' in resp.content_type

    donnees_qr = captures['donnees']
    assert donnees_qr['charges_appelees'] == 1000.0, donnees_qr
    assert donnees_qr['charges_reelles'] == 950.0, donnees_qr
    assert donnees_qr['ecart'] == -50.0, donnees_qr

def test_notice_ventilee_avoir_negatif_signe(app_test, db_test):
    """Documentation retirée de la version publique."""
    from database import get_regularisation

    _seed_base(db_test)
    _inserer_regularisation(db_test, 'REG-2024-loc1', 'loc1', 2024,
                             charges_appelees=60000, charges_reelles=51000)
    _inserer_lignes(db_test, 'REG-2024-loc1', [
        ('eau_froide',        37000,  60000, 1),
        ('ordures_menageres', -9000,  -9000, 1),
    ])

    resp = app_test.get('/regularisation/REG-2024-loc1/notice')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'Détail par poste non disponible' not in html, (
        "Une somme en valeur absolue aurait divergé de charges_reelles "
        "(69 000 != 51 000) et déclenché le repli à tort")
    assert '-90,00' in html

    reg = get_regularisation('REG-2024-loc1')
    assert reg['detail_source'] == 'lignes'
    somme_signee = sum(p['montant'] for p in reg['detail_postes'])
    assert somme_signee == reg['charges_reelles'] == 51000

def test_notice_repli_lignes_toutes_non_recuperables(app_test, db_test):
    """Documentation retirée de la version publique."""
    from database import get_regularisation

    _seed_base(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("""INSERT INTO depenses
        (id_depense, date_depense, categorie, montant, id_bien, recuperable, archive)
        VALUES ('dep_c7b', '2024-04-01', 'Travaux / Entretien', 5000, 'bien1', 1, 0)""")
    conn.commit()
    conn.close()

    _inserer_regularisation(db_test, 'REG-2024-loc1', 'loc1', 2024,
                             charges_appelees=30000, charges_reelles=0)
    _inserer_lignes(db_test, 'REG-2024-loc1', [
        ('assurance_immeuble', 24000, 12000, 0),
    ])

    html = app_test.get('/regularisation/REG-2024-loc1/notice').get_data(as_text=True)
    assert 'data-testid="decompte-a-completer"' in html and '50,00' in html

    _remettre(db_test, 'REG-2024-loc1')
    resp = app_test.get('/regularisation/REG-2024-loc1/notice')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'Détail par poste non disponible' in html
    assert 'assurance_immeuble' not in html

    reg = get_regularisation('REG-2024-loc1')
    assert reg['detail_source'] is None
    assert reg['detail_postes'] == []
