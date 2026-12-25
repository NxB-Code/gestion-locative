"""Documentation retirée de la version publique."""
import sqlite3

import pytest

def test_societes_actives_echec_flashe_message_visible(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    def _casse(*_args, **_kwargs):
        raise sqlite3.OperationalError("simulation test")

    monkeypatch.setattr("routes.comptabilite.fetchall", _casse)

    resp = app_test.get('/comptabilite/alertes', follow_redirects=True)
    html = resp.get_data(as_text=True)

    assert resp.status_code == 200
    assert "Impossible de charger la liste des sociétés" in html

def test_societes_actives_cas_normal_pas_de_flash_erreur(app_test, db_test):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/comptabilite/alertes', follow_redirects=True)
    html = resp.get_data(as_text=True)

    assert resp.status_code == 200
    assert "Impossible de charger la liste des sociétés" not in html

def test_backup_date_corrompue_message_distinct(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) "
        "VALUES ('derniere_sauvegarde_auto', 'DATE-CORROMPUE-XYZ', '')"
    )
    conn.commit()
    conn.close()

    resp = app_test.get('/backup')
    html = resp.get_data(as_text=True)

    assert resp.status_code == 200
    assert "date de la dernière sauvegarde automatique est illisible" in html
    assert "Aucune sauvegarde automatique enregistrée" not in html

def test_backup_sans_parametre_reste_message_aucune_sauvegarde(app_test, db_test):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/backup')
    html = resp.get_data(as_text=True)

    assert resp.status_code == 200
    assert "Aucune sauvegarde automatique enregistrée" in html
    assert "est illisible" not in html
