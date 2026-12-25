"""Documentation retirée de la version publique."""
from .table import ErreurTable, LigneTable, Table, charger_table, table_depuis_texte, table_derivee
from .moteur import (
    ETATS,
    ControleArrondi,
    ResultatCase,
    arrondir_euro,
    calculer,
    case_fr,
    combiner,
    controles_arrondis,
)

__all__ = [
    'ErreurTable', 'LigneTable', 'Table', 'charger_table', 'table_depuis_texte', 'table_derivee',
    'ETATS', 'ControleArrondi', 'ResultatCase', 'arrondir_euro', 'calculer', 'case_fr', 'combiner',
    'controles_arrondis',
]
