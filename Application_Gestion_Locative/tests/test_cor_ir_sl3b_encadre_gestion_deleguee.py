"""Documentation retirée de la version publique."""
import sqlite3

import pytest
from flask import Flask

from db.fiscal.moteur_ir import resultat_ir
from routes import fiscal

SOC = 'SCI-SL3B-GD'
ANNEE = 2026

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, params)
        conn.commit()
    finally:
        conn.close()

def _societe(db, regime='IR', id_soc=SOC):
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, siren, archive, regime_fiscal_2026) "
             "VALUES (?, 'SCI fictive', ?, 'SCI', '000000000', 0, ?)",
         (id_soc, regime, '2072-IR' if regime == 'IR' else None))
    _sql(db, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut, numero_fiscal) "
             "VALUES (?, ?, 'Associé Unique', 100.0, 'Actif', '1111111111111')", ('ASSO-' + id_soc, id_soc))

def _bien_gere(db, id_bien='B-GD', id_soc=SOC, archive=0, garanti=0, commission=0):
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, usage_bien, "
             "type_lot, archive, gestion_deleguee, gestionnaire_nom, gestionnaire_loyer_garanti, gestionnaire_commission_pct) "
             "VALUES (?, ?, '1 rue fictive', 50000, 5000, 40.0, 'habitation_nu', 'Appartement', ?, 1, 'Agence fictive', ?, ?)",
         (id_bien, id_soc, archive, garanti, commission))
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, "
             "loyer_hc_bail, charges_bail, archive) VALUES (?, 'Locataire fictif', ?, '2025-01-01', 'Actif', 50000, 0, 0)",
         ('L-' + id_bien, id_bien))

def _versement(db, id_bien='B-GD'):
    _sql(db, "INSERT INTO versements_gestionnaire (id_versement, id_bien, date_versement, periode_debut, periode_fin, "
             "loyer_brut_encaisse, honoraires_gestionnaire, autres_retenues, montant_net_recu, gestionnaire_nom, date_import) "
             "VALUES ('V-1', ?, '2026-04-05', '2026-03-01', '2026-03-31', 80000, 8000, 10000, 92000, 'Agence fictive', "
             "'2026-04-05T10:00:00')", (id_bien,))

def _kwargs_fiscal(monkeypatch, societe=SOC, annee=ANNEE):
    app = Flask(__name__)
    app.secret_key = 'cle-test-sl3b'
    app.register_blueprint(fiscal.bp)
    capture = {}

    def faux_rendu(nom, **kwargs):
        capture.update(kwargs)
        return ''

    monkeypatch.setattr(fiscal, 'render_template', faux_rendu)
    with app.test_request_context(f'/fiscal?societe={societe}&annee={annee}'):
        fiscal.fiscal_synthese()
    return capture

def test_cas_a_loyers_et_retenues_du_moteur(db_test, monkeypatch):
    _societe(db_test)
    _bien_gere(db_test)
    _versement(db_test)
    moteur = resultat_ir(SOC, ANNEE)
    assert moteur['lignes']['211'] == 110000 and moteur['lignes']['221'] == 8000
    gd = _kwargs_fiscal(monkeypatch)['gestion_deleguee_fiscal']
    assert gd['source'] == 'reel' and gd['nb_versements'] == 1
    assert gd['total_loyers_garantis'] == moteur['lignes']['211'] == 110000
    assert gd['total_commissions'] == 18000
    assert gd['autres_retenues'] == 10000
    assert gd['total_net_recu'] == 92000

def test_cas_a_la_page_ir_ne_montre_pas_l_encadre(app_test, db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien_gere(db_test)
    _versement(db_test)
    r = app_test.get(f'/fiscal?societe={SOC}&annee={ANNEE}')
    assert r.status_code == 200 and 'Détail gestion déléguée' not in r.get_data(as_text=True)

def test_lmnp_la_page_dit_les_versements_lus_directement(app_test, db_test):
    _societe(db_test, regime='LMNP', id_soc='LMNP-SL3B')
    _bien_gere(db_test, id_bien='B-LM', id_soc='LMNP-SL3B')
    _versement(db_test, id_bien='B-LM')
    html = app_test.get('/fiscal?societe=LMNP-SL3B&annee=2026').get_data(as_text=True)
    assert 'Réel (versements saisis)' in html and 'loyers bruts encaissés' in html
    assert 'recettes comptées dans la 2072' not in html and 'à détailler' not in html

def test_cas_b_bien_archive_meme_chiffres(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien_gere(db_test, archive=1)
    _versement(db_test)
    gd = _kwargs_fiscal(monkeypatch)['gestion_deleguee_fiscal']
    assert gd is not None
    assert gd['source'] == 'reel' and gd['total_loyers_garantis'] == 110000 and gd['total_commissions'] == 18000

def test_cas_c_aucun_versement_pas_d_estimation(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien_gere(db_test, garanti=70000, commission=8)
    assert resultat_ir(SOC, ANNEE)['lignes']['211'] == 0
    gd = _kwargs_fiscal(monkeypatch)['gestion_deleguee_fiscal']
    assert gd['source'] == 'aucun' and gd['nb_versements'] == 0
    assert gd['total_loyers_garantis'] == 0 and gd['total_commissions'] == 0 and gd['total_net_recu'] == 0

def test_versement_d_une_autre_annee_est_comme_aucun(db_test, monkeypatch):
    _societe(db_test)
    _bien_gere(db_test, garanti=70000, commission=8)
    _versement(db_test)
    _sql(db_test, "UPDATE versements_gestionnaire SET date_versement = '2025-04-05', periode_debut = '2025-03-01', "
                  "periode_fin = '2025-03-31'")
    gd = _kwargs_fiscal(monkeypatch)['gestion_deleguee_fiscal']
    assert gd['source'] == 'aucun' and gd['total_loyers_garantis'] == 0

def test_lmnp_garde_la_lecture_directe(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _societe(db_test, regime='LMNP', id_soc='LMNP-SL3B')
    _bien_gere(db_test, id_bien='B-LM', id_soc='LMNP-SL3B')
    _versement(db_test, id_bien='B-LM')
    gd = _kwargs_fiscal(monkeypatch, societe='LMNP-SL3B')['gestion_deleguee_fiscal']
    assert gd['moteur'] is False
    assert gd['total_loyers_garantis'] == 80000 and gd['total_commissions'] == 18000 and gd['total_net_recu'] == 92000

def test_le_gabarit_ne_porte_plus_les_phrases_propres_a_l_ir():
    """Documentation retirée de la version publique."""
    import os
    chemin = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'templates', 'fiscal_synthese.html')
    with open(chemin, encoding='utf-8') as f:
        gabarit = f.read()
    for phrase in ('la 2072 compte 0,00', 'recettes comptées dans la 2072', 'de retenues du gestionnaire à détailler',
                   'fiscal-synthese-gestion-deleguee-a-detailler', 'gestion_deleguee_fiscal.moteur'):
        assert phrase not in gabarit, phrase
    assert 'Aucun versement saisi en {{ annee }}.' in gabarit and '(loyers bruts encaissés)' in gabarit

def test_lmnp_aucun_versement_la_page_le_dit_sans_estimation(app_test, db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test, regime='LMNP', id_soc='LMNP-SL3B')
    _bien_gere(db_test, id_bien='B-LM', id_soc='LMNP-SL3B', garanti=70000, commission=8)
    r = app_test.get('/fiscal?societe=LMNP-SL3B&annee=2026')
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert 'Aucun versement saisi en 2026.' in html and 'Aucun versement saisi</span>' in html
    assert 'Estimation (champs fixes' not in html
    assert '8 400' not in html.replace(chr(0x202f), ' ').replace(chr(0xa0), ' ').replace('&nbsp;', ' ')
