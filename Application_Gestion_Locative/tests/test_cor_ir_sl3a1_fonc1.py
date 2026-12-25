# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import json
import re

from bs4 import BeautifulSoup

from tests.ec1a_outils import sql
from tests.test_c1h2a_constats_225 import ANNEE, SOC, _page_2072, semis  # noqa: F401  (le semis du lot des constats)

NOM = 'Jean d\'Arc "le Grand"'

def test_la_confirmation_d_un_constat_garde_l_apostrophe_et_le_guillemet_du_libelle(app_test, semis):
    sql(semis, "UPDATE locataires SET identite_complete = ? WHERE id_locataire = 'L2'", (NOM,))
    soupe = BeautifulSoup(_page_2072(app_test), 'html.parser')
    (form,) = soupe.select('form[data-testid="fiscal-2072-constat-ligne"][data-cle="depart:L2"]')
    appel = re.fullmatch(r"return confirm\((.*)\)", form['onsubmit'])
    assert appel, form['onsubmit']
    phrase = json.loads(appel.group(1))
    assert phrase == f'Valider Départ de {NOM} en ligne 225 pour le montant saisi ?'

def test_la_confirmation_ne_coupe_pas_l_attribut_html(app_test, semis):
    """Documentation retirée de la version publique."""
    sql(semis, "UPDATE locataires SET identite_complete = ? WHERE id_locataire = 'L2'", (NOM,))
    page = _page_2072(app_test)
    debut = page.index('data-cle="depart:L2"')
    fin = page.index('>', page.index('onsubmit=', debut))
    attribut = page[page.index('onsubmit=', debut):fin]
    assert attribut.startswith("onsubmit='return confirm(") and attribut.endswith(")'")
    assert "Jean d'Arc" not in attribut and '"le Grand"' not in attribut
