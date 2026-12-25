"""Documentation retirée de la version publique."""

from db import fournisseurs as _fournisseurs    # noqa: E402  (CA-3a-bis-2 : sources des listes des autres fiches)
from db import gestion as _gestion              # noqa: E402
from db import juridique as _juridique          # noqa: E402
from services.refus_metier import RefusMetier   # noqa: E402

AUCUNE = object()

class ChoixRefuse(RefusMetier):
    """Documentation retirée de la version publique."""

    def __init__(self, erreurs):
        self.erreurs = list(erreurs)
        super().__init__(' '.join(self.erreurs))

def _liste(*valeurs):
    """Documentation retirée de la version publique."""
    return tuple((v, v) for v in valeurs)

def valeurs(liste):
    """Documentation retirée de la version publique."""
    return tuple(v for v, _ in liste)

TYPES_LOT_CHOIX = _liste('Appartement', 'Local commercial', 'Parking', 'Maison', 'Studio', 'Bureaux', 'Cave', 'Terrain')

IMAGES_TYPES_LOT = {'Appartement': 'appartement.jpg', 'Local commercial': 'local_commercial.jpg', 'Parking': 'parking.jpg',
                    'Maison': 'maison.jpg', 'Studio': 'studio.jpg', 'Bureaux': 'bureaux.jpg', 'Cave': 'cave.jpg',
                    'Terrain': 'terrain.jpg'}

def image_type_lot(type_lot):
    """Documentation retirée de la version publique."""
    return IMAGES_TYPES_LOT.get(str(type_lot or '').strip(), '')

REGIMES_LOCATION_CHOIX = _liste('Vide', 'Meublé', 'Mobilité', 'Commercial 3-6-9', 'Précaire')

STATUT_BIEN_FAMILLE = 'Occupé par un membre de la famille'
STATUTS_BIEN_CHOIX = _liste('Loué', 'Disponible', 'En travaux', 'Vacant', STATUT_BIEN_FAMILLE)
CLASSES_DPE_CHOIX = (('', '—'),) + _liste('A', 'B', 'C', 'D', 'E', 'F', 'G')
INDICES_REVISION_CHOIX = _liste('IRL', 'ILAT', 'ILC', 'ICC', 'Aucun')

USAGES_BIEN_CHOIX = (('habitation_nu', 'Habitation nue'), ('habitation_meuble', 'Habitation meublée'),
                     ('parking', 'Parking / box'), ('commercial', 'Local commercial'),
                     ('professionnel', 'Local professionnel'))
TYPES_MANDAT_BIEN_CHOIX = (('', '— Choisir —'),) + _liste(
    'Mandat de gestion', 'Bail commercial exploitant', 'Convention résidence services')
TYPES_ACTIVITE_LMNP_CHOIX = (
    ('', '— LMNP classique (pas de TVA) —'),
    ('parahotellerie', 'Para-hôtellerie (≥3 services : PdJ, ménage, linge, accueil)'),
    ('tourisme_classe', 'Résidence de tourisme classée'),
    ('tourisme_non_classe', 'Résidence de tourisme non classée'),
    ('autre_tva', 'Autre cas assujetti TVA (taux à saisir manuellement)'),
)
RESERVES_PILOTAGE_CHOIX = (
    ('', 'Oui — le suivi des loyers est actif'),
    ('cycle_locatif_non_prouve', 'Non — pas encore de premier cycle de loyer vérifié'),
)

LIBELLES_CODES_MANDAT = {
    'gestion_locative': 'Gestion locative', 'recouvrement': 'Recouvrement', 'autre': 'Autre',
}

FORMES_JURIDIQUES_CHOIX = (('', '— Sélectionner —'),) + _liste(
    'SCI', 'SARL', 'SAS', 'EURL', 'SCI familiale', 'Indivision', 'Nom propre', 'Autre')
REGIMES_FISCAUX_CHOIX = (('', '—'),) + _liste('IS', 'IR', 'Micro-foncier', 'LMNP', 'LMP')

STATUTS_LOCATAIRE_CHOIX = _liste('Actif', 'Sorti')
STATUT_PREAVIS = 'En préavis'
MSG_PREAVIS_REFUSE = "Laissez Actif et saisissez la date du congé : le loyer reste dû pendant le préavis."
TYPES_CHARGES_CHOIX = _liste('Provision', 'Forfait')
PERIODICITES_REVISION_CHOIX = (('Annuelle', 'Annuelle (IRL)'), ('Trimestrielle', 'Trimestrielle (ILC, ILAT ou ICC)'))

PERIODICITES_QUITTANCE_CHOIX = (('Désactivée', 'Non, pas de quittance'), ('Mensuelle', 'Oui, chaque mois'),
                                ('Trimestrielle', 'Oui, chaque trimestre'))

PERIODICITES_AVIS_CHOIX = (('mensuel', 'Chaque mois'), ('trimestriel', 'Chaque trimestre'))
INDICES_TYPE_COMMERCIAL_CHOIX = (('ILC', 'ILC (commerces, artisans)'),
                                  ('ILAT', 'ILAT (professions libérales, bureaux non commerciaux, entrepôts logistiques)'),
                                  ('ICC', 'ICC (coût de la construction, si le bail le nomme)'))
TYPES_GARANT_CHOIX = _liste('Physique', 'Moral', 'Visale', 'Caution bancaire')
MODES_CHARGES_COMMERCIAL_CHOIX = (
    ('', '— Sélectionner le mode (habitation si vide) —'),
    ('forfait_contractuel', 'Forfait contractuel (montant fixe, sans régularisation)'),
    ('provision_charges_reelles', 'Provision sur charges réelles (régularisation annuelle)'),
    ('triple_net', 'Triple net (preneur supporte toutes les charges)'),
    ('refacturation_integrale', 'Refacturation intégrale (au réel, sans provision)'),
)

PROVISIONS_REGULARISEES_CHOIX = (('', '— À renseigner —'), ('oui', 'Oui'), ('non', 'Non'))
ACTES_GARANT_CHOIX = (('', '— Non tracé —'),) + _liste('Caution simple', 'Caution solidaire')
AUCUN_ACTE_GARANT = (('', '— Aucun —'),)
MOTIFS_CONGE_CHOIX = (('', '— Aucun —'),) + _liste(
    'Reprise pour habiter', 'Vente du bien', 'Motif légitime et sérieux',
    'Fin de bail (locataire)', 'Déménagement professionnel', 'Autre')

TYPES_TRAVAUX_CHOIX = _liste('Entretien', 'Réparation', 'Amélioration', 'Grosse réparation', 'Rénovation')
STATUTS_TRAVAUX_CHOIX = _liste('Planifié', 'En cours', 'Terminé', 'Annulé')
TAUX_TVA_TRAVAUX_CHOIX = (
    ('200', '20 % (taux normal)'),
    ('100', '10 % (amélioration, logement > 2 ans)'),
    ('55', '5,5 % (rénovation énergétique)'),
)
LIBELLES_CODES_TAUX_TVA = {'0': '0 %'}

STATUTS_DOCUMENT_CHOIX = _liste('Valide', 'À renouveler', 'Expiré', 'En attente')

FORMES_JURIDIQUES_SYNDIC_CHOIX = (('', '— Selectionner —'),) + _liste(
    'Syndic professionnel', 'Syndic benevole', 'Syndic cooperatif', 'Autre')
FORMES_JURIDIQUES_GESTIONNAIRE_CHOIX = (('', '— Sélectionner —'),) + _liste(
    'SARL', 'SAS', 'SA', 'SCI', 'EURL', 'Agence indépendante', 'Particulier', 'Autre')
STATUTS_TIERS_CHOIX = _liste('Actif', 'Inactif')
NATURES_SINISTRE_CHOIX = (('', '— Sélectionner —'),) + _liste(*_gestion.NATURES_SINISTRE)
STATUTS_SINISTRE_CHOIX = _liste(*_gestion.STATUTS_SINISTRE)
FAMILLES_FOURNISSEUR_CHOIX = _liste(*_fournisseurs.FAMILLES_FOURNISSEUR)
STATUTS_CONTRAT_CHOIX = _liste(*_fournisseurs.STATUTS_CONTRAT)
METIERS_ARTISAN_CHOIX = (('', '— Sélectionner —'),) + _liste(*_gestion.METIERS_ARTISAN)
MODULES_JURIDIQUES_CHOIX = tuple(_juridique.MODULES_JURIDIQUES)
LIBELLE_AUCUN_BIEN, LIBELLE_AUCUNE_SOCIETE, LIBELLE_CHOISIR_BIEN = '— Aucun —', '— Aucune —', '— Sélectionner un bien —'

LISTES_BIENS = {
    'type_lot': TYPES_LOT_CHOIX,
    'regime_location': REGIMES_LOCATION_CHOIX,
    'statut_bien': STATUTS_BIEN_CHOIX,
    'indice_revision': INDICES_REVISION_CHOIX,
    'usage_bien': USAGES_BIEN_CHOIX,
    'dpe_classe': CLASSES_DPE_CHOIX,
    'gestionnaire_type_mandat': TYPES_MANDAT_BIEN_CHOIX,
    'type_activite_lmnp': TYPES_ACTIVITE_LMNP_CHOIX,
    'reserve_pilotage': RESERVES_PILOTAGE_CHOIX,
}

DEFAUTS_CREATION_BIENS = {
    'type_lot': '', 'regime_location': '', 'statut_bien': '', 'indice_revision': '', 'usage_bien': '',
    'dpe_classe': '', 'gestionnaire_type_mandat': '', 'type_activite_lmnp': '', 'reserve_pilotage': '',
}
OBLIGATOIRES_CREATION_BIENS = ('type_lot', 'regime_location', 'statut_bien', 'usage_bien')
LISTES_SOCIETES = {
    'forme_juridique': FORMES_JURIDIQUES_CHOIX,
    'regime_fiscal': REGIMES_FISCAUX_CHOIX,
}
DEFAUTS_CREATION_SOCIETES = {'forme_juridique': '', 'regime_fiscal': ''}
OBLIGATOIRES_CREATION_SOCIETES = ('regime_fiscal',)
LISTES_LOCATAIRES = {
    'statut_locataire': STATUTS_LOCATAIRE_CHOIX,
    'type_charges': TYPES_CHARGES_CHOIX,
    'periodicite_revision': PERIODICITES_REVISION_CHOIX,
    'periodicite_quittance': PERIODICITES_QUITTANCE_CHOIX,
    'indice_type_commercial': INDICES_TYPE_COMMERCIAL_CHOIX,
    'garant_type': TYPES_GARANT_CHOIX,
    'mode_charges_commercial': MODES_CHARGES_COMMERCIAL_CHOIX,
    'garant_acte_type': ACTES_GARANT_CHOIX,

    'motif_conge': MOTIFS_CONGE_CHOIX,
    'provisions_regularisees': PROVISIONS_REGULARISEES_CHOIX,
    'periodicite_avis': PERIODICITES_AVIS_CHOIX,
}

DEFAUTS_CREATION_LOCATAIRES = {
    'statut_locataire': '', 'type_charges': '', 'periodicite_revision': '',

    'periodicite_quittance': 'Désactivée',
    'indice_type_commercial': '', 'garant_type': '', 'mode_charges_commercial': '',
    'garant_acte_type': '', 'garant_acte_id_document': '', 'motif_conge': '',
    'provisions_regularisees': '',
    'periodicite_avis': '',
}
LISTES_TRAVAUX = {
    'type_travaux': TYPES_TRAVAUX_CHOIX,
    'statut': STATUTS_TRAVAUX_CHOIX,
    'taux_tva': TAUX_TVA_TRAVAUX_CHOIX,
}
DEFAUTS_CREATION_TRAVAUX = {'type_travaux': 'Entretien', 'statut': 'Planifié', 'taux_tva': '200'}

LISTES_SYNDICS = {'forme_juridique': FORMES_JURIDIQUES_SYNDIC_CHOIX, 'statut': STATUTS_TIERS_CHOIX}
DEFAUTS_CREATION_SYNDICS = {'forme_juridique': '', 'statut': 'Actif'}
LISTES_GESTIONNAIRES = {'forme_juridique': FORMES_JURIDIQUES_GESTIONNAIRE_CHOIX, 'statut': STATUTS_TIERS_CHOIX}
DEFAUTS_CREATION_GESTIONNAIRES = {'forme_juridique': '', 'statut': 'Actif'}
LISTES_TEXTES_JURIDIQUES = {'module_concerne': MODULES_JURIDIQUES_CHOIX}
DEFAUTS_CREATION_TEXTES_JURIDIQUES = {'module_concerne': 'autre'}
LISTES_SINISTRES = {'nature': NATURES_SINISTRE_CHOIX, 'statut': STATUTS_SINISTRE_CHOIX}
DEFAUTS_CREATION_SINISTRES = {'nature': '', 'statut': 'Déclaré'}
LISTES_FOURNISSEURS = {'famille': FAMILLES_FOURNISSEUR_CHOIX}
DEFAUTS_CREATION_FOURNISSEURS = {'famille': 'Autre'}
LISTES_CONTRATS = {'statut': STATUTS_CONTRAT_CHOIX}
DEFAUTS_CREATION_CONTRATS = {'statut': 'Actif'}
LISTES_ARTISANS = {'metier': METIERS_ARTISAN_CHOIX}
DEFAUTS_CREATION_ARTISANS = {'metier': ''}

LIBELLES_CHAMPS = {
    'type_lot': 'Type de lot', 'regime_location': 'Régime de location', 'statut_bien': 'Statut du bien',
    'indice_revision': 'Indice de révision', 'usage_bien': 'Usage du bien', 'dpe_classe': 'Classe DPE',
    'gestionnaire_type_mandat': 'Type de mandat', 'type_activite_lmnp': "Type d'activité LMNP",
    'reserve_pilotage': 'Suivi des loyers',
    'forme_juridique': 'Forme juridique', 'regime_fiscal': 'Régime fiscal',
    'statut_locataire': 'Statut du locataire', 'type_charges': 'Type de charges',
    'periodicite_revision': 'Périodicité de révision', 'periodicite_quittance': 'Quittance demandée par le locataire',
    'indice_type_commercial': "Type d'indice",
    'garant_type': 'Type de garant', 'mode_charges_commercial': 'Mode de charges commercial',
    'garant_acte_type': "Acte de caution — type", 'garant_acte_id_document': 'Acte signé (document lié)',
    'motif_conge': 'Motif du congé',
    'provisions_regularisees': "Sortir les provisions de charges de la base de la TVA (tolérance de l'administration)",
    'periodicite_avis': "Avis d'échéance",
    'type_travaux': 'Type de travaux', 'statut': 'Statut', 'taux_tva': 'Taux de TVA',
    'type_document': 'Type de document',
    'nature': 'Nature du sinistre', 'famille': 'Famille', 'metier': 'Métier', 'module_concerne': 'Module concerné',
    'id_bien': 'Bien', 'id_societe': 'Société',
}

FORMES_JURIDIQUES = tuple(v for v in valeurs(FORMES_JURIDIQUES_CHOIX) if v)
REGIMES_FISCAUX = tuple(v for v in valeurs(REGIMES_FISCAUX_CHOIX) if v)
TYPES_LOT = valeurs(TYPES_LOT_CHOIX)
REGIMES_LOCATION = valeurs(REGIMES_LOCATION_CHOIX)
STATUTS_BIEN = valeurs(STATUTS_BIEN_CHOIX)
CLASSES_DPE = tuple(v for v in valeurs(CLASSES_DPE_CHOIX) if v)
INDICES_REVISION = valeurs(INDICES_REVISION_CHOIX)
STATUTS_LOCATAIRE = valeurs(STATUTS_LOCATAIRE_CHOIX)
PERIODICITES_REVISION = valeurs(PERIODICITES_REVISION_CHOIX)
PERIODICITES_QUITTANCE = valeurs(PERIODICITES_QUITTANCE_CHOIX)
TYPES_GARANT = valeurs(TYPES_GARANT_CHOIX)

def _texte(valeur):
    """Documentation retirée de la version publique."""
    return '' if valeur is None else str(valeur)

def _lire(objet, champ):
    """Documentation retirée de la version publique."""
    if objet is None or objet is AUCUNE:
        return AUCUNE
    try:
        return objet[champ]
    except (KeyError, IndexError, TypeError):
        return AUCUNE

def liste_actes_garant(documents):
    """Documentation retirée de la version publique."""
    return AUCUN_ACTE_GARANT + tuple(
        (str(d['id_document']), d['libelle']) for d in (documents or []) if str(d.get('id_document') or '').strip())

def liste_entites(entites, cle, libelle, vide=None):
    """Documentation retirée de la version publique."""
    tete = ((('', vide),) if vide is not None else ())
    return tete + tuple((str(e[cle]), libelle(e)) for e in (entites or []))

def libelle_lien_actuel(actuelle, lire, libelle, suffixe):
    """Documentation retirée de la version publique."""
    if actuelle in (None, AUCUNE) or str(actuelle).strip() == '':
        return {}
    ligne = lire(actuelle)
    return {str(actuelle): (libelle(ligne) + suffixe) if ligne else str(actuelle)}

def vide_et_inconnu(brut, actuelle):
    """Documentation retirée de la version publique."""
    return actuelle is None and (brut is None or str(brut).strip() == '')

def _est_vide(brut):
    return brut is None or str(brut).strip() == ''

MSG_CHAMP_NON_VIDABLE = ("Le champ « {champ} » est déjà renseigné : il ne peut pas être laissé vide. Saisissez une valeur "
                         "(0 si rien ne s'applique). Rien n'a été enregistré.")

def nul_conserve(formulaire, champ, actuel, valeur, libelle=None, null_accepte=True, zero_affiche_vide=False):
    """Documentation retirée de la version publique."""
    if actuel is AUCUNE or actuel is None:
        return valeur
    if not _est_vide(formulaire.get(champ)):
        return valeur
    lu = _lire(actuel, champ)
    if lu is None:
        return None
    if zero_affiche_vide and isinstance(lu, (int, float)) and not isinstance(lu, bool) and lu == 0:
        return valeur
    if null_accepte:
        return None
    raise SaisieIllisible(MSG_CHAMP_NON_VIDABLE.format(champ=libelle or champ))

MSG_NOMBRE_ILLISIBLE = ("La saisie « {saisie} » du champ « {champ} » n'est pas un nombre lisible. Rien n'a été "
                        "enregistré. Écrivez par exemple {exemple}.")
MSG_TAUX_HORS_BORNES = ("La saisie « {saisie} » du champ « {champ} » doit être un pourcentage entre 0 et 100. Rien n'a été "
                        "enregistré.")

MSG_NOMBRE_NEGATIF = ("La saisie « {saisie} » du champ « {champ} » ne peut pas être négative. Rien n'a été enregistré.")

CHIFFRES_MAXI_ENTIER_SAISI = 12

class SaisieIllisible(RefusMetier):
    """Documentation retirée de la version publique."""

def _sans_espaces(brut):
    texte = str(brut).strip()
    for espace in (' ', ' ', ' '):
        texte = texte.replace(espace, '')
    return texte

def _est_negatif(texte):
    """Documentation retirée de la version publique."""
    import re
    return bool(re.fullmatch(r'-[0-9]+(\.[0-9]+)?', texte)) and float(texte) < 0

def centimes_saisis(formulaire, champ, libelle):
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents_ou_none
    brut = formulaire.get(champ)
    if brut is None or str(brut).strip() == '':
        return 0
    centimes = euros_to_cents_ou_none(brut)
    if centimes is not None and centimes < 0:
        raise SaisieIllisible(MSG_NOMBRE_NEGATIF.format(saisie=brut, champ=libelle))
    if centimes is None:
        raise SaisieIllisible(MSG_NOMBRE_ILLISIBLE.format(saisie=brut, champ=libelle, exemple='150 ou 150,25'))
    return centimes

def taux_saisi(formulaire, champ, libelle):
    """Documentation retirée de la version publique."""
    import re
    brut = formulaire.get(champ)
    if brut is None or str(brut).strip() == '':
        return 0.0
    if _est_negatif(_sans_espaces(brut).replace(',', '.')):
        raise SaisieIllisible(MSG_NOMBRE_NEGATIF.format(saisie=brut, champ=libelle))
    texte = str(brut).strip()
    for espace in (' ', '\u00a0', '\u202f'):
        texte = texte.replace(espace, '')
    texte = texte.replace(',', '.')
    if not re.fullmatch(r'[0-9]+(\.[0-9]+)?', texte):
        raise SaisieIllisible(MSG_NOMBRE_ILLISIBLE.format(saisie=brut, champ=libelle, exemple='7 ou 7,5'))
    valeur = float(texte)
    if valeur > 100:
        raise SaisieIllisible(MSG_TAUX_HORS_BORNES.format(saisie=brut, champ=libelle))
    return valeur

def entier_saisi(formulaire, champ, libelle):
    """Documentation retirée de la version publique."""
    import re
    brut = formulaire.get(champ)
    if brut is None or str(brut).strip() == '':
        return 0
    texte = _sans_espaces(brut)
    if _est_negatif(texte):
        raise SaisieIllisible(MSG_NOMBRE_NEGATIF.format(saisie=brut, champ=libelle))
    if not re.fullmatch(r'[0-9]{1,%d}' % CHIFFRES_MAXI_ENTIER_SAISI, texte):
        raise SaisieIllisible(MSG_NOMBRE_ILLISIBLE.format(saisie=brut, champ=libelle, exemple='30'))
    return int(texte)

LIBELLE_A_RENSEIGNER = '— à renseigner —'

def options_avec_actuelle(liste, actuelle=AUCUNE, affichee=AUCUNE, libelles_codes=None, a_renseigner=False):
    """Documentation retirée de la version publique."""
    libelles_codes = libelles_codes or {}
    if a_renseigner and actuelle is AUCUNE:
        liste = ((('', LIBELLE_A_RENSEIGNER),) + tuple(o for o in liste if o[0] != ''))
    vals = [v for v, _ in liste]
    choisie = _texte(actuelle if affichee is AUCUNE else affichee) if (actuelle is not AUCUNE or affichee is not AUCUNE) else None
    if a_renseigner and actuelle is AUCUNE and choisie is None:
        choisie = ''
    options = []
    if actuelle is not AUCUNE:
        a = _texte(actuelle)
        if a not in vals:
            if a == '':
                options.append(('', '— à renseigner —', choisie == ''))
            else:
                options.append((a, f'valeur actuelle hors liste : {libelles_codes.get(a, a)}', choisie == a))
        if affichee is not AUCUNE:
            s = _texte(affichee)
            if s not in vals and s != a:
                if s == '':
                    options.append(('', '— à renseigner —', choisie == ''))
                else:
                    options.append((s, f'valeur saisie hors liste : {libelles_codes.get(s, s)}', choisie == s))
    for valeur, libelle in liste:
        options.append((valeur, libelle, choisie is not None and valeur == choisie))
    return options

def construire_choix(listes, affichee, actuelle=None, libelles_codes=None, a_renseigner=()):
    """Documentation retirée de la version publique."""
    resultat = {}
    for champ, liste in listes.items():
        a = AUCUNE if actuelle is None else _lire(actuelle, champ)
        if actuelle is not None and a is AUCUNE:
            a = None
        resultat[champ] = options_avec_actuelle(
            liste, a, _lire(affichee, champ), (libelles_codes or {}).get(champ),
            a_renseigner=(actuelle is None and champ in a_renseigner))
    return resultat

def valider_choix(champ, postee, liste, actuelle=AUCUNE, present=True, defaut=AUCUNE):
    """Documentation retirée de la version publique."""
    vals = [v for v, _ in liste]
    if actuelle is AUCUNE:
        if not present:
            return '' if defaut is AUCUNE else defaut
        if _texte(postee) in vals:
            return _texte(postee)
        raise ChoixRefuse([_message_refus(champ, postee, liste)])
    if not present:
        return actuelle
    if _texte(postee) == _texte(actuelle):
        return actuelle
    if _texte(postee) in vals:
        return _texte(postee)
    raise ChoixRefuse([_message_refus(champ, postee, liste, actuelle)])

def _message_refus(champ, postee, liste, actuelle=AUCUNE):
    if champ == 'statut_locataire' and _texte(postee) == STATUT_PREAVIS:
        return MSG_PREAVIS_REFUSE
    nom = LIBELLES_CHAMPS.get(champ, champ)
    proposees = [libelle for valeur, libelle in liste if valeur != '']

    propose = ', '.join(f'« {libelle} »' for libelle in proposees[:8]) + (' …' if len(proposees) > 8 else '') \
        if proposees else 'aucune'
    texte = f"« {nom} » : la valeur « {_texte(postee)} » n'est pas proposée. Choisissez parmi : {propose}"
    if actuelle is not AUCUNE:
        texte += " (ou laissez la valeur actuelle)"
    return texte + '.'

def _message_a_renseigner(champ, liste):
    nom = LIBELLES_CHAMPS.get(champ, champ)
    proposees = [libelle for valeur, libelle in liste if valeur != '']
    propose = ', '.join(f'« {libelle} »' for libelle in proposees[:8]) + (' …' if len(proposees) > 8 else '')
    return f"« {nom} » : à renseigner (rien n'est choisi pour vous). Choisissez parmi : {propose}."

def resoudre_choix(formulaire, listes, actuel=AUCUNE, defauts=None, obligatoires=(), deduits=None, imposes=None,
                   refus=None, sans_defaut=False):
    """Documentation retirée de la version publique."""
    resultat, erreurs = {}, []
    deduits, imposes, refus = deduits or {}, imposes or {}, refus or {}
    for champ, liste in listes.items():
        if actuel is AUCUNE:
            a = AUCUNE
            if sans_defaut and champ in imposes:
                posee = _texte(formulaire.get(champ, '')).strip()
                if posee and posee not in [v for v, _ in liste]:
                    erreurs.append(_message_refus(champ, posee, liste))
                elif champ in refus and posee not in ('', imposes[champ]):
                    erreurs.append(refus[champ])
                else:
                    resultat[champ] = imposes[champ]
                continue
            if sans_defaut and _texte(formulaire.get(champ, '')).strip() == '':
                valeur = deduits.get(champ, (defauts or {}).get(champ, ''))
                if valeur == '' and champ in obligatoires:
                    erreurs.append(_message_a_renseigner(champ, liste))
                else:
                    resultat[champ] = valeur
                continue
        else:
            a = _lire(actuel, champ)
            if a is AUCUNE:
                a = None
        try:
            resultat[champ] = valider_choix(
                champ, formulaire.get(champ, ''), liste, actuelle=a, present=champ in formulaire,
                defaut=(defauts or {}).get(champ, AUCUNE))
        except ChoixRefuse as refuse:
            erreurs.extend(refuse.erreurs)
    if erreurs:
        raise ChoixRefuse(erreurs)
    return resultat
