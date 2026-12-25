"""Documentation retirée de la version publique."""
import sqlite3

from db.biens_prets_gratuits import enregistrer_pret
from tests.aides_neutres_c1i_b import (
    ANNEE, _bien as bien, _depense as depense, _emprunt as emprunt, _locataire as locataire, _loyers as loyers,
    _sql as sql, _societe as societe,
)

SOC = 'SOC-X'
N, N1 = ANNEE, ANNEE - 1
ADRESSE_LOG = '10 rue A 99100 Villefictive'

__all__ = ['SOC', 'N', 'N1', 'bien', 'depense', 'emprunt', 'locataire', 'loyers', 'sql', 'societe', 'adresse', 'preter',
           'rattacher', 'semer_x', 'semer_variante', 'ligne_cadre_iv', 'cellule', 'fiche_get', 'fiche_poster',
           'journal_rattachement']

def adresse(db, id_bien, texte):
    sql(db, "UPDATE biens SET adresse_complete = ? WHERE id_bien = ?", (texte, id_bien))

def preter(db, id_bien, debut, fin='', occupant='X.'):
    conn = sqlite3.connect(db)
    try:
        enregistrer_pret(conn, id_bien, debut, fin, occupant, None)
        conn.commit()
    finally:
        conn.close()

def rattacher(db, id_bien, id_principal):
    """Documentation retirée de la version publique."""
    sql(db, "UPDATE biens SET id_bien_principal = ? WHERE id_bien = ?", (id_principal, id_bien))

def semer_x(db, saisie_230=70000, avec_regul=True, commun=True, pret=True, societe_id=SOC):
    """Documentation retirée de la version publique."""
    societe(db, societe_id, associes=(('A1', 'A. Test', 50.0), ('A2', 'B. Test', 50.0)))
    sql(db, "UPDATE associes SET nb_parts = 50 WHERE id_societe = ?", (societe_id,))
    sql(db, "UPDATE societes SET nb_parts_total = 100 WHERE id_societe = ?", (societe_id,))
    sql(db, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', ?, '')",
        (str(N1),))

    bien(db, 'GAR', societe_id, 'Parking', 'Loué', usage='parking')
    bien(db, 'LOG', societe_id, 'Appartement', 'Loué')
    bien(db, 'B2', societe_id, 'Appartement', 'Loué')
    bien(db, 'B3', societe_id, 'Maison', 'Disponible')
    adresse(db, 'LOG', ADRESSE_LOG)
    adresse(db, 'GAR', ADRESSE_LOG)
    adresse(db, 'B2', '20 rue B 99100 Villefictive')
    adresse(db, 'B3', '30 rue C 99200 Bourg-Exemple')
    locataire(db, 'L-LOG', 'LOG', entree=f'{N1 - 1}-01-01')
    locataire(db, 'L-GAR', 'GAR', entree=f'{N1 - 1}-01-01')
    locataire(db, 'L-B2', 'B2', entree=f'{N1 - 1}-01-01')
    for an in (N1, N):
        loyers(db, 'L-LOG', range(1, 13), loyer=80000, annee=an)
        loyers(db, 'L-GAR', range(1, 13), loyer=8000, annee=an)
        loyers(db, 'L-B2', range(1, 13), loyer=60000, annee=an)
    depense(db, 'D-ASS-LOG', 'Assurance', 30000, f'{N}-03-01', societe_id, 'LOG')
    depense(db, 'D-TF-B2', 'Taxe foncière', 50000, f'{N}-10-15', societe_id, 'B2', part_teom=0)
    depense(db, 'D-TF-B3', 'Taxe foncière', 40000, f'{N}-10-15', societe_id, 'B3', part_teom=0)
    depense(db, 'D-COP-LOG', 'Charges de copropriété', 90000, f'{N}-05-01', societe_id, 'LOG')
    emprunt(db, societe_id, 'LOG', 200000)
    if commun:
        depense(db, 'D-TF-COM', 'Taxe foncière', 120000, f'{N}-10-16', societe_id, None, part_teom=0)
        depense(db, 'D-HON-COM', 'Frais de gestion', 60000, f'{N}-09-01', societe_id, None)
        depense(db, 'D-PNO-COM', 'Assurance', 30000, f'{N}-02-01', societe_id, None)
    if pret:
        preter(db, 'B3', f'{N}-01-01', '', 'X.')
    if avec_regul:
        depense(db, 'D-COP-N1', 'Charges de copropriété', 120000, f'{N1}-05-01', societe_id, 'LOG')
        sql(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
                "statut, date_reg, archive, total_decompte_syndic) VALUES ('REG-X', ?, 'L-LOG', 100000, 100000, 0, "
                "'Régularisé', '', 0, 80000)", (N1,))
        for ordre, (poste, rec, mt, qp, nat) in enumerate([('Honoraires syndic', 0, 50000, 50000, 'deductible'),
                                                           ('Travaux agrandissement', 0, 30000, 30000, 'non_deductible'),
                                                           ('ordures_menageres', 1, 20000, 20000, 'deductible')]):
            sql(db, "INSERT INTO regularisation_lignes (id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
                    "montant_total_syndic, quote_part_locataire, notes, nature_fiscale) VALUES ('REG-X', ?, ?, 1, '', ?, ?, ?, '', ?)",
                (ordre, poste, rec, mt, qp, nat))
    if saisie_230 is not None:
        from db.fiscal.refs_2072 import enregistrer_reintegration_copro
        enregistrer_reintegration_copro(societe_id, N, saisie_230)

def semer_variante(db, nom, societe_id=SOC):
    """Documentation retirée de la version publique."""
    if nom == 'GAR0':
        bien(db, 'GAR0', societe_id, 'Parking', 'Disponible', usage='parking')
        adresse(db, 'GAR0', ADRESSE_LOG)
        depense(db, 'D-TF-GAR0', 'Taxe foncière', 15000, f'{N}-10-15', societe_id, 'GAR0', part_teom=0)
    elif nom == 'APV':
        bien(db, 'APV', societe_id, 'Appartement', 'Disponible')
        adresse(db, 'APV', ADRESSE_LOG)
    elif nom == 'STV':
        bien(db, 'STV', societe_id, 'Studio', 'Disponible')
        adresse(db, 'STV', ADRESSE_LOG)
    elif nom == 'MAI2':
        bien(db, 'MAI2', societe_id, 'Maison', 'Disponible')
        adresse(db, 'MAI2', '31 rue C 99200 Bourg-Exemple')
        depense(db, 'D-TF-MAI2', 'Taxe foncière', 30000, f'{N}-10-15', societe_id, 'MAI2', part_teom=0)
        preter(db, 'MAI2', f'{N}-01-01', '', 'X.')
    elif nom == 'L-GAR2':
        locataire(db, 'L-GAR2', 'GAR', entree=f'{N}-07-01')
        loyers(db, 'L-GAR2', range(7, 13), loyer=100, annee=N)
    else:
        raise ValueError(nom)

def fiche_get(app, id_bien):
    """Documentation retirée de la version publique."""
    reponse = app.get(f'/biens/{id_bien}/modifier')
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

def fiche_poster(app, id_bien, retirer=(), **modifs):
    """Documentation retirée de la version publique."""
    from tests.test_arborescence_modifications_g import form
    donnees = dict(form(fiche_get(app, id_bien), 'adresse_numero_rue')['data'])
    for champ, valeur in (('adresse_numero_rue', '1 rue Test'), ('adresse_code_postal', '99100'), ('adresse_ville', 'Villefictive')):
        donnees[champ] = donnees.get(champ) or valeur
    donnees.update(modifs)
    for champ in retirer:
        donnees.pop(champ, None)
    return app.post(f'/biens/{id_bien}/modifier', data=donnees)

def journal_rattachement(db):
    """Documentation retirée de la version publique."""
    return sql(db, "SELECT entite_id, description, detail_avant, detail_apres FROM journal_audit "
                   "WHERE description LIKE 'Rattachement à l''immeuble%' ORDER BY id_action")

def ligne_cadre_iv(synthese, id_bien):
    """Documentation retirée de la version publique."""
    return next(i for i in synthese['immeubles'] if i['id_bien'] == id_bien)

def cellule(annexes, code_immeuble, code):
    """Documentation retirée de la version publique."""
    lignes = annexes['non_reparti'] if code_immeuble == '' else annexes['par_immeuble'][code_immeuble]
    return lignes[code]
