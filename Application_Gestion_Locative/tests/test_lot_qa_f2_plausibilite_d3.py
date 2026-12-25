"""Documentation retirée de la version publique."""
from __future__ import annotations

import pytest

def test_T1_date_iso_mois_impossible_bloquant():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    donnees = {'date_document': '2026-13-32'}
    alertes = valider_donnees_extraction(donnees)
    cibles = [a for a in alertes if a['champ_ia'] == 'date_document']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'
    assert cibles[0]['valeur_ia'] == '2026-13-32'
    assert cibles[0]['valeur_suggeree'] == ''

def test_T2_date_iso_30_fevrier_bloquant():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    donnees = {'date_document': '2026-02-30'}
    alertes = valider_donnees_extraction(donnees)
    cibles = [a for a in alertes if a['champ_ia'] == 'date_document']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'

def test_T3_date_fr_29_fevrier_annee_non_bissextile_bloquant():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    donnees = {'date_debut': '29/02/2027'}
    alertes = valider_donnees_extraction(donnees)
    cibles = [a for a in alertes if a['champ_ia'] == 'date_debut']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'

def test_T4_annee_1850_hors_bornes_calendaires_bloquant():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    donnees = {'date_debut': '1850-06-15'}
    alertes = valider_donnees_extraction(donnees)
    cibles = [a for a in alertes if a['champ_ia'] == 'date_debut']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'

def test_T5_annee_hors_bornes_via_champ_exercice():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    donnees = {'exercice_fin': '2150-12-31'}
    alertes = valider_donnees_extraction(donnees)
    cibles = [a for a in alertes if a['champ_ia'] == 'exercice_fin']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'

def test_T6_montant_negatif_sans_contexte_crediteur_bloquant():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    donnees = {'montant_eur': -1234.56, 'description': 'Facture travaux'}
    alertes = valider_donnees_extraction(donnees)
    cibles = [a for a in alertes if a['champ_ia'] == 'montant_eur']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'
    assert cibles[0]['valeur_suggeree'] == ''

def test_T7_anti_doublon_texte_crediteur_montant_negatif_deja_correct():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    donnees = {
        'montant_eur': -1234.56,
        'adresse_bien': 'Solde crediteur de -1234,56 EUR en votre faveur',
    }
    alertes = valider_donnees_extraction(donnees)
    assert alertes == [], f"Aucune alerte attendue, vu={alertes}"

def test_T8_temoin_date_bissextile_et_montant_positif_aucune_alerte():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    donnees = {'date_debut': '29/02/2028', 'montant_eur': 900.0}
    alertes = valider_donnees_extraction(donnees)
    assert alertes == [], f"Aucune alerte attendue, vu={alertes}"

def _resultat_avec_ecarts(type_document, ecarts_base):
    return {
        'type_document_selectionne': type_document,
        'verdict_local': 'correct',
        'ecarts_base': ecarts_base,
        'warnings_ia': [],
        'controles_complets': True,
    }

def test_T9_date_impossible_refuse_auto_acceptation(db_test):
    """Documentation retirée de la version publique."""
    from services.import_auto import decider_auto_acceptation, definir_mode_import
    from services.validations_metier import valider_donnees_extraction

    type_doc = 'Quittances de loyer'
    assert definir_mode_import(type_doc, 'auto') is True

    ecarts = valider_donnees_extraction({'date_document': '2026-13-32'})
    decision, motifs = decider_auto_acceptation(
        _resultat_avec_ecarts(type_doc, ecarts)
    )
    assert decision == 'preparer'
    assert motifs != []

def test_T10_montant_negatif_refuse_auto_acceptation(db_test):
    """Documentation retirée de la version publique."""
    from services.import_auto import decider_auto_acceptation, definir_mode_import
    from services.validations_metier import valider_donnees_extraction

    type_doc = 'Quittances de loyer'
    assert definir_mode_import(type_doc, 'auto') is True

    ecarts = valider_donnees_extraction({'montant_eur': -123456})
    decision, motifs = decider_auto_acceptation(
        _resultat_avec_ecarts(type_doc, ecarts)
    )
    assert decision == 'preparer'
    assert motifs != []

def test_T11_nominal_reste_auto_acceptable(db_test):
    """Documentation retirée de la version publique."""

    from services.import_auto import (
        decider_auto_acceptation, definir_mode_import, MOTIF_SCORE_INSUFFISANT,
    )
    from services.validations_metier import valider_donnees_extraction

    type_doc = 'Quittances de loyer'
    assert definir_mode_import(type_doc, 'auto') is True

    ecarts = valider_donnees_extraction(
        {'date_debut': '29/02/2028', 'montant_eur': 900.0}
    )
    assert ecarts == []
    decision, motifs = decider_auto_acceptation(
        _resultat_avec_ecarts(type_doc, ecarts)
    )
    assert decision == 'preparer'
    assert motifs == [MOTIF_SCORE_INSUFFISANT]

def test_T12_conversion_iso_ne_fabrique_plus_de_date_impossible():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import _parser_reponse_extraction_pure

    schema = {
        'champs': [
            {'nom': 'date_document', 'type_python': 'date', 'optionnel': False},
        ],
    }
    reponse = '{"date_document": "32/13/2026"}'
    resultat = _parser_reponse_extraction_pure(reponse, schema)
    assert resultat['date_document'] == '32/13/2026', (
        f"Attendu la valeur brute non normalisee, vu {resultat['date_document']!r}"
    )

    reponse_ok = '{"date_document": "15/06/2026"}'
    resultat_ok = _parser_reponse_extraction_pure(reponse_ok, schema)
    assert resultat_ok['date_document'] == '2026-06-15'
