"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.constats_charges import (
    ConstatInvalide, carte_constats, enregistrer_constat, lire_225, points_constats,
)
from db.core import get_db_context
from db.operations import archiver_bien

SOC = 'SCI-SL3B-C9'
ANNEE = 2026
TEXTE_VENTE = "La date de vente n'est pas connue : vérifiez que la vacance proposée s'arrête à la vente."

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, params)
        conn.commit()
    finally:
        conn.close()

def _sql_un(db, requete):
    conn = sqlite3.connect(db)
    try:
        return conn.execute(requete).fetchone()[0]
    finally:
        conn.close()

def _semer(db, recuperables=60000):
    """Documentation retirée de la version publique."""
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, siren, archive, regime_fiscal_2026) "
             "VALUES (?, 'SCI fictive', 'IR', 'SCI', '000000000', 0, '2072-IR')", (SOC,))
    _sql(db, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut, numero_fiscal) "
             "VALUES ('ASSO-C9', ?, 'Associé Unique', 100.0, 'Actif', '1111111111111')", (SOC,))
    for id_bien in ('B-VENDU', 'B-AUTRE'):
        _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, usage_bien, "
                 "type_lot, archive) VALUES (?, ?, ?, 50000, 5000, 40.0, 'habitation_nu', 'Appartement', 0)",
             (id_bien, SOC, f'1 rue {id_bien}'))
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, date_expiration_bail, "
             "statut_locataire, loyer_hc_bail, archive) VALUES ('L-ANCIEN', 'Ancien locataire', 'B-VENDU', '2023-01-01', "
             "'2025-12-31', 'Sorti', 50000, 0)")
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, "
             "loyer_hc_bail, archive) VALUES ('L-AUTRE', 'Locataire autre', 'B-AUTRE', '2023-01-01', 'Actif', 50000, 0)")
    if recuperables:
        _depense(db, 'D-RECUP', recuperables)

def _depense(db, id_depense, montant, archive=0):
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, "
             "archive) VALUES (?, '2026-03-15', 'Charges de copropriété', 'Charges récupérables T1', ?, ?, 'B-VENDU', 1, ?)",
         (id_depense, montant, SOC, archive))

def _ligne_vacance(id_bien='B-VENDU'):
    return next((l for l in carte_constats(SOC, ANNEE)['lignes'] if l['id_bien'] == id_bien and l['motif'] == 'vacance'), None)

def _codes():
    return {p['code']: p for p in points_constats(SOC, ANNEE)}

def test_q4_archive_avant_tout_constat_sur_la_carte(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    archiver_bien('B-VENDU')
    assert _sql_un(db_test, "SELECT archive FROM biens WHERE id_bien = 'B-VENDU'") == 1
    ligne = _ligne_vacance()
    assert ligne is not None
    assert (ligne['jours_vacants'], ligne['jours_annee'], ligne['base']) == (365, 365, 60000)
    assert ligne['proposition'] == 60000 and ligne['constat'] is None

def test_q4_le_constat_est_accepte_et_compte_en_225(db_test):
    _semer(db_test)
    archiver_bien('B-VENDU')
    enregistrer_constat(SOC, ANNEE, 'vacance', 60000, id_bien='B-VENDU')
    with get_db_context() as conn:
        assert lire_225(conn, SOC, ANNEE)['montant'] == 60000

def test_archive_sans_recuperables_reste_refuse(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, recuperables=0)
    archiver_bien('B-VENDU')
    assert _ligne_vacance() is None
    with pytest.raises(ConstatInvalide, match='archivé'):
        enregistrer_constat(SOC, ANNEE, 'vacance', 100, id_bien='B-VENDU')

    _sql(db_test, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, "
                  "archive) VALUES ('D-2025', '2025-03-15', 'Charges de copropriété', 'Année précédente', 90000, ?, 'B-VENDU', 1, 0)",
         (SOC,))
    assert _ligne_vacance() is None

def test_archive_et_depense_archivee_ne_compte_pas(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, recuperables=0)
    _depense(db_test, 'D-SUPPRIMEE', 60000, archive=1)
    archiver_bien('B-VENDU')
    assert _ligne_vacance() is None

def test_bien_actif_inchange(db_test):
    _semer(db_test)
    ligne = _ligne_vacance()
    assert ligne is not None and ligne['proposition'] == 60000
    assert TEXTE_VENTE not in [p['message'] for p in points_constats(SOC, ANNEE)]

def test_point_vente_pour_un_bien_archive_en_attente(db_test):
    _semer(db_test)
    archiver_bien('B-VENDU')
    point = _codes()['vente_date_inconnue']
    assert point['message'] == TEXTE_VENTE and point['nombre'] == 1
    assert 'constat_vacance_a_valider' in _codes()

def test_point_vente_disparait_une_fois_le_constat_valide(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    archiver_bien('B-VENDU')
    enregistrer_constat(SOC, ANNEE, 'vacance', 50000, id_bien='B-VENDU')
    assert 'vente_date_inconnue' not in _codes() and 'constat_vacance_a_valider' not in _codes()

def test_point_vente_absent_sans_bien_archive(db_test):
    _semer(db_test)
    assert 'vente_date_inconnue' not in _codes()

def test_a_revoir_bien_archive_sans_invitation_a_valider(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    enregistrer_constat(SOC, ANNEE, 'vacance', 60000, id_bien='B-VENDU')
    _sql(db_test, "UPDATE depenses SET archive = 1 WHERE id_depense = 'D-RECUP'")
    archiver_bien('B-VENDU')
    point = _codes()['constat_a_revoir']
    assert "plus un bien actif" in point['message']
    assert 'validez-le de nouveau' not in point['message']
    assert point['message'].endswith("Retirez le constat : rien n'est retiré automatiquement.")
    with get_db_context() as conn:
        assert lire_225(conn, SOC, ANNEE)['montant'] == 60000

def test_a_revoir_bien_actif_garde_l_invitation(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    enregistrer_constat(SOC, ANNEE, 'vacance', 60000, id_bien='B-VENDU')
    _sql(db_test, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, "
                  "loyer_hc_bail, archive) VALUES ('L-NOUVEAU', 'Nouveau', 'B-VENDU', '2026-01-01', 'Actif', 50000, 0)")
    point = _codes()['constat_a_revoir']
    assert 'validez-le de nouveau' in point['message']

def test_archive_et_prete_toute_l_annee_libelle_mesure(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    enregistrer_constat(SOC, ANNEE, 'vacance', 60000, id_bien='B-VENDU')
    _sql(db_test, "INSERT INTO biens_prets_gratuits (id_bien, date_debut, date_fin, occupant, archive) "
                  "VALUES ('B-VENDU', '2020-01-01', '', 'Occupant fictif non associé', 0)")
    archiver_bien('B-VENDU')
    point = _codes()['constat_a_revoir']
    assert "bien prêté gratuitement toute l'année" in point['message'] and 'plus un bien actif' not in point['message']
    assert 'validez-le de nouveau' not in point['message']

def test_archive_et_prete_toute_l_annee_aucune_ligne(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    _sql(db_test, "INSERT INTO biens_prets_gratuits (id_bien, date_debut, date_fin, occupant, archive) "
                  "VALUES ('B-VENDU', '2020-01-01', '', 'Occupant fictif non associé', 0)")
    archiver_bien('B-VENDU')
    assert _ligne_vacance() is None and 'vente_date_inconnue' not in _codes()
