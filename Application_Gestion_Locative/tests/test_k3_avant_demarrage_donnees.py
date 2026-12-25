"""Documentation retirée de la version publique."""
import io
import re
import sqlite3
from datetime import date

import pytest

SOC_SCI, SOC_PP, SOC_LMNP = 'K-SCI', 'K-PP', 'K-LMNP'
MESSAGE_2026 = "Le logiciel ne contient pas de données avant le 01/01/2026 : cette année ne peut pas être déclarée depuis le logiciel."

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

def _plancher(db, annee):
    _sql(db, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', ?, '')",
         (str(annee),))

def _horloge(monkeypatch, annee):
    import db.revision_irl as revision_irl
    monkeypatch.setattr(revision_irl, 'aujourdhui', lambda: date(annee, 10, 27))

@pytest.fixture
def semis(db_test):
    """Documentation retirée de la version publique."""
    for id_soc, forme, regime in ((SOC_SCI, 'SCI', 'IR'), (SOC_PP, 'Nom propre', 'IR'), (SOC_LMNP, 'SARL', 'LMNP')):
        _sql(db_test, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, archive, siren) "
                      "VALUES (?, ?, ?, ?, 0, '123456789')", (id_soc, 'Entité ' + id_soc, regime, forme))
        _sql(db_test, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
                      "surface_m2, statut_bien, archive, type_lot, regime_location, usage_bien) "
                      "VALUES (?, ?, ?, 50000, 0, 40.0, 'Loué', 0, 'Appartement', 'Vide', 'habitation_nu')",
             ('B-' + id_soc, id_soc, 'Adresse ' + id_soc))
        _sql(db_test, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                      "statut_locataire, loyer_hc_bail, archive) VALUES (?, ?, ?, '2024-01-01', 'Actif', 50000, 0)",
             ('L-' + id_soc, 'Locataire ' + id_soc, 'B-' + id_soc))
        for annee in (2025, 2026):
            _sql(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                          "charges_appelees, total_appele, total_encaisse_reel, date_encaissement, statut_paiement, "
                          "archive) VALUES (?, ?, ?, 50000, 0, 50000, 50000, ?, 'Soldé', 0)",
                 (f'FLX-{id_soc}-{annee}', f'{annee}-03', 'L-' + id_soc, f'{annee}-03-10'))
    return db_test

def _html(rep):
    return rep.get_data(as_text=True)

def _surfaces(annee):
    return {
        'synthese': f'/fiscal?societe={SOC_SCI}&annee={annee}',
        'page 2072': f'/fiscal/2072/{SOC_SCI}?annee={annee}',
        'complements': f'/fiscal/2072/{SOC_PP}?annee={annee}',
        'consolidee': f'/fiscal/consolidee?annee={annee}',
    }

@pytest.mark.parametrize('surface', ['synthese', 'page 2072', 'complements', 'consolidee'])
def test_b3_une_annee_avant_le_demarrage_affiche_le_message_et_aucun_chiffre(app_test, semis, surface):
    rep = app_test.get(_surfaces(2025)[surface])
    assert rep.status_code == 200
    html = _html(rep)
    bloc = re.search(r'<div[^>]*data-testid="fiscal-avant-demarrage".*?</div>\s*</div>', html, re.S)
    assert bloc and MESSAGE_2026 in bloc.group(0).replace('&nbsp;', ' ').replace('\xa0', ' ')

    assert 'Exercice à vérifier' not in html and 'bandeau-fiscal-qualite' not in html
    assert '0,00' not in html and 'fiscal-synthese-2044-table-responsive' not in html
    assert 'fiscal-2072-resultat-table-responsive' not in html and 'Total global' not in html

@pytest.mark.parametrize('surface', ['synthese', 'page 2072', 'consolidee'])
def test_b3_temoin_l_annee_du_demarrage_affiche_ses_chiffres(app_test, semis, surface):
    """Documentation retirée de la version publique."""
    html = _html(app_test.get(_surfaces(2026)[surface]))
    assert 'data-testid="fiscal-avant-demarrage"' not in html
    assert '500,00' in html.replace('\xa0', ' ')

def test_b3_la_date_du_message_est_lue_sur_le_plancher_pas_ecrite_en_dur(app_test, semis):
    """Documentation retirée de la version publique."""
    _plancher(semis, 2024)
    html = _html(app_test.get(_surfaces(2023)['synthese']))
    assert "Le logiciel ne contient pas de données avant le 01/01/2024" in html.replace('\xa0', ' ')
    assert '01/01/2026' not in html

    assert 'data-testid="fiscal-avant-demarrage"' not in _html(app_test.get(_surfaces(2025)['synthese']))

def test_b3_l_export_d_une_annee_avant_le_demarrage_n_est_pas_un_classeur_a_zero(app_test, semis):
    rep = app_test.get(f'/fiscal/export/{SOC_SCI}?annee=2025', follow_redirects=False)
    assert rep.status_code == 302 and '/fiscal' in rep.headers['Location']
    assert 'spreadsheetml' not in (rep.headers.get('Content-Type') or '')
    suivi = app_test.get(f'/fiscal/export/{SOC_SCI}?annee=2025', follow_redirects=True)
    assert MESSAGE_2026 in _html(suivi).replace('&nbsp;', ' ').replace('\xa0', ' ')

    ok = app_test.get(f'/fiscal/export/{SOC_SCI}?annee=2026')
    assert ok.status_code == 200 and 'spreadsheetml' in ok.headers['Content-Type']

def test_b3_l_attestation_d_une_annee_avant_le_demarrage_n_est_pas_chiffree(app_test, semis):
    """Documentation retirée de la version publique."""
    _sql(semis, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut, numero_fiscal) "
                f"VALUES ('AS-K', '{SOC_SCI}', 'A. Test', 100.0, 'Actif', '1111111111111')")
    ok = app_test.get(f'/fiscal/2072/{SOC_SCI}/attestation/AS-K?annee=2026')
    assert ok.status_code == 200 and '500,00' in _html(ok).replace('\xa0', ' ')
    rep = app_test.get(f'/fiscal/2072/{SOC_SCI}/attestation/AS-K?annee=2025', follow_redirects=False)
    assert rep.status_code == 302 and rep.headers['Location'].startswith('/fiscal?')
    suivi = app_test.get(f'/fiscal/2072/{SOC_SCI}/attestation/AS-K?annee=2025', follow_redirects=True)
    assert MESSAGE_2026 in _html(suivi).replace('&nbsp;', ' ').replace('\xa0', ' ')
    assert 'ATTESTATION DE QUOTE-PART' not in _html(suivi)

def _annee_affichee(app, url):
    html = _html(app.get(url))
    pill = re.search(r'Exercice <span class="ui-date ms-1">(\d{4})</span>', html)
    return int(pill.group(1)) if pill else None

@pytest.mark.parametrize('horloge, plancher, attendu', [
    (2026, None, 2026),
    (2028, None, 2027),
    (2026, 2024, 2025),
    (2026, 2026, 2026),
])
def test_l_annee_par_defaut_est_le_maximum_de_n_moins_1_et_du_demarrage(app_test, semis, monkeypatch,
                                                                       horloge, plancher, attendu):
    _horloge(monkeypatch, horloge)
    if plancher:
        _plancher(semis, plancher)
    assert _annee_affichee(app_test, f'/fiscal?societe={SOC_SCI}') == attendu

    for url in ('/fiscal/consolidee', f'/fiscal/2072/{SOC_SCI}'):
        html = _html(app_test.get(url))
        assert re.search(rf'<option value="{attendu}"\s+selected', html), url

@pytest.mark.parametrize('url', ['/fiscal/consolidee', f'/fiscal/2072/{SOC_SCI}', f'/fiscal?societe={SOC_SCI}'])
def test_l_annee_par_defaut_ne_tombe_jamais_dans_le_message_avant_demarrage(app_test, semis, monkeypatch, url):
    _horloge(monkeypatch, 2026)
    assert 'data-testid="fiscal-avant-demarrage"' not in _html(app_test.get(url))

def test_l_export_par_defaut_ne_tombe_pas_dans_le_message(app_test, semis, monkeypatch):
    _horloge(monkeypatch, 2026)
    rep = app_test.get(f'/fiscal/export/{SOC_SCI}', follow_redirects=False)
    assert rep.status_code == 200 and 'spreadsheetml' in rep.headers['Content-Type']

def _titre_xlsx(rep):
    import openpyxl
    return openpyxl.load_workbook(io.BytesIO(rep.data)).active['A1'].value

@pytest.mark.parametrize('forme, formulaire', [('SCI', '2072 + 2042 (attestations)'), ('S.C.I.', '2072 + 2042 (attestations)'),
                                                ('Nom propre', '2044 + 2042'), ('Indivision', '2044 + 2042'),
                                                ('', '2044 + 2042')],
                         ids=['sci', 'sci-points', 'nom-propre', 'indivision', 'forme-vide'])
def test_l_export_annonce_la_declaration_de_la_nature_de_l_entite(app_test, semis, forme, formulaire):
    _sql(semis, "UPDATE societes SET forme_juridique = ? WHERE id_societe = ?", (forme, SOC_SCI))
    rep = app_test.get(f'/fiscal/export/{SOC_SCI}?annee=2026')
    assert rep.status_code == 200
    titre = _titre_xlsx(rep)
    assert f'| Formulaire : {formulaire}' in titre

def test_l_export_lit_la_forme_pas_le_nom(app_test, semis):
    """Documentation retirée de la version publique."""
    _sql(semis, "UPDATE societes SET nom_societe = 'Nom Exemple ex-SCI', forme_juridique = 'Nom propre' WHERE id_societe = ?",
         (SOC_SCI,))
    assert '| Formulaire : 2044 + 2042' in _titre_xlsx(app_test.get(f'/fiscal/export/{SOC_SCI}?annee=2026'))

def test_le_titre_declaration_2044_n_est_pas_affiche_pour_une_entite_lmnp(app_test, semis):
    lmnp = _html(app_test.get(f'/fiscal?societe={SOC_LMNP}&annee=2026'))
    assert 'Déclaration 2044' not in lmnp and 'Synthèse fiscale' in lmnp
    ir = _html(app_test.get(f'/fiscal?societe={SOC_PP}&annee=2026'))
    assert 'Déclaration 2044' in ir

@pytest.mark.parametrize('regime', ['LMP', 'IS'])
def test_le_titre_2044_disparait_aussi_pour_lmp_et_is(app_test, semis, regime):
    _sql(semis, "UPDATE societes SET regime_fiscal = ? WHERE id_societe = ?", (regime, SOC_LMNP))
    assert 'Déclaration 2044' not in _html(app_test.get(f'/fiscal?societe={SOC_LMNP}&annee=2026'))
