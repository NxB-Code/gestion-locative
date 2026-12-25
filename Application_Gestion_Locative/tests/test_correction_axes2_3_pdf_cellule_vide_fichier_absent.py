# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import sqlite3

import pytest

def _desactiver_propagation(monkeypatch):
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    monkeypatch.setitem(flask_app_module.app.config, 'PROPAGATE_EXCEPTIONS', False)

def _seed_edl(db_path, representant_legal):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, representant_legal, archive) "
        "VALUES ('SOC-F10', 'SCI F10 Test', ?, 0)", (representant_legal,))
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
        "VALUES ('BIEN-F10', 'SOC-F10', '9 rue F10, 99100 Villefictive', 40, 0)")
    conn.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, statut_locataire) "
        "VALUES ('LOC-F10', 'Paul F10', 'BIEN-F10', 'Actif')")
    conn.commit()
    conn.close()

def test_f10_edl_pdf_representant_legal_chaine_vide_moteur_reel(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    if pdf_service.get_pdf_engine() != 'xhtml2pdf':
        pytest.skip("Sonde spécifique au moteur xhtml2pdf réellement installé ici.")
    _desactiver_propagation(monkeypatch)
    _seed_edl(db_test, representant_legal='')
    import database
    id_edl = database.creer_etat_lieux('LOC-F10', 'BIEN-F10', 'Entree', '2024-03-01')

    resp = app_test.get(f'/edl/{id_edl}/pdf')

    assert resp.status_code == 200, (
        f"attendu 200, obtenu {resp.status_code} -- si 500, "
        "templates/edl_pdf.html:46 rend encore une <td> totalement vide "
        "quand representant_legal='' (repli seulement sur societe is None), "
        "ce que la table 'Bailleur' (colspan sur la ligne Adresse siège) "
        "traduit en ValueError xhtml2pdf (availWidth négatif)."
    )
    assert resp.mimetype == 'application/pdf'
    assert resp.data.startswith(b'%PDF')

def test_f10_edl_pdf_representant_legal_renseigne_temoin_200(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    if pdf_service.get_pdf_engine() != 'xhtml2pdf':
        pytest.skip("Sonde spécifique au moteur xhtml2pdf réellement installé ici.")
    _desactiver_propagation(monkeypatch)
    _seed_edl(db_test, representant_legal='Jean Bailleur')
    import database
    id_edl = database.creer_etat_lieux('LOC-F10', 'BIEN-F10', 'Entree', '2024-03-01')

    resp = app_test.get(f'/edl/{id_edl}/pdf')

    assert resp.status_code == 200
    assert resp.data.startswith(b'%PDF')

def _seed_bien_simple(db_path, id_bien='BIEN-F11'):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-F11', 'SCI F11 Test', 0)")
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
        "VALUES (?, 'SOC-F11', '3 rue F11', 40, 0)", (id_bien,))
    conn.commit()
    conn.close()

def _inserer_photo(db_path, id_bien, chemin_fichier, nom_fichier='photo.png'):
    conn = sqlite3.connect(db_path)
    cur = conn.execute(
        "INSERT INTO photos_bien (id_bien, nom_fichier, chemin_fichier) VALUES (?, ?, ?)",
        (id_bien, nom_fichier, chemin_fichier))
    id_photo = cur.lastrowid
    conn.commit()
    conn.close()
    return id_photo

def test_f11_bien_photo_afficher_fichier_absent_rend_404(app_test, db_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    _desactiver_propagation(monkeypatch)
    import routes.biens as _rb
    monkeypatch.setattr(_rb, 'UPLOAD_DIR_PHOTOS', str(tmp_path))
    _seed_bien_simple(db_test)
    chemin_absent = str(tmp_path / "photo_disparue.png")
    id_photo = _inserer_photo(db_test, 'BIEN-F11', chemin_absent)

    resp = app_test.get(f'/biens/photo/{id_photo}')

    assert resp.status_code == 404, (
        f"attendu 404, obtenu {resp.status_code} -- si 500, "
        "routes/biens.py:bien_photo_afficher appelle encore send_file sans "
        "vérifier l'existence du fichier au préalable."
    )

def test_f11_bien_photo_afficher_fichier_present_rend_200(app_test, db_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.biens as _rb
    monkeypatch.setattr(_rb, 'UPLOAD_DIR_PHOTOS', str(tmp_path))
    _seed_bien_simple(db_test, id_bien='BIEN-F11-OK')
    chemin_reel = tmp_path / "photo_reelle.png"

    chemin_reel.write_bytes(b'\x89PNG\r\n\x1a\n' + b'\x00' * 16)
    id_photo = _inserer_photo(db_test, 'BIEN-F11-OK', str(chemin_reel))

    resp = app_test.get(f'/biens/photo/{id_photo}')

    assert resp.status_code == 200
    assert resp.data == chemin_reel.read_bytes()

def test_f11_bien_photo_afficher_photo_inexistante_en_base_rend_404(app_test, db_test):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/biens/photo/999999')
    assert resp.status_code == 404

def _seed_transaction_flux(db_path, id_transaction='TX-F12',
                            id_locataire='LOC-F12', id_bien='BIEN-F12'):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-F12', 'SCI F12 Test', 0)")
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
        "VALUES (?, 'SOC-F12', '5 rue F12', 40, 0)", (id_bien,))
    conn.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
        "statut_locataire, loyer_hc_bail, charges_bail) "
        "VALUES (?, 'Marc F12', ?, 'Actif', 70000, 5000)", (id_locataire, id_bien))
    conn.execute(
        "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, "
        "loyer_hc_appele, charges_appelees, total_appele, total_encaisse_reel, statut_paiement) "
        "VALUES (?, '2024-05', ?, 70000, 5000, 75000, 75000, 'Soldé')",
        (id_transaction, id_locataire))
    conn.commit()
    conn.close()

def _inserer_document_flux(db_path, id_transaction, chemin_fichier, nom_fichier='justificatif.pdf'):
    conn = sqlite3.connect(db_path)
    cur = conn.execute(
        "INSERT INTO documents_flux (id_transaction, nom_fichier, chemin_fichier) VALUES (?, ?, ?)",
        (id_transaction, nom_fichier, chemin_fichier))
    id_document = cur.lastrowid
    conn.commit()
    conn.close()
    return id_document

def _confiner_sur(monkeypatch, dossier):
    """Documentation retirée de la version publique."""
    from routes import flux as route_flux
    monkeypatch.setattr(route_flux, 'UPLOAD_DIR_FLUX', str(dossier))

def test_f12_telecharger_document_flux_fichier_absent_flash_redirect(app_test, db_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    _desactiver_propagation(monkeypatch)
    _confiner_sur(monkeypatch, tmp_path)
    _seed_transaction_flux(db_test)
    chemin_absent = str(tmp_path / "justificatif_disparu.pdf")
    id_document = _inserer_document_flux(db_test, 'TX-F12', chemin_absent)

    resp = app_test.get(f'/flux/document/{id_document}')

    assert resp.status_code == 302, (
        f"attendu 302 (flash + redirect, idiome local de telecharger_document_flux), "
        f"obtenu {resp.status_code}"
    )
    assert resp.headers.get('Location', '').endswith('/flux') or 'flux' in resp.headers.get('Location', ''), (
        f"redirection inattendue : {resp.headers.get('Location')}"
    )

    corps = app_test.get(f'/flux/document/{id_document}', follow_redirects=True).get_data(as_text=True)
    assert 'introuvable sur le disque' in corps, (
        "le message doit distinguer le cas 'fichier absent du disque' du cas "
        "'document absent en base' (message existant 'Document introuvable.') "
        "-- information utile au bailleur : il doit restaurer ou re-téléverser."
    )

def test_f12_telecharger_document_flux_fichier_present_rend_200(app_test, db_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    _confiner_sur(monkeypatch, tmp_path)
    _seed_transaction_flux(db_test, id_transaction='TX-F12-OK',
                            id_locataire='LOC-F12-OK', id_bien='BIEN-F12-OK')
    chemin_reel = tmp_path / "justificatif_reel.pdf"
    chemin_reel.write_bytes(b'%PDF-1.4 contenu de test')
    id_document = _inserer_document_flux(db_test, 'TX-F12-OK', str(chemin_reel))

    resp = app_test.get(f'/flux/document/{id_document}')

    assert resp.status_code == 200
    assert resp.data == chemin_reel.read_bytes()

def test_f12_telecharger_document_flux_document_inexistant_en_base_inchange(app_test, db_test):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/flux/document/999999')
    assert resp.status_code == 302
    corps = app_test.get('/flux/document/999999', follow_redirects=True).get_data(as_text=True)
    assert 'Document introuvable' in corps
