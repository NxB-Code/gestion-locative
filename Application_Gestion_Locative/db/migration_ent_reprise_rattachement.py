"""Documentation retirée de la version publique."""

ID_MIGRATION = '20261129_ent_reprise_rattachement'

PAIRES = (
    ('Tamarix', 'TAMARIX'),
    ('BIC', 'LMNP'),
    ('Le Saule', 'SAULE'),
    ('Ormaie', 'ORMAIE'),
)

TYPE_ACTION_REPRISE = 'reprise_rattachement'
TYPE_ACTION_ANNULATION = 'annulation_reprise_rattachement'
ENTITE_TYPE = 'societe'

DESCRIPTION_REPRISE = "Calendrier à appliquer repris de la version précédente."
DESCRIPTION_ANNULATION = "Reprise du calendrier à appliquer annulée."

_MARQUE_DETAIL = 'calendrier='

def _detail(id_societe, valeur):
    return f"societe={id_societe}; {_MARQUE_DETAIL}{valeur}"

def _journaliser(conn, type_action, id_societe, description, avant, apres):
    conn.execute(
        "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres, "
        "est_automatique, id_societe) VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
        (type_action, ENTITE_TYPE, id_societe, description, avant, apres, id_societe))

def migrer_reprise_rattachement(conn):
    """Documentation retirée de la version publique."""
    from db.rattachement_referentiel import ecrire_reglage, reglage_saisi
    ecrits = 0
    for identifiant, cle in PAIRES:
        if not conn.execute("SELECT 1 FROM societes WHERE id_societe = ?", (identifiant,)).fetchone():
            continue
        if reglage_saisi(conn, identifiant) is not None:
            continue
        ecrire_reglage(conn, identifiant, cle)
        _journaliser(conn, TYPE_ACTION_REPRISE, identifiant,
                     DESCRIPTION_REPRISE,
                     _detail(identifiant, 'à renseigner'), _detail(identifiant, cle))
        ecrits += 1
    return ecrits

def annuler_reprise(conn):
    """Documentation retirée de la version publique."""
    from db.rattachement_referentiel import ecrire_reglage, reglage_saisi
    ecrites = conn.execute(
        "SELECT entite_id, detail_apres FROM journal_audit WHERE type_action = ? AND entite_type = ? "
        "ORDER BY id_action", (TYPE_ACTION_REPRISE, ENTITE_TYPE)).fetchall()
    retires = 0
    for ligne in ecrites:
        id_societe, detail = str(ligne[0]), str(ligne[1] or '')
        if _MARQUE_DETAIL not in detail:
            continue
        cle = detail.rsplit(_MARQUE_DETAIL, 1)[1].strip()
        actuelle = reglage_saisi(conn, id_societe)
        if actuelle is None or actuelle.strip().upper() != cle.upper():
            continue
        ecrire_reglage(conn, id_societe, '')
        _journaliser(conn, TYPE_ACTION_ANNULATION, id_societe,
                     DESCRIPTION_ANNULATION,
                     _detail(id_societe, cle), _detail(id_societe, 'à renseigner'))
        retires += 1
    return retires
