# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import inspect
import sqlite3

import pytest

from db.fiscal import tva_echeance as te
from db.fiscal.tva_echeance import (TEXTE_AVIS_BLOQUE, TEXTE_BLOQUE_FORFAIT_TTC, ContexteTVA, confrontation_tva, ligne_retiree,
                                    tva_du_flux)
from db.quittances_tva import refus_envoi_document, tva_document_flux
from db.relances_tva import garde_documents_cites
from tests.test_tvaloy_l2a1_periode import LOC, URL_T, _semer_fictif
from tests.test_tvaloy_l2a2b_envoi import _semer_texte_b, sans_propagation  # noqa: F401  (fixture)
from tests.test_tvaloy_l2b1_avis import MOIS, URL, URL_PDF, _apres, _page, _pdf, pdf_capture  # noqa: F401  (fixture)

T_REGUL = ("Document non établi : le bail est soumis à la TVA, mais il ne dit pas si les provisions pour charges sont régularisées "
           "chaque année. Renseignez ce réglage dans le bail.")
T_IMPOTS = ("Document non établi : le bail est soumis à la TVA, mais la part d'impôts refacturés (taxe foncière, TEOM) n'est pas "
            "renseignée. Indiquez-la dans le bail, même si elle vaut 0.")
T_INCOH = ("Document non établi : la part d'impôts refacturés saisie dans le bail dépasse les provisions pour charges, ou elle est "
           "négative. Corrigez-la dans le bail.")
T_TTC = ("Document non établi : un loyer saisi TVA comprise ne permet pas de calculer la TVA des impôts ou des charges. "
         "À vérifier avec votre cabinet.")
L_RETIREE = "{identite} : document non établi, bail à renseigner."
SIGNAL_FIGE = ("Bail à compléter : cette échéance garde la TVA calculée à sa création ; les prochaines échéances ne pourront pas "
               "être établies tant que le bail n'est pas complété.")
LIGNE_PREN = "Preneur Fictif : document non établi, bail à renseigner."

CONSTANTES = (('TEXTE_BAIL_A_RENSEIGNER_REGULARISATION', T_REGUL), ('TEXTE_BAIL_A_RENSEIGNER_IMPOTS', T_IMPOTS),
              ('TEXTE_IMPOTS_INCOHERENTS', T_INCOH), ('TEXTE_BLOQUE_TTC_CHARGES', T_TTC), ('LIGNE_RETIREE_BAIL', L_RETIREE),
              ('SIGNAL_BAIL_FIGE', SIGNAL_FIGE))

def ctx(statut, nature=None, taux_pdm=1000):
    return ContexteTVA(etat='taxe' if statut == 'taxe' else 'hors_champ', motif=None, nature=nature, taux_pdm=taux_pdm,
                       carte='IS' if statut != 'sans_carte' else None, statut=statut, adresse='1 rue Fictive')

HT = ctx('taxe', 'ht')
TTC = ctx('taxe', 'ttc')
NT = ctx('non_taxe', taux_pdm=0)
SC = ctx('sans_carte', taux_pdm=0)
V3 = ContexteTVA(etat='a_renseigner', motif='taux', nature=None, taux_pdm=0, carte='IS', statut='a_renseigner',
                 adresse='1 rue Fictive')

def _fige(loyer=61237, taux=None, tva=0):
    return tva_du_flux({'loyer_hc_appele': loyer, 'charges_appelees': 8000, 'taux_tva_pdm': taux, 'tva_appelee': tva})

F1 = _fige()
F2 = _fige(taux=0)
F3 = _fige(taux=1000, tva=6124)
F1_TTC = _fige(loyer=67361)
F3_TTC = _fige(loyer=67361, taux=1000, tva=0)

def _exige_confrontation():
    params = inspect.signature(confrontation_tva).parameters
    lu = {n: (params[n].kind.name, params[n].default) for n in ('forfait', 'regularisees', 'impots') if n in params}
    assert lu == {'forfait': ('KEYWORD_ONLY', 0), 'regularisees': ('KEYWORD_ONLY', None), 'impots': ('KEYWORD_ONLY', None)}, \
        f"confrontation_tva : paramètres neufs lus {lu}"

def _conf(figee, contexte, document, loyer=61237, **neufs):
    _exige_confrontation()
    return confrontation_tva(figee, contexte, loyer, 8000, 0, document, **neufs)

def _conn(db):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    return conn

def _exige_bail(conn):
    colonnes = {r[1] for r in conn.execute("PRAGMA table_info(locataires)").fetchall()}
    assert 'provisions_regularisees' in colonnes and 'impots_refactures' in colonnes, \
        "colonnes du bail absentes (P2-1a) : colonnes lues " + str(sorted(c for c in colonnes if c in ('provisions_regularisees', 'impots_refactures')))

def _bail(db, regularisees, impots):
    conn = sqlite3.connect(db)
    try:
        _exige_bail(conn)
        conn.execute("UPDATE locataires SET provisions_regularisees=?, impots_refactures=? WHERE id_locataire = ?",
                     (regularisees, impots, LOC))
        conn.commit()
    finally:
        conn.close()

def _flux_id(conn, mois):
    return conn.execute("SELECT id_transaction FROM flux_financiers WHERE id_locataire = ? AND mois_facturation = ?",
                        (LOC, mois)).fetchone()[0]

def _doc(db, code):
    """Documentation retirée de la version publique."""
    conn = _conn(db)
    try:
        return tva_document_flux(conn, {'id_transaction': _flux_id(conn, MOIS), 'id_locataire': LOC}, {'code': code})
    finally:
        conn.close()

def _garde(db, document):
    conn = _conn(db)
    try:
        return garde_documents_cites(conn, {LOC: [('Janvier 2026', _flux_id(conn, MOIS))]}, document)[LOC]
    finally:
        conn.close()

def test_k1_constantes_textes_exacts():
    lus = {nom: getattr(te, nom, None) for nom, _ in CONSTANTES}
    ecarts = {nom: lus[nom] for nom, attendu in CONSTANTES if lus[nom] != attendu}
    assert not ecarts, f"K1 : constantes absentes ou différentes : {sorted(ecarts)} ; premier écart : {next(iter(ecarts.values()))!r}"

def test_k2_signature_confrontation():
    _exige_confrontation()

def test_x1_f1_avis_bail_non_renseigne_bloque():
    c = _conf(F1, HT, 'avis', regularisees=None, impots=0)
    assert (c.cas, c.bloquant, c.corps_rendu, c.message, c.phrase) == ('F1xV4_bail', True, False, T_REGUL, None), f"X1 : lu {c}"
    assert ligne_retiree(c, 'Preneur Fictif') == LIGNE_PREN

@pytest.mark.parametrize('document', ['quittance', 'recu', 'relance', 'solde'])
def test_x2_f1_tous_documents_bloques(document):
    c = _conf(F1, HT, document, regularisees=None, impots=0)
    assert (c.bloquant, c.corps_rendu, c.phrase, c.message) == (True, False, None, T_REGUL), f"X2 {document} : lu {c}"

def test_x3_f1_ecran_non_bloquant():
    c = _conf(F1, HT, 'ecran', regularisees=None, impots=0)
    assert (c.bloquant, c.corps_rendu, c.message, c.phrase) == (False, True, T_REGUL, None), f"X3 : lu {c}"

def test_x4_f2_quittance_bloquee():
    c = _conf(F2, HT, 'quittance', regularisees=None, impots=0)
    assert (c.cas, c.bloquant) == ('F2xV4_bail', True), f"X4 : lu {c}"

def test_x5_f3_le_fige_fait_foi_signal():
    c = _conf(F3, HT, 'avis', regularisees=None, impots=0)
    assert (c.cas, c.bloquant, c.corps_rendu, c.message) == ('F3xV4_bail', False, True, SIGNAL_FIGE), f"X5 : lu {c}"
    assert ligne_retiree(c, 'Preneur Fictif') is None

def test_x6_impots_non_renseignes():
    c = _conf(F1, HT, 'avis', regularisees='oui', impots=None)
    assert c.message == T_IMPOTS, f"X6 : lu {c}"

def test_x7_impots_incoherents():
    c = _conf(F1, HT, 'avis', regularisees='oui', impots=9000)
    assert c.message == T_INCOH, f"X7 : lu {c}"

def test_x8_ttc_charges():
    c = _conf(F1_TTC, TTC, 'avis', loyer=67361, regularisees='oui', impots=3000)
    assert c.message == T_TTC, f"X8 : lu {c}"

def test_x9_bail_renseigne_avis_bloque_inchange():
    c = _conf(F1, HT, 'avis', regularisees='non', impots=0)
    attendu = TEXTE_AVIS_BLOQUE.format(adresse='1 rue Fictive', appele='692,37 €')
    assert (c.cas, c.message) == ('F1xV4', attendu), f"X9 : lu {c}"

def test_x10_le_bien_passe_avant_le_bail():
    c = _conf(F1, V3, 'avis', regularisees=None)
    assert c.cas == 'F1xV3' and (c.message or '').startswith('TVA à renseigner : la fiche du bien'), f"X10 : lu {c}"

def test_x11_bien_non_taxe_inchange():
    c = _conf(F1, NT, 'avis', regularisees=None)
    assert (c.cas, c.bloquant) == ('F1xV2', False), f"X11 : lu {c}"

def test_x11b_sans_carte_inchange():
    c = _conf(F1, SC, 'avis', regularisees=None)
    assert (c.cas, c.bloquant) == ('F1xV1', False), f"X11b : lu {c}"

def test_x12_f3_vivant_different_signal_diff():
    c = _conf(F3, HT, 'avis', regularisees='non', impots=0)
    assert (c.cas, c.bloquant) == ('F3xV4_diff', False), f"X12 : lu {c}"
    assert '69,24 €' in (c.message or ''), f"X12 : message {c.message!r}"

def test_x13_forfait_jamais_le_refus_du_bail():
    c = _conf(F1, HT, 'avis', forfait=8000, regularisees=None, impots=None)
    attendu = TEXTE_AVIS_BLOQUE.format(adresse='1 rue Fictive', appele='692,37 €')
    assert (c.cas, c.message) == ('F1xV4', attendu), f"X13 : lu {c}"

def test_x14_f3_ttc_forfait_le_fige_fait_foi():
    c = _conf(F3_TTC, TTC, 'avis', loyer=67361, forfait=8000, regularisees=None)
    assert (c.cas, c.bloquant, c.message) == ('F3xV4', False, None), f"X14 : lu {c}"

def test_d1_avis_apercu_f1_bail_vide(app_test, db_test):
    _semer_fictif(db_test, {MOIS: None})
    _bail(db_test, None, None)
    code, texte = _page(app_test, URL)
    assert code == 200 and T_REGUL in texte, f"D1 : code {code}, texte {texte[:300]!r}"
    assert 'Loyer HT' not in texte and 'Avis bloqué' not in texte

def test_d2_avis_pdf_f1_impots_manquants_409(app_test, db_test, pdf_capture):
    _semer_fictif(db_test, {MOIS: None})
    _bail(db_test, 'oui', None)
    code, texte = _pdf(app_test, pdf_capture)
    assert code == 409 and not pdf_capture, f"D2 : code {code}, moteur appelé {bool(pdf_capture)}"
    assert T_IMPOTS in texte, f"D2 : texte {texte[:300]!r}"

def test_d3_avis_trimestriel_f1_bail_vide(app_test, db_test):
    _semer_fictif(db_test, {'2026-01': None, '2026-02': None, '2026-03': None})
    _bail(db_test, None, None)
    code, texte = _page(app_test, f'/avis/{LOC}/trimestre?annee=2026&trimestre=1')
    assert code == 200 and T_REGUL in texte, f"D3 : code {code}, texte {texte[:300]!r}"
    assert 'Loyer HT' not in texte

def test_d4_quittance_mensuelle_impots_manquants(db_test):
    _semer_fictif(db_test, {MOIS: None})
    _bail(db_test, 'oui', None)
    res = _doc(db_test, 'quittance')
    assert res.get('doc_tva', {}).get('refus') == T_IMPOTS, f"D4 : refus {res.get('doc_tva', {}).get('refus')!r}"
    assert (refus_envoi_document(res, 'Preneur Fictif') or {}).get('ligne_retiree') == LIGNE_PREN

def test_d5_recu_regularisation_manquante(db_test):
    _semer_fictif(db_test, {MOIS: None})
    _bail(db_test, None, None)
    res = _doc(db_test, 'recu')
    assert res.get('doc_tva', {}).get('refus') == T_REGUL, f"D5 : refus {res.get('doc_tva', {}).get('refus')!r}"

def test_d6_quittance_trimestrielle_impots_incoherents(app_test, db_test):
    _semer_fictif(db_test, {'2026-01': None, '2026-02': None, '2026-03': None})
    _bail(db_test, 'oui', 9000)
    code, texte = _page(app_test, URL_T)
    assert code == 200 and T_INCOH in texte, f"D6 : code {code}, texte {texte[:300]!r}"
    assert 'Loyer HT' not in texte and 'TVA 10 %' not in texte

def test_d7_relance_impots_incoherents_bloquee(db_test):
    _semer_fictif(db_test, {MOIS: None})
    _bail(db_test, 'oui', 9000)
    garde = _garde(db_test, 'relance')
    assert garde['bloquant'] and T_INCOH in (garde['message'] or ''), f"D7 : garde {garde}"
    assert garde['mois_bloquants'] == ['Janvier 2026']

def test_d8_avis_f3_signal_et_pdf_emis(app_test, db_test, sans_propagation, pdf_capture):
    _semer_fictif(db_test, {MOIS: (1000, 6124)})
    _bail(db_test, None, None)
    code, texte = _page(app_test, URL)
    assert code == 200 and SIGNAL_FIGE in texte, f"D8 : code {code}, texte {texte[:300]!r}"
    assert _apres(texte, 'TVA 10 %') == '61,24' and 'Document non établi' not in texte
    code_pdf, _ = _pdf(app_test, pdf_capture)
    assert code_pdf == 200 and pdf_capture, f"D8 PDF : code {code_pdf}, moteur appelé {bool(pdf_capture)}"

def test_d11_bail_au_forfait_jamais_le_refus_du_bail(app_test, db_test):

    _semer_fictif(db_test, {MOIS: None}, forfait=True)
    _bail(db_test, None, None)
    res = _doc(db_test, 'quittance')
    assert res['doc_tva']['refus'] is None, f"D11 : refus {res['doc_tva']['refus']!r}"
    code, texte = _page(app_test, URL)
    assert code == 200 and 'Avis bloqué' in texte and 'Document non établi' not in texte, f"D11 : texte {texte[:300]!r}"

def test_d12_bail_renseigne_avis_bloque_inchange(app_test, db_test):

    _semer_fictif(db_test, {MOIS: None})
    _bail(db_test, 'oui', 0)
    code, texte = _page(app_test, URL)
    assert code == 200 and 'Avis bloqué' in texte and 'Document non établi' not in texte, f"D12 : texte {texte[:300]!r}"

def test_d9_temoin_texte_b_avis(app_test, db_test, sans_propagation):
    _semer_texte_b(db_test)
    code, texte = _page(app_test, URL)
    assert code == 200 and TEXTE_BLOQUE_FORFAIT_TTC in texte, f"D9 : code {code}, texte {texte[:300]!r}"

def test_d9b_temoin_texte_b_quittance(db_test):
    _semer_fictif(db_test, {MOIS: None}, nature='ttc', forfait=True, loyer_appele=67361)
    res = _doc(db_test, 'quittance')
    assert res['doc_tva']['refus'] == TEXTE_BLOQUE_FORFAIT_TTC, f"D9b : refus {res['doc_tva']['refus']!r}"

def test_d10_temoin_avis_f3_sans_bail(app_test, db_test):
    _semer_fictif(db_test, {MOIS: (1000, 6124)})
    code, texte = _page(app_test, URL)
    assert code == 200 and _apres(texte, 'TVA 10 %') == '61,24', f"D10 : code {code}, texte {texte[:300]!r}"

def test_d13_temoin_quittance_et_relance_f3_sans_bail(db_test):
    _semer_fictif(db_test, {MOIS: (1000, 6124)})
    res = _doc(db_test, 'quittance')
    assert res['doc_tva']['refus'] is None, f"D13 : refus {res['doc_tva']['refus']!r}"
    assert not _garde(db_test, 'relance')['bloquant']
