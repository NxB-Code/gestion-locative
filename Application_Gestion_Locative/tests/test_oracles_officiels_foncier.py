"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest

from db.fiscal import generer_export_fiscal, get_synthese_2072, get_synthese_fiscale_v2
from db.fiscal.moteur_ir import calculer_ir
from db.fiscal.refs_2072 import calculer_proposition_reintegration_copro

SOC = 'SOC-OR-FL'
ANNEE = 2024
INTERETS = "Intérêts d'emprunt"
TAXE = 'Taxe foncière'

class _DateSansHorloge(date):
    """Documentation retirée de la version publique."""

    @classmethod
    def today(cls):
        raise AssertionError("lecture de l'horloge : passer l'annee en parametre")

@pytest.fixture(autouse=True)
def _horloge_interdite(monkeypatch):
    import db.fiscal.amortissements as amortissements
    import db.fiscal.associes as associes
    monkeypatch.setattr(amortissements, 'date', _DateSansHorloge)
    monkeypatch.setattr(associes, 'date', _DateSansHorloge)

def test_temoin_l_horloge_est_bien_interdite():
    """Documentation retirée de la version publique."""
    import db.fiscal.amortissements as amortissements
    import db.fiscal.associes as associes
    with pytest.raises(AssertionError, match="horloge"):
        amortissements.date.today()
    with pytest.raises(AssertionError, match="horloge"):
        associes.date.today()

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, params)
        conn.commit()
    finally:
        conn.close()

def _societe(db, regime='IR', associe=True):
    """Documentation retirée de la version publique."""
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal) VALUES (?, 'SCI fictive', ?)",
         (SOC, regime))
    if associe:
        _sql(db, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut) "
                 "VALUES ('ASSO-OR-FL', ?, 'Associe fictif', 100.0, 'Actif')", (SOC,))

def _bien(db, id_bien, avec_locataire=True):
    """Documentation retirée de la version publique."""
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
             "VALUES (?, ?, ?, 40.0, 0)", (id_bien, SOC, 'Adresse ' + id_bien))
    if avec_locataire:
        _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                 "statut_locataire, loyer_hc_bail) VALUES (?, ?, ?, '2020-01-01', 'Actif', 0)",
             ('LOC-' + id_bien, 'Locataire ' + id_bien, id_bien))

def _loyer(db, id_bien, annee, mois, montant, charges=0):
    """Documentation retirée de la version publique."""
    id_flux = f"FLX-{id_bien}-{annee}-{mois:02d}"
    total = montant + charges
    _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
             "charges_appelees, total_appele, total_encaisse_reel, date_encaissement, statut_paiement, "
             "type_document, archive) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Soldé', 'Quittance', 0)",
         (id_flux, f"{annee}-{mois:02d}", 'LOC-' + id_bien, montant, charges, total, total,
          f"{annee}-{mois:02d}-05"))
    _sql(db, "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye) VALUES (?, ?, ?)",
         (id_flux, f"{annee}-{mois:02d}-05", total))

def _depense(db, id_depense, categorie, montant, annee, id_bien, part_teom=None, recuperable=0):
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
             "recuperable, archive, part_teom) VALUES (?, ?, ?, 'Libelle', ?, ?, ?, ?, 0, ?)",
         (id_depense, f"{annee}-03-01", categorie, montant, SOC, id_bien, recuperable, part_teom))

def _annee_bien(db, annee, id_bien, loyer=0, taxe=0, interets=0, charges=0):
    """Documentation retirée de la version publique."""
    if loyer:
        _loyer(db, id_bien, annee, 1, loyer, charges)
    if taxe:
        _depense(db, f"DEP-TF-{id_bien}-{annee}", TAXE, taxe, annee, id_bien, part_teom=0)
    if interets:
        _depense(db, f"DEP-INT-{id_bien}-{annee}", INTERETS, interets, annee, id_bien)

def _cases(annee):
    """Documentation retirée de la version publique."""
    return {k: v['valeur'] for k, v in generer_export_fiscal(annee, SOC)['cases'].items()}

def _extraire(cases, attendu):
    """Documentation retirée de la version publique."""
    manquantes = [k for k in attendu if k not in cases]
    assert not manquantes, f"cases absentes de l'export : {manquantes}"
    return {k: cases[k] for k in attendu}

def test_f01_deficit_interets_couverts_par_les_recettes(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, 'B1')
    _annee_bien(db_test, ANNEE, 'B1', loyer=150000, taxe=288000, interets=210000, charges=30000)
    attendu = {
        '215': 150000,
        '222': 2000,
        '240': 290000,
        '250': 210000,
        '261': -350000,
        '4BC': 290000,
        '4BB': 60000,
    }
    assert _extraire(_cases(ANNEE), attendu) == attendu

def test_f02_deficit_au_dela_du_plafond_de_10_700(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, 'B1')
    _annee_bien(db_test, ANNEE, 'B1', loyer=1500000, taxe=1998000, interets=1800000)
    attendu = {
        '215': 1500000,
        '222': 2000,
        '240': 2000000,
        '250': 1800000,
        '261': -2300000,
        '4BC': 1070000,
        '4BB': 930000 + 300000,
    }
    assert _extraire(_cases(ANNEE), attendu) == attendu

def test_f03_deficit_compense_entre_deux_immeubles(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, 'B1')
    _bien(db_test, 'B2')
    _annee_bien(db_test, ANNEE, 'B1', loyer=200000, taxe=1010000, interets=400000, charges=15000)
    _annee_bien(db_test, ANNEE, 'B2', loyer=700000, taxe=110000, charges=40000)
    attendu = {
        '215': 900000,
        '222': 4000,
        '240': 1124000,
        '250': 400000,
        '261': -624000,
        '4BC': 624000,
        '4BB': 0,
    }
    assert _extraire(_cases(ANNEE), attendu) == attendu

def test_f04_interets_superieurs_aux_recettes_et_plafond(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, 'B1')
    _bien(db_test, 'B2')
    _annee_bien(db_test, ANNEE, 'B1', loyer=1500000, taxe=1498000, interets=3000000)
    _annee_bien(db_test, ANNEE, 'B2', loyer=1000000, taxe=498000)
    attendu = {
        '215': 2500000,
        '222': 4000,
        '240': 2000000,
        '250': 3000000,
        '261': -2500000,
        '4BC': 1070000,
        '4BB': 1430000,
    }
    assert _extraire(_cases(ANNEE), attendu) == attendu

def test_f05_immeuble_sans_recette_reste_dans_le_calcul_sans_forfait(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, 'A')
    _bien(db_test, 'B', avec_locataire=False)
    _annee_bien(db_test, ANNEE, 'A', loyer=1500000, taxe=498000)
    _annee_bien(db_test, ANNEE, 'B', taxe=2500000, interets=130000)
    attendu = {
        '215': 1500000,
        '222': 2000,
        '240': 3000000,
        '250': 130000,
        '261': -1630000,
        '4BC': 1070000,
        '4BB': 560000,
    }
    assert _extraire(_cases(ANNEE), attendu) == attendu

def test_f06_exemple_2_plafond_et_part_interets_non_couverte(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, 'A')
    _bien(db_test, 'B', avec_locataire=False)
    _annee_bien(db_test, ANNEE, 'A', loyer=2000000, taxe=398000, interets=1200000)
    _annee_bien(db_test, ANNEE, 'B', interets=1100000)
    attendu = {
        '215': 2000000,
        '222': 2000,
        '240': 400000,
        '250': 2300000,
        '261': -700000,
        '4BC': 400000,
        '4BB': 300000,
    }
    assert _extraire(_cases(ANNEE), attendu) == attendu

def test_f06_exemple_1_deficit_integralement_imputable(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, 'A')
    _bien(db_test, 'B', avec_locataire=False)
    _annee_bien(db_test, ANNEE, 'A', loyer=2000000, taxe=498000, interets=1200000)
    _annee_bien(db_test, ANNEE, 'B', interets=600000)
    attendu = {
        '215': 2000000,
        '222': 2000,
        '240': 500000,
        '250': 1800000,
        '261': -300000,
        '4BC': 300000,
        '4BB': 0,
    }
    assert _extraire(_cases(ANNEE), attendu) == attendu

def test_f07_deficit_tres_superieur_au_plafond_annee_n(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, 'A')
    _bien(db_test, 'B')
    _annee_bien(db_test, ANNEE, 'A', loyer=2000000, taxe=16068000)
    _annee_bien(db_test, ANNEE, 'B', loyer=2000000, taxe=998000)
    attendu = {
        '215': 4000000,
        '222': 4000,
        '240': 17070000,
        '250': 0,
        '261': -13070000,
        '4BC': 1070000,
        '4BB': 12000000,
    }
    assert _extraire(_cases(ANNEE), attendu) == attendu

_CAS_JUMEAUX = [
    ('F-01', [('B1', True, 150000, 288000, 210000, 30000)],
     290000, 60000),
    ('F-02', [('B1', True, 1500000, 1998000, 1800000, 0)],
     1070000, 930000 + 300000),
    ('F-03', [('B1', True, 200000, 1010000, 400000, 15000), ('B2', True, 700000, 110000, 0, 40000)],
     624000, 0),
    ('F-04', [('B1', True, 1500000, 1498000, 3000000, 0), ('B2', True, 1000000, 498000, 0, 0)],
     1070000, 1430000),
    ('F-05', [('A', True, 1500000, 498000, 0, 0), ('B', False, 0, 2500000, 130000, 0)],
     1070000, 560000),
    ('F-06-ex2', [('A', True, 2000000, 398000, 1200000, 0), ('B', False, 0, 0, 1100000, 0)],
     400000, 300000),
    ('F-06-ex1', [('A', True, 2000000, 498000, 1200000, 0), ('B', False, 0, 0, 600000, 0)],
     300000, 0),
    ('F-07', [('A', True, 2000000, 16068000, 0, 0), ('B', True, 2000000, 998000, 0, 0)],
     1070000, 12000000),
]
_IDS_JUMEAUX = [c[0] for c in _CAS_JUMEAUX]

def _semer_cas(db, biens, regime='IR'):
    _societe(db, regime=regime)
    for id_bien, avec_locataire, loyer, taxe, interets, charges in biens:
        _bien(db, id_bien, avec_locataire)
        _annee_bien(db, ANNEE, id_bien, loyer=loyer, taxe=taxe, interets=interets, charges=charges)

@pytest.mark.parametrize("ident, biens, e4bc, e4bb", _CAS_JUMEAUX, ids=_IDS_JUMEAUX)
def test_jumeau_attestation_2072_par_personne(db_test, ident, biens, e4bc, e4bb):
    """Documentation retirée de la version publique."""
    _semer_cas(db_test, biens)
    personne = get_synthese_2072(SOC, ANNEE)['repartition']['personnes'][0]
    assert (personne['deficit_hors_interets'], personne['deficit_interets']) == (e4bc, e4bb)

@pytest.mark.parametrize("ident, biens, e4bc, e4bb", _CAS_JUMEAUX, ids=_IDS_JUMEAUX)
def test_jumeau_ligne_par_associe(db_test, ident, biens, e4bc, e4bb):
    """Documentation retirée de la version publique."""
    _semer_cas(db_test, biens)
    ligne = get_synthese_2072(SOC, ANNEE)['repartition']['associes'][0]
    assert (ligne['deficit_hors_interets'], ligne['deficit_interets']) == (e4bc, e4bb)

@pytest.mark.parametrize("ident, biens, e4bc, e4bb", _CAS_JUMEAUX, ids=_IDS_JUMEAUX)
def test_jumeau_export_regime_vide(db_test, ident, biens, e4bc, e4bb):
    """Documentation retirée de la version publique."""
    _semer_cas(db_test, biens, regime='')
    export = generer_export_fiscal(ANNEE, SOC)
    assert export['regime'] == 'Non renseigné'
    cases = {k: v['valeur'] for k, v in export['cases'].items()}
    assert (cases['4BC'], cases['4BB']) == (e4bc, e4bb)

_F08_ANNEES = [

    (2020, (2000000, 16068000), (2000000, 998000)),
    (2021, (2100000, 498000), (2100000, 998000)),
    (2022, (2200000, 498000), (2200000, 998000)),
    (2023, (1000000, 198000), (2300000, 998000)),
    (2024, None, (2300000, 498000)),
]

def _semer_f08(db):
    _societe(db)
    _bien(db, 'A')
    _bien(db, 'B')
    for annee, a, b in _F08_ANNEES:
        if a:
            _annee_bien(db, annee, 'A', loyer=a[0], taxe=a[1])
        _annee_bien(db, annee, 'B', loyer=b[0], taxe=b[1])

@pytest.mark.parametrize("annee, attendu", [
    (2021, {'215': 4200000, '222': 4000, '240': 1500000, '261': 2700000, '4BA': 2700000}),
    (2022, {'215': 4400000, '222': 4000, '240': 1500000, '261': 2900000, '4BA': 2900000}),
    (2023, {'215': 3300000, '222': 4000, '240': 1200000, '261': 2100000, '4BA': 2100000}),
    (2024, {'215': 2300000, '222': 2000, '240': 500000, '261': 1800000, '4BA': 1800000}),
], ids=['N+1', 'N+2', 'N+3', 'N+4'])
def test_f08_benefice_foncier_quatre_annees(db_test, annee, attendu):
    """Documentation retirée de la version publique."""
    _semer_f08(db_test)
    cases = _cases(annee)
    assert _extraire(cases, attendu) == attendu
    assert '4BB' not in cases and '4BC' not in cases
    assert calculer_ir(SOC, annee)['lignes']['261'] == attendu['261']

def test_f08_annee_n_deficit_de_130_700(db_test):
    """Documentation retirée de la version publique."""
    _semer_f08(db_test)
    attendu = {'215': 4000000, '222': 4000, '240': 17070000, '261': -13070000,
               '4BC': 1070000,
               '4BB': 12000000}
    assert _extraire(_cases(2020), attendu) == attendu

@pytest.mark.parametrize("loyers, charges, e4be, imposable", [
    (500000, 60000, 500000, 350000),
    (700000, 90000, 700000, 490000),
], ids=['5000', '7000'])
def test_f11_micro_foncier_abattement_de_30_pour_cent(db_test, loyers, charges, e4be, imposable):
    """Documentation retirée de la version publique."""
    _societe(db_test, regime='Micro-foncier', associe=False)
    _bien(db_test, 'B1')
    _loyer(db_test, 'B1', ANNEE, 1, loyers, charges)
    s = get_synthese_fiscale_v2(ANNEE, SOC)['societes'][0]
    assert s['lignes_formulaire']['4BE'] == e4be
    assert s['totaux']['revenu_imposable'] == imposable

def _alertes_seuil(db):
    alertes = get_synthese_fiscale_v2(ANNEE, SOC)['societes'][0]['alertes']
    return [a for a in alertes if 'Seuil micro-foncier dépassé' in a]

def test_f12_seuil_micro_foncier_inclusif_a_15_000(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test, regime='Micro-foncier', associe=False)
    _bien(db_test, 'B1')
    _loyer(db_test, 'B1', ANNEE, 1, 1500000, 100000)
    assert _alertes_seuil(db_test) == []
    _loyer(db_test, 'B1', ANNEE, 2, 1)
    assert len(_alertes_seuil(db_test)) == 1

def test_f12_seuil_micro_foncier_sans_prorata(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test, regime='Micro-foncier', associe=False)
    _bien(db_test, 'B1')
    for mois in range(1, 7):
        _loyer(db_test, 'B1', ANNEE, mois, 250000, 20000)
    assert _alertes_seuil(db_test) == []

def test_f13_forfait_de_20_euros_pour_un_local(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, 'B1')
    _annee_bien(db_test, ANNEE, 'B1', loyer=100000)
    assert calculer_ir(SOC, ANNEE)['lignes']['222'] == 2000
    assert _cases(ANNEE)['222'] == 2000

def _semer_copro(db, nature_des_200=None):
    """Documentation retirée de la version publique."""
    _societe(db)
    _bien(db, 'B1')
    _depense(db, 'DEP-COPRO', 'Charges de copropriété', 120000, 2024, 'B1')
    _sql(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, "
             "charges_reelles, ecart, statut, date_reg, archive) "
             "VALUES ('REG-OR', 2024, 'LOC-B1', 100000, 100000, 0, 'Régularisé', '', 0)")
    lignes = [('Honoraires syndic', 1, 0, 80000, 'deductible'),
              ('ordures_menageres', 0, 1, 18000, 'deductible')]
    if nature_des_200 is not None:
        lignes.append(('Depenses non deductibles', 1, 0, 20000, nature_des_200))
    for ordre, (poste, libre, recuperable, qp, nature) in enumerate(lignes):
        _sql(db, "INSERT INTO regularisation_lignes (id_reg, ordre, poste, poste_libre, poste_parent, "
                 "recuperable, montant_total_syndic, quote_part_locataire, notes, nature_fiscale) "
                 "VALUES ('REG-OR', ?, ?, ?, '', ?, ?, ?, '', ?)",
             (ordre, poste, libre, recuperable, qp, qp, nature))

def test_f14_reintegration_copropriete_ligne_230(db_test):
    """Documentation retirée de la version publique."""
    _semer_copro(db_test, nature_des_200=None)
    res = calculer_proposition_reintegration_copro(SOC, 2025)
    assert res['p229'] == 120000
    assert res['rnr'] == 80000
    assert res['proposition'] == 40000

    assert (res['composante_non_deductibles'], res['composante_recuperables'], res['composante_solde']) == (
        0, 18000, 22000)

def test_f14b_non_deductibles_saisis_comme_poste_non_recuperable(db_test):
    """Documentation retirée de la version publique."""
    _semer_copro(db_test, nature_des_200='non_deductible')
    res = calculer_proposition_reintegration_copro(SOC, 2025)
    assert res['proposition'] == 40000
    assert res['p229'] == 120000 and res['rnr'] == 80000
    assert res['composante_non_deductibles'] == 20000
    assert res['composante_recuperables'] == 18000
    assert res['composante_solde'] == 2000
    assert res['composition_affichable'] is True and res['composition_motif'] is None

def test_f14c_temoin_les_memes_200_euros_declares_deductibles_reduisent_la_reintegration(db_test):
    """Documentation retirée de la version publique."""
    _semer_copro(db_test, nature_des_200='deductible')
    res = calculer_proposition_reintegration_copro(SOC, 2025)
    assert res['rnr'] == 100000
    assert res['proposition'] == 20000
    assert (res['composante_non_deductibles'], res['composante_recuperables'], res['composante_solde']) == (
        0, 18000, 2000)
