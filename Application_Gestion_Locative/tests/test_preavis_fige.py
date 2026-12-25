"""Documentation retirée de la version publique."""
import pytest

from db.fin_loyer import dernier_jour_du
from tests.test_chasse2_sortie import LOC, _executer, _lire, _locataire, _solde
from tests.test_preavis_sortie import _sortir

PARTI = '2027-07-20'

def _parti(app_test, db_test, *, regime='Vide', zone_tendue=0, conge='2027-06-10'):
    _locataire(db_test, entree='2024-01-01', conge=conge, zone_tendue=zone_tendue)
    _executer(db_test, "UPDATE biens SET regime_location = ?", (regime,))
    for mois in ('2027-07', '2027-08', '2027-09'):
        _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,"
                           " charges_appelees, total_appele) VALUES (?, ?, ?, 90000, 12000, 102000)", (mois, mois, LOC))
    _sortir(app_test, PARTI)

def _etat():
    """Documentation retirée de la version publique."""
    from db.loyers import calcul_charges_appelees, dernier_jour_du_sorti, sommes_dues_suivies
    relance = sommes_dues_suivies(LOC, dernier_mois_echu='2027-12')
    return (dernier_jour_du(LOC)['date'], _solde(PARTI)['bilan_flux']['total_du'], relance['total_avant_depot'] if relance else 0,
            calcul_charges_appelees(LOC, 2027), dernier_jour_du_sorti(LOC).isoformat(), relance['total_du'] if relance else 0)

def _suivant(db_test, entree='2027-08-16', loyer=True):
    _executer(db_test, "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2, archive)"
                       " VALUES ('bien_2', 'soc_s', '2 rue du Test', 'Appartement', 'Vide', 40.0, 0)")
    _executer(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail,"
                       " date_expiration_bail, statut_locataire, archive) VALUES ('suivant', 'bien_s', 'Fictif Suivant', ?,"
                       " '2033-12-31', 'Actif', 0)", (entree,))
    if loyer:
        _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,"
                           " charges_appelees, total_appele) VALUES ('s8', '2027-08', 'suivant', 50000, 0, 50000)")

RELOUE = ('2027-08-15', 151354, 151354, 17806, '2027-08-15', 0)
SORTIE_DU_SUIVANT = ("UPDATE locataires SET statut_locataire = 'Sorti' WHERE id_locataire = 'suivant'",
                     "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin)"
                     " VALUES ('bien_s', 'suivant', '2027-08-16', '2028-02-28')")

@pytest.mark.parametrize('gestes', [
    SORTIE_DU_SUIVANT,
    SORTIE_DU_SUIVANT + ("UPDATE locataires SET archive = 1 WHERE id_locataire = 'suivant'",),
    SORTIE_DU_SUIVANT + ("UPDATE locataires SET statut_locataire = 'Actif', date_entree_bail = '2028-06-01'"
                         " WHERE id_locataire = 'suivant'",),
    ("UPDATE locataires SET id_bien_affecte = 'bien_2' WHERE id_locataire = 'suivant'",),
    ("UPDATE locataires SET id_bien_affecte = 'bien_2', date_entree_bail = '2028-06-01' WHERE id_locataire = 'suivant'",),
    ("UPDATE locataires SET archive = 1 WHERE id_locataire = 'suivant'",),
], ids=['parti', 'parti_puis_archive', 'parti_puis_revenu', 'change_de_logement', 'change_de_logement_et_de_date', 'archive'])
def test_une_relocation_constatee_reste_acquise(app_test, db_test, gestes):
    _parti(app_test, db_test)
    _suivant(db_test)
    assert _etat() == RELOUE
    for geste in gestes:
        _executer(db_test, geste)
        assert _etat() == RELOUE, geste

@pytest.mark.parametrize('geste, attendu', [
    ("UPDATE locataires SET id_bien_affecte = 'bien_2' WHERE id_locataire = 'suivant'", '2027-09-10'),
    ("UPDATE locataires SET archive = 1 WHERE id_locataire = 'suivant'", '2027-09-10'),
    ("UPDATE locataires SET date_entree_bail = '2027-08-26' WHERE id_locataire = 'suivant'", '2027-08-25'),
], ids=['mauvais_bien', 'dossier_cree_par_erreur', 'date_corrigee'])
def test_une_saisie_corrigee_du_suivant_n_est_pas_une_relocation(app_test, db_test, geste, attendu):
    """Documentation retirée de la version publique."""
    _parti(app_test, db_test)
    _suivant(db_test, loyer=False)
    assert _etat()[0] == '2027-08-15'
    _executer(db_test, geste)
    assert _etat()[0] == attendu

@pytest.mark.parametrize('regime, zone, geste, du', [
    ('Meublé', 0, "regime_location = 'Vide'", '2027-07-20'), ('Vide', 0, "regime_location = 'Meublé'", '2027-09-10'),
    ('Vide', 0, 'zone_tendue = 1', '2027-09-10'), ('Vide', 1, 'zone_tendue = 0', '2027-07-20'),
    ('Vide', 0, "type_lot = 'Parking'", '2027-09-10'),
], ids=['meuble_vers_vide', 'vide_vers_meuble', 'zone_tendue', 'zone_non_tendue', 'devenu_parking'])
def test_le_logement_change_apres_le_depart_rien_ne_bouge(app_test, db_test, regime, zone, geste, du):
    _parti(app_test, db_test, regime=regime, zone_tendue=zone)
    avant = _etat()
    assert avant[0] == avant[4] == du
    _executer(db_test, f'UPDATE biens SET {geste}')
    assert _etat() == avant
    _executer(db_test, "UPDATE biens SET regime_location = 'Mobilité', type_lot = 'Studio', zone_tendue = 1")
    assert _etat() == avant

def test_la_phrase_et_l_article_restent_ceux_du_depart(app_test, db_test):
    _parti(app_test, db_test)
    avant = dernier_jour_du(LOC)
    _executer(db_test, "UPDATE biens SET regime_location = 'Meublé'")
    assert dernier_jour_du(LOC) == avant and avant['article'] == 'art. 15'

@pytest.mark.parametrize('champ, du', [("date_conge_locataire = '2027-06-20'", '2027-09-20'), ("motif_fin_loyer = 'un_mois'", '2027-07-20'),
                                       ("motif_fin_loyer = 'depart_accepte', date_fin_loyer = '2027-07-31'", '2027-07-31')])
def test_une_correction_de_la_fiche_du_parti_recalcule(app_test, db_test, champ, du):
    _parti(app_test, db_test)
    _executer(db_test, "UPDATE biens SET regime_location = 'Meublé'")
    _executer(db_test, f'UPDATE locataires SET {champ} WHERE id_locataire = ?', (LOC,))
    assert _etat()[0] == _etat()[4] == du

def test_un_parti_revenu_repart_du_logement_d_aujourd_hui(app_test, db_test):
    gardees = "SELECT logement_au_depart, suivants_connus FROM locataires WHERE id_locataire = 'loc_sortie'"
    _parti(app_test, db_test)
    _suivant(db_test)
    _executer(db_test, "UPDATE biens SET regime_location = 'Meublé' WHERE id_bien = 'bien_s'")
    _executer(db_test, "UPDATE locataires SET id_bien_affecte = 'bien_2' WHERE id_locataire = 'suivant'")
    assert _lire(db_test, gardees) == [{'logement_au_depart': 'Vide|Appartement|0', 'suivants_connus': '2027-08-16'}]
    _executer(db_test, "UPDATE locataires SET statut_locataire = 'Actif' WHERE id_locataire = ?", (LOC,))
    assert _lire(db_test, gardees) == [{'logement_au_depart': '', 'suivants_connus': ''}]

def test_le_logement_d_un_locataire_en_place_suit_le_bien(db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, entree='2024-01-01', conge='2027-06-10')
    _executer(db_test, "UPDATE biens SET regime_location = 'Meublé'")
    assert _solde(PARTI)['date_due'] == PARTI
    assert _lire(db_test, "SELECT logement_au_depart FROM locataires") == [{'logement_au_depart': ''}]

@pytest.mark.parametrize('a_zero, jour, provisions', [
    (('2027-08', '2027-09'), '2027-07-31', 12000), (('2027-09',), '2027-08-31', 24000), (('2027-08',), '2027-09-10', 16000), ((), '2027-09-10', 28000),
    (('2027-07', '2027-08', '2027-09'), '2027-07-20', 0),
], ids=['aout_et_septembre', 'septembre', 'aout_seul', 'temoin', 'depart_compris'])
def test_les_derniers_mois_ecartes_ne_portent_pas_de_charges(app_test, db_test, a_zero, jour, provisions):
    """Documentation retirée de la version publique."""
    _parti(app_test, db_test)
    for mois in a_zero:
        _executer(db_test, "UPDATE flux_financiers SET loyer_hc_appele = 0, charges_appelees = 0, total_appele = 0"
                           " WHERE id_transaction = ?", (mois,))
    assert (_etat()[4], _etat()[3]) == (jour, provisions)

def test_toute_fiche_lue_avec_le_motif_porte_aussi_ce_qui_est_garde():
    """Documentation retirée de la version publique."""
    import re
    from pathlib import Path
    racine, lues = Path(__file__).resolve().parents[1], 0
    for dossier in ('db', 'routes', 'services'):
        for fichier in (racine / dossier).rglob('*.py'):
            for requete in re.findall(r'"""(.*?)"""', fichier.read_text(encoding='utf-8'), re.S):
                if 'SELECT' in requete and 'date_fin_loyer' in requete:
                    lues += 1
                    assert all(c in requete for c in ('logement_au_depart', 'suivants_connus', 'fin_bail_a_la_sortie')), fichier.name
    assert lues >= 4
