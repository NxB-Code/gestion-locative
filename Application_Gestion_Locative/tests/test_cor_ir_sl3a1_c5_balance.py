# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from db.core import get_db_context
from db.fiscal import d2072_balance as ad
from db.fiscal import get_synthese_2072, moteur_ir
from tests import cor_ir_sl3a1_outils as o
from tests.cor_ir_sl3a1_outils import ANNEE
from tests.ec1a_outils import exercice

SOC = 'SCI-S3A1C'

def _semer(db, a_confirmer):
    o.societe(db, SOC)
    exercice(db, f'{ANNEE}-01-01', f'{ANNEE}-12-31', statut='ouvert', id_societe=SOC)
    o.bien(db, 'MAISON', SOC, type_lot='Maison', statut_bien='Vacant')
    o.depense(db, 'D-TF', SOC, 'Taxe foncière', 450000, f'{ANNEE}-10-15', id_bien='MAISON', part_teom=0)
    o.regularisation(db, SOC, ANNEE, 0)
    o.preter(db, 'MAISON', f'{ANNEE - 3}-01-01', '', a_confirmer=a_confirmer)

def _immeubles(db):
    calcul = moteur_ir.resultat_ir(SOC, ANNEE)
    synthese = get_synthese_2072(SOC, ANNEE, resultat=calcul)
    with get_db_context() as conn:
        return calcul, ad._immeubles(conn, SOC, ANNEE, calcul, synthese)

def test_c5_dates_a_confirmer_sans_borne_l_a1_balance_est_a_servir(db_test):
    _semer(db_test, a_confirmer=True)
    calcul, immeubles = _immeubles(db_test)
    point = next(p for p in calcul['temoins']['alertes_provisoires'] if p['code'] == 'pret_dates_a_confirmer')
    assert point['biens_borne'] == []
    (immeuble,) = immeubles
    assert immeuble.a_servir and 'pret_dates_a_confirmer' in immeuble.a_servir

def test_c5_temoin_dates_confirmees_l_a1_balance_reste_servie(db_test):
    _semer(db_test, a_confirmer=False)
    _calcul, (immeuble,) = _immeubles(db_test)
    assert immeuble.a_servir is None and immeuble.prete_toute_annee is True
