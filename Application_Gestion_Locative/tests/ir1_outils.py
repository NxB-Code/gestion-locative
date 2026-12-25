"""Documentation retirée de la version publique."""
import sqlite3

from db.plancher import annee_plancher

SOC = 'SOC-IR1'
BIEN_A, BIEN_B, BIEN_C = 'BA-IR1', 'BB-IR1', 'BC-IR1'

DEPENSES_N1 = [
    ('D-IR1-01', '10-02', BIEN_A, 61001, 7003),
    ('D-IR1-02', '07-01', BIEN_B, 43337, None),
    ('D-IR1-03', '04-03', BIEN_A, 58999, 6997),
    ('D-IR1-04', '01-05', BIEN_B, 41663, None),
]
PONT_N1 = ('D-IR1-05', '12-15', BIEN_A, 3001, None)
DEPENSES_N = [
    ('D-IR1-11', '03-01', BIEN_B, 44449, 5001),
    ('D-IR1-12', '02-01', BIEN_A, 63211, 7103),
    ('D-IR1-13', '01-15', BIEN_A, 2999, 0),
]

LIGNE_229_N = 98555
BRUT_229_N = 110659
FONDS_N = 12104
PAR_BIEN_N = {BIEN_A: 59107, BIEN_B: 39448}
LIGNE_229_N1_B_NULL = 194001
LIGNE_229_N1_B_VENTILE = 184901

def annee_n1():
    return annee_plancher()

def annee_n():
    return annee_plancher() + 1

def sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

def semer_societe(db, id_soc=SOC, biens=(BIEN_A, BIEN_B), regime='IR', forme="SCI", sans_loyer=()):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, archive, siren, "
                 "regime_fiscal_2026) VALUES (?, ?, ?, ?, 0, '123456789', '2072-IR')", (id_soc, 'SCI ' + id_soc, regime, forme))
    conn.execute("INSERT OR IGNORE INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut, numero_fiscal) "
                 "VALUES (?, ?, 'Associé Unique', 100.0, 'Actif', '1111111111111')", ('ASSO-' + id_soc, id_soc))
    for bien in biens:
        conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
                     "surface_m2, statut_bien, archive) VALUES (?, ?, ?, 70000, 10000, 45.0, 'Loué', 0)",
                     (bien, id_soc, 'Adresse ' + bien))
        conn.execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                     "statut_locataire, loyer_hc_bail) VALUES (?, 'Locataire T', ?, ?, 'Actif', 70000)",
                     ('loc-' + bien, bien, f'{annee_n1() - 1}-01-01'))
        for annee in (() if bien in sans_loyer else (annee_n1(), annee_n())):
            for m in range(1, 13):
                conn.execute("INSERT OR IGNORE INTO flux_financiers (id_transaction, mois_facturation, id_locataire, "
                             "loyer_hc_appele, charges_appelees, total_appele, total_encaisse_reel, statut_paiement, "
                             "archive) VALUES (?, ?, ?, 70000, 10000, 80000, 80000, 'Soldé', 0)",
                             (f'FLX-{bien}-{annee}-{m:02d}', f'{annee}-{m:02d}', 'loc-' + bien))
    conn.commit()
    conn.close()

def depense(db, id_dep, date, bien, montant, part=None, categorie='Charges de copropriété', id_soc=SOC, recuperable=0,
            archive=0, pont=None):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    a_colonne = 'part_fonds_travaux' in {r[1] for r in conn.execute('PRAGMA table_info(depenses)')}
    if a_colonne:
        conn.execute("INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
                     "recuperable, archive, part_fonds_travaux, id_regularisation_source) "
                     "VALUES (?, ?, ?, 'Appel T', ?, ?, ?, ?, ?, ?, ?)",
                     (id_dep, date, categorie, montant, id_soc, bien or None, recuperable, archive, part, pont))
    else:
        assert part is None
        conn.execute("INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
                     "recuperable, archive, id_regularisation_source) VALUES (?, ?, ?, 'Appel T', ?, ?, ?, ?, ?, ?)",
                     (id_dep, date, categorie, montant, id_soc, bien or None, recuperable, archive, pont))
    conn.commit()
    conn.close()

def semer_s_ir1(db, annee_n1_parts_b=None, avec_n1=True, pont=True, sans_parts=False):
    """Documentation retirée de la version publique."""
    semer_societe(db)
    if avec_n1:
        for ident, jour, bien, montant, part in DEPENSES_N1:
            if annee_n1_parts_b and ident in annee_n1_parts_b:
                part = annee_n1_parts_b[ident]
            depense(db, ident, f'{annee_n1()}-{jour}', bien, montant, None if sans_parts else part)
        if pont:
            ident, jour, bien, montant, part = PONT_N1
            depense(db, ident, f'{annee_n1()}-{jour}', bien, montant, part, pont='REG-IR1-PONT')
    for ident, jour, bien, montant, part in DEPENSES_N:
        depense(db, ident, f'{annee_n()}-{jour}', bien, montant, None if sans_parts else part)

def semer_pret_toute_l_annee(db):
    """Documentation retirée de la version publique."""
    from db.biens_prets_gratuits import enregistrer_pret
    semer_societe(db, biens=(BIEN_A, BIEN_B, BIEN_C), sans_loyer=(BIEN_C,))
    depense(db, 'D-IR1-21', f'{annee_n()}-05-05', BIEN_C, 10001)
    depense(db, 'D-IR1-22', f'{annee_n()}-09-09', BIEN_C, 3001)
    depense(db, 'D-IR1-23', f'{annee_n()}-06-06', BIEN_A, 20001)
    conn = sqlite3.connect(db)
    try:
        enregistrer_pret(conn, BIEN_C, f'{annee_n()}-01-01', '', 'X.')
        conn.commit()
    finally:
        conn.close()

def semer_pret_partiel(db, part=None):
    """Documentation retirée de la version publique."""
    from db.biens_prets_gratuits import enregistrer_pret
    semer_societe(db, biens=(BIEN_A, BIEN_B, BIEN_C))
    depense(db, 'D-IR1-31', f'{annee_n()}-06-10', BIEN_C, 40003, part)
    depense(db, 'D-IR1-32', f'{annee_n()}-11-10', BIEN_C, 15000, None)
    conn = sqlite3.connect(db)
    try:
        enregistrer_pret(conn, BIEN_C, f'{annee_n()}-07-01', f'{annee_n()}-12-31', 'X.')
        conn.commit()
    finally:
        conn.close()
