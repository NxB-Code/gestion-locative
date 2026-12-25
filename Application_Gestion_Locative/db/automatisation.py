"""Documentation retirée de la version publique."""

ACTES_AUTOMATISABLES = {
    'quittance_email': {
        'libelle': "Envoi de quittance après encaissement soldé",
        'description': (
            "Dès qu'un flux passe à l'état soldé via un rapprochement bancaire, "
            "la quittance (ou le reçu de paiement partiel) peut être émise et "
            "envoyée par email automatiquement, sous réserve des contrôles "
            "d'incohérence (email + consentement du locataire, configuration "
            "SMTP complète)."
        ),
    },

    'preparation_revision': {
        'libelle': "Préparation de la révision de loyer à la date anniversaire",
        'description': (
            "À la date anniversaire de révision, dès que l'indice IRL, ILC, ILAT ou ICC "
            "nécessaire est disponible, le logiciel calcule le nouveau loyer et "
            "prépare la lettre de révision. En mode « Préparer et me demander » "
            "(défaut), rien n'est enregistré tant que vous n'avez pas validé. En "
            "mode « Automatique », le courrier est préparé seul (jamais envoyé "
            "par email automatiquement — l'envoi reste un acte à valider), et les "
            "garde-fous (gel DPE des passoires F/G, forclusion, encadrement) "
            "restent bloquants."
        ),
    },

    'preparation_relance': {
        'libelle': "Préparation du palier suivant de relance impayé",
        'description': (
            "Dès que le délai minimum entre relances est écoulu (DELAIS_RELANCE), "
            "le logiciel peut préparer le passage au palier de relance suivant "
            "(palier 1 « Relance amiable » ou palier 2 « Relance insistante » "
            "uniquement). En mode « Préparer et me demander » (défaut), la "
            "proposition apparaît dans l'écran Relances/À faire mais rien n'est "
            "envoyé tant que vous n'avez pas cliqué. En mode « Automatique », "
            "seule la PRÉPARATION est automatisée pour ces deux paliers — le "
            "palier 3 « Mise en demeure » et le palier 4 « Contentieux » restent "
            "dans tous les cas soumis à une validation manuelle explicite avant "
            "tout envoi ou toute ouverture/escalade de dossier (acte juridique fort)."
        ),
    },
}

VALEUR_AUTOMATIQUE = 'automatique'
VALEUR_PREPARER = 'preparer'
VALEURS_AUTORISEES = (VALEUR_AUTOMATIQUE, VALEUR_PREPARER)
VALEUR_DEFAUT = VALEUR_PREPARER

def _cle_parametre(code_acte):
    """Documentation retirée de la version publique."""
    return f"auto_{code_acte}"

def mode_automatisation(code_acte, id_societe=None):
    """Documentation retirée de la version publique."""
    from db.operations import get_parametre

    valeur = get_parametre(_cle_parametre(code_acte), VALEUR_DEFAUT, id_societe=id_societe)
    if valeur not in VALEURS_AUTORISEES:
        return VALEUR_DEFAUT
    return valeur

def definir_mode_automatisation(code_acte, valeur, id_societe=None):
    """Documentation retirée de la version publique."""
    from db.operations import set_parametre

    if valeur not in VALEURS_AUTORISEES:
        return False
    set_parametre(_cle_parametre(code_acte), valeur, id_societe=id_societe)
    return True

def liste_actes_automatisables(id_societe=None):
    """Documentation retirée de la version publique."""
    return [
        {
            'code': code,
            'libelle': infos['libelle'],
            'description': infos['description'],
            'mode': mode_automatisation(code, id_societe=id_societe),
        }
        for code, infos in ACTES_AUTOMATISABLES.items()
    ]
