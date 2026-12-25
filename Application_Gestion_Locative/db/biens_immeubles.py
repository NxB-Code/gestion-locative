"""Documentation retirée de la version publique."""

MIGRATION_ID = '20261119_ir4_bien_principal'

LOTS_DEPENDANCE = ('Parking', 'Cave')

class RattachementImmeubleInvalide(ValueError):
    """Documentation retirée de la version publique."""

def normaliser_rattachement(valeur):
    """Documentation retirée de la version publique."""
    if valeur is None:
        return None
    texte = str(valeur).strip()
    return texte or None

def migrer_ir4_bien_principal(conn):
    """Documentation retirée de la version publique."""
    colonnes = {ligne[1] for ligne in conn.execute("PRAGMA table_info(biens)").fetchall()}
    if 'id_bien_principal' not in colonnes:
        conn.execute("ALTER TABLE biens ADD COLUMN id_bien_principal TEXT NULL "
                     "CHECK (id_bien_principal IS NULL OR id_bien_principal <> id_bien)")

def rattachements_de(conn, id_societe):
    """Documentation retirée de la version publique."""
    brut = {ligne[0]: normaliser_rattachement(ligne[1]) for ligne in conn.execute(
        "SELECT id_bien, id_bien_principal FROM biens WHERE id_societe = ?", (id_societe,)).fetchall()}
    return {bien: principal for bien, principal in brut.items()
            if principal and principal != bien and principal in brut and not brut[principal]}

def immeuble_du_bien(id_bien, rattachements):
    """Documentation retirée de la version publique."""
    return rattachements.get(id_bien, id_bien)

def biens_de_l_immeuble(code, ids_biens, rattachements):
    """Documentation retirée de la version publique."""
    return [code] + sorted(b for b in ids_biens if b != code and immeuble_du_bien(b, rattachements) == code)

def _fiche(conn, id_bien):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT id_societe, archive, id_bien_principal FROM biens WHERE id_bien = ?", (id_bien,)).fetchone()
    if ligne is None:
        return None
    return ligne[0], ligne[1] not in (0, None), normaliser_rattachement(ligne[2])

def fiche_du_bien(conn, id_bien):
    """Documentation retirée de la version publique."""
    return _fiche(conn, id_bien)

def valider_rattachement(conn, id_bien, id_societe, saisi):
    """Documentation retirée de la version publique."""
    principal = normaliser_rattachement(saisi)
    if principal is None:
        return None
    if principal == id_bien:
        raise RattachementImmeubleInvalide(
            "Un bien ne peut pas être rattaché à lui-même : choisissez son logement principal, ou laissez le champ vide.")
    fiche = _fiche(conn, principal)
    if fiche is None:
        raise RattachementImmeubleInvalide(
            "Le logement principal indiqué n'existe pas : choisissez un bien de la liste, ou laissez le champ vide.")
    societe_principal, archive, rattache_a = fiche
    if archive:
        raise RattachementImmeubleInvalide(
            "Le logement principal indiqué est archivé : choisissez-en un autre, ou laissez le champ vide.")
    if societe_principal != id_societe:
        raise RattachementImmeubleInvalide(
            "Le logement principal indiqué n'appartient pas à la même entité que ce bien : choisissez un bien de la même "
            "entité, ou laissez le champ vide.")
    if rattache_a:
        raise RattachementImmeubleInvalide(
            f"{principal} est lui-même rattaché à {rattache_a} : rattachez ce bien directement à {rattache_a}, ou laissez "
            "le champ vide.")
    propre = _fiche(conn, id_bien)
    rattaches = sorted(b for b, p in rattachements_de(conn, propre[0]).items() if p == id_bien) if propre else []
    if rattaches:
        liste = ', '.join(rattaches)
        raise RattachementImmeubleInvalide(
            f"Ce bien est le logement principal de {liste} : il ne peut pas être rattaché à un autre. Détachez d'abord "
            f"{liste} sur leur fiche, ou laissez le champ vide.")
    return principal

def refus_changement_societe(conn, id_bien, champ=None):
    """Documentation retirée de la version publique."""
    fiche = _fiche(conn, id_bien)
    if fiche is None:
        return None
    societe, _archive, stocke = fiche
    rattaches = sorted(b for b, p in rattachements_de(conn, societe).items() if p == id_bien)
    if rattaches:
        return (f"Ce bien est le logement principal de {', '.join(rattaches)} : changer sa société rendrait ces "
                "rattachements sans effet. Détachez-les d'abord.")
    garde = stocke if champ is None else normaliser_rattachement(champ)
    if garde:
        return (f"Ce bien est rattaché à {garde} : changer sa société rendrait ce rattachement sans effet. Videz d'abord "
                "le champ « Rattaché à ».")
    return None

def enregistrer_rattachement(conn, id_bien, id_principal):
    """Documentation retirée de la version publique."""
    conn.execute("UPDATE biens SET id_bien_principal = ? WHERE id_bien = ?",
                 (normaliser_rattachement(id_principal), id_bien))

def candidats_principaux(conn, id_bien):
    """Documentation retirée de la version publique."""
    fiche = _fiche(conn, id_bien)
    if fiche is None:
        return []
    return [{'id_bien': ligne[0], 'adresse': ligne[1] or ''} for ligne in conn.execute(
        "SELECT id_bien, adresse_complete, archive, id_bien_principal FROM biens WHERE id_societe = ? AND id_bien <> ? "
        "ORDER BY id_bien", (fiche[0], id_bien)).fetchall()
        if ligne[2] in (0, None) and normaliser_rattachement(ligne[3]) is None]

def principaux_actifs(conn, id_societe):
    """Documentation retirée de la version publique."""
    return [ligne[0] for ligne in conn.execute(
        "SELECT id_bien, id_bien_principal FROM biens WHERE id_societe = ? AND archive = 0 ORDER BY id_bien",
        (id_societe,)).fetchall() if normaliser_rattachement(ligne[1]) is None]

def etat_rattachement(conn, id_bien):
    """Documentation retirée de la version publique."""
    fiche = _fiche(conn, id_bien)
    if fiche is None:
        return {'saisi': None, 'effectif': False}
    return {'saisi': fiche[2], 'effectif': id_bien in rattachements_de(conn, fiche[0])}

def memes_adresses(conn, id_societe, rattachements):
    """Documentation retirée de la version publique."""
    from db.deduction_loi import est_logement
    from services.cartographie_patrimoine import _normaliser_adresse
    principaux = set(rattachements.values())
    biens = [{'id': ligne[0], 'type': (ligne[1] or '').strip(), 'adresse': ligne[2] or ''}
             for ligne in conn.execute(
                 "SELECT id_bien, type_lot, adresse_complete, archive, id_bien_principal FROM biens "
                 "WHERE id_societe = ? ORDER BY id_bien", (id_societe,)).fetchall()
             if ligne[3] in (0, None) and normaliser_rattachement(ligne[4]) is None]
    logements = {}
    for fiche in biens:
        cle = _normaliser_adresse(fiche['adresse'])
        if cle and est_logement(fiche['type']):
            logements.setdefault(cle, fiche)
    sortie = []
    for fiche in biens:
        cle = _normaliser_adresse(fiche['adresse'])
        if fiche['type'] in LOTS_DEPENDANCE and fiche['id'] not in principaux and cle in logements:
            sortie.append({'id_bien': fiche['id'], 'id_logement': logements[cle]['id'], 'adresse': logements[cle]['adresse'].strip()})
    return sortie
