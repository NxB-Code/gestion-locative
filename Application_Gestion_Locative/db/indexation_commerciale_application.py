"""Documentation retirée de la version publique."""
import hashlib
import json
import re
import sqlite3
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from db.indexation_commerciale import (
    NOMS_INDICES, _journaliser, indice_affiche, lire_pme, lire_references, lire_serie,
)
from db.indexation_commerciale_chaine import (
    M_CADENCE, M_HISTORIQUE, calculer_chaine_commerciale, premiere_echeance, terme_mensuel,
)
from services.refus_metier import RefusMetier

M_EMPREINTE = 'À vérifier : aperçu absent ou modifié depuis son affichage. Rechargez la révision.'
M_RIEN_A_ENREGISTRER = "Aucune échéance à enregistrer : le loyer est à jour."

M_NATURE_LOYER = ("Loyer saisi « TVA comprise », ou nature du loyer à renseigner sur la fiche du bien : l'indexation "
                  "commerciale n'est proposée que pour un loyer saisi hors taxe pour l'instant. Calcul non proposé.")

def _refus_nature_loyer(conn, id_locataire):
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_echeance import A_RENSEIGNER, contexte_tva_du_bien
    from db.tva_nature_loyer import NATURE_HT, NATURE_TTC
    ligne = conn.execute("SELECT id_bien_affecte FROM locataires WHERE id_locataire=?", (id_locataire,)).fetchone()
    if not ligne or not ligne[0]:
        return ''
    fabrique = conn.row_factory
    conn.row_factory = sqlite3.Row
    try:
        contexte = contexte_tva_du_bien(conn, ligne[0])
    finally:
        conn.row_factory = fabrique
    if contexte.nature == NATURE_TTC or (contexte.statut == A_RENSEIGNER and contexte.nature != NATURE_HT):
        return M_NATURE_LOYER
    return ''

M_BAIL_RENOUVELE = ("Bail renouvelé au {date} : les références enregistrées sont celles d'avant. Mettez-les au nouveau bail "
                    "(loyer et indice de base) dans « Références du bail commercial ». D'ici là, aucun loyer indexé n'est calculé.")

M_BAIL_RENOUVELE_INDICE = (
    "Bail renouvelé au {date} : avec l'indice de base enregistré ({indice}), la première indexation tomberait le {premiere}, pas "
    "après ce renouvellement. Si ces références sont celles de l'ancien bail, mettez-les au nouveau bail. Si le nouveau bail cite "
    "bien cet indice, sa première indexation n'est pas calculée pour l'instant : gardez le loyer du bail.")

M_ENTREE = ("Bail commencé le {entree} : avec l'indice de base enregistré ({indice}), la première indexation tomberait le "
            "{premiere}, pas après le début du bail. Vérifiez l'indice de base, et la date d'entrée sur la fiche du locataire. Si le "
            "bail cite bien cet indice, sa première indexation n'est pas calculée pour l'instant : gardez le loyer du bail.")
M_PREMIERE_COURTE = (
    "Première indexation le {premiere}, moins d'un an après le début du bail ({debut}), alors que l'indice varie sur douze mois "
    "depuis l'indice de base enregistré ({indice}) : ce cas n'est pas calculé (article L. 112-1 du Code monétaire et financier). "
    "Vérifiez au bail la date de début, l'indice de base et la date d'indexation. Si tout est juste, gardez le loyer du bail et "
    "faites examiner la clause.")
M_ENTREE_ABSENTE = ("Date d'entrée absente ou illisible sur la fiche du locataire : saisissez-la. Sans elle, rien ne dit si la première "
                    "indexation vient au moins un an après le début du bail, et aucun loyer indexé n'est calculé.")

M_LOYER_REFERENCES = (
    "Le loyer de la fiche ({fiche} HT par mois) n'est pas celui des références du bail ({base} HT par mois), et aucune indexation "
    "n'est due avant le {premiere}. Si les références sont justes, corrigez « Loyer HC actuel » sur la fiche du locataire ; sinon, "
    "corrigez les « Références du bail commercial ». D'ici là, les loyers sont appelés au montant de la fiche.")
M_LOYER_CHANGE = ("Le loyer de la fiche ({fiche} HT par mois) n'est plus le dernier loyer indexé enregistré ({enregistre} HT, "
                  "au {date}). S'il vient d'un avenant ou d'un nouveau bail, mettez à jour les « Références du bail commercial » ; "
                  "sinon, corrigez « Loyer HC actuel » sur la fiche du locataire. D'ici là, aucun loyer indexé n'est calculé.")
_REMPLACE = "L'indexation remplacera le loyer actuel de la fiche ({fiche} HT par mois) par {terme} HT."

M_LOYER_ANCIEN = _REMPLACE + (" Si la fiche porte pourtant le bon loyer d'aujourd'hui, vérifiez d'abord le loyer d'origine et "
                              "l'indice de base dans les « Références du bail commercial ».")
M_LOYER_REMPLACE = _REMPLACE + (" Si ce loyer actuel vient d'un avenant ou d'un nouveau bail, mettez d'abord les "
                                "références à jour.")
M_LOYERS_CREES = " Loyers déjà créés à un autre montant : {liste}. {geste}"

M_REFAIRE = ("« Refaire l'indexation » remplace {n} par le calcul ci-après : loyer mensuel de {nouveau} HT à compter du {date}, au "
             "lieu de {ancien} HT. Les anciennes lignes restent dans l'historique. Si le loyer de base vient d'un avenant ou d'un "
             "nouveau bail, mettez d'abord aussi l'indice de base à jour : le calcul repart de cet indice.")
NOTE_REMPLACEE = "Remplacée le {jour} : indexation refaite après correction des références ou d'un indice."

_RENOUVELLEMENTS_SIGNES = ('Signé', 'Signe', 'Actif', 'En cours', 'Importé', 'Importe', 'Renouvelé', 'Renouvele', 'Expiré', 'Expire')

def _dernier_renouvellement(conn, id_locataire, aujourd_hui):
    """Documentation retirée de la version publique."""
    jour = aujourd_hui.isoformat()
    marques = ','.join('?' for _ in _RENOUVELLEMENTS_SIGNES)
    dates = [r[0] for r in conn.execute(
        "SELECT substr(date_revision, 1, 10) FROM historique_revisions WHERE id_locataire=? AND indice='Renouvellement' "
        "UNION SELECT substr(date_debut, 1, 10) FROM baux WHERE id_locataire=? AND type_bail='Renouvellement' "
        f"AND statut IN ({marques})", (id_locataire, id_locataire, *_RENOUVELLEMENTS_SIGNES)).fetchall()]
    return max((d for d in dates if d and re.fullmatch(r'\d{4}-\d{2}-\d{2}', d) and d <= jour), default='')

def _refus_renouvellement(references, premiere, renouvele):
    """Documentation retirée de la version publique."""
    if not premiere or premiere > renouvele:
        return ''
    if premiere > f"{int(renouvele[:4]) - 1}{renouvele[4:]}":
        return M_BAIL_RENOUVELE_INDICE.format(
            date=_date_fr(renouvele), premiere=_date_fr(premiere),
            indice=f"{references['indice']} {references['base_trimestre']}-{references['base_annee']}")
    return M_BAIL_RENOUVELE.format(date=_date_fr(renouvele))

def _date_entree(conn, id_locataire):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT substr(date_entree_bail, 1, 10) FROM locataires WHERE id_locataire=?", (id_locataire,)).fetchone()
    entree = (ligne[0] if ligne else '') or ''
    try:
        return date.fromisoformat(entree).isoformat()
    except ValueError:
        return ''

def _refus_entree(references, premiere, entree, renouvele):
    """Documentation retirée de la version publique."""
    if not premiere:
        return ''
    debut = max(entree, renouvele)
    if not debut:
        return M_ENTREE_ABSENTE
    indice = f"{references['indice']} {references['base_trimestre']}-{references['base_annee']}"
    if premiere <= debut:
        return M_ENTREE.format(entree=_date_fr(debut), premiere=_date_fr(premiere), indice=indice)
    if premiere < f"{int(debut[:4]) + 1}{debut[4:]}":
        return M_PREMIERE_COURTE.format(premiere=_date_fr(premiere), debut=_date_fr(debut), indice=indice)
    return ''

def _loyer_de_la_fiche(conn, id_locataire):
    """Documentation retirée de la version publique."""
    from db.loyers import get_montants_appel_locataire
    ligne = conn.execute("SELECT loyer_hc_indexe, loyer_hc_bail FROM locataires WHERE id_locataire=?",
                         (id_locataire,)).fetchone()
    return get_montants_appel_locataire({'loyer_hc_indexe': ligne[0], 'loyer_hc_bail': ligne[1]})[0] if ligne else 0

M_ECART = ("Écart avec le loyer appelé depuis le {debut} : {montant} HT sur {n} mois comparés, en faveur du {sens}. "
           "Signalé seulement : aucun loyer déjà appelé n'est modifié.")
M_ECART_NUL = "Loyer appelé conforme au calcul depuis le {debut} ({n} mois comparés)."
M_ECART_COMPENSE = ("Écarts qui se compensent depuis le {debut} ({n} mois comparés) : {moins} HT appelés en moins, {trop} HT appelés "
                    "en trop. Signalé seulement : aucun loyer déjà appelé n'est modifié.")
M_ECART_AUCUN = "Aucun loyer appelé à comparer depuis le {debut}."
M_PRESCRIPTION = ("Au-delà de 5 ans, prescription possible : {n} mois appelés avant le {limite}, soit {montant} HT "
                  "en faveur du {sens}. Signalé seulement (article 2224 du Code civil).")
M_NON_COMPARES = "Mois non comparés : {liste}."
M_SANS_APPEL = "Mois sans loyer appelé depuis le {debut}, non comptés : {n}."
M_ECART_CADENCE = "Écart avec le loyer appelé : non calculé pour un loyer {cadence}."
M_QUART = ("Le loyer indexé s'écarte de plus d'un quart du prix convenu au bail (article L. 145-39 du Code de commerce) "
           ": une révision peut être demandée.")
R_COURS_DE_MOIS = 'changement de loyer en cours de mois'
R_PRORATA = 'loyer au prorata'
R_FRANCHISE = 'franchise'
_MOIS = ('janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre',
         'décembre')

def lire_loyers_appeles(conn, id_locataire):
    """Documentation retirée de la version publique."""
    lignes = conn.execute(
        "SELECT mois_facturation, loyer_hc_appele, notes_paiement FROM flux_financiers WHERE id_locataire=? "
        "AND mois_facturation != '' AND statut_paiement != 'Annulé' AND COALESCE(archive,0)=0 "
        "ORDER BY mois_facturation", (id_locataire,)).fetchall()
    return [{'mois': m, 'appele': int(a or 0), 'prorata': str(n or '').startswith('Prorata')} for m, a, n in lignes]

def _mois_suivant(mois):
    a, m = int(mois[:4]), int(mois[5:7])
    return f"{a + (m == 12):04d}-{(m % 12) + 1:02d}"

def _limite_5_ans(aujourd_hui):
    try:
        return aujourd_hui.replace(year=aujourd_hui.year - 5)
    except ValueError:
        return aujourd_hui.replace(year=aujourd_hui.year - 5, day=28)

def ecarts_loyer_appele(calculees, appels, aujourd_hui):
    """Documentation retirée de la version publique."""
    if not calculees:
        return None
    debut = calculees[0]['date_effet']
    mois_debut = debut[:7]
    limite = _limite_5_ans(aujourd_hui)
    mois, non_compares, retenus = [], [], set()
    for appel in sorted(appels, key=lambda a: a['mois']):
        m = appel['mois']
        if m < mois_debut:
            continue
        retenus.add(m)
        if any(e['date_effet'][:7] == m and e['date_effet'][8:10] != '01' for e in calculees):
            non_compares.append({'mois': m, 'raison': R_COURS_DE_MOIS})
        elif appel['prorata']:
            non_compares.append({'mois': m, 'raison': R_PRORATA})
        elif appel['appele'] == 0:
            non_compares.append({'mois': m, 'raison': R_FRANCHISE})
        else:
            premier = f"{m}-01"
            juste = next((e['terme_mensuel'] for e in reversed(calculees) if e['date_effet'] <= premier), None)
            if juste is None:
                continue
            mois.append({'mois': m, 'appele': appel['appele'], 'juste': juste, 'ecart': juste - appel['appele']})
    sans_appel = []
    courant, fin = mois_debut, f"{aujourd_hui.year:04d}-{aujourd_hui.month:02d}"
    while courant <= fin:
        if courant not in retenus:
            sans_appel.append(courant)
        courant = _mois_suivant(courant)
    prescrits = [x for x in mois if date(int(x['mois'][:4]), int(x['mois'][5:7]), 1) < limite]
    return {'debut': debut, 'mois': mois, 'total': sum(x['ecart'] for x in mois), 'non_compares': non_compares,
            'sans_appel': sans_appel,
            'prescrits': {'n': len(prescrits), 'total': sum(x['ecart'] for x in prescrits),
                          'limite': limite.isoformat()}}

def depasse_le_quart(loyer_apres, loyer_base):
    """Documentation retirée de la version publique."""
    return 4 * abs(loyer_apres - loyer_base) > loyer_base

def _date_fr(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"

def _mois_fr(mois):
    return f"{_MOIS[int(mois[5:7]) - 1]} {mois[:4]}"

def _sens(montant):
    return 'bailleur' if montant > 0 else 'preneur'

def _textes_ecarts(ecarts):
    """Documentation retirée de la version publique."""
    from helpers import montant_fr
    debut, n, total = _date_fr(ecarts['debut']), len(ecarts['mois']), ecarts['total']
    textes = {}
    if n == 0:
        textes['total'] = M_ECART_AUCUN.format(debut=debut)
    elif total == 0 and any(x['ecart'] for x in ecarts['mois']):
        somme = montant_fr(sum(x['ecart'] for x in ecarts['mois'] if x['ecart'] > 0))
        textes['total'] = M_ECART_COMPENSE.format(debut=debut, n=n, moins=somme, trop=somme)
    elif total == 0:
        textes['total'] = M_ECART_NUL.format(debut=debut, n=n)
    else:
        textes['total'] = M_ECART.format(debut=debut, montant=montant_fr(abs(total)), n=n, sens=_sens(total))
    p = ecarts['prescrits']
    textes['prescription'] = (M_PRESCRIPTION.format(n=p['n'], limite=_date_fr(p['limite']),
                                                    montant=montant_fr(abs(p['total'])), sens=_sens(p['total']))
                              if p['n'] > 0 and p['total'] != 0 else '')
    textes['non_compares'] = (M_NON_COMPARES.format(liste=', '.join(
        f"{_mois_fr(x['mois'])} ({x['raison']})" for x in ecarts['non_compares'])) if ecarts['non_compares'] else '')
    textes['sans_appel'] = (M_SANS_APPEL.format(debut=debut, n=len(ecarts['sans_appel']))
                            if ecarts['sans_appel'] else '')
    return textes

def _cadence(conn, id_locataire):
    """Documentation retirée de la version publique."""
    try:
        lignes = conn.execute("SELECT lower(trim(periodicite_loyer)) FROM baux WHERE id_locataire=?",
                              (id_locataire,)).fetchall()
    except sqlite3.Error:
        return ''
    for (valeur,) in lignes:
        if valeur and valeur != 'mensuelle':
            return valeur
    return ''

def _enregistrees(conn, id_locataire, depuis=None):
    """Documentation retirée de la version publique."""
    lignes = conn.execute(
        "SELECT h.id_revision, h.date_revision, h.nouveau_loyer, p.contenu FROM historique_revisions h "
        "JOIN preuves_revision_commerciale p ON p.id_revision = h.id_revision "
        "WHERE h.id_locataire=? ORDER BY h.date_revision, h.id_revision", (id_locataire,)).fetchall()
    resultat = []
    for id_revision, date_revision, nouveau_loyer, contenu in lignes:
        if depuis and date_revision < depuis:
            continue
        try:
            preuve = json.loads(contenu)
        except ValueError:
            preuve = {}
        if preuve.get('remplacee_le'):
            continue
        resultat.append({'id_revision': id_revision, 'date': date_revision, 'nouveau_loyer': nouveau_loyer,
                         'loyer_apres': preuve.get('loyer_apres')})
    return resultat

def locataires_touches_par_l_indice(conn, indice, trimestre, annee, aujourd_hui):
    """Documentation retirée de la version publique."""
    a_refaire, base = [], []
    for id_locataire, identite, base_trimestre, base_annee in conn.execute(
            "SELECT l.id_locataire, l.identite_complete, c.base_trimestre, c.base_annee "
            "FROM contrats_indexation_commerciale c JOIN locataires l ON l.id_locataire = c.id_locataire "
            "WHERE c.indice = ? AND l.statut_locataire = 'Actif' ORDER BY l.identite_complete", (indice,)).fetchall():
        nom = identite or id_locataire
        if (base_trimestre, base_annee) == (trimestre, annee):
            base.append(nom)
        elif apercu_commercial(conn, id_locataire, aujourd_hui)['historique_discordant']:
            a_refaire.append(nom)
    from db.indexation_garage import garages_touches_par_l_indice
    return tuple(x + y for x, y in zip((a_refaire, base), garages_touches_par_l_indice(conn, indice, trimestre, annee, aujourd_hui)))

def apercu_commercial(conn, id_locataire, aujourd_hui):
    """Documentation retirée de la version publique."""
    references = lire_references(conn, id_locataire)
    serie = lire_serie(conn, references['indice']) if references else []
    pme = lire_pme(conn, id_locataire)
    ligne = conn.execute("SELECT identite_complete FROM locataires WHERE id_locataire=?", (id_locataire,)).fetchone()
    identite = (ligne[0] if ligne and ligne[0] else 'le preneur')
    chaine = calculer_chaine_commerciale(references, serie, pme, aujourd_hui, identite=identite)
    echeances = chaine['echeances']
    debut_references = premiere_echeance(references)
    renouvele = _dernier_renouvellement(conn, id_locataire, aujourd_hui)

    refus_bail = (_refus_renouvellement(references, debut_references, renouvele)
                  or _refus_entree(references, debut_references, _date_entree(conn, id_locataire), renouvele))
    refus_nature = _refus_nature_loyer(conn, id_locataire)
    refus = (refus_bail or chaine['refus'] or next((e['motif'] for e in echeances if e['statut'] == 'refusee'), '')
             or refus_nature)
    enregistrees = _enregistrees(conn, id_locataire, debut_references)
    deja = {e['date'] for e in enregistrees}
    calculees = [e for e in echeances if e['statut'] == 'calculee']
    par_date = {e['date_effet']: e for e in calculees}
    discordant = any(
        par_date.get(r['date']) is None
        or par_date[r['date']]['terme_mensuel'] != r['nouveau_loyer']
        or par_date[r['date']]['loyer_apres'] != r['loyer_apres'] for r in enregistrees)
    fiche = _loyer_de_la_fiche(conn, id_locataire)

    corrigee = discordant and calculees and fiche == calculees[-1]['terme_mensuel']
    if (not refus_bail and not refus_nature and not corrigee and enregistrees
            and fiche != enregistrees[-1]['nouveau_loyer']):
        from helpers import montant_fr
        refus_bail = M_LOYER_CHANGE.format(
            fiche=montant_fr(fiche), enregistre=montant_fr(enregistrees[-1]['nouveau_loyer']),
            date=_date_fr(enregistrees[-1]['date']))
        refus = refus or refus_bail
    a_enregistrer = [] if refus else [e for e in calculees if e['date_effet'] not in deja]
    cadence = _cadence(conn, id_locataire)
    if not refus and not calculees and not cadence and fiche != terme_mensuel(int(references['loyer_base'])):
        from helpers import montant_fr
        refus = refus_bail = M_LOYER_REFERENCES.format(
            fiche=montant_fr(fiche), base=montant_fr(terme_mensuel(int(references['loyer_base']))),
            premiere=_date_fr(debut_references))
    a_refaire = calculees if discordant and not refus and not cadence else []
    texte_refaire = ''
    if a_refaire:
        from helpers import montant_fr
        from services.preparation_fiscale_gestes import pluriel
        texte_refaire = M_REFAIRE.format(
            n=pluriel(len(enregistrees), 'échéance enregistrée', 'échéances enregistrées'),
            nouveau=montant_fr(a_refaire[-1]['terme_mensuel']), date=_date_fr(a_refaire[-1]['date_effet']),
            ancien=montant_fr(enregistrees[-1]['nouveau_loyer']))

    remplace = ''
    if a_enregistrer and not a_refaire and not cadence and fiche != calculees[-1]['terme_mensuel']:
        from db.revision_irl import geste_loyers_deja_crees, rappel_flux_deja_appeles
        from helpers import montant_fr
        dernier = calculees[-1]
        connus = {e['terme_mensuel'] for e in calculees} | {terme_mensuel(int(references['loyer_base']))}
        remplace = (M_LOYER_ANCIEN if fiche in connus else M_LOYER_REMPLACE).format(
            fiche=montant_fr(fiche), terme=montant_fr(dernier['terme_mensuel']))
        crees = rappel_flux_deja_appeles(conn, id_locataire, date.fromisoformat(dernier['date_effet']), fiche,
                                         dernier['terme_mensuel'])['mois']
        if crees:
            remplace += M_LOYERS_CREES.format(liste=', '.join(_mois_fr(m) for m in crees), geste=geste_loyers_deja_crees(
                conn, id_locataire, crees, montant_fr(dernier['terme_mensuel'])))
    contenu = {
        'id_locataire': id_locataire,
        'references': references,
        'refaire': bool(a_refaire),
        'a_enregistrer': [{
            'date_effet': e['date_effet'], 'indice_ancien': e['indice_ancien'], 'indice_nouveau': e['indice_nouveau'],
            'pme': (pme.get(e['date_effet']) or {}).get('statut'), 'loyer_avant': e['loyer_avant'],
            'loyer_apres': e['loyer_apres'], 'terme_mensuel': e['terme_mensuel']} for e in a_refaire or a_enregistrer],
        'enregistrees': [(r['date'], r['nouveau_loyer']) for r in enregistrees],
        'cadence_mensuelle': not cadence,
        'loyer_fiche': fiche,
    }
    empreinte = hashlib.sha256(json.dumps(contenu, sort_keys=True, ensure_ascii=False,
                                          default=str).encode()).hexdigest()

    ecarts = None
    if not refus and not cadence:
        ecarts = ecarts_loyer_appele(calculees, lire_loyers_appeles(conn, id_locataire), aujourd_hui)
        if ecarts is not None:
            ecarts['textes'] = _textes_ecarts(ecarts)
    derniere = calculees[-1] if calculees else None
    quart = bool(derniere and not refus and references
                 and depasse_le_quart(derniere['loyer_apres'], int(references['loyer_base'])))
    return {'refus': refus, 'refus_bail': refus_bail, 'indice': references['indice'] if references else '', 'echeances': echeances, 'enregistrees': enregistrees, 'a_enregistrer': a_enregistrer,
            'note_plafond': chaine.get('note_plafond', ''), 'loyer_remplace': remplace,
            'a_refaire': a_refaire, 'texte_refaire': texte_refaire,
            'historique_discordant': discordant, 'cadence_mensuelle': not cadence, 'cadence': cadence,
            'derniere': derniere, 'empreinte': empreinte, 'ecarts': ecarts, 'quart': quart,
            'texte_cadence': M_ECART_CADENCE.format(cadence=cadence) if cadence else '', 'texte_quart': M_QUART}

def _variation_pct(ancien, nouveau):
    """Documentation retirée de la version publique."""
    return float(((Decimal(nouveau) / Decimal(ancien) - 1) * 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))

def _trimestre(indice):
    return f"{indice['trimestre']}-{indice['annee']}"

def _marquer_remplacees(conn, id_locataire, enregistrees, a_refaire, aujourd_hui):
    """Documentation retirée de la version publique."""
    note = NOTE_REMPLACEE.format(jour=aujourd_hui.strftime('%d/%m/%Y'))
    for r in enregistrees:
        contenu = conn.execute("SELECT contenu FROM preuves_revision_commerciale WHERE id_revision=?",
                               (r['id_revision'],)).fetchone()[0]
        try:
            preuve = json.loads(contenu)
        except ValueError:
            preuve = {'contenu_illisible': contenu}
        preuve['remplacee_le'] = aujourd_hui.isoformat()
        conn.execute("UPDATE preuves_revision_commerciale SET contenu=? WHERE id_revision=?",
                     (json.dumps(preuve, sort_keys=True, ensure_ascii=False), r['id_revision']))
        conn.execute("UPDATE historique_revisions SET notes = TRIM(COALESCE(notes, '') || ' ' || ?) WHERE id_revision=?",
                     (note, r['id_revision']))
    _journaliser(conn, 'indexation_commerciale_refaite', 'locataire', id_locataire,
                 "Indexation commerciale refaite après correction des références ou d'un indice",
                 avant=[(r['date'], r['nouveau_loyer']) for r in enregistrees],
                 apres=[(e['date_effet'], e['terme_mensuel']) for e in a_refaire])

def appliquer_commercial(conn, id_locataire, empreinte, aujourd_hui, refaire=False):
    """Documentation retirée de la version publique."""
    apercu = apercu_commercial(conn, id_locataire, aujourd_hui)
    if apercu['refus']:
        raise RefusMetier(apercu['refus'])
    if apercu['historique_discordant'] and not refaire:
        raise RefusMetier(M_HISTORIQUE)
    if not apercu['cadence_mensuelle']:
        raise RefusMetier(M_CADENCE.format(cadence=apercu['cadence']))
    if not empreinte or empreinte != apercu['empreinte']:
        raise RefusMetier(M_EMPREINTE)
    a_ecrire = apercu['a_refaire'] or apercu['a_enregistrer']
    if not a_ecrire:
        raise RefusMetier(M_RIEN_A_ENREGISTRER)
    if apercu['a_refaire']:
        _marquer_remplacees(conn, id_locataire, apercu['enregistrees'], a_ecrire, aujourd_hui)
    derniere_variation = None
    for e in a_ecrire:
        ancien, nouveau = terme_mensuel(e['loyer_avant']), e['terme_mensuel']
        derniere_variation = _variation_pct(ancien, nouveau)
        curseur = conn.execute(
            "INSERT INTO historique_revisions (id_locataire, date_revision, ancien_loyer, nouveau_loyer, "
            "variation_pct, indice, trimestre_ref, irl_ref, trimestre_nouveau, irl_nouveau, plafonne) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (id_locataire, e['date_effet'], ancien, nouveau, derniere_variation,
             apercu['indice'],
             _trimestre(e['indice_ancien']), str(e['indice_ancien']['valeur']),
             _trimestre(e['indice_nouveau']), str(e['indice_nouveau']['valeur']), 1 if e['plafonne'] else 0))
        conn.execute("INSERT INTO preuves_revision_commerciale (id_revision, contenu) VALUES (?, ?)",
                     (curseur.lastrowid, json.dumps({**e, 'empreinte': empreinte}, sort_keys=True,
                                                    ensure_ascii=False)))
    derniere = a_ecrire[-1]
    conn.execute("UPDATE locataires SET loyer_hc_indexe=?, variation_pct=?, trimestre_irl_ref=?, "
                 "date_derniere_revision=? WHERE id_locataire=?",
                 (derniere['terme_mensuel'], derniere_variation, _trimestre(derniere['indice_nouveau']),
                  derniere['date_effet'], id_locataire))
    return {'n': len(a_ecrire), 'derniere': derniere, 'refaite': bool(apercu['a_refaire'])}

M_LETTRE_SANS_INDEXATION = "Lettre d'indexation : appliquez d'abord l'indexation du loyer."
M_LETTRE_FACTURE_DIFFERENT = ("Avant d'imprimer : le dernier loyer appelé ({mois}, {appele} HT) n'est pas le loyer calculé "
                              "pour ce mois ({juste} HT) ; la lettre indique le loyer calculé, pas celui qui a été facturé.")
M_LETTRE_TVA_A_RENSEIGNER = ("TVA à renseigner : la fiche du bien {adresse} ne permet pas de calculer la TVA de ce loyer "
                             "({motif}). Complétez la fiche du bien avant la lettre d'indexation.")
_NOMS_INDICES = {indice: f"l'{nom}" for indice, nom in NOMS_INDICES.items()}
_RANGS = {'T1': '1er', 'T2': '2e', 'T3': '3e', 'T4': '4e'}

def _jour_mois(jour, mois):
    return f"{'1er' if jour == 1 else jour} {_MOIS[mois - 1]}"

def _decimal(valeur):
    return Decimal(str(valeur).replace(',', '.'))

def _pourcentage(depart, arrivee):
    """Documentation retirée de la version publique."""
    p = ((_decimal(arrivee) / _decimal(depart) - 1) * 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    signe = '+\u00a0' if p > 0 else '\u2212\u00a0' if p < 0 else ''
    return signe + str(abs(p)).replace('.', ',') + '\u00a0%'

def _indice_lettre(nom_indice, indice):
    return {'libelle': f"{_RANGS[indice['trimestre']]} trimestre {indice['annee']}",
            'valeur': indice_affiche(nom_indice, indice['valeur'])}

def _article(reference):
    """Documentation retirée de la version publique."""
    texte = (reference or '').strip()
    numero = r'(\d{1,3}(?:[.\-]\d{1,3})*(?:\s?(?:bis|ter))?)'
    trouve = (re.search(r'\bart(?:icle|\.)?\s*' + numero + r'(?![\w/]|[.\-]\d)', texte, flags=re.I)
              or re.fullmatch(numero, texte, flags=re.I))
    return trouve.group(1) if trouve else ''

def _formule_exacte(avant, apres, ancien, nouveau):
    """Documentation retirée de la version publique."""
    n, a = int(_decimal(nouveau) * 100), int(_decimal(ancien) * 100)
    return (2 * avant * n + a) // (2 * a) == apres

def donnees_lettre_commerciale(conn, id_locataire, aujourd_hui):
    """Documentation retirée de la version publique."""
    from db.fiscal import tva_echeance as tva_loyers
    from db.tva_nature_loyer import NATURE_TTC
    apercu = apercu_commercial(conn, id_locataire, aujourd_hui)
    if apercu['refus_bail']:
        raise RefusMetier(apercu['refus_bail'])
    if not apercu['enregistrees']:
        raise RefusMetier(M_LETTRE_SANS_INDEXATION)
    if apercu['historique_discordant']:
        raise RefusMetier(M_HISTORIQUE)
    derniere = conn.execute(
        "SELECT h.id_revision, h.indice, p.contenu FROM historique_revisions h "
        "JOIN preuves_revision_commerciale p ON p.id_revision = h.id_revision WHERE h.id_revision=?",
        (apercu['enregistrees'][-1]['id_revision'],)).fetchone()

    facture_different = ''
    compares = (apercu['ecarts'] or {}).get('mois') or []
    if compares and compares[-1]['ecart'] != 0:
        from helpers import montant_fr
        dernier = compares[-1]
        facture_different = M_LETTRE_FACTURE_DIFFERENT.format(
            mois=_mois_fr(dernier['mois']), appele=montant_fr(dernier['appele']), juste=montant_fr(dernier['juste']))
    id_revision, indice, contenu = tuple(derniere)
    preuve = json.loads(contenu)
    references = lire_references(conn, id_locataire)
    avant, apres, terme = preuve['loyer_avant'], preuve['loyer_apres'], preuve['terme_mensuel']
    ancien, nouveau = preuve['indice_ancien'], preuve['indice_nouveau']

    bien = conn.execute("SELECT id_bien_affecte FROM locataires WHERE id_locataire=?", (id_locataire,)).fetchone()
    fabrique = conn.row_factory
    conn.row_factory = sqlite3.Row
    try:
        contexte = tva_loyers.contexte_tva_du_bien(conn, bien[0] if bien else None)
    finally:
        conn.row_factory = fabrique
    if contexte.statut == tva_loyers.A_RENSEIGNER:
        raise RefusMetier(M_LETTRE_TVA_A_RENSEIGNER.format(
            adresse=contexte.adresse, motif=tva_loyers.MOTIFS_A_RENSEIGNER.get(contexte.motif, contexte.motif)))
    if contexte.nature == NATURE_TTC:
        raise RefusMetier(M_NATURE_LOYER)
    _taux, tva, _base = tva_loyers.figement_tva(terme, 0, contexte,
                                                **tva_loyers.parametres_bail_tva(conn, id_locataire, 0))

    prix = int(references['loyer_base'])
    quart = None
    if depasse_le_quart(apres, prix):
        quart = {'sens': 'augmenté' if apres > prix else 'diminué', 'pourcentage': _pourcentage(prix, apres), 'prix': prix}
    jour, mois = references.get('jour_indexation'), references.get('mois_indexation')
    effet = preuve['date_effet']
    return {
        'annee': int(effet[:4]),
        'date_effet': f"{_jour_mois(int(effet[8:10]), int(effet[5:7]))} {effet[:4]}",
        'chaque': _jour_mois(int(jour), int(mois)) if jour and mois else '',
        'indice': indice, 'nom_indice': _NOMS_INDICES.get(indice, "l'indice"),
        'ancien': _indice_lettre(indice, ancien), 'nouveau': _indice_lettre(indice, nouveau),
        'variation': _pourcentage(ancien['valeur'], nouveau['valeur']),
        'loyer_avant': avant, 'loyer_apres': apres, 'ecart_annuel': apres - avant, 'terme': terme,
        'formule': _formule_exacte(avant, apres, ancien['valeur'], nouveau['valeur']),
        'tva': tva, 'taux': tva_loyers.libelle_taux(contexte.taux_pdm) if tva else '',
        'quart': quart, 'article': _article(references.get('reference_bail')),
        'numero_ir': next((s['numero_ir'] for s in lire_serie(conn, indice)
                           if (s['trimestre'], s['annee']) == (nouveau['trimestre'], nouveau['annee'])), '') or '',
        'numero': f"I-{effet[:4]}-{id_revision}",
        'fait_le': aujourd_hui.strftime('%d/%m/%Y'),
        'facture_different': facture_different,
    }
