"""Documentation retirée de la version publique."""
import sqlite3
from contextlib import contextmanager

import pytest

from db import rapprochement_loyers

_LOCATAIRE = 'loc_test_plein'

def _ecrire(db, requete, valeurs):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, valeurs)
        conn.commit()
    finally:
        conn.close()

def _loyer(db, identifiant, mois, encaisse):
    _ecrire(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, total_appele, "
                "total_encaisse_reel, rapproche, archive) VALUES (?, ?, ?, ?, ?, 1, 0)",
            (identifiant, mois, _LOCATAIRE, encaisse, encaisse))

def _ligne(db, identifiant, loyer, montant):
    _ecrire(db, "INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant, id_transaction_matched) "
                "VALUES (?, '2026-01-15', 'Virement fictif', ?, ?)", (identifiant, montant, loyer))

def _paiement(db, identifiant, loyer, montant):
    _ecrire(db, "INSERT INTO flux_paiements_details (id, id_transaction, date_paiement, montant_paye) "
                "VALUES (?, ?, '2026-01-15', ?)", (identifiant, loyer, montant))

def _journal(db, id_ligne, detail):
    _ecrire(db, "INSERT INTO journal_audit (type_action, entite_type, entite_id, detail_apres) "
                "VALUES ('ligne_rattachee', 'releve_bancaire', ?, ?)", (id_ligne, detail))

@pytest.fixture
def lectures_journal(monkeypatch):
    """Documentation retirée de la version publique."""
    lues = []
    vraie = rapprochement_loyers.get_db_context

    @contextmanager
    def espion(*args, **kwargs):
        with vraie(*args, **kwargs) as conn:
            conn.set_trace_callback(lambda sql: lues.append(sql) if 'journal_audit' in sql else None)
            yield conn

    monkeypatch.setattr(rapprochement_loyers, 'get_db_context', espion)
    return lues

def test_les_lectures_du_journal_ne_dependent_pas_du_nombre_de_lignes(db_avec_locataire, lectures_journal):
    db = db_avec_locataire['db_path']

    def semer(rangs):
        for rang in rangs:
            _loyer(db, f'F{rang}', f'2026-{rang:02d}', 1000)
            _ligne(db, f'L{rang}', f'F{rang}', 1000)
            _paiement(db, rang, f'F{rang}', 1000)

    semer(range(1, 3))
    rapprochement_loyers.loyers_rapproches_a_montrer()
    pour_deux_lignes = len(lectures_journal)
    del lectures_journal[:]
    semer(range(3, 13))
    rapprochement_loyers.loyers_rapproches_a_montrer()

    assert (pour_deux_lignes, len(lectures_journal)) == (1, 1)

@pytest.mark.parametrize('entrees, pris', [

    (['statut=Rapproché, id_transaction=F1, paiements=1', 'statut=Rapproché, id_transaction=F1, paiements=2'], 2),

    (['statut=Rapproché, id_transaction=F1, paiements=2', 'statut=Rapproché, id_transaction=F9, paiements=1'], 2),

    (['statut=Rapproché, id_transaction=F1, paiements=2', 'statut=Rapproché, id_transaction=F1'], 1),

    ([], 1),

    (['statut=Rapproché, id_transaction=F10, paiements=2'], 1),
], ids=['deux_entrees', 'autre_loyer', 'sans_paiement_nomme', 'journal_vide', 'prefixe'])
def test_le_journal_lu_d_avance_donne_les_memes_comptes(db_avec_locataire, entrees, pris):
    db = db_avec_locataire['db_path']
    _loyer(db, 'F1', '2026-01', 2000)
    _ligne(db, 'L1', 'F1', 1000)
    _paiement(db, 1, 'F1', 1000)
    _paiement(db, 2, 'F1', 1000)
    for detail in entrees:
        _journal(db, 'L1', detail)

    with rapprochement_loyers.get_db_context() as conn:
        journal = rapprochement_loyers._journal_des_rattachements(conn)
        avec = rapprochement_loyers.comptes_des_paiements(conn, _LOCATAIRE, journal)
        sans = rapprochement_loyers.comptes_des_paiements(conn, _LOCATAIRE)

    assert avec == sans
    assert sans[1] == {pris: 'F1'}

def test_vingt_cinq_lignes_affichees_une_seule_connexion(app_test, db_test, monkeypatch):
    from routes import rapprochement

    for rang in range(25):
        _ecrire(db_test, "INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant) "
                         "VALUES (?, '2026-01-15', 'Virement fictif', 1000)", (f'L{rang:02d}',))
    recues = []
    vraie = rapprochement.liens_ligne_releve

    def espion(id_ligne, conn=None):
        recues.append(conn)
        return vraie(id_ligne, conn)

    monkeypatch.setattr(rapprochement, 'liens_ligne_releve', espion)

    assert app_test.get('/rapprochement').status_code == 200
    assert len(recues) == 25
    assert recues[0] is not None
    assert all(conn is recues[0] for conn in recues)
