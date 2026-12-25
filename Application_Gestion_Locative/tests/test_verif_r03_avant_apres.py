"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

def test_get_tresorerie_previsionnelle_cles_existantes_inchangees(db_test):
    """Documentation retirée de la version publique."""
    from db.operations import get_tresorerie_previsionnelle

    conn = sqlite3.connect(db_test)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe,nom_societe) VALUES ('soc1','SCI Test')")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien,adresse_complete,id_societe,surface_m2) VALUES ('bien1','1 rue Test','soc1',50)")
    today = date.today()
    fin_dans_2_mois = today.replace(day=1)

    m = fin_dans_2_mois.month + 2
    y = fin_dans_2_mois.year + (1 if m > 12 else 0)
    m = m if m <= 12 else m - 12
    fin_str = f"{y:04d}-{m:02d}-28"
    conn.execute("""INSERT OR IGNORE INTO locataires
        (id_locataire, identite_complete, id_bien_affecte, statut_locataire,
         loyer_hc_bail, charges_bail, date_entree_bail, date_expiration_bail)
        VALUES ('loc1','Dupont Jean','bien1','Actif', 50000, 5000, '2020-01-01', ?)""",
        (fin_str,))
    conn.commit()
    conn.close()

    resultat = get_tresorerie_previsionnelle(nb_mois_futur=6, nb_mois_passe=1)
    assert len(resultat) == 7

    for m in resultat:

        for cle in ('mois', 'label', 'appele_reel', 'encaisse_reel', 'projete',
                    'est_futur', 'taux_encaissement', 'nb_locataires'):
            assert cle in m, f"Clé préexistante manquante : {cle}"

        assert 'baux_echeance_proche' in m

    futurs = [m for m in resultat if m['est_futur']]
    assert any(m['projete'] and m['projete'] > 0 for m in futurs), \
        "La projection doit rester calculée normalement (loyer + charges du bail actif)"

    mois_echeance = [m for m in futurs if m['mois'] == fin_str[:7]]
    if mois_echeance:
        assert 'Dupont Jean' in mois_echeance[0]['baux_echeance_proche']

def test_get_retenues_dg_auto_cles_existantes_inchangees(db_test):
    """Documentation retirée de la version publique."""
    from db.operations import get_retenues_dg_auto

    conn = sqlite3.connect(db_test)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe,nom_societe) VALUES ('soc1','SCI Test')")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien,adresse_complete,id_societe,surface_m2) VALUES ('bien1','1 rue Test','soc1',50)")
    conn.execute("""INSERT OR IGNORE INTO locataires
        (id_locataire, identite_complete, id_bien_affecte, statut_locataire,
         depot_garantie, date_entree_bail, date_expiration_bail)
        VALUES ('loc1','Dupont Jean','bien1','Sorti', 100000, '2020-01-01', '2024-06-30')""")
    conn.commit()
    conn.close()

    resultat = get_retenues_dg_auto('loc1')
    assert resultat is not None
    for cle in ('dg_initial', 'retenue_loyers', 'retenue_degradations',
                'retenue_nettoyage', 'retenue_autres', 'total_retenues',
                'montant_restitue', 'avertissement_edl', 'degradations_detail',
                'source'):
        assert cle in resultat, f"Clé préexistante manquante : {cle}"
    assert 'nb_degradations_nouvelles' in resultat

    assert resultat['montant_restitue'] == max(0, resultat['dg_initial'] - resultat['total_retenues'])

    if resultat['source'] == 'fallback':
        assert resultat['retenue_degradations'] == resultat['nb_degradations_nouvelles'] * 5000

def test_detail_charges_appelees_coherent_avec_calcul_charges_appelees(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import calcul_charges_appelees, detail_charges_appelees

    conn = sqlite3.connect(db_test)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe,nom_societe) VALUES ('soc1','SCI Test')")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien,adresse_complete,id_societe,surface_m2) VALUES ('bien1','1 rue Test','soc1',50)")
    conn.execute("""INSERT OR IGNORE INTO locataires
        (id_locataire, identite_complete, id_bien_affecte, statut_locataire, type_charges)
        VALUES ('loc1','Dupont Jean','bien1','Actif','Provision')""")
    for mois, montant in [('2024-01', 5000), ('2024-02', 5000), ('2024-03', 5500)]:
        conn.execute("""INSERT OR IGNORE INTO flux_financiers
            (id_transaction, id_locataire, mois_facturation, charges_appelees)
            VALUES (?, 'loc1', ?, ?)""", (f"FLX-{mois}", mois, montant))
    conn.commit()
    conn.close()

    total = calcul_charges_appelees('loc1', '2024')
    detail = detail_charges_appelees('loc1', '2024')

    assert total == 15500
    assert sum(d['charges_appelees'] for d in detail) == total, \
        "Le détail doit sommer exactement au même total que calcul_charges_appelees"
    assert len(detail) == 3

def test_get_preview_regularisations_cles_existantes_inchangees(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import get_preview_regularisations

    conn = sqlite3.connect(db_test)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe,nom_societe) VALUES ('soc1','SCI Test')")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien,adresse_complete,id_societe,surface_m2) VALUES ('bien1','1 rue Test','soc1',50)")
    conn.execute("""INSERT OR IGNORE INTO locataires
        (id_locataire, identite_complete, id_bien_affecte, statut_locataire, type_charges, quote_part_charges)
        VALUES ('loc1','Dupont Jean','bien1','Actif','Provision', 1.0)""")
    conn.execute("""INSERT OR IGNORE INTO flux_financiers
        (id_transaction, id_locataire, mois_facturation, charges_appelees)
        VALUES ('FLX-1', 'loc1', '2024-01', 6000)""")
    conn.execute("""INSERT OR IGNORE INTO depenses
        (id_depense, id_bien, categorie, montant, date_depense, recuperable, archive)
        VALUES ('DEP-1', 'bien1', 'Eau', 12000, '2024-05-01', 1, 0)""")
    conn.commit()
    conn.close()

    preview = get_preview_regularisations(2024)
    assert len(preview) == 1
    ligne = preview[0]
    for cle in ('id_locataire', 'identite', 'adresse', 'charges_appelees',
                'charges_reelles', 'ecart', 'statut', 'id_reg', 'nb_mois', 'deja_saisie'):
        assert cle in ligne, f"Clé préexistante manquante : {cle}"
    assert 'charges_reelles_detail' in ligne
    assert ligne['charges_appelees'] == 6000

    if ligne['charges_reelles_detail']:
        assert sum(d['montant'] for d in ligne['charges_reelles_detail']) == ligne['charges_reelles']
