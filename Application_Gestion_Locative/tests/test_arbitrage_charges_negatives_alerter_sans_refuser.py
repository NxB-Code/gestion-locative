# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re
import sqlite3
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent

ANNEE = 2027

ID_SOCIETE = "SOC-AVOIR-NEGATIF"
ID_BIEN = "BIEN-AVOIR-NEGATIF"
ID_LOCATAIRE = "LOC-AVOIR-NEGATIF"

IDENTITE = "Avoir Testeur"

ID_LOCATAIRE_2 = "LOC-AVOIR-NEGATIF-BIS"
IDENTITE_2 = "Normal Testeur"

FRAGMENT_ALERTE = "NÉGATIF enregistré pour"

def _seed_base(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, ?, 0)",
        (ID_SOCIETE, "SCI Avoir Negatif"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, '12 rue de l Avoir', 70000, 6000, 45.0, 'Loué', 0)""",
        (ID_BIEN, ID_SOCIETE),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, ?, ?, ?, '', 'Actif', 70000, 6000, 70000,
                   70000, 0, 6000)""",
        (ID_LOCATAIRE, IDENTITE, ID_BIEN, f"{ANNEE}-01-01"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, ?, ?, ?, '', 'Actif', 70000, 6000, 70000,
                   70000, 0, 6000)""",
        (ID_LOCATAIRE_2, IDENTITE_2, ID_BIEN, f"{ANNEE}-01-01"),
    )
    conn.commit()
    conn.close()

def _lire_charges(db_path):
    conn = sqlite3.connect(db_path)
    lignes = conn.execute(
        "SELECT charges_reelles, ecart FROM regularisations_charges "
        "WHERE id_locataire=?", (ID_LOCATAIRE,)
    ).fetchall()
    conn.close()
    return lignes

def _sans_jinja(contenu):
    """Documentation retirée de la version publique."""
    contenu = re.sub(r'\{#.*?#\}', '', contenu, flags=re.S)
    contenu = re.sub(r'\{\{.*?\}\}', '', contenu, flags=re.S)
    contenu = re.sub(r'\{%.*?%\}', '', contenu, flags=re.S)
    return contenu

def _lire_lignes_ventilation(db_path):
    conn = sqlite3.connect(db_path)
    lignes = conn.execute(
        "SELECT poste, quote_part_locataire FROM regularisation_lignes").fetchall()
    conn.close()
    return lignes

def _fenetre_alerte(corps, largeur=200):
    """Documentation retirée de la version publique."""
    debut = corps.find(FRAGMENT_ALERTE)
    return "" if debut == -1 else corps[debut:debut + largeur]

def _bandeau_de_l_alerte(corps):
    """Documentation retirée de la version publique."""
    debut = corps.find(FRAGMENT_ALERTE)
    if debut == -1:
        return ""
    ouverture = corps.rfind('<div class="alert', 0, debut)
    return "" if ouverture == -1 else corps[ouverture:ouverture + 80]

def _balise_input(chemin_template, fragment_name):
    """Documentation retirée de la version publique."""
    contenu = _sans_jinja(
        (RACINE / 'templates' / chemin_template).read_text(encoding='utf-8'))
    contenu = re.sub(r'\s*=\s*', '=', contenu)
    for balise in re.finditer(r'<input\b[^>]*>', contenu):
        if fragment_name in balise.group(0):
            return balise.group(0)
    raise AssertionError(
        f"aucune balise <input> portant {fragment_name!r} dans {chemin_template} "
        "— le champ a ete renomme ou supprime, ce test ne mesure plus rien."
    )

def test_guide_charge_reelle_negative_est_bien_enregistree(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "annee": str(ANNEE),
            "id_locataire": [ID_LOCATAIRE],
            f"ca_{ID_LOCATAIRE}": "120000",
            f"cr_{ID_LOCATAIRE}": "-500.00",
        },
    )
    assert reponse.status_code == 200

    lignes = _lire_charges(db_test)
    assert len(lignes) == 1, (
        "la ligne a montant negatif doit etre ENREGISTREE : le bailleur a "
        "explicitement refuse qu'on la rejette."
    )
    assert lignes[0][0] == -50000, (
        f"charges_reelles attendu -50000 centimes, obtenu {lignes[0][0]}."
    )

def test_guide_charge_reelle_negative_declenche_une_alerte_nominative(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "annee": str(ANNEE),
            "id_locataire": [ID_LOCATAIRE],
            f"ca_{ID_LOCATAIRE}": "120000",
            f"cr_{ID_LOCATAIRE}": "-500.00",
        },
    )
    corps = reponse.get_data(as_text=True)
    assert FRAGMENT_ALERTE in corps, (
        "aucune alerte sur un montant negatif — c'est exactement le silence "
        "que l'arbitrage du bailleur demandait de rompre."
    )
    assert IDENTITE in _fenetre_alerte(corps), (
        f"l'alerte doit NOMMER le locataire concerne ({IDENTITE!r}) DANS son "
        "propre message."
    )
    assert "alert-warning" in _bandeau_de_l_alerte(corps), (
        "le signal d'alarme doit etre un bandeau ORANGE : en `success` il "
        f"s'afficherait en vert. Bandeau lu : {_bandeau_de_l_alerte(corps)!r}"
    )

def test_guide_saisie_positive_ne_declenche_aucune_alerte(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "annee": str(ANNEE),
            "id_locataire": [ID_LOCATAIRE],
            f"ca_{ID_LOCATAIRE}": "120000",
            f"cr_{ID_LOCATAIRE}": "1300.00",
        },
    )
    corps = reponse.get_data(as_text=True)
    assert FRAGMENT_ALERTE not in corps, (
        "une saisie positive ne doit declencher AUCUNE alerte de negativite."
    )
    assert _lire_charges(db_test)[0][0] == 130000

def test_guide_ligne_ecartee_n_est_jamais_annoncee_comme_negative(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "annee": str(ANNEE),
            "id_locataire": [ID_LOCATAIRE],
            f"ca_{ID_LOCATAIRE}": "abc",
            f"cr_{ID_LOCATAIRE}": "-500.00",
        },
    )
    assert reponse.status_code == 200
    assert _lire_charges(db_test) == [], (
        "une ligne a montant appele illisible ne doit rien ecrire."
    )
    corps = reponse.get_data(as_text=True)
    assert FRAGMENT_ALERTE not in corps, (
        "la ligne a ete ECARTEE : l'annoncer « negatif enregistre » serait un "
        "message faux sur une ligne qui n'a rien enregistre."
    )

def test_guide_ligne_refusee_par_la_base_n_est_jamais_annoncee_comme_negative(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    inconnu = "LOC-QUI-N-EXISTE-PAS"
    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "annee": str(ANNEE),
            "id_locataire": [inconnu],
            f"ca_{inconnu}": "120000",
            f"cr_{inconnu}": "-500.00",
        },
    )
    assert reponse.status_code == 200
    conn = sqlite3.connect(db_test)
    n = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=?",
        (inconnu,)).fetchone()[0]
    conn.close()
    assert n == 0, "un locataire inconnu ne doit rien ecrire (FOREIGN KEY)."
    corps = reponse.get_data(as_text=True)
    assert FRAGMENT_ALERTE not in corps, (
        "la ligne a ete REFUSEE par la base : l'annoncer « negatif enregistre » "
        "serait un message faux sur une ligne inexistante."
    )

    assert "charges réelles NÉGATIVES" not in corps, (
        "le bloc de resume compte une ligne negative « bien enregistree » "
        "alors que la base est vide : le compteur ne filtre pas les refus."
    )

def _post_unitaire(app_test, charges_reelles, charges_appelees="120000"):
    return app_test.post(
        "/regularisation/ajouter",
        data={
            "annee": str(ANNEE),
            "id_locataire": ID_LOCATAIRE,
            "charges_appelees": charges_appelees,
            "charges_reelles": charges_reelles,
            "statut": "A régulariser",
            "date_reg": f"{ANNEE}-06-30",
        },
        follow_redirects=True,
    )

def test_unitaire_charge_reelle_negative_est_enregistree_et_alerte(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = _post_unitaire(app_test, "-500.00")
    assert reponse.status_code == 200

    lignes = _lire_charges(db_test)
    assert len(lignes) == 1, "la regularisation doit etre enregistree, pas refusee."
    assert lignes[0][0] == -50000
    corps = reponse.get_data(as_text=True)
    assert FRAGMENT_ALERTE in corps, "le signal d'alarme doit etre affiche ici aussi."

    assert IDENTITE in _fenetre_alerte(corps), (
        "l'alerte doit nommer le locataire DANS son propre message."
    )
    assert "alert-warning" in _bandeau_de_l_alerte(corps), (
        "le signal d'alarme doit etre un bandeau ORANGE : en `success` il "
        f"s'afficherait en vert. Bandeau lu : {_bandeau_de_l_alerte(corps)!r}"
    )

def test_unitaire_saisie_positive_ne_declenche_aucune_alerte(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = _post_unitaire(app_test, "1300.00")
    assert FRAGMENT_ALERTE not in reponse.get_data(as_text=True)
    assert _lire_charges(db_test)[0][0] == 130000

def test_unitaire_charges_APPELEES_negatives_restent_refusees(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = _post_unitaire(app_test, "1300.00", charges_appelees="-120000")
    assert _lire_charges(db_test) == [], (
        "des charges APPELEES negatives doivent rester refusees."
    )
    assert "appelées ne peuvent pas être négatives" in reponse.get_data(as_text=True)

def test_unitaire_montant_demesure_est_refuse_par_un_message_explicite(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = _post_unitaire(app_test, "-1e300")
    assert _lire_charges(db_test) == [], "aucune ecriture sur un montant hors limites."
    corps = reponse.get_data(as_text=True)

    assert "Le montant des charges réelles est inexploitable" in corps, (
        "le refus doit etre explicite et nommer le champ, pas "
        "« Une erreur inattendue s'est produite »."
    )

def test_guide_l_alerte_ne_nomme_QUE_les_lignes_negatives(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "annee": str(ANNEE),
            "id_locataire": [ID_LOCATAIRE, ID_LOCATAIRE_2],
            f"ca_{ID_LOCATAIRE}": "120000",
            f"cr_{ID_LOCATAIRE}": "-500.00",
            f"ca_{ID_LOCATAIRE_2}": "120000",
            f"cr_{ID_LOCATAIRE_2}": "1300.00",
        },
    )
    fenetre = _fenetre_alerte(reponse.get_data(as_text=True))
    assert IDENTITE in fenetre, "le locataire negatif doit etre nomme."
    assert IDENTITE_2 not in fenetre, (
        f"l'alerte nomme aussi {IDENTITE_2!r}, dont le montant est POSITIF : "
        f"le signal designe des lignes saines.\n{fenetre}"
    )

def test_guide_ecart_demesure_ne_perd_pas_tout_le_lot(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)

    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "annee": str(ANNEE),
            "id_locataire": [ID_LOCATAIRE],
            f"ca_{ID_LOCATAIRE}": "9223372036854774400",
            f"cr_{ID_LOCATAIRE}": "-92233720368547744.00",
        },
    )
    assert reponse.status_code == 200, (
        "un ecart hors bornes doit etre ecarte proprement, pas faire tomber "
        "le lot par OverflowError."
    )
    assert _lire_charges(db_test) == [], "aucune ecriture sur un ecart hors bornes."

def test_unitaire_ventilation_demesuree_n_ecrit_pas_une_entete_orpheline(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post(
        "/regularisation/ajouter",
        data={
            "annee": str(ANNEE),
            "id_locataire": ID_LOCATAIRE,
            "charges_appelees": "120000",
            "charges_reelles": "0",
            "statut": "A régulariser",
            "date_reg": f"{ANNEE}-06-30",
            "ligne_poste": "_libre",
            "ligne_libelle": "Avoir demesure",
            "ligne_parent": "",
            "ligne_recuperable": "0",
            "ligne_montant_total_syndic": "0",
            "ligne_quote_part": "1e300",
            "ligne_notes": "",
        },
        follow_redirects=True,
    )
    assert reponse.status_code == 200
    entetes = _lire_charges(db_test)
    lignes = _lire_lignes_ventilation(db_test)
    assert not (entetes and not lignes), (
        "ENTETE ORPHELINE : la regularisation est enregistree mais sa "
        f"ventilation est perdue (entetes={entetes}, lignes={lignes}). "
        "Le decompte du locataire affichera un total sans aucune ligne."
    )

    assert "inexploitable" in reponse.get_data(as_text=True), (
        "le refus doit etre explicite, pas « Une erreur inattendue »."
    )

@pytest.mark.parametrize("champs, terme", [
    ({"charges_appelees": "1e300"},
     "abs(ch_app)"),
    ({"charges_reelles": "-5e16", "charges_appelees": "5e16"},
     "abs(ch_reel - ch_app) — les DEUX termes sont pourtant dans les bornes"),
    ({"total_decompte_syndic": "1e300"},
     "abs(total_decompte)"),
    ({"ligne_poste": "_libre", "ligne_libelle": "Poste", "ligne_parent": "",
      "ligne_recuperable": "1", "ligne_montant_total_syndic": "1e300",
      "ligne_quote_part": "0", "ligne_notes": ""},
     "montant_total_syndic d'une ligne — il n'entre jamais dans ch_reel"),
])
def test_unitaire_chaque_terme_de_la_garde_d_amplitude_est_isole(
        app_test, db_test, champs, terme):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    data = {
        "annee": str(ANNEE),
        "id_locataire": ID_LOCATAIRE,
        "charges_appelees": "120000",
        "charges_reelles": "0",
        "statut": "A régulariser",
        "date_reg": f"{ANNEE}-06-30",
    }
    data.update(champs)
    reponse = app_test.post("/regularisation/ajouter", data=data,
                            follow_redirects=True)
    assert reponse.status_code == 200
    assert _lire_charges(db_test) == [], (
        f"terme non garde ({terme}) : une ecriture a eu lieu malgre un montant "
        "hors bornes."
    )
    assert _lire_lignes_ventilation(db_test) == [], (
        f"terme non garde ({terme}) : des lignes de ventilation ont ete ecrites."
    )

    attendu = "hors limites" if "total_decompte_syndic" in champs else "inexploitable"
    assert attendu in reponse.get_data(as_text=True), (
        f"terme non garde ({terme}) : le bailleur recoit « Une erreur "
        "inattendue s'est produite » au lieu d'un refus explicite."
    )

def test_guide_montant_reel_demesure_est_ecarte_sans_planter(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "annee": str(ANNEE),
            "id_locataire": [ID_LOCATAIRE],
            f"ca_{ID_LOCATAIRE}": "120000",
            f"cr_{ID_LOCATAIRE}": "1e300",
        },
    )
    assert reponse.status_code == 200, (
        "un montant reel demesure doit etre ecarte, pas comparer None a 0."
    )
    assert _lire_charges(db_test) == []
    assert "inexploitable" in reponse.get_data(as_text=True)

def test_guide_charges_appelees_negatives_sont_ecartees_comme_sur_l_autre_ecran(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "annee": str(ANNEE),
            "id_locataire": [ID_LOCATAIRE],
            f"ca_{ID_LOCATAIRE}": "-200000",
            f"cr_{ID_LOCATAIRE}": "1300.00",
        },
    )
    assert reponse.status_code == 200
    assert _lire_charges(db_test) == [], (
        "des charges APPELEES negatives ne doivent rien ecrire ici non plus."
    )

def test_guide_le_verdict_du_resume_vire_a_l_orange_sur_un_negatif(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "annee": str(ANNEE),
            "id_locataire": [ID_LOCATAIRE],
            f"ca_{ID_LOCATAIRE}": "120000",
            f"cr_{ID_LOCATAIRE}": "-500.00",
        },
    )
    corps = reponse.get_data(as_text=True)
    assert "alert alert-warning d-flex align-items-center" in corps, (
        "le verdict du resume doit passer a l'orange sur un montant negatif."
    )
    assert "alert alert-success d-flex align-items-center" not in corps, (
        "le verdict du resume reste VERT a coche alors qu'une ligne negative "
        "vient d'etre signalee : le dernier mot de l'ecran contredit l'alerte."
    )
    assert "charges réelles NÉGATIVES" in corps, (
        "le bloc de resume doit dire COMBIEN de lignes sont concernees."
    )

def test_guide_la_phrase_du_verdict_n_apparait_pas_en_deux_couleurs(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "annee": str(ANNEE),
            "id_locataire": [ID_LOCATAIRE, ID_LOCATAIRE_2],
            f"ca_{ID_LOCATAIRE}": "120000",
            f"cr_{ID_LOCATAIRE}": "-500.00",
            f"ca_{ID_LOCATAIRE_2}": "120000",
            f"cr_{ID_LOCATAIRE_2}": "1300.00",
        },
    )
    corps = reponse.get_data(as_text=True)
    assert corps.count("régularisation(s) créée(s)") == 1, (
        "la phrase du verdict apparait "
        f"{corps.count('régularisation(s) créée(s)')} fois : le flash VERT "
        "survit au-dessus du bloc ORANGE qui dit la meme chose."
    )

    assert FRAGMENT_ALERTE in corps

def test_guide_une_ligne_ecartee_fait_virer_le_verdict_meme_sans_negatif(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "annee": str(ANNEE),
            "id_locataire": [ID_LOCATAIRE, ID_LOCATAIRE_2],
            f"ca_{ID_LOCATAIRE}": "abc",
            f"cr_{ID_LOCATAIRE}": "300.00",
            f"ca_{ID_LOCATAIRE_2}": "120000",
            f"cr_{ID_LOCATAIRE_2}": "1300.00",
        },
    )
    corps = reponse.get_data(as_text=True)
    assert "alert alert-success d-flex align-items-center" not in corps, (
        "le verdict du resume reste une coche VERTE alors qu'une ligne a ete "
        "ecartee et signalee en rouge juste au-dessus."
    )
    assert "alert alert-warning d-flex align-items-center" in corps

def test_guide_le_motif_d_ecartement_designe_la_bonne_grandeur(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "annee": str(ANNEE),
            "id_locataire": [ID_LOCATAIRE, ID_LOCATAIRE_2],
            f"ca_{ID_LOCATAIRE}": "-200000",
            f"cr_{ID_LOCATAIRE}": "300.00",
            f"ca_{ID_LOCATAIRE_2}": "120000",
            f"cr_{ID_LOCATAIRE_2}": "1300.00",
        },
    )
    corps = reponse.get_data(as_text=True)
    assert "Charges appelées inexploitables" in corps, (
        "un `ca_` fautif doit designer LES CHARGES APPELEES, pas « le montant "
        "saisi » : le bailleur n'a pas saisi ce champ."
    )
    assert "flux" in corps, (
        "le message doit orienter vers les FLUX, seul endroit ou ce montant "
        "se corrige — sinon le conseil boucle."
    )
    assert IDENTITE in corps, "le motif d'ecartement doit nommer le locataire."
    assert ID_LOCATAIRE not in corps.split("Charges appelées inexploitables")[1][:200], (
        "le message affiche l'identifiant technique au lieu de l'identite."
    )

def test_le_decompte_du_locataire_n_affiche_pas_un_remboursement_negatif(app_test):
    """Documentation retirée de la version publique."""
    import app as flask_app_module

    with flask_app_module.app.test_request_context():
        html = flask_app_module.app.jinja_env.get_template(
            'regularisation_decompte_locataire_pdf.html').render(
                reg={'annee': ANNEE, 'charges_appelees': 180000,
                     'charges_reelles': -55000, 'ecart': -125000,
                     'id_locataire': ID_LOCATAIRE},
                societe={'nom_societe': 'SCI Avoir Negatif', 'adresse': ''},
                tableau=[{'nom': 'Avoir syndic', 'categorie_parente': '', 'note': '',
                          'repartition': 'Décompte du syndic', 'avant': -110000, 'part': -55000}],
                today=f'{ANNEE}-06-30',
                code_verification='', qr_base64='')

    assert "Ventilation" in html, (
        "la section ventilee n'est pas rendue : le contexte du test n'est pas "
        "representatif de la piece reellement remise au locataire."
    )

    libelle = "rembourser au locataire"
    assert libelle in html, "le bloc « trop-percu a rembourser » a disparu du decompte."
    fenetre = html[html.find(libelle):html.find(libelle) + 400]

    montant = re.search(r'([-−]?)\s*([\d   ]+,\d{2})\s*€', fenetre)
    assert montant, (
        f"aucun montant formate en euros dans le bloc de remboursement — le "
        f"filtre de formatage a-t-il saute ?\n{fenetre}"
    )
    assert not montant.group(1), (
        "le decompte remis au locataire affiche un montant NEGATIF a cote de "
        f"« a rembourser » : la phrase se lit a l'envers.\n{montant.group(0)!r}"
    )
    assert "250" in montant.group(2), (
        f"montant inattendu dans le bloc de remboursement : {montant.group(0)!r}"
    )

    total = html[html.find("Total récupérable"):html.find("Total récupérable") + 400]
    assert re.search(r'[-−]\s*[\d   ]+,\d{2}\s*€', total), (
        "le « Total recuperable » a perdu son signe : un avoir y devient une "
        f"charge due par le locataire.\n{total}"
    )

def test_la_convention_de_couleur_de_l_ecart_est_unique_dans_le_logiciel():
    """Documentation retirée de la version publique."""
    inverse = re.compile(r"\['ecart'\]\s*<\s*0\s*%\}\s*text-danger")
    correcte = re.compile(r"\['ecart'\]\s*>\s*0\s*%\}\s*text-danger")
    fautifs, nb_correctes = [], 0
    for chemin in (RACINE / 'templates').rglob('*.html'):
        contenu = chemin.read_text(encoding='utf-8')
        if inverse.search(contenu):
            fautifs.append(chemin.name)
        nb_correctes += len(correcte.findall(contenu))

    assert not fautifs, (
        "convention de couleur inversee sur l'ecart de regularisation dans : "
        f"{fautifs} — un remboursement y apparait en ROUGE alors qu'il est en "
        "VERT partout ailleurs."
    )
    assert nb_correctes >= 4, (
        f"seulement {nb_correctes} expressions a la convention attendue : ce "
        "test ne mesure plus rien, le motif recherche a du changer de forme."
    )

def test_le_guide_ne_bloque_plus_la_saisie_negative_cote_navigateur():
    """Documentation retirée de la version publique."""
    balise = _balise_input('regularisation_guide.html', 'name="cr_')
    assert 'min=' not in balise, (
        "le champ « Charges reelles » du guide impose de nouveau un plancher "
        f"cote navigateur : le formulaire entier redevient non soumettable sur "
        f"une valeur negative, et l'alerte serveur inatteignable.\n{balise}"
    )

def test_la_ventilation_unitaire_accepte_un_avoir_cote_navigateur():
    """Documentation retirée de la version publique."""

    for champ in ('name="charges_reelles"',
                  'name="ligne_montant_total_syndic"', 'name="ligne_quote_part"'):
        balise = _balise_input('regularisation_form.html', champ)
        assert 'min=' not in balise, (
            f"{champ} impose de nouveau un plancher a zero : un avoir du "
            f"syndic redevient insaisissable dans la ventilation.\n{balise}"
        )
