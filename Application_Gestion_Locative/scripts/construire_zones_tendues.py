"""Construit data/zones_tendues.json (communes en zone tendue, par code postal).

Entrées (données, lues seulement, jamais exécutées) :
  --annexe        extrait du 1° de l'annexe du décret n° 2013-392 (CSV UTF-8,
                  colonnes agglomeration;departement;commune;code_insee)
  --codes-postaux Base officielle des codes postaux (La Poste) ou son extrait
                  figé (CSV « ; », colonnes code INSEE;nom;code postal;libellé;ligne 5)
Sorties :
  --sortie         le JSON (même nom que celui lu par l'application)
  --extrait-sortie (facultatif) l'extrait utile de la base des codes postaux

Le script est rejouable : mêmes entrées, même JSON octet pour octet (aucune
date du jour, tri stable, fins de ligne LF). Il refuse de produire si une
commune de l'annexe n'a aucun code postal.

Écriture gardée (garde L1) : la variable d'environnement L1_CONFIRM_WRITE doit valoir YES,
sinon le script n'écrit rien et rend le code 2.

Exemple :
  python -I scripts/construire_zones_tendues.py --annexe A.csv \
      --codes-postaux base.csv --encodage iso-8859-1 --sortie data/zones_tendues.json \
      --extrait-sortie zones_tendues_codes_postaux_laposte.csv
"""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import sys

EMPREINTE_ANNEXE_ATTENDUE = '73e1930b17865244bd12ce1ad827193c85da41ce8dcc796782b8582caa3cb53f'
NOMBRE_COMMUNES_ATTENDU = 1430

SOURCE_TEXTE = (
    "Décret n° 2013-392 du 10 mai 2013, annexe, 1° (liste des communes de l'article 17, I, "
    "de la loi n° 89-462 : décret n° 2015-650, art. 1er ; décret n° 2017-1198, art. 1er)"
)
ADRESSE_TEXTE = 'https://www.legifrance.gouv.fr/loda/id/JORFTEXT000027399823/2026-12-31'
DATE_VERSION_TEXTE = '2025-12-24'
LU_LE = '2026-12-06'
A_VERIFIER_APRES = '2026-12-31'
NOTE_APRES = (
    "Décret n° 2013-392 abrogé au 1er janvier 2027 (décret n° 2026-831, art. 2 et 3) ; "
    "les décrets n° 2015-650 et n° 2017-1198 y renvoient encore ; liste identique, par code INSEE, "
    "au 1° de l'annexe du décret n° 2026-831 (lu le 06/12/2026)."
)
CODES_POSTAUX_SOURCE = (
    "Base officielle des codes postaux (La Poste), data.gouv.fr, "
    "ressource du 17/11/2026, Licence Ouverte v2.0"
)
ADRESSE_CODES_POSTAUX = 'https://data.laposte.fr/data-fair/api/v1/datasets/laposte-hexasmal/raw'
DATE_RESSOURCE_CODES_POSTAUX = '17/11/2026'

ARRONDISSEMENTS = (
    ('75056', 'Paris', range(75101, 75121)),
    ('69123', 'Lyon', range(69381, 69390)),
    ('13055', 'Marseille', range(13201, 13217)),
)

CORRESPONDANCES_INSEE = {

    '69114': ('69159', 'PORTE DES PIERRES DOREES'),
}

_MOTIF_EMPREINTE_ENTETE =re.compile(r'^## SHA-256 du fichier source complet : ([0-9a-f]{64})$')

CONFIRM_WRITE_ENV = 'L1_CONFIRM_WRITE'

def _confirmer_ecriture_l1():
    """Documentation retirée de la version publique."""
    if os.environ.get(CONFIRM_WRITE_ENV) == 'YES':
        return True
    print("[L1-GUARD] Écriture bloquée : relancer avec %s=YES pour écrire le fichier de sortie."
          % CONFIRM_WRITE_ENV, file=sys.stderr)
    return False

def _lire_octets(chemin):
    with open(chemin, 'rb') as f:
        return f.read()

def lire_annexe(chemin):
    """Documentation retirée de la version publique."""
    brut = _lire_octets(chemin)
    empreinte = hashlib.sha256(brut).hexdigest()
    lecteur = csv.DictReader(io.StringIO(brut.decode('utf-8'), newline=''), delimiter=';')
    lignes = []
    for ligne in lecteur:
        lignes.append({
            'agglomeration': ligne['agglomeration'],
            'departement': ligne['departement'],
            'commune': ligne['commune'],
            'insee': ligne['code_insee'],
        })
    return lignes, empreinte

def lire_codes_postaux(chemin, encodage):
    """Documentation retirée de la version publique."""
    brut = _lire_octets(chemin)
    empreinte = hashlib.sha256(brut).hexdigest()
    texte = brut.decode(encodage)
    lignes = []
    for ligne in texte.splitlines():
        if ligne.startswith('#'):
            m = _MOTIF_EMPREINTE_ENTETE.match(ligne)
            if m:
                empreinte = m.group(1)
            continue
        if not ligne.strip():
            continue
        champs = ligne.split(';')
        champs += [''] * (5 - len(champs))
        lignes.append(tuple(champs[:5]))
    return lignes, empreinte

def _insee_rattache(insee, nom, insee_annexe):
    """Documentation retirée de la version publique."""
    for insee_commune, _nom, plage in ARRONDISSEMENTS:
        if insee.isdigit() and int(insee) in plage and insee_commune in insee_annexe:
            return insee_commune
    if insee in CORRESPONDANCES_INSEE and insee not in insee_annexe:
        insee_annexe_voulu, nom_attendu = CORRESPONDANCES_INSEE[insee]
        if insee_annexe_voulu in insee_annexe:
            if nom != nom_attendu:
                raise SystemExit("Refus : le code %s de la base porte « %s » et non « %s »."
                                 % (insee, nom, nom_attendu))
            return insee_annexe_voulu
    return insee

def construire(chemin_annexe, chemin_codes_postaux, encodage):
    """Documentation retirée de la version publique."""
    communes_annexe, empreinte_annexe = lire_annexe(chemin_annexe)
    if empreinte_annexe != EMPREINTE_ANNEXE_ATTENDUE:
        raise SystemExit("Refus : l'empreinte de l'annexe ne correspond pas à celle attendue.")
    if len(communes_annexe) != NOMBRE_COMMUNES_ATTENDU:
        raise SystemExit("Refus : %d communes dans l'annexe au lieu de %d."
                         % (len(communes_annexe), NOMBRE_COMMUNES_ATTENDU))
    nom_par_insee = {}
    for c in communes_annexe:
        if c['insee'] in nom_par_insee:
            raise SystemExit("Refus : code INSEE en double dans l'annexe : %s." % c['insee'])
        nom_par_insee[c['insee']] = c['commune']

    base, empreinte_source = lire_codes_postaux(chemin_codes_postaux, encodage)
    insee_de_ligne = [_insee_rattache(ligne[0], ligne[1], nom_par_insee) for ligne in base]

    insee_par_cp = {}
    for ligne, insee in zip(base, insee_de_ligne):
        insee_par_cp.setdefault(ligne[2], set()).add(insee)
    cp_par_insee = {}
    for cp, ensemble in insee_par_cp.items():
        for insee in ensemble:
            cp_par_insee.setdefault(insee, set()).add(cp)

    sans_cp = sorted(i for i in nom_par_insee if i not in cp_par_insee)
    if sans_cp:
        raise SystemExit("Refus : commune(s) de l'annexe sans code postal : %s" % ', '.join(
            '%s (%s)' % (nom_par_insee[i], i) for i in sans_cp))

    codes_surs = {}
    codes_partiels = {}
    for cp in sorted(insee_par_cp):
        ensemble = insee_par_cp[cp]
        listees = sorted(i for i in ensemble if i in nom_par_insee)
        if not listees:
            continue
        noms = [nom_par_insee[i] for i in listees]
        if len(listees) == len(ensemble):
            codes_surs[cp] = noms
        else:
            codes_partiels[cp] = noms

    communes = []
    for c in sorted(communes_annexe, key=lambda c: c['insee']):
        communes.append({
            'insee': c['insee'],
            'commune': c['commune'],
            'departement': c['departement'],
            'agglomeration': c['agglomeration'],
            'codes_postaux': sorted(cp_par_insee[c['insee']]),
        })

    donnees = {
        'meta': {
            'source': SOURCE_TEXTE,
            'adresse': ADRESSE_TEXTE,
            'date_version_texte': DATE_VERSION_TEXTE,
            'lu_le': LU_LE,
            'empreinte_extrait': empreinte_annexe,
            'nombre_communes': len(communes),
            'codes_postaux_source': CODES_POSTAUX_SOURCE,
            'codes_postaux_empreinte_source': empreinte_source,
            'nombre_codes_postaux_surs': len(codes_surs),
            'nombre_codes_postaux_partiels': len(codes_partiels),
            'a_verifier_apres': A_VERIFIER_APRES,
            'note_apres': NOTE_APRES,
        },
        'communes': communes,
        'codes_postaux': codes_surs,
        'codes_postaux_partiels': codes_partiels,
    }
    sortie = json.dumps(donnees, ensure_ascii=False, indent=2) + '\n'

    codes_utiles = set(codes_surs) | set(codes_partiels)
    lignes_retenues = [ligne for ligne in base if ligne[2] in codes_utiles]
    return sortie.encode('utf-8'), lignes_retenues, empreinte_source

def contenu_extrait(lignes_retenues, empreinte_source):
    """Documentation retirée de la version publique."""
    entete = [
        "## Extrait de la Base officielle des codes postaux (La Poste) : lignes dont le code postal "
        "est porté par au moins une commune du 1° de l'annexe du décret n° 2013-392.",
        "## Source : %s" % CODES_POSTAUX_SOURCE.replace(', Licence Ouverte v2.0', ''),
        "## Adresse : %s" % ADRESSE_CODES_POSTAUX,
        "## Date de la ressource : %s" % DATE_RESSOURCE_CODES_POSTAUX,
        "## SHA-256 du fichier source complet : %s" % empreinte_source,
        "## Licence Ouverte v2.0 — source : La Poste, Base officielle des codes postaux",
        "#Code_commune_INSEE;Nom_de_la_commune;Code_postal;Libellé_d_acheminement;Ligne_5",
    ]
    corps = [';'.join(ligne) for ligne in lignes_retenues]
    return ('\n'.join(entete + corps) + '\n').encode('utf-8')

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--annexe', required=True)
    p.add_argument('--codes-postaux', required=True)
    p.add_argument('--encodage', default='iso-8859-1',
                   help="encodage du fichier des codes postaux (base La Poste : iso-8859-1 ; extrait figé : utf-8)")
    p.add_argument('--sortie', required=True)
    p.add_argument('--extrait-sortie')
    args = p.parse_args(argv)
    if not _confirmer_ecriture_l1():
        return 2

    octets, lignes_retenues, empreinte_source = construire(args.annexe, args.codes_postaux, args.encodage)
    with open(args.sortie, 'wb') as f:
        f.write(octets)
    if args.extrait_sortie:
        with open(args.extrait_sortie, 'wb') as f:
            f.write(contenu_extrait(lignes_retenues, empreinte_source))
    print('JSON : %s (%d octets, sha256 %s)' % (
        os.path.basename(args.sortie), len(octets), hashlib.sha256(octets).hexdigest()))
    return 0

if __name__ == '__main__':
    sys.exit(main())
