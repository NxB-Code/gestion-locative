"""Documentation retirée de la version publique."""
import html
import re
import sqlite3

import pytest

from db.loyers import (generer_flux_mensuels, get_avis_envoi_mois, get_locataire_pour_avis, preview_flux_mensuels)

MOIS = '2027-03'
STATUT_PREAVIS = 'En préavis'
ENCADRE = 'id="preavis_non_appeles"'

def _locataire(db_path, suffixe, *, statut='Actif', archive=0, entree='2025-01-01', fin='2029-12-31',
               loyer=90000, charges_bail=12000, charges_actuelles=None, tacite=1, conge=None, zone_tendue=0):
    """Documentation retirée de la version publique."""
    ident = f'loc_{suffixe}'
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
                 (f'soc_{suffixe}', f'SCI {suffixe}'))
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2, statut_bien,"
        " archive, gestion_deleguee, zone_tendue) VALUES (?, ?, ?, 'Appartement', 'Vide', 42.0, 'Occupe', 0, 0, ?)",
        (f'bien_{suffixe}', f'soc_{suffixe}', f'{suffixe} rue du Test', zone_tendue))
    conn.execute(
        "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, email_contact, date_entree_bail,"
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, charges_actuelles, archive,"
        " renouvellement_tacite, date_conge_locataire) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (ident, f'bien_{suffixe}', f'Fictif {suffixe}', f'{suffixe}@example.test', entree, fin, statut, loyer,
         charges_bail, charges_actuelles, archive, tacite, conge or ''))
    conn.commit()
    conn.close()
    return ident

def _un(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()

def _executer(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    conn.execute(sql, params)
    conn.commit()
    conn.close()

def _flux(db_path, ident, mois=MOIS):
    return _un(db_path, "SELECT loyer_hc_appele, charges_appelees, total_appele, notes_paiement FROM flux_financiers"
                        " WHERE id_locataire=? AND mois_facturation=?", (ident, mois))

def _ids_apercu(mois=MOIS):
    return {l['id_locataire'] for l in preview_flux_mensuels(mois)[0]}

def _montants(ident, mois=MOIS):
    from routes.locatif.avis import _calculer_montants_avis
    return _calculer_montants_avis(get_locataire_pour_avis(ident), mois)

def _texte(reponse):
    return re.sub(r'\s+', ' ', html.unescape(reponse.get_data(as_text=True)))

def _sans_balises(texte):
    return re.sub(r'<[^>]+>', '', texte)

def test_a1_archive_ni_loyer_ni_apercu_puis_restaure(db_test):
    ident = _locataire(db_test, 'arch', archive=1)
    assert ident not in _ids_apercu()
    generer_flux_mensuels(MOIS)
    assert _flux(db_test, ident) is None
    _executer(db_test, "UPDATE locataires SET archive=0 WHERE id_locataire=?", (ident,))
    assert ident in _ids_apercu()
    generer_flux_mensuels(MOIS)
    assert _flux(db_test, ident)['total_appele'] == 102000

def test_a2_archive_avis_refuse_ecran_pdf_liste_envoi(app_test, db_test, monkeypatch):
    import routes.locatif.avis as avis
    ident = _locataire(db_test, 'arch', archive=1)
    attendu = "Pas d'avis pour mars 2027 : le dossier de ce locataire est archivé."
    assert attendu in _montants(ident)['refus']
    ecran = app_test.get(f'/avis/{ident}?mois={MOIS}')
    assert attendu in _texte(ecran) and '1 020,00' not in _texte(ecran)
    assert app_test.get(f'/avis/{ident}/pdf?mois={MOIS}').status_code == 409
    assert ident not in {r['id_locataire'] for r in get_avis_envoi_mois(MOIS)}
    liste = app_test.get(f'/avis?mois={MOIS}').get_data(as_text=True)
    tableau = liste.split('data-testid="avis-table-responsive"', 1)[1].split('</table>', 1)[0]
    assert ident not in tableau and 'Fictif arch' not in tableau and f'<option value="{ident}"' not in liste
    monkeypatch.setattr(avis, 'get_parametres_smtp', lambda: {'smtp_host': 'h', 'smtp_user': 'u'})
    res = avis.envoyer_avis_email(ident, MOIS, force=True)
    assert res['ok'] is False and attendu in res['erreur']

def test_q1_preavis_non_appele_et_nomme_a_l_apercu_et_apres_la_generation(app_test, db_test):
    ident = _locataire(db_test, 'prea', statut=STATUT_PREAVIS)
    phrase = ('1 locataire(s) « En préavis » sans loyer créé : Fictif prea. '
              'Laissez Actif et saisissez la date du congé.')
    lien = f'href="/locataires/{ident}/modifier"'
    assert ident not in _ids_apercu() and preview_flux_mensuels(MOIS)[1] == 0
    apercu = _texte(app_test.get(f'/flux/generer?mois={MOIS}'))
    encadre = apercu.split(ENCADRE, 1)[1].split('</div>', 1)[0]
    assert phrase in _sans_balises(encadre) and lien in encadre
    assert 'bail terminé' not in apercu and 'bail expiré' not in apercu
    apres = app_test.post('/flux/generer', data={'mois': MOIS}, follow_redirects=True)
    assert phrase in _sans_balises(_texte(apres))
    assert _flux(db_test, ident) is None

@pytest.mark.parametrize('champs', [
    {'fin': '2026-01-31', 'tacite': 0},
    {'entree': '2027-04-01'},
    {'archive': 1},
    {'statut': 'Actif'},
    {'statut': 'Sorti', 'fin': '2026-01-31'},
    {'loyer_du_mois': True},
    {'mois_reprise': '2027-06'},
], ids=['bail_fini', 'bail_pas_commence', 'archive', 'actif', 'sorti', 'loyer_deja_cree', 'avant_le_point_de_reprise'])
def test_q2_non_nomme(app_test, db_test, champs):
    champs = {'statut': STATUT_PREAVIS, **champs}
    cree = champs.pop('loyer_du_mois', False)
    reprise = champs.pop('mois_reprise', None)
    ident = _locataire(db_test, 'prea', **champs)
    if reprise:
        _executer(db_test, "UPDATE locataires SET mois_reprise=? WHERE id_locataire=?", (reprise, ident))
    if cree:
        _executer(db_test,
                  "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,"
                  " charges_appelees, total_appele, total_encaisse_reel, statut_paiement, type_document, archive)"
                  " VALUES (?, ?, ?, 90000, 12000, 102000, 0, 'En attente', 'Quittance', 0)",
                  (f'Q-{MOIS}-{ident}', MOIS, ident))
    for reponse in (app_test.get(f'/flux/generer?mois={MOIS}'),
                    app_test.post('/flux/generer', data={'mois': MOIS}, follow_redirects=True)):
        assert reponse.status_code == 200
        assert ENCADRE not in _texte(reponse) and '« En préavis » sans loyer créé' not in _texte(reponse)

def test_q3_actif_avec_conge_dernier_mois_au_prorata(db_test):
    from db.gestion import analyser_fin_bail
    ident = _locataire(db_test, 'cong', conge='2027-04-10', zone_tendue=1)
    fin = analyser_fin_bail(get_locataire_pour_avis(ident))['fin']
    assert fin == '2027-05-10'
    generer_flux_mensuels('2027-05')
    flux = _flux(db_test, ident, '2027-05')
    assert (flux['loyer_hc_appele'], flux['charges_appelees']) == (round(90000 * 10 / 31), round(12000 * 10 / 31))
    assert 'fin de préavis le 10/05/2027' in flux['notes_paiement']

def test_m1_entree_en_cours_de_mois_meme_montant_avant_et_apres_generation(app_test, db_test):
    ident = _locataire(db_test, 'entr', entree='2027-03-16')
    avant = _montants(ident)
    assert (avant['loyer'], avant['charges'], avant['total'], avant['refus']) == (46452, 6194, 52646, None)
    assert '526,46' in _texte(app_test.get(f'/avis/{ident}?mois={MOIS}'))
    assert preview_flux_mensuels(MOIS)[0][0]['total_affiche'] == 52646
    ligne = [r for r in get_avis_envoi_mois(MOIS) if r['id_locataire'] == ident][0]
    from routes.locatif.avis import _calculer_montants_avis
    assert _calculer_montants_avis(dict(ligne), MOIS)['total'] == 52646
    generer_flux_mensuels(MOIS)
    flux = _flux(db_test, ident)
    assert (flux['loyer_hc_appele'], flux['charges_appelees'], flux['total_appele']) == (46452, 6194, 52646)
    apres = _montants(ident)
    assert (apres['loyer'], apres['charges'], apres['total']) == (46452, 6194, 52646)

def test_m2_mois_de_sortie_meme_montant_avant_et_apres_generation(db_test):
    ident = _locataire(db_test, 'fin', fin='2027-03-15', tacite=0)
    avant = _montants(ident)
    generer_flux_mensuels(MOIS)
    flux = _flux(db_test, ident)
    assert flux['total_appele'] == flux['loyer_hc_appele'] + flux['charges_appelees']
    assert (avant['loyer'], avant['charges'], avant['total']) == (
        flux['loyer_hc_appele'], flux['charges_appelees'], flux['total_appele'])
    assert avant['loyer'] == round(90000 * 15 / 31)

def test_m3_mois_plein_inchange(app_test, db_test):
    ident = _locataire(db_test, 'plein', charges_actuelles=13000)
    assert (_montants(ident)['loyer'], _montants(ident)['total']) == (90000, 103000)
    ligne = preview_flux_mensuels(MOIS)[0][0]
    assert (ligne['loyer'], ligne['charges_bail'], ligne['total'], ligne['total_affiche']) == (
        90000, 13000, 103000, 103000)
    generer_flux_mensuels(MOIS)
    assert (_flux(db_test, ident)['loyer_hc_appele'], _flux(db_test, ident)['total_appele']) == (90000, 103000)

@pytest.mark.parametrize('champs, mois, texte', [
    ({'entree': '2027-04-01'}, '2027-03', "Pas d'avis pour mars 2027 : le bail commence le 01/04/2027."),
    ({'fin': '2027-04-15', 'tacite': 0}, '2027-05',
     "Pas d'avis pour mai 2027 : le bail a pris fin le 15/04/2027."),
    ({'conge': '2027-04-10', 'zone_tendue': 1}, '2027-06',
     "Pas d'avis pour juin 2027 : le préavis s'est terminé le 10/05/2027."),
    ({'statut': 'Sorti', 'fin': '2027-04-15'}, '2027-05',
     "Pas d'avis pour mai 2027 : le locataire est sorti le 15/04/2027."),
], ids=['avant_entree', 'apres_terme', 'apres_preavis', 'apres_sortie'])
def test_m4_avis_refuse_avec_la_raison(app_test, db_test, monkeypatch, champs, mois, texte):
    import routes.locatif.avis as avis
    ident = _locataire(db_test, 'ref', **champs)
    assert _montants(ident, mois)['refus'] == texte
    ecran = app_test.get(f'/avis/{ident}?mois={mois}')
    assert texte in _texte(ecran) and '1 020,00' not in _texte(ecran)
    assert app_test.get(f'/avis/{ident}/pdf?mois={mois}').status_code == 409
    monkeypatch.setattr(avis, 'get_parametres_smtp', lambda: {'smtp_host': 'h', 'smtp_user': 'u'})
    res = avis.envoyer_avis_email(ident, mois, force=True)
    assert res['ok'] is False and texte in res['erreur']
    if champs.get('statut') != 'Sorti':
        liste = _texte(app_test.get(f'/avis?mois={mois}'))
        assert texte in liste and 'data-avis-bloque="1"' in liste
        groupe = _texte(app_test.get(f'/avis/envoyer-mois?mois={mois}'))
        assert texte in groupe

def test_m5_mois_avec_loyer_inchange_meme_archive(db_test):
    ident = _locataire(db_test, 'garde')
    generer_flux_mensuels(MOIS)
    _executer(db_test, "UPDATE locataires SET archive=1, date_entree_bail='2027-04-01' WHERE id_locataire=?", (ident,))
    montants = _montants(ident)
    assert (montants['total'], montants['refus']) == (102000, None)

def test_m6_sans_mois_rien_ne_change(db_test):
    from routes.locatif.avis import _calculer_montants_avis
    ident = _locataire(db_test, 'sans', entree='2027-03-16', archive=1)
    montants = _calculer_montants_avis(get_locataire_pour_avis(ident))
    assert (montants['total'], montants['refus']) == (102000, None)

def test_m7_date_d_entree_mal_ecrite_montree_telle_quelle_sans_erreur(app_test, db_test):
    ident = _locataire(db_test, 'mal', entree='2027-4-1')
    texte = "Pas d'avis pour mars 2027 : le bail commence le 2027-4-1."
    assert _montants(ident)['refus'] == texte
    ecran = app_test.get(f'/avis/{ident}?mois={MOIS}')
    assert ecran.status_code == 200 and texte in _texte(ecran)

def test_m8_apercu_bail_pas_commence_ni_a_creer_ni_au_total(app_test, db_test):
    tot = _locataire(db_test, 'tot', entree='2027-04-01')
    _locataire(db_test, 'plein')
    lignes = {l['id_locataire']: l for l in preview_flux_mensuels(MOIS)[0]}
    assert lignes[tot]['flux_pas_commence'] == '01/04/2027'
    page = _texte(app_test.get(f'/flux/generer?mois={MOIS}'))
    assert 'Bail pas encore commencé (01/04/2027)' in page and page.count('À créer') == 1
    assert '1 flux à créer' in page and 'déjà existants' not in page
    total = page.split('Total à générer', 1)[1][:200]
    assert re.search(r'1\s?020,00', total) and not re.search(r'2\s?040,00', total)
    generer_flux_mensuels(MOIS)
    assert _flux(db_test, tot) is None

def _cas_solde(db_path, *, actuelles, mois, paye, jour):
    """Documentation retirée de la version publique."""
    ident = _locataire(db_path, 'solde', charges_bail=10000, charges_actuelles=actuelles, fin=jour, tacite=0)
    total = 90000 + actuelles
    _executer(db_path,
              "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,"
              " charges_appelees, total_appele, total_encaisse_reel, date_encaissement, solde_comptable,"
              " statut_paiement, type_document, numero_quittance, notes_paiement, rapproche, archive,"
              " report_mois_precedent) VALUES (?, ?, ?, 90000, ?, ?, ?, ?, 0, 'En attente', 'Quittance', ?, '', 0, 0, 0)",
              (f'Q-{mois}-{ident}', mois, ident, actuelles, total, paye, f'{mois}-05' if paye else '',
               f'Q-{mois}-{ident}'))
    return ident

def _trois_rendus(app_test, monkeypatch, ident):
    """Documentation retirée de la version publique."""
    import helpers
    import pdf_service
    from flask import render_template
    ecran = _texte(app_test.get(f'/locataires/{ident}/sortie'))
    bilan = _texte(app_test.get(f'/locataires/{ident}/sortie/bilan'))
    capture = {}

    def _faux_pdf(gabarit, contexte, nom, **options):
        capture['rendu'] = render_template(gabarit, **contexte)
        return 'ok'

    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'xhtml2pdf')
    monkeypatch.setattr(helpers, 'generer_pdf_depuis_template', _faux_pdf)
    assert app_test.get(f'/locataires/{ident}/sortie/bilan/pdf').status_code == 200
    return ecran, bilan, re.sub(r'\s+', ' ', html.unescape(capture['rendu']))

def test_s1_trop_percu_calcule_sur_les_charges_actuelles(app_test, db_test, monkeypatch):
    from db.operations import calculer_solde_tout_compte
    ident = _cas_solde(db_test, actuelles=12000, mois='2027-07', paye=102000, jour='2027-07-15')
    stc = calculer_solde_tout_compte(ident, '2027-07-15')
    assert (stc['prorata']['loyer_prorata'], stc['prorata']['charges_prorata']) == (43548, 5806)
    assert stc['prorata']['trop_percu_mois'] == 52646 and stc['bilan_flux']['credit'] == 52646
    for rendu in _trois_rendus(app_test, monkeypatch, ident):
        assert '526,46' in rendu and '536,13' not in rendu

def test_s2_reste_du_calcule_sur_les_charges_actuelles(app_test, db_test, monkeypatch):
    from db.operations import calculer_solde_tout_compte
    ident = _cas_solde(db_test, actuelles=16000, mois='2027-04', paye=0, jour='2027-04-15')
    _executer(db_test, "UPDATE locataires SET depot_garantie = 90000")
    stc = calculer_solde_tout_compte(ident, '2027-04-15')
    assert (stc['prorata']['loyer_prorata'], stc['prorata']['charges_prorata']) == (45000, 8000)
    assert stc['bilan_flux']['total_du'] == 53000
    ecran, bilan, pdf = _trois_rendus(app_test, monkeypatch, ident)
    assert 'value="530.00"' in ecran
    assert '530,00' in bilan and '530,00' in pdf
    assert '500,00' not in bilan and '500,00' not in pdf

def test_s3_charges_egales_et_dernier_jour_inchanges(db_test):
    from db.operations import calculer_solde_tout_compte
    ident = _cas_solde(db_test, actuelles=10000, mois='2027-04', paye=0, jour='2027-04-30')
    stc = calculer_solde_tout_compte(ident, '2027-04-30')
    assert (stc['prorata']['loyer_prorata'], stc['prorata']['charges_prorata']) == (90000, 10000)
    assert stc['bilan_flux']['total_du'] == 100000

def test_s4_ecran_de_sortie_montre_le_loyer_appele(app_test, db_test):
    ident = _locataire(db_test, 'appe', charges_bail=10000, charges_actuelles=12000)
    ecran = _texte(app_test.get(f'/locataires/{ident}/sortie'))
    bloc = ecran.split('Loyer HC + charges', 1)[1][:200]
    assert re.search(r'1\s?020,00', bloc) and not re.search(r'1\s?000,00', bloc)

def test_b1_bouton_d_envoi_masque_tant_que_l_envoi_est_coupe(app_test, db_test, monkeypatch):
    import app as application
    ident = _locataire(db_test, 'mail')
    adresse = f'/avis/{ident}?mois={MOIS}'
    ferme = _texte(app_test.get(adresse))
    assert 'Imprimer' in ferme and 'Envoyer par email' not in ferme
    monkeypatch.setattr(application, '_motif_envoi_desactive', lambda: '')
    assert 'Envoyer par email' in _texte(app_test.get(adresse))
