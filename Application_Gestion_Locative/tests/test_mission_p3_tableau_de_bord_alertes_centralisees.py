"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db.alertes as alertes_module
from db.alertes import get_toutes_alertes, CATEGORIES_ALERTES, compter_alertes_rapide

class TestCategoriesAlertes:
    """Documentation retirée de la version publique."""

    CLES_ATTENDUES = {'loyers', 'baux', 'dg', 'documents', 'conformite',
                      'fiscal', 'travaux', 'juridique', 'operations',
                      'contrats_fournisseurs'}

    def test_dix_categories_presentes(self):
        """Documentation retirée de la version publique."""
        assert len(CATEGORIES_ALERTES) == 10

    def test_cles_attendues(self):
        """Documentation retirée de la version publique."""
        assert set(CATEGORIES_ALERTES.keys()) == self.CLES_ATTENDUES

    def test_chaque_categorie_a_label_et_icone(self):
        """Documentation retirée de la version publique."""
        for cle, meta in CATEGORIES_ALERTES.items():
            assert 'label' in meta, f"Clé '{cle}' : champ 'label' manquant"
            assert 'icone' in meta, f"Clé '{cle}' : champ 'icone' manquant"
            assert meta['label'], f"Clé '{cle}' : 'label' vide"
            assert meta['icone'].startswith('bi-'), f"Clé '{cle}' : icône Bootstrap invalide"

class TestGetToutesAlertes:
    """Documentation retirée de la version publique."""

    CHAMPS_OBLIGATOIRES = {'severite', 'categorie', 'message', 'entite', 'lien', 'date_echeance'}
    SEVERITES_VALIDES   = {'critique', 'avertissement', 'info'}
    CATEGORIES_VALIDES  = set(CATEGORIES_ALERTES.keys())

    def test_retourne_une_liste(self, db_test):
        """Documentation retirée de la version publique."""
        result = get_toutes_alertes()
        assert isinstance(result, list)

    def test_chaque_alerte_a_les_champs_obligatoires(self, db_test):
        """Documentation retirée de la version publique."""
        alertes = get_toutes_alertes()
        for i, a in enumerate(alertes):
            for champ in self.CHAMPS_OBLIGATOIRES:
                assert champ in a, f"Alerte {i} : champ '{champ}' manquant"

    def test_severites_valides(self, db_test):
        """Documentation retirée de la version publique."""
        alertes = get_toutes_alertes()
        for i, a in enumerate(alertes):
            assert a['severite'] in self.SEVERITES_VALIDES, \
                f"Alerte {i} : sévérité invalide '{a['severite']}'"

    def test_categories_valides(self, db_test):
        """Documentation retirée de la version publique."""
        alertes = get_toutes_alertes()
        for i, a in enumerate(alertes):
            assert a['categorie'] in self.CATEGORIES_VALIDES, \
                f"Alerte {i} : catégorie inconnue '{a['categorie']}'"

    def test_triee_severite_decroissante(self, db_test):
        """Documentation retirée de la version publique."""
        alertes = get_toutes_alertes()
        ordre = {'critique': 0, 'avertissement': 1, 'info': 2}
        for i in range(1, len(alertes)):
            prev = ordre.get(alertes[i - 1]['severite'], 9)
            curr = ordre.get(alertes[i]['severite'], 9)
            assert prev <= curr, \
                f"Tri incorrect : '{alertes[i-1]['severite']}' avant '{alertes[i]['severite']}'"

    def test_filtre_par_categorie(self, db_test):
        """Documentation retirée de la version publique."""
        for cat in CATEGORIES_ALERTES.keys():
            alertes = get_toutes_alertes(categorie=cat)
            for a in alertes:
                assert a['categorie'] == cat, \
                    f"Filtre catégorie '{cat}' : alerte de catégorie '{a['categorie']}' reçue"

    def test_filtre_par_severite(self, db_test):
        """Documentation retirée de la version publique."""
        for sev in ('critique', 'avertissement', 'info'):
            alertes = get_toutes_alertes(severite=sev)
            for a in alertes:
                assert a['severite'] == sev, \
                    f"Filtre sévérité '{sev}' : alerte de sévérité '{a['severite']}' reçue"

    def test_base_vide_retourne_liste_vide_ou_info(self, db_test):
        """Documentation retirée de la version publique."""
        alertes = get_toutes_alertes()
        critiques = [a for a in alertes if a['severite'] == 'critique']

        assert len(critiques) == 0, \
            f"Base vide : {len(critiques)} alerte(s) critique(s) inattendues"

def _seed_mode_suivi(db_path, id_societe, mode_suivi):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, mode_suivi_defaut)
        VALUES (?, ?, ?)
        """,
        (id_societe, f"SCI {id_societe}", mode_suivi),
    )
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, usage_bien,
            surface_m2, statut_bien, archive
        ) VALUES (?, ?, ?, 'habitation_nu', 30.0, 'Loue', 0)
        """,
        (f"BIEN-{id_societe}", id_societe, f"1 rue {id_societe}"),
    )
    conn.execute(
        """
        INSERT INTO locataires (
            id_locataire, id_bien_affecte, identite_complete, statut_locataire
        ) VALUES (?, ?, ?, 'Actif')
        """,
        (f"LOC-{id_societe}", f"BIEN-{id_societe}", f"Locataire {id_societe}"),
    )
    conn.commit()
    conn.close()

def test_alertes_mode_suivi_bancaire_patrimonial_filtrent_baux_locataires(db_test, monkeypatch):
    for mode in ("suivi_bancaire", "suivi_patrimonial_veille"):
        id_societe = f"SOC-{mode}"
        _seed_mode_suivi(db_test, id_societe, mode)

        monkeypatch.setattr(
            alertes_module,
            "get_alertes_baux_dashboard",
            lambda jours=90, id_societe=None: [
                {
                    "id_locataire": f"LOC-{id_societe}",
                    "id_bien": f"BIEN-{id_societe}",
                    "identite_complete": "Locataire filtre",
                    "adresse_complete": "1 rue filtre",
                    "date_expiration_bail": "2026-06-01",
                    "jours": 20,
                }
            ],
        )
        alertes_module.vider_cache_alertes()

        alertes = get_toutes_alertes(id_societe=id_societe, categorie="baux")

        assert alertes == []

def test_alertes_suivi_complet_reste_inchange_pour_baux(db_test, monkeypatch):
    id_societe = "SOC-COMPLET-ALERTES"
    _seed_mode_suivi(db_test, id_societe, "suivi_complet")
    monkeypatch.setattr(
        alertes_module,
        "get_alertes_baux_dashboard",
        lambda jours=90, id_societe=None: [
            {
                "id_locataire": f"LOC-{id_societe}",
                "id_bien": f"BIEN-{id_societe}",
                "identite_complete": "Locataire complet",
                "adresse_complete": "1 rue complet",
                "date_expiration_bail": "2026-06-01",
                "jours": 20,
            }
        ],
    )
    alertes_module.vider_cache_alertes()

    alertes = get_toutes_alertes(id_societe=id_societe, categorie="baux")

    assert any("Bail expire" in a["message"] for a in alertes)

class TestCompterAlertesRapide:
    """Documentation retirée de la version publique."""

    def test_retourne_un_dict(self, db_test):
        """Documentation retirée de la version publique."""
        result = compter_alertes_rapide()
        assert isinstance(result, dict)

    def test_cles_attendues(self, db_test):
        """Documentation retirée de la version publique."""
        result = compter_alertes_rapide()
        for cle in ('critique', 'avertissement', 'info', 'total'):
            assert cle in result, f"Clé '{cle}' absente du résultat"

    def test_total_coherent(self, db_test):
        """Documentation retirée de la version publique."""
        result = compter_alertes_rapide()
        assert result['total'] == result['critique'] + result['avertissement']

    def test_base_vide_total_zero(self, db_test):
        """Documentation retirée de la version publique."""
        result = compter_alertes_rapide()
        assert result['total'] == 0

@pytest.fixture
def app_test(db_test):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core
    import app as application

    application.app.config['TESTING'] = True
    application.app.config['WTF_CSRF_ENABLED'] = False
    return application.app

class TestDashboardIndex:
    """Documentation retirée de la version publique."""

    def test_status_200(self, app_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as client:
            resp = client.get('/aujourdhui')
        assert resp.status_code == 200

    def test_panneau_alertes_absent_de_l_accueil(self, app_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as client:
            resp = client.get('/aujourdhui')
        html = resp.data.decode('utf-8')

        assert 'Vue d’ensemble du portefeuille' in html
        assert 'Alertes centralisées' not in html

    def test_categories_alertes_non_rendues_sur_accueil(self, app_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as client:
            resp = client.get('/aujourdhui')
        html = resp.data.decode('utf-8')
        assert 'alerte-cat-section' not in html
        assert 'panneau-alertes-body' not in html

    def test_boutons_toggle_absents_de_l_accueil(self, app_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as client:
            resp = client.get('/aujourdhui')
        html = resp.data.decode('utf-8')
        assert 'filtrerAlertesPanel' not in html
        assert 'toggles-severite-panel' not in html

    def test_lien_alertes_reste_disponible_sur_accueil(self, app_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as client:
            resp = client.get('/aujourdhui')
        html = resp.data.decode('utf-8')
        assert 'href="/a-traiter' in html

    def test_filtre_par_societe_ne_plante_pas(self, app_test):
        """Documentation retirée de la version publique."""
        with app_test.test_client() as client:
            resp = client.get('/aujourdhui?id_societe=soc_inexistante')
        assert resp.status_code == 200
