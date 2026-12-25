# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import hashlib
import json
import logging
import sqlite3
from pathlib import Path
from urllib.parse import quote

from db import journal_clotures as jc

CLE_ETAT = 'restauration_a_verifier'
LIMITE_DETAIL_AUDIT = 5000
TYPE_AUDIT_RETOUR = 'restauration_retour'
TYPE_AUDIT_LEVEE = 'restauration_etat_leve'
TYPE_AUDIT_REOUVERTURE = 'restauration_reouverture_confirmee'
DESCRIPTION_REOUVERTURE = 'reconstitution après restauration'

class ReouvertureRefusee(ValueError):
    """Documentation retirée de la version publique."""

def _ouvrir_lecture_seule(chemin):
    """Documentation retirée de la version publique."""
    uri = "file:" + quote(Path(chemin).resolve().as_posix(), safe="/:") + "?mode=ro"
    return sqlite3.connect(uri, uri=True)

def _tronquer(texte):
    return str(texte)[:LIMITE_DETAIL_AUDIT] if texte else ''

def decoder_etat(valeur):
    """Documentation retirée de la version publique."""
    if not valeur:
        return []
    try:
        liste = json.loads(valeur)
    except (TypeError, ValueError):
        return []
    return [e for e in liste if isinstance(e, dict)] if isinstance(liste, list) else []

def lire_etat(conn):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ''", (CLE_ETAT,)).fetchone()
    return decoder_etat(ligne[0]) if ligne else []

def ecrire_etat(conn, liste):
    """Documentation retirée de la version publique."""
    conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, '')",
                 (CLE_ETAT, json.dumps(liste, ensure_ascii=False)))

def _rang_d_un_exercice(conn, id_exercice, avec_journal=True):
    """Documentation retirée de la version publique."""
    if avec_journal:
        etat = jc.etat_exercice(conn, id_exercice)
        if etat['etat'] == 'arrete':
            return 2, 'arrete', str(etat['arrete']['date_arrete'] or '')
        if etat['etat'] == 'verrouille':
            return 1, 'verrouille', str(etat['verrouillage']['horodatage'] or '')[:10]
        if etat['etat'] == 'herite':
            return 1, 'clos', ''
        return 0, 'ouvert', ''
    ligne = conn.execute("SELECT statut FROM exercices_comptables WHERE id_exercice = ?", (id_exercice,)).fetchone()
    return (1, 'clos', '') if ligne and ligne[0] == 'clos' else (0, 'ouvert', '')

def _depot_annuel(conn, id_societe, date_debut, date_fin):
    """Documentation retirée de la version publique."""
    return bool(jc._obstacle_depose(conn, {'id_societe': id_societe, 'date_debut': date_debut, 'date_fin': date_fin}))

def lire_faits(chemin):
    """Documentation retirée de la version publique."""
    conn = _ouvrir_lecture_seule(chemin)
    try:
        tables = {ligne[0] for ligne in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        faits = {'societes': {}, 'exercices': {}, 'depots': {}, 'ecritures': {}, 'etat': []}
        if 'societes' in tables:
            for id_societe, nom in conn.execute("SELECT id_societe, nom_societe FROM societes"):
                faits['societes'][id_societe] = {'nom': nom or id_societe, 'registre': False}
        if 'cpt_entites' in tables:
            for id_societe, partie_double in conn.execute("SELECT id_societe, partie_double FROM cpt_entites"):
                if id_societe in faits['societes']:
                    faits['societes'][id_societe]['registre'] = partie_double == 1
        if 'exercices_comptables' in tables:
            avec_journal = 'cpt_journal_clotures' in tables
            avec_depots = 'declarations_deposees' in tables
            lignes = conn.execute("SELECT id_exercice, id_societe, date_debut, date_fin FROM exercices_comptables "
                                  "WHERE COALESCE(archive, 0) = 0 ORDER BY date_debut, id_exercice").fetchall()
            for id_exercice, id_societe, date_debut, date_fin in lignes:
                rang, etat, jour = _rang_d_un_exercice(conn, id_exercice, avec_journal)
                faits['exercices'][(id_societe, date_debut, date_fin)] = {
                    'id_exercice': id_exercice, 'rang': rang, 'etat': etat, 'date': jour,
                    'depot_annuel': _depot_annuel(conn, id_societe, date_debut, date_fin) if avec_depots else False}
        if 'declarations_deposees' in tables:
            for id_societe, nature, debut, fin, date_depot, rectificative in conn.execute(
                    "SELECT id_societe, nature, periode_debut, periode_fin, date_depot, rectificative "
                    "FROM declarations_deposees WHERE archive = 0 ORDER BY id"):
                faits['depots'].setdefault((id_societe, nature, debut, fin), []).append(
                    {'date_depot': date_depot, 'rectificative': int(rectificative or 0)})
        if 'cpt_ecritures' in tables and 'cpt_lignes' in tables and 'exercices_comptables' in tables:
            for (id_societe, debut, fin, empreinte, numero, jour, journal, total) in conn.execute(
                    "SELECT e.id_societe, x.date_debut, x.date_fin, e.empreinte, e.numero, e.date_ecriture, e.journal, "
                    "COALESCE(SUM(l.debit), 0) FROM cpt_ecritures e "
                    "JOIN exercices_comptables x ON x.id_exercice = e.id_exercice "
                    "LEFT JOIN cpt_lignes l ON l.id_ecriture = e.id_ecriture "
                    "WHERE e.statut = 'validee' AND COALESCE(x.archive, 0) = 0 GROUP BY e.id_ecriture"):
                faits['ecritures'][(id_societe, debut, fin, empreinte)] = {
                    'empreinte': empreinte, 'numero': numero, 'date': jour, 'journal': journal, 'total': total}
        if 'parametres' in tables:
            ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ''", (CLE_ETAT,)).fetchone()
            faits['etat'] = decoder_etat(ligne[0]) if ligne else []
        return faits
    finally:
        conn.close()

_LIBELLE_CIBLE = {0: 'ouvert', 1: 'verrouille', 2: 'arrete'}

def _identite(entree):
    return (entree.get('id_societe'), entree.get('date_debut'), entree.get('date_fin'))

def _jeton(resultat):
    brut = json.dumps({c: resultat[c] for c in ('comparaison', 'cote', 'exercices', 'depots', 'depots_annuels', 'ecritures')},
                      sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(brut.encode('utf-8')).hexdigest()

def _resultat(comparaison, cote=None, raison='', exercices=(), depots=(), depots_annuels=(), ecritures=(),
              etat_reference=(), **autres):
    resultat = {'comparaison': comparaison, 'cote': cote, 'raison': raison, 'exercices': list(exercices),
                'depots': list(depots), 'depots_annuels': list(depots_annuels), 'ecritures': list(ecritures),
                'etat_reference': list(etat_reference)}
    resultat.update(autres)
    resultat['jeton'] = _jeton(resultat)
    return resultat

RAISON_LECTURE_IMPOSSIBLE = "lecture impossible ; le détail est dans le journal"

def _journaliser_lecture_impossible(exc):
    logging.getLogger(__name__).error("Comparaison de deux sauvegardes impossible", exc_info=exc)

def _integre(chemin):
    from db import backup
    return backup._verifier_integrite_sqlite(Path(chemin))[0]

def _depots_perdus(liste_reference, liste_cible):
    """Documentation retirée de la version publique."""
    restants = list(liste_cible)
    perdus = []
    for depot in liste_reference:
        if depot in restants:
            restants.remove(depot)
        else:
            perdus.append(depot)
    return perdus

def comparer(chemin_reference, chemin_cible):
    """Documentation retirée de la version publique."""
    try:
        reference = lire_faits(chemin_reference)
    except (sqlite3.Error, OSError) as exc:
        _journaliser_lecture_impossible(exc)
        return _resultat('impossible', 'reference', RAISON_LECTURE_IMPOSSIBLE, cible_corrompue=False)
    try:
        cible = lire_faits(chemin_cible)
    except (sqlite3.Error, OSError) as exc:
        _journaliser_lecture_impossible(exc)
        return _resultat('impossible', 'cible', RAISON_LECTURE_IMPOSSIBLE, etat_reference=reference['etat'],
                         cible_corrompue=not _integre(chemin_cible))
    return comparer_faits(reference, cible)

def comparer_faits(reference, cible):
    """Documentation retirée de la version publique."""
    def societe(id_societe):
        return reference['societes'].get(id_societe) or cible['societes'].get(id_societe) or {}

    exercices, depots_annuels, depots = [], [], []
    for cle, ex_ref in sorted(reference['exercices'].items()):
        ex_cib = cible['exercices'].get(cle)
        id_societe, debut, fin = cle
        info = societe(id_societe)
        base = {'id_societe': id_societe, 'nom_societe': info.get('nom', id_societe), 'avec_registre': bool(info.get('registre')),
                'date_debut': debut, 'date_fin': fin}
        if ex_ref['rang'] >= 1 and (ex_cib is None or ex_cib['rang'] < ex_ref['rang']):
            exercices.append({**base, 'id_exercice': ex_cib['id_exercice'] if ex_cib else '',
                              'rang_reference': ex_ref['rang'], 'etat_reference': ex_ref['etat'],
                              'date_reference': ex_ref['date'],
                              'rang_cible': ex_cib['rang'] if ex_cib else None,
                              'etat_cible': _LIBELLE_CIBLE[ex_cib['rang']] if ex_cib else 'absent',
                              'absent': ex_cib is None})
        if ex_cib is not None and ex_ref['depot_annuel'] and not ex_cib['depot_annuel']:
            depots_annuels.append({**base, 'id_exercice': ex_cib['id_exercice']})
    for cle, liste_ref in sorted(reference['depots'].items()):
        liste_cib = cible['depots'].get(cle, [])
        if len(liste_cib) < len(liste_ref):
            id_societe, nature, debut, fin = cle
            info = societe(id_societe)
            depots.append({'id_societe': id_societe, 'nom_societe': info.get('nom', id_societe),
                           'avec_registre': bool(info.get('registre')), 'nature': nature, 'periode_debut': debut,
                           'periode_fin': fin, 'perdus': _depots_perdus(liste_ref, liste_cib), 'reste': len(liste_cib)})
    for entree in depots_annuels:
        entree['depots'] = [{'nature': d['nature'], 'periode_debut': d['periode_debut'], 'periode_fin': d['periode_fin'],
                             'date_depot': p['date_depot'], 'rectificative': p['rectificative']}
                            for d in depots if d['id_societe'] == entree['id_societe'] and d['nature'] in jc.NATURES_ANNUELLES
                            and d['periode_debut'] <= entree['date_fin'] and d['periode_fin'] >= entree['date_debut']
                            for p in d['perdus']]
    groupes = {}
    for cle, detail in sorted(reference['ecritures'].items(), key=lambda kv: (kv[0][:3], kv[1]['numero'] or 0)):
        if cle not in cible['ecritures']:
            groupes.setdefault(cle[:3], []).append(detail)
    ecritures = []
    for (id_societe, debut, fin), liste in groupes.items():
        info = societe(id_societe)
        ex_cib = cible['exercices'].get((id_societe, debut, fin))
        ecritures.append({'id_societe': id_societe, 'nom_societe': info.get('nom', id_societe),
                          'avec_registre': bool(info.get('registre')), 'date_debut': debut, 'date_fin': fin,
                          'id_exercice': ex_cib['id_exercice'] if ex_cib else '', 'ecritures': liste})
    return _resultat('complete', None, '', exercices, depots, depots_annuels, ecritures, reference['etat'])

def comparer_avec_donnees_actuelles(chemin_sauvegarde):
    """Documentation retirée de la version publique."""
    from db import core
    return comparer(core.DB_PATH, chemin_sauvegarde)

def a_des_retours(resultat):
    """Documentation retirée de la version publique."""
    return resultat['comparaison'] == 'complete' and any(
        resultat[c] for c in ('exercices', 'depots', 'depots_annuels', 'ecritures'))

def a_confirmer(comparaison):
    """Documentation retirée de la version publique."""
    return a_des_retours(comparaison) or (comparaison['comparaison'] == 'impossible' and not comparaison.get('cible_corrompue'))

def retours_de(resultat):
    """Documentation retirée de la version publique."""
    if resultat['comparaison'] != 'complete':
        return {}
    retours = {c: resultat[c] for c in ('exercices', 'depots', 'depots_annuels', 'ecritures') if resultat[c]}
    return retours

def complement_de_confirmation(resultat, motif, initiales):
    """Documentation retirée de la version publique."""
    complement = {'motif': (motif or '').strip(), 'initiales': (initiales or '').strip(),
                  'comparaison': resultat['comparaison'], 'retours': retours_de(resultat)}
    if resultat.get('etat_reference'):
        complement['etat_avant'] = resultat['etat_reference']
    return complement

def _entree_vide(base, date_restauration, copie):
    return {'id_societe': base['id_societe'], 'nom_societe': base.get('nom_societe', base['id_societe']),
            'date_debut': base['date_debut'], 'date_fin': base['date_fin'], 'id_exercice': base.get('id_exercice') or '',
            'avec_registre': bool(base.get('avec_registre')), 'raisons': {},
            'date_restauration': date_restauration, 'copie_securite': copie}

def entrees_de_la_comparaison(retours, date_restauration, copie, origine=None):
    """Documentation retirée de la version publique."""
    entrees = {}

    def entree(base):
        if _identite(base) not in entrees:
            nouvelle = _entree_vide(base, date_restauration, copie)
            if origine:
                nouvelle['origine'] = origine
            entrees[_identite(base)] = nouvelle
        return entrees[_identite(base)]
    for ex in retours.get('exercices') or []:
        entree(ex)['raisons']['rang'] = {'rang': ex['rang_reference'], 'etat': ex['etat_reference'], 'date': ex['date_reference']}
    for ex in retours.get('depots_annuels') or []:
        entree(ex)['raisons']['depot'] = {'depots': ex.get('depots') or []}
    for ex in retours.get('ecritures') or []:
        entree(ex)['raisons']['ecritures'] = [dict(e) for e in ex['ecritures']]
    return list(entrees.values())

def _id_exercice(conn, id_societe, date_debut, date_fin):
    ligne = conn.execute("SELECT id_exercice FROM exercices_comptables WHERE id_societe = ? AND date_debut = ? "
                         "AND date_fin = ? AND COALESCE(archive, 0) = 0 ORDER BY id_exercice LIMIT 1",
                         (id_societe, date_debut, date_fin)).fetchone()
    return ligne[0] if ligne else ''

def _revoir(conn, entree, avec_ecritures):
    """Documentation retirée de la version publique."""
    entree = json.loads(json.dumps(entree))
    id_societe, debut, fin = _identite(entree)
    id_exercice = _id_exercice(conn, id_societe, debut, fin)
    entree['id_exercice'] = id_exercice
    raisons, levees = entree.get('raisons') or {}, []
    if id_exercice and 'rang' in raisons and _rang_d_un_exercice(conn, id_exercice)[0] >= raisons['rang'].get('rang', 1):
        levees.append(('rang', raisons.pop('rang')))
    if id_exercice and 'depot' in raisons and _depot_annuel(conn, id_societe, debut, fin):
        levees.append(('depot', raisons.pop('depot')))
    if avec_ecritures and raisons.get('ecritures'):
        revenues = [e for e in raisons['ecritures'] if conn.execute(
            "SELECT 1 FROM cpt_ecritures WHERE id_societe = ? AND empreinte = ? AND statut = 'validee'",
            (id_societe, e.get('empreinte'))).fetchone()]
        restantes = [e for e in raisons['ecritures'] if e not in revenues]
        if revenues:
            levees.append(('ecritures', revenues))
        if restantes:
            raisons['ecritures'] = restantes
        else:
            raisons.pop('ecritures')
    entree['raisons'] = raisons
    return (entree if raisons else None), levees

def _fusionner(entrees):
    """Documentation retirée de la version publique."""
    fusion = {}
    for entree in entrees:
        cle = _identite(entree)
        if cle not in fusion:
            fusion[cle] = json.loads(json.dumps(entree))
            continue
        cible, raisons = fusion[cle], entree.get('raisons') or {}
        cible['id_exercice'] = cible.get('id_exercice') or entree.get('id_exercice') or ''
        cible['avec_registre'] = bool(cible.get('avec_registre') or entree.get('avec_registre'))
        deja = cible['raisons']
        if 'rang' in raisons and raisons['rang'].get('rang', 0) > deja.get('rang', {}).get('rang', 0):
            deja['rang'] = raisons['rang']
        if 'depot' in raisons:
            reunis = deja.setdefault('depot', {'depots': []})['depots']
            for depot in raisons['depot'].get('depots') or []:
                if depot not in reunis:
                    reunis.append(depot)
        if raisons.get('ecritures'):
            reunies = deja.setdefault('ecritures', [])
            connues = {e.get('empreinte') for e in reunies}
            reunies.extend(e for e in raisons['ecritures'] if e.get('empreinte') not in connues)
    return list(fusion.values())

def fusionner_etat(conn, nouvelles, etat_avant, date_restauration, copie):
    """Documentation retirée de la version publique."""
    gardees = []
    for entree in list(etat_avant or []) + lire_etat(conn):
        revue, _ = _revoir(conn, entree, avec_ecritures=True)
        if revue:
            gardees.append(revue)
    nees = json.loads(json.dumps(list(nouvelles)))
    for entree in nees:
        entree['id_exercice'] = _id_exercice(conn, *_identite(entree))
    return _fusionner(nees + gardees)

def _inserer_audit(conn, type_action, id_exercice, description, detail, id_societe, automatique):
    conn.execute("INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_apres, "
                 "est_automatique, id_societe) VALUES (?, 'exercices_comptables', ?, ?, ?, ?, ?)",
                 (type_action, id_exercice or '', description, _tronquer(detail), 1 if automatique else 0, id_societe))

def reevaluer_a_verifier(conn, id_societe):
    """Documentation retirée de la version publique."""
    entrees = lire_etat(conn)
    if not entrees:
        return []
    nouvelles, levees_totales = [], []
    for entree in entrees:
        if entree.get('id_societe') != id_societe:
            nouvelles.append(entree)
            continue
        revue, levees = _revoir(conn, entree, avec_ecritures=False)
        for raison, detail in levees:
            levees_totales.append((entree, raison))
            _inserer_audit(conn, TYPE_AUDIT_LEVEE, entree.get('id_exercice'),
                           f"Exercice du {jc.fr(entree['date_debut'])} au {jc.fr(entree['date_fin'])} : la raison « {raison} » "
                           "de l'état « à vérifier — restauration » est levée (le fait perdu est rétabli).",
                           json.dumps(detail, ensure_ascii=False), id_societe, True)
        if revue:
            nouvelles.append(revue)
    if nouvelles != entrees:
        ecrire_etat(conn, nouvelles)
    return levees_totales

def confirmer_reouverture(conn, id_societe, date_debut, date_fin, motif, initiales):
    """Documentation retirée de la version publique."""
    motif = (motif or '').strip()
    if not any(c.isalnum() for c in motif):
        raise ReouvertureRefusee("Écrivez le motif de la réouverture (lettres ou chiffres).")
    initiales = (initiales or '').strip()
    entrees = lire_etat(conn)
    cle = (id_societe, date_debut, date_fin)
    retiree = next((e for e in entrees if _identite(e) == cle), None)
    if retiree is None:
        raise ReouvertureRefusee("Cet exercice n'est plus « à vérifier — restauration » : rechargez la page.")
    detail = json.dumps({'motif': motif, 'initiales': initiales, 'ecritures_perdues': (retiree.get('raisons') or {}).get('ecritures', []),
                         'raisons': sorted((retiree.get('raisons') or {}))}, ensure_ascii=False)
    _inserer_audit(conn, TYPE_AUDIT_REOUVERTURE, retiree.get('id_exercice'),
                   f"{DESCRIPTION_REOUVERTURE} : exercice du {jc.fr(date_debut)} au {jc.fr(date_fin)}, {motif} ({initiales})",
                   detail, id_societe, False)
    ecrire_etat(conn, [e for e in entrees if e is not retiree])
    return retiree

def _avec_registre(conn, id_societe):
    ligne = conn.execute("SELECT partie_double FROM cpt_entites WHERE id_societe = ?", (id_societe,)).fetchone()
    return bool(ligne) and ligne[0] == 1

def situation_exercices_a_verifier(etat):
    """Documentation retirée de la version publique."""
    from db import core
    conn = core.get_db()
    try:
        situations = []
        for entree in etat or []:
            id_societe, debut, fin = _identite(entree)
            id_exercice = _id_exercice(conn, id_societe, debut, fin)
            situation = {'existe': bool(id_exercice), 'id_exercice': id_exercice, 'verrouille': False,
                         'verrou_ne_se_leve_plus': False, 'avec_registre': _avec_registre(conn, id_societe)}
            if id_exercice:
                rang, _etat, _ = _rang_d_un_exercice(conn, id_exercice)
                situation['verrouille'] = rang >= 1
                if rang >= 1:
                    obstacles = jc.obstacles_levee(conn, id_exercice, jc.aujourdhui_defaut())
                    situation['verrou_ne_se_leve_plus'] = bool(obstacles) and not obstacles[0].levable
            situations.append(situation)
        return situations
    finally:
        conn.close()
