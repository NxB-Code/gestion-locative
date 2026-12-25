"""Documentation retirée de la version publique."""
from functools import wraps
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch
from contextlib import ExitStack
import pytest

APP = Path(__file__).resolve().parents[1]
ROOT = APP.parents[4]
PREUVES = ROOT / 'Tests/Preuves/Vues_Contextuelles_2026-09-06/vc06d_reprise_2026-09-07'
RUN = PREUVES / ('run_' + uuid.uuid4().hex[:10])
EXECUTION_ENFANT = __name__ == '__main__'

def preparer():
    """Documentation retirée de la version publique."""
    if not EXECUTION_ENFANT:
        raise RuntimeError('Les gardes VC06D doivent être installées dans le processus enfant.')
    RUN.mkdir(parents=True)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(APP))
    os.environ['FLASK_SECRET_KEY'] = 'vc06d-cle-entierement-fictive'
    os.environ['TEMP'] = os.environ['TMP'] = str(RUN)
    tempfile.tempdir = str(RUN)

    def confine(path):
        if not Path(os.fsdecode(path)).resolve().is_relative_to(RUN):
            raise RuntimeError('VC06D accès hors sandbox : ' + str(path))

    import socket
    socketpair_original = socket.socketpair
    pipe_interne = [False]
    def socketpair_interne(*args, **kwargs):
        pipe_interne[0] = True
        try:
            return socketpair_original(*args, **kwargs)
        finally:
            pipe_interne[0] = False
    socket.socketpair = socketpair_interne

    def garde(event, args):
        if event == 'sqlite3.connect' and args[0] != ':memory:':
            confine(args[0])
        if event == 'socket.connect' and not pipe_interne[0]:
            raise RuntimeError('VC06D réseau bloqué')
        if event == 'open':
            path, mode, flags = args
            if isinstance(path, (str, bytes)) and (
                any(c in (mode or '') for c in 'wax+') or
                flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)):
                confine(path)
        if event in ('os.mkdir', 'os.remove', 'os.rmdir'):
            confine(args[0])
        if event == 'os.rename':
            confine(args[0]); confine(args[1])

    sys.addaudithook(garde)
    import logging.handlers
    import smtplib
    import requests
    def bloque(*args, **kwargs):
        raise RuntimeError('VC06D service externe bloqué')
    smtplib.SMTP = smtplib.SMTP_SSL = bloque
    requests.sessions.Session.request = bloque
    original_handler = logging.handlers.RotatingFileHandler
    logging.handlers.RotatingFileHandler = lambda *a, **kw: original_handler(str(RUN / 'app.log'), **kw)
    import database
    from db import core
    for module in (database, core):
        module.DB_PATH = str(RUN / 'schema.db')
        module.UPLOAD_DIR = str(RUN / 'uploads')
        module.BACKUP_DIR = str(RUN / 'backups')
    from services.ia import gemma_import_client
    gemma_import_client.ollama_est_joignable = lambda: False
    gemma_import_client.analyser_document = lambda *a, **kw: {'statut': 'erreur', 'donnees': {}, 'erreur': 'Fictif hors ligne'}
    gemma_import_client.analyser_document_extraction_pure = gemma_import_client.analyser_document
    database.init_db()
    mkdir_original = os.makedirs
    def mkdir_import(path, *args, **kwargs):
        if Path(path).resolve() == APP / 'données/ocr_temp':
            path = RUN / 'ocr_temp'
        return mkdir_original(path, *args, **kwargs)
    with patch('os.makedirs', mkdir_import):
        import helpers
    helpers.OCR_UPLOAD_DIR = str(RUN / 'ocr_temp')
    import app
    app._db_initialized = True
    app.app.config.update(TESTING=True, WTF_CSRF_ENABLED=True, DISABLE_AUTO_BACKUP=True)
    from routes import documents_import
    return app.app, database, core, documents_import

class ImportContextuel(unittest.TestCase):
    @pytest.fixture(autouse=True)
    def _dossier_enfant(self, tmp_path):
        self.run_enfant = tmp_path / 'vc06d'

    @classmethod
    def setUpClass(cls):
        if EXECUTION_ENFANT:
            cls.app, cls.database, cls.core, cls.route = preparer()

    def setUp(self):
        if not EXECUTION_ENFANT:
            return
        self.db = RUN / (self._testMethodName + '.db')
        shutil.copyfile(RUN / 'schema.db', self.db)
        self.database.DB_PATH = self.core.DB_PATH = str(self.db)
        self.client = self.app.test_client()
        with sqlite3.connect(self.db) as con:
            for n in (1, 2):
                con.execute("INSERT INTO societes(id_societe,nom_societe,archive) VALUES (?,?,0)", (f'D-S{n}', f'Société fictive {n}'))
                con.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,archive,surface_m2) VALUES (?,?,?,0,45)", (f'D-B{n}', f'D-S{n}', f'Adresse fictive {n}'))
                con.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire) VALUES (?,?,?,'Sorti')", (f'D-L{n}', f'D-B{n}', 'Homonyme fictif'))

    def formulaire(self, url='/documents/importer?carte_interne=1&origine=bien&id_entite=D-B1&bien=D-B1'):
        from bs4 import BeautifulSoup
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, response.data[:500])
        soup = BeautifulSoup(response.data, 'html.parser')
        form = soup.select_one('form[data-carte-formulaire]')
        data = {i['name']: i.get('value', '') for i in form.select('input[name]') if i.get('type') != 'file'}
        for sel in form.select('select[name]'):
            opt = sel.select_one('option[selected]') or sel.select_one('option')
            data[sel['name']] = opt.get('value', '') if opt else ''
        data['carte_interne'] = '1'
        return response, form, data

    def preview(self, **updates):
        sid = uuid.uuid4().hex
        doc = 'DOC-' + sid[:10].upper()
        path = RUN / 'uploads' / '2026' / (doc + '.pdf')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'%PDF-1.4 fictif ' + sid.encode())
        import hashlib
        payload = dict(id_session=sid, id_document=doc, chemin_absolu=str(path),
            nom_fichier_original='preuve-fictive.pdf', extension='.pdf',
            hash_md5=hashlib.md5(path.read_bytes()).hexdigest(), origine='bien',
            id_entite_source='D-B1', id_bien_prefer='D-B1', id_locataire_prefer='D-L1',
            donnees_ia={'type_document': 'facture', 'annee_document': 2026}, statut_ia='erreur')
        payload.update(updates)
        with self.client.session_transaction() as sess:
            sess['import_ia_' + sid] = payload
        response, form, data = self.formulaire('/documents/importer/preview/' + sid + '?carte_interne=1')
        data['type_document'] = 'facture'
        return sid, payload, form, data

    def test_01_sources_cibles_et_identites(self):
        _, f1, d1 = self.formulaire()
        _, f2, _ = self.formulaire()
        self.assertNotEqual(f1['data-carte-formulaire'], f2['data-carte-formulaire'])
        self.assertEqual(d1['origine'], 'bien')
        for query in ('origine=bien&id_entite=absent', 'origine=bien&id_entite=D-B1&bien=D-B2',
                      'bien=D-B1&locataire=D-L2', 'origine=societe&id_entite=D-S2&bien=D-B1'):
            self.assertEqual(self.client.get('/documents/importer?' + query).status_code, 400)
        self.assertEqual(self.client.get('/documents/importer?carte_interne=1&origine=carte').status_code, 200)

    def test_02_refus_precoce_corrige_meme_demande(self):
        _, form, data = self.formulaire()
        response = self.client.post(form['action'], data=data)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json['carte_refus']['formulaire'], form['data-carte-formulaire'])
        self.assertIn('/documents/importer/analyser', response.json['carte_refus']['action'])
        data['fichier'] = (io.BytesIO(b'pas un pdf'), 'fictif.pdf')
        response = self.client.post(form['action'], data=data)
        self.assertEqual(response.status_code, 422)
        with self.client.session_transaction() as sess:
            self.assertEqual(sess['import_demande_' + data['import_demande']]['etat'], 'propre')

    def test_03_origine_alteree_refusee_avant_stockage(self):
        _, form, data = self.formulaire()
        data['origine'] = 'global'
        data['fichier'] = (io.BytesIO(b'%PDF-1.4 fictif'), 'fictif.pdf')
        with patch.object(self.route, '_chemin_stockage_import', side_effect=AssertionError('Effet interdit')):
            self.assertEqual(self.client.post(form['action'], data=data).status_code, 422)

    def test_04_confirmation_nouvelle_et_saisie_preservee(self):
        sid, payload, form, data = self.preview()
        data.update(date_document='2026-13-32', annee_document='1800', numero_piece='Correction conservée')
        response = self.client.post(form['action'], data=data)
        self.assertEqual(response.status_code, 200)
        from bs4 import BeautifulSoup
        f = BeautifulSoup(response.data, 'html.parser').select_one('form[data-carte-formulaire]')
        self.assertEqual(f['data-carte-etat-saisie'], 'confirmation')
        self.assertEqual(f['data-carte-formulaire'], form['data-carte-formulaire'])
        from urllib.parse import urlsplit
        self.assertEqual(urlsplit(f['action']).path, urlsplit(form['action']).path)
        self.assertIsNotNone(f.select_one('[data-carte-confirmation] input[name=confirme_ecarts_bloquants]'))
        self.assertEqual(f.select_one('[name=numero_piece]')['value'], 'Correction conservée')
        self.assertIsNotNone(f.select_one('details[open]'))
        with self.client.session_transaction() as sess:
            p = sess['import_ia_' + sid]
            self.assertEqual(p['donnees_ia']['annee_document'], 2026)
            self.assertEqual(p['saisie_finale']['annee_document'], '1800')
        data['confirme_ecarts_bloquants'] = '1'
        data['date_document'] = '2026-13-33'
        response = self.client.post(form['action'], data=data)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'data-carte-etat-saisie="confirmation"', response.data)
        self.assertNotIn(b'value="1" checked', response.data)

    def test_05_cible_incompatible_refus_sans_ecriture(self):
        sid, payload, form, data = self.preview()
        data.update(id_locataire='D-L2', numero_piece='Brouillon gardé')
        with patch.object(self.route, '_executer_ecriture_document_import', side_effect=AssertionError('Effet interdit')):
            response = self.client.post(form['action'], data=data)
        self.assertEqual(response.status_code, 422)
        with self.client.session_transaction() as sess:
            self.assertEqual(sess['import_ia_' + sid]['saisie_finale']['numero_piece'], 'Brouillon gardé')

    def test_06_deplacement_commit_exception_verrou_et_session(self):
        sid, payload, form, data = self.preview()
        data.update(annee_document='2025', numero_piece='Pièce relue')

        with patch.object(self.route, 'enregistrer_action', side_effect=RuntimeError('Après commit fictif')):
            response = self.client.post(form['action'], data=data)
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json['carte_verification']['formulaire'], form['data-carte-formulaire'])
        with sqlite3.connect(self.db) as con:
            row = con.execute('SELECT chemin_fichier_absolu FROM documents WHERE id_document=?', (payload['id_document'],)).fetchone()
            self.assertIsNotNone(row)
            self.assertTrue(Path(row[0]).exists())
        with self.client.session_transaction() as sess:
            p = sess['import_ia_' + sid]
            self.assertTrue(p['issue_a_verifier'])
            self.assertEqual(p['saisie_finale']['numero_piece'], 'Pièce relue')
            self.assertEqual(p['chemin_absolu'], row[0])
        with patch.object(self.route, '_executer_ecriture_document_import', side_effect=AssertionError('Répétition interdite')):
            self.assertEqual(self.client.post(form['action'], data=data).status_code, 500)
        fichier = self.client.get('/documents/importer/preview/' + sid + '/fichier')
        self.assertEqual(fichier.status_code, 200)
        fichier.close()
        classic = self.client.get('/documents/importer/preview/' + sid)
        self.assertIn('Cette validation est verrouillée'.encode(), classic.data)

    def test_07_succes_classique_session_purgee(self):
        sid, payload, form, data = self.preview()
        data.pop('carte_interne')
        response = self.client.post('/documents/importer/sauvegarder', data=data)
        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as sess:
            self.assertNotIn('import_ia_' + sid, sess)
        with sqlite3.connect(self.db) as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM documents').fetchone()[0], 1)

    def test_08_analyse_effet_possible_verrou(self):
        _, form, data = self.formulaire()
        data['fichier'] = (io.BytesIO(b'%PDF-1.4 test fictif unique'), 'fictif.pdf')
        with patch.object(self.route, '_chemin_stockage_import', side_effect=OSError('Disque fictif indisponible')):
            response = self.client.post(form['action'], data=data)
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json['carte_verification']['formulaire'], form['data-carte-formulaire'])
        data['fichier'] = (io.BytesIO(b'%PDF-1.4 test fictif unique'), 'fictif.pdf')
        self.assertEqual(self.client.post(form['action'], data=data).status_code, 500)

    def test_09_csrf_preserve(self):
        _, form, data = self.formulaire()
        data.pop('csrf_token')
        self.assertEqual(self.client.post(form['action'], data=data).status_code, 400)

    def test_10_analyse_normale_preview(self):
        _, form, data = self.formulaire()
        data['fichier'] = (io.BytesIO(b'%PDF-1.4 analyse fictive neuve'), 'fictif.pdf')
        response = self.client.post(form['action'], data=data)
        self.assertEqual(response.status_code, 302)
        self.assertIn('/documents/importer/preview/', response.location)
        with self.client.session_transaction() as sess:
            demande = sess['import_demande_' + data['import_demande']]
            self.assertEqual(demande['etat'], 'traite')
            self.assertTrue(Path(demande['chemin_absolu']).exists())
            self.assertTrue(any(k.startswith('import_ia_') for k in sess))

    def test_11_auto_commit_et_journal_incertains(self):
        from services import import_auto, lecture_ia
        for incident in ('post_commit', 'journal', 'inverifiable', 'absence_prouvee'):
            with self.subTest(incident=incident):
                _, form, data = self.formulaire()
                data['type_document_selectionne'] = 'facture'
                data['fichier'] = (io.BytesIO(b'%PDF-1.4 auto fictif ' + incident.encode()), 'auto.pdf')
                cible = (patch.object(self.route, 'enregistrer_action', side_effect=RuntimeError('Post commit fictif'))
                         if incident == 'post_commit' else
                         patch.object(import_auto, 'completer_import_auto', return_value=False))
                with ExitStack() as stack:

                    stack.enter_context(patch.object(lecture_ia, 'lecture_ia_active', return_value=True))
                    decision = stack.enter_context(
                        patch.object(import_auto, 'decider_auto_acceptation', return_value=('auto', [])))
                    if incident in ('inverifiable', 'absence_prouvee'):
                        stack.enter_context(patch.object(self.route, '_executer_ecriture_document_import', side_effect=RuntimeError('Écriture interrompue fictive')))
                        if incident == 'inverifiable':
                            fetch_original = self.route.fetchone
                            def fetch_verification(sql, args=()):
                                if 'SELECT 1 AS present FROM documents' in sql:
                                    raise sqlite3.OperationalError('Vérification indisponible fictive')
                                return fetch_original(sql, args)
                            stack.enter_context(patch.object(self.route, 'fetchone', fetch_verification))
                    else:
                        stack.enter_context(cible)
                    response = self.client.post(form['action'], data=data)
                self.assertTrue(decision.called)
                if incident == 'absence_prouvee':
                    self.assertEqual(response.status_code, 302)
                    self.assertIn('/preview/', response.location)
                    continue
                self.assertEqual(response.status_code, 500)
                self.assertIn('carte_verification', response.json)
                with self.client.session_transaction() as sess:
                    demande = sess['import_demande_' + data['import_demande']]
                    self.assertEqual(demande['etat'], 'a_verifier')
                with sqlite3.connect(self.db) as con:
                    document = con.execute('SELECT id_document FROM documents WHERE id_document=?',
                                           (demande['id_document'],)).fetchone()
                    if incident == 'inverifiable':
                        self.assertIsNone(document)
                    else:
                        self.assertIsNotNone(document)

    def test_12_navigateur_file_confirmation_et_verrou(self):
        import mimetypes
        from urllib.parse import urlsplit
        from playwright.sync_api import sync_playwright
        from tests.test_vc01_concurrence import parent
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={'width': 1400, 'height': 1000})
            page.set_default_timeout(7000)
            errors = []
            def ressource(route):
                url = urlsplit(route.request.url)
                if url.hostname != 'correction-vc01.test':
                    return route.abort()
                if url.path.startswith('/static/'):
                    local = APP / url.path.lstrip('/')
                    return route.fulfill(body=local.read_bytes(), content_type=mimetypes.guess_type(local)[0] or 'application/octet-stream')
                route.fulfill(body='<body>Consultation fictive</body>', content_type='text/html')
            page.context.route('**/*', ressource)
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto('http://correction-vc01.test/carte')
            frame = parent(page)
            page.add_style_tag(content='iframe{width:100%;height:920px}')
            response, form, data = self.formulaire()
            url = '/documents/importer?carte_interne=1&origine=bien&id_entite=D-B1&bien=D-B1'
            def afficher(response, url):
                html = response.text.replace('<head>', '<head><base href="http://correction-vc01.test' + url + '">', 1)
                frame.set_content(html, wait_until='load')
                frame.evaluate('window.docInitial=document;window.formInitial=document.querySelector("form[data-carte-formulaire]")')
            afficher(response, url)
            frame.locator('#type_document_selectionne').select_option(index=1)
            frame.locator('#fichier').set_input_files({'name': 'fictif.pdf', 'mimeType': 'application/pdf', 'buffer': b'PDF invalide fictif'})
            frame.evaluate('window.fileInitial=document.querySelector("#fichier").files[0]')
            frame.locator('#btnAnalyserIA').click()
            page.wait_for_function('fetches.length===1')
            data['fichier'] = (io.BytesIO(b'PDF invalide fictif'), 'fictif.pdf')
            refus = self.client.post(form['action'], data=data)
            page.evaluate('(r)=>repondre(0,r)', {'status': 422, 'type': 'application/json', 'json': refus.json})
            frame.wait_for_function('formInitial.dataset.carteEtatSaisie==="refus" && !carteInterneEtatSaisie().enCours')
            self.assertTrue(frame.evaluate('document===docInitial && document.querySelector("#fichier").files[0]===fileInitial'))
            self.assertTrue(frame.locator('#btnAnalyserIA').is_enabled())
            frame.locator('#btnAnalyserIA').click()
            page.wait_for_function('fetches.length===2')
            data['fichier'] = (io.BytesIO(b'%PDF-1.4 fictif'), 'fictif.pdf')
            with patch.object(self.route, '_chemin_stockage_import', side_effect=OSError('Fictif')):
                incertain = self.client.post(form['action'], data=data)
            page.evaluate('(r)=>repondre(1,r)', {'status': 500, 'type': 'application/json', 'json': incertain.json})
            frame.wait_for_function('formInitial.dataset.carteEtatSaisie==="a_verifier" && !carteInterneEtatSaisie().enCours')
            self.assertTrue(frame.evaluate('document.querySelector("#fichier").files[0]===fileInitial'))
            self.assertTrue(frame.locator('#btnAnalyserIA').is_disabled())
            frame.locator('#type_document_selectionne').select_option(index=2)
            self.assertTrue(frame.locator('#btnAnalyserIA').is_disabled())
            frame.evaluate('formInitial.requestSubmit();formInitial.submit()')
            self.assertEqual(page.evaluate('fetches.length'), 2)
            self.assertEqual(frame.locator('[data-carte-verification] a').get_attribute('target'), '_blank')
            page.screenshot(path=str(RUN / 'file_refus_verification.png'), full_page=True)

            frame = parent(page)
            page.add_style_tag(content='iframe{width:100%;height:920px}')
            sid, payload, form, data = self.preview()
            preview_url = '/documents/importer/preview/' + sid + '?carte_interne=1'
            afficher(self.client.get(preview_url), preview_url)
            frame.locator('#import-metadonnees summary').click()
            frame.locator('#numero_piece').fill('Saisie navigateur conservée')
            frame.locator('#btnSauvegarderImport').click()
            page.wait_for_function('fetches.length===1')
            data.update(date_document='2026-13-32', numero_piece='Saisie navigateur conservée')
            confirmation = self.client.post(form['action'], data=data)
            page.evaluate('(r)=>repondre(0,r)', {'html': confirmation.text, 'url': 'http://correction-vc01.test' + form['action']})
            frame.wait_for_function('formInitial.dataset.carteEtatSaisie==="confirmation" && !carteInterneEtatSaisie().enCours')
            self.assertEqual(frame.locator('#confirme_ecarts_bloquants').count(), 1)
            self.assertFalse(frame.locator('#confirme_ecarts_bloquants').is_checked())
            self.assertTrue(frame.locator('#btnSauvegarderImport').is_disabled())
            frame.locator('#confirme_ecarts_bloquants').check()
            self.assertTrue(frame.locator('#btnSauvegarderImport').is_enabled())
            self.assertEqual(frame.locator('#numero_piece').input_value(), 'Saisie navigateur conservée')
            frame.locator('#btnSauvegarderImport').click()
            page.wait_for_function('fetches.length===2')
            data.update(confirme_ecarts_bloquants='1', date_document='2026-13-33')
            confirmation = self.client.post(form['action'], data=data)
            page.evaluate('(r)=>repondre(1,r)', {'html': confirmation.text, 'url': 'http://correction-vc01.test' + form['action']})
            frame.wait_for_function('formInitial.dataset.carteEtatSaisie==="confirmation" && !carteInterneEtatSaisie().enCours')
            self.assertEqual(frame.locator('#confirme_ecarts_bloquants').count(), 1)
            self.assertFalse(frame.locator('#confirme_ecarts_bloquants').is_checked())
            self.assertTrue(frame.locator('#btnSauvegarderImport').is_disabled())
            page.screenshot(path=str(RUN / 'confirmation_nouvelle.png'), full_page=True)

            frame = parent(page)
            sid, payload, form, data = self.preview()
            preview_url = '/documents/importer/preview/' + sid + '?carte_interne=1'
            afficher(self.client.get(preview_url), preview_url)
            frame.locator('#btnSauvegarderImport').click()
            page.wait_for_function('fetches.length===1')
            with patch.object(self.route, 'enregistrer_action', side_effect=RuntimeError('Après commit fictif')):
                incertain = self.client.post(form['action'], data=data)
            self.assertEqual(incertain.status_code, 500)
            page.evaluate('(r)=>repondre(0,r)', {'status': 500, 'type': 'application/json', 'json': incertain.json})
            frame.wait_for_function('formInitial.dataset.carteEtatSaisie==="a_verifier" && !carteInterneEtatSaisie().enCours')
            self.assertTrue(frame.locator('#btnSauvegarderImport').is_disabled())
            frame.locator('#import-metadonnees summary').click()
            frame.locator('#numero_piece').fill('Edition locale sans lever le verrou')
            frame.locator('#numero_piece').dispatch_event('change')
            self.assertTrue(frame.locator('#btnSauvegarderImport').is_disabled())
            frame.evaluate('formInitial.requestSubmit();formInitial.submit()')
            self.assertEqual(page.evaluate('fetches.length'), 1)
            page.close(); browser.close()
            self.assertEqual(errors, [])

def _scenario_en_processus(method):
    @wraps(method)
    def verifier(self):
        if EXECUTION_ENFANT:
            return method(self)

        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
        result = subprocess.run(
            [sys.executable, '-B', str(Path(__file__).resolve()),
             '--scenario-vc06d', method.__name__, str(self.run_enfant)],
            cwd=str(APP), env=env, capture_output=True, text=True,
            encoding='utf-8', timeout=180,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        bilan = json.loads((self.run_enfant / 'resultat.json').read_text(encoding='utf-8'))
        self.assertEqual(bilan, {'scenario': method.__name__, 'testsRun': 1,
                                'errors': 0, 'failures': 0, 'skipped': 0})
    return verifier

SCENARIOS = tuple(name for name in vars(ImportContextuel) if name.startswith('test_'))
for _nom in SCENARIOS:
    setattr(ImportContextuel, _nom, _scenario_en_processus(getattr(ImportContextuel, _nom)))

if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == '--scenario-vc06d':
        nom = sys.argv[2]
        if nom not in SCENARIOS:
            raise SystemExit('Scénario VC06D inconnu')
        RUN = Path(sys.argv[3]).resolve()
        suite = unittest.TestSuite([ImportContextuel(nom)])
        resultat = unittest.TextTestRunner(verbosity=2).run(suite)
        bilan = {'scenario': nom, 'testsRun': resultat.testsRun,
                 'errors': len(resultat.errors), 'failures': len(resultat.failures),
                 'skipped': len(resultat.skipped)}
        (RUN / 'resultat.json').write_text(json.dumps(bilan), encoding='utf-8')
        raise SystemExit(0 if resultat.wasSuccessful() and resultat.testsRun == 1 and not resultat.skipped else 1)
    unittest.main(verbosity=2)
