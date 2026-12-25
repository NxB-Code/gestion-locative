"""Documentation retirée de la version publique."""
from html import unescape

from tests.test_v11_regul_documents import _page as _notice, _pdf
from tests.test_v11_regul_guide import (ANNEE, DURAND, REG_D, REG_M, _champs, _dossier, _dossier_saisi, _locataire,
                                        _nb_dossiers, _page, _poster, _texte, _visible)
from tests.test_v11_regul_tva_guide import (ECARTES, PHRASE_TVA, RESTO, _commercial, _depense, _forger, _sortir,
                                            _soumis_et_a_renseigner)

HORS_LOGICIEL = "Décompte à établir hors du logiciel pour l'instant"

def test_bail_a_tva_le_meme_refus_partout(app_test, db_test):
    """Documentation retirée de la version publique."""
    _commercial(db_test, RESTO, 'RESTO')
    _locataire(db_test, DURAND, 12, 10000)
    _depense(db_test, RESTO)
    assert _soumis_et_a_renseigner(RESTO, DURAND) == ([RESTO], [])

    page = _page(app_test)
    assert f'{ECARTES}RESTO (bail soumis à la TVA).' in _visible(page)
    assert PHRASE_TVA in _texte(_forger(app_test, _champs(page)))

    reponse = app_test.post('/regularisation/ajouter', follow_redirects=True, data={
        'id_locataire': RESTO, 'annee': str(ANNEE), 'statut': 'A régulariser', 'charges_appelees': '2400.00',
        'charges_reelles': '2900.00'})
    assert reponse.status_code == 200 and PHRASE_TVA in _visible(reponse.get_data(as_text=True))
    assert _nb_dossiers(db_test, RESTO) == 0

    _dossier_saisi(db_test, RESTO, 240000, 290000)
    for texte in (_notice(app_test, REG_M)[0], _pdf(app_test, REG_M)):
        assert HORS_LOGICIEL in texte and PHRASE_TVA in texte
        assert '500,00' not in texte and '2 900,00' not in texte

    visible, _soupe = _sortir(app_test, RESTO)
    assert PHRASE_TVA in visible and 'Régularisation nécessaire' not in visible

def test_logement_le_meme_montant_partout(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, DURAND, 12, 10000)
    _depense(db_test, DURAND)
    visible, _soupe = _sortir(app_test, DURAND)
    assert 'Régularisation nécessaire : le locataire doit 5831.10 € de complément de charges.' in visible
    page = _page(app_test)
    assert '6 731,10' in ' '.join(unescape(page).split())
    _poster(app_test, _champs(page), **{f'cr_{DURAND}': '6731.10'})
    ligne = _dossier(db_test, REG_D)
    assert (ligne['charges_appelees'], ligne['charges_reelles'], ligne['ecart']) == (90000, 673110, 583110)
    for texte in (_notice(app_test, REG_D)[0], _pdf(app_test, REG_D)):
        assert '5 831,10' in texte and '6 731,10' in texte and 'du 01/01/2026 au 30/09/2026' in texte
