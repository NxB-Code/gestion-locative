"""Documentation retirée de la version publique."""
import pytest

import tests.test_fonc1c_verrou_confirmations as verrou

NOM, COURRIEL = "D'A.", "d'a@example.test"
NOM_NEUTRE, COURRIEL_NEUTRE = 'P.H.', 'z.k@example.test'

SITES_MASTER = (
    ('relances_envoi', 'relances_liste.html', 'Envoyer la relance par email à', 'onsubmit',
     r'''return confirm('Envoyer la relance par email à {{ imp['email_contact'] }} ?')'''),
    ('relances_direct', 'relances_liste.html', 'Aucune relance envoyée', 'onsubmit',
     r'''return confirm('Aucune relance envoyée à ce locataire — ouvrir un dossier contentieux directement pour {{ imp['identite_complete'] }} ?\n\nLe parcours recommandé est : relance amiable → relance insistante → mise en demeure → contentieux. Confirmez-vous vouloir sauter directement à l\'ouverture du dossier contentieux ?')'''),
    ('relances_ouvrir', 'relances_liste.html', 'Ouvrir un dossier contentieux pour', 'onsubmit',
     r'''return confirm('Ouvrir un dossier contentieux pour {{ imp['identite_complete'] }} ?')'''),
    ('revision_liste', 'revision_liste.html', "l['nouveau_loyer']", 'onsubmit',
     r'''return confirm('Appliquer {{ l['nouveau_loyer']|montant_fr }} à {{ l['identite'] }} ?')'''),
    ('revision_appliquer_tous', 'revision_appliquer_tous.html', 'Réessayer la révision', 'onsubmit',
     r'''return confirm('Réessayer la révision pour {{ r.locataire }} ?')'''),
    ('avis', 'avis_apercu.html', "Envoyer l'avis d'échéance", 'onsubmit',
     r'''return confirm('Envoyer l\'avis d\'échéance par email à {{ loc.email_contact }} ?')'''),
    ('backup_restaurer', 'backup.html', 'Préparer une restauration', 'onsubmit',
     r'''return confirm('Préparer une restauration depuis « {{ s['nom'] }} » ?\n\nTout ce qui a été saisi depuis le {{ s['date_saisie'] }} sera retiré (loyers, paiements, dépenses, documents). Une copie de vos données actuelles est gardée.\n\nRien ne sera modifié tout de suite : il vous sera ensuite demandé de fermer et relancer l\'application pour appliquer la restauration.');'''),
    ('backup_supprimer', 'backup.html', 'Supprimer définitivement la sauvegarde', 'onsubmit',
     r'''return confirm('Supprimer définitivement la sauvegarde « {{ s['nom'] }} » ?\n\nCette action est irréversible.');'''),
    ('contentieux_escalade', 'contentieux_detail.html', 'Escalader vers', 'onsubmit',
     r'''return confirm('Escalader vers : {{ niveau_suivant['label'] }} ?')'''),
    ('flux_generer', 'flux_generer.html', 'Générer ', 'onclick',
     r'''return confirm('Générer {{ nb_a_creer }} flux pour {{ mois }} ?')'''),
    ('flux_paiement', 'flux_paiement.html', 'Supprimer ce paiement de', 'onsubmit',
     r'''return confirm('Supprimer ce paiement de {{ p.montant_paye|montant_fr }} ? L\'encaissé du loyer sera recalculé.')'''),
    ('sortie', 'locataire_sortie.html', 'Confirmer la sortie de', 'onclick',
     r'''return confirm('Confirmer la sortie de {{ loc['identite_complete']|replace("'","\\'")|replace('"','\\"') }} ?')'''),
    ('quittance', 'quittance_envoyer.html', 'Envoyer ce document à', 'onclick',
     r'''return confirm('Envoyer ce document à {{ t['email_contact'] }} ?')'''),
)
CLES = [s[0] for s in SITES_MASTER]

NON_SEPARABLES = {'flux_generer', 'flux_paiement'}

def _contexte(cle, nom, courriel):
    return {
        'relances_envoi': {'imp': {'email_contact': courriel}},
        'relances_direct': {'imp': {'identite_complete': nom}},
        'relances_ouvrir': {'imp': {'identite_complete': nom}},
        'revision_liste': {'l': {'nouveau_loyer': 104000, 'identite': nom}},
        'revision_appliquer_tous': {'r': {'locataire': nom}},
        'avis': {'loc': {'email_contact': courriel}},
        'backup_restaurer': {'s': {'nom': nom, 'date_saisie': '02/01/2026 à 03 h 04'}},
        'backup_supprimer': {'s': {'nom': nom}},
        'contentieux_escalade': {'niveau_suivant': {'label': nom}},
        'flux_generer': {'nb_a_creer': 3, 'mois': '2026-03'},
        'flux_paiement': {'p': {'montant_paye': 64631}},
        'sortie': {'loc': {'identite_complete': nom}},
        'quittance': {'t': {'email_contact': courriel}},
    }[cle]

def _site(cle):
    return next(s for s in SITES_MASTER if s[0] == cle)

def _tete(cle):
    """Documentation retirée de la version publique."""
    _cle, gabarit, ancre, _evt, _valeur = _site(cle)
    source = (verrou.GABARITS / gabarit).read_text(encoding='utf-8')
    trouves = [(evt, g, valeur) for _l, evt, g, valeur, _e in verrou.lire_attributs(source)
               if 'confirm' in valeur and ancre in valeur]
    assert len(trouves) == 1, f'{gabarit} : {len(trouves)} attribut(s) à confirmation portent « {ancre} »'
    return trouves[0]

def _master(cle):
    _cle, _gabarit, _ancre, evenement, valeur = _site(cle)
    return evenement, '"', valeur

def _executer(evenement, guillemet, valeur, contexte):
    """Documentation retirée de la version publique."""
    rendu = verrou._rendre(f'<form {evenement}={guillemet}{valeur}{guillemet}></form>', contexte)
    trouves = verrou.confirmations_de(rendu)
    assert len(trouves) == 1, f'une confirmation attendue dans {rendu[:200]!r}'
    _balise, evenement_lu, code = trouves[0]
    return evenement_lu, verrou.executer_dans_node(code)

def test_les_treize_sites_sont_releves_et_trouves_dans_les_gabarits():
    assert len(SITES_MASTER) == 13 and len(set(CLES)) == 13
    for cle in CLES:
        assert _tete(cle)

@pytest.mark.parametrize('cle', CLES)
def test_meme_evenement_que_master(cle):
    evenement_tete, _guillemet, _valeur = _tete(cle)
    assert evenement_tete == _master(cle)[0]

@pytest.mark.parametrize('cle', CLES)
def test_le_message_de_la_tete_est_celui_de_master_mot_pour_mot(cle, app_test):
    evt_master, ancien = _executer(*_master(cle), _contexte(cle, NOM_NEUTRE, COURRIEL_NEUTRE))
    assert ancien['erreur'] is None and len(ancien['messages']) == 1, ancien
    evt_tete, neutre = _executer(*_tete(cle), _contexte(cle, NOM_NEUTRE, COURRIEL_NEUTRE))
    assert evt_tete == evt_master
    assert neutre['erreur'] is None, neutre
    assert neutre['messages'] == ancien['messages']
    _evt, avec_apostrophe = _executer(*_tete(cle), _contexte(cle, NOM, COURRIEL))
    assert avec_apostrophe['erreur'] is None, f"{cle} : la tête ne se compile pas avec « D'A. » : {avec_apostrophe}"
    attendu = ancien['messages'][0].replace(NOM_NEUTRE, NOM).replace(COURRIEL_NEUTRE, COURRIEL)
    assert avec_apostrophe['messages'] == [attendu]
    assert avec_apostrophe['resultat'] is False

@pytest.mark.parametrize('cle', [c for c in CLES if c not in NON_SEPARABLES and c != 'sortie'])
def test_temoin_le_semis_separe_master_casse_avec_l_apostrophe(cle, app_test):
    _evt, ancien = _executer(*_master(cle), _contexte(cle, NOM, COURRIEL))
    assert ancien['erreur'] and 'SyntaxError' in ancien['erreur'], ancien

def test_sortie_un_antislash_devant_l_apostrophe_casse_master_pas_la_tete(app_test):
    """Documentation retirée de la version publique."""
    nom = "D\\'A."
    _evt, ancien = _executer(*_master('sortie'), _contexte('sortie', nom, COURRIEL))
    assert ancien['erreur'] and 'SyntaxError' in ancien['erreur'], ancien
    _evt, tete = _executer(*_tete('sortie'), _contexte('sortie', nom, COURRIEL))
    assert tete == {'messages': [f'Confirmer la sortie de {nom} ?'], 'resultat': False, 'erreur': None}
