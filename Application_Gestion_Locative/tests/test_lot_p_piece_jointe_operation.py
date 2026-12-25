# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import io
import re
import sqlite3

import pytest

CONTENU_D1 = b'%PDF-1.4 facture D1'
CONTENU_LOYER = b'%PDF-1.4 avis loyer'

@pytest.fixture
def monde(app_test, db_test, tmp_path, monkeypatch):
    import helpers
    uploads = tmp_path / 'uploads'
    uploads.mkdir()
    monkeypatch.setattr(helpers, 'UPLOAD_DIR', str(uploads))
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes(id_societe, nom_societe) VALUES ('LP-S', 'SCI LOT P')")
    conn.execute("INSERT INTO depenses(id_depense, id_societe, montant, date_depense, id_ligne_bancaire, rapproche) "
                 "VALUES ('LP-D1', 'LP-S', 10000, '2026-03-02', 'LP-L1', 1)")
    conn.execute("INSERT INTO depenses(id_depense, id_societe, montant, date_depense) "
                 "VALUES ('LP-D2', 'LP-S', 5000, '2026-03-05')")
    conn.execute("INSERT INTO releve_bancaire(id_ligne, date_operation, libelle, montant, sens, id_societe, statut) "
                 "VALUES ('LP-L1', '2026-03-02', 'PRLV PLOMBIER', 10000, 'debit', 'LP-S', 'Rapproché')")
    conn.execute("INSERT INTO releve_bancaire(id_ligne, date_operation, libelle, montant, sens, id_societe, "
                 "id_transaction_matched, statut) "
                 "VALUES ('LP-L2', '2026-03-03', 'VIR LOYER', 60000, 'credit', 'LP-S', 'LP-F1', 'Rapproché')")
    conn.execute("INSERT INTO releve_bancaire(id_ligne, date_operation, libelle, montant, sens, id_societe, statut) "
                 "VALUES ('LP-L3', '2026-03-04', 'LIBRE', 100, 'credit', 'LP-S', 'Non rapproché')")
    conn.execute("INSERT INTO flux_financiers(id_transaction) VALUES ('LP-F1')")
    (uploads / 'flux').mkdir()
    (uploads / 'flux' / 'avis.pdf').write_bytes(CONTENU_LOYER)
    conn.execute("INSERT INTO documents_flux(id_transaction, nom_fichier, chemin_fichier) "
                 "VALUES ('LP-F1', 'avis-loyer.pdf', 'flux/avis.pdf')")
    conn.commit()
    conn.close()
    return {'db': db_test, 'client': app_test, 'uploads': uploads, 'tmp': tmp_path}

def sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in conn.execute(requete, params)]
        conn.commit()
        return rows
    finally:
        conn.close()

def jeton(monde):
    page = monde['client'].get('/depenses/ajouter').get_data(as_text=True)
    return re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page).group(1)

def deposer(monde, type_entite, ident, nom='facture.pdf', contenu=CONTENU_D1, avec_jeton=True):
    data = {'fichier': (io.BytesIO(contenu), nom)}
    if avec_jeton:
        data['csrf_token'] = jeton(monde)
    return monde['client'].post(f'/pieces/{type_entite}/{ident}/deposer', data=data,
                                content_type='multipart/form-data')

def pieces_en_base(monde, type_entite=None):
    q = "SELECT * FROM documents WHERE type_document = 'Pièce justificative'"
    if type_entite:
        return sql(monde['db'], q + " AND type_entite = ?", (type_entite,))
    return sql(monde['db'], q)

def fichiers(monde):
    return sorted(p for p in monde['uploads'].rglob('*') if p.is_file() and 'flux' not in p.parts)

def visibles(type_entite, ident):
    from db.pieces_operations import pieces_visibles
    return pieces_visibles(type_entite, ident)

def test_depot_accepte_pdf_sous_pieces_annee_et_enregistre_la_ligne(monde):
    assert deposer(monde, 'depense', 'LP-D1').status_code == 302
    lignes = pieces_en_base(monde, 'depense')
    assert len(lignes) == 1 and lignes[0]['id_entite'] == 'LP-D1'
    assert lignes[0]['statut'] == 'Valide' and not lignes[0]['archive']
    fich = fichiers(monde)
    assert len(fich) == 1
    assert fich[0].parent == monde['uploads'] / 'pieces' / '2026'
    assert fich[0].read_bytes() == CONTENU_D1
    assert lignes[0]['chemin_fichier'].replace('\\', '/').startswith('pieces/2026/')

def test_depot_refuse_extension_exe_sans_fichier_ni_ligne(monde):
    resp = deposer(monde, 'depense', 'LP-D1', nom='script.exe', contenu=b'MZ')
    assert resp.status_code == 302
    assert pieces_en_base(monde) == [] and fichiers(monde) == []

def test_depot_assainit_un_nom_avec_remontee_de_dossier(monde):
    assert deposer(monde, 'ligne_bancaire', 'LP-L3', nom='../../x.pdf').status_code == 302
    fich = fichiers(monde)
    assert [f.name for f in fich] == ['x.pdf']
    assert monde['uploads'] in fich[0].parents
    assert not (monde['tmp'] / 'x.pdf').exists()
    ligne = pieces_en_base(monde, 'ligne_bancaire')[0]
    assert '..' not in ligne['chemin_fichier'] and ligne['nom_affiche'] == 'x.pdf'

@pytest.mark.parametrize('type_entite, ident', [
    ('depense', 'LP-INEXISTANTE'), ('ligne_bancaire', 'LP-INEXISTANTE'), ('flux', 'LP-F1')])
def test_depot_sur_operation_inexistante_404_sans_fichier(monde, type_entite, ident):
    assert deposer(monde, type_entite, ident).status_code == 404
    assert pieces_en_base(monde) == [] and fichiers(monde) == []
    assert not (monde['uploads'] / 'pieces').exists()

def test_depot_sans_jeton_csrf_refuse_sans_ecriture(monde):
    assert deposer(monde, 'depense', 'LP-D1', avec_jeton=False).status_code == 400
    assert pieces_en_base(monde) == [] and fichiers(monde) == []

def test_piece_de_d1_visible_sur_l1_et_inversement_d2_seulement_la_sienne(monde):
    deposer(monde, 'depense', 'LP-D1')
    deposer(monde, 'depense', 'LP-D2', nom='d2.pdf', contenu=b'%PDF d2')
    sur_l1 = visibles('ligne_bancaire', 'LP-L1')
    assert [(p['origine'], p['retirable']) for p in sur_l1] == [('de la dépense', False)]
    deposer(monde, 'ligne_bancaire', 'LP-L1', nom='releve.pdf', contenu=b'%PDF rel')
    sur_d1 = visibles('depense', 'LP-D1')
    assert sorted(p['origine'] for p in sur_d1) == ['', 'de la ligne bancaire']
    sur_d2 = visibles('depense', 'LP-D2')
    assert [p['origine'] for p in sur_d2] == [''] and sur_d2[0]['nom'] == 'd2.pdf'
    assert all(p['origine'] != 'de la dépense' for p in visibles('ligne_bancaire', 'LP-L3'))

def test_lien_par_id_transaction_matched_vers_la_depense(monde):
    sql(monde['db'], "UPDATE depenses SET id_ligne_bancaire = '' WHERE id_depense = 'LP-D1'")
    sql(monde['db'], "UPDATE releve_bancaire SET id_transaction_matched = 'LP-D1' WHERE id_ligne = 'LP-L1'")
    deposer(monde, 'depense', 'LP-D1')
    assert [p['origine'] for p in visibles('ligne_bancaire', 'LP-L1')] == ['de la dépense']

def test_piece_du_loyer_visible_sur_l2_et_son_lien_s_ouvre(monde):
    sur_l2 = visibles('ligne_bancaire', 'LP-L2')
    assert [(p['origine'], p['famille'], p['retirable']) for p in sur_l2] == [('du loyer', 'flux', False)]

def test_page_socle_affiche_les_pieces_des_deux_cotes(monde):
    deposer(monde, 'depense', 'LP-D1')
    html = monde['client'].get('/comptabilite/socle?id_societe=LP-S').get_data(as_text=True)
    ligne = {m.group(1): m.group(2) for m in re.finditer(
        r'data-operation="ligne_bancaire:(LP-L\d)"(.*?)</span>\s*</td>', html, re.S)}
    assert set(ligne) == {'LP-L1', 'LP-L2', 'LP-L3'}
    assert 'de la dépense' in ligne['LP-L1'] and 'facture' in ligne['LP-L1']
    assert 'du loyer' in ligne['LP-L2'] and 'avis-loyer.pdf' in ligne['LP-L2']
    assert 'Joindre la pièce' in ligne['LP-L3']
    fiche = monde['client'].get('/depenses/LP-D1/modifier').get_data(as_text=True)
    assert 'data-operation="depense:LP-D1"' in fiche and 'Pièces jointes (1)' in fiche

def test_lecture_rend_les_octets_exacts_et_refuse_une_pieces_archivee(monde):
    deposer(monde, 'depense', 'LP-D1')
    ident = pieces_en_base(monde)[0]['id_document']
    assert monde['client'].get(f'/pieces/{ident}').data == CONTENU_D1
    assert monde['client'].get('/pieces/PJ-INCONNUE').status_code == 404
    sql(monde['db'], "UPDATE documents SET archive = 1, statut = 'Archivé' WHERE id_document = ?", (ident,))
    assert monde['client'].get(f'/pieces/{ident}').status_code == 404

def test_lecture_refuse_un_chemin_qui_sort_de_upload_dir(monde):
    (monde['tmp'] / 'secret.txt').write_bytes(b'SECRET HORS UPLOAD')
    sql(monde['db'],
        "INSERT INTO documents(id_document, type_entite, id_entite, type_document, nom_fichier, statut, "
        "chemin_fichier, archive) VALUES ('PJ-EVIL', 'depense', 'LP-D1', 'Pièce justificative', 's.txt', "
        "'Valide', '../secret.txt', 0)")
    resp = monde['client'].get('/pieces/PJ-EVIL')
    assert resp.status_code == 403 and b'SECRET' not in resp.data

def test_lecture_ne_sert_pas_un_document_d_un_autre_type(monde):
    (monde['uploads'] / 'autre.txt').write_bytes(b'AUTRE')
    sql(monde['db'],
        "INSERT INTO documents(id_document, type_entite, id_entite, type_document, nom_fichier, statut, "
        "chemin_fichier, archive) VALUES ('DOC-BAIL', 'locataire', 'X', 'Bail', 'autre.txt', "
        "'Valide', 'autre.txt', 0)")
    assert monde['client'].get('/pieces/DOC-BAIL').status_code == 404

def test_retrait_archive_sans_effacer_le_fichier(monde):
    deposer(monde, 'depense', 'LP-D1')
    ligne = pieces_en_base(monde)[0]
    fich = fichiers(monde)
    resp = monde['client'].post(f"/pieces/{ligne['id_document']}/retirer", data={'csrf_token': jeton(monde)})
    assert resp.status_code == 302
    apres = pieces_en_base(monde)[0]
    assert apres['statut'] == 'Archivé' and apres['archive'] == 1
    assert visibles('depense', 'LP-D1') == [] and visibles('ligne_bancaire', 'LP-L1') == []
    assert fichiers(monde) == fich and fich[0].read_bytes() == CONTENU_D1

def test_retrait_sans_jeton_ou_d_un_autre_type_ne_change_rien(monde):
    deposer(monde, 'depense', 'LP-D1')
    ident = pieces_en_base(monde)[0]['id_document']
    assert monde['client'].post(f'/pieces/{ident}/retirer').status_code == 400
    sql(monde['db'],
        "INSERT INTO documents(id_document, type_entite, id_entite, type_document, statut, archive) "
        "VALUES ('DOC-BAIL', 'locataire', 'X', 'Bail', 'Valide', 0)")
    monde['client'].post('/pieces/DOC-BAIL/retirer', data={'csrf_token': jeton(monde)})
    assert sql(monde['db'], "SELECT statut, archive FROM documents WHERE id_document='DOC-BAIL'") == [
        {'statut': 'Valide', 'archive': 0}]
    assert len(visibles('depense', 'LP-D1')) == 1
