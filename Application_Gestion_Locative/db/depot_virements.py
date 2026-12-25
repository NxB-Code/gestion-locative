"""Documentation retirée de la version publique."""
import logging
from datetime import date, datetime

from dateutil.relativedelta import relativedelta

from db import core as _core
from services.refus_metier import RefusMetier, message_pour_utilisateur

MIGRATION_ID = '20261224_depot_virements'
CASE_MAL_NOTEE = 'somme_mal_notee'
RIEN_A_RENDRE = "Il n'y a rien à rendre au titre du dépôt."
PAS_RESTITUE = "Ce virement se note sur un dépôt « Restitué »."
RETIREZ_D_ABORD = "Retirez d'abord le virement du reste."
COCHEZ_LA_CASE = ("Rien n'a été enregistré : ce dépôt est « Restitué ». Pour changer la somme rendue, sa date ou le statut, cochez "
                  "« La somme virée ce jour-là était mal notée ».")
SAISIE_REMPLACEE = ("Rien n'a été enregistré : cette page avait déjà été envoyée, puis une saisie plus récente l'a remplacée. Rouvrez la page "
                    "pour corriger.")
DATE_INCONNUE = "Date d'approbation des comptes inconnue : le délai du reste n'est pas vérifié."
SOLDE_INCALCULABLE = "Le solde n'a pas pu être calculé : le reste à rendre n'est pas connu."
_CASES = ('retenue_loyers', 'retenue_degradations', 'retenue_nettoyage', 'retenue_autres')

def migrer_depot_virements(conn):
    """Documentation retirée de la version publique."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS depot_virements (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            id_locataire     TEXT NOT NULL,
            montant          INTEGER NOT NULL CHECK (montant > 0),
            date_virement    TEXT NOT NULL,
            date_approbation TEXT NOT NULL DEFAULT '',
            date_saisie      TEXT NOT NULL DEFAULT '',
            date_annulation  TEXT NOT NULL DEFAULT '',
            annee_regularisation INTEGER,
            part_provision   INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_depot_virements_locataire ON depot_virements(id_locataire)")

def _aujourdhui():
    """Documentation retirée de la version publique."""
    return date.today()

def _jour(texte):
    try:
        return date.fromisoformat(str(texte or '').strip()[:10])
    except ValueError:
        return None

def _fr(jour):
    return jour.strftime('%d/%m/%Y')

def virements_actifs(rest, conn=None):
    """Documentation retirée de la version publique."""
    id_locataire = (rest or {}).get('id_locataire')
    if not id_locataire:
        return []
    requete = ("SELECT * FROM depot_virements WHERE id_locataire = ? AND date_annulation = '' AND date_virement >= ? "
               "ORDER BY date_virement, id")
    valeurs = (id_locataire, rest.get('date_remise_cles') or '')
    lignes = conn.execute(requete, valeurs).fetchall() if conn is not None else _core.fetchall(requete, valeurs)
    lus = [dict(ligne) for ligne in lignes]
    for v in lus:
        jour = _jour(v['date_virement'])
        v['le'] = _fr(jour) if jour else v['date_virement']
    return lus

def total_vire(rest):
    """Documentation retirée de la version publique."""
    if not rest or rest.get('statut') != 'Restitué':
        return 0
    return sum(v['montant'] for v in virements_actifs(rest))

def vire_hors_provision(rest, conn=None):
    """Documentation retirée de la version publique."""
    if not rest or rest.get('statut') != 'Restitué':
        return 0
    return sum(v['montant'] - v['part_provision'] for v in virements_actifs(rest, conn))

def provision_du_jour(rest):
    """Documentation retirée de la version publique."""
    from db.depot_garantie import plafond_de_provision
    dite = int(rest.get('provision_dite') or 0)
    if not dite:
        return 0
    return max(0, min(dite, plafond_de_provision(rest)) - sum(v['part_provision'] for v in virements_actifs(rest)))

def restitution_a_ce_jour(rest):
    """Documentation retirée de la version publique."""
    vire = total_vire(rest)
    if not vire:
        return rest
    try:
        loyers, rendu = int(rest.get('retenue_loyers') or 0), int(rest.get('montant_restitue') or 0)
    except (TypeError, ValueError):
        return rest
    vire = min(vire, max(0, loyers))
    return dict(rest, retenue_loyers=loyers - vire, montant_restitue=rendu + vire, provision_dite=provision_du_jour(rest))

def _fiche(id_locataire):
    return _core.fetchone("SELECT statut_locataire, date_entree_bail, id_bien_affecte FROM locataires WHERE id_locataire = ?",
                          (id_locataire,)) or {}

def _ancien_sejour(rest, fiche):
    """Documentation retirée de la version publique."""
    return (fiche.get('statut_locataire') != 'Sorti'
            and '' < (rest.get('date_remise_cles') or '') < (fiche.get('date_entree_bail') or ''))

def derniere_restitution(id_locataire):
    """Documentation retirée de la version publique."""
    rest = _core.fetchone("SELECT * FROM restitutions_dg WHERE id_locataire = ? ORDER BY rowid DESC LIMIT 1", (id_locataire,))
    if not rest or _ancien_sejour(rest, _fiche(id_locataire)):
        return None
    return dict(rest)

def reste_au_depot(rest, stc):
    """Documentation retirée de la version publique."""
    from db.depot_garantie import excedent_loyers, regularisation_arretee
    from db.regularisation_paiements import CORRIGEZ_RESTITUTION
    if not rest or rest.get('statut') != 'Restitué':
        return 0, PAS_RESTITUE
    manque = stc.get('mois_manquants') or {}
    if manque.get('refus'):
        return 0, manque['refus']
    if manque.get('manquants'):
        return 0, "Un loyer dû avant la sortie n'est pas créé : créez-le depuis le bilan, ou indiquez qu'aucun loyer n'est dû."
    if (stc.get('synthese') or {}).get('question'):
        return 0, stc['synthese']['question']
    try:
        depot = int(rest.get('montant_dg') or rest.get('depot_initial') or 0)
        if depot - int(rest.get('montant_restitue') or 0) != sum(int(rest.get(c) or 0) for c in _CASES):
            return 0, CORRIGEZ_RESTITUTION
    except (TypeError, ValueError):
        return 0, CORRIGEZ_RESTITUTION
    regul = stc.get('regularisation') or {}
    montant = int(regul.get('montant_regul') or 0)
    arretee = bool(montant) and regularisation_arretee(rest['id_locataire'], regul.get('annee'))
    return excedent_loyers(restitution_a_ce_jour(rest), stc['bilan_flux']['total_du'], montant, arretee, False), ''

def _solde(id_locataire):
    from db.operations import calculer_solde_tout_compte, date_sortie_proposee
    return calculer_solde_tout_compte(id_locataire, date_sortie_proposee(id_locataire))

def _etat(id_locataire):
    """Documentation retirée de la version publique."""
    rest = derniere_restitution(id_locataire)
    if not rest or rest.get('statut') != 'Restitué':
        return rest, None, 0, PAS_RESTITUE
    stc = _solde(id_locataire)
    return (rest, stc, *reste_au_depot(rest, stc))

def _annee_arretee(id_locataire, stc):
    """Documentation retirée de la version publique."""
    from db.depot_garantie import regularisation_arretee
    annee = (stc.get('regularisation') or {}).get('annee')
    return int(annee) if annee and regularisation_arretee(id_locataire, annee) else None

def reste_du_depot(id_locataire):
    """Documentation retirée de la version publique."""
    return _etat(id_locataire)[2]

def assemblee_de_l_exercice(rest):
    """Documentation retirée de la version publique."""
    depart = (rest or {}).get('date_remise_cles') or ''
    if not depart:
        return ''
    from db.copro_lectures import date_d_approbation_des_comptes
    jour = _jour(date_d_approbation_des_comptes(rest['id_locataire'], depart))
    cles = _jour(depart)
    return jour.isoformat() if jour and cles and cles <= jour <= _aujourdhui() else ''

def phrase_du_retard(rest, reste, virements):
    """Documentation retirée de la version publique."""
    from db import loyers as _loyers
    from db.depot_garantie import _regime_hors_loi_89
    if not (reste or virements) or _regime_hors_loi_89(rest['id_locataire']):
        return ''
    donnees = [v['date_approbation'] for v in sorted(virements, key=lambda v: v['id']) if v['date_approbation']]
    assemblee = _jour(donnees[-1] if donnees else assemblee_de_l_exercice(rest))
    if assemblee is None:
        return DATE_INCONNUE
    limite = assemblee + relativedelta(months=1)
    fin = _aujourdhui() if reste else _jour(virements[-1]['date_virement'])
    if fin is None or fin <= limite:
        return f"Reste à rendre avant le {_fr(limite)}." if reste else ''
    premier = _jour(rest.get('date_restitution'))

    if premier and premier > limite:
        mois = 0
        while premier + relativedelta(months=mois) < fin:
            mois += 1
    else:
        mois = _loyers.compter_periodes_retard_dg(assemblee, fin, True)
    if not mois:
        return ''
    debut = "Reste à rendre depuis le" if reste else "Reste rendu après le"
    cles = _jour(rest.get('date_remise_cles'))
    loyer = _loyers._get_loyer_hc_locataire(rest['id_locataire'], cles) if cles else None
    if not loyer or int(loyer) <= 0:
        return f"{debut} {_fr(limite)} : majoration possible."
    from helpers import montant_fr
    return f"{debut} {_fr(limite)} : majoration possible, {montant_fr((int(loyer) * mois + 5) // 10)} au plus."

def ecran_du_depot(id_locataire, stc=None):
    """Documentation retirée de la version publique."""
    rest = derniere_restitution(id_locataire)
    if not rest or rest.get('statut') != 'Restitué':
        return None
    reste, refus, solde = 0, '', None
    from db.dates_sortie import refus_des_dates
    try:
        if refus_des_dates(id_locataire):
            refus = SOLDE_INCALCULABLE
        else:
            stc = stc or _solde(id_locataire)
            reste, refus = reste_au_depot(rest, stc)
            solde = stc['synthese']['solde_final']
    except RefusMetier as illisible:
        refus = message_pour_utilisateur(illisible)
    except Exception:
        logging.error("Dépôt : solde non calculé pour %s", id_locataire, exc_info=True)
        reste, refus, solde = 0, SOLDE_INCALCULABLE, None
    virements = virements_actifs(rest)

    gardee = min(reste, int(stc['retenues_dg'].get('provision_gardee') or 0)) if reste else 0
    attend = not refus and (_annee_arretee(id_locataire, stc) or
                            (reste == gardee if reste else any(v['part_provision'] or v['annee_regularisation'] for v in virements)))
    phrase = ''
    if solde and solde > 0 and _jour(rest.get('date_restitution')):
        from helpers import montant_fr
        phrase = (f"Dépôt rendu le {_fr(_jour(rest['date_restitution']))}. "
                  f"Il reste {montant_fr(solde)} à rendre au locataire.")
    return {'rest': rest, 'reste': reste, 'propose': reste - gardee or (0 if phrase else reste), 'refus': refus,
            'virements': virements, 'phrase': phrase,
            'incalculable': refus == SOLDE_INCALCULABLE,
            'retard': phrase_du_retard(rest, reste, virements) if attend else '',
            'aujourdhui': _aujourdhui().isoformat(), 'date_approbation': assemblee_de_l_exercice(rest)}

def virements_des_documents(rest):
    """Documentation retirée de la version publique."""
    virements = virements_actifs(rest) if rest and rest.get('statut') == 'Restitué' else []
    if not virements:
        return None
    vire = sum(v['montant'] for v in virements)
    premier = _jour(rest.get('date_restitution'))
    return {'virements': virements, 'vire': vire, 'total': int(rest.get('montant_restitue') or 0) + vire,
            'premier_le': _fr(premier) if premier else ''}

def virements_de_la_liste():
    """Documentation retirée de la version publique."""
    lignes = _core.fetchall(
        "SELECT r.id_restitution, v.montant, v.date_virement FROM restitutions_dg r JOIN depot_virements v "
        "ON v.id_locataire = r.id_locataire AND v.date_annulation = '' AND v.date_virement >= COALESCE(r.date_remise_cles, '') "
        "WHERE r.statut = 'Restitué' AND r.rowid IN (SELECT MAX(rowid) FROM restitutions_dg GROUP BY id_locataire) "
        "ORDER BY v.date_virement, v.id")
    par_ligne = {}
    for ligne in lignes:
        jour = _jour(ligne['date_virement'])
        par_ligne.setdefault(ligne['id_restitution'], []).append(
            {'montant': ligne['montant'], 'le': _fr(jour) if jour else ligne['date_virement']})
    return par_ligne

def _lire_date_du_virement(saisie, rest):
    if not (saisie or '').strip():
        raise RefusMetier("Saisissez la date du virement.")
    jour = _jour(saisie) if len(saisie.strip()) == 10 else None
    if jour is None:
        raise RefusMetier("La date du virement n'est pas lisible.")
    if jour > _aujourdhui():
        raise RefusMetier(f"La date du virement ({_fr(jour)}) est dans le futur.")
    premier, cles = _jour(rest.get('date_restitution')), _jour(rest.get('date_remise_cles'))
    if premier and jour < premier:
        raise RefusMetier(f"Le reste ne peut pas être viré avant le premier virement ({_fr(premier)}).")
    if cles and jour < cles:
        raise RefusMetier(f"Le reste ne peut pas être viré avant la remise des clés ({_fr(cles)}).")
    return jour.isoformat()

def _lire_date_d_assemblee(saisie, rest):
    """Documentation retirée de la version publique."""
    if not (saisie or '').strip():
        return ''
    jour = _jour(saisie) if len(saisie.strip()) == 10 else None
    if jour is None:
        raise RefusMetier("La date de l'assemblée n'est pas lisible.")
    if jour > _aujourdhui():
        raise RefusMetier(f"La date de l'assemblée ({_fr(jour)}) est dans le futur.")
    cles = _jour(rest.get('date_remise_cles'))
    if cles and jour < cles:
        raise RefusMetier(f"La date de l'assemblée ({_fr(jour)}) est avant la remise des clés ({_fr(cles)}).")
    return jour.isoformat()

def _journal(conn, type_action, id_locataire, description, avant, apres, adresse_ip):
    societe = conn.execute("SELECT b.id_societe AS s FROM locataires l JOIN biens b ON b.id_bien = l.id_bien_affecte "
                           "WHERE l.id_locataire = ?", (id_locataire,)).fetchone()
    conn.execute("INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres, "
                 "ip_source, est_automatique, id_societe) VALUES (?, 'restitution_dg', ?, ?, ?, ?, ?, 0, ?)",
                 (type_action, id_locataire, description, avant, apres, adresse_ip, societe['s'] if societe else None))

def noter_virement(id_locataire, montant, date_virement, date_approbation, reste_affiche, adresse_ip=''):
    """Documentation retirée de la version publique."""
    from db.depot_garantie import complement_compte
    from db.regularisation_paiements import _lire_montant
    from helpers import montant_fr
    with _core.get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        rest, stc, reste, refus = _etat(id_locataire)
        if refus:
            raise RefusMetier(refus)
        if reste_affiche != str(reste):
            raise RefusMetier("Le reste a changé depuis l'affichage : relisez, rien n'a été enregistré.")
        if not reste:
            raise RefusMetier(RIEN_A_RENDRE)
        centimes = _lire_montant(montant)
        if centimes > reste:
            raise RefusMetier(f"Il reste {montant_fr(reste)} à rendre.")
        jour = _lire_date_du_virement(date_virement, rest)
        approbation = _lire_date_d_assemblee(date_approbation, rest)

        gardee = min(reste, max(0, provision_du_jour(rest) - complement_compte(stc.get('regularisation'))))
        part = max(0, centimes - (reste - gardee))
        identifiant = conn.execute(
            "INSERT INTO depot_virements (id_locataire, montant, date_virement, date_approbation, date_saisie, "
            "annee_regularisation, part_provision) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (id_locataire, centimes, jour, approbation, datetime.now().isoformat(timespec='seconds'),
             _annee_arretee(id_locataire, stc), part)).lastrowid
        _journal(conn, 'NOTER_VIREMENT_DEPOT', id_locataire,
                 f"Dépôt : {montant_fr(centimes)} du reste virés le {_fr(_jour(jour))}.",
                 f"reste={reste}", f"reste={reste - centimes}", adresse_ip)
    return identifiant

def annuler_virement(id_locataire, id_virement, adresse_ip=''):
    """Documentation retirée de la version publique."""
    from helpers import montant_fr
    with _core.get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        virement = conn.execute("SELECT * FROM depot_virements WHERE id = ? AND id_locataire = ?",
                                (id_virement, id_locataire)).fetchone()
        if virement is None:
            raise RefusMetier("Ce virement n'existe pas.")
        if virement['date_annulation']:
            raise RefusMetier("Ce virement est déjà retiré.")
        if conn.execute("SELECT 1 FROM depot_virements WHERE id_locataire = ? AND id > ? AND date_annulation = '' "
                        "AND part_provision > 0", (id_locataire, id_virement)).fetchone():
            raise RefusMetier("Retirez d'abord le virement noté après celui-ci : il a rendu une part de la provision.")
        maintenant = datetime.now().isoformat(timespec='seconds')
        conn.execute("UPDATE depot_virements SET date_annulation = ? WHERE id = ?", (maintenant, id_virement))
        _journal(conn, 'RETIRER_VIREMENT_DEPOT', id_locataire,
                 f"Virement du reste retiré : {montant_fr(virement['montant'])} du {_fr(_jour(virement['date_virement']))}.",
                 "date_annulation=", f"date_annulation={maintenant}", adresse_ip)

def _lisible(valeur):
    """Documentation retirée de la version publique."""
    try:
        return int(valeur or 0)
    except (TypeError, ValueError):
        return str(valeur)

def _controler_le_changement(conn, avant, valeurs, case_cochee):
    """Documentation retirée de la version publique."""
    from db.depot_garantie import _net_restant_du_sur
    change = (int(valeurs.get('montant_restitue') or 0) != _net_restant_du_sur(avant, 0)
              or str(valeurs.get('date_restitution') or '')[:10] != str(avant.get('date_restitution') or '')[:10]
              or valeurs.get('statut') != avant.get('statut'))
    reparti = any(_lisible(valeurs.get(c)) != _lisible(avant.get(c)) for c in _CASES)
    if (change or reparti) and virements_actifs(avant, conn):
        raise RefusMetier(RETIREZ_D_ABORD)
    if change and not case_cochee:
        raise RefusMetier(COCHEZ_LA_CASE)

def enregistrer_avec_la_case(enregistrer, conn, valeurs, jeton, parcours, case_cochee):
    """Documentation retirée de la version publique."""
    avant = conn.execute("SELECT * FROM restitutions_dg WHERE id_locataire = ? ORDER BY rowid DESC LIMIT 1",
                         (valeurs['id_locataire'],)).fetchone()
    identifiant, cree = enregistrer(conn, valeurs, jeton, parcours)
    if not cree and avant['id_restitution'] != identifiant:
        raise RefusMetier(SAISIE_REMPLACEE)
    if cree and avant is not None and avant['statut'] == 'Restitué' \
            and not _ancien_sejour(dict(avant), _fiche(valeurs['id_locataire'])):
        _controler_le_changement(conn, dict(avant), valeurs, case_cochee)
    return identifiant, cree
