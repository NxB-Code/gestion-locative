"""Documentation retirée de la version publique."""
import json
import sqlite3

import pytest

from db.operations import journaliser_action_auto, enregistrer_action, get_journal_audit, compter_journal_audit




def _inserer_societe(conn, id_societe='SOC_R05'):
    conn.execute(
        """INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive)
           VALUES (?, 'Societe Test R05', 'SCI', 'IR', 0)""",
        (id_societe,),
    )


def _inserer_bien_locataire_flux(conn, id_societe='SOC_R05', id_locataire='LOC_R05',
                                  nom='Julien Martin', mois='2026-03', total_appele=55000):
    conn.execute(
        """INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive)
           VALUES (?, ?, '12 rue des Lilas', 40, 0)""",
        (f"BIEN_{id_locataire}", id_societe),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte, statut_locataire, archive)
           VALUES (?, ?, ?, 'Actif', 0)""",
        (id_locataire, nom, f"BIEN_{id_locataire}"),
    )
    id_transaction = f"FLUX_{id_locataire}_{mois}"
    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, total_appele,
                total_encaisse_reel, statut_paiement, rapproche)
           VALUES (?, ?, ?, ?, ?, 'En attente', 0)""",
        (id_transaction, mois, id_locataire, total_appele, total_appele),
    )
    return id_transaction




def test_journaliser_action_auto_ecrit_est_automatique_1(db_test):
    """Documentation retirée de la version publique."""
    id_action = journaliser_action_auto(
        'rapprochement_auto', 'flux', entite_id='FLUX_TEST',
        description="Rapprochement automatique : paiement de 550,00 € reçu le 10/06 "
                    "rapproché avec le loyer de juin de Julien Martin.",
        id_societe='SOC_R05', resultat='Rapproché', lien_url='/flux/FLUX_TEST/modifier',
    )
    assert id_action is not None

    entries = get_journal_audit(entite_id='FLUX_TEST')
    assert len(entries) == 1
    entree = entries[0]
    assert entree['est_automatique'] == 1
    assert entree['id_societe'] == 'SOC_R05'
    assert entree['description']
    assert 'Julien Martin' in entree['description']

    assert 'rapprochement_auto_passe' not in entree['description']


def test_journaliser_action_auto_stocke_resultat_et_lien_en_json(db_test):
    """Documentation retirée de la version publique."""
    journaliser_action_auto(
        'rapprochement_auto', 'flux', entite_id='FLUX_JSON',
        description="Rapprochement automatique de test.",
        id_societe='SOC_R05', resultat='Rapproché (approx)',
        lien_url='/flux/FLUX_JSON/modifier', detail='passe=tolerant_montant',
    )
    entree = get_journal_audit(entite_id='FLUX_JSON')[0]
    donnees = json.loads(entree['detail_apres'])
    assert donnees['resultat'] == 'Rapproché (approx)'
    assert donnees['lien_url'] == '/flux/FLUX_JSON/modifier'
    assert donnees['detail'] == 'passe=tolerant_montant'


def test_journaliser_action_auto_id_societe_none_si_non_fourni(db_test):
    """Documentation retirée de la version publique."""
    journaliser_action_auto(
        'backup_auto', 'systeme', description="Sauvegarde automatique effectuée.",
    )
    entree = get_journal_audit(entite_type='systeme', type_action='backup_auto')[0]
    assert entree['id_societe'] is None


def test_journaliser_action_auto_n_interrompt_jamais_l_appelant(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.operations as ops

    def _get_db_context_qui_explose(*a, **k):
        raise RuntimeError("panne simulée du journal")

    monkeypatch.setattr(ops, 'get_db_context', _get_db_context_qui_explose)
    resultat = journaliser_action_auto('rapprochement_auto', 'flux', entite_id='X',
                                       description="Test panne.")
    assert resultat is None




def test_enregistrer_action_sans_nouveaux_parametres_reste_manuelle(db_test):
    """Documentation retirée de la version publique."""
    enregistrer_action('modification', 'locataire', entite_id='LOC_HIST',
                       description="Modification manuelle historique.")
    entree = get_journal_audit(entite_id='LOC_HIST')[0]
    assert entree['est_automatique'] == 0
    assert entree['id_societe'] is None




def test_filtre_est_automatique_isole_les_actions_auto(db_test):
    enregistrer_action('modification', 'locataire', entite_id='MANUEL_1',
                       description="Action manuelle.")
    journaliser_action_auto('rapprochement_auto', 'flux', entite_id='AUTO_1',
                            description="Action automatique.", id_societe='SOC_R05')

    auto_seulement = get_journal_audit(est_automatique=True)
    assert len(auto_seulement) == 1
    assert auto_seulement[0]['entite_id'] == 'AUTO_1'

    manuel_seulement = get_journal_audit(est_automatique=False)
    assert len(manuel_seulement) == 1
    assert manuel_seulement[0]['entite_id'] == 'MANUEL_1'

    assert compter_journal_audit(est_automatique=True) == 1
    assert compter_journal_audit(est_automatique=False) == 1


def test_filtre_id_societe_sur_journal_automatique(db_test):
    journaliser_action_auto('rapprochement_auto', 'flux', entite_id='AUTO_SOC_A',
                            description="Action société A.", id_societe='SOC_A')
    journaliser_action_auto('rapprochement_auto', 'flux', entite_id='AUTO_SOC_B',
                            description="Action société B.", id_societe='SOC_B')

    soc_a = get_journal_audit(est_automatique=True, id_societe='SOC_A')
    assert len(soc_a) == 1
    assert soc_a[0]['entite_id'] == 'AUTO_SOC_A'



    soc_inconnue = get_journal_audit(est_automatique=True, id_societe='SOC_INCONNUE')
    assert soc_inconnue == []




def test_journaliser_rapprochements_auto_une_entree_par_ligne(app_test, db_test):
    """Documentation retirée de la version publique."""
    from routes.rapprochement import _journaliser_rapprochements_auto

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn)
    _inserer_bien_locataire_flux(conn, id_locataire='LOC_A', nom='Julien Martin',
                                 mois='2026-03', total_appele=55000)
    _inserer_bien_locataire_flux(conn, id_locataire='LOC_B', nom='Camille Petit',
                                 mois='2026-03', total_appele=60000)
    conn.commit()
    conn.close()

    resultat_rappro = {
        'details': [
            {'id_ligne': 'RB_1', 'id_transaction': 'FLUX_LOC_A_2026-03', 'passe': 'exact',
             'statut': 'Rapproché', 'score': 100, 'montant_centimes': 55000,
             'date_operation': '2026-03-05', 'cible_libelle': 'Julien Martin'},
            {'id_ligne': 'RB_2', 'id_transaction': 'FLUX_LOC_B_2026-03', 'passe': 'tolerant_montant',
             'statut': 'Rapproché (approx)', 'score': 70, 'montant_centimes': 59850,
             'date_operation': '2026-03-06', 'cible_libelle': 'Camille Petit'},
        ],
    }
    with app_test.application.test_request_context('/'):
        nb = _journaliser_rapprochements_auto(resultat_rappro, 'SOC_R05')
    assert nb == 2

    entries = get_journal_audit(est_automatique=True, id_societe='SOC_R05')
    assert len(entries) == 2
    descriptions = [e['description'] for e in entries]
    assert any('Julien Martin' in d for d in descriptions)
    assert any('Camille Petit' in d for d in descriptions)


    assert all('tolerant_montant' not in d and 'rapprochement_auto_passe' not in d
               for d in descriptions)


def test_journaliser_rapprochements_auto_lien_vers_le_flux(app_test, db_test):
    """Documentation retirée de la version publique."""
    from routes.rapprochement import _journaliser_rapprochements_auto

    resultat_rappro = {
        'details': [
            {'id_ligne': 'RB_3', 'id_transaction': 'FLUX_LIEN_TEST', 'passe': 'exact',
             'statut': 'Rapproché', 'score': 100, 'montant_centimes': 50000,
             'date_operation': '2026-03-05', 'cible_libelle': 'Julien Martin'},
        ],
    }
    with app_test.application.test_request_context('/'):
        _journaliser_rapprochements_auto(resultat_rappro, 'SOC_R05')
        from flask import url_for
        lien_attendu = url_for('flux.flux_modifier', id_transaction='FLUX_LIEN_TEST')

    entree = get_journal_audit(entite_id='FLUX_LIEN_TEST')[0]
    donnees = json.loads(entree['detail_apres'])
    assert donnees['lien_url'] == lien_attendu


def test_journaliser_rapprochements_auto_passe_depenses_sans_erreur(app_test, db_test):
    """Documentation retirée de la version publique."""
    from routes.rapprochement import _journaliser_rapprochements_auto

    resultat_rappro = {
        'details': [
            {'id_ligne': 'RB_4', 'id_transaction': 'DEP_1', 'passe': 'depenses',
             'statut': 'Rapproché', 'score': 60, 'montant_centimes': 12000,
             'date_operation': '2026-03-07', 'cible_libelle': 'Facture entretien'},
        ],
    }
    with app_test.application.test_request_context('/'):
        nb = _journaliser_rapprochements_auto(resultat_rappro, 'SOC_R05')
    assert nb == 1
    entree = get_journal_audit(entite_id='DEP_1')[0]
    assert entree['entite_type'] == 'depense'
    assert entree['est_automatique'] == 1


def test_journaliser_rapprochements_auto_aucune_ligne_ne_cree_rien(app_test, db_test):
    """Documentation retirée de la version publique."""
    from routes.rapprochement import _journaliser_rapprochements_auto

    with app_test.application.test_request_context('/'):
        nb = _journaliser_rapprochements_auto({'details': []}, 'SOC_R05')
    assert nb == 0
    assert get_journal_audit(est_automatique=True, id_societe='SOC_R05') == []


def test_journaliser_rapprochements_auto_resultat_none_ne_crashe_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    from routes.rapprochement import _journaliser_rapprochements_auto

    with app_test.application.test_request_context('/'):
        nb = _journaliser_rapprochements_auto(None, 'SOC_R05')
    assert nb == 0




def test_route_journal_automatique_affiche_uniquement_les_actions_auto(app_test, db_test):
    enregistrer_action('modification', 'locataire', entite_id='MANUEL_ROUTE',
                       description="Action manuelle qui ne doit pas apparaître.")
    journaliser_action_auto('rapprochement_auto', 'flux', entite_id='AUTO_ROUTE',
                            description="Rapprochement automatique visible.",
                            id_societe='SOC_R05')

    resp = app_test.get('/journal/automatique')
    assert resp.status_code == 200
    page = resp.get_data(as_text=True)
    assert "Rapprochement automatique visible" in page
    assert "Action manuelle qui ne doit pas apparaître" not in page


def test_route_journal_automatique_filtre_societe_recharge_page(app_test, db_test):
    """Documentation retirée de la version publique."""
    journaliser_action_auto('rapprochement_auto', 'flux', entite_id='AUTO_SOC_X',
                            description="Action de la société X.", id_societe='SOC_X')

    resp_soc_x = app_test.get('/journal/automatique?id_societe=SOC_X')
    assert resp_soc_x.status_code == 200
    assert "Action de la société X" in resp_soc_x.get_data(as_text=True)

    resp_soc_vide = app_test.get('/journal/automatique?id_societe=SOC_SANS_ACTION')
    assert resp_soc_vide.status_code == 200
    assert "Action de la société X" not in resp_soc_vide.get_data(as_text=True)
    assert "Aucune action automatique" in resp_soc_vide.get_data(as_text=True)


def test_route_journal_automatique_filtre_periode(app_test, db_test):
    """Documentation retirée de la version publique."""

    journaliser_action_auto('rapprochement_auto', 'flux', entite_id='AUTO_PERIODE',
                            description="Action de test periode recente.", id_societe='SOC_R05')

    resp_large = app_test.get('/journal/automatique?date_debut=2020-01-01')
    assert "Action de test periode recente" in resp_large.get_data(as_text=True)

    resp_hors_periode = app_test.get('/journal/automatique?date_fin=2000-01-01')
    assert "Action de test periode recente" not in resp_hors_periode.get_data(as_text=True)


def test_route_journal_technique_toujours_fonctionnelle(app_test, db_test):
    """Documentation retirée de la version publique."""
    enregistrer_action('modification', 'locataire', entite_id='REGRESSION_TEST',
                       description="Vérification non-régression écran technique.")
    resp = app_test.get('/journal')
    assert resp.status_code == 200
    assert "Vérification non-régression écran technique" in resp.get_data(as_text=True)


def test_lien_accueil_vers_journal_automatique(app_test, db_test):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/aujourdhui')
    assert resp.status_code == 200
    page = resp.get_data(as_text=True)
    assert '/journal/automatique' in page
    assert "Ce que le logiciel a fait" in page
