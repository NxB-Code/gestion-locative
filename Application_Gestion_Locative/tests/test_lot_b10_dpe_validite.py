"""Documentation retirée de la version publique."""
import os
import sqlite3
from datetime import date

import pytest

from services.generation_bail import valider_reglementaire_bail
from services.validite_dpe import evaluer_validite_dpe

TEMPLATES = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'templates')
APRES_TOUT = date(2099, 1, 1)

pytestmark = pytest.mark.usefixtures('horloge_dpe')

def _doc(emission, expiration='', identifiant='DPE-B10'):
    return {'id_document': identifiant, 'type_document': 'diagnostic_dpe',
            'date_emission': emission, 'date_expiration': expiration,
            'nom_fichier': identifiant + '.pdf'}

def _statut(emission, acte, expiration=''):
    return evaluer_validite_dpe(_doc(emission, expiration), acte, date_controle=APRES_TOUT)

@pytest.mark.parametrize('emission,acte,attendu', [

    ('2013-01-01', '2022-12-31', 'valide'),
    ('2013-01-01', '2023-01-01', 'expire'),
    ('2017-12-31', '2022-12-31', 'valide'),
    ('2017-12-31', '2023-01-01', 'expire'),

    ('2018-01-01', '2024-12-31', 'valide'),
    ('2018-01-01', '2025-01-01', 'expire'),
    ('2021-06-30', '2024-12-31', 'valide'),
    ('2021-06-30', '2025-01-01', 'expire'),

    ('2021-07-01', '2031-06-30', 'valide'),
    ('2021-07-01', '2031-07-01', 'expire'),
    ('2021-07-01', '2030-07-01', 'valide'),
    ('2026-01-15', '2036-01-14', 'valide'),
    ('2026-01-15', '2036-01-15', 'expire'),

    ('2012-12-31', '2022-12-30', 'valide'),
    ('2012-12-31', '2022-12-31', 'expire'),
    ('2012-12-31', '2023-01-01', 'expire'),
], ids=lambda v: str(v))
def test_bornes_des_deux_cotes(emission, acte, attendu):
    assert _statut(emission, acte)['statut'] == attendu

@pytest.mark.parametrize('emission,echeance', [
    ('2012-12-31', date(2022, 12, 31)),
    ('2013-01-01', date(2023, 1, 1)),
    ('2017-12-31', date(2023, 1, 1)),
    ('2018-01-01', date(2025, 1, 1)),
    ('2021-06-30', date(2025, 1, 1)),
    ('2021-07-01', date(2031, 7, 1)),
], ids=['avant-2013', 'borne-2013', 'fin-2017', 'borne-2018', 'fin-juin-2021', 'borne-juillet-2021'])
def test_echeance_exacte_par_tranche(emission, echeance):
    assert _statut(emission, '2022-01-01')['echeance'] == echeance

def test_dpe_valide_a_la_date_de_l_acte_meme_expire_aujourd_hui():
    piece = _doc('2018-01-01')
    bien = {'dpe_classe': 'D'}

    assert valider_reglementaire_bail('B', bien, piece, {'date_signature': '2024-12-31'}) is None
    assert 'expiré' in valider_reglementaire_bail('B', bien, piece, {'date_signature': '2025-01-01'})

def test_dpe_expire_a_la_date_de_l_acte_meme_si_valide_aujourd_hui():
    piece = _doc('2026-01-15')
    bien = {'dpe_classe': 'D'}

    assert 'expiré' in valider_reglementaire_bail('B', bien, piece, {'date_signature': '2036-01-15'})

@pytest.mark.parametrize('emission', ['', '   ', 'pas-une-date', '2026-13-45', '27/09/2026'],
                         ids=['vide', 'blancs', 'texte', 'mois-impossible', 'format-fr'])
def test_date_d_emission_absente_ou_illisible_est_inconnue(emission):
    assert _statut(emission, '2026-09-27')['statut'] == 'inconnu'
    erreur = valider_reglementaire_bail('B', {'dpe_classe': 'D'}, _doc(emission),
                                        {'date_signature': '2026-09-27'})
    assert erreur and 'validité inconnue' in erreur

def test_emission_posterieure_a_l_acte_est_inconnue_pas_valide():
    assert _statut('2026-09-28', '2026-09-27')['statut'] == 'inconnu'

def test_emission_posterieure_au_controle_est_inconnue():
    r = evaluer_validite_dpe(_doc('2026-10-01'), '2027-01-01', date_controle=date(2026, 9, 27))
    assert r['statut'] == 'inconnu'

@pytest.mark.parametrize('typ', ['dpe_copropriete', 'dpe_collectif'], ids=['type-copro', 'type-collectif'])
def test_dpe_collectif_refuse_pour_le_bail(typ):
    piece = {**_doc('2025-01-01'), 'type_document': typ, 'nom_fichier': 'dpe.pdf'}
    erreur = valider_reglementaire_bail('B', {'dpe_classe': 'D'}, piece,
                                        {'date_signature': '2026-09-27'})
    assert erreur and 'non confirmé' in erreur

def test_dpe_individuel_valide_est_accepte():
    assert valider_reglementaire_bail('B', {'dpe_classe': 'D'}, _doc('2025-01-01'),
                                      {'date_signature': '2026-09-27'}) is None

def test_echeance_saisie_raccourcit_et_nomme_son_champ():
    erreur = valider_reglementaire_bail(
        'B', {'dpe_classe': 'D'}, _doc('2025-01-01', '2026-01-01'), {'date_signature': '2026-09-27'})
    assert 'expiré' in erreur and "« Date d'expiration »" in erreur

def test_echeance_saisie_incoherente_est_inconnue_et_nomme_son_champ():
    erreur = valider_reglementaire_bail(
        'B', {'dpe_classe': 'D'}, _doc('2025-01-01', '2024-01-01'), {'date_signature': '2026-09-27'})
    assert 'validité inconnue' in erreur and "« Date d'expiration »" in erreur

def _gabarit(nom):
    with open(os.path.join(TEMPLATES, nom), encoding='utf-8') as fh:
        return fh.read()

def test_gestes_nommes_existent_dans_la_fiche_du_document():
    fiche = _gabarit('documents_form.html')
    assert "Date d'émission" in fiche and 'name="date_emission"' in fiche
    assert "Date d'expiration" in fiche and 'name="date_expiration"' in fiche

    bien = {'dpe_classe': 'D'}
    acte = {'date_signature': '2026-09-27'}
    msgs = [
        valider_reglementaire_bail('B', bien, _doc(''), acte),
        valider_reglementaire_bail('B', bien, _doc('2018-01-01'), acte),
        valider_reglementaire_bail('B', bien, _doc('2025-01-01', '2026-01-01'), acte),
    ]
    for msg in msgs:
        assert "« Date d'émission »" in msg or "« Date d'expiration »" in msg, msg

def test_message_collectif_nomme_le_geste_type_du_document():
    erreur = valider_reglementaire_bail(
        'B', {'dpe_classe': 'D'}, {**_doc('2025-01-01'), 'type_document': 'dpe_copropriete'},
        {'date_signature': '2026-09-27'})
    assert 'corrigez son type dans la fiche du document' in erreur
    assert 'sinon ajoutez le DPE individuel du logement' in erreur
    assert 'name="type_document"' in _gabarit('documents_form.html')

def test_apercu_du_bail_porte_le_lien_du_geste():
    assert 'blocage.url' in _gabarit('bail_apercu.html')
    assert 'b.url' in _gabarit('bail_assistant.html')

def _semer(db_path, emission, type_document='diagnostic_dpe', nom='dpe-b10.pdf', expiration=''):
    from db.gestion import creer_bail_record
    with sqlite3.connect(db_path) as conn:
        conn.execute("INSERT INTO societes(id_societe, nom_societe) VALUES ('SCI-B10', 'SCI fictive')")
        conn.execute("""INSERT INTO biens(id_bien, id_societe, adresse_complete, surface_m2,
                     type_lot, regime_location, usage_bien, dpe_classe)
                     VALUES ('BIEN-B10', 'SCI-B10', 'Adresse fictive', 45,
                             'Appartement', 'Vide', 'habitation_nu', 'D')""")
        conn.execute("""INSERT INTO locataires(id_locataire, id_bien_affecte, identite_complete,
                     statut_locataire, date_entree_bail, loyer_hc_bail, charges_bail)
                     VALUES ('LOC-B10', 'BIEN-B10', 'Locataire fictif', 'Actif',
                             '2026-10-01', 85000, 5000)""")
        conn.execute("""INSERT INTO documents(id_document, type_entite, id_entite, type_document,
                     nom_fichier, date_emission, date_expiration, statut)
                     VALUES ('DOC-B10', 'bien', 'BIEN-B10', ?, ?, ?, ?, 'Valide')""",
                     (type_document, nom, emission, expiration))
    return creer_bail_record('LOC-B10', type_bail='Nouveau', date_debut='2026-10-01', date_fin='')

def _messages_flash(client):
    with client.session_transaction() as sess:
        return [str(texte) for _, texte in sess.get('_flashes', [])]

def _statut_bail(db_path, id_bail):
    with sqlite3.connect(db_path) as conn:
        return conn.execute("SELECT statut FROM baux WHERE id_bail = ?", (id_bail,)).fetchone()[0]

@pytest.mark.parametrize('emission,type_document,nom,morceau', [
    ('2017-12-31', 'diagnostic_dpe', 'dpe-b10.pdf', 'DPE expiré'),
    ('', 'diagnostic_dpe', 'dpe-b10.pdf', 'DPE de validité inconnue'),
], ids=['expire', 'inconnu'])
def test_signature_refusee_avec_lien_vers_la_fiche_du_document(
        app_test, db_test, emission, type_document, nom, morceau):
    id_bail = _semer(db_test, emission, type_document, nom)
    avant = _statut_bail(db_test, id_bail)
    reponse = app_test.post(f'/bail/{id_bail}/signer', data={'date_signature': '2026-09-27'})
    assert reponse.status_code == 302
    assert _statut_bail(db_test, id_bail) == avant
    flash = ' '.join(_messages_flash(app_test))
    assert morceau in flash
    assert '/documents/DOC-B10/modifier' in flash
    assert 'Corriger la fiche du document DPE' in flash
    fiche = app_test.get('/documents/DOC-B10/modifier')
    assert fiche.status_code == 200
    html = fiche.get_data(as_text=True)
    assert 'name="date_emission"' in html and 'name="date_expiration"' in html

def test_signature_levee_par_le_geste_nomme(app_test, db_test):
    id_bail = _semer(db_test, '')
    refus = app_test.post(f'/bail/{id_bail}/signer', data={'date_signature': '2026-09-27'})
    assert refus.status_code == 302 and _statut_bail(db_test, id_bail) != 'Signé'
    with sqlite3.connect(db_test) as conn:
        conn.execute("UPDATE documents SET date_emission='2022-01-01' WHERE id_document='DOC-B10'")
    app_test.post(f'/bail/{id_bail}/signer', data={'date_signature': '2026-09-27'})
    assert _statut_bail(db_test, id_bail) == 'Signé'

def test_signature_a_une_date_ou_le_dpe_etait_valide(app_test, db_test):
    id_bail = _semer(db_test, '2017-12-31')
    app_test.post(f'/bail/{id_bail}/signer', data={'date_signature': '2022-12-31'})
    assert _statut_bail(db_test, id_bail) == 'Signé'

def test_brouillon_refuse_avec_lien_et_sans_ecriture(app_test, db_test):
    _semer(db_test, '2017-12-31')
    with sqlite3.connect(db_test) as conn:
        avant = conn.execute("SELECT COUNT(*) FROM baux").fetchone()[0]
    reponse = app_test.post('/locataire/LOC-B10/baux/enregistrer-brouillon',
                            data={'date_debut': '2026-10-01', 'date_conclusion': '2026-09-27'})
    assert reponse.status_code == 302
    with sqlite3.connect(db_test) as conn:
        assert conn.execute("SELECT COUNT(*) FROM baux").fetchone()[0] == avant
    flash = ' '.join(_messages_flash(app_test))
    assert 'DPE expiré' in flash and '/documents/DOC-B10/modifier' in flash

def test_assistant_controles_affiche_le_lien_du_geste(app_test, db_test):
    _semer(db_test, '')
    page = app_test.get('/locataire/LOC-B10/bail/assistant?etape=controles'
                        '&date_conclusion=2026-09-27&date_debut=2026-10-01')
    html = page.get_data(as_text=True)
    assert 'DPE de validité inconnue' in html
    assert '/documents/DOC-B10/modifier' in html
    assert 'Corriger la fiche du document DPE' in html

def test_dpe_manquant_garde_le_lien_vers_le_bien(app_test, db_test):
    _semer(db_test, '2022-01-01')
    with sqlite3.connect(db_test) as conn:
        conn.execute("DELETE FROM documents WHERE id_document='DOC-B10'")
    page = app_test.get('/locataire/LOC-B10/bail/assistant?etape=controles'
                        '&date_conclusion=2026-09-27&date_debut=2026-10-01')
    html = page.get_data(as_text=True)
    assert 'DPE manquant' in html and 'Mettre à jour le DPE du bien' in html
    assert '/documents/DOC-B10/modifier' not in html

def test_emission_le_jour_de_l_acte_est_valide_la_veille_aussi_le_lendemain_inconnu():
    assert _statut('2026-09-27', '2026-09-27')['statut'] == 'valide'
    assert _statut('2026-09-26', '2026-09-27')['statut'] == 'valide'
    assert _statut('2026-09-28', '2026-09-27')['statut'] == 'inconnu'

def test_choisir_dpe_valide_avant_inconnu_avant_expire():
    from services.validite_dpe import choisir_dpe
    valide = _doc('2024-01-01', identifiant='VALIDE')
    inconnu = _doc('', identifiant='INCONNU')
    expire = _doc('2018-01-01', identifiant='EXPIRE')
    assert choisir_dpe([inconnu, expire, valide], date(2026, 9, 27))[0]['id_document'] == 'VALIDE'
    assert choisir_dpe([expire, inconnu], date(2026, 9, 27))[0]['id_document'] == 'INCONNU'
    assert choisir_dpe([valide, expire], date(2026, 9, 27))[0]['id_document'] == 'VALIDE'

def test_choisir_dpe_prend_le_plus_recent_parmi_les_valides():
    from services.validite_dpe import choisir_dpe
    ancien = _doc('2022-01-01', identifiant='ANCIEN')
    recent = _doc('2025-01-01', identifiant='RECENT')
    assert choisir_dpe([ancien, recent], date(2026, 9, 27))[0]['id_document'] == 'RECENT'
    assert choisir_dpe([recent, ancien], date(2026, 9, 27))[0]['id_document'] == 'RECENT'

def _semer_deux_pieces(db_path):
    """Documentation retirée de la version publique."""
    id_bail = _semer(db_path, '2017-12-31')
    with sqlite3.connect(db_path) as conn:
        conn.execute("""INSERT INTO documents(id_document, type_entite, id_entite, type_document,
                     nom_fichier, date_emission, statut)
                     VALUES ('DOC-B10-B', 'bien', 'BIEN-B10', 'diagnostic_dpe', 'dpe-b.pdf',
                             '2025-01-01', 'Valide')""")
    return id_bail

def test_piece_retenue_a_la_date_de_l_acte_pas_a_celle_du_jour(db_test):
    from routes import baux
    _semer_deux_pieces(db_test)
    assert baux._dpe_du_bien('BIEN-B10', '2022-12-31')['id_document'] == 'DOC-B10'
    assert baux._dpe_du_bien('BIEN-B10', '2026-09-27')['id_document'] == 'DOC-B10-B'

def test_signature_a_date_passee_retient_la_piece_valide_a_cette_date(app_test, db_test):
    id_bail = _semer_deux_pieces(db_test)
    app_test.post(f'/bail/{id_bail}/signer', data={'date_signature': '2022-12-31'})
    assert _statut_bail(db_test, id_bail) == 'Signé'

def test_brouillon_a_date_passee_retient_la_piece_valide_a_cette_date(app_test, db_test):
    _semer_deux_pieces(db_test)
    with sqlite3.connect(db_test) as conn:
        avant = conn.execute("SELECT COUNT(*) FROM baux").fetchone()[0]
    app_test.post('/locataire/LOC-B10/baux/enregistrer-brouillon',
                  data={'date_debut': '2022-12-31', 'date_conclusion': '2022-12-31'})
    with sqlite3.connect(db_test) as conn:
        assert conn.execute("SELECT COUNT(*) FROM baux").fetchone()[0] == avant + 1

def test_telechargement_a_date_passee_retient_la_piece_valide_a_cette_date(app_test, db_test):
    _semer_deux_pieces(db_test)
    r = app_test.post('/locataire/LOC-B10/baux/telecharger-ephemere',
                      data={'date_debut': '2022-12-31', 'date_conclusion': '2022-12-31'})
    assert r.status_code == 200
    assert r.mimetype == 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'

def test_renouvellement_a_date_passee_retient_la_piece_valide_a_cette_date(app_test, db_test):
    _semer_deux_pieces(db_test)
    with sqlite3.connect(db_test) as conn:
        avant = conn.execute("SELECT COUNT(*) FROM baux").fetchone()[0]
    app_test.post('/locataire/LOC-B10/bail/renouveler',
                  data={'date_debut': '2022-12-31', 'date_fin': '2025-12-30',
                        'loyer_hc_bail': '850', 'charges_bail': '50', 'depot_garantie_bail': '850'})
    with sqlite3.connect(db_test) as conn:
        assert conn.execute("SELECT COUNT(*) FROM baux").fetchone()[0] > avant

def test_refus_en_navigation_unifiee_est_un_refus_json_422(app_test, db_test):
    id_bail = _semer(db_test, '2017-12-31')
    r = app_test.post(f'/bail/{id_bail}/signer', data={'date_signature': '2026-09-27'},
                      headers={'X-Navigation-Unifiee': '1'})
    assert r.status_code == 422
    corps = r.get_json()
    assert corps['etat'] == 'refus'
    assert any('DPE expiré' in m for m in corps['messages'])

def test_signature_sans_date_nomme_le_champ_du_formulaire_de_signature(app_test, db_test):
    id_bail = _semer(db_test, '2022-01-01')
    r = app_test.post(f'/bail/{id_bail}/signer', data={'date_signature': ''})
    assert r.status_code == 302
    flash = ' '.join(_messages_flash(app_test))
    assert 'champ « Date de signature » du formulaire de signature' in flash
    assert '/locataire/LOC-B10/baux' in flash and 'etape=dates' not in flash
    assert _statut_bail(db_test, id_bail) != 'Signé'

    with open(os.path.join(TEMPLATES, 'baux_liste.html'), encoding='utf-8') as fh:
        liste = fh.read()
    assert 'Date de signature' in liste and 'name="date_signature"' in liste

def test_assistant_sans_date_renvoie_a_l_etape_dates(app_test, db_test):
    _semer(db_test, '2022-01-01')
    html = app_test.get('/locataire/LOC-B10/bail/assistant?etape=controles').get_data(as_text=True)
    assert 'Renseigner la date de conclusion' in html and 'etape=dates' in html
    assert 'name="date_conclusion"' in app_test.get(
        '/locataire/LOC-B10/bail/assistant?etape=dates').get_data(as_text=True)

def test_classe_g_renvoie_a_la_fiche_du_bien_meme_avec_une_piece_expiree(app_test, db_test):
    id_bail = _semer(db_test, '2017-12-31')
    with sqlite3.connect(db_test) as conn:
        conn.execute("UPDATE biens SET dpe_classe='G' WHERE id_bien='BIEN-B10'")
    app_test.post(f'/bail/{id_bail}/signer', data={'date_signature': '2026-09-27'})
    flash = ' '.join(_messages_flash(app_test))
    assert 'Interdiction de location' in flash
    assert '/biens/BIEN-B10/modifier' in flash and '/documents/DOC-B10/modifier' not in flash

def test_apercu_du_bail_affiche_le_lien_du_geste(app_test, db_test):
    _semer(db_test, '')
    with sqlite3.connect(db_test) as conn:
        conn.execute("UPDATE locataires SET date_entree_bail='2026-10-01' WHERE id_locataire='LOC-B10'")
    r = app_test.post('/locataire/LOC-B10/baux/apercu-ephemere',
                      data={'date_debut': '2026-10-01', 'date_conclusion': '2026-09-27'})
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert 'DPE de validité inconnue' in html
    assert '/documents/DOC-B10/modifier' in html and 'Corriger la fiche du document DPE' in html
