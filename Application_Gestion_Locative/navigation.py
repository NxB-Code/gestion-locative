"""Documentation retirée de la version publique."""
from flask import request, url_for

import modules

GROUPES = (
    ('carte', 'Carte', (
        ('cartographie_patrimoine', 'Ouvrir la carte', 'parametres.cartographie_patrimoine', ''),
        ('societes', 'Sociétés', 'societes.societes_liste', ''),
        ('biens', 'Biens', 'biens.biens_liste', ''),
        ('locataires', 'Locataires', 'locataires.locataires_liste', ''),
        ('baux', 'Tous les baux', 'baux.baux_global', ''),
        ('gestionnaire', 'Gestionnaires', 'gestionnaires.gestionnaires_liste', ''),
        ('syndic', 'Syndics', 'syndics.syndics_liste', ''),
        ('fournisseur', 'Fournisseurs et contrats', 'fournisseurs.fournisseurs_liste', ''),
    )),
    ('a_faire', 'À faire', (
        ('a_faire', 'À faire', 'dashboard.a_traiter', ''),
    )),
    ('creer', 'Créer', (
        ('creer_societe', 'Une société', 'societes.societes_ajouter', 'Le premier point de départ, même sans donnée.'),
        ('creer_bien', 'Un bien', 'biens.biens_ajouter', 'Choisissez sa société dans le formulaire.'),
        ('creer_locataire', 'Un locataire', 'locataires.locataires_ajouter', 'Préparez son bien de rattachement.'),
        ('creer_bail', 'Un bail', 'locataires.locataires_liste', 'Choisissez le locataire, puis Gérer les baux.'),
        ('creer_flux', 'Un loyer ou paiement', 'flux.flux_ajouter', 'Choisissez le locataire et le mois.'),
        ('creer_depense', 'Une dépense', 'depenses.depense_ajouter', ''),
        ('creer_document', 'Un document', 'documents.documents_ajouter', ''),
        ('creer_gestionnaire', 'Un gestionnaire', 'gestionnaires.gestionnaires_ajouter', ''),
        ('creer_syndic', 'Un syndic', 'syndics.syndics_ajouter', ''),
        ('creer_fournisseur', 'Un fournisseur', 'fournisseurs.fournisseurs_ajouter', ''),
        ('creer_contrat', 'Un contrat fournisseur', 'fournisseurs.contrats_ajouter', 'Créez d’abord son fournisseur et son rattachement.'),
        ('saisie_guidee', 'Saisie guidée', 'parametres.saisie_guidee', ''),
    )),
    ('operations', 'Opérations', (
        ('flux', 'Loyers & paiements', 'flux.flux_liste', ''),
        ('generer_loyers', 'Générer les loyers', 'flux.flux_generer', ''),
        ('quittances', 'Quittances', 'flux.quittances_liste', ''),
        ('avis', 'Avis d’échéance', 'locatif.avis_liste', ''),
        ('relances', 'Relances impayés', 'locatif.relances_liste', ''),
        ('revision', 'Révision de loyer', 'locatif.revision_liste', ''),
        ('indices', 'Indices', 'juridique.indices_hub', ''),
        ('rapprochement', 'Relevés bancaires', 'rapprochement.rapprochement', ''),
        ('depenses', 'Dépenses', 'depenses.depenses_liste', ''),
        ('regularisation', 'Régularisation des charges', 'locatif.regularisation_liste', ''),
        ('dg', 'Dépôts de garantie', 'locatif.dg_liste', ''),
        ('conges', 'Congés / Sortie', 'locatif.conges_liste', ''),
        ('contentieux', 'Contentieux', 'locatif.contentieux_liste', ''),
        ('deleguee', 'Gestion déléguée', 'flux.gestion_deleguee_synthese', ''),
        ('travaux', 'Travaux', 'travaux.travaux_liste', ''),
        ('sinistres', 'Sinistres', 'sinistres.sinistres_liste', ''),
        ('artisans', 'Artisans', 'artisans.artisans_liste', ''),
        ('edl', 'États des lieux', 'biens.biens_liste', 'Choisissez le bien, puis EDL.'),
    )),
    ('documents', 'Documents', (
        ('documents', 'Documents & preuves', 'documents.documents_liste', ''),
        ('communications', 'Communications', 'communications.communications_liste', ''),
        ('recherche_documents', 'Recherche documentaire', 'recherche_documents.recherche_documents', ''),
        ('export_nav', 'Export Excel', 'dashboard.export_page', ''),
        ('ocr', 'Analyse OCR', 'parametres.ocr_analyser', ''),
    )),
    ('analyses', 'Analyses', (
        ('compta_hub', 'Comptabilité', 'comptabilite.hub_comptabilite', ''),
        ('fiscal', 'Fiscalité', 'fiscal.fiscal_hub', ''),
        ('rentabilite', 'Rentabilité', 'fiscal.rentabilite_liste', ''),
        ('tresorerie', 'Trésorerie prévisionnelle', 'dashboard.tresorerie', ''),
        ('rapports', 'Rapports', 'locatif.rapports_liste', ''),
        ('aujourdhui', 'Tableau de bord Aujourd’hui', 'dashboard.aujourdhui', 'L’accueil précédent reste consultable.'),
        ('compta_socle', 'Socle bancaire', 'comptabilite.socle_comptes_exercices', ''),
        ('compta_rappr', 'Rapprochements — détail', 'comptabilite.rapprochements_liste', ''),
        ('compta_cat', 'Catégories comptables — lecture', 'comptabilite.categories_comptables_lecture', ''),
    )),
    ('reglages', 'Réglages', (
        ('parametres', 'Paramètres & suivi', 'parametres.parametres_hub', ''),
        ('backup', 'Sauvegardes et restauration', 'parametres.backup', ''),
        ('archives', 'Archives', 'parametres.archives_liste', ''),
        ('import', 'Importer des données', 'dashboard.import_excel', ''),
        ('journal', 'Journal des modifications', 'parametres.journal_audit_page', ''),
        ('journal_auto', 'Journal des actions automatiques', 'parametres.journal_actions_auto_page', ''),
        ('controle_bascule', 'Contrôle avant bascule', 'parametres.controle_bascule', ''),
        ('couverture_reelle', 'Suivi & diagnostic', 'parametres.couverture_reelle', ''),
        ('parametres_gemma', 'Configuration IA locale', 'parametres.parametres_gemma', ''),
    )),
)

GROUPES_HISTORIQUES = GROUPES
_ENTREES = {e[0]: e for _, _, liens in GROUPES_HISTORIQUES for e in liens}
_ENTREES.update({
    'cartographie_patrimoine': ('cartographie_patrimoine', 'Vue d’ensemble', 'parametres.cartographie_patrimoine', 'Sociétés, intermédiaires et détenteurs.'),

    'compta_hub': ('compta_hub', 'Vue d’ensemble', 'comptabilite.hub_comptabilite', ''),
    'fiscal': ('fiscal', 'Déclarations', 'fiscal.fiscal_hub', ''),
    'compta_socle': ('compta_socle', 'Comptes et exercices', 'comptabilite.socle_comptes_exercices', ''),
    'compta_rappr': ('compta_rappr', 'Rapprochements comptables', 'comptabilite.rapprochements_liste', ''),
    'controle_syndic': ('controle_syndic', 'Contrôle du syndic', 'copro.synthese', 'Charges de copropriété recalculées au centime.'),
    'compta_cat': ('compta_cat', 'Catégories comptables', 'comptabilite.categories_comptables_lecture', ''),

    'compta_balances': ('compta_balances', 'Balance', 'comptabilite_import.balances_liste', 'FEC, balances et soldes de relevé de la comptabilité tenue ailleurs.'),

    'compta_taxe_fonciere': ('compta_taxe_fonciere', 'Taxe foncière (IS)', 'comptabilite_import.taxe_fonciere', 'Avis de taxe foncière, méthode de chaque exercice et charge de l\'exercice (société à l\'IS qui clôt hors du 31/12).'),

    'compta_cloture': ('compta_cloture', 'Clôture', 'comptabilite_import.cloture_liste', 'Ce que le cabinet doit passer avant la clôture, puis ce que la balance a déjà.'),
    'compta_faits_cloture': ('compta_faits_cloture', 'Faits de clôture', 'comptabilite_import.faits_cloture', 'Avis de CFE, litiges, jugements : les faits que la liste de clôture lit.'),

    'tva_controle': ('tva_controle', 'TVA', 'tva_controle.controle', 'CA3 déposées, TVA comptabilisée et prélèvements de la DGFiP, contrôlés à trois colonnes.'),

    'compta_comptes_miroir': ('compta_comptes_miroir', 'Comptes entre entités', 'comptes_miroir.ecran', 'Soldes des comptes mis en correspondance entre deux entités, écart au centime.'),

    'calendrier_echeances': ('calendrier_echeances', 'Calendrier des échéances', 'comptabilite.calendrier_echeances', 'Déclarations et taxes de chaque entité, tirées du référentiel.'),

    'das2_honoraires': ('das2_honoraires', 'Honoraires versés (DAS2)', 'comptabilite.das2_honoraires', 'Cumul des honoraires par bénéficiaire et seuil de la DAS2.'),

    'compta_controle': ('compta_controle', 'Vue comptable de contrôle', 'comptabilite.comptabilite_controle_vue', ''),
    'renouvellement': ('renouvellement', 'Renouvellements tacites', 'locatif.renouvellement_baux', ''),
    'aujourdhui': ('aujourdhui', 'Synthèse du portefeuille', 'dashboard.aujourdhui', ''),
    'portefeuille': ('portefeuille', 'Portefeuille des biens', 'parametres.portefeuille_visuel', 'Sociétés, biens et locataires.'),
    'modeles_email': ('modeles_email', 'Modèles de courriels', 'parametres.modeles_email_liste', ''),
    'textes_juridiques': ('textes_juridiques', 'Textes juridiques et veille', 'juridique.textes_juridiques_liste', ''),
    'import_documents': ('import_documents', 'Importer des pièces', 'documents.documents_importer_formulaire', ''),
    'qif_mapping': ('qif_mapping', 'Correspondances bancaires QIF', 'parametres.qif_mapping', ''),
    'parametres_smtp': ('parametres_smtp', 'Courriers et connexion SMTP', 'parametres.parametres_smtp', ''),
    'parametres_automatisation': ('parametres_automatisation', 'Automatisations', 'parametres.parametres_automatisation', ''),
    'parametres_import_auto': ('parametres_import_auto', 'Import automatique', 'parametres.parametres_import_auto', ''),
    'parametres_api_legifrance': ('parametres_api_legifrance', 'Connexion Légifrance', 'parametres.parametres_api_legifrance', ''),

    'parametres_modules': ('parametres_modules', 'Modules', 'parametres.parametres_modules', ''),
})

MOTS_RECHERCHE = {
    'compta_hub': ('Comptabilité',),
    'fiscal': ('Fiscalité',),
    'compta_balances': ('Balances reçues',),
    'compta_cloture': ('Liste de clôture',),
    'tva_controle': ('Contrôle de la TVA',),
    'compta_controle': ('Contrôles comptables',),
}

DESTINATION_PRINCIPALE_PAR_LIBELLE = {'Vue d’ensemble': 'cartographie_patrimoine'}
_REPARTITION = (
    ('patrimoine', 'Patrimoine', ('portefeuille','societes','biens','locataires','gestionnaire','syndic','fournisseur','travaux','sinistres','artisans','saisie_guidee','creer_societe','creer_bien','creer_locataire','creer_gestionnaire','creer_syndic','creer_fournisseur','creer_contrat')),
    ('gestion_locative', 'Gestion locative', ('baux','creer_bail','renouvellement','flux','creer_flux','generer_loyers','quittances','avis','relances','revision','indices','textes_juridiques','regularisation','dg','conges','contentieux','deleguee','edl')),
    ('finances', 'Finances', ('rapprochement','depenses','creer_depense','compta_hub','compta_controle','fiscal','rentabilite','tresorerie','compta_socle','compta_rappr','compta_cat','compta_balances','compta_taxe_fonciere','tva_controle','compta_cloture','compta_faits_cloture','calendrier_echeances','das2_honoraires','compta_comptes_miroir','controle_syndic')),
    ('documents', 'Documents', ('documents','creer_document','communications','modeles_email','recherche_documents','export_nav','ocr','import_documents')),
    ('pilotage', 'Pilotage', ('a_faire','cartographie_patrimoine','rapports','aujourdhui')),
    ('reglages', 'Réglages', ('parametres','parametres_modules','backup','archives','import','qif_mapping','journal','journal_auto','controle_bascule','couverture_reelle','parametres_gemma','parametres_smtp','parametres_automatisation','parametres_import_auto','parametres_api_legifrance')),
)
GROUPES = tuple((cle, titre, tuple(_ENTREES[i] for i in ids)) for cle, titre, ids in _REPARTITION)

SOUS_GROUPES = {
 'patrimoine': [('Sociétés, biens et locataires', ('portefeuille','societes','biens','locataires','saisie_guidee')), ('Intervenants et contrats', ('gestionnaire','syndic','fournisseur','artisans')), ('Vie du patrimoine', ('travaux','sinistres'))],
 'gestion_locative': [('Contrats et occupation', ('baux','edl','renouvellement')), ('Loyers et pièces locatives', ('flux','generer_loyers','quittances','avis')), ('Évolutions du loyer', ('revision',)), ('Références', ('indices','textes_juridiques')), ('Fin de cycle et difficultés', ('regularisation','dg','conges','relances','contentieux')), ('Modes de gestion', ('deleguee',))],
 'finances': [('Banque et dépenses', ('depenses','rapprochement','compta_rappr','controle_syndic')), ('Comptabilité', ('compta_hub','compta_balances','compta_cloture','compta_comptes_miroir')), ('Fiscalité', ('fiscal','tva_controle','das2_honoraires','calendrier_echeances')), ('Analyse du portefeuille', ('rentabilite','tresorerie'))],
 'documents': [('Pièces et classement', ('documents','recherche_documents')), ('Import et analyse', ('import_documents','ocr')), ('Communications et modèles', ('communications','modeles_email')), ('Exports', ('export_nav',))],
 'pilotage': [('Priorités', ('a_faire',)), ('Vue d’ensemble', ('cartographie_patrimoine','aujourdhui')), ('Rapports', ('rapports',))],
 'reglages': [('Configuration', ('parametres','parametres_modules','parametres_smtp','parametres_automatisation','parametres_api_legifrance')), ('Imports et conservation', ('import','qif_mapping','parametres_import_auto','archives','backup')), ('Traçabilité', ('journal','journal_auto')), ('Outils techniques et diagnostic', ('parametres_gemma','controle_bascule','couverture_reelle'))],
}

ENTREES_LECTURE_IA = ('ocr', 'parametres_gemma', 'parametres_import_auto')
TITRES_LECTURE_ETEINTE = {'Import et analyse': 'Import'}

def entrees_absentes():
    """Documentation retirée de la version publique."""
    from services import lecture_ia
    absentes = set(modules.entrees_masquees())
    if not lecture_ia.lecture_ia_active():
        absentes.update(ENTREES_LECTURE_IA)
    return absentes

def sous_groupes_actifs():
    """Documentation retirée de la version publique."""
    from services import lecture_ia
    masquees = entrees_absentes()
    titres = {} if lecture_ia.lecture_ia_active() else TITRES_LECTURE_ETEINTE
    return {espace: [(titres.get(titre, titre), tuple(c for c in cles if c not in masquees))
                     for titre, cles in rubriques if any(c not in masquees for c in cles)]
            for espace, rubriques in SOUS_GROUPES.items()}

def espace_endpoint(endpoint):
    if endpoint in ('parametres.portefeuille_bien', 'parametres.portefeuille_locataire', 'parametres.portefeuille_document'):
        return 'patrimoine'
    for cle, _, liens in GROUPES:
        if any(l[2] == endpoint for l in liens):
            return cle
    prefixe = (endpoint or '').split('.')[0]
    return {'societes':'patrimoine','biens':'patrimoine','locataires':'patrimoine',
            'artisans':'patrimoine','gestionnaires':'patrimoine','syndics':'patrimoine',
            'fournisseurs':'patrimoine','travaux':'patrimoine','sinistres':'patrimoine',
            'flux':'gestion_locative','baux':'gestion_locative','edl':'gestion_locative',
            'locatif':'gestion_locative','juridique':'gestion_locative',
            'depenses':'finances','copro':'finances','rapprochement':'finances','comptabilite':'finances','fiscal':'finances',
            'documents':'documents','communications':'documents','recherche_documents':'documents',
            'dashboard':'pilotage','parametres':'reglages'}.get(prefixe, '')

def parametres_navigation(identifiant, endpoint, societe=''):
    """Documentation retirée de la version publique."""
    filtres_societe = {
        'parametres.cartographie_patrimoine': 'id_societe',
        'parametres.portefeuille_visuel': 'id_societe',
        'dashboard.aujourdhui': 'id_societe',
        'dashboard.a_traiter': 'id_societe',
        'dashboard.alertes_page': 'id_societe',
        'comptabilite.socle_comptes_exercices': 'id_societe',
        'comptabilite.hub_comptabilite': 'id_societe',
        'comptabilite.comptabilite_controle_vue': 'id_societe',
        'comptabilite.cockpit_pre_comptabilite_hub': 'id_societe',
        'comptabilite.vue_entite_hub': 'id_societe',
        'comptabilite.alertes': 'id_societe',
        'comptabilite.rapprochements_liste': 'id_societe',
        'fiscal.fiscal_synthese': 'societe',
        'biens.biens_liste': 'id_societe',
        'biens.biens_ajouter': 'id_societe',
        'locataires.locataires_liste': 'id_societe',
        'flux.flux_liste': 'societe',
        'depenses.depenses_liste': 'id_societe',
        'depenses.depense_ajouter': 'id_societe',
        'rapprochement.rapprochement': 'id_societe',
        'communications.communications_liste': 'societe',
    }
    if societe and endpoint == 'documents.documents_liste':
        return {'entite': societe}
    if societe and endpoint in ('comptabilite.hub_comptabilite', 'comptabilite.dashboard'):
        return {'id_societe': societe, 'onglet': 'par-entite'}
    params = {filtres_societe[endpoint]: societe} if societe and endpoint in filtres_societe else {}

    return params

def portee_navigation(endpoint, societe, parametres):
    """Documentation retirée de la version publique."""
    globaux = {
        'comptabilite.categories_comptables_lecture': 'Référentiel commun',
        'fiscal.fiscal_hub': 'Toutes les sociétés · choix d’analyse',
        'fiscal.fiscal_preparation': 'Toutes les sociétés',
        'fiscal.fiscal_consolidee': 'Toutes les sociétés',
        'fiscal.rentabilite_liste': 'Tous les biens',
        'dashboard.tresorerie': 'Toutes les sociétés',
        'dashboard.import_excel': 'Imports de données',
    }
    choix = {
        'comptabilite.comptabilite_controle_vue': 'Choisir une société',
        'comptabilite.socle_comptes_exercices': 'Choisir une société',
        'comptabilite.cockpit_pre_comptabilite_hub': 'Choisir une société',
        'comptabilite.vue_entite_hub': 'Choisir une société',
        'comptabilite.vue_bien_hub': 'Choisir un bien',
        'fiscal.fiscal_2072_choix': 'Choisir une SCI à l’IR',
        'dashboard.export_page': 'Choisir les données à exporter',
    }
    if endpoint in globaux:
        return 'global', globaux[endpoint]
    if endpoint == 'fiscal.fiscal_synthese':
        return 'mixte', 'Détail de société et comparatif global'
    if societe and parametres:
        return 'societe', 'Société sélectionnée'
    if endpoint in choix:
        return 'choix', choix[endpoint]
    if endpoint in ('comptabilite.hub_comptabilite', 'comptabilite.dashboard', 'comptabilite.alertes', 'comptabilite.rapprochements_liste', 'dashboard.aujourdhui', 'dashboard.a_traiter'):
        return 'global', 'Toutes les sociétés'
    return 'independant', ''

def catalogue_navigation():
    """Documentation retirée de la version publique."""
    masquees = entrees_absentes()
    for cle, titre, liens in GROUPES:
        for identifiant, libelle, endpoint, precision in liens:
            if identifiant in masquees:
                continue
            yield dict(id=identifiant, groupe=cle, rubrique=titre, libelle=libelle,
                       endpoint=endpoint, precision=precision)

def construire_navigation(contexte_societe=None):
    """Documentation retirée de la version publique."""
    from services.navigation_unifiee import nav_url
    societe = (request.args.get('id_societe') or request.args.get('societe') or '').strip()
    if contexte_societe is not None:
        societe = contexte_societe
    groupes = []
    masquees = entrees_absentes()
    for cle, titre, liens in GROUPES:
        items = []
        for identifiant, libelle, endpoint, precision in liens:
            if identifiant in masquees:
                continue
            params = parametres_navigation(identifiant, endpoint, societe)
            portee, portee_libelle = portee_navigation(endpoint, societe, params)
            items.append(dict(id=identifiant, libelle=libelle, url=nav_url(endpoint, **params),
                              portee=portee, portee_libelle=portee_libelle,
                              precision=precision, actif=request.endpoint == endpoint))
        groupes.append(dict(id=cle, titre=titre, liens=items))
    return groupes
