"""Documentation retirée de la version publique."""
import sqlite3
from unittest.mock import patch, MagicMock

import pytest

from db.automatisation import (
    mode_automatisation,
    definir_mode_automatisation,
    liste_actes_automatisables,
    VALEUR_AUTOMATIQUE,
    VALEUR_PREPARER,
)
from db.loyers import qualifier_document_paiement, calculer_solde_comptable

def _inserer_societe(conn, id_societe='SOC_R07'):
    conn.execute(
        """INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive)
           VALUES (?, 'Societe Test R07', 'SCI', 'IR', 0)""",
        (id_societe,),
    )

def _inserer_locataire(conn, id_locataire, id_societe='SOC_R07', nom='Jean Martin',
                        email='jean.martin@example.test', consentement=1):
    id_bien = f"BIEN_{id_locataire}"
    conn.execute(
        """INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive)
           VALUES (?, ?, '1 rue des Tests', 40, 0)""",
        (id_bien, id_societe),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte, email_contact,
                consentement_email, statut_locataire, archive)
           VALUES (?, ?, ?, ?, ?, 'Actif', 0)""",
        (id_locataire, nom, id_bien, email, consentement),
    )
    return id_bien

def _inserer_flux(conn, id_transaction, id_locataire, mois='2026-03',
                   total_appele=70000, total_encaisse=70000, statut='Soldé'):
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                charges_appelees, total_appele, total_encaisse_reel,
                statut_paiement, solde_comptable, archive, rapproche)
           VALUES (?, ?, ?, 60000, 10000, ?, ?, ?, ?, 0, 0)""",
        (id_transaction, mois, id_locataire, total_appele, total_encaisse, statut,
         calculer_solde_comptable(total_appele, total_encaisse)),
    )

def test_mode_automatisation_defaut_preparer_sans_parametre(db_test):
    """Documentation retirée de la version publique."""
    assert mode_automatisation('quittance_email') == VALEUR_PREPARER

def test_mode_automatisation_bascule_automatique(db_test):
    """Documentation retirée de la version publique."""
    ok = definir_mode_automatisation('quittance_email', 'automatique')
    assert ok is True
    assert mode_automatisation('quittance_email') == VALEUR_AUTOMATIQUE

def test_mode_automatisation_refuse_valeur_invalide(db_test):
    """Documentation retirée de la version publique."""
    ok = definir_mode_automatisation('quittance_email', 'toujours')
    assert ok is False

    assert mode_automatisation('quittance_email') == VALEUR_PREPARER

def test_mode_automatisation_fallback_societe_vers_global(db_test):
    """Documentation retirée de la version publique."""
    definir_mode_automatisation('quittance_email', 'automatique', id_societe=None)
    assert mode_automatisation('quittance_email', id_societe='SOC_INCONNUE') == VALEUR_AUTOMATIQUE

def test_mode_automatisation_reglage_societe_prioritaire_sur_global(db_test):
    """Documentation retirée de la version publique."""
    definir_mode_automatisation('quittance_email', 'automatique', id_societe=None)
    definir_mode_automatisation('quittance_email', 'preparer', id_societe='SOC_A')
    assert mode_automatisation('quittance_email', id_societe='SOC_A') == VALEUR_PREPARER
    assert mode_automatisation('quittance_email', id_societe='SOC_B') == VALEUR_AUTOMATIQUE

def test_liste_actes_automatisables_contient_quittance_email(db_test):
    """Documentation retirée de la version publique."""
    actes = liste_actes_automatisables()
    codes = [a['code'] for a in actes]
    assert 'quittance_email' in codes
    acte = next(a for a in actes if a['code'] == 'quittance_email')
    assert acte['mode'] == VALEUR_PREPARER
    assert acte['libelle']

def test_date_limite_identique_mois_normal():
    """Documentation retirée de la version publique."""
    from routes.locatif.avis import _calculer_date_limite
    assert _calculer_date_limite('2026-03', jour=1) == '01/03/2026'

def test_date_limite_identique_passage_annee():
    """Documentation retirée de la version publique."""
    from routes.locatif.avis import _calculer_date_limite
    assert _calculer_date_limite('2026-12', jour=1) == '01/12/2026'

def test_date_limite_une_seule_fonction_utilisee_partout():
    """Documentation retirée de la version publique."""
    import inspect
    import routes.locatif.avis as avis_module

    source = inspect.getsource(avis_module)

    assert source.count('def _calculer_date_limite(mois, *, jour):') == 1
    assert source.count('_calculer_date_limite(') == 5
    assert source.count("jour=loc.get('jour_limite_paiement')") == 4

def test_quittances_du_mois_fallback_mois_precedent(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from datetime import date as _date
    import routes.flux as flux_module

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn)
    _inserer_locataire(conn, 'LOC_FALLBACK')
    mois_courant = _date.today().strftime('%Y-%m')
    y, m = (int(p) for p in mois_courant.split('-'))
    mois_prec = f"{y-1:04d}-12" if m == 1 else f"{y:04d}-{m-1:02d}"
    _inserer_flux(conn, 'FLUX_FALLBACK', 'LOC_FALLBACK', mois=mois_prec)
    conn.commit()
    conn.close()

    mois_retenu, candidats = flux_module._quittances_du_mois()
    assert mois_retenu == mois_prec
    assert len(candidats) == 1
    assert candidats[0]['id_transaction'] == 'FLUX_FALLBACK'
    assert 'document_paiement' in candidats[0]

def test_quittances_du_mois_mois_courant_prioritaire(db_test):
    """Documentation retirée de la version publique."""
    from datetime import date as _date
    import routes.flux as flux_module

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn)
    _inserer_locataire(conn, 'LOC_COURANT')
    mois_courant = _date.today().strftime('%Y-%m')
    _inserer_flux(conn, 'FLUX_COURANT', 'LOC_COURANT', mois=mois_courant)
    conn.commit()
    conn.close()

    mois_retenu, candidats = flux_module._quittances_du_mois()
    assert mois_retenu == mois_courant
    assert len(candidats) == 1

def test_garde_fou_bloque_si_email_manquant(db_test):
    """Documentation retirée de la version publique."""
    from helpers import controler_garde_fous_quittance_auto
    from database import get_transaction

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn)
    _inserer_locataire(conn, 'LOC_SANS_EMAIL', email='', consentement=0)
    _inserer_flux(conn, 'FLUX_SANS_EMAIL', 'LOC_SANS_EMAIL')
    conn.commit()
    conn.close()

    t = get_transaction('FLUX_SANS_EMAIL')
    resultat = controler_garde_fous_quittance_auto(t)
    assert resultat['ok'] is False
    assert 'Email' in resultat['raison']

def test_garde_fou_bloque_si_consentement_absent(db_test):
    """Documentation retirée de la version publique."""
    from helpers import controler_garde_fous_quittance_auto
    from database import get_transaction

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn)
    _inserer_locataire(conn, 'LOC_SANS_CONSENT', email='x@example.test', consentement=0)
    _inserer_flux(conn, 'FLUX_SANS_CONSENT', 'LOC_SANS_CONSENT')
    conn.commit()
    conn.close()

    t = get_transaction('FLUX_SANS_CONSENT')
    resultat = controler_garde_fous_quittance_auto(t)
    assert resultat['ok'] is False
    assert 'onsentement' in resultat['raison']

def test_garde_fou_bloque_si_statut_partiel(db_test):
    """Documentation retirée de la version publique."""
    from helpers import controler_garde_fous_quittance_auto
    from database import get_transaction

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn)
    _inserer_locataire(conn, 'LOC_PARTIEL')
    _inserer_flux(conn, 'FLUX_PARTIEL', 'LOC_PARTIEL',
                   total_appele=70000, total_encaisse=30000, statut='Partiel')
    conn.commit()
    conn.close()

    t = get_transaction('FLUX_PARTIEL')
    resultat = controler_garde_fous_quittance_auto(t)
    assert resultat['ok'] is False
    assert 'partiel' in resultat['raison'].lower() or 'non sold' in resultat['raison'].lower()

def test_garde_fou_bloque_si_smtp_incomplet(db_test):
    """Documentation retirée de la version publique."""
    from helpers import controler_garde_fous_quittance_auto
    from database import get_transaction

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn)
    _inserer_locataire(conn, 'LOC_SMTP_KO')
    _inserer_flux(conn, 'FLUX_SMTP_KO', 'LOC_SMTP_KO')
    conn.commit()
    conn.close()

    from database import set_parametre
    set_parametre('envoi_courriels_actif', '1')
    t = get_transaction('FLUX_SMTP_KO')
    resultat = controler_garde_fous_quittance_auto(t)
    assert resultat['ok'] is False
    assert 'SMTP' in resultat['raison']

def test_garde_fou_passe_si_toutes_conditions_reunies(db_test):
    """Documentation retirée de la version publique."""
    from helpers import controler_garde_fous_quittance_auto
    from database import get_transaction, set_parametre

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn)
    _inserer_locataire(conn, 'LOC_OK')
    _inserer_flux(conn, 'FLUX_OK', 'LOC_OK')
    conn.commit()
    conn.close()

    set_parametre('smtp_host', 'smtp.example.test')
    set_parametre('smtp_user', 'bailleur@example.test')
    set_parametre('envoi_courriels_actif', '1')

    t = get_transaction('FLUX_OK')
    resultat = controler_garde_fous_quittance_auto(t)
    assert resultat['ok'] is True

def test_envoi_manuel_force_true_ignore_le_controle_solde_mais_exige_l_accord(db_test):
    """Documentation retirée de la version publique."""
    from helpers import envoyer_quittance_email

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn)
    _inserer_locataire(conn, 'LOC_MANUEL', consentement=1)
    _inserer_flux(conn, 'FLUX_MANUEL', 'LOC_MANUEL', total_encaisse=30000, statut='Partiel')
    conn.commit()
    conn.close()

    from database import set_parametre
    set_parametre('envoi_courriels_actif', '1')
    resultat = envoyer_quittance_email('FLUX_MANUEL', force=True)
    assert resultat['ok'] is False
    assert 'SMTP' in resultat['erreur']

def test_envoi_automatique_force_false_applique_garde_fou(db_test):
    """Documentation retirée de la version publique."""
    from helpers import envoyer_quittance_email

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn)
    _inserer_locataire(conn, 'LOC_AUTO_BLOQUE', consentement=0)
    _inserer_flux(conn, 'FLUX_AUTO_BLOQUE', 'LOC_AUTO_BLOQUE')
    conn.commit()
    conn.close()

    resultat = envoyer_quittance_email('FLUX_AUTO_BLOQUE', force=False)
    assert resultat['ok'] is False
    assert 'onsentement' in resultat['erreur']

@patch('smtplib.SMTP')
def test_envoi_automatique_reussi_est_journalise_distinctement(mock_smtp_cls, db_test):
    """Documentation retirée de la version publique."""
    from helpers import envoyer_quittance_email
    from database import set_parametre, get_journal_audit

    mock_server = MagicMock()
    mock_smtp_cls.return_value.__enter__.return_value = mock_server

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn)
    _inserer_locataire(conn, 'LOC_AUTO_OK')
    _inserer_flux(conn, 'FLUX_AUTO_OK', 'LOC_AUTO_OK')
    conn.commit()

    set_parametre('smtp_host', 'smtp.example.test')
    set_parametre('smtp_user', 'bailleur@example.test')
    set_parametre('envoi_courriels_actif', '1')
    set_parametre('smtp_password', 'secret')

    resultat = envoyer_quittance_email('FLUX_AUTO_OK', force=False)
    assert resultat['ok'] is True
    mock_server.sendmail.assert_called_once()

    com = conn.execute(
        "SELECT type_communication, statut FROM communications WHERE id_flux = ?",
        ('FLUX_AUTO_OK',)
    ).fetchone()
    assert com is not None
    assert 'automatique' in com[0]
    assert com[1] == 'Envoyé'

    journal = get_journal_audit(entite_id='FLUX_AUTO_OK')
    types_actions = [j['type_action'] for j in journal]
    assert 'envoi_email_automatique' in types_actions
    conn.close()

@patch('smtplib.SMTP')
def test_envoi_manuel_reussi_journalise_mention_manuelle(mock_smtp_cls, db_test):
    """Documentation retirée de la version publique."""
    from helpers import envoyer_quittance_email
    from database import set_parametre, get_journal_audit

    mock_server = MagicMock()
    mock_smtp_cls.return_value.__enter__.return_value = mock_server

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn)
    _inserer_locataire(conn, 'LOC_MANUEL_OK')
    _inserer_flux(conn, 'FLUX_MANUEL_OK', 'LOC_MANUEL_OK')
    conn.commit()
    conn.close()

    set_parametre('smtp_host', 'smtp.example.test')
    set_parametre('smtp_user', 'bailleur@example.test')
    set_parametre('envoi_courriels_actif', '1')
    set_parametre('smtp_password', 'secret')

    resultat = envoyer_quittance_email('FLUX_MANUEL_OK', force=True)
    assert resultat['ok'] is True

    journal = get_journal_audit(entite_id='FLUX_MANUEL_OK')
    types_actions = [j['type_action'] for j in journal]
    assert 'envoi_email' in types_actions
    assert 'envoi_email_automatique' not in types_actions

@patch('smtplib.SMTP')
def test_declenchement_auto_apres_rapprochement_reglage_automatique(mock_smtp_cls, db_test):
    """Documentation retirée de la version publique."""
    from routes.rapprochement import _declencher_automatisation_quittances
    from database import set_parametre, get_journal_audit

    mock_server = MagicMock()
    mock_smtp_cls.return_value.__enter__.return_value = mock_server

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn)
    _inserer_locataire(conn, 'LOC_RAPPRO_AUTO')
    _inserer_flux(conn, 'FLUX_RAPPRO_AUTO', 'LOC_RAPPRO_AUTO')
    conn.commit()
    conn.close()

    set_parametre('smtp_host', 'smtp.example.test')
    set_parametre('smtp_user', 'bailleur@example.test')
    set_parametre('envoi_courriels_actif', '1')
    set_parametre('smtp_password', 'secret')
    definir_mode_automatisation('quittance_email', 'automatique', id_societe='SOC_R07')

    resultat_rappro = {
        'details': [
            {'id_transaction': 'FLUX_RAPPRO_AUTO', 'passe': 'exact', 'statut': 'Rapproché', 'score': 100},
        ],
    }
    stats = _declencher_automatisation_quittances(resultat_rappro, 'SOC_R07')
    assert stats == {'tentes': 1, 'envoyes': 1}
    mock_server.sendmail.assert_called_once()

    journal = get_journal_audit(entite_id='FLUX_RAPPRO_AUTO')
    assert any(j['type_action'] == 'envoi_email_automatique' for j in journal)

def test_declenchement_auto_apres_rapprochement_reglage_preparer_ne_fait_rien(db_test):
    """Documentation retirée de la version publique."""
    from routes.rapprochement import _declencher_automatisation_quittances

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn)
    _inserer_locataire(conn, 'LOC_RAPPRO_PREPARER')
    _inserer_flux(conn, 'FLUX_RAPPRO_PREPARER', 'LOC_RAPPRO_PREPARER')
    conn.commit()
    conn.close()

    resultat_rappro = {
        'details': [
            {'id_transaction': 'FLUX_RAPPRO_PREPARER', 'passe': 'exact', 'statut': 'Rapproché', 'score': 100},
        ],
    }
    with patch('smtplib.SMTP') as mock_smtp_cls:
        stats = _declencher_automatisation_quittances(resultat_rappro, 'SOC_R07')
        mock_smtp_cls.assert_not_called()
    assert stats == {'tentes': 0, 'envoyes': 0}

def test_declenchement_auto_ignore_les_depenses(db_test):
    """Documentation retirée de la version publique."""
    from routes.rapprochement import _declencher_automatisation_quittances

    definir_mode_automatisation('quittance_email', 'automatique', id_societe='SOC_R07')
    resultat_rappro = {
        'details': [
            {'id_transaction': 'DEP_123', 'passe': 'depenses', 'statut': 'Rapproché', 'score': 60},
        ],
    }
    stats = _declencher_automatisation_quittances(resultat_rappro, 'SOC_R07')
    assert stats == {'tentes': 0, 'envoyes': 0}

def test_declenchement_auto_sans_email_ne_leve_pas_exception(db_test):
    """Documentation retirée de la version publique."""
    from routes.rapprochement import _declencher_automatisation_quittances
    from database import set_parametre

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn)
    _inserer_locataire(conn, 'LOC_SANS_EMAIL_RAPPRO', email='', consentement=0)
    _inserer_flux(conn, 'FLUX_SANS_EMAIL_RAPPRO', 'LOC_SANS_EMAIL_RAPPRO')
    conn.commit()
    conn.close()

    set_parametre('smtp_host', 'smtp.example.test')
    set_parametre('smtp_user', 'bailleur@example.test')
    set_parametre('envoi_courriels_actif', '1')
    definir_mode_automatisation('quittance_email', 'automatique', id_societe='SOC_R07')

    resultat_rappro = {
        'details': [
            {'id_transaction': 'FLUX_SANS_EMAIL_RAPPRO', 'passe': 'exact', 'statut': 'Rapproché', 'score': 100},
        ],
    }

    stats = _declencher_automatisation_quittances(resultat_rappro, 'SOC_R07')
    assert stats == {'tentes': 1, 'envoyes': 0}

def test_avis_envoyer_mois_ne_precoche_plus():
    """Documentation retirée de la version publique."""
    from pathlib import Path
    racine = Path(__file__).resolve().parent.parent
    contenu = (racine / "templates" / "avis_envoyer_mois.html").read_text(encoding="utf-8")
    assert "{% if c.get('email_contact') and c.get('consentement_email') %}checked{% endif %}" not in contenu
    assert "Les locataires ne sont jamais pré-cochés" in contenu

def test_avis_envoyer_mois_affiche_colonne_consentement():
    """Documentation retirée de la version publique."""
    from pathlib import Path
    racine = Path(__file__).resolve().parent.parent
    contenu = (racine / "templates" / "avis_envoyer_mois.html").read_text(encoding="utf-8")
    assert "<th>Consentement</th>" in contenu
    assert "c.get('consentement_email')" in contenu

def test_quittances_envoyer_mois_texte_aide_toujours_verrouille():
    """Documentation retirée de la version publique."""
    from pathlib import Path
    racine = Path(__file__).resolve().parent.parent
    contenu = (racine / "templates" / "quittances_envoyer_mois.html").read_text(encoding="utf-8")
    assert "Les locataires ne sont jamais pré-cochés" in contenu
    assert "{% if c.get('email_contact') and c.get('consentement_email') %}checked{% endif %}" not in contenu

def test_quittances_liste_contient_bandeau_quittances_du_mois():
    """Documentation retirée de la version publique."""
    from pathlib import Path
    racine = Path(__file__).resolve().parent.parent
    contenu = (racine / "templates" / "quittances_liste.html").read_text(encoding="utf-8")
    assert "Quittances du mois" in contenu
    assert "quittances-du-mois" in contenu

def test_mentions_legales_quittance_non_modifiees():
    """Documentation retirée de la version publique."""
    from pathlib import Path
    racine = Path(__file__).resolve().parent.parent
    for nom in ("quittance_apercu.html", "quittance_pdf.html"):
        contenu = (racine / "templates" / nom).read_text(encoding="utf-8")
        assert "date_limite" not in contenu, (
            f"{nom} ne doit pas comporter de date limite de paiement "
            "(document de preuve de paiement déjà effectué)"
        )
