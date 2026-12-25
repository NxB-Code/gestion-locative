"""Documentation retirée de la version publique."""
import re
import sqlite3
from pathlib import Path

import pytest

from tests.test_guide_ventilation_ecrasee_par_montant_global import (
    ANNEE, ID_LOC, NOM_LOC, ID_REG, TOTAL_VENTILE, CHARGES_APPELEES,
    _seed, _creer_regularisation_ventilee, _creer_regularisation_ravalement,
    _etat,
)

TEMPLATE = Path(__file__).resolve().parent.parent / 'templates' / 'regularisation_guide.html'

def _texte_gabarit():
    return TEMPLATE.read_text(encoding='utf-8')

def _sans_jinja(contenu):
    """Documentation retirée de la version publique."""
    contenu = re.sub(r'\{#.*?#\}', '', contenu, flags=re.S)
    contenu = re.sub(r'\{\{.*?\}\}', '', contenu, flags=re.S)
    contenu = re.sub(r'\{%.*?%\}', '', contenu, flags=re.S)
    return contenu

def _sans_commentaires_js(code):
    """Documentation retirée de la version publique."""
    code = re.sub(r'/\*.*?\*/', '', code, flags=re.S)
    return re.sub(r'//[^\n]*', '', code)

def _corps_fonction_js(contenu, nom):
    """Documentation retirée de la version publique."""
    debut = contenu.index(f'function {nom}(')
    suite = contenu.find('\nfunction ', debut + 1)
    return contenu[debut:suite if suite != -1 else len(contenu)]

def _balise_input(contenu, fragment):
    """Documentation retirée de la version publique."""
    normalise = re.sub(r'\s*=\s*', '=', _sans_jinja(contenu))
    for balise in re.finditer(r'<input\b[^>]*>', normalise):
        if fragment in balise.group(0):
            return balise.group(0)
    raise AssertionError(f"aucune balise <input> ne contient {fragment!r}")

def _input_rendu(html, name):
    """Documentation retirée de la version publique."""
    for balise in re.finditer(r'<input\b[^>]*>', html):
        if f'name="{name}"' in balise.group(0):
            return balise.group(0)
    return None

def _textarea_rendu(html, name):
    """Documentation retirée de la version publique."""
    motif = re.compile(r'<textarea\b[^>]*name="' + re.escape(name) +
                       r'"[^>]*>(.*?)</textarea>', re.S)
    trouve = motif.search(html)
    return trouve.group(1) if trouve else None

def _post(client, cr, **cases):
    data = {
        'annee':            str(ANNEE),
        'id_locataire':     [ID_LOC],
        f'ca_{ID_LOC}':     str(CHARGES_APPELEES),
        f'cr_{ID_LOC}':     str(cr),
        f'statut_{ID_LOC}': 'A régulariser',
        f'notes_{ID_LOC}':  '',
        f'id_reg_{ID_LOC}': ID_REG,
    }
    for nom, valeur in cases.items():
        data[f'{nom}_{ID_LOC}'] = valeur
    return client.post('/regularisation/guide', data=data, follow_redirects=True)

def test_refus_ventilation_reaffiche_le_formulaire_et_non_le_resume(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    html = _post(app_test, 5000).get_data(as_text=True)

    assert 'id="form-regularisation-guide"' in html
    assert f'name="cr_{ID_LOC}"' in html

    balise = _input_rendu(html, f'cr_{ID_LOC}')
    assert balise is not None and 'value="5000"' in balise, balise

def test_refus_ventilation_nomme_le_locataire_et_chiffre_ce_qui_est_en_jeu(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    html = _post(app_test, 5000).get_data(as_text=True)

    fragment = 'Ventilation détaillée non remplacée pour'
    assert fragment in html, "le bandeau de refus a disparu"
    debut = html.index(fragment)
    ouverture = html.rfind('<div class="alert', 0, debut)
    assert ouverture != -1, "le message de refus n'est pas dans un bandeau"
    entete = html[ouverture:ouverture + 120]

    assert 'alert-dismissible' in entete, (
        f"le refus n'est pas dans un bandeau de flash : {entete}"
    )
    assert 'd-none' not in entete, (
        f"le refus est annonce dans un bandeau masque : {entete}"
    )
    assert 'alert-danger' in entete, (
        f"le refus est annonce dans un bandeau qui n'est pas rouge : {entete}"
    )

    from helpers import montant_fr
    bandeau = html[debut:debut + 500]
    assert NOM_LOC in bandeau
    assert '2 poste(s)' in bandeau
    assert montant_fr(TOTAL_VENTILE) in bandeau

    assert 'Remplacer la ventilation' in bandeau
    assert _input_rendu(html, f'remplacer_ventilation_{ID_LOC}') is not None

def test_lot_partiellement_valide_ecrit_la_ligne_saine_et_rend_le_geste(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO biens (id_bien, id_societe, adresse_complete,
               loyer_hc_base, charges_base, surface_m2, statut_bien, archive)
           VALUES ('BIEN-J2-SAIN', 'SOC-J2-VENTIL', '3 rue Saine',
                   70000, 6000, 30.0, 'Loué', 0)""")
    conn.execute(
        """INSERT INTO locataires (id_locataire, identite_complete,
               id_bien_affecte, date_entree_bail, date_expiration_bail,
               statut_locataire, loyer_hc_bail, charges_bail, depot_garantie,
               loyer_hc_indexe, charges_actuelles)
           VALUES ('LOC-J2-SANS-VENTIL', 'Global Bernard', 'BIEN-J2-SAIN',
                   '2024-01-01', '', 'Actif', 70000, 6000, 70000, 70000, 6000)""")
    for mois in range(1, 4):
        conn.execute(
            """INSERT INTO flux_financiers (id_transaction, mois_facturation,
                   id_locataire, loyer_hc_appele, charges_appelees,
                   total_appele, total_encaisse_reel, statut_paiement)
               VALUES (?, ?, 'LOC-J2-SANS-VENTIL', 70000, 6000, 76000, 76000, 'Soldé')""",
            (f"TX-J2-SAIN-{mois:02d}", f"{ANNEE}-{mois:02d}"))
    conn.commit()
    conn.close()

    resp = app_test.post('/regularisation/guide', data={
        'annee':                          str(ANNEE),
        'id_locataire':                   [ID_LOC, 'LOC-J2-SANS-VENTIL'],
        f'ca_{ID_LOC}':                   str(CHARGES_APPELEES),
        f'cr_{ID_LOC}':                   '5000',
        f'statut_{ID_LOC}':               'A régulariser',
        f'id_reg_{ID_LOC}':               ID_REG,
        'ca_LOC-J2-SANS-VENTIL':          str(CHARGES_APPELEES),
        'cr_LOC-J2-SANS-VENTIL':          '400',
        'statut_LOC-J2-SANS-VENTIL':      'A régulariser',
    }, follow_redirects=True)
    assert resp.status_code == 200

    reel, nb_lignes, _ = _etat(db_test)
    assert reel == TOTAL_VENTILE
    assert nb_lignes == 2
    conn = sqlite3.connect(db_test)
    autre = conn.execute(
        "SELECT charges_reelles FROM regularisations_charges WHERE id_locataire=?",
        ('LOC-J2-SANS-VENTIL',)).fetchone()
    conn.close()
    assert autre is not None and autre[0] == 40000

    html = resp.get_data(as_text=True)

    assert 'id="form-regularisation-guide"' in html, (
        "le bailleur atterrit sur un ecran qui ne porte pas la case demandee"
    )
    assert _input_rendu(html, f'remplacer_ventilation_{ID_LOC}') is not None
    assert NOM_LOC in html

    assert 'Global Bernard' in html
    assert 'bien enregistrées' in html

def test_confirmation_zero_survit_a_un_refus_de_ventilation(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    html = _post(app_test, 0, confirmer_zero='1').get_data(as_text=True)

    reel, nb_lignes, _ = _etat(db_test)
    assert reel == TOTAL_VENTILE
    assert nb_lignes == 2
    assert 'id="form-regularisation-guide"' in html

    balise = _input_rendu(html, f'confirmer_zero_{ID_LOC}')
    assert balise is not None, "la case Confirmer 0 EUR a disparu du formulaire"
    assert 'checked' in balise, (
        "la confirmation 0 EUR revient DECOCHEE apres un refus : le bailleur "
        "la reperd a chaque renvoi -> cul-de-sac a deux cases"
    )

def test_remplacement_ventilation_survit_a_un_refus_de_zero(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    html = _post(app_test, 0, remplacer_ventilation='on').get_data(as_text=True)

    reel, nb_lignes, _ = _etat(db_test)
    assert reel == TOTAL_VENTILE
    assert nb_lignes == 2
    assert 'id="form-regularisation-guide"' in html

    balise = _input_rendu(html, f'remplacer_ventilation_{ID_LOC}')
    assert balise is not None
    assert 'checked' in balise, (
        "la case de remplacement revient DECOCHEE quand le refus vient du 0 EUR"
    )

def test_regularisation_supprimee_puis_ressaisie_par_le_guide(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    app_test.post(f'/regularisation/{ID_REG}/supprimer', follow_redirects=True)
    conn = sqlite3.connect(db_test)
    archive = conn.execute(
        "SELECT archive FROM regularisations_charges WHERE id_reg=?",
        (ID_REG,)).fetchone()
    nb_lignes_apres_suppression = conn.execute(
        "SELECT COUNT(*) FROM regularisation_lignes WHERE id_reg=?",
        (ID_REG,)).fetchone()[0]
    conn.close()
    assert archive is not None and archive[0] == 1, "la suppression n'archive pas"
    assert nb_lignes_apres_suppression == 2, (
        "la suppression efface deja les postes : ce scenario n'existe plus"
    )

    html = app_test.get(f'/regularisation/guide?annee={ANNEE}').get_data(as_text=True)
    assert 'Ventilée en' not in html
    assert f'remplacer_ventilation_{ID_LOC}' not in html, (
        "la case est offerte sur une ligne que le guide presente comme vierge"
    )

    resp = _post(app_test, 5000)
    assert resp.status_code == 200

    reel, nb_lignes, _ = _etat(db_test)
    assert reel == 500000, (
        "la regularisation supprimee ne peut plus etre ressaisie par le guide "
        "-- refus demandant de cocher une case absente de la page"
    )
    assert nb_lignes == 0, (
        "les postes de la regularisation supprimee survivent sous le nouveau "
        "total : le tableau du locataire ne totalise pas"
    )

    assert NOM_LOC in resp.get_data(as_text=True)

def test_les_deux_cases_ensemble_debloquent_le_ravalement_article_606(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    resp = _post(app_test, 0, confirmer_zero='1', remplacer_ventilation='1')
    assert resp.status_code == 200

    reel, nb_lignes, _ = _etat(db_test)
    assert reel == 0, "le ravalement art. 606 reste inenregistrable"
    assert nb_lignes == 0

def test_ecart_reaffiche_apres_refus_est_en_centimes(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    html = _post(app_test, '1250,00').get_data(as_text=True)
    from helpers import montant_fr

    assert montant_fr(107000) in html

    assert montant_fr(-16750) not in html

def test_effacement_annonce_ce_qu_il_emporte_de_fiscal(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    from db.loyers import (sauvegarder_regularisations_groupees,
                           save_regularisation_lignes)
    sauvegarder_regularisations_groupees(ANNEE, [{
        'id_locataire': ID_LOC, 'charges_appelees': CHARGES_APPELEES,
        'charges_reelles': 90000, 'statut': 'Régularisé', 'notes': '',
    }])

    save_regularisation_lignes(ID_REG, [
        {'poste': 'ascenseur', 'quote_part_locataire': 90000,
         'montant_total_syndic': 900000, 'recuperable': 1, 'ordre': 0},
        {'poste': 'Ravalement (art. 606)', 'quote_part_locataire': 30000,
         'montant_total_syndic': 300000, 'recuperable': 0, 'ordre': 1},
    ])

    html = _post(app_test, 1000, remplacer_ventilation='1').get_data(as_text=True)

    reel, nb_lignes, _ = _etat(db_test)
    assert reel == 100000 and nb_lignes == 0

    from helpers import montant_fr

    assert 'NON récupérables' in html, (
        "le message ne dit pas que des postes non recuperables sont partis"
    )
    assert '2072' in html and 'D3' in html, (
        "la consequence fiscale de la destruction est passee sous silence"
    )
    assert montant_fr(30000) in html

def test_refus_voisin_reste_visible_quand_le_formulaire_remplace_le_resume(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    resp = app_test.post('/regularisation/guide', data={
        'annee':                  str(ANNEE),
        'id_locataire':           [ID_LOC, 'LOC-FANTOME-J2'],
        f'ca_{ID_LOC}':           str(CHARGES_APPELEES),
        f'cr_{ID_LOC}':           '5000',
        f'statut_{ID_LOC}':       'A régulariser',
        f'id_reg_{ID_LOC}':       ID_REG,
        'ca_LOC-FANTOME-J2':      str(CHARGES_APPELEES),
        'cr_LOC-FANTOME-J2':      '400',
        'statut_LOC-FANTOME-J2':  'A régulariser',
    }, follow_redirects=True)
    html = resp.get_data(as_text=True)

    assert 'id="form-regularisation-guide"' in html

    assert 'LOC-FANTOME-J2' in html, (
        "une ligne refusee par la couche base disparait sans un mot"
    )
    assert 'locataire inconnu' in html

def test_refus_de_ventilation_n_est_pas_redit_en_jargon_interne(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    html = _post(app_test, 5000).get_data(as_text=True)

    assert 'Ventilation détaillée non remplacée pour' in html
    assert 'Lignes refusées à' not in html, (
        "le refus de ventilation est redit dans le bandeau generique, en "
        "jargon interne et sans le geste de sortie"
    )

def test_resurrection_d_une_regularisation_supprimee_se_dit_toujours(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()
    app_test.post(f'/regularisation/{ID_REG}/supprimer', follow_redirects=True)

    resp = _post(app_test, '1200,00')
    html = resp.get_data(as_text=True)

    reel, nb_lignes, _ = _etat(db_test)
    assert reel == TOTAL_VENTILE
    assert nb_lignes == 2, "la ventilation a ete effacee alors que rien ne change"
    conn = sqlite3.connect(db_test)
    archive = conn.execute(
        "SELECT archive FROM regularisations_charges WHERE id_reg=?",
        (ID_REG,)).fetchone()[0]
    conn.close()
    assert archive == 0, "la regularisation supprimee n'a pas ete reactivee"

    assert 'supprimée puis ressaisie' in html, (
        "une regularisation SUPPRIMEE ressuscite sans un mot"
    )
    assert 'conservée telle quelle' in html

    assert 'REMPLACÉE par le montant global' not in html, (
        "deux messages contradictoires sur la meme ligne"
    )

def test_reactivation_qui_efface_ne_dit_pas_aussi_remplacement_demande(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()
    app_test.post(f'/regularisation/{ID_REG}/supprimer', follow_redirects=True)

    html = _post(app_test, 5000).get_data(as_text=True)

    _, nb_lignes, _ = _etat(db_test)
    assert nb_lignes == 0
    assert 'supprimée puis ressaisie' in html
    assert 'REMPLACÉE par le montant global' not in html, (
        "le bailleur lit qu'il a demande un remplacement qu'il n'a pas demande"
    )

def test_case_zero_est_atteignable_sans_javascript_sur_un_GET(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ravalement()

    html = app_test.get(f'/regularisation/guide?annee={ANNEE}').get_data(as_text=True)
    i = html.index(f'id="confirm_zero_wrap_{ID_LOC}"')
    bloc = html[html.rfind('<div', 0, i):i]
    assert 'd-none' not in bloc, (
        "la case Confirmer 0 EUR est masquee des le GET : sans JavaScript, "
        f"le ravalement art. 606 n'est plus enregistrable : {bloc}"
    )

def test_garde_de_reactivation_couvre_toute_valeur_d_archive(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE regularisations_charges SET archive=2 WHERE id_reg=?",
                 (ID_REG,))
    conn.commit()
    conn.close()

    html = app_test.get(f'/regularisation/guide?annee={ANNEE}').get_data(as_text=True)
    assert f'remplacer_ventilation_{ID_LOC}' not in html

    resp = _post(app_test, 5000)
    assert resp.status_code == 200
    reel, nb_lignes, _ = _etat(db_test)
    assert reel == 500000, (
        "archive=2 rouvre le cul-de-sac : refus renvoyant vers une case absente"
    )
    assert nb_lignes == 0

def test_fiche_de_rapprochement_reste_atteignable_depuis_le_guide(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    html = app_test.get(f'/regularisation/guide?annee={ANNEE}').get_data(as_text=True)
    assert f'/regularisation/{ID_REG}/rapprochement' in html, (
        "la fiche de rapprochement n'est atteignable par aucun lien"
    )

def test_guide_ne_detruit_pas_une_note_deja_enregistree(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE regularisations_charges SET notes=? WHERE id_reg=?",
                 ('Decompte Gerimmo recu le 12 mars', ID_REG))
    conn.commit()
    conn.close()

    html = app_test.get(f'/regularisation/guide?annee={ANNEE}').get_data(as_text=True)
    contenu = _textarea_rendu(html, f'notes_{ID_LOC}')
    assert contenu is not None, "le champ notes n'est plus un textarea"
    assert 'Decompte Gerimmo recu le 12 mars' in contenu, (
        f"le guide affiche un champ notes VIDE et l'ecrira tel quel : {contenu}"
    )

def test_note_multiligne_n_est_pas_aplatie_par_le_guide(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE regularisations_charges SET notes=? WHERE id_reg=?",
                 ('Ligne un\nLigne deux', ID_REG))
    conn.commit()
    conn.close()

    html = app_test.get(f'/regularisation/guide?annee={ANNEE}').get_data(as_text=True)
    contenu = _textarea_rendu(html, f'notes_{ID_LOC}')
    assert contenu is not None, (
        "le champ notes est un <input> : une note multi-lignes sera aplatie"
    )
    assert 'Ligne un' in contenu and 'Ligne deux' in contenu
    assert '\n' in contenu, f"le retour a la ligne a disparu du rendu : {contenu!r}"

def _seed_second_locataire(db_path, id_loc='LOC-J2-SANS-VENTIL',
                           nom='Global Bernard', id_bien='BIEN-J2-SAIN'):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete,
               loyer_hc_base, charges_base, surface_m2, statut_bien, archive)
           VALUES (?, 'SOC-J2-VENTIL', '3 rue Saine',
                   70000, 6000, 30.0, 'Loué', 0)""", (id_bien,))
    conn.execute(
        """INSERT OR IGNORE INTO locataires (id_locataire, identite_complete,
               id_bien_affecte, date_entree_bail, date_expiration_bail,
               statut_locataire, loyer_hc_bail, charges_bail, depot_garantie,
               loyer_hc_indexe, charges_actuelles)
           VALUES (?, ?, ?, '2024-01-01', '', 'Actif',
                   70000, 6000, 70000, 70000, 6000)""", (id_loc, nom, id_bien))
    for mois in range(1, 4):
        conn.execute(
            """INSERT OR IGNORE INTO flux_financiers (id_transaction,
                   mois_facturation, id_locataire, loyer_hc_appele,
                   charges_appelees, total_appele, total_encaisse_reel,
                   statut_paiement)
               VALUES (?, ?, ?, 70000, 6000, 76000, 76000, 'Soldé')""",
            (f"TX-{id_loc}-{mois:02d}", f"{ANNEE}-{mois:02d}", id_loc))
    conn.commit()
    conn.close()

def test_ligne_non_saisie_n_annonce_pas_un_remboursement_fantome(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()
    _seed_second_locataire(db_test)

    resp = app_test.post('/regularisation/guide', data={
        'annee':                     str(ANNEE),
        'id_locataire':              [ID_LOC, 'LOC-J2-SANS-VENTIL'],
        f'ca_{ID_LOC}':              str(CHARGES_APPELEES),
        f'cr_{ID_LOC}':              '5000',
        f'statut_{ID_LOC}':          'A régulariser',
        f'id_reg_{ID_LOC}':          ID_REG,
        'ca_LOC-J2-SANS-VENTIL':     str(CHARGES_APPELEES),
        'cr_LOC-J2-SANS-VENTIL':     '',
        'statut_LOC-J2-SANS-VENTIL': 'A régulariser',
    }, follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert 'id="form-regularisation-guide"' in html

    debut = html.index('id="ecart_LOC-J2-SANS-VENTIL"')
    cellule = html[debut:debut + 300]
    from helpers import montant_fr
    assert montant_fr(-CHARGES_APPELEES) not in cellule, (
        f"un remboursement est annonce sur une ligne non saisie : {cellule}"
    )
    assert 'Remboursement' not in cellule, cellule
    assert '—' in cellule, cellule

def test_montant_illisible_n_est_pas_remplace_par_une_valeur_plausible(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    html = _post(app_test, '1 234,56 €').get_data(as_text=True)
    balise = _input_rendu(html, f'cr_{ID_LOC}')
    assert balise is not None
    assert 'value="1200.00"' not in balise, (
        "le champ reaffiche la valeur EN BASE sous un message disant que la "
        f"saisie est inexploitable : {balise}"
    )

def test_champ_vide_sur_une_ligne_deja_saisie_rend_la_case_zero_atteignable(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    html = _post(app_test, '').get_data(as_text=True)

    balise = _input_rendu(html, f'cr_{ID_LOC}')
    assert balise is not None and 'value="1200.00"' not in balise, balise
    i = html.index('id="confirm_zero_wrap_')
    bloc = html[html.rfind('<div', 0, i):i]
    assert 'd-none' not in bloc, (
        "la case de confirmation 0 EUR est masquee alors que le message "
        f"demande de la cocher : {bloc}"
    )

def test_notes_survivent_a_un_refus(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    html = _post(app_test, 5000, notes='Decompte syndic recu le 12 mars').get_data(as_text=True)
    contenu = _textarea_rendu(html, f'notes_{ID_LOC}')
    assert contenu is not None, "le champ notes n'est plus un textarea"
    assert 'Decompte syndic recu le 12 mars' in contenu, contenu

def test_gabarit_expose_la_ventilation_au_champ_de_saisie(app_test):
    """Documentation retirée de la version publique."""
    balise = _balise_input(_texte_gabarit(), 'name="cr_')
    assert 'data-nb-ventile=' in balise, balise
    assert 'data-total-ventile=' in balise, balise
    assert 'toggleRemplacerVentilation(' in balise, (
        "le champ de saisie ne rappelle plus la bascule de la case de "
        f"remplacement : {balise}"
    )

def test_corps_de_la_bascule_js_compare_bien_les_montants(app_test):
    """Documentation retirée de la version publique."""

    contenu = _sans_commentaires_js(_texte_gabarit())
    corps = _corps_fonction_js(contenu, 'toggleRemplacerVentilation')

    assert 'data-total-ventile' in corps, corps
    assert 'data-nb-ventile' in corps, corps

    assert 'Math.round' in corps, corps
    assert '* 100' in corps, corps

    assert "classList.remove('d-none')" in corps, corps
    assert "classList.add('d-none')" in corps, corps

    apres_signature = corps[corps.index('{') + 1:].strip()
    assert apres_signature.startswith('const crInput'), (
        "la premiere instruction de la bascule n'est plus la lecture du "
        f"champ : le corps est neutralise en tete : {apres_signature[:120]}"
    )

    assert 'crCentimes !== totalVentile' in corps, (
        f"la comparaison ne porte plus sur le total ventile : {corps}"
    )
    assert 'crCentimes !== nbVentile' not in corps, corps

    assert 'nbVentile === 0' in corps, corps
    assert 'nbVentile !== 0' not in corps, (
        f"une sortie anticipee inversee neutralise la bascule : {corps}"
    )

    debut_dom = contenu.index("addEventListener('DOMContentLoaded'")
    bloc_dom = contenu[debut_dom:debut_dom + 600]
    assert 'if (id) toggleRemplacerVentilation(id);' in bloc_dom, (
        "la bascule n'est plus appelee au chargement : une ligne deja "
        f"incoherente n'offre plus sa case tant que rien n'est retape : {bloc_dom}"
    )

def test_case_de_remplacement_est_atteignable_et_poste_une_valeur(app_test):
    """Documentation retirée de la version publique."""
    contenu = _texte_gabarit()
    i = contenu.index('id="remplacer_ventilation_wrap_')
    ouverture = contenu.rfind('<div', 0, i)
    fermeture = contenu.index('</div>', i)
    bloc = contenu[ouverture:fermeture]

    assert 'value="1"' in bloc, bloc
    for neutralisation in ('disabled', 'readonly', 'display:none',
                           'display: none', 'visibility:hidden'):
        assert neutralisation not in bloc, (
            f"{neutralisation!r} neutralise la case de remplacement : {bloc}"
        )

    balise_wrap = bloc[:bloc.index('>') + 1]
    assert '{% if' in balise_wrap, balise_wrap
    assert 'd-none{% endif %}' in balise_wrap, (
        "le masquage de la case de remplacement n'est plus gouverne par sa "
        "condition : sans JavaScript, plus aucun geste ne leve le refus : "
        f"{balise_wrap}"
    )

def test_gabarit_reporte_les_deux_cases_cochees(app_test):
    """Documentation retirée de la version publique."""
    contenu = _texte_gabarit()
    for cle, name in (('confirmer_zero_coche', 'confirmer_zero_'),
                      ('remplacer_ventilation_coche', 'remplacer_ventilation_')):
        i = contenu.index(f'name="{name}{{{{')
        fin = contenu.index('>', i)
        balise = contenu[contenu.rfind('<input', 0, i):fin]
        assert 'checked' in balise, f"{name} ne reporte pas son etat : {balise}"
        assert cle in balise, f"{name} ne lit pas {cle} : {balise}"

def test_badge_de_ventilation_est_permanent_et_chiffre(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    html = app_test.get(f'/regularisation/guide?annee={ANNEE}').get_data(as_text=True)
    from helpers import montant_fr

    assert 'Ventilée en 2 poste(s)' in html
    assert montant_fr(TOTAL_VENTILE) in html

def test_badge_dit_aucun_recuperable_sur_un_ravalement_article_606(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ravalement()

    html = app_test.get(f'/regularisation/guide?annee={ANNEE}').get_data(as_text=True)
    from helpers import montant_fr

    assert 'Ventilée en 2 poste(s)' in html
    assert 'aucun récupérable' in html, (
        "le badge chiffre des postes NON recuperables comme s'ils etaient dus"
    )
    assert montant_fr(420000) not in html

    balise = _input_rendu(html, f'cr_{ID_LOC}')
    assert balise is not None and 'data-total-ventile="0"' in balise, balise

def test_cle_de_remplacement_absente_ne_vaut_JAMAIS_confirmation(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()
    from db.loyers import sauvegarder_regularisations_groupees

    crees, maj, traitees = sauvegarder_regularisations_groupees(ANNEE, [{
        'id_locataire':     ID_LOC,
        'charges_appelees': CHARGES_APPELEES,
        'charges_reelles':  500000,
        'statut':           'A régulariser',
        'notes':            '',

    }])

    reel, nb_lignes, _ = _etat(db_test)
    assert nb_lignes == 2, "la ventilation a ete effacee sans que rien ne le demande"
    assert reel == TOTAL_VENTILE
    assert crees == 0 and maj == 0
    assert traitees and traitees[0].get('refus') == 'ventilation détaillée à confirmer'

def test_ligne_coherente_n_affiche_pas_la_case_de_remplacement(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _creer_regularisation_ventilee()

    html = app_test.get(f'/regularisation/guide?annee={ANNEE}').get_data(as_text=True)
    i = html.index('id="remplacer_ventilation_wrap_')
    bloc = html[html.rfind('<div', 0, i):i]
    assert 'd-none' in bloc, (
        "la case de remplacement est offerte sur une ligne cohérente"
    )

def _rendre_decompte(charges_reelles, lignes):
    import app as flask_app_module
    from services.documents_regularisation import lignes_du_tableau

    recup = [lg for lg in lignes if lg['recuperable'] == 1]
    boucle = bool(recup) and sum(lg['quote_part_locataire'] for lg in recup) == charges_reelles
    detail = [{'categorie': lg['poste'], 'montant_syndic': lg['montant_total_syndic'],
               'montant': lg['quote_part_locataire']} for lg in recup] if boucle else []
    tableau = lignes_du_tableau({'detail_source': 'lignes' if boucle else None, 'detail_postes': detail}, lignes)
    with flask_app_module.app.test_request_context():
        return flask_app_module.app.jinja_env.get_template(
            'regularisation_decompte_locataire_pdf.html').render(
                reg={'annee': ANNEE, 'charges_appelees': CHARGES_APPELEES,
                     'charges_reelles': charges_reelles,
                     'ecart': charges_reelles - CHARGES_APPELEES,
                     'id_locataire': ID_LOC},
                societe={'nom_societe': 'SCI Ventilation J2', 'adresse': ''},
                lignes=lignes, tableau=tableau,
                today=f'{ANNEE}-06-30',
                code_verification='', qr_base64='')

_LIGNES_VENTILEES = [
    {'poste': 'Ascenseur', 'poste_parent': '', 'recuperable': 1,
     'montant_total_syndic': 900000, 'quote_part_locataire': 90000, 'notes': ''},
    {'poste': 'Eau froide', 'poste_parent': '', 'recuperable': 1,
     'montant_total_syndic': 300000, 'quote_part_locataire': 30000, 'notes': ''},
]

def test_decompte_imprime_le_tableau_quand_il_totalise(app_test):
    """Documentation retirée de la version publique."""
    html = _rendre_decompte(TOTAL_VENTILE, _LIGNES_VENTILEES)
    assert 'Ventilation des charges récupérables par poste' in html
    assert 'Ascenseur' in html
    assert 'Total récupérable à votre charge' in html

def test_decompte_n_imprime_pas_un_tableau_qui_ne_totalise_pas(app_test):
    """Documentation retirée de la version publique."""
    html = _rendre_decompte(500000, _LIGNES_VENTILEES)
    assert 'Ventilation des charges récupérables par poste' not in html, (
        "le decompte du locataire imprime un tableau a 1 200 EUR sous un "
        "total de 5 000 EUR"
    )
    assert 'Ascenseur' not in html

    from helpers import montant_fr
    assert montant_fr(500000) in html

def test_decompte_sans_ventilation_reste_inchange(app_test):
    """Documentation retirée de la version publique."""
    html = _rendre_decompte(500000, [])
    assert 'Ventilation des charges récupérables par poste' not in html
    from helpers import montant_fr
    assert montant_fr(500000) in html

def test_decompte_imprime_le_tableau_sur_une_ventilation_MIXTE(app_test):
    """Documentation retirée de la version publique."""
    html = _rendre_decompte(100000, [
        {'poste': 'Ascenseur', 'poste_parent': '', 'recuperable': 1,
         'montant_total_syndic': 1000000, 'quote_part_locataire': 100000,
         'notes': ''},
        {'poste': 'Ravalement (art. 606)', 'poste_parent': '', 'recuperable': 0,
         'montant_total_syndic': 500000, 'quote_part_locataire': 50000,
         'notes': ''},
    ])
    assert 'Ventilation des charges récupérables par poste' in html, (
        "le tableau disparait d'un decompte JUSTE des qu'un poste non "
        "recuperable coexiste"
    )
    assert 'Ascenseur' in html

    assert 'Ravalement' not in html

def test_repli_du_decompte_laisse_une_trace_au_journal(app_test, db_test, caplog):
    """Documentation retirée de la version publique."""
    import logging as _logging
    _seed(db_test)
    _creer_regularisation_ventilee()

    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE regularisations_charges SET charges_reelles=500000 "
                 "WHERE id_reg=?", (ID_REG,))
    conn.commit()
    conn.close()

    with caplog.at_level(_logging.WARNING):
        app_test.get(f'/regularisation/{ID_REG}/decompte/pdf')

    traces = [r.getMessage() for r in caplog.records
              if 'ventilation incoherente' in r.getMessage()]
    assert traces, (
        "le tableau est retire de la piece du locataire sans que rien ne le "
        "consigne nulle part"
    )
    assert '120000' in traces[0] and '500000' in traces[0], traces[0]

def test_trace_du_journal_suit_le_gabarit_a_la_lettre_sur_recuperable_NULL(
        app_test, db_test, caplog):
    """Documentation retirée de la version publique."""
    import logging as _logging
    _seed(db_test)
    _creer_regularisation_ventilee()
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE regularisation_lignes SET recuperable=NULL "
                 "WHERE id_reg=? AND poste='eau_froide'", (ID_REG,))
    conn.commit()
    conn.close()

    with caplog.at_level(_logging.WARNING):
        app_test.get(f'/regularisation/{ID_REG}/decompte/pdf')

    traces = [r.getMessage() for r in caplog.records
              if 'ventilation incoherente' in r.getMessage()]

    assert not traces, traces

def test_decompte_tout_non_recuperable_n_invente_pas_de_tableau(app_test):
    """Documentation retirée de la version publique."""
    html = _rendre_decompte(0, [
        {'poste': 'Ravalement (art. 606)', 'poste_parent': '', 'recuperable': 0,
         'montant_total_syndic': 4000000, 'quote_part_locataire': 400000,
         'notes': ''},
    ])
    assert 'Ventilation des charges récupérables par poste' not in html
    assert 'Ravalement' not in html
