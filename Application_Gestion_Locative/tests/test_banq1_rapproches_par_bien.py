"""Documentation retirée de la version publique."""
import io
import re
import sqlite3

from bs4 import BeautifulSoup

SOC, BIEN, LOC = 'SOC-BANQ1', 'BIEN-BANQ1', 'LOC-BANQ1'
LOYER_HC, CHARGES = 63517, 4829
URL_BIEN = f'/comptabilite?onglet=par-bien&id_bien={BIEN}&annee=2026'

def _sql(db, sql, params=()):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    lignes = [dict(r) for r in conn.execute(sql, params)]
    conn.commit()
    conn.close()
    return lignes

def _semis(db):
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES (?, 'SCI Banq Un', 0)", (SOC,))
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base, charges_base) "
                 "VALUES (?, ?, '3 rue Fictive', 40.0, ?, ?)", (BIEN, SOC, LOYER_HC, CHARGES))
    conn.execute(
        """INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, email_contact, consentement_email,
               periodicite_quittance, statut_locataire, date_entree_bail, date_expiration_bail, loyer_hc_bail,
               charges_bail, depot_garantie, loyer_hc_indexe)
           VALUES (?, ?, 'M. B.Q.', 'bq@example.test', 1, 'Mensuelle', 'Actif', '2026-01-01', '2028-12-31', ?, ?, ?, ?)""",
        (LOC, BIEN, LOYER_HC, CHARGES, LOYER_HC, LOYER_HC))
    conn.commit()
    conn.close()

def _flux(db, mois):
    return _sql(db, "SELECT id_transaction, total_appele, rapproche FROM flux_financiers "
                    "WHERE id_locataire = ? AND mois_facturation = ?", (LOC, mois))[0]

def _importer(app, db, mois, jour='06'):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_flux_mensuels
    generer_flux_mensuels(mois)
    flux = _flux(db, mois)
    montant = flux['total_appele']
    r = app.post(f"/flux/{flux['id_transaction']}/marquer_paye", data={'date_encaissement': f'{mois}-{jour}'})
    assert r.status_code == 302
    app.get(r.headers['Location'])
    csv = f"Date;Libelle;Montant\n{jour}/{mois[5:]}/{mois[:4]};VIR FICTIF {mois};{montant / 100:.2f}\n".replace('.', ',')
    r = app.post('/rapprochement/upload', data={'id_societe': SOC, 'fichier': (io.BytesIO(csv.encode('utf-8')), 'r.csv')},
                 content_type='multipart/form-data')
    assert r.status_code in (200, 302)
    if r.status_code == 302:
        app.get(r.headers['Location'])
    return montant

def _bloc(app):
    """Documentation retirée de la version publique."""
    soup = BeautifulSoup(app.get(URL_BIEN).get_data(as_text=True), 'html.parser')
    carte = next(c for c in soup.select('div.card')
                 if c.select_one('.card-header strong') and 'Loyers' in c.select_one('.card-header strong').get_text())
    colonnes = carte.select('div.row.g-2 > div.col-md-6')
    if not colonnes:
        return None, None, carte.get_text(' ', strip=True)

    def mois(col):
        return sorted(tr.select_one('td').get_text(strip=True) for tr in col.select('tbody tr'))

    def badge(col):
        return int(col.select_one('h6 .badge').get_text(strip=True))

    rapproches, non_rapproches = colonnes
    assert badge(rapproches) == len(mois(rapproches)) and badge(non_rapproches) == len(mois(non_rapproches))
    return mois(rapproches), mois(non_rapproches), carte.get_text(' ', strip=True)

def _table_rapprochements_vide(db):
    """Documentation retirée de la version publique."""
    return not _sql(db, "SELECT 1 FROM rapprochements WHERE type_flux = 'flux_loyer' AND id_flux LIKE ?", (f'%{LOC}%',))

def test_import_du_releve_rapproche_automatiquement_et_la_page_du_bien_le_dit(db_test, app_test):
    _semis(db_test)
    for mois in ('2026-01', '2026-02', '2026-03'):
        _importer(app_test, db_test, mois)
        assert _flux(db_test, mois)['rapproche'] == 1
    assert _table_rapprochements_vide(db_test)
    rapproches, non_rapproches, _ = _bloc(app_test)
    assert rapproches == ['2026-01', '2026-02', '2026-03']
    assert non_rapproches == []

def test_un_loyer_non_rapproche_reste_dans_non_rapproches(db_test, app_test):
    from db.loyers import generer_flux_mensuels
    _semis(db_test)
    _importer(app_test, db_test, '2026-01')
    generer_flux_mensuels('2026-02')
    rapproches, non_rapproches, _ = _bloc(app_test)
    assert rapproches == ['2026-01']
    assert non_rapproches == ['2026-02']

def test_rapprocher_a_la_main_puis_annuler_par_la_fiche(db_test, app_test):
    from db.loyers import generer_flux_mensuels
    _semis(db_test)
    generer_flux_mensuels('2026-01')
    flux = _flux(db_test, '2026-01')

    _sql(db_test, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, statut, "
                  "id_transaction, id_transaction_matched) VALUES ('BK-BANQ1', ?, '2026-01-07', 'VIR FICTIF', ?, 'credit', "
                  "'Non rapproché', '', '')", (SOC, flux['total_appele']))
    assert _bloc(app_test)[:2] == ([], ['2026-01'])
    r = app_test.post('/rapprochement/BK-BANQ1/matcher', data={'id_transaction': flux['id_transaction']})
    assert r.status_code == 302
    app_test.get(r.headers['Location'])
    assert _flux(db_test, '2026-01')['rapproche'] == 1
    assert _bloc(app_test)[:2] == (['2026-01'], [])

    soup = BeautifulSoup(app_test.get(f"/flux/{flux['id_transaction']}/modifier").get_data(as_text=True), 'html.parser')
    form = soup.select_one('form#flux-annuler-rapprochement')
    assert form is not None
    r = app_test.post(form['action'], data={i['name']: i.get('value', '') for i in form.select('input[name]')})
    assert r.status_code == 302
    app_test.get(r.headers['Location'])
    assert _flux(db_test, '2026-01')['rapproche'] == 0
    assert _bloc(app_test)[:2] == ([], ['2026-01'])

def test_une_ligne_de_la_table_rapprochements_compte_toujours(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_flux_mensuels
    _semis(db_test)
    generer_flux_mensuels('2026-01')
    flux = _flux(db_test, '2026-01')
    assert flux['rapproche'] == 0
    _sql(db_test, "INSERT INTO rapprochements (type_origine, id_origine, type_flux, id_flux, montant_centimes, statut) "
                  "VALUES ('releve', 'X-BANQ1', 'flux_loyer', ?, ?, 'valide')", (flux['id_transaction'], flux['total_appele']))
    assert _bloc(app_test)[:2] == (['2026-01'], [])

def _lecture_en_erreur(monkeypatch, motif):
    import services.comptabilite_controle as module
    vraie = module.fetchall

    def fausse(sql, *args, **kwargs):
        if re.search(motif, sql):
            raise sqlite3.OperationalError('lecture impossible (essai)')
        return vraie(sql, *args, **kwargs)
    monkeypatch.setattr(module, 'fetchall', fausse)

def test_erreur_de_lecture_des_rapprochements_dit_a_verifier(db_test, app_test, monkeypatch):
    _semis(db_test)
    _importer(app_test, db_test, '2026-01')
    _lecture_en_erreur(monkeypatch, r'FROM rapprochements\s')
    rapproches, non_rapproches, texte = _bloc(app_test)
    assert (rapproches, non_rapproches) == (None, None)
    assert 'Rapprochement illisible : à vérifier.' in texte
    assert 'Aucun flux rapproché' not in texte

def test_erreur_de_lecture_des_loyers_dit_a_verifier(db_test, app_test, monkeypatch):
    _semis(db_test)
    _importer(app_test, db_test, '2026-01')
    _lecture_en_erreur(monkeypatch, r'f\.numero_quittance, f\.rapproche')
    rapproches, non_rapproches, texte = _bloc(app_test)
    assert (rapproches, non_rapproches) == (None, None)
    assert 'Rapprochement illisible : à vérifier.' in texte
