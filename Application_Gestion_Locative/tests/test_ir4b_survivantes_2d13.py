"""Documentation retirée de la version publique."""
from urllib.parse import parse_qs, urlsplit

from tests.ir4_outils import N, semer_variante
from tests.ir4b_outils import semer_s_ir4b
from tests.test_ir4b_ecran import ROUTES, _creer, _formulaire_creation, _geste, _ligne_cle, _poster, _soupe, _suivre
from tests.test_ir4b_ecran_vide import _geste as _geste_offre

def _semer(app_test, db_test):
    semer_s_ir4b(db_test)
    semer_variante(db_test, 'APV')
    _suivre(app_test, _creer(app_test, 'Moitié', 'Une note', B2='50', LOG='50'))

def _exiger_retour_sans_maj(reponse, ancre):
    """Documentation retirée de la version publique."""
    assert reponse.status_code == 302, reponse.status_code
    adresse = reponse.headers['Location']
    coupe = urlsplit(adresse)
    assert (coupe.path, coupe.query, coupe.fragment) == (ROUTES, f'annee={N}', ancre), adresse
    assert 'maj' not in parse_qs(coupe.query) and 'maj' not in adresse, adresse

def test_2d13_creation_classique_redirige_vers_l_adresse_d_origine_sans_maj(app_test, db_test):
    _semer(app_test, db_test)
    creation = _formulaire_creation(_soupe(app_test))
    reponse = _poster(app_test, creation, nom='Tiers', part_B2='40', part_LOG='60')
    _exiger_retour_sans_maj(reponse, 'fiscal-2072-cles')
    assert reponse.headers['Location'].endswith(f'?annee={N}#fiscal-2072-cles')

def test_2d13_archiver_et_reactiver_classiques_redirigent_sans_maj(app_test, db_test):
    _semer(app_test, db_test)
    _exiger_retour_sans_maj(_geste(app_test, _soupe(app_test), 'Moitié', 'archiver'), 'fiscal-2072-cles')
    _exiger_retour_sans_maj(_geste(app_test, _soupe(app_test), 'Moitié', 'reactiver'), 'fiscal-2072-cles')

def test_2d13_renommer_classique_redirige_sans_maj(app_test, db_test):
    _semer(app_test, db_test)
    ligne = _ligne_cle(_soupe(app_test), 'Moitié')
    formulaire = ligne.select_one('form[data-testid="fiscal-2072-cle-renommer"]')
    _exiger_retour_sans_maj(_poster(app_test, formulaire, nom='Moitié 2'), 'fiscal-2072-cles')

def test_2d13_choisir_la_cle_d_une_charge_classique_redirige_sans_maj(app_test, db_test):
    _semer(app_test, db_test)
    formulaire = _soupe(app_test).select_one(
        'tr[data-testid="fiscal-2072-charge"][data-id="D-TF-COM"] form[data-testid="fiscal-2072-charge-menu"]')
    cle = next(o['value'] for o in formulaire.select('select[name="id_cle"] option') if o.get_text().strip().startswith('Moitié'))
    _exiger_retour_sans_maj(_poster(app_test, formulaire, id_cle=cle), 'fiscal-2072-charges-communes')

def test_2d13_repondre_sur_un_immeuble_vide_classique_redirige_sans_maj(app_test, db_test):
    _semer(app_test, db_test)
    formulaire = _geste_offre(_soupe(app_test), 'APV', 'non_offert')
    _exiger_retour_sans_maj(_poster(app_test, formulaire), 'fiscal-2072-charges-communes')
