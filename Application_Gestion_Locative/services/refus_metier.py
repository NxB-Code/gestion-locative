"""Documentation retirée de la version publique."""
import logging

MESSAGE_ERREUR_INTERNE = "Une erreur interne est survenue ; le détail est dans le journal."
MESSAGE_IA_INDISPONIBLE = "IA non disponible ; le détail est dans le journal."

class MessageUtilisateur:
    """Documentation retirée de la version publique."""

    def __init__(self, *args):
        super().__init__(*args)
        self.message_utilisateur = str(args[0]) if args else ''

class RefusMetier(MessageUtilisateur, ValueError):
    """Documentation retirée de la version publique."""

    def __init__(self, message_utilisateur):
        super().__init__(message_utilisateur)

def message_pour_utilisateur(exc):
    """Documentation retirée de la version publique."""
    if isinstance(exc, MessageUtilisateur):
        return exc.message_utilisateur
    logging.warning("Erreur interne non montrée à l'utilisateur : %s", exc, exc_info=exc)
    return MESSAGE_ERREUR_INTERNE
