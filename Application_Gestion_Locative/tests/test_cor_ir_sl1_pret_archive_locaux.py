"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.biens_prets_gratuits import enregistrer_pret, lire_prets_gratuits
from db.fiscal import get_synthese_2072
from db.fiscal.d2072_balance import POINTS_PRET
from db.fiscal.immeubles_2072 import annexes_par_immeuble
from db.fiscal.moteur_ir import resultat_ir
from db.operations import archiver_bien
from tests.ir4_outils import N, bien, depense, ligne_cadre_iv, locataire, loyers, preter, rattacher, societe, sql

CODES_POINTS_PRET = POINTS_PRET

def _societe(db, soc):
    societe(db, soc, associes=((f'A-{soc}', 'A. Test', 100.0),))
    sql(db, "UPDATE associes SET nb_parts = 100 WHERE id_societe = ?", (soc,))
    sql(db, "UPDATE societes SET nb_parts_total = 100 WHERE id_societe = ?", (soc,))

def _loue(db, soc, nom='L1', loyer=50000, mois=range(1, 13)):
    """Documentation retirée de la version publique."""
    bien(db, f'{soc}-{nom}', soc, 'Appartement', 'Loué')
    locataire(db, f'{soc}-LOC-{nom}', f'{soc}-{nom}', entree='2023-01-01')
    loyers(db, f'{soc}-LOC-{nom}', mois, loyer=loyer, annee=N)

def _depense(db, soc, nom, categorie, montant, date, id_bien=None):
    depense(db, f'D-{soc}-{nom}', categorie, montant, date, soc, id_bien, part_teom=0 if categorie == 'Taxe foncière' else None)

def _archiver_par_sql(db, id_bien):
    sql(db, "UPDATE biens SET archive = 1, date_archive = '2025-02-01T10:00:00' WHERE id_bien = ?", (id_bien,))

def _pret_en_base(db, id_bien, debut, fin='', occupant='X.', archive=0, logement=None, a_confirmer=0):
    """Documentation retirée de la version publique."""
    sql(db, "INSERT INTO biens_prets_gratuits (id_bien, date_debut, date_fin, occupant, archive, id_bien_logement, "
            "dates_a_confirmer) VALUES (?, ?, ?, ?, ?, ?, ?)", (id_bien, debut, fin, occupant, archive, logement, a_confirmer))

def _pret_lien(db, id_bien, debut, fin='', logement=None, occupant='X.'):
    conn = sqlite3.connect(db)
    try:
        enregistrer_pret(conn, id_bien, debut, fin, occupant, None, id_bien_logement=logement)
        conn.commit()
    finally:
        conn.close()

def _montants(synthese):
    return {code: ligne['montant'] for code, ligne in synthese['lignes'].items()}

def _synthese(soc):
    return get_synthese_2072(soc, N)

def _points(synthese, code=None):
    """Documentation retirée de la version publique."""
    codes = (code,) if code else CODES_POINTS_PRET
    return [a for a in synthese['alertes_provisoires'] if a['code'] in codes]

def _semer_c3(db, soc, debut, fin='', taxe=True, assurance=True):
    """Documentation retirée de la version publique."""
    _societe(db, soc)
    _loue(db, soc)
    bien(db, f'{soc}-LP', soc, 'Appartement', 'Disponible')
    if taxe:
        _depense(db, soc, 'TF', 'Taxe foncière', 120000, f'{N}-10-15', f'{soc}-LP')
    if assurance:
        _depense(db, soc, 'ASS', 'Assurance', 30000, f'{N}-03-01', f'{soc}-LP')
    if debut:
        preter(db, f'{soc}-LP', debut, fin, 'X.')

def test_c3_a_pret_toute_l_annee_puis_archivage_les_charges_restent_retirees(db_test):
    soc = 'SOC-C3A'
    _semer_c3(db_test, soc, f'{N}-01-01')
    avant = _synthese(soc)
    assert (avant['lignes']['2a']['montant'], avant['lignes']['2c']['montant'], avant['lignes']['4']['montant']) == (0, 0, 598000)

    assert archiver_bien(f'{soc}-LP')[0] is True
    apres = _synthese(soc)

    assert (apres['lignes']['2a']['montant'], apres['lignes']['2c']['montant'], apres['lignes']['4']['montant']) == (0, 0, 598000)
    assert _montants(apres) == _montants(avant)
    assert [b['id_bien'] for b in apres['biens_pretes_gratuitement']] == [f'{soc}-LP']
    conn = sqlite3.connect(db_test)
    try:
        assert set(lire_prets_gratuits(conn, soc, N)) == {f'{soc}-LP'}
    finally:
        conn.close()

def test_c3_a_pret_jusqu_au_30_06_puis_archivage_le_prorata_est_garde_pas_zero(db_test):

    soc = 'SOC-C3P'
    _semer_c3(db_test, soc, f'{N}-01-01', f'{N}-06-30', taxe=False)
    avant = _synthese(soc)
    assert avant['lignes']['2c']['montant'] == 15123 and avant['lignes']['4']['montant'] == 600000 - 2000 - 15123

    assert archiver_bien(f'{soc}-LP')[0] is True
    apres = _synthese(soc)

    assert apres['lignes']['2c']['montant'] == 15123
    assert apres['lignes']['4']['montant'] == 582877
    assert _montants(apres) == _montants(avant)

def test_c3_une_periode_archivee_d_un_bien_archive_reste_ignoree(db_test):
    soc = 'SOC-C3Z'
    _semer_c3(db_test, soc, '', taxe=True, assurance=False)
    _pret_en_base(db_test, f'{soc}-LP', f'{N}-01-01', archive=1)
    _archiver_par_sql(db_test, f'{soc}-LP')

    synthese = _synthese(soc)

    assert synthese['lignes']['2a']['montant'] == 120000 and synthese['lignes']['4']['montant'] == 478000
    assert synthese['biens_pretes_gratuitement'] == []

@pytest.mark.parametrize('fin_pret, taxe, assurance', [
    ('', True, True),
    ('', False, True),
    (f'{N}-06-30', True, True),
])
def test_c3_les_cadres_iv_et_v_sont_identiques_avant_et_apres_l_archivage_d_un_bien_prete_qui_avait_des_charges(
        db_test, fin_pret, taxe, assurance):

    soc = 'SOC-C3Q'
    _semer_c3(db_test, soc, f'{N}-01-01', fin_pret, taxe=taxe, assurance=assurance)
    avant = _synthese(soc)
    assert [t['occupant'] for t in avant['tiers_occupants']] == ['X.']

    assert archiver_bien(f'{soc}-LP')[0] is True
    apres = _synthese(soc)

    assert apres['immeubles'] == avant['immeubles']
    assert apres['tiers_occupants'] == avant['tiers_occupants']
    assert [i['id_bien'] for i in apres['immeubles']] == [f'{soc}-L1', f'{soc}-LP']
    assert [x['code'] for x in apres['alertes_provisoires']] == [x['code'] for x in avant['alertes_provisoires']]

def test_c3_les_cadres_iv_et_v_sont_identiques_apres_archivage_quand_le_pret_partiel_retire_toutes_les_charges(db_test):

    from tests.aides_neutres_c1i_b import _travaux
    soc = 'SOC-C3R'
    _semer_c3(db_test, soc, f'{N}-01-01', f'{N}-06-30', taxe=False, assurance=False)
    _travaux(db_test, 'T-C3R', f'{soc}-LP', 50000, f'{N}-03-15')
    avant = _synthese(soc)
    assert [t['occupant'] for t in avant['tiers_occupants']] == ['X.']
    assert not any(ligne_cadre_iv(avant, f'{soc}-LP')['lignes'][code] for code in ('221', '224', '227'))

    assert archiver_bien(f'{soc}-LP')[0] is True
    apres = _synthese(soc)

    assert apres['immeubles'] == avant['immeubles'] and apres['tiers_occupants'] == avant['tiers_occupants']

def test_c3_b_l_ordre_ne_compte_pas_pret_saisi_puis_bien_archive_ou_inverse(db_test):

    soc_a, soc_b = 'SOC-C3O1', 'SOC-C3O2'
    _semer_c3(db_test, soc_a, f'{N}-01-01', f'{N}-06-30')
    assert archiver_bien(f'{soc_a}-LP')[0] is True
    _semer_c3(db_test, soc_b, '', )
    assert archiver_bien(f'{soc_b}-LP')[0] is True
    _pret_en_base(db_test, f'{soc_b}-LP', f'{N}-01-01', f'{N}-06-30')

    a, b = _synthese(soc_a), _synthese(soc_b)

    assert _montants(a) == _montants(b)
    assert [(i['revenu'], i['retire'], i['prete']) for i in a['immeubles']] == [(i['revenu'], i['retire'], i['prete']) for i in b['immeubles']]
    assert [t['occupant'] for t in a['tiers_occupants']] == [t['occupant'] for t in b['tiers_occupants']]
    assert [x['code'] for x in a['alertes_provisoires']] == [x['code'] for x in b['alertes_provisoires']]

def test_c3_c_un_pret_clos_avant_l_annee_sur_un_bien_archive_ne_change_rien(db_test):

    soc = 'SOC-C3C'
    _semer_c3(db_test, soc, '', taxe=True, assurance=False)
    _pret_en_base(db_test, f'{soc}-LP', '2020-01-01', '2024-12-31')
    _archiver_par_sql(db_test, f'{soc}-LP')

    synthese = _synthese(soc)

    assert synthese['lignes']['2a']['montant'] == 120000 and synthese['lignes']['4']['montant'] == 478000
    assert synthese['biens_pretes_gratuitement'] == [] and synthese['tiers_occupants'] == []
    assert [i['id_bien'] for i in synthese['immeubles']] == [f'{soc}-L1', f'{soc}-LP']
    conn = sqlite3.connect(db_test)
    try:
        assert lire_prets_gratuits(conn, soc, N) == {}
    finally:
        conn.close()

def test_c3_le_lecteur_lit_le_pret_d_un_bien_archive_pour_les_annees_que_couvre_ce_pret(db_test):
    soc = 'SOC-C3L'
    _semer_c3(db_test, soc, '', taxe=False, assurance=False)
    _pret_en_base(db_test, f'{soc}-LP', '2020-01-01', '2024-12-31')
    _archiver_par_sql(db_test, f'{soc}-LP')
    conn = sqlite3.connect(db_test)
    try:
        lu = lire_prets_gratuits(conn, soc, 2024)
        assert set(lu) == {f'{soc}-LP'} and lu[f'{soc}-LP']['annee_entiere'] is True and lu[f'{soc}-LP']['jours'] == 366
        assert lire_prets_gratuits(conn, soc, 2025) == {}
    finally:
        conn.close()

@pytest.mark.parametrize('a_confirmer', [0, 1])
def test_c3_d_un_bien_archive_sans_montant_n_ajoute_pas_d_occupant_ni_de_point(db_test, a_confirmer):

    soc_a, soc_b = 'SOC-C3D1', 'SOC-C3D2'
    for soc, avec_pret in ((soc_a, True), (soc_b, False)):
        _semer_c3(db_test, soc, '', taxe=False, assurance=False)
        _depense(db_test, soc, 'HON', 'Frais de gestion', 60000, f'{N}-04-10')
        bien(db_test, f'{soc}-V', soc, 'Appartement', 'Vacant')
        _archiver_par_sql(db_test, f'{soc}-V')
        if avec_pret:
            _pret_en_base(db_test, f'{soc}-V', f'{N}-01-01', '', 'Y.', a_confirmer=a_confirmer)

    a, b = _synthese(soc_a), _synthese(soc_b)

    assert a['tiers_occupants'] == [] and b['tiers_occupants'] == []
    assert _montants(a) == _montants(b)
    assert [x['code'] for x in a['alertes_provisoires']] == [x['code'] for x in b['alertes_provisoires']]
    assert a['biens_pretes_gratuitement'] == [] == b['biens_pretes_gratuitement']
    assert [i['id_bien'] for i in a['immeubles']] == [f'{soc_a}-L1', f'{soc_a}-LP']

@pytest.mark.parametrize('avec_pret_sur_archive', [False, True])
def test_c3_e_tous_les_biens_vivants_prets_et_un_bien_archive_vide_la_part_societe_est_retiree(db_test, avec_pret_sur_archive):

    soc = 'SOC-C3E'
    _societe(db_test, soc)
    bien(db_test, f'{soc}-LP', soc, 'Appartement', 'Disponible')
    preter(db_test, f'{soc}-LP', f'{N}-01-01', '', 'X.')
    bien(db_test, f'{soc}-V', soc, 'Appartement', 'Vacant')
    _archiver_par_sql(db_test, f'{soc}-V')
    if avec_pret_sur_archive:
        _pret_en_base(db_test, f'{soc}-V', f'{N}-01-01', '', 'Y.')
    _depense(db_test, soc, 'HON', 'Frais de gestion', 60000, f'{N}-04-10')

    synthese = _synthese(soc)

    assert synthese['lignes']['2d']['montant'] == 0 and synthese['lignes']['4']['montant'] == 0
    assert 'charges_societe_a_affecter' not in [a['code'] for a in synthese['alertes_provisoires']]

def _semer_logement_et_dependance_pretes(db, soc):
    """Documentation retirée de la version publique."""
    _societe(db, soc)
    _loue(db, soc)
    bien(db, f'{soc}-LP', soc, 'Appartement', 'Disponible')
    bien(db, f'{soc}-GA', soc, 'Parking', 'Disponible', usage='parking')
    rattacher(db, f'{soc}-GA', f'{soc}-LP')
    _pret_lien(db, f'{soc}-LP', f'{N}-01-01')
    _pret_lien(db, f'{soc}-GA', f'{N}-01-01', logement=f'{soc}-LP')
    _depense(db, soc, 'TF', 'Taxe foncière', 120000, f'{N}-10-15', f'{soc}-LP')
    _depense(db, soc, 'TFG', 'Taxe foncière', 15000, f'{N}-10-15', f'{soc}-GA')

def _verifier_logement_et_dependance_retires(synthese, soc):
    """Documentation retirée de la version publique."""
    assert synthese['lignes']['2a']['montant'] == 0 and synthese['lignes']['4']['montant'] == 598000
    assert 'local_prete_valeur_locative' not in [a['code'] for a in synthese['alertes_provisoires']]
    lp = ligne_cadre_iv(synthese, f'{soc}-LP')
    assert lp['retire'] is True and lp['pret_mixte'] is False
    assert f'{soc}-GA' in [b['id_bien'] for b in synthese['biens_pretes_gratuitement']]

def test_c3_f_une_dependance_pretee_garde_son_retrait_quand_on_archive_le_logement_auquel_son_pret_est_lie(db_test):

    soc = 'SOC-C3F'
    _semer_logement_et_dependance_pretes(db_test, soc)
    avant = _synthese(soc)
    _verifier_logement_et_dependance_retires(avant, soc)

    assert archiver_bien(f'{soc}-LP')[0] is True
    apres_logement = _synthese(soc)
    _verifier_logement_et_dependance_retires(apres_logement, soc)

    assert archiver_bien(f'{soc}-GA')[0] is True
    apres_les_deux = _synthese(soc)
    _verifier_logement_et_dependance_retires(apres_les_deux, soc)

    for apres in (apres_logement, apres_les_deux):
        assert _montants(apres) == _montants(avant)
        assert [x['code'] for x in apres['alertes_provisoires']] == [x['code'] for x in avant['alertes_provisoires']]
        assert apres['immeubles'] == avant['immeubles'] and apres['tiers_occupants'] == avant['tiers_occupants']

def test_c3_i_caracterisation_logement_prete_vendu_sans_montant_son_garage_prete_redevient_un_local(app_test, db_test):
    """Documentation retirée de la version publique."""
    soc = 'SOC-C3I'
    _societe(db_test, soc)
    _loue(db_test, soc)
    bien(db_test, f'{soc}-LP', soc, 'Appartement', 'Disponible')
    bien(db_test, f'{soc}-GA', soc, 'Parking', 'Disponible', usage='parking')
    rattacher(db_test, f'{soc}-GA', f'{soc}-LP')
    _pret_lien(db_test, f'{soc}-LP', f'{N}-01-01')
    _pret_lien(db_test, f'{soc}-GA', f'{N}-01-01', logement=f'{soc}-LP')
    _depense(db_test, soc, 'TFG', 'Taxe foncière', 15000, f'{N}-10-15', f'{soc}-GA')
    avant = _synthese(soc)
    assert not {'local_prete_valeur_locative', 'dependance_sans_logement_prete'} & {a['code'] for a in avant['alertes_provisoires']}
    assert f'{soc}-GA' in [b['id_bien'] for b in avant['biens_pretes_gratuitement']]

    _archiver_par_sql(db_test, f'{soc}-LP')
    apres = _synthese(soc)

    points = [a for a in apres['alertes_provisoires'] if a['code'] == 'dependance_sans_logement_prete']
    assert len(points) == 1 and points[0]['biens'] == [f'{soc}-GA']
    assert not points[0].get('information')
    page = app_test.get(f'/fiscal/2072/{soc}?annee={N}').get_data(as_text=True)
    assert 'data-testid="fiscal-2072-provisoire"' in page

    from db.fiscal import d2072_balance as ad
    par_bien, point_societe = ad._points_de_pret(apres['alertes_provisoires'])
    assert 'dependance_sans_logement_prete' in ad.POINTS_PRET
    assert list(par_bien) == [f'{soc}-GA'] and point_societe is None
    assert 'dependance_sans_logement_prete' in par_bien[f'{soc}-GA']
    assert 'local_prete_valeur_locative' not in [a['code'] for a in apres['alertes_provisoires']]
    assert f'{soc}-GA' not in [b['id_bien'] for b in apres['biens_pretes_gratuitement']]
    assert apres['lignes']['2a']['montant'] == 15000

def test_c3_g_un_bien_archive_pret_toute_l_annee_dont_le_seul_montant_est_un_loyer_donne_la_meme_2072_apres_l_archivage_au_point_d_avertissement_pres(db_test):

    soc = 'SOC-C3G'
    _societe(db_test, soc)
    _loue(db_test, soc)
    bien(db_test, f'{soc}-LP', soc, 'Appartement', 'Disponible')
    locataire(db_test, f'{soc}-LOC-LP', f'{soc}-LP', entree='2023-01-01')
    loyers(db_test, f'{soc}-LOC-LP', range(1, 13), loyer=30000, annee=N)
    preter(db_test, f'{soc}-LP', f'{N - 1}-01-01', '', 'X.')
    sql(db_test, "UPDATE biens SET adresse_complete = '5 rue Test' WHERE id_bien = ?", (f'{soc}-LP',))
    avant = _synthese(soc)
    assert 'loyer_sur_bien_prete' in [a['code'] for a in avant['alertes_provisoires']]

    _archiver_par_sql(db_test, f'{soc}-LP')
    apres = _synthese(soc)

    neuf = 'pret_archive_sans_date_fin'
    assert _montants(apres) == _montants(avant)
    assert [x['code'] for x in apres['alertes_provisoires'] if x['code'] != neuf] == [x['code'] for x in avant['alertes_provisoires']]
    assert apres['immeubles'] == avant['immeubles'] and apres['tiers_occupants'] == avant['tiers_occupants']
    assert neuf not in [x['code'] for x in avant['alertes_provisoires']]
    points = [x for x in apres['alertes_provisoires'] if x['code'] == neuf]
    assert len(points) == 1
    assert points[0]['message'] == (f"5 rue Test : bien archivé, prêté gratuitement sans date de fin. Le prêt est compté jusqu'au 31 décembre. "
                                    "S'il a cessé avant, désarchivez le bien, saisissez la date de fin du prêt, puis archivez-le de nouveau.")

def _semer_c4(db, soc, garage, pret_garage=None, taxe_garage=False):
    """Documentation retirée de la version publique."""
    _societe(db, soc)
    _loue(db, soc)
    bien(db, f'{soc}-LP', soc, 'Appartement', 'Disponible')
    preter(db, f'{soc}-LP', f'{N - 1}-01-01', '', 'X.')
    if garage:
        bien(db, f'{soc}-GA', soc, 'Parking', 'Disponible', usage='parking')
        rattacher(db, f'{soc}-GA', f'{soc}-LP')
        if taxe_garage:
            _depense(db, soc, 'TFG', 'Taxe foncière', 15000, f'{N}-10-15', f'{soc}-GA')
        if pret_garage:
            _pret_en_base(db, f'{soc}-GA', pret_garage, '', logement=f'{soc}-LP')
        sql(db, "UPDATE biens SET archive = 1, date_archive = '2024-05-01T10:00:00' WHERE id_bien = ?", (f'{soc}-GA',))
    _depense(db, soc, 'HON', 'Frais de gestion', 60000, f'{N}-04-10')

def test_c4_garage_archive_rattache_au_logement_prete_meme_annexe_que_le_temoin(db_test):
    _semer_c4(db_test, 'SOC-C4A', 'archive')
    _semer_c4(db_test, 'SOC-C4T', None)
    avec, temoin = _synthese('SOC-C4A'), _synthese('SOC-C4T')

    lp = ligne_cadre_iv(avec, 'SOC-C4A-LP')
    assert lp['lignes']['221'] == 0 and lp['revenu'] == 0
    assert lp['retire'] is True and lp['pret_mixte'] is False and lp['prete_toute_annee'] is True
    assert avec['annexes']['non_reparti']['221'] == 30000
    assert avec['lignes']['2d']['montant'] == temoin['lignes']['2d']['montant'] == 60000
    ligne_t = ligne_cadre_iv(temoin, 'SOC-C4T-LP')
    assert (lp['lignes'], lp['revenu'], lp['retire'], lp['pret_mixte']) == (ligne_t['lignes'], ligne_t['revenu'], ligne_t['retire'], ligne_t['pret_mixte'])
    assert avec['annexes']['non_reparti'] == temoin['annexes']['non_reparti']
    assert _points(avec) == []

def test_c4_un_garage_archive_sans_montant_avec_sa_propre_periode_de_pret_n_ajoute_pas_d_occupant(db_test):

    _semer_c4(db_test, 'SOC-C4V', 'archive')
    _pret_en_base(db_test, 'SOC-C4V-GA', f'{N}-03-01', '', 'Y.', logement='SOC-C4V-LP')
    synthese = _synthese('SOC-C4V')

    assert [(t['occupant'], t['id_bien']) for t in synthese['tiers_occupants']] == [('X.', 'SOC-C4V-LP')]
    assert [a['code'] for a in synthese['alertes_provisoires']] == [a['code'] for a in _synthese_temoin_c4(db_test)['alertes_provisoires']]

def _synthese_temoin_c4(db_test):
    _semer_c4(db_test, 'SOC-C4W', None)
    return _synthese('SOC-C4W')

def test_c4_le_garage_archive_sans_montant_n_est_plus_dans_les_biens_de_l_annexe(db_test):
    _semer_c4(db_test, 'SOC-C4B', 'archive')
    synthese = _synthese('SOC-C4B')

    assert synthese['annexes']['biens']['SOC-C4B-LP'] == ['SOC-C4B-LP']
    assert ligne_cadre_iv(synthese, 'SOC-C4B-LP')['biens'] == ['SOC-C4B-LP', 'SOC-C4B-GA']
    assert [i['id_bien'] for i in synthese['immeubles']] == ['SOC-C4B-L1', 'SOC-C4B-LP']

def test_c4_un_garage_archive_sans_montant_avec_une_periode_de_pret_ne_change_pas_le_statut_d_un_immeuble_vide(db_test):

    soc_a, soc_b = 'SOC-C4VA', 'SOC-C4VB'
    for soc, avec_garage in ((soc_a, True), (soc_b, False)):
        _semer_c3(db_test, soc, '', taxe=False, assurance=False)
        _depense(db_test, soc, 'HON', 'Frais de gestion', 60000, f'{N}-04-10')
        if avec_garage:
            bien(db_test, f'{soc}-GA', soc, 'Parking', 'Disponible', usage='parking')
            rattacher(db_test, f'{soc}-GA', f'{soc}-LP')
            _pret_en_base(db_test, f'{soc}-GA', f'{N}-03-01', '', 'Y.', logement=f'{soc}-LP')
            _archiver_par_sql(db_test, f'{soc}-GA')

    a, b = _synthese(soc_a), _synthese(soc_b)

    assert [v['id_bien'] for v in b['annexes']['immeubles_vides']] == [f'{soc_b}-LP']
    assert [v['id_bien'] for v in a['annexes']['immeubles_vides']] == [f'{soc_a}-LP']
    assert _montants(a) == _montants(b)
    assert a['annexes']['non_reparti'] == b['annexes']['non_reparti']
    assert ligne_cadre_iv(a, f'{soc_a}-LP')['lignes'] == ligne_cadre_iv(b, f'{soc_b}-LP')['lignes']

def test_c4_garde_fou_un_garage_archive_avec_un_montant_dans_l_annee_compte_toujours(db_test):

    _semer_c4(db_test, 'SOC-C4M', 'archive', taxe_garage=True)
    synthese = _synthese('SOC-C4M')

    lp = ligne_cadre_iv(synthese, 'SOC-C4M-LP')
    assert lp['pret_mixte'] is True and lp['retire'] is False and lp['prete_toute_annee'] is False
    assert synthese['annexes']['biens']['SOC-C4M-LP'] == ['SOC-C4M-GA', 'SOC-C4M-LP']
    assert lp['lignes']['227'] == 15000 and lp['lignes']['221'] == 30000

def test_c4_c3_garage_archive_pret_toute_l_annee_avec_charges_suit_le_logement(db_test):

    _semer_c4(db_test, 'SOC-C4G', 'archive', pret_garage=f'{N - 1}-01-01', taxe_garage=True)
    synthese = _synthese('SOC-C4G')

    lp = ligne_cadre_iv(synthese, 'SOC-C4G-LP')
    assert lp['retire'] is True and lp['pret_mixte'] is False and lp['lignes']['227'] == 0
    assert synthese['lignes']['2a']['montant'] == 0

def test_c4_annexes_par_immeuble_exclut_le_membre_archive_sans_montant_et_garde_les_autres():
    entree = {'211': 0, '221': 0, '222': 0, '223': 0, '224': 0, '225': 0, '227': 0, '229': 0, '230': 0, '250': 0}
    calcul = {'par_bien': {'': dict(entree), 'GA': dict(entree), 'GB': dict(entree, **{'227': 500}), 'LP': dict(entree)}}
    rattachements = {'GA': 'LP', 'GB': 'LP'}

    sans = annexes_par_immeuble(calcul, rattachements)
    avec = annexes_par_immeuble(calcul, rattachements, archives={'GA', 'GB'})

    assert sans['biens'] == {'LP': ['GA', 'GB', 'LP']}
    assert avec['biens'] == {'LP': ['GB', 'LP']}
    assert avec['par_immeuble'] == sans['par_immeuble'] and avec['ordre'] == sans['ordre']

@pytest.mark.parametrize('archive, montants, attendu', [
    (True, {}, True), (True, {'227': 0, '221': 0}, True), (True, {'227': 1}, False), (True, {'250': -1}, False),
    (False, {}, False), (False, {'227': 100}, False), (None, {}, False),
    (True, {'pret_gratuit': True}, False), (True, {'pret_gratuit_partiel': {'jours': 181}}, False)])
def test_c4_definition_unique_du_membre_sans_objet(archive, montants, attendu):
    from db.fiscal.immeubles_2072 import membre_sans_objet
    entree = {code: 0 for code in ('211', '221', '222', '223', '224', '225', '227', '229', '230', '250')}
    entree.update(montants)
    assert membre_sans_objet(archive, entree) is attendu

def test_c4_membre_sans_objet_sans_entree_est_vrai_pour_un_bien_archive():
    from db.fiscal.immeubles_2072 import membre_sans_objet
    assert membre_sans_objet(True, None) is True

def _semer_dependance(db, soc, nature='Parking', usage='parking', prete=True, pret_dependance=None, archive=False,
                      bail=False, adresse=None, taxe_dependance=False, honoraires=True):
    """Documentation retirée de la version publique."""
    _societe(db, soc)
    _loue(db, soc)
    bien(db, f'{soc}-LP', soc, 'Appartement', 'Loué' if not prete else 'Disponible')
    if prete:
        preter(db, f'{soc}-LP', f'{N - 1}-01-01', '', 'X.')
    bien(db, f'{soc}-DEP', soc, nature, 'Disponible', usage=usage)
    rattacher(db, f'{soc}-DEP', f'{soc}-LP')
    if adresse is not None:
        sql(db, "UPDATE biens SET adresse_complete = ? WHERE id_bien = ?", (adresse, f'{soc}-DEP'))
    if pret_dependance:
        _pret_lien(db, f'{soc}-DEP', pret_dependance, '', logement=f'{soc}-LP')
    if bail:
        locataire(db, f'{soc}-LOC-DEP', f'{soc}-DEP', entree='2023-01-01')
        loyers(db, f'{soc}-LOC-DEP', range(1, 13), loyer=8000, annee=N)
    if taxe_dependance:
        _depense(db, soc, 'TFD', 'Taxe foncière', 15000, f'{N}-10-15', f'{soc}-DEP')
    if archive:
        _archiver_par_sql(db, f'{soc}-DEP')
    if honoraires:
        _depense(db, soc, 'HON', 'Frais de gestion', 60000, f'{N}-04-10')

TEXTE_LIGNE_MIXTE = "Un bien de cet immeuble est prêté gratuitement et un autre non : vérifiez le rattachement sur la fiche."
FIN = "sinon l'immeuble reçoit une part des charges communes."

FORMES = [
    ('Appartement', f"Si l'appartement 2 rue Z est prêté lui aussi, saisissez son prêt ; {FIN}"),
    ('Maison', f"Si la maison 2 rue Z est prêtée elle aussi, saisissez son prêt ; {FIN}"),
    ('Cave', f"Si la cave 2 rue Z est prêtée elle aussi, saisissez son prêt ; {FIN}"),
    ('Bureaux', f"Si les bureaux 2 rue Z sont prêtés eux aussi, saisissez leur prêt ; {FIN}"),
    ('Local commercial', f"Si le local commercial 2 rue Z est prêté lui aussi, saisissez son prêt ; {FIN}"),
    ('Parking', f"Si le parking 2 rue Z est prêté lui aussi, saisissez son prêt ; {FIN}"),
    ('Studio', f"Si le studio 2 rue Z est prêté lui aussi, saisissez son prêt ; {FIN}"),
    ('Terrain', f"Si le terrain 2 rue Z est prêté lui aussi, saisissez son prêt ; {FIN}"),
    ('', f"Si le bien 2 rue Z est prêté lui aussi, saisissez son prêt ; {FIN}"),
    ('Garage', f"Si le bien 2 rue Z (garage) est prêté lui aussi, saisissez son prêt ; {FIN}"),
    ('  PARKING ', f"Si le parking 2 rue Z est prêté lui aussi, saisissez son prêt ; {FIN}"),
]

@pytest.mark.parametrize('nature, phrase', FORMES)
def test_c4_la_ligne_de_l_immeuble_porte_une_phrase_selon_la_nature_de_la_dependance(app_test, db_test, nature, phrase):
    from bs4 import BeautifulSoup
    soc = 'SOC-C4P'
    _semer_dependance(db_test, soc, nature=nature, usage='parking', adresse='2 rue Z')
    synthese = _synthese(soc)

    lp = ligne_cadre_iv(synthese, f'{soc}-LP')
    assert lp['dependances_sans_pret'] == [{'id_bien': f'{soc}-DEP', 'phrase': phrase, 'lien': f'/biens/{soc}-DEP/modifier'}]
    assert _points(synthese) == []
    soupe = BeautifulSoup(app_test.get(f'/fiscal/2072/{soc}?annee={N}').get_data(as_text=True), 'html.parser')
    mixte = soupe.select_one('[data-testid="fiscal-2072-immeuble-mixte"]')
    assert mixte.get_text(' ', strip=True) == f'{TEXTE_LIGNE_MIXTE} {phrase} Saisir le prêt'
    lien = mixte.select_one('a[data-testid="fiscal-2072-immeuble-saisir-pret"]')
    assert lien['href'] == f'/biens/{soc}-DEP/modifier' and lien.get_text(strip=True) == 'Saisir le prêt'
    assert not [c for c in CODES_POINTS_PRET if f'data-alerte="{c}"' in soupe.decode()]

def test_c4_la_phrase_utilise_le_nom_court_du_bien_quand_l_adresse_est_vide(db_test):
    soc = 'SOC-C4N'
    _semer_dependance(db_test, soc, adresse='')
    lp = ligne_cadre_iv(_synthese(soc), f'{soc}-LP')

    assert [d['phrase'] for d in lp['dependances_sans_pret']] == [f"Si le parking {soc}-DEP est prêté lui aussi, saisissez son prêt ; {FIN}"]

def test_c4_la_ligne_reste_mot_pour_mot_quand_aucune_dependance_n_est_sans_pret(app_test, db_test):

    from bs4 import BeautifulSoup
    soc = 'SOC-C4Z'
    _semer_dependance(db_test, soc, bail=True)
    assert ligne_cadre_iv(_synthese(soc), f'{soc}-LP')['dependances_sans_pret'] == []
    soupe = BeautifulSoup(app_test.get(f'/fiscal/2072/{soc}?annee={N}').get_data(as_text=True), 'html.parser')
    mixte = soupe.select_one('[data-testid="fiscal-2072-immeuble-mixte"]')

    assert mixte.get_text(strip=True) == TEXTE_LIGNE_MIXTE and mixte.select_one('a') is None

def test_c4_point_ne_change_aucun_calcul_defaut_croise_5(db_test):

    soc = 'SOC-C4Q'
    _semer_dependance(db_test, soc)
    synthese = _synthese(soc)

    lp = ligne_cadre_iv(synthese, f'{soc}-LP')
    assert lp['pret_mixte'] is True and lp['retire'] is False
    assert lp['lignes']['221'] == 30000 and lp['revenu'] == -30000
    assert synthese['lignes']['2d']['montant'] == 60000 and synthese['lignes']['4']['montant'] == 600000 - 2000 - 60000

def test_c4_la_phrase_ne_rend_pas_la_2072_provisoire(app_test, db_test):
    soc = 'SOC-C4I'
    _semer_dependance(db_test, soc, honoraires=False)

    sql(db_test, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2020', '')")
    _depense(db_test, soc, 'N1', 'Frais de gestion', 10000, f'{N - 1}-04-10')
    synthese = _synthese(soc)

    assert len(ligne_cadre_iv(synthese, f'{soc}-LP')['dependances_sans_pret']) == 1
    assert synthese['alertes_provisoires'] == []
    page = app_test.get(f'/fiscal/2072/{soc}?annee={N}').get_data(as_text=True)
    assert 'data-testid="fiscal-2072-immeuble-dependance-sans-pret"' in page
    assert 'fiscal-2072-provisoire' not in page

@pytest.mark.parametrize('cas, options', [
    ('pret propre couvrant l\'annee', dict(pret_dependance=f'{N - 1}-01-01')),
    ('archivee sans montant', dict(archive=True)),
    ('archivee avec montant (le pret lui serait refuse : bien archive)', dict(archive=True, taxe_dependance=True)),
    ('logement non prete', dict(prete=False)),
    ('dependance avec son bail', dict(bail=True))])
def test_c4_la_phrase_ne_sort_pas(db_test, cas, options):
    soc = 'SOC-C4X'
    _semer_dependance(db_test, soc, **options)
    synthese = _synthese(soc)

    assert _points(synthese) == [], cas
    assert [d for i in synthese['immeubles'] for d in i['dependances_sans_pret']] == [], cas

def test_c4_la_phrase_se_tait_pour_une_dependance_qui_a_un_pret_partiel(db_test):

    soc = 'SOC-C4Y'
    _semer_dependance(db_test, soc, pret_dependance=f'{N}-07-01')

    assert [d for i in _synthese(soc)['immeubles'] for d in i['dependances_sans_pret']] == []

def test_c4_deux_dependances_sans_pret_deux_phrases_chacune_a_son_lien(app_test, db_test):
    soc = 'SOC-C4D'
    _semer_dependance(db_test, soc, nature='Parking', usage='parking', adresse='2 rue Z')
    bien(db_test, f'{soc}-CAV', soc, 'Cave', 'Disponible', usage='parking')
    rattacher(db_test, f'{soc}-CAV', f'{soc}-LP')
    sql(db_test, "UPDATE biens SET adresse_complete = '3 rue Z' WHERE id_bien = ?", (f'{soc}-CAV',))

    from bs4 import BeautifulSoup
    synthese = _synthese(soc)
    deps = ligne_cadre_iv(synthese, f'{soc}-LP')['dependances_sans_pret']

    assert _points(synthese) == []
    assert {d['id_bien']: d['phrase'] for d in deps} == {
        f'{soc}-CAV': f"Si la cave 3 rue Z est prêtée elle aussi, saisissez son prêt ; {FIN}",
        f'{soc}-DEP': f"Si le parking 2 rue Z est prêté lui aussi, saisissez son prêt ; {FIN}"}
    soupe = BeautifulSoup(app_test.get(f'/fiscal/2072/{soc}?annee={N}').get_data(as_text=True), 'html.parser')
    mixte = soupe.select_one('[data-testid="fiscal-2072-immeuble-mixte"]')
    assert sorted(a['href'] for a in mixte.select('a')) == [f'/biens/{soc}-CAV/modifier', f'/biens/{soc}-DEP/modifier']
    assert len(mixte.select('span[data-testid="fiscal-2072-immeuble-dependance-sans-pret"]')) == 2
    assert mixte.get_text(' ', strip=True).startswith(TEXTE_LIGNE_MIXTE)

def _semer_c10(db, soc, impaye):
    """Documentation retirée de la version publique."""
    _societe(db, soc)
    _loue(db, soc, 'L1')
    bien(db, f'{soc}-L2', soc, 'Appartement', 'Disponible')
    bien(db, f'{soc}-G2', soc, 'Parking', 'Disponible', usage='parking')
    rattacher(db, f'{soc}-G2', f'{soc}-L2')
    _pret_lien(db, f'{soc}-L2', f'{N - 1}-01-01', '')
    _pret_lien(db, f'{soc}-G2', f'{N - 1}-01-01', '', logement=f'{soc}-L2')
    if impaye:
        locataire(db, f'{soc}-LOCG', f'{soc}-G2', entree=f'{N}-01-01')
        sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
                "total_appele, total_encaisse_reel, statut_paiement, archive) VALUES (?, ?, ?, 10000, 0, 10000, 0, 'Impayé', 0)",
            (f'FG-{soc}', f'{N}-03', f'{soc}-LOCG'))

def test_c10_garage_prete_avec_loyer_impaye_n_est_pas_un_local(db_test):
    soc = 'SOC-C10'
    _semer_c10(db_test, soc, impaye=True)
    resultat, synthese = resultat_ir(soc, N), _synthese(soc)

    assert resultat['temoins']['nb_locaux'] == 1 and resultat['par_bien'][f'{soc}-G2']['local'] is False
    assert resultat['par_bien'][f'{soc}-G2']['pret_gratuit'] is True
    assert ligne_cadre_iv(synthese, f'{soc}-L2')['nb_locaux'] == 1
    assert ligne_cadre_iv(synthese, f'{soc}-L1')['nb_locaux'] == 1
    assert resultat['lignes']['222'] == 2000
    assert [(i['numero'], i['nb_locaux_forfait']) for i in synthese['immeubles']] == [('IV-1', 1), ('IV-2', 0)]

def test_c10_temoin_sans_impaye_meme_resultat(db_test):
    soc = 'SOC-C10T'
    _semer_c10(db_test, soc, impaye=False)
    resultat, synthese = resultat_ir(soc, N), _synthese(soc)

    assert resultat['temoins']['nb_locaux'] == 1 and resultat['lignes']['222'] == 2000
    assert ligne_cadre_iv(synthese, f'{soc}-L2')['nb_locaux'] == 1

def test_c10_avec_ou_sans_impaye_les_montants_de_la_2072_sont_les_memes(db_test):
    _semer_c10(db_test, 'SOC-C10U', impaye=True)
    _semer_c10(db_test, 'SOC-C10V', impaye=False)

    avec, sans = resultat_ir('SOC-C10U', N), resultat_ir('SOC-C10V', N)
    assert avec['lignes'] == sans['lignes']
    assert _montants(_synthese('SOC-C10U')) == _montants(_synthese('SOC-C10V'))

def test_c10_garde_fou_un_bien_prete_une_partie_de_l_annee_reste_un_local(db_test):

    soc = 'SOC-C10P'
    _societe(db_test, soc)
    _loue(db_test, soc, 'L1')
    _loue(db_test, soc, 'L2', mois=range(1, 7))
    preter(db_test, f'{soc}-L2', f'{N}-07-01', '', 'X.')
    resultat, synthese = resultat_ir(soc, N), _synthese(soc)

    assert resultat['par_bien'][f'{soc}-L2']['local'] is True
    assert resultat['temoins']['nb_locaux'] == 2
    assert resultat['par_bien'][f'{soc}-L2']['222'] == 2000 and resultat['lignes']['222'] == 4000
    assert ligne_cadre_iv(synthese, f'{soc}-L2')['nb_locaux'] == 1 and ligne_cadre_iv(synthese, f'{soc}-L2')['nb_locaux_forfait'] == 1

def test_c10_garde_fou_une_dependance_louee_a_un_tiers_dans_un_immeuble_pret_une_partie_de_l_annee_compte(db_test):

    soc = 'SOC-C10Q'
    _societe(db_test, soc)
    _loue(db_test, soc, 'L1')
    _loue(db_test, soc, 'L2', mois=range(1, 7))
    bien(db_test, f'{soc}-G2', soc, 'Parking', 'Loué', usage='parking')
    rattacher(db_test, f'{soc}-G2', f'{soc}-L2')
    locataire(db_test, f'{soc}-LOCG', f'{soc}-G2', entree='2023-01-01')
    loyers(db_test, f'{soc}-LOCG', range(1, 7), loyer=8000, annee=N)
    _pret_lien(db_test, f'{soc}-L2', f'{N}-07-01', '')
    _pret_lien(db_test, f'{soc}-G2', f'{N}-07-01', '', logement=f'{soc}-L2')
    resultat, synthese = resultat_ir(soc, N), _synthese(soc)

    assert resultat['temoins']['nb_locaux'] == 3
    assert ligne_cadre_iv(synthese, f'{soc}-L2')['nb_locaux'] == 2

def _semer_pret_ouvert_puis_archive(db, soc, regime, avec_taxe):
    """Documentation retirée de la version publique."""
    if regime == 'IR':
        societe(db, soc, regime, associes=((f'A-{soc}', 'A. Test', 100.0),))
    else:
        societe(db, soc, regime)
    bien(db, f'{soc}-L1', soc, 'Appartement', 'Loué')
    locataire(db, f'{soc}-LOC', f'{soc}-L1', entree='2023-01-01')
    loyers(db, f'{soc}-LOC', range(1, 13), annee=N)
    bien(db, f'{soc}-LP', soc, 'Appartement', 'Disponible')
    if avec_taxe:
        depense(db, f'D-{soc}-TF', 'Taxe foncière', 120000, f'{N}-10-15', soc, f'{soc}-LP', part_teom=0)
    preter(db, f'{soc}-LP', f'{N - 2}-01-01', '', 'X.')

def _societe_fiscale(soc):
    from db.fiscal.par_regime import get_synthese_fiscale_v2
    return next(s for s in get_synthese_fiscale_v2(N, soc)['societes'] if s['id_societe'] == soc)

@pytest.mark.parametrize('cas, regime, avec_taxe, information', [
    ('a IS sans montant', 'IS', False, False),
    ('b IS avec taxe fonciere (garde-fou)', 'IS', True, True),
    ('d LMNP sans montant', 'LMNP', False, False),
    ('c IR (rien ne change)', 'IR', False, False)])
def test_c3_h_l_information_bien_prete_ne_sort_pas_pour_un_bien_archive_sans_montant(db_test, cas, regime, avec_taxe, information):

    soc = 'SOC-C3H'
    _semer_pret_ouvert_puis_archive(db_test, soc, regime, avec_taxe)
    avant = _societe_fiscale(soc)
    codes_avant = [(i['code'], i['id_bien']) for i in avant.get('informations', [])]
    assert codes_avant == ([('bien_prete_gratuitement', f'{soc}-LP')] if regime != 'IR' else [])

    _archiver_par_sql(db_test, f'{soc}-LP')
    apres = _societe_fiscale(soc)

    attendu = [('bien_prete_gratuitement', f'{soc}-LP')] if information else []
    assert [(i['code'], i['id_bien']) for i in apres.get('informations', [])] == attendu, cas
    assert apres['totaux'] == avant['totaux'], cas

@pytest.mark.parametrize('forme', ['Nom propre', 'Indivision'])
def test_c3_h_meuble_l_information_reste_pour_un_bien_meuble_archive_avec_taxe_fonciere(db_test, forme):

    soc = 'SOC-C3M'
    _semer_pret_ouvert_puis_archive(db_test, soc, 'LMNP', True)
    sql(db_test, "UPDATE societes SET forme_juridique = ? WHERE id_societe = ?", (forme, soc))
    sql(db_test, "UPDATE biens SET regime_location = 'Meublé' WHERE id_bien = ?", (f'{soc}-LP',))
    avant = _societe_fiscale(soc)
    assert [(i['code'], i['id_bien']) for i in avant.get('informations', [])] == [('bien_prete_gratuitement', f'{soc}-LP')]

    _archiver_par_sql(db_test, f'{soc}-LP')
    apres = _societe_fiscale(soc)

    assert [(i['code'], i['id_bien']) for i in apres.get('informations', [])] == [('bien_prete_gratuitement', f'{soc}-LP')]
    assert apres['totaux'] == avant['totaux']
