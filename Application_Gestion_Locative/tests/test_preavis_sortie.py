"""Documentation retirée de la version publique."""
import html
import re

import pytest
from bs4 import BeautifulSoup

from db.loyers import generer_flux_mensuels
from tests.test_chasse2_sortie import LOC, _creer, _executer, _lire, _locataire, _solde, _sortir, _texte
from tests.test_tvaloy_l4a_generation import _semer

DEPART, FIN = '2026-06-10', '2026-06-15'

def _bloc(app_test, depart, identifiant='point_preavis', loc=LOC):
    page = app_test.get(f'/locataires/{loc}/sortie?date_sortie={depart}').get_data(as_text=True)
    bloc = BeautifulSoup(page, 'html.parser').find(id=identifiant)
    return bloc and ' '.join(bloc.get_text().split())

def _compte(stc, mois):
    return next(m['appele'] for m in stc['bilan_flux']['detail_mois'] if m['mois'] == mois)

def _juin(db_test, **champs):
    _locataire(db_test, **{'conge': '2026-03-15', **champs})
    generer_flux_mensuels('2026-06')

def test_k1_preavis_qui_finit_le_mois_du_depart(app_test, db_test):
    _juin(db_test)
    stc = _solde(DEPART)
    assert (_compte(stc, '2026-06'), stc['bilan_flux']['total_du']) == (51000, 51000)
    assert (stc['date_due'], stc['raison_due']) == (FIN, 'preavis')
    assert 'reste_preavis' not in stc and 'cause_due' not in stc
    assert _bloc(app_test, DEPART, 'reste_preavis') is None

def test_k2_preavis_qui_finit_un_mois_suivant(db_test):
    _locataire(db_test, conge='2027-05-30', zone_tendue=1)
    for mois in ('2027-05', '2027-06'):
        generer_flux_mensuels(mois)
    stc = _solde('2027-05-15')
    assert (_compte(stc, '2027-05'), _compte(stc, '2027-06')) == (102000, 102000)
    assert stc['bilan_flux']['total_du'] == 204000 and stc['loyers_apres_depart'] == []

def test_k3_loyer_cree_en_entier_avant_le_conge(db_test):
    _locataire(db_test)
    generer_flux_mensuels('2026-06')
    _executer(db_test, "UPDATE locataires SET date_conge_locataire='2026-03-15'")
    assert _lire(db_test, "SELECT loyer_hc_appele FROM flux_financiers") == [{'loyer_hc_appele': 90000}]
    assert _compte(_solde(DEPART), '2026-06') == 51000

@pytest.mark.parametrize('depart,due,compte', [
    ('2026-06-15', '2026-06-15', 51000), ('2026-06-20', '2026-06-20', 68000), ('2026-05-31', '2026-06-15', 51000),
], ids=['le_jour_de_la_fin', 'apres_la_fin', 'un_mois_avant'])
def test_k4_jamais_avant_le_depart(db_test, depart, due, compte):
    _juin(db_test)
    stc = _solde(depart)
    assert (stc['date_due'], _compte(stc, '2026-06')) == (due, compte)

@pytest.mark.parametrize('requete,compte', [
    ("UPDATE locataires SET date_conge_locataire='', date_conge_bailleur='2026-01-02', date_expiration_bail='2026-07-31'", 34000),
    ("UPDATE locataires SET date_conge_bailleur='2025-12-01', date_expiration_bail='2026-06-15'", 34000),
    ("UPDATE locataires SET date_conge_locataire=''", 34000),
    ("UPDATE biens SET regime_location='Commercial 3-6-9'", 34000),
    ("UPDATE flux_financiers SET loyer_hc_appele=0, charges_appelees=0, total_appele=0", 0),
], ids=['conge_du_bailleur', 'bailleur_le_premier', 'sans_conge', 'bail_commercial', 'aucun_loyer_du'])
def test_k5_jusqu_au_depart(db_test, requete, compte):
    _juin(db_test)
    assert _compte(_solde(DEPART), '2026-06') == 51000
    _executer(db_test, requete)
    assert _compte(_solde(DEPART), '2026-06') == compte

@pytest.mark.parametrize('entree, archive, compte', [
    ('2026-06-12', 0, 37400), (FIN, 0, 47600), (DEPART, 0, 34000), ('2026-06-16', 0, 51000), ('2025-01-01', 0, 51000),
    ('2026-06-12', 1, 51000),
], ids=['pendant', 'dernier_jour', 'jour_du_depart', 'apres_le_preavis', 'colocataire_deja_la', 'dossier_archive'])
def test_k6_bien_reloue_avant_la_fin_du_preavis(db_test, entree, archive, compte):
    _juin(db_test)
    _executer(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, statut_locataire,"
                       " archive) VALUES ('suivant', 'bien_s', 'Fictif Suivant', ?, 'Actif', ?)", (entree, archive))
    assert _compte(_solde(DEPART), '2026-06') == compte

def test_k7_un_autre_bien_reloue_ne_compte_pas(db_test):
    _juin(db_test)
    _executer(db_test, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2)"
                       " VALUES ('bien_t', 'soc_s', '2 rue du Test', 30.0)")
    _executer(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, statut_locataire)"
                       " VALUES ('ailleurs', 'bien_t', 'Fictif Ailleurs', '2026-06-12', 'Actif')")
    assert _compte(_solde(DEPART), '2026-06') == 51000

def test_k8_loyer_du_mois_jamais_cree_puis_cree(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge='2026-03-15')
    generer_flux_mensuels('2026-05')
    annonce = _bloc(app_test, DEPART, 'mois_sans_loyer')
    assert 'Juin 2026 : 510,00 € (15 jours sur 30)' in annonce and 'le ramène' not in annonce
    _creer(app_test, '2026-06', DEPART)
    assert _compte(_solde(DEPART), '2026-06') == 51000
    assert _bloc(app_test, DEPART, 'mois_sans_loyer') == (
        "Loyers non créés avant la sortie Aucun loyer n'est enregistré avant mai 2026.")

def test_k9_un_sorti_par_sa_fiche_doit_aussi_son_preavis(app_test, db_test):
    _locataire(db_test, conge='2026-03-15')
    generer_flux_mensuels('2026-05')
    _executer(db_test, "UPDATE locataires SET statut_locataire='Sorti', date_expiration_bail=?", (DEPART,))
    annonce = _bloc(app_test, DEPART, 'mois_sans_loyer')
    assert 'Juin 2026 : 510,00 € (15 jours sur 30)' in annonce and 'le ramène' not in annonce
    _creer(app_test, '2026-06', DEPART)
    assert _compte(_solde(DEPART), '2026-06') == 51000

def test_k10_sortie_enregistree_ecran_bilan_et_pdf_au_meme_montant(app_test, db_test, monkeypatch):
    import pdf_service
    rendus = []
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'fake')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda page: rendus.append(page) or b'%PDF-1.4')
    _juin(db_test)
    _sortir(app_test, DEPART)
    assert _lire(db_test, "SELECT statut_locataire FROM locataires") == [{'statut_locataire': 'Sorti'}]
    bilan = _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan'))
    assert app_test.get(f'/locataires/{LOC}/sortie/bilan/pdf').status_code == 200 and len(rendus) == 1
    assert '510,00' in bilan and '510,00' in rendus[0] and '340,00' not in rendus[0]
    phrase = "Loyer dû jusqu'au 15/06/2026 : fin du préavis (loi du 6 juillet 1989, art. 15)."
    pdf = re.sub(r'\s+', ' ', html.unescape(rendus[0]))
    assert phrase in bilan and phrase in pdf and 'Période due du' in pdf

def test_la_phrase_dit_la_relocation(db_test):
    from db.gestion import point_loyer_du_preavis
    _locataire(db_test, conge='2027-03-15')
    _executer(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, statut_locataire)"
                       " VALUES ('suivant', 'bien_s', 'Fictif Suivant', '2027-05-10', 'Actif')")
    assert point_loyer_du_preavis(LOC, '2027-04-30') == "Loyer dû jusqu'au 09/05/2027 : logement reloué le 10/05/2027."
    assert _solde('2027-04-30')['point_due'] == point_loyer_du_preavis(LOC, '2027-04-30')

def test_k11_bail_qui_finit_avant_le_preavis(app_test, db_test):
    _juin(db_test, fin='2026-06-12', tacite=0)
    stc = _solde(DEPART)
    assert (stc['date_due'], stc['raison_due'], _compte(stc, '2026-06')) == ('2026-06-12', 'terme', 40800)
    assert "Loyer dû jusqu'au 12/06/2026 : fin du bail." in _bloc(app_test, DEPART)

def test_k12_entree_et_depart_le_meme_mois(db_test):
    _juin(db_test, entree='2026-06-06', conge='2026-06-07')
    _executer(db_test, "UPDATE locataires SET motif_fin_loyer='depart_accepte', date_fin_loyer='2026-06-15'")
    assert _compte(_solde(DEPART), '2026-06') == 34000

@pytest.mark.parametrize('remise, compte', [(10000, 51000), (60000, 42000), (80000, 22000)])
def test_k13_la_remise_garde_la_meme_regle_que_le_solde(db_test, remise, compte):
    _locataire(db_test)
    generer_flux_mensuels('2026-06')
    _executer(db_test, "UPDATE locataires SET date_conge_locataire='2026-03-15'")
    _executer(db_test, "UPDATE flux_financiers SET remise_base=?, date_remise='2026-06-01'", (remise,))
    assert _compte(_solde(DEPART), '2026-06') == compte

@pytest.mark.parametrize('cree', ['entier', 'fin_du_preavis', 'depart'])
def test_k14_tva_du_dernier_mois_du_une_seule_reduction(db_test, cree):
    """Documentation retirée de la version publique."""
    from db.operations import calculer_solde_tout_compte
    loc = _semer(db_test, nature='ht', forfait=True)
    generer_flux_mensuels('2026-06')
    assert _lire(db_test, "SELECT tva_appelee FROM flux_financiers") == [{'tva_appelee': 10800}]
    _executer(db_test, "UPDATE biens SET regime_location='Vide', type_lot='Appartement'")
    _executer(db_test, "UPDATE locataires SET date_conge_locataire='2026-03-15'")
    montants = {'entier': (100000, 8000, 10800, 108000), 'fin_du_preavis': (50000, 4000, 5400, 54000),
                'depart': (33333, 2667, 3600, 36000)}[cree]
    _executer(db_test, "UPDATE flux_financiers SET loyer_hc_appele=?, charges_appelees=?, tva_appelee=?, tva_base_ht=?", montants)
    assert _compte(calculer_solde_tout_compte(loc, DEPART), '2026-06') == 59400

def test_mois_suivant_cree_en_entier_avant_le_conge_ramene_au_preavis(db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, zone_tendue=1)
    generer_flux_mensuels('2027-05')
    _executer(db_test, "UPDATE locataires SET date_conge_locataire='2027-04-20'")
    assert _compte(_solde('2027-04-30'), '2027-05') == 65807

def test_loyer_prorata_au_preavis_puis_depart_en_fin_de_mois_le_mois_entier(db_test):
    """Documentation retirée de la version publique."""
    _juin(db_test)
    assert _compte(_solde('2026-06-30'), '2026-06') == 102000

def test_reloue_pendant_le_preavis_retenue_et_depot(db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge='2027-03-15')
    generer_flux_mensuels('2027-05')
    _executer(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, statut_locataire)"
                       " VALUES ('suivant', 'bien_s', 'Fictif Suivant', '2027-05-10', 'Actif')")
    stc = _solde('2027-04-30')
    assert (stc['date_due'], stc['raison_due'], _compte(stc, '2027-05')) == ('2027-05-09', 'reloue', 29613)
    assert (stc['retenues_dg']['retenue_loyers'], stc['synthese']['solde_final']) == (29613, 150387)

def test_depart_plus_tot_accepte(db_test):
    _juin(db_test)
    _executer(db_test, "UPDATE locataires SET motif_fin_loyer='depart_accepte', date_fin_loyer='2026-06-12'")
    assert _compte(_solde(DEPART), '2026-06') == 40800

@pytest.mark.parametrize('demandee', ['2027-04-10', '2027-04-30', '2027-05-05'])
def test_12b_1_un_sorti_par_sa_fiche_est_parti_a_la_date_de_sa_fiche(db_test, demandee):
    _locataire(db_test, entree='2024-04-01')
    generer_flux_mensuels('2027-04')
    _executer(db_test, "UPDATE locataires SET statut_locataire='Sorti', date_expiration_bail='2027-04-10'")
    stc = _solde(demandee)
    assert (stc['date_sortie'], stc['bilan_flux']['total_du']) == ('2027-04-10', 34000)

@pytest.mark.parametrize('regime,type_lot,conge,compte', [
    ('Meublé', 'Studio', '2026-05-20', 68000), ('Vide', 'Parking', '2026-03-15', 34000),
], ids=['meuble_un_mois', 'parking_seul_jusqu_au_depart'])
def test_champ_d_application_au_solde(db_test, regime, type_lot, conge, compte):
    _locataire(db_test, conge=conge)
    _executer(db_test, "UPDATE biens SET regime_location=?, type_lot=?", (regime, type_lot))
    generer_flux_mensuels('2026-06')
    assert _compte(_solde(DEPART), '2026-06') == compte

def _partout(app_test, db_test, depart, attendu, texte):
    """Documentation retirée de la version publique."""
    from db.loyers import sommes_dues_suivies
    stc = _solde(depart)
    assert (stc['bilan_flux']['total_du'], stc['retenues_dg']['retenue_loyers']) == (attendu, attendu)
    ecran = app_test.get(f'/locataires/{LOC}/sortie?date_sortie={depart}').get_data(as_text=True)
    assert f'value="{attendu / 100:.2f}"' in ecran
    _sortir(app_test, depart)
    assert {'statut_locataire': 'Sorti'} in _lire(db_test, "SELECT statut_locataire FROM locataires")
    assert _solde(depart)['bilan_flux']['total_du'] == attendu
    assert texte in _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan'))
    relance = sommes_dues_suivies(LOC, dernier_mois_echu='2027-12')
    assert (relance['total_avant_depot'], relance['total_du']) == (attendu, 0)

def test_meme_montant_partout_loyer_entier_cree_avant_le_conge(app_test, db_test):
    _locataire(db_test)
    generer_flux_mensuels('2026-06')
    _executer(db_test, "UPDATE locataires SET date_conge_locataire='2026-03-15'")
    _partout(app_test, db_test, DEPART, 51000, '510,00')

def test_meme_montant_partout_logement_reloue(app_test, db_test):
    _locataire(db_test, conge='2027-03-15')
    generer_flux_mensuels('2027-05')
    _executer(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, statut_locataire)"
                       " VALUES ('suivant', 'bien_s', 'Fictif Suivant', '2027-05-10', 'Actif')")
    _partout(app_test, db_test, '2027-04-30', 29613, '296,13')

def test_meme_montant_partout_depart_accepte(app_test, db_test):
    _juin(db_test)
    _executer(db_test, "UPDATE locataires SET motif_fin_loyer='depart_accepte', date_fin_loyer='2026-06-12'")
    _partout(app_test, db_test, DEPART, 40800, '408,00')

@pytest.mark.parametrize('motif,juin,juillet', [('trois_mois', 102000, 65807), ('un_mois', None, None), ('', None, None)])
def test_la_generation_suit_le_motif_en_zone_tendue(db_test, motif, juin, juillet):
    _locataire(db_test, conge='2027-04-20', zone_tendue=1)
    _executer(db_test, "UPDATE locataires SET motif_fin_loyer=?", (motif,))
    for mois in ('2027-06', '2027-07'):
        generer_flux_mensuels(mois)
    crees = {f['mois_facturation']: f['total'] for f in _lire(
        db_test, "SELECT mois_facturation, loyer_hc_appele + charges_appelees AS total FROM flux_financiers")}
    assert (crees.get('2027-06'), crees.get('2027-07')) == (juin, juillet)

def test_la_phrase_et_le_solde_lisent_la_meme_fiche(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.loyer_du_bail as bail
    from db.gestion import point_loyer_du_preavis
    _locataire(db_test, conge='2026-03-15')
    lire = bail.fiche_pour_mois
    monkeypatch.setattr(bail, 'fiche_pour_mois', lambda conn, loc, mois: dict(
        lire(conn, loc, mois), date_expiration_bail='2026-05-31', renouvellement_tacite=0))
    phrase = "Loyer dû jusqu'au 31/05/2026 : fin du bail."
    stc = _solde('2026-04-30')
    assert (stc['date_due'], stc['point_due'], point_loyer_du_preavis(LOC, '2026-04-30')) == ('2026-05-31', phrase, phrase)

@pytest.mark.parametrize('regime, type_lot, conge, article', [
    ('Vide', 'Appartement', '2026-03-15', 'art. 15'), ('Meublé', 'Appartement', '2026-05-15', 'art. 25-8'),
    ('Meublé', 'Parking', '2026-05-15', 'art. 25-8'), ('Mobilité', 'Studio', '2026-05-15', 'art. 25-15'),
])
def test_k15_l_article_de_chaque_bail(app_test, db_test, regime, type_lot, conge, article):
    _juin(db_test, conge=conge)
    _executer(db_test, "UPDATE biens SET regime_location=?, type_lot=?", (regime, type_lot))
    assert _compte(_solde(DEPART), '2026-06') == 51000
    assert _bloc(app_test, DEPART) == f"Loyer dû jusqu'au 15/06/2026 : fin du préavis (loi du 6 juillet 1989, {article})."

@pytest.mark.parametrize('type_lot', ['Parking', 'Cave', 'Terrain', 'Bureaux', 'Local commercial'])
def test_k16_lot_loue_seul_le_contrat_a_verifier(app_test, db_test, type_lot):
    """Documentation retirée de la version publique."""
    _juin(db_test)
    _executer(db_test, "UPDATE biens SET type_lot=?", (type_lot,))
    phrase = ("La loi de 1989 ne s'applique que si ce lot est loué avec un logement. "
              "Vérifiez la durée du préavis dans le contrat.")
    assert _compte(_solde(DEPART), '2026-06') == 34000 and _solde(DEPART)['point_due'] == ''
    assert _bloc(app_test, DEPART) == phrase and _bloc(app_test, FIN) is None
    _executer(db_test, "UPDATE locataires SET motif_fin_loyer='trois_mois'")
    assert _compte(_solde(DEPART), '2026-06') == 51000 and _bloc(app_test, DEPART) == "Loyer dû jusqu'au 15/06/2026 : fin du préavis."
    _executer(db_test, "UPDATE locataires SET motif_fin_loyer=''")
    _sortir(app_test, DEPART)
    assert phrase in _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan'))

@pytest.mark.parametrize('regime', ['Commercial 3-6-9', 'Précaire'])
def test_k17_bail_commercial_ou_precaire_aucun_texte(app_test, db_test, regime):
    _juin(db_test)
    _executer(db_test, "UPDATE biens SET regime_location=?, type_lot='Local commercial'", (regime,))
    generer_flux_mensuels('2026-07')
    stc = _solde(DEPART)
    assert _compte(stc, '2026-06') == 34000 and _bloc(app_test, DEPART) is None
    assert _compte(stc, '2026-07') == 0 and [m['mois'] for m in stc['loyers_apres_depart']] == ['2026-07']

def test_k18_lot_loue_seul_le_mois_d_apres_n_est_plus_compte(db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge='2027-05-30')
    for mois in ('2027-05', '2027-06'):
        generer_flux_mensuels(mois)
    _executer(db_test, "UPDATE biens SET type_lot='Parking'")
    stc = _solde('2027-05-15')
    assert (_compte(stc, '2027-06'), [l['mois'] for l in stc['loyers_apres_depart']]) == (0, ['2027-06'])
    _executer(db_test, "UPDATE locataires SET motif_fin_loyer='un_mois'")
    stc = _solde('2027-05-15')
    assert (_compte(stc, '2027-06'), stc['loyers_apres_depart']) == (102000, [])

def test_k19_conge_tardif_du_bailleur_dit_a_l_ecran_jamais_sur_le_pdf(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    rendus = []
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'fake')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda page: rendus.append(page) or b'%PDF-1.4')
    _juin(db_test)
    assert _compte(_solde(DEPART), '2026-06') == 51000
    _executer(db_test, "UPDATE locataires SET date_conge_bailleur='2026-03-01', date_expiration_bail='2026-07-31'")
    stc = _solde(DEPART)
    assert (stc['date_due'], stc['raison_due'], _compte(stc, '2026-06')) == (DEPART, 'incertain', 34000)
    phrase = ("Votre congé a été donné trop tard, puis le locataire a donné le sien. La règle est incertaine : ce solde ne compte aucun "
              "loyer après le départ. Renseignez-vous avant de réclamer davantage.")
    assert _bloc(app_test, DEPART) == phrase
    _sortir(app_test, DEPART)
    assert phrase in _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan'))
    assert app_test.get(f'/locataires/{LOC}/sortie/bilan/pdf').status_code == 200 and len(rendus) == 1
    assert 'incertaine' not in rendus[0] and 'Renseignez-vous' not in rendus[0]

@pytest.mark.parametrize('conge, libelle', [
    ('2026-03-15', 'Retiré du mois (après le 15/06) 510,00 €'), ('', 'Retiré du mois (après le départ) 680,00 €'),
], ids=['preavis', 'sans_conge'])
@pytest.mark.parametrize('paye', [0, 102000], ids=['non_paye', 'paye'])
def test_k20_la_part_retiree_du_mois_n_est_pas_un_trop_percu(app_test, db_test, monkeypatch, paye, conge, libelle):
    """Documentation retirée de la version publique."""
    import pdf_service
    rendus = []
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'fake')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda page: rendus.append(page) or b'%PDF-1.4')
    _locataire(db_test)
    generer_flux_mensuels('2026-06')
    _executer(db_test, "UPDATE locataires SET date_conge_locataire=?", (conge,))
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=?", (paye,))
    _sortir(app_test, DEPART)
    ecran = _texte(app_test.get(f'/locataires/{LOC}/sortie?date_sortie={DEPART}'))
    bilan = _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan'))
    assert app_test.get(f'/locataires/{LOC}/sortie/bilan/pdf').status_code == 200 and len(rendus) == 1
    pdf = ' '.join(BeautifulSoup(rendus[0], 'html.parser').get_text().split())
    for page in (ecran, bilan, pdf):
        assert libelle in page and 'Trop-perçu mois' not in page

@pytest.mark.parametrize('loyer, charges, attendu', [(50000, 0, 50000), (50000, 12000, 60839), (90000, 5000, 86290)],
                         ids=['loyer_convenu', 'charges_au_prorata', 'charges_convenues'])
def test_un_loyer_appele_plus_bas_que_la_fiche_ne_monte_jamais(app_test, db_test, loyer, charges, attendu):
    """Documentation retirée de la version publique."""
    from db.fin_loyer import loyers_dus
    _locataire(db_test, charges=12000 if charges else 0)
    generer_flux_mensuels('2026-05')
    _executer(db_test, "UPDATE flux_financiers SET loyer_hc_appele=?, charges_appelees=?, total_appele=?",
              (loyer, charges, loyer + charges))
    _partout(app_test, db_test, '2026-05-28', attendu, f'{attendu // 100},{attendu % 100:02d}')
    du, = loyers_dus(LOC, _lire(db_test, "SELECT * FROM flux_financiers"))
    assert du['loyer_hc_appele'] + du['charges_appelees'] == attendu

def test_renouvellement_deja_ecrit_la_meme_date_partout(app_test, db_test):
    """Documentation retirée de la version publique."""
    import sqlite3
    from datetime import date
    from db.fin_loyer import dernier_jour_du
    from db.gestion import analyser_fin_bail, point_loyer_du_preavis
    from db.loyer_du_bail import appliquer_renouvellements_echus
    from db.loyers import calcul_charges_appelees, dernier_jour_du_sorti, sommes_dues_suivies
    _locataire(db_test, entree='2023-06-01', fin='2026-05-31', tacite=0)
    for mois in ('2026-04', '2026-05'):
        generer_flux_mensuels(mois)
    _executer(db_test, "INSERT INTO baux (id_locataire, version, type_bail, statut, date_generation, date_debut, date_fin,"
                       " loyer_hc_bail, charges_bail) VALUES (?, 2, 'Renouvellement', 'Signé', '2026-03-01', '2026-06-01',"
                       " '2029-05-31', 90000, 12000)", (LOC,))
    conn = sqlite3.connect(db_test)
    assert appliquer_renouvellements_echus(conn, date(2026, 6, 1))
    conn.commit()
    conn.close()
    generer_flux_mensuels('2026-06')
    _executer(db_test, "UPDATE locataires SET date_conge_locataire='2026-03-15'")
    depart, terme = '2026-04-30', '2026-05-31'
    phrase = "Loyer dû jusqu'au 31/05/2026 : fin du bail."
    stc = _solde(depart)
    assert (stc['date_due'], stc['point_due'], stc['bilan_flux']['total_du']) == (terme, phrase, 204000)
    _sortir(app_test, depart)
    assert point_loyer_du_preavis(LOC) == phrase
    assert dernier_jour_du(LOC)['date'] == dernier_jour_du_sorti(LOC).isoformat() == terme
    fiche, = _lire(db_test, "SELECT * FROM locataires")
    assert (fiche['date_expiration_bail'], analyser_fin_bail(fiche)['fin']) == ('2029-05-31', terme)
    assert calcul_charges_appelees(LOC, 2026) == 24000
    relance = sommes_dues_suivies(LOC, dernier_mois_echu='2027-12')
    assert (relance['total_avant_depot'], relance['total_du']) == (204000, 24000)

def test_la_fiche_d_un_autre_mois_ne_change_pas_la_date(db_test):
    """Documentation retirée de la version publique."""
    from db.gestion import analyser_fin_bail
    _locataire(db_test, entree='2023-06-01', fin='2029-05-31', tacite=0, conge='2026-06-15', statut='Sorti')
    _executer(db_test, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin)"
                       " VALUES ('bien_s', ?, '2023-06-01', '2026-07-10')", (LOC,))
    fiche, = _lire(db_test, "SELECT * FROM locataires")
    assert analyser_fin_bail(dict(fiche, date_expiration_bail='2026-05-31'))['fin'] == analyser_fin_bail(fiche)['fin'] == '2026-09-15'

def test_un_parti_a_jour_n_est_pas_relance_et_un_loyer_trop_court_l_est(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import lister_sommes_dues
    _locataire(db_test, depot=0)
    _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                       " total_appele, total_encaisse_reel, date_encaissement, notes_paiement) VALUES ('t6', '2026-06', ?, 30000, 4000,"
                       " 34000, 34000, '2026-06-05', 'Prorata 10/30 jours (sortie le 10/06/2026)')", (LOC,))
    _sortir(app_test, DEPART, dg_montant='0')
    assert lister_sommes_dues() == []
    _executer(db_test, "UPDATE locataires SET date_conge_locataire='2026-03-15'")
    assert [r['montant_du'] for r in lister_sommes_dues()] == [17000] == [_solde(DEPART)['bilan_flux']['total_du']]

def test_un_loyer_annule_d_un_parti_n_est_jamais_relance(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import lister_sommes_dues
    _locataire(db_test, depot=0)
    _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                       " total_appele) VALUES ('t5', '2026-05', ?, 90000, 12000, 102000)", (LOC,))
    _sortir(app_test, DEPART, dg_montant='0')
    assert [r['montant_du'] for r in lister_sommes_dues()] == [102000] == [_solde(DEPART)['bilan_flux']['total_du']]
    _executer(db_test, "UPDATE flux_financiers SET archive = 1 WHERE id_transaction = 't5'")
    assert lister_sommes_dues() == [] and _solde(DEPART)['bilan_flux']['total_du'] == 0

@pytest.mark.parametrize('avant', [
    "UPDATE flux_financiers SET remise_base=60000, date_remise='2026-06-01'", "UPDATE flux_financiers SET loyer_hc_appele=50000",
    "UPDATE flux_financiers SET loyer_hc_appele=50000, charges_appelees=0, taux_tva_pdm=2000, tva_appelee=10000, tva_base_ht=50000",
    "UPDATE flux_financiers SET taux_tva_pdm=2000, tva_appelee=20400, tva_base_ht=102000",
    "UPDATE flux_financiers SET loyer_hc_appele=30000, charges_appelees=4000, notes_paiement='Prorata 10/30 jours (sortie le 10/06/2026)'",
    "UPDATE flux_financiers SET loyer_hc_appele=0, charges_appelees=0",
    "UPDATE locataires SET date_conge_locataire=''", "UPDATE biens SET regime_location='Commercial 3-6-9'",
], ids=['remise', 'loyer_convenu', 'loyer_convenu_taxe', 'tva_et_charges', 'cree_jusqu_au_depart', 'aucun_loyer_du', 'sans_conge',
        'bail_commercial'])
def test_la_relance_et_le_solde_comptent_les_memes_loyers(db_test, avant):
    """Documentation retirée de la version publique."""
    from db.fin_loyer import loyers_dus
    _juin(db_test)
    _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                       " total_appele) VALUES ('t5', '2026-05', ?, 90000, 12000, 102000), ('t7', '2026-07', ?, 90000, 12000, 102000)",
              (LOC, LOC))
    _executer(db_test, avant + (" WHERE mois_facturation='2026-06'" if 'flux_financiers' in avant else ''))
    colonnes = ('mois_facturation', 'loyer_hc_appele', 'charges_appelees', 'tva_appelee', 'remise_base', 'remise_taxe')
    lus = _lire(db_test, "SELECT * FROM flux_financiers ORDER BY mois_facturation")
    au_solde, dus = _solde(DEPART)['loyers_ramenes'], loyers_dus(LOC, lus, DEPART)
    assert len(dus) == 3
    assert [[f[c] or 0 for c in colonnes] for f in au_solde] == [[f[c] or 0 for c in colonnes] for f in dus]

def _bouton(app_test, mois, choix, depart):
    return _texte(app_test.post(f'/flux/sortie/{LOC}/loyer', follow_redirects=True, data={
        'mois': mois, 'date_sortie': depart, 'choix': choix, 'retour': 'bilan'}))

def _montants_crees(db_test):
    return {f['mois_facturation']: (f['loyer_hc_appele'], f['charges_appelees']) for f in _lire(
        db_test, "SELECT mois_facturation, loyer_hc_appele, charges_appelees FROM flux_financiers")}

@pytest.mark.parametrize('choix, avril, mai, message', [
    ('creer', (74200, 6100), (47871, 3935), 'Loyer créé : avril 2027.'),
    ('aucun', (0, 0), (0, 0), 'Aucun loyer dû, noté à 0,00 € : avril 2027.')])
def test_apres_la_sortie_les_loyers_du_preavis_se_creent_ou_s_ecartent(app_test, db_test, monkeypatch, choix, avril, mai, message):
    """Documentation retirée de la version publique."""
    import pdf_service
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda page: b'%PDF-1.4')
    _locataire(db_test, entree='2025-06-01', fin='2031-05-31', loyer=74200, charges=6100, conge='2027-02-20')
    generer_flux_mensuels('2027-03')
    _sortir(app_test, '2027-03-12')
    pdf = f'/locataires/{LOC}/sortie/bilan/pdf'
    assert app_test.get(pdf).status_code == 302
    assert message in _bouton(app_test, '2027-04', choix, '2027-03-12')
    _bouton(app_test, '2027-05', choix, '2027-03-12')
    crees = _montants_crees(db_test)
    assert (crees['2027-04'], crees['2027-05']) == (avril, mai)
    assert app_test.get(pdf).status_code == 200

def test_le_mois_du_depart_cree_apres_la_sortie_va_au_bout_du_preavis(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import calcul_charges_appelees
    _locataire(db_test, entree='2025-06-01', fin='2028-05-31', loyer=62000, charges=4500, conge='2027-03-25')
    _executer(db_test, "UPDATE biens SET regime_location='Meublé', type_lot='Studio'")
    for mois in ('2027-01', '2027-02', '2027-03'):
        generer_flux_mensuels(mois)
    _sortir(app_test, '2027-04-08')
    _bouton(app_test, '2027-04', 'creer', '2027-04-08')
    assert _montants_crees(db_test)['2027-04'] == (51667, 3750)
    assert _compte(_solde('2027-04-08'), '2027-04') == 55417
    assert calcul_charges_appelees(LOC, 2027) == 17250
    assert "Loyer créé seulement jusqu'au" not in _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan'))

@pytest.mark.parametrize('bailleur, conge, depart, due', [('2027-04-26', '2027-05-12', '2027-05-18', '2027-06-12'),
                                                          ('2027-05-30', '2027-06-02', '2027-06-05', '2027-07-02'),
                                                          ('', '2027-05-12', '2027-05-18', '2027-06-12')],
                         ids=['bailleur_d_abord', 'bailleur_tardif', 'temoin'])
def test_mobilite_tout_le_preavis_meme_apres_un_conge_du_bailleur(app_test, db_test, bailleur, conge, depart, due):
    """Documentation retirée de la version publique."""
    _locataire(db_test, entree='2026-10-01', fin='2027-07-31', loyer=51000, charges=4000, tacite=0, conge=conge)
    _executer(db_test, "UPDATE biens SET regime_location='Mobilité', type_lot='Studio'")
    _executer(db_test, "UPDATE locataires SET date_conge_bailleur=?", (bailleur,))
    stc = _solde(depart)
    assert (stc['date_due'], stc['raison_due']) == (due, 'preavis')
    assert _bloc(app_test, depart) == f"Loyer dû jusqu'au {due[8:]}/{due[5:7]}/2027 : fin du préavis (loi du 6 juillet 1989, art. 25-15)."

@pytest.mark.parametrize('loyer, charges, ouverture, paye, conge, depart, fevrier, reste', [
    (64837, 8400, 0, 73237, '2027-01-12', '2027-01-20', 31387, 31387),
    (64837, 8400, 0, 73237, '2027-01-12', '2027-01-31', 31387, 31387),
    (56520, 4850, 61370, 61370, '2027-01-06', '2027-01-20', 13150, 74520),
], ids=['depart_en_cours_de_mois', 'depart_en_fin_de_mois', 'avec_une_dette_d_avant'])
def test_depart_un_mois_avant_la_fin_du_preavis(app_test, db_test, loyer, charges, ouverture, paye, conge, depart, fevrier, reste):
    """Documentation retirée de la version publique."""
    _locataire(db_test, loyer=loyer, charges=charges, zone_tendue=1)
    _executer(db_test, "UPDATE locataires SET solde_ouverture=?", (ouverture,))
    for mois in ('2027-01', '2027-02', '2027-03'):
        generer_flux_mensuels(mois)
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=?, date_encaissement='2027-01-05' WHERE mois_facturation='2027-01'",
              (paye,))
    _executer(db_test, "UPDATE locataires SET date_conge_locataire=?", (conge,))
    stc = _solde(depart)
    assert [_compte(stc, m) for m in ('2027-01', '2027-02', '2027-03')] == [loyer + charges, fevrier, 0]
    assert stc['bilan_flux']['total_du'] == reste

def test_fevrier_paye_en_entier_la_part_d_apres_le_preavis_revient_au_locataire(db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, loyer=64837, charges=8400, zone_tendue=1)
    for mois in ('2027-01', '2027-02'):
        generer_flux_mensuels(mois)
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=73237, date_encaissement='2027-02-05'")
    _executer(db_test, "UPDATE locataires SET date_conge_locataire='2027-01-12'")
    assert (_solde('2027-01-31')['bilan_flux']['total_du'], _solde('2027-01-31')['bilan_flux']['credit']) == (0, 41850)

def test_loyer_cree_jusqu_au_preavis_puis_depart_le_dernier_jour_du_mois(db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, loyer=64837, charges=8400, conge='2027-01-12')
    generer_flux_mensuels('2027-04')
    assert _montants_crees(db_test) == {'2027-04': (25935, 3360)}
    assert _compte(_solde('2027-04-30'), '2027-04') == 73237

@pytest.mark.parametrize('cree, montant, jusqu_au, cause', [
    ('preavis', 34414, '12/02/2027', 'le loyer est dû plus longtemps'), ('depart', 14339, '05/02/2027', 'le loyer est dû plus longtemps'),
])
def test_un_mois_d_avant_cree_trop_court_compte_en_entier(app_test, db_test, cree, montant, jusqu_au, cause):
    """Documentation retirée de la version publique."""
    from db.fin_loyer import loyers_dus
    from db.loyers import calcul_charges_appelees
    _locataire(db_test, entree='2025-06-01', fin='2031-05-31', loyer=74200, charges=6100, conge='2027-01-12', zone_tendue=1)
    if cree == 'preavis':
        generer_flux_mensuels('2027-02')
    else:
        _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,"
                           " charges_appelees, total_appele, notes_paiement) VALUES ('t2', '2027-02', ?, 13250, 1089, 14339,"
                           " 'Prorata 5/28 jours (sortie le 05/02/2027)')", (LOC,))
    assert sum(_montants_crees(db_test)['2027-02']) == montant
    _executer(db_test, "UPDATE locataires SET motif_fin_loyer='trois_mois'")
    assert _solde('2027-02-05')['date_due'] == '2027-04-12'
    assert _compte(_solde('2027-02-05'), '2027-02') == 80300
    _sortir(app_test, '2027-02-05')
    lus = _lire(db_test, "SELECT * FROM flux_financiers WHERE mois_facturation='2027-02'")
    assert [(f['loyer_hc_appele'], f['charges_appelees']) for f in loyers_dus(LOC, lus)] == [(74200, 6100)]
    assert calcul_charges_appelees(LOC, 2027) == 6100
    assert sum(_montants_crees(db_test)['2027-02']) == montant
    for ecran in ('sortie', 'sortie/bilan'):
        assert f"Loyer créé seulement jusqu'au {jusqu_au} : février 2027" in _texte(app_test.get(f'/locataires/{LOC}/{ecran}'))
        assert f'alors que {cause}. Corrigez-le' in _texte(app_test.get(f'/locataires/{LOC}/{ecran}'))

def test_un_mois_d_avant_baisse_a_la_main_ne_monte_pas(db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, entree='2025-06-01', fin='2031-05-31', loyer=74200, charges=6100, conge='2027-01-12')
    _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                       " total_appele) VALUES ('t2', '2027-02', ?, 50000, 6100, 56100)", (LOC,))
    assert _compte(_solde('2027-02-05'), '2027-02') == 56100
