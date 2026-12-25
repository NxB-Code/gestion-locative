"""Documentation retirée de la version publique."""
import pytest

import db.frais_avances as frais
import db.paye_par_locataire as paye
from tests.test_fonc1b_a2bis_7c3b3_une_page import (  # noqa: F401  (fixtures)
    _cocher, _loc, _pages, _pdf, _texte, _url, moteur_pdf, semis)
from tests.test_paye_par_locataire_une_page import NOTE, UNE

NATURE = 'Remplacement du bip de garage perdu, fourniture et programmation'.ljust(80, 'x')

@pytest.fixture
def frais_au_plus_charge(monkeypatch):
    def du_document(id_locataire, mois):
        lignes = [{'nature': 'Clé de cave', 'mois': '2025-12', 'date_paiement': '', 'montant': 2310},
                  {'nature': NATURE, 'mois': mois, 'date_paiement': '', 'montant': 4530}]
        return frais.frais_du_mois(lignes, mois)
    monkeypatch.setattr(frais, 'frais_du_document', du_document)

@pytest.mark.parametrize('avec_b', [False, True], ids=['a_seul', 'a_et_b'])
@pytest.mark.parametrize('qr', ['0', '1'], ids=['qr_decoche', 'qr_coche'])
@pytest.mark.parametrize('document', ('quittance_mensuelle', 'recu_mensuel', 'avis'))
def test_les_frais_au_plus_charge_tiennent_sur_une_page(app_test, moteur_pdf, semis, frais_au_plus_charge, monkeypatch,  # noqa: F811
                                                        document, qr, avec_b):
    if avec_b:
        monkeypatch.setattr(paye, 'deductions_de_la_periode', lambda *_, **__: [(112345, NOTE)])
    _cocher(qr)
    if document == 'avis':
        url = f"/avis/{_loc('habitation', 'recu_mensuel')}/pdf?mois=2026-06"
    else:
        url = _url(document, 'habitation', True)
    octets, html = _pdf(app_test, moteur_pdf, url)
    texte = _texte(html)
    assert frais.RUBRIQUE_DOCUMENT in texte and texte.count(NATURE) == 1
    assert ('Frais avancés restant dus : 68,40' in texte) is (document != 'avis')
    assert texte.count(_texte(UNE)) == int(avec_b)
    assert _pages(octets) == 1
