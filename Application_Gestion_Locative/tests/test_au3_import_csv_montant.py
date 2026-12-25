"""Documentation retirée de la version publique."""
import io
import sqlite3

from db.operations import get_rapport_import

ID_SOCIETE = 'SOC-AU3-TEST'

def _seed_societe(db_test):
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI Test AU3', 0)", (ID_SOCIETE,),
    )
    conn.commit()
    conn.close()

def _upload(app_test, csv_text):
    """Documentation retirée de la version publique."""
    return app_test.post(
        '/rapprochement/upload',
        data={
            'id_societe': ID_SOCIETE,
            'fichier': (io.BytesIO(csv_text if isinstance(csv_text, bytes)
                                   else csv_text.encode('utf-8')), 'releve.csv'),
        },
        content_type='multipart/form-data',
    )

def _lignes(db_test):
    conn = sqlite3.connect(db_test)
    rows = conn.execute(
        "SELECT libelle, montant, sens FROM releve_bancaire "
        "WHERE id_societe = ? ORDER BY date_operation, libelle", (ID_SOCIETE,),
    ).fetchall()
    conn.close()
    return rows

def _nb_lignes(db_test):
    conn = sqlite3.connect(db_test)
    n = conn.execute("SELECT COUNT(*) FROM releve_bancaire").fetchone()[0]
    conn.close()
    return n

def _rejets(resp):
    id_import = resp.headers['Location'].rstrip('/').rsplit('/', 1)[-1]
    rapport = get_rapport_import(id_import)
    assert rapport is not None
    return rapport['rejets']

def test_s1_debit_credit_solde_ne_lit_pas_le_solde(app_test, db_test):
    _seed_societe(db_test)
    csv_text = (
        "Date;Libellé;Débit;Crédit;Solde\n"
        "15/10/2026;PRLV ASSURANCE;45,00;;12 345,67\n"
        "16/10/2026;VIR LOYER;;850,00;13 195,67\n"
    )
    resp = _upload(app_test, csv_text)
    assert resp.status_code == 302
    assert _lignes(db_test) == [
        ('PRLV ASSURANCE', -4500, 'debit'),
        ('VIR LOYER', 85000, 'credit'),
    ]

def test_s2_debit_ecrit_en_negatif_reste_une_sortie(app_test, db_test):
    _seed_societe(db_test)
    csv_text = (
        "Date;Libellé;Débit;Crédit;Solde\n"
        "15/10/2026;PRLV ASSURANCE;-45,00;;12 345,67\n"
    )
    _upload(app_test, csv_text)
    assert _lignes(db_test) == [('PRLV ASSURANCE', -4500, 'debit')]

def test_s3_montant_illisible_rejete_sans_glisser_vers_le_solde(app_test, db_test):
    _seed_societe(db_test)
    avant = _nb_lignes(db_test)
    csv_text = (
        "Date;Libellé;Montant;Solde\n"
        "15/10/2026;PRLV ASSURANCE;abc;9 999,99\n"
    )
    resp = _upload(app_test, csv_text)
    assert _nb_lignes(db_test) == avant
    assert _lignes(db_test) == []
    rejets = _rejets(resp)
    assert rejets == ["Ligne 2 : montant illisible — à vérifier."]

    with app_test.session_transaction() as sess:
        flashes = " ".join(m for _, m in (sess.get('_flashes') or []))
    assert "1 ligne(s) à vérifier" in flashes

    recap = app_test.get(resp.headers['Location'])
    assert 'montant illisible' in recap.data.decode('utf-8')

def test_s3b_montant_illisible_ne_glisse_pas_vers_une_autre_colonne_de_montant(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    csv_text = (
        "Date;Libellé;Montant;Montant en EUR\n"
        "15/10/2026;PRLV ASSURANCE;abc;9,99\n"
    )
    resp = _upload(app_test, csv_text)
    assert _lignes(db_test) == []
    assert _rejets(resp) == ["Ligne 2 : montant illisible — à vérifier."]

def test_montant_vide_avec_solde_est_rejete_pas_le_solde(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    csv_text = (
        "Date;Libellé;Montant;Solde\n"
        "15/10/2026;SANS MONTANT;;12 345,67\n"
        "16/10/2026;AVEC MONTANT;-45,00;12 300,67\n"
    )
    resp = _upload(app_test, csv_text)
    assert _lignes(db_test) == [('AVEC MONTANT', -4500, 'debit')]
    rejets = _rejets(resp)
    assert any(r.startswith('Ligne 2') for r in rejets)
    assert not any(r.startswith('Ligne 3') for r in rejets)

def test_debit_credit_presents_ignorent_une_colonne_montant_non_signee(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    csv_text = (
        "Date;Libellé;Débit;Crédit;Montant\n"
        "15/10/2026;PRLV ASSURANCE;45,00;;45,00\n"
        "16/10/2026;VIR LOYER;;850,00;850,00\n"
    )
    _upload(app_test, csv_text)
    assert _lignes(db_test) == [
        ('PRLV ASSURANCE', -4500, 'debit'),
        ('VIR LOYER', 85000, 'credit'),
    ]

def test_s4_temoin_colonne_montant_unique_signee(app_test, db_test):
    _seed_societe(db_test)
    csv_text = (
        "Date;Libellé;Montant\n"
        "15/10/2026;PRLV ASSURANCE;-45,00\n"
        "16/10/2026;VIR LOYER;850,00\n"
    )
    _upload(app_test, csv_text)
    assert _lignes(db_test) == [
        ('PRLV ASSURANCE', -4500, 'debit'),
        ('VIR LOYER', 85000, 'credit'),
    ]

def test_s5_temoin_date_de_valeur_pas_lue_comme_montant(app_test, db_test):
    _seed_societe(db_test)
    csv_text = (
        "Date;Valeur;Libellé;Débit;Crédit\n"
        "15/10/2026;15/10/2026;PRLV ASSURANCE;45,00;\n"
    )
    _upload(app_test, csv_text)
    assert _lignes(db_test) == [('PRLV ASSURANCE', -4500, 'debit')]

def test_colonne_valeur_seule_n_est_pas_un_montant(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    csv_text = (
        "Date;Libellé;Valeur\n"
        "15/10/2026;PRLV ASSURANCE;777,00\n"
    )
    _upload(app_test, csv_text)
    assert _lignes(db_test) == []
    with app_test.session_transaction() as sess:
        flashes = [m for _, m in (sess.get('_flashes') or [])]
    assert any(m.startswith("Format de relevé non reconnu") for m in flashes)

def _flashes(app_test):
    with app_test.session_transaction() as sess:
        return [message for _, message in (sess.get('_flashes') or [])]

def test_cas2_nan_en_credit_est_rejete(app_test, db_test):
    _seed_societe(db_test)
    avant = _nb_lignes(db_test)
    resp = _upload(app_test, "Date;Libellé;Débit;Crédit\n15/10/2026;PRLV;45,00;nan\n")
    assert _nb_lignes(db_test) == avant

    assert _rejets(resp) == ["Ligne 2: montant absent ou invalide — à vérifier."]

def test_cas2_infini_en_debit_est_rejete(app_test, db_test):
    _seed_societe(db_test)
    resp = _upload(
        app_test,
        "Date;Libellé;Débit;Crédit\n"
        "15/10/2026;PRLV A;1e400;\n"
        "16/10/2026;PRLV B;inf;\n")
    assert _lignes(db_test) == []
    assert _rejets(resp) == ["Ligne 2: montant absent ou invalide — à vérifier.",
                             "Ligne 3: montant absent ou invalide — à vérifier."]

def test_cas1_nan_est_rejete(app_test, db_test):
    _seed_societe(db_test)
    resp = _upload(
        app_test,
        "Date;Libellé;Montant\n"
        "15/10/2026;PRLV A;NaN\n"
        "16/10/2026;PRLV B;1e400\n")
    assert _lignes(db_test) == []
    assert _rejets(resp) == ["Ligne 2 : montant illisible — à vérifier.",
                             "Ligne 3 : montant illisible — à vérifier."]

def test_colonne_sens_d_et_c(app_test, db_test):
    _seed_societe(db_test)
    _upload(
        app_test,
        "Date;Libellé;Montant;SENS\n"
        "15/10/2026;PRLV A;45,00;D\n"
        "16/10/2026;VIR B;850,00;C\n"
        "17/10/2026;PRLV C;12,00;Débit\n"
        "18/10/2026;VIR D;7,00;crédit\n"
        "19/10/2026;PRLV E;-3,00;D\n")
    assert _lignes(db_test) == [
        ('PRLV A', -4500, 'debit'),
        ('VIR B', 85000, 'credit'),
        ('PRLV C', -1200, 'debit'),
        ('VIR D', 700, 'credit'),
        ('PRLV E', -300, 'debit'),
    ]

def test_colonne_sens_illisible_rejette_la_ligne(app_test, db_test):
    _seed_societe(db_test)
    resp = _upload(
        app_test,
        "Date;Libellé;Montant;Sens\n"
        "15/10/2026;PRLV A;45,00;X\n"
        "16/10/2026;PRLV B;45,00;\n")
    assert _lignes(db_test) == []
    assert _rejets(resp) == ["Ligne 2 : sens illisible — à vérifier.",
                             "Ligne 3 : sens illisible — à vérifier."]

def test_signe_et_sens_contradictoires_rejetes(app_test, db_test):
    _seed_societe(db_test)
    avant = _nb_lignes(db_test)
    resp = _upload(
        app_test,
        "Date;Libellé;Montant;Sens\n"
        "15/10/2026;A;-45,00;C\n"
        "16/10/2026;B;+45,00;D\n"
        "17/10/2026;C;-45,00;Crédit\n"
        "18/10/2026;D;+45,00;DÉBIT\n")
    assert _nb_lignes(db_test) == avant
    assert _rejets(resp) == [
        f"Ligne {n} : signe et sens contradictoires — à vérifier." for n in (2, 3, 4, 5)]

def test_signe_et_sens_concordants_importes(app_test, db_test):
    _seed_societe(db_test)
    _upload(
        app_test,
        "Date;Libellé;Montant;Sens\n"
        "15/10/2026;A;-45,00;D\n"
        "16/10/2026;B;+45,00;C\n")
    assert _lignes(db_test) == [('A', -4500, 'debit'), ('B', 4500, 'credit')]

def test_en_tete_avec_espaces_autour_des_noms(app_test, db_test):
    _seed_societe(db_test)
    _upload(app_test, "Date ; Libellé ; Montant\n15/10/2026 ; A ; -45,00\n")
    assert _lignes(db_test) == [('A', -4500, 'debit')]

def test_en_tete_avec_bom_lu_en_latin_1(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    octets = b'\xef\xbb\xbf' + "Date;Libellé;Montant\n15/10/2026;Prélèvement;-45,00\n".encode('latin-1')
    _upload(app_test, octets)
    assert _lignes(db_test) == [('Prélèvement', -4500, 'debit')]

def test_en_tete_avec_bom_utf8_et_espaces_sur_debit_credit(app_test, db_test):
    _seed_societe(db_test)
    _upload(app_test, "﻿ Date ; Libellé ; Débit ; Crédit \n15/10/2026;A;45,00;\n")
    assert _lignes(db_test) == [('A', -4500, 'debit')]

def test_en_tete_avec_double_bom_utf8(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    octets = b'\xef\xbb\xbf\xef\xbb\xbf' + "Date;Libellé;Montant\n15/10/2026;A;-45,00\n".encode('utf-8')
    _upload(app_test, octets)
    assert _lignes(db_test) == [('A', -4500, 'debit')]

def test_vrai_format_non_reconnu_reste_refuse_apres_nettoyage(app_test, db_test):
    _seed_societe(db_test)
    _upload(app_test, " Jour ; Libellé ; Solde \n15/10/2026;A;12,00\n")
    assert _lignes(db_test) == []
    assert any(m.startswith("Format de relevé non reconnu : colonnes trouvées : Jour, Libellé, Solde")
               for m in _flashes(app_test))

def test_releve_sans_en_tete_refuse_avant_toute_ecriture(app_test, db_test):
    _seed_societe(db_test)
    avant = _nb_lignes(db_test)
    resp = _upload(
        app_test,
        "15/10/2026;-45,00;PRLV ASSURANCE\n"
        "16/10/2026;850,00;VIR LOYER\n")
    assert resp.status_code == 302
    assert _nb_lignes(db_test) == avant
    assert ("Format de relevé non reconnu : colonnes trouvées : "
            "15/10/2026, -45,00, PRLV ASSURANCE ; "
            "attendu : Date + Montant, ou Date + Débit/Crédit.") in _flashes(app_test)

def test_en_tete_sans_montant_reconnu_est_refuse(app_test, db_test):
    _seed_societe(db_test)
    _upload(app_test, "Date;Libellé;Solde\n15/10/2026;PRLV;12 345,67\n")
    assert _lignes(db_test) == []
    assert any(m.startswith("Format de relevé non reconnu") for m in _flashes(app_test))

def test_en_tete_sans_date_reconnue_est_refuse(app_test, db_test):
    _seed_societe(db_test)
    _upload(app_test, "Jour;Libellé;Montant\n15/10/2026;PRLV;-45,00\n")
    assert _lignes(db_test) == []
    assert any(m.startswith("Format de relevé non reconnu") for m in _flashes(app_test))

def test_fichier_valide_n_est_pas_refuse_pour_le_format(app_test, db_test):
    _seed_societe(db_test)
    _upload(app_test, "Date;Libellé;Débit;Crédit\n15/10/2026;PRLV;45,00;\n")
    assert _lignes(db_test) == [('PRLV', -4500, 'debit')]
    assert not any("Format de relevé non reconnu" in m for m in _flashes(app_test))

def test_debit_credit_vides_avec_montant_rempli_message_dedie(app_test, db_test):
    _seed_societe(db_test)
    resp = _upload(
        app_test,
        "Date;Libellé;Montant;Débit;Crédit\n"
        "15/10/2026;PRLV;45,00;;\n")
    assert _lignes(db_test) == []
    assert _rejets(resp) == [
        "Ligne 2 : colonnes Débit/Crédit vides — "
        "seule cette paire est lue quand elle existe."]

def test_credit_ecrit_en_negatif_reste_une_entree(app_test, db_test):
    _seed_societe(db_test)
    _upload(
        app_test,
        "Date;Libellé;Débit;Crédit\n"
        "16/10/2026;REMB;;-30,00\n")
    assert _lignes(db_test) == [('REMB', 3000, 'credit')]

def test_decompte_des_rejets_affiche(app_test, db_test):
    _seed_societe(db_test)
    _upload(
        app_test,
        "Date;Libellé;Montant\n"
        "15/10/2026;A;abc\n"
        "16/10/2026;B;def\n"
        "17/10/2026;C;-5,00\n")
    assert any("2 ligne(s) à vérifier" in m for m in _flashes(app_test))
