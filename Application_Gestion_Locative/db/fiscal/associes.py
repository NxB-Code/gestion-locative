"""Documentation retirée de la version publique."""
import unicodedata
from datetime import date, timedelta
from db.core import execute, fetchall, fetchone, get_db_context
from services.refus_metier import message_pour_utilisateur
from .synthese_2044 import get_synthese_2044
from ._commun import ventiler_deficit_foncier




def get_associes(id_societe=None):
    """Documentation retirée de la version publique."""
    if id_societe:
        rows = fetchall(
            """SELECT a.*, s.nom_societe
               FROM associes a
               LEFT JOIN societes s ON a.id_societe = s.id_societe
               WHERE a.id_societe=?
               ORDER BY a.qualite, a.nom_complet""",
            (id_societe,)
        )
    else:
        rows = fetchall(
            """SELECT a.*, s.nom_societe
               FROM associes a
               LEFT JOIN societes s ON a.id_societe = s.id_societe
               ORDER BY s.nom_societe, a.qualite, a.nom_complet"""
        )
    return [dict(r) for r in rows]




def get_associe(id_associe):
    """Documentation retirée de la version publique."""
    row = fetchone("SELECT * FROM associes WHERE id_associe=?", (id_associe,))
    return dict(row) if row else None




def recalculer_pourcentages(id_societe, conn=None):
    """Documentation retirée de la version publique."""
    if conn is None:
        with get_db_context(commit=True) as connexion:
            return recalculer_pourcentages(id_societe, connexion)
    associes = conn.execute(
        "SELECT id_associe, nb_parts FROM associes WHERE id_societe=? AND statut='Actif'",
        (id_societe,)
    ).fetchall()
    total_parts = sum(int(a['nb_parts'] or 0) for a in associes)
    if total_parts == 0:
        return
    for a in associes:
        pct = round(int(a['nb_parts'] or 0) / total_parts * 100, 4)
        conn.execute(
            "UPDATE associes SET pourcentage=? WHERE id_associe=?",
            (pct, a['id_associe'])
        )






COLONNES_ASSOCIE = frozenset({
    'id_societe', 'nom_complet', 'qualite', 'nb_parts',
    'date_entree', 'date_sortie', 'adresse', 'email',
    'telephone', 'numero_fiscal', 'statut', 'notes',
})




class EnregistrementAssocieRefuse(ValueError):
    """Documentation retirée de la version publique."""


def upsert_associe(id_associe, id_societe, nom_complet, qualite, nb_parts, **kwargs):
    """Documentation retirée de la version publique."""
    import uuid as _uuid

    champs = {
        'id_societe':    id_societe,
        'nom_complet':   nom_complet,
        'qualite':       qualite,
        'nb_parts':      int(nb_parts or 0),
        'date_entree':   kwargs.get('date_entree', ''),
        'date_sortie':   kwargs.get('date_sortie', ''),
        'adresse':       kwargs.get('adresse', ''),
        'email':         kwargs.get('email', ''),
        'telephone':     kwargs.get('telephone', ''),
        'numero_fiscal': kwargs.get('numero_fiscal', ''),
        'statut':        kwargs.get('statut', 'Actif'),
        'notes':         kwargs.get('notes', ''),
    }


    colonnes_inconnues = set(champs.keys()) - COLONNES_ASSOCIE
    if colonnes_inconnues:
        raise ValueError(f"Colonnes non autorisées pour associes : {colonnes_inconnues}")


    with get_db_context() as conn:
        try:
            existing = conn.execute("SELECT id_associe FROM associes WHERE id_associe=?", (id_associe,)).fetchone()
            if existing:
                set_clause = ', '.join(f"{k}=?" for k in champs)
                conn.execute(
                    f"UPDATE associes SET {set_clause} WHERE id_associe=?",
                    list(champs.values()) + [id_associe]
                )
            else:
                if not id_associe:
                    id_associe = 'ASS-' + _uuid.uuid4().hex[:8].upper()
                cols   = ', '.join(['id_associe'] + list(champs.keys()))
                placeh = ', '.join(['?'] * (len(champs) + 1))
                conn.execute(
                    f"INSERT INTO associes ({cols}) VALUES ({placeh})",
                    [id_associe] + list(champs.values())
                )

            recalculer_pourcentages(id_societe, conn)
        except Exception as exc:
            conn.rollback()
            raise EnregistrementAssocieRefuse(message_pour_utilisateur(exc)) from exc

        conn.commit()
    return id_associe




def supprimer_associe(id_associe):
    """Documentation retirée de la version publique."""
    row = fetchone("SELECT id_societe FROM associes WHERE id_associe=?", (id_associe,))
    execute("DELETE FROM associes WHERE id_associe=?", (id_associe,))
    if row:
        recalculer_pourcentages(row['id_societe'])













TOLERANCE_PARTS_DIX_MILLIEMES = 100


def parts_sommant_a_100(total_pct):
    """Documentation retirée de la version publique."""
    ecart = abs(round(float(total_pct) * 10000) - 1000000)
    return ecart <= TOLERANCE_PARTS_DIX_MILLIEMES


def parts_a_corriger(repartition):
    """Documentation retirée de la version publique."""
    repartition = repartition or {}
    if not repartition.get('associes'):
        return False
    return repartition.get('parts_coherentes') is False or repartition.get('parts_entieres_coherentes') is False








MAX_ALERTES_PERIODES_PARTS = 3


def _lire_date_iso(valeur):
    """Documentation retirée de la version publique."""
    texte = str(valeur or '').strip()
    if not texte:
        return None, True
    try:
        return date.fromisoformat(texte[:10]), True
    except ValueError:
        return None, False


def _fr(jour):
    return jour.strftime('%d/%m/%Y')


def _pct_fr(total):
    """Documentation retirée de la version publique."""
    texte = f"{round(total, 4):.4f}".rstrip('0')
    entier, decimales = texte.split('.')
    return f"{entier},{decimales.ljust(2, '0')}"


def calculer_periodes_detention(lignes, annee, date_creation=None, nb_parts_total=0):
    """Documentation retirée de la version publique."""
    debut_an, fin_an = date(annee, 1, 1), date(annee + 1, 1, 1)
    infos = []
    creation, ok_c = _lire_date_iso(date_creation)
    if not ok_c:
        infos.append("Date de création de la société illisible : ignorée pour le prorata de l'année.")
    elif creation is not None and debut_an < creation < fin_an:
        debut_an = creation
    jours_annee = (fin_an - debut_an).days
    retenues, alertes, intervalles = [], [], []

    for i, ligne in enumerate(lignes):
        nom = ligne.get('nom_complet') or ''
        entree, ok_e = _lire_date_iso(ligne.get('date_entree'))
        sortie, ok_s = _lire_date_iso(ligne.get('date_sortie'))
        if not (ok_e and ok_s):
            alertes.append(f"Date illisible pour {nom} : vérifiez ses dates d'entrée et de sortie.")
            continue
        if sortie is None and (ligne.get('statut') or '').strip() == 'Sorti':
            alertes.append(f"{nom} est « Sorti » sans date de sortie : renseignez-la.")
            continue
        if entree is not None and sortie is not None and sortie <= entree:
            alertes.append(f"Dates incohérentes pour {nom} : la sortie ({_fr(sortie)}) "
                           f"n'est pas postérieure à l'entrée ({_fr(entree)}).")
            continue
        debut = max(entree or debut_an, debut_an)
        fin = min(sortie or fin_an, fin_an)
        jours = (fin - debut).days
        if jours <= 0:
            continue
        pct = float(ligne.get('pourcentage') or 0)
        retenues.append({'index': i, 'jours_detention': jours, 'jours_annee': jours_annee,
                         'pourcentage_effectif': pct * jours / jours_annee,
                         'debut': debut.isoformat(), 'fin_incluse': (fin - timedelta(days=1)).isoformat()})
        intervalles.append((debut, fin, pct, int(ligne.get('nb_parts') or 0)))




    total_parts = int(nb_parts_total or 0)
    parts_exactes = True
    if total_parts > 0:
        if not intervalles:
            parts_exactes = False
        else:
            points = sorted({debut_an, fin_an} | {d for d, _, _, _ in intervalles} | {f for _, f, _, _ in intervalles})
            parts_exactes = all(sum(n for d, f, _, n in intervalles if d <= debut and fin <= f) == total_parts
                                for debut, fin in zip(points, points[1:]))



    if intervalles:
        bornes = sorted({debut_an, fin_an} | {d for d, _, _, _ in intervalles} | {f for _, f, _, _ in intervalles})
        periodes = []
        for debut, fin in zip(bornes, bornes[1:]):
            total = sum(p for d, f, p, _ in intervalles if d <= debut and fin <= f)
            if parts_sommant_a_100(total):
                continue
            if (periodes and periodes[-1][1] == debut
                    and round(periodes[-1][2] * 10000) == round(total * 10000)):
                periodes[-1][1] = fin
            else:
                periodes.append([debut, fin, total])
        for debut, fin, total in periodes[:MAX_ALERTES_PERIODES_PARTS]:
            alertes.append(
                f"Du {_fr(debut)} au {_fr(fin - timedelta(days=1))}, les parts détenues totalisent "
                f"{_pct_fr(total)} % (attendu 100 %) : vérifiez les dates d'entrée et de sortie"
                + (f" ou le nombre total de parts de la société ({int(nb_parts_total)})." if int(nb_parts_total or 0) > 0 else "."))
        restantes = len(periodes) - MAX_ALERTES_PERIODES_PARTS
        if restantes == 1:
            alertes.append("et 1 autre période")
        elif restantes > 1:
            alertes.append(f"et {restantes} autres périodes")

    return {'retenues': retenues, 'alertes': alertes + infos,
            'coherent': not alertes, 'parts_exactes': parts_exactes, 'jours_annee': jours_annee}



def pourcentage_de_ligne(nb_parts, nb_parts_total, pourcentage_stocke):
    """Documentation retirée de la version publique."""
    nb, total = int(nb_parts or 0), int(nb_parts_total or 0)
    if nb > 0 and total > 0:
        return nb * 100 / total
    return float(pourcentage_stocke or 0)


def cle_de_personne(nom_complet):
    """Documentation retirée de la version publique."""
    sans_marques = ''.join(c for c in unicodedata.normalize('NFKD', str(nom_complet or '')) if not unicodedata.combining(c))
    return ' '.join(sans_marques.split()).casefold()


def normaliser_numero_fiscal(valeur):
    """Documentation retirée de la version publique."""
    return ''.join(str(valeur or '').split())


def regrouper_personnes(lignes):
    """Documentation retirée de la version publique."""
    n = len(lignes)
    noms = [cle_de_personne(l.get('nom_complet')) for l in lignes]
    nfs = [normaliser_numero_fiscal(l.get('numero_fiscal')) for l in lignes]
    parent = list(range(n))
    ensemble = [{nfs[i]} if nfs[i] else set() for i in range(n)]

    def racine(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def unir(i, j):
        ri, rj = racine(i), racine(j)
        if ri != rj:
            parent[rj] = ri
            ensemble[ri] |= ensemble[rj]

    for i in range(n):
        for j in range(i + 1, n):
            if nfs[i] and nfs[i] == nfs[j]:
                unir(i, j)
    for i in range(n):
        for j in range(i + 1, n):
            ri, rj = racine(i), racine(j)
            if noms[i] == noms[j] and ri != rj and len(ensemble[ri] | ensemble[rj]) <= 1:
                unir(i, j)
    groupes = {}
    for i in range(n):
        groupes.setdefault(racine(i), []).append(i)
    ordonnes = sorted(groupes.values(), key=lambda g: g[0])


    groupe_de = {k: gi for gi, g in enumerate(ordonnes) for k in g}
    alertes = []
    for nom in dict.fromkeys(noms):
        if len({groupe_de[k] for k in range(n) if noms[k] == nom}) >= 2:
            premier = next(k for k in range(n) if noms[k] == nom)
            alertes.append(f"Deux associés nommés {lignes[premier].get('nom_complet')} ont des numéros fiscaux "
                           "différents : ils sont traités comme deux personnes.")


    vues = set()
    for i in range(n):
        if nfs[i]:
            continue
        groupes_nommes = {groupe_de[k] for k in range(n) if noms[k] == noms[i] and nfs[k]}
        nf_groupe = next(iter(ensemble[racine(i)]), '')
        if len(groupes_nommes) >= 2 and nf_groupe and (noms[i], nf_groupe) not in vues:
            vues.add((noms[i], nf_groupe))
            alertes.append(f"La ligne de {lignes[i].get('nom_complet')} sans numéro fiscal a été rattachée à celle de "
                           f"numéro {nf_groupe} : vérifiez.")
    return ordonnes, alertes


def calculer_repartition_resultat(id_societe, annee,
                                  resultat_fiscal=None, total_interets=None,
                                  recettes_brutes=None, resultat=None):
    """Documentation retirée de la version publique."""
    soc = fetchone("SELECT * FROM societes WHERE id_societe=?", (id_societe,))
    if not soc:
        return None
    soc = dict(soc)
    regime = (soc.get('regime_fiscal') or 'IR').strip() or 'IR'





    if resultat_fiscal is None or total_interets is None or recettes_brutes is None:
        synthese_2044 = get_synthese_2044(id_societe, annee, resultat=resultat)
        lignes_2044 = (synthese_2044 or {}).get('lignes', {})












        interets_2072 = lignes_2044.get('250', {}).get('montant', 0)
        if resultat_fiscal is None:
            resultat_fiscal = lignes_2044.get('261', {}).get('montant', 0)
        if total_interets is None:
            total_interets = int(round(interets_2072))
        if recettes_brutes is None:
            recettes_brutes = int(round(lignes_2044.get('215', {}).get('montant', 0)))







    toutes_lignes = [dict(r) for r in fetchall(
        "SELECT * FROM associes WHERE id_societe=? ORDER BY nom_complet, date_entree",
        (id_societe,)
    )]
    for ligne in toutes_lignes:
        ligne['pourcentage_stocke'] = float(ligne.get('pourcentage') or 0)
        ligne['pourcentage'] = pourcentage_de_ligne(ligne.get('nb_parts'), soc.get('nb_parts_total'),
                                                    ligne['pourcentage_stocke'])
    detention = calculer_periodes_detention(toutes_lignes, int(annee), soc.get('date_creation'),
                                            soc.get('nb_parts_total'))
    associes_rows = []
    for r in detention['retenues']:
        ligne = dict(toutes_lignes[r['index']])
        ligne['_pct_effectif'] = r['pourcentage_effectif']
        ligne['_jours_detention'] = r['jours_detention']
        ligne['_jours_annee'] = r['jours_annee']
        ligne['_debut'] = r['debut']
        ligne['_fin_incluse'] = r['fin_incluse']
        associes_rows.append(ligne)

    alertes = list(detention['alertes'])

    total_pct = sum(a['_pct_effectif'] for a in associes_rows)
    if not associes_rows:
        alertes.append("Aucun associé actif enregistré pour cette société.")

    type_resultat = 'benefice' if resultat_fiscal >= 0 else 'deficit'

















    quotes_arrondies = [
        int(round(resultat_fiscal * a['_pct_effectif'] / 100))
        for a in associes_rows
    ]

    derniere = max((i for i, a in enumerate(associes_rows) if a['_pct_effectif'] > 0), default=None)
    if quotes_arrondies and detention['coherent'] and derniere is not None:
        quotes_arrondies[derniere] += int(round(resultat_fiscal)) - sum(quotes_arrondies)




    l111 = [int(round(recettes_brutes * a['_pct_effectif'] / 100)) for a in associes_rows]
    l113 = [int(round(total_interets * a['_pct_effectif'] / 100)) for a in associes_rows]
    if associes_rows and detention['coherent'] and derniere is not None:
        l111[derniere] += int(round(recettes_brutes)) - sum(l111)
        l113[derniere] += int(round(total_interets)) - sum(l113)

    parts_associes = []
    for i, a in enumerate(associes_rows):
        a = dict(a)
        pct        = a['_pct_effectif']
        quote_part = quotes_arrondies[i]

        if type_resultat == 'benefice':
            case_2044          = '4BA'
            montant_a_declarer = quote_part
            deficit_hors_int   = 0
            deficit_int        = 0
        else:




            deficit_total_associe = abs(quote_part)
            interets_non_couverts = int(round(
                max(0, total_interets - recettes_brutes) * pct / 100))
            imputable_global, imputable_foncier = ventiler_deficit_foncier(
                deficit_total_associe, interets_non_couverts)

            case_2044          = '4BB / 4BC'
            montant_a_declarer = deficit_total_associe
            deficit_hors_int   = imputable_global
            deficit_int        = imputable_foncier

        parts_associes.append({
            'id_associe':           a['id_associe'],
            'nom_complet':          a['nom_complet'],
            'pourcentage':          pct,
            'pourcentage_parts':    float(a.get('pourcentage') or 0),
            'jours_detention':      a['_jours_detention'],
            'jours_annee':          a['_jours_annee'],
            'debut':                a['_debut'],
            'fin_incluse':          a['_fin_incluse'],
            'date_entree':          a.get('date_entree') or '',
            'date_sortie':          a.get('date_sortie') or '',
            'l111':                 l111[i],
            'l112':                 l111[i] - l113[i] - quote_part,
            'l113':                 l113[i],
            'l114':                 quote_part,
            'quote_part':           quote_part,
            'case_2044':            case_2044,
            'montant_a_declarer':   abs(montant_a_declarer),
            'numero_fiscal':        a.get('numero_fiscal', ''),
            'deficit_hors_interets': deficit_hors_int if type_resultat == 'deficit' else 0,
            'deficit_interets':      deficit_int       if type_resultat == 'deficit' else 0,
        })




    groupes, alertes_noms = regrouper_personnes(parts_associes)
    alertes.extend(alertes_noms)
    personnes = {}
    for g in groupes:
        premiere = parts_associes[g[0]]
        cle = cle_de_personne(premiere['nom_complet'])
        while cle in personnes:
            cle += '#'
        pers = personnes[cle] = {
            'cle': cle, 'nom_complet': premiere['nom_complet'], 'ids_associe': [], 'lignes': [],
            'numero_fiscal': '', 'pourcentage': 0.0, 'l111': 0, 'l112': 0, 'l113': 0, 'l114': 0}
        for k in g:
            ligne = parts_associes[k]
            pers['ids_associe'].append(ligne['id_associe'])
            pers['lignes'].append({c: ligne[c] for c in ('id_associe', 'pourcentage_parts', 'jours_detention',
                                                          'jours_annee', 'debut', 'fin_incluse', 'date_entree',
                                                          'date_sortie')})
            pers['numero_fiscal'] = pers['numero_fiscal'] or normaliser_numero_fiscal(ligne.get('numero_fiscal'))
            pers['pourcentage'] += ligne['pourcentage']
            for c in ('l111', 'l112', 'l113', 'l114'):
                pers[c] += ligne[c]
    for pers in personnes.values():
        if pers['l114'] < 0:
            bc, bb = ventiler_deficit_foncier(abs(pers['l114']), max(0, pers['l113'] - pers['l111']))
            pers.update(case_2042='4BB / 4BC', montant_4ba=0, deficit_hors_interets=bc, deficit_interets=bb)
        else:
            pers.update(case_2042='4BA', montant_4ba=pers['l114'], deficit_hors_interets=0, deficit_interets=0)
        pers['montant_a_declarer'] = abs(pers['l114'])

    return {
        'id_societe':      id_societe,
        'nom_societe':     soc['nom_societe'],
        'regime_fiscal':   regime,
        'annee':           annee,
        'resultat_fiscal': int(round(resultat_fiscal)),
        'type_resultat':   type_resultat,
        'associes':        parts_associes,
        'personnes':       list(personnes.values()),
        'alertes':         alertes,



        'total_pct':          round(total_pct, 2),
        'parts_coherentes':   detention['coherent'],


        'parts_entieres_coherentes': detention['parts_exactes'],


        'nb_parts_total_renseigne': int(soc.get('nb_parts_total') or 0) > 0,
    }












DELAIS_STATUTS_CONNUS = {
    'TAMARIX': 'six mois après la clôture',
}


def societe_tient_assemblees(forme_juridique):
    """Documentation retirée de la version publique."""
    from db.formes_juridiques import nature_fiscale_entite, NATURES_SANS_2072
    if forme_a_renseigner(forme_juridique):
        return False
    return nature_fiscale_entite(forme_juridique) not in NATURES_SANS_2072


def entite_sans_statuts_ni_kbis(forme_juridique):
    """Documentation retirée de la version publique."""
    from db.formes_juridiques import nature_fiscale_entite, NATURES_SANS_2072
    return nature_fiscale_entite(forme_juridique) in NATURES_SANS_2072


MESSAGE_FORME_A_RENSEIGNER = "Forme juridique à renseigner (Nom propre pour un loueur en meublé, SCI…)"


def forme_a_renseigner(forme_juridique):
    """Documentation retirée de la version publique."""
    return str(forme_juridique or '').strip().lower() in ('', 'autre')


def renvoi_statuts_approbation(id_societe, conn=None):
    """Documentation retirée de la version publique."""
    from db.rattachement_referentiel import cle_de_la_societe
    delai = DELAIS_STATUTS_CONNUS.get(cle_de_la_societe(id_societe, conn))
    if delai:
        return f"délai d'approbation fixé par les statuts : {delai}", True
    return "délai d'approbation : selon les statuts (à vérifier)", False




def verifier_coherence_societe(id_societe):
    """Documentation retirée de la version publique."""
    soc = fetchone("SELECT * FROM societes WHERE id_societe=?", (id_societe,))
    if not soc:
        return ["Société introuvable."]
    soc = dict(soc)
    alertes = []
    aujourd_hui = date.today()


    capital_cents      = float(soc.get('capital_social') or 0)
    nb_parts           = int(soc.get('nb_parts_total') or 0)
    val_nominale_cents = float(soc.get('valeur_nominale_part') or 0)
    if capital_cents > 0 and nb_parts > 0 and val_nominale_cents > 0:
        capital_calcule_cents = nb_parts * val_nominale_cents
        if abs(capital_cents - capital_calcule_cents) > 1:
            alertes.append(
                f"Capital social ({capital_cents / 100:.0f}€) ≠ "
                f"{nb_parts} parts × {val_nominale_cents / 100:.2f}€ = {capital_calcule_cents / 100:.0f}€."
            )


    if nb_parts > 0:
        row = fetchone(
            "SELECT SUM(nb_parts) AS total FROM associes WHERE id_societe=? AND statut='Actif'",
            (id_societe,)
        )
        total_assoc = int((row['total'] if row and row['total'] else 0))
        if total_assoc != nb_parts:
            alertes.append(
                f"Somme des parts associés ({total_assoc}) ≠ "
                f"nb_parts_total ({nb_parts})."
            )


    kbis = fetchall(
        "SELECT date_emission FROM documents "
        "WHERE type_entite='societe' AND id_entite=? "
        "AND type_document='K-bis (extrait RCS)' AND COALESCE(archive, 0) = 0 AND statut != 'Archivé' "
        "ORDER BY date_emission DESC LIMIT 1",
        (id_societe,)
    )
    if entite_sans_statuts_ni_kbis(soc.get('forme_juridique')):
        pass
    elif not kbis:
        alertes.append("Aucun K-bis disponible.")
    else:
        em = (dict(kbis[0]).get('date_emission') or '').strip()
        if em:
            try:
                em_date = date.fromisoformat(em)
                mois = (aujourd_hui.year - em_date.year) * 12 + (aujourd_hui.month - em_date.month)
                if mois > 3:
                    alertes.append(f"K-bis périmé (émis il y a {mois} mois, validité 3 mois).")
            except ValueError:
                pass


    ago = fetchall(
        "SELECT date_emission FROM documents "
        "WHERE type_entite='societe' AND id_entite=? "
        "AND type_document='PV Assemblée Générale Ordinaire (AGO)' "
        "AND COALESCE(archive, 0) = 0 AND statut != 'Archivé' ORDER BY date_emission DESC LIMIT 1",
        (id_societe,)
    )

    ago_ok = not societe_tient_assemblees(soc.get('forme_juridique'))

    if forme_a_renseigner(soc.get('forme_juridique')):
        alertes.append(MESSAGE_FORME_A_RENSEIGNER + ".")
    if ago:
        em = (dict(ago[0]).get('date_emission') or '').strip()
        if em:
            try:
                em_date = date.fromisoformat(em)
                mois = (aujourd_hui.year - em_date.year) * 12 + (aujourd_hui.month - em_date.month)
                if mois <= 13:
                    ago_ok = True
            except ValueError:
                pass
    if not ago_ok:
        renvoi, _connu = renvoi_statuts_approbation(id_societe)
        alertes.append(f"Aucun PV AGO de moins de 13 mois. Assemblée annuelle à convoquer — {renvoi}.")


    gerant = fetchone(
        "SELECT id_associe FROM associes WHERE id_societe=? AND statut='Actif' "
        "AND LOWER(qualite) LIKE '%g_rant%'",
        (id_societe,)
    )
    if not gerant:
        alertes.append("Aucun gérant enregistré dans les associés.")


    if not (soc.get('date_cloture_exercice') or '').strip():
        alertes.append("Date de clôture d'exercice non renseignée.")


    if not (soc.get('regime_fiscal') or '').strip():
        alertes.append("Régime fiscal non renseigné.")

    return alertes




