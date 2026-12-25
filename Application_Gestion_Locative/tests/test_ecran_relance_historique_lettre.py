"""Documentation retirée de la version publique."""
import re
import sqlite3
from datetime import date, timedelta

from bs4 import BeautifulSoup

from database import DELAIS_RELANCE

LOC = 'loc_hl_a'

def _semer(db_path, id_loc=LOC, solde_ouverture=0):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('soc_hl', 'SCI HL', 0)")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
                 "surface_m2, archive) VALUES (?, 'soc_hl', '1 rue HL', 60000, 5000, 40.0, 0)", (f'bien_{id_loc}',))
    conn.execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
                 "date_entree_bail, date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
                 "solde_ouverture, solde_report, email_contact) "
                 "VALUES (?, ?, ?, '2025-01-01', '2027-12-31', 'Actif', 60000, 5000, ?, 0, 'hl@example.com')",
                 (id_loc, f'Locataire {id_loc}', f'bien_{id_loc}', solde_ouverture))

    conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                 "charges_appelees, total_appele, total_encaisse_reel, report_mois_precedent, statut_paiement, "
                 "archive) VALUES (?, '2026-08', ?, 60000, 5000, 65000, 20000, 0, 'Partiel', 0)",
                 (f'fx1_{id_loc}', id_loc))

    conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                 "charges_appelees, total_appele, total_encaisse_reel, report_mois_precedent, statut_paiement, "
                 "archive) VALUES (?, '2026-09', ?, 60000, 5000, 110000, 0, 45000, 'Impayé', 0)",
                 (f'fx2_{id_loc}', id_loc))
    conn.commit()
    conn.close()

def _relance(db_path, id_loc, jours_avant):
    d = (date.today() - timedelta(days=jours_avant)).isoformat()
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO communications (id_locataire, date_communication, type_communication, objet, statut) "
                 "VALUES (?, ?, 'Relance email', 'Relance test', 'Envoyé')", (id_loc, d))
    conn.commit()
    conn.close()

def _page(app_test, id_loc=LOC):
    rep = app_test.get(f'/relances/{id_loc}')
    assert rep.status_code == 200
    html = rep.get_data(as_text=True)
    return BeautifulSoup(html, 'html.parser'), html

def _centimes(page, testid):
    return [int(e['data-centimes']) for e in page.select(f'[data-testid="{testid}"]')]

def test_somme_des_reste_egale_total_du_au_centime(app_test, db_test):
    _semer(db_test)
    page, _ = _page(app_test)
    restes = _centimes(page, 'reste-periode')
    total = _centimes(page, 'total-du')
    assert total == [110000]
    assert restes == [45000, 65000]
    assert sum(restes) == total[0]
    assert page.select('[data-testid="ligne-report"]') == []

def test_ligne_report_distincte_rend_la_somme_exacte(app_test, db_test):

    _semer(db_test, solde_ouverture=10000)
    page, _ = _page(app_test)
    total = _centimes(page, 'total-du')[0]
    assert total == 120000
    assert page.select('[data-testid="ligne-report"]') == []
    assert page.select('[data-testid="ligne-arriere"]') == []
    assert _centimes(page, 'reste-periode') == [55000, 65000]
    assert sum(_centimes(page, 'reste-periode')) == total

def test_pdf_meme_regle_sans_double_compte(app_test, db_test):
    from flask import render_template
    from routes.locatif.relances import lignes_periodes_relance
    from database import get_montant_du_et_detail
    _semer(db_test)
    detail = get_montant_du_et_detail(LOC)
    periodes = lignes_periodes_relance(detail)
    assert [l['reste'] for l in periodes['lignes']] == [45000, 65000]
    assert sum(l['reste'] for l in periodes['lignes']) + periodes['arriere'] == detail['montant_total_centimes']
    with app_test.application.test_request_context('/'):
        html = render_template('relance_pdf.html', loc={'identite_complete': 'X', 'adresse_complete': 'Y'},
                               flux_impayes=detail['flux_impayes'], periodes=periodes,
                               montant_total=detail['montant_total_centimes'], today='01/01/2026',
                               palier=1, paliers_impayes={}, qr_base64=None, code_verification=None)
    texte = re.sub(r'[\s \xa0]+', ' ', BeautifulSoup(html, 'html.parser').get_text(' '))
    assert '450,00' in texte and '650,00' in texte and 'Total dû' in texte
    assert texte.count('1 100,00') == 1

def test_sans_relance_message_et_possible_aujourdhui(app_test, db_test):
    _semer(db_test)
    page, _ = _page(app_test)
    assert page.select_one('[data-testid="relance-historique-vide"]').get_text(strip=True) == 'Aucune relance envoyée'
    assert page.select('[data-testid="relance-historique-ligne"]') == []
    assert "possible aujourd'hui" in page.select_one('[data-testid="relance-recommandation"]').get_text()

def test_historique_recent_en_haut_avec_palier_et_canal(app_test, db_test):
    _semer(db_test)
    _relance(db_test, LOC, 20)
    _relance(db_test, LOC, 3)
    page, _ = _page(app_test)
    lignes = page.select('[data-testid="relance-historique-ligne"]')
    assert len(lignes) == 2
    d_recent = (date.today() - timedelta(days=3)).strftime('%d/%m/%Y')
    d_ancien = (date.today() - timedelta(days=20)).strftime('%d/%m/%Y')
    assert d_recent in lignes[0].get_text() and d_ancien in lignes[1].get_text()
    assert '2 — Relance insistante' in lignes[0].get_text() and '1 — Relance amiable' in lignes[1].get_text()
    assert 'E-mail' in lignes[0].get_text()

def test_prochaine_date_identique_ecran_et_liste(app_test, db_test):
    _semer(db_test)
    _relance(db_test, LOC, 20)
    _relance(db_test, LOC, 3)
    attendue = (date.today() - timedelta(days=3) + timedelta(days=DELAIS_RELANCE[2])).strftime('%d/%m/%Y')
    page, _ = _page(app_test)
    reco = page.select_one('[data-testid="relance-possible"]').get_text()
    assert reco == f'possible dès le {attendue}'
    liste = app_test.get('/relances')
    assert liste.status_code == 200
    texte_liste = BeautifulSoup(liste.get_data(as_text=True), 'html.parser').get_text(' ')
    assert attendue in texte_liste

def test_lettre_est_une_feuille_blanche_independante_du_theme(app_test, db_test):
    _semer(db_test)
    page, html = _page(app_test)
    assert page.html['data-theme'] == 'dark'
    feuille = page.select_one('.lettre-papier')
    assert feuille is not None and feuille['data-bs-theme'] == 'light'
    css = ''.join(s.get_text() for s in page.select('style'))
    assert re.search(r'\.lettre-papier\s*\{[^}]*background:#fff', css)
    assert re.search(r'\.lettre-papier\s*\{[^}]*color:#000', css)
    assert '@media print' in css

    assert feuille.select_one('[data-testid="lettre-tableau"]') is not None
    assert feuille.select_one('.lp-dest') is not None
    for classe in ('bg-light', 'table-light', 'table-warning', 'text-muted', 'text-danger', 'card'):
        assert feuille.select(f'.{classe}') == [], classe
    assert page.select_one('[data-testid="relance-historique"]').find_parent(class_='lettre-papier') is None

def test_un_seul_lien_retour(app_test, db_test):
    _semer(db_test)
    page, html = _page(app_test)
    assert html.count('class="un-retour"') <= 1
    assert page.select('.no-print a.btn-outline-secondary') == []

def test_css_impression_ne_coupe_aucun_contenu(app_test, db_test):
    _semer(db_test)
    page, _ = _page(app_test)
    css = next(s.get_text() for s in page.select('style') if '.lettre-papier' in s.get_text())
    imprime = css[css.index('@media print'):].replace(' ', '')
    assert 'overflow:hidden' not in imprime
    assert 'height:297mm' not in imprime
    assert 'margin:15mm' in imprime
    assert 'break-inside:avoid' in imprime

def test_email_relance_lignes_s_additionnent_au_total_du(app_test, db_test, monkeypatch):
    import email
    import re as _re
    import routes.locatif.relances as rel
    _semer(db_test, solde_ouverture=10000)
    envoyes = []

    class _FauxSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def ehlo(self): pass
        def starttls(self): pass
        def login(self, *a): pass
        def sendmail(self, de, a, msg): envoyes.append(msg)

    monkeypatch.setattr(rel, 'get_parametres_smtp', lambda: {
        'smtp_host': 'h', 'smtp_user': 'u', 'smtp_from': 'exemple13@example.invalid', 'smtp_port': 587, 'smtp_password': 'x'})
    monkeypatch.setattr(rel.smtplib, 'SMTP', _FauxSMTP)
    monkeypatch.setattr(rel, 'rendre_template_email', lambda *a, **k: None)
    app_test.post(f'/relances/{LOC}/email')
    assert len(envoyes) == 1
    msg = email.message_from_string(envoyes[0])
    corps = ''
    for part in msg.walk():
        if part.get_content_type() == 'text/plain':
            corps += part.get_payload(decode=True).decode('utf-8')
    montants = [float(m) for m in _re.findall(r'^\s*- .*?: (-?\d+\.\d\d) €', corps, _re.M)]

    assert montants == [550.0, 650.0]
    assert round(sum(montants) * 100) == 120000
    assert 'Report des périodes antérieures' not in corps

def test_mois_sans_loyer_ni_charges_propres_ne_reprend_pas_le_chaine(db_test):
    from routes.locatif.relances import lignes_periodes_relance
    from database import get_montant_du_et_detail
    _semer(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE flux_financiers SET loyer_hc_appele=0, charges_appelees=0 WHERE id_transaction=?",
                 (f'fx2_{LOC}',))
    conn.commit()
    conn.close()
    detail = get_montant_du_et_detail(LOC)
    p = lignes_periodes_relance(detail)

    assert [l['appele'] for l in p['lignes']] == [65000]
    assert sum(l['reste'] for l in p['lignes']) + p['arriere'] == detail['montant_total_centimes'] == 45000
