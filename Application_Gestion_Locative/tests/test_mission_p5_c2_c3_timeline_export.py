"""Documentation retirée de la version publique."""
import csv
import io
import os
import sqlite3
import zipfile
from datetime import date

import pytest

@pytest.fixture
def app_test(db_test):
    """Documentation retirée de la version publique."""
    import app as application
    application.app.config['TESTING'] = True
    application.app.config['WTF_CSRF_ENABLED'] = False
    return application.app

@pytest.fixture
def bien_riche_timeline(db_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""

    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    import db.core as _dbcore
    import db.documents as _dbdocs
    import routes.documents as _routes_docs
    monkeypatch.setattr(_dbcore, 'UPLOAD_DIR', str(upload_dir), raising=False)
    monkeypatch.setattr(_dbdocs, 'UPLOAD_DIR', str(upload_dir), raising=False)

    monkeypatch.setattr(_routes_docs, 'UPLOAD_DIR', str(upload_dir), raising=False)

    fichier_ok = upload_dir / "acte_acquisition.pdf"
    fichier_ok.write_bytes(b"%PDF-1.4\n%FAKE\n%%EOF\n")

    fichier_ko = tmp_path / "hors_zone.pdf"
    fichier_ko.write_bytes(b"%PDF-1.4\nhors\n%%EOF\n")

    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, archive) "
        "VALUES ('SOC-C2', 'SCI Test C2', 'SCI IR', 0)"
    )
    conn.execute(
        "INSERT OR IGNORE INTO biens "
        "(id_bien, adresse_complete, id_societe, type_lot, usage_bien, "
        " annee_construction, surface_m2, loyer_hc_base, archive) "
        "VALUES ('B-C2', '10 rue Test', 'SOC-C2', 'Appartement', 'habitation_nu', "
        "        1995, 50.0, 80000, 0)"
    )

    conn.execute(
        "INSERT INTO travaux (id_travaux, id_bien, date_debut, date_fin, "
        " description, prestataire, type_travaux, statut, montant_ttc) "
        "VALUES ('TRV-1', 'B-C2', '2023-03-01', '2023-04-15', "
        "        'Rénovation cuisine', 'Entreprise ABC', 'Rénovation', 'Terminé', 500000)"
    )
    conn.execute(
        "INSERT INTO travaux (id_travaux, id_bien, date_debut, date_fin, "
        " description, type_travaux, statut) "
        "VALUES ('TRV-2', 'B-C2', '2024-09-10', '', "
        "        'Peinture salon', 'Entretien', 'Planifié')"
    )

    conn.execute(
        "INSERT INTO sinistres (id_sinistre, id_bien, date_sinistre, nature, "
        " assureur, statut) "
        "VALUES ('SIN-1', 'B-C2', '2023-11-20', 'Dégât des eaux', "
        "        'AXA', 'Clos')"
    )

    conn.execute(
        "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, "
        " date_entree_bail, date_expiration_bail, statut_locataire, loyer_hc_bail) "
        "VALUES ('LOC-PAST', 'B-C2', 'Dupont Jean', "
        "        '2020-06-01', '2023-05-31', 'Sorti', 75000)"
    )
    conn.execute(
        "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, "
        " date_entree_bail, date_expiration_bail, statut_locataire, loyer_hc_bail) "
        "VALUES ('LOC-ACT', 'B-C2', 'Martin Pierre', "
        "        '2023-09-01', '2026-08-31', 'Actif', 80000)"
    )

    conn.execute(
        "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, "
        " charges_appelees, charges_reelles, ecart, statut, date_reg) "
        "VALUES ('REG-1', 2022, 'LOC-PAST', 72000, 80000, 8000, 'Soldée', '2023-02-10')"
    )

    conn.execute(
        "INSERT INTO documents (id_document, type_entite, id_entite, type_document, "
        " nom_fichier, date_emission, chemin_fichier_absolu, statut) "
        "VALUES ('DOC-ACQ', 'bien', 'B-C2', 'acte_notarie_acquisition', "
        "        'acte_acquisition.pdf', '2015-07-01', ?, 'Valide')",
        (str(fichier_ok),)
    )
    conn.execute(
        "INSERT INTO document_biens (id_document, id_bien, type_lien) "
        "VALUES ('DOC-ACQ', 'B-C2', 'direct')"
    )

    conn.execute(
        "INSERT INTO documents (id_document, type_entite, id_entite, type_document, "
        " nom_fichier, date_emission, statut) "
        "VALUES ('DOC-DPE', 'bien', 'B-C2', 'diagnostic_dpe', "
        "        'dpe_2022.pdf', '2022-06-15', 'Valide')"
    )
    conn.execute(
        "INSERT INTO document_biens (id_document, id_bien, type_lien) "
        "VALUES ('DOC-DPE', 'B-C2', 'direct')"
    )

    conn.execute(
        "INSERT INTO documents (id_document, type_entite, id_entite, type_document, "
        " nom_fichier, date_emission, statut) "
        "VALUES ('DOC-CPV', 'bien', 'B-C2', 'compromis_vente', "
        "        'compromis.pdf', '2024-01-10', 'Valide')"
    )
    conn.execute(
        "INSERT INTO document_biens (id_document, id_bien, type_lien) "
        "VALUES ('DOC-CPV', 'B-C2', 'direct')"
    )

    conn.execute(
        "INSERT INTO documents (id_document, type_entite, id_entite, type_document, "
        " nom_fichier, date_emission, chemin_fichier_absolu, statut) "
        "VALUES ('DOC-KO', 'bien', 'B-C2', 'attestation_assurance_pno', "
        "        'pno.pdf', '2024-02-01', ?, 'Valide')",
        (str(fichier_ko),)
    )
    conn.execute(
        "INSERT INTO document_biens (id_document, id_bien, type_lien) "
        "VALUES ('DOC-KO', 'B-C2', 'direct')"
    )

    conn.commit()
    conn.close()

    return {
        'id_bien': 'B-C2',
        'id_societe': 'SOC-C2',
        'upload_dir': str(upload_dir),
        'fichier_ok': str(fichier_ok),
        'fichier_ko': str(fichier_ko),
    }

def test_timeline_bien_inconnu_retourne_liste_vide(db_test):
    """Documentation retirée de la version publique."""
    from db.timeline import get_timeline_bien
    assert get_timeline_bien('INCONNU') == []

def test_timeline_id_vide_retourne_liste_vide(db_test):
    """Documentation retirée de la version publique."""
    from db.timeline import get_timeline_bien
    assert get_timeline_bien('') == []
    assert get_timeline_bien(None) == []

def test_timeline_agrege_tous_types_evenements(bien_riche_timeline):
    """Documentation retirée de la version publique."""
    from db.timeline import get_timeline_bien
    events = get_timeline_bien(bien_riche_timeline['id_bien'])
    types = {e['type'] for e in events}

    assert 'acquisition' in types, "Acquisition (acte notarié) non détectée"
    assert 'travaux_debut' in types, "Début de travaux non détecté"
    assert 'travaux_fin' in types, "Fin de travaux non détectée"
    assert 'sinistre' in types, "Sinistre non détecté"
    assert 'bail_entree' in types, "Entrée locataire non détectée"
    assert 'bail_sortie' in types, "Sortie locataire (statut Sorti) non détectée"
    assert 'regularisation' in types, "Régularisation de charges non détectée"
    assert 'document_cle' in types, "Document clé (DPE) non détecté"
    assert 'vente_tentee' in types, "Compromis sans acte final → vente tentée"

def test_timeline_tri_chronologique_croissant(bien_riche_timeline):
    """Documentation retirée de la version publique."""
    from db.timeline import get_timeline_bien
    events = get_timeline_bien(bien_riche_timeline['id_bien'])
    dates = [e['date'] for e in events]
    assert dates == sorted(dates), f"Timeline non triée : {dates}"

def test_timeline_champs_normalises(bien_riche_timeline):
    """Documentation retirée de la version publique."""
    from db.timeline import get_timeline_bien
    events = get_timeline_bien(bien_riche_timeline['id_bien'])
    assert len(events) > 0
    for ev in events:
        assert 'date' in ev
        assert 'date_fr' in ev
        assert 'type' in ev
        assert 'libelle' in ev
        assert 'icone' in ev
        assert 'couleur' in ev

        assert len(ev['date']) == 10
        assert ev['date'][4] == '-' and ev['date'][7] == '-'

def test_timeline_sortie_bail_uniquement_si_statut_sorti(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique) "
        "VALUES ('S1', 'S1', 'SCI IR')"
    )
    conn.execute(
        "INSERT INTO biens (id_bien, adresse_complete, id_societe, usage_bien, surface_m2) "
        "VALUES ('B-ACT', '1 rue A', 'S1', 'habitation_nu', 40.0)"
    )
    conn.execute(
        "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, "
        " date_entree_bail, date_expiration_bail, statut_locataire) "
        "VALUES ('L-ACT', 'B-ACT', 'Actif Test', "
        "        '2024-01-01', '2027-12-31', 'Actif')"
    )
    conn.commit()
    conn.close()

    from db.timeline import get_timeline_bien
    events = get_timeline_bien('B-ACT')
    types = [e['type'] for e in events]
    assert 'bail_entree' in types
    assert 'bail_sortie' not in types, (
        "Un locataire Actif ne doit pas générer bail_sortie (date_expiration = fin prévisionnelle)"
    )

def test_timeline_vente_tentee_supprimee_si_acte_final(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique) "
        "VALUES ('S2', 'S2', 'SCI IR')"
    )
    conn.execute(
        "INSERT INTO biens (id_bien, adresse_complete, id_societe, usage_bien, surface_m2) "
        "VALUES ('B-VDU', '1 rue V', 'S2', 'habitation_nu', 40.0)"
    )

    conn.execute(
        "INSERT INTO documents (id_document, type_document, nom_fichier, date_emission) "
        "VALUES ('D-CPR', 'compromis_vente', 'c.pdf', '2024-02-01')"
    )
    conn.execute("INSERT INTO document_biens (id_document, id_bien) VALUES ('D-CPR', 'B-VDU')")
    conn.execute(
        "INSERT INTO documents (id_document, type_document, nom_fichier, date_emission) "
        "VALUES ('D-ACT', 'acte_vente', 'a.pdf', '2024-05-01')"
    )
    conn.execute("INSERT INTO document_biens (id_document, id_bien) VALUES ('D-ACT', 'B-VDU')")
    conn.commit()
    conn.close()

    from db.timeline import get_timeline_bien
    events = get_timeline_bien('B-VDU')
    types = [e['type'] for e in events]

    assert 'vente_tentee' not in types

    assert types.count('document_cle') >= 2

def test_route_timeline_bien_inconnu_404(app_test):
    """Documentation retirée de la version publique."""
    client = app_test.test_client()
    r = client.get('/biens/INEXISTANT/timeline')
    assert r.status_code == 404

def test_route_timeline_200_ok(app_test, bien_riche_timeline):
    """Documentation retirée de la version publique."""
    client = app_test.test_client()
    r = client.get(f"/biens/{bien_riche_timeline['id_bien']}/timeline")
    assert r.status_code == 200
    body = r.get_data(as_text=True)

    assert 'Timeline' in body or 'timeline' in body
    assert 'Acquisition' in body or 'acquisition' in body.lower()

    assert 'Exporter le dossier' in body

def test_route_export_bien_inconnu_404(app_test):
    """Documentation retirée de la version publique."""
    client = app_test.test_client()
    r = client.get('/biens/INEXISTANT/exporter_dossier')
    assert r.status_code == 404

def test_route_export_renvoie_zip_valide(app_test, bien_riche_timeline):
    """Documentation retirée de la version publique."""
    client = app_test.test_client()
    r = client.get(f"/biens/{bien_riche_timeline['id_bien']}/exporter_dossier")
    assert r.status_code == 200, r.get_data(as_text=True)[:300]
    assert r.mimetype == 'application/zip'
    assert r.data

    with zipfile.ZipFile(io.BytesIO(r.data), 'r') as zf:
        noms = zf.namelist()
        assert 'README.txt' in noms, f"README.txt absent. Contenu : {noms}"

        assert (
            'fiche_bien_synthese.pdf' in noms
            or 'fiche_bien_synthese.ERREUR.txt' in noms
        ), f"PDF/fallback absent. Contenu : {noms}"
        assert 'documents_index.csv' in noms, f"CSV absent. Contenu : {noms}"

def test_export_readme_contient_identifiant_bien(app_test, bien_riche_timeline):
    """Documentation retirée de la version publique."""
    from services.export_dossier import generer_export_dossier_bien
    with app_test.test_request_context():
        zip_bytes, nom = generer_export_dossier_bien(bien_riche_timeline['id_bien'])
    with zipfile.ZipFile(io.BytesIO(zip_bytes), 'r') as zf:
        readme = zf.read('README.txt').decode('utf-8')
    assert 'B-C2' in readme
    assert '10 rue Test' in readme
    assert 'SCI Test C2' in readme

def test_export_nom_fichier_contient_id_bien_et_date(app_test, bien_riche_timeline):
    """Documentation retirée de la version publique."""
    from services.export_dossier import generer_export_dossier_bien
    with app_test.test_request_context():
        _, nom = generer_export_dossier_bien(bien_riche_timeline['id_bien'])
    assert nom.startswith('dossier_B-C2_')
    assert nom.endswith('.zip')

def test_export_securite_fichier_hors_zone_exclu(app_test, bien_riche_timeline):
    """Documentation retirée de la version publique."""
    from services.export_dossier import generer_export_dossier_bien
    with app_test.test_request_context():
        zip_bytes, _ = generer_export_dossier_bien(bien_riche_timeline['id_bien'])
    with zipfile.ZipFile(io.BytesIO(zip_bytes), 'r') as zf:
        noms = zf.namelist()

        chemins_documents = [n for n in noms if n.startswith('documents/')]
        fichier_ko_nom = os.path.basename(bien_riche_timeline['fichier_ko'])
        for n in chemins_documents:
            assert fichier_ko_nom not in n, (
                f"Fichier hors zone autorisée présent dans le ZIP : {n}"
            )

def test_export_inclut_fichier_autorise(app_test, bien_riche_timeline):
    """Documentation retirée de la version publique."""
    from services.export_dossier import generer_export_dossier_bien
    with app_test.test_request_context():
        zip_bytes, _ = generer_export_dossier_bien(bien_riche_timeline['id_bien'])
    with zipfile.ZipFile(io.BytesIO(zip_bytes), 'r') as zf:
        noms = zf.namelist()
        chemins_documents = [n for n in noms if n.startswith('documents/')]
        fichier_ok_nom = os.path.basename(bien_riche_timeline['fichier_ok'])

        assert any(fichier_ok_nom in n for n in chemins_documents), (
            f"Fichier autorisé absent du ZIP. Contenu documents/: {chemins_documents}"
        )

def test_export_csv_liste_tous_documents(app_test, bien_riche_timeline):
    """Documentation retirée de la version publique."""
    from services.export_dossier import generer_export_dossier_bien
    with app_test.test_request_context():
        zip_bytes, _ = generer_export_dossier_bien(bien_riche_timeline['id_bien'])
    with zipfile.ZipFile(io.BytesIO(zip_bytes), 'r') as zf:
        contenu_csv = zf.read('documents_index.csv').decode('utf-8-sig')

    reader = csv.reader(io.StringIO(contenu_csv), delimiter=';')
    rows = list(reader)

    assert len(rows) >= 5, f"CSV incomplet : {len(rows)} lignes"
    ids = [r[0] for r in rows[1:]]
    assert 'DOC-ACQ' in ids
    assert 'DOC-DPE' in ids
    assert 'DOC-CPV' in ids
    assert 'DOC-KO' in ids

    header = rows[0]
    idx_present = header.index('fichier_present_archive')
    idx_id = header.index('id_document')
    present_par_id = {r[idx_id]: r[idx_present] for r in rows[1:]}
    assert present_par_id['DOC-ACQ'] == 'oui'
    assert present_par_id['DOC-KO'] == 'non', (
        "Le document hors zone doit être marqué 'non' dans le CSV"
    )

def test_export_bien_contient_synthese_preuve(app_test, bien_riche_timeline):
    """Documentation retirée de la version publique."""
    from services.export_dossier import generer_export_dossier_bien
    with app_test.test_request_context():
        zip_bytes, _ = generer_export_dossier_bien(bien_riche_timeline['id_bien'])
    with zipfile.ZipFile(io.BytesIO(zip_bytes), 'r') as zf:
        assert 'synthese_preuve.txt' in zf.namelist()
        synthese = zf.read('synthese_preuve.txt').decode('utf-8')
    assert 'SYNTHESE DES PREUVES' in synthese
    assert 'MANQUES ET INCERTITUDES' in synthese
    assert 'Present' in synthese
    assert 'Manquant' in synthese
    assert 'ne vaut pas preuve exhaustive' in synthese

def test_route_export_locataire_renvoie_zip_avec_synthese(app_test, db_test, bien_riche_timeline):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO documents (id_document, type_entite, id_entite, type_document, "
        " nom_fichier, date_emission, chemin_fichier_absolu, statut) "
        "VALUES ('DOC-LOC-BAIL', 'locataire', 'LOC-ACT', 'Contrat de bail', "
        "        'bail_locataire.pdf', '2023-09-01', ?, 'Valide')",
        (bien_riche_timeline['fichier_ok'],)
    )
    conn.execute(
        "INSERT INTO document_locataires (id_document, id_locataire) "
        "VALUES ('DOC-LOC-BAIL', 'LOC-ACT')"
    )
    conn.commit()
    conn.close()

    client = app_test.test_client()
    r = client.get('/locataires/LOC-ACT/exporter_dossier')
    assert r.status_code == 200, r.get_data(as_text=True)[:300]
    assert r.mimetype == 'application/zip'
    with zipfile.ZipFile(io.BytesIO(r.data), 'r') as zf:
        noms = zf.namelist()
        assert 'README.txt' in noms
        assert 'synthese_preuve.txt' in noms
        assert 'documents_index.csv' in noms
        synthese = zf.read('synthese_preuve.txt').decode('utf-8')
        index_csv = zf.read('documents_index.csv').decode('utf-8-sig')
    assert 'locataire' in synthese
    assert 'present' in synthese.lower()
    assert 'manquant' in synthese.lower()
    assert 'DOC-LOC-BAIL' in index_csv
    assert 'document_locataires' in index_csv

def test_export_bien_sans_documents(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique) "
        "VALUES ('SVIDE', 'S vide', 'SCI IR')"
    )
    conn.execute(
        "INSERT INTO biens (id_bien, adresse_complete, id_societe, usage_bien, surface_m2) "
        "VALUES ('B-VIDE', '2 rue vide', 'SVIDE', 'habitation_nu', 30.0)"
    )
    conn.commit()
    conn.close()

    from services.export_dossier import generer_export_dossier_bien
    with app_test.test_request_context():
        zip_bytes, nom = generer_export_dossier_bien('B-VIDE')
    with zipfile.ZipFile(io.BytesIO(zip_bytes), 'r') as zf:
        noms = zf.namelist()
        assert 'README.txt' in noms
        assert 'documents_index.csv' in noms

        assert not any(n.startswith('documents/') for n in noms), noms

def test_export_valueerror_si_bien_inconnu(app_test):
    """Documentation retirée de la version publique."""
    from services.export_dossier import generer_export_dossier_bien
    with app_test.test_request_context():
        with pytest.raises(ValueError):
            generer_export_dossier_bien('ABSENT')

def test_export_nom_fichier_assaini(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique) "
        "VALUES ('SX', 'SX', 'SCI IR')"
    )
    conn.execute(
        "INSERT INTO biens (id_bien, adresse_complete, id_societe, usage_bien, surface_m2) "
        "VALUES ('B/slash:colon', '3 rue X', 'SX', 'habitation_nu', 30.0)"
    )
    conn.commit()
    conn.close()

    from services.export_dossier import generer_export_dossier_bien
    with app_test.test_request_context():
        _, nom = generer_export_dossier_bien('B/slash:colon')

    for c in '/\\:*?"<>|':
        assert c not in nom, f"Caractère {c!r} présent dans {nom}"
    assert nom.endswith('.zip')

def test_fiche_bien_affiche_bouton_timeline(app_test, bien_riche_timeline):
    """Documentation retirée de la version publique."""
    client = app_test.test_client()
    r = client.get(f"/biens/{bien_riche_timeline['id_bien']}/modifier")
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert 'Timeline' in body
    assert 'Exporter le dossier' in body

    assert f"/biens/{bien_riche_timeline['id_bien']}/timeline" in body
    assert f"/biens/{bien_riche_timeline['id_bien']}/exporter_dossier" in body
