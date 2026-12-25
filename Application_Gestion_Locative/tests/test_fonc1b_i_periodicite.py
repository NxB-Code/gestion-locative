"""Documentation retirée de la version publique."""
import re

import pytest

from tests.test_fonc1b_i_g2_accord import (  # noqa: F401  (fixture `client` et aides communes)
    EspionSMTP, client, compact, lignes_communications, loyer_solde, regler_locataire, aucun_envoi,
    photo_journal, _deuxieme_locataire, LOC2,
)

PHRASE = "Non envoyée : ce locataire n'a pas demandé de quittance."

def test_groupe_desactivee_refuse_meme_avec_accord(client):
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, periodicite_quittance='Désactivée', consentement_email=1)
    avant = photo_journal(client)
    page = compact(client.post('/quittances/envoyer-mois', data={'mois': '2026-01', 'ids': ['FX-A']},
                               follow_redirects=True).get_data(as_text=True))
    assert re.search(r"P\.H\. z\.k@example\.test Erreur " + re.escape(PHRASE), page), page[-1500:]
    aucun_envoi(client, avant)

def test_groupe_mensuelle_inchange_part(client):
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, periodicite_quittance='Mensuelle')
    page = compact(client.post('/quittances/envoyer-mois', data={'mois': '2026-01', 'ids': ['FX-A']},
                               follow_redirects=True).get_data(as_text=True))
    assert PHRASE not in page
    assert len(EspionSMTP.appels) == 1 and len(lignes_communications(client)) == 1

def test_groupe_mixte_compte_rendu_par_locataire(client):
    _deuxieme_locataire(client, 1)

    loyer_solde(client, 'FX-B', '2026-01', loc=LOC2, date_paiement='2026-01-05')
    loyer_solde(client, 'FX-A', '2026-01', date_paiement='2026-01-20')
    from tests.test_fonc1b_i_g2_accord import ecrire
    ecrire(client, "UPDATE locataires SET periodicite_quittance = 'Désactivée' WHERE id_locataire = ?", (LOC2,))
    page = compact(client.post('/quittances/envoyer-mois', data={'mois': '2026-01', 'ids': ['FX-A', 'FX-B']},
                               follow_redirects=True).get_data(as_text=True))
    assert re.search(r"P\.H\. z\.k@example\.test Envoyé", page), page[-1500:]
    assert re.search(r"D'A\. da@example\.test Erreur " + re.escape(PHRASE), page), page[-1500:]
    assert [c['id_flux'] for c in lignes_communications(client)] == ['FX-A']
    assert len(EspionSMTP.appels) == 1

def test_automatique_desactivee_refuse_meme_avec_accord(client):
    from helpers import envoyer_quittance_email
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, periodicite_quittance='Désactivée', consentement_email=1)
    avant = photo_journal(client)
    assert envoyer_quittance_email('FX-A', force=False) == {'ok': False, 'erreur': PHRASE}
    aucun_envoi(client, avant)

def test_automatique_mensuelle_inchange_part(client):
    from helpers import envoyer_quittance_email
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, periodicite_quittance='Mensuelle')
    assert envoyer_quittance_email('FX-A', force=False)['ok'] is True
    assert len(EspionSMTP.appels) == 1

def test_unitaire_desactivee_inchange_part(client):
    """Documentation retirée de la version publique."""
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, periodicite_quittance='Désactivée')
    assert client.post('/quittances/FX-A/envoyer').status_code == 302
    assert len(EspionSMTP.appels) == 1
    assert [c['id_flux'] for c in lignes_communications(client)] == ['FX-A']
    assert PHRASE not in compact(client.get('/quittances/FX-A/envoyer').get_data(as_text=True))

def test_automatique_desactivee_et_non_soldee_garde_la_phrase_du_non_solde(client):
    """Documentation retirée de la version publique."""
    from tests.test_fonc1b_i_g2_accord import loyer_partiel
    from helpers import envoyer_quittance_email
    loyer_partiel(client, 'FX-P', '2026-01')
    regler_locataire(client, periodicite_quittance='Désactivée')
    avant = photo_journal(client)
    res = envoyer_quittance_email('FX-P', force=False)
    assert res['ok'] is False and res['erreur'].startswith('Statut de paiement non soldé')
    aucun_envoi(client, avant)
