"""Documentation retirée de la version publique."""
import re

import pytest
from bs4 import BeautifulSoup

from tests.test_chasse2_sortie import LOC, _envoi_du_10_mai, _executer, _lire, _locataire, _solde
from tests.test_preavis_solde import _depense
from tests.test_regul_fiche_parti import _total_propose
from tests.test_v11_regul_guide import _champs, _texte

BILAN, FICHE, GUIDE = f'/locataires/{LOC}/sortie/bilan', f'/regularisation/ajouter?locataire={LOC}&annee=2027', '/regularisation/guide'
MANQUE = "Créez d'abord les loyers de mai et juin 2027, ou indiquez qu'aucun loyer n'est dû, dans le bilan de sortie."
REGLE = {'statut': 'Régularisé', 'date_reg': '2027-07-02'}

def _loyers(db, *mois):
    for m in mois:
        _executer(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                      " total_appele, total_encaisse_reel, date_encaissement) VALUES (?, ?, ?, 64000, 9000, 73000, 73000, ?)", (m, m, LOC, f'{m}-05'))

def _sortie(client, jour='2027-04-30'):
    page = client.post(f'/locataires/{LOC}/sortie', follow_redirects=True, data=_envoi_du_10_mai(
        date_sortie=jour, date_proposee=jour, remise_cles=jour, dg_loyers='0', retenue_proposee='0', dg_montant='640.00'))
    assert page.status_code == 200
    return page.get_data(as_text=True)

@pytest.fixture
def avant_sortie(db_test):
    _locataire(db_test, entree='2024-09-01', fin='2027-08-31', loyer=64000, charges=9000, depot=64000, conge='2027-03-15')
    _loyers(db_test, '2027-01', '2027-02', '2027-03', '2027-04')
    _depense(db_test, 252500)
    return db_test

@pytest.fixture
def parti(app_test, avant_sortie):
    _sortie(app_test)
    return avant_sortie

def _creer(client, mois, choix='creer'):
    client.post(f'/flux/sortie/{LOC}/loyer', data={'mois': mois, 'date_sortie': '2027-04-30', 'choix': choix, 'retour': 'bilan'})

def _ouvrir(client, adresse=FICHE):
    return client.get(adresse).get_data(as_text=True)

def _fiche(client, page=None, **changements):
    """Documentation retirée de la version publique."""
    page = page or _ouvrir(client)
    reponse = client.post('/regularisation/ajouter', follow_redirects=True, data={
        **_champs(page, contient='charges_reelles'), 'charges_reelles': _total_propose(page), **changements})
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

def _guide(client, **changements):
    reponse = client.post(GUIDE, data={**_champs(_ouvrir(client, f'{GUIDE}?annee=2027')), **changements}, follow_redirects=True)
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

def _montants(db, loc=LOC):
    return [tuple(r.values()) for r in _lire(db, "SELECT charges_appelees, charges_reelles, ecart FROM regularisations_charges"
                                                 " WHERE id_locataire = ?", (loc,))]

def _ecrire(db, statut='A régulariser', envoi='', a_la_main=0, provisions=36000):
    _executer(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, statut,"
                  " date_envoi_decompte, charges_appelees_modifiee_manuellement, archive) VALUES (?, 2027, ?, ?, 114837, ?, ?, ?, ?, 0)",
              (f'REG-2027-{LOC}', LOC, provisions, 114837 - provisions, statut, envoi, a_la_main))

@pytest.fixture
def documents(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from xhtml2pdf import pisa
    recus = []
    monkeypatch.setattr(pisa, 'CreatePDF', lambda source, dest, **_: recus.append(source.decode('utf-8')) or dest.write(b'%PDF-1.4'))

    def lire():
        assert app_test.get(f'/regularisation/REG-2027-{LOC}/decompte/pdf').status_code == 200
        return [_ouvrir(app_test, f'/regularisation/REG-2027-{LOC}/notice'), recus[-1]]
    return lire

def _retenu(page):
    return 'data-testid="decompte-loyers-a-creer"' in page

def test_a_la_sortie_aucun_montant_n_est_annonce_les_loyers_d_abord(app_test, avant_sortie):
    page = _sortie(app_test)
    assert f'Charges de 2027 à régulariser. {MANQUE}' in _texte(page)
    assert 'Régularisation nécessaire' not in page and '788' not in page
    assert f'<a href="{BILAN}#mois_sans_loyer" class="alert-link">Voir ces loyers</a>' in page and 'id="mois_sans_loyer"' in page

@pytest.mark.parametrize('geste', [{}, REGLE, {'date_envoi_decompte': '2027-05-02'}], ids=['statut_propose', 'regularise', 'date_d_envoi'])
def test_la_fiche_ne_s_enregistre_pas_et_mene_au_bilan(app_test, parti, geste):
    page = _ouvrir(app_test)
    assert MANQUE in _texte(page)
    for _ in range(2):
        page = _fiche(app_test, page, **geste)
        assert f'Dossier non enregistré. {MANQUE}' in _texte(page) and 'Enregistrement refusé' not in _texte(page)
        lien, = BeautifulSoup(page, 'html.parser').select('[data-carte-confirmation][data-testid="loyers-a-creer"] a')
        assert (lien['href'], lien.get_text()) == (f'{BILAN}#mois_sans_loyer', 'Ouvrir le bilan de sortie')
        assert _montants(parti) == []

def test_le_guide_refuse_la_ligne_et_enregistre_les_autres(app_test, parti):
    from tests.test_preavis_fige import _suivant
    _suivant(parti, '2027-07-01', loyer=False)
    _executer(parti, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                     " total_appele) VALUES ('S7', '2027-07', 'suivant', 50000, 8000, 58000)")
    assert MANQUE in _texte(_ouvrir(app_test, f'{GUIDE}?annee=2027'))
    for _ in range(2):
        page = _guide(app_test, **{f'cr_{LOC}': '1148.37', 'cr_suivant': '100.00'})
        assert f'Ligne non enregistrée pour : Fictif Martin. {MANQUE}' in _texte(page)
        assert f'<a href="{BILAN}#mois_sans_loyer">Ouvrir le bilan de sortie</a>' in page
        assert 'id="form-regularisation-guide"' in page and 'Aucune ligne modifiée' not in page
        assert _montants(parti) == [] and _montants(parti, 'suivant') == [(8000, 10000, 2000)]

@pytest.mark.parametrize('statut', ['A régulariser', 'Régularisé'])
def test_un_dossier_deja_enregistre_ne_s_imprime_pas(app_test, parti, documents, statut):
    _ecrire(parti, statut)
    for page in documents():
        assert _retenu(page) and MANQUE in _texte(page) and '788,37' not in page
        assert f'href="{BILAN}#mois_sans_loyer"' in page

@pytest.mark.parametrize('ecran', ['fiche', 'guide'])
def test_les_loyers_crees_653_37_au_decompte_et_1_108_37_au_solde(app_test, parti, documents, ecran):
    _creer(app_test, '2027-05')
    assert "Créez d'abord le loyer de juin 2027, ou" in _texte(_fiche(app_test)) and _montants(parti) == []
    _creer(app_test, '2027-06')
    assert "Créez d'abord" not in _texte(_ouvrir(app_test)) and "Créez d'abord" not in _texte(_ouvrir(app_test, f'{GUIDE}?annee=2027'))
    page = _fiche(app_test) if ecran == 'fiche' else _guide(app_test, **{f'cr_{LOC}': '1148.37'})
    assert 'non enregistré' not in _texte(page) and _montants(parti) == [(49500, 114837, 65337)]
    for page in documents():
        assert not _retenu(page) and '653,37' in page
    solde = _solde('2027-04-30')
    assert (solde['regularisation']['montant_regul'], solde['synthese']['solde_final']) == (65337, -110837)

def test_aucun_loyer_du_470_22(app_test, parti, documents):
    """Documentation retirée de la version publique."""
    for mois in ('2027-05', '2027-06'):
        _creer(app_test, mois, 'aucun')
    assert 'non enregistré' not in _texte(_fiche(app_test)) and _montants(parti) == [(36000, 83022, 47022)]
    assert not any(map(_retenu, documents()))

def test_des_provisions_tapees_passent_et_le_decompte_sort(app_test, parti, documents):
    assert 'non enregistré' not in _texte(_fiche(app_test, charges_appelees='495.00'))
    assert _montants(parti) == [(49500, 114837, 65337)]
    for page in documents():
        assert not _retenu(page) and '653,37' in page

def test_un_decompte_deja_envoye_ou_tape_a_la_main_reste_imprimable(app_test, parti, documents):
    _ecrire(parti, 'Régularisé', envoi='2027-04-02')
    assert not any(map(_retenu, documents()))
    _executer(parti, "UPDATE regularisations_charges SET date_envoi_decompte = '', charges_appelees_modifiee_manuellement = 1")
    assert not any(map(_retenu, documents()))

SANS_BLOCAGE = {
    'depart_accepte': "UPDATE locataires SET motif_fin_loyer = 'depart_accepte', date_fin_loyer = '2027-04-30'",
    'encore_en_place': "UPDATE locataires SET statut_locataire = 'Actif'",
    'gestion_deleguee': "UPDATE biens SET gestion_deleguee = 1",
    'aucune_provision': "UPDATE locataires SET charges_bail = 0",
    'loyer_annule': "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, total_appele,"
                    f" archive) SELECT m, m, '{LOC}', 0, 0, 0, 1 FROM (SELECT '2027-05' m UNION SELECT '2027-06')",
}

@pytest.mark.parametrize('sql', SANS_BLOCAGE.values(), ids=list(SANS_BLOCAGE))
def test_rien_a_creer_rien_n_est_demande(app_test, parti, sql):
    from services.annees_regularisation import loyers_a_creer
    assert loyers_a_creer(LOC, 2027) == MANQUE
    _executer(parti, sql)
    assert loyers_a_creer(LOC, 2027) == ''
    assert 'non enregistré' not in _texte(_fiche(app_test)) and len(_montants(parti)) == 1

def test_un_forfait_n_attend_aucune_regularisation(app_test, parti):
    from services.annees_regularisation import loyers_a_creer
    from services.mention_decompte import raison_sans_regularisation
    _executer(parti, "UPDATE biens SET regime_location = 'Meublé'")
    _executer(parti, "UPDATE locataires SET type_charges = 'Forfait'")
    assert raison_sans_regularisation(LOC) and loyers_a_creer(LOC, 2027) == ''

def test_un_preavis_qui_passe_le_31_12_chaque_annee_ses_mois(app_test, db_test):
    """Documentation retirée de la version publique."""
    from services.annees_regularisation import loyers_a_creer
    _locataire(db_test, entree='2024-09-01', fin='2030-08-31', loyer=64000, charges=9000, depot=64000, conge='2027-11-15')
    _loyers(db_test, *(f'2027-{m:02d}' for m in range(1, 12)))
    _depense(db_test, 252500)
    assert "Créez d'abord le loyer de décembre 2027, ou" in _texte(_sortie(app_test, '2027-11-30'))
    assert loyers_a_creer(LOC, 2028).startswith("Créez d'abord les loyers de janvier et février 2028, ou")
    assert loyers_a_creer(LOC, 2026) == loyers_a_creer(LOC, '') == ''
    _loyers(db_test, '2027-12')
    assert 'non enregistré' not in _texte(_fiche(app_test)) and _montants(db_test) == [(108000, 252500, 144500)]

def test_trois_mois_et_l_elision(app_test, db_test):
    from services.annees_regularisation import loyers_a_creer
    _locataire(db_test, entree='2024-09-01', fin='2030-08-31', loyer=64000, charges=9000, conge='2027-07-20', statut='Sorti')
    _loyers(db_test, '2027-06', '2027-07')
    _executer(db_test, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin)"
                       " VALUES ('bien_s', ?, '2024-09-01', '2027-07-31')", (LOC,))
    assert loyers_a_creer(LOC, 2027).startswith("Créez d'abord les loyers d'août, septembre et octobre 2027, ou")

def test_un_mois_cree_trop_court_compte_deja_en_entier(app_test, parti):
    """Documentation retirée de la version publique."""
    _loyers(parti, '2027-05')
    _executer(parti, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, total_appele,"
                     " notes_paiement) VALUES ('J', '2027-06', ?, 10667, 1500, 12167, 'Prorata 5/30 jours (sortie le 05/06/2027)')", (LOC,))
    page = _ouvrir(app_test)
    dit = re.search(r'id="provisions_gardees"[^>]*>([^<]*)<', page).group(1)
    assert 'Loyer de juin 2027' in dit and "Créez d'abord" not in dit
    _fiche(app_test, page)
    assert _montants(parti) == [(49500, 114837, 65337)]
