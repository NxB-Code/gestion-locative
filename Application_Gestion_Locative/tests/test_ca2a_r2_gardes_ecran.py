"""Documentation retirée de la version publique."""
import html as html_lib
import io
import re
import sqlite3

import openpyxl
import pytest

SOC, SOC2 = 'SOC-T', 'SOC-2'
BIEN, B2 = 'BIEN-T', 'B-2'
ADRESSE_BIEN = '1 rue du Test'

@pytest.fixture
def client(app_test, db_test):
    c = sqlite3.connect(db_test)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive) VALUES (?, 'SCI T', 'IR', 0)", (SOC,))
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive) VALUES (?, 'SCI Deux', 'IS', 0)", (SOC2,))
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, regime_location, archive) "
              "VALUES (?, ?, ?, 40.0, 'Vide', 0)", (BIEN, SOC, ADRESSE_BIEN))
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, regime_location, archive) "
              "VALUES (?, ?, '2 rue Autre', 30.0, 'Vide', 0)", (B2, SOC2))
    c.commit()
    c.close()
    app_test.db_path = db_test
    return app_test

def sql(client, req, params=()):
    c = sqlite3.connect(client.db_path)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(req, params).fetchall()]
    finally:
        c.close()

def une(client, req, params=()):
    lignes = sql(client, req, params)
    return lignes[0] if lignes else None

def ecrire(client, req, params=()):
    c = sqlite3.connect(client.db_path)
    try:
        c.execute(req, params)
        c.commit()
    finally:
        c.close()

def classeur(chemin, **feuilles):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for titre, (entetes, lignes) in feuilles.items():
        ws = wb.create_sheet(titre)
        ws.append(['Feuille : ' + titre])
        ws.append(list(entetes))
        for ligne in lignes:
            ws.append(list(ligne))
    wb.save(chemin)
    return str(chemin)

def importer(chemin, mode='update'):
    import importer as imp
    return imp.importer_excel(str(chemin), mode=mode)

def par_la_route(client, chemin, mode='update'):
    """Documentation retirée de la version publique."""
    contenu = open(chemin, 'rb').read()
    apercu = client.post('/import', data={'mode': mode, 'fichier': (io.BytesIO(contenu), 'import.xlsx')},
                         content_type='multipart/form-data')
    assert apercu.status_code == 200
    page = html_lib.unescape(apercu.get_data(as_text=True))
    jeton = re.search(r'name="excel_preview_token" value="([0-9a-f]{32})"', page).group(1)
    confirmation = client.post('/import', data={'excel_action': 'confirm', 'excel_preview_token': jeton})
    assert confirmation.status_code == 302
    adresse = confirmation.headers['Location']
    return page, html_lib.unescape(client.get(adresse).get_data(as_text=True)), adresse.rsplit('/', 1)[-1]

def motifs(resultat):
    return '\n'.join(m for v in resultat['erreurs'].values() for m in v)

def texte(reponse):
    return html_lib.unescape(reponse.get_data(as_text=True))

def semer_locataire(client, id_loc, bien=BIEN, statut='Actif', **colonnes):
    ligne = {'id_locataire': id_loc, 'identite_complete': f'Locataire {id_loc}', 'id_bien_affecte': bien,
             'statut_locataire': statut, 'loyer_hc_bail': 60000, 'charges_bail': 5000, 'loyer_hc_indexe': 60000,
             'nb_mois_dg': 1, 'depot_garantie': 60000, 'telephone': '0600000000'}
    ligne.update(colonnes)
    ecrire(client, f"INSERT INTO locataires ({', '.join(ligne)}) VALUES ({', '.join('?' for _ in ligne)})", list(ligne.values()))

def semer_flux(client, id_loc, archive=0, mois='2026-01'):
    ecrire(client, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                   "charges_appelees, report_mois_precedent, total_appele, total_encaisse_reel, solde_comptable, "
                   "statut_paiement, archive, date_encaissement) VALUES (?, ?, ?, 60000, 5000, 0, 65000, 65000, 0, "
                   "'Soldé', ?, ?)", ('F-' + id_loc, mois, id_loc, archive, mois + '-05'))

def exercice_clos(client, id_soc, annee):
    ecrire(client, "INSERT INTO exercices_comptables (id_exercice, id_societe, date_debut, date_fin, statut, archive) "
                   "VALUES (?, ?, ?, ?, 'clos', 0)", (f'EX-{id_soc}-{annee}', id_soc, f'{annee}-01-01', f'{annee}-12-31'))

def poster_locataire(client, id_loc, **champs):
    """Documentation retirée de la version publique."""
    return client.post(f'/locataires/{id_loc}/modifier', data=champs)

def poster_bien(client, id_bien, **champs):
    """Documentation retirée de la version publique."""
    donnees = {'adresse_complete': ADRESSE_BIEN, 'surface_m2': '40', 'regime_location': 'Vide', 'type_lot': 'Appartement'}
    donnees.update(champs)
    return client.post(f'/biens/{id_bien}/modifier', data=donnees)

MSG_G1 = ("Ce locataire a déjà des loyers enregistrés sur le bien BIEN-T — 1 rue du Test. "
          "Changer de bien déplacerait ces loyers, y compris ceux des années déjà déclarées. "
          "Pour un déménagement : enregistrez sa sortie, puis créez une nouvelle fiche sur le nouveau bien.")

def test_r1_refus_identique_route_et_import_loyer_vivant_dans_un_exercice_clos(client, tmp_path):
    """Documentation retirée de la version publique."""
    semer_locataire(client, 'L-G1')
    semer_flux(client, 'L-G1')
    exercice_clos(client, SOC, 2026)
    reponse = poster_locataire(client, 'L-G1', id_bien_affecte=B2, identite_complete='Locataire L-G1', loyer_hc_bail='600',
                               nb_mois_dg='1')
    assert MSG_G1 in texte(reponse)
    assert une(client, "SELECT id_bien_affecte AS b FROM locataires WHERE id_locataire='L-G1'")['b'] == BIEN
    r = importer(classeur(tmp_path / 'g1.xlsx', T_Locataires=(['ID_Locataire', 'ID_Bien_Affecte'], [['L-G1', B2]])))
    assert r['stats']['locataires_refusees'] == 1 and MSG_G1 in motifs(r)
    assert une(client, "SELECT id_bien_affecte AS b FROM locataires WHERE id_locataire='L-G1'")['b'] == BIEN
    assert une(client, "SELECT b.id_societe AS s FROM flux_financiers f JOIN locataires l ON l.id_locataire=f.id_locataire "
                       "JOIN biens b ON b.id_bien=l.id_bien_affecte WHERE f.id_transaction='F-L-G1'")['s'] == SOC

def preparer_g1(client, cas):
    """Documentation retirée de la version publique."""
    if cas == 'sans_flux':
        semer_locataire(client, 'L-T')
    elif cas == 'flux_archive':
        semer_locataire(client, 'L-T')
        semer_flux(client, 'L-T', archive=1)
    elif cas == 'ancien_bien_inexistant':
        semer_locataire(client, 'L-T', bien='B-FANTOME')
        semer_flux(client, 'L-T')

@pytest.mark.parametrize('voie', ['route', 'import'])
@pytest.mark.parametrize('cas', ['sans_flux', 'flux_archive', 'ancien_bien_inexistant'])
def test_r1_temoins_acceptes_par_la_route_et_par_l_import(client, tmp_path, voie, cas):
    preparer_g1(client, cas)
    if voie == 'route':
        reponse = poster_locataire(client, 'L-T', id_bien_affecte=B2, identite_complete='Locataire L-T', loyer_hc_bail='600',
                                   nb_mois_dg='1')
        assert reponse.status_code == 302
    else:
        r = importer(classeur(tmp_path / 't.xlsx', T_Locataires=(['ID_Locataire', 'ID_Bien_Affecte'], [['L-T', B2]])))
        assert r['stats']['locataires_a_modifier'] == 1 and not r['erreurs']
    assert une(client, "SELECT id_bien_affecte AS b FROM locataires WHERE id_locataire='L-T'")['b'] == B2

@pytest.mark.parametrize('voie', ['route', 'import'])
@pytest.mark.parametrize('cible, refuse', [(B2, True), (BIEN, False)])
def test_r1_les_espaces_du_bien_stocke_sont_retires_avant_la_comparaison(client, tmp_path, voie, cible, refuse):
    """Documentation retirée de la version publique."""
    semer_locataire(client, 'L-SP', bien=' ' + BIEN)
    semer_flux(client, 'L-SP')
    if voie == 'route':
        reponse = poster_locataire(client, 'L-SP', id_bien_affecte=cible, identite_complete='Locataire L-SP',
                                   loyer_hc_bail='600', nb_mois_dg='1')
        refuse_effectif = MSG_G1 in texte(reponse)
    else:
        r = importer(classeur(tmp_path / 'sp.xlsx', T_Locataires=(['ID_Locataire', 'ID_Bien_Affecte'], [['L-SP', cible]])))
        refuse_effectif = MSG_G1 in motifs(r)
    assert refuse_effectif is refuse
    bien = une(client, "SELECT id_bien_affecte AS b FROM locataires WHERE id_locataire='L-SP'")['b']
    assert bien == (' ' + BIEN if refuse else cible)

MSG_SOC_LOCATAIRES = ("Impossible de changer la société : ce bien a des locataires actifs. "
                      "Enregistrez d'abord la sortie du ou des locataire(s).")
MSG_SOC_HISTORIQUE = ("Impossible de changer la société : ce bien a un historique de flux financiers. "
                      "Pour changer de société, archivez ce bien puis créez-en un nouveau dans la société cible.")

def preparer_r2(client, cas):
    if cas == 'locataire_actif':
        semer_locataire(client, 'L-SOC')
    elif cas == 'sorti_avec_flux':
        semer_locataire(client, 'L-SOC', statut='Sorti')
        semer_flux(client, 'L-SOC')
    elif cas == 'sorti_flux_archive_seul':
        semer_locataire(client, 'L-SOC', statut='Sorti')
        semer_flux(client, 'L-SOC', archive=1)
    elif cas == 'sorti_sans_flux':
        semer_locataire(client, 'L-SOC', statut='Sorti')
    elif cas == 'actif_archive_sans_flux':
        semer_locataire(client, 'L-SOC', archive=1)

REFUS_R2 = {'locataire_actif': MSG_SOC_LOCATAIRES, 'sorti_avec_flux': MSG_SOC_HISTORIQUE,
            'sorti_flux_archive_seul': MSG_SOC_HISTORIQUE}

@pytest.mark.parametrize('cas', ['locataire_actif', 'sorti_avec_flux', 'sorti_flux_archive_seul'])
def test_r2_refus_identique_route_et_import(client, tmp_path, cas):
    """Documentation retirée de la version publique."""
    preparer_r2(client, cas)
    attendu = REFUS_R2[cas]
    reponse = poster_bien(client, BIEN, id_societe=SOC2)
    assert attendu in texte(reponse)
    assert une(client, "SELECT id_societe AS s FROM biens WHERE id_bien=?", (BIEN,))['s'] == SOC
    r = importer(classeur(tmp_path / 'r2.xlsx', T_Biens=(['ID_Bien', 'ID_Societe'], [[BIEN, SOC2]])))
    assert r['stats']['biens_refusees'] == 1 and attendu in motifs(r)
    assert une(client, "SELECT id_societe AS s FROM biens WHERE id_bien=?", (BIEN,))['s'] == SOC

@pytest.mark.parametrize('voie', ['route', 'import'])
@pytest.mark.parametrize('cas', ['sorti_sans_flux', 'actif_archive_sans_flux', 'aucun_locataire'])
def test_r2_temoins_acceptes_par_la_route_et_par_l_import(client, tmp_path, voie, cas):
    preparer_r2(client, cas)
    if voie == 'route':
        assert poster_bien(client, BIEN, id_societe=SOC2).status_code == 302
    else:
        r = importer(classeur(tmp_path / 'r2t.xlsx', T_Biens=(['ID_Bien', 'ID_Societe'], [[BIEN, SOC2]])))
        assert r['stats']['biens_a_modifier'] == 1 and not r['erreurs']
    assert une(client, "SELECT id_societe AS s FROM biens WHERE id_bien=?", (BIEN,))['s'] == SOC2

@pytest.mark.parametrize('voie', ['route', 'import'])
def test_r2_meme_societe_n_est_pas_un_changement_meme_avec_un_locataire_actif(client, tmp_path, voie):
    semer_locataire(client, 'L-SOC')
    semer_flux(client, 'L-SOC')
    if voie == 'route':
        assert poster_bien(client, BIEN, id_societe=SOC, surface_m2='41').status_code == 302
    else:
        r = importer(classeur(tmp_path / 'm.xlsx', T_Biens=(['ID_Bien', 'ID_Societe', 'Surface_m2'], [[BIEN, SOC, 41]])))
        assert r['stats']['biens_a_modifier'] == 1 and not r['erreurs']
    assert une(client, "SELECT id_societe AS s, surface_m2 AS m FROM biens WHERE id_bien=?", (BIEN,)) == {'s': SOC, 'm': 41.0}

PREFIXE_SORTI = ("Ce locataire est sorti. Seuls les champs de contact (email, téléphone, notes) peuvent être modifiés. "
                 "Champs bloqués : ")

@pytest.mark.parametrize('voie', ['route', 'import'])
def test_r6_sorti_les_contacts_seuls_sont_acceptes(client, tmp_path, voie):
    semer_locataire(client, 'L-S', statut='Sorti')
    if voie == 'route':
        reponse = poster_locataire(client, 'L-S', telephone='0611223344', email_contact='sorti@exemple.fr', notes='note')
        assert reponse.status_code == 302
    else:
        r = importer(classeur(tmp_path / 's.xlsx', T_Locataires=(
            ['ID_Locataire', 'Telephone', 'Email_Contact', 'Notes'], [['L-S', '0611223344', 'sorti@exemple.fr', 'note']])))
        assert r['stats']['locataires_a_modifier'] == 1 and not r['erreurs']
    ligne = une(client, "SELECT telephone AS t, email_contact AS e, notes AS n, loyer_hc_bail AS l, statut_locataire AS s "
                        "FROM locataires WHERE id_locataire='L-S'")
    assert ligne == {'t': '0611223344', 'e': 'sorti@exemple.fr', 'n': 'note', 'l': 60000, 's': 'Sorti'}

CAS_SORTI = [
    ({'loyer_hc_bail': '700'}, {'Loyer_HC_Bail': 700}),
    ({'statut_locataire': 'Actif'}, {'Statut_Locataire': 'Actif'}),
    ({'date_expiration_bail': '2030-12-31', 'loyer_hc_bail': '700', 'statut_locataire': 'Actif'},
     {'Loyer_HC_Bail': 700, 'Date_Expiration_Bail': '2030-12-31', 'Statut_Locataire': 'Actif'}),
]

@pytest.mark.parametrize('champs_fiche, colonnes_excel', CAS_SORTI, ids=['loyer', 'statut', 'trois colonnes'])
def test_r6_sorti_refus_identique_et_colonnes_bloquees_nommees_par_leurs_en_tetes(client, tmp_path, champs_fiche, colonnes_excel):
    semer_locataire(client, 'L-S', statut='Sorti', date_expiration_bail='2028-12-31', date_entree_bail='2025-01-01')
    reponse = poster_locataire(client, 'L-S', **champs_fiche)
    page = texte(reponse)
    assert PREFIXE_SORTI in page
    ecran = re.search(re.escape(PREFIXE_SORTI) + r'([a-z_, ]+)', page).group(1).strip().split(', ')
    entetes = list(colonnes_excel)
    r = importer(classeur(tmp_path / 's.xlsx', T_Locataires=(['ID_Locataire'] + entetes, [['L-S'] + [colonnes_excel[e] for e in entetes]])))
    assert r['stats']['locataires_refusees'] == 1
    import_ = re.search(re.escape(PREFIXE_SORTI) + r'([A-Za-z_, ]+)', motifs(r)).group(1).strip().split(', ')
    assert [c.lower() for c in import_] == ecran
    assert import_ == sorted(entetes)
    ligne = une(client, "SELECT loyer_hc_bail AS l, statut_locataire AS s FROM locataires WHERE id_locataire='L-S'")
    assert ligne == {'l': 60000, 's': 'Sorti'}

def test_r6_sorti_une_valeur_egale_n_est_pas_un_changement(client, tmp_path):
    """Documentation retirée de la version publique."""
    semer_locataire(client, 'L-S', statut='Sorti')
    r = importer(classeur(tmp_path / 'e.xlsx', T_Locataires=(
        ['ID_Locataire', 'Loyer_HC_Bail', 'Statut_Locataire', 'Telephone'], [['L-S', 600, 'Sorti', '0699999999']])))
    assert r['stats']['locataires_a_modifier'] == 1 and not r['erreurs']
    assert une(client, "SELECT telephone AS t, loyer_hc_bail AS l FROM locataires WHERE id_locataire='L-S'") == {
        't': '0699999999', 'l': 60000}

def test_r1_r2_r6_par_la_vraie_route_import_apercu_puis_confirmation(client, tmp_path):
    """Documentation retirée de la version publique."""
    semer_locataire(client, 'L-G1')
    semer_flux(client, 'L-G1')
    semer_locataire(client, 'L-SORTI', bien=B2, statut='Sorti')
    ecrire(client, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, regime_location, archive) "
                   "VALUES ('B-R2', ?, '3 rue Loueuse', 30.0, 'Vide', 0)", (SOC,))
    semer_locataire(client, 'L-ACTIF', bien='B-R2')
    fichier = classeur(
        tmp_path / 'trois.xlsx',
        T_Biens=(['ID_Bien', 'ID_Societe'], [['B-R2', SOC2]]),
        T_Locataires=(['ID_Locataire', 'ID_Bien_Affecte', 'Loyer_HC_Bail'], [['L-G1', B2, None], ['L-SORTI', None, 700]]))
    avant = {
        'bien': une(client, "SELECT id_societe AS s FROM biens WHERE id_bien='B-R2'")['s'],
        'g1': une(client, "SELECT id_bien_affecte AS b FROM locataires WHERE id_locataire='L-G1'")['b'],
        'sorti': une(client, "SELECT loyer_hc_bail AS l FROM locataires WHERE id_locataire='L-SORTI'")['l']}
    page, rapport, _ = par_la_route(client, fichier)
    for texte_page in (page, rapport):
        assert MSG_G1 in texte_page
        assert MSG_SOC_LOCATAIRES in texte_page
        assert PREFIXE_SORTI + 'Loyer_HC_Bail' in texte_page
    assert avant == {
        'bien': une(client, "SELECT id_societe AS s FROM biens WHERE id_bien='B-R2'")['s'],
        'g1': une(client, "SELECT id_bien_affecte AS b FROM locataires WHERE id_locataire='L-G1'")['b'],
        'sorti': une(client, "SELECT loyer_hc_bail AS l FROM locataires WHERE id_locataire='L-SORTI'")['l']}

MSG_NB_MOIS = 'Renseignez le nombre de mois de dépôt : 0 signifie aucun dépôt, une valeur absente reste inconnue.'
MSG_PLAFOND_VIDE = ('Dépôt refusé : Vide, maximum 1 mois de loyer HC (loi 89-462, art. 22, 25-6 ou 25-17). '
                    'La zone tendue ne modifie pas ce plafond.')
MSG_DUREE_VIDE_12 = ("En location vide, la durée minimale du bail est de 3 ans (loi 89-462). Durée calculée : 12 mois. "
                     "Si c'est un cas dérogatoire, utilisez le régime Précaire.")

def creer_par_la_fiche(client, **champs):
    donnees = {'id_locataire': 'L-NEW', 'id_bien_affecte': BIEN, 'identite_complete': 'Nom Nouveau', 'loyer_hc_bail': '733.33',
               'nb_mois_dg': '1', 'statut_locataire': 'Actif', 'type_charges': 'Provision'}
    donnees.update(champs)
    donnees = {k: v for k, v in donnees.items() if v is not None}
    return client.post('/locataires/ajouter', data=donnees)

def creer_par_l_import(tmp_path, **champs):
    ligne = {'ID_Locataire': 'L-NEW', 'ID_Bien_Affecte': BIEN, 'Identite_Complete': 'Nom Nouveau', 'Loyer_HC_Bail': '733,33',
             'Nb_Mois_DG': 1, 'Statut_Locataire': 'Actif', 'Type_Charges': 'Provision'}
    ligne.update(champs)
    ligne = {k: v for k, v in ligne.items() if v is not None}
    return importer(classeur(tmp_path / 'c.xlsx', T_Locataires=(list(ligne), [list(ligne.values())])), 'insert')

def test_r3_le_depot_a_la_creation_est_le_meme_par_la_fiche_et_par_l_import(client, tmp_path):
    """Documentation retirée de la version publique."""
    assert creer_par_la_fiche(client, id_locataire='L-FICHE').status_code == 302
    r = creer_par_l_import(tmp_path, ID_Locataire='L-IMPORT')
    assert r['stats']['locataires_a_creer'] == 1
    fiche = une(client, "SELECT depot_garantie AS d, nb_mois_dg AS m, loyer_hc_bail AS l FROM locataires WHERE id_locataire='L-FICHE'")
    import_ = une(client, "SELECT depot_garantie AS d, nb_mois_dg AS m, loyer_hc_bail AS l FROM locataires WHERE id_locataire='L-IMPORT'")
    assert fiche == import_ == {'d': 73333, 'm': 1.0, 'l': 73333}

@pytest.mark.parametrize('champs_fiche, champs_import, attendu', [
    ({'nb_mois_dg': None}, {'Nb_Mois_DG': None}, MSG_NB_MOIS),
    ({'nb_mois_dg': '2'}, {'Nb_Mois_DG': 2}, MSG_PLAFOND_VIDE),
    ({'date_entree_bail': '2024-01-01', 'date_expiration_bail': '2024-12-31'},
     {'Date_Entree_Bail': '2024-01-01', 'Date_Expiration_Bail': '2024-12-31'}, MSG_DUREE_VIDE_12),
], ids=['nombre de mois absent', 'plafond du dépôt', 'durée du bail'])
def test_creation_refus_identique_par_la_fiche_et_par_l_import(client, tmp_path, champs_fiche, champs_import, attendu):
    reponse = creer_par_la_fiche(client, **champs_fiche)
    assert attendu in texte(reponse)
    assert une(client, "SELECT 1 AS x FROM locataires WHERE id_locataire='L-NEW'") is None
    r = creer_par_l_import(tmp_path, **champs_import)
    assert r['stats']['locataires_refusees'] == 1 and attendu in motifs(r)
    assert une(client, "SELECT 1 AS x FROM locataires WHERE id_locataire='L-NEW'") is None

def test_r8_les_formulaires_ne_proposent_que_des_societes_et_des_biens_actifs(client):
    """Documentation retirée de la version publique."""
    ecrire(client, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive) VALUES ('S-ARCH', 'SCI Archivee', 'IR', 1)")
    ecrire(client, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, regime_location, archive) "
                   "VALUES ('B-ARCH', ?, '9 rue Archivée', 20.0, 'Vide', 1)", (SOC,))
    page_bien = texte(client.get('/biens/ajouter'))
    assert f'value="{SOC}"' in page_bien and 'S-ARCH' not in page_bien
    page_locataire = texte(client.get('/locataires/ajouter'))
    assert f'value="{BIEN}"' in page_locataire and 'B-ARCH' not in page_locataire
