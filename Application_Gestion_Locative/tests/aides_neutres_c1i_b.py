"""Documentation retirée de la version publique."""
import sqlite3

from db.biens_prets_gratuits import enregistrer_pret

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

def _depense(db, id_dep, categorie, montant, date_dep, id_soc, id_bien=None, recuperable=0, part_teom=None):
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
             "recuperable, archive, part_teom) VALUES (?, ?, ?, 'Libelle', ?, ?, ?, ?, 0, ?)",
         (id_dep, date_dep, categorie, montant, id_soc, id_bien, recuperable, part_teom))

ANNEE = 2025

def _societe(db, id_soc, regime='IR', associes=()):

    _sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive, siren, regime_fiscal_2026, "
             "forme_juridique) VALUES (?, ?, ?, 0, '123456789', ?, 'SCI')",
         (id_soc, 'SCI ' + id_soc, regime, '2072-IR' if regime == 'IR' else ''))
    _sql(db, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2025', '')")
    for rang, (id_associe, nom, pourcentage) in enumerate(associes, 1):
        _sql(db, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut, numero_fiscal) "
                 "VALUES (?, ?, ?, ?, 'Actif', ?)", (id_associe, id_soc, nom, pourcentage, f'111111111111{rang}'))

def _bien(db, id_bien, id_soc, type_lot='Appartement', statut='Loué', usage='habitation_nu'):
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, "
             "statut_bien, archive, type_lot, usage_bien) VALUES (?, ?, ?, 100000, 0, 45.0, ?, 0, ?, ?)",
         (id_bien, id_soc, 'Adresse ' + id_bien, statut, type_lot, usage))

def _locataire(db, id_loc, id_bien, entree='2024-01-01'):
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
             "statut_locataire, loyer_hc_bail, archive) VALUES (?, ?, ?, ?, 'Actif', 100000, 0)",
         (id_loc, 'Locataire ' + id_loc, id_bien, entree))

def _loyers(db, id_loc, mois, loyer=100000, annee=ANNEE):
    for m in mois:
        _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                 "charges_appelees, total_appele, total_encaisse_reel, statut_paiement, archive) "
                 "VALUES (?, ?, ?, ?, 0, ?, ?, 'Soldé', 0)",
             (f'FLX-{id_loc}-{annee}-{m:02d}', f'{annee}-{m:02d}', id_loc, loyer, loyer, loyer))

def _travaux(db, id_travaux, id_bien, montant, date_paiement):
    _sql(db, "INSERT INTO travaux (id_travaux, id_bien, date_debut, date_fin, description, montant_ttc, statut, "
             "deductible, archive, date_paiement, amortissable) VALUES (?, ?, ?, ?, 'Chantier', ?, 'Terminé', 1, 0, "
             "?, 0)", (id_travaux, id_bien, date_paiement[:7] + '-01', date_paiement, montant, date_paiement))

def _emprunt(db, id_soc, id_bien, interets, date_echeance=f'{ANNEE}-06-15'):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    try:
        id_emprunt = conn.execute(
            "INSERT INTO emprunts (id_societe, id_bien, libelle, capital_emprunte) VALUES (?, ?, 'Prêt test', 10000000)",
            (id_soc, id_bien)).lastrowid
        conn.execute("INSERT INTO emprunt_echeances (id_emprunt, date_echeance, capital, interets, assurance, "
                     "restant_du) VALUES (?, ?, 10000000, ?, 0, 0)", (id_emprunt, date_echeance, interets))
        conn.commit()
    finally:
        conn.close()

def _preter(db, id_bien, debut, fin='', occupant='X.', id_associe=None):
    conn = sqlite3.connect(db)
    try:
        enregistrer_pret(conn, id_bien, debut, fin, occupant, id_associe)
        conn.commit()
    finally:
        conn.close()
