"""Documentation retirée de la version publique."""
import io
import re
import sqlite3

import openpyxl
import pytest
from flask import template_rendered

from tests.test_ca1_1_quittances_ventilation import LOC, P, _generer, _payer, _seed, _tx

MESSAGE_AUCUN = "Aucun document à émettre : aucun paiement n'est rattaché à ce mois."

def _apercu(app_test, rang=1):
    """Documentation retirée de la version publique."""
    pris = []

    def noter(_app, template, context, **_):
        pris.append((template.name, dict(context)))

    template_rendered.connect(noter, app_test.application)
    try:
        reponse = app_test.get(f'/quittances/{_tx(rang)}')
    finally:
        template_rendered.disconnect(noter, app_test.application)
    assert reponse.status_code == 200
    contexte = next(c for nom, c in pris if nom == 'quittance_apercu.html')
    return reponse.get_data(as_text=True), contexte

def test_apercu_sans_rien_de_recu_ne_certifie_rien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(1)
    page, contexte = _apercu(app_test)
    assert contexte['t']['document_paiement']['code'] == 'aucun'
    texte = re.sub(r'<(style|script)\b.*?</\1>', ' ', page, flags=re.S)
    assert MESSAGE_AUCUN in texte.replace('&#39;', "'")
    assert '<title>Aucun_document_' in page and 'Quittance_' not in page
    assert 'window.print' not in page and '>Imprimer<' not in page
    assert 'certifie avoir reçu' not in page and 'article 21' not in page
    assert 'alt="QR document"' not in page

def test_apercu_du_deuxieme_mois_paye_d_avance_est_une_quittance(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(1)
    _payer(1, 3 * P)
    _generer(3)
    page, contexte = _apercu(app_test, 2)
    assert contexte['t']['document_paiement']['code'] == 'quittance'
    assert '<title>Quittance_' in page and MESSAGE_AUCUN not in page.replace('&#39;', "'")

_IMPRIMER = ('<a class="btn-print" href="{{ url_for(\'quittance_pdf\', id_transaction=t[\'id_transaction\'], affichage=1) }}" '
             'target="_blank">Imprimer</a>')
_AJOUTS = [
    ("{% set est_aucun = t['document_paiement']['code'] == 'aucun' %}", ''),
    ("'Aucun_document' if est_aucun else ", ''),
    ("{% if not est_aucun %}" + _IMPRIMER + "{% endif %}", _IMPRIMER),
    ('{% if est_aucun %}<p id="aucun-document" style="margin-top:.6em;">Aucun document à émettre : aucun '
     "paiement n'est rattaché à ce mois.</p>{% else %}<div", '<div'),
    ('Émis le {{ today }}.</p>\n</div>{% endif %}', 'Émis le {{ today }}.</p>\n</div>'),
    ('{% if not est_aucun %}<div class="mention">', '<div class="mention">'),
    ('<br>{{ texte_facture }}{% endif %}\n</div>{% endif %}', '<br>{{ texte_facture }}{% endif %}\n</div>'),
    ('not texte_facture and not est_aucun %}', 'not texte_facture %}'),
]

@pytest.mark.parametrize('code,ouverture,paye', [
    ('quittance', 0, P), ('recu_partiel', 0, 30000), ('recu_versement', 100000, 30000),
])
def test_les_autres_documents_sont_identiques_octet_pour_octet(app_test, db_test, code, ouverture, paye):
    """Documentation retirée de la version publique."""
    _seed(db_test, ouverture=ouverture)
    _generer(1)
    _payer(1, paye)
    _page, contexte = _apercu(app_test)
    assert contexte['t']['document_paiement']['code'] == code
    app = app_test.application
    source = app.jinja_env.loader.get_source(app.jinja_env, 'quittance_apercu.html')[0].replace('\r\n', '\n')
    avant = source
    for ajout, ancien in _AJOUTS:
        assert avant.count(ajout) == 1, ajout
        avant = avant.replace(ajout, ancien)
    assert 'est_aucun' not in avant
    with app.test_request_context(f'/quittances/{_tx(1)}'):
        rendu = app.jinja_env.from_string(source).render(**contexte)
        rendu_avant = app.jinja_env.from_string(avant).render(**contexte)
    assert rendu == rendu_avant
    assert MESSAGE_AUCUN not in rendu.replace('&#39;', "'")

BIEN = f'bien_{LOC}'

def _sql(base, requete, params=()):
    conn = sqlite3.connect(base)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

def _colonne_classeur(flux_binaire):
    """Documentation retirée de la version publique."""
    feuille = openpyxl.load_workbook(flux_binaire, data_only=True)['Flux financiers']
    entetes = [c.value for c in feuille[1]]
    i_mois = entetes.index('Mois')
    i_total = next(i for i, e in enumerate(entetes) if e.startswith('Total appel'))
    return {ligne[i_mois]: round(ligne[i_total] * 100) for ligne in feuille.iter_rows(min_row=2, values_only=True)}

def _centimes(texte):
    """Documentation retirée de la version publique."""
    return int(re.sub(r'\D', '', texte)) * (-1 if re.match(r'\s*[-\u2212]', texte) else 1)

def _les_trois_affichages(app_test):
    """Documentation retirée de la version publique."""
    from services.export_excel_service import generer_export_excel_global
    service = _colonne_classeur(generer_export_excel_global({})[0])
    reponse = app_test.get('/export/excel')
    assert reponse.status_code == 200
    route = _colonne_classeur(io.BytesIO(reponse.data))
    page = app_test.get(f'/comptabilite/bien/{BIEN}?annee=2026').get_data(as_text=True)
    ecran = {}
    for rangee in re.findall(r'<tr>(.*?)</tr>', page, flags=re.S):
        cellules = [re.sub(r'<[^>]+>', ' ', c).strip() for c in re.findall(r'<td[^>]*>(.*?)</td>', rangee, flags=re.S)]
        if len(cellules) in (9, 10) and re.fullmatch(r'2026-\d\d', cellules[0]):
            ecran[cellules[0]] = _centimes(cellules[-4])
    return service, route, ecran

def _appels_inscrits(base):
    return dict(_sql(base, "SELECT mois_facturation, total_appele FROM flux_financiers"))

def test_total_appele_trois_mois_payes_d_avance(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(1)
    _payer(1, 3 * P)
    _generer(3)
    assert sum(_appels_inscrits(db_test).values()) != 3 * P
    for affichage in _les_trois_affichages(app_test):
        assert affichage == {'2026-01': P, '2026-02': P, '2026-03': P}

def test_total_appele_un_arriere_n_est_pas_compte_deux_fois(app_test, db_test):
    _seed(db_test)
    _generer(2)
    assert _appels_inscrits(db_test)['2026-02'] == 2 * P
    for affichage in _les_trois_affichages(app_test):
        assert affichage == {'2026-01': P, '2026-02': P}

def test_total_appele_avec_tva_en_sus_et_remise(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(1)
    _sql(db_test, "UPDATE flux_financiers SET taux_tva_pdm = 2000, tva_appelee = 10000, tva_base_ht = ?, remise_base = 37, "
                  "date_remise = '2026-01-20' WHERE id_transaction = ?", (P, _tx(1)))
    for affichage in _les_trois_affichages(app_test):
        assert affichage == {'2026-01': P + 10000 - 37}

def test_total_appele_d_un_avoir_garde_son_signe(app_test, db_test):
    _seed(db_test)
    _generer(1)
    _sql(db_test, "UPDATE flux_financiers SET loyer_hc_appele = -5000, charges_appelees = 0 WHERE id_transaction = ?",
         (_tx(1),))
    for affichage in _les_trois_affichages(app_test):
        assert affichage == {'2026-01': -5000}

def _rapport(app, mois):
    """Documentation retirée de la version publique."""
    from db.operations import get_donnees_rapport_mensuel
    with app.test_request_context('/rapports/mensuel'):
        page = app.jinja_env.get_template('rapport_mensuel_pdf.html').render(
            data=get_donnees_rapport_mensuel(mois), mois_formate=mois, date_generation='', qr_data_uri='',
            code_verification='')
    tableau = page[page.index('class="table-flux"'):]
    lignes = []
    for rangee in re.findall(r'<tr[^>]*>(.*?)</tr>', tableau[:tableau.index('</table>')], flags=re.S):
        montants = re.findall(r'<td class="text-right[^>]*>(.*?)</td>', rangee, flags=re.S)
        if montants:
            lignes.append(tuple(_centimes(m) for m in montants))
    return lignes[:-1], lignes[-1]

def test_rapport_mensuel_la_somme_des_lignes_est_le_total(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _seed(db_test, 'loc_doit')
    _generer(1)
    _payer(1, 3 * P)
    _generer(3)
    inscrits = [l[0] for l in _sql(db_test, "SELECT total_appele FROM flux_financiers WHERE mois_facturation = '2026-02'")]
    assert set(inscrits) != {P}
    for mois, encaisse in (('2026-01', 3 * P), ('2026-02', 0), ('2026-03', 0)):
        lignes, total = _rapport(app_test.application, mois)
        assert [l[0] for l in lignes] == [P, P]
        assert tuple(sum(colonne) for colonne in zip(*lignes)) == total == (2 * P, encaisse, encaisse - 2 * P)

def test_rapport_mensuel_ligne_ancienne_sans_composantes(app_test, db_test):
    _seed(db_test)
    _generer(1)
    _sql(db_test, "UPDATE flux_financiers SET loyer_hc_appele = NULL, charges_appelees = NULL, total_appele = 12345 "
                  "WHERE id_transaction = ?", (_tx(1),))
    lignes, total = _rapport(app_test.application, '2026-01')
    assert [l[0] for l in lignes] == [12345] and total[0] == 12345

def test_total_appele_d_une_ligne_ancienne_sans_composantes(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(1)
    _sql(db_test, "UPDATE flux_financiers SET loyer_hc_appele = NULL, charges_appelees = NULL, total_appele = 12345 "
                  "WHERE id_transaction = ?", (_tx(1),))
    for affichage in _les_trois_affichages(app_test):
        assert affichage == {'2026-01': 12345}
