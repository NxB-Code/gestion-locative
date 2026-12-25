"""Documentation retirée de la version publique."""
import pytest

from db.fiscal.moteur_ir import calculer_ir
from db.nature_travaux import NATURE_EXCLUE
from tests.ir4_outils import N, SOC, bien, depense, emprunt, preter, rattacher, semer_variante, semer_x, societe, sql

CODES_DETAIL = ('221', '223', '224', '225', '227', '229', '230', '250')
TEXTE_T_K = ("Charges sans bien ({montant}) dans une société qui prête un bien gratuitement : elles restent déduites en "
             "entier, sans retirer la part du bien prêté, qui n'est pas déductible. Affectez à son bien chaque "
             "dépense qui ne concerne qu'un bien, et au bien prêté celles qui ne concernent que lui : elles ne "
             "seront plus déduites pour la période du prêt. Pour une charge commune à plusieurs biens, répartissez-la "
             "entre les biens (Dépenses, bouton « Répartir une facture ») : la part du bien prêté ne sera plus "
             "déduite pour la période du prêt. Pour la période du prêt, la taxe foncière, l'assurance, la "
             "copropriété et les intérêts sont retirés au prorata des jours prêtés, quelle que soit leur date de "
             "paiement ; les travaux et les frais de gestion (hors honoraires du gestionnaire) payés pendant le prêt "
             "sont retirés en entier, ceux payés en dehors restent déduits.")

def _entree(code, ident, montant, date, origine='depense', libelle='Libelle', repartissable=True, motif=''):
    return {'origine': origine, 'id': ident, 'code': code, 'montant': montant, 'date': date, 'libelle': libelle,
            'repartissable': repartissable, 'motif': motif}

REGULARISATION = _entree('230', f'{SOC}|{N}', 70000, '', origine='regularisation',
                         libelle='Réintégration des provisions de copropriété (ligne 230)',
                         repartissable=False, motif='regularisation')
COMMUN_BASE = [_entree('221', 'D-HON-COM', 60000, f'{N}-09-01'),
               _entree('223', 'D-PNO-COM', 30000, f'{N}-02-01'),
               _entree('227', 'D-TF-COM', 120000, f'{N}-10-16'),
               REGULARISATION]

def _identite(calcul):
    """Documentation retirée de la version publique."""
    detail = calcul['charges_societe']
    assert {e['code'] for e in detail} <= set(CODES_DETAIL)
    for code in CODES_DETAIL:
        somme = sum(e['montant'] for e in detail if e['code'] == code)
        assert somme == calcul['par_bien'][''][code] - calcul['reste_arrondi'].get(code, 0), code

def _semer_autre_societe(db):
    """Documentation retirée de la version publique."""
    semer_x(db)
    societe(db, 'SOC-AUT')
    bien(db, 'AUT', 'SOC-AUT', 'Local commercial', 'Loué', usage='commercial')
    depense(db, 'D-AUT-ASS', 'Assurance', 5000, f'{N}-03-03', SOC, 'AUT')
    depense(db, 'D-AUT-TF', 'Taxe foncière', 7000, f'{N}-10-17', SOC, 'AUT', part_teom=1000)
    depense(db, 'D-AUT-COP', 'Charges de copropriété', 9000, f'{N}-05-05', SOC, 'AUT')
    depense(db, 'D-AUT-GES', 'Frais de gestion', 3000, f'{N}-04-04', SOC, 'AUT')
    depense(db, 'D-AUT-TRV', 'Travaux / Entretien', 4000, f'{N}-06-06', SOC, 'AUT')
    depense(db, 'D-AUT-AME', 'Travaux / Entretien', 6000, f'{N}-06-07', SOC, 'AUT')
    sql(db, "UPDATE depenses SET nature_travaux = 'amelioration' WHERE id_depense = 'D-AUT-AME'")
    sql(db, "INSERT INTO constats_charges_non_recuperees (id_societe, id_bien, id_locataire, annee, motif, "
            "date_evenement, montant, date_saisie) VALUES (?, 'AUT', NULL, ?, 'vacance', ?, 2500, ?)",
        (SOC, N, f'{N}-12-31', f'{N}-12-31'))

def _semer_emprunt_societe(db):
    """Documentation retirée de la version publique."""
    semer_x(db)
    emprunt(db, SOC, None, 123456)
    depense(db, 'D-INT-COM', "Intérêts d'emprunt", 77700, f'{N}-04-20', SOC, None)
    depense(db, 'D-ASS-EMP', 'Assurance emprunteur', 8000, f'{N}-05-10', SOC, None)
    depense(db, 'D-FRAIS-EMP', "Frais d'emprunt", 2000, f'{N}-06-11', SOC, None)

def _semer_travaux_construction(db):
    semer_x(db)
    depense(db, 'D-TRV-CONS', 'Travaux / Entretien', 250000, f'{N}-03-03', SOC, None)
    sql(db, "UPDATE depenses SET nature_travaux = ? WHERE id_depense = 'D-TRV-CONS'", (NATURE_EXCLUE,))
    depense(db, 'D-TRV-OK', 'Travaux / Entretien', 40000, f'{N}-03-04', SOC, None)

def _semer_copro_fonds(db):
    semer_x(db)
    depense(db, 'D-COP-SANS', 'Charges de copropriété', 80000, f'{N}-06-01', SOC, None)
    sql(db, "UPDATE depenses SET part_fonds_travaux = 20000 WHERE id_depense = 'D-COP-SANS'")
    depense(db, 'D-COP-SANS2', 'Charges de copropriété', 5000, f'{N}-06-02', SOC, None)

def _avec(variante):
    def semer(db):
        semer_x(db)
        semer_variante(db, variante)
    return semer

def _rattache(db):
    semer_x(db)
    rattacher(db, 'GAR', 'LOG')

SEMIS_C14 = {
    'base': semer_x,
    'sans_commun': lambda db: semer_x(db, commun=False),
    'sans_pret': lambda db: semer_x(db, pret=False),
    'rattache': _rattache,
    'gar0': _avec('GAR0'),
    'apv': _avec('APV'),
    'mai2': _avec('MAI2'),
    'autre_societe': _semer_autre_societe,
    'emprunt_societe': _semer_emprunt_societe,
    'travaux_construction': _semer_travaux_construction,
    'copro_fonds': _semer_copro_fonds,
}

def test_c14_il_y_a_onze_semis():
    assert len(SEMIS_C14) == 11

@pytest.mark.parametrize('nom', sorted(SEMIS_C14))
def test_c14_identite_du_detail_sur_chaque_semis(db_test, nom):
    SEMIS_C14[nom](db_test)
    calcul = calculer_ir(SOC, N)
    _identite(calcul)
    assert calcul['charges_societe'], nom

def test_detail_du_semis_de_base_ecrit_a_la_main(db_test):
    semer_x(db_test)
    assert calculer_ir(SOC, N)['charges_societe'] == COMMUN_BASE

def test_sans_charge_commune_il_ne_reste_que_la_regularisation(db_test):
    semer_x(db_test, commun=False)
    assert calculer_ir(SOC, N)['charges_societe'] == [REGULARISATION]

def test_sans_regularisation_aucune_entree_de_230(db_test):
    semer_x(db_test, avec_regul=False, saisie_230=None)
    assert [e['code'] for e in calculer_ir(SOC, N)['charges_societe']] == ['221', '223', '227']

def test_emprunt_de_la_societe_la_depense_remplacee_est_exclue_les_autres_restent(db_test):
    _semer_emprunt_societe(db_test)
    detail = calculer_ir(SOC, N)['charges_societe']
    assert [e for e in detail if e['code'] == '250'] == [
        _entree('250', f'{SOC}|{N}', 123456, '', origine='tableau_emprunt',
                libelle="Intérêts et assurance de l'emprunt (tableau d'amortissement)"),
        _entree('250', 'D-ASS-EMP', 8000, f'{N}-05-10', libelle='Libelle'),
        _entree('250', 'D-FRAIS-EMP', 2000, f'{N}-06-11', libelle='Libelle')]
    assert 'D-INT-COM' not in [e['id'] for e in detail]

def test_b05_la_regle_des_remplacees_vaut_pour_le_bien_et_la_categorie_ensemble(db_test):
    """Documentation retirée de la version publique."""
    semer_x(db_test)
    societe(db_test, 'SOC-AUT')
    bien(db_test, 'AUT1', 'SOC-AUT', 'Local commercial', 'Loué', usage='commercial')
    depense(db_test, 'D-INT-LOG', "Intérêts d'emprunt", 40000, f'{N}-03-15', SOC, 'LOG')
    depense(db_test, 'D-INT-AUT1', "Intérêts d'emprunt", 30000, f'{N}-05-02', SOC, 'AUT1')
    depense(db_test, 'D-INT-SANS', "Intérêts d'emprunt", 77700, f'{N}-04-20', SOC, None)
    detail = calculer_ir(SOC, N)['charges_societe']
    depenses_250 = [e for e in detail if e['code'] == '250' and e['origine'] == 'depense']
    assert depenses_250 == [
        _entree('250', 'D-INT-SANS', 77700, f'{N}-04-20', libelle='Libelle'),
        _entree('250', 'D-INT-AUT1', 30000, f'{N}-05-02', libelle='Libelle', repartissable=False, motif='autre_societe')]
    assert 'D-INT-LOG' not in [e['id'] for e in detail]

def test_travaux_de_construction_nets_a_zero_aucune_ligne(db_test):
    _semer_travaux_construction(db_test)
    assert [e for e in calculer_ir(SOC, N)['charges_societe'] if e['code'] == '224'] == [
        _entree('224', 'D-TRV-OK', 40000, f'{N}-03-04')]

def test_copropriete_le_fonds_de_travaux_est_retire_du_detail(db_test):
    _semer_copro_fonds(db_test)
    assert [e for e in calculer_ir(SOC, N)['charges_societe'] if e['code'] == '229'] == [
        _entree('229', 'D-COP-SANS', 60000, f'{N}-06-01'),
        _entree('229', 'D-COP-SANS2', 5000, f'{N}-06-02')]

def test_bien_d_une_autre_societe_jamais_repartissable(db_test):
    _semer_autre_societe(db_test)
    detail = calculer_ir(SOC, N)['charges_societe']
    de_l_autre = [e for e in detail if e['motif'] == 'autre_societe']
    assert [(e['code'], e['id'], e['montant'], e['repartissable']) for e in de_l_autre] == [
        ('221', 'D-AUT-GES', 3000, False), ('223', 'D-AUT-ASS', 5000, False), ('224', 'D-AUT-TRV', 4000, False),
        ('225', 1, 2500, False), ('227', 'D-AUT-TF', 6000, False), ('229', 'D-AUT-COP', 9000, False)]
    assert 'D-AUT-AME' not in [e['id'] for e in detail]
    assert [e for e in detail if e['origine'] == 'constat'][0]['libelle'] == 'Charges non récupérées (vacance)'

    assert all(e['repartissable'] for e in detail if e['motif'] == '')

def test_constat_et_regularisation_ne_sont_pas_repartissables(db_test):
    semer_x(db_test)
    sql(db_test, "INSERT INTO constats_charges_non_recuperees (id_societe, id_bien, id_locataire, annee, motif, "
                 "date_evenement, montant, date_saisie) VALUES (?, '', NULL, ?, 'vacance', ?, 1800, ?)",
        (SOC, N, f'{N}-12-31', f'{N}-12-31'))
    detail = calculer_ir(SOC, N)['charges_societe']
    assert [(e['origine'], e['montant'], e['repartissable'], e['motif']) for e in detail if e['code'] in ('225', '230')] == [
        ('constat', 1800, False, 'constat'), ('regularisation', 70000, False, 'regularisation')]

def test_detail_trie_par_ligne_date_puis_identifiant(db_test):
    semer_x(db_test)
    depense(db_test, 'D-B', 'Frais de gestion', 100, f'{N}-09-01', SOC, None)
    depense(db_test, 'D-A', 'Frais de gestion', 200, f'{N}-09-01', SOC, None)
    depense(db_test, 'D-C', 'Frais de gestion', 300, f'{N}-01-01', SOC, None)
    assert [e['id'] for e in calculer_ir(SOC, N)['charges_societe'] if e['code'] == '221'] == [
        'D-C', 'D-A', 'D-B', 'D-HON-COM']

def test_montants_en_centimes_entiers_et_entree_nulle_non_ecrite(db_test):
    """Documentation retirée de la version publique."""
    _semer_autre_societe(db_test)
    detail = calculer_ir(SOC, N)['charges_societe']
    assert all(type(e['montant']) is int and e['montant'] != 0 for e in detail)

def test_tous_les_biens_pretes_la_part_societe_est_retiree_liste_vide(db_test):
    societe(db_test, SOC, associes=(('A1', 'A. Test', 100.0),))
    bien(db_test, 'SEUL', SOC, 'Maison', 'Disponible')
    preter(db_test, 'SEUL', f'{N}-01-01', '', 'X.')
    depense(db_test, 'D-SANS', 'Frais de gestion', 7000, f'{N}-04-01', SOC, None)
    calcul = calculer_ir(SOC, N)
    assert calcul['par_bien'][''] ['221'] == 0
    assert calcul['charges_societe'] == []

def test_point_7_a1_un_bien_d_identifiant_vide_ne_casse_pas_l_identite(db_test):
    """Documentation retirée de la version publique."""
    semer_x(db_test)
    bien(db_test, '', SOC, 'Appartement', 'Loué')
    depense(db_test, 'D-VIDE', 'Assurance', 4000, f'{N}-08-08', SOC, '')
    calcul = calculer_ir(SOC, N)
    _identite(calcul)
    assert 'D-VIDE' in [e['id'] for e in calcul['charges_societe']]

def test_point_7_a1_honoraires_et_travaux_sans_bien_ne_sont_jamais_lus(db_test):
    """Documentation retirée de la version publique."""
    semer_x(db_test)
    avant = calculer_ir(SOC, N)
    sql(db_test, "INSERT INTO travaux (id_travaux, id_bien, date_debut, date_fin, description, montant_ttc, statut, "
                 "deductible, archive, date_paiement, amortissable) VALUES ('T-SANS', NULL, ?, ?, 'Chantier', 90000, "
                 "'Terminé', 1, 0, ?, 0)", (f'{N}-03-01', f'{N}-03-15', f'{N}-03-15'))
    sql(db_test, "INSERT INTO versements_gestionnaire (id_versement, id_bien, date_versement, periode_debut, periode_fin, "
                 "loyer_brut_encaisse, honoraires_gestionnaire, autres_retenues, montant_net_recu) "
                 "VALUES ('V-SANS', 'BIEN-INEXISTANT', ?, ?, ?, 100000, 50000, 0, 50000)",
        (f'{N}-04-05', f'{N}-03-01', f'{N}-03-31'))
    apres = calculer_ir(SOC, N)
    assert apres['par_bien'][''] == avant['par_bien']['']
    assert apres['charges_societe'] == avant['charges_societe']

def test_t_k_message_exact_et_reste_du_point_intact(db_test):
    semer_x(db_test)
    points = [a for a in calculer_ir(SOC, N)['temoins']['alertes_provisoires'] if a['code'] == 'charges_societe_a_affecter']
    assert len(points) == 1
    point = points[0]
    assert point['message'] == TEXTE_T_K.format(montant='2\xa0100,00\xa0€')
    assert (point['nombre'], point['montant'], point['libelle_lien']) == (1, 210000, 'Affecter les dépenses')
    assert point['lien'] == f'/depenses?id_societe={SOC}&annee={N}'
    assert set(point) == {'code', 'nombre', 'montant', 'message', 'lien', 'libelle_lien'}

def test_t_k_ne_contient_ni_regle_ni_annee_ni_ancien_conseil(db_test):
    semer_x(db_test)
    message = next(a['message'] for a in calculer_ir(SOC, N)['temoins']['alertes_provisoires']
                   if a['code'] == 'charges_societe_a_affecter')
    assert 'règle' not in message and str(N) not in message and 'au hasard' not in message
