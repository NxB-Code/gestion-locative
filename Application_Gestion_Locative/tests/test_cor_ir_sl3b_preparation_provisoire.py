"""Documentation retirée de la version publique."""
import sqlite3

from db.fiscal import get_synthese_2044
from db.fiscal.refs_2072 import get_synthese_2072
from db.fiscal_preparation import get_preparation_fiscale

SOC = 'SCI-SL3B-PREP'
ANNEE = 2026

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, params)
        conn.commit()
    finally:
        conn.close()

def _semer(db, occupant):
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, siren, archive, regime_fiscal_2026, "
             "representant_legal, adresse_siege) VALUES (?, 'SCI fictive', 'IR', 'SCI', '000000000', 0, '2072-IR', 'Gérant', '1 rue')",
         (SOC,))
    _sql(db, "INSERT INTO associes (id_associe, id_societe, nom_complet, nb_parts, pourcentage, date_entree, date_sortie, statut) "
             "VALUES ('A-PREP', ?, 'Associé', 100, 100, '2000-01-01', '', 'Actif')", (SOC,))
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, usage_bien, type_lot, "
             "archive) VALUES ('M1', ?, '1 rue fictive', 73100, 0, 40.0, 'habitation_nu', 'Maison', 0)", (SOC,))
    _sql(db, "INSERT INTO biens_prets_gratuits (id_bien, date_debut, date_fin, occupant, notes, date_saisie, archive, "
             "dates_a_confirmer) VALUES ('M1', '2020-01-01', '', ?, '', '2026-01-01T00:00:00', 0, 0)", (occupant,))

def _codes(dossier):
    return [d['code'] for d in dossier['details_manques']]

def test_un_point_de_la_2072_seule_remonte_au_dossier(db_test):
    _semer(db_test, occupant='')
    codes_2044 = {p['code'] for p in get_synthese_2044(SOC, ANNEE).get('alertes_provisoires') or []}
    codes_2072 = {p['code'] for p in get_synthese_2072(SOC, ANNEE).get('alertes_provisoires') or []}
    assert 'occupant_non_saisi' in codes_2072 and 'occupant_non_saisi' not in codes_2044
    dossier = get_preparation_fiscale(SOC, ANNEE)
    assert 'occupant_non_saisi' in _codes(dossier)
    assert dossier['statut'] != 'pret'

def test_sans_ce_point_le_dossier_ne_le_porte_pas(db_test):
    _semer(db_test, occupant='Occupant tiers fictif')
    assert 'occupant_non_saisi' not in _codes(get_preparation_fiscale(SOC, ANNEE))
