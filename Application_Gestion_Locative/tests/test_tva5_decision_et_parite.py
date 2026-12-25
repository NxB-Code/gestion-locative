# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import sqlite3
from fractions import Fraction

import pytest

from db.core import get_db_context
from db.fiscal import tva_echeance as te
from db.fiscal.encaissements import encaisse_societe
from db.fiscal.tva_etat_bien import etats_tva_biens
from db.fiscal.tva_lmnp import _calcul_bien_mois, get_tva_collectee_is, regime_carte_tva
from tests.test_tva5_echeance_pure import bail_regularise_sans_impots  # noqa: F401  (fixture : bail renseigné, P2)

pytestmark = pytest.mark.usefixtures('bail_regularise_sans_impots')

MOIS = '2026-03'
DATE_PAIEMENT = '2026-03-10'

def _ouvrir(db):
    c = sqlite3.connect(db)
    c.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2015', '')")
    return c

def _societe(c, ident, regime, case, cloture='31/12'):
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, assujetti_tva, "
              "date_cloture_exercice, archive) VALUES (?, ?, ?, 'SCI', ?, ?, 0)", (ident, 'Soc ' + ident, regime, case, cloture))

def _bien(c, ident, societe, taux, nature=None, usage='commercial', locataire=True):
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, taux_tva, type_activite_lmnp, surface_m2, "
              "archive) VALUES (?, ?, ?, ?, ?, '', 100, 0)", (ident, societe, 'Adresse ' + ident, usage, taux))
    if locataire:
        c.execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete) VALUES (?, ?, ?)",
                  ('L' + ident, ident, 'P.G. ' + ident))
    if nature is not None:
        c.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)",
                  ('tva_nature_loyer:' + ident, nature, societe))

def _flux(c, idf, locataire, loyer, charges, taux_pdm, tva_en_sus, encaisse=None, mois=MOIS, date=DATE_PAIEMENT):
    total = loyer + tva_en_sus + charges
    c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
              "total_appele, total_encaisse_reel, date_encaissement, statut_paiement, archive, taux_tva_pdm, tva_appelee) "
              "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Soldé', 0, ?, ?)",
              (idf, mois, locataire, loyer, charges, total, total if encaisse is None else encaisse, date, taux_pdm, tva_en_sus))

def _flux_du_bien(conn, id_bien):
    return conn.execute("SELECT f.* FROM flux_financiers f JOIN locataires l ON l.id_locataire = f.id_locataire "
                        "WHERE l.id_bien_affecte = ?", (id_bien,)).fetchone()

def _semer_d1(db):
    c = _ouvrir(db)
    _societe(c, 'S-IS', 'IS', 1)
    _societe(c, 'S-LMNP-NON', 'LMNP', 0)
    _societe(c, 'S-IR', 'IR', 1)
    _societe(c, 'S-VIDE', '', 1)
    _bien(c, 'D1-1', 'S-IS', 10.0, nature='non_soumis')
    _bien(c, 'D1-2', 'S-LMNP-NON', 10.0, nature='ht', usage='meuble')
    _bien(c, 'D1-3', 'S-IR', 10.0, nature='ht')
    _bien(c, 'D1-3b', 'S-VIDE', 10.0, nature='ht')
    _bien(c, 'D1-4', 'S-IS', 10.0)
    _bien(c, 'D1-5', 'S-IS', 10.0, nature='ttc')
    _bien(c, 'D2-1', 'S-IS', 10.0, nature='ht')
    c.commit()
    c.close()

@pytest.mark.parametrize('bien,statut,motif,carte', [
    ('D1-1', 'a_renseigner', 'contradiction', 'IS'),
    ('D1-2', 'sans_carte', None, None),
    ('D1-3', 'sans_carte', None, None),
    ('D1-3b', 'sans_carte', None, None),
    ('D1-4', 'a_renseigner', 'nature', 'IS'),
    ('D1-5', 'taxe', None, 'IS'),
    ('D2-1', 'taxe', None, 'IS'),
])
def test_d1_statut_de_chaque_chemin(db_test, bien, statut, motif, carte):
    _semer_d1(db_test)
    with get_db_context() as conn:
        x = te.contexte_tva_du_bien(conn, bien)
    assert (x.statut, x.motif, x.carte) == (statut, motif, carte)
    assert x.adresse == 'Adresse ' + bien

def test_d1_les_cinq_chemins_ne_montrent_aucune_tva_et_totalisent_550_sauf_le_5_qui_la_met_dans_le_loyer(db_test):
    _semer_d1(db_test)
    with get_db_context() as conn:
        for bien in ('D1-1', 'D1-2', 'D1-3', 'D1-3b', 'D1-4'):
            e = te.tva_echeance(50000, 5000, 0, te.contexte_tva_du_bien(conn, bien))
            assert (e.tva, e.base_ht, e.loyer_ttc, e.taux_pdm, e.tva_en_sus, e.total) == (None, None, None, None, 0, 55000), bien
        e5 = te.tva_echeance(50000, 5000, 0, te.contexte_tva_du_bien(conn, 'D1-5'))
        assert (e5.nature, e5.base_ht, e5.tva, e5.loyer_ttc, e5.tva_en_sus, e5.total) == ('ttc', 45455, 4545, 50000, 0, 55000)

def test_d2_le_saule_taxe_montre_sa_tva_hors_taxe_600(db_test):
    _semer_d1(db_test)
    with get_db_context() as conn:
        x = te.contexte_tva_du_bien(conn, 'D2-1')
        e = te.tva_echeance(50000, 5000, 0, x)
    assert (x.nature, x.taux_pdm) == ('ht', 1000)
    assert (e.base_ht, e.tva, e.loyer_ttc, e.charges_hors_base, e.total) == (50000, 5000, 55000, 5000, 60000)

def test_bien_inconnu_ou_locataire_sans_bien_pas_de_contexte_pas_d_exception(db_test):
    _semer_d1(db_test)
    with get_db_context() as conn:
        assert te.contexte_tva_du_bien(conn, 'INCONNU') is te.CONTEXTE_SANS_BIEN
        e = te.tva_echeance(80120, 0, 0, te.CONTEXTE_SANS_BIEN)
    assert (e.statut, e.tva, e.total) == ('sans_carte', None, 80120)

def test_d7_contextes_societe_egal_contexte_du_bien_pour_chaque_bien_et_un_seul_appel(db_test, monkeypatch):
    _semer_d1(db_test)
    appels = []
    reel = te.etats_tva_biens

    def compte(conn, id_societe, biens=frozenset()):
        appels.append(id_societe)
        return reel(conn, id_societe, biens)

    monkeypatch.setattr(te, 'etats_tva_biens', compte)
    with get_db_context() as conn:
        dico = te.contextes_tva_societe(conn, 'S-IS')
        assert appels == ['S-IS']
        assert sorted(dico) == ['D1-1', 'D1-4', 'D1-5', 'D2-1']
        appels.clear()
        for bien, x in dico.items():
            assert te.contexte_tva_du_bien(conn, bien) == x, bien
        assert len(appels) == 4
        appels.clear()
        assert te.contextes_tva_societe(conn, 'S-IR')['D1-3'].statut == 'sans_carte'
        assert appels == []

def test_d7_le_nombre_d_appels_ne_croit_pas_avec_les_locataires(db_test, monkeypatch):
    c = _ouvrir(db_test)
    _societe(c, 'S-D7', 'IS', 1)
    for i in range(20):
        _bien(c, f'D7-{i:02d}', 'S-D7', 10.0, nature='ht')
    c.commit()
    c.close()
    appels = []
    reel = te.etats_tva_biens
    monkeypatch.setattr(te, 'etats_tva_biens', lambda conn, s, b=frozenset(): (appels.append(s), reel(conn, s, b))[1])
    with get_db_context() as conn:
        te.contextes_tva_societe(conn, 'S-D7')
    assert appels == ['S-D7']

def test_refus_tva_document_selon_la_matrice_sur_une_base(db_test, monkeypatch):
    c = _ouvrir(db_test)
    _societe(c, 'S-G', 'IS', 1)
    _bien(c, 'G-OK', 'S-G', 10.0, nature='ht')
    _bien(c, 'G-NS', 'S-G', 10.0, nature='non_soumis')
    _bien(c, 'G-SANS', 'S-G', 10.0, nature='ht', locataire=False)
    c.execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete) VALUES ('L-SANS-BIEN', NULL, 'Sans bien')")
    _flux(c, 'F-OK-ANCIEN', 'LG-OK', 50000, 5000, None, 0)
    _flux(c, 'F-NS-FIGE', 'LG-NS', 50000, 5000, 1000, 5000)
    _flux(c, 'F-NS-ANCIEN', 'LG-NS', 50000, 5000, None, 0, mois='2026-04')
    _flux(c, 'F-SANS-BIEN', 'L-SANS-BIEN', 50000, 5000, None, 0)
    c.commit()
    c.close()
    appels = []
    reel = te.etats_tva_biens
    monkeypatch.setattr(te, 'etats_tva_biens', lambda conn, s, b=frozenset(): (appels.append(s), reel(conn, s, b))[1])

    def refus(idf, document, contextes=None):
        with get_db_context() as conn:
            f = conn.execute("SELECT * FROM flux_financiers WHERE id_transaction = ?", (idf,)).fetchone()
            return te.refus_tva_document(conn, f, document, contextes)

    assert refus('F-OK-ANCIEN', 'avis').startswith('Avis bloqué : cette échéance a été créée sans calcul de TVA')
    for doc in ('quittance', 'recu', 'relance', 'solde'):
        assert refus('F-OK-ANCIEN', doc) is None, doc

    for doc in ('avis', 'quittance', 'recu', 'relance', 'solde'):
        assert refus('F-NS-ANCIEN', doc).startswith('TVA à renseigner'), doc
        assert refus('F-NS-FIGE', doc).endswith('Cette échéance porte une TVA figée.'), doc

    assert refus('F-SANS-BIEN', 'avis') is None

    with get_db_context() as conn:
        dico = te.contextes_tva_societe(conn, 'S-G')
    appels.clear()
    assert refus('F-OK-ANCIEN', 'avis', dico).startswith('Avis bloqué')
    assert refus('F-NS-FIGE', 'quittance', dico) is not None
    assert appels == []

NATURES = ('ht', 'ttc')
TAUX = (10.0, 20.0, 5.5, 8.5)
LOYERS = (50000, 100005, 100015, 300009, 4, 0, 100025, 100011, 100300, 100100)
CHARGES = (0, 5000)
PANEL = [(n, t, loyer, ch) for n in NATURES for t in TAUX for loyer in LOYERS for ch in CHARGES]

def _exacte(loyer, taux_pdm, nature):
    """Documentation retirée de la version publique."""
    return Fraction(loyer * taux_pdm, 10000 if nature == 'ht' else 10000 + taux_pdm)

def _demi_haut(x):
    return (x + Fraction(1, 2)).__floor__()

def _semer_panel(db, societe, regime):
    c = _ouvrir(db)
    _societe(c, societe, regime, 1)
    ids = []
    for k, (nature, taux, loyer, charges) in enumerate(PANEL):
        ident = f'{societe}-{k:03d}'
        pdm = int(round(taux * 100))
        tva = _demi_haut(_exacte(loyer, pdm, nature))
        _bien(c, ident, societe, taux, nature=nature)
        _flux(c, 'F' + ident, 'L' + ident, loyer, charges, pdm, tva if nature == 'ht' else 0)
        ids.append(ident)
    c.commit()
    c.close()
    return ids

def test_le_panel_fait_160_flux_par_societe_et_320_sur_les_deux():
    assert len(PANEL) == 160 and len(set(PANEL)) == 160 and 2 * len(PANEL) == 320

def test_garde_d_arrondi_exactement_10_flux_par_societe_dont_la_tva_demi_haut_differe_de_la_tva_au_pair():
    differents = [(n, t, loyer, ch) for (n, t, loyer, ch) in PANEL
                  if _demi_haut(_exacte(loyer, int(round(t * 100)), n)) != round(_exacte(loyer, int(round(t * 100)), n))]
    assert len(differents) == 10
    assert {(n, t, loyer) for (n, t, loyer, _ch) in differents} == {
        ('ht', 10.0, 100005), ('ht', 10.0, 100025), ('ht', 5.5, 100300), ('ht', 8.5, 100100), ('ttc', 20.0, 100011)}

@pytest.mark.parametrize('societe,regime,carte', [('PAR-IS', 'IS', 'IS'), ('PAR-LM', 'LMNP', 'LMNP')])
def test_tva5_parite_document_fonction_carte(db_test, societe, regime, carte):
    """Documentation retirée de la version publique."""
    ids = _semer_panel(db_test, societe, regime)
    differents = 0
    natures_lues = {}
    with get_db_context() as conn:
        soc = conn.execute("SELECT * FROM societes WHERE id_societe = ?", (societe,)).fetchone()
        assert regime_carte_tva(soc) == carte
        contextes = te.contextes_tva_societe(conn, societe)
        etats = {e['id_bien']: e for e in etats_tva_biens(conn, societe, frozenset(ids))}
        assert len(ids) == 160 == len(contextes)
        for ident, (nature, taux, loyer, charges) in zip(ids, PANEL):
            pdm = int(round(taux * 100))
            exacte = _exacte(loyer, pdm, nature)
            attendue = _demi_haut(exacte)
            differents += attendue != round(exacte)
            f = te.tva_du_flux(_flux_du_bien(conn, ident))
            v = te.tva_echeance(loyer, charges, 0, contextes[ident])
            cle = (nature, taux, loyer, charges)

            assert f.tva == v.tva == attendue, cle
            assert (f.base_ht, f.loyer_ttc, f.total) == (v.base_ht, v.loyer_ttc, v.total), cle
            assert f.base_ht + f.tva == f.loyer_ttc, cle
            natures_lues[(nature, taux, loyer)] = f.nature

            debits = _calcul_bien_mois(conn, societe, etats[ident], MOIS, 'debits')
            assert (debits['ht'], debits['tva'], debits['ttc']) == (f.base_ht, f.tva, f.loyer_ttc), cle

            enc = _calcul_bien_mois(conn, societe, etats[ident], MOIS, 'encaissements')
            assert enc['tva'] == f.tva, cle
    assert differents == 10

    for taux in TAUX:
        assert natures_lues[('ht', taux, 0)] == natures_lues[('ttc', taux, 0)] == 'indeterminee'
    for taux in (10.0, 5.5, 8.5):
        assert natures_lues[('ht', taux, 4)] == natures_lues[('ttc', taux, 4)] == 'indeterminee'
    assert natures_lues[('ht', 20.0, 4)] == 'ht' and natures_lues[('ttc', 20.0, 4)] == 'ttc'
    for (nature, taux, loyer), lue in natures_lues.items():
        if loyer not in (0, 4):
            assert lue == nature, (nature, taux, loyer)

def test_loyer_0_04_a_20_pour_cent_le_flux_porte_2000_1_hors_taxe_et_la_ttc_donne_tva_0_01_base_0_03():
    e = te.tva_echeance(4, 0, 0, te.ContexteTVA('taxe', None, 'ht', 2000, 'IS', 'taxe', 'x'))
    assert (e.tva, e.base_ht) == (1, 4)
    e = te.tva_echeance(4, 0, 0, te.ContexteTVA('taxe', None, 'ttc', 2000, 'IS', 'taxe', 'x'))
    assert (e.tva, e.base_ht, e.loyer_ttc) == (1, 3, 4)

def test_temoin_la_carte_est_identique_avant_et_apres_le_gel_des_flux(db_test):
    c = _ouvrir(db_test)
    _societe(c, 'TEM-IS', 'IS', 1)
    biens = (('T1', 10.0, 'ht', 50000, 5000), ('T2', 10.0, 'ttc', 50000, 5000), ('T3', 20.0, 'ht', 100005, 0),
             ('T4', 5.5, 'ht', 100300, 5000))
    for ident, taux, nature, loyer, charges in biens:
        pdm = int(round(taux * 100))
        tva = _demi_haut(_exacte(loyer, pdm, nature)) if nature == 'ht' else 0
        _bien(c, ident, 'TEM-IS', taux, nature=nature)
        _flux(c, 'F' + ident, 'L' + ident, loyer, charges, None, 0, encaisse=loyer + tva + charges)
    c.commit()
    c.close()
    avant = {v: get_tva_collectee_is(2026, 'TEM-IS', 'annee', v) for v in ('debits', 'encaissements')}
    assert avant['debits']['tva_collectee'] == 5000 + 4545 + 20001 + 5517
    c = sqlite3.connect(db_test)
    for ident, taux, nature, loyer, charges in biens:
        pdm = int(round(taux * 100))
        tva = _demi_haut(_exacte(loyer, pdm, nature)) if nature == 'ht' else 0
        c.execute("UPDATE flux_financiers SET taux_tva_pdm = ?, tva_appelee = ?, total_appele = ? WHERE id_transaction = ?",
                  (pdm, tva, loyer + tva + charges, 'F' + ident))
    c.commit()
    c.close()
    apres = {v: get_tva_collectee_is(2026, 'TEM-IS', 'annee', v) for v in ('debits', 'encaissements')}
    assert apres == avant

def test_tva5_carte_encaissements_lit_un_paye_ttc(db_test):
    """Documentation retirée de la version publique."""
    c = _ouvrir(db_test)
    _societe(c, 'N1-IS', 'IS', 1)
    _bien(c, 'N1-B', 'N1-IS', 10.0, nature='ht')
    _flux(c, 'FN1', 'LN1-B', 50000, 5000, 1000, 5000, encaisse=60000, date='2026-03-05')
    c.commit()
    c.close()
    with get_db_context() as conn:
        etats = {e['id_bien']: e for e in etats_tva_biens(conn, 'N1-IS', frozenset({'N1-B'}))}
        lu = encaisse_societe('N1-IS', '2026-03-01', '2026-03-31', id_bien='N1-B', par_flux=True)
        assert (lu['par_flux'][0]['paye'], lu['par_flux'][0]['loyer_appele'], lu['par_flux'][0]['provisions_appelees']) == (
            60000, 50000, 5000)
        assert _calcul_bien_mois(conn, 'N1-IS', etats['N1-B'], MOIS, 'encaissements')['tva'] == 5000
        assert _calcul_bien_mois(conn, 'N1-IS', etats['N1-B'], MOIS, 'debits')['tva'] == 5000

def test_limite_connue_deux_flux_du_meme_bien_pour_le_meme_mois_un_centime_d_ecart_possible(db_test):
    """Documentation retirée de la version publique."""
    c = _ouvrir(db_test)
    _societe(c, 'DF-IS', 'IS', 1)
    _bien(c, 'DF-B', 'DF-IS', 10.0, nature='ht')
    c.execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete) VALUES ('DF-L2', 'DF-B', 'P.G. 2')")
    _flux(c, 'FDF1', 'LDF-B', 100005, 0, 1000, 10001)
    _flux(c, 'FDF2', 'DF-L2', 100005, 0, 1000, 10001)
    c.commit()
    c.close()
    with get_db_context() as conn:
        etats = {e['id_bien']: e for e in etats_tva_biens(conn, 'DF-IS', frozenset({'DF-B'}))}
        carte = _calcul_bien_mois(conn, 'DF-IS', etats['DF-B'], MOIS, 'debits')['tva']
        documents = sum(te.tva_du_flux(conn.execute("SELECT * FROM flux_financiers WHERE id_transaction = ?", (i,)).fetchone()).tva
                        for i in ('FDF1', 'FDF2'))
    assert (carte, documents) == (20001, 20002)
