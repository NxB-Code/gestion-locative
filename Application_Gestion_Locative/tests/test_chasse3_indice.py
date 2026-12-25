"""Documentation retirée de la version publique."""
import pytest
from bs4 import BeautifulSoup

from db.loyers import deduire_trimestre_irl
from tests.test_au2_trimestre_irl_fiche import _enregistrer, _sql, _trimestre, contrat, fiches   # noqa: F401

AVERTISSEMENT = "Le loyer a une date de dernière révision, mais pas de trimestre d'indice : choisissez-le dans la fiche."

def _sans_trimestre(db):
    """Documentation retirée de la version publique."""
    _sql(db, "UPDATE locataires SET trimestre_irl_ref='', date_derniere_revision='' WHERE id_locataire='H5'")

def _affiche(page):
    return AVERTISSEMENT in page.replace('&#39;', "'")

@pytest.mark.parametrize('jour', ['2026-09-01', '2026-12-01'], ids=['indice_du_trimestre_connu', 'indice_a_paraitre'])
def test_une_date_sans_trimestre_laisse_le_champ_vide_et_le_dit(fiches, app_test, jour):
    """Documentation retirée de la version publique."""
    _sans_trimestre(fiches)
    assert deduire_trimestre_irl(jour)
    page = _enregistrer(app_test, 'H5', date_derniere_revision=jour)
    assert _affiche(page)
    assert _sql(fiches, "SELECT COALESCE(trimestre_irl_ref, ''), date_derniere_revision FROM locataires "
                        "WHERE id_locataire='H5'") == [('', jour)]

def test_un_trimestre_choisi_a_la_main_est_garde_sans_avertissement(fiches, app_test):
    _sans_trimestre(fiches)
    page = _enregistrer(app_test, 'H5', date_derniere_revision='2026-12-01', trimestre_irl_ref='T1-2026')
    assert _trimestre(fiches, 'H5') == 'T1-2026' and not _affiche(page)

def test_la_page_d_un_refus_offre_la_meme_serie(fiches, app_test):
    """Documentation retirée de la version publique."""
    page = _enregistrer(app_test, 'H5', statut_locataire='Sorti')
    assert 'Enregistrer la sortie' in page
    liste = BeautifulSoup(page, 'html.parser').find(id='trimestre_irl_ref')
    assert 'T3-2026' in [o['value'] for o in liste.find_all('option')]

@pytest.mark.parametrize('adresse', ['/locataires/H5/modifier', '/locataires/ajouter'], ids=['modifier', 'ajouter'])
def test_la_liste_offre_la_serie_verifiee(fiches, app_test, adresse):
    liste = BeautifulSoup(app_test.get(adresse).get_data(as_text=True), 'html.parser').find(id='trimestre_irl_ref')
    valeurs = [o['value'] for o in liste.find_all('option')]
    assert 'T3-2026' in valeurs and 'T2-2025' in valeurs
    assert len(valeurs) == len(set(valeurs))
