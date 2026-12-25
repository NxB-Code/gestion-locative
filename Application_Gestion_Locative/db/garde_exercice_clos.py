"""Documentation retirée de la version publique."""
import calendar
import re
from datetime import date, timedelta

from db.declarations_deposees import date_fr, date_iso, deposees_pour, libelle_periode
from db.fiscal._commun import euros_fr
from db.fiscal.encaissements import charger_paiements, paiements_datees_du_flux

_EXERCICE_CLOS = ("SELECT date_fin FROM exercices_comptables WHERE id_societe = ? AND statut = 'clos' "
                  "AND COALESCE(archive, 0) = 0 AND date_debut <= ? AND date_fin >= ?")

def annees_exercices_clos_touchees(conn, id_transaction):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import regime_effectif
    ligne = conn.execute(
        "SELECT f.id_transaction, f.mois_facturation, f.total_encaisse_reel, f.date_encaissement, "
        "f.remise_base, f.remise_taxe, f.date_remise, s.* "
        "FROM flux_financiers f JOIN locataires l ON l.id_locataire = f.id_locataire "
        "JOIN biens b ON b.id_bien = l.id_bien_affecte JOIN societes s ON s.id_societe = b.id_societe "
        "WHERE f.id_transaction = ?", (id_transaction,)).fetchone()
    if ligne is None or not ligne['id_societe']:
        return [], None
    id_societe = ligne['id_societe']
    mois = str(ligne['mois_facturation'] or '')
    jetons = set(re.split(r'[^A-Z0-9]+', regime_effectif(ligne).upper()))
    par_periode = bool(jetons & {'IS', 'BIC'})
    par_paiement = bool(jetons & {'IR', '2072', '2044'})
    if not par_periode and not par_paiement:
        par_periode = par_paiement = True
    annees = set()
    if par_paiement:
        flux = {cle: ligne[cle] for cle in ('id_transaction', 'mois_facturation', 'total_encaisse_reel',
                                            'date_encaissement')}
        banque, details = charger_paiements([id_transaction])
        _source, par_date, _motif = paiements_datees_du_flux(flux, banque, details)
        for date_iso in par_date:
            if conn.execute(_EXERCICE_CLOS + " LIMIT 1", (id_societe, date_iso, date_iso)).fetchone():
                annees.add(date_iso[:4])
    if par_periode and re.match(r'^\d{4}-\d{2}$', mois):
        for exercice in conn.execute(_EXERCICE_CLOS, (id_societe, mois + '-31', mois + '-01')).fetchall():
            annees.add(str(exercice['date_fin'])[:4])

    if (par_periode and int(ligne['remise_base'] or 0) + int(ligne['remise_taxe'] or 0) > 0
            and re.match(r'^\d{4}-\d{2}-\d{2}', str(ligne['date_remise'] or ''))):
        jour = str(ligne['date_remise'])[:10]
        for exercice in conn.execute(_EXERCICE_CLOS, (id_societe, jour, jour)).fetchall():
            annees.add(str(exercice['date_fin'])[:4])
    return sorted(annees), ligne['nom_societe']

def paques(annee):
    """Documentation retirée de la version publique."""
    a, b, c = annee % 19, annee // 100, annee % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * el) // 451
    mois = (h + el - 7 * m + 114) // 31
    jour = (h + el - 7 * m + 114) % 31 + 1
    return date(annee, mois, jour)

def jours_feries(annee):
    """Documentation retirée de la version publique."""
    paques_ = paques(annee)
    return {date(annee, 1, 1), paques_ + timedelta(days=1), date(annee, 5, 1), date(annee, 5, 8),
            paques_ + timedelta(days=39), paques_ + timedelta(days=50), date(annee, 7, 14), date(annee, 8, 15),
            date(annee, 11, 1), date(annee, 11, 11), date(annee, 12, 25)}

def est_jour_ouvre(jour):
    """Documentation retirée de la version publique."""
    return jour.weekday() < 5 and jour not in jours_feries(jour.year)

def jour_ouvre_suivant(jour):
    """Documentation retirée de la version publique."""
    while not est_jour_ouvre(jour):
        jour += timedelta(days=1)
    return jour

def jour_ouvre_apres(jour, rang):
    """Documentation retirée de la version publique."""
    trouves = 0
    while trouves < rang:
        jour += timedelta(days=1)
        if est_jour_ouvre(jour):
            trouves += 1
    return jour

def _ajouter_mois(jour, nombre):
    """Documentation retirée de la version publique."""
    annee, mois = divmod(jour.year * 12 + jour.month - 1 + nombre, 12)
    mois += 1
    return date(annee, mois, min(jour.day, calendar.monthrange(annee, mois)[1]))

_NATURES_DATEES = ('2072', '2044', '2042', '2042-C-PRO', '2065', '2031')
_NATURES_IR = ('2072', '2044', '2042', '2042-C-PRO')

def _verifier_nature(nature):
    if nature not in _NATURES_DATEES:
        raise ValueError(f"nature sans date limite en EC-1a : {nature!r} (la TVA vient en EC-1d)")

def date_limite_depot(nature, periode_debut, periode_fin):
    """Documentation retirée de la version publique."""
    _verifier_nature(nature)
    annee = int(periode_fin[:4])
    if nature in ('2044', '2042', '2042-C-PRO'):
        return jour_ouvre_apres(date(annee + 1, 4, 1), 2).isoformat()
    if nature == '2065' and periode_fin[5:] != '12-31':
        return jour_ouvre_suivant(_ajouter_mois(date.fromisoformat(periode_fin), 3)).isoformat()
    return jour_ouvre_apres(date(annee + 1, 5, 1), 2).isoformat()

def fin_reprise(nature, periode_debut, periode_fin):
    """Documentation retirée de la version publique."""
    _verifier_nature(nature)
    return date(int(periode_fin[:4]) + 3, 12, 31).isoformat()

def fin_reclamation(nature, periode_debut, periode_fin):
    """Documentation retirée de la version publique."""
    _verifier_nature(nature)
    return None if nature == '2065' else fin_reprise(nature, periode_debut, periode_fin)

ETAT_PRESCRITE, ETAT_DEPOSEE, ETAT_PRESUMEE = 'prescrite', 'deposee', 'presumee'
SENS_TRESOR, SENS_CONTRIBUABLE, SENS_INCONNU = 'tresor', 'contribuable', 'inconnu'

def exercice_clos_contient(conn, id_societe, jour):
    """Documentation retirée de la version publique."""
    return bool(conn.execute(_EXERCICE_CLOS + " LIMIT 1", (id_societe, jour, jour)).fetchone())

_exercice_clos_contient = exercice_clos_contient

def _au_dessus_du_plancher(fait):
    """Documentation retirée de la version publique."""
    reprise = fait.get('mois_reprise')
    return not reprise or str(fait['date'])[:7] >= str(reprise)[:7]

def _cle_fait(fait):
    return (tuple(fait['origine']), fait['nature'], fait['date'])

def _regrouper(faits_avant, faits_apres):
    """Documentation retirée de la version publique."""
    groupes = {}
    for cote, faits in (('avant', faits_avant), ('apres', faits_apres)):
        for fait in faits:
            groupe = groupes.setdefault((fait['id_societe'], fait['nature'], tuple(fait['periode'])),
                                        {'avant': {}, 'apres': {}})
            entree = groupe[cote].setdefault(_cle_fait(fait), [0, True, fait])
            entree[0] += int(fait['montant_centimes']) if fait.get('montant_connu', True) else 0
            entree[1] = entree[1] and bool(fait.get('montant_connu', True))
    return groupes

def declarations_touchees(conn, faits_avant, faits_apres, aujourdhui):
    """Documentation retirée de la version publique."""
    aujourdhui = date_iso(aujourdhui)
    touchees = []
    for (id_societe, nature, periode), groupe in _regrouper(faits_avant, faits_apres).items():
        avant, apres = groupe['avant'], groupe['apres']
        delta = sum(e[0] for e in apres.values()) - sum(e[0] for e in avant.values())
        changes = [(avant.get(i), apres.get(i)) for i in set(avant) | set(apres)
                   if (avant.get(i) or [None, None])[:2] != (apres.get(i) or [None, None])[:2]]
        inconnu = any((a and not a[1]) or (b and not b[1]) for a, b in changes)
        if delta == 0 and not inconnu:
            continue
        debut, fin = periode
        limite = date_limite_depot(nature, debut, fin)
        reprise = fin_reprise(nature, debut, fin)
        info = {'id_societe': id_societe, 'nature': nature, 'periode': (debut, fin), 'delta_centimes': delta,
                'montant_connu': not inconnu,
                'sens': (SENS_INCONNU if inconnu else SENS_TRESOR if delta > 0 else SENS_CONTRIBUABLE),
                'date_depot': None, 'date_estimee': None, 'id_depot': None, 'date_limite': limite,
                'limite_passee': aujourdhui > limite, 'fin_reprise': reprise, 'fin_reclamation': fin_reclamation(nature, debut, fin)}
        if aujourdhui > reprise:
            info.update(etat=ETAT_PRESCRITE, date=reprise)
        else:
            deposes = deposees_pour(conn, id_societe, nature, debut, fin)
            if deposes:
                info.update(etat=ETAT_DEPOSEE, date=deposes[0]['date_depot'], date_depot=deposes[0]['date_depot'],
                            date_estimee=bool(deposes[0]['date_estimee']), id_depot=deposes[0]['id'])
            else:

                eligibles = [(x, y) for x, y in changes if _au_dessus_du_plancher((x or y)[2])]
                faits_eligibles = [(x or y)[2] for x, y in eligibles]
                if faits_eligibles and (aujourdhui > limite or any(
                        _exercice_clos_contient(conn, id_societe, f['date']) for f in faits_eligibles)):
                    delta_eligible = sum((y[0] if y else 0) - (x[0] if x else 0) for x, y in eligibles)
                    inconnu_eligible = any((x and not x[1]) or (y and not y[1]) for x, y in eligibles)
                    if delta_eligible == 0 and not inconnu_eligible:
                        continue
                    info.update(etat=ETAT_PRESUMEE, date=limite, delta_centimes=delta_eligible,
                                montant_connu=not inconnu_eligible,
                                sens=(SENS_INCONNU if inconnu_eligible else
                                      SENS_TRESOR if delta_eligible > 0 else SENS_CONTRIBUABLE))
                else:
                    continue
        touchees.append(info)
    return sorted(touchees, key=lambda t: (t['id_societe'], t['nature'], t['periode']))

def toutes_prescrites(touchees):
    """Documentation retirée de la version publique."""
    return bool(touchees) and all(t['etat'] == ETAT_PRESCRITE for t in touchees)

REPONSE_DEJA_COMPTE, REPONSE_PLUS_EXACTE = 'deja_compte', 'plus_exacte'
REPONSE_NE_SAIT_PAS, REPONSE_PAS_DEPOSEE = 'ne_sait_pas', 'pas_deposee'
SUITE_RECTIFICATIVE_DUE, SUITE_RECLAMATION_POSSIBLE = 'rectificative_due', 'reclamation_possible'
SUITE_RATTRAPAGE, SUITE_A_VERIFIER_CABINET, SUITE_LIBRE = 'rattrapage', 'a_verifier_cabinet', 'libre'

def question_de(touche):
    """Documentation retirée de la version publique."""
    if touche['etat'] == ETAT_PRESCRITE:
        return None
    sens = touche['sens']
    if sens == SENS_TRESOR:
        question = "La déclaration comptait-elle déjà ce montant ?"
        choix = [(REPONSE_PLUS_EXACTE, "Non : elle l'avait oublié"), (REPONSE_DEJA_COMPTE, "Oui : je mets le logiciel à jour")]
    elif sens == SENS_CONTRIBUABLE:
        question = "La déclaration comptait-elle ce montant que vous retirez ?"
        choix = [(REPONSE_PLUS_EXACTE, "Oui : elle était trop haute"), (REPONSE_DEJA_COMPTE, "Non : je mets le logiciel à jour")]
    else:
        question = "Le montant de ce changement n'est pas connu : la déclaration est à vérifier par le cabinet."
        choix = []

    choix.append((REPONSE_NE_SAIT_PAS, "Compris : à vérifier par le cabinet" if sens == SENS_INCONNU else "Je ne sais pas"))
    if touche['etat'] == ETAT_PRESUMEE:
        choix.append((REPONSE_PAS_DEPOSEE, "Pas encore déposée"))
    return {'question': question, 'choix': choix}

def suite_pour(touche, reponse):
    """Documentation retirée de la version publique."""
    if touche['etat'] == ETAT_PRESCRITE:
        return None
    if not reponse:
        return None
    permises = {code for code, _ in question_de(touche)['choix']}
    if reponse not in permises:
        raise ValueError(f"réponse {reponse!r} impossible pour cette déclaration")
    if reponse == REPONSE_NE_SAIT_PAS:
        return SUITE_A_VERIFIER_CABINET
    if reponse == REPONSE_PAS_DEPOSEE:
        return SUITE_LIBRE
    if reponse == REPONSE_DEJA_COMPTE:
        return SUITE_RATTRAPAGE
    return SUITE_RECTIFICATIVE_DUE if touche['sens'] == SENS_TRESOR else SUITE_RECLAMATION_POSSIBLE

TEXTE_PRESCRITE = ("Période prescrite : plus aucune rectification ni réclamation sur l'impôt de cette période. "
                   "Si un déficit né de cette période est encore reporté, il reste contrôlable dans la limite du "
                   "reliquat : voir le cabinet.")
TEXTE_RATTRAPAGE_AJOUT = ("Logiciel mis à jour ; la déclaration déposée reste juste (elle comptait déjà ce montant). "
                          "Rien à déposer ; à confirmer par le cabinet.")
TEXTE_RATTRAPAGE_RETRAIT = ("Logiciel mis à jour ; la déclaration déposée reste juste (elle ne comptait pas ce montant). "
                            "Rien à déposer ; à confirmer par le cabinet.")
MENTION_PROROGATION = "la prorogation de l'année n'est pas connue du logiciel"
_INTERET_IR = ("Déposée avant toute demande ou tout contrôle de l'administration, pour une erreur non intentionnelle, "
               "l'intérêt de retard est réduit de moitié si le supplément d'impôt est payé au plus tard à la date "
               "limite de l'avis d'imposition (art. 1727 V CGI) ; la majoration de 10 % de l'art. 1758 A ne "
               "s'applique pas.")
_INTERET_IS = ("Déposée avant toute demande ou tout contrôle de l'administration, pour une erreur non intentionnelle, "
               "l'intérêt de retard est réduit de moitié si les droits sont payés avec la rectificative "
               "(art. 1727 V CGI).")
_RECLAMATION_2065 = ("Vous POUVEZ réclamer, au plus tard le 31/12 de la 2e année suivant le dernier versement de l'IS "
                     "de cet exercice (en général le solde) ; si la société était déficitaire, le déficit reportable "
                     "augmente, sans date certaine : voir le cabinet.")

_ASSOCIES_2072 = ", puis la 2042 (et 2044) de chaque associé est à corriger"
_REPORT_2031 = " ; la 2042-C-PRO est alors à corriger dans le même délai"
_NATURES_INTERET_IR = _NATURES_IR + ('2031',)
_ETIQUETTES = {'2042': '2042 (case 4BE)'}
TEXTE_PAS_DEPOSEE = ("Déclaration non déposée à ce jour : pensez à saisir son dépôt dans « Déclarations déposées » dès "
                     "qu'elle l'est.")

def _intitule(touche):
    """Documentation retirée de la version publique."""
    debut, fin = touche['periode']
    etiquette = _ETIQUETTES.get(touche['nature'], touche['nature'])
    if touche['nature'] in ('2065', '2031'):
        return f"{etiquette} de l'exercice clos le {date_fr(fin)}"
    return f"{etiquette} des revenus de {fin[:4]}"

def _segment_depot(touche):
    """Documentation retirée de la version publique."""
    if touche['etat'] == ETAT_DEPOSEE:
        return (f"date estimée le {date_fr(touche['date_depot'])}" if touche['date_estimee']
                else f"déposée le {date_fr(touche['date_depot'])}")
    limite = date_fr(touche['date_limite'])
    if touche['limite_passee']:
        return f"dépôt non saisi, date limite légale passée le {limite} ({MENTION_PROROGATION})"
    return f"dépôt non saisi, exercice clos, date limite légale le {limite} ({MENTION_PROROGATION})"

def texte_suite(touche, reponse=None):
    """Documentation retirée de la version publique."""
    if touche['etat'] == ETAT_PRESCRITE:
        return TEXTE_PRESCRITE
    if not reponse:
        raise ValueError("texte_suite : la réponse du bailleur est obligatoire (la question se pose avant le texte)")
    suite = suite_pour(touche, reponse)
    sens = touche['sens']
    if suite == SUITE_RATTRAPAGE:
        return TEXTE_RATTRAPAGE_AJOUT if sens == SENS_TRESOR else TEXTE_RATTRAPAGE_RETRAIT
    if suite == SUITE_LIBRE:
        return TEXTE_PAS_DEPOSEE
    debut = f"{_intitule(touche)} {_segment_depot(touche)}"
    if sens == SENS_INCONNU:

        if touche['fin_reclamation'] is None:
            delai = " (délai de réclamation : voir le cabinet)"
        else:
            delai = f", de préférence avant le {date_fr(touche['fin_reclamation'])} (délai de réclamation, le plus court)"
        return f"{debut} : le montant de ce changement n'est pas connu. À vérifier par le cabinet{delai}."
    montant = euros_fr(abs(touche['delta_centimes']))
    if suite == SUITE_A_VERIFIER_CABINET:

        base = (f"{debut} : ce changement {'AJOUTE' if sens == SENS_TRESOR else 'RETIRE'} {montant}. Le logiciel ne sait pas "
                "si la déclaration déposée le comptait : à vérifier par le cabinet.")
        if sens == SENS_TRESOR:
            return (f"{base} Si elle ne le comptait pas, une déclaration rectificative est due, au plus tard le "
                    f"{date_fr(touche['fin_reprise'])}.")
        if touche['nature'] == '2065':
            return (f"{base} Si elle le comptait, une réclamation est possible ; son délai dépend du dernier versement de "
                    "l'IS : voir le cabinet.")
        return (f"{base} Si elle le comptait, vous pouvez réclamer, au plus tard le "
                f"{date_fr(touche['fin_reclamation'])}.")
    if sens == SENS_TRESOR:
        if touche['nature'] == '2072':
            suite_delai = _ASSOCIES_2072
        elif touche['nature'] == '2031':
            suite_delai = _REPORT_2031
        else:
            suite_delai = ""
        interet = _INTERET_IR if touche['nature'] in _NATURES_INTERET_IR else _INTERET_IS
        return (f"{debut} : ce changement AJOUTE {montant}. Une déclaration rectificative est DUE, au plus tard le "
                f"{date_fr(touche['fin_reprise'])}{suite_delai}. {interet}")
    if touche['nature'] == '2065':
        return f"{debut} : ce changement RETIRE {montant}. {_RECLAMATION_2065}"
    return (f"{debut} : ce changement RETIRE {montant}. Vous POUVEZ réclamer, au plus tard le "
            f"{date_fr(touche['fin_reclamation'])}.")
