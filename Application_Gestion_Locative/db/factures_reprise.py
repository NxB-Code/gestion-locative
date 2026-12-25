# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import hashlib
import json
import logging
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path

from db import core
from db.factures_loyer import numero_affiche_facture, reprendre_facture

CLE_ATTENTE = 'factures_attente_restauration'

ETAT_A_CONFIRMER, ETAT_OUI, ETAT_LEVEE = 'a_confirmer', 'oui', 'levee'

TEXTE_ATTENTE = ("L'émission est arrêtée pour cette société : {raison}. Vérifiez les factures déjà remises depuis {depuis}, "
                 "puis confirmez sur l'avis.")
TEXTE_QUESTION = ("{donnees}. Avez-vous remis une facture depuis ? Si oui, émettez d'abord de nouveau ces avis, dans le même "
                  "ordre : ils reprendront leur numéro.")
RAISON_COPIE_ILLISIBLE = "les données d'avant la restauration n'ont pas pu être relues"
RAISON_AUTRE_CONTENU = "un même numéro de facture porte un autre contenu dans les données restaurées et dans celles d'avant"
RAISON_SOCIETE_ABSENTE = "la société est absente des données restaurées"
RAISON_SIREN = "le SIREN de la société est absent ou différent entre les données restaurées et celles d'avant"
RAISON_REGISTRE = "la facture {numero} des données d'avant ne peut pas être réécrite à la suite des factures restaurées"
RAISON_INATTENDUE = "les factures des données d'avant n'ont pas pu être reprises"
RAISON_ATTENTE_ILLISIBLE = "le suivi de la restauration est illisible"
RAISON_ENSEMBLE = "les données viennent d'un ensemble de sauvegarde restauré"

_CONTENU = ('id_locataire', 'periode', 'date_emission', 'base_ht_centimes', 'tva_centimes', 'ttc_centimes', 'hors_base_centimes')

_COLONNES_FICHE = {
    'documents': ('id_document', 'type_entite', 'id_entite', 'type_document', 'nom_fichier', 'date_emission', 'date_expiration',
                  'statut', 'notes', 'chemin_fichier', 'nom_affiche', 'archive', 'date_archive', 'chemin_fichier_absolu',
                  'hash_md5', 'niveau_exploitation', 'ocr_texte_integral', 'score_classification', 'type_document_sous_type',
                  'annee_document', 'montant_cents', 'numero_piece', 'date_indexation', 'date_ocr'),
    'document_biens': ('id_document', 'id_bien', 'type_lien'),
    'document_locataires': ('id_document', 'id_locataire'),
}

class _Refus(Exception):
    """Documentation retirée de la version publique."""

    def __init__(self, numeros, raison):
        super().__init__(raison)
        self.numeros, self.raison = numeros, raison

def _lignes(conn, requete, params=()):
    curseur = conn.execute(requete, params)
    noms = [d[0] for d in curseur.description]
    return [dict(zip(noms, ligne)) for ligne in curseur.fetchall()]

def _factures(conn):
    """Documentation retirée de la version publique."""
    resultat = {}
    for facture in _lignes(conn, "SELECT * FROM factures_loyer ORDER BY id_societe, numero"):
        facture['ids_flux'] = [r[0] for r in conn.execute(
            "SELECT id_transaction FROM factures_loyer_flux WHERE id_facture = ? ORDER BY id_transaction", (facture['id'],))]
        resultat.setdefault(facture['id_societe'], []).append(facture)
    return resultat

def _societes(conn, registre=True):
    """Documentation retirée de la version publique."""
    lu = {s['id_societe']: {'nom': s['nom_societe'] or s['id_societe'], 'siren': s['siren'], 'presente': True, 'factures': []}
          for s in _lignes(conn, "SELECT id_societe, nom_societe, siren FROM societes")}
    for id_societe, factures in (_factures(conn) if registre else {}).items():
        lu.setdefault(id_societe, {'nom': id_societe, 'siren': None, 'presente': False, 'factures': []})['factures'] = factures
    return lu

def _fiches_de(conn, tables, facture):
    """Documentation retirée de la version publique."""
    if 'documents' not in tables:
        return []
    prefixe = f"docgen-facture-{facture['id_locataire']}-{facture['periode']}-v"
    fiches = [d for d in _lignes(conn, "SELECT * FROM documents WHERE substr(id_document, 1, ?) = ?", (len(prefixe), prefixe))
              if re.fullmatch(r'[0-9]+', d['id_document'][len(prefixe):])]
    for fiche in fiches:
        for table in ('document_biens', 'document_locataires'):
            fiche['_' + table] = (_lignes(conn, f"SELECT * FROM {table} WHERE id_document = ?", (fiche['id_document'],))
                                  if table in tables else [])
    return fiches

def lire_copie(chemin, illisible=False):
    """Documentation retirée de la version publique."""
    if illisible:
        return None
    if not chemin:
        return {}
    try:
        conn = sqlite3.connect(Path(chemin).resolve().as_uri() + '?mode=ro', uri=True)
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if 'societes' not in tables:
                return {}
            lu = _societes(conn, 'factures_loyer' in tables)
            for societe in lu.values():
                for facture in societe['factures']:
                    facture['fiches'] = _fiches_de(conn, tables, facture)

            lu[''] = {'factures': [], 'attentes': _en_attente(conn) if 'parametres' in tables else []}
            return lu
        finally:
            conn.close()
    except Exception:  # noqa: BLE001 — une copie illisible ne bloque jamais la restauration
        logging.error("Factures : la base %s ne se relit pas", chemin, exc_info=True)
        return None

def _date_fr(iso):
    return f'{iso[8:10]}/{iso[5:7]}/{iso[0:4]}'

def decider(avant, apres):
    """Documentation retirée de la version publique."""
    la = {f['numero']: f for f in (apres or {}).get('factures', [])}
    a_reprendre, conflits = [], []
    for facture in avant['factures']:
        presente = la.get(facture['numero'])
        if presente is None:
            a_reprendre.append(facture)
        elif any(presente[c] != facture[c] for c in _CONTENU) or presente['ids_flux'] != facture['ids_flux']:
            conflits.append(facture['numero'])
    if conflits:
        raise _Refus(conflits, RAISON_AUTRE_CONTENU)
    if not a_reprendre:
        return []
    numeros = [f['numero'] for f in a_reprendre]

    if apres is None or not apres['presente']:
        raise _Refus(numeros, RAISON_SOCIETE_ABSENTE)
    siren_la, siren_avant = ''.join(str(apres['siren'] or '').split()), ''.join(str(avant['siren'] or '').split())
    if not siren_la or siren_la != siren_avant:
        raise _Refus(numeros, RAISON_SIREN)
    return a_reprendre

def _reprendre_fiche(conn, facture):
    """Documentation retirée de la version publique."""
    from db import documents
    racine = os.path.realpath(documents.UPLOAD_DIR)
    presente = False
    conn.execute('SAVEPOINT reprise_fiche')
    try:
        ici = {table: {r[1] for r in conn.execute(f"PRAGMA table_info({table})")} for table in _COLONNES_FICHE}

        def inserer(table, ligne):
            communes = [c for c in _COLONNES_FICHE[table] if c in ligne and c in ici[table]]
            conn.execute(f"INSERT INTO {table} ({', '.join(communes)}) VALUES ({', '.join('?' for _ in communes)})",
                         [ligne[c] for c in communes])

        for fiche in facture['fiches']:
            chemin = os.path.realpath(os.path.join(racine, fiche.get('chemin_fichier') or ''))
            if not chemin.startswith(racine + os.sep):
                continue
            try:
                with open(chemin, 'rb') as f:
                    octets = f.read()
            except OSError:
                continue
            if hashlib.md5(octets).hexdigest() != fiche.get('hash_md5'):
                continue
            presente = True
            if conn.execute("SELECT 1 FROM documents WHERE id_document = ?", (fiche['id_document'],)).fetchone():
                continue
            inserer('documents', fiche)
            for lien in fiche['_document_biens']:
                if conn.execute("SELECT 1 FROM biens WHERE id_bien = ?", (lien['id_bien'],)).fetchone():
                    inserer('document_biens', lien)
            for lien in fiche['_document_locataires']:
                if conn.execute("SELECT 1 FROM locataires WHERE id_locataire = ?", (lien['id_locataire'],)).fetchone():
                    inserer('document_locataires', lien)
    except Exception:  # noqa: BLE001
        logging.error("Factures : fiche non reprise (facture n° %s)", facture['numero'], exc_info=True)
        conn.execute('ROLLBACK TO reprise_fiche')
        presente = False
    conn.execute('RELEASE reprise_fiche')
    return presente

def _reprendre_societe(conn, avant, apres):
    """Documentation retirée de la version publique."""
    a_reprendre, gardees = decider(avant, apres), []
    for facture in a_reprendre:
        try:
            reprendre_facture(conn, facture)
        except sqlite3.Error as exc:
            raise _Refus([f['numero'] for f in a_reprendre],
                         RAISON_REGISTRE.format(numero=numero_affiche_facture(facture['numero']))) from exc
        gardees.append({'societe': avant['nom'], 'numero': numero_affiche_facture(facture['numero']),
                        'date': _date_fr(facture['date_emission']), 'fiche': _reprendre_fiche(conn, facture)})
    return gardees

def _journal(conn, id_societe, description):
    conn.execute("INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_apres, est_automatique, "
                 "id_societe) VALUES ('factures_restauration', 'societe', ?, ?, '', 1, ?)",
                 (id_societe, description, id_societe or None))

def _emet_des_factures(conn):
    """Documentation retirée de la version publique."""
    from db.avis_facture import avis_tient_lieu_de_facture
    try:
        if conn.execute("SELECT 1 FROM factures_loyer LIMIT 1").fetchone():
            return True
        return any(avis_tient_lieu_de_facture(r[0], conn) for r in conn.execute("SELECT id_societe FROM societes").fetchall())
    except sqlite3.Error:
        return True

def reprendre(conn, lu, date_donnees):
    """Documentation retirée de la version publique."""
    if lu is None:
        poser_attente(conn, '', RAISON_COPIE_ILLISIBLE, date_donnees)
        if not _emet_des_factures(conn):
            return None
        _journal(conn, '', "Factures : " + RAISON_COPIE_ILLISIBLE + ".")
        return {'illisible': True}
    gardees, refusees, ici = [], [], _societes(conn)
    for id_societe in sorted(lu):
        societe = lu[id_societe]
        if not societe['factures']:
            continue
        refus, reprises = None, []
        conn.execute('SAVEPOINT reprise_societe')
        try:
            reprises = _reprendre_societe(conn, societe, ici.get(id_societe))
        except _Refus as exc:
            refus = exc
        except Exception:  # noqa: BLE001 — les autres sociétés continuent
            logging.error("Factures non reprises (société %s)", id_societe, exc_info=True)
            refus = _Refus([f['numero'] for f in societe['factures']], RAISON_INATTENDUE)
        if refus is not None:
            conn.execute('ROLLBACK TO reprise_societe')
        conn.execute('RELEASE reprise_societe')
        if refus is not None:
            numeros = [numero_affiche_facture(n) for n in refus.numeros]
            refusees.append({'societe': societe['nom'], 'numeros': numeros, 'raison': refus.raison})
            poser_attente(conn, id_societe, refus.raison, date_donnees)
            _journal(conn, id_societe, f"Factures non reprises après la restauration ({', '.join(numeros)}) : {refus.raison}.")
        elif reprises:
            gardees += reprises
            _journal(conn, id_societe, "Factures gardées après la restauration : "
                     + ', '.join(f['numero'] for f in reprises) + '.')
    bilan = {cle: valeur for cle, valeur in (('gardees', gardees), ('refusees', refusees)) if valeur}
    return bilan or None

def reprendre_sans_bloquer(conn, lu, date_donnees):
    """Documentation retirée de la version publique."""
    conn.execute('SAVEPOINT reprise_factures')
    try:
        date_donnees = _reporter_attentes(conn, (lu or {}).get('', {}).get('attentes', []), date_donnees)
        bilan = reprendre(conn, lu, date_donnees)
    except Exception:  # noqa: BLE001
        logging.error("Factures : reprise interrompue", exc_info=True)
        conn.execute('ROLLBACK TO reprise_factures')
        bilan = {'illisible': True} if _emet_des_factures(conn) else None
        try:
            poser_attente(conn, '', RAISON_INATTENDUE, date_donnees)
        except sqlite3.Error:
            logging.error("Factures : attente non posée", exc_info=True)
    conn.execute('RELEASE reprise_factures')
    return bilan

def factures_gardees_prevues(chemin_candidat):
    """Documentation retirée de la version publique."""
    try:
        actuelles, cible = lire_copie(core.DB_PATH), lire_copie(chemin_candidat)
        if actuelles is None or cible is None:
            return ''
        gardees, refusees = [], []
        for id_societe, societe in sorted(actuelles.items()):
            try:
                numeros, raison = [f['numero'] for f in decider(societe, cible.get(id_societe))], None
            except _Refus as exc:
                numeros, raison = exc.numeros, exc.raison
            if not numeros:
                continue
            jours = {f['numero']: f['date_emission'] for f in societe['factures']}
            liste = ', '.join(f"{numero_affiche_facture(n)} ({_date_fr(jours[n])})" for n in numeros)
            if raison is None:
                gardees.append(f"{societe['nom']} : {liste}")
            else:
                refusees.append(f"{societe['nom']} : {liste}, car {raison}")
        phrases = []
        if gardees:
            phrases.append(f"Factures gardées : {' ; '.join(gardees)}. Leur numéro ne resservira pas.")
        if refusees:
            phrases.append(f"Factures non reprises : {' ; '.join(refusees)}.")
        return ' '.join(phrases)
    except Exception:  # noqa: BLE001 — la restauration se prépare quand même
        logging.error("Factures gardées : liste non calculée", exc_info=True)
        return ''

def poser_attente(conn, id_societe, raison, date_donnees, etat=ETAT_A_CONFIRMER):
    """Documentation retirée de la version publique."""
    if date_donnees > datetime.now().date().isoformat():
        date_donnees = ''
    contenu = {'id': datetime.now().isoformat(), 'date': date_donnees, 'raison': raison, 'etat': etat}
    if id_societe == '':
        conn.execute("DELETE FROM parametres WHERE cle = ?", (CLE_ATTENTE,))
    conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)",
                 (CLE_ATTENTE, json.dumps(contenu, ensure_ascii=False), id_societe))

def poser_attente_ensemble(conn, cree_le):
    """Documentation retirée de la version publique."""
    try:
        try:
            date_donnees = datetime.fromisoformat(cree_le).date().isoformat()
        except (TypeError, ValueError):
            date_donnees = ''
        poser_attente(conn, '', RAISON_ENSEMBLE, min([date_donnees] + [a[2] for a in _en_attente(conn)]))
    except Exception:  # noqa: BLE001
        logging.error("Factures : attente non posée dans le dossier restauré", exc_info=True)

def _contenu(valeur):
    """Documentation retirée de la version publique."""
    try:
        lu = json.loads(valeur)
        return {c: str(lu[c]) for c in ('id', 'date', 'raison', 'etat')}
    except (ValueError, TypeError, KeyError):
        return {'id': '', 'date': '', 'raison': RAISON_ATTENTE_ILLISIBLE, 'etat': ETAT_A_CONFIRMER}

def _en_attente(conn):
    """Documentation retirée de la version publique."""
    lues = [(r[0] or '', _contenu(r[1])) for r in conn.execute("SELECT id_societe, valeur FROM parametres WHERE cle = ?",
                                                               (CLE_ATTENTE,))]
    return [(id_societe, c['raison'], c['date']) for id_societe, c in lues if c['etat'] != ETAT_LEVEE]

def _reporter_attentes(conn, avant, date_donnees):
    """Documentation retirée de la version publique."""
    attentes = sorted(avant + _en_attente(conn))
    date_donnees = min([date_donnees] + [a[2] for a in attentes])
    for id_societe, raison, _ in attentes:
        poser_attente(conn, id_societe, raison, date_donnees)
    return date_donnees

def attente_de_la_societe(conn, id_societe):
    """Documentation retirée de la version publique."""
    lues = {r[0]: _contenu(r[1]) for r in conn.execute(
        "SELECT id_societe, valeur FROM parametres WHERE cle = ? AND id_societe IN (?, '')", (CLE_ATTENTE, id_societe))}
    choisie = lues.get(id_societe, lues.get(''))
    return None if choisie is None or choisie['etat'] == ETAT_LEVEE else choisie

def texte_attente(attente):
    date = attente['date']
    depuis = f'le {_date_fr(date)}' if len(date) == 10 else 'la sauvegarde restaurée'
    return TEXTE_ATTENTE.format(raison=attente['raison'], depuis=depuis)

def question_attente(attente):
    date = attente['date']
    donnees = f'Ces données datent du {_date_fr(date)}' if len(date) == 10 else "Ces données viennent d'une sauvegarde restaurée"
    return TEXTE_QUESTION.format(donnees=donnees)

def confirmer_factures_remises(id_societe):
    """Documentation retirée de la version publique."""
    with core.get_db_context(commit=True) as conn:
        attente = attente_de_la_societe(conn, id_societe)
        if attente is None:
            return False
        poser_attente(conn, id_societe, attente['raison'], attente['date'], etat=ETAT_OUI)
    return True

def lever_attente(id_societe):
    """Documentation retirée de la version publique."""
    with core.get_db_context(commit=True) as conn:
        if attente_de_la_societe(conn, id_societe) is None:
            return False
        poser_attente(conn, id_societe, '', '', etat=ETAT_LEVEE)
    return True
