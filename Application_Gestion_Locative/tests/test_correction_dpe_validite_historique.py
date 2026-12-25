"""Documentation retirée de la version publique."""
from datetime import date
import sqlite3

import pytest
from flask import Flask

from routes import baux, biens, documents
from services.checklist_documents import _evaluer_statut
from services.generation_bail import valider_reglementaire_bail
from services.validite_dpe import choisir_dpe, est_dpe_individuel, evaluer_validite_dpe

pytestmark = pytest.mark.usefixtures('horloge_dpe')

def doc(emission='', expiration='', identifiant='DPE-1', typ='diagnostic_dpe'):
    return {'id_document': identifiant, 'type_document': typ, 'date_emission': emission,
            'date_expiration': expiration, 'nom_fichier': identifiant + '.pdf'}

@pytest.mark.parametrize('emission,acte,statut', [
    ('2017-12-31', '2022-12-31', 'valide'),
    ('2017-12-31', '2023-01-01', 'expire'),
    ('2018-01-01', '2024-12-31', 'valide'),
    ('2018-01-01', '2025-01-01', 'expire'),
    ('2021-06-30', '2025-01-01', 'expire'),
    ('2021-07-01', '2031-06-30', 'valide'),
    ('2021-07-01', '2031-07-01', 'expire'),
    ('2026-09-28', '2026-09-27', 'inconnu'),
    ('', '2026-09-27', 'inconnu'),
    ('illisible', '2026-09-27', 'inconnu'),
])
def test_bornes_dpe(emission, acte, statut):
    assert evaluer_validite_dpe(doc(emission), acte)['statut'] == statut

def test_echeance_saisie_longue_ne_prolonge_pas_et_courte_restreint():
    assert evaluer_validite_dpe(doc('2018-01-01', '2030-12-31'), '2026-09-27')['statut'] == 'expire'
    assert evaluer_validite_dpe(doc('2021-07-01', '2026-01-01'), '2026-09-27')['statut'] == 'expire'
    assert evaluer_validite_dpe(doc('2021-07-01', 'invalide'), '2026-09-27')['statut'] == 'inconnu'

def test_emission_future_meme_si_acte_prevu_plus_tard():
    resultat = evaluer_validite_dpe(doc('2026-10-01'), '2027-01-01',
                                    date_controle=date(2026, 9, 27))
    assert resultat['statut'] == 'inconnu'

def test_pdf_sans_date_et_copropriete_ne_valident_pas():
    inconnu = {**doc('', '', 'DPE_2026-09-27'),
               'ocr_texte_integral': 'Diagnostic établi le 27/09/2026'}
    assert evaluer_validite_dpe(inconnu, '2026-09-27')['statut'] == 'inconnu'
    assert not est_dpe_individuel(doc('2024-01-01', typ='dpe_copropriete'))
    collectif = doc('2024-01-01', typ='dpe_copropriete')
    assert not est_dpe_individuel(collectif)
    assert 'non confirmé' in valider_reglementaire_bail(
        'BIEN-TEST', {'dpe_classe': 'D'}, collectif, {'date_signature': '2026-09-27'})

    assert est_dpe_individuel({**doc('2024-01-01'), 'nom_fichier': 'DPE_collectif.pdf'})

def test_deux_pieces_retient_la_valide_et_statuts_coherents():
    ancien = doc('2018-01-01', '2030-12-31', 'ancien')
    recent = doc('2022-01-01', '', 'recent')
    choisi, resultat = choisir_dpe([ancien, recent], date(2026, 9, 27))
    assert choisi['id_document'] == 'recent'
    assert resultat['statut'] == 'valide'
    checklist = _evaluer_statut([ancien, recent], aujourd_hui=date(2026, 9, 27))
    assert checklist['document_principal']['id_document'] == choisi['id_document']
    assert checklist['code_statut'] == 'present_valide'
    assert valider_reglementaire_bail('BIEN-TEST', {'dpe_classe': 'D'}, choisi,
                                    {'date_signature': '2026-09-27'}) is None

def test_meme_piece_expiree_bloque_checklist_et_bail():
    ancien = doc('2021-06-30', '2030-12-31')
    assert _evaluer_statut([ancien], aujourd_hui=date(2026, 9, 27))['code_statut'] == 'expire'
    erreur = valider_reglementaire_bail('BIEN-TEST', {'dpe_classe': 'D'}, ancien,
                                       {'date_signature': '2026-09-27'})
    assert 'expiré' in erreur and 'DPE-1.pdf' in erreur

def test_date_acte_absente_bloque():
    piece = doc('2022-01-01')
    assert evaluer_validite_dpe(piece, '')['statut'] == 'inconnu'
    assert 'inconnue' in valider_reglementaire_bail('BIEN-TEST', {'dpe_classe': 'D'}, piece,
                                                 {'date_signature': ''})

def test_rattachement_nn_et_piece_concurrente_sur_base_fictive(db_test):
    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT INTO societes(id_societe, nom_societe) VALUES ('SCI-TEST', 'SCI fictive')")
        conn.execute("INSERT INTO biens(id_bien, id_societe, adresse_complete, surface_m2) VALUES ('BIEN-TEST', 'SCI-TEST', 'Adresse fictive', 45)")
        for identifiant, typ, emission in (
            ('ANCIEN', 'diagnostic_dpe', '2018-01-01'),
            ('RECENT', 'diagnostic_dpe', '2022-01-01'),
            ('COPRO', 'dpe_copropriete', '2025-01-01'),
        ):
            conn.execute("INSERT INTO documents(id_document, type_document, nom_fichier, date_emission) VALUES (?, ?, ?, ?)",
                         (identifiant, typ, identifiant + '.pdf', emission))
            conn.execute("INSERT INTO document_biens(id_document, id_bien) VALUES (?, 'BIEN-TEST')", (identifiant,))
    retenu = baux._dpe_du_bien('BIEN-TEST', '2026-09-27')
    assert retenu['id_document'] == 'RECENT'

def test_signature_et_renouvellement_refuses_avant_ecriture(monkeypatch, db_test):
    app = Flask(__name__)
    app.secret_key = 'test-dpe'
    app.register_blueprint(baux.bp)
    app.register_blueprint(biens.bp)
    app.register_blueprint(documents.bp)
    loc = {'id_locataire': 'LOC-TEST', 'id_bien_affecte': 'BIEN-TEST',
           'type_lot': 'Appartement', 'regime_location': 'Vide'}
    monkeypatch.setattr(baux, 'get_bail', lambda _id: {'id_bail': _id, 'id_locataire': 'LOC-TEST', 'statut': 'Brouillon'})
    monkeypatch.setattr(baux, 'get_locataire', lambda _id: loc)
    monkeypatch.setattr(baux, 'get_locataire_pour_avis', lambda _id: loc)
    monkeypatch.setattr(baux, 'get_bail_en_cours', lambda _id: None)
    monkeypatch.setattr(baux, 'fetchone', lambda _sql, _params: {'id_bien': 'BIEN-TEST', 'dpe_classe': 'D'})
    monkeypatch.setattr(baux, '_dpe_du_bien', lambda _id, _date: doc('2018-01-01', '2030-12-31'))
    monkeypatch.setattr(baux, 'marquer_bail_signe', lambda *_: pytest.fail('signature écrite'))
    monkeypatch.setattr(baux, 'renouveler_bail', lambda *_: pytest.fail('renouvellement écrit'))
    client = app.test_client()
    assert client.post('/bail/1/signer', data={'date_signature': '2026-09-27'}).status_code == 302
    assert client.post('/locataire/LOC-TEST/bail/renouveler',
                       data={'date_debut': '2026-09-27'}).status_code == 302

def test_apercu_ephemere_affiche_blocage_sans_date_acte(monkeypatch, db_test):
    app = Flask(__name__, template_folder='../templates')
    app.secret_key = 'test-dpe'
    app.register_blueprint(baux.bp)
    app.register_blueprint(biens.bp)
    app.jinja_env.filters['slug'] = str
    app.jinja_env.filters['montant_fr'] = str
    loc = {'id_locataire': 'LOC-TEST', 'id_bien_affecte': 'BIEN-TEST',
           'type_lot': 'Appartement', 'regime_location': 'Vide'}
    monkeypatch.setattr(baux, 'get_locataire_pour_avis', lambda _id: loc)
    monkeypatch.setattr(baux, 'fetchone', lambda _sql, _params: {'id_bien': 'BIEN-TEST', 'dpe_classe': 'D'})
    monkeypatch.setattr(baux, '_dpe_du_bien', lambda _id, _date: doc('2022-01-01'))
    monkeypatch.setattr(baux, '_rendre_fiche', lambda _template, **ctx: ctx)
    with app.test_request_context('/locataire/LOC-TEST/baux/apercu-ephemere',
                                  method='POST', data={'date_debut': '2026-09-27'}):
        contexte = baux.baux_apercu_ephemere('LOC-TEST')
    assert 'date prévue de conclusion valide' in contexte['blocages_dpe'][0]['message']
    assert contexte['impression_bloquee'] is True
    app.jinja_env.get_template('bail_apercu.html')
    app.jinja_env.get_template('bien_checklist_documents.html')
