"""Documentation retirée de la version publique."""
import io
import os
import re
import sqlite3
import sys
from dataclasses import dataclass, field
from typing import Callable, Optional

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import euros_to_cents
from db.choix_formulaire import construire_choix, LISTES_SOCIETES, LISTES_TRAVAUX

DOSSIER_APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOSSIER_GABARITS = os.path.join(DOSSIER_APP, 'templates')

SAISIES = ('1212.12', '12', '1212,12', '0.05', 'distinctes')

PDF_FACTICE = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"

CH_VERSEMENT = ('loyer_brut_encaisse', 'honoraires_gestionnaire', 'autres_retenues', 'montant_net_recu')
CH_BIEN_MONTANTS = ('loyer_hc_base', 'charges_base', 'loyer_reference', 'loyer_reference_majore', 'complement_loyer',
                    'valeur_achat', 'taxe_fonciere', 'assurance_annuelle', 'interet_emprunt', 'gli_prime_annuelle',
                    'gestionnaire_loyer_garanti')
CH_BIEN_MODIF = CH_BIEN_MONTANTS + ('gestionnaire_commission_pct',)
CH_BIEN_CREATION = ('loyer_hc_base', 'charges_base')
CH_SOCIETE = ('capital_social', 'valeur_nominale_part')
CH_TRAVAUX = ('montant_ht', 'montant_ttc')

def _inputs(html):
    """Documentation retirée de la version publique."""
    sortie = {}
    for m in re.finditer(r'<input\b', html):
        i = m.start()
        j = i
        guillemet = None
        while j < len(html):
            c = html[j]
            if guillemet:
                if c == guillemet:
                    guillemet = None
            elif c in '"\'':
                guillemet = c
            elif c == '>':
                break
            j += 1
        balise = html[i:j + 1]
        nom = re.search(r'\bname="([^"]*)"', balise)
        if not nom:
            continue
        valeur = re.search(r'\bvalue="([^"]*)"', balise)
        sortie.setdefault(nom.group(1), []).append(valeur.group(1) if valeur else None)
    return sortie

def _valeurs_value(html, nom):
    """Documentation retirée de la version publique."""
    return [v for v in _inputs(html).get(nom, []) if v is not None]

def _valeurs_pour(champs, saisie):
    """Documentation retirée de la version publique."""
    if saisie == 'distinctes':
        return {c: '%d.%d0' % (1100 + 7 * i, (i % 9) + 1) for i, c in enumerate(champs)}
    return {c: saisie for c in champs}

def _assert_brut(html, attendus, contexte):
    """Documentation retirée de la version publique."""
    for nom, attendu in attendus.items():
        occ = _valeurs_value(html, nom)
        assert occ, f"{contexte} : champ {nom!r} absent du formulaire réaffiché ou sans attribut value="
        assert all(v == attendu for v in occ), (
            f"{contexte} : champ {nom!r} réaffiché {occ!r} au lieu de la saisie brute {attendu!r}")

def _lire(db, requete):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(requete)]
    finally:
        conn.close()

def _executer(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, params)
        conn.commit()
    finally:
        conn.close()

def _poster(client, cas, donnees, fichier=False, suivre=False):
    if fichier:
        donnees = dict(donnees)
        donnees['fichier_pdf'] = (io.BytesIO(PDF_FACTICE), 'q.pdf', 'application/pdf')
        return client.post(cas.url, data=donnees, content_type='multipart/form-data', follow_redirects=suivre)
    return client.post(cas.url, data=donnees, follow_redirects=suivre)

def _semer_delegation(db):
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('SOC-BLQ', 'SCI Blocage')")
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive, gestion_deleguee) "
                 "VALUES ('BIEN-BLQ', 'SOC-BLQ', '1 rue Blocage', 40.0, 0, 1)")
    conn.execute("INSERT INTO gestionnaires (id_gestionnaire, nom, statut, date_creation) "
                 "VALUES ('GES-BLQ', 'Agence Blocage', 'Actif', '2026-01-01T00:00:00')")
    conn.execute("INSERT INTO bien_gestionnaires (id_bien, id_gestionnaire, date_debut_mandat, date_fin_mandat, "
                 "type_mandat, notes) VALUES ('BIEN-BLQ', 'GES-BLQ', '2026-01-01', '', 'gestion_locative', '')")
    conn.commit()
    conn.close()

def _semer_versement(db):
    _semer_delegation(db)
    _executer(db, """INSERT INTO versements_gestionnaire
        (id_versement, id_bien, date_versement, loyer_brut_encaisse, honoraires_gestionnaire, autres_retenues,
         montant_net_recu, gestionnaire_nom, id_gestionnaire, notes, date_import, motif_ecart)
        VALUES ('VERS-M', 'BIEN-BLQ', '2026-01-20', 121212, 4444, 1200, 133000, 'Agence Blocage', 'GES-BLQ', '',
                '2026-01-20T10:00:00', '')""")

def _semer_societe_a(db):
    _executer(db, "INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('SOC-A', 'SCI A', 0)")

BIEN_BASE = {
    'loyer_hc_base': 121212, 'charges_base': 4444, 'loyer_reference': 2500, 'loyer_reference_majore': 3000,
    'complement_loyer': 1000, 'valeur_achat': 25000000, 'taxe_fonciere': 120000, 'assurance_annuelle': 30000,
    'interet_emprunt': 243791, 'gli_prime_annuelle': 1200, 'gestionnaire_loyer_garanti': 101010,
}

BIEN_GET = {
    'loyer_hc_base': '1212.12', 'charges_base': '44.44', 'loyer_reference': '25.00', 'loyer_reference_majore': '30.00',
    'complement_loyer': '10.00', 'valeur_achat': '250000.00', 'taxe_fonciere': '1200.00',
    'assurance_annuelle': '300.00', 'interet_emprunt': '2437.91', 'gli_prime_annuelle': '12.00',
    'gestionnaire_loyer_garanti': '1010.10', 'gestionnaire_commission_pct': '6.5',
}

def _semer_bien(db):
    _semer_societe_a(db)
    colonnes = list(BIEN_BASE) + ['gestionnaire_commission_pct']
    valeurs = [BIEN_BASE[c] for c in BIEN_BASE] + [6.5]
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive, %s) "
                 "VALUES ('BIEN-M', 'SOC-A', '1 rue Test', 40.0, 0, %s)"
                 % (', '.join(colonnes), ', '.join('?' for _ in colonnes)), valeurs)
    conn.commit()
    conn.close()

def _semer_societe_m(db):
    _executer(db, "INSERT INTO societes (id_societe, nom_societe, archive, capital_social, valeur_nominale_part) "
                  "VALUES ('SOC-M', 'SCI M', 0, 150000, 1500)")

def _semer_travaux(db):
    _semer_societe_a(db)
    _executer(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                  "VALUES ('BIEN-T', 'SOC-A', '1 rue T', 40.0, 0)")

def _semer_travaux_modif(db):
    _semer_travaux(db)
    _executer(db, "INSERT INTO travaux (id_travaux, id_bien, description, montant_ht, montant_ttc, statut, "
                  "type_travaux, deductible, taux_tva) "
                  "VALUES ('TRV-1', 'BIEN-T', 'x', 100000, 120000, 'Planifié', 'Entretien', 1, 200)")

@dataclass
class Cas:
    ident: str
    url: str
    champs: tuple
    montants: tuple
    base_post: dict
    correction: dict
    preparer: Callable
    requete: str
    modification: bool = False
    fichier: bool = False
    url_get: Optional[str] = None
    base_db: dict = field(default_factory=dict)
    base_get: dict = field(default_factory=dict)

CAS = [
    Cas('versement-creation', '/gestion-deleguee/versement/nouveau', CH_VERSEMENT, CH_VERSEMENT,
        {'id_bien': 'BIEN-BLQ', 'id_gestionnaire': '', 'date_versement': '2026-02-15',
         'periode_debut': '2026-01-01', 'periode_fin': '2026-01-31', 'motif_ecart': 'x'},
        {'id_gestionnaire': 'GES-BLQ'}, _semer_delegation,
        'SELECT ' + ', '.join(CH_VERSEMENT) + ' FROM versements_gestionnaire'),

    Cas('versement-modification', '/gestion-deleguee/versement/VERS-M/modifier', CH_VERSEMENT, CH_VERSEMENT,
        {'id_bien': 'BIEN-BLQ', 'id_gestionnaire': '', 'date_versement': '2026-01-20', 'periode_debut': '',
         'periode_fin': '', 'motif_ecart': 'x'},
        {'id_gestionnaire': 'GES-BLQ'}, _semer_versement,
        'SELECT ' + ', '.join(CH_VERSEMENT) + " FROM versements_gestionnaire WHERE id_versement='VERS-M'",
        modification=True, url_get='/gestion-deleguee/versement/VERS-M/modifier',
        base_db={'loyer_brut_encaisse': 121212, 'honoraires_gestionnaire': 4444, 'autres_retenues': 1200,
                 'montant_net_recu': 133000},
        base_get={'loyer_brut_encaisse': '1212.12', 'honoraires_gestionnaire': '44.44', 'autres_retenues': '12.0',
                  'montant_net_recu': '1330.0'}),
    Cas('quittance-importee-creation', '/quittances/importer', ('montant_total',), ('montant_total',),
        {'id_bien': '', 'mois_couvert': '2026-01', 'numero_externe': 'X1', 'type_emetteur': 'autre',
         'emetteur': 'Agence'},
        {'id_bien': 'BIEN-BLQ'}, _semer_delegation, 'SELECT montant_total FROM quittances_importees',
        fichier=True),
    Cas('bien-creation', '/biens/ajouter', CH_BIEN_CREATION, CH_BIEN_CREATION,
        {'id_bien': 'BIEN-X', 'adresse_numero_rue': '1 rue Test', 'type_lot': 'Appartement',
         'regime_location': 'Vide', 'statut_bien': 'Loué'},
        {'id_societe': 'SOC-A'}, _semer_societe_a,
        "SELECT " + ', '.join(CH_BIEN_CREATION) + " FROM biens WHERE id_bien='BIEN-X'"),
    Cas('bien-modification', '/biens/BIEN-M/modifier', CH_BIEN_MODIF, CH_BIEN_MONTANTS,
        {'adresse_numero_rue': '1 rue Test', 'id_societe': ''},
        {'id_societe': 'SOC-A'}, _semer_bien,
        "SELECT " + ', '.join(CH_BIEN_MODIF) + " FROM biens WHERE id_bien='BIEN-M'",
        modification=True, url_get='/biens/BIEN-M/modifier',
        base_db=dict(BIEN_BASE, gestionnaire_commission_pct=6.5), base_get=BIEN_GET),
    Cas('societe-creation', '/societes/ajouter', CH_SOCIETE, CH_SOCIETE,
        {'id_societe': 'SOC-N', 'nom_societe': 'SCI N', 'regime_fiscal': 'IR', 'date_cloture_exercice': 'zz',
         'mode_suivi_defaut': 'suivi_complet'},
        {'date_cloture_exercice': '31/12'}, lambda db: None,
        "SELECT " + ', '.join(CH_SOCIETE) + " FROM societes WHERE id_societe='SOC-N'"),
    Cas('societe-modification', '/societes/SOC-M/modifier', CH_SOCIETE, CH_SOCIETE,
        {'nom_societe': 'SCI M', 'date_cloture_exercice': 'zz', 'mode_suivi_defaut': 'suivi_complet'},
        {'date_cloture_exercice': '31/12'}, _semer_societe_m,
        "SELECT " + ', '.join(CH_SOCIETE) + " FROM societes WHERE id_societe='SOC-M'",
        modification=True, url_get='/societes/SOC-M/modifier',
        base_db={'capital_social': 150000, 'valeur_nominale_part': 1500},
        base_get={'capital_social': '1500.00', 'valeur_nominale_part': '15.00'}),
    Cas('travaux-creation', '/travaux/ajouter', CH_TRAVAUX, CH_TRAVAUX,
        {'id_travaux': 'TRV-1', 'id_bien': 'BIEN-T', 'description': 'x', 'date_debut': '2026-01-01',
         'statut': 'Planifié', 'type_travaux': 'Entretien', 'taux_tva': '200', 'date_paiement': 'zz'},
        {'date_paiement': ''}, _semer_travaux, 'SELECT montant_ht, montant_ttc FROM travaux'),
    Cas('travaux-modification', '/travaux/TRV-1/modifier', CH_TRAVAUX, CH_TRAVAUX,
        {'id_bien': 'BIEN-T', 'description': 'x', 'date_debut': '2026-01-01', 'statut': 'Planifié',
         'type_travaux': 'Entretien', 'taux_tva': '200', 'deductible': '1', 'date_paiement': 'zz'},
        {'date_paiement': ''}, _semer_travaux_modif, 'SELECT montant_ht, montant_ttc FROM travaux',
        modification=True, url_get='/travaux/TRV-1/modifier',
        base_db={'montant_ht': 100000, 'montant_ttc': 120000},
        base_get={'montant_ht': '1000.00', 'montant_ttc': '1200.00'}),
]
CAS_MODIFICATION = [c for c in CAS if c.modification]
IDS = [c.ident for c in CAS]
IDS_MODIF = [c.ident for c in CAS_MODIFICATION]

@pytest.fixture
def client(app_test, db_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import app as module_app
    import helpers
    monkeypatch.setitem(module_app.app.config, 'PROPAGATE_EXCEPTIONS', False)
    monkeypatch.setattr(helpers, 'UPLOAD_DIR', str(tmp_path / 'uploads'))
    return app_test

def _refus(client, db_test, cas, saisie):
    """Documentation retirée de la version publique."""
    cas.preparer(db_test)
    avant = _lire(db_test, cas.requete)
    valeurs = _valeurs_pour(cas.champs, saisie)
    reponse = _poster(client, cas, {**cas.base_post, **valeurs})
    assert reponse.status_code == 200, f"{cas.ident} : le POST refusé doit réafficher le formulaire (HTTP 200)"
    html = reponse.get_data(as_text=True)
    assert _lire(db_test, cas.requete) == avant, f"{cas.ident} : un POST REFUSÉ ne doit rien écrire"
    return html, valeurs, avant

@pytest.mark.parametrize('saisie', SAISIES)
@pytest.mark.parametrize('cas', CAS, ids=IDS)
def test_v1_refus_reaffiche_la_saisie_brute(client, db_test, cas, saisie):
    html, valeurs, _ = _refus(client, db_test, cas, saisie)
    _assert_brut(html, valeurs, f"{cas.ident} / saisie {saisie}")

SAISIES_POINT = tuple(s for s in SAISIES if ',' not in s)

@pytest.mark.parametrize('saisie', SAISIES_POINT)
@pytest.mark.parametrize('cas', CAS, ids=IDS)
def test_v2_renvoi_tel_quel_enregistre_le_montant_tape(client, db_test, cas, saisie):
    html, valeurs, _ = _refus(client, db_test, cas, saisie)

    renvoi = {c: _valeurs_value(html, c)[0] for c in cas.champs}
    reponse = _poster(client, cas, {**cas.base_post, **cas.correction, **renvoi}, fichier=cas.fichier)
    assert reponse.status_code == 302, f"{cas.ident} : le renvoi corrigé doit être accepté (redirection)"
    lignes = _lire(db_test, cas.requete)
    assert len(lignes) == 1, f"{cas.ident} : une ligne attendue en base après le renvoi, trouvé {len(lignes)}"
    for m in cas.montants:
        attendu = euros_to_cents(valeurs[m])
        assert lignes[0][m] == attendu, (
            f"{cas.ident} / saisie {saisie} : {m} enregistré {lignes[0][m]} centimes, attendu {attendu}")

@pytest.mark.parametrize('cas', CAS, ids=IDS)
def test_v2_virgule_jamais_un_montant_faux_enregistre(client, db_test, cas):
    """Documentation retirée de la version publique."""
    html, valeurs, avant = _refus(client, db_test, cas, '1212,12')
    renvoi = {c: _valeurs_value(html, c)[0] for c in cas.champs}
    reponse = _poster(client, cas, {**cas.base_post, **cas.correction, **renvoi}, fichier=cas.fichier)
    lignes = _lire(db_test, cas.requete)
    if reponse.status_code == 302:
        assert len(lignes) == 1
        for m in cas.montants:
            assert lignes[0][m] == euros_to_cents('1212,12') == 121212, f"{cas.ident} : {m} = {lignes[0][m]}"
    else:
        assert reponse.status_code == 200, f"{cas.ident} : ni accepté ni refusé proprement"
        assert lignes == avant, f"{cas.ident} : un refus ne doit rien écrire"
        _assert_brut(reponse.get_data(as_text=True), valeurs, f"{cas.ident} / second refus")

@pytest.mark.parametrize('cas', CAS_MODIFICATION, ids=IDS_MODIF)
def test_v3_modification_base_juste_reste_juste_apres_un_refus(client, db_test, cas):
    cas.preparer(db_test)
    assert _lire(db_test, cas.requete) == [cas.base_db], "préparation : la base doit porter les valeurs justes"

    get = client.get(cas.url_get)
    assert get.status_code == 200
    html_get = get.get_data(as_text=True)
    affiche = {c: _valeurs_value(html_get, c)[0] for c in cas.champs}
    assert affiche == cas.base_get, f"{cas.ident} : l'affichage du GET a changé : {affiche!r}"

    reponse = _poster(client, cas, {**cas.base_post, **affiche})
    assert reponse.status_code == 200
    html_refus = reponse.get_data(as_text=True)
    assert _lire(db_test, cas.requete) == [cas.base_db], "le refus ne doit rien écrire"

    _assert_brut(html_refus, affiche, f"{cas.ident} / après refus")

    renvoi = {c: _valeurs_value(html_refus, c)[0] for c in cas.champs}
    reponse = _poster(client, cas, {**cas.base_post, **cas.correction, **renvoi})
    assert reponse.status_code == 302, f"{cas.ident} : le renvoi corrigé doit être accepté"
    assert _lire(db_test, cas.requete) == [cas.base_db], (
        f"{cas.ident} : le montant JUSTE de la base a été réécrit par le renvoi d'un formulaire refusé")

@pytest.mark.parametrize('pct', ['6.5', '7,5', 'abc', '10'])
def test_v4_pourcentage_commission_refus_sans_erreur_serveur(client, db_test, pct):
    _semer_bien(db_test)
    reponse = client.post('/biens/BIEN-M/modifier', data={'adresse_numero_rue': '1 rue Test', 'id_societe': '',
                                                          'gestionnaire_commission_pct': pct})
    assert reponse.status_code == 200, (
        f"HTTP {reponse.status_code} au refus avec commission {pct!r} : la page de refus ne doit pas planter")
    html = reponse.get_data(as_text=True)
    assert 'La société est obligatoire' in html, "le message de validation doit rester visible"
    _assert_brut(html, {'gestionnaire_commission_pct': pct}, f"commission {pct!r}")
    assert _lire(db_test, "SELECT gestionnaire_commission_pct AS p FROM biens WHERE id_bien='BIEN-M'") == [{'p': 6.5}]

def test_v4_pourcentage_commission_creation_sans_champ_ne_plante_pas(client, db_test):
    """Documentation retirée de la version publique."""
    _semer_societe_a(db_test)
    reponse = client.post('/biens/ajouter', data={'id_bien': 'BIEN-X', 'adresse_numero_rue': '1 rue Test',
                                                  'type_lot': 'Appartement', 'regime_location': 'Vide', 'statut_bien': 'Loué',
                                                  'gestionnaire_commission_pct': '6.5'})
    assert reponse.status_code == 200

def _rendre_post(gabarit, donnees_post, contexte_dans_requete=None, **contexte):
    """Documentation retirée de la version publique."""
    import app as module_app
    from flask import render_template
    with module_app.app.test_request_context('/', method='POST', data=donnees_post):
        if contexte_dans_requete:
            contexte = {**contexte, **contexte_dans_requete()}
        return render_template(gabarit, **contexte)

V5_VERSEMENT = ({'loyer_brut_encaisse': 121212, 'honoraires_gestionnaire': 4444, 'autres_retenues': 1200,
                 'montant_net_recu': 133000},
                {'loyer_brut_encaisse': '1212.12', 'honoraires_gestionnaire': '44.44', 'autres_retenues': '12.0',
                 'montant_net_recu': '1330.0'})
V5_QUITTANCE = ({'montant_total': 101010}, {'montant_total': '1010.1'})
V5_SOCIETE = ({'capital_social': 150000, 'valeur_nominale_part': 1500},
              {'capital_social': '1500.00', 'valeur_nominale_part': '15.00'})
V5_TRAVAUX = ({'montant_ht': 100000, 'montant_ttc': 120000}, {'montant_ht': '1000.00', 'montant_ttc': '1200.00'})
V5_CHAMPS = (
    [('versement_gestionnaire_form.html', c) for c in CH_VERSEMENT]
    + [('quittance_importee_form.html', 'montant_total')]
    + [('biens_form.html', c) for c in CH_BIEN_MODIF]
    + [('societes_form.html', c) for c in CH_SOCIETE]
    + [('travaux_form.html', c) for c in CH_TRAVAUX]
)

def _v5_attendu_base(gabarit, champ):
    """Documentation retirée de la version publique."""
    table = {'versement_gestionnaire_form.html': V5_VERSEMENT[1], 'quittance_importee_form.html': V5_QUITTANCE[1],
             'biens_form.html': BIEN_GET, 'societes_form.html': V5_SOCIETE[1], 'travaux_form.html': V5_TRAVAUX[1]}[gabarit]
    return table[champ]

def test_v5_les_valeurs_de_base_sont_distinctes_par_champ():
    for table in (V5_VERSEMENT[1], V5_QUITTANCE[1], BIEN_GET, V5_SOCIETE[1], V5_TRAVAUX[1]):
        assert len(set(table.values())) == len(table), f"valeurs de base non distinctes : {table}"
    assert len(V5_CHAMPS) == 21 and len(set(V5_CHAMPS)) == 21

@pytest.mark.parametrize('gabarit,champ', V5_CHAMPS, ids=[f"{g.split('_form')[0]}-{c}" for g, c in V5_CHAMPS])
def test_v5_champ_non_poste_affiche_la_base_convertie(client, db_test, gabarit, champ):
    tous = [c for g, c in V5_CHAMPS if g == gabarit]
    postes = _valeurs_pour([c for c in tous if c != champ], 'distinctes')
    if gabarit == 'biens_form.html':

        _semer_bien(db_test)
        reponse = client.post('/biens/BIEN-M/modifier', data={'adresse_numero_rue': '1 rue Test', 'id_societe': '',
                                                              **postes})
        assert reponse.status_code == 200
        html = reponse.get_data(as_text=True)
    elif gabarit == 'versement_gestionnaire_form.html':
        html = _rendre_post(gabarit, postes, mode='modification', biens=[], locataires=[], gestionnaires=[],
                            id_versement='VERS-M', form=dict(V5_VERSEMENT[0]))
    elif gabarit == 'quittance_importee_form.html':
        html = _rendre_post(gabarit, {'emetteur': 'Agence'}, biens=[], locataires=[], gestionnaires_actifs=[],
                            syndics_actifs=[], form=dict(V5_QUITTANCE[0]))
    elif gabarit == 'societes_form.html':
        from routes.societes import _donnees_form_societe, _type_du_champ_date
        societe = {'id_societe': 'SOC-M', 'nom_societe': 'SCI M', **V5_SOCIETE[0]}
        _semer_societe_m(db_test)

        html = _rendre_post(gabarit, {'nom_societe': 'SCI M', **postes}, action='Modifier', societe=societe,
                            type_du_champ_date=_type_du_champ_date,
                            choix=construire_choix(LISTES_SOCIETES, societe, None),
                            contexte_dans_requete=lambda: _donnees_form_societe(societe))
    else:
        _semer_travaux_modif(db_test)
        travail = {'id_travaux': 'TRV-1', **V5_TRAVAUX[0]}
        html = _rendre_post(gabarit, postes, biens=[], action='Modifier', travail=travail,
                            choix=construire_choix(LISTES_TRAVAUX, travail, None))
    if postes:
        _assert_brut(html, postes, f"{gabarit} : champs postés")
    attendu = _v5_attendu_base(gabarit, champ)
    occ = _valeurs_value(html, champ)
    assert occ, f"{gabarit} / {champ} : champ absent ou sans value="
    assert all(v == attendu for v in occ), (
        f"{gabarit} / {champ} : non posté, attendu la valeur de la base {attendu!r}, obtenu {occ!r}")

@pytest.mark.parametrize('cas', CAS_MODIFICATION, ids=IDS_MODIF)
def test_v6_get_modification_affiche_la_base_comme_avant(client, db_test, cas):
    cas.preparer(db_test)
    html = client.get(cas.url_get).get_data(as_text=True)
    attendu = dict(cas.base_get)
    for nom, valeur in attendu.items():
        assert _valeurs_value(html, nom) == [valeur], f"{cas.ident} : GET {nom} != {valeur!r}"

@pytest.mark.parametrize('url,champs,preparer', [
    ('/gestion-deleguee/versement/nouveau', CH_VERSEMENT, _semer_delegation),
    ('/quittances/importer', ('montant_total',), _semer_delegation),
    ('/biens/ajouter', CH_BIEN_CREATION, _semer_societe_a),
    ('/societes/ajouter', CH_SOCIETE, lambda db: None),
    ('/travaux/ajouter', CH_TRAVAUX, _semer_travaux),
], ids=['versement', 'quittance-importee', 'bien', 'societe', 'travaux'])
def test_v6_get_creation_laisse_les_montants_vides(client, db_test, url, champs, preparer):
    preparer(db_test)
    html = client.get(url).get_data(as_text=True)
    for nom in champs:
        assert _valeurs_value(html, nom) == [''], f"GET création {url} : {nom} doit être vide"

CONVERSION = re.compile(r"cents_to_euros|/\s*100|\|\s*format")
JINJA_OUVRE = ('{{', '{%', '{#')
JINJA_FERME = {'{{': '}}', '{%': '%}', '{#': '#}'}

def _fin_jinja(texte, i):
    """Documentation retirée de la version publique."""
    ferme = JINJA_FERME[texte[i:i + 2]]
    j = texte.find(ferme, i + 2)
    return len(texte) if j < 0 else j + 2

def _fin_balise(texte, debut):
    """Documentation retirée de la version publique."""
    i = debut
    guillemet = None
    while i < len(texte):
        if texte.startswith(JINJA_OUVRE, i):
            i = _fin_jinja(texte, i)
            continue
        c = texte[i]
        if guillemet:
            if c == guillemet:
                guillemet = None
        elif c in '"\'':
            guillemet = c
        elif c == '>':
            return i + 1
        i += 1
    return len(texte)

def _attributs(balise):
    """Documentation retirée de la version publique."""
    attrs = {}
    i = len('<input')
    n = len(balise)
    while i < n:
        if balise.startswith(JINJA_OUVRE, i):
            i = _fin_jinja(balise, i)
            continue
        if balise[i].isspace() or balise[i] in '/>':
            i += 1
            continue
        m = re.match(r'[^\s=/>{]+', balise[i:])
        if not m:
            i += 1
            continue
        nom = m.group(0).lower()
        i += len(nom)
        j = i
        while j < n and balise[j].isspace():
            j += 1
        if j >= n or balise[j] != '=':
            attrs.setdefault(nom, None)
            continue
        j += 1
        while j < n and balise[j].isspace():
            j += 1
        if j < n and balise[j] in '"\'':
            guillemet = balise[j]
            k = j + 1
            while k < n:
                if balise.startswith(JINJA_OUVRE, k):
                    k = _fin_jinja(balise, k)
                    continue
                if balise[k] == guillemet:
                    break
                k += 1
            attrs.setdefault(nom, balise[j + 1:k])
            i = k + 1
        else:
            k = j
            while k < n and not balise[k].isspace() and balise[k] != '>':
                k = _fin_jinja(balise, k) if balise.startswith(JINJA_OUVRE, k) else k + 1
            attrs.setdefault(nom, balise[j:k])
            i = k
    return attrs

def _sans_commentaires_jinja(texte):
    """Documentation retirée de la version publique."""
    sortie = []
    i = 0
    while i < len(texte):
        if texte.startswith('{#', i):
            j = _fin_jinja(texte, i)
            sortie.append(re.sub(r'[^\n]', ' ', texte[i:j]))
            i = j
        else:
            sortie.append(texte[i])
            i += 1
    return ''.join(sortie)

def _tous_les_gabarits():
    for dossier, _, fichiers in os.walk(DOSSIER_GABARITS):
        for nom_fichier in sorted(fichiers):
            if nom_fichier.endswith('.html'):
                yield os.path.join(dossier, nom_fichier)

def _champs_convertis():
    """Documentation retirée de la version publique."""
    trouves = []
    for chemin in _tous_les_gabarits():
        with open(chemin, 'rb') as f:
            texte = _sans_commentaires_jinja(f.read().decode('utf-8'))
        relatif = os.path.relpath(chemin, DOSSIER_GABARITS).replace('\\', '/')
        for m in re.finditer(r'<input\b', texte):
            balise = texte[m.start():_fin_balise(texte, m.start())]
            attrs = _attributs(balise)
            valeur = attrs.get('value')
            if valeur is None or not CONVERSION.search(valeur):
                continue
            trouves.append((relatif, texte[:m.start()].count('\n') + 1, attrs.get('name'), valeur, texte))
    return trouves

def _fin_appel(texte, ouvrante):
    """Documentation retirée de la version publique."""
    profondeur = 0
    guillemet = None
    for i in range(ouvrante, len(texte)):
        c = texte[i]
        if guillemet:
            if c == guillemet:
                guillemet = None
        elif c in '"\'':
            guillemet = c
        elif c == '(':
            profondeur += 1
        elif c == ')':
            profondeur -= 1
            if profondeur == 0:
                return i
    return -1

def _classer(gabarit, nom, valeur, texte):
    """Documentation retirée de la version publique."""
    statique = bool(nom) and '{' not in nom
    nom_re = re.escape(nom) if statique else r"[^']+"
    entier = re.fullmatch(r"\{\{\s*request\.form\.get\(\s*'%s'\s*,.*\)\s*\}\}" % nom_re, valeur, re.S)
    if entier:
        debut = valeur.index('(', valeur.index('request.form.get'))
        if valeur[_fin_appel(valeur, debut) + 1:].strip() == '}}':
            return 'defaut'
    if list(re.finditer(r"request\.form\.get\(\s*'([^']*)'(?:\s*,\s*'')?\s*\)(?!\s+if\b)", valeur)):
        return None
    if re.search(r"request\.form\.get\(\s*'%s'(?:\s*,\s*'')?\s*\)\s+if\b[^{}]*?request\.method\s*==\s*'POST'" % nom_re, valeur):

        if re.match(r"\{\{\s*\(", valeur.strip()):
            v = valeur.strip()
            fin = _fin_appel(v, v.index('('))
            if fin == -1 or v[fin + 1:].strip() != '}}':
                return None
        return 'post'
    if (re.search(r"saisie_carte\.get\(\s*'%s'(?:\s*,\s*'')?\s*\)\s+if\s+saisie_carte\b" % nom_re, valeur)
            and re.search(r"\{%\s*set\s+saisie_carte\s*=\s*request\.form\s+if\s+request\.method\s*==\s*'POST'", texte)):
        return 'carte'
    if re.search(r"\{%%\s*if\s+(valeurs_soumises|post)\s*%%\}\s*\{\{\s*\1\.%s\b" % nom_re, valeur):
        return 'bloc'
    prefixe = (nom or '').split('{{')[0]
    if (prefixe and re.search(r"valeurs\.get\(\s*'%s'\s*~[^)]*,\s*''\s*\)\s+if\s+mode_err\s+else\b" % re.escape(prefixe), valeur)
            and re.search(r"\{%\s*set\s+mode_err\s*=", texte)):
        return 'valeurs'
    return None

LISTE_BLANCHE = {
    ('bail_renouveler.html', 'loyer_hc_bail', "{{ '%.2f'|format(loyer_appele|cents_to_euros) if loyer_appele else '' }}"): (
        1, "loyer appelé aujourd'hui, lu dans la BASE ; le refus de baux.bail_renouveler REDIRIGE (carte_refus), "
           "la saisie n'est jamais rendue par ce gabarit"),
    ('bail_renouveler.html', 'charges_bail', "{{ '%.2f'|format(charges_appelees|cents_to_euros) if charges_appelees else '' }}"): (
        1, "idem : valeur de la BASE, refus par redirection"),
    ('bail_renouveler.html', 'depot_garantie_bail', "{{ '%.2f'|format(bail_actuel['depot_garantie_bail']|cents_to_euros) if bail_actuel and bail_actuel['depot_garantie_bail'] else '' }}"): (
        1, "idem : valeur du bail de la BASE, refus par redirection"),
    ('depense_form.html', 'montant', "{{ pre_montant if pre_montant else ('%.2f'|format(d.montant|cents_to_euros) if d and d.montant else '') }}"): (
        1, "la route passe pre_montant = la saisie BRUTE (request.form.get('montant'), depenses.py:503 et 680) ; la "
           "conversion ne s'applique qu'à la ligne de base d.montant"),
    ('facture_repartie_form.html', 'echo_{{ l.n }}', "{% if l.montant_serveur %}{{ '%d.%02d'|format(l.montant_serveur // 100, l.montant_serveur % 100) }}{% else %}{{ l.echo }}{% endif %}"): (
        1, "champ CACHÉ : montant calculé par le serveur (centimes, formaté en euros) ou, à défaut, l.echo, la saisie brute"),
    ('fiscal_2072.html', 'montant', "{% if reintegration_existe %}{{ '%.2f'|format((reintegration_active or 0) / 100) }}{% endif %}"): (
        1, "montant de réintégration lu en base ; la route fiscal_2072_reintegration REDIRIGE à "
           "chaque refus (fiscal.py:994-1018), la saisie n'est pas rendue ici"),
    ('flux_form.html', 'total_appele_display', "{{ '%.2f'|format(appel_propre|cents_to_euros) if appel_propre is not none else '' }}"): (
        1, "champ readonly (« Appelé » = appel propre posé par le serveur en CENTIMES, `_appel_propre_du_formulaire` : None quand la "
           "transaction est une saisie reposte en euros) : non saisissable, ignoré par la route (CA-1-4b3-1)"),
    ('flux_form.html', 'total_encaisse_reel', "{{ '%.2f'|format(transaction['total_encaisse_reel']|cents_to_euros) if transaction['total_encaisse_reel'] else '' }}"): (
        1, "champ CACHÉ d'un loyer à paiements détaillés, rendu seulement si transaction.nb_details existe : seul "
           "flux_modifier le pose, sur la ligne de BASE en centimes (flux.py:664) ; il reçoit donc toujours des centimes, "
           "jamais la saisie. Les refus qui rendent la saisie brute n'ont pas nb_details et rendent le champ gardé "
           "de la ligne 78 (saisie_carte)"),
    ('flux_paiement.html', 'montant', "{{ '%.2f'|format(ecart|cents_to_euros) }}"): (
        1, "champ CACHÉ du geste « Dater » : l'écart calculé par le serveur (flux.py:1617), pas une saisie"),
    ('flux_paiement.html', 'montant', "{{ '%.2f'|format(p.montant_paye|cents_to_euros) }}"): (
        1, "formulaire « Corriger » d'une ligne de paiement EXISTANTE : p est la ligne de la base ; la saisie d'un "
           "refus de ce geste ne passe pas par ce champ"),
    ('locataire_sortie.html', 'retenue_proposee', '{{ "%.2f"|format(stc.retenues_dg.retenue_loyers|cents_to_euros) if stc else request.form.get(\'retenue_proposee\', \'\') }}'): (
        1, "champ CACHÉ : la retenue calculée par le serveur (centimes) ; sans solde calculé, le champ caché renvoyé tel quel (euros)"),
    ('locataire_sortie.html', 'dg_loyers', '{{ retenue_recalculee if retenue_recalculee is defined else request.form.get(\'dg_loyers\', "%.2f"|format((stc.retenues_dg.retenue_loyers if stc else [0, -solde[\'solde\']]|max)|cents_to_euros)) }}'): (
        1, "retenue_recalculee est posée par la route, en euros, au seul refus « Retenue sur loyers recalculée » ; sinon la saisie "
           "brute, et la conversion ne s'applique qu'à la valeur calculée du premier affichage"),
    ('regularisation_guide.html', 'cr_{{ r[\'id_locataire\'] }}', "{{ r['charges_reelles_saisie_brute'] if r.get('charges_reelles_saisie_brute') is not none else ('%.2f'|format(r['charges_reelles'] / 100) if r['deja_saisie'] else '') }}"): (
        1, "la saisie brute (charges_reelles_saisie_brute) passe AVANT la conversion de la base : la conversion ne "
           "s'applique qu'à la ligne de base r['charges_reelles']"),
    ('societes_form.html', 'reliquat_39c_montant', "{{ '%.2f'|format(reliquat_39c['montant_centimes']|cents_to_euros) if reliquat_39c else '' }}"): (
        1, "formulaire séparé (stock 39 C) lu en base ; sa route REDIRIGE au refus (societes.py:562-650, carte_refus)"),
    ('societes_form.html', 'deficits_is_montant', "{{ '%.2f'|format(deficits_is['montant_centimes']|cents_to_euros) if deficits_is else '' }}"): (
        1, "formulaire séparé (déficits IS) lu en base ; sa route REDIRIGE au refus (carte_refus)"),
}

CHAMPS_CORRIGES = (
    {('versement_gestionnaire_form.html', c) for c in CH_VERSEMENT}
    | {('quittance_importee_form.html', 'montant_total')}
    | {('biens_form.html', c) for c in CH_BIEN_MODIF}
    | {('societes_form.html', c) for c in CH_SOCIETE}
    | {('travaux_form.html', c) for c in CH_TRAVAUX}
)

def _sans_garde():
    """Documentation retirée de la version publique."""
    return [(g, l, n, v) for g, l, n, v, t in _champs_convertis() if _classer(g, n, v, t) is None]

def _norm(valeur):
    """Documentation retirée de la version publique."""
    return ' '.join(valeur.split())

def _est_listee(gabarit, nom, valeur):
    return any(gabarit == gg and nom == nn and _norm(valeur) == vv for (gg, nn, vv) in LISTE_BLANCHE)

def test_v7_tout_champ_qui_convertit_une_valeur_porte_une_garde_agissante():
    inattendus = []
    for g, ligne, nom, valeur in _sans_garde():
        if not _est_listee(g, nom, valeur):
            inattendus.append((g, ligne, nom))
    assert not inattendus, (
        "Champ(s) qui convertissent une valeur SANS garde reconnue et agissante (une saisie refusée serait relue comme "
        f"des centimes) : {inattendus}. Poser `request.form.get(x, '') if request.method == 'POST' and x in "
        "request.form else <expression du GET>` ou, si le champ n'est pas saisissable, le déclarer dans LISTE_BLANCHE "
        "avec sa raison.")

def test_v7_la_liste_blanche_n_a_ni_entree_morte_ni_ligne_en_trop():
    """Documentation retirée de la version publique."""
    sans = _sans_garde()
    for (g, nom, valeur_entiere), (nombre, raison) in LISTE_BLANCHE.items():
        assert raison.strip()
        assert valeur_entiere == _norm(valeur_entiere), f"{(g, nom)} : clé non normalisée"
        trouvees = [s for s in sans if s[0] == g and s[2] == nom and _norm(s[3]) == valeur_entiere]
        assert len(trouvees) == nombre, (
            f"{(g, nom)} : {len(trouvees)} ligne(s) sans garde dont la valeur ENTIÈRE est celle listée, {nombre} déclarée(s) "
            "(retoucher une ligne listée oblige à la rejustifier)")

def test_v7_les_champs_corriges_restent_gardes_plancher():
    gardes = {(g, n) for g, _, n, v, t in _champs_convertis() if _classer(g, n, v, t) == 'post'}
    manquants = CHAMPS_CORRIGES - gardes
    assert not manquants, f"Champs corrigés par CA-3a qui ne portent plus la garde POST agissante : {sorted(manquants)}"
    assert len(CHAMPS_CORRIGES) == 21
    assert len(gardes) >= 21

def test_v7_l_extracteur_voit_les_formes_jinja_et_les_guillemets():
    """Documentation retirée de la version publique."""
    texte = (
        '<input\n  type="number"\n  name="a"\n  value="{% if s %}{{ s.a }}{% else %}{{ "%.2f"|format(x|cents_to_euros) }}{% endif %}"\n  id="a">'
        "<input name='b' value='{{ (x / 100)|round(2) }}'>"
        '<input name="c_{{ n }}" value="{{ y }}" {% if z %}required{% endif %}>'
    )
    balises = [texte[m.start():_fin_balise(texte, m.start())] for m in re.finditer(r'<input\b', texte)]
    assert len(balises) == 3
    a, b, c = (_attributs(x) for x in balises)
    assert a['name'] == 'a' and 'format(x|cents_to_euros)' in a['value'] and a['id'] == 'a'
    assert b['name'] == 'b' and b['value'] == '{{ (x / 100)|round(2) }}'
    assert c['name'] == 'c_{{ n }}' and c['value'] == '{{ y }}'
    assert _classer('t.html', 'a', a['value'], '') is None
    assert _classer('t.html', 'a', "{{ request.form.get('a', '') if request.method == 'POST' else (x|cents_to_euros) }}", '') == 'post'

    assert _classer('t.html', 'a', "{{ (request.form.get('a', '')|float / 100) if request.method == 'POST' else (x|cents_to_euros) }}", '') is None

    assert _classer('t.html', 'a', "{{ request.form.get('b', '') if request.method == 'POST' else (x|cents_to_euros) }}", '') is None

def test_v7_m1_la_conditionnelle_doit_etre_l_expression_entiere():
    """Documentation retirée de la version publique."""
    sain = "{{ (request.form.get('a', '') if request.method == 'POST' else (x|cents_to_euros)) }}"
    assert _classer('t.html', 'a', sain, '') == 'post'
    assert _classer('t.html', 'a', "{{ request.form.get('a', '') if request.method == 'POST' else (x|cents_to_euros) }}", '') == 'post'
    for apres in ("|float / 100", " / 100", "|round(2)", "|int", " ~ ''"):
        fautif = "{{ (request.form.get('a', '') if request.method == 'POST' else (x|cents_to_euros))%s }}" % apres
        assert _classer('t.html', 'a', fautif, '') is None, apres

    g5 = "{{ (request.form.get('a','') if request.method == 'POST' else (x|cents_to_euros))|float / 100 }}"
    assert _classer('t.html', 'a', g5, '') is None

def test_v7_m2_une_ligne_listee_retouchee_sort_de_la_liste_blanche():
    """Documentation retirée de la version publique."""
    (gabarit, nom, entiere), _ = next(iter(LISTE_BLANCHE.items()))
    assert _est_listee(gabarit, nom, entiere)
    assert _est_listee(gabarit, nom, entiere.replace(' ', '  ').replace('{{ ', '{{\n  '))
    assert _est_listee(gabarit, nom, entiere + ' ')
    assert not _est_listee(gabarit, nom, entiere.replace('}}', '| float }}', 1))
    assert not _est_listee(gabarit, nom, entiere.replace('if ', 'if not ', 1))
    for (g, n, v) in LISTE_BLANCHE:

        assert not _est_listee(g, n, 'x' + v) and not _est_listee(g, n, v + 'x'), (g, n)

def test_v7_les_docstrings_ne_prescrivent_plus_le_motif_fautif():
    """Documentation retirée de la version publique."""
    import helpers
    import helpers_flash
    assert 'travail=dict(request.form)' not in helpers.valider_montant_saisi.__doc__
    assert 'bien=dict(request.form)' not in helpers_flash.__doc__
