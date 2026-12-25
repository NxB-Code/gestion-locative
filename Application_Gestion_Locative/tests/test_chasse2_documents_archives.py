"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

@pytest.fixture
def parc(app_test, db_test):
    _sql(db_test, "INSERT INTO societes (id_societe, nom_societe, forme_juridique, assujetti_tva) "
                  "VALUES ('S1', 'SCI Fictive', 'SCI', 1)")
    _sql(db_test, "INSERT INTO parametres (cle, valeur, id_societe) VALUES ('tva_periodicite', 'annuelle', 'S1')")
    _sql(db_test, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, statut_bien, usage_bien) "
                  "VALUES ('B1', 'S1', '1 rue Fictive', 40, 'Loué', 'habitation_nu')")
    _sql(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, statut_locataire) "
                  "VALUES ('L1', 'B1', 'Occupant fictif', 'Actif')")
    return app_test

def _document(db, voie, type_document, id_document='D1', **colonnes):
    """Documentation retirée de la version publique."""
    cible = {'bien': 'B1', 'locataire': 'L1', 'societe': 'S1'}
    valeurs = {'id_document': id_document, 'type_document': type_document, 'statut': 'Valide',
               'type_entite': voie if voie in cible else '', 'id_entite': cible.get(voie, ''), **colonnes}
    _sql(db, f"INSERT INTO documents ({', '.join(valeurs)}) VALUES ({', '.join('?' * len(valeurs))})", tuple(valeurs.values()))
    if voie == 'lien_bien':
        _sql(db, "INSERT INTO document_biens (id_document, id_bien) VALUES (?, 'B1')", (id_document,))
    elif voie == 'lien_locataire':
        _sql(db, "INSERT INTO document_locataires (id_document, id_locataire) VALUES (?, 'L1')", (id_document,))

def _corbeille(client, db, id_document='D1'):
    """Documentation retirée de la version publique."""
    assert client.post(f'/documents/{id_document}/supprimer').status_code == 302
    assert _sql(db, 'SELECT archive, statut FROM documents WHERE id_document = ?', (id_document,)) == [(1, 'Valide')]

def _expires(id_societe):
    from db.alertes import get_documents_expirants
    return [d['id_document'] for d in get_documents_expirants(jours=30, id_societe=id_societe)]

VOIES_EXPIRATION = [('bien', {'date_expiration': '2026-01-31'}), ('lien_bien', {'date_emission': '2020-01-31'}),
                    ('lien_locataire', {'date_emission': '2020-01-31'})]

@pytest.mark.parametrize('id_societe', [None, 'S1'])
@pytest.mark.parametrize('voie, dates', VOIES_EXPIRATION)
def test_document_expire_archive_n_alerte_plus(parc, db_test, voie, dates, id_societe):
    _document(db_test, voie, 'assurance_pno', **dates)
    _document(db_test, voie, 'assurance_pno', 'D2', **dates)
    assert sorted(_expires(id_societe)) == ['D1', 'D2']
    _corbeille(parc, db_test)
    assert _expires(id_societe) == ['D2']

@pytest.mark.parametrize('id_societe', [None, 'S1'])
@pytest.mark.parametrize('voie, dates', VOIES_EXPIRATION)
@pytest.mark.parametrize('statut', ['Archive', 'Archivé'])
def test_document_expire_au_statut_archive_n_alerte_plus(parc, db_test, voie, dates, id_societe, statut):
    _document(db_test, voie, 'assurance_pno', **dates)
    assert _expires(id_societe) == ['D1']
    _sql(db_test, 'UPDATE documents SET statut = ?', (statut,))
    assert _expires(id_societe) == []

@pytest.mark.parametrize('voie', ['bien', 'lien_bien'])
def test_dpe_sans_date_archive_n_est_plus_a_verifier(parc, db_test, voie):
    _document(db_test, voie, 'diagnostic_dpe')
    assert _expires(None) == ['D1']
    _corbeille(parc, db_test)
    assert _expires(None) == []

def _manque_au_bien():
    from db.alertes import calculer_completude_bien, get_documents_manquants_biens
    libelle = 'DPE (Diagnostic de Performance Énergétique)'
    alerte = libelle in [m['document_manquant'] for m in get_documents_manquants_biens()]
    assert alerte == (libelle in calculer_completude_bien('B1')['liste_manquants'])
    return alerte

def _manque_au_locataire():
    from db.alertes import get_documents_manquants_locataires
    return 'Contrat de bail' in [m['document_manquant'] for m in get_documents_manquants_locataires()]

@pytest.mark.parametrize('voie, type_document, manque', [
    ('bien', 'DPE (Diagnostic de Performance Énergétique)', _manque_au_bien), ('lien_bien', 'diagnostic_dpe', _manque_au_bien),
    ('locataire', 'Contrat de bail', _manque_au_locataire), ('lien_locataire', 'bail', _manque_au_locataire)])
def test_le_seul_document_archive_est_de_nouveau_manquant(parc, db_test, voie, type_document, manque):
    assert manque()
    _document(db_test, voie, type_document)
    assert not manque()
    _sql(db_test, "UPDATE documents SET statut = 'Archive'")
    assert not manque()
    _sql(db_test, "UPDATE documents SET statut = 'Valide'")
    _corbeille(parc, db_test)
    assert manque()

def _societe_reclame(type_document):
    from db.alertes import get_documents_manquants_societes
    return type_document in [m['document_manquant'] for m in get_documents_manquants_societes()]

@pytest.mark.parametrize('type_document, message', [
    ('Statuts signés (version en vigueur)', None), ('K-bis (extrait RCS)', 'Aucun K-bis disponible.'),
    ('PV Assemblée Générale Ordinaire (AGO)', 'AGO')])
def test_document_de_la_societe_archive(parc, db_test, type_document, message):
    from db.fiscal.associes import verifier_coherence_societe

    def reclame():
        cote_fiche = [m for m in verifier_coherence_societe('S1') if message and message in m]
        return _societe_reclame(type_document), bool(cote_fiche)

    attendu = (True, bool(message))
    assert reclame() == attendu
    _document(db_test, 'societe', type_document, date_emission=date.today().isoformat())
    assert reclame() == (False, False)
    _corbeille(parc, db_test)
    assert reclame() == attendu

@pytest.mark.parametrize('voie', ['societe', 'lien_bien'])
def test_declaration_de_tva_archivee_est_de_nouveau_attendue(parc, db_test, voie):
    from db.alertes import get_alertes_echeance_tva

    def attendue():
        return [a['type'] for a in get_alertes_echeance_tva(aujourd_hui=date(2027, 3, 1))]

    assert attendue() == ['ca12']
    _document(db_test, voie, 'declaration_tva', annee_document=2026)
    assert attendue() == []
    _corbeille(parc, db_test)
    assert attendue() == ['ca12']
