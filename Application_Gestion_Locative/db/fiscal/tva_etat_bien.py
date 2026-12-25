"""Documentation retirée de la version publique."""
from db.tva_exigibilite import societe_concernee_tva
from db.tva_nature_loyer import NATURE_NON_SOUMIS, nature_loyer_tva

ETAT_TAXE, ETAT_A_RENSEIGNER, ETAT_HORS_CHAMP = 'taxe', 'a_renseigner', 'hors_champ'
MOTIF_TAUX, MOTIF_NATURE, MOTIF_CONTRADICTION = 'taux', 'nature', 'contradiction'
MOTIF_TAUX_ILLISIBLE = 'taux_illisible'

def taux_lisible(valeur):
    """Documentation retirée de la version publique."""
    try:
        return float(valeur or 0)
    except (ValueError, TypeError):
        return None

def etat_tva_bien(concernee, taux_tva, usage_bien, archive, nature, a_des_loyers):
    """Documentation retirée de la version publique."""
    archive_vraie = archive not in (None, 0, '0', '')
    if not concernee:
        return (ETAT_HORS_CHAMP, None)
    taux = taux_lisible(taux_tva)
    if taux is None:
        return (ETAT_A_RENSEIGNER, MOTIF_TAUX_ILLISIBLE)
    if archive_vraie and not bool(a_des_loyers):
        return (ETAT_HORS_CHAMP, None)
    if taux > 0:
        if nature == NATURE_NON_SOUMIS:
            return (ETAT_A_RENSEIGNER, MOTIF_CONTRADICTION)
        return (ETAT_TAXE, None)
    if nature == NATURE_NON_SOUMIS:
        return (ETAT_HORS_CHAMP, None)
    if (str(usage_bien or '').strip() == 'commercial' and not archive_vraie) or bool(a_des_loyers):
        return (ETAT_A_RENSEIGNER, MOTIF_TAUX)
    return (ETAT_HORS_CHAMP, None)

def _societe_concernee(conn, id_societe):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT id_societe, assujetti_tva FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
    return bool(ligne) and bool(societe_concernee_tva({'id_societe': ligne['id_societe'],
                                                       'assujetti_tva': ligne['assujetti_tva']}, conn))

def etats_tva_biens(conn, id_societe, biens_loyers=frozenset()):
    """Documentation retirée de la version publique."""
    concernee = _societe_concernee(conn, id_societe)
    sortie = []
    for b in conn.execute("SELECT id_bien, adresse_complete, taux_tva, usage_bien, archive FROM biens "
                          "WHERE id_societe = ? ORDER BY id_bien", (id_societe,)).fetchall():
        nature = nature_loyer_tva(b['id_bien'], id_societe, conn)
        a_des_loyers = b['id_bien'] in biens_loyers
        taux_lu = taux_lisible(b['taux_tva'])
        if taux_lu is None:
            taux_lu = 0.0
        etat, motif = etat_tva_bien(concernee, b['taux_tva'], b['usage_bien'], b['archive'], nature, a_des_loyers)
        sortie.append({'id_bien': b['id_bien'], 'adresse': b['adresse_complete'] or b['id_bien'],
                       'taux_tva': taux_lu, 'nature': nature, 'a_des_loyers': a_des_loyers,
                       'etat': etat, 'motif': motif})
    return sortie
