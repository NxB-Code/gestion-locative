"""Documentation retirée de la version publique."""
import sqlite3

from tests.test_regularisation_ajouter_rouvrir import (  # noqa: E402
    ANNEE,
    CHARGES_APPELEES_CENTS,
    CHARGES_REELLES_CENTS,
    DATE_ENVOI,
    DATE_REG,
    ID_LOCATAIRE,
    ID_REG,
    ID_SYNDIC,
    NOTES,
    STATUT,
    TOTAL_DECOMPTE_CENTS,
    _lire_regularisation,
    _seed_base,
    _seed_regularisation_complete,
)

TESTID_BANDEAU = 'regularisation-form-archivee'
URL_FORM = '/regularisation/ajouter'

def _semis(db_test):
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)

def _archiver_par_l_ecran(app_test):
    """Documentation retirée de la version publique."""
    resp = app_test.post(f'/regularisation/{ID_REG}/supprimer',
                         follow_redirects=True)
    assert resp.status_code == 200, "la route d'archivage a change de contrat"
    assert 'archivée avec succès' in resp.get_data(as_text=True), (
        "l'archivage n'a pas ete confirme : le semis ne part pas de l'etat "
        "qu'il croit"
    )

def _forcer(db_test, **champs):
    sets = ', '.join(f"{k} = ?" for k in champs)
    conn = sqlite3.connect(db_test)
    cur = conn.execute(
        f"UPDATE regularisations_charges SET {sets} WHERE id_reg = ?",
        (*champs.values(), ID_REG))
    assert cur.rowcount == 1, "le semis n'a pas mute ce qu'il croyait"
    conn.commit()
    conn.close()

def _dans_la_liste(app_test):
    """Documentation retirée de la version publique."""
    resp = app_test.get(f'/regularisation?annee={ANNEE}')
    assert resp.status_code == 200
    return f'action="/regularisation/{ID_REG}/supprimer"' in resp.get_data(as_text=True)

def _bloc_archive(html):
    """Documentation retirée de la version publique."""
    i = html.index(TESTID_BANDEAU)
    return html[html.rfind('<div', 0, i):html.index('</div>', i)]

def _flash_categorie(html, categorie):
    """Documentation retirée de la version publique."""
    import re
    blocs = re.findall(
        r'<div class="alert alert-%s[^"]*"[^>]*>(.*?)<button' % categorie,
        html, re.S)
    return ' '.join(' '.join(re.sub(r'<[^>]+>', ' ', b).split()) for b in blocs)

def _ecran_form(app_test):
    resp = app_test.get(f'{URL_FORM}?locataire={ID_LOCATAIRE}&annee={ANNEE}')
    assert resp.status_code == 200
    return resp.get_data(as_text=True)

def _donnees_post(confirmer=True, **surcharges):
    """Documentation retirée de la version publique."""
    data = {
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'charges_appelees': f'{CHARGES_APPELEES_CENTS / 100:.2f}',
        'charges_reelles': f'{CHARGES_REELLES_CENTS / 100:.2f}',
        'statut': STATUT,
        'date_reg': DATE_REG,
        'notes': NOTES,
        'date_envoi_decompte': DATE_ENVOI,
        'total_decompte_syndic': f'{TOTAL_DECOMPTE_CENTS / 100:.2f}',
        'id_syndic': ID_SYNDIC,
    }
    if confirmer:
        data['confirmer_ecrasement'] = '1'
    data.update(surcharges)
    return data

def _poster(app_test, confirmer=True, **surcharges):
    resp = app_test.post(URL_FORM, data=_donnees_post(confirmer, **surcharges),
                         follow_redirects=True)
    assert resp.status_code == 200
    return ' '.join(resp.get_data(as_text=True).split())

def test_arc01_une_regularisation_archivee_reecrite_REPARAIT_dans_la_liste(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    assert _dans_la_liste(app_test), "le semis n'est pas visible au depart"

    _archiver_par_l_ecran(app_test)
    assert _lire_regularisation(db_test)['archive'] == 1
    assert not _dans_la_liste(app_test), "l'archivage n'a pas cache la ligne"

    _ecran_form(app_test)
    html = _poster(app_test)

    reg = _lire_regularisation(db_test)
    assert reg['archive'] in (0, None), (
        f"la regularisation est restee ARCHIVEE apres un enregistrement "
        f"annonce comme reussi : archive={reg['archive']!r}. C'est le defaut "
        f"que ce lot ferme."
    )
    assert _dans_la_liste(app_test), (
        "la regularisation reecrite avec succes reste INVISIBLE dans la liste"
    )
    assert 'RÉACTIVÉE' in html, (
        "le succes ne dit pas que la regularisation a ete reactivee"
    )

def test_arc02_aucune_voie_de_restauration_n_existe_pour_cette_table(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _archiver_par_l_ecran(app_test)

    resp = app_test.post(
        f'/archives/regularisations_charges/{ID_REG}/restaurer',
        follow_redirects=False)
    assert resp.status_code == 404, (
        f"la route de restauration accepte desormais `regularisations_charges` "
        f"(status {resp.status_code}) : l'arbitrage « reactiver plutot que "
        f"refuser » reposait sur son ABSENCE. Le REEXAMINER, ne pas garder ce "
        f"verrou par inertie."
    )
    assert _lire_regularisation(db_test)['archive'] == 1

    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, "
        "montant, id_societe, archive) VALUES "
        "('DEP-ARC02', '2028-06-01', 'Travaux', 'Test archive', 10000, "
        "'SOC-ROUVRIR', 1)")
    conn.commit()
    conn.close()

    resp = app_test.post('/archives/depenses/DEP-ARC02/restaurer',
                         follow_redirects=False)
    assert resp.status_code == 302, (
        f"la route de restauration ne fonctionne plus DU TOUT (status "
        f"{resp.status_code} sur une table autorisee) : le refus mesure "
        f"ci-dessus ne prouve alors rien sur `regularisations_charges`"
    )
    conn = sqlite3.connect(db_test)
    restauree = conn.execute(
        "SELECT archive FROM depenses WHERE id_depense = 'DEP-ARC02'"
    ).fetchone()[0]
    conn.close()
    assert restauree in (0, None), (
        "la route repond 302 mais ne restaure rien : le temoin positif est "
        "satisfait par une route qui ne fait plus son travail"
    )

def test_arc03_le_formulaire_SIGNALE_que_le_dossier_ouvert_est_archive(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)

    html_actif = _ecran_form(app_test)
    assert TESTID_BANDEAU not in html_actif, (
        "le bandeau d'archivage s'affiche sur un dossier ACTIF"
    )

    _archiver_par_l_ecran(app_test)
    html_archive = _ecran_form(app_test)
    assert TESTID_BANDEAU in html_archive, (
        "le formulaire se pre-remplit depuis un dossier ARCHIVE sans le dire"
    )

    bloc = ' '.join(_bloc_archive(html_archive).split())
    assert 'archivée' in bloc and 'réactivée' in bloc, (
        f"le bandeau ne dit pas CE QUI ARRIVERA a l'enregistrement : {bloc!r}"
    )

    date_base = _lire_regularisation(db_test)['date_archive']
    assert date_base, "le semis n'a pose aucune date d'archivage"
    assert date_base[:10] in bloc, (
        f"le bandeau ne porte pas la date d'archivage ({date_base!r}) : {bloc!r}"
    )
    assert date_base[:10] + 'T' not in bloc, (
        f"la date est affichee avec son heure, non tronquee a [:10] : {bloc!r}"
    )

    assert NOTES in html_archive, (
        "le semis ne separe rien : le formulaire ne recharge pas la saisie "
        "archivee, il n'y avait donc rien a signaler"
    )

def test_arc04_la_confirmation_d_ecrasement_ANNONCE_la_reactivation(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)

    html_actif = _poster(app_test, confirmer=False)
    assert 'REMPLACERA' in html_actif, "le semis n'atteint pas l'ecran de doublon"
    assert 'réactivera' not in html_actif, (
        "la confirmation annonce une reactivation sur un dossier ACTIF"
    )
    assert TESTID_BANDEAU not in html_actif

    _archiver_par_l_ecran(app_test)
    html_archive = _poster(app_test, confirmer=False)

    avert = _flash_categorie(html_archive, 'warning')
    assert 'réactivera' in avert, (
        f"la confirmation d'ecrasement ne dit pas que le dossier ARCHIVE sera "
        f"reactive : le bailleur coche sans savoir. {avert!r}"
    )
    assert 'archivée' in avert, f"la confirmation ne dit pas l'etat : {avert!r}"
    assert 'REMPLACERA' in avert, "le semis n'atteint pas l'ecran de doublon"

    assert TESTID_BANDEAU in html_archive, (
        "le formulaire perd son bandeau d'archivage sur l'ecran meme de la "
        "confirmation d'ecrasement"
    )

    assert _lire_regularisation(db_test)['archive'] == 1

def test_arc05_le_drapeau_couvre_TOUTE_valeur_d_archive_pas_seulement_1(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _forcer(db_test, archive=2, date_archive='2026-07-01T10:00:00')

    html = _ecran_form(app_test)
    assert TESTID_BANDEAU in html, (
        "une ligne a `archive = 2` n'est pas reconnue comme archivee par le "
        "formulaire : le test est `== 1` et non `not in (0, None)`"
    )
    html = _poster(app_test, confirmer=False)
    assert 'réactivera' in html, (
        "la confirmation ne signale pas l'archivage d'une ligne a `archive = 2`"
    )
    html = _poster(app_test)
    assert 'RÉACTIVÉE' in html, (
        "le succes ne signale pas la reactivation d'une ligne a `archive = 2`"
    )
    assert _lire_regularisation(db_test)['archive'] in (0, None)

def test_arc06_un_dossier_ACTIF_ne_declenche_aucun_de_ces_trois_messages(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)

    assert TESTID_BANDEAU not in _ecran_form(app_test)
    assert 'réactivera' not in _poster(app_test, confirmer=False)
    html = _poster(app_test)
    assert 'RÉACTIVÉE' not in html, (
        "un enregistrement ORDINAIRE annonce une reactivation"
    )
    assert 'mise à jour' in html, "le succes ordinaire a disparu"
    reg = _lire_regularisation(db_test)
    assert reg['archive'] in (0, None)

def test_arc07_la_reactivation_vide_aussi_la_DATE_d_archive(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _archiver_par_l_ecran(app_test)
    assert _lire_regularisation(db_test)['date_archive'], (
        "le semis ne separe rien : l'archivage n'a pose aucune date"
    )

    _poster(app_test)
    reg = _lire_regularisation(db_test)
    assert reg['archive'] in (0, None)
    assert not reg['date_archive'], (
        f"la date d'archivage survit a la reactivation : "
        f"{reg['date_archive']!r}"
    )

def test_arc08_la_ventilation_survit_a_la_reactivation(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)

    def _nb_lignes():
        conn = sqlite3.connect(db_test)
        n = conn.execute(
            "SELECT COUNT(*) FROM regularisation_lignes WHERE id_reg = ?",
            (ID_REG,)).fetchone()[0]
        conn.close()
        return n

    assert _nb_lignes() == 1, "le semis n'a pas de ventilation"
    _archiver_par_l_ecran(app_test)
    assert _nb_lignes() == 1, "l'archivage a detruit la ventilation"

    _poster(app_test)
    assert _nb_lignes() >= 1, (
        "la reactivation a perdu la ventilation de la regularisation"
    )
    assert _lire_regularisation(db_test)['archive'] in (0, None)

def test_arc09_aller_RETOUR_complet_archiver_reactiver_re_archiver(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _archiver_par_l_ecran(app_test)
    assert _lire_regularisation(db_test)['archive'] == 1

    _poster(app_test)
    assert _lire_regularisation(db_test)['archive'] in (0, None)
    assert _dans_la_liste(app_test)

    _archiver_par_l_ecran(app_test)
    assert _lire_regularisation(db_test)['archive'] == 1, (
        "la regularisation reactivee ne peut plus etre archivee"
    )
    assert not _dans_la_liste(app_test)

    _poster(app_test)
    assert _lire_regularisation(db_test)['archive'] in (0, None), (
        "la seconde reactivation echoue"
    )

def test_arc10_la_liste_FILTREE_par_syndic_cache_aussi_les_archivees(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.rapprochement_regularisation import get_regularisations as _etendue
    _semis(db_test)

    def _ids(**filtres):
        return {r['id_reg'] for r in _etendue(**filtres)}

    assert ID_REG in _ids(), "le semis n'est pas rendu sans filtre"
    assert ID_REG in _ids(id_syndic=ID_SYNDIC), (
        "le semis ne separe rien : le filtre syndic ne rend deja rien"
    )
    assert ID_REG in _ids(annee=ANNEE)
    assert ID_REG in _ids(statut_rapprochement='non_rapproche')

    _archiver_par_l_ecran(app_test)

    for description, filtres in [
        ('sans filtre', {}),
        ('par syndic', {'id_syndic': ID_SYNDIC}),
        ('par annee', {'annee': ANNEE}),
        ('par statut de rapprochement', {'statut_rapprochement': 'non_rapproche'}),
    ]:
        assert ID_REG not in _ids(**filtres), (
            f"la liste etendue ({description}) reaffiche une regularisation "
            f"ARCHIVEE, avec ses montants"
        )

    _poster(app_test)
    assert ID_REG in _ids(id_syndic=ID_SYNDIC), (
        "la regularisation reactivee ne revient pas dans la liste filtree"
    )

def test_arc11_le_filtre_archive_de_la_liste_etendue_couvre_TOUTE_valeur(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.rapprochement_regularisation import get_regularisations as _etendue
    _semis(db_test)
    _forcer(db_test, archive=2)

    assert ID_REG not in {r['id_reg'] for r in _etendue(id_syndic=ID_SYNDIC)}, (
        "une ligne a `archive = 2` est rendue par la liste filtree : le "
        "filtre est `!= 1` et non `= 0 OR IS NULL`"
    )

    _forcer(db_test, archive=None)
    assert ID_REG in {r['id_reg'] for r in _etendue(id_syndic=ID_SYNDIC)}, (
        "une ligne a `archive IS NULL` est traitee comme archivee : le filtre "
        "a perdu son `OR r.archive IS NULL`"
    )

def test_arc12_CARACTERISATION_get_regularisation_n_a_PAS_de_filtre_archive(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import get_regularisation
    _semis(db_test)
    _archiver_par_l_ecran(app_test)

    reg = get_regularisation(ID_REG)
    assert reg is not None, (
        "COMPORTEMENT CHANGE : `get_regularisation` masque desormais les "
        "archivees. Si c'est voulu, CE VERROU DOIT TOMBER — mais il faut "
        "d'abord avoir ouvert une voie de restauration, sinon le dossier "
        "devient inatteignable et le lot cree un refus non levable."
    )
    assert reg['archive'] == 1, (
        "`get_regularisation` ne rend plus la colonne `archive` : l'ecran ne "
        "peut plus signaler l'etat du dossier qu'il affiche"
    )
    assert reg['notes'] == NOTES, "les valeurs de l'archivee ne sont plus lues"

def test_arc13_reactiver_sous_une_AUTRE_active_est_refuse_ET_le_refus_est_LEVABLE(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _archiver_par_l_ecran(app_test)

    autre = f'REG-HERITEE-{ANNEE}'
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, "
        "charges_appelees, charges_reelles, ecart, statut, archive) "
        "VALUES (?, ?, ?, 0, 0, 0, 'Régularisé', 0)",
        (autre, ANNEE, ID_LOCATAIRE))
    conn.commit()
    conn.close()

    html = _poster(app_test)
    assert _lire_regularisation(db_test)['archive'] == 1, (
        "la reactivation a eu lieu malgre une autre ligne active du meme "
        "couple : l'index unique partiel a ete viole ou contourne"
    )
    assert 'Archivez-la' in html, (
        "le refus ne nomme pas le geste de sortie — le message par defaut "
        "conseille de « choisir un autre identifiant », ce que ce formulaire "
        "ne permet pas"
    )
    assert autre in html, (
        "le refus ne nomme pas la regularisation qui bloque : le bailleur ne "
        "sait pas laquelle archiver"
    )
    assert 'identifiant du locataire est déjà utilisé' not in html, (
        "le message brut d'integrite remonte encore jusqu'au bailleur"
    )

    resp = app_test.post(f'/regularisation/{autre}/supprimer')
    assert resp.status_code == 302

    html = _poster(app_test)
    assert _lire_regularisation(db_test)['archive'] in (0, None), (
        "APRES avoir archive la regularisation bloquante — le geste que le "
        "message nomme — la reactivation echoue encore : le refus n'est pas "
        "levable, et le lot serait a refuser"
    )
    assert 'RÉACTIVÉE' in html
    assert _dans_la_liste(app_test)

def test_arc14_la_garde_de_collision_ne_gene_PAS_le_cas_nominal(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _archiver_par_l_ecran(app_test)

    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, "
        "charges_appelees, charges_reelles, ecart, statut, archive) "
        "VALUES (?, ?, ?, 0, 0, 0, 'Régularisé', 0)",
        (f'REG-{ANNEE + 1}-{ID_LOCATAIRE}', ANNEE + 1, ID_LOCATAIRE))
    conn.commit()
    conn.close()

    html = _poster(app_test)
    assert _lire_regularisation(db_test)['archive'] in (0, None), (
        "une regularisation active d'une AUTRE annee bloque la reactivation : "
        "la garde de collision est trop large et recree le cul-de-sac"
    )
    assert 'Archivez-la' not in html
    assert 'RÉACTIVÉE' in html

def test_arc15_le_bandeau_SURVIT_a_un_refus_de_saisie(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _archiver_par_l_ecran(app_test)

    html = _poster(app_test, charges_reelles='pas un montant')

    assert TESTID_BANDEAU in html, (
        "apres un refus de saisie, le formulaire ne dit plus que le dossier "
        "est archive : le bailleur corrige son erreur puis enregistre sans "
        "savoir qu'il va reactiver"
    )
    bloc = ' '.join(_bloc_archive(html).split())
    assert 'archivée' in bloc and 'réactivée' in bloc

    assert _lire_regularisation(db_test)['archive'] == 1

    _poster(app_test)
    assert _lire_regularisation(db_test)['archive'] in (0, None)
    html = _poster(app_test, charges_reelles='pas un montant')
    assert TESTID_BANDEAU not in html, (
        "le bandeau s'affiche apres un refus sur un dossier ACTIF"
    )

def test_arc16_l_ECRAN_filtre_par_syndic_cache_les_archivees(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)

    def _liste(**args):
        qs = '&'.join(f'{k}={v}' for k, v in args.items())
        resp = app_test.get(f'/regularisation?{qs}')
        assert resp.status_code == 200
        return ID_REG in resp.get_data(as_text=True)

    assert _liste(annee=ANNEE), "le semis n'est pas visible sans filtre"
    assert _liste(annee=ANNEE, id_syndic=ID_SYNDIC), (
        "le semis ne separe rien : l'ecran filtre par syndic ne rend deja "
        "rien, l'absence apres archivage ne prouverait pas le filtre archive"
    )

    _archiver_par_l_ecran(app_test)

    assert not _liste(annee=ANNEE), "la liste sans filtre montre l'archivee"
    assert not _liste(annee=ANNEE, id_syndic=ID_SYNDIC), (
        "l'ecran FILTRE PAR SYNDIC reaffiche une regularisation ARCHIVEE, "
        "avec ses montants — c'est le second trou du lot, par son chemin reel"
    )

    _poster(app_test)
    assert _liste(annee=ANNEE) and _liste(annee=ANNEE, id_syndic=ID_SYNDIC)

def test_arc17_la_garde_de_collision_protege_MEME_SANS_l_index_unique(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _archiver_par_l_ecran(app_test)

    conn = sqlite3.connect(db_test)
    conn.execute("DROP INDEX IF EXISTS idx_unique_reg_loc_annee")
    conn.execute(
        "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, "
        "charges_appelees, charges_reelles, ecart, statut, archive) "
        "VALUES (?, ?, ?, 0, 0, 0, 'Régularisé', 0)",
        (f'REG-SANS-INDEX-{ANNEE}', ANNEE, ID_LOCATAIRE))
    conn.commit()
    reste = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='index' "
        "AND name='idx_unique_reg_loc_annee'").fetchone()[0]
    conn.close()
    assert reste == 0, "le semis ne separe rien : l'index est toujours la"

    html = _poster(app_test)
    assert _lire_regularisation(db_test)['archive'] == 1, (
        "SANS l'index unique, la reactivation a eu lieu sous une autre ligne "
        "active : l'invariant n'est plus tenu ni par la base ni par le code"
    )
    assert 'Archivez-la' in html, "le refus ne nomme pas son geste de sortie"

    conn = sqlite3.connect(db_test)
    n_actives = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire = ? "
        "AND annee = ? AND COALESCE(archive, 0) = 0",
        (ID_LOCATAIRE, ANNEE)).fetchone()[0]
    conn.close()
    assert n_actives == 1, (
        f"{n_actives} lignes ACTIVES pour le meme couple : la garde "
        f"applicative n'a pas tenu ce que l'index ne tenait plus"
    )

def test_arc18_reactiver_DEUX_FOIS_de_suite_ne_casse_rien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _archiver_par_l_ecran(app_test)

    html1 = _poster(app_test)
    assert 'RÉACTIVÉE' in html1
    assert _lire_regularisation(db_test)['archive'] in (0, None)

    html2 = _poster(app_test)
    assert _lire_regularisation(db_test)['archive'] in (0, None), (
        "le rejeu a re-archive ou casse la ligne"
    )
    assert 'RÉACTIVÉE' not in html2, (
        "le rejeu annonce une REACTIVATION alors que le dossier etait deja "
        "actif : le message ne suit plus l'etat reel"
    )
    assert 'mise à jour' in html2
    assert _dans_la_liste(app_test)

def test_arc19_un_formulaire_VIERGE_ne_declenche_aucun_bandeau(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)

    resp = app_test.get(f'{URL_FORM}?locataire={ID_LOCATAIRE}&annee={ANNEE}')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert TESTID_BANDEAU not in html, (
        "le bandeau d'archivage s'affiche sur un formulaire VIERGE"
    )

    resp = app_test.get(URL_FORM)
    assert resp.status_code == 200
    assert TESTID_BANDEAU not in resp.get_data(as_text=True)

def test_arc20_une_date_d_archive_NULLE_ne_casse_rien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _archiver_par_l_ecran(app_test)

    for description, valeur in (('une vraie date', '2028-03-15T10:00:00'),
                                ('la chaine vide', ''),
                                ('NULL', None)):
        _forcer(db_test, archive=1, date_archive=valeur)

        html = _ecran_form(app_test)
        assert TESTID_BANDEAU in html, (
            f"{description} : le bandeau a disparu (ou la page a plante)"
        )
        bloc = ' '.join(_bloc_archive(html).split())
        assert 'archivée' in bloc and 'réactivée' in bloc
        if valeur:
            assert valeur[:10] in bloc, f"{description} : date absente du bandeau"
        else:
            assert 'depuis le' not in bloc, (
                f"{description} : le bandeau annonce « depuis le » sans date"
            )

        avert = _flash_categorie(_poster(app_test, confirmer=False), 'warning')
        assert 'réactivera' in avert, f"{description} : confirmation muette"
        if valeur:
            assert valeur[:10] in avert
        else:
            assert 'archivée le' not in avert, (
                f"{description} : la confirmation annonce « le » sans date"
            )
        assert _lire_regularisation(db_test)['archive'] == 1

def test_arc21_le_bandeau_nomme_la_consequence_FISCALE_pas_seulement_la_liste(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _archiver_par_l_ecran(app_test)

    bloc = ' '.join(_bloc_archive(_ecran_form(app_test)).split())
    assert 'liste' in bloc, "le bandeau ne nomme meme plus la liste"
    assert 'export' in bloc.lower(), (
        f"le bandeau ne nomme pas les exports : {bloc!r}"
    )
    assert '2072' in bloc and 'copropriété' in bloc, (
        f"le bandeau ne nomme pas la consequence FISCALE — celle qui coute, "
        f"et la seule que le bailleur ne peut pas deviner : {bloc!r}"
    )

def test_arc22_la_reactivation_est_JOURNALISEE(app_test, db_test):
    """Documentation retirée de la version publique."""
    def _journal():
        conn = sqlite3.connect(db_test)
        lignes = [(r[0], r[1]) for r in conn.execute(
            "SELECT type_action, entite_id FROM journal_audit "
            "WHERE entite_type = 'regularisation' ORDER BY rowid")]
        conn.close()
        return lignes

    _semis(db_test)
    assert not _journal(), "le semis n'a pas un journal vierge"

    _archiver_par_l_ecran(app_test)
    apres_archivage = _journal()
    assert ('ARCHIVER', ID_REG) in apres_archivage, (
        f"le semis ne separe rien : l'archivage lui-meme n'est pas journalise, "
        f"donc l'absence de trace de reactivation ne prouverait rien. "
        f"{apres_archivage}"
    )

    _poster(app_test)
    assert _lire_regularisation(db_test)['archive'] in (0, None)
    apres_reactivation = _journal()
    assert apres_reactivation != apres_archivage, (
        "la REACTIVATION n'a laisse aucune trace au journal : celui-ci affirme "
        "toujours que la regularisation est archivee, alors qu'elle est vivante"
    )
    assert any(t == 'REACTIVER' and e == ID_REG for t, e in apres_reactivation), (
        f"aucune action 'REACTIVER' au journal : {apres_reactivation}"
    )

    avant = _journal()
    _poster(app_test)
    assert _journal() == avant, (
        "un enregistrement ordinaire journalise une REACTIVATION qui n'a pas "
        "eu lieu"
    )

def test_arc23_CARACTERISATION_le_chemin_GUIDE_reactive_lui_aussi(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import sauvegarder_regularisations_groupees
    _semis(db_test)
    _archiver_par_l_ecran(app_test)
    assert _lire_regularisation(db_test)['archive'] == 1

    crees, maj, traitees = sauvegarder_regularisations_groupees(ANNEE, [{
        'id_locataire': ID_LOCATAIRE,
        'charges_appelees': CHARGES_APPELEES_CENTS,
        'charges_reelles': CHARGES_REELLES_CENTS,
        'statut': STATUT,
        'notes': '',
    }])

    reg = _lire_regularisation(db_test)
    assert reg['archive'] in (0, None), (
        "COMPORTEMENT CHANGE : le chemin GUIDE ne reactive plus. "
        "L'arbitrage du formulaire unitaire (« reactiver, parce que le geste "
        "est deja tranche ailleurs ») perd sa raison principale — CE VERROU "
        "DOIT TOMBER et l'arbitrage doit etre REEXAMINE."
    )
    assert (crees, maj) == (0, 1), (
        f"le guide a CREE une ligne au lieu de reactiver l'existante : "
        f"crees={crees} maj={maj}"
    )
    assert any(t.get('reactivation') for t in traitees), (
        f"le guide reactive sans l'annoncer dans son resultat : {traitees}"
    )
    assert _dans_la_liste(app_test)
