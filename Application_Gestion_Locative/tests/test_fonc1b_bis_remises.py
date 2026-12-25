"""Documentation retirée de la version publique."""
import pytest

from db import ventilation_loyers
import db.gestion as gestion
from db.gestion import ajouter_communication
from tests.test_fonc1b_i_g2_accord import (  # noqa: F401  (fixture `client` et aides communes)
    EspionSMTP, client, compact, lignes_communications, loyer_partiel, loyer_solde, sql, LOC, ecrire,
)
from tests.test_fonc1b_i_marquage import marquer, marques, page, champs_du_geste

MARQUE_PAR_LE_BAILLEUR = "Envoyée par vous"
TYPE_MARQUAGE = 'Quittance'
ENVOYE_PAR_MARQUAGE = "Le bailleur lui-même"

def _semer_marquage(client, id_tr, objet, code='', periode='', date_envoi='2026-01-05'):
    """Documentation retirée de la version publique."""
    ecrire(client, "INSERT INTO communications (id_locataire, date_communication, type_communication, objet, contenu, "
                   "destinataire, envoye_par, id_flux, statut, code_document, periode) "
                   "VALUES (?, ?, ?, ?, 'par courrier ou en main propre', '', ?, ?, 'Envoyé', ?, ?)",
           (LOC, date_envoi, TYPE_MARQUAGE, objet, ENVOYE_PAR_MARQUAGE, id_tr, code, periode))

def test_appelants_actuels_de_ajouter_communication_ecrivent_vide(client):
    ajouter_communication(LOC, 'Note', 'Un objet', 'Un contenu', '2026-01-05')
    ligne = lignes_communications(client)[0]
    assert (ligne['code_document'], ligne['periode']) == ('', '')

@pytest.mark.parametrize('loyer, code', [(loyer_solde, 'quittance'), (loyer_partiel, 'recu_partiel')])
def test_le_marquage_ecrit_le_code_et_la_periode(client, loyer, code):
    loyer(client, 'FX-A', '2026-01')
    assert marquer(client, 'FX-A', date_envoi='2026-01-06')[0] == 302
    ligne = marques(client, 'FX-A')[0]
    assert (ligne['code_document'], ligne['periode']) == (code, '2026-01')

@pytest.mark.parametrize('loyer, code', [(loyer_solde, 'quittance'), (loyer_partiel, 'recu_partiel')])
def test_le_courriel_ecrit_le_code_et_la_periode(client, loyer, code):
    loyer(client, 'FX-A', '2026-03')
    assert client.post('/quittances/FX-A/envoyer').status_code == 302
    assert len(EspionSMTP.appels) == 1
    ligne = lignes_communications(client)[0]
    assert ligne['type_communication'].startswith('Quittance email')
    assert (ligne['code_document'], ligne['periode']) == (code, '2026-03')

def test_libelle_du_document_change_la_decision_reste_la_meme(client, monkeypatch):
    loyer_partiel(client, 'FX-P', '2026-01')
    assert marquer(client, 'FX-P', date_envoi='2026-01-06')[0] == 302
    avant = compact(page(client, 'FX-P'))
    assert MARQUE_PAR_LE_BAILLEUR in avant
    libelle, titre = ventilation_loyers._DOCUMENTS['recu_partiel']
    monkeypatch.setitem(ventilation_loyers._DOCUMENTS, 'recu_partiel', (libelle + ' (autre graphie)', titre))
    from database import get_transaction
    from db.loyers import get_document_paiement_flux
    assert get_document_paiement_flux(get_transaction('FX-P'))['libelle'] == libelle + ' (autre graphie)'
    html = page(client, 'FX-P')
    apres = compact(html)
    assert MARQUE_PAR_LE_BAILLEUR in apres and 'remis le' not in apres
    assert champs_du_geste(html, 'marquer_envoyee') is None

@pytest.mark.parametrize('objet_ancien', ['Recu de paiement partiel — 2026-01', 'Reçu de paiement partiel — 2026-01'])
def test_ligne_ancienne_est_reconnue_par_le_repli_dans_les_deux_graphies(client, objet_ancien):
    loyer_partiel(client, 'FX-P', '2026-01')
    _semer_marquage(client, 'FX-P', objet_ancien)
    html = page(client, 'FX-P')
    assert MARQUE_PAR_LE_BAILLEUR in compact(html) and champs_du_geste(html, 'marquer_envoyee') is None

def test_ligne_ancienne_d_un_autre_document_n_est_pas_marquee(client):
    loyer_partiel(client, 'FX-P', '2026-01')
    _semer_marquage(client, 'FX-P', 'Quittance — 2026-01')
    html = page(client, 'FX-P')
    assert MARQUE_PAR_LE_BAILLEUR not in compact(html) and champs_du_geste(html, 'marquer_envoyee') is not None
    assert 'Quittance remis le 05/01/2026.' in compact(html)

def test_ligne_d_un_autre_code_n_est_pas_deja_marquee(client):
    loyer_partiel(client, 'FX-P', '2026-01')
    _semer_marquage(client, 'FX-P', 'Texte sans importance', code='quittance', periode='2026-01')
    html = page(client, 'FX-P')
    assert MARQUE_PAR_LE_BAILLEUR not in compact(html) and champs_du_geste(html, 'marquer_envoyee') is not None

def test_ligne_d_une_autre_periode_n_est_pas_deja_marquee(client):
    loyer_partiel(client, 'FX-P', '2026-01')

    _semer_marquage(client, 'FX-P', 'Reçu de paiement partiel — 2026-01', code='recu_partiel', periode='2026-02')
    html = page(client, 'FX-P')
    assert MARQUE_PAR_LE_BAILLEUR not in compact(html) and champs_du_geste(html, 'marquer_envoyee') is not None

def test_ligne_a_code_et_periode_du_document_est_marquee_malgre_un_objet_different(client):
    loyer_partiel(client, 'FX-P', '2026-01')
    _semer_marquage(client, 'FX-P', 'Un tout autre texte', code='recu_partiel', periode='2026-01')
    html = page(client, 'FX-P')
    assert MARQUE_PAR_LE_BAILLEUR in compact(html) and champs_du_geste(html, 'marquer_envoyee') is None

def test_remises_d_un_trimestre_semees_sont_rendues(client):
    ajouter_communication(LOC, TYPE_MARQUAGE, 'Quittance trimestrielle — 1T26', 'courriel', '2026-04-02',
                          envoye_par=ENVOYE_PAR_MARQUAGE, id_flux='', code_document='quittance', periode='1T26')
    ajouter_communication(LOC, TYPE_MARQUAGE, 'Quittance — 2026-01', 'courrier', '2026-01-06',
                          envoye_par=ENVOYE_PAR_MARQUAGE, id_flux='F1', code_document='quittance', periode='2026-01')
    ajouter_communication(LOC, TYPE_MARQUAGE, 'Reçu de paiement partiel — 2026-01', 'courrier', '2026-01-04',
                          envoye_par=ENVOYE_PAR_MARQUAGE, id_flux='F1', code_document='recu_partiel', periode='2026-01')
    _semer_marquage(client, 'F1', 'Recu de paiement partiel — 2026-01')
    trimestre = gestion.get_remises_periode(LOC, '1T26')
    assert [(r['code_document'], r['periode'], r['date'], r['objet']) for r in trimestre] == [
        ('quittance', '1T26', '2026-04-02', 'Quittance trimestrielle — 1T26')]
    mois = gestion.get_remises_periode(LOC, '2026-01')
    assert [(r['code_document'], r['date']) for r in mois] == [('recu_partiel', '2026-01-04'), ('quittance', '2026-01-06')]
    assert gestion.get_remises_periode(LOC, '2026-02') == [] and gestion.get_remises_periode('AUTRE', '2026-01') == []

@pytest.mark.parametrize('mauvaise', ['', '2026', '2026-13', '2026-1', '1T2026', '5T26', '2026-01 ', None])
def test_periode_mal_ecrite_est_refusee(client, mauvaise):
    with pytest.raises(ValueError):
        gestion.get_remises_periode(LOC, mauvaise)

def test_la_lecture_n_ecrit_rien(client):
    ajouter_communication(LOC, TYPE_MARQUAGE, 'Quittance — 2026-01', 'courrier', '2026-01-06',
                          code_document='quittance', periode='2026-01')
    avant = sql(client, "SELECT * FROM communications")
    gestion.get_remises_periode(LOC, '2026-01')
    assert sql(client, "SELECT * FROM communications") == avant
