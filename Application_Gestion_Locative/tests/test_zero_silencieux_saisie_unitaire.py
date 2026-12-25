# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re
import sqlite3
from pathlib import Path

import pytest

ANNEE = 2027
ID_SOCIETE = "SOC-ZERO-SILENCIEUX"
ID_BIEN = "BIEN-ZERO-SILENCIEUX"
ID_LOCATAIRE = "LOC-ZERO-SILENCIEUX"
IDENTITE = "Zero Testeur"

def _seed_base(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, ?, 0)", (ID_SOCIETE, "SCI Zero Silencieux"))
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, '4 rue du Silence', 70000, 6000, 45.0, 'Loué', 0)""",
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

def _lire(db_path):
    conn = sqlite3.connect(db_path)
    lignes = conn.execute(
        "SELECT charges_reelles, ecart FROM regularisations_charges "
        "WHERE id_locataire=?", (ID_LOCATAIRE,)).fetchall()
    conn.close()
    return lignes

def _post(app_test, charges_reelles, **extra):
    data = {
        "annee": str(ANNEE),
        "id_locataire": ID_LOCATAIRE,

        "charges_appelees": "1200.00",
        "charges_reelles": charges_reelles,
        "statut": "A régulariser",
        "date_reg": f"{ANNEE}-06-30",
    }
    data.update(extra)
    return app_test.post("/regularisation/ajouter", data=data,
                         follow_redirects=True)

@pytest.mark.parametrize("saisie, description", [
    ("1 234,56 €", "colle depuis un decompte de syndic, symbole compris"),
    ("abc", "texte"),
    ("", "champ vide"),
    ("--500", "double signe"),
])
def test_un_montant_illisible_ne_s_enregistre_pas_a_zero_en_silence(
        app_test, db_test, saisie, description):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = _post(app_test, saisie)
    assert reponse.status_code == 200

    lignes = _lire(db_test)
    corps = reponse.get_data(as_text=True)
    assert not lignes, (
        f"montant {description} ({saisie!r}) enregistre a "
        f"{lignes[0][0] if lignes else '?'} centimes, ecart "
        f"{lignes[1] if len(lignes) > 1 else (lignes[0][1] if lignes else '?')} : "
        "le decompte remboursera au locataire la TOTALITE de ses provisions."
    )
    assert "inexploitable" in corps or "illisible" in corps, (
        "le refus doit etre explicite : sans message, le bailleur croit sa "
        f"saisie enregistree.\nMontant : {saisie!r}"
    )

def test_un_zero_volontaire_exige_une_confirmation_comme_dans_le_guide(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = _post(app_test, "0")
    assert reponse.status_code == 200
    assert not _lire(db_test), (
        "0 EUR de charges reelles avec 1 200,00 EUR appeles doit exiger une "
        "confirmation explicite, comme dans le workflow guide."
    )

    corps = reponse.get_data(as_text=True)
    assert "pas été enregistrée" in corps, "le refus doit etre annonce."
    assert IDENTITE in corps, "le refus doit nommer le locataire concerne."
    assert "Confirmer 0" in corps, (
        "le refus doit dire COMMENT le lever, sinon c'est un cul-de-sac."
    )

def test_la_confirmation_marche_avec_la_valeur_que_poste_un_NAVIGATEUR(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    for valeur in ("1", "on", "true"):
        _seed_base(db_test)
        reponse = _post(app_test, "0", confirmer_zero=valeur)
        assert reponse.status_code == 200
        assert _lire(db_test), (
            f"une case cochee postee comme {valeur!r} n'est pas reconnue : le "
            "refus devient impossible a lever."
        )
        conn = sqlite3.connect(db_test)
        conn.execute("DELETE FROM regularisations_charges")
        conn.commit()
        conn.close()

def test_un_zero_CONFIRME_s_enregistre(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = _post(app_test, "0", confirmer_zero="1")
    assert reponse.status_code == 200
    lignes = _lire(db_test)
    assert lignes and lignes[0][0] == 0, (
        "un 0 EUR CONFIRME doit s'enregistrer : le refuser rendrait "
        "impossible une annee sans aucune charge recuperable."
    )

def test_la_case_de_confirmation_existe_et_reste_atteignable_sans_javascript():
    """Documentation retirée de la version publique."""
    chemin = (Path(__file__).resolve().parent.parent / 'templates'
              / 'regularisation_form.html')
    contenu = re.sub(r'\{#.*?#\}', '', chemin.read_text(encoding='utf-8'),
                     flags=re.S)

    assert 'name="confirmer_zero"' in contenu, (
        "la case « Confirmer 0 € » n'existe pas dans l'ecran : le refus "
        "serveur est alors un cul-de-sac, aucun geste ne peut le lever."
    )

    i = contenu.index('id="confirm_zero_wrap"')
    ouverture = contenu.rfind('<div', 0, i)
    fermeture = contenu.index('</div>', i)
    bloc = contenu[ouverture:fermeture]
    for masquage in ('d-none', 'display:none', 'display: none',
                     'hidden', 'disabled', 'visibility:hidden'):
        assert masquage not in bloc, (
            f"la case de confirmation est neutralisee des le gabarit "
            f"({masquage!r}) : sans JavaScript elle devient inatteignable, et "
            f"le refus serveur un cul-de-sac.\n{bloc}"
        )
    assert 'value="1"' in bloc, (
        "la case doit porter une valeur explicite : sans attribut `value`, un "
        "navigateur poste `on`, et toute garde ecrite `== '1'` rendrait la "
        "confirmation impossible."
    )

def test_le_guide_ecarte_aussi_un_montant_illisible(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post("/regularisation/guide", data={
        "annee": str(ANNEE),
        "id_locataire": [ID_LOCATAIRE],
        f"ca_{ID_LOCATAIRE}": "120000",
        f"cr_{ID_LOCATAIRE}": "1 234,56 €",

        f"confirmer_zero_{ID_LOCATAIRE}": "1",
    })
    assert reponse.status_code == 200
    assert not _lire(db_test), (
        "le guide enregistre 0 € sur un montant illisible : le decompte "
        "remboursera au locataire la totalite de ses provisions."
    )

def test_une_ventilation_illisible_est_refusee_et_nomme_le_poste(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post("/regularisation/ajouter", data={
        "annee": str(ANNEE), "id_locataire": ID_LOCATAIRE,
        "charges_appelees": "1200.00", "charges_reelles": "0",
        "statut": "A régulariser", "date_reg": f"{ANNEE}-06-30",
        "ligne_poste": ["_libre", "_libre"],
        "ligne_libelle": ["Ascenseur", "Chauffage"],
        "ligne_parent": ["", ""],
        "ligne_recuperable": ["1", "1"],
        "ligne_montant_total_syndic": ["2000.00", "3000.00"],
        "ligne_quote_part": ["1000.00", "3 000,00 €"],
        "ligne_notes": ["", ""],
    }, follow_redirects=True)
    assert reponse.status_code == 200
    assert not _lire(db_test), (
        "une ventilation partiellement illisible s'enregistre : le poste colle "
        "vaut 0 et le decompte du locataire affiche 0,00 € sur cette ligne."
    )
    corps = reponse.get_data(as_text=True)
    assert "Chauffage" in corps, "le refus doit NOMMER le poste fautif."

def test_charges_appelees_illisibles_sont_refusees(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = _post(app_test, "0", charges_appelees="1 200,00 €")
    assert reponse.status_code == 200
    assert not _lire(db_test), (
        "des charges appelees illisibles s'enregistrent a 0 € : le decompte "
        "annonce « Provisions versees dans l'annee : 0,00 € »."
    )

def test_les_ecritures_JS_des_montants_rafraichissent_la_confirmation():
    """Documentation retirée de la version publique."""
    chemin = (Path(__file__).resolve().parent.parent / 'templates'
              / 'regularisation_form.html')
    contenu = chemin.read_text(encoding='utf-8')
    for nom in ('chargesAuto', 'majSomme'):
        debut = contenu.index(f'function {nom}(')
        suite = contenu.find('\nfunction ', debut + 1)
        corps = contenu[debut:suite if suite != -1 else len(contenu)]
        assert 'majConfirmationZero()' in corps, (
            f"`{nom}()` ecrit un champ de montant sans rafraichir la case de "
            "confirmation : elle restera masquee alors que le serveur la reclame."
        )

@pytest.mark.parametrize("saisie, attendu", [
    ("1300.00", 130000),

    ("1300,00", 130000),
    ("1 300,00", 130000),
])
def test_un_montant_normal_ne_declenche_aucune_confirmation(
        app_test, db_test, saisie, attendu):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = _post(app_test, saisie)
    assert reponse.status_code == 200
    lignes = _lire(db_test)
    assert lignes and lignes[0][0] == attendu, (
        f"{saisie!r} devrait valoir {attendu} centimes, obtenu "
        f"{lignes[0][0] if lignes else 'rien'}."
    )

    assert "pas été enregistrée" not in reponse.get_data(as_text=True), (
        "une saisie normale ne doit declencher aucun refus."
    )
