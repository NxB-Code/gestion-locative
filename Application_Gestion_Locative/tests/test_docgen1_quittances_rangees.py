"""Documentation retirée de la version publique."""
import html
import re
import sqlite3
from html.parser import HTMLParser

import pytest
from werkzeug.datastructures import MultiDict

import db.documents as docs
import pdf_service
from db.core import fetchall, fetchone
from db.operations import set_parametre
from tests.ec1a_outils import formulaires_rendus

MESSAGE = (" : le document vous a été remis, mais sa copie n'a pas été rangée dans le logiciel. Téléchargez-le de "
           "nouveau ; si ce message revient, gardez vous-même le fichier reçu.")

URL_MOIS = '/quittances/flx_doc_01/pdf'
URL_RECU = '/quittances/flx_doc_04/pdf'
URL_TRIMESTRE = '/quittances/trimestrielle/loc_doc/pdf?annee=2026&trimestre=1'
URL_TRIMESTRE_RECU = '/quittances/trimestrielle/loc_doc/pdf?annee=2026&trimestre=2'
URL_ANNEE = '/quittances/annuelle/loc_doc/pdf?annee=2026'

FLUX = (('flx_doc_01', '2026-01', 80000, 'Soldé'), ('flx_doc_02', '2026-02', 80000, 'Soldé'),
        ('flx_doc_03', '2026-03', 80000, 'Soldé'), ('flx_doc_04', '2026-04', 50000, 'Partiel'),
        ('flx_doc_05', '2026-05', 0, 'Impayé'))

def _semer(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('soc_doc', 'SCI Fictive')")
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base, charges_base) "
        "VALUES ('bien_doc', 'soc_doc', '1 rue Fictive', 42.0, 70000, 10000)")
    conn.execute(
        """INSERT INTO locataires
               (id_locataire, id_bien_affecte, identite_complete, periodicite_quittance, statut_locataire,
                date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie, loyer_hc_indexe)
           VALUES ('loc_doc', 'bien_doc', 'Locataire Fictif', 'Mensuelle', 'Actif',
                   '2024-01-01', '2026-05-31', 70000, 10000, 70000, 70000)""")

    conn.execute("UPDATE locataires SET renouvellement_tacite = 0 WHERE id_locataire = 'loc_doc'")
    for id_transaction, mois, encaisse, statut in FLUX:
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, date_encaissement, solde_comptable, report_mois_precedent, statut_paiement,
                    type_document, numero_quittance, archive)
               VALUES (?, ?, 'loc_doc', 70000, 10000, 80000, ?, ?, ?, 0, ?, 'Quittance', ?, 0)""",
            (id_transaction, mois, encaisse, f'{mois}-05' if encaisse else None, encaisse - 80000, statut,
             f'Q-{mois}-{id_transaction}'))
    conn.commit()
    conn.close()

@pytest.fixture
def cadre(app_test, db_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.documents as routes_documents
    depot = tmp_path / 'uploads_test'
    depot.mkdir()
    monkeypatch.setattr(docs, 'UPLOAD_DIR', str(depot))
    monkeypatch.setattr(routes_documents, 'UPLOAD_DIR', str(depot))
    monkeypatch.delenv('APP_BASE_URL', raising=False)
    monkeypatch.delenv('GESTION_LOCATIVE_PORT', raising=False)
    _semer(db_test)
    return depot

def _garder_mai_seul(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("DELETE FROM flux_financiers WHERE id_transaction != 'flx_doc_05'")
    conn.commit()
    conn.close()

def _lignes():
    return fetchall("SELECT * FROM documents WHERE id_document LIKE 'docgen-%' ORDER BY id_document")

def _fichiers(racine):
    return [p for p in racine.rglob('*') if p.is_file()]

def _liens_biens(id_document):
    return [x['id_bien'] for x in fetchall(
        "SELECT id_bien FROM document_biens WHERE id_document = ?", (id_document,))]

def _pdf(app_test, url, **options):
    reponse = app_test.get(url, **options)
    assert reponse.status_code == 200, (url, reponse.status_code, reponse.location)
    assert reponse.data.startswith(b'%PDF')
    return reponse

def _espion_qr(monkeypatch):
    recues = []
    vrai = pdf_service.generer_qr_authenticite

    def _espion(donnees, cle, base_url):
        recues.append(base_url)
        return vrai(donnees, cle, base_url)
    monkeypatch.setattr(pdf_service, 'generer_qr_authenticite', _espion)
    return recues

@pytest.mark.parametrize('url, type_document, titre', [
    (URL_MOIS, 'Quittances de loyer', 'Quittance de loyer — janvier 2026'),
    (URL_RECU, 'Reçu', 'Reçu de paiement partiel — avril 2026'),
    (URL_TRIMESTRE, 'Quittances de loyer', 'Quittance de loyer — 1er trimestre 2026'),
    (URL_TRIMESTRE_RECU, 'Reçu', 'Reçu de paiement partiel — 2e trimestre 2026'),
    (URL_ANNEE, 'Reçu', 'Reçu de paiement partiel — année 2026'),
], ids=['mois', 'recu', 'trimestre', 'recu-trimestre', 'annee'])
def test_range_par_document(cadre, app_test, url, type_document, titre):

    reponse = _pdf(app_test, url)
    assert reponse.headers['Content-Disposition'].startswith('attachment')
    lignes = _lignes()
    assert len(lignes) == 1
    ligne = lignes[0]
    assert (ligne['type_entite'], ligne['id_entite'], ligne['type_document'], ligne['nom_affiche']) == (
        'locataire', 'loc_doc', type_document, titre)
    assert _liens_biens(ligne['id_document']) == ['bien_doc']
    assert (cadre / ligne['chemin_fichier']).read_bytes() == reponse.data

def test_annee_soldee_rangee_en_quittance(cadre, app_test, db_test):

    conn = sqlite3.connect(db_test)
    conn.execute("DELETE FROM flux_financiers WHERE id_transaction IN ('flx_doc_04', 'flx_doc_05')")
    conn.commit()
    conn.close()
    reponse = _pdf(app_test, URL_ANNEE)
    assert 'Quittance_Annuelle' in reponse.headers['Content-Disposition'], 'prémisse : le document est une quittance'
    assert [(x['type_document'], x['nom_affiche']) for x in _lignes()] == [
        ('Quittances de loyer', 'Quittance de loyer — année 2026')]

@pytest.mark.parametrize('url', [URL_MOIS, URL_TRIMESTRE, URL_ANNEE], ids=['mois', 'trimestre', 'annee'])
def test_retrouve_sur_les_deux_fiches(cadre, app_test, url):

    remis = _pdf(app_test, url).data
    ligne = _lignes()[0]
    motif = r'href="([^"]*/documents/%s/telecharger_niveau3[^"]*)"' % re.escape(ligne['id_document'])
    for fiche in ('/locataires/loc_doc/modifier', '/biens/bien_doc/modifier'):
        reponse = app_test.get(fiche)
        assert reponse.status_code == 200
        page = reponse.get_data(as_text=True)
        lisible, titre = html.unescape(page), ligne['nom_affiche']
        volet = lisible[lisible.index('id="table-documents-niveau3-'):]
        volet = volet[:volet.index('</table>')]
        assert f'>{titre}</span>' in volet, fiche
        assert f'data-document-name="{titre}"' in volet, fiche
        assert f'data-nom="{titre} {ligne["nom_fichier"]}"'.lower() in volet, fiche
        adresse = re.search(motif, page)
        assert adresse, fiche
        assert app_test.get(html.unescape(adresse.group(1))).data == remis, fiche

@pytest.mark.parametrize('url', [URL_MOIS, URL_TRIMESTRE, URL_ANNEE], ids=['mois', 'trimestre', 'annee'])
def test_deux_adresses_locales_un_seul_document(cadre, app_test, monkeypatch, url):

    set_parametre('quittance_qr', '1', 'soc_doc')
    recues = _espion_qr(monkeypatch)
    _pdf(app_test, url, base_url='http://localhost:5000')
    _pdf(app_test, url, base_url='http://127.0.0.1:5000')
    assert recues == ['http://localhost:5000'] * 2, 'prémisse : un QR à chaque fois, à l\'adresse locale'
    assert len(_lignes()) == 1 and len(_fichiers(cadre)) == 1

@pytest.mark.parametrize('url', [URL_MOIS, URL_TRIMESTRE, URL_ANNEE], ids=['mois', 'trimestre', 'annee'])
def test_adresse_reglee_dans_le_qr(cadre, app_test, monkeypatch, url):

    set_parametre('quittance_qr', '1', 'soc_doc')
    monkeypatch.setenv('APP_BASE_URL', 'https://adresse-fictive.test/')
    recues = _espion_qr(monkeypatch)
    _pdf(app_test, url, base_url='http://localhost:5000')
    assert recues == ['https://adresse-fictive.test']

@pytest.mark.parametrize('url', [URL_MOIS, URL_TRIMESTRE, URL_ANNEE], ids=['mois', 'trimestre', 'annee'])
def test_port_regle_dans_le_qr(cadre, app_test, monkeypatch, url):

    set_parametre('quittance_qr', '1', 'soc_doc')
    monkeypatch.setenv('GESTION_LOCATIVE_PORT', '5055')
    recues = _espion_qr(monkeypatch)
    _pdf(app_test, url, base_url='http://127.0.0.1:5055')
    assert recues == ['http://localhost:5055']

def test_montant_corrige_nouvelle_version(cadre, app_test):

    premier = _pdf(app_test, URL_MOIS).data
    page = app_test.get('/flux/flx_doc_01/modifier').get_data(as_text=True)
    action, champs = next((a, c) for a, c in formulaires_rendus(page) if 'loyer_hc_appele' in dict(c))
    nouveaux = {'loyer_hc_appele': '750.00', 'total_encaisse_reel': '850.00'}
    envoi = MultiDict([(nom, nouveaux.get(nom, valeur)) for nom, valeur in champs])
    reponse = app_test.post(action or '/flux/flx_doc_01/modifier', data=envoi)
    assert reponse.status_code == 302
    assert fetchone("SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction = 'flx_doc_01'")[
        'total_encaisse_reel'] == 85000, 'prémisse : le montant est corrigé'
    second = _pdf(app_test, URL_MOIS).data
    lignes = _lignes()
    assert [l['id_document'][-5:] for l in lignes] == ['-v001', '-v002']
    assert (cadre / lignes[0]['chemin_fichier']).read_bytes() == premier
    assert (cadre / lignes[1]['chemin_fichier']).read_bytes() == second

def test_mois_annule_puis_restaure(cadre, app_test):

    _pdf(app_test, URL_MOIS)
    assert app_test.post('/flux/flx_doc_01/supprimer').status_code == 302
    assert fetchone("SELECT archive FROM flux_financiers WHERE id_transaction = 'flx_doc_01'")['archive'] == 1
    assert app_test.get(URL_MOIS).status_code == 404
    assert len(_lignes()) == 1 and len(_fichiers(cadre)) == 1
    assert app_test.post('/flux/flx_doc_01/restaurer').status_code == 302
    assert fetchone("SELECT archive FROM flux_financiers WHERE id_transaction = 'flx_doc_01'")['archive'] == 0
    _pdf(app_test, URL_MOIS)
    assert len(_lignes()) == 1 and len(_fichiers(cadre)) == 1

@pytest.mark.parametrize('mode', ['erreur', 'leve'])
@pytest.mark.parametrize('url, nature, periode, nom', [
    (URL_MOIS, 'quittance', '2026-01', 'Quittance de janvier 2026'),
    (URL_RECU, 'recu', '2026-04', "Reçu d'avril 2026"),
    (URL_TRIMESTRE, 'quittance', '2026-T1', 'Quittance du 1er trimestre 2026'),
    (URL_ANNEE, 'recu', '2026', "Reçu de l'année 2026"),
], ids=['mois', 'recu', 'trimestre', 'annee'])
def test_rangement_en_echec_document_remis(cadre, app_test, monkeypatch, url, nature, periode, nom, mode):

    def _panne(*a, **k):
        if mode == 'leve':
            raise RuntimeError('panne simulée')
        return {'id_document': None, 'nouveau': False, 'chemin': None, 'erreur': 'panne simulée'}
    monkeypatch.setattr(docs, 'enregistrer_document_genere', _panne)
    _pdf(app_test, url)
    suite = html.unescape(app_test.get('/locataires/loc_doc/modifier').get_data(as_text=True))
    assert nom + MESSAGE in suite
    assert 'Erreur lors de la génération' not in suite
    traces = fetchall(
        "SELECT description FROM journal_audit WHERE type_action = 'document_non_range' "
        "AND entite_type = 'locataire' AND entite_id = 'loc_doc'")
    assert len(traces) == 1
    assert f'nature={nature};' in traces[0]['description']
    assert f'periode={periode};' in traces[0]['description']
    assert 'erreur=' in traces[0]['description']

def test_rangement_reussi_sans_message(cadre, app_test):

    _pdf(app_test, URL_MOIS)
    suite = html.unescape(app_test.get('/locataires/loc_doc/modifier').get_data(as_text=True))
    assert MESSAGE not in suite
    assert fetchall("SELECT 1 FROM journal_audit WHERE type_action = 'document_non_range'") == []

class _Commandes(HTMLParser):
    """Documentation retirée de la version publique."""

    def __init__(self, page):
        super().__init__()
        self.liens, self.boutons, self._courant = [], [], None
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        if tag in ('a', 'button'):
            self._courant = [tag, dict(attrs), '']

    def handle_data(self, data):
        if self._courant:
            self._courant[2] += data

    def handle_endtag(self, tag):
        if self._courant and tag == self._courant[0]:
            (self.liens if tag == 'a' else self.boutons).append((self._courant[1], self._courant[2]))
            self._courant = None

@pytest.mark.parametrize('apercu', [
    '/quittances/flx_doc_01',
    '/quittances/trimestrielle/loc_doc?annee=2026&trimestre=1',
    '/quittances/annuelle/loc_doc?annee=2026',
], ids=['mois', 'trimestre', 'annee'])
def test_imprimer_affiche_et_range_le_pdf(cadre, app_test, apercu):

    reponse = app_test.get(apercu)
    assert reponse.status_code == 200
    assert _lignes() == [] and _fichiers(cadre) == []
    commandes = _Commandes(reponse.get_data(as_text=True))
    imprimer = [a for a, texte in commandes.liens if 'Imprimer' in texte]
    assert len(imprimer) == 1
    assert imprimer[0]['target'] == '_blank'
    assert not [1 for _, texte in commandes.boutons if 'Imprimer' in texte]
    affiche = _pdf(app_test, imprimer[0]['href'])
    assert affiche.headers['Content-Disposition'].startswith('inline')
    lignes = _lignes()
    assert len(lignes) == 1
    assert (cadre / lignes[0]['chemin_fichier']).read_bytes() == affiche.data

@pytest.mark.parametrize('apercu', [
    '/quittances/trimestrielle/loc_doc?annee=2026&trimestre=2',
    '/quittances/annuelle/loc_doc?annee=2026',
], ids=['trimestre', 'annee'])
def test_apercu_de_periode_sans_paiement_sans_lien_pdf(cadre, app_test, db_test, apercu):

    _garder_mai_seul(db_test)
    reponse = app_test.get(apercu)
    if 'trimestrielle' in apercu:
        assert reponse.status_code == 302
        with app_test.session_transaction() as session:
            messages = [str(texte) for _, texte in session.get('_flashes', [])]
        assert [m for m in messages if m.startswith('Aucun document pour ce trimestre : aucun loyer pour avril 2026')], messages
        return
    assert reponse.status_code == 200
    commandes = _Commandes(reponse.get_data(as_text=True))
    assert [1 for _, texte in commandes.boutons if 'Fermer' in texte], 'prémisse : la barre des boutons est rendue'
    assert not [a for a, _ in commandes.liens if '/pdf' in (a.get('href') or '')]

def test_apercu_sans_document_sans_lien_pdf(cadre, app_test):

    reponse = app_test.get('/quittances/flx_doc_05')
    assert reponse.status_code == 200
    page = reponse.get_data(as_text=True)
    assert 'aucun document' in html.unescape(page).lower()
    assert not [a for a, _ in _Commandes(page).liens if '/pdf' in (a.get('href') or '')]

def test_quittance_sans_paiement_rien_de_range(cadre, app_test):

    assert app_test.get('/quittances/flx_doc_05/pdf').status_code == 404
    assert _lignes() == [] and _fichiers(cadre) == []

@pytest.mark.parametrize('url', [URL_TRIMESTRE_RECU, URL_ANNEE], ids=['trimestre', 'annee'])
def test_periode_sans_paiement_rien_de_range(cadre, app_test, db_test, url):

    _garder_mai_seul(db_test)
    assert app_test.get(url).status_code == 302
    with app_test.session_transaction() as session:
        messages = [texte for _, texte in session.get('_flashes', [])]

    attendu = ('Aucun document pour ce trimestre : aucun loyer pour avril 2026' if url == URL_TRIMESTRE_RECU
               else 'Aucun paiement enregistré pour')
    assert [m for m in messages if m.startswith(attendu)], messages
    assert _lignes() == [] and _fichiers(cadre) == []
