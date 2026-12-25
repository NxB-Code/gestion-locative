"""Documentation retirée de la version publique."""
import re
import sqlite3
from html import unescape

import pytest

from tests.test_regularisation_ajouter_rouvrir import (
    ANNEE, IDENTITE, ID_LOCATAIRE, ID_REG, NOTE_TEMOIN_RONDE2, _extraire_ligne_ventilation, _option_selectionnee, _seed_base,
    _seed_regularisation_complete, _valeur_input)

HORS_LISTE = 'Régularise'
DEFAUT_ANCIEN = 'A régulariser'
DE_LA_LISTE = 'Régularisé'

def _sql(db, requete, params=()):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    try:
        lignes = [dict(r) for r in c.execute(requete, params).fetchall()]
        c.commit()
        return lignes
    finally:
        c.close()

def _statut_en_base(db):
    return _sql(db, "SELECT statut FROM regularisations_charges WHERE id_reg = ?", (ID_REG,))[0]['statut']

def _etat_regularisations(db):
    return _sql(db, "SELECT * FROM regularisations_charges ORDER BY id_reg")

@pytest.fixture
def reg(db_test):
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)
    return db_test

def _poser_statut(db, valeur):
    _sql(db, "UPDATE regularisations_charges SET statut = ? WHERE id_reg = ?", (valeur, ID_REG))

def _formulaire_rendu(client):
    """Documentation retirée de la version publique."""
    html = client.get(f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}").get_data(as_text=True)
    data = {
        'ventilation_geree': _valeur_input(html, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(html, 'charges_pre_calculee'),
        'saisie_source_loc': _valeur_input(html, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html, 'id_gestionnaire_charge'),
        'id_locataire': _option_selectionnee(html, 'id_locataire'),
        'annee': _option_selectionnee(html, 'annee'),
        'statut': _option_selectionnee(html, 'statut'),
        'charges_appelees': _valeur_input(html, 'charges_appelees'),
        'charges_reelles': _valeur_input(html, 'charges_reelles'),
        'date_envoi_decompte': _valeur_input(html, 'date_envoi_decompte'),
        'date_reg': _valeur_input(html, 'date_reg'),
        'total_decompte_syndic': _valeur_input(html, 'total_decompte_syndic'),
        'id_syndic': _option_selectionnee(html, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html, 'id_gestionnaire'),
        'notes': NOTE_TEMOIN_RONDE2,
    }
    for cle, valeur in _extraire_ligne_ventilation(html).items():
        data[cle] = [valeur]
    return html, data

def _texte(reponse):
    return unescape(reponse.get_data(as_text=True))

@pytest.mark.parametrize('valeur_base', [HORS_LISTE, 'a regulariser', 'Régularisé ', ''])
def test_v5_statut_hors_liste_renvoye_tel_quel_est_conserve(reg, app_test, valeur_base):
    _poser_statut(reg, valeur_base)
    html, data = _formulaire_rendu(app_test)
    assert 'valeur actuelle hors liste' in html
    assert data['statut'] == valeur_base
    reponse = app_test.post('/regularisation/ajouter', data=dict(data, confirmer_ecrasement='1'), follow_redirects=True)
    assert reponse.status_code == 200
    assert _statut_en_base(reg) == valeur_base
    assert _sql(reg, "SELECT notes FROM regularisations_charges WHERE id_reg = ?", (ID_REG,))[0]['notes'] == NOTE_TEMOIN_RONDE2

def test_v5_statut_null_en_base_reste_null(reg, app_test):
    _poser_statut(reg, None)
    html, data = _formulaire_rendu(app_test)
    assert data['statut'] == '' and 'valeur actuelle hors liste' in html
    app_test.post('/regularisation/ajouter', data=dict(data, confirmer_ecrasement='1'), follow_redirects=True)
    assert _statut_en_base(reg) is None
    assert _sql(reg, "SELECT notes FROM regularisations_charges WHERE id_reg = ?", (ID_REG,))[0]['notes'] == NOTE_TEMOIN_RONDE2

@pytest.mark.parametrize('valeur_base', [DE_LA_LISTE, HORS_LISTE])
def test_v5_champ_statut_absent_du_post_vaut_la_valeur_en_base_route(reg, app_test, valeur_base):
    _poser_statut(reg, valeur_base)
    _, data = _formulaire_rendu(app_test)
    del data['statut']
    app_test.post('/regularisation/ajouter', data=dict(data, confirmer_ecrasement='1'), follow_redirects=True)
    assert _statut_en_base(reg) == valeur_base
    assert _sql(reg, "SELECT notes FROM regularisations_charges WHERE id_reg = ?", (ID_REG,))[0]['notes'] == NOTE_TEMOIN_RONDE2

def test_v5_creation_champ_absent_l_etat_initial_est_a_regulariser(reg, app_test):
    _, data = _formulaire_rendu(app_test)
    _sql(reg, "DELETE FROM regularisation_lignes WHERE id_reg = ?", (ID_REG,))
    _sql(reg, "DELETE FROM regularisations_charges WHERE id_reg = ?", (ID_REG,))
    del data['statut']
    reponse = app_test.post('/regularisation/ajouter', data=data, follow_redirects=True)
    assert reponse.status_code == 200
    assert _statut_en_base(reg) == 'A régulariser'

def test_v5_creation_avec_un_statut_de_la_liste(reg, app_test):
    _, data = _formulaire_rendu(app_test)
    _sql(reg, "DELETE FROM regularisation_lignes WHERE id_reg = ?", (ID_REG,))
    _sql(reg, "DELETE FROM regularisations_charges WHERE id_reg = ?", (ID_REG,))
    app_test.post('/regularisation/ajouter', data=dict(data, statut=DE_LA_LISTE), follow_redirects=True)
    assert _statut_en_base(reg) == DE_LA_LISTE

def _post_guide(client, db, statut, annee=ANNEE, avec_id_reg=True):
    """Documentation retirée de la version publique."""
    html = client.get(f'/regularisation/guide?annee={annee}').get_data(as_text=True)
    assert f'name="statut_{ID_LOCATAIRE}"' in html
    ca = _valeur_input(html, f'ca_{ID_LOCATAIRE}')
    data = {'annee': str(annee), 'id_locataire': [ID_LOCATAIRE], f'ca_{ID_LOCATAIRE}': ca,
            f'cr_{ID_LOCATAIRE}': '300.00', f'notes_{ID_LOCATAIRE}': 'note guide'}
    if avec_id_reg:
        data[f'id_reg_{ID_LOCATAIRE}'] = ID_REG
    if statut is not None:
        data[f'statut_{ID_LOCATAIRE}'] = statut
    return html, client.post('/regularisation/guide', data=data, follow_redirects=True)

def test_v5_guide_montre_le_statut_hors_liste_et_le_conserve_renvoye_tel_quel(reg, app_test):
    _poser_statut(reg, HORS_LISTE)
    html = app_test.get(f'/regularisation/guide?annee={ANNEE}').get_data(as_text=True)
    assert 'valeur actuelle hors liste' in html
    assert _option_selectionnee(html, f'statut_{ID_LOCATAIRE}') == HORS_LISTE
    _post_guide(app_test, reg, HORS_LISTE)
    assert _statut_en_base(reg) == HORS_LISTE

@pytest.mark.parametrize('avec_id_reg', [True, False])
@pytest.mark.parametrize('valeur_base', [DE_LA_LISTE, HORS_LISTE])
def test_v5_guide_champ_absent_vaut_la_valeur_en_base(reg, app_test, valeur_base, avec_id_reg):
    _poser_statut(reg, valeur_base)
    _post_guide(app_test, reg, None, avec_id_reg=avec_id_reg)
    assert _statut_en_base(reg) == valeur_base
    assert _sql(reg, "SELECT notes FROM regularisations_charges WHERE id_reg = ?", (ID_REG,))[0]['notes'] == 'note guide'

def test_v5_guide_statut_de_la_liste_change_bien_le_statut(reg, app_test):
    _poser_statut(reg, HORS_LISTE)
    _post_guide(app_test, reg, DEFAUT_ANCIEN)
    assert _statut_en_base(reg) == DEFAUT_ANCIEN

@pytest.mark.parametrize('forge', ['Zzz', 'Regularisé', 'A regulariser', '<b>x</b>'])
def test_v6_statut_forge_refuse_route_zero_ecriture_saisie_reaffichee(reg, app_test, forge):
    _poser_statut(reg, HORS_LISTE)
    _, data = _formulaire_rendu(app_test)
    avant = _etat_regularisations(reg)
    reponse = app_test.post('/regularisation/ajouter', data=dict(data, statut=forge, confirmer_ecrasement='1'))
    html = _texte(reponse)
    assert reponse.status_code == 200 and 'Enregistrement refusé' in html and 'Statut' in html
    assert "Rien n'a été enregistré" in html
    assert _etat_regularisations(reg) == avant
    assert NOTE_TEMOIN_RONDE2 in html
    assert _option_selectionnee(reponse.get_data(as_text=True), 'statut') == HORS_LISTE

def test_v6_le_refus_est_levable_renvoyer_une_valeur_de_la_liste_aboutit(reg, app_test):
    _poser_statut(reg, HORS_LISTE)
    _, data = _formulaire_rendu(app_test)
    app_test.post('/regularisation/ajouter', data=dict(data, statut='Zzz', confirmer_ecrasement='1'))
    reponse = app_test.post('/regularisation/ajouter', data=dict(data, statut=DE_LA_LISTE, confirmer_ecrasement='1'),
                            follow_redirects=True)
    assert reponse.status_code == 200 and _statut_en_base(reg) == DE_LA_LISTE

def test_v6_creation_avec_statut_forge_refusee_aucune_ligne(reg, app_test):
    _, data = _formulaire_rendu(app_test)
    _sql(reg, "DELETE FROM regularisation_lignes WHERE id_reg = ?", (ID_REG,))
    _sql(reg, "DELETE FROM regularisations_charges WHERE id_reg = ?", (ID_REG,))
    reponse = app_test.post('/regularisation/ajouter', data=dict(data, statut='Zzz'))
    assert reponse.status_code == 200 and 'Enregistrement refusé' in _texte(reponse)
    assert _etat_regularisations(reg) == []

def test_v6_guide_statut_forge_ligne_ecartee_message_nominatif_zero_ecriture(reg, app_test):
    _poser_statut(reg, HORS_LISTE)
    avant = _etat_regularisations(reg)
    _, reponse = _post_guide(app_test, reg, 'Zzz')
    html = _texte(reponse)
    assert 'Statut non proposé pour' in html and IDENTITE in html
    assert 'Enregistrement bloqué' not in html and 'inexploitable' not in html
    assert _etat_regularisations(reg) == avant

def test_v7_la_confirmation_nomme_le_statut_qui_change(reg, app_test):
    _poser_statut(reg, HORS_LISTE)
    _, data = _formulaire_rendu(app_test)
    avant = _etat_regularisations(reg)
    reponse = app_test.post('/regularisation/ajouter', data=dict(data, statut=DE_LA_LISTE))
    html = _texte(reponse)
    assert f'Le statut passera de « {HORS_LISTE} » à « {DE_LA_LISTE} »' in html
    assert _etat_regularisations(reg) == avant
    app_test.post('/regularisation/ajouter', data=dict(data, statut=DE_LA_LISTE, confirmer_ecrasement='1'))
    assert _statut_en_base(reg) == DE_LA_LISTE

def test_v7_la_confirmation_ne_parle_pas_du_statut_quand_il_ne_change_pas(reg, app_test):
    _poser_statut(reg, HORS_LISTE)
    _, data = _formulaire_rendu(app_test)
    html = _texte(app_test.post('/regularisation/ajouter', data=data))
    assert 'Une régularisation existe déjà' in html or 'une régularisation existe déjà' in html
    assert 'Le statut passera' not in html

def test_v7_le_declassement_vers_a_regulariser_est_nomme(reg, app_test):
    _, data = _formulaire_rendu(app_test)
    assert _statut_en_base(reg) == DE_LA_LISTE
    html = _texte(app_test.post('/regularisation/ajouter', data=dict(data, statut=DEFAUT_ANCIEN)))
    assert f'Le statut passera de « {DE_LA_LISTE} » à « {DEFAUT_ANCIEN} »' in html
