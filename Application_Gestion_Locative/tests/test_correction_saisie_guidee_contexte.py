"""Documentation retirée de la version publique."""
import sqlite3
from html.parser import HTMLParser

def _seed_bien_sans_locataire_actif(db_path: str) -> None:
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, archive)
        VALUES (?, ?, 0)
        """,
        ("SOC_GUIDE", "SCI Guidee"),
    )
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, type_lot, regime_location,
            usage_bien, surface_m2, loyer_hc_base, dpe_classe, statut_bien,
            gestion_deleguee, zone_tendue, archive
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
        """,
        (
            "B_GUIDE",
            "SOC_GUIDE",
            "1 rue du Test 75000 Paris",
            "Appartement",
            "Vide",
            "habitation_nu",
            42.0,
            78000,
            "D",
            "Loue",
            0,
            0,
        ),
    )
    conn.commit()
    conn.close()

def test_saisie_guidee_genere_lien_locataires_contextualise(app_test, db_test):
    _seed_bien_sans_locataire_actif(db_test)

    resp = app_test.get("/parametres/saisie-guidee")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert "/locataires?" in body
    assert "origine=saisie-guidee" in body
    assert (
        "retour=%2Fparametres%2Fsaisie-guidee" in body
        or "retour=/parametres/saisie-guidee" in body
    )
    assert "focus_bien=B_GUIDE" in body
    assert "action_code=rattacher_locataire_actif" in body

def test_saisie_guidee_affiche_filtres_gras_et_acces_sidebar(app_test, db_test):
    _seed_bien_sans_locataire_actif(db_test)

    resp = app_test.get("/parametres/saisie-guidee")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert 'class="form-label small fw-semibold mb-1" for="filtre-societe"' in body
    assert 'class="form-label small fw-semibold mb-1" for="filtre-priorite"' in body

    from tests.test_arborescence_navigation_e4 import NavigationHTML
    entree = NavigationHTML(body).ids['arborescence']['saisie_guidee']
    assert entree['actif'] is True
    assert entree['href'].split('?')[0] == '/parametres/saisie-guidee'
    assert "Saisie guid" in body

def test_locataires_avec_contexte_affiche_bandeau_et_retour(app_test, db_test):
    _seed_bien_sans_locataire_actif(db_test)

    resp = app_test.get(
        "/locataires?origine=saisie-guidee&retour=/parametres/saisie-guidee"
        "&focus_bien=B_GUIDE&action_code=rattacher_locataire_actif"
        "&statut=Actif&id_societe=SOC_GUIDE&q=B_GUIDE"
    )
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert 'data-testid="bandeau-saisie-guidee"' in body
    assert "Rattacher un locataire actif" in body
    assert "B_GUIDE" in body
    assert "SCI Guidee" in body
    assert "Retour au parcours guid" in body
    assert 'href="/parametres/saisie-guidee"' in body

def test_locataires_sans_contexte_n_affiche_pas_bandeau(app_test):
    resp = app_test.get("/locataires")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert 'data-testid="bandeau-saisie-guidee"' not in body

def test_locataires_tableau_est_dans_un_conteneur_responsive(app_test):
    resp = app_test.get("/locataires")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert 'data-testid="locataires-table-responsive"' in body
    class ConteneurLocataires(HTMLParser):
        classes = None

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == 'div' and attrs.get('data-testid') == 'locataires-table-responsive':
                self.classes = set(attrs.get('class', '').split())

    conteneur = ConteneurLocataires()
    conteneur.feed(body)
    assert conteneur.classes is not None
    assert 'table-responsive' in conteneur.classes
    assert '<table class="table table-hover mb-0 sortable">' in body
