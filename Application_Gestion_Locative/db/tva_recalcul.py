# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import calendar

from db.tva_saisie import _Triplet, _brut, _ligne_avant, _lignes, ecrire_tva_figee, rythme_avis_verrouille, tva_reste_du_flux
from services.refus_metier import RefusMetier

TEXTE_BOUTON = "Recalculer la TVA de {mois}"
TEXTE_FACTURE = ("TVA de {mois} non recalculée : ce mois figure dans la facture {numero} du {date}. Établissez hors du logiciel l'avis des "
                 "mois de ce trimestre qui ne sont pas encore facturés.")
TEXTE_EXERCICE = ("TVA de {mois} non recalculée : l'exercice qui contient ce mois est clos ou archivé. Établissez cet avis du trimestre "
                  "hors du logiciel.")
TEXTE_EXERCICE_PAIEMENT = ("TVA de {mois} non recalculée : ce loyer a été payé en {paiement}, dans un exercice clos ou archivé. Établissez "
                           "cet avis du trimestre hors du logiciel.")
TEXTE_DATE_PAIEMENT = ("TVA de {mois} non recalculée : un paiement de ce loyer n'a pas de date lisible. Corrigez cette date, puis "
                       "recommencez.")
TEXTE_DECLARATION = ("La TVA de {mois} est déjà comptée dans la déclaration de TVA du {debut} au {fin}, déposée : établissez cet avis du "
                     "trimestre hors du logiciel pour l'instant.")
TEXTE_COMPTABILITE = ("TVA de {mois} non recalculée : de la TVA collectée figure déjà en comptabilité pour ce mois, ou pour le mois où ce "
                      "loyer a été payé. Établissez cet avis du trimestre hors du logiciel.")
TEXTE_INCALCULABLE = ("TVA de {mois} non recalculée : la TVA de ce trimestre ne peut pas être répartie sur ses trois mois. Établissez cet "
                      "avis du trimestre hors du logiciel.")
TEXTE_FAIT = ("TVA de {mois} recalculée : {avant} → {apres}. Le montant appelé et le solde de ce mois ont suivi. La TVA des autres mois "
              "n'a pas changé.")
TITRE_FAIT = "TVA recalculée"
JOURNAL_RECALCUL = "TVA recalculée : le dernier mois porte le reste de la TVA du trimestre"
TEXTE_BAIL_MENSUEL_SANS_REGLAGE = ("La TVA de cet avis du trimestre ne tombe pas juste : ce locataire reçoit l'avis de chaque mois. "
                                   "Établissez l'avis de chaque mois.")

class RefusRecalculTva(RefusMetier):
    """Documentation retirée de la version publique."""

def _bornes(mois):
    """Documentation retirée de la version publique."""
    return f'{mois}-01', f'{mois}-{calendar.monthrange(int(mois[:4]), int(mois[5:7]))[1]:02d}'

def _chevauche(periode, periodes):
    """Documentation retirée de la version publique."""
    return any(periode[0] <= fin and periode[1] >= debut for debut, fin in periodes)

def _flux_vivant(conn, id_locataire, mois):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import sql_flux_vivant
    lus = _lignes(conn, "SELECT f.id_transaction AS id_transaction FROM flux_financiers f "
                        f"WHERE f.id_locataire = ? AND f.mois_facturation = ? AND {sql_flux_vivant('f')}", (id_locataire, mois))
    return lus[0]['id_transaction'] if lus else None

def _societe_du_locataire(conn, id_locataire):
    """Documentation retirée de la version publique."""
    lus = _lignes(conn, "SELECT b.id_societe AS id_societe FROM locataires l JOIN biens b ON b.id_bien = l.id_bien_affecte "
                        "WHERE l.id_locataire = ?", (id_locataire,))
    return (lus[0]['id_societe'] or '') if lus else None

def _mois_encaisses(conn, id_transaction):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import charger_paiements, date_iso_canonique
    banque, details = charger_paiements([id_transaction], conn=conn)
    dates = [jour for jour, _ in banque.get(id_transaction, {}).values()]
    dates += [jour for jour, _ in details.get(id_transaction, [])]
    lu = _lignes(conn, "SELECT date_encaissement, total_encaisse_reel FROM flux_financiers WHERE id_transaction = ?", (id_transaction,))[0]
    if str(lu['date_encaissement'] or '').strip() or (lu['total_encaisse_reel'] and not dates):
        dates.append(lu['date_encaissement'])
    lues = [date_iso_canonique(jour) for jour in dates]
    return None if None in lues else sorted({jour[:7] for jour in lues})

def _exercice_ferme(conn, id_societe, mois):
    """Documentation retirée de la version publique."""
    from db.ca3_deposees import _exercice_archive_contient, _exercices_ouverts_contenant
    from db.garde_exercice_clos import exercice_clos_contient
    for jour in _bornes(mois):
        if exercice_clos_contient(conn, id_societe, jour):
            return True
        if not _exercices_ouverts_contenant(conn, id_societe, jour) and _exercice_archive_contient(conn, id_societe, jour):
            return True
    return False

def _declaration_deposee(conn, id_societe, periodes):
    """Documentation retirée de la version publique."""
    from db import ca3_deposees, declarations_deposees
    from services import controle_tva
    deposees = [(c['periode_debut'], c['periode_fin'])
                for c in controle_tva.ca3_en_vigueur(ca3_deposees.ca3_de(conn, id_societe))]
    deposees += [(d['periode_debut'], d['periode_fin'])
                 for d in declarations_deposees.lister(conn, id_societe) if d['nature'] in ('CA3', 'CA12')]
    return next((p for p in deposees if _chevauche(p, periodes)), None)

def _tva_en_comptabilite(conn, id_societe, mois_proteges):
    """Documentation retirée de la version publique."""
    from db import ca3_deposees
    from services import controle_tva
    periodes = [_bornes(m) for m in mois_proteges]
    comptabilisees = controle_tva.comptabilisees_en_vigueur(ca3_deposees.comptabilisees_de(conn, id_societe))
    if any(_chevauche((c['periode_debut'], c['periode_fin']), periodes) for c in comptabilisees):
        return True
    ecritures = _lignes(
        conn, "SELECT e.date_ecriture AS date_ecriture, e.piece_date AS piece_date FROM cpt_lignes l "
              "JOIN cpt_ecritures e ON e.id_ecriture = l.id_ecriture "
              "WHERE e.id_societe = ? AND l.compte LIKE ? AND e.contrepassation_de IS NULL "
              "AND NOT EXISTS (SELECT 1 FROM cpt_ecritures c WHERE c.contrepassation_de = e.id_ecriture)", (id_societe, '4457%'))
    mois = set(mois_proteges)
    return any(str(e[cle] or '')[:7] in mois for e in ecritures for cle in ('date_ecriture', 'piece_date'))

def protection_du_loyer(conn, id_societe, id_transaction, mois):
    """Documentation retirée de la version publique."""
    from db.declarations_deposees import date_fr
    from db.factures_loyer import factures_des_flux
    from db.quittances_presentation import mois_en_lettres
    factures = factures_des_flux(conn, [id_transaction])
    if factures:
        return 'facture', {'numero': factures[0]['numero'], 'date': factures[0]['date']}
    if not id_societe:
        return None
    if _exercice_ferme(conn, id_societe, mois):
        return 'exercice', {}
    encaisses = _mois_encaisses(conn, id_transaction)
    if encaisses is None:
        return 'date_paiement', {}
    paye_ferme = next((m for m in encaisses if _exercice_ferme(conn, id_societe, m)), None)
    if paye_ferme:
        return 'exercice_paiement', {'paiement': mois_en_lettres(paye_ferme)}
    deposee = _declaration_deposee(conn, id_societe, [_bornes(m) for m in [mois] + encaisses])
    if deposee:
        return 'declaration', {'debut': date_fr(deposee[0]), 'fin': date_fr(deposee[1])}
    if _tva_en_comptabilite(conn, id_societe, [mois] + encaisses):
        return 'comptabilite', {}
    return None

def refus_du_recalcul(conn, id_locataire, id_societe, id_transaction, annee, trimestre):
    """Documentation retirée de la version publique."""
    from db.quittances_presentation import mois_du_trimestre, mois_en_lettres
    dernier = mois_du_trimestre(annee, trimestre)[2]
    protection = protection_du_loyer(conn, id_societe, id_transaction, dernier)
    if protection is None:
        return None
    motif, valeurs = protection
    texte = {'facture': TEXTE_FACTURE, 'exercice': TEXTE_EXERCICE, 'date_paiement': TEXTE_DATE_PAIEMENT,
             'exercice_paiement': TEXTE_EXERCICE_PAIEMENT, 'declaration': TEXTE_DECLARATION, 'comptabilite': TEXTE_COMPTABILITE}[motif]
    return texte.format(mois=mois_en_lettres(dernier), **valeurs)

def reglage_trimestriel_possible(conn, id_locataire, id_societe, annee, trimestre):
    """Documentation retirée de la version publique."""
    from db.quittances_presentation import mois_du_trimestre
    lus = _lignes(conn, "SELECT statut_locataire FROM locataires WHERE id_locataire = ?", (id_locataire,))
    if lus and lus[0]['statut_locataire'] == 'Sorti':
        return False
    if rythme_avis_verrouille(conn, id_locataire):
        return False
    id_transaction = _flux_vivant(conn, id_locataire, mois_du_trimestre(annee, trimestre)[2])
    if id_transaction is None:
        return False
    return refus_du_recalcul(conn, id_locataire, id_societe, id_transaction, annee, trimestre) is None

def recalculer_tva_du_dernier_mois(id_locataire, annee, trimestre):
    """Documentation retirée de la version publique."""
    from db import loyers
    from db.core import get_db_context
    from db.quittances_presentation import mois_du_trimestre, mois_en_lettres
    mois3 = list(mois_du_trimestre(annee, trimestre))
    incalculable = TEXTE_INCALCULABLE.format(mois=mois_en_lettres(mois3[2]))
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')

        flux3 = [_flux_vivant(conn, id_locataire, mois) for mois in mois3]
        id_societe = _societe_du_locataire(conn, id_locataire)
        if None in flux3 or id_societe is None:
            raise RefusRecalculTva(incalculable)
        id_transaction = flux3[2]
        refus = refus_du_recalcul(conn, id_locataire, id_societe, id_transaction, annee, trimestre)
        if refus is not None:
            raise RefusRecalculTva(refus)
        reste = tva_reste_du_flux(conn, id_transaction)
        if reste is None:
            raise RefusRecalculTva(incalculable)
        avant = _brut(_ligne_avant(conn, id_transaction))
        if avant[1] == reste:
            return None
        ecrire_tva_figee(conn, id_transaction, _Triplet((avant[0], reste, avant[2]), avant=avant, motif=JOURNAL_RECALCUL,
                                                        porte_reste=True))
        loyers.recaler_chaine_locataire(id_locataire, conn, cause='recalcul de la TVA du dernier mois du trimestre')
    return avant[1], reste
