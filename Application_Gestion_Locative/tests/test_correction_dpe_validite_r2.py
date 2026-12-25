"""Documentation retirée de la version publique."""
from datetime import date
import sqlite3

import pytest

from services.dossier_legal import construire_dossier_legal_minimum

def _socle(conn):
    conn.execute("INSERT INTO societes(id_societe,nom_societe) VALUES ('SOC-R2','SCI fictive')")
    conn.execute("""INSERT INTO biens(id_bien,id_societe,adresse_complete,surface_m2,
                 usage_bien,regime_location) VALUES ('BIEN-R2','SOC-R2','Adresse fictive',42,
                 'habitation_nu','Vide')""")
    conn.execute("""INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete)
                 VALUES ('LOC-R2','BIEN-R2','Locataire fictif')""")

def _piece(conn, identifiant, type_doc, emission, *, double_lien=False):
    conn.execute("""INSERT INTO documents(id_document,type_document,nom_fichier,date_emission,
                 statut) VALUES (?,?,?,?,?)""",
                 (identifiant, type_doc, identifiant + '.pdf', emission, 'Valide'))
    conn.execute("INSERT INTO document_biens(id_document,id_bien) VALUES (?,'BIEN-R2')",
                 (identifiant,))
    if double_lien:
        conn.execute("INSERT INTO document_locataires(id_document,id_locataire) VALUES (?,'LOC-R2')",
                     (identifiant,))

def _dpe(db_path):
    dossier = construire_dossier_legal_minimum('LOC-R2', aujourd_hui=date(2026, 9, 27))
    return next(item for item in dossier['items'] if item['code'] == 'dpe_individuel')

@pytest.mark.parametrize('type_doc', ['facture', 'dpe_copropriete'])
@pytest.mark.parametrize('double_lien', [False, True])
def test_piece_non_individuelle_ne_couvre_jamais_dpe(db_test, type_doc, double_lien):
    with sqlite3.connect(db_test) as conn:
        _socle(conn)
        _piece(conn, 'PIECE-REFUSEE', type_doc, '2022-01-01', double_lien=double_lien)
    item = _dpe(db_test)
    assert item['statut'] == 'manquant'
    assert item['sources'] == []

def test_facture_recente_ne_masque_pas_dpe_expire(db_test):
    with sqlite3.connect(db_test) as conn:
        _socle(conn)
        _piece(conn, 'FACTURE-RECENTE', 'facture', '2025-01-01', double_lien=True)
        _piece(conn, 'DPE-EXPIRE', 'diagnostic_dpe', '2018-01-01', double_lien=True)
    item = _dpe(db_test)
    assert item['statut'] == 'a_verifier'
    assert item['details']['validite_dpe'] == 'expire'
    assert [source['id'] for source in item['sources']] == ['DPE-EXPIRE']

def test_dpe_individuel_double_lien_reste_retenu(db_test):
    with sqlite3.connect(db_test) as conn:
        _socle(conn)
        _piece(conn, 'DPE-VALIDE', 'diagnostic_dpe', '2022-01-01', double_lien=True)
    item = _dpe(db_test)
    assert item['statut'] == 'present'
    assert item['details']['validite_dpe'] == 'valide'
    assert [source['id'] for source in item['sources']] == ['DPE-VALIDE']

def test_dpe_individuel_sans_date_reste_inconnu(db_test):
    with sqlite3.connect(db_test) as conn:
        _socle(conn)
        _piece(conn, 'DPE-SANS-DATE', 'diagnostic_dpe', '', double_lien=True)
    item = _dpe(db_test)
    assert item['statut'] == 'a_verifier'
    assert item['details']['validite_dpe'] == 'inconnu'
