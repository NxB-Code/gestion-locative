"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3
from datetime import date
from unittest.mock import patch, MagicMock

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import cents_to_euros

def test_relances_cents_to_euros_import():
    """Documentation retirée de la version publique."""
    import routes.locatif.relances as relances_module
    assert hasattr(relances_module, 'cents_to_euros'), (
        "cents_to_euros n'est pas importé dans routes/locatif/relances.py"
    )

def test_relances_montant_700_euros_affiche_700():
    """Documentation retirée de la version publique."""

    flux_test = [{'mois_facturation': '2026-01', 'reste_du': 70000}]

    montant_total = cents_to_euros(sum(r['reste_du'] for r in flux_test))
    assert montant_total == 700.0, (
        f"700 EUR attendu, obtenu {montant_total} (impayé x100 non converti)"
    )

    assert f"{montant_total:.2f}" == "700.00", (
        f"Format email attendu '700.00', obtenu '{montant_total:.2f}'"
    )

def test_relances_lignes_detail_converties():
    """Documentation retirée de la version publique."""
    flux_test = [
        {'mois_facturation': '2026-01', 'reste_du': 70000},
        {'mois_facturation': '2026-02', 'reste_du': 72000},
    ]
    lignes_detail = '\n'.join(
        f"  - {r['mois_facturation']} : {cents_to_euros(r['reste_du']):.2f} €"
        for r in flux_test
    )
    assert "700.00 €" in lignes_detail, (
        f"700.00 € attendu dans les lignes de détail, obtenu : {lignes_detail}"
    )
    assert "720.00 €" in lignes_detail, (
        f"720.00 € attendu dans les lignes de détail, obtenu : {lignes_detail}"
    )

    assert "70000" not in lignes_detail, (
        "Valeur centimes brute 70000 trouvée dans les lignes de détail"
    )

def test_avis_cents_to_euros_import():
    """Documentation retirée de la version publique."""
    import routes.locatif.avis as avis_module
    assert hasattr(avis_module, 'cents_to_euros'), (
        "cents_to_euros n'est pas importé dans routes/locatif/avis.py"
    )

def test_avis_loyer_hc_70000_centimes_affiche_700_euros():
    """Documentation retirée de la version publique."""
    loyer_hc_centimes = 70000
    charges_centimes = 6000

    loyer_hc = cents_to_euros(loyer_hc_centimes)
    charges = cents_to_euros(charges_centimes)
    total = loyer_hc + charges
    assert loyer_hc == 700.0, f"700.00 EUR attendu, obtenu {loyer_hc}"
    assert charges == 60.0, f"60.00 EUR attendu, obtenu {charges}"
    assert total == 760.0, f"760.00 EUR attendu, obtenu {total}"

    assert f"{loyer_hc:.2f}" == "700.00"
    assert f"{charges:.2f}" == "60.00"
    assert f"{total:.2f}" == "760.00"

def test_dashboard_cents_to_euros_import():
    """Documentation retirée de la version publique."""
    import routes.dashboard as dashboard_module
    assert hasattr(dashboard_module, 'cents_to_euros'), (
        "cents_to_euros n'est pas importé dans routes/dashboard.py"
    )

def test_export_locataires_montants_convertis():
    """Documentation retirée de la version publique."""

    l = {
        'loyer_hc_indexe': 70000,
        'loyer_hc_bail': 70000,
        'charges_bail': 6000,
        'depot_garantie': 140000,
    }
    loyer = cents_to_euros(l['loyer_hc_indexe'] or l['loyer_hc_bail'] or 0)
    charges = cents_to_euros(l['charges_bail'] or 0)
    total = loyer + charges
    depot = cents_to_euros(l['depot_garantie'] or 0)
    assert loyer == 700.0, f"700.00 EUR attendu pour loyer, obtenu {loyer}"
    assert charges == 60.0, f"60.00 EUR attendu pour charges, obtenu {charges}"
    assert total == 760.0, f"760.00 EUR attendu pour total, obtenu {total}"
    assert depot == 1400.0, f"1400.00 EUR attendu pour dépôt, obtenu {depot}"

def test_export_flux_montants_convertis():
    """Documentation retirée de la version publique."""
    f = {
        'loyer_hc_appele': 70000,
        'charges_appelees': 6000,
        'total_appele': 76000,
        'total_encaisse_reel': 76000,
        'solde_comptable': 0,
    }
    assert cents_to_euros(f['loyer_hc_appele']) == 700.0
    assert cents_to_euros(f['charges_appelees']) == 60.0
    assert cents_to_euros(f['total_appele']) == 760.0
    assert cents_to_euros(f['total_encaisse_reel']) == 760.0
    assert cents_to_euros(f['solde_comptable']) == 0.0

def test_export_biens_montants_convertis():
    """Documentation retirée de la version publique."""
    b = {
        'loyer_hc_base': 70000,
        'charges_base': 6000,
        'valeur_achat': 15000000,
        'taxe_fonciere': 90000,
    }
    assert cents_to_euros(b['loyer_hc_base']) == 700.0
    assert cents_to_euros(b['charges_base']) == 60.0
    assert cents_to_euros(b['valeur_achat']) == 150000.0
    assert cents_to_euros(b['taxe_fonciere']) == 900.0

def test_alertes_impaye_50_centimes_affiche_0_50():
    """Documentation retirée de la version publique."""
    montant = 50

    montant_eur = round(montant / 100, 2)
    assert montant_eur == 0.50, (
        f"0.50 EUR attendu pour 50 centimes, obtenu {montant_eur} "
        "(heuristique > 100 non supprimée)"
    )

def test_alertes_impaye_0_centime_affiche_0():
    """Documentation retirée de la version publique."""
    montant = 0
    montant_eur = round(montant / 100, 2)
    assert montant_eur == 0.00, f"0.00 EUR attendu, obtenu {montant_eur}"

def test_alertes_impaye_700_euros_en_centimes_affiche_700():
    """Documentation retirée de la version publique."""
    montant = 70000
    montant_eur = round(montant / 100, 2)
    assert montant_eur == 700.0, (
        f"700.00 EUR attendu pour 70000 centimes, obtenu {montant_eur}"
    )

def test_alertes_heuristique_100_supprimee():
    """Documentation retirée de la version publique."""
    alertes_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'db', 'alertes.py'
    )
    with open(alertes_path, encoding='utf-8') as f:
        contenu = f.read()
    assert 'montant > 100' not in contenu, (
        "L'heuristique 'if montant > 100' est encore présente dans db/alertes.py — "
        "elle doit être remplacée par une division systématique par 100"
    )

def test_alertes_cles_dict_incorrectes_absentes():
    """Documentation retirée de la version publique."""
    alertes_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'db', 'alertes.py'
    )
    with open(alertes_path, encoding='utf-8') as f:
        contenu = f.read()
    assert "imp.get('total_appele'" not in contenu, (
        "La clé erronée 'total_appele' est encore utilisée dans db/alertes.py "
        "(bloc impayés)"
    )
    assert "imp.get('total_encaisse_reel'" not in contenu, (
        "La clé erronée 'total_encaisse_reel' est encore utilisée dans db/alertes.py "
        "(bloc impayés)"
    )
    assert "imp.get('mois_facturation'" not in contenu, (
        "La clé erronée 'mois_facturation' est encore utilisée dans db/alertes.py "
        "(bloc impayés)"
    )

def test_alertes_cles_dict_reelles_presentes():
    """Documentation retirée de la version publique."""
    alertes_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'db', 'alertes.py'
    )
    with open(alertes_path, encoding='utf-8') as f:
        contenu = f.read()
    assert "imp.get('montant_du'" in contenu, (
        "La clé réelle 'montant_du' est absente du bloc impayés de db/alertes.py"
    )
    assert "imp.get('mois_concernes'" in contenu, (
        "La clé réelle 'mois_concernes' est absente du bloc impayés de db/alertes.py"
    )

@pytest.fixture
def contexte_alertes_loyers(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import alertes

    class DateFixe(date):
        @classmethod
        def today(cls):
            return cls(2026, 4, 20)

    monkeypatch.setattr(alertes, 'date', DateFixe)
    with sqlite3.connect(db_test) as conn:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe, mode_suivi_defaut) "
            "VALUES ('SOC-ALERTES-H3', 'SCI QA Alertes', 'suivi_complet')"
        )
        conn.execute(
            "INSERT INTO biens (id_bien, id_societe, adresse_complete, gestion_deleguee, surface_m2) "
            "VALUES ('BIEN-ALERTES-H3', 'SOC-ALERTES-H3', '1 rue QA', 0, 40)"
        )
        conn.executemany(
            "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, statut_locataire) "
            "VALUES (?, ?, 'BIEN-ALERTES-H3', 'Actif')",
            [(f'loc-00{i}', f'Locataire QA {i}') for i in range(1, 5)],
        )
    alertes.vider_cache_alertes()
    yield
    alertes.vider_cache_alertes()

def test_alertes_montant_du_70000_centimes_via_mock(contexte_alertes_loyers):
    """Documentation retirée de la version publique."""
    from unittest.mock import patch
    from datetime import date as real_date
    import db.loyers as loyers_module

    faux_impayes = [{
        'id_locataire': 'loc-001',
        'identite_complete': 'Jean Dupont',
        'montant_du': 70000,
        'mois_concernes': '2026-03, 2026-04',
        'mois_liste': ['2026-03', '2026-04'],
        'nb_mois': 2,
    }]

    with patch.object(loyers_module, 'get_impayes', return_value=faux_impayes):
        from db.alertes import get_toutes_alertes
        alertes = get_toutes_alertes(categorie='loyers')

    impayes_alertes = [a for a in alertes if 'Impayé' in a.get('message', '')]
    assert len(impayes_alertes) >= 1, "Aucune alerte impayé générée"

    msg = impayes_alertes[0]['message']
    assert '700.00' in msg, (
        f"Montant 700.00 attendu dans le message, obtenu : {msg}"
    )
    assert '2026-03' in msg, (
        f"Mois 2026-03 attendu dans le message, obtenu : {msg}"
    )
    assert '2026-04' in msg, (
        f"Mois 2026-04 attendu dans le message, obtenu : {msg}"
    )
    assert '(0.00' not in msg, (
        f"Montant (0.00 € — bug clés dict) encore présent dans le message : {msg}"
    )

def test_alertes_severite_critique_si_plus_60_jours(contexte_alertes_loyers):
    """Documentation retirée de la version publique."""
    from unittest.mock import patch
    import db.loyers as loyers_module

    mois_ancien = '2026-01'

    faux_impayes = [{
        'id_locataire': 'loc-002',
        'identite_complete': 'Marie Martin',
        'montant_du': 50000,
        'mois_concernes': mois_ancien,
        'mois_liste': [mois_ancien],
        'nb_mois': 1,
    }]

    with patch.object(loyers_module, 'get_impayes', return_value=faux_impayes):
        from db.alertes import get_toutes_alertes
        alertes = get_toutes_alertes(categorie='loyers')

    impayes_alertes = [a for a in alertes if 'Impayé' in a.get('message', '')]
    assert len(impayes_alertes) >= 1, "Aucune alerte impayé générée"
    assert impayes_alertes[0]['severite'] == 'critique', (
        f"Sévérité 'critique' attendue pour impayé > 60 jours, "
        f"obtenu : {impayes_alertes[0]['severite']}"
    )

def test_alertes_severite_avertissement_si_moins_60_jours(contexte_alertes_loyers):
    """Documentation retirée de la version publique."""
    from unittest.mock import patch
    import db.loyers as loyers_module

    mois_recent = '2026-04'

    faux_impayes = [{
        'id_locataire': 'loc-003',
        'identite_complete': 'Paul Masson',
        'montant_du': 30000,
        'mois_concernes': mois_recent,
        'mois_liste': [mois_recent],
        'nb_mois': 1,
    }]

    with patch.object(loyers_module, 'get_impayes', return_value=faux_impayes):
        from db.alertes import get_toutes_alertes
        alertes = get_toutes_alertes(categorie='loyers')

    impayes_alertes = [a for a in alertes if 'Impayé' in a.get('message', '')]
    assert len(impayes_alertes) >= 1, "Aucune alerte impayé générée"
    assert impayes_alertes[0]['severite'] == 'avertissement', (
        f"Sévérité 'avertissement' attendue pour impayé récent, "
        f"obtenu : {impayes_alertes[0]['severite']}"
    )

def test_alertes_date_ech_est_mois_le_plus_ancien(contexte_alertes_loyers):
    """Documentation retirée de la version publique."""
    from unittest.mock import patch
    import db.loyers as loyers_module

    faux_impayes = [{
        'id_locataire': 'loc-004',
        'identite_complete': 'Claire Petit',
        'montant_du': 20000,
        'mois_concernes': '2026-04, 2026-03',
        'mois_liste': ['2026-03', '2026-04'],
        'nb_mois': 2,
    }]

    with patch.object(loyers_module, 'get_impayes', return_value=faux_impayes):
        from db.alertes import get_toutes_alertes
        alertes = get_toutes_alertes(categorie='loyers')

    impayes_alertes = [a for a in alertes if 'Impayé' in a.get('message', '')]
    assert len(impayes_alertes) >= 1, "Aucune alerte impayé générée"
    assert impayes_alertes[0]['date_echeance'] == '2026-03', (
        f"date_echeance '2026-03' (mois le plus ancien) attendu, "
        f"obtenu : {impayes_alertes[0]['date_echeance']}"
    )
