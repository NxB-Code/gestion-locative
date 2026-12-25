"""Documentation retirée de la version publique."""
import io
import sqlite3

from openpyxl import load_workbook

from db.loyers import generer_flux_mensuels

def _seed_locataire(db_path, id_bien, id_locataire, nom, id_societe="soc_ms2"):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI MS-2 Test', 0)", (id_societe,),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, '1 rue MS-2', 70000, 6000, 42.0, 'Loué', 0)""",
        (id_bien, id_societe),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, charges_actuelles)
           VALUES (?, ?, ?, '2024-01-01', '', 'Actif',
                   70000, 6000, 70000, 70000, 6000)""",
        (id_locataire, nom, id_bien),
    )
    conn.commit()
    conn.close()

def test_lien_export_present_dans_nav_page_accueil(app_test):
    """Documentation retirée de la version publique."""
    from tests.test_arborescence_navigation_e4 import NavigationHTML

    resp = app_test.get('/', follow_redirects=True)
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    export = NavigationHTML(html).ids['arborescence']['export_nav']
    assert export['libelle'] == 'Export Excel'

    assert export['href'].split('?')[0] == '/export'
    assert app_test.get(export['href']).status_code == 200

def test_page_export_repond_200_avec_formulaire(app_test):
    resp = app_test.get('/export')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'name="date_debut"' in html
    assert 'name="date_fin"' in html
    assert 'name="id_societe"' in html
    assert 'name="id_locataire"' in html
    assert 'name="id_bail"' in html

def test_export_excel_filtre_par_dates_differentes(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_loc = "MS2-LOC-UN"
    _seed_locataire(db_test, "BIEN-MS2-A", id_loc, "Locataire MS2")

    nb_crees_janv, _, _ = generer_flux_mensuels("2026-01")
    nb_crees_juin, _, _ = generer_flux_mensuels("2026-06")
    assert nb_crees_janv == 1
    assert nb_crees_juin == 1

    resp_janvier = app_test.get(
        '/export/excel?date_debut=2026-01-01&date_fin=2026-01-31'
    )
    resp_juin = app_test.get(
        '/export/excel?date_debut=2026-06-01&date_fin=2026-06-30'
    )

    for resp in (resp_janvier, resp_juin):
        assert resp.status_code == 200
        assert resp.content_type == (
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )

    def mois_dans_feuille_flux(resp):
        wb = load_workbook(io.BytesIO(resp.data))
        ws = wb['Flux financiers']
        return {row[1] for row in ws.iter_rows(min_row=2, values_only=True) if row[1]}

    mois_janvier = mois_dans_feuille_flux(resp_janvier)
    mois_juin = mois_dans_feuille_flux(resp_juin)

    assert mois_janvier == {"2026-01"}
    assert mois_juin == {"2026-06"}
    assert mois_janvier != mois_juin
