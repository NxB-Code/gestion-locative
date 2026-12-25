"""Documentation retirée de la version publique."""
from db import core as _core

SQL_LIGNES_DU_SYNDIC = "SELECT id_releve_bancaire FROM copro_paiements WHERE id_releve_bancaire IS NOT NULL"

def lot_de_copropriete_saisi(id_bien):
    """Documentation retirée de la version publique."""
    return bool(_core.fetchone("SELECT 1 FROM copro_lots WHERE id_bien = ?", (id_bien,)))

def date_d_approbation_des_comptes(id_locataire, jour):
    """Documentation retirée de la version publique."""
    ligne = _core.fetchone(
        "SELECT e.date_ag_comptes AS jour FROM copro_exercices e JOIN copro_lots c ON c.id_copro = e.id_copro "
        "JOIN locataires l ON l.id_bien_affecte = c.id_bien WHERE l.id_locataire = ? AND e.date_debut <= ? AND e.date_fin >= ? "
        "AND COALESCE(e.date_ag_comptes, '') != '' ORDER BY e.date_debut DESC LIMIT 1",
        (id_locataire, jour, jour))
    return (ligne or {}).get('jour') or ''
