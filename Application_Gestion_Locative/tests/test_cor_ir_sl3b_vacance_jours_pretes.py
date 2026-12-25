"""Documentation retirée de la version publique."""
import sqlite3

from db.constats_charges import (
    _collecter, _situation_biens, biens_sans_occupation, carte_constats, enregistrer_constat, points_constats,
)
from db.fiscal.refs_2072 import get_synthese_2072

SOC = 'SCI-SL3B-C3'
ANNEE = 2026

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, params)
        conn.commit()
    finally:
        conn.close()

def _semer(db, locataire=True, pret=('2026-07-01', '2026-12-31')):
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, siren, archive, regime_fiscal_2026) "
             "VALUES (?, 'SCI fictive', 'IR', 'SCI', '000000000', 0, '2072-IR')", (SOC,))
    _sql(db, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut, numero_fiscal) "
             "VALUES ('A-1', ?, 'Associé A', 100.0, 'Actif', '1111111111111')", (SOC,))
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, usage_bien, "
             "type_lot, statut_bien, archive) VALUES ('MAISON', ?, '1 rue de la Maison', 80000, 0, 90.0, 'habitation_nu', "
             "'Maison', 'Vacant', 0)", (SOC,))
    if locataire:
        _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, date_expiration_bail, "
                 "statut_locataire, loyer_hc_bail, archive) VALUES ('LOC-1', 'Locataire fictif', 'MAISON', '2024-01-01', "
                 "'2026-06-30', 'Sorti', 80000, 0)")
    if pret:
        _sql(db, "INSERT INTO biens_prets_gratuits (id_bien, date_debut, date_fin, occupant, archive) "
                 "VALUES ('MAISON', ?, ?, 'Occupant fictif non associé', 0)", pret)
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, archive) "
             "VALUES ('D-REC', '2026-03-15', 'Charges de copropriété', 'Charges récupérables fictives', 120000, ?, 'MAISON', 1, 0)",
         (SOC,))

def _ligne_vacance():
    return next(l for l in carte_constats(SOC, ANNEE)['lignes'] if l['motif'] == 'vacance' and l['id_bien'] == 'MAISON')

def _situation():
    return next(s for s in _situation_biens(_collecter(SOC, ANNEE)) if s['id_bien'] == 'MAISON')

def test_script_c3_aucun_jour_vacant(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    s = _situation()
    assert (s['jours_vacants'], s['jours_annee'], s['base']) == (0, 365, 120000)
    assert not [l for l in carte_constats(SOC, ANNEE)['lignes'] if l['motif'] == 'vacance']
    assert 'constat_vacance_a_valider' not in {p['code'] for p in points_constats(SOC, ANNEE)}

def test_script_c3_la_2e_reste_a_zero(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    assert get_synthese_2072(SOC, ANNEE)['lignes']['2e']['montant'] == 0
    enregistrer_constat(SOC, ANNEE, 'vacance', 0, id_bien='MAISON')
    assert get_synthese_2072(SOC, ANNEE)['lignes']['2e']['montant'] == 0

def test_vacance_reste_pour_les_jours_hors_pret(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, pret=('2026-10-01', '2026-12-31'))
    s = _situation()
    assert (s['jours_vacants'], s['jours_annee']) == (92, 365)
    ligne = _ligne_vacance()
    assert ligne['proposition'] == 30247

def test_pret_partiel_sans_locataire(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, locataire=False)
    s = _situation()
    assert s['sans_occupant'] is True and s['jours_vacants'] is None
    assert _ligne_vacance()['proposition'] is None
    assert 'bail_non_saisi' in {p['code'] for p in points_constats(SOC, ANNEE)}

def test_pret_d_une_autre_annee_ne_change_rien(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, pret=('2024-01-01', '2025-12-31'))
    s = _situation()
    assert (s['jours_vacants'], s['jours_annee']) == (184, 365)
    ligne = _ligne_vacance()
    assert ligne['proposition'] == 60493

def test_lecteur_d_occupation_seule_inchange(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, locataire=False)
    assert biens_sans_occupation(SOC, ANNEE, ['MAISON']) == ['MAISON']
