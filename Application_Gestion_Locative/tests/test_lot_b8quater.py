"""Documentation retirée de la version publique."""
import sqlite3
from pathlib import Path

import pytest

from db.gestion import (
    duree_reconduction_tacite, est_bailleur_personne_morale, get_baux_a_renouveler,
    renouveler_bail_tacite,
)
from tests.test_lot_b6_sauvegarde_avant_migration import _sql                       # noqa: F401
from tests.test_revision_irl_serie import calc, contrat, horloge_fixee               # noqa: F401

RACINE = Path(__file__).resolve().parent.parent

LIB_RENOUV = 'Dernière reconduction ou dernier renouvellement du bail (fiche locataire)'
LIB_EXPIR = 'Date d’expiration du bail (fiche locataire)'
LIB_REGIME = 'Date de conclusion ou de dernière reconduction / renouvellement du contrat'
ECRAN = 'Références du bail / série INSEE'

def _g1(db_path, forme='SCI', expiration='2022-03-01', regime_contrat='2016-03-01', classe='F',
        regime_bien='Vide', entree='2016-03-01', renouvellement=''):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(db_path) as c:
        c.execute("UPDATE societes SET forme_juridique=? WHERE id_societe='A'", (forme,))
        c.execute("UPDATE biens SET dpe_classe=?, regime_location=? WHERE id_bien='BA'", (classe, regime_bien))
        c.execute("UPDATE locataires SET date_entree_bail=?, date_expiration_bail=?, renouvellement_tacite=1,"
                  "date_dernier_renouvellement=?, trimestre_irl_ref='T1-2024' WHERE id_locataire='LA'",
                  (entree, expiration, renouvellement))
        c.execute("UPDATE contrats_revision_irl SET trimestre='T1', premiere_echeance='2017-03-01',"
                  "premiere_annee_indice=2016, date_contrat_regime=? WHERE id_locataire='LA'", (regime_contrat,))

def _dates(db_path, loc='LA'):
    """Documentation retirée de la version publique."""
    return _sql(db_path, "SELECT date_expiration_bail, date_dernier_renouvellement FROM locataires WHERE id_locataire=?", (loc,))[0]

def _regime_contrat(db_path):
    return _sql(db_path, "SELECT date_contrat_regime FROM contrats_revision_irl WHERE id_locataire='LA'")[0][0]

def _journal(db_path, type_action):
    return _sql(db_path, "SELECT description, detail_avant, detail_apres FROM journal_audit "
                         "WHERE type_action=? ORDER BY id_action", (type_action,))

def _etat(db_path):
    """Documentation retirée de la version publique."""
    return tuple(tuple(_sql(db_path, 'SELECT * FROM ' + table)) for table in
                 ('locataires', 'contrats_revision_irl', 'historique_revisions', 'journal_audit'))

def _gabarits():
    return ' '.join(p.read_text(encoding='utf-8') for p in (RACINE / 'templates').glob('*.html'))

def _page_de(app_test, url, **donnees):
    return app_test.post(url, data=donnees, follow_redirects=True).get_data(as_text=True)

@pytest.mark.parametrize('forme, attendu', [
    ('SCI', True), ('S.C.I.', True), ('sci', True), ('SARL', True), ('SAS', True), ('EURL', True),
    ('Société civile', True), ('SCI-Tamarix', True),
    ('SCI familiale', False), ('SCI Familiale', False), ('Indivision', False), ('Nom propre', False),
    ('Particulier', False), ('Personne physique', False),
    ('', False), (None, False), ('Autre', False), ('  ', False),

    ('SCI de famille', False), ('S.C.I. de famille', False), ('SCI DE FAMILLE', False), ('sci familiale', False),
    ('S.C.I. familiale', False), ('SCI familiale entre freres', False),
    ('Société civile familiale', False), ('societe civile familiale', False), ('SC familiale', False),
    ('SARL familiale', True), ('SAS familiale', True), ('EURL de famille', True), ('SC', True), ('GFA', True),
    ('GFA familial', True), ('Société civile', True), ('SCI Familiarité', True), ('Société familiale', True), ('Société anonyme familiale', True),
], ids=['sci', 'sci_points', 'sci_minuscule', 'sarl', 'sas', 'eurl', 'societe_civile', 'sci_tiret',
        'sci_familiale', 'sci_familiale_majuscule', 'indivision', 'nom_propre', 'particulier',
        'personne_physique', 'vide', 'none', 'autre', 'espaces',
        'sci_de_famille', 'sci_points_de_famille', 'sci_de_famille_majuscules', 'sci_familiale_minuscule',
        'sci_points_familiale', 'sci_familiale_entre_freres', 'societe_civile_familiale_accent',
        'societe_civile_familiale_sans_accent', 'sc_familiale', 'sarl_familiale', 'sas_familiale',
        'eurl_de_famille', 'sc', 'gfa', 'gfa_familial', 'societe_civile_seule', 'sci_famili_sans_etre_familiale', 'societe_familiale_non_civile',
        'sa_familiale'])
def test_forme_du_bailleur_personne_morale_ou_non(forme, attendu):
    """Documentation retirée de la version publique."""
    assert est_bailleur_personne_morale(forme) is attendu

CAS_DUREES = [
    ('Vide', '', 3), ('Vide', 'Nom propre', 3), ('Vide', 'SCI familiale', 3), ('Vide', 'Indivision', 3),
    ('Vide', 'Autre', 3), ('Vide', 'SCI', 6), ('Vide', 'S.C.I.', 6), ('Vide', 'SARL', 6), ('Vide', 'SAS', 6),
    ('Vide', 'EURL', 6), ('Meublé', '', 1), ('Meublé', 'SCI', 1), ('Meublé', 'Nom propre', 1),
    ('Vide', 'SCI de famille', 3), ('Vide', 'Société civile familiale', 3), ('Vide', 'SARL familiale', 6),
    ('Vide', 'SC', 6), ('Vide', 'GFA', 6), ('Meublé', 'SARL familiale', 1),
]
IDS_DUREES = ['vide_forme_vide', 'vide_nom_propre', 'vide_sci_familiale', 'vide_indivision', 'vide_autre',
              'vide_sci', 'vide_sci_points', 'vide_sarl', 'vide_sas', 'vide_eurl', 'meuble_forme_vide',
              'meuble_sci', 'meuble_nom_propre', 'vide_sci_de_famille', 'vide_societe_civile_familiale',
              'vide_sarl_familiale', 'vide_sc', 'vide_gfa', 'meuble_sarl_familiale']

@pytest.mark.parametrize('regime, forme', [('Commercial 3-6-9', 'SCI'), ('Commercial 3-6-9', ''), ('Précaire', 'SCI'),
                                           ('Précaire', 'Nom propre'), ('commercial', 'SCI')],
                         ids=['commercial_sci', 'commercial_forme_vide', 'precaire_sci', 'precaire_nom_propre', 'commercial_minuscule'])
def test_commercial_et_precaire_ne_se_reconduisent_pas_et_ne_changent_rien(contrat, regime, forme):
    """Documentation retirée de la version publique."""
    _g1(contrat, forme=forme, regime_bien=regime)
    assert duree_reconduction_tacite(regime, forme, '2016-03-01', '2022-03-01')[0] is None
    avant = _etat(contrat)
    with pytest.raises(ValueError) as erreur:
        renouveler_bail_tacite('LA')
    assert 'L145-9' in str(erreur.value) and 'L145-5' in str(erreur.value) and 'rien à reconduire' in str(erreur.value)
    assert _etat(contrat) == avant

def test_l_ecran_affiche_le_motif_commercial_sans_bouton(contrat, app_test):
    _g1(contrat, regime_bien='Commercial 3-6-9')
    ligne = [b for b in get_baux_a_renouveler(jours_horizon=365) if b['id_locataire'] == 'LA'][0]
    assert ligne['duree_renouvellement'] is None and ligne['reconductible_maintenant'] is False and 'L145-9' in ligne['motif_refus']
    page = app_test.get('/renouvellement?horizon=365').get_data(as_text=True)
    assert 'L145-9' in page and '/renouvellement/LA/appliquer' not in page
    assert 'L145-9' not in _gabarits()

@pytest.mark.parametrize('regime, forme, annees', CAS_DUREES, ids=IDS_DUREES)
def test_la_reconduction_ajoute_la_duree_legale_a_l_ancienne_expiration(contrat, regime, forme, annees):
    """Documentation retirée de la version publique."""
    _g1(contrat, forme=forme, regime_bien=regime)
    nouvelle = renouveler_bail_tacite('LA')
    attendu = f'{2022 + annees}-03-01'
    assert nouvelle == attendu and _dates(contrat) == (attendu, '2022-03-01')

@pytest.mark.parametrize('regime, forme, annees', CAS_DUREES, ids=IDS_DUREES)
def test_la_regle_pure_donne_les_memes_durees(regime, forme, annees):
    assert duree_reconduction_tacite(regime, forme, '2016-03-01', '2022-03-01') == (annees, '')

def test_la_reconduction_enregistre_la_date_reelle_pas_la_date_du_jour(contrat):
    """Documentation retirée de la version publique."""
    _g1(contrat)
    renouveler_bail_tacite('LA')
    expiration, reconduction = _dates(contrat)
    assert reconduction == '2022-03-01' and reconduction != '2026-09-27'
    assert expiration == '2028-03-01'

def test_une_reconduction_successive_part_de_la_reconduction_precedente(contrat):
    """Documentation retirée de la version publique."""
    _g1(contrat, forme='', expiration='2019-03-01')
    assert renouveler_bail_tacite('LA') == '2022-03-01' and _dates(contrat) == ('2022-03-01', '2019-03-01')
    assert renouveler_bail_tacite('LA') == '2025-03-01' and _dates(contrat) == ('2025-03-01', '2022-03-01')
    assert renouveler_bail_tacite('LA') == '2028-03-01' and _dates(contrat) == ('2028-03-01', '2025-03-01')
    with pytest.raises(ValueError, match='avant le terme'):
        renouveler_bail_tacite('LA')

def test_le_29_fevrier_ne_fait_pas_planter_la_reconduction(contrat):
    _g1(contrat, forme='', expiration='2024-02-29', entree='2021-02-28')
    assert renouveler_bail_tacite('LA') == '2027-02-28' and _dates(contrat) == ('2027-02-28', '2024-02-29')

@pytest.mark.parametrize('expiration, reconduit', [('2026-09-26', True), ('2026-09-27', True), ('2026-09-28', False)],
                         ids=['veille', 'jour_meme', 'lendemain'])
def test_expiration_future_pas_de_reconduction(contrat, expiration, reconduit):
    """Documentation retirée de la version publique."""
    _g1(contrat, forme='', expiration=expiration, entree='2020-09-28')
    if reconduit:
        assert renouveler_bail_tacite('LA') == f'{int(expiration[:4]) + 3}{expiration[4:]}'
        assert _dates(contrat)[1] == expiration
    else:
        avant = _etat(contrat)
        with pytest.raises(ValueError) as erreur:
            renouveler_bail_tacite('LA')
        assert 'avant le terme' in str(erreur.value) and '28/09/2026' in str(erreur.value)
        assert _etat(contrat) == avant

def test_bail_mobilite_non_reconductible_quelle_que_soit_la_forme(contrat):
    _g1(contrat, forme='SCI', regime_bien='Mobilité', entree='2025-12-01', expiration='2026-08-31')
    avant = _etat(contrat)
    with pytest.raises(ValueError, match='mobilité'):
        renouveler_bail_tacite('LA')
    assert _etat(contrat) == avant

@pytest.mark.parametrize('expiration, reconduit', [
    ('2026-05-31', False), ('2026-08-29', False), ('2026-08-30', False), ('2026-08-31', True), ('2026-09-01', True)],
    ids=['neuf_mois', 'deux_jours_avant', 'un_jour_avant_la_borne', 'borne_un_an_moins_un_jour', 'un_an_pile'])
def test_bail_meuble_de_moins_d_un_an_est_un_bail_etudiant_non_reconductible(contrat, expiration, reconduit):
    """Documentation retirée de la version publique."""
    _g1(contrat, forme='', regime_bien='Meublé', entree='2025-09-01', expiration=expiration)
    if reconduit:
        assert renouveler_bail_tacite('LA') == f'2027{expiration[4:]}'
        assert _dates(contrat)[1] == expiration
    else:
        avant = _etat(contrat)
        with pytest.raises(ValueError) as erreur:
            renouveler_bail_tacite('LA')
        assert 'moins d' in str(erreur.value) and 'étudiant' in str(erreur.value)
        assert 'corrigez la date d' in str(erreur.value)
        assert _etat(contrat) == avant

def test_une_duree_courte_ne_vise_que_le_meuble(contrat):
    """Documentation retirée de la version publique."""
    _g1(contrat, forme='', regime_bien='Vide', entree='2025-09-01', expiration='2026-05-31')
    assert renouveler_bail_tacite('LA') == '2029-05-31'

def test_locataire_ou_expiration_introuvable_renvoie_none(contrat):
    assert renouveler_bail_tacite('INCONNU') is None
    _g1(contrat, expiration='pas une date')
    assert renouveler_bail_tacite('LA') is None

def test_la_reconduction_est_journalisee_avant_et_apres(contrat):
    _g1(contrat)
    renouveler_bail_tacite('LA', ip_source='127.0.0.1')
    lignes = _journal(contrat, 'renouvellement_bail')
    assert len(lignes) == 1
    description, avant, apres = lignes[0]
    assert avant == 'expiration=2022-03-01, dernier_renouvellement=(vide)'
    assert apres == 'expiration=2028-03-01, dernier_renouvellement=2022-03-01'
    assert 'reconduction du 2022-03-01' in description and '6 an(s)' in description

def test_un_refus_n_ecrit_aucune_ligne_de_journal(contrat):
    _g1(contrat, regime_bien='Mobilité', entree='2025-12-01', expiration='2026-08-31')
    with pytest.raises(ValueError):
        renouveler_bail_tacite('LA')
    assert _journal(contrat, 'renouvellement_bail') == []

def test_g1c_apres_renouvellements_tacites_la_revision_se_calcule(contrat, app_test):
    """Documentation retirée de la version publique."""
    _g1(contrat)
    reponse = app_test.post('/renouvellement/LA/appliquer')
    assert reponse.status_code == 302
    assert _dates(contrat) == ('2028-03-01', '2022-03-01')
    assert _regime_contrat(contrat) == '2022-03-01'
    p = calc(contrat)
    assert (p['ancien_loyer'], p['nouveau_loyer']) == (100000, 101401)

@pytest.mark.parametrize('avant, apres_attendu', [
    ('2022-02-28', '2022-03-01'), ('2022-03-01', '2022-03-01'), ('2022-03-02', '2022-03-02'), ('2023-01-01', '2023-01-01')],
    ids=['veille_avancee', 'meme_jour_inchange', 'lendemain_conservee', 'plus_recente_conservee'])
def test_la_reference_irl_n_est_avancee_que_si_elle_est_anterieure(contrat, avant, apres_attendu):
    _g1(contrat, regime_contrat=avant)
    renouveler_bail_tacite('LA')
    assert _regime_contrat(contrat) == apres_attendu
    assert (len(_journal(contrat, 'renouvellement_bail')[0][0].split('alignée')) == 2) == (avant < '2022-03-01')

def test_la_reference_irl_alignee_est_nommee_dans_le_journal(contrat):
    _g1(contrat)
    renouveler_bail_tacite('LA')
    assert '2016-03-01 -> 2022-03-01' in _journal(contrat, 'renouvellement_bail')[0][0]

def test_sans_ligne_de_references_irl_rien_n_est_cree(contrat):
    _sql(contrat, "DELETE FROM contrats_revision_irl WHERE id_locataire='LA'")
    _g1(contrat)
    assert renouveler_bail_tacite('LA') == '2028-03-01'
    assert _sql(contrat, "SELECT COUNT(*) FROM contrats_revision_irl WHERE id_locataire='LA'") == [(0,)]

def test_l_ecran_annonce_la_duree_que_le_geste_applique(contrat):
    """Documentation retirée de la version publique."""
    for regime, forme, annees in CAS_DUREES:
        _g1(contrat, forme=forme, regime_bien=regime, expiration='2022-03-01')
        ligne = [b for b in get_baux_a_renouveler(jours_horizon=365) if b['id_locataire'] == 'LA'][0]
        assert (ligne['duree_renouvellement'], ligne['nouvelle_expiration']) == (annees, f'{2022 + annees}-03-01'), (regime, forme)
        assert ligne['reconductible_maintenant'] is True

        assert bool(ligne['point_sci']) == (regime == 'Vide' and forme in ('SCI', 'S.C.I.')), (regime, forme)
        assert renouveler_bail_tacite('LA') == ligne['nouvelle_expiration'], (regime, forme)

def test_l_ecran_dit_pourquoi_un_bail_n_est_pas_reconductible(contrat, app_test):
    _g1(contrat, regime_bien='Mobilité', entree='2025-12-01', expiration='2026-08-31')
    ligne = [b for b in get_baux_a_renouveler(jours_horizon=365) if b['id_locataire'] == 'LA'][0]
    assert ligne['duree_renouvellement'] is None and ligne['nouvelle_expiration'] == ''
    assert 'bail mobilité' in ligne['motif_refus'] and ligne['reconductible_maintenant'] is False
    page = app_test.get('/renouvellement?horizon=365').get_data(as_text=True)
    assert 'ni renouvelable ni reconductible' in page
    assert 'ni renouvelable ni reconductible' not in _gabarits()
    assert '/renouvellement/LA/appliquer' not in page

def test_l_ecran_n_offre_pas_le_geste_avant_le_terme(contrat, app_test):
    _g1(contrat, forme='', expiration='2026-09-28', entree='2020-09-28')
    ligne = [b for b in get_baux_a_renouveler(jours_horizon=365) if b['id_locataire'] == 'LA'][0]
    assert ligne['reconductible_maintenant'] is False and ligne['duree_renouvellement'] == 3
    assert '/renouvellement/LA/appliquer' not in app_test.get('/renouvellement?horizon=365').get_data(as_text=True)
    _g1(contrat, forme='', expiration='2026-09-27', entree='2020-09-28')
    assert '/renouvellement/LA/appliquer' in app_test.get('/renouvellement?horizon=365').get_data(as_text=True)

def test_le_geste_refuse_est_dit_a_l_ecran_et_n_ecrit_rien(contrat, app_test):
    _g1(contrat, regime_bien='Mobilité', entree='2025-12-01', expiration='2026-08-31')
    avant = _etat(contrat)
    page = _page_de(app_test, '/renouvellement/LA/appliquer')
    assert 'ni renouvelable ni reconductible' in page and 'Bail renouvelé tacitement' not in page
    assert _etat(contrat) == avant

def test_le_message_du_refus_est_celui_du_flash_pas_celui_de_la_ligne_du_tableau(contrat, app_test):
    """Documentation retirée de la version publique."""
    _g1(contrat, forme='', expiration='2026-09-28', entree='2020-09-28')
    avant = _etat(contrat)
    page = _page_de(app_test, '/renouvellement/LA/appliquer')
    assert 'avant le terme : le bail expire le 28/09/2026' in page and 'Bail renouvelé tacitement' not in page
    assert _etat(contrat) == avant
    _g1(contrat, regime_bien='Mobilité', entree='2025-12-01', expiration='2026-08-31')
    page = _page_de(app_test, '/renouvellement/LA/appliquer')
    assert page.count('ni renouvelable ni reconductible') == 2

def test_le_geste_reussi_dit_la_nouvelle_expiration(contrat, app_test):
    _g1(contrat)
    page = _page_de(app_test, '/renouvellement/LA/appliquer')
    assert 'Bail renouvelé tacitement jusqu' in page and '2028-03-01' in page
    assert len(_journal(contrat, 'renouvellement_bail')) == 1

def test_renouveler_tous_applique_les_reconductibles_et_dit_les_refus(contrat, app_test):
    _g1(contrat)
    _sql(contrat, "UPDATE biens SET regime_location='Mobilité' WHERE id_bien='BB'")
    _sql(contrat, "UPDATE locataires SET date_entree_bail='2025-12-01', date_expiration_bail='2026-08-31',"
                  "renouvellement_tacite=1 WHERE id_locataire='LB'")
    avant_lb = _dates(contrat, 'LB')
    page = _page_de(app_test, '/renouvellement/appliquer-tous')
    assert '1 bail(s) reconduit(s) d&#39;une période : Fictif A.' in page
    assert '1 bail(s) RESTENT échus : Fictif B.' in page
    assert 'Fictif B : Reconduction tacite impossible' in page
    assert _dates(contrat) == ('2028-03-01', '2022-03-01') and _dates(contrat, 'LB') == avant_lb

def _formulaire(**surcharge):
    donnees = dict(clause='1', territoire='continental', trimestre='T2', premiere_echeance='2025-09-01',
                   premiere_annee_indice='2025', date_contrat_regime='2024-09-01', date_demande='2026-09-15',
                   source_contrat='Bail fictif, clause 5', source_notification='Notification fictive, lettre et preuve d’envoi')
    donnees.update(surcharge)
    return donnees

def test_l_ecran_des_references_offre_les_deux_champs_avec_leur_valeur(contrat, app_test):
    _g1(contrat, expiration='2028-03-01', renouvellement='2022-03-01')
    page = app_test.get('/revision/LA/references').get_data(as_text=True)
    assert LIB_RENOUV in page and LIB_EXPIR in page and LIB_REGIME in page
    assert 'name="date_dernier_renouvellement" value="2022-03-01"' in page
    assert 'name="date_expiration_bail" value="2028-03-01"' in page

def test_corriger_les_deux_dates_les_enregistre_et_les_journalise(contrat, app_test):
    _g1(contrat, expiration='2025-03-01', renouvellement='2026-09-27')
    reponse = app_test.post('/revision/LA/references', data=_formulaire(
        date_dernier_renouvellement='2022-03-01', date_expiration_bail='2028-03-01'))
    assert reponse.status_code == 302
    assert _dates(contrat) == ('2028-03-01', '2022-03-01')
    (description, avant, apres), = _journal(contrat, 'modification')
    assert avant == 'dernier_renouvellement=2026-09-27, expiration=2025-03-01'
    assert apres == 'dernier_renouvellement=2022-03-01, expiration=2028-03-01'
    assert 'Références du bail / série INSEE' in description

def test_enregistrer_sans_changer_les_dates_n_ecrit_pas_de_journal(contrat, app_test):
    _g1(contrat, expiration='2028-03-01', renouvellement='2022-03-01')
    assert app_test.post('/revision/LA/references', data=_formulaire(
        date_dernier_renouvellement='2022-03-01', date_expiration_bail='2028-03-01')).status_code == 302
    assert _journal(contrat, 'modification') == [] and _dates(contrat) == ('2028-03-01', '2022-03-01')

def test_un_post_sans_les_champs_de_dates_les_laisse_intactes(contrat, app_test):
    """Documentation retirée de la version publique."""
    _g1(contrat, expiration='2028-03-01', renouvellement='2022-03-01')
    assert app_test.post('/revision/LA/references', data=_formulaire()).status_code == 302
    assert _dates(contrat) == ('2028-03-01', '2022-03-01') and _journal(contrat, 'modification') == []

def test_vider_la_reconduction_est_permis_et_journalise(contrat, app_test):
    _g1(contrat, expiration='2028-03-01', renouvellement='2022-03-01')
    assert app_test.post('/revision/LA/references', data=_formulaire(
        date_dernier_renouvellement='', date_expiration_bail='2028-03-01')).status_code == 302
    assert _dates(contrat) == ('2028-03-01', '')
    assert '(vide)' in _journal(contrat, 'modification')[0][2]

def test_une_seule_des_deux_dates_modifiee(contrat, app_test):
    _g1(contrat, expiration='2028-03-01', renouvellement='2022-03-01')
    assert app_test.post('/revision/LA/references', data=_formulaire(date_expiration_bail='2029-03-01')).status_code == 302
    assert _dates(contrat) == ('2029-03-01', '2022-03-01')

REFUS_DATES = [
    ('veille_entree', dict(date_dernier_renouvellement='2016-02-29'), 'précède l’entrée dans les lieux', '2016-02-29'),
    ('lendemain_aujourdhui', dict(date_dernier_renouvellement='2026-09-28', date_expiration_bail='2030-01-01'),
     'postérieur à aujourd’hui', '2026-09-28'),
    ('date_invalide', dict(date_dernier_renouvellement='31/02/2022'), 'date invalide', ''),
    ('expiration_egale_reconduction', dict(date_dernier_renouvellement='2022-03-01', date_expiration_bail='2022-03-01'),
     'doit suivre «', '2022-03-01'),
    ('expiration_avant_reconduction', dict(date_dernier_renouvellement='2022-03-01', date_expiration_bail='2022-02-28'),
     'doit suivre «', '2022-02-28'),
    ('expiration_egale_entree', dict(date_dernier_renouvellement='', date_expiration_bail='2016-03-01'),
     'doit suivre l’entrée dans les lieux', '2016-03-01'),
    ('expiration_avant_entree', dict(date_dernier_renouvellement='', date_expiration_bail='2016-02-29'),
     'doit suivre l’entrée dans les lieux', '2016-02-29'),
    ('expiration_videe', dict(date_dernier_renouvellement='2022-03-01', date_expiration_bail=''),
     'ne peut pas être vidée', ''),
    ('expiration_invalide', dict(date_dernier_renouvellement='2022-03-01', date_expiration_bail='demain'),
     'date invalide', ''),
]

@pytest.mark.parametrize('surcharge, fragment, valeur', [c[1:] for c in REFUS_DATES], ids=[c[0] for c in REFUS_DATES])
def test_une_date_hors_bornes_est_refusee_sans_rien_ecrire(contrat, app_test, surcharge, fragment, valeur):
    _g1(contrat, expiration='2028-03-01', renouvellement='2022-03-01')
    avant = _etat(contrat)
    reponse = app_test.post('/revision/LA/references', data=_formulaire(**surcharge))
    page = reponse.get_data(as_text=True)
    assert reponse.status_code == 200
    assert fragment in page and (valeur in page if valeur else True)
    assert fragment not in _gabarits()
    assert _etat(contrat) == avant

def test_saisir_la_reconduction_sans_deplacer_l_expiration_echue_est_refuse_et_dit_quoi_faire(contrat, app_test):
    """Documentation retirée de la version publique."""
    _g1(contrat, expiration='2022-03-01', renouvellement='')
    avant = _etat(contrat)
    page = app_test.post('/revision/LA/references', data=_formulaire(date_dernier_renouvellement='2022-03-01')).get_data(as_text=True)
    assert f'« {LIB_EXPIR} » (2022-03-01) doit suivre « {LIB_RENOUV} » (2022-03-01)' in page
    assert _etat(contrat) == avant
    assert app_test.post('/revision/LA/references', data=_formulaire(
        date_dernier_renouvellement='2022-03-01', date_expiration_bail='2028-03-01')).status_code == 302

@pytest.mark.parametrize('surcharge, attendu', [
    (dict(date_dernier_renouvellement='2016-03-01'), ('2028-03-01', '2016-03-01')),
    (dict(date_dernier_renouvellement='2026-09-27', date_expiration_bail='2029-09-27'), ('2029-09-27', '2026-09-27')),
    (dict(date_dernier_renouvellement='2022-03-01', date_expiration_bail='2022-03-02'), ('2022-03-02', '2022-03-01')),
    (dict(date_dernier_renouvellement='', date_expiration_bail='2016-03-02'), ('2016-03-02', '')),
], ids=['reconduction_jour_de_l_entree', 'reconduction_aujourdhui', 'expiration_lendemain_reconduction',
        'expiration_lendemain_entree'])
def test_les_bornes_exactes_sont_acceptees(contrat, app_test, surcharge, attendu):
    _g1(contrat, expiration='2028-03-01', renouvellement='2022-03-01')
    assert app_test.post('/revision/LA/references', data=_formulaire(**surcharge)).status_code == 302
    assert _dates(contrat) == attendu

def test_une_ancienne_incoherence_ne_bloque_pas_l_enregistrement_d_autres_references(contrat, app_test):
    """Documentation retirée de la version publique."""
    _g1(contrat, expiration='2025-03-01', renouvellement='2026-09-27')
    assert app_test.post('/revision/LA/references', data=_formulaire(
        date_dernier_renouvellement='2026-09-27', date_expiration_bail='2025-03-01', source_contrat='Autre')).status_code == 302
    assert _sql(contrat, "SELECT source_contrat FROM contrats_revision_irl WHERE id_locataire='LA'") == [('Autre',)]

def test_une_ancienne_reconduction_fausse_ne_bloque_pas_la_correction_de_l_expiration(contrat, app_test):
    """Documentation retirée de la version publique."""
    _g1(contrat, expiration='2025-03-01', renouvellement='2027-01-01')
    assert app_test.post('/revision/LA/references', data=_formulaire(
        date_dernier_renouvellement='2027-01-01', date_expiration_bail='2030-01-01')).status_code == 302
    assert _dates(contrat) == ('2030-01-01', '2027-01-01')

def test_references_refusees_ecrivent_aussi_peu_que_les_dates_refusees(contrat, app_test):
    """Documentation retirée de la version publique."""
    _g1(contrat, expiration='2028-03-01', renouvellement='2022-03-01')
    avant = _etat(contrat)
    app_test.post('/revision/LA/references', data=_formulaire(
        territoire='mars', date_dernier_renouvellement='2023-03-01', date_expiration_bail='2029-03-01'))
    assert _etat(contrat) == avant
    app_test.post('/revision/LA/references', data=_formulaire(
        source_contrat='Nouvelle piece', date_dernier_renouvellement='2026-09-28'))
    assert _etat(contrat) == avant

def test_les_references_d_un_locataire_hors_habitation_ou_inconnu_restent_en_404(contrat, app_test):
    assert app_test.post('/revision/INCONNU/references', data=_formulaire()).status_code == 404

def test_le_refus_de_reconduction_incoherente_nomme_le_champ_et_l_ecran(contrat):
    """Documentation retirée de la version publique."""
    _g1(contrat, expiration='2025-03-01', renouvellement='2026-09-28')
    with pytest.raises(ValueError) as erreur:
        calc(contrat)
    message = str(erreur.value)
    assert f'« {LIB_RENOUV} »' in message and f'« {ECRAN} »' in message
    assert '2026-09-28' in message and '2026-09-27' in message and '2016-03-01' in message
    _g1(contrat, expiration='2025-03-01', renouvellement='2016-02-29')
    with pytest.raises(ValueError, match='entrée du 2016-03-01'):
        calc(contrat)

def test_le_refus_de_qualification_perimee_nomme_le_champ_et_l_ecran(contrat):
    _g1(contrat, expiration='2028-03-01', renouvellement='2022-03-01', regime_contrat='2016-03-01')
    with pytest.raises(ValueError) as erreur:
        calc(contrat)
    message = str(erreur.value)
    assert 'qualification IRL périmée' in message and f'« {LIB_REGIME} »' in message and f'« {ECRAN} »' in message

def test_les_libelles_des_messages_sont_ceux_de_l_ecran(contrat, app_test):
    """Documentation retirée de la version publique."""
    page = app_test.get('/revision/LA/references').get_data(as_text=True)
    for libelle in (LIB_RENOUV, LIB_EXPIR, LIB_REGIME):
        assert libelle in page
    from db import revision_irl
    assert (revision_irl.LIBELLE_DERNIER_RENOUVELLEMENT, revision_irl.LIBELLE_EXPIRATION_BAIL,
            revision_irl.LIBELLE_DATE_REGIME, revision_irl.ECRAN_REFERENCES) == (LIB_RENOUV, LIB_EXPIR, LIB_REGIME, ECRAN)

def test_g1e_la_correction_dans_les_references_leve_le_refus_jusqu_a_l_application(contrat, app_test):
    """Documentation retirée de la version publique."""
    _g1(contrat, expiration='2025-03-01', renouvellement='2026-09-28', regime_contrat='2022-03-01')
    with pytest.raises(ValueError):
        calc(contrat)
    reponse = app_test.post('/revision/LA/references', data=_formulaire(
        premiere_echeance='2017-03-01', premiere_annee_indice='2016', trimestre='T1', date_contrat_regime='2022-03-01',
        date_dernier_renouvellement='2022-03-01', date_expiration_bail='2028-03-01'))
    assert reponse.status_code == 302
    p = calc(contrat)
    assert (p['ancien_loyer'], p['nouveau_loyer']) == (100000, 101401)
    appliquer = app_test.post('/revision/LA/appliquer', data={'irl_empreinte': p['empreinte']})
    assert appliquer.status_code == 302
    assert _sql(contrat, "SELECT loyer_hc_indexe FROM locataires WHERE id_locataire='LA'") == [(101401,)]

def test_g1_aucun_chemin_de_l_application_ne_laisse_un_refus_sans_issue(contrat, app_test):
    """Documentation retirée de la version publique."""
    _g1(contrat)
    app_test.post('/renouvellement/LA/appliquer')
    assert calc(contrat)['nouveau_loyer'] == 101401

    _sql(contrat, "UPDATE locataires SET date_dernier_renouvellement='2026-09-28' WHERE id_locataire='LA'")
    with pytest.raises(ValueError):
        calc(contrat)
    app_test.post('/revision/LA/references', data=_formulaire(
        premiere_echeance='2017-03-01', premiere_annee_indice='2016', trimestre='T1', date_contrat_regime='2022-03-01',
        date_dernier_renouvellement='2022-03-01', date_expiration_bail='2028-03-01'))
    assert calc(contrat)['nouveau_loyer'] == 101401

def test_la_forme_juridique_vient_de_la_societe_du_bien(contrat):
    """Documentation retirée de la version publique."""
    _g1(contrat, forme='SCI')
    _sql(contrat, "UPDATE societes SET forme_juridique='Nom propre' WHERE id_societe='B'")
    _sql(contrat, "UPDATE locataires SET date_entree_bail='2016-03-01', date_expiration_bail='2022-03-01' WHERE id_locataire='LB'")
    assert renouveler_bail_tacite('LA') == '2028-03-01'
    assert renouveler_bail_tacite('LB') == '2025-03-01'
