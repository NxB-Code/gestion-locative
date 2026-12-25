# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import calendar
import re
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from typing import NamedTuple

NATURES_ANNUELLES = ('2065', '2031', '2072', 'CA12')

PHRASE_ISSUE = "Pour corriger une erreur de cet exercice, passez une écriture neuve dans l'exercice ouvert."

class Obstacle(NamedTuple):
    code: str
    raison: str
    message: str
    issue: tuple | None
    levable: bool = False

def fr(iso):
    """Documentation retirée de la version publique."""
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"

@contextmanager
def lignes_nommees(conn):
    """Documentation retirée de la version publique."""
    ancien = conn.row_factory
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.row_factory = ancien

def lire(conn, sql, params=()):
    """Documentation retirée de la version publique."""
    curseur = conn.execute(sql, params)
    noms = [d[0] for d in curseur.description]
    return [dict(zip(noms, ligne)) for ligne in curseur.fetchall()]

def une(conn, sql, params=()):
    trouvees = lire(conn, sql, params)
    return trouvees[0] if trouvees else None

def lignes_journal(conn, id_exercice):
    """Documentation retirée de la version publique."""
    return lire(conn, "SELECT * FROM cpt_journal_clotures WHERE id_exercice = ? ORDER BY id", (id_exercice,))

def dernier_geste(conn, id_exercice):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT geste FROM cpt_journal_clotures WHERE id_exercice = ? ORDER BY id DESC LIMIT 1",
                         (id_exercice,)).fetchone()
    return ligne[0] if ligne else None

def exercice(conn, id_exercice):
    return une(conn, "SELECT * FROM exercices_comptables WHERE id_exercice = ?", (id_exercice,))

def societe_archivee(conn, id_societe):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT archive FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
    return bool(ligne and ligne[0])

def etat_exercice(conn, id_exercice):
    """Documentation retirée de la version publique."""
    ex = exercice(conn, id_exercice)
    journal = lignes_journal(conn, id_exercice) if ex else []
    resultat = {'etat': 'inconnu', 'exercice': ex, 'journal': journal, 'verrouillage': None, 'arrete': None}
    if ex is None:
        return resultat
    for ligne in journal:
        if ligne['geste'] == 'verrouillage':
            resultat['verrouillage'] = ligne
        elif ligne['geste'] == 'arrete':
            resultat['arrete'] = ligne
    if ex['statut'] != 'clos':
        resultat['etat'] = ex['statut'] if ex['statut'] in ('ouvert', 'a_verifier') else 'inconnu'
        return resultat
    dernier = journal[-1]['geste'] if journal else None
    resultat['etat'] = {'verrouillage': 'verrouille', 'arrete': 'arrete'}.get(dernier, 'herite')
    return resultat

def regime_en_vigueur(conn, id_societe, aujourdhui=None):
    """Documentation retirée de la version publique."""
    from db.faits_declares import _regime
    with lignes_nommees(conn):
        valeurs = _regime(conn, id_societe, aujourdhui)
    return valeurs[0] if valeurs else ''

def profil_entite(conn, id_societe, aujourdhui=None):
    """Documentation retirée de la version publique."""
    from db.faits_declares import _famille
    from db.registre_cpt import _est_sci
    regime = regime_en_vigueur(conn, id_societe, aujourdhui)
    famille = _famille(regime)
    if famille == 'is':
        return 'societe_is'
    if famille == 'bic':
        return 'exploitant'
    if famille in ('ir', 'ir_2072', 'micro_foncier'):
        ligne = conn.execute("SELECT forme_juridique FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
        return 'sci_ir' if ligne and _est_sci(ligne[0]) else None
    return None

def profil_de_l_exercice(conn, id_exercice, aujourdhui=None):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT profil FROM cpt_journal_clotures WHERE id_exercice = ? ORDER BY id DESC LIMIT 1",
                         (id_exercice,)).fetchone()
    if ligne:
        return ligne[0]
    ex = exercice(conn, id_exercice)
    return profil_entite(conn, ex['id_societe'], aujourdhui) if ex else None

def exercice_suivant(conn, ex):
    """Documentation retirée de la version publique."""
    from db.balance_importee import exercice_suivant as suivant
    with lignes_nommees(conn):
        return suivant(conn, ex)

def fin_periode_suivante(conn, ex):
    """Documentation retirée de la version publique."""
    from db.garde_exercice_clos import _ajouter_mois
    suivant = exercice_suivant(conn, ex)
    if suivant:
        return suivant['date_fin']
    fin = date.fromisoformat(ex['date_fin'])
    plus_douze = _ajouter_mois(fin, 12)
    if (fin + timedelta(days=1)).day == 1:
        return plus_douze.replace(day=calendar.monthrange(plus_douze.year, plus_douze.month)[1]).isoformat()
    return plus_douze.isoformat()

def exercice_de_correction(conn, id_exercice):
    """Documentation retirée de la version publique."""
    ex = exercice(conn, id_exercice)
    if ex is None:
        return None
    return une(conn, "SELECT * FROM exercices_comptables WHERE id_societe = ? AND statut = 'ouvert' "
                     "AND COALESCE(archive, 0) = 0 AND date_debut > ? ORDER BY date_debut, id_exercice LIMIT 1",
               (ex['id_societe'], ex['date_fin']))

def _obstacle(code, raison, suite=' : le verrou ne se lève plus.', issue=None, levable=False):
    return Obstacle(code, raison, raison + suite, issue, levable)

def obstacles_levee(conn, id_exercice, aujourdhui, id_societe=None):
    """Documentation retirée de la version publique."""
    ex = exercice(conn, id_exercice)
    if (ex is None or ex.get('archive') or (id_societe is not None and ex['id_societe'] != id_societe)
            or societe_archivee(conn, ex['id_societe'])):
        return [_obstacle('pas_verrouille', "Exercice introuvable pour cette entité.", '',
                          ('Comptes et exercices', 'comptabilite.socle_comptes_exercices', {}), True)]
    if ex['statut'] != 'clos':
        return [_obstacle('pas_verrouille', "Cet exercice n'est pas verrouillé : rien à lever.", '', None, True)]
    journal = lignes_journal(conn, id_exercice)
    if not journal:
        return [_obstacle('herite', "Exercice « clos » avant la procédure de verrouillage : il ne se rouvre pas.", '')]
    arrete = next((ligne for ligne in journal if ligne['geste'] == 'arrete'), None)
    if arrete:
        return [_obstacle('arrete', f"Comptes arrêtés le {fr(arrete['date_arrete'])}")]

    for etape in (lambda: _refus_propres(conn, ex, aujourdhui), lambda: _posterieur_definitif(conn, ex, aujourdhui),
                  lambda: _obstacle_depose(conn, ex), lambda: _posterieur_levable(conn, ex)):
        trouves = etape()
        if trouves:
            return trouves
    return []

def _obstacle_depose(conn, ex):
    """Documentation retirée de la version publique."""
    liste = ', '.join(f"'{n}'" for n in NATURES_ANNUELLES)
    depot = une(conn, "SELECT * FROM declarations_deposees WHERE id_societe = ? AND archive = 0 AND nature IN (" + liste
                + ") AND periode_debut <= ? AND periode_fin >= ? ORDER BY periode_debut, nature, id LIMIT 1",
                (ex['id_societe'], ex['date_fin'], ex['date_debut']))
    if not depot:
        return []
    raison = (f"Déclaration enregistrée comme déposée ({depot['nature']} du {fr(depot['periode_debut'])} au "
              f"{fr(depot['periode_fin'])}, déposée le {fr(depot['date_depot'])})")
    return [_obstacle('depose', raison,
                      " : le verrou ne se lève plus. Si ce dépôt a été saisi par erreur, archivez-le dans "
                      "« Déclarations déposées ».",
                      ('Déclarations déposées', 'comptabilite.declarations_deposees_vue', {'id_societe': ex['id_societe']}))]

def _lien_posterieur(ex, posterieur):
    periode = f"L'exercice du {fr(posterieur['date_debut'])} au {fr(posterieur['date_fin'])}, postérieur"
    issue = ('Exercice postérieur', 'comptabilite.exercice_cloture',
             {'id_societe': ex['id_societe'], 'id_exercice': posterieur['id_exercice']})
    return periode, issue

def _posterieurs_clos(conn, ex, ordre):
    """Documentation retirée de la version publique."""
    return lire(conn, "SELECT * FROM exercices_comptables WHERE id_societe = ? AND statut = 'clos' "
                      "AND COALESCE(archive, 0) = 0 AND date_debut > ? ORDER BY date_debut " + ordre + ", id_exercice",
                (ex['id_societe'], ex['date_fin']))

def _posterieur_definitif(conn, ex, aujourdhui):
    """Documentation retirée de la version publique."""
    for posterieur in _posterieurs_clos(conn, ex, 'ASC'):
        journal = lignes_journal(conn, posterieur['id_exercice'])
        if (not journal or any(ligne['geste'] == 'arrete' for ligne in journal)
                or _refus_propres(conn, posterieur, aujourdhui)):
            periode, issue = _lien_posterieur(ex, posterieur)
            return [_obstacle('posterieur_definitif', periode + ', est clos sans pouvoir se rouvrir',
                              ' : ce verrou ne se lève plus.', issue)]
    return []

def _posterieur_levable(conn, ex):
    """Documentation retirée de la version publique."""
    posterieurs = _posterieurs_clos(conn, ex, 'DESC')
    if not posterieurs:
        return []
    periode, issue = _lien_posterieur(ex, posterieurs[0])
    return [_obstacle('posterieur', periode + ', est verrouillé', " : levez d'abord son verrou.", issue, True)]

def _refus_propres(conn, ex, aujourdhui):
    """Documentation retirée de la version publique."""
    id_exercice = ex['id_exercice']
    fin_suivante = fin_periode_suivante(conn, ex)
    if aujourdhui > fin_suivante:
        return [_obstacle('delai', f"L'exercice suivant est fini depuis le {fr(fin_suivante)} (art. 1031-4 du plan "
                                   "comptable)")]
    suivant = exercice_suivant(conn, ex)
    balance = une(conn, "SELECT importee_le FROM balance_importee WHERE id_exercice = ? AND nature = 'cloture' "
                        "ORDER BY id LIMIT 1", (id_exercice,))
    if balance is None and suivant:
        balance = une(conn, "SELECT importee_le FROM balance_importee WHERE id_exercice = ? AND nature = 'ouverture' "
                            "ORDER BY id LIMIT 1", (suivant['id_exercice'],))
    if balance:
        return [_obstacle('balance', "Une balance de clôture de cet exercice, ou d'ouverture de l'exercice suivant, est "
                                     f"enregistrée (le {fr(str(balance['importee_le'])[:10])})")]
    if suivant:
        nouveaux = une(conn, "SELECT date_ecriture FROM cpt_ecritures WHERE id_exercice = ? AND origine = 'a_nouveaux' "
                             "ORDER BY id_ecriture LIMIT 1", (suivant['id_exercice'],))
        if nouveaux:
            return [_obstacle('a_nouveaux', "Des à-nouveaux sont saisis dans l'exercice suivant (écriture du "
                                            f"{fr(nouveaux['date_ecriture'])})")]
    return []

def _texte_ex(conn, id_exercice):
    cible = exercice_de_correction(conn, id_exercice)
    if cible is None:
        ex = exercice(conn, id_exercice)
        a_verifier = ex and une(conn, "SELECT 1 AS ok FROM exercices_comptables WHERE id_societe = ? AND statut = 'a_verifier' "
                                      "AND COALESCE(archive, 0) = 0 AND date_debut > ? LIMIT 1",
                                (ex['id_societe'], ex['date_fin']))
        if a_verifier:
            return ("dans l'exercice suivant, à passer à « ouvert » dans « Comptes et exercices » (il est « à vérifier » : "
                    "aucun exercice ouvert après celui-ci)")
        return "dans l'exercice suivant, à créer dans « Comptes et exercices » (aucun exercice ouvert après celui-ci)"
    return f"dans l'exercice du {fr(cible['date_debut'])} au {fr(cible['date_fin'])} (le plus ancien exercice ouvert)"

def texte_correction(profil, ex_texte):
    """Documentation retirée de la version publique."""
    from db.registre_cpt import _CORRECTION_ANC_2022_06
    credit_778 = _CORRECTION_ANC_2022_06['67']
    debit_678 = _CORRECTION_ANC_2022_06['77']
    if profil == 'sci_ir':
        return ("Le revenu foncier se corrige sur l'année touchée : 2072 rectificative et déclaration de chaque associé, "
                "voir le cabinet. Dans les comptes, tenus en partie double par choix, la correction est une écriture "
                f"neuve {ex_texte}, avec la date de survenance dans son libellé ; elle ne change pas l'impôt de cette "
                "année-là.")
    if profil in ('societe_is', 'exploitant'):
        declaration = 'La 2031' if profil == 'exploitant' else 'La déclaration'
        return (f"Une erreur découverte depuis se corrige par une écriture NEUVE {ex_texte}, avec la date de survenance "
                f"dans son libellé : {credit_778} pour un produit oublié ou une charge comptée en trop, {debit_678} pour "
                "une charge oubliée ou un produit compté en trop. Le logiciel ne passe aucune écriture lui-même. "
                f"{declaration} de l'exercice d'origine se rectifie à part : voir le cabinet. Compte par nature (706) "
                "pour un petit produit oublié : à confirmer avec votre cabinet.")
    return ("Une erreur découverte depuis se corrige par une écriture neuve " + ex_texte + ", avec la date de survenance "
            "dans son libellé ; la déclaration de l'exercice d'origine se rectifie à part : voir le cabinet.")

def aujourdhui_defaut():
    """Documentation retirée de la version publique."""
    return date.today().isoformat()

TEXTE_T7 = ("Exercice du {debut} au {fin} : à vérifier — restauration. La restauration du {date} l'a fait revenir en "
            "arrière ({raison}). Aucune écriture ne peut y être saisie pour l'instant.\n"
            "Pour en sortir : page Sauvegardes, « Exercices à vérifier ». {sortie}")

TEXTE_T7_ECART = ("Exercice du {debut} au {fin} : à vérifier — restauration. Le {date}, au démarrage, le logiciel a constaté "
                  "qu'il était revenu en arrière ({raison}). Aucune écriture ne peut y être saisie pour l'instant.\n"
                  "Pour en sortir : page Sauvegardes, « Exercices à vérifier ». {sortie}")

SORTIE_T7 = "Verrouillez-le de nouveau, ou confirmez sa réouverture en écrivant pourquoi."
SORTIE_T7_ECRITURES = ("Confirmez sa réouverture, en écrivant pourquoi, pour y saisir de nouveau les écritures perdues ; "
                       "vous le verrouillerez ensuite de nouveau.")

def raisons_en_texte(entree):
    """Documentation retirée de la version publique."""
    raisons = entree.get('raisons') or {}
    textes = []
    rang = raisons.get('rang')
    if rang:
        textes.append({'verrouille': 'il était verrouillé', 'arrete': 'ses comptes étaient arrêtés'}.get(
            rang.get('etat'), 'il était clos'))
    depot = raisons.get('depot')
    if depot:
        for perdu in depot.get('depots') or [{}]:
            if perdu.get('nature') and perdu.get('date_depot'):
                textes.append(f"la déclaration {perdu['nature']} déposée le {fr(perdu['date_depot'])} a disparu")
            else:
                textes.append("une déclaration annuelle déposée a disparu")
    ecritures = raisons.get('ecritures') or []
    if ecritures:
        n = len(ecritures)
        textes.append("1 écriture validée a été perdue" if n == 1 else f"{n} écritures validées ont été perdues")
    return textes

def date_restauration_fr(entree):
    """Documentation retirée de la version publique."""
    brut = str(entree.get('date_restauration') or '')[:10]
    return fr(brut) if len(brut) == 10 else brut

def a_verifier_restauration(conn, id_exercice):
    """Documentation retirée de la version publique."""
    from db.retours_restauration import lire_etat
    try:
        entrees = lire_etat(conn)
    except sqlite3.Error:
        return None
    if not entrees:
        return None
    for entree in entrees:
        if entree.get('id_exercice') == id_exercice:
            return entree
    sans_id = [entree for entree in entrees if not entree.get('id_exercice')]
    ex = exercice(conn, id_exercice) if sans_id else None
    if ex is None:
        return None
    for entree in sans_id:
        if (entree.get('id_societe'), entree.get('date_debut'), entree.get('date_fin')) == (
                ex['id_societe'], ex['date_debut'], ex['date_fin']):
            return entree
    return None

def texte_a_verifier(entree):
    """Documentation retirée de la version publique."""
    modele = TEXTE_T7_ECART if entree.get('origine') == 'ecart_demarrage' else TEXTE_T7
    return modele.format(debut=fr(entree['date_debut']), fin=fr(entree['date_fin']), date=date_restauration_fr(entree),
                           raison=' ; '.join(raisons_en_texte(entree)),
                           sortie=SORTIE_T7_ECRITURES if (entree.get('raisons') or {}).get('ecritures') else SORTIE_T7)

def message_si_verrouille(conn, id_exercice, aujourdhui=None, restauration=True):
    """Documentation retirée de la version publique."""
    if restauration:
        a_verifier = a_verifier_restauration(conn, id_exercice)
        if a_verifier:
            return texte_a_verifier(a_verifier)
    if etat_exercice(conn, id_exercice)['etat'] not in ('verrouille', 'arrete'):
        return None
    return message_exercice_verrouille(conn, id_exercice, aujourdhui, restauration=restauration)

def message_exercice_verrouille(conn, id_exercice, aujourdhui=None, restauration=True):
    """Documentation retirée de la version publique."""
    if restauration:
        a_verifier = a_verifier_restauration(conn, id_exercice)
        if a_verifier:
            return texte_a_verifier(a_verifier)
    etat = etat_exercice(conn, id_exercice)
    if etat['etat'] not in ('verrouille', 'arrete', 'herite'):
        return None
    ex = etat['exercice']
    periode = f"exercice du {fr(ex['date_debut'])} au {fr(ex['date_fin'])}"
    jour = aujourdhui or aujourdhui_defaut()
    if etat['etat'] == 'herite':
        tete = "Exercice clos (avant la procédure de verrouillage) : il ne se rouvre pas."
    elif etat['etat'] == 'arrete':
        tete = f"Comptes arrêtés le {fr(etat['arrete']['date_arrete'])} ({periode}) : l'exercice ne se rouvre pas."
    else:
        verrou = etat['verrouillage']
        quand = fr(verrou['horodatage'][:10])
        obstacles = obstacles_levee(conn, id_exercice, jour)
        if obstacles and obstacles[0].code == 'posterieur':
            tete = f"Saisie verrouillée le {quand} ({periode}) ; {obstacles[0].message}"
        elif obstacles:
            tete = (f"Saisie verrouillée le {quand} ({periode}) ; le verrou ne se lève plus : {obstacles[0].raison}.")
        else:
            tete = (f"Saisie verrouillée le {quand} ({periode}) : aucune écriture ne peut y entrer. Pour y corriger une "
                    "écriture, deux issues : « Lever le verrou » sur la page de l'exercice (motif obligatoire), tant que "
                    "les comptes ne sont ni arrêtés ni déposés ; ou corriger dans l'exercice ouvert.")
    corps = texte_correction(profil_de_l_exercice(conn, id_exercice, jour), _texte_ex(conn, id_exercice))
    return tete + ' ' + corps
