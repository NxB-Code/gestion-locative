"""Documentation retirée de la version publique."""
import csv
import json
import logging
import re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlencode

ID_MIGRATION = '20261116_ech2b_das2_depots'

REPERTOIRE_TABLES = Path(__file__).resolve().parent / 'echeances_tables'
FICHIER_ANNEES = 'das2_annees.csv'
FICHIER_MENTIONS = 'das2_mentions.csv'
COLONNES_ANNEES = ('annee', 'seuil_centimes', 'seuil_degre', 'echeance_r066', 'decalage_d013_mois', 'source')
COLONNES_MENTIONS = ('entite', 'annee', 'mention', 'source')
DEGRES_SEUIL = ('certain',)

CATEGORIE_HONORAIRES = 'Honoraires (comptable / avocat)'
CATEGORIE_FRAIS_GESTION = 'Frais de gestion'
CATEGORIE_COPROPRIETE = 'Charges de copropriété'
MOTS_HONORAIRES = ('honorair', 'avocat', 'architect')
MOTS_SYNDIC = ('syndic', 'copropri')

LONGUEUR_MINI_CLE_SYNDIC = 4

NB_ANNEES_ALERTEES = 2

ETATS_TRACE = ('deposee', 'sans_objet')
SEVERITE_AVERTISSEMENT = 'avertissement'
SEVERITE_INFO = 'info'

MOTIF_INTERDIT = re.compile(r'non\s+d[ée]pos[ée]e?s?', re.IGNORECASE)

LIBELLES_ETAT = {
    'au_dela': 'Au-delà du seuil',
    'a_verifier': 'À vérifier : au-delà si les variantes comptent',
    'sous': 'Sous le seuil',
}
LIBELLE_A_RENSEIGNER = 'À vérifier : bénéficiaire à renseigner'
MOTIF_MONTANT_ILLISIBLE = "Montant illisible : à corriger sur la dépense."
GESTE_LIGNE_ILLISIBLE = "Corrigez la date ou le montant de la dépense."
LIBELLE_PROCHES = 'À vérifier : orthographes proches au-delà du seuil ensemble'
VISEE_PERSONNE_MORALE = 'Visée : toute personne morale (CGI art. 240, 2).'
VISEE_NOM_PROPRE = 'Visée par R-066 ; loueur en nom propre : obligation à confirmer (BOFiP § 70).'

_MOTIF_DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
_MOTIF_DATE_FR = re.compile(r'([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})')
_MOTIF_ENTIER = re.compile(r'[0-9]+')
_MOTIF_ANNEE = re.compile(r'[0-9]{4}')

DDL_TABLE = """CREATE TABLE IF NOT EXISTS das2_depots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe      TEXT NOT NULL REFERENCES societes(id_societe),
    annee           INTEGER NOT NULL CHECK (typeof(annee) = 'integer' AND annee BETWEEN 1000 AND 9999),
    etat            TEXT NOT NULL CHECK (etat IN ('deposee', 'sans_objet')),
    date_depot      TEXT DEFAULT NULL,
    note            TEXT NOT NULL DEFAULT '',
    retenu_note     INTEGER NOT NULL CHECK (typeof(retenu_note) = 'integer' AND retenu_note >= 0),
    variantes_note  INTEGER NOT NULL CHECK (typeof(variantes_note) = 'integer' AND variantes_note >= 0),
    nb_au_dela_note INTEGER NOT NULL CHECK (typeof(nb_au_dela_note) = 'integer' AND nb_au_dela_note >= 0),
    archive         INTEGER NOT NULL DEFAULT 0 CHECK (typeof(archive) = 'integer' AND archive IN (0, 1)),
    date_archive    TEXT NOT NULL DEFAULT '',
    cree_le         TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK ((etat = 'deposee' AND typeof(date_depot) = 'text' AND length(date_depot) = 10
            AND date_depot GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND date(date_depot) IS date_depot
            AND date_depot > printf('%04d-12-31', annee))
        OR (etat = 'sans_objet' AND date_depot IS NULL AND length(trim(note)) > 0))
)"""

NOM_INDEX_UNICITE = 'idx_das2_depots_unique'
DDL_INDEX_UNICITE = ("CREATE UNIQUE INDEX IF NOT EXISTS idx_das2_depots_unique ON das2_depots (id_societe, annee) "
                     "WHERE archive = 0")

NOM_DECLENCHEUR_EFFACEMENT = 'trg_das2_depots_sans_effacement'
DDL_DECLENCHEUR_EFFACEMENT = """CREATE TRIGGER IF NOT EXISTS trg_das2_depots_sans_effacement
BEFORE DELETE ON das2_depots
BEGIN
    SELECT RAISE(ABORT, 'DAS2 : une trace ne s efface pas, elle s archive');
END"""

NOM_DECLENCHEUR_IMMUABLE = 'trg_das2_depots_immuable'

DDL_DECLENCHEUR_IMMUABLE = """CREATE TRIGGER IF NOT EXISTS trg_das2_depots_immuable
BEFORE UPDATE ON das2_depots
FOR EACH ROW WHEN NEW.id IS NOT OLD.id OR NEW.id_societe IS NOT OLD.id_societe OR NEW.annee IS NOT OLD.annee
    OR NEW.etat IS NOT OLD.etat OR NEW.date_depot IS NOT OLD.date_depot OR NEW.note IS NOT OLD.note
    OR NEW.retenu_note IS NOT OLD.retenu_note OR NEW.variantes_note IS NOT OLD.variantes_note
    OR NEW.nb_au_dela_note IS NOT OLD.nb_au_dela_note OR NEW.cree_le IS NOT OLD.cree_le OR OLD.archive = 1
    OR (NEW.archive IS 0 AND NEW.date_archive IS NOT OLD.date_archive)
    OR (NEW.archive IS 1 AND (NEW.date_archive IS NULL OR trim(NEW.date_archive) = ''))
BEGIN
    SELECT RAISE(ABORT, 'DAS2 : une trace est figee ; archivez-la puis notez-en une autre');
END"""

NOM_DECLENCHEUR_COLLISION = 'trg_das2_depots_collision'

DDL_DECLENCHEUR_COLLISION = """CREATE TRIGGER IF NOT EXISTS trg_das2_depots_collision
BEFORE INSERT ON das2_depots
FOR EACH ROW WHEN (COALESCE(NEW.archive, 0) = 0 AND EXISTS (SELECT 1 FROM das2_depots WHERE archive = 0
        AND id_societe IS NEW.id_societe AND annee IS NEW.annee))
    OR (NEW.id IS NOT NULL AND EXISTS (SELECT 1 FROM das2_depots WHERE id = NEW.id))
BEGIN
    SELECT RAISE(ABORT, 'DAS2 : une trace ne se remplace pas ; archivez l ancienne puis notez-en une autre');
END"""

def migrer_ech2b_das2_depots(conn):
    """Documentation retirée de la version publique."""
    conn.execute(DDL_TABLE)
    conn.execute(DDL_INDEX_UNICITE)
    conn.execute(DDL_DECLENCHEUR_EFFACEMENT)
    conn.execute(DDL_DECLENCHEUR_IMMUABLE)
    conn.execute(DDL_DECLENCHEUR_COLLISION)

class TableDas2Invalide(ValueError):
    """Documentation retirée de la version publique."""

class RefusDas2(ValueError):
    """Documentation retirée de la version publique."""

def _repertoire(repertoire):
    """Documentation retirée de la version publique."""
    return Path(repertoire or REPERTOIRE_TABLES)

def _lignes_sql(conn, requete, params=()):
    """Documentation retirée de la version publique."""
    curseur = conn.execute(requete, params)
    noms = [c[0] for c in curseur.description]
    return [dict(zip(noms, tuple(r))) for r in curseur.fetchall()]

def _date_lue(texte):
    """Documentation retirée de la version publique."""
    if not isinstance(texte, str) or not _MOTIF_DATE.fullmatch(texte):
        return None
    try:
        return date.fromisoformat(texte)
    except ValueError:
        return None

def _date_iso(valeur):
    """Documentation retirée de la version publique."""
    if isinstance(valeur, datetime):
        return valeur.date().isoformat()
    if isinstance(valeur, date):
        return valeur.isoformat()
    lue = _date_lue(str(valeur or '').strip())
    if lue is None:
        raise ValueError(f"date illisible : {valeur!r}")
    return lue.isoformat()

def _fr(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"

def _horodatage(maintenant=None):
    """Documentation retirée de la version publique."""
    if maintenant is None:
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(maintenant, datetime):
        return maintenant.strftime('%Y-%m-%d %H:%M:%S')
    return str(maintenant)

def _societes_actives(conn):
    return _lignes_sql(conn, "SELECT * FROM societes WHERE (archive = 0 OR archive IS NULL) ORDER BY nom_societe")

def _cle_referentiel(id_societe, conn=None):
    """Documentation retirée de la version publique."""
    from db.rattachement_referentiel import cle_de_la_societe
    return cle_de_la_societe(id_societe, conn)

def _refus_table(fichier, numero, message):
    raise TableDas2Invalide(f"{fichier}, ligne {numero} : {message}")

def _lire_csv(chemin, colonnes):
    """Documentation retirée de la version publique."""
    nom = chemin.name
    try:
        with chemin.open(encoding='utf-8', newline='') as f:
            lignes = list(csv.reader(f, delimiter=';'))
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        logging.warning("Table versionnée illisible (%s) : %s", nom, exc, exc_info=exc)
        raise TableDas2Invalide(f"{nom}, ligne 1 : fichier illisible (le détail est dans le journal)") from exc
    if not lignes or tuple(lignes[0]) != tuple(colonnes):
        _refus_table(nom, 1, "en-tête différent des colonnes attendues")
    sortie = []
    for numero, valeurs in enumerate(lignes[1:], start=2):
        if len(valeurs) != len(colonnes):
            _refus_table(nom, numero, f"{len(colonnes)} colonnes attendues, {len(valeurs)} trouvées")
        sortie.append((numero, dict(zip(colonnes, valeurs))))
    return sortie

def charger_annees(repertoire=None):
    """Documentation retirée de la version publique."""
    chemin = _repertoire(repertoire) / FICHIER_ANNEES
    if not chemin.is_file():
        return {}
    nom = chemin.name
    annees = {}
    for numero, c in _lire_csv(chemin, COLONNES_ANNEES):
        if not _MOTIF_ANNEE.fullmatch(c['annee']):
            _refus_table(nom, numero, f"année illisible : {c['annee']!r}")
        annee = int(c['annee'])
        if annee in annees:
            _refus_table(nom, numero, f"année en double : {annee}")
        if not _MOTIF_ENTIER.fullmatch(c['seuil_centimes']) or int(c['seuil_centimes']) <= 0:
            _refus_table(nom, numero, f"seuil_centimes illisible (entier positif, en centimes) : {c['seuil_centimes']!r}")
        if c['seuil_degre'] not in DEGRES_SEUIL:
            _refus_table(nom, numero, f"seuil_degre refusé (un seuil incertain ne fonde pas une alerte) : {c['seuil_degre']!r}")
        echeance = _date_lue(c['echeance_r066'])
        if echeance is None:
            _refus_table(nom, numero, f"echeance_r066 illisible (AAAA-MM-JJ attendu) : {c['echeance_r066']!r}")
        if echeance.year != annee + 1:
            _refus_table(nom, numero, "echeance_r066 n'est pas dans l'année qui suit les sommes versées")
        decalage = None
        if c['decalage_d013_mois'] != '':
            if not _MOTIF_ENTIER.fullmatch(c['decalage_d013_mois']) or not 1 <= int(c['decalage_d013_mois']) <= 12:
                _refus_table(nom, numero, f"decalage_d013_mois illisible (1 à 12) : {c['decalage_d013_mois']!r}")
            decalage = int(c['decalage_d013_mois'])
        if not c['source'].strip() or 'R-066' not in c['source']:
            _refus_table(nom, numero, "source vide ou sans la référence R-066")
        annees[annee] = {'seuil_centimes': int(c['seuil_centimes']), 'seuil_degre': c['seuil_degre'],
                         'echeance_r066': echeance.isoformat(), 'decalage_d013_mois': decalage, 'source': c['source']}
    return annees

def seuil_de(annee, annees):
    """Documentation retirée de la version publique."""
    ligne = annees.get(int(annee))
    return None if ligne is None else ligne['seuil_centimes']

def charger_mentions(repertoire=None):
    """Documentation retirée de la version publique."""
    from db.echeances import ENTITES_REFERENTIEL
    chemin = _repertoire(repertoire) / FICHIER_MENTIONS
    if not chemin.is_file():
        return []
    nom = chemin.name
    cles = {e[0] for e in ENTITES_REFERENTIEL}
    sortie, vus = [], set()
    for numero, c in _lire_csv(chemin, COLONNES_MENTIONS):
        if c['entite'] not in cles:
            _refus_table(nom, numero, f"entité inconnue : {c['entite']!r}")
        if not _MOTIF_ANNEE.fullmatch(c['annee']):
            _refus_table(nom, numero, f"année illisible : {c['annee']!r}")
        if not c['mention'].strip() or not c['source'].strip():
            _refus_table(nom, numero, "mention et source sont obligatoires")
        cle = (c['entite'], int(c['annee']))
        if cle in vus:
            _refus_table(nom, numero, "mention en double (entité, année)")
        vus.add(cle)
        if MOTIF_INTERDIT.search(c['mention']) or MOTIF_INTERDIT.search(c['source']):
            _refus_table(nom, numero, "la mention porte une suite de mots interdite")
        sortie.append({'entite': c['entite'], 'annee': int(c['annee']), 'mention': c['mention'], 'source': c['source']})
    return sortie

def _nature(categorie, sous_categorie, libelle, fournisseur):
    """Documentation retirée de la version publique."""
    from db.doublons_depenses import normaliser_fournisseur
    from db.fiscal._commun import CATEGORIE_AVANCE_COMPTE_AUTRUI
    cat = (categorie or '').strip()
    if cat == CATEGORIE_AVANCE_COMPTE_AUTRUI:
        return None
    if cat == CATEGORIE_HONORAIRES:
        return 'honoraires'
    if cat == CATEGORIE_FRAIS_GESTION:
        return 'gestion'
    mots = normaliser_fournisseur(f"{categorie or ''} {sous_categorie or ''} {libelle or ''} {fournisseur or ''}")
    if any(m in mots for m in MOTS_HONORAIRES):
        return 'mot_cle'
    return None

def classer(depense, cles_syndics):
    """Documentation retirée de la version publique."""
    from db.doublons_depenses import normaliser_fournisseur
    if str(depense.get('id_facture_repartie') or '').strip():
        return None
    nature = _nature(depense.get('categorie'), depense.get('sous_categorie'), depense.get('libelle'),
                     depense.get('fournisseur'))
    if nature is None:
        return None
    cle_f = normaliser_fournisseur(str(depense.get('fournisseur') or ''))
    cle_l = normaliser_fournisseur(str(depense.get('libelle') or ''))
    rapprochee = str(depense.get('rapproche') or '').strip() == '1' and bool(str(depense.get('id_ligne_bancaire') or '').strip())

    def rendre(statut, motif=''):
        return {'statut': statut, 'motif': motif, 'nature': nature, 'rapprochee': rapprochee}

    montant = depense.get('montant')
    if depense.get('type_montant') != 'integer' or not isinstance(montant, int):
        return rendre('non_comptee', MOTIF_MONTANT_ILLISIBLE)
    if montant <= 0:
        return rendre('non_comptee', "Montant nul ou négatif (avoir ?) : non compté, à vérifier.")
    if any(k and k in cle_f for k in cles_syndics) or any(m in cle_f or m in cle_l for m in MOTS_SYNDIC):
        return rendre('variante', "Fournisseur ou libellé proche du syndic : si le syndic l'a payé, c'est lui qui le "
                                  "déclare (R-066) ; à vérifier.")
    if nature == 'gestion':
        return rendre('variante', "Frais de gestion : commissions d'agence, en principe à déclarer (BOFiP § 180) ; "
                                  "à vérifier.")
    if nature == 'mot_cle':
        return rendre('variante', f"Catégorie « {(depense.get('categorie') or '').strip()} » : honoraires ? À vérifier.")
    if (depense.get('facture_au_nom') or '') == 'tiers':
        return rendre('variante', "Facture au nom d'un tiers payée par l'entité : à vérifier.")
    if (depense.get('paye_par') or '') in ('associe', 'tiers'):
        payeur = (str(depense.get('payeur_libelle') or '').strip() or str(depense.get('id_associe_payeur') or '').strip()
                  or 'un associé')
        return rendre('variante', f"Payée hors banque par {payeur} : qui a versé ? À vérifier.")
    return rendre('retenue')

def _famille_is(regime):
    """Documentation retirée de la version publique."""
    r = (regime or '').strip().upper()
    return r == 'IS' or r.endswith('-IS')

def echeance_das2(conn, societe, cle, annee, annees, repertoire=None, motif=None):
    """Documentation retirée de la version publique."""
    from db.echeances import charger_table, texte_motif
    annee = int(annee)
    table = charger_table(annee, repertoire)
    if table is None:
        return {'texte': f"Calendrier de {annee} non établi : échéance non affichée.", 'dates': {}}
    if cle is None:

        return {'texte': f"Échéance non établie : {texte_motif(conn, societe['id_societe'], motif)}.", 'dates': {}}
    if not any(c['formulaire'] == 'DAS2' and c['entite'] == cle for c in table):
        return {'texte': "Échéance absente du calendrier du référentiel.", 'dates': {}}
    parametres = annees.get(annee)
    if parametres is None:
        return {'texte': f"Paramètres DAS2 de {annee} non établis.", 'dates': {}}
    from db.fiscal.exercice import bornes_exercice
    from db.fiscal_preparation import regime_effectif
    from db.garde_exercice_clos import _ajouter_mois, est_jour_ouvre
    r066 = date.fromisoformat(parametres['echeance_r066'])
    principe = f"principe légal : janvier {annee + 1} (CGI art. 240) (A-094)."
    if _famille_is(regime_effectif(societe)):
        bornes = bornes_exercice(conn, societe['id_societe'], annee + 1)

        if not bornes['civil'] or bornes['point']:
            if bornes['point']:
                n = parametres['decalage_d013_mois']
                delai = f"{n} mois" if n is not None else "le délai"
                texte = (f"À confirmer : {delai} après la clôture selon le BOFiP § 400 (date de clôture à confirmer) ; "
                         + principe)
                return {'texte': texte, 'dates': {'r066': r066.isoformat(), 'bofip': None}}
            decalage = parametres['decalage_d013_mois']
            if decalage is None:
                return {'texte': "À confirmer : le délai après la clôture (BOFiP § 400) n'est pas établi dans la table ; "
                                     + principe, 'dates': {'r066': r066.isoformat(), 'bofip': None}}
            fin = date.fromisoformat(bornes['fin'])
            bofip = _ajouter_mois(fin, decalage)
            texte = (f"À confirmer : {_fr(bofip.isoformat())} selon le BOFiP ({decalage} mois après la clôture du "
                     f"{_fr(fin.isoformat())}, BOI-BIC-DECLA-30-70-20 § 400) ; " + principe)
            return {'texte': texte, 'dates': {'r066': r066.isoformat(), 'bofip': bofip.isoformat()}}
    report = '' if est_jour_ouvre(r066) else ' (jour non ouvré : report non établi)'
    texte = (f"À confirmer : {_fr(r066.isoformat())} selon R-066{report} ; dépôt admis avec la déclaration de résultats "
             "selon le BOFiP § 400 (A-094).")
    return {'texte': texte, 'dates': {'r066': r066.isoformat(), 'bofip': None}}

_REQUETE_DEPENSES = (
    "SELECT id_depense, date_depense, categorie, sous_categorie, libelle, montant, typeof(montant) AS type_montant, "
    "id_societe, fournisseur, rapproche, id_ligne_bancaire, paye_par, id_associe_payeur, payeur_libelle, facture_au_nom, "
    "id_facture_repartie FROM depenses WHERE COALESCE(archive, 0) = 0 AND TRIM(COALESCE(categorie, '')) <> ?")

def _ligne(id_depense, id_facture, date_texte, libelle, montant, statut, motif, rapprochee=False):
    return {'id_depense': id_depense, 'id_facture': id_facture, 'date': date_texte or '', 'libelle': libelle or '',
            'montant': montant, 'statut': statut, 'motif': motif, 'rapprochee': rapprochee}

def _etat(retenu, variantes, seuil):
    """Documentation retirée de la version publique."""
    if seuil is None:
        return 'seuil_non_etabli'
    if retenu > seuil:
        return 'au_dela'
    if retenu + variantes > seuil:
        return 'a_verifier'
    return 'sous'

def _libelle_etat(code, annee, a_renseigner=False):
    if code == 'seuil_non_etabli':
        return f"Seuil de {annee} non établi"
    if code == 'a_verifier' and a_renseigner:
        return LIBELLE_A_RENSEIGNER
    return LIBELLES_ETAT[code]

def nb_lignes_illisibles(entite):
    """Documentation retirée de la version publique."""
    dates = len(entite['dates_illisibles']) if entite.get('dates_comptees', True) else 0
    return dates + sum(1 for l in entite['non_comptees'] if l['motif'] == MOTIF_MONTANT_ILLISIBLE)

def niveau_entite(entite, seuil_etabli=True):
    """Documentation retirée de la version publique."""
    if any(b['etat'] == 'au_dela' and not b['a_renseigner'] for b in entite['beneficiaires']):
        return SEVERITE_AVERTISSEMENT
    if any(b['etat'] == 'a_verifier' for b in entite['beneficiaires']) \
            or any(g['etat'] == 'a_verifier' for g in entite['groupes_proches']):
        return SEVERITE_INFO
    if seuil_etabli and nb_lignes_illisibles(entite):
        return SEVERITE_INFO
    return None

def _beneficiaires(lignes_par_texte, seuil, annee):
    """Documentation retirée de la version publique."""
    from db.doublons_depenses import normaliser_fournisseur
    beneficiaires = []
    for texte, lignes in lignes_par_texte.items():
        cle = normaliser_fournisseur(texte)
        a_renseigner = cle == ''
        retenu = sum(l['montant'] for l in lignes if l['statut'] == 'retenue')
        variantes = sum(l['montant'] for l in lignes if l['statut'] == 'variante')
        etat = _etat(retenu, variantes, seuil)
        if a_renseigner and etat == 'au_dela':
            etat = 'a_verifier'
        beneficiaires.append({
            'texte': texte, 'a_renseigner': a_renseigner, 'cle': cle, 'retenu': retenu, 'variantes': variantes,
            'etat': etat, 'etat_libelle': _libelle_etat(etat, annee, a_renseigner), 'proches': [],
            'lignes': sorted(lignes, key=lambda l: (l['date'], l['id_depense'] or ''))})
    beneficiaires.sort(key=lambda b: (b['a_renseigner'], b['cle'], b['texte']))
    par_cle = {}
    for b in beneficiaires:
        if not b['a_renseigner']:
            par_cle.setdefault(b['cle'], []).append(b)
    groupes = []
    for cle, membres in par_cle.items():
        if len(membres) < 2:
            continue
        for b in membres:
            b['proches'] = [m['texte'] for m in membres if m['texte'] != b['texte']]
        retenu = sum(m['retenu'] for m in membres)
        variantes = sum(m['variantes'] for m in membres)
        if seuil is None:
            etat = 'seuil_non_etabli'
        elif not any(m['etat'] == 'au_dela' for m in membres) and retenu + variantes > seuil:
            etat = 'a_verifier'
        else:
            etat = 'sous'
        groupes.append({'cle': cle, 'textes': [m['texte'] for m in membres], 'retenu': retenu, 'variantes': variantes,
                        'etat': etat, 'etat_libelle': LIBELLE_PROCHES if etat == 'a_verifier' else
                        _libelle_etat('sous', annee) if etat == 'sous' else _libelle_etat(etat, annee)})
    groupes.sort(key=lambda g: g['cle'])
    return beneficiaires, groupes

def instantane(entite):
    """Documentation retirée de la version publique."""
    return (sum(b['retenu'] for b in entite['beneficiaires']), sum(b['variantes'] for b in entite['beneficiaires']),
            sum(1 for b in entite['beneficiaires'] if b['etat'] == 'au_dela' and not b['a_renseigner']))

def cumul_das2(conn, annee, aujourdhui, id_societe=None, repertoire=None):
    """Documentation retirée de la version publique."""
    from db.doublons_depenses import normaliser_fournisseur
    from db.factures_reparties import liste_factures, lire_facture
    from db.fiscal._commun import euros_fr
    from db.formes_juridiques import PERSONNE_PHYSIQUE, nature_fiscale_entite
    annee = int(annee)
    _date_iso(aujourdhui)
    annees = charger_annees(repertoire)
    mentions = charger_mentions(repertoire)
    seuil = seuil_de(annee, annees)
    societes = _societes_actives(conn)
    noms = {r['id_societe']: r['nom_societe'] for r in _lignes_sql(conn, "SELECT id_societe, nom_societe FROM societes")}
    cles_syndics = {normaliser_fournisseur(r['nom']) for r in _lignes_sql(conn, "SELECT nom FROM syndics")}
    cles_syndics = {k for k in cles_syndics if len(k) >= LONGUEUR_MINI_CLE_SYNDIC}
    acc = {s['id_societe']: {'benef': {}, 'non_comptees': [], 'dates_illisibles': []} for s in societes}
    sans_entite = []

    def deposer(id_soc, ligne, texte_benef):
        """Documentation retirée de la version publique."""
        cible = acc.get(id_soc)
        if cible is None:
            sans_entite.append(dict(ligne, beneficiaire=texte_benef))
        elif ligne['statut'] == 'non_comptee':
            cible['non_comptees'].append(dict(ligne, beneficiaire=texte_benef))
        else:

            groupe = texte_benef if normaliser_fournisseur(texte_benef) else ''
            cible['benef'].setdefault(groupe, []).append(dict(ligne, beneficiaire=texte_benef))

    for r in _lignes_sql(conn, _REQUETE_DEPENSES, (CATEGORIE_COPROPRIETE,)):
        c = classer(r, cles_syndics)
        if c is None:
            continue
        texte_benef = r['fournisseur'] if isinstance(r['fournisseur'], str) else ''
        ligne = _ligne(r['id_depense'], None, r['date_depense'], r['libelle'], r['montant'], c['statut'], c['motif'],
                       c['rapprochee'])
        lue = _date_lue(r['date_depense'])
        if lue is None:
            cible = acc.get(r['id_societe'])
            if cible is None:
                sans_entite.append(dict(ligne, beneficiaire=texte_benef, date_illisible=True))
            else:
                cible['dates_illisibles'].append(dict(ligne, beneficiaire=texte_benef))
            continue
        if lue.year != annee:
            continue
        deposer(r['id_societe'], ligne, texte_benef)

    for en_tete in liste_factures(conn):
        if int(en_tete.get('archive') or 0):
            continue
        lue = _date_lue(en_tete['date_paiement'])
        if lue is None or lue.year != annee or (en_tete['categorie'] or '').strip() == CATEGORIE_COPROPRIETE:
            continue
        if _nature(en_tete['categorie'], en_tete['sous_categorie'], en_tete['libelle'], en_tete['fournisseur']) is None:
            continue
        facture = lire_facture(conn, en_tete['id_facture'])
        positives = [p for p in facture['parts'] if not int(p.get('archive') or 0)
                     and (p.get('rang_repartition') or 0) >= 1 and isinstance(p['montant'], int) and p['montant'] > 0]
        texte_benef = facture['fournisseur'] if isinstance(facture['fournisseur'], str) else ''
        payeuse = facture['id_societe_payeuse']
        libelle = facture['libelle'] or facture['fournisseur'] or ''
        if payeuse:
            nom_payeuse = noms.get(payeuse) or payeuse
            nb_entites = len({p['id_societe'] for p in positives})
            deposer(payeuse, _ligne(None, facture['id_facture'], facture['date_paiement'], libelle,
                                    facture['montant_total'], 'variante',
                                    f"Facture répartie entre {nb_entites} entités, versée en entier par {nom_payeuse} : "
                                    "qui la déclare ? À vérifier."), texte_benef)
            for p in positives:
                if p['id_societe'] == payeuse:
                    continue
                deposer(p['id_societe'], _ligne(p['id_depense'], facture['id_facture'], facture['date_paiement'], libelle,
                                                p['montant'], 'non_comptee',
                                                f"Part d'une facture versée par {nom_payeuse} : remboursée à "
                                                f"{nom_payeuse}, non comptée ici."), texte_benef)
        else:
            for p in positives:
                deposer(p['id_societe'], _ligne(p['id_depense'], facture['id_facture'], facture['date_paiement'], libelle,
                                                p['montant'], 'variante',
                                                f"Facture répartie payée par {(facture['payeur_libelle'] or '').strip()} pour "
                                                "le compte des entités : qui a versé ? À vérifier."), texte_benef)

    entites = []
    from db.rattachement_referentiel import rattachements_des_societes
    rattachements = rattachements_des_societes(conn)
    for s in societes:
        if id_societe and s['id_societe'] != id_societe:
            continue
        a = acc[s['id_societe']]
        cle, motif = rattachements.get(str(s['id_societe']), (None, None))
        benef, groupes = _beneficiaires(a['benef'], seuil, annee)
        trace = trace_das2(conn, s['id_societe'], annee)
        entite = {
            'id_societe': s['id_societe'], 'nom': s['nom_societe'] or s['id_societe'], 'cle': cle,
            'visee': VISEE_NOM_PROPRE if nature_fiscale_entite(s.get('forme_juridique')) == PERSONNE_PHYSIQUE
            else VISEE_PERSONNE_MORALE,
            'echeance': echeance_das2(conn, s, cle, annee, annees, repertoire, motif),
            'trace': trace, 'trace_libelle': libelle_trace(trace, annee),
            'mentions': [{'mention': m['mention'], 'source': m['source']} for m in mentions
                         if cle is not None and m['entite'] == cle and m['annee'] == annee],
            'beneficiaires': benef, 'groupes_proches': groupes,
            'non_comptees': sorted(a['non_comptees'], key=lambda l: (l['date'], l['id_depense'] or '')),
            'dates_illisibles': sorted(a['dates_illisibles'], key=lambda l: (l['date'], l['id_depense'] or ''))}
        entite['dates_comptees'] = annee == int(_date_iso(aujourdhui)[:4]) - 1
        entite['retenu_total'], entite['variantes_total'], entite['nb_au_dela'] = instantane(entite)
        entite['niveau'] = niveau_entite(entite, seuil is not None)
        entites.append(entite)
    sans_entite.sort(key=lambda l: (l['date'], l['id_depense'] or '', l['id_facture'] or ''))
    return {'annee': annee, 'seuil': seuil, 'seuil_fr': euros_fr(seuil) if seuil is not None else '',
            'annees_etablies': sorted(annees), 'entites': entites, 'sans_entite': sans_entite}

def trace_das2(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    lignes = _lignes_sql(conn, "SELECT * FROM das2_depots WHERE id_societe = ? AND annee = ? AND archive = 0 "
                               "ORDER BY id DESC", (id_societe, int(annee)))
    return lignes[0] if lignes else None

def traces_das2(conn, id_societe):
    """Documentation retirée de la version publique."""
    return _lignes_sql(conn, "SELECT * FROM das2_depots WHERE id_societe = ? ORDER BY annee DESC, id DESC", (id_societe,))

def libelle_trace(trace, annee):
    """Documentation retirée de la version publique."""
    if trace is None:
        return f"Dépôt de la DAS2 de {int(annee)} non noté"
    if trace['etat'] == 'deposee':
        return f"DAS2 de {trace['annee']} notée déposée le {_fr(trace['date_depot'])}"
    return f"DAS2 de {trace['annee']} notée sans objet le {_fr(trace['cree_le'][:10])} : {trace['note']}"

def _journaliser(conn, type_action, id_societe, entite_id, description, avant, apres, maintenant):
    """Documentation retirée de la version publique."""
    conn.execute(
        "INSERT INTO journal_audit (date_action, type_action, entite_type, entite_id, description, detail_avant, "
        "detail_apres, est_automatique, id_societe) VALUES (?, ?, 'das2_depot', ?, ?, ?, ?, 0, ?)",
        (_horodatage(maintenant), type_action, str(entite_id), description,
         json.dumps(avant, ensure_ascii=False) if avant is not None else '',
         json.dumps(apres, ensure_ascii=False) if apres is not None else '', id_societe))

def _date_de_depot(valeur):
    """Documentation retirée de la version publique."""
    if isinstance(valeur, (date, datetime)):
        return _date_iso(valeur)
    texte = str(valeur or '').strip()
    m = _MOTIF_DATE_FR.fullmatch(texte)
    if m:
        texte = f"{m.group(3)}-{m.group(2).zfill(2)}-{m.group(1).zfill(2)}"
    lue = _date_lue(texte)
    return lue.isoformat() if lue else None

def noter_depot(conn, id_societe, annee, etat, date_depot, note, aujourdhui, maintenant=None, repertoire=None):
    """Documentation retirée de la version publique."""
    jour = _date_iso(aujourdhui)
    societe = _lignes_sql(conn, "SELECT id_societe FROM societes WHERE id_societe = ? AND (archive = 0 OR archive IS NULL)",
                          (id_societe,))
    if not societe:
        raise RefusDas2("Société introuvable : choisissez une société de la liste.")
    texte_annee = str(annee).strip()
    if not _MOTIF_ANNEE.fullmatch(texte_annee) or int(texte_annee) < 1000:
        raise RefusDas2("Année illisible : choisissez une année de la liste.")
    annee = int(texte_annee)
    if annee >= int(jour[:4]):
        raise RefusDas2(f"Année non close : la DAS2 de {annee} ne se note qu'à partir de {annee + 1}.")
    if seuil_de(annee, charger_annees(repertoire)) is None:
        raise RefusDas2(f"Année sans seuil établi : la DAS2 de {annee} ne peut pas être notée (aucun seuil pour cette année "
                        "dans la table des seuils).")
    if etat not in ETATS_TRACE:
        raise RefusDas2("Choisissez « déposée » ou « sans objet ».")
    note = str(note or '').strip()
    entite = None
    if etat == 'deposee':
        iso = _date_de_depot(date_depot)
        if iso is None:
            raise RefusDas2("La date de dépôt est illisible : saisissez-la au format JJ/MM/AAAA.")
        if iso <= f"{annee:04d}-12-31":
            raise RefusDas2(f"La DAS2 des sommes de {annee} se dépose après le 31/12/{annee} : saisissez la date où elle a "
                            "été déposée.")
        if iso > jour:
            raise RefusDas2(f"La date de dépôt ({_fr(iso)}) est dans le futur : notez-la une fois la DAS2 déposée.")
    else:
        iso = None
        if not note:
            raise RefusDas2(f"Indiquez pourquoi aucune DAS2 n'est due pour {annee} (ex. honoraires payés par le syndic).")
        entite = _entite_du_cumul(conn, id_societe, annee, jour, repertoire)
        if any(b['etat'] == 'au_dela' and not b['a_renseigner'] for b in entite['beneficiaires']):
            raise RefusDas2(f"Un bénéficiaire est au-delà du seuil sur les honoraires retenus : la DAS2 de {annee} ne peut "
                            "pas être notée sans objet. Corrigez la dépense ou notez la DAS2 déposée.")
    existante = trace_das2(conn, id_societe, annee)
    if existante:
        raise RefusDas2(f"La DAS2 de {annee} est déjà notée ({libelle_trace(existante, annee)}) : archivez cette trace "
                        "pour la corriger.")
    if entite is None:
        entite = _entite_du_cumul(conn, id_societe, annee, jour, repertoire)
    retenu, variantes, nb_au_dela = instantane(entite)
    horodatage = _horodatage(maintenant)
    curseur = conn.execute(
        "INSERT INTO das2_depots (id_societe, annee, etat, date_depot, note, retenu_note, variantes_note, nb_au_dela_note, "
        "cree_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (id_societe, annee, etat, iso, note, retenu, variantes, nb_au_dela, horodatage))
    identifiant = curseur.lastrowid
    apres = {'id': identifiant, 'id_societe': id_societe, 'annee': annee, 'etat': etat, 'date_depot': iso, 'note': note,
             'retenu_note': retenu, 'variantes_note': variantes, 'nb_au_dela_note': nb_au_dela}
    _journaliser(conn, 'das2_depot_note', id_societe, identifiant, f"DAS2 de {annee} notée ({etat})", None, apres, maintenant)
    return identifiant

def _entite_du_cumul(conn, id_societe, annee, jour, repertoire):
    """Documentation retirée de la version publique."""
    cumul = cumul_das2(conn, annee, jour, id_societe=id_societe, repertoire=repertoire)
    return cumul['entites'][0]

def archiver_depot(conn, id_depot, maintenant=None):
    """Documentation retirée de la version publique."""
    lignes = _lignes_sql(conn, "SELECT * FROM das2_depots WHERE id = ?", (id_depot,))
    if not lignes:
        raise RefusDas2("Trace introuvable : rouvrez la page des honoraires versés.")
    avant = lignes[0]
    if int(avant['archive']):
        raise RefusDas2("Cette trace est déjà archivée.")
    horodatage = _horodatage(maintenant)
    conn.execute("UPDATE das2_depots SET archive = 1, date_archive = ? WHERE id = ?", (horodatage, id_depot))
    apres = dict(avant, archive=1, date_archive=horodatage)
    _journaliser(conn, 'das2_depot_archivage', avant['id_societe'], id_depot,
                 f"Trace de la DAS2 de {avant['annee']} archivée", avant, apres, maintenant)

def alertes_das2(conn, aujourdhui, id_societe=None, repertoire=None):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import euros_fr
    jour = _date_iso(aujourdhui)
    courante = int(jour[:4])
    alertes = []
    for annee in (courante - k for k in range(1, NB_ANNEES_ALERTEES + 1)):
        cumul = cumul_das2(conn, annee, jour, id_societe=id_societe, repertoire=repertoire)
        for e in cumul['entites']:
            lien = '/comptabilite/das2?' + urlencode({'id_societe': e['id_societe'], 'annee': annee})
            base = {'id_societe': e['id_societe'], 'nom_societe': e['nom'], 'annee': annee, 'lien': lien,
                    'date_echeance': ''}
            if e['trace'] is not None:
                t = e['trace']
                if (t['retenu_note'], t['variantes_note'], t['nb_au_dela_note']) != instantane(e):
                    alertes.append(dict(base, severite=SEVERITE_INFO, message=(
                        f"DAS2 de {annee} notée, mais les honoraires de {annee} ont changé depuis : "
                        f"{euros_fr(e['retenu_total'])} retenus au lieu de {euros_fr(t['retenu_note'])}. Vérifiez la "
                        "déclaration ; l'alerte s'éteint quand la trace est archivée puis notée de nouveau, sur la page "
                        "« Honoraires versés (DAS2) ».")))
                continue
            if cumul['seuil'] is None or e['niveau'] is None:
                continue
            echeance = e['echeance']['texte'].rstrip('.')
            fin = ("L'alerte s'éteint quand la DAS2 de " f"{annee} est notée, déposée ou sans objet, sur la page "
                   "« Honoraires versés (DAS2) ».")
            if e['niveau'] == SEVERITE_AVERTISSEMENT:
                message = (f"DAS2 des sommes versées en {annee} : {e['nb_au_dela']} bénéficiaire(s) d'honoraires au-delà de "
                           f"{cumul['seuil_fr']}. Échéance : {echeance}. {fin}")
            elif any(b['etat'] == 'a_verifier' for b in e['beneficiaires']) \
                    or any(g['etat'] == 'a_verifier' for g in e['groupes_proches']):
                message = (f"DAS2 des sommes versées en {annee} : honoraires à vérifier (variantes, orthographes proches ou "
                           f"bénéficiaire à renseigner), le seuil de {cumul['seuil_fr']} pourrait être dépassé. "
                           f"Échéance : {echeance}. {fin}")
                if nb_lignes_illisibles(e):
                    message += f" {GESTE_LIGNE_ILLISIBLE}"
            else:
                message = (f"DAS2 des sommes versées en {annee} : {nb_lignes_illisibles(e)} ligne(s) d'honoraires à la date ou "
                           f"au montant illisible, le seuil de {cumul['seuil_fr']} pourrait être dépassé. Échéance : "
                           f"{echeance}. {GESTE_LIGNE_ILLISIBLE} {fin}")
            alertes.append(dict(base, severite=e['niveau'], message=message))
    alertes.sort(key=lambda a: (a['nom_societe'], a['id_societe'], a['annee']))
    return alertes
