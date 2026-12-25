"""Documentation retirée de la version publique."""
import json
import os
import shutil
import sqlite3
import time

import pytest

from db import backup as db_backup
from db import core as db_core

@pytest.fixture
def legacy_dir(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    d = tmp_path / 'legacy_backups'
    monkeypatch.setattr(db_core, 'BACKUP_DIR', str(d))
    return str(d)

def _creer_backup_bidon(dossier, nom, contenu=b'faux_contenu_sauvegarde', age_secondes=0):
    os.makedirs(dossier, exist_ok=True)
    chemin = os.path.join(dossier, nom)
    with open(chemin, 'wb') as f:
        f.write(contenu)
    if age_secondes:
        t = time.time() - age_secondes
        os.utime(chemin, (t, t))
    return chemin

def _copier_base_test(db_test_path, dest_path, extra_sql=None):
    """Documentation retirée de la version publique."""
    shutil.copyfile(db_test_path, dest_path)
    if extra_sql:
        conn = sqlite3.connect(dest_path)
        conn.execute(extra_sql)
        conn.commit()
        conn.close()
    return dest_path

def test_destination_defaut_derivee_hors_dossier_applicatif(db_test):
    defaut = db_backup.destination_backup_defaut()
    assert defaut.endswith('Sauvegardes gestion locative')
    assert not defaut.startswith(db_core.BASE_DIR)

def test_valider_destination_chemin_vide_refuse(db_test):
    resultat = db_backup.valider_destination_backup('')
    assert resultat['ok'] is False
    assert 'erreur' in resultat

def test_valider_destination_creable_et_inscriptible_accepte_sans_creer(db_test, tmp_path):
    cible = tmp_path / 'nouveau_dossier_sauvegardes'
    resultat = db_backup.valider_destination_backup(str(cible))
    assert resultat['ok'] is True
    assert resultat['existe_deja'] is False

    assert not cible.exists()

def test_valider_destination_existante_inscriptible_accepte(db_test, tmp_path):
    cible = tmp_path / 'dossier_deja_present'
    cible.mkdir()
    resultat = db_backup.valider_destination_backup(str(cible))
    assert resultat['ok'] is True
    assert resultat['existe_deja'] is True

def test_valider_destination_parent_inexistant_refuse(db_test, tmp_path):
    cible = tmp_path / 'a' / 'b' / 'c'
    resultat = db_backup.valider_destination_backup(str(cible))
    assert resultat['ok'] is False

def test_valider_destination_dans_dossier_applicatif_avertissement(db_test):
    resultat = db_backup.valider_destination_backup(db_core.BASE_DIR)
    assert resultat['ok'] is True
    assert resultat['avertissement_dans_app'] is True

def test_valider_destination_hors_dossier_applicatif_pas_avertissement(db_test, tmp_path):
    resultat = db_backup.valider_destination_backup(str(tmp_path))
    assert resultat['ok'] is True
    assert resultat['avertissement_dans_app'] is False

def test_valider_destination_non_inscriptible_refuse(db_test, tmp_path, monkeypatch):
    cible = tmp_path / 'dossier_protege'
    cible.mkdir()
    monkeypatch.setattr(db_backup, '_tester_ecriture_dossier', lambda d: False)
    resultat = db_backup.valider_destination_backup(str(cible))
    assert resultat['ok'] is False

def test_valider_destination_existe_mais_pas_un_dossier_refuse(db_test, tmp_path):
    fichier = tmp_path / 'ceci_est_un_fichier.txt'
    fichier.write_text('contenu')
    resultat = db_backup.valider_destination_backup(str(fichier))
    assert resultat['ok'] is False

def test_definir_destination_backup_enregistre_le_parametre(db_test, tmp_path):
    cible = tmp_path / 'mes_sauvegardes'
    resultat = db_backup.definir_destination_backup(str(cible))
    assert resultat['ok'] is True
    from database import get_parametre
    assert get_parametre('backup_destination', '') == str(cible)

def test_definir_destination_backup_echec_ne_touche_pas_le_parametre(db_test):
    from database import get_parametre, set_parametre
    set_parametre('backup_destination', 'valeur_initiale')
    resultat = db_backup.definir_destination_backup('')
    assert resultat['ok'] is False
    assert get_parametre('backup_destination', '') == 'valeur_initiale'

def test_resoudre_destination_priorite_parametre_explicite(db_test, tmp_path):
    cible = tmp_path / 'destination_choisie'
    db_backup.definir_destination_backup(str(cible))
    assert db_backup.resoudre_destination_backup() == str(cible)

def test_resoudre_destination_pytest_sans_parametre_repli_legacy(db_test, legacy_dir):

    assert db_backup.resoudre_destination_backup() == db_core.BACKUP_DIR

def test_resoudre_destination_hors_pytest_utilise_le_defaut(db_test, tmp_path, monkeypatch):
    faux_base_dir = tmp_path / 'ProjetsIA' / 'GestionLocative' / 'Application_Gestion_Locative'
    monkeypatch.setattr(db_core, 'BASE_DIR', str(faux_base_dir))
    monkeypatch.setattr(db_core, '_pytest_est_actif', lambda: False)
    resultat = db_backup.resoudre_destination_backup()
    assert resultat == str(tmp_path / 'ProjetsIA' / 'Sauvegardes gestion locative')

def test_backup_db_ecrit_vers_destination_configuree(db_test, tmp_path, legacy_dir):
    cible = tmp_path / 'destination_backup_test'
    db_backup.definir_destination_backup(str(cible))
    chemin = db_backup.backup_db()
    assert chemin is not None
    assert os.path.normcase(os.path.abspath(os.path.dirname(chemin))) == \
        os.path.normcase(os.path.abspath(str(cible)))
    assert os.path.exists(chemin)
    assert not os.path.exists(legacy_dir) or not os.listdir(legacy_dir)

def test_backup_db_sans_destination_configuree_utilise_legacy_pendant_tests(db_test, legacy_dir):
    chemin = db_backup.backup_db()
    assert chemin is not None
    assert os.path.normcase(os.path.abspath(os.path.dirname(chemin))) == \
        os.path.normcase(os.path.abspath(legacy_dir))

def test_list_backups_consolides_fusionne_deux_emplacements(db_test, tmp_path, legacy_dir):
    _creer_backup_bidon(legacy_dir, 'gestion_backup_20260101_000000.db')
    cible = tmp_path / 'destination_test_liste'
    db_backup.definir_destination_backup(str(cible))
    _creer_backup_bidon(str(cible), 'gestion_backup_20260102_000000.db')

    liste = db_backup.list_backups_consolides()
    par_nom = {e['nom']: e['emplacement'] for e in liste}
    assert par_nom.get('gestion_backup_20260101_000000.db') == 'legacy'
    assert par_nom.get('gestion_backup_20260102_000000.db') == 'configure'
    assert len(liste) == 2

    assert liste[0]['nom'] == 'gestion_backup_20260102_000000.db'

def test_list_backups_consolides_inclut_copies_de_securite(db_test, legacy_dir):
    _creer_backup_bidon(legacy_dir, 'gestion_pre_restauration_20260101_000000.db')
    liste = db_backup.list_backups_consolides()
    assert len(liste) == 1
    assert liste[0]['type'] == 'copie_securite'

def test_list_backups_consolides_pas_de_doublon_si_meme_dossier(db_test, legacy_dir):
    _creer_backup_bidon(legacy_dir, 'gestion_backup_20260111_000000.db')
    liste = db_backup.list_backups_consolides()
    assert len(liste) == 1

def test_list_backups_legacy_inchange(db_test, legacy_dir):
    """Documentation retirée de la version publique."""
    _creer_backup_bidon(legacy_dir, 'gestion_backup_20260103_000000.db')
    resultat = db_backup.list_backups()
    assert len(resultat) == 1
    assert 'nom' in resultat[0] and 'emplacement' not in resultat[0]

def test_supprimer_backup_fonction(db_test, legacy_dir):
    chemin = _creer_backup_bidon(legacy_dir, 'gestion_backup_20260105_000000.db')
    assert db_backup.supprimer_backup('gestion_backup_20260105_000000.db', 'legacy') is True
    assert not os.path.exists(chemin)

def test_supprimer_backup_introuvable_ne_supprime_rien(db_test, legacy_dir):
    assert db_backup.supprimer_backup('inexistant.db', 'legacy') is False

def test_route_backup_supprimer(app_test, db_test, legacy_dir):
    chemin = _creer_backup_bidon(legacy_dir, 'gestion_backup_20260106_000000.db')
    resp = app_test.post('/backup/supprimer', data={
        'nom_fichier': 'gestion_backup_20260106_000000.db',
        'emplacement': 'legacy',
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert not os.path.exists(chemin)

def test_route_backup_supprimer_introuvable_flash_erreur(app_test, db_test, legacy_dir):
    resp = app_test.post('/backup/supprimer', data={
        'nom_fichier': 'ne_existe_pas.db',
        'emplacement': 'legacy',
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert 'introuvable' in resp.get_data(as_text=True).lower()

def test_template_supprimer_exige_confirmation_js():
    chemin = os.path.join(os.path.dirname(__file__), '..', 'templates', 'backup.html')
    with open(chemin, encoding='utf-8') as f:
        source = f.read()
    assert 'onsubmit="return confirm(' in source
    assert 'Supprimer définitivement' in source

    assert 'Nettoyer les anciennes' not in source
    assert 'value="nettoyer"' not in source

def test_alerte_plus_de_20_sauvegardes(app_test, db_test, legacy_dir):
    for i in range(21):
        _creer_backup_bidon(legacy_dir, f'gestion_backup_202601{i:02d}_000000.db')
    resp = app_test.get('/backup')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'sauvegardes</strong> enregistrées' in html

def test_pas_alerte_si_20_ou_moins(app_test, db_test, legacy_dir):
    for i in range(20):
        _creer_backup_bidon(legacy_dir, f'gestion_backup_202601{i:02d}_000000.db')
    resp = app_test.get('/backup')
    html = resp.get_data(as_text=True)
    assert 'sauvegardes</strong> enregistrées' not in html

def test_post_sauvegarder_conserve_les_anciennes_sauvegardes(app_test, db_test, legacy_dir):
    vieux = _creer_backup_bidon(legacy_dir, 'gestion_backup_20200101_000000.db', age_secondes=400 * 86400)
    resp = app_test.post('/backup', data={'action': 'sauvegarder'}, follow_redirects=True)
    assert resp.status_code == 200
    assert os.path.exists(vieux)

def test_action_nettoyer_nexiste_plus(app_test, db_test, legacy_dir):
    vieux = _creer_backup_bidon(legacy_dir, 'gestion_backup_20200102_000000.db', age_secondes=400 * 86400)
    resp = app_test.post('/backup', data={'action': 'nettoyer'}, follow_redirects=True)
    assert resp.status_code == 200
    assert os.path.exists(vieux)

def test_route_sauvegarder_ecrit_vers_destination_configuree(app_test, db_test, tmp_path, legacy_dir):
    cible = tmp_path / 'dest_route_backup'
    db_backup.definir_destination_backup(str(cible))
    resp = app_test.post('/backup', data={'action': 'sauvegarder'}, follow_redirects=True)
    assert resp.status_code == 200
    fichiers = os.listdir(str(cible))
    assert any(f.startswith('gestion_backup_') for f in fichiers)
    assert not os.path.exists(legacy_dir) or not os.listdir(legacy_dir)

def test_route_definir_destination_succes(app_test, db_test, tmp_path):
    cible = tmp_path / 'dest_via_route'
    resp = app_test.post('/backup', data={
        'action': 'definir_destination', 'destination': str(cible),
    }, follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'enregistrée' in html
    from database import get_parametre
    assert get_parametre('backup_destination', '') == str(cible)

def test_route_definir_destination_dans_app_avertit(app_test, db_test):
    resp = app_test.post('/backup', data={
        'action': 'definir_destination', 'destination': db_core.BASE_DIR,
    }, follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'ATTENTION' in html

def test_preparer_restauration_candidat_sain_ecrit_marqueur(db_test, tmp_path):
    candidat = _copier_base_test(db_test, str(tmp_path / 'candidat_sain.db'))
    resultat = db_backup.preparer_restauration(candidat)
    assert resultat['ok'] is True
    marqueur = db_backup.lire_marqueur_restauration()
    assert marqueur is not None
    assert marqueur['nom_origine'] == 'candidat_sain.db'
    assert marqueur['sha256'] == resultat['marqueur']['sha256']
    assert marqueur['taille_octets'] > 0

def test_preparer_restauration_candidat_introuvable_refuse(db_test, tmp_path):
    resultat = db_backup.preparer_restauration(str(tmp_path / 'nexiste_pas.db'))
    assert resultat['ok'] is False
    assert db_backup.lire_marqueur_restauration() is None

def test_preparer_restauration_candidat_corrompu_refuse_sans_marqueur(db_test, tmp_path):
    candidat = tmp_path / 'candidat_corrompu.db'
    candidat.write_bytes(b'ceci n est pas une base sqlite valide ' * 20)
    resultat = db_backup.preparer_restauration(str(candidat))
    assert resultat['ok'] is False
    assert resultat['motif']
    assert db_backup.lire_marqueur_restauration() is None

def test_preparer_restauration_remplace_marqueur_precedent(db_test, tmp_path):
    candidat1 = _copier_base_test(db_test, str(tmp_path / 'candidat1.db'))
    candidat2 = _copier_base_test(db_test, str(tmp_path / 'candidat2.db'))
    db_backup.preparer_restauration(candidat1)
    db_backup.preparer_restauration(candidat2)
    marqueur = db_backup.lire_marqueur_restauration()
    assert marqueur['nom_origine'] == 'candidat2.db'

def test_annuler_restauration_en_attente(db_test, tmp_path):
    candidat = _copier_base_test(db_test, str(tmp_path / 'candidat3.db'))
    db_backup.preparer_restauration(candidat)
    assert db_backup.lire_marqueur_restauration() is not None
    assert db_backup.annuler_restauration_en_attente() is True
    assert db_backup.lire_marqueur_restauration() is None

    assert db_backup.annuler_restauration_en_attente() is False

def test_bascule_aucun_marqueur_ne_fait_rien(db_test, legacy_dir):
    resultat = db_backup.executer_bascule_restauration_si_necessaire()
    assert resultat == {'effectuee': False}

def test_bascule_succes_swap_et_copie_securite(db_test, legacy_dir, tmp_path):
    candidat = _copier_base_test(
        db_test, str(tmp_path / 'candidat_ok.db'),
        extra_sql="INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) "
                  "VALUES ('marqueur_test_candidat','oui','')",
    )
    resultat_prep = db_backup.preparer_restauration(candidat)
    assert resultat_prep['ok'] is True

    resultat = db_backup.executer_bascule_restauration_si_necessaire()
    assert resultat['effectuee'] is True
    assert resultat['ok'] is True
    assert resultat['copie_securite'] is not None
    assert os.path.exists(resultat['copie_securite'])
    assert os.path.basename(resultat['copie_securite']).startswith('gestion_pre_restauration_')

    assert db_backup.lire_marqueur_restauration() is None

    conn = sqlite3.connect(db_core.DB_PATH)
    valeur = conn.execute(
        "SELECT valeur FROM parametres WHERE cle='marqueur_test_candidat'"
    ).fetchone()
    conn.close()
    assert valeur is not None and valeur[0] == 'oui'

def test_bascule_hash_modifie_abandon_propre(db_test, legacy_dir, tmp_path):
    candidat = _copier_base_test(db_test, str(tmp_path / 'candidat_modifie.db'))
    resultat_prep = db_backup.preparer_restauration(candidat)
    sha_original = resultat_prep['marqueur']['sha256']

    conn = sqlite3.connect(candidat)
    conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) "
                 "VALUES ('modifie_apres_prep','oui','')")
    conn.commit()
    conn.close()

    avant = open(db_core.DB_PATH, 'rb').read()

    resultat = db_backup.executer_bascule_restauration_si_necessaire()
    assert resultat['effectuee'] is True
    assert resultat['ok'] is False
    assert resultat['motif']

    apres = open(db_core.DB_PATH, 'rb').read()
    assert avant == apres

    assert db_backup.lire_marqueur_restauration() is None
    echec = db_backup.lire_marqueur_echec_restauration()
    assert echec is not None
    assert echec['sha256'] == sha_original
    assert echec['motif']

def test_bascule_candidat_corrompu_apres_preparation_abandon_propre(db_test, legacy_dir, tmp_path):
    candidat = _copier_base_test(db_test, str(tmp_path / 'candidat_devient_corrompu.db'))
    db_backup.preparer_restauration(candidat)

    with open(candidat, 'r+b') as f:
        f.seek(20)
        f.write(b'\x00' * 200)

    avant = open(db_core.DB_PATH, 'rb').read()
    resultat = db_backup.executer_bascule_restauration_si_necessaire()
    assert resultat['ok'] is False
    apres = open(db_core.DB_PATH, 'rb').read()
    assert avant == apres
    assert db_backup.lire_marqueur_echec_restauration() is not None

def test_bascule_candidat_disparu_abandon_propre(db_test, legacy_dir, tmp_path):
    candidat = _copier_base_test(db_test, str(tmp_path / 'candidat_a_supprimer.db'))
    db_backup.preparer_restauration(candidat)
    os.remove(candidat)

    resultat = db_backup.executer_bascule_restauration_si_necessaire()
    assert resultat['ok'] is False
    assert db_backup.lire_marqueur_echec_restauration() is not None

def test_bascule_marqueur_json_tronque_devient_echec_visible(db_test, legacy_dir):
    """Documentation retirée de la version publique."""
    chemin_attente = db_backup._chemin_marqueur_en_attente()
    os.makedirs(os.path.dirname(chemin_attente), exist_ok=True)
    with open(chemin_attente, 'w', encoding='utf-8') as f:
        f.write('{"chemin_candidat": "C:/quelque/part", "sha')

    avant = open(db_core.DB_PATH, 'rb').read()
    resultat = db_backup.executer_bascule_restauration_si_necessaire()
    apres = open(db_core.DB_PATH, 'rb').read()

    assert resultat['effectuee'] is True
    assert resultat['ok'] is False
    assert avant == apres
    assert not os.path.exists(chemin_attente)
    echec = db_backup.lire_marqueur_echec_restauration()
    assert echec is not None
    assert 'illisible' in echec['motif']

def test_bascule_marqueur_json_non_objet_devient_echec_visible(db_test, legacy_dir):
    """Documentation retirée de la version publique."""
    chemin_attente = db_backup._chemin_marqueur_en_attente()
    os.makedirs(os.path.dirname(chemin_attente), exist_ok=True)
    with open(chemin_attente, 'w', encoding='utf-8') as f:
        f.write('["a", "b"]')

    assert db_backup.lire_marqueur_restauration() is None

    resultat = db_backup.executer_bascule_restauration_si_necessaire()
    assert resultat['effectuee'] is True
    assert resultat['ok'] is False
    assert not os.path.exists(chemin_attente)
    assert db_backup.lire_marqueur_echec_restauration() is not None

def test_copie_securite_repli_legacy_quand_destination_injoignable(
    db_test, legacy_dir, tmp_path, monkeypatch,
):
    """Documentation retirée de la version publique."""
    bloqueur = tmp_path / 'bloqueur'
    bloqueur.write_text('x')
    monkeypatch.setattr(
        db_backup, 'resoudre_destination_backup',
        lambda: str(bloqueur / 'sous_dossier_impossible'),
    )
    candidat = _copier_base_test(db_test, str(tmp_path / 'candidat_repli.db'))
    db_backup.preparer_restauration(candidat)

    resultat = db_backup.executer_bascule_restauration_si_necessaire()
    assert resultat['ok'] is True
    assert resultat['copie_securite'] is not None
    assert os.path.dirname(resultat['copie_securite']) == legacy_dir

    assert not os.path.exists(str(bloqueur / 'sous_dossier_impossible'))

def test_bascule_double_echec_copie_securite_abandon_base_intacte(
    db_test, legacy_dir, tmp_path, monkeypatch,
):
    """Documentation retirée de la version publique."""
    bloqueur = tmp_path / 'bloqueur2'
    bloqueur.write_text('x')
    monkeypatch.setattr(
        db_backup, 'resoudre_destination_backup',
        lambda: str(bloqueur / 'impossible_a'),
    )
    monkeypatch.setattr(db_core, 'BACKUP_DIR', str(bloqueur / 'impossible_b'))
    candidat = _copier_base_test(db_test, str(tmp_path / 'candidat_sans_filet.db'))
    db_backup.preparer_restauration(candidat)

    avant = open(db_core.DB_PATH, 'rb').read()
    resultat = db_backup.executer_bascule_restauration_si_necessaire()
    apres = open(db_core.DB_PATH, 'rb').read()

    assert resultat['effectuee'] is True
    assert resultat['ok'] is False
    assert 'copie de sécurité' in resultat['motif']
    assert avant == apres
    assert db_backup.lire_marqueur_restauration() is None
    assert db_backup.lire_marqueur_echec_restauration() is not None

def test_finaliser_journal_restauration_ecrit_parametre_et_journal(db_test, legacy_dir, tmp_path):
    candidat = _copier_base_test(db_test, str(tmp_path / 'candidat_finalise.db'))
    db_backup.preparer_restauration(candidat)
    resultat = db_backup.executer_bascule_restauration_si_necessaire()
    assert resultat['ok'] is True

    import database
    database.init_db()

    db_backup.finaliser_journal_restauration(resultat)

    from database import get_parametre, fetchone
    valeur = get_parametre('derniere_restauration', '')
    assert valeur
    info = json.loads(valeur)
    assert info['nom_origine'] == 'candidat_finalise.db'

    ligne = fetchone(
        "SELECT * FROM journal_audit WHERE type_action='restauration' "
        "ORDER BY id_action DESC LIMIT 1"
    )
    assert ligne is not None
    assert 'candidat_finalise.db' in ligne['description']

def test_finaliser_journal_restauration_noop_si_echec_ou_absent(db_test):
    from database import get_parametre
    db_backup.finaliser_journal_restauration({'effectuee': True, 'ok': False, 'motif': 'x'})
    assert get_parametre('derniere_restauration', '') == ''
    db_backup.finaliser_journal_restauration({'effectuee': False})
    assert get_parametre('derniere_restauration', '') == ''
    db_backup.finaliser_journal_restauration(None)
    assert get_parametre('derniere_restauration', '') == ''

def test_route_preparer_puis_annuler(app_test, db_test, legacy_dir):
    nom = 'gestion_backup_20260107_000000.db'
    chemin = os.path.join(legacy_dir, nom)
    os.makedirs(legacy_dir, exist_ok=True)
    shutil.copyfile(db_test, chemin)

    resp = app_test.post('/backup/restaurer/preparer',
                          data={'nom_fichier': nom, 'emplacement': 'legacy'},
                          follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'relancez' in html.lower()

    marqueur = db_backup.lire_marqueur_restauration()
    assert marqueur is not None
    assert marqueur['nom_origine'] == nom

    resp2 = app_test.get('/backup')
    html2 = resp2.get_data(as_text=True)
    assert 'restauration est prête' in html2.lower()

    resp3 = app_test.post('/backup/restaurer/annuler', follow_redirects=True)
    assert resp3.status_code == 200
    assert db_backup.lire_marqueur_restauration() is None

def test_route_preparer_candidat_corrompu_refuse(app_test, db_test, legacy_dir):
    nom = 'gestion_backup_20260108_000000.db'
    chemin = os.path.join(legacy_dir, nom)
    os.makedirs(legacy_dir, exist_ok=True)
    with open(chemin, 'wb') as f:
        f.write(b'PAS UNE BASE SQLITE VALIDE' * 20)

    resp = app_test.post('/backup/restaurer/preparer',
                          data={'nom_fichier': nom, 'emplacement': 'legacy'},
                          follow_redirects=True)
    assert resp.status_code == 200
    assert db_backup.lire_marqueur_restauration() is None
    assert 'refusée' in resp.get_data(as_text=True).lower()

def test_route_preparer_nom_inconnu_refuse(app_test, db_test, legacy_dir):
    resp = app_test.post('/backup/restaurer/preparer',
                          data={'nom_fichier': 'inconnu.db', 'emplacement': 'legacy'},
                          follow_redirects=True)
    assert resp.status_code == 200
    assert db_backup.lire_marqueur_restauration() is None
    assert 'introuvable' in resp.get_data(as_text=True).lower()

def test_route_affiche_echec_et_permet_de_fermer(app_test, db_test, legacy_dir, tmp_path):
    candidat = _copier_base_test(db_test, str(tmp_path / 'candidat_echec_route.db'))
    db_backup.preparer_restauration(candidat)
    conn = sqlite3.connect(candidat)
    conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('x','y','')")
    conn.commit()
    conn.close()
    resultat = db_backup.executer_bascule_restauration_si_necessaire()
    assert resultat['ok'] is False

    resp = app_test.get('/backup')
    html = resp.get_data(as_text=True)
    assert 'échoué' in html.lower()

    resp2 = app_test.post('/backup/restaurer/effacer-erreur', follow_redirects=True)
    assert resp2.status_code == 200
    assert db_backup.lire_marqueur_echec_restauration() is None

def test_route_backup_affiche_emplacement_dans_tableau(app_test, db_test, legacy_dir):
    _creer_backup_bidon(legacy_dir, 'gestion_backup_20260110_000000.db')
    resp = app_test.get('/backup')
    html = resp.get_data(as_text=True)
    assert 'Historique (dossier applicatif)' in html

def test_route_backup_telecharger_legacy(app_test, db_test, legacy_dir):
    contenu = b'contenu_bidon_sauvegarde_telechargement'
    _creer_backup_bidon(legacy_dir, 'gestion_backup_20260112_000000.db', contenu=contenu)
    resp = app_test.get('/backup/telecharger/gestion_backup_20260112_000000.db')
    assert resp.status_code == 200
    assert resp.data == contenu

def test_route_backup_telecharger_destination_configuree(app_test, db_test, tmp_path, legacy_dir):
    cible = tmp_path / 'dest_telechargement'
    db_backup.definir_destination_backup(str(cible))
    contenu = b'contenu_bidon_destination_configuree'
    _creer_backup_bidon(str(cible), 'gestion_backup_20260113_000000.db', contenu=contenu)
    resp = app_test.get('/backup/telecharger/gestion_backup_20260113_000000.db')
    assert resp.status_code == 200
    assert resp.data == contenu

def test_route_backup_telecharger_inconnu_404(app_test, db_test, legacy_dir):
    resp = app_test.get('/backup/telecharger/gestion_backup_inexistant.db')
    assert resp.status_code == 404

def test_route_backup_affiche_derniere_restauration_apres_finalisation(
    app_test, db_test, legacy_dir, tmp_path,
):
    """Documentation retirée de la version publique."""
    candidat = _copier_base_test(db_test, str(tmp_path / 'candidat_affiche.db'))
    db_backup.preparer_restauration(candidat)
    resultat = db_backup.executer_bascule_restauration_si_necessaire()
    assert resultat['ok'] is True

    import database
    database.init_db()
    db_backup.finaliser_journal_restauration(resultat)

    resp = app_test.get('/backup')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'Dernière restauration effectuée avec succès' in html
    assert 'candidat_affiche.db' in html
