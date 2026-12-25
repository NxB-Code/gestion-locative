"""Documentation retirée de la version publique."""
import sqlite3

import pytest

@pytest.mark.parametrize('texte, attendu', [
    ('Q-2026-03-L12', 'Q-2026-03-12'),
    ('ANN-Q-2026-03-L12', 'ANN-Q-2026-03-12'),
    ('VIR LOYER Q-2026-11-L7 MERCI', 'VIR LOYER Q-2026-11-7 MERCI'),
    ('Q-2026-03-L123', 'Q-2026-03-123'),
    ('Q-2026-03-12', 'Q-2026-03-12'),
    ('Q-2026-T1-L12', 'Q-2026-T1-L12'),
    ('', ''),
    (None, ''),
])
def test_remplacer_numeros_imprimes(texte, attendu):
    from db.quittances_presentation import remplacer_numeros_imprimes
    assert remplacer_numeros_imprimes(texte) == attendu

@pytest.mark.parametrize('texte, attendu', [
    ('Q-2026-03-L12', ['Q-2026-03-12']),
    ('ANN-Q-2026-03-L12', ['Q-2026-03-12']),
    ('q-2026-03-l12', ['Q-2026-03-12']),
    ('Q-2026-T1-L12', ['Q-2026-01-12', 'Q-2026-02-12', 'Q-2026-03-12']),
    ('Q-2026-T4-L5', ['Q-2026-10-5', 'Q-2026-11-5', 'Q-2026-12-5']),
    ('Q-2026-03-12', []),
    ('Dupont', []),
    ('', []),
])
def test_motifs_numero_stocke(texte, attendu):
    from db.quittances_presentation import motifs_numero_stocke
    assert motifs_numero_stocke(texte) == attendu

def _semer(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, archive) "
                 "VALUES ('soc_rn', 'SCI Exemple', 'SCI IS', 0)")

    for id_bien, adresse in (('bien_rn', '1 rue Exemple, Paris'), ('bien_rn2', '2 rue Exemple, Paris')):
        conn.execute("""INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location,
                        surface_m2, loyer_hc_base, charges_base, archive, gestion_deleguee)
                        VALUES (?, 'soc_rn', ?, 'Appartement', 'Vide', 50.0, 75000, 5000, 0, 0)""", (id_bien, adresse))
    for id_loc, nom, id_bien in (('12', 'Dupont Exemple', 'bien_rn'), ('123', 'Durand Exemple', 'bien_rn2')):
        conn.execute("""INSERT OR IGNORE INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail,
                        date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, depot_garantie,
                        loyer_hc_indexe, solde_report, archive)
                        VALUES (?, ?, ?, '2026-01-01', '2027-12-31', 'Actif', 75000, 5000, 75000, 75000, 0, 0)""",
                     (id_loc, id_bien, nom))
    flux = [
        ('flux_rn_01', '12', '2026-01', 'Q-2026-01-12'),
        ('flux_rn_02', '12', '2026-02', 'Q-2026-02-12'),
        ('flux_rn_03', '12', '2026-03', 'Q-2026-03-12'),
        ('flux_rn_04', '12', '2026-04', 'Q-2026-04-12'),
        ('flux_rn_05', '12', '2026-05', 'ANN-Q-2026-05-12'),
        ('flux_rn_06', '12', '2026-06', ''),
        ('flux_rn_123', '123', '2026-03', 'Q-2026-03-123'),
    ]
    for id_t, id_loc, mois, numero in flux:
        conn.execute("""INSERT OR IGNORE INTO flux_financiers (id_transaction, id_locataire, mois_facturation, loyer_hc_appele,
                        charges_appelees, total_appele, total_encaisse_reel, statut_paiement, archive, numero_quittance)
                        VALUES (?, ?, ?, 75000, 5000, 80000, 80000, 'Soldé', 0, ?)""", (id_t, id_loc, mois, numero))
    conn.commit()
    conn.close()

def _flux_trouves(requete):
    from db.recherche import recherche_globale
    return {i['id']: i for i in recherche_globale(requete)['items'] if i['type'] == 'flux'}

def test_recherche_par_numero_imprime_mensuel(db_test):
    _semer(db_test)
    trouves = _flux_trouves('Q-2026-03-L12')
    assert set(trouves) == {'flux_rn_03'}
    assert trouves['flux_rn_03']['label'] == 'Q-2026-03-L12'

def test_recherche_par_ancienne_forme_marche_toujours(db_test):
    _semer(db_test)
    trouves = _flux_trouves('Q-2026-03-12')
    assert 'flux_rn_03' in trouves
    assert trouves['flux_rn_03']['label'] == 'Q-2026-03-L12'

def test_recherche_numero_imprime_ne_confond_pas_12_et_123(db_test):
    _semer(db_test)
    assert set(_flux_trouves('Q-2026-03-L123')) == {'flux_rn_123'}
    assert _flux_trouves('Q-2026-03-L123')['flux_rn_123']['label'] == 'Q-2026-03-L123'

def test_recherche_par_numero_imprime_trimestriel(db_test):
    _semer(db_test)
    assert set(_flux_trouves('Q-2026-T1-L12')) == {'flux_rn_01', 'flux_rn_02', 'flux_rn_03'}

def test_recherche_numero_imprime_d_un_flux_annule(db_test):
    _semer(db_test)
    trouves = _flux_trouves('Q-2026-05-L12')
    assert set(trouves) == {'flux_rn_05'}
    assert trouves['flux_rn_05']['label'] == 'ANN-Q-2026-05-L12'

def test_titre_sans_numero_stocke_garde_la_cle(db_test):
    _semer(db_test)
    trouves = _flux_trouves('flux_rn_06')
    assert trouves['flux_rn_06']['label'] == 'flux_rn_06'

def _score(reference_banque):
    from services.rapprochement_engine import calculer_score
    origine = {'id_locataire': '', 'numero_quittance': 'Q-2026-03-12', 'mois_facturation': '2026-03', 'total_appele': 80000,
               'loyer_hc_appele': None, 'charges_appelees': None}
    flux = {'reference_banque': reference_banque, 'date_operation': '2026-03-05', 'montant': 80000}
    return calculer_score(origine, 'flux_loyer_attendu', flux, 'releve_bancaire')

def test_rapprochement_reference_imprimee_vaut_ancienne_forme(db_test):
    assert _score('Q-2026-03-L12') == _score('Q-2026-03-12')

def test_rapprochement_la_reference_reconnue_rapporte_des_points(db_test):
    assert _score('Q-2026-03-L12') == _score('Q-2026-03-12') > _score('REF-SANS-RAPPORT')

def test_rapprochement_autre_numero_imprime_ne_rapporte_rien(db_test):
    assert _score('Q-2026-04-L12') == _score('REF-SANS-RAPPORT')
    assert _score('Q-2026-03-L123') == _score('REF-SANS-RAPPORT')

def test_rapprochement_forme_voisine_ne_rapproche_pas(db_test):

    assert _score('Q-2026-03-L1') == _score('REF-SANS-RAPPORT')
    assert _score('Q-2026-03-1') == _score('REF-SANS-RAPPORT')

def _libelles_liste():
    from db.loyers import get_quittances_unifiees
    return {q['id_ref']: q['libelle_numero'] for q in get_quittances_unifiees(id_societe='soc_rn')
            if q['source'] == 'generee'}

def test_liste_montre_le_numero_imprime(db_test):
    _semer(db_test)
    libelles = _libelles_liste()
    assert libelles['flux_rn_03'] == 'Q-2026-03-L12'
    assert libelles['flux_rn_05'] == 'ANN-Q-2026-05-L12'

def test_liste_replie_sur_id_transaction_quand_rien_n_est_affiche(db_test):
    _semer(db_test)
    assert _libelles_liste()['flux_rn_06'] == 'flux_rn_06'
