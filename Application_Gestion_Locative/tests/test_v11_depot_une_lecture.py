"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.operations import calculer_solde_tout_compte

LOC = 'loc_depot'
SANS_EDL = ("Aucun état des lieux de sortie enregistré. "
            "Retenue dégradations fixée à 0 — veuillez effectuer l'EDL avant la sortie.")
NON_DETAILLEE = ("Bilan à vérifier : la déduction de 400,00\u00a0€ n'est pas détaillée. "
                 "Détaillez-la sur l'écran de sortie du locataire.")

def _ecrire(db, requete, valeurs=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, valeurs)
        conn.commit()
    finally:
        conn.close()

def _semer(db, restitution):
    """Documentation retirée de la version publique."""
    _ecrire(db, "INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_depot', 'SCI Fictive', 0)")
    _ecrire(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, regime_location, gestion_deleguee, archive) "
                "VALUES ('bien_depot', 'soc_depot', '1 rue Fictive', 40, 'Vide', 1, 0)")
    _ecrire(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, "
                "loyer_hc_bail, charges_bail, depot_garantie, solde_ouverture) "
                "VALUES (?, 'Locataire Fictif', 'bien_depot', '2025-01-01', 'Actif', 70000, 6000, 56000, 0)", (LOC,))
    if restitution is not None:
        champs = {'id_restitution': 'r1', 'id_locataire': LOC, 'depot_initial': restitution['montant_dg'], **restitution}
        _ecrire(db, f"INSERT INTO restitutions_dg ({', '.join(champs)}) VALUES ({', '.join('?' * len(champs))})",
                tuple(champs.values()))

def _retenues(dg, loyers=0, degradations=0, nettoyage=0, autres=0, total=0, restitue=0, avertissement=None, deductions=0,
              motif='', afficher=False, rendu=0, date_rendu=''):
    return {'dg_initial': dg, 'retenue_loyers': loyers, 'retenue_degradations': degradations,
            'retenue_nettoyage': nettoyage, 'retenue_autres': autres, 'total_retenues': total, 'montant_restitue': restitue,
            'deja_rendu': rendu, 'date_rendu': date_rendu, 'provision_gardee': 0,
            'avertissement_edl': avertissement, 'deductions': deductions, 'motif_deductions': motif,
            'deduction_a_afficher': afficher}

SANS_RESTITUTION = (_retenues(56000, restitue=56000, avertissement=SANS_EDL), 56000, 'bailleur_doit', None)

CAS = {
    'sans_restitution': (None, *SANS_RESTITUTION),
    'retenue_entiere': (
        {'montant_dg': 56000, 'retenue_loyers': 56000, 'deductions': 56000, 'motif_deductions': 'Loyers', 'statut': 'En cours'},
        _retenues(56000, loyers=56000, total=56000, deductions=56000, motif='Loyers'), 56000, 'bailleur_doit', None),
    'retenue_partielle_en_cours': (
        {'montant_dg': 50000, 'retenue_loyers': 30000, 'retenue_degradations': 10000, 'deductions': 40000,
         'montant_restitue': 10000, 'statut': 'En cours'},
        _retenues(50000, loyers=30000, degradations=10000, total=40000, restitue=10000, deductions=40000),
        40000, 'bailleur_doit', None),
    'restitue': (
        {'montant_dg': 56000, 'retenue_nettoyage': 5000, 'retenue_autres': 1000, 'deductions': 6000,
         'montant_restitue': 50000, 'date_restitution': '2026-04-15', 'statut': 'Restitué'},
        _retenues(56000, nettoyage=5000, autres=1000, total=6000, restitue=50000, deductions=6000, rendu=50000,
                  date_rendu='15/04/2026'),
        0, 'solde', None),
    'deduction_non_detaillee': (
        {'montant_dg': 56000, 'deductions': 40000, 'montant_restitue': 16000, 'statut': 'En cours'},
        _retenues(56000, total=40000, restitue=16000, deductions=40000, afficher=True), None, 'a_verifier', NON_DETAILLEE),
    'revenu_apres_un_ancien_sejour': (
        {'montant_dg': 40000, 'retenue_loyers': 40000, 'deductions': 40000, 'date_remise_cles': '2024-06-30',
         'statut': 'Restitué'},
        *SANS_RESTITUTION),
}

@pytest.mark.parametrize('cas', list(CAS))
def test_le_solde_de_sortie_ne_change_pas(db_test, cas):
    restitution, retenues, solde, sens, diagnostic = CAS[cas]
    _semer(db_test, restitution)

    assert calculer_solde_tout_compte(LOC, '2026-03-31') == {
        'id_locataire': LOC,
        'date_sortie': '2026-03-31',
        'loyer_appele': 76000,
        'date_due': '2026-03-31',
        'raison_due': 'depart',
        'point_due': '',
        'loyers_ramenes': [],
        'loyers_apres_depart': [],
        'loyers_trop_courts': [],
        'mois_manquants': {'manquants': [], 'annules': [], 'avant_premier': None, 'refus': None},
        'prorata': {'mois_sortie': '2026-03', 'nb_jours_occupes': 31, 'nb_jours_mois': 31, 'premier_jour': 1,
                    'dernier_jour': 31, 'loyer_prorata': 70000, 'charges_prorata': 6000, 'trop_percu_mois': 0},
        'bilan_flux': {'total_appele': 0, 'total_encaisse': 0, 'solde_ouverture': 0, 'solde': 0, 'detail_mois': [],
                       'reste_ouverture': 0, 'restitutions': [], 'total_restitution': 0, 'total_du': 0, 'credit': 0},
        'regularisation': {'charges_appelees': 0, 'charges_reelles': 0, 'ecart': 0, 'annee': 2026, 'montant_regul': 0,
                           'en_attente': True, 'a_refaire': '', 'a_verifier': '', 'id_reg': '', 'ecart_compte': 0, 'paye': 0,
                           'paiements': [], 'sans_objet': False},
        'retenues_dg': retenues,
        'synthese': {'diagnostic': diagnostic, 'question': None, 'solde_final': solde, 'sens': sens, 'penalite_retard_dg': 0,
                     'penalite_retard_dg_nb_mois': 0, 'penalite_retard_dg_erreur': None,
                     'penalite_retard_dg_a_verifier': None, 'penalite_retard_dg_hors_loi_89': None,
                     'penalite_retard_dg_repli': False},
    }
