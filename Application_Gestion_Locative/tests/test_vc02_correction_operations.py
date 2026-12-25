"""Documentation retirée de la version publique."""
import json
import os
import sqlite3
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from tests.test_vc02_operations_contextuelles import operations, rendu, form_data

def preuve(name, response, values):
    dossier = os.environ.get('VC02_CORRECTION_PREUVES')
    if dossier:
        target = Path(dossier)
        target.mkdir(parents=True, exist_ok=True)
        (target / (name + '.html')).write_text(response.text, encoding='utf-8')
        (target / (name + '.json')).write_text(json.dumps(values, ensure_ascii=False, indent=2), encoding='utf-8')

def etat_db(path):
    with sqlite3.connect(path) as db:
        return {table: db.execute('SELECT * FROM ' + table + ' ORDER BY rowid').fetchall()
                for table in ('flux_financiers', 'flux_paiements_details', 'locataires',
                              'historique_revisions', 'depenses', 'regularisations_charges',
                              'regularisation_lignes', 'restitutions_dg')}

@pytest.fixture
def trace_sql(monkeypatch):
    import db.core as core
    get_db = core.get_db
    traces = []
    def connect():
        connection = get_db()
        connection.set_trace_callback(traces.append)
        return connection
    monkeypatch.setattr(core, 'get_db', connect)
    return traces

@pytest.mark.parametrize('interne', [True, False])
@pytest.mark.parametrize('erreur', [sqlite3.OperationalError, ValueError])
def test_paiement_commite_est_a_verifier_sans_repetition(operations, monkeypatch, trace_sql, interne, erreur):
    client, path = operations
    client.application.config['WTF_CSRF_ENABLED'] = True
    url = '/flux/VC-F1/paiement' + ('?carte_interne=1&origine=carte' if interne else '')
    data = form_data(client.get(url).text)
    assert data['csrf_token']
    data.update(montant='100.00', date_paiement='2026-08-20', mode_paiement='Virement',
                reference_paiement='REF-CORRECTION-UNIQUE', notes='Saisie fictive conservée')
    avant = etat_db(path)

    import routes.flux as route_flux
    def panne(*args, **kwargs):
        raise erreur('Panne fictive après commit du paiement (journal)')
    monkeypatch.setattr(route_flux, 'log_action', panne)
    with rendu(client) as captures:
        response = client.post(url, data=data)
    apres = etat_db(path)
    assert response.status_code == (500 if interne else 200)
    if interne:
        dto = response.json['carte_verification']
        assert dto['etat'] == 'a_verifier' and dto['version'] == 1
        assert dto['formulaire'] == 'flux_paiement-/flux/VC-F1/paiement'
        assert dto['action'] == '/flux/VC-F1/paiement'
        assert 'Résultat à vérifier' in dto['message']
        link = dto['verification']['url']
    else:
        soup = BeautifulSoup(response.text, 'html.parser')
        form = soup.select_one('form[data-carte-formulaire="flux_paiement-/flux/VC-F1/paiement"]')
        assert form['data-carte-etat-saisie'] == 'a_verifier'
        assert form.select_one('button[type=submit][disabled]')
        assert 'réessayer' not in response.text.lower()
        assert 'résultat à vérifier' in response.text.lower()
        block = form.select_one('[data-carte-verification]')
        link = block.select_one('a[target=_blank]')['href']
        ctx = captures[-1][1]
        assert ctx['flux']['total_encaisse_reel'] == ctx['total_paye'] == 20000
        assert ctx['reste_ce_jour'] == 35000
        assert len(ctx['paiements']) == 1 and ctx['paiements'][0]['montant_paye'] == 10000
    assert link == '/flux/VC-F1/paiement#historique-paiements'
    assert apres['flux_financiers'][1] == avant['flux_financiers'][1]

    with sqlite3.connect(path) as db:
        assert db.execute("SELECT solde_report FROM locataires WHERE id_locataire='VC-L1'").fetchone()[0] == 35000
    assert avant['locataires'] != apres['locataires']
    assert len(apres['flux_paiements_details']) == 1

    assert sum('INSERT INTO flux_paiements_details' in sql for sql in trace_sql) == 2

    assert sum(sql == 'COMMIT' for sql in trace_sql) == 1

    verification = client.get(link)
    assert verification.status_code == 200 and 'REF-CORRECTION-UNIQUE' in verification.text
    assert etat_db(path) == apres
    preuve(f'paiement_apres_commit_{interne}_{erreur.__name__}', response,
           {'avant': avant, 'apres': apres, 'apres_verification': etat_db(path),
            'etat': 'a_verifier', 'verification': link, 'trace_sql': trace_sql})

@pytest.mark.parametrize('interne', [True, False])
@pytest.mark.parametrize('erreur', [sqlite3.OperationalError, ValueError])
def test_paiement_panne_avant_commit_laisse_la_base_identique_et_rejeu_unique(operations, monkeypatch, interne, erreur):
    """Documentation retirée de la version publique."""
    import db.loyers as loyers
    client, path = operations
    client.application.config['WTF_CSRF_ENABLED'] = True
    url = '/flux/VC-F1/paiement' + ('?carte_interne=1&origine=carte' if interne else '')
    data = form_data(client.get(url).text)
    assert data['csrf_token'] and data['soumission_paiement']
    data.update(montant='100.00', date_paiement='2026-08-20', mode_paiement='Virement',
                reference_paiement='REF-ATOMIQUE-UNIQUE', notes='Saisie fictive conservée')
    avant = etat_db(path)
    with sqlite3.connect(path) as db:
        jetons_avant = db.execute('SELECT * FROM soumissions_paiement').fetchall()
    recaler = loyers.recaler_chaine_locataire
    def panne(*args, **kwargs):
        raise erreur('Panne fictive dans le recalage de la chaîne, avant commit')
    monkeypatch.setattr(loyers, 'recaler_chaine_locataire', panne)
    response = client.post(url, data=data)
    assert response.status_code == (500 if interne else 200)
    assert 'Résultat à vérifier' in response.text or interne

    assert etat_db(path) == avant
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT * FROM soumissions_paiement').fetchall() == jetons_avant

    assert 'REF-ATOMIQUE-UNIQUE' not in client.get('/flux/VC-F1/paiement').text

    monkeypatch.setattr(loyers, 'recaler_chaine_locataire', recaler)
    premier = client.post(url, data=data)
    assert premier.status_code in (200, 302), premier.status_code
    apres = etat_db(path)
    assert len(apres['flux_paiements_details']) == len(avant['flux_paiements_details']) + 1
    second = client.post(url, data=data)
    assert second.status_code in (200, 302), second.status_code
    assert etat_db(path) == apres

def test_refus_paiement_avant_effet_csrf_et_temoins(operations, trace_sql):
    client, path = operations
    client.application.config['WTF_CSRF_ENABLED'] = True
    url = '/flux/VC-F1/paiement?carte_interne=1'
    data = form_data(client.get(url).text)
    data.update(montant='100.00', date_paiement='')
    avant = etat_db(path)
    response = client.post(url, data=data)
    assert response.status_code == 422
    assert response.json['carte_refus'] == {
        'version': 1, 'formulaire': 'flux_paiement-/flux/VC-F1/paiement',
        'action': '/flux/VC-F1/paiement', 'message': 'La date de paiement est obligatoire.'}
    assert etat_db(path) == avant
    assert not any('INSERT INTO flux_paiements_details' in s for s in trace_sql)
    sans_csrf = dict(data)
    sans_csrf.pop('csrf_token')
    assert client.post(url, data=sans_csrf).status_code == 400
    assert etat_db(path) == avant
    preuve('paiement_refus_avant_effet', response, {'avant': avant, 'apres': etat_db(path), 'trace_sql': trace_sql})

@pytest.mark.parametrize('statut', ['Actif', 'Sorti'])
def test_quittances_dossier_statut_pk_mois_et_global(operations, monkeypatch, statut):
    client, path = operations

    import routes.flux as route_flux
    from datetime import date as vraie_date

    class DateFigee(vraie_date):
        @classmethod
        def today(cls):
            return cls(2026, 8, 15)

    monkeypatch.setattr(route_flux, 'date', DateFigee)
    with sqlite3.connect(path) as db:
        db.execute("UPDATE locataires SET statut_locataire=?, identite_complete='Homonyme fictif' WHERE id_locataire='VC-L1'", (statut,))
        db.execute("UPDATE locataires SET identite_complete='Homonyme fictif' WHERE id_locataire='VC-L2'")
        db.execute("UPDATE flux_financiers SET mois_facturation='2026-09' WHERE id_transaction='VC-F2'")
        for n in (1, 2):
            db.execute("INSERT INTO quittances_importees(id_quittance_importee,id_bien,id_locataire,mois_couvert,montant_total) VALUES (?,?,?,'2026-08',55000)", (f'VC-Q{n}', f'VC-B{n}', f'VC-L{n}'))
    avant = etat_db(path)
    with rendu(client) as captures:
        response = client.get('/quittances?carte_interne=1&id_locataire=VC-L1')
    ctx = captures[-1][1]
    assert response.status_code == 200
    assert sorted(q['id_ref'] for q in ctx['quittances']) == ['VC-F1', 'VC-Q1']
    assert ctx['dossier_quittances']['id_locataire'] == 'VC-L1'
    assert ctx['mois_du_mois'] == '2026-08'
    assert [q['id_transaction'] for q in ctx['quittances_du_mois']] == ['VC-F1']
    assert client.get('/quittances?carte_interne=1&id_locataire=INCONNU').status_code == 404
    assert client.get('/quittances?carte_interne=1&id_locataire=').status_code == 404
    assert client.get('/quittances?carte_interne=1&id_locataire=%20%20').status_code == 404
    with rendu(client) as global_captures:
        assert client.get('/quittances?carte_interne=1').status_code == 200
    assert sorted(q['id_ref'] for q in global_captures[-1][1]['quittances']) == ['VC-F1', 'VC-F2', 'VC-Q1', 'VC-Q2']
    assert etat_db(path) == avant
    preuve('quittances_' + statut, response, {'ids': [q['id_ref'] for q in ctx['quittances']], 'mois': ctx['mois_du_mois'], 'dossier': ctx['dossier_quittances']})

@pytest.mark.parametrize('refus', ['dpe', 'chronologie'])
def test_revision_refus422_puis_correction_sans_delta_voisin(operations, refus, trace_sql):
    client, path = operations
    client.application.config['WTF_CSRF_ENABLED'] = True
    with sqlite3.connect(path) as db:
        if refus == 'dpe':
            db.execute("UPDATE biens SET dpe_classe='F' WHERE id_bien='VC-B1'")
        else:
            db.execute("INSERT INTO historique_revisions(id_locataire,date_revision,ancien_loyer,nouveau_loyer) VALUES ('VC-L1','2026-08-31',49000,50000)")
    url = '/revision/manuelle?carte_interne=1&origine=carte&locataire=VC-L1'
    get = client.get(url)
    data = form_data(get.text, '#formManuel')
    options = BeautifulSoup(get.text, 'html.parser').select('#formManuel select[name=irl_ref_cle] option[value]')
    choice = next(o['value'] for o in options if o['value'])
    data.update(id_locataire='VC-L1', irl_ref_cle=choice, irl_nouveau_cle=choice,
                nouveau_loyer='550.00' if refus == 'dpe' else '500.00',
                date_revision='2026-09-01' if refus == 'dpe' else '2026-08-20')
    avant = etat_db(path)
    response = client.post(url, data=data)
    assert response.status_code == 422
    payload = response.json['carte_refus']
    assert payload['formulaire'] == 'revision_manuelle-/revision/manuelle'
    assert payload['action'] == '/revision/manuelle'
    assert ('DPE' if refus == 'dpe' else 'antérieure') in payload['message']
    assert etat_db(path) == avant
    preuve('revision_refus_' + refus, response, {'avant': avant, 'apres': etat_db(path), 'trace_sql': list(trace_sql)})
    data.update(nouveau_loyer='500.00', date_revision='2026-09-01')
    assert client.post(url, data=data).status_code == 302
    apres = etat_db(path)
    assert apres['locataires'][1] == avant['locataires'][1]
    assert len(apres['historique_revisions']) == len(avant['historique_revisions']) + 1
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT loyer_hc_indexe FROM locataires WHERE id_locataire='VC-L1'").fetchone()[0] == 50000

def test_regularisation_fiche_vide_resynchronisee_et_confirmation_requise(operations):
    client, path = operations
    client.application.config['WTF_CSRF_ENABLED'] = True
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO regularisations_charges(id_reg,annee,id_locataire,charges_appelees,charges_reelles,ecart,statut,notes,charges_appelees_modifiee_manuellement) VALUES ('REG-2026-VC-L1',2026,'VC-L1',10000,5000,-5000,'A régulariser','Note source',1)")
    url = '/regularisation/ajouter?carte_interne=1&locataire=VC-L1&annee=2026'
    data = form_data(client.get(url).text)
    data.update(annee='2025', charges_reelles='50', charges_appelees='100', notes='Note source')
    avant = etat_db(path)
    response = client.post(url, data=data)
    soup = BeautifulSoup(response.text, 'html.parser')
    marker = soup.select_one('[name=fiche_vide_signalee]')
    assert marker['value'] == '1' and marker.has_attr('data-carte-resynchroniser')
    assert soup.select_one('form[data-carte-etat-saisie=confirmation]')
    assert etat_db(path) == avant

    merged = form_data(response.text)
    assert merged['fiche_vide_signalee'] == '1'
    second = client.post(url, data=merged)
    assert second.status_code == 200
    assert BeautifulSoup(second.text, 'html.parser').select_one('[name=confirmer_fiche_vide]')
    assert etat_db(path) == avant
    preuve('regularisation_fiche_vide', response, {'marqueur': dict(marker.attrs), 'avant': avant, 'apres': etat_db(path)})

def test_flux_modifier_panne_du_recalage_annule_l_ecriture_et_dit_a_verifier(operations, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.flux as route
    client, path = operations
    client.application.config['WTF_CSRF_ENABLED'] = True
    url = '/flux/VC-F1/modifier?carte_interne=1&origine=carte'
    data = form_data(client.get(url).text)
    data['total_encaisse_reel'] = '200.00'
    avant = etat_db(path)
    def panne(*args, **kwargs):
        raise sqlite3.OperationalError('Panne fictive du recalage, dans la transaction de l\'UPDATE flux')
    monkeypatch.setattr(route, 'recaler_chaine_locataire', panne)
    response = client.post(url, data=data)
    assert response.status_code == 500
    assert response.json['carte_verification']['etat'] == 'a_verifier'
    assert response.json['carte_verification']['action'] == url.split('?')[0]
    with sqlite3.connect(path) as db:
        assert dict(db.execute("SELECT id_transaction,total_encaisse_reel FROM flux_financiers")) == {'VC-F1': 10000, 'VC-F2': 10000}
    assert etat_db(path) == avant
    assert 'réessayer' not in response.text.lower()

def test_depense_ligne_bancaire_absente_refuse_sans_effet(operations):

    client, path = operations
    client.application.config['WTF_CSRF_ENABLED'] = True
    url = '/depenses/ajouter?carte_interne=1&origine=carte&id_societe=VC-S1'
    data = form_data(client.get(url).text)
    data.update(id_societe='VC-S1', id_bien='', montant='12.34', date_depense='2026-08-20',
                categorie='Honoraires', libelle='VC correction bancaire', recuperable='0', id_ligne_bancaire='VC-FAUSSE-LIGNE')
    response = client.post(url, data=data, headers={'X-Navigation-Unifiee': '1'})
    assert response.status_code == 422
    assert response.json['etat'] == 'refus'
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT montant FROM depenses WHERE libelle='VC correction bancaire'").fetchall() == []
        assert db.execute("SELECT montant FROM depenses WHERE id_depense='VC-D2'").fetchone()[0] == 24690

def test_dg_commite_avant_panne_checklist_est_a_verifier(operations, monkeypatch):
    import routes.locatif.dg as route
    client, path = operations
    client.application.config['WTF_CSRF_ENABLED'] = True
    url = '/dg/VC-L1?carte_interne=1'
    data = form_data(client.get(url).text)
    data.update(montant_dg='500.00', deductions='0', date_remise_cles='2026-08-01',
                date_restitution='2026-08-20', statut='Restitué')
    def panne(*args):
        raise sqlite3.OperationalError('Panne fictive après INSERT restitution')
    monkeypatch.setattr(route, 'synchroniser_checklist_dg_restitue', panne)
    response = client.post(url, data=data)
    assert response.status_code == 500
    assert response.json['carte_verification']['etat'] == 'a_verifier'
    assert response.json['carte_verification']['action'] == url.split('?')[0]
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT id_locataire,montant_restitue FROM restitutions_dg").fetchall() == [('VC-L1', 50000)]

def test_regularisation_totaux_commites_avant_panne_lignes(operations, monkeypatch):
    import routes.locatif.regularisations as route
    client, path = operations
    client.application.config['WTF_CSRF_ENABLED'] = True
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO regularisations_charges(id_reg,annee,id_locataire,charges_appelees,charges_reelles,ecart,statut,charges_appelees_modifiee_manuellement) VALUES ('REG-2026-VC-L1',2026,'VC-L1',10000,15000,5000,'A régulariser',1)")
    url = '/regularisation/ajouter?carte_interne=1&origine=carte&locataire=VC-L1&annee=2026'
    data = form_data(client.get(url).text)
    data.update(charges_appelees='100.00', charges_reelles='175.00', confirmer_ecrasement='1')
    avant = etat_db(path)
    def panne(*args):
        raise sqlite3.OperationalError('Panne fictive après UPDATE total avant remplacement lignes')
    monkeypatch.setattr(route, 'save_regularisation_lignes', panne)
    response = client.post(url, data=data)
    assert response.status_code == 500
    dto = response.json['carte_verification']
    assert dto['formulaire'] == 'regularisation_form-/regularisation/ajouter'
    assert dto['action'] == '/regularisation/ajouter'
    assert dto['verification']['url'] == '/regularisation/REG-2026-VC-L1/rapprochement'
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT charges_reelles FROM regularisations_charges WHERE id_reg='REG-2026-VC-L1'").fetchone()[0] == 17500
    apres = etat_db(path)
    assert apres['regularisation_lignes'] == avant['regularisation_lignes']
    assert apres['flux_financiers'] == avant['flux_financiers']
    preuve('regularisation_apres_commit', response, {'avant': avant, 'apres': apres})

def test_indice_ecrit_avant_exception_ne_devient_pas_refus(operations, monkeypatch):
    import routes.juridique as route
    client, path = operations
    client.application.config['WTF_CSRF_ENABLED'] = True
    url = '/indices-irl?carte_interne=1'
    data = form_data(client.get(url).text, 'form[data-carte-formulaire="indices_irl-1"]')
    data.update(trimestre='T1', annee='2026', valeur='150.25', variation='0', remplacer='1')
    original = route.save_indice_irl
    def panne(*args):
        original(*args)
        raise sqlite3.OperationalError('Panne fictive après commit indice')
    monkeypatch.setattr(route, 'save_indice_irl', panne)
    response = client.post(url, data=data)
    assert response.status_code == 500
    dto = response.json['carte_verification']
    assert dto['formulaire'] == 'indices_irl-1' and dto['action'] == '/indices-irl'
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT valeur FROM indices_irl WHERE cle='IRL-T1-2026'").fetchone()[0] == 150.25
