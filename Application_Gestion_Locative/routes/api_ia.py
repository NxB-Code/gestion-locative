"""Documentation retirée de la version publique."""
from __future__ import annotations

import logging

from flask import Blueprint, jsonify

from services.refus_metier import MESSAGE_IA_INDISPONIBLE

bp = Blueprint('api_ia', __name__)

@bp.route('/api/ia/statut', methods=['GET'])
def ia_statut() -> tuple:
    """Documentation retirée de la version publique."""
    try:
        from services.bootstrap_ollama import get_etat_bootstrap
        etat = get_etat_bootstrap()
    except Exception:  # noqa: BLE001
        logging.warning("Etat IA indisponible (lecture de l'etat du bootstrap)", exc_info=True)
        etat = {
            'statut': 'inconnu',
            'modele_actif': None,
            'modele_cible': None,
            'progression_pct': None,
            'message': MESSAGE_IA_INDISPONIBLE,
        }

    reponse = {
        'statut': etat.get('statut') or 'inconnu',
        'modele_actif': etat.get('modele_actif'),
        'modele_cible': etat.get('modele_cible'),
        'progression_pct': etat.get('progression_pct'),
        'message': etat.get('message'),
    }
    return jsonify(reponse), 200
