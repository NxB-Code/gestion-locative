"""Documentation retirée de la version publique."""

MIGRATION_ID = '20261027_factures_reparties'

CLES_ADMISES = ('montants', 'pourcentages', 'parts_egales', 'tantiemes', 'surfaces')

CATEGORIE_AVANCE_COMPTE_AUTRUI = "Avance pour compte d'autrui (non déductible)"

NOMS_DECLENCHEURS = (
    'trg_fr_part_insert', 'trg_fr_part_figee', 'trg_fr_part_archive', 'trg_fr_part_delete',
    'trg_fr_entete_figee', 'trg_fr_entete_delete', 'trg_fr_scellement', 'trg_fr_entete_insert',
)

_CLES_SQL = ", ".join(f"'{c}'" for c in CLES_ADMISES)

_DDL_TABLE = f"""
CREATE TABLE IF NOT EXISTS factures_reparties (
    id_facture            TEXT PRIMARY KEY,
    date_facture          TEXT NOT NULL DEFAULT '',
    date_paiement         TEXT NOT NULL,
    fournisseur           TEXT DEFAULT '',
    reference             TEXT DEFAULT '',
    libelle               TEXT DEFAULT '',
    notes                 TEXT DEFAULT '',
    categorie             TEXT NOT NULL,
    sous_categorie        TEXT DEFAULT '',
    montant_total         INTEGER NOT NULL CHECK (montant_total > 0),
    montant_ht            INTEGER DEFAULT NULL CHECK (montant_ht IS NULL OR montant_ht >= 0),
    montant_tva           INTEGER DEFAULT NULL CHECK (montant_tva IS NULL OR montant_tva >= 0),
    id_societe_payeuse    TEXT DEFAULT NULL REFERENCES societes(id_societe) ON UPDATE CASCADE,
    payeur_libelle        TEXT NOT NULL DEFAULT '',
    id_societe_nommee     TEXT DEFAULT NULL REFERENCES societes(id_societe) ON UPDATE CASCADE,
    nommee_libelle        TEXT NOT NULL DEFAULT '',
    cle                   TEXT NOT NULL CHECK (cle IN ({_CLES_SQL})),
    pret_commun           INTEGER NOT NULL DEFAULT 0 CHECK (pret_commun IN (0, 1)),
    contrat_pret_commun   TEXT NOT NULL DEFAULT '',
    id_depense_paiement   TEXT DEFAULT NULL,
    id_document_principal TEXT DEFAULT NULL
                          REFERENCES documents(id_document) ON UPDATE CASCADE ON DELETE RESTRICT,
    id_facture_remplacee  TEXT DEFAULT NULL,
    doublons_ecartes      TEXT NOT NULL DEFAULT '',
    scellee               INTEGER NOT NULL DEFAULT 0 CHECK (scellee IN (0, 1)),
    archive               INTEGER NOT NULL DEFAULT 0 CHECK (archive IN (0, 1)),
    date_archive          TEXT NOT NULL DEFAULT '',
    cree_le               TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (id_societe_payeuse IS NOT NULL OR TRIM(payeur_libelle) <> ''),
    CHECK (pret_commun = 0 OR TRIM(contrat_pret_commun) <> '')
)
"""

_COLONNES_DEPENSES = (
    ('id_facture_repartie', 'TEXT DEFAULT NULL REFERENCES factures_reparties(id_facture) '
                            'ON UPDATE CASCADE ON DELETE RESTRICT'),
    ('poids_repartition', 'TEXT DEFAULT NULL'),
    ('poids_numerique', 'TEXT DEFAULT NULL'),
    ('rang_repartition', 'INTEGER DEFAULT NULL'),
)

_PART_CHANGE = (
    "NEW.id_facture_repartie IS NOT OLD.id_facture_repartie "
    "OR NEW.montant IS NOT OLD.montant "
    "OR COALESCE(TRIM(NEW.id_societe), '') <> COALESCE(TRIM(OLD.id_societe), '') "
    "OR COALESCE(TRIM(NEW.id_bien), '') <> COALESCE(TRIM(OLD.id_bien), '') "
    "OR COALESCE(TRIM(NEW.date_depense), '') <> COALESCE(TRIM(OLD.date_depense), '') "
    "OR COALESCE(TRIM(NEW.categorie), '') <> COALESCE(TRIM(OLD.categorie), '') "
    "OR NEW.poids_numerique IS NOT OLD.poids_numerique "
    "OR NEW.rang_repartition IS NOT OLD.rang_repartition"
)

_DDL_DECLENCHEURS = {

    'trg_fr_part_insert': """
CREATE TRIGGER IF NOT EXISTS trg_fr_part_insert
BEFORE INSERT ON depenses
FOR EACH ROW WHEN NEW.id_facture_repartie IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'Facture répartie introuvable : la part est refusée.')
    WHERE NOT EXISTS (SELECT 1 FROM factures_reparties WHERE id_facture = NEW.id_facture_repartie);
    SELECT RAISE(ABORT, 'Facture répartie archivée ou déjà scellée : aucune part ne peut y être ajoutée.')
    WHERE EXISTS (SELECT 1 FROM factures_reparties
                  WHERE id_facture = NEW.id_facture_repartie AND (archive <> 0 OR scellee <> 0));
    SELECT RAISE(ABORT, 'Une part de facture répartie ne peut pas être archivée à sa création.')
    WHERE COALESCE(NEW.archive, 0) <> 0;
    SELECT RAISE(ABORT, 'Le montant d''une part est absent ou négatif.')
    WHERE NEW.montant IS NULL OR NEW.montant < 0;
    SELECT RAISE(ABORT, 'Seule la société qui paie peut avoir une part à zéro.')
    WHERE NEW.montant = 0
      AND ((SELECT id_societe_payeuse FROM factures_reparties WHERE id_facture = NEW.id_facture_repartie) IS NULL
           OR NEW.id_societe IS NOT (SELECT id_societe_payeuse FROM factures_reparties
                                     WHERE id_facture = NEW.id_facture_repartie));
    SELECT RAISE(ABORT, 'Une part de facture répartie porte une société.')
    WHERE COALESCE(TRIM(NEW.id_societe), '') = '';
    SELECT RAISE(ABORT, 'Une part de montant positif porte un bien.')
    WHERE NEW.montant > 0 AND COALESCE(TRIM(NEW.id_bien), '') = '';
    SELECT RAISE(ABORT, 'Payeur hors logiciel : aucune ligne bancaire ne peut être liée à une part.')
    WHERE COALESCE(TRIM(NEW.id_ligne_bancaire), '') <> ''
      AND (SELECT id_societe_payeuse FROM factures_reparties WHERE id_facture = NEW.id_facture_repartie) IS NULL;
END""",

    'trg_fr_part_figee': f"""
CREATE TRIGGER IF NOT EXISTS trg_fr_part_figee
BEFORE UPDATE ON depenses
FOR EACH ROW WHEN OLD.id_facture_repartie IS NOT NULL OR NEW.id_facture_repartie IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'Une dépense existante ne se rattache pas à une facture répartie par cette voie.')
    WHERE OLD.id_facture_repartie IS NULL AND NEW.id_facture_repartie IS NOT NULL;
    SELECT RAISE(ABORT, 'Part de facture répartie figée : modifiez la répartition de la facture.')
    WHERE OLD.id_facture_repartie IS NOT NULL
      AND EXISTS (SELECT 1 FROM factures_reparties f WHERE f.id_facture = OLD.id_facture_repartie AND f.archive = 0)
      AND ({_PART_CHANGE});
END""",

    'trg_fr_part_archive': """
CREATE TRIGGER IF NOT EXISTS trg_fr_part_archive
BEFORE UPDATE OF archive ON depenses
FOR EACH ROW WHEN OLD.id_facture_repartie IS NOT NULL
              AND COALESCE(NEW.archive, 0) <> COALESCE(OLD.archive, 0)
BEGIN
    SELECT RAISE(ABORT, 'Part de facture répartie : annulez la répartition pour archiver ses parts.')
    WHERE COALESCE(NEW.archive, 0) <> 0
      AND EXISTS (SELECT 1 FROM factures_reparties f WHERE f.id_facture = OLD.id_facture_repartie AND f.archive = 0);
    SELECT RAISE(ABORT, 'Part d''une facture répartie archivée : elle ne se désarchive pas.')
    WHERE COALESCE(NEW.archive, 0) = 0
      AND EXISTS (SELECT 1 FROM factures_reparties f WHERE f.id_facture = OLD.id_facture_repartie AND f.archive <> 0);
END""",

    'trg_fr_part_delete': """
CREATE TRIGGER IF NOT EXISTS trg_fr_part_delete
BEFORE DELETE ON depenses
FOR EACH ROW WHEN OLD.id_facture_repartie IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'Part de facture répartie : elle ne se supprime pas, annulez la répartition.');
END""",

    'trg_fr_entete_figee': """
CREATE TRIGGER IF NOT EXISTS trg_fr_entete_figee
BEFORE UPDATE ON factures_reparties
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'Une facture répartie archivée ne se désarchive pas.')
    WHERE OLD.archive <> 0 AND NEW.archive = 0;
    SELECT RAISE(ABORT, 'Facture répartie scellée : elle est figée, modifiez la répartition par le geste prévu.')
    WHERE OLD.scellee = 1
      AND (NEW.scellee = 0
           OR NEW.id_facture IS NOT OLD.id_facture
           OR NEW.montant_total IS NOT OLD.montant_total
           OR NEW.id_societe_payeuse IS NOT OLD.id_societe_payeuse
           OR NEW.payeur_libelle IS NOT OLD.payeur_libelle
           OR NEW.id_societe_nommee IS NOT OLD.id_societe_nommee
           OR NEW.nommee_libelle IS NOT OLD.nommee_libelle
           OR NEW.cle IS NOT OLD.cle
           OR NEW.categorie IS NOT OLD.categorie
           OR NEW.date_paiement IS NOT OLD.date_paiement
           OR NEW.date_facture IS NOT OLD.date_facture
           OR NEW.pret_commun IS NOT OLD.pret_commun
           OR NEW.contrat_pret_commun IS NOT OLD.contrat_pret_commun
           OR NEW.doublons_ecartes IS NOT OLD.doublons_ecartes);
END""",

    'trg_fr_entete_delete': """
CREATE TRIGGER IF NOT EXISTS trg_fr_entete_delete
BEFORE DELETE ON factures_reparties
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'Une facture répartie ne se supprime pas : annulez la répartition.');
END""",

    'trg_fr_scellement': """
CREATE TRIGGER IF NOT EXISTS trg_fr_scellement
BEFORE UPDATE OF scellee ON factures_reparties
FOR EACH ROW WHEN OLD.scellee = 0 AND NEW.scellee = 1
BEGIN
    SELECT RAISE(ABORT, 'Scellement refusé : la somme des parts n''est pas égale au montant de la facture.')
    WHERE COALESCE((SELECT SUM(montant) FROM depenses
                    WHERE id_facture_repartie = NEW.id_facture AND COALESCE(archive, 0) = 0), 0) <> NEW.montant_total;
    SELECT RAISE(ABORT, 'Scellement refusé : une facture répartie compte au moins deux parts.')
    WHERE (SELECT COUNT(*) FROM depenses
           WHERE id_facture_repartie = NEW.id_facture AND COALESCE(archive, 0) = 0) < 2;
    SELECT RAISE(ABORT, 'Scellement refusé : une part de montant positif a une autre catégorie que la facture.')
    WHERE EXISTS (SELECT 1 FROM depenses
                  WHERE id_facture_repartie = NEW.id_facture AND COALESCE(archive, 0) = 0
                    AND montant > 0 AND COALESCE(categorie, '') <> NEW.categorie);
    SELECT RAISE(ABORT, 'Scellement refusé : une part n''a pas la date de paiement de la facture.')
    WHERE EXISTS (SELECT 1 FROM depenses
                  WHERE id_facture_repartie = NEW.id_facture AND COALESCE(archive, 0) = 0
                    AND COALESCE(date_depense, '') <> NEW.date_paiement);
END""",

    'trg_fr_entete_insert': """
CREATE TRIGGER IF NOT EXISTS trg_fr_entete_insert
BEFORE INSERT ON factures_reparties
FOR EACH ROW WHEN NEW.scellee <> 0 OR NEW.archive <> 0
BEGIN
    SELECT RAISE(ABORT, 'Une facture répartie naît ni scellée ni archivée : ajoutez d''abord ses parts.');
END""",
}

_DDL_MONTANT_POSITIF = {
    'chk_dep_montant_insert': """
CREATE TRIGGER chk_dep_montant_insert
BEFORE INSERT ON depenses
WHEN NEW.montant IS NOT NULL AND (NEW.montant < 0 OR (NEW.montant = 0 AND NEW.id_facture_repartie IS NULL))
BEGIN
    SELECT RAISE(ABORT, 'montant dépense doit être > 0');
END""",
    'chk_dep_montant_update': """
CREATE TRIGGER chk_dep_montant_update
BEFORE UPDATE ON depenses
WHEN NEW.montant IS NOT NULL AND (NEW.montant < 0 OR (NEW.montant = 0 AND NEW.id_facture_repartie IS NULL))
BEGIN
    SELECT RAISE(ABORT, 'montant dépense doit être > 0');
END""",
}

def migrer_factures_reparties(conn):
    """Documentation retirée de la version publique."""
    conn.execute(_DDL_TABLE)
    colonnes = {r[1] for r in conn.execute('PRAGMA table_info(depenses)')}
    for nom, definition in _COLONNES_DEPENSES:
        if nom not in colonnes:
            conn.execute(f'ALTER TABLE depenses ADD COLUMN {nom} {definition}')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_depenses_facture_repartie ON depenses(id_facture_repartie)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_factures_reparties_payeuse '
                 'ON factures_reparties(id_societe_payeuse)')
    for nom, ddl in _DDL_MONTANT_POSITIF.items():
        conn.execute(f'DROP TRIGGER IF EXISTS {nom}')
        conn.execute(ddl)
    for nom in NOMS_DECLENCHEURS:
        conn.execute(_DDL_DECLENCHEURS[nom])

import hashlib
import json
import logging
import re
import uuid
from datetime import date, datetime
from fractions import Fraction

from services.refus_metier import message_pour_utilisateur

N_LIGNES = 6
CHOIX_PERSONNE = '__personne__'
_RE_ID_FACTURE = re.compile(r'^FAC-[0-9A-F]{10}$')

MSG_RECALCUL = "Montants recalculés au centime : vérifiez, puis Répartir."
MSG_NATURE = ("Une facture répartie a une nature déductible : saisissez une dépense non déductible dans l'entité "
              "concernée.")
MSG_TAXE_FONCIERE = ("Taxe foncière : établie au nom du propriétaire au 1er janvier, elle ne se partage pas entre "
                     "entités (art. 1400 et 1415 CGI).")
MSG_TAXE_FONCIERE_NOMMEE = ("Taxe foncière : l'avis est établi au nom du propriétaire au 1er janvier (art. 1400 et "
                            "1415 CGI) : choisissez comme entité nommée la société propriétaire des biens.")
MSG_EMPRUNT = ("Intérêts et frais d'emprunt : seul l'emprunteur les déduit (art. 31 I 1° d CGI). Une échéance payée "
               "pour une autre entité est une avance.")
MSG_MARQUEUR_AVANCE = "Déduction à confirmer : remboursement ou mandat (art. 31 I 1° CGI)"
MSG_PRET_ENTIER = "Non déductible — art. 15 II CGI et BOI-RFPI-CHAMP-20-20 (bien prêté gratuitement)"
MSG_PRET_PARTIEL = "Bien prêté une partie de l'année : partage des charges à valider (art. 15 II CGI et BOI-RFPI-CHAMP-20-20)"

def _euros(centimes):
    from db.fiscal._commun import euros_fr
    return euros_fr(centimes)

def nouvel_id_facture():
    return 'FAC-' + uuid.uuid4().hex[:10].upper()

def _nouvel_id_depense():
    return 'DEP-' + uuid.uuid4().hex[:10].upper()

def _soc_ir(regime_fiscal):
    """Documentation retirée de la version publique."""
    from db.fiscal.amortissements import _REGIMES_AMORTISSABLES
    return ((regime_fiscal or 'IR').strip() or 'IR') not in _REGIMES_AMORTISSABLES

def _iso_valide(texte):
    try:
        date.fromisoformat((texte or '').strip())
        return True
    except ValueError:
        return False

def _date_fr(iso):
    iso = (iso or '').strip()
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}" if len(iso) >= 10 and iso[4] == '-' else iso

def marqueur_a_confirmer(regime_fiscal, id_societe_part, montant, id_societe_payeuse, payeur_libelle=''):
    """Documentation retirée de la version publique."""
    if (montant or 0) <= 0 or not _soc_ir(regime_fiscal):
        return None
    if id_societe_payeuse and id_societe_payeuse == id_societe_part:
        return None
    if not id_societe_payeuse:
        return f"Payé par {(payeur_libelle or '').strip()} : avance d'associé à constater ; déduction à confirmer."
    return MSG_MARQUEUR_AVANCE

def _mention_pret_gratuit(conn, id_societe, id_bien, annee):
    """Documentation retirée de la version publique."""
    from db.biens_prets_gratuits import lire_prets_gratuits
    if not id_bien or not str(annee or '').isdigit():
        return None
    pret = lire_prets_gratuits(conn, id_societe, int(annee)).get(id_bien)
    if not pret:
        return None
    return MSG_PRET_ENTIER if pret['annee_entiere'] else MSG_PRET_PARTIEL

def mentions_tva(entete, societes, parts):
    """Documentation retirée de la version publique."""
    nommee = entete.get('id_societe_nommee')
    info = societes.get(nommee) if nommee else None
    nom_nommee = (info or {}).get('nom_societe') or (entete.get('nommee_libelle') or '').strip()
    positives = [p for p in parts if (p.get('montant') or 0) > 0]
    facture = None
    par_part = {}
    if info and int(info.get('assujetti_tva') or 0) == 1:
        if any(p['id_societe'] != nommee for p in positives):
            facture = (f"Facture au nom de {nom_nommee} : une refacturation avec TVA aux autres entités est à émettre "
                       "(voir votre comptable).")
    else:
        for p in positives:
            if int((societes.get(p['id_societe']) or {}).get('assujetti_tva') or 0) == 1:
                par_part[p['cle']] = f"Part TTC : TVA non récupérable (facture au nom de {nom_nommee})."
    return facture, par_part

def _societes_info(conn):
    return {r['id_societe']: dict(r) for r in conn.execute(
        "SELECT id_societe, nom_societe, COALESCE(regime_fiscal, '') AS regime_fiscal, "
        "COALESCE(assujetti_tva, 0) AS assujetti_tva FROM societes")}

def _couples_remplaces(conn, id_facture):
    """Documentation retirée de la version publique."""
    f = lire_facture(conn, id_facture) if id_facture else None
    if f is None or int(f.get('archive') or 0):
        return set()
    return {(p['id_societe'], p['id_bien']) for p in f['parts'] if not int(p.get('archive') or 0) and p.get('id_bien')}

def options_lignes(conn, remplace=''):
    """Documentation retirée de la version publique."""
    lignes = conn.execute(
        "SELECT b.id_bien, b.id_societe, COALESCE(b.adresse_complete, '') AS adresse, s.nom_societe "
        "FROM biens b JOIN societes s ON s.id_societe = b.id_societe "
        "WHERE COALESCE(b.archive, 0) = 0 AND COALESCE(s.archive, 0) = 0 "
        "ORDER BY s.nom_societe, b.adresse_complete, b.id_bien").fetchall()
    options = [{'valeur': f"{r['id_societe']}|{r['id_bien']}",
                'libelle': f"{r['nom_societe']} · {(r['adresse'] or r['id_bien'])[:50]}"} for r in lignes]
    connues = {o['valeur'] for o in options}
    for societe, bien in sorted(_couples_remplaces(conn, remplace)):
        if f'{societe}|{bien}' not in connues:
            options.append({'valeur': f'{societe}|{bien}', 'libelle': _nom_du_couple(conn, societe, bien) + ' (bien archivé)'})
    return options

def _nom_du_couple(conn, societe, bien):
    """Documentation retirée de la version publique."""
    s = conn.execute("SELECT nom_societe FROM societes WHERE id_societe = ?", (societe,)).fetchone()
    b = conn.execute("SELECT adresse_complete FROM biens WHERE id_bien = ?", (bien,)).fetchone()
    nom = (s['nom_societe'] if s else '') or societe
    return f"{nom} · {((b['adresse_complete'] if b else '') or bien)[:50]}" if bien else nom

def options_societes(conn):
    return [dict(r) for r in conn.execute(
        "SELECT id_societe, nom_societe FROM societes WHERE COALESCE(archive, 0) = 0 ORDER BY nom_societe")]

def lire_facture(conn, id_facture):
    """Documentation retirée de la version publique."""
    entete = conn.execute("SELECT * FROM factures_reparties WHERE id_facture = ?", (id_facture,)).fetchone()
    if not entete:
        return None
    entete = dict(entete)
    parts = [dict(r) for r in conn.execute(
        "SELECT * FROM depenses WHERE id_facture_repartie = ? ORDER BY COALESCE(archive, 0), rang_repartition, id_depense",
        (id_facture,))]
    entete['parts'] = parts
    return entete

def etat_facture(conn, id_facture):
    """Documentation retirée de la version publique."""
    f = lire_facture(conn, id_facture)
    if f is None:
        return None
    societes = _societes_info(conn)
    biens = {r['id_bien']: (r['adresse_complete'] or r['id_bien']) for r in conn.execute(
        "SELECT id_bien, adresse_complete FROM biens")}
    actives = [p for p in f['parts'] if not int(p.get('archive') or 0)]
    f['active'] = not int(f.get('archive') or 0)
    f['nb_parts'] = len([p for p in actives if (p.get('rang_repartition') or 0) >= 1])
    annee = (f.get('date_paiement') or '')[:4]
    pour_tva = [{'cle': p['id_depense'], 'id_societe': p['id_societe'], 'montant': p['montant']} for p in actives]
    f['mention_tva'], mentions_part = mentions_tva(f, societes, pour_tva)
    payeur_nom = (societes.get(f['id_societe_payeuse']) or {}).get('nom_societe') if f.get('id_societe_payeuse') \
        else (f.get('payeur_libelle') or '')
    nommee_nom = (societes.get(f['id_societe_nommee']) or {}).get('nom_societe') if f.get('id_societe_nommee') \
        else (f.get('nommee_libelle') or '')
    f['payeur_nom'], f['nommee_nom'] = payeur_nom, nommee_nom
    for p in f['parts']:
        info = societes.get(p['id_societe']) or {}
        p['nom_societe'] = info.get('nom_societe') or p['id_societe']
        p['adresse_bien'] = biens.get(p['id_bien'], '') if (p.get('id_bien') or '').strip() else ''
        p['marqueur'] = marqueur_a_confirmer(info.get('regime_fiscal'), p['id_societe'], p['montant'],
                                             f.get('id_societe_payeuse'), f.get('payeur_libelle'))
        p['mention_pret'] = _mention_pret_gratuit(conn, p['id_societe'], p['id_bien'], annee) if p['montant'] > 0 else None
        p['mention_tva'] = mentions_part.get(p['id_depense'])

    f['ecart_arrondi'] = {}
    rangs = [p for p in actives if (p.get('rang_repartition') or 0) >= 1 and p.get('poids_numerique') not in (None, '')]
    if f['cle'] != 'montants' and len(rangs) >= 2:
        from db.repartition import repartir_detail
        rangs.sort(key=lambda p: p['rang_repartition'])
        try:
            _parts, ecarts = repartir_detail(int(f['montant_total']), [Fraction(p['poids_numerique']) for p in rangs])
            f['ecart_arrondi'] = {rangs[r - 1]['rang_repartition']: c for r, c in ecarts.items()}
        except Exception:                                                                    # pragma: no cover
            logging.exception("Écart d'arrondi non recalculé (%s)", id_facture)
    return f

def liste_factures(conn):
    """Documentation retirée de la version publique."""
    return [dict(r) for r in conn.execute(
        "SELECT f.*, (SELECT COUNT(*) FROM depenses d WHERE d.id_facture_repartie = f.id_facture "
        "             AND COALESCE(d.archive, 0) = 0 AND COALESCE(d.rang_repartition, 0) >= 1) AS nb_parts, "
        "       COALESCE(sp.nom_societe, f.payeur_libelle) AS payeur_nom "
        "FROM factures_reparties f LEFT JOIN societes sp ON sp.id_societe = f.id_societe_payeuse "
        "ORDER BY f.archive, f.date_paiement DESC, f.id_facture DESC")]

def parts_pour_liste(conn, ids):
    """Documentation retirée de la version publique."""
    ids = [i for i in ids if i]
    if not ids:
        return {}
    marques = ','.join('?' * len(ids))
    societes = _societes_info(conn)
    resultat = {}
    for r in conn.execute(
            f"SELECT d.id_depense, d.id_facture_repartie, d.rang_repartition, d.montant, d.id_societe, "
            f"       f.id_societe_payeuse, f.payeur_libelle, f.id_document_principal AS piece, "
            f"       (SELECT COUNT(*) FROM depenses x WHERE x.id_facture_repartie = d.id_facture_repartie "
            f"          AND COALESCE(x.archive, 0) = 0 AND COALESCE(x.rang_repartition, 0) >= 1) AS n "
            f"FROM depenses d JOIN factures_reparties f ON f.id_facture = d.id_facture_repartie "
            f"WHERE d.id_depense IN ({marques})", ids):
        info = societes.get(r['id_societe']) or {}
        resultat[r['id_depense']] = {
            'id_facture': r['id_facture_repartie'], 'rang': r['rang_repartition'] or 0, 'n': r['n'],
            'piece': bool(r['piece']),
            'marqueur': marqueur_a_confirmer(info.get('regime_fiscal'), r['id_societe'], r['montant'],
                                             r['id_societe_payeuse'], r['payeur_libelle'])}
    return resultat

def _journal(conn, type_action, id_facture, id_societe, description, avant, apres, ip=''):
    """Documentation retirée de la version publique."""
    conn.execute(
        "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres, "
        "ip_source, est_automatique, id_societe) VALUES (?, 'facture_repartie', ?, ?, ?, ?, ?, 0, ?)",
        (type_action, id_facture, description, avant, apres, ip or '', id_societe))

def _json_facture(entete, parts, ecart_arrondi=None):
    """Documentation retirée de la version publique."""
    return json.dumps({
        'id_facture': entete['id_facture'], 'cle': entete['cle'], 'montant_total': entete['montant_total'],
        'id_societe_payeuse': entete.get('id_societe_payeuse'), 'payeur_libelle': entete.get('payeur_libelle') or '',
        'id_societe_nommee': entete.get('id_societe_nommee'), 'nommee_libelle': entete.get('nommee_libelle') or '',
        'date_facture': entete.get('date_facture') or '', 'date_paiement': entete['date_paiement'],
        'categorie': entete['categorie'], 'pret_commun': int(entete.get('pret_commun') or 0),
        'contrat_pret_commun': entete.get('contrat_pret_commun') or '',
        'id_facture_remplacee': entete.get('id_facture_remplacee'),
        'parts': [{'id_depense': p['id_depense'], 'id_societe': p['id_societe'], 'id_bien': p.get('id_bien') or '',
                   'rang_repartition': p.get('rang_repartition'), 'poids_numerique': p.get('poids_numerique'),
                   'poids_repartition': p.get('poids_repartition'), 'montant': p['montant'],
                   'recuperable': int(p.get('recuperable') or 0), 'part_teom': p.get('part_teom')} for p in parts],
        'ecart_arrondi': {str(r): c for r, c in (ecart_arrondi or {}).items()},
    }, ensure_ascii=False)

def refus_annulation(conn, id_facture):
    """Documentation retirée de la version publique."""
    f = lire_facture(conn, id_facture)
    if f is None:
        return "Facture répartie introuvable."
    if int(f.get('archive') or 0):
        return "Cette facture est déjà annulée."
    for p in f['parts']:
        if int(p.get('archive') or 0):
            continue
        if (p.get('id_regularisation_source') or '').strip():
            return ("Une part vient d'une régularisation de charges : annulez d'abord cette régularisation, puis "
                    "annulez la répartition.")
        annee = (p.get('date_depense') or '')[:4]
        bien = (p.get('id_bien') or '').strip()
        if bien and annee.isdigit():
            envoi = conn.execute(
                "SELECT 1 FROM regularisations_charges r JOIN locataires l ON l.id_locataire = r.id_locataire "
                "WHERE l.id_bien_affecte = ? AND r.annee = ? "
                "  AND (TRIM(COALESCE(r.date_envoi_decompte, '')) <> '' OR COALESCE(r.statut, '') <> 'A régulariser') "
                "LIMIT 1", (bien, int(annee))).fetchone()
            if envoi:
                return (f"Le décompte {annee} est déjà envoyé au locataire : faites une régularisation rectificative.")
        d = (p.get('date_depense') or '').strip()
        if p.get('id_societe') and d:
            clos = conn.execute(
                "SELECT 1 FROM exercices_comptables WHERE id_societe = ? AND statut = 'clos' "
                "AND COALESCE(archive, 0) = 0 AND date_debut <= ? AND date_fin >= ? LIMIT 1",
                (p['id_societe'], d, d)).fetchone()
            if clos:
                return "Exercice clos : la déclaration se rectifie, la facture ne s'efface pas."
    return None

def annuler(conn, id_facture, ip='', motif_remplacement=None):
    """Documentation retirée de la version publique."""
    refus = refus_annulation(conn, id_facture)
    if refus:
        return False, refus
    f = lire_facture(conn, id_facture)
    parts = [p for p in f['parts'] if not int(p.get('archive') or 0)]
    liberees = []
    for p in parts:
        ligne_id = (p.get('id_ligne_bancaire') or '').strip()
        if not ligne_id:
            if int(p.get('rapproche') or 0):
                return False, ("Annulation refusée : le lien entre une part et la banque est incohérent. Vérifiez les "
                               "fiches ; aucune donnée modifiée.")
            continue
        lignes = conn.execute("SELECT * FROM releve_bancaire WHERE id_ligne = ? OR id_transaction = ? "
                              "OR id_transaction_matched = ?", (ligne_id, p['id_depense'], p['id_depense'])).fetchall()
        coherent = False
        if len(lignes) == 1:
            ligne = lignes[0]
            liens = {v for v in (ligne['id_transaction'], ligne['id_transaction_matched']) if v}
            coherent = (ligne['id_ligne'] == ligne_id and ligne['id_societe'] == p['id_societe']
                        and liens == {p['id_depense']} and bool(p.get('rapproche'))
                        and (ligne['statut'] or '').startswith('Rapproché'))
            if conn.execute("SELECT 1 FROM depenses WHERE id_ligne_bancaire = ? AND id_depense <> ? "
                            "AND COALESCE(archive, 0) = 0 LIMIT 1", (ligne_id, p['id_depense'])).fetchone():
                coherent = False
        if not coherent:
            return False, ("Annulation refusée : le lien entre une part et la banque est incohérent. Vérifiez les "
                           "fiches ; aucune donnée modifiée.")
    avant = _json_facture(f, parts)
    maintenant = datetime.now().isoformat()
    conn.execute("UPDATE factures_reparties SET archive = 1, date_archive = ? WHERE id_facture = ?",
                 (maintenant, id_facture))
    for p in parts:
        ligne_id = (p.get('id_ligne_bancaire') or '').strip()
        if ligne_id:
            conn.execute("UPDATE releve_bancaire SET statut = 'Non rapproché', id_transaction = '', "
                         "id_transaction_matched = '' WHERE id_ligne = ?", (ligne_id,))
            liberees.append(ligne_id)
        conn.execute("UPDATE depenses SET archive = 1, date_archive = ?, rapproche = 0, id_ligne_bancaire = '' "
                     "WHERE id_depense = ?", (maintenant, p['id_depense']))
    _journal(conn, 'ANNULER_REPARTITION', id_facture, f.get('id_societe_payeuse') or f.get('id_societe_nommee'),
             'Répartition annulée' + (f" (remplacée par {motif_remplacement})" if motif_remplacement else ''),
             avant, json.dumps({'archive': 1, 'lignes_liberees': liberees}, ensure_ascii=False), ip)
    return True, "Répartition annulée."

CHAMPS_ENTETE = ('id_facture', 'remplace', 'date_facture', 'date_paiement', 'fournisseur', 'reference', 'libelle', 'notes',
                 'categorie', 'sous_categorie', 'montant_total', 'payeuse', 'payeur_libelle', 'nommee', 'nommee_libelle',
                 'cle', 'contrat_pret_commun', 'id_document_principal')

def lire_saisie(form):
    """Documentation retirée de la version publique."""
    s = {c: (form.get(c) or '').strip() for c in CHAMPS_ENTETE}
    s['pret_commun'] = (form.get('pret_commun') or '').strip() == '1'
    s['doublon_ok'] = (form.get('doublon_ok') or '').strip() == '1'
    s['sans_numero'] = (form.get('sans_numero') or '').strip() == '1'
    s['pertes_ok'] = (form.get('pertes_ok') or '').strip()
    s['lignes'] = []
    for i in range(1, N_LIGNES + 1):
        s['lignes'].append({
            'n': i, 'ligne': (form.get(f'ligne_{i}') or '').strip(), 'valeur': (form.get(f'valeur_{i}') or '').strip(),
            'recuperable': (form.get(f'recuperable_{i}') or '').strip() == '1',
            'part_teom': (form.get(f'part_teom_{i}') or '').strip(), 'echo': (form.get(f'echo_{i}') or '').strip()})
    return s

class _Retour(Exception):
    """Documentation retirée de la version publique."""

    def __init__(self, statut, message, **plus):
        super().__init__(message)
        self.statut, self.message, self.plus = statut, message, plus

def _refus(message):
    raise _Retour('refus', message)

def _centimes_vers_saisie(centimes):
    return '%d.%02d' % (centimes // 100, centimes % 100)

def _controler_entete(conn, s, plancher):
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents_ou_none
    from database import CATEGORIES_DEPENSES
    from db.fiscal._commun import sort_categorie, SORT_CASE
    if not _RE_ID_FACTURE.match(s['id_facture']):
        _refus("Le formulaire a expiré : rechargez la page, puis recommencez.")
    if not _iso_valide(s['date_facture']):
        _refus("La date de la facture est requise.")
    if not _iso_valide(s['date_paiement']):
        _refus("La date de paiement est requise (vide par défaut : saisissez celle du règlement au fournisseur).")
    if s['date_paiement'] < plancher:
        from db.plancher import libelle_plancher
        _refus(f"La base démarre au {libelle_plancher(conn)}. Les dépenses antérieures ne sont pas acceptées.")
    total = euros_to_cents_ou_none(s['montant_total'])
    if total is None or total <= 0:
        _refus("Le montant de la facture est requis (supérieur à 0).")
    if s['categorie'] not in CATEGORIES_DEPENSES:
        _refus("Catégorie inconnue : choisissez une catégorie de la liste.")
    if sort_categorie(s['categorie'], pour_deduction=False)[0] != SORT_CASE:
        _refus(MSG_NATURE)
    if s['cle'] not in CLES_ADMISES:
        _refus("Choisissez une clé de répartition : montants, pourcentages, parts égales, tantièmes ou surfaces.")
    societes = {r['id_societe']: dict(r) for r in conn.execute(
        "SELECT id_societe, nom_societe, COALESCE(archive, 0) AS archive FROM societes")}

    def entite(choix, libelle, nom_champ):
        if choix == CHOIX_PERSONNE:
            if not libelle:
                _refus(f"{nom_champ} : indiquez qui (une personne hors logiciel).")
            return None, libelle
        if choix not in societes or societes[choix]['archive']:
            _refus(f"{nom_champ} : choisissez une société de la liste ou « Une personne (hors logiciel) ».")
        return choix, ''
    if not s['payeuse']:
        _refus("Qui a payé ? Choisissez une société ou « Une personne (hors logiciel) ».")
    payeuse, payeur_libelle = entite(s['payeuse'], s['payeur_libelle'], "Le payeur")
    if s['nommee']:
        nommee, nommee_libelle = entite(s['nommee'], s['nommee_libelle'], "L'entité nommée")
    else:
        nommee, nommee_libelle = payeuse, payeur_libelle
    return {
        'id_facture': s['id_facture'], 'date_facture': s['date_facture'], 'date_paiement': s['date_paiement'],
        'fournisseur': s['fournisseur'], 'reference': s['reference'], 'libelle': s['libelle'], 'notes': s['notes'],
        'categorie': s['categorie'], 'sous_categorie': s['sous_categorie'], 'montant_total': total,
        'id_societe_payeuse': payeuse, 'payeur_libelle': payeur_libelle, 'id_societe_nommee': nommee,
        'nommee_libelle': nommee_libelle, 'cle': s['cle'], 'societes': societes}

def _controler_lignes(conn, s, entete):
    """Documentation retirée de la version publique."""
    retenues = []
    couples = set()
    remplaces = _couples_remplaces(conn, s['remplace'])
    for l in s['lignes']:
        if not l['ligne']:
            if l['valeur']:
                _refus(f"La ligne {l['n']} a une valeur mais pas de société · bien : choisissez-les ou videz la ligne.")
            continue
        societe, _sep, bien = l['ligne'].partition('|')
        if not societe or not bien:
            _refus(f"La ligne {l['n']} doit porter une société ET un bien (une part sans bien est refusée).")
        r = conn.execute("SELECT id_bien, id_societe, adresse_complete, surface_m2, tantiemes_millieme, "
                         "COALESCE(archive, 0) AS archive FROM biens "
                         "WHERE id_bien = ? AND id_societe = ?", (bien, societe)).fetchone()
        if not r or (r['archive'] != 0 and (societe, bien) not in remplaces):
            _refus(f"Le bien de la ligne {l['n']} n'appartient pas à la société choisie (ou est archivé).")
        if (societe, bien) in couples:
            _refus("Deux lignes portent la même société et le même bien : regroupez-les en une seule.")
        couples.add((societe, bien))
        retenues.append({**l, 'id_societe': societe, 'id_bien': bien, 'libelle_bien': (r['adresse_complete'] or bien),
                         'surface': r['surface_m2'], 'tantiemes': r['tantiemes_millieme'], 'rang': len(retenues) + 1})
    if len(retenues) < 1:
        _refus("Ajoutez au moins une ligne : une société · bien et sa part.")
    return retenues

def _refus_par_nature(s, entete, lignes):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import sort_categorie, SORT_CASE
    sort = sort_categorie(entete['categorie'], pour_deduction=False)
    societes = {l['id_societe'] for l in lignes}
    pret_commun, contrat = False, ''
    if sort == (SORT_CASE, '227'):
        if len(societes) > 1:
            _refus(MSG_TAXE_FONCIERE)
        if entete['id_societe_nommee'] not in societes:
            _refus(MSG_TAXE_FONCIERE_NOMMEE)
    elif sort == (SORT_CASE, '250'):
        pret_commun = s['pret_commun']
        contrat = s['contrat_pret_commun']
        if len(societes) > 1 and not pret_commun:
            _refus(MSG_EMPRUNT)
        if pret_commun and not contrat:
            _refus("Prêt commun (co-emprunteurs) : indiquez la référence du contrat de prêt.")
        if not pret_commun:
            contrat = ''
    return pret_commun, contrat

def _poids_des_lignes(entete, lignes):
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents_ou_none
    from db.repartition import RepartitionRefusee, poids_depuis_saisie, pourcentage_vers_dix_mille
    from services.refus_metier import message_pour_utilisateur
    cle = entete['cle']
    valeurs = []
    for l in lignes:
        if cle == 'montants':
            m = euros_to_cents_ou_none(l['valeur'])
            if m is None or m <= 0:
                _refus(f"Le montant de la ligne {l['n']} est requis (supérieur à 0).")
            valeurs.append(m)
        elif cle == 'pourcentages':
            try:
                valeurs.append(pourcentage_vers_dix_mille(l['valeur']))
            except RepartitionRefusee as exc:
                _refus(f"Ligne {l['n']} : {message_pour_utilisateur(exc)}")
        elif cle == 'parts_egales':
            valeurs.append(1)
        elif cle == 'tantiemes':
            t = l['tantiemes']
            if t is None or int(t) <= 0:
                _refus(f"Tantièmes absents pour {l['libelle_bien']} : saisissez-les sur la fiche du bien, ou choisissez "
                       "une autre clé.")
            valeurs.append(int(t))
        else:
            sf = l['surface']
            if sf is None or float(sf) <= 0:
                _refus(f"Surface absente pour {l['libelle_bien']} : saisissez-la sur la fiche du bien, ou choisissez "
                       "une autre clé.")
            valeurs.append(sf)
    try:
        return poids_depuis_saisie(cle, valeurs)
    except RepartitionRefusee as exc:
        _refus(message_pour_utilisateur(exc))

def _pourcent_texte(poids_dix_mille):
    """Documentation retirée de la version publique."""
    from decimal import Decimal
    pc = Fraction(poids_dix_mille) / 100
    if pc.denominator == 1:
        return str(pc.numerator)
    return format(Decimal(pc.numerator) / Decimal(pc.denominator), 'f').rstrip('0').rstrip('.').replace('.', ',')

def _texte_poids_affiche(cle, poids):
    from db.repartition import texte_poids
    if cle == 'montants':
        return _euros(int(poids))
    if cle == 'pourcentages':
        return _pourcent_texte(poids) + ' %'
    if cle == 'tantiemes':
        return f"{int(poids)} tantièmes"
    if cle == 'surfaces':
        return texte_poids(poids).replace('.', ',') + ' m²'
    return "part égale"

def _calculer_parts(entete, lignes, poids):
    """Documentation retirée de la version publique."""
    from db.repartition import repartir_detail, texte_poids
    if entete['cle'] == 'montants':
        montants, ecarts = [int(p) for p in poids], {}
    else:
        montants, ecarts = repartir_detail(entete['montant_total'], poids)
    parts = []
    for l, w, m in zip(lignes, poids, montants):
        if m <= 0:
            _refus(f"La ligne {l['n']} recevrait 0,00 € : retirez-la ou changez la clé de répartition.")
        parts.append({'rang': l['rang'], 'id_societe': l['id_societe'], 'id_bien': l['id_bien'], 'montant': m,
                      'poids_numerique': texte_poids(w), 'poids_repartition': _texte_poids_affiche(entete['cle'], w),
                      'recuperable': 1 if l['recuperable'] else 0, 'part_teom_saisie': l['part_teom'],
                      'n_ligne': l['n']})
    return parts, ecarts

def _controles_des_parts(entete, parts):
    """Documentation retirée de la version publique."""
    from db.constats_charges import refus_recuperable
    from db.depenses_teom import PartTeomInvalide, lire_part_teom_du_formulaire
    for p in parts:
        refus = refus_recuperable(entete['categorie'], p['recuperable'])
        if refus:
            _refus(f"Ligne {p['n_ligne']} : {refus}")
        try:
            p['part_teom'] = lire_part_teom_du_formulaire(
                {'categorie': entete['categorie'], 'part_teom': p['part_teom_saisie']}, p['montant'])
        except PartTeomInvalide as exc:
            _refus(f"Ligne {p['n_ligne']} : {exc}")

def _part_nulle_du_payeur(entete, parts):
    """Documentation retirée de la version publique."""
    payeuse = entete['id_societe_payeuse']
    if payeuse and not any(p['id_societe'] == payeuse for p in parts):
        return {'rang': 0, 'id_societe': payeuse, 'id_bien': '', 'montant': 0, 'poids_numerique': '0',
                'poids_repartition': 'Avance du payeur', 'recuperable': 0, 'part_teom': None,
                'categorie_speciale': CATEGORIE_AVANCE_COMPTE_AUTRUI, 'n_ligne': 0}
    return None

def doublons_probables(conn, id_societe_payeuse, total, date_paiement):
    """Documentation retirée de la version publique."""
    if not id_societe_payeuse:
        return []
    return [r['id_depense'] for r in conn.execute(
        "SELECT id_depense FROM depenses WHERE id_societe = ? AND COALESCE(archive, 0) = 0 "
        "AND id_facture_repartie IS NULL AND montant = ? "
        "AND ABS(julianday(date_depense) - julianday(?)) <= 31 ORDER BY id_depense",
        (id_societe_payeuse, total, date_paiement))]

def _controle_doublons_d1(conn, s, entete, ancienne, candidats=()):
    """Documentation retirée de la version publique."""
    from db.doublons_depenses import controler_depense, numero_requis
    c = controler_depense(
        conn, fournisseur=entete['fournisseur'], reference=entete['reference'], montant=entete['montant_total'],
        date_depense=entete['date_paiement'], categorie=entete['categorie'], sans_numero=s['sans_numero'],
        autre_facture_ok=s['doublon_ok'], exclure_factures=[x for x in (ancienne, entete['id_facture']) if x])
    if c['doublon']:
        raise _Retour('refus', "Cette facture est déjà enregistrée (même fournisseur, même numéro) : la répartir une seconde "
                               "fois la déduirait deux fois. Rien n'a été enregistré. Si c'est une autre facture, corrigez "
                               "le numéro.", doublons=[d['id_depense'] for d in c['doublon']])
    if c['numero_manquant']:
        raise _Retour('numero', "Le numéro de facture est requis pour cette catégorie : saisissez-le, ou cochez « Pièce "
                                "sans numéro (ticket, prélèvement) ».")

    suite = ""
    if candidats:
        nom = entete['societes'][entete['id_societe_payeuse']]['nom_societe']
        suite = f" Une dépense de même total chez {nom} est aussi signalée : elle serait déduite deux fois."

    def avec_candidats(ids):
        return list(ids) + [x for x in candidats if x not in ids]

    if c['meme_numero'] and not s['doublon_ok']:
        if numero_requis(entete['categorie']):
            raise _Retour('doublon', "Une facture de ce fournisseur porte déjà ce numéro, pour un autre montant : s'il s'agit "
                                     "d'un autre paiement de la même facture (acompte, solde), cochez « Autre paiement de la "
                                     "même facture » ; sinon corrigez le numéro." + suite,
                          doublons=avec_candidats([d['id_depense'] for d in c['meme_numero']]),
                          libelle_case_doublon="Autre paiement de la même facture")
        raise _Retour('doublon', "Une dépense de ce fournisseur porte déjà cette référence : si ce n'est pas la même pièce "
                                 "(échéance, contrat, police), cochez « Ce n'est pas la même pièce »." + suite,
                      doublons=avec_candidats([d['id_depense'] for d in c['meme_numero']]),
                      libelle_case_doublon="Ce n'est pas la même pièce")
    if c['bloque']:
        raise _Retour('doublon', "Une dépense semble identique (même fournisseur, même montant, à 5 jours près) : cochez "
                                 "« Ce n'est pas la même dépense » pour répartir cette facture." + suite,
                      doublons=avec_candidats([d['id_depense'] for d in c['probables']]))

def _valider_piece_entete(conn, s, entete, parts):
    """Documentation retirée de la version publique."""
    piece = s['id_document_principal'] or None
    if not piece:
        return None
    from services.depense_document import valider_piece
    societe = (entete['id_societe_nommee'] or entete['id_societe_payeuse'] or parts[0]['id_societe'])
    try:
        valider_piece(conn, piece, societe, '')
    except ValueError as exc:
        _refus(message_pour_utilisateur(exc))
    return piece

_TEXTES_DE_PART = (('libelle', 'libellé'), ('sous_categorie', 'précision'), ('fournisseur', 'fournisseur'),
                   ('reference', 'référence'), ('notes', 'notes'))

def _textes_ecrits(entete, nulle):
    """Documentation retirée de la version publique."""
    return {'libelle': entete['libelle'] or entete['fournisseur'] or 'Facture répartie',
            'sous_categorie': '' if nulle else entete['sous_categorie'], 'fournisseur': entete['fournisseur'],
            'reference': entete['reference'], 'notes': entete['notes']}

def _informations_propres(vieille, part):
    """Documentation retirée de la version publique."""
    ecrits = _textes_ecrits(vieille, not part.get('rang_repartition'))
    propres = {c: part.get(c) or '' for c in ecrits if (part.get(c) or '').strip() != (ecrits[c] or '').strip()}
    for colonne in ('nature_travaux', 'id_travaux', 'sans_travail', 'id_document_principal'):
        if part.get(colonne):
            propres[colonne] = part[colonne]
    return propres

def _reprendre_les_informations(conn, vieille, entete, tout):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import sort_categorie, SORT_CASE
    from db.pieces_operations import pieces_propres
    neuves = {(p['id_societe'], p['id_bien']): p for p in tout}
    pertes = []
    for part in vieille['parts']:
        if int(part.get('archive') or 0):
            continue
        couple = (part['id_societe'], part.get('id_bien') or '')
        propres, perdues = _informations_propres(vieille, part), []
        neuve = neuves.get(couple)
        if neuve is not None:

            if propres.get('id_travaux') and (neuve['recuperable']
                                              or sort_categorie(entete['categorie']) != (SORT_CASE, '224')):
                del propres['id_travaux']
                perdues.append('travail payé')
            neuve.update(propres=propres, ancienne=part['id_depense'])
        else:
            perdues += [nom for colonne, nom in (('nature_travaux', 'nature des travaux'), ('id_travaux', 'travail payé'),
                                                 ('sans_travail', 'choix « Aucun travail »'),
                                                 ('id_document_principal', 'pièce classée')) + _TEXTES_DE_PART
                        if propres.get(colonne)]
            jointes = len(pieces_propres(conn, 'depense', part['id_depense']))
            if jointes:
                perdues.append('1 pièce jointe' if jointes == 1 else f'{jointes} pièces jointes')
        if perdues:
            pertes.append(f"{_nom_du_couple(conn, *couple)} : {', '.join(perdues)}")
    return pertes

def _demander_les_pertes(s, pertes):
    """Documentation retirée de la version publique."""
    if not pertes:
        return
    empreinte = hashlib.sha256('\n'.join(pertes).encode('utf-8')).hexdigest()[:16]
    if s['pertes_ok'] != empreinte:
        raise _Retour('pertes', "Rien n'est encore modifié. Ces informations ne seront pas reprises dans la nouvelle répartition : "
                      + ' ; '.join(pertes) + ". Pour continuer, cochez « Remplacer sans reprendre ces informations ».",
                      empreinte_pertes=empreinte)

def _inserer_part(conn, id_depense, entete, p, piece_libelle):
    """Documentation retirée de la version publique."""
    nulle = p['rang'] == 0
    v = {**_textes_ecrits(entete, nulle), 'libelle': piece_libelle, 'nature_travaux': '', 'id_travaux': None, 'sans_travail': 0,
         'id_document_principal': None, **(p.get('propres') or {})}
    conn.execute(
        "INSERT INTO depenses (id_depense, date_depense, categorie, sous_categorie, libelle, montant, id_societe, "
        "id_bien, fournisseur, reference, notes, rapproche, id_ligne_bancaire, recuperable, id_document_principal, "
        "part_teom, id_facture_repartie, poids_repartition, poids_numerique, rang_repartition, "
        "nature_travaux, id_travaux, sans_travail) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (id_depense, entete['date_paiement'],
         p.get('categorie_speciale') if nulle else entete['categorie'],
         v['sous_categorie'], v['libelle'], p['montant'], p['id_societe'], p['id_bien'],
         v['fournisseur'], v['reference'], v['notes'], p['recuperable'], v['id_document_principal'], p['part_teom'],
         entete['id_facture'], p['poids_repartition'], p['poids_numerique'], p['rang'],
         v['nature_travaux'], v['id_travaux'], v['sans_travail']))

def traiter(conn, form, ip=''):
    """Documentation retirée de la version publique."""
    s = lire_saisie(form)
    resultat = {'saisie': s, 'statut': 'refus', 'message': '', 'lignes': [], 'doublons': []}
    try:
        _traiter(conn, s, ip, resultat)
    except _Retour as r:
        resultat.update(statut=r.statut, message=r.message, **r.plus)
    return resultat

def _traiter(conn, s, ip, resultat):
    from db.plancher import date_plancher
    existante = conn.execute("SELECT 1 FROM factures_reparties WHERE id_facture = ?", (s['id_facture'],)).fetchone()
    if existante:
        raise _Retour('deja', "Déjà enregistrée.", id_facture=s['id_facture'])
    entete = _controler_entete(conn, s, date_plancher(conn))
    lignes = _controler_lignes(conn, s, entete)
    resultat['lignes'] = lignes
    pret_commun, contrat = _refus_par_nature(s, entete, lignes)
    entete.update(pret_commun=1 if pret_commun else 0, contrat_pret_commun=contrat)
    poids = _poids_des_lignes(entete, lignes)
    parts, ecarts = _calculer_parts(entete, lignes, poids)
    _controles_des_parts(entete, parts)
    nulle = _part_nulle_du_payeur(entete, parts)
    tout = parts + ([nulle] if nulle else [])
    from db.repartition import valider_parts
    refus = valider_parts(entete['montant_total'], tout, entete['id_societe_payeuse'])
    if refus:
        _refus(refus)

    for l, p in zip(lignes, parts):
        l['montant_serveur'] = p['montant']
    if entete['cle'] != 'montants':
        from helpers import euros_to_cents_ou_none
        if any(euros_to_cents_ou_none(l['echo']) != p['montant'] for l, p in zip(lignes, parts)):
            raise _Retour('recalcul', MSG_RECALCUL)

    ancienne = s['remplace']
    if ancienne:
        vieille = lire_facture(conn, ancienne)
        if vieille is None or int(vieille.get('archive') or 0):
            _refus("La facture à remplacer n'existe plus ou est déjà annulée : ouvrez-la depuis la liste.")
        refus = refus_annulation(conn, ancienne)
        if refus:
            _refus(refus)

        _demander_les_pertes(s, _reprendre_les_informations(conn, vieille, entete, tout))

    candidats = doublons_probables(conn, entete['id_societe_payeuse'], entete['montant_total'], entete['date_paiement'])
    _controle_doublons_d1(conn, s, entete, ancienne, candidats)

    if candidats and not s['doublon_ok']:
        nom = entete['societes'][entete['id_societe_payeuse']]['nom_societe']
        raise _Retour('doublon', f"Ce n'est pas la même dépense : sinon elle serait déduite deux fois chez {nom}.",
                      doublons=candidats)
    piece = _valider_piece_entete(conn, s, entete, tout)

    entete['doublons_ecartes'] = ','.join(candidats) if candidats else ''
    entete['id_facture_remplacee'] = ancienne or None
    if ancienne:
        ok, msg = annuler(conn, ancienne, ip, motif_remplacement=entete['id_facture'])
        if not ok:
            _refus(msg)
    conn.execute(
        "INSERT INTO factures_reparties (id_facture, date_facture, date_paiement, fournisseur, reference, libelle, notes, "
        "categorie, sous_categorie, montant_total, id_societe_payeuse, payeur_libelle, id_societe_nommee, nommee_libelle, "
        "cle, pret_commun, contrat_pret_commun, id_document_principal, id_facture_remplacee, doublons_ecartes) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (entete['id_facture'], entete['date_facture'], entete['date_paiement'], entete['fournisseur'],
         entete['reference'], entete['libelle'], entete['notes'], entete['categorie'], entete['sous_categorie'],
         entete['montant_total'], entete['id_societe_payeuse'], entete['payeur_libelle'], entete['id_societe_nommee'],
         entete['nommee_libelle'], entete['cle'], entete['pret_commun'], entete['contrat_pret_commun'], piece,
         entete['id_facture_remplacee'], entete['doublons_ecartes']))
    from db.pieces_operations import reporter_pieces
    libelle = _textes_ecrits(entete, False)['libelle']
    ecrites = []
    for p in tout:
        p['id_depense'] = _nouvel_id_depense()
        _inserer_part(conn, p['id_depense'], entete, p, libelle)
        if p.get('ancienne'):
            reporter_pieces(conn, p['ancienne'], p['id_depense'])
        ecrites.append({**p, 'rang_repartition': p['rang'], 'archive': 0, 'categorie': p.get('categorie_speciale') or entete['categorie']})
    conn.execute("UPDATE factures_reparties SET scellee = 1 WHERE id_facture = ?", (entete['id_facture'],))
    _journal(conn, 'REPARTIR', entete['id_facture'], entete['id_societe_payeuse'] or entete['id_societe_nommee'],
             f"Facture répartie en {len(parts)} part(s)", '', _json_facture(entete, ecrites, ecarts), ip)
    resultat.update(statut='ecrit', id_facture=entete['id_facture'], message="Facture répartie.")

def formulaire_depuis(conn, id_facture):
    """Documentation retirée de la version publique."""
    f = lire_facture(conn, id_facture)
    if f is None or int(f.get('archive') or 0):
        return None
    valeurs = {c: '' for c in CHAMPS_ENTETE}
    valeurs.update(
        id_facture=nouvel_id_facture(), remplace=id_facture, date_facture=f['date_facture'], date_paiement=f['date_paiement'],
        fournisseur=f['fournisseur'] or '', reference=f['reference'] or '', libelle=f['libelle'] or '',
        notes=f['notes'] or '', categorie=f['categorie'], sous_categorie=f['sous_categorie'] or '',
        montant_total=_centimes_vers_saisie(f['montant_total']), cle=f['cle'],
        payeuse=f['id_societe_payeuse'] or CHOIX_PERSONNE, payeur_libelle=f['payeur_libelle'] or '',
        nommee=f['id_societe_nommee'] or CHOIX_PERSONNE, nommee_libelle=f['nommee_libelle'] or '',
        contrat_pret_commun=f['contrat_pret_commun'] or '', id_document_principal=f['id_document_principal'] or '')

    from db.doublons_depenses import numero_requis
    sans_numero = not (valeurs['reference'] or '').strip() and numero_requis(valeurs['categorie'])
    s = {**valeurs, 'pret_commun': bool(f['pret_commun']), 'doublon_ok': False, 'sans_numero': sans_numero, 'pertes_ok': '',
         'lignes': []}
    rangs = [p for p in f['parts'] if not int(p.get('archive') or 0) and (p.get('rang_repartition') or 0) >= 1]
    for p in sorted(rangs, key=lambda x: x['rang_repartition']):
        n = len(s['lignes']) + 1
        if f['cle'] == 'montants':
            valeur = _centimes_vers_saisie(p['montant'])
        elif f['cle'] == 'pourcentages':
            valeur = _pourcent_texte(Fraction(p['poids_numerique']))
        else:
            valeur = ''
        s['lignes'].append({'n': n, 'ligne': f"{p['id_societe']}|{p['id_bien']}", 'valeur': valeur,
                            'recuperable': bool(p.get('recuperable')),
                            'part_teom': _centimes_vers_saisie(p['part_teom']) if p.get('part_teom') is not None else '',
                            'echo': _centimes_vers_saisie(p['montant'])})
    while len(s['lignes']) < N_LIGNES:
        s['lignes'].append({'n': len(s['lignes']) + 1, 'ligne': '', 'valeur': '', 'recuperable': False,
                            'part_teom': '', 'echo': ''})
    return s

def saisie_vide():
    s = {c: '' for c in CHAMPS_ENTETE}
    s.update(id_facture=nouvel_id_facture(), pret_commun=False, doublon_ok=False, sans_numero=False, pertes_ok='', cle='montants',
             lignes=[{'n': i, 'ligne': '', 'valeur': '', 'recuperable': False, 'part_teom': '', 'echo': ''}
                     for i in range(1, N_LIGNES + 1)])
    return s

def decorer_lignes(conn, s, resultat=None):
    """Documentation retirée de la version publique."""
    annee = (s.get('date_paiement') or '')[:4]
    montants = {}
    if resultat:
        montants = {l['n']: l.get('montant_serveur') for l in (resultat.get('lignes') or [])}
    for l in s['lignes']:
        l['mention_pret'], l['montant_serveur'] = None, montants.get(l['n'])
        if l['ligne'] and '|' in l['ligne'] and annee.isdigit():
            societe, _sep, bien = l['ligne'].partition('|')
            l['mention_pret'] = _mention_pret_gratuit(conn, societe, bien, annee)
    return s

def refus_geste_part(dep, saisie=None, geste='modifier'):
    """Documentation retirée de la version publique."""
    id_facture = (dep or {}).get('id_facture_repartie')
    if not id_facture:
        return None
    from db.core import get_db_context
    with get_db_context() as conn:
        n = conn.execute(
            "SELECT COUNT(*) FROM depenses WHERE id_facture_repartie = ? AND COALESCE(archive, 0) = 0 "
            "AND COALESCE(rang_repartition, 0) >= 1", (id_facture,)).fetchone()[0]
    rang = dep.get('rang_repartition') or 0
    nom = f"la part {rang}/{n}" if rang else "la part sans montant du payeur"
    if geste == 'modifier':
        from helpers import euros_to_cents_ou_none
        saisie = saisie or {}
        differe = False
        if 'montant' in saisie:
            differe = euros_to_cents_ou_none(saisie['montant']) != int(dep.get('montant') or 0)
        for champ in ('id_societe', 'id_bien', 'date_depense', 'categorie'):
            if champ in saisie and (saisie[champ] or '').strip() != (dep.get(champ) or '').strip():
                differe = True
        if not differe:
            return None
        return f"Cette dépense est {nom} de la facture {id_facture} : modifiez la répartition."
    return f"Cette dépense est {nom} de la facture {id_facture} : " + (
        "annulez la répartition." if geste == 'supprimer' else "modifiez la répartition.")

def controler(conn):
    """Documentation retirée de la version publique."""
    anomalies = []

    def noter(code, id_facture, texte, societes=(), id_depense=''):
        anomalies.append({'code': code, 'id_facture': id_facture, 'texte': texte, 'societes': sorted(set(societes)),
                          'id_depense': id_depense})

    k6_par_facture = {}
    for d in doublons_k6(conn):
        k6_par_facture.setdefault(d['id_facture'], []).append(d)
    for f in conn.execute("SELECT * FROM factures_reparties").fetchall():
        f = dict(f)
        parts = [dict(r) for r in conn.execute("SELECT * FROM depenses WHERE id_facture_repartie = ?",
                                               (f['id_facture'],))]
        actives = [p for p in parts if not int(p.get('archive') or 0)]
        societes = {p['id_societe'] for p in parts} | {f.get('id_societe_payeuse') or ''}
        societes.discard('')
        facture_active = not int(f['archive'] or 0)
        if facture_active and int(f['scellee']) and sum(p['montant'] for p in actives) != f['montant_total']:
            noter('K1', f['id_facture'], "La somme des parts n'est pas égale au montant de la facture.", societes)
        if facture_active and not int(f['scellee']):
            noter('K2', f['id_facture'], "Facture non scellée (brouillon resté en base) : ses parts ne sont pas complètes.",
                  societes)
        if (not facture_active and actives) or (facture_active and len(actives) != len(parts)):
            noter('K3', f['id_facture'], "Part active d'une facture annulée, ou part annulée d'une facture active.", societes)
        for p in actives:
            if p['montant'] > 0 and not (p.get('id_bien') or '').strip():
                noter('K4', f['id_facture'], "Une part de montant positif n'a pas de bien.", [p['id_societe']])
            if (p.get('id_ligne_bancaire') or '').strip() and p['id_societe'] != f.get('id_societe_payeuse'):
                noter('K5', f['id_facture'],
                      "Une part d'une société qui n'a pas payé est rapprochée d'une ligne bancaire : à vérifier "
                      "(annulez la répartition pour libérer la ligne).", [p['id_societe']])
        for d in k6_par_facture.get(f['id_facture'], []):
            if not d['levee']:
                noter('K6', f['id_facture'], texte_k6(d['id_depense']), [f['id_societe_payeuse']], d['id_depense'])
    presents = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
    for nom in NOMS_DECLENCHEURS:
        if nom not in presents:
            noter('K7', '', f"Garde de la base absente : {nom}.")
    return anomalies

def alertes_preparation(id_societe, annee, bornes=None):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    alertes = []
    try:
        with get_db_context() as conn:

            a_confirmer = parts_a_verifier(conn, id_societe, annee)['a_confirmer']
            if a_confirmer:
                alertes.append(f"{len(a_confirmer)} part(s) de factures réparties payée(s) par une autre entité "
                               f"({_euros(sum(p['montant'] for p in a_confirmer))}) : "
                               "déduction à confirmer (remboursement ou mandat).")
            for a in controler(conn):
                if a['code'] not in ('K6', 'K7') and id_societe in a['societes']:
                    alertes.append(f"Facture répartie {a['id_facture']} : {a['texte']}")

            for d in doublons_k6(conn, id_societe, annee, bornes=bornes):
                if not d['levee']:
                    alertes.append(f"Facture répartie {d['id_facture']} : {texte_k6(d['id_depense'])}")
    except Exception:
        logging.exception("Alertes des factures réparties non calculées (société %s)", id_societe)
    return alertes

def parts_a_verifier(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    resultat = {'a_confirmer': [], 'brouillons': []}
    soc = conn.execute("SELECT COALESCE(regime_fiscal, '') FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
    est_ir = bool(soc) and _soc_ir(soc[0])
    for r in conn.execute(
            "SELECT d.id_depense, d.id_facture_repartie, d.id_bien, d.montant, f.scellee, f.id_societe_payeuse "
            "FROM depenses d JOIN factures_reparties f ON f.id_facture = d.id_facture_repartie "
            "WHERE d.id_societe = ? AND COALESCE(d.archive, 0) = 0 AND COALESCE(f.archive, 0) = 0 AND d.montant > 0 "
            "AND substr(COALESCE(d.date_depense, ''), 1, 4) = ? ORDER BY d.date_depense, d.id_depense",
            (id_societe, f"{int(annee):04d}")).fetchall():
        part = {'id_depense': r['id_depense'], 'id_facture': r['id_facture_repartie'], 'id_bien': r['id_bien'] or '',
                'montant': int(r['montant'])}
        if est_ir and (not r['id_societe_payeuse'] or r['id_societe_payeuse'] != id_societe):
            resultat['a_confirmer'].append(part)
        if not int(r['scellee'] or 0):
            resultat['brouillons'].append(part)
    return resultat

def texte_k6(id_depense):
    """Documentation retirée de la version publique."""
    return (f"La dépense {id_depense} a le même montant que cette facture, payée par la même société : "
            "elle serait déduite deux fois si c'est la même.")

PREFIXE_K6_DISTINCT = 'k6_distinct:'
MARQUE_K6_ANNULEE = 'annulee'

MENTION_K6_DISTINCTES = "Déclarées distinctes le {date}"
LIBELLE_K6_ANNULER = "Annuler"
LIBELLE_K6_DECLARER = "Ce sont deux dépenses distinctes"
MSG_K6_INCONNU = "Ce signalement n'existe plus : rechargez la page."
MSG_K6_CLOS = "Exercice clos : ce signalement ne se modifie plus ici ; une erreur se corrige par une déclaration rectificative."
MSG_K6_ECHEC = "L'enregistrement a échoué : rien n'a été modifié. Vous pouvez réessayer."
MSG_K6_RIEN_A_ANNULER = "Ces deux dépenses ne sont pas déclarées distinctes : rien à annuler."
MSG_K6_DECLAREES = "Les deux dépenses sont déclarées distinctes."
MSG_K6_ANNULEE = "Le signalement est de nouveau actif."

def _cle_levee_k6(id_facture, id_depense):
    return f"{PREFIXE_K6_DISTINCT}{id_facture}:{id_depense}"

def _lire_levee_k6(id_facture, id_depense, montant_facture, montant_depense):
    """Documentation retirée de la version publique."""
    from db.operations import get_parametre
    valeur = (get_parametre(_cle_levee_k6(id_facture, id_depense), '') or '').strip()
    morceaux = valeur.split('|')
    if len(morceaux) != 3 or morceaux[0] == MARQUE_K6_ANNULEE:
        return None
    try:
        enregistres = (int(morceaux[1]), int(morceaux[2]))
    except ValueError:
        return None
    jour = morceaux[0]
    strict = len(jour) == 10 and jour[4] == '-' and jour[7] == '-' and _iso_valide(jour)
    return jour if strict and enregistres == (int(montant_facture), int(montant_depense)) else None

def _ecrire_levee_k6(conn, id_facture, id_depense, montant_facture, montant_depense, jour, annulee=False):
    """Documentation retirée de la version publique."""
    valeur = f"{jour}|{int(montant_facture)}|{int(montant_depense)}"
    conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, '')",
                 (_cle_levee_k6(id_facture, id_depense), f"{MARQUE_K6_ANNULEE}|{valeur}" if annulee else valeur))

def doublons_k6(conn, id_societe=None, annee=None, bornes=None):
    """Documentation retirée de la version publique."""
    requete = ("SELECT * FROM factures_reparties WHERE COALESCE(archive, 0) = 0 AND COALESCE(id_societe_payeuse, '') <> ''")
    parametres = ()
    if id_societe:
        requete += " AND id_societe_payeuse = ?"
        parametres = (id_societe,)
    resultat = []
    for f in conn.execute(requete + " ORDER BY id_facture", parametres).fetchall():
        f = dict(f)
        ecartes = {x for x in (f.get('doublons_ecartes') or '').split(',') if x}
        for id_dep in doublons_probables(conn, f['id_societe_payeuse'], f['montant_total'], f['date_paiement']):
            if id_dep in ecartes:
                continue
            dep = conn.execute("SELECT id_bien, date_depense, montant FROM depenses WHERE id_depense = ?", (id_dep,)).fetchone()
            if bornes is not None:
                dates = [(jour or '')[:10] for jour in (f['date_paiement'], dep['date_depense'])]
                if not any(d and str(bornes[0]) <= d <= str(bornes[1]) for d in dates):
                    continue
            elif annee is not None and f"{int(annee):04d}" not in ((f['date_paiement'] or '')[:4], (dep['date_depense'] or '')[:4]):
                continue
            resultat.append({
                'id_facture': f['id_facture'], 'id_depense': id_dep, 'id_societe': f['id_societe_payeuse'],
                'id_bien': (dep['id_bien'] or '') if dep else '', 'date_facture': f['date_paiement'],
                'date_depense': (dep['date_depense'] or '') if dep else '', 'montant_facture': int(f['montant_total']),
                'montant_depense': int(dep['montant']) if dep else 0,
                'levee': _lire_levee_k6(f['id_facture'], id_dep, f['montant_total'], dep['montant'] if dep else 0)})
    return resultat

def geste_distinctes(id_facture, id_depense, annuler=False, aujourdhui=None, ip=''):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    from db.garde_exercice_clos import exercice_clos_contient
    with get_db_context() as conn:
        paire = next((d for d in doublons_k6(conn) if d['id_facture'] == id_facture and d['id_depense'] == id_depense), None)
        clos = bool(paire) and any(jour and exercice_clos_contient(conn, paire['id_societe'], jour)
                                   for jour in (paire['date_facture'], paire['date_depense']))
    if paire is None:
        return False, MSG_K6_INCONNU
    if clos:
        return False, MSG_K6_CLOS
    if annuler and not paire['levee']:
        return False, MSG_K6_RIEN_A_ANNULER
    if aujourdhui is None:
        from db import revision_irl
        aujourdhui = revision_irl.aujourdhui()
    jour = aujourdhui.isoformat()
    if annuler:
        jour = paire['levee']
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        _ecrire_levee_k6(conn, id_facture, id_depense, paire['montant_facture'], paire['montant_depense'], jour, annulee=annuler)
        _journal(conn, 'ANNULER_DISTINCTES' if annuler else 'DECLARER_DISTINCTES', id_facture, paire['id_societe'],
                 f"Doublon probable {id_facture} / {id_depense} : " + ("signalement rétabli" if annuler else "déclarées distinctes"),
                 '', json.dumps({'depense': id_depense, 'jour': jour, 'montant_facture': paire['montant_facture'],
                                 'montant_depense': paire['montant_depense']}, ensure_ascii=False), ip)
    return True, MSG_K6_ANNULEE if annuler else MSG_K6_DECLAREES
