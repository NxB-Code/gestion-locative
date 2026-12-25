# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import sqlite3

ANNEE = 2031
ID_SOCIETE = "SOC-RT"

ID_BIEN_A = "BIEN-RT-A"
ID_LOCATAIRE_A = "LOC-RT-A"
ID_SYNDIC_A = "SYN-RT-A"
ID_REG_A = f"REG-{ANNEE}-{ID_LOCATAIRE_A}"

ID_BIEN_B = "BIEN-RT-B"
ID_LOCATAIRE_B = "LOC-RT-B"
ID_SYNDIC_B = "SYN-RT-B"

ID_BIEN_G = "BIEN-RT-G"
ID_LOCATAIRE_G = "LOC-RT-G"
ID_GESTIONNAIRE_G = "GES-RT-G"
ID_REG_G = f"REG-{ANNEE}-{ID_LOCATAIRE_G}"

FRAG_CAUSE_MANDAT = "aucun mandat en cours ne le rattache au bien"

FRAG_CAUSE_INACTIF = "ne porte plus le statut Actif"
FRAG_CAUSE_SANS_BIEN = "affecté à aucun bien"
FRAG_GESTE_INACTIF = "Remettez-le en statut Actif depuis sa propre fiche"

FRAG_GESTE_MANDAT = "vraie nouvelle date de début"
FRAG_GESTE_SANS_BIEN = "sur la fiche du locataire"

FRAG_GESTE_IMPOSSIBLE = "depuis la fiche du bien"
FRAG_GARDE_AVAL = "pas rattaché au bien"
FRAG_FICHE_VIDE = "entièrement vide"

FRAG_ISSUE_1 = "correspondaient encore au dossier précédemment chargé"
FRAG_ISSUE_2 = "par ailleurs a été conservé"
FRAG_ISSUE_3 = "rien ne correspondait plus au dossier"
FRAG_VENTILATION = "jamais reportée d"

FRAG_DEUX_GESTES = "DEUX choses le bloquent"
FRAG_ORDRE_GESTES = "PUIS créez un nouveau mandat"
FRAG_RESTE_PROPOSE = "reste pourtant proposé"
FRAG_INTROUVABLE = "Recréez-le depuis le référentiel"

TESTID_HORS_LISTE = 'data-testid="regularisation-form-tiers-hors-liste"'

FRAG_HORS_LISTE = "ne figure plus dans la"

FRAG_CONSEQUENCE_COUTE = "filtrée par ce"
FRAG_DEJA_RETIRE = "déjà été retiré de votre saisie"

FRAG_MARQUEUR_OPTION = "hors liste"
FRAG_PROMESSE_CONSERVE = "sera <strong>conservé</strong>"

FRAG_MENACE_DETACHE = "détaché définitivement"
FRAG_INDETERMINE_TXT = "cause exacte n"
FRAG_NON_RECUPERABLE = "supprimé du référentiel"

def _seed_societe_et_bien(conn, id_bien, id_locataire, identite, adresse):
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, ?, 0)", (ID_SOCIETE, "SCI Rouvrir Tiers"))
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, ?, 70000, 6000, 45.0, 'Loué', 0)""",
        (id_bien, ID_SOCIETE, adresse))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, ?, ?, ?, '', 'Actif', 70000, 6000, 70000,
                   70000, 0, 6000)""",
        (id_locataire, identite, id_bien, f"{ANNEE}-01-01"))

def _seed(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    _seed_societe_et_bien(conn, ID_BIEN_A, ID_LOCATAIRE_A, "Alpha RT", "1 rue A")
    _seed_societe_et_bien(conn, ID_BIEN_B, ID_LOCATAIRE_B, "Beta RT", "2 rue B")
    _seed_societe_et_bien(conn, ID_BIEN_G, ID_LOCATAIRE_G, "Gamma RT", "3 rue G")

    for id_syn, nom, id_bien in ((ID_SYNDIC_A, "Syndic A", ID_BIEN_A),
                                 (ID_SYNDIC_B, "Syndic B", ID_BIEN_B)):
        conn.execute(
            """INSERT OR IGNORE INTO syndics (id_syndic, nom, statut, date_creation)
               VALUES (?, ?, 'Actif', ?)""",
            (id_syn, nom, f"{ANNEE}-01-01T00:00:00"))
        conn.execute(
            """INSERT OR IGNORE INTO bien_syndics
                   (id_bien, id_syndic, date_debut, date_fin)
               VALUES (?, ?, ?, '')""",
            (id_bien, id_syn, f"{ANNEE}-01-01"))

    conn.execute(
        """INSERT OR IGNORE INTO gestionnaires
               (id_gestionnaire, nom, statut, date_creation)
           VALUES (?, 'Gestionnaire G', 'Actif', ?)""",
        (ID_GESTIONNAIRE_G, f"{ANNEE}-01-01T00:00:00"))
    conn.execute(
        """INSERT OR IGNORE INTO bien_gestionnaires
               (id_bien, id_gestionnaire, date_debut_mandat, date_fin_mandat)
           VALUES (?, ?, ?, '')""",
        (ID_BIEN_G, ID_GESTIONNAIRE_G, f"{ANNEE}-01-01"))

    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, id_syndic, id_gestionnaire)
           VALUES (?, ?, ?, 0, 0, 0, 'A régulariser', ?, NULL)""",
        (ID_REG_A, ANNEE, ID_LOCATAIRE_A, ID_SYNDIC_A))
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, id_syndic, id_gestionnaire)
           VALUES (?, ?, ?, 0, 0, 0, 'A régulariser', NULL, ?)""",
        (ID_REG_G, ANNEE, ID_LOCATAIRE_G, ID_GESTIONNAIRE_G))
    conn.commit()
    conn.close()

def _temoins(html):
    """Documentation retirée de la version publique."""
    import re
    out = {}
    for nom in ('saisie_source_loc', 'saisie_source_annee'):
        m = re.search(
            r'<input[^>]*name="%s"[^>]*value="([^"]*)"' % nom, html)

        assert m is not None, (
            f"champ caché « {nom} » introuvable dans le HTML rendu : le témoin "
            "de couple n'est pas posté, donc la neutralisation T1 ne "
            "s'exécutera PAS et ce test verdirait à vide.")
        out[nom] = m.group(1)
    return out

def _post_bascule(app_test, html, id_locataire, annee, id_syndic='',
                  id_gestionnaire='', url="/regularisation/ajouter", **extra):
    """Documentation retirée de la version publique."""
    data = dict(_temoins(html))
    data.update({
        'id_locataire': id_locataire,
        'annee': str(annee),
        'statut': 'A régulariser',
        'charges_appelees': '0',

        'charges_reelles': '123.00',
        'id_syndic': id_syndic,
        'id_gestionnaire': id_gestionnaire,
        'ventilation_geree': '1',
    })
    data.update(extra)
    return app_test.post(url, data=data, follow_redirects=True)

def _corps_select(html, name):
    """Documentation retirée de la version publique."""
    import re
    m = re.search(r'<select[^>]*name="%s"[^>]*>(.*?)</select>' % name, html, re.S)
    assert m is not None, f"select « {name} » introuvable dans le HTML rendu."
    return m.group(1)

def _option_selectionnee(html, name):
    """Documentation retirée de la version publique."""
    import re
    o = re.search(r'<option value="([^"]*)"[^>]*\bselected\b',
                  _corps_select(html, name))
    return o.group(1) if o else ''

def _lire(db_path, id_reg, colonne):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT * FROM regularisations_charges WHERE id_reg=?", (id_reg,)
    ).fetchone()
    conn.close()
    assert row is not None, f"{id_reg} n'a pas été écrite."
    return row[colonne]

def test_rt01_bascule_annee_le_syndic_rechoisi_est_conserve(app_test, db_test):
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)
    resp = _post_bascule(app_test, html, ID_LOCATAIRE_A, ANNEE + 1,
                         id_syndic=ID_SYNDIC_A)
    assert resp.status_code == 200

    ecrit = _lire(db_test, f"REG-{ANNEE + 1}-{ID_LOCATAIRE_A}", 'id_syndic')
    assert ecrit == ID_SYNDIC_A, (
        f"id_syndic={ecrit!r} : le syndic re-choisi par le bailleur, sur un "
        "bien inchangé et un mandat en cours, doit être CONSERVÉ.")

def test_rt02_semis_qui_separe_bascule_locataire_vers_un_AUTRE_syndic(
        app_test, db_test):
    _seed(db_test)

    conn = sqlite3.connect(db_test)
    ce_que_c2_aurait_ecrit = conn.execute(
        "SELECT id_syndic FROM bien_syndics WHERE id_bien=? AND date_fin=''",
        (ID_BIEN_B,)).fetchone()[0]
    conn.close()
    assert ce_que_c2_aurait_ecrit == ID_SYNDIC_B, (
        "semis invalide : le bien B doit porter un syndic actif DIFFÉRENT de "
        "celui du bien A, sinon ce test ne sépare RIEN.")
    assert ce_que_c2_aurait_ecrit != ID_SYNDIC_A

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)

    resp = _post_bascule(app_test, html, ID_LOCATAIRE_B, ANNEE,
                         id_syndic=ID_SYNDIC_A)
    assert resp.status_code == 200

    ecrit = _lire(db_test, f"REG-{ANNEE}-{ID_LOCATAIRE_B}", 'id_syndic')
    assert ecrit is None, (
        f"id_syndic={ecrit!r} : le syndic de l'ANCIEN bien n'est pas rattaché "
        "au bien du nouveau locataire -- il doit être détaché.")

    assert ecrit != ce_que_c2_aurait_ecrit, (
        "le serveur a écrit le syndic RE-DÉRIVÉ du nouveau bien "
        f"({ce_que_c2_aurait_ecrit!r}) : c'est la doctrine C2, rejetée -- elle "
        "écrit un tiers que le bailleur n'a jamais vu à l'écran.")

def test_rt03_un_syndic_devenu_INACTIF_est_detache_et_la_cause_est_nommee(
        app_test, db_test):
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)

    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE syndics SET statut='Inactif' WHERE id_syndic=?",
                 (ID_SYNDIC_A,))
    conn.commit()
    conn.close()

    resp = _post_bascule(app_test, html, ID_LOCATAIRE_A, ANNEE + 1,
                         id_syndic=ID_SYNDIC_A)
    corps = resp.get_data(as_text=True)

    ecrit = _lire(db_test, f"REG-{ANNEE + 1}-{ID_LOCATAIRE_A}", 'id_syndic')
    assert ecrit is None, (
        f"id_syndic={ecrit!r} : un syndic Inactif ne doit pas être conservé -- "
        "la garde AVAL le refuserait, et le refus serait INLEVABLE.")
    assert FRAG_CAUSE_INACTIF in corps, (
        "le bailleur n'est pas informé que le syndic est passé Inactif : le "
        "détachement est silencieux, exactement le défaut (c).")
    assert FRAG_GESTE_INACTIF in corps, (
        "le message ne dit pas OÙ se fait la réactivation -- un détachement "
        "annoncé sans son geste n'est pas levable.")

    assert FRAG_CAUSE_MANDAT not in corps, (
        "le message énonce AUSSI la cause « mandat clos », qui est fausse ici : "
        "le mandat est ouvert, seul le statut a changé.")

    assert "Le syndic" in corps, (
        "le message ne NOMME pas le tiers détaché.")

    assert FRAG_ISSUE_1 in corps, "ce semis doit emprunter la 1re issue."
    assert FRAG_VENTILATION in corps, (
        "1re issue : la promesse de conservation ne réserve pas la ventilation, "
        "qui n'est pourtant jamais reportée.")

def test_rt04_un_mandat_CLOS_detache_le_syndic_et_le_dit(app_test, db_test):
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)
    conn = sqlite3.connect(db_test)
    conn.execute(
        "UPDATE bien_syndics SET date_fin=? WHERE id_bien=? AND id_syndic=?",
        (f"{ANNEE}-06-30", ID_BIEN_A, ID_SYNDIC_A))
    conn.commit()
    conn.close()

    resp = _post_bascule(app_test, html, ID_LOCATAIRE_A, ANNEE + 1,
                         id_syndic=ID_SYNDIC_A)
    corps = resp.get_data(as_text=True)

    assert _lire(db_test, f"REG-{ANNEE + 1}-{ID_LOCATAIRE_A}",
                 'id_syndic') is None
    assert FRAG_CAUSE_MANDAT in corps, (
        "un mandat clos détache le syndic sans nommer la cause.")

    assert FRAG_CAUSE_INACTIF not in corps, (
        "le message énonce la cause « statut Inactif », fausse ici, et avec "
        "elle la conséquence « ne figure plus dans la liste » -- que l'écran "
        "contredit à l'instant même.")
    assert FRAG_GESTE_MANDAT in corps, (
        "le message ne prescrit pas le geste réel : créer un nouveau mandat "
        "avec sa vraie nouvelle date de début.")

    assert FRAG_GESTE_IMPOSSIBLE not in corps, (
        "le message envoie le bailleur sur la fiche du BIEN, où le formulaire "
        "de rattachement n'existe pas quand un autre tiers est déjà attaché.")

    html2 = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)

    assert f'value="{ID_SYNDIC_A}"' in _corps_select(html2, 'id_syndic'), (
        "semis invalide : le syndic au mandat clos devrait rester proposé "
        "(la liste ne filtre que le statut). Sans cela, l'assertion ci-dessus "
        "ne mesure pas ce qu'elle prétend.")

def test_rt05_symetrie_stricte_le_gestionnaire_est_conserve_lui_aussi(
        app_test, db_test):
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_G}&annee={ANNEE}"
    ).get_data(as_text=True)
    resp = _post_bascule(app_test, html, ID_LOCATAIRE_G, ANNEE + 1,
                         id_gestionnaire=ID_GESTIONNAIRE_G)
    assert resp.status_code == 200

    ecrit = _lire(db_test, f"REG-{ANNEE + 1}-{ID_LOCATAIRE_G}",
                  'id_gestionnaire')
    assert ecrit == ID_GESTIONNAIRE_G, (
        f"id_gestionnaire={ecrit!r} : traiter le syndic sans le gestionnaire "
        "rouvrirait la faute sur la branche voisine.")

def test_rt06_conserver_ne_declenche_jamais_la_garde_aval(app_test, db_test):
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)
    resp = _post_bascule(app_test, html, ID_LOCATAIRE_A, ANNEE + 1,
                         id_syndic=ID_SYNDIC_A)
    corps_conserve = resp.get_data(as_text=True)
    assert FRAG_GARDE_AVAL not in corps_conserve, (
        "la valeur CONSERVÉE déclenche la garde de rattachement : le lot "
        "fabrique un refus que le bailleur ne peut pas lever.")

    html2 = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_B}&annee={ANNEE}"
    ).get_data(as_text=True)
    resp2 = _post_bascule(app_test, html2, ID_LOCATAIRE_B, ANNEE,
                          id_syndic=ID_SYNDIC_A)
    assert FRAG_GARDE_AVAL in resp2.get_data(as_text=True), (
        "TÉMOIN POSITIF EN PANNE : la garde de rattachement ne mord plus du "
        "tout -- l'assertion négative ci-dessus ne prouve donc plus rien.")

def test_rt07_la_garde_fiche_vide_mord_encore_malgre_un_syndic_conserve(
        app_test, db_test):
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)

    resp = _post_bascule(app_test, html, ID_LOCATAIRE_A, ANNEE + 1,
                         id_syndic=ID_SYNDIC_A, charges_reelles='0')
    corps = resp.get_data(as_text=True)

    assert FRAG_FICHE_VIDE in corps, (
        "un syndic CONSERVÉ suffit à éteindre la garde « fiche entièrement "
        "vide » : une régularisation creuse s'écrit en silence et masque le "
        "locataire dans « Locataires sans régularisation ».")
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE + 1}-{ID_LOCATAIRE_A}",)).fetchone()[0]
    conn.close()
    assert n == 0, "la fiche vide a été écrite malgré le refus affiché."

def test_rt08_aucune_annonce_quand_rien_n_a_ete_efface(app_test, db_test):
    _seed(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE regularisations_charges SET id_syndic=NULL "
                 "WHERE id_reg=?", (ID_REG_A,))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)
    resp = _post_bascule(app_test, html, ID_LOCATAIRE_A, ANNEE + 1,
                         id_syndic='')
    corps = resp.get_data(as_text=True)

    assert "le syndic" not in corps.lower(), (
        "le message annonce « le syndic » alors qu'aucun syndic n'existait "
        "ni n'a été effacé.")
    assert FRAG_CAUSE_MANDAT not in corps, (
        "la phrase de détachement est émise alors qu'aucun tiers n'a été "
        "détaché.")

def test_rt09_locataire_sans_bien_nomme_SA_cause_et_pas_une_autre(
        app_test, db_test):
    _seed(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES ('LOC-RT-ORPH', 'Orphelin RT', NULL, ?, '', 'Actif',
                   70000, 6000, 70000, 70000, 0, 6000)""",
        (f"{ANNEE}-01-01",))

    conn.execute("UPDATE syndics SET statut='Inactif' WHERE id_syndic=?",
                 (ID_SYNDIC_A,))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)
    resp = _post_bascule(app_test, html, 'LOC-RT-ORPH', ANNEE,
                         id_syndic=ID_SYNDIC_A)
    corps = resp.get_data(as_text=True)

    assert FRAG_CAUSE_SANS_BIEN in corps, (
        "la cause réelle -- ce locataire n'est affecté à aucun bien -- n'est "
        "nommée nulle part.")
    assert FRAG_GESTE_SANS_BIEN in corps, (
        "le geste prescrit n'est pas sur la fiche du locataire.")

    assert FRAG_CAUSE_MANDAT not in corps, (
        "cause fausse énoncée : sans bien, la question du mandat n'a aucun sens.")

    assert FRAG_CAUSE_INACTIF not in corps, (
        "la priorité n'est pas respectée : le statut a été annoncé alors que "
        "l'absence de bien prime et commande un TOUT AUTRE geste.")

def test_rt10_la_deuxieme_issue_est_atteinte_et_ne_ment_pas(app_test, db_test):
    _seed(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE syndics SET statut='Inactif' WHERE id_syndic=?",
                 (ID_SYNDIC_A,))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)

    resp = _post_bascule(
        app_test, html, ID_LOCATAIRE_A, ANNEE + 1, id_syndic=ID_SYNDIC_A,
        statut='Régularisé', notes='Note neuve rt10',
        date_reg=f"{ANNEE + 1}-02-02",
        date_envoi_decompte=f"{ANNEE + 1}-01-01",
        total_decompte_syndic='50.00', charges_reelles='321.00',
        charges_appelees='7.00')
    corps = resp.get_data(as_text=True)

    assert FRAG_ISSUE_2 in corps, (
        "l'issue 2 du verdict n'est pas atteinte par ce semis -- le verrou ne "
        "prouve donc rien de cette branche.")
    assert FRAG_ISSUE_1 not in corps, (
        "les issues 1 et 2 sont émises ENSEMBLE : elles ne sont pas exclusives.")

    assert FRAG_CAUSE_INACTIF in corps, (
        "l'issue 2 annonce une conservation sans nommer le tiers détaché.")

    assert FRAG_VENTILATION in corps, (
        "« tout ce que vous aviez saisi par ailleurs a été conservé » est "
        "affirmé sans réserve, alors que la ventilation n'est jamais reportée.")

def test_rt11_le_tiers_deja_sur_la_cible_est_exempte_comme_en_direct(
        app_test, db_test):
    _seed(db_test)
    conn = sqlite3.connect(db_test)

    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, id_syndic, id_gestionnaire)
           VALUES (?, ?, ?, 0, 0, 0, 'A régulariser', ?, NULL)""",
        (f"REG-{ANNEE + 1}-{ID_LOCATAIRE_A}", ANNEE + 1, ID_LOCATAIRE_A,
         ID_SYNDIC_A))

    conn.execute(
        "UPDATE bien_syndics SET date_fin=? WHERE id_bien=? AND id_syndic=?",
        (f"{ANNEE}-06-30", ID_BIEN_A, ID_SYNDIC_A))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)
    resp = _post_bascule(app_test, html, ID_LOCATAIRE_A, ANNEE + 1,
                         id_syndic=ID_SYNDIC_A, confirmer_ecrasement='1')
    assert resp.status_code == 200

    ecrit = _lire(db_test, f"REG-{ANNEE + 1}-{ID_LOCATAIRE_A}", 'id_syndic')
    assert ecrit == ID_SYNDIC_A, (
        f"id_syndic={ecrit!r} : le syndic DÉJÀ porté par la régularisation "
        "cible doit être exempté, exactement comme le fait la garde aval sur "
        "le chemin direct. Sans quoi la bascule détruit ce que le "
        "ré-enregistrement direct conserve -- deux doctrines pour un geste.")

def test_rt12_le_gestionnaire_INACTIF_est_detache_sans_fabriquer_de_refus(
        app_test, db_test):
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_G}&annee={ANNEE}"
    ).get_data(as_text=True)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE gestionnaires SET statut='Inactif' "
                 "WHERE id_gestionnaire=?", (ID_GESTIONNAIRE_G,))
    conn.commit()
    conn.close()

    resp = _post_bascule(app_test, html, ID_LOCATAIRE_G, ANNEE + 1,
                         id_gestionnaire=ID_GESTIONNAIRE_G)
    corps = resp.get_data(as_text=True)

    ecrit = _lire(db_test, f"REG-{ANNEE + 1}-{ID_LOCATAIRE_G}",
                  'id_gestionnaire')
    assert ecrit is None, (
        f"id_gestionnaire={ecrit!r} : un gestionnaire Inactif ne doit pas être "
        "conservé -- la garde aval le refuserait, et le refus serait INLEVABLE.")
    assert FRAG_GARDE_AVAL not in corps, (
        "le détachement du gestionnaire fabrique le refus de rattachement : "
        "le bailleur n'a rien choisi, il ne peut donc pas le lever.")
    assert FRAG_CAUSE_INACTIF in corps, (
        "le gestionnaire est détaché sans que sa cause soit nommée.")
    assert FRAG_CAUSE_MANDAT not in corps, (
        "cause fausse énoncée pour le gestionnaire : son mandat est ouvert.")

    assert "Le gestionnaire" in corps, (
        "le tiers détaché est un GESTIONNAIRE, et le message ne le nomme pas "
        "comme tel.")
    assert "Le syndic" not in corps, (
        "un gestionnaire détaché est annoncé « Le syndic ».")

def test_rt13_le_gestionnaire_deja_sur_la_cible_est_exempte_lui_aussi(
        app_test, db_test):
    _seed(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, id_syndic, id_gestionnaire)
           VALUES (?, ?, ?, 0, 0, 0, 'A régulariser', NULL, ?)""",
        (f"REG-{ANNEE + 1}-{ID_LOCATAIRE_G}", ANNEE + 1, ID_LOCATAIRE_G,
         ID_GESTIONNAIRE_G))
    conn.execute(
        "UPDATE bien_gestionnaires SET date_fin_mandat=? "
        "WHERE id_bien=? AND id_gestionnaire=?",
        (f"{ANNEE}-06-30", ID_BIEN_G, ID_GESTIONNAIRE_G))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_G}&annee={ANNEE}"
    ).get_data(as_text=True)
    resp = _post_bascule(app_test, html, ID_LOCATAIRE_G, ANNEE + 1,
                         id_gestionnaire=ID_GESTIONNAIRE_G,
                         confirmer_ecrasement='1')
    assert resp.status_code == 200

    ecrit = _lire(db_test, f"REG-{ANNEE + 1}-{ID_LOCATAIRE_G}",
                  'id_gestionnaire')
    assert ecrit == ID_GESTIONNAIRE_G, (
        f"id_gestionnaire={ecrit!r} : le gestionnaire DÉJÀ porté par la "
        "régularisation cible doit être exempté au mandat clos, exactement "
        "comme le syndic (rt11) et comme la garde aval sur le chemin direct.")

def test_rt14_une_annee_illisible_ne_detruit_pas_le_syndic_existant(
        app_test, db_test):
    _seed(db_test)
    conn = sqlite3.connect(db_test)

    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, id_syndic, id_gestionnaire)
           VALUES (?, ?, ?, 0, 0, 0, 'A régulariser', ?, NULL)""",
        (f"REG-{ANNEE + 1}-{ID_LOCATAIRE_A}", ANNEE + 1, ID_LOCATAIRE_A,
         ID_SYNDIC_A))

    conn.execute(
        "UPDATE bien_syndics SET date_fin=? WHERE id_bien=? AND id_syndic=?",
        (f"{ANNEE}-06-30", ID_BIEN_A, ID_SYNDIC_A))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE + 1}"
    ).get_data(as_text=True)
    assert _option_selectionnee(html, 'id_syndic') == ID_SYNDIC_A, (
        "semis invalide : le GET ne pré-sélectionne pas le syndic, ce test ne "
        "mesurerait donc pas sa disparition.")

    ANNEE_ILLISIBLE = f"{ANNEE}".replace('0', 'O')
    assert not ANNEE_ILLISIBLE.isdigit(), "le semis doit être illisible."
    resp1 = _post_bascule(app_test, html, ID_LOCATAIRE_A, ANNEE_ILLISIBLE,
                          id_syndic=ID_SYNDIC_A)
    corps1 = resp1.get_data(as_text=True)
    assert "hors des limites acceptées" in corps1 or "inexploitable" in corps1 \
        or "illisible" in corps1.lower(), (
        "le semis n'a pas déclenché le refus d'année : il ne mesure pas N1.")
    assert _option_selectionnee(corps1, 'id_syndic') == ID_SYNDIC_A, (
        "LE SYNDIC A ÉTÉ VIDÉ DU FORMULAIRE RÉAFFICHÉ alors que rien n'a été "
        "enregistré : le bailleur corrigera son année et renverra un syndic "
        "vide sans s'en apercevoir.")

    resp2 = _post_bascule(app_test, html, ID_LOCATAIRE_A, ANNEE + 1,
                          id_syndic=_option_selectionnee(corps1, 'id_syndic'),
                          confirmer_ecrasement='1')
    assert resp2.status_code == 200

    ecrit = _lire(db_test, f"REG-{ANNEE + 1}-{ID_LOCATAIRE_A}", 'id_syndic')
    assert ecrit == ID_SYNDIC_A, (
        f"id_syndic={ecrit!r} : le syndic d'une régularisation EXISTANTE a été "
        "détruit à cause d'une simple faute de frappe sur l'année.")

def test_rt15_deux_blocages_nomment_LES_DEUX_gestes_et_leur_ordre(
        app_test, db_test):
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE syndics SET statut='Inactif' WHERE id_syndic=?",
                 (ID_SYNDIC_A,))
    conn.execute(
        "UPDATE bien_syndics SET date_fin=? WHERE id_bien=? AND id_syndic=?",
        (f"{ANNEE}-06-30", ID_BIEN_A, ID_SYNDIC_A))
    conn.commit()
    conn.close()

    resp = _post_bascule(app_test, html, ID_LOCATAIRE_A, ANNEE + 1,
                         id_syndic=ID_SYNDIC_A)
    corps = resp.get_data(as_text=True)

    assert FRAG_DEUX_GESTES in corps, (
        "les DEUX blocages ne sont pas annoncés : le bailleur ne fera que la "
        "moitié du chemin et le tiers repartira au prochain envoi.")
    assert FRAG_ORDRE_GESTES in corps, (
        "les deux gestes ne sont pas prescrits ensemble.")

    assert FRAG_GESTE_INACTIF in corps, (
        "le PREMIER des deux gestes a disparu de la prescription.")

    assert FRAG_CAUSE_INACTIF in corps and FRAG_CAUSE_MANDAT in corps, (
        "la cause combinée ne cite pas ses deux composantes.")

    assert FRAG_RESTE_PROPOSE not in corps, (
        "le message affirme que le tiers reste proposé dans la liste alors "
        "qu'il est Inactif : l'écran le contredit.")
    assert FRAG_GESTE_IMPOSSIBLE not in corps, (
        "la cause combinée prescrit encore la fiche du BIEN, où le formulaire "
        "de rattachement est absent dès qu'un autre tiers est attaché.")

def test_rt16_un_statut_NULL_ne_fait_pas_promettre_une_liste_qui_l_exclut(
        app_test, db_test):
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE syndics SET statut=NULL WHERE id_syndic=?",
                 (ID_SYNDIC_A,))
    conn.execute(
        "UPDATE bien_syndics SET date_fin=? WHERE id_bien=? AND id_syndic=?",
        (f"{ANNEE}-06-30", ID_BIEN_A, ID_SYNDIC_A))
    conn.commit()
    conn.close()

    resp = _post_bascule(app_test, html, ID_LOCATAIRE_A, ANNEE + 1,
                         id_syndic=ID_SYNDIC_A)
    corps = resp.get_data(as_text=True)

    assert FRAG_RESTE_PROPOSE not in corps, (
        "le message promet que le tiers reste proposé dans la liste, alors que "
        "`get_syndics(actifs_seulement=True)` filtre `statut = 'Actif'` STRICT "
        "et l'exclut : le bailleur le chercherait en vain.")

    html2 = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)

    assert FRAG_MARQUEUR_OPTION in _corps_select(html2, 'id_syndic'), (
        "semis invalide : le syndic à statut NULL est proposé comme un tiers "
        "actif ordinaire, donc l'assertion ci-dessus ne prouve rien.")

def test_rt17_la_troisieme_issue_reserve_aussi_la_ventilation(
        app_test, db_test):
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)

    resp = _post_bascule(
        app_test, html, ID_LOCATAIRE_A, ANNEE + 1, id_syndic=ID_SYNDIC_A,
        statut='Régularisé', notes='Note neuve rt17',
        date_reg=f"{ANNEE + 1}-03-03",
        date_envoi_decompte=f"{ANNEE + 1}-01-05",
        total_decompte_syndic='60.00', charges_reelles='456.00',
        charges_appelees='9.00')
    corps = resp.get_data(as_text=True)

    assert FRAG_ISSUE_3 in corps, (
        "ce semis n'atteint pas la 3ᵉ issue : le verrou ne prouve rien d'elle.")
    assert FRAG_ISSUE_1 not in corps and FRAG_ISSUE_2 not in corps, (
        "les issues ne sont pas exclusives.")
    assert FRAG_VENTILATION in corps, (
        "3ᵉ issue : « tout ce que vous aviez saisi a été conservé » est affirmé "
        "sans réserver la ventilation, qui n'est pourtant jamais reportée.")

    assert _lire(db_test, f"REG-{ANNEE + 1}-{ID_LOCATAIRE_A}",
                 'id_syndic') == ID_SYNDIC_A

def test_rt18_un_tiers_supprime_du_referentiel_dit_sa_vraie_cause(
        app_test, db_test):
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)
    conn = sqlite3.connect(db_test)

    conn.execute("DELETE FROM bien_syndics WHERE id_syndic=?", (ID_SYNDIC_A,))
    conn.execute("DELETE FROM syndics WHERE id_syndic=?", (ID_SYNDIC_A,))
    conn.commit()
    conn.close()

    resp = _post_bascule(app_test, html, ID_LOCATAIRE_A, ANNEE + 1,
                         id_syndic=ID_SYNDIC_A)
    corps = resp.get_data(as_text=True)

    assert FRAG_INTROUVABLE in corps, (
        "un tiers supprimé du référentiel n'est pas annoncé comme tel, et le "
        "geste prescrit ne le recrée pas.")
    assert FRAG_CAUSE_MANDAT not in corps, (
        "cause fausse : on parle de rouvrir un mandat pour un tiers qui "
        "n'existe plus.")
    assert FRAG_RESTE_PROPOSE not in corps

    assert FRAG_GARDE_AVAL not in corps, (
        "le tiers introuvable déclenche la garde de rattachement : le bailleur "
        "n'a rien choisi, il ne peut donc pas lever ce refus.")
    ecrit = _lire(db_test, f"REG-{ANNEE + 1}-{ID_LOCATAIRE_A}", 'id_syndic')
    assert ecrit is None, (
        f"id_syndic={ecrit!r} : un tiers absent du référentiel doit être "
        "détaché, pas seulement commenté.")

def _bandeau_hors_liste(html):
    """Documentation retirée de la version publique."""
    i = html.find(TESTID_HORS_LISTE)
    if i == -1:
        return ''
    return html[i:html.find('</div>', i)]

def test_cget01_un_syndic_hors_liste_est_annonce_et_reste_selectionnable(
        app_test, db_test):
    _seed(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE syndics SET statut='Inactif' WHERE id_syndic=?",
                 (ID_SYNDIC_A,))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)
    bandeau = _bandeau_hors_liste(html)

    assert bandeau, (
        "AUCUN bandeau : le tiers a disparu de la liste et le formulaire se "
        "tait -- c'est le défaut (c) d'origine, intact.")
    assert "Syndic A" in bandeau, "le bandeau ne NOMME pas le tiers concerné."
    assert FRAG_CONSEQUENCE_COUTE in bandeau, (
        "le bandeau ne nomme pas la conséquence qui COÛTE : il se contente de "
        "dire que le tiers n'est plus proposé.")

    assert _option_selectionnee(html, 'id_syndic') == ID_SYNDIC_A, (
        "le tiers hors liste n'est pas ré-injecté ni sélectionné : le "
        "navigateur postera la première option, vide.")
    assert FRAG_MARQUEUR_OPTION in _corps_select(html, 'id_syndic'), (
        "l'option ré-injectée n'est pas marquée : elle se confond avec un "
        "tiers actif ordinaire.")

    assert FRAG_PROMESSE_CONSERVE in bandeau, (
        "le bandeau ne promet plus la conservation : il ne reste qu'un constat.")
    assert FRAG_MENACE_DETACHE in bandeau, (
        "le bandeau ne dit plus ce qui arrive si le bailleur NE fait rien : "
        "une alternative dont une seule moitié est verrouillée peut etre "
        "inversee sans que rien ne bronche.")

    assert FRAG_CAUSE_INACTIF in bandeau, (
        "le bandeau n'énonce pas la cause réelle (statut non Actif).")
    assert FRAG_CAUSE_SANS_BIEN not in bandeau, (
        "cause fausse : ce locataire A un bien affecté.")
    assert FRAG_CAUSE_MANDAT not in bandeau, (
        "cause fausse : le mandat de ce syndic est ouvert.")
    assert FRAG_INDETERMINE_TXT not in bandeau, (
        "le bandeau se rabat sur « cause indéterminée » alors qu'elle est "
        "parfaitement déterminée ici.")

    assert "<div" not in bandeau, (
        "un <div> est imbriqué dans le bandeau : les assertions négatives des "
        "verrous voisins cesseront de mordre sans que rien ne le signale.")
    assert FRAG_HORS_LISTE in bandeau, (
        "le bandeau ne dit plus que le tiers a quitté la liste de choix.")

    assert FRAG_PROMESSE_CONSERVE in bandeau, (
        "le bandeau ne promet plus la conservation : il ne reste qu'un constat.")
    assert FRAG_MENACE_DETACHE in bandeau, (
        "le bandeau ne dit plus ce qui arrive si le bailleur NE fait rien : "
        "une alternative dont une seule moitié est verrouillée peut etre "
        "inversee sans que rien ne bronche.")

    assert FRAG_CAUSE_INACTIF in bandeau, (
        "le bandeau n'énonce pas la cause réelle (statut non Actif).")
    assert FRAG_CAUSE_SANS_BIEN not in bandeau, (
        "cause fausse : ce locataire A un bien affecté.")
    assert FRAG_CAUSE_MANDAT not in bandeau, (
        "cause fausse : le mandat de ce syndic est ouvert.")
    assert FRAG_INDETERMINE_TXT not in bandeau, (
        "le bandeau se rabat sur « cause indéterminée » alors que la cause est "
        "parfaitement déterminée ici.")

    assert "<div" not in bandeau, (
        "un <div> est imbriqué dans le bandeau : les assertions négatives des "
        "verrous voisins cesseront de mordre sans que rien ne le signale.")

def test_cget02_ALLER_RETOUR_le_tiers_hors_liste_SURVIT_a_un_enregistrement(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE syndics SET statut='Inactif' WHERE id_syndic=?",
                 (ID_SYNDIC_A,))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)

    resp = _post_bascule(app_test, html, ID_LOCATAIRE_A, ANNEE,
                         id_syndic=_option_selectionnee(html, 'id_syndic'),
                         confirmer_ecrasement='1')
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)
    assert FRAG_GARDE_AVAL not in corps, (
        "conserver le tiers historique déclenche la garde de rattachement : "
        "le bailleur ne pourrait pas lever ce refus.")

    ecrit = _lire(db_test, ID_REG_A, 'id_syndic')
    assert ecrit == ID_SYNDIC_A, (
        f"id_syndic={ecrit!r} : le syndic rattaché a été DÉTACHÉ EN SILENCE "
        "par un simple aller-retour sur le formulaire, sans que le bailleur "
        "ait rien demandé.")

def test_cget03_le_bandeau_survit_au_reaffichage_d_un_refus(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE syndics SET statut='Inactif' WHERE id_syndic=?",
                 (ID_SYNDIC_A,))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)

    resp = _post_bascule(app_test, html, ID_LOCATAIRE_A, 1800,
                         id_syndic=_option_selectionnee(html, 'id_syndic'))
    corps = resp.get_data(as_text=True)
    assert "hors des limites acceptées" in corps, (
        "le semis n'a pas déclenché de refus : il ne mesure pas le réaffichage.")
    assert _bandeau_hors_liste(corps), (
        "le bandeau disparaît au premier refus métier -- le formulaire que le "
        "bailleur corrige ne porte plus aucun signe que son tiers va partir.")

    assert f'value="{ID_SYNDIC_A}"' in _corps_select(corps, 'id_syndic'), (
        "le tiers hors liste n'est plus PROPOSÉ dans le formulaire réaffiché : "
        "le bailleur ne peut plus le re-choisir, la perte est inévitable.")

def test_cget07_le_bandeau_est_present_sur_l_ecran_de_CONFIRMATION_de_doublon(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE syndics SET statut='Inactif' WHERE id_syndic=?",
                 (ID_SYNDIC_A,))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)

    resp = _post_bascule(app_test, html, ID_LOCATAIRE_A, ANNEE,
                         id_syndic=_option_selectionnee(html, 'id_syndic'))
    corps = resp.get_data(as_text=True)
    assert "REMPLACERA" in corps or "remplacera" in corps.lower(), (
        "le semis n'a pas atteint l'écran de confirmation de doublon : il ne "
        "mesure donc pas ce rendu.")
    assert _bandeau_hors_liste(corps), (
        "le bandeau est absent de l'écran de CONFIRMATION -- celui où le "
        "bailleur coche et valide. Il s'éteint juste avant le geste.")
    assert _option_selectionnee(corps, 'id_syndic') == ID_SYNDIC_A, (
        "sur l'écran de confirmation, le tiers hors liste n'est plus "
        "sélectionné : valider ici le détacherait en silence.")

def test_cget08_le_bandeau_ne_promet_pas_une_selection_que_T1_a_deja_videe(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE syndics SET statut='Inactif' WHERE id_syndic=?",
                 (ID_SYNDIC_A,))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)

    resp = _post_bascule(app_test, html, ID_LOCATAIRE_A, 2301,
                         id_syndic=_option_selectionnee(html, 'id_syndic'))
    corps = resp.get_data(as_text=True)
    bandeau = _bandeau_hors_liste(corps)
    assert bandeau, "le bandeau a disparu du réaffichage."
    assert _option_selectionnee(corps, 'id_syndic') == '', (
        "semis invalide : T1 n'a pas vidé le syndic, ce test ne mesure donc "
        "pas la contradiction qu'il vise.")
    assert "reste sélectionné" not in bandeau, (
        "LE BANDEAU PROMET UNE SÉLECTION QUI N'EXISTE PLUS : il invite à "
        "« enregistrer tel quel », geste qui détacherait le tiers.")
    assert FRAG_DEJA_RETIRE in bandeau, (
        "le bandeau ne dit pas que le tiers a déjà quitté la saisie en cours.")

def test_cget09_la_cause_suit_le_locataire_POSTE_pas_la_query_string(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    conn = sqlite3.connect(db_test)

    conn.execute("UPDATE syndics SET statut='Inactif' WHERE id_syndic=?",
                 (ID_SYNDIC_A,))
    conn.commit()
    conn.close()

    url_get = f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    html = app_test.get(url_get).get_data(as_text=True)

    resp = _post_bascule(app_test, html, ID_LOCATAIRE_B, ANNEE,
                         id_syndic=ID_SYNDIC_A, url=url_get,
                         charges_reelles='mille')
    corps = resp.get_data(as_text=True)
    assert "inexploitable" in corps, (
        "le semis n'a pas été refusé : le formulaire n'est pas réaffiché, donc "
        "le bandeau n'est pas mesurable.")

    assert FRAG_DEUX_GESTES in corps, (
        "la cause a été calculée sur le bien de la QUERY STRING, pas sur celui "
        "du locataire POSTÉ : le bailleur reçoit un seul geste, qui ne lèvera "
        "rien puisque le mandat manque aussi sur le nouveau bien.")

    assert FRAG_DEUX_GESTES in _bandeau_hors_liste(corps), (
        "le BANDEAU énonce une cause calculée sur le bien de la query string : "
        "le flash et le bandeau se contredisent sur le même écran.")

def test_cget04_un_tiers_actif_ne_declenche_AUCUN_bandeau(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)
    assert not _bandeau_hors_liste(html), (
        "un bandeau « hors liste » s'affiche alors que le syndic est Actif et "
        "proposé : il deviendrait un décor qu'on apprend à ne plus lire.")
    assert FRAG_MARQUEUR_OPTION not in _corps_select(html, 'id_syndic'), (
        "une option ACTIVE est marquée « hors liste ».")

def test_cget05_un_tiers_supprime_du_referentiel_annonce_la_perte_inevitable(
        app_test, db_test):
    _seed(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("DELETE FROM bien_syndics WHERE id_syndic=?", (ID_SYNDIC_A,))
    conn.execute("DELETE FROM syndics WHERE id_syndic=?", (ID_SYNDIC_A,))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_A}&annee={ANNEE}"
    ).get_data(as_text=True)
    bandeau = _bandeau_hors_liste(html)
    assert bandeau, "un tiers supprimé du référentiel ne déclenche aucun bandeau."
    assert FRAG_NON_RECUPERABLE in bandeau, (
        "le bandeau promet une conservation impossible : le tiers n'existe "
        "plus, il n'y a rien à ré-injecter.")

    assert _option_selectionnee(html, 'id_syndic') == '', (
        "une option a été ré-injectée pour un tiers qui n'existe plus.")

def test_cget06_symetrie_le_gestionnaire_hors_liste_est_annonce_lui_aussi(
        app_test, db_test):
    _seed(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE gestionnaires SET statut='Inactif' "
                 "WHERE id_gestionnaire=?", (ID_GESTIONNAIRE_G,))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_G}&annee={ANNEE}"
    ).get_data(as_text=True)
    bandeau = _bandeau_hors_liste(html)
    assert bandeau, "le gestionnaire hors liste ne déclenche aucun bandeau."
    assert "gestionnaire" in bandeau, (
        "le bandeau ne dit pas que c'est le GESTIONNAIRE qui est concerné.")
    assert "Gestionnaire G" in bandeau, "le tiers n'est pas nommé."

    assert "filtrée par ce gestionnaire" in bandeau, (
        "la conséquence annoncée n'est pas celle du gestionnaire.")
    assert "syndic" not in bandeau, (
        "le bandeau du GESTIONNAIRE parle du syndic : conséquence fausse, "
        "servie par un texte écrit pour l'autre tiers.")
    assert _option_selectionnee(html, 'id_gestionnaire') == ID_GESTIONNAIRE_G, (
        "le gestionnaire hors liste n'est pas ré-injecté : symétrie mesurée "
        "d'un seul côté, pour la quatrième fois sur ce chantier.")

    assert FRAG_MARQUEUR_OPTION in _corps_select(html, 'id_gestionnaire'), (
        "l'option gestionnaire ré-injectée n'est pas marquée : elle se confond "
        "avec un tiers actif ordinaire.")
    assert "<div" not in bandeau, (
        "un <div> est imbriqué dans le bandeau : les assertions négatives des "
        "verrous voisins cesseraient de mordre en silence.")
