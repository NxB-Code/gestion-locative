"""Documentation retirée de la version publique."""
from urllib.parse import quote

from db.core import fetchone
from db.formes_juridiques import NATURES_SANS_2072, nature_fiscale_entite
from db.plancher import annee_plancher

def get_reintegration_copro(id_societe, annee):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    row = fetchone(
        """
        SELECT montant FROM reintegrations_provisions_copro
        WHERE id_societe = ? AND annee = ? AND COALESCE(archive, 0) = 0
        """,
        (id_societe, annee),
    )
    return int(row['montant']) if row else 0

def point_copro_n1_inconnue(id_societe, annee):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    n1 = annee - 1

    soc = fetchone("SELECT regime_fiscal, forme_juridique FROM societes WHERE id_societe = ?", (id_societe,))
    if not soc or (soc['regime_fiscal'] or '').strip() != 'IR':
        return None
    if reintegration_copro_existe(id_societe, annee):
        return None
    if n1 >= annee_plancher():
        return None
    cause = 'avant_plancher'
    pourquoi = "le logiciel ne contient pas cette année"

    ligne = ("La ligne 230 de la 2044" if nature_fiscale_entite(soc.get('forme_juridique')) in NATURES_SANS_2072
             else "La ligne 14 de la 2072 (230 de la 2044)")

    fonds = ((f" La cotisation au fonds de travaux n'est pas déductible : si la ligne des provisions pour charges de "
              f"copropriété (229 de la 2044) déposée pour {n1} la comprenait, la régularisation à saisir est au moins égale à "
              f"la cotisation versée en {n1} : si la proposition calculée sur cette page est inférieure, saisissez cette "
              "cotisation ; sinon gardez la proposition, qui la compte déjà (ne l'y ajoutez pas). Si la ligne déposée "
              "l'excluait, ne la comptez pas : la proposition calculée, qui suppose qu'elle la comprenait, est alors trop "
              "haute (voie probable, à confirmer avec le cabinet).")
             )
    return {
        'code': 'copro_n1_inconnue',
        'cause': cause,
        'message': (f"Provisions de copropriété déduites en {n1} : inconnues ({pourquoi}). "
                    f"{ligne} vaut 0 faute de données : saisissez le "
                    "montant à réintégrer (0,00 € si rien à réintégrer)." + fonds),
        'lien': f"/fiscal/2072/{quote(str(id_societe), safe='')}?annee={annee}",
        'libelle_lien': 'Saisir la régularisation',
    }

def reintegration_copro_existe(id_societe, annee):
    """Documentation retirée de la version publique."""
    row = fetchone(
        """
        SELECT 1 AS present FROM reintegrations_provisions_copro
        WHERE id_societe = ? AND annee = ? AND COALESCE(archive, 0) = 0
        """,
        (id_societe, int(annee)),
    )
    return row is not None
