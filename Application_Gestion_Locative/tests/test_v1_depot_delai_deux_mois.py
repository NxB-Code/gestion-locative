"""Documentation retirée de la version publique."""
import re
from datetime import date, timedelta

import pytest
from dateutil.relativedelta import relativedelta

from tests.test_g3_majoration_dg import _annuler_le_mois, _capter_contextes, _semer, _texte_html, _texte_pdf
from tests.test_g5_dates_restitution import _lignes

ID = 'loc_g3'
PAGE, LETTRE, BILAN = f'/dg/{ID}', f'/dg/{ID}/lettre', f'/locataires/{ID}/sortie/bilan'

def _cles(mois, jours=10):
    """Documentation retirée de la version publique."""
    return date.today() - relativedelta(months=mois) - timedelta(days=jours)

def _locataire(db, cles):
    _semer(db, loyer_bail=60000, indexe=60000, depot=60000)
    _annuler_le_mois(db, ID, cles)

def _par_la_page(client, cles, rendu, statut='Restitué', **champs):
    """Documentation retirée de la version publique."""
    reponse = client.post(PAGE, data={
        'montant_dg': '600', 'statut': statut, 'date_remise_cles': cles.isoformat(), 'date_restitution': rendu.isoformat(),
        'motif_deductions': 'Porte du séjour, facture jointe', **champs})
    assert reponse.status_code == 302, _texte_html(reponse.get_data(as_text=True))[:400]

def _net(texte):
    return re.sub(r'\s+', ' ', texte.replace('\u202f', ' ').replace('\xa0', ' '))

def _papiers(client):
    """Documentation retirée de la version publique."""
    textes = []
    for adresse in (LETTRE, LETTRE + '/pdf', BILAN, BILAN + '/pdf'):
        reponse = client.get(adresse)
        assert reponse.status_code == 200, adresse
        textes.append(_net(_texte_pdf(reponse.data) if adresse.endswith('/pdf')
                           else _texte_html(reponse.get_data(as_text=True))))
    return textes

def _verifier_papiers(client, net, majoration, delai):
    """Documentation retirée de la version publique."""
    lettre, pdf, bilan, bilan_pdf = _papiers(client)
    euros = lambda c: f'{c // 100},{c % 100:02d} €'                                                  # noqa: E731
    for texte in (lettre, pdf):
        assert f'Montant net à vous restituer {euros(net)}' in texte
        if majoration:
            assert f'Montant total à vous restituer {euros(net + majoration)}' in texte
            assert f'après le délai légal de {delai} à compter de la remise des clés' in texte
        else:
            assert 'Majoration' not in texte and 'Montant total' not in texte and 'délai légal' not in texte
    if majoration:
        assert f'Pénalité de retard (art. 22 loi 89-462) : {euros(majoration)}' in bilan
        assert f'Majoration de retard informative : {euros(majoration)}' in bilan_pdf
    else:
        assert 'Pénalité de retard' not in bilan and 'Majoration de retard' not in bilan_pdf

@pytest.mark.parametrize('champs', [
    {'retenue_degradations': '80'}, {'retenue_nettoyage': '80'}, {'retenue_degradations': '50', 'retenue_nettoyage': '30'},
], ids=['degradations', 'nettoyage', 'les_deux'])
def test_la_somme_seule_donne_deux_mois(db_test, app_test, champs):
    """Documentation retirée de la version publique."""
    cles = _cles(2)
    _locataire(db_test, cles)
    _par_la_page(app_test, cles, cles + relativedelta(months=1) + timedelta(days=10), **champs)

    (ligne,) = _lignes(db_test, ID)
    assert (ligne['presence_degradations'], ligne['montant_restitue']) == (0, 52000)
    _verifier_papiers(app_test, 52000, 0, '')

@pytest.mark.parametrize('champs, net', [
    ({}, 60000), ({'retenue_loyers': '80'}, 52000), ({'retenue_autres': '80'}, 52000), ({'deductions': '80'}, 52000),
    ({'retenue_degradations': '0', 'retenue_nettoyage': '0', 'retenue_loyers': '80'}, 52000),
], ids=['sans_retenue', 'loyers_seuls', 'autres_seules', 'total_sans_detail', 'zeros_tapes'])
def test_temoin_sans_degradation_le_delai_reste_d_un_mois(db_test, app_test, champs, net):
    """Documentation retirée de la version publique."""
    cles = _cles(2)
    _locataire(db_test, cles)
    _par_la_page(app_test, cles, cles + relativedelta(months=1) + timedelta(days=10), **champs)

    _verifier_papiers(app_test, net, 6000, 'un mois')

@pytest.mark.parametrize('champs', [{}, {'presence_degradations': 'on'}], ids=['case_vide', 'case_cochee'])
def test_temoin_apres_deux_mois_la_majoration_part_du_deuxieme(db_test, app_test, champs):
    """Documentation retirée de la version publique."""
    cles = _cles(3)
    _locataire(db_test, cles)
    _par_la_page(app_test, cles, cles + relativedelta(months=2) + timedelta(days=10), retenue_degradations='80', **champs)

    _verifier_papiers(app_test, 52000, 6000, 'deux mois')

def _ecrans(client):
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    from db.alertes import get_alertes_dg_delai
    from db.operations import calculer_solde_tout_compte
    vus, deconnecter = _capter_contextes(flask_app_module.app)
    try:
        assert client.get('/dg').status_code == 200
    finally:
        deconnecter()
    liste = next(l for l in next(c for nom, c in vus if nom == 'dg_liste.html')['locataires_dg'] if l['id_locataire'] == ID)
    alerte = next(a for a in get_alertes_dg_delai(jours_horizon=100000) if a['id_locataire'] == ID)
    solde = calculer_solde_tout_compte(ID, date.today().isoformat())['synthese']
    return ((liste['date_limite'], liste['penalite'], liste['nb_mois_retard']),
            (alerte['date_limite'], alerte['penalite'], alerte['nb_mois_retard']),
            (solde['penalite_retard_dg'], solde['penalite_retard_dg_nb_mois']),
            _net(_texte_html(client.get('/a-traiter').get_data(as_text=True))))

def test_depot_non_rendu_la_liste_et_a_faire_disent_deux_mois(db_test, app_test):
    """Documentation retirée de la version publique."""
    cles = _cles(1)
    _locataire(db_test, cles)
    _par_la_page(app_test, cles, date.today(), statut='En cours', retenue_degradations='80')

    limite = (cles + relativedelta(months=2)).isoformat()
    liste, alerte, solde, a_faire = _ecrans(app_test)
    assert liste == alerte == (limite, 0, 0) and solde == (0, 0)
    assert 'deadline dépassée' not in a_faire and 'Pénalité :' not in a_faire and limite in a_faire
    _verifier_papiers(app_test, 52000, 0, '')

def test_depot_non_rendu_apres_deux_mois_meme_montant_partout(db_test, app_test):
    """Documentation retirée de la version publique."""
    cles = _cles(2)
    _locataire(db_test, cles)
    _par_la_page(app_test, cles, date.today(), statut='En cours', retenue_nettoyage='80')

    limite = (cles + relativedelta(months=2)).isoformat()
    liste, alerte, solde, a_faire = _ecrans(app_test)
    assert liste == alerte == (limite, 6000, 1) and solde == (6000, 1)
    assert 'Pénalité : 60,00 € (1 période mensuelle commencée)' in a_faire
    sortie = _net(_texte_html(app_test.get(f'/locataires/{ID}/sortie').get_data(as_text=True)))
    assert 'Majoration due : 60,00 €' in sortie and 'Montant total à restituer : 580,00 €' in sortie
    _verifier_papiers(app_test, 52000, 6000, 'deux mois')

def test_temoin_depot_non_rendu_sans_degradation(db_test, app_test):
    """Documentation retirée de la version publique."""
    cles = _cles(2)
    _locataire(db_test, cles)
    _par_la_page(app_test, cles, date.today(), statut='En cours')

    limite = (cles + relativedelta(months=1)).isoformat()
    liste, alerte, solde, a_faire = _ecrans(app_test)
    assert liste == alerte == (limite, 12000, 2) and solde == (12000, 2)
    assert 'Pénalité : 120,00 € (2 périodes mensuelles commencées)' in a_faire

@pytest.mark.parametrize('rest, attendu', [
    (None, False), ({}, False), ({'presence_degradations': 1}, True), ({'retenue_degradations': 1}, True),
    ({'retenue_nettoyage': 1}, True), ({'retenue_loyers': 5, 'retenue_autres': 5, 'deductions': 10}, False),
    ({'retenue_degradations': None, 'retenue_nettoyage': ''}, False), ({'retenue_degradations': 'abc'}, False),
    ({'presence_degradations': 1, 'retenue_degradations': 'abc'}, True),
])
def test_la_lecture_unique(rest, attendu):
    from db.depot_garantie import etat_des_lieux_non_conforme
    assert etat_des_lieux_non_conforme(rest) is attendu

def test_la_page_calcule_la_date_limite_comme_le_serveur(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, _cles(2))
    page = app_test.get(PAGE).get_data(as_text=True)
    for case in ('retenue_degradations', 'retenue_nettoyage'):
        champ = re.search(rf'<input[^>]*name="{case}"[^>]*>', page).group(0)
        assert 'calcDateLimite()' in champ, case
    fonction = page[page.index('function calcDateLimite()'):page.index('// Tooltips Bootstrap')]
    assert "['retenue_degradations', 'retenue_nettoyage'].some(" in fonction
