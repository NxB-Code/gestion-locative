"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date, timedelta

import pytest

SOC = 'soc_f1b2'

def _echeance(jours):
    return (date.today() + timedelta(days=jours)).isoformat()

def _semer(db_path, coupee, jours=20):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, 'SCI F1B2', 0)", (SOC,))
    for suffixe, identite, drapeau in (('a', "D'A. FONC", 1 if coupee else 0), ('b', 'P.H. FONC', 0)):
        conn.execute(
            "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, archive) "
            "VALUES (?, ?, ?, 70000, 6000, 50.0, 0)", (f'bien_f1b2_{suffixe}', SOC, f'{suffixe} rue F1B2'))
        conn.execute(
            "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
            "date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, loyer_hc_indexe, "
            "solde_report, charges_actuelles, desactiver_alerte_email) "
            "VALUES (?, ?, ?, '2020-01-01', ?, 'Actif', 70029, 6001, 70029, 70029, 0, 6001, ?)",
            (f'loc_f1b2_{suffixe}', identite, f'bien_f1b2_{suffixe}', _echeance(jours), drapeau))
    conn.commit()
    conn.close()

@pytest.fixture
def base(db_test):
    _semer(db_test, coupee=True)
    return db_test

def _ids_baux(lignes):
    return sorted(l['id_locataire'] for l in lignes)

def test_get_baux_expirants_affiche_l_alerte_coupee_par_defaut(base):
    from db.alertes import get_baux_expirants
    assert _ids_baux(get_baux_expirants(jours=90)) == ['loc_f1b2_a', 'loc_f1b2_b']

def test_get_baux_expirants_par_societe_affiche_l_alerte_coupee(base):
    from db.alertes import get_baux_expirants
    assert _ids_baux(get_baux_expirants(jours=90, id_societe=SOC)) == ['loc_f1b2_a', 'loc_f1b2_b']

def test_get_baux_expirants_pour_envoi_exclut_l_alerte_coupee(base):
    from db.alertes import get_baux_expirants
    assert _ids_baux(get_baux_expirants(jours=90, pour_envoi=True)) == ['loc_f1b2_b']
    assert _ids_baux(get_baux_expirants(jours=90, id_societe=SOC, pour_envoi=True)) == ['loc_f1b2_b']

def test_get_alertes_baux_dashboard_affiche_l_alerte_coupee_par_defaut(base):
    from db.alertes import get_alertes_baux_dashboard
    assert _ids_baux(get_alertes_baux_dashboard(90)) == ['loc_f1b2_a', 'loc_f1b2_b']
    assert _ids_baux(get_alertes_baux_dashboard(90, id_societe=SOC)) == ['loc_f1b2_a', 'loc_f1b2_b']

def test_get_alertes_baux_dashboard_pour_envoi_exclut_l_alerte_coupee(base):
    from db.alertes import get_alertes_baux_dashboard
    assert _ids_baux(get_alertes_baux_dashboard(90, pour_envoi=True)) == ['loc_f1b2_b']
    assert _ids_baux(get_alertes_baux_dashboard(90, id_societe=SOC, pour_envoi=True)) == ['loc_f1b2_b']

def test_accueil_les_alertes_centralisees_gardent_le_bail_a_alerte_coupee(base):
    from db.alertes import get_toutes_alertes
    messages = [str(a.get('message', '')) for a in get_toutes_alertes(categorie='baux')
                if str(a.get('message', '')).startswith('Bail expire dans')]
    assert any("D'A. FONC" in t for t in messages), messages
    assert any('P.H. FONC' in t for t in messages), messages

def test_a_faire_affiche_le_bail_a_alerte_coupee(app_test, base):
    html = app_test.get('/a-traiter?categorie=baux').get_data(as_text=True)
    import re
    assert re.search(r'Bail expire (?:dans \d+j|le \d{4}-\d{2}-\d{2}) — P\.H\. FONC', html)
    assert re.search(r'Bail expire (?:dans \d+j|le \d{4}-\d{2}-\d{2}) — D&#39;A\. FONC', html)

def test_a_faire_affiche_le_bail_a_alerte_coupee_une_echeance_en_decembre(db_test):

    _semer(db_test, coupee=True, jours=85)
    from db.alertes import get_baux_expirants
    assert 'loc_f1b2_a' in _ids_baux(get_baux_expirants(jours=90))
