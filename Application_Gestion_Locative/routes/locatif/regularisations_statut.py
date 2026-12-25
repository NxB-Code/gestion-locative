"""Documentation retirée de la version publique."""
from database import fetchone
from flask import abort
from database import get_regularisation
from db.core import connexion_de_lecture
from db.regularisation_banque import lignes_a_noter
from db.regularisation_paiements import SQL_PORTE_UN_PAIEMENT
from db.loyers import (
    get_depense_generee_pour_regularisation, ligne_ecrite_par_le_guide, resoudre_cible_depense_regularisation,
)
from db.rapprochement_regularisation import (
    get_rapprochements_par_regularisation, STATUTS_VALIDES as STATUTS_RAPPROCHEMENT, TYPES_FLUX_VALIDES,
)
from services.mention_decompte import avertissement_de_la_regularisation
from routes.locatif._vues_contextuelles import render_operations

STATUTS_REGULARISATION = ('A régulariser', 'Régularisé')
STATUT_INITIAL = 'A régulariser'
MESSAGE_PAIEMENT_NOTE = "Un paiement est noté sur cette régularisation : retirez-le d'abord."
_SQL_STATUT_ET_PAIEMENT = ("SELECT r.statut, " + SQL_PORTE_UN_PAIEMENT + " AS paye FROM regularisations_charges r "
                           "WHERE r.id_reg = ?")

def statut_a_ecrire(poste, en_base):
    """Documentation retirée de la version publique."""
    existe = en_base is not None
    actuel = en_base['statut'] if existe else None
    if poste is None:
        return (actuel if existe else STATUT_INITIAL), None
    if poste in STATUTS_REGULARISATION:
        if existe and en_base.get('paye') and actuel == 'Régularisé' and poste != actuel:
            return None, MESSAGE_PAIEMENT_NOTE
        return poste, None
    if existe and poste == (actuel or ''):
        return actuel, None
    return None, (f"le statut « {poste[:60]} » n'est pas proposé dans le champ « Statut » : choisissez « A régulariser » "
                  "ou « Régularisé ». Rien n'a été enregistré.")

def appliquer_statut(f, annee):
    """Documentation retirée de la version publique."""
    en_base = fetchone(_SQL_STATUT_ET_PAIEMENT, (f"REG-{annee}-{f.get('id_locataire', '')}",))
    valeur, motif = statut_a_ecrire(f.get('statut'), en_base)
    copie = f.copy()
    if motif:
        copie['statut'] = en_base['statut'] if en_base else STATUT_INITIAL
        return f, {'refus': motif, 'extra': {'saisie': copie}, 'brut': motif == MESSAGE_PAIEMENT_NOTE}
    copie['statut'] = valeur
    return copie, None

def statuts_du_guide(form, ids, annee):
    """Documentation retirée de la version publique."""
    statuts, refuses, payes = {}, [], []
    for id_loc in ids:

        with connexion_de_lecture() as conn:
            ligne = ligne_ecrite_par_le_guide(conn, id_loc, annee,
                                              form.get(f'id_reg_{id_loc}') or f"REG-{annee}-{id_loc}")
            en_base = (conn.execute(_SQL_STATUT_ET_PAIEMENT, (ligne['id_reg'],)).fetchone()
                       if ligne is not None else None)
        statuts[id_loc], motif = statut_a_ecrire(form.get(f'statut_{id_loc}'),
                                                 dict(en_base) if en_base is not None else None)
        if motif:
            (payes if motif == MESSAGE_PAIEMENT_NOTE else refuses).append(id_loc)
    return statuts, refuses, payes

def message_guide_dossiers_payes(noms):
    return "Ligne non enregistrée pour : " + ', '.join(noms) + ". " + MESSAGE_PAIEMENT_NOTE

def message_guide_statuts_refuses(noms):
    return ("Statut non proposé pour : " + ', '.join(noms) + ". Ces lignes n'ont pas été enregistrées — choisissez "
            "« A régulariser » ou « Régularisé » dans la liste du champ « Statut ».")

STATUT_REGULARISE = 'Régularisé'
MESSAGE_SANS_DATE_UNITAIRE = ("Le statut « Régularisé » demande une date : renseignez le champ « Date de régularisation ». "
                              "Rien n'a été enregistré.")
MESSAGE_SANS_DATE_GUIDE = ("Le statut « Régularisé » demande une date : renseignez le champ « Date de régularisation » "
                           "en haut du guide. Rien n'a été enregistré.")

def refus_regularise_sans_date(f):
    """Documentation retirée de la version publique."""
    if f.get('statut') == STATUT_REGULARISE and not date_du_guide(f):
        return {'refus': MESSAGE_SANS_DATE_UNITAIRE, 'extra': {'saisie': f}, 'brut': True}
    return None

def date_du_guide(form):
    """Documentation retirée de la version publique."""
    from datetime import date
    brut = (form.get('date_reg') or '').strip()
    try:
        return date.fromisoformat(brut).isoformat()
    except ValueError:
        return ''

def guide_refuse_sans_date(annee, statuts_guide, ids_valides, date_guide, ids_reg_postes):
    """Documentation retirée de la version publique."""
    if date_guide:
        return False
    for id_loc in ids_valides:
        if statuts_guide.get(id_loc) != STATUT_REGULARISE:
            continue
        with connexion_de_lecture() as conn:
            ligne = ligne_ecrite_par_le_guide(conn, id_loc, annee,
                                              ids_reg_postes.get(id_loc) or f"REG-{annee}-{id_loc}")
        if ligne is None or ligne['archive'] not in (0, None) or not (ligne['date_reg'] or '').strip():
            return True
    return False

def _sans_date(r):
    return (r.get('statut') == STATUT_REGULARISE and not r.get('archive') and not (r.get('date_reg') or '').strip())

def regularisations_sans_date(regs):
    """Documentation retirée de la version publique."""
    return [r for r in regs if _sans_date(r)]

def contexte_alerte_sans_date(n, annee, filtres=None):
    """Documentation retirée de la version publique."""
    from flask import url_for
    if n <= 0:
        return {'alerte_sans_date': '', 'lien_sans_date': ''}
    texte = (f"{n} régularisations sans date : elles n'apparaîtront sur aucune quittance." if n >= 2
             else "1 régularisation sans date : elle n'apparaîtra sur aucune quittance.")
    return {'alerte_sans_date': texte, 'lien_sans_date': url_for('locatif.regularisation_liste', **{**(filtres or {}), 'annee': annee, 'sans_date': 1})}

def contexte_alerte_guide(annee):
    """Documentation retirée de la version publique."""
    ligne = fetchone("SELECT COUNT(*) AS n FROM regularisations_charges WHERE annee = ? AND statut = ? "
                     "AND (archive = 0 OR archive IS NULL) AND (date_reg IS NULL OR TRIM(date_reg) = '')",
                     (int(annee), STATUT_REGULARISE))
    return contexte_alerte_sans_date(ligne['n'], annee)

def phrase_statut(avant, apres):
    """Documentation retirée de la version publique."""
    if (avant or '') == (apres or ''):
        return ''
    return f" Le statut passera de « {avant or '(vide)'} » à « {apres or '(vide)'} »."

def phrase_notes(notes_actuelles, notes_saisies):
    """Documentation retirée de la version publique."""
    if notes_saisies == notes_actuelles:
        return " Pour les notes : le texte restera identique." if notes_actuelles else " Pour les notes : le champ restera vide."
    if not notes_saisies:
        return " Pour les notes : le texte existant sera effacé, car le champ Notes est vide."
    return " Pour les notes : le texte saisi dans le formulaire remplacera le texte existant."

def phrase_archive(existante):
    """Documentation retirée de la version publique."""
    return (" Cette régularisation avait été archivée"
            + (' le ' + existante['date_archive'][:10] if existante['date_archive'] else '')
            + " : l'enregistrer la réactivera et elle reparaîtra dans la liste.")

def _page_rapprochement_regularisation(id_reg, saisie=None):
    reg = get_regularisation(id_reg)
    if not reg:
        abort(404)

    rapprochements = get_rapprochements_par_regularisation(id_reg)

    depense_generee = get_depense_generee_pour_regularisation(id_reg)
    lien_constats, annee_depart = '', ''
    cible_depense = resoudre_cible_depense_regularisation(reg)
    if cible_depense and not reg.get('archive'):
        from db.operations import date_depart_fiscale
        from db.constats_charges import lien_carte
        depart = date_depart_fiscale(reg.get('id_locataire'))
        if depart:
            annee_depart = int(depart[:4])
            lien_constats = lien_carte(cible_depense['id_societe'], annee_depart)
    return render_operations(
        'regularisation_rapprochement.html',
        reg=reg,
        rapprochements=rapprochements,
        a_noter=lignes_a_noter(id_reg, rapprochements),
        statuts_rapprochement=sorted(STATUTS_RAPPROCHEMENT),
        types_flux=sorted(TYPES_FLUX_VALIDES),
        depense_generee=depense_generee,
        lien_constats=lien_constats,
        annee_depart=annee_depart,
        avertissement_regularisation=avertissement_de_la_regularisation(reg),
        saisie=saisie or {},
    )
