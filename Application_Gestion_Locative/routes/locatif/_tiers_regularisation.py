# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from database import fetchone

def _bien_du_locataire(id_locataire: str) -> str:
    """Documentation retirée de la version publique."""
    if not id_locataire:
        return ''
    row = fetchone(
        "SELECT id_bien_affecte FROM locataires WHERE id_locataire = ?",
        (id_locataire,))
    return (row or {}).get('id_bien_affecte') or ''

_PHRASES_DETACHEMENT = {
    'sans_bien': (
        "ce locataire n'est affecté à aucun bien, donc aucun tiers ne peut y "
        "être rattaché. L'affectation se fait sur la fiche du locataire."),

    'absent_liste': (
        "il ne porte plus le statut Actif -- il ne figure donc plus dans la "
        "liste de choix de cet écran. Remettez-le en statut Actif depuis sa "
        "propre fiche."),

    'mandat_clos': (
        "aucun mandat en cours ne le rattache au bien de ce locataire. Il reste "
        "pourtant proposé dans la liste de choix, qui ne regarde que son statut : "
        "créez un nouveau mandat depuis la fiche du tiers, avec le bouton "
        "« Mandater un bien » et sa vraie nouvelle date de début."),

    'absent_liste_et_mandat_clos': (
        "DEUX choses le bloquent, et faire l'une sans l'autre ne suffira pas. "
        "Il ne porte plus le statut Actif, donc il ne figure plus dans la liste "
        "de choix de cet écran ; et aucun mandat en cours ne le rattache au bien "
        "de ce locataire. Remettez-le en statut Actif depuis sa propre fiche, "
        "PUIS créez un nouveau mandat depuis cette même fiche, avec le bouton "
        "« Mandater un bien » et sa vraie nouvelle date de début."),
    'introuvable': (
        "il n'existe plus dans le référentiel des tiers -- il en a été supprimé. "
        "Recréez-le depuis le référentiel, puis rattachez-le au bien."),

    'indetermine': (
        "la cause exacte n'a pas pu être déterminée. Vérifiez son statut sur sa "
        "fiche, et son mandat sur la fiche du bien."),
}

def _cause_detachement_tiers(id_tiers: str, id_bien: str,
                             est_syndic: bool) -> str:
    """Documentation retirée de la version publique."""
    if not id_bien:
        return 'sans_bien'
    if est_syndic:
        table, col, table_lien, col_fin = (
            'syndics', 'id_syndic', 'bien_syndics', 'date_fin')
    else:
        table, col, table_lien, col_fin = (
            'gestionnaires', 'id_gestionnaire', 'bien_gestionnaires',
            'date_fin_mandat')
    row = fetchone("SELECT statut FROM %s WHERE %s = ?" % (table, col),
                   (id_tiers,))
    if row is None:
        return 'introuvable'

    _dans_la_liste = (row.get('statut') == 'Actif')
    _mandat_ouvert = bool(fetchone(
        "SELECT 1 FROM %s WHERE id_bien = ? AND %s = ? "
        "AND COALESCE(%s, '') = '' LIMIT 1" % (table_lien, col, col_fin),
        (id_bien, id_tiers)))
    if not _dans_la_liste and not _mandat_ouvert:
        return 'absent_liste_et_mandat_clos'
    if not _dans_la_liste:
        return 'absent_liste'
    if not _mandat_ouvert:
        return 'mandat_clos'
    return 'indetermine'

def _syndic_actif_rattache_au_bien(id_syndic: str, id_bien: str) -> bool:
    """Documentation retirée de la version publique."""
    if not id_syndic or not id_bien:
        return False
    row = fetchone(
        """
        SELECT 1
        FROM bien_syndics bs
        JOIN syndics s ON s.id_syndic = bs.id_syndic
        WHERE bs.id_bien = ?
          AND bs.id_syndic = ?
          AND COALESCE(bs.date_fin, '') = ''
          AND COALESCE(s.statut, 'Actif') = 'Actif'
        LIMIT 1
        """,
        (id_bien, id_syndic),
    )
    return bool(row)

def _gestionnaire_actif_rattache_au_bien(id_gestionnaire: str, id_bien: str) -> bool:
    """Documentation retirée de la version publique."""
    if not id_gestionnaire or not id_bien:
        return False
    row = fetchone(
        """
        SELECT 1
        FROM bien_gestionnaires bg
        JOIN gestionnaires g ON g.id_gestionnaire = bg.id_gestionnaire
        WHERE bg.id_bien = ?
          AND bg.id_gestionnaire = ?
          AND COALESCE(bg.date_fin_mandat, '') = ''
          AND COALESCE(g.statut, 'Actif') = 'Actif'
        LIMIT 1
        """,
        (id_bien, id_gestionnaire),
    )
    return bool(row)

_MENU_TIERS = {'syndic': 'Patrimoine > Syndics', 'gestionnaire': 'Patrimoine > Gestionnaires'}

def _geste_tiers_non_rattache(libelle: str, id_tiers: str, id_bien: str) -> str:
    """Documentation retirée de la version publique."""
    issue = (f" Ou choisissez « — Aucun — » pour enregistrer sans {libelle}. "
             "Rien n'a été enregistré.")
    menu = _MENU_TIERS[libelle]

    if not id_bien:
        return (
            f"Ce locataire n'est d'ailleurs affecté à AUCUN bien : aucun "
            f"{libelle} ne peut lui être rattaché tant que ce n'est pas "
            f"corrigé. Affectez-lui son bien depuis sa fiche de locataire." +
            issue)

    cause = _cause_detachement_tiers(id_tiers, id_bien, libelle == 'syndic')

    if cause == 'introuvable':
        return (
            f"Ce {libelle} n'existe plus dans le référentiel : il en a été "
            f"supprimé. Recréez-le depuis {menu}, puis mandatez-le sur "
            "ce bien avec le bouton « Mandater un bien » de sa fiche." + issue)

    if cause == 'absent_liste':

        return (
            f"Son mandat sur ce bien est pourtant en cours : ce qui bloque est "
            f"son statut, qui n'est plus Actif. Remettez-le en statut Actif "
            f"depuis sa fiche ({menu})." + issue)

    if cause == 'absent_liste_et_mandat_clos':
        return (
            f"DEUX choses le bloquent, et faire l'une sans l'autre ne suffira "
            f"pas : son statut n'est plus Actif, et aucun mandat en cours ne le "
            f"rattache à ce bien. Remettez-le en statut Actif depuis sa fiche "
            f"({menu}), PUIS mandatez-le sur ce bien avec le bouton "
            "« Mandater un bien » de cette même fiche." + issue)

    return (
        f"Ouvrez sa fiche ({menu}) et mandatez-le sur ce bien avec le "
        f"bouton « Mandater un bien » — la fiche du bien, elle, n'offre plus ce "
        f"formulaire dès qu'un {libelle} y est rattaché." + issue)
