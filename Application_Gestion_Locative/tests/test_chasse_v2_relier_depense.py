"""Documentation retirée de la version publique."""
from urllib.parse import parse_qs, urlsplit

import pytest
from bs4 import BeautifulSoup

from tests.test_bic_a_recettes_dues import _bien, _societe, _sql

SOC = 'SOC-V2R'
AUTRE_SOC = 'SOC-V2X'
BIEN = 'BIEN-V2R'
LIGNE = 'BK-V2R-1'
DEP = 'DEP-V2R-1'
URL = f'/rapprochement/{LIGNE}/depense'
ARGS = {'montant': '480.0', 'libelle': 'PRLV FICTIF', 'date': '2027-02-02', 'id_societe': SOC}

def _depense(db, ident=DEP, date='2027-01-15', montant=48000, societe=SOC, archive=0, rapproche=0, ligne='',
             paye_par=None):
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, fournisseur, "
             "reference, recuperable, archive, rapproche, id_ligne_bancaire, paye_par, id_associe_payeur) VALUES (?, ?, 'Entretien', "
             "'Travail fictif', ?, ?, ?, 'SARL Fictive', 'F-7', 0, ?, ?, ?, ?, ?)",
         (ident, date, montant, societe, BIEN, archive, rapproche, ligne, paye_par, 'ASSOCIE-FICTIF' if paye_par else None))

def _semis(db, **depense):
    _societe(db, SOC, 'LMNP', 0)
    _societe(db, AUTRE_SOC, 'LMNP', 0)
    _bien(db, BIEN, SOC)
    _sql(db, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, statut) VALUES "
             "(?, ?, '2027-02-02', 'PRLV FICTIF', -48000, 'debit', 'Non rapproché')", (LIGNE, SOC))
    _depense(db, **depense)

def _ligne(db):
    return _sql(db, "SELECT statut, id_transaction, id_transaction_matched FROM releve_bancaire WHERE id_ligne = ?", (LIGNE,))

def _etat_depense(db, ident=DEP):
    return _sql(db, "SELECT rapproche, id_ligne_bancaire, montant, date_depense, categorie FROM depenses WHERE id_depense = ?",
                (ident,))

def _tout(db):
    return (_sql(db, "SELECT * FROM depenses ORDER BY id_depense"), _sql(db, "SELECT * FROM releve_bancaire"),
            _sql(db, "SELECT COUNT(*) FROM journal_audit"))

def _page(app, **args):
    return app.get(URL, query_string={**ARGS, **args})

def _soupe(reponse):
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')

def _texte(element):
    return ' '.join(element.get_text(' ').split()).replace('\xa0', ' ').replace('\u202f', ' ')

def _relier(app, ident=DEP):
    return app.post(URL, data={'id_depense': ident})

def _messages(app, reponse):
    suite = app.get(reponse.headers['Location'])
    return [_texte(a) for a in _soupe(suite).select('div.alert[role=alert]')]

def test_le_bouton_depense_du_releve_mene_a_la_page_de_choix(app_test, db_test):
    _semis(db_test)
    soupe = _soupe(app_test.get('/rapprochement', query_string={'id_societe': SOC}))
    liens = [a['href'] for a in soupe.select('a[href]') if urlsplit(a['href']).path == URL]
    assert len(liens) == 1
    parametres = parse_qs(urlsplit(liens[0]).query)
    assert {cle: parametres[cle][0] for cle in ARGS} == ARGS

def test_la_page_propose_la_depense_deja_saisie(app_test, db_test):
    _semis(db_test)
    reponse = _page(app_test)
    assert reponse.status_code == 200
    soupe = _soupe(reponse)
    assert 'Ce débit de 480,00 € du 02/02/2027 paie-t-il une dépense déjà saisie ?' in _texte(soupe)
    (rang,) = soupe.select('[data-testid="depense-a-relier"]')
    for attendu in ('15/01/2027', 'SARL Fictive', 'F-7'):
        assert attendu in _texte(rang)
    assert rang.select_one('input[name="id_depense"]')['value'] == DEP
    assert rang.select_one('input[name="csrf_token"]') is not None
    nouvelle = soupe.select_one('[data-testid="creer-nouvelle-depense"]')['href']
    assert urlsplit(nouvelle).path == '/depenses/ajouter'
    assert parse_qs(urlsplit(nouvelle).query)['id_ligne'] == [LIGNE]
    assert not soupe.select('[data-testid="annees-differentes"]')

def test_relier_ecrit_le_lien_sans_toucher_aux_montants_puis_se_defait(app_test, db_test):
    _semis(db_test)
    total = _sql(db_test, "SELECT COUNT(*), SUM(montant) FROM depenses")
    assert _relier(app_test).status_code == 302
    assert _ligne(db_test) == [('Rapproché', DEP, DEP)]
    assert _etat_depense(db_test) == [(1, LIGNE, 48000, '2027-01-15', 'Entretien')]
    assert _sql(db_test, "SELECT COUNT(*), SUM(montant) FROM depenses") == total
    assert _sql(db_test, "SELECT COUNT(*) FROM journal_audit WHERE type_action='RELIER_DEPENSE' AND entite_id=?",
                (DEP,)) == [(1,)]

    assert app_test.post(f'/depenses/{DEP}/annuler-rapprochement').status_code == 302
    assert _etat_depense(db_test)[0][:2] == (0, '')
    assert _relier(app_test).status_code == 302
    assert _etat_depense(db_test)[0][:2] == (1, LIGNE)

def test_deux_envois_ne_font_qu_un_lien(app_test, db_test):
    _semis(db_test)
    _depense(db_test, ident='DEP-V2R-2')
    _relier(app_test)
    avant = _tout(db_test)
    reponse = _relier(app_test, 'DEP-V2R-2')
    assert _tout(db_test) == avant
    assert any("n'est plus à rapprocher" in m for m in _messages(app_test, reponse))

def test_un_credit_ne_se_relie_pas_a_une_depense(app_test, db_test):
    _semis(db_test)
    _sql(db_test, "UPDATE releve_bancaire SET montant = 48000, sens = 'credit' WHERE id_ligne = ?", (LIGNE,))
    avant = _tout(db_test)
    reponse = _relier(app_test)
    assert _tout(db_test) == avant
    assert any("n'est plus à rapprocher" in m for m in _messages(app_test, reponse))

@pytest.mark.parametrize('ecart', [
    {'montant': 48001},
    {'montant': 47999},
    {'societe': AUTRE_SOC},
    {'archive': 1},
    {'rapproche': 1, 'ligne': 'BK-AILLEURS'},
    {'ligne': 'BK-AILLEURS'},
    {'rapproche': 1},
    {'paye_par': 'associe'},
], ids=['un centime de plus', 'un centime de moins', 'autre société', 'archivée', 'déjà reliée', 'ligne déjà notée',
        'rapprochée sans ligne', 'payée par un associé'])
def test_une_depense_qui_ne_convient_pas_n_est_ni_proposee_ni_reliee(app_test, db_test, ecart):
    _semis(db_test, **ecart)
    reponse = _page(app_test)
    assert reponse.status_code == 302 and urlsplit(reponse.headers['Location']).path == '/depenses/ajouter'
    avant = _tout(db_test)
    envoi = _relier(app_test)
    assert _tout(db_test) == avant
    assert any('ne peut pas être reliée' in m for m in _messages(app_test, envoi))

def test_une_part_de_facture_repartie_est_exclue_et_la_page_le_dit(app_test, db_test):
    _semis(db_test, ident='DEP-AUTRE-MONTANT', montant=100)
    _sql(db_test, "INSERT INTO factures_reparties (id_facture, date_paiement, categorie, montant_total, id_societe_payeuse, cle) "
                  "VALUES ('FACT-V2R', '2027-01-15', 'Entretien', 48000, ?, 'montants')", (SOC,))
    _sql(db_test, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, "
                  "archive, rapproche, id_ligne_bancaire, id_facture_repartie, rang_repartition) VALUES "
                  "(?, '2027-01-15', 'Entretien', 'Part fictive', 48000, ?, ?, 0, 0, 0, '', 'FACT-V2R', 1)", (DEP, SOC, BIEN))
    soupe = _soupe(_page(app_test))
    assert not soupe.select('[data-testid="depense-a-relier"]')
    assert 'ne la saisissez pas une seconde fois' in _texte(soupe.select_one('[data-testid="facture-repartie-ce-total"]'))
    avant = _tout(db_test)
    _relier(app_test)
    assert _tout(db_test) == avant

def test_des_annees_differentes_sont_signalees_avec_le_lien_vers_la_fiche(app_test, db_test):
    _semis(db_test, date='2026-12-28')
    signal = _soupe(_page(app_test)).select_one('[data-testid="annees-differentes"]')
    assert 'La banque est de 2027 et la dépense de 2026' in _texte(signal)
    assert urlsplit(signal.select_one('a')['href']).path == f'/depenses/{DEP}/modifier'
    assert _etat_depense(db_test)[0][3] == '2026-12-28'

def test_sans_correspondance_la_creation_s_ouvre_avec_les_memes_champs(app_test, db_test):
    _semis(db_test, montant=100)
    reponse = _page(app_test)
    assert reponse.status_code == 302
    cible = urlsplit(reponse.headers['Location'])
    assert cible.path == '/depenses/ajouter'
    assert {cle: parse_qs(cible.query)[cle][0] for cle in ('id_ligne', *ARGS)} == {'id_ligne': LIGNE, **ARGS}
    formulaire = _soupe(app_test.get(reponse.headers['Location']))
    assert formulaire.select_one('input[name="montant"]')['value'] == ARGS['montant']
    assert formulaire.select_one('input[name="date_depense"]')['value'] == ARGS['date']

def test_la_plus_proche_en_date_vient_d_abord(app_test, db_test):
    _semis(db_test, date='2026-06-01')
    _depense(db_test, ident='DEP-V2R-PROCHE', date='2027-02-01')
    rangs = _soupe(_page(app_test)).select('[data-testid="depense-a-relier"]')
    assert [r.select_one('input[name="id_depense"]')['value'] for r in rangs] == ['DEP-V2R-PROCHE', DEP]
