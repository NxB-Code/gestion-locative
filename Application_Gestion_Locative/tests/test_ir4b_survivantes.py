"""Documentation retirée de la version publique."""
import sqlite3

from db.fiscal import get_synthese_2072, refs_2072
from db.fiscal.moteur_ir import calculer_ir, resultat_ir
from tests.ir4_outils import N, N1, SOC, depense, locataire, rattacher, semer_variante, semer_x, sql

def _vide(annexes, code):
    return next(v for v in annexes['immeubles_vides'] if v['id_bien'] == code)

def test_b13_le_detail_250_du_tableau_d_emprunt_porte_les_interets_et_l_assurance(db_test):
    """Documentation retirée de la version publique."""
    semer_x(db_test)
    conn = sqlite3.connect(db_test)
    try:
        ide = conn.execute("INSERT INTO emprunts (id_societe, id_bien, libelle, capital_emprunte) "
                           "VALUES (?, NULL, 'Prêt société', 10000000)", (SOC,)).lastrowid
        conn.execute("INSERT INTO emprunt_echeances (id_emprunt, date_echeance, capital, interets, assurance, restant_du) "
                     "VALUES (?, ?, 10000000, 123456, 8765, 0)", (ide, f'{N}-06-20'))
        conn.commit()
    finally:
        conn.close()
    detail = calculer_ir(SOC, N)['charges_societe']
    tableaux = [e for e in detail if e['origine'] == 'tableau_emprunt' and e['code'] == '250']

    assert [e['montant'] for e in tableaux] == [132221]
    assert tableaux[0]['id'] == f'{SOC}|{N}' and tableaux[0]['repartissable'] is True

def test_d04_une_societe_hors_ir_n_a_pas_de_logement_candidat(db_test):
    """Documentation retirée de la version publique."""
    semer_x(db_test)
    semer_variante(db_test, 'APV')
    calcul = resultat_ir(SOC, N)
    en_ir = refs_2072._immeubles_et_tiers(SOC, N, calcul)[4]
    assert (_vide(en_ir, 'APV')['a_un_logement'], _vide(en_ir, 'APV')['id_bien_fiche']) == (True, 'APV')
    sql(db_test, "UPDATE societes SET regime_fiscal = 'IS' WHERE id_societe = ?", (SOC,))
    hors_ir = refs_2072._immeubles_et_tiers(SOC, N, calcul)[4]
    vide = _vide(hors_ir, 'APV')
    assert (vide['a_un_logement'], vide['id_bien_fiche']) == (False, None)
    assert hors_ir['date_decide'] is False

def test_d05_la_date_d_un_logement_archive_n_est_pas_lue(db_test):
    """Documentation retirée de la version publique."""
    semer_x(db_test)
    semer_variante(db_test, 'GAR0')
    semer_variante(db_test, 'APV')
    rattacher(db_test, 'APV', 'GAR0')
    sql(db_test, "UPDATE biens SET destine_location_depuis = ?, archive = 1 WHERE id_bien = 'APV'", (f'{N}-03-01',))
    annexes = refs_2072._immeubles_et_tiers(SOC, N, resultat_ir(SOC, N))[4]
    vide = _vide(annexes, 'GAR0')
    assert (vide['a_un_logement'], vide['id_bien_fiche'], vide['par_date'], vide['date_offre'], vide['statut']) == (
        False, None, False, '', 'a_renseigner')
    assert annexes['date_decide'] is False

def test_d08_le_lecteur_d_occupation_n_est_pas_appele_sans_charge_repartissable(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    appels = []
    reel = refs_2072.biens_sans_occupation

    def espion(*args, **kwargs):
        appels.append(args)
        return reel(*args, **kwargs)

    monkeypatch.setattr(refs_2072, 'biens_sans_occupation', espion)
    semer_x(db_test, commun=False)
    semer_variante(db_test, 'APV')
    carte = get_synthese_2072(SOC, N)['charges_communes']
    assert appels == []
    assert (carte['immeubles_vides'], carte['date_decide']) == ([], False)
    depense(db_test, 'D-COM-D08', 'Assurance', 30000, f'{N}-02-01', SOC, None)
    carte = get_synthese_2072(SOC, N)['charges_communes']
    assert len(appels) == 1 and [v['id_bien'] for v in carte['immeubles_vides']] == ['APV']

def test_d15_un_candidat_occupe_d_apres_la_lecture_recoit_sa_part_de_charges(db_test):
    """Documentation retirée de la version publique."""
    semer_x(db_test)
    semer_variante(db_test, 'APV')
    locataire(db_test, 'L-APV', 'APV', entree=f'{N1 - 1}-01-01')
    carte = get_synthese_2072(SOC, N)['charges_communes']
    taxe = next(c for c in carte['charges'] if c['id'] == 'D-TF-COM')
    assert taxe['parts'] == {'APV': 24000, 'B2': 24000, 'GAR': 24000, 'LOG': 24000}
    assert {k: v for k, v in carte['non_attribue'].items() if v} == {'prete': 42000}
    assert carte['immeubles_vides'] == []
