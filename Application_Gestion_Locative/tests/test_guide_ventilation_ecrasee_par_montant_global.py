"""Documentation retirée de la version publique."""
import sqlite3

import pytest

ANNEE = 2026
ID_SOC = "SOC-J2-VENTIL"
ID_BIEN = "BIEN-J2-VENTIL"

ID_LOC = "LOC-J2-RAVALEMENT"
NOM_LOC = "Ravalement Solange"
ID_REG = f"REG-{ANNEE}-{ID_LOC}"

QP_ASCENSEUR = 90000
QP_EAU = 30000
TOTAL_VENTILE = QP_ASCENSEUR + QP_EAU
CHARGES_APPELEES = 18000

def _seed(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI Ventilation J2', 0)", (ID_SOC,),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, '12 rue du Ravalement', 70000, 6000, 42.0, 'Loué', 0)""",
        (ID_BIEN, ID_SOC),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, charges_actuelles)
           VALUES (?, ?, ?, '2024-01-01', '', 'Actif',
                   70000, 6000, 70000, 70000, 6000)""",
        (ID_LOC, NOM_LOC, ID_BIEN),
    )
    for mois in range(1, 4):
        conn.execute(
            """INSERT OR IGNORE INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement)
               VALUES (?, ?, ?, 70000, 6000, 76000, 76000, 'Soldé')""",
            (f"TX-J2-{mois:02d}", f"{ANNEE}-{mois:02d}", ID_LOC),
        )
    conn.commit()
    conn.close()

def _creer_regularisation_ventilee():
    """Documentation retirée de la version publique."""
    from db.loyers import (sauvegarder_regularisations_groupees,
                           save_regularisation_lignes)
    sauvegarder_regularisations_groupees(ANNEE, [{
        'id_locataire':     ID_LOC,
        'charges_appelees': CHARGES_APPELEES,
        'charges_reelles':  TOTAL_VENTILE,
        'statut':           'A régulariser',
        'notes':            '',
    }])
    total = save_regularisation_lignes(ID_REG, [
        {'poste': 'ascenseur',  'montant_total_syndic': 900000,
         'quote_part_locataire': QP_ASCENSEUR, 'recuperable': 1, 'ordre': 0},
        {'poste': 'eau_froide', 'montant_total_syndic': 300000,
         'quote_part_locataire': QP_EAU, 'recuperable': 1, 'ordre': 1},
    ])

    assert total == TOTAL_VENTILE

def _creer_regularisation_ravalement():
    """Documentation retirée de la version publique."""
    from db.loyers import (sauvegarder_regularisations_groupees,
                           save_regularisation_lignes)
    sauvegarder_regularisations_groupees(ANNEE, [{
        'id_locataire':     ID_LOC,
        'charges_appelees': CHARGES_APPELEES,
        'charges_reelles':  0,
        'statut':           'A régulariser',
        'notes':            '',
    }])
    total = save_regularisation_lignes(ID_REG, [
        {'poste': 'Ravalement (art. 606)', 'montant_total_syndic': 4000000,
         'quote_part_locataire': 400000, 'recuperable': 0, 'ordre': 0},
        {'poste': 'Honoraires syndic', 'montant_total_syndic': 200000,
         'quote_part_locataire': 20000, 'recuperable': 0, 'ordre': 1},
    ])
    assert total == 0, "le semis du ravalement n'est pas entierement non recuperable"

def _etat(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    reel = conn.execute(
        "SELECT charges_reelles FROM regularisations_charges WHERE id_reg=?",
        (ID_REG,),
    ).fetchone()
    lignes = conn.execute(
        "SELECT quote_part_locataire FROM regularisation_lignes WHERE id_reg=?",
        (ID_REG,),
    ).fetchall()
    conn.close()
    return (
        reel[0] if reel else None,
        len(lignes),
        sum(l[0] for l in lignes),
    )

def _post_guide(client, cr_euros, confirmer_remplacement=None,
                notes='', statut='A régulariser', date_reg=None):
    """Documentation retirée de la version publique."""
    data = {
        'annee':                    str(ANNEE),
        'id_locataire':             [ID_LOC],
        f'ca_{ID_LOC}':             str(CHARGES_APPELEES),
        f'cr_{ID_LOC}':             str(cr_euros),
        f'statut_{ID_LOC}':         statut,
        f'notes_{ID_LOC}':          notes,
        f'id_reg_{ID_LOC}':         ID_REG,
    }
    if confirmer_remplacement is not None:
        data[f'remplacer_ventilation_{ID_LOC}'] = confirmer_remplacement
    if date_reg is not None:
        data['date_reg'] = date_reg
    return client.post('/regularisation/guide', data=data, follow_redirects=True)

def _temoins(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    row = conn.execute(
        "SELECT notes, statut FROM regularisations_charges WHERE id_reg=?",
        (ID_REG,),
    ).fetchone()
    conn.close()
    return (row[0], row[1]) if row else (None, None)

def test_guide_sans_confirmation_ne_touche_pas_une_regularisation_ventilee(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    resp = _post_guide(app_test, 5000)
    assert resp.status_code == 200

    reel, nb_lignes, somme = _etat(db_test)

    assert reel == TOTAL_VENTILE, (
        "le guide a écrasé le total d'une régularisation ventilée sans "
        "confirmation"
    )
    assert nb_lignes == 2
    assert somme == TOTAL_VENTILE

    assert reel == somme

    html = resp.get_data(as_text=True)
    assert NOM_LOC in html, "la ligne écartée n'est pas nommée"

def test_guide_avec_confirmation_remplace_la_ventilation_par_le_montant_global(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    resp = _post_guide(app_test, 5000, confirmer_remplacement='1')
    assert resp.status_code == 200

    reel, nb_lignes, somme = _etat(db_test)
    assert reel == 500000, "le montant global confirmé n'a pas été enregistré"
    assert nb_lignes == 0, (
        "les postes détaillés survivent au remplacement — le décompte du "
        "locataire porterait un tableau à 1 200 € sous un total de 5 000 €"
    )
    assert somme == 0

def test_guide_confirmation_tolere_la_valeur_on_du_navigateur(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    resp = _post_guide(app_test, 5000, confirmer_remplacement='on')
    assert resp.status_code == 200

    reel, nb_lignes, _ = _etat(db_test)
    assert reel == 500000
    assert nb_lignes == 0

def test_guide_montant_inchange_n_exige_aucune_confirmation(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    resp = _post_guide(app_test, '1200,00',
                       notes='TEMOIN-ECRITURE', statut='Régularisé', date_reg='2026-05-20')
    assert resp.status_code == 200

    reel, nb_lignes, somme = _etat(db_test)
    assert reel == TOTAL_VENTILE
    assert nb_lignes == 2, "un renvoi à l'identique a effacé la ventilation"
    assert somme == TOTAL_VENTILE

    notes, statut = _temoins(db_test)
    assert notes == 'TEMOIN-ECRITURE' and statut == 'Régularisé', (
        "la ligne n'a PAS ete reecrite : elle a ete refusee en silence. Un "
        "refus sur la PRESENCE d'une ventilation rend impossible tout "
        "enregistrement de l'annee pour chaque locataire ventile."
    )

def test_ravalement_article_606_reste_enregistrable_sans_rien_effacer(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ravalement()

    data = {
        'annee':                     str(ANNEE),
        'id_locataire':              [ID_LOC],
        f'ca_{ID_LOC}':              str(CHARGES_APPELEES),
        f'cr_{ID_LOC}':              '0',
        f'statut_{ID_LOC}':          'Régularisé',
        f'notes_{ID_LOC}':           'TEMOIN-606',
        f'id_reg_{ID_LOC}':          ID_REG,
        f'confirmer_zero_{ID_LOC}':  'on',
        'date_reg':                  '2026-05-20',
    }
    resp = app_test.post('/regularisation/guide', data=data,
                         follow_redirects=True)
    assert resp.status_code == 200

    notes, statut = _temoins(db_test)
    assert notes == 'TEMOIN-606' and statut == 'Régularisé', (
        "le ravalement art. 606 a ete REFUSE alors que son sous-total "
        "recuperable (0) n'a pas bouge : la garde somme les postes NON "
        "recuperables, et la seule sortie offerte effacerait la matiere de la "
        "case D3 du 2072"
    )
    reel, nb_lignes, somme = _etat(db_test)
    assert reel == 0
    assert nb_lignes == 2, "la ventilation du ravalement a ete effacee"
    assert somme == 420000

def test_guide_reste_libre_sur_une_regularisation_sans_ventilation(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    from db.loyers import sauvegarder_regularisations_groupees
    sauvegarder_regularisations_groupees(ANNEE, [{
        'id_locataire':     ID_LOC,
        'charges_appelees': CHARGES_APPELEES,
        'charges_reelles':  TOTAL_VENTILE,
        'statut':           'A régulariser',
        'notes':            '',
    }])

    resp = _post_guide(app_test, 5000)
    assert resp.status_code == 200

    reel, nb_lignes, _ = _etat(db_test)
    assert reel == 500000, "le guide ne peut plus faire son travail habituel"
    assert nb_lignes == 0
