"""Documentation retirée de la version publique."""
import pytest

import db.paye_par_locataire as paye
from db.quittances_presentation import montant_signe_fr
from tests.test_fonc1b_a2bis_7c3b3_une_page import (  # noqa: F401  (fixtures)
    DOCUMENTS, _cocher, _loc, _pages, _pdf, _texte, _url, moteur_pdf, semis)

NOTE = 'Remplacement du mécanisme de chasse, fournitures et déplacement du plombier'.ljust(paye.NOTES_MAX, 'x')
UNE = f'Dont {montant_signe_fr(112345)} réglés par une dépense que vous avez payée pour le bailleur : {NOTE}.'
TROIS = (f'Dont {montant_signe_fr(337035)} réglés par des dépenses que vous avez payées pour le bailleur : '
         f'{NOTE} ({montant_signe_fr(112345)}) ; {NOTE} ({montant_signe_fr(112345)}) ; {NOTE} ({montant_signe_fr(112345)}).')

@pytest.fixture
def phrases_au_plus_long(monkeypatch):
    monkeypatch.setattr(paye, 'deductions_de_la_periode',
                        lambda id_locataire, mois=None, annee=None, trimestre=None: [(112345, NOTE)] * (3 if trimestre else 1))

@pytest.mark.parametrize('qr', ['0', '1'], ids=['qr_decoche', 'qr_coche'])
@pytest.mark.parametrize('document', (*DOCUMENTS, 'avis'))
def test_la_phrase_la_plus_longue_tient_sur_une_page(app_test, moteur_pdf, semis, phrases_au_plus_long, document, qr):  # noqa: F811
    _cocher(qr)
    if document == 'avis':
        url = f"/avis/{_loc('habitation', 'recu_mensuel')}/pdf?mois=2026-06"
    else:
        url = _url(document, 'habitation', True)
    octets, html = _pdf(app_test, moteur_pdf, url)
    assert len(NOTE) == paye.NOTES_MAX
    assert _texte(html).count(_texte(TROIS if 'trimestriel' in document else UNE)) == 1
    assert _pages(octets) == 1
