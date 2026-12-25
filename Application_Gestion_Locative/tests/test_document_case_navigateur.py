"""Documentation retirée de la version publique."""
from urllib.parse import urlsplit

import pytest

pytest.importorskip('playwright.sync_api')

from db.documents import TYPES_DOCS_ARTISAN  # noqa: E402
from tests.test_d1_anti_doublon_factures import _doc, nb  # noqa: E402
from tests.test_ir4b_navigateur import page_2072  # noqa: E402,F401  (serveur local et page, sans rien de propre à la 2072)
from tests.test_moteur_ir_unique import _sql  # noqa: E402
from tests.test_vc01_concurrence import browser  # noqa: E402,F401

FORME = 'form[data-form-document]'
CASE = f'{FORME} input[name=autre_piece_ok]'
TYPE = next(t for t in TYPES_DOCS_ARTISAN if 'acture' in t)

def _ouvrir(page, url):
    page.goto(url, wait_until='networkidle')
    page.evaluate("() => document.querySelectorAll('.accordion-collapse').forEach(s => s.classList.add('show'))")

def _envoyer(page):
    with page.expect_response(lambda r: r.request.method == 'POST' and '/documents/' in r.url, timeout=60000) as attendue:
        page.click(f'{FORME} button[type=submit]')
    return attendue.value.status

def _case_puis_enregistrer(page, chemin):
    page.wait_for_selector(CASE, state='visible', timeout=15000)
    assert not page.is_checked(CASE)
    page.check(CASE)
    assert _envoyer(page) == 200
    page.wait_for_url(lambda adresse: urlsplit(adresse).path != chemin, timeout=60000)

def test_navigateur_second_artisan_au_meme_numero_avec_son_fichier(app_test, db_test, page_2072):  # noqa: F811

    page, origine = page_2072
    assert app_test.post('/documents/ajouter', data=_doc(type_document=TYPE)).status_code == 302
    _ouvrir(page, origine + '/documents/ajouter')
    page.select_option(f'{FORME} [name=type_document]', TYPE)
    page.fill(f'{FORME} [name=numero_piece]', 'FA-0012')
    page.fill(f'{FORME} [name=montant_euros]', '1280.00')
    page.set_input_files(f'{FORME} [name=fichier]', {'name': 'facture.pdf', 'mimeType': 'application/pdf',
                                                     'buffer': b'%PDF-1.4 facture fictive'})
    assert _envoyer(page) == 422
    assert nb(db_test, 'documents') == 1
    _case_puis_enregistrer(page, '/documents/ajouter')
    lignes = _sql(db_test, "SELECT chemin_fichier FROM documents WHERE montant_cents = 128000")
    assert nb(db_test, 'documents') == 2 and len(lignes) == 1 and lignes[0][0]

def test_navigateur_numero_corrige_sur_celui_d_un_autre_document(app_test, db_test, page_2072):  # noqa: F811

    page, origine = page_2072
    for numero in ('FA-0012', 'FA-0013'):
        assert app_test.post('/documents/ajouter', data=_doc(type_document=TYPE, numero_piece=numero)).status_code == 302
    ident = _sql(db_test, "SELECT id_document FROM documents WHERE numero_piece = 'FA-0013'")[0][0]
    chemin = f'/documents/{ident}/modifier'
    _ouvrir(page, origine + chemin)
    page.fill(f'{FORME} [name=numero_piece]', 'FA-0012')
    assert _envoyer(page) == 422
    lu = "SELECT numero_piece FROM documents WHERE id_document = ?"
    assert _sql(db_test, lu, (ident,)) == [('FA-0013',)]
    _case_puis_enregistrer(page, chemin)
    assert _sql(db_test, lu, (ident,)) == [('FA-0012',)]
