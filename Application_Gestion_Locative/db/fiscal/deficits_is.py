"""Documentation retirée de la version publique."""
from datetime import date

from db.core import execute, fetchone
from db.plancher import date_plancher
from .amortissements import _premiere_annee_avec_donnees_societe, resultats_par_exercice
from .emprunts_fiscal import interets_emprunt
from .exercice import bornes_exercice

SEUIL_IMPUTATION_CENTIMES = 100_000_000
NB_EXERCICES_PROPOSES = 10
ANNEE_REFERENCE_MINIMALE = 1990

def aujourdhui():
    """Documentation retirée de la version publique."""
    return date.today()

def lire_deficits_is_initial(id_societe, conn=None):
    """Documentation retirée de la version publique."""
    if conn is None:
        return fetchone("SELECT * FROM deficits_is_initial WHERE id_societe=?", (id_societe,))
    ligne = conn.execute("SELECT * FROM deficits_is_initial WHERE id_societe=?", (id_societe,)).fetchone()
    return dict(ligne) if ligne else None

def enregistrer_deficits_is_initial(id_societe, exercice_reference, montant_centimes, note='', origine=''):
    """Documentation retirée de la version publique."""
    execute(
        """INSERT OR REPLACE INTO deficits_is_initial
           (id_societe, exercice_reference, montant_centimes, origine, note, date_saisie)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (id_societe, int(exercice_reference), int(montant_centimes), origine or '', note or '',
         aujourdhui().isoformat()),
    )

def supprimer_deficits_is_initial(id_societe):
    """Documentation retirée de la version publique."""
    execute("DELETE FROM deficits_is_initial WHERE id_societe=?", (id_societe,))

def exercice_est_clos(conn, id_societe, exercice_reference):
    """Documentation retirée de la version publique."""
    exercice_reference = int(exercice_reference)
    if exercice_reference > aujourdhui().year + 1:
        return False
    fin = bornes_exercice(conn, id_societe, exercice_reference)['fin']
    return fin < aujourdhui().isoformat()

def resume_saisie(conn, id_societe, saisie):
    """Documentation retirée de la version publique."""
    if not saisie:
        return ''
    centimes = int(saisie['montant_centimes'])
    entier, reste = divmod(centimes, 100)
    montant = '{:,}'.format(entier).replace(',', ' ') + (f',{reste:02d}' if reste else '') + ' €'
    fin = bornes_exercice(conn, id_societe, int(saisie['exercice_reference']))['fin']
    return f"{montant} — exercice clos le {fin[8:10]}/{fin[5:7]}/{fin[:4]}"

def exercices_clos_proposes(conn, id_societe, nombre=NB_EXERCICES_PROPOSES, inclure=None):
    """Documentation retirée de la version publique."""
    propositions = []
    annee = aujourdhui().year
    while len(propositions) < nombre and annee >= ANNEE_REFERENCE_MINIMALE:
        if exercice_est_clos(conn, id_societe, annee):
            propositions.append(annee)
        annee -= 1
    if inclure is not None and int(inclure) not in propositions:
        propositions.append(int(inclure))
        propositions.sort(reverse=True)
    libelles = []
    for e in propositions:
        fin = bornes_exercice(conn, id_societe, e)['fin']
        libelles.append({'exercice': e, 'libelle': f"Exercice clos le {fin[8:10]}/{fin[5:7]}/{fin[:4]}"})
    return libelles

def limite_imputation(resultat_centimes):
    """Documentation retirée de la version publique."""
    if resultat_centimes <= 0:
        return 0
    return SEUIL_IMPUTATION_CENTIMES + max(0, resultat_centimes - SEUIL_IMPUTATION_CENTIMES) // 2

def imputer(stock_centimes, resultat_centimes):
    """Documentation retirée de la version publique."""
    if resultat_centimes <= 0:
        return 0, stock_centimes - resultat_centimes
    impute = min(stock_centimes, resultat_centimes, limite_imputation(resultat_centimes))
    return impute, stock_centimes - impute

def calculer_stock_deficits_is(conn, id_societe, exercice, resultat_exercice=None):
    """Documentation retirée de la version publique."""
    saisie = lire_deficits_is_initial(id_societe, conn)
    exercice = int(exercice)
    utilisable = bool(saisie) and int(saisie['exercice_reference']) < exercice
    if utilisable:
        stock = int(saisie['montant_centimes'])
        debut = int(saisie['exercice_reference']) + 1
    else:
        stock = 0
        premiere = _premiere_annee_avec_donnees_societe(conn, id_societe)
        debut = premiere if premiere is not None else exercice

    resultats = resultats_par_exercice(conn, id_societe, debut, exercice - 1)
    if resultat_exercice is None:
        resultats += resultats_par_exercice(conn, id_societe, exercice, exercice)
    else:
        avant_amort, dotation = resultat_exercice
        resultats.append({'exercice': exercice, 'resultat_avant_amort': int(avant_amort), 'dotation': int(dotation)})

    detail = []
    alertes_dotation = []
    exercices_ht_manquant = []
    for r in resultats:
        alertes_dotation.extend(a for a in r.get('alertes_dotation') or [] if a not in alertes_dotation)
        if r.get('travaux_ht_manquant') and r['exercice'] != exercice:
            exercices_ht_manquant.append(r['exercice'])
        resultat = r['resultat_avant_amort'] - r['dotation']
        ouverture = stock
        impute, stock = imputer(ouverture, resultat)
        detail.append({
            'exercice': r['exercice'], 'resultat': resultat, 'ouverture': ouverture, 'impute': impute,
            'base': resultat - impute, 'restant': stock,
        })
    courant = detail[-1]

    demarrage = date_plancher(conn)
    incomplets, emprunt_entier = [], []
    for d in detail[:-1]:
        bornes = bornes_exercice(conn, id_societe, d['exercice'])
        if bornes['debut'] < demarrage:
            incomplets.append(d['exercice'])
        if any(a['code'] == 'A1' for a in
               interets_emprunt(conn, id_societe, d['exercice'], bornes=(bornes['debut'], bornes['fin']))['alertes']):
            emprunt_entier.append(d['exercice'])
    return {
        'utilisable': utilisable,
        'saisie': saisie,
        'saisie_posterieure': bool(saisie) and not utilisable,
        'detail': detail,
        'resultat': courant['resultat'], 'ouverture': courant['ouverture'], 'impute': courant['impute'],
        'base': courant['base'], 'restant': courant['restant'],
        'base_precedente': detail[-2]['base'] if len(detail) > 1 else None,
        'exercices_incomplets': incomplets, 'exercices_emprunt_entier': emprunt_entier,

        **({'alertes_dotation': alertes_dotation} if alertes_dotation else {}),

        **({'exercices_ht_manquant': exercices_ht_manquant} if exercices_ht_manquant else {}),
    }
