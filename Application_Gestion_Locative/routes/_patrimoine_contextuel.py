"""Documentation retirée de la version publique."""
from flask import render_template
from services.carte_interne import est_carte_interne, verification_carte_interne

def resultat_a_verifier(formulaire, action, verification_url):
    message = (
        "L'enregistrement a rencontré une erreur. Certaines données peuvent déjà "
        "avoir été enregistrées. Consultez les données enregistrées avant toute "
        "nouvelle soumission et corrigez la ligne existante si nécessaire."
    )
    if est_carte_interne():
        return verification_carte_interne(
            formulaire, action, message, verification_url, 'Vérifier les données enregistrées')
    return render_template('patrimoine_resultat_a_verifier.html',
                           verification_url=verification_url), 500
