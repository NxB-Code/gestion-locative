"""Documentation retirée de la version publique."""
import io
import re
import sqlite3

import pytest
from bs4 import BeautifulSoup

from tests.test_arborescence_formulaire_bien_g3 import FormesHTML5

SOC1, SOC2 = 'S1G1', 'S2G1'
MESSAGE = 'Ce locataire a déjà des loyers enregistrés sur le bien'
SUITE = 'Changer de bien déplacerait ces loyers'
TRACE = 'Bien affecté modifié'

BIENS = [('B1', SOC1), ('B1BIS', SOC1), ('B1TER', SOC1), ('B2', SOC2), ('B3', SOC1), ('BL3', SOC1), ('BL4', SOC1)]
LOCATAIRES = [
    ('L1', 'B1', ('2025-03', 'Soldé', 0)),
    ('L2', 'B1BIS', ('2026-05', 'En attente', 0)),
    ('L3', 'BL3', ('2026-02', 'Soldé', 1)),
    ('L4', 'BL4', None),
    ('L5', '', ('2025-06', 'Soldé', 0)),
    ('L6', 'B1TER', ('2025-04', 'Soldé', 0)),
]
LOYER, CHARGES = 60000, 5000

def _sql(db, requete, params=()):
    with sqlite3.connect(db) as c:
        return c.execute(requete, params).fetchall()

@pytest.fixture
def g1(db_test, app_test, monkeypatch, tmp_path):
    import routes.locataires as routes_locataires
    upload = tmp_path / 'uploads'
    upload.mkdir()
    monkeypatch.setattr(routes_locataires, 'UPLOAD_DIR', str(upload))
    with sqlite3.connect(db_test) as c:
        for soc in (SOC1, SOC2):
            c.execute("INSERT INTO societes(id_societe, nom_societe, regime_fiscal, archive) VALUES (?,?, 'IR', 0)",
                      (soc, f'SCI {soc}'))
        for bien, soc in BIENS:
            c.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,dpe_classe,surface_m2,regime_location,archive) "
                      "VALUES (?,?,?,'D',50,'Vide',0)", (bien, soc, f'{bien[1:]} rue du Test'))
        for id_loc, bien, flux in LOCATAIRES:
            c.execute("""INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,statut_locataire,
                         date_entree_bail,date_expiration_bail,renouvellement_tacite,loyer_hc_bail,loyer_hc_indexe,
                         charges_bail,charges_actuelles,periodicite_revision)
                         VALUES (?,?,?,'Actif','2024-09-01','2030-09-01',1,?,?,?,?,'Annuelle')""",
                      (id_loc, f'Fictif {id_loc}', bien, LOYER, LOYER, CHARGES, CHARGES))
            if flux:
                mois, statut, archive = flux
                paye = LOYER + CHARGES if statut == 'Soldé' else 0
                c.execute("""INSERT INTO flux_financiers(id_transaction,mois_facturation,id_locataire,loyer_hc_appele,
                             charges_appelees,total_appele,total_encaisse_reel,date_encaissement,statut_paiement,archive)
                             VALUES (?,?,?,?,?,?,?,?,?,?)""",
                          (f'F-{id_loc}', mois, id_loc, LOYER, CHARGES, LOYER + CHARGES, paye,
                           f'{mois}-05' if paye else '', statut, archive))
    app_test.db_path = db_test
    return app_test

def _formulaire(client, id_loc):
    """Documentation retirée de la version publique."""
    html = client.get(f'/locataires/{id_loc}/modifier').get_data(as_text=True)
    dom = FormesHTML5(html)
    principal = dom.owner(next(el for el in dom.root.iter('input') if el.get('name') == 'id_locataire'))
    data = dom.data(principal)
    for el in dom.controles(principal):
        if el.tag == 'input' and el.get('type') == 'date' and el.get('name') in data \
                and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', data[el.get('name')]):
            data[el.get('name')] = ''
    return data

def _poster(client, id_loc, **modifs):
    data = {**_formulaire(client, id_loc), **modifs}
    return client.post(f'/locataires/{id_loc}/modifier', data=data, follow_redirects=False)

def _bien(db, id_loc):
    return _sql(db, 'SELECT id_bien_affecte FROM locataires WHERE id_locataire=?', (id_loc,))[0][0]

def _journal(db):
    return _sql(db, 'SELECT id_action,type_action,entite_type,entite_id,description,detail_avant,detail_apres '
                    'FROM journal_audit ORDER BY id_action')

def _traces(db, id_loc):
    return [r for r in _journal(db) if r[3] == id_loc and r[4] == TRACE]

def _texte(reponse):
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').get_text(' ', strip=True)

def _ligne_211(societe):
    from db.fiscal.moteur_ir import calculer_ir
    return calculer_ir(societe, 2025)['lignes']['211']

def test_semis_la_211_de_s1_est_non_nulle_et_celle_de_s2_nulle(g1):
    assert _ligne_211(SOC1) == 2 * LOYER
    assert _ligne_211(SOC2) == 0

def test_semis_les_flux_attendus(g1):
    flux = {r[0]: r[1:] for r in _sql(g1.db_path, 'SELECT id_locataire, statut_paiement, archive FROM flux_financiers')}
    assert flux == {'L1': ('Soldé', 0), 'L2': ('En attente', 0), 'L3': ('Soldé', 1), 'L5': ('Soldé', 0), 'L6': ('Soldé', 0)}
    assert _bien(g1.db_path, 'L5') == ''

def test_v1_refus_rien_ne_bouge_et_le_bien_stocke_reste_selectionne(g1):
    db = g1.db_path
    avant = (_ligne_211(SOC1), _ligne_211(SOC2), _journal(db))
    assert avant[0] > 0
    reponse = _poster(g1, 'L1', id_bien_affecte='B2')
    assert reponse.status_code == 200
    assert _bien(db, 'L1') == 'B1'
    assert (_ligne_211(SOC1), _ligne_211(SOC2), _journal(db)) == avant
    texte = _texte(reponse)
    assert MESSAGE in texte and SUITE in texte
    assert 'B1 — 1 rue du Test' in texte
    page = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')
    selectionnees = [o.get('value') for o in page.find('select', {'name': 'id_bien_affecte'}).find_all('option')
                     if o.has_attr('selected')]
    assert selectionnees == ['B1']

def test_v1_le_message_est_un_message_de_danger(g1):
    reponse = _poster(g1, 'L1', id_bien_affecte='B2')
    page = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')
    alertes = [a.get_text(' ', strip=True) for a in page.select('.alert-danger')]
    assert any(MESSAGE in a for a in alertes)

def test_v1_un_second_envoi_de_la_page_refusee_n_ecrit_rien_non_plus(g1):
    """Documentation retirée de la version publique."""
    db = g1.db_path
    _poster(g1, 'L1', id_bien_affecte='B2')
    reponse = _poster(g1, 'L1')
    assert reponse.status_code == 302
    assert _bien(db, 'L1') == 'B1'

def test_v2_flux_en_attente_seul_refus(g1):
    db = g1.db_path
    avant = _journal(db)
    reponse = _poster(g1, 'L2', id_bien_affecte='B2')
    assert reponse.status_code == 200 and MESSAGE in _texte(reponse)
    assert _bien(db, 'L2') == 'B1BIS'
    assert _journal(db) == avant

def test_v3_flux_archive_seul_changement_permis_et_trace(g1):
    db = g1.db_path
    reponse = _poster(g1, 'L3', id_bien_affecte='B3')
    assert reponse.status_code == 302
    assert _bien(db, 'L3') == 'B3'
    traces = _traces(db, 'L3')
    assert len(traces) == 1
    assert traces[0][1:3] == ('modification', 'locataire')
    assert (traces[0][5], traces[0][6]) == ('id_bien_affecte=BL3', 'id_bien_affecte=B3')

def test_v4_sans_flux_changement_permis_ecrit_et_trace(g1):
    db = g1.db_path
    assert _bien(db, 'L4') == 'BL4'
    reponse = _poster(g1, 'L4', id_bien_affecte='B3')
    assert reponse.status_code == 302
    assert _bien(db, 'L4') == 'B3'
    traces = _traces(db, 'L4')
    assert [(t[5], t[6]) for t in traces] == [('id_bien_affecte=BL4', 'id_bien_affecte=B3')]

    assert [r[4] for r in _journal(db) if r[3] == 'L4'].count('Locataire modifié') == 1

def test_v5_locataire_sans_bien_rattache_malgre_un_flux_solde(g1):
    db = g1.db_path
    reponse = _poster(g1, 'L5', id_bien_affecte='B3')
    assert reponse.status_code == 302
    assert _bien(db, 'L5') == 'B3'
    traces = _traces(db, 'L5')
    assert [(t[5], t[6]) for t in traces] == [('id_bien_affecte=', 'id_bien_affecte=B3')]

def test_v6_vider_le_bien_refuse_avec_le_message_de_la_garde(g1):
    db = g1.db_path
    avant = _journal(db)
    reponse = _poster(g1, 'L1', id_bien_affecte='')
    assert reponse.status_code == 200
    assert MESSAGE in _texte(reponse)
    assert _bien(db, 'L1') == 'B1'
    assert _journal(db) == avant

def test_v6_un_bien_poste_avec_des_espaces_est_compare_sans_les_espaces(g1):
    """Documentation retirée de la version publique."""
    db = g1.db_path
    reponse = _poster(g1, 'L1', id_bien_affecte=' B1 ', telephone='0611223344')
    assert reponse.status_code == 302
    assert _bien(db, 'L1') == 'B1'
    assert _sql(db, "SELECT telephone FROM locataires WHERE id_locataire='L1'") == [('0611223344',)]
    assert _traces(db, 'L1') == []

def test_v6_un_autre_bien_poste_avec_des_espaces_est_refuse(g1):
    db = g1.db_path
    reponse = _poster(g1, 'L1', id_bien_affecte=' B2 ')
    assert reponse.status_code == 200 and MESSAGE in _texte(reponse)
    assert _bien(db, 'L1') == 'B1'

def test_v7_telephone_seul_enregistre_sans_trace_de_bien(g1):
    db = g1.db_path
    reponse = _poster(g1, 'L6', telephone='0612345678')
    assert reponse.status_code == 302
    assert _sql(db, "SELECT telephone, id_bien_affecte FROM locataires WHERE id_locataire='L6'") == [('0612345678', 'B1TER')]
    assert _traces(db, 'L6') == []
    assert [r[4] for r in _journal(db) if r[3] == 'L6'] == ['Locataire modifié']

def test_v8_refus_avec_un_document_joint_aucun_document_enregistre(g1, tmp_path):
    db = g1.db_path
    avant = (_sql(db, 'SELECT COUNT(*) FROM documents'), _sql(db, 'SELECT COUNT(*) FROM document_locataires'),
             _sql(db, 'SELECT COUNT(*) FROM provenance_champs') if _table(db, 'provenance_champs') else None)
    data = {**_formulaire(g1, 'L1'), 'id_bien_affecte': 'B2', 'loyer_hc_bail': '700,00',
            'doc_bail': (io.BytesIO(b'%PDF-1.4\n%fake bail G1\n%%EOF'), 'Bail_G1.pdf')}
    reponse = g1.post('/locataires/L1/modifier', data=data, content_type='multipart/form-data')
    assert reponse.status_code == 200 and MESSAGE in _texte(reponse)
    assert _bien(db, 'L1') == 'B1'
    assert _sql(db, "SELECT loyer_hc_bail FROM locataires WHERE id_locataire='L1'") == [(LOYER,)]
    apres = (_sql(db, 'SELECT COUNT(*) FROM documents'), _sql(db, 'SELECT COUNT(*) FROM document_locataires'),
             _sql(db, 'SELECT COUNT(*) FROM provenance_champs') if _table(db, 'provenance_champs') else None)
    assert apres == avant
    assert not list((tmp_path / 'uploads').rglob('*.pdf'))

def _table(db, nom):
    return bool(_sql(db, "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nom,)))

def test_v8_temoin_le_meme_document_est_enregistre_quand_le_bien_ne_change_pas(g1, tmp_path):
    """Documentation retirée de la version publique."""
    db = g1.db_path
    data = {**_formulaire(g1, 'L1'),
            'doc_bail': (io.BytesIO(b'%PDF-1.4\n%fake bail G1\n%%EOF'), 'Bail_G1.pdf')}
    g1.post('/locataires/L1/modifier', data=data, content_type='multipart/form-data')
    assert _sql(db, "SELECT COUNT(*) FROM documents WHERE nom_fichier='Bail_G1.pdf'") == [(1,)]
    assert list((tmp_path / 'uploads').rglob('*.pdf'))

def test_voisin_un_locataire_sorti_ne_change_toujours_pas_de_bien(g1):
    db = g1.db_path
    with sqlite3.connect(db) as c:
        c.execute("UPDATE locataires SET statut_locataire='Sorti' WHERE id_locataire='L4'")
    reponse = _poster(g1, 'L4', id_bien_affecte='B3')
    assert reponse.status_code == 200
    assert _bien(db, 'L4') == 'BL4'
    assert 'Ce locataire est sorti' in _texte(reponse)
    assert _traces(db, 'L4') == []

def test_v9_documents_en_echec_apres_l_update_la_trace_existe_deja(g1, monkeypatch):
    import routes.locataires as routes_locataires
    db = g1.db_path

    def echec(*args, **kwargs):
        raise sqlite3.OperationalError('disk I/O error (simule)')

    monkeypatch.setattr(routes_locataires, '_sauvegarder_documents_locataire', echec)
    data = {**_formulaire(g1, 'L4'), 'id_bien_affecte': 'B3'}
    try:
        reponse = g1.post('/locataires/L4/modifier', data=data)
    except sqlite3.OperationalError:
        reponse = None
    assert reponse is None or reponse.status_code != 302
    assert _bien(db, 'L4') == 'B3'
    traces = _traces(db, 'L4')
    assert [(t[5], t[6]) for t in traces] == [('id_bien_affecte=BL4', 'id_bien_affecte=B3')]

def _semer_l7_sur_bien_fantome(db):
    with sqlite3.connect(db) as c:
        c.execute('PRAGMA foreign_keys=OFF')
        c.execute("""INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,statut_locataire,
                     date_entree_bail,date_expiration_bail,renouvellement_tacite,loyer_hc_bail,loyer_hc_indexe,
                     charges_bail,charges_actuelles,periodicite_revision)
                     VALUES ('L7','Fictif L7','BFANTOME','Actif','2024-09-01','2030-09-01',1,?,?,?,?,'Annuelle')""",
                  (LOYER, LOYER, CHARGES, CHARGES))
        c.execute("""INSERT INTO flux_financiers(id_transaction,mois_facturation,id_locataire,loyer_hc_appele,
                     charges_appelees,total_appele,total_encaisse_reel,date_encaissement,statut_paiement,archive)
                     VALUES ('F-L7','2025-07','L7',?,?,?,?,'2025-07-05','Soldé',0)""",
                  (LOYER, CHARGES, LOYER + CHARGES, LOYER + CHARGES))

def test_v10_bien_stocke_inexistant_changement_permis_et_trace(g1):
    db = g1.db_path
    _semer_l7_sur_bien_fantome(db)
    assert _sql(db, "SELECT COUNT(*) FROM biens WHERE id_bien='BFANTOME'") == [(0,)]
    assert _sql(db, "SELECT COUNT(*) FROM flux_financiers WHERE id_locataire='L7' AND COALESCE(archive,0)=0") == [(1,)]
    reponse = _poster(g1, 'L7', id_bien_affecte='B3')
    assert reponse.status_code == 302
    assert _bien(db, 'L7') == 'B3'
    traces = _traces(db, 'L7')
    assert [(t[5], t[6]) for t in traces] == [('id_bien_affecte=BFANTOME', 'id_bien_affecte=B3')]

def test_v10_temoin_un_bien_stocke_existant_reste_refuse(g1):
    db = g1.db_path
    _semer_l7_sur_bien_fantome(db)
    reponse = _poster(g1, 'L1', id_bien_affecte='B3')
    assert reponse.status_code == 200 and MESSAGE in _texte(reponse)
    assert _bien(db, 'L1') == 'B1'
