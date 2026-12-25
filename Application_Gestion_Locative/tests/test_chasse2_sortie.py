"""Documentation retirée de la version publique."""
import html
import re
import sqlite3
from datetime import date

from db.loyers import calculer_prorata_loyer, generer_flux_mensuels, get_locataire_pour_avis

LOC = 'loc_sortie'

def _locataire(db_path, *, entree='2025-01-01', fin='2032-12-31', loyer=90000, charges=12000, tacite=1, conge=None,
               zone_tendue=0, depot=180000, statut='Actif'):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_s', 'SCI Fictive', 0)")
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2, statut_bien,"
        " archive, gestion_deleguee, zone_tendue) VALUES ('bien_s', 'soc_s', '1 rue du Test', 'Appartement', 'Vide',"
        " 42.0, 'Occupe', 0, 0, ?)", (zone_tendue,))
    conn.execute(
        "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail,"
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, archive,"
        " renouvellement_tacite, date_conge_locataire) VALUES (?, 'bien_s', 'Fictif Martin', ?, ?, ?, ?, ?, ?, 0, ?, ?)",
        (LOC, entree, fin, statut, loyer, charges, depot, tacite, conge or ''))
    conn.commit()
    conn.close()
    return LOC

def _lire(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()

def _executer(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    conn.execute(sql, params)
    conn.commit()
    conn.close()

def _solde(date_sortie):
    from db.operations import calculer_solde_tout_compte
    return calculer_solde_tout_compte(LOC, date_sortie)

def _texte(reponse):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', html.unescape(reponse.get_data(as_text=True))))

def test_p1_entree_et_depart_le_meme_mois_un_seul_calcul(db_test):
    _locataire(db_test, entree='2027-06-10', fin='2027-06-20', charges=0, tacite=0)
    calcul = calculer_prorata_loyer(dict(get_locataire_pour_avis(LOC)), '2027-06')
    assert (calcul['jours_occupes'], calcul['jours_total'], calcul['loyer_prorata']) == (11, 30, 33000)
    assert (calcul['premier_jour'], calcul['dernier_jour']) == (10, 20)
    assert calcul['detail'] == '11/30 jours (entrée le 10/06/2027, fin du bail le 20/06/2027)'

def test_p1_entree_seule_ou_depart_seul_inchanges(db_test):
    _locataire(db_test, entree='2027-06-10', fin='2027-09-20', tacite=0)
    fiche = dict(get_locataire_pour_avis(LOC))
    assert calculer_prorata_loyer(fiche, '2027-06')['detail'] == '21/30 jours (entrée le 10/06/2027)'
    assert calculer_prorata_loyer(fiche, '2027-09')['detail'] == '20/30 jours (fin du bail le 20/09/2027)'

def test_p1_solde_et_bilan_disent_les_vraies_dates(app_test, db_test):
    _locataire(db_test, entree='2027-06-10', charges=0)
    generer_flux_mensuels('2027-06')
    stc = _solde('2027-06-20')
    assert (stc['prorata']['loyer_prorata'], stc['prorata']['nb_jours_occupes']) == (33000, 11)
    assert stc['bilan_flux']['total_du'] == 33000
    _executer(db_test, "UPDATE locataires SET date_expiration_bail='2027-06-20', renouvellement_tacite=0")
    assert 'Occupation du 10 au 20' in _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan'))

def _trois_loyers(db_test, *, juin_paye=0, **champs):
    """Documentation retirée de la version publique."""
    _locataire(db_test, fin='2027-05-15', tacite=0, **champs)
    _executer(db_test, "UPDATE locataires SET date_expiration_bail='2032-12-31'")
    for mois in ('2027-04', '2027-05', '2027-06'):
        generer_flux_mensuels(mois)
    for mois, paye in (('2027-04', 102000), ('2027-06', juin_paye)):
        if paye:
            _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=?, date_encaissement=?"
                               " WHERE mois_facturation=?", (paye, f'{mois}-05', mois))
    if 'conge' not in champs:
        _executer(db_test, "UPDATE locataires SET date_expiration_bail='2027-05-15'")

def test_p2_juin_n_est_pas_reclame_et_il_est_nomme(app_test, db_test):
    _trois_loyers(db_test)
    stc = _solde('2027-05-15')
    assert stc['bilan_flux']['total_du'] == 49354
    assert [(l['mois'], l['montant']) for l in stc['loyers_apres_depart']] == [('2027-06', 102000)]
    for adresse in (f'/locataires/{LOC}/sortie', f'/locataires/{LOC}/sortie/bilan'):
        page = _texte(app_test.get(adresse))
        assert re.search(r'Loyer créé après le départ, non réclamé : juin 2027 \(1\s?020,00', page)

        assert 'Total appelé 1 513,54 € Total encaissé 1 020,00 € Solde -493,54 €' in page
        assert 'Dette locataire : 493,54 €' in page and '2 533,54' not in page and '-1 513,54' not in page

def test_p2_juin_paye_d_avance_revient_au_locataire(db_test):
    _trois_loyers(db_test, juin_paye=102000)
    stc = _solde('2027-05-15')
    assert (stc['bilan_flux']['total_du'], stc['bilan_flux']['credit']) == (0, 52646)

def test_p2_juin_couvert_par_le_preavis_reste_compte(db_test):
    _trois_loyers(db_test, conge='2027-05-30', zone_tendue=1)
    stc = _solde('2027-05-15')
    assert stc['date_due'] == '2027-06-30'

    assert stc['bilan_flux']['total_du'] == 102000 + 102000 and stc['loyers_apres_depart'] == []

def _mars_solde_avril_absent(db_test, **champs):
    _locataire(db_test, fin='2032-12-31', **champs)
    generer_flux_mensuels('2027-03')
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=total_appele, date_encaissement='2027-03-05'")
    _executer(db_test, "UPDATE locataires SET date_expiration_bail='2027-04-10', renouvellement_tacite=0,"
                       " statut_locataire='Sorti'")

def _loyers(db_test, mois):
    return _lire(db_test, "SELECT loyer_hc_appele, charges_appelees, tva_appelee FROM flux_financiers"
                          " WHERE mois_facturation=?", (mois,))

def test_p3_avril_nomme_pdf_refuse_puis_cree(app_test, db_test, monkeypatch):
    import pdf_service
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: None)
    _mars_solde_avril_absent(db_test)
    stc = _solde('2027-04-10')
    assert [(m['mois'], m['total'], m['jours']) for m in stc['mois_manquants']['manquants']] == [('2027-04', 34000, 10)]
    bilan = app_test.get(f'/locataires/{LOC}/sortie/bilan')
    assert 'Avril 2027 : 340,00 € (10 jours sur 30)' in _texte(bilan) and 'Créer ce loyer' in _texte(bilan)
    assert '/sortie/bilan/pdf"' not in bilan.get_data(as_text=True)
    refus = app_test.get(f'/locataires/{LOC}/sortie/bilan/pdf', follow_redirects=True)
    assert 'PDF du solde refusé' in _texte(refus) and 'avril 2027' in _texte(refus)
    envoi = {'mois': '2027-04', 'date_sortie': '2027-04-10', 'choix': 'creer', 'retour': 'bilan'}
    app_test.post(f'/flux/sortie/{LOC}/loyer', data=envoi)
    double = app_test.post(f'/flux/sortie/{LOC}/loyer', data=envoi, follow_redirects=True)
    assert "n'est pas à créer" in _texte(double)
    assert [(f['loyer_hc_appele'], f['charges_appelees']) for f in _loyers(db_test, '2027-04')] == [(30000, 4000)]
    stc = _solde('2027-04-10')
    assert stc['mois_manquants']['manquants'] == [] and stc['bilan_flux']['total_du'] == 34000
    assert '/sortie/bilan/pdf"' in app_test.get(f'/locataires/{LOC}/sortie/bilan').get_data(as_text=True)

def test_p3_aucun_loyer_du(app_test, db_test):
    _mars_solde_avril_absent(db_test)
    app_test.post(f'/flux/sortie/{LOC}/loyer',
                  data={'mois': '2027-04', 'date_sortie': '2027-04-10', 'choix': 'aucun', 'retour': 'sortie'})
    assert [(f['loyer_hc_appele'], f['charges_appelees']) for f in _loyers(db_test, '2027-04')] == [(0, 0)]
    stc = _solde('2027-04-10')
    assert stc['mois_manquants']['manquants'] == [] and stc['bilan_flux']['total_du'] == 0

def test_p3_mois_anterieur_au_premier_loyer_dit_en_une_phrase(db_test):
    _locataire(db_test)
    generer_flux_mensuels('2027-03')
    etat = _solde('2027-04-30')['mois_manquants']
    assert [m['mois'] for m in etat['manquants']] == ['2027-04']
    assert etat['avant_premier'] == "Aucun loyer n'est enregistré avant mars 2027."
    _executer(db_test, "DELETE FROM flux_financiers")
    assert [m['mois'] for m in _solde('2027-04-30')['mois_manquants']['manquants']] == ['2027-04']

def _etats_des_lieux(db_path, entree, sortie):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    for type_edl, jour, etats in (('Entree', '2025-01-01', entree), ('Sortie', '2027-05-10', sortie)):
        id_edl = conn.execute(
            "INSERT INTO etats_lieux (id_locataire, id_bien, type_edl, date_edl, statut)"
            " VALUES (?, 'bien_s', ?, ?, 'Validé')", (LOC, type_edl, jour)).lastrowid
        id_piece = conn.execute("INSERT INTO edl_pieces (id_edl, nom_piece) VALUES (?, 'Salon')", (id_edl,)).lastrowid
        for numero, etat in enumerate(etats):
            conn.execute("INSERT INTO edl_elements (id_piece, nom_element, etat, commentaire) VALUES (?, ?, ?, '')",
                         (id_piece, f'Mur {numero}', etat))
    conn.commit()
    conn.close()

def test_p5_usure_normale_rien_a_retenir(db_test):
    from db.operations import _get_degradations_edl
    _locataire(db_test, depot=90000)
    _etats_des_lieux(db_test, ['Bon'] * 4, ['Usure normale'] * 4)
    stc = _solde('2027-05-10')
    assert stc['retenues_dg']['retenue_degradations'] == 0
    assert stc['retenues_dg']['montant_restitue'] == 90000
    assert _get_degradations_edl(LOC) == []

def test_p5_degrade_et_hors_service_comptent(db_test):
    from db.operations import _get_degradations_edl
    _locataire(db_test, depot=90000)
    _etats_des_lieux(db_test, ['Bon', 'Usure normale', 'Dégradé'], ['Dégradé', 'Hors service', 'Dégradé'])
    assert _solde('2027-05-10')['retenues_dg']['retenue_degradations'] == 10000
    assert [d['nouvelle'] for d in _get_degradations_edl(LOC)] == [True, True, False]

def test_p4_date_proposee_jamais_l_echeance_d_un_bail_reconduit(db_test):
    from db.operations import date_sortie_proposee
    _locataire(db_test)
    assert date_sortie_proposee(LOC) == date.today().isoformat()
    _executer(db_test, "UPDATE locataires SET renouvellement_tacite=0")
    assert date_sortie_proposee(LOC) == '2032-12-31'

def test_p4_date_tapee_et_controle_a_l_enregistrement(app_test, db_test):
    _locataire(db_test)
    generer_flux_mensuels('2027-05')
    ecran = app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2027-05-10').get_data(as_text=True)
    assert 'value="329.03"' in ecran and 'Calculer à cette date' in ecran
    envoi = {'date_sortie': '2027-05-10', 'date_proposee': '2027-05-31', 'retenue_proposee': '1020.00',
             'dg_loyers': '1020.00', 'dg_montant': '1800.00', 'remise_cles': '2027-05-10', 'statut_dg': 'En cours',
             'exception_edl_sortie': '1', 'exception_edl_note': 'Essai'}
    refus = _texte(app_test.post(f'/locataires/{LOC}/sortie', data=envoi))
    assert re.search(r'Retenue sur loyers recalculée au 10/05/2027 : 329,03\s€ au lieu de 1\s020,00\s€', refus)
    assert _lire(db_test, "SELECT statut_locataire FROM locataires")[0]['statut_locataire'] == 'Actif'
    app_test.post(f'/locataires/{LOC}/sortie', data={**envoi, 'date_proposee': '2027-05-10',
                                                      'retenue_proposee': '329.03', 'dg_loyers': '329.03'})
    assert _lire(db_test, "SELECT statut_locataire FROM locataires")[0]['statut_locataire'] == 'Sorti'
    assert _lire(db_test, "SELECT retenue_loyers, montant_restitue FROM restitutions_dg") == [
        {'retenue_loyers': 32903, 'montant_restitue': 147097}]

def test_c1_aucun_loyer_le_mois_du_depart_rien_n_est_reclame(app_test, db_test):
    _locataire(db_test)
    app_test.post(f'/flux/sortie/{LOC}/loyer', data={'mois': '2027-04', 'date_sortie': '2027-04-10', 'choix': 'aucun'})
    assert _solde('2027-04-10')['retenues_dg']['retenue_loyers'] == 0

def test_c2_creer_ce_loyer_ne_recrit_aucune_fiche(app_test, db_test, monkeypatch):
    _locataire(db_test)
    appels = []
    monkeypatch.setattr('db.loyer_du_bail.appliquer_renouvellements_echus',
                        lambda conn, *_args, **_champs: appels.append(1) or [])
    app_test.post(f'/flux/sortie/{LOC}/loyer', data={'mois': '2027-04', 'date_sortie': '2027-04-10', 'choix': 'creer'})
    assert _lire(db_test, "SELECT mois_facturation FROM flux_financiers") == [{'mois_facturation': '2027-04'}]
    assert appels == []

def test_c3_aucun_loyer_dans_un_local_hors_taxe(app_test, db_test):
    from tests.test_tvaloy_l4a_generation import _semer
    loc = _semer(db_test, nature='ht')
    app_test.post(f'/flux/sortie/{loc}/loyer', data={'mois': '2027-04', 'date_sortie': '2027-04-10', 'choix': 'aucun'})
    assert _lire(db_test, "SELECT total_appele, tva_appelee, tva_base_ht FROM flux_financiers") == [
        {'total_appele': 0, 'tva_appelee': 0, 'tva_base_ht': None}]
    assert app_test.get(f'/locataires/{loc}/sortie/bilan').status_code == 200

def test_c5_refus_sans_bilan_garde_la_date_proposee(app_test, db_test):
    _locataire(db_test)
    generer_flux_mensuels('2027-05')
    envoi = {'date_sortie': '2027-05-31', 'date_proposee': '2027-05-31', 'retenue_proposee': '1020.00',
             'dg_loyers': '1020.00', 'dg_montant': '1800.00', 'remise_cles': '', 'statut_dg': 'En cours',
             'exception_edl_sortie': '1', 'exception_edl_note': 'Essai'}
    page = app_test.post(f'/locataires/{LOC}/sortie', data=envoi).get_data(as_text=True)
    assert 'name="date_proposee" value="2027-05-31"' in page
    assert 'name="retenue_proposee" value="1020.00"' in page
    suite = _texte(app_test.post(f'/locataires/{LOC}/sortie',
                                 data={**envoi, 'date_sortie': '2027-05-10', 'remise_cles': '2027-05-10'}))
    assert 'recalculée au 10/05/2027' in suite
    assert _lire(db_test, "SELECT statut_locataire FROM locataires")[0]['statut_locataire'] == 'Actif'

def test_c6_depart_deja_enregistre_la_date_demandee_est_dite(app_test, db_test, monkeypatch):
    _locataire(db_test)
    monkeypatch.setattr('db.operations.get_date_sortie_effective', lambda _id: '2027-03-31')
    page = _texte(app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2027-05-10'))
    assert 'Départ déjà enregistré au 31/03/2027' in page
    assert 'Départ déjà enregistré' not in _texte(app_test.get(f'/locataires/{LOC}/sortie'))

def _sortie_avec_ecart_de_charges(app_test, db_test, monkeypatch, ecart):
    _locataire(db_test)
    generer_flux_mensuels('2027-05')
    monkeypatch.setattr('db.loyers.calculer_charges_reelles', lambda _id, _annee: {'ecart': ecart, 'points': []})
    envoi = {'date_sortie': '2027-05-10', 'dg_loyers': '0', 'dg_montant': '1800.00', 'remise_cles': '2027-05-10',
             'statut_dg': 'En cours', 'exception_edl_sortie': '1', 'exception_edl_note': 'Essai'}
    page = app_test.post(f'/locataires/{LOC}/sortie', data=envoi, follow_redirects=True).get_data(as_text=True)
    assert re.search(r'<a href="[^"]*\?locataire=loc_sortie&amp;annee=2027" class="alert-link">'
                     r'Créer la régularisation</a>', page)
    assert '&lt;a ' not in page
    return page

def test_n24_complement_le_lien_de_regularisation_est_un_lien(app_test, db_test, monkeypatch):
    assert 'doit 12.34 € de complément' in _sortie_avec_ecart_de_charges(app_test, db_test, monkeypatch, 1234)

def test_n24_trop_percu_le_lien_de_regularisation_est_un_lien(app_test, db_test, monkeypatch):
    assert '12.34 € de trop-perçu' in _sortie_avec_ecart_de_charges(app_test, db_test, monkeypatch, -1234)

def test_a1_tva_du_mois_du_depart_la_meme_annoncee_creee_et_reclamee(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.operations import calculer_solde_tout_compte
    from tests.test_tvaloy_l4a_generation import _semer
    loc = _semer(db_test, nature='ht', regularisees='oui', impots=0)
    _semer(db_test, 'b', nature='ht', regularisees='oui', impots=0)
    manquant, = calculer_solde_tout_compte(loc, '2027-04-10')['mois_manquants']['manquants']
    assert (manquant['loyer'], manquant['charges'], manquant['tva'], manquant['total']) == (100000, 8000, 10000, 118000)
    app_test.post(f'/flux/sortie/{loc}/loyer', data={'mois': '2027-04', 'date_sortie': '2027-04-10', 'choix': 'creer'})
    assert _lire(db_test, "SELECT loyer_hc_appele, charges_appelees, tva_appelee FROM flux_financiers") == [
        {'loyer_hc_appele': 100000, 'charges_appelees': 8000, 'tva_appelee': 10000}]
    assert calculer_solde_tout_compte(loc, '2027-04-10')['bilan_flux']['total_du'] == 39333

def _envoi_du_10_mai(**champs):
    return {'date_sortie': '2027-05-10', 'date_proposee': '2027-05-10', 'retenue_proposee': '329.03', 'dg_loyers': '329.03',
            'dg_montant': '1800.00', 'remise_cles': '2027-05-10', 'statut_dg': 'En cours', 'exception_edl_sortie': '1',
            'exception_edl_note': 'Essai', **champs}

def test_a2_un_seul_montant_sur_le_bilan_le_pdf_et_la_lettre(app_test, db_test, monkeypatch):
    import pdf_service
    rendus = []
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'fake')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda page: rendus.append(page) or b'%PDF-1.4')
    _locataire(db_test)
    generer_flux_mensuels('2027-05')
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai())
    bilan = app_test.get(f'/locataires/{LOC}/sortie/bilan').get_data(as_text=True)
    assert app_test.get(f'/locataires/{LOC}/sortie/bilan/pdf').status_code == 200 and len(rendus) == 1
    lettre = app_test.get(f'/dg/{LOC}/lettre').get_data(as_text=True)
    for page in (bilan, rendus[0], lettre):
        texte = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html.unescape(page)))
        assert '329,03' in texte and '1 470,97' in texte and '1 020,00' not in texte

def test_a3_une_retenue_tapee_a_la_main_passe(app_test, db_test):
    _locataire(db_test)
    generer_flux_mensuels('2027-05')
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(
        date_proposee='2027-05-31', retenue_proposee='1020.00', dg_loyers='500.00'))
    assert _lire(db_test, "SELECT retenue_loyers FROM restitutions_dg") == [{'retenue_loyers': 50000}]

def test_a4_bail_illisible_le_pdf_est_refuse_et_la_raison_est_dite(app_test, db_test, monkeypatch):
    _locataire(db_test)
    generer_flux_mensuels('2027-03')
    _executer(db_test, "UPDATE locataires SET date_expiration_bail='2027-04-10', renouvellement_tacite=0")
    raison = 'Le bail de ce mois est illisible.'
    monkeypatch.setattr('db.loyers.mois_sans_loyer_avant_sortie', lambda _id, _jour, **_conge: {
        'manquants': [], 'annules': [], 'avant_premier': None, 'refus': raison})
    bilan = app_test.get(f'/locataires/{LOC}/sortie/bilan')
    assert '/sortie/bilan/pdf"' not in bilan.get_data(as_text=True) and raison in _texte(bilan)
    refus = app_test.get(f'/locataires/{LOC}/sortie/bilan/pdf', follow_redirects=True)
    assert f'PDF du solde refusé : {raison}' in _texte(refus)
    creation = app_test.post(f'/flux/sortie/{LOC}/loyer', follow_redirects=True, data={
        'mois': '2027-04', 'date_sortie': '2027-04-10', 'choix': 'creer', 'retour': 'bilan'})
    assert raison in _texte(creation) and "n'est pas à créer" not in _texte(creation)
    assert _loyers(db_test, '2027-04') == []

def _flux_tva(db_test):
    return [tuple(f.values()) for f in _lire(db_test, "SELECT loyer_hc_appele, charges_appelees, tva_appelee FROM flux_financiers")]

def test_a5_tva_au_forfait_entree_et_depart_le_meme_mois(db_test):
    """Documentation retirée de la version publique."""
    from db.operations import calculer_solde_tout_compte
    from tests.test_tvaloy_l4a_generation import _semer
    loc = _semer(db_test, nature='ht', forfait=True, entree='2027-04-11')
    generer_flux_mensuels('2027-04')
    assert _flux_tva(db_test) == [(66667, 5333, 7200)]
    assert calculer_solde_tout_compte(loc, '2027-04-20')['bilan_flux']['total_du'] == 33333 + 2667 + 3600

def test_a6_tva_au_forfait_d_un_loyer_cree_depuis_la_sortie_jamais_reduite_deux_fois(app_test, db_test):
    from db.operations import calculer_solde_tout_compte
    from tests.test_tvaloy_l4a_generation import _semer
    loc = _semer(db_test, nature='ht', forfait=True)
    app_test.post(f'/flux/sortie/{loc}/loyer', data={'mois': '2027-04', 'date_sortie': '2027-04-10', 'choix': 'creer'})
    assert _flux_tva(db_test) == [(100000, 8000, 10800)]
    assert calculer_solde_tout_compte(loc, '2027-04-10')['bilan_flux']['total_du'] == 39600

def test_a7_les_vraies_dates_d_occupation_sur_l_ecran_et_le_pdf(app_test, db_test, monkeypatch):
    import pdf_service
    rendus = []
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'fake')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda page: rendus.append(page) or b'%PDF-1.4')
    _locataire(db_test, entree='2027-06-10', fin='2027-06-20', tacite=0)
    generer_flux_mensuels('2027-06')
    assert 'Occupation du 10 au 20' in _texte(app_test.get(f'/locataires/{LOC}/sortie'))
    assert app_test.get(f'/locataires/{LOC}/sortie/bilan/pdf').status_code == 200
    assert 'Occupation du 10 au 20' in re.sub(r'\s+', ' ', rendus[0])

def test_a8_une_fin_avant_l_entree_du_meme_mois_est_ignoree(db_test):
    _locataire(db_test, entree='2027-06-20', fin='2027-06-10', tacite=0)
    assert calculer_prorata_loyer(dict(get_locataire_pour_avis(LOC)), '2027-06')['detail'] == '11/30 jours (entrée le 20/06/2027)'

def test_a9_un_loyer_annule_est_dit_et_ne_bloque_pas_le_pdf(app_test, db_test):
    _locataire(db_test)
    generer_flux_mensuels('2027-03')
    generer_flux_mensuels('2027-04')
    _executer(db_test, "UPDATE flux_financiers SET archive=1 WHERE mois_facturation='2027-04'")
    _executer(db_test, "UPDATE locataires SET date_expiration_bail='2027-04-10', renouvellement_tacite=0")
    etat = _solde('2027-04-10')['mois_manquants']
    assert etat['manquants'] == [] and [a['mois'] for a in etat['annules']] == ['2027-04']
    bilan = app_test.get(f'/locataires/{LOC}/sortie/bilan')
    for page in (bilan, app_test.get(f'/locataires/{LOC}/sortie')):
        assert 'Avril 2027 : loyer annulé, voir les Archives.' in _texte(page)
    assert '/sortie/bilan/pdf"' in bilan.get_data(as_text=True)

def test_a16_les_messages_de_creation_nomment_le_mois_sans_faute(app_test, db_test):
    _locataire(db_test)
    envoi = {'mois': '2027-04', 'date_sortie': '2027-04-10', 'choix': 'creer'}
    page = _texte(app_test.post(f'/flux/sortie/{LOC}/loyer', data=envoi, follow_redirects=True))
    assert 'Loyer créé : avril 2027.' in page and 'de avril' not in page

def test_a10_gestion_deleguee_et_point_de_reprise(db_test):
    _locataire(db_test)
    generer_flux_mensuels('2027-02')
    _executer(db_test, "UPDATE locataires SET mois_reprise='2027-04'")
    assert [m['mois'] for m in _solde('2027-05-31')['mois_manquants']['manquants']] == ['2027-04', '2027-05']
    _executer(db_test, "UPDATE biens SET gestion_deleguee=1")
    assert _solde('2027-05-31')['mois_manquants'] == {'manquants': [], 'annules': [], 'avant_premier': None, 'refus': None}

def test_a11_la_remise_d_un_loyer_d_apres_le_depart_ne_compte_pas(db_test):
    _trois_loyers(db_test)
    _executer(db_test, "UPDATE flux_financiers SET remise_base=10000, date_remise='2027-06-05' WHERE mois_facturation='2027-06'")
    assert _solde('2027-05-15')['bilan_flux']['total_du'] == 49354

def test_a12_le_depart_enregistre_passe_avant_la_fin_du_preavis(db_test, monkeypatch):
    from db.operations import date_sortie_proposee
    _locataire(db_test, conge='2027-05-30', zone_tendue=1)
    assert date_sortie_proposee(LOC) == '2027-06-30'
    monkeypatch.setattr('db.operations.get_date_sortie_effective', lambda _id: '2027-05-15')
    assert date_sortie_proposee(LOC) == '2027-05-15'

def test_a13_date_demandee_illisible_dite_et_ignoree(app_test, db_test):
    _locataire(db_test)
    page = app_test.get(f'/locataires/{LOC}/sortie?date_sortie=abc')
    assert page.status_code == 200 and 'Date de sortie illisible' in _texte(page)

def test_a14_loyer_cree_sans_sa_tva_dit_depuis_la_sortie_aussi(app_test, db_test):
    from tests.test_tvaloy_l4a_generation import _semer
    loc = _semer(db_test, nature='ht', regularisees='oui', impots=None)
    reponse = app_test.post(f'/flux/sortie/{loc}/loyer', data={
        'mois': '2027-04', 'date_sortie': '2027-04-10', 'choix': 'creer', 'retour': 'bilan'})
    assert reponse.status_code == 302 and reponse.location.endswith(f'/locataires/{loc}/sortie/bilan')
    assert '1 loyer(s) créé(s) SANS la TVA' in _texte(app_test.get(reponse.location))

def test_a15_la_page_refusee_propose_la_retenue_recalculee(app_test, db_test):
    _locataire(db_test)
    generer_flux_mensuels('2027-05')
    page = app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(
        date_proposee='2027-05-31', retenue_proposee='1020.00', dg_loyers='1020.00')).get_data(as_text=True)
    assert re.search(r'name="dg_loyers"[^>]*value="329\.03"', page)
    assert 'name="date_proposee" value="2027-05-10"' in page and 'name="retenue_proposee" value="329.03"' in page

def test_d1_la_date_de_sortie_du_depot_est_celle_du_depart(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    rendus = []
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'fake')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda page: rendus.append(page) or b'%PDF-1.4')
    _locataire(db_test)
    avant = _texte(app_test.get(f'/dg/{LOC}'))
    assert re.search(r'Échéance du bail\s*2032-12-31', avant) and 'Date de sortie' not in avant
    generer_flux_mensuels('2026-05')
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(
        date_sortie='2026-05-10', date_proposee='2026-05-10', remise_cles='2026-05-10'))
    assert re.search(r'Date de sortie\s*2026-05-10', _texte(app_test.get(f'/dg/{LOC}')))
    liste = app_test.get('/dg').get_data(as_text=True)
    assert '<td>2026-05-10</td>' in liste and '2032-12-31' not in liste
    apercu = _texte(app_test.get(f'/dg/{LOC}/apercu'))
    assert re.search(r'Date de sortie\s*10/05/2026', apercu)
    assert '2032-12-31' not in apercu and '31/12/2032' not in apercu
    _executer(db_test, "UPDATE restitutions_dg SET statut='Restitué', date_restitution='2026-06-01'")
    assert app_test.get(f'/dg/{LOC}/pdf').status_code == 200 and len(rendus) == 1
    document = re.sub(r'<[^>]+>', '', html.unescape(rendus[0]))
    assert re.search(r'Date de sortie\s*10/05/2026', document)
    assert '2032-12-31' not in document and '31/12/2032' not in document

def _renouveler(db_test, monkeypatch, jour, debut):
    """Documentation retirée de la version publique."""
    import db.loyer_du_bail as module

    class _Date(date):
        @classmethod
        def today(cls):
            return jour

    monkeypatch.setattr(module, 'date', _Date)
    _executer(db_test, "INSERT INTO baux (id_locataire, version, type_bail, statut, date_generation, date_debut, date_fin,"
                       " loyer_hc_bail, charges_bail) VALUES (?, 2, 'Renouvellement', 'Signé', '2026-06-10', ?, '2032-06-30',"
                       " 95000, 12000)", (LOC, debut))

def _sortir(app_test, jour, **champs):
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(
        date_sortie=jour, date_proposee=jour, remise_cles=jour, dg_loyers='0', retenue_proposee='0', **champs))

def _inscrit(db_test):
    fiche, = _lire(db_test, "SELECT statut_locataire, loyer_hc_bail FROM locataires")
    return (fiche['statut_locataire'], fiche['loyer_hc_bail'],
            len(_lire(db_test, "SELECT 1 FROM historique_revisions WHERE indice='Renouvellement'")))

def test_e1_depart_apres_un_renouvellement_un_seul_loyer_sur_les_documents(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    rendus = []
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'fake')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda page: rendus.append(page) or b'%PDF-1.4')
    _locataire(db_test, fin='2026-06-30')
    _renouveler(db_test, monkeypatch, date(2026, 6, 28), '2026-07-01')
    generer_flux_mensuels('2026-07')
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=total_appele, date_encaissement='2026-07-05'")
    assert _inscrit(db_test) == ('Actif', 90000, 0)
    _sortir(app_test, '2026-07-15')
    assert _inscrit(db_test) == ('Sorti', 95000, 1)
    assert app_test.get(f'/locataires/{LOC}/sortie/bilan/pdf').status_code == 200 and len(rendus) == 1
    document = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html.unescape(rendus[0])))
    assert 'Loyer HC inscrit au bail : 950,00' in document and '459,68' in document
    _executer(db_test, "UPDATE restitutions_dg SET statut='Restitué', date_restitution='2026-08-20'")
    lettre = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html.unescape(app_test.get(f'/dg/{LOC}/lettre').get_data(as_text=True))))
    assert '+ 95,00' in lettre and '1 895,00' in lettre and '90,00' not in lettre

def test_e2_depart_avant_l_effet_rien_n_est_inscrit(app_test, db_test, monkeypatch):
    _locataire(db_test, fin='2026-06-30')
    _renouveler(db_test, monkeypatch, date(2026, 7, 20), '2026-07-01')
    _sortir(app_test, '2026-06-20')
    assert _inscrit(db_test) == ('Sorti', 90000, 0)

def test_e3_sortie_enregistree_avant_l_effet_pour_un_depart_apres(app_test, db_test, monkeypatch):
    _locataire(db_test, fin='2026-06-30')
    _renouveler(db_test, monkeypatch, date(2026, 6, 28), '2026-07-01')
    _sortir(app_test, '2026-07-15')
    assert _inscrit(db_test) == ('Sorti', 95000, 1)

def test_e4_la_sortie_n_inscrit_rien_chez_un_autre_locataire(app_test, db_test, monkeypatch):
    _locataire(db_test, fin='2026-06-30')
    _renouveler(db_test, monkeypatch, date(2026, 6, 28), '2026-07-01')
    _executer(db_test, "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2,"
                       " statut_bien, archive) VALUES ('bien_v', 'soc_s', '2 rue du Test', 'Appartement', 'Vide', 42.0, 'Occupe', 0)")
    _executer(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail,"
                       " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, archive)"
                       " VALUES ('loc_v', 'bien_v', 'Fictif Voisin', '2023-07-01', '2026-06-30', 'Actif', 60000, 0, 0)")
    _executer(db_test, "INSERT INTO baux (id_locataire, version, type_bail, statut, date_generation, date_debut, date_fin,"
                       " loyer_hc_bail, charges_bail) SELECT 'loc_v', version, type_bail, statut, date_generation, date_debut,"
                       " date_fin, 65000, 0 FROM baux")
    _sortir(app_test, '2026-07-15')
    assert _lire(db_test, "SELECT loyer_hc_bail FROM locataires ORDER BY id_locataire") == [
        {'loyer_hc_bail': 95000}, {'loyer_hc_bail': 60000}]
    assert _lire(db_test, "SELECT id_locataire FROM historique_revisions") == [{'id_locataire': LOC}]

def test_e5_date_de_sortie_illisible_le_jour_meme_sert_de_repere(app_test, db_test, monkeypatch):
    _locataire(db_test, fin='2026-06-30')
    _renouveler(db_test, monkeypatch, date(2026, 6, 28), '2026-07-01')
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(
        date_sortie='abc', date_proposee='abc', remise_cles='2026-07-15', dg_loyers='0', retenue_proposee='0'))
    assert _inscrit(db_test) == ('Sorti', 95000, 1)

def _creer(app_test, mois, jour, retour='sortie'):
    return app_test.post(f'/flux/sortie/{LOC}/loyer', data={'mois': mois, 'date_sortie': jour, 'choix': 'creer', 'retour': retour})

def test_f1_sortie_pas_enregistree_le_mois_est_cree_entier(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test)
    ecran = _texte(app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2027-06-10'))
    assert 'Juin 2027 : 1 020,00 € (30 jours sur 30)' in ecran
    assert 'Le loyer est créé pour le mois entier ; le solde le ramène à la date de sortie.' in ecran
    _creer(app_test, '2027-06', '2027-06-10')
    assert [(f['loyer_hc_appele'], f['charges_appelees']) for f in _loyers(db_test, '2027-06')] == [(90000, 12000)]
    assert [_solde(j)['bilan_flux']['total_du'] for j in ('2027-06-10', '2027-06-30', '2027-07-15')] == [34000, 102000, 102000]

def test_f1_entree_le_meme_mois_le_loyer_part_de_l_entree(app_test, db_test):
    _locataire(db_test, entree='2027-06-10', charges=0)
    _creer(app_test, '2027-06', '2027-06-15')
    assert [f['loyer_hc_appele'] for f in _loyers(db_test, '2027-06')] == [63000]
    assert _solde('2027-06-20')['bilan_flux']['total_du'] == 33000

def test_f2_un_loyer_deja_paye_ne_s_annule_pas(app_test, db_test):
    _trois_loyers(db_test, juin_paye=102000)
    for adresse in (f'/locataires/{LOC}/sortie', f'/locataires/{LOC}/sortie/bilan'):
        page = _texte(app_test.get(adresse))
        assert "Déjà payé : 1 020,00 €, compté dans ce solde en faveur du locataire. Ne l'annulez pas." in page
        assert 'Annulez-le' not in page

def test_f2_un_loyer_impaye_garde_le_lien(app_test, db_test):
    _trois_loyers(db_test)
    for adresse in (f'/locataires/{LOC}/sortie', f'/locataires/{LOC}/sortie/bilan'):
        page = _texte(app_test.get(adresse))
        assert 'Annulez-le dans la liste des loyers.' in page and 'Déjà payé' not in page

def test_f3_loyer_cree_depuis_le_bilan_la_retenue_a_completer_est_dite(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    rendus = []
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'fake')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda page: rendus.append(page) or b'%PDF-1.4')
    _locataire(db_test)
    generer_flux_mensuels('2027-03')
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=total_appele, date_encaissement='2026-12-01'")
    _sortir(app_test, '2027-04-10')

    def bilan():
        page = app_test.get(f'/locataires/{LOC}/sortie/bilan').get_data(as_text=True)
        return 'data-testid="retenue-a-completer"' in page, _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan'))

    assert bilan()[0] is False
    _creer(app_test, '2027-04', '2027-04-10', 'bilan')
    assert [(f['loyer_hc_appele'], f['charges_appelees']) for f in _loyers(db_test, '2027-04')] == [(30000, 4000)]
    dite, texte = bilan()
    assert dite and re.search(r'restant dus : 340,00 €. La restitution enregistrée en retient 0,00 € : 340,00 € seraient rendus en trop', texte)
    assert 'Corrigez la restitution' in texte
    assert app_test.get(f'/locataires/{LOC}/sortie/bilan/pdf').status_code == 200 and 'rendus en trop' not in rendus[0]
    _executer(db_test, "UPDATE restitutions_dg SET statut='Restitué', date_restitution='2026-12-01'")
    dite, texte = bilan()
    assert dite and '340,00 € de loyers et charges n\'ont pas été retenus et restent dus' in texte
    assert 'Corrigez la restitution' not in texte
    _executer(db_test, "UPDATE restitutions_dg SET statut='En cours', retenue_loyers=34000, montant_restitue=146000")
    assert bilan()[0] is False

def test_f3_retenue_a_completer_bornee_et_muette_si_non_detaillee():
    from routes.locatif.dg import retenue_loyers_a_completer
    stc = {'bilan_flux': {'total_du': 34000}}
    rest = dict(montant_dg=180000, retenue_loyers=0, retenue_degradations=170000, retenue_nettoyage=0, retenue_autres=0,
                montant_restitue=10000)
    assert retenue_loyers_a_completer(rest, stc) == 10000
    assert retenue_loyers_a_completer(dict(rest, retenue_degradations=0), stc) == 0
    assert retenue_loyers_a_completer(dict(rest, montant_restitue='abc'), stc) == 0
    assert retenue_loyers_a_completer(None, stc) == retenue_loyers_a_completer(rest, None) == 0

def test_f4_le_detail_des_impayes_suit_la_date_de_sortie(app_test, db_test):
    _locataire(db_test)
    generer_flux_mensuels('2027-04')
    page = app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2027-04-10').get_data(as_text=True)
    detail = page.split('data-testid="detail-impayes"', 1)[1].split('</table>', 1)[0]
    assert re.findall(r'data-centimes="(\d+)"', detail) == ['34000'] and '<td>2027-04</td>' in detail
    assert '1 impayé(s)' in _texte(app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2027-04-10'))
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=34000, date_encaissement='2026-12-01'")
    solde = app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2027-04-10').get_data(as_text=True)
    assert 'data-testid="badge-impayes"' not in solde and 'data-testid="detail-impayes"' not in solde

def _mai_paye_juin_impaye(db_test, **champs):
    _locataire(db_test, **champs)
    generer_flux_mensuels('2026-05')
    generer_flux_mensuels('2026-06')
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=total_appele, date_encaissement='2026-05-05'"
                       " WHERE mois_facturation='2026-05'")

def _reclame():
    """Documentation retirée de la version publique."""
    from db.gestion import get_montant_du_et_detail
    from db.loyers import lister_sommes_dues
    return sum(r['montant_du'] for r in lister_sommes_dues()), get_montant_du_et_detail(LOC)['montant_total_centimes']

def test_g1_loyer_d_apres_le_depart_jamais_relance(app_test, db_test):
    _mai_paye_juin_impaye(db_test, depot=0)
    assert _reclame() == (102000, 102000)
    _sortir(app_test, '2026-05-31', dg_montant='0')
    assert _reclame() == (0, 0)
    assert '1 020,00' not in _texte(app_test.get(f'/relances/{LOC}'))

def test_g2_loyer_couvert_par_le_preavis_toujours_relance(app_test, db_test):
    _mai_paye_juin_impaye(db_test, conge='2026-05-30', zone_tendue=1, depot=0)
    _sortir(app_test, '2026-05-31', dg_montant='0')
    assert _reclame() == (102000, 102000)

def test_g3_arriere_d_avant_le_depart_toujours_relance(app_test, db_test):
    _mai_paye_juin_impaye(db_test, depot=0)
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=0 WHERE mois_facturation='2026-05'")
    _sortir(app_test, '2026-05-31', dg_montant='0')
    assert _reclame() == (102000, 102000)

def test_g4_sorti_sans_depart_lisible_aucune_dette_cachee(db_test):
    """Documentation retirée de la version publique."""
    _mai_paye_juin_impaye(db_test, fin='2025-12-31')
    _executer(db_test, "UPDATE locataires SET statut_locataire='Sorti'")
    assert _reclame() == (102000, 102000)
    _executer(db_test, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin)"
                       " VALUES ('bien_s', ?, '2020-01-01', '2021-12-31')", (LOC,))
    assert _reclame() == (102000, 102000)
