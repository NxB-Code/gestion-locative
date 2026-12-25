"""Documentation retirée de la version publique."""
import sqlite3

import pytest

pytest.importorskip('playwright.sync_api')

from tests.test_ir4b_navigateur import page_2072  # noqa: E402,F401  (serveur local et page, sans rien de propre à la 2072)
from tests.test_vc01_concurrence import browser  # noqa: E402,F401

SOCIETE = 'CHV2-NP'
FORME = 'form[data-nav-formulaire]:has(#siren)'
VALEURS = ('000000001', '00000000000001', 'FR00000000001', 'RCS Fictif', 100000)
AVIS = 'Pas attendu pour cette forme : à vérifier.'

def _semer(db, forme, valeurs=VALEURS):
    c = sqlite3.connect(db)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, siren, siret, num_tva, rcs, "
              "capital_social, date_cloture_exercice, archive) VALUES (?, 'Fictive V2', 'IR', ?, ?, ?, ?, ?, ?, '31/12', 0)",
              (SOCIETE, forme) + valeurs)
    c.commit()
    c.close()

def _lu(db):
    c = sqlite3.connect(db)
    try:
        return c.execute("SELECT forme_juridique, siren, siret, num_tva, rcs, capital_social FROM societes "
                         "WHERE id_societe = ?", (SOCIETE,)).fetchone()
    finally:
        c.close()

def _ouvrir(page, origine):
    page.goto(f'{origine}/societes/{SOCIETE}/modifier', wait_until='networkidle')
    page.evaluate("() => document.querySelectorAll('details').forEach(d => { d.open = true; })")

def _enregistrer(page):
    with page.expect_response(lambda r: r.request.method == 'POST' and '/societes/' in r.url, timeout=60000) as attendue:
        page.click(f'{FORME} button[type=submit]')
    assert attendue.value.status == 200

def test_navigateur_nom_propre_ouverte_puis_enregistree_garde_les_cinq_valeurs(db_test, app_test, page_2072):  # noqa: F811
    page, origine = page_2072
    _semer(db_test, 'Nom propre')
    _ouvrir(page, origine)
    for champ in ('siren', 'siret', 'num_tva', 'rcs', 'capital_social'):
        assert page.is_visible(f'#{champ}'), champ
    assert AVIS in page.inner_text('#bloc-rcs') and AVIS in page.inner_text('#bloc-capital')
    _enregistrer(page)
    assert _lu(db_test) == ('Nom propre',) + VALEURS

@pytest.mark.parametrize('forme', ['Nom propre', 'Indivision'])
def test_navigateur_passage_depuis_sci_rien_n_est_efface(db_test, app_test, page_2072, forme):  # noqa: F811
    page, origine = page_2072
    _semer(db_test, 'SCI')
    _ouvrir(page, origine)
    page.select_option(f'{FORME} select[name=forme_juridique]', forme)
    assert AVIS in page.inner_text('#bloc-rcs') and page.input_value('#rcs') == 'RCS Fictif'
    assert AVIS in page.inner_text('#bloc-capital') and page.input_value('#capital_social') == '1000.00'
    _enregistrer(page)
    assert _lu(db_test) == (forme,) + VALEURS

def test_navigateur_un_bloc_vide_se_masque(db_test, app_test, page_2072):  # noqa: F811
    page, origine = page_2072
    _semer(db_test, 'Nom propre', ('000000001', '00000000000001', 'FR00000000001', '', 0))
    _ouvrir(page, origine)
    assert not page.is_visible('#rcs') and not page.is_visible('#capital_social')
    assert page.is_visible('#siren') and page.input_value('#siren') == '000000001'
