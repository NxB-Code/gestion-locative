"""Documentation retirée de la version publique."""
import logging
import sqlite3

from db import ca3_deposees as tva
from db.ca3_deposees import TvaSaisieInvalide
from services import import_balance as ib
from services import regularisation_tva as rt
from services.refus_metier import message_pour_utilisateur

ID_MIGRATION = '20261112_tva2_omissions'

_FORMAT_DATE = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]"

REPONSES = rt.REPONSES_ORIGINE
VOIES_SUIVIES = ('simple', 'rectificative')
LIBELLES_REPONSES = {
    'a_payer': 'à payer',
    'credit_libre': "en crédit, jamais remboursé, et ce crédit est resté au moins égal à la TVA oubliée jusqu'à aujourd'hui",
    'credit_consomme': "en crédit, mais ce crédit a servi depuis (CA3 à payer) ou est descendu sous la TVA oubliée",
    'credit_rembourse': 'en crédit, remboursement demandé depuis',
    'ne_sait_pas': 'je ne sais pas',
}
_TAUX_DU_FORMULAIRE = {str(t): t for t in rt.TAUX_PDM}

def _est_date(colonne):
    """Documentation retirée de la version publique."""
    return (f"(typeof({colonne}) = 'text' AND length({colonne}) = 10 AND {colonne} GLOB '{_FORMAT_DATE}' "
            f"AND date({colonne}) IS {colonne})")

def _est_montant(colonne):
    return f"(typeof({colonne}) = 'integer' AND {colonne} > 0)"

_NULS = lambda *colonnes: ' AND '.join(f"{c} IS NULL" for c in colonnes)

DDL = f"""CREATE TABLE IF NOT EXISTS tva_omissions (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe       TEXT NOT NULL REFERENCES societes(id_societe) ON DELETE RESTRICT,
    geste            TEXT NOT NULL CHECK (geste IN ('omission', 'faite', 'annulation')),
    vise_id          INTEGER REFERENCES tva_omissions(id) ON DELETE RESTRICT,
    periode_debut    TEXT,
    periode_fin      TEXT,
    taux_pdm         INTEGER CHECK (taux_pdm IS NULL OR taux_pdm IN (2000, 1000, 550, 210)),
    base_centimes    CHECK (base_centimes IS NULL OR {_est_montant('base_centimes')}),
    tva_centimes     CHECK (tva_centimes IS NULL OR {_est_montant('tva_centimes')}),
    sens             TEXT CHECK (sens IS NULL OR sens IN ('tresor')),
    date_decouverte  TEXT,
    reponse_origine  TEXT CHECK (reponse_origine IS NULL OR reponse_origine IN
                              ('a_payer', 'credit_libre', 'credit_consomme', 'credit_rembourse', 'ne_sait_pas')),
    date_faite       TEXT,
    voie_suivie      TEXT CHECK (voie_suivie IS NULL OR voie_suivie IN ('simple', 'rectificative')),
    reference        TEXT NOT NULL DEFAULT '' CHECK (typeof(reference) = 'text' AND length(reference) <= 200),
    motif            TEXT NOT NULL DEFAULT '' CHECK (typeof(motif) = 'text'),
    saisi_le         TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (id > 0),
    CHECK (geste <> 'omission' OR (vise_id IS NULL AND {_est_date('periode_debut')} AND {_est_date('periode_fin')}
           AND periode_debut <= periode_fin AND taux_pdm IS NOT NULL AND base_centimes IS NOT NULL AND tva_centimes IS NOT NULL
           AND sens IS NOT NULL AND {_est_date('date_decouverte')} AND {_NULS('date_faite', 'voie_suivie')} AND reference = '')),
    CHECK (geste <> 'omission' OR motif = ''),
    CHECK (geste <> 'faite' OR (vise_id IS NOT NULL AND {_NULS('periode_debut', 'periode_fin', 'taux_pdm', 'base_centimes',
           'tva_centimes', 'sens', 'date_decouverte', 'reponse_origine')} AND {_est_date('date_faite')}
           AND voie_suivie IS NOT NULL AND motif = '')),
    CHECK (geste <> 'annulation' OR (vise_id IS NOT NULL AND {_NULS('periode_debut', 'periode_fin', 'taux_pdm', 'base_centimes',
           'tva_centimes', 'sens', 'date_decouverte', 'reponse_origine', 'date_faite', 'voie_suivie')} AND reference = ''
           AND length(trim(motif, {tva._BLANCS_SQL})) > 0)),
    CHECK (vise_id IS NULL OR vise_id <> id)
)"""

DDL_INDEX = (
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_tva_omissions_annulation ON tva_omissions (vise_id) WHERE geste = 'annulation'",
    "CREATE INDEX IF NOT EXISTS idx_tva_omissions_societe ON tva_omissions (id_societe, periode_fin)",
)

_STATUT_ANNULEE = "EXISTS (SELECT 1 FROM tva_omissions a WHERE a.geste = 'annulation' AND a.vise_id = {cible})"
_FAITE_NON_ANNULEE = ("EXISTS (SELECT 1 FROM tva_omissions f WHERE f.geste = 'faite' AND f.vise_id = NEW.vise_id AND NOT EXISTS "
                      "(SELECT 1 FROM tva_omissions a WHERE a.geste = 'annulation' AND a.vise_id = f.id))")

DECLENCHEURS = (
    ('trg_tva_omissions_pas_de_modification', 'UPDATE', None,
     'Une omission enregistree ne se modifie pas : annulez-la, une ligne neuve la remplace.'),
    ('trg_tva_omissions_pas_de_suppression', 'DELETE', None,
     'Une omission enregistree ne se supprime pas : annulez-la, une ligne neuve la remplace.'),
    ('trg_tva_omissions_id_deja_pris', 'INSERT', tva._ID_PAS_DERNIER.format(table='tva_omissions'),
     'Une omission enregistree ne se remplace pas.'),
    ('trg_tva_omissions_faite_valide', 'INSERT',
     "NEW.geste = 'faite' AND NOT EXISTS (SELECT 1 FROM tva_omissions p WHERE p.id = NEW.vise_id AND p.geste = 'omission' "
     "AND p.id_societe = NEW.id_societe AND NEW.date_faite >= p.date_decouverte)",
     'Un marquage Fait vise une omission de la meme societe, a une date posterieure ou egale a sa decouverte.'),
    ('trg_tva_omissions_faite_unique', 'INSERT',
     "NEW.geste = 'faite' AND (" + _STATUT_ANNULEE.format(cible='NEW.vise_id') + " OR " + _FAITE_NON_ANNULEE + ")",
     'Cette omission est deja annulee ou deja faite : rechargez la page.'),
    ('trg_tva_omissions_annulation_valide', 'INSERT',
     "NEW.geste = 'annulation' AND NOT EXISTS (SELECT 1 FROM tva_omissions p WHERE p.id = NEW.vise_id "
     "AND p.geste IN ('omission', 'faite') AND p.id_societe = NEW.id_societe)",
     'Une annulation vise une omission ou un marquage Fait de la meme societe.'),
    ('trg_tva_omissions_annulation_unique', 'INSERT',
     "NEW.geste = 'annulation' AND " + _STATUT_ANNULEE.format(cible='NEW.vise_id'),
     'Cette ligne est deja annulee : rechargez la page.'),
)

MESSAGES_DECLENCHEURS = frozenset(d[3] for d in DECLENCHEURS)

def migrer_tva2_omissions(conn):
    """Documentation retirée de la version publique."""
    conn.execute(DDL)
    for ddl in DDL_INDEX:
        conn.execute(ddl)
    for nom, evenement, condition, message in DECLENCHEURS:
        quand = f" WHEN {condition}" if condition else ''
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS {nom} BEFORE {evenement} ON tva_omissions{quand} "
                     f"BEGIN SELECT RAISE(ABORT, '{message}'); END")

def _lire(conn, requete, params=()):
    curseur = conn.execute(requete, params)
    noms = [d[0] for d in curseur.description]
    return [dict(zip(noms, ligne)) for ligne in curseur.fetchall()]

def omissions_de(conn, id_societe):
    """Documentation retirée de la version publique."""
    return _lire(conn, "SELECT * FROM tva_omissions WHERE id_societe = ? ORDER BY id", (id_societe,))

def contexte(conn, id_societe, concernee, aujourdhui):
    """Documentation retirée de la version publique."""
    from db import journal_clotures as jc
    from db.tva_periodicite import periodicite_tva
    exercices = []
    for e in _lire(conn, "SELECT id_exercice, date_debut, date_fin, statut FROM exercices_comptables WHERE id_societe = ? "
                         "AND COALESCE(archive, 0) = 0 ORDER BY date_debut DESC", (id_societe,)):
        e['etat'] = jc.etat_exercice(conn, e['id_exercice'])['etat']
        exercices.append(e)
    textes = {e['id_exercice']: jc.texte_correction(jc.profil_de_l_exercice(conn, e['id_exercice'], aujourdhui),
                                                    jc._texte_ex(conn, e['id_exercice']))
              for e in exercices if e['etat'] in rt.ETATS_CLOS}
    archives = _lire(conn, "SELECT id_exercice, date_debut, date_fin, statut FROM exercices_comptables WHERE id_societe = ? "
                           "AND COALESCE(archive, 0) = 1", (id_societe,))
    return rt.Contexte(
        id_societe=id_societe, societe_archivee=jc.societe_archivee(conn, id_societe), concernee=bool(concernee),
        periodicite=periodicite_tva(id_societe, conn), exercices=exercices, exercices_archives=archives,
        ca3=_lire(conn, "SELECT * FROM ca3_deposees WHERE id_societe = ? ORDER BY periode_debut, periode_fin, id", (id_societe,)),
        omissions=omissions_de(conn, id_societe), textes_comptables=textes)

class RefusLecture(TvaSaisieInvalide):
    """Documentation retirée de la version publique."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code

def lire_saisie(champs):
    """Documentation retirée de la version publique."""
    sens = (champs.get('sens') or '').strip()
    if sens not in rt.SENS:
        raise RefusLecture('D1', "Sens : choisissez « Recette oubliée » ou « TVA déclarée en trop ».")
    try:
        debut, fin = tva.lire_periode(champs.get('periode_debut'), champs.get('periode_fin'))
    except TvaSaisieInvalide as refus:
        raise RefusLecture('D2', "Période d'origine : %s" % message_pour_utilisateur(refus)) from None
    try:
        decouverte = tva.lire_date(champs.get('date_decouverte'), 'Date de découverte')
    except TvaSaisieInvalide as refus:
        raise RefusLecture('D3', message_pour_utilisateur(refus)) from None
    taux = _TAUX_DU_FORMULAIRE.get((champs.get('taux') or '').strip())
    if taux is None:
        raise RefusLecture('D5', "Taux : choisissez 20 %, 10 %, 5,5 % ou 2,1 %.")
    montants = {}
    for code, cle, nom in (('D6', 'base', 'Base hors taxe'), ('D7', 'tva', 'TVA')):
        try:
            centimes = tva.lire_centimes(champs.get(cle), nom)
        except TvaSaisieInvalide as refus:
            raise RefusLecture(code, message_pour_utilisateur(refus)) from None
        if centimes <= 0:
            raise RefusLecture(code, "%s : un montant supérieur à 0 est attendu." % nom)
        montants[cle] = centimes
    reponse = (champs.get('reponse_origine') or '').strip() or None
    if reponse is not None and reponse not in REPONSES:
        reponse = None
    return {'sens': sens, 'periode_debut': debut, 'periode_fin': fin, 'taux_pdm': taux, 'base_centimes': montants['base'],
            'tva_centimes': montants['tva'], 'date_decouverte': decouverte, 'reponse_origine': reponse}

def preparer(conn, id_societe, champs, concernee, aujourdhui):
    """Documentation retirée de la version publique."""
    ctx = contexte(conn, id_societe, concernee, aujourdhui)
    try:
        saisie = lire_saisie(champs)
    except RefusLecture as refus:
        saisie = {'refus_lecture': (refus.code, message_pour_utilisateur(refus))}
    return saisie, rt.decider(saisie, ctx, aujourdhui), ctx

def _societe_existe(conn, id_societe):
    if not _lire(conn, "SELECT 1 AS ok FROM societes WHERE id_societe = ?", (id_societe,)):
        raise TvaSaisieInvalide("Société introuvable : choisissez une société de la liste.")

def _ecrire(conn, ecriture):
    """Documentation retirée de la version publique."""
    try:
        with tva._atomique(conn):
            return ecriture()
    except sqlite3.IntegrityError as exc:
        if str(exc) in MESSAGES_DECLENCHEURS:
            logging.info("Page périmée (déclencheur de la base) : %s", exc)
            declencheur = next(m for m in MESSAGES_DECLENCHEURS if m == str(exc))
            raise TvaSaisieInvalide("La page était périmée (%s) : rechargez-la puis recommencez." % declencheur,
                                    {'type': 'recharger'}) from exc
        raise

def enregistrer_omission(conn, id_societe, champs, concernee, aujourdhui, confirme_autre=False, maintenant=None):
    """Documentation retirée de la version publique."""
    id_societe = (id_societe or '').strip()
    _societe_existe(conn, id_societe)

    def ecriture():
        saisie, decision, _ctx = preparer(conn, id_societe, champs, concernee, aujourdhui)
        if decision.refus:
            _code, message, issue = decision.refus
            raise TvaSaisieInvalide(message, issue)
        if decision.question:
            _code, message, issue = decision.question
            raise TvaSaisieInvalide(message, issue)
        if decision.sens != rt.SENS_TRESOR:
            raise TvaSaisieInvalide("TVA déclarée en trop : rien ne s'enregistre ici, la voie simple ne s'applique pas.")
        if decision.doublon_id and not confirme_autre:
            raise TvaSaisieInvalide(
                "Une omission identique est déjà enregistrée (ligne n° %d) : s'il s'agit d'une autre recette, cochez "
                "« C'est une autre recette »." % decision.doublon_id, {'type': 'voir_omission', 'id': decision.doublon_id})
        curseur = conn.execute(
            "INSERT INTO tva_omissions (id_societe, geste, periode_debut, periode_fin, taux_pdm, base_centimes, tva_centimes, "
            "sens, date_decouverte, reponse_origine, saisi_le) VALUES (?, 'omission', ?, ?, ?, ?, ?, 'tresor', ?, ?, ?)",
            (id_societe, saisie['periode_debut'], saisie['periode_fin'], saisie['taux_pdm'], saisie['base_centimes'],
             saisie['tva_centimes'], saisie['date_decouverte'], saisie['reponse_origine'] if decision.source_nature == 'reponse'
             else None, tva._maintenant(maintenant)))
        identifiant = curseur.lastrowid
        tva.journaliser(conn, 'tva_omission_enregistree', 'tva_omission', id_societe, identifiant,
                        "Recette oubliée enregistrée (période du %s au %s, TVA %s) : voie %s"
                        % (ib.date_fr(saisie['periode_debut']), ib.date_fr(saisie['periode_fin']), ib.euros(saisie['tva_centimes']),
                           decision.voie),
                        {k: saisie[k] for k in ('periode_debut', 'periode_fin', 'taux_pdm', 'base_centimes', 'tva_centimes',
                                                'date_decouverte', 'reponse_origine')}, maintenant)
        return identifiant

    return _ecrire(conn, ecriture)

def _ligne_visee(conn, id_societe, identifiant, genre):
    """Documentation retirée de la version publique."""
    cle = tva._entier_id(identifiant)
    ligne = next((l for l in omissions_de(conn, id_societe) if l['id'] == cle), None) if cle else None
    if ligne is None:
        raise TvaSaisieInvalide("%s est introuvable : rouvrez la liste et choisissez-la de nouveau." % genre)
    return ligne

def marquer_faite(conn, id_societe, id_omission, champs, aujourdhui, maintenant=None):
    """Documentation retirée de la version publique."""
    id_societe = (id_societe or '').strip()
    _societe_existe(conn, id_societe)
    jour = tva.lire_date(champs.get('date_faite'), 'Date de la régularisation')
    voie = (champs.get('voie_suivie') or '').strip()
    if voie not in VOIES_SUIVIES:
        raise TvaSaisieInvalide("Voie suivie : choisissez « Voie simple » ou « CA3 rectificative ».")
    reference = tva.lire_texte(champs.get('reference'), 'Référence')

    def ecriture():
        cible = _ligne_visee(conn, id_societe, id_omission, "L'omission")
        statuts = {o['id']: o for o in rt.omissions_avec_statut(omissions_de(conn, id_societe))}
        if cible['geste'] != 'omission' or cible['id'] not in statuts or statuts[cible['id']]['statut'] != 'a_faire':
            raise TvaSaisieInvalide("Cette omission n'est plus à faire (annulée ou déjà faite) : rechargez la page.",
                                    {'type': 'recharger'})
        if jour < cible['date_decouverte']:
            raise TvaSaisieInvalide("Date de la régularisation : elle ne peut pas précéder la découverte (%s)."
                                    % ib.date_fr(cible['date_decouverte']))
        if jour > aujourdhui:
            raise TvaSaisieInvalide("Date de la régularisation : elle ne peut pas être dans le futur.")
        curseur = conn.execute(
            "INSERT INTO tva_omissions (id_societe, geste, vise_id, date_faite, voie_suivie, reference, saisi_le) "
            "VALUES (?, 'faite', ?, ?, ?, ?, ?)", (id_societe, cible['id'], jour, voie, reference, tva._maintenant(maintenant)))
        identifiant = curseur.lastrowid
        tva.journaliser(conn, 'tva_omission_faite', 'tva_omission', id_societe, identifiant,
                        "Omission n° %d marquée faite le %s (voie %s)" % (cible['id'], ib.date_fr(jour), voie),
                        {'vise_id': cible['id'], 'date_faite': jour, 'voie_suivie': voie, 'reference': reference}, maintenant)
        return identifiant

    return _ecrire(conn, ecriture)

def annuler(conn, id_societe, id_ligne, motif, maintenant=None):
    """Documentation retirée de la version publique."""
    id_societe = (id_societe or '').strip()
    _societe_existe(conn, id_societe)
    texte = tva.lire_texte(motif, "Motif de l'annulation")
    if not texte:
        raise TvaSaisieInvalide("Motif de l'annulation : indiquez pourquoi cette ligne est annulée (par exemple : erreur de saisie).")

    def ecriture():
        lignes = omissions_de(conn, id_societe)
        cible = _ligne_visee(conn, id_societe, id_ligne, "La ligne à annuler")
        if cible['geste'] == 'annulation':
            raise TvaSaisieInvalide("Cette ligne est une annulation : on n'annule pas une annulation, rouvrez la liste.")
        if any(l['geste'] == 'annulation' and l['vise_id'] == cible['id'] for l in lignes):
            raise TvaSaisieInvalide("Cette ligne est déjà annulée : rechargez la page.", {'type': 'recharger'})
        if cible['geste'] == 'omission':
            statut = next(o for o in rt.omissions_avec_statut(lignes) if o['id'] == cible['id'])
            if statut['statut'] == 'faite':
                raise TvaSaisieInvalide(
                    "Cette omission est marquée « Fait » (ligne n° %d) : annulez d'abord ce marquage, sinon une CA3 déjà portée "
                    "disparaîtrait du cumul." % statut['faite']['id'], {'type': 'voir_omission', 'id': cible['id']})
        curseur = conn.execute(
            "INSERT INTO tva_omissions (id_societe, geste, vise_id, motif, saisi_le) VALUES (?, 'annulation', ?, ?, ?)",
            (id_societe, cible['id'], texte, tva._maintenant(maintenant)))
        identifiant = curseur.lastrowid
        tva.journaliser(conn, 'tva_omission_annulee', 'tva_omission', id_societe, identifiant,
                        "Ligne n° %d (%s) annulée : %s" % (cible['id'], cible['geste'], texte),
                        {'vise_id': cible['id'], 'motif': texte}, maintenant)
        return identifiant

    return _ecrire(conn, ecriture)
