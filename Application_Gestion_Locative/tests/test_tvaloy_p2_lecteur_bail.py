# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import ast
import sqlite3

import pytest

from db.fiscal import tva_echeance as te
from db.fiscal.tva_echeance import (LIGNE_RETIREE_ILLISIBLE, SIGNAL_BAIL_FIGE, TEXTE_TVA_ILLISIBLE, ContexteTVA, TvaIllisible,
                                    figement_tva, libelle_mois_tva, parametres_bail_tva, tva_du_flux, tva_echeance)
from tests.test_tvaloy_l2a1_periode import LOC, URL_T, _semer_fictif
from tests.test_tvaloy_l2a2b_envoi import (TX, _contact, _nb_communications, courriel, date_de_fevrier,  # noqa: F401  (fixtures)
                                           sans_propagation)
from tests.test_tvaloy_l2b1_avis import MOIS, URL, URL_PDF, _page, _pdf, _sql, pdf_capture  # noqa: F401  (fixture)
from tests.test_tvaloy_p2_documents import _bail, _conn, _doc, _flux_id, _garde
from tests.test_verrou_un_seul_calcul_ir import _fichiers_production

CTX_HT = ContexteTVA(etat=te.ETAT_TAXE, motif=None, nature='ht', taux_pdm=2000, carte='IS', statut='taxe')

def _conn_bail(**colonnes):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(':memory:')
    conn.execute("CREATE TABLE locataires (id_locataire TEXT, type_charges TEXT, mode_charges_commercial TEXT, "
                 "provisions_regularisees TEXT, impots_refactures)")
    conn.execute("INSERT INTO locataires VALUES ('L', ?, ?, ?, ?)",
                 (colonnes.get('type_charges'), colonnes.get('mode_charges_commercial'),
                  colonnes.get('provisions_regularisees'), colonnes.get('impots_refactures')))
    return conn

def _lu(charges=8000, **colonnes):
    return parametres_bail_tva(_conn_bail(**colonnes), 'L', charges)

def test_lecteur_normalise_le_reglage_de_regularisation():
    assert _lu(provisions_regularisees='Oui ')['regularisees'] == 'oui'
    assert _lu(provisions_regularisees=' NON')['regularisees'] == 'non'
    assert _lu(provisions_regularisees='peut-être')['regularisees'] is None
    assert _lu(provisions_regularisees='')['regularisees'] is None
    assert _lu(provisions_regularisees=None)['regularisees'] is None

def test_lecteur_impots_entier_ou_rien():
    assert _lu(impots_refactures=None)['impots'] is None
    assert _lu(impots_refactures=1250)['impots'] == 1250
    assert _lu(impots_refactures=0)['impots'] == 0
    assert _lu(impots_refactures=12.5)['impots'] is None
    assert _lu(impots_refactures='abc')['impots'] is None

def test_lecteur_forfait_et_provisions():
    assert _lu(type_charges='Forfait')['forfait'] == 8000
    assert _lu(mode_charges_commercial='forfait_contractuel')['forfait'] == 8000
    assert _lu(type_charges='Provision')['forfait'] == 0
    assert _lu(type_charges='Forfait', charges=None)['forfait'] == 0
    assert _lu(type_charges='Forfait', charges=-1000)['forfait'] == 0

def test_lecteur_locataire_inconnu():
    assert parametres_bail_tva(_conn_bail(), 'INCONNU', 8000) == {'forfait': 0, 'regularisees': None, 'impots': None}

@pytest.mark.parametrize('colonne', [{'type_charges': 'Forfait'}, {'mode_charges_commercial': 'forfait_contractuel'}])
def test_lecteur_bail_au_forfait_ignore_les_reglages_et_ne_refuse_jamais(colonne):
    lu = _lu(provisions_regularisees='oui', impots_refactures=5000, **colonne)
    assert lu == {'forfait': 8000, 'regularisees': None, 'impots': None}
    e = tva_echeance(61237, 8000, 0, CTX_HT, **{'forfait': lu['forfait'], 'regularisees': lu['regularisees'], 'impots': lu['impots']})
    assert e.statut == 'taxe' and e.charges_dans_base == 8000

_NOMS_BAIL = ('provisions_regularisees', 'impots_refactures')
_APPELS_ATTENDUS = {('db/avis_tva.py', 'tva_avis'), ('db/quittances_tva.py', 'tva_document_flux'),
                    ('db/quittances_tva.py', 'lecture_tva_periode'), ('db/fiscal/tva_echeance.py', 'refus_tva_document'),
                    ('db/fiscal/tva_echeance.py', 'garde_flux_cites'), ('db/tva_geste.py', 'preparer')}

def _noeuds(noeud, fonction=None):
    for enfant in ast.iter_child_nodes(noeud):
        f = fonction
        if fonction is None and isinstance(enfant, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            f = enfant.name
        yield enfant, f
        yield from _noeuds(enfant, f)

def _production():
    for chemin, rel in _fichiers_production():
        try:
            arbre = ast.parse(chemin.read_text(encoding='utf-8-sig'))
        except SyntaxError:                                                    # pragma: no cover
            continue
        yield rel, arbre

def _cites_bail(arbre):
    """Documentation retirée de la version publique."""
    return {f or '<module>' for n, f in _noeuds(arbre)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and any(nom in n.value for nom in _NOMS_BAIL)}

_ECRIVAINS_BAIL = {('db/choix_formulaire.py', '<module>'), ('routes/locataires.py', 'locataires_ajouter'),
                   ('routes/locataires.py', 'locataires_modifier')}

def test_verrou_les_colonnes_du_bail_ne_sont_citees_que_par_la_liste_fermee():
    intrus, ecrivains = [], set()
    for rel, arbre in _production():
        for f in _cites_bail(arbre):
            if rel == 'db/migration_tvaloy_p2_bail.py' or (rel == 'db/fiscal/tva_echeance.py' and f == 'parametres_bail_tva'):
                continue
            if (rel, f) in _ECRIVAINS_BAIL:
                ecrivains.add((rel, f))
                continue
            intrus.append((rel, f))
    assert intrus == [], f"colonnes du bail citées hors de la liste fermée : {sorted(intrus)}"
    assert ecrivains == _ECRIVAINS_BAIL, f"écrivain de la liste fermée qui ne cite plus le bail : {_ECRIVAINS_BAIL - ecrivains}"
    assert any(rel == 'db/fiscal/tva_echeance.py' and 'parametres_bail_tva' in _cites_bail(arbre) for rel, arbre in _production()), \
        "témoin : le lecteur doit citer les colonnes"

def _appels_confrontation():
    trouves = []
    for rel, arbre in _production():
        for n, f in _noeuds(arbre):
            if isinstance(n, ast.Call) and (getattr(n.func, 'id', None) == 'confrontation_tva'
                                           or getattr(n.func, 'attr', None) == 'confrontation_tva'):
                trouves.append((rel, f, n))
    return trouves

def test_verrou_chaque_appel_de_confrontation_passe_le_bail_par_le_lecteur_et_les_charges_du_flux():
    appels = _appels_confrontation()
    assert {(rel, f) for rel, f, _ in appels} == _APPELS_ATTENDUS, \
        f"appels trouvés : {sorted({(rel, f) for rel, f, _ in appels})}"
    for rel, f, n in appels:
        assert not [k.arg for k in n.keywords if k.arg in ('forfait', 'regularisees', 'impots')], (rel, f)
        etoiles = [k for k in n.keywords if k.arg is None]
        assert len(etoiles) == 1, (rel, f, 'un seul **')
        lecteur = etoiles[0].value
        assert isinstance(lecteur, ast.Call) and getattr(lecteur.func, 'id', None) == 'parametres_bail_tva', (rel, f)
        assert len(n.args) >= 4 and len(lecteur.args) == 3, (rel, f)
        assert ast.dump(lecteur.args[2]) == ast.dump(n.args[3]), (rel, f, 'les charges du flux, pas une autre valeur')

def _flux(**autres):
    d = {'loyer_hc_appele': 100000, 'charges_appelees': 15000, 'taux_tva_pdm': 2000, 'tva_appelee': 11500}
    d.update(autres)
    return d

def test_f10_d_p2_12_base_figee_a_zero_sur_tva_comprise_illisible():
    with pytest.raises(TvaIllisible):
        tva_du_flux(_flux(loyer_hc_appele=110000, tva_appelee=0, tva_base_ht=0))

def test_figement_franchise_loyer_zero_ne_fige_pas_de_base():
    assert figement_tva(0, 0, CTX_HT, regularisees='oui', impots=None) == (2000, 0, None)

def test_figement_franchise_relu_sans_illisible():
    e = tva_du_flux(_flux(loyer_hc_appele=0, charges_appelees=0, tva_appelee=0, tva_base_ht=None))
    assert e.tva == 0 and e.statut == 'taxe'

@pytest.mark.parametrize('impots', [None, 5000])
def test_credit_de_charges_taxe_sur_le_loyer_seul_total_au_centime(impots):
    e = tva_echeance(61237, -1000, 0, CTX_HT, 0, regularisees='non', impots=impots)
    tva = te.tva_du_loyer(61237, 2000, 'ht')
    assert e.statut == 'taxe' and e.tva == tva and e.tva_en_sus == tva and e.base_ht == 61237
    assert e.total == 61237 + tva - 1000

def test_credit_de_charges_bail_au_forfait_aucune_exception():
    lu = _lu(charges=-1000, type_charges='Forfait')
    assert lu['forfait'] == 0
    e = tva_echeance(61237, -1000, 0, CTX_HT, **lu)
    assert e.statut == 'taxe' and e.total == 61237 + e.tva - 1000

def test_credit_de_charges_avis_ouvert_sans_refus(app_test, db_test):
    _semer_fictif(db_test, {MOIS: (1000, 6124)})
    _bail(db_test, 'non', None)
    _sql(db_test, "DROP TRIGGER IF EXISTS trg_tva_flux_update")
    _sql(db_test, "UPDATE flux_financiers SET charges_appelees = -1000, total_appele = 61237 + 6124 - 1000 "
                  "WHERE id_locataire = ? AND mois_facturation = ?", (LOC, MOIS))
    code, texte = _page(app_test, URL)
    assert code == 200 and 'Document non établi' not in texte and 'TVA illisible' not in texte
    from routes.locatif.avis import _calculer_montants_avis
    m = _calculer_montants_avis({'id_locataire': LOC}, MOIS)
    assert (m['loyer_ttc'], m['charges'], m['total_brut'], m['refus']) == (61237 + 6124, -1000, 61237 + 6124 - 1000, None)

@pytest.mark.parametrize('regularisees, impots', [('oui', 5000), ('non', 5000), (None, 5000), ('oui', None)])
def test_d3_provisions_nulles_impots_au_bail_taxe_sur_le_loyer_seul(regularisees, impots):
    e = tva_echeance(61237, 0, 0, CTX_HT, regularisees=regularisees, impots=impots)
    tva = te.tva_du_loyer(61237, 2000, 'ht')
    assert (e.statut, e.motif, e.base_ht, e.tva, e.charges_dans_base) == (te.TAXE, None, 61237, tva, 0)

def test_d3_limite_connue_provisions_inferieures_aux_impots_refus():

    e = tva_echeance(61237, 3000, 0, CTX_HT, regularisees='oui', impots=5000)
    assert e.statut == te.IMPOTS_INCOHERENTS and e.tva is None

def test_quittance_trimestrielle_f3_bail_non_renseigne_signal_et_document_etabli(app_test, db_test):
    _semer_fictif(db_test, {m: (1000, 6124) for m in ('2026-01', '2026-02', '2026-03')})
    code, texte = _page(app_test, URL_T)
    assert code == 200 and 'Loyer HT' in texte

def test_lecture_periode_f3_bail_non_renseigne_signal_qui_nomme_les_mois():

    figee = tva_du_flux(_flux())
    c = te.confrontation_tva(figee, CTX_HT, 100000, 15000, 0, 'quittance', forfait=0, regularisees=None, impots=None)
    assert (c.cas, c.bloquant) == ('F3xV4_bail', False)
    lu = te.lecture_periode([('Janvier 2026', figee, c), ('Février 2026', figee, c)])
    assert lu['message'].startswith(SIGNAL_BAIL_FIGE) and 'Janvier 2026, Février 2026' in lu['message']
    assert not lu['bloquant'] and lu['affichee']

def test_relance_f3_bail_non_renseigne_signal_non_bloquant(db_test):
    _semer_fictif(db_test, {MOIS: (1000, 6124)})
    garde = _garde(db_test, 'relance')
    assert SIGNAL_BAIL_FIGE in (garde['signal'] or '') and not garde['bloquant'], garde

def _semer_base_illisible(db, famille, mois=('2026-01',)):
    """Documentation retirée de la version publique."""
    if famille == 'hors_bornes':
        _semer_fictif(db, {m: (1000, 6124) for m in mois})
        base = 1
    else:
        _semer_fictif(db, {m: (1000, 0) for m in mois}, nature='ttc', loyer_appele=67361)
        base = 100
    _sql(db, "DROP TRIGGER IF EXISTS trg_tva_flux_update")
    _sql(db, "UPDATE flux_financiers SET tva_base_ht = ? WHERE id_locataire = ? AND mois_facturation = ?", (base, LOC, '2026-01'))
    _contact(db)

FAMILLES = ['hors_bornes', 'ttc_base']

@pytest.mark.parametrize('famille', FAMILLES)
def test_refus_lisible_avis_apercu_et_pdf(app_test, db_test, sans_propagation, pdf_capture, famille):
    _semer_base_illisible(db_test, famille)
    code, texte = _page(app_test, URL)
    assert code == 200 and TEXTE_TVA_ILLISIBLE.format(mois='Janvier 2026', identite='Preneur Fictif') in texte
    code_pdf, _ = _pdf(app_test, pdf_capture)
    assert code_pdf == 409 and not pdf_capture

@pytest.mark.parametrize('famille', FAMILLES)
def test_refus_lisible_quittance_mensuelle(db_test, sans_propagation, famille):
    _semer_base_illisible(db_test, famille)
    res = _doc(db_test, 'quittance')
    assert (res['doc_tva']['refus'] or '').startswith('TVA illisible'), res['doc_tva']['refus']

@pytest.mark.parametrize('famille', FAMILLES)
def test_refus_lisible_quittance_de_periode(app_test, db_test, sans_propagation, famille):
    _semer_base_illisible(db_test, famille, ('2026-01', '2026-02', '2026-03'))
    code, texte = _page(app_test, URL_T)
    assert code == 200 and 'TVA illisible' in texte and 'Janvier 2026' in texte and 'Loyer HT' not in texte

@pytest.mark.parametrize('famille', FAMILLES)
def test_refus_lisible_relance(db_test, sans_propagation, famille):
    _semer_base_illisible(db_test, famille)
    garde = _garde(db_test, 'relance')
    assert garde['bloquant'] and 'TVA illisible' in garde['message'] and 'Janvier 2026' in garde['message'], garde

@pytest.mark.parametrize('famille', FAMILLES)
def test_refus_lisible_envoi_groupe_ligne_retiree(app_test, db_test, courriel, sans_propagation, famille):
    _semer_base_illisible(db_test, famille)
    r = app_test.post("/quittances/envoyer-mois", data={"mois": "2026-01", "ids": [TX]})
    assert r.status_code == 200, r.status_code
    import html as html_lib
    corps = html_lib.unescape(r.get_data(as_text=True))
    assert LIGNE_RETIREE_ILLISIBLE.format(mois=libelle_mois_tva("2026-01"), identite="Preneur Fictif") in corps
    assert len(courriel.ouvertures) == 0 and _nb_communications(db_test) == 0

@pytest.mark.parametrize('taux, tva, attendu', [(None, 0, False), (0, 0, False), (1000, 6124, True), (None, 500, True)],
                         ids=['taux_null_tva_0', 'taux_0_tva_0', 'taux_fige', 'tva_sans_taux_illisible'])
def test_k1_la_garde_d_habitation_lit_le_fige_par_la_porte(taux, tva, attendu):
    from db.quittances_tva import _porte_une_tva_figee
    assert _porte_une_tva_figee({'loyer_hc_appele': 61237, 'charges_appelees': 8000, 'taux_tva_pdm': taux,
                                 'tva_appelee': tva}) is attendu
