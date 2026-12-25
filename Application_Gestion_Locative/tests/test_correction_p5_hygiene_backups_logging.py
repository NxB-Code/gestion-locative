"""Documentation retirée de la version publique."""
from __future__ import annotations

import csv
import importlib
import logging
import os
import sys
import threading
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pytest

def test_T1_garde_fou_appels_concurrents_un_seul_backup(db_test):
    """Documentation retirée de la version publique."""
    from db import core as db_core

    db_core.reset_backup_auto_garde_fou_pour_tests()

    avant = set(os.listdir(db_core.BACKUP_DIR)) if os.path.exists(db_core.BACKUP_DIR) else set()

    resultats = []
    erreurs = []

    def worker():
        try:
            r = db_core.backup_db_auto(intervalle_secondes=86400)
            resultats.append(r)
        except Exception as e:  # noqa: BLE001
            erreurs.append(e)

    threads = [threading.Thread(target=worker) for _ in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not erreurs, f"Erreurs concurrentes : {erreurs}"

    apres = set(os.listdir(db_core.BACKUP_DIR))
    nouveaux = apres - avant
    nouveaux_auto = {f for f in nouveaux if f.startswith('gestion_backup_') and f.endswith('.db')}

    assert len(nouveaux_auto) <= 1, (
        f"Garde-fou casse : {len(nouveaux_auto)} backups auto crees au lieu de 1 max. "
        f"Liste : {nouveaux_auto}"
    )

    chemins_non_none = [r for r in resultats if r is not None]
    assert len(chemins_non_none) == 1, (
        f"Exactement 1 thread devrait obtenir le chemin du backup, recu : {len(chemins_non_none)}"
    )

def test_T2_garde_fou_force_true_autorise_backup_explicite(db_test):
    """Documentation retirée de la version publique."""
    from db import core as db_core

    db_core.reset_backup_auto_garde_fou_pour_tests()

    chemin1 = db_core.backup_db_auto(intervalle_secondes=86400)
    assert chemin1 is not None, "Premier backup auto devrait reussir"

    chemin2 = db_core.backup_db_auto(intervalle_secondes=86400)
    assert chemin2 is None, "Garde-fou doit refuser le 2e backup auto sans force"

    import time as _t
    _t.sleep(1.1)
    chemin3 = db_core.backup_db_auto(intervalle_secondes=86400, force=True)
    assert chemin3 is not None, "force=True doit creer un backup malgre le garde-fou"
    assert chemin3 != chemin1, "force=True doit creer un fichier distinct"

def _creer_faux_backups(repertoire: Path, nb_jours: int = 35, par_jour: int = 6) -> list[str]:
    """Documentation retirée de la version publique."""
    repertoire.mkdir(parents=True, exist_ok=True)
    noms = []
    base = datetime.now()
    for j in range(nb_jours):
        jour = base - timedelta(days=j)
        for h in range(par_jour):
            dt = jour.replace(hour=h, minute=0, second=0, microsecond=0)
            nom = f"gestion_backup_{dt.strftime('%Y%m%d_%H%M%S')}.db"
            (repertoire / nom).write_bytes(b'fake_backup_content_')
            noms.append(nom)

    for nom_manuel in (
        'gestion_avant_centimes.db',
        'gestion_avant_nettoyage_20260330_165950.db',
        'gestion_backup_avant_correction_report.db',
    ):
        (repertoire / nom_manuel).write_bytes(b'manuel')
        noms.append(nom_manuel)
    return noms

def test_T3_dry_run_ne_supprime_rien(tmp_path):
    """Documentation retirée de la version publique."""
    from scripts import purger_backups_legacy as pbl

    rep = tmp_path / 'backups'
    _creer_faux_backups(rep, nb_jours=10, par_jour=4)
    avant = set(os.listdir(rep))
    journal = tmp_path / 'journal.csv'

    stats = pbl.executer_purge(repertoire=rep, journal_path=journal, apply=False)
    apres = set(os.listdir(rep))

    assert apres == avant, "DRY-RUN ne doit rien supprimer"
    assert stats['mode'] == 'dry-run'
    assert stats['total_supprimes_effectifs'] == 0
    assert stats['total_supprimes_planifies'] > 0, (
        "Avec 40 backups auto sur 10 jours, certains devraient etre planifies a supprimer"
    )
    assert journal.exists()

def test_T4_apply_supprime_selon_regles(tmp_path):
    """Documentation retirée de la version publique."""
    from scripts import purger_backups_legacy as pbl

    rep = tmp_path / 'backups'
    _creer_faux_backups(rep, nb_jours=35, par_jour=6)
    journal = tmp_path / 'journal.csv'

    avant = set(os.listdir(rep))
    nb_avant = len(avant)
    nb_manuels_avant = sum(1 for n in avant if not n.startswith('gestion_backup_2'))

    stats = pbl.executer_purge(
        repertoire=rep, journal_path=journal, apply=True,
        nb_recents_a_conserver=5, nb_jours_quotidien=30,
    )
    apres = set(os.listdir(rep))

    manuels_apres = {n for n in apres if not n.startswith('gestion_backup_2')}
    assert len(manuels_apres) == nb_manuels_avant, (
        f"Manuels avant={nb_manuels_avant}, apres={len(manuels_apres)} : tous doivent etre conserves"
    )

    assert stats['total_supprimes_effectifs'] > 0
    assert len(apres) < nb_avant

    auto_apres = [n for n in apres if n.startswith('gestion_backup_2')]
    assert len(auto_apres) <= 36, (
        f"Trop de backups auto conserves : {len(auto_apres)} (attendu ≤ 36)"
    )
    assert len(auto_apres) >= 5, (
        f"Pas assez de backups auto conserves : {len(auto_apres)} (attendu ≥ 5)"
    )

def test_T5_journal_csv_entete_et_lignes(tmp_path):
    """Documentation retirée de la version publique."""
    from scripts import purger_backups_legacy as pbl

    rep = tmp_path / 'backups'
    _creer_faux_backups(rep, nb_jours=10, par_jour=3)
    journal = tmp_path / 'journal.csv'

    pbl.executer_purge(repertoire=rep, journal_path=journal, apply=True)

    with journal.open('r', encoding='utf-8', newline='') as f:
        reader = csv.reader(f, delimiter=';')
        lignes = list(reader)

    assert len(lignes) >= 2, "Journal doit contenir au moins entete + 1 ligne"
    entete = lignes[0]
    for col in ('date_action', 'fichier', 'categorie', 'date_fichier',
                'taille_octets', 'motif', 'mode', 'effectue'):
        assert col in entete, f"Colonne manquante dans entete : {col}"

    motifs = [l[entete.index('motif')] for l in lignes[1:]]
    assert any(m == 'supprime' for m in motifs), "Au moins 1 fichier supprime attendu"
    assert any(m.startswith('conserve_') for m in motifs), "Au moins 1 fichier conserve attendu"

def test_T6_journal_csv_distingue_auto_et_manuel(tmp_path):
    """Documentation retirée de la version publique."""
    from scripts import purger_backups_legacy as pbl

    rep = tmp_path / 'backups'
    _creer_faux_backups(rep, nb_jours=5, par_jour=2)
    journal = tmp_path / 'journal.csv'

    pbl.executer_purge(repertoire=rep, journal_path=journal, apply=False)

    with journal.open('r', encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f, delimiter=';')
        rows = list(reader)

    cats = {r['categorie'] for r in rows}
    assert 'auto' in cats and 'manuel' in cats, (
        f"Categories vues : {cats} (attendu : 'auto' et 'manuel')"
    )

    for r in rows:
        if r['categorie'] == 'manuel':
            assert r['motif'] == 'conserve_backup_manuel', (
                f"Manuel {r['fichier']} avec motif inattendu : {r['motif']}"
            )

def _recharger_app_avec_env(monkeypatch, env_vars: dict[str, str]):
    """Documentation retirée de la version publique."""
    for k, v in env_vars.items():
        monkeypatch.setenv(k, v)

    for mod_name in list(sys.modules.keys()):
        if mod_name == 'app' or mod_name.startswith('app.'):
            del sys.modules[mod_name]

    sys.path.insert(0, os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ))
    import app  # noqa: F401  (import controle, c'est l'effet de bord qui compte)
    return sys.modules['app']

def _gestionnaires_journal_racine():
    """Documentation retirée de la version publique."""
    return [h for h in logging.getLogger().handlers if getattr(h, '_journal_app_errors', False)]

def test_T7_logger_info_par_defaut_avec_rotating_handler(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.delenv('FLASK_DEBUG_LEVEL', raising=False)
    app_module = _recharger_app_avec_env(monkeypatch, {})
    flask_app = app_module.app

    assert flask_app.logger.level == logging.INFO, (
        f"Logger doit etre INFO par defaut, recu : "
        f"{logging.getLevelName(flask_app.logger.level)}"
    )

    rotating = _gestionnaires_journal_racine()
    assert len(rotating) == 1, f"Un seul gestionnaire app_errors.log sur la racine, recu : {rotating}"
    h = rotating[0]
    assert isinstance(h, RotatingFileHandler)
    assert h.maxBytes == 1_048_576, f"maxBytes doit valoir 1 Mo, recu : {h.maxBytes}"
    assert h.backupCount == 5, f"backupCount doit valoir 5, recu : {h.backupCount}"
    assert h.level == logging.INFO
    assert h is app_module._file_handler
    assert not [x for x in flask_app.logger.handlers if isinstance(x, RotatingFileHandler)]

def test_T8_variable_env_active_debug(monkeypatch):
    """Documentation retirée de la version publique."""
    app_module = _recharger_app_avec_env(monkeypatch, {'FLASK_DEBUG_LEVEL': 'DEBUG'})
    flask_app = app_module.app

    assert flask_app.logger.level == logging.DEBUG, (
        f"FLASK_DEBUG_LEVEL=DEBUG doit activer DEBUG, recu : "
        f"{logging.getLevelName(flask_app.logger.level)}"
    )
    rotating = _gestionnaires_journal_racine()
    assert rotating, "RotatingFileHandler doit toujours etre present en mode DEBUG"

    niveaux = [h.level for h in rotating]
    assert logging.DEBUG in niveaux, (
        f"Au moins un RotatingFileHandler doit etre en DEBUG quand "
        f"FLASK_DEBUG_LEVEL=DEBUG, niveaux observes : "
        f"{[logging.getLevelName(n) for n in niveaux]}"
    )
