"""Documentation retirée de la version publique."""
import html
import re

import pytest

CAS = [(50505, '50,51'), (105, '0,11')]

def _document():
    return {
        'code': 'quittance', 'libelle': 'Quittance', 'titre': 'QUITTANCE DE LOYER',
        'appele': 56200, 'paye': 56200, 'recu': 56200, 'reste_loyer': 0, 'versement_ouverture': 0,
        'mention_imputation': '', 'remises': [], 'remboursements': [], 'solde_compte': 0, 'statut': 'Soldé',
        'libelle_provisions': 'Provision pour charges', 'identifiant_fiscal_local': '',
        'bilan': {'solde_anterieur': 0, 'periode': 56200, 'total': 56200, 'regle': 56200, 'net': 0}, 'reprise_depuis': '',
        'solde_anterieur': 0, 'regularisations': [],
    }

PHRASE_F1_V4 = "TVA non calculée sur ce document : les sommes ci-dessus ne comprennent pas la TVA de ce loyer."

CAS_RENDU = [('fige', 50505, 5051, '50,51'), ('fige', 105, 11, '0,11'), ('f1xv4', 50505, None, None), ('sans_doc_tva', 50505, None, None)]
IDS_RENDU = ['fige_5051', 'fige_11', 'f1xv4_phrase', 'ancien_declencheur_mort']

def _doc_tva(cas, loyer, tva_figee):
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_echeance import TAXE, ContexteTVA, confrontation_tva, contexte_document_tva, tva_du_flux
    from db.fiscal.tva_etat_bien import ETAT_TAXE
    if cas == 'sans_doc_tva':
        return None
    flux = {'loyer_hc_appele': loyer, 'charges_appelees': 3400,
            'taux_tva_pdm': 1000 if cas == 'fige' else None, 'tva_appelee': tva_figee if cas == 'fige' else 0}
    figee = tva_du_flux(flux)
    contexte = ContexteTVA(etat=ETAT_TAXE, motif=None, nature='ht', taux_pdm=1000, carte='IS', statut=TAXE, adresse='Adresse fictive A')
    confrontation = confrontation_tva(figee, contexte, loyer, 3400, 0, 'quittance', regularisees='oui', impots=0)
    return contexte_document_tva(figee, confrontation, 'SCI Exemple')

def _verifier_rendu(texte, cas, tva):
    corps = texte[texte.find('TVA'):texte.find('TVA') + 60]
    if cas == 'fige':
        assert re.search(rf'TVA 10 % {tva} €(?!\d)', texte), 'ligne TVA rendue : ' + corps
    elif cas == 'f1xv4':
        assert PHRASE_F1_V4 in texte, 'phrase absente : ' + corps
        assert 'TVA 10' not in texte and 'Loyer HT' not in texte and 'Loyer TTC' not in texte, corps
    else:
        assert 'TVA 10' not in texte and 'Loyer HT' not in texte and PHRASE_F1_V4 not in texte, corps

def _flux(loyer, doc_tva=None):
    document = _document()
    if doc_tva is not None:
        document['doc_tva'] = doc_tva
    return {
        'id_transaction': 'Q-2026-03-12', 'id_locataire': 12, 'mois_facturation': '2026-03',
        'numero_quittance': 'Q-2026-03-12', 'date_encaissement': '2026-03-09',
        'loyer_hc_appele': loyer, 'charges_appelees': 3400,
        'nom_societe': 'SCI Exemple', 'forme_juridique': 'Société civile immobilière', 'capital_social': 100000,
        'adresse_siege': "1 rue de l'Exemple, 99999 Ville-Exemple", 'rcs': '', 'greffe': 'Exempleville',
        'representant_legal': 'M. A.B.', 'siret': '99999999999999',
        'identite_complete': 'Mme C.D.', 'email_contact': 'locataire@example.invalid',
        'adresse_complete': '2 rue du Modèle, 99999 Ville-Exemple', 'type_lot': 'Appartement',
        'regime_location': 'Meublé', 'surface_m2': 42, 'dpe_classe': 'D', 'zone_tendue': 1,
        'irl_date_revision': '2026-01-01', 'irl_valeur': 102.11, 'irl_trimestre': 'T3 2025',
        'type_activite_lmnp': 'LMNP', 'taux_tva': 10.0,
        'document_paiement': document,
    }

def _texte_gabarit(app_test, gabarit, loyer, doc_tva=None):
    from flask import render_template
    app = app_test.application if hasattr(app_test, 'application') else app_test
    with app.test_request_context():
        sortie = render_template(gabarit, t=_flux(loyer, doc_tva), today='10/03/2026', qr_base64=None, code_verification='')
    sans_balises = re.sub(r'<[^>]+>', ' ', html.unescape(sortie))
    return re.sub(r'\s+', ' ', sans_balises)

@pytest.mark.parametrize('cas, loyer, tva_figee, tva', CAS_RENDU, ids=IDS_RENDU)
def test_quittance_pdf_imprime_la_tva_de_la_source_unique(app_test, cas, loyer, tva_figee, tva):
    texte = _texte_gabarit(app_test, 'quittance_pdf.html', loyer, _doc_tva(cas, loyer, tva_figee))
    _verifier_rendu(texte, cas, tva)

@pytest.mark.parametrize('cas, loyer, tva_figee, tva', CAS_RENDU, ids=IDS_RENDU)
def test_apercu_de_la_quittance_imprime_la_tva_de_la_source_unique(app_test, cas, loyer, tva_figee, tva):
    texte = _texte_gabarit(app_test, 'quittance_apercu.html', loyer, _doc_tva(cas, loyer, tva_figee))
    _verifier_rendu(texte, cas, tva)

@pytest.mark.parametrize('loyer, tva', CAS)
def test_avis_d_echeance_calcule_la_tva_de_la_source_unique(loyer, tva, db_test):

    from routes.locatif import avis
    from tests.test_tvaloy_l2a1_periode import LOC, _semer_fictif
    figee = int(tva.replace(',', ''))
    _semer_fictif(db_test, {'2026-01': (1000, figee)}, loyer_appele=loyer)
    montants = avis._calculer_montants_avis({'id_locataire': LOC}, '2026-01')
    assert montants['tva_centimes'] == figee
    assert montants['loyer_ttc'] == loyer + figee
