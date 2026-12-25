# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pytest

from db.fiscal import tva_echeance as te

CONTEXTE = te.ContexteTVA(etat='taxe', motif=None, nature='ht', taux_pdm=1000, carte='IS', statut=te.TAXE, adresse='Adresse X')

def lecture(mois, taux, tva, loyer, charges=0):
    e = te._echeance_taxee(te.NATURE_HT, taux, tva, loyer, charges, 0)
    return mois, e, te.confrontation_tva(e, CONTEXTE, loyer, charges, 0, 'quittance')

def deux_taux():
    """Documentation retirée de la version publique."""
    return te.lecture_periode([lecture('Janvier 2026', 1000, 10001, 100005), lecture('Fevrier 2026', 1000, 10001, 100005),
                               lecture('Mars 2026', 2000, 6667, 33333)], 'Societe X', 'FR12345678901')

def test_par_taux_deux_taux_somme_des_composantes_figees_croissant():
    d = deux_taux()
    assert d['affichee'] and not d['bloquant']
    assert d['par_taux'] == [(1000, '10 %', 200010, 20002), (2000, '20 %', 33333, 6667)]
    e = d['ech']

    assert sum(base for _, _, base, _ in d['par_taux']) == e.base_ht == 233343
    assert sum(tva for _, _, _, tva in d['par_taux']) == e.tva == 26669
    assert e.loyer_ttc == 260012 == e.base_ht + e.tva

def test_l_arrondi_separe_la_somme_des_figes_d_un_recalcul_par_taux():
    """Documentation retirée de la version publique."""
    d = deux_taux()
    assert [tva for _, _, _, tva in d['par_taux']] == [20002, 6667]
    assert 200010 * 1000 // 10000 == 20001 and 33333 * 2000 // 10000 == 6666

def test_un_seul_taux_la_liste_par_taux_a_une_ligne_et_les_sommes_sont_celles_de_la_somme():
    d = te.lecture_periode([lecture(m, 1000, 10001, 100005) for m in ('Janvier', 'Fevrier', 'Mars')])
    assert d['par_taux'] == [(1000, '10 %', 300015, 30003)]
    assert (d['ech'].base_ht, d['ech'].tva) == (300015, 30003)

def test_document_non_affiche_pas_de_ligne_par_taux():
    d = te.lecture_periode([])
    assert d['par_taux'] == [] and not d['affichee']

def test_le_courriel_refuse_toujours_une_somme_a_plusieurs_taux():
    """Documentation retirée de la version publique."""
    with pytest.raises(ValueError):
        te.lignes_tva_courriel(deux_taux()['ech'])
