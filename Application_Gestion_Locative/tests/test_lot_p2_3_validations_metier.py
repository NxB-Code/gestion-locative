"""Documentation retirée de la version publique."""
from __future__ import annotations

import io
import sqlite3

import pytest

def test_T1_solde_crediteur_texte_et_montant_positif_alerte_bloquante():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    donnees = {
        'montant_eur': 85.2,
        'adresse_bien': 'Solde crediteur de 85,20 EUR en votre faveur',
    }
    alertes = valider_donnees_extraction(donnees)
    cibles = [a for a in alertes if a['champ_ia'] == 'montant_eur']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'
    assert cibles[0]['valeur_suggeree'] == '-85.2'

def test_T2_solde_crediteur_cas_passant_aucun_mot_clef():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    donnees = {'montant_eur': 900.0, 'locataire_nom': 'MARTIN Jean'}
    alertes = valider_donnees_extraction(donnees)
    assert not any(
        a['champ_ia'] == 'montant_eur' and 'crediteur' in a['message'].lower()
        for a in alertes
    )

def test_T3_solde_crediteur_deja_negatif_pas_d_alerte():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    donnees = {
        'montant_eur': -85.2,
        'adresse_bien': 'Solde crediteur de -85,20 EUR en votre faveur',
    }
    alertes = valider_donnees_extraction(donnees)
    assert alertes == [], f"Aucune alerte attendue, vu={alertes}"

def test_T4_solde_crediteur_mot_clef_sans_montant_positif_present():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    donnees = {'description': 'Courrier mentionnant un trop-percu eventuel'}
    alertes = valider_donnees_extraction(donnees)
    assert alertes == []

def test_T4b_lot_f1_verbe_avoir_isole_ne_declenche_plus():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    for texte in (
        "le bailleur reconnait avoir recu la somme de 900 euros",
        "pour en savoir plus, consultez votre espace",
        "apres avoir regle le solde du mois",
    ):
        alertes = valider_donnees_extraction(
            {'montant_eur': 900.0}, texte_source=texte,
        )
        assert alertes == [], (
            f"Aucune alerte crediteur attendue pour {texte!r}, vu={alertes}"
        )

def test_T4c_lot_f1_locutions_creditrices_declenchent():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    for texte in (
        "solde crediteur constate sur votre compte",
        "balance creditrice au 31/12",
        "excedent en votre faveur",
        "un trop-percu vous sera restitue",
        "votre avoir sera deduit de la prochaine echeance",
    ):
        alertes = valider_donnees_extraction(
            {'montant_eur': 85.2}, texte_source=texte,
        )
        cibles = [a for a in alertes if a['champ_ia'] == 'montant_eur']
        assert len(cibles) == 1, (
            f"Alerte crediteur attendue pour {texte!r}, vu={alertes}"
        )
        assert cibles[0]['severite'] == 'bloquant'
        assert cibles[0]['valeur_suggeree'] == '-85.2'

def test_T4d_lot_f1_message_honnete_sans_promesse_de_proximite():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    alertes = valider_donnees_extraction(
        {'montant_eur': 85.2}, texte_source="solde crediteur de 85,20 EUR",
    )
    assert len(alertes) == 1
    assert 'proximite' not in alertes[0]['message'].lower()
    assert 'proximité' not in alertes[0]['message'].lower()

def test_T5_periode_format_mm_aaaa_deja_canonique():
    """Documentation retirée de la version publique."""
    from services.validations_metier import normaliser_periode
    assert normaliser_periode('06/2025') == '06/2025'

def test_T6_periode_format_aaaa_mm_normalise_vers_mm_aaaa():
    """Documentation retirée de la version publique."""
    from services.validations_metier import normaliser_periode
    assert normaliser_periode('2025-06') == '06/2025'

def test_T7_periode_mois_francais_toutes_lettres():
    from services.validations_metier import normaliser_periode
    assert normaliser_periode('juin 2025') == '06/2025'
    assert normaliser_periode('Juin 2025') == '06/2025'
    assert normaliser_periode('Décembre 2025') == '12/2025'

def test_T8_periode_abreviation_francaise():
    from services.validations_metier import normaliser_periode
    assert normaliser_periode('juil. 2025') == '07/2025'

def test_T9_piege_abreviation_anglaise_Jun_2025():
    """Documentation retirée de la version publique."""
    from services.validations_metier import normaliser_periode
    assert normaliser_periode('Jun/2025') == '06/2025'
    assert normaliser_periode('jun 2025') == '06/2025'

def test_T9b_formats_supplementaires_lot_f1():
    """Documentation retirée de la version publique."""
    from services.validations_metier import normaliser_periode
    assert normaliser_periode('06.2025') == '06/2025'
    assert normaliser_periode('2025/06') == '06/2025'

def test_T10_periode_trimestre_conserve_format_canonique():
    from services.validations_metier import normaliser_periode
    assert normaliser_periode('T2/2025') == 'T2/2025'
    assert normaliser_periode('t2 2025') == 'T2/2025'

def test_T10b_trimestre_non_canonique_suggestion_lot_f1():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    alertes = valider_donnees_extraction({'periode': 't2 2025'})
    cibles = [a for a in alertes if a['champ_ia'] == 'periode']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'mineur'
    assert cibles[0]['valeur_suggeree'] == 'T2/2025'

    assert valider_donnees_extraction({'periode': 'T2/2025'}) == []

def test_T10c_periode_canonique_mm_aaaa_zero_alerte_zero_suggestion():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    assert valider_donnees_extraction({'periode': '06/2025'}) == []

def test_T10d_periode_debut_fin_dates_iso_routees_vers_plausibilite():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    assert valider_donnees_extraction(
        {'periode_debut': '2026-04-01', 'periode_fin': '2026-06-30'}
    ) == []

    alertes = valider_donnees_extraction({'periode_debut': '1850-01-01'})
    cibles = [a for a in alertes if a['champ_ia'] == 'periode_debut']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'

def test_T11_periode_illisible_retourne_none_et_genere_alerte():
    """Documentation retirée de la version publique."""
    from services.validations_metier import (
        normaliser_periode, valider_donnees_extraction,
    )
    assert normaliser_periode('bla bla incomprehensible') is None
    donnees = {'periode': 'bla bla incomprehensible'}
    alertes = valider_donnees_extraction(donnees)
    cibles = [a for a in alertes if a['champ_ia'] == 'periode']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'majeur'

def test_T11b_periode_reconnue_mais_non_canonique_suggestion_mineure():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    donnees = {'periode': 'juin 2025'}
    alertes = valider_donnees_extraction(donnees)
    cibles = [a for a in alertes if a['champ_ia'] == 'periode']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'mineur'
    assert cibles[0]['valeur_suggeree'] == '06/2025'

def test_T12_date_hors_plage_trop_ancienne():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    donnees = {'date_debut': '1850-01-01'}
    alertes = valider_donnees_extraction(donnees)
    cibles = [a for a in alertes if a['champ_ia'] == 'date_debut']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'

def test_T13_date_plausible_aucune_alerte():
    from services.validations_metier import valider_donnees_extraction
    donnees = {'date_debut': '2024-06-15'}
    alertes = valider_donnees_extraction(donnees)
    assert not any(a['champ_ia'] == 'date_debut' for a in alertes)

def test_T14_classe_energie_valide_aucune_alerte():
    from services.validations_metier import valider_donnees_extraction
    donnees = {'classe_energie': 'D', 'classe_ges': 'E'}
    alertes = valider_donnees_extraction(donnees)
    assert alertes == []

def test_T15_classe_energie_invalide_alerte():
    from services.validations_metier import valider_donnees_extraction
    donnees = {'classe_energie': 'Z'}
    alertes = valider_donnees_extraction(donnees)
    cibles = [a for a in alertes if a['champ_ia'] == 'classe_energie']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'majeur'

def test_T16_montant_nul_alerte_montant_negatif_desormais_bloquant():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    d_nul = {'montant_eur': 0}
    alertes_nul = valider_donnees_extraction(d_nul)
    assert len(alertes_nul) == 1
    assert alertes_nul[0]['severite'] == 'majeur'

    d_neg = {'montant_eur': -42.0}
    alertes_neg = valider_donnees_extraction(d_neg)
    assert len(alertes_neg) == 1
    assert alertes_neg[0]['severite'] == 'bloquant'

def test_T16b_montant_au_dessus_du_seuil_alerte():
    from services.validations_metier import valider_donnees_extraction
    donnees = {'loyer_hc_eur': 999999.0}
    alertes = valider_donnees_extraction(donnees)
    cibles = [a for a in alertes if a['champ_ia'] == 'loyer_hc_eur']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'majeur'

def test_T17_siren_valide_forme_fictive_900():
    """Documentation retirée de la version publique."""
    from services.validations_metier import (
        valider_checksum_siren, valider_donnees_extraction,
    )

    base = '90000000'
    siren_valide = next(
        base + str(d) for d in range(10) if valider_checksum_siren(base + str(d))
    )
    assert valider_checksum_siren(siren_valide) is True
    alertes = valider_donnees_extraction({'siren': siren_valide})
    assert alertes == []

def test_T18_siren_invalide_alerte_bloquante():
    from services.validations_metier import (
        valider_checksum_siren, valider_donnees_extraction,
    )
    base = '90000000'
    siren_invalide = next(
        base + str(d) for d in range(10)
        if not valider_checksum_siren(base + str(d))
    )
    assert valider_checksum_siren(siren_invalide) is False
    alertes = valider_donnees_extraction({'siren': siren_invalide})
    cibles = [a for a in alertes if a['champ_ia'] == 'siren']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'

def test_T19_iban_valide_fictif_cle_calculee():
    """Documentation retirée de la version publique."""
    from services.validations_metier import (
        valider_checksum_iban, valider_donnees_extraction,
    )
    iban_valide = 'FR7699999000011234567890152'
    assert valider_checksum_iban(iban_valide) is True
    alertes = valider_donnees_extraction({'iban': iban_valide})
    assert alertes == []

def test_T20_iban_invalide_cle_fausse_alerte_bloquante():
    from services.validations_metier import valider_donnees_extraction
    iban_invalide = 'FR7699999000011234567890153'
    alertes = valider_donnees_extraction({'iban': iban_invalide})
    cibles = [a for a in alertes if a['champ_ia'] == 'iban']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'

def test_T20c_iban_mod97_valide_mais_cle_rib_incoherente_bloquant():
    """Documentation retirée de la version publique."""
    from services.validations_metier import (
        valider_checksum_iban, valider_cle_rib_francaise,
        valider_donnees_extraction,
    )
    iban_adversarial = 'FR7599998000010000000000707'
    assert valider_checksum_iban(iban_adversarial) is True
    assert valider_cle_rib_francaise(iban_adversarial) is False
    alertes = valider_donnees_extraction({'iban': iban_adversarial})
    cibles = [a for a in alertes if a['champ_ia'] == 'iban']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'
    assert 'clé RIB' in cibles[0]['message']

def test_T20d_cle_rib_lettres_compte_exemple_officiel():
    """Documentation retirée de la version publique."""
    from services.validations_metier import (
        valider_cle_rib_francaise, valider_donnees_extraction,
    )
    iban_officiel = 'FR1420041010050500013M02606'
    assert valider_cle_rib_francaise(iban_officiel) is True
    assert valider_donnees_extraction({'iban': iban_officiel}) == []

    assert valider_cle_rib_francaise('FR14 2004 1010 0505 0001 3M02 606') is True

def test_T20e_iban_etranger_valide_alerte_majeure_jamais_auto():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    alertes = valider_donnees_extraction({'iban': 'DE89370400440532013000'})
    cibles = [a for a in alertes if a['champ_ia'] == 'iban']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'majeur'
    assert 'non français' in cibles[0]['message']

def test_T20f_cle_rib_hors_perimetre_et_defensif():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_cle_rib_francaise
    assert valider_cle_rib_francaise('DE89370400440532013000') is True
    assert valider_cle_rib_francaise('FR76999990') is False
    assert valider_cle_rib_francaise(None) is True
    assert valider_cle_rib_francaise('') is True

    assert valider_cle_rib_francaise('FR76A0004000010000000000136') is False

    assert valider_cle_rib_francaise('FR76²0004000010000000000136') is False
    assert valider_cle_rib_francaise('FR76٢0004000010000000000136') is False

def test_T20g_iban_fr_tronque_mod97_valide_bloquant_partout():
    """Documentation retirée de la version publique."""
    from services.validations_metier import (
        valider_checksum_iban, valider_cle_rib_francaise,
        valider_donnees_extraction,
    )
    iban_tronque = 'FR789999900001123456789018'
    assert len(iban_tronque.replace(' ', '')) == 26
    assert valider_checksum_iban(iban_tronque) is True
    assert valider_cle_rib_francaise(iban_tronque) is False
    alertes = valider_donnees_extraction({'iban': iban_tronque})
    cibles = [a for a in alertes if a['champ_ia'] == 'iban']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'
    assert 'longueur' in cibles[0]['message']

def test_T20h_iban_monegasque_double_serrure_et_revue_humaine():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction

    alertes = valider_donnees_extraction({'iban': 'MC5899999000011234567890152'})
    cibles = [a for a in alertes if a['champ_ia'] == 'iban']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'majeur'
    assert 'monégasque' in cibles[0]['message']
    assert 'vérifiées' in cibles[0]['message']

    alertes = valider_donnees_extraction({'iban': 'MC3199999000011234567890735'})
    cibles = [a for a in alertes if a['champ_ia'] == 'iban']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'

def test_T20b_siret_valide_et_invalide():
    from services.validations_metier import (
        valider_checksum_siret, valider_donnees_extraction,
    )
    base = '9000000000000'
    siret_valide = next(
        base + str(d) for d in range(10) if valider_checksum_siret(base + str(d))
    )
    assert valider_checksum_siret(siret_valide) is True
    assert valider_donnees_extraction({'siret': siret_valide}) == []

    siret_invalide = next(
        base + str(d) for d in range(10)
        if not valider_checksum_siret(base + str(d))
    )
    alertes = valider_donnees_extraction({'siret': siret_invalide})
    cibles = [a for a in alertes if a['champ_ia'] == 'siret']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'

def test_T21_defensif_donnees_vides_ou_none():
    from services.validations_metier import (
        valider_donnees_extraction, comporte_alerte_bloquante,
    )
    assert valider_donnees_extraction(None) == []
    assert valider_donnees_extraction({}) == []
    assert comporte_alerte_bloquante([]) is False
    assert comporte_alerte_bloquante(None) is False

def test_T22_cas_combine_plusieurs_regles_simultanement():
    """Documentation retirée de la version publique."""
    from services.validations_metier import (
        valider_donnees_extraction, comporte_alerte_bloquante,
    )

    donnees = {
        'montant_eur': 120.0,
        'periode': 'Xyz/2025',
        'siren': '111111111',
        'description': 'Trop-percu constate suite a regularisation',
    }
    alertes = valider_donnees_extraction(donnees)
    champs = {a['champ_ia'] for a in alertes}
    assert 'montant_eur' in champs
    assert 'periode' in champs
    assert 'siren' in champs
    assert comporte_alerte_bloquante(alertes) is True

@pytest.fixture
def client_validations_metier(db_test):
    import app as app_module
    app_module.app.config['TESTING'] = True
    app_module.app.config['WTF_CSRF_ENABLED'] = False
    app_module.app.config['SECRET_KEY'] = 'test-validations-metier'
    return app_module.app.test_client()

def _mock_pure_decompte_crediteur(chemin, type_sel, modele=None, timeout=20):
    """Documentation retirée de la version publique."""
    return {
        'statut': 'ok', 'erreur': None,
        'type_document_selectionne': type_sel,
        'type_resolu_schema': type_sel,
        'donnees': {
            'annee_document': 2024,
            'montant_eur': 85.2,
            'adresse_bien': 'Residence Test — solde crediteur en votre faveur',
            'syndic_nom': 'Cabinet Test',
        },
        'duree_ms': 3000,
        'score_confiance': None,
        'timeout_depasse': False,
        'verdict_local': 'correct',
        'details_validation': {
            'champs_obligatoires_total': 2,
            'champs_obligatoires_presents': 2,
            'champs_mal_types': [],
            'champs_manquants': [],
        },
        'runtime_utilise': 'ollama',
        'modele_utilise': 'qwen3-vl:4b-instruct',
        'longueur_prompt': 300,
        'timeout_configure_s': 20,
    }

def test_T23_route_analyser_remonte_alerte_metier_bloquante_session(
    client_validations_metier, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_pure_decompte_crediteur,
    )

    pdf = b'%PDF-1.4\n%fake\n%%EOF\n'
    data = {
        'type_document_selectionne': 'Décompte de charges définitif',
        'origine': 'global',
        'fichier': (io.BytesIO(pdf), 'Decompte_test.pdf'),
    }
    r = client_validations_metier.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )
    assert r.status_code in (302, 303)
    with client_validations_metier.session_transaction() as sess:
        cle = next(
            (k for k in sess.keys() if k.startswith('import_ia_')), None,
        )
        assert cle is not None
        payload = sess[cle]
        ecarts_base = payload.get('ecarts_base') or []
        alertes_metier = [
            e for e in ecarts_base if e.get('categorie') == 'validation_metier'
        ]
        assert alertes_metier, (
            f"Une alerte validation_metier doit etre remontee, "
            f"vu ecarts_base={ecarts_base}"
        )
        assert payload.get('comporte_ecart_bloquant') is True

        warnings_metier = [
            w for w in (payload.get('warnings_ia') or [])
            if w.get('categorie') == 'validation_metier'
        ]
        assert warnings_metier

def test_T24_sauvegarder_refuse_si_alerte_metier_bloquante_non_acquittee(
    client_validations_metier, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_pure_decompte_crediteur,
    )

    pdf = b'%PDF-1.4\n%fake\n%%EOF\n'
    data = {
        'type_document_selectionne': 'Décompte de charges définitif',
        'origine': 'global',
        'fichier': (io.BytesIO(pdf), 'Decompte_test.pdf'),
    }
    r = client_validations_metier.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )
    location = r.headers.get('Location', '')
    id_session = location.rsplit('/', 1)[-1]

    r2 = client_validations_metier.get(
        f'/documents/importer/preview/{id_session}', follow_redirects=False,
    )
    corps = r2.data.decode('utf-8', errors='ignore')
    assert 'bandeauEcartsBaseIA' in corps
    assert 'confirme_ecarts_bloquants' in corps

    r3 = client_validations_metier.post(
        '/documents/importer/sauvegarder',
        data={
            'id_session': id_session,
            'type_document': 'decompte_charges',

        },
        follow_redirects=False,
    )
    _assert_preview_reponse(r3, id_session)

    conn = sqlite3.connect(client_validations_metier.application.config.get(
        'TESTING_DB_PATH', ''
    ) or _db_path_actif())
    try:
        cur = conn.execute(
            "SELECT COUNT(*) FROM documents WHERE id_document LIKE 'DOC-%'"
        )
        assert cur.fetchone()[0] == 0
    finally:
        conn.close()

def _db_path_actif():
    import db.core as db_core
    return db_core.DB_PATH

def test_T25_solde_crediteur_texte_source_seul_alerte_cas_debloque_par_lot():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction
    donnees = {
        'montant_eur': 85.2,
        'locataire_nom': 'MARTIN Jean',
    }
    texte_source = (
        "Decompte de charges definitif - exercice 2024.\n"
        "Solde crediteur de 85,20 EUR en votre faveur."
    )

    alertes_sans = valider_donnees_extraction(donnees)
    assert not any(a['champ_ia'] == 'montant_eur' for a in alertes_sans)

    alertes_avec = valider_donnees_extraction(
        donnees, texte_source=texte_source,
    )
    cibles = [a for a in alertes_avec if a['champ_ia'] == 'montant_eur']
    assert len(cibles) == 1
    assert cibles[0]['severite'] == 'bloquant'
    assert cibles[0]['valeur_suggeree'] == '-85.2'

def _mock_pure_credit_texte_natif_seul(chemin, type_sel, modele=None, timeout=20):
    """Documentation retirée de la version publique."""
    return {
        'statut': 'ok', 'erreur': None,
        'type_document_selectionne': type_sel,
        'type_resolu_schema': type_sel,
        'donnees': {
            'annee_document': 2024,
            'montant_eur': 85.2,
            'syndic_nom': 'Cabinet Test',
        },
        'duree_ms': 3000,
        'score_confiance': None,
        'timeout_depasse': False,
        'verdict_local': 'correct',
        'details_validation': {
            'champs_obligatoires_total': 2,
            'champs_obligatoires_presents': 2,
            'champs_mal_types': [],
            'champs_manquants': [],
        },
        'runtime_utilise': 'ollama',
        'modele_utilise': 'qwen3-vl:4b-instruct',
        'longueur_prompt': 300,
        'timeout_configure_s': 20,
        'texte_natif': (
            "Decompte de charges definitif - exercice 2024.\n"
            "Solde crediteur de 85,20 EUR en votre faveur."
        ),
    }

def test_T25b_route_texte_natif_seul_alerte_bout_en_bout(
    client_validations_metier, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_pure_credit_texte_natif_seul,
    )

    pdf = b'%PDF-1.4\n%fake\n%%EOF\n'
    data = {
        'type_document_selectionne': 'Décompte de charges définitif',
        'origine': 'global',
        'fichier': (io.BytesIO(pdf), 'Decompte_texte_natif.pdf'),
    }
    r = client_validations_metier.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )
    assert r.status_code in (302, 303)
    with client_validations_metier.session_transaction() as sess:
        cle = next(
            (k for k in sess.keys() if k.startswith('import_ia_')), None,
        )
        assert cle is not None
        payload = sess[cle]
        ecarts_base = payload.get('ecarts_base') or []
        alertes_metier = [
            e for e in ecarts_base if e.get('categorie') == 'validation_metier'
        ]
        assert alertes_metier, (
            "Une alerte validation_metier doit etre remontee depuis "
            f"texte_natif seul, vu ecarts_base={ecarts_base}"
        )
        assert payload.get('comporte_ecart_bloquant') is True

def _mock_pure_scan_texte_natif_vide(chemin, type_sel, modele=None, timeout=20):
    """Documentation retirée de la version publique."""
    return {
        'statut': 'ok', 'erreur': None,
        'type_document_selectionne': type_sel,
        'type_resolu_schema': type_sel,
        'donnees': {
            'annee_document': 2024,
            'montant_eur': 85.2,
            'syndic_nom': 'Cabinet Test',
        },
        'duree_ms': 3000,
        'score_confiance': None,
        'timeout_depasse': False,
        'verdict_local': 'correct',
        'details_validation': {
            'champs_obligatoires_total': 2,
            'champs_obligatoires_presents': 2,
            'champs_mal_types': [],
            'champs_manquants': [],
        },
        'runtime_utilise': 'ollama',
        'modele_utilise': 'qwen3-vl:4b-instruct',
        'longueur_prompt': 300,
        'timeout_configure_s': 20,
        'texte_natif': '',
    }

def test_T26_route_document_scanne_texte_natif_vide_comportement_inchange(
    client_validations_metier, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_pure_scan_texte_natif_vide,
    )

    pdf = b'%PDF-1.4\n%fake\n%%EOF\n'
    data = {
        'type_document_selectionne': 'Décompte de charges définitif',
        'origine': 'global',
        'fichier': (io.BytesIO(pdf), 'Decompte_scan.pdf'),
    }
    r = client_validations_metier.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )
    assert r.status_code in (302, 303)
    with client_validations_metier.session_transaction() as sess:
        cle = next(
            (k for k in sess.keys() if k.startswith('import_ia_')), None,
        )
        assert cle is not None
        payload = sess[cle]
        ecarts_base = payload.get('ecarts_base') or []
        alertes_metier = [
            e for e in ecarts_base if e.get('categorie') == 'validation_metier'
        ]
        assert alertes_metier == [], (
            "Aucune alerte validation_metier attendue (scan sans texte "
            f"natif ni mot-clef ailleurs), vu={alertes_metier}"
        )
        assert payload.get('comporte_ecart_bloquant') is False

def _mock_pure_texte_volumineux_motclef_au_milieu(
    chemin, type_sel, modele=None, timeout=20,
):
    """Documentation retirée de la version publique."""
    texte = (
        'x' * 8000
        + " Solde crediteur de 85,20 EUR en votre faveur. "
        + 'x' * 8000
    )
    return {
        'statut': 'ok', 'erreur': None,
        'type_document_selectionne': type_sel,
        'type_resolu_schema': type_sel,
        'donnees': {
            'annee_document': 2024,
            'montant_eur': 85.2,
            'syndic_nom': 'Cabinet Test',
        },
        'duree_ms': 3000,
        'score_confiance': None,
        'timeout_depasse': False,
        'verdict_local': 'correct',
        'details_validation': {
            'champs_obligatoires_total': 2,
            'champs_obligatoires_presents': 2,
            'champs_mal_types': [],
            'champs_manquants': [],
        },
        'runtime_utilise': 'ollama',
        'modele_utilise': 'qwen3-vl:4b-instruct',
        'longueur_prompt': 300,
        'timeout_configure_s': 20,
        'texte_natif': texte,
    }

def test_T27_route_texte_source_volumineux_scanne_integralement(
    client_validations_metier, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_pure_texte_volumineux_motclef_au_milieu,
    )

    pdf = b'%PDF-1.4\n%fake\n%%EOF\n'
    data = {
        'type_document_selectionne': 'Décompte de charges définitif',
        'origine': 'global',
        'fichier': (io.BytesIO(pdf), 'Decompte_volumineux.pdf'),
    }
    r = client_validations_metier.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )
    assert r.status_code in (302, 303)
    with client_validations_metier.session_transaction() as sess:
        cle = next(
            (k for k in sess.keys() if k.startswith('import_ia_')), None,
        )
        assert cle is not None
        payload = sess[cle]
        ecarts_base = payload.get('ecarts_base') or []
        alertes_metier = [
            e for e in ecarts_base if e.get('categorie') == 'validation_metier'
        ]
        assert alertes_metier, (
            "Le mot-clef au MILIEU du texte doit desormais etre detecte "
            f"(texte integral, Lot Fixes D3 F-06), vu={ecarts_base}"
        )
        assert payload.get('comporte_ecart_bloquant') is True

def _mock_pure_motclef_fin_de_decompte_9000(
    chemin, type_sel, modele=None, timeout=20,
):
    """Documentation retirée de la version publique."""
    texte = 'x' * 9000 + " Solde crediteur de 85,20 EUR en votre faveur."
    return {
        'statut': 'ok', 'erreur': None,
        'type_document_selectionne': type_sel,
        'type_resolu_schema': type_sel,
        'donnees': {
            'annee_document': 2024,
            'montant_eur': 85.2,
            'syndic_nom': 'Cabinet Test',
        },
        'duree_ms': 3000,
        'score_confiance': None,
        'timeout_depasse': False,
        'verdict_local': 'correct',
        'details_validation': {
            'champs_obligatoires_total': 2,
            'champs_obligatoires_presents': 2,
            'champs_mal_types': [],
            'champs_manquants': [],
        },
        'runtime_utilise': 'ollama',
        'modele_utilise': 'qwen3-vl:4b-instruct',
        'longueur_prompt': 300,
        'timeout_configure_s': 20,
        'texte_natif': texte,
    }

def test_T27b_lot_f1_motclef_a_9000_chars_en_fin_de_document_detecte(
    client_validations_metier, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_pure_motclef_fin_de_decompte_9000,
    )

    pdf = b'%PDF-1.4\n%fake\n%%EOF\n'
    data = {
        'type_document_selectionne': 'Décompte de charges définitif',
        'origine': 'global',
        'fichier': (io.BytesIO(pdf), 'Decompte_fin_9000.pdf'),
    }
    r = client_validations_metier.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )
    assert r.status_code in (302, 303)
    with client_validations_metier.session_transaction() as sess:
        cle = next(
            (k for k in sess.keys() if k.startswith('import_ia_')), None,
        )
        assert cle is not None
        payload = sess[cle]
        ecarts_base = payload.get('ecarts_base') or []
        alertes_metier = [
            e for e in ecarts_base if e.get('categorie') == 'validation_metier'
        ]
        assert alertes_metier, (
            "Le mot-clef en fin de document (9000 chars) doit desormais "
            f"etre detecte (fenetre debut+fin), vu ecarts_base={ecarts_base}"
        )
        assert payload.get('comporte_ecart_bloquant') is True

def _assert_preview_reponse(response, id_session, etat='confirmation'):
    """Documentation retirée de la version publique."""
    from bs4 import BeautifulSoup
    from urllib.parse import urlsplit
    assert response.status_code == 200
    form = BeautifulSoup(response.text, 'html.parser').select_one(
        f'form[data-carte-formulaire="import-sauvegarde-{id_session}"]')
    assert form is not None
    assert form['data-carte-etat-saisie'] == etat
    assert form.select_one('[name=id_session]')['value'] == id_session
    assert urlsplit(form['action']).path == '/documents/importer/sauvegarder'
    assert f'/documents/importer/preview/{id_session}/fichier' in response.text
