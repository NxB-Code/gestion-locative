# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import hashlib
import json
import logging
import os
import sqlite3
import threading
from datetime import datetime

from db import core

NOM_CARNET = 'carnet_securite.jsonl'
PREFIXE_ANCIEN = 'carnet_securite_ancien_'
CLE_REPERE = 'carnet_repere'
CLE_ECART = 'dernier_ecart_demarrage'
VERSION = 1

RAISON_DISQUE_ET_DROITS = ("vérifiez la place libre sur le disque et les droits du dossier où le logiciel garde vos données")
RAISON_DETAIL_AU_JOURNAL = "le détail est dans le journal"
TYPE_AUDIT_ECART = 'restauration_ecart_demarrage'
DESCRIPTION_ECART = "Données remplacées hors du logiciel : écart constaté au démarrage."
TYPE_AUDIT_CARNET_NEUF = 'carnet_securite_neuf'

_ARITE = {'societe': 1, 'exercice': 3, 'depots': 4, 'ecriture': 4, 'a_verifier': 0}
_ORDRE = {'societe': 0, 'exercice': 1, 'depots': 2, 'ecriture': 3, 'a_verifier': 4}

_verrou = threading.Lock()
_etats = {}

class CarnetNeufRefuse(ValueError):
    """Documentation retirée de la version publique."""

def _autorise():
    """Documentation retirée de la version publique."""
    try:
        core._assert_db_path_non_prod_pendant_pytest('journal_externe')
        return True
    except Exception:  # noqa: BLE001
        return False

def _chemin():
    """Documentation retirée de la version publique."""
    return os.path.join(os.path.dirname(core.DB_PATH), NOM_CARNET)

def chemin_carnet():
    """Documentation retirée de la version publique."""
    return _chemin() if _autorise() else None

def _etat_du_chemin():
    return _etats.setdefault(os.path.normcase(os.path.abspath(core.DB_PATH)),
                             {'pas_a_jour': False, 'raison': '', 'complete_au_demarrage': None})

def remettre_a_zero():
    """Documentation retirée de la version publique."""
    _etats.clear()

def _rr():
    from db import retours_restauration as rr
    return rr

def _sha(octets):
    return hashlib.sha256(octets).hexdigest()

def _canon(valeur):
    """Documentation retirée de la version publique."""
    return json.loads(json.dumps(valeur, sort_keys=True, ensure_ascii=False, default=str))

def _faits_vides():
    return {'societes': {}, 'exercices': {}, 'depots': {}, 'ecritures': {}, 'etat': []}

def _absent():
    return {'present': False, 'lignes': [], 'empreintes': [], 'faits': _faits_vides(), 'alteration': None, 'fin': None}

def _faits_de(vue):
    """Documentation retirée de la version publique."""
    faits = _faits_vides()
    for (genre, cle), val in vue.items():
        if genre == 'societe' and isinstance(val, dict):
            faits['societes'][cle[0]] = val
        elif genre == 'exercice' and isinstance(val, dict):
            faits['exercices'][cle] = {'id_exercice': '', 'rang': val.get('rang', 0), 'etat': val.get('etat', ''),
                                       'date': val.get('date', ''), 'depot_annuel': bool(val.get('depot_annuel'))}
        elif genre == 'depots' and isinstance(val, list):
            faits['depots'][cle] = val
        elif genre == 'ecriture' and isinstance(val, dict):
            faits['ecritures'][cle] = val
        elif genre == 'a_verifier' and isinstance(val, list):
            faits['etat'] = val
    return faits

def _analyser(brut):
    """Documentation retirée de la version publique."""
    morceaux = brut.split(b'\n')
    sans_fin = bool(brut) and not brut.endswith(b'\n')
    if morceaux and morceaux[-1] == b'':
        morceaux.pop()
    lignes, empreintes, vue = [], [], {}
    rang_defaut, nombre, precedent = None, 0, ''
    for i, octets in enumerate(morceaux, start=1):
        empreinte = _sha(octets)
        empreintes.append(empreinte)
        defaut, objet = False, None
        try:
            objet = json.loads(octets.decode('utf-8'))
        except (UnicodeDecodeError, ValueError):
            defaut = True
        if objet is not None and not isinstance(objet, dict):
            defaut, objet = True, None
        if objet is not None:
            if (objet.get('prec') != precedent or objet.get('n') != i or not isinstance(objet.get('type'), str)
                    or not isinstance(objet.get('cle'), list)):
                defaut = True
            if i == len(morceaux) and sans_fin:
                defaut = True
            if isinstance(objet.get('type'), str) and isinstance(objet.get('cle'), list):
                lignes.append(objet)
                genre = objet['type']
                if genre in _ARITE:
                    if len(objet['cle']) != _ARITE[genre]:
                        defaut = True
                    elif not defaut:
                        cle = tuple(objet['cle'])
                        if objet.get('val') is None:
                            vue.pop((genre, cle), None)
                        else:
                            vue[(genre, cle)] = objet['val']
        elif i == len(morceaux) and sans_fin:
            defaut = True
        if defaut:
            nombre += 1
            if rang_defaut is None:
                rang_defaut = i
        precedent = empreinte
    alteration = {'rang': rang_defaut, 'nombre': nombre, 'genre': 'chaine'} if nombre else None
    fin = {'n': len(morceaux), 'h': empreintes[-1]} if morceaux else None
    return {'present': True, 'lignes': lignes, 'empreintes': empreintes, 'faits': _faits_de(vue), 'alteration': alteration,
            'fin': fin}

def lire():
    """Documentation retirée de la version publique."""
    try:
        if not _autorise():
            return _absent()
        chemin = _chemin()
        if not os.path.isfile(chemin):
            return _absent()
        try:
            with open(chemin, 'rb') as f:
                brut = f.read()
        except OSError:
            resultat = _absent()
            resultat.update(present=True, alteration={'rang': 1, 'nombre': 1, 'genre': 'illisible'})
            return resultat
        return _analyser(brut)
    except Exception:  # noqa: BLE001 — N2 : jamais d'exception vers l'appelant
        logging.getLogger(__name__).error("Lecture du carnet de sécurité impossible", exc_info=True)
        resultat = _absent()
        resultat.update(present=True, alteration={'rang': 1, 'nombre': 1, 'genre': 'illisible'})
        return resultat

def _lire_parametre(cle):
    """Documentation retirée de la version publique."""
    conn = _rr()._ouvrir_lecture_seule(core.DB_PATH)
    try:
        try:
            ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ''", (cle,)).fetchone()
        except sqlite3.OperationalError:
            return None
        return ligne[0] if ligne else None
    finally:
        conn.close()

def _repere_des_donnees():
    """Documentation retirée de la version publique."""
    brut = _lire_parametre(CLE_REPERE)
    try:
        objet = json.loads(brut) if brut else {}
        return int(objet.get('n') or 0), str(objet.get('h') or '')
    except (TypeError, ValueError, AttributeError):
        return 0, ''

def _json_repere(fin):
    return json.dumps({'h': fin['h'], 'n': fin['n']}, sort_keys=True, separators=(',', ':'))

def _classer(carnet, repere):
    """Documentation retirée de la version publique."""
    fin = carnet['fin']
    if not carnet['present'] or fin is None:
        return 0
    n_repere, h_repere = repere
    if n_repere == fin['n'] and fin['h'] == h_repere:
        return 1
    if n_repere < fin['n'] and (n_repere == 0 or carnet['empreintes'][n_repere - 1] == h_repere):
        return 2
    return 4

def valeur_repere_de_la_fin():
    """Documentation retirée de la version publique."""
    if not _autorise():
        return None
    fin = lire()['fin']
    return _json_repere(fin) if fin else None

def etat_pour_ecran():
    """Documentation retirée de la version publique."""
    sortie = {'present': False, 'alteration': None, 'pas_a_jour': False, 'raison': '', 'complete_au_demarrage': None}
    try:
        if not _autorise():
            return sortie
        carnet = lire()
        etat = _etat_du_chemin()
        sortie.update(present=carnet['present'], alteration=carnet['alteration'], pas_a_jour=etat['pas_a_jour'],
                      raison=etat['raison'], complete_au_demarrage=etat['complete_au_demarrage'])
        if carnet['present'] and carnet['fin'] is not None and carnet['alteration'] is None:
            try:
                repere = _repere_des_donnees()
            except Exception:  # noqa: BLE001 — données illisibles : pas de verdict de coupe
                return sortie
            if _classer(carnet, repere) == 4:
                sortie['alteration'] = {'rang': carnet['fin']['n'], 'nombre': max(repere[0] - carnet['fin']['n'], 0),
                                        'genre': 'coupe'}
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).error("État du carnet de sécurité illisible", exc_info=True)
    return sortie

def _vue(faits):
    """Documentation retirée de la version publique."""
    vue = {}
    for id_societe, val in faits['societes'].items():
        vue[('societe', (id_societe,))] = _canon({'nom': val.get('nom'), 'registre': bool(val.get('registre'))})
    for cle, val in faits['exercices'].items():
        vue[('exercice', tuple(cle))] = _canon({'rang': val['rang'], 'etat': val['etat'], 'date': val['date'],
                                                'depot_annuel': bool(val['depot_annuel'])})
    for cle, val in faits['depots'].items():
        vue[('depots', tuple(cle))] = _canon(val)
    for cle, val in faits['ecritures'].items():
        vue[('ecriture', tuple(cle))] = _canon({c: val.get(c) for c in ('empreinte', 'numero', 'date', 'journal', 'total')})
    if faits['etat']:
        vue[('a_verifier', ())] = _canon(faits['etat'])
    return vue

def _val_de_ligne(genre, val):
    """Documentation retirée de la version publique."""
    if genre == 'exercice':
        return dict(val, approuve=None)
    return val

def _hausse(genre, val_carnet, val_donnees):
    """Documentation retirée de la version publique."""
    if genre == 'exercice':
        if val_donnees['rang'] > val_carnet['rang']:
            return dict(val_donnees, depot_annuel=bool(val_donnees['depot_annuel'] or val_carnet['depot_annuel']))
        if val_donnees['depot_annuel'] and not val_carnet['depot_annuel']:
            return dict(val_carnet, depot_annuel=True)
        return None
    if genre == 'depots':
        return val_donnees if len(val_donnees) > len(val_carnet) else None
    return None

def _changements(vue_carnet, vue_donnees, cas):
    """Documentation retirée de la version publique."""
    sorties = []
    for cle in vue_donnees:
        genre, identite = cle
        if cle not in vue_carnet:
            sorties.append((genre, identite, vue_donnees[cle]))
        elif vue_carnet[cle] != vue_donnees[cle]:
            if cas == 4:
                nouvelle = _hausse(genre, vue_carnet[cle], vue_donnees[cle])
                if nouvelle is not None:
                    sorties.append((genre, identite, nouvelle))
            else:
                sorties.append((genre, identite, vue_donnees[cle]))
    if cas != 4:
        for cle in vue_carnet:
            if cle not in vue_donnees:
                sorties.append((cle[0], cle[1], None))
    sorties.sort(key=lambda s: (_ORDRE.get(s[0], 9), json.dumps(list(s[1]), ensure_ascii=False)))
    return sorties

def _horodatage():
    return datetime.now().isoformat(timespec='seconds')

def _construire(carnet, lignes_neuves):
    """Documentation retirée de la version publique."""
    fin = carnet['fin']
    precedent = fin['h'] if fin else ''
    rang = fin['n'] if fin else 0
    morceaux = []
    for cause_ligne, genre, cle, val in lignes_neuves:
        rang += 1
        objet = {'v': VERSION, 'n': rang, 'h': _horodatage(), 'cause': cause_ligne, 'type': genre, 'cle': list(cle),
                 'val': val, 'prec': precedent}
        octets = json.dumps(objet, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        precedent = _sha(octets)
        morceaux.append(octets)
    return b'\n'.join(morceaux) + b'\n'

def _ajouter(chemin, octets):
    """Documentation retirée de la version publique."""
    existait = os.path.exists(chemin)
    taille = os.path.getsize(chemin) if existait else 0
    prefixe = b''
    if taille:
        with open(chemin, 'rb') as f:
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b'\n':
                prefixe = b'\n'
    try:
        with open(chemin, 'ab') as f:
            f.write(prefixe + octets)
            f.flush()
            os.fsync(f.fileno())
    except Exception:
        try:
            if existait:
                with open(chemin, 'r+b') as f:
                    f.truncate(taille)
            elif os.path.exists(chemin):
                os.remove(chemin)
        except OSError:
            logging.getLogger(__name__).error("Carnet de sécurité : retour à la taille d'avant impossible", exc_info=True)
        raise

def _ecrire_repere(fin):
    """Documentation retirée de la version publique."""
    valeur = _json_repere(fin)
    if _lire_parametre(CLE_REPERE) == valeur:
        return
    conn = core.get_db()
    try:
        conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, '')", (CLE_REPERE, valeur))
        conn.commit()
    finally:
        conn.close()

def _consigner(cause, extra=(), repere_sans_condition=False):
    """Documentation retirée de la version publique."""
    etat = _etat_du_chemin()
    ajoutees = 0
    echec = None
    try:
        rr = _rr()
        faits = rr.lire_faits(core.DB_PATH)
        carnet = lire()
        if carnet['alteration'] and carnet['alteration']['genre'] == 'illisible':
            raise OSError("le carnet de sécurité ne s'ouvre pas")
        repere = _repere_des_donnees()
        cas = _classer(carnet, repere)
        if cas == 0 and cause != 'carnet_neuf':
            cause = 'amorcage'
        changements = _changements(_vue(carnet['faits']), _vue(faits), cas)
        lignes = [(c, g, k, v) for (c, g, k, v) in extra]
        lignes += [(cause, genre, cle, _val_de_ligne(genre, val) if val is not None else None)
                   for genre, cle, val in changements]
        fin_avant = carnet['fin']
        try:
            if lignes:
                _ajouter(_chemin(), _construire(carnet, lignes))
                ajoutees = len(lignes)
        except Exception as exc:  # noqa: BLE001 — S4 : le geste reste fait ; le repère suit quand même (étape 5)
            echec = exc
            logging.getLogger(__name__).error("Carnet de sécurité : ajout impossible", exc_info=exc)
        try:
            if cas in (1, 2) or cas == 0 or repere_sans_condition:
                fin = lire()['fin'] if (lignes and echec is None) else fin_avant
                if fin:
                    _ecrire_repere(fin)
        except Exception as exc:  # noqa: BLE001
            echec = echec or exc
            logging.getLogger(__name__).error("Carnet de sécurité : repère non écrit", exc_info=exc)
    except Exception as exc:  # noqa: BLE001
        echec = exc
        logging.getLogger(__name__).error("Carnet de sécurité : passage impossible", exc_info=exc)
    if echec is None:
        etat.update(pas_a_jour=False, raison='')
    else:
        etat.update(pas_a_jour=True, raison=RAISON_DISQUE_ET_DROITS if isinstance(echec, OSError) else RAISON_DETAIL_AU_JOURNAL)
    return ajoutees

def consigner(cause='geste'):
    """Documentation retirée de la version publique."""
    try:
        if not _autorise():
            return 0
        with _verrou:
            return _consigner(cause)
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).error("Carnet de sécurité : consigner a échoué", exc_info=True)
        return 0

def consigner_restauration():
    """Documentation retirée de la version publique."""
    try:
        if not _autorise():
            return 0
        with _verrou:
            extra = []
            try:
                brut = _lire_parametre('derniere_restauration')
                info = json.loads(brut) if brut else None
            except Exception:  # noqa: BLE001
                info = None
            if isinstance(info, dict):
                deja = any(ligne.get('type') == 'restauration' and isinstance(ligne.get('val'), dict)
                           and ligne['val'].get('sha256') == info.get('sha256')
                           and ligne['val'].get('horodatage') == info.get('horodatage') for ligne in lire()['lignes'])
                if not deja:
                    extra.append(('restauration', 'restauration', (), info))
            return _consigner('restauration', extra)
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).error("Carnet de sécurité : consigner_restauration a échoué", exc_info=True)
        return 0

def _etape_ecarts(carnet, ecarts):
    """Documentation retirée de la version publique."""
    rr = _rr()
    date = datetime.now().isoformat()
    retours = rr.retours_de(ecarts)
    conn = core.get_db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        nouvelles = rr.entrees_de_la_comparaison(retours, date, '', origine='ecart_demarrage')
        etat = rr.fusionner_etat(conn, nouvelles, carnet['faits']['etat'], date, '')
        if etat or conn.execute("SELECT 1 FROM parametres WHERE cle = ? AND id_societe = ''", (rr.CLE_ETAT,)).fetchone():
            rr.ecrire_etat(conn, etat)
        conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, '')",
                     (CLE_ECART, json.dumps({'date': date, 'retours': retours}, ensure_ascii=False)))
        conn.execute("INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_apres, est_automatique, "
                     "id_societe) VALUES (?, 'systeme', '', ?, ?, 1, NULL)",
                     (TYPE_AUDIT_ECART, DESCRIPTION_ECART, rr._tronquer(json.dumps(retours, ensure_ascii=False))))
        identites = {rr._identite(e) for e in nouvelles}
        for entree in etat:
            if rr._identite(entree) in identites:
                rr._inserer_audit(conn, rr.TYPE_AUDIT_RETOUR, entree.get('id_exercice'),
                                  f"Exercice du {entree['date_debut']} au {entree['date_fin']} : à vérifier — restauration.",
                                  json.dumps(entree, ensure_ascii=False), entree.get('id_societe'), True)
        conn.commit()
        return True
    except Exception:
        try:
            conn.rollback()
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()

def controler_au_demarrage():
    """Documentation retirée de la version publique."""
    try:
        if not _autorise():
            return
        with _verrou:
            rr = _rr()
            carnet = lire()
            if carnet['alteration'] and carnet['alteration']['genre'] == 'illisible':
                _etat_du_chemin().update(pas_a_jour=True, raison="le carnet de sécurité ne s'ouvre pas")
                return
            cas = _classer(carnet, _repere_des_donnees())
            if cas == 0:
                _consigner('amorcage')
            elif cas == 1:
                ajoutees = _consigner('rattrapage')
                if ajoutees:
                    _etat_du_chemin()['complete_au_demarrage'] = ajoutees
            elif cas == 2:
                ecarts = rr.comparer_faits(carnet['faits'], rr.lire_faits(core.DB_PATH))
                if rr.a_des_retours(ecarts):
                    try:
                        _etape_ecarts(carnet, ecarts)
                    except Exception:  # noqa: BLE001 — rien n'est rattrapé ni consigné : l'écart sera revu au prochain démarrage
                        logging.getLogger(__name__).error("Carnet de sécurité : écart au démarrage non écrit", exc_info=True)
                        return
                    _consigner('ecart_demarrage')
                else:
                    _consigner('rattrapage')
            else:
                _consigner('rattrapage')
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).error("Carnet de sécurité : contrôle au démarrage impossible", exc_info=True)

def repartir(motif, initiales):
    """Documentation retirée de la version publique."""
    motif = (motif or '').strip()
    initiales = (initiales or '').strip()
    if not _autorise():
        raise CarnetNeufRefuse("Le carnet n'est pas accessible.")
    if not any(c.isalnum() for c in motif):
        raise CarnetNeufRefuse("Écrivez le motif (lettres ou chiffres).")
    with _verrou:
        alteration = etat_pour_ecran()['alteration']
        if alteration is None:
            raise CarnetNeufRefuse("Le carnet n'est ni altéré ni coupé : rien à refaire.")
        if alteration['genre'] == 'illisible':
            raise CarnetNeufRefuse("Le carnet ne s'ouvre pas : il ne peut pas être remplacé d'ici.")
        chemin = _chemin()
        with open(chemin, 'rb') as f:
            brut = f.read()
        ancien_sha, ancien_lignes = _sha(brut), len(brut.split(b'\n')) - (1 if brut.endswith(b'\n') else 0)
        base = f"{PREFIXE_ANCIEN}{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        ancien = os.path.join(os.path.dirname(chemin), base + '.jsonl')
        compteur = 1
        while os.path.exists(ancien):
            compteur += 1
            ancien = os.path.join(os.path.dirname(chemin), f"{base}_{compteur}.jsonl")
        os.replace(chemin, ancien)
        info = {'ancien_nom': os.path.basename(ancien), 'ancien_sha256': ancien_sha, 'ancien_lignes': ancien_lignes,
                'motif': motif, 'initiales': initiales}
        _consigner('carnet_neuf', [('carnet_neuf', 'carnet_neuf', (), info)], repere_sans_condition=True)
        etat = _etat_du_chemin()
        if etat['pas_a_jour']:
            raise OSError(etat['raison'] or "le carnet neuf n'a pas pu être écrit")
    from db.operations import enregistrer_action
    enregistrer_action(TYPE_AUDIT_CARNET_NEUF, 'systeme', '', f"Carnet de sécurité recommencé : {motif} ({initiales})",
                       detail_apres=json.dumps(info, ensure_ascii=False), est_automatique=0)
    return info
