"""Documentation retirée de la version publique."""
import re
import sqlite3

from flask import Flask

from helpers import montant_fr
from routes import fiscal

SOC = 'NP-SL3B'
ANNEE = 2026

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, params)
        conn.commit()
    finally:
        conn.close()

def _semer(db, interets=True):
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, archive) "
             "VALUES (?, 'Entité fictive en nom propre', 'IR', 'Nom propre', 0)", (SOC,))
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, usage_bien, "
             "type_lot, archive) VALUES ('LOG', ?, '1 rue du Log', 100000, 0, 40.0, 'habitation_nu', 'Appartement', 0)", (SOC,))
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, "
             "loyer_hc_bail, charges_bail, archive) VALUES ('L-LOG', 'Locataire fictif', 'LOG', '2025-01-01', 'Actif', 100000, 0, 0)")
    for m in range(1, 13):
        _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
                 "total_appele, total_encaisse_reel, date_encaissement, statut_paiement, archive) "
                 "VALUES (?, ?, 'L-LOG', 100000, 0, 100000, 100000, ?, 'Soldé', 0)",
             (f'F-{m:02d}', f'2026-{m:02d}', f'2026-{m:02d}-05'))
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, archive) "
             "VALUES ('D-TF', '2026-10-15', 'Taxe foncière', 'Taxe foncière', 200000, ?, 'LOG', 0, 0)", (SOC,))
    if interets:
        _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, "
                 "archive) VALUES ('D-INT', '2026-06-30', 'Intérêts d''emprunt', 'Intérêts', 300000, ?, 'LOG', 0, 0)", (SOC,))

def _kwargs(monkeypatch):
    app = Flask(__name__)
    app.secret_key = 'cle-test-sl3b'
    app.register_blueprint(fiscal.bp)
    capture = {}
    monkeypatch.setattr(fiscal, 'render_template', lambda nom, **kw: capture.update(kw) or '')
    with app.test_request_context(f'/fiscal?societe={SOC}&annee={ANNEE}'):
        fiscal.fiscal_synthese()
    return capture

def test_charges_deduites_240_plus_250(db_test, monkeypatch):
    _semer(db_test)
    k = _kwargs(monkeypatch)
    s, ri = k['synthese_2044'], k['regime_info']
    assert s['loyers_bruts'] == 1200000 and s['total_charges'] == 202000
    assert s['lignes']['250']['montant'] == 300000 and s['revenu_net'] == 698000
    assert ri['regime_optimal'] == 'réel' and ri['imposable_reel'] == 698000
    assert ri['charges_deduites'] == 502000
    assert s['loyers_bruts'] - ri['charges_deduites'] == ri['imposable_reel']

def test_la_page_affiche_5020(app_test, db_test):
    _semer(db_test)
    html = app_test.get(f'/fiscal?societe={SOC}&annee={ANNEE}').get_data(as_text=True)
    texte = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html)).replace(' ', ' ').replace('\xa0', ' ')
    attendu = str(montant_fr(502000)).replace(' ', ' ').replace('\xa0', ' ')
    assert f'Charges déduites : {attendu}' in texte
    assert f'Charges déduites : {str(montant_fr(202000)).replace(chr(0x202f), " ").replace(chr(0xa0), " ")}' not in texte

def test_sans_emprunt_charges_inchangees(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test, interets=False)
    ri = _kwargs(monkeypatch)['regime_info']
    assert ri['charges_deduites'] == 202000 and ri['imposable_reel'] == 998000
