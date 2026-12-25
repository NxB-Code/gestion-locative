"""Documentation retirée de la version publique."""
import pytest

from helpers import montant_fr
from tests.test_chasse2_sortie import LOC, _executer, _lire, _locataire, _solde, _sortir
from tests.test_preavis_fige import _suivant
from tests.test_preavis_solde import _depense, pdf  # noqa: F401 (fixture)
from tests.test_v11_regul_guide import _champs, _texte

GUIDE, FICHE = '/regularisation/guide', f'/regularisation/ajouter?locataire={LOC}&annee=2027'
REFUS = (f"Ligne non enregistrée pour : Fictif Martin. Le détail de ses charges donne maintenant {montant_fr(88104)}, le dossier est "
         f"enregistré à {montant_fr(109152)}. ")
REGLE = {f'statut_{LOC}': 'Régularisé', 'date_reg': '2028-02-01'}

def _guide(client, **changements):
    champs = _champs(client.get(f'{GUIDE}?annee=2027').get_data(as_text=True))
    reponse = client.post(GUIDE, data={**champs, **changements}, follow_redirects=True)
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

def _montants(db, loc=LOC):
    return [tuple(r.values()) for r in _lire(db, "SELECT charges_appelees, charges_reelles, ecart, statut FROM regularisations_charges"
                                                 " WHERE id_locataire = ?", (loc,))]

@pytest.fixture
def parti(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, entree='2024-09-01', fin='2027-08-31', charges=9000, conge='2027-03-15')
    for mois in range(1, 7):
        _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                           " total_appele) VALUES (?, ?, ?, 90000, 9000, 99000)", (f'P{mois}', f'2027-{mois:02d}', LOC))
    _depense(db_test, 240000)
    _sortir(app_test, '2027-04-30')
    _guide(app_test, **{f'cr_{LOC}': '1091.52'})
    assert _montants(db_test) == [(49500, 109152, 59652, 'A régulariser')]
    return db_test

@pytest.mark.parametrize('geste', [REGLE, {f'notes_{LOC}': 'vu avec le syndic'}], ids=['regularise', 'note_seule'])
def test_reloue_pendant_le_preavis_la_ligne_est_refusee_et_la_fiche_proposee(app_test, parti, geste):
    _suivant(parti, '2027-05-15', loyer=False)
    avant = _lire(parti, "SELECT * FROM regularisations_charges")
    for _ in range(2):
        page = _texte(_guide(app_test, **geste))
        assert REFUS in page and f'<a href="{FICHE}">Ouvrez sa fiche</a>, cliquez sur « Reprendre ce total », puis enregistrez.' in page
        assert "Aucune ligne modifiée" not in page and 'mise(s) à jour pour 2027' not in page
        assert 'id="form-regularisation-guide"' in page
        assert _lire(parti, "SELECT * FROM regularisations_charges") == avant

def test_les_autres_lignes_s_enregistrent(app_test, parti):
    _suivant(parti, '2027-05-15', loyer=False)
    _executer(parti, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                     " total_appele) VALUES ('S6', '2027-06', 'suivant', 50000, 8000, 58000)")
    page = _texte(_guide(app_test, **REGLE, cr_suivant='100.00'))
    assert REFUS in page and "1 régularisation(s) créée(s), 0 mise(s) à jour pour 2027" in page
    assert [m[:3] for m in _montants(parti, 'suivant')] == [(8000, 10000, 2000)]
    assert _montants(parti) == [(49500, 109152, 59652, 'A régulariser')]

def test_apres_reprendre_ce_total_sur_la_fiche_le_guide_accepte_et_480_39_partout(app_test, parti, pdf):  # noqa: F811
    import re
    _suivant(parti, '2027-05-15', loyer=False)
    fiche = app_test.get(FICHE).get_data(as_text=True)
    total = re.search(r'id="btn_reprendre_proposition"\s+data-total="([\d.]+)"', fiche).group(1)
    app_test.post('/regularisation/ajouter', data={**_champs(fiche, contient='charges_reelles'), 'charges_reelles': total,
                                                   'confirmer_ecrasement': '1'})
    assert _montants(parti) == [(40065, 88104, 48039, 'A régulariser')]
    for _ in range(2):
        assert 'Ligne non enregistrée' not in _texte(_guide(app_test, **REGLE))
        assert _montants(parti) == [(40065, 88104, 48039, 'Régularisé')]
    regul = _solde('2027-04-30')['regularisation']
    assert (regul['montant_regul'], regul['a_refaire'], regul['a_verifier']) == (48039, '', '')
    assert '480,39' in _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan').get_data(as_text=True)) and '480,39' in pdf()

@pytest.mark.parametrize('garde', [{'statut': 'Régularisé', 'date_reg': '2028-02-01'}, {'date_envoi_decompte': '2028-01-10'},
                                   {'charges_appelees_modifiee_manuellement': 1}], ids=['regle', 'decompte_envoye', 'provisions_a_la_main'])
def test_dossier_qui_garde_ses_provisions_les_charges_du_jour_tapees_sont_refusees(app_test, parti, garde):
    """Documentation retirée de la version publique."""
    for nom, valeur in garde.items():
        _executer(parti, f"UPDATE regularisations_charges SET {nom} = ?", (valeur,))
    _suivant(parti, '2027-05-15', loyer=False)
    avant = _lire(parti, "SELECT * FROM regularisations_charges")
    for _ in range(2):
        page = _texte(_guide(app_test, **{f'cr_{LOC}': '881.04'}))
        assert (f"Ligne non enregistrée pour : Fictif Martin. Ses loyers donnent maintenant {montant_fr(40065)} de provisions, le dossier est "
                f"enregistré à {montant_fr(49500)}. Corrigez les deux montants dans sa fiche. ") in page
        assert f'<a href="{FICHE}">Ouvrir sa fiche</a>' in page and 'id="form-regularisation-guide"' in page
        assert _lire(parti, "SELECT * FROM regularisations_charges") == avant
    assert 'Ligne non enregistrée' not in _texte(_guide(app_test, **{f'cr_{LOC}': '900.00'}))
    assert [m[:3] for m in _montants(parti)] == [(49500, 90000, 40500)]

def test_temoin_une_depense_ajoutee_a_un_dossier_regle_se_tape_dans_le_guide(app_test, parti):
    """Documentation retirée de la version publique."""
    _guide(app_test, **REGLE)
    _depense(parti, 36500, ident='D2')
    assert 'Ligne non enregistrée' not in _texte(_guide(app_test, **{f'cr_{LOC}': '1257.52'}))
    assert [m[:3] for m in _montants(parti)] == [(49500, 125752, 76252)]

def test_un_montant_retape_a_la_main_reste_accepte(app_test, parti):
    _suivant(parti, '2027-05-15', loyer=False)
    assert 'Ligne non enregistrée' not in _texte(_guide(app_test, **REGLE, **{f'cr_{LOC}': '900.00'}))
    assert _montants(parti) == [(40065, 90000, 49935, 'Régularisé')]

def test_temoin_un_parti_dont_rien_n_a_change_passe(app_test, parti):
    assert 'Ligne non enregistrée' not in _texte(_guide(app_test, **REGLE))
    assert _montants(parti) == [(49500, 109152, 59652, 'Régularisé')]

def test_temoin_un_loyer_corrige_sans_changer_le_dernier_jour_passe(app_test, parti):
    """Documentation retirée de la version publique."""
    _executer(parti, "UPDATE flux_financiers SET charges_appelees = 10000 WHERE id_transaction = 'P1'")
    assert 'Ligne non enregistrée' not in _texte(_guide(app_test, **REGLE))
    assert _montants(parti) == [(50500, 109152, 58652, 'Régularisé')]

@pytest.mark.parametrize('champs', [{'charges_appelees_modifiee_manuellement': 1}, {'date_envoi_decompte': '2028-01-10'}],
                         ids=['provisions_a_la_main', 'decompte_envoye'])
def test_temoin_un_dossier_qui_garde_ses_provisions_passe(app_test, parti, champs):
    """Documentation retirée de la version publique."""
    (nom, valeur), = champs.items()
    _executer(parti, f"UPDATE regularisations_charges SET {nom} = ?", (valeur,))
    _suivant(parti, '2027-05-15', loyer=False)
    assert 'Ligne non enregistrée' not in _texte(_guide(app_test, **REGLE))
    assert _montants(parti) == [(49500, 109152, 59652, 'Régularisé')]

def test_temoin_un_locataire_en_place_reprend_les_loyers_du_jour(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, entree='2024-09-01', charges=9000)
    _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                       " total_appele) VALUES ('P1', '2027-01', ?, 90000, 9000, 99000)", (LOC,))
    _depense(db_test, 240000)
    _guide(app_test, **{f'cr_{LOC}': '1000.00'})
    _executer(db_test, "UPDATE flux_financiers SET charges_appelees = 10000")
    assert 'Ligne non enregistrée' not in _texte(_guide(app_test, **REGLE))
    assert _montants(db_test) == [(10000, 100000, 90000, 'Régularisé')]
