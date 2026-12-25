"""Documentation retirée de la version publique."""
import re
from datetime import date, timedelta

import pytest
from dateutil.relativedelta import relativedelta

from tests.test_g3_majoration_dg import _annuler_le_mois, _semer, _texte_html, _texte_pdf
from tests.test_g5_dates_restitution import _lignes

ID = 'loc_g3'
CASE = re.compile(r'<input type="checkbox" name="presence_degradations"[^>]*>')
RETARD_PAGE, RETARD_PDF = 'Pénalité de retard (art. 22 loi 89-462)', 'Majoration de retard informative'

def _dates():
    """Documentation retirée de la version publique."""
    cles = date.today() - relativedelta(months=2)
    return cles, cles + relativedelta(months=1) + timedelta(days=10)

def _sortir(db, client, **retenues):
    """Documentation retirée de la version publique."""
    _semer(db, loyer_bail=80000, indexe=80000, depot=80000)
    cles, rendu = _dates()
    _annuler_le_mois(db, ID, cles)
    donnees = {'date_sortie': cles.isoformat(), 'remise_cles': cles.isoformat(), 'dg_montant': '800', 'dg_loyers': '0',
               'dg_degradations': '0', 'dg_nettoyage': '0', 'dg_autres': '0', 'statut_dg': 'Restitué',
               'date_restitution': rendu.isoformat(), 'exception_edl_sortie': 'on',
               'exception_edl_note': 'EDL papier, numérisation en attente.', 'notes_edl': 'RAS', **retenues}
    reponse = client.post(f'/locataires/{ID}/sortie', data=donnees)
    assert reponse.status_code == 302, _texte_html(reponse.get_data(as_text=True))[:400]
    (ligne,) = _lignes(db, ID)
    return ligne

def _papiers(client):
    """Documentation retirée de la version publique."""
    textes = []
    for adresse in (f'/dg/{ID}/lettre', f'/dg/{ID}/lettre/pdf', f'/locataires/{ID}/sortie/bilan', f'/locataires/{ID}/sortie/bilan/pdf'):
        reponse = client.get(adresse)
        assert reponse.status_code == 200, adresse
        texte = _texte_pdf(reponse.data) if adresse.endswith('/pdf') else _texte_html(reponse.get_data(as_text=True))
        textes.append(re.sub(r'\s+', ' ', texte.replace('\u202f', ' ')))
    return textes[:2], textes[2], textes[3]

@pytest.mark.parametrize('retenues', [
    {'dg_nettoyage': '80'}, {'dg_degradations': '80'}, {'dg_nettoyage': '30', 'dg_degradations': '50'},
], ids=['nettoyage_seul', 'degradations_seules', 'les_deux'])
def test_une_retenue_d_etat_des_lieux_donne_deux_mois(db_test, app_test, retenues):
    """Documentation retirée de la version publique."""
    ligne = _sortir(db_test, app_test, **retenues)
    assert (ligne['presence_degradations'], ligne['montant_restitue']) == (1, 72000)
    lettres, page, pdf = _papiers(app_test)
    for texte in lettres:
        assert 'Montant net à vous restituer 720,00 €' in texte
        assert 'Majoration légale' not in texte and 'Montant total à vous restituer' not in texte
    assert '720,00 €' in page and RETARD_PAGE not in page
    assert '720,00 €' in pdf and RETARD_PDF not in pdf

def test_une_autre_retenue_laisse_un_mois(db_test, app_test):
    """Documentation retirée de la version publique."""
    ligne = _sortir(db_test, app_test, dg_autres='80')
    assert (ligne['presence_degradations'], ligne['montant_restitue']) == (0, 72000)
    lettres, page, pdf = _papiers(app_test)
    for texte in lettres:
        assert 'Montant net à vous restituer 720,00 €' in texte and 'Montant total à vous restituer 800,00 €' in texte
    assert RETARD_PAGE + ' : 80,00 €' in page
    assert RETARD_PDF + ' : 80,00 €' in pdf

def test_sans_retenue_le_delai_reste_d_un_mois(db_test, app_test):
    """Documentation retirée de la version publique."""
    ligne = _sortir(db_test, app_test)
    assert (ligne['presence_degradations'], ligne['montant_restitue']) == (0, 80000)
    for texte in _papiers(app_test)[0]:
        assert 'Montant total à vous restituer 880,00 €' in texte

def test_une_case_decochee_ne_retire_pas_les_deux_mois_du_nettoyage(db_test, app_test):
    """Documentation retirée de la version publique."""
    _sortir(db_test, app_test, dg_nettoyage='80')
    assert ' checked' in CASE.search(app_test.get(f'/dg/{ID}').get_data(as_text=True)).group(0)
    cles, rendu = _dates()
    reponse = app_test.post(f'/dg/{ID}', data={
        'montant_dg': '800', 'retenue_nettoyage': '80', 'statut': 'Restitué', 'date_remise_cles': cles.isoformat(),
        'date_restitution': rendu.isoformat()})
    assert reponse.status_code == 302
    assert sorted(l['presence_degradations'] for l in _lignes(db_test, ID)) == [0, 1]
    for texte in _papiers(app_test)[0]:
        assert 'Montant net à vous restituer 720,00 €' in texte and 'Montant total à vous restituer' not in texte
    assert ' checked' not in CASE.search(app_test.get(f'/dg/{ID}').get_data(as_text=True)).group(0)
