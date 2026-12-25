"""Documentation retirée de la version publique."""
import pytest

from db.operations import MOTIF_ENVOI_DESACTIVE, MOTIF_ENVOI_DESACTIVE_PREUVE, PARAM_ENVOI_COURRIELS
from tests.test_fonc1b_i_g2_accord import client, compact, ecrire, loyer_solde  # noqa: F401  (fixture `client`)

TEXTE_SMTP_INCOMPLET = "La configuration SMTP n'est pas complète."

PAGES = {
    'quittance': '/quittances/FX-A/envoyer',
    'mois': '/quittances/envoyer-mois?mois=2026-01',
    'avis': '/avis/envoyer-mois',
}

def _poser(client, cle, valeur):
    ecrire(client, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, '')", (cle, valeur))

def _lire(client, page):
    loyer_solde(client, 'FX-A', '2026-01')
    rep = client.get(PAGES[page])
    assert rep.status_code == 200
    return compact(rep.get_data(as_text=True))

@pytest.mark.parametrize('page', sorted(PAGES))
def test_a_coupe_et_smtp_complet_affiche_le_motif_de_la_coupure(client, page):
    _poser(client, PARAM_ENVOI_COURRIELS, '0')
    texte = _lire(client, page)
    assert MOTIF_ENVOI_DESACTIVE in texte
    assert TEXTE_SMTP_INCOMPLET not in texte

@pytest.mark.parametrize('page', sorted(PAGES))
def test_b_envoi_actif_et_smtp_incomplet_garde_le_texte_smtp(client, page):
    _poser(client, PARAM_ENVOI_COURRIELS, '1')
    _poser(client, 'smtp_host', '')
    texte = _lire(client, page)
    assert TEXTE_SMTP_INCOMPLET in texte
    assert MOTIF_ENVOI_DESACTIVE not in texte and MOTIF_ENVOI_DESACTIVE_PREUVE not in texte

@pytest.mark.parametrize('page', sorted(PAGES))
def test_c_base_de_preuve_et_coupe_le_motif_de_preuve_l_emporte(client, page):
    _poser(client, PARAM_ENVOI_COURRIELS, '0')
    _poser(client, 'nature_base', 'preuve_2025')
    texte = _lire(client, page)
    assert MOTIF_ENVOI_DESACTIVE_PREUVE in texte
    assert MOTIF_ENVOI_DESACTIVE not in texte and TEXTE_SMTP_INCOMPLET not in texte
