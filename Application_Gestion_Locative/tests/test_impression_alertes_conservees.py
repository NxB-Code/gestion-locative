# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re
import sqlite3

from html.parser import HTMLParser
from pathlib import Path

_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / 'templates'

def _classe_de(balise):
    m = re.search(r'\bclass="([^"]*)"', balise)
    return m.group(1) if m else ''

def _a_force_print(balise):
    """Documentation retirée de la version publique."""
    return 'force-print' in _classe_de(balise).split()

def _balise_ouvrante_testid(html, testid):
    """Documentation retirée de la version publique."""
    i = html.index(f'data-testid="{testid}"')
    debut = html.rfind('<div', 0, i)
    assert debut != -1, f"aucun <div ouvrant avant data-testid={testid!r}"
    fin = html.index('>', i)
    return html[debut:fin + 1]

def _balise_alert_div_avant(html, texte_repere):
    """Documentation retirée de la version publique."""
    i = html.index(texte_repere)
    debut = html.rfind('<div class="alert', 0, i)
    assert debut != -1, f"aucun <div class=\"alert...> avant {texte_repere!r}"
    fin = html.index('>', debut)
    return html[debut:fin + 1]

def _bloc_balance_testid(html, testid):
    """Documentation retirée de la version publique."""
    i = html.index(f'data-testid="{testid}"')
    debut = html.rfind('<div', 0, i)
    assert debut != -1, f"aucun <div ouvrant avant data-testid={testid!r}"
    pos = debut
    profondeur = 0
    while True:
        prochain_open = html.find('<div', pos + 1)
        prochain_close = html.find('</div>', pos + 1)
        assert prochain_close != -1, f"aucune fermeture pour le bloc {testid}"
        if prochain_open != -1 and prochain_open < prochain_close:
            profondeur += 1
            pos = prochain_open
        elif profondeur == 0:
            fin = prochain_close + len('</div>')
            return html[debut:fin]
        else:
            profondeur -= 1
            pos = prochain_close

def test_verrou1_regle_print_masque_alert_not_force_print_pas_alert_nu():
    """Documentation retirée de la version publique."""
    source = (_TEMPLATES_DIR / 'base.html').read_text(encoding='utf-8')

    m = re.search(
        r'\.sidebar,\s*\.topbar,\s*\.btn,\s*\.no-print,\s*([^,]+),\s*nav,',
        source)
    assert m, (
        "la liste de masquage @media print (.sidebar, .topbar, .btn, "
        ".no-print, ..., nav, ...) est introuvable ou a changé de forme "
        "dans templates/base.html."
    )
    selecteur = m.group(1).strip()
    assert selecteur == '.alert:not(.force-print)', (
        f"le 3e sélecteur de la liste de masquage est {selecteur!r}, "
        "attendu '.alert:not(.force-print)'. Un simple '.alert' nu (le "
        "défaut d'origine) ou un '.alert:not(.force-print)' mal orthographié "
        "satisferaient une recherche de sous-chaîne mais pas cette égalité."
    )

def _seed_locataire_bilan(db_path, suffixe, date_expiration='2026-01-31'):
    """Documentation retirée de la version publique."""
    id_bien = f'BIEN-IMPR-{suffixe}'
    id_loc = f'LOC-IMPR-{suffixe}'
    id_soc = f'SOC-IMPR-{suffixe}'
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, ?, 0)", (id_soc, f'SCI Impression {suffixe}'))
    conn.execute(
        "INSERT OR IGNORE INTO biens "
        "(id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
        " surface_m2, statut_bien, archive) "
        "VALUES (?, ?, ?, 70000, 6000, 40.0, 'Loué', 0)",
        (id_bien, id_soc, f'{suffixe} rue du Bilan'))
    conn.execute(
        "INSERT OR IGNORE INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, solde_report, charges_actuelles) "
        "VALUES (?, ?, ?, '2025-01-01', ?, 'Sorti', 70000, 6000, 70000, "
        "        70000, 0, 6000)",
        (id_loc, f'Bilan Testeur {suffixe}', id_bien, date_expiration))
    conn.commit()
    conn.close()
    return id_loc

def _seed_flux_bilan(db_path, id_loc, mois, loyer_hc, charges, encaisse):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO flux_financiers "
        "(id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
        " charges_appelees, total_appele, total_encaisse_reel, statut_paiement) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (f'TX-IMPR-{id_loc}-{mois}', mois, id_loc, loyer_hc, charges,
         loyer_hc + charges, encaisse,
         'Soldé' if encaisse >= loyer_hc + charges else 'Impayé'))
    conn.commit()
    conn.close()

def _get_bilan(app_test, id_loc):
    resp = app_test.get(f'/locataires/{id_loc}/sortie/bilan')
    assert resp.status_code == 200, (
        f"la route /locataires/{id_loc}/sortie/bilan a échoué : "
        f"{resp.status_code}"
    )
    return resp.get_data(as_text=True)

def test_verrou2a_dette_le_bloc_qui_porte_le_montant_a_force_print(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_loc = _seed_locataire_bilan(db_test, 'DETTE')
    _seed_flux_bilan(db_test, id_loc, '2026-01', 70000, 6000, 0)

    html = _get_bilan(app_test, id_loc)
    assert 'Dette locataire :' in html, (
        "le semis ne produit aucune dette -- ce test ne prouverait rien."
    )
    bloc = _balise_alert_div_avant(html, 'Dette locataire :')
    assert 'alert-danger' in _classe_de(bloc), (
        "l'ancre choisie n'a pas retrouvé le bloc dette (classe alert-danger "
        f"absente de la balise trouvée : {bloc!r})."
    )
    assert _a_force_print(bloc), (
        f"le bloc dette n'a pas force-print : {bloc!r}"
    )

def test_verrou2b_trop_percu_le_bloc_qui_porte_le_montant_a_force_print(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_loc = _seed_locataire_bilan(db_test, 'TROPPERCU')
    _seed_flux_bilan(db_test, id_loc, '2026-01', 70000, 6000, 100000)

    html = _get_bilan(app_test, id_loc)
    assert 'à rembourser au locataire.' in html, (
        "le semis ne produit aucun trop-perçu -- ce test ne prouverait rien."
    )
    bloc = _balise_alert_div_avant(html, 'à rembourser au locataire.')
    assert 'alert-info' in _classe_de(bloc), (
        "l'ancre choisie n'a pas retrouvé le bloc trop-perçu (classe "
        f"alert-info absente de la balise trouvée : {bloc!r})."
    )
    assert _a_force_print(bloc), (
        f"le bloc trop-perçu n'a pas force-print : {bloc!r}"
    )

def test_verrou2c_penalite_retard_le_bloc_qui_porte_le_montant_a_force_print(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_loc = _seed_locataire_bilan(db_test, 'PENALITE')
    _seed_flux_bilan(db_test, id_loc, '2026-01', 70000, 6000, 76000)

    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO restitutions_dg "
        "(id_restitution, id_locataire, date_restitution, date_remise_cles, "
        " presence_degradations, montant_dg, statut) "
        "VALUES (?, ?, '2026-08-01', '2026-01-01', 1, 70000, 'En cours')",
        (f'RDG-IMPR-{id_loc}', id_loc))
    conn.commit()
    conn.close()

    html = _get_bilan(app_test, id_loc)
    assert 'Pénalité de retard' in html, (
        "le semis ne produit aucune pénalité de retard -- ce test ne "
        "prouverait rien (vérifier la date de remise des clés vs. la date "
        "du jour)."
    )
    bloc = _balise_alert_div_avant(html, 'Pénalité de retard')
    assert 'alert-danger' in _classe_de(bloc), (
        "l'ancre choisie n'a pas retrouvé le bloc pénalité (classe "
        f"alert-danger absente de la balise trouvée : {bloc!r})."
    )
    assert _a_force_print(bloc), (
        f"le bloc pénalité n'a pas force-print : {bloc!r}"
    )

def _seed_regularisation_bilan(db_path, id_loc, annee, charges_appelees,
                                charges_reelles, ecart):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, "
        " ecart, statut) "
        "VALUES (?, ?, ?, ?, ?, ?, 'Régularisé')",
        (f'REG-IMPR-{id_loc}', annee, id_loc, charges_appelees,
         charges_reelles, ecart))
    conn.commit()
    conn.close()

def test_verrou2d_compte_solde_ni_dette_ni_trop_percu_a_force_print(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_loc = _seed_locataire_bilan(db_test, 'SOLDE')

    _seed_flux_bilan(db_test, id_loc, '2026-01', 70000, 6000, 76000)

    html = _get_bilan(app_test, id_loc)

    assert 'Dette locataire :' not in html, (
        "le semis produit une DETTE -- ce n'est pas le cas 'compte soldé' "
        "annoncé, ce test ne prouverait rien sur la bonne branche."
    )
    assert 'à rembourser au locataire.' not in html, (
        "le semis produit un TROP-PERÇU -- ce n'est pas le cas 'compte "
        "soldé' annoncé, ce test ne prouverait rien sur la bonne branche."
    )
    assert 'autres retenues.' in html, (
        "le bloc 'Compte soldé' n'apparaît pas du tout -- le semis n'a "
        "construit AUCUNE des trois branches."
    )
    bloc = _balise_alert_div_avant(html, 'autres retenues.')
    assert 'alert-success' in _classe_de(bloc), (
        "l'ancre choisie n'a pas retrouvé le bloc compte soldé (classe "
        f"alert-success absente de la balise trouvée : {bloc!r})."
    )
    assert _a_force_print(bloc), (
        f"le bloc compte soldé n'a pas force-print : {bloc!r}"
    )

def test_verrou2e_complement_de_charges_coexiste_avec_trop_percu_dg(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_loc = _seed_locataire_bilan(db_test, 'COMPLEMENT')
    _seed_flux_bilan(db_test, id_loc, '2026-01', 70000, 6000, 100000)

    _seed_regularisation_bilan(
        db_test, id_loc, annee=2026,
        charges_appelees=200000, charges_reelles=320000, ecart=120000)

    html = _get_bilan(app_test, id_loc)

    assert 'à rembourser au locataire.' in html, (
        "le semis ne produit pas le trop-perçu DG attendu -- ce test ne "
        "prouverait pas la coexistence des deux axes."
    )
    assert 'complément de charges de' in html, (
        "le semis ne produit pas de complément de charges -- ce test ne "
        "prouverait pas la coexistence des deux axes."
    )

    bloc_trop_percu = _balise_alert_div_avant(html, 'à rembourser au locataire.')
    bloc_complement = _balise_alert_div_avant(html, 'complément de charges de')

    assert 'alert-info' in _classe_de(bloc_trop_percu)
    assert 'alert-warning' in _classe_de(bloc_complement)
    assert bloc_trop_percu != bloc_complement, (
        "les deux ancres ont retrouvé la MÊME balise -- ce ne sont pas deux "
        "blocs distincts, la coexistence n'est pas prouvée."
    )
    assert _a_force_print(bloc_trop_percu), (
        f"le bloc trop-perçu DG n'a pas force-print : {bloc_trop_percu!r}"
    )
    assert _a_force_print(bloc_complement), (
        f"le bloc complément de charges n'a pas force-print : {bloc_complement!r}"
    )

def test_verrou2f_trop_percu_de_charges_le_bloc_qui_porte_le_montant_a_force_print(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_loc = _seed_locataire_bilan(db_test, 'TROPCHARGES')
    _seed_flux_bilan(db_test, id_loc, '2026-01', 70000, 6000, 76000)
    _seed_regularisation_bilan(
        db_test, id_loc, annee=2026,
        charges_appelees=100000, charges_reelles=50000, ecart=-50000)

    html = _get_bilan(app_test, id_loc)
    assert 'Trop-perçu de charges :' in html, (
        "le semis ne produit aucun trop-perçu de charges -- ce test ne "
        "prouverait rien."
    )
    bloc = _balise_alert_div_avant(html, 'Trop-perçu de charges :')
    assert 'alert-info' in _classe_de(bloc), (
        "l'ancre choisie n'a pas retrouvé le bloc trop-perçu de charges "
        f"(classe alert-info absente de la balise trouvée : {bloc!r})."
    )
    assert _a_force_print(bloc), (
        f"le bloc trop-perçu de charges n'a pas force-print : {bloc!r}"
    )

def test_verrou6a_avertissement_edl_consigne_interne_reste_no_print(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_loc = _seed_locataire_bilan(db_test, 'EDL')
    _seed_flux_bilan(db_test, id_loc, '2026-01', 70000, 6000, 76000)

    html = _get_bilan(app_test, id_loc)
    fragment = 'Aucun état des lieux de sortie enregistré'
    assert fragment in html, (
        "le semis ne produit pas l'avertissement EDL attendu -- ce test ne "
        "prouverait rien (une restitution de DG a-t-elle été semée par "
        "erreur ?)."
    )
    bloc = _balise_alert_div_avant(html, fragment)
    assert 'alert-warning' in _classe_de(bloc), (
        "l'ancre choisie n'a pas retrouvé le bloc avertissement EDL (classe "
        f"alert-warning absente de la balise trouvée : {bloc!r})."
    )
    assert 'no-print' in _classe_de(bloc).split(), (
        f"la consigne interne (aucun EDL) n'a pas no-print : {bloc!r}"
    )
    assert not _a_force_print(bloc), (
        f"la consigne interne (aucun EDL) porte force-print -- elle "
        f"s'imprimerait sur le document co-signé alors qu'elle est "
        f"contradictoire avec lui (« avant la sortie » sur une pièce "
        f"établie À la sortie) : {bloc!r}"
    )

def _seed_edl_avec_degradation(db_path, id_loc):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO etats_lieux (id_locataire, id_bien, type_edl, date_edl, statut) "
        "VALUES (?, (SELECT id_bien_affecte FROM locataires WHERE id_locataire=?), "
        "        'Entree', '2025-01-01', 'Validé')",
        (id_loc, id_loc))
    id_edl_entree = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.execute(
        "INSERT INTO etats_lieux (id_locataire, id_bien, type_edl, date_edl, statut) "
        "VALUES (?, (SELECT id_bien_affecte FROM locataires WHERE id_locataire=?), "
        "        'Sortie', '2026-01-31', 'Validé')",
        (id_loc, id_loc))
    id_edl_sortie = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    conn.execute(
        "INSERT INTO edl_pieces (id_edl, nom_piece) VALUES (?, 'Salon')",
        (id_edl_entree,))
    id_piece_entree = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.execute(
        "INSERT INTO edl_pieces (id_edl, nom_piece) VALUES (?, 'Salon')",
        (id_edl_sortie,))
    id_piece_sortie = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    conn.execute(
        "INSERT INTO edl_elements (id_piece, nom_element, etat, commentaire) "
        "VALUES (?, 'Mur', 'Bon', '')", (id_piece_entree,))
    conn.execute(
        "INSERT INTO edl_elements (id_piece, nom_element, etat, commentaire) "
        "VALUES (?, 'Mur', 'Mauvais', 'Trou constaté à la sortie')",
        (id_piece_sortie,))
    conn.commit()
    conn.close()

def test_verrou6b_degradation_constatee_force_print_et_parite_pdf(app_test, db_test):
    """Documentation retirée de la version publique."""
    from flask import render_template
    from db.operations import calculer_solde_tout_compte

    id_loc = _seed_locataire_bilan(db_test, 'DEGRAD')
    _seed_flux_bilan(db_test, id_loc, '2026-01', 70000, 6000, 76000)
    _seed_edl_avec_degradation(db_test, id_loc)

    html = _get_bilan(app_test, id_loc)
    fragment = 'dégradation(s) constatée(s)'
    assert fragment in html, (
        "le semis ne produit pas l'avertissement de dégradation attendu -- "
        "ce test ne prouverait rien (l'EDL d'entrée/sortie a-t-il bien été "
        "semé avec un élément qui se dégrade entre les deux ?)."
    )
    bloc = _balise_alert_div_avant(html, fragment)
    assert 'alert-warning' in _classe_de(bloc), (
        "l'ancre choisie n'a pas retrouvé le bloc dégradation (classe "
        f"alert-warning absente de la balise trouvée : {bloc!r})."
    )
    assert _a_force_print(bloc), (
        f"le bloc dégradation constatée n'a pas force-print : {bloc!r}"
    )
    assert 'no-print' not in _classe_de(bloc).split(), (
        f"le bloc dégradation constatée porte no-print en plus de "
        f"force-print -- classes contradictoires : {bloc!r}"
    )

    stc = calculer_solde_tout_compte(id_loc, '2026-01-31')
    message = stc['retenues_dg']['avertissement_edl']
    assert message and 'dégradation' in message, (
        "calculer_solde_tout_compte ne reproduit pas le même avertissement "
        "que celui lu sur la route HTML -- la parité ne serait pas mesurée "
        "sur la même donnée."
    )

    contexte_pdf = {
        'loc': {
            'id_locataire': id_loc,
            'identite_complete': 'Bilan Testeur DEGRAD',
            'email_contact': None,
            'telephone_contact': None,
            'adresse_complete': 'DEGRAD rue du Bilan',
            'id_bien_affecte': f'BIEN-IMPR-DEGRAD',
            'date_entree_bail': '2025-01-01',
            'date_sortie': None,
            'date_expiration_bail': '2026-01-31',
            'loyer_hc_bail': 70000,
            'charges_bail': 6000,
            'depot_garantie': 70000,
        },
        'solde': {'total_appele': 0, 'total_encaisse': 0, 'solde': 0, 'flux': []},
        'rest': None,
        'today': '01/08/2026',
        'stc': stc,
        'qr_data_uri': None,
        'code_verification': None,
    }
    with app_test.application.app_context():
        pdf_html = render_template('locataire_sortie_bilan_pdf.html', **contexte_pdf)

    from markupsafe import escape
    message_echappe = str(escape(message))
    assert message_echappe in pdf_html, (
        f"le PDF ne reprend pas le même texte que l'écran imprimé -- "
        f"parité rompue. Message attendu (mesuré via calculer_solde_tout_"
        f"compte, forme échappée HTML) : {message_echappe!r}"
    )

def _fragment_discriminant_html(source_html):
    """Documentation retirée de la version publique."""
    m = re.search(
        r"\{%-?\s*if\s+'([^']+)'\s+in\s+stc\.retenues_dg\.avertissement_edl\s*-?%\}",
        source_html)
    assert m, (
        "le motif Jinja `{% if '...' in stc.retenues_dg.avertissement_edl %}` "
        "est introuvable dans locataire_sortie_bilan.html -- a-t-il changé "
        "de forme ?"
    )
    return m.group(1)

def _fragment_discriminant_pdf(source_pdf):
    """Documentation retirée de la version publique."""
    m = re.search(
        r"'([^']+)'\s+not in\s+stc\.retenues_dg\.avertissement_edl",
        source_pdf)
    assert m, (
        "le motif Jinja `'...' not in stc.retenues_dg.avertissement_edl` "
        "est introuvable dans locataire_sortie_bilan_pdf.html -- a-t-il "
        "changé de forme ?"
    )
    return m.group(1)

def test_verrouV6bis_fragment_discriminant_asservi_a_calculer_solde_tout_compte(
        db_test):
    """Documentation retirée de la version publique."""
    from db.operations import calculer_solde_tout_compte

    source_html = (_TEMPLATES_DIR / 'locataire_sortie_bilan.html').read_text(encoding='utf-8')
    source_pdf = (_TEMPLATES_DIR / 'locataire_sortie_bilan_pdf.html').read_text(encoding='utf-8')
    fragment_html = _fragment_discriminant_html(source_html)
    fragment_pdf = _fragment_discriminant_pdf(source_pdf)
    assert fragment_html == fragment_pdf, (
        f"les deux gabarits ne discriminent PAS sur le même fragment -- "
        f"HTML : {fragment_html!r}, PDF : {fragment_pdf!r} -- leur parité "
        f"(verrou6b) serait rompue sans qu'aucun des deux ne le voie."
    )

    id_loc_aucun_edl = _seed_locataire_bilan(db_test, 'FRAGAUCUN')
    _seed_flux_bilan(db_test, id_loc_aucun_edl, '2026-01', 70000, 6000, 76000)
    stc_aucun_edl = calculer_solde_tout_compte(id_loc_aucun_edl, '2026-01-31')
    message_aucun_edl = stc_aucun_edl['retenues_dg']['avertissement_edl']
    assert message_aucun_edl, (
        "le semis 'aucun EDL' ne produit aucun avertissement_edl -- ce "
        "test ne prouverait rien sur l'état qu'il prétend construire."
    )
    assert fragment_html in message_aucun_edl, (
        f"calculer_solde_tout_compte ne produit PLUS le fragment "
        f"{fragment_html!r} sur l'état 'aucun EDL' -- le message produit "
        f"est {message_aucun_edl!r}. La branche Jinja qui masque ce bloc à "
        f"l'impression (V6) discrimine sur ce fragment : si le libellé "
        f"Python a changé, elle ne le reconnaît plus, et le pense-bête "
        f"interne s'imprimerait sur le document co-signé."
    )

    id_loc_degrad = _seed_locataire_bilan(db_test, 'FRAGDEGRAD')
    _seed_flux_bilan(db_test, id_loc_degrad, '2026-01', 70000, 6000, 76000)
    _seed_edl_avec_degradation(db_test, id_loc_degrad)
    stc_degrad = calculer_solde_tout_compte(id_loc_degrad, '2026-01-31')
    message_degrad = stc_degrad['retenues_dg']['avertissement_edl']
    assert message_degrad, (
        "le semis 'dégradation' ne produit aucun avertissement_edl -- ce "
        "test ne prouverait rien sur l'état qu'il prétend construire."
    )
    assert fragment_html not in message_degrad, (
        f"le fragment {fragment_html!r} apparaît AUSSI dans le message "
        f"'dégradation' ({message_degrad!r}) -- il ne discrimine plus rien : "
        f"les deux branches Jinja (V6) prendraient le même chemin."
    )

TESTID_PROPOSITION = 'fiscal-2072-reintegration-proposition'

def _seed_societe_2072(db_path, id_societe, nom='SCI Impression 2072'):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, archive) "
        "VALUES (?, ?, 'IR', 0)", (id_societe, nom))
    conn.commit()
    conn.close()

def _seed_regularisation_2072(db_path, id_societe, id_locataire, nom,
                               annee_exercice, total_decompte_syndic,
                               quote_part_non_recuperable_cents):
    """Documentation retirée de la version publique."""
    id_bien = f'BIEN-IMPR2072-{id_locataire}'
    id_reg = f'REG-{annee_exercice}-{id_locataire}'
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO biens "
        "(id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
        " surface_m2, statut_bien, archive) "
        "VALUES (?, ?, ?, 70000, 6000, 45.0, 'Loué', 0)",
        (id_bien, id_societe, f'{id_locataire} rue du Décompte'))
    conn.execute(
        "INSERT OR IGNORE INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, charges_actuelles) "
        "VALUES (?, ?, ?, '2023-01-01', '', 'Actif', 70000, 6000, 70000, "
        "        70000, 6000)",
        (id_locataire, nom, id_bien))
    conn.execute(
        "INSERT OR IGNORE INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, "
        " ecart, statut, notes, archive, total_decompte_syndic) "
        "VALUES (?, ?, ?, 72000, 90000, 18000, 'Régularisé', '', 0, ?)",
        (id_reg, annee_exercice, id_locataire, total_decompte_syndic))
    conn.execute(
        "INSERT INTO regularisation_lignes "
        "(id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
        " montant_total_syndic, quote_part_locataire, notes) "
        "VALUES (?, 0, 'ascenseur', 0, '', 0, ?, ?, '')",
        (id_reg, quote_part_non_recuperable_cents * 10,
         quote_part_non_recuperable_cents))
    conn.commit()
    conn.close()

def test_verrou3_bloc_proposition_absent_et_locataire_dans_le_calcul(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    id_societe = 'SOC-IMPR-2072'
    id_locataire = 'LOC-IMPR-2072-ISABELLE'
    _seed_societe_2072(db_test, id_societe)
    _seed_regularisation_2072(
        db_test, id_societe, id_locataire, 'Impression Isabelle',
        2025, total_decompte_syndic=15000,
        quote_part_non_recuperable_cents=15000)

    resp = app_test.get(f'/fiscal/2072/{id_societe}?annee=2026')
    assert resp.status_code == 200, (
        f"la route /fiscal/2072/{id_societe} a échoué ou a redirigé : "
        f"{resp.status_code} -- la société est-elle bien au régime IR ?"
    )
    html = resp.get_data(as_text=True)

    from db.fiscal.refs_2072 import calculer_proposition_reintegration_copro
    interne = calculer_proposition_reintegration_copro(id_societe, 2026)
    assert interne['proposition'] is not None and interne['regularisations'], (
        "le semis ne produit aucune proposition calculée en interne -- ce test ne "
        "prouverait rien."
    )
    assert TESTID_PROPOSITION not in html, (
        "le bloc « Proposition calculée » est revenu à l'écran (D3 l'a retiré)."
    )
    assert 'Proposition calculée' not in html

    assert any(r['locataire'] == 'Impression Isabelle' for r in interne['regularisations'])

ID_LOCATAIRE_FLASH = 'LOC-IMPR-FLASH'
ID_BIEN_FLASH = 'BIEN-IMPR-FLASH'

def _seed_locataire_flash(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-IMPR-FLASH', 'SCI Impression Flash', 0)")
    conn.execute(
        "INSERT OR IGNORE INTO biens "
        "(id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
        " surface_m2, statut_bien, archive) "
        "VALUES (?, 'SOC-IMPR-FLASH', '1 rue du Flash', 70000, 6000, 40.0, "
        "        'Loué', 0)", (ID_BIEN_FLASH,))
    conn.execute(
        "INSERT OR IGNORE INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        " date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
        " depot_garantie, loyer_hc_indexe, solde_report, charges_actuelles) "
        "VALUES (?, 'Flash Testeur', ?, '2025-01-01', '', 'Actif', 70000, "
        "        6000, 70000, 70000, 0, 6000)",
        (ID_LOCATAIRE_FLASH, ID_BIEN_FLASH))
    conn.commit()
    conn.close()

def test_verrou4_un_flash_rendu_n_a_pas_force_print(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_locataire_flash(db_test)

    resp = app_test.post('/regularisation/ajouter', data={
        'id_locataire': ID_LOCATAIRE_FLASH,
        'annee': '2025',
        'statut': 'A régulariser',
        'charges_appelees': '100.00',
        'charges_reelles': '90.00',
    }, follow_redirects=True)
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    fragment = "charges appelées ne trouve rien"
    assert fragment in html, (
        "le POST n'a pas produit le flash attendu -- ce test ne prouverait "
        "rien."
    )
    bloc = _balise_alert_div_avant(html, fragment)
    assert 'alert-dismissible' in _classe_de(bloc), (
        "le bloc trouvé ne porte pas la signature alert-dismissible -- "
        f"ce n'est pas le flash de base.html : {bloc!r}"
    )
    assert not _a_force_print(bloc), (
        f"le flash porte force-print -- il resterait visible à "
        f"l'impression alors qu'il doit rester masqué : {bloc!r}"
    )

def test_verrou5_les_blocs_deja_no_print_de_fiscal_synthese_n_ont_pas_force_print():
    """Documentation retirée de la version publique."""
    source = (_TEMPLATES_DIR / 'fiscal_synthese.html').read_text(encoding='utf-8')

    balise_40 = _balise_alert_div_avant(
        source, 'Ce tableau récapitule les données utiles')
    balise_81 = _balise_ouvrante_testid(
        source, 'fiscal-synthese-note-retroactivite')
    balise_183 = _balise_ouvrante_testid(
        source, 'fiscal-synthese-champs-manquants')

    for nom, balise in (
        ('l.40 (sans data-testid)', balise_40),
        ('l.81 (fiscal-synthese-note-retroactivite)', balise_81),
        ('l.183 (fiscal-synthese-champs-manquants)', balise_183),
    ):
        assert 'no-print' in _classe_de(balise).split(), (
            f"le bloc {nom} a perdu sa classe no-print : {balise!r}"
        )
        assert not _a_force_print(balise), (
            f"le bloc {nom} a reçu force-print en plus de no-print -- "
            f"classes contradictoires : {balise!r}"
        )

def _extraire_entre(source, motif_ouvrant, motif_fermant):
    """Documentation retirée de la version publique."""
    m_debut = re.search(motif_ouvrant, source)
    assert m_debut, f"motif ouvrant {motif_ouvrant!r} introuvable"
    fin = source.index(motif_fermant, m_debut.end())
    return source[m_debut.end():fin]

def _extraire_bloc_accolades(source, motif_ouvrant_avec_accolade):
    """Documentation retirée de la version publique."""
    m = re.search(motif_ouvrant_avec_accolade, source)
    assert m, f"motif {motif_ouvrant_avec_accolade!r} introuvable"
    i = m.end() - 1
    assert source[i] == '{', (
        f"le motif {motif_ouvrant_avec_accolade!r} ne se termine pas sur "
        f"le caractère '{{'"
    )
    profondeur = 0
    while i < len(source):
        if source[i] == '{':
            profondeur += 1
        elif source[i] == '}':
            profondeur -= 1
            if profondeur == 0:
                return source[m.end():i]
        i += 1
    assert False, f"accolade non fermée pour {motif_ouvrant_avec_accolade!r}"

def _regles_display_none(bloc_css):
    """Documentation retirée de la version publique."""
    sans_commentaires = re.sub(r'/\*.*?\*/', '', bloc_css, flags=re.DOTALL)
    resultats = []
    for m in re.finditer(r'([^{}]+)\{([^{}]*)\}', sans_commentaires):
        selecteur_brut, declaration = m.group(1), m.group(2)
        if re.search(r'display\s*:\s*none\s*(!important)?\s*;', declaration):
            for tok in selecteur_brut.split(','):
                resultats.append(tok.strip())
    return resultats

def test_sondeC_seconde_feuille_print_du_bilan_ne_masque_que_no_print():
    """Documentation retirée de la version publique."""
    source = (_TEMPLATES_DIR / 'locataire_sortie_bilan.html').read_text(encoding='utf-8')
    bloc_style = _extraire_entre(source, r'<style>', r'</style>')
    bloc_print = _extraire_bloc_accolades(bloc_style, r'@media print\s*\{')

    cibles_masquees = _regles_display_none(bloc_print)
    assert cibles_masquees, (
        "aucune règle display:none trouvée dans le @media print local du "
        "bilan -- l'extraction a-t-elle changé de forme ?"
    )
    cibles_inattendues = [c for c in cibles_masquees if c != '.no-print']
    assert not cibles_inattendues, (
        f"la feuille d'impression locale du bilan masque autre chose que "
        f".no-print : {cibles_inattendues!r} -- sur le document CO-SIGNÉ, "
        f"cela réintroduit le défaut nominal (montants ou avertissements "
        f"masqués) sans qu'aucun autre verrou de ce fichier ne le voie."
    )

_TOKENS_ANCETRES_PLAUSIBLES = {'.card', '.main-content', 'body'}

def _regles_css(bloc_css):
    """Documentation retirée de la version publique."""
    sans_commentaires = re.sub(r'/\*.*?\*/', '', bloc_css, flags=re.DOTALL)
    return re.findall(r'([^{}]+)\{([^{}]*)\}', sans_commentaires)

def _valeur_propriete(declaration, propriete):
    """Documentation retirée de la version publique."""
    for decl in declaration.split(';'):
        if ':' not in decl:
            continue
        prop, _, val = decl.partition(':')
        if prop.strip() == propriete:
            return val.strip().replace(' ', '')
    return None

def test_sondeD_regle_alert_not_force_print_unique_none_et_sans_ancetre_masque():
    """Documentation retirée de la version publique."""
    source = (_TEMPLATES_DIR / 'base.html').read_text(encoding='utf-8')
    bloc_print = _extraire_bloc_accolades(source, r'@media print\s*\{')
    regles = _regles_css(bloc_print)
    assert regles, "aucune règle CSS trouvée dans @media print de base.html"

    porteuses_du_bon_selecteur = []
    porteuses_alert_nu = []
    for selecteur_brut, declaration in regles:
        tokens = [t.strip() for t in selecteur_brut.split(',')]
        if '.alert:not(.force-print)' in tokens:
            porteuses_du_bon_selecteur.append((selecteur_brut, declaration))
        if '.alert' in tokens:
            porteuses_alert_nu.append((selecteur_brut, declaration))

    assert not porteuses_alert_nu, (
        f"une règle cible '.alert' NU (sans :not(.force-print)) dans "
        f"@media print -- défaut d'origine réintroduit : {porteuses_alert_nu!r}"
    )
    assert len(porteuses_du_bon_selecteur) == 1, (
        f"'.alert:not(.force-print)' doit apparaître dans EXACTEMENT une "
        f"règle du bloc @media print, trouvé "
        f"{len(porteuses_du_bon_selecteur)} : {porteuses_du_bon_selecteur!r}"
    )
    _, declaration = porteuses_du_bon_selecteur[0]
    assert _valeur_propriete(declaration, 'display') == 'none!important', (
        f"la déclaration de '.alert:not(.force-print)' ne masque pas "
        f"(display attendu 'none!important', trouvé "
        f"{_valeur_propriete(declaration, 'display')!r}) : {declaration!r}"
    )

    violations_ancetres = []
    for selecteur_brut, declaration in regles:
        if _valeur_propriete(declaration, 'display') != 'none!important':
            continue
        tokens = {t.strip() for t in selecteur_brut.split(',')}
        intersect = tokens & _TOKENS_ANCETRES_PLAUSIBLES
        if intersect:
            violations_ancetres.append((intersect, selecteur_brut))
    assert not violations_ancetres, (
        f"une règle du bloc @media print masque un ANCÊTRE plausible des "
        f"alertes ({violations_ancetres!r}) -- masquer le conteneur masque "
        f"aussi tout .alert force-print qu'il enveloppe."
    )

_QUATRE_GABARITS_V3 = (
    'locataire_sortie_bilan.html',
    'fiscal_2072.html',
    'fiscal_synthese.html',
    'fiscal_consolidee.html',
    '_carte_tva_collectee.html',
)

def _divs_alert_classes(source):
    """Documentation retirée de la version publique."""
    resultats = []
    for m in re.finditer(r'<div[^>]*\bclass="([^"]*)"', source):
        classes = m.group(1).split()
        if 'alert' in classes:
            resultats.append(classes)
    return resultats

def test_sondeA_force_print_et_no_print_ne_coexistent_sur_aucune_alerte():
    """Documentation retirée de la version publique."""
    violations = []
    for nom_fichier in _QUATRE_GABARITS_V3:
        source = (_TEMPLATES_DIR / nom_fichier).read_text(encoding='utf-8')
        for classes in _divs_alert_classes(source):
            if 'force-print' in classes and 'no-print' in classes:
                violations.append((nom_fichier, classes))
    assert not violations, (
        f"des balises .alert portent À LA FOIS force-print et no-print -- "
        f"classes contradictoires : {violations!r}"
    )

def test_sondeF_generalise_verrou5_au_bloc_no_print_oublie_de_fiscal_consolidee():
    """Documentation retirée de la version publique."""
    source = (_TEMPLATES_DIR / 'fiscal_consolidee.html').read_text(encoding='utf-8')
    bloc = _balise_alert_div_avant(
        source, 'Vue consolidée de toutes les entités')
    assert 'no-print' in _classe_de(bloc).split(), (
        f"fiscal_consolidee.html l.35 a perdu sa classe no-print : {bloc!r}"
    )
    assert not _a_force_print(bloc), (
        f"fiscal_consolidee.html l.35 a reçu force-print en plus de "
        f"no-print -- classes contradictoires : {bloc!r}"
    )

_ELEMENTS_VIDES = {
    'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input',
    'link', 'meta', 'param', 'source', 'track', 'wbr',
}

class _VerifieurAncetresNoPrint(HTMLParser):
    """Documentation retirée de la version publique."""

    def __init__(self):
        super().__init__()
        self.pile = []
        self.violations = []

    @staticmethod
    def _classes(attrs):
        for (k, v) in attrs:
            if k == 'class' and v:
                return set(v.split())
        return set()

    def _verifier_et_empiler(self, tag, attrs, empiler):
        classes = self._classes(attrs)
        if 'force-print' in classes and any('no-print' in c for c in self.pile):
            self.violations.append(tag)
        if empiler:
            self.pile.append(classes)

    def handle_starttag(self, tag, attrs):
        self._verifier_et_empiler(tag, attrs, tag not in _ELEMENTS_VIDES)

    def handle_startendtag(self, tag, attrs):
        self._verifier_et_empiler(tag, attrs, empiler=False)

    def handle_endtag(self, tag):
        if self.pile:
            self.pile.pop()

def test_sondeB_aucun_ancetre_no_print_n_enveloppe_un_bloc_force_print(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_loc = _seed_locataire_bilan(db_test, 'ANCETRE')
    _seed_flux_bilan(db_test, id_loc, '2026-01', 70000, 6000, 0)

    html = _get_bilan(app_test, id_loc)
    assert 'force-print' in html, (
        "le semis ne produit aucun bloc force-print -- ce test ne "
        "prouverait rien."
    )

    verificateur = _VerifieurAncetresNoPrint()
    verificateur.feed(html)
    assert not verificateur.violations, (
        f"un ancêtre no-print enveloppe {len(verificateur.violations)} "
        f"bloc(s) force-print : {verificateur.violations!r} -- le masquage "
        f"du parent l'emporte sur le forçage de l'enfant."
    )

_INVENTAIRE_FORCE_PRINT = {
    'locataire_sortie_bilan.html': 13,
    'fiscal_2072.html': 17,
    'fiscal_synthese.html': 16,
    'fiscal_consolidee.html': 1,
    '_carte_tva_collectee.html': 1,
}

def test_sondeE_inventaire_fige_25_blocs_force_print_et_decision_explicite():
    """Documentation retirée de la version publique."""
    total_force_print = 0
    for nom_fichier, attendu in _INVENTAIRE_FORCE_PRINT.items():
        source = (_TEMPLATES_DIR / nom_fichier).read_text(encoding='utf-8')
        blocs_alert = _divs_alert_classes(source)
        assert blocs_alert, (
            f"{nom_fichier} : aucun bloc .alert trouvé -- l'extraction "
            f"a-t-elle changé de forme ?"
        )

        n_force = sum(1 for c in blocs_alert if 'force-print' in c)
        sans_decision = [c for c in blocs_alert
                          if 'force-print' not in c and 'no-print' not in c]
        assert not sans_decision, (
            f"{nom_fichier} : {len(sans_decision)} bloc(s) .alert sans "
            f"force-print NI no-print -- décision non explicite (un oubli, "
            f"jamais un choix) : {sans_decision!r}"
        )
        assert n_force == attendu, (
            f"{nom_fichier} : {n_force} bloc(s) .alert force-print, "
            f"attendu {attendu} (inventaire figé de la mission, §V4)."
        )
        total_force_print += n_force

    assert total_force_print == 48, (
        f"total de blocs force-print sur les quatre gabarits : "
        f"{total_force_print}, attendu 48 (+1 par REGUL-PAYEE : « Complément de charges payé » du solde de sortie ; +1 par SOLDE-IMPRESSION : « loyer non créé » du solde de sortie ; +1 par le n° 43 : « à ne pas remettre au locataire » du solde de sortie ; +1 par PRÉAVIS : « régularisation à refaire » du solde de sortie ; +1 par COR-IS T11c : le point « régime à vérifier » de la synthese ; -1 par COR-IR SL3a-2b-ii D3 : le bloc « Proposition calculée » de la 2072 ; +1 par TVA-4 A2 : l'avertissement des charges de la carte « TVA collectee » ; +1 par CA-1-2a : le bloc « bilan indisponible » du solde de tout compte ; +1 par FT3-a : le point « forme juridique à renseigner » de la 2072 ; -1 par 224-b : l'ancien bandeau « deux sources » de la synthese ; 25 a l'origine, +2 par C1-c : le bandeau « gestion deleguee a verifier » sur chacun des deux ecrans fiscaux, +1 par D9 : le "
        f"bandeau de ventilation NR partiellement remplie, +6 par C1-a : "
        f"trois bandeaux « annee du paiement » sur chacun des deux ecrans "
        f"fiscaux, +2 par C1-e2 : le bloc des alertes d'emprunt sur chacun, +2 par C1-a-bis : le bandeau « a confirmer » sur chacun, +1 par C1-b : le bandeau « depenses a classer » de la 2072, +2 par C1-h1 : le bloc des points alertes_provisoires sur chacun des deux ecrans)."
    )

def test_verrouV5_bandeau_qualite_force_print_sans_no_print():
    """Documentation retirée de la version publique."""
    source = (_TEMPLATES_DIR / '_bandeau_fiscal_qualite.html').read_text(encoding='utf-8')
    balises = {
        'l.39 (bandeau-fiscal-qualite)':
            _balise_ouvrante_testid(source, 'bandeau-fiscal-qualite'),
        'l.70 (bandeau-fiscal-qualite-agrege)':
            _balise_ouvrante_testid(source, 'bandeau-fiscal-qualite-agrege'),
        'l.95 (bandeau-fiscal-qualite-indisponible)':
            _balise_ouvrante_testid(source, 'bandeau-fiscal-qualite-indisponible'),
    }
    for nom, balise in balises.items():
        assert _a_force_print(balise), (
            f"le bandeau {nom} n'a pas force-print -- le verdict "
            f"'N points à corriger avant déclaration' resterait muet à "
            f"l'impression : {balise!r}"
        )
        assert 'no-print' not in _classe_de(balise).split(), (
            f"le bandeau {nom} porte no-print en plus de force-print -- "
            f"les deux s'annulent (cf. sonde A) : {balise!r}"
        )
