"""Documentation retirée de la version publique."""
import io
import sqlite3
import zipfile

import pytest

CONTENU = b'%PDF-1.4 etat des lieux fictif'

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

@pytest.fixture
def parc(app_test, db_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import helpers
    from db import core
    from routes import documents, edl
    dossier = tmp_path / 'uploads'
    dossier.mkdir()
    for module in (helpers, core, documents, edl):
        monkeypatch.setattr(module, 'UPLOAD_DIR', str(dossier))
    _sql(db_test, "INSERT INTO societes (id_societe, nom_societe) VALUES ('S1', 'SCI Fictive')")
    for bien, loc in (('B1', 'L1'), ('B2', 'L2')):
        _sql(db_test, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2) VALUES (?, 'S1', ?, 40)",
             (bien, f'{bien} rue Fictive'))
        _sql(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, statut_locataire) "
                      "VALUES (?, ?, ?, 'Actif')", (loc, bien, f'Occupant {loc}'))
    app_test.uploads = dossier
    return app_test

def _creer(client, type_edl='Entree', nom='pv_dupont.pdf', contenu=CONTENU, date_edl='2027-01-02'):
    return client.post('/bien/B1/edl/nouveau', content_type='multipart/form-data', data={
        'id_locataire': 'L1', 'date_edl': date_edl, 'type_edl': type_edl, 'realise_par': '',
        'document_edl': (io.BytesIO(contenu), nom)})

def _entree(id_locataire):
    from services.dossier_legal import construire_dossier_legal_minimum
    return next(i for i in construire_dossier_legal_minimum(id_locataire)['items'] if i['code'] == 'edl_entree')

def _fichiers_exportes(id_locataire):
    from services.export_dossier import generer_export_dossier_locataire
    octets, _ = generer_export_dossier_locataire(id_locataire)
    with zipfile.ZipFile(io.BytesIO(octets)) as archive:
        return {n: archive.read(n) for n in archive.namelist() if n.startswith('documents/')}

def _alertes_entree():
    from db.alertes import get_documents_manquants_locataires
    return sorted(m['id_locataire'] for m in get_documents_manquants_locataires()
                  if m['document_manquant'] == 'État des lieux entrée')

def test_etat_des_lieux_retrouve_dans_toutes_les_lectures(parc, db_test):
    from db.documents import get_documents_par_bien
    from db.recherche import recherche_globale
    assert _entree('L1')['statut'] == 'manquant' and _alertes_entree() == ['L1', 'L2']
    assert _creer(parc).status_code == 302

    ((id_document,),) = _sql(db_test, 'SELECT id_document FROM documents')
    assert _entree('L1')['statut'] == 'present' and _entree('L2')['statut'] == 'manquant'
    assert _fichiers_exportes('L1') == {'documents/pv_dupont.pdf': CONTENU} and _fichiers_exportes('L2') == {}
    assert [d['id_document'] for d in get_documents_par_bien('B1')] == [id_document] and not get_documents_par_bien('B2')
    assert _alertes_entree() == ['L2']
    assert 'pv_dupont.pdf' in parc.get('/documents').get_data(as_text=True)
    for mots in ('pv_dupont', 'Occupant L1', 'État des lieux entrée'):
        assert [d['id_document'] for d in recherche_globale(mots)['documents']] == [id_document], mots
    ouverture = parc.get(f'/documents/{id_document}/telecharger')
    assert ouverture.status_code == 200 and ouverture.data == CONTENU

@pytest.mark.parametrize('type_document, code, attendu', [
    ('État des lieux entrée', 'edl_entree', 'manquant'), ('bail', 'bail_signe', 'manquant'),
    ('attestation assurance', 'assurance_locataire', 'manquant'), ('amiante', 'ddt_diagnostics', 'present')])
def test_le_locataire_suivant_n_herite_pas_des_pieces_du_precedent(parc, db_test, type_document, code, attendu):
    """Documentation retirée de la version publique."""
    from services.dossier_legal import construire_dossier_legal_minimum

    def statut(loc):
        return next(i['statut'] for i in construire_dossier_legal_minimum(loc)['items'] if i['code'] == code)

    _sql(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, statut_locataire) "
                  "VALUES ('L3', 'B1', 'Occupant L3', 'Actif')")
    if code == 'edl_entree':
        assert _creer(parc).status_code == 302
        ((piece,),) = _sql(db_test, 'SELECT id_document FROM documents')
    else:
        piece = 'D1'
        _sql(db_test, "INSERT INTO documents (id_document, type_entite, id_entite, type_document, nom_fichier, statut) "
                      "VALUES ('D1', 'locataire', 'L1', ?, 'piece.pdf', 'Valide')", (type_document,))
        _sql(db_test, "INSERT INTO document_biens (id_document, id_bien) VALUES ('D1', 'B1')")
        _sql(db_test, "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('D1', 'L1')")
    assert (statut('L1'), statut('L3')) == ('present', attendu)
    _sql(db_test, "INSERT INTO document_locataires (id_document, id_locataire) VALUES (?, 'L3')", (piece,))
    assert (statut('L1'), statut('L3')) == ('present', 'present')

@pytest.mark.parametrize('type_edl, attendu', [('Entree', 'État des lieux entrée'), ('Sortie', 'État des lieux sortie')])
def test_ligne_ecrite(parc, db_test, type_edl, attendu):
    assert _creer(parc, type_edl).status_code == 302
    ((chemin,),) = _sql(db_test, 'SELECT document_chemin FROM etats_lieux')
    assert _sql(db_test, "SELECT type_entite, id_entite, type_document, nom_fichier, nom_affiche, date_emission, statut, "
                         "chemin_fichier, annee_document FROM documents") == [
        ('locataire', 'L1', attendu, 'pv_dupont.pdf', 'pv_dupont.pdf', '2027-01-02', 'Valide', chemin, 2027)]
    assert len([p for p in parc.uploads.rglob('*') if p.is_file()]) == 1
    assert _entree('L1')['statut'] == ('present' if type_edl == 'Entree' else 'manquant')
    assert _alertes_entree() == (['L2'] if type_edl == 'Entree' else ['L1', 'L2'])

def test_meme_fichier_deja_depose_n_empeche_pas_l_etat_des_lieux(parc, db_test):
    """Documentation retirée de la version publique."""
    assert _creer(parc).status_code == 302
    assert _creer(parc, 'Sortie').status_code == 302
    empreintes = [e for (e,) in _sql(db_test, 'SELECT hash_md5 FROM documents ORDER BY rowid')]
    assert len(empreintes) == 2 and empreintes[0] and not empreintes[1]

@pytest.mark.parametrize('table', ['documents', 'document_biens', 'document_locataires'])
def test_echec_du_rangement_ne_laisse_rien(parc, db_test, table):
    """Documentation retirée de la version publique."""
    _sql(db_test, f"CREATE TRIGGER panne BEFORE INSERT ON {table} BEGIN SELECT RAISE(ABORT, 'panne fictive'); END")
    reponse = _creer(parc)
    assert reponse.status_code == 200 and 'Aucune donnee partielle' in reponse.get_data(as_text=True)
    for lue in ('etats_lieux', 'documents', 'document_biens', 'document_locataires'):
        assert _sql(db_test, f'SELECT COUNT(*) FROM {lue}') == [(0,)], lue
    assert not [p for p in parc.uploads.rglob('*') if p.is_file()]

def test_date_illisible_ne_bloque_pas(parc, db_test):
    assert _creer(parc, date_edl='sans').status_code == 302
    assert _sql(db_test, 'SELECT date_emission, annee_document FROM documents') == [('sans', None)]
