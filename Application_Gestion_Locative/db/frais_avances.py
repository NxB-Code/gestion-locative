"""Documentation retirée de la version publique."""
import re
from datetime import date, datetime

from db.core import connexion_de_lecture, get_db_context
from services.refus_metier import RefusMetier, message_pour_utilisateur

MIGRATION_ID = '20261224_frais_avances'
NATURE_MIN, NATURE_MAX = 3, 80

PHRASE_EXERCICE = ("Ce geste changerait une déclaration déjà déposée ou un exercice clos. Le logiciel ne modifie pas cette "
                   "dépense : voyez avec votre comptable.")
_SUITE_REFUS_FISCAL = (" Une dépense payée pour le locataire ne peut pas être ajoutée ici à son loyer. Demandez au cabinet "
                       "s'il faut lui adresser une facture avec TVA.")
PHRASE_TVA = "Ce bail est soumis à la TVA." + _SUITE_REFUS_FISCAL
PHRASE_IS = "Cette société est à l'impôt sur les sociétés." + _SUITE_REFUS_FISCAL

MOYEN_DEPOT = 'Retenu sur le dépôt de garantie'
LIBELLE_PAYE = 'Frais avancés remboursés par un locataire'
PHRASE_TVA_A_RENSEIGNER = "La TVA de ce bien n'est pas renseignée. Complétez d'abord la fiche du bien."
PHRASE_TVA_NON_LUE = "La TVA de ce bail n'a pas pu être lue : ce frais n'est pas demandé."

_VIVANT = "date_annulation = ''"
_DEPENSE_VIVANTE = f"EXISTS (SELECT 1 FROM frais_avances f WHERE f.id_depense = OLD.id_depense AND f.{_VIVANT})"
_REFUS_BASE = "RAISE(ABORT, 'Frais avance pour un locataire : la depense est figee tant que la demande est ouverte')"

def aujourd_hui():
    """Documentation retirée de la version publique."""
    return date.today()

def migrer_frais_avances(conn):
    """Documentation retirée de la version publique."""
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS frais_avances (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            id_depense        TEXT NOT NULL,
            id_locataire      TEXT NOT NULL,
            mois              TEXT NOT NULL CHECK (date(mois || '-01') IS mois || '-01'),
            nature            TEXT NOT NULL CHECK (length(trim(nature, char(9, 10, 13, 32))) BETWEEN {NATURE_MIN} AND {NATURE_MAX}),
            categorie_avant   TEXT NOT NULL DEFAULT '',
            date_paiement     TEXT NOT NULL DEFAULT '',
            moyen             TEXT NOT NULL DEFAULT '',
            id_ligne_bancaire TEXT,
            date_saisie       TEXT NOT NULL DEFAULT '',
            date_annulation   TEXT NOT NULL DEFAULT ''
        )
    """)
    conn.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS idx_frais_avances_depense ON frais_avances(id_depense) WHERE {_VIVANT}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_frais_avances_locataire ON frais_avances(id_locataire)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_frais_avances_ligne ON frais_avances(id_ligne_bancaire)")

    for nom, moment in (('trg_frais_unique_ins', 'BEFORE INSERT'),
                        ('trg_frais_unique_upd', 'BEFORE UPDATE OF id_depense, date_annulation')):
        meme = " AND f.id <> OLD.id" if 'upd' in nom else ''
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS {nom} {moment} ON frais_avances WHEN NEW.date_annulation = '' AND EXISTS "
                     f"(SELECT 1 FROM frais_avances f WHERE f.id_depense = NEW.id_depense AND f.date_annulation = ''{meme}) "
                     "BEGIN SELECT RAISE(ABORT, 'Cette depense est deja demandee a un locataire'); END")
    conn.execute(
        "CREATE TRIGGER IF NOT EXISTS trg_frais_depense_upd BEFORE UPDATE OF id_depense, montant, date_depense, id_bien, "
        f"id_societe, categorie, archive ON depenses WHEN {_DEPENSE_VIVANTE} AND (NEW.id_depense IS NOT OLD.id_depense "
        "OR NEW.montant IS NOT OLD.montant OR NEW.date_depense IS NOT OLD.date_depense OR NEW.id_bien IS NOT OLD.id_bien "
        "OR NEW.id_societe IS NOT OLD.id_societe OR NEW.categorie IS NOT OLD.categorie "
        "OR COALESCE(NEW.archive, 0) IS NOT COALESCE(OLD.archive, 0)) "
        f"BEGIN SELECT {_REFUS_BASE}; END")
    conn.execute(f"CREATE TRIGGER IF NOT EXISTS trg_frais_depense_del BEFORE DELETE ON depenses WHEN {_DEPENSE_VIVANTE} "
                 f"BEGIN SELECT {_REFUS_BASE}; END")
    conn.execute(
        "CREATE TRIGGER IF NOT EXISTS trg_frais_depense_ins BEFORE INSERT ON depenses WHEN EXISTS (SELECT 1 FROM "
        f"frais_avances f WHERE f.id_depense = NEW.id_depense AND f.{_VIVANT}) BEGIN SELECT {_REFUS_BASE}; END")

def mois_proposes(date_depense, jour):
    """Documentation retirée de la version publique."""
    try:
        depense = date.fromisoformat(str(date_depense or '')[:10])
    except ValueError:
        return []
    courant = jour.year * 12 + jour.month - 1
    premier = max(depense.year * 12 + depense.month - 1, courant - 2)
    return [f'{rang // 12:04d}-{rang % 12 + 1:02d}' for rang in range(premier, courant + 3)]

def frais_vivant(conn, id_depense):
    """Documentation retirée de la version publique."""
    ligne = conn.execute(f"SELECT * FROM frais_avances WHERE id_depense = ? AND {_VIVANT}", (id_depense,)).fetchone()
    return dict(ligne) if ligne else None

def depenses_avec_frais(ids):
    """Documentation retirée de la version publique."""
    ids = [i for i in ids if i]
    if not ids:
        return set()
    marques = ','.join('?' * len(ids))
    with connexion_de_lecture() as conn:
        return {r[0] for r in conn.execute(
            f"SELECT id_depense FROM frais_avances WHERE {_VIVANT} AND id_depense IN ({marques})", ids).fetchall()}

def frais_du_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    with connexion_de_lecture() as conn:
        lignes = [dict(r) for r in conn.execute(
            "SELECT f.id, f.id_depense, f.nature, f.mois, f.date_paiement, d.montant FROM frais_avances f "
            f"JOIN depenses d ON d.id_depense = f.id_depense WHERE f.id_locataire = ? AND f.{_VIVANT} ORDER BY f.mois, f.id",
            (id_locataire,)).fetchall()]
    return lignes, sum(ligne['montant'] for ligne in lignes if not ligne['date_paiement'])

def _loyers_dus(flux):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import ventiler_chaine_locataire
    compte = ventiler_chaine_locataire(flux['id_locataire'])
    total, cumuls = compte.reste_ouverture, None
    for mois in compte.mois:
        total += mois.reste
        if mois.id_transaction == flux['id_transaction']:
            cumuls = []
        if cumuls is not None:
            cumuls.append(total)
    return cumuls or []

def _conseil_du_paiement(lignes, montant, reste, loyers_dus):
    """Documentation retirée de la version publique."""
    from db.quittances_presentation import montant_signe_fr
    dus = [ligne['montant'] for ligne in lignes if not ligne['date_paiement']]
    if reste <= 0:
        return sum(dus), 'Le loyer de ce mois est déjà payé : notez le frais sur sa page, sinon il sera déclaré comme un loyer.'
    plafond = loyers_dus[0]
    juste = next((loyers for loyers in (plafond, reste, *loyers_dus[1:]) if montant - loyers in (*dus, sum(dus))), None)
    if juste is not None:
        dus, plafond = [montant - juste], juste
    elif len(dus) > 1:
        return sum(dus), 'Notez ici le loyer seul, et chaque frais sur sa page : sinon il sera déclaré comme un loyer.'
    ici = min(plafond, montant - sum(dus))
    if ici <= 0:
        return sum(dus), 'Notez le frais sur sa page, sinon il sera déclaré comme un loyer.'
    return sum(dus), f'Notez {montant_signe_fr(ici)} ici, et le frais sur sa page : sinon il sera déclaré comme un loyer.'

def avertissement_du_paiement(flux, montant, mode, jeton, dans_la_carte=False):
    """Documentation retirée de la version publique."""
    from db.paye_par_locataire import MODE, jeton_deja_servi, reste_du_mois
    from db.quittances_presentation import montant_signe_fr
    if mode == MODE or not flux.get('id_locataire'):
        return None
    reste = reste_du_mois(flux)
    if reste is None or montant <= max(0, reste) or jeton_deja_servi(jeton):
        return None
    lignes, du = frais_du_locataire(flux['id_locataire'])
    loyers_dus = _loyers_dus(flux) if du else []
    if not du or montant in loyers_dus:
        return None
    du, conseil = _conseil_du_paiement(lignes, montant, reste, loyers_dus or [reste])
    return (f"Ce paiement contient peut-être un frais avancé de {montant_signe_fr(du)}. {conseil}"
            + (" Pour l'enregistrer quand même, ouvrez la page du paiement." if dans_la_carte else ""))

RUBRIQUE_DOCUMENT = 'Frais avancés pour votre compte'

def frais_du_mois(lignes, mois):
    """Documentation retirée de la version publique."""
    from db.quittances_presentation import montant_signe_fr
    du_mois = [f for f in lignes if f['mois'] == mois]
    avant = [f for f in lignes if f['mois'] < mois and (not f['date_paiement'] or f['date_paiement'] >= f'{mois}-01')]
    if not du_mois and not avant:
        return None
    paye = sum(f['montant'] for f in du_mois + avant if f['date_paiement'])
    restant = sum(f['montant'] for f in du_mois + avant) - paye
    return {'titre': RUBRIQUE_DOCUMENT, 'lignes': [(f['nature'], f['montant']) for f in du_mois],
            'du_mois': sum(f['montant'] for f in du_mois), 'anterieurs': sum(f['montant'] for f in avant),
            'paye': paye, 'restant': restant, 'paye_du_mois': sum(f['montant'] for f in du_mois if f['date_paiement']),
            'phrase': f'Frais avancés restant dus : {montant_signe_fr(restant)}, hors loyer et charges.' if restant else ''}

def frais_du_document(id_locataire, mois):
    """Documentation retirée de la version publique."""
    if not id_locataire or not mois:
        return None
    return frais_du_mois(frais_du_locataire(id_locataire)[0], mois)

def cases_avec_frais(cases, frais):
    """Documentation retirée de la version publique."""
    if not cases or not frais:
        return cases
    anterieur = cases['solde_anterieur']
    ajoutes = dict(cases, periode=cases['periode'] + frais['du_mois'])
    if anterieur is None:
        return dict(ajoutes, total=cases['total'] + frais['du_mois'], regle=cases['regle'] + frais['paye_du_mois'])
    return dict(ajoutes, solde_anterieur=anterieur + frais['anterieurs'],
                total=cases['total'] + frais['du_mois'] + frais['anterieurs'],
                regle=cases['regle'] + frais['paye'], net=cases['net'] + frais['restant'])

def frais_payes_de_la_periode(debut, fin, id_societe=None, id_bien=None, conn=None):
    """Documentation retirée de la version publique."""
    if conn is None:
        with connexion_de_lecture() as lecture:
            return frais_payes_de_la_periode(debut, fin, id_societe, id_bien, lecture)
    requete = ("SELECT f.id, f.id_locataire, f.date_paiement, f.moyen, f.id_ligne_bancaire, d.montant, d.id_bien, "
               "b.adresse_complete AS bien FROM frais_avances f JOIN depenses d ON d.id_depense = f.id_depense "
               f"LEFT JOIN biens b ON b.id_bien = d.id_bien WHERE f.{_VIVANT} AND f.date_paiement BETWEEN ? AND ?")
    valeurs = [debut, fin]
    if id_societe:
        requete += " AND d.id_societe = ?"
        valeurs.append(id_societe)
    if id_bien:
        requete += " AND d.id_bien = ?"
        valeurs.append(id_bien)
    return [dict(ligne) for ligne in conn.execute(requete + " ORDER BY f.date_paiement, f.id", valeurs).fetchall()]

def libelle_du_frais_paye(f):
    """Documentation retirée de la version publique."""
    return LIBELLE_PAYE + (' (retenu sur le dépôt)' if f['moyen'] == MOYEN_DEPOT else '')

def depense_et_refus(conn, id_depense):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import CATEGORIE_FRAIS_AVANCES
    from db.is_taux_reduit import societe_a_l_is
    ligne = conn.execute("SELECT * FROM depenses WHERE id_depense = ?", (id_depense,)).fetchone()
    if ligne is None:
        return None, "Cette dépense n'existe pas."
    dep = dict(ligne)
    if dep.get('archive'):
        return dep, "Cette dépense est archivée : restaurez-la d'abord."
    if dep.get('id_facture_repartie'):
        return dep, ("Cette dépense est la part d'une facture répartie : saisissez la somme à demander comme une dépense "
                     "à part.")
    if dep.get('recuperable'):
        return dep, "Cette dépense est récupérable : elle passe par la régularisation des charges."
    if not dep.get('montant') or dep['montant'] <= 0:
        return dep, "Cette dépense n'a pas de montant : corrigez-la d'abord."
    if not (dep.get('id_bien') or '').strip():
        return dep, "Cette dépense n'est rattachée à aucun bien : rattachez-la d'abord au bien du locataire."
    if (dep.get('id_travaux') or '').strip():
        return dep, "Cette dépense paie un travail : retirez d'abord le lien « Travail payé » sur sa fiche."
    if frais_vivant(conn, id_depense) or dep.get('categorie') == CATEGORIE_FRAIS_AVANCES:
        return dep, "Cette dépense est déjà demandée à un locataire."
    societe = conn.execute("SELECT * FROM societes WHERE id_societe = ?", (dep.get('id_societe'),)).fetchone()
    if societe is not None and societe_a_l_is(dict(societe)):
        return dep, PHRASE_IS
    return dep, None

def refus_du_locataire(conn, dep, id_locataire, mois):
    """Documentation retirée de la version publique."""
    from db.loyer_du_bail import fiche_pour_mois
    from db.loyers import get_locataire_pour_avis, montants_appel_du_mois
    from db.quittances_presentation import mois_en_lettres
    from services.mention_decompte import (PHRASE_TVA as SOUMIS, PHRASE_TVA_A_RENSEIGNER as A_RENSEIGNER,
                                           refus_tva_du_locataire)
    loc = get_locataire_pour_avis(id_locataire)
    if not loc or loc.get('archive'):
        return "Ce locataire n'existe pas ou son dossier est archivé."
    loc = dict(loc)
    if loc.get('id_bien_affecte') != dep.get('id_bien'):
        return "Ce locataire n'occupe pas le bien de la dépense : choisissez un locataire de ce bien."
    if loc.get('periodicite_avis') == 'trimestriel':
        return ("L'avis de ce locataire est trimestriel : le logiciel n'y ajoute pas encore de frais avancé. Demandez la "
                "somme hors du logiciel.")
    tva = refus_tva_du_locataire(loc)[0]
    if tva == A_RENSEIGNER:
        return PHRASE_TVA_A_RENSEIGNER
    if tva:
        return PHRASE_TVA if tva == SOUMIS else PHRASE_TVA_NON_LUE
    try:
        appel = montants_appel_du_mois(fiche_pour_mois(conn, loc, mois), mois)
    except RefusMetier as refus:
        return message_pour_utilisateur(refus)
    if appel['raison'] == 'avant_entree':
        return f"Ce locataire n'est pas encore entré en {mois_en_lettres(mois)} : choisissez un mois à partir de son entrée."
    if appel['raison'] == 'apres_fin':
        return f"Ce locataire est parti avant {mois_en_lettres(mois)} : choisissez un mois où il occupait le bien."
    return ''

def _locataires_du_bien(conn, dep):
    return conn.execute("SELECT id_locataire, identite_complete FROM locataires WHERE id_bien_affecte = ? "
                        "AND COALESCE(archive, 0) = 0 ORDER BY identite_complete, id_locataire",
                        (dep.get('id_bien'),)).fetchall()

def locataires_possibles(conn, dep, mois):
    """Documentation retirée de la version publique."""
    return [(r['id_locataire'], r['identite_complete'] or r['id_locataire']) for r in _locataires_du_bien(conn, dep)
            if any(not refus_du_locataire(conn, dep, r['id_locataire'], m) for m in mois)]

def refus_sans_locataire(conn, dep, mois):
    """Documentation retirée de la version publique."""
    raisons = {}
    for r in _locataires_du_bien(conn, dep):
        refus = {refus_du_locataire(conn, dep, r['id_locataire'], m) for m in mois}
        if len(refus) == 1:
            raisons.update(dict.fromkeys(refus))
    return ' '.join(raisons) or "Aucun locataire n'occupait le bien de cette dépense pendant les mois proposés."

def _journal(conn, type_action, id_frais, id_societe, description, avant, apres, adresse_ip):
    conn.execute("INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres, "
                 "ip_source, est_automatique, id_societe) VALUES (?, 'frais_avances', ?, ?, ?, ?, ?, 0, ?)",
                 (type_action, str(id_frais), description, avant, apres, adresse_ip, id_societe))

def _vivant_ou_refus(conn, id_depense, id_frais):
    frais = frais_vivant(conn, id_depense)
    if frais is None or str(frais['id']) != str(id_frais):
        raise RefusMetier("Cette demande n'existe plus : rechargez la page.")
    return frais

def _libelle(dep, frais_nature):
    from helpers import montant_fr
    return f"{frais_nature}, {montant_fr(dep['montant'])}"

def demander(id_depense, id_locataire, mois, nature, garde, adresse_ip=''):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import CATEGORIE_FRAIS_AVANCES
    nature = re.sub(r'\s+', ' ', nature or '').strip()
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        dep, refus = depense_et_refus(conn, id_depense)
        if refus:
            raise RefusMetier(refus)
        if mois not in mois_proposes(dep['date_depense'], aujourd_hui()):
            raise RefusMetier("Choisissez un mois de loyer dans la liste.")
        refus = refus_du_locataire(conn, dep, id_locataire, mois)
        if refus:
            raise RefusMetier(refus)
        if not NATURE_MIN <= len(nature) <= NATURE_MAX:
            raise RefusMetier(f"Écrivez ce que le locataire doit rembourser, entre {NATURE_MIN} et {NATURE_MAX} caractères.")
        garde(conn, dep, dict(dep, categorie=CATEGORIE_FRAIS_AVANCES))
        conn.execute("UPDATE depenses SET categorie = ? WHERE id_depense = ?", (CATEGORIE_FRAIS_AVANCES, id_depense))
        id_frais = conn.execute(
            "INSERT INTO frais_avances (id_depense, id_locataire, mois, nature, categorie_avant, date_saisie) "
            "VALUES (?, ?, ?, ?, ?, ?)", (id_depense, id_locataire, mois, nature, dep.get('categorie') or '',
                                          datetime.now().isoformat(timespec='seconds'))).lastrowid
        _journal(conn, 'DEMANDER_FRAIS', id_frais, dep['id_societe'], f"Frais demandé au locataire : {_libelle(dep, nature)}.",
                 f"categorie={dep.get('categorie') or ''}", f"categorie={CATEGORIE_FRAIS_AVANCES}", adresse_ip)
    return id_frais

def annuler_demande(id_depense, id_frais, garde, adresse_ip=''):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        frais = _vivant_ou_refus(conn, id_depense, id_frais)
        if frais['date_paiement']:
            raise RefusMetier("Ce frais est noté payé : annulez d'abord le paiement.")
        dep = dict(conn.execute("SELECT * FROM depenses WHERE id_depense = ?", (id_depense,)).fetchone())
        garde(conn, dep, dict(dep, categorie=frais['categorie_avant']))
        maintenant = datetime.now().isoformat(timespec='seconds')
        conn.execute("UPDATE frais_avances SET date_annulation = ? WHERE id = ?", (maintenant, frais['id']))
        conn.execute("UPDATE depenses SET categorie = ? WHERE id_depense = ?", (frais['categorie_avant'], id_depense))
        _journal(conn, 'ANNULER_FRAIS', frais['id'], dep['id_societe'],
                 f"Demande de frais annulée : {_libelle(dep, frais['nature'])}.",
                 f"categorie={dep.get('categorie') or ''}", f"categorie={frais['categorie_avant']}", adresse_ip)

def noter_paiement(id_depense, id_frais, date_paiement, moyen, adresse_ip=''):
    """Documentation retirée de la version publique."""
    from db.regularisation_paiements import MOYENS
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        frais = _vivant_ou_refus(conn, id_depense, id_frais)
        if frais['date_paiement']:
            raise RefusMetier("Ce frais est déjà noté payé.")
        dep = dict(conn.execute("SELECT * FROM depenses WHERE id_depense = ?", (id_depense,)).fetchone())
        if not (date_paiement or '').strip():
            raise RefusMetier("Saisissez la date du paiement.")
        try:
            jour = date.fromisoformat(date_paiement.strip())
        except ValueError:
            raise RefusMetier("La date du paiement n'est pas lisible.") from None
        if jour > aujourd_hui():
            raise RefusMetier(f"La date du paiement ({jour:%d/%m/%Y}) est dans le futur.")
        if jour.isoformat() < str(dep['date_depense'])[:10]:
            raise RefusMetier("La date du paiement est avant la date de la dépense.")
        if moyen not in (*MOYENS, MOYEN_DEPOT):
            raise RefusMetier("Choisissez le moyen du paiement.")
        conn.execute("UPDATE frais_avances SET date_paiement = ?, moyen = ? WHERE id = ?",
                     (jour.isoformat(), moyen, frais['id']))
        _journal(conn, 'NOTER_PAIEMENT_FRAIS', frais['id'], dep['id_societe'],
                 f"Frais payé : {_libelle(dep, frais['nature'])}, le {jour:%d/%m/%Y} ({moyen}).",
                 "date_paiement=", f"date_paiement={jour.isoformat()}", adresse_ip)

def annuler_paiement(id_depense, id_frais, adresse_ip=''):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        frais = _vivant_ou_refus(conn, id_depense, id_frais)
        if not frais['date_paiement']:
            raise RefusMetier("Aucun paiement n'est noté pour ce frais.")
        if frais['id_ligne_bancaire']:
            if loyer_du_virement(conn, frais['id_ligne_bancaire']):
                raise RefusMetier(PHRASE_VIREMENT_PARTAGE)

            from db.rapprochement_loyers import SCORE_LIEN_ANNULE
            conn.execute("UPDATE releve_bancaire SET statut = 'Non rapproché', score_confiance = ? WHERE id_ligne = ? "
                         "AND NOT EXISTS (SELECT 1 FROM frais_avances f WHERE f.id_ligne_bancaire = ? AND f.id <> ? "
                         "AND f.date_annulation = '')",
                         (SCORE_LIEN_ANNULE, frais['id_ligne_bancaire'], frais['id_ligne_bancaire'], frais['id']))
        dep = dict(conn.execute("SELECT * FROM depenses WHERE id_depense = ?", (id_depense,)).fetchone())
        conn.execute("UPDATE frais_avances SET date_paiement = '', moyen = '', id_ligne_bancaire = '' WHERE id = ?",
                     (frais['id'],))
        _journal(conn, 'ANNULER_PAIEMENT_FRAIS', frais['id'], dep['id_societe'],
                 f"Paiement d'un frais annulé : {_libelle(dep, frais['nature'])}.",
                 f"date_paiement={frais['date_paiement']}", "date_paiement=", adresse_ip)

PHRASE_VIREMENT_PARTAGE = ("Ce paiement fait partie d'un virement qui paie aussi un loyer : défaites d'abord le "
                           "rapprochement de ce loyer.")

def loyer_du_virement(conn, id_ligne):
    """Documentation retirée de la version publique."""
    if not id_ligne:
        return ''
    loyer = conn.execute("SELECT f.id_transaction FROM releve_bancaire r JOIN flux_financiers f "
                         "ON f.id_transaction IN (r.id_transaction, r.id_transaction_matched) WHERE r.id_ligne = ?",
                         (id_ligne,)).fetchone()
    return loyer[0] if loyer else ''

def liberer_les_frais_des_lignes(conn, ids_lignes, adresse_ip=''):
    """Documentation retirée de la version publique."""
    ids = list(ids_lignes)
    if not ids:
        return
    lus = conn.execute("SELECT f.id, f.date_paiement, d.id_societe FROM frais_avances f JOIN depenses d "
                       "ON d.id_depense = f.id_depense WHERE f.date_annulation = '' AND f.id_ligne_bancaire IN "
                       f"({','.join('?' * len(ids))}) ORDER BY f.id", ids).fetchall()
    for f in lus:
        conn.execute("UPDATE frais_avances SET date_paiement = '', moyen = '', id_ligne_bancaire = '' WHERE id = ?", (f['id'],))
        _journal(conn, 'ANNULER_PAIEMENT_FRAIS', f['id'], f['id_societe'], "Paiement d'un frais annulé avec son loyer.",
                 f"date_paiement={f['date_paiement']}", "date_paiement=", adresse_ip)

def refus_geste_frais(dep, saisie=None, geste='modifier'):
    """Documentation retirée de la version publique."""
    if not dep:
        return False
    with connexion_de_lecture() as conn:
        if frais_vivant(conn, dep.get('id_depense')) is None:
            return False
    if geste != 'modifier':
        return True
    from helpers import euros_to_cents_ou_none
    saisie = saisie or {}
    if 'montant' in saisie and euros_to_cents_ou_none(saisie['montant']) != int(dep.get('montant') or 0):
        return True
    return any(champ in saisie and (saisie[champ] or '').strip() != (dep.get(champ) or '').strip()
               for champ in ('date_depense', 'id_bien', 'id_societe', 'categorie'))
