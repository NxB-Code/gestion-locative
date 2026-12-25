"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest

from db.fiscal import calculer_stock_39c, get_synthese_fiscale_v2
from db.fiscal.amortissements import calculer_amortissements

SOC = 'SOC-OR-L'
ANNEE = 2024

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

def _societe_bien(db, type_activite=''):
    """Documentation retirée de la version publique."""
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, date_cloture_exercice) "
             "VALUES (?, 'LMNP fictif', 'LMNP', '31/12')", (SOC,))
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, taxe_fonciere, "
             "assurance_annuelle, interet_emprunt, frais_gestion_pct, type_activite_lmnp, archive) "
             "VALUES ('B1', ?, 'Adresse B1', 30.0, 0, 0, 0, 0, ?, 0)", (SOC, type_activite))
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
             "statut_locataire, loyer_hc_bail) VALUES ('LOC-B1', 'Locataire B1', 'B1', '2015-01-01', 'Actif', 0)")

def _flux(db, annee, mois, loyer, encaisse, statut='Soldé'):
    """Documentation retirée de la version publique."""
    id_flux = f"FLX-B1-{annee}-{mois:02d}"
    _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
             "charges_appelees, total_appele, total_encaisse_reel, date_encaissement, statut_paiement, "
             "type_document, archive) VALUES (?, ?, 'LOC-B1', ?, 0, ?, ?, ?, ?, 'Quittance', 0)",
         (id_flux, f"{annee}-{mois:02d}", loyer, loyer, encaisse,
          f"{annee}-{mois:02d}-05" if encaisse else '', statut))
    if encaisse:
        _sql(db, "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye) "
                 "VALUES (?, ?, ?)", (id_flux, f"{annee}-{mois:02d}-05", encaisse))

def _assurance(db, annee, montant):
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
             "recuperable, archive) VALUES (?, ?, 'Assurance', 'Assurance', ?, ?, 'B1', 0, 0)",
         (f"DEP-ASS-{annee}", f"{annee}-03-01", montant, SOC))

def _amortissement(db, id_amort, valeur, duree, date_debut):
    _sql(db, "INSERT INTO amortissements (id_amort, id_bien, type_amort, libelle, valeur_origine, duree_annees, "
             "date_debut, cumul_amorti, statut) VALUES (?, 'B1', 'Bâti', 'Plan', ?, ?, ?, 0, 'En cours')",
         (id_amort, valeur, duree, date_debut))

def _synthese(annee):
    return get_synthese_fiscale_v2(annee, SOC)['societes'][0]

def _comparaison_micro_bic(annee):
    """Documentation retirée de la version publique."""
    alertes = _synthese(annee)['alertes']
    phrases = [a for a in alertes if a.startswith('Comparaison indicative micro-BIC')]
    assert len(phrases) == 1, (f"phrase micro-BIC attendue une fois, obtenu {len(phrases)} ; "
                               f"alertes micro-BIC presentes : {[a for a in alertes if 'Micro-BIC' in a]}")
    return phrases[0]

@pytest.mark.parametrize("annee, activite, attendu", [
    pytest.param(2025, 'tourisme_classe', "seuil 77700€, abattement 50% (tourisme classé)",
                 id='2025-classe'),
    pytest.param(2025, 'tourisme_non_classe', "seuil 15000€, abattement 30% (tourisme non classé)",
                 id='2025-non-classe'),
    pytest.param(2026, 'tourisme_classe', "seuil 83600€, abattement 50% (tourisme classé)",
                 id='2026-classe'),
    pytest.param(2026, 'tourisme_non_classe', "seuil 15000€, abattement 30% (tourisme non classé)",
                 id='2026-non-classe'),
    pytest.param(2027, 'tourisme_classe', "seuil 83600€, abattement 50% (tourisme classé)", marks=pytest.mark.xfail(
        strict=True,
        reason="OR-L-01 : attendu officiel 2027 = seuil 83 600 EUR et abattement 50 % (BOI-BAREME-000044 par. 20, "
               "periode 2026-2028) ; obtenu : alerte 'Micro-BIC : millesime non reference (2027)', aucun seuil ; "
               "cause suspectee : micro_bic_par_annee ne code que 2025 et 2026 "
               "(db/fiscal/regimes_fiscaux.py:36-43, alerte par_regime.py:775-776). Ecart MINEUR : "
               "repere manquant, pas un faux chiffre."), id='2027-classe-xfail'),
])
def test_l01_seuils_micro_bic_par_millesime(db_test, annee, activite, attendu):
    """Documentation retirée de la version publique."""
    _societe_bien(db_test, type_activite=activite)
    _flux(db_test, annee, 1, 100000, 100000)
    assert attendu in _comparaison_micro_bic(annee)

@pytest.mark.parametrize("loyer, activite, abattement", [
    (30000, 'tourisme_classe', "abattement 50%"),
    (30500, 'tourisme_classe', "abattement 50%"),
    (30000, 'tourisme_non_classe', "abattement 30%"),
    (30500, 'tourisme_non_classe', "abattement 30%"),
], ids=['300-classe', '305-classe', '300-non-classe', '305-non-classe'])
def test_l02_micro_bic_resultat_nul_sous_305_euros(db_test, loyer, activite, abattement):
    """Documentation retirée de la version publique."""
    _societe_bien(db_test, type_activite=activite)
    _flux(db_test, 2025, 1, loyer, loyer)
    phrase = _comparaison_micro_bic(2025)
    assert "revenu imposable au micro = 0€ vs" in phrase
    assert abattement in phrase

@pytest.mark.parametrize("loyer, attendu_phrase", [
    (1000000, "revenu imposable au micro = 5000€ vs"),
    (40000, "revenu imposable au micro = 95€ vs"),
], ids=['10000-abattement-pur', '400-minimum-actif'])
def test_l02_temoin_non_oracle_le_minimum_agit(db_test, loyer, attendu_phrase):
    """Documentation retirée de la version publique."""
    _societe_bien(db_test, type_activite='tourisme_classe')
    _flux(db_test, 2025, 1, loyer, loyer)
    assert attendu_phrase in _comparaison_micro_bic(2025)

def test_l04_annuite_lineaire_18_000_sur_5_ans(db_test):
    """Documentation retirée de la version publique."""
    _societe_bien(db_test)
    _amortissement(db_test, 'AM-L04', 1800000, 5, f"{ANNEE}-01-01")
    annuites = [calculer_amortissements('B1', ANNEE + k)['total_dotation'] for k in range(5)]
    assert annuites == [360000, 360000, 360000, 360000, 360000]

def test_l04_temoin_non_oracle_le_plan_est_borne(db_test):
    """Documentation retirée de la version publique."""
    _societe_bien(db_test)
    _amortissement(db_test, 'AM-L04', 1800000, 5, f"{ANNEE}-01-01")
    assert calculer_amortissements('B1', ANNEE - 1)['total_dotation'] == 0
    assert calculer_amortissements('B1', ANNEE + 5)['total_dotation'] == 0

def _semer_l05(db, encaisse, statut):
    """Documentation retirée de la version publique."""
    _societe_bien(db)
    _flux(db, ANNEE, 1, 250000, encaisse, statut)
    _assurance(db, ANNEE, 100000)
    _amortissement(db, 'AM-L05', 1525000, 5, f"{ANNEE}-01-01")

def _verifier_l05(db):
    s = _synthese(ANNEE)
    attendu = {
        'recettes_bic': 250000,
        'amortissements_bic': 305000,
        'resultat_avant_amort': 150000,
        'amort_deductible': 150000,
        'differe_39c_annee': 155000,
        'amort_differe': 155000,
        'resultat_bic': 0,
    }
    lu = {k: s['lignes_formulaire'][k] for k in attendu}
    assert lu == attendu

    assert calculer_stock_39c(SOC, ANNEE + 1)['stock_anterieur'] == 155000

def test_l05_amortissement_limite_aux_loyers_moins_charges(db_test):
    """Documentation retirée de la version publique."""
    _semer_l05(db_test, encaisse=250000, statut='Soldé')
    _verifier_l05(db_test)

def test_l05b_loyer_appele_mais_non_encaisse_donne_le_meme_resultat(db_test):
    """Documentation retirée de la version publique."""
    _semer_l05(db_test, encaisse=0, statut='Impayé')
    _verifier_l05(db_test)

_L06 = [

    (2019, 14529400, 9529400),
    (2020, 10443000, 5443000),
    (2021, 7505900, 2505900),
    (2022, 6394000, 1394000),
    (2023, 6393900, 1393900),
    (2024, 6393900, 1393900),
]

@pytest.mark.parametrize("annee, dotation, differe", _L06,
                         ids=['N+2', 'N+3', 'N+4', 'N+5', 'N+6', 'N+7'])
def test_l06_limite_39c_six_exercices(db_test, annee, dotation, differe):
    """Documentation retirée de la version publique."""
    _societe_bien(db_test)
    for a, dot, _ in _L06:
        _flux(db_test, a, 1, 6000000, 6000000)
        _assurance(db_test, a, 1000000)
        _amortissement(db_test, f"AM-L06-{a}", dot, 1, f"{a}-01-01")
    lf = _synthese(annee)['lignes_formulaire']
    assert lf['amortissements_bic'] == dotation
    assert lf['amort_deductible'] == 5000000
    assert lf['differe_39c_annee'] == differe
    assert lf['resultat_bic'] == 0
