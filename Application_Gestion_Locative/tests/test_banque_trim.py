"""Documentation retirée de la version publique."""
import json
import re
import sqlite3
from datetime import date

import pytest
from bs4 import BeautifulSoup

from db.core import get_db_context
from db.ventilation_loyers import ventiler_chaine_locataire
from tests.test_bic_a_recettes_dues import _bien, _flux, _locataire, _societe, _sql

SOC, BIEN, LOC = 'SOC-BT', 'BIEN-BT', 'LOC-BT'
LOYER, CHARGES, MOIS_DU = 150000, 20000, 170000
OCT, NOV, DEC = '2026-10', '2026-11', '2026-12'

def idf(mois, loc=LOC):
    return f'FLX-{loc}-{mois}'

def _loyer(db, mois, loc=LOC):
    _flux(db, loc, mois, loyer=LOYER, charges=CHARGES)

def _semis(db, mois=(OCT, NOV, DEC)):
    _societe(db, SOC, 'LMNP', 0)
    _bien(db, BIEN, SOC)
    _locataire(db, LOC, BIEN)
    for m in mois:
        _loyer(db, m)

def _banque(db, id_ligne, jour, montant, societe=SOC):
    _sql(db, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, statut, "
             "id_transaction, id_transaction_matched) VALUES (?, ?, ?, 'VIR LOCATAIRE LOC-BT', ?, 'credit', "
             "'Non rapproché', '', '')", (id_ligne, societe, jour, montant))

def _flashes(app):
    with app.session_transaction() as session:
        return [(categorie, _espaces(str(message))) for categorie, message in session.pop('_flashes', [])]

def _espaces(texte):
    return texte.replace('\xa0', ' ').replace('\u202f', ' ')

def _rapprocher(app, id_ligne, id_transaction, choix=''):
    """Documentation retirée de la version publique."""
    donnees = {'id_transaction': id_transaction, 'id_societe': SOC}
    if choix:
        donnees['choix'] = choix
    reponse = app.post(f'/rapprochement/{id_ligne}/matcher', data=donnees)
    assert reponse.status_code == 302, reponse.status_code
    return _flashes(app)

def _refus(app, id_ligne, id_transaction, choix=''):
    """Documentation retirée de la version publique."""
    messages = _rapprocher(app, id_ligne, id_transaction, choix)
    assert [c for c, _ in messages] == ['warning'], messages
    return messages[0][1]

def _alerte_lisible(proposition):
    if proposition.get('alerte'):
        proposition['alerte'] = _espaces(proposition['alerte'])
    return proposition

def _suggestions(app, id_ligne):
    reponse = app.get(f'/rapprochement/{id_ligne}/suggestions')
    assert reponse.status_code == 200
    return [_alerte_lisible(s) for s in reponse.get_json()]

def _propositions(app, id_ligne, id_transaction):
    """Documentation retirée de la version publique."""
    reponse = app.get(f'/rapprochement/{id_ligne}/suggestions?id_transaction={id_transaction}')
    assert reponse.status_code == 200
    objet = reponse.get_json()
    if 'refus' in objet:
        objet['refus'] = _espaces(objet['refus'])
    for proposition in objet.get('propositions', []):
        _alerte_lisible(proposition)
    return objet

def _apercu(app, id_ligne, id_transaction):
    """Documentation retirée de la version publique."""
    objet = _propositions(app, id_ligne, id_transaction)
    if 'refus' in objet:
        return objet
    (proposition,) = objet['propositions']
    return proposition

def _payer(app, id_transaction, montant, jour, mode='Espèces'):
    """Documentation retirée de la version publique."""
    page = app.get(f'/flux/{id_transaction}/paiement').get_data(as_text=True)
    jeton = re.search(r'name="soumission_paiement" value="([0-9a-f]{32})"', page).group(1)
    reponse = app.post(f'/flux/{id_transaction}/paiement', data={
        'montant': f'{montant / 100:.2f}', 'date_paiement': jour, 'mode_paiement': mode,
        'reference_paiement': '', 'notes': '', 'soumission_paiement': jeton})
    assert reponse.status_code == 302
    _flashes(app)

def _saisi_en_base(db, id_transaction, montant, jour):
    """Documentation retirée de la version publique."""
    _sql(db, "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, mode_paiement, "
             "reference_paiement, notes) VALUES (?, ?, ?, 'Espèces', '', '')", (id_transaction, jour, montant))
    _sql(db, "UPDATE flux_financiers SET total_encaisse_reel = total_encaisse_reel + ? WHERE id_transaction = ?",
         (montant, id_transaction))

def _paiements(db, loc=LOC):
    return _sql(db, "SELECT d.id_transaction, d.montant_paye, d.date_paiement FROM flux_paiements_details d "
                    "JOIN flux_financiers f ON f.id_transaction = d.id_transaction WHERE f.id_locataire = ? "
                    "ORDER BY d.id", (loc,))

def _restes(loc=LOC):
    with get_db_context() as conn:
        ventilation = ventiler_chaine_locataire(loc, conn=conn)
    return {m.mois: m.reste for m in ventilation.mois}, ventilation

def _imputes():
    with get_db_context() as conn:
        ventilation = ventiler_chaine_locataire(LOC, conn=conn)
    return {m.mois: m.impute for m in ventilation.mois}

def _ligne(db, id_ligne):
    return _sql(db, "SELECT statut, id_transaction, id_transaction_matched FROM releve_bancaire WHERE id_ligne = ?",
                (id_ligne,))[0]

def _rapproche(db, id_transaction):
    return _sql(db, "SELECT rapproche FROM flux_financiers WHERE id_transaction = ?", (id_transaction,))[0][0]

def _photo(db):
    return {table: _sql(db, f'SELECT * FROM {table} ORDER BY rowid')
            for table in ('flux_financiers', 'flux_paiements_details', 'releve_bancaire', 'journal_audit')}

def _repartition(proposition):
    return [(r['mois'], r['montant']) for r in proposition['repartition']]

def _derapprocher(app, id_transaction):
    reponse = app.post(f'/flux/{id_transaction}/derapprocher', data={})
    assert reponse.status_code == 302
    return _flashes(app)

def _jour_simule(monkeypatch, jour):
    """Documentation retirée de la version publique."""
    import db.loyers as loyers
    import db.rapprochement_loyers as module

    class _Genre(type):
        def __instancecheck__(cls, objet):
            return isinstance(objet, date)

    class _Date(date, metaclass=_Genre):
        @classmethod
        def today(cls):
            return date.fromisoformat(jour)

    monkeypatch.setattr(module, 'date', _Date)
    monkeypatch.setattr(loyers, 'date', _Date)

def test_w1_un_virement_d_un_trimestre_solde_les_trois_mois(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import encaisse_societe
    _semis(db_test)
    _banque(db_test, 'W1', '2026-10-10', 3 * MOIS_DU)
    (suggestion,) = _suggestions(app_test, 'W1')
    assert suggestion['mode'] == 'ajoute' and suggestion['id_transaction'] == idf(OCT)
    assert _repartition(suggestion) == [(OCT, MOIS_DU), (NOV, MOIS_DU), (DEC, MOIS_DU)]
    assert [r['libelle'] for r in suggestion['repartition']] == ['octobre 2026', 'novembre 2026', 'décembre 2026']
    assert suggestion['reste_apres'] == 0 and suggestion['avance'] == 0 and suggestion['montant_attendu_cents'] == 3 * MOIS_DU
    messages = _rapprocher(app_test, 'W1', idf(OCT))
    assert ('success', 'Virement de 5 100,00 € rapproché : octobre 2026 1 700,00 €, novembre 2026 1 700,00 €, '
                       'décembre 2026 1 700,00 €.') in messages
    assert not [m for c, m in messages if 'Trop-perçu' in m], messages
    assert _paiements(db_test) == [(idf(OCT), 3 * MOIS_DU, '2026-10-10')]
    restes, ventilation = _restes()
    assert restes == {OCT: 0, NOV: 0, DEC: 0} and ventilation.credit == 0
    encaisse = encaisse_societe(SOC, '2026')
    assert encaisse['loyer'] == 450000 and encaisse['provisions'] == 60000

def test_w2_le_reste_de_novembre_paye_en_decembre(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _payer(app_test, idf(OCT), MOIS_DU, '2026-10-05')
    _payer(app_test, idf(NOV), 100000, '2026-11-05')
    _banque(db_test, 'W2', '2026-12-02', 70000)
    (suggestion,) = _suggestions(app_test, 'W2')
    assert suggestion['id_transaction'] == idf(NOV) and _repartition(suggestion) == [(NOV, 70000)]
    _rapprocher(app_test, 'W2', idf(NOV))
    restes, _ = _restes()
    assert restes[NOV] == 0 and restes[DEC] == MOIS_DU

def test_w3_deux_lignes_se_rattachent_aux_deux_paiements_saisis(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _payer(app_test, idf(OCT), 70000, '2026-10-05')
    _payer(app_test, idf(OCT), 100000, '2026-10-15')
    _banque(db_test, 'W3a', '2026-10-06', 70000)
    _banque(db_test, 'W3b', '2026-10-16', 100000)
    _banque(db_test, 'W3c', '2026-10-06', 70000)
    for id_ligne in ('W3a', 'W3b'):
        assert _apercu(app_test, id_ligne, idf(OCT))['mode'] == 'rattache'
        messages = _rapprocher(app_test, id_ligne, idf(OCT))
        assert ('success', "Ligne rattachée aux paiements déjà saisis : rien n'a été ajouté.") in messages
        assert _ligne(db_test, id_ligne)[1] == idf(OCT)
    assert len(_paiements(db_test)) == 2 and _rapproche(db_test, idf(OCT)) == 1
    assert _sql(db_test, "SELECT total_encaisse_reel FROM flux_financiers")[0][0] == MOIS_DU
    assert _sql(db_test, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'ligne_rattachee'")[0][0] == 2
    assert _apercu(app_test, 'W3c', idf(OCT)).get('mode') != 'rattache'
    assert 'ne doit plus rien' in _refus(app_test, 'W3c', idf(OCT))

def test_w4_deux_lignes_sans_rien_de_saisi_creent_deux_paiements(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _banque(db_test, 'W4a', '2026-10-06', 70000)
    _banque(db_test, 'W4b', '2026-10-16', 100000)
    _rapprocher(app_test, 'W4a', idf(OCT))
    (suggestion,) = _suggestions(app_test, 'W4b')
    assert suggestion['mode'] == 'ajoute' and suggestion['id_transaction'] == idf(OCT)
    _rapprocher(app_test, 'W4b', idf(OCT))
    assert [(m, d) for _, m, d in _paiements(db_test)] == [(70000, '2026-10-06'), (100000, '2026-10-16')]
    restes, _ = _restes()
    assert restes == {OCT: 0} and _rapproche(db_test, idf(OCT)) == 1
    assert _ligne(db_test, 'W4a')[1] == idf(OCT) and _ligne(db_test, 'W4b')[1] == idf(OCT)

def test_w5_le_trimestre_saisi_mois_par_mois_se_rattache(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    for mois in (OCT, NOV, DEC):
        _payer(app_test, idf(mois), MOIS_DU, '2026-10-08')
    _banque(db_test, 'W5', '2026-10-10', 3 * MOIS_DU)
    (suggestion,) = _suggestions(app_test, 'W5')
    assert suggestion['mode'] == 'rattache' and suggestion['id_transaction'] == idf(OCT)
    assert _repartition(suggestion) == [(OCT, MOIS_DU), (NOV, MOIS_DU), (DEC, MOIS_DU)]
    _rapprocher(app_test, 'W5', idf(OCT))
    assert len(_paiements(db_test)) == 3 and sum(m for _, m, _ in _paiements(db_test)) == 3 * MOIS_DU
    assert _ligne(db_test, 'W5')[1] == idf(OCT)

def test_w6_un_paiement_d_une_autre_annee_est_refuse(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _jour_simule(monkeypatch, '2027-01-20')
    _semis(db_test, (OCT,))
    _saisi_en_base(db_test, idf(OCT), MOIS_DU, '2026-12-30')
    _banque(db_test, 'W6', '2027-01-04', MOIS_DU)
    attendu = ("Un paiement de 1 700,00 € est déjà saisi le 30/12/2026 et la banque montre 1 700,00 € le 04/01/2027. Si c'est "
               "le même, deux cas. Un chèque ou des espèces reçus en 2026 : laissez la ligne telle quelle, la recette reste en "
               "2026. Un virement : mettez-le au 04/01/2027 dans « Détail paiements » du loyer d'octobre 2026 (la recette passera de "
               "2026 à 2027), puis recommencez. Si c'est un autre paiement, créez d'abord le loyer qu'il paie, puis recommencez. "
               "Rien n'a été modifié.")
    avant = _photo(db_test)
    assert _apercu(app_test, 'W6', idf(OCT)) == {'refus': attendu}
    assert _refus(app_test, 'W6', idf(OCT)) == attendu
    assert _photo(db_test) == avant and _suggestions(app_test, 'W6') == []

@pytest.mark.parametrize('jour_banque, rattache', [('2026-11-01', True), ('2026-11-02', False)], ids=['31_jours', '32_jours'])
def test_w6_le_rattachement_exige_31_jours_au_plus(app_test, db_test, jour_banque, rattache):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _payer(app_test, idf(OCT), MOIS_DU, '2026-10-01')
    _banque(db_test, 'W6j', jour_banque, MOIS_DU)
    apercu = _apercu(app_test, 'W6j', idf(OCT))
    if rattache:
        assert apercu['mode'] == 'rattache'
    else:
        assert 'ne doit plus rien' in apercu['refus']

def test_w7_un_virement_trop_grand_est_refuse_et_jamais_propose(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _banque(db_test, 'W7', '2026-10-10', 3 * MOIS_DU + 1)
    attendu = ("Ce virement de 5 100,01 € dépasse ce que Locataire LOC-BT doit sur les loyers enregistrés (5 100,00 €). "
               "Créez d'abord les loyers manquants, puis recommencez. S'il a payé d'avance ou s'il part, tapez ce paiement dans "
               "« Détail paiements », puis rapprochez. Rien n'a été modifié.")
    avant = _photo(db_test)
    assert _refus(app_test, 'W7', idf(OCT)) == attendu
    assert _photo(db_test) == avant and _suggestions(app_test, 'W7') == []

def test_w7_la_parade_ecrite_dans_le_refus_marche(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _banque(db_test, 'W7p', '2026-10-08', MOIS_DU + 50000)
    assert "S'il a payé d'avance ou s'il part, tapez ce paiement dans « Détail paiements », puis rapprochez." in _refus(
        app_test, 'W7p', idf(OCT))
    assert _paiements(db_test) == []
    _payer(app_test, idf(OCT), MOIS_DU + 50000, '2026-10-08')
    _rapprocher(app_test, 'W7p', idf(OCT))
    assert [montant for _, montant, _ in _paiements(db_test)] == [MOIS_DU + 50000]
    assert _ligne(db_test, 'W7p')[1] == idf(OCT)

def test_w7_un_locataire_a_jour_ne_doit_plus_rien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    for mois in (OCT, NOV, DEC):
        _payer(app_test, idf(mois), MOIS_DU, '2026-10-08')
    _banque(db_test, 'W7j', '2026-10-10', 99900)
    attendu = ("Locataire LOC-BT ne doit plus rien sur les loyers enregistrés. Si ce virement est déjà saisi, son montant ou "
               "sa date diffère de la banque : corrigez-le dans « Détail paiements », puis recommencez. Rien n'a été modifié.")
    avant = _photo(db_test)
    assert _refus(app_test, 'W7j', idf(OCT)) == attendu
    assert _photo(db_test) == avant and _suggestions(app_test, 'W7j') == []

def test_w8_un_virement_partiel_annonce_le_reste(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _banque(db_test, 'W8', '2026-10-10', 200000)
    apercu = _apercu(app_test, 'W8', idf(OCT))
    assert _repartition(apercu) == [(OCT, MOIS_DU), (NOV, 30000)] and apercu['reste_apres'] == 310000
    _rapprocher(app_test, 'W8', idf(OCT))
    restes, _ = _restes()
    assert restes == {OCT: 0, NOV: 140000, DEC: MOIS_DU}

def _etat_vide(app, db):
    _semis(db)

def _etat_partiel(app, db):
    _semis(db)
    _payer(app, idf(OCT), 100000, '2026-10-05')

def _etat_a_jour(app, db):
    _semis(db)
    for mois in (OCT, NOV, DEC):
        _payer(app, idf(mois), MOIS_DU, '2026-01-08')

def _etat_archive(app, db):
    _semis(db)
    _sql(db, "UPDATE flux_financiers SET archive = 1 WHERE id_transaction = ?", (idf(OCT),))

def _etat_avant_reprise(app, db):
    _semis(db)
    _sql(db, "UPDATE locataires SET mois_reprise = ? WHERE id_locataire = ?", (NOV, LOC))

def _etat_rapproche(app, db):
    _semis(db)
    _banque(db, 'W9-AVANT', '2026-10-03', 70000)
    _rapprocher(app, 'W9-AVANT', idf(OCT))

def _etat_marque_paye(app, db):
    _semis(db)
    reponse = app.post(f'/flux/{idf(OCT)}/marquer_paye', data={'date_encaissement': '2026-10-03'})
    assert reponse.status_code == 302
    _flashes(app)

def _etat_trimestre_saisi(app, db):
    _semis(db)
    for mois in (OCT, NOV, DEC):
        _payer(app, idf(mois), MOIS_DU, '2026-10-08')

def _etat_paye_en_retard(app, db):
    _semis(db)
    _payer(app, idf(OCT), MOIS_DU, '2026-11-03')

def _etat_trimestre_confirme(app, db):
    _etat_trimestre_saisi(app, db)
    _banque(db, 'W9-AVANT', '2026-10-10', 3 * MOIS_DU)
    _rapprocher(app, 'W9-AVANT', idf(OCT))

ETATS = {'vide': _etat_vide, 'partiel': _etat_partiel, 'a_jour': _etat_a_jour, 'archive': _etat_archive,
         'avant_reprise': _etat_avant_reprise, 'rapproche': _etat_rapproche, 'marque_paye': _etat_marque_paye,
         'trimestre_saisi': _etat_trimestre_saisi, 'paye_en_retard': _etat_paye_en_retard,
         'trimestre_confirme': _etat_trimestre_confirme}

def _copier(source, destination):
    a, b = sqlite3.connect(source), sqlite3.connect(destination)
    try:
        a.backup(b)
    finally:
        a.close()
        b.close()

@pytest.mark.parametrize('etat', sorted(ETATS))
def test_w9_chaque_suggestion_est_acceptee_par_le_serveur(app_test, db_test, tmp_path, etat):
    """Documentation retirée de la version publique."""
    ETATS[etat](app_test, db_test)
    montants = (70000, MOIS_DU, 200000, 3 * MOIS_DU, 3 * MOIS_DU + 1)
    jour = '2026-11-10' if etat == 'avant_reprise' else '2026-10-10'
    for rang, montant in enumerate(montants):
        _banque(db_test, f'W9-{rang}', jour, montant)
    proposees = [(f'W9-{rang}', s) for rang in range(len(montants)) for s in _suggestions(app_test, f'W9-{rang}')]
    if etat in ('a_jour', 'trimestre_confirme'):
        assert proposees == []
    else:
        assert proposees, 'aucune suggestion : le test ne vérifierait rien'
    photo = str(tmp_path / 'neuve.db')
    _copier(db_test, photo)
    for id_ligne, suggestion in proposees:
        messages = _rapprocher(app_test, id_ligne, suggestion['id_transaction'], suggestion.get('choix', ''))
        assert not [m for c, m in messages if c in ('warning', 'danger') and 'Trop-perçu' not in m], (id_ligne, messages)
        assert _ligne(db_test, id_ligne)[1] == suggestion['id_transaction']
        _copier(photo, db_test)

@pytest.mark.parametrize('cas', ['w1', 'w2', 'w4', 'w8'])
def test_w10_la_repartition_montree_est_celle_ecrite(app_test, db_test, cas):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,) if cas == 'w4' else (OCT, NOV, DEC))
    id_transaction = idf(OCT)
    if cas == 'w2':
        _payer(app_test, idf(OCT), MOIS_DU, '2026-10-05')
        _payer(app_test, idf(NOV), 100000, '2026-11-05')
        _banque(db_test, 'L', '2026-12-02', 70000)
        id_transaction = idf(NOV)
    elif cas == 'w4':
        _banque(db_test, 'L0', '2026-10-06', 70000)
        _rapprocher(app_test, 'L0', idf(OCT))
        _banque(db_test, 'L', '2026-10-16', 100000)
    else:
        _banque(db_test, 'L', '2026-10-10', 3 * MOIS_DU if cas == 'w1' else 200000)
    montre = dict(_repartition(_apercu(app_test, 'L', id_transaction)))
    avant = _imputes()
    _rapprocher(app_test, 'L', id_transaction)
    apres = _imputes()
    assert montre == {mois: apres[mois] - avant[mois] for mois in apres if apres[mois] != avant[mois]}

def test_w11_un_autre_locataire_attend_le_meme_montant(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _bien(db_test, 'BIEN-BT2', SOC)
    _locataire(db_test, 'LOC-BT2', 'BIEN-BT2')
    _loyer(db_test, OCT, 'LOC-BT2')
    _banque(db_test, 'W11', '2026-10-10', MOIS_DU)
    apercu = _apercu(app_test, 'W11', idf(OCT))
    assert apercu['alerte'] == 'Locataire LOC-BT2 attend aussi 1 700,00 € pour octobre 2026. Vérifiez le libellé du virement.'
    _rapprocher(app_test, 'W11', idf(OCT))
    assert _ligne(db_test, 'W11')[1] == idf(OCT)

def test_w11_le_meme_locataire_sur_deux_mois_ne_declenche_pas_l_alerte(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT, NOV))
    _banque(db_test, 'W11b', '2026-11-10', MOIS_DU)
    apercu = _apercu(app_test, 'W11b', idf(OCT))
    assert apercu['mode'] == 'ajoute' and not apercu['alerte']

def test_w12_annuler_le_virement_du_trimestre_rend_les_trois_mois_dus(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _banque(db_test, 'W12', '2026-10-10', 3 * MOIS_DU)
    _rapprocher(app_test, 'W12', idf(OCT))
    messages = _derapprocher(app_test, idf(OCT))
    assert [c for c, _ in messages] == ['success'] and 'lignes de banque' not in messages[0][1]
    assert _ligne(db_test, 'W12') == ('Non rapproché', None, None) and _paiements(db_test) == []
    restes, _ = _restes()
    assert restes == {OCT: MOIS_DU, NOV: MOIS_DU, DEC: MOIS_DU} and _rapproche(db_test, idf(OCT)) == 0
    _rapprocher(app_test, 'W12', idf(OCT))
    assert _paiements(db_test) == [(idf(OCT), 3 * MOIS_DU, '2026-10-10')]

def test_w12_annuler_libere_les_deux_lignes_et_retire_leurs_paiements(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _banque(db_test, 'W12a', '2026-10-06', 70000)
    _banque(db_test, 'W12b', '2026-10-16', 100000)
    _rapprocher(app_test, 'W12a', idf(OCT))
    _rapprocher(app_test, 'W12b', idf(OCT))
    messages = _derapprocher(app_test, idf(OCT))
    assert 'Les 2 lignes de banque de ce loyer sont de nouveau à rapprocher.' in messages[0][1]
    assert _ligne(db_test, 'W12a') == ('Non rapproché', None, None) == _ligne(db_test, 'W12b')
    assert _paiements(db_test) == [] and _rapproche(db_test, idf(OCT)) == 0

def test_w12_annuler_garde_les_paiements_saisis_a_la_main(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _payer(app_test, idf(OCT), 70000, '2026-10-05')
    _payer(app_test, idf(OCT), 100000, '2026-10-15')
    _banque(db_test, 'W12a', '2026-10-06', 70000)
    _banque(db_test, 'W12b', '2026-10-16', 100000)
    _rapprocher(app_test, 'W12a', idf(OCT))
    _rapprocher(app_test, 'W12b', idf(OCT))
    avant = _paiements(db_test)
    _derapprocher(app_test, idf(OCT))
    assert _paiements(db_test) == avant and len(avant) == 2
    assert _ligne(db_test, 'W12a') == ('Non rapproché', None, None) == _ligne(db_test, 'W12b')
    _rapprocher(app_test, 'W12a', idf(OCT))
    assert _ligne(db_test, 'W12a')[1] == idf(OCT) and _paiements(db_test) == avant

def test_w13_une_panne_du_recalage_n_ecrit_rien(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.loyers as loyers
    _semis(db_test)
    _banque(db_test, 'W13', '2026-10-10', 3 * MOIS_DU)
    avant = _photo(db_test)

    def _panne(*args, **kwargs):
        raise sqlite3.OperationalError('Panne fictive du recalage')

    monkeypatch.setattr(loyers, 'recaler_chaine_locataire', _panne)
    assert 'abandonnée' in _refus(app_test, 'W13', idf(OCT))
    assert _photo(db_test) == avant

def test_w13_une_panne_du_journal_du_rattachement_n_ecrit_rien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _payer(app_test, idf(OCT), MOIS_DU, '2026-10-05')
    _banque(db_test, 'W13r', '2026-10-06', MOIS_DU)
    _sql(db_test, "CREATE TRIGGER panne_journal_rattachement BEFORE INSERT ON journal_audit "
                  "WHEN NEW.type_action = 'ligne_rattachee' BEGIN SELECT RAISE(ABORT, 'panne fictive'); END")
    avant = _photo(db_test)
    assert 'abandonnée' in _refus(app_test, 'W13r', idf(OCT))
    assert _photo(db_test) == avant

@pytest.mark.parametrize('cas', ['archive', 'societe', 'avant_reprise', 'date_illisible', 'date_future', 'ligne_liee'])
def test_w14_les_refus_d_avant_gardent_leur_texte(app_test, db_test, cas):
    """Documentation retirée de la version publique."""
    from db.point_de_reprise import message_paiement
    _semis(db_test)
    jour, societe = '2026-10-10', SOC
    if cas == 'date_illisible':
        jour = '2026-10'
    elif cas == 'date_future':
        jour = date.fromordinal(date.today().toordinal() + 40).isoformat()
    elif cas == 'societe':
        societe = 'SOC-AUTRE'
        _societe(db_test, societe, 'LMNP', 0)
    _banque(db_test, 'W14', jour, MOIS_DU, societe)
    if cas == 'archive':
        _sql(db_test, "UPDATE flux_financiers SET archive = 1 WHERE id_transaction = ?", (idf(OCT),))
    elif cas == 'avant_reprise':
        _sql(db_test, "UPDATE locataires SET mois_reprise = ? WHERE id_locataire = ?", (NOV, LOC))
    elif cas == 'ligne_liee':
        _rapprocher(app_test, 'W14', idf(OCT))
    attendu = {
        'archive': "Ce loyer est archivé : aucun paiement ne peut y être marqué.",
        'societe': "Ligne bancaire et paiement de sociétés différentes — à décider.",
        'avant_reprise': _espaces(message_paiement(NOV)),
        'date_illisible': "Date d'opération de la ligne bancaire absente ou illisible",
        'date_future': f"La date d'encaissement ({jour[8:10]}/{jour[5:7]}/{jour[:4]}) ne peut pas être dans le futur.",
        'ligne_liee': "Ligne bancaire déjà rapprochée.",
    }[cas]
    avant = _photo(db_test)
    message = _refus(app_test, 'W14', idf(OCT))
    assert message.startswith(attendu) if cas == 'date_illisible' else message == attendu, message
    assert _photo(db_test) == avant

def test_w15_l_annulation_approchee_garde_le_loyer_rapproche_s_il_a_une_autre_ligne(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _banque(db_test, 'W15a', '2026-10-06', 70000)
    _banque(db_test, 'W15b', '2026-10-16', 100000)
    _rapprocher(app_test, 'W15a', idf(OCT))
    _rapprocher(app_test, 'W15b', idf(OCT))
    _sql(db_test, "UPDATE releve_bancaire SET statut = 'Rapproché (approx)' WHERE id_ligne = 'W15a'")
    reponse = app_test.post('/rapprochement/W15a/annuler', data={})
    assert reponse.status_code == 302
    assert _ligne(db_test, 'W15a') == ('Non rapproché', None, None)
    assert _rapproche(db_test, idf(OCT)) == 1 and _ligne(db_test, 'W15b')[1] == idf(OCT)

def test_w16_l_ecran_porte_l_apercu_et_n_assemble_aucune_valeur_en_html(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _sql(db_test, "UPDATE locataires SET identite_complete = '<b>x</b>' WHERE id_locataire = ?", (LOC,))
    _banque(db_test, 'W16', '2026-10-10', MOIS_DU)
    page = app_test.get('/rapprochement').get_data(as_text=True)
    assert BeautifulSoup(page, 'html.parser').select_one('#formMatcher #matcher_apercu') is not None
    assert '<b>x</b>' not in page
    (suggestion,) = _suggestions(app_test, 'W16')
    assert suggestion['locataire'] == '<b>x</b>' and json.dumps(suggestion)
    bloc = page[page.index('function blocApercu('):]
    bloc = bloc[:bloc.index('/* fin blocApercu */')]
    assert 'textContent' in bloc and 'innerHTML' not in bloc

def test_w16_le_recapitulatif_de_l_import_montre_le_meme_apercu(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.operations import enregistrer_rapport_import
    _semis(db_test)
    _banque(db_test, 'W16r', '2026-10-10', 3 * MOIS_DU)
    id_import = enregistrer_rapport_import(SOC, 1, 0, [], [], {'total': 0, 'details': []})
    _sql(db_test, "UPDATE releve_bancaire SET id_import = ? WHERE id_ligne = 'W16r'", (id_import,))
    page = app_test.get(f'/rapprochement/import/{id_import}').get_data(as_text=True)
    assert BeautifulSoup(page, 'html.parser').select_one('button.btn-suggestions[data-id="W16r"]') is not None
    assert page.count('function blocApercu(') == 1 == page.count('function eurosRapp(')
    carte = page[page.index('card.innerHTML ='):page.index('resultsDiv.appendChild(card)')]
    assert 'class="sugg-apercu"' in carte and "querySelector('.sugg-apercu').appendChild(blocApercu(s))" in carte

def _proposes_a_la_main(app):
    """Documentation retirée de la version publique."""
    page = app.get('/rapprochement').get_data(as_text=True)
    liste = page[page.index('const FLUX_DISPO = ['):]
    return re.findall(r'\bid:\s+"([^"]+)"', liste[:liste.index('];')])

def test_w17_un_loyer_rapproche_mais_pas_solde_reste_trouvable_a_la_main(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _banque(db_test, 'W17a', '2026-10-06', 70000)
    _banque(db_test, 'W17b', '2026-10-16', 34500)
    _banque(db_test, 'W17c', '2026-10-26', 65500)
    _sql(db_test, "UPDATE releve_bancaire SET libelle = 'VIR SANS NOM' WHERE id_ligne = 'W17b'")
    assert _proposes_a_la_main(app_test) == [idf(OCT)]
    _rapprocher(app_test, 'W17a', idf(OCT))
    assert _rapproche(db_test, idf(OCT)) == 1 and _suggestions(app_test, 'W17b') == []
    assert _proposes_a_la_main(app_test) == [idf(OCT)]
    _rapprocher(app_test, 'W17b', idf(OCT))
    assert _paiements(db_test) == [(idf(OCT), 70000, '2026-10-06'), (idf(OCT), 34500, '2026-10-16')]
    _rapprocher(app_test, 'W17c', idf(OCT))
    assert _restes()[0] == {OCT: 0} and _proposes_a_la_main(app_test) == []

JAN = '2027-01'

def _encaisse(db):
    return _sql(db, "SELECT COALESCE(SUM(total_encaisse_reel), 0) FROM flux_financiers WHERE id_locataire = ?", (LOC,))[0][0]

def _accepte(app, db, id_ligne, id_transaction, choix='', mode='ajoute', ancien=0):
    """Documentation retirée de la version publique."""
    montant = _sql(db, "SELECT montant FROM releve_bancaire WHERE id_ligne = ?", (id_ligne,))[0][0]
    avant = _encaisse(db)
    messages = _rapprocher(app, id_ligne, id_transaction, choix)
    assert _ligne(db, id_ligne)[1] == id_transaction, messages
    attendu = {'ajoute': avant + montant, 'rattache': avant, 'remplace': avant - ancien + montant}[mode]
    assert _encaisse(db) == attendu, messages
    return messages

def _refuse(app, db, id_ligne, id_transaction, choix=''):
    """Documentation retirée de la version publique."""
    avant = _photo(db)
    message = _refus(app, id_ligne, id_transaction, choix)
    assert _photo(db) == avant
    return message

def _marque_en_base(db, id_transaction, montant, jour):
    """Documentation retirée de la version publique."""
    _sql(db, "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, mode_paiement, "
             "reference_paiement, notes) VALUES (?, ?, ?, '', 'Marquer payé', '')", (id_transaction, jour, montant))
    _sql(db, "UPDATE flux_financiers SET total_encaisse_reel = total_encaisse_reel + ? WHERE id_transaction = ?",
         (montant, id_transaction))

def _semis_780(db, mois=(OCT,)):
    _societe(db, SOC, 'LMNP', 0)
    _bien(db, BIEN, SOC)
    _locataire(db, LOC, BIEN)
    for m in mois:
        _flux(db, LOC, m, loyer=78000, charges=0)

def _rien_a_devoir():
    return ("Locataire LOC-BT ne doit plus rien sur les loyers enregistrés. Si ce virement est déjà saisi, son montant ou "
            "sa date diffère de la banque : corrigez-le dans « Détail paiements », puis recommencez. Rien n'a été modifié.")

R4 = ("Ce virement peut être le paiement déjà saisi, ou un autre paiement. Dites lequel, puis recommencez. Rien n'a été "
      "modifié.")
R5 = ("Ce choix n'est plus possible : les paiements de ce loyer ont changé. Cliquez de nouveau sur le loyer. Rien n'a été "
      "modifié.")
R7 = "Cette ligne n'est pas un paiement reçu : elle ne se rapproche qu'à un loyer du même mois. Rien n'a été modifié."
A3 = ("Un paiement de 1 700,00 € est déjà saisi le 03/11/2026 sur octobre 2026. Si c'est le même, choisissez plutôt ce "
      "loyer.")

def test_x1_un_loyer_paye_en_retard_est_propose_avant_l_ajout(app_test, db_test, tmp_path):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT, NOV))
    _payer(app_test, idf(OCT), MOIS_DU, '2026-11-03')
    _banque(db_test, 'X1', '2026-11-04', MOIS_DU)
    saisi, autre = _suggestions(app_test, 'X1')
    assert (saisi['choix'], saisi['mode'], saisi['id_transaction']) == ('deja_saisi', 'rattache', idf(OCT))
    assert (autre['choix'], autre['mode'], autre['id_transaction']) == ('autre', 'ajoute', idf(NOV))
    assert saisi['paiements_saisis'] == [{'montant': MOIS_DU, 'date': '2026-11-03', 'mode': 'Espèces'}]
    assert autre['alerte'] == A3
    assert _apercu(app_test, 'X1', idf(NOV))['alerte'] == A3
    photo = str(tmp_path / 'x1.db')
    _copier(db_test, photo)
    _accepte(app_test, db_test, 'X1', idf(OCT), 'deja_saisi', 'rattache')
    _copier(photo, db_test)
    _accepte(app_test, db_test, 'X1', idf(NOV), 'autre')

def test_x2_le_selecteur_garde_un_loyer_solde_qui_porte_un_paiement_libre(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _payer(app_test, idf(OCT), 70000, '2026-10-05')
    _payer(app_test, idf(OCT), 100000, '2026-10-15')
    _banque(db_test, 'X2a', '2026-10-06', 70000)
    _banque(db_test, 'X2b', '2026-10-16', 100000)
    _accepte(app_test, db_test, 'X2a', idf(OCT), mode='rattache')
    assert _proposes_a_la_main(app_test) == [idf(OCT)]
    _accepte(app_test, db_test, 'X2b', idf(OCT), mode='rattache')
    assert _proposes_a_la_main(app_test) == []

def _semis_moities(app, db):
    _semis(db, (OCT,))
    _payer(app, idf(OCT), 85000, '2026-10-12')
    _banque(db, 'X3', '2026-10-20', 85000)

def test_x3_deux_moities_egales_le_logiciel_demande(app_test, db_test, tmp_path):
    """Documentation retirée de la version publique."""
    _semis_moities(app_test, db_test)
    objet = _propositions(app_test, 'X3', idf(OCT))
    assert [p['choix'] for p in objet['propositions']] == ['deja_saisi', 'autre']
    assert objet['propositions'][0]['paiements_saisis'] == [{'montant': 85000, 'date': '2026-10-12', 'mode': 'Espèces'}]
    assert not objet['propositions'][1]['alerte']
    assert [s['choix'] for s in _suggestions(app_test, 'X3')] == ['deja_saisi', 'autre']
    assert _refuse(app_test, db_test, 'X3', idf(OCT)) == R4
    photo = str(tmp_path / 'x3.db')
    _copier(db_test, photo)
    _accepte(app_test, db_test, 'X3', idf(OCT), 'deja_saisi', 'rattache')
    _copier(photo, db_test)
    _accepte(app_test, db_test, 'X3', idf(OCT), 'autre')

def test_x4_un_choix_perime_ou_invente_est_refuse(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis_moities(app_test, db_test)
    _accepte(app_test, db_test, 'X3', idf(OCT), 'deja_saisi', 'rattache')
    _banque(db_test, 'X4', '2026-10-21', 85000)
    assert _refuse(app_test, db_test, 'X4', idf(OCT), 'deja_saisi') == R5
    assert _refuse(app_test, db_test, 'X4', idf(OCT), 'invente') == R5

def _semis_trimestre_confirme(app, db, cas):
    _semis(db)
    for mois in (OCT, NOV, DEC):
        if cas == 'marques':
            _marque_en_base(db, idf(mois), MOIS_DU, '2026-10-08')
        else:
            _payer(app, idf(mois), MOIS_DU, '2026-10-08')
    _banque(db, 'X5', '2026-10-10', 3 * MOIS_DU)
    _accepte(app, db, 'X5', idf(OCT), mode='rattache')

@pytest.mark.parametrize('cas', ['saisis', 'marques', 'journal_purge'])
def test_x5_un_paiement_confirme_ne_ressert_pas(app_test, db_test, cas):
    """Documentation retirée de la version publique."""
    _semis_trimestre_confirme(app_test, db_test, cas)
    ((description, apres),) = _sql(db_test, "SELECT description, detail_apres FROM journal_audit "
                                            "WHERE type_action = 'ligne_rattachee'")
    ids = [str(r[0]) for r in _sql(db_test, "SELECT id FROM flux_paiements_details ORDER BY id")]
    assert apres.endswith('paiements=' + ','.join(ids)), apres
    for mois in ('octobre 2026', 'novembre 2026', 'décembre 2026'):
        assert f'{mois} 1 700,00 €' in _espaces(description), description
    if cas == 'journal_purge':
        _sql(db_test, "DELETE FROM journal_audit WHERE type_action = 'ligne_rattachee'")
    _banque(db_test, 'X5b', '2026-10-20', MOIS_DU)
    assert _suggestions(app_test, 'X5b') == []
    assert _refuse(app_test, db_test, 'X5b', idf(NOV)) == _rien_a_devoir()
    assert _refuse(app_test, db_test, 'X5b', idf(DEC)) == _rien_a_devoir()
    _derapprocher(app_test, idf(OCT))
    mode = 'remplace' if cas == 'marques' else 'rattache'
    assert _apercu(app_test, 'X5b', idf(NOV))['mode'] == mode
    _accepte(app_test, db_test, 'X5b', idf(NOV), mode=mode, ancien=MOIS_DU)

@pytest.mark.parametrize('avec_ligne', [True, False], ids=['confirme', 'temoin'])
def test_x6_le_rapprochement_automatique_ne_reprend_pas_un_paiement_confirme(app_test, db_test, avec_ligne):
    """Documentation retirée de la version publique."""
    from db.operations import tenter_rapprochement_auto
    _semis(db_test)
    for mois in (OCT, NOV, DEC):
        _payer(app_test, idf(mois), MOIS_DU, '2026-10-28', mode='Virement')
    if avec_ligne:
        _banque(db_test, 'X5', '2026-10-30', 3 * MOIS_DU)
        _accepte(app_test, db_test, 'X5', idf(OCT), mode='rattache')
    _banque(db_test, 'X6', '2026-11-05', MOIS_DU)
    with get_db_context(commit=True) as conn:
        rapport = tenter_rapprochement_auto(conn, SOC)
    remarques = [_espaces(r['remarque']) for r in rapport['lignes_paiement_echoue']]
    if avec_ligne:
        assert _ligne(db_test, 'X6')[0] == 'Non rapproché'
        assert remarques == ["Ligne bancaire du 05/11/2026 (1 700,00 €) NON rapprochée : un paiement de ce loyer est déjà "
                             "confirmé par une autre ligne de banque. Rapprochez-la à la main."]
    else:
        assert _ligne(db_test, 'X6')[1] == idf(NOV) and remarques == []

def test_x7_un_marquer_paye_de_decembre_n_est_pas_remplace_par_un_virement_de_janvier(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _jour_simule(monkeypatch, '2027-01-20')
    _semis(db_test, (DEC,))
    _marque_en_base(db_test, idf(DEC), MOIS_DU, '2026-12-05')
    _banque(db_test, 'X7', '2027-01-05', MOIS_DU)
    assert _refuse(app_test, db_test, 'X7', idf(DEC)) == (
        "Un paiement de 1 700,00 € est déjà saisi le 05/12/2026 et la banque montre 1 700,00 € le 05/01/2027. Si c'est le "
        "même, deux cas. Un chèque ou des espèces reçus en 2026 : laissez la ligne telle quelle, la recette reste en 2026. "
        "Un virement : mettez-le au 05/01/2027 dans « Détail paiements » du loyer de décembre 2026 (la recette passera de 2026 à "
        "2027), puis recommencez. Si c'est un autre paiement, créez d'abord le loyer qu'il paie, puis recommencez. Rien n'a été "
        "modifié.")
    assert _suggestions(app_test, 'X7') == []
    _loyer(db_test, JAN)
    (suggestion,) = _suggestions(app_test, 'X7')
    assert (suggestion['choix'], suggestion['id_transaction']) == ('autre', idf(JAN))
    assert suggestion['alerte'] == ("Un paiement de 1 700,00 € est déjà saisi le 05/12/2026 sur décembre 2026. Si c'est le "
                                    "même, ne l'ajoutez pas ici. Un chèque ou des espèces reçus en 2026 : laissez la ligne "
                                    "telle quelle, la recette reste en 2026. Un virement : corrigez d'abord sa date dans « Détail "
                                    "paiements ».")
    _accepte(app_test, db_test, 'X7', idf(JAN), 'autre')
    assert (idf(DEC), MOIS_DU, '2026-12-05') in _paiements(db_test)

@pytest.mark.parametrize('jour_banque, remplace', [('2026-11-01', True), ('2026-11-02', False)], ids=['31_jours', '32_jours'])
def test_x8_le_remplacement_de_marquer_paye_exige_31_jours_au_plus(app_test, db_test, jour_banque, remplace):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _marque_en_base(db_test, idf(OCT), MOIS_DU, '2026-10-01')
    _banque(db_test, 'X8', jour_banque, MOIS_DU)
    if remplace:
        assert _apercu(app_test, 'X8', idf(OCT))['mode'] == 'remplace'
        _accepte(app_test, db_test, 'X8', idf(OCT), mode='remplace', ancien=MOIS_DU)
    else:
        assert _refuse(app_test, db_test, 'X8', idf(OCT)) == _rien_a_devoir()

def test_x9_au_passage_d_annee_le_reste_du_se_paie_avec_un_avertissement(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _jour_simule(monkeypatch, '2027-01-20')
    _semis(db_test, (DEC,))
    _saisi_en_base(db_test, idf(DEC), 85000, '2026-12-28')
    _banque(db_test, 'X9', '2027-01-05', 85000)
    apercu = _apercu(app_test, 'X9', idf(DEC))
    assert apercu['choix'] == 'autre'
    assert apercu['alerte'] == ("Un paiement de 850,00 € est déjà saisi le 28/12/2026 sur décembre 2026. Si c'est le même, "
                                "ne l'ajoutez pas ici. Un chèque ou des espèces reçus en 2026 : laissez la ligne telle quelle, la "
                                "recette reste en 2026. Un virement : corrigez d'abord sa date dans « Détail paiements ».")
    _accepte(app_test, db_test, 'X9', idf(DEC), 'autre')
    assert _restes()[0] == {DEC: 0}

def test_x10_rien_ne_s_ajoute_a_un_compte_solde_par_un_autre_mois(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _saisi_en_base(db_test, idf(DEC), 3 * MOIS_DU, '2026-10-05')
    _banque(db_test, 'X10', '2026-10-10', MOIS_DU)
    assert _refuse(app_test, db_test, 'X10', idf(OCT)) == _rien_a_devoir()

def test_x10_un_avoir_ne_apres_le_virement_ne_le_bloque_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _saisi_en_base(db_test, idf(NOV), MOIS_DU, '2026-10-05')
    _saisi_en_base(db_test, idf(DEC), MOIS_DU, '2026-10-05')
    _flux(db_test, LOC, JAN, loyer=0, charges=-20000)
    _banque(db_test, 'X10a', '2026-10-10', MOIS_DU)
    objet = _propositions(app_test, 'X10a', idf(OCT))
    (proposition,) = objet['propositions']
    assert proposition['trop_percu'] == 20000
    _accepte(app_test, db_test, 'X10a', idf(OCT), 'autre')

def test_x11_le_trop_percu_est_montre(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis_780(db_test)
    _marque_en_base(db_test, idf(OCT), 78000, '2026-10-05')
    _banque(db_test, 'X11', '2026-10-10', 80150)
    apercu = _apercu(app_test, 'X11', idf(OCT))
    assert apercu['trop_percu'] == 2150
    assert sum(r['montant'] for r in apercu['repartition']) + apercu['trop_percu'] == 80150
    page = app_test.get('/rapprochement').get_data(as_text=True)
    bloc = page[page.index('function blocApercu('):]
    bloc = bloc[:bloc.index('/* fin blocApercu */')]
    assert "'Trop-perçu : '" in bloc and "else if (!(p.trop_percu > 0)) ligne('Tout est soldé'" in bloc
    _accepte(app_test, db_test, 'X11', idf(OCT), mode='remplace', ancien=78000)

def _r6(mois, sinon=''):
    return ("Ce virement de 5 100,00 € dépasse ce que Locataire LOC-BT doit, et d'autres mois sont déjà notés payés "
            f"({mois}). S'il paie aussi ces mois, supprimez leurs paiements dans « Détail paiements », puis recommencez. "
            f"{sinon}Rien n'a été modifié.")

def test_x12_trois_mois_marques_payes_et_un_virement_du_trimestre(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    for mois, jour in ((OCT, '2026-10-05'), (NOV, '2026-11-05'), (DEC, '2026-12-05')):
        _marque_en_base(db_test, idf(mois), MOIS_DU, jour)
    _banque(db_test, 'X12', '2026-10-10', 3 * MOIS_DU)
    sinon = "Sinon, corrigez d'abord le montant du paiement d'octobre 2026. "
    assert _refuse(app_test, db_test, 'X12', idf(OCT)) == _r6('novembre 2026, décembre 2026', sinon)
    for mois in (NOV, DEC):
        ((id_detail,),) = _sql(db_test, "SELECT id FROM flux_paiements_details WHERE id_transaction = ?", (idf(mois),))
        reponse = app_test.post(f'/flux/{idf(mois)}/paiement/{id_detail}/supprimer', data={})
        assert reponse.status_code == 302
        _flashes(app_test)
    _accepte(app_test, db_test, 'X12', idf(OCT), mode='remplace', ancien=MOIS_DU)
    assert _encaisse(db_test) == 3 * MOIS_DU

def test_x12_octobre_du_et_deux_mois_marques_payes(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    for mois, jour in ((NOV, '2026-11-05'), (DEC, '2026-12-05')):
        _marque_en_base(db_test, idf(mois), MOIS_DU, jour)
    _banque(db_test, 'X12b', '2026-10-10', 3 * MOIS_DU)
    assert _refuse(app_test, db_test, 'X12b', idf(OCT)) == _r6('novembre 2026, décembre 2026')

def test_x13_un_vrai_trop_percu_est_accepte(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis_780(db_test, ('2026-09', OCT))
    _marque_en_base(db_test, idf('2026-09'), 78000, '2026-09-05')
    _marque_en_base(db_test, idf(OCT), 78000, '2026-10-05')
    _banque(db_test, 'X13', '2026-10-10', 80150)
    _accepte(app_test, db_test, 'X13', idf(OCT), mode='remplace', ancien=78000)

def test_x14_un_rejet_ne_se_rapproche_qu_au_meme_mois(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _banque(db_test, 'X14', '2026-12-10', -MOIS_DU)
    assert _suggestions(app_test, 'X14') == []
    assert _refuse(app_test, db_test, 'X14', idf(OCT)) == R7
    assert _apercu(app_test, 'X14', idf(DEC))['mode'] == 'sans_paiement'
    _rapprocher(app_test, 'X14', idf(DEC))
    assert _ligne(db_test, 'X14')[1] == idf(DEC) and _paiements(db_test) == []

def test_x15_les_deux_ecrans_demandent_et_envoient_le_choix(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.operations import enregistrer_rapport_import
    _semis(db_test, (OCT,))
    _banque(db_test, 'X15', '2026-10-10', MOIS_DU)
    id_import = enregistrer_rapport_import(SOC, 1, 0, [], [], {'total': 0, 'details': []})
    _sql(db_test, "UPDATE releve_bancaire SET id_import = ? WHERE id_ligne = 'X15'", (id_import,))
    ecran = app_test.get('/rapprochement').get_data(as_text=True)
    recap = app_test.get(f'/rapprochement/import/{id_import}').get_data(as_text=True)
    for page in (ecran, recap):
        assert "C'est ce paiement" in page and "C'est un autre paiement" in page
        assert "champChoix.name = 'choix'" in page
    assert BeautifulSoup(ecran, 'html.parser').select_one(
        '#formMatcher input#matcher_choix[type=hidden][name=choix]') is not None

def test_x16_un_virement_d_avant_la_reprise_ne_s_ajoute_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT, NOV))
    _sql(db_test, "UPDATE locataires SET mois_reprise = ? WHERE id_locataire = ?", (OCT, LOC))
    _banque(db_test, 'X16', '2026-09-30', MOIS_DU)
    attendu = ("Ce virement du 30/09/2026 est antérieur au point de reprise de Locataire LOC-BT (01/10/2026) : le solde du "
               "compte de sa fiche le comprend déjà. S'il n'y est pas, corrigez ce solde. Rien n'a été modifié.")
    assert _suggestions(app_test, 'X16') == []
    assert _refuse(app_test, db_test, 'X16', idf(OCT)) == attendu
    _banque(db_test, 'X16b', '2026-10-01', MOIS_DU)
    _accepte(app_test, db_test, 'X16b', idf(OCT), 'autre')

def test_x16_un_virement_d_avant_la_reprise_confirme_un_paiement_saisi(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT, NOV))
    _sql(db_test, "UPDATE locataires SET mois_reprise = ? WHERE id_locataire = ?", (OCT, LOC))
    _payer(app_test, idf(OCT), MOIS_DU, '2026-10-02')
    _banque(db_test, 'X16c', '2026-09-30', MOIS_DU)
    assert _apercu(app_test, 'X16c', idf(OCT))['mode'] == 'rattache'
    _accepte(app_test, db_test, 'X16c', idf(OCT), mode='rattache')

@pytest.mark.parametrize('montant', [MOIS_DU, -MOIS_DU], ids=['credit', 'rejet'])
def test_x17_un_loyer_sans_mois_ne_se_rapproche_pas(app_test, db_test, montant):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _sql(db_test, "UPDATE flux_financiers SET mois_facturation = '' WHERE id_transaction = ?", (idf(OCT),))
    _banque(db_test, 'X17', '2026-10-10' if montant > 0 else '', montant)
    assert _suggestions(app_test, 'X17') == []
    assert _refuse(app_test, db_test, 'X17', idf(OCT)) == (
        "Ce loyer n'a pas de mois : donnez-lui son mois dans « Modifier », puis recommencez. Rien n'a été modifié.")

def test_x18_une_ligne_negative_sans_date_est_refusee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _banque(db_test, 'X18', '', -MOIS_DU)
    assert _suggestions(app_test, 'X18') == []
    assert _refuse(app_test, db_test, 'X18', idf(OCT)) == R7

def _importer(app, db):
    """Documentation retirée de la version publique."""
    from db.operations import tenter_rapprochement_auto
    with get_db_context(commit=True) as conn:
        rapport = tenter_rapprochement_auto(conn, SOC)
    return [_espaces(r['remarque']) for r in rapport['lignes_paiement_echoue']]

def _non_rapprochee(date_fr, montant, suite):
    return [f"Ligne bancaire du {date_fr} ({montant} €) NON rapprochée : {suite}. Rapprochez-la à la main."]

@pytest.mark.parametrize('saisis, suite', [
    ([(MOIS_DU, '2026-11-03')], 'un paiement de ce montant est déjà saisi le 03/11/2026 sur octobre 2026'),
    ([(100000, '2026-11-03'), (70000, '2026-11-03')], 'des paiements pour ce montant sont déjà saisis sur octobre 2026'),
    ([(MOIS_DU, '2026-10-02')], None),
], ids=['un_paiement', 'deux_paiements', 'temoin_33_jours'])
def test_x19_l_import_ne_cree_pas_un_paiement_deja_saisi_sur_un_autre_mois(app_test, db_test, saisis, suite):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT, NOV))
    for montant, jour in saisis:
        _payer(app_test, idf(OCT), montant, jour)
    _banque(db_test, 'X19', '2026-11-04', MOIS_DU)
    avant = _paiements(db_test)
    remarques = _importer(app_test, db_test)
    if suite:
        assert remarques == _non_rapprochee('04/11/2026', '1 700,00', suite)
        assert _paiements(db_test) == avant and _ligne(db_test, 'X19')[0] == 'Non rapproché'
        assert _rapproche(db_test, idf(NOV)) == 0
    else:
        assert remarques == [] and _ligne(db_test, 'X19')[1] == idf(NOV)
        assert _paiements(db_test) == avant + [(idf(NOV), MOIS_DU, '2026-11-04')]

def test_x19_l_import_sans_paiement_saisi_cree_le_paiement(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (NOV,))
    _banque(db_test, 'X19', '2026-11-04', MOIS_DU)
    assert _importer(app_test, db_test) == []
    assert _paiements(db_test) == [(idf(NOV), MOIS_DU, '2026-11-04')]

def test_x19_l_import_s_arrete_aussi_au_passage_d_annee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (DEC, JAN))
    _saisi_en_base(db_test, idf(DEC), MOIS_DU, '2026-12-30')
    _banque(db_test, 'X19', '2027-01-04', MOIS_DU)
    avant = _paiements(db_test)
    assert _importer(app_test, db_test) == _non_rapprochee(
        '04/01/2027', '1 700,00', 'un paiement de ce montant est déjà saisi le 30/12/2026 sur décembre 2026')
    assert _paiements(db_test) == avant

def test_x19_l_import_ne_double_pas_un_paiement_partiel_du_meme_mois(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _payer(app_test, idf(OCT), 50000, '2026-10-05')
    _banque(db_test, 'X19', '2026-10-06', 50000)
    assert _importer(app_test, db_test) == _non_rapprochee(
        '06/10/2026', '500,00', 'un paiement de ce montant est déjà saisi le 05/10/2026 sur octobre 2026')
    assert _paiements(db_test) == [(idf(OCT), 50000, '2026-10-05')]

def test_x20_l_alerte_voit_un_virement_saisi_en_plusieurs_paiements(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT, NOV))
    _payer(app_test, idf(OCT), 100000, '2026-11-03')
    _payer(app_test, idf(OCT), 70000, '2026-11-03')
    _banque(db_test, 'X20', '2026-11-04', MOIS_DU)
    assert _apercu(app_test, 'X20', idf(NOV))['alerte'] == (
        "Des paiements pour 1 700,00 € sont déjà saisis sur octobre 2026. Si c'est le même, choisissez plutôt ce loyer.")

def test_x20_l_alerte_voit_un_trimestre_saisi_mois_par_mois(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT, NOV, DEC, JAN, '2027-02', '2027-03'))
    for mois in (OCT, NOV, DEC):
        _payer(app_test, idf(mois), MOIS_DU, '2026-10-08')
    _banque(db_test, 'X20t', '2026-10-10', 3 * MOIS_DU)
    assert _apercu(app_test, 'X20t', idf(JAN))['alerte'] == (
        "Des paiements pour 5 100,00 € sont déjà saisis sur octobre 2026, novembre 2026, décembre 2026. Si c'est le même, "
        "choisissez plutôt le loyer d'octobre 2026.")

def test_x21_un_paiement_confirme_supprime_puis_ressaisi_reste_pris(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis_trimestre_confirme(app_test, db_test, 'saisis')
    ((id_detail,),) = _sql(db_test, "SELECT id FROM flux_paiements_details WHERE id_transaction = ?", (idf(NOV),))
    assert app_test.post(f'/flux/{idf(NOV)}/paiement/{id_detail}/supprimer', data={}).status_code == 302
    _flashes(app_test)
    _payer(app_test, idf(NOV), MOIS_DU, '2026-10-08')
    ((nouveau,),) = _sql(db_test, "SELECT id FROM flux_paiements_details WHERE id_transaction = ?", (idf(NOV),))
    assert nouveau != id_detail, 'prémisse : le paiement ressaisi a un nouvel identifiant'
    _banque(db_test, 'X21', '2026-10-20', MOIS_DU)
    assert _suggestions(app_test, 'X21') == []
    assert _refuse(app_test, db_test, 'X21', idf(NOV)) == _rien_a_devoir()

def test_x22_un_avoir_futur_plus_grand_que_le_reste_ne_bloque_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, (OCT,))
    _payer(app_test, idf(OCT), 155000, '2026-10-05')
    _flux(db_test, LOC, JAN, loyer=0, charges=-20000)
    _banque(db_test, 'X22', '2026-10-10', 15000)
    apercu = _apercu(app_test, 'X22', idf(OCT))
    assert apercu['mode'] == 'ajoute' and sum(r['montant'] for r in apercu['repartition']) + apercu['trop_percu'] == 15000
    _accepte(app_test, db_test, 'X22', idf(OCT), 'autre')
