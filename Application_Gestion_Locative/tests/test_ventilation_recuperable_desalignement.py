# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re
import sqlite3
from pathlib import Path

import pytest

ANNEE = 2027
ID_SOCIETE = "SOC-RECUPERABLE"
ID_BIEN = "BIEN-RECUPERABLE"
ID_LOCATAIRE = "LOC-RECUPERABLE"
IDENTITE = "Recup Testeur"

def _seed_base(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, ?, 0)", (ID_SOCIETE, "SCI Recuperable"))
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, '7 rue des Charges', 70000, 6000, 45.0, 'Loué', 0)""",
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
    conn.commit()
    conn.close()

def _lire_lignes(db_path):
    conn = sqlite3.connect(db_path)
    lignes = conn.execute(
        "SELECT poste, quote_part_locataire, recuperable "
        "FROM regularisation_lignes ORDER BY ordre, id_ligne").fetchall()
    conn.close()
    return lignes

def _charges_reelles(db_path):
    conn = sqlite3.connect(db_path)
    r = conn.execute(
        "SELECT charges_reelles FROM regularisations_charges "
        "WHERE id_locataire=?", (ID_LOCATAIRE,)).fetchone()
    conn.close()
    return r[0] if r else None

def _post_ventilation(app_test, postes, recuperables, dense=False, **extra):
    """Documentation retirée de la version publique."""
    if dense:
        recups = ["1"] * sum(recuperables)
    else:
        recups = ["1" if r else "0" for r in recuperables]
    return app_test.post("/regularisation/ajouter", data={
        "annee": str(ANNEE),
        "id_locataire": ID_LOCATAIRE,
        "charges_appelees": "1200.00",
        "statut": "A régulariser",
        "date_reg": f"{ANNEE}-06-30",
        "ligne_poste": ["_libre"] * len(postes),
        "ligne_libelle": [p[0] for p in postes],
        "ligne_parent": [""] * len(postes),
        "ligne_montant_total_syndic": [p[1] for p in postes],
        "ligne_quote_part": [p[2] for p in postes],
        "ligne_notes": [""] * len(postes),
        "ligne_recuperable": recups,
        **extra,
    }, follow_redirects=True)

def test_un_formulaire_au_format_PERIME_est_refuse_pas_devine(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = _post_ventilation(
        app_test,
        postes=[("Honoraires syndic", "4000.00", "900.00"),
                ("Ascenseur", "2000.00", "300.00")],
        recuperables=[0, 1],
        dense=True,
    )
    assert reponse.status_code == 200
    assert _lire_lignes(db_test) == [], (
        "un formulaire dont les indicateurs « recuperable » sont incomplets ne "
        "doit RIEN enregistrer : on ne peut pas savoir quelle ligne etait "
        "decochee."
    )
    corps = reponse.get_data(as_text=True)
    assert "périmé" in corps, "le refus doit etre explicite et dire quoi faire."
    assert "Rien n'a été enregistré" in corps or "Rien n&#39;a été enregistré" in corps, (
        "le refus doit promettre l'atomicite : c'est ce que la garde revendique."
    )

    debut = corps.find("périmé")
    ouverture = corps.rfind('<div class="alert', 0, debut)
    assert "alert-danger" in corps[ouverture:ouverture + 80], (
        "le refus doit etre un bandeau ROUGE, pas vert."
    )

def test_un_SURPLUS_d_indicateurs_est_refuse_lui_aussi(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post("/regularisation/ajouter", data={
        "annee": str(ANNEE), "id_locataire": ID_LOCATAIRE,
        "charges_appelees": "1200.00",
        "statut": "A régulariser", "date_reg": f"{ANNEE}-06-30",
        "ligne_poste": ["_libre"] * 3,
        "ligne_libelle": ["L0", "L1", "L2"],
        "ligne_parent": [""] * 3,
        "ligne_montant_total_syndic": ["1000.00"] * 3,
        "ligne_quote_part": ["100.00"] * 3,
        "ligne_notes": [""] * 3,

        "ligne_recuperable": ["0", "1", "0", "1", "1"],
    }, follow_redirects=True)
    assert reponse.status_code == 200
    assert _lire_lignes(db_test) == [], (
        "un SURPLUS d'indicateurs doit etre refuse : on ne sait pas lequel "
        "appartient a quelle ligne, et deviner refacture le locataire."
    )

def test_une_ligne_decochee_ne_rend_pas_recuperable_la_ligne_suivante(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = _post_ventilation(
        app_test,
        postes=[("Honoraires syndic", "4000.00", "900.00"),
                ("Ascenseur", "2000.00", "300.00")],
        recuperables=[0, 1],
    )
    assert reponse.status_code == 200

    lignes = _lire_lignes(db_test)
    assert len(lignes) == 2, f"deux lignes attendues, obtenu {lignes}"
    par_poste = {l[0]: l for l in lignes}
    assert par_poste["Honoraires syndic"][2] == 0, (
        "les honoraires de syndic sont enregistres RECUPERABLES alors que la "
        f"case etait decochee : {par_poste['Honoraires syndic']}"
    )
    assert par_poste["Ascenseur"][2] == 1

    assert _charges_reelles(db_test) == 30000, (
        "`charges_reelles` doit ne compter QUE les postes recuperables "
        f"(300,00 €), obtenu {_charges_reelles(db_test)} centimes. Ce total "
        "alimente le decompte remis au locataire (art. 23 loi 89-462)."
    )

def test_toutes_les_cases_decochees_ne_facturent_rien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _post_ventilation(
        app_test,
        postes=[("Ravalement", "10000.00", "1500.00"),
                ("Toiture", "8000.00", "1200.00")],
        recuperables=[0, 0],
        confirmer_zero="1",
    )
    lignes = _lire_lignes(db_test)
    assert lignes, "les lignes doivent etre enregistrees, seulement pas facturees"
    assert all(l[2] == 0 for l in lignes), (
        f"des lignes decochees sont enregistrees recuperables : {lignes}"
    )
    assert _charges_reelles(db_test) == 0, (
        "aucune charge recuperable : le locataire ne doit rien se voir "
        f"reclamer, obtenu {_charges_reelles(db_test)} centimes."
    )

def test_le_GABARIT_poste_un_champ_cache_et_non_la_case(app_test, db_test):
    """Documentation retirée de la version publique."""
    contenu = (Path(__file__).resolve().parent.parent / 'templates'
               / 'regularisation_form.html').read_text(encoding='utf-8')
    contenu = re.sub(r'\{#.*?#\}', '', contenu, flags=re.S)
    contenu = re.sub(r'<!--.*?-->', '', contenu, flags=re.S)

    balises = [b.group(0) for b in re.finditer(r'<input\b[^>]*>', contenu)
               if 'name="ligne_recuperable"' in b.group(0)]
    assert len(balises) == 1, (
        f"exactement UN champ doit porter `name=\"ligne_recuperable\"`, "
        f"trouve {len(balises)} : {balises}"
    )
    assert 'type="hidden"' in balises[0], (
        "le champ poste doit etre un CHAMP CACHE, toujours soumis. Une case a "
        f"cocher n'est pas soumise quand elle est decochee.\n{balises[0]}"
    )

    case = [b.group(0) for b in re.finditer(r'<input\b[^>]*>', contenu)
            if 'ligne-recuperable-toggle' in b.group(0)]
    assert case, "l'interrupteur visible a disparu de l'ecran."
    assert 'name=' not in case[0], (
        f"la case porte de nouveau un `name` : elle redevient le champ poste, "
        f"et une case decochee ne sera pas soumise.\n{case[0]}"
    )

    debut = contenu.index('function majRecupLigne(')
    suite = contenu.find('\nfunction ', debut + 1)
    corps_js = contenu[debut:suite if suite != -1 else len(contenu)]
    assert 'ligne-recuperable-valeur' in corps_js, (
        "`majRecupLigne()` ne vise plus le champ cache : basculer la case "
        f"n'a plus aucun effet sur ce qui part au serveur.\n{corps_js}"
    )
    assert "checkbox.checked ? '1' : '0'" in corps_js, (
        "`majRecupLigne()` n'ecrit plus la valeur attendue dans le champ "
        f"cache (inversion ou valeur figee ?).\n{corps_js}"
    )

    assert "value=\"${recupFlag ? '1' : '0'}\"" in balises[0], (
        "le champ cache n'est plus initialise depuis `recupFlag` : les postes "
        f"pre-remplis comme non recuperables reviendront factures.\n{balises[0]}"
    )

@pytest.mark.parametrize("valeur", ["", "2", "-1", "abc"])
def test_une_valeur_inconnue_ne_bascule_jamais_en_recuperable(
        app_test, db_test, valeur):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    app_test.post("/regularisation/ajouter", data={
        "annee": str(ANNEE), "id_locataire": ID_LOCATAIRE,
        "charges_appelees": "1200.00",
        "statut": "A régulariser", "date_reg": f"{ANNEE}-06-30",
        "confirmer_zero": "1",
        "ligne_poste": ["_libre"], "ligne_libelle": ["Poste incertain"],
        "ligne_parent": [""], "ligne_montant_total_syndic": ["1000.00"],
        "ligne_quote_part": ["100.00"], "ligne_notes": [""],
        "ligne_recuperable": [valeur],
    }, follow_redirects=True)

    lignes = _lire_lignes(db_test)
    assert lignes, "la ligne doit etre enregistree"
    assert lignes[0][2] == 0, (
        f"la valeur {valeur!r} bascule la ligne en RECUPERABLE : un indicateur "
        "que personne ne sait lire ne doit jamais facturer le locataire."
    )
    assert _charges_reelles(db_test) == 0

def test_un_decompte_entierement_NON_recuperable_ne_ment_pas_au_locataire(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _post_ventilation(
        app_test,
        postes=[("Ravalement", "10000.00", "1500.00"),
                ("Toiture", "8000.00", "1200.00")],
        recuperables=[0, 0],
        confirmer_zero="1",
    )
    assert _charges_reelles(db_test) == 0, "aucune charge ne doit etre facturee"

    corps = app_test.get(
        f"/regularisation/REG-{ANNEE}-{ID_LOCATAIRE}/notice"
    ).get_data(as_text=True)
    assert "montant global" not in corps, (
        "la notice affirme que les charges ont ete saisies en montant global, "
        "alors qu'une ventilation detaillee existe."
    )
    assert "aucune charge de ce décompte" in corps, (
        "la notice doit dire explicitement qu'aucun poste n'est recuperable."
    )

    assert "non récupérables" in corps and "700,00" in corps, (
        "la notice doit annoncer le TOTAL ecarte de la facture du locataire "
        "(1 500 + 1 200 = 2 700,00 €), seule justification d'un remboursement "
        "integral."
    )

def test_toutes_les_cases_cochees_restent_facturees(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _post_ventilation(
        app_test,
        postes=[("Chauffage", "5000.00", "600.00"),
                ("Eau", "1000.00", "150.00")],
        recuperables=[1, 1],
    )
    lignes = _lire_lignes(db_test)
    assert all(l[2] == 1 for l in lignes), f"lignes : {lignes}"
    assert _charges_reelles(db_test) == 75000

@pytest.mark.parametrize("motif", [

    [0],
    [1],
    [0, 1, 1],
    [1, 0, 1],
    [1, 1, 0],
    [0, 1, 0],

    [1, 1, 1, 0, 1],
    [0, 1, 0, 1, 0, 1],
])
def test_le_decochage_est_lu_ligne_par_ligne_quel_que_soit_le_motif(
        app_test, db_test, motif):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    postes = [(f"Poste {i}", "1000.00", "100.00") for i in range(len(motif))]

    extra = {"confirmer_zero": "1"} if sum(motif) == 0 else {}
    _post_ventilation(app_test, postes=postes, recuperables=motif, **extra)

    lignes = _lire_lignes(db_test)
    obtenu = [l[2] for l in lignes]
    assert obtenu == motif, (
        f"motif attendu {motif}, obtenu {obtenu} — le decochage est lu sur la "
        "mauvaise ligne."
    )
    assert _charges_reelles(db_test) == 10000 * sum(motif)
