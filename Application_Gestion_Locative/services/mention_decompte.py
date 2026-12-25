"""Documentation retirée de la version publique."""
import logging
from datetime import date

from db.deduction_loi import (COMMERCIAL, HABITATION, MOBILITE, est_logement, est_precaire, famille_regime, regime_loi_1989)

FAMILLE_VIDE = 'vide'
FAMILLE_MEUBLE = 'meuble'
FAMILLE_COMMERCIAL = 'commercial'

LOI_89 = "loi n° 89-462 du 6 juillet 1989"

REGLES_DATEES = {
    'forfait_mobilite': {
        'texte': "en bail mobilité",
        'article': f"article 25-18 de la {LOI_89}",
        'source': "Loi 89-462, art. 25-18 (LEGIARTI000037649100)",
        'effet': '2018-11-25',
    },
    'forfait_meuble': {
        'texte': "en location meublée au forfait",
        'article': f"article 25-10, 2°, de la {LOI_89}",
        'source': "Loi 89-462, art. 25-10, 2° (LEGIARTI000028779195)",
        'effet': '2014-03-27',
    },
    'meuble_provisions': {
        'texte': "logement meublé loué avec provisions pour charges",
        'article': f"articles 25-10, 1°, et 23 de la {LOI_89}",
        'source': "Loi 89-462, art. 25-10, 1° (LEGIARTI000028779195)",
        'effet': '2014-03-27',
    },
    'vide_art_23': {
        'texte': "",
        'article': "Article 23 de la loi 89-462 du 6 juillet 1989",
        'citation_courte': "Art. 23 loi 89-462",
        'source': "Loi 89-462, art. 23 (LEGIARTI000041587263)",
        'effet': '2021-07-01',
    },
    'commercial_l145_40_2': {
        'texte': "",
        'article': "L. 145-40-2",
        'source': "C. com., art. L. 145-40-2 (LEGIARTI000029103688)",
        'effet': '2014-09-01',
    },
    'commercial_r145_36': {
        'texte': "",
        'article': "R. 145-36",
        'source': "C. com., art. R. 145-36 (LEGIARTI000029704640)",
        'effet': '2014-11-06',
    },
}

CLE_COMMERCIAL_DATE = ('commercial_l145_40_2', 'commercial_r145_36')

def date_effet(cle):
    """Documentation retirée de la version publique."""
    return REGLES_DATEES[cle]['effet']

def date_effet_commercial():
    """Documentation retirée de la version publique."""
    return max(date_effet(cle) for cle in CLE_COMMERCIAL_DATE)

def base_legale_mention(famille):
    """Documentation retirée de la version publique."""
    if famille == FAMILLE_MEUBLE:
        regle = REGLES_DATEES['meuble_provisions']
        return f"{regle['article']} ({regle['texte']})."
    if famille == FAMILLE_COMMERCIAL:
        premier, second = (REGLES_DATEES[cle]['article'] for cle in CLE_COMMERCIAL_DATE)
        return f"articles {premier} et {second} du code de commerce."
    if famille == FAMILLE_VIDE:
        return f"{REGLES_DATEES['vide_art_23']['article']}."
    return ''

def regime_du_logement(loc, bail=None):
    """Documentation retirée de la version publique."""
    regime = ((bail or {}).get('regime_location') or '').strip()
    return regime or ((loc or {}).get('regime_location') or '').strip()

def _plat(regime):
    return (regime or '').strip().lower().replace('é', 'e')

def bail_signe_du_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    from database import get_bail_en_cours
    from db.core import fetchone
    bail = get_bail_en_cours(id_locataire)
    if bail and (bail.get('statut') or '').strip() == 'Brouillon':
        bail = fetchone(
            """SELECT * FROM baux WHERE id_locataire=? AND statut IN ('Signé', 'Actif', 'Importé', 'En cours')
               ORDER BY version DESC, date_debut DESC LIMIT 1""", (id_locataire,))
    return bail or None

def _date_iso(texte):
    try:
        return date.fromisoformat(str(texte or '').strip()[:10]).isoformat()
    except ValueError:
        return None

def date_conclusion_ou_renouvellement(loc, bail=None):
    """Documentation retirée de la version publique."""
    dates = []
    if bail and not bail.get('reconstitue'):
        dates.append(_date_iso(bail.get('date_signature')))
    dates.append(_date_iso((loc or {}).get('date_dernier_renouvellement')))
    connues = [d for d in dates if d]
    return max(connues) if connues else None

ECRAN_BIEN = 'bien'
ECRAN_LOCATAIRE = 'locataire'

def _phrase_forfait(cle, conseil):
    regle = REGLES_DATEES[cle]
    return (f"Pas de régularisation pour ce bail : {regle['texte']}, les charges sont un forfait versé avec le loyer, "
            f"sans régularisation ({regle['article']}). {conseil}")

PHRASE_MOBILITE = _phrase_forfait('forfait_mobilite', "Si le régime est faux, corrigez-le sur la fiche du bien.")
PHRASE_MEUBLE_FORFAIT = _phrase_forfait(
    'forfait_meuble', "Si c'est le type de charges qui est faux, corrigez-le sur la fiche du locataire.")
PHRASE_COMMERCIAL_FORFAIT = ("Pas de régularisation pour ce bail : le bail commercial prévoit un forfait de charges, "
                             "sans régularisation. Si le mode de charges est faux, corrigez-le sur la fiche du "
                             "locataire.")

def _phrase_forfait_de_la_fiche(loc, regime=''):
    """Documentation retirée de la version publique."""
    nom = (loc.get('identite_complete') or '').strip() or "Ce locataire"
    debut = f"Impossible : {nom} est au forfait de charges. La régularisation ne s'applique qu'aux charges provisionnelles"
    if famille_regime(regime_loi_1989(regime, loc.get('type_lot'))) == HABITATION:
        return f"{debut} ({REGLES_DATEES['vide_art_23']['citation_courte']})."
    return f"{debut}. Si le type de charges est faux, corrigez-le sur la fiche du locataire."

PHRASE_FORFAIT_CONTRACTUEL_AUTRE_REGIME = ("Les charges de ce bail commercial sont forfaitaires et ne peuvent pas "
                                           "être régularisées.")

PHRASE_TVA = ("Ce bail est soumis à la TVA : le logiciel n'établit pas encore la régularisation de ses charges. "
              "Établissez-la hors du logiciel.")
PHRASE_TVA_A_RENSEIGNER = ("La TVA de ce bien n'est pas renseignée : le logiciel ne peut pas établir la régularisation "
                           "de ses charges. Complétez d'abord la fiche du bien.")
PHRASE_TVA_ILLISIBLE = "La TVA de ce bail n'a pas pu être lue : la régularisation n'est pas établie."

def _loyers_avec_tva(conn, id_locataire):
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_echeance import TAXE, contexte_tva_du_bien
    bien = conn.execute(
        "SELECT l.id_bien_affecte FROM locataires l WHERE l.id_locataire = ? AND EXISTS (SELECT 1 FROM flux_financiers f "
        "WHERE f.id_locataire = l.id_locataire AND COALESCE(f.tva_appelee, 0) <> 0 "
        "AND COALESCE(f.statut_paiement, '') <> 'Annulé')", (id_locataire,)).fetchone()
    return bool(bien and bien[0]) and contexte_tva_du_bien(conn, bien[0]).statut == TAXE

def refus_tva_du_locataire(loc):
    """Documentation retirée de la version publique."""
    if not loc or not loc.get('id_locataire'):
        return None, ()
    try:
        from db.core import connexion_de_lecture
        from db.tva_saisie import preneurs_soumis_a_la_tva
        with connexion_de_lecture() as conn:
            soumis, a_renseigner = preneurs_soumis_a_la_tva(conn, [loc])
            avec_tva = loc['id_locataire'] in soumis or _loyers_avec_tva(conn, loc['id_locataire'])
    except Exception:
        logging.getLogger(__name__).warning("Statut TVA illisible pour %s : régularisation refusée",
                                            loc['id_locataire'], exc_info=True)
        return PHRASE_TVA_ILLISIBLE, ()
    if loc['id_locataire'] in a_renseigner:
        return PHRASE_TVA_A_RENSEIGNER, (ECRAN_BIEN,)
    if avec_tva:
        return PHRASE_TVA, ()
    return None, ()

def _decision_du_locataire(loc, bail):
    """Documentation retirée de la version publique."""
    raison, ecrans = _decision(loc, bail)
    if raison is None:
        return refus_tva_du_locataire(loc)
    return raison, ecrans

def _decision(loc, bail=None):
    """Documentation retirée de la version publique."""
    loc = loc or {}
    regime = regime_du_logement(loc, bail)
    famille = famille_regime(regime)
    forfait = (loc.get('type_charges') or '').strip() == 'Forfait'
    if famille == MOBILITE:
        return PHRASE_MOBILITE, (ECRAN_BIEN,)
    if famille == HABITATION and _plat(regime) == 'meuble' and forfait:
        return PHRASE_MEUBLE_FORFAIT, (ECRAN_LOCATAIRE,)
    if (famille == COMMERCIAL and not est_precaire(regime)
            and (loc.get('mode_charges_commercial') or '').strip() == 'forfait_contractuel'):
        return PHRASE_COMMERCIAL_FORFAIT, (ECRAN_LOCATAIRE,)
    if forfait:
        return _phrase_forfait_de_la_fiche(loc, regime), (ECRAN_LOCATAIRE,)
    if (loc.get('mode_charges_commercial') or '').strip() == 'forfait_contractuel':
        return PHRASE_FORFAIT_CONTRACTUEL_AUTRE_REGIME, (ECRAN_LOCATAIRE,)
    return None, ()

def regularisation_possible(loc, bail=None):
    """Documentation retirée de la version publique."""
    raison, _ecrans = _decision(loc, bail)
    return raison is None, raison

def issue_sans_regularisation_du_locataire(loc):
    """Documentation retirée de la version publique."""
    if not loc:
        return None
    raison, ecrans = _decision_du_locataire(loc, bail_signe_du_locataire(loc['id_locataire']))
    if raison is None:
        return None
    return {'ecrans': ecrans, 'id_locataire': loc['id_locataire'], 'id_bien': (loc.get('id_bien_affecte') or '')}

def issue_sans_regularisation(id_locataire):
    from database import get_locataire_pour_avis
    return issue_sans_regularisation_du_locataire(get_locataire_pour_avis(id_locataire))

def regularisation_possible_du_locataire(loc):
    """Documentation retirée de la version publique."""
    if not loc:
        return True, None
    raison, _ecrans = _decision_du_locataire(loc, bail_signe_du_locataire(loc['id_locataire']))
    return raison is None, raison

def raison_sans_regularisation(id_locataire):
    """Documentation retirée de la version publique."""
    from database import get_locataire_pour_avis
    return regularisation_possible_du_locataire(get_locataire_pour_avis(id_locataire))[1]

def avec_decision_regularisation(locataires):
    """Documentation retirée de la version publique."""
    from database import get_locataire_pour_avis
    lignes = []
    for ligne in locataires:
        fiche = get_locataire_pour_avis(ligne['id_locataire'])
        possible, raison = regularisation_possible_du_locataire(fiche) if fiche else (True, None)
        lignes.append({**ligne, 'regularisation_possible': possible, 'regularisation_raison': raison or ''})
    return lignes

def contexte_document(loc):
    """Documentation retirée de la version publique."""
    famille = famille_mention_du_locataire(loc)
    alerte = avertissement_regularisation_existante(loc, bail_signe_du_locataire(loc['id_locataire'])) if loc else None
    return {'mention_famille': famille, 'mention_base_legale': base_legale_mention(famille),
            'avertissement_regularisation': alerte}

MOTIF_FICHE_FORFAIT = "la fiche indique aujourd'hui un forfait de charges"
MOTIF_BIEN_MOBILITE = "le bien est aujourd'hui en bail mobilité"
MOTIF_BIEN_MEUBLE_FORFAIT = "le bien est aujourd'hui en meublé au forfait"
AVERTISSEMENT_REGULARISATION = ("Cette régularisation est enregistrée, mais {motif} : vérifiez qu'elle était due "
                                "avant de remettre ce document.")

def avertissement_regularisation_existante(loc, bail=None):
    """Documentation retirée de la version publique."""
    raison, _ecrans = _decision(loc, bail)
    if raison is None:
        return None
    motif = {PHRASE_MOBILITE: MOTIF_BIEN_MOBILITE,
             PHRASE_MEUBLE_FORFAIT: MOTIF_BIEN_MEUBLE_FORFAIT}.get(raison, MOTIF_FICHE_FORFAIT)
    return AVERTISSEMENT_REGULARISATION.format(motif=motif)

def avertissement_regularisation_du_locataire(loc):
    """Documentation retirée de la version publique."""
    if not loc:
        return None
    phrases = (avertissement_regularisation_existante(loc, bail_signe_du_locataire(loc['id_locataire'])),
               refus_tva_du_locataire(loc)[0])
    return "\n".join(phrase for phrase in phrases if phrase) or None

def avertissement_de_la_regularisation(reg):
    """Documentation retirée de la version publique."""
    from database import get_locataire_pour_avis
    from services.documents_regularisation import alertes_d_ecran
    if not reg or not reg.get('id_locataire'):
        return None
    loc = get_locataire_pour_avis(reg['id_locataire'])
    phrases = [avertissement_regularisation_du_locataire(loc), *alertes_d_ecran(reg, loc)]
    return "\n".join(phrase for phrase in phrases if phrase) or None

def avec_avertissement_regularisation(regs):
    """Documentation retirée de la version publique."""
    return [{**reg, 'avertissement_regularisation': avertissement_de_la_regularisation(reg)} for reg in regs]

def famille_mention_decompte(loc, bail=None):
    """Documentation retirée de la version publique."""
    loc = loc or {}
    regime = regime_du_logement(loc, bail)
    famille = famille_regime(regime)
    if famille == HABITATION:

        if not est_logement(loc.get('type_lot')):
            return None
        if _plat(regime) in ('vide', 'mixte'):
            return FAMILLE_VIDE
        if _plat(regime) == 'meuble':
            return FAMILLE_MEUBLE
        return None
    if famille == COMMERCIAL and _plat(regime).startswith('commercial'):

        reference = date_conclusion_ou_renouvellement(loc, bail)
        if reference and reference >= date_effet_commercial():
            return FAMILLE_COMMERCIAL
    return None

def famille_mention_du_locataire(loc):
    """Documentation retirée de la version publique."""
    if not loc:
        return None
    return famille_mention_decompte(loc, bail_signe_du_locataire(loc['id_locataire']))

def loi_89_s_applique(loc, bail=None):
    """Documentation retirée de la version publique."""
    loc = loc or {}
    return (famille_regime(regime_du_logement(loc, bail)) == HABITATION
            and est_logement(loc.get('type_lot')))

def loi_89_s_applique_au_locataire(loc):
    if not loc:
        return False
    return loi_89_s_applique(loc, bail_signe_du_locataire(loc['id_locataire']))
