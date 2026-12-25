"""Documentation retirée de la version publique."""
from flask import url_for
from markupsafe import Markup, escape

from db.core import connexion_de_lecture
from db.is_taux_reduit import societe_a_l_is
from db.quittances_presentation import montant_signe_fr

MODE = 'Dépense payée par le locataire'
NOTES_MIN, NOTES_MAX = 3, 80
PHRASE_NOTES = "Dites ce que le locataire a payé : il le lira sur son avis et sur sa quittance."
_SUITE_REFUS = (" Ne déduisez pas cette dépense du loyer : remboursez le locataire par un virement à part, et enregistrez "
                "la dépense avec une facture au nom de la société.")
PHRASE_TVA_BIEN = ("La TVA de ce bien n'est pas renseignée : indiquez-la d'abord sur la fiche du bien, puis notez ce "
                   "paiement.")
PHRASE_TVA_NON_LUE = "La TVA de ce bail n'a pas pu être lue : ce paiement n'est pas noté."

def _bien_du_locataire(conn, id_locataire):
    return conn.execute(
        "SELECT l.identite_complete, b.id_bien, b.id_societe FROM locataires l "
        "JOIN biens b ON b.id_bien = l.id_bien_affecte WHERE l.id_locataire = ?", (id_locataire,)).fetchone()

def _refus_du_bail(loc):
    """Documentation retirée de la version publique."""
    from services.mention_decompte import PHRASE_TVA, PHRASE_TVA_A_RENSEIGNER, refus_tva_du_locataire
    with connexion_de_lecture() as conn:
        societe = conn.execute(
            "SELECT s.* FROM locataires l JOIN biens b ON b.id_bien = l.id_bien_affecte "
            "JOIN societes s ON s.id_societe = b.id_societe WHERE l.id_locataire = ?",
            ((loc or {}).get('id_locataire'),)).fetchone()
    if societe is not None and societe_a_l_is(dict(societe)):
        return "Cette société est à l'impôt sur les sociétés." + _SUITE_REFUS
    phrase = refus_tva_du_locataire(loc)[0]
    if phrase is None:
        return None
    if phrase == PHRASE_TVA:
        return "Ce bail est soumis à la TVA." + _SUITE_REFUS
    if phrase == PHRASE_TVA_A_RENSEIGNER:
        return PHRASE_TVA_BIEN
    return PHRASE_TVA_NON_LUE

def jeton_deja_servi(jeton):
    """Documentation retirée de la version publique."""
    with connexion_de_lecture() as conn:
        return conn.execute('SELECT 1 FROM soumissions_paiement WHERE jeton = ?', (jeton,)).fetchone() is not None

def refus_du_paiement(loc, montant, notes, plafond):
    """Documentation retirée de la version publique."""
    refus = _refus_du_bail(loc)
    if refus:
        return refus
    if not NOTES_MIN <= len((notes or '').strip()) <= NOTES_MAX:
        return PHRASE_NOTES
    plafond = max(0, plafond or 0)
    if montant > plafond:
        if not plafond:
            return "Il ne reste rien à payer sur ce mois. Notez cette somme sur le mois suivant."
        reste = montant_signe_fr(plafond)
        return f"Il ne reste que {reste} à payer sur ce mois. Notez {reste} ici, et le reste sur le mois suivant."
    return None

def reste_du_mois(flux):
    """Documentation retirée de la version publique."""
    from db.entites import enrichir_lignes_flux
    return enrichir_lignes_flux([dict(flux)])[0].get('reste_mois')

def refus_a_la_saisie(flux, montant, mode, notes, jeton):
    """Documentation retirée de la version publique."""
    if mode != MODE or jeton_deja_servi(jeton):
        return None
    from db.entites import get_locataire
    return refus_du_paiement(get_locataire(flux.get('id_locataire')), montant, notes, reste_du_mois(flux))

def refus_a_la_correction(id_transaction, id_detail, montant):
    """Documentation retirée de la version publique."""
    with connexion_de_lecture() as conn:
        detail = conn.execute("SELECT montant_paye, mode_paiement, notes FROM flux_paiements_details "
                              "WHERE id = ? AND id_transaction = ?", (id_detail, id_transaction)).fetchone()
        flux = conn.execute('SELECT * FROM flux_financiers WHERE id_transaction = ?', (id_transaction,)).fetchone()
    if detail is None or flux is None or detail['mode_paiement'] != MODE or montant <= 0:
        return None
    from db.entites import get_locataire
    return refus_du_paiement(get_locataire(flux['id_locataire']), montant, detail['notes'],
                             (reste_du_mois(flux) or 0) + detail['montant_paye'])

def deductions_de_la_periode(id_locataire, mois=None, annee=None, trimestre=None):
    """Documentation retirée de la version publique."""
    if trimestre:
        debut = 3 * int(trimestre) - 2
        periode = [f'{int(annee)}-{m:02d}' for m in range(debut, debut + 3)]
    else:
        periode = [mois]
    with connexion_de_lecture() as conn:
        paiements = conn.execute(
            "SELECT d.montant_paye, d.notes FROM flux_paiements_details d "
            "JOIN flux_financiers f ON f.id_transaction = d.id_transaction "
            "WHERE f.id_locataire = ? AND COALESCE(f.archive, 0) = 0 AND d.mode_paiement = ? "
            f"AND f.mois_facturation IN ({', '.join('?' * len(periode))}) "
            "ORDER BY f.mois_facturation, d.date_paiement, d.id", (id_locataire, MODE, *periode)).fetchall()
    return [(p['montant_paye'], (p['notes'] or '').strip().rstrip(' .')) for p in paiements]

def phrase_du_document(deductions):
    """Documentation retirée de la version publique."""
    if not deductions:
        return ''
    if len(deductions) == 1:
        montant, note = deductions[0]
        return f"Dont {montant_signe_fr(montant)} réglés par une dépense que vous avez payée pour le bailleur : {note}."
    total = montant_signe_fr(sum(montant for montant, _ in deductions))
    detail = ' ; '.join(f'{note} ({montant_signe_fr(montant)})' for montant, note in deductions)
    return f"Dont {total} réglés par des dépenses que vous avez payées pour le bailleur : {detail}."

def bloc_du_document(id_locataire, mois=None, annee=None, trimestre=None):
    """Documentation retirée de la version publique."""
    phrase = phrase_du_document(deductions_de_la_periode(id_locataire, mois, annee, trimestre))
    return Markup('\n<p class="ligne" data-testid="paye-par-locataire">%s</p>') % phrase if phrase else Markup('')

def nom_du_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    with connexion_de_lecture() as conn:
        ligne = _bien_du_locataire(conn, id_locataire)
    return (ligne['identite_complete'] or '') if ligne else ''

def message_apres_paiement(id_locataire, montant, notes, date_paiement):
    """Documentation retirée de la version publique."""
    with connexion_de_lecture() as conn:
        ligne = _bien_du_locataire(conn, id_locataire)
    adresse = url_for('depenses.depense_ajouter', montant=f'{montant // 100}.{montant % 100:02d}',
                      libelle=(notes or '').strip(), date=date_paiement, paye_par='tiers', id_locataire=id_locataire,
                      id_societe=ligne['id_societe'] if ligne else '', id_bien=ligne['id_bien'] if ligne else '')
    return Markup("Enregistrez aussi la dépense, à la même date, avec sa facture et en « non récupérable » : sinon elle "
                  "ne sera pas déduite de vos revenus. "
                  '<a href="%s" data-testid="paiement-enregistrer-la-depense">Enregistrer la dépense</a>') % escape(adresse)
