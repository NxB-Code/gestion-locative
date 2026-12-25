"""Documentation retirée de la version publique."""
import logging
import os

PHRASE_A_VENIR = "La lecture automatique viendra dans une prochaine version"
PHRASE_LECTURE_ETEINTE = PHRASE_A_VENIR + " : complétez les champs. Votre fichier est gardé."
_OUI = ('1', 'on', 'true', 'oui')

def lecture_ia_active() -> bool:
    """Documentation retirée de la version publique."""
    if os.getenv('GESTION_LOCATIVE_HORS_IA', '').strip().lower() in _OUI:
        return False
    try:
        from database import get_parametre
        return (get_parametre('gemma_actif', '0') or '0').strip().lower() in _OUI
    except Exception:
        logging.warning("Réglage de la lecture par l'IA illisible : lecture considérée éteinte", exc_info=True)
        return False
