# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3

import pytest

from db.fiscal.tva_echeance import PIED_TVA_PAS_FACTURE, SIGNAL_IR_ASSUJETTIE, TEXTE_AVIS_BLOQUE, TEXTE_BLOQUE_FORFAIT_TTC, TEXTE_TVA_ILLISIBLE
from db.quittances_presentation import MESSAGE_DOCUMENT_TAUX_INVALIDE
from db.quittances_tva import TEXTE_SOCIETE_INTROUVABLE
from tests.test_tvaloy_l2a1_periode import LOC, _habitation_non_declaree, _semer_fictif, renseigner_bail_regularise
from tests.test_tvaloy_l2a2b_envoi import _flashes, _semer_illisible, _semer_texte_b, sans_propagation  # noqa: F401  (fixture)

MOIS = '2026-01'
URL = f'/avis/{LOC}?mois={MOIS}'
URL_PDF = f'/avis/{LOC}/pdf?mois={MOIS}'

def _sql(db, requete, params=()):
    c = sqlite3.connect(db)
    c.execute(requete, params)
    c.commit()
    c.close()

def _texte(corps):
    sans = html_lib.unescape(re.sub(r'<[^>]+>', ' ', corps))
    return re.sub(r'\s+', ' ', sans.replace('\xa0', ' ').replace(' ', ' '))

def _apres(texte, libelle):
    """Documentation retirée de la version publique."""
    m = re.search(re.escape(libelle) + r' (-?\d[\d ]*,\d{2}) €', texte)
    assert m, (libelle, texte[:1500])
    return m.group(1)

@pytest.fixture
def pdf_capture(monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    from routes.locatif import avis
    saisi = {}
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'faux')
    monkeypatch.setattr(avis, 'generer_pdf_depuis_template', lambda gabarit, contexte, nom, **options: (saisi.update(gabarit=gabarit, contexte=contexte) or ('PDF', 200)))
    return saisi

def _page(app_test, url):
    reponse = app_test.get(url)
    assert reponse.status_code != 500, reponse.status_code
    return reponse.status_code, _texte(reponse.get_data(as_text=True))

def _pdf(app_test, saisi, url=URL_PDF):
    """Documentation retirée de la version publique."""
    reponse = app_test.get(url)
    assert reponse.status_code != 500, reponse.status_code
    if not saisi:
        return reponse.status_code, _texte(reponse.get_data(as_text=True))
    from flask import render_template
    with app_test.application.test_request_context():
        corps = render_template(saisi['gabarit'], **saisi['contexte'])
    return reponse.status_code, _texte(corps)

def _verifier_cas_typique(texte, tva='61,24', taux='10 %', ht='612,37', ttc='673,61'):
    assert _apres(texte, 'Loyer HT') == ht
    assert _apres(texte, f'TVA {taux}') == tva
    assert _apres(texte, 'Loyer TTC') == ttc
    assert _apres(texte, 'Provision pour charges, hors TVA') == '80,00'
    assert texte.count(PIED_TVA_PAS_FACTURE) == 1
    assert 'TVA collect' not in texte and "Ce document n'est pas une facture." not in texte

def test_apercu_lit_le_fige_du_flux(app_test, db_test):
    _semer_fictif(db_test, {MOIS: (1000, 6124)})
    code, texte = _page(app_test, URL)
    assert code == 200
    _verifier_cas_typique(texte)

def test_pdf_lit_le_fige_du_flux(app_test, db_test, pdf_capture):
    from database import set_parametre
    from tests.test_fonc1b_a2bis_7c1_qr import TEXTE_SCAN
    _semer_fictif(db_test, {MOIS: (1000, 6124)})
    set_parametre('quittance_qr', '1', 'soc_l2a1')
    code, texte = _pdf(app_test, pdf_capture)
    assert code == 200 and pdf_capture['gabarit'] == 'avis_apercu.html'
    _verifier_cas_typique(texte)
    assert 'Code de vérification' in texte and TEXTE_SCAN in texte

def test_montants_de_la_fonction(db_test):
    from routes.locatif.avis import _calculer_montants_avis
    _semer_fictif(db_test, {MOIS: (1000, 6124)})
    m = _calculer_montants_avis({'id_locataire': LOC}, MOIS)
    assert (m['loyer_ht'], m['tva_centimes'], m['loyer_ttc'], m['charges']) == (61237, 6124, 67361, 8000)
    assert m['total'] == 0
    assert m['refus'] is None

def test_la_ligne_de_facture_masque_le_qr(app_test, db_test, pdf_capture, monkeypatch):
    import db.avis_tva as module
    monkeypatch.setattr(module, 'factures_du_document', lambda conn, ids: [{'numero': 'F-001', 'date': '05/01/2026'}])
    from database import set_parametre
    from flask import render_template
    from tests.test_fonc1b_a2bis_7c1_qr import TEXTE_SCAN
    _semer_fictif(db_test, {MOIS: (1000, 6124)})
    set_parametre('quittance_qr', '1', 'soc_l2a1')
    _code, texte = _pdf(app_test, pdf_capture)
    with app_test.application.test_request_context():
        corps = render_template(pdf_capture['gabarit'], **pdf_capture['contexte'])
    assert 'Facture n° F-001 du 05/01/2026, émise par SCI Fictive L2a.' in texte
    assert 'data:image/png;base64,' not in corps and 'Code de vérification' not in texte and TEXTE_SCAN not in texte

def test_t4_societe_non_concernee_avec_un_taux_saisi(app_test, db_test):
    from routes.locatif.avis import _calculer_montants_avis
    _semer_fictif(db_test, {MOIS: None})
    _sql(db_test, "UPDATE societes SET regime_fiscal = 'IR' WHERE id_societe = 'soc_l2a1'")
    code, texte = _page(app_test, URL)
    assert code == 200 and SIGNAL_IR_ASSUJETTIE in texte
    assert 'Loyer HT' not in texte and 'Loyer TTC' not in texte and PIED_TVA_PAS_FACTURE not in texte
    assert _calculer_montants_avis({'id_locataire': LOC}, MOIS)['tva_centimes'] is None

def test_t5_type_d_activite_vide_la_tva_est_imprimee(app_test, db_test):
    _semer_fictif(db_test, {MOIS: (1000, 6124)})
    _sql(db_test, "UPDATE biens SET type_activite_lmnp = '' WHERE id_bien = 'bien_l2a1'")
    _code, texte = _page(app_test, URL)
    _verifier_cas_typique(texte)

def test_t5_type_d_activite_saisi_societe_non_concernee_aucune_tva(app_test, db_test):
    _semer_fictif(db_test, {MOIS: None})
    _sql(db_test, "UPDATE societes SET regime_fiscal = 'IR', assujetti_tva = 0 WHERE id_societe = 'soc_l2a1'")
    _sql(db_test, "UPDATE biens SET type_activite_lmnp = 'para_hotellerie' WHERE id_bien = 'bien_l2a1'")
    _code, texte = _page(app_test, URL)
    assert 'Loyer HT' not in texte and PIED_TVA_PAS_FACTURE not in texte and 'Avis bloqué' not in texte

@pytest.mark.parametrize('pdm, taux_fiche, tva_figee, libelle, tva, ttc', [(550, 5.5, 3368, '5,5 %', '33,68', '646,05'),
                                                                           (210, 2.1, 1286, '2,1 %', '12,86', '625,23')], ids=['5_5', '2_1'])
def test_t13_taux_fractionnaires(app_test, db_test, pdm, taux_fiche, tva_figee, libelle, tva, ttc):
    _semer_fictif(db_test, {MOIS: (pdm, tva_figee)})
    _sql(db_test, "UPDATE biens SET taux_tva = ? WHERE id_bien = 'bien_l2a1'", (taux_fiche,))
    _code, texte = _page(app_test, URL)
    assert _apres(texte, f'TVA {libelle}') == tva and _apres(texte, 'Loyer TTC') == ttc and _apres(texte, 'Loyer HT') == '612,37'

def test_t13_taux_invalide_en_base_avis_non_edite(app_test, db_test, pdm=None):
    _semer_fictif(db_test, {MOIS: (1000, 6124)})
    _sql(db_test, "UPDATE biens SET taux_tva = 150 WHERE id_bien = 'bien_l2a1'")
    reponse = app_test.get(URL)
    assert reponse.status_code == 302, reponse.status_code
    assert MESSAGE_DOCUMENT_TAUX_INVALIDE in _flashes(app_test)

def test_t13_taux_invalide_pdf_non_edite(app_test, db_test, pdf_capture):
    _semer_fictif(db_test, {MOIS: (1000, 6124)})
    _sql(db_test, "UPDATE biens SET taux_tva = 150 WHERE id_bien = 'bien_l2a1'")
    reponse = app_test.get(URL_PDF)
    assert reponse.status_code == 302 and not pdf_capture, reponse.status_code
    assert MESSAGE_DOCUMENT_TAUX_INVALIDE in _flashes(app_test)

def test_flux_non_fige_d_un_bien_taxe_avis_bloque(app_test, db_test, pdf_capture):
    _semer_fictif(db_test, {MOIS: None})
    renseigner_bail_regularise(db_test)
    attendu = TEXTE_AVIS_BLOQUE.format(adresse='1 rue Fictive, Ville', appele='692,37 €')
    code, texte = _page(app_test, URL)
    assert code == 200 and attendu in texte
    assert 'Loyer HT' not in texte and 'Détail de l' not in texte
    code_pdf, _ = _pdf(app_test, pdf_capture)
    assert code_pdf == 409 and not pdf_capture

def test_texte_b_apercu_message_seul_pdf_409(app_test, db_test, pdf_capture):
    _semer_texte_b(db_test)
    code, texte = _page(app_test, URL)
    assert code == 200 and TEXTE_BLOQUE_FORFAIT_TTC in texte
    assert 'Détail de l' not in texte and '61,24' not in texte
    code_pdf, texte_pdf = _pdf(app_test, pdf_capture)
    assert code_pdf == 409 and not pdf_capture and TEXTE_BLOQUE_FORFAIT_TTC in texte_pdf

def test_tva_illisible_message_sans_montant_jamais_500(app_test, db_test, sans_propagation, pdf_capture):
    _semer_illisible(db_test)
    code, texte = _page(app_test, URL)
    assert code == 200
    assert TEXTE_TVA_ILLISIBLE.format(mois='Janvier 2026', identite='Preneur Fictif') in texte
    assert '61,24' not in texte and 'Loyer HT' not in texte
    code_pdf, _ = _pdf(app_test, pdf_capture)
    assert code_pdf == 409 and not pdf_capture

def test_societe_introuvable_refus_visible(app_test, db_test, pdf_capture):
    _semer_fictif(db_test, {MOIS: (1000, 6124)})
    _sql(db_test, "UPDATE societes SET nom_societe = '' WHERE id_societe = 'soc_l2a1'")
    code, texte = _page(app_test, URL)
    assert code == 200 and TEXTE_SOCIETE_INTROUVABLE in texte and 'Loyer HT' not in texte
    code_pdf, _ = _pdf(app_test, pdf_capture)
    assert code_pdf == 409 and not pdf_capture

@pytest.mark.parametrize('regime', ['Vide', 'Meublé'])
def test_temoin_habitation_jamais_bloquee(app_test, db_test, pdf_capture, regime):
    _habitation_non_declaree(db_test, regime)
    code, texte = _page(app_test, URL)
    assert code == 200 and 'Provision pour charges' in texte
    assert 'Avis bloqué' not in texte and 'Loyer HT' not in texte and PIED_TVA_PAS_FACTURE not in texte
    code_pdf, texte_pdf = _pdf(app_test, pdf_capture)
    assert code_pdf == 200 and 'Provision pour charges' in texte_pdf and PIED_TVA_PAS_FACTURE not in texte_pdf
