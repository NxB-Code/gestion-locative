"""Documentation retirée de la version publique."""
import calendar
import hashlib
import json
import math
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction

from dateutil.relativedelta import relativedelta

from db.indexation_commerciale import _journaliser, indice_affiche, lire_montant_euros, lire_valeur_indice
from db.revision_irl import TERRITOIRES
from services.refus_metier import RefusMetier, message_pour_utilisateur

ID_MIGRATION = '20261224_indexation_garage'

INDICES_GARAGE = ('ICC',)

REPONSES_INDICE = (('ICC', 'ICC : indice du coût de la construction'), ('IRL', 'IRL'), ('ILC', 'ILC ou ILAT'),
                   ('INSEE', '« indice INSEE », sans dire lequel'))
_APRES_REFUS = ' Vous pouvez convenir par écrit, avec le locataire, d’un nouveau loyer ou de l’ICC.'
REFUS_INDICES = {
    'IRL': 'L’IRL est prévu pour les logements. Pour un garage loué seul, cette clause est contestable : le logiciel ne '
           'calcule pas.',
    'ILC': 'L’ILC et l’ILAT sont prévus pour des activités professionnelles. Pour un garage loué à un particulier, le '
           'logiciel ne calcule pas.',
    'INSEE': 'Le contrat ne dit pas quel indice de l’INSEE : convenez-en par un avenant signé, puis revenez ici.',
}
M_BATIMENT_SANS_REPONSE = 'Dites si le garage ou la place est dans un bâtiment.'
M_HORS_BATIMENT = ('Place hors d’un bâtiment : la loi ne garantit pas l’ICC. Le logiciel ne calcule pas ; faites relire '
                   'la clause.')
M_PROVISION = ('Le logiciel ne révise pas une provision : elle se règle sur les dépenses réelles. Corrigez la fiche si le '
               'contrat prévoit un forfait.')
M_TROP_APPELE = ' Pour les mois appelés au-dessus du montant attendu, le locataire peut demander la différence.'
M_BAISSE = (' L’indice a baissé : le loyer dû est plus bas que le loyer demandé depuis le {depuis}. Le locataire peut demander '
            'la différence.')
PHRASES_INDICES = {'ICC': 'indice du coût de la construction', 'IRL': 'indice de référence des loyers'}
TYPES_LOT_GARAGE = ('Parking', 'Cave')
TRIMESTRES = ('T1', 'T2', 'T3', 'T4')
DEPARTS = ('initial', 'ancien_indice', 'convenu')
LIBELLES_DEPART = {'ancien_indice': 'Le loyer est révisé une dernière fois avec l’ancien indice.',
                   'convenu': 'Un autre loyer a été convenu au contrat ou par avenant.'}
M_DEJA_REVISE = ('Selon la fiche, le loyer a déjà été révisé le {jour} : avec cette date de départ, il le serait deux fois. '
                 'Mettez dans « À partir du » l’anniversaire du contrat où cette révision a commencé et, en indice de base, '
                 'celui utilisé alors.')
M_DATE_DE_LETTRE = ('Selon la fiche, le loyer a été révisé le {jour}, et ces références le réviseraient dès le {premiere} : ce serait '
                    'deux fois la même révision. Si le {jour} n’est pas sa date d’effet mais celle de la lettre ou du premier '
                    'paiement, corrigez d’abord « Date dernière révision » sur la fiche ; mettez ensuite cette date d’effet dans '
                    '« À partir du » et, en indice de base, celui utilisé alors.')
M_LOYER_CHANGE = ('Le loyer de la fiche ({actuel}) n’est plus celui du bail ({bail}). Un accord écrit l’a fixé : mettez la date '
                  'de cet accord dans « À partir du ». Une révision l’a changé : remplissez d’abord « Date dernière révision » '
                  'sur la fiche.')
M_ACCORD_A_NOMMER = ('Le loyer de la fiche ({actuel}) n’est plus celui du bail ({bail}). Nommez dans « Article ou référence du '
                     'contrat » l’accord écrit qui l’a fixé à cette date. Si une révision l’a changé, remplissez d’abord « Date '
                     'dernière révision » sur la fiche.')
M_RENOUVELE = 'Le bail a été renouvelé le {jour} à un nouveau loyer : mettez cette date dans « À partir du ».'
M_PAS_ENCORE = ('Ce loyer commence le {jour} : saisissez-le à partir de ce jour-là. D’ici là, laissez le loyer actuel sur la '
                'fiche.')
M_ACCORD = ('La fiche porte {actuel} de loyer ; le dernier accord saisi ici est de {loyer} à partir du {jour}. Si un accord ou un '
            'renouvellement plus récent l’a changé, ajoutez-le par « Nouvelles références à partir du… ». Sinon, remettez {loyer} sur '
            'la fiche.')
M_SI_ACCORD = (' Si un accord écrit a fixé le loyer de la fiche, ne le changez pas : s’il garde l’ICC, ajoutez-le par « Nouvelles '
               'références à partir du… » ; sinon, n’appliquez rien.')
M_DEVENUE_PROVISION = ('La fiche dit maintenant une provision pour charges, qui n’est pas révisée. Mettez les références à jour '
                       'avant d’enregistrer.')
M_DATE_FIGEE = 'Une révision est déjà enregistrée avec ces références : leur date ne se change plus ici.'
M_GESTE = ('À faire, seulement pour un mois ni payé ni quittancé : dans « Loyers & paiements », « Modifier », mettez le loyer '
           'attendu dans « Loyer HC appelé »{charges}. Ne changez pas les autres mois.')
NOTE_REMPLACEE = 'Remplacée le {jour} : indexation refaite après correction des références ou d’un indice.'
M_EMPREINTE = 'L’aperçu a changé depuis son affichage. Rechargez la page, puis recommencez.'
_FIN_TRIMESTRE = {'T1': (3, 31), 'T2': (6, 30), 'T3': (9, 30), 'T4': (12, 31)}
_COLONNES = ('a_partir_du', 'indice', 'territoire', 'trimestre', 'base_annee', 'base_valeur', 'jour_indexation',
             'mois_indexation', 'loyer_base', 'forfait_base', 'forfait_revise', 'trimestre_ecrit', 'loue_seul',
             'dans_batiment', 'depart', 'reference_contrat')

class ReferencesGarageInvalides(RefusMetier):
    """Documentation retirée de la version publique."""

    def __init__(self, message, champ=''):
        super().__init__(message)
        self.champ = champ

def migrer_indexation_garage(conn):
    """Documentation retirée de la version publique."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS clauses_indexation_garage (
            id_locataire      TEXT NOT NULL REFERENCES locataires(id_locataire),
            a_partir_du       TEXT NOT NULL CHECK (a_partir_du GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
            indice            TEXT NOT NULL CHECK (indice IN ('ICC', 'IRL')),
            territoire        TEXT NOT NULL DEFAULT '' CHECK ((indice = 'ICC' AND territoire = '')
                                  OR (indice = 'IRL' AND territoire IN ('continental', 'corse', 'article73'))),
            trimestre         TEXT NOT NULL CHECK (trimestre IN ('T1', 'T2', 'T3', 'T4')),
            base_annee        INTEGER NOT NULL CHECK (typeof(base_annee) = 'integer'),
            base_valeur       TEXT NOT NULL CHECK (base_valeur != ''),
            jour_indexation   INTEGER NOT NULL CHECK (typeof(jour_indexation) = 'integer'
                                  AND jour_indexation BETWEEN 1 AND 31),
            mois_indexation   INTEGER NOT NULL CHECK (typeof(mois_indexation) = 'integer'
                                  AND mois_indexation BETWEEN 1 AND 12),
            loyer_base        INTEGER NOT NULL CHECK (typeof(loyer_base) = 'integer' AND loyer_base > 0),
            forfait_base      INTEGER NOT NULL CHECK (typeof(forfait_base) = 'integer' AND forfait_base >= 0),
            forfait_revise    INTEGER NOT NULL CHECK (forfait_revise IN (0, 1)),
            trimestre_ecrit   INTEGER NOT NULL CHECK (trimestre_ecrit IN (0, 1)),
            loue_seul         INTEGER NOT NULL CHECK (loue_seul = 1),
            dans_batiment     INTEGER NOT NULL CHECK (dans_batiment = 1),
            depart            TEXT NOT NULL CHECK (depart IN ('initial', 'ancien_indice', 'convenu')),
            reference_contrat TEXT NOT NULL DEFAULT '',
            modifie_le        TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (id_locataire, a_partir_du)
        )
    """)
    conn.execute("CREATE TABLE IF NOT EXISTS preuves_indexation_garage ("
                 "id_revision INTEGER PRIMARY KEY REFERENCES historique_revisions(id_revision), contenu TEXT NOT NULL)")

def _fiche(conn, id_locataire):
    ligne = conn.execute(
        "SELECT l.identite_complete, l.statut_locataire, l.type_charges, l.loyer_hc_bail, l.loyer_hc_indexe, "
        "l.charges_bail, l.charges_actuelles, b.type_lot, b.regime_location, l.date_entree_bail, "
        "l.date_derniere_revision FROM locataires l "
        "LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte WHERE l.id_locataire = ?", (id_locataire,)).fetchone()
    if ligne is None:
        return None
    return dict(zip(('identite', 'statut', 'type_charges', 'loyer_hc_bail', 'loyer_hc_indexe', 'charges_bail',
                     'charges_actuelles', 'type_lot', 'regime', 'date_entree', 'derniere_revision'), tuple(ligne)))

def montants_de_la_fiche(fiche):
    """Documentation retirée de la version publique."""
    from db.loyers import get_montants_appel_locataire
    return get_montants_appel_locataire(fiche)

def concerne_garage(conn, id_locataire):
    """Documentation retirée de la version publique."""
    fiche = _fiche(conn, id_locataire)
    return bool(fiche) and _est_un_garage(fiche)

def _est_un_garage(fiche):
    return (fiche['type_lot'] in TYPES_LOT_GARAGE
            and (fiche['regime'] or '').strip().lower() in ('vide', 'meublé', 'meuble'))

def lire_clauses(conn, id_locataire):
    """Documentation retirée de la version publique."""
    return [dict(zip(_COLONNES, tuple(ligne))) for ligne in conn.execute(
        f"SELECT {', '.join(_COLONNES)} FROM clauses_indexation_garage WHERE id_locataire = ? ORDER BY a_partir_du",
        (id_locataire,)).fetchall()]

def clause_du_contrat(clauses, jour_du_contrat):
    """Documentation retirée de la version publique."""
    if not clauses:
        return None
    if not jour_du_contrat:
        return clauses[-1]
    return ([c for c in clauses if c['a_partir_du'] <= jour_du_contrat] or clauses[:1])[-1]

def lire_series(conn):
    """Documentation retirée de la version publique."""
    series = {('ICC', '', t, a): v for t, a, v in conn.execute(
        "SELECT trimestre, annee, valeur FROM series_ilc_verifiees WHERE indice = 'ICC' AND verifie = 1")}
    series.update({('IRL', z, t, a): v for z, t, a, v in conn.execute(
        "SELECT territoire, trimestre, annee, valeur FROM series_irl_verifiees WHERE verifie = 1")})
    return series

def _jour_dans(annee, mois, jour):
    return date(annee, mois, min(jour, calendar.monthrange(annee, mois)[1]))

def premiere_echeance(clause):
    """Documentation retirée de la version publique."""
    debut = date.fromisoformat(clause['a_partir_du'])
    annee = debut.year
    while _jour_dans(annee, clause['mois_indexation'], clause['jour_indexation']) < debut + relativedelta(years=1):
        annee += 1
    return _jour_dans(annee, clause['mois_indexation'], clause['jour_indexation'])

def _au_centime(montant, nouveau, ancien):
    exact = Fraction(montant) * Fraction(str(nouveau)) / Fraction(str(ancien))
    return math.floor(exact + Fraction(1, 2))

def _nom_trimestre(trimestre, annee):
    return f"{'1er' if trimestre == 'T1' else trimestre[1] + 'e'} trimestre {annee}"

def calculer_indexation_garage(clauses, series, jusqu_au):
    """Documentation retirée de la version publique."""
    clauses = sorted(clauses, key=lambda c: c['a_partir_du'])
    echeances = []
    loyer = forfait = None
    bloque = False
    for rang, clause in enumerate(clauses):
        if clause['depart'] != 'ancien_indice' or loyer is None:
            loyer, forfait, bloque = clause['loyer_base'], clause['forfait_base'], False
        if bloque:
            continue
        suivante = clauses[rang + 1] if rang + 1 < len(clauses) else None
        indice, trimestre = clause['indice'], clause['trimestre']
        precedent, annee = clause['base_valeur'], clause['base_annee']
        jour = premiere_echeance(clause)
        publie = series.get((indice, clause['territoire'], trimestre, annee))
        while jour <= jusqu_au:
            if suivante:
                limite = date.fromisoformat(suivante['a_partir_du'])
                if jour > limite or (jour == limite and suivante['depart'] != 'ancien_indice'):
                    break
            valeur = series.get((indice, clause['territoire'], trimestre, annee + 1))
            motif = ''
            if publie is not None and Fraction(str(publie)) != Fraction(str(clause['base_valeur'])):
                motif = (f"L’indice de base des références ({indice_affiche(indice, clause['base_valeur'])}) ne "
                         f"correspond plus à la série ({indice_affiche(indice, publie)}) : corrigez les références.")
            elif valeur is None:
                motif = (f"L’{PHRASES_INDICES[indice]} ({indice}) du {_nom_trimestre(trimestre, annee + 1)} n’est pas "
                         f"dans la série vérifiée : l’échéance du {jour:%d/%m/%Y} n’est pas calculée et le loyer ne "
                         "change pas.")
            commun = {'date_effet': jour.isoformat(), 'clause': clause['a_partir_du'], 'indice': indice,
                      'territoire': clause['territoire'], 'trimestre': trimestre, 'loyer_avant': loyer,
                      'forfait_avant': forfait, 'forfait_revise': clause['forfait_revise']}
            if motif:
                echeances.append(dict(commun, statut='refusee', motif=motif, loyer_apres=None, forfait_apres=None))
                bloque = True
                break
            loyer = _au_centime(loyer, valeur, precedent)
            if clause['forfait_revise']:
                forfait = _au_centime(forfait, valeur, precedent)
            echeances.append(dict(commun, statut='calculee', motif='', loyer_apres=loyer, forfait_apres=forfait,
                                  annee_avant=annee, valeur_avant=str(precedent), annee_apres=annee + 1,
                                  valeur_apres=str(valeur)))
            precedent, annee = valeur, annee + 1
            jour = _jour_dans(jour.year + 1, clause['mois_indexation'], clause['jour_indexation'])
    return echeances

def prochaine_echeance(clauses, aujourd_hui):
    """Documentation retirée de la version publique."""
    if not clauses:
        return None
    jour = premiere_echeance(clauses[-1])
    while jour < aujourd_hui:
        jour = _jour_dans(jour.year + 1, clauses[-1]['mois_indexation'], clauses[-1]['jour_indexation'])
    return jour

def _revisions_enregistrees_apres(conn, id_locataire, jour):
    """Documentation retirée de la version publique."""
    lignes = conn.execute(
        "SELECT h.date_revision, p.contenu FROM historique_revisions h LEFT JOIN preuves_indexation_garage p "
        "ON p.id_revision = h.id_revision WHERE h.id_locataire = ? AND h.indice IS NOT 'Renouvellement' "
        "AND h.date_revision >= ?", (id_locataire, jour)).fetchall()
    return [d for d, contenu in lignes if not _lire_preuve(contenu).get('remplacee_le')]

def _lire_preuve(contenu):
    try:
        return json.loads(contenu or '{}')
    except ValueError:
        return {}

def _entier(form, champ, libelle):
    try:
        return int(str(form.get(champ) or '').strip())
    except ValueError:
        raise ReferencesGarageInvalides(f'{libelle} : saisissez un nombre.', champ) from None

def _choix(form, champ, permis, message):
    valeur = str(form.get(champ) or '').strip()
    if valeur not in permis:
        raise ReferencesGarageInvalides(message, champ)
    return valeur

def _sur_le_champ(champ, lecture, *args):
    """Documentation retirée de la version publique."""
    try:
        return lecture(*args)
    except RefusMetier as refus:
        raise ReferencesGarageInvalides(message_pour_utilisateur(refus), champ) from None

def _controler_references(conn, id_locataire, form, fiche):
    """Documentation retirée de la version publique."""
    indice = str(form.get('indice') or '').strip()
    if fiche['type_lot'] == 'Terrain' and indice == 'ICC':
        raise ReferencesGarageInvalides('Terrain nu : l’indice du coût de la construction vise un immeuble bâti.',
                                        'indice')
    if not _est_un_garage(fiche):
        raise ReferencesGarageInvalides('Ces références ne concernent qu’un parking ou une cave loué vide ou meublé.')
    if form.get('loue_seul') != '1':
        raise ReferencesGarageInvalides('Loué avec un logement du même bailleur, ce lot suit la loi du logement (loi du '
                                        '6 juillet 1989) : cochez la case seulement s’il est loué seul.', 'loue_seul')
    if _choix(form, 'dans_batiment', ('0', '1'), M_BATIMENT_SANS_REPONSE) == '0':
        raise ReferencesGarageInvalides(M_HORS_BATIMENT, 'dans_batiment')
    if indice not in INDICES_GARAGE:
        refus = REFUS_INDICES[indice] + _APRES_REFUS if indice in REFUS_INDICES else 'Choisissez l’indice écrit au contrat.'
        raise ReferencesGarageInvalides(refus, 'indice')
    territoire = ''
    if indice == 'IRL':
        territoire = _choix(form, 'territoire', tuple(TERRITOIRES), 'Choisissez le territoire de l’IRL.')
    ecrit = _choix(form, 'trimestre_ecrit', ('0', '1'),
                   'Dites si le trimestre est écrit au contrat : il n’est jamais présumé.')
    trimestre = _choix(form, 'trimestre', TRIMESTRES, 'Choisissez le trimestre : il n’est jamais présumé.')
    base_annee = _entier(form, 'base_annee', 'Année de l’indice de base')
    base_valeur = _sur_le_champ('base_valeur', lire_valeur_indice, form.get('base_valeur'), indice, 'Indice de base')
    publie = lire_series(conn).get((indice, territoire, trimestre, base_annee))
    if publie is not None and Fraction(str(publie)) != Fraction(base_valeur):
        raise ReferencesGarageInvalides(
            f'Indice de base : vous saisissez {indice_affiche(indice, base_valeur)}, la série vérifiée porte '
            f'{indice_affiche(indice, publie)} pour le {_nom_trimestre(trimestre, base_annee)}.', 'base_valeur')
    try:
        debut = date.fromisoformat(str(form.get('a_partir_du') or '').strip())
    except ValueError:
        raise ReferencesGarageInvalides('À partir du : saisissez une date.', 'a_partir_du') from None
    jour, mois = _entier(form, 'jour_indexation', 'Jour de la révision'), _entier(form, 'mois_indexation',
                                                                                 'Mois de la révision')
    if not (1 <= mois <= 12 and 1 <= jour <= calendar.monthrange(2024, mois)[1]):
        raise ReferencesGarageInvalides('Jour et mois de la révision : cette date n’existe pas.', 'jour_indexation')
    if not 2000 <= base_annee <= 2200:
        raise ReferencesGarageInvalides('Année de l’indice de base : année impossible.', 'base_annee')
    fin = date(base_annee, *_FIN_TRIMESTRE[trimestre])
    if fin >= debut:
        raise ReferencesGarageInvalides(f'Le {_nom_trimestre(trimestre, base_annee)} n’était pas terminé au '
                                        f'{debut:%d/%m/%Y} : son indice ne peut pas être la base.', 'base_annee')
    if debut > fin + relativedelta(years=1):
        raise ReferencesGarageInvalides(f'L’indice du {_nom_trimestre(trimestre, base_annee)} est trop ancien pour des '
                                        f'références du {debut:%d/%m/%Y} : deux ans d’indice pour une seule année de '
                                        'bail.', 'base_annee')
    return {'a_partir_du': debut.isoformat(), 'indice': indice, 'territoire': territoire, 'trimestre': trimestre,
            'base_annee': base_annee, 'base_valeur': format(base_valeur, 'f'), 'jour_indexation': jour,
            'mois_indexation': mois, 'trimestre_ecrit': int(ecrit), 'loue_seul': 1, 'dans_batiment': 1,
            'reference_contrat': str(form.get('reference_contrat') or '').strip()[:500]}

def _montants_saisis(form, fiche, valeurs, existant):
    """Documentation retirée de la version publique."""
    loyer_fiche, charges_fiche = montants_de_la_fiche(fiche)
    if charges_fiche:
        revise = int(_choix(form, 'forfait_revise', ('0', '1'),
                            'Répondez : le contrat révise-t-il aussi le forfait de charges ?'))
    else:
        revise = 0
    if revise and fiche['type_charges'] == 'Provision':
        raise ReferencesGarageInvalides(M_PROVISION, 'forfait_revise')
    loyer = _sur_le_champ('loyer_base', lire_montant_euros, form.get('loyer_base'), 'Loyer par mois')
    forfait = (_sur_le_champ('forfait_base', lire_montant_euros, form.get('forfait_base'), 'Forfait de charges')
               if charges_fiche else 0)
    if loyer <= 0:
        raise ReferencesGarageInvalides('Loyer par mois : le montant doit être supérieur à zéro.', 'loyer_base')
    if not existant:
        for champ, saisi, porte, nom in (('loyer_base', loyer, loyer_fiche, 'loyer'),
                                         ('forfait_base', forfait, charges_fiche, 'forfait de charges')):
            if saisi != porte:
                raise ReferencesGarageInvalides(
                    f'La fiche porte un {nom} de {_euros(porte)} et vous saisissez {_euros(saisi)} : ils doivent être '
                    'égaux. Corrigez la fiche ou la saisie.', champ)
    return loyer, forfait, revise

def _refuser_loyer_deja_revise(conn, id_locataire, fiche, valeurs):
    """Documentation retirée de la version publique."""
    derniere = max([(fiche['derniere_revision'] or '')[:10], *_revisions_enregistrees_apres(conn, id_locataire, '')])
    debut, entree = valeurs['a_partir_du'], (fiche['date_entree'] or '')[:10]
    renouvele = conn.execute("SELECT MAX(substr(date_revision, 1, 10)) FROM historique_revisions WHERE id_locataire = ? "
                             "AND indice = 'Renouvellement' AND ancien_loyer != nouveau_loyer", (id_locataire,)).fetchone()[0]
    if renouvele and renouvele > debut:
        raise ReferencesGarageInvalides(M_RENOUVELE.format(jour=_jour_fr(renouvele)), 'a_partir_du')
    if derniere > entree:
        premiere, jour = premiere_echeance(valeurs), _jour_fr(derniere)
        if premiere.isoformat() <= derniere:
            raise ReferencesGarageInvalides(M_DEJA_REVISE.format(jour=jour), 'a_partir_du')

        if (premiere - relativedelta(months=6)).isoformat() <= derniere:
            raise ReferencesGarageInvalides(M_DATE_DE_LETTRE.format(jour=jour, premiere=f'{premiere:%d/%m/%Y}'), 'a_partir_du')
        return
    actuel, bail = montants_de_la_fiche(fiche)[0], fiche['loyer_hc_bail'] or 0
    if bail and actuel != bail:
        montants = {'actuel': _euros(actuel), 'bail': _euros(bail)}
        if debut <= entree:
            raise ReferencesGarageInvalides(M_LOYER_CHANGE.format(**montants), 'a_partir_du')
        if not valeurs['reference_contrat']:
            raise ReferencesGarageInvalides(M_ACCORD_A_NOMMER.format(**montants), 'reference_contrat')

def _euros(centimes):
    return f'{centimes // 100},{centimes % 100:02d} €'

def enregistrer_clause(conn, id_locataire, form, ip='', aujourd_hui=None, jeu=''):
    """Documentation retirée de la version publique."""
    fiche = _fiche(conn, id_locataire)
    if fiche is None:
        raise ReferencesGarageInvalides('Locataire introuvable.')
    valeurs = _controler_references(conn, id_locataire, form, fiche)
    clauses = lire_clauses(conn, id_locataire)
    debut = valeurs['a_partir_du']
    corrige = clauses[-1] if clauses and jeu not in ('', debut) and clauses[-1]['a_partir_du'] == jeu else None
    if corrige:
        if any(r['date_effet'] > jeu for r in revisions_enregistrees(conn, id_locataire)):
            raise ReferencesGarageInvalides(M_DATE_FIGEE, 'a_partir_du')
        clauses = clauses[:-1]
    ancienne = next((c for c in clauses if c['a_partir_du'] == debut), None)
    autres = [c for c in clauses if c['a_partir_du'] != debut]
    if (ancienne is None or corrige) and clauses and debut <= clauses[-1]['a_partir_du']:
        raise ReferencesGarageInvalides('De nouvelles références partent après les précédentes (du '
                                        f"{date.fromisoformat(clauses[-1]['a_partir_du']):%d/%m/%Y}).", 'a_partir_du')
    premiere = not [c for c in autres if c['a_partir_du'] < debut]
    depart = 'initial' if premiere else _choix(form, 'depart', ('ancien_indice', 'convenu'),
                                              'Dites comment le loyer de départ a été fixé.')
    if premiere and not any(r['date_effet'] > debut for r in revisions_enregistrees(conn, id_locataire)):
        _refuser_loyer_deja_revise(conn, id_locataire, fiche, valeurs)
    if ancienne is None:
        dates = _revisions_enregistrees_apres(conn, id_locataire, debut)
        if not premiere and any(d > debut for d in dates):
            raise ReferencesGarageInvalides('Une révision est déjà enregistrée après cette date : choisissez une date '
                                            'postérieure.', 'a_partir_du')
        if depart == 'convenu' and debut in dates:
            raise ReferencesGarageInvalides('L’ancien indice est déjà enregistré à cette date : choisissez « révisé une '
                                            'dernière fois avec l’ancien indice », ou une autre date.', 'depart')
    if depart == 'ancien_indice':

        ancien = [c for c in autres if c['a_partir_du'] < debut]
        calcul = [e for e in calculer_indexation_garage(ancien, lire_series(conn), date.fromisoformat(debut))
                  if e['statut'] == 'calculee']
        loyer = calcul[-1]['loyer_apres'] if calcul else ancien[-1]['loyer_base']
        forfait = calcul[-1]['forfait_apres'] if calcul else ancien[-1]['forfait_base']
        revise = (int(_choix(form, 'forfait_revise', ('0', '1'),
                             'Répondez : le contrat révise-t-il aussi le forfait de charges ?')) if forfait else 0)
        if revise and fiche['type_charges'] == 'Provision':
            raise ReferencesGarageInvalides(M_PROVISION, 'forfait_revise')
    elif debut > max((aujourd_hui or date.today()).isoformat(), (fiche['date_entree'] or '')[:10]):

        raise ReferencesGarageInvalides(M_PAS_ENCORE.format(jour=_jour_fr(debut)), 'a_partir_du')
    else:
        enregistre = bool(ancienne) and bool(_revisions_enregistrees_apres(conn, id_locataire, debut))
        loyer, forfait, revise = _montants_saisis(form, fiche, valeurs, enregistre)
    valeurs.update(loyer_base=loyer, forfait_base=forfait, forfait_revise=revise, depart=depart)
    if corrige:
        conn.execute('DELETE FROM clauses_indexation_garage WHERE id_locataire = ? AND a_partir_du = ?', (id_locataire, jeu))
        ancienne = corrige
    conn.execute(
        f"INSERT OR REPLACE INTO clauses_indexation_garage (id_locataire, {', '.join(_COLONNES)}, modifie_le) "
        f"VALUES ({', '.join('?' * (len(_COLONNES) + 2))})",
        (id_locataire, *[valeurs[c] for c in _COLONNES], (aujourd_hui or date.today()).isoformat()))
    _journaliser(conn, 'references_garage', 'locataire', id_locataire,
                 f"Références de révision du garage à partir du {date.fromisoformat(debut):%d/%m/%Y}",
                 avant=json.dumps(ancienne, ensure_ascii=False) if ancienne else '',
                 apres=json.dumps(valeurs, ensure_ascii=False), ip=ip)
    return valeurs

def revisions_enregistrees(conn, id_locataire):
    """Documentation retirée de la version publique."""
    lignes = conn.execute(
        "SELECT h.id_revision, h.date_revision, p.contenu FROM historique_revisions h "
        "JOIN preuves_indexation_garage p ON p.id_revision = h.id_revision WHERE h.id_locataire = ? "
        "ORDER BY h.date_revision, h.id_revision", (id_locataire,)).fetchall()
    return [dict(preuve, id_revision=i, date_effet=d) for i, d, c in lignes
            if not (preuve := _lire_preuve(c)).get('remplacee_le')]

def _pareil(enregistree, calculee):
    """Documentation retirée de la version publique."""
    cles = ('indice', 'loyer_apres', 'forfait_revise') + (('forfait_apres',) if calculee and calculee['forfait_revise'] else ())
    return calculee is not None and all(enregistree.get(k) == calculee[k] for k in cles)

def _porter_les_charges_appelees(calculees, enregistrees, charges, refaire):
    """Documentation retirée de la version publique."""
    preuves = {} if refaire else {r['date_effet']: r for r in enregistrees}
    if refaire:
        charges = next((r['forfait_avant'] for r in enregistrees if r['forfait_revise']), charges)
    for e in calculees:
        preuve = preuves.get(e['date_effet'])
        if e['forfait_revise']:
            charges = charges if preuve else e['forfait_apres']
        else:
            e['forfait_avant'] = e['forfait_apres'] = preuve['forfait_apres'] if preuve else charges
    return charges

def _refus_de_la_fiche(conn, id_locataire, fiche, clauses):
    """Documentation retirée de la version publique."""
    try:
        if not any(c['depart'] == 'convenu' for c in clauses):
            _refuser_loyer_deja_revise(conn, id_locataire, fiche, clauses[0])
    except ReferencesGarageInvalides as refus:
        return message_pour_utilisateur(refus)
    return ''

def apercu_garage(conn, id_locataire, aujourd_hui):
    """Documentation retirée de la version publique."""
    clauses = lire_clauses(conn, id_locataire)
    fiche = _fiche(conn, id_locataire)
    if not clauses or fiche is None:
        return None
    enregistrees = revisions_enregistrees(conn, id_locataire)
    deja = {r['date_effet'] for r in enregistrees}

    accord = next((c for c in reversed(clauses) if c['depart'] == 'convenu' and c['a_partir_du'] <= aujourd_hui.isoformat()), None)
    depuis_l_accord = accord['a_partir_du'] if accord else ''
    echeances = [e for e in calculer_indexation_garage(clauses, lire_series(conn), aujourd_hui)
                 if e['date_effet'] > depuis_l_accord or e['date_effet'] in deja]
    calculees = [e for e in echeances if e['statut'] == 'calculee']
    par_date = {e['date_effet']: e for e in calculees}
    discordant = any(not _pareil(r, par_date.get(r['date_effet'])) for r in enregistrees if r['date_effet'] > depuis_l_accord)
    motif = next((e['motif'] for e in echeances if e['statut'] == 'refusee'), '')
    loyer, forfait = montants_de_la_fiche(fiche)
    forfait_final = _porter_les_charges_appelees(calculees, enregistrees, forfait, discordant)
    for e in calculees:
        e['type_charges'] = fiche['type_charges'] or ''
    a_refaire = calculees if discordant else []
    a_enregistrer = [] if discordant else [e for e in calculees if e['date_effet'] not in deja]
    refus = ''
    if not concerne_garage(conn, id_locataire):
        refus = 'La fiche ne dit plus un parking ou une cave loué vide ou meublé.'
    elif fiche['statut'] != 'Actif':
        refus = 'Ce locataire n’est plus actif : aucune révision à enregistrer.'
    elif fiche['type_charges'] == 'Provision' and any(e['forfait_revise'] for e in a_refaire or a_enregistrer):
        refus = M_DEVENUE_PROVISION
    elif a_enregistrer and not enregistrees and (fiche['derniere_revision'] or '')[:10] >= a_enregistrer[0]['date_effet']:
        refus = M_DEJA_REVISE.format(jour=_jour_fr(fiche['derniere_revision'][:10]))
    elif a_enregistrer and not enregistrees and (juge := _refus_de_la_fiche(conn, id_locataire, fiche, clauses)):
        refus = juge
    elif accord and loyer != accord['loyer_base'] and not any(d > depuis_l_accord for d in {*par_date, *deja}):
        refus = M_ACCORD.format(actuel=_euros(loyer), loyer=_euros(accord['loyer_base']), jour=_jour_fr(depuis_l_accord))
    elif a_enregistrer:
        attendu = (a_enregistrer[0]['loyer_avant'],
                   next((e['forfait_avant'] for e in a_enregistrer if e['forfait_revise']), forfait))
        if (loyer, forfait) != attendu:
            refus = (f'La fiche porte {_euros(loyer)} de loyer et {_euros(forfait)} de charges ; la révision part de '
                     f'{_euros(attendu[0])} et {_euros(attendu[1])}. Corrigez la fiche ou les références.')
            refus += M_SI_ACCORD if loyer != attendu[0] else ''
    elif a_refaire:
        connus = {enregistrees[-1]['loyer_apres'], a_refaire[-1]['loyer_apres']}
        if loyer not in connus:
            refus = (f'La fiche porte un loyer de {_euros(loyer)}, qui n’est ni celui enregistré ni celui du nouveau '
                     'calcul : il a été changé à la main. Corrigez la fiche avant de refaire.' + M_SI_ACCORD)
        elif any(e['forfait_revise'] for e in enregistrees + a_refaire):

            avant = [r['forfait_apres'] for r in enregistrees if r['forfait_revise']][-1:] or [
                next(e['forfait_avant'] for e in a_refaire if e['forfait_revise'])]
            if forfait not in (avant[0], forfait_final):
                refus = (f'La fiche porte un forfait de charges de {_euros(forfait)}, qui n’est ni celui enregistré ni '
                         'celui du nouveau calcul : il a été changé à la main. Corrigez la fiche avant de refaire.')
    if discordant and not any(d > depuis_l_accord for d in par_date):
        refus = refus or motif or 'Le calcul ne donne plus aucune échéance : à vérifier.'

    mois_appeles = '' if refus else mois_deja_appeles(conn, id_locataire, clauses, calculees)
    contenu = [clauses, a_refaire or a_enregistrer, [(r['id_revision'], r['loyer_apres']) for r in enregistrees],
               loyer, forfait]
    return {'clauses': clauses, 'echeances': echeances, 'enregistrees': enregistrees, 'a_enregistrer': a_enregistrer,
            'a_refaire': a_refaire, 'discordant': discordant, 'motif': motif, 'refus': refus, 'loyer': loyer,
            'forfait': forfait, 'forfait_final': forfait_final, 'prochaine': prochaine_echeance(clauses, aujourd_hui),
            'mois_appeles': mois_appeles,
            'empreinte': hashlib.sha256(json.dumps(contenu, sort_keys=True, ensure_ascii=False).encode()).hexdigest()}

def mois_deja_appeles(conn, id_locataire, clauses, calculees):
    """Documentation retirée de la version publique."""
    from db.loyer_du_bail import _mois_d_effet
    effets = [(_mois_d_effet(date.fromisoformat(e['date_effet'])), e) for e in calculees]
    effets += [(_mois_d_effet(date.fromisoformat(c['a_partir_du'])),
                {'loyer_avant': c['loyer_base'], 'loyer_apres': c['loyer_base'], 'forfait_apres': c['forfait_base'],
                 'forfait_revise': c['forfait_revise']}) for c in clauses if c['depart'] == 'convenu']
    effets.sort(key=lambda couple: couple[0])
    if not effets:
        return ''
    faux, trop = [], ''
    for mois, loyer, charges in conn.execute(
            "SELECT mois_facturation, loyer_hc_appele, charges_appelees FROM flux_financiers WHERE id_locataire = ? "
            "AND mois_facturation >= ? AND statut_paiement != 'Annulé' AND COALESCE(archive, 0) = 0 "
            "AND COALESCE(notes_paiement, '') NOT LIKE 'Prorata%' ORDER BY mois_facturation",
            (id_locataire, effets[0][0])).fetchall():
        regle = [e for m, e in effets if m <= mois][-1]
        forfait = regle['forfait_apres'] if regle['forfait_revise'] else (charges or 0)
        if (loyer or 0) and (loyer != regle['loyer_apres'] or (charges or 0) != forfait):
            faux.append((mois, regle['loyer_apres'], forfait))
            if not trop and loyer + (charges or 0) > regle['loyer_apres'] + forfait:
                trop = (M_BAISSE.format(depuis=f'01/{mois[5:7]}/{mois[:4]}') if regle['loyer_apres'] < regle['loyer_avant']
                        else M_TROP_APPELE)
    if not faux:
        return ''
    detail = ', '.join(f'{m[5:7]}/{m[:4]} (attendu : loyer {_euros(l)}' + (f', charges {_euros(f)})' if f else ')')
                       for m, l, f in faux)
    return ('Aucun mois déjà appelé n’est modifié. Mois appelés à un autre montant : ' + detail + '. '
            + M_GESTE.format(charges=' et les charges attendues dans « Charges appelées »' if any(f for _, _, f in faux) else '')
            + trop)

def _paye_avant_ce_clic(conn, id_locataire, apercu):
    """Documentation retirée de la version publique."""
    fiche = {'paye_loyer': apercu['loyer'], 'paye_charges': apercu['forfait'], 'refaite': bool(apercu['a_refaire']),
             'depuis': (apercu['a_refaire'] or apercu['a_enregistrer'])[0]['date_effet']}
    if not apercu['enregistrees']:
        return fiche
    r = apercu['enregistrees'][-1]

    for loyer, charges in ((apercu['loyer'], apercu['forfait']), (r['loyer_apres'], r['forfait_apres'])):
        if conn.execute(
                "SELECT 1 FROM flux_financiers WHERE id_locataire = ? AND mois_facturation >= ? AND loyer_hc_appele = ? "
                "AND (? = 0 OR COALESCE(charges_appelees, 0) = ?) AND statut_paiement != 'Annulé' AND COALESCE(archive, 0) = 0",
                (id_locataire, r['date_effet'][:7], loyer, r['forfait_revise'], charges)).fetchone():
            return dict(fiche, paye_loyer=loyer, paye_charges=charges if r['forfait_revise'] else apercu['forfait'])
    return {'paye_loyer': r.get('paye_loyer', r['loyer_avant']), 'refaite': r.get('refaite', False),
            'paye_charges': r.get('paye_charges', r['forfait_avant']) if r['forfait_revise'] else apercu['forfait'],
            'depuis': fiche['depuis'] if apercu['a_refaire'] else r.get('depuis', r['date_effet'])}

def appliquer_garage(conn, id_locataire, empreinte, aujourd_hui, ip=''):
    """Documentation retirée de la version publique."""
    apercu = apercu_garage(conn, id_locataire, aujourd_hui)
    if apercu is None:
        raise RefusMetier('Aucune référence de garage pour ce locataire.')
    if apercu['refus']:
        raise RefusMetier(apercu['refus'])
    if not empreinte or empreinte != apercu['empreinte']:
        raise RefusMetier(M_EMPREINTE)
    a_ecrire = apercu['a_refaire'] or apercu['a_enregistrer']
    if not a_ecrire:
        raise RefusMetier(apercu['motif'] or 'Aucune échéance à enregistrer.')
    if apercu['a_refaire']:
        note = NOTE_REMPLACEE.format(jour=aujourd_hui.strftime('%d/%m/%Y'))
        for r in apercu['enregistrees']:
            contenu = conn.execute('SELECT contenu FROM preuves_indexation_garage WHERE id_revision = ?',
                                   (r['id_revision'],)).fetchone()[0]
            preuve = dict(_lire_preuve(contenu), remplacee_le=aujourd_hui.isoformat())
            conn.execute('UPDATE preuves_indexation_garage SET contenu = ? WHERE id_revision = ?',
                         (json.dumps(preuve, sort_keys=True, ensure_ascii=False), r['id_revision']))
            conn.execute("UPDATE historique_revisions SET notes = TRIM(COALESCE(notes, '') || ' ' || ?) "
                         "WHERE id_revision = ?", (note, r['id_revision']))

    derniere, avant = a_ecrire[-1], [*([] if apercu['a_refaire'] else apercu['enregistrees'][-1:]), *a_ecrire[:-1]]
    precedente = avant[-1] if avant else None
    suit = precedente and all(precedente[f'{k}_apres'] == derniere[f'{k}_avant'] for k in ('loyer', 'forfait'))
    derniere.update(_paye_avant_ce_clic(conn, id_locataire, apercu), precedente=precedente['date_effet'] if suit else '')
    for e in a_ecrire:
        variation = _variation_pct(e['loyer_avant'], e['loyer_apres'])
        curseur = conn.execute(
            "INSERT INTO historique_revisions (id_locataire, date_revision, ancien_loyer, nouveau_loyer, "
            "variation_pct, indice, trimestre_ref, irl_ref, trimestre_nouveau, irl_nouveau, plafonne) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (id_locataire, e['date_effet'], e['loyer_avant'], e['loyer_apres'], variation, e['indice'],
             f"{e['trimestre']}-{e['annee_avant']}", e['valeur_avant'], f"{e['trimestre']}-{e['annee_apres']}",
             e['valeur_apres']))
        conn.execute('INSERT INTO preuves_indexation_garage (id_revision, contenu) VALUES (?, ?)',
                     (curseur.lastrowid, json.dumps(e, sort_keys=True, ensure_ascii=False)))
    forfait = apercu['forfait_final']
    conn.execute('UPDATE locataires SET loyer_hc_indexe = ?, variation_pct = ?, date_derniere_revision = ? '
                 'WHERE id_locataire = ?',
                 (derniere['loyer_apres'], _variation_pct(derniere['loyer_avant'], derniere['loyer_apres']),
                  derniere['date_effet'], id_locataire))
    if forfait != apercu['forfait']:
        conn.execute('UPDATE locataires SET charges_actuelles = ? WHERE id_locataire = ?', (forfait, id_locataire))
    _journaliser(conn, 'indexation_garage_refaite' if apercu['a_refaire'] else 'indexation_garage', 'locataire',
                 id_locataire, 'Révision du garage enregistrée',
                 avant=f"loyer {apercu['loyer']}, charges {apercu['forfait']}",
                 apres=f"loyer {derniere['loyer_apres']}, charges {forfait} ; "
                       + ', '.join(e['date_effet'] for e in a_ecrire), ip=ip)
    calculees = [e for e in apercu['echeances'] if e['statut'] == 'calculee']
    return {'n': len(a_ecrire), 'derniere': derniere, 'forfait': forfait, 'refaite': bool(apercu['a_refaire']),
            'mois_appeles': mois_deja_appeles(conn, id_locataire, apercu['clauses'], calculees)}

def _variation_pct(ancien, nouveau):
    """Documentation retirée de la version publique."""
    return float(((Decimal(nouveau) / Decimal(ancien) - 1) * 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))

def _jour_fr(iso):
    return '/'.join(reversed((iso or '').split('-')))

def donnees_lettre_garage(preuve, aujourd_hui):
    """Documentation retirée de la version publique."""
    ancien, nouveau = Decimal(preuve['valeur_avant']), Decimal(preuve['valeur_apres'])
    variation = ((nouveau / ancien - 1) * 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    signe = '+ ' if variation > 0 else ('− ' if variation < 0 else '')
    d = preuve['date_effet']
    indice, trimestre = preuve['indice'], preuve['trimestre']
    avant = (preuve['loyer_avant'], preuve['forfait_avant'])
    paye = (preuve.get('paye_loyer', avant[0]), preuve.get('paye_charges', avant[1]))
    return {
        'paye': sum(paye) if paye != avant else None, 'loyer_paye': paye[0], 'charges_payees': paye[1], 'refaite': preuve.get('refaite'),
        'depuis': _jour_fr(preuve.get('depuis')), 'precedente': _jour_fr(preuve.get('precedente')) if paye != avant else '',
        'indice': indice, 'nom_indice': PHRASES_INDICES[indice], 'annee': d[:4], 'date_effet': f'{d[8:10]}/{d[5:7]}/{d[:4]}',
        'numero': f"R-{d[:4]}-{preuve['id_revision']}", 'fait_le': aujourd_hui.strftime('%d/%m/%Y'),
        'ancien': {'libelle': _nom_trimestre(trimestre, preuve['annee_avant']),
                   'valeur': indice_affiche(indice, preuve['valeur_avant'])},
        'nouveau': {'libelle': _nom_trimestre(trimestre, preuve['annee_apres']),
                    'valeur': indice_affiche(indice, preuve['valeur_apres'])},
        'variation': f"{signe}{format(abs(variation), 'f').replace('.', ',')} %",
        'loyer_avant': preuve['loyer_avant'], 'loyer_apres': preuve['loyer_apres'],
        'forfait_avant': preuve['forfait_avant'], 'forfait_apres': preuve['forfait_apres'],
        'forfait_revise': preuve['forfait_revise'],
        'nom_charges': {'Forfait': 'Forfait de charges', 'Provision': 'Provision pour charges'}.get(
            preuve.get('type_charges'), 'Charges'),
        'total_avant': preuve['loyer_avant'] + preuve['forfait_avant'],
        'total_apres': preuve['loyer_apres'] + preuve['forfait_apres'],
    }

def ancien_forfait_pour_mois(conn, id_locataire, mois):
    """Documentation retirée de la version publique."""
    from db.loyer_du_bail import _mois_d_effet
    for r in revisions_enregistrees(conn, id_locataire):
        if r.get('forfait_revise') and _mois_d_effet(date.fromisoformat(r['date_effet'])) > mois:
            return r['forfait_avant']
    return None

def garages_touches_par_l_indice(conn, indice, trimestre, annee, aujourd_hui):
    """Documentation retirée de la version publique."""
    a_refaire, base = [], []
    for id_locataire, identite in conn.execute(
            "SELECT DISTINCT l.id_locataire, l.identite_complete FROM clauses_indexation_garage c "
            "JOIN locataires l ON l.id_locataire = c.id_locataire WHERE c.indice = ? AND l.statut_locataire = 'Actif' "
            "ORDER BY l.identite_complete", (indice,)).fetchall():
        nom = identite or id_locataire
        if any(c['indice'] == indice and (c['trimestre'], c['base_annee']) == (trimestre, annee)
               for c in lire_clauses(conn, id_locataire)):
            base.append(nom)
        elif apercu_garage(conn, id_locataire, aujourd_hui)['discordant']:
            a_refaire.append(nom)
    return a_refaire, base
