# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import sqlite3
from pathlib import Path

import pytest

from db.core import get_db_context
from db.fiscal import tva_echeance as te
from db.fiscal.tva_echeance import ContexteTVA
from tests.test_tva5_echeance_pure import bail_regularise_sans_impots  # noqa: F401  (fixture : bail renseigné, P2)

pytestmark = pytest.mark.usefixtures('bail_regularise_sans_impots')

RACINE_APP = Path(__file__).resolve().parent.parent

LOYER_HT = 61237
LOYER_TTC = 67361
PROVISION = 9571

TEXTE_B = ("TVA non calculée : loyer saisi TVA comprise avec des charges au forfait, cas non pris en charge. "
           "Sur la fiche du bien, choisissez « hors taxe » et saisissez le loyer sans la TVA.")
TEXTE_F = "Charges au forfait sur un bien soumis à la TVA : le forfait entre dans la base de la TVA."

def ctx(nature, taux_pdm=1000):
    """Documentation retirée de la version publique."""
    return ContexteTVA(etat='taxe', motif=None, nature=nature, taux_pdm=taux_pdm, carte='IS', statut='taxe', adresse='Adresse LOY')

HT, TTC = ctx('ht'), ctx('ttc')

def controle_t1():
    e = te.tva_echeance(LOYER_HT, PROVISION, 0, HT)
    assert e.tva == 6124, f"TVA d'un flux (centimes) : attendu 6124, obtenu {e.tva}"
    assert e.total == 76932, f"montant appele TTC du mois (centimes) : attendu 76932, obtenu {e.total}"

def controle_p2():
    e = te.tva_echeance(LOYER_HT, PROVISION, 0, HT)
    assert e.tva == 6124, f"TVA avec une provision (centimes) : attendu 6124, obtenu {e.tva}"
    assert (e.base_ht, e.charges_dans_base, e.charges_hors_base) == (61237, 0, 9571), \
        f"base, charges dans la base, charges hors base (centimes) : obtenu {(e.base_ht, e.charges_dans_base, e.charges_hors_base)}"

def controle_p3():
    e = te.tva_echeance(LOYER_HT, PROVISION, 0, HT, forfait=PROVISION)
    assert e.tva == 7081, f"TVA avec forfait dans la base (centimes) : attendu 7081, obtenu {e.tva}"
    assert (e.base_ht, e.charges_dans_base, e.charges_hors_base) == (70808, 9571, 0), \
        f"base, charges dans la base, charges hors base (centimes) : obtenu {(e.base_ht, e.charges_dans_base, e.charges_hors_base)}"
    assert e.total == 77889, f"montant appele TTC du mois avec forfait (centimes) : attendu 77889, obtenu {e.total}"

def controle_d2():
    e = te.tva_echeance(LOYER_TTC, PROVISION, 0, TTC, forfait=PROVISION)
    assert e.statut == 'bloque_forfait_ttc', f"statut de TVA comprise avec forfait : attendu 'bloque_forfait_ttc', obtenu {e.statut!r}"
    assert (e.tva, e.base_ht, e.loyer_ttc, e.taux_pdm) == (None, None, None, None), \
        f"montants de TVA rendus (tva, base, TTC, taux) : attendu aucun, obtenu {(e.tva, e.base_ht, e.loyer_ttc, e.taux_pdm)}"

def controle_temoin_ttc_provisions():
    e = te.tva_echeance(LOYER_TTC, PROVISION, 0, TTC)
    assert (e.statut, e.tva) == ('taxe', 6124), f"TVA comprise avec provisions (statut, TVA centimes) : obtenu {(e.statut, e.tva)}"

def test_t1_pur_la_tva_d_un_flux_et_le_montant_appele_ttc_du_mois():
    controle_t1()
    e = te.tva_echeance(LOYER_HT, PROVISION, 0, HT)
    assert (e.base_ht, e.loyer_ttc, e.tva_en_sus, e.charges_hors_base) == (61237, 67361, 6124, 9571)

def test_t3_loyer_saisi_tva_comprise_donne_61_24_de_tva_61237_de_base_et_rien_en_sus():
    e = te.tva_echeance(LOYER_TTC, 0, 0, TTC)
    assert (e.statut, e.tva, e.base_ht, e.loyer_ttc, e.tva_en_sus, e.total) == ('taxe', 6124, 61237, 67361, 0, 67361)

def test_t11_p3_hors_taxe_et_forfait_la_base_est_loyer_plus_forfait_et_le_texte_f_parait():
    controle_p3()
    assert te.SIGNAL_FORFAIT == TEXTE_F
    assert te.signaux_ecran_tva(HT, 'Forfait', None) == [TEXTE_F]
    assert te.signaux_ecran_tva(HT, 'Provisions', 'forfait_contractuel') == [TEXTE_F]
    assert te.signaux_ecran_tva(HT, 'Provisions', None) == []

def test_p2_la_provision_n_entre_pas_dans_la_base():
    controle_p2()

def test_d2_tva_comprise_et_forfait_est_bloque_sans_aucun_montant_de_tva_et_le_texte_b_exact():
    controle_d2()
    e = te.tva_echeance(LOYER_TTC, PROVISION, 0, TTC, forfait=PROVISION)
    assert e.tva is None and e.tva_en_sus == 0 and (e.charges_dans_base, e.charges_hors_base) == (0, 9571)
    assert 6124 not in tuple(e) and 61237 not in tuple(e), "un montant de TVA ou de base figure dans l'echeance bloquee"
    assert te.TEXTE_BLOQUE_FORFAIT_TTC == TEXTE_B
    assert te.signaux_ecran_tva(TTC, 'Forfait', None) == [TEXTE_B]

def test_temoins_d2_tva_comprise_avec_provisions_et_hors_taxe_avec_forfait_sont_calcules():
    controle_temoin_ttc_provisions()
    assert te.tva_echeance(LOYER_HT, PROVISION, 0, HT, forfait=PROVISION).tva == 7081
    assert te.signaux_ecran_tva(TTC, 'Provisions', None) == []

def test_le_forfait_hors_de_zero_a_charges_est_refuse():
    with pytest.raises(ValueError):
        te.tva_echeance(LOYER_HT, PROVISION, 0, HT, forfait=PROVISION + 1)
    with pytest.raises(ValueError):
        te.tva_echeance(LOYER_HT, PROVISION, 0, HT, forfait=-1)

def test_le_pied_unique_ne_vaut_pas_facture():
    assert te.PIED_TVA_PAS_FACTURE == "Ce document ne vaut pas facture."
    assert te.lignes_pied_tva() == ["Ce document ne vaut pas facture."]

def test_cliquet_l_ancienne_phrase_n_existe_plus_dans_db_ni_dans_templates():
    trouves = []
    for dossier in ('db', 'templates'):
        for chemin in sorted((RACINE_APP / dossier).rglob('*')):
            if not chemin.is_file() or chemin.suffix not in ('.py', '.html', '.txt', '.md'):
                continue
            texte = chemin.read_text(encoding='utf-8', errors='replace')
            if "n'est pas une facture" in texte or "n’est pas une facture" in texte:
                trouves.append(chemin.relative_to(RACINE_APP).as_posix())
    assert trouves == [], f"fichiers qui portent encore l'ancienne phrase : {trouves}"

def _semer(db):
    c = sqlite3.connect(db)
    c.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2015', '')")
    for ident, regime in (('S-IS', 'IS'), ('S-IR', 'IR')):
        c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, assujetti_tva, "
                  "date_cloture_exercice, archive) VALUES (?, ?, ?, 'SCI', 1, '31/12', 0)", (ident, 'Soc ' + ident, regime))
    for ident, societe, taux in (('B-T4', 'S-IR', 10.0), ('B-55', 'S-IS', 5.5), ('B-21', 'S-IS', 2.1)):
        c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, taux_tva, type_activite_lmnp, "
                  "surface_m2, archive) VALUES (?, ?, ?, 'commercial', ?, '', 100, 0)", (ident, societe, 'Adresse ' + ident, taux))
        c.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, 'ht', ?)",
                  ('tva_nature_loyer:' + ident, societe))
    c.commit()
    c.close()

def test_t4_societe_non_concernee_avec_un_taux_aucune_tva_et_le_signal_ir_assujettie(db_test):
    _semer(db_test)
    with get_db_context() as conn:
        x = te.contexte_tva_du_bien(conn, 'B-T4')
    e = te.tva_echeance(LOYER_HT, PROVISION, 0, x)
    assert x.statut == 'sans_carte' and x.taux_pdm == 1000
    assert (e.tva, e.base_ht, e.loyer_ttc, e.tva_en_sus, e.total) == (None, None, None, 0, 70808)
    assert te.signaux_ecran_tva(x, 'Provisions', None) == [te.SIGNAL_IR_ASSUJETTIE]
    assert te.SIGNAL_IR_ASSUJETTIE == "Ce bien porte un taux de TVA, mais la société n'a pas de carte de TVA : aucune TVA n'est montrée."

def test_t13_taux_5_5_et_2_1_pour_cent_donnent_550_et_210_pour_dix_mille(db_test):
    _semer(db_test)
    with get_db_context() as conn:
        taux = (te.contexte_tva_du_bien(conn, 'B-55').taux_pdm, te.contexte_tva_du_bien(conn, 'B-21').taux_pdm)
    assert taux == (550, 210)

def _original():
    return te.tva_echeance

def mut_troncature(monkeypatch):
    def tronque(montant, taux_pdm, nature):
        return montant * taux_pdm // 10000 if nature == 'ht' else montant * taux_pdm // (10000 + taux_pdm)
    monkeypatch.setattr(te, 'tva_du_loyer', tronque)

def mut_provision_dans_la_base(monkeypatch):
    vrai = _original()
    monkeypatch.setattr(te, 'tva_echeance', lambda l, c, r, x, forfait=0: vrai(l, c, r, x, forfait=c))

def mut_forfait_hors_de_la_base(monkeypatch):
    vrai = _original()
    monkeypatch.setattr(te, 'tva_echeance', lambda l, c, r, x, forfait=0: vrai(l, c, r, x, forfait=0))

def mut_blocage_retire(monkeypatch):
    vrai = _original()
    monkeypatch.setattr(te, 'tva_echeance', lambda l, c, r, x, forfait=0: vrai(l, c, r, x, forfait=0) if x.nature == 'ttc'
                        else vrai(l, c, r, x, forfait=forfait))

def mut_blocage_elargi_aux_provisions(monkeypatch):
    vrai = _original()
    monkeypatch.setattr(te, 'tva_echeance', lambda l, c, r, x, forfait=0: vrai(l, c, r, x, forfait=c if x.nature == 'ttc' else forfait))

def mut_total_sans_tva(monkeypatch):
    vrai = _original()
    monkeypatch.setattr(te, 'tva_echeance', lambda l, c, r, x, forfait=0: (lambda e: e._replace(total=e.total - e.tva_en_sus))(
        vrai(l, c, r, x, forfait=forfait)))

MUTANTS = [
    ('troncature_au_lieu_du_demi_superieur', mut_troncature, controle_t1, "attendu 6124, obtenu 6123"),
    ('provision_dans_la_base', mut_provision_dans_la_base, controle_p2, "attendu 6124, obtenu 7081"),
    ('forfait_hors_de_la_base', mut_forfait_hors_de_la_base, controle_p3, "attendu 7081, obtenu 6124"),
    ('blocage_retire', mut_blocage_retire, controle_d2, "attendu 'bloque_forfait_ttc', obtenu 'taxe'"),
    ('blocage_elargi_aux_provisions', mut_blocage_elargi_aux_provisions, controle_temoin_ttc_provisions,
     "obtenu ('bloque_forfait_ttc', None)"),
    ('total_sans_tva', mut_total_sans_tva, controle_t1, "attendu 76932, obtenu 70808"),
]

@pytest.mark.parametrize('nom,mutant,controle,message', MUTANTS, ids=[m[0] for m in MUTANTS])
def test_mutant_est_rouge_par_assertion(monkeypatch, nom, mutant, controle, message):
    controle()
    mutant(monkeypatch)
    with pytest.raises(AssertionError) as rouge:
        controle()
    assert message in str(rouge.value), f"mutant {nom} : message obtenu : {rouge.value}"
