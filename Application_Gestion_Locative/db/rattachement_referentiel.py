"""Documentation retirée de la version publique."""

PARAMETRE = 'entite_referentiel'

CLE_AUCUN = 'aucun'

MOTIF_AUCUN = 'aucun'
MOTIF_A_RENSEIGNER = 'a_renseigner'
MOTIF_DISCORDANT = 'discordant'
MOTIF_DOUBLON = 'doublon'
MOTIFS = (MOTIF_AUCUN, MOTIF_A_RENSEIGNER, MOTIF_DISCORDANT, MOTIF_DOUBLON)

_PROFIL_ATTENDU = {
    'TAMARIX': 'sci_ir',
    'ORMAIE': 'sci_ir',
    'SAULE': 'societe_is',
    'LMNP': 'exploitant',
}
_CLE_PERSONNE_PHYSIQUE = 'PPH'

class ReglageRattachementInvalide(ValueError):
    """Documentation retirée de la version publique."""

def cles_admises():
    """Documentation retirée de la version publique."""
    from db.echeances import ENTITES_REFERENTIEL
    return tuple(entree[0] for entree in ENTITES_REFERENTIEL)

def valeurs_admises():
    """Documentation retirée de la version publique."""
    return cles_admises() + (CLE_AUCUN,)

def _normaliser(valeur):
    """Documentation retirée de la version publique."""
    texte = str(valeur if valeur is not None else '').strip()
    if not texte:
        return None
    if texte.lower() == CLE_AUCUN:
        return CLE_AUCUN
    majuscules = texte.upper()
    return majuscules if majuscules in cles_admises() else None

def _avec_connexion(conn, fonction):
    """Documentation retirée de la version publique."""
    if conn is not None:
        return fonction(conn)
    from db.core import get_db_context
    with get_db_context() as ouverte:
        return fonction(ouverte)

def ecrire_reglage(conn, id_societe, valeur):
    """Documentation retirée de la version publique."""
    if not id_societe or not str(id_societe).strip():
        raise ReglageRattachementInvalide("Société à indiquer pour enregistrer le calendrier à appliquer.")
    brute = str(valeur if valeur is not None else '').strip()
    normalisee = _normaliser(brute) if brute else ''
    if brute and normalisee is None:
        raise ReglageRattachementInvalide(
            "Calendrier à appliquer inconnu : choisissez une entité de la liste, « aucun » ou « à renseigner ».")

    def ecrire(c):
        if normalisee:
            c.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)",
                      (PARAMETRE, normalisee, str(id_societe)))
        else:
            c.execute("DELETE FROM parametres WHERE cle = ? AND id_societe = ?", (PARAMETRE, str(id_societe)))

    if conn is not None:
        ecrire(conn)
    else:
        from db.core import get_db_context
        with get_db_context(commit=True) as ouverte:
            ecrire(ouverte)
    return normalisee

def reglage_saisi(conn, id_societe):
    """Documentation retirée de la version publique."""
    if not id_societe:
        return None
    ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?",
                         (PARAMETRE, str(id_societe))).fetchone()
    return None if ligne is None else str(ligne[0] if ligne[0] is not None else '')

def _contexte(conn):
    """Documentation retirée de la version publique."""
    actives = [str(ligne[0]) for ligne in conn.execute(
        "SELECT id_societe FROM societes WHERE (archive = 0 OR archive IS NULL) ORDER BY id_societe").fetchall()]
    ensemble = set(actives)
    reglages = {}
    for ligne in conn.execute("SELECT id_societe, valeur FROM parametres WHERE cle = ? AND id_societe <> ''",
                              (PARAMETRE,)).fetchall():
        if str(ligne[0]) in ensemble:
            reglages[str(ligne[0])] = _normaliser(ligne[1])
    porteurs = {}
    for id_societe in actives:
        cle = reglages.get(id_societe)
        if cle and cle != CLE_AUCUN:
            porteurs.setdefault(cle, []).append(id_societe)
    return actives, reglages, porteurs

def _fiche_conforme(conn, id_societe, cle):
    """Documentation retirée de la version publique."""
    from db.journal_clotures import profil_entite
    profil = profil_entite(conn, id_societe)
    if cle == _CLE_PERSONNE_PHYSIQUE:

        from db.formes_juridiques import PERSONNE_PHYSIQUE, nature_fiscale_entite
        ligne = conn.execute("SELECT forme_juridique FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
        forme = ligne[0] if ligne else ''
        return nature_fiscale_entite(forme) == PERSONNE_PHYSIQUE and profil != 'exploitant'
    return profil == _PROFIL_ATTENDU.get(cle)

def _decider(conn, id_societe, actives, reglages, porteurs):
    """Documentation retirée de la version publique."""
    if id_societe not in actives:
        return None, MOTIF_A_RENSEIGNER
    cle = reglages.get(id_societe)
    if cle is None:
        return None, MOTIF_A_RENSEIGNER
    if cle == CLE_AUCUN:
        return None, MOTIF_AUCUN
    if len(porteurs.get(cle, ())) > 1:
        return None, MOTIF_DOUBLON
    if not _fiche_conforme(conn, id_societe, cle):
        return None, MOTIF_DISCORDANT
    return cle, None

def rattachement_de_la_societe(id_societe, conn=None):
    """Documentation retirée de la version publique."""
    if not id_societe:
        return None, MOTIF_A_RENSEIGNER

    def lire(c):
        actives, reglages, porteurs = _contexte(c)
        return _decider(c, str(id_societe), actives, reglages, porteurs)

    return _avec_connexion(conn, lire)

def cle_de_la_societe(id_societe, conn=None):
    """Documentation retirée de la version publique."""
    return rattachement_de_la_societe(id_societe, conn)[0]

def rattachements_des_societes(conn):
    """Documentation retirée de la version publique."""
    actives, reglages, porteurs = _contexte(conn)
    return {id_societe: _decider(conn, id_societe, actives, reglages, porteurs) for id_societe in actives}

def societe_de_la_cle(cle, conn=None):
    """Documentation retirée de la version publique."""
    normalisee = _normaliser(cle)
    if not normalisee or normalisee == CLE_AUCUN:
        return None

    def lire(c):
        trouvees = [id_societe for id_societe, (rattachee, _motif) in rattachements_des_societes(c).items()
                    if rattachee == normalisee]
        return trouvees[0] if len(trouvees) == 1 else None

    return _avec_connexion(conn, lire)

def societe_portant_deja(conn, cle, sauf_id_societe):
    """Documentation retirée de la version publique."""
    normalisee = _normaliser(cle)
    if not normalisee or normalisee == CLE_AUCUN:
        return None
    _actives, _reglages, porteurs = _contexte(conn)
    for id_societe in porteurs.get(normalisee, ()):
        if id_societe != str(sauf_id_societe or ''):
            return id_societe
    return None
