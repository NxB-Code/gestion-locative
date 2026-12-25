"""Documentation retirée de la version publique."""
import json
from datetime import datetime

from services.refus_metier import RefusMetier

MIGRATION_ID = '20261116_ir1_fonds_travaux'

DDL_TABLE_REPONSES = """CREATE TABLE IF NOT EXISTS fonds_travaux_229_deposee (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe  TEXT NOT NULL,
    annee       INTEGER NOT NULL CHECK (typeof(annee) = 'integer'),
    nature      TEXT NOT NULL CHECK (nature IN ('2072', '2044')),
    reponse     TEXT NOT NULL CHECK (reponse IN ('compris', 'exclu', 'non_deposee')),
    depot_vu    TEXT NOT NULL CHECK (typeof(depot_vu) = 'text'),
    note        TEXT NOT NULL DEFAULT '',
    date_saisie TEXT NOT NULL,
    archive     INTEGER NOT NULL DEFAULT 0 CHECK (typeof(archive) = 'integer' AND archive IN (0, 1)),
    -- (RC-2) le fonds de N-1 VU au moment de la réponse, et le fonds que la ligne déposée EXCLUAIT selon la réponse :
    -- renseignés pour `exclu` SEULEMENT. Les deux COLONNES sont déclarées AVANT le premier CHECK de table (F33-9).
    fonds_vu    INTEGER CHECK (fonds_vu IS NULL OR (typeof(fonds_vu) = 'integer' AND fonds_vu >= 0)),
    fonds_exclu INTEGER CHECK (fonds_exclu IS NULL OR (typeof(fonds_exclu) = 'integer' AND fonds_exclu >= 0)),
    CHECK (substr(depot_vu, 1, 5) = nature || '#'),
    CHECK ((reponse = 'non_deposee') = (
        depot_vu GLOB nature || '#[?]echeance@[0-9][0-9][0-9][0-9]'
        OR depot_vu GLOB nature || '#[?]echeance~prudente@[0-9][0-9][0-9][0-9]'
        OR depot_vu GLOB nature || '#[?]illisible@[0-9][0-9][0-9][0-9]')),
    CHECK (reponse = 'non_deposee' OR instr(depot_vu, '#?') = 0),
    CHECK ((reponse = 'exclu') = (fonds_vu IS NOT NULL)),
    CHECK ((reponse = 'exclu') = (fonds_exclu IS NOT NULL))
)"""

NOMS_DECLENCHEURS_BORNE = ('trg_part_fonds_travaux_borne_ins', 'trg_part_fonds_travaux_borne_maj')
_CORPS_BORNE = ("WHEN NEW.part_fonds_travaux IS NOT NULL AND (NEW.part_fonds_travaux < 0 "
                "OR NEW.part_fonds_travaux > COALESCE(NEW.montant, 0) "
                "OR typeof(NEW.part_fonds_travaux) NOT IN ('integer', 'null')) "
                "BEGIN SELECT RAISE(ABORT, 'part_fonds_travaux hors de [0, montant]'); END")
DDL_DECLENCHEURS_BORNE = (
    f"CREATE TRIGGER IF NOT EXISTS {NOMS_DECLENCHEURS_BORNE[0]} BEFORE INSERT ON depenses {_CORPS_BORNE}",
    f"CREATE TRIGGER IF NOT EXISTS {NOMS_DECLENCHEURS_BORNE[1]} BEFORE UPDATE OF part_fonds_travaux ON depenses {_CORPS_BORNE}",
)

NOM_INDEX_UNICITE = 'idx_fonds_travaux_229_deposee_unique'

DDL_INDEX_UNICITE = (f"CREATE UNIQUE INDEX {NOM_INDEX_UNICITE} ON fonds_travaux_229_deposee "
                     "(id_societe, annee) WHERE archive = 0")

class TableReponsesAnciennePleine(RuntimeError):
    """Documentation retirée de la version publique."""

def _table_reponses_ancienne(conn):
    """Documentation retirée de la version publique."""
    colonnes = {r[1] for r in conn.execute('PRAGMA table_info(fonds_travaux_229_deposee)')}
    if not colonnes or {'fonds_vu', 'fonds_exclu'} <= colonnes:
        return None
    return conn.execute('SELECT COUNT(*) FROM fonds_travaux_229_deposee').fetchone()[0]

def migrer_ir1_fonds_travaux(conn):
    """Documentation retirée de la version publique."""
    anciennes = _table_reponses_ancienne(conn)
    if anciennes:
        raise TableReponsesAnciennePleine(
            f"La table des réponses sur le fonds de travaux (fonds_travaux_229_deposee) date d'une version antérieure du "
            f"lot (colonnes fonds_vu et fonds_exclu absentes) et porte {anciennes} réponse(s) : la migration s'arrête, "
            "aucune donnée n'est modifiée. Faites sauvegarder ces réponses puis reconstruire la table (fonds_vu et fonds_exclu "
            "à renseigner pour les réponses « exclu ») avant de relancer l'application.")
    if anciennes == 0:
        conn.execute('DROP TABLE fonds_travaux_229_deposee')
    colonnes = {r[1] for r in conn.execute('PRAGMA table_info(depenses)')}
    if 'part_fonds_travaux' not in colonnes:
        conn.execute('ALTER TABLE depenses ADD COLUMN part_fonds_travaux INTEGER DEFAULT NULL')
    for ddl in DDL_DECLENCHEURS_BORNE:
        conn.execute(ddl)
    conn.execute(DDL_TABLE_REPONSES)
    conn.execute("SAVEPOINT fonds_travaux_229_index")
    try:
        conn.execute(f"DROP INDEX IF EXISTS {NOM_INDEX_UNICITE}")
        conn.execute(DDL_INDEX_UNICITE)
    except BaseException:
        conn.execute("ROLLBACK TO fonds_travaux_229_index")
        conn.execute("RELEASE fonds_travaux_229_index")
        raise
    conn.execute("RELEASE fonds_travaux_229_index")

class PartFondsInvalide(RefusMetier):
    """Documentation retirée de la version publique."""

def valider_part_fonds(texte, montant_centimes):
    """Documentation retirée de la version publique."""
    brut = str(texte if texte is not None else '').strip()
    if not brut:
        return None
    from helpers import euros_to_cents_ou_none, montant_fr
    part = euros_to_cents_ou_none(brut)
    if part is None:
        raise PartFondsInvalide(
            f"La part de fonds de travaux « {brut} » n'est pas un montant lisible : saisissez-la en euros "
            "(0 s'il n'y a pas de fonds de travaux dans cet appel), ou laissez le champ vide.")
    if part < 0:
        raise PartFondsInvalide(
            "La part de fonds de travaux ne peut pas être négative : saisissez 0 s'il n'y a pas de fonds de travaux "
            "dans cet appel.")
    if part > int(montant_centimes or 0):
        raise PartFondsInvalide(
            f"La part de fonds de travaux ({montant_fr(part)}) dépasse le montant de la dépense "
            f"({montant_fr(int(montant_centimes or 0))}) : saisissez la seule cotisation au fonds de travaux, "
            "telle qu'elle figure sur l'appel du syndic.")
    return part

def _maintenant(maintenant):
    if maintenant is None:
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(maintenant, datetime):
        return maintenant.strftime('%Y-%m-%d %H:%M:%S')
    return str(maintenant)

def _journaliser(conn, id_societe, id_depense, description, avant, apres, maintenant):
    """Documentation retirée de la version publique."""
    conn.execute(
        "INSERT INTO journal_audit (date_action, type_action, entite_type, entite_id, description, detail_avant, "
        "detail_apres, est_automatique, id_societe) VALUES (?, 'part_fonds_travaux', 'depense', ?, ?, ?, ?, 0, ?)",
        (_maintenant(maintenant), str(id_depense), description,
         json.dumps(avant, ensure_ascii=False), json.dumps(apres, ensure_ascii=False), id_societe))

def enregistrer_parts_fonds_travaux(conn, id_societe, annee, saisies, maintenant=None):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import sort_categorie, SORT_CASE
    from helpers import montant_fr
    ecritures = []
    for id_depense, texte, montant_vu in saisies:
        ligne = conn.execute(
            "SELECT id_depense, id_societe, categorie, montant, recuperable, archive, id_regularisation_source, "
            "date_depense, part_fonds_travaux, strftime('%Y', date_depense) AS annee_depense "
            "FROM depenses WHERE id_depense = ?", (id_depense,)).fetchone()
        if ligne is None or ligne['id_societe'] != id_societe or ligne['archive']:
            raise PartFondsInvalide(
                f"La dépense {id_depense} n'existe pas ou n'est pas de cette société : rechargez la page.")
        if ligne['annee_depense'] != str(annee):
            raise PartFondsInvalide(
                f"La dépense {id_depense} est datée de {ligne['annee_depense']}, pas de {annee} : sa date a changé depuis "
                f"l'affichage. Rien n'est enregistré. Rechargez la page de {annee} ; pour saisir la part de cette dépense, "
                f"ouvrez la page de {ligne['annee_depense']}.")
        if ligne['recuperable']:
            raise PartFondsInvalide(
                f"La dépense {id_depense} est récupérable auprès du locataire : elle n'entre pas dans la ligne des "
                "provisions pour charges de copropriété.")
        if sort_categorie(ligne['categorie']) != (SORT_CASE, '229'):
            raise PartFondsInvalide(
                f"La dépense {id_depense} n'est pas rangée dans la ligne des provisions pour charges de copropriété : "
                "la part de fonds de travaux ne s'y saisit pas.")
        if ligne['id_regularisation_source'] is not None:
            raise PartFondsInvalide(
                "Cette dépense a été créée depuis une régularisation de charges : elle ne contient pas de cotisation "
                "au fonds de travaux.")
        if int(round(ligne['montant'] or 0)) != int(montant_vu or 0):
            raise PartFondsInvalide(
                f"La dépense {id_depense} a changé depuis l'affichage de la page (montant actuel "
                f"{montant_fr(int(round(ligne['montant'] or 0)))}) : rechargez la page puis saisissez de nouveau.")
        part = valider_part_fonds(texte, int(round(ligne['montant'] or 0)))
        ecritures.append((ligne, part))
    annees = set()
    for ligne, part in ecritures:
        avant = ligne['part_fonds_travaux']
        if avant == part:
            continue
        conn.execute("UPDATE depenses SET part_fonds_travaux = ? WHERE id_depense = ?", (part, ligne['id_depense']))
        _journaliser(conn, ligne['id_societe'], ligne['id_depense'],
                     f"Part du fonds de travaux de la dépense {ligne['id_depense']} : {avant} -> {part} (centimes)",
                     {'part_fonds_travaux': avant}, {'part_fonds_travaux': part}, maintenant)
        annees.add(int(str(ligne['date_depense'])[:4]))
    return sorted(annees)

class ReponseFondsInvalide(RefusMetier):
    """Documentation retirée de la version publique."""

def signature_depot(nature, depots):
    """Documentation retirée de la version publique."""
    return str(nature) + '#' + '|'.join(
        f"{d['id']}:{d['date_depot']}:{int(d['rectificative'] or 0)}" for d in sorted(depots, key=lambda d: d['id']))

def non_deposee_possible(etat):
    """Documentation retirée de la version publique."""
    return bool(etat) and etat.get('code') == 'a_confirmer' and etat.get('motif') != 'atteste'

def reponse_valide(reponse, etat_courant, fonds_courant):
    """Documentation retirée de la version publique."""
    return (reponse is not None and reponse['depot_vu'] == etat_courant['signature']
            and (reponse['reponse'] != 'exclu' or reponse['fonds_vu'] == fonds_courant))

def etat_depot_fonds(conn, id_societe, annee, depose_une_2072, aujourdhui=None, repertoire=None):
    """Documentation retirée de la version publique."""
    from db import echeances, revision_irl
    from db.declarations_deposees import date_iso, deposees_pour
    from db.garde_exercice_clos import date_limite_depot
    annee = int(annee)
    nature = '2072' if depose_une_2072 else '2044'
    debut, fin = f'{annee}-01-01', f'{annee}-12-31'
    jour = date_iso(aujourdhui if aujourdhui is not None else revision_irl.aujourdhui())
    suffixe = '@' + jour[:4]
    depots = deposees_pour(conn, id_societe, nature, debut, fin)
    if depots:
        par_id = sorted(depots, key=lambda d: d['id'])
        non_rectificatifs = [d for d in par_id if not d['rectificative']]
        initial = non_rectificatifs[0] if non_rectificatifs else min(par_id, key=lambda d: (d['date_depot'], d['id']))
        dernier = max(par_id, key=lambda d: (d['date_depot'], d['id']))
        return {'code': 'depose', 'nature': nature, 'motif': None, 'depots': par_id, 'initial': initial,
                'dernier': dernier, 'rectificatives': sum(1 for d in par_id if d['rectificative']),
                'signature': signature_depot(nature, par_id)}
    from db.rattachement_referentiel import cle_de_la_societe
    cle = cle_de_la_societe(id_societe, conn)
    try:
        delai = echeances.delai_2072(annee, repertoire) if nature == '2072' else None
        e = echeances.etat_depot(conn, id_societe, cle, nature, debut, fin, delai, jour,
                                 echeances.charger_attestations(repertoire))
    except echeances.TableEcheancesInvalide:

        if jour <= date_limite_depot(nature, debut, fin):
            return {'code': 'non_depose', 'nature': nature, 'motif': None, 'echeance_etablie': False,
                    'signature': f'{nature}#?a_venir{suffixe}'}
        return {'code': 'a_confirmer', 'nature': nature, 'motif': 'echeances_illisibles', 'echeance_etablie': False,
                'signature': f'{nature}#?illisible{suffixe}'}
    etablie = delai is not None
    if e['code'] == 'referentiel':
        return {'code': 'a_confirmer', 'nature': nature, 'motif': 'atteste', 'libelle': e['libelle'],
                'echeance_etablie': etablie, 'signature': f'{nature}#?atteste{suffixe}'}
    if e['code'] == 'non_enregistre':
        corps = 'echeance' if etablie else 'echeance~prudente'
        return {'code': 'a_confirmer', 'nature': nature, 'motif': 'echeance_passee', 'echeance': e['echeance'],
                'base': e['base'], 'echeance_etablie': etablie, 'signature': f'{nature}#?{corps}{suffixe}'}
    return {'code': 'non_depose', 'nature': nature, 'motif': None, 'echeance_etablie': etablie,
            'signature': f'{nature}#?a_venir{suffixe}'}

def _ligne_dict(curseur):
    colonnes = [c[0] for c in curseur.description]
    ligne = curseur.fetchone()
    return dict(zip(colonnes, tuple(ligne))) if ligne is not None else None

def reponse_fonds_229_deposee(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    return _ligne_dict(conn.execute(
        "SELECT * FROM fonds_travaux_229_deposee WHERE id_societe = ? AND annee = ? AND archive = 0",
        (id_societe, int(annee))))

def enregistrer_reponse_fonds_229_deposee(conn, id_societe, annee, reponse, depot_vu, etat_courant, note='',
                                          maintenant=None, fonds_vu=None, fonds_courant=None, brut_courant=None):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    if reponse not in ('compris', 'exclu', 'exclu_vu', 'non_deposee'):
        raise ReponseFondsInvalide("Réponse illisible : choisissez l'une des réponses proposées.")
    if depot_vu != etat_courant.get('signature'):
        raise ReponseFondsInvalide(
            f"La situation du dépôt de {annee} a changé depuis l'affichage de la page : rechargez la page puis répondez de nouveau.")
    if reponse in ('compris', 'exclu', 'exclu_vu') and etat_courant.get('code') != 'depose':
        raise ReponseFondsInvalide(
            f"Saisissez d'abord le dépôt de {annee} au registre des déclarations, puis répondez.")
    if reponse == 'non_deposee' and not non_deposee_possible(etat_courant):
        if etat_courant.get('motif') == 'atteste':
            raise ReponseFondsInvalide(
                f"Le référentiel des échéances atteste un envoi de la déclaration de {annee} : saisissez son dépôt au "
                "registre des déclarations.")
        raise ReponseFondsInvalide(f"La déclaration de {annee} n'est pas présumée déposée : rien à confirmer.")
    if reponse in ('exclu', 'exclu_vu') and (fonds_courant is None or fonds_vu != fonds_courant):
        raise ReponseFondsInvalide(
            f"Les parts du fonds de travaux de {annee} ont changé depuis l'affichage de la page : rechargez la page puis "
            "répondez de nouveau.")
    nature = etat_courant['nature']
    avant = reponse_fonds_229_deposee(conn, id_societe, annee)
    fonds_vu_ecrit = fonds_exclu_ecrit = None
    if reponse == 'exclu_vu':
        permis = (avant is not None and avant['reponse'] == 'exclu' and avant['depot_vu'] == etat_courant['signature']
                  and avant['fonds_vu'] != fonds_courant and avant['fonds_exclu'] != fonds_courant
                  and brut_courant is not None and 0 < (avant['fonds_exclu'] or 0) <= brut_courant)
        if not permis:
            raise ReponseFondsInvalide(
                f"Cette réponse n'est possible qu'après un changement de vos parts de {annee} : choisissez l'une des "
                "réponses proposées.")
        fonds_vu_ecrit, fonds_exclu_ecrit = fonds_courant, avant['fonds_exclu']
    elif reponse == 'exclu':
        fonds_vu_ecrit = fonds_exclu_ecrit = fonds_courant
    reponse_ecrite = 'exclu' if reponse == 'exclu_vu' else reponse
    if avant is not None:
        conn.execute("UPDATE fonds_travaux_229_deposee SET archive = 1 WHERE id = ?", (avant['id'],))
    date_saisie = _maintenant(maintenant)
    curseur = conn.execute(
        "INSERT INTO fonds_travaux_229_deposee (id_societe, annee, nature, reponse, depot_vu, note, date_saisie, archive, "
        "fonds_vu, fonds_exclu) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?)",
        (id_societe, annee, nature, reponse_ecrite, depot_vu, str(note or ''), date_saisie, fonds_vu_ecrit, fonds_exclu_ecrit))
    conn.execute(
        "INSERT INTO journal_audit (date_action, type_action, entite_type, entite_id, description, detail_avant, "
        "detail_apres, est_automatique, id_societe) VALUES (?, 'reponse_fonds_travaux_229', "
        "'fonds_travaux_229_deposee', ?, ?, ?, ?, 0, ?)",
        (date_saisie, str(curseur.lastrowid),
         f"Réponse sur le fonds de travaux de la déclaration {nature} de {annee} : "
         f"{avant['reponse'] if avant else 'aucune'} -> {reponse_ecrite}",
         json.dumps({'reponse': avant['reponse'], 'depot_vu': avant['depot_vu'], 'fonds_vu': avant['fonds_vu'],
                     'fonds_exclu': avant['fonds_exclu']} if avant else None, ensure_ascii=False),
         json.dumps({'reponse': reponse_ecrite, 'depot_vu': depot_vu, 'fonds_vu': fonds_vu_ecrit,
                     'fonds_exclu': fonds_exclu_ecrit}, ensure_ascii=False), id_societe))
    return curseur.lastrowid
