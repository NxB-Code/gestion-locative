"""Documentation retirée de la version publique."""
import sqlite3

import pytest

import db.core
from db.fin_loyer import calcul_dernier_jour, dernier_jour_du, loyers_dus
from db.operations import date_depart_fiscale

LOC = 'L-FIN'
FICHE = dict(id_locataire=LOC, identite_complete='Locataire fictif', id_bien_affecte='B-FIN', date_entree_bail='2024-04-01',
             date_expiration_bail='2030-03-31', renouvellement_tacite=1, loyer_hc_bail=90000, loyer_hc_indexe=90000,
             charges_bail=12000, charges_actuelles=12000, statut_locataire='Actif')

def _ecrire(conn, table, **champs):
    conn.execute(f"INSERT INTO {table}({','.join(champs)}) VALUES({','.join('?' * len(champs))})", tuple(champs.values()))

def _semer(base, **champs):
    conn = sqlite3.connect(base)
    _ecrire(conn, 'locataires', **dict(FICHE, **champs))
    conn.commit()
    conn.close()

def _loyer(mois, **champs):
    return dict(dict(mois_facturation=mois, loyer_hc_appele=90000, charges_appelees=12000), **champs)

def _montants(loyers):
    return [(f['loyer_hc_appele'], f['charges_appelees']) for f in loyers]

def test_preavis_de_trois_mois_juin_jusqu_au_15(db_test):
    _semer(db_test, date_conge_locataire='2027-03-15')
    assert dernier_jour_du(LOC, '2027-04-10') == {
        'date': '2027-06-15', 'raison': 'preavis', 'article': 'art. 15',
        'texte': "Loyer dû jusqu'au 15/06/2027 : fin du préavis (loi du 6 juillet 1989, art. 15)."}
    donnes = [_loyer('2027-03'), _loyer('2027-05'), _loyer('2027-06'), _loyer('2027-07')]
    ramenes = loyers_dus(LOC, donnes, '2027-04-10')
    assert _montants(ramenes) == [(90000, 12000), (90000, 12000), (45000, 6000), (0, 0)]
    assert _montants(donnes) == [(90000, 12000)] * 4

def test_preavis_fini_le_20_mai(db_test):
    _semer(db_test, date_conge_locataire='2027-02-20')
    assert dernier_jour_du(LOC, '2027-04-10')['date'] == '2027-05-20'
    assert _montants(loyers_dus(LOC, [_loyer('2027-05')], '2027-04-10')) == [(58065, 7742)]

def test_logement_reloue_mai_jusqu_au_9(db_test):
    _semer(db_test, date_conge_locataire='2027-03-15', statut_locataire='Sorti')
    _semer(db_test, id_locataire='L-SUIVANT', date_entree_bail='2027-05-10')
    regle = dernier_jour_du(LOC, '2027-04-10')
    assert (regle['date'], regle['texte']) == ('2027-05-09', "Loyer dû jusqu'au 09/05/2027 : logement reloué le 10/05/2027.")
    assert _montants(loyers_dus(LOC, [_loyer('2027-05'), _loyer('2027-06')], '2027-04-10')) == [(26129, 3484), (0, 0)]

def test_motif_et_date_tapes_pas_encore_enregistres(db_test):
    _semer(db_test, date_conge_locataire='2027-03-15')
    assert dernier_jour_du(LOC, '2027-04-10', motif='un_mois')['date'] == '2027-04-15'
    regle = dernier_jour_du(LOC, '2027-04-10', motif='depart_accepte', date_fin='2027-04-30')
    assert (regle['date'], regle['raison']) == ('2027-04-30', 'depart_accepte')

def test_locataire_en_place_tout_inchange(db_test):
    _semer(db_test, date_conge_locataire='2027-03-15')
    assert dernier_jour_du(LOC) == {'date': '', 'raison': '', 'article': '', 'texte': ''}
    assert _montants(loyers_dus(LOC, [_loyer('2027-07')])) == [(90000, 12000)]

def test_loyer_a_zero_ou_deja_au_montant_inchange(db_test):
    _semer(db_test, date_conge_locataire='2027-03-15')
    donnes = [_loyer('2027-06', loyer_hc_appele=0, charges_appelees=0, remise_base=500),
              _loyer('2027-06', loyer_hc_appele=45000, charges_appelees=6000, remise_base=500)]
    assert loyers_dus(LOC, donnes, '2027-04-10') == donnes

def test_remise_gardee_pour_sa_part_encore_utile(db_test):
    _semer(db_test, date_conge_locataire='2027-03-15')
    juin = loyers_dus(LOC, [_loyer('2027-06', remise_base=60000, remise_taxe=0)], '2027-04-10')[0]
    assert (juin['remise_base'], juin['remise_taxe']) == (9000, 0)

def test_tva_figee_ramenee(db_test):
    _semer(db_test, date_conge_locataire='2027-03-15')
    juin = loyers_dus(LOC, [_loyer('2027-06', charges_appelees=0, taux_tva_pdm=2000, tva_appelee=18000, tva_base_ht=None,
                                   remise_base=0, remise_taxe=0)], '2027-04-10')[0]
    assert (juin['loyer_hc_appele'], juin['tva_appelee']) == (45000, 9000)

@pytest.mark.parametrize('depart,attendu', [('2027-06-29', ('2027-08-10', 'preavis')),
                                            ('2027-06-30', ('2027-06-30', 'depart'))],
                         ids=['veille_du_preavis_bailleur', 'premier_jour_du_preavis_bailleur'])
def test_conge_du_bailleur_recu_le_premier(db_test, depart, attendu):
    _semer(db_test, date_expiration_bail='2027-12-31', date_conge_bailleur='2027-05-01', date_conge_locataire='2027-05-10')
    regle = dernier_jour_du(LOC, depart)
    assert (regle['date'], regle['raison']) == attendu

TARDIF = ("Votre congé a été donné trop tard, puis le locataire a donné le sien. La règle est incertaine : ce solde ne compte aucun "
          "loyer après le départ. Renseignez-vous avant de réclamer davantage.")

@pytest.mark.parametrize('champs,depart,attendu', [
    ({'date_conge_bailleur': '2027-09-01'}, '2027-10-01', ('2027-10-01', 'incertain', TARDIF)),
    ({'date_conge_bailleur': '2027-07-01'}, '2027-10-01', ('2027-10-01', 'incertain', TARDIF)),
    ({'date_conge_bailleur': '2027-06-30'}, '2027-10-01', ('2027-10-01', 'depart', '')),
    ({'date_conge_bailleur': '2027-09-01'}, '2027-12-10', ('2027-12-10', 'depart', '')),
    ({'date_conge_bailleur': '2027-09-01', 'date_expiration_bail': '2027-09-20'}, '2027-10-01', ('2027-10-01', 'incertain', TARDIF)),
    ({'date_conge_bailleur': '2027-09-10'}, '2027-10-01', ('2027-12-10', 'preavis', None)),
    ({'date_conge_bailleur': '2024-03-01'}, '2027-10-01', ('2027-12-10', 'preavis', None)),
    ({}, '2027-10-01', ('2027-12-10', 'preavis', None)),
], ids=['tardif', 'tardif_d_un_jour', 'a_temps', 'depart_a_la_fin_du_preavis', 'terme_deja_passe', 'locataire_le_meme_jour',
        'ancien_sejour', 'sans_conge_du_bailleur'])
def test_conge_du_bailleur_tardif_rien_apres_le_depart(db_test, champs, depart, attendu):
    """Documentation retirée de la version publique."""
    _semer(db_test, **dict(dict(date_expiration_bail='2027-12-31', date_conge_locataire='2027-09-10'), **champs))
    regle = dernier_jour_du(LOC, depart)
    assert (regle['date'], regle['raison']) == attendu[:2]
    if attendu[2] is not None:
        assert (regle['texte'], regle['article']) == (attendu[2], '')
    if attendu[1] == 'incertain':
        assert _montants(loyers_dus(LOC, [_loyer('2027-10'), _loyer('2027-11')], depart))[1] == (0, 0)

def test_parti_puis_revenu_dernier_sejour_seulement(db_test):
    _semer(db_test, date_entree_bail='2027-01-01', date_conge_locataire='2025-03-15')
    conn = sqlite3.connect(db_test)
    _ecrire(conn, 'historique_occupation', id_locataire=LOC, id_bien='B-FIN', date_debut='2024-04-01', date_fin='2025-06-15')
    conn.commit()
    conn.close()
    assert dernier_jour_du(LOC)['date'] == ''
    assert dernier_jour_du(LOC, '2027-04-10')['date'] == '2027-04-10'

@pytest.mark.parametrize('champs, attendu', [
    ({}, ('2027-06-15', 'preavis')),
    ({'date_expiration_bail': '2027-08-31', 'date_conge_bailleur': '2027-02-20'}, ('2027-04-30', 'depart')),
    ({'date_expiration_bail': '2027-08-31', 'date_conge_bailleur': '2027-03-01'}, ('2027-04-30', 'incertain')),
], ids=['locataire', 'bailleur_d_abord_a_temps', 'bailleur_d_abord_trop_tard'])
def test_entree_tapee_apres_le_depart_n_ecarte_aucun_conge(db_test, champs, attendu):
    """Documentation retirée de la version publique."""
    _semer(db_test, **dict({'date_entree_bail': '2027-09-01', 'date_conge_locataire': '2027-03-15'}, **champs))
    lu = dernier_jour_du(LOC, '2027-04-30')
    assert (lu['date'], lu['raison']) == attendu

def test_avec_conn_tout_est_lu_par_elle(db_test, monkeypatch):
    _semer(db_test)
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    conn.execute("UPDATE locataires SET date_conge_locataire='2027-03-15' WHERE id_locataire=?", (LOC,))
    _ecrire(conn, 'historique_occupation', id_locataire=LOC, id_bien='B-FIN', date_debut='2024-04-01', date_fin='2027-04-10')

    def _interdit():
        raise AssertionError('lecture par une autre connexion')

    monkeypatch.setattr(db.core, 'get_db', _interdit)
    assert dernier_jour_du(LOC, conn=conn)['date'] == '2027-06-15'
    assert _montants(loyers_dus(LOC, [_loyer('2027-06'), _loyer('2027-07')], conn=conn)) == [(45000, 6000), (0, 0)]
    conn.close()

@pytest.mark.parametrize('champs', [{}, {'statut_locataire': 'Sorti', 'date_expiration_bail': '2027-04-10'},
                                    {'statut_locataire': 'Sorti', 'date_entree_bail': '2031-01-01'}],
                         ids=['en_place', 'sorti_par_la_fiche', 'sorti_date_d_un_ancien_sejour'])
def test_meme_depart_que_le_lecteur_fiscal(db_test, champs):
    _semer(db_test, **champs)
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    assert dernier_jour_du(LOC, conn=conn)['date'] == (date_depart_fiscale(LOC) or '')
    conn.close()

def test_depart_inconnu_aucun_suivant_cherche(db_test):
    _semer(db_test, id_locataire='L-ANCIEN', date_entree_bail='2019-01-01')
    bail = {'regime': 'Vide', 'type_lot': '', 'zone_tendue': False, 'forme_juridique': ''}
    assert calcul_dernier_jour(dict(FICHE, date_conge_locataire='2027-03-15'), bail, '') == ('2027-06-15', 'preavis')
