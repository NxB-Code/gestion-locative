# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import io
import sqlite3

ANNEE = 2033
ID_SOCIETE = "SOC-DEC"
ID_BIEN = "BIEN-DEC"
ID_LOCATAIRE = "LOC-DEC"
ID_REG = f"REG-{ANNEE}-{ID_LOCATAIRE}"
CHEMIN_DECOMPTE = "regularisation/REG-2033-LOC-DEC/decompte_initial.pdf"
NOM_DECOMPTE = "decompte_initial.pdf"

NOM_AFFICHE = "Decompte 2033 - cabinet Martin.pdf"
ID_DOC_AUTRE_TYPE = "DOC-DEC-AUTRE-TYPE"
ID_DOC_AUTRE_REG = "DOC-DEC-AUTRE-REG"

ID_DOC_AUTRE_ENTITE = "DOC-DEC-AUTRE-ENTITE"
ID_REG_AUTRE = "REG-2033-LOC-AUTRE"
ID_DOC_INITIAL = "DOC-DEC-INIT"

TESTID = 'data-testid="regularisation-form-decompte-existant"'
FRAG_DEJA = "déjà attaché"
FRAG_CONSERVE = "le <strong>conserve</strong>"
FRAG_REMPLACERA = "remplacera"
FRAG_ARCHIVE_PAS_SUPPRIME = "jamais supprimé"

def _seed(db_path, avec_decompte=True, avec_ligne_documents=True):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI Decompte', 0)", (ID_SOCIETE,))
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, '9 rue du Decompte', 70000, 6000, 45.0, 'Loué', 0)""",
        (ID_BIEN, ID_SOCIETE))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, 'Decompte Testeur', ?, ?, '', 'Actif', 70000, 6000,
                   70000, 70000, 0, 6000)""",
        (ID_LOCATAIRE, ID_BIEN, f"{ANNEE}-01-01"))
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, chemin_decompte_syndic)
           VALUES (?, ?, ?, 0, 0, 0, 'A régulariser', ?)""",
        (ID_REG, ANNEE, ID_LOCATAIRE,
         CHEMIN_DECOMPTE if avec_decompte else ''))
    if avec_decompte and avec_ligne_documents:
        conn.execute(
            """INSERT INTO documents
                   (id_document, type_entite, id_entite, type_document,
                    nom_fichier, date_emission, statut, notes,
                    chemin_fichier, nom_affiche, archive)
               VALUES (?, 'regularisation', ?, 'Décompte syndic', ?, ?,
                       'Valide', 'seme par le test', ?, ?, 0)""",
            (ID_DOC_INITIAL, ID_REG, NOM_DECOMPTE, f"{ANNEE}-01-01",
             CHEMIN_DECOMPTE, NOM_AFFICHE))

    for _id, _ent, _reg, _type in (
            (ID_DOC_AUTRE_TYPE, 'regularisation', ID_REG, 'Justificatif'),
            (ID_DOC_AUTRE_REG, 'regularisation', ID_REG_AUTRE, 'Décompte syndic'),
            (ID_DOC_AUTRE_ENTITE, 'locataire', ID_REG, 'Décompte syndic')):
        conn.execute(
            """INSERT INTO documents
                   (id_document, type_entite, id_entite, type_document,
                    nom_fichier, date_emission, statut, notes,
                    chemin_fichier, nom_affiche, archive)
               VALUES (?, ?, ?, ?, 'temoin.pdf', ?, 'Valide',
                       'temoin du test', ?, 'temoin.pdf', 0)""",
            (_id, _ent, _reg, _type, f"{ANNEE}-01-01", f"temoin/{_id}.pdf"))
    conn.commit()
    conn.close()

def _bloc(html):
    """Documentation retirée de la version publique."""
    i = html.find(TESTID)
    return '' if i == -1 else html[i:html.find('</div>', i)]

def _valeur_input(html, nom):
    import re
    m = re.search(r'<input[^>]*name="%s"[^>]*value="([^"]*)"' % nom, html)
    assert m is not None, f"champ caché « {nom} » introuvable dans le rendu."
    return m.group(1)

def _donnees(html, **extra):
    d = {
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '0',
        'charges_reelles': '150.00',
        'ventilation_geree': '1',
        'saisie_source_loc': _valeur_input(html, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html, 'saisie_source_annee'),
        'confirmer_ecrasement': '1',
    }
    d.update(extra)
    return d

def _tous_les_docs(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    lignes = [dict(r) for r in conn.execute(
        "SELECT id_document, type_entite, id_entite, type_document, "
        "nom_affiche, chemin_fichier, archive, date_archive FROM documents"
    ).fetchall()]
    conn.close()
    return lignes

def _docs(db_path, archive=None, id_reg=ID_REG,
          type_document='Décompte syndic'):
    lignes = [d for d in _tous_les_docs(db_path)
              if d['type_entite'] == 'regularisation'
              and d['id_entite'] == id_reg
              and d['type_document'] == type_document]
    if archive is None:
        return lignes
    return [d for d in lignes if (d['archive'] or 0) == archive]

def _doc(db_path, id_document):
    for d in _tous_les_docs(db_path):
        if d['id_document'] == id_document:
            return d
    return None

def test_b01_le_decompte_deja_televerse_est_annonce_et_nomme(app_test, db_test):
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)
    bloc = _bloc(html)

    assert bloc, (
        "AUCUN bloc : le champ fichier est vide et rien ne dit qu'un décompte "
        "existe -- c'est le défaut (b) d'origine, intact.")

    assert NOM_AFFICHE in bloc, (
        "le décompte existant n'est pas NOMMÉ depuis sa ligne `documents` : "
        "le bailleur ne sait pas lequel est attaché.")
    assert FRAG_DEJA in bloc, (
        "la phrase qui ANNONCE la présence d'un décompte a disparu.")

    assert FRAG_CONSERVE in bloc, (
        "le bloc ne dit pas que laisser le champ vide CONSERVE le fichier -- "
        "or c'est précisément ce que garantit le `CASE WHEN` de l'UPDATE.")
    assert FRAG_REMPLACERA in bloc, (
        "le bloc ne dit pas ce qui arrive si le bailleur en téléverse un autre.")
    assert FRAG_ARCHIVE_PAS_SUPPRIME in bloc, (
        "le bloc laisse croire que l'ancien décompte serait détruit.")

    assert "<div" not in bloc, "un <div> est imbriqué dans le bloc (b)."

def test_b02_sans_decompte_aucun_bloc(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test, avec_decompte=False)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)
    assert not _bloc(html), (
        "un bloc « décompte déjà attaché » s'affiche alors qu'aucun fichier "
        "n'est attaché.")

def test_b03_le_nom_survit_a_l_absence_de_ligne_documents(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test, avec_ligne_documents=False)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)
    bloc = _bloc(html)
    assert bloc, (
        "le bloc disparaît quand la ligne `documents` manque, alors que le "
        "FICHIER est bien attaché : l'information la plus utile est perdue "
        "précisément sur les bases les plus abîmées.")
    assert NOM_DECOMPTE in bloc, "le nom n'est pas déduit du chemin."
    assert NOM_AFFICHE not in bloc, (
        "semis invalide : le nom affiché apparaît alors qu'aucune ligne "
        "`documents` n'existe — ce test ne mesure donc pas le repli.")

def test_b04_le_bloc_survit_au_reaffichage_d_un_refus(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    resp = app_test.post("/regularisation/ajouter",
                         data=_donnees(html, charges_reelles='mille'),
                         follow_redirects=True)
    corps = resp.get_data(as_text=True)
    assert "inexploitable" in corps, (
        "le semis n'a pas déclenché de refus : il ne mesure pas le réaffichage.")
    assert _bloc(corps), (
        "le bloc disparaît au premier refus métier -- le formulaire que le "
        "bailleur corrige ne dit plus qu'un décompte est attaché.")
    assert NOM_AFFICHE in _bloc(corps), (
        "le bloc réaffiché ne nomme plus le fichier.")

def test_b04c_le_bloc_est_present_sur_l_ecran_de_CONFIRMATION_de_doublon(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)
    donnees = _donnees(html)
    donnees.pop('confirmer_ecrasement')
    resp = app_test.post("/regularisation/ajouter", data=donnees,
                         follow_redirects=True)
    corps = resp.get_data(as_text=True)

    assert 'name="confirmer_ecrasement"' in corps, (
        "le semis n'atteint pas l'écran de confirmation de doublon.")

    assert "FICHIER du décompte syndic" not in corps, (
        "l'écran annonce le remplacement du FICHIER alors qu'aucun n'est joint "
        "et que le bloc (b), juste dessous, promet sa conservation.")
    bloc = _bloc(corps)
    assert bloc, (
        "le bloc est absent de l'écran de CONFIRMATION -- celui où le bailleur "
        "coche et valide. Il s'éteint juste avant le geste.")
    assert NOM_AFFICHE in bloc, (
        "sur l'écran de confirmation, le décompte attaché n'est plus nommé.")

def test_b04b_une_cible_INEXISTANTE_n_annonce_aucun_decompte(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)
    resp = app_test.post("/regularisation/ajouter",
                         data=_donnees(html, annee=str(ANNEE + 5),
                                       charges_reelles='mille'),
                         follow_redirects=True)
    corps = resp.get_data(as_text=True)
    assert "inexploitable" in corps, "le semis n'a pas déclenché de refus."
    assert not _bloc(corps), (
        "le bloc promet un décompte attaché à un exercice qui n'en a jamais "
        "eu : la promesse de conservation y est mesurablement fausse.")

def test_b05_un_second_televersement_ARCHIVE_le_premier_au_lieu_de_l_empiler(
        app_test, db_test):
    _seed(db_test)
    assert len(_docs(db_test, archive=0)) == 1, "semis invalide."

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)
    donnees = _donnees(html)
    donnees['decompte_syndic_fichier'] = (io.BytesIO(b"%PDF-1.4 second"),
                                          "decompte_neuf.pdf")
    resp = app_test.post("/regularisation/ajouter", data=donnees,
                         content_type='multipart/form-data',
                         follow_redirects=True)
    assert resp.status_code == 200

    actifs = _docs(db_test, archive=0)
    assert len(actifs) == 1, (
        f"{len(actifs)} lignes « Décompte syndic » ACTIVES pour la même "
        "régularisation : rien ne dit laquelle fait foi, alors que "
        "`chemin_decompte_syndic` n'en désigne qu'UNE. Le bailleur produirait "
        "au locataire une pièce choisie au hasard.")
    assert actifs[0]['id_document'] != ID_DOC_INITIAL, (
        "c'est l'ANCIEN document qui est resté actif : le neuf n'a pas pris "
        "sa place.")

    archives = _docs(db_test, archive=1)
    assert len(archives) == 1 and archives[0]['id_document'] == ID_DOC_INITIAL, (
        "l'ancien décompte a été SUPPRIMÉ au lieu d'être archivé : la doctrine "
        "de cet outil est que rien ne se supprime, et son fichier deviendrait "
        "orphelin sur le disque.")
    assert (archives[0]['date_archive'] or '').strip(), (
        "la ligne archivée ne porte aucune date d'archivage.")

    autre_type = _doc(db_test, ID_DOC_AUTRE_TYPE)
    assert (autre_type['archive'] or 0) == 0, (
        "un document d'un AUTRE TYPE, sur la même régularisation, a été "
        "archivé : le `WHERE` de l'archivage est trop large.")
    autre_reg = _doc(db_test, ID_DOC_AUTRE_REG)
    assert (autre_reg['archive'] or 0) == 0, (
        "le décompte d'une AUTRE régularisation a été archivé : le `WHERE` ne "
        "borne pas sur `id_entite`.")
    autre_entite = _doc(db_test, ID_DOC_AUTRE_ENTITE)
    assert (autre_entite['archive'] or 0) == 0, (
        "un document d'un AUTRE `type_entite` a été archivé : le `WHERE` ne "
        "borne pas sur `type_entite`.")

def test_b07_un_decompte_SANS_ligne_documents_reste_reference_apres_remplacement(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test, avec_ligne_documents=False)
    assert _docs(db_test) == [], "semis invalide : une ligne documents existe."

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)
    donnees = _donnees(html)
    donnees['decompte_syndic_fichier'] = (io.BytesIO(b"%PDF-1.4 neuf"),
                                          "decompte_neuf.pdf")
    resp = app_test.post("/regularisation/ajouter", data=donnees,
                         content_type='multipart/form-data',
                         follow_redirects=True)
    assert resp.status_code == 200

    conn = sqlite3.connect(db_test)
    refs = conn.execute(
        "SELECT COUNT(*) FROM documents WHERE chemin_fichier = ?",
        (CHEMIN_DECOMPTE,)).fetchone()[0]
    chemin_courant = conn.execute(
        "SELECT chemin_decompte_syndic FROM regularisations_charges "
        "WHERE id_reg=?", (ID_REG,)).fetchone()[0]
    conn.close()

    assert chemin_courant != CHEMIN_DECOMPTE, (
        "semis invalide : le nouveau fichier n'a pas remplacé l'ancien, le "
        "test ne mesure donc pas l'orphelinage.")
    assert refs >= 1, (
        "l'ancien décompte n'est plus référencé par AUCUNE ligne `documents` "
        "ni par la colonne : il est orphelin sur le disque, alors que le lot "
        "promet « archivé, jamais supprimé ».")
    archives = _docs(db_test, archive=1)
    assert any(True for _ in archives), (
        "la trace créée pour l'ancien fichier n'est pas ARCHIVÉE : elle "
        "apparaîtrait comme un second décompte actif.")
    assert len(_docs(db_test, archive=0)) == 1, (
        "plus d'un décompte ACTIF après remplacement.")

def test_b08_l_archivage_vise_la_CIBLE_et_jamais_le_dossier_d_origine(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)

    id_reg_cible = f"REG-{ANNEE + 1}-{ID_LOCATAIRE}"
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, chemin_decompte_syndic)
           VALUES (?, ?, ?, 0, 0, 0, 'A régulariser', 'regularisation/CIBLE/x.pdf')""",
        (id_reg_cible, ANNEE + 1, ID_LOCATAIRE))
    conn.execute(
        """INSERT INTO documents
               (id_document, type_entite, id_entite, type_document, nom_fichier,
                date_emission, statut, notes, chemin_fichier, nom_affiche, archive)
           VALUES ('DOC-CIBLE', 'regularisation', ?, 'Décompte syndic', 'x.pdf',
                   ?, 'Valide', 'decompte de la CIBLE', 'regularisation/CIBLE/x.pdf',
                   'x.pdf', 0)""",
        (id_reg_cible, f"{ANNEE}-01-01"))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)
    donnees = _donnees(html, annee=str(ANNEE + 1))
    donnees['decompte_syndic_fichier'] = (io.BytesIO(b"%PDF-1.4 cible"),
                                          "decompte_cible.pdf")
    resp = app_test.post("/regularisation/ajouter", data=donnees,
                         content_type='multipart/form-data',
                         follow_redirects=True)
    assert resp.status_code == 200

    assert (_doc(db_test, 'DOC-CIBLE')['archive'] or 0) == 1, (
        "le décompte de la CIBLE n'a pas été archivé : l'archivage a visé un "
        "autre dossier, et la cible porte maintenant deux lignes actives.")
    assert len(_docs(db_test, archive=0, id_reg=id_reg_cible)) == 1, (
        "la CIBLE porte plus d'un décompte actif.")

    assert (_doc(db_test, ID_DOC_INITIAL)['archive'] or 0) == 0, (
        "le décompte du dossier d'ORIGINE a été archivé alors que le "
        "téléversement concernait un AUTRE exercice.")

def test_b06_laisser_le_champ_VIDE_conserve_le_decompte(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)
    resp = app_test.post("/regularisation/ajouter", data=_donnees(html),
                         follow_redirects=True)
    assert resp.status_code == 200

    conn = sqlite3.connect(db_test)
    chemin = conn.execute(
        "SELECT chemin_decompte_syndic FROM regularisations_charges "
        "WHERE id_reg=?", (ID_REG,)).fetchone()[0]
    conn.close()
    assert chemin == CHEMIN_DECOMPTE, (
        f"chemin_decompte_syndic={chemin!r} : un enregistrement SANS fichier a "
        "effacé le décompte existant, alors que le bloc promet le contraire.")

    assert len(_docs(db_test, archive=0)) == 1
    assert len(_docs(db_test, archive=1)) == 0, (
        "un enregistrement sans téléversement a archivé le décompte existant.")
