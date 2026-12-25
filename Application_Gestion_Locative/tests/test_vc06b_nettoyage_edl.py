"""Documentation retirée de la version publique."""
import io
import json
import sqlite3

import pytest
from bs4 import BeautifulSoup
from .test_vc06b_maintenance import maintenance, _post
from .test_vc01_concurrence import browser, page, parent, repondre

def _echec_rattachement(monkeypatch, edl):
    execute = edl.execute
    def echec(sql, params=()):
        if sql.startswith('UPDATE etats_lieux SET document_chemin='):
            raise sqlite3.OperationalError('Rattachement fictif indisponible')
        return execute(sql, params)
    monkeypatch.setattr(edl, 'execute', echec)

def _refuser_suppression_pdf(monkeypatch, edl):
    supprimer = edl.os.remove
    def suppression(chemin):
        if str(chemin).lower().endswith('.pdf'):
            raise PermissionError('PV fictif verrouillé')
        return supprimer(chemin)
    monkeypatch.setattr(edl.os, 'remove', suppression)

@pytest.mark.parametrize('cas', ['nominal', 'nettoyage_complet', 'pdf_verrouille', 'dossier_verrouille', 'retour_vide_nettoye', 'retour_vide_verrouille'])
def test_creation_edl_contrat_selon_nettoyage_reel(maintenance, monkeypatch, tmp_path, cas):
    from routes import edl
    client, db_path, _ = maintenance
    if cas in ('nettoyage_complet', 'pdf_verrouille'):
        _echec_rattachement(monkeypatch, edl)
    if cas == 'pdf_verrouille':
        _refuser_suppression_pdf(monkeypatch, edl)
    if cas in ('dossier_verrouille', 'retour_vide_nettoye', 'retour_vide_verrouille'):
        sauver = edl.save_uploaded_file
        def upload_interrompu(*args):
            sauver(*args)
            if cas.startswith('retour_vide'):
                return '', None
            raise OSError('Upload interrompu après effet disque fictif')
        def dossier_verrouille(*args, **kwargs):
            raise PermissionError('Dossier fictif verrouillé')
        monkeypatch.setattr(edl, 'save_uploaded_file', upload_interrompu)
        if cas != 'retour_vide_nettoye':
            monkeypatch.setattr(edl.shutil, 'rmtree', dossier_verrouille)
    response, form = _post(client, '/bien/M-B1/edl/nouveau?carte_interne=1', {
        'id_locataire': 'M-L3', 'date_edl': '2026-09-06', 'realise_par': 'Expert fictif R1',
        'document_edl': (io.BytesIO(b'%PDF-1.4 PV FICTIF R1'), 'pv-r1.pdf'),
    })
    with sqlite3.connect(db_path) as db:
        nb_edl = db.execute("SELECT COUNT(*) FROM etats_lieux WHERE id_locataire='M-L3'").fetchone()[0]
    files = list((tmp_path/'uploads').rglob('*.pdf'))
    expected = 302 if cas == 'nominal' else (422 if cas in ('nettoyage_complet', 'retour_vide_nettoye') else 500)
    (tmp_path/'resultat_nettoyage.json').write_text(json.dumps({
        'cas': cas, 'http': response.status_code, 'edl': nb_edl, 'pdf': len(files),
        'reponse': response.json if response.is_json else response.headers.get('Location'),
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    assert nb_edl == (1 if cas == 'nominal' else 0)
    assert len(files) == (0 if cas in ('nettoyage_complet', 'retour_vide_nettoye') else 1)
    assert response.status_code == expected
    if expected == 500:
        dto = response.json['carte_verification']
        assert dto['formulaire'] == form['data-carte-formulaire'] == 'edl-nouveau-M-B1'
        assert dto['action'] == '/bien/M-B1/edl/nouveau'
        assert dto['verification']['url'] == '/bien/M-B1/edl'
        assert 'carte_refus' not in response.json
        assert 'Aucune donnee partielle' not in response.text
    elif expected == 422:
        assert response.json['carte_refus']['formulaire'] == 'edl-nouveau-M-B1'

def test_pv_restant_preserve_file_et_brouillon_sans_nouvel_envoi(page, maintenance, monkeypatch):
    from routes import edl
    client, _, _ = maintenance
    url = '/bien/M-B1/edl/nouveau?carte_interne=1'
    form = BeautifulSoup(client.get(url).text, 'html.parser').select_one('form[data-carte-formulaire]')
    frame = parent(page, str(form))
    frame.locator('[name=id_locataire]').select_option('M-L3')
    frame.locator('[name=date_edl]').fill('2026-09-06')
    frame.locator('[name=realise_par]').fill('Brouillon après fichier verrouillé')
    frame.locator('[name=document_edl]').set_input_files({'name': 'pv-r1.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF-1.4 PV FICTIF R1'})
    frame.evaluate('window.fileInitial=document.querySelector("[name=document_edl]").files[0]')
    frame.get_by_role('button', name='Créer et compléter').click()
    _echec_rattachement(monkeypatch, edl)
    _refuser_suppression_pdf(monkeypatch, edl)
    response, _ = _post(client, url, {'id_locataire': 'M-L3', 'date_edl': '2026-09-06', 'document_edl': (io.BytesIO(b'%PDF-1.4 PV FICTIF R1'), 'pv-r1.pdf')})
    assert response.status_code == 500
    repondre(page, status=500, type='application/json', json=response.json)
    frame.wait_for_function('!carteInterneEtatSaisie().enCours')
    assert frame.evaluate('document.querySelector("[name=document_edl]").files[0]===fileInitial')
    assert frame.locator('[name=realise_par]').input_value() == 'Brouillon après fichier verrouillé'
    assert frame.get_by_role('button', name='Créer et compléter').is_disabled()
    assert frame.locator('[data-carte-verification] a').get_attribute('target') == '_blank'
    assert page.evaluate('fetches.length') == 1
