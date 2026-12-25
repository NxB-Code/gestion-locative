"""Documentation retirée de la version publique."""
import html
from datetime import date

import pytest
from bs4 import BeautifulSoup

from db.loyers import generer_flux_mensuels
from tests.test_chasse2_sortie import LOC, _envoi_du_10_mai, _executer, _lire, _locataire
from tests.test_v11_depart_depot_1 import FICHE, SORTIE, _bail, _net, _plat, _soupe

LETTRE_SEULE = ("Lettre signée d'un seul des deux titulaires : ne tapez aucune date. Le bail continue et tout le loyer reste dû.")
DEUX_TITULAIRES = ("Bail au nom de deux titulaires : la sortie ferme le bail pour les deux. Si un seul part, n'enregistrez pas "
                   "de sortie.")
AIDE_CLES = "Le jour où vous avez reçu les clés : le délai pour rendre le dépôt part de ce jour."
SANS_CLES = 'Indiquez la date de remise des clés.'
TERMINE = ('Bail précaire arrivé à son terme le 15/02/2027. Preneur parti : enregistrez la sortie. Preneur resté : corrigez la '
           'fin du bail, ou le régime du bien.')

def _bouton_de_sortie(page):
    bouton, = [b for b in page.find_all('button') if 'Confirmer la sortie et archiver' in b.get_text()]
    return bouton

@pytest.mark.parametrize('co_titulaire, question', [
    ('', 'return confirm("Confirmer la sortie de Fictif Martin ?")'),
    ('Fictif Dominique', 'return confirm("Confirmer la sortie de Fictif Martin et de Fictif Dominique ? Le bail se ferme '
                         'pour les deux.")'),
], ids=['seul', 'deux'])
def test_deux_titulaires_la_fiche_et_l_ecran_de_sortie(app_test, db_test, co_titulaire, question):
    _bail(db_test)
    _executer(db_test, "UPDATE locataires SET co_titulaire_nom = ?", (co_titulaire,))
    assert (LETTRE_SEULE in _plat(app_test.get(FICHE).get_data(as_text=True))) is bool(co_titulaire)
    page = _soupe(app_test, f'{SORTIE}?date_sortie=2027-04-05')
    assert (DEUX_TITULAIRES in _net(page.get_text(' '))) is bool(co_titulaire)
    assert _bouton_de_sortie(page)['onclick'] == question

@pytest.mark.parametrize('conge, avril, mai', [
    ('2027-01-05', (13333, 1000), None), ('', (80000, 6000), (80000, 6000)),
], ids=['date_tapee', 'aucune_date'])
def test_temoin_la_date_d_un_seul_titulaire_arrete_tout_le_loyer(db_test, conge, avril, mai):
    _bail(db_test, charges=6000, conge_l=conge)
    for mois in ('2027-04', '2027-05'):
        generer_flux_mensuels(mois)
    lus = {f['mois'][:7]: (f['loyer'], f['charges']) for f in _lire(
        db_test, "SELECT mois_facturation AS mois, loyer_hc_appele AS loyer, charges_appelees AS charges FROM flux_financiers")}
    assert (lus.get('2027-04'), lus.get('2027-05')) == (avril, mai)

def _precaire(db_test, monkeypatch, jour, *, fin='2027-02-15', conge=''):
    monkeypatch.setattr('db.revision_irl.aujourdhui', lambda: jour)
    _bail(db_test, regime='Précaire', type_lot='Local commercial', fin=fin, entree='2026-09-01', loyer=100000, charges=0,
          conge_l=conge)

def _points_precaires():
    from db.gestion import get_points_baux
    return [(p['code'], p['texte'], p['court'], p['cible'])
            for p in get_points_baux() if p['code'] == 'bail_precaire_termine']

UN_POINT = [('bail_precaire_termine', TERMINE, 'Bail précaire terminé', 'fiche_locataire')]

@pytest.mark.parametrize('jour, conge, attendu', [
    (date(2027, 2, 16), '', UN_POINT), (date(2027, 2, 15), '', []), (date(2027, 2, 16), '2027-01-10', UN_POINT),
], ids=['lendemain', 'jour_du_terme', 'avec_un_conge'])
def test_le_point_du_bail_precaire(db_test, monkeypatch, jour, conge, attendu):
    _precaire(db_test, monkeypatch, jour, conge=conge)
    assert _points_precaires() == attendu

def test_sans_fin_de_bail_aucun_point_et_la_page_s_ouvre(app_test, db_test, monkeypatch):
    _precaire(db_test, monkeypatch, date(2027, 3, 1), fin='')
    assert _points_precaires() == []
    assert app_test.get('/renouvellement').status_code == 200

def test_rien_n_est_appele_apres_le_terme_et_les_deux_ecrans_le_disent(app_test, db_test, monkeypatch):
    _precaire(db_test, monkeypatch, date(2027, 2, 16))
    for mois in ('2027-02', '2027-03'):
        generer_flux_mensuels(mois)
    lus = _lire(db_test, "SELECT substr(mois_facturation, 1, 7) AS mois, loyer_hc_appele AS loyer FROM flux_financiers")
    assert lus == [{'mois': '2027-02', 'loyer': 53571}]
    exclu = _net(_soupe(app_test, '/flux/generer?mois=2027-03').find(attrs={'data-exclu': LOC}).get_text(' '))
    assert exclu.startswith('Fictif Martin') and 'Bail précaire terminé' in exclu
    bloc = _net(_soupe(app_test, '/renouvellement').find(id='points_baux').get_text(' '))
    assert 'Fictif Martin' in bloc and TERMINE in bloc

    _executer(db_test, "UPDATE locataires SET date_expiration_bail = '2027-12-31'")
    generer_flux_mensuels('2027-03')
    assert _lire(db_test, "SELECT loyer_hc_appele AS loyer FROM flux_financiers"
                          " WHERE mois_facturation LIKE '2027-03%'") == [{'loyer': 100000}]
    assert _points_precaires() == []

def _champ_des_cles(page):
    return page.find('input', attrs={'name': 'remise_cles'})

def _cles_a_l_ecran(app_test, adresse=SORTIE):
    return _champ_des_cles(_soupe(app_test, adresse)).get('value', '')

def _rien_d_ecrit(db_test):
    return (_lire(db_test, "SELECT statut_locataire AS s FROM locataires") == [{'s': 'Actif'}]
            and _lire(db_test, "SELECT 1 FROM restitutions_dg") == [])

def _sortie_en_mai(db_test):
    _locataire(db_test)
    generer_flux_mensuels('2027-05')

def test_a_la_premiere_ouverture_le_champ_est_vide_et_reste_obligatoire(app_test, db_test):
    _sortie_en_mai(db_test)
    page = _soupe(app_test, SORTIE)
    champ = _champ_des_cles(page)
    assert champ.get('value', '') == '' and champ.has_attr('required')
    assert AIDE_CLES in _net(page.get_text(' '))

def test_l_envoi_sans_les_cles_est_refuse_et_rien_n_est_ecrit(app_test, db_test):
    _sortie_en_mai(db_test)
    reponse = app_test.post(SORTIE, data=_envoi_du_10_mai(remise_cles=''))
    assert SANS_CLES in _plat(reponse.get_data(as_text=True))
    assert _rien_d_ecrit(db_test)

def test_apres_un_autre_refus_la_date_tapee_est_gardee(app_test, db_test):
    _sortie_en_mai(db_test)
    envoi = _envoi_du_10_mai(remise_cles='2027-05-12')
    del envoi['exception_edl_sortie']
    page = BeautifulSoup(app_test.post(SORTIE, data=envoi).get_data(as_text=True), 'html.parser')
    assert _champ_des_cles(page)['value'] == '2027-05-12'
    assert _rien_d_ecrit(db_test)

def test_calculer_a_cette_date_garde_les_cles_tapees(app_test, db_test):
    _sortie_en_mai(db_test)
    assert ('"&remise_cles=" + encodeURIComponent(this.form.remise_cles.value)'
            in html.unescape(app_test.get(SORTIE).get_data(as_text=True)))
    assert _cles_a_l_ecran(app_test, f'{SORTIE}?date_sortie=2027-05-10&remise_cles=2027-05-11') == '2027-05-11'

def test_un_depart_enregistre_montre_le_jour_des_cles_et_non_celui_de_la_sortie(app_test, db_test):
    _locataire(db_test)
    app_test.post(SORTIE, data=_envoi_du_10_mai(date_sortie='2027-01-31', date_proposee='2027-01-31', remise_cles='2027-02-10',
                                                dg_loyers='0', retenue_proposee='0'))
    assert _lire(db_test, "SELECT statut_locataire AS s FROM locataires") == [{'s': 'Sorti'}]
    assert _cles_a_l_ecran(app_test) == '2027-02-10'

def _noter_le_depot(app_test, *, cles, rendu):
    app_test.post(f'/dg/{LOC}', data={
        'montant_dg': '1800.00', 'retenue_loyers': '0', 'retenue_degradations': '0', 'retenue_nettoyage': '0',
        'retenue_autres': '0', 'motif_deductions': '', 'statut': 'Restitué', 'date_remise_cles': cles,
        'date_restitution': rendu})

def test_un_locataire_revenu_ne_reprend_pas_les_cles_de_l_ancien_sejour(app_test, db_test):
    _locataire(db_test)
    _noter_le_depot(app_test, cles='2024-10-31', rendu='2024-11-20')
    assert len(_lire(db_test, "SELECT 1 FROM restitutions_dg")) == 1
    assert _cles_a_l_ecran(app_test) == ''

def test_un_depot_deja_rendu_porte_la_date_des_cles_de_sa_ligne(app_test, db_test):
    _locataire(db_test)
    _noter_le_depot(app_test, cles='2026-01-31', rendu='2026-02-20')
    assert _cles_a_l_ecran(app_test) == '2026-01-31'
    _executer(db_test, "UPDATE restitutions_dg SET date_remise_cles = ''")
    assert _cles_a_l_ecran(app_test) == ''
