"""Documentation retirée de la version publique."""
import re
import sqlite3
from datetime import date, timedelta
from html import unescape
from html.parser import HTMLParser

import pytest

from db import journal_clotures as jc

SOC = 'SCI-H32'
LOC = 'LOC-H32'
BIEN = 'BIEN-H32'
LOYER = 70000
CHARGES = 8000
TOTAL = LOYER + CHARGES
SIXANTE = 46800
RESTE = TOTAL - SIXANTE
Q_211_2025 = SIXANTE * LOYER // TOTAL
Q_211_2026 = LOYER - Q_211_2025

@pytest.fixture(autouse=True)
def _jour_de_decision(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(jc, 'aujourdhui_defaut', lambda: '2026-03-15')

@pytest.fixture
def client(app_test, db_test):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db_test)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive) "
              "VALUES (?, 'SCI H32 Test', 'IR', 0)", (SOC,))
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
              "surface_m2, statut_bien, archive) VALUES (?, ?, '1 rue du Test', ?, ?, 40.0, 'Loué', 0)",
              (BIEN, SOC, LOYER, CHARGES))
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
              "date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, "
              "loyer_hc_indexe, charges_actuelles) "
              "VALUES (?, 'Locataire H32', ?, '2025-01-01', '', 'Actif', ?, ?, 0, ?, ?)",
              (LOC, BIEN, LOYER, CHARGES, LOYER, CHARGES))
    c.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) "
              "VALUES ('annee_plancher_saisie', '2025', '')")
    c.commit()
    c.close()
    app_test.db_path = db_test
    return app_test

def sql(client, req, params=()):
    c = sqlite3.connect(client.db_path)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(req, params).fetchall()]
    finally:
        c.close()

def ecrire(client, req, params=()):
    c = sqlite3.connect(client.db_path)
    c.execute(req, params)
    c.commit()
    c.close()

def flux(client, id_tr):
    r = sql(client, "SELECT * FROM flux_financiers WHERE id_transaction=?", (id_tr,))
    return r[0] if r else None

def lignes(client, id_tr):
    return sql(client, "SELECT * FROM flux_paiements_details WHERE id_transaction=? ORDER BY id", (id_tr,))

def details(client, id_tr):
    return [(d['date_paiement'], d['montant_paye']) for d in lignes(client, id_tr)]

def references(client, id_tr):
    return [d['reference_paiement'] for d in lignes(client, id_tr)]

def journal(client, id_tr, type_action):
    return sql(client, "SELECT * FROM journal_audit WHERE entite_id=? AND type_action=? ORDER BY id_action",
               (id_tr, type_action))

def etat(client, id_tr):
    """Documentation retirée de la version publique."""
    return (flux(client, id_tr), lignes(client, id_tr))

def fiscal(annee):
    from db.fiscal import get_synthese_2044, get_synthese_2072
    s44 = get_synthese_2044(SOC, annee)
    s72 = get_synthese_2072(SOC, annee)
    a_conf = s44.get('encaissements_a_confirmer') or {}
    return {
        '211': s44['lignes']['211']['montant'],
        '2072_l1': s72['lignes']['1']['montant'],
        'a_confirmer': a_conf.get('nb', 0),
        'motifs': a_conf.get('motifs', {}),
        'excedent': (s44.get('trop_percus') or {}).get('excedent', 0),
    }

def flashes(client):
    with client.session_transaction() as s:
        return [(c, m) for c, m in s.pop('_flashes', [])]

def textes(flash_list, categorie=None):
    return ' | '.join(m for c, m in flash_list if categorie in (None, c))

def ajouter(client, id_tr, mois, encaisse, date_enc):
    rep = client.post('/flux/ajouter', data={
        'id_transaction': id_tr, 'mois_facturation': mois, 'id_locataire': LOC,
        'loyer_hc_appele': f'{LOYER/100:.2f}', 'charges_appelees': f'{CHARGES/100:.2f}',
        'total_appele_display': f'{TOTAL/100:.2f}',
        'total_encaisse_reel': f'{encaisse/100:.2f}' if encaisse else '',
        'date_encaissement': date_enc, 'type_document': 'Quittance', 'notes_paiement': ''})
    assert rep.status_code == 302, flashes(client)
    flashes(client)

def paiement(client, id_tr, montant, date_p):
    page = client.get(f'/flux/{id_tr}/paiement').get_data(as_text=True)
    jeton = re.search(r'name="soumission_paiement" value="([0-9a-f]{32})"', page).group(1)
    rep = client.post(f'/flux/{id_tr}/paiement', data={
        'montant': f'{montant/100:.2f}', 'date_paiement': date_p, 'mode_paiement': 'Virement',
        'reference_paiement': '', 'notes': '', 'soumission_paiement': jeton})
    assert rep.status_code == 302
    return flashes(client)

def champs_modifier(client, id_tr, **changements):
    f = flux(client, id_tr)
    champs = {
        'mois_facturation': f['mois_facturation'], 'id_locataire': f['id_locataire'],
        'loyer_hc_appele': f"{f['loyer_hc_appele']/100:.2f}", 'charges_appelees': f"{f['charges_appelees']/100:.2f}",
        'total_appele_display': f"{f['total_appele']/100:.2f}",
        'total_encaisse_reel': f"{f['total_encaisse_reel']/100:.2f}" if f['total_encaisse_reel'] else '',
        'date_encaissement': f['date_encaissement'] or '', 'type_document': f['type_document'] or 'Quittance',
        'notes_paiement': f['notes_paiement'] or ''}
    champs.update(changements)
    return champs

def modifier_brut(client, id_tr, **changements):
    """Documentation retirée de la version publique."""
    rep = client.post(f'/flux/{id_tr}/modifier', data=champs_modifier(client, id_tr, **changements))
    if rep.status_code == 200:
        return rep, alertes(rep.get_data(as_text=True))
    return rep, flashes(client)

def modifier(client, id_tr, **changements):
    rep, _fl = modifier_brut(client, id_tr, **changements)
    assert rep.status_code == 302
    return rep

def flux_ancien(client, id_tr, mois, encaisse, date_enc, appele=TOTAL, report=0):
    """Documentation retirée de la version publique."""
    ecrire(client, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                   "charges_appelees, total_appele, total_encaisse_reel, date_encaissement, solde_comptable, "
                   "statut_paiement, type_document, report_mois_precedent) VALUES (?,?,?,?,?,?,?,?,?,?,'Quittance',?)",
           (id_tr, mois, LOC, LOYER, CHARGES, appele, encaisse, date_enc, appele - encaisse,
            'Partiel' if encaisse < appele else 'Soldé', report))

def ligne_sql(client, id_tr, date_p, montant, reference='', notes=''):
    ecrire(client, "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, "
                   "mode_paiement, reference_paiement, notes) VALUES (?,?,?,'',?,?)",
           (id_tr, date_p, montant, reference, notes))

def repondre_si_question(client, rep):
    """Documentation retirée de la version publique."""
    from tests.ec1a_outils import formulaires_rendus
    from werkzeug.datastructures import MultiDict
    page = rep.get_data(as_text=True)
    formes = [c for _, c in formulaires_rendus(page) if any(n.startswith('jeton__') for n, _ in c)]
    if rep.status_code != 200 or not formes:
        return rep
    action = [a for a, c in formulaires_rendus(page) if any(n.startswith('jeton__') for n, _ in c)][0]
    champs = [(n, v) for n, v in formes[0] if not n.startswith('reponse__')]
    champs += [('reponse__' + n[len('jeton__'):], 'pas_deposee') for n, _ in champs if n.startswith('jeton__')]
    return client.post(action, data=MultiDict(champs))

def corriger(client, id_tr, id_detail, montant, date_p):
    rep = client.post(f'/flux/{id_tr}/paiement/{id_detail}/corriger',
                      data={'montant': f'{montant/100:.2f}' if isinstance(montant, int) else montant,
                            'date_paiement': date_p})
    rep = repondre_si_question(client, rep)
    return rep.status_code, flashes(client)

def supprimer(client, id_tr, id_detail):
    rep = client.post(f'/flux/{id_tr}/paiement/{id_detail}/supprimer')
    rep = repondre_si_question(client, rep)
    return rep.status_code, flashes(client)

def dater(client, id_tr, montant, date_p):
    rep = client.post(f'/flux/{id_tr}/paiement/dater',
                      data={'montant': f'{montant/100:.2f}' if isinstance(montant, int) else montant,
                            'date_paiement': date_p})
    rep = repondre_si_question(client, rep)
    return rep.status_code, flashes(client)

def recaler(client, id_tr):
    rep = client.post(f'/flux/{id_tr}/paiement/recaler')
    rep = repondre_si_question(client, rep)
    return rep.status_code, flashes(client)

def reussi(resultat):
    """Documentation retirée de la version publique."""
    statut, fl = resultat
    assert statut == 302, fl
    assert not [m for c, m in fl if c == 'danger'], fl
    return fl

def refuse(client, id_tr, geste, *args):
    """Documentation retirée de la version publique."""
    avant = etat(client, id_tr)
    journal_avant = len(sql(client, "SELECT * FROM journal_audit"))
    statut, fl = geste(client, id_tr, *args)
    assert statut == 302
    erreurs = textes(fl, 'danger')
    assert erreurs, fl
    assert etat(client, id_tr) == avant
    assert len(sql(client, "SELECT * FROM journal_audit")) == journal_avant
    return erreurs

def page_paiement(client, id_tr):
    rep = client.get(f'/flux/{id_tr}/paiement')
    assert rep.status_code == 200
    return rep.get_data(as_text=True)

def compact(html):
    """Documentation retirée de la version publique."""
    sans = re.sub(r'<(script|style)\b.*?</\1>', ' ', html, flags=re.S)
    sans = re.sub(r'<[^>]+>', ' ', sans)
    return ' '.join(unescape(sans).split())

def alertes(html):
    """Documentation retirée de la version publique."""
    return [(m.group(1), compact(m.group(2))) for m in re.finditer(
        r'<div class="alert alert-(\w+) alert-dismissible[^>]*>(.*?)</div>', html, flags=re.S)]

class _Formulaire(HTMLParser):
    """Documentation retirée de la version publique."""

    def __init__(self, action_contient):
        super().__init__()
        self.cible = action_contient
        self.dans = False
        self.champs = {}
        self.types = {}
        self._select = None
        self._textarea = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'form':
            self.dans = (a.get('action') or '') == self.cible and a.get('method', '').lower() == 'post'
        if not self.dans:
            return
        if tag == 'input' and a.get('name') and a.get('type') not in ('submit', 'file', 'button'):
            self.champs[a['name']] = a.get('value', '')
            self.types[a['name']] = a.get('type', 'text')
        elif tag == 'select' and a.get('name'):
            self._select = a['name']
            self.champs.setdefault(self._select, '')
        elif tag == 'option' and self._select and 'selected' in a:
            self.champs[self._select] = a.get('value', '')
        elif tag == 'textarea' and a.get('name'):
            self._textarea = a['name']
            self.champs[self._textarea] = ''

    def handle_data(self, data):
        if self._textarea:
            self.champs[self._textarea] += data

    def handle_endtag(self, tag):
        if tag == 'select':
            self._select = None
        elif tag == 'textarea':
            self._textarea = None
        elif tag == 'form':
            self.dans = False

def formulaire(html, action_contient):
    p = _Formulaire(action_contient)
    p.feed(html)
    return p

def test_g1_corriger_la_ligne_recalcule_l_encaisse_le_statut_et_la_211(client):
    ajouter(client, 'Q-2026-04', '2026-04', 780000, '2026-04-05')
    assert fiscal(2026)['211'] == 700000
    id_ligne = lignes(client, 'Q-2026-04')[0]['id']
    reussi(corriger(client, 'Q-2026-04', id_ligne, TOTAL, '2026-04-05'))
    assert details(client, 'Q-2026-04') == [('2026-04-05', TOTAL)]
    f = flux(client, 'Q-2026-04')
    assert (f['total_encaisse_reel'], f['statut_paiement'], f['solde_comptable']) == (TOTAL, 'Soldé', 0)
    assert f['date_encaissement'] == '2026-04-05'
    a26 = fiscal(2026)
    assert (a26['211'], a26['2072_l1'], a26['a_confirmer'], a26['excedent']) == (LOYER, LOYER, 0, 0)

def test_g1_le_journal_garde_l_avant_et_l_apres(client):
    ajouter(client, 'Q-2026-04', '2026-04', 780000, '2026-04-05')
    id_ligne = lignes(client, 'Q-2026-04')[0]['id']
    reussi(corriger(client, 'Q-2026-04', id_ligne, TOTAL, '2026-04-05'))
    j = journal(client, 'Q-2026-04', 'paiement_detail_corrige')
    assert len(j) == 1
    assert '7800.00' in j[0]['description'] and '780.00' in j[0]['description']
    assert j[0]['detail_avant'].startswith('montant=780000, date=2026-04-05, total_encaisse_reel=780000,')
    assert j[0]['detail_apres'].startswith('montant=78000, date=2026-04-05, total_encaisse_reel=78000,')

def test_g1_corriger_la_date_deplace_la_recette_d_une_annee_a_l_autre(client):
    """Documentation retirée de la version publique."""
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2025-04-05')
    assert (fiscal(2025)['211'], fiscal(2026)['211']) == (LOYER, 0)
    id_ligne = lignes(client, 'Q-2026-04')[0]['id']
    reussi(corriger(client, 'Q-2026-04', id_ligne, TOTAL, '2026-04-05'))
    assert (fiscal(2025)['211'], fiscal(2026)['211']) == (0, LOYER)
    assert flux(client, 'Q-2026-04')['date_encaissement'] == '2026-04-05'
    assert fiscal(2026)['a_confirmer'] == 0

def test_g1_corriger_a_la_baisse_laisse_un_reste_du(client):
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2026-04-05')
    id_ligne = lignes(client, 'Q-2026-04')[0]['id']
    reussi(corriger(client, 'Q-2026-04', id_ligne, SIXANTE, '2026-04-05'))
    f = flux(client, 'Q-2026-04')
    assert (f['total_encaisse_reel'], f['statut_paiement'], f['solde_comptable']) == (SIXANTE, 'Partiel', RESTE)

@pytest.mark.parametrize('montant,date_p', [
    ('0', '2026-04-05'), ('-5.00', '2026-04-05'), ('abc', '2026-04-05'), ('', '2026-04-05'),
    ('780.00', ''), ('780.00', '05/04/2026'), ('780.00', '2026-02-30')])
def test_g1_corriger_refuse_un_montant_ou_une_date_invalide(client, montant, date_p):
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2026-04-05')
    id_ligne = lignes(client, 'Q-2026-04')[0]['id']
    refuse(client, 'Q-2026-04', corriger, id_ligne, montant, date_p)

def test_g1_corriger_une_ligne_d_un_autre_loyer_est_refuse(client):
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2026-04-05')
    ajouter(client, 'Q-2026-05', '2026-05', TOTAL, '2026-05-05')
    autre = lignes(client, 'Q-2026-05')[0]['id']
    avant_autre = etat(client, 'Q-2026-05')
    refuse(client, 'Q-2026-04', corriger, autre, SIXANTE, '2026-04-05')
    assert etat(client, 'Q-2026-05') == avant_autre

def test_g1_une_date_future_est_acceptee_avec_avertissement(client):
    """Documentation retirée de la version publique."""
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2026-04-05')
    id_ligne = lignes(client, 'Q-2026-04')[0]['id']
    demain = (date.today() + timedelta(days=1)).isoformat()
    fl = reussi(corriger(client, 'Q-2026-04', id_ligne, TOTAL, demain))
    assert details(client, 'Q-2026-04') == [(demain, TOTAL)]
    assert any(c == 'warning' and 'postérieure à aujourd' in m for c, m in fl), fl

def test_g2_supprimer_la_ligne_reprise_leve_le_trop_percu(client):
    flux_ancien(client, 'Q-2026-04', '2026-04', TOTAL, '2026-06-30')
    paiement(client, 'Q-2026-04', TOTAL, '2026-04-05')
    assert references(client, 'Q-2026-04') == ['Repris à sa date', '']
    assert (fiscal(2026)['211'], fiscal(2026)['excedent']) == (2 * LOYER, TOTAL)
    id_repris = lignes(client, 'Q-2026-04')[0]['id']
    reussi(supprimer(client, 'Q-2026-04', id_repris))
    assert details(client, 'Q-2026-04') == [('2026-04-05', TOTAL)]
    f = flux(client, 'Q-2026-04')
    assert (f['total_encaisse_reel'], f['statut_paiement'], f['date_encaissement']) == (TOTAL, 'Soldé', '2026-04-05')
    a26 = fiscal(2026)
    assert (a26['211'], a26['excedent'], a26['a_confirmer']) == (LOYER, 0, 0)

def test_s1_marquer_paye_puis_detail_est_visible_puis_corrigeable(client):
    """Documentation retirée de la version publique."""
    an = date.today().year
    mois = f'{an}-01'
    ajouter(client, 'Q-S1', mois, 0, '')
    client.post('/flux/Q-S1/marquer_paye')
    flashes(client)
    assert flux(client, 'Q-S1')['total_encaisse_reel'] == TOTAL
    paiement(client, 'Q-S1', TOTAL, f'{an}-01-01')
    assert references(client, 'Q-S1') == ['Repris à sa date', '']
    assert fiscal(an)['excedent'] == TOTAL
    rep, fl = modifier_brut(client, 'Q-S1', total_encaisse_reel='780.00')
    assert rep.status_code == 200 and 'corrigez ou supprimez' in textes(fl, 'danger')
    reussi(supprimer(client, 'Q-S1', lignes(client, 'Q-S1')[0]['id']))
    assert details(client, 'Q-S1') == [(f'{an}-01-01', TOTAL)]
    a = fiscal(an)
    assert (a['211'], a['excedent'], a['a_confirmer']) == (LOYER, 0, 0)

def etat_p4(client):
    """Documentation retirée de la version publique."""
    flux_ancien(client, 'Q-2025-12', '2025-12', TOTAL, '2026-06-30')
    modifier(client, 'Q-2025-12', total_encaisse_reel='468.00')
    paiement(client, 'Q-2025-12', RESTE, '2026-01-05')

def test_etat_p4_laisse_un_point_a_confirmer(client):
    etat_p4(client)
    assert details(client, 'Q-2025-12') == [('2026-01-05', RESTE)]
    f = flux(client, 'Q-2025-12')
    assert f['total_encaisse_reel'] == TOTAL
    a25 = fiscal(2025)
    assert (a25['211'], a25['a_confirmer']) == (LOYER, 1)
    assert a25['motifs'].get('montant_different') == 1

def test_g3_dater_cree_la_ligne_sans_toucher_a_l_encaisse(client):
    etat_p4(client)
    reussi(dater(client, 'Q-2025-12', SIXANTE, '2025-12-28'))
    assert details(client, 'Q-2025-12') == [('2026-01-05', RESTE), ('2025-12-28', SIXANTE)]
    assert references(client, 'Q-2025-12')[1] == 'Repris à sa date'
    f = flux(client, 'Q-2025-12')
    assert f['total_encaisse_reel'] == TOTAL
    assert (f['statut_paiement'], f['date_encaissement']) == ('Soldé', '2026-01-05')
    a25, a26 = fiscal(2025), fiscal(2026)
    assert (a25['211'], a26['211']) == (Q_211_2025, Q_211_2026)
    assert (a25['2072_l1'], a26['2072_l1']) == (Q_211_2025, Q_211_2026)
    assert (a25['a_confirmer'], a26['a_confirmer']) == (0, 0)
    j = journal(client, 'Q-2025-12', 'paiement_ecart_date')
    assert len(j) == 1 and '468.00' in j[0]['description'] and '2025-12-28' in j[0]['description']
    assert 'nb_details=1' in j[0]['detail_avant'] and 'nb_details=2' in j[0]['detail_apres']

def test_g3_dater_un_flux_ancien_sans_aucun_detail(client):
    flux_ancien(client, 'Q-2025-12', '2025-12', SIXANTE, '2026-06-30')
    assert fiscal(2025)['a_confirmer'] == 1
    reussi(dater(client, 'Q-2025-12', SIXANTE, '2025-12-28'))
    assert details(client, 'Q-2025-12') == [('2025-12-28', SIXANTE)]
    f = flux(client, 'Q-2025-12')
    assert (f['total_encaisse_reel'], f['date_encaissement']) == (SIXANTE, '2025-12-28')
    a25 = fiscal(2025)
    assert (a25['211'], a25['a_confirmer']) == (Q_211_2025, 0)

def test_g3_dater_refuse_un_montant_perime(client):
    """Documentation retirée de la version publique."""
    etat_p4(client)
    erreurs = refuse(client, 'Q-2025-12', dater, 40000, '2025-12-28')
    assert 'Rechargez' in erreurs

def test_g3_dater_refuse_sans_ecart(client):
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2026-04-05')
    erreurs = refuse(client, 'Q-2026-04', dater, TOTAL, '2026-04-05')
    assert 'aucun paiement sans date confirmée' in erreurs

@pytest.mark.parametrize('date_p', ['', '28/12/2025', '2025-02-30', 'abc'])
def test_g3_dater_refuse_une_date_invalide(client, date_p):
    etat_p4(client)
    refuse(client, 'Q-2025-12', dater, SIXANTE, date_p)

def _page_2044(client, annee):
    rep = client.get(f'/fiscal?societe={SOC}&annee={annee}')
    assert rep.status_code == 200
    return rep.get_data(as_text=True)

def _page_2072(client, annee):
    rep = client.get(f'/fiscal/2072/{SOC}?annee={annee}')
    assert rep.status_code == 200
    return rep.get_data(as_text=True)

def _span(html, testid):
    i = html.index(f'data-testid="{testid}"')
    return compact(html[html.index('>', i) + 1:html.index('</span>', i)])

@pytest.mark.parametrize('prefixe,page', [('fiscal-synthese', _page_2044), ('fiscal-2072', _page_2072)],
                         ids=['page_2044', 'page_2072'])
def test_g4_le_geste_imprime_est_suivi_d_effet(client, prefixe, page):
    etat_p4(client)
    html = page(client, 2025)
    assert f'{prefixe}-encaissements-a-confirmer' in html
    geste = _span(html, f'{prefixe}-geste-a-confirmer')
    assert '« Détail paiements »' in geste and '« sans date confirmée »' in geste
    assert 'remettez' not in geste and "l'encaissé à 0" not in geste
    assert 'Marquer payé' not in html.split(f'{prefixe}-encaissements-a-confirmer')[1][:900]

    ecran = compact(page_paiement(client, 'Q-2025-12'))
    assert 'sans date confirmée' in ecran and '468,00 €' in ecran
    reussi(dater(client, 'Q-2025-12', SIXANTE, '2025-12-28'))
    for p in (_page_2044, _page_2072):
        for annee in (2025, 2026):
            h = p(client, annee)
            assert 'encaissements-a-confirmer' not in h, (p.__name__, annee)
            assert 'geste-a-confirmer' not in h

def test_g5_modifier_refuse_l_encaisse_d_un_loyer_a_details(client):
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2026-04-05')
    avant = etat(client, 'Q-2026-04')
    rep, fl = modifier_brut(client, 'Q-2026-04', total_encaisse_reel='200.00')
    assert rep.status_code == 200
    msg = textes(fl, 'danger')
    assert 'corrigez ou supprimez' in msg and '« Détail paiements »' in msg
    assert etat(client, 'Q-2026-04') == avant

def test_g5_modifier_refuse_la_date_d_un_loyer_a_details(client):
    """Documentation retirée de la version publique."""
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2025-04-05')
    avant = etat(client, 'Q-2026-04')
    rep, fl = modifier_brut(client, 'Q-2026-04', date_encaissement='2026-04-05')
    assert rep.status_code == 200 and 'corrigez ou supprimez' in textes(fl, 'danger')
    assert etat(client, 'Q-2026-04') == avant
    assert (fiscal(2025)['211'], fiscal(2026)['211']) == (LOYER, 0)

def test_g5_modifier_efface_la_date_est_aussi_refuse(client):
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2026-04-05')
    avant = etat(client, 'Q-2026-04')
    rep, _fl = modifier_brut(client, 'Q-2026-04', date_encaissement='')
    assert rep.status_code == 200 and etat(client, 'Q-2026-04') == avant

def test_g5_modifier_accepte_les_autres_champs(client):
    """Documentation retirée de la version publique."""
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2026-04-05')
    avant = etat(client, 'Q-2026-04')
    rep, fl = modifier_brut(client, 'Q-2026-04', notes_paiement='une note')
    assert rep.status_code == 302, fl
    f = flux(client, 'Q-2026-04')
    assert f['notes_paiement'] == 'une note'
    assert (f['total_encaisse_reel'], f['date_encaissement']) == (avant[0]['total_encaisse_reel'], '2026-04-05')
    assert lignes(client, 'Q-2026-04') == avant[1]

def test_g5_modifier_sans_detail_reste_ouvert(client):
    """Documentation retirée de la version publique."""
    flux_ancien(client, 'Q-2025-12', '2025-12', SIXANTE, '2025-12-28')
    modifier(client, 'Q-2025-12', total_encaisse_reel='780.00', date_encaissement='2025-12-30')
    f = flux(client, 'Q-2025-12')
    assert (f['total_encaisse_reel'], f['date_encaissement']) == (TOTAL, '2025-12-30')

def test_g5_le_formulaire_rendu_remplace_les_deux_champs_et_se_reposte(client):
    """Documentation retirée de la version publique."""
    ajouter(client, 'Q-2026-04', '2026-04', SIXANTE, '2026-04-05')
    paiement(client, 'Q-2026-04', RESTE, '2026-04-20')
    html = client.get('/flux/Q-2026-04/modifier').get_data(as_text=True)
    t = compact(html)
    assert 'Encaissé 780,00 € (2 paiements)' in t and 'Détail paiements' in t
    assert '/flux/Q-2026-04/paiement' in html
    form = formulaire(html, '/flux/Q-2026-04/modifier')
    assert form.types['total_encaisse_reel'] == 'hidden' and form.types['date_encaissement'] == 'hidden'
    donnees = dict(form.champs)
    donnees['notes_paiement'] = 'repostee'
    rep = client.post('/flux/Q-2026-04/modifier', data=donnees)
    assert rep.status_code == 302, flashes(client)
    f = flux(client, 'Q-2026-04')
    assert (f['notes_paiement'], f['total_encaisse_reel'], f['date_encaissement']) == ('repostee', TOTAL, '2026-04-20')
    assert len(lignes(client, 'Q-2026-04')) == 2

def test_g5_le_formulaire_d_un_loyer_sans_detail_garde_ses_champs_saisissables(client):
    flux_ancien(client, 'Q-2025-12', '2025-12', SIXANTE, '2025-12-28')
    html = client.get('/flux/Q-2025-12/modifier').get_data(as_text=True)
    form = formulaire(html, '/flux/Q-2025-12/modifier')
    assert form.types['total_encaisse_reel'] == 'number' and form.types['date_encaissement'] == 'date'
    assert 'paiements)' not in compact(html)

def etat_g6(client):
    flux_ancien(client, 'Q-2026-04', '2026-04', SIXANTE, '2026-04-05')
    ligne_sql(client, 'Q-2026-04', '2026-04-05', TOTAL)

def test_g6_l_ecran_dit_le_reste_de_loyers_et_signale_l_incoherence(client):
    etat_g6(client)
    t = compact(page_paiement(client, 'Q-2026-04'))

    assert re.search(r'Reste de ce mois 312,00 €', t), t[t.find('Reste de ce mois') - 40:t.find('Reste de ce mois') + 80]
    assert re.search(r'Reste dû à ce jour \(ce mois et les précédents\) 312,00 €', t)
    assert 'entièrement soldé' not in t and "Rien n'est dû" not in t
    assert 'incohérence' in t.lower() and 'Recaler' in t

def test_g6_recaler_met_l_encaisse_sur_la_somme_des_paiements(client):
    etat_g6(client)
    assert fiscal(2026)['a_confirmer'] == 1
    reussi(recaler(client, 'Q-2026-04'))
    f = flux(client, 'Q-2026-04')
    assert (f['total_encaisse_reel'], f['statut_paiement'], f['solde_comptable']) == (TOTAL, 'Soldé', 0)
    assert details(client, 'Q-2026-04') == [('2026-04-05', TOTAL)]
    a26 = fiscal(2026)
    assert (a26['211'], a26['a_confirmer']) == (LOYER, 0)
    j = journal(client, 'Q-2026-04', 'paiement_encaisse_recale')
    assert len(j) == 1 and j[0]['detail_avant'].startswith('total_encaisse_reel=46800,') \
        and j[0]['detail_apres'].startswith('total_encaisse_reel=78000,')

def test_g6_recaler_refuse_sans_incoherence(client):
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2026-04-05')
    refuse(client, 'Q-2026-04', lambda c, i: recaler(c, i))

def test_g6_recaler_refuse_quand_c_est_l_encaisse_qui_depasse(client):
    """Documentation retirée de la version publique."""
    etat_p4(client)
    refuse(client, 'Q-2025-12', lambda c, i: recaler(c, i))

def _ligne_banque(client, id_ligne, date_op, montant):
    ecrire(client, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, "
                   "statut) VALUES (?, ?, ?, 'Virement loyer', ?, 'credit', 'Non rapproché')",
           (id_ligne, SOC, date_op, montant))

def _rapprocher_manuellement(client, id_tr, id_ligne='RB1'):
    ajouter(client, id_tr, '2026-01', 0, '')
    _ligne_banque(client, id_ligne, '2026-01-05', TOTAL)
    rep = client.post(f'/rapprochement/{id_ligne}/matcher', data={'id_transaction': id_tr, 'id_societe': SOC})
    flashes(client)
    assert flux(client, id_tr)['rapproche'] == 1 and details(client, id_tr) == [('2026-01-05', TOTAL)], rep.status_code

@pytest.mark.parametrize('geste', ['corriger', 'supprimer'])
def test_g7_un_flux_rapproche_refuse_le_geste(client, geste):
    _rapprocher_manuellement(client, 'Q-2026-01')
    id_ligne = lignes(client, 'Q-2026-01')[0]['id']
    args = (id_ligne, SIXANTE, '2026-01-05') if geste == 'corriger' else (id_ligne,)
    erreurs = refuse(client, 'Q-2026-01', corriger if geste == 'corriger' else supprimer, *args)
    assert 'annulez' in erreurs.lower() and 'rapprochement' in erreurs.lower()

@pytest.mark.parametrize('geste', ['corriger', 'supprimer', 'dater', 'recaler'])
def test_g7_un_flux_rapproche_sans_ligne_de_banque_refuse_aussi(client, geste):
    """Documentation retirée de la version publique."""
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2026-04-05')
    ecrire(client, "UPDATE flux_financiers SET rapproche=1 WHERE id_transaction='Q-2026-04'")
    id_ligne = lignes(client, 'Q-2026-04')[0]['id']
    appel = {'corriger': (corriger, id_ligne, SIXANTE, '2026-04-05'), 'supprimer': (supprimer, id_ligne),
             'dater': (dater, TOTAL, '2026-04-05'), 'recaler': (lambda c, i: recaler(c, i),)}[geste]
    erreurs = refuse(client, 'Q-2026-04', *appel)
    assert 'annulez' in erreurs.lower()

@pytest.mark.parametrize('geste', ['corriger', 'supprimer'])
def test_g7_une_ligne_de_banque_refuse_le_geste_meme_si_le_flux_n_est_pas_marque_rapproche(client, geste):
    """Documentation retirée de la version publique."""
    _rapprocher_manuellement(client, 'Q-2026-01')
    ecrire(client, "UPDATE flux_financiers SET rapproche=0 WHERE id_transaction='Q-2026-01'")
    id_ligne = lignes(client, 'Q-2026-01')[0]['id']
    args = (id_ligne, SIXANTE, '2026-01-05') if geste == 'corriger' else (id_ligne,)
    erreurs = refuse(client, 'Q-2026-01', corriger if geste == 'corriger' else supprimer, *args)
    assert 'banque' in erreurs.lower() and 'annulez' in erreurs.lower()

def test_g7_apres_l_annulation_du_rapprochement_le_paiement_de_la_banque_est_retire(client):
    """Documentation retirée de la version publique."""
    _rapprocher_manuellement(client, 'Q-2026-01')
    assert references(client, 'Q-2026-01') == ['Rapprochement manuel #RB1']
    rep = client.post('/flux/Q-2026-01/derapprocher')
    flashes(client)
    assert rep.status_code == 302 and flux(client, 'Q-2026-01')['rapproche'] == 0
    assert lignes(client, 'Q-2026-01') == [] and flux(client, 'Q-2026-01')['total_encaisse_reel'] == 0

    assert sql(client, "SELECT statut, id_transaction, id_transaction_matched, score_confiance FROM releve_bancaire "
                       "WHERE id_ligne='RB1'") == [{'statut': 'Non rapproché', 'id_transaction': None,
                                                    'id_transaction_matched': None, 'score_confiance': 0}]

    rep = client.post('/flux/Q-2026-01/marquer_paye', data={'date_encaissement': '2026-01-03'})
    assert rep.status_code == 302
    flashes(client)
    assert details(client, 'Q-2026-01') == [('2026-01-03', TOTAL)]

def test_g7_apres_l_annulation_du_rapprochement_la_ligne_se_corrige(client):
    """Documentation retirée de la version publique."""
    ajouter(client, 'Q-2026-01', '2026-01', 0, '')
    rep = client.post('/flux/Q-2026-01/marquer_paye', data={'date_encaissement': '2026-01-03'})
    assert rep.status_code == 302
    flashes(client)
    assert details(client, 'Q-2026-01') == [('2026-01-03', TOTAL)]
    _ligne_banque(client, 'RB1', '2026-01-05', TOTAL)
    rep = client.post('/rapprochement/RB1/matcher', data={'id_transaction': 'Q-2026-01', 'id_societe': SOC})
    flashes(client)
    assert flux(client, 'Q-2026-01')['rapproche'] == 1 and details(client, 'Q-2026-01') == [('2026-01-05', TOTAL)], rep.status_code
    rep = client.post('/flux/Q-2026-01/derapprocher')
    flashes(client)
    assert rep.status_code == 302 and flux(client, 'Q-2026-01')['rapproche'] == 0
    id_ligne = lignes(client, 'Q-2026-01')[0]['id']
    assert references(client, 'Q-2026-01')[0].startswith('Rapprochement manuel #')
    reussi(corriger(client, 'Q-2026-01', id_ligne, SIXANTE, '2026-01-05'))
    assert details(client, 'Q-2026-01') == [('2026-01-05', SIXANTE)]

def test_g7_l_ecran_n_offre_pas_de_geste_sur_une_ligne_de_banque(client):
    _rapprocher_manuellement(client, 'Q-2026-01')
    html = page_paiement(client, 'Q-2026-01')
    assert '/corriger' not in html and '/supprimer' not in html
    assert 'rapprochement' in compact(html).lower()

def test_g7_l_ecran_marque_la_ligne_de_banque_et_garde_les_gestes_des_autres(client):
    """Documentation retirée de la version publique."""
    _rapprocher_manuellement(client, 'Q-2026-01')
    ecrire(client, "UPDATE flux_financiers SET rapproche=0 WHERE id_transaction='Q-2026-01'")
    ligne_sql(client, 'Q-2026-01', '2026-01-07', 1000)
    id_banque, id_main = (d['id'] for d in lignes(client, 'Q-2026-01'))
    html = page_paiement(client, 'Q-2026-01')
    assert f'/paiement/{id_banque}/corriger' not in html and f'/paiement/{id_banque}/supprimer' not in html
    assert f'/paiement/{id_main}/corriger' in html and f'/paiement/{id_main}/supprimer' in html
    assert 'Banque' in compact(html)

def test_g7_un_loyer_archive_refuse_le_geste(client):
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2026-04-05')
    ecrire(client, "UPDATE flux_financiers SET archive=1 WHERE id_transaction='Q-2026-04'")
    id_ligne = lignes(client, 'Q-2026-04')[0]['id']
    erreurs = refuse(client, 'Q-2026-04', corriger, id_ligne, SIXANTE, '2026-04-05')
    assert 'archivé' in erreurs
    refuse(client, 'Q-2026-04', supprimer, id_ligne)

def test_g1_le_statut_et_le_solde_suivent_la_base_non_ecretee_du_report(client):
    """Documentation retirée de la version publique."""
    flux_ancien(client, 'Q-2026-04', '2026-04', 30000, '2026-04-05', appele=0, report=-100000)

    ecrire(client, "UPDATE locataires SET solde_ouverture=-100000 WHERE id_locataire=?", (LOC,))
    ligne_sql(client, 'Q-2026-04', '2026-04-05', 30000)
    id_ligne = lignes(client, 'Q-2026-04')[0]['id']
    reussi(corriger(client, 'Q-2026-04', id_ligne, 10000, '2026-04-05'))
    f = flux(client, 'Q-2026-04')
    assert f['total_encaisse_reel'] == 10000
    assert f['solde_comptable'] == (LOYER + CHARGES - 100000) - 10000
    assert f['statut_paiement'] == 'Trop-perçu'

def test_g8_supprimer_la_derniere_ligne(client):
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2026-04-05')
    assert fiscal(2026)['211'] == LOYER
    reussi(supprimer(client, 'Q-2026-04', lignes(client, 'Q-2026-04')[0]['id']))
    assert details(client, 'Q-2026-04') == []
    f = flux(client, 'Q-2026-04')
    assert (f['total_encaisse_reel'], f['date_encaissement'], f['solde_comptable']) == (0, None, TOTAL)
    assert f['statut_paiement'] == 'Impayé'
    a26 = fiscal(2026)
    assert (a26['211'], a26['a_confirmer']) == (0, 0)
    j = journal(client, 'Q-2026-04', 'paiement_detail_supprime')
    assert len(j) == 1 and '780.00' in j[0]['description']
    assert 'nb_details=1' in j[0]['detail_avant'] and 'nb_details=0' in j[0]['detail_apres']

def test_g8_supprimer_une_ligne_sur_deux_garde_la_date_la_plus_recente_des_restantes(client):
    ajouter(client, 'Q-2025-12', '2025-12', SIXANTE, '2025-12-28')
    paiement(client, 'Q-2025-12', RESTE, '2026-01-05')
    reussi(supprimer(client, 'Q-2025-12', lignes(client, 'Q-2025-12')[1]['id']))
    f = flux(client, 'Q-2025-12')
    assert (f['total_encaisse_reel'], f['date_encaissement'], f['statut_paiement']) == (SIXANTE, '2025-12-28', 'Partiel')

def test_g9_corriger_propage_le_report_et_recalcule_le_solde_du_locataire(client):
    ajouter(client, 'Q-2025-12', '2025-12', TOTAL, '2025-12-28')
    ajouter(client, 'Q-2026-01', '2026-01', 0, '')
    assert flux(client, 'Q-2026-01')['report_mois_precedent'] == 0
    avant = sql(client, "SELECT solde_report FROM locataires WHERE id_locataire=?", (LOC,))[0]['solde_report']
    assert avant == TOTAL
    reussi(corriger(client, 'Q-2025-12', lignes(client, 'Q-2025-12')[0]['id'], SIXANTE, '2025-12-28'))
    suivant = flux(client, 'Q-2026-01')
    assert suivant['report_mois_precedent'] == RESTE
    assert suivant['total_appele'] == TOTAL + RESTE
    apres = sql(client, "SELECT solde_report FROM locataires WHERE id_locataire=?", (LOC,))[0]['solde_report']
    assert apres == TOTAL + RESTE

def test_g9_supprimer_propage_aussi(client):
    ajouter(client, 'Q-2025-12', '2025-12', TOTAL, '2025-12-28')
    ajouter(client, 'Q-2026-01', '2026-01', 0, '')
    reussi(supprimer(client, 'Q-2025-12', lignes(client, 'Q-2025-12')[0]['id']))
    assert flux(client, 'Q-2026-01')['report_mois_precedent'] == TOTAL

def test_g10_corriger_une_ligne_garde_l_ecart_non_date(client):
    etat_p4(client)
    reussi(corriger(client, 'Q-2025-12', lignes(client, 'Q-2025-12')[0]['id'], 30000, '2026-01-05'))
    f = flux(client, 'Q-2025-12')
    assert f['total_encaisse_reel'] == SIXANTE + 30000
    assert fiscal(2025)['a_confirmer'] == 1

def test_g10_supprimer_la_derniere_ligne_garde_l_ecart_non_date(client):
    etat_p4(client)
    reussi(supprimer(client, 'Q-2025-12', lignes(client, 'Q-2025-12')[0]['id']))
    f = flux(client, 'Q-2025-12')
    assert f['total_encaisse_reel'] == SIXANTE and details(client, 'Q-2025-12') == []

    assert f['date_encaissement'] is None
    assert len(journal(client, 'Q-2025-12', 'encaisse_modifie_sans_date')) == 1

def _x1(client, id_tr, mois, date_saisie, date_ressaisie):
    """Documentation retirée de la version publique."""
    flux_ancien(client, id_tr, mois, SIXANTE, '')
    paiement(client, id_tr, RESTE, date_saisie)
    assert flux(client, id_tr)['date_encaissement'] == date_saisie
    assert journal(client, id_tr, 'encaisse_modifie_sans_date') == []
    reussi(supprimer(client, id_tr, lignes(client, id_tr)[0]['id']))
    f = flux(client, id_tr)
    assert (f['total_encaisse_reel'], f['date_encaissement']) == (SIXANTE, None)
    assert len(journal(client, id_tr, 'encaisse_modifie_sans_date')) == 1
    paiement(client, id_tr, RESTE, date_ressaisie)

def test_x1_supprimer_la_derniere_ligne_puis_ressaisie_ne_reprend_aucune_date_inventee(client):
    _x1(client, 'Q-2025-12', '2025-12', '2025-12-30', '2026-01-05')
    assert details(client, 'Q-2025-12') == [('2026-01-05', RESTE)]
    assert 'Repris à sa date' not in references(client, 'Q-2025-12')
    assert flux(client, 'Q-2025-12')['total_encaisse_reel'] == TOTAL
    a25 = fiscal(2025)
    assert (a25['211'], a25['a_confirmer']) == (LOYER, 1)
    assert a25['motifs'].get('montant_different') == 1
    assert 'sans date confirmée' in compact(page_paiement(client, 'Q-2025-12'))

def test_x1b_meme_cas_dans_la_meme_annee(client):
    _x1(client, 'Q-2026-03', '2026-03', '2026-03-30', '2026-03-31')
    assert details(client, 'Q-2026-03') == [('2026-03-31', RESTE)]
    assert 'Repris à sa date' not in references(client, 'Q-2026-03')
    a26 = fiscal(2026)
    assert (a26['211'], a26['a_confirmer']) == (LOYER, 1)

def test_ecran_aucune_date_pre_remplie(client):
    """Documentation retirée de la version publique."""
    ajouter(client, 'Q-2026-04', '2026-04', SIXANTE, '2026-04-05')
    html = page_paiement(client, 'Q-2026-04')
    form = formulaire(html, '/flux/Q-2026-04/paiement')
    assert form.champs['date_paiement'] == ''
    assert date.today().isoformat() not in html

def test_ecran_montre_l_ecart_sans_date_confirmee_et_le_geste(client):
    etat_p4(client)
    html = page_paiement(client, 'Q-2025-12')
    t = compact(html)
    assert 'sans date confirmée' in t and '468,00 €' in t
    form = formulaire(html, '/flux/Q-2025-12/paiement/dater')
    assert form.champs['montant'] == '468.00' and form.champs['date_paiement'] == ''
    assert form.types['date_paiement'] == 'date'

    id_ligne = lignes(client, 'Q-2025-12')[0]['id']
    assert f'/flux/Q-2025-12/paiement/{id_ligne}/corriger' in html
    assert f'/flux/Q-2025-12/paiement/{id_ligne}/supprimer' in html

    donnees = dict(form.champs)
    donnees['date_paiement'] = '2025-12-28'
    rep = repondre_si_question(client, client.post('/flux/Q-2025-12/paiement/dater', data=donnees))
    assert rep.status_code == 302 and ('2025-12-28', SIXANTE) in details(client, 'Q-2025-12'), flashes(client)

def test_ecran_un_flux_coherent_n_affiche_ni_ecart_ni_incoherence(client):
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2026-04-05')
    t = compact(page_paiement(client, 'Q-2026-04'))
    assert 'sans date confirmée' not in t and 'incohérence' not in t.lower()

    assert "Rien n'est dû à ce jour : ce versement sera imputé sur les mois suivants." in t and 'entièrement soldé' not in t

def test_n1_modifier_sans_nouvelle_date_ne_donne_pas_sa_date_aux_euros_ajoutes(client):
    """Documentation retirée de la version publique."""
    flux_ancien(client, 'Q-2025-12', '2025-12', 30000, '2025-12-28')
    modifier(client, 'Q-2025-12', total_encaisse_reel='600.00')
    assert len(journal(client, 'Q-2025-12', 'encaisse_modifie_sans_date')) == 1
    paiement(client, 'Q-2025-12', 18000, '2026-01-05')
    assert details(client, 'Q-2025-12') == [('2026-01-05', 18000)]
    assert 'Repris à sa date' not in references(client, 'Q-2025-12')
    f = flux(client, 'Q-2025-12')
    assert f['total_encaisse_reel'] == TOTAL
    a25 = fiscal(2025)
    assert (a25['211'], a25['a_confirmer']) == (LOYER, 1)
    t = compact(page_paiement(client, 'Q-2025-12'))
    assert 'sans date confirmée' in t and '600,00 €' in t

    reussi(dater(client, 'Q-2025-12', 60000, '2025-12-28'))
    part_2025 = 60000 * LOYER // TOTAL
    assert (fiscal(2025)['211'], fiscal(2026)['211']) == (part_2025, LOYER - part_2025)
    assert fiscal(2025)['a_confirmer'] == 0

def test_n1_temoin_modifier_sans_changer_l_encaisse_laisse_l_ecart_repris_a_sa_date(client):
    """Documentation retirée de la version publique."""
    flux_ancien(client, 'Q-2025-12', '2025-12', SIXANTE, '2025-12-28')
    modifier(client, 'Q-2025-12', notes_paiement='juste une note')
    assert journal(client, 'Q-2025-12', 'encaisse_modifie_sans_date') == []
    paiement(client, 'Q-2025-12', RESTE, '2026-01-05')
    assert details(client, 'Q-2025-12') == [('2025-12-28', SIXANTE), ('2026-01-05', RESTE)]
    assert (fiscal(2025)['211'], fiscal(2026)['211']) == (Q_211_2025, Q_211_2026)

def test_n3_une_date_future_n_est_jamais_une_preuve(client):
    """Documentation retirée de la version publique."""
    aujourd_hui = date.today()
    demain = aujourd_hui + timedelta(days=1)
    mois = f'{demain.year}-01'
    flux_ancien(client, 'Q-FUT', mois, SIXANTE, demain.isoformat())
    fl = paiement(client, 'Q-FUT', RESTE, aujourd_hui.isoformat())
    assert details(client, 'Q-FUT') == [(aujourd_hui.isoformat(), RESTE)]
    assert 'Repris à sa date' not in references(client, 'Q-FUT')
    assert not any('repris à sa date' in m for _c, m in fl), fl
    assert flux(client, 'Q-FUT')['date_encaissement'] == aujourd_hui.isoformat()
    assert 'sans date confirmée' in compact(page_paiement(client, 'Q-FUT'))

def test_n3_temoin_une_date_passee_de_la_meme_annee_est_reprise(client):
    hier = date.today() - timedelta(days=1)
    mois = f'{hier.year}-01'
    flux_ancien(client, 'Q-PAS', mois, SIXANTE, hier.isoformat())
    paiement(client, 'Q-PAS', RESTE, date.today().isoformat())
    assert references(client, 'Q-PAS')[0] == 'Repris à sa date'
    assert details(client, 'Q-PAS')[0] == (hier.isoformat(), SIXANTE)

def test_n11_s3_la_faute_de_frappe_ne_revient_pas_dans_la_211(client):
    """Documentation retirée de la version publique."""
    ajouter(client, 'Q-2026-04', '2026-04', 780000, '2026-04-05')
    rep, fl = modifier_brut(client, 'Q-2026-04', total_encaisse_reel='468.00')
    assert rep.status_code == 200 and 'corrigez ou supprimez' in textes(fl, 'danger')
    assert flux(client, 'Q-2026-04')['total_encaisse_reel'] == 780000
    reussi(corriger(client, 'Q-2026-04', lignes(client, 'Q-2026-04')[0]['id'], SIXANTE, '2026-04-05'))
    paiement(client, 'Q-2026-04', RESTE, '2026-04-20')
    f = flux(client, 'Q-2026-04')
    assert f['total_encaisse_reel'] == TOTAL and details(client, 'Q-2026-04') == [
        ('2026-04-05', SIXANTE), ('2026-04-20', RESTE)]
    a26 = fiscal(2026)
    assert (a26['211'], a26['a_confirmer'], a26['excedent']) == (LOYER, 0, 0)

def test_marquer_paye_le_message_de_repli_pointe_vers_detail_paiements(client):
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2026-04-05')
    client.post('/flux/Q-2026-04/marquer_paye')
    msg = textes(flashes(client), 'warning')

    assert 'déjà couvert par les paiements imputés' in msg
    assert '« Détail paiements »' in msg and 'corrigez le montant encaissé' not in msg

def _auto_sans_date(db_test, monkeypatch, date_operation, mois):
    from db.operations import tenter_rapprochement_auto
    appels = []
    monkeypatch.setattr('db.loyers.ajouter_paiement_detail',
                        lambda *a, **k: appels.append((a, k)) or 'Partiel')
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive) "
                     "VALUES ('SOC_RB', 'Societe RB', 'SCI', 'IR', 0)")
        conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                     "VALUES ('BIEN_RB', 'SOC_RB', '2 rue Test', 35, 0)")
        conn.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
                     "statut_locataire, archive) VALUES ('LOC_RB', 'Marc Petit', 'BIEN_RB', 'Actif', 0)")
        conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, total_appele, "
                     "total_encaisse_reel, statut_paiement, rapproche) VALUES ('FLUX_RB', ?, 'LOC_RB', 90000, "
                     "30000, 'En attente', 0)", (mois,))
        conn.execute("INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, "
                     "sens, statut) VALUES ('RB1', 'SOC_RB', ?, 'Virement loyer', 30000, 'credit', "
                     "'Non rapproché')", (date_operation,))
        conn.commit()
        res = tenter_rapprochement_auto(conn, id_societe='SOC_RB')
        ligne = dict(conn.execute("SELECT * FROM releve_bancaire WHERE id_ligne='RB1'").fetchone())
        fl = dict(conn.execute("SELECT * FROM flux_financiers WHERE id_transaction='FLUX_RB'").fetchone())
    finally:
        conn.close()
    return res, appels, ligne, fl

@pytest.mark.parametrize('date_operation,mois', [('', ''), ('2026-01', '2026-01'), ('2026-01-5', '2026-01')])
def test_c_rapprochement_auto_sans_date_iso_ne_rapproche_pas(db_test, monkeypatch, date_operation, mois):
    res, appels, ligne, fl = _auto_sans_date(db_test, monkeypatch, date_operation, mois)
    assert appels == []
    assert ligne['statut'] == 'Non rapproché' and not ligne['id_transaction']
    assert fl['rapproche'] == 0
    assert res['total'] == 0 and res['exact'] == 0
    refus = res['lignes_refusees_sans_date']
    assert len(refus) == 1 and refus[0]['id_ligne'] == 'RB1'
    assert 'date' in refus[0]['motif'].lower()
    assert res['details'] == [] and res['paiements_auto_echecs'] == 0

def test_c_temoin_rapprochement_auto_avec_date_iso_rapproche_et_ecrit_le_detail(db_test, monkeypatch):
    res, appels, ligne, fl = _auto_sans_date(db_test, monkeypatch, '2026-01-05', '2026-01')
    assert res['total'] == 1 and fl['rapproche'] == 1 and ligne['statut'] == 'Rapproché'
    assert len(appels) == 1 and appels[0][0][1] == '2026-01-05'
    assert res['lignes_refusees_sans_date'] == []

@pytest.mark.parametrize('date_op', ['2026-01', '05.01.26', ''])
def test_x2_rapprochement_manuel_sans_date_iso_complete_est_refuse_sans_effet(client, date_op):
    ajouter(client, 'Q-2026-01', '2026-01', 0, '')
    _ligne_banque(client, 'RB1', date_op, TOTAL)
    avant = etat(client, 'Q-2026-01')
    ligne_avant = sql(client, "SELECT * FROM releve_bancaire WHERE id_ligne='RB1'")
    rep = client.post('/rapprochement/RB1/matcher', data={'id_transaction': 'Q-2026-01', 'id_societe': SOC})
    msgs = textes(flashes(client))
    assert rep.status_code == 302
    assert 'paiement enregistré' not in msgs
    assert 'Virement de' not in msgs
    assert etat(client, 'Q-2026-01') == avant
    assert flux(client, 'Q-2026-01')['rapproche'] == 0
    assert sql(client, "SELECT * FROM releve_bancaire WHERE id_ligne='RB1'") == ligne_avant
    if date_op == '2026-01':
        assert 'Détail paiements' in msgs and 'Réimportez' in msgs

def test_x2_le_message_ne_promet_pas_un_paiement_quand_aucun_n_est_ecrit(client):
    """Documentation retirée de la version publique."""
    ajouter(client, 'Q-2026-01', '2026-01', 0, '')
    _ligne_banque(client, 'RB1', '2026-01-05', 0)
    client.post('/rapprochement/RB1/matcher', data={'id_transaction': 'Q-2026-01', 'id_societe': SOC})
    msgs = textes(flashes(client))
    assert 'Ligne rapprochée.' in msgs and 'paiement enregistré' not in msgs and 'Virement de' not in msgs
    assert details(client, 'Q-2026-01') == []

def test_x2_temoin_rapprochement_manuel_avec_date_iso_dit_paiement_enregistre(client):
    ajouter(client, 'Q-2026-01', '2026-01', 0, '')
    _ligne_banque(client, 'RB1', '2026-01-05', TOTAL)
    client.post('/rapprochement/RB1/matcher', data={'id_transaction': 'Q-2026-01', 'id_societe': SOC})
    msgs = textes(flashes(client))
    assert 'Virement de' in msgs and 'rapproché : janvier 2026' in msgs
    assert details(client, 'Q-2026-01') == [('2026-01-05', TOTAL)]

def test_x3_le_recapitulatif_affiche_les_lignes_non_rapprochees_faute_de_date(client):
    from db.operations import enregistrer_rapport_import
    resultat = {'exact': 0, 'total': 0, 'details': [], 'paiements_auto_echecs': 0, 'refus_sans_date': 1,
                'lignes_refusees_sans_date': [{'id_ligne': 'RBX', 'date_operation': '05.01.26',
                                               'libelle': 'VIR LOYER JANVIER', 'montant_centimes': 78000,
                                               'motif': 'Date illisible'}]}
    id_import = enregistrer_rapport_import(SOC, 1, 0, [], [], resultat)
    rep = client.get(f'/rapprochement/import/{id_import}')
    assert rep.status_code == 200
    html = rep.get_data(as_text=True)
    i = html.index('data-testid="recap-lignes-sans-date"')
    bloc = compact(html[html.rfind('<div', 0, i):html.index('</table>', i)])
    assert '1 ligne(s) non rapprochée(s) faute de date lisible' in bloc
    assert '05.01.26' in bloc and 'VIR LOYER JANVIER' in bloc and '780,00 €' in bloc

    assert 'Réimportez le relevé avec des dates lisibles' in bloc and '« Détail paiements »' in bloc

def test_x3_temoin_sans_ligne_refusee_pas_de_bloc(client):
    from db.operations import enregistrer_rapport_import
    id_import = enregistrer_rapport_import(SOC, 1, 0, [], [], {'total': 0, 'details': []})
    html = client.get(f'/rapprochement/import/{id_import}').get_data(as_text=True)
    assert 'recap-lignes-sans-date' not in html

def test_x3_le_motif_de_la_ligne_refusee_nomme_un_geste_qui_existe(db_test, monkeypatch):
    res, _appels, _ligne, _fl = _auto_sans_date(db_test, monkeypatch, '', '')
    motif = res['lignes_refusees_sans_date'][0]['motif']
    assert 'Réimportez le relevé' in motif and '« Détail paiements »' in motif

def _etat_x5(client):
    """Documentation retirée de la version publique."""
    flux_ancien(client, 'Q-2025-12', '2025-12', TOTAL, '2026-01-10')
    paiement(client, 'Q-2025-12', TOTAL, '2025-12-28')
    assert flux(client, 'Q-2025-12')['total_encaisse_reel'] == 2 * TOTAL

def test_x5_dater_un_doublon_exact_avertit_et_journalise_sans_refuser(client):
    _etat_x5(client)
    fl = reussi(dater(client, 'Q-2025-12', TOTAL, '2025-12-28'))
    msg = textes(fl, 'warning')
    assert 'même montant et même date' in msg and 'Supprimer' in msg
    assert details(client, 'Q-2025-12') == [('2025-12-28', TOTAL), ('2025-12-28', TOTAL)]
    assert len(journal(client, 'Q-2025-12', 'paiement_doublon_possible')) == 1

    reussi(supprimer(client, 'Q-2025-12', lignes(client, 'Q-2025-12')[1]['id']))
    assert flux(client, 'Q-2025-12')['total_encaisse_reel'] == TOTAL

def test_x5_temoin_dater_une_autre_date_n_avertit_pas(client):
    _etat_x5(client)
    fl = reussi(dater(client, 'Q-2025-12', TOTAL, '2025-12-29'))
    assert 'même montant' not in textes(fl)
    assert journal(client, 'Q-2025-12', 'paiement_doublon_possible') == []

def test_ecran_total_des_paiements_est_la_somme_des_lignes_et_isole_le_sans_date(client):
    etat_p4(client)
    t = compact(page_paiement(client, 'Q-2025-12'))
    assert 'Total des paiements 312,00 €' in t
    assert 'sans date confirmée (hors lignes) 468,00 €' in t

def test_ecran_total_sans_ecart_pas_de_ligne_a_part(client):
    ajouter(client, 'Q-2026-04', '2026-04', TOTAL, '2026-04-05')
    html = page_paiement(client, 'Q-2026-04')
    assert 'Total des paiements 780,00 €' in compact(html)
    assert 'paiement-total-sans-date' not in html
