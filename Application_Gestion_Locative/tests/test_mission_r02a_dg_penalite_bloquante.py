"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date, timedelta

import pytest

def _seed_dg(db_path, id_locataire="LOC-DG-A", id_bien="BIEN-DG-A",
             loyer_hc_bail=70000, date_remise_cles="2026-01-15",
             presence_degradations=0):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('soc_dg', 'SCI DG Test', 0)"
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, 'soc_dg', '10 rue du Depot Test', ?, 5000, 40.0, 'Loué', 0)""",
        (id_bien, loyer_hc_bail),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, charges_actuelles)
           VALUES (?, 'Jean Dupont', ?, '2024-01-01', '2026-01-01', 'Sorti',
                   ?, 5000, ?, ?, 5000)""",
        (id_locataire, id_bien, loyer_hc_bail, loyer_hc_bail, loyer_hc_bail),
    )
    conn.execute(
        """INSERT OR REPLACE INTO restitutions_dg
               (id_restitution, id_locataire, date_restitution, depot_initial,
                montant_restitue, montant_dg, deductions, motif_deductions,
                statut, notes, date_remise_cles, presence_degradations)
           VALUES (?, ?, ?, ?, ?, ?, 0, '', 'En cours', '', ?, ?)""",
        (f"DG-{id_locataire}", id_locataire, date.today().isoformat(),
         loyer_hc_bail, loyer_hc_bail, loyer_hc_bail,
         date_remise_cles, presence_degradations),
    )

    conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, archive) VALUES (?, ?, ?, 1)",
                 (f"annule-{id_locataire}", date_remise_cles[:7], id_locataire))
    conn.commit()
    conn.close()
    return id_locataire

def test_lettre_apercu_bloquee_si_loyer_hc_corrompu(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    id_loc = _seed_dg(db_test, "LOC-DG-ECHEC-1")

    def _casse(*_args, **_kwargs):
        raise ValueError("loyer HC corrompu (simulation test)")

    monkeypatch.setattr("db.loyers._get_loyer_hc_locataire", _casse)

    resp = app_test.get(f"/dg/{id_loc}/lettre", follow_redirects=False)

    assert resp.status_code == 302
    assert "/apercu" in resp.headers["Location"]
    assert "blocage_penalite=1" in resp.headers["Location"]

    resp2 = app_test.get(f"/dg/{id_loc}/lettre", follow_redirects=True)
    html = resp2.get_data(as_text=True)
    assert "calcul de la pénalité de retard légale a échoué" in html or \
           "calcul de la pénalité" in html

def test_lettre_pdf_bloquee_si_calcul_penalite_leve_exception(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    id_loc = _seed_dg(db_test, "LOC-DG-ECHEC-2")

    def _casse(*_args, **_kwargs):
        raise RuntimeError("calcul pénalité cassé (simulation test)")

    monkeypatch.setattr("db.loyers.compter_periodes_retard_dg", _casse)

    resp = app_test.get(f"/dg/{id_loc}/lettre/pdf", follow_redirects=False)

    assert resp.status_code == 302
    assert "/apercu" in resp.headers["Location"]
    assert "blocage_penalite=1" in resp.headers["Location"]

    assert resp.headers.get("Content-Type", "") != "application/pdf"

def test_lettre_bloquee_journalise_exception(app_test, db_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    import logging
    id_loc = _seed_dg(db_test, "LOC-DG-ECHEC-3")

    def _casse(*_args, **_kwargs):
        raise ValueError("simulation")

    monkeypatch.setattr("db.loyers._get_loyer_hc_locataire", _casse)

    with caplog.at_level(logging.ERROR):
        app_test.get(f"/dg/{id_loc}/lettre", follow_redirects=False)

    assert any("dette 12d" in rec.message for rec in caplog.records)
    assert any("dg_lettre_restitution" in rec.message for rec in caplog.records)

def test_lettre_generee_si_confirmation_explicite_malgre_echec(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    id_loc = _seed_dg(db_test, "LOC-DG-CONFIRME")

    def _casse(*_args, **_kwargs):
        raise ValueError("simulation")

    monkeypatch.setattr("db.loyers._get_loyer_hc_locataire", _casse)

    resp = app_test.get(f"/dg/{id_loc}/lettre?confirmer_sans_penalite=1")

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert "RESTITUTION" in html.upper() or "restitution" in html.lower()

def test_lettre_apercu_normale_sans_retard_non_bloquee(app_test, db_test):
    """Documentation retirée de la version publique."""
    date_recente = date.today().isoformat()
    id_loc = _seed_dg(db_test, "LOC-DG-NOMINAL", date_remise_cles=date_recente)

    resp = app_test.get(f"/dg/{id_loc}/lettre", follow_redirects=False)

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "blocage_penalite" not in html
    assert "calcul de la pénalité de retard légale a échoué" not in html

def test_lettre_apercu_avec_vrai_retard_calcule_penalite_normalement(app_test, db_test):
    """Documentation retirée de la version publique."""
    date_remise = (date.today() - timedelta(days=100)).isoformat()
    id_loc = _seed_dg(db_test, "LOC-DG-RETARD", loyer_hc_bail=70000,
                       date_remise_cles=date_remise, presence_degradations=0)

    resp = app_test.get(f"/dg/{id_loc}/lettre", follow_redirects=False)

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "calcul de la pénalité de retard légale a échoué" not in html

def test_lettre_pdf_normale_sans_retard_non_bloquee(app_test, db_test):
    """Documentation retirée de la version publique."""
    date_recente = date.today().isoformat()
    id_loc = _seed_dg(db_test, "LOC-DG-NOMINAL-PDF", date_remise_cles=date_recente)

    resp = app_test.get(f"/dg/{id_loc}/lettre/pdf", follow_redirects=False)

    if resp.status_code == 302:
        assert "blocage_penalite" not in resp.headers["Location"]
