# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re
import sqlite3
from pathlib import Path

import pytest

ANNEE = 2027
ID_SOCIETE = "SOC-RECHARGE"
ID_BIEN = "BIEN-RECHARGE"
ID_LOCATAIRE = "LOC-RECHARGE-VENTILATION"
IDENTITE = "Recharge Testeur"
ID_REG = f"REG-{ANNEE}-{ID_LOCATAIRE}"

POSTE_EXCLU = "Honoraires syndic Zeta"
POSTE_RECUP = "Ascenseur Zeta"

def _seed_base(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, ?, 0)", (ID_SOCIETE, "SCI Recharge"))
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, '9 rue de la Ventilation', 70000, 6000, 45.0, 'Loué', 0)""",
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

def _seed_regularisation_ventilee(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees,
                charges_reelles, ecart, statut)
           VALUES (?, ?, ?, 120000, 30000, -90000, 'A régulariser')""",
        (ID_REG, ANNEE, ID_LOCATAIRE))
    for ordre, (poste, mt, qp, recup) in enumerate([
        (POSTE_EXCLU, 400000, 90000, 0),
        (POSTE_RECUP, 200000, 30000, 1),
    ]):
        conn.execute(
            """INSERT INTO regularisation_lignes
                   (id_reg, ordre, poste, poste_libre, poste_parent,
                    recuperable, montant_total_syndic, quote_part_locataire, notes)
               VALUES (?, ?, ?, 1, '', ?, ?, ?, '')""",
            (ID_REG, ordre, poste, recup, mt, qp))
    conn.commit()
    conn.close()

def _lignes(db_path):
    conn = sqlite3.connect(db_path)
    r = conn.execute(
        "SELECT poste, quote_part_locataire, recuperable FROM regularisation_lignes "
        "WHERE id_reg=? ORDER BY ordre, id_ligne", (ID_REG,)).fetchall()
    conn.close()
    return r

def test_rouvrir_le_formulaire_recharge_la_ventilation(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_ventilee(db_test)

    corps = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    assert POSTE_EXCLU in corps, (
        "le poste EXCLU n'apparait nulle part a la reouverture : le bailleur "
        "ne peut pas verifier ce qu'il a retire de la facture du locataire."
    )
    assert POSTE_RECUP in corps, "le poste recuperable non plus."

def test_le_statut_recuperable_est_recharge_avec_la_ligne(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_ventilee(db_test)

    corps = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)

    bloc = corps[corps.find(POSTE_EXCLU):corps.find(POSTE_EXCLU) + 400]
    assert re.search(r'false|!1|"0"|\b0\b', bloc), (
        f"aucun indicateur « non recuperable » aupres du poste exclu.\n{bloc}"
    )

def test_un_locataire_sans_regularisation_ouvre_un_formulaire_vierge(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    corps = app_test.get(
        f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}"
    ).get_data(as_text=True)
    assert POSTE_EXCLU not in corps
    assert POSTE_RECUP not in corps

def _gabarit():
    return (Path(__file__).resolve().parent.parent / 'templates'
            / 'regularisation_form.html').read_text(encoding='utf-8')

def test_le_rejeu_des_lignes_appelle_la_VRAIE_fonction_de_creation():
    """Documentation retirée de la version publique."""
    contenu = re.sub(r'\{#.*?#\}', '', _gabarit(), flags=re.S)
    bloc = contenu[contenu.index('{% if lignes_existantes %}'):]
    bloc = bloc[:bloc.index('{% endif %}')]
    assert '_ajouterLigne(' in bloc, (
        "le rejeu n'appelle plus la fonction qui cree les lignes : l'ecran "
        f"restera vide.\n{bloc[:400]}"
    )
    assert 'lignes-container' in contenu, "le conteneur des lignes a disparu."

def test_le_rejeu_transmet_le_drapeau_recuperable_ET_poste_libre():
    """Documentation retirée de la version publique."""
    contenu = re.sub(r'\{#.*?#\}', '', _gabarit(), flags=re.S)
    bloc = contenu[contenu.index('{% if lignes_existantes %}'):]
    bloc = bloc[:bloc.index('{% endif %}')]
    assert "'true' if (lg['recuperable']" in bloc, (
        "le drapeau `recuperable` n'est plus rejoue depuis la ligne : un poste "
        f"exclu peut revenir coche, donc refacture.\n{bloc[:600]}"
    )
    assert "'true' if lg['poste_libre'] else 'false'" in bloc, (
        "`libre` n'est plus rejoue depuis `poste_libre` : un poste STANDARD "
        "revient avec son code interne dans un champ editable."
    )
    assert 'postes_libelles' in bloc, (
        "le libelle humain d'un poste standard n'est plus resolu."
    )

def test_les_montants_et_notes_sont_rejoues():
    """Documentation retirée de la version publique."""
    contenu = re.sub(r'\{#.*?#\}', '', _gabarit(), flags=re.S)
    for champ in ('ligne_montant_total_syndic', 'ligne_quote_part', 'ligne_notes'):
        assert f'input[name="{champ}"]' in contenu, (
            f"{champ} n'est plus rejoue : sa valeur revient a zero."
        )

def test_la_garde_de_contamination_croisee_est_cablee_aux_DEUX_selects():
    """Documentation retirée de la version publique."""
    contenu = re.sub(r'\{#.*?#\}', '', _gabarit(), flags=re.S)
    assert 'VENTILATION_LOC' in contenu and 'VENTILATION_ANNEE' in contenu, (
        "le couple de reference a disparu : la garde ne compare plus rien."
    )
    assert contenu.count('viderVentilationSiAutreDossier()') >= 3, (
        "la garde n'est plus cablee aux DEUX selects (locataire et annee) : "
        "changer de dossier laisserait la ventilation du precedent."
    )
    debut = contenu.index('function viderVentilationSiAutreDossier(')
    suite = contenu.find('\nfunction ', debut + 1)
    corps = contenu[debut:suite if suite != -1 else len(contenu)]
    assert 'VENTILATION_LOC' in corps and 'innerHTML' in corps, (
        f"la garde ne vide plus le conteneur.\n{corps}"
    )

def test_le_temoin_ventilation_geree_est_bien_poste_par_le_gabarit():
    """Documentation retirée de la version publique."""
    contenu = re.sub(r'\{#.*?#\}', '', _gabarit(), flags=re.S)
    balises = [b.group(0) for b in re.finditer(r'<input\b[^>]*>', contenu)
               if 'ventilation_geree' in b.group(0)]
    assert len(balises) == 1, (
        f"exactement UN temoin `ventilation_geree` attendu, trouve {len(balises)}"
    )
    assert 'type="hidden"' in balises[0] and 'value="1"' in balises[0], (
        f"le temoin doit etre un champ cache portant une valeur lue par "
        f"`_case_cochee`.\n{balises[0]}"
    )

def test_l_ecran_doublon_reaffiche_la_saisie_EN_COURS_pas_celle_en_base(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_ventilee(db_test)

    corps = app_test.post("/regularisation/ajouter", data={
        "annee": str(ANNEE), "id_locataire": ID_LOCATAIRE,
        "charges_appelees": "1200.00",
        "statut": "A régulariser", "date_reg": f"{ANNEE}-06-30",
        "ventilation_geree": "1",

        "ligne_poste": ["_libre"], "ligne_libelle": ["POSTE NEUF ALPHA"],
        "ligne_parent": [""], "ligne_montant_total_syndic": ["5000.00"],
        "ligne_quote_part": ["800.00"], "ligne_notes": [""],
        "ligne_recuperable": ["1"],
    }).get_data(as_text=True)

    assert "POSTE NEUF ALPHA" in corps, (
        "la ventilation que le bailleur vient de saisir a ete JETEE : l'ecran "
        "de confirmation lui repropose l'ancienne, et confirmer annulera "
        "silencieusement sa modification."
    )
    assert POSTE_EXCLU not in corps, (
        "l'ancienne ventilation est reaffichee par-dessus la nouvelle."
    )

def test_une_regularisation_ENTIEREMENT_non_recuperable_est_enregistrable(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_ventilee(db_test)

    donnees = {
        "annee": str(ANNEE), "id_locataire": ID_LOCATAIRE,
        "charges_appelees": "1200.00",
        "statut": "Régularisé", "date_reg": f"{ANNEE}-06-30",
        "notes": "Ravalement art. 606",
        "ventilation_geree": "1", "confirmer_zero": "1",
        "ligne_poste": ["_libre"], "ligne_libelle": ["Ravalement 606"],
        "ligne_parent": [""], "ligne_montant_total_syndic": ["10000.00"],
        "ligne_quote_part": ["1500.00"], "ligne_notes": [""],
        "ligne_recuperable": ["0"],
    }
    corps = app_test.post("/regularisation/ajouter",
                          data=donnees).get_data(as_text=True)

    assert "existe déjà" in corps, (
        "la garde « zero silencieux » refuse AVANT l'ecran de confirmation : "
        "le geste est bloque des le premier envoi."
    )

    assert "checked" in corps[corps.find('name="confirmer_zero"') - 200:
                              corps.find('name="confirmer_zero"') + 200], (
        "la case « Confirmer 0 € » revient DECOCHEE : le renvoi perdra la "
        "confirmation et le bailleur tournera en rond."
    )

    assert "Ravalement art. 606" in corps, "les notes sont perdues."
    assert "Ravalement 606" in corps, "la ventilation saisie est perdue."

    donnees["confirmer_ecrasement"] = "1"
    app_test.post("/regularisation/ajouter", data=donnees, follow_redirects=True)
    lignes = _lignes(db_test)
    assert [l[0] for l in lignes] == ["Ravalement 606"], (
        f"le remplacement n'a pas abouti : {lignes}"
    )
    assert lignes[0][2] == 0, "le poste doit rester NON recuperable."

def test_remplacer_par_un_montant_global_efface_l_ancienne_ventilation(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_ventilee(db_test)

    app_test.post("/regularisation/ajouter", data={
        "annee": str(ANNEE),
        "id_locataire": ID_LOCATAIRE,
        "charges_appelees": "1200.00",
        "charges_reelles": "1500.00",
        "statut": "A régulariser",
        "date_reg": f"{ANNEE}-06-30",
        "confirmer_ecrasement": "1",

        "ventilation_geree": "1",
    }, follow_redirects=True)

    assert _lignes(db_test) == [], (
        "les lignes de l'ancienne ventilation survivent a un enregistrement "
        f"en montant global : {_lignes(db_test)}. Le decompte du locataire "
        "affichera un tableau dont le total ne correspond a rien."
    )

def test_remplacer_par_une_AUTRE_ventilation_ne_cumule_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_regularisation_ventilee(db_test)

    app_test.post("/regularisation/ajouter", data={
        "annee": str(ANNEE),
        "id_locataire": ID_LOCATAIRE,
        "charges_appelees": "1200.00",
        "statut": "A régulariser",
        "date_reg": f"{ANNEE}-06-30",
        "confirmer_ecrasement": "1",

        "ventilation_geree": "1",
        "ligne_poste": ["_libre"],
        "ligne_libelle": ["Eau froide"],
        "ligne_parent": [""],
        "ligne_montant_total_syndic": ["1000.00"],
        "ligne_quote_part": ["250.00"],
        "ligne_notes": [""],
        "ligne_recuperable": ["1"],
    }, follow_redirects=True)

    postes = [l[0] for l in _lignes(db_test)]
    assert postes == ["Eau froide"], (
        f"l'ancienne ventilation se cumule avec la nouvelle : {postes}"
    )
