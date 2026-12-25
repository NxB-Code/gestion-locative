"""Documentation retirée de la version publique."""
import re

import pytest
from bs4 import BeautifulSoup

from helpers import montant_fr
from tests.test_chasse2_sortie import LOC, _executer, _lire, _locataire, _solde
from tests.test_preavis_fige import _suivant
from tests.test_preavis_solde import _depense, pdf  # noqa: F401 (fixture)
from tests.test_regul_guide_parti import FICHE, _guide, _montants, parti  # noqa: F401 (fixture)
from tests.test_v11_regul_guide import _champs, _texte

URL = '/regularisation/ajouter'
REFUS = (f"Dossier non enregistré. Le détail de ses charges donne maintenant {montant_fr(88104)}, le dossier est enregistré à "
         f"{montant_fr(109152)}. ")
REGLE = {'statut': 'Régularisé', 'date_reg': '2028-02-01'}
CASES = ('garder_charges', 'confirmer_ecrasement')
AVANT, JUSTE = (49500, 109152, 59652, 'A régulariser'), (40065, 88104, 48039, 'Régularisé')

def _ouvrir(client):
    return client.get(FICHE).get_data(as_text=True)

def _envoyer(client, page, **changements):
    """Documentation retirée de la version publique."""
    reponse = client.post(URL, data={**_champs(page, contient='charges_reelles'), **changements}, follow_redirects=True)
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

def _cases(page):
    """Documentation retirée de la version publique."""
    return sorted((c['name'], c.has_attr('checked')) for c in BeautifulSoup(page, 'html.parser').select('[data-carte-confirmation] input')
                  if c.get('name') in CASES)

def _enregistrer(client, page, **changements):
    """Documentation retirée de la version publique."""
    confirmation = _envoyer(client, page, **changements)
    assert 'Dossier non enregistré' not in _texte(confirmation) and ('confirmer_ecrasement', False) in _cases(confirmation)
    _envoyer(client, confirmation, confirmer_ecrasement='1')
    return confirmation

@pytest.mark.parametrize('geste', [REGLE, {'notes': 'vu avec le syndic'}, {**REGLE, 'confirmer_ecrasement': '1'}],
                         ids=['regularise', 'note_seule', 'remplacement_deja_confirme'])
def test_reloue_pendant_le_preavis_la_fiche_ne_s_enregistre_pas(app_test, parti, geste):  # noqa: F811
    _suivant(parti, '2027-05-15', loyer=False)
    avant, page = _lire(parti, "SELECT * FROM regularisations_charges"), _ouvrir(app_test)
    for _ in range(2):
        page = _envoyer(app_test, page, **geste)
        assert REFUS in _texte(page) and 'Cliquez sur « Reprendre ce total », puis enregistrez.' in _texte(page)
        assert 'Enregistrement refusé' not in _texte(page)
        assert _cases(page) == [('garder_charges', False)]
        saisie = _champs(page, contient='charges_reelles')
        assert {n: saisie[n] for n in ('charges_appelees', 'charges_reelles')} == {'charges_appelees': ['400.65'],
                                                                                   'charges_reelles': ['1091.52']}
        assert all(saisie[n] == [v] for n, v in geste.items() if n != 'confirmer_ecrasement')
        assert _lire(parti, "SELECT * FROM regularisations_charges") == avant

def test_apres_reprendre_ce_total_480_39_partout_et_deux_fois(app_test, parti, pdf):  # noqa: F811
    _suivant(parti, '2027-05-15', loyer=False)
    page = _envoyer(app_test, _ouvrir(app_test), **REGLE)
    total = _total_propose(page)
    for _ in range(2):
        _enregistrer(app_test, page, charges_reelles=total)
        assert _montants(parti) == [JUSTE]
        page = _ouvrir(app_test)
    regul = _solde('2027-04-30')['regularisation']
    assert (regul['montant_regul'], regul['a_refaire'], regul['a_verifier']) == (48039, '', '')
    assert '480,39' in _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan').get_data(as_text=True)) and '480,39' in pdf()

REFUS_PROVISIONS = (f"Dossier non enregistré. Ses loyers donnent maintenant {montant_fr(40065)} de provisions, le dossier est enregistré à "
                    f"{montant_fr(49500)}. Tapez {montant_fr(40065)} dans « Charges appelées », puis enregistrez.")

def _total_propose(page):
    return re.search(r'id="btn_reprendre_proposition"\s+data-total="([\d.]+)"', page).group(1)

@pytest.mark.parametrize('garde', [{'statut': 'Régularisé', 'date_reg': '2028-02-01'}, {'date_envoi_decompte': '2028-01-10'},
                                   {'charges_appelees_modifiee_manuellement': 1}], ids=['regle', 'decompte_envoye', 'provisions_a_la_main'])
def test_charges_du_jour_et_anciennes_provisions_refuse_avec_deux_issues(app_test, parti, garde):  # noqa: F811
    for nom, valeur in garde.items():
        _executer(parti, f"UPDATE regularisations_charges SET {nom} = ?", (valeur,))
    _suivant(parti, '2027-05-15', loyer=False)
    avant, page = _lire(parti, "SELECT * FROM regularisations_charges"), _ouvrir(app_test)
    for _ in range(2):
        page = _envoyer(app_test, page, charges_reelles=_total_propose(page))
        assert REFUS_PROVISIONS in _texte(page) and _cases(page) == [('garder_charges', False)]
        assert f'Garder {montant_fr(49500)}' in _texte(page)
        assert _lire(parti, "SELECT * FROM regularisations_charges") == avant
    _enregistrer(app_test, page, garder_charges='1')
    assert [m[:3] for m in _montants(parti)] == [(49500, 88104, 38604)]

def test_un_dossier_deja_regle_les_provisions_du_jour_tapees_donnent_480_39_partout(app_test, parti, pdf):  # noqa: F811
    _enregistrer(app_test, _ouvrir(app_test), **REGLE)
    _suivant(parti, '2027-05-15', loyer=False)
    page = _ouvrir(app_test)
    page = _envoyer(app_test, page, charges_reelles=_total_propose(page))
    assert REFUS_PROVISIONS in _texte(page) and _montants(parti) == [(*AVANT[:3], 'Régularisé')]
    for _ in range(2):
        _enregistrer(app_test, page, charges_appelees='400.65')
        assert _montants(parti) == [JUSTE]
        page = _ouvrir(app_test)
        saisie = _champs(page, contient='charges_reelles')
        assert [float(saisie[n][0]) for n in ('charges_appelees', 'charges_reelles')] == [400.65, 881.04]
    assert [tuple(r.values()) for r in _lire(parti, "SELECT charges_appelees_modifiee_manuellement FROM regularisations_charges")] == [(0,)]
    regul = _solde('2027-04-30')['regularisation']
    assert (regul['montant_regul'], regul['a_refaire'], regul['a_verifier']) == (48039, '', '')
    assert '480,39' in _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan').get_data(as_text=True)) and '480,39' in pdf()

def test_temoin_un_dossier_deja_regle_renvoye_tel_quel_passe(app_test, parti):  # noqa: F811
    _enregistrer(app_test, _ouvrir(app_test), **REGLE)
    _suivant(parti, '2027-05-15', loyer=False)
    _enregistrer(app_test, _ouvrir(app_test), notes='relu')
    assert _montants(parti) == [(*AVANT[:3], 'Régularisé')]

def test_temoin_une_depense_ajoutee_a_un_dossier_regle_se_reprend(app_test, parti):  # noqa: F811
    """Documentation retirée de la version publique."""
    _enregistrer(app_test, _ouvrir(app_test), **REGLE)
    _depense(parti, 36500, ident='D2')
    page = _ouvrir(app_test)
    _enregistrer(app_test, page, charges_reelles=_total_propose(page))
    (appelees, reelles, _, _), = _montants(parti)
    assert appelees == 49500 and reelles == round(float(_total_propose(page)) * 100) > 109152

def test_un_montant_garde_expres_passe_par_la_case(app_test, parti):  # noqa: F811
    _suivant(parti, '2027-05-15', loyer=False)
    page = _envoyer(app_test, _ouvrir(app_test), **REGLE)
    libelle = BeautifulSoup(page, 'html.parser').find('label', attrs={'for': 'garder_charges'}).get_text()
    assert libelle == f'Garder {montant_fr(109152)}' and f'cochez « {libelle} »' in _texte(page)
    confirmation = _enregistrer(app_test, page, garder_charges='1')
    assert _cases(confirmation) == [('confirmer_ecrasement', False), ('garder_charges', True)]
    assert _montants(parti) == [(40065, 109152, 69087, 'Régularisé')]

def test_un_autre_montant_tape_passe_sans_case(app_test, parti):  # noqa: F811
    _suivant(parti, '2027-05-15', loyer=False)
    assert _cases(_enregistrer(app_test, _ouvrir(app_test), **REGLE, charges_reelles='900.00')) == [('confirmer_ecrasement', False)]
    assert _montants(parti) == [(40065, 90000, 49935, 'Régularisé')]

def test_un_dossier_archive_rouvert_est_refuse_aussi(app_test, parti):  # noqa: F811
    _executer(parti, "UPDATE regularisations_charges SET archive = 1, date_archive = '2028-01-05'")
    _suivant(parti, '2027-05-15', loyer=False)
    page = _envoyer(app_test, _ouvrir(app_test), **REGLE, confirmer_ecrasement='1')
    assert REFUS in _texte(page) and _montants(parti) == [AVANT]

def test_sans_aucune_depense_le_montant_tape_passe(app_test, parti):  # noqa: F811
    """Documentation retirée de la version publique."""
    _executer(parti, "UPDATE depenses SET archive = 1")
    _suivant(parti, '2027-05-15', loyer=False)
    _enregistrer(app_test, _ouvrir(app_test), **REGLE)
    assert _montants(parti) == [(40065, 109152, 69087, 'Régularisé')]

def test_avec_des_postes_le_total_recalcule_ne_mele_rien(app_test, parti):  # noqa: F811
    """Documentation retirée de la version publique."""
    _suivant(parti, '2027-05-15', loyer=False)
    postes = {'ligne_poste': '_libre', 'ligne_libelle': 'Poste fictif', 'ligne_parent': '', 'ligne_recuperable': '1', 'ligne_notes': '',
              'ligne_nature_fiscale': 'deductible', 'ligne_montant_total_syndic': '200.00', 'ligne_quote_part': '100.00'}
    page = _envoyer(app_test, _ouvrir(app_test), **REGLE, **postes, maj_total='1', confirmer_ecrasement='1')
    assert 'Dossier non enregistré' not in _texte(page)
    assert _montants(parti) == [(40065, 98104, 58039, 'Régularisé')]

def test_temoin_un_parti_dont_rien_n_a_change_passe(app_test, parti):  # noqa: F811
    _enregistrer(app_test, _ouvrir(app_test), **REGLE)
    assert _montants(parti) == [(*AVANT[:3], 'Régularisé')]

def test_temoin_un_loyer_corrige_sans_changer_le_dernier_jour_passe(app_test, parti):  # noqa: F811
    _executer(parti, "UPDATE flux_financiers SET charges_appelees = 10000 WHERE id_transaction = 'P1'")
    _enregistrer(app_test, _ouvrir(app_test), **REGLE)
    assert _montants(parti) == [(50500, 109152, 58652, 'Régularisé')]

@pytest.mark.parametrize('champs', [{'charges_appelees_modifiee_manuellement': 1}, {'date_envoi_decompte': '2028-01-10'}],
                         ids=['provisions_a_la_main', 'decompte_envoye'])
def test_temoin_un_dossier_qui_garde_ses_provisions_passe(app_test, parti, champs):  # noqa: F811
    (nom, valeur), = champs.items()
    _executer(parti, f"UPDATE regularisations_charges SET {nom} = ?", (valeur,))
    _suivant(parti, '2027-05-15', loyer=False)
    _enregistrer(app_test, _ouvrir(app_test), **REGLE)
    assert _montants(parti) == [(*AVANT[:3], 'Régularisé')]

def test_temoin_un_locataire_en_place_passe(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, entree='2024-09-01', charges=9000)
    _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                       " total_appele) VALUES ('P1', '2027-01', ?, 90000, 9000, 99000)", (LOC,))
    _depense(db_test, 240000)
    _guide(app_test, **{f'cr_{LOC}': '1000.00'})
    _executer(db_test, "UPDATE flux_financiers SET charges_appelees = 10000")
    _enregistrer(app_test, _ouvrir(app_test), **REGLE)
    assert _montants(db_test) == [(10000, 100000, 90000, 'Régularisé')]
