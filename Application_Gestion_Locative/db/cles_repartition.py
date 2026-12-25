"""Documentation retirée de la version publique."""
from datetime import date, datetime

from db.repartition import RepartitionRefusee, pourcentage_vers_dix_mille

MIGRATION_ID = '20261122_ir4b_cles_repartition'

PARTS_EGALES = 'Parts égales'

ORIGINES_CHARGE = ('depense', 'tableau_emprunt')

_REPONSES = ('', 'offert', 'non_offert')

REFUS_LOGEMENT_OFFERT = "Pour un logement, la date se saisit sur la fiche du bien, carte « Mise en location »."

_DDL = (
    """CREATE TABLE IF NOT EXISTS cles_repartition (
    id_cle      INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe  TEXT NOT NULL REFERENCES societes(id_societe) ON UPDATE CASCADE,
    nom         TEXT NOT NULL CHECK (TRIM(nom) <> ''),
    note        TEXT NOT NULL DEFAULT '',
    archive     INTEGER NOT NULL DEFAULT 0 CHECK (archive IN (0, 1)),
    cree_le     TEXT NOT NULL,
    UNIQUE (id_societe, nom)
)""",
    """CREATE TABLE IF NOT EXISTS cles_repartition_parts (
    id_cle      INTEGER NOT NULL REFERENCES cles_repartition(id_cle) ON DELETE CASCADE,
    id_bien     TEXT NOT NULL,
    part        INTEGER NOT NULL CHECK (part > 0 AND part <= 10000),
    PRIMARY KEY (id_cle, id_bien)
)""",
    """CREATE TABLE IF NOT EXISTS charges_communes_cles (
    id_choix     INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe   TEXT NOT NULL,
    annee        INTEGER NOT NULL CHECK (typeof(annee) = 'integer' AND annee BETWEEN 1900 AND 2999),
    origine      TEXT NOT NULL CHECK (origine IN ('depense', 'tableau_emprunt', 'immeuble')),
    id_origine   TEXT NOT NULL CHECK (TRIM(id_origine) <> ''),
    id_cle       INTEGER REFERENCES cles_repartition(id_cle),
    offre        TEXT NOT NULL DEFAULT '' CHECK (offre IN ('', 'offert', 'non_offert')),
    pose_le      TEXT NOT NULL CHECK (pose_le GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    motif_depose TEXT NOT NULL DEFAULT '',
    CHECK (origine = 'immeuble' OR offre = ''),
    CHECK (origine <> 'immeuble' OR id_cle IS NULL)
)""",
    "CREATE INDEX IF NOT EXISTS idx_charges_communes_cles "
    "ON charges_communes_cles (id_societe, annee, origine, id_origine, id_choix)",
)

class CleRepartitionRefusee(RepartitionRefusee):
    """Documentation retirée de la version publique."""

def migrer_ir4b_cles_repartition(conn):
    """Documentation retirée de la version publique."""
    for instruction in _DDL:
        conn.execute(instruction)

def lire_cles(conn, id_societe, avec_archives=False):
    """Documentation retirée de la version publique."""
    filtre = '' if avec_archives else ' AND archive = 0'
    cles = conn.execute(
        "SELECT id_cle, nom, note, archive FROM cles_repartition WHERE id_societe = ?" + filtre, (id_societe,)).fetchall()
    parts = {}
    for id_cle, id_bien, part in conn.execute(
            "SELECT p.id_cle, p.id_bien, p.part FROM cles_repartition_parts p "
            "JOIN cles_repartition c ON c.id_cle = p.id_cle WHERE c.id_societe = ?", (id_societe,)).fetchall():
        parts.setdefault(id_cle, {})[id_bien] = part
    emplois = {}
    for id_cle, annee, origine, id_origine in conn.execute(
            "SELECT id_cle, annee, origine, id_origine FROM charges_communes_cles "
            "WHERE id_societe = ? AND id_cle IS NOT NULL", (id_societe,)).fetchall():
        emplois.setdefault(id_cle, set()).add((annee, origine, id_origine))
    resultat = [{'id_cle': c[0], 'nom': c[1], 'note': c[2], 'archive': c[3], 'parts': dict(sorted(parts.get(c[0], {}).items())),
                 'nb_emplois': len(emplois.get(c[0], ()))} for c in cles]
    return sorted(resultat, key=lambda cle: (cle['nom'].casefold(), cle['nom']))

def pourcentage_affiche(part):
    """Documentation retirée de la version publique."""
    return '%d,%02d' % divmod(int(part), 100)

def biens_hors_cadre_des_cles(conn, cles, ids_du_cadre):
    """Documentation retirée de la version publique."""
    nommes = sorted({id_bien for cle in cles for id_bien in cle['parts']} - set(ids_du_cadre))
    adresses = {}
    if nommes:
        adresses = dict(conn.execute(
            "SELECT id_bien, adresse_complete FROM biens WHERE id_bien IN (%s)" % ','.join('?' * len(nommes)), nommes).fetchall())
    return {id_bien: (adresses.get(id_bien) or id_bien) for id_bien in nommes}

def biens_admis_dans_une_cle(conn, id_societe, annee, parts=None, noms_connus=None):
    """Documentation retirée de la version publique."""

    from db.biens_immeubles import fiche_du_bien
    from db.fiscal.refs_2072 import get_synthese_2072
    cadre = [str(im['id_bien']) for im in (get_synthese_2072(id_societe, annee) or {}).get('immeubles') or []]
    if not cadre:
        raise CleRepartitionRefusee(f"Aucun immeuble n'est déclaré au cadre IV de l'année {annee} : une clé ne peut pas être créée.")
    admis = list(cadre)
    saisis = sorted({str(bien) for bien, valeur in (parts or {}).items() if str(valeur if valeur is not None else '').strip()})
    nommes = sorted({ligne[0] for ligne in conn.execute(
        "SELECT DISTINCT p.id_bien FROM cles_repartition_parts p JOIN cles_repartition c ON c.id_cle = p.id_cle "
        "WHERE c.id_societe = ?", (id_societe,)).fetchall()})
    a_lire = sorted(set(nommes) | set(saisis))
    fiches = {bien: fiche for bien, fiche in ((bien, fiche_du_bien(conn, bien)) for bien in a_lire) if fiche is not None}
    for bien in saisis:
        if bien not in fiches:
            raise CleRepartitionRefusee(
                f"Le bien « {(noms_connus or {}).get(bien) or bien} » n'existe plus : retirez sa ligne de la clé (videz sa case), puis enregistrez.")
    for bien in nommes:
        if bien not in fiches or bien in admis:
            continue
        societe_du_bien, archive, id_principal = fiches[bien]

        if (archive
                or id_principal is not None
                or societe_du_bien != id_societe):
            admis.append(bien)
    return admis

def cles_des_charges(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    choix = {}
    for origine, id_origine, id_cle, _id_choix in conn.execute(
            "SELECT origine, id_origine, id_cle, id_choix FROM charges_communes_cles "
            "WHERE id_societe = ? AND annee = ? AND origine IN ('depense', 'tableau_emprunt') ORDER BY id_choix",
            (id_societe, annee)).fetchall():
        choix[(origine, id_origine)] = id_cle
    return choix

def reponses_des_immeubles(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    reponses = {}
    for id_origine, offre, _id_choix in conn.execute(
            "SELECT id_origine, offre, id_choix FROM charges_communes_cles "
            "WHERE id_societe = ? AND annee = ? AND origine = 'immeuble' ORDER BY id_choix", (id_societe, annee)).fetchall():
        reponses[id_origine] = offre
    return {bien: offre for bien, offre in reponses.items() if offre}

def changements_apres_depot(conn, id_societe, annee, date_depot):
    """Documentation retirée de la version publique."""
    return conn.execute("SELECT COUNT(*) FROM charges_communes_cles WHERE id_societe = ? AND annee = ? AND pose_le > ?",
                        (id_societe, annee, str(date_depot))).fetchone()[0]

def _date_locale(aujourdhui):
    """Documentation retirée de la version publique."""
    if aujourdhui is None:
        return date.today().isoformat()
    return aujourdhui.isoformat() if hasattr(aujourdhui, 'isoformat') else str(aujourdhui)

def _date_fr(iso):
    morceaux = str(iso or '').split('-')
    return f"{morceaux[2][:2]}/{morceaux[1]}/{morceaux[0]}" if len(morceaux) == 3 else str(iso or '')

def _refus_depose(depot, annee, motif, confirmer_depose, objet):
    """Documentation retirée de la version publique."""
    if depot and (not confirmer_depose or not str(motif or '').strip()):
        raise CleRepartitionRefusee(
            f"Déclaration de {annee} déposée le {_date_fr(depot.get('date_depot'))} : cochez la case et indiquez le motif "
            f"pour changer cette {objet}.")

def _entier(valeur):
    """Documentation retirée de la version publique."""
    if isinstance(valeur, bool):
        return None
    if isinstance(valeur, int):
        return valeur
    texte = str(valeur).strip() if valeur is not None else ''
    return int(texte) if texte.isdigit() else None

def _cle(conn, id_societe, id_cle):
    """Documentation retirée de la version publique."""
    numero = _entier(id_cle)
    if numero is None:
        return None
    return conn.execute("SELECT id_cle, nom, archive FROM cles_repartition WHERE id_cle = ? AND id_societe = ?",
                        (numero, id_societe)).fetchone()

def _cle_inconnue():
    return CleRepartitionRefusee("Clé inconnue pour cette société.")

def _nb_emplois(conn, id_societe, id_cle):
    return conn.execute(
        "SELECT COUNT(*) FROM (SELECT DISTINCT annee, origine, id_origine FROM charges_communes_cles "
        "WHERE id_societe = ? AND id_cle = ?)", (id_societe, id_cle)).fetchone()[0]

def _controler_nom(conn, id_societe, nom, sauf_id_cle=None):
    """Documentation retirée de la version publique."""
    propre = str(nom if nom is not None else '').strip()
    if not propre:
        raise CleRepartitionRefusee("Donnez un nom à la clé.")
    pris = conn.execute("SELECT id_cle, archive FROM cles_repartition WHERE id_societe = ? AND nom = ?",
                        (id_societe, propre)).fetchone()
    if pris and pris[0] != sauf_id_cle:
        if pris[1]:
            raise CleRepartitionRefusee("Une clé archivée porte déjà ce nom : réactivez-la, ou choisissez un autre nom.")
        raise CleRepartitionRefusee("Une clé porte déjà ce nom : choisissez-en un autre.")
    return propre

def _controler_parts(parts, principaux):
    """Documentation retirée de la version publique."""
    saisies = {str(bien): valeur for bien, valeur in (parts or {}).items() if str(valeur if valeur is not None else '').strip()}
    if not saisies:
        raise CleRepartitionRefusee("Saisissez au moins un pourcentage.")
    admis = {str(p) for p in principaux}
    if any(bien not in admis for bien in saisies):
        raise CleRepartitionRefusee("Un pourcentage se saisit sur l'immeuble, pas sur un bien qui lui est rattaché.")
    convertis = {bien: pourcentage_vers_dix_mille(valeur) for bien, valeur in sorted(saisies.items())}
    if any(valeur == 0 for valeur in convertis.values()):
        raise CleRepartitionRefusee("Un pourcentage de 0 % : laissez la case vide pour exclure l'immeuble.")
    somme = sum(convertis.values())
    if somme != 10000:
        raise CleRepartitionRefusee(f"La somme des pourcentages fait {somme // 100},{somme % 100:02d} % : elle doit faire 100 %.")
    return convertis

def _ecrire_parts(conn, id_cle, convertis):
    for bien, part in convertis.items():
        conn.execute("INSERT INTO cles_repartition_parts (id_cle, id_bien, part) VALUES (?, ?, ?)", (id_cle, bien, part))

def creer_cle(conn, id_societe, nom, note, parts, principaux):
    """Documentation retirée de la version publique."""
    propre = _controler_nom(conn, id_societe, nom)
    convertis = _controler_parts(parts, principaux)
    curseur = conn.execute("INSERT INTO cles_repartition (id_societe, nom, note, archive, cree_le) VALUES (?, ?, ?, 0, ?)",
                           (id_societe, propre, str(note or '').strip(), datetime.now().isoformat(timespec='seconds')))
    _ecrire_parts(conn, curseur.lastrowid, convertis)
    return curseur.lastrowid

def modifier_cle(conn, id_societe, id_cle, nom, note, parts=None, principaux=()):
    """Documentation retirée de la version publique."""
    cle = _cle(conn, id_societe, id_cle)
    if cle is None:
        raise _cle_inconnue()
    numero = cle[0]
    propre = _controler_nom(conn, id_societe, nom, sauf_id_cle=numero)
    if parts is not None:
        emplois = _nb_emplois(conn, id_societe, numero)
        if emplois:
            raise CleRepartitionRefusee(f"Cette clé a déjà servi à {emplois} charge(s) : elle garde ses pourcentages. "
                                        "Dupliquez-la pour en changer.")
        convertis = _controler_parts(parts, principaux)
    avant = conn.execute("SELECT nom, note FROM cles_repartition WHERE id_cle = ?", (numero,)).fetchone()
    note_propre = str(note or '').strip()
    change = (avant[0], avant[1]) != (propre, note_propre)
    if change:
        conn.execute("UPDATE cles_repartition SET nom = ?, note = ? WHERE id_cle = ?", (propre, note_propre, numero))
    if parts is not None:
        actuelles = dict(conn.execute("SELECT id_bien, part FROM cles_repartition_parts WHERE id_cle = ?", (numero,)).fetchall())
        if actuelles != convertis:
            conn.execute("DELETE FROM cles_repartition_parts WHERE id_cle = ?", (numero,))
            _ecrire_parts(conn, numero, convertis)
            change = True
    return {'change': change, 'avant': {'nom': avant[0], 'note': avant[1]}, 'apres': {'nom': propre, 'note': note_propre}}

def archiver_cle(conn, id_societe, id_cle, archive=True):
    """Documentation retirée de la version publique."""
    cle = _cle(conn, id_societe, id_cle)
    if cle is None:
        raise _cle_inconnue()
    voulu = 1 if archive else 0
    if cle[2] == voulu:
        return {'change': False, 'nom': cle[1]}
    conn.execute("UPDATE cles_repartition SET archive = ? WHERE id_cle = ?", (voulu, cle[0]))
    return {'change': True, 'nom': cle[1]}

def choisir_cle(conn, id_societe, annee, origine, id_origine, id_cle, admises, *,
                depot=None, confirmer_depose=False, motif='', aujourdhui=None):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    id_origine = str(id_origine)
    if (origine, id_origine) not in {(o, str(i)) for o, i in admises}:
        raise CleRepartitionRefusee("Cette charge ne se répartit pas.")
    en_vigueur = cles_des_charges(conn, id_societe, annee).get((origine, id_origine))
    cible = None
    if id_cle is not None:
        cible = _cle(conn, id_societe, id_cle)
        if cible is None:
            raise _cle_inconnue()
        if cible[2] and cible[0] != en_vigueur:
            raise CleRepartitionRefusee("Cette clé est archivée : réactivez-la d'abord.")
    numero = cible[0] if cible else None

    def nom_de(identifiant):
        if identifiant is None:
            return PARTS_EGALES
        ligne = conn.execute("SELECT nom FROM cles_repartition WHERE id_cle = ?", (identifiant,)).fetchone()
        return ligne[0] if ligne else PARTS_EGALES
    avant, apres = nom_de(en_vigueur), (cible[1] if cible else PARTS_EGALES)
    if numero == en_vigueur:
        return {'change': False, 'avant': avant, 'apres': apres}
    _refus_depose(depot, annee, motif, confirmer_depose, 'clé')
    conn.execute(
        "INSERT INTO charges_communes_cles (id_societe, annee, origine, id_origine, id_cle, offre, pose_le, motif_depose) "
        "VALUES (?, ?, ?, ?, ?, '', ?, ?)",
        (id_societe, annee, origine, id_origine, numero, _date_locale(aujourdhui), str(motif or '').strip() if depot else ''))
    return {'change': True, 'avant': avant, 'apres': apres}

def repondre_immeuble(conn, id_societe, annee, id_bien, offre, admis, *,
                      depot=None, confirmer_depose=False, motif='', aujourdhui=None):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    id_bien = str(id_bien)
    if id_bien not in {str(b) for b in admis}:
        raise CleRepartitionRefusee(f"Cet immeuble n'est pas vide toute l'année {annee} : il n'y a rien à déclarer.")
    offre = '' if offre is None else offre
    if offre not in _REPONSES:
        raise CleRepartitionRefusee("Réponse inconnue : rien n'a été enregistré.")
    if offre == 'offert' and {str(b): v for b, v in admis.items()}[id_bien]:
        raise CleRepartitionRefusee(REFUS_LOGEMENT_OFFERT)
    avant = reponses_des_immeubles(conn, id_societe, annee).get(id_bien, '')
    if offre == avant:
        return {'change': False, 'avant': avant, 'apres': offre}
    _refus_depose(depot, annee, motif, confirmer_depose, 'réponse')
    conn.execute(
        "INSERT INTO charges_communes_cles (id_societe, annee, origine, id_origine, id_cle, offre, pose_le, motif_depose) "
        "VALUES (?, ?, 'immeuble', ?, NULL, ?, ?, ?)",
        (id_societe, annee, id_bien, offre, _date_locale(aujourdhui), str(motif or '').strip() if depot else ''))
    return {'change': True, 'avant': avant, 'apres': offre}

def description_choix_cle(libelle_charge, annee, avant, apres, motif=''):
    """Documentation retirée de la version publique."""
    texte = f"Clé de répartition de {libelle_charge} ({annee}) : {avant} → {apres}"
    return texte + (f" (année déposée, motif : {str(motif).strip()})" if str(motif or '').strip() else '')

_LIBELLES_REPONSE = {'non_offert': 'non offert à la location', 'offert': 'offert à la location', '': 'réponse retirée'}

def description_reponse_immeuble(adresse, annee, offre, motif=''):
    """Documentation retirée de la version publique."""
    texte = f"Immeuble {adresse} : {_LIBELLES_REPONSE[offre]} en {annee} (déclaré par le bailleur)"
    return texte + (f" (année déposée, motif : {str(motif).strip()})" if str(motif or '').strip() else '')
