"""Documentation retirée de la version publique."""

def _texte(valeur):
    """Documentation retirée de la version publique."""
    return '' if valeur is None else str(valeur).replace('\r\n', '\n').replace('\r', '\n')

def garder_si_inchange(poste, actuelle):
    """Documentation retirée de la version publique."""
    if _texte(poste) == _texte(actuelle):
        return actuelle
    return poste

def rattachement_apres_modification(type_actuel, id_actuel, biens_lies_actuels, biens_coches, fichier_joint=False):
    """Documentation retirée de la version publique."""
    coches = [b for b in dict.fromkeys(biens_coches or ()) if b]
    if fichier_joint and coches and (type_actuel or '') in ('', 'bien') and not (id_actuel or ''):
        return 'bien', coches[0]
    if set(coches) == set(biens_lies_actuels or ()):
        return type_actuel, id_actuel
    if (type_actuel or '') not in ('', 'bien'):
        return type_actuel, id_actuel
    if not coches:
        return type_actuel, id_actuel
    if (type_actuel or '') == 'bien' and (id_actuel or '') in coches:
        return type_actuel, id_actuel
    return 'bien', coches[0]

def rattachement_a_l_ajout(type_origine, id_origine, biens_coches, locataires_coches):
    """Documentation retirée de la version publique."""
    if id_origine != 'general':
        if type_origine not in ('bien', 'locataire'):
            return type_origine, id_origine
        cases = biens_coches if type_origine == 'bien' else locataires_coches
        if id_origine in cases or not (biens_coches or locataires_coches):
            return type_origine, id_origine
    if biens_coches:
        return 'bien', biens_coches[0]
    if locataires_coches:
        return 'locataire', locataires_coches[0]
    return type_origine, id_origine
