"""Documentation retirée de la version publique."""
from bs4 import BeautifulSoup

from db.fiscal import get_synthese_2072
from tests.ir4_outils import ADRESSE_LOG, N, SOC, adresse, bien, depense, rattacher, semer_variante, sql, societe
from tests.ir4b_outils import semer_s_ir4b
from tests.test_ir4b_ecran import ROUTES, _alertes, _html, _ligne, _lue, _n, _poster, _soupe, _suivre

T_L = ("{adresse} ({numero}) est resté vide toute l'année {annee}. Était-il offert à la location ? Tant que ce n'est pas indiqué, "
       "sa part des charges communes, {montant}, est en attente : elle n'est posée sur aucune annexe, et elle reste déduite dans "
       "le total de la société.")
T_M_NON = ("{adresse} ({numero}) : déclaré non offert à la location en {annee}. Il ne reçoit aucune part des charges communes "
           "réparties à parts égales : elles sont partagées entre les autres immeubles.")
T_M_OUI = "{adresse} ({numero}) : déclaré offert à la location en {annee}. Il reçoit sa part des charges communes."
T_O = ("{adresse} ({numero}) : offert à la location en {annee} d'après la date de sa fiche ({date}). Il reçoit sa part des "
       "charges communes.")
T_R = ("Aucun immeuble n'est offert à la location en {annee} : les charges communes réparties à parts égales, {montant}, ne sont "
       "posées sur aucune annexe. Elles restent déduites dans le total de la société. Pour les répartir, annulez une réponse "
       "« non offert ».")
T_P = ("Une clé nomme un immeuble déclaré non offert à la location en {annee} : sa part, {montant}, reste non répartie. "
       "Choisissez une autre clé pour ces charges, ou annulez la réponse « non offert ».")
TID = 'fiscal-2072-'

def _bloc(soupe, nom, ident=None):
    filtre = f'[data-id="{ident}"]' if ident else ''
    return soupe.select(f'[data-testid="{TID}{nom}"]{filtre}')

def _texte(bloc):
    return _n(bloc.select_one(f'[data-testid="{TID}texte"]').get_text())

def _vide(id_bien):
    """Documentation retirée de la version publique."""
    iv = next(v for v in get_synthese_2072(SOC, N)['charges_communes']['immeubles_vides'] if v['id_bien'] == id_bien)
    return {'adresse': iv['adresse'], 'numero': iv['numero'], 'annee': N}

def _geste(soupe, id_bien, offre):
    """Documentation retirée de la version publique."""
    trouves = [f for f in soupe.select(f'form[data-testid="{TID}immeuble-geste"][data-offre="{offre}"]')
               if f.select_one('input[name="id_bien"]')['value'] == id_bien]
    assert len(trouves) == 1, (id_bien, offre, len(trouves))
    return trouves[0]

def _gestes_de(soupe, bloc_testid, id_bien):
    bloc = _bloc(soupe, bloc_testid, id_bien)[0]
    return [_n(b.get_text()) for b in bloc.select('form button')], [_n(a.get_text()) for a in bloc.select('a')]

def _repondre(app, id_bien, offre, **plus):
    return _poster(app, _geste(_soupe(app), id_bien, offre), **plus)

def _montants(soupe):
    """Documentation retirée de la version publique."""
    sorties = {}
    for ligne in soupe.select('tr[data-testid="fiscal-2072-charge"]'):
        if ligne.select_one(f'[data-testid="{TID}charge-part"]') is None or not ligne.select_one(f'[data-testid="{TID}charge-part"]').get_text(strip=True):
            continue
        lue = _lue(ligne)
        attente = ligne.select_one(f'[data-testid="{TID}charge-en-attente"]')
        sorties[ligne['data-id']] = (lue[3], _lue_cent(attente), lue[4], lue[1])
    return sorties

def _lue_cent(cellule):
    from tests.test_ir4b_ecran import _cent
    return _cent(cellule.get_text()) if cellule is not None and cellule.get_text(strip=True) else None

def _semer_c22(db):
    semer_s_ir4b(db)
    semer_variante(db, 'GAR0')

def _semer_gar0_seul(db):
    """Documentation retirée de la version publique."""
    societe(db, SOC, associes=(('A1', 'A. Test', 50.0), ('A2', 'B. Test', 50.0)))
    bien(db, 'GAR0', SOC, 'Parking', 'Disponible', usage='parking')
    adresse(db, 'GAR0', ADRESSE_LOG)
    depense(db, 'D-TF-GAR0', 'Taxe foncière', 15000, f'{N}-10-15', SOC, 'GAR0', part_teom=0)
    depense(db, 'D-TF-COM', 'Taxe foncière', 120000, f'{N}-10-16', SOC, None, part_teom=0)
    depense(db, 'D-HON-COM', 'Frais de gestion', 60000, f'{N}-09-01', SOC, None)
    depense(db, 'D-PNO-COM', 'Assurance', 30000, f'{N}-02-01', SOC, None)
    depense(db, 'D-LOG-COM', 'Frais de gestion', 10001, f'{N}-06-15', SOC, None)
    depense(db, 'D-BQ-COM', 'Frais bancaires', 5001, f'{N}-07-15', SOC, None)

def test_c22_t_l_texte_gestes_et_part_en_attente_sur_le_parking_vide(app_test, db_test):
    _semer_c22(db_test)
    soupe = _soupe(app_test)
    blocs = _bloc(soupe, 'immeuble-a-renseigner')
    assert len(blocs) == 1 and blocs[0]['data-id'] == 'GAR0'
    assert _texte(blocs[0]) == T_L.format(montant='440,00 €', **_vide('GAR0'))
    boutons, liens = _gestes_de(soupe, 'immeuble-a-renseigner', 'GAR0')
    assert boutons == [f'Offert à la location en {N}', f'Non offert à la location en {N}'] and liens == []
    assert 'no-print' not in blocs[0].get('class', []) and not blocs[0].find_parents(class_='no-print')
    assert all('no-print' in g.find_parent(class_='no-print').get('class') for g in blocs[0].select('form'))
    assert _bloc(soupe, 'immeuble-reponse') == [] and _bloc(soupe, 'immeuble-offert-par-date') == []
    montants = _montants(soupe)
    parts, attente, reste, montant = montants['D-TF-COM']
    assert (montant, attente, reste) == (120000, 24000, 24000)
    assert sum(parts.values()) + attente + reste == montant
    assert parts['GAR0'] == 0 and parts['B2'] == parts['GAR'] == parts['LOG'] == 24000
    logiciel = montants['D-LOG-COM']
    assert (logiciel[0]['B2'], logiciel[0]['GAR'], logiciel[0]['LOG'], logiciel[1], logiciel[2]) == (2001, 2000, 2000, 2000, 2000)

def test_c22_t_n2_offert_pose_la_reponse_et_leve_la_part_en_attente(app_test, db_test):
    _semer_c22(db_test)
    suite = _suivre(app_test, _repondre(app_test, 'GAR0', 'offert'))
    assert 'Réponse enregistrée.' in _alertes(str(suite))
    assert _bloc(suite, 'immeuble-a-renseigner') == [] and _bloc(suite, 'immeuble-offert-par-date') == []
    reponse = _bloc(suite, 'immeuble-reponse')
    assert len(reponse) == 1 and reponse[0]['data-offre'] == 'offert'
    assert _texte(reponse[0]) == T_M_OUI.format(**_vide('GAR0'))
    parts, attente, reste, montant = _montants(suite)['D-TF-COM']
    assert parts['GAR0'] == parts['B2'] == parts['GAR'] == parts['LOG'] == 24000 and reste == 24000
    assert not attente
    assert sql(db_test, "SELECT annee, origine, id_origine, offre FROM charges_communes_cles")[-1] == (N, 'immeuble', 'GAR0', 'offert')

def test_c23_logement_vide_le_lien_vers_la_fiche_puis_t_o_apres_la_date(app_test, db_test):
    semer_s_ir4b(db_test)
    semer_variante(db_test, 'APV')
    soupe = _soupe(app_test)
    bloc = _bloc(soupe, 'immeuble-a-renseigner')
    assert [b['data-id'] for b in bloc] == ['APV']
    assert _texte(bloc[0]) == T_L.format(montant='440,01 €', **_vide('APV'))
    boutons, liens = _gestes_de(soupe, 'immeuble-a-renseigner', 'APV')
    assert boutons == [f'Non offert à la location en {N}'] and liens == ['Indiquer la date de mise en location']
    lien = bloc[0].select_one('a')
    assert lien['href'] == '/biens/APV/modifier#mise-en-location' and 'no-print' in lien.find_parent(class_='no-print')['class']
    fiche = app_test.get(lien['href'].split('#')[0])
    assert fiche.status_code == 200 and 'id="mise-en-location"' in fiche.get_data(as_text=True)
    assert app_test.post('/biens/APV/destine-location', data={'destine_location_depuis': f'{N}-06-01'}).status_code in (302, 200)
    suite = _soupe(app_test)
    assert _bloc(suite, 'immeuble-a-renseigner') == []
    t_o = _bloc(suite, 'immeuble-offert-par-date')
    assert [b['data-id'] for b in t_o] == ['APV'] and _bloc(suite, 'immeuble-reponse') == []
    assert _texte(t_o[0]) == T_O.format(date=f'01/06/{N}', **_vide('APV'))
    boutons, liens = _gestes_de(suite, 'immeuble-offert-par-date', 'APV')
    assert boutons == [f'Non offert à la location en {N}'] and liens == ['Corriger la date sur la fiche']
    assert 'no-print' not in t_o[0].get('class', []) and not t_o[0].find_parents(class_='no-print')
    assert '€' not in _texte(t_o[0])
    corriger = t_o[0].select_one('a[data-testid="fiscal-2072-lien-corriger-date"]')
    assert corriger['href'] == '/biens/APV/modifier#mise-en-location'
    fiche = app_test.get(corriger['href'].split('#')[0])
    assert fiche.status_code == 200 and 'id="mise-en-location"' in fiche.get_data(as_text=True)

def test_c23_le_lien_corriger_la_date_vise_la_fiche_du_logement_et_non_l_immeuble(app_test, db_test):
    """Documentation retirée de la version publique."""
    semer_s_ir4b(db_test)
    semer_variante(db_test, 'GAR0')
    bien(db_test, 'LGT', SOC, 'Appartement', 'Disponible')
    adresse(db_test, 'LGT', ADRESSE_LOG)
    rattacher(db_test, 'LGT', 'GAR0')
    sql(db_test, "UPDATE biens SET destine_location_depuis = ? WHERE id_bien = 'LGT'", (f'{N}-06-01',))
    soupe = _soupe(app_test)
    t_o = _bloc(soupe, 'immeuble-offert-par-date')
    assert [b['data-id'] for b in t_o] == ['GAR0']
    liens = t_o[0].select('a[data-testid="fiscal-2072-lien-corriger-date"]')
    assert len(liens) == 1 and liens[0]['href'] == '/biens/LGT/modifier#mise-en-location'
    fiche = app_test.get(liens[0]['href'].split('#')[0])
    page = fiche.get_data(as_text=True)
    assert fiche.status_code == 200 and 'id="mise-en-location"' in page and '/biens/LGT/' in page

def test_c24c_parcours_t_o_t_n1_t_m_annuler_t_o(app_test, db_test):
    semer_s_ir4b(db_test)
    semer_variante(db_test, 'APV')
    app_test.post('/biens/APV/destine-location', data={'destine_location_depuis': f'{N}-06-01'})
    avant = _montants(_soupe(app_test))
    suite = _suivre(app_test, _repondre(app_test, 'APV', 'non_offert'))
    assert _bloc(suite, 'immeuble-offert-par-date') == []
    reponse = _bloc(suite, 'immeuble-reponse')
    assert [b['data-offre'] for b in reponse] == ['non_offert'] and _texte(reponse[0]) == T_M_NON.format(**_vide('APV'))
    non = _montants(suite)
    assert non['D-TF-COM'][0]['B2'] == non['D-TF-COM'][0]['GAR'] == non['D-TF-COM'][0]['LOG'] == 30000 and non['D-TF-COM'][2] == 30000
    assert sum(v[2] for v in non.values()) == 55000 and non != avant
    assert sql(db_test, "SELECT destine_location_depuis FROM biens WHERE id_bien = 'APV'") == [(f'{N}-06-01',)]
    retour = _suivre(app_test, _poster(app_test, _geste(suite, 'APV', ''), offre=''))
    assert 'Réponse annulée.' in _alertes(str(retour))
    assert len(_bloc(retour, 'immeuble-offert-par-date')) == 1 and _bloc(retour, 'immeuble-reponse') == []
    assert _montants(retour) == avant
    assert sql(db_test, "SELECT destine_location_depuis FROM biens WHERE id_bien = 'APV'") == [(f'{N}-06-01',)]

def test_c24_non_offert_t_m_les_montants_de_c1_puis_annuler_revient_a_c22(app_test, db_test):
    _semer_c22(db_test)
    avant = _montants(_soupe(app_test))
    suite = _suivre(app_test, _repondre(app_test, 'GAR0', 'non_offert'))
    reponse = _bloc(suite, 'immeuble-reponse')
    assert len(reponse) == 1 and _texte(reponse[0]) == T_M_NON.format(**_vide('GAR0'))
    assert _gestes_de(suite, 'immeuble-reponse', 'GAR0') == (['Annuler cette réponse'], [])
    montants = _montants(suite)
    assert montants['D-TF-COM'][0]['B2'] == 30000 and montants['D-TF-COM'][2] == 30000
    assert montants['D-LOG-COM'][0]['B2'] == 2501 and montants['D-LOG-COM'][0]['LOG'] == 2500
    assert sum(v[2] for v in montants.values()) == 55000
    assert _bloc(suite, 'immeuble-a-renseigner') == []
    retour = _suivre(app_test, _poster(app_test, _geste(suite, 'GAR0', ''), offre=''))
    assert len(_bloc(retour, 'immeuble-a-renseigner')) == 1 and _montants(retour) == avant

def test_c24b_t_r_aucun_participant_2250_02_puis_annuler(app_test, db_test):
    _semer_gar0_seul(db_test)
    soupe = _soupe(app_test)
    assert len(_bloc(soupe, 'immeuble-a-renseigner')) == 1 and _bloc(soupe, 'aucun-participant') == []
    suite = _suivre(app_test, _repondre(app_test, 'GAR0', 'non_offert'))
    t_r = _bloc(suite, 'aucun-participant')
    assert len(t_r) == 1 and _n(t_r[0].get_text()) == T_R.format(annee=N, montant='2 200,01 €')
    assert 'no-print' not in t_r[0].get('class', []) and not t_r[0].find_parents(class_='no-print')
    for ident in ('D-TF-COM', 'D-HON-COM', 'D-PNO-COM', 'D-LOG-COM'):
        ligne = _ligne(suite, ident)
        assert _n(ligne.find_all('td', recursive=False)[3].get_text()).startswith('Parts égales')
        cellule = ligne.select_one(f'[data-testid="{TID}charge-non-attribue"]')
        assert _lue_cent(cellule) == int(_lue(ligne)[1]) and ligne.select_one('form[data-testid="fiscal-2072-charge-menu"]')
        assert all(not c.get_text(strip=True) for c in ligne.select(f'[data-testid="{TID}charge-part"]'))
    assert _montants(suite) == {}
    assert _bloc(suite, 'immeuble-reponse')
    retour = _suivre(app_test, _poster(app_test, _geste(suite, 'GAR0', ''), offre=''))
    assert _bloc(retour, 'aucun-participant') == [] and len(_bloc(retour, 'immeuble-a-renseigner')) == 1

def test_c24b_t_p_une_cle_qui_nomme_l_immeuble_non_offert(app_test, db_test):
    _semer_c22(db_test)
    from tests.test_ir4b_ecran import _creer
    _suivre(app_test, _creer(app_test, 'Parking', B2='50', GAR0='50'))
    _suivre(app_test, _repondre(app_test, 'GAR0', 'non_offert'))
    soupe = _soupe(app_test)
    menu = _ligne(soupe, 'D-TF-COM').select_one('form[data-testid="fiscal-2072-charge-menu"]')
    cle = next(o['value'] for o in menu.select('option') if o.get_text(strip=True) == 'Parking')
    _suivre(app_test, _poster(app_test, menu, id_cle=cle))
    suite = _soupe(app_test)
    t_p = _bloc(suite, 'part-immeuble-non-offert')
    assert len(t_p) == 1 and _n(t_p[0].get_text()) == T_P.format(annee=N, montant='600,00 €')

def test_c25_refus_et_formulaires_forges(app_test, db_test):
    _semer_c22(db_test)
    avant = sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles")
    formulaire = _geste(_soupe(app_test), 'GAR0', 'offert')
    for modifs, texte in (({'id_bien': 'B2'}, "Cet immeuble n'est pas vide toute l'année"),
                          ({'id_bien': 'INCONNU'}, "Cet immeuble n'est pas vide toute l'année"),
                          ({'offre': 'peut-etre'}, "Réponse inconnue : rien n'a été enregistré.")):
        reponse = _poster(app_test, formulaire, **modifs)
        assert reponse.status_code == 200 and texte in ' '.join(_alertes(reponse.get_data(as_text=True))), modifs
    assert sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles") == avant

def test_c25_offert_refuse_pour_un_logement_avec_le_lien_vers_la_fiche(app_test, db_test):
    semer_s_ir4b(db_test)
    semer_variante(db_test, 'APV')
    formulaire = _geste(_soupe(app_test), 'APV', 'non_offert')
    reponse = _poster(app_test, formulaire, offre='offert')
    assert reponse.status_code == 200
    assert "Pour un logement, la date se saisit sur la fiche du bien" in ' '.join(_alertes(reponse.get_data(as_text=True)))
    assert sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles WHERE origine = 'immeuble'") == [(0,)]

def test_c25_la_derniere_reponse_l_emporte_et_rien_a_changer(app_test, db_test):
    _semer_c22(db_test)
    _suivre(app_test, _repondre(app_test, 'GAR0', 'non_offert'))
    _suivre(app_test, _repondre(app_test, 'GAR0', ''))
    deux = _suivre(app_test, _repondre(app_test, 'GAR0', 'offert'))
    assert _bloc(deux, 'immeuble-reponse')[0]['data-offre'] == 'offert'
    meme = _suivre(app_test, _poster(app_test, _geste(deux, 'GAR0', ''), offre='offert'))
    assert 'Rien à changer : cette réponse est déjà enregistrée.' in _alertes(str(meme))

def test_c25_une_reponse_d_une_annee_n_a_pas_d_effet_sur_l_annee_voisine(app_test, db_test):
    _semer_c22(db_test)
    _suivre(app_test, _repondre(app_test, 'GAR0', 'non_offert'))
    voisine = BeautifulSoup(_html(app_test.get(f'{ROUTES}?annee={N - 1}')), 'html.parser')
    assert _bloc(voisine, 'immeuble-reponse') == []

def test_c25_le_formulaire_porte_le_jeton_et_la_route_de_la_4e_route(app_test, db_test):
    _semer_c22(db_test)
    formulaire = _geste(_soupe(app_test), 'GAR0', 'offert')
    assert formulaire.select_one('input[name="csrf_token"]')['value']
    assert formulaire['action'] == f'{ROUTES}/immeuble-offre'

def test_c25_societe_a_la_2072_seulement(app_test, db_test):
    _semer_c22(db_test)
    sql(db_test, "UPDATE societes SET regime_fiscal = 'IS' WHERE id_societe = ?", (SOC,))
    reponse = app_test.post(f'{ROUTES}/immeuble-offre', data={'annee': str(N), 'id_bien': 'GAR0', 'offre': 'non_offert'})
    assert reponse.status_code in (302, 200) and sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles") == [(0,)]

def test_c25b_offert_sur_un_parking_devenu_logement_est_ignore(app_test, db_test):
    _semer_c22(db_test)
    _suivre(app_test, _repondre(app_test, 'GAR0', 'offert'))
    sql(db_test, "UPDATE biens SET type_lot = 'Studio', usage_bien = '' WHERE id_bien = 'GAR0'")
    soupe = _soupe(app_test)
    assert _bloc(soupe, 'immeuble-reponse') == []
    t_l = _bloc(soupe, 'immeuble-a-renseigner')
    assert len(t_l) == 1 and _texte(t_l[0]) == T_L.format(montant='440,00 €', **_vide('GAR0'))
    boutons, liens = _gestes_de(soupe, 'immeuble-a-renseigner', 'GAR0')
    assert liens == ['Indiquer la date de mise en location'] and boutons == [f'Non offert à la location en {N}']
    app_test.post('/biens/GAR0/destine-location', data={'destine_location_depuis': f'{N}-03-01'})
    assert len(_bloc(_soupe(app_test), 'immeuble-offert-par-date')) == 1
    suite = _suivre(app_test, _repondre(app_test, 'GAR0', 'non_offert'))
    assert _bloc(suite, 'immeuble-offert-par-date') == [] and _bloc(suite, 'immeuble-reponse')[0]['data-offre'] == 'non_offert'

def test_c25c_date_perimee_sur_un_parking_n_est_pas_lue(app_test, db_test):
    _semer_c22(db_test)
    sql(db_test, "UPDATE biens SET destine_location_depuis = '2019-05-01' WHERE id_bien = 'GAR0'")
    soupe = _soupe(app_test)
    assert _bloc(soupe, 'immeuble-offert-par-date') == []
    t_l = _bloc(soupe, 'immeuble-a-renseigner')
    assert len(t_l) == 1 and _texte(t_l[0]) == T_L.format(montant='440,00 €', **_vide('GAR0'))
    assert _gestes_de(soupe, 'immeuble-a-renseigner', 'GAR0') == ([f'Offert à la location en {N}', f'Non offert à la location en {N}'], [])
    suite = _suivre(app_test, _repondre(app_test, 'GAR0', 'offert'))
    assert _bloc(suite, 'immeuble-reponse')[0]['data-offre'] == 'offert' and _bloc(suite, 'immeuble-offert-par-date') == []
    sql(db_test, "UPDATE biens SET type_lot = 'Studio', usage_bien = '' WHERE id_bien = 'GAR0'")
    sql(db_test, "DELETE FROM charges_communes_cles WHERE origine = 'immeuble'")
    devenu = _soupe(app_test)
    t_o = _bloc(devenu, 'immeuble-offert-par-date')
    assert len(t_o) == 1 and _texte(t_o[0]) == T_O.format(date='01/05/2019', **_vide('GAR0'))
    assert _bloc(devenu, 'immeuble-reponse') == []
