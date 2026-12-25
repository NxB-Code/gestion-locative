# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re
import sqlite3

ANNEE = 2028
ID_SOCIETE = "SOC-ROUVRIR"
ID_BIEN = "BIEN-ROUVRIR"
ID_LOCATAIRE = "LOC-ROUVRIR-ALLER-RETOUR"
IDENTITE = "Rouvrir Testeur"
ID_SYNDIC = "SYN-ROUVRIR"
ID_REG = f"REG-{ANNEE}-{ID_LOCATAIRE}"

CHARGES_APPELEES_CENTS = 120000
CHARGES_REELLES_CENTS = 30000
TOTAL_DECOMPTE_CENTS = 500000
NOTES = "Notes du test aller-retour"
DATE_REG = f"{ANNEE + 1}-01-15"
DATE_ENVOI = f"{ANNEE}-12-01"
STATUT = "Régularisé"

COLONNES_A_PROTEGER = [
    'annee', 'id_locataire', 'charges_appelees', 'charges_reelles', 'ecart',
    'statut', 'date_reg', 'notes', 'date_envoi_decompte',
    'total_decompte_syndic', 'id_syndic', 'id_gestionnaire',
    'delai_legal_respecte', 'charges_appelees_modifiee_manuellement',
]
assert len(COLONNES_A_PROTEGER) == 14

def _seed_base(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, ?, 0)", (ID_SOCIETE, "SCI Rouvrir"))
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, '12 rue du Retour', 70000, 6000, 45.0, 'Loué', 0)""",
        (ID_BIEN, ID_SOCIETE))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, ?, ?, ?, '', 'Actif', 70000, 6000, 70000,
                   70000, 0, 6000)""",
        (ID_LOCATAIRE, IDENTITE, ID_BIEN, f"{ANNEE}-01-01"))

    for mois in range(1, 13):
        conn.execute(
            """INSERT OR IGNORE INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement)
               VALUES (?, ?, ?, 70000, 10000, 80000, 80000, 'Soldé')""",
            (f"TX-ROUVRIR-{mois:02d}", f"{ANNEE}-{mois:02d}", ID_LOCATAIRE))
    conn.execute(
        """INSERT OR IGNORE INTO syndics (id_syndic, nom, statut, date_creation)
           VALUES (?, 'Syndic Rouvrir', 'Actif', ?)""",
        (ID_SYNDIC, f"{ANNEE}-01-01T00:00:00"))
    conn.execute(
        """INSERT OR IGNORE INTO bien_syndics (id_bien, id_syndic, date_debut, date_fin)
           VALUES (?, ?, ?, '')""",
        (ID_BIEN, ID_SYNDIC, f"{ANNEE}-01-01"))
    conn.commit()
    conn.close()

def _seed_regularisation_complete(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, date_reg, notes, date_envoi_decompte,
                total_decompte_syndic, chemin_decompte_syndic,
                id_syndic, id_gestionnaire,
                delai_legal_respecte, charges_appelees_modifiee_manuellement)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, NULL, 1, 0)""",
        (ID_REG, ANNEE, ID_LOCATAIRE, CHARGES_APPELEES_CENTS, CHARGES_REELLES_CENTS,
         CHARGES_REELLES_CENTS - CHARGES_APPELEES_CENTS, STATUT, DATE_REG, NOTES,
         DATE_ENVOI, TOTAL_DECOMPTE_CENTS, ID_SYNDIC))

    conn.execute(
        """INSERT INTO regularisation_lignes
               (id_reg, ordre, poste, poste_libre, poste_parent,
                recuperable, montant_total_syndic, quote_part_locataire, notes)
           VALUES (?, 0, 'ascenseur', 0, '', 1, 50000, ?, '')""",
        (ID_REG, CHARGES_REELLES_CENTS))
    conn.commit()
    conn.close()

def _lire_regularisation(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT * FROM regularisations_charges WHERE id_reg=?", (ID_REG,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None

def _valeur_input(html, name):
    """Documentation retirée de la version publique."""
    m = re.search(r'<input\b[^>]*\bname="%s"[^>]*>' % re.escape(name), html)
    assert m, f'aucun <input name="{name}"> trouvé dans la page'
    balise = m.group(0)
    v = re.search(r'\bvalue="([^"]*)"', balise)
    return v.group(1) if v else ''

def _valeur_textarea(html, name):
    m = re.search(
        r'<textarea\b[^>]*\bname="%s"[^>]*>(.*?)</textarea>' % re.escape(name),
        html, re.S)
    assert m, f'aucun <textarea name="{name}"> trouvé'
    return m.group(1)

def _option_selectionnee(html, select_name):
    """Documentation retirée de la version publique."""
    m = re.search(
        r'<select\b[^>]*\bname="%s"[^>]*>(.*?)</select>' % re.escape(select_name),
        html, re.S)
    assert m, f'aucun <select name="{select_name}"> trouvé'
    bloc = m.group(1)
    options = list(re.finditer(r'<option\b([^>]*)>(.*?)</option>', bloc, re.S))
    assert options, f'<select name="{select_name}"> ne contient aucune <option>'

    def _valeur(attrs, texte):
        v = re.search(r'\bvalue="([^"]*)"', attrs)
        return v.group(1) if v else texte.strip()

    for attrs, texte in (o.groups() for o in options):
        if re.search(r'\bselected\b', attrs):
            return _valeur(attrs, texte)
    return _valeur(*options[0].groups())

_RE_APPEL_AJOUTER_LIGNE_DEPUIS_SAISIE = re.compile(
    r'_ajouterLigne\(\s*"[^"]*",\s*"[^"]*",\s*(?:true|false),\s*'
    r'"[^"]*",\s*(?:true|false),\s*"[^"]*"\s*\)')

def _ligne_ventilation_rejouee(html):
    """Documentation retirée de la version publique."""
    return bool(_RE_APPEL_AJOUTER_LIGNE_DEPUIS_SAISIE.search(html))

def _extraire_ligne_ventilation(html):
    """Documentation retirée de la version publique."""
    m_appel = re.search(
        r'_ajouterLigne\(\s*"([^"]*)",\s*"([^"]*)",\s*(true|false),\s*'
        r'"([^"]*)",\s*(true|false),\s*"([^"]*)"\s*\)', html)
    assert m_appel, "aucun appel _ajouterLigne(...) trouvé : la ligne n'est pas rejouée"
    poste, libelle, poste_libre, parent, recuperable, nature = m_appel.groups()

    m_mt = re.search(r'\bmt\.value\s*=\s*([\d.]+);', html)
    m_qp = re.search(r'\bqp\.value\s*=\s*([\d.]+);', html)
    m_nt = re.search(r'\bnt\.value\s*=\s*"([^"]*)";', html)
    assert m_mt and m_qp, "montant/quote-part de la ligne non rejoués"

    return {
        'ligne_poste': '_libre' if poste_libre == 'true' else poste,
        'ligne_libelle': libelle,
        'ligne_parent': parent,
        'ligne_recuperable': '1' if recuperable == 'true' else '0',

        'ligne_nature_fiscale': nature if (nature == 'non_deductible' and recuperable == 'false') else 'deductible',
        'ligne_montant_total_syndic': m_mt.group(1),
        'ligne_quote_part': m_qp.group(1),
        'ligne_notes': m_nt.group(1) if m_nt else '',
    }

NOTE_TEMOIN_RONDE2 = "TEMOIN ronde 2 -- cette valeur doit apparaitre en base"

def _compter_lignes_regularisations(db_path):
    conn = sqlite3.connect(db_path)
    n = conn.execute("SELECT COUNT(*) FROM regularisations_charges").fetchone()[0]
    conn.close()
    return n

def test_get_puis_post_sur_une_regularisation_existante_ne_perd_rien(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)
    avant = _lire_regularisation(db_test)
    assert avant is not None, "le semis n'a pas écrit la régularisation"
    nb_avant = _compter_lignes_regularisations(db_test)
    assert nb_avant == 1, f"le semis devait écrire une seule ligne, en a écrit {nb_avant}"

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    ligne = _extraire_ligne_ventilation(html)

    data = {
        'ventilation_geree': _valeur_input(html, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(html, 'charges_pre_calculee'),

        'saisie_source_loc': _valeur_input(html, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html, 'id_gestionnaire_charge'),
        'id_locataire': _option_selectionnee(html, 'id_locataire'),
        'annee': _option_selectionnee(html, 'annee'),
        'statut': _option_selectionnee(html, 'statut'),
        'charges_appelees': _valeur_input(html, 'charges_appelees'),
        'charges_reelles': _valeur_input(html, 'charges_reelles'),
        'date_envoi_decompte': _valeur_input(html, 'date_envoi_decompte'),
        'date_reg': _valeur_input(html, 'date_reg'),
        'total_decompte_syndic': _valeur_input(html, 'total_decompte_syndic'),
        'id_syndic': _option_selectionnee(html, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html, 'id_gestionnaire'),

        'notes': NOTE_TEMOIN_RONDE2,

        'confirmer_ecrasement': '1',
    }
    for cle, valeur in ligne.items():
        data[cle] = [valeur]

    resp = app_test.post("/regularisation/ajouter", data=data,
                         follow_redirects=True)
    assert resp.status_code == 200, (
        f"le renvoi doit aboutir (200 après redirection), obtenu "
        f"{resp.status_code} :\n{resp.get_data(as_text=True)[:2000]}"
    )

    apres = _lire_regularisation(db_test)
    assert apres is not None, "la régularisation a disparu après le renvoi"

    assert apres['notes'] == NOTE_TEMOIN_RONDE2, (
        f"le témoin n'a pas été écrit : notes={apres['notes']!r}, attendu "
        f"{NOTE_TEMOIN_RONDE2!r}. Si ceci tombe, RIEN n'a été enregistré par "
        f"le renvoi -- l'UPDATE n'a probablement pas eu lieu."
    )

    nb_apres = _compter_lignes_regularisations(db_test)
    assert nb_apres == 1, (
        f"le renvoi a fait naître ou disparaître des lignes : {nb_avant} "
        f"avant, {nb_apres} après. Une ligne parasite signale que le POST "
        f"est parti sur un AUTRE id_reg que celui attendu."
    )

    colonnes_hors_temoin = [c for c in COLONNES_A_PROTEGER if c != 'notes']
    ecarts = {
        col: (avant[col], apres[col])
        for col in colonnes_hors_temoin
        if avant[col] != apres[col]
    }
    assert not ecarts, (
        "l'aller-retour GET -> POST a perdu des colonnes (avant, après) :\n"
        + "\n".join(f"  {c} : {v}" for c, v in ecarts.items())
    )

def test_verrou6_le_decompte_est_pre_rempli_en_euros_jamais_en_centimes(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    valeur = _valeur_input(html, 'total_decompte_syndic')
    assert valeur == '5000.0', (
        f"total_decompte_syndic affiché = {valeur!r}, attendu '5000.0' "
        f"(500 000 centimes / 100). Une valeur '500000' ou '500000.0' "
        f"signale que la conversion centimes -> euros a été perdue."
    )

def test_verrou7_statut_notes_dates_sont_pre_remplis(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    assert _option_selectionnee(html, 'statut') == STATUT
    assert _valeur_textarea(html, 'notes') == NOTES
    assert _valeur_input(html, 'date_reg') == DATE_REG
    assert _valeur_input(html, 'date_envoi_decompte') == DATE_ENVOI

def test_verrou8a_id_syndic_est_pre_selectionne(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    assert _option_selectionnee(html, 'id_syndic') == ID_SYNDIC

ID_LOCATAIRE_GEST = "LOC-ROUVRIR-GESTIONNAIRE"
ID_BIEN_GEST = "BIEN-ROUVRIR-GEST"
ID_GESTIONNAIRE = "GES-ROUVRIR"
ANNEE_GEST = 2029
ID_REG_GEST = f"REG-{ANNEE_GEST}-{ID_LOCATAIRE_GEST}"

def _seed_regularisation_avec_gestionnaire(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-ROUVRIR-GEST', 'SCI Rouvrir Gest', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, 'SOC-ROUVRIR-GEST', '3 rue du Gestionnaire', 70000,
                   6000, 40.0, 'Loué', 0)""",
        (ID_BIEN_GEST,))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, 'Gest Testeur', ?, ?, '', 'Actif', 70000, 6000, 70000,
                   70000, 0, 6000)""",
        (ID_LOCATAIRE_GEST, ID_BIEN_GEST, f"{ANNEE_GEST}-01-01"))
    conn.execute(
        """INSERT OR IGNORE INTO gestionnaires (id_gestionnaire, nom, statut, date_creation)
           VALUES (?, 'Gestionnaire Rouvrir', 'Actif', ?)""",
        (ID_GESTIONNAIRE, f"{ANNEE_GEST}-01-01T00:00:00"))
    conn.execute(
        """INSERT OR IGNORE INTO bien_gestionnaires
               (id_bien, id_gestionnaire, date_debut_mandat, date_fin_mandat)
           VALUES (?, ?, ?, '')""",
        (ID_BIEN_GEST, ID_GESTIONNAIRE, f"{ANNEE_GEST}-01-01"))
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, id_syndic, id_gestionnaire)
           VALUES (?, ?, ?, 0, 0, 0, 'A régulariser', NULL, ?)""",
        (ID_REG_GEST, ANNEE_GEST, ID_LOCATAIRE_GEST, ID_GESTIONNAIRE))
    conn.commit()
    conn.close()

def test_verrou8b_id_gestionnaire_est_pre_selectionne(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_regularisation_avec_gestionnaire(db_test)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_GEST}&annee={ANNEE_GEST}"
    ).get_data(as_text=True)

    assert _option_selectionnee(html, 'id_gestionnaire') == ID_GESTIONNAIRE

ID_LOCATAIRE_SANS_VENT = "LOC-ROUVRIR-SANS-VENTILATION"
ID_BIEN_SANS_VENT = "BIEN-ROUVRIR-SANS-VENT"
ANNEE_SANS_VENT = 2029
ID_REG_SANS_VENT = f"REG-{ANNEE_SANS_VENT}-{ID_LOCATAIRE_SANS_VENT}"
CHARGES_REELLES_GLOBAL_CENTS = 45000

def _seed_regularisation_sans_ventilation(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-ROUVRIR-SV', 'SCI Rouvrir Sans Vent', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, 'SOC-ROUVRIR-SV', '4 rue Sans Ventilation', 70000,
                   6000, 40.0, 'Loué', 0)""",
        (ID_BIEN_SANS_VENT,))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, 'Sans Ventilation Testeur', ?, ?, '', 'Actif', 70000,
                   6000, 70000, 70000, 0, 6000)""",
        (ID_LOCATAIRE_SANS_VENT, ID_BIEN_SANS_VENT, f"{ANNEE_SANS_VENT}-01-01"))
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut)
           VALUES (?, ?, ?, 0, ?, ?, 'A régulariser')""",
        (ID_REG_SANS_VENT, ANNEE_SANS_VENT, ID_LOCATAIRE_SANS_VENT,
         CHARGES_REELLES_GLOBAL_CENTS, CHARGES_REELLES_GLOBAL_CENTS))
    conn.commit()
    conn.close()

def test_verrou9_charges_reelles_pre_rempli_sans_ventilation(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_regularisation_sans_ventilation(db_test)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_SANS_VENT}"
        f"&annee={ANNEE_SANS_VENT}"
    ).get_data(as_text=True)

    assert _valeur_input(html, 'charges_reelles') == '450.0', (
        "sans ventilation, rien ne recalcule charges_reelles : la valeur "
        "STOCKÉE doit être affichée."
    )

    assert not _ligne_ventilation_rejouee(html)

ID_LOCATAIRE_MODIF = "LOC-ROUVRIR-MODIFIEE-MANU"
ID_BIEN_MODIF = "BIEN-ROUVRIR-MODIFIEE-MANU"
ANNEE_MODIF = 2029
ID_REG_MODIF = f"REG-{ANNEE_MODIF}-{ID_LOCATAIRE_MODIF}"
CHARGES_APPELEES_STOCKEES_CENTS = 250000
CHARGES_APPELEES_RECALCUL_CENTS = 120000

def _seed_regularisation_modifiee_manuellement(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-ROUVRIR-MM', 'SCI Rouvrir Modif Manu', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, 'SOC-ROUVRIR-MM', '5 rue Modifiée Manuellement', 70000,
                   6000, 40.0, 'Loué', 0)""",
        (ID_BIEN_MODIF,))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, 'Modifiee Manu Testeur', ?, ?, '', 'Actif', 70000,
                   6000, 70000, 70000, 0, 6000)""",
        (ID_LOCATAIRE_MODIF, ID_BIEN_MODIF, f"{ANNEE_MODIF}-01-01"))
    for mois in range(1, 13):
        conn.execute(
            """INSERT OR IGNORE INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement)
               VALUES (?, ?, ?, 70000, 10000, 80000, 80000, 'Soldé')""",
            (f"TX-MODIF-{mois:02d}", f"{ANNEE_MODIF}-{mois:02d}", ID_LOCATAIRE_MODIF))
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, charges_appelees_modifiee_manuellement)
           VALUES (?, ?, ?, ?, 0, ?, 'A régulariser', 1)""",
        (ID_REG_MODIF, ANNEE_MODIF, ID_LOCATAIRE_MODIF,
         CHARGES_APPELEES_STOCKEES_CENTS, -CHARGES_APPELEES_STOCKEES_CENTS))
    conn.commit()
    conn.close()

def test_verrou10_charges_appelees_modifiee_manuellement_survit_au_get_et_au_post(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_regularisation_modifiee_manuellement(db_test)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_MODIF}"
        f"&annee={ANNEE_MODIF}"
    ).get_data(as_text=True)

    valeur_affichee = _valeur_input(html, 'charges_appelees')
    assert valeur_affichee == '2500.0', (
        f"affiché {valeur_affichee!r} : la réouverture doit montrer la "
        "valeur STOCKÉE (2 500,00 €), pas le recalcul (1 200,00 €)."
    )

    reference = _valeur_input(html, 'charges_pre_calculee')
    assert reference == '1200.0', (
        f"référence de détection = {reference!r}, attendu '1200.0' (le "
        "recalcul LIVE) : si elle vaut '2500.0' comme la valeur affichée, "
        "le ré-enregistrement fera retomber `charges_appelees_modifiee_"
        "manuellement` à 0."
    )

    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE_MODIF,
        'annee': str(ANNEE_MODIF),
        'statut': 'A régulariser',
        'charges_appelees': valeur_affichee,
        'charges_pre_calculee': reference,
        'charges_reelles': '0',
        'confirmer_ecrasement': '1',
        'ventilation_geree': '1',
    }, follow_redirects=True)
    assert resp.status_code == 200

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT charges_appelees, charges_appelees_modifiee_manuellement "
        "FROM regularisations_charges WHERE id_reg=?", (ID_REG_MODIF,)
    ).fetchone()
    conn.close()
    assert row[0] == CHARGES_APPELEES_STOCKEES_CENTS, (
        "la valeur stockée elle-même a changé au ré-enregistrement."
    )
    assert row[1] == 1, (
        "le drapeau `charges_appelees_modifiee_manuellement` est retombé à "
        "0 après un ré-enregistrement qui ne change rien : la prochaine "
        "réouverture montrera le RECALCUL au lieu de la valeur voulue."
    )

ID_LOCATAIRE_V3 = "LOC-ROUVRIR-V3-FLAG-ZERO"
ID_BIEN_V3 = "BIEN-ROUVRIR-V3-FLAG-ZERO"
ANNEE_V3 = 2029
ID_REG_V3 = f"REG-{ANNEE_V3}-{ID_LOCATAIRE_V3}"
CHARGES_APPELEES_STOCKEES_PERIMEES_CENTS = 999900
CHARGES_APPELEES_RECALCUL_V3_CENTS = 120000

def test_v3_flag_a_zero_affiche_le_recalcul_pas_le_stocke(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-ROUVRIR-V3', 'SCI Rouvrir V3', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, 'SOC-ROUVRIR-V3', '7 rue du Flag Zéro', 70000, 6000,
                   40.0, 'Loué', 0)""",
        (ID_BIEN_V3,))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, 'V3 Flag Zero Testeur', ?, ?, '', 'Actif', 70000,
                   6000, 70000, 70000, 0, 6000)""",
        (ID_LOCATAIRE_V3, ID_BIEN_V3, f"{ANNEE_V3}-01-01"))
    for mois in range(1, 13):
        conn.execute(
            """INSERT OR IGNORE INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement)
               VALUES (?, ?, ?, 70000, 10000, 80000, 80000, 'Soldé')""",
            (f"TX-V3-{mois:02d}", f"{ANNEE_V3}-{mois:02d}", ID_LOCATAIRE_V3))
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, charges_appelees_modifiee_manuellement)
           VALUES (?, ?, ?, ?, 0, ?, 'A régulariser', 0)""",
        (ID_REG_V3, ANNEE_V3, ID_LOCATAIRE_V3,
         CHARGES_APPELEES_STOCKEES_PERIMEES_CENTS,
         -CHARGES_APPELEES_STOCKEES_PERIMEES_CENTS))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_V3}&annee={ANNEE_V3}"
    ).get_data(as_text=True)

    valeur_affichee = _valeur_input(html, 'charges_appelees')
    assert valeur_affichee == '1200.0', (
        f"affiché {valeur_affichee!r} -- attendu '1200.0' (le RECALCUL LIVE). "
        "Si '9999.0' apparaît, la valeur STOCKÉE PÉRIMÉE a fui malgré "
        "`charges_appelees_modifiee_manuellement=0`."
    )

def test_verrou11_regularisation_inexistante_ouvre_un_formulaire_vierge(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES ('LOC-ROUVRIR-LEURRE', 'Leurre Testeur', ?, ?, '', 'Actif',
                   70000, 6000, 70000, 70000, 0, 6000)""",
        (ID_BIEN, f"{ANNEE}-01-01"))
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, notes, total_decompte_syndic)
           VALUES (?, ?, 'LOC-ROUVRIR-LEURRE', 999900, 999900, 0,
                   'Régularisé', 'NOTES DU LEURRE, NE DOIT JAMAIS APPARAITRE',
                   777700)""",
        (f"REG-{ANNEE}-LOC-ROUVRIR-LEURRE", ANNEE))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    assert 'NE DOIT JAMAIS APPARAITRE' not in html, (
        "le formulaire vierge affiche le contenu du LEURRE (mauvaise "
        "désambiguïsation de l'identifiant)."
    )
    assert _valeur_input(html, 'total_decompte_syndic') == '0'
    assert _valeur_textarea(html, 'notes') == ''
    assert _valeur_input(html, 'date_reg') == ''
    assert _valeur_input(html, 'date_envoi_decompte') == ''
    assert _option_selectionnee(html, 'id_syndic') == ''
    assert not _ligne_ventilation_rejouee(html)

def test_t11_le_crochet_visuel_est_defini_meme_sans_ventilation(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_regularisation_sans_ventilation(db_test)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_SANS_VENT}"
        f"&annee={ANNEE_SANS_VENT}"
    ).get_data(as_text=True)
    assert not _ligne_ventilation_rejouee(html), (
        "ce semis ne porte aucune ventilation -- un faux positif invaliderait "
        "la suite du test.")
    assert "function viderVentilationSiAutreDossier" in html, (
        "T11 : le crochet n'est plus défini du tout quand il n'y a aucune "
        "ventilation à recharger -- avant ce lot, il vivait uniquement sous "
        "`{% if lignes_existantes %}`."
    )

    m = re.search(
        r'function viderVentilationSiAutreDossier\(\)\s*\{(.*?)\n\}',
        html, re.S)
    assert m, "corps de la fonction introuvable dans le script rendu."
    corps_fn = m.group(1)
    for cible in ('statut_select', 'total_decompte_syndic', 'id_syndic',
                  'id_gestionnaire', 'ch_reelles'):
        assert cible in corps_fn, (
            f"T11 : le crochet ne réinitialise pas le champ scalaire "
            f"« {cible} » -- l'écran visible ne coïncide pas avec ce que le "
            "serveur va réellement écrire (T1)."
        )

ID_LOCATAIRE_ANNEE_ABSENTE = "LOC-ROUVRIR-ANNEE-ABSENTE"
ID_BIEN_ANNEE_ABSENTE = "BIEN-ROUVRIR-ANNEE-ABSENTE"
ANNEE_ABSENTE_DE_LA_LISTE = "2031"

def test_verrou12_le_select_annee_offre_l_annee_demandee_si_absente(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-ROUVRIR-AA', 'SCI Rouvrir Annee Absente', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, 'SOC-ROUVRIR-AA', '6 rue Année Absente', 70000, 6000,
                   40.0, 'Loué', 0)""",
        (ID_BIEN_ANNEE_ABSENTE,))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, 'Annee Absente Testeur', ?, '2029-01-01', '', 'Actif',
                   70000, 6000, 70000, 70000, 0, 6000)""",
        (ID_LOCATAIRE_ANNEE_ABSENTE, ID_BIEN_ANNEE_ABSENTE))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_ANNEE_ABSENTE}"
        f"&annee={ANNEE_ABSENTE_DE_LA_LISTE}"
    ).get_data(as_text=True)

    assert _option_selectionnee(html, 'annee') == ANNEE_ABSENTE_DE_LA_LISTE, (
        "l'année demandée n'est pas celle que le navigateur posterait."
    )

    assert (f'<option value="{ANNEE_ABSENTE_DE_LA_LISTE}" selected>'
            in html), (
        "le repli D5 (option ajoutée hors boucle) n'est pas rendu tel quel."
    )

ID_LOCATAIRE_2025 = "LOC-ROUVRIR-DEC018"
ID_BIEN_2025 = "BIEN-ROUVRIR-DEC018"

def test_verrou13_une_annee_2025_est_acceptee_avec_avertissement_actionnable(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-ROUVRIR-2025', 'SCI Rouvrir DEC018', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, 'SOC-ROUVRIR-2025', '7 rue DEC-018', 70000, 6000,
                   40.0, 'Loué', 0)""",
        (ID_BIEN_2025,))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, 'DEC018 Testeur', ?, '2025-01-01', '', 'Actif',
                   70000, 6000, 70000, 70000, 0, 6000)""",
        (ID_LOCATAIRE_2025, ID_BIEN_2025))
    conn.commit()
    conn.close()

    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE_2025,
        'annee': '2025',
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
    }, follow_redirects=True)
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)
    assert "DEC-018" not in corps, (
        "une référence de décision interne au projet ne doit jamais "
        "apparaître dans un message destiné au bailleur."
    )
    assert "01/01/2026" in corps and "charges appelées" in corps, (
        "l'avertissement doit porter un contenu ACTIONNABLE (la base ne "
        "couvre pas cet exercice, donc le calcul automatique ne trouve "
        "rien) -- pas seulement une confirmation tautologique."
    )

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT annee FROM regularisations_charges WHERE id_locataire=?",
        (ID_LOCATAIRE_2025,)
    ).fetchone()
    conn.close()
    assert row is not None and row[0] == 2025, (
        "une année 2025, saisie normalement, doit être ENREGISTRÉE."
    )

ID_LOCATAIRE_1800 = "LOC-ROUVRIR-ANNEE-ABSURDE"
ID_BIEN_1800 = "BIEN-ROUVRIR-ANNEE-ABSURDE"
POSTE_CONSERVE = "Ascenseur Refus Annee"

def test_verrou14_une_annee_1800_est_refusee_et_la_saisie_est_conservee(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-ROUVRIR-1800', 'SCI Rouvrir Annee Absurde', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, 'SOC-ROUVRIR-1800', '8 rue Année Absurde', 70000, 6000,
                   40.0, 'Loué', 0)""",
        (ID_BIEN_1800,))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, 'Annee Absurde Testeur', ?, '2029-01-01', '', 'Actif',
                   70000, 6000, 70000, 70000, 0, 6000)""",
        (ID_LOCATAIRE_1800, ID_BIEN_1800))
    conn.commit()
    conn.close()

    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE_1800,
        'annee': '1800',
        'statut': 'Régularisé',
        'notes': 'Notes qui ne doivent pas se perdre',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
        'ventilation_geree': '1',
        'ligne_poste': ['ascenseur'],
        'ligne_libelle': ['Ascenseur'],
        'ligne_parent': [''],
        'ligne_recuperable': ['1'],
        'ligne_montant_total_syndic': ['200.00'],
        'ligne_quote_part': ['90.00'],
        'ligne_notes': [POSTE_CONSERVE],
    })
    assert resp.status_code == 200, (
        "le refus doit RÉAFFICHER le formulaire (200), pas rediriger."
    )
    corps = resp.get_data(as_text=True)
    assert _valeur_textarea(corps, 'notes') == 'Notes qui ne doivent pas se perdre', (
        "les notes saisies sont perdues par le refus."
    )
    assert _option_selectionnee(corps, 'statut') == 'Régularisé', (
        "le statut saisi est perdu par le refus."
    )
    assert POSTE_CONSERVE in corps, (
        "la ventilation saisie est perdue par le refus."
    )

    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=?",
        (ID_LOCATAIRE_1800,)
    ).fetchone()[0]
    conn.close()
    assert n == 0, "une année 1800 doit rester refusée : rien ne doit être écrit."

def test_verrou15_le_get_ne_coche_aucune_case_que_l_utilisateur_n_a_pas_cochee(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut)
           VALUES (?, ?, ?, 120000, 0, -120000, 'A régulariser')""",
        (ID_REG, ANNEE, ID_LOCATAIRE))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    bloc = re.search(r'<input\b[^>]*\bname="confirmer_zero"[^>]*>', html)
    assert bloc, "la case confirmer_zero a disparu du gabarit"
    assert 'checked' not in bloc.group(0), (
        f"la case « Confirmer 0 € » est cochée sans que l'utilisateur l'ait "
        f"demandé : {bloc.group(0)!r}"
    )

    assert 'name="confirmer_ecrasement"' not in html

def test_t2_id_gestionnaire_survit_a_laller_retour(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_regularisation_avec_gestionnaire(db_test)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_GEST}&annee={ANNEE_GEST}"
    ).get_data(as_text=True)
    assert _option_selectionnee(html, 'id_gestionnaire') == ID_GESTIONNAIRE

    data = {
        'ventilation_geree': _valeur_input(html, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(html, 'charges_pre_calculee'),
        'saisie_source_loc': _valeur_input(html, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html, 'id_gestionnaire_charge'),
        'id_locataire': _option_selectionnee(html, 'id_locataire'),
        'annee': _option_selectionnee(html, 'annee'),
        'statut': _option_selectionnee(html, 'statut'),
        'charges_appelees': _valeur_input(html, 'charges_appelees'),
        'charges_reelles': _valeur_input(html, 'charges_reelles'),
        'total_decompte_syndic': _valeur_input(html, 'total_decompte_syndic'),
        'id_syndic': _option_selectionnee(html, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html, 'id_gestionnaire'),
        'notes': _valeur_textarea(html, 'notes'),
        'confirmer_ecrasement': '1',
    }
    resp = app_test.post("/regularisation/ajouter", data=data, follow_redirects=True)
    assert resp.status_code == 200

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT id_gestionnaire FROM regularisations_charges WHERE id_reg=?",
        (ID_REG_GEST,)
    ).fetchone()
    conn.close()
    assert row is not None and row[0] == ID_GESTIONNAIRE, (
        f"id_gestionnaire={row[0] if row else None!r} après le renvoi, "
        f"attendu {ID_GESTIONNAIRE!r}."
    )

def test_t2_charges_reelles_sans_ventilation_survit_au_post(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_regularisation_sans_ventilation(db_test)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_SANS_VENT}"
        f"&annee={ANNEE_SANS_VENT}"
    ).get_data(as_text=True)
    assert _valeur_input(html, 'charges_reelles') == '450.0'

    data = {
        'ventilation_geree': _valeur_input(html, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(html, 'charges_pre_calculee'),
        'saisie_source_loc': _valeur_input(html, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html, 'id_gestionnaire_charge'),
        'id_locataire': _option_selectionnee(html, 'id_locataire'),
        'annee': _option_selectionnee(html, 'annee'),
        'statut': _option_selectionnee(html, 'statut'),
        'charges_appelees': _valeur_input(html, 'charges_appelees'),
        'charges_reelles': _valeur_input(html, 'charges_reelles'),
        'total_decompte_syndic': _valeur_input(html, 'total_decompte_syndic'),
        'id_syndic': _option_selectionnee(html, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html, 'id_gestionnaire'),
        'notes': _valeur_textarea(html, 'notes'),
        'confirmer_ecrasement': '1',
    }
    resp = app_test.post("/regularisation/ajouter", data=data, follow_redirects=True)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:1500]

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT charges_reelles FROM regularisations_charges WHERE id_reg=?",
        (ID_REG_SANS_VENT,)
    ).fetchone()
    conn.close()
    assert row is not None and row[0] == CHARGES_REELLES_GLOBAL_CENTS, (
        f"charges_reelles={row[0] if row else None!r} après le renvoi, "
        f"attendu {CHARGES_REELLES_GLOBAL_CENTS!r} (450,00 €)."
    )

def test_verrou12b_le_repli_annee_fonctionne_quand_la_liste_n_est_pas_vide(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    ANNEE_ABSENTE = "2031"

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE_ABSENTE}"
    ).get_data(as_text=True)

    assert _option_selectionnee(html, 'annee') == ANNEE_ABSENTE
    assert f'<option value="{ANNEE_ABSENTE}" selected>' in html
    assert f'<option value="{ANNEE}"' in html, (
        "l'année réellement disponible (2028) doit rester proposée à côté du "
        "repli -- la liste n'est pas vide."
    )

def _seed_flux_annee_supplementaire(db_path, annee):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    for mois in range(1, 13):
        conn.execute(
            """INSERT OR IGNORE INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement)
               VALUES (?, ?, ?, 70000, 10000, 80000, 80000, 'Soldé')""",
            (f"TX-A9-{annee}-{mois:02d}", f"{annee}-{mois:02d}", ID_LOCATAIRE))
    conn.commit()
    conn.close()

def test_a9_le_select_annee_selectionne_la_bonne_option_pas_la_premiere(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_flux_annee_supplementaire(db_test, ANNEE + 1)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    assert _option_selectionnee(html, 'annee') == str(ANNEE), (
        f"le navigateur posterait {_option_selectionnee(html, 'annee')!r} au "
        f"lieu de {str(ANNEE)!r} -- la sélection a dérivé vers la PREMIÈRE "
        "option (2029) au lieu de l'option demandée (2028)."
    )

def test_v7_annee_deja_listee_n_est_pas_dupliquee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_flux_annee_supplementaire(db_test, ANNEE + 1)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    m = re.search(r'<select\b[^>]*\bname="annee"[^>]*>(.*?)</select>', html, re.S)
    assert m, 'aucun <select name="annee"> trouvé'
    occurrences = re.findall(r'<option value="%s"' % re.escape(str(ANNEE)), m.group(1))
    assert len(occurrences) == 1, (
        f"{len(occurrences)} occurrence(s) de l'option {ANNEE} -- une année "
        "déjà listée ne doit JAMAIS être dupliquée par le repli."
    )

ID_SYNDIC_LEURRE = "SYN-ROUVRIR-LEURRE"

def test_verrou8a_bis_id_syndic_selectionne_parmi_plusieurs_candidats(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO syndics (id_syndic, nom, statut, date_creation)
           VALUES (?, 'Syndic Leurre (ne doit pas etre choisi)', 'Actif', ?)""",
        (ID_SYNDIC_LEURRE, f"{ANNEE}-06-01T00:00:00"))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)
    assert _option_selectionnee(html, 'id_syndic') == ID_SYNDIC, (
        "avec deux syndics candidats, ce n'est pas le BON qui est présélectionné."
    )

ID_GESTIONNAIRE_LEURRE = "GES-ROUVRIR-LEURRE"

def test_verrou8b_bis_id_gestionnaire_selectionne_parmi_plusieurs_candidats(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_regularisation_avec_gestionnaire(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO gestionnaires (id_gestionnaire, nom, statut, date_creation)
           VALUES (?, 'Gestionnaire Leurre (ne doit pas etre choisi)', 'Actif', ?)""",
        (ID_GESTIONNAIRE_LEURRE, f"{ANNEE_GEST}-06-01T00:00:00"))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_GEST}&annee={ANNEE_GEST}"
    ).get_data(as_text=True)
    assert _option_selectionnee(html, 'id_gestionnaire') == ID_GESTIONNAIRE, (
        "avec deux gestionnaires candidats, ce n'est pas le BON qui est présélectionné."
    )

def test_t3_lien_modifier_dans_liste_ouvre_le_formulaire_prerempli(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)

    liste_html = app_test.get(f'/regularisation?annee={ANNEE}').get_data(as_text=True)
    assert f'name="locataire" value="{ID_LOCATAIRE}"' not in liste_html
    lien_attendu_echappe = (
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&amp;annee={ANNEE}")
    lien_attendu_brut = (
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}")
    assert lien_attendu_echappe in liste_html or lien_attendu_brut in liste_html, (
        "le tableau des régularisations saisies n'offre pas de lien de "
        "réouverture (D1) vers ce dossier."
    )

    form_html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)
    assert _valeur_input(form_html, 'total_decompte_syndic') == '5000.0', (
        "le lien de la liste n'aboutit pas à un formulaire correctement "
        "prérempli (D1/D2)."
    )

def test_t3_ecran_doublon_nomme_ce_qui_sera_remplace_et_offre_un_lien(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)

    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '999.00',
        'charges_reelles': '888.00',

    })
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)
    blocs = re.findall(
        r'<div class="alert alert-(\w+) alert-dismissible[^"]*"[^>]*>(.*?)</div>',
        corps, re.S)
    bloc_doublon = [msg for cat, msg in blocs if "existe déjà pour ce locataire" in msg]
    assert bloc_doublon, "aucun bandeau flash ne porte l'avertissement de doublon."
    message = bloc_doublon[0]
    assert "décompte syndic" in message, (
        "le MESSAGE DE REFUS (pas la page) ne nomme pas le décompte.")
    assert "ventilation" in message, (
        "le MESSAGE DE REFUS (pas la page) ne nomme pas la ventilation.")

    assert "les dates" in message, (
        "le MESSAGE DE REFUS ne nomme pas les dates.")
    assert "les notes" in message, (
        "le MESSAGE DE REFUS ne nomme pas les notes -- la quatrième partie "
        "n'était couverte par aucune assertion avant ce lot.")
    from bs4 import BeautifulSoup
    bloc_confirmation = BeautifulSoup(corps, 'html.parser').select_one('[data-carte-confirmation]')
    assert bloc_confirmation is not None
    liens = bloc_confirmation.select('a[href]')
    assert len(liens) == 1, "La confirmation doit offrir un unique lien de consultation."
    lien = liens[0]
    assert lien['href'] == f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    assert lien.get('target') == '_blank', "Consulter ne doit pas quitter la saisie."
    assert 'noopener' in lien.get('rel', []), "Le nouvel onglet ne doit pas contrôler la saisie."
    assert "Consulter la régularisation existante" in lien.get_text()
    assert '<a ' not in message, "Le message doit rester textuel, le lien est dans la confirmation."

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT charges_appelees FROM regularisations_charges WHERE id_reg=?", (ID_REG,)
    ).fetchone()
    conn.close()
    assert row[0] == CHARGES_APPELEES_CENTS, (
        "l'écran de doublon (sans confirmation) a modifié la base."
    )

def test_t4_changer_l_annee_ne_fabrique_pas_une_regularisation_contaminee(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)
    ligne = _extraire_ligne_ventilation(html)

    ANNEE_NEUVE = ANNEE + 1

    data = {
        'ventilation_geree': _valeur_input(html, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(html, 'charges_pre_calculee'),
        'saisie_source_loc': _valeur_input(html, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html, 'id_gestionnaire_charge'),
        'id_locataire': _option_selectionnee(html, 'id_locataire'),

        'annee': str(ANNEE_NEUVE),
        'statut': _option_selectionnee(html, 'statut'),
        'charges_appelees': _valeur_input(html, 'charges_appelees'),
        'charges_reelles': _valeur_input(html, 'charges_reelles'),
        'date_envoi_decompte': _valeur_input(html, 'date_envoi_decompte'),
        'date_reg': _valeur_input(html, 'date_reg'),
        'total_decompte_syndic': _valeur_input(html, 'total_decompte_syndic'),
        'id_syndic': _option_selectionnee(html, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html, 'id_gestionnaire'),
        'notes': _valeur_textarea(html, 'notes'),
    }
    for cle, valeur in ligne.items():
        data[cle] = [valeur]

    resp = app_test.post("/regularisation/ajouter", data=data, follow_redirects=True)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:1500]
    corps = resp.get_data(as_text=True)
    assert "diffère de ce qui avait été rechargé" in corps, (
        "aucun avertissement n'informe le bailleur de la neutralisation."
    )

    assert "entièrement vide" in corps, (
        "T5 : aucun avertissement de fiche vide -- l'écran devrait refuser "
        "d'écrire une régularisation totalement vide sans confirmation."
    )
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    neuve_avant_confirmation = conn.execute(
        "SELECT * FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE_NEUVE}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()
    assert neuve_avant_confirmation is None, (
        "T5 : une régularisation vide a été créée SANS confirmation -- le "
        "fantôme masquerait ce locataire dans « Locataires sans "
        "régularisation »."
    )

    data['confirmer_fiche_vide'] = '1'
    resp2 = app_test.post("/regularisation/ajouter", data=data, follow_redirects=True)
    assert resp2.status_code == 200, resp2.get_data(as_text=True)[:1500]

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    neuve = conn.execute(
        "SELECT * FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE_NEUVE}-{ID_LOCATAIRE}",)
    ).fetchone()
    nb_lignes_neuve = conn.execute(
        "SELECT COUNT(*) FROM regularisation_lignes WHERE id_reg=?",
        (f"REG-{ANNEE_NEUVE}-{ID_LOCATAIRE}",)
    ).fetchone()[0]
    ancienne = conn.execute(
        "SELECT * FROM regularisations_charges WHERE id_reg=?", (ID_REG,)
    ).fetchone()
    nb_lignes_ancienne = conn.execute(
        "SELECT COUNT(*) FROM regularisation_lignes WHERE id_reg=?", (ID_REG,)
    ).fetchone()[0]
    conn.close()

    assert neuve is not None, "la régularisation 2029 n'a pas été créée après confirmation."
    assert neuve['notes'] == '', f"notes contaminées : {neuve['notes']!r}"
    assert neuve['statut'] == 'A régulariser', f"statut contaminé : {neuve['statut']!r}"
    assert neuve['date_reg'] == '', f"date_reg contaminée : {neuve['date_reg']!r}"
    assert neuve['date_envoi_decompte'] == '', (
        f"date_envoi_decompte contaminée : {neuve['date_envoi_decompte']!r}")
    assert neuve['total_decompte_syndic'] == 0, (
        f"total_decompte_syndic contaminé : {neuve['total_decompte_syndic']!r}")

    assert neuve['id_syndic'] == ID_SYNDIC, (
        f"id_syndic : {neuve['id_syndic']!r} -- le syndic du bien, identique "
        "d'un exercice à l'autre, doit être CONSERVÉ sur une bascule d'année.")
    assert neuve['charges_reelles'] == 0, (
        f"charges_reelles contaminée : {neuve['charges_reelles']!r}")
    assert nb_lignes_neuve == 0, (
        f"la ventilation de 2028 a contaminé 2029 ({nb_lignes_neuve} ligne(s))."
    )

    assert neuve['charges_appelees_modifiee_manuellement'] == 0, (
        f"charges_appelees_modifiee_manuellement={neuve['charges_appelees_modifiee_manuellement']!r} "
        "-- LA QUINZIÈME COLONNE : `charges_pre_calculee` n'a pas été "
        "réalignée sur le recalcul du NOUVEL exercice, un drapeau fantôme "
        "est posé sur un dossier où rien n'a été saisi à la main."
    )

    assert ancienne is not None
    assert ancienne['notes'] == NOTES
    assert ancienne['statut'] == STATUT
    assert ancienne['total_decompte_syndic'] == TOTAL_DECOMPTE_CENTS
    assert ancienne['id_syndic'] == ID_SYNDIC
    assert nb_lignes_ancienne == 1

def test_t1_saisie_neuve_apres_bascule_d_annee_est_conservee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    ANNEE_NEUVE = ANNEE + 1

    NOUVELLES_NOTES = "Notes NEUVES tapées après bascule d'année"
    NOUVEAU_DATE_ENVOI = f"{ANNEE_NEUVE}-01-15"
    NOUVEAU_DATE_REG = f"{ANNEE_NEUVE}-03-01"
    NOUVEAU_TOTAL_DECOMPTE = "750.00"
    NOUVELLES_CHARGES_REELLES = "812.34"

    data = {
        'ventilation_geree': _valeur_input(html, 'ventilation_geree'),

        'charges_pre_calculee': _valeur_input(html, 'charges_pre_calculee'),
        'saisie_source_loc': _valeur_input(html, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html, 'id_gestionnaire_charge'),
        'id_locataire': _option_selectionnee(html, 'id_locataire'),
        'annee': str(ANNEE_NEUVE),

        'statut': _option_selectionnee(html, 'statut'),
        'charges_appelees': _valeur_input(html, 'charges_appelees'),
        'id_syndic': _option_selectionnee(html, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html, 'id_gestionnaire'),

        'notes': NOUVELLES_NOTES,
        'date_envoi_decompte': NOUVEAU_DATE_ENVOI,
        'date_reg': NOUVEAU_DATE_REG,
        'total_decompte_syndic': NOUVEAU_TOTAL_DECOMPTE,
        'charges_reelles': NOUVELLES_CHARGES_REELLES,
    }

    resp = app_test.post("/regularisation/ajouter", data=data, follow_redirects=True)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:2000]
    corps = resp.get_data(as_text=True)

    assert "entièrement vide" not in corps, (
        "la saisie neuve a été confondue avec une fiche vide -- T5 a bloqué "
        "un enregistrement qui portait pourtant des valeurs neuves."
    )

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    neuve = conn.execute(
        "SELECT * FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE_NEUVE}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()

    assert neuve is not None, (
        "la régularisation 2029 n'a pas été créée -- un refus a probablement "
        "avalé la saisie neuve."
    )

    assert neuve['notes'] == NOUVELLES_NOTES, (
        f"notes neuves PERDUES : {neuve['notes']!r}, attendu {NOUVELLES_NOTES!r} "
        "-- la neutralisation a effacé une saisie que le bailleur venait de taper."
    )
    assert neuve['date_envoi_decompte'] == NOUVEAU_DATE_ENVOI, (
        f"date d'envoi neuve perdue : {neuve['date_envoi_decompte']!r}")
    assert neuve['date_reg'] == NOUVEAU_DATE_REG, (
        f"date de régularisation neuve perdue : {neuve['date_reg']!r}")
    assert neuve['total_decompte_syndic'] == 75000, (
        f"décompte syndic neuf perdu : {neuve['total_decompte_syndic']!r}, "
        "attendu 75000 (750,00 €) -- exactement l'exemple chiffré de la mission."
    )
    assert neuve['charges_reelles'] == 81234, (
        f"charges réelles neuves perdues : {neuve['charges_reelles']!r}, "
        "attendu 81234 (812,34 €) -- exactement l'exemple chiffré de la mission."
    )

    assert neuve['statut'] == 'A régulariser', (
        f"statut : {neuve['statut']!r} -- aurait dû être neutralisé (identique "
        "à la source, jamais retapé par ce test).")

    assert neuve['id_syndic'] == ID_SYNDIC, (
        f"id_syndic : {neuve['id_syndic']!r} -- attendu CONSERVÉ (même bien, "
        "mandat en cours).")
    assert neuve['charges_appelees'] == 0, (
        f"charges_appelees : {neuve['charges_appelees']!r} -- aurait dû être "
        "recalculée (2029 n'a aucun flux, donc 0), pas reconduite de 2028."
    )

ID_LOCATAIRE_T6 = "LOC-ROUVRIR-T6-SECOND"
ID_BIEN_T6 = "BIEN-ROUVRIR-T6-SECOND"

def _seed_second_locataire_t6(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-ROUVRIR-T6', 'SCI Rouvrir T6', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, 'SOC-ROUVRIR-T6', '6 rue du Second Locataire', 70000,
                   6000, 40.0, 'Loué', 0)""",
        (ID_BIEN_T6,))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, 'Second Locataire T6', ?, ?, '', 'Actif', 70000,
                   6000, 70000, 70000, 0, 6000)""",
        (ID_LOCATAIRE_T6, ID_BIEN_T6, f"{ANNEE}-01-01"))
    conn.commit()
    conn.close()

def test_t6_changer_le_locataire_seul_neutralise_aussi(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)
    _seed_second_locataire_t6(db_test)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)
    ligne = _extraire_ligne_ventilation(html)

    data = {
        'ventilation_geree': _valeur_input(html, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(html, 'charges_pre_calculee'),
        'saisie_source_loc': _valeur_input(html, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html, 'id_gestionnaire_charge'),

        'id_locataire': ID_LOCATAIRE_T6,
        'annee': str(ANNEE),
        'statut': _option_selectionnee(html, 'statut'),
        'charges_appelees': _valeur_input(html, 'charges_appelees'),

        'charges_reelles': '500.00',
        'date_envoi_decompte': _valeur_input(html, 'date_envoi_decompte'),
        'date_reg': _valeur_input(html, 'date_reg'),
        'total_decompte_syndic': _valeur_input(html, 'total_decompte_syndic'),
        'id_syndic': _option_selectionnee(html, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html, 'id_gestionnaire'),
        'notes': _valeur_textarea(html, 'notes'),
    }
    for cle, valeur in ligne.items():
        data[cle] = [valeur]

    resp = app_test.post("/regularisation/ajouter", data=data, follow_redirects=True)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:2000]
    corps = resp.get_data(as_text=True)
    assert "diffère de ce qui avait été rechargé" in corps, (
        "aucun avertissement n'informe le bailleur de la neutralisation "
        "(changement de LOCATAIRE seul)."
    )

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    seconde = conn.execute(
        "SELECT * FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE}-{ID_LOCATAIRE_T6}",)
    ).fetchone()
    nb_lignes_seconde = conn.execute(
        "SELECT COUNT(*) FROM regularisation_lignes WHERE id_reg=?",
        (f"REG-{ANNEE}-{ID_LOCATAIRE_T6}",)
    ).fetchone()[0]
    premiere = conn.execute(
        "SELECT * FROM regularisations_charges WHERE id_reg=?", (ID_REG,)
    ).fetchone()
    conn.close()

    assert seconde is not None, "la régularisation du second locataire n'a pas été créée."
    assert seconde['charges_reelles'] == 50000, (
        f"charges_reelles neuve perdue : {seconde['charges_reelles']!r}, attendu 50000.")
    assert seconde['notes'] == '', f"notes du PREMIER locataire contaminent le SECOND : {seconde['notes']!r}"
    assert seconde['statut'] == 'A régulariser', f"statut contaminé : {seconde['statut']!r}"
    assert seconde['date_reg'] == '', f"date_reg contaminée : {seconde['date_reg']!r}"
    assert seconde['total_decompte_syndic'] == 0, (
        f"total_decompte_syndic contaminé : {seconde['total_decompte_syndic']!r}")
    assert seconde['id_syndic'] is None, f"id_syndic contaminé : {seconde['id_syndic']!r}"
    assert nb_lignes_seconde == 0, (
        f"la ventilation du premier locataire a contaminé le second "
        f"({nb_lignes_seconde} ligne(s))."
    )

    assert premiere is not None
    assert premiere['notes'] == NOTES
    assert premiere['statut'] == STATUT
    assert premiere['id_syndic'] == ID_SYNDIC

ANNEE_GEST_NEUVE = ANNEE_GEST + 1

def test_t7_changer_l_annee_neutralise_aussi_le_gestionnaire(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_regularisation_avec_gestionnaire(db_test)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_GEST}&annee={ANNEE_GEST}"
    ).get_data(as_text=True)
    assert _option_selectionnee(html, 'id_gestionnaire') == ID_GESTIONNAIRE

    data = {
        'ventilation_geree': _valeur_input(html, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(html, 'charges_pre_calculee'),
        'saisie_source_loc': _valeur_input(html, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html, 'id_gestionnaire_charge'),
        'id_locataire': ID_LOCATAIRE_GEST,
        'annee': str(ANNEE_GEST_NEUVE),
        'statut': _option_selectionnee(html, 'statut'),
        'charges_appelees': _valeur_input(html, 'charges_appelees'),
        'charges_reelles': '400.00',
        'id_syndic': _option_selectionnee(html, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html, 'id_gestionnaire'),
        'notes': _valeur_textarea(html, 'notes'),
    }
    resp = app_test.post("/regularisation/ajouter", data=data, follow_redirects=True)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:2000]

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT id_gestionnaire, charges_reelles FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE_GEST_NEUVE}-{ID_LOCATAIRE_GEST}",)
    ).fetchone()
    conn.close()
    assert row is not None, "la régularisation 2030 n'a pas été créée."

    assert row[0] == ID_GESTIONNAIRE, (
        f"LA NEUVIÈME CLÉ : id_gestionnaire={row[0]!r} -- attendu CONSERVÉ "
        "(même bien, mandat en cours), exactement comme le syndic l'est."
    )
    assert row[1] == 40000, "la saisie neuve (charges_reelles) doit survivre."

def _construire_ligne_illisible():
    """Documentation retirée de la version publique."""
    return {
        'ligne_poste': 'ascenseur',
        'ligne_libelle': 'Ascenseur',
        'ligne_parent': '',
        'ligne_recuperable': '1',
        'ligne_montant_total_syndic': 'abc',
        'ligne_quote_part': '100',
        'ligne_notes': '',
    }

def test_t2_le_temoin_est_consomme_pas_de_refus_en_boucle(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)

    ANNEE_NEUVE = ANNEE + 1

    html0 = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    NOTES_TOUR1 = "Notes du premier envoi (refusé)"
    data1 = {
        'ventilation_geree': _valeur_input(html0, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(html0, 'charges_pre_calculee'),
        'saisie_source_loc': _valeur_input(html0, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html0, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html0, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html0, 'id_gestionnaire_charge'),
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE_NEUVE),
        'statut': _option_selectionnee(html0, 'statut'),
        'charges_appelees': _valeur_input(html0, 'charges_appelees'),
        'charges_reelles': '900.00',
        'id_syndic': _option_selectionnee(html0, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html0, 'id_gestionnaire'),
        'notes': NOTES_TOUR1,
    }
    for cle, valeur in _construire_ligne_illisible().items():
        data1[cle] = [valeur]

    resp1 = app_test.post("/regularisation/ajouter", data=data1, follow_redirects=True)
    assert resp1.status_code == 200
    corps1 = resp1.get_data(as_text=True)
    assert "inexploitable" in corps1, "le premier envoi doit être refusé (ventilation illisible)."

    temoin_loc_1 = _valeur_input(corps1, 'saisie_source_loc')
    temoin_annee_1 = _valeur_input(corps1, 'saisie_source_annee')
    assert temoin_loc_1 == ID_LOCATAIRE and temoin_annee_1 == str(ANNEE_NEUVE), (
        f"témoin non rebasé après le premier refus : loc={temoin_loc_1!r}, "
        f"annee={temoin_annee_1!r} -- attendu ({ID_LOCATAIRE!r}, "
        f"{str(ANNEE_NEUVE)!r}). Si l'ANCIEN témoin (2028) survit, le "
        "PROCHAIN envoi sera encore vu comme un changement de couple et "
        "re-neutralisera la ressaisie -- la boucle infinie mesurée par la mission."
    )

    assert _valeur_textarea(corps1, 'notes') == NOTES_TOUR1

    NOTES_TOUR2 = "Notes du DEUXIEME envoi -- ne doivent plus être effacées"
    data2 = dict(data1)
    data2['saisie_source_loc'] = temoin_loc_1
    data2['saisie_source_annee'] = temoin_annee_1
    data2['charges_pre_calculee'] = _valeur_input(corps1, 'charges_pre_calculee')
    data2['charges_appelees'] = _valeur_input(corps1, 'charges_appelees')
    data2['notes'] = NOTES_TOUR2
    data2['date_reg'] = f"{ANNEE_NEUVE}-03-01"

    resp2 = app_test.post("/regularisation/ajouter", data=data2, follow_redirects=True)
    assert resp2.status_code == 200
    corps2 = resp2.get_data(as_text=True)
    assert "inexploitable" in corps2, "le deuxième envoi doit être refusé aussi (ventilation encore illisible)."
    assert "diffère de ce qui avait été rechargé" not in corps2, (
        "le deuxième envoi a été traité comme un NOUVEAU changement de couple "
        "-- le témoin n'a pas été consommé (T2), boucle infinie."
    )
    assert _valeur_textarea(corps2, 'notes') == NOTES_TOUR2, (
        f"notes du deuxième envoi PERDUES : {_valeur_textarea(corps2, 'notes')!r} -- "
        "la re-neutralisation a de nouveau effacé la ressaisie : boucle infinie."
    )
    temoin_loc_2 = _valeur_input(corps2, 'saisie_source_loc')
    temoin_annee_2 = _valeur_input(corps2, 'saisie_source_annee')
    assert (temoin_loc_2, temoin_annee_2) == (temoin_loc_1, temoin_annee_1), (
        "le témoin dérive d'un tour à l'autre au lieu de rester stable une "
        "fois consommé."
    )

    data3 = dict(data2)
    data3['ligne_montant_total_syndic'] = ['150.00']
    data3['ligne_quote_part'] = ['150.00']
    data3.pop('charges_reelles', None)
    resp3 = app_test.post("/regularisation/ajouter", data=data3, follow_redirects=True)
    assert resp3.status_code == 200, resp3.get_data(as_text=True)[:2000]

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT * FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE_NEUVE}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()
    assert row is not None, "le troisième envoi (ventilation corrigée) aurait dû réussir."
    assert row['notes'] == NOTES_TOUR2, (
        f"notes finales en base : {row['notes']!r}, attendu {NOTES_TOUR2!r} -- "
        "les notes du deuxième envoi (les dernières valides) doivent survivre."
    )

ID_LOCATAIRE_SYNDIC_CLOS = "LOC-ROUVRIR-SYNDIC-CLOS"
ID_BIEN_SYNDIC_CLOS = "BIEN-ROUVRIR-SYNDIC-CLOS"
ID_SYNDIC_CLOS = "SYN-ROUVRIR-CLOS"
ANNEE_SYNDIC_CLOS = 2029
ID_REG_SYNDIC_CLOS = f"REG-{ANNEE_SYNDIC_CLOS}-{ID_LOCATAIRE_SYNDIC_CLOS}"

def _seed_regularisation_syndic_mandat_clos(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-ROUVRIR-SC', 'SCI Rouvrir Syndic Clos', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, 'SOC-ROUVRIR-SC', '9 rue du Mandat Clos', 70000, 6000,
                   40.0, 'Loué', 0)""",
        (ID_BIEN_SYNDIC_CLOS,))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, 'Syndic Clos Testeur', ?, '2029-01-01', '', 'Actif',
                   70000, 6000, 70000, 70000, 0, 6000)""",
        (ID_LOCATAIRE_SYNDIC_CLOS, ID_BIEN_SYNDIC_CLOS))
    conn.execute(
        """INSERT OR IGNORE INTO syndics (id_syndic, nom, statut, date_creation)
           VALUES (?, 'Syndic Au Mandat Clos', 'Actif', ?)""",
        (ID_SYNDIC_CLOS, f"{ANNEE_SYNDIC_CLOS}-01-01T00:00:00"))
    conn.execute(
        """INSERT OR IGNORE INTO bien_syndics (id_bien, id_syndic, date_debut, date_fin)
           VALUES (?, ?, '2029-01-01', '2029-06-30')""",
        (ID_BIEN_SYNDIC_CLOS, ID_SYNDIC_CLOS))
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, id_syndic)
           VALUES (?, ?, ?, 100000, 90000, -10000, 'A régulariser', ?)""",
        (ID_REG_SYNDIC_CLOS, ANNEE_SYNDIC_CLOS, ID_LOCATAIRE_SYNDIC_CLOS, ID_SYNDIC_CLOS))
    conn.commit()
    conn.close()

def test_t5_syndic_au_mandat_clos_reste_reenregistrable_sans_forcage(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_regularisation_syndic_mandat_clos(db_test)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_SYNDIC_CLOS}"
        f"&annee={ANNEE_SYNDIC_CLOS}"
    ).get_data(as_text=True)
    assert _option_selectionnee(html, 'id_syndic') == ID_SYNDIC_CLOS

    data = {
        'ventilation_geree': _valeur_input(html, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(html, 'charges_pre_calculee'),
        'saisie_source_loc': _valeur_input(html, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html, 'id_gestionnaire_charge'),
        'id_locataire': _option_selectionnee(html, 'id_locataire'),
        'annee': _option_selectionnee(html, 'annee'),
        'statut': _option_selectionnee(html, 'statut'),
        'charges_appelees': _valeur_input(html, 'charges_appelees'),
        'charges_reelles': _valeur_input(html, 'charges_reelles'),
        'total_decompte_syndic': _valeur_input(html, 'total_decompte_syndic'),
        'id_syndic': _option_selectionnee(html, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html, 'id_gestionnaire'),
        'notes': _valeur_textarea(html, 'notes'),
        'confirmer_ecrasement': '1',
    }
    resp = app_test.post("/regularisation/ajouter", data=data, follow_redirects=True)
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)
    assert "pas rattaché au bien" not in corps, (
        "le syndic HISTORIQUE (inchangé) déclenche encore la garde de "
        "rattachement -- aucun forçage n'est offert : refus non levable."
    )

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT id_syndic FROM regularisations_charges WHERE id_reg=?",
        (ID_REG_SYNDIC_CLOS,)
    ).fetchone()
    conn.close()
    assert row is not None and row[0] == ID_SYNDIC_CLOS, (
        "le syndic historique n'a pas été conservé au ré-enregistrement."
    )

def test_t5_nouveau_syndic_non_rattache_reste_refuse(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO syndics (id_syndic, nom, statut, date_creation)
           VALUES ('SYN-ROUVRIR-JAMAIS-RATTACHE', 'Syndic Jamais Rattaché', 'Actif', ?)""",
        (f"{ANNEE}-01-01T00:00:00",))
    conn.commit()
    conn.close()

    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
        'id_syndic': 'SYN-ROUVRIR-JAMAIS-RATTACHE',

    })
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)
    assert "pas rattaché au bien" in corps, (
        "un syndic NOUVELLEMENT choisi et non rattaché doit rester refusé."
    )
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=?",
        (ID_LOCATAIRE,)
    ).fetchone()[0]
    conn.close()
    assert n == 0, "rien ne doit être enregistré sur ce refus."

def test_t3_temoin_falsifie_egal_au_syndic_poste_ne_saute_pas_la_garde(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO syndics (id_syndic, nom, statut, date_creation)
           VALUES ('SYN-ROUVRIR-JAMAIS-RATTACHE', 'Syndic Jamais Rattaché', 'Actif', ?)""",
        (f"{ANNEE}-01-01T00:00:00",))
    conn.commit()
    conn.close()

    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
        'id_syndic': 'SYN-ROUVRIR-JAMAIS-RATTACHE',

        'id_syndic_charge': 'SYN-ROUVRIR-JAMAIS-RATTACHE',
    })
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)
    assert "pas rattaché au bien" in corps, (
        "le témoin falsifié a désarmé la garde de rattachement -- un syndic "
        "jamais rattaché à aucun bien a été accepté."
    )
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=?",
        (ID_LOCATAIRE,)
    ).fetchone()[0]
    conn.close()
    assert n == 0, "rien ne doit être enregistré sur ce refus, témoin falsifié ou pas."

def test_t4_temoins_absents_et_champs_deja_remplis_avertit_sans_refuser(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)

    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
        'notes': 'Notes déjà là sans rechargement -- suspect',

    }, follow_redirects=True)
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)

    assert "Aucune régularisation" in corps and "rechargée pour ce locataire" in corps, (
        "T4 : aucun avertissement pour des champs déjà remplis sans aucun "
        "témoin de rechargement."
    )

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT notes FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()
    assert row is not None, (
        "T4 est un AVERTISSEMENT, pas un refus : l'enregistrement aurait dû réussir."
    )
    assert row[0] == 'Notes déjà là sans rechargement -- suspect'

ID_LOCATAIRE_GEST_CLOS = "LOC-ROUVRIR-GEST-CLOS"
ID_BIEN_GEST_CLOS = "BIEN-ROUVRIR-GEST-CLOS"
ID_GESTIONNAIRE_CLOS = "GES-ROUVRIR-CLOS"
ANNEE_GEST_CLOS = 2029
ID_REG_GEST_CLOS = f"REG-{ANNEE_GEST_CLOS}-{ID_LOCATAIRE_GEST_CLOS}"

def test_t5_gestionnaire_au_mandat_clos_reste_reenregistrable_symetrie(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-ROUVRIR-GC', 'SCI Rouvrir Gest Clos', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, 'SOC-ROUVRIR-GC', '10 rue du Mandat Clos', 70000, 6000,
                   40.0, 'Loué', 0)""",
        (ID_BIEN_GEST_CLOS,))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, 'Gest Clos Testeur', ?, '2029-01-01', '', 'Actif',
                   70000, 6000, 70000, 70000, 0, 6000)""",
        (ID_LOCATAIRE_GEST_CLOS, ID_BIEN_GEST_CLOS))
    conn.execute(
        """INSERT OR IGNORE INTO gestionnaires (id_gestionnaire, nom, statut, date_creation)
           VALUES (?, 'Gestionnaire Au Mandat Clos', 'Actif', ?)""",
        (ID_GESTIONNAIRE_CLOS, f"{ANNEE_GEST_CLOS}-01-01T00:00:00"))
    conn.execute(
        """INSERT OR IGNORE INTO bien_gestionnaires
               (id_bien, id_gestionnaire, date_debut_mandat, date_fin_mandat)
           VALUES (?, ?, '2029-01-01', '2029-06-30')""",
        (ID_BIEN_GEST_CLOS, ID_GESTIONNAIRE_CLOS))
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, id_gestionnaire)
           VALUES (?, ?, ?, 100000, 90000, -10000, 'A régulariser', ?)""",
        (ID_REG_GEST_CLOS, ANNEE_GEST_CLOS, ID_LOCATAIRE_GEST_CLOS, ID_GESTIONNAIRE_CLOS))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_GEST_CLOS}"
        f"&annee={ANNEE_GEST_CLOS}"
    ).get_data(as_text=True)
    assert _option_selectionnee(html, 'id_gestionnaire') == ID_GESTIONNAIRE_CLOS

    data = {
        'ventilation_geree': _valeur_input(html, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(html, 'charges_pre_calculee'),
        'saisie_source_loc': _valeur_input(html, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html, 'id_gestionnaire_charge'),
        'id_locataire': _option_selectionnee(html, 'id_locataire'),
        'annee': _option_selectionnee(html, 'annee'),
        'statut': _option_selectionnee(html, 'statut'),
        'charges_appelees': _valeur_input(html, 'charges_appelees'),
        'charges_reelles': _valeur_input(html, 'charges_reelles'),
        'total_decompte_syndic': _valeur_input(html, 'total_decompte_syndic'),
        'id_syndic': _option_selectionnee(html, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html, 'id_gestionnaire'),
        'notes': _valeur_textarea(html, 'notes'),
        'confirmer_ecrasement': '1',
    }
    resp = app_test.post("/regularisation/ajouter", data=data, follow_redirects=True)
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)
    assert "pas rattaché au bien" not in corps, (
        "le gestionnaire HISTORIQUE (inchangé) déclenche encore la garde -- "
        "la symétrie syndic/gestionnaire n'est PAS tenue."
    )
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT id_gestionnaire FROM regularisations_charges WHERE id_reg=?",
        (ID_REG_GEST_CLOS,)
    ).fetchone()
    conn.close()
    assert row is not None and row[0] == ID_GESTIONNAIRE_CLOS

def test_t9_nouveau_gestionnaire_non_rattache_reste_refuse(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO gestionnaires (id_gestionnaire, nom, statut, date_creation)
           VALUES ('GES-ROUVRIR-JAMAIS-RATTACHE', 'Gestionnaire Jamais Rattaché', 'Actif', ?)""",
        (f"{ANNEE}-01-01T00:00:00",))
    conn.commit()
    conn.close()

    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
        'id_gestionnaire': 'GES-ROUVRIR-JAMAIS-RATTACHE',

    })
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)
    assert "pas rattaché au bien" in corps, (
        "un gestionnaire NOUVELLEMENT choisi et non rattaché doit rester refusé."
    )

    assert "le gestionnaire sélectionné" in corps, (
        "le message ne nomme pas spécifiquement le GESTIONNAIRE -- "
        "indiscernable du refus syndic (T12)."
    )
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=?",
        (ID_LOCATAIRE,)
    ).fetchone()[0]
    conn.close()
    assert n == 0, "rien ne doit être enregistré sur ce refus."

def _categorie_alerte(html, fragment):
    """Documentation retirée de la version publique."""
    blocs = re.findall(
        r'<div class="alert alert-(\w+) alert-dismissible[^"]*"[^>]*>(.*?)</div>',
        html, re.S)
    for cat, msg in blocs:
        if fragment in msg:
            return cat
    return None

def test_t12_refus_forfait_categorise_et_nomme(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        "UPDATE locataires SET type_charges='Forfait' WHERE id_locataire=?",
        (ID_LOCATAIRE,))
    conn.commit()
    conn.close()

    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
    })
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)
    assert "est au forfait de charges" in corps
    assert _categorie_alerte(corps, "est au forfait de charges") == "danger", (
        "le refus forfait doit être catégorisé 'danger', pas noyé sous une "
        "autre catégorie."
    )
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=?",
        (ID_LOCATAIRE,)
    ).fetchone()[0]
    conn.close()
    assert n == 0

def test_t12_refus_forfait_contractuel_commercial_categorise_et_nomme(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        "UPDATE locataires SET mode_charges_commercial='forfait_contractuel' "
        "WHERE id_locataire=?", (ID_LOCATAIRE,))
    conn.commit()
    conn.close()

    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
    })
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)
    assert "forfaitaires et ne peuvent pas" in corps
    assert _categorie_alerte(corps, "forfaitaires et ne peuvent pas") == "danger"
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=?",
        (ID_LOCATAIRE,)
    ).fetchone()[0]
    conn.close()
    assert n == 0

def test_t12_refus_syndic_et_gestionnaire_simultanes_categorise_et_nomme(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO syndics (id_syndic, nom, statut, date_creation)
           VALUES ('SYN-ROUVRIR-T12', 'Syndic T12', 'Actif', ?)""",
        (f"{ANNEE}-01-01T00:00:00",))
    conn.execute(
        """INSERT INTO gestionnaires (id_gestionnaire, nom, statut, date_creation)
           VALUES ('GES-ROUVRIR-T12', 'Gestionnaire T12', 'Actif', ?)""",
        (f"{ANNEE}-01-01T00:00:00",))
    conn.commit()
    conn.close()

    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
        'id_syndic': 'SYN-ROUVRIR-T12',
        'id_gestionnaire': 'GES-ROUVRIR-T12',
    })
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)

    assert "un syndic OU à un gestionnaire" in corps
    assert _categorie_alerte(corps, "un syndic OU à un gestionnaire") == "danger"
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=?",
        (ID_LOCATAIRE,)
    ).fetchone()[0]
    conn.close()
    assert n == 0

def test_t12_refus_charges_reelles_inexploitable_categorise_et_nomme(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': 'mille',
    })
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)
    assert "montant des charges réelles est inexploitable" in corps
    assert _categorie_alerte(corps, "montant des charges réelles est inexploitable") == "danger"
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=?",
        (ID_LOCATAIRE,)
    ).fetchone()[0]
    conn.close()
    assert n == 0

def _valeur_ecart_affiche(html):
    m = re.search(r'<input\b[^>]*\bid="ecart_affiche"[^>]*>', html)
    assert m, "champ #ecart_affiche introuvable"
    v = re.search(r'\bvalue="([^"]*)"', m.group(0))
    return v.group(1) if v else None

def test_t6_ecart_affiche_est_correct_au_get_sans_ventilation_rejouee(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    valeur = _valeur_ecart_affiche(html)
    assert valeur == '-900.0', (
        f"écart affiché={valeur!r}, attendu '-900.0' (300 réelles - 1200 "
        f"appelées). '-1200.0' (= -charges_pre, ignorant charges_reelles) "
        f"signale la régression T6."
    )

def test_t6_ecart_affiche_correct_sur_reaffichage_de_refus(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': '1800',
        'statut': 'A régulariser',
        'charges_appelees': '1200.00',
        'charges_reelles': '1500.00',
    })
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)
    valeur = _valeur_ecart_affiche(corps)
    assert valeur == '300.0', (
        f"écart affiché sur refus={valeur!r}, attendu '300.0' (1500-1200)."
    )

def test_t7_refus_charges_appelees_illisible_ne_l_efface_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': 'mille',
        'charges_reelles': '90.00',
    })
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)
    assert "inexploitable" in corps
    valeur = _valeur_input(corps, 'charges_appelees')
    assert valeur == 'mille', (
        f"le champ charges_appelees a été effacé par le refus : {valeur!r}, "
        f"attendu 'mille' (la saisie fautive telle quelle)."
    )
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=?",
        (ID_LOCATAIRE,)
    ).fetchone()[0]
    conn.close()
    assert n == 0, "rien ne doit être écrit sur ce refus."

def test_t8_echec_ecriture_reaffiche_la_saisie_en_cours(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    import routes.locatif.regularisations as mod

    original_execute = mod.execute

    def _execute_qui_echoue(query, params=()):
        if 'regularisations_charges' in query and (
                'INSERT INTO' in query or 'UPDATE' in query):
            raise sqlite3.IntegrityError("forcé pour le test T8")
        return original_execute(query, params)

    monkeypatch.setattr(mod, 'execute', _execute_qui_echoue)

    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'Régularisé',
        'notes': "Notes TEMOIN T8 qui ne doivent pas se perdre en cas d echec ecriture",
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
    })
    assert resp.status_code == 200, (
        f"un échec d'écriture doit réafficher (200), pas rediriger : "
        f"{resp.status_code}"
    )
    corps = resp.get_data(as_text=True)
    assert _valeur_textarea(corps, 'notes') == (
        "Notes TEMOIN T8 qui ne doivent pas se perdre en cas d echec ecriture"), (
        "les notes postées sont perdues par l'échec d'écriture."
    )
    assert _option_selectionnee(corps, 'statut') == 'Régularisé', (
        "le statut posté est perdu par l'échec d'écriture."
    )
    assert _option_selectionnee(corps, 'id_locataire') == ID_LOCATAIRE, (
        "le locataire posté est perdu par l'échec d'écriture."
    )

def test_annee_2026_pile_aucun_avertissement(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': '2026',
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
    }, follow_redirects=True)
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)
    assert "cette base ne conserve des flux" not in corps, (
        "l'avertissement d'exercice antérieur apparaît sur annee=2026 PILE."
    )
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=? AND annee=2026",
        (ID_LOCATAIRE,)
    ).fetchone()[0]
    conn.close()
    assert n == 1

def test_annee_1900_pile_est_acceptee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': '1900',
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
    }, follow_redirects=True)
    assert resp.status_code == 200
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=? AND annee=1900",
        (ID_LOCATAIRE,)
    ).fetchone()[0]
    conn.close()
    assert n == 1, "1900 (bord bas inclusif) doit être ACCEPTÉE."

def test_annee_2200_pile_est_acceptee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': '2200',
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
    }, follow_redirects=True)
    assert resp.status_code == 200
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=? AND annee=2200",
        (ID_LOCATAIRE,)
    ).fetchone()[0]
    conn.close()
    assert n == 1, "2200 (bord haut inclusif) doit être ACCEPTÉE."

def test_annee_2201_juste_hors_borne_est_refusee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': '2201',
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
    })
    assert resp.status_code == 200
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=? AND annee=2201",
        (ID_LOCATAIRE,)
    ).fetchone()[0]
    conn.close()
    assert n == 0, "2201 (juste hors borne haute) doit rester REFUSÉE."

def test_annee_99999_borne_haute_toujours_active(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': '99999',
        'statut': 'A régulariser',
        'charges_appelees': '10.00',
        'charges_reelles': '10.00',
    })
    assert resp.status_code == 200
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE annee=99999"
    ).fetchone()[0]
    conn.close()
    assert n == 0, "annee=99999 doit rester refusée : la borne haute est active."

def test_annee_illisible_est_refusee_pas_substituee_silencieusement(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': 'vingt-vingt-huit',
        'statut': 'A régulariser',
        'charges_appelees': '10.00',
        'charges_reelles': '10.00',
    })
    assert resp.status_code == 200
    corps = resp.get_data(as_text=True)
    assert "hors des limites acceptées" in corps
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=?",
        (ID_LOCATAIRE,)
    ).fetchone()[0]
    conn.close()
    assert n == 0

def test_refus_annee_absurde_est_categorise_danger_pas_masque(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': '1800',
        'statut': 'A régulariser',
        'charges_appelees': '10.00',
        'charges_reelles': '10.00',
    })
    corps = resp.get_data(as_text=True)
    blocs = re.findall(
        r'<div class="alert alert-(\w+) alert-dismissible[^"]*"[^>]*>(.*?)</div>',
        corps, re.S)
    bloc_refus = [(cat, msg) for cat, msg in blocs if "limites accept" in msg]
    assert bloc_refus, "aucun bandeau flash ne porte le message de refus."
    categorie, message = bloc_refus[0]
    assert categorie == 'danger', (
        f"le refus est catégorisé {categorie!r}, pas 'danger' -- il pourrait "
        f"être passé en success/warning sans qu'aucun test ne tombe."
    )
    assert "a pas été enregistrée" in message

def test_ventilation_geree_absent_ne_supprime_pas_la_ventilation_existante(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)
    conn = sqlite3.connect(db_test)
    n_avant = conn.execute(
        "SELECT COUNT(*) FROM regularisation_lignes WHERE id_reg=?", (ID_REG,)
    ).fetchone()[0]
    conn.close()
    assert n_avant == 1

    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'Régularisé',
        'charges_appelees': '1200.00',
        'charges_reelles': '300.00',
        'confirmer_ecrasement': '1',

    }, follow_redirects=True)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:1500]

    conn = sqlite3.connect(db_test)
    n_apres = conn.execute(
        "SELECT COUNT(*) FROM regularisation_lignes WHERE id_reg=?", (ID_REG,)
    ).fetchone()[0]
    conn.close()
    assert n_apres == 1, (
        f"la ventilation existante a été effacée ({n_apres} ligne(s) après) "
        f"alors que la soumission ne portait pas le témoin `ventilation_geree`."
    )

def test_coherence_decompte_syndic_tolerance_exactement_1_euro_pas_d_alerte(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'total_decompte_syndic': '81.00',
        'ventilation_geree': '1',
        'ligne_poste': ['ascenseur'],
        'ligne_libelle': ['Ascenseur'],
        'ligne_parent': [''],
        'ligne_recuperable': ['1'],
        'ligne_montant_total_syndic': ['100.00'],
        'ligne_quote_part': ['80.00'],
        'ligne_notes': [''],
    }, follow_redirects=True)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:1500]
    corps = resp.get_data(as_text=True)
    assert "écart de" not in corps, (
        "un écart de EXACTEMENT 1,00 € (le bord) déclenche l'alerte de "
        "cohérence -- le seuil est `> 100`, pas `>= 100`."
    )

def test_coherence_decompte_syndic_juste_au_dela_du_bord_declenche(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'total_decompte_syndic': '81.01',
        'ventilation_geree': '1',
        'ligne_poste': ['ascenseur'],
        'ligne_libelle': ['Ascenseur'],
        'ligne_parent': [''],
        'ligne_recuperable': ['1'],
        'ligne_montant_total_syndic': ['100.00'],
        'ligne_quote_part': ['80.00'],
        'ligne_notes': [''],
    }, follow_redirects=True)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:1500]
    corps = resp.get_data(as_text=True)
    assert "Cohérence" in corps and "écart de" in corps, (
        "un écart de 1,01 € (juste au-delà du bord) doit déclencher l'alerte "
        "de cohérence."
    )

def test_t13_seuil_modifie_manuellement_tolere_exactement_1_centime(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '1200.01',
        'charges_pre_calculee': '1200.00',
        'charges_reelles': '900.00',
        'confirmer_ecrasement': '1',
    }, follow_redirects=True)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:1500]

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT charges_appelees_modifiee_manuellement FROM regularisations_charges "
        "WHERE id_reg=?", (f"REG-{ANNEE}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()
    assert row is not None
    assert row[0] == 0, (
        f"charges_appelees_modifiee_manuellement={row[0]!r} -- un écart de "
        "EXACTEMENT 1 centime (le bord de la BONNE tolérance, `> 1`) ne "
        "doit PAS déclencher le drapeau."
    )

def test_t13_seuil_modifie_manuellement_declenche_juste_au_dela_1_centime(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '1200.02',
        'charges_pre_calculee': '1200.00',
        'charges_reelles': '900.00',
        'confirmer_ecrasement': '1',
    }, follow_redirects=True)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:1500]

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT charges_appelees_modifiee_manuellement FROM regularisations_charges "
        "WHERE id_reg=?", (f"REG-{ANNEE}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()
    assert row is not None
    assert row[0] == 1, (
        f"charges_appelees_modifiee_manuellement={row[0]!r} -- un écart de "
        "2 centimes (juste au-delà du bord) doit déclencher le drapeau."
    )

def test_ctrl3_delai_30_jours_pile_est_respecte(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
        'date_envoi_decompte': f'{ANNEE}-01-01',
        'date_reg': f'{ANNEE}-02-01',
        'confirmer_ecrasement': '1',
    }, follow_redirects=True)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:1500]
    corps = resp.get_data(as_text=True)
    assert "pourrait contester" not in corps, (
        "Un mois calendaire PILE doit être considéré comme le délai RESPECTÉ "
        "-- aucun avertissement ne doit apparaître."
    )
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT delai_legal_respecte FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()
    assert row is not None and row[0] == 1, (
        f"delai_legal_respecte={row[0] if row else None!r}, attendu 1 (respecté)."
    )

def test_ctrl3_delai_30_jours_ne_suffit_plus_est_signale(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
        'date_envoi_decompte': f'{ANNEE}-01-01',
        'date_reg': f'{ANNEE}-01-31',
        'confirmer_ecrasement': '1',
    }, follow_redirects=True)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:1500]
    assert "pourrait contester" in resp.get_data(as_text=True)
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT delai_legal_respecte FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()
    assert row is not None and row[0] == 0

def test_ctrl3_delai_29_jours_juste_en_deca_est_signale(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    resp = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
        'date_envoi_decompte': f'{ANNEE}-01-01',
        'date_reg': f'{ANNEE}-01-30',
        'confirmer_ecrasement': '1',
    }, follow_redirects=True)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:1500]
    corps = resp.get_data(as_text=True)
    assert "pourrait contester" in corps, (
        "29 jours (juste en-deçà du bord de 30) doit déclencher "
        "l'avertissement de l'article 23 -- le seuil ne doit pas avoir glissé."
    )
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT delai_legal_respecte FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()
    assert row is not None and row[0] == 0, (
        f"delai_legal_respecte={row[0] if row else None!r}, attendu 0 (non respecté)."
    )

ID_LOCATAIRE_NULLS = "LOC-ROUVRIR-COLONNES-NULL"
ID_BIEN_NULLS = "BIEN-ROUVRIR-COLONNES-NULL"
ANNEE_NULLS = 2029
ID_REG_NULLS = f"REG-{ANNEE_NULLS}-{ID_LOCATAIRE_NULLS}"

def test_le_none_litteral_ne_s_affiche_pas_sur_colonnes_nulles(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-ROUVRIR-NULL', 'SCI Rouvrir Colonnes Null', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, 'SOC-ROUVRIR-NULL', '11 rue des Colonnes Null', 70000,
                   6000, 40.0, 'Loué', 0)""",
        (ID_BIEN_NULLS,))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, 'Colonnes Null Testeur', ?, '2029-01-01', '', 'Actif',
                   70000, 6000, 70000, 70000, 0, 6000)""",
        (ID_LOCATAIRE_NULLS, ID_BIEN_NULLS))

    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, date_reg, notes, date_envoi_decompte,
                id_syndic, id_gestionnaire)
           VALUES (?, ?, ?, 10000, 9000, -1000, NULL, NULL, NULL, NULL, NULL, NULL)""",
        (ID_REG_NULLS, ANNEE_NULLS, ID_LOCATAIRE_NULLS))
    conn.commit()
    conn.close()

    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE_NULLS}&annee={ANNEE_NULLS}"
    ).get_data(as_text=True)

    assert _valeur_textarea(html, 'notes') != 'None', "notes affiche le None littéral"
    assert _valeur_input(html, 'date_reg') != 'None', "date_reg affiche le None littéral"
    assert _valeur_input(html, 'date_envoi_decompte') != 'None', (
        "date_envoi_decompte affiche le None littéral")
    assert _option_selectionnee(html, 'id_syndic') != 'None', (
        "id_syndic affiche le None littéral")
    assert _option_selectionnee(html, 'id_gestionnaire') != 'None', (
        "id_gestionnaire affiche le None littéral")

    assert _option_selectionnee(html, 'statut') != 'None'

def test_u1_double_bascule_annee_apres_refus_conserve_la_saisie_neuve(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)

    ANNEE_TOUR1 = ANNEE + 1
    ANNEE_TOUR2 = ANNEE + 2

    html0 = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    data1 = {
        'ventilation_geree': _valeur_input(html0, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(html0, 'charges_pre_calculee'),
        'saisie_source_loc': _valeur_input(html0, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html0, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html0, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html0, 'id_gestionnaire_charge'),
        'fiche_vide_signalee': _valeur_input(html0, 'fiche_vide_signalee'),
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE_TOUR1),
        'statut': _option_selectionnee(html0, 'statut'),
        'charges_appelees': _valeur_input(html0, 'charges_appelees'),
        'charges_reelles': '3 000,00 €',
        'id_syndic': _option_selectionnee(html0, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html0, 'id_gestionnaire'),
        'notes': _valeur_textarea(html0, 'notes'),
    }
    resp1 = app_test.post("/regularisation/ajouter", data=data1, follow_redirects=True)
    assert resp1.status_code == 200
    corps1 = resp1.get_data(as_text=True)
    assert "inexploitable" in corps1, (
        "le premier envoi doit être refusé (charges réelles illisibles) -- "
        "précondition du scénario.")

    temoin_loc_1 = _valeur_input(corps1, 'saisie_source_loc')
    temoin_annee_1 = _valeur_input(corps1, 'saisie_source_annee')
    assert (temoin_loc_1, temoin_annee_1) == (ID_LOCATAIRE, str(ANNEE_TOUR1)), (
        f"témoin non rebasé après le premier refus : {(temoin_loc_1, temoin_annee_1)!r} "
        "-- précondition du scénario U1 non réunie (T2)."
    )

    conn = sqlite3.connect(db_test)
    existe_2029 = conn.execute(
        "SELECT 1 FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE_TOUR1}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()
    assert existe_2029 is None, (
        "précondition du scénario U1 non réunie : REG-2029 a été écrite malgré "
        "le refus -- `_source` ne sera pas None au tour 2."
    )

    NOUVELLES_NOTES = "Notes neuves du DEUXIEME tour -- jamais vues par 2028 ni 2029"
    NOUVEAU_DATE_ENVOI = f"{ANNEE_TOUR2}-01-10"
    NOUVEAU_DATE_REG = f"{ANNEE_TOUR2}-02-15"
    NOUVEAU_TOTAL_DECOMPTE = "640.00"
    NOUVELLES_CHARGES_REELLES = "999.99"
    data2 = dict(data1)
    data2['saisie_source_loc'] = temoin_loc_1
    data2['saisie_source_annee'] = temoin_annee_1
    data2['charges_pre_calculee'] = _valeur_input(corps1, 'charges_pre_calculee')
    data2['fiche_vide_signalee'] = _valeur_input(corps1, 'fiche_vide_signalee')
    data2['annee'] = str(ANNEE_TOUR2)
    data2['statut'] = 'Régularisé'
    data2['notes'] = NOUVELLES_NOTES
    data2['date_envoi_decompte'] = NOUVEAU_DATE_ENVOI
    data2['date_reg'] = NOUVEAU_DATE_REG
    data2['total_decompte_syndic'] = NOUVEAU_TOTAL_DECOMPTE
    data2['charges_reelles'] = NOUVELLES_CHARGES_REELLES
    data2['id_syndic'] = ''
    data2['id_gestionnaire'] = ''

    resp2 = app_test.post("/regularisation/ajouter", data=data2, follow_redirects=True)
    assert resp2.status_code == 200, resp2.get_data(as_text=True)[:2000]
    corps2 = resp2.get_data(as_text=True)
    assert "entièrement vide" not in corps2, (
        "la saisie neuve du tour 2 a été confondue avec une fiche vide.")

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    tour2 = conn.execute(
        "SELECT * FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE_TOUR2}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()

    assert tour2 is not None, (
        "la régularisation 2030 n'a pas été créée -- un refus a probablement "
        "avalé la saisie neuve du tour 2."
    )
    assert tour2['notes'] == NOUVELLES_NOTES, (
        f"notes du tour 2 PERDUES : {tour2['notes']!r} -- `_source is None` a "
        "neutralisé une saisie neuve que rien ne l'autorisait à toucher."
    )
    assert tour2['statut'] == 'Régularisé', f"statut du tour 2 perdu : {tour2['statut']!r}"
    assert tour2['date_envoi_decompte'] == NOUVEAU_DATE_ENVOI, (
        f"date d'envoi du tour 2 perdue : {tour2['date_envoi_decompte']!r}")
    assert tour2['date_reg'] == NOUVEAU_DATE_REG, (
        f"date de régularisation du tour 2 perdue : {tour2['date_reg']!r}")
    assert tour2['total_decompte_syndic'] == 64000, (
        f"décompte syndic du tour 2 perdu : {tour2['total_decompte_syndic']!r}, attendu 64000.")
    assert tour2['charges_reelles'] == 99999, (
        f"charges réelles du tour 2 perdues : {tour2['charges_reelles']!r}, attendu 99999.")

def test_u1_triple_bascule_annee_conserve_la_saisie_du_dernier_tour(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)

    ANNEE_T1 = ANNEE + 1
    ANNEE_T2 = ANNEE + 2
    ANNEE_T3 = ANNEE + 3

    html0 = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    base_data = {
        'ventilation_geree': _valeur_input(html0, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(html0, 'charges_pre_calculee'),
        'saisie_source_loc': _valeur_input(html0, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html0, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html0, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html0, 'id_gestionnaire_charge'),
        'fiche_vide_signalee': _valeur_input(html0, 'fiche_vide_signalee'),
        'id_locataire': ID_LOCATAIRE,
        'statut': _option_selectionnee(html0, 'statut'),
        'charges_appelees': _valeur_input(html0, 'charges_appelees'),
        'charges_reelles': '3 000,00 €',
        'id_syndic': _option_selectionnee(html0, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html0, 'id_gestionnaire'),
        'notes': _valeur_textarea(html0, 'notes'),
    }

    data1 = dict(base_data)
    data1['annee'] = str(ANNEE_T1)
    resp1 = app_test.post("/regularisation/ajouter", data=data1, follow_redirects=True)
    corps1 = resp1.get_data(as_text=True)
    assert "inexploitable" in corps1, "tour 1 : refus attendu."
    t_loc_1 = _valeur_input(corps1, 'saisie_source_loc')
    t_an_1 = _valeur_input(corps1, 'saisie_source_annee')
    assert (t_loc_1, t_an_1) == (ID_LOCATAIRE, str(ANNEE_T1))

    data2 = dict(data1)
    data2['saisie_source_loc'] = t_loc_1
    data2['saisie_source_annee'] = t_an_1
    data2['charges_pre_calculee'] = _valeur_input(corps1, 'charges_pre_calculee')
    data2['fiche_vide_signalee'] = _valeur_input(corps1, 'fiche_vide_signalee')
    data2['annee'] = str(ANNEE_T2)
    data2['date_reg'] = f"{ANNEE_T3}-03-01"
    resp2 = app_test.post("/regularisation/ajouter", data=data2, follow_redirects=True)
    corps2 = resp2.get_data(as_text=True)
    assert "inexploitable" in corps2, "tour 2 : refus attendu."
    t_loc_2 = _valeur_input(corps2, 'saisie_source_loc')
    t_an_2 = _valeur_input(corps2, 'saisie_source_annee')
    assert (t_loc_2, t_an_2) == (ID_LOCATAIRE, str(ANNEE_T2))

    conn = sqlite3.connect(db_test)
    rien_ecrit = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_reg IN (?, ?)",
        (f"REG-{ANNEE_T1}-{ID_LOCATAIRE}", f"REG-{ANNEE_T2}-{ID_LOCATAIRE}")
    ).fetchone()[0]
    conn.close()
    assert rien_ecrit == 0, (
        "précondition non réunie : 2029 ou 2030 a été écrite malgré le refus.")

    NOTES_T3 = "Notes du TROISIEME tour -- jamais vues par 2028, 2029 ni 2030"
    data3 = dict(data2)
    data3['saisie_source_loc'] = t_loc_2
    data3['saisie_source_annee'] = t_an_2
    data3['charges_pre_calculee'] = _valeur_input(corps2, 'charges_pre_calculee')
    data3['fiche_vide_signalee'] = _valeur_input(corps2, 'fiche_vide_signalee')
    data3['annee'] = str(ANNEE_T3)
    data3['notes'] = NOTES_T3
    data3['charges_reelles'] = '555.55'
    data3['id_syndic'] = ''
    data3['id_gestionnaire'] = ''
    resp3 = app_test.post("/regularisation/ajouter", data=data3, follow_redirects=True)
    assert resp3.status_code == 200, resp3.get_data(as_text=True)[:2000]
    corps3 = resp3.get_data(as_text=True)
    assert "entièrement vide" not in corps3

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    tour3 = conn.execute(
        "SELECT * FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE_T3}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()
    assert tour3 is not None, "la régularisation 2031 (tour 3) n'a pas été créée."
    assert tour3['notes'] == NOTES_T3, (
        f"notes du tour 3 PERDUES : {tour3['notes']!r} -- la triple bascule "
        "détruit encore la saisie neuve au second passage consécutif de "
        "`_source is None`."
    )
    assert tour3['charges_reelles'] == 55555, (
        f"charges réelles du tour 3 perdues : {tour3['charges_reelles']!r}.")

ID_LOCATAIRE_U1_B = "LOC-ROUVRIR-U1-CHAINE-B"
ID_BIEN_U1_B = "BIEN-ROUVRIR-U1-CHAINE-B"
ID_LOCATAIRE_U1_C = "LOC-ROUVRIR-U1-CHAINE-C"
ID_BIEN_U1_C = "BIEN-ROUVRIR-U1-CHAINE-C"

def _seed_chaine_locataires_u1(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    for id_bien, id_loc, adresse, nom in (
        (ID_BIEN_U1_B, ID_LOCATAIRE_U1_B, '2 rue de la Chaîne B', 'Chaîne B Testeur'),
        (ID_BIEN_U1_C, ID_LOCATAIRE_U1_C, '3 rue de la Chaîne C', 'Chaîne C Testeur'),
    ):
        conn.execute(
            "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
            "VALUES (?, ?, 0)", (f"SOC-{id_bien}", f"SCI {nom}"))
        conn.execute(
            """INSERT OR IGNORE INTO biens
                   (id_bien, id_societe, adresse_complete, loyer_hc_base,
                    charges_base, surface_m2, statut_bien, archive)
               VALUES (?, ?, ?, 70000, 6000, 40.0, 'Loué', 0)""",
            (id_bien, f"SOC-{id_bien}", adresse))
        conn.execute(
            """INSERT OR IGNORE INTO locataires
                   (id_locataire, identite_complete, id_bien_affecte,
                    date_entree_bail, date_expiration_bail, statut_locataire,
                    loyer_hc_bail, charges_bail, depot_garantie,
                    loyer_hc_indexe, solde_report, charges_actuelles)
               VALUES (?, ?, ?, ?, '', 'Actif', 70000, 6000, 70000,
                       70000, 0, 6000)""",
            (id_loc, nom, id_bien, f"{ANNEE}-01-01"))
    conn.commit()
    conn.close()

def test_u1_double_bascule_locataire_conserve_la_saisie_neuve(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)
    _seed_chaine_locataires_u1(db_test)

    html0 = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    data1 = {
        'ventilation_geree': _valeur_input(html0, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(html0, 'charges_pre_calculee'),
        'saisie_source_loc': _valeur_input(html0, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html0, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html0, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html0, 'id_gestionnaire_charge'),
        'fiche_vide_signalee': _valeur_input(html0, 'fiche_vide_signalee'),

        'id_locataire': ID_LOCATAIRE_U1_B,
        'annee': str(ANNEE),
        'statut': _option_selectionnee(html0, 'statut'),
        'charges_appelees': _valeur_input(html0, 'charges_appelees'),
        'charges_reelles': '3 000,00 €',
        'id_syndic': _option_selectionnee(html0, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html0, 'id_gestionnaire'),
        'notes': _valeur_textarea(html0, 'notes'),
    }
    resp1 = app_test.post("/regularisation/ajouter", data=data1, follow_redirects=True)
    corps1 = resp1.get_data(as_text=True)
    assert "inexploitable" in corps1, "tour 1 (locataire A -> B) : refus attendu."
    temoin_loc_1 = _valeur_input(corps1, 'saisie_source_loc')
    temoin_annee_1 = _valeur_input(corps1, 'saisie_source_annee')
    assert (temoin_loc_1, temoin_annee_1) == (ID_LOCATAIRE_U1_B, str(ANNEE))

    conn = sqlite3.connect(db_test)
    existe_b = conn.execute(
        "SELECT 1 FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE}-{ID_LOCATAIRE_U1_B}",)
    ).fetchone()
    conn.close()
    assert existe_b is None, "précondition non réunie : REG-...-B a été écrite malgré le refus."

    NOTES_C = "Notes neuves pour C -- jamais vues par A ni par B"
    data2 = dict(data1)
    data2['saisie_source_loc'] = temoin_loc_1
    data2['saisie_source_annee'] = temoin_annee_1
    data2['charges_pre_calculee'] = _valeur_input(corps1, 'charges_pre_calculee')
    data2['fiche_vide_signalee'] = _valeur_input(corps1, 'fiche_vide_signalee')
    data2['id_locataire'] = ID_LOCATAIRE_U1_C
    data2['notes'] = NOTES_C
    data2['charges_reelles'] = '444.44'
    data2['id_syndic'] = ''
    data2['id_gestionnaire'] = ''
    data2['date_reg'] = f"{ANNEE + 1}-03-01"

    resp2 = app_test.post("/regularisation/ajouter", data=data2, follow_redirects=True)
    assert resp2.status_code == 200, resp2.get_data(as_text=True)[:2000]
    corps2 = resp2.get_data(as_text=True)
    assert "entièrement vide" not in corps2

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    reg_c = conn.execute(
        "SELECT * FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE}-{ID_LOCATAIRE_U1_C}",)
    ).fetchone()
    conn.close()
    assert reg_c is not None, "la régularisation de C n'a pas été créée."
    assert reg_c['notes'] == NOTES_C, (
        f"notes de C PERDUES : {reg_c['notes']!r} -- la chaîne "
        "locataire -> locataire -> locataire détruit la saisie neuve."
    )
    assert reg_c['charges_reelles'] == 44444, (
        f"charges réelles de C perdues : {reg_c['charges_reelles']!r}.")

def test_u2_renvoi_sans_cocher_apres_bascule_refusee_pour_fiche_vide_reste_refuse(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)

    ANNEE_NEUVE = ANNEE + 1

    html0 = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    data1 = {
        'ventilation_geree': _valeur_input(html0, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(html0, 'charges_pre_calculee'),
        'saisie_source_loc': _valeur_input(html0, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html0, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html0, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html0, 'id_gestionnaire_charge'),
        'fiche_vide_signalee': _valeur_input(html0, 'fiche_vide_signalee'),
        'id_locataire': _option_selectionnee(html0, 'id_locataire'),
        'annee': str(ANNEE_NEUVE),
        'statut': _option_selectionnee(html0, 'statut'),
        'charges_appelees': _valeur_input(html0, 'charges_appelees'),
        'charges_reelles': _valeur_input(html0, 'charges_reelles'),
        'date_envoi_decompte': _valeur_input(html0, 'date_envoi_decompte'),
        'date_reg': _valeur_input(html0, 'date_reg'),
        'total_decompte_syndic': _valeur_input(html0, 'total_decompte_syndic'),
        'id_syndic': _option_selectionnee(html0, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html0, 'id_gestionnaire'),
        'notes': _valeur_textarea(html0, 'notes'),
    }

    resp1 = app_test.post("/regularisation/ajouter", data=data1, follow_redirects=True)
    assert resp1.status_code == 200
    corps1 = resp1.get_data(as_text=True)
    assert "entièrement vide" in corps1, (
        "tour 1 : la garde fiche vide (T5) doit s'armer -- précondition du "
        "scénario U2 non réunie."
    )

    conn = sqlite3.connect(db_test)
    rien_avant_tour2 = conn.execute(
        "SELECT 1 FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE_NEUVE}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()
    assert rien_avant_tour2 is None, "rien ne doit être écrit après le tour 1 (refus)."

    temoin_loc_1 = _valeur_input(corps1, 'saisie_source_loc')
    temoin_annee_1 = _valeur_input(corps1, 'saisie_source_annee')
    assert (temoin_loc_1, temoin_annee_1) == (ID_LOCATAIRE, str(ANNEE_NEUVE)), (
        "témoin de couple non rebasé -- précondition de l'interaction U2 non réunie.")
    fiche_signalee_1 = _valeur_input(corps1, 'fiche_vide_signalee')
    assert fiche_signalee_1 == '1', (
        f"fiche_vide_signalee={fiche_signalee_1!r} après le refus du tour 1 -- "
        "attendu '1' : sans ce témoin, rien ne peut plus armer la garde au "
        "tour 2 une fois le témoin de couple consommé."
    )

    data2 = {
        'ventilation_geree': _valeur_input(corps1, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(corps1, 'charges_pre_calculee'),
        'saisie_source_loc': temoin_loc_1,
        'saisie_source_annee': temoin_annee_1,
        'id_syndic_charge': _valeur_input(corps1, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(corps1, 'id_gestionnaire_charge'),
        'fiche_vide_signalee': fiche_signalee_1,

        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE_NEUVE),
        'statut': _option_selectionnee(corps1, 'statut'),
        'charges_appelees': _valeur_input(corps1, 'charges_appelees'),
        'charges_reelles': _valeur_input(corps1, 'charges_reelles'),
        'date_envoi_decompte': _valeur_input(corps1, 'date_envoi_decompte'),
        'date_reg': _valeur_input(corps1, 'date_reg'),
        'total_decompte_syndic': _valeur_input(corps1, 'total_decompte_syndic'),
        'id_syndic': _option_selectionnee(corps1, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(corps1, 'id_gestionnaire'),
        'notes': _valeur_textarea(corps1, 'notes'),
    }

    assert data2['statut'] == 'A régulariser' and not data2['notes'].strip() and \
        float(data2['charges_reelles'] or 0) == 0 and \
        float(data2['charges_appelees'] or 0) == 0, (
        "précondition non réunie : le réaffichage du tour 1 ne montre plus "
        "une fiche vide -- data2 reposterait autre chose que ce que ce test "
        "veut prouver."
    )

    resp2 = app_test.post("/regularisation/ajouter", data=data2, follow_redirects=True)
    assert resp2.status_code == 200, resp2.get_data(as_text=True)[:2000]
    corps2 = resp2.get_data(as_text=True)
    assert "entièrement vide" in corps2, (
        "RONDE 4, U2 : le renvoi SANS cocher la case doit rester REFUSÉ -- "
        "si ce refus a disparu, le témoin de couple consommé (T2) a désarmé "
        "la garde fiche vide (T5), et la fiche a dû s'écrire sans confirmation."
    )

    conn = sqlite3.connect(db_test)
    rien_apres_tour2 = conn.execute(
        "SELECT 1 FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE_NEUVE}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()
    assert rien_apres_tour2 is None, (
        "RONDE 4, U2 : une régularisation ENTIÈREMENT VIDE a été écrite SANS "
        "confirmation au tour 2 -- l'interaction T2 x T5 a désarmé la garde."
    )

    data3 = dict(data2)
    data3['confirmer_fiche_vide'] = '1'
    resp3 = app_test.post("/regularisation/ajouter", data=data3, follow_redirects=True)
    assert resp3.status_code == 200, resp3.get_data(as_text=True)[:2000]

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT 1 FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE_NEUVE}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()
    assert row is not None, (
        "tour 3 : la confirmation explicite doit permettre l'enregistrement.")

def test_u3_saisie_chargee_est_fausse_sur_formulaire_vierge(app_test, db_test):
    """Documentation retirée de la version publique."""
    html = app_test.get("/regularisation/ajouter").get_data(as_text=True)
    assert "var SAISIE_CHARGEE = false;" in html, (
        "SAISIE_CHARGEE doit être 'false' sur un formulaire jamais rechargé "
        "depuis la base."
    )

    m = re.search(r'var VENTILATION_ANNEE = "([^"]*)";', html)
    assert m and m.group(1) != '', (
        "précondition du piège U3 non réunie : si VENTILATION_ANNEE était "
        "vide ici, l'ancienne comparaison (LOC=='' ET ANNEE=='') aurait "
        "suffi à protéger le formulaire vierge -- le bug ne se serait "
        "jamais manifesté."
    )

def test_u3_saisie_chargee_est_vraie_sur_regularisation_rechargee(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)
    html = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)
    assert "var SAISIE_CHARGEE = true;" in html, (
        "SAISIE_CHARGEE doit être 'true' quand une régularisation a "
        "effectivement été rechargée depuis la base."
    )

def test_u3_la_garde_de_sortie_est_la_premiere_instruction_de_la_fonction(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    html = app_test.get("/regularisation/ajouter").get_data(as_text=True)
    m = re.search(
        r'function viderVentilationSiAutreDossier\(\)\s*\{(.*?)\n\}',
        html, re.S)
    assert m, "corps de la fonction introuvable dans le script rendu."
    corps_fn = m.group(1).strip()
    assert corps_fn.startswith('if (!SAISIE_CHARGEE) return;'), (
        f"la garde SAISIE_CHARGEE n'est pas la première instruction : "
        f"{corps_fn[:120]!r}"
    )

    assert "aucune valeur de select n'égale\n// une chaîne vide ici" not in html, (
        "l'ancien commentaire (qui affirmait l'inverse du code) est encore présent."
    )

def test_u4_message_ne_promet_plus_la_conservation_totale(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)

    ANNEE_NEUVE = ANNEE + 1

    html0 = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    data = {
        'ventilation_geree': _valeur_input(html0, 'ventilation_geree'),
        'charges_pre_calculee': _valeur_input(html0, 'charges_pre_calculee'),
        'saisie_source_loc': _valeur_input(html0, 'saisie_source_loc'),
        'saisie_source_annee': _valeur_input(html0, 'saisie_source_annee'),
        'id_syndic_charge': _valeur_input(html0, 'id_syndic_charge'),
        'id_gestionnaire_charge': _valeur_input(html0, 'id_gestionnaire_charge'),
        'fiche_vide_signalee': _valeur_input(html0, 'fiche_vide_signalee'),
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE_NEUVE),
        'statut': _option_selectionnee(html0, 'statut'),
        'charges_appelees': _valeur_input(html0, 'charges_appelees'),

        'charges_reelles': '777.00',
        'notes': "Notes neuves, hors périmètre du syndic re-tapé",

        'id_syndic': _option_selectionnee(html0, 'id_syndic'),
        'id_gestionnaire': _option_selectionnee(html0, 'id_gestionnaire'),
    }
    resp = app_test.post("/regularisation/ajouter", data=data, follow_redirects=True)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:2000]
    corps = resp.get_data(as_text=True)

    assert "Tout ce que vous avez saisi depuis a été conservé" not in corps, (
        "RONDE 4, U4 : le message affirme encore une conservation totale "
        "qu'il ne peut pas garantir."
    )

    assert "pas pu être distinguée" in corps, (
        "le message corrigé (qui ne promet plus que ce qu'il sait) est absent."
    )

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    neuve = conn.execute(
        "SELECT * FROM regularisations_charges WHERE id_reg=?",
        (f"REG-{ANNEE_NEUVE}-{ID_LOCATAIRE}",)
    ).fetchone()
    conn.close()
    assert neuve is not None

    assert neuve['id_syndic'] == ID_SYNDIC, (
        f"id_syndic : {neuve['id_syndic']!r} -- le syndic re-choisi par le "
        "bailleur doit être CONSERVÉ (même bien, mandat en cours, syndic actif)."
    )
    assert neuve['charges_reelles'] == 77700
    assert neuve['notes'] == "Notes neuves, hors périmètre du syndic re-tapé"

def test_d4_chargesAuto_n_est_PAS_cablee_au_chargement_de_la_page(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    html = app_test.get("/regularisation/ajouter").get_data(as_text=True)

    for motif in (r"DOMContentLoaded'?\s*,\s*chargesAuto",
                  r"DOMContentLoaded'?\s*,\s*function[^)]*\{\s*chargesAuto",
                  r"window\.onload\s*=\s*chargesAuto"):
        assert re.search(motif, html) is None, (
            "`chargesAuto()` est câblée au CHARGEMENT : elle écrasera la valeur "
            "de `charges_appelees` saisie à la main que D4 vient de restaurer, "
            "et masquera le badge qui la signalait. Voir la docstring.")

    assert "function chargesAuto()" in html, (
        "TÉMOIN EN PANNE : `chargesAuto` a disparu du gabarit -- les "
        "assertions négatives ci-dessus ne prouvent donc plus rien.")
    assert html.count('onchange="chargesAuto();') >= 2, (
        "TÉMOIN EN PANNE : `chargesAuto` n'est plus câblée sur les DEUX "
        "`<select>` (locataire et année) : le recalcul sur bascule, lui, est "
        "le comportement voulu.")

def test_u5_le_drapeau_de_vidage_est_pose_et_consulte(app_test, db_test):
    """Documentation retirée de la version publique."""
    html = app_test.get("/regularisation/ajouter").get_data(as_text=True)

    m_vidage = re.search(
        r'function viderVentilationSiAutreDossier\(\)\s*\{(.*?)\n\}',
        html, re.S)
    assert m_vidage, "corps de viderVentilationSiAutreDossier introuvable."
    corps_vidage = m_vidage.group(1)
    assert '_dossierVientDEtreVide = true;' in corps_vidage, (
        "le drapeau n'est jamais posé dans le vidage.")

    assert corps_vidage.index('_dossierVientDEtreVide = true;') > \
        corps_vidage.index('return;'), (
        "le drapeau est posé AVANT la garde de sortie -- il serait alors "
        "posé même quand aucun vidage réel n'a lieu."
    )

    m_autofill = re.search(
        r'function autoFillTiers\(id_locataire\)\s*\{(.*?)\n\}',
        html, re.S)
    assert m_autofill, "corps de autoFillTiers introuvable."
    corps_autofill = m_autofill.group(1)
    assert '_dossierVientDEtreVide' in corps_autofill, (
        "autoFillTiers ne consulte jamais le drapeau -- il peut donc encore "
        "réafficher un syndic/gestionnaire que le vidage venait d'effacer."
    )

    pos_drapeau = corps_autofill.index('_dossierVientDEtreVide')
    pos_ecriture_syndic = corps_autofill.index("selSyn.value")
    assert pos_drapeau < pos_ecriture_syndic, (
        "le drapeau est consulté APRÈS avoir déjà écrit `selSyn.value` -- "
        "trop tard pour empêcher la réaffichage."
    )

def test_u6_les_champs_morts_sont_marques_sans_ambiguite(app_test, db_test):
    """Documentation retirée de la version publique."""
    html = app_test.get("/regularisation/ajouter").get_data(as_text=True)

    assert _valeur_input(html, 'id_syndic_charge') == ''
    assert _valeur_input(html, 'id_gestionnaire_charge') == ''

    _seed_base(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO syndics (id_syndic, nom, statut, date_creation)
           VALUES ('SYN-ROUVRIR-ETRANGER', 'Syndic Étranger', 'Actif', ?)""",
        (f"{ANNEE}-01-01T00:00:00",))
    conn.execute(
        """INSERT INTO gestionnaires (id_gestionnaire, nom, statut, date_creation)
           VALUES ('GES-ROUVRIR-ETRANGER', 'Gestionnaire Étranger', 'Actif', ?)""",
        (f"{ANNEE}-01-01T00:00:00",))
    conn.commit()
    conn.close()

    base = {
        'id_locataire': ID_LOCATAIRE,
        'annee': str(ANNEE),
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
        'id_syndic': ID_SYNDIC,
    }

    def _compter():
        conn = sqlite3.connect(db_test)
        n = conn.execute("SELECT COUNT(*) FROM regularisations_charges").fetchone()[0]
        conn.close()
        return n

    def _lignes_ventilation():
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        lignes = [{k: r[k] for k in r.keys() if k != 'id_ligne'} for r in conn.execute(
            "SELECT * FROM regularisation_lignes WHERE id_reg=? ORDER BY ordre, poste", (ID_REG,))]
        conn.close()
        return lignes

    def _poster_puis_lire(extra):
        assert _compter() == 0, "la table doit être vide avant chaque POST (aucune ancienne ligne relue)."
        resp = app_test.post("/regularisation/ajouter", data={**base, **extra})
        assert _compter() == 1, "chaque POST doit enregistrer exactement une régularisation."
        return resp.status_code, _lire_regularisation(db_test), _lignes_ventilation()

    statut_vide, ligne_vide, ventilation_vide = _poster_puis_lire(
        {'id_syndic_charge': '', 'id_gestionnaire_charge': ''})
    assert ligne_vide is not None, "le POST de référence n'a rien enregistré."
    assert ligne_vide['id_syndic'] == ID_SYNDIC

    conn = sqlite3.connect(db_test)
    conn.execute("DELETE FROM regularisation_lignes WHERE id_reg=?", (ID_REG,))
    conn.execute("DELETE FROM regularisations_charges WHERE id_reg=?", (ID_REG,))
    conn.commit()
    conn.close()

    statut_falsifie, ligne_falsifiee, ventilation_falsifiee = _poster_puis_lire(
        {'id_syndic_charge': 'SYN-ROUVRIR-ETRANGER',
         'id_gestionnaire_charge': 'GES-ROUVRIR-ETRANGER'})
    assert statut_falsifie == statut_vide

    assert ligne_falsifiee == ligne_vide
    assert ventilation_falsifiee == ventilation_vide

def _lire_fichier_source(*segments):
    import os
    chemin = os.path.join(os.path.dirname(__file__), '..', *segments)
    with open(chemin, encoding='utf-8') as fh:
        return fh.read()
