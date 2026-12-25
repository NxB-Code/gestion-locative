"""Documentation retirée de la version publique."""
import io

from docx import Document

from services.generation_bail import (
    construire_contexte_bail,
    generer_docx_bail,
    valider_reglementaire_bail,
)

def _loc_minimal(**surcharges):
    """Documentation retirée de la version publique."""
    loc = {
        'id_locataire': 'A-TEST',
        'identite_complete': 'Martin Test',
        'id_bien_affecte': 'bien_test',
        'type_lot': 'Appartement',
        'regime_location': 'Vide',
        'date_entree_bail': '2023-11-06',
        'date_signature': '2023-11-06',
        'date_expiration_bail': '2026-11-05',
        'loyer_hc_bail': 85000,
        'charges_bail': 5000,
        'depot_garantie': 85000,
        'type_charges': 'Provision',
        'adresse_complete': '12 rue des Tests, 75000 Paris',
        'surface_m2': 42,
        'nb_pieces': 2,
        'annee_construction': 1998,
        'dpe_classe': 'D',
        'zone_tendue': 0,
        'charges_actuelles': 5000,
        'solde_report': 0,
        'garant_nom': '',
        'nom_societe': 'SCI Test',
        'forme_juridique': 'SCI',
        'representant_legal': 'Gérant Test',
    }
    loc.update(surcharges)
    return loc

def test_validation_sans_bien_ne_bloque_pas():
    assert valider_reglementaire_bail(None, {}, None) is None
    assert valider_reglementaire_bail('', {}, None) is None

def test_validation_dpe_manquant_bloque():
    erreur = valider_reglementaire_bail('bien_test', {'dpe_classe': 'D'}, None)
    assert erreur is not None
    assert 'DPE manquant' in erreur

def test_validation_classe_g_bloque():
    dpe = {'type_document': 'DPE', 'date_expiration': ''}
    erreur = valider_reglementaire_bail('bien_test', {'dpe_classe': 'G'}, dpe)
    assert erreur is not None
    assert 'DPE G' in erreur

def test_validation_dpe_expire_bloque():
    dpe = {'type_document': 'DPE', 'date_emission': '2019-01-01', 'date_expiration': '2020-01-01'}
    erreur = valider_reglementaire_bail('bien_test', {'dpe_classe': 'D'}, dpe,
                                        {'date_signature': '2026-09-27'})
    assert erreur is not None
    assert 'expiré' in erreur

def test_validation_dpe_valide_passe():
    dpe = {'type_document': 'DPE', 'date_emission': '2025-01-01', 'date_expiration': '2099-01-01'}
    assert valider_reglementaire_bail('bien_test', {'dpe_classe': 'D'}, dpe,
                                      {'date_signature': '2026-09-27'}) is None

def test_contexte_parking_neutralise_meuble_et_zone_tendue():

    ctx = construire_contexte_bail(_loc_minimal(
        type_lot='Parking', regime_location='Vide', zone_tendue=1,
        contexte_stationnement='autonome',
    ))
    assert ctx['is_parking'] is True
    assert ctx['meuble'] is False
    assert ctx['is_commercial'] is False
    assert ctx['zone_tendue'] is False

def test_contexte_parking_sans_contexte_n_est_pas_un_emplacement():
    """Documentation retirée de la version publique."""
    assert construire_contexte_bail(_loc_minimal(type_lot='Parking'))['is_parking'] is False

def test_contexte_commercial():
    ctx = construire_contexte_bail(_loc_minimal(regime_location='Commercial'))
    assert ctx['is_commercial'] is True
    assert ctx['meuble'] is False

def test_contexte_meuble_forfait_garant():
    ctx = construire_contexte_bail(_loc_minimal(
        regime_location='Meublé', type_charges='Forfait', garant_nom='Garant Test',
    ))
    assert ctx['meuble'] is True
    assert ctx['forfait'] is True
    assert ctx['has_garant'] is True

def test_generation_docx_sans_contexte_flask():
    """Documentation retirée de la version publique."""
    buf, filename = generer_docx_bail(
        _loc_minimal(), {'zone_tendue': 0}, 'A-TEST',
        base_url='', secret_key='cle-test',
    )
    assert filename == 'Bail_A-TEST_2023-11-06.docx'
    doc = Document(io.BytesIO(buf.getvalue()))
    texte = '\n'.join(p.text for p in doc.paragraphs)
    assert 'CONTRAT DE LOCATION' in texte
    assert 'loi n°89-462' in texte
    assert 'Article 1 — Parties au contrat' in texte

def test_generation_docx_parking_titre_specifique():
    buf, filename = generer_docx_bail(
        _loc_minimal(type_lot='Parking', contexte_stationnement='autonome'), {}, 'A-TEST',
        base_url='', secret_key='cle-test',
    )
    doc = Document(io.BytesIO(buf.getvalue()))
    texte = '\n'.join(p.text for p in doc.paragraphs)
    assert 'STATIONNEMENT' in texte
    assert filename.endswith('.docx')
