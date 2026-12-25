"""Documentation retirée de la version publique."""
from datetime import date

from db.core import fetchall, fetchone, get_db_context
from db.entites import get_annees_flux, get_locataires
from db.loyers import (calcul_charges_appelees, calculer_charges_reelles, dernier_jour_du_sorti, get_locataire_pour_avis,
                       get_regularisation, lire_provisions, loyer_incomplet_du_parti, mois_sans_loyer_avant_sortie)
from db.quittances_presentation import liaison_premier_mois
from db.regularisation_paiements import reste_a_payer
from helpers import montant_fr
from services.delais_regularisation import date_minimale_regularisation
from services.mention_decompte import loi_89_s_applique_au_locataire, raison_sans_regularisation

PHRASE_DETAIL_INCOMPLET = ("Le détail par poste n'est pas complet : ce décompte n'a pas pu sortir du logiciel. "
                           "Vérifiez que vous l'avez remis autrement.")

def _annee_lue(valeur):
    """Documentation retirée de la version publique."""
    texte = str(valeur or '').strip()
    if len(texte) != 4 or not (texte.isascii() and texte.isdigit()):
        return None
    return int(texte) if 1900 <= int(texte) <= 2200 else None

def annee_proposee(jour=None):
    """Documentation retirée de la version publique."""
    jour = jour or date.today()
    precedente = str(jour.year - 1)
    return precedente if precedente in get_annees_flux() else str(jour.year)

def annees_a_montrer(*demandees, jour=None):
    """Documentation retirée de la version publique."""
    jour = jour or date.today()
    annees = {a for a in get_annees_flux() if a} | {str(jour.year)}
    annees |= {str(n) for n in map(_annee_lue, demandees) if n}
    return sorted(annees, reverse=True)

def phrases_d_annee(annee, parti=False, jour=None):
    """Documentation retirée de la version publique."""
    jour = jour or date.today()
    precedente = jour.year - 1
    phrases = []
    if str(precedente) not in get_annees_flux():
        phrases.append(f"Aucun loyer de {precedente} dans cette base. Les charges de {precedente} se régularisent dans "
                       "la base qui contient ces loyers.")
    lue = _annee_lue(annee)
    if lue and not parti and lue >= jour.year:
        phrases.append(f"L'année {lue} n'est pas terminée : seuls les loyers déjà créés sont comptés.")
    return phrases

def avec_loyers(annee):
    """Documentation retirée de la version publique."""
    lue = _annee_lue(annee)
    if lue is None:
        return set()
    with get_db_context() as conn:
        return set(lire_provisions(conn, str(lue)))

def partis_de_l_annee(annee):
    """Documentation retirée de la version publique."""
    ids = avec_loyers(annee)
    return [loc for loc in get_locataires('Sorti') if loc['id_locataire'] in ids] if ids else []

def est_parti(id_locataire):
    loc = fetchone("SELECT statut_locataire FROM locataires WHERE id_locataire = ?", (id_locataire,))
    return bool(loc) and loc['statut_locataire'] == 'Sorti'

def loyers_a_creer(id_locataire, annee):
    """Documentation retirée de la version publique."""
    lue = _annee_lue(annee)
    if lue is None or not est_parti(id_locataire) or raison_sans_regularisation(id_locataire):
        return ''
    from db.operations import date_sortie_proposee
    manquants = mois_sans_loyer_avant_sortie(id_locataire, date_sortie_proposee(id_locataire))['manquants']
    noms = [m['libelle'].split()[0] for m in manquants if m['mois'][:4] == str(lue) and m['charges']]
    if not noms:
        return ''
    liste = ' et '.join(filter(None, (', '.join(noms[:-1]), noms[-1])))
    return (f"Créez d'abord {'les loyers' if noms[1:] else 'le loyer'} {liaison_premier_mois(liste)}{liste} {lue}, ou indiquez "
            "qu'aucun loyer n'est dû, dans le bilan de sortie.")

def parti_sans_loyer(id_locataire, annee):
    """Documentation retirée de la version publique."""
    return est_parti(id_locataire) and id_locataire not in avec_loyers(annee)

def _date_iso(texte):
    try:
        return date.fromisoformat(str(texte or '').strip()[:10]).isoformat()
    except ValueError:
        return None

def candidats_de_l_annee(actifs, annee):
    """Documentation retirée de la version publique."""
    lue = _annee_lue(annee)
    if lue is None:
        return actifs
    ids = avec_loyers(lue)
    fin = f"{lue}-12-31"

    def entre_apres(loc):
        entree = _date_iso(loc.get('date_entree_bail'))
        return bool(entree) and entree > fin

    return ([loc for loc in actifs if loc['id_locataire'] in ids or not entre_apres(loc)]
            + partis_de_l_annee(lue))

def dossier_fige(reg):
    """Documentation retirée de la version publique."""
    return bool(reg) and reg.get('archive') in (0, None, '') and (
        (reg.get('statut') or '') == 'Régularisé' or bool(str(reg.get('date_envoi_decompte') or '').strip()))

def provisions_retenues(dossier, lecture):
    """Documentation retirée de la version publique."""
    gardees = dossier_fige(dossier) or dossier['charges_appelees_modifiee_manuellement'] == 1
    if gardees or lecture is None:
        return int(dossier['charges_appelees'] or 0)
    return lecture['total']

def regularisation_du_solde(id_locataire, annee, sortie):
    """Documentation retirée de la version publique."""
    lu = _regularisation_jugee(id_locataire, annee, sortie)
    virements = fetchall("""SELECT b.montant FROM regularisations_charges g
                            JOIN rapprochements r ON r.id_origine = g.id_reg AND r.type_origine = 'regularisation'
                            JOIN releve_bancaire b ON b.id_ligne = r.id_flux AND r.type_flux = 'releve_bancaire'
                            WHERE g.id_locataire = ? AND g.annee = ? AND (g.archive = 0 OR g.archive IS NULL)
                              AND COALESCE(r.statut, '') <> 'ignore' AND b.montant > 0
                              AND NOT EXISTS (SELECT 1 FROM regularisation_paiements p WHERE p.id_reg = g.id_reg
                                              AND p.id_ligne_bancaire = b.id_ligne AND p.date_annulation = '')
                            ORDER BY b.date_operation, b.id_ligne""", (id_locataire, annee))
    phrases = [f"Un virement reçu de {montant_fr(v['montant'])} est rapproché de cette régularisation, mais il n'est pas compté "
               "ici : vérifiez qu'elle n'est pas déjà payée." for v in virements]
    lu['a_verifier'] = ' '.join(filter(None, [lu['a_verifier'], *phrases]))
    return lu

def regularisation_reclamee(id_locataire, annee, sortie, aujourd_hui=None):
    """Documentation retirée de la version publique."""
    lu = regularisation_du_solde(id_locataire, annee, sortie)
    if lu['a_refaire']:
        return None, lu['a_refaire'].replace('dans ce solde', 'dans cette relance')
    montant = lu['montant_regul']
    if not montant:
        return None, ''
    regul = {'montant': montant, 'annee': annee, 'a_verifier': lu['a_verifier'], 'ecart_compte': lu['ecart_compte']}
    if montant < 0:
        return regul, ''
    reg = fetchone("SELECT date_envoi_decompte FROM regularisations_charges WHERE id_locataire = ? AND annee = ? "
                   "AND (archive = 0 OR archive IS NULL)", (id_locataire, annee))
    des_le = date_minimale_regularisation(reg['date_envoi_decompte'])
    if des_le is None:
        return None, f"Régularisation de {montant_fr(montant)} non réclamée : envoyez d'abord le décompte."
    if des_le > (aujourd_hui or date.today()):
        return None, (f"Régularisation de {montant_fr(montant)} non réclamée avant le {des_le:%d/%m/%Y}, un mois après l'envoi "
                      "du décompte.")
    return regul, ''

def _regularisation_jugee(id_locataire, annee, sortie):
    """Documentation retirée de la version publique."""
    reg = fetchone("""SELECT id_reg, charges_appelees, charges_reelles, ecart, charges_appelees_modifiee_manuellement AS a_la_main,
                             cle_teom_pdm, statut, date_envoi_decompte, archive
                      FROM regularisations_charges
                      WHERE id_locataire = ? AND annee = ? AND (archive = 0 OR archive IS NULL)""", (id_locataire, annee))
    lu = {cle: int((reg or {}).get(cle) or 0) for cle in ('charges_appelees', 'charges_reelles', 'ecart')}
    note = reste_a_payer(reg['id_reg']) if reg else None
    lu.update(annee=annee, id_reg=reg['id_reg'] if reg else '', montant_regul=note['reste'] if note else 0, ecart_compte=lu['ecart'],
              en_attente=not reg, a_refaire='', a_verifier='', paye=note['recus'] - note['rendus'] if note else 0,
              paiements=note['paiements'] if note else [])
    jour = dernier_jour_du_sorti(id_locataire, sortie=sortie) if reg and sortie else None
    if jour is None:
        return lu
    jour = min(jour, date(annee, 12, 31))
    ecarts, a_la_main, gardee = [], [], "Régularisation déjà arrêtée ou envoyée" if dossier_fige(reg) else ''
    if reg['a_la_main'] == 1:
        a_la_main.append("Les provisions")
    else:
        loyers = calcul_charges_appelees(id_locataire, annee, sortie)
        if loyers != lu['charges_appelees']:
            ecarts.append(f"{montant_fr(lu['charges_appelees'])} de provisions, les loyers en donnent {montant_fr(loyers)}")
    calcul = calculer_charges_reelles(id_locataire, annee, cle_teom_pdm=reg['cle_teom_pdm'], fin=jour)
    if calcul['detail'] and calcul['total'] != lu['charges_reelles']:
        if not ecarts and not loi_89_s_applique_au_locataire(get_locataire_pour_avis(id_locataire)):
            gardee = gardee or "Régularisation à vérifier"
        ecarts.append(f"{montant_fr(lu['charges_reelles'])} de charges, leur détail en donne {montant_fr(calcul['total'])}")
    elif lu['charges_reelles'] and not {ligne['source'] for ligne in calcul['detail']} - {'ventilation'}:
        a_la_main.append("Les charges")
    if ecarts and gardee:
        lu['a_verifier'] = (f"{gardee} : son montant est gardé. Elle compte {' ; '.join(ecarts)} jusqu'au "
                            f"{jour:%d/%m/%Y}. Vérifiez-la.")
    elif ecarts:
        lu['a_refaire'] = (f"Régularisation à refaire : elle compte {' ; '.join(ecarts)} jusqu'au {jour:%d/%m/%Y}. "
                           "Son montant n'est pas compté dans ce solde.")
        lu.update(montant_regul=0, ecart_compte=0, paye=0, paiements=[])
    elif a_la_main:
        lu['a_verifier'] = (f"{' et '.join(a_la_main).replace('et Les', 'et les')} de cette régularisation ont été saisies à la main : "
                            f"vérifiez qu'elles vont jusqu'au {jour:%d/%m/%Y}, dernier jour dû.")
    return lu

def provisions_du_dossier(id_locataire, annee):
    """Documentation retirée de la version publique."""
    reprise = {'charges_gardees': None, 'gardees_a_la_main': False, 'provisions_gardees': None}
    lue = _annee_lue(annee)
    if not id_locataire or lue is None:
        return reprise
    incomplet = ' '.join(filter(None, (loyer_incomplet_du_parti(id_locataire, lue), loyers_a_creer(id_locataire, lue))))
    reprise['provisions_gardees'] = incomplet or None
    reg = fetchone("SELECT statut, date_envoi_decompte, archive, charges_appelees, "
                   "charges_appelees_modifiee_manuellement FROM regularisations_charges WHERE id_reg = ?",
                   (f"REG-{lue}-{id_locataire}",))
    if not dossier_fige(reg):
        return reprise
    garde = int(reg['charges_appelees'] or 0)
    loyers = calcul_charges_appelees(id_locataire, lue)
    reprise['charges_gardees'] = garde
    reprise['gardees_a_la_main'] = reg['charges_appelees_modifiee_manuellement'] == 1
    if loyers != garde:
        reprise['provisions_gardees'] = (f"Provisions enregistrées dans ce dossier : {montant_fr(garde)}. "
                                         f"Les loyers donnent aujourd'hui {montant_fr(loyers)}. {incomplet}").strip()
    return reprise

def alerte_detail_incomplet(id_reg):
    """Documentation retirée de la version publique."""
    from services.documents_regularisation import page_de_remplacement
    reg = get_regularisation(id_reg)
    if not reg or not str(reg.get('date_envoi_decompte') or '').strip():
        return None
    page = page_de_remplacement({**reg, 'date_envoi_decompte': None}, get_locataire_pour_avis(reg['id_locataire']))
    return PHRASE_DETAIL_INCOMPLET if page and page['repere'] == 'decompte-a-completer' else None
