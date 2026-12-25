"""Documentation retirée de la version publique."""
import re
import sqlite3

import pytest

ANNEE_DECLARATION = 2026
ANNEE_EXERCICE = 2025
ID_SOC = 'SOC-D3-REINTEGRATION'
P229 = 500000

def _seed_societe(db_path):
    conn = sqlite3.connect(db_path)

    conn.execute(
        "INSERT OR IGNORE INTO societes "
        "(id_societe, nom_societe, regime_fiscal, archive) "
        "VALUES (?, 'SCI Reintegration D3', 'IR', 0)", (ID_SOC,))

    conn.execute(
        """INSERT OR IGNORE INTO depenses
               (id_depense, date_depense, categorie, libelle, montant,
                id_societe, recuperable, archive)
           VALUES ('DEP-D3-COPRO', ?, 'Charges de copropriété',
                   'Appels de provisions syndic', ?, ?, 0, 0)""",
        (f'{ANNEE_EXERCICE}-06-30', P229, ID_SOC))
    conn.commit()
    conn.close()

def _seed_locataire_avec_regularisation(db_path, suffixe, nom, lignes=None):
    """Documentation retirée de la version publique."""
    id_bien = f'BIEN-D3-{suffixe}'
    id_loc = f'LOC-D3-{suffixe}'
    id_reg = f'REG-{ANNEE_EXERCICE}-{id_loc}'
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, ?, 70000, 6000, 45.0, 'Loué', 0)""",
        (id_bien, ID_SOC, f'{suffixe} rue de la Copropriete'))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, charges_actuelles)
           VALUES (?, ?, ?, '2023-01-01', '', 'Actif',
                   70000, 6000, 70000, 70000, 6000)""",
        (id_loc, nom, id_bien))
    conn.execute(
        """INSERT OR IGNORE INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees,
                charges_reelles, ecart, statut, notes, archive)
           VALUES (?, ?, ?, 72000, 90000, 18000, 'Régularisé', '', 0)""",
        (id_reg, ANNEE_EXERCICE, id_loc))
    for ordre, (poste, quote_part, recuperable) in enumerate(lignes or []):
        conn.execute(
            """INSERT INTO regularisation_lignes
                   (id_reg, ordre, poste, poste_libre, poste_parent,
                    recuperable, montant_total_syndic, quote_part_locataire,
                    notes)
               VALUES (?, ?, ?, 0, '', ?, ?, ?, '')""",
            (id_reg, ordre, poste, recuperable, quote_part * 10, quote_part))
    conn.commit()
    conn.close()
    return id_reg

def _proposition(db_test):
    from db.fiscal.refs_2072 import calculer_proposition_reintegration_copro
    return calculer_proposition_reintegration_copro(ID_SOC, ANNEE_DECLARATION)

def test_regularisation_sans_ventilation_est_signalee(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(db_test, 'GLOBAL', 'Globale Martine')

    res = _proposition(db_test)

    assert res['proposition'] == P229, (
        "la proposition a ete retiree au bailleur : l'arbitrage est d'alerter, "
        "pas de refuser"
    )
    assert res['rnr'] == 0

    sans = res.get('regularisations_sans_ventilation')
    assert sans, (
        "une regularisation SANS ventilation ne contribue rien au RNR et rien "
        "ne le dit : la case D3 est surestimee en silence"
    )
    assert len(sans) == 1
    assert sans[0]['locataire'] == 'Globale Martine'
    assert sans[0]['id_reg'] == f'REG-{ANNEE_EXERCICE}-LOC-D3-GLOBAL'

def test_ventilation_entierement_recuperable_n_est_pas_signalee(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(
        db_test, 'RECUP', 'Recuperable Robert',
        lignes=[('ascenseur', 60000, 1), ('eau_froide', 30000, 1)])

    res = _proposition(db_test)

    assert res['rnr'] == 0
    assert res['proposition'] == P229
    assert not res.get('regularisations_sans_ventilation'), (
        "un zero CONNU est signale comme s'il etait inconnu"
    )

def test_ventilation_avec_part_non_recuperable_n_est_pas_signalee(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(
        db_test, 'MIXTE', 'Mixte Mireille',
        lignes=[('ascenseur', 60000, 1),
                ('Ravalement (art. 606)', 40000, 0)])

    res = _proposition(db_test)

    assert res['rnr'] == 40000
    assert res['proposition'] == P229 - 40000
    assert not res.get('regularisations_sans_ventilation')

def test_signal_ne_porte_que_sur_les_regularisations_concernees(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(
        db_test, 'MIXTE', 'Mixte Mireille',
        lignes=[('Ravalement (art. 606)', 40000, 0)])
    _seed_locataire_avec_regularisation(
        db_test, 'RECUP', 'Recuperable Robert',
        lignes=[('ascenseur', 60000, 1)])
    _seed_locataire_avec_regularisation(db_test, 'GLOBAL', 'Globale Martine')

    res = _proposition(db_test)

    assert res['rnr'] == 40000
    sans = res.get('regularisations_sans_ventilation')
    assert sans and len(sans) == 1, sans
    assert sans[0]['locataire'] == 'Globale Martine'

    par_reg = {r['locataire']: r for r in res['regularisations']}
    assert par_reg['Globale Martine'].get('sans_ventilation') is True
    assert par_reg['Mixte Mireille'].get('sans_ventilation') is False
    assert par_reg['Recuperable Robert'].get('sans_ventilation') is False

TESTID_BANDEAU = 'fiscal-2072-reintegration-ventilation-absente'
TESTID_BADGE = 'fiscal-2072-reg-sans-ventilation'
TESTID_CARTE = 'fiscal-2072-reintegration-proposition'
TESTID_SECTION = 'fiscal-2072-reintegration-section'

MASQUAGES = ('d-none', 'display:none', 'display: none', 'visibility:hidden',
             'visibility: hidden', 'hidden', 'invisible', 'opacity:0',
             'opacity: 0')

def _ecran(app_test):
    resp = app_test.get(f'/fiscal/2072/{ID_SOC}?annee={ANNEE_DECLARATION}')
    assert resp.status_code == 200, (
        "la route a redirige : la societe de test n'est peut-etre pas au "
        "regime IR, et le test s'exercerait sur une page vide"
    )
    return resp.get_data(as_text=True)

def _balise_portant(html, testid):
    """Documentation retirée de la version publique."""
    i = html.index(testid)
    return html[html.rfind('<', 0, i):html.index('>', i) + 1]

def _assert_visible(html, testid, quoi):
    """Documentation retirée de la version publique."""
    porteuse = _balise_portant(html, testid)
    i_section = html.rfind('<', 0, html.index(TESTID_SECTION))
    i_cible = html.index(testid)
    for balise in re.finditer(r'<[a-zA-Z][^>]*>', html[i_section:i_cible]):
        for masquage in MASQUAGES:
            assert masquage not in balise.group(0), (
                f"{masquage!r} sur une balise du chemin rend {quoi} "
                f"invisible : {balise.group(0)}"
            )
    for masquage in MASQUAGES:
        assert masquage not in porteuse, (
            f"{masquage!r} sur sa propre balise rend {quoi} invisible : "
            f"{porteuse}"
        )
    return porteuse

def _input_montant(html):
    """Documentation retirée de la version publique."""
    i = html.index('id="reintegration-montant"')
    return html[html.rfind('<', 0, i):html.index('>', i) + 1]

def _bandeau_normalise(html, testid=None, largeur=900):
    """Documentation retirée de la version publique."""
    i = html.index(testid or TESTID_BANDEAU)
    return ' '.join(html[i:i + largeur].split())

def test_ecran_2072_affiche_l_avertissement_de_ventilation_absente(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(db_test, 'GLOBAL', 'Globale Martine')

    html = _ecran(app_test)

    assert html.count(TESTID_BANDEAU) == 1, (
        "le bandeau est absent, ou rendu plusieurs fois"
    )

    balise = _assert_visible(html, TESTID_BANDEAU, "l'avertissement")
    assert 'alert-warning' in balise, balise

    assert TESTID_CARTE not in html, "le bloc de la proposition est revenu a l'ecran"
    i_prop = html.index(TESTID_SECTION)
    i_band = html.index(TESTID_BANDEAU)
    i_form = html.index('fiscal-2072-reintegration-form')
    assert i_prop < i_band < i_form, (
        "l'avertissement a quitte la section de la reintegration : il ne "
        f"precede plus le geste ({i_prop}, {i_band}, {i_form})"
    )

    bandeau = _bandeau_normalise(html)
    assert '1 régularisation(s)' in bandeau, bandeau
    assert 'Globale Martine' in bandeau, bandeau
    assert 'rue de la Copropriete' in bandeau, (
        f"l'adresse a disparu : deux homonymes deviennent indistinguables : "
        f"{bandeau}"
    )

    assert _proposition(db_test)['proposition'] == P229, "le calcul interne a bouge : regle qui prime violee"
    champ = _input_montant(html)
    assert 'value=""' in champ, f"le champ de saisie n'est plus vide sans saisie : {champ}"
    assert f'value="{P229 / 100:.2f}"' not in champ, (
        "le champ de saisie pre-remplit de nouveau le montant propose : "
        f"{champ}"
    )
    assert 'la proposition' not in bandeau, (
        f"le bandeau nomme de nouveau « la proposition » : {bandeau}"
    )

def test_avertissement_tient_sur_un_portefeuille_avec_du_rnr(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(
        db_test, 'MIXTE', 'Mixte Mireille',
        lignes=[('Ravalement (art. 606)', 40000, 0)])
    _seed_locataire_avec_regularisation(db_test, 'ZGLOBAL', 'Zoe Globale')

    html = _ecran(app_test)

    assert html.count(TESTID_BANDEAU) == 1, (
        "l'avertissement disparait des qu'une autre regularisation apporte du "
        "RNR : c'est le portefeuille le plus courant"
    )

    assert TESTID_BADGE not in html, "le badge par ligne est revenu a l'ecran"

    bandeau = _bandeau_normalise(html)

    assert '1 régularisation(s)' in bandeau, bandeau
    assert 'Zoe Globale' in bandeau, bandeau

    assert 'Mixte Mireille' not in bandeau, (
        f"une regularisation VENTILEE est nommee comme non ventilee : {bandeau}"
    )

def test_deux_regularisations_non_ventilees_sont_toutes_nommees(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(db_test, 'ALPHA', 'Alpha Alphonse')
    _seed_locataire_avec_regularisation(db_test, 'ZULU', 'Zoe Zoulou')

    html = _ecran(app_test)

    bandeau = _bandeau_normalise(html)
    assert '2 régularisation(s)' in bandeau, (
        f"le compte annonce n'est pas 2 : {bandeau}")
    assert 'Alpha Alphonse' in bandeau and 'Zoe Zoulou' in bandeau, bandeau

    assert TESTID_BADGE not in html, (
        "les badges par ligne sont revenus a l'ecran"
    )

def test_cellule_vide_ne_se_confond_plus_avec_un_zero_connu(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(
        db_test, 'RECUP', 'Recuperable Robert',
        lignes=[('ascenseur', 60000, 1)])
    _seed_locataire_avec_regularisation(db_test, 'ZGLOBAL', 'Zoe Globale')

    html = _ecran(app_test)

    assert TESTID_BADGE not in html, "le badge par ligne est revenu a l'ecran"

    res = _proposition(db_test)
    sans_ventilation = {r['locataire']: r['sans_ventilation'] for r in res['regularisations']}
    assert sans_ventilation == {'Zoe Globale': True, 'Recuperable Robert': False}, (
        "le calcul interne ne distingue plus le zero CONNU (ventile) du zero "
        f"INCONNU (aucune ligne) : {sans_ventilation}"
    )

    bandeau = _bandeau_normalise(html)
    assert 'Zoe Globale' in bandeau, bandeau
    assert 'Recuperable Robert' not in bandeau, bandeau

def test_ecran_2072_sans_regularisation_non_ventilee_reste_muet(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(
        db_test, 'MIXTE', 'Mixte Mireille',
        lignes=[('Ravalement (art. 606)', 40000, 0)])

    html = _ecran(app_test)

    assert TESTID_BANDEAU not in html
    assert TESTID_BADGE not in html

    assert TESTID_SECTION in html
    assert 'fiscal-2072-reintegration-form' in html
    assert 'fiscal-2072-reintegration-proposition' not in html

def test_quote_parts_a_zero_ne_declenche_pas_l_avertissement_de_ventilation(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(
        db_test, 'ZERO', 'Zero Zoe',
        lignes=[('Ravalement (art. 606)', 0, 0)])

    html = _ecran(app_test)

    assert 'fiscal-2072-reintegration-rnr-zero' in html, (
        "le temoin voisin ne se declenche plus"
    )
    assert TESTID_BANDEAU not in html, (
        "le bandeau « ventilation absente » se declenche sur une "
        "regularisation VENTILEE, et ne nomme alors personne"
    )
    assert TESTID_BADGE not in html

def test_temoin_quote_parts_absentes_reste_distinct(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(
        db_test, 'ZERO', 'Zero Zoe',
        lignes=[('Ravalement (art. 606)', 0, 0)])

    res = _proposition(db_test)

    assert res['rnr'] == 0
    assert res['rnr_quote_parts_absentes'] is True, (
        "le temoin voisin a ete casse par le nouveau signal"
    )
    assert not res.get('regularisations_sans_ventilation'), (
        "une regularisation VENTILEE est comptee comme non ventilee"
    )

def test_temoin_voisin_ne_se_declenche_PAS_sans_aucune_ligne(
        app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(db_test, 'GLOBAL', 'Globale Martine')

    res = _proposition(db_test)
    assert res['rnr'] == 0
    assert res['rnr_quote_parts_absentes'] is False, (
        "le temoin des « quote-parts a 0 » se declenche alors qu'AUCUN poste "
        "n'a ete saisi : le message envoie completer des montants inexistants"
    )

    html = _ecran(app_test)
    assert 'fiscal-2072-reintegration-rnr-zero' not in html, (
        "l'ecran affiche les DEUX bandeaux pour une seule cause"
    )
    assert TESTID_BANDEAU in html

def test_les_deux_temoins_coexistent_sur_le_meme_ecran(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(
        db_test, 'AZERO', 'Azero Amelie',
        lignes=[('Ravalement (art. 606)', 0, 0)])
    _seed_locataire_avec_regularisation(db_test, 'ZGLOBAL', 'Zoe Globale')

    res = _proposition(db_test)
    assert res['rnr_quote_parts_absentes'] is True
    assert len(res['regularisations_sans_ventilation']) == 1

    html = _ecran(app_test)
    assert 'fiscal-2072-reintegration-rnr-zero' in html, (
        "le temoin voisin a ete efface par le notre"
    )
    assert TESTID_BANDEAU in html, (
        "notre avertissement a ete efface par le temoin voisin"
    )

def test_quote_part_NULL_ne_fait_pas_passer_une_reg_pour_non_ventilee(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    id_reg = _seed_locataire_avec_regularisation(
        db_test, 'NUL', 'Nulle Nadine',
        lignes=[('Ravalement (art. 606)', 40000, 0)])
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE regularisation_lignes SET quote_part_locataire=NULL "
                 "WHERE id_reg=?", (id_reg,))
    conn.commit()
    conn.close()

    res = _proposition(db_test)

    assert not res['regularisations_sans_ventilation'], (
        "une regularisation VENTILEE, dont une quote-part est NULL, est "
        "comptee comme depourvue de tout poste"
    )
    assert res['regularisations'][0]['sans_ventilation'] is False

def test_fonds_travaux_seuls_ne_sont_pas_une_absence_de_ventilation(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(
        db_test, 'ALUR', 'Alur Aline',
        lignes=[('Fonds travaux ALUR', 40000, 0)])

    res = _proposition(db_test)

    assert res['rnr'] == 0, "le fonds travaux ALUR n'est plus exclu du RNR"
    assert not res['regularisations_sans_ventilation'], (
        "une regularisation VENTILEE en fonds travaux est dite non ventilee"
    )
    assert res['regularisations'][0]['sans_ventilation'] is False

def _enregistrer_saisie(db_test, montant_cents):
    from db.fiscal.refs_2072 import enregistrer_reintegration_copro
    enregistrer_reintegration_copro(ID_SOC, ANNEE_DECLARATION, montant_cents,
                                    notes='', detail=None)

FRAGMENT_DIVERGENCE = 'diffère de la'

def test_ecart_demande_par_nous_ne_nous_est_pas_reproche(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(db_test, 'GLOBAL', 'Globale Martine')
    _enregistrer_saisie(db_test, 300000)

    html = _ecran(app_test)

    assert TESTID_BANDEAU in html, "notre avertissement a disparu"
    assert FRAGMENT_DIVERGENCE not in html, (
        "l'ecran reproche au bailleur un ecart que NOUS lui avons demande"
    )

def test_ecart_non_demande_reste_signale(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_locataire_avec_regularisation(
        db_test, 'MIXTE', 'Mixte Mireille',
        lignes=[('Ravalement (art. 606)', 40000, 0)])
    _enregistrer_saisie(db_test, 300000)

    html = _ecran(app_test)

    assert TESTID_BANDEAU not in html

    from db.fiscal.refs_2072 import get_synthese_2072
    synth = get_synthese_2072(ID_SOC, ANNEE_DECLARATION)
    assert synth['lignes']['2h']['montant'] == 300000, "la saisie n'a pas ete relue"
    assert not any(synth[cle] for cle in (
        'divergence_neutralisee_par_ventilation_incomplete',
        'divergence_neutralisee_par_sans_ventilation',
        'divergence_neutralisee_par_rnr_quote_parts_absentes',
    )), (
        "la divergence est neutralisee pour tout le monde"
    )
    assert FRAGMENT_DIVERGENCE not in html, "l'alerte retiree est revenue a l'ecran"

def test_cle_presente_meme_sans_aucune_regularisation(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)

    res = _proposition(db_test)

    assert res['proposition'] is None
    assert 'regularisations_sans_ventilation' in res, (
        "la cle manque sur la branche de sortie anticipee"
    )
    assert res['regularisations_sans_ventilation'] == []
