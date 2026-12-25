# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import html
from datetime import date, timedelta

import pytest

from tests.test_tvaloy_l2a1_periode import LOC, _semer_fictif, renseigner_bail_regularise

TX = f"Q-2026-03-{LOC}"
TVA_MOIS = 6124
CLES_TVA = {'echeance_tva', 'confrontation_tva', 'doc_tva', 'texte_facture', 'pied_pas_facture', 'blocage_forfait'}

def _semer(db, client, ecart):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    _semer_fictif(db)
    renseigner_bail_regularise(db)
    jour = (date.today() + timedelta(days=ecart)).isoformat()
    with get_db_context() as conn:
        detail = conn.execute("SELECT id, montant_paye FROM flux_paiements_details WHERE id_transaction = ?", (TX,)).fetchone()
    rep = client.post(f"/flux/{TX}/paiement/{detail['id']}/corriger",
                      data={'montant': f"{detail['montant_paye'] / 100:.2f}", 'date_paiement': jour})
    assert rep.status_code == 302, rep.status_code
    with get_db_context() as conn:
        lue = conn.execute("SELECT date_paiement FROM flux_paiements_details WHERE id = ?", (detail['id'],)).fetchone()[0]
    assert str(lue)[:10] == jour
    with client.session_transaction() as session:
        session.pop('_flashes', None)
    return jour

def _avertis(client):
    with client.session_transaction() as session:
        return html.unescape(' | '.join(m for _c, m in session.pop('_flashes', [])))

@pytest.mark.parametrize('ecart', [0, 1], ids=['aujourd_hui', 'demain'])
def test_quittance_du_mois_porte_la_marque_et_la_tva(app_test, db_test, ecart):
    from db.loyers import get_document_paiement_flux
    from db.entites import get_transaction
    jour = _semer(db_test, app_test, ecart)
    document = get_document_paiement_flux(get_transaction(TX))
    assert 'versement_futur' in document and CLES_TVA <= set(document), sorted(document)
    assert document['versement_futur'] == (jour if ecart else None)
    assert document['echeance_tva'].tva == TVA_MOIS and document['doc_tva']['refus'] is None

@pytest.mark.parametrize('ecart', [0, 1], ids=['aujourd_hui', 'demain'])
def test_quittance_du_trimestre_porte_la_marque_et_la_tva(app_test, db_test, ecart):
    from db.loyers import get_quittance_trimestrielle
    jour = _semer(db_test, app_test, ecart)
    _loc, donnees = get_quittance_trimestrielle(LOC, 2026, 1)
    assert donnees['document']['versement_futur'] == (jour if ecart else None)
    assert donnees['doc_tva'] is not None and donnees['doc_tva']['refus'] is None

@pytest.mark.parametrize('url', [f"/quittances/{TX}", f"/quittances/trimestrielle/{LOC}?annee=2026&trimestre=1"],
                         ids=['mois', 'trimestre'])
def test_bail_taxe_paye_demain_refuse(app_test, db_test, url):
    from db.point_de_reprise import message_versement_futur
    demain = _semer(db_test, app_test, 1)
    assert app_test.get(url).status_code == 302
    assert message_versement_futur(demain) in _avertis(app_test)

@pytest.mark.parametrize('url, tva', [(f"/quittances/{TX}", '61,24'),
                                      (f"/quittances/trimestrielle/{LOC}?annee=2026&trimestre=1", '183,72')],
                         ids=['mois', 'trimestre'])
def test_bail_taxe_paye_aujourd_hui_la_quittance_montre_la_tva(app_test, db_test, url, tva):
    _semer(db_test, app_test, 0)
    rep = app_test.get(url)
    assert rep.status_code == 200
    page = html.unescape(rep.get_data(as_text=True)).replace('\u202f', ' ').replace('\xa0', ' ')
    assert tva in page
