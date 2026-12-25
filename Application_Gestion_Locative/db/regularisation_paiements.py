"""Documentation retirée de la version publique."""
from datetime import date, datetime

from db.core import connexion_de_lecture, get_db_context
from db.depot_virements import total_vire
from services.refus_metier import RefusMetier

MIGRATION_ID = '20261224_regularisation_paiements'
MOYENS = ('Virement', 'Chèque', 'Espèces', 'Prélèvement')
RETENUE_CONTIENT_DEJA = ("La retenue sur le dépôt contient déjà cette régularisation. Si le locataire vous l'a aussi payée, "
                         "corrigez d'abord la retenue.")
RETENUE_TIENT_DEJA = "La retenue sur le dépôt tient déjà compte de ce trop-perçu."
CORRIGEZ_RESTITUTION = "Corrigez d'abord la restitution du dépôt."
_CASES = ('retenue_loyers', 'retenue_degradations', 'retenue_nettoyage', 'retenue_autres')

SQL_PORTE_UN_PAIEMENT = ("EXISTS (SELECT 1 FROM regularisation_paiements p "
                         "WHERE p.id_reg = r.id_reg AND p.date_annulation = '')")

class VirementPartage(RefusMetier):
    """Documentation retirée de la version publique."""

    def __init__(self, message, id_transaction):
        super().__init__(message)
        self.id_transaction = id_transaction

def sql_montant_pour_les_loyers(alias):
    """Documentation retirée de la version publique."""

    return (f"(COALESCE({alias}.montant - (SELECT SUM(p.montant) FROM regularisation_paiements p WHERE p.id_ligne_bancaire = "
            f"{alias}.id_ligne AND p.sens = 'recu' AND p.date_annulation = ''), {alias}.montant) - "
            "COALESCE((SELECT SUM(d.montant) FROM frais_avances fa JOIN depenses d ON d.id_depense = fa.id_depense "
            f"WHERE fa.id_ligne_bancaire = {alias}.id_ligne AND fa.date_annulation = ''), 0))")

SQL_PART_DE_R = sql_montant_pour_les_loyers('r')
SQL_PART_DU_RELEVE = sql_montant_pour_les_loyers('releve_bancaire')

def migrer_regularisation_paiements(conn):
    """Documentation retirée de la version publique."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS regularisation_paiements (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            id_reg            TEXT NOT NULL,
            date_paiement     TEXT NOT NULL,
            sens              TEXT NOT NULL CHECK (sens IN ('recu','rendu')),
            montant           INTEGER NOT NULL CHECK (montant > 0),
            moyen             TEXT NOT NULL DEFAULT '',
            id_ligne_bancaire TEXT,
            notes             TEXT NOT NULL DEFAULT '',
            date_saisie       TEXT NOT NULL DEFAULT '',
            date_annulation   TEXT NOT NULL DEFAULT ''
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_regularisation_paiements_dossier "
                 "ON regularisation_paiements(id_reg)")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_regularisation_paiements_ligne "
                 "ON regularisation_paiements(id_ligne_bancaire) "
                 "WHERE id_ligne_bancaire IS NOT NULL AND date_annulation = ''")

def restes_a_payer(ids, conn=None, jusqu_a=None):
    """Documentation retirée de la version publique."""
    ids = list(ids)
    if not ids:
        return {}
    if conn is None:
        with connexion_de_lecture() as lecture:
            return restes_a_payer(ids, lecture, jusqu_a)
    marques = ','.join('?' * len(ids))
    lignes = conn.execute(
        "SELECT r.id_reg AS dossier, r.ecart AS ecart, p.id, p.date_paiement, p.sens, p.montant, p.moyen, "
        "p.id_ligne_bancaire, p.notes FROM regularisations_charges r "
        "LEFT JOIN regularisation_paiements p ON p.id_reg = r.id_reg AND p.date_annulation = '' "
        "AND (? IS NULL OR p.date_paiement <= ?) "
        f"WHERE r.id_reg IN ({marques}) ORDER BY p.date_paiement, p.id", (jusqu_a, jusqu_a, *ids)).fetchall()
    restes = {}
    for ligne in lignes:
        ligne = dict(ligne)
        lu = restes.setdefault(ligne.pop('dossier'), {'ecart': int(ligne['ecart'] or 0), 'recus': 0, 'rendus': 0,
                                                      'paiements': []})
        del ligne['ecart']
        if ligne['id'] is not None:
            lu['recus' if ligne['sens'] == 'recu' else 'rendus'] += ligne['montant']
            lu['paiements'].append(ligne)
    for lu in restes.values():
        lu['reste'] = lu['ecart'] - lu['recus'] + lu['rendus']
    return restes

def reste_a_payer(id_reg, jusqu_a=None, conn=None):
    """Documentation retirée de la version publique."""
    return restes_a_payer([id_reg], conn, jusqu_a).get(id_reg)

def paiements_de_la_periode(debut, fin, id_societe=None, id_bien=None, conn=None):
    """Documentation retirée de la version publique."""
    if conn is None:
        with connexion_de_lecture() as lecture:
            return paiements_de_la_periode(debut, fin, id_societe, id_bien, lecture)
    requete = ("SELECT p.id, p.id_reg, p.date_paiement, p.sens, p.montant, p.id_ligne_bancaire, r.annee, r.id_locataire, "
               "l.identite_complete AS locataire, b.id_bien, b.adresse_complete AS bien "
               "FROM regularisation_paiements p JOIN regularisations_charges r ON r.id_reg = p.id_reg "
               "JOIN locataires l ON l.id_locataire = r.id_locataire JOIN biens b ON b.id_bien = l.id_bien_affecte "
               "WHERE p.date_annulation = '' AND p.date_paiement BETWEEN ? AND ?")
    valeurs = [debut, fin]
    if id_societe:
        requete += " AND b.id_societe = ?"
        valeurs.append(id_societe)
    if id_bien:
        requete += " AND b.id_bien = ?"
        valeurs.append(id_bien)
    return [dict(ligne) for ligne in conn.execute(requete + " ORDER BY p.date_paiement, p.id", valeurs).fetchall()]

def recus_et_rendus(paiements):
    """Documentation retirée de la version publique."""
    return tuple(sum(p['montant'] for p in paiements if p['sens'] == sens) for sens in ('recu', 'rendu'))

def libelle_du_paiement(p):
    """Documentation retirée de la version publique."""
    return (f"Régularisation de charges {p['annee']} {'payée' if p['sens'] == 'recu' else 'rendue'}"
            + (f" - {p['locataire'].strip()}" if (p['locataire'] or '').strip() else ''))

def _date_fr(iso):
    return date.fromisoformat(iso).strftime('%d/%m/%Y')

def phrase_du_reste(lu):
    """Documentation retirée de la version publique."""
    from helpers import montant_fr
    if not lu['paiements']:
        return ''
    reste, net = lu['reste'], lu['recus'] - lu['rendus']
    dernier = _date_fr(lu['paiements'][-1]['date_paiement'])
    if reste == 0:
        if lu['ecart'] == 0:
            return ''
        return f"{'Payé' if lu['ecart'] > 0 else 'Rendu'} en entier le {dernier}"
    if net > 0:
        if reste < 0:
            return f"Payé en trop : {montant_fr(-reste)} à rendre"
        return f"Payé {montant_fr(net)} le {dernier}, reste {montant_fr(reste)}"
    if net < 0:
        if reste > 0:
            return f"Rendu en trop : {montant_fr(reste)} à payer"
        return f"Rendu {montant_fr(-net)} le {dernier}, reste {montant_fr(-reste)}"
    return ''

def geste_possible(reg, lu):
    """Documentation retirée de la version publique."""
    if reg.get('statut') != 'Régularisé' or not lu['reste']:
        return ''
    return 'Noter le paiement' if lu['reste'] > 0 else 'Noter le remboursement'

def avec_paiements(regs):
    """Documentation retirée de la version publique."""
    restes = restes_a_payer([r['id_reg'] for r in regs])
    for reg in regs:
        lu = restes[reg['id_reg']]
        reg.update(paiement_phrase=phrase_du_reste(lu), paiement_geste=geste_possible(reg, lu),
                   paiement_page=bool(lu['paiements']), paiement_solde=False)
    partis = _annees_des_partis_avec_retenue([r['id_locataire'] for r in regs if r['paiement_geste']])
    for reg in regs:
        if reg['paiement_geste'] and partis.get(reg['id_locataire']) == reg['annee']:
            reg.update(paiement_geste='', paiement_solde=True)
    return regs

def _annees_des_partis_avec_retenue(ids_locataires):
    """Documentation retirée de la version publique."""
    if not ids_locataires:
        return {}
    marques = ','.join('?' * len(ids_locataires))
    with connexion_de_lecture() as conn:
        lignes = conn.execute(
            "SELECT l.id_locataire, COALESCE((SELECT h.date_fin FROM historique_occupation h WHERE h.id_locataire = l.id_locataire "
            "AND h.date_fin IS NOT NULL AND h.date_fin != '' ORDER BY h.id DESC LIMIT 1), NULLIF(r.date_remise_cles, ''), "
            "l.date_expiration_bail) AS depart FROM locataires l JOIN restitutions_dg r ON r.rowid = "
            "(SELECT MAX(rowid) FROM restitutions_dg WHERE id_locataire = l.id_locataire) "
            f"WHERE l.id_locataire IN ({marques}) AND l.statut_locataire = 'Sorti' AND COALESCE(r.retenue_loyers, 0) != 0",
            tuple(ids_locataires)).fetchall()
    return {ligne['id_locataire']: int(ligne['depart'][:4]) for ligne in lignes if (ligne['depart'] or '')[:4].isdigit()}

def plafond_apres_retenue(total_du, reste, restitution, question_ouverte, vire=0):
    """Documentation retirée de la version publique."""
    if not restitution or not reste:
        return None, ''
    try:
        cases = [int(restitution.get(c) or 0) for c in _CASES]
        depot = int(restitution.get('montant_dg') or restitution.get('depot_initial') or 0)
        sure = depot - int(restitution.get('montant_restitue') or 0) == sum(cases) and not question_ouverte
    except (TypeError, ValueError):
        sure = False
    if not sure:
        return 0, CORRIGEZ_RESTITUTION
    if not cases[0]:
        return None, ''
    net = int(total_du) + reste - (cases[0] - min(vire, cases[0]))
    return (max(0, net), RETENUE_CONTIENT_DEJA) if reste > 0 else (max(0, -net), RETENUE_TIENT_DEJA)

def limite_du_depot(id_locataire, annee, reste):
    """Documentation retirée de la version publique."""
    from db.operations import calculer_solde_tout_compte, date_sortie_proposee
    from services.annees_regularisation import est_parti
    if not est_parti(id_locataire):
        return None, ''
    with connexion_de_lecture() as conn:
        restitution = conn.execute("SELECT * FROM restitutions_dg WHERE id_locataire = ? ORDER BY rowid DESC LIMIT 1",
                                   (id_locataire,)).fetchone()
    if restitution is None:
        return None, ''
    stc = calculer_solde_tout_compte(id_locataire, date_sortie_proposee(id_locataire))
    if stc['regularisation']['annee'] != int(annee):
        return None, ''
    return plafond_apres_retenue(stc['bilan_flux']['total_du'], reste, dict(restitution), stc['synthese']['question'],
                                 vire=total_vire(dict(restitution)))

def versement_deja_sur_un_loyer(id_locataire, reste):
    """Documentation retirée de la version publique."""
    if reste <= 0:
        return 0
    from db.ventilation_loyers import sommes_dues_locataire
    sommes = sommes_dues_locataire(id_locataire)
    return reste if sommes and sommes['credit'] == reste else 0

def phrase_a_confirmer(id_locataire, annee_regul, paiements):
    """Documentation retirée de la version publique."""
    with connexion_de_lecture() as conn:
        constat = conn.execute(
            "SELECT annee FROM constats_charges_non_recuperees WHERE id_locataire = ? AND motif = 'depart' AND montant > 0 "
            "AND COALESCE(archive, 0) = 0 AND annee >= ? ORDER BY annee LIMIT 1", (id_locataire, annee_regul)).fetchone()
    if constat is None:
        return ''
    tardifs = [p['date_paiement'] for p in paiements
               if p['sens'] == 'recu' and p['date_paiement'] > f"{constat['annee']}-12-31"]
    if not tardifs:
        return ''
    return (f"Cette somme a été déduite en {constat['annee']}. Son traitement fiscal en {min(tardifs)[:4]} est à confirmer par "
            "votre cabinet.")

def phrase_des_annees_anciennes(id_locataire, annee_depart):
    """Documentation retirée de la version publique."""
    from db.depot_garantie import regularisation_arretee
    from helpers import montant_fr
    with connexion_de_lecture() as conn:
        regs = conn.execute(
            "SELECT id_reg, annee FROM regularisations_charges WHERE id_locataire = ? AND (archive = 0 OR archive IS NULL) "
            "AND annee < ? ORDER BY annee", (id_locataire, annee_depart)).fetchall()
    restes = restes_a_payer([r['id_reg'] for r in regs])
    dites = []
    for r in regs:
        reste = restes[r['id_reg']]['reste']
        if reste and regularisation_arretee(id_locataire, r['annee']):
            somme = montant_fr(reste) if reste > 0 else f"{montant_fr(-reste)} à lui rendre"
            dites.append(f"{r['annee']} ({somme})")
    if not dites:
        return ''
    return f"Régularisations plus anciennes, pas dans ce solde. Reste sans paiement noté : {', '.join(dites)}."

def dossier_et_refus(conn, id_reg):
    """Documentation retirée de la version publique."""
    from db.depot_garantie import regularisation_arretee
    from services.mention_decompte import refus_tva_du_locataire
    reg = conn.execute(
        "SELECT r.*, l.identite_complete, b.id_societe FROM regularisations_charges r "
        "LEFT JOIN locataires l ON l.id_locataire = r.id_locataire "
        "LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte WHERE r.id_reg = ?", (id_reg,)).fetchone()
    if reg is None:
        return None, "Cette régularisation n'existe pas."
    reg = dict(reg)
    if reg['archive'] not in (0, None, ''):
        return reg, "Cette régularisation est archivée."
    if not regularisation_arretee(reg['id_locataire'], reg['annee']):
        return reg, "Arrêtez d'abord la régularisation : son statut doit être « Régularisé »."
    return reg, refus_tva_du_locataire({'id_locataire': reg['id_locataire']})[0]

def phrase_reste_nul(lu):
    if not lu['ecart']:
        return "Il n'y a rien à payer."
    if lu['ecart'] < 0:
        return "Ce trop-perçu est déjà rendu en entier."
    return "Cette régularisation est déjà payée en entier."

def _lire_montant(saisie):
    from helpers import centimes_saisis_ou_none, raison_montant_illisible
    if not saisie.strip():
        raise RefusMetier("Saisissez le montant en euros.")
    centimes = centimes_saisis_ou_none(saisie)
    if centimes is None:
        raise RefusMetier(raison_montant_illisible(saisie) or f"Le montant « {saisie.strip()} » n'est pas lisible.")
    if centimes <= 0:
        raise RefusMetier("Le montant doit être supérieur à zéro.")
    return centimes

def _lire_date(saisie, annee, aujourd_hui):
    """Documentation retirée de la version publique."""
    if not saisie.strip():
        raise RefusMetier("Saisissez la date du paiement.")
    try:
        jour = date.fromisoformat(saisie.strip())
    except ValueError:
        raise RefusMetier("La date du paiement n'est pas lisible.") from None
    if jour > aujourd_hui:
        raise RefusMetier(f"La date du paiement ({jour:%d/%m/%Y}) est dans le futur.")
    if jour.year < annee:
        raise RefusMetier("La date du paiement est avant l'année de la régularisation.")
    return jour.isoformat()

def _journal(conn, type_action, reg, description, avant, apres, adresse_ip):
    conn.execute("INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres, "
                 "ip_source, est_automatique, id_societe) VALUES (?, 'regularisation', ?, ?, ?, ?, ?, 0, ?)",
                 (type_action, reg['id_reg'], description, avant, apres, adresse_ip, reg['id_societe']))

def _libelle(sens, centimes, jour_iso):
    from helpers import montant_fr
    return f"{montant_fr(centimes)} {'reçus' if sens == 'recu' else 'rendus'} le {_date_fr(jour_iso)}"

def inscrire_paiement(conn, id_reg, reste_affiche, lire_montant, lire_le_reste, adresse_ip='', id_ligne=None):
    """Documentation retirée de la version publique."""
    from helpers import montant_fr
    reg, refus = dossier_et_refus(conn, id_reg)
    if refus:
        raise RefusMetier(refus)
    lu = reste_a_payer(id_reg, conn=conn)
    reste = lu['reste']
    if reste_affiche is not None and reste_affiche != str(reste):
        raise RefusMetier("Le reste a changé depuis l'affichage : relisez, rien n'a été enregistré.")
    if not reste:
        raise RefusMetier(phrase_reste_nul(lu))
    centimes = lire_montant()
    if centimes > abs(reste):
        raise RefusMetier(f"Il reste {montant_fr(abs(reste))} à {'payer' if reste > 0 else 'rendre'}.")
    plafond, deja = limite_du_depot(reg['id_locataire'], reg['annee'], reste)
    if plafond is not None and centimes > plafond:
        raise RefusMetier(deja)
    jour, moyen, notes = lire_le_reste(int(reg['annee'] or 0))
    sens = 'recu' if reste > 0 else 'rendu'
    id_paiement = conn.execute(
        "INSERT INTO regularisation_paiements (id_reg, date_paiement, sens, montant, moyen, notes, date_saisie, "
        "id_ligne_bancaire) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (id_reg, jour, sens, centimes, moyen, notes, datetime.now().isoformat(timespec='seconds'), id_ligne)).lastrowid
    apres = reste_a_payer(id_reg, conn=conn)['reste']
    _journal(conn, 'NOTER_PAIEMENT', reg, f"Régularisation : {_libelle(sens, centimes, jour)} ({moyen}).",
             f"reste={reste}", f"reste={apres}", adresse_ip)
    return id_paiement

def noter_paiement(id_reg, montant, date_paiement, moyen, notes, reste_affiche, adresse_ip=''):
    """Documentation retirée de la version publique."""
    def lire_le_reste(annee):
        jour = _lire_date(date_paiement, annee, date.today())
        if moyen not in MOYENS:
            raise RefusMetier("Choisissez le moyen du paiement.")
        return jour, moyen, notes.strip()

    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        return inscrire_paiement(conn, id_reg, reste_affiche, lambda: _lire_montant(montant), lire_le_reste, adresse_ip)

def annuler_paiement(id_reg, id_paiement, adresse_ip=''):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        p = conn.execute("SELECT * FROM regularisation_paiements WHERE id = ? AND id_reg = ?",
                         (id_paiement, id_reg)).fetchone()
        if p is None:
            raise RefusMetier("Ce paiement n'existe pas.")
        if p['date_annulation']:
            raise RefusMetier("Ce paiement est déjà retiré.")
        if p['id_ligne_bancaire']:
            _refuser_la_part_d_un_loyer(conn, p['id_ligne_bancaire'])
        _retirer(conn, p, adresse_ip)
        if p['id_ligne_bancaire']:
            from db.rapprochement_loyers import SCORE_LIEN_ANNULE
            conn.execute("UPDATE releve_bancaire SET statut = 'Non rapproché', score_confiance = ? WHERE id_ligne = ?",
                         (SCORE_LIEN_ANNULE, p['id_ligne_bancaire']))

def _refuser_la_part_d_un_loyer(conn, id_ligne):
    """Documentation retirée de la version publique."""
    from db.rapprochement_loyers import _de, libelle_mois
    loyer = conn.execute("SELECT f.id_transaction, f.mois_facturation FROM releve_bancaire r JOIN flux_financiers f "
                         "ON f.id_transaction IN (r.id_transaction, r.id_transaction_matched) WHERE r.id_ligne = ?",
                         (id_ligne,)).fetchone()
    if loyer:
        raise VirementPartage(f"Ce virement paie aussi le loyer {_de(libelle_mois(loyer['mois_facturation']))} : annulez le "
                              "rapprochement de ce loyer, les deux parts seront retirées.", loyer['id_transaction'])

def _retirer(conn, p, adresse_ip):
    """Documentation retirée de la version publique."""
    reg, _ = dossier_et_refus(conn, p['id_reg'])
    maintenant = datetime.now().isoformat(timespec='seconds')
    conn.execute("UPDATE regularisation_paiements SET date_annulation = ? WHERE id = ?", (maintenant, p['id']))
    _journal(conn, 'ANNULER_PAIEMENT', reg or {'id_reg': p['id_reg'], 'id_societe': None},
             f"Paiement de régularisation retiré : {_libelle(p['sens'], p['montant'], p['date_paiement'])}.",
             "date_annulation=", f"date_annulation={maintenant}", adresse_ip)

def retirer_les_paiements_des_lignes(conn, ids_lignes, adresse_ip=''):
    """Documentation retirée de la version publique."""
    ids = list(ids_lignes)
    if not ids:
        return 0
    paiements = conn.execute("SELECT * FROM regularisation_paiements WHERE date_annulation = '' AND id_ligne_bancaire IN "
                             f"({','.join('?' * len(ids))}) ORDER BY id", ids).fetchall()
    for p in paiements:
        _retirer(conn, p, adresse_ip)

    from db.frais_avances import liberer_les_frais_des_lignes
    liberer_les_frais_des_lignes(conn, ids, adresse_ip)
    return len(paiements)

def archiver_dossier_sans_paiement(id_reg):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        if conn.execute("SELECT 1 FROM regularisations_charges r WHERE r.id_reg = ? AND " + SQL_PORTE_UN_PAIEMENT,
                        (id_reg,)).fetchone():
            raise RefusMetier("Retirez d'abord le paiement noté.")
        conn.execute("UPDATE regularisations_charges SET archive = 1, date_archive = ? WHERE id_reg = ?",
                     (datetime.now().isoformat(), id_reg))
