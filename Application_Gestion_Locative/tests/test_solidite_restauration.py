"""Documentation retirée de la version publique."""
import json
import re
import shutil
import sqlite3

import pytest
from bs4 import BeautifulSoup

from db import backup as bk
from db import core

NOM = 'gestion_backup_20260102_030405_essai.db'
DEPUIS = '02/01/2026 à 03 h 04'
PERTE = (f"Tout ce qui a été saisi depuis le {DEPUIS} sera retiré (loyers, paiements, dépenses, documents). "
         "Une copie de vos données actuelles est gardée.")

@pytest.fixture
def poste(db_test, app_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    dossier = tmp_path / 'sauvegardes'
    dossier.mkdir()
    monkeypatch.setattr(core, 'BACKUP_DIR', str(dossier))
    shutil.copyfile(db_test, dossier / NOM)
    return app_test

def _preparer(client):
    return client.post('/backup/restaurer/preparer', data={'nom_fichier': NOM, 'emplacement': 'legacy'})

def _page(reponse):
    assert reponse.status_code == 200, reponse.status_code
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')

def _texte(element):
    return ' '.join(element.get_text(' ').split())

@pytest.mark.parametrize('nom, date_str, attendu', [
    (NOM, '09/09/2026 09:09', DEPUIS),
    ('gestion_pre_restauration_20260102_030405_2.db', '09/09/2026 09:09', DEPUIS),
    ('gestion_backup_cloture_20260102_030405_ab12.db', '09/09/2026 09:09', DEPUIS),
    ('gestion_backup_essai.db', '09/09/2026 09:08', '09/09/2026 à 09 h 08'),
    ('gestion_backup_20261340_030405_x.db', '09/09/2026 09:08', '09/09/2026 à 09 h 08'),
    ('gestion_backup_essai.db', None, None),
    (None, None, None),
])
def test_date_de_la_saisie_retiree(nom, date_str, attendu):
    assert bk.saisie_depuis(nom, date_str) == attendu

def test_chaque_sauvegarde_listee_porte_sa_date(poste):
    assert [(e['nom'], e['date_saisie']) for e in bk.list_backups_consolides()] == [(NOM, DEPUIS)]

def test_la_question_du_bouton_dit_ce_qui_sera_retire(poste):
    formulaire = _page(poste.get('/backup')).select_one('[data-testid="restaurer-form"]')
    code = formulaire['onsubmit']
    question = json.loads(re.fullmatch(r'return confirm\((".*")\);', code, re.S).group(1))
    assert question.startswith(f'Préparer une restauration depuis « {NOM} » ?\n\n')
    assert PERTE in question and "l'application" in question

def test_la_page_de_confirmation_dit_ce_qui_sera_retire(poste, monkeypatch):
    monkeypatch.setattr('db.retours_restauration.a_confirmer', lambda comparaison: True)
    assert PERTE in _texte(_page(_preparer(poste)))

def test_le_message_apres_la_preparation_le_redit(poste):
    assert _preparer(poste).status_code == 302
    assert PERTE in _texte(_page(poste.get('/backup')))

BANDEAU = '[data-testid="bandeau-restauration"]'
ATTEND = (f"Une restauration attend : au prochain démarrage, tout ce qui a été saisi depuis le {DEPUIS} sera retiré, "
          "y compris ce que vous saisissez maintenant.")
PAGES = ('/', '/flux', '/locataires/LOC-SOL/modifier')

@pytest.fixture
def client(poste, db_test):
    c = sqlite3.connect(db_test)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive) VALUES ('SOC-SOL', 'SCI Fictive', 'IR', 0)")
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
              "VALUES ('BIEN-SOL', 'SOC-SOL', '1 rue Fictive', 30.0, 0)")
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire) "
              "VALUES ('LOC-SOL', 'Locataire Fictif', 'BIEN-SOL', '2026-01-01', 'Actif')")
    c.commit()
    c.close()
    return poste

def _bandeau(client, adresse):
    return _page(client.get(adresse, follow_redirects=True)).select_one(BANDEAU)

@pytest.mark.parametrize('adresse', PAGES)
def test_le_bandeau_est_sur_la_page_tant_que_la_restauration_attend(client, adresse):
    assert _bandeau(client, adresse) is None
    assert _preparer(client).status_code == 302
    bandeau = _bandeau(client, adresse)
    assert bandeau is not None and ATTEND in _texte(bandeau)
    assert 'd-print-none' in bandeau.get('class', [])
    formulaire = bandeau.select_one('form')
    assert formulaire['method'] == 'post' and formulaire['action'] == '/backup/restaurer/annuler'
    assert formulaire.select_one('input[name="csrf_token"]')['value']
    assert 'Annuler la restauration' in _texte(formulaire)

def test_pas_de_bandeau_dans_une_carte_ni_sur_la_page_sauvegardes(client):
    assert _preparer(client).status_code == 302
    assert _bandeau(client, '/locataires/LOC-SOL/modifier?carte_interne=1') is None
    assert _bandeau(client, '/backup') is None

def test_annuler_depuis_le_bandeau(client):
    assert _preparer(client).status_code == 302
    formulaire = _bandeau(client, '/flux').select_one('form')
    champs = {c['name']: c.get('value', '') for c in formulaire.select('input[name]')}
    assert client.post(formulaire['action'], data=champs).status_code == 302
    assert bk.lire_marqueur_restauration() is None and _bandeau(client, '/flux') is None

@pytest.mark.parametrize('contenu', ['{', '[1]'])
def test_marqueur_illisible_page_affichee_sans_bandeau(client, contenu):
    with open(bk._chemin_marqueur_en_attente(), 'w', encoding='utf-8') as f:
        f.write(contenu)
    assert _bandeau(client, '/flux') is None

def test_panne_de_lecture_page_affichee_sans_bandeau(client, monkeypatch):
    def panne():
        raise OSError('lecture impossible (fictive)')
    monkeypatch.setattr(bk, 'lire_marqueur_restauration', panne)
    assert _bandeau(client, '/flux') is None

FERMER = 'Fermez la fenêtre noire du logiciel (pas seulement cette page), puis relancez-le.'

def test_la_page_sauvegardes_dit_quelle_fenetre_fermer(poste):
    with open(bk._chemin_marqueur_en_attente(), 'w', encoding='utf-8') as f:
        json.dump({'nom_origine': NOM, 'horodatage': '2026-01-05T14:30:12.000001'}, f)
    page = _texte(_page(poste.get('/backup')))
    assert f'Sauvegarde choisie : {NOM} , préparée le 05/01/2026 à 14 h 30.' in page
    assert FERMER in page and 'candidate' not in page
    assert f'tout ce qui a été saisi depuis le {DEPUIS} sera retiré, y compris ce que vous saisissez maintenant.' in page

def test_le_message_apres_la_preparation_dit_quelle_fenetre_fermer(poste):
    assert _preparer(poste).status_code == 302
    page = _texte(_page(poste.get('/backup')))
    assert f'gardée. {FERMER}' in page and 'FERMEZ ET RELANCEZ' not in page

def test_marqueur_sans_date_lisible(client):
    with open(bk._chemin_marqueur_en_attente(), 'w', encoding='utf-8') as f:
        json.dump({'nom_origine': 'ancienne.db'}, f)
    assert 'tout ce qui a été saisi depuis cette sauvegarde sera retiré' in _texte(_bandeau(client, '/flux'))
