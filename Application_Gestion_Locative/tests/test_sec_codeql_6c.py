"""Documentation retirée de la version publique."""
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from tests.ir4_outils import semer_variante
from tests.ir4b_outils import semer_s_ir4b
from tests.test_ir4b_ecran import _alertes, _creer, _html
from tests.test_ir4b_ecran_vide import _geste as _geste_offre
from tests.test_ir4b_navigation_unifiee import _etat_ecritures, _nav, _refus, _semer_complet
from tests.test_sec_codeql_6a import _appels_str_de_l_exception

APP = Path(__file__).resolve().parent.parent

def test_les_refus_de_repartition_sont_des_refus_metier_et_des_value_error():
    """Documentation retirée de la version publique."""
    from db.cles_repartition import CleRepartitionRefusee
    from db.repartition import RepartitionRefusee
    from services.refus_metier import RefusMetier, message_pour_utilisateur
    for classe in (RepartitionRefusee, CleRepartitionRefusee):
        assert issubclass(classe, RefusMetier) and issubclass(classe, ValueError)
        exc = classe("Refus de répartition fictif.")
        assert exc.message_utilisateur == str(exc) == message_pour_utilisateur(exc) == "Refus de répartition fictif."

def test_cle_refus_de_saisie_garde_son_texte_par_la_route(app_test, db_test):
    """Documentation retirée de la version publique."""
    semer_s_ir4b(db_test)
    page = BeautifulSoup(_html(_creer(app_test, 'X', B2='abc')), 'html.parser')
    assert "Le pourcentage « abc » n'est pas lisible." in _alertes(page)

def test_logement_offert_en_navigation_unifiee_suit_la_voie_du_lien(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.cles_repartition import REFUS_LOGEMENT_OFFERT
    soupe = _semer_complet(db_test, app_test)
    formulaire = _geste_offre(soupe, 'APV', 'non_offert')
    avant = _etat_ecritures(db_test)
    corps = _refus(_nav(app_test, formulaire, offre='offert'), formulaire, [REFUS_LOGEMENT_OFFERT])
    bloc = BeautifulSoup(corps['formulaire_html'] or '', 'html.parser')
    assert [a['href'] for a in bloc.select('[data-carte-confirmation] a')] == ['/biens/APV/modifier#mise-en-location']
    assert _etat_ecritures(db_test) == avant

def test_logement_offert_sans_javascript_garde_son_texte(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.cles_repartition import REFUS_LOGEMENT_OFFERT
    from tests.test_ir4b_ecran import _poster, _suivre
    from tests.test_ir4b_ecran_vide import _repondre
    semer_s_ir4b(db_test)
    semer_variante(db_test, 'APV')
    suite = _suivre(app_test, _repondre(app_test, 'APV', 'non_offert'))
    reponse = _poster(app_test, _geste_offre(suite, 'APV', ''), offre='offert')
    assert reponse.status_code == 200
    assert REFUS_LOGEMENT_OFFERT in ' '.join(_alertes(BeautifulSoup(_html(reponse), 'html.parser')))

@pytest.mark.parametrize('valeurs,attendu', [
    (['abc', '50'], "Ligne 1 : Le pourcentage « abc » n'est pas lisible."),
    (['50', '49'], "La somme des pourcentages fait 99,00 % : elle doit faire 100 %."),
])
def test_facture_repartie_refus_de_pourcentage_garde_son_texte(valeurs, attendu):
    """Documentation retirée de la version publique."""
    from db import factures_reparties
    lignes = [{'n': n, 'valeur': v} for n, v in enumerate(valeurs, start=1)]
    with pytest.raises(factures_reparties._Retour) as info:
        factures_reparties._poids_des_lignes({'cle': 'pourcentages'}, lignes)
    assert info.value.statut == 'refus' and info.value.message == attendu

@pytest.mark.parametrize('fichier,fonctions', [
    ('routes/fiscal.py', {'fiscal_2072_cle_charge', 'fiscal_2072_cles', 'fiscal_2072_cle', 'fiscal_2072_immeuble_offre'}),
    ('db/factures_reparties.py', {'_poids_des_lignes'}),
])
def test_aucun_texte_d_exception_dans_les_refus_de_repartition(fichier, fonctions):
    """Documentation retirée de la version publique."""
    assert _appels_str_de_l_exception(APP / fichier, fonctions) == []
