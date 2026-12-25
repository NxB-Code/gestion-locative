"""Documentation retirée de la version publique."""
import os
import sqlite3

import pytest

OCTETS_BAIL = b'%PDF-1.4 BAIL-FICTIF-INT2 contenu servi'
OCTETS_SECRET = b'%PDF-1.4 SECRET-HORS-ZONE-INT2 ne doit jamais sortir'
MESSAGE_ABSENT = "Le fichier attaché à ce bail est introuvable sur le disque."

@pytest.fixture
def monde(app_test, db_test, monkeypatch, tmp_path):
    """Documentation retirée de la version publique."""
    racine_projet = tmp_path / 'projet'
    base = racine_projet / 'Application_Gestion_Locative'
    uploads = base / 'uploads'
    uploads.mkdir(parents=True)
    dehors = tmp_path / 'dehors'
    dehors.mkdir()

    import routes.baux as baux
    import routes.documents as documents
    monkeypatch.setattr(baux, 'UPLOAD_DIR', str(uploads))
    monkeypatch.setattr(documents, 'UPLOAD_DIR', str(uploads))
    monkeypatch.setattr(documents, 'BASE_DIR', str(base))

    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes(id_societe,nom_societe,forme_juridique) "
                 "VALUES ('I2S','Bailleur fictif INT2','Nom propre')")
    conn.execute("INSERT INTO biens(id_bien,id_societe,regime_location,surface_m2) "
                 "VALUES ('I2B','I2S','Vide',40)")
    conn.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,"
                 "loyer_hc_bail,loyer_hc_indexe,charges_bail,depot_garantie,date_entree_bail) "
                 "VALUES ('I2L','I2B','Locataire fictif INT2','Actif',50000,50000,3000,50000,'2024-01-01')")
    conn.commit()
    conn.close()
    return {'db': db_test, 'client': app_test, 'uploads': uploads, 'base': base, 'dehors': dehors,
            'tmp': tmp_path}

def _bail_avec_chemin(db, chemin):
    conn = sqlite3.connect(db)
    cur = conn.execute(
        "INSERT INTO baux(id_locataire,version,type_bail,statut,date_signature,date_debut,date_fin,"
        "loyer_hc_bail,charges_bail,depot_garantie_bail,regime_location,chemin_fichier) "
        "VALUES ('I2L',1,'Nouveau','En cours','2024-01-01','2024-01-01','2027-01-01',50000,3000,50000,'Vide',?)",
        (chemin,))
    conn.commit()
    id_bail = cur.lastrowid
    conn.close()
    return id_bail

def _ecrire(chemin, octets):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(octets)
    return chemin

def _flashs(client):
    with client.session_transaction() as sess:
        return [m for _cat, m in sess.get('_flashes', [])]

def _recuperer(m, id_bail):
    r = m['client'].get(f'/bail/{id_bail}/fichier')
    octets = r.get_data()
    r.close()
    return r, octets

def _verifier_refus(m, r, octets):
    """Documentation retirée de la version publique."""
    assert r.status_code == 302
    assert r.headers['Location'].endswith('/locataire/I2L/baux')
    assert MESSAGE_ABSENT in _flashs(m['client'])
    assert OCTETS_SECRET not in octets and OCTETS_BAIL not in octets

def test_a_chemin_absolu_ancien_dossier_recale_et_servi(monde):
    m = monde
    _ecrire(m['uploads'] / 'bail' / 'I2L' / 'bail.pdf', OCTETS_BAIL)
    ancien = (m['tmp'] / 'Ancien projet' / 'Application_Gestion_Locative' / 'uploads' / 'bail' / 'I2L' / 'bail.pdf')
    assert not ancien.exists()
    id_bail = _bail_avec_chemin(m['db'], str(ancien))
    r, octets = _recuperer(m, id_bail)
    assert r.status_code == 200
    assert octets == OCTETS_BAIL

def test_b_chemin_relatif_servi(monde):
    m = monde
    _ecrire(m['uploads'] / 'bail' / 'I2L' / 'bail.pdf', OCTETS_BAIL)
    id_bail = _bail_avec_chemin(m['db'], 'bail/I2L/bail.pdf')
    r, octets = _recuperer(m, id_bail)
    assert r.status_code == 200
    assert octets == OCTETS_BAIL

def test_c_chemin_absolu_existant_hors_zone_refuse(monde):
    m = monde
    secret = _ecrire(m['dehors'] / 'secret.pdf', OCTETS_SECRET)
    assert secret.is_file()
    id_bail = _bail_avec_chemin(m['db'], str(secret))
    r, octets = _recuperer(m, id_bail)
    _verifier_refus(m, r, octets)

def test_d_chemin_relatif_qui_sort_de_la_zone_refuse(monde):
    m = monde
    secret = _ecrire(m['dehors'] / 'secret.pdf', OCTETS_SECRET)
    relatif = os.path.relpath(str(secret), str(m['uploads']))
    assert relatif.startswith('..')
    id_bail = _bail_avec_chemin(m['db'], relatif)
    r, octets = _recuperer(m, id_bail)
    _verifier_refus(m, r, octets)

def test_d2_relatif_avec_pas_a_pas_qui_remonte_puis_redescend_refuse(monde):
    """Documentation retirée de la version publique."""
    m = monde
    _ecrire(m['dehors'] / 'secret.pdf', OCTETS_SECRET)
    _ecrire(m['uploads'] / 'bail' / 'x.pdf', OCTETS_BAIL)
    id_bail = _bail_avec_chemin(m['db'], 'bail/../../../../dehors/secret.pdf')
    r, octets = _recuperer(m, id_bail)
    _verifier_refus(m, r, octets)

def test_e_fichier_absent_message_et_retour_liste(monde):
    m = monde
    id_bail = _bail_avec_chemin(m['db'], 'bail/I2L/n_existe_pas.pdf')
    r, octets = _recuperer(m, id_bail)
    _verifier_refus(m, r, octets)

def test_e2_chemin_absolu_ancien_dossier_sans_fichier_sous_la_racine_actuelle(monde):
    m = monde
    ancien = (m['tmp'] / 'Ancien projet' / 'Application_Gestion_Locative' / 'uploads' / 'bail' / 'I2L' / 'absent.pdf')
    id_bail = _bail_avec_chemin(m['db'], str(ancien))
    r, octets = _recuperer(m, id_bail)
    _verifier_refus(m, r, octets)

def test_f_le_message_arrive_sur_la_page_de_retour(monde):
    """Documentation retirée de la version publique."""
    m = monde
    secret = _ecrire(m['dehors'] / 'secret.pdf', OCTETS_SECRET)
    id_bail = _bail_avec_chemin(m['db'], str(secret))
    r = m['client'].get(f'/bail/{id_bail}/fichier', follow_redirects=True)
    assert r.status_code == 200
    assert OCTETS_SECRET not in r.get_data()
    assert MESSAGE_ABSENT in r.get_data(as_text=True)

def test_g_les_fonctions_viennent_de_documents_sans_copie():
    """Documentation retirée de la version publique."""
    import routes.baux as baux
    import routes.documents as documents
    assert baux._reloger_chemin_piece is documents._reloger_chemin_piece
    assert baux._chemin_est_autorise is documents._chemin_est_autorise
