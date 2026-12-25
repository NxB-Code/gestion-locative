"""Documentation retirée de la version publique."""
import email
import html as html_lib
import random
import re
import sqlite3
from datetime import date
from io import BytesIO

import pytest

from db.loyers import ajouter_paiement_detail, generer_flux_mensuels
from db.ventilation_loyers import (document_de_periode, document_du_mois, document_vide, ventiler_chaine_locataire,
                                   ventiler_paiements)

LOYER, CHARGES = 60000, 4631
P = LOYER + CHARGES
M1, M2, M3, M4 = '2026-01', '2026-02', '2026-03', '2026-04'
MOIS = [M1, M2, M3, M4]
LOC = 'loc_ca11'

def _f(mois, enc=0, loyer=LOYER, charges=CHARGES, id_transaction=None, **autres):
    d = {'id_transaction': id_transaction or f'Q-{mois}-L', 'mois_facturation': mois,
         'loyer_hc_appele': loyer, 'charges_appelees': charges, 'total_encaisse_reel': enc, 'taux_tva_pdm': None, 'tva_appelee': 0}
    d.update(autres)
    return d

def _quatre(encs, ouverture=0, **kw):
    return ventiler_paiements([_f(m, e) for m, e in zip(MOIS, encs)], ouverture, **kw)

def _col(v, champ):
    return [getattr(m, champ) for m in v.mois]

def _texte(html):
    texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    return html_lib.unescape(texte).strip().replace("\xa0", " ").replace("\u202f", " ")

def _est_pdf(request):
    """Documentation retirée de la version publique."""
    return 'pdf' in request.node.callspec.params.values()

TITRES_V4G = {'quittance': 'Quittance de loyer de ', 'recu_partiel': 'Reçu de paiement partiel de ',
              'recu_versement': 'Reçu de paiement partiel de '}
PIED_RECU_V4G = 'Reçu délivré pour un paiement partiel (article 21 de la loi n° 89-462 du 6 juillet 1989).'

def _titre_v4g(brut):
    """Documentation retirée de la version publique."""
    m = re.search(r'<table class="bandeau"><tr><td>(.*?)</td>', brut, re.S)
    assert m, "titre absent"
    return _texte(m.group(1))

def _bilan(brut, colonne='Mois'):
    """Documentation retirée de la version publique."""
    m = re.search(r'Solde antérieur ' + colonne + r' Total Réglé Net à payer((?: −?\d[\d ]*,\d\d €){5})', _texte(brut))
    assert m, "bilan absent"
    return re.findall(r'−?\d[\d ]*,\d\d €', m.group(1))

TITRES_T1_V4G = {'quittance': 'Quittance de loyer du 1T26', 'recu_partiel': 'Reçu de paiement partiel du 1T26',
                 'recu_versement': 'Reçu de paiement partiel du 1T26'}
ARRIERE_T_V4G = "Versement reçu, imputé sur l'arriéré antérieur : "
PHRASE_RECU_T_V4G = ('Ce document est un reçu de paiement partiel : il ne vaut pas quittance pour les mois qui ne sont pas '
                     'intégralement acquittés.')

def _est_trim(url):
    """Documentation retirée de la version publique."""
    return 'trimestrielle' in url

def _arriere_v4g(brut, montant):
    """Documentation retirée de la version publique."""
    return bool(re.fullmatch(r"Versement reçu(?: le \d\d/\d\d/\d{4})?, imputé sur l'arriéré antérieur : " + re.escape(montant),
                             _p(brut, 'versement-arriere') or ''))

def _pied_mensuel(brut):
    m = re.search(r'<p class="phrase-pied">(.*?)</p>', brut, re.S)
    assert m, "bas de page absent"
    return _texte(m.group(1))

def _seed(db_path, id_loc=LOC, ouverture=0):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('soc_ca11', 'SCI CA11', 0)")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                 "VALUES (?, 'soc_ca11', '1 rue CA11', 40.0, 0)", (f'bien_{id_loc}',))
    conn.execute(
        "INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        "statut_locataire, loyer_hc_bail, charges_bail, solde_ouverture, email_contact, consentement_email) "
        "VALUES (?, 'Locataire CA11', ?, '2024-01-01', 'Actif', ?, ?, ?, 'ca11@example.test', 1)",
        (id_loc, f'bien_{id_loc}', LOYER, CHARGES, ouverture))
    conn.commit()
    conn.close()

def _tx(rang, id_loc=LOC):
    return f'Q-{MOIS[rang - 1]}-{id_loc}'

def _borner(db_path, fin='2026-01-31', id_loc=LOC):
    """Documentation retirée de la version publique."""
    _sql(db_path, "UPDATE locataires SET date_expiration_bail=?, renouvellement_tacite=0 WHERE id_locataire=?", (fin, id_loc))

def _generer(n=4):
    for mois in MOIS[:n]:
        generer_flux_mensuels(mois)

def _payer(rang, montant, id_loc=LOC):
    """Documentation retirée de la version publique."""
    ajouter_paiement_detail(_tx(rang, id_loc), f'{MOIS[rang - 1]}-15', montant, 'Virement', 'REF-CA11', '',
                            autoriser_trop_percu=True, autoriser_date_future=True)

def _sql(db_path, requete, params=()):
    conn = sqlite3.connect(db_path)
    conn.execute(requete, params)
    conn.commit()
    conn.close()

def _lire(db_path, requete, params=()):
    conn = sqlite3.connect(db_path)
    ligne = conn.execute(requete, params).fetchone()
    conn.close()
    return ligne

@pytest.fixture
def qr(monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    import db.quittances_presentation as presentation
    monkeypatch.setattr(presentation, 'reglage_quittance_qr', lambda id_societe: True)
    pris = []

    def faux(donnees, cle, base_url):
        pris.append(dict(donnees))
        return 'QR'
    monkeypatch.setattr(pdf_service, 'generer_qr_authenticite', faux)
    return pris

@pytest.fixture
def moteur_pdf(monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    prises = []
    reel = pdf_service.html_vers_pdf
    moteur = pdf_service.get_pdf_engine()

    def espion(html):
        prises.append(html)
        return reel(html) if moteur else b'%PDF-1.4\n% CA11'
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: moteur or 'fake')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', espion)
    return prises

def _pdf(client, prises, url):
    """Documentation retirée de la version publique."""
    avant = len(prises)
    r = client.get(url)
    assert r.status_code == 200 and r.mimetype == 'application/pdf', (url, r.status_code)
    assert len(prises) == avant + 1
    return _texte(prises[-1])

def _page(client, url):
    r = client.get(url)
    assert r.status_code == 200, (url, r.status_code)
    return _texte(r.get_data(as_text=True))

def _ligne_de(html, motif):
    """Documentation retirée de la version publique."""
    for tr in re.findall(r"<tr.*?</tr>", html, re.S):
        if motif in tr:
            return _texte(tr)
    raise AssertionError(f"aucune ligne ne contient {motif}")

URL_T1 = f'/quittances/trimestrielle/{LOC}?annee=2026&trimestre=1'
URL_T1_PDF = f'/quittances/trimestrielle/{LOC}/pdf?annee=2026&trimestre=1'
URL_AN = f'/quittances/annuelle/{LOC}?annee=2026'
URL_AN_PDF = f'/quittances/annuelle/{LOC}/pdf?annee=2026'

@pytest.fixture(params=['apercu', 'pdf'])
def doc(request, app_test, moteur_pdf):
    """Documentation retirée de la version publique."""
    def lire(rang):
        if request.param == 'pdf':
            return _pdf(app_test, moteur_pdf, f'/quittances/{_tx(rang)}/pdf')
        return _page(app_test, f'/quittances/{_tx(rang)}')
    return lire

def _perimer_cache(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE flux_financiers SET report_mois_precedent = COALESCE(report_mois_precedent, 0) + 777, "
                 "total_appele = COALESCE(total_appele, 0) + 777, solde_comptable = COALESCE(solde_comptable, 0) + 777 "
                 "WHERE archive = 0")
    conn.commit()
    conn.close()

@pytest.fixture
def s_rep(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test, ouverture=10000)
    _generer(3)
    for rang in (1, 2, 3):
        _payer(rang, P)

    return db_test

@pytest.fixture
def s_inv(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(3)
    _payer(3, 150000)
    _payer(1, 30000)
    _perimer_cache(db_test)
    return db_test

@pytest.fixture
def s_post(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(4)
    _payer(1, P)
    _payer(2, P)
    _payer(4, 2 * P)
    _perimer_cache(db_test)
    return db_test

def test_p11_n3_pool_contre_chronologie_pure_et_document_de_m1():
    """Documentation retirée de la version publique."""
    v = _quatre([10000, -30000, 50000, 0])
    assert _col(v, 'impute') == [60000, 0, 0, 0]
    assert _col(v, 'reste_loyer') == [4631, P, P, P]
    assert _col(v, 'remboursement_ne') == [0, 30000, 0, 0]
    assert _col(v, 'reste_remboursement') == [0, 30000, 0, 0]
    doc = document_du_mois(v, 'Q-2026-01-L')
    assert (doc['code'], doc['paye'], doc['reste_loyer']) == ('recu_partiel', 60000, 4631)
    assert doc['paye'] != 30000 and doc['reste_loyer'] != 34631

def test_p12_n3_le_remboursement_consomme_d_abord_le_credit_courant():
    """Documentation retirée de la version publique."""
    v = ventiler_paiements([_f(M1, 100000), _f(M2, -50000), _f(M3, 0)], 0)
    assert _col(v, 'impute')[:2] == [P, 0]
    assert _col(v, 'reste_loyer')[:2] == [0, P]
    assert _col(v, 'remboursement_ne') == [0, 14631, 0]
    assert _col(v, 'reste_remboursement') == [0, 14631, 0]
    assert document_du_mois(v, 'Q-2026-01-L')['code'] == 'quittance'
    assert v.mois[1].reste_loyer + v.mois[1].reste_remboursement == 79262
    assert v.mois[1].reste_remboursement != 50000 and v.mois[1].reste_loyer != 29262

def test_p13_n3_le_titre_lit_le_reste_de_loyer_pas_le_reste_total(db_test, app_test, doc, request):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(3)
    _payer(1, 100000)
    _payer(3, 74631)
    _sql(db_test, "UPDATE flux_financiers SET total_encaisse_reel = -50000, date_encaissement = '2026-02-20' "
                  "WHERE id_transaction = ?", (_tx(2),))
    v = ventiler_chaine_locataire(LOC)
    m2 = v.mois[1]
    assert (m2.reste_loyer, m2.remboursement_ne, m2.reste_remboursement) == (0, 14631, 4631)
    document = document_du_mois(v, _tx(2))
    assert document['code'] == 'quittance' and document['reste_remboursement'] == 4631
    page = doc(2)
    if _est_pdf(request):

        assert 'Quittance de loyer de février 2026' in page and 'Reçu de paiement partiel' not in page
        assert 'Remboursement du 20/02/2026 non couvert : 46,31 € restant dû (hors loyer et charges)' in page
        assert _bilan(page)[3] == '−500,00 €' and 'Versements enregistrés' not in page
    else:
        assert 'QUITTANCE DE LOYER' in page and 'REÇU DE PAIEMENT PARTIEL' not in page
        assert 'Remboursement du 20/02/2026 non couvert : 46,31 € restant dû (hors loyer et charges)' in page
        assert 'Remboursement enregistré sur ce mois : 500,00 €' in page and 'Versements enregistrés' not in page

def test_document_du_mois_codes_et_flux_absent():
    """Documentation retirée de la version publique."""

    v = _quatre([0, P, 30000, 0])
    assert [document_du_mois(v, f'Q-{m}-L')['code'] for m in MOIS] == ['quittance', 'recu_partiel', 'aucun', 'aucun']
    v2 = _quatre([30000, 0, 0, 0])
    assert document_du_mois(v2, 'Q-2026-01-L')['code'] == 'recu_partiel'
    assert document_du_mois(v2, 'Q-2026-02-L')['code'] == 'aucun'
    assert document_du_mois(v2, 'Q-INCONNU') is None
    assert document_vide()['code'] == 'aucun' and document_vide(v2)['solde_compte'] == v2.solde_net

def test_document_du_mois_statut_et_solde_de_compte():
    """Documentation retirée de la version publique."""

    assert document_du_mois(_quatre([P, 0, 0, 0]), 'Q-2026-01-L')['statut'] == 'Soldé'
    credit = ventiler_paiements([_f(M1, 3 * P)], 0)
    assert document_du_mois(credit, 'Q-2026-01-L')['statut'] == 'Trop-perçu'
    assert document_du_mois(credit, 'Q-2026-01-L')['solde_compte'] == -2 * P
    exact = ventiler_paiements([_f(M1, P)], 0)
    assert document_du_mois(exact, 'Q-2026-01-L')['statut'] == 'Soldé'
    partiel = ventiler_paiements([_f(M1, 30000)], 0)
    assert document_du_mois(partiel, 'Q-2026-01-L')['statut'] == 'Partiel'
    assert document_du_mois(ventiler_paiements([_f(M1, 0)], 0), 'Q-2026-01-L')['statut'] == 'En attente'

def test_document_de_periode_listes_de_mois_et_totaux():
    """Documentation retirée de la version publique."""
    flux = [_f(M1, 30000), _f(M3, 0)]
    v = ventiler_paiements(flux, 0)
    doc = document_de_periode(v, [M1, M2, M3], mois_entree='2026-02')
    assert [m.mois for m in doc['lignes']] == [M1, M3]
    assert doc['mois_avec_flux'] == [M1, M3] and doc['mois_sans_loyer'] == [M2]
    assert doc['mois_cites'] == [M1] and doc['mois_sans_paiement'] == [M3]
    assert (doc['appele'], doc['paye'], doc['reste_loyer'], doc['encaisse_rattache']) == (2 * P, 30000, 2 * P - 30000, 30000)
    assert doc['code'] == 'recu_partiel' and doc['libelle'] == 'Reçu de paiements partiels'
    sans_entree = document_de_periode(v, [M1, M2, M3], mois_entree='2026-03')
    assert sans_entree['mois_sans_loyer'] == []
    assert document_de_periode(v, [M2], mois_entree=None)['code'] == 'aucun'

def test_p1_total_appele_groupe_est_la_somme_des_appels_propres(s_rep):
    """Documentation retirée de la version publique."""
    from db.loyers import get_quittance_trimestrielle
    cache = _lire(s_rep, "SELECT SUM(total_appele) FROM flux_financiers WHERE id_locataire = ?", (LOC,))[0]
    assert cache == 223893
    _, data = get_quittance_trimestrielle(LOC, 2026, 1)
    assert data['total']['appele'] == 193893
    assert data['total']['loyer_hc'] + data['total']['charges'] == 193893
    assert data['total']['appele'] != cache

    assert [l.appele_propre for l in data['lignes']] == [P, P, P]

def test_p1_temoin_sans_ouverture_a_et_b_coincident(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.loyers import get_quittance_trimestrielle
    _seed(db_test)
    for rang in (1, 2, 3):
        generer_flux_mensuels(MOIS[rang - 1])
        _payer(rang, P)
    cache = _lire(db_test, "SELECT SUM(total_appele) FROM flux_financiers WHERE id_locataire = ?", (LOC,))[0]
    _, data = get_quittance_trimestrielle(LOC, 2026, 1)
    assert cache == data['total']['appele'] == 193893

def test_p1_p8_ecran_trimestriel_montre_et_encode_les_appels_propres(s_rep, app_test, qr):
    """Documentation retirée de la version publique."""
    page = _page(app_test, URL_T1)
    assert _bilan(page, 'Trimestre') == ['100,00 €', '1 938,93 €', '2 038,93 €', '1 938,93 €', '100,00 €']
    assert '2 238,93' not in page
    assert qr[-1]['montant_appele'] == 1938.93 and qr[-1]['montant_encaisse'] == 1938.93

def test_p8_qr_annuelle_ecran_et_pdf(s_rep, app_test, qr, moteur_pdf):
    """Documentation retirée de la version publique."""
    _page(app_test, URL_AN)
    ecran = dict(qr[-1])
    _pdf(app_test, moteur_pdf, URL_AN_PDF)
    pdf = dict(qr[-1])
    for donnees in (ecran, pdf):
        assert donnees['montant_appele'] == 1938.93 and donnees['montant_encaisse'] == 1938.93

def test_p8_qr_individuel_apercu_et_pdf_sur_s_inv(s_inv, app_test, qr, moteur_pdf):
    """Documentation retirée de la version publique."""
    for rang, appele, paye, type_document in ((1, 646.31, 646.31, 'quittance'), (3, 646.31, 507.38, 'recu_partiel')):
        _page(app_test, f'/quittances/{_tx(rang)}')
        apercu = dict(qr[-1])
        _pdf(app_test, moteur_pdf, f'/quittances/{_tx(rang)}/pdf')
        pdf = dict(qr[-1])
        for donnees in (apercu, pdf):
            assert donnees['montant_encaisse'] == paye and donnees['montant_appele'] == appele
            assert donnees['type'] == type_document

def test_p2_mois_archive_exclu_des_lignes_et_des_totaux(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.loyers import get_quittance_trimestrielle
    _seed(db_test)
    _generer(3)
    _payer(1, P)
    _payer(3, P)
    r = app_test.post(f'/flux/{_tx(2)}/supprimer')
    assert r.status_code in (302, 303)
    assert _lire(db_test, "SELECT archive FROM flux_financiers WHERE id_transaction = ?", (_tx(2),))[0] == 1
    _, data = get_quittance_trimestrielle(LOC, 2026, 1)
    assert [l.mois for l in data['lignes']] == [M1, M3]
    assert data['total']['appele'] == 2 * P and data['total']['nb_mois'] == 2
    assert data['mois_avec_flux'] == ['Janvier 2026', 'Mars 2026']
    assert data['mois_sans_loyer'] == ['Février 2026']

    r = app_test.get(URL_T1)
    assert r.status_code == 302 and '/quittances' in r.headers['Location']
    with app_test.session_transaction() as session:
        messages = ' '.join(str(m) for _, m in session.pop('_flashes', []))
    assert 'Aucun document pour ce trimestre : aucun loyer pour février 2026.' in messages
    page = _page(app_test, URL_AN)
    assert '1 292,62 €' in page and '1 938,93' not in page
    assert 'Ce document ne porte pas sur : février 2026' in page

def test_flux_archive_a_un_document_aucun_jamais_none(db_test, app_test):
    """Documentation retirée de la version publique."""
    from database import get_transaction
    from db.loyers import get_document_paiement_flux
    _seed(db_test)
    _generer(2)
    _payer(1, P)
    app_test.post(f'/flux/{_tx(2)}/supprimer')
    archive = get_transaction(_tx(2))
    assert archive['archive'] == 1
    assert document_du_mois(ventiler_chaine_locataire(LOC), _tx(2)) is None
    assert get_document_paiement_flux(archive)['code'] == 'aucun'
    assert app_test.get(f'/quittances/{_tx(2)}').status_code == 404
    assert app_test.get(f'/quittances/{_tx(2)}/pdf').status_code == 404

def test_p3_titre_individuel_lu_sur_la_ventilation(s_inv, app_test, doc, request):
    """Documentation retirée de la version publique."""
    assert _lire(s_inv, "SELECT statut_paiement FROM flux_financiers WHERE id_transaction = ?", (_tx(1),))[0] == 'Partiel'
    m1 = doc(1)
    m3 = doc(3)
    if _est_pdf(request):

        assert 'Quittance de loyer de janvier 2026' in m1 and 'Reçu de paiement partiel' not in m1
        assert 'Reçu de paiement partiel de mars 2026' in m3 and 'Quittance de loyer' not in m3
    else:
        assert 'QUITTANCE DE LOYER' in m1 and 'REÇU DE PAIEMENT PARTIEL' not in m1
        assert 'REÇU DE PAIEMENT PARTIEL' in m3 and 'QUITTANCE DE LOYER' not in m3

def test_p4_payé_individuel_est_la_part_imputee(s_inv, app_test, doc, request):
    """Documentation retirée de la version publique."""
    m1 = doc(1)
    m3 = doc(3)
    if _est_pdf(request):
        assert _bilan(m1)[1] == '646,31 €' and _bilan(m1)[3] == '646,31 €' and _bilan(m1)[4] == '0,00 €'
        assert _bilan(m3) == ['992,62 €', '646,31 €', '1 638,93 €', '1 500,00 €', '138,93 €']
        assert _bilan(m1)[3] != '300,00 €' and _bilan(m3)[3] != '507,38 €'
    else:
        assert 'Somme reçue 646,31 €' in m1 and 'Somme reçue 300,00 €' not in m1
        assert 'Somme reçue 507,38 €' in m3 and 'Somme reçue 1 500,00 €' not in m3

    assert ("Versements enregistrés sur ce mois : 300,00 €, complétés par 346,31 € de versements d'autres mois "
            "(art. 1342-10 du Code civil).") in m1
    assert ("Versements enregistrés sur ce mois : 1 500,00 €, dont 992,62 € affectés à des dettes plus anciennes ou au "
            "crédit de votre compte (art. 1342-10 du Code civil).") in m3

    m2 = doc(2)
    assert "Payé par des versements d'autres mois (art. 1342-10 du Code civil)." in m2
    assert 'Versements enregistrés sur ce mois' not in m2
    assert '0,00 € imputés' not in m1 and '0,00 € imputés' not in m3

def test_p5_reste_individuel_est_le_reste_ventile(s_inv, app_test, doc, request):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(s_inv)
    conn.execute("UPDATE flux_financiers SET solde_comptable = 43893, report_mois_precedent = 129262, "
                 "total_appele = 193893 WHERE id_transaction = ?", (_tx(3),))
    conn.commit()
    conn.close()
    cache = _lire(s_inv, "SELECT solde_comptable FROM flux_financiers WHERE id_transaction = ?", (_tx(3),))[0]
    assert cache == 43893
    m3 = doc(3)
    if _est_pdf(request):

        assert _bilan(m3)[4] == '138,93 €' and '438,93' not in m3
    else:
        assert 'Reste dû sur ce mois 138,93 €' in m3 and '438,93' not in m3

def test_p7_ligne_de_compte_est_le_solde_net_a_la_date(s_inv, app_test, doc, request):
    """Documentation retirée de la version publique."""
    m1 = doc(1)
    if _est_pdf(request):
        assert _bilan(m1)[1] == '646,31 €' and _bilan(m1)[3] == '646,31 €' and _bilan(m1)[4] == '0,00 €'
        assert 'Solde de votre compte' not in m1 and '138,93 €' not in m1
        return
    assert re.search(r'Solde de votre compte au \d\d/\d\d/\d{4} 138,93 € restant dû', m1), m1

    assert not re.search(r'Solde de votre compte au \d\d/\d\d/\d{4} 346,31', m1)

def test_p7_ligne_de_compte_absente_si_le_solde_est_nul(db_test, app_test, doc, request):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(2)
    _payer(1, P)
    _payer(2, P)
    page = doc(1)
    if _est_pdf(request):
        assert 'Solde de votre compte' not in page and 'Quittance de loyer de janvier 2026' in page
        assert _bilan(page)[1] == '646,31 €' and _bilan(page)[3] == '646,31 €' and _bilan(page)[4] == '0,00 €'
        _payer(2, 10000)
        page2 = doc(1)
        assert _bilan(page2)[3] == '646,31 €' and _bilan(page2)[4] == '0,00 €'
        assert '100,00 €' not in page2 and 'en votre faveur' not in page2
        return
    assert 'Solde de votre compte' not in page and 'QUITTANCE DE LOYER' in page
    _payer(2, 10000)
    page2 = doc(1)
    assert re.search(r'Solde de votre compte au \d\d/\d\d/\d{4} 100,00 € en votre faveur', page2), page2

def test_p6_groupe_et_paiement_posterieur(s_post, app_test, moteur_pdf, doc, request):
    """Documentation retirée de la version publique."""
    borne = document_de_periode(ventiler_chaine_locataire(LOC, jusqu_au_mois=M3), [M1, M2, M3])
    assert borne['code'] == 'recu_partiel' and borne['mois_sans_paiement'] == [M3]
    page = _page(app_test, URL_T1)
    texte_pdf = _pdf(app_test, moteur_pdf, URL_T1_PDF)
    for t in (page, texte_pdf):

        assert TITRES_T1_V4G['quittance'] in t
        assert 'Reçu de paiement partiel' not in t and 'Aucun paiement reçu pour' not in t
    m3 = doc(3)
    if _est_pdf(request):
        assert 'Quittance de loyer de mars 2026' in m3
        assert _bilan(m3) == ['0,00 €', '646,31 €', '646,31 €', '646,31 €', '0,00 €']
        return
    assert 'QUITTANCE DE LOYER' in m3 and 'Somme reçue 646,31 €' in m3

def test_groupes_ligne_de_compte_sur_s_inv_ecran_et_pdf(s_inv, app_test, moteur_pdf):
    """Documentation retirée de la version publique."""

    attendu_t = ['0,00 €', '1 938,93 €', '1 938,93 €', '1 800,00 €', '138,93 €']
    for texte in (_page(app_test, URL_T1), _pdf(app_test, moteur_pdf, URL_T1_PDF)):
        assert _bilan(texte, 'Trimestre') == attendu_t and 'Solde de votre compte' not in texte
    assert re.search(r'Solde de votre compte au \d\d/\d\d/\d{4} : 138,93 € restant dû', _page(app_test, URL_AN)), URL_AN
    assert re.search(r'Solde de votre compte au \d\d/\d\d/\d{4} : 138,93 € restant dû', _pdf(app_test, moteur_pdf, URL_AN_PDF)), URL_AN_PDF
    for url in (URL_T1, URL_AN):
        page = _page(app_test, url)
        assert 'Report antérieur' not in page and 'Solde</th>' not in page

def test_groupes_ligne_de_restitution_non_couverte_ecran_et_pdf(db_test, app_test, moteur_pdf):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(3)
    _payer(1, 100000)
    _payer(3, 74631)
    _sql(db_test, "UPDATE flux_financiers SET total_encaisse_reel = -50000, date_encaissement = '2026-02-20' "
                  "WHERE id_transaction = ?", (_tx(2),))
    attendu = 'Remboursement du 20/02/2026 non couvert : 46,31 € restant dû (hors loyer et charges)'
    for url in (URL_T1, URL_AN):
        assert attendu in _page(app_test, url), url
    for url in (URL_T1_PDF, URL_AN_PDF):
        assert attendu in _pdf(app_test, moteur_pdf, url), url

def test_p7b_ouverture_payee_d_abord(db_test, app_test, doc, request):
    """Documentation retirée de la version publique."""
    _seed(db_test, ouverture=30000)
    _generer(3)
    for rang in (1, 2, 3):
        _payer(rang, P)
    v = ventiler_chaine_locataire(LOC)
    assert _col(v, 'reste_loyer') == [0, 0, 30000] and v.reste_ouverture == 0
    page = _page(app_test, URL_T1)
    assert TITRES_T1_V4G['recu_partiel'] in page and 'Quittance de loyer' not in page
    if _est_pdf(request):

        assert 'Quittance de loyer de janvier 2026' in doc(1)
        assert 'Quittance de loyer de février 2026' in doc(2)
        m3 = doc(3)
        assert 'Reçu de paiement partiel de mars 2026' in m3 and _bilan(m3)[4] == '300,00 €'
    else:
        assert 'QUITTANCE DE LOYER' in doc(1)
        assert 'QUITTANCE DE LOYER' in doc(2)
        m3 = doc(3)
        assert 'REÇU DE PAIEMENT PARTIEL' in m3 and 'Reste dû sur ce mois 300,00 €' in m3

def test_p10_le_credit_vient_du_compte_pas_du_mois(db_test, app_test, doc, request):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(3)
    _payer(1, 100000)
    _payer(3, P)
    v = ventiler_chaine_locataire(LOC)
    assert v.credit == 0 and v.solde_net == 29262
    m1 = doc(1)
    if _est_pdf(request):
        assert _bilan(m1)[1:] == ['646,31 €', '646,31 €', '1 000,00 €', '−353,69 €']
        assert '292,62 € restant dû' not in m1
        assert 'en votre faveur' not in m1 and 'Trop-perçu' not in m1
        m2 = doc(2)
        assert 'Quittance de loyer de février 2026' in m2
        assert _bilan(m2)[1:] == ['646,31 €', '292,62 €', '292,62 €', '0,00 €']
        m3 = doc(3)
        assert 'Reçu de paiement partiel de mars 2026' in m3
        assert _bilan(m3) == ['292,62 €', '646,31 €', '938,93 €', '646,31 €', '292,62 €']
        return
    assert 'en votre faveur' not in m1 and 'Trop-perçu' not in m1
    assert 'restant dû' in m1 and '292,62 € restant dû' in m1
    m2 = doc(2)
    assert 'QUITTANCE DE LOYER' in m2 and 'Somme reçue 646,31 €' in m2
    m3 = doc(3)
    assert 'REÇU DE PAIEMENT PARTIEL' in m3 and 'Reste dû sur ce mois 292,62 €' in m3

def test_r7_a_versement_qui_solde_l_ouverture_donne_un_recu_de_versement(db_test, app_test, doc, smtp, request):
    """Documentation retirée de la version publique."""
    _seed(db_test, ouverture=30000)
    _generer(1)
    _payer(1, 30000)
    v = ventiler_chaine_locataire(LOC)
    assert _col(v, 'impute_ouverture') == [30000] and v.reste_ouverture == 0
    document = document_du_mois(v, _tx(1))
    assert (document['code'], document['paye'], document['impute_ouverture']) == ('recu_versement', 0, 30000)
    assert document['est_quittance'] is False and document['statut'] == 'Partiel'
    page = doc(1)
    if _est_pdf(request):

        assert 'Reçu de paiement partiel de janvier 2026' in page and 'Quittance de loyer' not in page and 'AUCUN DOCUMENT' not in page
        assert re.search(r"Versement reçu(?: le \d\d/\d\d/\d{4})?, imputé sur l'arriéré antérieur : 300,00 €", page)
        assert _bilan(page)[3] == '300,00 €'
    else:
        assert 'REÇU DE VERSEMENT' in page and 'QUITTANCE DE LOYER' not in page and 'AUCUN DOCUMENT' not in page
        assert "Versement imputé sur l'arriéré antérieur : 300,00 €" in page

def test_r7_a_les_autres_points_d_entree_proposent_le_recu_de_versement(db_test, app_test, moteur_pdf, smtp):
    """Documentation retirée de la version publique."""
    from database import get_transaction
    from db.loyers import get_quittances_envoi_mois, get_quittances_unifiees
    from helpers import controler_garde_fous_quittance_auto
    _seed(db_test, ouverture=30000)
    _generer(1)
    _borner(db_test)
    _payer(1, 30000)
    for url in (URL_T1, URL_AN):
        page = _page(app_test, url)
        if _est_trim(url):
            assert TITRES_T1_V4G['recu_versement'] in page and ARRIERE_T_V4G + '300,00 €' in page, url
        else:
            assert 'REÇU DE VERSEMENT' in page and "Versement imputé sur l'arriéré antérieur : 300,00 €" in page, url
    for url in (URL_T1_PDF, URL_AN_PDF):
        texte = _pdf(app_test, moteur_pdf, url)
        if _est_trim(url):
            assert TITRES_T1_V4G['recu_versement'] in texte and ARRIERE_T_V4G + '300,00 €' in texte, url
        else:
            assert 'REÇU DE VERSEMENT' in texte and "Versement imputé sur l'arriéré antérieur : 300,00 €" in texte, url

    texte = _pdf(app_test, moteur_pdf, f'/quittances/{_tx(1)}/pdf')
    assert 'Reçu de paiement partiel de janvier 2026' in texte
    assert re.search(r"Versement reçu(?: le \d\d/\d\d/\d{4})?, imputé sur l'arriéré antérieur : 300,00 €", texte)
    entrees = {q['id_ref']: q for q in get_quittances_unifiees(id_societe='soc_ca11')}
    assert _tx(1) in entrees
    assert entrees[_tx(1)]['type_document_paiement'] == 'recu_versement'
    envoi_mois = get_quittances_envoi_mois(M1)
    assert [l['id_transaction'] for l in envoi_mois] == [_tx(1)]
    assert envoi_mois[0]['document_paiement']['code'] == 'recu_versement'
    r = app_test.get(f'/quittances/a-la-demande?id_locataire={LOC}&type_periode=mensuelle&mois={M1}')
    assert r.status_code == 302 and r.headers['Location'].endswith(f'/quittances/{_tx(1)}')
    assert _tx(1) in app_test.get(f'/quittances/envoyer-mois?mois={M1}').get_data(as_text=True)
    assert app_test.get(f'/quittances/{_tx(1)}/envoyer').status_code == 200
    assert app_test.post(f'/quittances/{_tx(1)}/envoyer').status_code == 302
    assert len(smtp) == 1 and 'versement' in smtp[0][1].lower()
    assert "Versement imputé sur l'arriéré antérieur : 300,00 €" in smtp[0][2]
    refus = controler_garde_fous_quittance_auto(get_transaction(_tx(1)))
    assert refus['ok'] is False

def test_r7_b_versement_qui_depasse_l_ouverture_donne_un_recu_partiel(db_test, app_test, doc, request):
    """Documentation retirée de la version publique."""
    _seed(db_test, ouverture=30000)
    _generer(1)
    _payer(1, P)
    document = document_du_mois(ventiler_chaine_locataire(LOC), _tx(1))
    assert (document['code'], document['paye'], document['reste_loyer'], document['impute_ouverture']) == (
        'recu_partiel', 34631, 30000, 30000)
    page = doc(1)

    if _est_pdf(request):

        assert 'Reçu de paiement partiel de janvier 2026' in page and _bilan(page)[3] == '646,31 €'
        assert re.search(r"Versement reçu(?: le \d\d/\d\d/\d{4})?, imputé sur l'arriéré antérieur : 300,00 €", page)
    else:
        assert 'REÇU DE PAIEMENT PARTIEL' in page and 'Somme reçue 646,31 €' in page
        assert "Versement imputé sur l'arriéré antérieur : 300,00 €" in page

def test_r7_c_temoin_encaisse_positif_sans_ouverture_reste_aucun(db_test, app_test, moteur_pdf, smtp):
    """Documentation retirée de la version publique."""
    from db.loyers import get_quittances_envoi_mois
    _seed(db_test)
    _generer(2)
    _payer(2, P)
    v = ventiler_chaine_locataire(LOC)
    assert _col(v, 'impute_ouverture') == [0, 0] and v.mois[1].encaisse_rattache == P > 0
    assert document_du_mois(v, _tx(1))['code'] == 'quittance'
    assert document_du_mois(v, _tx(2))['code'] == 'aucun'
    assert 'QUITTANCE DE LOYER' in _page(app_test, f'/quittances/{_tx(1)}')
    assert 'AUCUN DOCUMENT A EMETTRE' in _page(app_test, f'/quittances/{_tx(2)}')
    assert app_test.get(f'/quittances/{_tx(2)}/pdf').status_code == 404
    assert moteur_pdf == []
    assert app_test.get(f'/quittances/{_tx(2)}/envoyer').status_code == 302
    assert [l['id_transaction'] for l in get_quittances_envoi_mois(M2)] == []

def test_p9_envoi_du_mois_selectionne_par_la_ventilation_pas_par_le_statut(s_inv, app_test):
    """Documentation retirée de la version publique."""
    from db.loyers import get_quittances_envoi_mois
    lignes = {l['id_transaction']: l for l in get_quittances_envoi_mois(M1)}
    assert set(lignes) == {_tx(1)}
    assert lignes[_tx(1)]['document_paiement']['code'] == 'quittance'
    brut = app_test.get(f'/quittances/envoyer-mois?mois={M1}').get_data(as_text=True)
    ligne = _ligne_de(brut, _tx(1))
    assert 'Quittance' in ligne and 'Reçu de paiement partiel' not in ligne and '646,31 €' in ligne

def test_p9b_un_mois_paye_par_un_paiement_posterieur_est_propose_malgre_son_statut_stocke(s_post, app_test):
    """Documentation retirée de la version publique."""
    from db.loyers import get_quittances_envoi_mois
    stocke = _lire(s_post, "SELECT statut_paiement, total_encaisse_reel FROM flux_financiers WHERE id_transaction = ?",
                   (_tx(3),))
    assert stocke[0] not in ('Soldé', 'Partiel', 'Trop-perçu') and stocke[1] == 0
    lignes = {l['id_transaction']: l for l in get_quittances_envoi_mois(M3)}
    assert _tx(3) in lignes and lignes[_tx(3)]['document_paiement']['code'] == 'quittance'
    assert _tx(3) in app_test.get(f'/quittances/envoyer-mois?mois={M3}').get_data(as_text=True)

def test_liste_des_quittances_titre_et_montants_de_la_ventilation(s_inv, app_test):
    """Documentation retirée de la version publique."""
    from db.loyers import get_quittances_unifiees
    entrees = {q['id_ref']: q for q in get_quittances_unifiees(id_societe='soc_ca11')}
    assert set(entrees) == {_tx(1), _tx(2), _tx(3)}
    assert (entrees[_tx(1)]['type_document_paiement'], entrees[_tx(1)]['statut_affiche']) == ('quittance', 'Soldé')
    assert (entrees[_tx(3)]['type_document_paiement'], entrees[_tx(3)]['statut_affiche']) == ('recu_partiel', 'Partiel')
    assert entrees[_tx(1)]['encaisse_affiche'] == P and entrees[_tx(3)]['encaisse_affiche'] == 50738
    brut = app_test.get('/quittances').get_data(as_text=True)
    assert 'Soldé' in _ligne_de(brut, _tx(1)) and '646,31 €' in _ligne_de(brut, _tx(1))
    assert '507,38 €' in _ligne_de(brut, _tx(3))

def test_a_la_demande_propose_le_flux_que_la_ventilation_solde(s_post, app_test):
    """Documentation retirée de la version publique."""
    r = app_test.get(f'/quittances/a-la-demande?id_locataire={LOC}&type_periode=mensuelle&mois={M3}')
    assert r.status_code == 302 and r.headers['Location'].endswith(f'/quittances/{_tx(3)}')
    r2 = app_test.get(f'/quittances/a-la-demande?id_locataire={LOC}&type_periode=mensuelle&mois=2026-09')
    assert r2.status_code == 302 and '/quittances/Q-' not in r2.headers['Location']

@pytest.fixture
def smtp(monkeypatch):
    """Documentation retirée de la version publique."""
    import smtplib
    from database import set_parametre
    set_parametre('smtp_host', 'smtp.example.test')
    set_parametre('smtp_user', 'bailleur@example.test')
    set_parametre('envoi_courriels_actif', '1')
    envoyes = []

    class Faux:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *e):
            return False

        def starttls(self):
            pass

        def login(self, *a):
            pass

        def sendmail(self, expediteur, destinataires, message):
            msg = email.message_from_string(message)
            corps = msg.get_payload(0).get_payload(decode=True).decode('utf-8')
            corps = corps.replace('\xa0', ' ').replace('\u202f', ' ')
            envoyes.append((destinataires, msg['Subject'], corps))
    monkeypatch.setattr(smtplib, 'SMTP', Faux)
    return envoyes

def test_courriel_individuel_dit_les_chiffres_de_la_ventilation(s_inv, app_test, smtp):
    """Documentation retirée de la version publique."""
    r = app_test.post(f'/quittances/{_tx(1)}/envoyer')
    assert r.status_code == 302 and len(smtp) == 1
    destinataires, sujet, corps = smtp[0]
    assert 'quittance' in sujet.lower() and 'recu' not in sujet.lower()
    assert 'Total TTC : 646,31 €' in corps and 'Montant payé : 646,31 €' in corps
    assert ("Versements enregistrés sur ce mois : 300,00 €, complétés par 346,31 € de versements d'autres mois "
            "(art. 1342-10 du Code civil)") in corps
    assert re.search(r'Solde de votre compte au \d\d/\d\d/\d{4} : 138,93 € restant dû', corps)
    assert '138.93' not in corps and '646.31' not in corps
    apercu = _page(app_test, f'/quittances/{_tx(1)}/envoyer')
    assert 'Montant payé : 646,31 €' in apercu
    assert re.search(r'Solde de votre compte au \d\d/\d\d/\d{4} : 138,93 € restant dû', apercu)
    assert 'Montant appelé 646,31 €' in apercu

def test_courriel_envoi_du_mois_utilise_le_document_de_la_ventilation(s_post, app_test, smtp):
    """Documentation retirée de la version publique."""
    r = app_test.post('/quittances/envoyer-mois', data={'mois': M3, 'ids': [_tx(3)]})
    assert r.status_code == 200 and len(smtp) == 1
    assert 'quittance' in smtp[0][1].lower() and 'Montant payé : 646,31 €' in smtp[0][2]

def test_garde_fou_automatique_lit_la_ventilation(s_inv, smtp):
    """Documentation retirée de la version publique."""
    from database import get_transaction
    from helpers import controler_garde_fous_quittance_auto
    assert controler_garde_fous_quittance_auto(get_transaction(_tx(1)))['ok'] is True
    refus = controler_garde_fous_quittance_auto(get_transaction(_tx(3)))
    assert refus['ok'] is False and 'partiel' in refus['raison'].lower()

def _points_d_entree():
    """Documentation retirée de la version publique."""
    m3 = _tx(3)
    individuel = ('Total appelé 646,31 €', 'Somme reçue 507,38 €', '!Total appelé 1 938,93 €', '!Somme reçue 1 500,00 €', '!438,93')
    groupe = ('RE:TOTAL {} .*1 938,93 €', '!2 238,93')
    groupe_t = ('Solde antérieur Trimestre Total Réglé Net à payer 0,00 € 1 938,93 € 1 938,93 € 1 800,00 € 138,93 €', '!2 238,93')
    return [
        ('quittance_apercu', 'GET', f'/quittances/{m3}', individuel),

        ('quittance_pdf', 'GET', f'/quittances/{m3}/pdf',
         ('Solde antérieur Mois Total Réglé Net à payer 992,62 € 646,31 € 1 638,93 € 1 500,00 € 138,93 €',
          '!507,38', '!Somme reçue', '!1 938,93 €', '!438,93')),

        ('quittance_trimestrielle', 'GET', URL_T1, groupe_t),
        ('quittance_trimestrielle_pdf', 'GET', URL_T1_PDF, groupe_t),
        ('quittance_annuelle', 'GET', URL_AN, tuple(g.format('Année 2026') for g in groupe)),
        ('quittance_annuelle_pdf', 'GET', URL_AN_PDF, tuple(g.format('Année 2026') for g in groupe)),
        ('quittance_envoyer', 'GET', f'/quittances/{m3}/envoyer',
         ('Montant appelé 646,31 €', 'Montant payé : 507,38 €', 'RE:Solde de votre compte au \\d\\d/\\d\\d/\\d{4} : 138,93 € restant dû',
          'Total : 646,31 €', '!Total : 1 938,93',
          '!1 938,93')),
        ('quittance_envoyer', 'POST', f'/quittances/{m3}/envoyer',
         ('Total TTC : 646,31 €', 'Montant payé : 507,38 €', 'Reste dû sur ce mois (loyer et charges) : 138,93 €',
          '!Total TTC : 1 938,93', '!Montant payé : 1 500,00')),
        ('quittances_envoyer_mois', 'GET', f'/quittances/envoyer-mois?mois={M3}',
         ('507,38 €', '646,31 €', '!1 500,00 €', '!1 938,93 €')),
        ('quittances_envoyer_mois', 'POST', '/quittances/envoyer-mois',
         ('Total TTC : 646,31 €', 'Montant payé : 507,38 €', '!Total TTC : 1 938,93', '!Montant payé : 1 500,00')),
        ('quittances_liste', 'GET', '/quittances', ('507,38 €', '!1 500,00 €', '!1 938,93 €')),
        ('quittance_a_la_demande', 'GET',
         f'/quittances/a-la-demande?id_locataire={LOC}&type_periode=mensuelle&mois={M3}', (f'/quittances/{m3}',)),
    ]

def test_chaque_route_de_quittance_est_enumeree():
    """Documentation retirée de la version publique."""
    import app as application
    regles = {r.endpoint.split('.')[-1] for r in application.app.url_map.iter_rules()
              if r.rule.startswith('/quittances') and {'GET', 'POST'} & r.methods}
    connues = {nom for nom, *_ in _points_d_entree()}
    hors_perimetre = {'quittance_importee_fichier', 'quittance_importee_supprimer', 'quittances_importees_liste',
                      'quittance_importee_ajouter', 'quittance_importee_telecharger'}
    manquantes = {r for r in regles if r not in connues and r not in hors_perimetre
                  and 'import' not in r and 'versement' not in r}
    assert not manquantes, f"routes de quittance sans test de point d'entrée : {sorted(manquantes)}"
    assert len(connues) == 10 and len(regles) >= 9

@pytest.mark.parametrize('nom, methode, url, marqueurs', _points_d_entree(),
                         ids=[f'{n}-{m}' for n, m, *_ in _points_d_entree()])
def test_point_d_entree_lit_la_ventilation_sur_s_inv(s_inv, app_test, moteur_pdf, smtp, nom, methode, url, marqueurs):
    """Documentation retirée de la version publique."""
    def verifier(texte):
        for marqueur in marqueurs:
            if marqueur.startswith('RE:'):
                assert re.search(marqueur[3:], texte), (marqueur, texte[:300])
            elif marqueur.startswith('!'):
                assert marqueur[1:] not in texte, marqueur
            else:
                assert marqueur in texte, (marqueur, texte[:300])
    if methode == 'POST':
        donnees = {'mois': M3, 'ids': [_tx(3)]} if nom == 'quittances_envoyer_mois' else {}
        r = app_test.post(url, data=donnees)
        assert r.status_code in (200, 302)
        assert len(smtp) == 1
        verifier(smtp[0][2])
        return
    if url.endswith('/pdf') or '/pdf?' in url:
        verifier(_pdf(app_test, moteur_pdf, url))
        return
    r = app_test.get(url)
    if nom == 'quittance_a_la_demande':
        assert r.status_code == 302 and r.headers['Location'].endswith(marqueurs[0])
        return
    assert r.status_code == 200
    verifier(_texte(r.get_data(as_text=True)))

def test_pdf_reel_individuel_et_groupe_porte_les_chiffres_de_la_ventilation(s_inv, app_test):
    """Documentation retirée de la version publique."""
    import pdf_service
    if not pdf_service.get_pdf_engine():
        pytest.skip("aucun moteur PDF installé")
    pypdf = pytest.importorskip('pypdf')

    def texte_pdf(url):
        r = app_test.get(url)
        assert r.status_code == 200 and r.data.startswith(b'%PDF')
        return _texte(' '.join(p.extract_text() or '' for p in pypdf.PdfReader(BytesIO(r.data)).pages))
    m3 = texte_pdf(f'/quittances/{_tx(3)}/pdf')
    assert 'Reçu de paiement partiel' in m3
    assert _bilan(m3) == ['992,62 €', '646,31 €', '1 638,93 €', '1 500,00 €', '138,93 €']
    assert '507,38' not in m3 and '438,93' not in m3
    t1 = texte_pdf(URL_T1_PDF)

    assert _bilan(t1, 'Trimestre') == ['0,00 €', '1 938,93 €', '1 938,93 €', '1 800,00 €', '138,93 €']

def test_une_ventilation_par_locataire_et_par_requete(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.loyers as loyers
    from datetime import date
    mois = date.today().strftime('%Y-%m')
    _seed(db_test)
    _seed(db_test, 'loc_ca11_b')
    generer_flux_mensuels(mois)
    for id_loc in (LOC, 'loc_ca11_b'):
        ajouter_paiement_detail(f'Q-{mois}-{id_loc}', f'{mois}-01', P, 'Virement', 'REF-CA11', '',
                                autoriser_trop_percu=True, autoriser_date_future=True)
    appels = []
    reel = loyers.ventiler_chaine_locataire

    def compteur(id_locataire, **kw):

        import sys
        if sys._getframe(1).f_code.co_name != 'get_echeances':
            appels.append(id_locataire)
        return reel(id_locataire, **kw)
    monkeypatch.setattr(loyers, 'ventiler_chaine_locataire', compteur)
    reponse = app_test.get('/quittances')
    assert reponse.status_code == 200
    assert f'Q-{mois}-{LOC}' in reponse.get_data(as_text=True)
    assert sorted(appels) == sorted([LOC, 'loc_ca11_b'])
    del appels[:]
    assert app_test.get(f'/quittances/Q-{mois}-{LOC}').status_code == 200
    assert appels == [LOC]

MOIS_TIRAGE = [f'2026-0{k}' for k in range(1, 7)]

def _tirage(hasard, tirage, negatifs=True):
    flux = []
    for rang in range(hasard.randint(0, 6)):
        encaisses = [0, 0, 30000, 64631, 150000, None]
        if negatifs:
            encaisses += [-5000, -30000, -70000]
        flux.append({'id_transaction': f'T{tirage}-{hasard.randint(0, 99):02d}-{rang}',
                     'mois_facturation': hasard.choice(MOIS_TIRAGE),
                     'loyer_hc_appele': hasard.choice([60000, 0, -5000, 12345, 64631, None]),
                     'charges_appelees': hasard.choice([0, 4631, None, -300]),
                     'total_encaisse_reel': hasard.choice(encaisses), 'taux_tva_pdm': None, 'tva_appelee': 0})
    ouverture = hasard.choice([0, 10000, -10000, 100000, -100000])
    return flux, ouverture

def test_invariants_sur_2500_tirages_avec_encaisses_negatifs():
    """Documentation retirée de la version publique."""
    hasard = random.Random(20261030)
    nb_negatifs = 0
    for tirage in range(2500):
        flux, ouverture = _tirage(hasard, tirage)
        nb_negatifs += any((r['total_encaisse_reel'] or 0) < 0 for r in flux)
        v = ventiler_paiements(flux, ouverture)
        assert v.reste_ouverture + sum(m.reste for m in v.mois) - v.credit == v.solde_net
        assert v.credit == max(0, -v.solde_net) and v.reste_ouverture >= 0
        for m in v.mois:
            assert m.reste == m.reste_loyer + m.reste_remboursement
            assert 0 <= m.reste_loyer <= max(0, m.appele_propre)
            assert m.impute + m.reste_loyer == max(0, m.appele_propre)
            assert 0 <= m.reste_remboursement <= m.remboursement_ne
            assert m.impute_ouverture >= 0
            assert 0 <= m.versement_ouverture <= min(m.impute_ouverture, max(0, m.encaisse_rattache))
        if v.mois:
            assert sum(m.impute_ouverture for m in v.mois) == max(0, ouverture) - v.reste_ouverture
    assert nb_negatifs > 500

def _ancienne_ventilation(flux_vivants, solde_ouverture):
    """Documentation retirée de la version publique."""
    ouverture = int(solde_ouverture or 0)
    retenus = sorted(flux_vivants, key=lambda r: (r['mois_facturation'] or '', r['id_transaction'] or ''))
    propres = [int(r['loyer_hc_appele'] or 0) + int(r['charges_appelees'] or 0) for r in retenus]
    encaisses = [int(r['total_encaisse_reel'] or 0) for r in retenus]
    fonds_bruts = sum(encaisses) + max(0, -ouverture) + sum(max(0, -p) for p in propres)
    fonds = max(0, fonds_bruts)
    exces_rembourse = max(0, -fonds_bruts)
    rang_exces = max((i for i, e in enumerate(encaisses) if e < 0), default=None)
    dette_ouverture = max(0, ouverture)
    impute_ouverture = min(fonds, dette_ouverture)
    fonds -= impute_ouverture
    reste_ouverture = dette_ouverture - impute_ouverture
    imputes, restes = [], []
    for rang, propre in enumerate(propres):
        du = max(0, propre)
        impute = min(fonds, du)
        fonds -= impute
        imputes.append(impute)
        restes.append(max(0, propre - impute) + (exces_rembourse if rang == rang_exces else 0))
    solde_net = ouverture + sum(propres) - sum(encaisses)
    mois_a_reste = sorted({r['mois_facturation'] or '' for r, reste in zip(retenus, restes) if reste > 0})
    return (imputes, restes, reste_ouverture, max(0, -solde_net), len(mois_a_reste),
            mois_a_reste[0] if mois_a_reste else None)

def test_sans_encaisse_negatif_la_chronologie_egale_l_ancienne_ventilation():
    """Documentation retirée de la version publique."""
    hasard = random.Random(20261031)
    for tirage in range(2500):
        flux, ouverture = _tirage(hasard, tirage, negatifs=False)
        v = ventiler_paiements(flux, ouverture)
        attendu = _ancienne_ventilation(flux, ouverture)
        assert (_col(v, 'impute'), _col(v, 'reste'), v.reste_ouverture, v.credit,
                v.nb_mois_a_reste, v.plus_ancien_mois_a_reste) == attendu, (tirage, flux, ouverture)
    hasard = random.Random(20261032)
    differents = 0
    for tirage in range(1000):
        flux, ouverture = _tirage(hasard, tirage)
        v = ventiler_paiements(flux, ouverture)
        differents += (_col(v, 'impute'), _col(v, 'reste')) != _ancienne_ventilation(flux, ouverture)[:2]
    assert differents > 50

def test_monotonie_un_paiement_posterieur_ne_fait_jamais_monter_un_reste_de_loyer_anterieur():
    """Documentation retirée de la version publique."""
    hasard = random.Random(20261033)
    controles = 0
    for tirage in range(2500):
        flux, ouverture = _tirage(hasard, tirage)
        if len(flux) < 2:
            continue
        avant = ventiler_paiements(flux, ouverture)
        ordre = [m.id_transaction for m in avant.mois]
        j = hasard.randrange(1, len(ordre))
        cible = ordre[j]
        apres = ventiler_paiements(
            [dict(r, total_encaisse_reel=(r['total_encaisse_reel'] or 0) + hasard.choice([1, 5000, 100000]))
             if r['id_transaction'] == cible else r for r in flux], ouverture)
        reste_avant = {m.id_transaction: m.reste_loyer for m in avant.mois}
        for m in apres.mois:
            if ordre.index(m.id_transaction) < j:
                assert m.reste_loyer <= reste_avant[m.id_transaction], (tirage, flux, cible)
                controles += 1
    assert controles > 2000

GROUPES = [(URL_T1, False), (URL_T1_PDF, True), (URL_AN, False), (URL_AN_PDF, True)]
IDS_GROUPES = ['trimestrielle-ecran', 'trimestrielle-pdf', 'annuelle-ecran', 'annuelle-pdf']

def _cellules(brut, motif):
    """Documentation retirée de la version publique."""
    for tr in re.findall(r"<tr.*?</tr>", brut, re.S):
        if motif in tr:
            return [_texte(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
    raise AssertionError(f"aucune ligne ne contient {motif!r}")

def _brut_groupe(app_test, moteur_pdf, url, pdf):
    if pdf:
        _pdf(app_test, moteur_pdf, url)
        return moteur_pdf[-1]
    r = app_test.get(url)
    assert r.status_code == 200, url
    return r.get_data(as_text=True)

@pytest.fixture(params=['apercu', 'pdf'])
def doc_brut(request, app_test, moteur_pdf):
    """Documentation retirée de la version publique."""
    def lire(rang):
        url = f'/quittances/{_tx(rang)}' + ('/pdf' if request.param == 'pdf' else '')
        if request.param == 'pdf':
            _pdf(app_test, moteur_pdf, url)
            return moteur_pdf[-1]
        r = app_test.get(url)
        assert r.status_code == 200
        return r.get_data(as_text=True)
    return lire

@pytest.fixture
def s_inv4(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(4)
    _payer(3, 150000)
    _payer(1, 30000)
    _perimer_cache(db_test)
    return db_test

def _semis_n3(db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(3)
    _payer(1, 100000)
    _payer(3, 74631)
    _sql(db_test, "UPDATE flux_financiers SET total_encaisse_reel = -50000, date_encaissement = '2026-02-20' "
                  "WHERE id_transaction = ?", (_tx(2),))

def test_r3_lignes_de_tableau_groupe_colonne_par_colonne_sur_s_inv(s_inv4, app_test, moteur_pdf):
    """Documentation retirée de la version publique."""
    for url, pdf in GROUPES:
        brut = _brut_groupe(app_test, moteur_pdf, url, pdf)
        annuel = 'annuelle' in url
        if _est_trim(url):

            assert _ligne_de(brut, 'Mois de janvier') == 'Mois de janvier 600,00 €', url
            assert _ligne_de(brut, 'Mois de mars') == 'Mois de mars 600,00 €', url
            assert _ligne_de(brut, 'Provision pour charges') == 'Provision pour charges : 46,31 € × 3 138,93 €', url
            assert _bilan(brut, 'Trimestre') == ['0,00 €', '1 938,93 €', '1 938,93 €', '1 800,00 €', '138,93 €'], url
            continue
        assert _cellules(brut, '<td>2026-01</td>') == ['2026-01', '600,00 €', '46,31 €', '646,31 €', '646,31 €', '0,00 €'], url
        assert _cellules(brut, '<td>2026-03</td>') == ['2026-03', '600,00 €', '46,31 €', '646,31 €', '507,38 €', '138,93 €'], url
        assert annuel
        assert _cellules(brut, '<td>2026-04</td>') == ['2026-04', '600,00 €', '46,31 €', '646,31 €', '0,00 €', '646,31 €'], url
        assert _cellules(brut, 'TOTAL') == ['TOTAL Année 2026', '2 400,00 €', '185,24 €', '2 585,24 €', '1 800,00 €', '785,24 €']

def test_r3_reste_du_tableau_est_le_reste_de_loyer_pas_le_reste_total_sur_n3(db_test, app_test, moteur_pdf):
    """Documentation retirée de la version publique."""
    _semis_n3(db_test)
    for url, pdf in GROUPES:
        brut = _brut_groupe(app_test, moteur_pdf, url, pdf)
        if _est_trim(url):

            assert _ligne_de(brut, 'Mois de février') == 'Mois de février 600,00 €', url
            assert _ligne_de(brut, 'Mois de mars') == 'Mois de mars 600,00 €', url
            assert _bilan(brut, 'Trimestre') == ['0,00 €', '1 938,93 €', '1 938,93 €', '1 246,31 €', '692,62 €'], url
            continue
        assert _cellules(brut, '<td>2026-02</td>') == ['2026-02', '600,00 €', '46,31 €', '646,31 €', '646,31 €', '0,00 €'], url
        assert _cellules(brut, '<td>2026-03</td>') == ['2026-03', '600,00 €', '46,31 €', '646,31 €', '0,00 €', '646,31 €'], url
        pied = _cellules(brut, 'TOTAL')
        assert pied[3:] == ['1 938,93 €', '1 292,62 €', '646,31 €'], (url, pied)

@pytest.mark.parametrize('url, pdf', GROUPES, ids=IDS_GROUPES)
def test_r2_ligne_de_compte_des_groupes_est_le_solde_net_pas_le_solde_apres(s_inv4, app_test, moteur_pdf, url, pdf):
    """Documentation retirée de la version publique."""
    brut = _brut_groupe(app_test, moteur_pdf, url, pdf)
    if _est_trim(url):

        assert _bilan(brut, 'Trimestre') == ['0,00 €', '1 938,93 €', '1 938,93 €', '1 800,00 €', '138,93 €'], url
        assert 'Solde de votre compte' not in _texte(brut) and '785,24' not in _texte(brut), url
        return
    ligne = re.search(r'Solde de votre compte au \d\d/\d\d/\d{4} : ([\d ,]+ €) (restant dû|en votre faveur)', _texte(brut))
    assert ligne and ligne.group(1) == '785,24 €' and ligne.group(2) == 'restant dû', url

@pytest.mark.parametrize('url, pdf', [g for g in GROUPES if 'annuelle' not in g[0]], ids=IDS_GROUPES[:2])
def test_r2_compte_solde_apres_paiement_posterieur_aucune_ligne_de_compte(s_post, app_test, moteur_pdf, url, pdf):
    """Documentation retirée de la version publique."""
    brut = _brut_groupe(app_test, moteur_pdf, url, pdf)
    assert 'Solde de votre compte' not in _texte(brut)

def test_r1_annuelle_dont_decembre_est_paye_par_un_versement_de_janvier_suivant(db_test, app_test, moteur_pdf, monkeypatch):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    mois = [f'2026-{k:02d}' for k in range(1, 13)] + ['2027-01']
    for m in mois:
        generer_flux_mensuels(m)
    for m in mois[:11]:
        ajouter_paiement_detail(f'Q-{m}-{LOC}', f'{m}-15', P, 'Virement', 'REF-CA11', '',
                                autoriser_trop_percu=True, autoriser_date_future=True)
    ajouter_paiement_detail(f'Q-2027-01-{LOC}', '2027-01-15', 2 * P, 'Virement', 'REF-CA11', '',
                            autoriser_trop_percu=True, autoriser_date_future=True)
    borne = document_de_periode(ventiler_chaine_locataire(LOC, jusqu_au_mois='2026-12'), mois[:12])
    assert borne['code'] == 'recu_partiel' and borne['reste_loyer'] == P
    v = ventiler_chaine_locataire(LOC)
    assert [m.reste_loyer for m in v.mois if m.mois.startswith('2026')] == [0] * 12
    jour = [date(2027, 1, 14)]

    class _Jour(date):
        @classmethod
        def today(cls):
            return cls(jour[0].year, jour[0].month, jour[0].day)

    for chemin in ('routes.flux.date', 'db.loyers.date'):
        monkeypatch.setattr(chemin, _Jour)
    assert app_test.get(URL_AN).status_code == 302
    with app_test.session_transaction() as session:
        assert any('Un paiement est daté du 15/01/2027' in m for _c, m in session.get('_flashes', []))
    jour[0] = date(2027, 1, 15)
    ecran = _page(app_test, URL_AN)
    pdf = _pdf(app_test, moteur_pdf, URL_AN_PDF)
    for texte in (ecran, pdf):
        assert 'QUITTANCE DE LOYER' in texte and 'REÇU DE PAIEMENTS PARTIELS' not in texte
        assert 'Non réglé' not in texte
    brut = app_test.get(URL_AN).get_data(as_text=True)
    assert _cellules(brut, '<td>2026-12</td>')[4:] == ['646,31 €', '0,00 €']

def test_r4_reste_du_de_l_apercu_est_le_reste_de_loyer(s_inv4, doc_brut, request):
    """Documentation retirée de la version publique."""
    brut = doc_brut(3)
    if _est_pdf(request):
        assert _bilan(brut) == ['992,62 €', '646,31 €', '1 638,93 €', '1 500,00 €', '138,93 €']
        assert '785,24' not in _texte(brut)
        return
    assert _cellules(brut, 'Reste dû sur ce mois') == ['Reste dû sur ce mois', '138,93 €']
    assert _cellules(brut, 'Solde de votre compte')[1] == '785,24 € restant dû'

def test_r4_reste_du_absent_quand_le_loyer_est_solde_malgre_une_restitution(db_test, doc_brut):
    """Documentation retirée de la version publique."""
    _semis_n3(db_test)
    assert 'Reste dû sur ce mois' not in _texte(doc_brut(2))

def test_r4_courriel_porte_la_ligne_de_restitution_non_couverte(db_test, app_test, smtp):
    """Documentation retirée de la version publique."""
    _semis_n3(db_test)
    attendu = 'Remboursement du 20/02/2026 non couvert : 46,31 € restant dû (hors loyer et charges)'
    apercu = _page(app_test, f'/quittances/{_tx(2)}/envoyer')
    assert attendu in apercu
    assert app_test.post(f'/quittances/{_tx(2)}/envoyer').status_code == 302
    corps = smtp[0][2]
    assert attendu in corps
    assert re.search(r'Solde de votre compte au \d\d/\d\d/\d{4} : 692,62 € restant dû', corps), corps

def test_r5_titre_de_periode_sur_le_reste_de_loyer_pas_sur_le_reste_total(db_test, app_test, moteur_pdf):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(4)
    _payer(1, P)
    _payer(2, P)
    _payer(4, P + 10000)
    _sql(db_test, "UPDATE flux_financiers SET total_encaisse_reel = -20000, date_encaissement = '2026-03-20' "
                  "WHERE id_transaction = ?", (_tx(3),))
    document = document_de_periode(ventiler_chaine_locataire(LOC), [M1, M2, M3])
    assert document['code'] == 'quittance' and document['reste_loyer'] == 0 and document['reste_remboursement'] == 10000
    attendu = 'Remboursement du 20/03/2026 non couvert : 100,00 € restant dû (hors loyer et charges)'
    for texte in (_page(app_test, URL_T1), _pdf(app_test, moteur_pdf, URL_T1_PDF)):
        assert TITRES_T1_V4G['quittance'] in texte and 'Reçu de paiement partiel' not in texte
        assert attendu in texte

def test_r8_mention_d_imputation_deux_libelles_et_jamais_zero_impute():
    """Documentation retirée de la version publique."""
    def n(phrase):
        return phrase.replace('\xa0', ' ').replace('\u202f', ' ')
    exact = document_du_mois(_quatre([P, P, P, P]), 'Q-2026-01-L')
    assert exact['mention_imputation'] == ''
    v = _quatre([30000, 0, 150000, 0])
    m1, m2, m3 = (n(document_du_mois(v, f'Q-{m}-L')['mention_imputation']) for m in (M1, M2, M3))
    assert m1 == ("Versements enregistrés sur ce mois : 300,00 €, complétés par 346,31 € de versements d'autres mois "
                  "(art. 1342-10 du Code civil).")
    assert m3 == ("Versements enregistrés sur ce mois : 1 500,00 €, dont 992,62 € affectés à des dettes plus anciennes "
                  "ou au crédit de votre compte (art. 1342-10 du Code civil).")
    assert m2 == "Payé par des versements d'autres mois (art. 1342-10 du Code civil)."
    for phrase in (m1, m2, m3):
        assert '0,00 € imputés' not in phrase
    assert document_de_periode(v, [M1, M2, M3])['mention_imputation'] == ''
    periode = n(document_de_periode(v, [M1, M2])['mention_imputation'])
    assert periode == ("Versements enregistrés sur la période : 300,00 €, complétés par 992,62 € de versements d'autres "
                       "mois (art. 1342-10 du Code civil).")
    remb = n(document_du_mois(_quatre([100000, -5000, 0, 0]), 'Q-2026-02-L')['mention_imputation'])
    assert remb == "Remboursement enregistré sur ce mois : 50,00 € (hors loyer et charges)."

def test_r7_somme_des_versements_imputes_sur_l_ouverture_boucle():
    """Documentation retirée de la version publique."""
    v = _quatre([10000, 30000, 0, 0], ouverture=30000)
    assert _col(v, 'impute_ouverture') == [10000, 20000, 0, 0] and v.reste_ouverture == 0
    assert _col(v, 'impute') == [10000, 0, 0, 0]
    v2 = _quatre([5000, 0, 0, 0], ouverture=30000)
    assert _col(v2, 'impute_ouverture') == [5000, 0, 0, 0] and v2.reste_ouverture == 25000
    assert sum(_col(v, 'impute_ouverture')) == 30000 - v.reste_ouverture

def _semis_ouverture_avoir(db_test, versement=None):
    """Documentation retirée de la version publique."""
    _seed(db_test, ouverture=30000)
    _generer(1)
    _sql(db_test, "UPDATE flux_financiers SET loyer_hc_appele = -5000, charges_appelees = 0 WHERE id_transaction = ?",
         (_tx(1),))
    if versement:
        _payer(1, versement)

def _p(brut, identifiant):
    """Documentation retirée de la version publique."""
    m = re.search(r'<p id="%s"[^>]*>(.*?)</p>' % identifiant, brut, re.S)
    return _texte(m.group(1)) if m else None

def _pied(brut):
    """Documentation retirée de la version publique."""
    m = re.search(r'<div class="mention">(.*?)</div>', brut, re.S)
    assert m, "bas de page absent"
    return _texte(m.group(1))

def test_r11_un_avoir_seul_n_est_pas_un_versement_aucun_document(db_test, app_test, moteur_pdf):
    """Documentation retirée de la version publique."""
    _semis_ouverture_avoir(db_test)
    ligne = ventiler_chaine_locataire(LOC).mois[0]
    assert (ligne.impute_ouverture, ligne.versement_ouverture, ligne.encaisse_rattache) == (5000, 0, 0)
    assert document_du_mois(ventiler_chaine_locataire(LOC), _tx(1))['code'] == 'aucun'
    assert 'AUCUN DOCUMENT A EMETTRE' in _page(app_test, f'/quittances/{_tx(1)}')
    assert app_test.get(f'/quittances/{_tx(1)}/pdf').status_code == 404
    assert moteur_pdf == []

def test_r11_avoir_et_versement_la_ligne_d_arriere_dit_le_versement_pas_l_avoir(db_test, app_test, doc_brut, request):
    """Documentation retirée de la version publique."""
    _semis_ouverture_avoir(db_test, versement=10000)
    ligne = ventiler_chaine_locataire(LOC).mois[0]
    assert (ligne.impute_ouverture, ligne.versement_ouverture) == (15000, 10000)
    brut = doc_brut(1)
    if _est_pdf(request):

        assert _titre_v4g(brut) == 'Reçu de paiement partiel de janvier 2026'
        assert _arriere_v4g(brut, '100,00 €')
        assert _bilan(brut)[3] == '100,00 €'
    else:
        assert 'REÇU DE VERSEMENT' in brut
        assert _p(brut, 'versement-arriere') == "Versement imputé sur l'arriéré antérieur : 100,00 €"
        assert _cellules(brut, 'Somme reçue') == ['Somme reçue', '100,00 €']

def test_r12_a_somme_recue_et_qr_du_recu_de_versement(db_test, app_test, doc_brut, qr, request):
    """Documentation retirée de la version publique."""
    _seed(db_test, ouverture=30000)
    _generer(1)
    _payer(1, 30000)
    brut = doc_brut(1)
    if _est_pdf(request):
        assert _bilan(brut)[3] == '300,00 €'
    else:
        assert _cellules(brut, 'Somme reçue') == ['Somme reçue', '300,00 €']
    assert qr[-1]['montant_encaisse'] == 300.0 and qr[-1]['montant_appele'] == 646.31
    assert qr[-1]['type'] == 'recu_versement'

def test_r12_b_quittance_dont_le_versement_a_aussi_solde_l_arriere(db_test, app_test, doc_brut, qr, moteur_pdf, request):
    """Documentation retirée de la version publique."""
    _seed(db_test, ouverture=30000)
    _generer(1)
    _borner(db_test)
    _payer(1, P + 30000)
    brut = doc_brut(1)
    if _est_pdf(request):

        assert _titre_v4g(brut) == 'Quittance de loyer de janvier 2026'
        assert _bilan(brut)[3] == '946,31 €'
        assert _arriere_v4g(brut, '300,00 €')
    else:
        assert 'QUITTANCE DE LOYER' in brut
        assert _cellules(brut, 'Somme reçue') == ['Somme reçue', '946,31 €']
        assert _p(brut, 'versement-arriere') == "Versement imputé sur l'arriéré antérieur : 300,00 €"
    assert qr[-1]['montant_encaisse'] == 946.31
    for url, pdf in GROUPES:
        page = _brut_groupe(app_test, moteur_pdf, url, pdf)
        if url != URL_T1_PDF:
            assert qr[-1]['montant_encaisse'] == 946.31 and qr[-1]['montant_appele'] == 646.31, url
        else:
            assert 'montant_encaisse' not in qr[-1]
        if _est_trim(url):

            assert _ligne_de(page, 'Mois de janvier') == 'Mois de janvier 600,00 €', url
            assert _bilan(page, 'Trimestre') == ['300,00 €', '646,31 €', '946,31 €', '946,31 €', '0,00 €'], url
            assert _p(page, 'versement-arriere') == ARRIERE_T_V4G + '300,00 €', url
            continue
        assert _cellules(page, '<td>2026-01</td>')[3:] == ['646,31 €', '646,31 €', '0,00 €'], url
        assert _p(page, 'versement-arriere') == "Versement imputé sur l'arriéré antérieur : 300,00 €", url

@pytest.mark.parametrize('url, pdf', GROUPES, ids=IDS_GROUPES)
def test_r13_pied_de_page_du_recu_de_versement_et_du_recu_partiel(db_test, app_test, moteur_pdf, url, pdf):
    """Documentation retirée de la version publique."""
    _seed(db_test, ouverture=30000)
    _generer(1)
    _borner(db_test)
    _payer(1, 30000)
    brut = _brut_groupe(app_test, moteur_pdf, url, pdf)
    if _est_trim(url):

        assert _pied_mensuel(brut) == PIED_RECU_V4G and 'Recu' not in _pied_mensuel(brut)
        assert PHRASE_RECU_T_V4G in _texte(brut) and 'reçu de versement' not in _texte(brut)
        return
    pied = _pied(brut)
    assert pied.startswith("Reçu de versement — Ce document atteste le versement reçu, imputé sur l'arriéré antérieur ; "
                           "il ne vaut pas quittance.")
    assert 'paiements partiels' not in pied and 'Recu' not in pied

    texte = _texte(brut)
    assert ("Ce document est un reçu de versement : le versement a été imputé sur l'arriéré antérieur ; il ne vaut pas "
            "quittance.") in texte
    assert 'Ce document est un reçu de paiement partiel' not in texte

def test_r13_pied_individuel_selon_le_titre(db_test, app_test, doc_brut, request):
    """Documentation retirée de la version publique."""
    _seed(db_test, ouverture=30000)
    _generer(1)
    _payer(1, 30000)
    if _est_pdf(request):

        pied = _pied_mensuel(doc_brut(1))
        assert pied == PIED_RECU_V4G and 'sommes' not in pied and 'Recu' not in pied
    else:
        pied = _pied(doc_brut(1))
        assert pied.startswith("Reçu de versement — Ce document atteste le versement reçu, imputé sur l'arriéré antérieur ; "
                               "il ne vaut pas quittance.")
        assert 'sommes' not in pied and 'Recu' not in pied

def test_r13_pied_du_recu_partiel_inchange_sur_le_fond_s_inv(s_inv4, doc_brut, app_test, moteur_pdf, request):
    """Documentation retirée de la version publique."""
    if _est_pdf(request):

        pied = _pied_mensuel(doc_brut(3))
        assert pied == PIED_RECU_V4G and 'versement' not in pied
    else:
        pied = _pied(doc_brut(3))
        assert pied.startswith("Reçu de paiement partiel — Ce document atteste uniquement les sommes reçues et ne vaut pas "
                               "quittance pour les sommes restant dues.")
        assert 'versement' not in pied
    for url, pdf in GROUPES:
        if _est_trim(url):
            pied = _pied_mensuel(_brut_groupe(app_test, moteur_pdf, url, pdf))
            assert pied == PIED_RECU_V4G and 'versement' not in pied, url
            continue
        pied = _pied(_brut_groupe(app_test, moteur_pdf, url, pdf))
        assert pied.startswith("Reçu de paiements partiels — Ce document atteste uniquement les sommes reçues et ne vaut pas "
                               "quittance pour les mois qui ne sont pas intégralement acquittés."), url
        assert 'versement' not in pied

@pytest.fixture
def s_inv4_2027(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(4)
    _payer(3, 150000)
    _payer(1, 30000)
    generer_flux_mensuels('2027-01')
    _perimer_cache(db_test)
    return db_test

@pytest.mark.parametrize('url, pdf', [g for g in GROUPES if 'annuelle' in g[0]], ids=IDS_GROUPES[2:])
def test_r14_annuelle_ligne_de_compte_est_le_solde_net_pas_le_solde_apres_de_decembre(s_inv4_2027, app_test, moteur_pdf, url, pdf):
    """Documentation retirée de la version publique."""
    brut = _brut_groupe(app_test, moteur_pdf, url, pdf)
    ligne = re.search(r'Solde de votre compte au \d\d/\d\d/\d{4} : ([\d ,]+ €) (restant dû|en votre faveur)', _texte(brut))
    assert ligne and ligne.group(1) == '1 431,55 €' and ligne.group(2) == 'restant dû', url

def test_r11_r12_courriel_du_recu_de_versement_dit_le_versement_pas_l_avoir(db_test, app_test, smtp):
    """Documentation retirée de la version publique."""
    _semis_ouverture_avoir(db_test, versement=10000)
    assert app_test.post(f'/quittances/{_tx(1)}/envoyer').status_code == 302
    assert len(smtp) == 1
    corps = smtp[0][2]
    assert "Versement imputé sur l'arriéré antérieur : 100,00 €" in corps
    assert "Versement imputé sur l'arriéré antérieur : 150,00" not in corps
    assert 'Montant payé : 100,00 €' in corps and 'versement' in smtp[0][1].lower()

@pytest.mark.parametrize('url, pdf', GROUPES, ids=IDS_GROUPES)
def test_r16_groupes_un_avoir_seul_donne_aucun_document(db_test, app_test, moteur_pdf, url, pdf):
    """Documentation retirée de la version publique."""
    _semis_ouverture_avoir(db_test)
    _borner(db_test)
    assert sum(m.impute_ouverture for m in ventiler_chaine_locataire(LOC).mois) == 5000
    if pdf:
        r = app_test.get(url)
        assert r.status_code == 302 and r.mimetype != 'application/pdf'
        assert moteur_pdf == []
    else:
        brut = app_test.get(url).get_data(as_text=True)
        assert 'AUCUN DOCUMENT A EMETTRE' in brut and 'REÇU DE VERSEMENT' not in brut
        assert _p(brut, 'versement-arriere') is None

@pytest.mark.parametrize('url, pdf', GROUPES, ids=IDS_GROUPES)
def test_r16_groupes_avoir_et_versement_la_ligne_d_arriere_dit_cent_pas_cent_cinquante(db_test, app_test, moteur_pdf, url, pdf):
    """Documentation retirée de la version publique."""
    _semis_ouverture_avoir(db_test, versement=10000)
    _borner(db_test)
    brut = _brut_groupe(app_test, moteur_pdf, url, pdf)
    if _est_trim(url):
        assert _titre_v4g(brut) == TITRES_T1_V4G['recu_versement']
        assert _p(brut, 'versement-arriere') == ARRIERE_T_V4G + '100,00 €'
        return
    assert 'REÇU DE VERSEMENT' in brut
    assert _p(brut, 'versement-arriere') == "Versement imputé sur l'arriéré antérieur : 100,00 €"

TITRES_MOIS = {'quittance': 'QUITTANCE DE LOYER', 'recu_partiel': 'REÇU DE PAIEMENT PARTIEL',
               'recu_versement': 'REÇU DE VERSEMENT'}
TITRES_GROUPE = dict(TITRES_MOIS, recu_partiel='REÇU DE PAIEMENTS PARTIELS')

def _un_mois(db_test, encaisse, ouverture=0):
    """Documentation retirée de la version publique."""
    _seed(db_test, ouverture=ouverture)
    _generer(1)
    if encaisse:
        _payer(1, encaisse)

def _h1(brut):
    m = re.search(r'<h1>(.*?)</h1>', brut, re.S)
    assert m, "titre absent"
    return _texte(m.group(1))

def _solde(brut):
    """Documentation retirée de la version publique."""
    m = re.search(r'Solde de votre compte au \d\d/\d\d/\d{4} :? ?([\d ,]+ € (?:restant dû|en votre faveur))', _texte(brut))
    return m.group(1) if m else None

def _statut(brut):
    m = re.search(r'Statut : (\S+)', _texte(brut))
    return m.group(1) if m else None

@pytest.mark.parametrize('paye, reste, versement, attendu', [
    (0, 0, 0, 'aucun'), (0, 0, 1, 'recu_versement'), (0, 0, 2, 'recu_versement'),
    (0, 1, 0, 'aucun'), (0, P, 1, 'recu_versement'),
    (1, 0, 0, 'quittance'), (1, 1, 0, 'recu_partiel'), (1, 2, 0, 'recu_partiel'),
    (P, 0, 0, 'quittance'), (P - 1, 1, 0, 'recu_partiel'), (1, 0, 1, 'quittance'), (1, 1, 1, 'recu_partiel'),
])
def test_bord_code_document_a_l_egalite_et_a_un_centime(paye, reste, versement, attendu):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import _code_document
    assert _code_document(paye, reste, versement) == attendu

@pytest.mark.parametrize('encaisse, code, statut, reste, credit', [
    (0, 'aucun', 'En attente', P, 0), (1, 'recu_partiel', 'Partiel', P - 1, 0),
    (P - 1, 'recu_partiel', 'Partiel', 1, 0), (P, 'quittance', 'Soldé', 0, 0), (P + 1, 'quittance', 'Trop-perçu', 0, 1),
])
def test_bord_titre_statut_et_credit_pur_mois_et_periode(encaisse, code, statut, reste, credit):
    """Documentation retirée de la version publique."""
    v = ventiler_paiements([_f(M1, encaisse)], 0)
    for doc in (document_du_mois(v, 'Q-2026-01-L'), document_de_periode(v, [M1, M2, M3])):
        assert (doc['code'], doc['statut'], doc['reste_loyer'], doc['credit']) == (code, statut, reste, credit)
        assert doc['solde_compte'] == P - encaisse and doc['est_quittance'] is (code == 'quittance')

CAS_REST = [

    (P - 1, 'recu_partiel', '0,01 €', '0,01 € restant dû', 'Partiel', False),
    (P, 'quittance', None, None, 'Soldé', False),
    (P + 1, 'quittance', None, '0,01 € en votre faveur', 'Trop-perçu', True),
]

@pytest.mark.parametrize('encaisse, code, reste, solde, statut, mention', CAS_REST,
                         ids=['reste-1-centime', 'solde-pile', 'trop-percu-1-centime'])
def test_bord_document_mensuel_route(db_test, doc_brut, encaisse, code, reste, solde, statut, mention, request):
    """Documentation retirée de la version publique."""
    _un_mois(db_test, encaisse)
    brut = doc_brut(1)
    if _est_pdf(request):

        assert _titre_v4g(brut) == TITRES_V4G[code] + 'janvier 2026'
        assert _bilan(brut)[4] == {P - 1: '0,01 €', P: '0,00 €', P + 1: '−0,01 €'}[encaisse]
        assert 'Reste dû sur ce mois' not in brut and 'Solde de votre compte' not in brut and 'Statut :' not in brut
    else:
        assert _h1(brut) == TITRES_MOIS[code]
        if reste:
            assert _cellules(brut, 'Reste dû sur ce mois') == ['Reste dû sur ce mois', reste]
        else:
            assert 'Reste dû sur ce mois' not in brut
        assert _solde(brut) == solde and _statut(brut) == statut
    assert _p(brut, 'versement-arriere') is None
    assert ('dont 0,01 € affectés à des dettes plus anciennes' in _texte(brut)) is mention
    assert 'Versements enregistrés sur ce mois' not in _texte(brut) or mention

@pytest.mark.parametrize('encaisse, code, reste, solde, statut, mention', CAS_REST,
                         ids=['reste-1-centime', 'solde-pile', 'trop-percu-1-centime'])
@pytest.mark.parametrize('url, pdf', GROUPES, ids=IDS_GROUPES)
def test_bord_document_groupe_route(db_test, app_test, moteur_pdf, url, pdf, encaisse, code, reste, solde, statut, mention):
    """Documentation retirée de la version publique."""
    _un_mois(db_test, encaisse)
    _borner(db_test)
    brut = _brut_groupe(app_test, moteur_pdf, url, pdf)
    if _est_trim(url):

        regle_net = {P - 1: ('646,30 €', '0,01 €'), P: ('646,31 €', '0,00 €'), P + 1: ('646,32 €', '−0,01 €')}[encaisse]
        assert _titre_v4g(brut) == TITRES_T1_V4G[code], url
        assert _bilan(brut, 'Trimestre') == ['0,00 €', '646,31 €', '646,31 €', *regle_net], url
        assert 'Solde de votre compte' not in _texte(brut) and 'Statut :' not in _texte(brut), url
        assert _p(brut, 'versement-arriere') is None
        return
    assert _h1(brut) == TITRES_GROUPE[code]
    ligne = _cellules(brut, '<td>2026-01</td>')
    assert ligne[5] == (reste or '0,00 €') and _cellules(brut, 'TOTAL')[5] == (reste or '0,00 €')
    assert _solde(brut) == solde and _statut(brut) == statut
    assert _p(brut, 'versement-arriere') is None

@pytest.mark.parametrize('versement, code, ligne_arriere, recu, reste_ouv', [
    (29999, 'recu_versement', '299,99 €', '299,99 €', 1),
    (30000, 'recu_versement', '300,00 €', '300,00 €', 0),
    (30001, 'recu_partiel', '300,00 €', '300,01 €', 0),
    (30000 + P - 1, 'recu_partiel', '300,00 €', '946,30 €', 0),
    (30000 + P, 'quittance', '300,00 €', '946,31 €', 0),
])
def test_bord_arriere_d_ouverture_individuel_et_groupes(db_test, app_test, moteur_pdf, doc_brut, versement, code, ligne_arriere,
                                                       recu, reste_ouv, request):
    """Documentation retirée de la version publique."""
    _un_mois(db_test, versement, ouverture=30000)
    _borner(db_test)
    assert ventiler_chaine_locataire(LOC).reste_ouverture == reste_ouv
    brut = doc_brut(1)
    if _est_pdf(request):

        assert _titre_v4g(brut) == TITRES_V4G[code] + 'janvier 2026'
        assert _arriere_v4g(brut, ligne_arriere)
        assert _bilan(brut)[3] == recu
    else:
        assert _h1(brut) == TITRES_MOIS[code]
        assert _p(brut, 'versement-arriere') == f"Versement imputé sur l'arriéré antérieur : {ligne_arriere}"
        assert _cellules(brut, 'Somme reçue') == ['Somme reçue', recu]
    for url, pdf in GROUPES:
        groupe = _brut_groupe(app_test, moteur_pdf, url, pdf)
        if _est_trim(url):
            assert _titre_v4g(groupe) == TITRES_T1_V4G[code], url
            assert _p(groupe, 'versement-arriere') == ARRIERE_T_V4G + ligne_arriere, url
            continue
        assert _h1(groupe) == TITRES_GROUPE[code], url
        assert _p(groupe, 'versement-arriere') == f"Versement imputé sur l'arriéré antérieur : {ligne_arriere}", url

def test_bord_ouverture_sans_versement_ni_un_centime_aucun_document(db_test, app_test):
    """Documentation retirée de la version publique."""
    _un_mois(db_test, 0, ouverture=30000)
    brut = app_test.get(f'/quittances/{_tx(1)}').get_data(as_text=True)
    assert _h1(brut) == 'AUCUN DOCUMENT A EMETTRE' and _p(brut, 'versement-arriere') is None

@pytest.mark.parametrize('extra, ligne, presente', [(98, 'Remboursement du 20/02/2026 non couvert : 0,02 € restant dû', True),
                                                    (99, 'Remboursement du 20/02/2026 non couvert : 0,01 € restant dû', True),
                                                    (100, 'non couvert', False), (101, 'non couvert', False)])
def test_bord_restitution_non_couverte_au_centime_pur_et_rendu(db_test, doc_brut, extra, ligne, presente):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(2)
    _sql(db_test, "UPDATE flux_financiers SET total_encaisse_reel = -100, date_encaissement = '2026-02-20' "
                  "WHERE id_transaction = ?", (_tx(1),))
    _payer(2, P + extra)
    reste = max(0, 100 - extra)
    v = ventiler_chaine_locataire(LOC)
    assert (v.mois[0].remboursement_ne, v.mois[0].reste_remboursement) == (100, reste)
    assert document_du_mois(v, _tx(1))['remboursements'] == ([{'montant': reste, 'mois': M1, 'date': '20/02/2026'}] if reste else [])
    texte = _texte(doc_brut(1))
    assert (ligne in texte) is presente

def test_bord_ouverture_et_credit_d_ouverture_d_un_centime():
    """Documentation retirée de la version publique."""
    d1 = ventiler_paiements([_f(M1, 1)], 1)
    assert (_col(d1, 'impute_ouverture'), _col(d1, 'impute'), d1.reste_ouverture) == ([1], [0], 0)
    d0 = ventiler_paiements([_f(M1, 1)], 0)
    assert (_col(d0, 'impute_ouverture'), _col(d0, 'impute'), d0.reste_ouverture) == ([0], [1], 0)
    dm = ventiler_paiements([_f(M1, 0)], -1)
    assert (_col(dm, 'impute'), _col(dm, 'reste_loyer')) == ([1], [P - 1])

def test_bord_appel_propre_un_centime_nul_et_avoir_d_un_centime():
    """Documentation retirée de la version publique."""
    un = ventiler_paiements([_f(M1, 1, loyer=1, charges=0)], 0)
    assert (_col(un, 'impute'), _col(un, 'reste_loyer')) == ([1], [0])
    nul = ventiler_paiements([_f(M1, 0, loyer=0, charges=0)], 0)
    assert (_col(nul, 'impute'), _col(nul, 'reste_loyer'), nul.nb_mois_a_reste) == ([0], [0], 0)
    avoir = ventiler_paiements([_f(M1, 0, loyer=-1, charges=0)], 1)
    assert (_col(avoir, 'impute_ouverture'), _col(avoir, 'versement_ouverture'), _col(avoir, 'reste_loyer'),
            avoir.reste_ouverture) == ([1], [0], [0], 0)
    assert document_du_mois(avoir, 'Q-2026-01-L')['code'] == 'aucun'

def test_bord_versement_d_arriere_plafonne_a_l_encaisse_a_un_centime():
    """Documentation retirée de la version publique."""
    seul = ventiler_paiements([_f(M1, 0, loyer=-1, charges=0)], 100)
    avec = ventiler_paiements([_f(M1, 1, loyer=-1, charges=0)], 100)
    assert (_col(seul, 'impute_ouverture'), _col(seul, 'versement_ouverture')) == ([1], [0])
    assert (_col(avec, 'impute_ouverture'), _col(avec, 'versement_ouverture')) == ([2], [1])
    assert document_du_mois(avec, 'Q-2026-01-L')['code'] == 'recu_versement'
    assert document_du_mois(avec, 'Q-2026-01-L')['recu'] == 1

def test_bord_decouvert_de_fonds_a_zero_et_a_un_centime():
    """Documentation retirée de la version publique."""
    pile = ventiler_paiements([_f(M1, 2 * P), _f(M2, -P)], 0)
    assert _col(pile, 'remboursement_ne') == [0, 0]
    un = ventiler_paiements([_f(M1, 2 * P), _f(M2, -(P + 1))], 0)
    assert (_col(un, 'remboursement_ne'), _col(un, 'reste_remboursement')) == ([0, 1], [0, 1])
    seul = ventiler_paiements([_f(M1, -1)], 0)
    assert (_col(seul, 'remboursement_ne'), _col(seul, 'reste')) == ([1], [P + 1])

def test_bord_dette_d_un_centime_reste_payable_et_compte_comme_mois_a_reste():
    """Documentation retirée de la version publique."""
    reste_un = ventiler_paiements([_f(M1, P - 1)], 0)
    assert (_col(reste_un, 'reste'), reste_un.nb_mois_a_reste, reste_un.plus_ancien_mois_a_reste) == ([1], 1, M1)
    paye = ventiler_paiements([_f(M1, P - 1), _f(M2, 1)], 0)
    assert (_col(paye, 'reste_loyer'), _col(paye, 'impute')) == ([0, P], [P, 0])
    solde = ventiler_paiements([_f(M1, P)], 0)
    assert (_col(solde, 'reste'), solde.nb_mois_a_reste, solde.plus_ancien_mois_a_reste) == ([0], 0, None)

@pytest.mark.parametrize('encaisse, paye, attendu', [
    (0, 0, ''), (1, 1, ''), (-1, -1, ''), (P, P, ''),
    (1, 0, "Versements enregistrés sur ce mois : 0,01 €, dont 0,01 € affectés à des dettes plus anciennes ou au crédit de "
           "votre compte (art. 1342-10 du Code civil)."),
    (2, 1, "Versements enregistrés sur ce mois : 0,02 €, dont 0,01 € affectés à des dettes plus anciennes ou au crédit de "
           "votre compte (art. 1342-10 du Code civil)."),
    (0, 1, "Payé par des versements d'autres mois (art. 1342-10 du Code civil)."),
    (1, 2, "Versements enregistrés sur ce mois : 0,01 €, complétés par 0,01 € de versements d'autres mois "
           "(art. 1342-10 du Code civil)."),
    (-1, 0, "Remboursement enregistré sur ce mois : 0,01 € (hors loyer et charges)."),
    (-1, 1, "Remboursement enregistré sur ce mois : 0,01 € (hors loyer et charges)."),
])
def test_bord_mention_d_imputation_a_l_egalite_et_a_un_centime(encaisse, paye, attendu):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import _mention_imputation
    assert _mention_imputation(encaisse, paye, 'ce mois').replace('\xa0', ' ').replace(' ', ' ') == attendu

def test_bord_lignes_du_courriel_a_zero_et_a_un_centime():
    """Documentation retirée de la version publique."""
    from db.loyers import lignes_compte_document

    def lignes(encaisse, ouverture=0):
        v = ventiler_paiements([_f(M1, encaisse)], ouverture)
        return [l.replace('\xa0', ' ').replace(' ', ' ')
                for l in lignes_compte_document(document_du_mois(v, 'Q-2026-01-L'), '01/01/2026')]
    assert 'Reste dû sur ce mois (loyer et charges) : 0,01 €' in lignes(P - 1)
    assert 'Solde de votre compte au 01/01/2026 : 0,01 € restant dû' in lignes(P - 1)
    pile = lignes(P)
    assert not [l for l in pile if l.startswith(('Reste dû', 'Solde de votre compte', 'Versement imputé'))]
    assert 'Solde de votre compte au 01/01/2026 : 0,01 € en votre faveur' in lignes(P + 1)
    assert not [l for l in lignes(P + 1) if l.startswith('Reste dû')]
    assert 'Versement imputé sur l\'arriéré antérieur : 0,01 €' in lignes(1, ouverture=1)
    assert not [l for l in lignes(1, ouverture=0) if l.startswith('Versement imputé')]

def test_bord_mois_cites_et_sans_paiement_a_un_centime():
    """Documentation retirée de la version publique."""
    non_paye = document_de_periode(ventiler_paiements([_f(M1, 0, loyer=1, charges=0)], 0), [M1])
    assert (non_paye['mois_cites'], non_paye['mois_sans_paiement']) == ([], [M1])
    paye = document_de_periode(ventiler_paiements([_f(M1, 1, loyer=1, charges=0)], 0), [M1])
    assert (paye['mois_cites'], paye['mois_sans_paiement']) == ([M1], [])
    franchise = document_de_periode(ventiler_paiements([_f(M1, 0, loyer=0, charges=0)], 0), [M1])
    assert (franchise['mois_cites'], franchise['mois_sans_paiement']) == ([M1], [])

def test_bord_message_de_trimestre_sans_ligne(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    r = app_test.get(URL_T1)
    assert r.status_code == 302 and '/quittances' in r.headers['Location']
    with app_test.session_transaction() as session:
        messages = ' '.join(str(m) for _, m in session.pop('_flashes', []))
    assert messages == "Aucun loyer pour ce trimestre : vérifiez le trimestre et l'année choisis."
    _generer(1)
    _borner(db_test)
    une = app_test.get(URL_T1).get_data(as_text=True)

    assert 'Aucun paiement enregistré pour ce trimestre' not in une and _ligne_de(une, 'Mois de janvier') == 'Mois de janvier 600,00 €'

    assert 'Aucun paiement enregistré pour cette année' not in app_test.get(URL_AN).get_data(as_text=True)

def test_bord_arriere_d_un_centime_versement_d_un_centime_route(db_test, app_test, moteur_pdf, doc_brut, request):
    """Documentation retirée de la version publique."""
    _un_mois(db_test, 1, ouverture=1)
    _borner(db_test)
    brut = doc_brut(1)
    if _est_pdf(request):

        assert _titre_v4g(brut) == 'Reçu de paiement partiel de janvier 2026'
        assert _arriere_v4g(brut, '0,01 €')
        assert _bilan(brut)[3] == '0,01 €'
    else:
        assert _h1(brut) == 'REÇU DE VERSEMENT'
        assert _p(brut, 'versement-arriere') == "Versement imputé sur l'arriéré antérieur : 0,01 €"
        assert _cellules(brut, 'Somme reçue') == ['Somme reçue', '0,01 €']
    for url, pdf in GROUPES:
        groupe = _brut_groupe(app_test, moteur_pdf, url, pdf)
        attendu = ARRIERE_T_V4G + '0,01 €' if _est_trim(url) else "Versement imputé sur l'arriéré antérieur : 0,01 €"
        assert _p(groupe, 'versement-arriere') == attendu, url
