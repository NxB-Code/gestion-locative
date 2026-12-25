"""Documentation retirée de la version publique."""
import logging
import math
import re
import sqlite3
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

import openpyxl
from database import get_db
from helpers import _normaliser_montant_saisi, montant_fr
from services.depot_garantie import calculer_depot
from validators import _nettoyer_texte, valider_duree_bail, identifiant_valide, lire_identifiant_societe
from db.loyers import recaler_chaine_locataire
from db import registre_cpt
from db.declencheurs_connus import message_declencheur
from services.refus_metier import RefusMetier, message_pour_utilisateur

from db.choix_formulaire import (    # noqa: E402
    valeurs, TYPES_CHARGES_CHOIX, INDICES_TYPE_COMMERCIAL_CHOIX, USAGES_BIEN_CHOIX,
    FORMES_JURIDIQUES, REGIMES_FISCAUX, TYPES_LOT, REGIMES_LOCATION, STATUTS_BIEN, CLASSES_DPE, INDICES_REVISION,
    STATUTS_LOCATAIRE, STATUT_PREAVIS, MSG_PREAVIS_REFUSE, PERIODICITES_REVISION, PERIODICITES_QUITTANCE, TYPES_GARANT,
)

from db.deduction_loi import (    # noqa: E402
    est_mobilite, indice_revision_deduit, regles_creation_locataire, usage_bien_deduit, clause_precaire_incomplete,
    regime_loi_1989,
)
from db.biens_immeubles import refus_changement_societe    # noqa: E402  (IR-4 : gardes G7 et G8, comme la fiche du bien)

MONTANT_MAX_EUROS = Decimal(10_000_000_000)
ENTIER_MAX = 9223372036854775807

MOTIF_FLUX = ("La feuille T_Flux_Financiers (paiements) n'est plus importée : aucun paiement n'a été écrit. "
              "Pour saisir un paiement : menu « Loyers & paiements » (écran /flux), bouton « Enregistrer un paiement ».")
FEUILLES_CONNUES_SANS_IMPORT = ('AIDE',)

CONTACTS_SORTI = ('email_contact', 'telephone', 'notes')
MSG_SORTI = ("Ce locataire est sorti. Seuls les champs de contact (email, téléphone, notes) peuvent être modifiés. "
             "Champs bloqués : ")
MSG_G1 = ("Ce locataire a déjà des loyers enregistrés sur le bien {bien}. "
          "Changer de bien déplacerait ces loyers, y compris ceux des années déjà déclarées. "
          "Pour un déménagement : enregistrez sa sortie, puis créez une nouvelle fiche sur le nouveau bien.")
MSG_SOCIETE_LOCATAIRES = ("Impossible de changer la société : ce bien a des locataires actifs. "
                          "Enregistrez d'abord la sortie du ou des locataire(s).")
MSG_SOCIETE_HISTORIQUE = ("Impossible de changer la société : ce bien a un historique de flux financiers. "
                          "Pour changer de société, archivez ce bien puis créez-en un nouveau "
                          "dans la société cible.")
MSG_BIEN_ARCHIVE = "bien archivé : restaurez-le d'abord (menu « Archives »)"
MSG_SOCIETE_ARCHIVEE = "société archivée : restaurez-la d'abord (menu « Archives »)"

MSG_BASE_ILLISIBLE = "valeur en base illisible : corrigez-la depuis la fiche du locataire"
_RE_EMAIL = re.compile(r'[^@\s]+@[^@\s]+\.[^@\s]+')
_RE_DATE = re.compile(r'(\d{4})-(\d{2})-(\d{2})')
_RE_NOMBRE = re.compile(r'[+-]?(\d+(\.\d*)?|\.\d+)')
_RE_ENTIER = re.compile(r'[+-]?\d+')

class ValeurRefusee(RefusMetier):
    """Documentation retirée de la version publique."""

class RefusLigne(RefusMetier):
    """Documentation retirée de la version publique."""

def _vide(valeur):
    """Documentation retirée de la version publique."""
    return valeur is None or (isinstance(valeur, str) and valeur.strip() == '')

def _texte_nombre(texte):
    """Documentation retirée de la version publique."""
    texte = ''.join(texte.split())
    if texte.startswith('€'):
        texte = texte[1:]
    if texte.endswith('€'):
        texte = texte[:-1]
    return _normaliser_montant_saisi(texte)

def convertir_montant(valeur):
    """Documentation retirée de la version publique."""
    if isinstance(valeur, bool):
        raise ValeurRefusee("montant illisible (attendu : un nombre en euros, avec virgule ou point, ex. 950,00)")
    if isinstance(valeur, (int, float)):
        texte = str(valeur)
    elif isinstance(valeur, str):
        texte = _texte_nombre(valeur)
        if not _RE_NOMBRE.fullmatch(texte):
            raise ValeurRefusee("montant illisible (attendu : un nombre en euros, avec virgule ou point, ex. 950,00)")
    else:
        raise ValeurRefusee("montant illisible (attendu : un nombre en euros, avec virgule ou point, ex. 950,00)")
    montant = Decimal(texte)
    if not montant.is_finite():
        raise ValeurRefusee("montant illisible (nombre infini ou non numérique)")
    if montant < 0:
        raise ValeurRefusee("montant négatif refusé (un montant doit être positif ou nul)")
    if montant > MONTANT_MAX_EUROS:
        raise ValeurRefusee("montant trop grand (10 000 000 000 € au plus)")
    return int(montant.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP) * 100)

def convertir_entier(valeur):
    """Documentation retirée de la version publique."""
    message = "nombre entier attendu (ex. 1995)"
    if isinstance(valeur, bool):
        raise ValeurRefusee(message)
    if isinstance(valeur, int):
        nombre = valeur
    elif isinstance(valeur, float):
        if not math.isfinite(valeur) or not valeur.is_integer():
            raise ValeurRefusee(message)
        nombre = int(valeur)
    elif isinstance(valeur, str):
        texte = valeur.strip()
        if not _RE_ENTIER.fullmatch(texte) or len(texte.lstrip('+-')) > 19:
            raise ValeurRefusee(message)
        nombre = int(texte)
    else:
        raise ValeurRefusee(message)
    if nombre < 0:
        raise ValeurRefusee("nombre positif ou nul attendu")
    if nombre > ENTIER_MAX:
        raise ValeurRefusee("nombre trop grand")
    return nombre

def convertir_reel(valeur, positif=False):
    """Documentation retirée de la version publique."""
    message = "nombre attendu (ex. 65,5)"
    if isinstance(valeur, bool):
        raise ValeurRefusee(message)
    if isinstance(valeur, (int, float)):
        try:
            nombre = float(valeur)
        except OverflowError:
            raise ValeurRefusee(message) from None
    elif isinstance(valeur, str):
        texte = _texte_nombre(valeur)
        if not _RE_NOMBRE.fullmatch(texte):
            raise ValeurRefusee(message)
        nombre = float(texte)
    else:
        raise ValeurRefusee(message)
    if not math.isfinite(nombre):
        raise ValeurRefusee(message)
    if positif and nombre < 0:
        raise ValeurRefusee("nombre positif ou nul attendu")
    return nombre

def convertir_date(valeur):
    """Documentation retirée de la version publique."""
    message = "date attendue au format AAAA-MM-JJ (ex. 2024-01-15)"
    if isinstance(valeur, datetime):
        return valeur.strftime('%Y-%m-%d')
    if isinstance(valeur, date):
        return valeur.isoformat()
    if isinstance(valeur, str):
        trouve = _RE_DATE.fullmatch(valeur.strip())
        if trouve:
            try:
                date(int(trouve.group(1)), int(trouve.group(2)), int(trouve.group(3)))
            except ValueError:
                raise ValeurRefusee("date qui n'existe pas au calendrier (attendu : AAAA-MM-JJ)") from None
            return valeur.strip()
    raise ValeurRefusee(message)

def convertir_booleen(valeur):
    """Documentation retirée de la version publique."""
    message = "valeur attendue : 1, 0, Oui ou Non"
    if isinstance(valeur, bool):
        return int(valeur)
    if isinstance(valeur, (int, float)):
        if valeur == 1:
            return 1
        if valeur == 0:
            return 0
        raise ValeurRefusee(message)
    if isinstance(valeur, str):
        texte = valeur.strip().lower()
        if texte in ('1', 'oui', 'vrai', 'true'):
            return 1
        if texte in ('0', 'non', 'faux', 'false'):
            return 0
    raise ValeurRefusee(message)

def convertir_texte(valeur):
    """Documentation retirée de la version publique."""
    if isinstance(valeur, float):
        if not math.isfinite(valeur):
            raise ValeurRefusee("valeur numérique illisible")
        if valeur.is_integer():
            return str(int(valeur))
    if isinstance(valeur, datetime):
        return valeur.strftime('%Y-%m-%d')
    if isinstance(valeur, date):
        return valeur.isoformat()
    return str(valeur).strip()

def _convertir(col, valeur):
    """Documentation retirée de la version publique."""
    genre = col['type']
    if genre == 'montant':
        return convertir_montant(valeur)
    if genre == 'entier':
        return convertir_entier(valeur)
    if genre == 'reel':
        return convertir_reel(valeur, positif=col.get('positif', False))
    if genre == 'date':
        return convertir_date(valeur)
    if genre == 'bool':
        return convertir_booleen(valeur)
    texte = convertir_texte(valeur)
    if col.get('identifiant'):
        return lire_identifiant_societe(col['sql'], texte)[0]
    maxi = col.get('max')
    if maxi and len(texte) > maxi:
        raise ValeurRefusee(f"texte trop long ({len(texte)} caractères, {maxi} au plus)")
    if col.get('nettoyer'):
        texte, _ = _nettoyer_texte(texte, max_longueur=maxi or 200)
        if not texte:
            raise ValeurRefusee("texte vide après nettoyage")
    return texte

def _message_liste(col, valeur):
    """Documentation retirée de la version publique."""
    if col.get('identifiant'):
        return lire_identifiant_societe(col['sql'], valeur)[1]
    valeurs = col.get('valeurs')
    if valeurs is STATUTS_LOCATAIRE and valeur == STATUT_PREAVIS:
        return MSG_PREAVIS_REFUSE
    if valeurs and valeur not in valeurs:
        return "valeur non proposée par l'écran (attendu : " + ', '.join(valeurs) + ")"
    return None

def _c(sql, genre, **options):
    return {'sql': sql, 'type': genre, **options}

_COLONNES_SOCIETES = {
    'Nom_Societe':        _c('nom_societe', 'texte'),
    'Forme_Juridique':    _c('forme_juridique', 'texte', valeurs=FORMES_JURIDIQUES),
    'SIREN':              _c('siren', 'texte', identifiant=True),
    'SIRET':              _c('siret', 'texte', identifiant=True),
    'Adresse_Siege':      _c('adresse_siege', 'texte'),
    'RCS':                _c('rcs', 'texte'),
    'Capital_Social':     _c('capital_social', 'montant'),
    'Num_TVA':            _c('num_tva', 'texte', identifiant=True),
    'Numéro de TVA':      _c('num_tva', 'texte', identifiant=True),
    'Email_Gestion':      _c('email_gestion', 'texte'),
    'Representant_Legal': _c('representant_legal', 'texte'),
    'Regime_Fiscal':      _c('regime_fiscal', 'texte', valeurs=REGIMES_FISCAUX),
}

_COLONNES_BIENS = {
    'ID_Societe':         _c('id_societe', 'texte'),
    'Adresse_Complete':   _c('adresse_complete', 'texte', max=500, nettoyer=True),
    'Type_Lot':           _c('type_lot', 'texte', valeurs=TYPES_LOT),
    'Regime_Location':    _c('regime_location', 'texte', valeurs=REGIMES_LOCATION),
    'Surface_m2':         _c('surface_m2', 'reel', positif=True),
    'Loyer_HC_Base':      _c('loyer_hc_base', 'montant'),
    'Charges_Base':       _c('charges_base', 'montant'),
    'Annee_Construction': _c('annee_construction', 'entier'),
    'DPE_Classe':         _c('dpe_classe', 'texte', valeurs=CLASSES_DPE),
    'Nb_Pieces':          _c('nb_pieces', 'entier'),
    'Statut_Bien':        _c('statut_bien', 'texte', valeurs=STATUTS_BIEN),
    'Indice_Revision':    _c('indice_revision', 'texte', valeurs=INDICES_REVISION),
    'Usage_Bien':         _c('usage_bien', 'texte', valeurs=valeurs(USAGES_BIEN_CHOIX)),
}

_COLONNES_LOCATAIRES = {
    'ID_Bien_Affecte':         _c('id_bien_affecte', 'texte'),
    'Identite_Complete':       _c('identite_complete', 'texte', max=200, nettoyer=True),
    'Email_Contact':           _c('email_contact', 'texte'),
    'Telephone':               _c('telephone', 'texte'),
    'Date_Entree_Bail':        _c('date_entree_bail', 'date'),
    'Date_Expiration_Bail':    _c('date_expiration_bail', 'date'),
    'Trimestre_IRL_Reference': _c('trimestre_irl_ref', 'texte'),
    'Loyer_HC_Bail':           _c('loyer_hc_bail', 'montant'),
    'Charges_Bail':            _c('charges_bail', 'montant'),
    'Depot_Garantie':          _c('depot_garantie', 'montant'),
    'Nb_Mois_DG':              _c('nb_mois_dg', 'reel', positif=True),
    'Loyer_HC_Indexe':         _c('loyer_hc_indexe', 'montant'),
    'Variation_Pct':           _c('variation_pct', 'reel'),
    'Consentement_Email':      _c('consentement_email', 'bool'),
    'Statut_Locataire':        _c('statut_locataire', 'texte', valeurs=STATUTS_LOCATAIRE),
    'Notes':                   _c('notes', 'texte'),
    'Periodicite_Revision':    _c('periodicite_revision', 'texte', valeurs=PERIODICITES_REVISION),
    'Periodicite_Quittance':   _c('periodicite_quittance', 'texte', valeurs=PERIODICITES_QUITTANCE),
    'Garant_Nom':              _c('garant_nom', 'texte'),
    'Garant_Email':            _c('garant_email', 'texte'),
    'Garant_Telephone':        _c('garant_telephone', 'texte'),
    'Garant_Adresse':          _c('garant_adresse', 'texte'),
    'Garant_Type':             _c('garant_type', 'texte', valeurs=TYPES_GARANT),

    'Type_Charges':            _c('type_charges', 'texte', valeurs=valeurs(TYPES_CHARGES_CHOIX)),
    'Indice_Type_Commercial':  _c('indice_type_commercial', 'texte', valeurs=valeurs(INDICES_TYPE_COMMERCIAL_CHOIX)),
    'Desactiver_Alerte_Email': _c('desactiver_alerte_email', 'bool'),
}

_LIBELLE_CALCULEE = "colonne calculée par le logiciel, jamais lue du fichier, ignorée"

def _entetes_sql(colonnes):
    """Documentation retirée de la version publique."""
    resultat = {}
    for entete, col in colonnes.items():
        resultat.setdefault(col['sql'], entete)
    return resultat

def _existe(conn, table, colonne, valeur):
    return conn.execute(f"SELECT 1 FROM {table} WHERE {colonne} = ? LIMIT 1", (valeur,)).fetchone() is not None

_REMPLACEMENTS = []

def _controles_societe(ctx):
    items = []
    if ctx['creation'] and not identifiant_valide(ctx['cle']):

        items.append((ctx['cle_xl'], ctx['cle'],
                      "l'identifiant de la société ne doit contenir que lettres, chiffres, tirets et underscores"))
    if ctx['creation'] and 'nom_societe' not in ctx['valeurs']:
        items.append((ctx['entete']('nom_societe'), '', "obligatoire pour créer une société"))
    if ctx['creation'] and 'regime_fiscal' not in ctx['valeurs']:

        items.append((ctx['entete']('regime_fiscal'), '', "obligatoire pour créer une société (attendu : "
                      + ', '.join(REGIMES_FISCAUX) + ")"))
    return items

def _archive(valeur):
    """Documentation retirée de la version publique."""
    return valeur not in (0, None)

def _controles_bien(ctx):
    conn, v, existant, changes, items = ctx['conn'], ctx['valeurs'], ctx['existant'], ctx['changes'], []
    creation = ctx['creation']
    if not creation and 'id_societe' in v and v['id_societe'] != (existant['id_societe'] or ''):

        actifs = conn.execute(
            "SELECT COUNT(*) AS cnt FROM locataires WHERE id_bien_affecte=? AND statut_locataire='Actif' "
            "AND (archive=0 OR archive IS NULL)", (ctx['cle'],)).fetchone()
        if actifs and actifs['cnt'] > 0:
            return [('', '', MSG_SOCIETE_LOCATAIRES)]
        historique = conn.execute(
            "SELECT COUNT(*) AS cnt FROM flux_financiers ff JOIN locataires l ON ff.id_locataire = l.id_locataire "
            "WHERE l.id_bien_affecte=?", (ctx['cle'],)).fetchone()
        if historique and historique['cnt'] > 0:
            return [('', '', MSG_SOCIETE_HISTORIQUE)]
        refus_rattachement = refus_changement_societe(conn, ctx['cle'])
        if refus_rattachement:
            return [('', '', refus_rattachement)]
    if creation:
        if not identifiant_valide(ctx['cle']):
            items.append((ctx['cle_xl'], ctx['cle'],
                          "l'identifiant du bien ne doit contenir que lettres, chiffres, tirets et underscores"))
        if 'id_societe' not in v:
            items.append((ctx['entete']('id_societe'), '', "la société est obligatoire pour créer un bien"))
        if 'adresse_complete' not in v:
            items.append((ctx['entete']('adresse_complete'), '', "l'adresse est obligatoire pour créer un bien"))

        for colonne, liste in (('type_lot', TYPES_LOT), ('regime_location', REGIMES_LOCATION), ('statut_bien', STATUTS_BIEN)):
            if colonne not in v:
                items.append((ctx['entete'](colonne), '',
                              "obligatoire pour créer un bien (attendu : " + ', '.join(liste) + ")"))
        if not items:

            v.setdefault('indice_revision', indice_revision_deduit(v.get('regime_location'), v.get('type_lot')))
            if not v.get('usage_bien'):
                v['usage_bien'] = usage_bien_deduit(v.get('regime_location'), v.get('type_lot'))
                if not v['usage_bien']:
                    items.append((ctx['entete']('usage_bien'), '', "obligatoire pour créer un bien quand la loi ne le déduit "
                                  "pas (attendu : " + ', '.join(valeurs(USAGES_BIEN_CHOIX)) + ")"))
    if 'id_societe' in v:
        societe = conn.execute("SELECT archive FROM societes WHERE id_societe = ?", (v['id_societe'],)).fetchone()
        if societe is None:
            items.append((ctx['entete']('id_societe'), v['id_societe'],
                          "société inconnue (ni en base, ni dans la feuille T_Societes)"))
        elif (creation or 'id_societe' in changes) and _archive(societe['archive']):

            items.append((ctx['entete']('id_societe'), v['id_societe'], MSG_SOCIETE_ARCHIVEE))
    return items

def _nombre_texte(nombre):
    """Documentation retirée de la version publique."""
    nombre = float(nombre)
    return str(int(nombre)) if nombre.is_integer() else str(nombre).replace('.', ',')

def _nombre_lisible(valeur):
    """Documentation retirée de la version publique."""
    try:
        nombre = Decimal(str(valeur).replace(',', '.'))
    except ArithmeticError:
        return False
    return nombre.is_finite() and nombre >= 0

def _montant_affiche(centimes):
    """Documentation retirée de la version publique."""
    try:
        return montant_fr(int(centimes))
    except (TypeError, ValueError, ArithmeticError):
        return str(centimes)

def _controles_locataire(ctx):
    conn, v, existant, changes = ctx['conn'], ctx['valeurs'], ctx['existant'], ctx['changes']
    creation, entete, items = ctx['creation'], ctx['entete'], []

    def effectif(colonne):
        if colonne in v:
            return v[colonne]
        return existant[colonne] if existant is not None else None

    if not creation and (existant['statut_locataire'] or '') == 'Sorti':
        bloquees = sorted(changes[colonne][0] for colonne in changes if colonne not in CONTACTS_SORTI)
        if bloquees:
            return [('', '', MSG_SORTI + ', '.join(bloquees))]

    if not creation and 'id_bien_affecte' in changes:
        stocke = (existant['id_bien_affecte'] or '').strip()
        poste = v['id_bien_affecte'].strip()
        if poste != stocke and stocke:
            ancien = conn.execute("SELECT adresse_complete FROM biens WHERE id_bien = ?", (stocke,)).fetchone()
            if ancien is not None and conn.execute(
                    "SELECT 1 AS n FROM flux_financiers WHERE id_locataire = ? AND COALESCE(archive, 0) = 0 LIMIT 1",
                    (ctx['cle'],)).fetchone():
                designation = f"{stocke} — {ancien['adresse_complete']}" if ancien['adresse_complete'] else stocke
                return [('', '', MSG_G1.format(bien=designation))]

    if creation:
        if not identifiant_valide(ctx['cle']):
            items.append((ctx['cle_xl'], ctx['cle'],
                          "l'identifiant ne doit contenir que lettres, chiffres, tirets et underscores"))
        if 'identite_complete' not in v:
            items.append((entete('identite_complete'), '', "l'identité du locataire est obligatoire"))
        if 'id_bien_affecte' not in v:
            items.append((entete('id_bien_affecte'), '', "le bien affecté est obligatoire"))
    bien = effectif('id_bien_affecte')
    ligne_bien = (conn.execute("SELECT regime_location, type_lot, archive, indice_revision FROM biens WHERE id_bien = ?", (bien,)).fetchone()
                  if bien else None)
    if 'id_bien_affecte' in v:
        if ligne_bien is None:
            items.append((entete('id_bien_affecte'), v['id_bien_affecte'],
                          "bien inconnu (ni en base, ni dans la feuille T_Biens)"))
        elif (creation or 'id_bien_affecte' in changes) and _archive(ligne_bien['archive']):

            items.append((entete('id_bien_affecte'), v['id_bien_affecte'], MSG_BIEN_ARCHIVE))
    if creation and ligne_bien is not None:

        deduits, obligatoires, imposes, _refus = regles_creation_locataire(
            ligne_bien['regime_location'], v.get('garant_nom'), ligne_bien['type_lot'], ligne_bien['indice_revision'])
        for colonne, valeur in deduits.items():
            v.setdefault(colonne, valeur)
        for colonne in obligatoires:
            if v.get(colonne) not in (None, ''):
                continue
            items.append((entete(colonne), '', "obligatoire pour créer un locataire de ce bien"))
        for message in clause_precaire_incomplete(ligne_bien['regime_location'], v.get('periodicite_revision'),
                                                  v.get('indice_type_commercial'), ligne_bien['indice_revision']):
            items.append((entete('indice_type_commercial' if message.startswith("« Type d'indice") else 'periodicite_revision'), '', message))
        for colonne, message in _refus.items():
            if v.get(colonne) not in (None, '', imposes[colonne]):
                items.append((entete(colonne), v[colonne], message))
        for colonne, valeur in imposes.items():
            if v.get(colonne) not in (None, '', valeur):
                _REMPLACEMENTS.append((ctx['cle'], f"{entete(colonne)} « {v[colonne]} » remplacée par « {valeur} » "
                                       f"(la loi l'impose pour ce bien : art. 25-16 et 25-18 en bail mobilité, "
                                       f"champ sans objet en habitation)"))
        v.update(imposes)
        if est_mobilite(ligne_bien['regime_location']):
            v['renouvellement_tacite'] = 0
            v.setdefault('nb_mois_dg', 0.0)
    if 'email_contact' in v and not _RE_EMAIL.fullmatch(v['email_contact']):
        items.append((entete('email_contact'), v['email_contact'], "format d'email invalide"))
    if 'date_entree_bail' in v or 'date_expiration_bail' in v:
        entree, expiration = effectif('date_entree_bail'), effectif('date_expiration_bail')
        if (entree and expiration and _RE_DATE.fullmatch(str(entree)) and _RE_DATE.fullmatch(str(expiration))
                and str(expiration) <= str(entree)):
            colonne = 'date_expiration_bail' if 'date_expiration_bail' in v else 'date_entree_bail'
            items.append((entete(colonne), ctx['brut'](colonne),
                          "la date d'expiration du bail doit être postérieure à la date d'entrée"))

    if creation or any(c in changes for c in ('date_entree_bail', 'date_expiration_bail', 'id_bien_affecte')):
        regime_duree = regime_loi_1989(ligne_bien['regime_location'], ligne_bien['type_lot']) if ligne_bien is not None else None
        dates, date_illisible = [], False
        for colonne in ('date_entree_bail', 'date_expiration_bail'):
            valeur = effectif(colonne) or ''
            if colonne not in v and valeur != '':
                try:
                    date.fromisoformat(str(valeur))
                except ValueError:
                    items.append((entete(colonne), '', MSG_BASE_ILLISIBLE))
                    date_illisible = True
            dates.append(str(valeur))
        if not date_illisible:
            for message in valider_duree_bail(dates[0], dates[1], regime_duree):
                items.append((entete('date_expiration_bail'), ctx['brut']('date_expiration_bail'), message))

    redefini = creation or 'nb_mois_dg' in changes or 'depot_garantie' in changes
    if redefini or 'id_bien_affecte' in changes:
        mois = v['nb_mois_dg'] if 'nb_mois_dg' in v else (None if creation else existant['nb_mois_dg'])
        if redefini or (mois is not None and str(mois).strip() != ''):
            loyer = v['loyer_hc_bail'] if 'loyer_hc_bail' in v else ((existant['loyer_hc_bail'] or 0) if existant else 0)
            regime_depot = (regime_loi_1989(ligne_bien['regime_location'] or 'Vide', ligne_bien['type_lot'])
                            if ligne_bien is not None else 'Vide')
            mois_en_base = 'nb_mois_dg' not in v and mois is not None and str(mois).strip() != ''
            try:
                if mois_en_base and not _nombre_lisible(mois):
                    raise ArithmeticError('nombre de mois en base illisible')
                nombre, calcule = calculer_depot(mois, loyer, regime_depot)
            except ValueError as erreur:
                items.append((entete('nb_mois_dg'), ctx['brut']('nb_mois_dg'), message_pour_utilisateur(erreur)))
            except (ArithmeticError, TypeError) as erreur:

                colonne = 'nb_mois_dg' if mois_en_base and not _nombre_lisible(mois) else 'loyer_hc_bail'
                items.append((entete(colonne), '', MSG_BASE_ILLISIBLE))
            else:
                if redefini:
                    lu = v.get('depot_garantie')
                    if lu is not None and lu != calcule:
                        items.append((entete('depot_garantie'), ctx['brut']('depot_garantie'),
                                      f"le logiciel calcule le dépôt : {_nombre_texte(nombre)} mois × loyer "
                                      f"{_montant_affiche(loyer)} = {montant_fr(calcule)} (montant lu : {montant_fr(lu)})"))
                    else:
                        v['depot_garantie'] = calcule
    return items

_FEUILLES = (
    {'nom': 'T_Societes', 'rubrique': 'societes', 'table': 'societes', 'cle_xl': 'ID_Societe', 'cle_sql': 'id_societe',
     'colonnes': _COLONNES_SOCIETES, 'ignorees_connues': {}, 'controles': _controles_societe},
    {'nom': 'T_Biens', 'rubrique': 'biens', 'table': 'biens', 'cle_xl': 'ID_Bien', 'cle_sql': 'id_bien',
     'colonnes': _COLONNES_BIENS,
     'ignorees_connues': {'Nom_Bien': "le logiciel n'a pas de champ « nom » pour un bien, colonne ignorée"},
     'controles': _controles_bien},
    {'nom': 'T_Locataires', 'rubrique': 'locataires', 'table': 'locataires', 'cle_xl': 'ID_Locataire',
     'cle_sql': 'id_locataire', 'colonnes': _COLONNES_LOCATAIRES,
     'ignorees_connues': {'Solde_Report': _LIBELLE_CALCULEE}, 'controles': _controles_locataire},
)
for _spec in _FEUILLES:
    _spec['entetes_sql'] = _entetes_sql(_spec['colonnes'])

    _spec['par_sql'] = {_col['sql']: (_entete, _col) for _entete, _col in reversed(list(_spec['colonnes'].items()))}

def _cle_deja_presente(conn, table, colonne_id, valeur_id):
    """Documentation retirée de la version publique."""
    row = conn.execute(
        f"SELECT 1 FROM {table} WHERE {colonne_id} = ? LIMIT 1", (valeur_id,)
    ).fetchone()
    return row is not None

def _afficher_brut(brut):
    if isinstance(brut, datetime):
        texte = brut.strftime('%Y-%m-%d')
    elif isinstance(brut, date):
        texte = brut.isoformat()
    else:
        texte = str(brut)
    return texte if len(texte) <= 60 else texte[:57] + '...'

def _afficher_valeur(col, valeur):
    if valeur is None or valeur == '':
        return '(vide)'
    genre = col['type']
    if genre == 'montant':
        try:
            return montant_fr(int(valeur))
        except (TypeError, ValueError, ArithmeticError):
            return str(valeur)
    if genre == 'bool':
        return 'Oui' if valeur in (1, '1', True) else 'Non'
    if genre in ('reel', 'entier'):
        try:
            nombre = float(valeur)
        except (TypeError, ValueError):
            return str(valeur)
        return (str(int(nombre)) if nombre.is_integer() else str(nombre).replace('.', ','))
    texte = str(valeur)
    return texte if len(texte) <= 60 else texte[:57] + '...'

def _egal(col, avant, apres):
    """Documentation retirée de la version publique."""
    if avant is None:
        return False
    if col['type'] in ('montant', 'entier', 'reel', 'bool'):
        try:
            return float(avant) == float(apres)
        except (TypeError, ValueError):
            return False
    return str(avant) == str(apres)

def _motif_base(erreur, spec, conn=None):
    """Documentation retirée de la version publique."""
    message = str(erreur)
    bas = message.lower()
    colonne = ''
    for entete, col in spec['colonnes'].items():
        if col['sql'] in message:
            colonne = entete
            break
    if 'foreign key' in bas:
        raison = "référence inconnue (société ou bien non trouvé)"
    elif 'not null' in bas:
        raison = "valeur obligatoire manquante"
    elif 'unique' in bas:
        raison = "identifiant déjà utilisé"
    elif 'check constraint' in bas:
        raison = "valeur refusée par une règle de la base"
    else:
        declencheur = message_declencheur(conn, erreur) if conn is not None else None
        if declencheur is not None:
            raison = "refusé par la base de données : " + declencheur
        else:
            logging.warning("Refus de la base non montré dans le rapport d'import : %s", erreur, exc_info=erreur)
            raison = "refusé par la base de données ; le détail est dans le journal"
    return (colonne, '', raison)

def _phrase_refus(spec, numero, cle, items):
    """Documentation retirée de la version publique."""
    morceaux = []
    for entete, brut, raison in items:
        sujet = entete or ''
        if brut not in ('', None):
            sujet = f"{sujet} « {_afficher_brut(brut)} »" if sujet else f"« {_afficher_brut(brut)} »"
        morceaux.append(f"{sujet} : {raison}" if sujet else raison)
    return f"{spec['nom']}, ligne {numero} ({cle}) — " + ' ; '.join(morceaux)

def _traiter_ligne(conn, spec, numero, ligne, colonnes_presentes, idx_cle, mode):
    """Documentation retirée de la version publique."""
    cle_xl = spec['cle_xl']
    brute = ligne[idx_cle] if idx_cle < len(ligne) else None
    if _vide(brute):
        return 'refusee', (f"{spec['nom']}, ligne {numero} — identifiant {cle_xl} absent : "
                           "la ligne contient d'autres cellules, elle n'est pas importée"), ''
    try:
        cle = convertir_texte(brute)
    except ValeurRefusee as erreur:
        return 'refusee', _phrase_refus(spec, numero, _afficher_brut(brute), [(cle_xl, brute, message_pour_utilisateur(erreur))]), ''
    table, cle_sql = spec['table'], spec['cle_sql']

    existant = None
    if mode == 'insert':
        if _cle_deja_presente(conn, table, cle_sql, cle):
            return 'deja', f"{spec['nom']}, ligne {numero} ({cle}) : déjà présente, ignorée", ''
    else:
        existant = conn.execute(f"SELECT * FROM {table} WHERE {cle_sql} = ?", (cle,)).fetchone()

    valeurs, bruts, items = {}, {}, []
    for idx, entete, col in colonnes_presentes:
        cellule = ligne[idx] if idx < len(ligne) else None
        if _vide(cellule):
            continue
        bruts[col['sql']] = cellule
        try:
            valeurs[col['sql']] = _convertir(col, cellule)
        except ValeurRefusee as erreur:
            items.append((entete, cellule, message_pour_utilisateur(erreur)))
            continue

        if (col.get('identifiant') and existant is not None and _message_liste(col, valeurs[col['sql']])
                and convertir_texte(cellule) == str(existant[col['sql']] or '')):
            valeurs[col['sql']] = existant[col['sql']]
    if items:
        return 'refusee', _phrase_refus(spec, numero, cle, items), ''

    creation = existant is None
    par_sql = {**spec['par_sql'], **{col['sql']: (entete, col) for _, entete, col in colonnes_presentes}}

    changes = {} if creation else _changements(par_sql, valeurs, existant)
    for _, entete, col in colonnes_presentes:
        sql_col = col['sql']
        if sql_col in valeurs and (creation or sql_col in changes):
            message = _message_liste(col, valeurs[sql_col])
            if message:
                items.append((entete, bruts[sql_col], message))

    ctx = {
        'conn': conn, 'creation': creation, 'cle': cle, 'cle_xl': cle_xl, 'valeurs': valeurs,
        'existant': existant, 'changes': changes,
        'entete': lambda colonne: spec['entetes_sql'].get(colonne, colonne),
        'brut': lambda colonne: bruts.get(colonne, ''),
    }
    items += spec['controles'](ctx)
    if items:
        return 'refusee', _phrase_refus(spec, numero, cle, items), ''

    changements = [] if creation else list(_changements(par_sql, valeurs, existant).values())
    if not creation and not changements:
        return 'inchangee', '', ''

    conn.execute("SAVEPOINT ligne_import")
    try:
        if creation:
            colonnes = [cle_sql] + list(valeurs)
            conn.execute(
                f"INSERT INTO {table} ({', '.join(colonnes)}) VALUES ({', '.join('?' for _ in colonnes)})",
                [cle] + list(valeurs.values()))
            statut, texte = 'creee', ''
        else:
            conn.execute(
                f"UPDATE {table} SET {', '.join(col['sql'] + ' = ?' for _, col, _, _ in changements)} "
                f"WHERE {cle_sql} = ?",
                [apres for _, _, _, apres in changements] + [cle])
            statut = 'modifiee'
            texte = (f"{spec['nom']}, ligne {numero} ({cle}) : "
                     + ' ; '.join(f"{entete} {_afficher_valeur(col, avant)} → {_afficher_valeur(col, apres)}"
                                  for entete, col, avant, apres in changements))

        if spec['rubrique'] == 'societes' and (
                creation or {'regime_fiscal', 'forme_juridique'} & {col['sql'] for _, col, _, _ in changements}):
            _ouvrir_comptabilite_societe(conn, cle)
        recalage = ''

        if spec['rubrique'] == 'locataires' and not (existant is not None and (existant['statut_locataire'] or '') == 'Sorti'):

            try:
                reecrits = recaler_chaine_locataire(cle, conn, cause="import Excel")
            except sqlite3.Error:
                raise
            except Exception as erreur:
                logging.error("Recalage de la chaîne du locataire %s impossible après l'import Excel", cle, exc_info=True)
                raise RefusLigne("recalage de la chaîne du locataire impossible ; le détail est dans le journal") from erreur
            if reecrits > 0:
                recalage = (f"{spec['nom']}, ligne {numero} ({cle}) : "
                            f"chaîne de loyers recalée : {reecrits} mois réécrits")
        _journaliser(conn, spec, creation, cle, valeurs, existant, changements)
        conn.execute("RELEASE SAVEPOINT ligne_import")
        return statut, texte, recalage
    except (sqlite3.Error, RefusLigne) as erreur:
        conn.execute("ROLLBACK TO SAVEPOINT ligne_import")
        conn.execute("RELEASE SAVEPOINT ligne_import")
        if isinstance(erreur, RefusLigne):
            motif = ('', '', message_pour_utilisateur(erreur))
        else:
            motif = _motif_base(erreur, spec, conn)
        return 'refusee', _phrase_refus(spec, numero, cle, [motif]), ''

def _ouvrir_comptabilite_societe(conn, id_societe):
    """Documentation retirée de la version publique."""
    try:
        ligne = conn.execute("SELECT regime_fiscal, forme_juridique FROM societes WHERE id_societe = ?",
                             (id_societe,)).fetchone()
        registre_cpt.aligner_entite(conn, id_societe, ligne[0] or '', ligne[1] or '')
    except Exception as erreur:
        logging.error("Ouverture de la comptabilité de la société %s après l'import Excel : échec", id_societe,
                      exc_info=True)
        raise RefusLigne(registre_cpt.MESSAGE_OUVERTURE_COMPTABILITE_ECHOUEE) from erreur

def _changements(par_sql, valeurs, existant):
    """Documentation retirée de la version publique."""
    resultat = {}
    for colonne, apres in valeurs.items():
        entete, col = par_sql[colonne]
        if not _egal(col, existant[colonne], apres):
            resultat[colonne] = (entete, col, existant[colonne], apres)
    return resultat

_JOURNAL = {
    'societes': ('societe', 'nom_societe', "Société « {nom} » créée (import Excel)", "Société modifiée (import Excel)"),
    'biens': ('bien', 'adresse_complete', "Bien « {nom} » créé (import Excel)", "Bien modifié (import Excel)"),
    'locataires': ('locataire', 'identite_complete', "Locataire « {nom} » créé (import Excel)",
                   "Locataire modifié (import Excel)"),
}

def _journaliser(conn, spec, creation, cle, valeurs, existant, changements):
    """Documentation retirée de la version publique."""
    entite, colonne_nom, creee, modifiee = _JOURNAL[spec['rubrique']]
    if creation:
        description = creee.format(nom=valeurs.get(colonne_nom) or cle)
        avant = apres = ''
    else:
        description = modifiee
        avant = ', '.join(f"{col['sql']}={ancienne}" for _, col, ancienne, _ in changements)
        apres = ', '.join(f"{col['sql']}={nouvelle}" for _, col, _, nouvelle in changements)
    conn.execute(
        "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres, "
        "ip_source, est_automatique, id_societe) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ('creation' if creation else 'modification', entite, cle, description, avant[:5000], apres[:5000], '', 0, None))

def _importer_feuille(conn, ws, spec, mode, resultat):
    rubrique = spec['rubrique']
    entetes_lus = next(ws.iter_rows(min_row=2, max_row=2, values_only=True), ())
    idx_cle = None
    colonnes_presentes, ignorees, sql_vues = [], [], set()
    for idx, entete in enumerate(entetes_lus):
        if _vide(entete):
            continue
        nom = str(entete).strip()
        if nom == spec['cle_xl']:
            if idx_cle is None:
                idx_cle = idx
            else:
                ignorees.append(f"{nom} : colonne en double, ignorée")
        elif nom in spec['colonnes']:
            col = spec['colonnes'][nom]
            if col['sql'] in sql_vues:
                ignorees.append(f"{nom} : colonne en double, ignorée")
            else:
                sql_vues.add(col['sql'])
                colonnes_presentes.append((idx, nom, col))
        elif nom in spec['ignorees_connues']:
            ignorees.append(f"{nom} : {spec['ignorees_connues'][nom]}")
        else:
            ignorees.append(f"{nom} : colonne non reconnue, ignorée")
    compteurs = {'a_creer': 0, 'a_modifier': 0, 'inchangees': 0, 'deja_presentes': 0, 'refusees': 0}
    refus, deja, modifs, recalees = [], [], [], []
    if idx_cle is None:
        refus.append(f"{spec['nom']} : colonne {spec['cle_xl']} absente, la feuille n'est pas importée")
    else:
        for numero, ligne in enumerate(ws.iter_rows(min_row=3, values_only=True), start=3):
            if all(_vide(cellule) for cellule in ligne):
                continue
            del _REMPLACEMENTS[:]
            statut, texte, recalage = _traiter_ligne(conn, spec, numero, ligne, colonnes_presentes, idx_cle, mode)
            if statut in ('creee', 'modifiee'):
                for cle_ligne, dit in _REMPLACEMENTS:
                    ignorees.append(f"{spec['nom']}, ligne {numero} ({cle_ligne}) : {dit}")
            if recalage:
                recalees.append(recalage)
            if statut == 'creee':
                compteurs['a_creer'] += 1
            elif statut == 'modifiee':
                compteurs['a_modifier'] += 1
                modifs.append(texte)
            elif statut == 'inchangee':
                compteurs['inchangees'] += 1
            elif statut == 'deja':
                compteurs['deja_presentes'] += 1
                deja.append(texte)
            else:
                compteurs['refusees'] += 1
                refus.append(texte)
    stats = resultat['stats']
    stats[rubrique] = compteurs['a_creer'] + compteurs['a_modifier']
    for cle, valeur in compteurs.items():
        stats[f'{rubrique}_{cle}'] = valeur
    if rubrique == 'locataires':

        stats['locataires_chaines_recalees'] = len(recalees)
    if recalees:
        resultat['chaines_recalees'][rubrique] = recalees
    if refus:
        resultat['erreurs'][rubrique] = refus
    if ignorees:
        resultat['colonnes_ignorees'][rubrique] = ignorees
    if modifs:
        resultat['modifications'][rubrique] = modifs
    if deja:
        resultat['deja_presentes'][rubrique] = deja

def importer_excel(chemin_xlsx, mode='insert', dry_run=False):
    """Documentation retirée de la version publique."""
    if mode not in ('insert', 'update'):
        mode = 'insert'

    wb = openpyxl.load_workbook(chemin_xlsx, data_only=True)
    conn = get_db()
    resultat = {
        'stats': {},
        'erreurs': {},
        'colonnes_ignorees': {},
        'modifications': {},
        'deja_presentes': {},
        'chaines_recalees': {},
        'feuilles_non_importees': {},
        'aucune_feuille_reconnue': False,
        'message_aucune_feuille': '',
        'mode': mode,
        'dry_run': dry_run,
    }
    attendues = [spec['nom'] for spec in _FEUILLES]
    try:
        conn.execute("BEGIN")
        for spec in _FEUILLES:
            if spec['nom'] in wb.sheetnames:
                _importer_feuille(conn, wb[spec['nom']], spec, mode, resultat)
        for nom in wb.sheetnames:
            if nom == 'T_Flux_Financiers':
                resultat['feuilles_non_importees']['flux'] = MOTIF_FLUX
            elif nom not in attendues and nom not in FEUILLES_CONNUES_SANS_IMPORT:
                resultat['feuilles_non_importees']['inconnue:' + nom] = (
                    f"Feuille « {nom} » non reconnue, ignorée (feuilles attendues : {', '.join(attendues)}).")
        if not any(nom in wb.sheetnames for nom in attendues):

            resultat['aucune_feuille_reconnue'] = True
            resultat['message_aucune_feuille'] = (
                f"Aucune feuille reconnue (attendu : {', '.join(attendues)}) ; feuilles du fichier : "
                + (', '.join(wb.sheetnames) or '(aucune)') + '.'
                + (' ' + MOTIF_FLUX if 'T_Flux_Financiers' in wb.sheetnames else ''))
        if dry_run:

            conn.rollback()
        else:
            conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
        wb.close()

    stats = resultat['stats']

    def total(suffixe):
        return sum(v for k, v in stats.items() if k.endswith(suffixe))

    creees, modifiees = total('_a_creer'), total('_a_modifier')
    detail = (f"{total('_inchangees')} inchangée(s), {total('_deja_presentes')} déjà présente(s), "
              f"{total('_refusees')} refusée(s)")
    if total('_chaines_recalees'):
        detail += f", chaîne de loyers recalée pour {total('_chaines_recalees')} locataire(s)"
    if dry_run:
        resultat['resume'] = (f"Aperçu : {creees} à créer, {modifiees} à modifier, {detail} "
                              f"(mode {'mise à jour' if mode == 'update' else 'insertion'}) — aucune écriture effectuée.")
    else:
        resultat['resume'] = (f"{creees + modifiees} ligne(s) écrite(s) ({creees} créée(s), {modifiees} modifiée(s)) ; "
                              f"{detail}.")
    return resultat

def generer_template_excel():
    """Documentation retirée de la version publique."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()

    HEADER_FILL = PatternFill('solid', fgColor='1A2035')
    EXAMPLE_FILL = PatternFill('solid', fgColor='EFF6FF')
    HEADER_FONT = Font(bold=True, color='FFFFFF', name='Calibri', size=10)
    EXAMPLE_FONT = Font(color='6B7280', name='Calibri', size=9, italic=True)
    TITLE_FONT = Font(bold=True, name='Calibri', size=12, color='1A2035')
    THIN = Side(style='thin', color='D1D5DB')

    def _make_sheet(ws, title, headers, example_row):
        ws.title = title

        ws.merge_cells(f'A1:{get_column_letter(len(headers))}1')
        ws['A1'] = f'Feuille : {title}'
        ws['A1'].font = TITLE_FONT
        ws['A1'].fill = PatternFill('solid', fgColor='E0E7FF')
        ws.row_dimensions[1].height = 20

        for c, h in enumerate(headers, 1):
            cell = ws.cell(2, c, h)
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL
            cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
            cell.border = Border(
                left=THIN, right=THIN, top=THIN, bottom=THIN
            )
            ws.column_dimensions[get_column_letter(c)].width = max(len(h) + 4, 14)
        ws.row_dimensions[2].height = 28

        for c, val in enumerate(example_row, 1):
            cell = ws.cell(3, c, val)
            cell.font = EXAMPLE_FONT
            cell.fill = EXAMPLE_FILL
            cell.alignment = Alignment(horizontal='left', vertical='center')
        ws.freeze_panes = 'A3'

    ws1 = wb.active
    _make_sheet(ws1, 'T_Societes',
        headers=['ID_Societe', 'Nom_Societe', 'Forme_Juridique', 'SIREN', 'SIRET',
                 'Adresse_Siege', 'RCS', 'Capital_Social', 'Num_TVA',
                 'Email_Gestion', 'Representant_Legal', 'Regime_Fiscal'],
        example_row=['SOC-001', 'SCI Dupont Immobilier', 'SCI', '123456789', '12345678900017',
                     '12 rue de la Paix, 75001 Paris', 'RCS Paris', 10000,
                     'FR12345678901', 'exemple06@example.invalid', 'Jean Dupont', 'IR']
    )

    ws2 = wb.create_sheet('T_Biens')
    _make_sheet(ws2, 'T_Biens',
        headers=['ID_Bien', 'ID_Societe', 'Nom_Bien', 'Adresse_Complete', 'Type_Lot',
                 'Regime_Location', 'Surface_m2', 'Loyer_HC_Base', 'Charges_Base',
                 'Annee_Construction', 'DPE_Classe', 'Nb_Pieces', 'Statut_Bien', 'Indice_Revision', 'Usage_Bien'],
        example_row=['BIEN-001', 'SOC-001', 'Appt T3 Paris 10e',
                     '12 rue de la Paix, Appt 4B, 75001 Paris',
                     'Appartement', 'Vide', 65.5, 950.00, 80.00,
                     1995, 'D', 3, 'Loué', 'IRL', 'habitation_nu']
    )

    ws3 = wb.create_sheet('T_Locataires')
    _make_sheet(ws3, 'T_Locataires',
        headers=['ID_Locataire', 'ID_Bien_Affecte', 'Identite_Complete',
                 'Email_Contact', 'Telephone', 'Date_Entree_Bail', 'Date_Expiration_Bail',
                 'Trimestre_IRL_Reference', 'Loyer_HC_Bail', 'Charges_Bail',
                 'Depot_Garantie', 'Nb_Mois_DG', 'Loyer_HC_Indexe', 'Variation_Pct',
                 'Consentement_Email', 'Statut_Locataire', 'Notes',
                 'Periodicite_Revision', 'Solde_Report', 'Periodicite_Quittance',
                 'Garant_Nom', 'Garant_Email', 'Garant_Telephone',
                 'Garant_Adresse', 'Garant_Type', 'Desactiver_Alerte_Email', 'Type_Charges',
                 'Indice_Type_Commercial'],
        example_row=['LOC-001', 'BIEN-001', 'Martin Jean et Dupont Marie',
                     'exemple09@example.invalid', '0601020304',
                     '2022-01-01', '2024-12-31',
                     '2021-T4', 950.00, 80.00,
                     950.00, 1, 965.00, 1.58,
                     1, 'Actif', 'Locataire sérieux',
                     'Annuelle', 0, 'Mensuelle',
                     '', '', '', '', '', 0, 'Provision', '']
    )

    ws5 = wb.create_sheet('AIDE')
    ws5['A1'] = 'GUIDE D\'IMPORT — GESTION LOCATIVE'
    ws5['A1'].font = Font(bold=True, name='Calibri', size=14, color='1A2035')
    ws5.merge_cells('A1:D1')
    ws5.row_dimensions[1].height = 24

    aide = [
        ('', ''),
        ('ORDRE D\'IMPORT OBLIGATOIRE', ''),
        ('1. T_Societes', 'Commencez toujours par les sociétés'),
        ('2. T_Biens', 'Les biens référencent les sociétés (ID_Societe)'),
        ('3. T_Locataires', 'Les locataires référencent les biens (ID_Bien_Affecte)'),
        ('Paiements', 'Ne s\'importent pas : saisissez-les dans « Loyers & paiements » (bouton « Enregistrer un paiement »)'),
        ('', ''),
        ('RÈGLES DE FORMAT', ''),
        ('Dates', 'Format AAAA-MM-JJ (ex: 2024-01-15) ou cellule date Excel'),
        ('Montants', 'En euros, virgule ou point (ex: 950,00 ou 950.00), positif ou nul — enregistrés au centime'),
        ('Booléens (Consentement...)', '1 ou Oui = Oui, 0 ou Non = Non'),
        ('Statut_Locataire', 'Actif, Sorti'),
        ('Statut_Bien', ', '.join(STATUTS_BIEN)),
        ('Type_Lot', 'Appartement, Local commercial, Parking, Maison, Studio, Bureaux, Cave, Terrain'),
        ('Regime_Location', 'Vide, Meublé, Mobilité, Commercial 3-6-9, Précaire'),
        ('DPE_Classe', 'A, B, C, D, E, F, G'),
        ('Indice_Revision', 'IRL, ILAT, ILC, Aucun'),
        ('Usage_Bien', 'habitation_nu, habitation_meuble, parking, commercial, professionnel. Déduit quand la loi le rend certain '
                       '(logement vide ou meublé, bail 3-6-9) ; sinon obligatoire à la création'),
        ('Forme_Juridique', 'SCI, SARL, SAS, EURL, SCI familiale, Indivision, Nom propre, Autre'),
        ('Regime_Fiscal', 'IS, IR, Micro-foncier, LMNP, LMP'),
        ('Periodicite_Revision', 'Annuelle, Trimestrielle'),
        ('Garant_Type', 'Physique, Moral, Visale, Caution bancaire (vide sans garant ; obligatoire avec Garant_Nom)'),
        ('Type_Charges', 'Provision, Forfait. Obligatoire à la création, sauf bail mobilité (forfait imposé, art. 25-18)'),
        ('Indice_Type_Commercial', 'ILC, ILAT. Obligatoire à la création d\'un bail commercial ou précaire, vide sinon'),
        ('Nb_Mois_DG', 'Obligatoire à la création (0 = aucun dépôt). Plafond légal du dépôt : 1 mois (vide), '
                       '2 mois (meublé), 0 (mobilité) — art. 22 loi 89-462'),
        ('Depot_Garantie', 'Calculé par le logiciel : Nb_Mois_DG × loyer HC du bail. Une valeur différente est refusée'),
        ('Trimestre_IRL_Reference', 'Format AAAA-TX (ex: 2021-T4)'),
        ('', ''),
        ('NOTES', ''),
        ('Ligne 2 = en-têtes (ne pas modifier)',
         'Les noms de colonnes sont sensibles à la casse ; une colonne inconnue est listée et ignorée'),
        ('Ligne 3+ = données', 'Une ligne entièrement vide est ignorée ; une ligne sans identifiant est refusée'),
        ('Solde_Report', 'Colonne calculée par le logiciel : jamais lue du fichier'),
        ('Mode "Insérer"', 'Les lignes déjà en base ne sont pas touchées (comptées « déjà présentes »)'),
        ('Mode "Mettre à jour"',
         'Seules les cellules remplies remplacent les valeurs ; une cellule vide ne change rien ; 0 écrit 0'),
        ('Valeur illisible ou négative', 'La ligne est refusée avec son motif ; les autres lignes sont importées'),
    ]
    for r, (label, val) in enumerate(aide, 3):
        cell_label = ws5.cell(r, 1, label)
        cell_val = ws5.cell(r, 2, val)
        if not val and label and not label.startswith(' '):
            cell_label.font = Font(bold=True, name='Calibri', size=10, color='1A2035')
            cell_label.fill = PatternFill('solid', fgColor='E0E7FF')
        else:
            cell_label.font = Font(name='Calibri', size=9)
            cell_val.font = Font(name='Calibri', size=9, color='374151')

    ws5.column_dimensions['A'].width = 35
    ws5.column_dimensions['B'].width = 55

    import io
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
