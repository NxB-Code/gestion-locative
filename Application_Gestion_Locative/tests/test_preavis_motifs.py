"""Documentation retirée de la version publique."""
import re

import pytest
from bs4 import BeautifulSoup

from db.fin_loyer import motif_a_ecrire
from db.operations import calculer_solde_tout_compte
from tests.test_chasse2_sortie import LOC, _envoi_du_10_mai, _executer, _lire, _locataire, _solde, _texte
from tests.test_preavis_sortie import DEPART, _bloc, _juin

TENDU = {'regime': 'Vide', 'type_lot': 'Appartement', 'zone_tendue': True, 'forme_juridique': ''}
LIBRE = dict(TENDU, zone_tendue=False)

def _motif_ecrit(db_test):
    fiche, = _lire(db_test, "SELECT statut_locataire, motif_fin_loyer, date_fin_loyer FROM locataires")
    return fiche['statut_locataire'], fiche['motif_fin_loyer'], fiche['date_fin_loyer']

def _envoi(**champs):
    base = dict(date_sortie=DEPART, date_proposee=DEPART, remise_cles=DEPART, dg_loyers='510.00', retenue_proposee='510.00',
                motif_fin='', date_fin='', motif_propose='', date_fin_proposee='')
    return _envoi_du_10_mai(**dict(base, **champs))

def test_l_ecran_de_sortie_liste_les_motifs_et_suit_le_choix(app_test, db_test):
    _juin(db_test)
    page = BeautifulSoup(app_test.get(f'/locataires/{LOC}/sortie?date_sortie={DEPART}').get_data(as_text=True), 'html.parser')
    assert [o['value'] for o in page.find(id='motif_fin').find_all('option')] == [
        '', 'un_mois', 'trois_mois', 'depart_accepte', 'reloue']
    assert page.find(id='bloc_date_fin').has_attr('hidden') and page.find(id='motif_refuse') is None
    assert page.find('label', attrs={'for': 'date_fin'}).get_text() == "Loyer dû jusqu'au (dernier jour compris)"
    choisi = BeautifulSoup(app_test.get(
        f'/locataires/{LOC}/sortie?date_sortie={DEPART}&motif_fin=depart_accepte&date_fin=2026-06-12').get_data(as_text=True),
        'html.parser')
    assert ' '.join(choisi.find(id='point_preavis').get_text().split()) == (
        "Loyer dû jusqu'au 12/06/2026 : départ accepté par le bailleur (loi du 6 juillet 1989, art. 15).")
    assert choisi.find(id='date_fin')['value'] == '2026-06-12' and not choisi.find(id='bloc_date_fin').has_attr('hidden')
    assert choisi.find(id='motif_refuse') is None
    assert _motif_ecrit(db_test) == ('Actif', '', '')

def test_sans_conge_du_locataire_aucune_liste(app_test, db_test):
    _locataire(db_test)
    assert _bloc(app_test, DEPART, 'motif_fin') is None

def test_le_motif_part_avec_la_sortie(app_test, db_test):
    _juin(db_test)
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi(
        motif_fin='depart_accepte', date_fin='2026-06-12', motif_propose='depart_accepte', date_fin_proposee='2026-06-12',
        dg_loyers='408.00', retenue_proposee='408.00'))
    assert _motif_ecrit(db_test) == ('Sorti', 'depart_accepte', '2026-06-12')
    assert _solde(DEPART)['date_due'] == '2026-06-12'

@pytest.mark.parametrize('saisie,raison', [
    ('', 'ce motif la demande'), ('2026-06-09', 'est avant le départ'), ('2026-06-16', 'dépasse la fin du préavis (15/06/2026)'),
], ids=['absente', 'avant_le_depart', 'apres_les_trois_mois'])
def test_date_refusee_avec_sa_raison_rien_d_ecrit(app_test, db_test, saisie, raison):
    _juin(db_test)
    reponse = app_test.post(f'/locataires/{LOC}/sortie', data=_envoi(motif_fin='depart_accepte', date_fin=saisie),
                            follow_redirects=True)
    assert raison in _texte(reponse)
    assert _motif_ecrit(db_test) == ('Actif', '', '') and _lire(db_test, "SELECT 1 FROM restitutions_dg") == []

def test_un_motif_inconnu_ne_s_enregistre_pas(app_test, db_test):
    _juin(db_test)
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi(motif_fin='autre', date_fin='2026-06-12'))
    assert _motif_ecrit(db_test) == ('Sorti', '', '')

def test_un_motif_change_sans_recalcul_ramene_l_ecran(app_test, db_test):
    _juin(db_test)
    reponse = app_test.post(f'/locataires/{LOC}/sortie', data=_envoi(motif_fin='un_mois'), follow_redirects=True)
    texte = _texte(reponse)
    assert 'Retenue sur loyers recalculée' in texte and '340,00' in texte
    assert _motif_ecrit(db_test) == ('Actif', '', '')

@pytest.mark.parametrize('reponse,attendu', [('oui', ('un_mois', '', False)), ('non', ('trois_mois', '', False)),
                                             ('nsp', ('', '', False)), (None, ('', '', True))])
def test_nouveau_conge_en_zone_tendue_chaque_reponse(reponse, attendu):
    envoi = {'date_conge_locataire': '2027-04-20', **({'question_motif': reponse} if reponse else {})}
    assert motif_a_ecrire(envoi, {}, TENDU) == attendu
    assert motif_a_ecrire(envoi, {'date_conge_locataire': '2027-04-01'}, TENDU) == attendu

def test_pas_de_question_sans_nouveau_conge_ni_hors_zone_tendue():
    envoi = {'date_conge_locataire': '2027-04-20', 'motif_fin_loyer': 'trois_mois'}
    assert motif_a_ecrire(envoi, {'date_conge_locataire': '2027-04-20'}, TENDU) == ('trois_mois', '', False)
    assert motif_a_ecrire(envoi, {}, LIBRE) == ('trois_mois', '', False)
    assert motif_a_ecrire({'date_conge_locataire': ''}, {'motif_fin_loyer': 'un_mois'}, TENDU) == ('', '', False)

def test_la_phrase_de_zone_tendue_a_l_ecran_de_sortie(app_test, db_test):
    _locataire(db_test, conge='2027-04-20', zone_tendue=1)
    assert _bloc(app_test, '2027-05-01', 'preavis_a_verifier') == (
        "Un mois seulement si la lettre demande ce préavis pour la zone tendue (l'adresse du logement suffit) ou justifie "
        "un autre motif de la loi ; sinon trois mois, jusqu'au 20/07/2027. Vérifiez la lettre.")

def _formulaire(app_test):
    """Documentation retirée de la version publique."""
    page = BeautifulSoup(app_test.get(f'/locataires/{LOC}/modifier').get_data(as_text=True), 'html.parser')
    form = page.find(id='date_conge_locataire').find_parent('form')
    champs = {}
    for champ in form.find_all(['input', 'select', 'textarea']):
        nom, genre = champ.get('name'), champ.get('type')
        if not nom or genre in ('file', 'submit', 'button') or (genre in ('checkbox', 'radio') and not champ.has_attr('checked')):
            continue
        if champ.name == 'select':
            choisie = champ.find('option', selected=True) or champ.find('option')
            champs[nom] = choisie.get('value', choisie.get_text()) if choisie else ''
        else:
            champs[nom] = champ.get_text() if champ.name == 'textarea' else champ.get('value', '')
    return champs

def test_fiche_sans_reponse_rien_n_est_enregistre_puis_non_vaut_trois_mois(app_test, db_test):
    _locataire(db_test, zone_tendue=1)
    champs = dict(_formulaire(app_test), date_conge_locataire='2027-04-20')
    reponse = app_test.post(f'/locataires/{LOC}/modifier', data=champs, follow_redirects=True)
    page = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')
    assert page.find(id='question_motif') and page.find(id='date_conge_locataire')['value'] == '2027-04-20'
    assert not page.find(id='question_motif').find('input', checked=True)
    assert _lire(db_test, "SELECT date_conge_locataire, motif_fin_loyer FROM locataires") == [
        {'date_conge_locataire': '', 'motif_fin_loyer': ''}]
    app_test.post(f'/locataires/{LOC}/modifier', data=dict(champs, question_motif='non'), follow_redirects=True)
    assert _lire(db_test, "SELECT date_conge_locataire, motif_fin_loyer FROM locataires") == [
        {'date_conge_locataire': '2027-04-20', 'motif_fin_loyer': 'trois_mois'}]

def _reenregistrer(app_test, db_test, champs):
    """Documentation retirée de la version publique."""
    app_test.post(f'/locataires/{LOC}/modifier', data=dict(champs, identite_complete='Fictif Martine'), follow_redirects=True)
    assert _lire(db_test, "SELECT identite_complete i FROM locataires") == [{'i': 'Fictif Martine'}]
    return _motif_ecrit(db_test)

@pytest.mark.parametrize('motif', ['un_mois', 'trois_mois'])
def test_un_motif_que_le_bail_ne_propose_plus_est_conserve(app_test, db_test, motif):
    """Documentation retirée de la version publique."""
    from db.fin_loyer import dernier_jour_du
    _locataire(db_test, conge='2027-04-20')
    _executer(db_test, "UPDATE locataires SET motif_fin_loyer = ?", (motif,))
    assert _formulaire(app_test)['motif_fin_loyer'] == motif
    _executer(db_test, "UPDATE biens SET regime_location = 'Meublé'")
    champs = _formulaire(app_test)
    assert 'motif_fin_loyer' not in champs
    assert _reenregistrer(app_test, db_test, champs) == ('Actif', motif, '')
    assert dernier_jour_du(LOC, '2027-04-25')['date'] == '2027-05-20'

@pytest.mark.parametrize('motif', ['depart_accepte', 'reloue'])
def test_un_motif_date_reste_affiche_et_garde_sa_date(app_test, db_test, motif):
    _locataire(db_test, conge='2027-04-20')
    _executer(db_test, "UPDATE locataires SET motif_fin_loyer = ?, date_fin_loyer = '2027-05-02'", (motif,))
    champs = _formulaire(app_test)
    assert champs['motif_fin_loyer'] == motif
    assert _reenregistrer(app_test, db_test, champs) == ('Actif', motif, '2027-05-02')

def _envoyer_sans_recharger(app_test, champs):
    """Documentation retirée de la version publique."""
    return app_test.post(f'/locataires/{LOC}/modifier', data=dict(champs, nav_formulaire='fiche'), headers={
        'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'r1', 'X-Nav-Formulaire': 'fiche'}).get_json()

def test_la_question_arrive_dans_la_fiche_sans_rechargement(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, zone_tendue=1)
    champs = dict(_formulaire(app_test), date_conge_locataire='2027-04-20')
    lu = _envoyer_sans_recharger(app_test, champs)
    assert lu['etat'] == 'confirmation' and any('Répondez à la question' in m for m in lu['messages'])
    bloc = BeautifulSoup(lu['formulaire_html'], 'html.parser').find(id='question_motif')
    assert bloc.has_attr('data-carte-confirmation') and bloc.find_parent('form').find(id='date_conge_locataire')
    assert [r['value'] for r in bloc.find_all('input', attrs={'name': 'question_motif'})] == ['oui', 'non', 'nsp']
    assert _lire(db_test, "SELECT date_conge_locataire FROM locataires") == [{'date_conge_locataire': ''}]
    assert _envoyer_sans_recharger(app_test, dict(champs, question_motif='oui'))['etat'] == 'succes'
    assert _lire(db_test, "SELECT date_conge_locataire, motif_fin_loyer FROM locataires") == [
        {'date_conge_locataire': '2027-04-20', 'motif_fin_loyer': 'un_mois'}]

@pytest.mark.parametrize('reponse, fin', [('oui', '20/05/2027'), ('non', '20/07/2027'), ('nsp', '20/05/2027')])
def test_le_message_donne_la_fin_du_preavis_de_la_reponse(app_test, db_test, reponse, fin):
    _locataire(db_test, zone_tendue=1, fin='2029-05-31')
    page = app_test.post(f'/locataires/{LOC}/modifier', follow_redirects=True, data=dict(
        _formulaire(app_test), date_conge_locataire='2027-04-20', question_motif=reponse))
    assert re.findall(r'fin de préavis le (\S+), soit', _texte(page)) == [fin]

POURQUOI = "Le locataire doit le loyer jusqu'au 15/06/2026 : juin 2026 n'est pas créé. Créez-le, ou écartez-le s'il n'est pas dû."

def _loyer_de_sortie(app_test, mois, choix='creer', **champs):
    return app_test.post(f'/flux/sortie/{LOC}/loyer', follow_redirects=True, data=dict(
        {'mois': mois, 'date_sortie': '2026-04-30', 'choix': choix, 'retour': 'sortie'}, **champs))

def _loyers_crees(db_test):
    return [(f['mois_facturation'], f['loyer_hc_appele'], f['charges_appelees']) for f in _lire(
        db_test, "SELECT mois_facturation, loyer_hc_appele, charges_appelees FROM flux_financiers ORDER BY mois_facturation")]

def test_le_mois_d_apres_le_depart_dit_pourquoi_et_offre_les_deux_gestes(app_test, db_test):
    _locataire(db_test, conge='2026-03-15')
    bloc = _bloc(app_test, '2026-04-30', 'mois_sans_loyer')
    assert POURQUOI in bloc and 'Créer ce loyer' in bloc and 'Aucun loyer dû' in bloc
    _loyer_de_sortie(app_test, '2026-06')
    _loyer_de_sortie(app_test, '2026-05', choix='aucun')
    assert _loyers_crees(db_test) == [('2026-05', 0, 0), ('2026-06', 45000, 6000)]

@pytest.mark.parametrize('statut', ['Actif', 'Sorti'])
@pytest.mark.parametrize('champs, attendu', [
    ({}, (45000, 6000)), ({'motif_fin': 'depart_accepte', 'date_fin': '2026-06-12'}, (36000, 4800)),
    ({'suivant': '2026-06-08'}, (21000, 2800)),
], ids=['preavis', 'depart_accepte', 'reloue'])
def test_le_montant_annonce_est_celui_qui_est_cree_et_compte(app_test, db_test, statut, champs, attendu):
    _locataire(db_test, conge='2026-03-15', statut=statut, fin='2032-12-31')
    if statut == 'Sorti':
        _executer(db_test, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin)"
                           " VALUES ('bien_s', ?, '2025-01-01', '2026-04-30')", (LOC,))
    if 'suivant' in champs:
        _executer(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, statut_locataire)"
                           " VALUES ('suivant', 'bien_s', 'Fictif Suivant', ?, ?)",
                  (champs['suivant'], 'Actif' if statut == 'Sorti' else 'Sorti'))
    motif = {cle: valeur for cle, valeur in champs.items() if cle != 'suivant'}
    stc = calculer_solde_tout_compte(LOC, '2026-04-30', motif=motif.get('motif_fin'), date_fin=motif.get('date_fin'))
    juin = next(m for m in stc['mois_manquants']['manquants'] if m['mois'] == '2026-06')
    assert (juin['loyer'], juin['charges']) == attendu
    _loyer_de_sortie(app_test, '2026-06', **motif)
    assert _loyers_crees(db_test) == [('2026-06', *attendu)]
    apres = calculer_solde_tout_compte(LOC, '2026-04-30', motif=motif.get('motif_fin'), date_fin=motif.get('date_fin'))
    assert next(m['appele'] for m in apres['bilan_flux']['detail_mois'] if m['mois'] == '2026-06') == sum(attendu)

def test_la_creation_suit_le_motif_tape_a_l_ecran(app_test, db_test):
    _locataire(db_test, conge='2026-03-15')
    assert "Ce loyer n'est pas à créer" in _texte(_loyer_de_sortie(app_test, '2026-06', motif_fin='un_mois', date_fin=''))
    assert _loyers_crees(db_test) == []

def test_le_pdf_attend_avec_la_meme_raison(app_test, db_test):
    _locataire(db_test, conge='2026-03-15')
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi(
        date_sortie='2026-04-30', date_proposee='2026-04-30', remise_cles='2026-04-30', dg_loyers='0', retenue_proposee='0'))
    texte = _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan/pdf', follow_redirects=True))
    assert 'PDF du solde refusé' in texte and POURQUOI in texte

@pytest.mark.parametrize('saisie, raison', [
    ('', "Indiquez la date jusqu'à laquelle le loyer est dû : ce motif la demande."),
    ('2026-06-09', 'La date du préavis (09/06/2026) est avant le départ : corrigez-la.')], ids=['absente', 'avant_le_depart'])
def test_calculer_a_cette_date_dit_pourquoi_la_date_ne_va_pas(app_test, db_test, saisie, raison):
    """Documentation retirée de la version publique."""
    _juin(db_test)
    page = BeautifulSoup(app_test.get(
        f'/locataires/{LOC}/sortie?date_sortie={DEPART}&motif_fin=reloue&date_fin={saisie}').get_data(as_text=True), 'html.parser')
    assert page.find(id='motif_refuse').get_text() == raison
    assert not page.find(id='bloc_date_fin').has_attr('hidden')
