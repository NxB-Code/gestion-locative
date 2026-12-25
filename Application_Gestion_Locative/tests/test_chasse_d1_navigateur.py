"""Documentation retirée de la version publique."""
from urllib.parse import urlsplit

import pytest

pytest.importorskip('playwright.sync_api')

from tests.test_chasse_d1_ajout_rattachements import _liens, _sql, parc  # noqa: E402,F401
from tests.test_document_case_navigateur import FORME, _envoyer, _ouvrir  # noqa: E402
from tests.test_ir4b_navigateur import page_2072  # noqa: E402,F401
from tests.test_vc01_concurrence import browser  # noqa: E402,F401

def test_navigateur_ajout_depuis_la_fiche_d_un_bien(parc, db_test, page_2072):  # noqa: F811
    page, origine = page_2072
    _ouvrir(page, origine + '/documents/ajouter?type_entite=bien&id_entite=B1')
    assert page.is_checked(f'{FORME} #bienLie_B1')
    page.check(f'{FORME} #locLie_L1')
    assert page.is_checked(f'{FORME} #bienLie_B1')
    page.select_option(f'{FORME} [name=type_document]', 'Autre')
    assert _envoyer(page) == 200
    page.wait_for_url(lambda adresse: urlsplit(adresse).path != '/documents/ajouter', timeout=60000)
    ident = _sql(db_test, "SELECT id_document FROM documents")[0][0]
    assert _liens(db_test, ident) == (['B1'], ['L1'])

def test_navigateur_bien_sans_societe_depuis_sa_fiche(parc, db_test, page_2072):  # noqa: F811
    """Documentation retirée de la version publique."""
    page, origine = page_2072
    _ouvrir(page, origine + '/documents/ajouter?type_entite=bien&id_entite=B9')
    assert page.is_checked(f'{FORME} #bienLie_B9')
    page.select_option(f'{FORME} [name=type_document]', 'Autre')
    assert _envoyer(page) == 200
    page.wait_for_url(lambda adresse: urlsplit(adresse).path != '/documents/ajouter', timeout=60000)
    ident = _sql(db_test, "SELECT id_document FROM documents")[0][0]
    assert _liens(db_test, ident) == (['B9'], [])
