"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from tests.test_mission_r17_formulaire_bien_allege import _get_bien_row, _seed_societe

IDENT = 'BIEN-MAJORE'

def _fiche(reference, majore):
    return {
        'id_bien': IDENT, 'id_societe': 'SOC-R17', 'adresse_numero_rue': '1 rue Test', 'adresse_code_postal': '75020',
        'adresse_ville': 'Paris', 'type_lot': 'Appartement', 'regime_location': 'Vide', 'statut_bien': 'Loué',
        'loyer_hc_base': '850', 'loyer_reference': reference, 'loyer_reference_majore': majore,
    }

def _creer(app_test, db_test, reference='600', majore=''):
    _seed_societe(db_test)
    assert app_test.post('/biens/ajouter', data=_fiche(reference, majore)).status_code == 302
    app_test.get(f'/biens/{IDENT}/modifier')

def _modifier(app_test, reference, majore):
    reponse = app_test.post(f'/biens/{IDENT}/modifier', data=_fiche(reference, majore), follow_redirects=True)
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

@pytest.mark.parametrize('majore_cree,majore_renvoye,reference,attendu,texte', [
    ('', '720.00', '620', 74400, 'calculé automatiquement à 744,00'),
    ('735', '735.00', '620', 73500, 'Référence changée : vérifiez le majoré de l’arrêté'),
    ('', '720.00', '600', 72000, ''),
    ('', '750.00', '620', 75000, ''),
    ('', '', '620', 74400, 'calculé automatiquement à 744,00'),
], ids=['calcule_suit', 'tape_garde', 'reference_inchangee', 'nouveau_majore', 'vide'])
def test_le_majore_suit_la_reference(app_test, db_test, majore_cree, majore_renvoye, reference, attendu, texte):
    _creer(app_test, db_test, majore=majore_cree)
    page = _modifier(app_test, reference, majore_renvoye)
    bien = _get_bien_row(db_test, IDENT)
    assert (bien['loyer_reference'], bien['loyer_reference_majore']) == (int(reference) * 100, attendu)
    if texte:
        assert texte in page
    else:
        assert 'Référence changée' not in page and 'calculé automatiquement' not in page
    with sqlite3.connect(db_test) as c:
        assert c.execute('SELECT loyer_hc_base FROM biens WHERE id_bien=?', (IDENT,)).fetchone()[0] == 85000
