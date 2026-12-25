"""Documentation retirée de la version publique."""

from services.refus_metier import RefusMetier

MIGRATION_ID = '20261021_depenses_part_teom'

class PartTeomInvalide(RefusMetier):
    """Documentation retirée de la version publique."""

def migrer_depenses_part_teom(conn):
    """Documentation retirée de la version publique."""
    colonnes = {r[1] for r in conn.execute('PRAGMA table_info(depenses)')}
    if 'part_teom' not in colonnes:
        conn.execute('ALTER TABLE depenses ADD COLUMN part_teom INTEGER DEFAULT NULL')

def valider_part_teom(texte, montant_centimes):
    """Documentation retirée de la version publique."""
    brut = str(texte if texte is not None else '').strip()
    if not brut:
        return None
    from helpers import euros_to_cents_ou_none, montant_fr
    part = euros_to_cents_ou_none(brut)
    if part is None:
        raise PartTeomInvalide(
            f"La part TEOM « {brut} » n'est pas un montant lisible : saisissez-la en euros "
            "(0 s'il n'y a pas de TEOM sur l'avis), ou laissez le champ vide.")
    if part < 0:
        raise PartTeomInvalide("La part TEOM ne peut pas être négative : saisissez 0 s'il n'y a pas de TEOM sur l'avis.")
    if part > int(montant_centimes or 0):
        raise PartTeomInvalide(
            f"La part TEOM ({montant_fr(part)}) dépasse le montant de la dépense ({montant_fr(int(montant_centimes or 0))}) : "
            "saisissez la TEOM seule, telle qu'elle figure sur l'avis, sans les frais de gestion.")
    return part

def est_rangee_en_227(categorie):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import sort_categorie, SORT_CASE
    return sort_categorie(categorie) == (SORT_CASE, '227')

def lire_part_teom_du_formulaire(formulaire, montant_centimes, conservee=None):
    """Documentation retirée de la version publique."""
    if not est_rangee_en_227(formulaire.get('categorie', '')):
        return None
    if 'part_teom' not in formulaire:
        if conservee is not None and int(conservee) > int(montant_centimes or 0):
            return None
        return conservee
    return valider_part_teom(formulaire.get('part_teom'), montant_centimes)

def categories_rangees_en_227(categories):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import sort_categorie, SORT_CASE
    return [c for c in categories if sort_categorie(c) == (SORT_CASE, '227')]
