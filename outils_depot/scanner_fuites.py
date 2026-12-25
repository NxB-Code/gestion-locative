#!/usr/bin/env python3
"""Scanner de fuites du dépôt : bloque tout envoi qui contiendrait une donnée personnelle ou un secret.

Ce que le scanner cherche, dans CHAQUE fichier de l'arbre (sauf le dossier .git) :
- iban : IBAN dont la clé de contrôle (modulo 97) est juste ;
- bic : code BIC d'une banque française (4 lettres + FR + 2, avec ou sans 3 de plus) ;
- siren / siret : 9 ou 14 chiffres (espaces admis) dont la clé de Luhn est juste ;
- rib : RIB français (banque, guichet, compte, clé RIB juste) ;
- secu : numéro de sécurité sociale (13 caractères + clé de 2 chiffres, clé juste seulement) ;
- base64:<type> : un constat trouvé dans une suite base64 décodée (24 caractères ou plus) ;
- telephone : numéro français (0X XX XX XX XX ou +33) ;
- courriel : adresse électronique, sauf domaines réservés aux exemples (example.com, .test, .invalid...) ;
- adresse : numéro + type de voie (rue, avenue, chemin...), avec ou sans code postal ;
- chemin_windows : chemin de poste de travail (C:\\Users\\...) ;
- mot_interdit : motifs d'une liste PRIVÉE (--mots-interdits), jamais publiée ; les MONTANTS de cette liste sont aussi
  cherchés sous toutes leurs formes d'écriture (une décimale, collés à une lettre, dans un identifiant, euros ronds…) ;
- montant_rond_a_relire : entier nu qui, lu en euros, vaut un montant de la liste, mais petit (< 1 000) ou dans la plage
  des années, sans mot de montant à côté : listé à part, à relire, NON bloquant ;
- code_postal_prive : code postal d'une liste PRIVÉE (--codes-postaux), écrit comme dans une adresse : suivi d'un
  nom de commune, précédé d'un nom de commune, ou valeur d'un champ code postal (cp, code_postal) ;
- provenance_reelle : une ligne qui dit qu'une valeur vient du vrai dossier (« base réelle », « base de production »,
  « cas réel », « en prod », « données réelles », « vraie base », « base du bailleur ») ; la valeur du constat est la
  LIGNE entière, pour qu'une exception admette une ligne précise et jamais un fichier entier ;
- identifiant_piece : identifiant de pièce de la base (DOC- suivi de 12 caractères hexadécimaux) ;
- identifiant_associe : identifiant nominatif d'associé (ASS-<SOCIÉTÉ>-<NOM>-<INITIALE>) ;
- binaire, taille, fins_de_ligne : fichier binaire, fichier trop gros, fins de ligne mêlées. La valeur d'un binaire est
  « taille sha256:empreinte » ; son exception nomme UN fichier et cette valeur exacte, toute autre forme est refusée ;
- ligne_exacte (type d'EXCEPTION seulement) : « ligne_exacte | chemin exact | ligne sha256:empreinte | raison » admet un
  mot_interdit lu en entier dans la ligne qui a cette empreinte. Un caractère changé, une autre ligne : refus.

Tout constat fait échouer le scanner (code 1). Une exception n'est admise que si elle est ÉCRITE dans un fichier
d'exceptions, avec sa raison : « type | chemin (motif glob) | valeur (expression rationnelle, entière) | raison ».
Une exception qui ne sert plus est signalée (elle ne bloque pas).

Usage : python -I scanner_fuites.py RACINE [--mots-interdits F] [--codes-postaux F] [--exceptions F ...] [--rapport F.json]
Codes : 0 = aucun constat ; 1 = constats ; 2 = erreur d'usage (liste vide, fichier absent) ou passage en échec.

Passage parallèle (18/12/2026) : à partir de 64 fichiers, les fichiers sont lus par des processus à part (au plus 12,
en priorité basse, sans entamer 10 Go de mémoire libre, séquentiel si la mémoire libre est inconnue) ; le rapport est
identique à celui du passage séquentiel. Un processus en défaut fait échouer le passage entier (code 2), jamais un
rapport partiel ; les autres processus sont alors arrêtés aussitôt. Dans les deux modes, un fichier illisible ou disparu
et un réglage faux font aussi échouer le passage (code 2, avec le seul type de l'erreur). Réglages facultatifs, par
l'environnement, en nombres entiers : SCANNER_FUITES_PROCESSUS (1 = séquentiel), SCANNER_FUITES_SEUIL,
SCANNER_FUITES_DELAI (secondes).
"""
from __future__ import annotations

import argparse
import base64
import binascii
import fnmatch
import hashlib
import html
import json
import os
import pickle
import re
import subprocess
import sys
import threading
import time
import types
import unicodedata
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from pathlib import Path

SOULIGNE_NEUTRE = '\x01'  # remplace « _ » pendant la recherche des mots interdits (voir lire_mots_interdits)
TAILLE_MAX = 600_000  # octets ; au-delà, constat « taille » sauf exception écrite
DOMAINES_EXEMPLES = ('example.com', 'example.org', 'example.net', 'example.fr', 'exemple.fr', 'exemple.com',
                     'exemple.test', 'exemple.invalid', 'users.noreply.github.com')
SUFFIXES_EXEMPLES = ('.test', '.invalid', '.example', '.localhost', '.local')

# Casse ignorée (14/12/2026, trou B1) : la clé est contrôlée sur la forme en majuscules, la valeur signalée reste
# celle écrite dans le fichier.
RE_IBAN = re.compile(r'\b([A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?)\b', re.IGNORECASE)
# Numéro de sécurité sociale (B3) : sexe 1 ou 2, année, mois, département (2A et 2B admis), commune, ordre, clé.
# Ronde 2 (S5) : 1er chiffre 1, 2, 3, 4, 7 ou 8 (numéros d'attente compris), mois sur 2 chiffres quelconques ; la clé
# juste, seule, évite les faux constats.
RE_SECU = re.compile(r'(?<![\w.,])([1-478] ?\d{2} ?\d{2} ?(?:\d{2}|2[AaBb]) ?\d{3} ?\d{3} ?\d{2})(?![\w,]|\.\d)')
# Suites base64 (B5) : 24 caractères ou plus, suivis de 0 à 2 « = ».
# Ronde 2 (S1) : alphabet standard ET alphabet URL (« - » et « _ »), avec ou sans remplissage.
RE_BASE64 = re.compile(r'(?<![A-Za-z0-9+/_-])([A-Za-z0-9+/_-]{24,}={0,2})(?![A-Za-z0-9+/_=-])')
# Chemins où le base64 n'est PAS lu : empreintes de paquets (uv.lock) et bibliothèques tierces (static/vendor) y
# sont pleines de suites base64 sans rapport avec une donnée du bailleur.
# Ronde 2 (S4) : exemptions les plus étroites possibles. uv.lock par égalité STRICTE du chemin ; sous static/vendor/,
# seulement les fichiers de bibliothèque (extensions ci-dessous) : un autre fichier y est lu.
CHEMINS_SANS_BASE64 = ('Application_Gestion_Locative/uv.lock',)
DOSSIERS_SANS_BASE64 = ('Application_Gestion_Locative/static/vendor/',)
EXTENSIONS_SANS_BASE64 = ('.js', '.css', '.map', '.woff', '.woff2')
# Types que ne couvre jamais une exception de type « * » (B6) : seule une exception qui les nomme les admet.
TYPES_SANS_JOKER = ('mot_interdit', 'code_postal_prive', 'binaire')
# Exception d'un fichier binaire (décembre 2026) : un chemin sans motif, la taille et l'empreinte. Rien de plus large.
RE_VALEUR_BINAIRE = re.compile(r'\d+ sha256:[0-9a-f]{64}')
# Exception d'une ligne exacte : pour un nombre qui n'est là que par hasard, dans l'empreinte d'un paquet (uv.lock).
RE_VALEUR_LIGNE = re.compile(r'ligne sha256:[0-9a-f]{64}')
# Lecture sur deux lignes (B4) : types faits de chiffres (jointure sans espace), puis types admis avec une espace.
TYPES_DEUX_LIGNES_CHIFFRES = ('iban', 'secu', 'siren', 'siret', 'telephone')
TYPES_DEUX_LIGNES_ESPACE = TYPES_DEUX_LIGNES_CHIFFRES + ('courriel', 'mot_interdit')
# Commune après un code postal (B2) : pas un constat si le mot qui suit le nombre est une UNITÉ ou un mot-clé SQL.
# Ronde 5a (B1) : deux ensembles nommés. Les UNITÉS monétaires et de durée écartent le constat PARTOUT (« Total :
# 99001 EUR », « 99002 MOIS »), en majuscules comme en casse mixte. Les mots-clés SQL ne l'écartent que dans une
# zone de requête (S9), et seulement en majuscules : hors requête, « 99003 BY » ou « 99004 CASE PILOTE » sont vus.
# (Ronde 6, N9 : les nombres de ces commentaires sont de la série 99, jamais un code postal réel.)
MOTS_UNITES = frozenset({'EUR', 'EURO', 'EUROS', 'HT', 'TTC', 'CENTIMES', 'MOIS', 'JOURS', 'ANS', 'TOTAL', 'LIGNES'})
MOTS_SQL = frozenset({'WHERE', 'AND', 'OR', 'FROM', 'SET', 'VALUES', 'ORDER', 'GROUP', 'LIMIT', 'NULL', 'NOT', 'IN', 'IS',
                      'AS', 'BY', 'ON', 'ASC', 'DESC', 'CASE', 'WHEN', 'THEN', 'ELSE', 'END', 'LIKE', 'JOIN', 'HAVING',
                      'UNION', 'OFFSET', 'INTO'})
RE_BIC = re.compile(r'\b([A-Z]{4}FR[A-Z0-9]{2}(?:[A-Z0-9]{3})?)\b')
# Bornes : ni chiffre, ni lettre, ni virgule autour (les empreintes hexadécimales de uv.lock ne comptent pas).
# Ronde 5a (F3) : un souligné devant (« siren_<9 chiffres> ») compte comme une espace.
# Ronde 6 (N3) : le souligné devant n'est admis que derrière « siren_ » ou « siret_ » (« test_<siren> » ne sort plus).
RE_CHIFFRES = re.compile(r'(?:(?<!\w)|(?i:(?<=siren_)|(?<=siret_)))(?<![.,])(\d{3} ?\d{3} ?\d{3}(?: ?\d{5})?)(?![\w,]|\.\d)')
# F3 : numéro de TVA intracommunautaire « FR » (toute casse) + clé de 2 chiffres + 9 chiffres (séparateurs facultatifs) ;
# le SIREN (groupe 1, tel qu'écrit) est signalé si ses 9 chiffres ont une clé de Luhn juste. N3 : une seule constat par
# numéro (la recherche des SIREN saute les chiffres déjà vus ici).
RE_TVA = re.compile(r'(?i)(?<![^\W_])FR[ .-]?\d{2}[ .-]?(\d{3}[ .-]?\d{3}[ .-]?\d{3})(?!\d)')
# F4 : numéro de téléphone français : +33 / (+33) / 0033 / 00 33 avec « (0) » facultatif, ou 0 ; séparateurs espace,
# point, tiret ; la barre seulement si les QUATRE séparateurs sont des barres (N1 : « 05/12/2026 18:00 » n'est pas un
# numéro) ; un souligné devant n'est admis que derrière un mot de téléphone (« tel_0612345678 », pas « ref_… »).
RE_TEL = re.compile(r'(?:(?<!\w)|(?i:(?<=tel_)|(?<=tél_)|(?<=telephone_)|(?<=téléphone_)|(?<=portable_)|(?<=mobile_)'
                    r'|(?<=fax_)|(?<=gsm_)))(?<!\+)((?:\(?\+33\)?[ .]?(?:\(0\)[ .]?)?|00[ .]?33[ .]?(?:\(0\)[ .]?)?|0)[1-9]'
                    r'(?:(?:[ .\-]?\d{2}){4}|(?:/\d{2}){4}))(?!\w)')
RE_COURRIEL = re.compile(r'\b([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b')
# F5 : IBAN dont le pays est connu : longueur du pays, séparateurs libres (espace, tabulation, point, tiret) entre les
# caractères ; pour un autre pays, la règle des groupes de 4 (RE_IBAN) reste.
LONGUEUR_IBAN = {'FR': 27, 'MC': 27, 'DE': 22, 'BE': 16, 'ES': 24, 'IT': 27, 'LU': 20, 'CH': 21, 'GB': 22, 'NL': 18,
                 'PT': 25}
RE_IBAN_DEBUT = re.compile(r'(?<![^\W_])([A-Za-z]{2})\d{2}')
# F5 : RIB français (banque 5, guichet 5, compte 11, clé 2), séparés ou introduits par des mots ; clé RIB juste seulement.
RE_RIB_SEPARE = re.compile(r'(?<![^\W_])(\d{5})[ \t.-]+(\d{5})[ \t.-]+([0-9A-Za-z]{11})[ \t.-]+(\d{2})(?![^\W_])')
RE_RIB_MOTS = re.compile(r'(?i)(?<![^\W_])(?:banque\s*:?\s*)?(\d{5})\s*[,;]?\s*guichet\s*:?\s*(\d{5})\s*[,;]?\s*'
                         r'compte\s*:?\s*([0-9A-Z]{11})\s*[,;]?\s*cl[ée]\s*:?\s*(\d{2})(?![^\W_])')
# N6 : les quatre champs d'un RIB à la suite sur la ligne, séparés chacun par 1 à 40 caractères qui ne sont pas des
# chiffres (guillemets, virgules, deux-points, noms de champs) ; ou les 23 caractères collés (aucun chiffre collé).
RE_RIB_CHAMPS = re.compile(r'(?<![^\W_])(\d{5})\D{1,40}?(\d{5})\D{1,40}?([0-9A-Za-z]{11})\D{1,40}?(\d{2})(?!\d)')
RE_RIB_COLLE = re.compile(r'(?<!\d)(\d{5})(\d{5})([0-9A-Za-z]{11})(\d{2})(?!\d)')
LETTRES_RIB = {c: str(n) for n, lettres in enumerate(('AJ', 'BKS', 'CLT', 'DMU', 'ENV', 'FOW', 'GPX', 'HQY', 'IRZ'), 1)
               for c in lettres}
# Voies. F6 : bld, rte, chem sans condition ; av, imp, all, pl (ambiguës : « 12 all tests ») seulement suivies d'un
# point, ou d'une espace puis de de/du/des/d'/la/le/les, ou d'un mot qui commence par une MAJUSCULE.
# Ronde 6 (N2) : l'abréviation ambiguë est en minuscules (« 12 All Items » n'est pas une adresse), sauf suivie d'un point.
VOIES_AMBIGUES = (r"(?i:av|imp|all|pl)\.|(?-i:av|imp|all|pl)(?:(?= (?:de|du|des|la|le|les)\b)|(?= d')|(?= (?-i:[A-Z])))")
VOIES_ANCIENNES = (r'rue|avenue|av\.|boulevard|bd|chemin|impasse|all[ée]e|route|quai|square|lotissement|r[ée]sidence|'
                   r'faubourg|esplanade|promenade|mont[ée]e|hameau|sentier|'
                   r"(?:place|cours|passage|cit[ée]|villa|traverse)(?= (?:de|du|des|d'))")
VOIES_ETENDUES = r'bld\.?|chem\.?|rte\.?|' + VOIES_AMBIGUES
# N2 : forme d'AVANT la ronde 5 (numéro de 1 à 3 chiffres, une espace, voie en toutes lettres) : vue sans condition. Forme
# ÉLARGIE (numéro de 4 chiffres, indice d'une lettre MAJUSCULE seule, virgule ou tabulation, voie abrégée ou ambiguë) :
# vue seulement si la voie est suivie d'une espace puis de de/du/des/la/le/les, de « d' » ou d'un mot à majuscule initiale.
SUITE_VOIE = r"(?= (?:de|du|des|la|le|les)\b| d'| (?-i:[A-Z]))"
# R6b-3 : bld, chem, rte (accordées sans condition à la ronde 5) restent vues sans condition dans la branche simple.
RE_ADRESSE = re.compile(r'(?i)(?<![\w.,])((?:\d{1,3}(?: ?(?:bis|ter))?,? (?:' + VOIES_ANCIENNES + r'|bld\.?|chem\.?|rte\.?)(?:\b|(?<=\.))'
                        r'|\d{1,4}(?: ?(?:bis|ter|quater)| ?(?-i:[A-H])\b)?(?:[ \t]+|[ \t]*,[ \t]*)(?:'
                        + VOIES_ANCIENNES + '|' + VOIES_ETENDUES + r')(?:\b|(?<=\.))' + SUITE_VOIE
                        + r')(?:[^\n"\'<>;|]|\'(?=\w)){0,60})')
# Ronde 2 (S2) : une espace avant le nombre est admise, sauf si elle suit un chiffre, une virgule ou un point (milliers).
RE_CP_VILLE = re.compile(r'(?<![\d,.])(?<![\d,.] )((?:0[1-9]|[1-8]\d|9[0-8])\d{3} [A-ZÉÈ][a-zéèêëàâîïôöûüç][A-Za-zéèêëàâîïôöûüç\' -]{1,30})')
RE_CP_VILLE_MAJ = re.compile(r'(?<![\d,.])(?<![\d,.] )((?:0[1-9]|[1-8]\d|9[0-8])\d{3} ([A-ZÉÈÀÂÊËÎÏÔÖÛÜÇ][A-ZÉÈÀÂÊËÎÏÔÖÛÜÇ\' -]{0,30})(?![a-zà-ÿ]))')   # borne de fin : « 99002 Mois » n'est pas « 99002 M » ; S7 : commune d'une lettre ou plus (« 99005 EU », « 99006 Y »)
RE_MOT_LETTRES = re.compile(r"[A-Za-zÀ-ÿ]+")


# Ronde 4 (S9) : un mot d'arrêt de MOTS_ARRET_CP_MAJ n'écarte le constat que dans une REQUÊTE : la ligne, ou l'une des
# 3 précédentes du même fichier, contient un de ces mots-clés SQL (mots entiers, casse ignorée).
RE_SQL = re.compile(r'(?i)\b(?:SELECT|FROM|WHERE|JOIN|INSERT|UPDATE|DELETE|CASE\s+WHEN)\b')
LIGNES_CONTEXTE_SQL = 3


def commune_signalee(ligne: str, m: re.Match, majuscules: bool, zone_requete: bool = True) -> bool:
    """Le constat « code postal + commune » est-il à signaler ? Un mot d'arrêt juste après le nombre ne l'est pas, sauf
    s'il est collé à un tiret (« 99007 IS-SUR-TILLE »). Plus de longueur minimale (ronde 3, S7) : « 99008 LE MANS »,
    « 99009 ST DENIS » et « 99005 EU » sont vus. Ronde 5a (B1) : une UNITÉ (MOTS_UNITES : EUR, HT, TTC, MOIS, JOURS…)
    écarte le constat partout, en majuscules comme en casse mixte ; un mot-clé SQL (MOTS_SQL) ne l'écarte qu'en
    MAJUSCULES et dans une zone de requête (S9 : « 99010 AS total » en suite de requête) ; hors requête,
    « 99003 BY » ou « 99004 CASE PILOTE » sont vus."""
    debut = m.start(1) + 6
    mot = RE_MOT_LETTRES.match(ligne, debut)
    if mot:
        nom = mot.group(0).upper()
        arret = nom in MOTS_UNITES or (majuscules and zone_requete and nom in MOTS_SQL)
        apres = ligne[mot.end():mot.end() + 1]
        if arret and (apres == '' or (not apres.isalnum() and apres != '-')):
            return False
    return True
RE_CHEMIN = re.compile(r'(?i)([A-Z]:[\\/]+Users[\\/]+[^\s"\'<>|*?]{1,80})')
# Provenance : une valeur dite venue du vrai dossier (voie B du 13/12/2026 : un tel marqueur bloque l'envoi, sauf
# exception écrite LIGNE par ligne, ou phrase de protection admise par une exception de catégorie).
RE_PROVENANCE = re.compile(r'(?i)(?:base\s+(?:de\s+)?(?:r[ée]elle|prod(?:uction)?)\b|vraie\s+base|base\s+du\s+bailleur'
                           r'|cas\s+r[ée]els?\b|\ben\s+prod\b|donn[ée]es\s+r[ée]elles)')
RE_DOC = re.compile(r'\b(DOC-[0-9a-f]{12})\b')
RE_ASSOCIE = re.compile(r'\b(ASS-[A-Z0-9]+-[A-Z]+-[A-Z])\b')
LONGUEUR_LIGNE_PROVENANCE = 300


def cle_secu_juste(brut: str) -> bool:
    """Clé d'un numéro de sécurité sociale : 97 - (13 premiers caractères modulo 97) ; 2A -> 19 et 2B -> 18."""
    s = brut.replace(' ', '').upper()
    if len(s) != 15:
        return False
    base = s[:13].replace('2A', '19').replace('2B', '18')
    try:
        return 97 - int(base) % 97 == int(s[13:])
    except ValueError:
        return False


# Séparateurs facultatifs entre les chiffres d'un nombre interdit (S6) : espace, point, souligné neutralisé,
# insécable, fine insécable, fine, apostrophe droite et typographique.
SEPARATEURS_CHIFFRES = " .\x01\xa0  '’"


def base64_exempte(rel: str) -> bool:
    """S4 : chemins où le base64 n'est pas lu (empreintes de paquets, bibliothèques tierces)."""
    return rel in CHEMINS_SANS_BASE64 or (rel.startswith(DOSSIERS_SANS_BASE64)
                                          and rel.lower().endswith(EXTENSIONS_SANS_BASE64))


def _octets_base64(brut: str) -> bytes | None:
    """Décodage strict, alphabet standard puis alphabet URL ; remplissage « = » complété s'il manque."""
    s = brut.rstrip('=')
    if len(s) % 4 == 1:
        return None
    s += '=' * (-len(s) % 4)
    for forme in (s, s.replace('-', '+').replace('_', '/')):
        try:
            return base64.b64decode(forme, validate=True)
        except (binascii.Error, ValueError):
            continue
    return None


def _textes_d_octets(octets: bytes) -> list[str]:
    """UTF-8, puis UTF-16 (LE et BE) si les octets nuls font 30 % au moins ; chaque texte doit être imprimable à
    90 % au moins."""
    candidats = []
    try:
        candidats.append(octets.decode('utf-8'))
    except UnicodeDecodeError:
        pass
    if octets.count(0) >= 0.3 * len(octets):
        for codage in ('utf-16-le', 'utf-16-be'):
            try:
                candidats.append(octets.decode(codage))
            except UnicodeDecodeError:
                pass
    textes = []
    for texte in candidats:
        texte = texte.lstrip('﻿')
        if texte and sum(1 for c in texte if c.isprintable() or c in '\n\r\t') >= 0.9 * len(texte):
            textes.append(texte)
    return textes


def texte_base64(brut: str) -> list[str]:
    """Textes lisibles d'une suite base64 (S8 : y compris collée à un autre texte). Essais : la suite entière ; chaque
    segment séparé par « _ » ou « - » de 16 caractères ou plus ; la suite privée de ses 1, 2 ou 3 premiers caractères
    (préfixe pris dans l'alphabet, « cle/ »). Pour chaque décodage, jusqu'à 3 octets illisibles sont retirés en tête
    et en queue avant le contrôle UTF-8 et le seuil de 90 %. Chaque texte n'est renvoyé qu'une fois."""
    essais = [brut] + [seg for seg in re.split('[_-]', brut) if len(seg) >= 16] + [brut[k:] for k in (1, 2, 3)]
    textes: list[str] = []
    for essai in dict.fromkeys(essais):
        octets = _octets_base64(essai)
        if not octets:
            continue
        for tete in range(4):
            for queue in range(4):
                coupe = octets[tete:len(octets) - queue]
                if not coupe:
                    continue
                for texte in _textes_d_octets(coupe):
                    if texte not in textes:
                        textes.append(texte)
    return textes


def cle_iban_juste(iban: str) -> bool:
    s = iban.replace(' ', '').upper()
    if not 15 <= len(s) <= 34:
        return False
    s = s[4:] + s[:4]
    try:
        return int(''.join(str(int(c, 36)) for c in s)) % 97 == 1
    except ValueError:
        return False


def cle_luhn_juste(chiffres: str) -> bool:
    total = 0
    for i, c in enumerate(reversed(chiffres)):
        n = int(c)
        if i % 2:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def lire_lignes_utiles(chemin: Path) -> list[str]:
    if not chemin.is_file():
        raise SystemExit('ERREUR : fichier absent : %s' % chemin)
    lignes = []
    # F1 : « utf-8-sig » : une signature BOM en tête ne doit jamais avaler le premier terme (mots, codes postaux, exceptions).
    for brut in chemin.read_text(encoding='utf-8-sig').splitlines():
        if brut.strip() and not brut.lstrip().startswith('#'):
            lignes.append(brut.rstrip())
    return lignes


ACCENTS = {'a': 'aàâäá', 'e': 'eéèêë', 'i': 'iîïí', 'o': 'oôöó', 'u': 'uùûüú', 'c': 'cç', 'y': 'yÿ', 'n': 'nñ'}
SEPARATEURS = " .,-_'’/\x01"
# Bornes d'un mot interdit : seule une LETTRE collée l'annule ; un chiffre (Nom14, 2Nom) ou une séquence
# d'échappement (\nNom, voir ECHAPPEMENT) ne l'annulent pas : le terme est un constat.
LETTRE = 'a-zà-ÿ'
# « \b » d'une expression écrite à la main (ligne « re: ») : frontière habituelle, ou passage lettre/chiffre.
BORNE = r'(?:\b|(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_]))'
# Séquences d'échappement des chaînes (\n, \t, \r, \x41, \u00e9…) : la lettre qui suit la barre n'est pas
# une lettre du texte. Le texte est relu une seconde fois avec cette lettre remplacée par un caractère privé
# (même longueur), et les deux lectures comptent : « \nX.Y. » est trouvé, « C:\bdupont » aussi.
ECHAPPEMENT = re.compile(r'\\([abfnrtvxuUN])')


def bornes_chiffres(motif: str) -> str:
    return re.sub(r'(?<!\\)\\b', lambda _m: BORNE, motif)


def sans_echappements(texte: str) -> str:
    return ECHAPPEMENT.sub(lambda m: '\\' + chr(0xE000 + ord(m.group(1))), texte)


# Écritures d'une espace (expression rationnelle « \s » ou « \s+ », insécable, fine insécable, fine, leurs
# échappements et entités HTML) : une ligne qui en contient est relue une fois de plus avec chacune remplacée
# par une espace simple, et toutes les recherches tournent aussi sur cette lecture (« 100\s200\s300 » est trouvé).
ESPACES_ECRITES = re.compile(r'\\s[+*?]?|\\ |\\x[aA]0|\\u00[aA]0|\\u202[fF]|\\u2009|&nbsp;|&#160;|&#8239;|&#x202[fF];'
                             '|[\xa0\u202f\u2009]')


# Ponctuation échappée d'une expression rationnelle (« X\.Y\. », « a\-b ») : relue sans la barre.
PONCTUATION_ECHAPPEE = re.compile(r'\\([^\w\s\\])')


def espaces_simples(texte: str) -> str:
    """Lecture simple : écritures d'espace -> espace simple ; ponctuation échappée -> la ponctuation seule."""
    return PONCTUATION_ECHAPPEE.sub(r'\1', ESPACES_ECRITES.sub(' ', texte))


def _sans_accent(c: str) -> str:
    return unicodedata.normalize('NFD', c)[0].lower()


def sans_accents(texte: str) -> str:
    """F2 : forme NFD privée de ses signes diacritiques."""
    return ''.join(c for c in unicodedata.normalize('NFD', texte) if not unicodedata.combining(c))


# F2 : lecture DÉCODÉE : \uXXXX et \xXX, entités HTML, %-encodage UTF-8 (une suite invalide reste telle quelle), puis NFC.
# Ronde 6 (N5) : deux barres ou plus devant « u » ou « x » (JSON écrit dans une chaîne) ; une suite de \xNN est d'abord
# lue comme des OCTETS UTF-8 (« b'Saint-Z\xc3\xa9phorine' »), sinon chaque \xNN reste un caractère.
RE_ECHAPPE_U = re.compile(r'\\+u([0-9A-Fa-f]{4})')
RE_ECHAPPE_X = re.compile(r'\\+x([0-9A-Fa-f]{2})')
RE_ECHAPPE_X_SUITE = re.compile(r'(?:\\+x[0-9A-Fa-f]{2})+')
RE_ENTITE = re.compile(r'&(?:#[0-9]+|#[xX][0-9A-Fa-f]+|[A-Za-z][A-Za-z0-9]*);')   # N4 : seulement avec le point-virgule
RE_POURCENT = re.compile(r'(?:%[0-9A-Fa-f]{2})+')
DECLENCHEURS_DECODAGE = re.compile(r'[\\&%]|[^\x00-\x7f]')


def _pourcent_decode(m: re.Match) -> str:
    try:
        return bytes.fromhex(m.group(0).replace('%', '')).decode('utf-8')
    except (ValueError, UnicodeDecodeError):
        return m.group(0)


def _octets_echappes(m: re.Match) -> str:
    octets = bytes(int(h, 16) for h in re.findall(r'x([0-9A-Fa-f]{2})', m.group(0)))
    try:
        return octets.decode('utf-8')
    except UnicodeDecodeError:
        return RE_ECHAPPE_X.sub(lambda n: chr(int(n.group(1), 16)), m.group(0))


def lecture_decodee(texte: str) -> str:
    t = RE_ECHAPPE_U.sub(lambda m: chr(int(m.group(1), 16)), texte)
    t = RE_ECHAPPE_X_SUITE.sub(_octets_echappes, t)
    t = RE_ENTITE.sub(lambda m: html.unescape(m.group(0)), t)
    t = RE_POURCENT.sub(_pourcent_decode, t)
    return unicodedata.normalize('NFC', t)


def motif_depuis_clair(terme: str) -> str:
    """Terme écrit en clair -> expression rationnelle tolérante.

    - casse et accents ignorés ; entre deux morceaux, espaces, tirets, points, tirets bas, apostrophes : au choix ou absents ;
    - un nombre peut être écrit avec ou sans espaces ou points entre ses chiffres (100 200 300 = 100200300) ;
    - par défaut le terme est un mot entier ; « * » au début ou à la fin : trouvé aussi collé dans un mot (*dupont* -> ledupont) ;
    - initiales écrites avec leurs points (X.Y.) : trouvées avec les points seulement ;
    - adresse électronique (avec @) : telle quelle.
    """
    t = terme.strip()
    debut_libre, fin_libre = t.startswith('*'), t.endswith('*') and len(t) > 1
    t = t.strip('*').strip()
    if '@' in t:
        return re.escape(t)
    if re.fullmatch(r'(?:[A-Za-z]\.)+', t):
        corps = r'\.\s?'.join(re.escape(c) for c in t.replace('.', '')) + r'\.'
        return r'(?<![%s])' % LETTRE + corps
    morceaux = [m for m in re.split('[%s]+' % re.escape(SEPARATEURS), t) if m]
    if not morceaux:
        raise SystemExit('ERREUR : terme vide dans la liste des mots interdits : %r' % terme)
    def morceau(m: str) -> str:
        if m.isdigit():
            return ('[%s]?' % re.escape(SEPARATEURS_CHIFFRES)).join(m)
        return ''.join('[%s]' % ACCENTS[_sans_accent(c)] if _sans_accent(c) in ACCENTS else re.escape(c) for c in m)

    sep = '[%s]*' % re.escape(SEPARATEURS)
    variantes = [sep.join(morceau(m) for m in morceaux)]
    # « Prénom Nom » (deux mots de lettres) : aussi « Nom Prénom » et l'initiale collée au nom (pnom, p.nom, p_nom).
    if len(morceaux) == 2 and all(m.isalpha() and len(m) >= 2 for m in morceaux):
        prenom, nom = morceaux
        variantes.append(morceau(nom) + sep + morceau(prenom))
        if len(nom) >= 4:
            variantes.append(morceau(prenom[0]) + sep + morceau(nom))
    corps = '(?:%s)' % '|'.join(variantes)
    # Un nombre interdit ne se cherche pas au milieu d'un nombre plus long : là, un chiffre voisin annule la borne.
    debut = LETTRE + ('0-9' if morceaux[0][0].isdigit() else '')
    fin = LETTRE + ('0-9' if morceaux[-1][-1].isdigit() else '')
    borne_debut = r'(?<![%s])' % debut
    if morceaux[0][0].isdigit():  # F3 : un nombre interdit est aussi trouvé collé à « FR12 » (numéro de TVA)
        borne_debut = r'(?:%s|(?<=[Ff][Rr][0-9A-Za-z]{2}))' % borne_debut
    return ('' if debut_libre else borne_debut) + corps + ('' if fin_libre else r'(?![%s])' % fin)


class ListeMots(list):
    """Motifs compilés de la liste des mots interdits, avec `montants` : les MONTANTS de la liste, en centimes (voir
    montants_d_une_ligne), et `montants_ambigus` : la lecture EN EUROS des lignes à entier sans décimales, qui ne donne
    que des constats « à relire » (décision du pilote du 15/12). Une liste ordinaire de motifs reste admise partout."""
    montants: frozenset = frozenset()
    montants_ambigus: frozenset = frozenset()


# ── Montants de la liste sous toutes leurs formes d'écriture (15/12/2026, sonde « 20 formes » de l'arbitre des tests
# fictifs, registre 1.48 (m)). Un montant de la liste écrit avec UNE décimale (« X,Y » pour X,Y0), collé à une lettre
# (« totalX,YY »), dans un identifiant (« montant_X_YY ») ou en euros ronds (« X,00 », « X € », « X », « X,0 ») échappait
# aux lignes de la liste. Les montants sont tirés de la liste elle-même (chaque candidat CONFIRMÉ par sa propre ligne,
# quelle que soit la syntaxe de la ligne), puis chaque nombre du texte est lu sous toutes ses formes.
MONTANT_MIN = 1000  # centimes : 10,00 EUR ; en dessous, un nombre de la liste n'est pas lu comme un montant
# Nombre du texte (lu sur la lecture où « _ » vaut SOULIGNE_NEUTRE) : groupes de milliers (espace, insécable, fine
# insécable, souligné), puis un séparateur décimal facultatif (virgule, point, souligné) et ses chiffres.
RE_NOMBRE_MONTANT = re.compile('(?<!\\d)(\\d{1,3}(?:[ \xa0 \x01]\\d{3})+|\\d+)(?:([.,\x01])(\\d+))?(?!\\d)')
SEP_MILLIERS_MONTANT = ' \xa0 \x01'
# Règle du pilote (15/12) pour un ENTIER NU lu en euros ronds : valeur réelle s'il vaut au moins 1 000 EUR ou s'il est
# accolé à un mot de montant ; sinon classe à part « à relire » (non bloquante), ainsi que la plage des années 1900-2100.
MOT_DE_MONTANT = re.compile(r'€|\bEUR\b|\beuros?\b|montant|loyer|prix|total', re.IGNORECASE)
TYPE_A_RELIRE = 'montant_rond_a_relire'


def _milliers(e: int, sep: str = ' ') -> str:
    s = str(e)
    groupes = []
    while len(s) > 3:
        groupes.insert(0, s[-3:])
        s = s[:-3]
    return sep.join([s] + groupes)


def _rendus_montant(v: int) -> list[str]:
    """Écritures canoniques d'un montant en centimes, pour confirmer un candidat contre SA ligne de la liste."""
    e, c = divmod(v, 100)
    rendus = ['%d,%02d' % (e, c), '%d.%02d' % (e, c), '%s,%02d' % (_milliers(e), c), '%s.%02d' % (_milliers(e), c), str(v)]
    if c % 10 == 0:
        rendus += ['%d,%d' % (e, c // 10), '%d.%d' % (e, c // 10)]
    return rendus


def montants_d_une_ligne(ligne: str, motif: re.Pattern, ambigus: set | None = None) -> set[int]:
    """Montants (centimes) qu'une ligne de la liste désigne. Candidats tirés de ses chiffres, en clair ou en expression
    (classes de séparateurs de milliers retirées, classe qui contient « , » = séparateur décimal, « (?:\\.0)? » retiré),
    puis gardés seulement si une écriture canonique du candidat est trouvée ENTIÈRE par le motif de la ligne.
    `ambigus` (ensemble à remplir) reçoit la lecture EN EUROS d'une ligne sans décimales."""
    t = ligne[3:] if ligne.startswith('re:') else ligne
    if not re.search(r'\d', t):
        return set()
    t = re.sub(r'\(\?:\\\.0+\)\?', '', t)                    # « 12345(?:\.0)? » : le flottant d'un entier en centimes
    t = re.sub(r'\[[^\]]*,[^\]]*\]\??', '§', t)              # [,.] [.,_] [\w.,] : séparateur décimal (ou borne)
    t = re.sub(r'\[[^\]\d]*\]\??', '', t)                     # [ ._]? [ ]? : séparateurs de milliers facultatifs
    t = re.sub('(?<=\\d)(?: \\?|\\\\s[?+*]?|\\\\ |[ \xa0  ])+(?=\\d)', '', t)   # « 1 ?2 », « 1\s?2 », « 1 234 »
    t = re.sub(r'\(\?:(§\d{1,2})\)\??', r'\1', t)            # « 1 234(?:[,.]56)? » : décimales facultatives
    if not ligne.startswith('re:'):
        t = re.sub(r'(?<=\d)[,.](?=\d{1,2}(?!\d))', '§', t)  # en clair : « 1234,50 », « 1234.5 »
    candidats, entiers = set(), set()
    for m in re.finditer(r'(\d+)(?:§\??(\d{1,2})(?!\d))?', t):
        e, d = m.group(1), m.group(2)
        if d:
            candidats.add(int(e) * 100 + int((d + '0')[:2]))
        else:
            entiers.add(int(e))

    def entier_confirme(n: int) -> bool:
        return any(m.span() == (1, len(str(n)) + 1) for m in motif.finditer(' %d ' % n))
    trouves = set()
    for v in candidats | entiers:
        if v < MONTANT_MIN:
            continue
        for r in _rendus_montant(v):
            texte = ' %s ' % r
            if any(m.span() == (1, len(r) + 1) for m in motif.finditer(texte)):
                trouves.add(v)
                break
    # Une ligne SANS décimales (« 12345 », « (?:12345) ») ne dit pas si son entier compte des centimes ou des euros :
    # la lecture en centimes est un montant ; la lecture EN EUROS va dans `ambigus` (constats « à relire » seulement,
    # décision du pilote du 15/12 : un entier en centimes lu x 100 donnait des coïncidences d'échelle).
    if not candidats and ambigus is not None:
        for n in entiers:
            if n * 100 >= MONTANT_MIN and entier_confirme(n) and n * 100 not in trouves:
                ambigus.add(n * 100)
    return trouves


def _lectures_nombre(ent: str, sep: str | None, dec: str | None, en_date: bool) -> list[tuple[int, int | None]]:
    """Toutes les lectures d'un nombre écrit : [(centimes, euros_ronds_nu ou None)]. Reprise des lectures de l'outil de
    balayage de l'arbitre des tests fictifs (15/12/2026) : deux décimales, une décimale, trois décimales ou plus si ce
    sont des zéros, groupes de milliers, souligné (X_YY), entier lu en centimes, entier lu en euros ronds, entier devant
    son séparateur ; lecture de secours sur la FIN d'un nombre à groupes de milliers."""
    groupes = re.split('[%s]' % SEP_MILLIERS_MONTANT, ent)
    a_milliers = len(groupes) > 1
    variantes = [int(''.join(groupes))] + [int(''.join(groupes[i:])) for i in range(1, len(groupes))]
    sorties: list[tuple[int, int | None]] = []
    for k, e in enumerate(variantes):
        utile = None if (dec is not None and sep == SOULIGNE_NEUTRE and len(dec) != 2) else dec
        if utile is None:
            if not (en_date and k == 0 and not a_milliers):
                sorties += [(e, None), (e * 100, e)]
        else:
            if len(utile) == 2:
                sorties.append((e * 100 + int(utile), None))
            elif len(utile) == 1:
                sorties.append((e * 100 + int(utile) * 10, None))
            elif set(utile[2:]) == {'0'}:
                sorties.append((e * 100 + int(utile[:2]), None))
            sorties.append((e, None))                          # l'entier seul, devant le séparateur (123450.0)
    if dec is not None and (len(dec) >= 3 or (sep == SOULIGNE_NEUTRE and len(dec) != 2)):
        sorties += [(int(dec), None), (int(dec) * 100, int(dec))]   # la partie après le séparateur, lue seule
    return sorties


def constats_montants(ligne: str, montants: frozenset, deja: list[tuple[int, int]] = (),
                      ambigus: frozenset = frozenset()):
    """(classe, début, fin) pour chaque nombre de la ligne qui, sous une de ses lectures, vaut un montant de la liste.
    classe : « reel » ou « a_relire » (entier nu en euros ronds sous la règle du pilote, ou montant AMBIGU : lecture en
    euros d'une ligne sans décimales). Un nombre qui chevauche un constat déjà trouvé (`deja`, positions) n'est pas
    compté deux fois. La ligne est lue avec « _ » neutralisé."""
    if not montants and not ambigus:
        return
    for m in RE_NOMBRE_MONTANT.finditer(ligne):
        debut, fin = m.span()
        if any(debut < f and d < fin for d, f in deja):
            continue
        en_date = bool(re.match(r'-\d{2}\b', ligne[fin:fin + 3]) or re.search(r'\d{2}/$', ligne[:debut]))
        classe = None
        for v, euros_nu in _lectures_nombre(m.group(1), m.group(2), m.group(3), en_date):
            if v not in montants:
                if v in ambigus:
                    classe = classe or 'a_relire'
                continue
            if euros_nu is not None and not MOT_DE_MONTANT.search(ligne[max(0, debut - 25):fin + 12]) and (
                    euros_nu < 1000 or 1900 <= euros_nu <= 2100):
                classe = classe or 'a_relire'
                continue
            classe = 'reel'
            break
        if classe:
            yield classe, debut, fin


def lire_mots_interdits(chemin: Path) -> list[re.Pattern]:
    # Une ligne = un terme EN CLAIR (voir motif_depuis_clair), ou « re: » suivi d'une expression rationnelle.
    # Le tiret bas compte comme une frontière de mot (un nom collé dans un identifiant, test_nom_x, est trouvé) :
    # le texte est relu avec « _ » remplacé par SOULIGNE_NEUTRE, caractère non-mot, et les motifs de même.
    motifs = ListeMots()
    montants: set[int] = set()
    ambigus: set[int] = set()
    for l in lire_lignes_utiles(chemin):
        l = l.strip()
        brut = (bornes_chiffres(l[3:].strip().replace('_', SOULIGNE_NEUTRE)) if l.startswith('re:')
                else motif_depuis_clair(l))
        motifs.append(re.compile(brut, re.IGNORECASE))
        montants |= montants_d_une_ligne(l, motifs[-1], ambigus)
        # F2 : la forme SANS ACCENTS de chaque terme (ou ligne « re: ») est aussi compilée, quand elle diffère.
        sans = (bornes_chiffres(sans_accents(l[3:].strip()).replace('_', SOULIGNE_NEUTRE)) if l.startswith('re:')
                else motif_depuis_clair(sans_accents(l)))
        if sans != brut:
            motifs.append(re.compile(sans, re.IGNORECASE))
    if not motifs:
        print('ERREUR : la liste des mots interdits est vide (%s) : refus.' % chemin, file=sys.stderr)
        raise SystemExit(2)
    motifs.montants = frozenset(montants)
    motifs.montants_ambigus = frozenset(ambigus - montants)
    return motifs


# Contexte d'adresse autour d'un code postal de la liste privée (--codes-postaux), exemples avec « 12345 » :
# - après, au moins une espace entre : une commune en Majuscule+minuscule ou en 4 majuscules (« 12345 Ville »,
#   « '12345', 'Ville' », « 12345 VILLE ») ; en minuscules seulement si une voie précède (« 3 rue a 12345 ville ») ;
#   jamais True, False, None ni NULL ;
#   avec une virgule entre, seulement si le code postal est une chaîne et la commune pas en majuscules seules ;
# - avant : une commune en Majuscule+minuscules, sans guillemet collé (« Ville 12345 », « Ville, 12345 ») ;
# - avant : un champ code postal (« code_postal': '12345' », « adresse_cp='12345' », « cp = 12345 »).
CP_APRES = re.compile(r'''((?:\\?[\s,'"]|&nbsp;){1,6})(?!(?:True|False|None|NULL)\b)'''
                      r'''([A-ZÀ-Ý][a-zà-ÿ]|[A-ZÀ-Ý]{4}|[a-zà-ÿ]{3})''')
CP_ESPACE = re.compile(r'\s|&nbsp;')
CP_VOIE_AVANT = re.compile(r'(?i)\b(?:rue|avenue|boulevard|bd|chemin|impasse|all[ée]e|route|quai|place)\b')
CP_AVANT_VILLE = re.compile(r'''(?<!['"\w])[A-ZÀ-Ý][a-zà-ÿ][A-Za-zÀ-ÿ-]+(?:[\s,]|&nbsp;){1,3}$''')
CP_AVANT_CHAMP = re.compile(r'''(?i)(?:code[_ ]?postal|_cp|\bcp)\W{1,12}$''')


def cp_suivi_d_une_commune(ligne: str, debut: int, fin: int, avant: str) -> bool:
    """Commune après le code postal. Avec une virgule entre, le code postal doit être une chaîne (« '12345', 'Ville' »)
    et la commune pas en majuscules seules : « 12345, 'Libellé' » ou « 12345, TOUT » sont des montants."""
    m = CP_APRES.match(ligne, fin)
    if not m or not CP_ESPACE.search(m.group(1)):
        return False
    if ',' in m.group(1) and (ligne[debut - 1:debut] not in ('"', "'") or m.group(2).isupper()):
        return False
    return not m.group(2).islower() or bool(CP_VOIE_AVANT.search(avant))


def lire_codes_postaux(chemin: Path) -> re.Pattern | None:
    # Une ligne = un code postal (« 12345 ») ou une expression rationnelle de codes postaux (« 12\d{3} »).
    lignes = [l.strip() for l in lire_lignes_utiles(chemin)]
    for l in lignes:
        if not re.fullmatch(r'[0-9\\d{}\[\],-]+', l):
            print('ERREUR : ligne de codes postaux mal écrite dans %s (chiffres et \\d{n} seulement)' % chemin,
                  file=sys.stderr)
            raise SystemExit(2)
    if not lignes:
        print('ERREUR : la liste des codes postaux est vide (%s) : refus.' % chemin, file=sys.stderr)
        raise SystemExit(2)
    return re.compile(r'(?<![\w.,])(%s)(?!\w|[.,]\d)' % '|'.join('(?:%s)' % l for l in lignes))


def constats_codes_postaux(ligne: str, cp: re.Pattern | None):
    if cp is None:
        return
    for m in cp.finditer(ligne):
        avant = ligne[max(0, m.start() - 40):m.start()]
        if (cp_suivi_d_une_commune(ligne, m.start(), m.end(), avant) or CP_AVANT_VILLE.search(avant)
                or CP_AVANT_CHAMP.search(avant)):
            yield 'code_postal_prive', m.group(1)


def lire_exceptions(chemins: list[Path]) -> list[dict]:
    exceptions = []
    for chemin in chemins:
        lire_lignes_utiles(chemin)  # fichier absent : refus (même message qu'avant)
        for num, brut in enumerate(chemin.read_text(encoding='utf-8-sig').splitlines(), 1):
            if not brut.strip() or brut.lstrip().startswith('#'):
                continue
            ligne = brut.rstrip()
            morceaux = [m.strip() for m in ligne.split(' | ')]
            if len(morceaux) != 4 or not morceaux[3]:
                # N8 : le message ne cite pas la ligne (un fichier privé mal écrit ne s'affiche pas)
                print('ERREUR : exception mal écrite (4 champs, raison obligatoire) dans %s, ligne %d' % (chemin.name, num),
                      file=sys.stderr)
                raise SystemExit(2)
            if morceaux[0] == 'binaire' and (re.search(r'[*?\[]', morceaux[1]) or not RE_VALEUR_BINAIRE.fullmatch(morceaux[2])):
                print('ERREUR : exception de fichier binaire sans chemin exact, taille et empreinte dans %s, ligne %d'
                      % (chemin.name, num), file=sys.stderr)
                raise SystemExit(2)
            if morceaux[0] == 'ligne_exacte' and (re.search(r'[*?\[]', morceaux[1]) or not RE_VALEUR_LIGNE.fullmatch(morceaux[2])):
                print('ERREUR : exception de ligne sans chemin exact ni empreinte dans %s, ligne %d' % (chemin.name, num),
                      file=sys.stderr)
                raise SystemExit(2)
            exceptions.append({'type': morceaux[0], 'chemin': morceaux[1], 'valeur': re.compile(morceaux[2], re.I),
                               'raison': morceaux[3], 'source': chemin.name, 'ligne': num, 'utilisee': 0, 'texte': ligne})
    return exceptions


def exception_de_ligne(exceptions: list[dict], chemin: Path, rel: str, num: int, valeur: str) -> dict | None:
    """L'exception « ligne_exacte » qui admet ce mot interdit, ou None. La ligne est relue sur le disque et la valeur doit
    y être ENTIÈRE : un terme à cheval sur deux lignes n'est jamais admis, la seconde n'étant pas dans l'empreinte."""
    possibles = [e for e in exceptions if e['type'] == 'ligne_exacte' and e['chemin'] == rel]
    if not possibles or num < 1:
        return None
    ligne = chemin.read_bytes().decode('utf-8').splitlines()[num - 1]
    if valeur not in ligne:
        return None
    empreinte = 'ligne sha256:' + hashlib.sha256(ligne.encode('utf-8')).hexdigest()
    return next((e for e in possibles if e['valeur'].fullmatch(empreinte)), None)


def courriel_admis(adresse: str) -> bool:
    domaine = adresse.rsplit('@', 1)[1].lower()
    return domaine in DOMAINES_EXEMPLES or domaine.endswith(SUFFIXES_EXEMPLES) or domaine.endswith(
        tuple('.' + d for d in DOMAINES_EXEMPLES))


def constats_listes(ligne: str, mots: list[re.Pattern], cp: re.Pattern | None):
    """Les deux signaux des listes PRIVÉES : codes postaux et mots interdits (aussi lus sur la lecture sans accents)."""
    yield from constats_codes_postaux(ligne, cp)
    neutre = ligne.replace('_', SOULIGNE_NEUTRE)
    lectures = [neutre]
    if ECHAPPEMENT.search(neutre):
        lectures.append(sans_echappements(neutre))
    vus = set()
    for motif in mots:
        for lecture in lectures:
            for m in motif.finditer(lecture):
                if m.span() not in vus:
                    vus.add(m.span())
                    yield 'mot_interdit', neutre[m.start():m.end()].replace(SOULIGNE_NEUTRE, '_')
    # Montants de la liste sous leurs autres formes (voir constats_montants) : seulement ce que les lignes n'ont pas vu.
    for classe, debut, fin in constats_montants(neutre, getattr(mots, 'montants', frozenset()), sorted(vus)):
        if classe == 'reel':
            yield 'mot_interdit', neutre[debut:fin].replace(SOULIGNE_NEUTRE, '_')


def constats_iban_connus(ligne: str):
    """F5 : IBAN d'un pays connu (LONGUEUR_IBAN) : séparateurs libres (espace, tabulation, point, tiret) entre les
    caractères, longueur du pays, clé modulo 97 juste, pas de caractère alphanumérique collé derrière."""
    n = len(ligne)
    for m in RE_IBAN_DEBUT.finditer(ligne):
        longueur = LONGUEUR_IBAN.get(m.group(1).upper())
        if not longueur:
            continue
        caracteres, i, fin, seps = [], m.start(), m.start(), 0
        while i < n and len(caracteres) < longueur:
            c = ligne[i]
            if c.isascii() and c.isalnum():
                caracteres.append(c)
                i += 1
                fin = i
                seps = 0
            elif c in ' \t.-' and seps < 6:
                i += 1
                seps += 1
            else:
                break
        if len(caracteres) != longueur or (fin < n and ligne[fin].isalnum()):
            continue
        if cle_iban_juste(''.join(caracteres)):
            yield 'iban', ligne[m.start():fin]


def cle_rib_juste(banque: str, guichet: str, compte: str, cle: str) -> bool:
    chiffres = ''.join(LETTRES_RIB.get(c, c) for c in compte.upper())
    try:
        return 97 - (89 * int(banque) + 15 * int(guichet) + 3 * int(chiffres)) % 97 == int(cle)
    except ValueError:
        return False


def constats_rib(ligne: str):
    """F5 : RIB français (5, 5, 11, 2), séparé ou introduit par les mots banque, guichet, compte, clé ; clé RIB juste."""
    spans: list[tuple[int, int]] = []
    for regle in (RE_RIB_SEPARE, RE_RIB_MOTS, RE_RIB_CHAMPS, RE_RIB_COLLE):
        for m in regle.finditer(ligne):
            # le RIB d'un IBAN (« FR76 99001 99002 … ») est déjà signalé comme IBAN
            if regle is not RE_RIB_MOTS and re.search(r'[A-Za-z]{2}\d{2}[ \t.-]*$', ligne[max(0, m.start() - 12):m.start()]):
                continue
            if any(m.start() < f and d < m.end() for d, f in spans):  # N6 : un seul constat par RIB
                continue
            if cle_rib_juste(*m.groups()):
                spans.append((m.start(), m.end()))
                yield 'rib', m.group(0)


def constats_ligne(ligne: str, mots: list[re.Pattern], cp: re.Pattern | None = None, lire_base64: bool = True,
                   zone_requete: bool | None = None):
    # zone_requete : la ligne est-elle dans une requête SQL ? (constats_texte regarde aussi les 3 lignes précédentes ;
    # sans contexte, seule la ligne compte.)
    if zone_requete is None:
        zone_requete = bool(RE_SQL.search(ligne))
    for m in RE_IBAN.finditer(ligne):  # pays inconnu : la règle des groupes de 4 ; les pays connus : constats_iban_connus
        if m.group(1)[:2].upper() not in LONGUEUR_IBAN and cle_iban_juste(m.group(1)):
            yield 'iban', m.group(1)
    yield from constats_iban_connus(ligne)
    yield from constats_rib(ligne)
    for m in RE_BIC.finditer(ligne):
        yield 'bic', m.group(1)
    tva = []
    for m in RE_TVA.finditer(ligne):  # F3 : le SIREN d'un numéro de TVA intracommunautaire (valeur : ses 9 chiffres tels qu'écrits)
        ch = re.sub(r'\D', '', m.group(1))
        if len(ch) == 9 and len(set(ch)) > 2 and cle_luhn_juste(ch):
            tva.append((m.start(1), m.end(1)))
            yield 'siren', m.group(1)
    for m in RE_CHIFFRES.finditer(ligne):
        brut = m.group(1)
        ch = brut.replace(' ', '')
        if any(d <= m.start(1) and m.end(1) <= f for d, f in tva):  # N3 : déjà signalé comme numéro de TVA
            continue
        if len(ch) in (9, 14) and len(set(ch)) > 2 and cle_luhn_juste(ch):
            yield ('siret' if len(ch) == 14 else 'siren'), brut
    for m in RE_SECU.finditer(ligne):
        if cle_secu_juste(m.group(1)):
            yield 'secu', m.group(1)
    for m in RE_TEL.finditer(ligne):
        yield 'telephone', m.group(1)
    for m in RE_COURRIEL.finditer(ligne):
        if not courriel_admis(m.group(1)):
            yield 'courriel', m.group(1)
    for m in RE_ADRESSE.finditer(ligne):
        yield 'adresse', m.group(1).strip()
    for m in RE_CP_VILLE.finditer(ligne):
        if commune_signalee(ligne, m, False, zone_requete):
            yield 'code_postal_ville', m.group(1).strip()
    for m in RE_CP_VILLE_MAJ.finditer(ligne):
        if commune_signalee(ligne, m, True, zone_requete):
            yield 'code_postal_ville', m.group(1).strip()
    for m in RE_CHEMIN.finditer(ligne):
        yield 'chemin_windows', m.group(1)
    if RE_PROVENANCE.search(ligne):  # la ligne entière, en lecture simple : la même valeur aux deux lectures
        yield 'provenance_reelle', espaces_simples(ligne).strip()[:LONGUEUR_LIGNE_PROVENANCE]
    for m in RE_DOC.finditer(ligne):
        yield 'identifiant_piece', m.group(1)
    for m in RE_ASSOCIE.finditer(ligne):
        yield 'identifiant_associe', m.group(1)
    yield from constats_listes(ligne, mots, cp)
    deja_base64: set = set()
    if lire_base64:  # B5 : une valeur encodée en base64 (une seule couche) ; type d'origine préfixé de « base64: »
        for m in RE_BASE64.finditer(ligne):
            for decode in texte_base64(m.group(1)):
                for type_, valeur in constats_ligne(decode, mots, cp, False):
                    if ('base64:' + type_, valeur) not in deja_base64:  # une valeur trouvée par plusieurs essais : une fois
                        deja_base64.add(('base64:' + type_, valeur))
                        yield 'base64:' + type_, valeur


def _constats_d_une_ligne(ligne: str, mots: list[re.Pattern], cp: re.Pattern | None, lire_base64: bool,
                          zone_requete: bool | None = None) -> list:
    vus, sortie = set(), []
    for type_, valeur in constats_ligne(ligne, mots, cp, lire_base64, zone_requete):
        vus.add((type_, valeur))
        sortie.append((type_, valeur))
    simple = espaces_simples(ligne)
    if simple != ligne:  # lecture avec espaces simples et ponctuation sans barre d'échappement
        for type_, valeur in constats_ligne(simple, mots, cp, lire_base64, zone_requete):
            if (type_, valeur) not in vus:
                vus.add((type_, valeur))
                sortie.append((type_, valeur))
    if DECLENCHEURS_DECODAGE.search(ligne):  # F2 : lecture décodée, puis lecture sans accents (construites si utiles)
        decodee = lecture_decodee(ligne)
        lues = {ligne, simple}
        if decodee not in lues:
            lues.add(decodee)
            anciens = list(sortie)
            for type_, valeur in constats_ligne(decodee, mots, cp, lire_base64, zone_requete):
                # N4 : la lecture décodée d'un constat déjà trouvé (même type, valeur décodée égale) n'est pas un second constat
                if any(t == type_ and lecture_decodee(v) == valeur for t, v in anciens):
                    continue
                if (type_, valeur) not in vus:
                    vus.add((type_, valeur))
                    sortie.append((type_, valeur))
        sans = sans_accents(decodee)
        if sans not in lues:  # mots interdits et codes postaux seulement ; filtre par VALEUR : seul le même terme relu est écarté
            deja = {(t, sans_accents(v)) for t, v in sortie}
            for type_, valeur in constats_listes(sans, mots, cp):
                if (type_, sans_accents(valeur)) not in deja and (type_, valeur) not in vus:
                    vus.add((type_, valeur))
                    sortie.append((type_, valeur))
    return sortie


def constats_texte(texte: str, mots: list[re.Pattern], cp: re.Pattern | None = None, lire_base64: bool = True):
    lignes = texte.splitlines()
    avec_sql = [bool(RE_SQL.search(l)) for l in lignes]
    # S9 : une ligne est en zone de requête si elle, ou l'une des LIGNES_CONTEXTE_SQL précédentes, contient du SQL.
    seuls = [_constats_d_une_ligne(l, mots, cp, lire_base64, any(avec_sql[max(0, i - LIGNES_CONTEXTE_SQL):i + 1]))
             for i, l in enumerate(lignes)]
    for i, ligne in enumerate(lignes):
        for type_, valeur in seuls[i]:
            yield type_, i + 1, valeur
        # B4 : la ligne et la suivante jointes. Sans espace : types faits de chiffres ; avec une espace : ces types,
        # plus courriel et mot interdit. Codes postaux et adresses restent HORS de cette lecture (faux constats en masse).
        if i + 1 < len(lignes) and ligne.strip() and lignes[i + 1].strip():
            connus = set(seuls[i]) | set(seuls[i + 1])
            a, b = ligne.rstrip(), lignes[i + 1].lstrip()
            deja = set()
            for jointure, types, liste in ((a + b, TYPES_DEUX_LIGNES_CHIFFRES, []),
                                           (a + ' ' + b, TYPES_DEUX_LIGNES_ESPACE, mots)):
                for type_, valeur in constats_ligne(jointure, liste, None, False):
                    if type_ in types and (type_, valeur) not in connus and (type_, valeur) not in deja:
                        deja.add((type_, valeur))
                        yield type_, i + 1, valeur


def constats_a_relire(texte: str, mots) -> list[tuple[int, str]]:
    """Entiers nus qui, lus en euros ronds, valent un montant de la liste, mais petits ou dans la plage des années et
    sans mot de montant à côté (règle du pilote, 15/12), et nombres qui égalent la lecture EN EUROS d'une ligne sans
    décimales (montants ambigus) : classe à part, à relire, NON bloquante. [(ligne, valeur)]."""
    montants = getattr(mots, 'montants', frozenset())
    ambigus = getattr(mots, 'montants_ambigus', frozenset())
    if not montants and not ambigus:
        return []
    sortie: list[tuple[int, str]] = []
    for i, ligne in enumerate(texte.splitlines(), 1):
        for lecture in dict.fromkeys((ligne, espaces_simples(ligne))):
            neutre = lecture.replace('_', SOULIGNE_NEUTRE)
            for classe, debut, fin in constats_montants(neutre, montants, (), ambigus):
                valeur = neutre[debut:fin].replace(SOULIGNE_NEUTRE, '_')
                if classe == 'a_relire' and (i, valeur) not in sortie:
                    sortie.append((i, valeur))
    return sortie


def _lien_ou_jonction(p: str) -> bool:
    """Vrai pour un lien symbolique (vers un fichier ou un dossier) ou une jonction Windows. Sous Windows, si Python ne
    sait pas reconnaître une jonction (os.path.isjunction absent, avant 3.12), le passage échoue (L1 r3, point 6)."""
    if os.path.islink(p):
        return True
    jonction = getattr(os.path, 'isjunction', None)
    if jonction is None:
        if sys.platform == 'win32':
            raise ErreurPassage('détection des jonctions indisponible (os.path.isjunction absent)')
        return False
    return jonction(p)


def fichiers(racine: Path):
    """Tous les fichiers de `racine` (sauf .git), triés. Échec FERMÉ (L1 r2, r3) : un dossier illisible ou disparu
    pendant le parcours, une racine illisible, une racine qui est elle-même un lien ou une jonction, un lien symbolique
    ou une jonction (vers un dossier, que os.walk ne suivrait pas, ou vers un fichier, dont la cible serait lue à la
    place du lien) font échouer le passage (ErreurPassage), jamais un fichier sauté ou lu à la place d'un autre."""
    def echec(exc: OSError):
        raise ErreurPassage('dossier illisible ou disparu (%s)' % type(exc).__name__)

    if _lien_ou_jonction(str(racine)):
        raise ErreurPassage('racine en lien symbolique ou jonction')
    for dossier, sous, noms in os.walk(racine, onerror=echec):
        for s in sous:
            if _lien_ou_jonction(os.path.join(dossier, s)):
                raise ErreurPassage('lien symbolique ou jonction vers un dossier')
        for nom in noms:
            if _lien_ou_jonction(os.path.join(dossier, nom)):
                raise ErreurPassage('lien symbolique vers un fichier')
        sous[:] = sorted(s for s in sous if s != '.git')
        for nom in sorted(noms):
            yield Path(dossier) / nom


def lire_un_fichier(chemin: Path, rel: str, mots, cp: re.Pattern | None) -> tuple[list, list]:
    """Constats BRUTS d'un fichier, avant les exceptions, dans l'ordre où `scanner` les note : ([(type, ligne, valeur)],
    [(ligne, valeur)] à relire). Le même code sert au passage séquentiel et aux processus du passage parallèle."""
    notes: list[tuple[str, int, str]] = []
    # le NOM du fichier aussi : lu tel quel, décodé (%-encodage, NFC) et sans accents (N5 : forme décomposée d'un Mac)
    lectures_nom = [rel]
    decode_nom = lecture_decodee(rel)
    for lecture in (decode_nom, sans_accents(decode_nom)):
        if lecture not in lectures_nom:
            lectures_nom.append(lecture)
    vus_nom = set()
    for lecture in lectures_nom:
        for motif in mots:
            for m in motif.finditer(lecture.replace('_', SOULIGNE_NEUTRE)):
                valeur = m.group(0).replace(SOULIGNE_NEUTRE, '_')
                if sans_accents(valeur).lower() not in vus_nom:
                    vus_nom.add(sans_accents(valeur).lower())
                    notes.append(('mot_interdit', 0, valeur))
        neutre_nom = lecture.replace('_', SOULIGNE_NEUTRE)   # un nom de fichier peut porter un montant (15/12)
        for classe, debut, fin in constats_montants(neutre_nom, getattr(mots, 'montants', frozenset())):
            valeur = neutre_nom[debut:fin].replace(SOULIGNE_NEUTRE, '_')
            if classe == 'reel' and valeur.lower() not in vus_nom:
                vus_nom.add(valeur.lower())
                notes.append(('mot_interdit', 0, valeur))
    donnees = chemin.read_bytes()
    if len(donnees) > TAILLE_MAX:
        notes.append(('taille', 0, str(len(donnees))))
    try:
        if b'\x00' in donnees:
            raise UnicodeDecodeError('utf-8', donnees, 0, 1, 'octet nul')
        texte = donnees.decode('utf-8')
    except UnicodeDecodeError:
        notes.append(('binaire', 0, '%d sha256:%s' % (len(donnees), hashlib.sha256(donnees).hexdigest())))
        return notes, []
    crlf = donnees.count(b'\r\n')
    lf_seul = donnees.count(b'\n') - crlf
    cr_seul = donnees.count(b'\r') - crlf
    if cr_seul or (crlf and lf_seul):
        notes.append(('fins_de_ligne', 0, 'crlf=%d lf=%d cr=%d' % (crlf, lf_seul, cr_seul)))
    lire_base64 = not base64_exempte(rel)
    notes.extend(constats_texte(texte, mots, cp, lire_base64))
    return notes, constats_a_relire(texte, mots)   # à relire : non bloquant, liste à part


# ── Passage parallèle (lot L1, décision du pilote du 18/12/2026) : les fichiers sont lus par des processus à part,
# chacun rend les constats BRUTS de ses fichiers ; les exceptions sont appliquées ICI, dans l'ordre trié des fichiers :
# le rapport est identique, à l'octet près, à celui du passage séquentiel. Échec FERMÉ : un processus qui échoue, qui
# dépasse le délai ou qui rend une réponse incomplète fait échouer le passage entier (ErreurPassage), jamais un rapport
# partiel ; à la première panne, les autres processus sont arrêtés aussitôt. Processus plafonnés à 12, en priorité
# basse, et jamais au point d'entamer la réserve de mémoire de 10 Go (mémoire inconnue : passage séquentiel).
# r1 : un fichier illisible ou disparu, un réglage faux font aussi échouer le passage (code 2), dans les deux modes.
PROCESSUS_MAX = 12
SEUIL_PARALLELE = 64            # fichiers : en dessous, le passage reste séquentiel (sauf nombre de processus demandé)
DELAI_PASSAGE = 3600            # secondes, pour le passage entier
MEMOIRE_RESERVEE = 10 * 1024 ** 3
MEMOIRE_PAR_PROCESSUS = 200 * 1024 ** 2   # provision fixe d'un processus (mesurée : voir la note du lot L1)
FACTEUR_TAILLE = 10                       # mémoire d'un processus par octet du plus gros fichier lu (provision)
GRACE_ARRET = 1.0                         # secondes laissées aux processus en cours, à la première panne, avant d'être tués
dernier_passage: dict = {}                # nombre de processus du dernier passage, et pourquoi le séquentiel a été imposé


class ErreurPassage(RuntimeError):
    """Le passage du scanner a échoué (fichier illisible, réglage faux, processus en défaut) : aucun verdict."""


class _Interrompu(Exception):
    """Paquet arrêté par le passage lui-même, après une première panne ailleurs : ce n'est pas la cause."""


def lire_reglages() -> dict:
    """Réglages SCANNER_FUITES_* de l'environnement, contrôlés dans les DEUX modes : un réglage non numérique ou hors
    bornes fait échouer le passage. PROCESSUS absent : None (nombre de cœurs)."""
    reglages = {}
    for nom, defaut, minimum in (('SCANNER_FUITES_PROCESSUS', None, 1), ('SCANNER_FUITES_SEUIL', SEUIL_PARALLELE, 0),
                                 ('SCANNER_FUITES_DELAI', DELAI_PASSAGE, 1)):
        brut = os.environ.get(nom, '').strip()
        if not brut:
            reglages[nom] = defaut
            continue
        if not re.fullmatch(r'[0-9]{1,9}', brut):
            raise ErreurPassage('réglage %s non numérique' % nom)
        if int(brut) < minimum:
            raise ErreurPassage('réglage %s inférieur à %d' % (nom, minimum))
        reglages[nom] = int(brut)
    return reglages


def _memoire_disponible() -> int | None:
    if sys.platform == 'win32':
        import ctypes

        class _Etat(ctypes.Structure):
            _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
                        ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                        ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                        ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
                        ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
        etat = _Etat()
        etat.dwLength = ctypes.sizeof(_Etat)
        return etat.ullAvailPhys if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(etat)) else None
    try:
        return os.sysconf('SC_AVPHYS_PAGES') * os.sysconf('SC_PAGE_SIZE')
    except (AttributeError, ValueError, OSError):
        return None


def nombre_de_processus(demande: int | None, nb_fichiers: int, plus_gros: int = 0, reglages: dict | None = None) -> int:
    """Processus du passage : `demande` si elle est donnée, sinon SCANNER_FUITES_PROCESSUS, sinon le nombre de cœurs ;
    1 (séquentiel) sous SCANNER_FUITES_SEUIL fichiers quand rien n'est demandé. Plafonds : 12, le nombre de fichiers et
    la mémoire libre au-delà de la réserve, à raison de MEMOIRE_PAR_PROCESSUS + FACTEUR_TAILLE × le plus gros fichier
    par processus. Mémoire libre inconnue : 1 (séquentiel), jamais davantage."""
    reglages = lire_reglages() if reglages is None else reglages
    if demande is None:
        demande = reglages['SCANNER_FUITES_PROCESSUS'] or os.cpu_count() or 1
        if nb_fichiers < reglages['SCANNER_FUITES_SEUIL']:
            return 1
    n = max(1, min(int(demande), PROCESSUS_MAX, nb_fichiers))
    if n == 1:
        return 1
    dispo = _memoire_disponible()
    if dispo is None:
        return 1
    return max(1, min(n, (dispo - MEMOIRE_RESERVEE) // (MEMOIRE_PAR_PROCESSUS + FACTEUR_TAILLE * plus_gros)))


def _options_priorite() -> dict:
    return {'creationflags': subprocess.BELOW_NORMAL_PRIORITY_CLASS} if sys.platform == 'win32' else {}


def _erreur_du_processus(brut: bytes, code: int) -> str:
    """Message d'un processus sorti en erreur : le type d'erreur qu'il a rendu (même message qu'en séquentiel), sinon
    son code de sortie."""
    try:
        objet = pickle.loads(brut)
    except Exception:   # noqa: BLE001 — sortie vide ou illisible : le code seul
        objet = None
    if isinstance(objet, tuple) and len(objet) == 2 and objet[0] == 'erreur' and isinstance(objet[1], str):
        return objet[1]
    return 'processus en échec (code %d)' % code


def _job_qui_tue_avec_moi():
    """Windows : un « job object » qui tue les processus qui lui sont rattachés quand le processus principal disparaît,
    même tué brutalement (JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE). Rend None hors de Windows, ou si le job ne peut pas être
    créé (le passage reste alors séquentiel : aucun processus orphelin possible)."""
    if sys.platform != 'win32':
        return None
    import ctypes
    from ctypes import wintypes

    class _Base(ctypes.Structure):
        _fields_ = [('PerProcessUserTimeLimit', ctypes.c_int64), ('PerJobUserTimeLimit', ctypes.c_int64),
                    ('LimitFlags', wintypes.DWORD), ('MinimumWorkingSetSize', ctypes.c_size_t),
                    ('MaximumWorkingSetSize', ctypes.c_size_t), ('ActiveProcessLimit', wintypes.DWORD),
                    ('Affinity', ctypes.c_size_t), ('PriorityClass', wintypes.DWORD), ('SchedulingClass', wintypes.DWORD)]

    class _Etendu(ctypes.Structure):
        _fields_ = [('Base', _Base), ('IoInfo', ctypes.c_uint64 * 6), ('ProcessMemoryLimit', ctypes.c_size_t),
                    ('JobMemoryLimit', ctypes.c_size_t), ('PeakProcessMemoryUsed', ctypes.c_size_t),
                    ('PeakJobMemoryUsed', ctypes.c_size_t)]

    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
    k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    job = k32.CreateJobObjectW(None, None)
    if not job:
        return None
    info = _Etendu()
    info.Base.LimitFlags = 0x2000   # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):   # 9 : limites étendues
        k32.CloseHandle(job)
        return None
    return (k32, job)


def lire_en_parallele(chemins: list[Path], rels: list[str], mots, cp: re.Pattern | None, n: int,
                      tailles: list[int], delai: int, job=None) -> list:
    """Les résultats de `lire_un_fichier`, dans l'ordre de `chemins`, lus par `n` processus (les plus gros fichiers
    d'abord, seuls, puis le reste par paquets). À la première panne, les processus encore en cours sont arrêtés aussitôt
    et ErreurPassage est levée avec le message du PREMIER paquet en défaut, dans l'ordre des paquets."""
    fin = time.monotonic() + delai
    ordre = sorted(range(len(chemins)), key=lambda i: (-tailles[i], i))
    paquets = [[i] for i in ordre[:2 * n]]
    reste = ordre[2 * n:]
    pas = max(1, -(-len(reste) // (4 * n)))
    paquets += [reste[k:k + pas] for k in range(0, len(reste), pas)]
    resultats: list = [None] * len(chemins)
    arret = threading.Event()
    verrou = threading.Lock()
    vivants: set = set()
    tues: set = set()
    commande = [sys.executable, '-I', '-B', '-X', 'utf8', str(Path(__file__).resolve()), '--travailleur']

    def arreter_tout() -> None:
        """Plus aucun lancement ; un processus qui finit dans le délai de grâce garde sa propre issue, les autres sont
        tués (et leur paquet compte pour interrompu, jamais pour la cause de l'échec)."""
        arret.set()
        with verrou:
            encore = list(vivants)
        limite = time.monotonic() + GRACE_ARRET
        while encore and time.monotonic() < limite:
            time.sleep(0.05)
            encore = [proc for proc in encore if proc.poll() is None]
        with verrou:
            for proc in encore:
                tues.add(proc)
                try:
                    proc.kill()
                except OSError:
                    pass

    def travailler(paquet: list[int]) -> None:
        if arret.is_set():
            raise _Interrompu()
        restant = fin - time.monotonic()
        if restant <= 0:
            raise ErreurPassage('délai du passage dépassé')
        entree = pickle.dumps(([str(chemins[i]) for i in paquet], [rels[i] for i in paquet], mots, cp),
                              protocol=pickle.HIGHEST_PROTOCOL)
        with verrou:
            if arret.is_set():
                raise _Interrompu()
            proc = subprocess.Popen(commande, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    **_options_priorite())
            vivants.add(proc)
            dernier_passage['lances'] = dernier_passage.get('lances', 0) + 1   # témoin : processus réellement lancés
            dernier_passage['simultanes_max'] = max(dernier_passage.get('simultanes_max', 0), len(vivants))
            if job is not None and not job[0].AssignProcessToJobObject(job[1], int(proc._handle)):
                tues.add(proc)   # rattachement impossible : le processus ne doit pas pouvoir survivre au passage
                proc.kill()
                raise ErreurPassage('rattachement d\'un processus de lecture impossible')
        try:
            try:
                brut, _ = proc.communicate(entree, timeout=restant)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                raise ErreurPassage('délai du passage dépassé') from None
        finally:
            with verrou:
                vivants.discard(proc)
                interrompu = proc in tues
        if interrompu:
            raise _Interrompu()
        if proc.returncode != 0:
            raise ErreurPassage(_erreur_du_processus(brut, proc.returncode))
        try:
            sortie = pickle.loads(brut)
        except Exception:   # noqa: BLE001
            raise ErreurPassage('réponse illisible d\'un processus') from None
        # chaque résultat porte le chemin de son fichier : une réponse incomplète ou dans le désordre est refusée
        if not isinstance(sortie, list) or [s[0] for s in sortie] != [rels[i] for i in paquet]:
            raise ErreurPassage('réponse incomplète ou dans le désordre d\'un processus')
        for i, (_rel, notes, relire) in zip(paquet, sortie):
            resultats[i] = (notes, relire)

    with ThreadPoolExecutor(max_workers=n) as pool:
        futurs: list = []
        try:
            for p in paquets:   # r3 : la soumission aussi est couverte (interruption entre deux soumissions)
                futurs.append(pool.submit(travailler, p))
            # attente par tranches de 0,5 s : une interruption (Ctrl+C) atteint le fil principal sans délai
            en_cours = set(futurs)
            while en_cours:
                faits, en_cours = wait(en_cours, timeout=0.5, return_when=FIRST_EXCEPTION)
                if any(f.exception() is not None for f in faits):
                    arreter_tout()
                    for g in futurs:
                        g.cancel()
                    break
        except BaseException:   # interruption ou erreur du fil principal : aucun processus ne survit au passage
            arreter_tout()
            for g in futurs:
                g.cancel()
            raise
    erreurs = [f.exception() for f in futurs if not f.cancelled() and f.exception() is not None
               and not isinstance(f.exception(), _Interrompu)]
    if erreurs:
        premiere = erreurs[0]
        raise (premiere if isinstance(premiere, ErreurPassage) else ErreurPassage(type(premiere).__name__)) from None
    if any(r is None for r in resultats):
        raise ErreurPassage('fichier sans résultat')
    return resultats


def _travailleur() -> int:
    """Processus du passage parallèle : lit (chemins, chemins relatifs, mots, cp) sur l'entrée, écrit sur la sortie la
    liste des (chemin relatif, résultats de `lire_un_fichier`) ; en cas d'erreur, ('erreur', nom du type) et le code 3.
    N'affiche jamais une valeur."""
    if hasattr(os, 'nice'):
        os.nice(10)
    sys.path.insert(0, str(Path(__file__).resolve().parent))   # pour relire les objets du module importé par son nom
    code = 0
    try:
        chemins, rels, mots, cp = pickle.loads(sys.stdin.buffer.read())
        sortie = [(r, *lire_un_fichier(Path(c), r, mots, cp)) for c, r in zip(chemins, rels)]
    except Exception as exc:   # noqa: BLE001 — tout défaut du processus fait échouer le passage (code non nul)
        sortie, code = ('erreur', type(exc).__name__), 3
    sys.stdout.buffer.write(pickle.dumps(sortie, protocol=pickle.HIGHEST_PROTOCOL))
    sys.stdout.buffer.flush()
    return code


def scanner(racine: Path, mots: list[re.Pattern], exceptions: list[dict], cp: re.Pattern | None = None,
            processus: int | None = None) -> dict:
    """`processus` : nombre de processus de lecture (voir nombre_de_processus) ; 1 = passage séquentiel."""
    constats, admis, nb_fichiers, a_relire = [], [], 0, []

    def noter(type_, rel, ligne, valeur):
        joker = type_.removeprefix('base64:') not in TYPES_SANS_JOKER  # B6 : « * » n'admet pas ces types
        for e in exceptions:
            if (e['type'] == type_ or (e['type'] == '*' and joker)) and fnmatch.fnmatchcase(rel, e['chemin']) and e['valeur'].fullmatch(valeur):
                e['utilisee'] += 1
                admis.append({'type': type_, 'fichier': rel, 'ligne': ligne, 'exception': e['texte']})
                return
        constats.append({'type': type_, 'fichier': rel, 'ligne': ligne, 'valeur': valeur})

    dernier_passage.clear()   # rien de noté tant que le mode n'est pas choisi (un échec avant laisse un témoin vide)
    reglages = lire_reglages()
    chemins = list(fichiers(racine))
    if not chemins:   # racine vide : rien n'a été lu, aucun verdict ne peut en sortir
        raise ErreurPassage('racine sans aucun fichier')
    rels = [chemin.relative_to(racine).as_posix() for chemin in chemins]
    try:
        tailles = [chemin.stat().st_size for chemin in chemins]
    except OSError as exc:   # fichier disparu entre le parcours et la lecture : même échec dans les deux modes
        raise ErreurPassage(type(exc).__name__) from None
    n = nombre_de_processus(processus, len(chemins), max(tailles, default=0), reglages)
    modifiees = lecture_modifiee() if n > 1 else []
    job = None
    raison = ''
    if modifiees:   # les processus relisent le module sur le disque : ils ne verraient pas ces modifications
        n, raison = 1, 'lecture modifiée'
    elif n > 1 and not LECTURE_PARCOURUE:   # r3 : une globale lue que la garde ne sait pas parcourir
        n, raison = 1, 'lecture non parcourable : %s' % ', '.join(_NON_PARCOURUES)
    elif n > 1:
        job = _job_qui_tue_avec_moi()
        if job is None:   # r3 : sans job (hors de Windows aussi), un arrêt brutal laisserait des processus
            n, raison = 1, 'arrêt des processus non garanti (pas de job object)'
    dernier_passage.update({'processus': n, 'lecture_modifiee': modifiees, 'raison_sequentiel': raison,
                            'lances': 0, 'simultanes_max': 0})
    try:
        lus = (lire_en_parallele(chemins, rels, mots, cp, n, tailles, reglages['SCANNER_FUITES_DELAI'], job)
               if n > 1 else None)
    finally:
        if job is not None:
            job[0].CloseHandle(job[1])   # ferme le job : tout processus encore rattaché est tué
        temoin = os.environ.get('SCANNER_FUITES_TEMOIN', '').strip()
        if temoin:   # essais : nombre de processus choisi, réellement lancés et simultanés (jamais une valeur)
            try:
                Path(temoin).write_text(json.dumps(dernier_passage), encoding='utf-8')
            except OSError as exc:
                raise ErreurPassage('témoin non écrit (%s)' % type(exc).__name__) from None
    for k, chemin in enumerate(chemins):
        nb_fichiers += 1
        rel = rels[k]
        if lus is not None:
            notes, relire = lus[k]
        else:
            try:
                notes, relire = lire_un_fichier(chemin, rel, mots, cp)
            except Exception as exc:   # noqa: BLE001 — même message que le passage parallèle : le seul type
                raise ErreurPassage(type(exc).__name__) from None
        for type_, num, valeur in notes:
            e = exception_de_ligne(exceptions, chemin, rel, num, valeur) if type_ == 'mot_interdit' else None
            if e:
                e['utilisee'] += 1
                admis.append({'type': type_, 'fichier': rel, 'ligne': num, 'exception': e['texte']})
            else:
                noter(type_, rel, num, valeur)
        for num, valeur in relire:
            a_relire.append({'type': TYPE_A_RELIRE, 'fichier': rel, 'ligne': num, 'valeur': valeur})
    return {'fichiers': nb_fichiers, 'constats': constats, 'admis': admis, 'a_relire': a_relire,
            'exceptions_inutiles': [e['texte'] for e in exceptions if not e['utilisee']],
            'exceptions_inutiles_infos': [{'type': e['type'], 'source': e['source'], 'ligne': e.get('ligne', 0),
                                           'texte': e['texte']} for e in exceptions if not e['utilisee']]}


def _retirer_rapports(argv: list[str]) -> str | None:
    """L1 r2, r3 : jamais un rapport d'une passe précédente laissé en place après un échec, même quand les arguments
    sont refusés. Les --rapport sont lus dans les arguments BRUTS, avant argparse (sans abréviation possible), et
    supprimés. Rend le type de l'erreur si l'un ne peut pas l'être."""
    for i, arg in enumerate(argv):
        if arg == '--rapport' and i + 1 < len(argv):
            chemin = Path(argv[i + 1])
        elif arg.startswith('--rapport='):
            chemin = Path(arg.split('=', 1)[1])
        else:
            continue
        if chemin.exists() or chemin.is_symlink():
            try:
                chemin.unlink()
            except OSError as exc:
                return type(exc).__name__
    return None


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    erreur = _retirer_rapports(argv)
    if erreur:
        print('ERREUR : passage du scanner en échec, aucun verdict (ancien rapport non supprimé : %s)' % erreur,
              file=sys.stderr)
        return 2
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    p.add_argument('racine', type=Path)
    p.add_argument('--mots-interdits', type=Path)
    p.add_argument('--codes-postaux', type=Path, help='liste PRIVÉE des codes postaux des biens')
    p.add_argument('--exceptions', type=Path, action='append', default=[])
    p.add_argument('--rapport', type=Path)
    p.add_argument('--masquer', action='store_true', help='ne pas afficher les valeurs (journal public)')
    a = p.parse_args(argv)
    if not a.racine.is_dir():
        print('ERREUR : dossier absent : %s' % a.racine, file=sys.stderr)
        return 2
    mots = lire_mots_interdits(a.mots_interdits) if a.mots_interdits else []
    cp = lire_codes_postaux(a.codes_postaux) if a.codes_postaux else None
    try:
        r = scanner(a.racine, mots, lire_exceptions(a.exceptions), cp)
    except ErreurPassage as exc:   # échec FERMÉ : ni rapport, ni verdict
        print('ERREUR : passage du scanner en échec, aucun verdict (%s)' % exc, file=sys.stderr)
        return 2
    r['mots_interdits_actifs'] = bool(mots)
    r['codes_postaux_actifs'] = cp is not None
    if a.rapport:
        a.rapport.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding='utf-8')
    par_type: dict[str, int] = {}
    for c in r['constats']:
        par_type[c['type']] = par_type.get(c['type'], 0) + 1
    print('Fichiers lus : %d ; constats : %d ; admis par exception écrite : %d ; mots interdits : %s ; codes postaux : %s'
          % (r['fichiers'], len(r['constats']), len(r['admis']), 'oui' if mots else 'NON (liste privée absente)',
             'oui' if cp is not None else 'NON (liste privée absente)'))
    for t, n in sorted(par_type.items()):
        print('  %-18s %d' % (t, n))
    if mots:
        print('Montants de la liste lus : centimes %d, ambigus %d ; entiers ronds à relire (non bloquants) : %d'
              % (len(getattr(mots, 'montants', ())), len(getattr(mots, 'montants_ambigus', ())),
                 len(r['a_relire'])))
        for c in r['a_relire'][:200]:
            print('  À RELIRE %s:%s %s' % (c['fichier'], c['ligne'], '(masquée)' if a.masquer else c['valeur']))
    for c in r['constats'][:200]:
        valeur = '(masquée)' if a.masquer else c['valeur']
        print('  CONSTAT %s %s:%s %s' % (c['type'], c['fichier'], c['ligne'], valeur))
    for e in r['exceptions_inutiles_infos']:
        if a.masquer:  # N8 : ni chemin, ni valeur, ni raison : seulement le type, le fichier d'exceptions et la ligne
            print('  exception qui ne sert plus : %s (%s, ligne %d)' % (e['type'], e['source'], e['ligne']))
        else:
            print('  exception qui ne sert plus : %s' % e['texte'])
    return 1 if r['constats'] else 0


# ── Garde des constantes (L1 r2, r3) : les processus de lecture relisent ce fichier sur le disque. lire_un_fichier
# ELLE-MÊME et toute globale qu'elle lit, même indirectement (constantes, motifs, fonctions), sont notées au
# chargement ; si l'une a été remplacée ou modifiée depuis (objet, code ou valeurs par défaut d'une fonction, contenu
# d'une constante), le passage reste séquentiel, seul à voir la modification. Une globale lue que la garde ne sait
# pas parcourir (classe ou fonction enveloppée de ce module, objet appelable d'un type inconnu) interdit le parallèle.
def _sorte(objet) -> str:
    """'fonction' (parcourue), 'externe' (comparée par identité), 'non_parcourable' ou 'donnee' (contenu comparé)."""
    module = getattr(objet, '__module__', None)
    if isinstance(objet, types.FunctionType):
        return 'fonction' if module == __name__ else 'externe'
    if isinstance(objet, types.ModuleType):
        return 'externe'
    if isinstance(objet, (types.BuiltinFunctionType, type)):
        return 'externe' if module not in (__name__, None) else 'non_parcourable'
    if callable(objet):
        return 'non_parcourable'   # enveloppe (lru_cache, partial…), objet appelable : son code n'est pas lisible
    return 'donnee'


def _globales_lues(depart) -> tuple[set[str], list[str]]:
    vues, non_parcourues, a_voir = {depart.__name__}, [], [depart.__code__]
    while a_voir:
        code = a_voir.pop()
        a_voir.extend(c for c in code.co_consts if hasattr(c, 'co_names'))   # fonctions et compréhensions internes
        for nom in code.co_names:
            if nom in vues or nom not in globals():
                continue
            vues.add(nom)
            objet = globals()[nom]
            sorte = _sorte(objet)
            if sorte == 'fonction':
                a_voir.append(objet.__code__)
            elif sorte == 'non_parcourable':
                non_parcourues.append(nom)
    return vues, sorted(non_parcourues)


def _empreinte(objet):
    sorte = _sorte(objet)
    if sorte == 'fonction':   # le code par identité, les valeurs par défaut par leur représentation
        return ('fonction', id(objet.__code__), repr(objet.__defaults__), repr(objet.__kwdefaults__))
    if sorte != 'donnee':
        return None   # classe, module, objet externe : comparés par identité seulement
    try:
        return pickle.dumps(objet, protocol=pickle.HIGHEST_PROTOCOL)
    except Exception:   # noqa: BLE001 — objet non sérialisable : sa représentation
        return repr(objet)


def lecture_modifiee() -> list[str]:
    """Noms des globales lues par lire_un_fichier (elle comprise) qui ne sont plus celles du chargement."""
    return sorted(nom for nom, (objet, empreinte, code) in _ETAT_LECTURE.items()
                  if globals().get(nom) is not objet or getattr(objet, '__code__', None) is not code
                  or _empreinte(objet) != empreinte)


_NOMS_LUS, _NON_PARCOURUES = _globales_lues(lire_un_fichier)
_ETAT_LECTURE = {nom: (globals()[nom], _empreinte(globals()[nom]), getattr(globals()[nom], '__code__', None))
                 for nom in _NOMS_LUS}
LECTURE_PARCOURUE = not _NON_PARCOURUES


if __name__ == '__main__':
    if sys.argv[1:] == ['--travailleur']:
        sys.exit(_travailleur())
    sys.exit(main())
