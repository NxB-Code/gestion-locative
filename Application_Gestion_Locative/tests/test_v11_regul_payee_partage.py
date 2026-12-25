"""Documentation retirée de la version publique."""
import json
from html import unescape

import pytest

from db.core import get_db_context
from db.fiscal.encaissements import encaisse_societe
from db.loyers import generer_flux_mensuels
from helpers import montant_fr
from tests.test_chasse2_sortie import LOC, _executer, _lire, _locataire
from tests.test_v11_regul_payee import _lisse, _paiements, _texte
from tests.test_v11_regul_payee_banque import (
    LIBRE, REG, SOC, _bouton, _dossier, _envoyer, _etat, _formulaires, _ligne, _loyer, _notes, _reste, _soupe, _vu)

MAI, JUIN = '2026-05', '2026-06'
PARTAGE = _lisse(f'Loyer de mai 2026 : {montant_fr(73237)}, plus régularisation 2025 : {montant_fr(4800)}')
RETIREE_AUSSI = 'La régularisation notée par ce virement est retirée aussi.'
PAIE_AUSSI = ('Ce virement paie aussi le loyer de mai 2026 : annulez le rapprochement de ce loyer, les deux parts seront '
              'retirées.')

def _semer(db, ecart=4800, *, mois=(MAI,)):
    _locataire(db, entree='2025-01-01', loyer=63237, charges=10000, depot=65000)
    for m in mois:
        generer_flux_mensuels(m)
    _dossier(db, ecart)

def _credit(db, montant=78037, *, jour='2026-05-06', id_ligne='L1'):
    _ligne(db, montant, jour=jour, id_ligne=id_ligne)

def _flux(db, mois=MAI):
    (flux,) = _lire(db, 'SELECT * FROM flux_financiers WHERE mois_facturation = ?', (mois,))
    return flux

def _details(db, mois=MAI):
    return [(d['montant_paye'], d['date_paiement'][:10]) for d in
            _lire(db, 'SELECT * FROM flux_paiements_details WHERE id_transaction = ? ORDER BY id', (_flux(db, mois)['id_transaction'],))]

def _partages(client, id_ligne='L1'):
    return _formulaires(client, 'partager', id_ligne)

def _partager(client, id_ligne='L1'):
    (champs,) = _partages(client, id_ligne)
    return _envoyer(client, champs, id_ligne)

def _forge(db, *, mois=MAI, reste=4800, **plus):
    return dict({'id_reg': REG, 'reste_affiche': str(reste), 'partage': _flux(db, mois)['id_transaction']}, **plus)

def _rien(db, etat=LIBRE, encaisse=0, id_ligne='L1'):
    assert _paiements(db) == []
    assert _etat(db, id_ligne) == etat
    assert (_flux(db)['total_encaisse_reel'] or 0) == encaisse

def _annuler_le_loyer(client, db, mois=MAI):
    return _texte(client.post(f"/flux/{_flux(db, mois)['id_transaction']}/derapprocher", follow_redirects=True))

def _retirer(client, db):
    (paiement,) = [p for p in _paiements(db) if not p['date_annulation']]
    return client.post(f"/regularisation/{REG}/paiement/{paiement['id']}/annuler", follow_redirects=True)

def _quittance(client, db, mois=MAI):
    return _vu(client, f"/quittances/{_flux(db, mois)['id_transaction']}")

def test_p1_le_partage(app_test, db_test):
    _semer(db_test)
    _credit(db_test)
    assert _bouton(app_test)
    assert PARTAGE in _vu(app_test, '/rapprochement/L1/regularisation')

    _partager(app_test)

    loyer = _flux(db_test)
    assert (loyer['total_encaisse_reel'], loyer['statut_paiement'], loyer['rapproche']) == (73237, 'Soldé', 1)
    assert _details(db_test) == [(73237, '2026-05-06')]
    assert _notes(db_test) == [(REG, '2026-05-06', 'recu', 4800, 'Virement', 'L1')]
    assert _reste() == 0
    assert _etat(db_test) == ('Rapproché', None, loyer['id_transaction'], loyer['id_transaction'])
    page = _quittance(app_test, db_test)
    assert _lisse(montant_fr(73237)) in page and _lisse(montant_fr(78037)) not in page
    declare = encaisse_societe(SOC, 2026)
    assert (declare['loyer'], declare['provisions'], declare['ttc']) == (63237, 10000, 73237)
    ligne = _soupe(app_test, f'/rapprochement?id_societe={SOC}')
    assert ligne.find(attrs={'data-testid': 'ligne-regul'}) is not None

    generer_flux_mensuels(JUIN)
    juin = _flux(db_test, JUIN)
    assert (juin['total_appele'], juin['report_mois_precedent'] or 0) == (73237, 0)

@pytest.mark.parametrize('montant', [78036, 78038])
def test_p2_un_centime_d_ecart_rien_n_est_propose(app_test, db_test, montant):
    _semer(db_test)
    _credit(db_test, montant)

    assert not _bouton(app_test)
    _envoyer(app_test, _forge(db_test))

    _rien(db_test)

@pytest.mark.parametrize('par_marquer_paye', [False, True], ids=['a_la_main', 'marquer_paye'])
def test_p3_le_loyer_deja_note_n_est_compte_qu_une_fois(app_test, db_test, par_marquer_paye):
    _semer(db_test)
    idt = _flux(db_test)['id_transaction']
    if par_marquer_paye:
        app_test.post(f'/flux/{idt}/marquer_paye', data={'date_encaissement': '2026-05-05'})
    else:
        from db.loyers import ajouter_paiement_detail
        ajouter_paiement_detail(idt, '2026-05-05', 73237, mode='Virement bancaire')
    assert _details(db_test) == [(73237, '2026-05-05')]
    _credit(db_test)
    assert 'loyer déjà noté le 05/05/2026' in _vu(app_test, '/rapprochement/L1/regularisation')

    _partager(app_test)

    assert _flux(db_test)['total_encaisse_reel'] == 73237
    assert _details(db_test) == [(73237, '2026-05-06' if par_marquer_paye else '2026-05-05')]
    assert _notes(db_test) == [(REG, '2026-05-06', 'recu', 4800, 'Virement', 'L1')]
    assert encaisse_societe(SOC, '2026-05-06', '2026-05-06')['ttc'] == 73237

def test_p3_sans_journal_la_ligne_ne_prend_que_le_paiement_de_sa_part(app_test, db_test):
    _semer(db_test)
    from db.loyers import ajouter_paiement_detail
    ajouter_paiement_detail(_flux(db_test)['id_transaction'], '2026-05-05', 73237, mode='Virement bancaire')
    _credit(db_test)
    _partager(app_test)
    generer_flux_mensuels(JUIN)
    juin = _flux(db_test, JUIN)['id_transaction']
    ajouter_paiement_detail(juin, '2026-06-01', 73237, mode='Virement bancaire')
    _executer(db_test, "DELETE FROM journal_audit WHERE type_action = 'ligne_rattachee'")

    from db.rapprochement_loyers import comptes_des_paiements
    with get_db_context() as conn:
        libres = comptes_des_paiements(conn, LOC)[0]

    assert list(libres) == [juin]

def test_p4_annuler_le_loyer_retire_les_deux_parts(app_test, db_test):
    _semer(db_test)
    _credit(db_test)
    _partager(app_test)

    texte = _annuler_le_loyer(app_test, db_test)

    assert RETIREE_AUSSI in texte
    loyer = _flux(db_test)
    assert (loyer['total_encaisse_reel'] or 0, loyer['rapproche']) == (0, 0)
    assert _details(db_test) == []
    assert _reste() == 4800
    assert [bool(p['date_annulation']) for p in _paiements(db_test)] == [True]
    assert _etat(db_test) == ('Non rapproché', 0, '', '')
    assert _lire(db_test, "SELECT 1 FROM journal_audit WHERE type_action = 'ANNULER_PAIEMENT'")
    assert len(_partages(app_test)) == 1

def test_p4_une_part_retiree_ne_compte_plus(app_test, db_test):
    _semer(db_test)
    _credit(db_test)
    _partager(app_test)
    _annuler_le_loyer(app_test, db_test)
    generer_flux_mensuels(JUIN)
    app_test.post('/rapprochement/L1/matcher', data={'id_transaction': _flux(db_test)['id_transaction'], 'choix': 'autre'})
    assert _details(db_test) == [(78037, '2026-05-06')]

    _annuler_le_loyer(app_test, db_test)

    assert _details(db_test) == []
    assert (_flux(db_test)['total_encaisse_reel'] or 0) == 0
    assert _reste() == 4800

def test_p5_retirer_la_seule_regularisation_est_refuse(app_test, db_test):
    _semer(db_test)
    _credit(db_test)
    _partager(app_test)
    etat = _etat(db_test)

    reponse = _retirer(app_test, db_test)

    assert PAIE_AUSSI in _texte(reponse)
    assert f"/flux/{_flux(db_test)['id_transaction']}/" in reponse.get_data(as_text=True)
    assert _reste() == 0 and _etat(db_test) == etat
    assert _flux(db_test)['total_encaisse_reel'] == 73237

    autre = _texte(app_test.post('/rapprochement/L1/matcher',
                                 data={'id_transaction': _flux(db_test)['id_transaction']}, follow_redirects=True))
    assert 'Retirer ce paiement' not in autre

def test_p6_le_meme_envoi_deux_fois_n_ecrit_qu_une_fois(app_test, db_test):
    _semer(db_test)
    _credit(db_test)
    (champs,) = _partages(app_test)

    _envoyer(app_test, champs)
    _envoyer(app_test, champs)

    assert len(_paiements(db_test)) == 1
    assert _details(db_test) == [(73237, '2026-05-06')]

@pytest.mark.parametrize('change', ['reste', 'reprise', 'dossier'])
def test_p6_ce_qui_a_change_depuis_l_affichage_n_ecrit_rien_des_deux_cotes(app_test, db_test, change):
    _semer(db_test)
    _credit(db_test)
    (champs,) = _partages(app_test)
    if change == 'reste':
        _executer(db_test, "INSERT INTO regularisation_paiements (id_reg, date_paiement, sens, montant, date_annulation) "
                           "VALUES (?, '2026-05-02', 'recu', 1000, '')", (REG,))
    elif change == 'reprise':
        _executer(db_test, "UPDATE locataires SET mois_reprise = '2026-06'")
    else:
        _executer(db_test, "UPDATE regularisations_charges SET statut = 'A régulariser'")
    avant = len(_paiements(db_test))

    _envoyer(app_test, champs)

    assert len(_paiements(db_test)) == avant
    assert _etat(db_test) == LIBRE
    assert (_flux(db_test)['total_encaisse_reel'] or 0) == 0 and _details(db_test) == []

def test_p7_le_loyer_d_un_autre_locataire_ne_se_partage_pas(app_test, db_test):
    _locataire(db_test, entree='2025-01-01', loyer=10000, charges=1000)
    _executer(db_test, "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, statut_bien, "
                       "surface_m2, archive) VALUES ('bien_2', ?, '2 rue du Test', 'Appartement', 'Vide', 'Occupe', 40, 0)", (SOC,))
    _executer(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, "
                       "date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, archive) VALUES ('loc_2', "
                       "'bien_2', 'Fictif Durand', '2025-01-01', '2032-12-31', 'Actif', 63237, 10000, 0)")
    generer_flux_mensuels(MAI)
    _dossier(db_test, 4800)
    _dossier(db_test, 5000, loc='loc_2')
    (autre,) = _lire(db_test, "SELECT id_transaction FROM flux_financiers WHERE id_locataire = 'loc_2'")
    _credit(db_test)

    assert not _bouton(app_test)
    _envoyer(app_test, {'id_reg': REG, 'reste_affiche': '4800', 'partage': autre['id_transaction']})

    assert _paiements(db_test) == [] and _etat(db_test) == LIBRE
    assert _lire(db_test, 'SELECT 1 FROM flux_paiements_details') == []

def test_p7_un_loyer_deja_rapproche_ou_loin_du_mois_de_la_banque_ne_se_partage_pas(app_test, db_test):
    _semer(db_test)
    _executer(db_test, 'UPDATE flux_financiers SET rapproche = 1')
    _credit(db_test)
    assert not _bouton(app_test)

    _executer(db_test, 'UPDATE flux_financiers SET rapproche = 0')
    _executer(db_test, "UPDATE releve_bancaire SET date_operation = '2026-08-06'")
    assert not _bouton(app_test)

def test_p7_deux_mois_au_meme_montant_un_seul_bouton_sur_le_plus_ancien(app_test, db_test):
    _semer(db_test, mois=())
    _loyer(db_test, '2026-04', paye=False)
    generer_flux_mensuels(MAI)
    _credit(db_test)

    assert [f['partage'] for f in _partages(app_test)] == [_flux(db_test, '2026-04')['id_transaction']]

@pytest.mark.parametrize('notes, offerts', [
    ([('2026-04-05', 73237)], [(MAI, 'autre'), ('2026-04', 'deja_saisi')]),
    ([('2026-04-03', 30000), ('2026-04-05', 43237)], None),
    ([('2026-05-04', 73237)], [('2026-04', 'deja_saisi'), (MAI, 'autre')]),
], ids=['en_une_fois', 'en_deux_fois', 'paye_en_retard'])
def test_p7_un_mois_deja_paye_ne_recoit_pas_le_loyer_du_mois_suivant(app_test, db_test, notes, offerts):
    """Documentation retirée de la version publique."""
    from db.loyers import ajouter_paiement_detail
    _semer(db_test, mois=())
    _loyer(db_test, '2026-04', paye=False)
    avril = _flux(db_test, '2026-04')['id_transaction']
    for jour, centimes in notes:
        ajouter_paiement_detail(avril, jour, centimes, mode='Virement bancaire')
    generer_flux_mensuels(MAI)
    _credit(db_test)
    mois = {avril: '2026-04', _flux(db_test)['id_transaction']: MAI}

    vus = [(mois[f['partage']], f['choix']) for f in _partages(app_test)]
    assert (MAI, 'autre') in vus and ('2026-04', 'autre') not in vus
    assert offerts is None or vus == offerts
    if offerts is None:
        assert vus[0] == (MAI, 'autre')
    (champs,) = [f for f in _partages(app_test) if (mois[f['partage']], f['choix']) == (MAI, 'autre')]
    _envoyer(app_test, champs)

    assert _details(db_test) == [(73237, '2026-05-06')]
    assert _details(db_test, '2026-04') == [(centimes, jour) for jour, centimes in notes]
    assert [_flux(db_test, m)['total_encaisse_reel'] for m in ('2026-04', MAI)] == [73237, 73237]
    assert _notes(db_test) == [(REG, '2026-05-06', 'recu', 4800, 'Virement', 'L1')]

def test_p7_un_mois_d_avant_relie_a_la_banque_ne_recoit_pas_le_loyer_du_mois_suivant(app_test, db_test):
    _semer(db_test, mois=())
    _loyer(db_test, '2026-04', paye=False)
    avril = _flux(db_test, '2026-04')['id_transaction']
    _credit(db_test, 73237, jour='2026-04-05', id_ligne='L0')
    app_test.post('/rapprochement/L0/matcher', data={'id_transaction': avril, 'choix': 'autre'})
    assert (_flux(db_test, '2026-04')['rapproche'], _details(db_test, '2026-04')) == (1, [(73237, '2026-04-05')])
    generer_flux_mensuels(MAI)
    _credit(db_test)

    assert [(f['partage'], f['choix']) for f in _partages(app_test)] == [(_flux(db_test)['id_transaction'], 'autre')]
    _partager(app_test)

    assert _details(db_test) == [(73237, '2026-05-06')]
    assert _details(db_test, '2026-04') == [(73237, '2026-04-05')]
    assert _notes(db_test) == [(REG, '2026-05-06', 'recu', 4800, 'Virement', 'L1')]

def _parti(db, *, statut='Restitué', rendu=65000, jour='2026-04-20'):
    _locataire(db, entree='2025-01-01', fin='2026-03-31', loyer=63237, charges=10000, depot=65000, statut='Sorti')
    _dossier(db, -3500)
    _executer(db, "INSERT INTO restitutions_dg (id_restitution, id_locataire, date_restitution, depot_initial, "
                  "montant_restitue, statut) VALUES ('R1', ?, ?, 65000, ?, ?)", (LOC, jour, rendu, statut))
    _executer(db, "UPDATE restitutions_dg SET montant_dg = 65000, date_remise_cles = '2026-03-31'")

def test_p8_le_depot_et_le_trop_percu_en_un_seul_debit(app_test, db_test):
    _parti(db_test)
    _ligne(db_test, -68500, jour='2026-04-22')
    restitution = _lire(db_test, 'SELECT * FROM restitutions_dg')
    page = _vu(app_test, '/rapprochement/L1/regularisation')
    assert _lisse(f'Dépôt de garantie rendu : {montant_fr(65000)}, plus trop-perçu 2025 : {montant_fr(3500)}') in page
    assert 'Noter ce remboursement' in page

    _partager(app_test)

    assert _notes(db_test) == [(REG, '2026-04-22', 'rendu', 3500, 'Virement', 'L1')]
    assert _reste() == 0
    assert _etat(db_test) == ('Rapproché', None, '', '')
    assert _lire(db_test, 'SELECT * FROM restitutions_dg') == restitution
    assert _lire(db_test, 'SELECT 1 FROM depenses') == []

    _retirer(app_test, db_test)

    assert _reste() == -3500 and _etat(db_test) == ('Non rapproché', 0, '', '')

@pytest.mark.parametrize('cas', [{'montant': -68499}, {'statut': 'En cours'}, {'jour': '2026-03-01'}],
                         ids=['un_centime', 'en_cours', 'trop_loin'])
def test_p8_sinon_rien(app_test, db_test, cas):
    montant = cas.pop('montant', -68500)
    _parti(db_test, **cas)
    _ligne(db_test, montant, jour='2026-04-22')

    assert not _bouton(app_test)
    _envoyer(app_test, {'id_reg': REG, 'reste_affiche': '-3500', 'partage': 'depot'})

    assert _paiements(db_test) == [] and _etat(db_test) == LIBRE

def test_p9_le_loyer_suivant_se_rapproche_sans_parler_de_mai(app_test, db_test):
    _semer(db_test)
    _credit(db_test)
    _partager(app_test)
    generer_flux_mensuels(JUIN)
    _credit(db_test, 73237, jour='2026-06-05', id_ligne='L2')
    juin = _flux(db_test, JUIN)['id_transaction']

    from db.rapprochement_loyers import propositions_du_loyer
    with get_db_context() as conn:
        (proposition,) = propositions_du_loyer(conn, 'L2', juin)['propositions']
    assert (proposition['choix'], proposition['alerte']) == ('autre', None)

    app_test.post('/rapprochement/L2/matcher', data={'id_transaction': juin})

    assert _flux(db_test, JUIN)['total_encaisse_reel'] == 73237
    from db.ventilation_loyers import sommes_dues_locataire
    sommes = sommes_dues_locataire(LOC)
    assert sommes['credit'] == 0
    assert _flux(db_test)['total_encaisse_reel'] == 73237

def test_p10_une_requete_de_plus_pour_toute_la_page(app_test, db_test):
    _semer(db_test)
    from db.pieces_operations import liens_ligne_releve
    from db.regularisation_banque import propositions_de_regularisation

    def requetes():
        with get_db_context() as conn:
            lignes = [dict(r) for r in conn.execute('SELECT * FROM releve_bancaire ORDER BY id_ligne').fetchall()]
            liens = {l['id_ligne']: liens_ligne_releve(l['id_ligne'], conn) for l in lignes}
            vues = []
            conn.set_trace_callback(vues.append)
            trouves = propositions_de_regularisation(conn, lignes, liens)
        return len(vues), len(trouves)

    for i in range(5):
        _credit(db_test, id_ligne=f'L{i:03d}')
    cinq = requetes()
    for i in range(5, 200):
        _credit(db_test, id_ligne=f'L{i:03d}')
    deux_cents = requetes()
    assert (cinq[1], deux_cents[1]) == (5, 200)
    assert cinq[0] == deux_cents[0]

    _executer(db_test, "UPDATE regularisations_charges SET ecart = 0")
    assert requetes() == (2, 0)

def test_p11_la_page_depense_envoyee_apres_le_paiement_ne_cree_rien(app_test, db_test):
    _semer(db_test, -3500)
    _ligne(db_test, -3500, jour='2026-05-06')
    assert app_test.get('/rapprochement/L1/depense', follow_redirects=True).status_code == 200
    (champs,) = _formulaires(app_test, 'noter')
    _envoyer(app_test, champs)

    reponse = app_test.post('/depenses/ajouter', data={
        'id_societe': SOC, 'id_bien': 'bien_s', 'date_depense': '2026-05-06', 'montant': '35.00',
        'categorie': 'Travaux / Entretien', 'libelle': 'Fictif', 'sans_numero': '1', 'id_ligne_bancaire': 'L1'},
        follow_redirects=True)

    assert 'Ligne bancaire indisponible' in _texte(reponse)
    assert _lire(db_test, 'SELECT 1 FROM depenses') == []
    assert _notes(db_test) == [(REG, '2026-05-06', 'rendu', 3500, 'Virement', 'L1')]

GESTE_REGUL = 'ouvrez la page du paiement et cliquez sur « Retirer ce paiement »'
NAVIGATION = {'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'partage'}

def _refus_de_ligne(client, geste, mode, id_ligne='L1'):
    """Documentation retirée de la version publique."""
    url = f'/rapprochement/{id_ligne}/{geste}'
    if mode == 'navigation':
        reponse = client.post(url, data={}, headers=NAVIGATION)
        return unescape(json.dumps(reponse.get_json(), ensure_ascii=False)), reponse
    if mode == 'carte':
        reponse = client.post(url, data={'carte_interne': '1'})
        return unescape(reponse.get_data(as_text=True)), reponse
    reponse = client.post(url, data={})
    with client.session_transaction() as session:
        return unescape(' '.join(str(m) for _, m in session.pop('_flashes', []))), reponse

@pytest.mark.parametrize('mode', ['classique', 'navigation', 'carte'])
@pytest.mark.parametrize('geste', ['supprimer', 'liberer'])
def test_c1_la_ligne_d_un_virement_partage_ne_conseille_que_le_geste_du_loyer(app_test, db_test, geste, mode):
    _semer(db_test)
    _credit(db_test)
    _partager(app_test)
    with app_test.session_transaction() as session:
        session.pop('_flashes', None)
    etat = _etat(db_test)

    dit, _ = _refus_de_ligne(app_test, geste, mode)

    assert 'loyer' in dit and 'régularisation' in dit
    assert 'Annuler le rapprochement' in dit
    assert f"/flux/{_flux(db_test)['id_transaction']}/modifier" in dit
    assert 'Retirer ce paiement' not in dit and 'page du paiement' not in dit.lower()
    assert f'/regularisation/{REG}/paiement' not in dit
    assert _etat(db_test) == etat and _reste() == 0

def test_c1_la_regularisation_seule_garde_sa_phrase(app_test, db_test):
    _semer(db_test)
    _credit(db_test, 4800)
    (champs,) = _formulaires(app_test, 'noter')
    _envoyer(app_test, champs)
    with app_test.session_transaction() as session:
        session.pop('_flashes', None)

    dit, _ = _refus_de_ligne(app_test, 'supprimer', 'classique')

    assert 'ouvrez la page du paiement' in dit and 'Retirer ce paiement' in dit
    assert f'/regularisation/{REG}/paiement' in dit
    texte, _ = _refus_de_ligne(app_test, 'supprimer', 'navigation')
    assert GESTE_REGUL in texte

def _lien_de_liste(client):
    (lien,) = _soupe(client, f'/rapprochement?id_societe={SOC}').find_all(attrs={'data-testid': 'ligne-regul'})
    return _lisse(lien.get_text(' '))

def test_c2_le_debit_du_depot_dit_le_trop_percu(app_test, db_test):
    _parti(db_test)
    _ligne(db_test, -68500, jour='2026-04-22')
    _partager(app_test)

    assert _lien_de_liste(app_test) == _lisse(
        f'Régularisation 2025 de Fictif Martin : {montant_fr(3500)}, avec le dépôt de garantie rendu')

def test_c2_un_debit_du_seul_trop_percu_garde_le_texte(app_test, db_test):
    _semer(db_test, -3500)
    _ligne(db_test, -3500, jour='2026-05-06')
    (champs,) = _formulaires(app_test, 'noter')
    _envoyer(app_test, champs)

    assert _lien_de_liste(app_test) == 'Régularisation 2025 de Fictif Martin'
