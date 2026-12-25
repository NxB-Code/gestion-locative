"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

from bs4 import BeautifulSoup

from db.gestion import get_palier_impaye, ouvrir_contentieux
from routes.locatif.relances import calculer_prochaine_relance

def _locataire(db_path, id_loc, mois, soldes=()):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('soc_rr', 'SCI RR', 0)")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
                 "surface_m2, archive) VALUES (?, 'soc_rr', '1 rue RR', 60000, 5000, 40.0, 0)", (f'bien_{id_loc}',))
    conn.execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
                 "date_entree_bail, date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
                 "solde_ouverture, solde_report, email_contact) "
                 "VALUES (?, ?, ?, '2026-01-01', '2027-12-31', 'Actif', 60000, 5000, 0, 0, 'rr@example.com')",
                 (id_loc, f'Locataire {id_loc}', f'bien_{id_loc}'))
    for m in mois:
        paye = m in soldes
        conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                     "charges_appelees, total_appele, total_encaisse_reel, report_mois_precedent, statut_paiement, "
                     "archive) VALUES (?, ?, ?, 60000, 5000, 65000, ?, 0, ?, 0)",
                     (f'fx_{id_loc}_{m}', m, id_loc, 65000 if paye else 0, 'Soldé' if paye else 'Impayé'))
    conn.commit()
    conn.close()

def _com(db_path, id_loc, type_com, d='2026-09-01'):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO communications (id_locataire, date_communication, type_communication, objet, statut) "
                 "VALUES (?, ?, ?, 'Relance test', 'Envoyé')", (id_loc, d, type_com))
    conn.commit()
    conn.close()

def test_A_un_mois_sans_relance_palier_1(db_test):
    _locataire(db_test, 'rr_a', ['2026-09'])
    p = get_palier_impaye('rr_a')
    assert p['palier'] == 1 and p['nb_mois_impayes'] == 1

def test_B_deux_mois_sans_relance_palier_2(db_test):
    _locataire(db_test, 'rr_b', ['2026-08', '2026-09'])
    assert get_palier_impaye('rr_b')['palier'] == 2

def test_C_six_mois_sans_relance_palier_3_avec_motif(db_test):
    _locataire(db_test, 'rr_c', ['2026-04', '2026-05', '2026-06', '2026-07', '2026-08', '2026-09'])
    p = get_palier_impaye('rr_c')
    assert p['palier'] == 3
    assert '6 mois' in p['motif'] and '04/2026' in p['motif']

def test_D_un_mois_une_relance_manuelle_palier_2(db_test):
    _locataire(db_test, 'rr_d', ['2026-09'])
    _com(db_test, 'rr_d', 'Relance', '2026-09-05')
    p = get_palier_impaye('rr_d')
    assert p['palier'] == 2 and p['nb_relances'] == 1
    assert '05/09/2026' in p['motif']

def test_E_un_mois_deux_emails_palier_3(db_test):
    _locataire(db_test, 'rr_e', ['2026-09'])
    _com(db_test, 'rr_e', 'Relance email', '2026-09-05')
    _com(db_test, 'rr_e', 'Relance email', '2026-09-20')
    assert get_palier_impaye('rr_e')['palier'] == 3

def test_F_contentieux_escalade_3_palier_4(db_test):
    _locataire(db_test, 'rr_f', ['2026-09'])
    id_c = ouvrir_contentieux('rr_f', 65000)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE contentieux SET niveau_escalade=3 WHERE id_contentieux=?", (id_c,))
    conn.commit()
    conn.close()
    assert get_palier_impaye('rr_f')['palier'] == 4

def test_G_mois_non_consecutifs_comptes_a_reste_du(db_test):

    _locataire(db_test, 'rr_g', ['2026-07', '2026-08', '2026-09'], soldes=('2026-08',))
    p = get_palier_impaye('rr_g')
    assert p['nb_mois_impayes'] == 2 and p['palier'] == 2

def test_recurrence_jamais_palier_4(db_test):
    _locataire(db_test, 'rr_h', ['2026-01', '2026-02', '2026-03', '2026-04', '2026-05', '2026-06', '2026-07'])
    assert get_palier_impaye('rr_h')['palier'] == 3

def test_relance_manuelle_compte_dans_le_delai(db_test):
    _locataire(db_test, 'rr_i', ['2026-09'])
    _com(db_test, 'rr_i', 'Relance', date.today().isoformat())
    calc = calculer_prochaine_relance('rr_i')
    assert calc['nb_relances'] == 1 and calc['disponible'] is False

def test_date_vide_comptee_mais_ignoree_pour_la_date(db_test):
    _locataire(db_test, 'rr_j', ['2026-09'])
    _com(db_test, 'rr_j', 'Relance', '')
    calc = calculer_prochaine_relance('rr_j')
    assert calc['nb_relances'] == 1 and calc['prochaine_date'] is None and calc['disponible'] is True

def test_ecrans_motif_et_badge_flux_cliquable(app_test, db_test):
    _locataire(db_test, 'rr_k', ['2026-04', '2026-05', '2026-06', '2026-07'])
    _com(db_test, 'rr_k', 'Relance', '2026-08-02')
    html = app_test.get('/relances/rr_k').get_data(as_text=True)
    motif = BeautifulSoup(html, 'html.parser').select_one('[data-testid="relance-motif"]')
    assert motif is not None and '4 mois' in motif.get_text()
    liste = BeautifulSoup(app_test.get('/relances').get_data(as_text=True), 'html.parser')
    assert '4 mois' in liste.select_one('[data-testid="palier-badge"]')['title']
    flux = BeautifulSoup(app_test.get('/flux').get_data(as_text=True), 'html.parser')
    badge = flux.select_one('[data-testid="flux-relances-badge"]')
    assert badge is not None and badge.name == 'a'
    assert '/relances/rr_k' in badge['href'] and '#historique' in badge['href']
    assert badge['title'] == '1 relance, dernière le 02/08/2026'

def test_frontiere_trois_mois_deja_palier_3(db_test):
    _locataire(db_test, 'rr_l', ['2026-07', '2026-08', '2026-09'])
    p = get_palier_impaye('rr_l')
    assert p['palier'] == 3 and 'défaut répété' in p['motif']

def _flux_chaine(db_path, id_loc, mois, total_appele, encaisse, statut):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                 "charges_appelees, total_appele, total_encaisse_reel, report_mois_precedent, statut_paiement, "
                 "archive) VALUES (?, ?, ?, 60000, 5000, ?, ?, 0, ?, 0)",
                 (f'fx_{id_loc}_{mois}', mois, id_loc, total_appele, encaisse, statut))
    conn.commit()
    conn.close()

def test_H_vieille_dette_mais_mois_suivants_payes_un_seul_mois_impaye(db_test):

    _locataire(db_test, 'rr_m', [])
    _flux_chaine(db_test, 'rr_m', '2026-07', 65000, 0, 'Impayé')
    _flux_chaine(db_test, 'rr_m', '2026-08', 130000, 65000, 'Partiel')
    _flux_chaine(db_test, 'rr_m', '2026-09', 130000, 65000, 'Partiel')
    p = get_palier_impaye('rr_m')
    assert p['nb_mois_impayes'] == 1 and p['palier'] == 1

def test_I_deux_mois_impayes_puis_un_mois_paye_palier_2(db_test):
    _locataire(db_test, 'rr_n', [])
    _flux_chaine(db_test, 'rr_n', '2026-07', 65000, 0, 'Impayé')
    _flux_chaine(db_test, 'rr_n', '2026-08', 130000, 0, 'Impayé')
    _flux_chaine(db_test, 'rr_n', '2026-09', 195000, 65000, 'Partiel')
    p = get_palier_impaye('rr_n')
    assert p['nb_mois_impayes'] == 2 and p['palier'] == 2
