"""Documentation retirée de la version publique."""
from html import unescape

import pytest
from bs4 import BeautifulSoup

from db.loyers import generer_flux_mensuels
from helpers import montant_fr
from tests.test_chasse2_sortie import LOC, _executer, _lire, _locataire
from tests.test_v11_regul_payee import (
    CONTIENT_DEJA, _lisse, _loyers_et_depenses, _paiements, _partir_c2, _texte)

SOC = 'soc_s'
REG = f'REG-2025-{LOC}'
BANQUE = f'/rapprochement?id_societe={SOC}'
ANNULE = 'Lien annulé par vous'

def _adresse(id_ligne='L1'):
    return f'/rapprochement/{id_ligne}/regularisation'

def _dossier(db, ecart=15000, *, annee=2025, loc=LOC, statut='Régularisé', archive=0):
    _executer(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
                  "statut, date_reg, statut_rapprochement, archive) VALUES (?, ?, ?, 240000, ?, ?, ?, '2026-03-01', "
                  "'non_rapproche', ?)",
              (f'REG-{annee}-{loc}', annee, loc, 240000 + ecart, ecart, statut, archive))

def _loyer(db, mois, paye=True):
    """Documentation retirée de la version publique."""
    generer_flux_mensuels(mois)
    if paye:
        _executer(db, "UPDATE flux_financiers SET total_encaisse_reel = total_appele, statut_paiement = 'Soldé', "
                      "date_encaissement = mois_facturation || '-05' WHERE mois_facturation = ?", (mois,))

def _semer(db, ecart=15000, **dossier):
    _locataire(db, entree='2026-10-01', loyer=130000, charges=20000)
    _loyer(db, '2026-10')
    _loyer(db, '2026-11')
    if ecart is not None:
        _dossier(db, ecart, **dossier)

def _ligne(db, montant=15000, *, jour='2026-10-12', libelle='VIR RECU', id_ligne='L1', societe=SOC):
    _executer(db, "INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant, sens, id_societe, statut, "
                  "id_transaction, id_transaction_matched) VALUES (?, ?, ?, ?, ?, ?, 'Non rapproché', '', '')",
              (id_ligne, jour, libelle, montant, 'credit' if montant > 0 else 'debit', societe))

def _note_a_la_main(db, centimes=15000, jour='2026-10-10', sens='recu'):
    _executer(db, "INSERT INTO regularisation_paiements (id_reg, date_paiement, sens, montant, moyen, date_annulation) "
                  "VALUES (?, ?, ?, ?, 'Chèque', '')", (REG, jour, sens, centimes))

def _soupe(client, url):
    reponse = client.get(url, follow_redirects=True)
    assert reponse.status_code == 200
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')

def _vu(client, url):
    return ' '.join(_soupe(client, url).get_text(' ').split())

def _bouton(client, id_ligne='L1'):
    """Documentation retirée de la version publique."""
    return any(a.get('href', '').startswith(_adresse(id_ligne))
               for a in _soupe(client, BANQUE).find_all(attrs={'data-testid': 'bouton-regul-banque'}))

def _formulaires(client, genre, id_ligne='L1'):
    """Documentation retirée de la version publique."""
    return [{c['name']: c.get('value', '') for c in f.find_all('input') if c.get('name')}
            for f in _soupe(client, _adresse(id_ligne)).find_all('form', attrs={'data-testid': f'{genre}-regul'})]

def _envoyer(client, champs, id_ligne='L1'):
    return client.post(_adresse(id_ligne), data=champs, follow_redirects=True)

def _cliquer(client, genre='noter', id_ligne='L1'):
    (champs,) = _formulaires(client, genre, id_ligne)
    return _envoyer(client, champs, id_ligne)

def _forge(reg=REG, reste=15000):
    return {'id_reg': reg, 'reste_affiche': str(reste)}

def _etat(db, id_ligne='L1'):
    (ligne,) = _lire(db, "SELECT statut, score_confiance, id_transaction, id_transaction_matched FROM releve_bancaire "
                         "WHERE id_ligne = ?", (id_ligne,))
    return (ligne['statut'], ligne['score_confiance'], ligne['id_transaction'] or '', ligne['id_transaction_matched'] or '')

def _notes(db):
    return [(p['id_reg'], p['date_paiement'], p['sens'], p['montant'], p['moyen'], p['id_ligne_bancaire'])
            for p in _paiements(db) if not p['date_annulation']]

def _reste(id_reg=REG):
    from db.regularisation_paiements import reste_a_payer
    return reste_a_payer(id_reg)['reste']

def _rien_n_est_ecrit(db, avant, id_ligne='L1'):
    assert _paiements(db) == [] and _etat(db, id_ligne) == avant

LIBRE = ('Non rapproché', None, '', '')

def _quittances(client, db):
    ids = [f['id_transaction'] for f in _lire(db, 'SELECT id_transaction FROM flux_financiers ORDER BY mois_facturation')]
    return [_vu(client, f'/quittances/{i}') for i in ids]

def test_b1_un_credit_paie_la_regularisation_sans_toucher_aux_loyers(app_test, db_test):
    _semer(db_test)
    _ligne(db_test)
    avant, quittances = _loyers_et_depenses(db_test), _quittances(app_test, db_test)
    assert _bouton(app_test)

    _cliquer(app_test)

    assert _notes(db_test) == [(REG, '2026-10-12', 'recu', 15000, 'Virement', 'L1')]
    assert _reste() == 0
    assert _etat(db_test) == ('Rapproché', None, '', '')
    assert _loyers_et_depenses(db_test) == avant
    assert _quittances(app_test, db_test) == quittances
    assert not _bouton(app_test)
    (lien,) = _soupe(app_test, BANQUE).find_all(attrs={'data-testid': 'ligne-regul'})
    assert 'Régularisation 2025 de Fictif Martin' in ' '.join(lien.get_text(' ').split())
    assert lien['href'].startswith(f'/regularisation/{REG}/paiement')
    assert _lire(db_test, "SELECT 1 FROM journal_audit WHERE type_action = 'NOTER_PAIEMENT'")

@pytest.mark.parametrize('libelle, propose', [('VIR FICTIF MARTIN REGULARISATION CHARGES', True), ('VIR DIVERS', False),
                                              ('VIR FICTIF MARTIN', False), ('VIR REGULARISATION', False)])
def test_b2_une_partie_du_reste_seulement_si_le_libelle_le_dit(app_test, db_test, libelle, propose):
    _semer(db_test)
    _ligne(db_test, 10000, libelle=libelle)

    assert _bouton(app_test) == propose
    if propose:
        _cliquer(app_test)
        assert _reste() == 5000

def test_b3_un_debit_rembourse_un_trop_percu(app_test, db_test):
    _semer(db_test, -3500)
    _ligne(db_test, -3500)
    assert any('Dépense' in a.get_text() for a in _soupe(app_test, BANQUE).find_all('a'))
    assert 'Noter ce remboursement' in _vu(app_test, _adresse())

    _cliquer(app_test)

    assert _notes(db_test) == [(REG, '2026-10-12', 'rendu', 3500, 'Virement', 'L1')]
    assert _reste() == 0
    assert _lire(db_test, 'SELECT 1 FROM depenses') == []

@pytest.mark.parametrize('ecart, montant', [(15000, -15000), (-3500, 3500), (15000, 15001)],
                         ids=['debit_pour_un_complement', 'credit_pour_un_trop_percu', 'plus_que_le_reste'])
def test_b4_le_mauvais_sens_ou_trop_ne_se_propose_pas(app_test, db_test, ecart, montant):
    _semer(db_test, ecart)
    _ligne(db_test, montant, libelle='VIR FICTIF MARTIN REGULARISATION')
    assert not _bouton(app_test)

    _envoyer(app_test, _forge(reste=ecart))

    _rien_n_est_ecrit(db_test, LIBRE)

def test_b5_deux_locataires_de_la_societe_jamais_celui_d_une_autre(app_test, db_test):
    _semer(db_test)
    _executer(db_test, "INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_x', 'SCI Autre', 0)")
    _executer(db_test, "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, statut_bien, "
                       "surface_m2, archive) VALUES ('bien_x', 'soc_x', '2 rue du Test', 'Appartement', 'Vide', 'Occupe', 40, 0)")
    for loc, nom, bien in (('loc_2', 'Fictif Durand', 'bien_s'), ('loc_x', 'Fictif Ailleurs', 'bien_x')):
        _executer(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, "
                           "statut_locataire, archive) VALUES (?, ?, ?, '2026-10-01', 'Actif', 0)", (loc, bien, nom))
        _dossier(db_test, loc=loc)
    _ligne(db_test)

    page = _soupe(app_test, _adresse())

    formulaires = _formulaires(app_test, 'noter')
    assert sorted(f['id_reg'] for f in formulaires) == sorted([REG, 'REG-2025-loc_2'])
    assert page.find('input', checked=True) is None
    _envoyer(app_test, _forge('REG-2025-loc_x'))
    _rien_n_est_ecrit(db_test, LIBRE)

def test_b6_le_paiement_deja_note_se_relie(app_test, db_test):
    _semer(db_test)
    _note_a_la_main(db_test)
    _ligne(db_test)
    assert _bouton(app_test)
    assert "C'est le paiement déjà noté le 10/10/2026" in _vu(app_test, _adresse())
    assert _formulaires(app_test, 'noter') == []

    _cliquer(app_test, 'relier')

    assert _notes(db_test) == [(REG, '2026-10-10', 'recu', 15000, 'Chèque', 'L1')]
    assert _etat(db_test) == ('Rapproché', None, '', '')

def test_b6_un_paiement_note_plus_de_dix_jours_avant_est_un_autre(app_test, db_test):
    _semer(db_test, 30000)
    _note_a_la_main(db_test, 15000, '2026-10-01')
    _ligne(db_test)

    assert _formulaires(app_test, 'relier') == []
    assert len(_formulaires(app_test, 'noter')) == 1

@pytest.mark.parametrize('genre, reste, notes', [('relier', 10000, 1), ('noter', 0, 2)])
def test_b7_relier_ou_noter_les_deux_choix(app_test, db_test, genre, reste, notes):
    _semer(db_test, 20000)
    _note_a_la_main(db_test, 10000)
    _ligne(db_test, 10000, libelle='VIR FICTIF MARTIN REGULARISATION')
    assert len(_formulaires(app_test, 'relier')) == len(_formulaires(app_test, 'noter')) == 1

    _cliquer(app_test, genre)

    assert (_reste(), len(_notes(db_test))) == (reste, notes)

def _payer_depuis_la_banque(client, db):
    _semer(db)
    _ligne(db)
    _cliquer(client)
    (paiement,) = _paiements(db)
    return paiement

def test_b8_retirer_rend_la_ligne_et_l_import_ne_la_relie_plus(app_test, db_test):
    from db.core import get_db_context
    from routes.rapprochement import tenter_rapprochement_auto
    paiement = _payer_depuis_la_banque(app_test, db_test)

    app_test.post(f'/regularisation/{REG}/paiement/{paiement["id"]}/annuler')

    assert _reste() == 15000
    assert _etat(db_test) == ('Non rapproché', 0, '', '')
    assert _bouton(app_test)
    _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                       "charges_appelees, total_appele, total_encaisse_reel, statut_paiement) "
                       "VALUES ('FLX-150', '2026-09', ?, 15000, 0, 15000, 0, 'En attente')", (LOC,))
    with get_db_context(commit=True) as conn:
        tenter_rapprochement_auto(conn, id_societe=SOC)
    assert _etat(db_test) == ('Non rapproché', 0, '', '')
    assert _lire(db_test, "SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction = 'FLX-150'")[0][
        'total_encaisse_reel'] == 0
    assert ANNULE in _vu(app_test, BANQUE)

    _cliquer(app_test)

    assert _etat(db_test) == ('Rapproché', None, '', '')
    assert ANNULE not in _vu(app_test, BANQUE)

def test_b8_relier_apres_un_retrait_efface_la_marque(app_test, db_test):
    paiement = _payer_depuis_la_banque(app_test, db_test)
    app_test.post(f'/regularisation/{REG}/paiement/{paiement["id"]}/annuler')
    _note_a_la_main(db_test)
    assert _etat(db_test) == ('Non rapproché', 0, '', '') and ANNULE in _vu(app_test, BANQUE)

    _cliquer(app_test, 'relier')

    assert _etat(db_test) == ('Rapproché', None, '', '')
    assert ANNULE not in _vu(app_test, BANQUE)

@pytest.mark.parametrize('geste', ['supprimer', 'liberer', 'matcher', 'depense'])
def test_b9_la_ligne_reliee_est_protegee(app_test, db_test, geste):
    _payer_depuis_la_banque(app_test, db_test)
    _loyer(db_test, '2026-12', paye=False)
    (flux,) = _lire(db_test, "SELECT id_transaction FROM flux_financiers WHERE mois_facturation = '2026-12'")
    _executer(db_test, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien) "
                       "VALUES ('DEP-1', '2026-10-12', 'Entretien', 'Dépense fictive', 15000, ?, 'bien_s')", (SOC,))
    avant = (_loyers_et_depenses(db_test), _paiements(db_test), _etat(db_test))

    reponse = app_test.post(f'/rapprochement/L1/{geste}', data={'id_transaction': flux['id_transaction'],
                                                                'id_depense': 'DEP-1', 'id_societe': SOC},
                            follow_redirects=True)

    assert (_loyers_et_depenses(db_test), _paiements(db_test), _etat(db_test)) == avant
    assert _lire(db_test, "SELECT 1 FROM releve_bancaire WHERE id_ligne = 'L1'")
    assert 'Retirer ce paiement' in _texte(reponse)

def test_b10_le_meme_envoi_deux_fois(app_test, db_test):
    _semer(db_test)
    _ligne(db_test)
    (champs,) = _formulaires(app_test, 'noter')

    _envoyer(app_test, champs)
    _envoyer(app_test, champs)

    assert len(_paiements(db_test)) == 1

def test_b10_le_reste_a_change_depuis_l_affichage(app_test, db_test):
    _semer(db_test)
    _ligne(db_test, 10000, libelle='VIR FICTIF MARTIN REGULARISATION')
    (champs,) = _formulaires(app_test, 'noter')
    _note_a_la_main(db_test, 2000, '2026-09-01')

    reponse = _envoyer(app_test, champs)

    assert 'Le reste a changé' in _texte(reponse)
    assert len(_paiements(db_test)) == 1 and _etat(db_test) == LIBRE

def test_b10_un_envoi_sans_le_reste_affiche(app_test, db_test):
    _semer(db_test)
    _ligne(db_test)

    reponse = _envoyer(app_test, {'id_reg': REG})

    assert 'Le reste a changé' in _texte(reponse)
    _rien_n_est_ecrit(db_test, LIBRE)

def test_b11_le_depot_a_deja_paye(app_test, db_test):
    _partir_c2(app_test, db_test, case=38745)
    _ligne(db_test, 38745, jour='2026-11-20')
    assert not _bouton(app_test)

    reponse = _envoyer(app_test, _forge(f'REG-2026-{LOC}', 38745))

    assert CONTIENT_DEJA in _texte(reponse)
    _rien_n_est_ecrit(db_test, LIBRE)

@pytest.mark.parametrize('cas', ['a_regulariser', 'archive', 'bail_a_la_tva'])
def test_b12_un_dossier_qui_ne_se_paie_pas(app_test, db_test, cas):
    _semer(db_test, statut='A régulariser' if cas == 'a_regulariser' else 'Régularisé', archive=int(cas == 'archive'))
    if cas == 'bail_a_la_tva':
        _executer(db_test, "UPDATE societes SET regime_fiscal = 'IS', assujetti_tva = 1")
        _executer(db_test, "UPDATE biens SET taux_tva = 20, type_lot = 'Local commercial', "
                           "regime_location = 'Commercial 3-6-9'")
        _executer(db_test, "INSERT INTO parametres (cle, valeur, id_societe) VALUES ('tva_nature_loyer:bien_s', 'ht', ?)", (SOC,))
    _ligne(db_test)
    assert not _bouton(app_test)

    _envoyer(app_test, _forge())

    _rien_n_est_ecrit(db_test, LIBRE)

def _rapprochement_du_syndic(db, valide=False):
    from db.rapprochement_regularisation import creer_rapprochement, valider_rapprochement
    numero = creer_rapprochement(REG, 'releve_bancaire', 'L1', 15000)
    if valide:
        valider_rapprochement(numero)
    return numero

def _statut_rapprochement(db):
    return _lire(db, 'SELECT statut FROM rapprochements')[0]['statut']

@pytest.mark.parametrize('montant, notes', [(15000, 1), (-15000, 0)], ids=['credit', 'debit'])
def test_b13_valider_un_rapprochement(app_test, db_test, montant, notes):
    _semer(db_test)
    _ligne(db_test, montant)
    numero = _rapprochement_du_syndic(db_test)

    app_test.post(f'/regularisation/{REG}/rapprochement/{numero}/valider')

    assert _statut_rapprochement(db_test) != 'rapprochement_propose'
    assert len(_notes(db_test)) == notes

def test_b13_un_ancien_rapprochement_se_note_au_clic(app_test, db_test):
    _semer(db_test)
    _ligne(db_test)
    _rapprochement_du_syndic(db_test, valide=True)
    page = f'/regularisation/{REG}/rapprochement'

    formulaire = _soupe(app_test, page).find('form', attrs={'data-testid': 'noter-depuis-rapprochement'})

    assert formulaire is not None and _paiements(db_test) == []
    champs = {c['name']: c.get('value', '') for c in formulaire.find_all('input') if c.get('name')}
    app_test.post(formulaire['action'], data=champs, follow_redirects=True)
    assert _notes(db_test) == [(REG, '2026-10-12', 'recu', 15000, 'Virement', 'L1')]

def test_b14_le_paiement_note_une_autre_annee(app_test, db_test):
    _semer(db_test)
    _note_a_la_main(db_test, 15000, '2026-12-31')
    _ligne(db_test, jour='2027-01-02')
    assert _bouton(app_test)
    page = _vu(app_test, _adresse())
    phrase = (f'Ce paiement est noté le 31/12/2026 et la banque montre {montant_fr(15000)} le 02/01/2027. Si c\'est le même, '
              'deux cas. Un chèque ou des espèces reçus en 2026 : laissez la ligne telle quelle, la recette reste en 2026. '
              "Un virement : retirez-le, puis notez cette ligne (il passera de 2026 à 2027). Si c'est un autre paiement, laissez la ligne "
              'telle quelle.')
    assert _lisse(phrase) in page
    assert _formulaires(app_test, 'relier') == []
    (paiement,) = _paiements(db_test)

    _envoyer(app_test, {'id_paiement': str(paiement['id'])})

    assert _notes(db_test) == [(REG, '2026-12-31', 'recu', 15000, 'Chèque', None)] and _etat(db_test) == LIBRE
    app_test.post(f'/regularisation/{REG}/paiement/{paiement["id"]}/annuler')
    _cliquer(app_test)
    assert _notes(db_test) == [(REG, '2027-01-02', 'recu', 15000, 'Virement', 'L1')]

def test_un_loyer_qui_attend_le_meme_montant_est_signale(app_test, db_test):
    _semer(db_test, 150000)
    _loyer(db_test, '2026-12', paye=False)
    _ligne(db_test, 150000, jour='2026-12-12')

    soupe = _soupe(app_test, _adresse())

    avis = soupe.find(attrs={'data-testid': 'loyer-meme-montant'})
    assert avis is not None and 'décembre 2026' in avis.get_text(' ')
    assert any(SOC in a['href'] for a in avis.find_all('a', href=True))

def _requetes(client, monkeypatch):
    import db.core
    origine = db.core.get_db
    vues = []

    def tracer():
        conn = origine()
        conn.set_trace_callback(vues.append)
        return conn

    with monkeypatch.context() as correctif:
        correctif.setattr(db.core, 'get_db', tracer)
        reponse = client.get(BANQUE)
    assert reponse.status_code == 200
    return len(vues), unescape(reponse.get_data(as_text=True))

@pytest.mark.parametrize('lignes', [5, 200])
@pytest.mark.parametrize('arretee', [False, True], ids=['aucune_regularisation_arretee', 'une_arretee_sans_ligne'])
def test_b15_la_page_de_la_banque_reste_immediate(app_test, db_test, monkeypatch, lignes, arretee):
    import routes.rapprochement as ecran
    _semer(db_test, 15000, statut='Régularisé' if arretee else 'A régulariser')
    for numero in range(lignes):
        _ligne(db_test, 100 + numero, id_ligne=f'L{numero}')
    _requetes(app_test, monkeypatch)
    avec, page = _requetes(app_test, monkeypatch)
    with monkeypatch.context() as correctif:
        correctif.setattr(ecran, 'propositions_de_regularisation', lambda *a, **k: {})
        sans, ancienne = _requetes(app_test, monkeypatch)

    assert 0 <= avec - sans <= 3
    assert 'bouton-regul-banque' not in page
    assert page.count('<tr') == ancienne.count('<tr')

def _voisin(db, loc='loc_p', nom='Fictif Petit'):
    """Documentation retirée de la version publique."""
    _executer(db, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, "
                  "statut_locataire, archive) VALUES (?, 'bien_s', ?, '2026-10-01', 'Actif', 0)", (loc, nom))

def test_une_ligne_d_avant_l_annee_du_dossier_ne_se_propose_pas(app_test, db_test):
    _semer(db_test)
    _ligne(db_test, jour='2024-05-02')
    assert not _bouton(app_test)

    _envoyer(app_test, _forge())

    _rien_n_est_ecrit(db_test, LIBRE)

def test_un_prelevement_de_tva_tient_la_ligne_jusqu_a_son_annulation(app_test, db_test):
    rattacher = ("INSERT INTO tva_prelevements (id_societe, date_prelevement, montant_centimes, periode_debut, "
                 "periode_fin, id_ligne_releve, annule_id) VALUES (?, '2026-10-12', 3500, '2026-07-01', '2026-09-30', 'L1', ?)")
    _semer(db_test, -3500)
    _ligne(db_test, -3500)
    _executer(db_test, rattacher, (SOC, None))
    assert not _bouton(app_test)
    _envoyer(app_test, _forge(reste=-3500))
    _rien_n_est_ecrit(db_test, LIBRE)

    (premier,) = _lire(db_test, 'SELECT id FROM tva_prelevements')
    _executer(db_test, rattacher, (SOC, premier['id']))

    assert _bouton(app_test)

def test_une_ligne_du_controle_du_syndic_ne_se_propose_pas(app_test, db_test):
    _semer(db_test, -3500)
    _ligne(db_test, -3500)
    _executer(db_test, "INSERT INTO copro_coproprietes (id_copro, nom) VALUES (1, 'Copro Fictive')")
    _executer(db_test, "INSERT INTO copro_lots (id_lot, id_copro, numero_lot) VALUES (1, 1, '1')")
    _executer(db_test, "INSERT INTO copro_paiements (id_lot, date_paiement, montant_centimes, id_releve_bancaire) "
                       "VALUES (1, '2026-10-12', 3500, 'L1')")
    assert not _bouton(app_test)

    _envoyer(app_test, _forge(reste=-3500))

    _rien_n_est_ecrit(db_test, LIBRE)

def test_un_paiement_relie_a_une_ligne_ne_se_relie_pas_a_une_autre(app_test, db_test):
    _semer(db_test)
    _note_a_la_main(db_test)
    _ligne(db_test, id_ligne='L0')
    _ligne(db_test)
    _cliquer(app_test, 'relier', 'L0')
    assert not _bouton(app_test)

    (paiement,) = _paiements(db_test)
    _envoyer(app_test, {'id_paiement': str(paiement['id'])})

    assert _notes(db_test)[0][5] == 'L0' and _etat(db_test) == LIBRE

@pytest.mark.parametrize('avec_rapprochement', [False, True], ids=['sans_lien', 'rapprochement_de_ce_dossier'])
def test_une_ligne_deja_rapprochee_ne_se_propose_pas(app_test, db_test, avec_rapprochement):
    _semer(db_test)
    _ligne(db_test)
    if avec_rapprochement:
        _rapprochement_du_syndic(db_test)
    _executer(db_test, "UPDATE releve_bancaire SET statut = 'Rapproché' WHERE id_ligne = 'L1'")
    assert not _bouton(app_test)

    _envoyer(app_test, _forge())

    assert _paiements(db_test) == []

def test_b13_valider_un_trop_percu_au_debit_ne_note_rien(app_test, db_test):
    _semer(db_test, -15000)
    _ligne(db_test, -15000)
    numero = _rapprochement_du_syndic(db_test)

    app_test.post(f'/regularisation/{REG}/rapprochement/{numero}/valider')

    assert _statut_rapprochement(db_test) != 'rapprochement_propose'
    assert _paiements(db_test) == []

@pytest.mark.parametrize('montant, proposes', [(10000, ['loc_p']), (15000, ['loc_p', LOC])], ids=['partie', 'reste_entier'])
def test_le_locataire_nomme_en_entier_passe_devant_le_prenom_commun(app_test, db_test, montant, proposes):
    _semer(db_test)
    _voisin(db_test)
    _dossier(db_test, loc='loc_p')
    _ligne(db_test, montant, libelle='VIR FICTIF PETIT REGULARISATION CHARGES')

    assert sorted(f['id_reg'] for f in _formulaires(app_test, 'noter')) == sorted(f'REG-2025-{loc}' for loc in proposes)

def test_les_mots_de_la_page_d_un_debit(app_test, db_test):
    _semer(db_test, -3500)
    _note_a_la_main(db_test, 3500, sens='rendu')
    _ligne(db_test, -3500)

    page = _vu(app_test, _adresse())

    assert _lisse(f'Ce débit de {montant_fr(3500)} du 12/10/2026 rembourse-t-il un trop-perçu de charges ?') in page
    assert "Fictif Martin, régularisation 2025. C'est le paiement déjà noté le 10/10/2026." in page

def test_l_export_filtre_porte_la_ligne_d_un_paiement_de_regularisation(app_test, db_test):
    from db.exports import get_export_releve_bancaire_filtre
    paiement = _payer_depuis_la_banque(app_test, db_test)
    _voisin(db_test)

    def vues(**filtre):
        return [r['id_ligne'] for r in get_export_releve_bancaire_filtre(**filtre)]

    assert vues(id_locataire=LOC) == vues(id_bien='bien_s') == ['L1']
    assert vues(id_locataire='loc_p') == []

    app_test.post(f'/regularisation/{REG}/paiement/{paiement["id"]}/annuler')

    assert vues(id_locataire=LOC) == vues(id_bien='bien_s') == []
