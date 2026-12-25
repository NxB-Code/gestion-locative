"""Documentation retirée de la version publique."""
import sqlite3
from html.parser import HTMLParser

import pytest

from db.loyers import ajouter_paiement_detail
from tests.ec1a_outils import depot, flux_sans_controle, lecture, semis_simple
from tests.test_tvaloy_l4a_generation import SOC, _semer, _sql, _texte, _triplet
from tests.test_tvaloy_l7t2a1_reste import _generer, _payer, _regler

MARS = '2026-03'
ANNEE = ('2026-01-01', '2026-12-31')
PAGE = '/fiscal/preparation?annee=2026'
MARQUE_ECRAN = 'data-testid="fiscal-preparation-tva-encaissee"'
MARQUE_SANS_TVA = 'data-testid="fiscal-preparation-sans-tva-calculee"'
MARQUE_TTC = 'data-testid="fiscal-preparation-tva-comprise"'
NOTE = "Loyers de l'exercice non encaissés"

def _flux_s(**cles):
    """Documentation retirée de la version publique."""
    flux = {'id_transaction': 'F-S', 'id_locataire': 'LOC-S', 'mois_facturation': MARS, 'date_encaissement': '2026-03-05',
            'loyer_hc_appele': 61237, 'charges_appelees': 8000, 'taux_tva_pdm': 1000, 'tva_appelee': 6124,
            'tva_base_ht': 61237, 'report_mois_precedent': 0, 'total_encaisse_reel': 75361}
    flux.update(cles)
    return flux

def _semis_s(db, taxe=True):
    """Documentation retirée de la version publique."""
    loc = _semer(db, loyer=61237, regularisees='oui', impots=0, taxe=taxe)
    _generer(MARS)
    if taxe:
        assert _triplet(db, loc, MARS) == (1000, 6124, 61237)
    return loc, f'Q-{MARS}-{loc}'

def _a_l_ir(db):
    """Documentation retirée de la version publique."""
    _regler(db, "UPDATE societes SET regime_fiscal = 'IR' WHERE id_societe = ?", (SOC,))

def _verser(id_flux, date_paiement, montant):
    ajouter_paiement_detail(id_flux, date_paiement, montant, 'Virement', 'REF-L6A', '', autoriser_trop_percu=True,
                            autoriser_date_future=True)

def _remise_et_paye_74361(db, id_flux):
    """Documentation retirée de la version publique."""
    _regler(db, "UPDATE flux_paiements_details SET montant_paye = 74361 WHERE id_transaction = ?", (id_flux,))

    _regler(db, "UPDATE flux_financiers SET remise_base = 1000, date_remise = '2026-03-20', total_encaisse_reel = 74361 "
                "WHERE id_transaction = ?", (id_flux,))

def _impayes(db):
    from db.fiscal.creances import bornes_annee_civile, loyers_non_encaisses
    conn = lecture(db)
    try:
        return loyers_non_encaisses(conn, SOC, *bornes_annee_civile(2026))
    finally:
        conn.close()

def _notes_impayes():
    from db.fiscal import get_synthese_fiscale_v2
    societe = get_synthese_fiscale_v2(2026, SOC)['societes'][0]
    return [a for a in societe['alertes'] if a.startswith(NOTE)]

def _faits_ir(db, id_flux):
    """Documentation retirée de la version publique."""
    from db.faits_declares import faits_du_flux
    conn = lecture(db)
    try:
        faits = faits_du_flux(conn, id_flux)
    finally:
        conn.close()
    return [f for f in faits if str(f['nature']).startswith(('2072', '2044', '2042'))]

def _ligne_csv_apres_encaisses(csv):
    """Documentation retirée de la version publique."""
    lignes = csv.splitlines()
    rangs = [i for i, ligne in enumerate(lignes) if ligne.startswith('Loyers;Encaisses ')]
    assert len(rangs) == 1, f"CSV : {len(rangs)} ligne(s) « Loyers;Encaisses », attendu 1"
    return lignes[rangs[0]], lignes[rangs[0] + 1]

class _Formulaires(HTMLParser):
    """Documentation retirée de la version publique."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.formulaires = []
        self._champs = None
        self._liste = None
        self._zone = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'form':
            self._champs = {}
            self.formulaires.append(self._champs)
        elif self._champs is None:
            return
        elif tag == 'option' and self._liste is not None:
            valeur = a.get('value') or ''
            if self._liste[1] is None:
                self._liste[1] = valeur
            if 'selected' in a:
                self._liste[2] = valeur
        elif 'disabled' in a or not a.get('name'):
            return
        elif tag == 'input':
            genre = (a.get('type') or 'text').lower()
            if genre in ('submit', 'button', 'reset', 'image', 'file'):
                return
            if genre in ('checkbox', 'radio'):
                if 'checked' in a:
                    self._champs[a['name']] = a.get('value') or 'on'
                return
            self._champs[a['name']] = a.get('value') or ''
        elif tag == 'select':
            self._liste = [a['name'], None, None]
        elif tag == 'textarea':
            self._zone = [a['name'], '']

    def handle_data(self, data):
        if self._zone is not None:
            self._zone[1] += data

    def handle_endtag(self, tag):
        if tag == 'form':
            self._champs = None
        elif tag == 'select' and self._liste is not None and self._champs is not None:
            nom, premiere, choisie = self._liste
            self._champs[nom] = choisie if choisie is not None else (premiere or '')
            self._liste = None
        elif tag == 'textarea' and self._zone is not None and self._champs is not None:
            nom, texte = self._zone
            self._champs[nom] = texte[1:] if texte.startswith('\n') else texte
            self._zone = None

def _champs_du_loyer(page):
    lecteur = _Formulaires()
    lecteur.feed(page)
    trouves = [f for f in lecteur.formulaires if 'loyer_hc_appele' in f]
    assert len(trouves) == 1, f"{len(trouves)} formulaire(s) du loyer dans la page, attendu 1"
    return trouves[0]

def _rendre_illisible(db):
    """Documentation retirée de la version publique."""
    loc, id_flux = _semis_s(db)
    _payer(db, loc, MARS)
    _regler(db, "UPDATE flux_financiers SET tva_base_ht = 99999 WHERE id_transaction = ?", (id_flux,))
    return loc, id_flux

def _sans_taux(db, id_flux):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db)
    c.execute("DROP TRIGGER IF EXISTS trg_tva_flux_update")
    c.commit()
    c.close()
    _regler(db, "UPDATE flux_financiers SET taux_tva_pdm = NULL WHERE id_transaction = ?", (id_flux,))

def test_a1_la_ventilation_annuelle_retire_la_tva():
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import ventiler_flux
    assert ventiler_flux(_flux_s(), {2026: 75361}, {2026: 6124}) == {2026: (61237, 8000)}

def test_a2_la_tva_par_annee_est_un_argument_obligatoire():
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import ventiler_flux
    with pytest.raises(TypeError):
        ventiler_flux(_flux_s(), {2026: 75361})

def test_a3_deux_dates_de_deux_mois():
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import ventiler_flux_par_date
    r = ventiler_flux_par_date(_flux_s(), {'2026-03-05': 30000, '2026-04-07': 45361})
    assert r == {'2026-03-05': (24377, 3185), '2026-04-07': (36860, 4815)}

def test_a4_deux_dates_du_meme_mois():
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import ventiler_flux_par_date
    r = ventiler_flux_par_date(_flux_s(), {'2026-03-05': 30000, '2026-03-20': 45361})
    assert r == {'2026-03-05': (24378, 3185), '2026-03-20': (36859, 4815)}

def test_a5_deux_annees_par_date_et_par_annee():
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import tva_par_annee_du_flux, ventiler_flux, ventiler_flux_par_date
    par_date = {'2025-12-30': 30000, '2026-01-07': 45361}
    assert ventiler_flux_par_date(_flux_s(), par_date) == {'2025-12-30': (24377, 3185), '2026-01-07': (36860, 4815)}
    tva = tva_par_annee_du_flux(_flux_s(), par_date)
    assert tva == {2025: 2438, 2026: 3686}
    assert ventiler_flux(_flux_s(), {2025: 30000, 2026: 45361}, tva) == {2025: (24377, 3185), 2026: (36860, 4815)}

@pytest.mark.parametrize('paye, attendu', [
    (80000, (65006, 8493)),
    (-3333, (-2709, -353)),
])
def test_a6_trop_percu_et_remboursement(paye, attendu):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import ventiler_flux_par_date
    assert ventiler_flux_par_date(_flux_s(), {'2026-03-05': paye}) == {'2026-03-05': attendu}

def test_a7_la_remise_change_la_part_de_tva():
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import ventiler_flux_par_date
    par_date = {'2026-03-05': 74361}
    assert ventiler_flux_par_date(_flux_s(remise_base=1000), par_date) == {'2026-03-05': (60352, 7885)}
    assert ventiler_flux_par_date(_flux_s(), par_date) == {'2026-03-05': (60424, 7894)}

def test_b1_repartir_pour_annee_hors_tva(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import repartir_pour_annee
    r = repartir_pour_annee([_flux_s()], 2026)
    assert (r['loyers_bruts'], r['provisions']) == (61237, 8000)
    assert r['trop_percus'] == {'nb': 0, 'excedent': 0}

def test_b2_le_trop_percu_se_lit_sur_le_paye(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import repartir_pour_annee
    r = repartir_pour_annee([_flux_s(total_encaisse_reel=80000)], 2026)
    assert (r['loyers_bruts'], r['provisions']) == (65006, 8493)
    assert r['trop_percus'] == {'nb': 1, 'excedent': 4639}

def test_b3_le_lecteur_de_periode_rend_la_tva_a_part(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import encaisse_par_periode
    r = encaisse_par_periode([_flux_s(total_encaisse_reel=30000)], *ANNEE, par_flux=True)
    assert (r['loyer'], r['provisions'], r['tva'], r['ttc']) == (24377, 3185, 2438, 30000)
    assert len(r['par_flux']) == 1
    e = r['par_flux'][0]
    assert (e['paye'], e['loyer'], e['provisions'], e['tva'], e['id_locataire']) == (30000, 24377, 3185, 2438, 'LOC-S')

def test_b4_periode_vide_la_cle_tva_est_la(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import encaisse_par_periode
    r = encaisse_par_periode([_flux_s()], '2025-01-01', '2025-12-31')
    assert (r['tva'], r['ttc']) == (0, 0)

def test_c1_l_encaisse_de_la_societe(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import encaisse_societe
    loc, _id_flux = _semis_s(db_test)
    _payer(db_test, loc, MARS)
    r = encaisse_societe(SOC, 2026)
    assert (r['loyer'], r['provisions'], r['tva'], r['ttc']) == (61237, 8000, 6124, 75361)

def test_c2_le_dossier_de_preparation_est_hors_tva(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import get_preparation_fiscale
    loc, _id_flux = _semis_s(db_test)
    _payer(db_test, loc, MARS)
    d = get_preparation_fiscale(SOC, 2026)
    assert (d['loyers_encaisses'], d['tva_encaissee']) == (69237, 6124)

def test_c3_le_csv_dit_la_tva_sur_la_ligne_suivante(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import construire_export_csv
    loc, _id_flux = _semis_s(db_test)
    _payer(db_test, loc, MARS)
    encaisses, suivante = _ligne_csv_apres_encaisses(construire_export_csv(SOC, 2026))
    assert encaisses.endswith(';69237;692.37'), encaisses
    assert suivante.startswith('Loyers;TVA encaissee '), suivante
    assert suivante.endswith(' (en plus des loyers et provisions, date de paiement);6124;61.24'), suivante

def test_c4_l_ecran_dit_la_tva_encaissee_en_plus(db_test, app_test):
    """Documentation retirée de la version publique."""
    loc, _id_flux = _semis_s(db_test)
    _payer(db_test, loc, MARS)
    reponse = app_test.get(PAGE)
    assert reponse.status_code == 200
    page = reponse.get_data(as_text=True)
    assert MARQUE_ECRAN in page
    assert 'Hors TVA. TVA encaissée en plus : 61,24 €' in _texte(page)

def test_c5_bien_sans_tva_aucune_ligne_de_tva(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import construire_export_csv, get_preparation_fiscale
    loc, _id_flux = _semis_s(db_test, taxe=False)
    _payer(db_test, loc, MARS)
    d = get_preparation_fiscale(SOC, 2026)
    assert (d['loyers_encaisses'], d['tva_encaissee']) == (69237, 0)
    assert 'TVA encaissee' not in construire_export_csv(SOC, 2026)
    reponse = app_test.get(PAGE)
    assert reponse.status_code == 200
    assert MARQUE_ECRAN not in reponse.get_data(as_text=True)

def test_d1_la_ligne_211_est_hors_tva(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.moteur_ir import calculer_ir
    loc, _id_flux = _semis_s(db_test)
    _payer(db_test, loc, MARS)
    _a_l_ir(db_test)
    assert calculer_ir(SOC, 2026)['lignes']['211'] == 61237

def test_d2_les_provisions_d_un_depart_sont_hors_tva(db_test):
    """Documentation retirée de la version publique."""
    from db.constats_charges import _provisions_encaissees_jusqua
    loc, _id_flux = _semis_s(db_test)
    _payer(db_test, loc, MARS)
    _a_l_ir(db_test)
    assert _provisions_encaissees_jusqua(loc, 2026) == 8000

def test_d3_les_provisions_d_un_depart_lisent_la_remise(db_test):
    """Documentation retirée de la version publique."""
    from db.constats_charges import _provisions_encaissees_jusqua
    loc, id_flux = _semis_s(db_test)
    _payer(db_test, loc, MARS)
    _a_l_ir(db_test)
    _remise_et_paye_74361(db_test, id_flux)
    assert _provisions_encaissees_jusqua(loc, 2026) == 7885

def test_d4_les_faits_declares_portent_la_part_de_loyer_hors_tva(db_test):
    """Documentation retirée de la version publique."""
    loc, id_flux = _semis_s(db_test)
    _payer(db_test, loc, MARS)
    _a_l_ir(db_test)
    faits = _faits_ir(db_test, id_flux)
    assert faits, "aucun fait lu à l'encaissement"
    assert [f['montant_centimes'] for f in faits] == [61237] * len(faits)
    assert len({f['nature'] for f in faits}) == len(faits)

def test_d5_les_faits_declares_lisent_la_remise(db_test):
    """Documentation retirée de la version publique."""
    loc, id_flux = _semis_s(db_test)
    _payer(db_test, loc, MARS)
    _a_l_ir(db_test)
    _remise_et_paye_74361(db_test, id_flux)
    faits = _faits_ir(db_test, id_flux)
    assert faits, "aucun fait lu à l'encaissement"
    assert [f['montant_centimes'] for f in faits] == [60352] * len(faits)

def test_d6_une_ligne_de_flux_sans_colonnes_de_tva_leve(db_test):
    """Documentation retirée de la version publique."""
    from db.faits_declares import faits_du_flux
    semis_simple(db_test)
    ligne = {'mois_facturation': '2025-06', 'id_locataire': 'LOC-EC', 'loyer_hc_appele': 60000, 'charges_appelees': 5000,
             'total_appele': 65000, 'total_encaisse_reel': 65000, 'archive': 0}
    conn = lecture(db_test)
    try:
        with pytest.raises(KeyError):
            faits_du_flux(conn, None, {'flux': ligne, 'details': [('2025-06-10', 65000)]})
    finally:
        conn.close()

def test_e1_l_impaye_est_hors_tva(db_test):
    """Documentation retirée de la version publique."""
    _semis_s(db_test)
    assert _impayes(db_test) == {'nombre': 1, 'montant': 69237, 'tva': 6124}

def test_e2_l_impaye_partiel(db_test):
    """Documentation retirée de la version publique."""
    _loc, id_flux = _semis_s(db_test)
    _verser(id_flux, '2026-03-15', 30000)
    assert _impayes(db_test) == {'nombre': 1, 'montant': 41675, 'tva': 3686}

def test_e3_le_report_s_impute_tva_comprise(db_test):
    """Documentation retirée de la version publique."""
    loc, _id_mars = _semis_s(db_test)
    _generer('2026-04')
    id_avril = f'Q-2026-04-{loc}'
    assert _sql(db_test, "SELECT report_mois_precedent FROM flux_financiers WHERE id_transaction = ?", (id_avril,)) == [(75361,)]
    _verser(id_avril, '2026-04-15', 75361)
    assert _impayes(db_test) == {'nombre': 1, 'montant': 69237, 'tva': 6124}

def test_e4_tout_paye_aucune_cle_tva(db_test):
    """Documentation retirée de la version publique."""
    loc, _id_flux = _semis_s(db_test)
    _payer(db_test, loc, MARS)
    assert _impayes(db_test) == {'nombre': 0, 'montant': 0}

def test_e5_la_note_dit_hors_tva(db_test):
    """Documentation retirée de la version publique."""
    _semis_s(db_test)
    assert _notes_impayes() == [
        "Loyers de l'exercice non encaissés, à provisionner ou à suivre : 1 loyer(s), 692.37 € dus et non payés à ce jour "
        "(hors TVA), compris dans les recettes ci-dessus."]

def test_e6_bien_sans_tva_impaye(db_test):
    """Documentation retirée de la version publique."""
    _semis_s(db_test, taxe=False)
    assert _impayes(db_test) == {'nombre': 1, 'montant': 69237}
    assert _notes_impayes() == [
        "Loyers de l'exercice non encaissés, à provisionner ou à suivre : 1 loyer(s), 692.37 € dus et non payés à ce jour, "
        "compris dans les recettes ci-dessus."]

def test_f1_un_message_jamais_un_chiffre(db_test, app_test):
    """Documentation retirée de la version publique."""
    _loc, id_flux = _rendre_illisible(db_test)
    reponse = app_test.get(PAGE)
    assert reponse.status_code == 409
    page = reponse.get_data(as_text=True)
    texte = _texte(page)
    assert 'TVA illisible sur l\'échéance de mars 2026 de P.G. A' in texte
    assert f'href="/flux/{id_flux}/modifier"' in page and 'Ouvrir ce loyer' in texte
    assert '€' not in texte

def test_f2_l_issue_du_message_fonctionne(db_test, app_test):
    """Documentation retirée de la version publique."""
    loc, id_flux = _rendre_illisible(db_test)
    assert app_test.get(PAGE).status_code == 409
    adresse = f'/flux/{id_flux}/modifier'
    formulaire = app_test.get(adresse)
    assert formulaire.status_code == 200
    reponse = app_test.post(adresse, data=_champs_du_loyer(formulaire.get_data(as_text=True)))
    assert reponse.status_code in (200, 302), f"enregistrement : statut {reponse.status_code}"
    assert _triplet(db_test, loc, MARS)[2] != 99999, "l'enregistrement n'a rien écrit"
    revenue = app_test.get(PAGE)
    assert revenue.status_code == 200

    assert _triplet(db_test, loc, MARS) == (None, 0, None)
    page = revenue.get_data(as_text=True)
    geste = f'/avis/echeance/{id_flux}/tva'
    assert MARQUE_SANS_TVA in page and f'href="{geste}"' in page and 'Calculer la TVA de ce loyer' in _texte(page)
    assert f'href="{adresse}"' in page and 'Ouvrir ce loyer' in _texte(page)
    assert app_test.get(geste).status_code == 200
    assert ('TVA non calculée sur 1 loyer encaissé ( 753,61 € ) : si le locataire a payé de la TVA, elle est comptée ici dans les loyers.'
            in _texte(page)), _texte(page)

def test_f3_loyer_genere_avant_le_reglage_du_bail(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import construire_export_csv, get_preparation_fiscale
    loc = _semer(db_test, loyer=61237)
    _generer(MARS)
    assert _triplet(db_test, loc, MARS) == (None, 0, None)
    id_flux = f'Q-{MARS}-{loc}'
    assert get_preparation_fiscale(SOC, 2026)['loyers_sans_tva_calculee'] == {'nb': 0, 'montant': 0, 'premier': None}
    _verser(id_flux, '2026-03-15', 75361)
    d = get_preparation_fiscale(SOC, 2026)
    assert (d['loyers_encaisses'], d['tva_encaissee']) == (75361, 0)
    assert d['loyers_sans_tva_calculee'] == {'nb': 1, 'montant': 75361, 'premier': id_flux}
    assert MARQUE_SANS_TVA in app_test.get(PAGE).get_data(as_text=True)
    assert 'TVA non calculee sur 1 loyer(s)' in construire_export_csv(SOC, 2026)

def test_f4_aucun_signal_quand_la_tva_est_calculee_ou_le_bien_non_soumis(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import construire_export_csv, get_preparation_fiscale
    loc, id_flux = _semis_s(db_test)
    _payer(db_test, loc, MARS)
    assert get_preparation_fiscale(SOC, 2026)['loyers_sans_tva_calculee']['nb'] == 0
    assert MARQUE_SANS_TVA not in app_test.get(PAGE).get_data(as_text=True)
    assert 'TVA non calculee' not in construire_export_csv(SOC, 2026)
    _regler(db_test, "UPDATE flux_financiers SET taux_tva_pdm = NULL, tva_appelee = 0, tva_base_ht = NULL WHERE id_transaction = ?", (id_flux,))
    assert get_preparation_fiscale(SOC, 2026)['loyers_sans_tva_calculee']['nb'] == 1
    _regler(db_test, "UPDATE societes SET assujetti_tva = 0, regime_fiscal = 'IR' WHERE id_societe = ?", (SOC,))
    assert get_preparation_fiscale(SOC, 2026)['loyers_sans_tva_calculee']['nb'] == 0

@pytest.mark.parametrize('taux', [None, 0, 1000])
def test_g1_tva_nulle_aucun_montant_ne_change(db_test, taux):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import (
        encaisse_par_periode, tva_par_annee_du_flux, ventiler_flux, ventiler_flux_par_date,
    )
    flux = _flux_s(loyer_hc_appele=33333, charges_appelees=3334, taux_tva_pdm=taux, tva_appelee=0, tva_base_ht=None,
                   total_encaisse_reel=20000)
    par_date = {'2026-03-05': 20000}
    assert ventiler_flux_par_date(flux, par_date) == {'2026-03-05': (18181, 1819)}
    assert ventiler_flux(flux, {2026: 20000}, tva_par_annee_du_flux(flux, par_date)) == {2026: (18181, 1819)}
    r = encaisse_par_periode([flux], *ANNEE)
    assert (r['loyer'], r['provisions'], r['tva'], r['ttc']) == (18181, 1819, 0, 20000)

def test_h1_a_l_is_un_paiement_d_avril_passe_quand_mars_est_illisible(db_test):
    """Documentation retirée de la version publique."""
    loc, id_mars = _semis_s(db_test)
    _payer(db_test, loc, MARS)
    _generer('2026-04')
    _regler(db_test, "UPDATE flux_financiers SET tva_base_ht = 99999 WHERE id_transaction = ?", (id_mars,))
    id_avril = f'Q-2026-04-{loc}'
    _verser(id_avril, '2026-04-15', 75361)
    assert _sql(db_test, "SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction = ?", (id_avril,)) == [(75361,)]

def test_h2_a_l_ir_un_loyer_illisible_a_un_montant_inconnu(db_test):
    """Documentation retirée de la version publique."""
    _loc, id_mars = _rendre_illisible(db_test)
    _a_l_ir(db_test)
    faits = _faits_ir(db_test, id_mars)
    assert [(f['nature'], f['montant_centimes'], f['montant_connu'], f['date']) for f in faits] == [('2072', 0, False, f'{MARS}-15')]

def test_h2_bis_deux_paiements_illisibles_deux_faits_inconnus(db_test):
    """Documentation retirée de la version publique."""
    _loc, id_mars = _semis_s(db_test)
    _verser(id_mars, f'{MARS}-15', 30000)
    _verser(id_mars, '2026-04-07', 45361)
    _regler(db_test, "UPDATE flux_financiers SET tva_base_ht = 99999 WHERE id_transaction = ?", (id_mars,))
    _a_l_ir(db_test)
    faits = _faits_ir(db_test, id_mars)
    assert [(f['date'], f['montant_centimes'], f['montant_connu']) for f in faits] == [(f'{MARS}-15', 0, False), ('2026-04-07', 0, False)]

def test_h3_a_l_ir_un_paiement_d_avril_passe_quand_mars_est_illisible(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import journal_clotures as jc
    monkeypatch.setattr(jc, 'aujourdhui_defaut', lambda: '2026-12-22')
    loc, _id_mars = _rendre_illisible(db_test)
    _generer('2026-04')
    _a_l_ir(db_test)
    id_avril = f'Q-2026-04-{loc}'
    _verser(id_avril, '2026-04-15', 75361)
    assert _sql(db_test, "SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction = ?", (id_avril,)) == [(75361,)]

def test_h4_a_l_ir_declaration_deposee_le_lien_du_message_repare(db_test, app_test):
    """Documentation retirée de la version publique."""
    loc, id_mars = _rendre_illisible(db_test)
    _a_l_ir(db_test)
    depot(db_test, '2072', *ANNEE, '2027-01-05', id_societe=SOC)
    bloquee = app_test.get(PAGE)
    adresse = f'/flux/{id_mars}/modifier'
    assert bloquee.status_code == 409 and f'href="{adresse}"' in bloquee.get_data(as_text=True)
    formulaire = app_test.get(adresse)
    assert formulaire.status_code == 200
    reponse = app_test.post(adresse, data=_champs_du_loyer(formulaire.get_data(as_text=True)))
    assert reponse.status_code in (200, 302), f"enregistrement : statut {reponse.status_code}"
    assert _triplet(db_test, loc, MARS)[2] != 99999, "l'enregistrement n'a rien écrit"
    assert app_test.get(PAGE).status_code == 200
    faits = _faits_ir(db_test, id_mars)
    assert faits and all(f['montant_connu'] and f['montant_centimes'] > 0 for f in faits), faits

def test_h5_a_l_ir_un_paiement_illisible_change_a_la_meme_date_reste_un_changement(db_test):
    """Documentation retirée de la version publique."""
    from db.faits_declares import faits_du_flux
    from db.garde_exercice_clos import declarations_touchees
    _loc, id_mars = _rendre_illisible(db_test)
    _a_l_ir(db_test)
    depot(db_test, '2072', *ANNEE, '2027-01-05', id_societe=SOC)
    conn = lecture(db_test)
    try:
        avant = faits_du_flux(conn, id_mars)
        apres = faits_du_flux(conn, id_mars, {'flux': {'total_encaisse_reel': 70000}, 'details': [(f'{MARS}-15', 70000)]})
        touchees = declarations_touchees(conn, avant, apres, '2027-01-06')
        assert declarations_touchees(conn, avant, faits_du_flux(conn, id_mars), '2027-01-06') == []
    finally:
        conn.close()
    assert [(t['nature'], t['etat'], t['montant_connu'], t['sens']) for t in touchees] == [('2072', 'deposee', False, 'inconnu')]

def test_h6_a_l_ir_ajouter_puis_modifier_un_loyer_par_les_vraies_routes(db_test, app_test):
    """Documentation retirée de la version publique."""
    loc = _semer(db_test, loyer=61237, regularisees='oui', impots=0, taxe=False)
    _a_l_ir(db_test)
    id_flux = f'Q-{MARS}-{loc}'
    champs = {'id_transaction': id_flux, 'mois_facturation': MARS, 'id_locataire': loc, 'loyer_hc_appele': '612.37', 'charges_appelees': '80.00',
              'total_encaisse_reel': '692.37', 'date_encaissement': '2026-03-05', 'type_document': 'Quittance', 'notes_paiement': ''}
    reponse = app_test.post('/flux/ajouter', data=champs)
    assert reponse.status_code in (200, 302), f"ajout : statut {reponse.status_code}"
    assert _triplet(db_test, loc, MARS)[1] == 0
    assert [(f['montant_centimes'], f['montant_connu']) for f in _faits_ir(db_test, id_flux)] == [(61237, True)]
    reponse = app_test.post(f'/flux/{id_flux}/modifier', data=dict(champs, loyer_hc_appele='700.00'))
    assert reponse.status_code in (200, 302), f"modification : statut {reponse.status_code}"
    assert [(f['montant_centimes'], f['montant_connu']) for f in _faits_ir(db_test, id_flux)] == [(62135, True)]

def test_b5_une_echeance_illisible_d_une_autre_annee_ne_bloque_pas(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import encaisse_par_periode, repartir_pour_annee
    from db.fiscal.tva_echeance import TvaIllisible
    flux = [_flux_s(tva_base_ht=99999)]
    r = encaisse_par_periode(flux, '2025-01-01', '2025-12-31')
    assert (r['loyer'], r['provisions'], r['tva'], r['ttc']) == (0, 0, 0, 0)
    a = repartir_pour_annee(flux, 2025)
    assert (a['loyers_bruts'], a['provisions']) == (0, 0)
    with pytest.raises(TvaIllisible):
        encaisse_par_periode(flux, *ANNEE)
    with pytest.raises(TvaIllisible):
        repartir_pour_annee(flux, 2026)

def test_i1_bien_passe_a_tva_comprise_apres_la_generation(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_lmnp import get_tva_collectee_is
    loc, _id_flux = _semis_s(db_test)
    _payer(db_test, loc, MARS)
    _regler(db_test, "UPDATE parametres SET valeur = 'ttc' WHERE cle = 'tva_nature_loyer:bien_l4a'")
    r = get_tva_collectee_is(2026, SOC)
    assert r['tva_collectee'] == 6124
    assert not r['total_incomplet']

@pytest.mark.parametrize('variante', ['encaissements', 'debits'])
def test_i3_charges_dans_la_base_puis_tva_comprise_le_bien_sort_du_total(db_test, variante):
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_lmnp import get_tva_collectee_is
    loc = _semer(db_test, loyer=61237, forfait=True, impots=0)
    _generer(MARS)
    assert _triplet(db_test, loc, MARS) == (1000, 6924, 69237)
    _payer(db_test, loc, MARS)
    _regler(db_test, "UPDATE parametres SET valeur = 'ttc' WHERE cle = 'tva_nature_loyer:bien_l4a'")
    r = get_tva_collectee_is(2026, SOC, variante=variante)
    assert [(b['id_bien'], b['motif']) for b in r['a_renseigner']] == [('bien_l4a', 'ttc_charges')]
    assert r['total_incomplet'] and not r['tva_collectee']

def test_i2_loyer_tva_comprise_des_la_generation(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_lmnp import get_tva_collectee_is
    loc = _semer(db_test, loyer=67361, nature='ttc', regularisees='oui', impots=0)
    _generer(MARS)
    _payer(db_test, loc, MARS)
    r = get_tva_collectee_is(2026, SOC)
    assert r['tva_collectee'] == 6124
    assert not r['total_incomplet']

def _paye_sans_preuve(db, taxe=True, date_encaissement=None):
    """Documentation retirée de la version publique."""
    _loc, id_flux = _semis_s(db, taxe=taxe)
    _regler(db, "UPDATE flux_financiers SET total_encaisse_reel = ?, date_encaissement = ? WHERE id_transaction = ?",
            (75361 if taxe else 69237, date_encaissement, id_flux))

def _phrase_du_bandeau(page, marque):
    """Documentation retirée de la version publique."""
    return _texte(page.split(f'data-testid="{marque}">', 1)[1].split('</span>', 1)[0]).strip()

def test_c6_temoin_sans_date_tva_comprise(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import construire_export_csv, get_preparation_fiscale
    _paye_sans_preuve(db_test)
    lignes = construire_export_csv(SOC, 2026).splitlines()
    assert 'Loyers;Dont comptes au mois facture faute de date, TVA comprise;75361;753.61' in lignes, lignes
    page = app_test.get(PAGE)
    assert page.status_code == 200
    phrase = _phrase_du_bandeau(page.get_data(as_text=True), 'fiscal-preparation-temoin-sans-date')
    assert phrase.endswith('753,61 € TVA comprise'), phrase
    alertes = get_preparation_fiscale(SOC, 2026)['alertes']
    assert any('€ TVA comprise).' in _texte(a) for a in alertes), alertes

def test_c7_temoin_a_confirmer_tva_comprise(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import construire_export_csv
    _paye_sans_preuve(db_test, date_encaissement='2027-01-10')
    lignes = construire_export_csv(SOC, 2026).splitlines()
    assert 'Loyers;Dont comptes au mois facture a confirmer, TVA comprise (preuve de paiement absente);75361;753.61' in lignes, lignes
    page = app_test.get(PAGE)
    assert page.status_code == 200
    assert 'TVA comprise' in _phrase_du_bandeau(page.get_data(as_text=True), 'fiscal-preparation-temoin-a-confirmer')

def test_c8_bien_sans_tva_les_temoins_ne_changent_pas(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import construire_export_csv
    _paye_sans_preuve(db_test, taxe=False)
    lignes = construire_export_csv(SOC, 2026).splitlines()
    assert 'Loyers;Dont comptes au mois facture faute de date;69237;692.37' in lignes, lignes
    des_loyers = [ligne for ligne in lignes if ligne.startswith('Loyers;') or 'Loyers encaisses' in ligne]
    assert not any('TVA comprise' in ligne for ligne in des_loyers), des_loyers
    page = app_test.get(PAGE)
    assert page.status_code == 200
    assert 'TVA comprise' not in _phrase_du_bandeau(page.get_data(as_text=True), 'fiscal-preparation-temoin-sans-date')

def test_f1bis_l_export_excel_dit_la_tva_illisible(db_test, app_test):
    """Documentation retirée de la version publique."""
    _loc, id_flux = _rendre_illisible(db_test)
    reponse = app_test.get(f'/fiscal/export/{SOC}?annee=2026')
    assert reponse.status_code == 409
    page = reponse.get_data(as_text=True)
    texte = _texte(page)
    assert 'TVA illisible sur l\'échéance de mars 2026 de P.G. A' in texte
    assert f'href="/flux/{id_flux}/modifier"' in page and 'Ouvrir ce loyer' in texte

def test_f5_le_premier_loyer_signale_est_le_plus_ancien(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import encaisse_societe
    from db.tva_saisie import loyers_sans_tva_calculee
    loc = _semer(db_test, loyer=61237)
    _generer(MARS)
    _generer('2026-04')
    id_mars, id_avril = f'Q-{MARS}-{loc}', f'Q-2026-04-{loc}'
    _verser(id_mars, '2026-03-15', 75361)
    _verser(id_avril, '2026-04-15', 75361)
    par_flux = sorted(encaisse_societe(SOC, 2026, par_flux=True)['par_flux'], key=lambda e: e['id_transaction'], reverse=True)
    assert [e['id_transaction'] for e in par_flux] == [id_avril, id_mars]
    conn = lecture(db_test)
    try:
        assert loyers_sans_tva_calculee(conn, par_flux) == {'nb': 2, 'montant': 150722, 'premier': id_mars}
    finally:
        conn.close()

def test_f6_tva_illisible_sans_identifiant(db_test, app_test):
    """Documentation retirée de la version publique."""
    from flask import url_for

    import app as application
    from db.fiscal.tva_echeance import TvaIllisible
    with application.app.test_request_context('/'):
        corps, statut = application.tva_illisible(TvaIllisible('x'))
        liste = url_for('flux.flux_liste')
    assert statut == 409
    assert ("TVA illisible sur une échéance : les montants de TVA enregistrés sont incohérents. Aucun chiffre n'est affiché."
            in _texte(corps)), _texte(corps)
    assert f'href="{liste}">Ouvrir la liste des loyers</a>' in corps

@pytest.mark.parametrize('paye, adresse', [
    (True, PAGE),
    (False, f'/fiscal?societe={SOC}&annee=2026'),
])
def test_f7_f8_tva_en_sus_sans_taux_page_409_et_son_lien(db_test, app_test, paye, adresse):
    """Documentation retirée de la version publique."""
    loc, id_flux = _semis_s(db_test)
    if paye:
        _payer(db_test, loc, MARS)
    _sans_taux(db_test, id_flux)
    reponse = app_test.get(adresse)
    assert reponse.status_code == 409
    page = reponse.get_data(as_text=True)
    assert 'TVA illisible sur l\'échéance de mars 2026 de P.G. A' in _texte(page)
    assert f'href="/flux/{id_flux}/modifier"' in page and 'Ouvrir ce loyer' in _texte(page)

def _semis_ttc(db, suffixe=''):
    """Documentation retirée de la version publique."""
    loc = _semer(db, suffixe, loyer=67361, nature='ttc', regularisees='oui', impots=0)
    return loc, f'Q-{MARS}-{loc}'

def _semis_mixte(db):
    """Documentation retirée de la version publique."""
    loc_ht = _semer(db, 'a', loyer=61237, regularisees='oui', impots=0)
    loc_ttc, id_ttc = _semis_ttc(db, 'b')
    _generer(MARS, 2)
    assert _triplet(db, loc_ht, MARS) == (1000, 6124, 61237) and _triplet(db, loc_ttc, MARS) == (1000, 0, None)
    return loc_ht, loc_ttc, id_ttc

def test_j0_seul_un_loyer_fige_tva_comprise_est_dit_tva_comprise():
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import saisi_tva_comprise
    sans = {'tva_appelee': 0, 'tva_base_ht': None}
    assert saisi_tva_comprise(_flux_s(loyer_hc_appele=67361, **sans)) is True
    assert saisi_tva_comprise(_flux_s()) is False
    assert saisi_tva_comprise(_flux_s(loyer_hc_appele=0, **sans)) is False
    assert saisi_tva_comprise(_flux_s(taux_tva_pdm=None, **sans)) is False

def test_j1_loyer_tva_comprise_signale_a_l_ecran_et_au_csv(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import construire_export_csv, get_preparation_fiscale
    loc, id_flux = _semis_ttc(db_test)
    _generer(MARS)
    assert _triplet(db_test, loc, MARS) == (1000, 0, None)
    assert get_preparation_fiscale(SOC, 2026)['loyers_tva_comprise'] == {'nb': 0, 'montant': 0, 'premier': None}
    _payer(db_test, loc, MARS)
    d = get_preparation_fiscale(SOC, 2026)
    assert (d['loyers_encaisses'], d['tva_encaissee']) == (75361, 0)
    assert d['loyers_tva_comprise'] == {'nb': 1, 'montant': 75361, 'premier': id_flux}
    assert d['loyers_sans_tva_calculee']['nb'] == 0
    page = app_test.get(PAGE).get_data(as_text=True)
    assert MARQUE_TTC in page and f'href="/flux/{id_flux}/modifier"' in page and MARQUE_ECRAN not in page
    assert '1 loyer encaissé est saisi « TVA comprise » ( 753,61 € ) : sa TVA est comptée ici dans les loyers.' in _texte(page), _texte(page)
    csv = construire_export_csv(SOC, 2026)
    assert '1 loyer(s) saisi(s) TVA comprise (' in csv and 'Leur TVA est comptee dans les loyers.' in csv

def test_j2_l_etiquette_hors_tva_ne_couvre_pas_un_loyer_tva_comprise(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import get_preparation_fiscale
    loc_ht, loc_ttc, id_ttc = _semis_mixte(db_test)
    _payer(db_test, loc_ht, MARS)
    _payer(db_test, loc_ttc, MARS)
    d = get_preparation_fiscale(SOC, 2026)
    assert (d['loyers_encaisses'], d['tva_encaissee']) == (144598, 6124)
    assert d['loyers_tva_comprise'] == {'nb': 1, 'montant': 75361, 'premier': id_ttc}
    texte = _texte(app_test.get(PAGE).get_data(as_text=True))
    assert 'Hors TVA, sauf 1 loyer saisi « TVA comprise ». TVA encaissée en plus : 61,24 €' in texte, texte

def test_j3_aucun_signal_sans_loyer_tva_comprise(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import construire_export_csv, get_preparation_fiscale
    loc, _id_flux = _semis_s(db_test)
    _payer(db_test, loc, MARS)
    assert get_preparation_fiscale(SOC, 2026)['loyers_tva_comprise']['nb'] == 0
    assert MARQUE_TTC not in app_test.get(PAGE).get_data(as_text=True)
    assert 'saisi(s) TVA comprise' not in construire_export_csv(SOC, 2026)

@pytest.mark.parametrize('mixte', [False, True])
def test_j4_les_impayes_disent_les_loyers_tva_comprise(db_test, mixte):
    """Documentation retirée de la version publique."""
    if mixte:
        _semis_mixte(db_test)
        attendu = {'nombre': 2, 'montant': 144598, 'tva': 6124, 'tva_comprise': {'nombre': 1, 'montant': 75361}}
        phrase = "2 loyer(s), 1445.98 € dus et non payés à ce jour (hors TVA, sauf 1 loyer(s) saisi(s) TVA comprise : 753.61 €), "
    else:
        _semis_ttc(db_test)
        _generer(MARS)
        attendu = {'nombre': 1, 'montant': 75361, 'tva_comprise': {'nombre': 1, 'montant': 75361}}
        phrase = "1 loyer(s), 753.61 € dus et non payés à ce jour (dont 1 loyer(s) saisi(s) TVA comprise : 753.61 €), "
    assert _impayes(db_test) == attendu
    assert _notes_impayes() == ["Loyers de l'exercice non encaissés, à provisionner ou à suivre : " + phrase + "compris dans les recettes ci-dessus."]

def test_e7_une_ligne_ancienne_impayee(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.creances import bornes_annee_civile, loyers_non_encaisses
    id_societe, _id_bien, id_locataire = semis_simple(db_test)
    flux_sans_controle(db_test, 'F-ANCIEN', id_locataire, '2025-06', None, None, 65000)
    conn = lecture(db_test)
    try:
        assert loyers_non_encaisses(conn, id_societe, *bornes_annee_civile(2025)) == {'nombre': 1, 'montant': 65000}
    finally:
        conn.close()
