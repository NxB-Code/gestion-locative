# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import logging
from datetime import date, datetime, timedelta
from typing import NamedTuple

from db import journal_clotures as jc
from services.refus_metier import MessageUtilisateur, message_pour_utilisateur

class ClotureRefusee(ValueError):
    """Documentation retirée de la version publique."""

    def __init__(self, message, issue=None):
        super().__init__(message)
        self.message = message
        self.issue = issue

class SauvegardeClotureImpossible(MessageUtilisateur, Exception):
    """Documentation retirée de la version publique."""

class Condition(NamedTuple):
    code: str
    ok: bool
    message: str
    issue: tuple | None
    ok_texte: str = ''

    @property
    def texte(self):
        """Documentation retirée de la version publique."""
        return self.ok_texte if self.ok and self.ok_texte else self.message

ISSUE_SOCLE = ('Comptes et exercices', 'comptabilite.socle_comptes_exercices', {})
ISSUE_SAUVEGARDE = ('Sauvegardes', 'parametres.backup', {})
MESSAGE_PAGE_PERIMEE = ("La page était périmée (cet exercice a changé depuis son affichage) : rechargez-la puis "
                        "recommencez.")
CONDITIONS_D_IDENTITE = ('registre_incomplet', 'sans_registre', 'introuvable')
_FORME_INITIALES =re.compile(r'[A-Z](\.?[A-Z]){0,4}\.?')
_FORME_DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')

def _aujourdhui(aujourdhui):
    """Documentation retirée de la version publique."""
    if aujourdhui is None:
        return date.today().isoformat()
    if isinstance(aujourdhui, datetime):
        return aujourdhui.date().isoformat()
    if isinstance(aujourdhui, date):
        return aujourdhui.isoformat()
    return str(aujourdhui)

def _maintenant(maintenant):
    if maintenant is None:
        maintenant = datetime.now()
    if isinstance(maintenant, datetime):
        return maintenant.replace(microsecond=0).isoformat(timespec='seconds')
    return str(maintenant)

def _initiales(texte):
    """Documentation retirée de la version publique."""
    valeur = (texte or '').strip().upper()
    if not _FORME_INITIALES.fullmatch(valeur):
        raise ClotureRefusee("Initiales de la personne qui verrouille : lettres et points seulement (ex. A.B.).")
    return valeur

def _date_arrete(texte):
    """Documentation retirée de la version publique."""
    valeur = (texte or '').strip() if not isinstance(texte, date) else texte.isoformat()
    if not valeur:
        return None
    if not _FORME_DATE.fullmatch(valeur):
        raise ClotureRefusee("Date d'arrêté des comptes : JJ/MM/AAAA attendu.")
    try:
        return date.fromisoformat(valeur).isoformat()
    except ValueError:
        raise ClotureRefusee("Date d'arrêté des comptes : JJ/MM/AAAA attendu.") from None

def _issue_page(id_societe, id_exercice, libelle="Page de l'exercice"):
    return (libelle, 'comptabilite.exercice_cloture', {'id_societe': id_societe, 'id_exercice': id_exercice})

def etat_registre(conn, id_exercice):
    """Documentation retirée de la version publique."""
    from services.registre_cpt import empreinte_stockee_valide
    validees = jc.lire(conn, "SELECT id_ecriture, numero, empreinte FROM cpt_ecritures WHERE id_exercice = ? "
                             "AND statut = 'validee' ORDER BY numero", (id_exercice,))
    totaux = conn.execute(
        "SELECT COALESCE(SUM(l.debit), 0), COALESCE(SUM(l.credit), 0) FROM cpt_lignes l JOIN cpt_ecritures e "
        "ON e.id_ecriture = l.id_ecriture WHERE e.id_exercice = ? AND e.statut = 'validee'", (id_exercice,)).fetchone()
    brouillons = conn.execute("SELECT COUNT(*) FROM cpt_ecritures WHERE id_exercice = ? AND statut = 'brouillon'",
                              (id_exercice,)).fetchone()[0]
    texte = json.dumps([[e['numero'], e['empreinte']] for e in validees], ensure_ascii=False, separators=(',', ':'))
    return {'nb': len(validees), 'total_debit': totaux[0], 'total_credit': totaux[1],
            'empreinte': hashlib.sha256(texte.encode('utf-8')).hexdigest(),
            'alterees': [e['numero'] for e in validees if not empreinte_stockee_valide(conn, e['id_ecriture'])],
            'brouillons': brouillons}

def jeton_etat(conn, id_exercice):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT statut FROM exercices_comptables WHERE id_exercice = ?", (id_exercice,)).fetchone()
    etat = etat_registre(conn, id_exercice)
    try:
        traces = conn.execute("SELECT COUNT(*) FROM cpt_journal_clotures WHERE id_exercice = ?",
                              (id_exercice,)).fetchone()[0]
    except sqlite3.OperationalError:
        traces = '?'
    return f"{ligne[0] if ligne else ''}:{etat['empreinte']}:{etat['brouillons']}:{traces}"

def _precedent_non_verrouille(conn, ex):
    """Documentation retirée de la version publique."""
    return jc.une(conn, "SELECT * FROM exercices_comptables WHERE id_societe = ? AND COALESCE(archive, 0) = 0 "
                        "AND statut IN ('ouvert', 'a_verifier') AND date_fin < ? ORDER BY date_debut, id_exercice LIMIT 1",
                  (ex['id_societe'], ex['date_debut']))

def conditions_verrouillage(conn, id_societe, id_exercice, aujourdhui):
    """Documentation retirée de la version publique."""
    from services.registre_cpt import registre_exige, verifier_registre
    liste = []

    def ajouter(code, bloque, message, issue=None, ok_texte=''):
        liste.append(Condition(code, not bloque, message, issue, ok_texte))

    manquants = verifier_registre(conn)
    ajouter('registre_incomplet', bool(manquants),
            "Registre comptable incomplet : le verrouillage est refusé par précaution. Relancez le logiciel (il repose "
            "les verrous).", None, "Registre comptable complet")
    if manquants:
        return liste
    a_registre = registre_exige(conn, id_societe)
    ajouter('sans_registre', not a_registre,
            "Cette entité n'est pas tenue en partie double dans le logiciel : son exercice se règle dans « Comptes et "
            "exercices ».", ISSUE_SOCLE, "Entité tenue en partie double")
    ex = jc.exercice(conn, id_exercice)
    introuvable = (ex is None or ex['id_societe'] != id_societe or bool(ex.get('archive'))
                   or jc.societe_archivee(conn, id_societe))
    ajouter('introuvable', introuvable, "Exercice introuvable pour cette entité.", ISSUE_SOCLE, "Exercice de cette entité")
    if introuvable:
        return liste
    etat = jc.etat_exercice(conn, id_exercice)
    if ex['statut'] == 'clos':
        if etat['etat'] == 'verrouille':
            v = etat['verrouillage']
            message = (f"Saisie déjà verrouillée le {jc.fr(v['horodatage'][:10])} par {v['initiales']}"
                       + ('' if v['initiales'].endswith('.') else '.'))
        elif etat['etat'] == 'arrete':
            message = f"Comptes arrêtés le {jc.fr(etat['arrete']['date_arrete'])} : l'exercice ne se rouvre pas."
        else:
            message = ("Exercice « clos » avant la procédure de verrouillage (anomalie héritée) : il ne se rouvre "
                       "pas.")
        ajouter('deja_verrouille', True, message, _issue_page(id_societe, id_exercice))
    else:
        ajouter('deja_verrouille', False, "Saisie ouverte.", None, "Saisie ouverte")
    ajouter('a_verifier', ex['statut'] == 'a_verifier',
            "Exercice « à vérifier » : corrigez ses dates puis passez-le à « ouvert » dans « Comptes et exercices » avant "
            "de verrouiller sa saisie.", ISSUE_SOCLE, "Exercice « ouvert »")
    lendemain = jc.fr((date.fromisoformat(ex['date_fin']) + timedelta(days=1)).isoformat())
    ajouter('pas_termine', aujourdhui <= ex['date_fin'],
            f"L'exercice finit le {jc.fr(ex['date_fin'])} : sa saisie peut être verrouillée à partir du {lendemain} "
            "(lendemain).", None, f"Exercice terminé le {jc.fr(ex['date_fin'])}")
    precedent = _precedent_non_verrouille(conn, ex)
    if precedent:
        issue = (ISSUE_SOCLE if precedent['statut'] == 'a_verifier'
                 else _issue_page(id_societe, precedent['id_exercice'], "Exercice précédent"))
        ajouter('precedent_non_verrouille', True,
                f"Verrouillez d'abord la saisie de l'exercice du {jc.fr(precedent['date_debut'])} au "
                f"{jc.fr(precedent['date_fin'])}.", issue)
    else:
        ajouter('precedent_non_verrouille', False, "Exercice précédent verrouillé.", None, "Exercice précédent verrouillé")
    registre = etat_registre(conn, id_exercice)
    n = registre['brouillons']
    ajouter('brouillons', n >= 1,
            f"Il reste {n} brouillon(s) dans cet exercice : validez-les ou supprimez-les.", None, "Aucun brouillon")
    ajouter('desequilibre', registre['total_debit'] != registre['total_credit'],
            f"Registre déséquilibré (débit {registre['total_debit']}, crédit {registre['total_credit']}) : verrouillage "
            "refusé ; restaurez une sauvegarde.", ISSUE_SAUVEGARDE, "Registre équilibré")
    alteree = min(registre['alterees']) if registre['alterees'] else None
    ajouter('empreinte_alteree', alteree is not None,
            f"L'écriture n° {alteree} a été modifiée hors du logiciel : verrouillage refusé ; restaurez une "
            "sauvegarde.", ISSUE_SAUVEGARDE, "Registre intact")
    if a_registre:
        profil = jc.profil_entite(conn, id_societe, aujourdhui)
        regime = jc.regime_en_vigueur(conn, id_societe, aujourdhui)
        ajouter('regime_illisible', profil is None,
                f"Régime fiscal de l'entité illisible pour le registre (« {regime or 'vide'} ») : indiquez IS, IR, LMNP "
                "ou LMP dans la fiche de la société.",
                ('Fiche de la société', 'societes.societes_modifier', {'id_societe': id_societe}),
                f"Régime fiscal lisible ({regime})")
    return liste

def avertissement_tardif(conn, id_exercice, aujourdhui):
    """Documentation retirée de la version publique."""
    ex = jc.exercice(conn, id_exercice)
    if ex is None:
        return None
    fin = jc.fin_periode_suivante(conn, ex)
    if aujourdhui > fin:
        return (f"Verrouillage tardif : l'exercice suivant est fini depuis le {jc.fr(fin)} ; le plan comptable "
                "(art. 1031-4) demande de clôturer avant la fin de la période suivante. Ce verrou ne pourra pas être "
                "levé.")
    return None

def sauvegarder_pour_cloture(destination, maintenant=None):
    """Documentation retirée de la version publique."""
    from db import backup, core
    core._assert_db_path_non_prod_pendant_pytest('sauvegarde de cloture')
    horodatage = _maintenant(maintenant).replace('-', '').replace(':', '').replace('T', '_')
    try:
        os.makedirs(destination, exist_ok=True)
        fd, chemin = tempfile.mkstemp(prefix=f'gestion_backup_cloture_{horodatage}_', suffix='.db', dir=destination)
    except OSError as exc:
        backup.journaliser_panne(exc)
        raise SauvegardeClotureImpossible(
            "dossier de sauvegarde inutilisable : " + backup.TEXTE_PANNE_SAUVEGARDE) from exc
    os.close(fd)
    try:
        backup._copier_base_sqlite(core.DB_PATH, chemin)
        ok, motif = backup._verifier_sauvegarde_avant_migration(chemin, core.DB_PATH)
        if not ok:
            raise SauvegardeClotureImpossible(motif)
        sha = backup._sha256_fichier(chemin)
        octets = os.path.getsize(chemin)
        copie = backup._ouvrir_lecture_seule(chemin)
        try:
            contenu = backup._contenu_base(copie)
        finally:
            copie.close()
    except SauvegardeClotureImpossible:
        _supprimer(chemin)
        raise
    except Exception as exc:  # noqa: BLE001 - toute panne de copie ou de relecture = sauvegarde impossible
        _supprimer(chemin)
        raise SauvegardeClotureImpossible(backup.cause_pour_bailleur(exc, backup.TEXTE_PANNE_SAUVEGARDE)) from exc
    lignes = sum(v or 0 for v in contenu['comptes'].values())
    controle = (f"integrity_check et quick_check : ok ; {len(contenu['tables'])} tables, {lignes} lignes, structure et "
                "migrations identiques à la base")
    return {'nom': os.path.basename(chemin), 'dossier': os.path.dirname(chemin), 'sha256': sha, 'octets': octets,
            'controle': controle}

def _supprimer(chemin):
    try:
        os.remove(chemin)
    except OSError:
        pass

def _cloture_enregistree(conn, id_exercice):
    return jc.une(conn, "SELECT * FROM cpt_clotures WHERE id_exercice = ?", (id_exercice,))

def _inserer_trace(conn, geste, id_societe, id_exercice, horodatage, initiales, profil, cloture, *, motif='',
                   accuse_ecritures=0, accuse_vide=0, date_arrete=None, sauvegarde=None):
    """Documentation retirée de la version publique."""
    sauvegarde = sauvegarde or {}
    curseur = conn.execute(
        "INSERT INTO cpt_journal_clotures (id_societe, id_exercice, geste, horodatage, initiales, profil, motif, "
        "accuse_ecritures_cloture, accuse_exercice_vide, date_arrete, date_cloture, total_debit, total_credit, "
        "nb_ecritures, empreinte_registre, sauvegarde_nom, sauvegarde_dossier, sauvegarde_sha256, sauvegarde_octets, "
        "sauvegarde_controle) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (id_societe, id_exercice, geste, horodatage, initiales, profil, motif, accuse_ecritures, accuse_vide, date_arrete,
         cloture['date_cloture'], cloture['total_debit'], cloture['total_credit'], cloture['nb_ecritures'],
         cloture['empreinte'], sauvegarde.get('nom'), sauvegarde.get('dossier'), sauvegarde.get('sha256'),
         sauvegarde.get('octets'), sauvegarde.get('controle')))
    return jc.une(conn, "SELECT * FROM cpt_journal_clotures WHERE id = ?", (curseur.lastrowid,))

def _auditer(conn, type_action, id_societe, id_exercice, description, trace, horodatage):
    conn.execute(
        "INSERT INTO journal_audit (date_action, type_action, entite_type, entite_id, description, detail_avant, "
        "detail_apres, est_automatique, id_societe) VALUES (?, ?, 'exercices_comptables', ?, ?, '', ?, 0, ?)",
        (horodatage.replace('T', ' '), type_action, id_exercice, description,
         json.dumps(trace, ensure_ascii=False, default=str), id_societe))

TEXTE_T8 = ("Exercice du {debut} au {fin} : à vérifier — restauration ({raison}, restauration du {date}). {conseil}"
            "écrivez pourquoi vous reprenez cet exercice sur la page Sauvegardes, avant de lever le verrou.")

def _texte_a_verifier_levee(entree):
    """Documentation retirée de la version publique."""
    raisons = entree.get('raisons') or {}
    conseil = ''
    if raisons.get('depot'):
        conseil += "Enregistrez de nouveau ce dépôt, ou "
    if (raisons.get('rang') or {}).get('etat') == 'arrete':
        conseil += ("arrêtez" if conseil else "Arrêtez") + " de nouveau les comptes, ou "
    return TEXTE_T8.format(debut=jc.fr(entree['date_debut']), fin=jc.fr(entree['date_fin']),
                           raison=' ; '.join(jc.raisons_en_texte(entree)), date=jc.date_restauration_fr(entree),
                           conseil=conseil)

def _reevaluer_a_verifier(conn, id_societe):
    """Documentation retirée de la version publique."""
    from db.retours_restauration import reevaluer_a_verifier
    reevaluer_a_verifier(conn, id_societe)

class _Transaction:
    """Documentation retirée de la version publique."""

    def __enter__(self):
        from db import core
        core._assert_db_path_non_prod_pendant_pytest('cloture')
        self.conn = core.get_db()
        try:
            self.conn.execute("BEGIN IMMEDIATE")
        except BaseException:
            self.conn.close()
            raise
        return self.conn

    def __exit__(self, type_exc, exc, trace):
        try:
            if type_exc is None:
                self.conn.commit()
            else:
                self.conn.rollback()
        finally:
            self.conn.close()
        if type_exc is not None and issubclass(type_exc, sqlite3.IntegrityError):

            logging.getLogger(__name__).warning("Cloture : refus de la base (%s)", exc)
            raise ClotureRefusee(MESSAGE_PAGE_PERIMEE) from exc
        return False

def _consigner_au_carnet():
    """Documentation retirée de la version publique."""
    from db import journal_externe
    journal_externe.consigner()

def _destination(destination):
    if destination:
        return destination
    from db import backup
    return backup.resoudre_destination_backup()

def _refus_sauvegarde(exc, suite):
    return ClotureRefusee(
        f"Sauvegarde impossible ou non conforme ({message_pour_utilisateur(exc)}) : {suite}", ISSUE_SAUVEGARDE)

def verrouiller_saisie(id_societe, id_exercice, *, initiales, confirme, accuse_ecritures_cloture, accuse_exercice_vide,
                       date_arrete, confirme_arrete, jeton, aujourdhui=None, maintenant=None, destination=None):
    """Documentation retirée de la version publique."""
    if not confirme:
        raise ClotureRefusee("Cochez « Je verrouille la saisie de cet exercice ».")
    if not accuse_ecritures_cloture:
        raise ClotureRefusee("Cochez « Les écritures de clôture ont été passées, par le cabinet ou dans le logiciel ».")
    initiales = _initiales(initiales)
    date_arrete = _date_arrete(date_arrete)
    if date_arrete and not confirme_arrete:
        raise ClotureRefusee("Cochez « Les comptes ont été arrêtés à cette date ».")
    jour, horodatage = _aujourdhui(aujourdhui), _maintenant(maintenant)
    destination = _destination(destination)
    with _Transaction() as conn:
        conditions = conditions_verrouillage(conn, id_societe, id_exercice, jour)

        for condition in conditions:
            if not condition.ok and condition.code in CONDITIONS_D_IDENTITE:
                raise ClotureRefusee(condition.message, condition.issue)
        if jeton_etat(conn, id_exercice) != jeton:
            raise ClotureRefusee(MESSAGE_PAGE_PERIMEE)
        for condition in conditions:
            if not condition.ok:
                raise ClotureRefusee(condition.message, condition.issue)
        registre = etat_registre(conn, id_exercice)
        if registre['nb'] == 0 and not accuse_exercice_vide:
            raise ClotureRefusee("Cet exercice n'a aucune écriture validée : cochez la case qui le reconnaît.")
        ex = jc.exercice(conn, id_exercice)
        if date_arrete:
            _controler_bornes_arrete(ex, date_arrete, jour)
        profil = jc.profil_entite(conn, id_societe, jour)
        avertissement = avertissement_tardif(conn, id_exercice, jour)
        try:
            sauvegarde = sauvegarder_pour_cloture(destination, horodatage)
        except SauvegardeClotureImpossible as exc:
            raise _refus_sauvegarde(exc, "rien n'a été verrouillé.") from exc
        conn.execute("INSERT INTO cpt_clotures (id_exercice, date_cloture, total_debit, total_credit, nb_ecritures, "
                     "empreinte) VALUES (?, ?, ?, ?, ?, ?)",
                     (id_exercice, horodatage, registre['total_debit'], registre['total_credit'], registre['nb'],
                      registre['empreinte']))
        cloture = _cloture_enregistree(conn, id_exercice)
        trace = _inserer_trace(conn, 'verrouillage', id_societe, id_exercice, horodatage, initiales, profil, cloture,
                               accuse_ecritures=1, accuse_vide=1 if (registre['nb'] == 0 and accuse_exercice_vide) else 0,
                               sauvegarde=sauvegarde)
        modifiees = conn.execute("UPDATE exercices_comptables SET statut = 'clos' WHERE id_exercice = ? "
                                 "AND statut = 'ouvert'", (id_exercice,)).rowcount
        if modifiees != 1:
            raise ClotureRefusee(MESSAGE_PAGE_PERIMEE)
        _auditer(conn, 'VERROUILLER_SAISIE', id_societe, id_exercice,
                 f"Saisie verrouillée pour l'exercice {id_exercice} par {initiales}", trace, horodatage)
        if date_arrete:
            arrete = _inserer_trace(conn, 'arrete', id_societe, id_exercice, horodatage, initiales, profil, cloture,
                                    date_arrete=date_arrete)
            _auditer(conn, 'ARRETER_COMPTES', id_societe, id_exercice,
                     f"Comptes arrêtés au {jc.fr(date_arrete)} pour l'exercice {id_exercice} par {initiales}", arrete,
                     horodatage)
        _reevaluer_a_verifier(conn, id_societe)
    _consigner_au_carnet()
    return {'id_exercice': id_exercice, 'date_cloture': horodatage, 'nb_ecritures': registre['nb'],
            'total_debit': registre['total_debit'], 'total_credit': registre['total_credit'],
            'empreinte_registre': registre['empreinte'], 'sauvegarde': sauvegarde, 'arrete': date_arrete,
            'avertissements': [avertissement] if avertissement else []}

def _controler_bornes_arrete(ex, date_arrete, jour):
    """Documentation retirée de la version publique."""
    if date_arrete <= ex['date_fin']:
        raise ClotureRefusee(f"La date d'arrêté doit suivre la fin de l'exercice ({jc.fr(ex['date_fin'])}).")
    if date_arrete > jour:
        raise ClotureRefusee(f"La date d'arrêté ne peut pas être dans le futur (aujourd'hui : {jc.fr(jour)}).")

def enregistrer_arrete(id_societe, id_exercice, *, date_arrete, initiales, confirme_arrete, jeton, aujourdhui=None,
                       maintenant=None):
    """Documentation retirée de la version publique."""
    date_iso = _date_arrete(date_arrete)
    if date_iso is None:
        raise ClotureRefusee("Date d'arrêté des comptes : JJ/MM/AAAA attendu.")
    if not confirme_arrete:
        raise ClotureRefusee("Cochez « Les comptes ont été arrêtés à cette date ».")
    initiales = _initiales(initiales)
    jour, horodatage = _aujourdhui(aujourdhui), _maintenant(maintenant)
    with _Transaction() as conn:
        ex = jc.exercice(conn, id_exercice)
        if (ex is None or ex['id_societe'] != id_societe or ex.get('archive')
                or jc.societe_archivee(conn, id_societe)):
            raise ClotureRefusee("Exercice introuvable pour cette entité.", ISSUE_SOCLE)
        etat = jc.etat_exercice(conn, id_exercice)
        if etat['etat'] == 'arrete':
            raise ClotureRefusee(f"Comptes déjà arrêtés le {jc.fr(etat['arrete']['date_arrete'])}.")
        if etat['etat'] != 'verrouille':
            raise ClotureRefusee("Seule une saisie verrouillée par le logiciel peut recevoir l'arrêté des comptes.")
        if jeton_etat(conn, id_exercice) != jeton:
            raise ClotureRefusee(MESSAGE_PAGE_PERIMEE)
        _controler_bornes_arrete(ex, date_iso, jour)
        profil = jc.profil_de_l_exercice(conn, id_exercice, jour)
        cloture = _cloture_enregistree(conn, id_exercice)
        trace = _inserer_trace(conn, 'arrete', id_societe, id_exercice, horodatage, initiales, profil, cloture,
                               date_arrete=date_iso)
        _auditer(conn, 'ARRETER_COMPTES', id_societe, id_exercice,
                 f"Comptes arrêtés au {jc.fr(date_iso)} pour l'exercice {id_exercice} par {initiales}", trace,
                 horodatage)
        _reevaluer_a_verifier(conn, id_societe)
    _consigner_au_carnet()
    return {'id_exercice': id_exercice, 'arrete': date_iso, 'horodatage': horodatage}

def lever_verrou(id_societe, id_exercice, *, motif, initiales, confirme, jeton, aujourdhui=None, maintenant=None,
                 destination=None):
    """Documentation retirée de la version publique."""
    if not confirme:
        raise ClotureRefusee("Cochez « Je lève le verrou de cet exercice ».")
    motif = (motif or '').strip()
    if not any(c.isalnum() for c in motif):
        raise ClotureRefusee("Motif de la levée : à renseigner (lettres ou chiffres).")
    initiales = _initiales(initiales)
    jour, horodatage = _aujourdhui(aujourdhui), _maintenant(maintenant)
    destination = _destination(destination)
    with _Transaction() as conn:
        obstacles = jc.obstacles_levee(conn, id_exercice, jour, id_societe)

        a_verifier = jc.a_verifier_restauration(conn, id_exercice)
        if a_verifier and (not obstacles or obstacles[0].code in ('depose', 'posterieur')):
            raise ClotureRefusee(_texte_a_verifier_levee(a_verifier))
        if obstacles:

            suite = '' if obstacles[0].code == 'pas_verrouille' else ' ' + jc.PHRASE_ISSUE
            raise ClotureRefusee(obstacles[0].message + suite, obstacles[0].issue)
        if jeton_etat(conn, id_exercice) != jeton:
            raise ClotureRefusee(MESSAGE_PAGE_PERIMEE)
        try:
            sauvegarde = sauvegarder_pour_cloture(destination, horodatage)
        except SauvegardeClotureImpossible as exc:
            raise _refus_sauvegarde(exc, "le verrou n'a pas été levé.") from exc
        profil = jc.profil_de_l_exercice(conn, id_exercice, jour)
        cloture = _cloture_enregistree(conn, id_exercice)
        trace = _inserer_trace(conn, 'levee', id_societe, id_exercice, horodatage, initiales, profil, cloture,
                               motif=motif, sauvegarde=sauvegarde)
        conn.execute("DELETE FROM cpt_clotures WHERE id_exercice = ?", (id_exercice,))
        modifiees = conn.execute("UPDATE exercices_comptables SET statut = 'ouvert' WHERE id_exercice = ? "
                                 "AND statut = 'clos'", (id_exercice,)).rowcount
        if modifiees != 1:
            raise ClotureRefusee(MESSAGE_PAGE_PERIMEE)
        _auditer(conn, 'LEVER_VERROU', id_societe, id_exercice,
                 f"Verrou levé pour l'exercice {id_exercice} par {initiales} : {motif}", trace, horodatage)
    _consigner_au_carnet()
    return {'id_exercice': id_exercice, 'horodatage': horodatage, 'sauvegarde': sauvegarde}
