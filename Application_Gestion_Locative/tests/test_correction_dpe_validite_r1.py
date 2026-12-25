"""Documentation retirée de la version publique."""
import sqlite3
import os
import base64

import pytest

def _seed(db_path, *, emission='2022-01-01', expiration='', lien_bien=True,
          lien_locataire=False, legacy=''):
    with sqlite3.connect(db_path) as conn:
        conn.execute("INSERT INTO societes(id_societe, nom_societe) VALUES ('SCI-CL18', 'SCI fictive')")
        conn.execute("""INSERT INTO biens(id_bien, id_societe, adresse_complete, surface_m2,
                     type_lot, regime_location, usage_bien, dpe_classe)
                     VALUES ('BIEN-CL18', 'SCI-CL18', 'Adresse fictive', 45,
                             'Appartement', 'Vide', 'habitation_nu', 'D')""")
        conn.execute("""INSERT INTO locataires(id_locataire, id_bien_affecte, identite_complete,
                     statut_locataire, date_entree_bail, loyer_hc_bail, charges_bail)
                     VALUES ('LOC-CL18', 'BIEN-CL18', 'Locataire fictif', 'Actif',
                             '2026-10-01', 85000, 5000)""")
        conn.execute("""INSERT INTO documents(id_document, type_entite, id_entite,
                     type_document, nom_fichier, date_emission, date_expiration, statut)
                     VALUES ('DOC-CL18', ?, ?, 'diagnostic_dpe', 'dpe-fictif.pdf', ?, ?, 'Valide')""",
                     (legacy, 'LOC-CL18' if legacy == 'locataire' else '', emission, expiration))
        if lien_bien:
            conn.execute("INSERT INTO document_biens(id_document,id_bien) VALUES ('DOC-CL18','BIEN-CL18')")
        if lien_locataire:
            conn.execute("INSERT INTO document_locataires(id_document,id_locataire) VALUES ('DOC-CL18','LOC-CL18')")

def test_assistant_date_acte_reelle_puis_docx(app_test, db_test):
    from db.loyers import get_locataire_pour_avis
    _seed(db_test)
    loc = get_locataire_pour_avis('LOC-CL18')
    assert 'date_signature' not in loc
    debut = app_test.get('/locataire/LOC-CL18/bail/assistant')
    assert debut.status_code == 200
    assert 'Créer un bail' in debut.get_data(as_text=True)
    sans_date = app_test.get('/locataire/LOC-CL18/bail/assistant?etape=controles')
    assert 'Renseigner la date de conclusion' in sans_date.get_data(as_text=True)
    dates = app_test.get('/locataire/LOC-CL18/bail/assistant?etape=dates')
    assert 'name="date_conclusion"' in dates.get_data(as_text=True)
    refuse = app_test.post('/locataire/LOC-CL18/baux/telecharger-ephemere',
                           data={'date_debut': '2026-10-01'})

    assert refuse.status_code == 200 and 'html' in refuse.mimetype
    assert 'name="date_conclusion"' in refuse.get_data(as_text=True)
    controle = app_test.get('/locataire/LOC-CL18/bail/assistant?etape=controles&date_conclusion=2026-09-27&date_debut=2026-10-01')
    assert controle.status_code == 200
    assert 'Aucun point bloquant' in controle.get_data(as_text=True)
    sortie = app_test.get('/locataire/LOC-CL18/bail/assistant?etape=sortie')
    assert 'value="2026-09-27"' in sortie.get_data(as_text=True)
    document = app_test.post('/locataire/LOC-CL18/baux/telecharger-ephemere',
                             data={'date_debut': '2026-10-01', 'date_conclusion': '2026-09-27'})
    assert document.status_code == 200
    assert document.mimetype == 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'

@pytest.mark.parametrize('lien_bien,lien_locataire,legacy,attendu', [
    (True, False, '', 'present'),
    (False, True, '', 'manquant'),
    (True, True, '', 'present'),
    (True, False, 'locataire', 'present'),
])
def test_dossier_dpe_preuve_lien_bien_apres_dedoublonnage(db_test, lien_bien,
                                                          lien_locataire, legacy, attendu):
    from services.dossier_legal import construire_dossier_legal_minimum
    from datetime import date
    _seed(db_test, lien_bien=lien_bien, lien_locataire=lien_locataire, legacy=legacy)
    dossier = construire_dossier_legal_minimum('LOC-CL18', aujourd_hui=date(2026, 9, 27))
    dpe = next(item for item in dossier['items'] if item['code'] == 'dpe_individuel')
    assert dpe['statut'] == attendu

def test_brouillon_expire_imprimable_seulement_avec_avertissement(app_test, db_test):
    _seed(db_test, emission='2018-01-01', expiration='2030-01-01')
    with sqlite3.connect(db_test) as conn:
        conn.execute("""INSERT INTO baux(id_locataire, version, statut, date_signature, date_debut)
                     VALUES ('LOC-CL18', 1, 'Brouillon', '2026-09-27', '2026-10-01')""")
    reponse = app_test.get('/bail/LOC-CL18')
    assert reponse.status_code == 200
    html = reponse.get_data(as_text=True)
    if os.environ.get('CL18_PRINT_EMIT') == '1':
        print('CL18_HTML_B64:' + base64.b64encode(html.encode('utf-8')).decode('ascii'))
    assert 'BROUILLON NON SIGNABLE' in html
    assert 'class="print-warning"' in html
    assert 'disabled title="DPE à qualifier avant signature"' in html
    assert 'Téléchargement bloqué' in html

def test_liste_et_alerte_recalculent_dpe_ancien(app_test, db_test):
    from db.alertes import get_documents_expirants
    from db.documents import get_documents, count_documents
    _seed(db_test, emission='2018-01-01', expiration='2030-01-01')
    alertes = {d['id_document']: d for d in get_documents_expirants(60)}
    assert alertes['DOC-CL18']['date_expiration'] == '2025-01-01'
    assert alertes['DOC-CL18']['statut'] == 'Expiré'
    expirants = get_documents(mode='expirants')
    assert any(d['id_document'] == 'DOC-CL18' for d in expirants)
    assert count_documents(mode='expirants') == len(expirants)
    html = app_test.get('/documents?mode=tous').get_data(as_text=True)
    assert 'DPE temporel expiré' in html
    assert 'Échéance saisie : 2030-01-01' in html
    assert '01/01/2025' in html
