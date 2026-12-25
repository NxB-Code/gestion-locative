"""Documentation retirée de la version publique."""
import itertools
import os
import sqlite3

import pytest

OCTETS_OK = b'%PDF-1.4 FICHIER-FICTIF-INT2 servi'
OCTETS_SECRET = b'%PDF-1.4 SECRET-HORS-ZONE-INT2 ne doit jamais sortir'
MESSAGE_ABSENT = "Le fichier attaché à ce bail est introuvable sur le disque."

@pytest.fixture
def monde(app_test, db_test, monkeypatch, tmp_path):
    """Documentation retirée de la version publique."""
    racine_projet = tmp_path / 'projet'
    base = racine_projet / 'Application_Gestion_Locative'
    uploads = base / 'uploads'
    uploads.mkdir(parents=True)
    archives = racine_projet / 'Import_Extranets'
    archives.mkdir()
    dehors = tmp_path / 'dehors'
    dehors.mkdir()

    import routes.baux as baux
    import routes.documents as documents
    import routes.edl as edl
    import routes.locataires as locataires
    from db import core as db_core
    monkeypatch.setattr(baux, 'UPLOAD_DIR', str(uploads))
    monkeypatch.setattr(locataires, 'UPLOAD_DIR', str(uploads))
    monkeypatch.setattr(edl, 'UPLOAD_DIR', str(uploads))

    monkeypatch.setattr(db_core, 'UPLOAD_DIR', str(uploads))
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
    return {'db': db_test, 'client': app_test, 'uploads': uploads, 'base': base, 'archives': archives,
            'dehors': dehors, 'tmp': tmp_path}

def _ecrire(chemin, octets):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(octets)
    return chemin

def _jonction(lien, cible):
    """Documentation retirée de la version publique."""
    import _winapi
    _winapi.CreateJunction(str(cible), str(lien))

sous_windows = pytest.mark.skipif(os.name != 'nt', reason='jonction Windows')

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

def _document_locataire(db, chemin):
    conn = sqlite3.connect(db)
    cur = conn.execute("INSERT INTO documents_locataire(id_locataire,categorie,nom_fichier,chemin_fichier) "
                       "VALUES ('I2L','bail','piece.pdf',?)", (chemin,))
    conn.commit()
    id_document = cur.lastrowid
    conn.close()
    return id_document

_COMPTEUR_QI = itertools.count(1)

def _edl_avec_chemin(db, chemin):
    conn = sqlite3.connect(db)
    cur = conn.execute("INSERT INTO etats_lieux(id_locataire,id_bien,type_edl,date_edl,document_chemin,"
                       "document_nom_affiche) VALUES ('I2L','I2B','Entree','2024-01-01',?,'pv.pdf')", (chemin,))
    conn.commit()
    id_edl = cur.lastrowid
    conn.close()
    return id_edl

def _quittance_importee_avec_chemin(db, chemin):
    id_qi = 'QI-I2-%d' % next(_COMPTEUR_QI)
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO quittances_importees(id_quittance_importee,id_bien,id_locataire,mois_couvert,"
                 "fichier_pdf_chemin,fichier_pdf_nom_affiche) VALUES (?,'I2B','I2L','2024-02',?,'quittance.pdf')",
                 (id_qi, chemin))
    conn.commit()
    conn.close()
    return id_qi

def _flashs(client):
    with client.session_transaction() as sess:
        return [m for _cat, m in sess.get('_flashes', [])]

def _bail(m, chemin):
    r = m['client'].get(f"/bail/{_bail_avec_chemin(m['db'], chemin)}/fichier")
    octets = r.get_data()
    r.close()
    return r, octets

def _refus_bail(m, r, octets):
    assert r.status_code == 302
    assert r.headers['Location'].endswith('/locataire/I2L/baux')
    assert MESSAGE_ABSENT in _flashs(m['client'])
    assert OCTETS_SECRET not in octets and OCTETS_OK not in octets

def _doc(m, chemin):
    r = m['client'].get(f"/locataires/document/{_document_locataire(m['db'], chemin)}/telecharger")
    octets = r.get_data()
    r.close()
    return r, octets

def _doc_edl(m, chemin):
    r = m['client'].get(f"/edl/{_edl_avec_chemin(m['db'], chemin)}/document")
    octets = r.get_data()
    r.close()
    return r, octets

def _quittance_importee(m, chemin):
    r = m['client'].get(f"/quittances-importees/{_quittance_importee_avec_chemin(m['db'], chemin)}/fichier")
    octets = r.get_data()
    r.close()
    return r, octets

def test_a_fonction_chemin_sous_une_archive_d_import_refuse(monde):
    from helpers import chemin_fichier_servable
    m = monde
    archive = _ecrire(m['archives'] / 'x.pdf', OCTETS_SECRET)
    assert chemin_fichier_servable(str(archive), m['uploads']) is None
    assert chemin_fichier_servable('../../Import_Extranets/x.pdf', m['uploads']) is None

def test_a_fonction_chemin_avec_points_points_refuse(monde):
    from helpers import chemin_fichier_servable
    m = monde
    _ecrire(m['dehors'] / 'secret.pdf', OCTETS_SECRET)
    _ecrire(m['uploads'] / 'bail' / 'x.pdf', OCTETS_OK)
    assert chemin_fichier_servable('../../../dehors/secret.pdf', m['uploads']) is None
    assert chemin_fichier_servable('bail/../../../../dehors/secret.pdf', m['uploads']) is None

def test_a_fonction_chemin_normal_servi(monde):
    from helpers import chemin_fichier_servable
    m = monde
    fichier = _ecrire(m['uploads'] / 'bail' / 'I2L' / 'bail.pdf', OCTETS_OK)
    attendu = os.path.realpath(str(fichier))
    assert chemin_fichier_servable('bail/I2L/bail.pdf', m['uploads']) == attendu
    assert chemin_fichier_servable(str(fichier), m['uploads']) == attendu
    assert chemin_fichier_servable('bail/I2L/absent.pdf', m['uploads']) is None
    assert chemin_fichier_servable('', m['uploads']) is None
    assert chemin_fichier_servable(None, m['uploads']) is None
    assert chemin_fichier_servable('bail/\x00/x.pdf', m['uploads']) is None

@sous_windows
def test_a_fonction_jonction_qui_sort_de_uploads_refusee(monde):
    """Documentation retirée de la version publique."""
    from helpers import chemin_fichier_servable
    m = monde
    _ecrire(m['dehors'] / 'secret.pdf', OCTETS_SECRET)
    _jonction(m['uploads'] / 'jonction', m['dehors'])
    assert (m['uploads'] / 'jonction' / 'secret.pdf').is_file()
    assert chemin_fichier_servable('jonction/secret.pdf', m['uploads']) is None
    assert chemin_fichier_servable(str(m['uploads'] / 'jonction' / 'secret.pdf'), m['uploads']) is None

@sous_windows
def test_a_fonction_jonction_vers_un_dossier_interne_reste_servie(monde):
    """Documentation retirée de la version publique."""
    from helpers import chemin_fichier_servable
    m = monde
    _ecrire(m['uploads'] / 'reel' / 'ok.pdf', OCTETS_OK)
    _jonction(m['uploads'] / 'alias', m['uploads'] / 'reel')
    assert chemin_fichier_servable('alias/ok.pdf', m['uploads']) == os.path.realpath(
        str(m['uploads'] / 'reel' / 'ok.pdf'))

def test_a_fonction_prefixe_partage_uploads2_refuse(monde):
    """Documentation retirée de la version publique."""
    from helpers import chemin_fichier_servable
    m = monde
    voisin = _ecrire(m['uploads'].parent / 'uploads2' / 'secret.pdf', OCTETS_SECRET)
    assert chemin_fichier_servable(str(voisin), m['uploads']) is None
    assert chemin_fichier_servable('../uploads2/secret.pdf', m['uploads']) is None

def test_a_fonction_la_racine_elle_meme_n_est_pas_un_fichier_servi(monde):
    from helpers import chemin_fichier_servable
    m = monde
    assert chemin_fichier_servable(str(m['uploads']), m['uploads']) is None

def test_a_route_bail_archive_d_import_refusee_introuvable(monde):
    m = monde
    archive = _ecrire(m['archives'] / 'bail_ancien.pdf', OCTETS_SECRET)
    r, octets = _bail(m, str(archive))
    _refus_bail(m, r, octets)

def test_a_route_bail_relatif_vers_archive_d_import_refuse(monde):
    m = monde
    _ecrire(m['archives'] / 'bail_ancien.pdf', OCTETS_SECRET)
    r, octets = _bail(m, '../../Import_Extranets/bail_ancien.pdf')
    _refus_bail(m, r, octets)

def test_a_route_bail_points_points_refuse(monde):
    m = monde
    _ecrire(m['dehors'] / 'secret.pdf', OCTETS_SECRET)
    r, octets = _bail(m, 'bail/../../../../dehors/secret.pdf')
    _refus_bail(m, r, octets)

@sous_windows
def test_a_route_bail_jonction_qui_sort_de_uploads_refusee(monde):
    m = monde
    _ecrire(m['dehors'] / 'secret.pdf', OCTETS_SECRET)
    _jonction(m['uploads'] / 'jonction', m['dehors'])
    for chemin in ('jonction/secret.pdf', str(m['uploads'] / 'jonction' / 'secret.pdf')):
        r, octets = _bail(m, chemin)
        _refus_bail(m, r, octets)

def test_a_route_bail_prefixe_partage_uploads2_refuse(monde):
    m = monde
    voisin = _ecrire(m['uploads'].parent / 'uploads2' / 'secret.pdf', OCTETS_SECRET)
    for chemin in (str(voisin), '../uploads2/secret.pdf'):
        r, octets = _bail(m, chemin)
        _refus_bail(m, r, octets)

def test_a_route_bail_cas_normal_servi(monde):
    m = monde
    _ecrire(m['uploads'] / 'bail' / 'I2L' / 'bail.pdf', OCTETS_OK)
    r, octets = _bail(m, 'bail/I2L/bail.pdf')
    assert r.status_code == 200
    assert octets == OCTETS_OK

def test_a_la_fonction_vit_dans_helpers_sans_copie():
    """Documentation retirée de la version publique."""
    import helpers
    import routes.baux as baux
    import routes.edl as edl
    import routes.flux as flux
    import routes.locataires as locataires
    for module in (baux, locataires, edl, flux):
        assert module.chemin_fichier_servable is helpers.chemin_fichier_servable, module.__name__
    assert not hasattr(baux, '_chemin_fichier_bail_servable')

ROUTES_GARDEES = ('baux.py', 'locataires.py', 'edl.py', 'flux.py')

def _texte(chemin):
    with open(chemin, encoding='utf-8') as f:
        return f.read()

def test_a_routes_gardees_importent_la_meme_fonction_en_texte_brut():
    """Documentation retirée de la version publique."""
    import re
    racine_app = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dossier_routes = os.path.join(racine_app, 'routes')
    assert 'def chemin_fichier_servable(' in _texte(os.path.join(racine_app, 'helpers.py'))
    motif_import = re.compile(r'^from helpers import [^\n]*\bchemin_fichier_servable\b', re.MULTILINE)
    assert not motif_import.search('from helpers import paginer, safe_int\n')
    assert len(ROUTES_GARDEES) == 4
    for nom in ROUTES_GARDEES:
        texte = _texte(os.path.join(dossier_routes, nom))
        assert motif_import.search(texte), nom + ' : import de helpers.chemin_fichier_servable absent'
        assert 'chemin_fichier_servable(' in texte and ', UPLOAD_DIR)' in texte, nom
        assert 'def chemin_fichier_servable' not in texte, nom + ' : copie de la garde'
    for nom in sorted(os.listdir(dossier_routes)):
        if nom.endswith('.py'):
            texte = _texte(os.path.join(dossier_routes, nom))
            assert 'def chemin_fichier_servable' not in texte, nom + ' : copie de la garde'
            assert 'def _chemin_fichier_bail_servable' not in texte, nom + ' : ancienne garde'

def test_b_document_locataire_chemin_absolu_hors_zone_404(monde):
    m = monde
    secret = _ecrire(m['dehors'] / 'secret.pdf', OCTETS_SECRET)
    r, octets = _doc(m, str(secret))
    assert r.status_code == 404
    assert OCTETS_SECRET not in octets

def test_b_document_locataire_points_points_404(monde):
    m = monde
    _ecrire(m['dehors'] / 'secret.pdf', OCTETS_SECRET)

    assert (m['uploads'] / '../../../dehors/secret.pdf').resolve().is_file()
    r, octets = _doc(m, '../../../dehors/secret.pdf')
    assert r.status_code == 404
    assert OCTETS_SECRET not in octets

def test_b_document_locataire_archive_d_import_404(monde):
    m = monde
    archive = _ecrire(m['archives'] / 'ancien.pdf', OCTETS_SECRET)
    r, octets = _doc(m, str(archive))
    assert r.status_code == 404
    assert OCTETS_SECRET not in octets

def test_b_document_locataire_cas_normal_servi(monde):
    m = monde
    _ecrire(m['uploads'] / 'docs_locataire' / 'I2L' / 'bail' / 'piece.pdf', OCTETS_OK)
    r, octets = _doc(m, 'docs_locataire/I2L/bail/piece.pdf')
    assert r.status_code == 200
    assert octets == OCTETS_OK

def test_b_document_locataire_fichier_absent_404(monde):
    r, _ = _doc(monde, 'docs_locataire/I2L/bail/absent.pdf')
    assert r.status_code == 404

def test_c_edl_chemin_absolu_hors_zone_404(monde):
    m = monde
    secret = _ecrire(m['dehors'] / 'secret.pdf', OCTETS_SECRET)
    assert secret.is_file()
    r, octets = _doc_edl(m, str(secret))
    assert r.status_code == 404
    assert OCTETS_SECRET not in octets

def test_c_edl_points_points_vers_un_fichier_existant_hors_zone_404(monde):
    m = monde
    _ecrire(m['dehors'] / 'secret.pdf', OCTETS_SECRET)

    assert (m['uploads'] / '../../../dehors/secret.pdf').resolve().is_file()
    r, octets = _doc_edl(m, '../../../dehors/secret.pdf')
    assert r.status_code == 404
    assert OCTETS_SECRET not in octets

def test_c_edl_cas_normal_servi(monde):
    m = monde
    _ecrire(m['uploads'] / 'edl' / '1' / 'pv.pdf', OCTETS_OK)
    r, octets = _doc_edl(m, 'edl/1/pv.pdf')
    assert r.status_code == 200
    assert octets == OCTETS_OK

def test_c_edl_fichier_absent_404(monde):
    r, _ = _doc_edl(monde, 'edl/1/absent.pdf')
    assert r.status_code == 404

def test_d_quittance_importee_chemin_absolu_hors_zone_404(monde):
    m = monde
    secret = _ecrire(m['dehors'] / 'secret.pdf', OCTETS_SECRET)
    assert secret.is_file()
    r, octets = _quittance_importee(m, str(secret))
    assert r.status_code == 404
    assert OCTETS_SECRET not in octets

def test_d_quittance_importee_points_points_vers_un_fichier_existant_hors_zone_404(monde):
    m = monde
    _ecrire(m['dehors'] / 'secret.pdf', OCTETS_SECRET)

    assert (m['uploads'] / '../../../dehors/secret.pdf').resolve().is_file()
    r, octets = _quittance_importee(m, '../../../dehors/secret.pdf')
    assert r.status_code == 404
    assert OCTETS_SECRET not in octets

def test_d_quittance_importee_cas_normal_servi(monde):
    m = monde
    _ecrire(m['uploads'] / 'quittances_importees' / 'QI-I2-X' / 'quittance.pdf', OCTETS_OK)
    r, octets = _quittance_importee(m, 'quittances_importees/QI-I2-X/quittance.pdf')
    assert r.status_code == 200
    assert octets == OCTETS_OK

def test_d_quittance_importee_fichier_absent_404(monde):
    r, _ = _quittance_importee(monde, 'quittances_importees/QI-I2-X/absent.pdf')
    assert r.status_code == 404
