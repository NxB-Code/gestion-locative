# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from db.biens_prets_gratuits import enregistrer_pret
from tests.ec1a_outils import lecture, sql

ANNEE = 2027
N1 = ANNEE - 1

def societe(db, ident, associes=2, **autres):
    colonnes = dict(id_societe=ident, nom_societe='SCI ' + ident, regime_fiscal='IR', regime_fiscal_2026='2072-IR',
                    forme_juridique='SCI', archive=0)
    colonnes.update(autres)
    sql(db, f"INSERT INTO societes ({','.join(colonnes)}) VALUES ({','.join('?' * len(colonnes))})", tuple(colonnes.values()))
    for i in range(associes):
        sql(db, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut, nb_parts) "
                "VALUES (?, ?, ?, ?, 'Actif', ?)", (f'{ident}-A{i}', ident, f'Associé {i}', 100.0 / associes, 100 // associes))
    sql(db, "UPDATE societes SET nb_parts_total = ? WHERE id_societe = ?", (100 // associes * associes, ident))

def bien(db, ident, id_societe, archive=0, principal=None, date_archive='', type_lot='Appartement', **autres):
    colonnes = dict(id_bien=ident, id_societe=id_societe, adresse_complete='Adresse ' + ident, loyer_hc_base=70000,
                    charges_base=0, surface_m2=40.0, statut_bien='Loué', archive=archive, type_lot=type_lot,
                    usage_bien='habitation_nu', date_archive=date_archive)
    if principal:
        colonnes['id_bien_principal'] = principal
    colonnes.update(autres)
    sql(db, f"INSERT INTO biens ({','.join(colonnes)}) VALUES ({','.join('?' * len(colonnes))})", tuple(colonnes.values()))

def loue_toute_annee(db, id_bien, annee, loyer=70000):
    id_loc = 'LOC-' + id_bien
    sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
            "date_expiration_bail, statut_locataire, loyer_hc_bail, archive) VALUES (?, ?, ?, ?, '', 'Actif', ?, 0)",
        (id_loc, 'Locataire ' + id_bien, id_bien, f'{annee - 3}-01-01', loyer))
    for m in range(1, 13):
        sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                "charges_appelees, total_appele, total_encaisse_reel, date_encaissement, statut_paiement, archive) "
                "VALUES (?, ?, ?, ?, 0, ?, ?, ?, 'Soldé', 0)",
            (f'F-{id_bien}-{annee}-{m:02d}', f'{annee}-{m:02d}', id_loc, loyer, loyer, loyer, f'{annee}-{m:02d}-05'))

def depense(db, ident, id_societe, categorie, montant, date, id_bien=None, **autres):
    colonnes = dict(id_depense=ident, date_depense=date, categorie=categorie, libelle='Libellé ' + ident, montant=montant,
                    id_societe=id_societe, id_bien=id_bien, recuperable=0, archive=0)
    colonnes.update(autres)
    sql(db, f"INSERT INTO depenses ({','.join(colonnes)}) VALUES ({','.join('?' * len(colonnes))})",
        tuple(colonnes.values()))

def preter(db, id_bien, debut, fin='', occupant='Occupant tiers', a_confirmer=False):
    conn = lecture(db)
    try:
        enregistrer_pret(conn, id_bien, debut, fin, occupant, dates_a_confirmer=1 if a_confirmer else 0)
        conn.commit()
    finally:
        conn.close()

def regularisation(db, id_societe, annee, montant):
    """Documentation retirée de la version publique."""
    sql(db, "INSERT INTO reintegrations_provisions_copro (id_societe, annee, montant, notes, archive) "
            "VALUES (?, ?, ?, 'saisie', 0)", (id_societe, annee, montant))
