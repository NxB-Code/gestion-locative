"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.fonds_travaux_copro import PartFondsInvalide, enregistrer_parts_fonds_travaux, valider_part_fonds
from db.fiscal._commun import REGIME_BIC_IS, REGIME_FONCIER, _depenses_reelles_par_case
from tests.ir1_outils import BIEN_A, SOC, annee_n, annee_n1, depense, semer_s_ir1, semer_societe, sql

def _conn(db):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    return conn

def _part(db, ident):
    return sql(db, 'SELECT part_fonds_travaux FROM depenses WHERE id_depense = ?', (ident,))[0][0]

def _journal(db):
    return sql(db, "SELECT entite_id, detail_avant, detail_apres FROM journal_audit WHERE type_action = 'part_fonds_travaux' "
                   "ORDER BY id_action")

@pytest.mark.parametrize('texte, montant, attendu', [
    ('', 1000, None), ('   ', 1000, None), (None, 1000, None),
    ('0', 1000, 0), ('0,00', 1000, 0), ('12,34', 5000, 1234), ('10', 1000, 1000), ('10,00', 1000, 1000),
])
def test_valider_part_fonds_acceptees(texte, montant, attendu):
    assert valider_part_fonds(texte, montant) == attendu

@pytest.mark.parametrize('texte, montant, morceau', [
    ('abc', 1000, "n'est pas un montant lisible"),
    ('-0,01', 1000, 'ne peut pas être négative'),
    ('10,01', 1000, 'dépasse le montant de la dépense'),
])
def test_valider_part_fonds_refusees_avec_un_message_qui_dit_quoi_faire(texte, montant, morceau):
    with pytest.raises(PartFondsInvalide) as e:
        valider_part_fonds(texte, montant)
    assert morceau in str(e.value)

def test_enregistre_corrige_vide_et_journalise_les_seuls_changements(db_test):
    semer_s_ir1(db_test)
    conn = _conn(db_test)
    annees = enregistrer_parts_fonds_travaux(conn, SOC, annee_n1(), [('D-IR1-01', '70,03', 61001),
                                                         ('D-IR1-02', '45,51', 43337),
                                                         ('D-IR1-03', '', 58999)])
    conn.commit()
    conn.close()
    assert annees == [annee_n1()]
    assert (_part(db_test, 'D-IR1-01'), _part(db_test, 'D-IR1-02'), _part(db_test, 'D-IR1-03')) == (7003, 4551, None)
    journal = _journal(db_test)
    assert [j[0] for j in journal] == ['D-IR1-02', 'D-IR1-03']
    assert journal[0][1:] == ('{"part_fonds_travaux": null}', '{"part_fonds_travaux": 4551}')
    assert journal[1][1:] == ('{"part_fonds_travaux": 6997}', '{"part_fonds_travaux": null}')

def test_tout_ou_rien_une_saisie_invalide_n_ecrit_rien(db_test):
    semer_s_ir1(db_test)
    conn = _conn(db_test)
    with pytest.raises(PartFondsInvalide):
        enregistrer_parts_fonds_travaux(conn, SOC, annee_n1(), [('D-IR1-02', '45,51', 43337), ('D-IR1-04', 'abc', 41663)])
    conn.close()
    assert _part(db_test, 'D-IR1-02') is None and _journal(db_test) == []

def test_aucun_commit_dans_le_module(db_test):
    semer_s_ir1(db_test)
    conn = _conn(db_test)
    enregistrer_parts_fonds_travaux(conn, SOC, annee_n1(), [('D-IR1-02', '45,51', 43337)])
    conn.rollback()
    conn.close()
    assert _part(db_test, 'D-IR1-02') is None and _journal(db_test) == []

def test_page_perimee_si_le_montant_a_change(db_test):
    semer_s_ir1(db_test)
    conn = _conn(db_test)
    with pytest.raises(PartFondsInvalide) as e:
        enregistrer_parts_fonds_travaux(conn, SOC, annee_n1(), [('D-IR1-02', '45,51', 43336)])
    conn.close()
    assert 'a changé depuis l\'affichage' in str(e.value) and _part(db_test, 'D-IR1-02') is None

@pytest.mark.parametrize('ident, motif', [
    ('D-IR1-99', "n'existe pas ou n'est pas de cette société"),
    ('D-IR1-AUTRE', "n'existe pas ou n'est pas de cette société"),
    ('D-IR1-ARCH', "n'existe pas ou n'est pas de cette société"),
    ('D-IR1-REC', 'récupérable auprès du locataire'),
    ('D-IR1-ASS', "n'est pas rangée dans la ligne des provisions"),
    ('D-IR1-05', 'créée depuis une régularisation de charges'),
])
def test_refus_de_l_ecrivain(db_test, ident, motif):
    semer_s_ir1(db_test)
    semer_societe(db_test, id_soc='SOC-AUTRE', biens=('BX-IR1',))
    depense(db_test, 'D-IR1-AUTRE', f'{annee_n1()}-03-03', 'BX-IR1', 10000, id_soc='SOC-AUTRE')
    depense(db_test, 'D-IR1-ARCH', f'{annee_n1()}-03-04', BIEN_A, 10000, archive=1)
    depense(db_test, 'D-IR1-REC', f'{annee_n1()}-03-05', BIEN_A, 10000, recuperable=1)
    depense(db_test, 'D-IR1-ASS', f'{annee_n1()}-03-06', BIEN_A, 10000, categorie='Assurance')
    montants = {'D-IR1-05': 3001}
    conn = _conn(db_test)
    with pytest.raises(PartFondsInvalide) as e:
        enregistrer_parts_fonds_travaux(conn, SOC, annee_n1(), [(ident, '1,00', montants.get(ident, 10000))])
    conn.close()
    assert motif in str(e.value)
    assert sql(db_test, "SELECT COUNT(*) FROM depenses WHERE part_fonds_travaux IS NOT NULL AND id_depense IN "
                        "('D-IR1-AUTRE','D-IR1-ARCH','D-IR1-REC','D-IR1-ASS')") == [(0,)]
    assert _part(db_test, 'D-IR1-05') is None and _journal(db_test) == []

def test_part_egale_au_montant_acceptee_a_l_ecriture(db_test):
    semer_s_ir1(db_test)
    conn = _conn(db_test)
    enregistrer_parts_fonds_travaux(conn, SOC, annee_n1(), [('D-IR1-02', '433,37', 43337)])
    conn.commit()
    conn.close()
    assert _part(db_test, 'D-IR1-02') == 43337

def test_r1_2_une_depense_d_une_autre_annee_que_celle_de_la_page_est_refusee(db_test):
    """Documentation retirée de la version publique."""
    semer_s_ir1(db_test)
    conn = _conn(db_test)
    with pytest.raises(PartFondsInvalide) as e:
        enregistrer_parts_fonds_travaux(conn, SOC, annee_n(), [('D-IR1-02', '45,51', 43337), ('D-IR1-12', '10,00', 63211)])
    conn.close()

    assert str(e.value) == (f"La dépense D-IR1-02 est datée de {annee_n1()}, pas de {annee_n()} : sa date a changé depuis "
                            f"l'affichage. Rien n'est enregistré. Rechargez la page de {annee_n()} ; pour saisir la part de "
                            f"cette dépense, ouvrez la page de {annee_n1()}.")
    assert 'cabinet' not in str(e.value)
    assert _part(db_test, 'D-IR1-02') is None and _part(db_test, 'D-IR1-12') == 7103 and _journal(db_test) == []

def test_r1_2_l_annee_est_celle_de_la_date_de_la_depense(db_test):
    semer_s_ir1(db_test)
    sql(db_test, "UPDATE depenses SET date_depense = ? WHERE id_depense = 'D-IR1-02'", (f'{annee_n()}-01-02',))
    conn = _conn(db_test)
    with pytest.raises(PartFondsInvalide):
        enregistrer_parts_fonds_travaux(conn, SOC, annee_n1(), [('D-IR1-02', '45,51', 43337)])
    assert enregistrer_parts_fonds_travaux(conn, SOC, annee_n(), [('D-IR1-02', '45,51', 43337)]) == [annee_n()]
    conn.commit()
    conn.close()
    assert _part(db_test, 'D-IR1-02') == 4551

def _semer_facture_repartie(db):
    """Documentation retirée de la version publique."""
    sql(db, "INSERT INTO factures_reparties (id_facture, date_paiement, categorie, montant_total, id_societe_payeuse, cle) "
            "VALUES ('FR-T1', ?, 'Charges de copropriété', 50000, ?, 'montants')", (f'{annee_n()}-06-06', SOC))
    for ident, bien, montant, rang in (('D-FR-1', BIEN_A, 30000, 1), ('D-FR-2', 'BB-IR1', 20000, 2)):
        sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, "
                "archive, id_facture_repartie, rang_repartition) VALUES (?, ?, 'Charges de copropriété', 'x', ?, ?, ?, 0, 0, "
                "'FR-T1', ?)", (ident, f'{annee_n()}-06-06', montant, SOC, bien, rang))

def test_t_fr_la_part_du_fonds_s_ecrit_sur_une_part_de_facture_repartie_le_reste_reste_fige(db_test):
    semer_societe(db_test)
    _semer_facture_repartie(db_test)
    from db.fiscal.moteur_ir import calculer_ir
    avant = calculer_ir(SOC, annee_n())
    assert avant['lignes']['229'] == 50000 and len(avant['temoins']['fonds_travaux_229']['sans_part']) == 2
    conn = _conn(db_test)
    assert enregistrer_parts_fonds_travaux(conn, SOC, annee_n(), [('D-FR-1', '50,00', 30000)]) == [annee_n()]
    conn.commit()
    conn.close()
    assert _part(db_test, 'D-FR-1') == 5000
    apres = calculer_ir(SOC, annee_n())
    assert apres['lignes']['229'] == 45000 and [d['id_depense'] for d in apres['temoins']['fonds_travaux_229']['sans_part']] == ['D-FR-2']
    for requete in ("UPDATE depenses SET montant = 29999 WHERE id_depense = 'D-FR-1'",
                    "UPDATE depenses SET date_depense = '2020-01-01' WHERE id_depense = 'D-FR-1'"):
        with pytest.raises(sqlite3.DatabaseError, match='Part de facture répartie figée'):
            sql(db_test, requete)

def test_depenses_reelles_par_case_foncier_net_du_fonds_bic_is_inchange(db_test):
    semer_s_ir1(db_test, avec_n1=False)
    conn = _conn(db_test)
    par_case, totaux, _ = _depenses_reelles_par_case(conn, SOC, annee_n(), regime=REGIME_FONCIER)
    assert totaux['229'] == 98555 and par_case['229'] == {BIEN_A: 59107, 'BB-IR1': 39448}
    par_case, totaux, _ = _depenses_reelles_par_case(conn, SOC, annee_n(), regime=REGIME_BIC_IS)
    conn.close()
    assert totaux['229'] == 110659
