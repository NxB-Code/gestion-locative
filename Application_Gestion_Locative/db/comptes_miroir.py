"""Documentation retirée de la version publique."""
import itertools
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from db import balance_importee as bi
from services import comptes_miroir as sc
from services import import_balance as ib

ID_MIGRATION = '20261116_cpt8_comptes_miroir'

_SAVEPOINTS = itertools.count(1)

def _compte_valide(colonne):
    """Documentation retirée de la version publique."""
    return (f"CHECK (typeof({colonne}) = 'text' AND ({colonne} = '' OR (length({colonne}) BETWEEN 3 AND 10 "
            f"AND {colonne} NOT GLOB '*[^0-9]*')))")

DDL_COMPTES_MIROIR = f"""CREATE TABLE IF NOT EXISTS comptes_miroir (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe_a         TEXT NOT NULL REFERENCES societes(id_societe),
    id_societe_b         TEXT NOT NULL REFERENCES societes(id_societe),
    compte_a             TEXT NOT NULL DEFAULT '' {_compte_valide('compte_a')},
    compte_aux_a         TEXT NOT NULL DEFAULT '' CHECK (typeof(compte_aux_a) = 'text'),
    compte_b             TEXT NOT NULL DEFAULT '' {_compte_valide('compte_b')},
    compte_aux_b         TEXT NOT NULL DEFAULT '' CHECK (typeof(compte_aux_b) = 'text'),
    creee_le             TEXT NOT NULL,
    desactivee_le        TEXT NULL,
    motif_desactivation  TEXT NOT NULL DEFAULT '',
    CHECK (id_societe_a < id_societe_b),
    CHECK (compte_a <> '' OR compte_b <> ''),
    CHECK (compte_aux_a = '' OR compte_a <> ''),
    CHECK (compte_aux_b = '' OR compte_b <> '')
)"""

DDL_INDEX = (
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_comptes_miroir_actif_unique ON comptes_miroir "
    "(id_societe_a, compte_a, compte_aux_a, id_societe_b, compte_b, compte_aux_b) WHERE desactivee_le IS NULL",
)

_COLONNES_FIGEES = ('id', 'id_societe_a', 'id_societe_b', 'compte_a', 'compte_aux_a', 'compte_b', 'compte_aux_b', 'creee_le')

DECLENCHEURS = (
    ('trg_comptes_miroir_pas_de_suppression', 'DELETE', None,
     'Un reglage de comptes entre entites ne se supprime pas : retirez-le, sa trace reste.'),
    ('trg_comptes_miroir_modification_gardee', 'UPDATE',
     "OLD.desactivee_le IS NOT NULL OR NEW.desactivee_le IS NULL OR typeof(NEW.desactivee_le) <> 'text' "
     "OR NEW.desactivee_le = '' OR " + ' OR '.join(f'NEW.{c} IS NOT OLD.{c}' for c in _COLONNES_FIGEES),
     'Un reglage de comptes entre entites ne se modifie pas : retirez-le puis ajoutez-en un autre.'),

    ('trg_comptes_miroir_collision_active', 'INSERT',
     "NEW.desactivee_le IS NULL AND EXISTS (SELECT 1 FROM comptes_miroir WHERE desactivee_le IS NULL "
     "AND id_societe_a = NEW.id_societe_a AND compte_a = NEW.compte_a AND compte_aux_a = NEW.compte_aux_a "
     "AND id_societe_b = NEW.id_societe_b AND compte_b = NEW.compte_b AND compte_aux_b = NEW.compte_aux_b)",
     'Ce réglage de comptes entre entités existe déjà : retirez la ligne avant de la remplacer.'),
)

TEXTE_COLLISION_MONTRE = DECLENCHEURS[2][3]
TEXTES_COLLISION_RECONNUS = frozenset({
    'Ce reglage de comptes entre entites existe deja : retirez la ligne avant de la remplacer.',
    TEXTE_COLLISION_MONTRE,
})

def migrer_comptes_miroir(conn):
    """Documentation retirée de la version publique."""
    conn.execute(DDL_COMPTES_MIROIR)
    for ddl in DDL_INDEX:
        conn.execute(ddl)
    for nom, evenement, condition, message in DECLENCHEURS:
        quand = f' WHEN {condition}' if condition else ''
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS {nom} BEFORE {evenement} ON comptes_miroir{quand} "
                     f"BEGIN SELECT RAISE(ABORT, '{message}'); END")

def _est_la_collision_de_deux_onglets(erreur):
    """Documentation retirée de la version publique."""
    return str(erreur) in TEXTES_COLLISION_RECONNUS

def _lignes(conn, requete, params=()):
    return [dict(r) for r in conn.execute(requete, params).fetchall()]

def _maintenant(maintenant):
    if maintenant is None:
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(maintenant, datetime):
        return maintenant.strftime('%Y-%m-%d %H:%M:%S')
    return str(maintenant)

@contextmanager
def _atomique(conn):
    """Documentation retirée de la version publique."""
    nom = f"cpt8_sp_{next(_SAVEPOINTS)}"
    conn.execute(f"SAVEPOINT {nom}")
    try:
        yield
    except BaseException:
        conn.execute(f"ROLLBACK TO {nom}")
        conn.execute(f"RELEASE {nom}")
        raise
    conn.execute(f"RELEASE {nom}")

def societes(conn):
    """Documentation retirée de la version publique."""
    return _lignes(conn, "SELECT id_societe, nom_societe, COALESCE(archive, 0) AS archive FROM societes "
                         "WHERE COALESCE(archive, 0) = 0 ORDER BY nom_societe COLLATE NOCASE, id_societe")

def _societe(conn, id_societe):
    trouvees = _lignes(conn, "SELECT id_societe, nom_societe, COALESCE(archive, 0) AS archive FROM societes "
                             "WHERE id_societe = ?", (id_societe,))
    return trouvees[0] if trouvees else None

def reglages_actifs(conn):
    """Documentation retirée de la version publique."""
    return _lignes(conn, "SELECT * FROM comptes_miroir WHERE desactivee_le IS NULL ORDER BY id")

def _cotes(ligne):
    """Documentation retirée de la version publique."""
    return ((ligne['id_societe_a'], ligne['compte_a'], ligne['compte_aux_a']),
            (ligne['id_societe_b'], ligne['compte_b'], ligne['compte_aux_b']))

def _libelle_ligne(conn, ligne):
    """Documentation retirée de la version publique."""
    def cote(id_societe, compte, aux):
        nom = (_societe(conn, id_societe) or {}).get('nom_societe', id_societe)
        return ' '.join(t for t in (nom, compte, aux) if t)
    (a, b) = _cotes(ligne)
    return '%s ↔ %s' % (cote(*a), cote(*b))

def ajouter_reglage(conn, id_societe_a, compte_a, compte_aux_a, id_societe_b, compte_b, compte_aux_b, maintenant=None):
    """Documentation retirée de la version publique."""
    a, cpt_a, aux_a, b, cpt_b, aux_b = sc.normaliser_reglage(
        id_societe_a, compte_a, compte_aux_a, id_societe_b, compte_b, compte_aux_b)
    for id_societe in (a, b):
        societe = _societe(conn, id_societe)
        if societe is None or societe['archive']:
            raise sc.ReglageInvalide('Entité introuvable ou archivée : « %s ».' % id_societe,
                                     'Choisissez une entité de la liste.')
    nouveaux = [cote for cote in ((a, cpt_a, aux_a), (b, cpt_b, aux_b)) if cote[1]]
    for ligne in reglages_actifs(conn):
        if any(sc.cotes_en_conflit(nouveau, existant) for nouveau in nouveaux for existant in _cotes(ligne)):
            raise sc.ReglageInvalide(
                'Ce compte est déjà réglé dans la ligne %s.' % _libelle_ligne(conn, ligne),
                'Retirez-la d\'abord, puis ajoutez la nouvelle correspondance.')
    try:
        with _atomique(conn):
            curseur = conn.execute(
                "INSERT INTO comptes_miroir (id_societe_a, compte_a, compte_aux_a, id_societe_b, compte_b, compte_aux_b, creee_le) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)", (a, cpt_a, aux_a, b, cpt_b, aux_b, _maintenant(maintenant)))
            return curseur.lastrowid
    except sqlite3.IntegrityError as exc:
        logging.warning("Enregistrement d'une correspondance refusé par la base : %s", exc, exc_info=exc)
        if _est_la_collision_de_deux_onglets(exc):
            raise sc.ReglageInvalide(TEXTE_COLLISION_MONTRE, "Rechargez l'écran.") from exc
        raise sc.ReglageInvalide('Enregistrement refusé par la base ; le détail est dans le journal.',
                                 'Vérifiez les comptes et les entités saisis.') from exc

def retirer_reglage(conn, id_reglage, motif='', maintenant=None):
    """Documentation retirée de la version publique."""
    try:
        identifiant = int(str(id_reglage).strip())
    except (TypeError, ValueError):
        raise sc.ReglageInvalide('Ligne de réglage illisible.', 'Rechargez l\'écran et choisissez la ligne à retirer.') from None
    if not 0 < identifiant < 2 ** 63:
        raise sc.ReglageInvalide('Cette correspondance n\'existe pas.', 'Rechargez l\'écran.')
    ligne = _lignes(conn, "SELECT * FROM comptes_miroir WHERE id = ?", (identifiant,))
    if not ligne:
        raise sc.ReglageInvalide('Cette correspondance n\'existe pas.', 'Rechargez l\'écran.')
    if ligne[0]['desactivee_le'] is not None:
        raise sc.ReglageInvalide('Cette correspondance est déjà retirée.', 'Rechargez l\'écran.')
    try:
        with _atomique(conn):
            conn.execute("UPDATE comptes_miroir SET desactivee_le = ?, motif_desactivation = ? "
                         "WHERE id = ? AND desactivee_le IS NULL",
                         (_maintenant(maintenant), (motif or '').strip(), identifiant))
    except sqlite3.IntegrityError as exc:
        logging.warning("Retrait d'une correspondance refusé par la base : %s", exc, exc_info=exc)
        raise sc.ReglageInvalide('Retrait refusé par la base ; le détail est dans le journal.', 'Rechargez l\'écran.') from exc

def avertissements_reglage(conn, id_reglage):
    """Documentation retirée de la version publique."""
    ligne = _lignes(conn, "SELECT * FROM comptes_miroir WHERE id = ?", (id_reglage,))
    if not ligne:
        return []
    avertissements = []
    for id_societe, compte, _aux in _cotes(ligne[0]):
        if not compte:
            continue
        arretes, _ignores = arretes_de(conn, id_societe)
        if not any(l.compte == compte for a in arretes for l in a.lignes):
            avertissements.append("Le compte %s n'apparaît dans aucune balance importée de %s : vérifiez le numéro."
                                  % (compte, (_societe(conn, id_societe) or {}).get('nom_societe', id_societe)))
    return avertissements

def arretes_de(conn, id_societe):
    """Documentation retirée de la version publique."""
    exercices = _lignes(conn, "SELECT * FROM exercices_comptables WHERE id_societe = ? AND COALESCE(archive, 0) = 0 "
                              "ORDER BY date_debut, id_exercice", (id_societe,))
    arretes, mentions = [], []
    for exercice in exercices:
        try:
            sc.date_arrete(exercice, 'cloture')
            sc.date_arrete(exercice, 'ouverture')
        except sc.DateIllisible:
            mentions.append('exercice %s : date illisible' % exercice['id_exercice'])
            continue
        for nature in ib.NATURES:
            balance = bi.balance_courante(conn, id_societe, exercice['id_exercice'], nature)
            if balance is None:
                continue
            arretes.append(sc.Arrete(id_exercice=exercice['id_exercice'], nature=nature,
                                     date=sc.date_arrete(exercice, nature), id_balance=balance['id'],
                                     lignes=tuple(bi.lignes_de(conn, balance['id']))))
    return arretes, mentions

def _choix_lisibles(conn, valeurs):
    """Documentation retirée de la version publique."""
    lues = []
    mentions = []
    for valeur in valeurs:
        valeur = (valeur or '').strip()
        if not valeur:
            continue
        coupe = sc.decouper_choix(valeur)
        exercice = None
        if coupe is not None:
            trouves = _lignes(conn, "SELECT * FROM exercices_comptables WHERE id_exercice = ? AND COALESCE(archive, 0) = 0",
                              (coupe[1],))
            exercice = trouves[0] if trouves else None
        if exercice is not None:
            try:
                sc.date_arrete(exercice, coupe[0])
            except sc.DateIllisible:
                exercice = None
        if exercice is None:
            mentions.append('choix ignoré : « %s » n\'est pas un arrêté lisible.' % valeur[:60])
            continue
        lues.append((valeur, coupe[0], exercice))
    par_societe = {}
    for valeur, nature, exercice in lues:
        par_societe.setdefault(exercice['id_societe'], []).append((valeur, nature, exercice))
    choix, conservees = {}, []
    for id_societe, trouvees in par_societe.items():
        if len(trouvees) > 1:
            nom = (_societe(conn, id_societe) or {}).get('nom_societe', id_societe)
            mentions.append('choix ignoré : deux arrêtés demandés pour %s.' % nom)
            continue
        valeur, nature, exercice = trouvees[0]
        choix[id_societe] = (nature, exercice['id_exercice'])
        conservees.append('%s:%s' % (nature, exercice['id_exercice']))
    return choix, mentions, conservees

def tableau(conn, choix=()):
    """Documentation retirée de la version publique."""
    choisis, mentions, conservees = _choix_lisibles(conn, choix)
    reglages = reglages_actifs(conn)
    entites_listees = societes(conn)
    toutes = {s['id_societe']: s for s in _lignes(
        conn, "SELECT id_societe, nom_societe, COALESCE(archive, 0) AS archive FROM societes")}
    ids = [s['id_societe'] for s in entites_listees]
    for ligne in reglages:
        for id_societe in (ligne['id_societe_a'], ligne['id_societe_b']):
            if id_societe not in ids and id_societe in toutes:
                ids.append(id_societe)
    entites, arretes_par_societe = {}, {}
    for id_societe in ids:
        arretes, notes = arretes_de(conn, id_societe)
        mentions.extend(notes)
        arretes_par_societe[id_societe] = arretes
        if id_societe in choisis:
            nature, id_exercice = choisis[id_societe]
            arrete = next((a for a in arretes if (a.nature, a.id_exercice) == (nature, id_exercice)), None)
        else:
            arrete = sc.choisir_arrete(arretes)
        date_choisie = ''
        if id_societe in choisis and arrete is None:
            exercice_choisi = _lignes(conn, "SELECT * FROM exercices_comptables WHERE id_exercice = ?", (choisis[id_societe][1],))
            date_choisie = sc.date_arrete(exercice_choisi[0], choisis[id_societe][0])
        entites[id_societe] = dict(date_choisie=date_choisie,
            id_societe=id_societe, nom=toutes[id_societe]['nom_societe'], archivee=bool(toutes[id_societe]['archive']),
            arrete=arrete, arretes=sorted(arretes, key=lambda a: (a.date, a.nature), reverse=True),
            choisi=id_societe in choisis, sans_balance=id_societe in choisis and arrete is None,
            valeur_choisie='%s:%s' % choisis[id_societe] if id_societe in choisis else '')
    paires, rang = {}, []
    for ligne in reglages:
        cle = (ligne['id_societe_a'], ligne['id_societe_b'])
        if cle not in paires:
            paires[cle] = []
            rang.append(cle)
        paires[cle].append(ligne)
    liste_paires = []
    for cle in sorted(rang, key=lambda c: (entites[c[0]]['nom'].casefold(), entites[c[1]]['nom'].casefold(), c)):
        a, b = entites[cle[0]], entites[cle[1]]
        commune = sc.date_commune(arretes_par_societe[a['id_societe']], arretes_par_societe[b['id_societe']])
        lignes = []
        for reglage in paires[cle]:
            comparaison = sc.comparer(reglage, a['arrete'], b['arrete'])
            lignes.append(dict(reglage, comparaison=comparaison, couleur=sc.allumage(comparaison.statut, commune)))
        liste_paires.append(dict(a=a, b=b, date_a=a['arrete'].date if a['arrete'] else None,
                                 date_b=b['arrete'].date if b['arrete'] else None, date_commune=commune, lignes=lignes,
                                 decalees=bool(a['arrete'] and b['arrete'] and a['arrete'].date != b['arrete'].date),
                                 libelle_decalage=sc.MENTION_DECALAGE))
    reglees = set(rang)
    visibles = [e for e in entites_listees]
    sans_reglage = [(x['nom_societe'], y['nom_societe']) for i, x in enumerate(visibles) for y in visibles[i + 1:]
                    if tuple(sorted((x['id_societe'], y['id_societe']))) not in reglees]
    return dict(entites=[entites[i] for i in ids], paires=liste_paires, sans_reglage=sans_reglage,
                dates={i: (entites[i]['arrete'].date if entites[i]['arrete'] else None) for i in ids},
                mentions=mentions, choix=conservees)
