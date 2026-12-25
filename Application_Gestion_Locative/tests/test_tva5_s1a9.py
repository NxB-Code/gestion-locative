# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from db.fiscal import tva_echeance as te

def test_contexte_porte_societe_assujettie_et_plus_sans_signal_ir():
    assert 'societe_assujettie' in te.ContexteTVA._fields and 'sans_signal_ir' not in te.ContexteTVA._fields
