"""Documentation retirée de la version publique."""
import sqlite3

import pytest

@pytest.fixture
def contexte_versement(db_test):
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES ('SOC-C2G', 'SCI C2G')"
    )
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, "
        "archive, gestion_deleguee) VALUES ('BIEN-C2G', 'SOC-C2G', '1 rue C2G', 40.0, 0, 1)"
    )
    conn.execute(
        "INSERT INTO gestionnaires (id_gestionnaire, nom, statut, date_creation) "
        "VALUES ('GES-C2G', 'Agence C2G', 'Actif', '2026-01-01T00:00:00')"
    )
    conn.execute(
        "INSERT INTO bien_gestionnaires (id_bien, id_gestionnaire, date_debut_mandat, "
        "date_fin_mandat, type_mandat, notes) "
        "VALUES ('BIEN-C2G', 'GES-C2G', '2026-01-01', '', 'gestion_locative', '')"
    )
    conn.commit()
    conn.close()
    return db_test

def _poster_versement(client, date_versement):
    return client.post('/gestion-deleguee/versement/nouveau', data={
        'id_bien': 'BIEN-C2G', 'id_gestionnaire': 'GES-C2G',
        'date_versement': date_versement,
        'loyer_brut_encaisse': '1000.00', 'honoraires_gestionnaire': '90.00',
        'autres_retenues': '0.00', 'montant_net_recu': '910.00',
    })

def _dates_en_base(db_path):
    conn = sqlite3.connect(db_path)
    try:
        return sorted(r[0] for r in conn.execute(
            "SELECT date_versement FROM versements_gestionnaire"))
    finally:
        conn.close()

def _semer_dates(app_test, db_path):
    """Documentation retirée de la version publique."""
    _poster_versement(app_test, '2031-03-10')
    conn = sqlite3.connect(db_path)
    for i, d in enumerate(('demain', '20x6-05-01')):
        conn.execute(
            "INSERT INTO versements_gestionnaire (id_versement, id_bien, date_versement, "
            "loyer_brut_encaisse, honoraires_gestionnaire, autres_retenues, montant_net_recu, "
            "gestionnaire_nom, id_gestionnaire, date_import) "
            "VALUES (?, 'BIEN-C2G', ?, 100000, 9000, 0, 91000, 'Agence C2G', 'GES-C2G', "
            "'2026-01-01T00:00:00')", (f'VERS-ANCIEN{i}', d))
    conn.commit()
    conn.close()

def test_date_mal_formee_ne_fait_pas_planter_le_selecteur(contexte_versement, app_test):
    """Documentation retirée de la version publique."""
    _semer_dates(app_test, contexte_versement)
    assert _dates_en_base(contexte_versement) == sorted(['2031-03-10', 'demain', '20x6-05-01'])

    r = app_test.get('/gestion-deleguee')
    assert r.status_code == 200
    html = r.data.decode('utf-8')

    assert 'option value="2031"' in html

def test_selecteur_ne_garde_que_les_annees_de_quatre_chiffres(contexte_versement, app_test):
    _semer_dates(app_test, contexte_versement)
    html = app_test.get('/gestion-deleguee').data.decode('utf-8')
    import re
    valeurs = re.findall(r'<option value="([^"]*)"', html)

    options_annees = [v for v in valeurs if v in ('2031', 'dema', '20x6')]
    assert options_annees == ['2031']
