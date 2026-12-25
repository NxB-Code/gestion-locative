"""Documentation retirée de la version publique."""
import io
import json
import re
import sqlite3
import subprocess
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from tests.test_arborescence_actions_lot_a import _fichiers_isoles
from tests.test_arborescence_modifications_g import refs, form

URL = '/locataires/ui_loc_complete/modifier'
PIECE = b'%PDF-1.4 piece fictive DG conservee'

@pytest.fixture(autouse=True)
def isolation(app_test, _fichiers_isoles, tmp_path, monkeypatch):
    import routes.locataires as route
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    monkeypatch.setattr(route, 'UPLOAD_DIR', str(tmp_path / 'uploads'))

def dump(path):
    with sqlite3.connect(path) as db:
        return '\n'.join(db.iterdump())

def donnees(app, interne=True, url=URL, opt_in=True):
    """Documentation retirée de la version publique."""
    response = app.get(url, query_string={'carte_interne': '1'} if interne else {})
    assert response.status_code == 200
    d = form(response.get_data(as_text=True), 'email_contact')['data']
    if opt_in and url != '/locataires/ajouter':
        d['modifier_depot_garantie'] = '1'
    return d

def attendre_accord(response, avant, path, apres):
    assert response.status_code == 200
    body = BeautifulSoup(response.get_data(as_text=True), 'html.parser')
    formulaire = body.select_one('#formLocataireEdit')
    assert formulaire['data-carte-etat-saisie'] == 'confirmation', [a.get_text(' ', strip=True) for a in body.select('.alert-danger')]
    bloc = formulaire.select_one('[data-carte-confirmation]')
    assert int(bloc['data-dg-apres']) == apres
    assert not bloc.select_one('[name="confirmer_changement_dg"]').has_attr('checked')
    assert body.select_one('#section-finances.show')
    assert body.select_one('#dg[data-carte-resynchroniser]')
    assert body.select_one('#nbmois[data-carte-resynchroniser]')
    assert dump(path) == avant
    return bloc.select_one('[name="confirmation_dg_jeton"]')['value'], body

@pytest.mark.parametrize('interne', [True, False])
def test_autre_modification_exige_accord_dg_et_garde_piece(app_test, db_test, refs, tmp_path, interne):
    with sqlite3.connect(db_test) as db:
        db.execute("UPDATE locataires SET loyer_hc_bail=75123,loyer_hc_indexe=76234,depot_garantie=150246,nb_mois_dg=2 WHERE id_locataire='ui_loc_complete'")
    data = donnees(app_test, interne)

    data.update(email_contact='dg@example.invalid', depot_garantie='762.34', nb_mois_dg='1')
    avant = dump(db_test)
    def post(accord=None, jeton=None):
        valeurs = {**data, 'doc_bail': (io.BytesIO(PIECE), 'DG_FICTIF.pdf')}
        if accord is not None:
            valeurs.update(confirmer_changement_dg=accord, confirmation_dg_jeton=jeton)
        return app_test.post(URL, data=valeurs)
    jeton, body = attendre_accord(post(), avant, db_test, 75123)
    assert '1 502,46' in body.select_one('#dg-enregistre').get_text().replace('\xa0', ' ').replace('\u202f', ' ')
    assert body.select_one('#dg')['value'] == '751.23'
    assert body.select_one('#email_contact')['value'] == 'dg@example.invalid'
    assert not list((tmp_path / 'uploads').rglob('*.*'))

    jeton2, _ = attendre_accord(post('0', jeton), avant, db_test, 75123)
    assert jeton2 != jeton
    jeton3, _ = attendre_accord(post('1', 'faux-jeton'), avant, db_test, 75123)
    response = post('1', jeton3)
    assert response.status_code == 302
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT depot_garantie,nb_mois_dg,email_contact FROM locataires WHERE id_locataire='ui_loc_complete'").fetchone() == (75123, 1.0, 'dg@example.invalid')
        fichier = db.execute("SELECT chemin_fichier_absolu FROM documents WHERE nom_fichier='DG_FICTIF.pdf'").fetchone()[0]
    assert Path(fichier).read_bytes() == PIECE
    with app_test.session_transaction() as session:
        assert '_confirmation_dg' not in session
    (tmp_path / 'avant.sql').write_text(avant, encoding='utf-8')
    (tmp_path / 'apres.sql').write_text(dump(db_test), encoding='utf-8')

@pytest.mark.parametrize('changement', ['montant', 'cible', 'valeur_enregistree'])
def test_accord_obsolete_ne_decide_jamais_du_montant(app_test, db_test, refs, changement):
    with sqlite3.connect(db_test) as db:
        db.execute("UPDATE locataires SET loyer_hc_bail=75123,depot_garantie=150246,nb_mois_dg=2,date_expiration_bail='2032-01-01' WHERE id_locataire IN ('ui_loc_complete','ui_loc_bank')")
    data = donnees(app_test)
    data['nb_mois_dg'] = '1'
    avant = dump(db_test)
    jeton, _ = attendre_accord(app_test.post(URL, data=data), avant, db_test, 75123)
    url, montant = URL, 75123
    if changement == 'montant':
        data['loyer_hc_bail'] = '752.25'
        montant = 75225
    elif changement == 'cible':
        url = '/locataires/ui_loc_bank/modifier'
        data = donnees(app_test, url=url)
        data['nb_mois_dg'] = '1'
    else:
        with sqlite3.connect(db_test) as db:
            db.execute("UPDATE locataires SET depot_garantie=140000 WHERE id_locataire='ui_loc_complete'")
    data.update(confirmer_changement_dg='1', confirmation_dg_jeton=jeton, depot_garantie='999999')
    avant = dump(db_test)
    jeton2, _ = attendre_accord(app_test.post(url, data=data), avant, db_test, montant)
    assert jeton2 != jeton

@pytest.mark.parametrize('mois,regime,zt,loyer,dg_attendu', [
    ('1', 'Vide', 1, '751.23', 75123),
    ('2', 'Meublé', 0, '751.23', 150246),
    ('0', 'Vide', 0, '751.23', 0),
    ('0.5', 'Meublé', 0, '751.25', 37563),
])
def test_regles_serveur_inchangees_apres_accord(app_test, db_test, refs, mois, regime, zt, loyer, dg_attendu):
    with sqlite3.connect(db_test) as db:
        db.execute("UPDATE biens SET regime_location=?,zone_tendue=? WHERE id_bien='ui_bien_complete'", (regime, zt))
        db.execute("UPDATE locataires SET depot_garantie=123 WHERE id_locataire='ui_loc_complete'")
    data = donnees(app_test)
    data.update(nb_mois_dg=mois, loyer_hc_bail=loyer, depot_garantie='99999')
    avant = dump(db_test)
    jeton, _ = attendre_accord(app_test.post(URL, data=data), avant, db_test, dg_attendu)
    data.update(confirmer_changement_dg='1', confirmation_dg_jeton=jeton)
    assert app_test.post(URL, data=data).status_code == 302
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT depot_garantie FROM locataires WHERE id_locataire='ui_loc_complete'").fetchone()[0] == dg_attendu

def test_nombre_de_mois_vide_refuse_depot_inchange(app_test, db_test, refs):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(db_test) as db:
        db.execute("UPDATE locataires SET depot_garantie=123 WHERE id_locataire='ui_loc_complete'")
    data = donnees(app_test)
    data.update(nb_mois_dg='', loyer_hc_bail='751.23', depot_garantie='99999')
    avant = dump(db_test)
    response = app_test.post(URL, data=data)
    assert response.status_code == 200
    body = BeautifulSoup(response.get_data(as_text=True), 'html.parser')
    assert body.select_one('#formLocataireEdit')['data-carte-etat-saisie'] == 'refus'
    assert 'Renseignez le nombre de mois de dépôt' in body.get_text(' ', strip=True)
    assert dump(db_test) == avant

def test_dg_inchange_pas_de_confirmation_et_hidden_ignore(app_test, db_test, refs):
    """Documentation retirée de la version publique."""
    data = donnees(app_test, opt_in=False)
    assert 'modifier_depot_garantie' not in data
    data.update(email_contact='simple@example.invalid', depot_garantie='999999')
    assert app_test.post(URL, data=data).status_code == 302
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT depot_garantie FROM locataires WHERE id_locataire='ui_loc_complete'").fetchone()[0] == 70000

def test_dg_hors_plafond_sans_case_est_ignore_et_depot_conserve(app_test, db_test, refs):
    """Documentation retirée de la version publique."""
    data = donnees(app_test, opt_in=False)
    data.update(nb_mois_dg='2', depot_garantie='999999')
    assert app_test.post(URL, data=data).status_code == 302
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT depot_garantie FROM locataires WHERE id_locataire='ui_loc_complete'").fetchone()[0] == 70000

def test_retrait_proposition_sans_changement_dg_libere_sauvegarde(app_test, db_test, refs):
    data = donnees(app_test)
    data['loyer_hc_bail'] = '800'
    avant = dump(db_test)
    jeton, _ = attendre_accord(app_test.post(URL, data=data), avant, db_test, 80000)
    data.update(loyer_hc_bail='700', confirmer_changement_dg='0', confirmation_dg_jeton=jeton)
    assert app_test.post(URL, data=data).status_code == 302
    with app_test.session_transaction() as session:
        assert '_confirmation_dg' not in session
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT depot_garantie FROM locataires WHERE id_locataire='ui_loc_complete'").fetchone()[0] == 70000

def test_post_force_hors_plafond_garde_refus_existant(app_test, db_test, refs):
    data = donnees(app_test)
    data['nb_mois_dg'] = '2'
    avant = dump(db_test)
    response = app_test.post(URL, data=data)
    assert response.status_code == 200
    body = BeautifulSoup(response.get_data(as_text=True), 'html.parser')
    assert body.select_one('#formLocataireEdit')['data-carte-etat-saisie'] == 'refus'
    assert not body.select_one('[data-confirmation-dg]')
    assert dump(db_test) == avant

def test_creation_ne_demande_pas_accord_sur_dg_inexistant(app_test, db_test, refs):
    data = donnees(app_test, url='/locataires/ajouter')
    data.update(id_locataire='DG-NOUVEAU', identite_complete='DG Fictif Creation', id_bien_affecte='ui_bien_complete',
                statut_locataire='Sorti', type_charges='Provision', date_entree_bail='2017-01-01', date_expiration_bail='2020-01-01',
                loyer_hc_bail='751.23', nb_mois_dg='0', depot_garantie='99999')
    assert app_test.post('/locataires/ajouter', data=data).status_code == 302
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT depot_garantie FROM locataires WHERE id_locataire='DG-NOUVEAU'").fetchone()[0] == 0

def _executer_apercu_js(tmp_path, cas=None):
    """Documentation retirée de la version publique."""
    template = (Path(__file__).resolve().parents[1] / 'templates/locataires_form.html').read_text(encoding='utf-8')
    code = template[template.index('function arrondirCentimeDG('):template.index('function onBienChange(')]
    code = re.sub(r'\{\{.*?\}\}', "''", code)
    script = tmp_path / 'apercu_dg.js'
    script.write_text('''const champs = {dg: {value: '', disabled: false}, loyer: {value: ''}, nbmois: {value: ''},
  'dg-proposition-aide': {textContent: ''}, select_bien: {options: [], selectedIndex: 0}};
let accord = {checked: true, required: true}, obsolete = {hidden: true};
let bloc = {dataset: {dgApres: '123'}, querySelector: (s) => s.includes('obsolete') ? obsolete : accord};
global.document = {getElementById: (id) => champs[id], querySelector: () => bloc};
''' + code + '''
const sorties = {}, aides = {};
for (const [cle,loyer,mois,regime,zt] of %s) {
  champs.loyer.value=loyer; champs.nbmois.value=mois;
  champs.select_bien.options=[{dataset:{regime:regime,zoneTendue:zt}}];
  calcDG(); sorties[cle] = champs.dg.value; aides[cle] = champs['dg-proposition-aide'].textContent;
}
console.log(JSON.stringify({sorties, aides, accord, obsolete}));
''' % json.dumps([[c[0], *c[1]] for c in (cas or CAS_APERCU_JS)], ensure_ascii=False), encoding='utf-8')
    result = subprocess.run(['node', str(script)], check=True, capture_output=True, text=True, encoding='utf-8')
    return json.loads(result.stdout)

CAS_APERCU_JS = [
    ('vide_2_mois_zone_tendue', ('751.23', '2', 'Vide', '1'), ''),
    ('vide_1_mois_pile', ('751.23', '1', 'Vide', '1'), '751.23'),
    ('meuble_3_mois_au_dela', ('751.23', '3', 'Meublé', '0'), ''),
    ('mobilite_1_mois_au_dela', ('751.23', '1', 'Mobilité', '0'), ''),
    ('regime_inconnu_sans_plafond', ('751.23', '3', 'Autre', '0'), '2253.69'),
    ('meuble_2_mois', ('751.23', '2', 'Meublé', '0'), '1502.46'),
    ('zero_mois', ('751.23', '0', 'Vide', '0'), '0.00'),
    ('mois_vide_reste_inconnu', ('751.23', '', 'Vide', '0'), ''),
    ('demi_mois_arrondi_half_up', ('751.25', '0.5', 'Meublé', '0'), '375.63'),
]

@pytest.mark.parametrize('cle,attendu', [(c[0], c[2]) for c in CAS_APERCU_JS], ids=[c[0] for c in CAS_APERCU_JS])
def test_javascript_apercu_aligne_sur_le_serveur(tmp_path, cle, attendu):
    """Documentation retirée de la version publique."""
    assert _executer_apercu_js(tmp_path)['sorties'][cle] == attendu

def test_javascript_apercu_dit_au_dela_du_plafond_legal_au_lieu_d_un_montant(tmp_path):
    """Documentation retirée de la version publique."""
    aides = _executer_apercu_js(tmp_path)['aides']
    for cle in ('vide_2_mois_zone_tendue', 'meuble_3_mois_au_dela', 'mobilite_1_mois_au_dela'):
        assert 'plafond légal' in aides[cle], cle
    assert 'maximum 1 mois' in aides['vide_2_mois_zone_tendue']
    assert 'maximum 2 mois' in aides['meuble_3_mois_au_dela']
    assert 'maximum 0 mois' in aides['mobilite_1_mois_au_dela']
    for cle in ('vide_1_mois_pile', 'meuble_2_mois', 'zero_mois', 'regime_inconnu_sans_plafond'):
        assert 'plafond légal' not in aides[cle], cle

def test_javascript_apercu_refuse_exactement_ce_que_refuse_le_serveur(tmp_path):
    """Documentation retirée de la version publique."""
    from services.depot_garantie import calculer_depot
    regimes = ['Vide', 'Nu', 'Non meublé', 'Meublé', 'Meuble', 'Mobilité', 'Autre']
    mois = ['0', '0.5', '1', '1.5', '2', '2.5', '3']
    cas = [(f'{r}|{m}', ('751.23', m, r, '0'), '') for r in regimes for m in mois]
    sorties = _executer_apercu_js(tmp_path, cas)['sorties']
    for cle, (loyer, m, r, _zt), _ in cas:
        try:
            calculer_depot(m, 75123, r)
            refuse_serveur = False
        except ValueError:
            refuse_serveur = True
        assert (sorties[cle] == '') == refuse_serveur, (cle, sorties[cle], refuse_serveur)
        if not refuse_serveur:
            assert sorties[cle] == f'{calculer_depot(m, 75123, r)[1] / 100:.2f}', cle

def test_javascript_apercu_aligne_et_accord_change_invalide(tmp_path):
    parsed = _executer_apercu_js(tmp_path)
    assert parsed['accord'] == {'checked': False, 'required': False}
    assert parsed['obsolete']['hidden'] is False
