"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.loyers import get_document_paiement_flux, get_quittance_trimestrielle

LOYER = 63500
CHARGES = 18700
CLE_ID = 'identifiant_fiscal_local'
CLE_LIB = 'libelle_provisions'

def _locataire(db_path, id_loc, *, identifiant=None, libelle=None, mode=''):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES ('soc_a6', 'SCI A6')")
    conn.execute(
        """INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base, charges_base,
                              identifiant_fiscal_local)
           VALUES (?, 'soc_a6', '1 rue A6', 42.0, ?, ?, ?)""", (f"bien_{id_loc}", LOYER, CHARGES, identifiant))
    conn.execute(
        """INSERT INTO locataires
               (id_locataire, id_bien_affecte, identite_complete, email_contact, consentement_email,
                periodicite_quittance, statut_locataire, date_entree_bail, date_expiration_bail,
                renouvellement_tacite, loyer_hc_bail, charges_bail, depot_garantie, loyer_hc_indexe,
                libelle_provisions, mode_charges_commercial)
           VALUES (?, ?, ?, 'a6@example.test', 1, 'Trimestrielle', 'Actif', '2024-01-01', '2030-12-31', 1,
                   ?, ?, ?, ?, ?, ?)""",
        (id_loc, f"bien_{id_loc}", f"Locataire {id_loc}", LOYER, CHARGES, LOYER, LOYER, libelle, mode))
    for mois in ('2025-01', '2025-02', '2025-03'):
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, date_encaissement, solde_comptable, statut_paiement, type_document,
                    numero_quittance, archive)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 'Soldé', 'Quittance', ?, 0)""",
            (f"flx_{id_loc}_{mois}", mois, id_loc, LOYER, CHARGES, LOYER + CHARGES, LOYER + CHARGES,
             f"{mois}-05", f"Q-{mois}-{id_loc}"))
    conn.commit()
    conn.close()

def _mensuelle(id_loc, mois='2025-02'):
    flux = {'id_transaction': f"flx_{id_loc}_{mois}", 'id_locataire': id_loc, 'archive': 0, 'mois_facturation': mois}
    return get_document_paiement_flux(flux)

def _trimestrielle(id_loc):
    loc, data = get_quittance_trimestrielle(id_loc, 2025, 1)
    assert loc
    return data

def test_identifiant_renseigne_present_mensuelle_et_trimestrielle(db_test):
    _locataire(db_test, 'L-A', identifiant='ID-FICTIF-0001')
    data = _trimestrielle('L-A')
    assert _mensuelle('L-A')[CLE_ID] == 'ID-FICTIF-0001'
    assert data['document'][CLE_ID] == 'ID-FICTIF-0001'
    assert data['total']['document_paiement'][CLE_ID] == 'ID-FICTIF-0001'

@pytest.mark.parametrize('valeur', [None, '', '   '])
def test_identifiant_vide_ou_null_rien_a_imprimer(db_test, valeur):
    _locataire(db_test, 'L-A', identifiant=valeur)
    assert _mensuelle('L-A')[CLE_ID] == ''
    assert _trimestrielle('L-A')['document'][CLE_ID] == ''

def test_libelle_de_la_fiche_locataire_remplace_le_libelle_actuel(db_test):
    _locataire(db_test, 'L-A', libelle='Provisions fictives, eau et ordures')
    assert _mensuelle('L-A')[CLE_LIB] == 'Provisions fictives, eau et ordures'
    assert _trimestrielle('L-A')['document'][CLE_LIB] == 'Provisions fictives, eau et ordures'

@pytest.mark.parametrize('libelle', [None, '', '  '])
def test_libelle_vide_garde_le_libelle_actuel(db_test, libelle):
    _locataire(db_test, 'L-A', libelle=libelle)
    assert _mensuelle('L-A')[CLE_LIB] == 'Provision pour charges'
    assert _trimestrielle('L-A')['document'][CLE_LIB] == 'Provision pour charges'

@pytest.mark.parametrize('mode, attendu', [
    ('forfait_contractuel', 'Charges forfaitaires contractuelles'),
    ('triple_net', 'Charges locatives (bail triple net)'),
    ('refacturation_integrale', 'Charges refacturées au réel'),
    ('provision_charges_reelles', 'Provision pour charges réelles'),
])
def test_libelle_actuel_suit_le_mode_des_charges(db_test, mode, attendu):
    _locataire(db_test, 'L-A', mode=mode)
    assert _mensuelle('L-A')[CLE_LIB] == attendu

def test_jamais_le_bien_ni_la_fiche_d_un_autre_locataire(db_test):
    _locataire(db_test, 'L-A', identifiant='ID-FICTIF-0001', libelle='Libellé de A')
    _locataire(db_test, 'L-B', identifiant='ID-FICTIF-0002', libelle='Libellé de B')
    _locataire(db_test, 'L-C')
    for id_loc, ident, lib in (('L-A', 'ID-FICTIF-0001', 'Libellé de A'), ('L-B', 'ID-FICTIF-0002', 'Libellé de B'),
                               ('L-C', '', 'Provision pour charges')):
        assert (_mensuelle(id_loc)[CLE_ID], _mensuelle(id_loc)[CLE_LIB]) == (ident, lib)
        doc = _trimestrielle(id_loc)['document']
        assert (doc[CLE_ID], doc[CLE_LIB]) == (ident, lib)

def test_recu_porte_les_memes_cles_que_la_quittance(db_test):
    _locataire(db_test, 'L-A', identifiant='ID-FICTIF-0001', libelle='Libellé de A')
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE flux_financiers SET total_encaisse_reel=10000 WHERE id_transaction='flx_L-A_2025-03'")
    conn.commit()
    conn.close()
    quittance = _mensuelle('L-A', '2025-02')
    recu = _mensuelle('L-A', '2025-03')
    assert recu['code'] != quittance['code'] != 'aucun'
    assert (recu[CLE_ID], recu[CLE_LIB]) == (quittance[CLE_ID], quittance[CLE_LIB]) == ('ID-FICTIF-0001', 'Libellé de A')
