"""Documentation retirée de la version publique."""
import sqlite3

from db.constats_charges import carte_constats, enregistrer_constat, lire_225, proposer_depart
from db.core import get_db_context

SOC = 'SCI-SL3B-C7'
ANNEE = 2026
TEXTE = "Provisions perçues par l'agence : reprenez son décompte de sortie."

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, params)
        conn.commit()
    finally:
        conn.close()

def _societe(db):
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, siren, archive, regime_fiscal_2026) "
             "VALUES (?, 'SCI fictive', 'IR', 'SCI', '000000000', 0, '2072-IR')", (SOC,))
    _sql(db, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut, numero_fiscal) "
             "VALUES ('ASSO-C7', ?, 'Associé Unique', 100.0, 'Actif', '1111111111111')", (SOC,))

def _bien_et_locataire(db, id_bien, id_loc, gere):
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, usage_bien, "
             "type_lot, archive, gestion_deleguee, gestionnaire_nom) VALUES (?, ?, ?, 50000, 8333, 40.0, 'habitation_nu', "
             "'Appartement', 0, ?, ?)", (id_bien, SOC, f'1 rue {id_bien}', 1 if gere else 0, 'Agence fictive' if gere else ''))
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, date_expiration_bail, "
             "statut_locataire, loyer_hc_bail, charges_bail, archive) VALUES (?, ?, ?, '2025-01-01', '2026-12-31', 'Sorti', "
             "50000, 8333, 0)", (id_loc, f'Locataire {id_loc}', id_bien))
    _sql(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, statut, "
             "archive) VALUES (?, 2026, ?, 100000, 120000, 20000, 'Régularisé', 0)", (f'R-{id_loc}', id_loc))

def _versement(db, id_bien, id_loc, debut, fin):
    _sql(db, "INSERT INTO versements_gestionnaire (id_versement, id_bien, id_locataire, date_versement, periode_debut, periode_fin, "
             "loyer_brut_encaisse, honoraires_gestionnaire, autres_retenues, montant_net_recu, gestionnaire_nom, date_import) "
             "VALUES (?, ?, ?, ?, ?, ?, 600000, 48000, 0, 552000, 'Agence fictive', '2027-01-05T10:00:00')",
         (f'V-{id_bien}', id_bien, id_loc, fin, debut, fin))

def _flux_directs(db, id_loc):
    """Documentation retirée de la version publique."""
    for m in range(1, 13):
        charges = 8333 if m < 12 else 8337
        _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
                 "total_appele, total_encaisse_reel, date_encaissement, statut_paiement, archive) "
                 "VALUES (?, ?, ?, 50000, ?, ?, ?, ?, 'Soldé', 0)",
             (f'F-{id_loc}-{m:02d}', f'2026-{m:02d}', id_loc, charges, 50000 + charges, 50000 + charges, f'2026-{m:02d}-05'))

def test_bien_gere_pas_de_proposition(db_test):
    _societe(db_test)
    _bien_et_locataire(db_test, 'B-GD', 'L-GD', gere=True)
    p = proposer_depart('L-GD', ANNEE)
    assert p['proposition'] is None and p['gere_par_agence'] is True
    assert p['charges_reelles'] == 120000

def test_gestion_directe_garde_sa_proposition(db_test):
    _societe(db_test)
    _bien_et_locataire(db_test, 'B-DIR', 'L-DIR', gere=False)
    _flux_directs(db_test, 'L-DIR')
    p = proposer_depart('L-DIR', ANNEE)
    assert p['gere_par_agence'] is False
    assert p['provisions_encaissees'] == 100000 and p['proposition'] == 20000

def test_versement_sur_la_periode_sans_drapeau(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien_et_locataire(db_test, 'B-VS', 'L-VS', gere=False)
    _versement(db_test, 'B-VS', 'L-VS', '2026-01-01', '2026-12-31')
    p = proposer_depart('L-VS', ANNEE)
    assert p['proposition'] is None and p['gere_par_agence'] is True

def test_versement_hors_periode_ne_change_rien(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien_et_locataire(db_test, 'B-VH', 'L-VH', gere=False)
    _versement(db_test, 'B-VH', '', '2023-01-01', '2023-12-31')
    p = proposer_depart('L-VH', ANNEE)
    assert p['gere_par_agence'] is False and p['proposition'] == 120000

def test_la_carte_ne_prerempli_pas(app_test, db_test):
    _societe(db_test)
    _bien_et_locataire(db_test, 'B-GD', 'L-GD', gere=True)
    carte = carte_constats(SOC, ANNEE)
    ligne = next(l for l in carte['lignes'] if l['id_locataire'] == 'L-GD')
    assert ligne['proposition']['proposition'] is None
    html = app_test.get(f'/fiscal/2072/{SOC}?annee={ANNEE}').get_data(as_text=True)
    assert TEXTE in html
    assert 'value="1200.00"' not in html
    assert 'data-testid="fiscal-2072-proposition-depart"' not in html

def test_la_carte_directe_prerempli_toujours(app_test, db_test):
    _societe(db_test)
    _bien_et_locataire(db_test, 'B-DIR', 'L-DIR', gere=False)
    _flux_directs(db_test, 'L-DIR')
    html = app_test.get(f'/fiscal/2072/{SOC}?annee={ANNEE}').get_data(as_text=True)
    assert 'value="200.00"' in html and TEXTE not in html

def test_le_bailleur_valide_quand_meme_son_montant(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien_et_locataire(db_test, 'B-GD', 'L-GD', gere=True)
    enregistrer_constat(SOC, ANNEE, 'depart', 31500, id_locataire='L-GD')
    with get_db_context() as conn:
        assert lire_225(conn, SOC, ANNEE)['montant'] == 31500

def test_message_du_pont_de_regularisation_bien_gere(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_depense_pour_regularisation
    _societe(db_test)
    _bien_et_locataire(db_test, 'B-GD', 'L-GD', gere=True)
    _bien_et_locataire(db_test, 'B-DIR', 'L-DIR', gere=False)
    ok, message, _ = generer_depense_pour_regularisation('R-L-GD')
    assert ok is False and 'aucune proposition pour un bien géré par une agence' in message and 'proposition :' not in message
    ok, message, _ = generer_depense_pour_regularisation('R-L-DIR')
    assert ok is False and 'proposition : ' in message
