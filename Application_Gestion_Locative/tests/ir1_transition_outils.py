"""Documentation retirée de la version publique."""
import shutil
import sqlite3
from datetime import date
from pathlib import Path

from db import declarations_deposees as depots
from db.fiscal.refs_2072 import base_p229_n1
from db.fonds_travaux_copro import enregistrer_reponse_fonds_229_deposee, etat_depot_fonds
from tests.ec1a_outils import regler_calendrier
from tests.ir1_outils import (
    BIEN_A, BIEN_B, BIEN_C, DEPENSES_N, DEPENSES_N1, PONT_N1, SOC, annee_n, annee_n1, depense, semer_societe,
)

TABLES = Path(__file__).resolve().parent.parent / 'db' / 'echeances_tables'

REGLAGE_DES_IDENTIFIANTS_D_ORIGINE = {'Tamarix': 'TAMARIX', 'Ormaie': 'ORMAIE'}

PARTS_VENTILE = {'D-IR1-01': 7003, 'D-IR1-02': 4551, 'D-IR1-03': 6997, 'D-IR1-04': 4549}
PARTS_B_NULLE = {'D-IR1-01': 7003, 'D-IR1-02': None, 'D-IR1-03': 6997, 'D-IR1-04': None}
PARTS_AUCUNE = {'D-IR1-01': None, 'D-IR1-02': None, 'D-IR1-03': None, 'D-IR1-04': None}
PARTS_ZERO = {'D-IR1-01': 0, 'D-IR1-02': 0, 'D-IR1-03': 0, 'D-IR1-04': 0}

REGULARISATIONS = [(BIEN_A, 70001, 31117, 2203, 13900), (BIEN_B, 47999, 19019, 0, 9100)]

def avant_echeance():
    """Documentation retirée de la version publique."""
    return date(annee_n(), 3, 1)

def apres_echeance():
    """Documentation retirée de la version publique."""
    return date(annee_n(), 6, 1)

def sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

def semer_transition(db, soc=SOC, an1=None, parts=PARTS_VENTILE, regularisations=True, avec_fonds_reg=True, pont=True,
                     avec_n1=True, bien_c_prete=False, rnr_en_plus=0):
    """Documentation retirée de la version publique."""
    an1 = annee_n1() if an1 is None else an1
    biens = (BIEN_A, BIEN_B, BIEN_C) if bien_c_prete else (BIEN_A, BIEN_B)
    semer_societe(db, id_soc=soc, biens=biens, sans_loyer=(BIEN_C,) if bien_c_prete else ())
    if soc in REGLAGE_DES_IDENTIFIANTS_D_ORIGINE:

        regler_calendrier(db, soc, REGLAGE_DES_IDENTIFIANTS_D_ORIGINE[soc])
    if avec_n1:
        for ident, jour, bien, montant, _part in DEPENSES_N1:
            depense(db, ident, f'{an1}-{jour}', bien, montant, parts[ident], id_soc=soc)
        if pont:
            ident, jour, bien, montant, part = PONT_N1
            depense(db, ident, f'{an1}-{jour}', bien, montant, part, id_soc=soc, pont='REG-IR1-PONT')
    for ident, jour, bien, montant, part in DEPENSES_N:
        depense(db, ident, f'{an1 + 1}-{jour}', bien, montant, part, id_soc=soc)
    if bien_c_prete:
        from db.biens_prets_gratuits import enregistrer_pret
        depense(db, 'D-IR1-06', f'{an1}-01-02', BIEN_C, 10001, None, id_soc=soc)
        conn = sqlite3.connect(db)
        try:
            enregistrer_pret(conn, BIEN_C, f'{an1}-01-01', '', 'X.')
            conn.commit()
        finally:
            conn.close()
    if regularisations:
        semer_regularisations(db, an1, avec_fonds_reg, rnr_en_plus)

def semer_regularisations(db, an1, avec_fonds=True, rnr_en_plus=0):
    """Documentation retirée de la version publique."""
    for bien, recuperables, deductibles, non_deductibles, fonds in REGULARISATIONS:
        id_reg = 'REG-IR1-' + bien[:2]
        sql(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
                "statut, date_reg, archive) VALUES (?, ?, ?, 100000, 100000, 0, 'Régularisé', '', 0)",
            (id_reg, an1, 'loc-' + bien))
        lignes = [('Honoraires syndic', 1, 0, deductibles + (rnr_en_plus if bien == BIEN_A else 0), 'deductible')]
        if non_deductibles:
            lignes.append(('Travaux agrandissement', 1, 0, non_deductibles, 'non_deductible'))
        lignes.append(('ordures_menageres', 0, 1, recuperables, 'deductible'))
        if avec_fonds:
            lignes.append(('Fonds travaux ALUR', 1, 0, fonds, 'deductible'))
        for ordre, (poste, libre, recuperable, montant, nature) in enumerate(lignes):
            sql(db, "INSERT INTO regularisation_lignes (id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
                    "montant_total_syndic, quote_part_locataire, notes, nature_fiscale) "
                    "VALUES (?, ?, ?, ?, '', ?, ?, ?, '', ?)",
                (id_reg, ordre, poste, libre, recuperable, montant, montant, nature))

def conn_lecture(db):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    return conn

def deposer(db, annee, soc=SOC, nature='2072', date_depot=None, rectificative=0):
    """Documentation retirée de la version publique."""
    conn = conn_lecture(db)
    try:
        ident = depots.ajouter(conn, soc, nature, f'{annee}-01-01', f'{annee}-12-31',
                               date_depot or f'{annee + 1}-05-10', rectificative=rectificative,
                               aujourdhui=date(annee + 2, 12, 31), maintenant=f'{annee + 2}-01-01 10:00:00')
        conn.commit()
        return ident
    finally:
        conn.close()

def archiver_depot(db, ident):
    conn = conn_lecture(db)
    try:
        depots.archiver(conn, ident, maintenant='2099-01-01 10:00:00')
        conn.commit()
    finally:
        conn.close()

def corriger_depot(db, ident, date_depot, annee):
    conn = conn_lecture(db)
    try:
        depots.corriger(conn, ident, date_depot, aujourdhui=date(annee + 2, 12, 31), maintenant='2099-01-01 10:00:00')
        conn.commit()
    finally:
        conn.close()

def etat(db, annee, jour, soc=SOC, depose_une_2072=True, repertoire=None):
    conn = conn_lecture(db)
    try:
        return etat_depot_fonds(conn, soc, annee, depose_une_2072, jour, repertoire)
    finally:
        conn.close()

def repondre(db, annee, reponse, jour, soc=SOC, repertoire=None, signature=None, fonds_vu=None):
    """Documentation retirée de la version publique."""
    conn = conn_lecture(db)
    try:
        courant = etat_depot_fonds(conn, soc, annee, True, jour, repertoire)
        base = base_p229_n1(conn, soc, annee)
        ident = enregistrer_reponse_fonds_229_deposee(
            conn, soc, annee, reponse, signature or courant['signature'], courant,
            maintenant=f'{jour.isoformat()} 10:00:00',
            fonds_vu=base['fonds'] if fonds_vu is None else fonds_vu, fonds_courant=base['fonds'], brut_courant=base['brut'])
        conn.commit()
        return ident
    finally:
        conn.close()

def reponse_active(db, annee, soc=SOC):
    lignes = sql(db, "SELECT reponse, depot_vu, archive FROM fonds_travaux_229_deposee WHERE id_societe = ? AND annee = ? "
                     "AND archive = 0", (soc, annee))
    return lignes[0] if lignes else None

def dossier_vide(tmp_path, nom='echeances_vide'):
    """Documentation retirée de la version publique."""
    dossier = tmp_path / nom
    dossier.mkdir()
    return dossier

def dossier_delai_etabli(tmp_path, nom='echeances_etabli'):
    """Documentation retirée de la version publique."""
    dossier = dossier_vide(tmp_path, nom)
    shutil.copyfile(TABLES / 'echeances_2026.csv', dossier / f'echeances_{annee_n1()}.csv')
    return dossier

def ecrire_attestation(dossier, cle_entite, millesime, date_envoi):
    """Documentation retirée de la version publique."""
    jour = date.fromisoformat(date_envoi)
    (dossier / 'depots_attestes.csv').write_text(
        'entite;formulaire;millesime;date_envoi;source;degre;ref_depot;ref_date;periode_fin\n'
        f'{cle_entite};2072;{millesime};{date_envoi};Essai — télétransmise le {jour:%d/%m/%Y};certain;'
        'entites.csv|TAMARIX|regime_imposition;echeances.csv|E-001|preuve_depot;\n', encoding='utf-8', newline='')

def ecrire_table_illisible(dossier, millesime):
    (dossier / f'echeances_{millesime}.csv').write_text('colonne_inconnue\nx\n', encoding='utf-8', newline='')
