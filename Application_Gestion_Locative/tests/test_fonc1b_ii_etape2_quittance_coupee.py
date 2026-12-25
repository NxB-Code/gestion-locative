"""Documentation retirée de la version publique."""
import smtplib

import pytest

from db.operations import MOTIF_ENVOI_DESACTIVE, PARAM_ENVOI_COURRIELS

from tests.test_fonc1b_i_g2_accord import (  # noqa: F401  (fixture `client` et aides communes)
    client, compact, ecrire, lignes_communications, loyer_solde,
)
from tests.test_fonc1b_i_marquage import marquer, marques, journal, page

class _TemoinSMTP:
    """Documentation retirée de la version publique."""
    appels = []

    def __init__(self, *args, **kwargs):
        _TemoinSMTP.appels.append((args, kwargs))
        raise AssertionError("connexion SMTP ouverte alors que l'envoi est coupé")

def _couper(client, etat):
    """Documentation retirée de la version publique."""
    if etat == 'absent':
        ecrire(client, "DELETE FROM parametres WHERE cle = ?", (PARAM_ENVOI_COURRIELS,))
    else:
        ecrire(client, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, '')",
               (PARAM_ENVOI_COURRIELS, etat))

@pytest.fixture
def coupe(client, monkeypatch):
    """Documentation retirée de la version publique."""
    _TemoinSMTP.appels = []
    monkeypatch.setattr(smtplib, 'SMTP', _TemoinSMTP)
    monkeypatch.setattr(smtplib, 'SMTP_SSL', _TemoinSMTP)
    return client

ETATS = ['absent', '0']

@pytest.mark.parametrize('etat', ETATS)
def test_a_quittance_unitaire_ne_part_pas_et_le_motif_s_affiche(coupe, etat):
    loyer_solde(coupe, 'FX-A', '2026-01')
    _couper(coupe, etat)
    texte = compact(coupe.post('/quittances/FX-A/envoyer', follow_redirects=True).get_data(as_text=True))
    assert _TemoinSMTP.appels == [], texte[-500:]
    assert lignes_communications(coupe) == []
    assert MOTIF_ENVOI_DESACTIVE in texte, texte[-800:]

@pytest.mark.parametrize('etat', ETATS)
def test_b_envoi_groupe_ne_part_pas_et_le_motif_s_affiche(coupe, etat):
    loyer_solde(coupe, 'FX-A', '2026-01')
    _couper(coupe, etat)
    texte = compact(coupe.post('/quittances/envoyer-mois', data={'mois': '2026-01', 'ids': ['FX-A']},
                               follow_redirects=True).get_data(as_text=True))
    assert _TemoinSMTP.appels == [], texte[-500:]
    assert lignes_communications(coupe) == []
    assert MOTIF_ENVOI_DESACTIVE in texte, texte[-800:]

@pytest.mark.parametrize('etat', ETATS)
@pytest.mark.parametrize('mode', ['courrier', 'courriel'])
def test_d_marquer_comme_envoyee_reste_possible_et_ecrit_sa_trace(coupe, etat, mode):
    loyer_solde(coupe, 'FX-A', '2026-01')
    _couper(coupe, etat)
    page(coupe, 'FX-A')
    statut, texte = marquer(coupe, 'FX-A', mode=mode)
    assert statut == 302, texte[-500:]
    lignes = marques(coupe, 'FX-A')
    assert len(lignes) == 1 and lignes[0]['id_flux'] == 'FX-A'
    assert [j['type_action'] for j in journal(coupe) if j['type_action'].endswith('_envoi')] == ['marquage_envoi']
    assert _TemoinSMTP.appels == []
