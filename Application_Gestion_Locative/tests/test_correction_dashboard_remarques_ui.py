import os
import sys
import sqlite3

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import routes.dashboard as dashboard

def _alerte(severite, categorie, message, date_echeance=''):
    return {
        'severite': severite,
        'categorie': categorie,
        'message': message,
        'entite': '',
        'lien': '',
        'date_echeance': date_echeance,
    }

def test_dashboard_projection_grise_et_sans_breadcrumb(app_test):
    resp = app_test.get('/aujourdhui')
    html = resp.data.decode('utf-8')

    assert resp.status_code == 200
    assert "label: 'Projection'" in html
    assert "rgba(107,114,128,.65)" in html
    assert "Encaissé / Projection" in html
    assert 'aria-label="Fil d\'Ariane"' not in html

def test_dashboard_aujourdhui_passe_avant_kpi_et_graphiques(app_test):
    resp = app_test.get('/aujourdhui')
    html = resp.data.decode('utf-8')

    assert 'data-dashboard-section="aujourdhui"' in html
    assert 'today-action-panel' in html
    assert 'data-ux-section="primary-daily-action"' in html
    assert html.index('id="filtre-societe"') < html.index('data-ux-section="primary-daily-action"')
    assert html.index('data-ux-section="primary-daily-action"') < html.index('data-ux-section="secondary-kpi"')
    assert html.index('<section class="today-command') < html.index('<div class="row g-3 mb-4 secondary-kpi-row">')
    assert html.index('<div class="row g-3 mb-4 secondary-kpi-row">') < html.index('chartRevenus')

    assert 'Ouvrir À traiter' in html

    assert 'À faire' in html
    assert 'Reprendre la file À traiter' not in html
    assert 'Documents' in html
    assert 'Locataires' in html
    assert 'Reserves et double suivi' not in html
    assert 'DEC-055 partielle' not in html
    assert 'sans PASS global P1' not in html

def test_dashboard_echeances_proches_trie_et_limite():
    alertes = [
        _alerte('info', 'documents', 'Sans date'),
        _alerte('info', 'documents', 'Deuxieme', '2026-02-02'),
        _alerte('critique', 'documents', 'Premiere', '2026-01-01'),
        _alerte('avertissement', 'documents', 'Troisieme', '2026-03-03'),
    ]

    result = dashboard._selectionner_echeances_proches(alertes, limite=2)

    assert [a['message'] for a in result] == ['Premiere', 'Deuxieme']
    assert result[0]['date_courte'] == '2026-01-01'

def test_dashboard_ne_double_pas_file_actions_avec_panneau_alertes(app_test, monkeypatch):
    alertes = [
        _alerte('critique', 'documents', f'Critique affichable {i}', f'2026-01-0{i + 1}')
        for i in range(6)
    ]
    alertes.append(_alerte('avertissement', 'documents', 'Avertissement hors affichage'))

    monkeypatch.setattr(dashboard, 'get_toutes_alertes', lambda id_societe=None: alertes)

    resp = app_test.get('/aujourdhui')
    html = resp.data.decode('utf-8')

    assert resp.status_code == 200

    assert 'Vue d’ensemble du portefeuille' in html
    assert 'Alertes centralisées' not in html
    assert 'alerte-cat-section' not in html
    assert 'panneau-alertes-body' not in html
    assert 'Critique affichable 5' not in html
    assert 'Avertissement hors affichage' not in html
    assert 'toggles-severite-panel' not in html

def test_dashboard_aujourdhui_respecte_mode_suivi_bancaire(db_test, monkeypatch):
    id_societe = "SOC-DASH-BANK"
    id_bien = "BIEN-DASH-BANK"
    id_locataire = "LOC-DASH-BANK"
    conn = sqlite3.connect(db_test)
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, mode_suivi_defaut)
        VALUES (?, 'SCI Dashboard Bank', 'suivi_bancaire')
        """,
        (id_societe,),
    )
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, usage_bien,
            surface_m2, statut_bien, archive
        )
        VALUES (?, ?, '1 rue Dashboard', 'habitation_nu', 32.0, 'Loue', 0)
        """,
        (id_bien, id_societe),
    )
    conn.execute(
        """
        INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, statut_locataire)
        VALUES (?, ?, 'Locataire Dashboard', 'Actif')
        """,
        (id_locataire, id_bien),
    )
    conn.commit()
    conn.close()

    import services.a_traiter as service_module

    monkeypatch.setattr(
        service_module,
        "get_toutes_alertes",
        lambda id_societe=None: [
            {
                "severite": "avertissement",
                "categorie": "baux",
                "message": "Bail expire bientot - Locataire Dashboard",
                "entite": "Locataire Dashboard",
                "lien": f"/locataires/{id_locataire}/modifier",
                "date_echeance": "2026-06-01",
                "id_bien": id_bien,
                "id_locataire": id_locataire,
            }
        ],
    )
    monkeypatch.setattr(service_module, "_actions_depuis_saisie_guidee", lambda indexes, annee: [])
    monkeypatch.setattr(service_module, "_actions_depuis_comptabilite", lambda id_societe, annee, indexes: [])
    monkeypatch.setattr(service_module, "_actions_depuis_pre_comptabilite", lambda id_societe, annee, indexes: [])

    resume = dashboard._resume_actions_aujourdhui(id_societe=id_societe, annee=2026)

    assert resume["actions"] == []
    assert resume["prioritaires"] == []
