"""Documentation retirée de la version publique."""
import html
import re
import sqlite3
from datetime import date

import pytest

from db.loyer_du_bail import appliquer_renouvellements_echus
from db.loyers import generer_flux_mensuels, get_locataire_pour_avis, preavis_non_appeles, preview_flux_mensuels
from services.refus_metier import RefusMetier

JUIN, JUILLET, AOUT = '2027-06', '2027-07', '2027-08'
AVANT, APRES = 95000, 102000
RAISON_ZERO = 'le loyer est illisible ou nul. Corrigez le loyer de ce bail.'

def _executer(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    conn.execute(sql, params)
    conn.commit()
    conn.close()

def _lire(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(sql, params).fetchone()
    finally:
        conn.close()

def _locataire(db_path, suffixe, *, statut='Actif', fin='2027-06-30', tacite=1):
    ident = f'loc_{suffixe}'
    _executer(db_path, "INSERT INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
              (f'soc_{suffixe}', f'SCI {suffixe}'))
    _executer(db_path,
              "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2,"
              " statut_bien, archive, gestion_deleguee, zone_tendue)"
              " VALUES (?, ?, ?, 'Appartement', 'Vide', 42.0, 'Occupe', 0, 0, 0)",
              (f'bien_{suffixe}', f'soc_{suffixe}', f'{suffixe} rue du Test'))
    _executer(db_path,
              "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, email_contact, date_entree_bail,"
              " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, archive, renouvellement_tacite,"
              " depot_garantie) VALUES (?, ?, ?, ?, '2025-01-01', ?, ?, 85000, 10000, 0, ?, 85000)",
              (ident, f'bien_{suffixe}', f'Fictif {suffixe}', f'{suffixe}@example.test', fin, statut, tacite))
    return ident

def _renouvellement(db_path, ident, *, debut='2027-07-01', loyer=90000, charges=12000, fin='2030-06-30'):
    _executer(db_path,
              "INSERT INTO baux (id_locataire, version, type_bail, statut, date_generation, date_debut, date_fin,"
              " loyer_hc_bail, charges_bail) VALUES (?, 2, 'Renouvellement', 'Signé', '2027-04-01', ?, ?, ?, ?)",
              (ident, debut, fin, loyer, charges))

def _aujourdhui(monkeypatch, jour):
    """Documentation retirée de la version publique."""
    import db.loyer_du_bail as module

    class _Date(date):
        @classmethod
        def today(cls):
            return jour

    monkeypatch.setattr(module, 'date', _Date)

def _ecrire_la_fiche(db_path, jour=date(2027, 8, 1)):
    conn = sqlite3.connect(db_path)
    assert len(appliquer_renouvellements_echus(conn, jour)) == 1
    conn.commit()
    conn.close()

def _fiche(db_path, ident):
    return _lire(db_path, "SELECT loyer_hc_bail, charges_bail, date_expiration_bail FROM locataires"
                          " WHERE id_locataire = ?", (ident,))

def _nb_historique(db_path, ident):
    return _lire(db_path, "SELECT COUNT(*) FROM historique_revisions WHERE id_locataire = ?", (ident,))[0]

def _appele(db_path, ident, mois):
    """Documentation retirée de la version publique."""
    ligne = _lire(db_path, "SELECT loyer_hc_appele, charges_appelees FROM flux_financiers"
                           " WHERE id_locataire = ? AND mois_facturation = ?", (ident, mois))
    return None if ligne is None else ligne[0] + ligne[1]

def _apercu(mois):
    return {l['id_locataire']: l for l in preview_flux_mensuels(mois)[0]}

def _avis(ident, mois):
    from routes.locatif.avis import _calculer_montants_avis
    return _calculer_montants_avis(get_locataire_pour_avis(ident), mois)

def _texte(reponse):
    return re.sub(r'\s+', ' ', html.unescape(reponse.get_data(as_text=True)))

@pytest.mark.parametrize('debut, mois_avant, mois_apres', [('2027-07-01', JUIN, JUILLET), ('2027-07-15', JUILLET, AOUT)],
                         ids=['au_premier_du_mois', 'en_cours_de_mois'])
@pytest.mark.parametrize('ecrite', [False, True], ids=['fiche_pas_encore_ecrite', 'fiche_deja_ecrite'])
def test_t1_meme_montant_a_la_generation_a_l_apercu_et_a_l_avis(db_test, monkeypatch, debut, mois_avant, mois_apres,
                                                               ecrite):
    ident = _locataire(db_test, 'ren')
    _renouvellement(db_test, ident, debut=debut)
    _aujourdhui(monkeypatch, date(2027, 8, 1) if ecrite else date(2027, 5, 15))
    if ecrite:
        _ecrire_la_fiche(db_test)
    assert (_apercu(mois_avant)[ident]['total_affiche'], _apercu(mois_apres)[ident]['total_affiche']) == (AVANT, APRES)
    assert (_avis(ident, mois_avant)['total'], _avis(ident, mois_apres)['total']) == (AVANT, APRES)
    generer_flux_mensuels(mois_avant)
    generer_flux_mensuels(mois_apres)
    assert (_appele(db_test, ident, mois_avant), _appele(db_test, ident, mois_apres)) == (AVANT, APRES)

def test_t2_la_generation_ecrit_la_fiche_une_seule_fois(db_test, monkeypatch):
    ident = _locataire(db_test, 'ren')
    _renouvellement(db_test, ident)
    _aujourdhui(monkeypatch, date(2027, 7, 1))
    bilan = {}
    generer_flux_mensuels(JUILLET, bilan=bilan)
    assert _appele(db_test, ident, JUILLET) == APRES
    assert _fiche(db_test, ident) == (90000, 12000, '2030-06-30')
    assert [(r['id_locataire'], r['ancien_loyer'], r['nouveau_loyer']) for r in bilan['renouvellements']] == [
        (ident, 85000, 90000)]
    assert bilan['refus_bail'] == []
    encore = {}
    generer_flux_mensuels(JUILLET, bilan=encore)
    assert encore['renouvellements'] == [] and _nb_historique(db_test, ident) == 1

def test_t3_bail_renouvele_sans_reconduction_tacite_reste_appele(db_test, monkeypatch):
    ident = _locataire(db_test, 'ren', tacite=0)
    _renouvellement(db_test, ident)
    _aujourdhui(monkeypatch, date(2027, 5, 15))
    assert _apercu(JUILLET)[ident]['total_affiche'] == APRES
    montants = _avis(ident, JUILLET)
    assert (montants['total'], montants['refus']) == (APRES, None)
    generer_flux_mensuels(JUILLET)
    assert _appele(db_test, ident, JUILLET) == APRES

@pytest.mark.parametrize('loyer', [90000, 0], ids=['bail_du_mois_en_cours', 'loyer_illisible'])
def test_t4_en_preavis_nomme_selon_le_bail_du_mois(db_test, loyer):
    ident = _locataire(db_test, 'prea', statut='En préavis', tacite=0)
    _renouvellement(db_test, ident, loyer=loyer)
    preavis = preavis_non_appeles(JUILLET)
    assert preavis is not None and [l['id_locataire'] for l in preavis['locataires']] == [ident]

def test_t5_apercu_et_avis_n_ecrivent_rien(app_test, db_test, monkeypatch):
    ident = _locataire(db_test, 'ren')
    _renouvellement(db_test, ident)
    _aujourdhui(monkeypatch, date(2027, 8, 1))
    assert _apercu(JUILLET)[ident]['total_affiche'] == APRES
    assert app_test.get(f'/flux/generer?mois={JUILLET}').status_code == 200
    assert _avis(ident, JUILLET)['total'] == APRES
    assert app_test.get(f'/avis/{ident}?mois={JUILLET}').status_code == 200
    assert _fiche(db_test, ident) == (85000, 10000, '2027-06-30') and _nb_historique(db_test, ident) == 0

def _zero(db_path, **champs):
    ident = _locataire(db_path, 'zero', **champs)
    _renouvellement(db_path, ident, loyer=0)
    return ident

def test_t6_messages_de_la_generation(app_test, db_test, monkeypatch):
    ident = _locataire(db_test, 'ren')
    _renouvellement(db_test, ident)
    zero = _zero(db_test)
    voisin = _locataire(db_test, 'vois')
    _aujourdhui(monkeypatch, date(2027, 7, 1))
    page = _texte(app_test.post('/flux/generer', data={'mois': JUILLET}, follow_redirects=True))
    assert ('Nouveau loyer du bail renouvelé écrit sur la fiche : Fictif ren, 900,00 € au lieu de 850,00 € au '
            '01/07/2027.') in page
    assert '1 locataire(s) sans loyer créé.' in page and RAISON_ZERO in page
    assert _appele(db_test, zero, JUILLET) is None
    assert (_appele(db_test, ident, JUILLET), _appele(db_test, voisin, JUILLET)) == (APRES, AVANT)
    encore = _texte(app_test.post('/flux/generer', data={'mois': JUILLET}, follow_redirects=True))
    assert 'Nouveau loyer du bail renouvelé' not in encore and '1 locataire(s) sans loyer créé.' in encore

def test_t7_apercu_ligne_non_calculee_hors_des_comptes(app_test, db_test, monkeypatch):
    zero = _zero(db_test)
    _locataire(db_test, 'vois')
    _aujourdhui(monkeypatch, date(2027, 5, 15))
    ligne = _apercu(JUILLET)[zero]
    assert RAISON_ZERO in ligne['refus_bail'] and 'total_affiche' not in ligne
    page = _texte(app_test.get(f'/flux/generer?mois={JUILLET}'))
    rangee = [r for r in page.split('<tr') if 'Fictif zero' in r][0].split('</tr>')[0]
    assert 'Loyer non calculé' in rangee and RAISON_ZERO in rangee
    assert f'href="/locataires/{zero}/modifier"' in rangee
    assert '€' not in rangee and 'À créer' not in rangee and rangee.count('—') >= 3
    assert '1 flux à créer' in page and 'déjà existants' not in page
    total = page.split('Total à générer', 1)[1][:200]
    assert '950,00' in total and not re.search(r'1\s?900,00', total)

def test_t8_apercu_seul_un_bail_illisible(app_test, db_test):
    _zero(db_test)
    page = _texte(app_test.get(f'/flux/generer?mois={JUILLET}'))
    assert 'Aucun flux à créer pour ce mois.' in page and 'existent déjà' not in page

def test_t9_apercu_le_loyer_deja_cree_reste_comme_avant(app_test, db_test):
    zero = _zero(db_test)
    _executer(db_test,
              "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,"
              " charges_appelees, total_appele, total_encaisse_reel, statut_paiement, type_document, archive)"
              " VALUES (?, ?, ?, 90000, 12000, 102000, 0, 'En attente', 'Quittance', 0)",
              (f'Q-{JUILLET}-{zero}', JUILLET, zero))
    ligne = _apercu(JUILLET)[zero]
    assert ligne['refus_bail'] is None and ligne['flux_existant']
    page = _texte(app_test.get(f'/flux/generer?mois={JUILLET}'))
    assert 'Déjà existant' in page and 'Loyer non calculé' not in page

def test_t10_avis_refuse_avec_la_raison(app_test, db_test, monkeypatch):
    import routes.locatif.avis as avis
    zero = _zero(db_test)
    assert RAISON_ZERO in _avis(zero, JUILLET)['refus']
    ecran = _texte(app_test.get(f'/avis/{zero}?mois={JUILLET}'))
    assert RAISON_ZERO in ecran and '950,00' not in ecran
    assert app_test.get(f'/avis/{zero}/pdf?mois={JUILLET}').status_code == 409
    liste = _texte(app_test.get(f'/avis?mois={JUILLET}'))
    assert RAISON_ZERO in liste and 'data-avis-bloque="1"' in liste
    assert RAISON_ZERO in _texte(app_test.get(f'/avis/envoyer-mois?mois={JUILLET}'))
    monkeypatch.setattr(avis, 'get_parametres_smtp', lambda: {'smtp_host': 'h', 'smtp_user': 'u'})
    res = avis.envoyer_avis_email(zero, JUILLET, force=True)
    assert res['ok'] is False and RAISON_ZERO in res['erreur']
    _executer(db_test, "UPDATE locataires SET archive = 1 WHERE id_locataire = ?", (zero,))
    refus = _avis(zero, JUILLET)['refus']
    assert 'le dossier de ce locataire est archivé' in refus and RAISON_ZERO not in refus

def test_t11_montant_de_fiche_illisible_refuse_sans_erreur(db_test):
    ident = _locataire(db_test, 'txt')
    _renouvellement(db_test, ident)
    _executer(db_test, "UPDATE locataires SET loyer_hc_bail = 'abc' WHERE id_locataire = ?", (ident,))
    raison = 'un montant de loyer ou de charges est illisible'
    assert raison in _avis(ident, JUILLET)['refus']
    assert raison in _apercu(JUILLET)[ident]['refus_bail']
    bilan = {}
    assert generer_flux_mensuels(JUILLET, bilan=bilan)[0] == 0
    assert [r['id_locataire'] for r in bilan['refus_bail']] == [ident]
    assert raison in bilan['refus_bail'][0]['raison']

def test_t12_depot_de_garantie_la_raison_et_aucune_retenue(app_test, db_test):
    from db.operations import calculer_solde_tout_compte, get_retenues_dg_auto
    zero = _zero(db_test, fin='2027-07-15', tacite=0)
    with pytest.raises(RefusMetier):
        calculer_solde_tout_compte(zero, '2027-07-15')
    with pytest.raises(RefusMetier):
        get_retenues_dg_auto(zero)
    page = _texte(app_test.get(f'/dg/{zero}'))
    assert RAISON_ZERO in page and 'Retenues calculées automatiquement' not in page

@pytest.mark.parametrize('sortie, ecrite, attendu', [
    ('2027-07-15', False, (43548, 5806)),
    ('2027-06-15', True, (42500, 5000)),
], ids=['apres_la_date_d_effet', 'avant_fiche_deja_ecrite'])
def test_t13_solde_de_sortie_au_loyer_du_mois_de_sortie(db_test, sortie, ecrite, attendu):
    from db.operations import calculer_solde_tout_compte
    ident = _locataire(db_test, 'ren')
    _renouvellement(db_test, ident)
    if ecrite:
        _ecrire_la_fiche(db_test)
    prorata = calculer_solde_tout_compte(ident, sortie)['prorata']
    assert (prorata['loyer_prorata'], prorata['charges_prorata']) == attendu

def test_t14_sans_renouvellement_rien_ne_change(db_test):
    from db.operations import calculer_solde_tout_compte
    ident = _locataire(db_test, 'seul')
    assert _apercu(JUILLET)[ident]['total_affiche'] == AVANT
    assert _avis(ident, JUILLET)['total'] == AVANT
    bilan = {}
    generer_flux_mensuels(JUILLET, bilan=bilan)
    assert _appele(db_test, ident, JUILLET) == AVANT
    assert bilan == {'renouvellements': [], 'refus_bail': [], 'tva_non_calculee': [], 'fiches_refusees': []}
    prorata = calculer_solde_tout_compte(ident, '2027-06-15')['prorata']
    assert (prorata['loyer_prorata'], prorata['charges_prorata']) == (42500, 5000)

def _ligne_echeance(app_test, iso):
    """Documentation retirée de la version publique."""
    return re.sub(r'\s+', ' ', 'Échéance du bail : ' + str(app_test.application.jinja_env.filters['date_quittance'](iso)))

def _ecran_avis(app_test, ident, mois):
    return _texte(app_test.get(f'/avis/{ident}?mois={mois}'))

@pytest.mark.parametrize('cree', [False, True], ids=['loyer_pas_cree', 'loyer_cree'])
@pytest.mark.parametrize('ecrite', [False, True], ids=['fiche_pas_encore_ecrite', 'fiche_deja_ecrite'])
def test_t15_echeance_du_bail_du_mois_sur_l_avis(app_test, db_test, monkeypatch, ecrite, cree):
    ident = _locataire(db_test, 'ren')
    _renouvellement(db_test, ident)
    _aujourdhui(monkeypatch, date(2027, 8, 1) if ecrite else date(2027, 5, 15))
    if ecrite:
        _ecrire_la_fiche(db_test)
    if cree:
        generer_flux_mensuels(JUIN)
        generer_flux_mensuels(JUILLET)
    assert _ligne_echeance(app_test, '2027-06-30') in _ecran_avis(app_test, ident, JUIN)
    assert _ligne_echeance(app_test, '2030-06-30') in _ecran_avis(app_test, ident, JUILLET)

def test_t16_echeance_inchangee_puis_omise_si_le_bail_est_illisible(app_test, db_test):
    ident = _locataire(db_test, 'ren')
    generer_flux_mensuels(JUILLET)
    assert _ligne_echeance(app_test, '2027-06-30') in _ecran_avis(app_test, ident, JUILLET)
    _renouvellement(db_test, ident, loyer=0)
    reponse = app_test.get(f'/avis/{ident}?mois={JUILLET}')
    page = _texte(reponse)
    assert reponse.status_code == 200 and '950,00' in page and 'Entrée dans les lieux' in page
    assert 'Échéance du bail' not in page and RAISON_ZERO not in page

def test_t17_avis_du_trimestre_echeance_du_dernier_mois(db_test):
    from routes.locatif.avis import _contexte_avis_trimestre
    ident = _locataire(db_test, 'ren')
    _renouvellement(db_test, ident, debut='2027-08-01')
    donnees = {'mois3': [JUILLET, AOUT, '2027-09'],
               'premier': {'loyer': 0, 'charges': 0, 'charges_dans_base': 0, 'total_brut': 0, 'report': 0, 'encaisse': 0, 'remise': 0},
               'cases': {}, 'remise': 0, 'charges': 0, 'charges_taxees': None, 'doc_tva': None, 'lignes': [], 'loyer_ht': None, 'tva': None,
               'loyer_ttc': 0, 'provision_mois': None}
    contexte = _contexte_avis_trimestre(get_locataire_pour_avis(ident), ident, 2027, 3, donnees)
    assert contexte['fin_bail'] == '2030-06-30'

@pytest.mark.parametrize('fin_ancienne', ['2027-07-14', '2027-06-30'], ids=['fini_la_veille', 'fini_fin_juin'])
@pytest.mark.parametrize('ecrite', [False, True], ids=['fiche_pas_encore_ecrite', 'fiche_deja_ecrite'])
def test_t18_mois_a_cheval_sur_deux_baux_appele_en_entier(app_test, db_test, monkeypatch, ecrite, fin_ancienne):
    ident = _locataire(db_test, 'chev', fin=fin_ancienne, tacite=0)
    _renouvellement(db_test, ident, debut='2027-07-15')
    _aujourdhui(monkeypatch, date(2027, 8, 1) if ecrite else date(2027, 5, 15))
    if ecrite:
        _ecrire_la_fiche(db_test)
    ligne = _apercu(JUILLET)[ident]
    assert (ligne['total_affiche'], ligne['prorata']['appliquer']) == (AVANT, False)
    assert _apercu(AOUT)[ident]['total_affiche'] == APRES
    montants = _avis(ident, JUILLET)
    assert (montants['total'], montants['refus']) == (AVANT, None)
    assert _avis(ident, AOUT)['total'] == APRES
    assert _ligne_echeance(app_test, '2030-06-30') in _ecran_avis(app_test, ident, JUILLET)
    generer_flux_mensuels(JUILLET)
    generer_flux_mensuels(AOUT)
    assert (_appele(db_test, ident, JUILLET), _appele(db_test, ident, AOUT)) == (AVANT, APRES)

SEPTEMBRE = '2027-09'

def _quittance_du_trimestre(db_path, ident, mois=(JUILLET, AOUT, SEPTEMBRE)):
    """Documentation retirée de la version publique."""
    from db.loyers import get_quittance_trimestrielle
    for m in mois:
        generer_flux_mensuels(m)
        _executer(db_path, "UPDATE flux_financiers SET total_encaisse_reel = total_appele, date_encaissement = '2026-12-01'"
                           " WHERE mois_facturation = ?", (m,))
    return get_quittance_trimestrielle(ident, 2027, 3)

@pytest.mark.parametrize('fin, debut, paye', [('2027-07-31', '2027-08-01', AVANT + 2 * APRES),
                                              ('2027-08-14', '2027-08-15', 2 * AVANT + APRES)],
                         ids=['au_premier_du_mois', 'en_cours_de_mois'])
def test_t19_quittance_sans_mention_de_fin_apres_un_renouvellement(app_test, db_test, monkeypatch, fin, debut, paye):
    ident = _locataire(db_test, 'quit', fin=fin, tacite=0)
    _renouvellement(db_test, ident, debut=debut)
    _aujourdhui(monkeypatch, date(2027, 5, 15))
    loc, donnees = _quittance_du_trimestre(db_test, ident)
    assert loc['date_expiration_bail'] == fin
    assert (donnees['mention_fin_bail'], donnees['total']['nb_mois'], donnees['total']['paye']) == ('', 3, paye)
    page = app_test.get(f'/quittances/trimestrielle/{ident}?annee=2027&trimestre=3')
    assert page.status_code == 200 and 'Fictif quit' in _texte(page) and 'Bail terminé' not in _texte(page)

def test_t20_mois_pas_encore_cree_jamais_dit_hors_bail(db_test, monkeypatch):
    ident = _locataire(db_test, 'quit', fin='2027-08-14', tacite=0)
    _renouvellement(db_test, ident, debut='2027-08-15')
    _aujourdhui(monkeypatch, date(2027, 5, 15))
    donnees = _quittance_du_trimestre(db_test, ident, (JUILLET, AOUT))[1]
    assert [r['mois'] for r in donnees['lignes_trimestre'] if r['hors_bail']] == []

def test_t21_sans_renouvellement_la_fin_du_bail_reste_dite(db_test):
    ident = _locataire(db_test, 'quit', fin='2027-08-14', tacite=0)
    donnees = _quittance_du_trimestre(db_test, ident, (JUILLET, AOUT))[1]
    assert donnees['mention_fin_bail'] == 'Bail terminé le 14/08/2027.'
    assert [r['mois'] for r in donnees['lignes_trimestre'] if r['hors_bail']] == [SEPTEMBRE]

@pytest.mark.parametrize('champ, valeur, mention', [
    ('statut_locataire', 'Actif', ''),
    ('statut_locataire', 'Sorti', 'Bail terminé le 14/08/2027.'),
    ('date_conge_locataire', '2027-05-10', 'Bail terminé le 10/08/2027.'),
], ids=['en_place', 'sorti', 'conge_donne'])
def test_t22_bail_illisible_aucun_terme_mais_le_depart_et_le_conge_restent(db_test, champ, valeur, mention):
    from db.loyers import get_quittance_trimestrielle
    ident = _locataire(db_test, 'quit', fin='2027-08-14', tacite=0)
    _quittance_du_trimestre(db_test, ident, (JUILLET, AOUT))
    _renouvellement(db_test, ident, debut='2027-08-15', loyer=0)
    _executer(db_test, {'statut_locataire': "UPDATE locataires SET statut_locataire = ?",
                        'date_conge_locataire': "UPDATE locataires SET date_conge_locataire = ?"}[champ], (valeur,))
    assert get_quittance_trimestrielle(ident, 2027, 3)[1]['mention_fin_bail'] == mention

def test_t22b_sorti_bail_illisible_le_terme_de_la_fiche_borne_encore_le_preavis(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import get_quittance_trimestrielle
    ident = _locataire(db_test, 'quit', fin='2027-08-14', tacite=0)
    _quittance_du_trimestre(db_test, ident, (JUILLET, AOUT))
    _renouvellement(db_test, ident, debut='2027-08-15', loyer=0)
    _executer(db_test, "UPDATE locataires SET statut_locataire = 'Sorti', date_conge_locataire = '2027-07-01'")
    assert get_quittance_trimestrielle(ident, 2027, 3)[1]['mention_fin_bail'] == 'Bail terminé le 14/08/2027.'

def test_t23_fiche_refusee_dite_a_la_generation_et_tous_les_loyers_crees(app_test, db_test, monkeypatch):
    ident, suivant, ailleurs = (_locataire(db_test, s) for s in ('ren', 'suiv', 'loin'))
    _executer(db_test, "UPDATE locataires SET id_bien_affecte = 'bien_ren', date_entree_bail = '2027-07-01',"
                       " date_expiration_bail = '2030-06-30' WHERE id_locataire = ?", (suivant,))
    _renouvellement(db_test, ident)
    _aujourdhui(monkeypatch, date(2027, 7, 1))
    page = _texte(app_test.post('/flux/generer', data={'mois': JUILLET}, follow_redirects=True))
    assert "La fiche de Fictif ren n'a pas été mise à jour : un autre locataire occupe le même bien" in page
    assert 'Nouveau loyer du bail renouvelé' not in page and 'sans loyer créé' not in page
    assert [_appele(db_test, i, JUILLET) for i in (ident, suivant, ailleurs)] == [APRES, AVANT, AVANT]
    assert _fiche(db_test, ident) == (85000, 10000, '2027-06-30') and _nb_historique(db_test, ident) == 0
