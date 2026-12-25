"""Documentation retirée de la version publique."""
import re
import sqlite3

def _seed_societe(db_path, id_societe, nom='SCI Q3Q4 Test'):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, archive) "
        "VALUES (?, ?, 'IR', 0)", (id_societe, nom))
    conn.commit()
    conn.close()

def _seed_p229(db_path, id_societe, montant, annee, id_depense=None):
    """Documentation retirée de la version publique."""
    id_depense = id_depense or f'DEP-P229-{id_societe}-{annee}'
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO depenses "
        "(id_depense, date_depense, categorie, libelle, montant, id_societe, "
        " recuperable, archive) "
        "VALUES (?, ?, 'Charges de copropriété', 'Appels de provisions syndic', "
        "?, ?, 0, 0)",
        (id_depense, f'{annee}-06-30', montant, id_societe))
    conn.commit()
    conn.close()

def _seed_locataire_normal_avec_flux(db_path, id_societe, suffixe, nom, mois,
                                      loyer_hc=70000, charges=6000, encaisse=None):
    """Documentation retirée de la version publique."""
    if encaisse is None:
        encaisse = loyer_hc + charges
    id_bien = f'BIEN-Q3-{suffixe}'
    id_loc = f'LOC-Q3-{suffixe}'
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO biens "
        "(id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
        " surface_m2, statut_bien, archive) "
        "VALUES (?, ?, ?, 70000, 6000, 45.0, 'Loué', 0)",
        (id_bien, id_societe, f'{suffixe} rue Normale'))
    conn.execute(
        "INSERT OR IGNORE INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, charges_actuelles) "
        "VALUES (?, ?, ?, '2023-01-01', '', 'Actif', 70000, 6000, 70000, 70000, 6000)",
        (id_loc, nom, id_bien))
    conn.execute(
        "INSERT INTO flux_financiers "
        "(id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
        " charges_appelees, total_appele, total_encaisse_reel, archive) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
        (f'FLUX-{id_loc}-{mois}', mois, id_loc, loyer_hc, charges,
         loyer_hc + charges, encaisse))
    conn.commit()
    conn.close()
    return id_loc, id_bien

def _seed_locataire_orphelin_avec_flux(db_path, cause, suffixe, nom, mois,
                                        loyer_hc=50000, charges=5000, encaisse=None):
    """Documentation retirée de la version publique."""
    if encaisse is None:
        encaisse = loyer_hc + charges
    id_loc = f'LOC-ORPH-{suffixe}'
    conn = sqlite3.connect(db_path)

    if cause == 'null':
        id_bien_affecte = None
    elif cause == 'vide':
        id_bien_affecte = ''
    elif cause == 'bien_inexistant':
        id_bien_affecte = f'BIEN-INEXISTANT-{suffixe}'
    elif cause == 'bien_sans_societe':
        id_bien_affecte = f'BIEN-SANS-SOC-{suffixe}'
        conn.execute(
            "INSERT OR IGNORE INTO biens "
            "(id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
            " surface_m2, statut_bien, archive) "
            "VALUES (?, '', ?, 70000, 6000, 45.0, 'Loué', 0)",
            (id_bien_affecte, f'{suffixe} rue Sans Societe'))
    else:
        raise ValueError(cause)

    conn.execute(
        "INSERT INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, charges_actuelles) "
        "VALUES (?, ?, ?, '2023-01-01', '', 'Actif', 70000, 6000, 70000, 70000, 6000)",
        (id_loc, nom, id_bien_affecte))
    conn.execute(
        "INSERT INTO flux_financiers "
        "(id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
        " charges_appelees, total_appele, total_encaisse_reel, archive) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
        (f'FLUX-{id_loc}-{mois}', mois, id_loc, loyer_hc, charges,
         loyer_hc + charges, encaisse))
    conn.commit()
    conn.close()
    return id_loc

def _seed_regularisation(db_path, id_societe, suffixe, nom, annee_exercice,
                          id_bien_affecte='__AUTO__', total_decompte_syndic=0,
                          lignes=None):
    """Documentation retirée de la version publique."""
    id_loc = f'LOC-REG-{suffixe}'
    id_reg = f'REG-{annee_exercice}-{id_loc}'
    conn = sqlite3.connect(db_path)

    if id_bien_affecte == '__AUTO__':
        id_bien_affecte = f'BIEN-REG-{suffixe}'
        conn.execute(
            "INSERT OR IGNORE INTO biens "
            "(id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
            " surface_m2, statut_bien, archive) "
            "VALUES (?, ?, ?, 70000, 6000, 45.0, 'Loué', 0)",
            (id_bien_affecte, id_societe, f'{suffixe} rue du Décompte'))

    conn.execute(
        "INSERT OR IGNORE INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, charges_actuelles) "
        "VALUES (?, ?, ?, '2023-01-01', '', 'Actif', 70000, 6000, 70000, 70000, 6000)",
        (id_loc, nom, id_bien_affecte))
    conn.execute(
        "INSERT OR IGNORE INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
        " statut, notes, archive, total_decompte_syndic) "
        "VALUES (?, ?, ?, 72000, 90000, 18000, 'Régularisé', '', 0, ?)",
        (id_reg, annee_exercice, id_loc, total_decompte_syndic))
    for ordre, (poste, quote_part, recuperable) in enumerate(lignes or []):
        if recuperable is None:
            conn.execute(
                "INSERT INTO regularisation_lignes "
                "(id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
                " montant_total_syndic, quote_part_locataire, notes) "
                "VALUES (?, ?, ?, 0, '', NULL, ?, ?, '')",
                (id_reg, ordre, poste, quote_part * 10, quote_part))
        else:
            conn.execute(
                "INSERT INTO regularisation_lignes "
                "(id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
                " montant_total_syndic, quote_part_locataire, notes) "
                "VALUES (?, ?, ?, 0, '', ?, ?, ?, '')",
                (id_reg, ordre, poste, recuperable, quote_part * 10, quote_part))
    conn.commit()
    conn.close()
    return id_reg

def _proposition(id_societe, annee_declaration):
    from db.fiscal.refs_2072 import calculer_proposition_reintegration_copro
    return calculer_proposition_reintegration_copro(id_societe, annee_declaration)

def _enregistrer_saisie(id_societe, annee_declaration, montant_cents):
    from db.fiscal.refs_2072 import enregistrer_reintegration_copro
    enregistrer_reintegration_copro(id_societe, annee_declaration, montant_cents,
                                     notes='', detail=None)

ANNEE_DECLARATION = 2026
ANNEE_EXERCICE = 2025

def _q3a_scenario(db_test, id_societe, cause):
    """Documentation retirée de la version publique."""
    from db.fiscal.synthese_2044 import get_synthese_2044
    _seed_societe(db_test, id_societe)
    _seed_locataire_normal_avec_flux(
        db_test, id_societe, cause, 'Normal Norbert', '2025-06',
        loyer_hc=70000, charges=6000, encaisse=76000)
    _seed_locataire_orphelin_avec_flux(
        db_test, cause, cause, 'Orphelin Oscar', '2025-06',
        loyer_hc=50000, charges=5000, encaisse=55000)
    return get_synthese_2044(id_societe, 2025)

def test_q3a_locataire_id_bien_affecte_null(db_test):
    """Documentation retirée de la version publique."""
    synth = _q3a_scenario(db_test, 'SOC-Q3A-NULL', 'null')

    assert synth['lignes']['211']['montant'] == 70000, (
        "le loyer de l'orphelin a contamine la ligne 211 de la societe"
    )
    assert synth['flux_sans_bien']['loyers_bruts'] == 50000, (
        "le flux orphelin n'est pas chiffre, ou pas au bon montant"
    )
    assert synth['flux_sans_bien']['nb_locataires'] == 1
    assert synth['flux_sans_bien']['locataires'][0]['identite_complete'] == 'Orphelin Oscar'

def test_q3a_locataire_id_bien_affecte_vide(db_test):
    """Documentation retirée de la version publique."""
    synth = _q3a_scenario(db_test, 'SOC-Q3A-VIDE', 'vide')

    assert synth['lignes']['211']['montant'] == 70000
    assert synth['flux_sans_bien']['loyers_bruts'] == 50000
    assert synth['flux_sans_bien']['provisions'] == 5000
    assert synth['flux_sans_bien']['nb_locataires'] == 1

def test_q3a_id_bien_affecte_pointe_bien_inexistant(db_test):
    """Documentation retirée de la version publique."""
    synth = _q3a_scenario(db_test, 'SOC-Q3A-INEXISTANT', 'bien_inexistant')

    assert synth['lignes']['211']['montant'] == 70000
    assert synth['flux_sans_bien']['loyers_bruts'] == 50000
    assert synth['flux_sans_bien']['nb_locataires'] == 1

def test_q3a_bien_existant_mais_societe_vide(db_test):
    """Documentation retirée de la version publique."""
    synth = _q3a_scenario(db_test, 'SOC-Q3A-SANSSOC', 'bien_sans_societe')

    assert synth['lignes']['211']['montant'] == 70000
    assert synth['flux_sans_bien']['loyers_bruts'] == 50000
    assert synth['flux_sans_bien']['nb_locataires'] == 1

def test_q3a_nb_locaux_inchange_local_orphelin_compte_a_part(db_test):
    """Documentation retirée de la version publique."""
    synth = _q3a_scenario(db_test, 'SOC-Q3A-NBLOCAUX', 'null')

    assert synth['nb_locaux'] == 1, (
        "nb_locaux a bouge : le local orphelin a ete compte comme un bien reel"
    )
    assert synth['lignes']['222']['montant'] == 2000
    assert synth['flux_sans_bien']['nb_locataires'] == 1, (
        "le local orphelin n'est compte nulle part : il devrait etre compte "
        "A PART, dans flux_sans_bien"
    )

def test_q3b_regularisation_orpheline_chiffree_sans_bouger_le_calcul(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q3B'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)

    _seed_regularisation(
        db_test, id_societe, 'NORMAL', 'Normal Norbert', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 40000, 0)])

    id_reg_orph = _seed_regularisation(
        db_test, id_societe, 'ORPH', 'Orphelin Oscar', ANNEE_EXERCICE,
        id_bien_affecte=None,
        lignes=[('Ravalement (art. 606)', 15000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    assert res['p229'] == 500000
    assert res['rnr'] == 40000, (
        "le RNR de l'orpheline (15000) a ete ajoute au RNR de la societe"
    )
    assert res['proposition'] == 500000 - 40000, (
        "la proposition a change de valeur a cause de l'orpheline"
    )

    orphelins = res['regularisations_sans_societe']
    assert len(orphelins) == 1, orphelins
    assert orphelins[0]['id_reg'] == id_reg_orph
    assert orphelins[0]['locataire'] == 'Orphelin Oscar'
    assert orphelins[0]['rnr_non_compte'] == 15000

    noms = [o['locataire'] for o in orphelins]
    assert 'Normal Norbert' not in noms, (
        "une regularisation rattachee a une societe est nommee comme orpheline"
    )

def test_q3b_fonds_travaux_alur_exclu_du_rnr_non_compte(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q3B-ALUR'
    _seed_societe(db_test, id_societe)
    id_reg_orph = _seed_regularisation(
        db_test, id_societe, 'ORPH', 'Orphelin Oscar', ANNEE_EXERCICE,
        id_bien_affecte='',
        lignes=[
            ('Fonds travaux ALUR', 30000, 0),
            ('Ravalement (art. 606)', 20000, 0),
        ])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    orphelins = res['regularisations_sans_societe']
    assert len(orphelins) == 1
    assert orphelins[0]['id_reg'] == id_reg_orph
    assert orphelins[0]['rnr_non_compte'] == 20000, (
        "le fonds travaux ALUR (30000) n'est pas exclu de rnr_non_compte, "
        "ou le poste normal (20000) a ete efface par erreur"
    )

def test_q3b_orphelin_visible_meme_sans_regularisation_propre_a_la_societe(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q3B-SEULE-ORPH'
    _seed_societe(db_test, id_societe)
    id_reg_orph = _seed_regularisation(
        db_test, id_societe, 'SEULORPH', 'Seul Orphelin', ANNEE_EXERCICE,
        id_bien_affecte='', lignes=[('Ravalement (art. 606)', 12000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    assert res['proposition'] is None, (
        "cette societe ne devrait avoir AUCUNE regularisation a elle : "
        "le test ne porte plus sur la branche de sortie anticipee"
    )
    orphelins = res['regularisations_sans_societe']
    assert len(orphelins) == 1, (
        "le temoin orphelin est absent sur la branche de sortie anticipee"
    )
    assert orphelins[0]['id_reg'] == id_reg_orph
    assert orphelins[0]['rnr_non_compte'] == 12000

def test_q4_ventilation_partielle_signalee_rnr_inchange(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4-PARTIEL'
    _seed_societe(db_test, id_societe)
    id_reg = _seed_regularisation(
        db_test, id_societe, 'PARTIEL', 'Partiel Paul', ANNEE_EXERCICE,
        total_decompte_syndic=500000,
        lignes=[('ascenseur', 10000, 1)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    assert res['rnr'] == 0, "une ligne RECUPERABLE a contribue au RNR"
    incomplets = res['regularisations_ventilation_incomplete']
    assert len(incomplets) == 1, incomplets
    assert incomplets[0]['id_reg'] == id_reg
    assert incomplets[0]['total_decompte'] == 500000
    assert incomplets[0]['somme_qp_recuperable'] == 10000
    assert incomplets[0]['ecart'] == 490000, (
        "l'ecart n'est pas 4900 EUR (500000 - 10000, en centimes)"
    )
    assert incomplets[0]['sens'] == 'insuffisante', (
        "la somme ventilee (100 EUR) est INFERIEURE au decompte (5000 EUR) : "
        "le sens doit etre 'insuffisante', pas 'excedentaire'"
    )

def test_q4_ecart_099_euro_est_sous_le_plancher(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4-99C'
    _seed_societe(db_test, id_societe)
    _seed_regularisation(
        db_test, id_societe, 'S99', 'Seuil Simone', ANNEE_EXERCICE,
        total_decompte_syndic=100000,
        lignes=[('ascenseur', 99901, 1)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    assert res['regularisations_ventilation_incomplete'] == [], (
        "un ecart de 99 centimes (0,99 EUR) declenche le temoin : le "
        "plancher n'est pas strict"
    )

def test_q4_ecart_101_euro_declenche_le_temoin(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4-101C'
    _seed_societe(db_test, id_societe)
    id_reg = _seed_regularisation(
        db_test, id_societe, 'S101', 'Seuil Sylvain', ANNEE_EXERCICE,
        total_decompte_syndic=100000,
        lignes=[('ascenseur', 99899, 1)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    incomplets = res['regularisations_ventilation_incomplete']
    assert len(incomplets) == 1
    assert incomplets[0]['id_reg'] == id_reg
    assert incomplets[0]['ecart'] == 101
    assert incomplets[0]['sens'] == 'insuffisante'

def test_q4_sur_ventilation_signalee_sens_excedentaire(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4-EXCEDENT'
    _seed_societe(db_test, id_societe)
    id_reg = _seed_regularisation(
        db_test, id_societe, 'EXCEDENT', 'Excedent Eric', ANNEE_EXERCICE,
        total_decompte_syndic=10000,
        lignes=[('ascenseur', 50000, 1)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    incomplets = res['regularisations_ventilation_incomplete']
    assert len(incomplets) == 1, incomplets
    assert incomplets[0]['id_reg'] == id_reg
    assert incomplets[0]['total_decompte'] == 10000
    assert incomplets[0]['somme_qp_recuperable'] == 50000
    assert incomplets[0]['ecart'] == 40000
    assert incomplets[0]['sens'] == 'excedentaire', (
        "une somme ventilee SUPERIEURE au decompte est signalee comme "
        "'insuffisante' : la cause est fausse et le conseil qui en decoule "
        "aggraverait l'ecart au lieu de le resorber"
    )

def test_q4_total_decompte_syndic_zero_neutralise_le_temoin(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4-ZERO'
    _seed_societe(db_test, id_societe)
    _seed_regularisation(
        db_test, id_societe, 'ZERO', 'Zero Zoe', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('ascenseur', 999999, 1)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    assert res['regularisations_ventilation_incomplete'] == [], (
        "total_decompte_syndic=0 (non renseigne) declenche quand meme le temoin"
    )

def test_q4_absent_sans_aucune_ligne_d3_present_jamais_les_deux(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4-VIDE'
    _seed_societe(db_test, id_societe)
    id_reg = _seed_regularisation(
        db_test, id_societe, 'VIDE', 'Vide Victor', ANNEE_EXERCICE,
        total_decompte_syndic=500000, lignes=None)

    res = _proposition(id_societe, ANNEE_DECLARATION)

    sans_vent_ids = [r['id_reg'] for r in res['regularisations_sans_ventilation']]
    incomplets_ids = [r['id_reg'] for r in res['regularisations_ventilation_incomplete']]
    assert id_reg in sans_vent_ids, "le temoin D3 (aucune ventilation) ne se declenche plus"
    assert id_reg not in incomplets_ids, (
        "les deux bandeaux se cumulent sur la meme regularisation : "
        "l'avertissement devient inactionnable"
    )

def test_q4_ligne_recuperable_null_compte_comme_recuperable(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4-NULL'
    _seed_societe(db_test, id_societe)
    id_reg = _seed_regularisation(
        db_test, id_societe, 'NUL', 'Nulle Nadine', ANNEE_EXERCICE,
        total_decompte_syndic=10000,
        lignes=[('ascenseur', 10000, None)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    incomplets_ids = [r['id_reg'] for r in res['regularisations_ventilation_incomplete']]
    assert id_reg not in incomplets_ids, (
        "la ligne a recuperable NULL n'est pas comptee comme recuperable : "
        "l'ecart est calcule a tort comme si la ligne etait absente de la somme"
    )

TESTID_Q3A = 'fiscal-2072-flux-sans-bien'
TESTID_Q3B = 'fiscal-2072-reintegration-regs-sans-societe'
TESTID_Q4 = 'fiscal-2072-reintegration-ventilation-incomplete'
TESTID_Q4_BADGE = 'fiscal-2072-reg-ventilation-incomplete'
TESTID_SECTION_REINTEGRATION = 'fiscal-2072-reintegration-section'

RE_BALISE_A = re.compile(r'<a[\s/>]', re.IGNORECASE)

def _balise_portant(html, testid):
    """Documentation retirée de la version publique."""
    i = html.index(testid)
    return html[html.rfind('<', 0, i):html.index('>', i) + 1]

def _ecran(app_test, id_societe, annee):
    resp = app_test.get(f'/fiscal/2072/{id_societe}?annee={annee}')
    assert resp.status_code == 200, (
        "la route a redirige : la societe n'est peut-etre pas au regime IR"
    )
    return resp.get_data(as_text=True)

def _bloc_testid(html, testid):
    """Documentation retirée de la version publique."""
    i = html.index(testid)
    debut = html.rfind('<div', 0, i)
    fin = html.index('</div>', i)
    return html[debut:fin]

def _contenu_span(html, testid):
    """Documentation retirée de la version publique."""
    i = html.index(testid)
    return html[html.index('>', i) + 1:html.index('</span>', i)]

FRAGMENT_INSUFFISANTE = 'INFÉRIEURE au décompte'
FRAGMENT_EXCEDENTAIRE = 'SUPÉRIEURE au décompte'

FRAGMENT_CONSEIL_COMPLETER = 'complétez la ventilation'

def test_ecran_ventilation_insuffisante_conseille_completer_pas_corriger(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4-ECRAN-INSUFFISANTE'
    _seed_societe(db_test, id_societe)
    _seed_regularisation(
        db_test, id_societe, 'ECRANINSUF', 'Insuffisant Igor', ANNEE_EXERCICE,
        total_decompte_syndic=500000,
        lignes=[('ascenseur', 10000, 1)])

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    bloc_bandeau = _bloc_testid(html, TESTID_Q4)
    bandeau_normalise = ' '.join(bloc_bandeau.split()).lower()
    assert FRAGMENT_INSUFFISANTE.lower() in bandeau_normalise, (
        "le bandeau ne dit pas que la somme ventilee est INFERIEURE au "
        f"decompte : {bloc_bandeau!r}"
    )
    assert FRAGMENT_EXCEDENTAIRE.lower() not in bandeau_normalise, (
        "le bandeau porte AUSSI le conseil de l'autre sens, alors qu'un "
        "seul sens est mesure ici"
    )
    assert FRAGMENT_CONSEIL_COMPLETER in bandeau_normalise, (
        f"le geste conseille (completer la ventilation) est absent : {bloc_bandeau!r}"
    )

    assert TESTID_Q4_BADGE not in html, "le badge par ligne est revenu a l'ecran"

def test_ecran_ventilation_excedentaire_conseille_corriger_pas_completer(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4-ECRAN-EXCEDENT'
    _seed_societe(db_test, id_societe)
    _seed_regularisation(
        db_test, id_societe, 'ECRANEXCED', 'Excedent Emile', ANNEE_EXERCICE,
        total_decompte_syndic=10000,
        lignes=[('ascenseur', 50000, 1)])

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    bloc_bandeau = _bloc_testid(html, TESTID_Q4)
    bandeau_normalise = ' '.join(bloc_bandeau.split()).lower()
    assert FRAGMENT_EXCEDENTAIRE.lower() in bandeau_normalise, (
        "le bandeau ne dit pas que la somme ventilee est SUPERIEURE au "
        f"decompte : {bloc_bandeau!r}"
    )
    assert FRAGMENT_INSUFFISANTE.lower() not in bandeau_normalise, (
        "le bandeau porte AUSSI le conseil de l'autre sens, alors qu'un "
        "seul sens est mesure ici"
    )
    assert FRAGMENT_CONSEIL_COMPLETER not in bandeau_normalise, (
        f"le bandeau conseille de COMPLETER une ventilation deja "
        f"excedentaire : ce conseil aggraverait l'ecart : {bloc_bandeau!r}"
    )

    assert TESTID_Q4_BADGE not in html, "le badge par ligne est revenu a l'ecran"

def test_ecran_ventilation_deux_sens_dans_le_meme_bandeau_conseil_attache_au_bon_locataire(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4-MIXTE'
    _seed_societe(db_test, id_societe)

    _seed_regularisation(
        db_test, id_societe, 'BEXCED', 'Mixte Bernard', ANNEE_EXERCICE,
        total_decompte_syndic=10000,
        lignes=[('ascenseur', 50000, 1)])
    _seed_regularisation(
        db_test, id_societe, 'AINSUF', 'Mixte Alice', ANNEE_EXERCICE,
        total_decompte_syndic=500000,
        lignes=[('ascenseur', 10000, 1)])

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    bloc_bandeau = _bloc_testid(html, TESTID_Q4)
    bandeau_normalise = ' '.join(bloc_bandeau.split())

    assert 'Mixte Alice' in bandeau_normalise and 'Mixte Bernard' in bandeau_normalise, (
        f"les deux regularisations ne sont pas toutes les deux dans le "
        f"bandeau : {bandeau_normalise!r}"
    )
    i_alice = bandeau_normalise.index('Mixte Alice')
    i_bernard = bandeau_normalise.index('Mixte Bernard')
    assert i_alice < i_bernard, (
        "l'ordre de rendu n'est plus AINSUF avant BEXCED (ORDER BY "
        "rc.id_reg) : ce test suppose cet ordre pour decouper le bandeau "
        "en deux segments, il ne prouve plus rien si l'hypothese est fausse"
    )

    segment_alice = bandeau_normalise[i_alice:i_bernard].lower()
    segment_bernard = bandeau_normalise[i_bernard:].lower()

    assert FRAGMENT_INSUFFISANTE.lower() in segment_alice, (
        f"le conseil 'insuffisante' n'est pas rattache a Alice : {segment_alice!r}"
    )
    assert FRAGMENT_CONSEIL_COMPLETER in segment_alice, (
        f"le geste 'completer' n'est pas rattache a Alice : {segment_alice!r}"
    )
    assert FRAGMENT_EXCEDENTAIRE.lower() not in segment_alice, (
        f"le conseil de Bernard (excedentaire) deborde sur le segment "
        f"d'Alice — les deux conseils sont peut-etre confondus : {segment_alice!r}"
    )

    assert FRAGMENT_EXCEDENTAIRE.lower() in segment_bernard, (
        f"le conseil 'excedentaire' n'est pas rattache a Bernard : {segment_bernard!r}"
    )
    assert FRAGMENT_INSUFFISANTE.lower() not in segment_bernard, (
        f"le conseil d'Alice (insuffisante) deborde sur le segment de "
        f"Bernard — les deux conseils sont peut-etre INTERVERTIS : {segment_bernard!r}"
    )
    assert FRAGMENT_CONSEIL_COMPLETER not in segment_bernard, (
        f"Bernard (excedentaire) recoit le conseil de completer la "
        f"ventilation deja excedentaire — ce conseil aggraverait son "
        f"ecart : {segment_bernard!r}"
    )

    assert TESTID_Q4_BADGE not in html, (
        "les badges par ligne sont revenus a l'ecran"
    )

def test_ecran_trois_bandeaux_presents_et_chiffres(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ECRAN-FULL'
    _seed_societe(db_test, id_societe)

    _seed_locataire_orphelin_avec_flux(
        db_test, 'null', 'ECRANQ3A', 'Ecran Orphelin', f'{ANNEE_DECLARATION}-06',
        loyer_hc=50000, charges=5000, encaisse=55000)

    _seed_regularisation(
        db_test, id_societe, 'ECRANQ3B', 'Ecran Orphelin Reg', ANNEE_EXERCICE,
        id_bien_affecte=None, lignes=[('Ravalement (art. 606)', 15000, 0)])

    _seed_regularisation(
        db_test, id_societe, 'ECRANQ4', 'Ecran Partiel', ANNEE_EXERCICE,
        total_decompte_syndic=500000, lignes=[('ascenseur', 10000, 1)])

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    assert html.count(TESTID_Q3A) == 1, "bandeau Q3a absent ou duplique"
    assert html.count(TESTID_Q3B) == 1, "bandeau Q3b absent ou duplique"
    assert html.count(TESTID_Q4) == 1, "bandeau Q4 absent ou duplique"

    assert TESTID_Q4_BADGE not in html, "le badge par ligne Q4 est revenu a l'ecran"

    bandeau_q3a = _balise_portant(html, TESTID_Q3A)
    assert 'alert-warning' in bandeau_q3a
    zone_q3a = html[html.index(TESTID_Q3A):html.index(TESTID_Q3A) + 600]
    assert 'Ecran Orphelin' in zone_q3a
    assert '500,00' in zone_q3a or '500' in zone_q3a

    zone_q3b = html[html.index(TESTID_Q3B):html.index(TESTID_Q3B) + 600]
    assert 'Ecran Orphelin Reg' in zone_q3b
    assert '150,00' in zone_q3b

    zone_q4 = html[html.index(TESTID_Q4):html.index(TESTID_Q4) + 600]
    assert 'Ecran Partiel' in zone_q4
    assert '4' in zone_q4

def test_ecran_trois_bandeaux_absents_quand_temoins_vides(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ECRAN-CLEAN'
    _seed_societe(db_test, id_societe)
    _seed_regularisation(
        db_test, id_societe, 'CLEAN', 'Propre Patricia', ANNEE_EXERCICE,
        total_decompte_syndic=10000,
        lignes=[('ascenseur', 10000, 1)])

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    assert TESTID_Q3A not in html
    assert TESTID_Q3B not in html
    assert TESTID_Q4 not in html
    assert TESTID_Q4_BADGE not in html

    assert TESTID_SECTION_REINTEGRATION in html
    assert 'fiscal-2072-reintegration-form' in html
    assert 'fiscal-2072-reintegration-proposition' not in html

def test_ecran_bandeau_q3a_est_hors_section_reintegration(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ECRAN-Q3A-POSITION'
    _seed_societe(db_test, id_societe)
    _seed_locataire_orphelin_avec_flux(
        db_test, 'vide', 'POSQ3A', 'Position Paulette', f'{ANNEE_DECLARATION}-03',
        loyer_hc=50000, charges=5000, encaisse=55000)

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    assert TESTID_Q3A in html
    assert TESTID_SECTION_REINTEGRATION in html
    i_q3a = html.index(TESTID_Q3A)
    i_section = html.index(TESTID_SECTION_REINTEGRATION)
    assert i_q3a < i_section, (
        "le bandeau Q3a est apparu APRES l'ouverture de la section "
        "reintegration : il n'est plus 'en tete du tableau des lignes 2072'"
    )

FRAGMENT_DIVERGENCE = 'diffère de la'

CLES_NEUTRALISATION = (
    'divergence_neutralisee_par_ventilation_incomplete',
    'divergence_neutralisee_par_sans_ventilation',
    'divergence_neutralisee_par_rnr_quote_parts_absentes',
)

def _divergence_neutralisee(synth):
    """Documentation retirée de la version publique."""
    return any(synth[cle] for cle in CLES_NEUTRALISATION)

def test_divergence_neutralisee_par_ventilation_incomplete(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-DIVERGENCE-Q4'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'DIVQ4', 'Divergent Denis', ANNEE_EXERCICE,
        total_decompte_syndic=500000,
        lignes=[('ascenseur', 10000, 1)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 300000)

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    assert TESTID_Q4 in html, "le bandeau Q4 a disparu"
    assert FRAGMENT_DIVERGENCE not in html, (
        "l'ecran reproche au bailleur un ecart alors que Q4 (ventilation "
        "incomplete) aurait du neutraliser l'alerte de divergence"
    )

def test_divergence_reste_signalee_malgre_orphelin_sans_societe(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-DIVERGENCE-Q3B'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)

    _seed_regularisation(
        db_test, id_societe, 'DIVQ3B', 'Divergent Denise', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 40000, 0)])

    _seed_regularisation(
        db_test, id_societe, 'DIVQ3B-ORPH', 'Orphelin Ophelie', ANNEE_EXERCICE,
        id_bien_affecte='', lignes=[('Ravalement (art. 606)', 15000, 0)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 100000)

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    assert TESTID_Q3B in html, "le bandeau Q3b a disparu"

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 100000, "la saisie n'a pas ete relue"
    assert not _divergence_neutralisee(synth), (
        "la divergence a ete neutralisee par un orphelin qui n'a "
        "pourtant aucune incidence sur le calcul de CETTE societe"
    )

def test_d5_docstring_et_commentaire_ne_revendiquent_plus_une_jointure_identique():
    """Documentation retirée de la version publique."""
    from db.fiscal import refs_2072
    doc = refs_2072.calculer_proposition_reintegration_copro.__doc__ or ''
    doc_normalise = ' '.join(doc.split())

    assert 'IDENTIQUE' not in doc, (
        "le mot IDENTIQUE subsiste dans le docstring : l'affirmation "
        "trompeuse n'a pas ete corrigee"
    )
    FRAGMENT_D5 = 'le jumeau fait un LEFT JOIN et renvoie explicitement None'
    assert FRAGMENT_D5 in doc_normalise, (
        f"la phrase qui dit la verite (LEFT JOIN du jumeau vs INNER JOIN "
        f"ici) a disparu du docstring : {doc!r}"
    )
    assert 'resoudre_cible_depense_regularisation' in doc

def _seed_flux_locataire_disparu(db_path, id_locataire_fantome, mois,
                                  loyer_hc=40000, charges=4000, encaisse=None):
    """Documentation retirée de la version publique."""
    if encaisse is None:
        encaisse = loyer_hc + charges
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO flux_financiers "
        "(id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
        " charges_appelees, total_appele, total_encaisse_reel, archive) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
        (f'FLUX-{id_locataire_fantome}-{mois}', mois, id_locataire_fantome,
         loyer_hc, charges, loyer_hc + charges, encaisse))
    conn.commit()
    conn.close()

def _seed_regularisation_locataire_disparu(db_path, suffixe, annee_exercice,
                                            total_decompte_syndic=0, lignes=None):
    """Documentation retirée de la version publique."""
    id_loc = f'LOC-FANTOME-{suffixe}'
    id_reg = f'REG-{annee_exercice}-{id_loc}'
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
        " statut, notes, archive, total_decompte_syndic) "
        "VALUES (?, ?, ?, 72000, 90000, 18000, 'Régularisé', '', 0, ?)",
        (id_reg, annee_exercice, id_loc, total_decompte_syndic))
    for ordre, (poste, quote_part, recuperable) in enumerate(lignes or []):
        conn.execute(
            "INSERT INTO regularisation_lignes "
            "(id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
            " montant_total_syndic, quote_part_locataire, notes) "
            "VALUES (?, ?, ?, 0, '', ?, ?, ?, '')",
            (id_reg, ordre, poste, recuperable, quote_part * 10, quote_part))
    conn.commit()
    conn.close()
    return id_reg, id_loc

def _seed_regularisation_orpheline_cause(db_path, cause, suffixe, nom, annee_exercice,
                                          lignes=None, total_decompte_syndic=0):
    """Documentation retirée de la version publique."""
    id_loc = f'LOC-REGORPH-{suffixe}'
    id_reg = f'REG-{annee_exercice}-{id_loc}'
    conn = sqlite3.connect(db_path)

    if cause == 'null':
        id_bien_affecte = None
    elif cause == 'vide':
        id_bien_affecte = ''
    elif cause == 'bien_inexistant':
        id_bien_affecte = f'BIEN-REGORPH-INEXISTANT-{suffixe}'
    elif cause == 'bien_sans_societe':
        id_bien_affecte = f'BIEN-REGORPH-SANSSOC-{suffixe}'
        conn.execute(
            "INSERT OR IGNORE INTO biens "
            "(id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
            " surface_m2, statut_bien, archive) "
            "VALUES (?, '', ?, 70000, 6000, 45.0, 'Loué', 0)",
            (id_bien_affecte, f'{suffixe} rue Sans Societe'))
    else:
        raise ValueError(cause)

    conn.execute(
        "INSERT INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, charges_actuelles) "
        "VALUES (?, ?, ?, '2023-01-01', '', 'Actif', 70000, 6000, 70000, 70000, 6000)",
        (id_loc, nom, id_bien_affecte))
    conn.execute(
        "INSERT OR IGNORE INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
        " statut, notes, archive, total_decompte_syndic) "
        "VALUES (?, ?, ?, 72000, 90000, 18000, 'Régularisé', '', 0, ?)",
        (id_reg, annee_exercice, id_loc, total_decompte_syndic))
    for ordre, (poste, quote_part, recuperable) in enumerate(lignes or []):
        conn.execute(
            "INSERT INTO regularisation_lignes "
            "(id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
            " montant_total_syndic, quote_part_locataire, notes) "
            "VALUES (?, ?, ?, 0, '', ?, ?, ?, '')",
            (id_reg, ordre, poste, recuperable, quote_part * 10, quote_part))
    conn.commit()
    conn.close()
    return id_reg

def test_r1_orpheline_sans_aucune_ligne_distincte_d_orpheline_ventilee_a_zero(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q3B-R1'
    _seed_societe(db_test, id_societe)
    id_reg_vide = _seed_regularisation(
        db_test, id_societe, 'R1VIDE', 'Vide Ginette', ANNEE_EXERCICE,
        id_bien_affecte=None, lignes=None)
    id_reg_connu = _seed_regularisation(
        db_test, id_societe, 'R1CONNU', 'Connu Gaston', ANNEE_EXERCICE,
        id_bien_affecte='', lignes=[('ordures_menageres', 5000, 1)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    orphelins = {o['id_reg']: o for o in res['regularisations_sans_societe']}

    assert orphelins[id_reg_vide]['rnr_non_compte'] == 0
    assert orphelins[id_reg_vide]['sans_ventilation'] is True, (
        "une orpheline SANS AUCUNE ligne n'est pas distinguee d'une "
        "orpheline ventilee a 0 : le 0 INCONNU est confondu avec le 0 CONNU"
    )
    assert orphelins[id_reg_vide]['nb_lignes_retenues'] == 0

    assert orphelins[id_reg_connu]['rnr_non_compte'] == 0
    assert orphelins[id_reg_connu]['sans_ventilation'] is False, (
        "une orpheline VENTILEE (une ligne recuperable saisie) est signalee "
        "comme 'sans ventilation' alors que le decompte a bien ete saisi"
    )

def test_r1_ecran_q3b_distingue_montant_connu_et_ventilation_non_saisie(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ECRAN-R1'
    _seed_societe(db_test, id_societe)
    _seed_regularisation(
        db_test, id_societe, 'R1ECRANVIDE', 'EcranVide Ginette', ANNEE_EXERCICE,
        id_bien_affecte=None, lignes=None)

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    bloc_q3b = ' '.join(_bloc_testid(html, TESTID_Q3B).split())
    assert '0,00' not in bloc_q3b, (
        f"le bandeau affiche '0,00 €' pour une regularisation JAMAIS "
        f"ventilee, comme si ce zero etait une mesure : {bloc_q3b!r}"
    )
    assert 'inconnu' in bloc_q3b.lower(), (
        f"le bandeau ne dit pas que le montant est INCONNU : {bloc_q3b!r}"
    )

def test_r2_q3a_locataire_lui_meme_disparu_cinquieme_cause(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.synthese_2044 import get_synthese_2044
    id_societe = 'SOC-Q3A-R2-DISPARU'
    _seed_societe(db_test, id_societe)
    _seed_locataire_normal_avec_flux(
        db_test, id_societe, 'R2', 'Normal Norbert', '2025-06',
        loyer_hc=70000, charges=6000, encaisse=76000)
    _seed_flux_locataire_disparu(
        db_test, 'LOC-FANTOME-R2', '2025-06', loyer_hc=40000, charges=4000, encaisse=44000)

    synth = get_synthese_2044(id_societe, 2025)

    assert synth['lignes']['211']['montant'] == 70000, (
        "le loyer du locataire disparu a contamine la ligne 211 de la societe"
    )
    assert synth['flux_sans_bien']['loyers_bruts'] == 40000, (
        "le flux du locataire disparu n'est pas compte dans le temoin orphelin"
    )
    noms = [l['identite_complete'] for l in synth['flux_sans_bien']['locataires']]
    assert 'None' not in noms, (
        "le nom du locataire disparu s'affiche comme le mot litteral 'None'"
    )
    assert any(n and 'supprim' in n.lower() for n in noms), (
        "aucun libelle de repli lisible n'est fourni pour le locataire disparu"
    )

def test_r2_q3b_locataire_lui_meme_disparu_cinquieme_cause(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q3B-R2-DISPARU'
    _seed_societe(db_test, id_societe)
    id_reg_fantome, _id_loc = _seed_regularisation_locataire_disparu(
        db_test, 'Q3BR2', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 25000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    orphelins = {o['id_reg']: o for o in res['regularisations_sans_societe']}
    assert id_reg_fantome in orphelins, (
        "la regularisation dont le locataire a disparu n'est pas comptee "
        "comme orpheline"
    )
    assert orphelins[id_reg_fantome]['rnr_non_compte'] == 25000
    assert orphelins[id_reg_fantome]['locataire'] != 'None', (
        "le nom du locataire disparu s'affiche comme le mot litteral 'None'"
    )
    assert res['rnr'] == 0, "la regularisation orpheline a contamine le RNR de la societe"

def test_r3_q3a_bien_pointe_societe_fantome_sixieme_cause(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.synthese_2044 import get_synthese_2044
    id_societe = 'SOC-Q3A-R3-FANTOME'
    _seed_societe(db_test, id_societe)
    _seed_locataire_normal_avec_flux(
        db_test, id_societe, 'R3', 'Normal Norbert', '2025-06',
        loyer_hc=70000, charges=6000, encaisse=76000)

    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO biens "
        "(id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
        " surface_m2, statut_bien, archive) "
        "VALUES ('BIEN-FANTOME-R3', 'SOC-FANTOME-INCONNUE', 'Rue Fantome', "
        " 70000, 6000, 45.0, 'Loué', 0)")
    conn.execute(
        "INSERT INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, charges_actuelles) "
        "VALUES ('LOC-FANTOME-R3', 'Fantome Fernande', 'BIEN-FANTOME-R3', "
        " '2023-01-01', '', 'Actif', 70000, 6000, 70000, 70000, 6000)")
    conn.execute(
        "INSERT INTO flux_financiers "
        "(id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
        " charges_appelees, total_appele, total_encaisse_reel, archive) "
        "VALUES ('FLUX-FANTOME-R3', '2025-06', 'LOC-FANTOME-R3', 45000, 4500, 49500, 49500, 0)")
    conn.commit()
    conn.close()

    synth = get_synthese_2044(id_societe, 2025)

    assert synth['lignes']['211']['montant'] == 70000
    assert synth['flux_sans_bien']['loyers_bruts'] == 45000, (
        "un bien pointant une SOCIETE INEXISTANTE (id_societe renseigne "
        "mais absent de `societes`) n'est pas compte comme orphelin"
    )

def test_r3_q3a_bien_pointe_societe_archivee_pas_orphelin(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.synthese_2044 import get_synthese_2044
    id_societe = 'SOC-Q3A-R3-VIVANTE'
    id_societe_archivee = 'SOC-Q3A-R3-ARCHIVEE'
    _seed_societe(db_test, id_societe)
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, archive) "
        "VALUES (?, 'SCI Archivee Test', 'IR', 1)", (id_societe_archivee,))
    conn.execute(
        "INSERT OR IGNORE INTO biens "
        "(id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
        " surface_m2, statut_bien, archive) "
        "VALUES ('BIEN-R3-ARCH', ?, 'Rue Archivee', 70000, 6000, 45.0, 'Loué', 0)",
        (id_societe_archivee,))
    conn.execute(
        "INSERT INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, charges_actuelles) "
        "VALUES ('LOC-R3-ARCH', 'Archive Achille', 'BIEN-R3-ARCH', "
        " '2023-01-01', '', 'Actif', 70000, 6000, 70000, 70000, 6000)")
    conn.execute(
        "INSERT INTO flux_financiers "
        "(id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
        " charges_appelees, total_appele, total_encaisse_reel, archive) "
        "VALUES ('FLUX-R3-ARCH', '2025-06', 'LOC-R3-ARCH', 45000, 4500, 49500, 49500, 0)")
    conn.commit()
    conn.close()

    synth_vivante = get_synthese_2044(id_societe, 2025)
    assert synth_vivante['flux_sans_bien']['loyers_bruts'] == 0, (
        "un flux appartenant a une AUTRE societe (meme archivee) est compte "
        "comme orphelin de la societe courante"
    )

def test_r3_q3b_regularisation_pointe_societe_fantome_sixieme_cause(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q3B-R3-FANTOME'
    _seed_societe(db_test, id_societe)

    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO biens "
        "(id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
        " surface_m2, statut_bien, archive) "
        "VALUES ('BIEN-Q3B-FANTOME', 'SOC-FANTOME-Q3B-INCONNUE', 'Rue Fantome', "
        " 70000, 6000, 45.0, 'Loué', 0)")
    conn.execute(
        "INSERT INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, charges_actuelles) "
        "VALUES ('LOC-Q3B-FANTOME', 'Fantome Firmin', 'BIEN-Q3B-FANTOME', "
        " '2023-01-01', '', 'Actif', 70000, 6000, 70000, 70000, 6000)")
    conn.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
        " statut, notes, archive, total_decompte_syndic) "
        "VALUES ('REG-Q3B-FANTOME', ?, 'LOC-Q3B-FANTOME', 72000, 90000, 18000, "
        " 'Régularisé', '', 0, 0)", (ANNEE_EXERCICE,))
    conn.execute(
        "INSERT INTO regularisation_lignes "
        "(id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
        " montant_total_syndic, quote_part_locataire, notes) "
        "VALUES ('REG-Q3B-FANTOME', 0, 'Ravalement (art. 606)', 0, '', 0, "
        " 350000, 35000, '')")
    conn.commit()
    conn.close()

    res = _proposition(id_societe, ANNEE_DECLARATION)

    orphelins = {o['id_reg']: o for o in res['regularisations_sans_societe']}
    assert 'REG-Q3B-FANTOME' in orphelins, (
        "une regularisation dont le bien pointe une SOCIETE INEXISTANTE "
        "n'est pas comptee comme orpheline"
    )
    assert orphelins['REG-Q3B-FANTOME']['rnr_non_compte'] == 35000

def test_r4_ecart_ventilation_negligeable_ne_neutralise_pas_grosse_divergence(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-R4-PLANCHER'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 800000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'R4PLANCHER', 'Plancher Philippe', ANNEE_EXERCICE,
        total_decompte_syndic=10000,
        lignes=[('ascenseur', 9899, 1)])
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 500000)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['proposition'] == 800000, "le calcul a bouge : regle qui prime violee"
    assert res['regularisations_ventilation_incomplete'], (
        "le semis ne construit plus le cas Q4 attendu"
    )

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 500000, "la saisie n'a pas ete relue"

    assert not _divergence_neutralisee(synth), (
        "l'ecart de 3000 EUR de base imposable est neutralise par un Q4 de "
        "101 centimes qui ne peut influencer le RNR d'aucun centime : le "
        "plancher de materialite est absent ou insuffisant"
    )

def test_r4_ecart_ventilation_du_meme_ordre_neutralise_toujours(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.refs_2072 import get_synthese_2072
    id_societe = 'SOC-R4-SUFFISANT'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'R4SUFFISANT', 'Suffisant Sylvie', ANNEE_EXERCICE,
        total_decompte_syndic=500000, lignes=[('ascenseur', 10000, 1)])
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 300000)

    synth = get_synthese_2072(id_societe, ANNEE_DECLARATION)

    assert not any('diffère de la' in a for a in synth['alertes']), (
        "l'alerte de divergence n'est pas neutralisee alors que le "
        "potentiel Q4 (4900 EUR) depasse largement la divergence (2000 EUR)"
    )
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is True

def test_r5_ecran_q4_annonce_la_neutralisation_quand_elle_a_lieu(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-R5-Q4-SILENCE'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'R5Q4', 'Silence Simon', ANNEE_EXERCICE,
        total_decompte_syndic=500000, lignes=[('ascenseur', 10000, 1)])
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 300000)

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 300000, "la saisie n'a pas ete relue"
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is True, (
        "l'ecart de saisie n'est plus neutralise par Q4 alors que la "
        "neutralisation a bien lieu ici (divergence 200000 < ecart 490000)"
    )
    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    bloc_q4 = ' '.join(_bloc_testid(html, TESTID_Q4).split())
    assert 'ne vous sera pas signalé' not in bloc_q4, (
        f"le bandeau Q4 redit une phrase retiree de l'ecran : {bloc_q4!r}"
    )

def test_r5_ecran_q4_ne_ment_pas_quand_le_plancher_r4_maintient_l_alerte(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-R5-Q4-PARLE'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 800000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'R5Q4PARLE', 'Parle Patrick', ANNEE_EXERCICE,
        total_decompte_syndic=10000, lignes=[('ascenseur', 9899, 1)])
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 500000)

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    bloc_q4 = ' '.join(_bloc_testid(html, TESTID_Q4).split())
    assert 'ne vous sera pas signalé' not in bloc_q4, (
        f"le bandeau Q4 affirme que l'ecart ne sera pas signale alors que "
        f"le plancher R4 maintient l'alerte de divergence : {bloc_q4!r}"
    )

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 500000, "la saisie n'a pas ete relue"
    assert not _divergence_neutralisee(synth), (
        "le plancher R4 ne maintient plus la divergence : Q4 neutralise un ecart de 101 centimes"
    )

def test_r6_flux_orphelin_archive_null_tolere_par_le_temoin(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.synthese_2044 import get_synthese_2044
    id_societe = 'SOC-R6-ARCHIVENULL'
    _seed_societe(db_test, id_societe)
    id_loc = 'LOC-ORPH-R6NULL'
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, charges_actuelles) "
        "VALUES (?, 'Archivenull Alain', NULL, '2023-01-01', '', 'Actif', "
        " 70000, 6000, 70000, 70000, 6000)", (id_loc,))
    conn.execute(
        "INSERT INTO flux_financiers "
        "(id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
        " charges_appelees, total_appele, total_encaisse_reel, archive) "
        "VALUES ('FLUX-R6NULL', '2025-06', ?, 33000, 3300, 36300, 36300, NULL)",
        (id_loc,))
    conn.commit()
    conn.close()

    synth = get_synthese_2044(id_societe, 2025)

    assert synth['flux_sans_bien']['loyers_bruts'] == 33000, (
        "un flux orphelin dont archive est NULL est invisible du temoin "
        "(le temoin devrait tolerer NULL comme les regularisations)"
    )

def _synthese_2072(id_societe, annee_declaration):
    from db.fiscal.refs_2072 import get_synthese_2072
    return get_synthese_2072(id_societe, annee_declaration)

def test_t2_potentiel_plafonne_a_p229_faute_de_frappe_sur_le_decompte(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-T2-FAUTE-FRAPPE'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 300000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'T2FAUTE', 'Frappe Fabienne', ANNEE_EXERCICE,
        total_decompte_syndic=1000000,
        lignes=[('ascenseur', 100, 1)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 800000)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['proposition'] == 300000, "le calcul a bouge : regle qui prime violee"
    incomplets = res['regularisations_ventilation_incomplete']
    assert incomplets and incomplets[0]['ecart'] == 999900, (
        "le semis ne construit plus l'ecart enorme attendu"
    )

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 800000, "la saisie n'a pas ete relue"
    assert not _divergence_neutralisee(synth), (
        "une divergence de 5000 EUR est neutralisee par un ecart de "
        "ventilation de ~9999 EUR issu d'une simple faute de frappe sur le "
        "decompte, largement au-dela de p229 (3000 EUR) : le potentiel "
        "n'est pas plafonne a p229"
    )

def test_t3_ecart_excedentaire_n_alimente_jamais_le_budget_de_silence(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-T3-EXCEDENT-SEUL'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'T3EXCED', 'Excedent Solange', ANNEE_EXERCICE,
        total_decompte_syndic=10000,
        lignes=[('ascenseur', 60000, 1)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 470000)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    incomplets = res['regularisations_ventilation_incomplete']
    assert incomplets and incomplets[0]['sens'] == 'excedentaire' and incomplets[0]['ecart'] == 50000, (
        "le semis ne construit plus le cas purement excedentaire attendu"
    )

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 470000, "la saisie n'a pas ete relue"
    assert not _divergence_neutralisee(synth), (
        "une divergence de 300 EUR est neutralisee par un ecart purement "
        "EXCEDENTAIRE (50000 c) : le budget de silence ne devrait compter "
        "que les ecarts de sens 'insuffisante'"
    )

def test_t4_n01_potentiel_egal_a_la_divergence_neutralise_encore(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-T4-N01-EGALITE'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'T4N01', 'Egalite Edouard', ANNEE_EXERCICE,
        total_decompte_syndic=500000,
        lignes=[('ascenseur', 300000, 1)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 300000)

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)

    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is True, (
        "a l'egalite EXACTE potentiel == divergence, la neutralisation "
        "(>=) n'a pas lieu — le plancher se comporte comme un `>` strict"
    )
    assert not any(FRAGMENT_DIVERGENCE in a for a in synth['alertes']), (
        "l'alerte de divergence est maintenue a l'egalite exacte"
    )

def test_t4_n04_deux_regularisations_le_budget_est_une_somme_pas_un_maximum(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-T4-N04-SOMME'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 1000000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'T4N04A', 'Somme Aline', ANNEE_EXERCICE,
        total_decompte_syndic=500000,
        lignes=[('ascenseur', 360000, 1)])
    _seed_regularisation(
        db_test, id_societe, 'T4N04B', 'Somme Bertrand', ANNEE_EXERCICE,
        total_decompte_syndic=700000,
        lignes=[('chaudiere', 540000, 1)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 750000)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    ecarts = sorted(r['ecart'] for r in res['regularisations_ventilation_incomplete'])
    assert ecarts == [140000, 160000], (
        f"le semis ne construit plus les deux ecarts distincts attendus : {ecarts}"
    )

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is True, (
        "la SOMME des deux ecarts (300000) couvre la divergence (250000), "
        "mais aucune neutralisation n'a lieu : le budget se comporte "
        "peut-etre comme un maximum (160000 < 250000) et non une somme"
    )

def test_t4_n05_potentiel_utilise_l_ecart_pas_le_total_decompte(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-T4-N05-TOTALDECOMPTE'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 2000000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'T4N05', 'Decompte Delphine', ANNEE_EXERCICE,
        total_decompte_syndic=1000000,
        lignes=[('ascenseur', 999500, 1)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 1950000)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    incomplets = res['regularisations_ventilation_incomplete']
    assert incomplets and incomplets[0]['ecart'] == 500, (
        "le semis ne construit plus l'ecart modeste attendu (500 c)"
    )

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 1950000, "la saisie n'a pas ete relue"
    assert not _divergence_neutralisee(synth), (
        "une divergence de 500 EUR est neutralisee par une regularisation "
        "dont l'ECART reel n'est que de 5 EUR (total_decompte_syndic vaut "
        "10000 EUR : le potentiel semble utiliser ce total au lieu de "
        "l'ecart)"
    )

def test_t4_n07_potentiel_compare_a_la_proposition_pas_a_p229(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-T4-N07-RNR-NON-NUL'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)

    _seed_regularisation(
        db_test, id_societe, 'T4N07RNR', 'Rnr Raphaelle', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 200000, 0)])

    _seed_regularisation(
        db_test, id_societe, 'T4N07Q4', 'Rnr Romuald', ANNEE_EXERCICE,
        total_decompte_syndic=310000,
        lignes=[('ascenseur', 300000, 1)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == 200000, "le semis ne construit plus le RNR non nul attendu"
    assert res['proposition'] == 300000, (
        "proposition = max(0, 500000-200000) = 300000 attendu, calcul different"
    )
    incomplets = {r['id_reg']: r for r in res['regularisations_ventilation_incomplete']}
    id_reg_q4 = 'REG-%s-LOC-REG-T4N07Q4' % ANNEE_EXERCICE
    assert incomplets[id_reg_q4]['ecart'] == 10000

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 295000)

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is True, (
        "la divergence n'est pas neutralisee alors qu'elle devrait l'etre "
        "en comparant la saisie a `proposition` (300000) — compare-t-elle "
        "a tort a `p229` (500000) ?"
    )
    assert not any(FRAGMENT_DIVERGENCE in a for a in synth['alertes'])

def test_r9_ecart_exactement_100_centimes_est_sous_le_plancher(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4-R9-100PILE'
    _seed_societe(db_test, id_societe)
    _seed_regularisation(
        db_test, id_societe, 'R9100PILE', 'Pile Priscille', ANNEE_EXERCICE,
        total_decompte_syndic=100000,
        lignes=[('ascenseur', 99900, 1)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    assert res['regularisations_ventilation_incomplete'] == [], (
        "un ecart de EXACTEMENT 100 centimes declenche le temoin : le "
        "plancher n'est pas strict (>), il se comporte comme >= ou > 99"
    )

def test_r10_alur_exclu_du_rnr_sur_regularisation_rattachee_a_une_societe(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4-R10-ALUR-RATTACHEE'
    _seed_societe(db_test, id_societe)
    id_reg = _seed_regularisation(
        db_test, id_societe, 'R10ALUR', 'Rattache Raymond', ANNEE_EXERCICE,
        lignes=[
            ('Fonds travaux ALUR', 30000, 0),
            ('Ravalement (art. 606)', 20000, 0),
        ])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    assert res['rnr'] == 20000, (
        "le fonds travaux ALUR (30000) n'est pas exclu du RNR sur le "
        "chemin RATTACHE a une societe, ou le poste normal (20000) a ete "
        "efface par erreur"
    )
    reg_detail = {r['id_reg']: r for r in res['regularisations']}[id_reg]
    assert reg_detail['sous_total_rnr'] == 20000
    lignes_par_poste = {lg['poste']: lg for lg in reg_detail['lignes_non_recuperables']}
    assert lignes_par_poste['Fonds travaux ALUR']['exclu_fonds_travaux'] is True
    assert lignes_par_poste['Ravalement (art. 606)']['exclu_fonds_travaux'] is False

def test_r11_q3b_bien_inexistant_troisieme_cause(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q3B-R11-INEXISTANT'
    _seed_societe(db_test, id_societe)
    id_reg = _seed_regularisation_orpheline_cause(
        db_test, 'bien_inexistant', 'R11INEX', 'Inexistant Ivan', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 18000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    orphelins = {o['id_reg']: o for o in res['regularisations_sans_societe']}
    assert id_reg in orphelins, (
        "une regularisation dont le bien AFFECTE EST INEXISTANT n'est pas "
        "comptee comme orpheline"
    )
    assert orphelins[id_reg]['rnr_non_compte'] == 18000

def test_r11_q3b_bien_sans_societe_quatrieme_cause(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q3B-R11-SANSSOC'
    _seed_societe(db_test, id_societe)
    id_reg = _seed_regularisation_orpheline_cause(
        db_test, 'bien_sans_societe', 'R11SANSSOC', 'Sanssoc Sandra', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 22000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    orphelins = {o['id_reg']: o for o in res['regularisations_sans_societe']}
    assert id_reg in orphelins, (
        "une regularisation dont le BIEN EXISTE mais SANS SOCIETE n'est pas "
        "comptee comme orpheline"
    )
    assert orphelins[id_reg]['rnr_non_compte'] == 22000

def test_r12_regularisation_mixte_decompte_positif_rnr_et_ecart_corrects(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4-R12-MIXTE'
    _seed_societe(db_test, id_societe)
    id_reg = _seed_regularisation(
        db_test, id_societe, 'R12MIXTE', 'Mixte Marceline', ANNEE_EXERCICE,
        total_decompte_syndic=500000,
        lignes=[
            ('Ravalement (art. 606)', 490000, 0),
            ('ascenseur', 10000, 1),
        ])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    assert res['rnr'] == 490000, (
        "le RNR ne compte pas correctement la ligne non recuperable d'une "
        "regularisation MIXTE"
    )
    incomplets = {r['id_reg']: r for r in res['regularisations_ventilation_incomplete']}
    assert id_reg in incomplets
    assert incomplets[id_reg]['somme_qp_recuperable'] == 10000, (
        "la somme recuperable inclut a tort la ligne NON recuperable "
        "(COALESCE(recuperable,1)=1 mal applique)"
    )
    assert incomplets[id_reg]['ecart'] == 490000
    assert incomplets[id_reg]['sens'] == 'insuffisante'

def test_r12_regularisation_toutes_lignes_non_recuperables_defaut_zero(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4-R12-TOUTNONRECUP'
    _seed_societe(db_test, id_societe)
    id_reg = _seed_regularisation(
        db_test, id_societe, 'R12TOUTNR', 'ToutNR Norbert', ANNEE_EXERCICE,
        total_decompte_syndic=500000,
        lignes=[('Ravalement (art. 606)', 500000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    assert res['rnr'] == 500000
    incomplets = {r['id_reg']: r for r in res['regularisations_ventilation_incomplete']}
    assert id_reg in incomplets, (
        "une regularisation dont TOUTES les lignes sont non recuperables ne "
        "declenche pas le temoin alors que la somme recuperable est NULLE "
        "sous un decompte de 5000 EUR"
    )
    assert incomplets[id_reg]['somme_qp_recuperable'] == 0, (
        "le defaut du lookup n'est pas 0 : la somme recuperable manquante "
        "est comblee par un autre chiffre (ex. total_decompte), masquant "
        "l'ecart reel"
    )
    assert incomplets[id_reg]['ecart'] == 500000

def test_r13_ligne_quote_part_locataire_null_compte_dans_count_star(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4-R13-QPNULL'
    _seed_societe(db_test, id_societe)
    id_loc = 'LOC-REG-R13QPNULL'
    id_reg = f'REG-{ANNEE_EXERCICE}-{id_loc}'
    id_bien = 'BIEN-REG-R13QPNULL'
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO biens "
        "(id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
        " surface_m2, statut_bien, archive) "
        "VALUES (?, ?, 'Rue R13', 70000, 6000, 45.0, 'Loué', 0)",
        (id_bien, id_societe))
    conn.execute(
        "INSERT OR IGNORE INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, charges_actuelles) "
        "VALUES (?, 'Qpnull Quentin', ?, '2023-01-01', '', 'Actif', 70000, 6000, "
        " 70000, 70000, 6000)", (id_loc, id_bien))
    conn.execute(
        "INSERT OR IGNORE INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
        " statut, notes, archive, total_decompte_syndic) "
        "VALUES (?, ?, ?, 72000, 90000, 18000, 'Régularisé', '', 0, 0)",
        (id_reg, ANNEE_EXERCICE, id_loc))
    conn.execute(
        "INSERT INTO regularisation_lignes "
        "(id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
        " montant_total_syndic, quote_part_locataire, notes) "
        "VALUES (?, 0, 'ascenseur', 0, '', 1, 10000, NULL, '')",
        (id_reg,))
    conn.commit()
    conn.close()

    res = _proposition(id_societe, ANNEE_DECLARATION)

    sans_vent_ids = [r['id_reg'] for r in res['regularisations_sans_ventilation']]
    assert id_reg not in sans_vent_ids, (
        "une regularisation VENTILEE (une ligne existe) mais dont la "
        "quote_part_locataire est NULL est signalee a tort comme "
        "'aucune ventilation saisie' — le compte utilise COUNT(quote_part_"
        "locataire) au lieu de COUNT(*)"
    )

def test_r14_nb_locataires_distinct_du_nombre_de_flux(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.synthese_2044 import get_synthese_2044
    id_societe = 'SOC-Q3A-R14'
    _seed_societe(db_test, id_societe)
    _seed_locataire_orphelin_avec_flux(
        db_test, 'null', 'R14', 'Multimois Marius', '2025-01',
        loyer_hc=50000, charges=5000, encaisse=55000)
    conn = sqlite3.connect(db_test)
    for mois in ('2025-02', '2025-03'):
        conn.execute(
            "INSERT INTO flux_financiers "
            "(id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
            " charges_appelees, total_appele, total_encaisse_reel, archive) "
            "VALUES (?, ?, 'LOC-ORPH-R14', 50000, 5000, 55000, 55000, 0)",
            (f'FLUX-LOC-ORPH-R14-{mois}', mois))
    conn.commit()
    conn.close()

    synth = get_synthese_2044(id_societe, 2025)

    assert synth['flux_sans_bien']['nb_locataires'] == 1, (
        "le compte de locataires orphelins compte les FLUX (3 mois) au lieu "
        "des LOCATAIRES DISTINCTS (1)"
    )
    assert synth['flux_sans_bien']['loyers_bruts'] == 150000, (
        "les trois mois de flux ne sont pas tous ventiles (50000 x 3)"
    )

def test_r15_ecran_compteurs_et_montants_exacts_dans_le_bon_bloc(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ECRAN-R15'
    _seed_societe(db_test, id_societe)

    _seed_locataire_orphelin_avec_flux(
        db_test, 'null', 'R15Q3A', 'Compteur Colette', f'{ANNEE_DECLARATION}-05',
        loyer_hc=60000, charges=6000, encaisse=66000)

    _seed_regularisation(
        db_test, id_societe, 'R15Q3BUN', 'Compteur Denis', ANNEE_EXERCICE,
        id_bien_affecte=None, lignes=[('Ravalement (art. 606)', 11000, 0)])
    _seed_regularisation(
        db_test, id_societe, 'R15Q3BDEUX', 'Compteur Emile', ANNEE_EXERCICE,
        id_bien_affecte='', lignes=[('Ravalement (art. 606)', 13000, 0)])

    _seed_regularisation(
        db_test, id_societe, 'R15Q4', 'Compteur Fabrice', ANNEE_EXERCICE,
        total_decompte_syndic=50000,
        lignes=[('ascenseur', 10000, 1)])

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    bloc_q3a = ' '.join(_bloc_testid(html, TESTID_Q3A).split())
    assert '1 locataire' in bloc_q3a, (
        f"le bandeau Q3a n'affiche pas '1 locataire' : {bloc_q3a!r}"
    )

    bloc_q3b = ' '.join(_bloc_testid(html, TESTID_Q3B).split())
    assert '2 régularisation' in bloc_q3b, (
        f"le compteur de regularisations_sans_societe n'affiche pas 2 "
        f"(fige a 1 ?) : {bloc_q3b!r}"
    )
    assert 'Compteur Denis' in bloc_q3b and 'Compteur Emile' in bloc_q3b

    bloc_q4 = ' '.join(_bloc_testid(html, TESTID_Q4).split())
    assert '400,00' in bloc_q4, (
        f"l'ecart exact (400,00 EUR) n'apparait pas dans le bandeau Q4 "
        f"(affiche-t-il total_decompte 500,00 ou somme_qp_recuperable "
        f"100,00 a la place ?) : {bloc_q4!r}"
    )

    assert TESTID_Q4_BADGE not in html, "le badge par ligne est revenu a l'ecran"
    assert 'écart 0,00' not in bloc_q4, (
        f"le bandeau Q4 affiche 'ecart 0,00 EUR' (sous_total_rnr) au "
        f"lieu de l'ecart reel (400,00 EUR) : {bloc_q4!r}"
    )

def test_r18_ecart_dans_fenetre_1_a_100_centimes_aucun_badge(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ECRAN-R18-FENETRE'
    _seed_societe(db_test, id_societe)
    _seed_regularisation(
        db_test, id_societe, 'R18FENETRE', 'Fenetre Fernand', ANNEE_EXERCICE,
        total_decompte_syndic=10050,
        lignes=[('ascenseur', 10000, 1)])

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    assert TESTID_Q4 not in html, (
        "le bandeau Q4 apparait pour un ecart de 50 centimes, sous le "
        "plancher strict de 100"
    )
    assert TESTID_Q4_BADGE not in html, (
        "le badge par ligne apparait pour un ecart de 50 centimes : le "
        "template semble tester reg.ecart_ventilation (non nul) au lieu de "
        "reg.ventilation_incomplete"
    )

def test_r18_badge_d3_reste_exclusif_lignes_non_recuperables_visibles(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ECRAN-R18-EXCLUSIF'
    _seed_societe(db_test, id_societe)
    _seed_regularisation(
        db_test, id_societe, 'R18EXCLUSIF', 'Exclusif Xavier', ANNEE_EXERCICE,
        total_decompte_syndic=500000,
        lignes=[
            ('Ravalement (art. 606)', 20000, 0),
            ('ascenseur', 10000, 1),
        ])

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    assert 'fiscal-2072-reg-sans-ventilation' not in html, "le badge D3 est revenu a l'ecran"
    assert TESTID_Q4_BADGE not in html, "le badge Q4 est revenu a l'ecran"
    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['regularisations'][0]['sans_ventilation'] is False, (
        "une regularisation VENTILEE (deux lignes saisies) est comptee comme sans ventilation"
    )
    assert res['regularisations_ventilation_incomplete'], "le temoin Q4 (ventilation incomplete) n'est pas allume"
    assert TESTID_Q4 in html, "le bandeau Q4 (ventilation incomplete) est absent"
    assert TESTID_SV not in html, (
        "le bandeau D3 « ventilation absente » apparait pour une regularisation pourtant VENTILEE"
    )

def test_r19_filtre_statut_brouillon_orphelin_non_signale(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-R19-STATUT'
    _seed_societe(db_test, id_societe)
    id_reg = _seed_regularisation(
        db_test, id_societe, 'R19STATUT', 'Brouillon Boris', ANNEE_EXERCICE,
        id_bien_affecte=None, lignes=[('Ravalement (art. 606)', 9000, 0)])
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE regularisations_charges SET statut='Brouillon' WHERE id_reg=?", (id_reg,))
    conn.commit()
    conn.close()

    res = _proposition(id_societe, ANNEE_DECLARATION)

    ids = [o['id_reg'] for o in res['regularisations_sans_societe']]
    assert id_reg not in ids, (
        "une regularisation BROUILLON (non 'Regularise') est signalee comme orpheline"
    )

def test_r19_filtre_archive_orpheline_non_signalee(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-R19-ARCHIVE'
    _seed_societe(db_test, id_societe)
    id_reg = _seed_regularisation(
        db_test, id_societe, 'R19ARCHIVE', 'Archivee Arlette', ANNEE_EXERCICE,
        id_bien_affecte=None, lignes=[('Ravalement (art. 606)', 9500, 0)])
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE regularisations_charges SET archive=1 WHERE id_reg=?", (id_reg,))
    conn.commit()
    conn.close()

    res = _proposition(id_societe, ANNEE_DECLARATION)

    ids = [o['id_reg'] for o in res['regularisations_sans_societe']]
    assert id_reg not in ids, "une regularisation orpheline ARCHIVEE resurgit dans le temoin"

def test_r19_filtre_annee_orpheline_autre_exercice_non_signalee(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-R19-ANNEE'
    _seed_societe(db_test, id_societe)
    annee_lointaine = ANNEE_EXERCICE - 5
    id_reg = _seed_regularisation(
        db_test, id_societe, 'R19ANNEE', 'Lointaine Laurette', annee_lointaine,
        id_bien_affecte=None, lignes=[('Ravalement (art. 606)', 8800, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    ids = [o['id_reg'] for o in res['regularisations_sans_societe']]
    assert id_reg not in ids, (
        f"une regularisation orpheline de {annee_lointaine} (pas "
        f"{ANNEE_EXERCICE}) est presentee comme etant de l'exercice A-1"
    )

def test_r19_filtre_recuperable_orpheline_ligne_recuperable_non_comptee(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-R19-RECUP'
    _seed_societe(db_test, id_societe)
    id_reg = _seed_regularisation(
        db_test, id_societe, 'R19RECUP', 'Recup Rachel', ANNEE_EXERCICE,
        id_bien_affecte='', lignes=[('ascenseur', 40000, 1)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    orphelins = {o['id_reg']: o for o in res['regularisations_sans_societe']}
    assert orphelins[id_reg]['rnr_non_compte'] == 0, (
        "une ligne RECUPERABLE d'une regularisation orpheline est comptee "
        "dans rnr_non_compte"
    )

def test_r19_filtre_flux_archive_orphelin_non_compte(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.synthese_2044 import get_synthese_2044
    id_societe = 'SOC-R19-FLUXARCHIVE'
    _seed_societe(db_test, id_societe)
    _seed_locataire_orphelin_avec_flux(
        db_test, 'null', 'R19FLUXARCH', 'Flux Archive', '2025-06',
        loyer_hc=45000, charges=4500, encaisse=49500)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE flux_financiers SET archive=1 WHERE id_locataire='LOC-ORPH-R19FLUXARCH'")
    conn.commit()
    conn.close()

    synth = get_synthese_2044(id_societe, 2025)

    assert synth['flux_sans_bien']['loyers_bruts'] == 0, (
        "un flux orphelin ARCHIVE est compte dans flux_sans_bien"
    )
    assert synth['flux_sans_bien']['nb_locataires'] == 0

def test_r19_filtre_mois_facturation_contamination_inter_exercices(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.synthese_2044 import get_synthese_2044
    id_societe = 'SOC-R19-MOISCONTAM'
    _seed_societe(db_test, id_societe)
    _seed_locataire_orphelin_avec_flux(
        db_test, 'null', 'R19MOISCONTAM', 'Contamination Colin', '2019-06',
        loyer_hc=99000, charges=9900, encaisse=108900)

    synth = get_synthese_2044(id_societe, 2025)

    assert synth['flux_sans_bien']['loyers_bruts'] == 0, (
        "un flux orphelin de 2019 contamine flux_sans_bien de l'exercice 2025"
    )
    assert synth['flux_sans_bien']['nb_locataires'] == 0

def test_t6_q3a_locataire_existant_sans_nom_distinct_du_locataire_disparu(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.synthese_2044 import get_synthese_2044
    id_societe = 'SOC-T6-Q3A-SANSNOM'
    _seed_societe(db_test, id_societe)
    conn = sqlite3.connect(db_test)

    conn.execute(
        "INSERT INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, charges_actuelles) "
        "VALUES ('LOC-T6-NULLNOM', NULL, NULL, '2023-01-01', '', 'Actif', "
        " 70000, 6000, 70000, 70000, 6000)")
    conn.execute(
        "INSERT INTO flux_financiers "
        "(id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
        " charges_appelees, total_appele, total_encaisse_reel, archive) "
        "VALUES ('FLUX-T6-NULLNOM', '2025-06', 'LOC-T6-NULLNOM', 40000, 4000, 44000, 44000, 0)")

    conn.execute(
        "INSERT INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, charges_actuelles) "
        "VALUES ('LOC-T6-VIDENOM', '', '', '2023-01-01', '', 'Actif', "
        " 70000, 6000, 70000, 70000, 6000)")
    conn.execute(
        "INSERT INTO flux_financiers "
        "(id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
        " charges_appelees, total_appele, total_encaisse_reel, archive) "
        "VALUES ('FLUX-T6-VIDENOM', '2025-06', 'LOC-T6-VIDENOM', 35000, 3500, 38500, 38500, 0)")
    conn.commit()
    conn.close()

    _seed_flux_locataire_disparu(
        db_test, 'LOC-T6-DISPARU', '2025-06', loyer_hc=20000, charges=2000, encaisse=22000)

    synth = get_synthese_2044(id_societe, 2025)

    noms = {n['id_locataire']: n['identite_complete']
            for n in synth['flux_sans_bien']['locataires']}
    assert noms['LOC-T6-NULLNOM'] == '(sans nom)', (
        f"un locataire EXISTANT sans nom (NULL) est etiquete "
        f"{noms.get('LOC-T6-NULLNOM')!r} au lieu de '(sans nom)' — le "
        f"COALESCE discrimine sur le contenu du nom, pas sur l'existence "
        f"de la ligne"
    )
    assert noms['LOC-T6-VIDENOM'] == '(sans nom)', (
        f"un locataire EXISTANT au nom '' (DEFAULT du schema) sort sans "
        f"aucun nom : {noms.get('LOC-T6-VIDENOM')!r}"
    )
    assert noms['LOC-T6-DISPARU'] == 'Locataire supprimé', (
        "un locataire qui n'existe VRAIMENT PAS n'est plus etiquete "
        "'Locataire supprime' : la discrimination s'est inversee"
    )

def test_t6_n18_q3b_locataire_existant_sans_nom_distinct_du_locataire_disparu(
        db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-T6-Q3B-SANSNOM'
    _seed_societe(db_test, id_societe)
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, charges_actuelles) "
        "VALUES ('LOC-T6Q3B-NULLNOM', NULL, NULL, '2023-01-01', '', 'Actif', "
        " 70000, 6000, 70000, 70000, 6000)")
    conn.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
        " statut, notes, archive, total_decompte_syndic) "
        "VALUES ('REG-T6Q3B-NULLNOM', ?, 'LOC-T6Q3B-NULLNOM', 72000, 90000, 18000, "
        " 'Régularisé', '', 0, 0)", (ANNEE_EXERCICE,))
    conn.execute(
        "INSERT INTO regularisation_lignes "
        "(id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
        " montant_total_syndic, quote_part_locataire, notes) "
        "VALUES ('REG-T6Q3B-NULLNOM', 0, 'Ravalement (art. 606)', 0, '', 0, "
        " 100000, 10000, '')")
    conn.commit()
    conn.close()
    id_reg_fantome, _id_loc = _seed_regularisation_locataire_disparu(
        db_test, 'T6Q3B', ANNEE_EXERCICE, lignes=[('Ravalement (art. 606)', 5000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    orphelins = {o['id_reg']: o for o in res['regularisations_sans_societe']}
    assert orphelins['REG-T6Q3B-NULLNOM']['locataire'] == '(sans nom)', (
        f"un locataire EXISTANT sans nom est etiquete "
        f"{orphelins['REG-T6Q3B-NULLNOM']['locataire']!r} au lieu de "
        f"'(sans nom)'"
    )
    assert orphelins[id_reg_fantome]['locataire'] == 'Locataire supprimé', (
        "le locataire VRAIMENT disparu n'est plus etiquete 'Locataire "
        "supprime'"
    )

def test_n21_orpheline_ligne_quote_part_locataire_null_compte_dans_count_star(
        db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-N21-ORPH-QPNULL'
    _seed_societe(db_test, id_societe)
    id_reg = _seed_regularisation_orpheline_cause(
        db_test, 'null', 'N21QPNULL', 'Orpheline Nullette', ANNEE_EXERCICE,
        lignes=[('ascenseur', 10000, 1)])
    conn = sqlite3.connect(db_test)
    conn.execute(
        "UPDATE regularisation_lignes SET quote_part_locataire = NULL "
        "WHERE id_reg = ?", (id_reg,))
    conn.commit()
    conn.close()

    res = _proposition(id_societe, ANNEE_DECLARATION)

    orphelins = {o['id_reg']: o for o in res['regularisations_sans_societe']}
    assert orphelins[id_reg]['sans_ventilation'] is False, (
        "une regularisation orpheline VENTILEE (une ligne existe) mais "
        "dont la quote_part_locataire est NULL est signalee a tort comme "
        "'aucune ventilation saisie' — nb_par_reg_orph utilise COUNT(quote_"
        "part_locataire) au lieu de COUNT(*)"
    )
    assert orphelins[id_reg]['nb_lignes_retenues'] == 0, (
        "la ligne est RECUPERABLE : elle ne doit pas etre retenue dans le "
        "sous-total RNR non compte"
    )

def test_n16_q3b_regularisation_pointe_societe_archivee_pas_orpheline(
        db_test):
    """Documentation retirée de la version publique."""
    id_societe_archivee = 'SOC-N16-Q3B-ARCHIVEE'
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, archive) "
        "VALUES (?, 'SCI Archivee Q3B Test', 'IR', 1)", (id_societe_archivee,))
    conn.execute(
        "INSERT OR IGNORE INTO biens "
        "(id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
        " surface_m2, statut_bien, archive) "
        "VALUES ('BIEN-N16-ARCH', ?, 'Rue Archivee N16', 70000, 6000, 45.0, 'Loué', 0)",
        (id_societe_archivee,))
    conn.execute(
        "INSERT INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, charges_actuelles) "
        "VALUES ('LOC-N16-ARCH', 'Archive Alphonse', 'BIEN-N16-ARCH', "
        " '2023-01-01', '', 'Actif', 70000, 6000, 70000, 70000, 6000)")
    conn.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
        " statut, notes, archive, total_decompte_syndic) "
        "VALUES ('REG-N16-ARCH', ?, 'LOC-N16-ARCH', 72000, 90000, 18000, "
        " 'Régularisé', '', 0, 0)", (ANNEE_EXERCICE,))
    conn.execute(
        "INSERT INTO regularisation_lignes "
        "(id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
        " montant_total_syndic, quote_part_locataire, notes) "
        "VALUES ('REG-N16-ARCH', 0, 'Ravalement (art. 606)', 0, '', 0, "
        " 280000, 28000, '')")
    conn.commit()
    conn.close()

    res = _proposition(id_societe_archivee, ANNEE_DECLARATION)

    orphelins = {o['id_reg']: o for o in res['regularisations_sans_societe']}
    assert 'REG-N16-ARCH' not in orphelins, (
        "une regularisation dont le bien pointe une societe ARCHIVEE "
        "(ligne reelle) est comptee comme orpheline : archivage confondu "
        "avec inexistence"
    )

    assert res['rnr'] == 28000

def test_t8_societe_archivee_revenu_calculable_mais_plus_selectionnable(
        db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.synthese_2044 import get_synthese_2044
    from db.entites import get_societes
    id_societe = 'SOC-T8-ARCHIVEE'
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, archive) "
        "VALUES (?, 'SCI Archivee T8', 'IR', 1)", (id_societe,))
    conn.commit()
    conn.close()
    _seed_locataire_normal_avec_flux(
        db_test, id_societe, 'T8ARCH', 'Archive Auguste', '2025-06',
        loyer_hc=70000, charges=6000, encaisse=76000)

    synth = get_synthese_2044(id_societe, 2025)
    assert synth['lignes']['211']['montant'] == 70000, (
        "le revenu d'une societe ARCHIVEE n'est plus calculable — la "
        "regle qui prime (aucun calcul ne bouge) serait violee si ce "
        "chiffre changeait sans que ce soit voulu"
    )

    ids_selectionnables = [s['id_societe'] for s in get_societes()]
    assert id_societe not in ids_selectionnables, (
        "la societe archivee est redevenue selectionnable sans qu'un "
        "ecran ne signale desormais ses revenus non declares — si ce test "
        "casse volontairement (get_societes corrige), verifier qu'un "
        "temoin global a bien ete ajoute en meme temps (voir T8)"
    )

def test_t7_q3b_nb_lignes_retenues_consomme_a_l_ecran(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-T7-NBLIGNES'
    _seed_societe(db_test, id_societe)

    _seed_regularisation(
        db_test, id_societe, 'T7ALUR', 'Alur Alice', ANNEE_EXERCICE,
        id_bien_affecte=None, lignes=[('Fonds travaux ALUR', 30000, 0)])

    _seed_regularisation(
        db_test, id_societe, 'T7QPZERO', 'Qpzero Quentin', ANNEE_EXERCICE,
        id_bien_affecte='', lignes=[('Ravalement (art. 606)', 0, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    orphelins = {o['id_reg']: o for o in res['regularisations_sans_societe']}
    id_reg_alur = 'REG-%s-LOC-REG-T7ALUR' % ANNEE_EXERCICE
    id_reg_qpzero = 'REG-%s-LOC-REG-T7QPZERO' % ANNEE_EXERCICE
    assert orphelins[id_reg_alur]['nb_lignes_retenues'] == 0
    assert orphelins[id_reg_alur]['rnr_non_compte'] == 0
    assert orphelins[id_reg_qpzero]['nb_lignes_retenues'] == 1
    assert orphelins[id_reg_qpzero]['rnr_non_compte'] == 0

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    bloc = ' '.join(_bloc_testid(html, TESTID_Q3B).split())
    assert 'Alur Alice' in bloc and 'Qpzero Quentin' in bloc, (
        f"les deux regularisations orphelines ne sont pas toutes deux "
        f"nommees : {bloc!r}"
    )

    i_alur = bloc.index('Alur Alice')
    i_qpzero = bloc.index('Qpzero Quentin')
    if i_alur < i_qpzero:
        segment_alur, segment_qpzero = bloc[i_alur:i_qpzero], bloc[i_qpzero:]
    else:
        segment_qpzero, segment_alur = bloc[i_qpzero:i_alur], bloc[i_alur:]

    FRAGMENT_AUCUNE_LIGNE_RETENUE = 'aucune charge non récupérable retenue'
    assert FRAGMENT_AUCUNE_LIGNE_RETENUE in segment_alur.lower(), (
        f"le cas 'aucune ligne non recuperable retenue' (nb_lignes_"
        f"retenues=0) n'est pas distingue a l'ecran : {segment_alur!r}"
    )
    assert FRAGMENT_AUCUNE_LIGNE_RETENUE not in segment_qpzero.lower(), (
        f"le cas 'quote-part non saisie' (nb_lignes_retenues=1) affiche a "
        f"tort le message reserve a nb_lignes_retenues=0 : {segment_qpzero!r}"
    )

def test_m58_flux_orphelins_ordre_par_id_locataire_pas_par_insertion(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.synthese_2044 import get_synthese_2044
    id_societe = 'SOC-M58-ORDRE'
    _seed_societe(db_test, id_societe)

    _seed_locataire_orphelin_avec_flux(
        db_test, 'null', 'M58ZZZ', 'Ordre Zoe', '2025-06',
        loyer_hc=40000, charges=4000, encaisse=44000)
    _seed_locataire_orphelin_avec_flux(
        db_test, 'vide', 'M58AAA', 'Ordre Adele', '2025-06',
        loyer_hc=30000, charges=3000, encaisse=33000)

    synth = get_synthese_2044(id_societe, 2025)

    ids = [l['id_locataire'] for l in synth['flux_sans_bien']['locataires']]
    assert ids == sorted(ids), (
        f"l'ordre des locataires orphelins n'est pas celui de ORDER BY "
        f"f.id_locataire (insertion ZZZ puis AAA, attendu AAA avant ZZZ) : {ids!r}"
    )

def test_m59_regularisations_orphelines_ordre_par_id_reg_pas_par_insertion(
        db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-M59-ORDRE'
    _seed_societe(db_test, id_societe)
    _seed_regularisation_orpheline_cause(
        db_test, 'null', 'M59ZZZ', 'Ordre Zacharie', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 9000, 0)])
    _seed_regularisation_orpheline_cause(
        db_test, 'vide', 'M59AAA', 'Ordre Aristide', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 8000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)

    ids = [o['id_reg'] for o in res['regularisations_sans_societe']]
    assert ids == sorted(ids), (
        f"l'ordre des regularisations orphelines n'est pas celui de ORDER "
        f"BY rc.id_reg (insertion ZZZ puis AAA, attendu AAA avant ZZZ) : {ids!r}"
    )

def test_m67_bandeau_q4_compteur_non_fige_a_un(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-M67-Q4-COMPTEUR'
    _seed_societe(db_test, id_societe)
    _seed_regularisation(
        db_test, id_societe, 'M67UN', 'Compteur Ulysse', ANNEE_EXERCICE,
        total_decompte_syndic=500000, lignes=[('ascenseur', 10000, 1)])
    _seed_regularisation(
        db_test, id_societe, 'M67DEUX', 'Compteur Ursule', ANNEE_EXERCICE,
        total_decompte_syndic=300000, lignes=[('chaudiere', 5000, 1)])

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    bloc_q4 = ' '.join(_bloc_testid(html, TESTID_Q4).split())
    assert '2 régularisation' in bloc_q4, (
        f"le compteur du bandeau Q4 n'affiche pas 2 (fige a 1 ?) : {bloc_q4!r}"
    )
    assert 'Compteur Ulysse' in bloc_q4 and 'Compteur Ursule' in bloc_q4

    assert TESTID_Q4_BADGE not in html, (
        "les badges par ligne sont revenus a l'ecran"
    )

def test_r21_bandeaux_q3a_et_q3b_annoncent_le_controle_global(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ECRAN-R21'
    _seed_societe(db_test, id_societe)
    _seed_locataire_orphelin_avec_flux(
        db_test, 'null', 'R21Q3A', 'Global Gaspard', f'{ANNEE_DECLARATION}-04',
        loyer_hc=55000, charges=5500, encaisse=60500)
    _seed_regularisation(
        db_test, id_societe, 'R21Q3B', 'Global Ginette', ANNEE_EXERCICE,
        id_bien_affecte=None, lignes=[('Ravalement (art. 606)', 14000, 0)])

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    bloc_q3a = ' '.join(_bloc_testid(html, TESTID_Q3A).split())
    bloc_q3b = ' '.join(_bloc_testid(html, TESTID_Q3B).split())
    assert 'contrôle global' in bloc_q3a, (
        f"le bandeau Q3a ne signale pas qu'il s'agit d'un controle global : {bloc_q3a!r}"
    )
    assert 'contrôle global' in bloc_q3b, (
        f"le bandeau Q3b ne signale pas qu'il s'agit d'un controle global : {bloc_q3b!r}"
    )

TESTID_SYNTHESE_Q3A = 'fiscal-synthese-flux-sans-bien'

def test_r22_ecran_fiscal_synthese_affiche_le_bandeau_flux_sans_bien(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ECRAN-R22'
    _seed_societe(db_test, id_societe)
    _seed_locataire_orphelin_avec_flux(
        db_test, 'null', 'R22FISCAL', 'Jumeau Julien', f'{ANNEE_DECLARATION}-02',
        loyer_hc=48000, charges=4800, encaisse=52800)
    id_loc_deux = _seed_locataire_orphelin_avec_flux(
        db_test, 'vide', 'R22DEUX', 'Jumeau Deuxieme', f'{ANNEE_DECLARATION}-03',
        loyer_hc=20000, charges=2000, encaisse=22000)

    resp = app_test.get(f'/fiscal?societe={id_societe}&annee={ANNEE_DECLARATION}')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert TESTID_SYNTHESE_Q3A in html, (
        "l'ecran /fiscal (fiscal_synthese.html) reste muet sur "
        "flux_sans_bien alors que get_synthese_2044 le retourne deja"
    )
    bloc = ' '.join(_bloc_testid(html, TESTID_SYNTHESE_Q3A).split())
    assert '2 locataire' in bloc, (
        f"le compteur n'affiche pas 2 (fige a 0 ou 1 ?) : {bloc!r}"
    )
    assert 'Jumeau Julien' in bloc and 'Jumeau Deuxieme' in bloc, (
        f"les deux orphelins ne sont pas tous les deux nommes : {bloc!r}"
    )
    assert '680,00' in bloc, (
        f"le montant exact (680,00 EUR = 480 + 200) n'apparait pas : {bloc!r}"
    )
    assert f'/locataires/{id_loc_deux}/modifier' in bloc, (
        f"le lien reel vers la fiche du locataire a disparu : {bloc!r}"
    )
    assert '<a href' in bloc, "aucune balise <a> dans le bandeau fiscal_synthese"

def test_n34_synthese_orphelin_appele_mais_impaye_reste_visible(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-N34-SYNTHESE-IMPAYE'
    _seed_societe(db_test, id_societe)
    id_loc_impaye = _seed_locataire_orphelin_avec_flux(
        db_test, 'null', 'N34IMPAYE', 'Synthese Impaye', f'{ANNEE_DECLARATION}-03',
        loyer_hc=50000, charges=5000, encaisse=0)

    resp = app_test.get(f'/fiscal?societe={id_societe}&annee={ANNEE_DECLARATION}')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert TESTID_SYNTHESE_Q3A in html, (
        "le bandeau fiscal_synthese disparait pour un orphelin APPELE MAIS "
        "IMPAYE (agregat loyers_bruts=0) — la condition semble porter sur "
        "loyers_bruts au lieu de nb_locataires"
    )
    bloc = ' '.join(_bloc_testid(html, TESTID_SYNTHESE_Q3A).split())
    assert 'Synthese Impaye' in bloc
    assert f'/locataires/{id_loc_impaye}/modifier' in bloc

def test_m44_2072_orphelin_appele_mais_impaye_reste_visible(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-M44-2072'
    _seed_societe(db_test, id_societe)
    id_loc_impaye = _seed_locataire_orphelin_avec_flux(
        db_test, 'null', 'M44IMPAYE', 'Impaye Isidore', f'{ANNEE_DECLARATION}-04',
        loyer_hc=45000, charges=4500, encaisse=0)

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    assert TESTID_Q3A in html, (
        "le bandeau Q3a disparait pour un orphelin APPELE MAIS IMPAYE "
        "(agregat loyers_bruts=0) — la condition semble porter sur "
        "loyers_bruts au lieu de nb_locataires"
    )
    bloc = ' '.join(_bloc_testid(html, TESTID_Q3A).split())
    assert 'Impaye Isidore' in bloc, f"le locataire impaye a disparu : {bloc!r}"
    assert f'/locataires/{id_loc_impaye}/modifier' in bloc

def test_r22_ecran_fiscal_synthese_muet_quand_aucun_orphelin(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ECRAN-R22-CLEAN'
    _seed_societe(db_test, id_societe)
    _seed_locataire_normal_avec_flux(
        db_test, id_societe, 'R22CLEAN', 'Normal Nadege', f'{ANNEE_DECLARATION}-02',
        loyer_hc=70000, charges=6000, encaisse=76000)

    resp = app_test.get(f'/fiscal?societe={id_societe}&annee={ANNEE_DECLARATION}')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'fiscal-synthese-flux-sans-bien' not in html

def test_r20_q3a_et_q3b_posent_un_lien_reel_atteignable(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-ECRAN-R20'
    _seed_societe(db_test, id_societe)
    id_loc_q3a = _seed_locataire_orphelin_avec_flux(
        db_test, 'null', 'R20Q3A', 'Lien Laurent', f'{ANNEE_DECLARATION}-06',
        loyer_hc=50000, charges=5000, encaisse=55000)
    _seed_regularisation(
        db_test, id_societe, 'R20Q3B', 'Lien Lucien', ANNEE_EXERCICE,
        id_bien_affecte=None, lignes=[('Ravalement (art. 606)', 9000, 0)])

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    bloc_q3a = _bloc_testid(html, TESTID_Q3A)
    assert f'/locataires/{id_loc_q3a}/modifier' in bloc_q3a, (
        f"le bandeau Q3a ne pose pas de lien reel vers la fiche du "
        f"locataire orphelin : {bloc_q3a!r}"
    )
    assert '<a href=' in bloc_q3a, "aucune balise <a> dans le bandeau Q3a"

    assert RE_BALISE_A.search(bloc_q3a), (
        f"le motif large (toute balise <a>) ne detecte plus le lien "
        f"legitime du bandeau Q3a : {bloc_q3a!r}"
    )

    bloc_q3b = _bloc_testid(html, TESTID_Q3B)
    id_loc_q3b = 'LOC-REG-R20Q3B'
    assert f'/locataires/{id_loc_q3b}/modifier' in bloc_q3b, (
        f"le bandeau Q3b ne pose pas de lien reel vers la fiche du "
        f"locataire de la regularisation orpheline : {bloc_q3b!r}"
    )
    assert '<a href=' in bloc_q3b, "aucune balise <a> dans le bandeau Q3b"
    assert RE_BALISE_A.search(bloc_q3b), (
        f"le motif large (toute balise <a>) ne detecte plus le lien "
        f"legitime du bandeau Q3b : {bloc_q3b!r}"
    )

TESTID_VENTILATION_ABSENTE = 'fiscal-2072-reintegration-ventilation-absente'

def test_t1_ventilation_absente_et_q4_ne_menent_plus_a_un_refus_non_levable(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-T1-REFUS-NON-LEVABLE'
    _seed_societe(db_test, id_societe)
    _seed_regularisation(
        db_test, id_societe, 'T1VIDE', 'Refus Roberta', ANNEE_EXERCICE,
        total_decompte_syndic=50000, lignes=None)
    _seed_regularisation(
        db_test, id_societe, 'T1Q4', 'Refus Romain', ANNEE_EXERCICE,
        total_decompte_syndic=500000, lignes=[('ascenseur', 10000, 1)])

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)

    assert TESTID_VENTILATION_ABSENTE in html, "le bandeau D3 (ventilation absente) est absent"
    bloc_absente = _bloc_testid(html, TESTID_VENTILATION_ABSENTE)
    assert '<a href' not in bloc_absente, (
        f"le bandeau ventilation-absente pose encore un lien — il menait "
        f"a un refus systematique (annee A-1 < 2026) : {bloc_absente!r}"
    )

    assert not RE_BALISE_A.search(bloc_absente), (
        f"le bandeau ventilation-absente pose encore une balise <a>, meme "
        f"avec un attribut avant href — meme refus systematique : {bloc_absente!r}"
    )
    assert '/regularisation/ajouter' not in bloc_absente
    assert 'Régularisation des charges' in bloc_absente, (
        f"le chemin reel n'est plus nomme du tout dans le bandeau "
        f"ventilation-absente : {bloc_absente!r}"
    )
    assert 'Refus Roberta' in bloc_absente, (
        "le nom du locataire concerne a disparu avec le lien"
    )

    assert TESTID_Q4 in html, "le bandeau Q4 (ventilation incomplete) est absent"
    bloc_q4 = _bloc_testid(html, TESTID_Q4)
    assert '<a href' not in bloc_q4, (
        f"le bandeau Q4 pose encore un lien — meme refus systematique que "
        f"le bandeau ventilation-absente : {bloc_q4!r}"
    )

    assert not RE_BALISE_A.search(bloc_q4), (
        f"le bandeau Q4 pose encore une balise <a>, meme avec un attribut "
        f"avant href — meme refus systematique : {bloc_q4!r}"
    )
    assert '/regularisation/ajouter' not in bloc_q4
    assert 'Régularisation des charges' in bloc_q4, (
        f"le chemin reel n'est plus nomme du tout dans le bandeau Q4 : {bloc_q4!r}"
    )
    assert 'Refus Romain' in bloc_q4, (
        "le nom du locataire concerne a disparu avec le lien"
    )

def test_v1_bord_exact_somme_egale_p229_egale_divergence(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-V1-BORD-EXACT'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 300000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'V1BORD', 'Bord Beatrice', ANNEE_EXERCICE,
        total_decompte_syndic=300000,
        lignes=[('ascenseur', 0, 1)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 0)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['proposition'] == 300000, "le calcul a bouge : regle qui prime violee"
    incomplets = res['regularisations_ventilation_incomplete']
    assert incomplets and incomplets[0]['ecart'] == 300000 and incomplets[0]['sens'] == 'insuffisante', (
        "le semis ne construit plus le bord exact attendu (ecart=300000, insuffisante)"
    )

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is True, (
        "au bord exact somme==p229==divergence, la neutralisation n'a pas "
        "lieu — le plafond semble deja actif (ecretage) alors qu'il ne "
        "devrait pas encore reduire le potentiel a ce point precis"
    )
    assert not any(FRAGMENT_DIVERGENCE in a for a in synth['alertes']), (
        "l'alerte de divergence est maintenue au bord exact"
    )

def test_v2_un_centime_au_dela_du_majorant_maintient_l_alerte(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-V2-MAJORANT-PLUS-UN'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 200000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'V2MAJO', 'Majorant Marceline', ANNEE_EXERCICE,
        total_decompte_syndic=500000,
        lignes=[('ascenseur', 0, 1)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 400001)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['proposition'] == 200000, "le calcul a bouge : regle qui prime violee"
    incomplets = res['regularisations_ventilation_incomplete']
    assert incomplets and incomplets[0]['ecart'] == 500000 and incomplets[0]['sens'] == 'insuffisante', (
        "le semis ne construit plus l'ecart enorme attendu"
    )

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is False, (
        "a un centime au-dela du majorant fiscal absolu p229, la "
        "neutralisation a quand meme lieu — le potentiel semble depasser p229"
    )
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee alors qu'elle "
        "(2000,01 EUR) depasse le majorant fiscal absolu p229 (2000 EUR) "
        "d'un centime"
    )

def test_v3_le_plafond_ecrete_jamais_n_annule(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-V3-ECRETAGE-PAS-ANNULATION'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 100000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'V3ABSURDE', 'Absurde Aurelien', ANNEE_EXERCICE,
        total_decompte_syndic=50000000,
        lignes=[('ascenseur', 0, 1)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 95000)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['proposition'] == 100000, "le calcul a bouge : regle qui prime violee"
    incomplets = res['regularisations_ventilation_incomplete']
    assert incomplets and incomplets[0]['ecart'] == 50000000 and incomplets[0]['sens'] == 'insuffisante', (
        "le semis ne construit plus le decompte absurde attendu"
    )

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is True, (
        "une seule regularisation au decompte absurde (ecart >> p229) "
        "empeche la neutralisation d'une divergence pourtant PETITE (5000 c, "
        "tres inferieure a p229) : le plafond semble ANNULER le potentiel "
        "(tomber a 0) au lieu de l'ECRETER a p229"
    )
    assert not any(FRAGMENT_DIVERGENCE in a for a in synth['alertes']), (
        "l'alerte de divergence est maintenue alors que le potentiel ecrete "
        "a p229 (1000 EUR) couvre largement la divergence (50 EUR)"
    )

def test_v4_le_plafond_est_p229_jamais_proposition(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-V4-PLAFOND-EST-P229'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)

    _seed_regularisation(
        db_test, id_societe, 'V4RNR', 'Plafond Prudence', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', -100000, 0)])

    _seed_regularisation(
        db_test, id_societe, 'V4Q4', 'Plafond Philibert', ANNEE_EXERCICE,
        total_decompte_syndic=700000,
        lignes=[('ascenseur', 0, 1)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == -100000, (
        f"le semis ne construit plus le RNR NEGATIF attendu : {res['rnr']}"
    )

    assert res['proposition'] == 500000, (
        f"proposition = min(p229, max(0, p229-rnr)) = 500000 attendu, "
        f"obtenu {res['proposition']} — le plafond de proposition (D6) a "
        f"ete retire : on proposerait de reintegrer PLUS que ce qui a ete "
        f"deduit en A-1"
    )
    assert res['proposition'] <= res['p229'], (
        "proposition depasse p229 : on propose de reintegrer plus que les "
        "provisions deduites, ce que le CGI ne permet pas"
    )
    incomplets = {r['id_reg']: r for r in res['regularisations_ventilation_incomplete']}
    id_reg_q4 = 'REG-%s-LOC-REG-V4Q4' % ANNEE_EXERCICE
    assert incomplets[id_reg_q4]['ecart'] == 700000 and incomplets[id_reg_q4]['sens'] == 'insuffisante'

    SAISIE = 50000
    assert 0 <= SAISIE <= res['proposition'], (
        "le semis sort du domaine licite de la garde D5 : il ne prouverait "
        "plus rien sur le plafond"
    )
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, SAISIE)

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == SAISIE, (
        "la saisie n'a pas ete relue par le serveur : le verrou ne mesure rien"
    )
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is True, (
        "la divergence n'est pas neutralisee alors que le potentiel plafonne "
        "(500000) couvre les 450000 attendus — le plafond de proposition (D6) "
        "a-t-il ete retire, faisant remonter la divergence a 550000 ?"
    )
    assert not any(FRAGMENT_DIVERGENCE in a for a in synth['alertes']), (
        "l'alerte est maintenue alors que le potentiel couvre la divergence "
        "plafonnee : meme cause, le plafond de proposition a saute"
    )

TESTID_RNR_ZERO = 'fiscal-2072-reintegration-rnr-zero'

def test_rz1_contradiction_fermee_bandeau_ordonne_puis_alerte_se_tait(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-RZ1-CONTRADICTION'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'RZ1', 'Zero Zoe', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 0, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is True, (
        "le semis ne construit plus le cas exact du bandeau"
    )
    assert res['proposition'] == 500000, "le calcul a bouge : regle qui prime violee"

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 300000)

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 300000, (
        "la saisie n'a pas ete relue par le serveur : ce verrou serait vert "
        "meme si le bailleur n'avait rien saisi"
    )
    assert synth['divergence_neutralisee_par_rnr_quote_parts_absentes'] is True, (
        "la neutralisation n'est pas celle du troisieme temoin : l'absence "
        "d'alerte pourrait venir d'ailleurs"
    )

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    assert TESTID_RNR_ZERO in html, "le bandeau qui ORDONNE l'ajustement a disparu"
    assert FRAGMENT_DIVERGENCE not in html, (
        "l'ecran reproche au bailleur l'ecart qu'on vient explicitement de "
        "lui demander de creer — c'est le gronder d'avoir suivi notre "
        "propre conseil"
    )

def test_d8_rnr_nul_par_COMPENSATION_n_allume_pas_le_temoin(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D8-COMPENSATION'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'D8COMP', 'Compense Camille', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 50000, 0),
                ('Toiture', -50000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == 0, f"le semis ne compense plus : rnr = {res['rnr']}"
    assert res['rnr_quote_parts_absentes'] is False, (
        "le temoin s'allume sur une somme nulle alors que les quotes-parts "
        "sont RENSEIGNEES : il teste la somme au lieu de chaque ligne"
    )

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 300000)
    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 300000
    assert synth['divergence_neutralisee_par_rnr_quote_parts_absentes'] is False, (
        "la divergence est neutralisee par un temoin qui n'aurait pas du "
        "s'allumer"
    )
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee sans motif : rnr = 0 est JUSTE ici"
    )
    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    assert TESTID_RNR_ZERO not in html, (
        "le bandeau affirme que les quotes-parts sont toutes a 0 alors "
        "qu'elles valent +500 et -500 EUR"
    )

def test_d8_toutes_les_quotes_parts_a_zero_allume_toujours_le_temoin(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D8-TOUTES-A-ZERO'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'D8ZERO', 'Zero Zacharie', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 0, 0), ('Toiture', 0, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == 0
    assert res['rnr_quote_parts_absentes'] is True, (
        "le temoin ne s'allume plus quand TOUTES les quotes-parts sont a 0 : "
        "le correctif mord du mauvais cote"
    )

def test_d8_une_quote_part_NEGATIVE_SEULE_n_allume_pas_le_temoin(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D8-NEGATIVE-SEULE'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'D8NEG', 'Negative Ninon', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', -50000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == -50000, (
        f"le semis ne construit plus la quote-part negative : {res['rnr']}"
    )
    assert res['rnr_quote_parts_absentes'] is False, (
        "une quote-part NEGATIVE est comptee comme non renseignee : le "
        "compteur teste `> 0` au lieu de `!= 0`"
    )

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 300000)
    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['divergence_neutralisee_par_rnr_quote_parts_absentes'] is False
    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    assert TESTID_RNR_ZERO not in html, (
        "le bandeau affirme que les quotes-parts sont toutes a 0 alors "
        "qu'une vaut -500 EUR"
    )

def test_d8_une_ligne_fonds_travaux_non_nulle_n_eteint_pas_le_temoin(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D8-FONDS-TRAVAUX'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'D8FT', 'Travaux Therese', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 0, 0),
                ('Fonds travaux ALUR', 30000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == 0, (
        f"le fonds travaux n'est plus exclu du RNR : {res['rnr']}"
    )
    assert res['rnr_quote_parts_absentes'] is True, (
        "une ligne FONDS TRAVAUX non nulle eteint le temoin : le compteur "
        "des lignes non nulles est sorti du `if not exclu:` et ne suit plus "
        "la meme exclusion que le RNR"
    )

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    assert TESTID_RNR_ZERO in html, (
        "le bandeau a disparu alors que la seule ligne RETENUE est bien a 0"
    )

TESTID_QP_PARTIELLES = 'fiscal-2072-reintegration-qp-partielles'

def _seed_qp(db_test, id_societe, suffixe, nom, quotes, p229=500000):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, p229, ANNEE_EXERCICE)
    postes = ['Ravalement (art. 606)', 'Toiture', 'Facade', 'Chaudiere']
    _seed_regularisation(
        db_test, id_societe, suffixe, nom, ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[(postes[i], q, 0) for i, q in enumerate(quotes)])

def test_d9_ventilation_nr_partiellement_remplie_est_enfin_signalee(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D9-PARTIELLE'
    _seed_qp(db_test, id_societe, 'D9P', 'Partielle Pauline', [50000, 0, 0])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == 50000, f"le semis a change : rnr = {res['rnr']}"

    assert res['rnr_quote_parts_absentes'] is False, "temoin tout-a-zero allume"
    assert not res['regularisations_sans_ventilation'], "temoin D3 allume"
    assert not res['regularisations_ventilation_incomplete'], "temoin Q4 allume"

    partielles = res['rnr_quote_parts_partielles']
    assert len(partielles) == 1, (
        f"la ventilation partiellement remplie n'est pas signalee : "
        f"{partielles}"
    )
    assert partielles[0]['nb_lignes'] == 3
    assert partielles[0]['nb_renseignees'] == 1

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    bloc = ' '.join(_bloc_testid(html, TESTID_QP_PARTIELLES).split())

    assert 'Un 0 non renseigné se compte comme zéro.' in bloc, (
        f"le bandeau ne dit plus qu'un 0 non renseigne se compte comme zero : "
        f"{bloc!r}"
    )
    assert 'peut donc être' not in bloc and 'surestimée' not in bloc, (
        f"le bandeau parle encore d'une proposition surestimee : {bloc!r}"
    )
    assert 'ajustez le montant' not in bloc, (
        "ce bandeau ne doit JAMAIS conseiller d'ajuster le montant : c'est "
        "ce qui le dispense de neutraliser, et ce qui evite la "
        "contradiction que toute la serie D4->D8 ferme"
    )

def test_d9_ce_temoin_ALERTE_mais_ne_neutralise_PAS(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D9-PAS-DE-NEUTRALISATION'
    _seed_qp(db_test, id_societe, 'D9N', 'Neutre Norbert', [50000, 0, 0])
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 300000)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_partielles'], "le semis n'allume plus D9"
    assert res['proposition'] == 450000, (
        f"proposition = max(0, 500000-50000) attendue : {res['proposition']}"
    )

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 300000, "la saisie n'a pas ete relue"
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee : le temoin D9 s'est mis a "
        "NEUTRALISER, ce qui n'est pas sa decision de conception"
    )
    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    bloc = ' '.join(_bloc_testid(html, TESTID_QP_PARTIELLES).split())
    assert 'ne vous sera pas signalé' not in bloc, (
        f"le bandeau D9 annonce une neutralisation qui n'existe pas : {bloc!r}"
    )

def test_d9b_DEUX_regularisations_le_temoin_est_par_reg_pas_global(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D9B-DEUX-REGS'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'D9BA', 'Vide Valentine', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 0, 0)])
    _seed_regularisation(
        db_test, id_societe, 'D9BB', 'Pleine Prosper', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Toiture', 50000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == 50000, f"le semis a change : rnr = {res['rnr']}"
    assert res['rnr_quote_parts_absentes'] is False, (
        "le temoin GLOBAL s'allume : le semis ne construit plus le trou "
        "entre les deux granularites"
    )

    partielles = res['rnr_quote_parts_partielles']
    noms = sorted(p['locataire'] for p in partielles)
    assert noms == ['Vide Valentine'], (
        f"attendu la SEULE regularisation non renseignee, obtenu {noms}. "
        f"Si la regularisation renseignee y figure aussi, le predicat lit "
        f"les compteurs GLOBAUX au lieu de ceux de la regularisation "
        f"courante ; si la liste est vide, le trou de granularite est "
        f"rouvert et la quote-part non renseignee n'est signalee nulle part"
    )
    assert partielles[0]['nb_lignes'] == 1
    assert partielles[0]['nb_renseignees'] == 0

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    bloc = ' '.join(_bloc_testid(html, TESTID_QP_PARTIELLES).split())
    assert 'Vide Valentine' in bloc, f"la regularisation n'est pas nommee : {bloc!r}"
    assert 'Pleine Prosper' not in bloc, (
        f"la regularisation CORRECTEMENT renseignee est nommee dans "
        f"l'avertissement : {bloc!r}"
    )

def test_d9b_une_reg_TOUT_A_ZERO_a_cote_d_une_reg_COMPLETE_est_signalee(
        db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D9B-ZERO-ET-COMPLETE'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'D9BC', 'Complete Come', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 50000, 0),
                ('Toiture', 30000, 0)])
    _seed_regularisation(
        db_test, id_societe, 'D9BZ', 'Zero Zelie', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Facade', 0, 0), ('Chaudiere', 0, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == 80000
    assert res['rnr_quote_parts_absentes'] is False, (
        "le temoin GLOBAL s'allume : le semis ne construit plus le trou"
    )
    noms = sorted(p['locataire'] for p in res['rnr_quote_parts_partielles'])
    assert noms == ['Zero Zelie'], (
        f"attendu la SEULE regularisation tout-a-zero, obtenu {noms}. Liste "
        f"vide = le trou de granularite est rouvert et deux quotes-parts non "
        f"renseignees sont muettes ; 'Complete Come' present = le predicat "
        f"lit les compteurs globaux ou son bord haut est relache"
    )

def test_d9_bord_bas_toutes_les_quotes_parts_a_zero_n_est_PAS_partiel(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D9-BORD-BAS'
    _seed_qp(db_test, id_societe, 'D9BB', 'Bas Bastien', [0, 0])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is True, "le semis a change de cas"
    assert res['rnr_quote_parts_partielles'] == [], (
        "le tout-a-zero est signale comme PARTIEL : le bord bas est passe de "
        "`0 <` a `0 <=`, et les deux bandeaux se cumulent"
    )

def test_d9_bord_haut_toutes_renseignees_n_est_PAS_partiel(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D9-BORD-HAUT'
    _seed_qp(db_test, id_societe, 'D9BH', 'Haut Hortense', [50000, 30000])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == 80000, "le semis a change"
    assert res['rnr_quote_parts_absentes'] is False
    assert res['rnr_quote_parts_partielles'] == [], (
        "une ventilation COMPLETE est signalee comme partielle : le bord "
        "haut est passe de `< nb_retenues` a `<= nb_retenues`, et le "
        "bailleur qui a tout renseigne recoit une alerte"
    )

def test_d9_ventilation_COMPLETE_plus_une_ligne_ALUR_n_alerte_PAS(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D9-COMPLETE-PLUS-ALUR'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'D9CA', 'Complete Clemence', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 50000, 0),
                ('Fonds travaux ALUR', 90000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == 50000, (
        f"le fonds travaux n'est plus exclu du RNR : {res['rnr']}"
    )
    assert res['rnr_quote_parts_absentes'] is False
    assert res['rnr_quote_parts_partielles'] == [], (
        "une ventilation COMPLETE accompagnee d'une ligne fonds travaux est "
        "signalee comme partielle : le denominateur du predicat compte les "
        "lignes EXCLUES (len(lignes_r)) au lieu des lignes RETENUES"
    )

def test_d9_une_ligne_fonds_travaux_ne_fausse_pas_le_compte(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D9-FONDS-TRAVAUX'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'D9FT', 'Travaux Tancrede', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 50000, 0),
                ('Toiture', 0, 0),
                ('Fonds travaux ALUR', 90000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == 50000, (
        f"le fonds travaux n'est plus exclu du RNR : {res['rnr']}"
    )
    partielles = res['rnr_quote_parts_partielles']
    assert len(partielles) == 1, "la ventilation partielle n'est pas vue"
    assert partielles[0]['nb_lignes'] == 2, (
        f"le fonds travaux est compte dans le total des lignes retenues : "
        f"{partielles[0]['nb_lignes']} au lieu de 2"
    )
    assert partielles[0]['nb_renseignees'] == 1, (
        f"le fonds travaux est compte comme quote-part renseignee : "
        f"{partielles[0]['nb_renseignees']} au lieu de 1"
    )

def test_d8_p229_nul_le_bandeau_n_ordonne_plus_un_geste_impossible(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D8-P229-NUL'
    _seed_societe(db_test, id_societe)

    _seed_regularisation(
        db_test, id_societe, 'D8P229', 'Nulle Nadege', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 0, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['p229'] == 0, f"le semis ne construit plus p229 = 0 : {res['p229']}"
    assert res['rnr_quote_parts_absentes'] is True, (
        "le temoin doit rester VRAI : le correctif porte sur l'AFFICHAGE, "
        "pas sur le temoin"
    )
    assert res['proposition'] == 0

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    assert TESTID_RNR_ZERO not in html, (
        "le bandeau ORDONNE d'ajuster un montant alors que la proposition "
        "vaut 0 et que la garde refusera toute saisie non nulle"
    )

def test_rz2_bandeau_annonce_la_neutralisation_quand_elle_joue(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-RZ2-ANNONCE'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'RZ2', 'Annonce Anne', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 0, 0)])
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 300000)

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 300000, "la saisie n'a pas ete relue"
    assert synth['divergence_neutralisee_par_rnr_quote_parts_absentes'] is True, (
        "l'ecart de saisie n'est plus neutralise par le temoin rnr-zero alors "
        "que la neutralisation a bien lieu ici (divergence 200000 <= p229)"
    )
    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    bloc = ' '.join(_bloc_testid(html, TESTID_RNR_ZERO).split())
    assert 'ne vous sera pas signalé' not in bloc, (
        f"le bandeau rnr-zero redit une phrase retiree de l'ecran : {bloc!r}"
    )

def test_rz2_bandeau_ne_ment_pas_quand_le_plancher_maintient_l_alerte(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-RZ2-PLANCHER-MAINTIENT'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'RZ2B', 'Parle Patricia', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 0, 0)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 1300000)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is True
    assert res['proposition'] == 500000, "le calcul a bouge : regle qui prime violee"

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    bloc = ' '.join(_bloc_testid(html, TESTID_RNR_ZERO).split())
    assert 'ne vous sera pas signalé' not in bloc, (
        f"le bandeau affirme que l'ecart ne sera pas signale alors que le "
        f"plancher maintient l'alerte de divergence : {bloc!r}"
    )
    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 1300000, "la saisie n'a pas ete relue"
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee alors que le plancher aurait du "
        "la maintenir (divergence 8000 EUR > p229 5000 EUR)"
    )

def test_rz3_bord_exact_p229_egale_divergence_neutralise_encore(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-RZ3-BORD-EXACT'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 300000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'RZ3', 'Bord Beatrice', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 0, 0)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 0)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is True
    assert res['proposition'] == 300000, "le calcul a bouge : regle qui prime violee"

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['divergence_neutralisee_par_rnr_quote_parts_absentes'] is True, (
        "a l'egalite EXACTE p229 == divergence, la neutralisation (>=) n'a "
        "pas lieu — le plancher se comporte comme un `>` strict"
    )
    assert not any(FRAGMENT_DIVERGENCE in a for a in synth['alertes']), (
        "l'alerte de divergence est maintenue a l'egalite exacte"
    )

def test_rz3_un_centime_au_dela_du_plancher_maintient_l_alerte(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-RZ3-UN-CENTIME'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 300000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'RZ3B', 'Centime Colette', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 0, 0)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 600001)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is True
    assert res['proposition'] == 300000, "le calcul a bouge : regle qui prime violee"

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['divergence_neutralisee_par_rnr_quote_parts_absentes'] is False, (
        "a un centime au-dela du plancher, la neutralisation a quand meme "
        "lieu — le plancher semble absent ou mal borne"
    )
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee alors qu'elle depasse "
        "le plancher (p229) d'un centime"
    )

def test_rz7_bord_un_centime_sous_la_proposition_reste_neutralise(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-RZ7-SOUS'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'RZ7A', 'Sous Sylvie', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 0, 0)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 499999)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is True
    assert res['proposition'] == 500000, "le calcul a bouge : regle qui prime violee"

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)

    assert synth['lignes']['2h']['montant'] == 499999, (
        "la saisie relue par le serveur n'est pas celle qu'on croit : le "
        "verrou ne mesure pas le centime qu'il revendique"
    )
    assert synth['divergence_neutralisee_par_rnr_quote_parts_absentes'] is True, (
        "un centime SOUS la proposition n'est plus neutralise : la garde "
        "directionnelle mord du mauvais cote et rouvre la contradiction que "
        "ce lot ferme"
    )
    assert not any(FRAGMENT_DIVERGENCE in a for a in synth['alertes']), (
        "l'alerte de divergence reproche une sous-declaration d'un centime, "
        "alors que le bandeau ORDONNE cet ajustement"
    )

def test_rz7_bord_un_centime_au_dessus_de_la_proposition_maintient_l_alerte(
        db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-RZ7-AU-DESSUS'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'RZ7B', 'Dessus Denise', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 0, 0)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 500001)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is True
    assert res['proposition'] == 500000, "le calcul a bouge : regle qui prime violee"

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['divergence_neutralisee_par_rnr_quote_parts_absentes'] is False, (
        "un centime AU-DESSUS de la proposition est neutralise : la garde "
        "est restee SYMETRIQUE (valeur absolue) alors que le temoin est "
        "directionnel"
    )
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee sur une SUR-declaration, qu'aucun "
        "mecanisme de ce temoin ne peut expliquer"
    )

def test_rz7_double_saisie_le_bandeau_ne_declare_plus_normal_un_ecart_qui_ne_l_est_pas(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-RZ7-DOUBLE'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 120000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'RZ7C', 'Double Dominique', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 0, 0)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 240000)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is True
    assert res['proposition'] == 120000, "le calcul a bouge : regle qui prime violee"

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    bloc = ' '.join(_bloc_testid(html, TESTID_RNR_ZERO).split())
    assert 'ne vous sera pas signalé' not in bloc, (
        f"le bandeau declare NORMAL un ecart de sur-declaration que rien ne "
        f"peut expliquer — c'est l'ecran qui ment au bailleur : {bloc!r}"
    )
    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 240000, "la saisie n'a pas ete relue"
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee sur une saisie enregistree DEUX "
        "FOIS (2*p229) : le seul garde-fou qui pouvait attraper la faute est "
        "eteint"
    )

def test_rz8_ligne_230_negative_le_plancher_est_le_seul_refus_et_il_tient(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-RZ8-NEGATIF'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'RZ8', 'Negatif Nadine', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 0, 0)])

    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO reintegrations_provisions_copro "
        "(id_societe, annee, montant, detail_calcul, notes, date_saisie, "
        " archive) VALUES (?, ?, ?, '', '', ?, 0)",
        (id_societe, ANNEE_DECLARATION, -10000, f'{ANNEE_DECLARATION}-04-01'))
    conn.commit()
    conn.close()

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is True
    assert res['proposition'] == 500000, "le calcul a bouge : regle qui prime violee"

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)

    assert synth['lignes']['2h']['montant'] == -10000, (
        "la ligne 230 negative n'a pas ete relue : ce verrou ne mesure rien"
    )
    assert synth['divergence_neutralisee_par_rnr_quote_parts_absentes'] is False, (
        "une ligne 230 NEGATIVE est neutralisee. La garde directionnelle ne "
        "peut pas l'attraper (-10000 <= 500000) : c'est le PLANCHER qui a "
        "ete retire ou affaibli"
    )
    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    bloc = ' '.join(_bloc_testid(html, TESTID_RNR_ZERO).split())
    assert 'ne vous sera pas signalé' not in bloc, (
        f"l'ecran declare NORMAL un ecart portant une ligne 2h NEGATIVE : "
        f"{bloc!r}"
    )
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee sur une ligne 230 negative"
    )

def test_rz4_jumeau_q4_neutralise_seul_sans_le_troisieme_temoin(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-RZ4-Q4-SEUL'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'RZ4Q4', 'Seul Sylvain', ANNEE_EXERCICE,
        total_decompte_syndic=500000, lignes=[('ascenseur', 10000, 1)])
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 300000)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is False, (
        "le semis construit a tort le troisieme temoin"
    )

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is True
    assert synth['divergence_neutralisee_par_rnr_quote_parts_absentes'] is False, (
        "le troisieme temoin s'attribue a tort une neutralisation qui vient de Q4"
    )
    assert not any(FRAGMENT_DIVERGENCE in a for a in synth['alertes'])

def test_rz4_jumeau_sans_ventilation_neutralise_seul_sans_le_troisieme_temoin(
        db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-RZ4-D3-SEUL'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'RZ4D3', 'Seule Solange', ANNEE_EXERCICE,
        lignes=None)
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 100000)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is False, (
        "aucune ligne non recuperable RETENUE : le troisieme temoin ne "
        "devrait pas se declencher ici"
    )
    assert res['regularisations_sans_ventilation'], "le semis ne construit plus le cas D3"

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['divergence_neutralisee_par_rnr_quote_parts_absentes'] is False, (
        "le troisieme temoin s'attribue a tort une neutralisation qui vient "
        "du jumeau sans_ventilation"
    )
    assert not any(FRAGMENT_DIVERGENCE in a for a in synth['alertes']), (
        "l'alerte de divergence n'est pas neutralisee par le jumeau "
        "sans_ventilation (D3), qui pourtant n'a pas de plancher"
    )

def test_rz5_le_troisieme_temoin_neutralise_seul_meme_si_q4_est_insuffisant(
        db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-RZ5-INTERACTION-ASYMETRIQUE'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 1000000, ANNEE_EXERCICE)

    _seed_regularisation(
        db_test, id_societe, 'RZ5Q4', 'Insuffisant Igor', ANNEE_EXERCICE,
        total_decompte_syndic=100000, lignes=[('ascenseur', 50000, 1)])

    _seed_regularisation(
        db_test, id_societe, 'RZ5RZ', 'Zero Zelie', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 0, 0)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 800000)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['proposition'] == 1000000, "le calcul a bouge : regle qui prime violee"
    assert res['rnr_quote_parts_absentes'] is True
    assert not res['regularisations_sans_ventilation']
    incomplets = res['regularisations_ventilation_incomplete']
    assert incomplets and incomplets[0]['ecart'] == 50000, (
        "le semis ne construit plus le cas Q4 insuffisant attendu"
    )

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is False, (
        "Q4 seul ne devrait PAS suffire (potentiel 50000 < divergence 200000)"
    )
    assert synth['divergence_neutralisee_par_rnr_quote_parts_absentes'] is True, (
        "le troisieme temoin devrait neutraliser SEUL (potentiel p229=1000000 "
        ">= divergence 200000), independamment de l'insuffisance de Q4"
    )
    assert not any(FRAGMENT_DIVERGENCE in a for a in synth['alertes']), (
        "l'alerte de divergence est maintenue alors qu'un seul des deux "
        "temoins suffisait a la neutraliser : la neutralisation semble "
        "exiger a tort que LES DEUX planchers soient satisfaits ENSEMBLE"
    )

def test_rz5_aucun_des_trois_temoins_ne_suffit_alerte_maintenue(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-RZ5-AUCUN-NE-SUFFIT'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 300000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'RZ5NQ4', 'Aucun Exemple', ANNEE_EXERCICE,
        total_decompte_syndic=100000, lignes=[('ascenseur', 50000, 1)])
    _seed_regularisation(
        db_test, id_societe, 'RZ5NRZ', 'Aucun Zoe', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 0, 0)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 1100000)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['proposition'] == 300000, "le calcul a bouge : regle qui prime violee"
    assert res['rnr_quote_parts_absentes'] is True

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is False
    assert synth['divergence_neutralisee_par_rnr_quote_parts_absentes'] is False
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee alors qu'AUCUN des trois temoins "
        "ne couvre seul cette divergence (Q4 et le troisieme sont tous deux "
        "plafonnes a p229)"
    )

def test_rz5_les_trois_temoins_vrais_ensemble_une_seule_neutralisation(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-RZ5-TROIS-ENSEMBLE'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)

    _seed_regularisation(
        db_test, id_societe, 'RZ5D3', 'Ensemble Emile', ANNEE_EXERCICE,
        lignes=None)

    _seed_regularisation(
        db_test, id_societe, 'RZ5Q4B', 'Ensemble Quentin', ANNEE_EXERCICE,
        total_decompte_syndic=500000, lignes=[('ascenseur', 10000, 1)])

    _seed_regularisation(
        db_test, id_societe, 'RZ5RZB', 'Ensemble Zoe', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 0, 0)])
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 100000)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['regularisations_sans_ventilation'], "le cas D3 a disparu du semis"
    assert res['rnr_quote_parts_absentes'] is True
    assert res['regularisations_ventilation_incomplete'], "le cas Q4 a disparu du semis"
    synth_rz5 = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth_rz5['lignes']['2h']['montant'] == 100000, "la saisie n'a pas ete relue"

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    assert html.count(FRAGMENT_DIVERGENCE) == 0, (
        "l'alerte de divergence apparait alors qu'au moins un temoin sur "
        "trois devrait neutraliser"
    )
    assert TESTID_VENTILATION_ABSENTE in html
    assert TESTID_Q4 in html
    assert TESTID_RNR_ZERO in html

    for cle, quel, attendu in (('divergence_neutralisee_par_sans_ventilation', 'D3', True),
                               ('divergence_neutralisee_par_ventilation_incomplete', 'Q4', False),
                               ('divergence_neutralisee_par_rnr_quote_parts_absentes', 'rnr-zero', False)):
        assert synth_rz5[cle] is attendu, (
            f"temoin {quel} : neutralisation = {synth_rz5[cle]}, attendu {attendu}. "
            f"Avec les trois temoins vrais, D3 doit neutraliser SEUL — sinon deux "
            f"ou trois temoins revendiquent la meme neutralisation."
        )
    for testid in (TESTID_VENTILATION_ABSENTE, TESTID_Q4, TESTID_RNR_ZERO):
        bloc = ' '.join(_bloc_testid(html, testid).split())
        assert 'ne vous sera pas signalé' not in bloc, (
            f"un bandeau redit une phrase retiree de l'ecran : {bloc!r}"
        )

def test_rz6_orphelin_sans_societe_ne_rescape_pas_le_troisieme_temoin_insuffisant(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-RZ6-NE-RESCAPE-PAS'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 300000, ANNEE_EXERCICE)

    _seed_regularisation(
        db_test, id_societe, 'RZ6RZ', 'Insuffisant Ines', ANNEE_EXERCICE,
        lignes=[('Ravalement (art. 606)', 0, 0)])

    _seed_regularisation(
        db_test, id_societe, 'RZ6ORPH', 'Orpheline Odile', ANNEE_EXERCICE,
        id_bien_affecte='', lignes=[('Ravalement (art. 606)', 15000, 0)])

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 1100000)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['proposition'] == 300000, "le calcul a bouge : regle qui prime violee"
    assert res['rnr_quote_parts_absentes'] is True
    assert res['regularisations_sans_societe'], "le semis ne construit plus le cas Q3b"

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['divergence_neutralisee_par_rnr_quote_parts_absentes'] is False, (
        "le troisieme temoin ne devrait pas neutraliser : sa divergence "
        "depasse son propre plancher (p229)"
    )

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    assert TESTID_Q3B in html, "le bandeau Q3b a disparu"
    assert synth['lignes']['2h']['montant'] == 1100000, "la saisie n'a pas ete relue"
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee alors qu'AUCUN temoin ne devrait "
        "la neutraliser ici (Q3b ne neutralise jamais, et le troisieme "
        "depasse son propre plancher)"
    )

def _semis_q4_seul(db_test, id_societe, suffixe, nom):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, suffixe, nom, ANNEE_EXERCICE,
        total_decompte_syndic=500000,
        lignes=[('ascenseur', 300000, 1)])

def test_q4d1_un_centime_au_dessus_de_la_proposition_maintient_l_alerte(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4D1-AU-DESSUS'
    _semis_q4_seul(db_test, id_societe, 'Q4D1', 'Dessus Damien')
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 500001)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['proposition'] == 500000, "le calcul a bouge : regle qui prime violee"
    assert res['rnr_quote_parts_absentes'] is False, (
        "le semis allume aussi le troisieme temoin : Q4 n'est plus isole"
    )
    assert res['regularisations_ventilation_incomplete'], "Q4 n'est pas allume"

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 500001, (
        "la saisie relue n'est pas celle qu'on croit : le verrou ne mesure "
        "pas le centime qu'il revendique"
    )
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is False, (
        "un centime AU-DESSUS de la proposition est neutralise par Q4 : la "
        "garde est restee SYMETRIQUE (valeur absolue) alors que le temoin "
        "est directionnel"
    )
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee sur une SUR-declaration"
    )

def test_q4d2_un_centime_sous_la_proposition_reste_neutralise(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4D2-SOUS'
    _semis_q4_seul(db_test, id_societe, 'Q4D2', 'Sous Sabine')
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 499999)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is False, (
        "le semis allume aussi le troisieme temoin : Q4 n'est plus isole"
    )
    assert res['regularisations_ventilation_incomplete'], "Q4 n'est pas allume"

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 499999, (
        "la saisie relue n'est pas celle qu'on croit"
    )
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is True, (
        "un centime SOUS la proposition n'est plus neutralise : la garde "
        "mord du mauvais cote et rouvre la contradiction que Q4 ferme"
    )
    assert not any(FRAGMENT_DIVERGENCE in a for a in synth['alertes']), (
        "l'alerte reproche une sous-declaration d'un centime"
    )

def test_q4d3_saisie_negative_que_le_plancher_ne_voit_pas_est_refusee(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4D3-NEGATIF'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'Q4D3RNR', 'Negatif Nathan', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 200000, 0)])
    _seed_regularisation(
        db_test, id_societe, 'Q4D3Q4', 'Negatif Noemie', ANNEE_EXERCICE,
        total_decompte_syndic=400000,
        lignes=[('ascenseur', 0, 1)])
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO reintegrations_provisions_copro "
        "(id_societe, annee, montant, detail_calcul, notes, date_saisie, "
        " archive) VALUES (?, ?, ?, '', '', ?, 0)",
        (id_societe, ANNEE_DECLARATION, -1, f'{ANNEE_DECLARATION}-04-01'))
    conn.commit()
    conn.close()

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == 200000 and res['proposition'] == 300000, (
        f"le semis ne construit plus proposition < p229 : {res['proposition']}"
    )
    ecarts = [r['ecart'] for r in res['regularisations_ventilation_incomplete']]
    assert ecarts == [400000], f"potentiel attendu 400000, obtenu {ecarts}"

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == -1, (
        "la ligne 230 negative n'a pas ete relue : ce verrou ne mesure rien"
    )
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is False, (
        "UN SEUL CENTIME negatif est neutralise par Q4. Le plancher ne peut "
        "pas l'attraper ici (300001 <= 400000) : c'est la BORNE BASSE qui a "
        "ete retiree, ou deplacee sous 0 (`-1 <=` au lieu de `0 <=`)"
    )
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee sur une ligne 230 negative"
    )

def test_d6_bord_rnr_un_centime_negatif_la_proposition_est_plafonnee(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D6-BORD-MOINS-UN'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'D6BORD', 'Bord Bernadette', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', -1, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == -1, f"le semis ne construit plus rnr = -1 : {res['rnr']}"
    assert res['p229'] == 500000
    assert res['proposition'] == 500000, (
        f"UN SEUL CENTIME d'avoir syndic fait proposer {res['proposition']} "
        f"au lieu de p229 (500000) : le plafond de proposition est absent"
    )

def test_d6_bord_rnr_nul_les_deux_formulations_coincident(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D6-BORD-ZERO'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'D6ZERO', 'Zero Zoe', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 0, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == 0
    assert res['proposition'] == 500000, (
        "a rnr == 0 la proposition doit valoir p229 : le plafond mord du "
        "mauvais cote"
    )

def _input_montant(html):
    """Documentation retirée de la version publique."""
    i = html.index('id="reintegration-montant"')
    return html[html.rfind('<', 0, i):html.index('>', i) + 1]

def test_d6_le_pre_remplissage_suit_la_proposition_jamais_p229(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D6-PRE-REMPLI-RNR-POSITIF'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'D6PRP', 'Positif Paulette', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 200000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['p229'] == 500000 and res['rnr'] == 200000
    assert res['proposition'] == 300000, (
        f"le semis ne fait plus differer proposition de p229 : "
        f"{res['proposition']} vs {res['p229']}"
    )
    assert res['proposition'] != res['p229'], (
        "proposition et p229 sont redevenues confondues : ce verrou ne "
        "distingue plus les deux sources de pre-remplissage"
    )

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    champ = _input_montant(html)

    assert 'value=""' in champ, (
        f"le champ n'est plus vide sans saisie : {champ!r}"
    )
    assert 'value="3000.00"' not in champ, (
        f"le champ pre-remplit la PROPOSITION (3 000 EUR) : {champ!r}"
    )
    assert 'value="5000.00"' not in champ, (
        f"le champ pre-remplit p229 (5 000 EUR) : le bailleur qui confirme "
        f"sur-declare 2 000 EUR. Champ : {champ!r}"
    )

def test_d6_rnr_superieur_a_p229_la_proposition_est_zero_jamais_negative(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D6-RNR-SUP-P229'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 100000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'D6SUP', 'Superieur Suzanne', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 300000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['p229'] == 100000 and res['rnr'] == 300000, (
        f"le semis ne construit plus rnr > p229 : p229={res['p229']} "
        f"rnr={res['rnr']}"
    )
    assert res['proposition'] == 0, (
        f"proposition = {res['proposition']} au lieu de 0 : le plancher "
        f"max(0, ...) a saute et on propose un montant NEGATIF"
    )
    assert res['proposition'] >= 0, "proposition negative"

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    assert 'value="-' not in html, (
        "l'ecran pre-remplit un montant NEGATIF dans le champ de "
        "reintegration"
    )

def test_d6_l_ecran_ne_pre_remplit_plus_plus_que_les_provisions_deduites(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D6-PRE-REMPLI'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'D6PRE', 'Prerempli Pierre', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', -100000, 0)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == -100000 and res['p229'] == 500000
    assert res['proposition'] == 500000, "le plafond D6 n'a pas joue"

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    champ = _input_montant(html)

    assert 'value=""' in champ, (
        f"le champ n'est plus vide sans saisie : {champ!r}"
    )
    assert 'value="5000.00"' not in champ, (
        f"le champ pre-remplit le montant plafonne (5 000 EUR) : {champ!r}"
    )
    assert 'value="6000.00"' not in champ, (
        f"l'ecran PRE-REMPLIT 6 000 EUR alors que 5 000 EUR seulement ont "
        f"ete deduits en A-1 : confirmer ce pre-rempli sur-declare 1 000 EUR "
        f"sans declencher la moindre alerte. Champ : {champ!r}"
    )

def test_q4d6_la_borne_haute_porte_sur_proposition_jamais_sur_p229(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4D6-BORNE-SUR-PROPOSITION'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'Q4D6RNR', 'Borne Blandine', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 200000, 0)])
    _seed_regularisation(
        db_test, id_societe, 'Q4D6Q4', 'Borne Bertrand', ANNEE_EXERCICE,
        total_decompte_syndic=400000,
        lignes=[('ascenseur', 0, 1)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr'] == 200000 and res['proposition'] == 300000, (
        f"le semis ne construit plus proposition < p229 : {res['proposition']}"
    )
    assert res['proposition'] < res['p229'], (
        "proposition et p229 sont redevenues confondues : ce verrou ne "
        "distingue plus les deux formulations de la borne haute"
    )
    assert res['rnr_quote_parts_absentes'] is False, "Q4 n'est pas isole"

    assert res['regularisations_ventilation_incomplete'], "Q4 n'est pas allume"

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 400000)

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 400000, "la saisie n'a pas ete relue"
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is False, (
        "une SUR-declaration situee entre proposition (300000) et p229 "
        "(500000) est neutralisee : la borne haute porte sur `p229` au lieu "
        "de `proposition`"
    )
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee sur une sur-declaration de 1 000 EUR"
    )

def test_q4d4_les_deux_temoins_ensemble_q4_ne_rachete_plus_la_sur_declaration(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-Q4D4-INTERACTION'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'Q4D4RZ', 'Duo Delphine', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 0, 0)])
    _seed_regularisation(
        db_test, id_societe, 'Q4D4Q4', 'Duo Damien', ANNEE_EXERCICE,
        total_decompte_syndic=500000,
        lignes=[('ascenseur', 300000, 1)])

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['rnr_quote_parts_absentes'] is True, "le temoin rnr-zero n'est pas allume"
    assert res['regularisations_ventilation_incomplete'], "le temoin Q4 n'est pas allume"
    assert res['proposition'] == 500000

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 600000)

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 600000
    assert synth['divergence_neutralisee_par_rnr_quote_parts_absentes'] is False
    assert synth['divergence_neutralisee_par_ventilation_incomplete'] is False, (
        "Q4 rachete encore la sur-declaration et ANNULE D4 sur le meme ecran"
    )
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee alors qu'AUCUN des deux temoins ne peut "
        "expliquer une sur-declaration"
    )

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    for testid, quel in ((TESTID_RNR_ZERO, 'rnr-zero'), (TESTID_Q4, 'Q4')):
        bloc = ' '.join(_bloc_testid(html, testid).split())
        assert 'ne vous sera pas signalé' not in bloc, (
            f"le bandeau {quel} declare NORMAL une sur-declaration : "
            f"{bloc!r}"
        )

TESTID_SV = 'fiscal-2072-reintegration-ventilation-absente'

def _semis_d3_seul(db_test, id_societe, suffixe, nom):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, suffixe, nom, ANNEE_EXERCICE,
        total_decompte_syndic=0, lignes=None)

def _d3_isole(res):
    """Documentation retirée de la version publique."""
    assert res['regularisations_sans_ventilation'], "le semis n'allume pas D3"
    assert res['rnr_quote_parts_absentes'] is False, "le semis n'isole plus D3"
    assert not res['regularisations_ventilation_incomplete'], (
        "le semis allume aussi Q4 : l'absence d'alerte pourrait venir de lui"
    )
    assert res['proposition'] == 500000

def test_d7_un_centime_au_dessus_de_la_proposition_maintient_l_alerte(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D7-AU-DESSUS'
    _semis_d3_seul(db_test, id_societe, 'D7A', 'Dessus Delphine')
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 500001)

    _d3_isole(_proposition(id_societe, ANNEE_DECLARATION))

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 500001, (
        "la saisie relue n'est pas celle qu'on croit"
    )
    assert synth['divergence_neutralisee_par_sans_ventilation'] is False, (
        "un centime AU-DESSUS de la proposition est neutralise par D3 : la "
        "clause est restee un `not` NU sur la presence du temoin"
    )
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee sur une SUR-declaration"
    )

def test_d7_un_centime_sous_la_proposition_reste_neutralise(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D7-SOUS'
    _semis_d3_seul(db_test, id_societe, 'D7B', 'Sous Solange')
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 499999)

    _d3_isole(_proposition(id_societe, ANNEE_DECLARATION))

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 499999
    assert synth['divergence_neutralisee_par_sans_ventilation'] is True, (
        "un centime SOUS la proposition n'est plus neutralise : la garde "
        "mord du mauvais cote et gronde le bailleur d'avoir suivi le conseil"
    )
    assert not any(FRAGMENT_DIVERGENCE in a for a in synth['alertes']), (
        "l'alerte reproche une sous-declaration d'un centime"
    )

def test_d7_saisie_negative_la_garde_est_le_seul_filtre_de_ce_temoin(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D7-NEGATIF'
    _semis_d3_seul(db_test, id_societe, 'D7C', 'Negatif Nicole')
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO reintegrations_provisions_copro "
        "(id_societe, annee, montant, detail_calcul, notes, date_saisie, "
        " archive) VALUES (?, ?, ?, '', '', ?, 0)",
        (id_societe, ANNEE_DECLARATION, -1, f'{ANNEE_DECLARATION}-04-01'))
    conn.commit()
    conn.close()

    _d3_isole(_proposition(id_societe, ANNEE_DECLARATION))

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == -1, (
        "la ligne 230 negative n'a pas ete relue : ce verrou ne mesure rien"
    )
    assert synth['divergence_neutralisee_par_sans_ventilation'] is False, (
        "UN SEUL CENTIME negatif est rachete par D3, qui n'a aucun plancher "
        "pour le rattraper : la borne basse a ete retiree"
    )
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee sur une ligne 230 negative"
    )

def test_d7_la_borne_haute_porte_sur_proposition_jamais_sur_p229(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D7-BORNE-SUR-PROPOSITION'
    _seed_societe(db_test, id_societe)
    _seed_p229(db_test, id_societe, 500000, ANNEE_EXERCICE)
    _seed_regularisation(
        db_test, id_societe, 'D7FRNR', 'Borne Barnabe', ANNEE_EXERCICE,
        total_decompte_syndic=0,
        lignes=[('Ravalement (art. 606)', 200000, 0)])
    _seed_regularisation(
        db_test, id_societe, 'D7FSV', 'Borne Blanche', ANNEE_EXERCICE,
        total_decompte_syndic=0, lignes=None)

    res = _proposition(id_societe, ANNEE_DECLARATION)
    assert res['regularisations_sans_ventilation'], "le semis n'allume pas D3"
    assert res['rnr_quote_parts_absentes'] is False, "le semis n'isole plus D3"
    assert not res['regularisations_ventilation_incomplete'], "Q4 est allume"
    assert res['rnr'] == 200000 and res['proposition'] == 300000, (
        f"le semis ne construit plus proposition < p229 : {res['proposition']}"
    )
    assert res['proposition'] < res['p229'], (
        "proposition et p229 sont redevenues confondues : ce verrou ne "
        "distingue plus les deux formulations de la borne haute"
    )

    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 400000)

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 400000, "la saisie n'a pas ete relue"
    assert synth['divergence_neutralisee_par_sans_ventilation'] is False, (
        "une SUR-declaration situee entre proposition (300000) et p229 "
        "(500000) est neutralisee : la borne haute porte sur `p229` au lieu "
        "de `proposition`"
    )
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee sur une sur-declaration de 1 000 EUR"
    )

def test_d7_une_saisie_de_zero_confirmee_reste_neutralisee(db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D7-ZERO-CONFIRME'
    _semis_d3_seul(db_test, id_societe, 'D7G', 'Zero Zephirine')
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 0)

    _d3_isole(_proposition(id_societe, ANNEE_DECLARATION))

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 0, (
        "le 0 confirme n'a pas ete relu : le verrou ne mesure rien"
    )
    assert synth['divergence_neutralisee_par_sans_ventilation'] is True, (
        "une saisie de 0 CONFIRMEE n'est plus neutralisee : la borne basse "
        "est devenue STRICTE (`0 <`) et gronde le bailleur d'avoir suivi le "
        "conseil du bandeau jusqu'au bout"
    )
    assert not any(FRAGMENT_DIVERGENCE in a for a in synth['alertes']), (
        "l'alerte reproche un 0 confirme, geste que le bandeau conseille"
    )

def test_d7_le_bandeau_d3_annonce_sa_neutralisation_quand_elle_joue(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D7-BANDEAU-VRAI'
    _semis_d3_seul(db_test, id_societe, 'D7D', 'Bandeau Beryle')
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 300000)

    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 300000, "la saisie n'a pas ete relue"
    assert synth['divergence_neutralisee_par_sans_ventilation'] is True, (
        "la divergence n'est plus neutralisee par D3 alors que la "
        "neutralisation a bien lieu (saisie 300000 sous la proposition 500000)"
    )
    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    bloc = ' '.join(_bloc_testid(html, TESTID_SV).split())
    assert 'ne vous sera pas signalé' not in bloc, (
        f"le bandeau D3 redit une phrase retiree de l'ecran : {bloc!r}"
    )

def test_d7_le_bandeau_d3_ne_ment_plus_quand_la_garde_refuse(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-D7-BANDEAU-FAUX'
    _semis_d3_seul(db_test, id_societe, 'D7E', 'Menteur Martine')
    _enregistrer_saisie(id_societe, ANNEE_DECLARATION, 900000)

    html = _ecran(app_test, id_societe, ANNEE_DECLARATION)
    bloc = ' '.join(_bloc_testid(html, TESTID_SV).split())
    assert 'ne vous sera pas signalé' not in bloc, (
        f"le bandeau D3 affirme que l'ecart ne sera pas signale alors que "
        f"l'alerte est emise juste au-dessus : {bloc!r}"
    )
    synth = _synthese_2072(id_societe, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 900000, "la saisie n'a pas ete relue"
    assert synth['divergence_neutralisee_par_sans_ventilation'] is False, (
        "la divergence est neutralisee par D3 sur une sur-declaration (garde directionnelle absente)"
    )
    assert not _divergence_neutralisee(synth), (
        "la divergence est neutralisee sur une sur-declaration"
    )
