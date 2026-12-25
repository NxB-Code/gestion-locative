"""Documentation retirée de la version publique."""
import csv
import logging
import re
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode

REPERTOIRE_TABLES = Path(__file__).resolve().parent / 'echeances_tables'
FICHIER_ATTESTATIONS = 'depots_attestes.csv'

COLONNES_REFERENTIEL = ('id', 'entite', 'echeance', 'formulaire', 'periodicite', 'date_legale', 'date_ref',
                        'qui_aujourdhui', 'preuve_depot', 'source', 'degre')
COLONNES_AJOUTEES = ('regle_date', 'nature_registre', 'mois', 'jour', 'decalage_mois', 'date_fixe',
                     'date_fixe_en_ligne', 'delai_teleprocedure_jours', 'degre_date', 'degre_teleprocedure',
                     'source_teleprocedure', 'mention')
COLONNES_TABLE = COLONNES_REFERENTIEL + COLONNES_AJOUTEES
COLONNES_ATTESTATIONS = ('entite', 'formulaire', 'millesime', 'date_envoi', 'source', 'degre', 'ref_depot', 'ref_date',
                         'periode_fin')

REGLES_DATE = ('limite_depot', 'jour_fixe', 'apres_cloture', 'date_fixe', 'periodique', 'aucune', 'sans_objet')
DEGRES = ('certain', 'probable', 'incertain', 'à vérifier')
DEGRES_ATTESTATION = ('certain', 'probable')

NATURE_2072 = '2072'
NATURE_2065 = '2065'
NATURES_LIMITE_DEPOT = ('2072', '2031', '2065')
FORMULAIRES_ATTESTES = ('2072', '2031', '2065')

_ENVOI_ANNEE_SUIVANTE = ('2072', '2031')

FORMULAIRES_EXERCICE = ('2031', '2065')
SOURCES_TELEPROCEDURE = ('calendrier', 'calculee')

ENTITES_REFERENTIEL = (('TAMARIX', "SCI à l'impôt sur le revenu (déclaration 2072)"),
                       ('LMNP', 'Location meublée au régime réel (déclaration 2031)'),
                       ('SAULE', "SCI à l'impôt sur les sociétés, exercice clos le 30 juin (déclaration 2065)"),
                       ('ORMAIE', "SCI à l'impôt sur le revenu, avec comptes courants d'associés et copropriété "
                                     "(déclaration 2072)"),
                       ('PPH', 'Biens détenus en nom propre'))
SEVERITE_2072 = 'avertissement'

_CLES_ENTITES = tuple(e[0] for e in ENTITES_REFERENTIEL)
_RANG = {'certain': 3, 'probable': 2, 'incertain': 1, 'à vérifier': 0, 'à trancher': 0}
_DEGRES_AJOUTES = DEGRES + ('à trancher',)
_MOTIF_TABLE = re.compile(r'echeances_([0-9]{4})\.csv')
_MOTIF_DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
_MOTIF_ENTIER = re.compile(r'[0-9]+')
_MOTIF_REFERENCE = re.compile(r'(entites|echeances)\.csv\|[^|]+\|[^|]+')

STATUTS = {'certaine': 'Certaine', 'probable': 'Probable', 'a_confirmer': 'À confirmer', 'sans_objet': 'Sans objet'}
LIBELLE_NON_ENREGISTRE = 'Dépôt non enregistré, à confirmer'
LIBELLE_A_VENIR = 'À venir'
LIBELLE_SANS = '—'

TEXTES_MOTIFS = {
    'aucun': "aucun calendrier n'est choisi sur sa fiche",
    'a_renseigner': "le calendrier à appliquer est à renseigner sur sa fiche",
    'discordant': "le calendrier choisi ne correspond pas à son régime fiscal ou à sa forme juridique",
}
TEXTE_MOTIF_DOUBLON = "le calendrier choisi est aussi appliqué à la société « {nom} »"

TEXTE_ALERTE_A_RENSEIGNER = ("Calendrier à appliquer à renseigner sur la fiche de cette société : sans lui, ni son "
                             "calendrier ni l'échéance de sa DAS2 ne sont affichés.")
TEXTE_ALERTE_NON_APPLIQUE = ("Calendrier choisi sur la fiche de cette société non appliqué : {motif}. Sans lui, ni son "
                             "calendrier ni l'échéance de sa DAS2 ne sont affichés.")
SEVERITE_CALENDRIER = 'avertissement'

class TableEcheancesInvalide(ValueError):
    """Documentation retirée de la version publique."""

def _date_iso(valeur):
    from db.declarations_deposees import date_iso
    return date_iso(valeur)

def _fr(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"

def _repertoire(repertoire):
    """Documentation retirée de la version publique."""
    return Path(repertoire or REPERTOIRE_TABLES)

def _rang(degre):
    return _RANG.get(degre, 0)

def _refus(fichier, numero, message):
    raise TableEcheancesInvalide(f"{fichier}, ligne {numero} : {message}")

def _entier(texte, mini, maxi):
    """Documentation retirée de la version publique."""
    if not _MOTIF_ENTIER.fullmatch(texte or ''):
        raise ValueError(texte)
    valeur = int(texte)
    if valeur < mini or valeur > maxi:
        raise ValueError(texte)
    return valeur

def _date_stricte(texte):
    """Documentation retirée de la version publique."""
    if not _MOTIF_DATE.fullmatch(texte or ''):
        raise ValueError(texte)
    return date.fromisoformat(texte)

def _lire_csv(chemin, colonnes):
    """Documentation retirée de la version publique."""
    nom = chemin.name
    try:
        with chemin.open(encoding='utf-8', newline='') as f:
            lignes = list(csv.reader(f, delimiter=';'))
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        logging.warning("Table versionnée illisible (%s) : %s", nom, exc, exc_info=exc)
        raise TableEcheancesInvalide(f"{nom}, ligne 1 : fichier illisible (le détail est dans le journal)") from exc
    if not lignes or tuple(lignes[0]) != tuple(colonnes):
        _refus(nom, 1, "en-tête différent des colonnes attendues")
    sortie = []
    for numero, valeurs in enumerate(lignes[1:], start=2):
        if len(valeurs) != len(colonnes):
            _refus(nom, numero, f"{len(colonnes)} colonnes attendues, {len(valeurs)} trouvées")
        sortie.append((numero, dict(zip(colonnes, valeurs))))
    return sortie

def millesimes_etablis(repertoire=None):
    """Documentation retirée de la version publique."""
    dossier = _repertoire(repertoire)
    if not dossier.is_dir():
        return []
    trouves = []
    for chemin in dossier.iterdir():
        m = _MOTIF_TABLE.fullmatch(chemin.name)
        if m and chemin.is_file():
            trouves.append(int(m.group(1)))
    return sorted(trouves)

def charger_table(millesime, repertoire=None):
    """Documentation retirée de la version publique."""
    millesime = int(millesime)
    chemin = _repertoire(repertoire) / f"echeances_{millesime}.csv"
    if not chemin.is_file():
        return None
    nom = chemin.name
    lignes = []
    vus = set()
    delai_2072 = None
    for numero, c in _lire_csv(chemin, COLONNES_TABLE):
        if not re.fullmatch(r'E-[0-9]{3}', c['id']):
            _refus(nom, numero, f"identifiant illisible : {c['id']!r}")
        if c['id'] in vus:
            _refus(nom, numero, f"identifiant en double : {c['id']}")
        vus.add(c['id'])
        if c['entite'] not in _CLES_ENTITES:
            _refus(nom, numero, f"entité inconnue : {c['entite']!r}")
        if c['degre'] not in DEGRES:
            _refus(nom, numero, f"degré inconnu : {c['degre']!r}")
        for colonne in ('degre_date', 'degre_teleprocedure'):
            if c[colonne] and c[colonne] not in _DEGRES_AJOUTES:
                _refus(nom, numero, f"{colonne} inconnu : {c[colonne]!r}")
        regle = c['regle_date']
        if regle not in REGLES_DATE:
            _refus(nom, numero, f"règle de date inconnue : {regle!r}")
        sans_date = regle in ('aucune', 'sans_objet')
        if bool(c['degre_date']) == sans_date:
            _refus(nom, numero, "degre_date doit être vide si et seulement si la règle est « aucune » ou « sans_objet »")
        if not sans_date and not c['date_ref']:
            _refus(nom, numero, "aucune date sans source : date_ref est vide")
        if (regle == 'sans_objet') != (c['periodicite'] == 'sans objet'):
            _refus(nom, numero, "« sans_objet » et la périodicité « sans objet » vont ensemble")
        if regle == 'limite_depot' and c['nature_registre'] not in NATURES_LIMITE_DEPOT:
            _refus(nom, numero, f"nature_registre refusée pour limite_depot : {c['nature_registre']!r}")
        if regle == 'jour_fixe':
            try:
                date(millesime, _entier(c['mois'], 1, 12), _entier(c['jour'], 1, 31))
            except ValueError:
                _refus(nom, numero, f"jour_fixe : le jour {c['jour']!r} du mois {c['mois']!r} n'existe pas")
        if regle == 'apres_cloture':
            try:
                _entier(c['decalage_mois'], 1, 24)
                if c['jour']:
                    _entier(c['jour'], 1, 31)
            except ValueError:
                _refus(nom, numero, "apres_cloture : decalage_mois (1 à 24) ou jour (1 à 31) illisible")
        for colonne in ('date_fixe', 'date_fixe_en_ligne'):
            if regle == 'date_fixe' and colonne == 'date_fixe' and not c[colonne]:
                _refus(nom, numero, "date_fixe : la date est vide")
            if c[colonne]:
                try:
                    valeur = _date_stricte(c[colonne])
                except ValueError:
                    _refus(nom, numero, f"{colonne} illisible (AAAA-MM-JJ attendu) : {c[colonne]!r}")
                if valeur < date(millesime, 1, 1) or valeur > date(millesime + 2, 12, 31):
                    _refus(nom, numero, f"{colonne} hors de la fenêtre du millésime : {c[colonne]}")
        if regle == 'periodique' and not c['mention']:
            _refus(nom, numero, "periodique : la mention est obligatoire")
        if c['delai_teleprocedure_jours']:
            try:
                _entier(c['delai_teleprocedure_jours'], 1, 31)
            except ValueError:
                _refus(nom, numero, f"delai_teleprocedure_jours illisible (1 à 31) : {c['delai_teleprocedure_jours']!r}")
        avec_delai = bool(c['delai_teleprocedure_jours'])
        if avec_delai and regle != 'limite_depot':
            _refus(nom, numero, "delai_teleprocedure_jours n'est admis que sur une ligne « limite_depot »")
        if c['source_teleprocedure'] and c['source_teleprocedure'] not in SOURCES_TELEPROCEDURE:
            _refus(nom, numero, f"source_teleprocedure inconnue : {c['source_teleprocedure']!r}")
        if bool(c['source_teleprocedure']) != avec_delai:
            _refus(nom, numero, "source_teleprocedure est renseignée si et seulement si le délai l'est")
        if bool(c['degre_teleprocedure']) != avec_delai:
            _refus(nom, numero, "degre_teleprocedure est renseigné si et seulement si le délai l'est")
        if regle == 'limite_depot' and c['decalage_mois']:
            try:
                _entier(c['decalage_mois'], 1, 24)
            except ValueError:
                _refus(nom, numero, "limite_depot : decalage_mois illisible (1 à 24)")
            if c['nature_registre'] != NATURE_2065:
                _refus(nom, numero, "limite_depot : decalage_mois n'est admis que pour la déclaration de résultat de l'IS")
        if avec_delai and _rang(c['degre_teleprocedure']) > _rang(c['degre_date']):
            _refus(nom, numero, "degre_teleprocedure ne peut pas être plus certain que degre_date")
        if regle == 'limite_depot' and c['nature_registre'] == NATURE_2072:
            if not c['delai_teleprocedure_jours']:
                _refus(nom, numero, "limite_depot de la 2072 : delai_teleprocedure_jours est obligatoire")
            if delai_2072 is None:
                delai_2072 = c['delai_teleprocedure_jours']
            elif c['delai_teleprocedure_jours'] != delai_2072:
                _refus(nom, numero, "toutes les lignes limite_depot de la 2072 d'une table ont le même délai de téléprocédure")
        lignes.append(c)
    return lignes

def delai_2072(millesime, repertoire=None):
    """Documentation retirée de la version publique."""
    table = charger_table(millesime, repertoire)
    if table is None:
        return None
    for c in table:
        if c['regle_date'] == 'limite_depot' and c['nature_registre'] == NATURE_2072 \
                and c['delai_teleprocedure_jours']:
            return int(c['delai_teleprocedure_jours'])
    return None

def charger_attestations(repertoire=None):
    """Documentation retirée de la version publique."""
    chemin = _repertoire(repertoire) / FICHIER_ATTESTATIONS
    if not chemin.is_file():
        return []
    nom = chemin.name
    sortie, vus = [], set()
    for numero, c in _lire_csv(chemin, COLONNES_ATTESTATIONS):
        if c['entite'] not in _CLES_ENTITES:
            _refus(nom, numero, f"entité inconnue : {c['entite']!r}")
        if c['formulaire'] not in FORMULAIRES_ATTESTES:
            _refus(nom, numero, f"formulaire non attestable : {c['formulaire']!r}")
        if not re.fullmatch(r'[0-9]{4}', c['millesime']):
            _refus(nom, numero, f"millésime illisible : {c['millesime']!r}")
        millesime = int(c['millesime'])

        if c['formulaire'] in FORMULAIRES_EXERCICE:
            try:
                fin_exercice = _date_stricte(c['periode_fin'])
            except ValueError:
                _refus(nom, numero, f"periode_fin illisible (AAAA-MM-JJ attendu, obligatoire pour la {c['formulaire']}) : "
                                    f"{c['periode_fin']!r}")
            if fin_exercice.year != millesime:
                _refus(nom, numero, "periode_fin n'est pas dans l'année du millésime")
        elif c['periode_fin']:
            _refus(nom, numero, f"periode_fin doit être vide pour la {c['formulaire']}")
        try:
            envoi = _date_stricte(c['date_envoi'])
        except ValueError:
            _refus(nom, numero, f"date_envoi illisible (AAAA-MM-JJ attendu) : {c['date_envoi']!r}")

        plancher = date(millesime + 1, 1, 1) if c['formulaire'] in _ENVOI_ANNEE_SUIVANTE else date(millesime, 1, 1)
        if envoi < plancher:
            _refus(nom, numero, "date_envoi antérieure à la période déclarée")
        if not c['source'] or _fr(c['date_envoi']) not in c['source']:
            _refus(nom, numero, "source vide ou sans la date d'envoi écrite JJ/MM/AAAA")
        if c['degre'] not in DEGRES_ATTESTATION:
            _refus(nom, numero, f"degré insuffisant pour une attestation : {c['degre']!r}")
        for colonne in ('ref_depot', 'ref_date'):
            if not _MOTIF_REFERENCE.fullmatch(c[colonne]):
                _refus(nom, numero, f"{colonne} illisible : {c[colonne]!r}")
        cle = (c['entite'], c['formulaire'], millesime)
        if cle in vus:
            _refus(nom, numero, "attestation en double (entité, formulaire, millésime)")
        vus.add(cle)
        sortie.append(dict(c, millesime=millesime))
    return sortie

def echeance_teleprocedure(base_iso, delai_jours):
    """Documentation retirée de la version publique."""
    from db.garde_exercice_clos import est_jour_ouvre, jour_ouvre_suivant
    base = date.fromisoformat(base_iso)
    brute = base + timedelta(days=int(delai_jours)) if delai_jours else base
    return {'base': base_iso, 'brute': brute.isoformat(), 'echeance': jour_ouvre_suivant(brute).isoformat(),
            'brute_ouvree': est_jour_ouvre(brute)}

def base_reportee(base_iso, fin_iso, decalage_mois):
    """Documentation retirée de la version publique."""
    if not decalage_mois:
        return False
    from db.garde_exercice_clos import _ajouter_mois, jour_ouvre_suivant
    nominal = _ajouter_mois(date.fromisoformat(fin_iso), int(decalage_mois))
    base = date.fromisoformat(base_iso)
    return base != nominal and jour_ouvre_suivant(nominal) == base

def libelle_teleprocedure(ligne, base_iso, fin_iso):
    """Documentation retirée de la version publique."""
    t = echeance_teleprocedure(base_iso, ligne['delai_teleprocedure_jours'])
    reserves = []
    if ligne['source_teleprocedure'] == 'calculee':
        reserves.append('calculée')
    if ligne['degre_teleprocedure'] == 'probable':
        reserves.append('probable')
    elif ligne['degre_teleprocedure'] in ('incertain', 'à vérifier', 'à trancher'):
        reserves.append('à confirmer')
    if base_reportee(base_iso, fin_iso, ligne['decalage_mois']):
        reserves.append('date de base reportée : à confirmer')
    if not t['brute_ouvree']:
        reserves.append(f"jour non ouvré : à confirmer ; report au {_fr(t['echeance'])} non établi")
    texte = f"{_fr(t['brute'])} en téléprocédure"
    return texte + (f" ({' ; '.join(reserves)})" if reserves else '')

def statut_ligne(ligne, date_disponible):
    """Documentation retirée de la version publique."""
    regle = ligne['regle_date']
    if regle == 'sans_objet':
        return 'sans_objet'
    if regle == 'aucune' or (regle != 'periodique' and not date_disponible):
        return 'a_confirmer'
    rang = min(_rang(ligne['degre']), _rang(ligne['degre_date']))
    return {3: 'certaine', 2: 'probable'}.get(rang, 'a_confirmer')

def depose_2072(societe):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import regime_effectif
    from db.formes_juridiques import entite_depose_2072
    societe = dict(societe)
    code = regime_effectif(societe).strip()
    if code.upper() == 'IR' or code.upper().endswith('-IR'):
        code = 'IR'
    return entite_depose_2072(code, societe.get('forme_juridique'))

def etat_depot(conn, id_societe, cle_entite, nature, debut, fin, delai_jours, aujourdhui, attestations):
    """Documentation retirée de la version publique."""
    from db.declarations_deposees import deposees_pour
    from db.garde_exercice_clos import date_limite_depot
    aujourdhui = _date_iso(aujourdhui)
    base = date_limite_depot(nature, debut, fin)
    echeance = echeance_teleprocedure(base, delai_jours)['echeance']
    resultat = {'base': base, 'echeance': echeance, 'date_depot': None}
    deposes = deposees_pour(conn, id_societe, nature, debut, fin)
    if deposes:
        premier = min(deposes, key=lambda d: (d['date_depot'], d['id']))
        suffixe = ' (date estimée)' if premier.get('date_estimee') else ''
        return dict(resultat, code='registre', date_depot=premier['date_depot'],
                    libelle=f"Déposée (registre) le {_fr(premier['date_depot'])}{suffixe}")
    if cle_entite is not None:
        for a in attestations:
            if (a['entite'], a['formulaire'], a['millesime']) != (cle_entite, nature, int(fin[:4])):
                continue
            if a['date_envoi'] > aujourdhui:
                continue
            if a['periode_fin'] and a['periode_fin'] != fin:
                continue
            return dict(resultat, code='referentiel', libelle=f"Déposée selon le référentiel (source : {a['source']})")
    if aujourdhui <= base:
        return dict(resultat, code='a_venir', libelle=LIBELLE_A_VENIR)
    if aujourdhui <= echeance:
        return dict(resultat, code='delai_teleprocedure',
                    libelle=f"Non enregistrée — délai de téléprocédure jusqu'au {_fr(echeance)}")
    return dict(resultat, code='non_enregistre', libelle=LIBELLE_NON_ENREGISTRE)

def _societes_actives(conn):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM societes WHERE (archive = 0 OR archive IS NULL) ORDER BY nom_societe").fetchall()]

def texte_motif(conn, id_societe, motif):
    """Documentation retirée de la version publique."""
    if motif != 'doublon':
        return TEXTES_MOTIFS.get(motif, TEXTES_MOTIFS['a_renseigner'])
    from db.rattachement_referentiel import reglage_saisi, societe_portant_deja
    autre = societe_portant_deja(conn, reglage_saisi(conn, id_societe), id_societe)
    ligne = conn.execute("SELECT nom_societe FROM societes WHERE id_societe = ?", (autre,)).fetchone() if autre else None
    nom = (ligne[0] if ligne and ligne[0] else None) or autre or ''
    return TEXTE_MOTIF_DOUBLON.format(nom=nom)

def _date_calculee(conn, ligne, millesime, id_societe):
    """Documentation retirée de la version publique."""
    regle = ligne['regle_date']
    vide = {'date': None, 'motif': '', 'periode': None}
    if regle == 'jour_fixe':
        return dict(vide, date=date(millesime, int(ligne['mois']), int(ligne['jour'])).isoformat())
    if regle == 'date_fixe':
        return dict(vide, date=ligne['date_fixe'])
    if regle not in ('limite_depot', 'apres_cloture'):
        return vide
    from db.faits_declares import periode_annuelle
    nature = ligne['nature_registre']
    exercice = regle == 'apres_cloture' or nature != NATURE_2072
    if exercice:
        from db.fiscal.exercice import bornes_exercice
        bornes = bornes_exercice(conn, id_societe, millesime)
        if bornes['point']:
            return dict(vide, motif=bornes['point']['message'])
    if regle == 'apres_cloture':
        from db.garde_exercice_clos import _ajouter_mois
        cloture = date.fromisoformat(bornes['fin'])
        decalage = int(ligne['decalage_mois'])
        if not ligne['jour']:
            return dict(vide, date=_ajouter_mois(cloture, decalage).isoformat())
        premier = _ajouter_mois(cloture.replace(day=1), decalage)
        dernier = (premier.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        return dict(vide, date=premier.replace(day=min(int(ligne['jour']), dernier.day)).isoformat())
    from db.garde_exercice_clos import date_limite_depot
    debut, fin = periode_annuelle(conn, id_societe, nature, millesime)
    return {'date': date_limite_depot(nature, debut, fin), 'motif': '', 'periode': (debut, fin)}

def calendrier(conn, millesime, aujourdhui, id_societe=None, repertoire=None):
    """Documentation retirée de la version publique."""
    millesime = int(millesime)
    aujourdhui = _date_iso(aujourdhui)
    etablis = millesimes_etablis(repertoire)
    table = charger_table(millesime, repertoire)
    etabli = table is not None
    modele = table if etabli else (charger_table(etablis[-1], repertoire) if etablis else [])
    attestations = charger_attestations(repertoire)
    societes = {s['id_societe']: s for s in _societes_actives(conn)}

    from db.rattachement_referentiel import rattachements_des_societes
    rattachements = rattachements_des_societes(conn)
    societe_de_la_cle = {cle_rattachee: ident for ident, (cle_rattachee, _motif) in rattachements.items() if cle_rattachee}
    entites = []
    for cle, _libelle in ENTITES_REFERENTIEL:
        id_base = societe_de_la_cle.get(cle)
        if id_base is None or id_base not in societes or (id_societe and id_base != id_societe):
            continue
        lignes = []
        for ligne in (c for c in modele if c['entite'] == cle):
            lignes.append(_ligne_affichee(conn, ligne, millesime, etabli, id_base, cle, aujourdhui, attestations))
        entites.append({'cle': cle, 'nom': societes[id_base]['nom_societe'] or id_base, 'id_societe': id_base,
                        'lignes': lignes})
    sans_calendrier = []
    for ident, societe in societes.items():
        cle_rattachee, motif = rattachements.get(ident, (None, 'a_renseigner'))
        if cle_rattachee or (id_societe and ident != id_societe):
            continue
        sans_calendrier.append({'id_societe': ident, 'nom': societe['nom_societe'] or ident, 'motif': motif,
                                'texte_motif': texte_motif(conn, ident, motif)})
    return {'millesime': millesime, 'etabli': etabli, 'millesime_liste': etablis, 'entites': entites,
            'sans_calendrier': sans_calendrier, 'nb_societes_actives': len(societes)}

def _ligne_affichee(conn, ligne, millesime, etabli, id_base, cle, aujourdhui, attestations):
    """Documentation retirée de la version publique."""
    base = {'id': ligne['id'], 'echeance': ligne['echeance'], 'formulaire': ligne['formulaire'], 'date_ref': ligne['date_ref']}
    if not etabli:
        return dict(base, date=None, date_fr='à confirmer', statut='a_confirmer', statut_libelle=STATUTS['a_confirmer'],
                    precision=f"Calendrier de {millesime} non établi.", depot=LIBELLE_SANS, depot_code='sans')
    calc = _date_calculee(conn, ligne, millesime, id_base)
    statut = statut_ligne(ligne, calc['date'] is not None)
    affichee = statut in ('certaine', 'probable')
    parts = [ligne['mention']] if ligne['mention'] else []
    if statut == 'a_confirmer' and calc['date']:
        parts.append(f"Repère : {_fr(calc['date'])}.")
    if calc['motif']:
        parts.append(calc['motif'])
    if affichee and calc['date'] and ligne['delai_teleprocedure_jours']:
        parts.append(libelle_teleprocedure(ligne, calc['date'], calc['periode'][1]) + '.')
    if affichee and calc['date'] and ligne['date_fixe_en_ligne']:
        parts.append(f"en ligne : {_fr(ligne['date_fixe_en_ligne'])}")
    if statut == 'sans_objet':
        texte_date = '—'
    elif ligne['regle_date'] == 'periodique':
        texte_date = 'Périodique'
    elif affichee and calc['date']:
        texte_date = _fr(calc['date'])
    else:
        texte_date = 'à confirmer'
    depot_code, depot = 'sans', LIBELLE_SANS
    if ligne['regle_date'] == 'limite_depot' and calc['date']:
        e = etat_depot(conn, id_base, cle, ligne['nature_registre'], calc['periode'][0], calc['periode'][1],
                       ligne['delai_teleprocedure_jours'], aujourdhui, attestations)
        depot_code, depot = e['code'], e['libelle']
    return dict(base, date=calc['date'] if affichee else None, date_fr=texte_date, statut=statut,
                statut_libelle=STATUTS[statut], precision=' '.join(parts), depot=depot, depot_code=depot_code)

def alertes_2072_a_confirmer(conn, aujourdhui, id_societe=None, repertoire=None):
    """Documentation retirée de la version publique."""
    from db.declarations_deposees import periodes_proposees
    from db.garde_exercice_clos import date_limite_depot
    aujourdhui = _date_iso(aujourdhui)
    attestations = charger_attestations(repertoire)
    delais = {}
    for m in millesimes_etablis(repertoire):
        d = delai_2072(m, repertoire)
        if d is not None:
            delais[m] = d
    alertes = []
    from db.rattachement_referentiel import rattachements_des_societes
    rattachements = rattachements_des_societes(conn)
    for soc in _societes_actives(conn):
        if (id_societe and soc['id_societe'] != id_societe) or not depose_2072(soc):
            continue
        candidates = []
        for p in periodes_proposees(conn, soc['id_societe'], aujourdhui):
            annee = int(p['fin'][:4])
            if p['nature'] != NATURE_2072 or annee not in delais:
                continue
            echeance = echeance_teleprocedure(date_limite_depot(p['nature'], p['debut'], p['fin']), delais[annee])['echeance']
            if echeance < aujourdhui:
                candidates.append((annee, p, echeance))
        if not candidates:
            continue
        annee, p, echeance = max(candidates, key=lambda c: c[0])
        cle = rattachements.get(str(soc['id_societe']), (None, None))[0]
        etat = etat_depot(conn, soc['id_societe'], cle, p['nature'], p['debut'], p['fin'], delais[annee], aujourdhui,
                          attestations)
        if etat['code'] != 'non_enregistre':
            continue
        alertes.append({
            'id_societe': soc['id_societe'], 'nom_societe': soc.get('nom_societe') or soc['id_societe'], 'annee': annee,
            'date_echeance': echeance, 'severite': SEVERITE_2072,
            'message': (f"{p['nature']} des revenus {annee} : dépôt non enregistré, à confirmer "
                        f"(échéance de téléprocédure du {_fr(echeance)} dépassée)"),
            'lien': '/comptabilite/declarations?' + urlencode({'id_societe': soc['id_societe']})})
    return alertes

def alertes_calendrier_societe(conn, id_societe=None):
    """Documentation retirée de la version publique."""
    from db.rattachement_referentiel import rattachements_des_societes
    rattachements = rattachements_des_societes(conn)
    alertes = []
    for soc in _societes_actives(conn):
        ident = soc['id_societe']
        if (id_societe and ident != id_societe) or ident not in rattachements:
            continue
        cle, motif = rattachements[ident]
        if cle or motif == 'aucun':
            continue
        if motif == 'a_renseigner':
            message = TEXTE_ALERTE_A_RENSEIGNER
        else:
            message = TEXTE_ALERTE_NON_APPLIQUE.format(motif=texte_motif(conn, ident, motif))
        alertes.append({'id_societe': ident, 'nom_societe': soc.get('nom_societe') or ident, 'motif': motif,
                        'severite': SEVERITE_CALENDRIER, 'message': message})
    alertes.sort(key=lambda a: (a['nom_societe'], a['id_societe']))
    return alertes
