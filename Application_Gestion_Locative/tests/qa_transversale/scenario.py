"""Documentation retirée de la version publique."""
import argparse
import hashlib
import html
import io
import json
import logging
import os
import re
import sqlite3
import sys
import traceback
import uuid
import zipfile
from pathlib import Path
from datetime import datetime

sys.dont_write_bytecode = True
import isolation_transverse as isolation
from run_final import check_freeze

p = argparse.ArgumentParser()
p.add_argument('--source', type=Path, required=True)
p.add_argument('--root', type=Path, required=True)
p.add_argument('--freeze', type=Path, required=True)
p.add_argument('--phase', choices=('initial', 'reopen', 'restore', 'restored'), required=True)
args = p.parse_args()
contract = check_freeze(args.freeze.resolve())
root = args.root.resolve()
assert root.parent == (isolation.WORKSPACE / 'Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12/qa_transversale').resolve()
if args.phase == 'initial':
    isolation.prepare(root, args.source)
else:
    assert root.is_dir()
manifest = json.loads((root / 'source_manifest.json').read_text(encoding='utf8'))
authority = {Path(x['path']).as_posix(): x['sha256'] for x in contract['files']}
for entry in manifest:
    rel = Path(entry['path']).as_posix()
    assert authority.get(rel) == entry['source_sha256'], 'Copied resource not in exact final manifest: ' + rel
    assert isolation.digest(root / 'app' / entry['path']) == entry['copy_sha256']

events = isolation.install_guards(root)
isolation.ALLOW_FICTITIOUS_CONFIG = True
try:
    open(root.parent / '.secret_key')
    raise AssertionError('outside fictitious configuration must remain blocked')
except PermissionError:
    pass
active = root / ('restored_app' if args.phase == 'restored' else 'app')
if args.phase == 'restored':
    assert active.is_dir()
    sys.path.remove(str(root / 'app'))
    sys.path.insert(0, str(active))
    os.chdir(active)
    os.environ.pop('FLASK_SECRET_KEY', None)
    for entry in manifest:
        assert isolation.digest(active / entry['path']) == entry['copy_sha256']
os.environ['GESTION_LOCATIVE_HORS_IA'] = '1'
results = []
state_path = root / 'lifecycle.json'
state = json.loads(state_path.read_text(encoding='utf8')) if state_path.exists() else {'documents': [], 'phase': 'prepared'}

def save():
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf8')
    (root / (args.phase + '_results.json')).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf8')

def check(name, actual, expected):
    results.append({'id': name, 'status': 'PASS' if actual == expected else 'FAIL', 'expected': expected, 'actual': actual})
    save()
    if actual != expected:
        raise AssertionError(name)

def stage(name, fn):
    try:
        fn()
    except Exception:
        results.append({'id': name, 'status': 'FAIL', 'error': traceback.format_exc()})
        save()
        raise

try:
    import app
    import database as db
    app.init_db()
    if args.phase == 'restored':
        check('restored key loaded from file', app.app.secret_key, 'AUDIT-FICTIF-ISOLATION-2026')
    check('DB_PATH confined active restored/source instance', str(Path(db.DB_PATH).resolve().parent.parent), str(active))
    check('TESTING false', app.app.testing, False)
    check('CSRF active', app.app.config.get('WTF_CSRF_ENABLED', True), True)
    client = app.app.test_client()
    db.set_parametre('backup_destination', str(active / 'données/backups'))

    def rows(sql, values=()):
        with sqlite3.connect(db.DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(row) for row in conn.execute(sql, values)]

    def hidden(url):
        response = client.get(url)
        assert response.status_code == 200, (url, response.status_code)
        return dict(re.findall(r'name="(csrf_token|jeton_restitution|soumission_paiement)"[^>]*value="([^"]+)"', response.get_data(as_text=True)))

    def post(url, values, files=None):
        data = {**values, 'csrf_token': hidden('/societes/ajouter')['csrf_token']}
        if files:
            data.update({key: (io.BytesIO(blob), name) for key, (blob, name) in files.items()})
        response = client.post(url, data=data, content_type='multipart/form-data' if files else None)
        if response.status_code not in (200, 302, 303, 400):
            (root / ('unexpected_' + uuid.uuid4().hex + '.html')).write_text(response.get_data(as_text=True), encoding='utf8')
        return response

    def messages_after(response):
        """Documentation retirée de la version publique."""
        check('redirect after post', response.status_code in (302, 303), True)
        page = client.get(response.headers['Location']).get_data(as_text=True)
        alerts = re.findall(r'<div class="alert alert-[a-z]+ alert-dismissible[^>]*>(.*?)<button', page, re.S)
        return [' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', alert)).split()) for alert in alerts]

    class LogCapture(logging.Handler):
        def __init__(self):
            super().__init__(logging.WARNING)
            self.lines = []

        def emit(self, record):
            self.lines.append(record.getMessage())

    def pdf_bytes(label):
        from reportlab.pdfgen import canvas
        buffer = io.BytesIO()
        page = canvas.Canvas(buffer)
        page.drawString(50, 740, 'DOCUMENT FICTIF - RECETTE TRANSVERSALE')
        page.drawString(50, 710, label)
        page.drawString(50, 680, 'Signature fictive QA, sans valeur contractuelle')
        page.save()
        return buffer.getvalue()

    def capture_pdf(url, label):
        response = client.get(url)
        check(label + ' HTTP', response.status_code, 200)
        check(label + ' PDF', response.data.startswith(b'%PDF'), True)
        (root / (label + '.pdf')).write_bytes(response.data)
        from pypdf import PdfReader
        text = '\n'.join(page.extract_text() or '' for page in PdfReader(io.BytesIO(response.data)).pages)
        (root / (label + '.txt')).write_text(text, encoding='utf8')
        return text

    def documents_intact():
        for document in state['documents']:
            found = rows('SELECT chemin_fichier FROM ' + document['table'] + ' WHERE ' + document['key'] + '=?', (document['id'],))
            check('document unique ' + str(document['id']), len(found), 1)
            path = Path(found[0]['chemin_fichier'])
            if not path.is_absolute():
                path = active / path

            if not path.is_file() and not Path(found[0]['chemin_fichier']).is_absolute():
                upload_root = active / 'uploads'
                if document['table'] == 'documents_flux':
                    upload_root = upload_root / 'flux'
                path = upload_root / found[0]['chemin_fichier']
            check('document confined ' + str(document['id']), path.resolve().is_relative_to(active), True)
            check('document SHA ' + str(document['id']), isolation.digest(path), document['sha256'])
            if document.get('url'):
                response = client.get(document['url'])
                check('download SHA ' + str(document['id']), hashlib.sha256(response.data).hexdigest(), document['sha256'])
                response.close()

    def entry():
        check('CSRF absence refuses', client.post('/societes/ajouter', data={'id_societe': 'NO-CSRF'}).status_code, 400)
        for suffix, rent, dpe in [('A', '780', 'C'), ('B', '800', 'F')]:
            post('/societes/ajouter', dict(id_societe='QTS' + suffix, nom_societe='SCI QA Transverse Fictive ' + suffix, forme_juridique='SCI', regime_fiscal='IR', mode_suivi_defaut='suivi_complet', date_cloture_exercice='31/12'))
            post('/biens/ajouter', dict(id_bien='QTB' + suffix, id_societe='QTS' + suffix, adresse_complete='1 rue Fictive 00000 Ville Test', adresse_numero='1', adresse_voie='rue Fictive', code_postal='00000', ville='Ville Test', regime_location='Vide', dpe_classe=dpe, type_bien='Appartement', type_lot='Appartement', statut_bien='Loué', surface_habitable='50', loyer_hc=rent, charges='100'))
            post('/locataires/ajouter', dict(id_locataire='QTL' + suffix, identite_complete='Locataire Transverse Fictif ' + suffix, id_bien_affecte='QTB' + suffix, date_entree_bail='2025-07-15', date_expiration_bail='2028-12-31', trimestre_irl_ref='T2-2025', loyer_hc_bail=rent, charges_bail='100', nb_mois_dg='1', depot_garantie='800', statut_locataire='Actif', periodicite_paiement='Mensuelle', jour_paiement='5', type_charges='Provision'))

            db.execute('UPDATE locataires SET depot_garantie=80000 WHERE id_locataire=?', ('QTL' + suffix,))
            bail = pdf_bytes('BAIL SIGNE FICTIF ' + suffix)
            post('/locataire/QTL' + suffix + '/baux/importer', dict(date_debut='2025-07-15', date_fin='2028-12-31', date_signature='2025-07-15', notes='Bail SIGNE FICTIF QA'), {'fichier_bail': (bail, 'bail_signe_fictif.pdf')})
            imported = rows("SELECT * FROM baux WHERE id_locataire=? AND chemin_fichier != ''", ('QTL' + suffix,))
            check('signed imported bail ' + suffix, len(imported), 1)
            state['documents'].append(dict(table='baux', key='id_bail', id=imported[0]['id_bail'], sha256=hashlib.sha256(bail).hexdigest()))
            insurance = pdf_bytes('ASSURANCE MRH FICTIVE ' + suffix)
            post('/documents/ajouter', dict(type_entite='locataire', id_entite='QTL' + suffix, type_document='Attestation assurance MRH', date_emission='2026-01-01', date_expiration='2026-12-31', statut='Valide'), {'fichier': (insurance, 'assurance_fictive.pdf')})
            ins = rows("SELECT * FROM documents WHERE id_entite=? AND type_document='Attestation assurance MRH'", ('QTL' + suffix,))
            check('insurance stored ' + suffix, len(ins), 1)
            ident = ins[0]['id_document']
            state['documents'].append(dict(table='documents', key='id_document', id=ident, sha256=hashlib.sha256(insurance).hexdigest(), url='/documents/' + ident + '/telecharger'))
            check('insurance tenant marker ' + suffix, rows('SELECT assurance_attestation_ok FROM locataires WHERE id_locataire=?', ('QTL' + suffix,))[0]['assurance_attestation_ok'], 1)
        post('/societes/ajouter', dict(id_societe='QTSISO', nom_societe='SCI Fictive Isolée Transverse', forme_juridique='SCI', regime_fiscal='IR', mode_suivi_defaut='suivi_complet', date_cloture_exercice='31/12'))
        documents_intact()

    def payments():
        for ident, loc, month, rent in [('QTF-A6', 'QTLA', '2026-06', '780'), ('QTF-B7', 'QTLB', '2026-07', '800'), ('QTF-B8', 'QTLB', '2026-08', '800')]:
            post('/flux/ajouter', dict(id_transaction=ident, id_locataire=loc, mois_facturation=month, loyer_hc_appele=rent, charges_appelees='100', total_encaisse_reel='0'))
        payload = dict(montant='440', date_paiement='2026-06-05', mode_paiement='Virement', reference_paiement='QA TRANSVERSE INTENTION 1', soumission_paiement=uuid.uuid4().hex)
        post('/flux/QTF-A6/paiement', payload).close()
        post('/flux/QTF-A6/paiement', payload)
        check('replay one receipt', rows("SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction='QTF-A6'"), [{'total_encaisse_reel': 44000}])
        post('/flux/QTF-A6/paiement', {**payload, 'soumission_paiement': uuid.uuid4().hex, 'reference_paiement': 'QA TRANSVERSE INTENTION 2'})
        post('/flux/QTF-A6/paiement', {**payload, 'montant': '-1', 'soumission_paiement': uuid.uuid4().hex})
        check('two legitimate payments', rows("SELECT montant_paye FROM flux_paiements_details WHERE id_transaction='QTF-A6' ORDER BY id"), [{'montant_paye': 44000}, {'montant_paye': 44000}])
        state['payment'] = payload

        check('B witness debt', rows("SELECT sum(loyer_hc_appele + charges_appelees - total_encaisse_reel) n FROM flux_financiers WHERE id_locataire='QTLB'")[0]['n'], 180000)
        check('B witness balance carried', rows("SELECT solde_comptable FROM flux_financiers WHERE id_locataire='QTLB' ORDER BY mois_facturation"), [{'solde_comptable': 90000}, {'solde_comptable': 180000}])

    def expense():

        from werkzeug.datastructures import MultiDict
        payloads = [pdf_bytes('HOMONYME ORIGINAL PREMIER'), pdf_bytes('HOMONYME ORIGINAL SECOND')]
        form = MultiDict(dict(csrf_token=hidden('/societes/ajouter')['csrf_token'], id_transaction='QTF-A8', id_locataire='QTLA', mois_facturation='2026-08', loyer_hc_appele='800', charges_appelees='100', total_encaisse_reel='0'))
        for blob in payloads:
            form.add('justificatifs', (io.BytesIO(blob), 'homonyme_fictif.pdf'))
        client.post('/flux/ajouter', data=form, content_type='multipart/form-data')
        docs = rows("SELECT * FROM documents_flux WHERE id_transaction='QTF-A8' ORDER BY id_document")
        check('two homonyms stored', len(docs), 2)
        downloaded = []
        for doc in docs:
            response = client.get('/flux/document/' + str(doc['id_document']))
            digest = hashlib.sha256(response.data).hexdigest()
            response.close()
            downloaded.append(digest)
            state['documents'].append(dict(table='documents_flux', key='id_document', id=doc['id_document'], sha256=digest, url='/flux/document/' + str(doc['id_document'])))
        check('two original SHA recovered', sorted(downloaded), sorted(hashlib.sha256(x).hexdigest() for x in payloads))
        db.execute("INSERT INTO releve_bancaire(id_ligne,id_societe,date_operation,montant,sens,libelle) VALUES ('QTBANK','QTSA','2026-08-10',-6327,'debit','FACTURE FICTIVE TRANSVERSE')")
        post('/depenses/ajouter', dict(id_societe='QTSA', id_bien='QTBA', montant='63.27', date_depense='2026-08-10', libelle='FACTURE FICTIVE TRANSVERSE', categorie='Travaux / Entretien', recuperable='0', id_ligne_bancaire='QTBANK', document_joint=''))
        dep = rows("SELECT * FROM depenses WHERE libelle='FACTURE FICTIVE TRANSVERSE'")[0]
        state['expense_id'] = dep['id_depense']
        check('expense exact integer', rows('SELECT montant,typeof(montant) storage FROM depenses WHERE id_depense=?', (dep['id_depense'],)), [{'montant': 6327, 'storage': 'integer'}])
        check('expense bank linked', rows("SELECT id_transaction FROM releve_bancaire WHERE id_ligne='QTBANK'")[0]['id_transaction'], dep['id_depense'])

        invoice = pdf_bytes('FACTURE FICTIVE TRANSVERSE 63.27 - reference ' + dep['id_depense'])
        post('/documents/ajouter', dict(type_entite='bien', id_entite='QTBA', type_document='Facture', statut='Valide', notes='Pièce principale FICTIVE RAF16'), {'fichier': (invoice, 'facture_fictive.pdf')})
        doc = rows("SELECT * FROM documents WHERE id_entite='QTBA' AND type_document='Facture'")[0]
        state['documents'].append(dict(table='documents', key='id_document', id=doc['id_document'], sha256=hashlib.sha256(invoice).hexdigest(), url='/documents/' + doc['id_document'] + '/telecharger'))
        state['expense_document_id'] = doc['id_document']
        state['expense_document_sha256'] = hashlib.sha256(invoice).hexdigest()
        bank_before_link = rows("SELECT * FROM releve_bancaire WHERE id_ligne='QTBANK'")
        post('/depenses/' + dep['id_depense'] + '/modifier', dict(id_document_principal=doc['id_document']))
        after_link = rows('SELECT * FROM depenses WHERE id_depense=?', (dep['id_depense'],))[0]
        check('RAF16 association changes only document field', {k:v for k,v in after_link.items() if k!='id_document_principal'}, {k:v for k,v in dep.items() if k!='id_document_principal'})
        check('RAF16 association bank unchanged', rows("SELECT * FROM releve_bancaire WHERE id_ligne='QTBANK'"), bank_before_link)
        native_expense_document()
        before = rows('SELECT * FROM depenses WHERE id_depense=?', (dep['id_depense'],))
        bank = rows("SELECT * FROM releve_bancaire WHERE id_ligne='QTBANK'")
        db.execute("CREATE TRIGGER qa_transverse_archive BEFORE UPDATE OF archive ON depenses BEGIN SELECT RAISE(ABORT,'QA_TRANSVERSE_ARCHIVE_PANNE'); END")
        post('/depenses/' + dep['id_depense'] + '/supprimer', {})
        check('archive crash expense preserved', rows('SELECT * FROM depenses WHERE id_depense=?', (dep['id_depense'],)), before)
        check('archive crash bank preserved', rows("SELECT * FROM releve_bancaire WHERE id_ligne='QTBANK'"), bank)
        db.execute('DROP TRIGGER qa_transverse_archive')
        post('/depenses/' + dep['id_depense'] + '/supprimer', {})
        check('archive retry succeeds', rows('SELECT archive FROM depenses WHERE id_depense=?', (dep['id_depense'],))[0]['archive'], 1)
        check('bank unlink', bool(rows("SELECT id_transaction FROM releve_bancaire WHERE id_ligne='QTBANK'")[0]['id_transaction']), False)
        documents_intact()

    def irl_references(loc):
        response = post('/revision/' + loc + '/references', dict(clause='1', territoire='continental', trimestre='T2', premiere_echeance='2026-07-15', premiere_annee_indice='2026', date_contrat_regime='2025-07-15', date_demande='2026-07-15', source_contrat='Bail FICTIF QA, clause de révision', source_notification='Lettre FICTIVE QA du 15/07/2026'))
        check('IRL references saved ' + loc, response.status_code, 302)
        check('IRL references stored ' + loc, rows('SELECT clause,territoire,trimestre,date_demande FROM contrats_revision_irl WHERE id_locataire=?', (loc,)), [{'clause': 1, 'territoire': 'continental', 'trimestre': 'T2', 'date_demande': '2026-07-15'}])

    def irl_fingerprint(loc):
        """Documentation retirée de la version publique."""
        page = client.get('/revision').get_data(as_text=True)
        form = re.search(r'action="[^"]*/revision/' + loc + r'/appliquer"(.*?)</form>', page, re.S)
        found = re.search(r'name="irl_empreinte" value="([0-9a-f]{64})"', form.group(1)) if form else None
        check('revision preview offered ' + loc, bool(found), True)
        return found.group(1)

    def revision_regularisation():

        for year, value in ((2025, '156'), (2026, '160')):
            db.execute("UPDATE series_irl_verifiees SET valeur=?, source='Valeur FICTIVE QA TRANSVERSE' WHERE territoire='continental' AND trimestre='T2' AND annee=?", (value, year))
        check('fictitious index values set', rows("SELECT annee,valeur FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T2' AND annee IN (2025,2026) ORDER BY annee"), [{'annee': 2025, 'valeur': '156'}, {'annee': 2026, 'valeur': '160'}])
        irl_references('QTLA')
        irl_references('QTLB')
        data = dict(nouveau_loyer='80000', ancien_loyer='78000', variation_pct='2.56410256', irl_ref='156', irl_nouveau='160', trimestre_ref='2025-T2', trimestre_new='2026-T2', indice='IRL')
        db.execute("CREATE TRIGGER qa_transverse_revision BEFORE UPDATE ON locataires WHEN OLD.id_locataire='QTLA' BEGIN SELECT RAISE(ABORT,'QA_TRANSVERSE_REVISION_PANNE'); END")
        capture = LogCapture()
        logging.getLogger().addHandler(capture)
        try:
            refused = post('/revision/QTLA/appliquer', {**data, 'irl_empreinte': irl_fingerprint('QTLA')})
        finally:
            logging.getLogger().removeHandler(capture)
        check('revision failure reached the write', len([line for line in capture.lines if 'QTLA' in line and 'QA_TRANSVERSE_REVISION_PANNE' in line]), 1)
        check('revision failure told', 'Échec technique : révision non enregistrée. Rechargez avant de réessayer.' in messages_after(refused), True)
        check('revision failure no history', rows("SELECT count(*) n FROM historique_revisions WHERE id_locataire='QTLA'")[0]['n'], 0)
        db.execute('DROP TRIGGER qa_transverse_revision')
        data['irl_empreinte'] = irl_fingerprint('QTLA')
        post('/revision/QTLA/appliquer', data)
        post('/revision/QTLA/appliquer', data)
        check('revision independent 78000*160/156', rows("SELECT ancien_loyer,nouveau_loyer FROM historique_revisions WHERE id_locataire='QTLA'"), [{'ancien_loyer': 78000, 'nouveau_loyer': 80000}])
        refused = post('/revision/QTLB/appliquer', {**data, 'ancien_loyer': '99999', 'nouveau_loyer': '82000', 'variation_pct': '0'})
        check('DPE F reason told', len([m for m in messages_after(refused) if m.startswith('Indexation automatique refusée : DPE F dans le champ du gel (article 17-1 III')]), 1)
        check('DPE F false client input refused', rows("SELECT count(*) n FROM historique_revisions WHERE id_locataire='QTLB'")[0]['n'], 0)
        post('/flux/QTF-A8/paiement', dict(montant='600', date_paiement='2026-08-05', mode_paiement='Virement', soumission_paiement=uuid.uuid4().hex))
        reg = dict(id_locataire='QTLA', annee='2026', charges_appelees='200', charges_reelles='200', date_envoi_decompte='2027-01-31', date_reg='2027-02-28', statut='Régularisé', notes='REGULARISATION FICTIVE TRANSVERSE ZERO SOLDE')
        post('/regularisation/ajouter', reg)
        found = rows("SELECT * FROM regularisations_charges WHERE id_locataire='QTLA' AND annee=2026")
        check('regularisation created', len(found), 1)
        check('regularisation zero balance', found[0]['ecart'], 0)
        check('regularisation calendar month', found[0]['delai_legal_respecte'], 1)
        state['regularisation_id'] = found[0]['id_reg']
        capture_pdf('/regularisation/' + found[0]['id_reg'] + '/decompte/pdf', 'regularisation_initial')
        post('/regularisation/ajouter', reg)
        check('regularisation repeat no duplicate', rows("SELECT count(*) n FROM regularisations_charges WHERE id_locataire='QTLA' AND annee=2026")[0]['n'], 1)
        documents_intact()

    def sortie():
        state['exit_requests'] = {}

        db.execute('INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, archive) VALUES (?, ?, ?, 1)',
                   ('QTF-A7-ANNULE', '2026-07', 'QTLA'))
        original = rows('SELECT * FROM flux_financiers ORDER BY id_transaction')
        for suffix, damages, expected, text_amount in [('A', '75', 42500, '425,00'), ('B', '0', -100000, '1 000,00')]:
            loc = 'QTL' + suffix
            data = {**hidden('/locataires/' + loc + '/sortie'), 'date_sortie': '2026-08-31', 'remise_cles': '2026-08-31', 'dg_montant': '800', 'dg_loyers': '300' if suffix == 'A' else '800', 'dg_degradations': damages, 'dg_nettoyage': '0', 'dg_autres': '0', 'statut_dg': 'En cours', 'exception_edl_sortie': '1', 'exception_edl_note': 'Exception FICTIVE QA; retenues finales acceptées pour essai uniquement', 'notes_edl': 'État FICTIF retenues finales validées', 'liberer_bien': '1'}
            post('/locataires/' + loc + '/sortie', data)
            post('/locataires/' + loc + '/sortie', data)
            state['exit_requests'][loc] = data
            check('one restitution ' + suffix, rows('SELECT count(*) n FROM restitutions_dg WHERE id_locataire=?', (loc,))[0]['n'], 1)
            check('independent exit arithmetic ' + suffix, db.calculer_solde_tout_compte(loc, '2026-08-31')['synthese']['solde_final'], expected)
            check('term preserved ' + suffix, rows('SELECT date_expiration_bail FROM locataires WHERE id_locataire=?', (loc,))[0]['date_expiration_bail'], '2028-12-31')
            check('effective occupation date ' + suffix, rows('SELECT date_fin FROM historique_occupation WHERE id_locataire=?', (loc,)), [{'date_fin': '2026-08-31'}])
            text = capture_pdf('/locataires/' + loc + '/sortie/bilan/pdf', 'sortie_' + suffix + '_initial')
            check('PDF amount ' + suffix, text_amount in text, True)
            check('PDF effective date ' + suffix, '2026-08-31' in text and '2028-12-31' not in text, True)
            if suffix == 'B':
                check('final summary printed once', text.count('Synthèse - Solde de tout compte'), 1)
                check('residual debt not sold', 'Compte sold' in text.split('Synthèse - Solde de tout compte')[-1], False)
        check('claims not recreated or removed', rows('SELECT * FROM flux_financiers ORDER BY id_transaction'), original)
        state['claim_rows'] = original

    def export_checks():
        from openpyxl import load_workbook
        for query, expected, label in [('', {'QTSA', 'QTSB', 'QTSISO'}, 'global'), ('?id_societe=QTSA', {'QTSA'}, 'A'), ('?id_societe=QTSISO', {'QTSISO'}, 'isolated')]:
            response = client.get('/export/excel' + query)
            check('export HTTP ' + label, response.status_code, 200)
            content = response.data
            (root / ('export_' + args.phase + '_' + label + '.xlsx')).write_bytes(content)
            wb = load_workbook(io.BytesIO(content), data_only=True)
            values = {str(x) for row in wb['Societes'].values for x in row if x is not None}
            check('export entities ' + label, sorted(values & {'QTSA', 'QTSB', 'QTSISO'}), sorted(expected))
            check('export relations present ' + label, 'Relations' in wb.sheetnames, True)
            if label == 'A':
                all_values = {str(x) for sheet in wb for row in sheet.values for x in row if x is not None}
                check('export no B witness leak', bool(all_values & {'QTSB', 'QTBB', 'QTLB'}), False)

    def native_expense_document():
        dep = rows('SELECT id_document_principal FROM depenses WHERE id_depense=?', (state['expense_id'],))
        check('RAF16 persistent exact relation ' + args.phase, dep, [{'id_document_principal':state['expense_document_id']}])
        response = client.get('/depenses/' + state['expense_id'] + '/piece')
        check('RAF16 expense link HTTP ' + args.phase, response.status_code, 200)
        check('RAF16 expense download original SHA ' + args.phase, hashlib.sha256(response.data).hexdigest(), state['expense_document_sha256'])
        response.close()
        from services.depense_document import etat_piece
        document = rows('SELECT * FROM documents WHERE id_document=?', (state['expense_document_id'],))[0]
        actual_path, alert = etat_piece(document)
        check('RAF16 piece resolvable ' + args.phase, bool(actual_path) and not alert, True)
        check('RAF16 piece under active root ' + args.phase, Path(actual_path).resolve().is_relative_to(active.resolve()), True)
        check('RAF16 file original SHA ' + args.phase, isolation.digest(Path(actual_path)), state['expense_document_sha256'])
        if args.phase == 'restored':
            check('RAF16 restored piece outside previous source', Path(actual_path).resolve().is_relative_to((root/'app').resolve()), False)

    def persistent():
        post('/flux/QTF-A6/paiement', state['payment'])
        check('restart payment intention retained', rows("SELECT total_encaisse_reel,solde_comptable FROM flux_financiers WHERE id_transaction='QTF-A6'"), [{'total_encaisse_reel': 88000, 'solde_comptable': 0}])
        for loc, payload in state['exit_requests'].items():
            post('/locataires/' + loc + '/sortie', payload)
            check('restart restitution intention retained ' + loc, rows('SELECT count(*) n FROM restitutions_dg WHERE id_locataire=?', (loc,))[0]['n'], 1)
        check('A425 retained after reopen', db.calculer_solde_tout_compte('QTLA', '2026-08-31')['synthese']['solde_final'], 42500)
        check('B1000 due retained after reopen', db.calculer_solde_tout_compte('QTLB', '2026-08-31')['synthese']['solde_final'], -100000)
        check('all claims retained', rows('SELECT * FROM flux_financiers ORDER BY id_transaction'), state['claim_rows'])
        documents_intact()
        native_expense_document()
        export_checks()

    def recovery():
        from db import recovery_bundle as recovery
        from db import backup
        class Fixed(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 9, 12, 14, 15, 16)
        previous = backup.datetime
        backup.datetime = Fixed
        paths = []
        try:
            for number in range(3):
                db.set_parametre('qa_transverse_state', str(number))
                paths.append(backup.backup_db(destination=str(root / 'same_second')))
        finally:
            backup.datetime = previous
        recovered = []
        for path in paths:
            with sqlite3.connect(path) as conn:
                recovered.append(conn.execute("SELECT valeur FROM parametres WHERE cle='qa_transverse_state'").fetchone()[0])
        check('same-second three distinct backups', len(set(paths)), 3)
        check('same-second three states recovered', recovered, ['0', '1', '2'])
        (active / '.env').write_text('GESTION_LOCATIVE_HORS_IA=1\nQA_TRANSVERSE_FICTIF=1\n', encoding='utf8')

        (active / '.secret_key').write_text('AUDIT-FICTIF-ISOLATION-2026', encoding='utf8')
        destination = root / 'complete_backups'
        complete = recovery.creer_ensemble(destination, secret_key=app.app.secret_key)
        state['bundle'] = complete
        state['bundle_sha256'] = isolation.digest(Path(complete))
        with zipfile.ZipFile(complete) as z:
            names = z.namelist()
            check('complete config included', {'payload/.env', 'payload/.secret_key', 'payload/donnees/gestion.db'}.issubset(names), True)

        doc = state['documents'][0]
        relative = rows('SELECT chemin_fichier FROM baux WHERE id_bail=?', (doc['id'],))[0]['chemin_fichier']
        real_piece = active / relative
        if not real_piece.is_file() and not Path(relative).is_absolute():
            real_piece = active / 'uploads' / relative
        hidden_piece = real_piece.with_suffix('.temporarily_absent')
        real_piece.rename(hidden_piece)
        refused = False
        try:
            recovery.creer_ensemble(destination, secret_key=app.app.secret_key)
        except ValueError:
            refused = True
        finally:
            hidden_piece.rename(real_piece)
        check('missing referenced document refuses backup', refused, True)
        documents_intact()
        restored = recovery.restaurer_ensemble(complete, root / 'restored_app')
        check('restore separate directory', str(Path(restored).resolve()), str((root / 'restored_app').resolve()))
        check('restored .env exact', (Path(restored) / '.env').read_text(encoding='utf8'), 'GESTION_LOCATIVE_HORS_IA=1\nQA_TRANSVERSE_FICTIF=1\n')
        check('restored secret exact', (Path(restored) / '.secret_key').read_text(encoding='utf8'), app.app.secret_key)
        target_hash = isolation.digest(Path(restored) / 'données/gestion.db')
        corrupted = root / 'corrupted.zip'
        with zipfile.ZipFile(complete) as source_zip, zipfile.ZipFile(corrupted, 'w') as target_zip:
            for name in source_zip.namelist():
                blob = source_zip.read(name)
                if name == 'payload/donnees/gestion.db':
                    blob = bytes([blob[0] ^ 1]) + blob[1:]
                target_zip.writestr(name, blob)
        refused = False
        try:
            recovery.restaurer_ensemble(corrupted, root / 'corrupt_target')
        except ValueError:
            refused = True
        check('corrupt bundle refused', refused, True)
        check('corrupt destination not published', (root / 'corrupt_target').exists(), False)
        refused = False
        try:
            recovery.restaurer_ensemble(complete, Path(restored))
        except ValueError:
            refused = True
        check('existing target refused', refused, True)
        check('existing target intact', isolation.digest(Path(restored) / 'données/gestion.db'), target_hash)
        state['restored_path'] = restored

    if args.phase == 'initial':
        for name, action in [('T01-entry', entry), ('T02-payments', payments), ('T03-expense-documents-bank', expense), ('T04-T05-revision-regularisation', revision_regularisation), ('T06-exit', sortie), ('T07-export', export_checks)]:
            stage(name, action)
        state['phase'] = 'initial_complete'
    elif args.phase == 'reopen':
        assert state['phase'] == 'initial_complete'
        stage('reopen', persistent)
        state['phase'] = 'reopen_complete'
    elif args.phase == 'restore':
        assert state['phase'] == 'reopen_complete'
        stage('T08-T09-recovery', recovery)
        state['phase'] = 'restore_complete'
    else:
        assert state['phase'] == 'restore_complete'
        stage('restored-new-process', persistent)
        state['phase'] = 'restored_complete'
    modules = {name: str(Path(module.__file__).resolve()) for name, module in list(sys.modules.items()) if getattr(module, '__file__', None) and (name in {'app', 'database', 'helpers', 'validators', 'pdf_service'} or name.startswith(('db.', 'routes.', 'services.')))}
    check('all imports confined exact active source', all(Path(path).is_relative_to(active) for path in modules.values()), True)
    (root / ('imports_' + args.phase + '.json')).write_text(json.dumps(modules, indent=2), encoding='utf8')
except Exception:
    results.append({'id': 'chain_interrupted', 'status': 'FAIL', 'error': traceback.format_exc(), 'phase_reached': state.get('phase'), 'downstream': 'NOT EXECUTED; no substitution by lot PASS'})
finally:
    save()
    (root / ('guards_' + args.phase + '.json')).write_text(json.dumps(events, indent=2), encoding='utf8')
    (root / ('environment_' + args.phase + '.json')).write_text(json.dumps({'runtime': sys.executable, 'active': str(active), 'testing': False, 'csrf': True, 'auth': 'default, no bypass', 'clock': 'system, only backup collision uses fixed clock', 'services': 'all external effects blocked before imports', 'config': 'generated fictitious config only', 'browser': 'not used; qa_navigateur owns browser', 'RAF12': 'consultation neutre choisie; QA indépendante séparée', 'RAF16': 'native link and restored SHA checked'}, indent=2), encoding='utf8')
print(json.dumps({'phase': args.phase, 'results': results}, ensure_ascii=True))
sys.exit(1 if any(x['status'] == 'FAIL' for x in results) else 0)
