# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import hashlib
import itertools
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime

import logging

from db import registre_cpt as schema_cpt
from db.declencheurs_connus import message_declencheur
from services.refus_metier import RefusMetier

CHAMPS_EMPREINTE_ENTETE = ('id_societe', 'id_exercice', 'journal', 'date_ecriture', 'piece_ref', 'piece_date',
                           'libelle', 'numero', 'date_validation', 'contrepassation_de', 'origine', 'id_document')
CHAMPS_EMPREINTE_LIGNE = ('rang', 'compte', 'compaux_num', 'compaux_lib', 'libelle', 'debit', 'credit')

MESSAGE_REGIME = "Comptabilité en partie double non exigée pour ce régime"
_ORIGINES_SAISIE = tuple(o for o in schema_cpt.ORIGINES if o != 'contrepassation')
_CHAMPS_MODIFIABLES = ('journal', 'date_ecriture', 'libelle', 'piece_ref', 'piece_date', 'id_exercice',
                       'id_document', 'lignes')
_FORME_COMPTE = re.compile(r'[1-7][0-9]{2,7}')
_FORME_DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
_SAVEPOINTS = itertools.count(1)

class RegistreInvalide(RefusMetier):
    """Documentation retirée de la version publique."""

@contextmanager
def _transaction(conn):
    """Documentation retirée de la version publique."""
    if conn.in_transaction:
        nom = f"cpt_sp_{next(_SAVEPOINTS)}"
        conn.execute(f"SAVEPOINT {nom}")
        try:
            yield
        except BaseException:
            conn.execute(f"ROLLBACK TO {nom}")
            conn.execute(f"RELEASE {nom}")
            raise
        else:
            conn.execute(f"RELEASE {nom}")
    else:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            conn.rollback()
            raise
        else:
            conn.commit()

MESSAGE_REFUS_BASE = "Refusé par la base de données : vérifiez les montants, les dates et les comptes ; le détail est dans le journal."

def _traduire(exc, conn):
    """Documentation retirée de la version publique."""
    declencheur = message_declencheur(conn, exc)
    if declencheur is not None:
        return declencheur
    logging.warning("Refus de la base non montré à l'utilisateur (registre en partie double) : %s", exc, exc_info=exc)
    return MESSAGE_REFUS_BASE

@contextmanager
def _ecriture(conn):
    """Documentation retirée de la version publique."""
    try:
        with _transaction(conn):
            yield
    except RegistreInvalide:
        raise
    except sqlite3.IntegrityError as exc:
        raise RegistreInvalide(_traduire(exc, conn)) from exc

def _texte(valeur, libelle='', obligatoire=False):
    texte = '' if valeur is None else str(valeur).strip()
    if obligatoire and not texte:
        raise RegistreInvalide(f"{libelle} : à renseigner.")
    return texte

def _date_iso(valeur, libelle):
    if isinstance(valeur, datetime):
        valeur = valeur.date()
    if isinstance(valeur, date):
        return valeur.isoformat()
    texte = _texte(valeur, libelle, obligatoire=True)
    if not _FORME_DATE.fullmatch(texte):
        raise RegistreInvalide(f"{libelle} : date AAAA-MM-JJ attendue (reçu « {texte} »).")
    try:
        datetime.strptime(texte, '%Y-%m-%d')
    except ValueError as exc:
        raise RegistreInvalide(f"{libelle} : date inexistante (« {texte} »).") from exc
    return texte

def _date_facultative(valeur, libelle):
    if valeur is None or (isinstance(valeur, str) and not valeur.strip()):
        return ''
    return _date_iso(valeur, libelle)

def _centimes(valeur, libelle):
    """Documentation retirée de la version publique."""
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        raise RegistreInvalide(f"{libelle} : un nombre entier de centimes est attendu (reçu « {valeur} »).")
    if valeur < 0:
        raise RegistreInvalide(f"{libelle} : un montant négatif n'existe pas en partie double ; "
                               "inversez le débit et le crédit.")
    return valeur

def _eur(centimes):
    entier, reste = divmod(centimes, 100)
    return f"{entier:,}".replace(',', ' ') + f",{reste:02d} €"

def _horodatage(maintenant):
    if maintenant is None:
        maintenant = datetime.now()
    if isinstance(maintenant, datetime):
        return maintenant.replace(microsecond=0).isoformat(timespec='seconds')
    texte = str(maintenant).strip()
    try:
        return datetime.strptime(texte, '%Y-%m-%dT%H:%M:%S').isoformat(timespec='seconds')
    except ValueError as exc:
        raise RegistreInvalide(f"Horodatage invalide (« {texte} ») : AAAA-MM-JJTHH:MM:SS attendu.") from exc

def _ligne_en_dict(curseur_ligne, curseur):
    return {d[0]: curseur_ligne[i] for i, d in enumerate(curseur.description)}

def _lire(conn, sql, params=()):
    curseur = conn.execute(sql, params)
    return [_ligne_en_dict(r, curseur) for r in curseur.fetchall()]

def _entete(conn, id_ecriture):
    lignes = _lire(conn, "SELECT * FROM cpt_ecritures WHERE id_ecriture = ?", (id_ecriture,))
    if not lignes:
        raise RegistreInvalide(f"Écriture {id_ecriture} introuvable.")
    return lignes[0]

def _brouillon(conn, id_ecriture):
    entete = _entete(conn, id_ecriture)
    if entete['statut'] != 'brouillon':
        raise RegistreInvalide("Écriture validée : intangible ; corrigez par contrepassation.")
    return entete

def registre_exige(conn, id_societe):
    """Documentation retirée de la version publique."""
    try:
        ligne = conn.execute("SELECT partie_double FROM cpt_entites WHERE id_societe = ?", (id_societe,)).fetchone()
    except sqlite3.OperationalError:
        return False
    return bool(ligne) and ligne[0] == 1

def verifier_registre(conn):
    """Documentation retirée de la version publique."""
    presents = {(ligne[0], ligne[1]) for ligne in
                conn.execute("SELECT type, name FROM sqlite_master WHERE type IN ('table', 'trigger')").fetchall()}
    manquants = [f"table {nom}" for nom in schema_cpt.TABLES_REGISTRE if ('table', nom) not in presents]
    for nom, nature in schema_cpt.declencheurs_ecart(conn):
        manquants.append(f"déclencheur {nom}" if nature == 'absent' else f"déclencheur {nom} (texte modifié)")
    return manquants

def _exiger_registre(conn, id_societe):
    manquants = verifier_registre(conn)
    if manquants:
        raise RegistreInvalide(
            "Registre comptable incomplet, écriture refusée par précaution : manque " + ', '.join(manquants[:5])
            + (f" (et {len(manquants) - 5} autre(s))" if len(manquants) > 5 else '')
            + ". Relancez le logiciel (il repose les verrous) ou contactez le support.")
    if not registre_exige(conn, id_societe):
        raise RegistreInvalide(MESSAGE_REGIME)

def calculer_empreinte(entete, lignes):
    """Documentation retirée de la version publique."""
    donnees = {
        'entete': {c: entete.get(c) for c in CHAMPS_EMPREINTE_ENTETE},
        'lignes': [{c: ligne.get(c) for c in CHAMPS_EMPREINTE_LIGNE}
                   for ligne in sorted(lignes, key=lambda x: x['rang'])],
    }
    texte = json.dumps(donnees, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(texte.encode('utf-8')).hexdigest()

def _lignes_de(conn, id_ecriture):
    return _lire(conn, "SELECT * FROM cpt_lignes WHERE id_ecriture = ? ORDER BY rang", (id_ecriture,))

def empreinte_stockee_valide(conn, id_ecriture):
    """Documentation retirée de la version publique."""
    entete = _entete(conn, id_ecriture)
    return entete['empreinte'] is not None and entete['empreinte'] == calculer_empreinte(
        entete, _lignes_de(conn, id_ecriture))

def ajouter_compte(conn, id_societe, compte, libelle):
    """Documentation retirée de la version publique."""
    compte = _texte(compte, 'Compte', obligatoire=True)
    libelle = _texte(libelle, 'Libellé du compte', obligatoire=True)
    if not _FORME_COMPTE.fullmatch(compte):
        raise RegistreInvalide("Compte : 3 à 8 chiffres, le premier entre 1 et 7.")
    with _ecriture(conn):
        _exiger_registre(conn, id_societe)
        existant = conn.execute("SELECT actif FROM cpt_plan WHERE id_societe = ? AND compte = ?",
                                (id_societe, compte)).fetchone()
        if existant:
            raise RegistreInvalide(f"Le compte {compte} existe déjà dans le plan de cette entité"
                                   + (" (désactivé : réactivez-le)." if existant[0] == 0 else "."))
        conn.execute("INSERT INTO cpt_plan (id_societe, compte, libelle, actif, origine) VALUES (?, ?, ?, 1, 'ajout')",
                     (id_societe, compte, libelle))

def _changer_actif(conn, id_societe, compte, actif):
    compte = _texte(compte, 'Compte', obligatoire=True)
    with _ecriture(conn):
        _exiger_registre(conn, id_societe)
        n = conn.execute("UPDATE cpt_plan SET actif = ? WHERE id_societe = ? AND compte = ?",
                         (actif, id_societe, compte)).rowcount
        if n != 1:
            raise RegistreInvalide(f"Le compte {compte} n'existe pas dans le plan de cette entité.")

def desactiver_compte(conn, id_societe, compte):
    """Documentation retirée de la version publique."""
    _changer_actif(conn, id_societe, compte, 0)

def reactiver_compte(conn, id_societe, compte):
    """Documentation retirée de la version publique."""
    _changer_actif(conn, id_societe, compte, 1)

def ajouter_tiers(conn, id_societe, code, libelle, type_tiers, id_locataire=None):
    """Documentation retirée de la version publique."""
    code = _texte(code, 'Code du tiers', obligatoire=True)
    libelle = _texte(libelle, 'Libellé du tiers', obligatoire=True)
    if type_tiers not in schema_cpt.TYPES_TIERS:
        raise RegistreInvalide("Type de tiers : " + ', '.join(schema_cpt.TYPES_TIERS) + ".")
    with _ecriture(conn):
        _exiger_registre(conn, id_societe)
        if conn.execute("SELECT 1 FROM cpt_tiers WHERE id_societe = ? AND code = ?", (id_societe, code)).fetchone():
            raise RegistreInvalide(f"Le tiers {code} existe déjà pour cette entité.")
        conn.execute("INSERT INTO cpt_tiers (id_societe, code, libelle, type, id_locataire) VALUES (?, ?, ?, ?, ?)",
                     (id_societe, code, libelle, type_tiers, id_locataire or None))

def _exiger_compte_autorise(conn, id_exercice, compte, origine=None):
    """Documentation retirée de la version publique."""
    if schema_cpt.compte_supprime_pour_exercice(conn, id_exercice, compte):
        raise RegistreInvalide(schema_cpt.message_compte_supprime(compte) if origine is None
                               else schema_cpt.message_contrepassation_compte_supprime(conn, compte, origine))

def _exiger_exercice_non_verrouille(conn, id_exercice):
    """Documentation retirée de la version publique."""
    from db import journal_clotures
    message = journal_clotures.message_si_verrouille(conn, id_exercice)
    if message:
        raise RegistreInvalide(message)

def _inserer_ligne(conn, entete, compte, debit, credit, libelle, compaux_num):
    compte = _texte(compte, 'Compte', obligatoire=True)
    _exiger_compte_autorise(conn, entete['id_exercice'], compte)
    debit = _centimes(debit or 0, 'Débit')
    credit = _centimes(credit or 0, 'Crédit')
    if (debit > 0) == (credit > 0):
        raise RegistreInvalide("Une ligne porte soit un débit, soit un crédit, jamais les deux ni aucun.")
    compaux_num = _texte(compaux_num, 'Tiers') or None
    compaux_lib = None
    if compaux_num is not None:
        tiers = conn.execute("SELECT libelle FROM cpt_tiers WHERE id_societe = ? AND code = ?",
                             (entete['id_societe'], compaux_num)).fetchone()
        if not tiers:
            raise RegistreInvalide(f"Tiers « {compaux_num} » inconnu de cette entité : créez-le d'abord.")
        compaux_lib = tiers[0]
    libelle = _texte(libelle) or entete['libelle']
    rang = conn.execute("SELECT COALESCE(MAX(rang), 0) + 1 FROM cpt_lignes WHERE id_ecriture = ?",
                        (entete['id_ecriture'],)).fetchone()[0]
    return conn.execute(
        "INSERT INTO cpt_lignes (id_ecriture, rang, compte, compaux_num, compaux_lib, libelle, debit, credit) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (entete['id_ecriture'], rang, compte, compaux_num, compaux_lib, libelle, debit, credit)).lastrowid

def _inserer_entete(conn, id_societe, id_exercice, journal, date_ecriture, libelle, piece_ref, piece_date,
                    origine, id_document, contrepassation_de=None):
    return conn.execute(
        "INSERT INTO cpt_ecritures (id_societe, id_exercice, journal, date_ecriture, piece_ref, piece_date, libelle, "
        "statut, origine, id_document, contrepassation_de) VALUES (?, ?, ?, ?, ?, ?, ?, 'brouillon', ?, ?, ?)",
        (id_societe, id_exercice, journal, date_ecriture, piece_ref, piece_date, libelle, origine, id_document,
         contrepassation_de)).lastrowid

def _poser_lignes(conn, id_ecriture, lignes):
    entete = _entete(conn, id_ecriture)
    for ligne in lignes or ():
        _inserer_ligne(conn, entete, ligne.get('compte'), ligne.get('debit'), ligne.get('credit'),
                       ligne.get('libelle'), ligne.get('compaux_num'))

def creer_brouillon(conn, id_societe, id_exercice, journal, date_ecriture, libelle, piece_ref='', piece_date='',
                    lignes=(), origine='manuel', id_document=None):
    """Documentation retirée de la version publique."""
    if origine not in _ORIGINES_SAISIE:
        raise RegistreInvalide("Origine : " + ', '.join(_ORIGINES_SAISIE)
                               + " (la contrepassation se crée par `contrepasser`).")
    libelle = _texte(libelle, "Libellé de l'écriture", obligatoire=True)
    journal = _texte(journal, 'Journal', obligatoire=True)
    date_ecriture = _date_iso(date_ecriture, "Date de l'écriture")
    piece_date = _date_facultative(piece_date, 'Date de la pièce')
    with _ecriture(conn):
        _exiger_registre(conn, id_societe)
        _exiger_exercice_non_verrouille(conn, _texte(id_exercice, 'Exercice', obligatoire=True))
        id_ecriture = _inserer_entete(conn, id_societe, _texte(id_exercice, 'Exercice', obligatoire=True), journal,
                                      date_ecriture, libelle, _texte(piece_ref), piece_date, origine,
                                      id_document or None)
        _poser_lignes(conn, id_ecriture, lignes)
    return id_ecriture

def ajouter_ligne(conn, id_ecriture, compte, debit=0, credit=0, libelle=None, compaux_num=None):
    """Documentation retirée de la version publique."""
    with _ecriture(conn):
        entete = _brouillon(conn, id_ecriture)
        _exiger_registre(conn, entete['id_societe'])
        _exiger_exercice_non_verrouille(conn, entete['id_exercice'])
        return _inserer_ligne(conn, entete, compte, debit, credit, libelle, compaux_num)

def modifier_brouillon(conn, id_ecriture, **champs):
    """Documentation retirée de la version publique."""
    inconnus = [c for c in champs if c not in _CHAMPS_MODIFIABLES]
    if inconnus:
        raise RegistreInvalide("Champ non modifiable : " + ', '.join(sorted(inconnus)) + ".")
    valeurs = {}
    if 'date_ecriture' in champs:
        valeurs['date_ecriture'] = _date_iso(champs['date_ecriture'], "Date de l'écriture")
    if 'piece_date' in champs:
        valeurs['piece_date'] = _date_facultative(champs['piece_date'], 'Date de la pièce')
    if 'libelle' in champs:
        valeurs['libelle'] = _texte(champs['libelle'], "Libellé de l'écriture", obligatoire=True)
    if 'journal' in champs:
        valeurs['journal'] = _texte(champs['journal'], 'Journal', obligatoire=True)
    if 'id_exercice' in champs:
        valeurs['id_exercice'] = _texte(champs['id_exercice'], 'Exercice', obligatoire=True)
    if 'piece_ref' in champs:
        valeurs['piece_ref'] = _texte(champs['piece_ref'])
    if 'id_document' in champs:
        valeurs['id_document'] = champs['id_document'] or None
    with _ecriture(conn):
        entete = _brouillon(conn, id_ecriture)
        _exiger_registre(conn, entete['id_societe'])
        _exiger_exercice_non_verrouille(conn, entete['id_exercice'])
        if 'id_exercice' in valeurs:
            _exiger_exercice_non_verrouille(conn, valeurs['id_exercice'])

        if 'lignes' in champs:
            conn.execute("DELETE FROM cpt_lignes WHERE id_ecriture = ?", (id_ecriture,))
        elif 'id_exercice' in valeurs:

            for (compte,) in conn.execute("SELECT DISTINCT compte FROM cpt_lignes WHERE id_ecriture = ? ORDER BY compte",
                                          (id_ecriture,)).fetchall():
                _exiger_compte_autorise(conn, valeurs['id_exercice'], compte)
        if valeurs:
            colonnes = ', '.join(f"{c} = ?" for c in valeurs)
            conn.execute(f"UPDATE cpt_ecritures SET {colonnes} WHERE id_ecriture = ?",
                         (*valeurs.values(), id_ecriture))
        if 'lignes' in champs:
            _poser_lignes(conn, id_ecriture, champs['lignes'])

def supprimer_brouillon(conn, id_ecriture):
    """Documentation retirée de la version publique."""
    with _ecriture(conn):
        entete = _brouillon(conn, id_ecriture)
        _exiger_registre(conn, entete['id_societe'])
        conn.execute("DELETE FROM cpt_lignes WHERE id_ecriture = ?", (id_ecriture,))
        conn.execute("DELETE FROM cpt_ecritures WHERE id_ecriture = ?", (id_ecriture,))

def _valider_dans_transaction(conn, id_ecriture, maintenant):
    entete = _brouillon(conn, id_ecriture)
    lignes = _lignes_de(conn, id_ecriture)
    total_debit = sum(ligne['debit'] for ligne in lignes)
    total_credit = sum(ligne['credit'] for ligne in lignes)
    for ligne in lignes:
        _exiger_compte_autorise(conn, entete['id_exercice'], ligne['compte'])
    if len(lignes) >= 2 and total_debit != total_credit:
        raise RegistreInvalide(f"Écriture non équilibrée : débit {_eur(total_debit)}, crédit {_eur(total_credit)} "
                               f"(écart {_eur(abs(total_debit - total_credit))}).")

    conn.execute("UPDATE cpt_lignes SET libelle = ? WHERE id_ecriture = ? AND length(trim(COALESCE(libelle, ''))) = 0",
                 (entete['libelle'], id_ecriture))
    conn.execute(
        "UPDATE cpt_lignes SET compaux_lib = (SELECT t.libelle FROM cpt_tiers t WHERE t.id_societe = ? "
        "AND t.code = cpt_lignes.compaux_num) WHERE id_ecriture = ? AND compaux_num IS NOT NULL",
        (entete['id_societe'], id_ecriture))
    numero = conn.execute(
        "SELECT COALESCE(MAX(numero), 0) + 1 FROM cpt_ecritures WHERE statut = 'validee' AND id_societe = ? "
        "AND id_exercice = ?", (entete['id_societe'], entete['id_exercice'])).fetchone()[0]
    date_validation = _horodatage(maintenant)
    derniere = conn.execute("SELECT MAX(date_validation) FROM cpt_ecritures WHERE statut = 'validee' "
                            "AND id_exercice = ?", (entete['id_exercice'],)).fetchone()[0]
    if derniere and date_validation < derniere:
        raise RegistreInvalide(f"L'horloge de l'ordinateur ({date_validation}) précède la dernière validation de "
                               f"l'exercice ({derniere}) : vérifiez la date et l'heure du poste.")
    entete.update(numero=numero, date_validation=date_validation)
    empreinte = calculer_empreinte(entete, _lignes_de(conn, id_ecriture))
    n = conn.execute(
        "UPDATE cpt_ecritures SET statut = 'validee', numero = ?, date_validation = ?, empreinte = ? "
        "WHERE id_ecriture = ? AND statut = 'brouillon'", (numero, date_validation, empreinte, id_ecriture)).rowcount
    if n != 1:
        raise RegistreInvalide("Validation impossible : l'écriture a changé entre-temps.")
    return {'id_ecriture': id_ecriture, 'numero': numero, 'date_validation': date_validation,
            'empreinte': empreinte}

def valider(conn, id_ecriture, maintenant=None):
    """Documentation retirée de la version publique."""
    with _ecriture(conn):
        entete = _entete(conn, id_ecriture)
        _exiger_registre(conn, entete['id_societe'])
        _exiger_exercice_non_verrouille(conn, entete['id_exercice'])
        return _valider_dans_transaction(conn, id_ecriture, maintenant)

def _refuser_contrepassation_de_resultat(conn, origine, id_ecriture):
    """Documentation retirée de la version publique."""
    from db import journal_clotures
    exercice = journal_clotures.exercice(conn, origine['id_exercice'])
    if not exercice or exercice['statut'] != 'clos':
        return
    if journal_clotures.profil_de_l_exercice(conn, origine['id_exercice']) not in ('societe_is', 'exploitant'):
        return
    if not any(str(ligne['compte'])[:1] in ('6', '7') for ligne in _lignes_de(conn, id_ecriture)):
        return
    raise RegistreInvalide("Contrepassation refusée : elle reprendrait des charges ou des produits d'un exercice "
                           "verrouillé. " + journal_clotures.message_exercice_verrouille(conn, origine['id_exercice'], restauration=False))

def contrepasser(conn, id_ecriture, date_ecriture, motif, maintenant=None):
    """Documentation retirée de la version publique."""
    date_ecriture = _date_iso(date_ecriture, 'Date de la contrepassation')
    motif = _texte(motif, 'Motif de la contrepassation', obligatoire=True)
    with _ecriture(conn):
        origine = _entete(conn, id_ecriture)
        _exiger_registre(conn, origine['id_societe'])
        if origine['statut'] != 'validee':
            raise RegistreInvalide("Un brouillon se corrige ou se supprime directement ; on ne contrepasse qu'une "
                                   "écriture validée.")
        if origine['contrepassation_de'] is not None:
            raise RegistreInvalide("Cette écriture est déjà une contrepassation : on ne contrepasse pas une "
                                   "contrepassation.")
        if conn.execute("SELECT 1 FROM cpt_ecritures WHERE contrepassation_de = ?", (id_ecriture,)).fetchone():
            raise RegistreInvalide("Cette écriture a déjà été contrepassée.")
        if date_ecriture < origine['date_ecriture']:
            raise RegistreInvalide(f"La contrepassation ne peut pas précéder l'écriture d'origine "
                                   f"({origine['date_ecriture']}).")
        exercice = conn.execute(
            "SELECT id_exercice FROM exercices_comptables WHERE id_societe = ? AND date_debut <= ? AND date_fin >= ? "
            "AND statut = 'ouvert' AND COALESCE(archive, 0) = 0 ORDER BY date_debut",
            (origine['id_societe'], date_ecriture, date_ecriture)).fetchone()
        if not exercice:
            raise RegistreInvalide(f"Aucun exercice « ouvert » (ni « à vérifier », ni clos, ni archivé) de cette "
                                   f"entité ne couvre le {date_ecriture} : ouvrez l'exercice ou choisissez une date "
                                   "dans un exercice ouvert.")
        _exiger_exercice_non_verrouille(conn, exercice[0])
        nouvelle = _inserer_entete(
            conn, origine['id_societe'], exercice[0], origine['journal'], date_ecriture,
            f"Contrepassation n° {origine['numero']} : {motif}", origine['piece_ref'], origine['piece_date'],
            'contrepassation', origine['id_document'], contrepassation_de=id_ecriture)
        entete = _entete(conn, nouvelle)
        for ligne in _lignes_de(conn, id_ecriture):
            _exiger_compte_autorise(conn, exercice[0], ligne['compte'], origine=origine)
            rang = ligne['rang']
            conn.execute(
                "INSERT INTO cpt_lignes (id_ecriture, rang, compte, compaux_num, compaux_lib, libelle, debit, credit) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (entete['id_ecriture'], rang, ligne['compte'], ligne['compaux_num'], ligne['compaux_lib'],
                 ligne['libelle'], ligne['credit'], ligne['debit']))
        _refuser_contrepassation_de_resultat(conn, origine, id_ecriture)
        _valider_dans_transaction(conn, nouvelle, maintenant)
        return nouvelle
